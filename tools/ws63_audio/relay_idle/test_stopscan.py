"""Synthetic-only tests. No PTY, live ownership queries, ports or hardware."""
from pathlib import Path
import ast
import copy
import os
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch
import importlib.util

src = Path(__file__).with_name('stopscan.py')
loader = importlib.util.spec_from_file_location('g305_stopscan', src)
m = importlib.util.module_from_spec(loader)
loader.loader.exec_module(m)
SPEC=m.plan()
ORIGINAL = m.TERM.pack(0x500, 1, 0x4bd, 0x73, 0, bytes(range(19)), 9600, 9600)
ACTIVE = m.raw_profile(ORIGINAL)


class Model:
    def __init__(self):
        self.time = SPEC['prior_ns'] + 10_000
        self.status = 15
        self.pre = self.late = self.tail = b''
        self.rx = [b'AT+SLES', b'TOPSCAN\r\r', b'\nOK\r\n']
        self.points = 0
        self.calls = []
        self.gates = 0
        self.occupied = self.bad_gate = self.lag = 0
        self.opened = self.closed = self.change = self.bad_restore = False

    def now(self):
        self.time += 1
        return self.time

    def witness(self):
        self.points += 1
        live = copy.deepcopy(SPEC['paths'])
        if self.opened and not self.closed:
            live['owners'][SPEC['uart']] = [os.getpid()]
        if self.points == self.occupied:
            live['owners']['/dev/ttyUSB1'] = [452]
        return dict(stamp=self.now(), live=live, topology=SPEC['topology'], bridge=SPEC['bridges'])

    def open(self):
        self.opened = True

    def configure(self, r):
        r.update(original=ORIGINAL.hex(), active=ACTIVE.hex())

    def read(self, wait_ns, capacity):
        if wait_ns == 0:
            return self.late if not self.calls else self.tail
        if self.calls and self.rx:
            self.time += 100000
            return self.rx.pop(0)[:capacity]
        if not self.calls and self.pre:
            data, self.pre = self.pre, b''
            return data
        self.time += wait_ns
        return b''

    def gate(self):
        self.gates += 1
        self.time += self.lag
        if self.gates == self.bad_gate:
            raise ValueError('busy or drift')
        return dict(stamp=self.now(), exclusive=True, profile=True, rx_pending=0, tx_pending=0)

    def write_once(self):
        self.calls.append(m.TX)
        if self.status == -1:
            raise BlockingIOError(11, 'would block')
        return self.status

    def close(self, r):
        self.closed = True
        r.update(unlocked=True, closed=True, restored=ORIGINAL.hex())
        if self.bad_restore:
            raise ValueError('restore')


class Test(unittest.TestCase):
    def setUp(self):
        self.port = Model()
        t = tempfile.TemporaryDirectory(dir=src.parent)
        self.addCleanup(t.cleanup)
        self.out = Path(t.name)
        m.durable(self.out, 'plan.json', m.d.json_bytes(SPEC))
        m.durable(self.out, 'stopscan.py', src.read_bytes())

    def action(self, signals=()):
        with patch.object(m, 'now', self.port.now), patch.object(signal, 'sigpending', return_value=set(signals)), \
             patch.object(m.subprocess, 'run', side_effect=AssertionError('real command forbidden')), \
             patch.object(m.os, 'write', side_effect=AssertionError('device write forbidden')):
            m.run(self.port, SPEC, self.out)
        return self.verify()

    def verify(self):
        return m.replay(SPEC, self.out)

    def record(self):
        return m.d.load(self.out/'record.json')

    def fail(self, writes=0, **kw):
        with self.assertRaises(ValueError): self.action(**kw)
        self.assertEqual(self.port.calls, [m.TX] * writes)
        if self.port.opened: self.assertTrue(self.port.closed)
        self.assertTrue(self.record()['failure'])
        with self.assertRaises(ValueError): self.verify()

    def test_offline_pin(self):
        self.assertEqual(SPEC['prior'], m.BEFORE)
        self.assertEqual(m.G, '23121305')
        self.assertEqual(m.TX, b'AT+SLESTOPSCAN\r')
        self.assertEqual(len(m.TX), 15)
        self.assertEqual(SPEC['uart'], '/dev/ttyUSB0')
        self.assertEqual(SPEC['paths']['nodes'][m.G]['topology'], '7-1.4')
        self.assertTrue(SPEC['paths']['nodes'][m.G]['by_path'].endswith('usb-0:1.1:1.0-port0'))
        self.assertFalse(SPEC['can_send'] or SPEC['can_reset'])

    def test_single_api(self):
        tree=ast.parse(src.read_text())
        all_calls=[ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n,ast.Call)]
        self.assertEqual(all_calls.count('os.write'), 1)
        self.assertEqual(all_calls.count('port.write_once'), 1)
        self.assertEqual(all_calls.count('subprocess.run'), 1)
        for token in ('tcflush','TCSAFLUSH','TCFLSH','TIOCMBIS','TIOCMBIC','TIOCMSET','tcdrain','tcsendbreak','d.capture('):
            self.assertNotIn(token, src.read_text())

    def test_active_profile(self):
        i,o,c,l,line,cc,rs,ts=m.TERM.unpack(ACTIVE)
        self.assertEqual((i,o,c,l,line,rs,ts), (0,0,0x1cb2,0,0,115200,115200))
        self.assertEqual((cc[m.termios.VTIME],cc[m.termios.VMIN]),(0,1))
        for cf,line,rx,tx in [(0x4b0,0,9600,9600),(0x800004bd,0,9600,9600),
                              (0x4bd,1,9600,9600),(0x4bd,0,0,9600),(0x4bd,0,9600,0)]:
            with self.assertRaises(ValueError):
                m.raw_profile(m.TERM.pack(0,0,cf,0,line,cc,rx,tx))

    def test_normal(self):
        out = self.action()
        self.assertTrue(out['uart']['isolated_ok'] and out['uart']['echo'])
        self.assertFalse(out['command_receipt_verified'] or out['watch_retirement_proven'] or out['can_send'])
        self.assertEqual(self.port.calls, [b'AT+SLESTOPSCAN\r'])
        self.assertEqual((self.out/'response.uart').read_bytes(), b'AT+SLESTOPSCAN\r\r\nOK\r\n')
        self.assertEqual(self.record()['original'], self.record()['restored'])
        with self.assertRaises(FileExistsError): m.durable(self.out,'attempt.json',b'another')
        with patch.object(m.d, 'verify', return_value={'owner_sample_ns':[out['closed']+1], 'observation_checks':[]}):
            self.assertTrue(m.pair(out)['joint_observation'])
        for ts, bad in ((out['closed'],[]),(out['closed']+1,['history'])):
            with patch.object(m.d,'verify',return_value={'owner_sample_ns':[ts],'observation_checks':bad}):
                with self.assertRaises(ValueError): m.pair(out)

    def test_owner_replay(self):
        owner = self.port.witness()
        m.checked_point(SPEC, owner)
        for key in owner['live']['owners']:
            p=copy.deepcopy(owner)
            p['live']['owners'][key]=[123]
            with self.assertRaises(ValueError): m.checked_point(SPEC,p)
            if key==SPEC['uart']:
                m.checked_point(SPEC,p,123)
                p['live']['owners'][key].append(124)
            with self.assertRaises(ValueError): m.checked_point(SPEC,p,123)
        for e in ('mapping','bridge','history','lease','topology'):
            p=copy.deepcopy(owner)
            if e=='mapping':p['live']['nodes'][m.G]['uart']='/dev/ttyUSB1'
            if e=='bridge':p['bridge']=dict(p['bridge'],extra=[44])
            if e=='history':p['stamp']=SPEC['prior_ns']
            if e=='lease':p['live']['exclusive']=False
            if e=='topology':p['topology']+='junk'
            with self.assertRaises(ValueError): m.checked_point(SPEC,p)

    def test_busy_before(self):
        self.port.occupied=1
        self.fail()
        self.assertFalse(self.port.opened)

    def test_busy_open(self):
        self.port.occupied=2
        self.fail()

    def test_busy_before_write(self):
        self.port.occupied=3
        self.fail()

    def test_busy_post(self):
        self.port.occupied=4
        self.fail(1)

    def test_busy_after(self):
        self.port.occupied=5
        self.fail(1)

    def test_quiet_guard(self):
        self.port.pre=b'ALREADY BUSY\r\n'
        self.fail()
        self.assertEqual((self.out/'quiet.uart').read_bytes(), b'ALREADY BUSY\r\n')

    def test_guard_abort_must_precede_every_possible_write(self):
        self.port.pre=b'q'*64
        self.fail()
        row=self.record()
        m.zero_writes(SPEC,row,b'q'*64)
        for mutation in [dict(calls=1),dict(written=0),dict(prewrite={}),dict(write_start=0),
                         dict(closed=False),dict(restored=ACTIVE.hex()),dict(failure='no response')]:
            with self.assertRaises(ValueError):
                m.zero_writes(SPEC,row|mutation,b'q'*64)
        with self.assertRaises(ValueError):
            m.zero_writes(SPEC,row,b'r'*64)

    def test_heartbeat_then_quiet(self):
        old_read=self.port.read
        period=[(1,m.HEARTBEAT[:32]),(1000,m.HEARTBEAT[32:]),(10_000_000_000,m.HEARTBEAT)]
        def read(wait,capacity):
            if not period:
                return old_read(wait,capacity)
            dt,b=period.pop(0)
            self.port.time += dt
            return b
        self.port.read=read
        with patch.dict(SPEC,version=3):
            (self.out/'plan.json').write_bytes(m.d.json_bytes(SPEC))
            self.action()
            self.assertEqual(self.port.calls,[m.TX])
            self.assertEqual((self.out/'sysinfo.uart').read_bytes(),m.HEARTBEAT*2)
            (self.out/'sysinfo.uart').write_bytes(m.HEARTBEAT+b'changed')
            with self.assertRaises(ValueError):self.verify()

    def test_changed_heartbeat_never_writes(self):
        self.port.pre=m.HEARTBEAT.replace(b'at_recv 0',b'at_recv 1')+m.HEARTBEAT
        with patch.dict(SPEC,version=3):
            self.fail()

    def test_no_spurious_or_compressed_period(self):
        n=len(m.HEARTBEAT)
        row=dict(start=1,end=10_000_000_010,reads=[[1,3,64],[4,6,n],[7,10_000_000_007,n]])
        with patch.object(m,'OPEN_DIGEST',m.sha(b'X'*64)):
            stream=b'X'*64+m.HEARTBEAT*2
            m.check_heartbeats(row,stream)
            for invalid in (b'Z'+stream[1:],stream[:-1],stream+b'!'):
                with self.assertRaises(ValueError):m.check_heartbeats(row,invalid)
            row['reads'][-1][1]=100
            with self.assertRaises(ValueError):m.check_heartbeats(row,stream)

    def test_status_tracks_heap_conservation_not_instantaneous_usage(self):
        n=len(m.HEARTBEAT)
        row=dict(start=1,end=10_000_000_010,reads=[[2,4,n],[5,10_000_000_005,n]])
        other=m.HEARTBEAT.replace(b'65692',b'65708').replace(b'107816',b'107800')
        m.check_heartbeats(row,m.HEARTBEAT+other)
        for bad in [other.replace(b'65708',b'65709'),other.replace(b'0/0',b'0/1'),
                    other.replace(b'at_recv 0',b'at_recv 1'),other.replace(b'APP',b'AT+')]:
            with self.assertRaises(ValueError):
                m.check_heartbeats(row,m.HEARTBEAT+bad)

    def test_sustained_guard_does_not_ignore_a_first_byte(self):
        self.port.pre=b'!'
        with patch.dict(SPEC,quiet_ns=m.PASSIVE_NS):
            self.fail()
        sample=self.record()['quiet']
        self.assertGreaterEqual(sample['end']-sample['start'],8_000_000_000)

    def test_shortened_guard_replay_refused(self):
        with patch.dict(SPEC,quiet_ns=m.PASSIVE_NS):
            (self.out/'plan.json').write_bytes(m.d.json_bytes(SPEC))
            self.action()
            r=self.record()
            r['quiet']['end']=r['quiet']['start']+m.QUIET
            with self.assertRaises(ValueError):
                m.check_interval(r['quiet'],SPEC['quiet_ns'],0)

    def test_late_input(self):
        self.port.late=b'!'
        self.fail()
        self.assertEqual((self.out/'quiet.uart').read_bytes(), b'!')

    def test_signal_guard(self):
        self.fail(signals=(signal.SIGINT,))

    def test_slow_guard(self):
        self.port.lag=m.GUARD+1
        self.fail()

    def test_queue_busy(self):
        self.port.bad_gate=1
        self.fail()

    def test_queue_post(self):
        self.port.bad_gate=2
        self.fail(1)

    def test_short_write(self):
        self.port.status=8
        self.fail(1)
        self.assertEqual(self.record()['written'],8)
        self.assertIn(b'OK', (self.out/'response.uart').read_bytes())

    def test_would_block(self):
        self.port.status=-1
        self.fail(1)
        self.assertEqual(self.record()['write_errno'],11)

    def test_restore_failure(self):
        self.port.bad_restore=True
        self.fail(1)

    def test_timeout(self):
        self.port.rx=[]
        self.assertFalse(self.action()['uart']['isolated_ok'])
        self.assertEqual(self.port.calls,[m.TX])
        self.assertEqual((self.out/'response.uart').read_bytes(),b'')

    def test_ambiguous(self):
        for raw in (b'OK', b'OK\n', b'ERROR\r\n', b'OK\r\nOK\r\n', b'junk\r\nOK\r\n',
                    m.TX, b'AT+OTHER\rOK\r\n', b'OK\r\nERROR\r\n', b'\x00OK\r\n'):
            self.assertFalse(m.response(raw)['isolated_ok'])
        self.port.tail=b'ERROR\r\n'
        self.assertFalse(self.action()['uart']['isolated_ok'])

    def test_missing_echo_still_requires_ap1(self):
        self.port.rx=[b'\r\nOK\r\n']
        r=self.action()
        self.assertTrue(r['uart']['isolated_ok'])
        self.assertFalse(r['uart']['echo'] or r['command_receipt_verified'] or r['ap1_after_verified'])

    def test_raw_drift(self):
        self.action()
        with (self.out/'response.uart').open('ab') as f:f.write(b'!')
        with self.assertRaises(ValueError):self.verify()

    def test_tamper(self):
        self.action()
        original=self.record()
        for label in ('extra','overflow','truncated','stale','release','output','attempt','prewrite','guard'):
            r=copy.deepcopy(original)
            if label=='extra': r['calls']=2
            if label=='overflow':r['tail']=4097
            if label=='truncated':r['receive']['reads'].pop()
            if label=='stale':r['received']['stamp']=1
            if label=='release':r['unlocked']=False
            if label=='output':r['restored']=r['active']
            if label=='attempt':r['pid']+=1
            if label=='guard':r['pre_gate']['tx_pending']=1
            if label=='prewrite':r['prewrite']['live']['owners']['/dev/ttyUSB1']=[73]
            (self.out/'record.json').write_bytes(m.d.json_bytes(r))
            with self.assertRaises(ValueError): self.verify()


if __name__=='__main__':
    unittest.main(verbosity=2)
