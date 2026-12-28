"""Host-only checks. No port, reset, probe or external process."""
from pathlib import Path
from dataclasses import replace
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
        self.assertRaises(ValueError,b.command,'/dev/ttyUSB3',b.ARCHIVED)
        self.assertIn('adapter serial 23121309;',b.command('/dev/ttyUSB4',b.ARCHIVED)[0][6])
        with patch.object(b,'PACKAGE',b.IMAGE):
            self.assertRaises(ValueError,b.images)

    def test_no_retry(self):
        with tempfile.TemporaryDirectory() as t, patch.object(b,'TRIAL',Path(t)), \
                patch.object(b,'binding',return_value=self.bound), \
                patch.object(b,'guard',side_effect=AssertionError('hardware reached')):
            (b.TRIAL/'flash309').mkdir()
            for step in ('install','preimage'):
                self.assertRaises(ValueError,b.execute,step)


class TimingInstall(unittest.TestCase):
    def test_install_to_last_boundary(self):
        # Exercise execute() itself. Both probe operations are mocked, the real
        # package, plans, hashes and command arguments are still checked.
        class AtTransfer(Exception):
            pass
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            t = replace(b.TIMING,TRIAL=root/'candidate',SETUP=root/'setup')
            with patch.object(b,'TIMING',t), patch.object(b,'guard') as guard, \
                    patch.object(b,'ap1') as ap, patch.object(b,'serial_target',return_value='/dev/ttyUSB4'), \
                    patch.object(b.d.rf,'mapping'), patch.object(b.d,'_serial_transfer',side_effect=AtTransfer) as send:
                pre = b.apdir(True,t)
                pre.mkdir(parents=True)
                t.SETUP.mkdir()
                plan = b.canonical(b.plan(t))
                (t.SETUP/'install-plan.json').write_bytes(plan)
                (t.TRIAL/'plan.json').write_bytes(plan)
                bound = b.binding(t)
                raw = b.images(t)[0]
                (pre/'application.bin').write_bytes(raw)
                nonce = 'b'*32
                tag = b.ap1_command(True,bound,nonce,t)[0]
                log = ('CODE_BEGIN=running\nDump image success!\n'+tag+'\nCODE_END=running\n').encode()
                (pre/'result.json').write_bytes(b.canonical(b.proof(True,bound,nonce,raw,raw,log,0,t)))
                actual = b.flash_record(bound,'/dev/ttyUSB4',t)
                stale = b.flash_record(bound,'/dev/ttyUSB4',b.ARCHIVED)
                for change in [stale, *({k:v} for k,v in stale.items() if v!=actual[k]),
                               {'serial':'23121305'},{'application_end':0x3c8000},
                               {'flash':actual['flash'][:2]+['/dev/ttyUSB3']+actual['flash'][3:]}]:
                    with self.subTest(fields=list(change)), \
                            patch.object(b,'flash_record',return_value=actual|change):
                        self.assertRaises(ValueError,b.execute,'install',t)
                        self.assertFalse((t.TRIAL/'flash309').exists())
                        send.assert_not_called()
                self.assertRaises(AtTransfer,b.execute,'install',t)
                send.assert_called_once_with(t.TRIAL/'flash309', dict(actual,phase='prepared',terminal=False))
                self.assertEqual(send.call_args.args[1]['flash'][-1],str(t.BUILD/b.d.PKG))
                guard.assert_called_with(bound,t)
                ap.assert_called_with(True,bound,raw,t=t)
                self.assertRaises(ValueError,b.execute,'install',t)
                self.assertEqual(send.call_count,1)

    def test_operator_preflight(self):
        # The intervening release changed only the observer pin in the deployer.
        old = b.read(b.V8_OPERATOR.with_name('deploy_309.py'),
                     'e2217070f5127733af33bb4c5b06597cfb0bc4da12bde0b916365b4bd2942a5e')
        new = b.read(b.prev.PEER/'deploy_309.py',b.verify_timing_operators())
        delta = [(x,y) for x,y in zip(old.splitlines(),new.splitlines(),strict=True) if x!=y]
        self.assertEqual(len(delta),1)
        self.assertTrue(all(b"hi3372_peer/observe_309.py" in x for x in delta[0]))
        with patch.dict(b.d.PINS,{b.prev.PEER/'observe_309.py':'0'*64}), \
                patch.object(b.d,'owner_guard',side_effect=AssertionError('device reached')):
            self.assertRaises(ValueError,b.plan,b.TIMING)

    def test_parent_and_tail(self):
        t = b.TIMING
        old,new = b.images(t)
        self.assertEqual(old,b.images()[1])
        self.assertEqual((len(new),len(new[b.SPAN:])),(0x198000,4096))
        self.assertEqual(new[b.SPAN:],old[b.SPAN:])
        self.assertEqual(new[t.LENGTH:b.SPAN],b'\xff'*256)
        plan = b.plan(t)
        self.assertEqual(plan['preimage'], b.WHOLE)
        self.assertEqual(plan['application_scope'],[0x230000,0x3c7000])
        self.assertEqual((plan['installs'],plan['retries'],plan['iq_captures']),(1,0,0))
        self.assertEqual(plan['prior_duplex'],b.PAIRED)
        self.assertNotIn('quarantine',plan)

    def test_distinct_readback(self):
        t = b.TIMING
        token = b.sha(b.canonical(b.plan(t)))
        nonce = 'a'*32
        for pre,image in zip((True,False),b.images(t)):
            tag,cmd,cfg = b.ap1_command(pre,token,nonce,t)
            self.assertTrue(tag.startswith('BMIC_TIMING_'))
            self.assertEqual(cfg.count(b'0x230000 0x198000'),1)
            self.assertIn(str(b.apdir(pre,t)).encode(),cfg)
            self.assertNotIn(str(b.TRIAL).encode(),cfg)
            self.assertNotIn(b' reset',cfg)
            log = ('CODE_BEGIN=running\nDump image success!\n'+tag+'\nCODE_END=running\n').encode()
            def proof(data, log=log):
                return b.proof(pre,token,nonce,image,data,log,0,t)
            good = proof(image)
            self.assertEqual(good['signed_image_length'], b.LENGTH if pre else t.LENGTH)
            self.assertTrue(all(good[k] for k in ('erased_pad','preserved_page',
                                                   'cpu_running_before_and_after','whole_range_matches')))
            self.assertFalse(proof(image,log.replace(b'BMIC_TIMING_',b'BMIC_INPUT_'))['cpu_running_before_and_after'])
            for j in (0,good['signed_image_length'],b.SPAN,b.TOTAL-1):
                data = bytearray(image)
                data[j] ^= 1
                self.assertFalse(proof(data)['whole_range_matches'])

    def test_profile_cannot_be_selected_by_path(self):
        self.assertRaises(ValueError,b.images,b.Timing())
        self.assertRaises(ValueError,b.guard,'a'*64)
        self.assertRaises(ValueError,b.command,'/dev/ttyUSB3',b.TIMING)
        reset,flash = b.command('/dev/ttyUSB4',b.TIMING)
        self.assertEqual(flash[-1],str(b.TIMING.BUILD/b.d.PKG))
        self.assertIn('adapter serial 23121309;',reset[6])
        with patch.object(b,'PAIRED','0'*64):
            self.assertRaises(ValueError,b.plan,b.TIMING)

    def test_attempt_exists(self):
        with patch.object(b,'binding',return_value='e'*64), patch.object(b.d,'absent',side_effect=ValueError('used')), \
             patch.object(b,'guard',side_effect=AssertionError('device reached')):
            for op in ('preimage','install'):
                self.assertRaisesRegex(ValueError,'used',b.execute,op,b.TIMING)


if __name__=='__main__':
    unittest.main()
