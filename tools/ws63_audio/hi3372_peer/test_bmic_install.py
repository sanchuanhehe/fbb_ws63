"""Host-only checks. No port, reset, probe or external process."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bmic_install as b


class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old,cls.new = b.images()
        cls.bound = b.sha(b.canonical(b.plan()))
        cls.nonce = '8'*32

    def test_new_size_and_retained_tail(self):
        self.assertEqual(len(self.new),b.TOTAL)
        self.assertEqual(self.new[b.LENGTH:b.SPAN],b'\xff'*1536)
        self.assertEqual(self.new[b.SPAN:],self.old[b.SPAN:])
        self.assertNotEqual(self.old[b.SPAN:],b'\xff'*4096)
        self.assertEqual(b.plan()['installs'],1)

    def test_cfg_matches_operator(self):
        with tempfile.TemporaryDirectory() as t, patch.object(b,'TRIAL',Path(t)):
            for pre in (True,False):
                out = b.apdir(pre)
                out.mkdir()
                tag,cmd,cfg = b.ap1_command(pre,self.bound,self.nonce)
                self.assertEqual(cmd,b.d.t.ap1_read_command(b.SERIAL,{'application':(0x230000,0x198000)},
                                                           out,read_commands=('echo '+tag,)))
                self.assertEqual(cfg,(out/'readback.cfg').read_bytes())
                self.assertNotIn(b' reset',cfg)
                self.assertEqual(cfg.count(b'ws63_ap1_dump'),1)

    def evidence(self,data,*,end='running',rc=0,n=1):
        tag = b.ap1_command(False,self.bound,self.nonce)[0]
        text = 'CODE_BEGIN=running\nDump image success!\n'+(tag+'\n')*n+'CODE_END='+end+'\n'
        return b.proof(False,self.bound,self.nonce,self.new,data,text.encode(),rc)

    def test_corrupted_regions(self):
        for i,key in [(0,'same_signed_image'),(b.LENGTH-1,'same_signed_image'),
                      (b.LENGTH,'erased_pad'),(b.SPAN-1,'erased_pad'),
                      (b.SPAN,'preserved_page'),(b.TOTAL-1,'preserved_page')]:
            data = bytearray(self.new)
            data[i] ^= 1
            p = self.evidence(data)
            self.assertFalse(p[key])
            self.assertFalse(p['whole_range_matches'])

    def test_wrong_markers(self):
        self.assertTrue(self.evidence(self.new)['cpu_running_before_and_after'])
        for changes in (dict(end='halted'),dict(n=0),dict(n=2),dict(rc=1)):
            self.assertFalse(self.evidence(self.new,**changes)['cpu_running_before_and_after'])

    def test_foreign_probe_or_package(self):
        self.assertRaises(ValueError,b.command,'/dev/ttyUSB3')
        self.assertIn('adapter serial 23121309;',b.command('/dev/ttyUSB4')[0][6])
        with patch.object(b,'PACKAGE',b.IMAGE):
            self.assertRaises(ValueError,b.images)

    def test_no_retry(self):
        with tempfile.TemporaryDirectory() as t, patch.object(b,'TRIAL',Path(t)), \
                patch.object(b,'binding',return_value=self.bound), \
                patch.object(b,'guard',side_effect=AssertionError('hardware reached')):
            (b.TRIAL/'flash309').mkdir()
            for step in ('install','preimage'):
                self.assertRaises(ValueError,b.execute,step)


if __name__=='__main__':
    unittest.main()
