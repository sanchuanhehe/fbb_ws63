"""Offline contract checks. No board entry is invoked even with real installation receipts."""
from unittest import TestCase
from unittest.mock import patch
import json
import ft2_p0_window as w


class FixedPair(TestCase):
    def test_no_device_actions_on_import(self):
        for stage in ('freeze','install-g','idle','window','retired','unknown'):
            with self.assertRaises(ValueError):
                w.run(stage)

    def test_owners(self):
        self.assertEqual(w.READY,{'operator.tcl','plan.json','hi3372-boot-records'})
        self.assertEqual(w.OBSERVED-w.READY,
            {'observe','observed-3372','owners-before.log','owners-after.log','observe-exits.json','observe-attempt'})
        self.assertEqual(w.paired_ops._paired_window.__globals__['READY'],w.READY)
        self.assertEqual(w.paired_ops.paired.__globals__['OBSERVED'],w.OBSERVED)
        self.assertIs(w.retired.__globals__['paired'],w.paired_ops.paired)
        for f in (w.lane.freeze,w.lane.gate_t,w.lane.paired,w.paired_ops._paired_window,w.retired):
            self.assertEqual(f.__globals__['W'],w.W)
            self.assertIs(f.__globals__['o'],w.o)
        self.assertIs(w.paired_ops._paired_window.__globals__['base'],w.lane)
        self.assertNotEqual(w.W,w.t.TRIAL)
        self.assertNotEqual(w.paired_ops.paired.__globals__['PLAN'],w.turn.PLAN)

    def test_t_identity(self):
        p=w.lane.expected_t(dict(t_result_sha256='receipt',plan_sha256='plan'))
        self.assertIs(w.lane.paired.__globals__['expected_t'],w.lane.expected_t)
        self.assertEqual(p['installation'],w.t.TRIAL.name)
        self.assertEqual(p['installation_receipt'],'receipt')
        self.assertEqual(p['image'],w.t.RELEASE['signed'])
        self.assertEqual(p['window_seconds'],60)
        self.assertEqual(p['nominal_source_ms'],[3000,3000])
        self.assertIsNone(p['source_seconds'])
        self.assertEqual(p['iq_captures'],0)
        self.assertEqual(p['serial'],'23121309')
        self.assertEqual(w.TX.sha(b''),w.release.sha(b''))

    def test_prior_and_hardware_fields(self):
        self.assertEqual(w.static(),w.deploy.fixed())
        with patch.object(w,'TCL',w.r.SOURCE),patch.object(w,'PLAN',w.prev.PLAN), \
             patch.object(w.t,'evidence_files',return_value=set()):
            seal=w.seal().decode()
            self.assertIn(str(w.deploy.g.LOADER),seal)
            self.assertIn(str(w.deploy.g.OWNERS),seal)
        self.assertEqual(w.t.sha(w.r.program()),w.PROFILE)
        self.assertEqual(w.P0['frame'],1)  # FT2 enum
        self.assertEqual(w.P0['flush'],1)
        self.assertEqual(w.P0['slots'],[11,11])
        self.assertEqual(w.P0['mcs'],6)
        self.assertEqual(w.P0['pilot'],0)
        for k,v in [('pilot',2),('flush',2),('mcs',10)]:
            with self.subTest(key=k),patch.dict(w.P0,{k:v}),self.assertRaises(ValueError):
                w.static()

    def test_missing_t_exit_never_snapshots(self):
        env=w.retired.__globals__
        with patch.object(w.o,'snapshot',side_effect=AssertionError('must not touch AP0')) as snap:
            for raw in (b'',b'[Connected]\n[Disconnected]\n',b'REPORT_EMIT_END'):
                with patch.dict(env,paired=lambda:({},raw)),self.assertRaises(ValueError):
                    w.retired()
            snap.assert_not_called()

    def test_no_silent_plan_drift(self):
        row=json.loads(w.prev.PLAN.read_bytes())
        pins=w.deploy.fixed()
        t=w.t.RELEASE
        installed=dict(source=t['source'],elf=t['elf'],t_result_sha256='result',read_scope=t['read_scope'])
        with patch.object(w,'static',return_value=pins),patch.object(w,'installation'), \
             patch.object(w.t,'verified_install',return_value=installed), \
             patch.object(w,'sha',return_value='identity'),patch.object(w.release,'read',return_value=json.dumps(row)) as old:
            p=w.contract()
            for k in ('opens','starts','stops','releases','rounds','retry','nominal_frames','interval_us',
                      'receive_first_us','pcm_receive_cache_ms','delivery_min_per_mille','tx_psn_base'):
                self.assertEqual(p[k],row[k])
            self.assertEqual(p['local_dispatch_limit_us'],2000)
            self.assertEqual(p['controller_sha256'],w.r.CONTROLLER)
            self.assertFalse(p['performance_eligible'])
            self.assertNotIn('extension_sha256',p)
            self.assertEqual(p['previous_sha256'],w.release.BEFORE)
            self.assertEqual(p['t_plan_sha256'],w.BOUND)
            for k,v in [('retry',1),('protection','off'),('pcm_bytes',323),('starts',1)]:
                old.return_value=json.dumps(row|{k:v})
                with self.subTest(key=k),self.assertRaises(ValueError):
                    w.contract()
