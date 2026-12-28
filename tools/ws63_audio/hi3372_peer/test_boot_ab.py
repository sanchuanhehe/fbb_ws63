"""Transport tests. Only local ELF, binary fixtures and generated OpenOCD text."""
import dataclasses
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import boot_ab as ab

class BoundPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a,cls.b=map(ab.profile,ab.TRIALS)
        cls.port=ab.get(ab.old.TIMING.TRIAL/'flash309/metadata.json')['flash'][2]

    def test_entire_interval(self):
        self.assertEqual(self.a.after,self.b.before)
        self.assertEqual(self.a.ap.after,'1f9325be56173cb9d98f750a14f1950306b08692f344689f5029d00380feb163')
        self.assertEqual(self.b.ap.after,'0248004429ba391509585204ff052eae86bafb72958d80115683794b9195607a')
        self.assertEqual(self.b.after[ab.SPAN-64:ab.SPAN],b'\xff'*64)
        self.assertEqual(self.b.after[ab.SPAN:],self.a.before[ab.SPAN:])

    def test_profiles(self):
        c=ab.contract()
        self.assertEqual([i['sle_only_boot_version'] for i in c['order']],[0,2])
        self.assertEqual(c['dual_iq']['manual_db'],[40,0])
        self.assertEqual((c['arm_rounds'],c['retry'],c['source_frames'],c['protected']),(1,0,300,True))
        with self.assertRaises(ValueError):
            ab.arm(ab.shared.TRIAL)

    def test_each_ap1_transcript(self):
        tag_set=set()
        with tempfile.TemporaryDirectory() as root:
            for p in self.a,self.b:
                trial=Path(root)/p.TRIAL.name
                for n,step in enumerate(ab.STEPS):
                    folder=trial/step
                    folder.mkdir(parents=True)
                    target=dataclasses.replace(p.ap,trial=trial)
                    marker,cmd,cfg=ab.shared.ap1_spec(step,'1'*64,'2'*32,target=target)
                    tag_set.add(marker)
                    actual=ab.d.t.ap1_read_command(ab.SERIAL,{'application':(0x230000,0x19a000)},
                                                 folder,read_commands=('echo '+marker,))
                    self.assertEqual((cmd,cfg),(actual,(folder/'readback.cfg').read_bytes()))
                    self.assertNotIn(b'reset',cfg)
                    x=p.after if n==2 else p.before
                    log=f'CODE_BEGIN=running\nDump image success!\n{marker}\nCODE_END=running\n'.encode()
                    def proof(y,lines):
                        return ab.shared.proof(step,'1'*64,'2'*32,x,y,lines,0,target=target)
                    r=proof(x,log)
                    self.assertTrue(r['observed_running'] and r['whole_range_matches'])
                    self.assertEqual(r['previous_verified_prefix'],n!=2)
                    self.assertFalse(proof(x[:-1],log)['guard_page_matches'])
                    self.assertFalse(proof(x,log*2)['observed_running'])
        self.assertEqual(len(tag_set),6)

    def test_actual_argv_and_stale_package(self):
        for p in (self.a,self.b):
            with patch.object(ab,'preimages',return_value=[{},{}]):
                action=ab.transfer(p,'1'*64,self.port)
                self.assertEqual(action['flash'][-1],str(p.BUILD/ab.d.PKG))
                self.assertEqual(action['application_end'],0x3c7000)
                with patch.object(ab.old,'command',return_value=ab.old.command(self.port,ab.old.TIMING)):
                    with self.assertRaisesRegex(ValueError,'wrong 309 transfer'):
                        ab.transfer(p,'1'*64,self.port)

    def test_operator_inputs(self):
        with tempfile.TemporaryDirectory() as root,patch.object(ab,'FROZEN',Path(root)/'pair.json'):
            ab.once(ab.FROZEN,ab.contract())
            seal=ab.seal().decode()
            self.assertEqual(len(seal.splitlines()),len(set(seal.splitlines())))
            self.assertIn(str(ab.G.PACK/'restore.fwpkg'),seal)
            for p in self.a,self.b:
                self.assertIn(str(p.BUILD/ab.d.PKG),seal)
            with self.assertRaises(FileExistsError):
                ab.once(ab.FROZEN,{})

    def test_scope_rejections(self):
        wrong=dataclasses.replace(self.b.ap,tag='RETAIN; reset')
        with self.assertRaises(ValueError):
            ab.shared.ap1_spec(ab.STEPS[0],'1'*64,'2'*32,target=wrong)
        with self.assertRaises(ValueError):
            ab.shared.command_check(ab.STEPS[-1],'1'*64,self.a.after,target=self.b.ap)


if __name__=='__main__':
    unittest.main()
