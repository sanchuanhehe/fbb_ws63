"""BODY restart admission is distinct from opaque, single and recovery scopes."""
import copy
import unittest
from unittest.mock import patch
from pcm_profile import periodic_body_profile,periodic_body_capture_profile,body_restart_policy,campaign_profile,cycle_tx_reject_policy
from test_periodic_body_capture import build


def restart_build(node=1):
    b=build(node)
    b.update(pcm_body_restart_version=1,pcm_restart_experiment=True,pcm_secure_experiment=True,
        parent_fresh_pair_experiment=True,pcm_layout_capture_experiment=True,
        pcm_retained_restart_version=1,pcm_secure_rebind_version=1,pcm_cycle_time_version=2,
        pcm_source_priority_version=1,pcm_tx_native_frontier_version=1,pcm_pre_tx_ingress_version=1,
        pcm_source_flush_version=1,pcm_body_task_service_version=1,pcm_post_phase_version=1,
        pcm_r1_failures_audit=True,pcm_rx_entry_version=2,pcm_rx_task_dispatch_version=1,pcm_tx_flush_version=1,
        pcm_body_timing_policy_version=2,pcm_body_host_budget_us=2000,pcm_rx_admission_trace_version=1,
        pcm_body_control_service_version=0,pcm_crypto_identity_cache_version=0,pcm_tx_block_start_version=0)
    from pcm_profile import service_timing_policy
    b['pcm_service_timing_policy']=service_timing_policy(True,body_periodic=True,body_host_us=2000)
    return b


class BodyRestart(unittest.TestCase):
    def test_native_checked_copy_uses_existing_ROM_boundary_in_retained_BODY(self):
        a=dict(restart_build(1),pcm_rx_checked_copy_version=1,pcm_native_rx_checked_copy=True)
        b=dict(restart_build(2),pcm_rx_checked_copy_version=1,pcm_native_rx_checked_copy=True)
        self.assertEqual(periodic_body_profile(a)['rx_checked_copy_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_rx_checked_copy_version',True),('pcm_rx_checked_copy_version',2),
                    ('pcm_rx_checked_copy_version',0),('pcm_native_rx_checked_copy',1),
                    ('pcm_native_rx_checked_copy',False),('pcm_body_restart_version',0)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':restart_build(2)})

    def test_retained_installed_identity_requires_its_own_checkpoint_scope(self):
        a=dict(restart_build(1),pcm_crypto_identity_cache_version=1,pcm_body_retained_identity_version=1)
        b=dict(restart_build(2),pcm_crypto_identity_cache_version=1,pcm_body_retained_identity_version=1)
        self.assertEqual(periodic_body_profile(a)['retained_identity_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_body_retained_identity_version',True),('pcm_body_retained_identity_version',0),
                    ('pcm_crypto_identity_cache_version',0),('pcm_body_restart_version',0)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':restart_build(2)})

    def test_explicit_retained_host_history_pairs_existing_owners(self):
        a=dict(restart_build(1),pcm_body_host_history_version=1,pcm_host_stage_version=1,pcm_host_history_version=1)
        b=dict(restart_build(2),pcm_body_host_history_version=1,pcm_host_stage_version=1,pcm_host_history_version=1)
        self.assertEqual(periodic_body_profile(a)['host_history_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_body_host_history_version',True),('pcm_body_host_history_version',2),
                    ('pcm_host_history_version',0),('pcm_host_stage_version',2),('pcm_body_restart_version',0)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':restart_build(2)})
        self.assertEqual(periodic_body_profile(restart_build(1))['host_history_version'],0)

    def test_explicit_secure_two_stream_scope_never_ordinary_acceptance(self):
        b=restart_build();self.assertEqual(periodic_body_profile(b)['body_restart_version'],1)
        e={'23121301':b,'23121305':restart_build(2)}
        periodic_body_capture_profile(e)
        with self.assertRaises(ValueError):campaign_profile(e)

    def test_explicit_three_seconds_keeps_retained_owner_and_duration_pair(self):
        from pcm_profile import service_duration_ms
        from body_fault_evidence import capture_profile as fault_profile
        def longer(node):
            return dict(restart_build(node),pcm_service_duration_version=3,pcm_duration_ms=3000)
        a,b=longer(1),longer(2)
        self.assertEqual(service_duration_ms(a),3000)
        self.assertEqual(periodic_body_profile(a)['source_duration_ms'],3000)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':restart_build(2)})
        for k,v in (('pcm_service_duration_version',2),('pcm_service_duration_version',True),
            ('pcm_duration_ms',1000),('pcm_duration_ms',3010),('pcm_duration_ms',3000.0),
            ('pcm_duration_explicit',False),('pcm_body_restart_version',0),('pcm_secure_experiment',False),
            ('pcm_recovery_experiment',True),('pcm_receive_cache_ms',20)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):campaign_profile({'23121301':a,'23121305':b})
        with self.assertRaises(ValueError):fault_profile({'23121301':dict(a,pcm_rx_identity_diag_version=2,
            pcm_tx_checked_copy_experiment=True,pcm_recovery_experiment=False),'23121305':dict(b,
            pcm_rx_identity_diag_version=2,pcm_tx_checked_copy_experiment=True,pcm_recovery_experiment=False)})

    def test_three_seconds_build_uses_existing_duration_only_after_exact_scope(self):
        import contextlib,io,json,sys,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        recipe=json.loads((Path(__file__).parent/'configs/pcm-rx-diagnostic-prefix.json').read_text())['arguments']
        flags=['--control-node','1']+recipe
        flags[flags.index('--pcm-duration-ms')+1]='3000'
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),patch.object(
            build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate']+flags):
            with self.assertRaises(Reached):build_audio.main()
        for altered in (flags+['--pcm-recovery'],[x for x in flags if x!='--pcm-restart'],
            [x if x!='3000' else '3010' for x in flags]):
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),patch.object(
                sys,'argv',['build','rejected']+altered),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
                self.assertFalse((Path(folder)/'artifacts').exists())

    def test_restart_source_declaration_is_not_inferred_from_observation_window(self):
        from pcm_restart_evidence import restart_observation
        raw=b'[AUDIOPCM] INIT restart=1 duration_us=3000000\n'
        self.assertFalse(restart_observation(raw,1)['checks']['advertised'])
        self.assertTrue(restart_observation(raw,1,duration_ms=3000)['checks']['advertised'])
        for v in (True,3000.0,3010,60000):
            with self.assertRaises(ValueError):restart_observation(raw,1,duration_ms=v)
        self.assertFalse(all(restart_observation(raw,1,duration_ms=3000)['checks'].values()))

    def test_sustained_capture_requires_exact_30s_and_enough_time_for_both_streams(self):
        import contextlib
        import io
        import json
        from pathlib import Path
        import sys
        import tempfile
        import control_campaign
        from pcm_restart_evidence import restart_observation
        from test_idle_timeout import IdleTimeoutEvidence
        from test_periodic_body_capture import frozen

        def longer(node):
            return dict(IdleTimeoutEvidence.cancel_build(node),pcm_idle_timeout_version=0,
                        pcm_idle_cancel_observation_version=0,pcm_service_duration_version=4,
                        pcm_duration_ms=30000)

        a,b=longer(1),longer(2)
        self.assertEqual(periodic_body_profile(a)['source_duration_ms'],30000)
        self.assertEqual(periodic_body_capture_profile({'23121301':a,'23121305':b}),(10000,320,False))
        for key,value in (('pcm_normal_stop_version',0),('pcm_body_restart_version',True),
                          ('pcm_service_duration_version',3),('pcm_duration_ms',29990)):
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                periodic_body_profile(dict(a,**{key:value}))
        raw=b'[AUDIOPCM] BOOT restart=1 duration_us=30000000\n'
        self.assertTrue(restart_observation(raw,1,duration_ms=30000)['checks']['advertised'])
        self.assertFalse(restart_observation(raw,1,duration_ms=3000)['checks']['advertised'])

        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);paths,_=frozen(root)
            for build_path,manifest,node in zip(paths,(a,b),(1,2)):
                path=Path(build_path)/'manifest.json'
                path.write_text(json.dumps(json.loads(path.read_text())|manifest|{'control_node':node}))
            argv=['campaign','duration-test','--node1-build',paths[0],'--node2-build',paths[1],
                  '--periodic-body-capture','--seconds']
            with (patch.object(control_campaign,'ROOT',root),
                  patch.object(control_campaign,'Session',side_effect=RuntimeError('MODEL: no device IO')) as session,
                  patch.object(control_campaign,'analyze',return_value={'pass':False}),
                  contextlib.redirect_stderr(io.StringIO()),contextlib.redirect_stdout(io.StringIO())):
                with patch.object(sys,'argv',argv+['74']),self.assertRaises(SystemExit):
                    control_campaign.main()
                session.assert_not_called()
                with patch.object(sys,'argv',argv+['90']):
                    self.assertEqual(control_campaign.main(),1)
                session.assert_called_once()

    def test_single_encoding_revision_is_explicit_paired_and_not_an_RF_claim(self):
        b=dict(restart_build(),pcm_crypto_identity_encode_version=1)
        periodic_body_capture_profile({'23121301':b,'23121305':dict(restart_build(2),pcm_crypto_identity_encode_version=1)})
        for v in (True,2,'1',None):
            with self.assertRaises(ValueError):periodic_body_profile(dict(b,pcm_crypto_identity_encode_version=v))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':b,'23121305':restart_build(2)})
        self.assertFalse(periodic_body_profile(b)['full_acceptance'])

    def test_missing_declaration_and_unverified_modes_remain_closed(self):
        b=restart_build()
        for k,v in [('pcm_body_restart_version',True),('pcm_body_restart_version',0),
            ('pcm_retained_restart_version',0),('pcm_secure_experiment',False),
            ('pcm_body_host_budget_us',4000),('pcm_crypto_identity_cache_version',1),
            ('pcm_tx_block_start_version',1),('pcm_body_control_service_version',2),
            ('pcm_recovery_experiment',True),('pcm_sdu_bytes',640)]:
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(b,**{k:v}))

    def test_checked_copy_is_explicit_retained_BODY_only(self):
        b=restart_build();b['pcm_tx_checked_copy_experiment']=True
        self.assertTrue(periodic_body_profile(b)['checked_copy'])
        periodic_body_capture_profile({'23121301':b,'23121305':dict(restart_build(2),pcm_tx_checked_copy_experiment=True)})
        with self.assertRaises(ValueError):periodic_body_profile(dict(build(1),pcm_tx_checked_copy_experiment=True))
        for value in (1,'1',None):
            with self.assertRaises(ValueError):periodic_body_profile(dict(b,pcm_tx_checked_copy_experiment=value))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':b,'23121305':restart_build(2)})

    def test_diagnostic_revision_is_explicit_and_paired(self):
        b=dict(restart_build(),pcm_rx_identity_diag_version=2)
        self.assertEqual(periodic_body_profile(b)['rx_identity_diag_version'],2)
        periodic_body_capture_profile({'23121301':b,'23121305':dict(restart_build(2),pcm_rx_identity_diag_version=2)})
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':b,'23121305':restart_build(2)})
        for v in (True,0,'2',3):
            with self.assertRaises(ValueError):periodic_body_profile(dict(b,pcm_rx_identity_diag_version=v))

    def test_pair_cannot_mix_stream_counts(self):
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':restart_build(),'23121305':build(2)})

    def test_empty_or_single_session_log_cannot_prove_restart(self):
        from body_restart_evidence import observation
        for raw in (b'',b'[AUDIOPCM] END node=1 fault=0 received=100 consumed=100 irq=0\n'):
            q=observation(raw,restart_build(),1)
            self.assertFalse(q['observation_pass']);self.assertFalse(q['full_acceptance'])

    def test_failed_dispatch_keeps_other_components_and_strict_failure(self):
        from body_restart_evidence import observation
        failure=dict(selected=True,observation_pass=False,records=[],
            errors=['complete independently validated core populations required'],
            full_acceptance=False)
        # Only the failed sub-reader is modeled. The remaining actual readers
        # still reject absent evidence; this composition test grants no PCM
        # success. Retained real UART replay covers the complete integration.
        with patch('source_distribution_evidence.dispatch_observation',return_value=failure):
            q=observation(b'',restart_build(),1)
        self.assertFalse(q['observation_pass']);self.assertFalse(q['full_acceptance'])
        self.assertFalse(q['checks']['source_core_dispatch'])
        self.assertEqual(q['evidence_failure']['version'],1)
        self.assertEqual(q['evidence_failure']['component'],'source_core_dispatch')
        self.assertEqual(q['evidence_failure']['errors'],failure['errors'])
        for name in ('timing','samples','native','tail','legacy','streams'):
            self.assertIn(name,q)
        self.assertFalse(q['checks']['callback_crc'])

    def test_undeclared_dispatch_marker_cannot_become_a_media_pass(self):
        from body_restart_evidence import observation
        q=observation(b'[AUDIOPCM] CYCLE_CORE_DISPATCH broken\n',restart_build(),1)
        self.assertFalse(q['observation_pass']);self.assertFalse(q['full_acceptance'])
        self.assertFalse(q['checks']['source_core_dispatch'])
        self.assertEqual(q['evidence_failure']['component'],'source_core_dispatch')

    def test_public_refusal_identity_remains_separate_from_native_outcomes(self):
        from body_restart_evidence import observation
        from test_rx_wake_drain import build as dispatch_build
        selected=dict(dispatch_build(1),pcm_core_dispatch_version=1,
            pcm_source_core_entry_version=1,pcm_source_distribution_version=1)
        raw=(b'[AUDIOPCM] SOURCE_REJECT_SCOPE records=1 rejected=1 capacity=8 irq=0\n'
             b'[AUDIOPCM] SOURCE_ORIGIN generation=2 origin_us=6489307 pending=0 waiting=0 period_us=10000 irq=0\n'
             b'[AUDIOPCM] SOURCE_REJECT slot=0 generation=2 index=260 period_us=10000 result=-5 generated_us=9095521 attempted_us=9095527 observed_us=9095592 tx_used=2 credits=0 reference_result=-2 producer_us=0 due_us=0 irq=0\n'
             b'[AUDIOPCM] END node=1 fault=0 submitted=597 received=382 consumed=382 zero=214 bad=0 duplicate=0 rejected=1 irq=0\n')
        q=observation(raw,selected,1)
        r=q['public_source_rejections']
        self.assertEqual(q['public_source_rejection_version'],1)
        self.assertTrue(r['pass'])
        self.assertTrue(q['checks']['public_source_rejection_records'])
        self.assertEqual((r['rows'][0]['generation'],r['rows'][0]['index'],r['rows'][0]['result']),(2,260,-5))
        self.assertEqual(r['rows'][0]['nominal_to_generation_observation_us'],6214)
        self.assertFalse(q['observation_pass']);self.assertFalse(q['full_acceptance'])
        for bad in (raw.replace(b'SOURCE_REJECT slot=',b'MISSING slot='),
                    raw.replace(b'credits=0',b'credits=1'),
                    raw.replace(b'index=260',b'index=261')):
            with self.subTest(bad=bad):
                r=observation(bad,selected,1)
                self.assertFalse(r['checks']['public_source_rejection_records'])
                self.assertFalse(r['observation_pass'])
        # Do not reinterpret historical source-clock contracts from text alone.
        legacy=observation(raw,restart_build(),1)
        self.assertNotIn('public_source_rejections',legacy)

    def test_zero_public_refusals_keep_legacy_report_shape(self):
        from body_restart_evidence import observation
        raw=(b'[AUDIOPCM] SOURCE_REJECT_SCOPE records=0 rejected=0 capacity=8 irq=0\n'
             b'[AUDIOPCM] END node=1 fault=0 submitted=597 received=382 consumed=382 zero=214 bad=0 duplicate=0 rejected=0 irq=0\n')
        q=observation(raw,restart_build(),1)
        self.assertNotIn('public_source_rejections',q)
        self.assertNotIn('public_source_rejection_records',q['checks'])

    def test_legacy_byte_has_no_checked_marker_while_checked_requires_it(self):
        from body_restart_evidence import observation
        # Isolate this predicate without pretending the missing PCM/control
        # evidence can pass the complete two-stream observation.
        windows=b''.join(f'[AUDIOPCM] CYCLE_TIME version=2 index={i} parent=7 session=1 generation={i+1} request_us=10 start_us=20 end_us=30 period_us=10000 bytes=320 valid=1 frozen=1 scope=accepted-request-to-completed-STOP-local irq=0\n'.encode() for i in range(2))
        row=b'[AUDIOPCM] TX_COPY_SCOPE generation=7 checked=1 rejected=0 irq=0\n'
        for checked,raw,expected in ((False,windows,True),(False,windows+row,False),
            (True,windows,False),(True,windows+row,True),
            (True,windows+row.replace(b'generation=7',b'generation=8'),False),
            (True,windows+row+row,False),(False,windows+b'[AUDIOPCM] TX_COPY_SCOPE',False)):
            q=observation(raw,dict(restart_build(),pcm_tx_checked_copy_experiment=checked),1)
            self.assertEqual(q['checks']['declared_copy_backend'],expected)
            self.assertFalse(q['observation_pass']);self.assertFalse(q['full_acceptance'])

    def test_legacy_stays_single(self):
        self.assertEqual(body_restart_policy(build(1)),0)
        self.assertEqual(periodic_body_profile(build(1))['body_restart_version'],0)


class StoppedTxArchivePolicy(unittest.TestCase):
    def test_typed_paired_retirement_only(self):
        a=dict(restart_build(1),pcm_cycle_tx_reject_version=1);b=dict(restart_build(2),pcm_cycle_tx_reject_version=1)
        self.assertEqual(cycle_tx_reject_policy(a),1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        self.assertEqual(cycle_tx_reject_policy(restart_build()),0)
        for key,value in [('pcm_cycle_tx_reject_version',True),('pcm_cycle_tx_reject_version',2),('pcm_timed_restart_version',True),('pcm_body_restart_version',True),('pcm_body_restart_version',0),('pcm_cycle_time_version',0),('pcm_service_timing_experiment',False)]:
            broken=dict(a,**{key:value})
            with self.subTest(key=key),self.assertRaises(ValueError):cycle_tx_reject_policy(broken)
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':restart_build(2)})


if __name__=='__main__':unittest.main()
