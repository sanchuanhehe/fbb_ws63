"""In-memory Linux terminal model. The mocked fd is a non-integer sentinel."""
import importlib.util
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

src=Path(__file__).with_name('stopscan.py')
loader=importlib.util.spec_from_file_location('g305_raw',src)
m=importlib.util.module_from_spec(loader)
loader.loader.exec_module(m)
SAVED=m.TERM.pack(0x500,0x5,0x4bd,0x8a3b,0,bytes(range(19)),9600,9600)
ACTIVE=m.raw_profile(SAVED)


class Port(unittest.TestCase):
    def setUp(self):
        self.fd=object()
        self.p=object.__new__(m.Port)
        self.p.fd=self.fd
        self.p.saved=None
        self.p.changed=False
        self.p.exclusive=True
        self.actual=SAVED
        self.txpending=0
        self.damage=False
        self.excl=1
        self.writes=[]
        self.record={}
        self.ops=[]
        for obj, name, opts in [(m.os,'open',dict(side_effect=AssertionError('must not open'))),
            (m.os,'write',dict(side_effect=AssertionError('must not write'))),
            (m.os,'close',dict(side_effect=self.close)),
            (m.fcntl,'ioctl',dict(side_effect=self.ioctl))]:
            pm=patch.object(obj,name,**opts)
            pm.start();self.addCleanup(pm.stop)

    def ioctl(self,fd,op,arg=None):
        self.assertIs(self.fd,fd)
        self.ops.append(op)
        if op==m.termios.TIOCGETD:return struct.pack('i',0)
        if op==m.TCGETS2:return self.actual
        if op==m.TCSETS2:
            self.assertEqual(len(arg),44)
            self.writes.append(arg)
            self.actual=arg
            if self.damage and arg==ACTIVE:self.actual=arg[:3]+b'!'+arg[4:]
            return bytes(44)
        if op==m.termios.TIOCOUTQ:return struct.pack('i',self.txpending)
        if op==m.termios.TIOCINQ:return struct.pack('i',0)
        if op==m.termios.TIOCNXCL:self.excl=0;return 0
        if op==m.TIOCGEXCL:return struct.pack('i',self.excl)
        raise AssertionError('unexpected ioctl '+str(op))

    def close(self,fd):
        self.assertIs(fd,self.fd)
        self.assertEqual(self.excl,0)

    def test_restore(self):
        self.p.configure(self.record)
        self.assertEqual(self.actual,ACTIVE)
        self.p.close(self.record)
        self.assertEqual(self.writes,[ACTIVE,SAVED])
        self.assertEqual(self.actual,SAVED)
        self.assertEqual(self.record['restored'],SAVED.hex())
        self.assertTrue(self.record['unlocked'] and self.record['closed'])

    def test_unchanged(self):
        self.actual=ACTIVE
        self.p.configure(self.record)
        self.p.close(self.record)
        self.assertEqual(self.writes,[])

    def test_blocked(self):
        self.txpending=1
        with self.assertRaises(ValueError):self.p.configure(self.record)
        self.p.close(self.record)
        self.assertEqual(self.writes,[])

    def test_driver_changes(self):
        self.damage=True
        with self.assertRaises(ValueError):self.p.configure(self.record)
        self.p.close(self.record)
        self.assertEqual(self.writes,[ACTIVE,SAVED])
        self.assertEqual(self.actual,SAVED)

    def test_guard_queues(self):
        self.p.configure(self.record)
        with patch.object(self.p,'require_exclusive'), patch.object(self.p,'lease'):
            self.assertEqual(self.p.gate()['tx_pending'],0)
            self.txpending=2
            with self.assertRaises(ValueError):self.p.gate()
        self.p.close(self.record)
        self.assertEqual(self.writes,[ACTIVE,SAVED])


if __name__=='__main__':
    unittest.main(verbosity=2)
