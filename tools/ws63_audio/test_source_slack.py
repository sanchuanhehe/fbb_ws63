"""Local objective selection only; no devices, RF, WCET or qualification."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from test_rx_controller_clock import candidate

class SourceSlack(unittest.TestCase):
    def test_t_preparation_grid_separate_from_host(self):
        from service_timing_evidence import preparation_grid_matches as matches
        raw=(b'[AUDIOPCM] SOURCE_PREP_GRID version=1 parent=7 generation=2 role=1 lead_us=1500 '
             b'scratch_us=500 prepare_us=18500 host_budget_us=20250 irq=0\r\n')
        values=[7,2,1,20000,25362,19000,18500,20250]
        self.assertTrue(matches(raw,*values))
        for k,v in enumerate((8,3,0,20001,28500,18999,18499,20251)):
            self.assertFalse(matches(raw,*values[:k],v,*values[k+1:]))
        for invalid in (b'',raw+raw,raw.replace(b'1500',b'1499'),raw.replace(b'irq=0',b'irq=1')):
            self.assertFalse(matches(invalid,*values))

    def test_typed_profile_and_paired_owner(self):
        a=dict(candidate(1),pcm_prepared_tx_first_version=1,pcm_source_slack_version=1)
        b=dict(candidate(2),pcm_prepared_tx_first_version=1,pcm_source_slack_version=1)
        self.assertEqual(periodic_body_profile(a)['source_slack_version'],1)
        periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
        self.assertNotIn('source_slack_version',periodic_body_profile(dict(a,pcm_source_slack_version=0)))
        for k,v in (('pcm_source_slack_version',True),('pcm_source_slack_version',3),('pcm_prepared_tx_first_version',0),
                    ('pcm_relay_source_version',0),('pcm_defer_source_arm_version',1),('pcm_publish_atomic_version',1),
                    ('pcm_tx_controller_first_version',1),('pcm_internal_handoff_version',1)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2,pcm_source_slack_version=0)})

    def test_cold_policy_requires_exact_owner_mode_and_no_false_bound(self):
        from service_timing_evidence import source_phase_policy_matches as matches
        raw=b'[AUDIOPCM] SOURCE_PHASE_POLICY version=1 parent=7 generation=2 objective=max-slack window=unchanged absolute_period=1 bound_verified=0 irq=0\r\n'
        self.assertTrue(matches(raw,7,2,1));self.assertTrue(matches(b'',7,2,0))
        self.assertFalse(matches(raw,7,2,0));self.assertFalse(matches(b'',7,2,1));self.assertFalse(matches(raw+raw,7,2,1))
        for a,b in ((b'parent=7',b'parent=8'),(b'generation=2',b'generation=1'),(b'unchanged',b'extended'),
                    (b'bound_verified=0',b'bound_verified=1'),(b'irq=0',b'irq=1'),(b'max-slack',b'latest')):
            self.assertFalse(matches(raw.replace(a,b),7,2,1))
        for bad in (True,4,'1'):
            with self.assertRaises(ValueError):matches(raw,7,2,bad)

    def test_version2_exclusion_marker_and_historical_v1_are_distinct(self):
        from service_timing_evidence import source_phase_policy_matches as matches
        raw=b'[AUDIOPCM] SOURCE_PHASE_POLICY version=2 parent=7 generation=2 objective=max-slack window=unchanged absolute_period=1 bound_verified=0 previous_rx_before_us=1000 previous_rx_after_us=3137 grace_us=2000 irq=0\r\n'
        self.assertTrue(matches(raw,7,2,2,1000,3137));self.assertFalse(matches(raw,7,2,1))
        reserved=raw.replace(b'version=2',b'version=3')
        self.assertTrue(matches(reserved,7,2,3,1000,3137))
        self.assertFalse(matches(reserved,7,2,2,1000,3137))
        self.assertFalse(matches(raw,7,2,3,1000,3137))
        self.assertFalse(matches(reserved.replace(b'grace_us=2000',b'grace_us=500'),7,2,3,1000,3137))
        self.assertFalse(matches(reserved,7,2,3,1000,1637))
        self.assertFalse(matches(raw,7,2,2));self.assertFalse(matches(raw,7,2,2,1000,3138))
        for field in (b'previous_rx_before_us=1000',b'grace_us=2000'):
            self.assertFalse(matches(raw.replace(field,b''),7,2,2,1000,3137))
        self.assertEqual(periodic_body_profile(dict(candidate(1),pcm_prepared_tx_first_version=1,pcm_source_slack_version=2))['source_slack_version'],2)

    def test_explicit_CLI_is_isolated_before_any_build(self):
        import build_audio
        args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node','1',*args,'--pcm-source-slack']):
            with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-source-slack'],[v for v in args if v!='--pcm-prepared-tx-first']+['--pcm-source-slack'],
                    [*args,'--pcm-defer-source-arm','--pcm-source-slack'],[*args,'--pcm-publish-atomic','--pcm-source-slack']):
            with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()

if __name__=='__main__':unittest.main()
