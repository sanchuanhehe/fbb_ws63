"""No device I/O. Bind one RS02 trial to a retained failed control."""
import json
from unittest import TestCase
from unittest.mock import patch
import ft2_edge_window as w


class RestartBoundary(TestCase):
    def test_action_guard(self):
        for stage in ('freeze','install-g','idle','window','retired','retry'):
            with self.subTest(stage=stage),self.assertRaises(ValueError):
                w.run(stage)

    def test_bound_operators(self):
        self.assertEqual(w.release.BEFORE,w.ph.release.FULL)
        self.assertEqual(w.release.RESTORE,w.ph.release.INSTALL)
        self.assertEqual(w.release.PROBE['bytes'],248)
        self.assertEqual(w.release.LENGTH+304,w.release.SIZE)
        self.assertIs(w.paired_ops._paired_window.__globals__['base'],w.lane)
        self.assertIs(w.retired.__globals__['paired'],w.paired_ops.paired)
        for fn in (w.lane.freeze,w.lane.gate_t,w.lane.paired,w.paired_ops._paired_window,w.retired):
            self.assertEqual(fn.__globals__['W'],w.W)
            self.assertIs(fn.__globals__['o'],w.o)
        self.assertIs(w.lane.paired.__globals__['expected_t'],w.parent.expected_t)
        self.assertNotEqual(w.PROFILE,w.ph.PROFILE)
        self.assertEqual(w.sha(w.ph.ARM),w.PREV_ARM)

    def test_history(self):
        real=json.loads(w.release.read(w.REPORT,w.CONTROL))
        with patch.object(w.previous,'review',return_value=real):
            w.predecessor()
            for key in ('t_normal_exit','g_member_retired','t_two_drains_and_retired'):
                with patch.dict(real['lifecycle'],{key:False}),self.assertRaises(ValueError):
                    w.predecessor()

    def test_one_run(self):
        doc=dict(control_plan=w.ph.history.PLAN,control_ledger=w.ph.CONTROL,g_source=w.SOURCE,
                 source_phase_version=1,pcm_receive_cache_ms=60,interval_us=10000,
                 source_ms=[3000,3000],t_installs=0,iq_captures=0,retry=0,require=[])
        with patch.object(w.phase,'contract',return_value=doc):
            self.assertEqual(w.contract()['previous_result'],w.CONTROL)
            for k,v in [('source_ms',[1000,3000]),('retry',1),('t_installs',1),('iq_captures',1),
                        ('g_source',w.ph.SOURCE),('pcm_receive_cache_ms',40)]:
                with patch.dict(doc,{k:v}),self.assertRaises(ValueError):
                    w.contract()
