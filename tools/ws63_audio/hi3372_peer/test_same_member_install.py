"""Construct T receipts offline. No USB or subprocess operations."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import same_member_install as p


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        t,s = Path(tmp.name)/'t',Path(tmp.name)/'s'
        for name,path in (('TRIAL',t),('SETUP',s)):
            path.mkdir()
            m = patch.object(p,name,path)
            m.start()
            self.addCleanup(m.stop)
        data = p.canonical(p.plan())
        (t/'plan.json').write_bytes(data)
        (s/'t-plan.json').write_bytes(data)
        self.bound = p.sha(data)
        self.before,self.after = p.images()
        self.port = json.loads(p.read(p.old.TIMING.TRIAL/'flash309/metadata.json'))['flash'][2]

    def fake(self,index,nonce=None):
        step = p.STEPS[index]
        raw = self.before if index<2 else self.after
        out = p.TRIAL/step
        out.mkdir()
        nonce = nonce or str(index+1)*32
        tag,cmd,cfg = p.ap1_spec(step,self.bound,nonce)
        expected = p.d.t.ap1_read_command('23121309',{'application':(0x230000,0x19a000)},out,
                                         read_commands=('echo '+tag,))
        self.assertEqual(cmd,expected)
        self.assertEqual((out/'readback.cfg').read_bytes(),cfg)
        self.assertEqual(cfg.count(b'ws63_ap1_dump '),1)
        self.assertNotIn(b'reset',cfg)
        log = f'CODE_BEGIN=running\nDump image success!\n{tag}\nCODE_END=running\n'.encode()
        (out/'application.bin').write_bytes(raw)
        (out/'openocd.log').write_bytes(log)
        p.d.t.receipt(out/'command.json',cmd)
        p.d.t.receipt(out/'result.json',p.proof(step,self.bound,nonce,raw,raw,log,0))
        return out

    def test_guard_page_and_range(self):
        self.assertEqual(self.before[:0x198000],p.read(p.old.TIMING.TRIAL/'readback309/application.bin'))
        self.assertEqual(self.after[p.LENGTH:p.SPAN],b'\xff'*448)
        self.assertEqual(self.before[p.SPAN:],self.after[p.SPAN:])
        self.assertNotEqual(self.before[p.SPAN:],b'\xff'*4096)
        self.fake(2)
        self.assertTrue(p.command_check(p.STEPS[2],self.bound,self.after)['guard_page_matches'])

    def test_two_identical_images_distinct_stages_and_nonces(self):
        self.fake(0)
        with self.assertRaises(ValueError):
            p.transfer(self.bound,self.port)
        self.fake(1,'1'*32)
        with self.assertRaisesRegex(ValueError,'different preimages'):
            p.transfer(self.bound,self.port)

    def test_reject_prefix_only_or_nonrunning(self):
        self.fake(0)
        t = self.fake(1)
        (t/'application.bin').write_bytes(self.before[:0x198000])
        with self.assertRaises(ValueError):
            p.preimage(self.bound,self.before)
        (t/'application.bin').write_bytes(self.before)
        log = (t/'openocd.log').read_bytes().replace(b'END=running',b'END=halted')
        (t/'openocd.log').write_bytes(log)
        record = p.proof(p.STEPS[1],self.bound,'2'*32,self.before,self.before,log,0)
        self.assertFalse(record['observed_running'])
        p.d.t.receipt(t/'result.json',record)
        with self.assertRaises(ValueError):
            p.transfer(self.bound,self.port)

    def test_actual_package_and_command(self):
        self.fake(0)
        self.fake(1)
        meta = p.transfer(self.bound,self.port)
        self.assertEqual(meta['flash'][-1],str(p.BUILD/p.d.PKG))
        self.assertEqual([meta['application_begin'],meta['application_end']],[0x230000,0x3c9000])
        self.assertEqual(p.sha(Path(meta['flash'][-1]).read_bytes()),p.PACKAGE)
        self.assertEqual(len(set(meta['preimages'])),2)
        with self.assertRaises(ValueError):
            p.transfer(self.bound,self.port+'-changed')
        old = p.old.command(self.port,p.old.TIMING)
        with patch.object(p.old,'command',return_value=old), self.assertRaisesRegex(ValueError,'wrong transport'):
            p.transfer(self.bound,self.port)
        with self.assertRaises(ValueError):
            p.transfer('0'*64,self.port)

    def test_plan_mutation_and_alias_rejected(self):
        (p.SETUP/'t-plan.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):
            p.binding()
        with self.assertRaises(ValueError):
            p.ap1_spec('../preimage309',self.bound,'1'*32)


if __name__=='__main__':
    unittest.main()
