"""Public standard-derived PID vectors, no live state."""
from struct import pack_into
from unittest import TestCase,main
import ft2_read
from ft2_sync64 import read_sed


class F2P2(TestCase):
    def setUp(self):
        self.raw=r=bytearray(ft2_read.HEADER.pack(0x32503246,9,1,162,8,15,15,15)+bytes(80))
        self.install=a=bytearray(256)
        self.samples=m=bytearray(320)
        pack_into('<8I',a,0,0x31435349,1,256,9,1,162,4,0)
        # Fixture PID 0x123456 from test_iob_syncword.c. The event is not in F2P2.
        for i,k in enumerate((0,0,1,32)):
            pack_into('<I8H',r,16+i*20,0x531017c3,*([0x4101,0x5a,0x4000,0x800]*2))
            pack_into('<QQ5I12xHH4B',a,32+i*56,10*i+1,10*i+7,k,20+i,20+i,0x89ab5678,
                      0x34cfaee9,0x0f00,0x0f00,0,1,1,0)
            pack_into('<I',m,i*80,20+i)
    def read(self,pid=0x123456):
        return read_sed(self.raw,self.install,self.samples,generation=9,pid=pid)
    def test_known(self):
        r=self.read()
        self.assertTrue(r['complete'] and r['sync64_matches_pid'] and not r['txpd_observed'])
        self.assertEqual([row['event'] for row in r['rows']],[20,21,22,23])
        self.assertEqual({row['child_sync64'] for row in r['rows']},{0x531017c334cfaee9})
        self.assertIsNone(self.read(None)['sync64_matches_pid'])
        self.assertFalse(self.read(None)['complete'])
        self.assertFalse(self.read(0x654321)['complete'])
        for pid in (True,0,0xffffff,0x1000000,-1):
            with self.assertRaises(ValueError):self.read(pid)
        with self.assertRaises(ValueError):
            ft2_read.read_sed(self.raw,self.install,self.samples,generation=9)
        self.raw[3]=0x31
        with self.assertRaises(ValueError):self.read()
    def test_every_bit(self):
        for i in range(4):
            for bit in range(64):
                buf,j=(self.install,32+56*i+32) if bit<32 else (self.raw,16+20*i)
                j+=bit%32//8
                buf[j]^=1<<(bit%8)
                self.assertFalse(self.read()['complete'])
                buf[j]^=1<<(bit%8)
    def test_stale_and_inconsistent(self):
        for b,k in ((self.raw,4),(self.raw,15),(self.raw,14),(self.raw,13),(self.raw,16+4),
                    (self.install,28),(self.install,32+20),(self.install,32+24),
                    (self.install,32+28),(self.install,32+49),(self.install,32+51),
                    (self.install,32+16),(self.samples,0),(self.samples,80)):
            b[k]^=1
            try:
                try:r=self.read()
                except ValueError:continue
                self.assertFalse(r['complete'])
            finally:b[k]^=1
        self.assertTrue(self.read()['complete'])
        self.install[32+56:32+56+8]=(5).to_bytes(8,'little')
        self.assertFalse(self.read()['complete'])
    def test_failed_read(self):
        self.raw[15]&=~4
        self.install[28]=1
        self.install[32+2*56+53:32+2*56+56]=bytes([0,0,3])
        q=self.read()
        self.assertFalse(q['complete'])
        self.assertIsNone(q['rows'][2]['matches_pid'])
        self.assertEqual(q['rows'][2]['reason'],3)
        self.assertTrue(q['rows'][3]['associated'])
        self.assertIsNone(read_sed(bytes(96),bytes(256),bytes(320),generation=1)['complete'])
        with self.assertRaises(ValueError):
            read_sed(bytes(96),self.install,self.samples,generation=9)
    def test_rejected_modes(self):
        for i in range(4):
            for j in (20,28):
                pack_into('<H',self.raw,20*i+j+2,0x7b)
        self.assertTrue(self.read()['sync64_matches_pid'])
        self.assertFalse(self.read()['complete'])
        self.assertFalse(self.read()['p0_fields_at_all_points'])
        for i in range(4):
            for j in (20,28):pack_into('<H',self.raw,20*i+j+6,0)
        with self.assertRaises(ValueError):self.read()

if __name__=='__main__':main()
