"""Pure RS01 coordinator tests. Only temporary host files and a simulated paired collector."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import restart_slots_window as w

o=w.o


class Trial(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()/w.W.name
        self.root.mkdir()
        self.info=dict(plan_sha256='a'*64,t_result_sha256='b'*64)
        self.env=w.lane.window.__globals__
        self.enterContext(patch.dict(self.env,W=self.root,PROFILE='1'*64))
        self.enterContext(patch.object(w.deploy,'install',side_effect=AssertionError('hardware')))
        self.enterContext(patch.object(w.d,'owner_guard',side_effect=AssertionError('hardware')))
        self.enterContext(patch.object(w.o,'snapshot',side_effect=AssertionError('hardware')))

    def test_private_coordinator_and_fail_closed(self):
        self.assertEqual(w.old.W.name,'hi3372-restart-queue-20261228')
        self.assertIsNot(w.old.window.__globals__,self.env)
        self.assertIs(w.old.window.__code__,w.lane.window.__code__)
        self.assertIs(self.env['deploy'],w.deploy)
        self.assertIs(self.env['r'],w.r)
        self.assertIs(self.env['target'],w.target)
        self.assertIs(self.env['check'],w.check)
        self.assertEqual(self.env['INSTALL'].name,'hi3372-restart-slots-g-install-20261228')
        with patch.object(w,'PROFILE',None),patch.object(w,'BOUND','a'*64):
            self.assertRaises(ValueError,w.static)
        with patch.object(w,'BOUND',None):
            self.assertRaises(ValueError,w.static)
        for action in ('install','restore','idle','window','retry','reset','install-g'):
            self.assertRaises(ValueError,w.run,action)
        self.assertFalse(w.d.owner_guard.called or w.o.snapshot.called or w.deploy.install.called)

    def test_new_t_receipt_only(self):
        readback=self.root/'readback309'
        readback.mkdir()
        o.once(readback/'result.json',{'test':1})
        fresh=o.sha(readback/'result.json')
        prior=dict(confirmed=True,stop_callback=True,removal_callback=True,connection_seen=False,
                   authentication_events=0,primary_requests=0)
        t=dict(trial=self.root.name,serial=w.SERIAL,elf=w.tx.ELF,plan_sha256='c'*64,t_flash_sha256=w.tx.WHOLE,
               t_signed_sha256=w.tx.IMAGE,t_result_sha256=fresh,complete_readback=True,installs=0,ap1_reads=1,
               resets=0,fresh_boot_required=True,prior_t_quiet='fault_parked_not_reusable',prior_boot=prior,
               prior_normal_release=False,same_boot_reuse=False,prior_ap1='f'*64,prior_install='e'*64,
               prior_g_isolation='d'*64)
        with (patch.object(w,'static',return_value={}),patch.object(w,'BOUND','c'*64),
              patch.object(w,'W',self.root),patch.object(w.target,'verified_install',return_value=t)):
            result=w.contract()
            self.assertEqual(result['tx_psn_base'],[0,'first_unseen_start_plus_one_minus_anchor'])
            self.assertEqual(result['second_psn_base_range'],[300,65235])
            self.assertEqual(result['flash_range'],[0x2d000,0x156000])
            self.assertEqual(result['nominal_frames'],[300,300])
            self.assertEqual(result['ramp_offset'],[0,4])
            self.assertEqual(result['t_result_sha256'],fresh)
            for k,v in (('installs',1),('ap1_reads',2),('resets',1),('t_result_sha256',t['prior_ap1']),
                        ('same_boot_reuse',True),('fresh_boot_required',False),('prior_ap1',fresh)):
                with patch.dict(t,{k:v}):
                    self.assertRaises(ValueError,w.contract)

    def gate(self,stamp):
        stage=o.outdir(self.root,'boot')
        stage.mkdir()
        o.once(stage/'armed',stamp)
        o.once(stage/'tcl-preflight.json',dict(window=self.root.name,stage='before-init',armed_ns=stamp,
               flags=w.r.spec().name,signed=w.release.SIGNED,tcl_sha256='1'*64,
               plan_sha256=self.info['plan_sha256']))
        return stage

    def test_listener_scope_and_timeout(self):
        stage=self.gate(4)
        with patch.object(w.r,'armed'):
            with patch.object(w.old.time,'monotonic_ns',return_value=4+35*10**9):
                self.assertRaises(ValueError,w.lane.gate_t,self.info)
            with patch.object(w.old.time,'monotonic_ns',return_value=8):
                w.lane.gate_t(self.info)
                self.assertRaises(ValueError,w.lane.gate_t,self.info|dict(plan_sha256='b'*64))
                o.once(stage/'mode-g-start.json',{})
                self.assertRaises(ValueError,w.lane.gate_t,self.info)
        self.assertRaises(ValueError,w.lane.fresh)

    def test_one_paired_attempt(self):
        seen=[]
        def owner(root,key):
            self.assertEqual(root,self.root)
            (root/key).write_bytes(b'fixture')
        def g_observe(root,info):
            self.assertEqual(root,self.root)
            self.assertEqual(info,self.info)
            self.gate(w.old.time.monotonic_ns())
        def t_observe(out,state,gate,marker):
            gate()
            self.assertIs(marker,w.old.common.marker)
            self.assertEqual(out,self.root/'observe')
            self.assertEqual(state['installation'],self.root.name)
            self.assertEqual(state['installation_receipt'],self.info['t_result_sha256'])
            self.assertEqual(state['readback_sha256'],w.tx.WHOLE)
            self.assertEqual((state['window_seconds'],state['nominal_source_ms'],state['iq_captures']),
                             (42,[3000,3000],0))
            seen.append(state)
        with (patch.object(w.deploy,'owners',side_effect=owner),patch.object(w.o,'observe',side_effect=g_observe),
              patch.object(w.old.common,'capture_session',side_effect=t_observe),patch.object(w.r,'armed'),
              patch.dict(self.env,ready=lambda:self.info)):
            self.assertIsNone(w.lane.window()['normal_release'])
            self.assertRaises(ValueError,w.lane.window)
        self.assertEqual(len(seen),1)
        self.assertEqual(o.get(self.root/'observe-exits.json'),dict(fangge=0,ws63=0))

    def test_bad_t_cannot_authorize_probe(self):
        with patch.dict(self.env,paired=lambda:({},b'bad')),patch.object(w,'paired',return_value=({},b'bad')):
            self.assertRaises(ValueError,w.lane.retired)
            self.assertRaises(ValueError,w.review)
        w.o.snapshot.assert_not_called()


if __name__=='__main__':
    unittest.main()
