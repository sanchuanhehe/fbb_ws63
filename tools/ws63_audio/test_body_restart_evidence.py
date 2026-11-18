"""BODY restart admission is distinct from opaque, single and recovery scopes."""
import copy
import unittest
from pcm_profile import periodic_body_profile,periodic_body_capture_profile,body_restart_policy,campaign_profile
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
    def test_explicit_secure_two_stream_scope_never_ordinary_acceptance(self):
        b=restart_build();self.assertEqual(periodic_body_profile(b)['body_restart_version'],1)
        e={'23121301':b,'23121305':restart_build(2)}
        periodic_body_capture_profile(e)
        with self.assertRaises(ValueError):campaign_profile(e)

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


if __name__=='__main__':unittest.main()
