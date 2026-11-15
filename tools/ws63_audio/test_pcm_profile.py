"""Synthetic20ms records and counterexamples; no hardware pass or clock claim."""
import re
import struct
import unittest
import zlib
from pcm_profile import dimensions,selected,paired,campaign_profile,expected_wire,wire_matches,source_lead,capture_budget_ms,format_contract
from pcm_session_evidence import duration_observation,pcm_session_checks
from pcm_recovery_evidence import _pcm_samples_valid
from service_config_evidence import vectors,codec,qos
from parent_update_evidence import update_observation
from commissioning import open_timing_observation
import test_pcm_session_evidence as pcm_cases
from test_pcm_session_evidence import trace
from test_parent_update_evidence import capture


class CycleTimeProfile(unittest.TestCase):
    def test_fault_source_metadata_requires_paired_default_formal_owner(self):
        p=dict(pcm_session_audit=True,service_channel_audit=True,pcm_fault_source_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for value in (0,True,2,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,pcm_fault_source_version=value)})
        for key,value in (('pcm_session_audit',False),('service_channel_audit',False),('pcm_cold_control_version',1)):
            bad=dict(p,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_native_custody_is_paired_typed_and_formal_channel_only(self):
        p=dict(pcm_session_audit=True,service_channel_audit=True,native_rx_drain_version=1,native_rx_custody_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for key,value in (('native_rx_custody_version',True),('native_rx_custody_version',0),
                          ('native_rx_drain_version',True),('service_channel_audit',False),('pcm_session_audit',False)):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,**{key:value})})
    def test_selected_peer_session_requires_paired_formal_media_and_never_downgrades_to_query(self):
        p=dict(peer_session_version=1,pcm_session_audit=True,service_channel_audit=True,
            pcm_period_us=10000,pcm_sdu_bytes=320,pcm_20ms_experiment=False,
            pcm_format=dict(sample_rate_hz=16000,interval_us=10000,sdu_bytes=320,bits=16,channels=1,signed_samples=1,little_endian=1))
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,peer_session_version=v)})
        for key,value in (('pcm_session_audit',False),('service_channel_audit',False),('peer_discovery_only',True),
                          ('device_discovery_only',True),('pcm_secure_experiment',True),('pcm_format',None)):
            bad=dict(p,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})
        with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p)},peer_reset=True)

    def test_peer_prepare_cannot_be_mixed_or_attached_to_a_nonmedia_profile(self):
        p=dict(peer_session_version=1,peer_prepare_version=1,pcm_session_audit=True,service_channel_audit=True,
            pcm_period_us=10000,pcm_sdu_bytes=320,pcm_20ms_experiment=False,
            pcm_format=dict(sample_rate_hz=16000,interval_us=10000,sdu_bytes=320,bits=16,channels=1,signed_samples=1,little_endian=1))
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,peer_prepare_version=v)})
        bad=dict(p,peer_session_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_initial_map_preparation_is_paired_typed_and_keeps_map_fences(self):
        p=dict(service_channel_audit=True,service_channel_live_map_version=1,service_channel_map_binding_version=1,
            service_channel_open_map_arbiter_version=2,service_channel_initial_map_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,True,2,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,service_channel_initial_map_version=v)})
        for key,value in (('service_channel_audit',False),('service_channel_map_binding_version',0),('service_channel_open_map_arbiter_version',1)):
            bad=dict(p,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_post_parent_report_policy_is_typed_paired_and_default_pcm_only(self):
        p=dict(pcm_session_audit=True,service_channel_audit=True,pcm_retired_report_version=2)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for value in (0,1,True,3,'2',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,pcm_retired_report_version=value)})
        for key,value in (('pcm_cold_control_version',1),('service_channel_audit',False),('pcm_session_audit',False)):
            bad=dict(p,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_deferred_release_report3_requires_baseline_journal_and_restart(self):
        p=dict(pcm_session_audit=True,service_channel_audit=True,pcm_retired_report_version=3,
            pcm_baseline_journal_version=1,pcm_restart_experiment=True)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for key,value in (('pcm_baseline_journal_version',0),('pcm_baseline_journal_version',True),
                          ('pcm_restart_experiment',False),('pcm_cold_control_version',1)):
            bad=dict(p,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})
        with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,pcm_retired_report_version=2)})

    def test_clock_retry_revision_is_typed_paired_and_requires_map_owner(self):
        p=dict(service_channel_audit=True,service_channel_live_map_version=1,
            service_channel_map_binding_version=1,service_channel_clock_retry_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for value in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,service_channel_clock_retry_version=value)})
        for key,value in (('service_channel_audit',False),('service_channel_map_binding_version',0)):
            bad=dict(p,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_controller_map_policy_two_is_paired_and_not_silently_mixed(self):
        p=dict(service_channel_audit=True,service_channel_live_map_version=1,service_channel_map_binding_version=1,
            service_channel_open_map_arbiter_version=2,service_channel_open_map_entry_version=2)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for key in ('service_channel_open_map_arbiter_version','service_channel_open_map_entry_version'):
            for value in (1,0,True,3,'2',None):
                with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,**{key:value})})
        for a,b in ((1,2),(2,1)):
            bad=dict(p,service_channel_open_map_arbiter_version=a,service_channel_open_map_entry_version=b)
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_open_map_entry_observer_requires_arbitration(self):
        p=dict(service_channel_audit=True,service_channel_live_map_version=1,service_channel_map_binding_version=1,service_channel_open_map_arbiter_version=1,service_channel_open_map_entry_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for bad in (True,False,2,'1',None,0):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,service_channel_open_map_entry_version=bad)})
        bad=dict(p,service_channel_open_map_arbiter_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_open_map_arbiter_is_typed_paired_and_requires_binding(self):
        p=dict(service_channel_audit=True,service_channel_live_map_version=1,service_channel_map_binding_version=1,service_channel_open_map_arbiter_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for bad in (True,False,2,'1',None,0):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,service_channel_open_map_arbiter_version=bad)})
        bad=dict(p,service_channel_map_binding_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_native_control_identity_is_not_a_pcm_start_feature(self):
        from pcm_profile import coordinator_revisions
        old=dict(pcm_session_audit=False)
        new=dict(old,native_llcp_tx_identity_version=1)
        self.assertEqual(campaign_profile({'a':new,'b':dict(new)}),(10000,320,False))
        self.assertEqual(coordinator_revisions(new)['native_llcp_tx_identity_version'],1)
        for bad in (True,False,2,'1',None,0):
            with self.assertRaises(ValueError):campaign_profile({'a':new,'b':dict(new,native_llcp_tx_identity_version=bad)})

    def test_service_live_map_version_is_explicit_and_not_pcm_support(self):
        from pcm_profile import coordinator_revisions
        build=dict(pcm_session_audit=False,service_channel_audit=True,service_channel_live_map_version=1)
        self.assertEqual(campaign_profile({'a':build,'b':dict(build)}),(10000,320,False))
        self.assertEqual(coordinator_revisions(build)['service_channel_live_map_version'],1)
        for bad in (True,False,2,'1',None,0):
            with self.assertRaises(ValueError):campaign_profile({'a':build,'b':dict(build,service_channel_live_map_version=bad)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(build,service_channel_audit=False),'b':dict(build,service_channel_audit=False)})

    def test_map_binding_requires_the_actual_observer(self):
        p=dict(service_channel_audit=True,service_channel_live_map_version=1,service_channel_map_binding_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for bad in (True,False,2,'1',None,0):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,service_channel_map_binding_version=bad)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(p,service_channel_live_map_version=0),'b':dict(p,service_channel_live_map_version=0)})

    def test_cold_control_requires_explicit_timed_fixture_before_output(self):
        import subprocess
        from pathlib import Path
        root=Path(__file__).resolve().parents[2]
        name='cold-control-invalid-no-work'
        self.assertFalse((root/'artifacts/ws63-audio'/name).exists())
        p=subprocess.run(['python3',str(root/'tools/ws63_audio/build_audio.py'),name,'--pcm-cold-control'],
            cwd=root,capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0);self.assertIn('--pcm-cold-control requires explicit',p.stderr)
        self.assertFalse((root/'artifacts/ws63-audio'/name).exists())
    def test_builder_missing_dependencies_stops_before_work(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for flags in (['--pcm-timed-restart'],['--pcm-session','--pcm-secure','--pcm-restart']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                    patch('sys.argv',['build_audio','unused']+flags),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2)
                self.assertEqual(list(Path(tmp).iterdir()),[])
    def test_timed_restart_explicit_dependencies_budget_and_old_rejection(self):
        from test_service_timing_evidence import selected_build
        from pcm_profile import service_timing_policy
        b=dict(selected_build(),pcm_timed_restart_version=1,pcm_restart_experiment=True,pcm_cycle_time_version=2,
            pcm_source_budget_experiment=True,pcm_source_jobs_audit=True,pcm_wake_budget_audit=True,
            pcm_r1_failures_audit=True,pcm_relay_budget_audit=True,pcm_rx_notification_audit=True,pcm_rx_task_dispatch_version=1,
            pcm_receive_budget_version=1,pcm_delivery_semantics_version=1,pcm_playout_tracking_experiment=False,
            pcm_due_service_experiment=True,pcm_due_service_stage='entry',pcm_due_priority_version=1,
            pcm_channel_due_version=1,pcm_controller_clock_capture_version=2,pcm_controller_clock_provider_version=1,
            pcm_tx_rejection_semantics_version=1,pcm_late_complete_version=1,pcm_late_response_us=3000,
            pcm_late_clock_error_us=0,pcm_service_duration_version=1,pcm_duration_explicit=True,
            pcm_service_timing_policy=service_timing_policy(True))
        self.assertEqual(campaign_profile({'a':b,'b':dict(b)}),(10000,1440,False))
        self.assertEqual(capture_budget_ms({'a':b,'b':dict(b)}),21000)
        revised=dict(b,pcm_start_commit_version=1,pcm_start_budget_version=1)
        self.assertEqual(campaign_profile({'a':revised,'b':dict(revised)}),(10000,1440,False))
        for key,value in (('pcm_start_commit_version',0),('pcm_start_commit_version',True),
                ('pcm_start_budget_version',0),('pcm_start_budget_version',True)):
            with self.assertRaises(ValueError):campaign_profile({'a':revised,'b':dict(revised,**{key:value})})
        invalid=dict(revised,pcm_start_commit_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':invalid,'b':dict(invalid)})
        cold=dict(revised,pcm_cold_control_version=1)
        self.assertEqual(campaign_profile({'a':cold,'b':dict(cold)}),(10000,1440,False))
        current=dict(cold,pcm_cold_control_version=2)
        self.assertEqual(campaign_profile({'a':current,'b':dict(current)}),(10000,1440,False))
        for base in (cold,current):
            timed=dict(base,service_channel_audit=True,iob_parameter_exchange_version=1,
                iob_parameter_runtime_owner_version=1,iob_parameter_runtime_exercise_version=1,iob_parameter_timing_version=1)
            self.assertEqual(campaign_profile({'a':timed,'b':dict(timed)}),(10000,1440,False))
            for bad in (0,False,True,-1,2,None,'1'):
                with self.assertRaises(ValueError):campaign_profile({'a':timed,'b':dict(timed,iob_parameter_timing_version=bad)})
            retired=dict(timed,iob_parameter_trace_version=1)
            self.assertEqual(campaign_profile({'a':retired,'b':dict(retired)}),(10000,1440,False))
            rendered=dict(retired,pcm_retired_render_version=1)
            self.assertEqual(campaign_profile({'a':rendered,'b':dict(rendered)}),(10000,1440,False))
            for ms in (250,500,750):
                phase=dict(rendered,iob_diagnostic_phase_version=1,iob_diagnostic_phase_ms=ms)
                self.assertEqual(campaign_profile({'a':phase,'b':dict(phase)}),(10000,1440,False))
                for key,value in (('iob_diagnostic_phase_version',0),('iob_diagnostic_phase_version',True),
                        ('iob_diagnostic_phase_ms',1000),('iob_diagnostic_phase_ms',True),('iob_parameter_runtime_exercise_version',0)):
                    with self.assertRaises(ValueError):campaign_profile({'a':phase,'b':dict(phase,**{key:value})})
                observed=dict(phase,pcm_rx_admission_trace_version=1,pcm_1440_session_experiment=True,pcm_service_timing_experiment=True)
                self.assertEqual(campaign_profile({'a':observed,'b':dict(observed)}),(10000,1440,False))
                for revision in (0,True,2):
                    with self.assertRaises(ValueError):campaign_profile({'a':observed,'b':dict(observed,pcm_rx_admission_trace_version=revision)})
                wrong=dict(phase,iob_diagnostic_phase_ms=750 if ms!=750 else 250)
                with self.assertRaises(ValueError):campaign_profile({'a':phase,'b':wrong})
            cache=dict(rendered,pcm_receive_cache_profile_version=1,pcm_receive_cache_ms=40)
            self.assertEqual(campaign_profile({'a':cache,'b':dict(cache)}),(10000,1440,False))
            for key,value in (('pcm_receive_cache_ms',60),('pcm_receive_cache_ms',True),('pcm_receive_cache_ms',10),
                    ('pcm_receive_cache_profile_version',0),('pcm_receive_cache_profile_version',True)):
                with self.assertRaises(ValueError):campaign_profile({'a':cache,'b':dict(cache,**{key:value})})
            for bad in (0,True,2,'1',None):
                with self.assertRaises(ValueError):campaign_profile({'a':rendered,'b':dict(rendered,pcm_retired_render_version=bad)})
            with self.assertRaises(ValueError):campaign_profile({'a':dict(timed,pcm_retired_render_version=1),'b':dict(timed,pcm_retired_render_version=1)})
            for bad in (0,True,2,'1',None):
                with self.assertRaises(ValueError):campaign_profile({'a':retired,'b':dict(retired,iob_parameter_trace_version=bad)})
            for key in ('iob_parameter_runtime_exercise_version','pcm_cold_control_version'):
                wrong=dict(timed,**{key:0})
                with self.assertRaises(ValueError):campaign_profile({'a':wrong,'b':dict(wrong)})
        with self.assertRaises(ValueError):campaign_profile({'a':current,'b':dict(cold)})
        from pcm_profile import coordinator_revisions
        copied=coordinator_revisions(dict(current,pcm_pending_start_rx_version=1))
        self.assertEqual(copied['pcm_cold_control_version'],2)
        self.assertEqual(copied['pcm_pending_start_rx_version'],1)
        self.assertIs(coordinator_revisions({'pcm_pending_start_rx_version':True})['pcm_pending_start_rx_version'],True)
        pending=dict(current,pcm_pending_start_rx_version=1,pcm_due_priority_version=1,pcm_channel_due_version=1,pcm_due_service_stage='entry')
        self.assertEqual(campaign_profile({'a':pending,'b':dict(pending)}),(10000,1440,False))
        current_pending=dict(pending,pcm_pending_start_rx_version=2)
        hold_a=dict(current_pending,control_node=1,pcm_start_hold_version=1,pcm_start_hold_node=2,pcm_start_hold_us=25000,pcm_start_hold_effective_us=0)
        hold_b=dict(hold_a,control_node=2,pcm_start_hold_effective_us=25000)
        self.assertEqual(campaign_profile({'a':hold_a,'b':hold_b}),(10000,1440,False))
        for key,value in (('pcm_start_hold_version',0),('pcm_start_hold_us',True),('pcm_start_hold_us',0),('pcm_start_hold_node',1),('pcm_start_hold_effective_us',0)):
            with self.assertRaises(ValueError):campaign_profile({'a':hold_a,'b':dict(hold_b,**{key:value})})

        self.assertEqual(campaign_profile({'a':current_pending,'b':dict(current_pending)}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'a':pending,'b':current_pending})
        for key,value in (('pcm_pending_start_rx_version',0),('pcm_pending_start_rx_version',True),('pcm_cold_control_version',1),('pcm_due_service_stage','tail')):
            with self.assertRaises(ValueError):campaign_profile({'a':pending,'b':dict(pending,**{key:value})})

        for v in (True,3,-1,'2'):
            with self.assertRaises(ValueError):campaign_profile({'a':dict(current,pcm_cold_control_version=v),'b':dict(current,pcm_cold_control_version=v)})
        for key,value in (('pcm_cold_control_version',True),('pcm_cold_control_version',0),('pcm_start_budget_version',0)):
            with self.assertRaises(ValueError):campaign_profile({'a':cold,'b':dict(cold,**{key:value})})
        for key,value in (('pcm_timed_restart_version',True),('pcm_timed_restart_version',0),
                ('pcm_restart_experiment',False),('pcm_cycle_time_version',0),('pcm_duration_explicit',False),
                ('pcm_cycle_time_version',1),
                ('pcm_late_complete_version',0),('pcm_secure_experiment',False),('pcm_receive_budget_version',0),
                ('pcm_service_timing_experiment',False),('pcm_recovery_experiment',True),
                ('pcm_reconfigure_experiment',True),('pcm_stop_test_node',1)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**{key:value})})
        old=dict(b,pcm_timed_restart_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':old,'b':dict(old)})

    def test_typed_paired_scope_and_legacy_missing_versions(self):
        old=dict(pcm_session_audit=True,pcm_restart_experiment=True)
        new=dict(old,pcm_cycle_time_version=1)
        self.assertEqual(campaign_profile({'a':old,'b':dict(old)}),(10000,320,False))
        self.assertEqual(campaign_profile({'a':new,'b':dict(new)}),(10000,320,False))
        for change in ({'pcm_cycle_time_version':0},{'pcm_cycle_time_version':True},
                {'pcm_cycle_time_version':2},{'pcm_cycle_time_version':None},
                {'pcm_restart_experiment':False},{'pcm_session_audit':False}):
            with self.assertRaises(ValueError):campaign_profile({'a':new,'b':dict(new,**change)})
        # Schema1 does not enable the existing unsupported timing combination.
        with self.assertRaises(ValueError):
            b=dict(new,pcm_service_timing_experiment=True)
            campaign_profile({'a':b,'b':dict(b)})


def samples20(raw,node,deferred=False):
    def convert(m):
        seq,frame=int(m[1]),int(m[2]);frame%=1024
        pcm=struct.pack('<320H',*(( (0x8002 if node==1 else 0x1001)+frame*320+i)&65535 for i in range(320)))
        return f'SAMPLE seq={seq} frame={frame} bytes=640 crc={zlib.crc32(pcm):08x}'.encode()
    return re.sub(rb'SAMPLE seq=(\d+) frame=(\d+) bytes=320 crc=[0-9a-f]{8}',convert,raw)


def high_pcm_build():
    f={'sample_rate_hz':48000,'interval_us':10000,'sdu_bytes':1440,'bits':24,'channels':1,
       'signed_samples':1,'little_endian':1}
    return {'pcm_session_audit':True,'pcm_1440_session_experiment':True,'pcm_1440_pool_experiment':True,
       'pcm_pool_capacity_bytes':1440,'pcm_psk4m_experiment':True,'pcm_secure_experiment':True,
       'pcm_tx_align4_experiment':True,'pcm_layout_capture_experiment':True,'parent_fresh_pair_experiment':True,
       'pcm_period_us':10000,'pcm_sdu_bytes':1440,'pcm_20ms_experiment':False,'pcm_format':f}


class ProfileTest(unittest.TestCase):
    def test_channel_checkpoints_require_paired_priority_provider(self):
        from test_wake_budget_evidence import selected_build
        from pcm_profile import service_timing_policy
        b=dict(selected_build(),pcm_tx_rejection_semantics_version=1,pcm_controller_clock_capture_version=2,
            pcm_controller_clock_provider_version=1,pcm_rx_notification_audit=True,
            pcm_relay_budget_audit=True,pcm_r1_failures_audit=True,pcm_source_jobs_audit=True,
            pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,pcm_service_timing_policy=service_timing_policy(True),
            pcm_due_service_experiment=True,pcm_due_service_stage='entry',pcm_due_priority_version=1,
            pcm_channel_due_version=1)
        self.assertEqual(campaign_profile({'g':b,'t':dict(b)}),(10000,1440,False))
        direct=dict(b,pcm_receive_budget_version=1,pcm_delivery_semantics_version=1,
            pcm_delivery_distribution_version=1,pcm_playout_tracking_experiment=False,pcm_rx_task_dispatch_version=1)
        self.assertEqual(campaign_profile({'g':direct,'t':dict(direct)}),(10000,1440,False))
        for value in (0,True,False,2,-1,None,'1'):
            with self.assertRaises(ValueError):campaign_profile({'g':direct,'t':dict(direct,pcm_rx_task_dispatch_version=value)})
        for change in ({'pcm_channel_due_version':0},{'pcm_receive_budget_version':0}):
            bad=dict(direct,**change)
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})
        for v in (0,True,False,-1,2,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'g':b,'t':dict(b,pcm_channel_due_version=v)})
        for change in ({'pcm_due_priority_version':0},{'pcm_controller_clock_capture_version':1,'pcm_controller_clock_provider_version':0}):
            bad=dict(b,**change)
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})

    def test_controller_provider_requires_capture2_and_rejection1(self):
        from test_wake_budget_evidence import selected_build
        b=dict(selected_build(),pcm_tx_rejection_semantics_version=1,pcm_controller_clock_capture_version=2,
            pcm_controller_clock_provider_version=1)
        self.assertEqual(campaign_profile({'g':b,'t':dict(b)}),(10000,1440,False))
        for change in ({'pcm_controller_clock_capture_version':1},{'pcm_controller_clock_provider_version':0},
            {'pcm_controller_clock_provider_version':True},{'pcm_controller_clock_provider_version':2},
            {'pcm_controller_clock_provider_version':None},{'pcm_tx_rejection_semantics_version':0}):
            bad=dict(b,**change)
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})
        with self.assertRaises(ValueError):campaign_profile({'g':b,'t':dict(b,pcm_controller_clock_capture_version=1,pcm_controller_clock_provider_version=0)})

    def test_controller_clock_capture_requires_paired_typed_diagnostic_scope(self):
        from test_wake_budget_evidence import selected_build
        old=selected_build();new=dict(old,pcm_controller_clock_capture_version=1)
        self.assertEqual(campaign_profile({'g':new,'t':dict(new)}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'g':new,'t':old})
        for value in (True,False,2,-1,None,'1'):
            bad=dict(new,pcm_controller_clock_capture_version=value)
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})
        for change in ({'pcm_service_timing_experiment':False},
            {'pcm_clock_deadline_policy_version':2,'pcm_clock_failure_capture_version':3}):
            bad=dict(new,**change)
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})

    def test_clock_failure_capture_requires_paired_typed_rejection_semantics(self):
        from test_wake_budget_evidence import selected_build
        old=dict(selected_build(),pcm_tx_rejection_semantics_version=1)
        new=dict(old,pcm_clock_failure_capture_version=1)
        self.assertEqual(campaign_profile({'g':new,'t':dict(new)}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'g':new,'t':old})
        for value in (True,False,2,-1,None,'1'):
            with self.assertRaises(ValueError):campaign_profile({'g':new,'t':dict(new,pcm_clock_failure_capture_version=value)})
        bad=dict(new,pcm_tx_rejection_semantics_version=0)
        with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})

    def test_clock_deadline_requires_capture2_and_explicit_matching_policy(self):
        from test_wake_budget_evidence import selected_build
        new=dict(selected_build(),pcm_tx_rejection_semantics_version=1,pcm_clock_failure_capture_version=2,
            pcm_clock_deadline_policy_version=1)
        self.assertEqual(campaign_profile({'g':new,'t':dict(new)}),(10000,1440,False))
        final=dict(new,pcm_clock_failure_capture_version=3,pcm_clock_deadline_policy_version=2)
        self.assertEqual(campaign_profile({'g':final,'t':dict(final)}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'g':new,'t':final})
        for key,values in [('pcm_clock_failure_capture_version',(0,1,True,None,3)),
                           ('pcm_clock_deadline_policy_version',(0,True,False,None,2,'1'))]:
            for value in values:
                with self.assertRaises(ValueError):campaign_profile({'g':new,'t':dict(new,**{key:value})})
                bad=dict(new,**{key:value})
                with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})

    def test_tx_rejection_semantics_requires_paired_typed_timing(self):
        from test_wake_budget_evidence import selected_build
        old=selected_build();new=dict(old,pcm_tx_rejection_semantics_version=1)
        self.assertEqual(campaign_profile({'g':new,'t':dict(new)}),(10000,1440,False))
        self.assertEqual(campaign_profile({'g':old,'t':dict(old)}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'g':new,'t':old})
        for value in (True,False,-1,2,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'g':new,'t':dict(new,pcm_tx_rejection_semantics_version=value)})
        bad=dict(new,pcm_service_timing_experiment=False)
        with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})

    def test_time_observation_revision_requires_typed_pair_and_pcm(self):
        b=dict(high_pcm_build(),pcm_time_observation_version=1)
        self.assertEqual(campaign_profile({'g':b,'t':b}),(10000,1440,False))
        for value in (False,True,-1,2,None,'1',0):
            with self.assertRaises(ValueError):
                campaign_profile({'g':b,'t':dict(b,pcm_time_observation_version=value)})
        bad=dict(b,pcm_session_audit=False)
        with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})

    def test_reference_precheck_revision_is_explicit_typed_and_paired(self):
        old=high_pcm_build();new=dict(old,native_reference_precheck_version=1)
        self.assertEqual(campaign_profile({'g':new,'t':dict(new)}),(10000,1440,False))
        self.assertEqual(campaign_profile({'g':old,'t':dict(old)}),(10000,1440,False))
        for bad in (False,True,-1,2,None,'1'):
            with self.assertRaises(ValueError):
                campaign_profile({'g':new,'t':dict(new,native_reference_precheck_version=bad)})
        with self.assertRaises(ValueError):campaign_profile({'g':new,'t':old})
        with self.assertRaises(ValueError):campaign_profile({'g':new})

    def test_parameter_exchange_revision_requires_matching_service_owners(self):
        b=dict(high_pcm_build(),service_channel_audit=True,iob_parameter_exchange_version=1)
        self.assertEqual(campaign_profile({'g':b,'t':dict(b)}),(10000,1440,False))
        for bad in (False,True,-1,2,None,'1'):
            with self.assertRaises(ValueError):campaign_profile({'g':b,'t':dict(b,iob_parameter_exchange_version=bad)})
        with self.assertRaises(ValueError):campaign_profile({'g':b,'t':dict(b,iob_parameter_exchange_version=0)})

    def test_runtime_parameter_revision_preserves_old_and_rejects_mixed(self):
        b=dict(high_pcm_build(),service_channel_audit=True,iob_parameter_exchange_version=1)
        old=campaign_profile({'g':b,'t':dict(b)})
        self.assertEqual(old,(10000,1440,False))
        b['iob_parameter_runtime_owner_version']=1
        self.assertEqual(campaign_profile({'g':b,'t':dict(b)}),old)
        for bad in (0,False,True,-1,2,None,'1'):
            with self.assertRaises(ValueError):
                campaign_profile({'g':b,'t':dict(b,iob_parameter_runtime_owner_version=bad)})
        no_labels=dict(b,iob_parameter_exchange_version=0)
        with self.assertRaises(ValueError):campaign_profile({'g':no_labels,'t':dict(no_labels)})

    def test_runtime_exercise_requires_paired_typed_formal_session(self):
        b=dict(high_pcm_build(),service_channel_audit=True,iob_parameter_exchange_version=1,
               iob_parameter_runtime_owner_version=1,iob_parameter_runtime_exercise_version=1)
        self.assertEqual(campaign_profile({'g':b,'t':dict(b)}),(10000,1440,False))
        for bad in (0,False,True,-1,2,None,'1'):
            with self.assertRaises(ValueError):campaign_profile({'g':b,'t':dict(b,iob_parameter_runtime_exercise_version=bad)})
        for key in ('pcm_session_audit','iob_parameter_runtime_owner_version'):
            other=dict(b,**{key:False if key=='pcm_session_audit' else 0})
            with self.assertRaises(ValueError):campaign_profile({'g':other,'t':dict(other)})
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                patch('sys.argv',['build_audio','unused','--iob-runtime-exercise']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:build_audio.main()
            self.assertEqual(error.exception.code,2)
            self.assertEqual(list(Path(tmp).iterdir()),[])
        with self.assertRaises(ValueError):campaign_profile({'g':b,'t':dict(b,service_channel_audit=False)})

    def test_parameter_timing_requires_retired_reports_before_output(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                patch('sys.argv',['build_audio','unused','--iob-parameter-timing']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:build_audio.main()
            self.assertEqual(error.exception.code,2)
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_retired_trace_dependencies_fail_before_build_output(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                patch('sys.argv',['build_audio','unused','--iob-retired-trace']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:build_audio.main()
            self.assertEqual(error.exception.code,2)
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_cache_profile_dependencies_fail_before_build_output(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for ms in ('40','10'):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                    patch('sys.argv',['build_audio','unused','--pcm-receive-cache-ms',ms]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2)
                self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_rx_entry_policy_requires_exact_typed_task_evidence(self):
        from pcm_profile import rx_entry_policy
        b=dict(pcm_rx_entry_version=1,pcm_rx_admission_trace_version=1,pcm_control_due_version=1,
            pcm_host_stage_version=2,pcm_timed_restart_version=1,pcm_r1_failures_audit=True,
            pcm_1440_session_experiment=True,pcm_service_timing_experiment=True)
        self.assertEqual(rx_entry_policy(b),1);self.assertEqual(rx_entry_policy({}),0)
        for key,value in (('pcm_rx_entry_version',True),('pcm_rx_entry_version',2),('pcm_rx_admission_trace_version',0),
                ('pcm_control_due_version',True),('pcm_host_stage_version',1),('pcm_timed_restart_version',True)):
            with self.assertRaises(ValueError):rx_entry_policy(dict(b,**{key:value}))

    def test_zero_policy_requires_typed_owned_trace_and_retired_context(self):
        from pcm_profile import zero_trace_policy
        b=dict(pcm_zero_trace_version=1,pcm_rx_admission_trace_version=1,pcm_r1_failures_audit=True,
            pcm_1440_session_experiment=True,pcm_service_timing_experiment=True,pcm_timed_restart_version=1,
            pcm_receive_budget_version=1,pcm_cold_control_version=1)
        self.assertEqual(zero_trace_policy(b),1);self.assertEqual(zero_trace_policy({}),0)
        # Current builder emits cold-report revision2; revision1 remains replayable.
        self.assertEqual(zero_trace_policy(dict(b,pcm_cold_control_version=2)),1)
        for k,v in (('pcm_zero_trace_version',True),('pcm_zero_trace_version',2),
                    ('pcm_rx_admission_trace_version',0),('pcm_receive_budget_version',True),
                    ('pcm_cold_control_version',0),('pcm_cold_control_version',True),
                    ('pcm_cold_control_version',3),('pcm_cold_control_version','2')):
            with self.assertRaises(ValueError):zero_trace_policy(dict(b,**{k:v}))

    def test_rx_entry_missing_dependencies_rejected_before_output(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                patch('sys.argv',['build_audio','unused','--pcm-rx-entry']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:build_audio.main()
            self.assertEqual(error.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_rx_admission_policy_is_typed_and_checks_real_manifest_dependencies(self):
        from pcm_profile import rx_admission_policy
        self.assertEqual(rx_admission_policy({}),0)
        b=dict(pcm_rx_admission_trace_version=1,pcm_r1_failures_audit=True,
            pcm_1440_session_experiment=True,pcm_service_timing_experiment=True,pcm_timed_restart_version=1)
        self.assertEqual(rx_admission_policy(b),1)
        for key,value in (('pcm_rx_admission_trace_version',True),('pcm_rx_admission_trace_version',2),
                ('pcm_r1_failures_audit',1),('pcm_1440_session_experiment',1),
                ('pcm_service_timing_experiment',False),('pcm_timed_restart_version',True)):
            with self.assertRaises(ValueError):rx_admission_policy(dict(b,**{key:value}))

    def test_diagnostic_phase_dependencies_fail_before_build_output(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for ms in ('250','1000'):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                    patch('sys.argv',['build_audio','unused','--iob-diagnostic-phase-ms',ms]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_rx_admission_build_requires_real_timed_owner_before_output(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                patch('sys.argv',['build_audio','unused','--pcm-rx-admission-trace']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:build_audio.main()
            self.assertEqual(error.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_radio_task_clock_observation_flag_is_paired_and_requires_pcm(self):
        b=high_pcm_build();c=dict(b,pcm_radio_task_clock_audit=True)
        self.assertEqual(campaign_profile({'a':c,'b':c}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'a':c,'b':b})
        for value in (1,'true',None):
            bad=dict(b,pcm_radio_task_clock_audit=value)
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
        bad=dict(c,pcm_session_audit=False)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
    def test_source_credit_audit_requires_paired_boolean_and_observed_origins(self):
        b=dict(high_pcm_build(),pcm_tx_origin_audit=True)
        audited=dict(b,pcm_source_credit_audit=True)
        self.assertEqual(campaign_profile({'a':audited,'b':audited}),(10000,1440,False))
        for value in (1,'true',None):
            with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_source_credit_audit=value),'b':b})
        with self.assertRaises(ValueError):campaign_profile({'a':audited,'b':b})
        bad=dict(audited,pcm_tx_origin_audit=False)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})

    def test_source_origin_audit_is_explicit_and_paired(self):
        b=high_pcm_build()
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for value in (1,'true',None):
            with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_tx_origin_audit=value),'b':b})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_tx_origin_audit=True),'b':b})
        self.assertEqual(campaign_profile({'a':dict(b,pcm_tx_origin_audit=True),'b':dict(b,pcm_tx_origin_audit=True)}),(10000,1440,False))

    def test_first_direction_tick_sweep_keeps_nonbudget_wire_exact(self):
        from pcm_profile import event_margin
        baseline=int.from_bytes(expected_wire(10000,psk4m=True,pcm1440=True),'little')
        mask=((1<<16)-1)<<64|((1<<9)-1)<<326
        for ticks in (1,2,3):
            mode=f'first{ticks}';b=dict(high_pcm_build(),pcm_1440_event_margin=mode)
            self.assertEqual(event_margin(b),mode)
            self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
            wire=expected_wire(10000,psk4m=True,pcm1440=True,margin_mode=mode)
            value=int.from_bytes(wire,'little')
            self.assertEqual(int.from_bytes(wire[8:10],'little'),26+ticks)
            self.assertEqual(((value>>326)&511,(value>>335)&511),(13+ticks,13))
            self.assertEqual(value&~mask,baseline&~mask)
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_1440_event_margin='first')})
        for mode in ('first0','first4','first-1'):
            with self.assertRaises(ValueError):event_margin({'pcm_1440_event_margin':mode})

    def test_first_sweep_header_rejects_unscoped_or_conflicting_macros(self):
        import subprocess
        from prepare_overlay import ROOT
        source=ROOT/'src/application/ws63/ws63_audio'
        base=['cc','-E','-x','c','-I'+str(source/'core'),'-I'+str(source/'include'),'-']
        scoped=['-DWS63_AUDIO_PCM_1440_SESSION=1','-DWS63_AUDIO_PCM_1440_POOL=1',
                '-DWS63_AUDIO_PCM_SECURE=1','-DWS63_AUDIO_PCM_PSK4M=1']
        for flags in (['-DWS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS=2'],
            scoped+['-DWS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS=4'],
            scoped+['-DWS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS=2','-DWS63_AUDIO_PCM_1440_EVENT_MARGIN=1'],
            scoped+['-DWS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS=2','-DWS63_AUDIO_PCM_1440_WIDE_EVENT=1']):
            p=subprocess.run(base+flags,input=b'#include "audio_ws63_profile.h"\n',stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            self.assertNotEqual(p.returncode,0,p.stderr)
        for ticks in (1,2,3):
            p=subprocess.run(base+scoped+[f'-DWS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS={ticks}'],
                input=b'#include "audio_ws63_profile.h"\n',stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            self.assertEqual(p.returncode,0,p.stderr)

    def test_one_direction_margins_have_same_total_but_distinct_identity(self):
        from pcm_profile import event_margin
        a=high_pcm_build();a['pcm_1440_event_margin']='first'
        b=dict(a,pcm_1440_event_margin='second')
        for mode,expected in (('first',(17,13)),('second',(13,17))):
            build=dict(a,pcm_1440_event_margin=mode)
            self.assertEqual(event_margin(build),mode)
            self.assertEqual(campaign_profile({'a':build,'b':build}),(10000,1440,False))
            wire=expected_wire(10000,psk4m=True,pcm1440=True,margin_mode=mode)
            v=int.from_bytes(wire,'little')
            self.assertEqual(int.from_bytes(wire[8:10],'little'),30)
            self.assertEqual(((v>>326)&511,(v>>335)&511),expected)
        first=int.from_bytes(expected_wire(10000,psk4m=True,pcm1440=True,margin_mode='first'),'little')
        second=int.from_bytes(expected_wire(10000,psk4m=True,pcm1440=True,margin_mode='second'),'little')
        mask=((1<<18)-1)<<326
        self.assertEqual(first&~mask,second&~mask)
        with self.assertRaises(ValueError):campaign_profile({'a':a,'b':b})
        for change in ({'pcm_1440_event_margin':True},{'pcm_1440_event_margin':None},
            {'pcm_1440_event_margin':'invalid'},{'pcm_1440_wide_event_experiment':True},
            {'pcm_1440_session_experiment':False}):
            bad=dict(a,**change)
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
        self.assertEqual(event_margin({}),'none')
        self.assertEqual(event_margin({'pcm_1440_wide_event_experiment':True}),'both')
        with self.assertRaises(ValueError):expected_wire(1,margin_mode='first')
        with self.assertRaises(ValueError):expected_wire(1,psk4m=True,pcm1440=True,wide_event=True,margin_mode='second')

    def test_direction_margin_cli_rejects_missing_scope_or_competing_selection(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for args in (['--pcm-1440-event-margin','first'],['--pcm-1440-event-margin','second'],
            ['--pcm-1440-wide-event','--pcm-1440-event-margin','first'],
            ['--pcm-1440-event-margin','both'],['--pcm-1440-first-margin-ticks','2'],
            ['--pcm-1440-first-margin-ticks','0'],['--pcm-1440-first-margin-ticks','4'],
            ['--pcm-1440-first-margin-ticks','2','--pcm-1440-event-margin','first']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',['build_audio','unused',*args]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_wide_event_is_explicit_diagnostic_and_legacy_wire_stays_exact(self):
        b=high_pcm_build();f=b['pcm_format']
        wide=dict(b,pcm_1440_wide_event_experiment=True)
        self.assertEqual(campaign_profile({'a':wide,'b':wide}),(10000,1440,False))
        for expected in ({'a':b,'b':wide},{'a':dict(wide,pcm_1440_wide_event_experiment=1),'b':wide},
                         {'a':{'pcm_1440_wide_event_experiment':True},'b':{'pcm_1440_wide_event_experiment':True}}):
            with self.assertRaises(ValueError):campaign_profile(expected)
        original=expected_wire(10000,psk4m=True,pcm1440=True)
        diagnostic=expected_wire(10000,psk4m=True,pcm1440=True,wide_event=True)
        self.assertEqual(int.from_bytes(original[8:10],'little'),26)
        self.assertEqual(int.from_bytes(diagnostic[8:10],'little'),34)
        a=int.from_bytes(original,'little');z=int.from_bytes(diagnostic,'little')
        mask=((1<<16)-1)<<64|((1<<18)-1)<<326
        self.assertEqual(a&~mask,z&~mask)
        self.assertEqual((z>>326)&511,17);self.assertEqual((z>>335)&511,17)
        for kwargs in ({'wide_event':True},{'wide_event':1},{'pcm1440':True,'wide_event':True}):
            with self.assertRaises(ValueError):expected_wire(1,**kwargs)
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
             patch('sys.argv',['build_audio','unused','--pcm-1440-wide-event']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:build_audio.main()
            self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_1440_session_needs_full_format_and_matching_dependencies(self):
        b=high_pcm_build();f=b['pcm_format']
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        counted=dict(b,pcm_tx_counter_window_audit=True)
        self.assertEqual(campaign_profile({'a':counted,'b':counted}),(10000,1440,False))
        for bad in (dict(b,pcm_tx_counter_window_audit=1),dict(counted,pcm_session_audit=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
        with self.assertRaises(ValueError):campaign_profile({'a':counted,'b':b})
        timed=dict(b,pcm_native_radio_timing_observation=True)
        self.assertEqual(campaign_profile({'a':timed,'b':timed}),(10000,1440,False))
        for bad in (dict(b,pcm_native_radio_timing_observation=1),
                    dict(b,pcm_native_radio_timing_observation=True,pcm_1440_session_experiment=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
        with self.assertRaises(ValueError):campaign_profile({'a':timed,'b':b})
        self.assertEqual(format_contract(b),f);self.assertEqual(dimensions(10000),320)
        flow=dict(b,pcm_native_rx_flow_observation=True)
        self.assertEqual(campaign_profile({'a':flow,'b':flow}),(10000,1440,False))
        events=dict(flow,pcm_native_rx_event_observation=True)
        self.assertEqual(campaign_profile({'a':events,'b':events}),(10000,1440,False))
        copied=dict(events,pcm_native_rx_checked_copy=True)
        self.assertEqual(campaign_profile({'a':copied,'b':copied}),(10000,1440,False))
        for bad in (dict(events,pcm_native_rx_checked_copy=1),
                    dict(b,pcm_native_rx_checked_copy=True)):
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
        with self.assertRaises(ValueError):campaign_profile({'a':copied,'b':events})
        self.assertEqual(source_lead(b),5000)
        changes=({'pcm_native_rx_event_observation':True},{'pcm_native_rx_event_observation':1},{'pcm_native_rx_flow_observation':True},{'pcm_native_rx_flow_observation':1},{'pcm_1440_session_experiment':False},{'pcm_1440_session_experiment':1},
                 {'pcm_1440_pool_experiment':False},{'pcm_pool_capacity_bytes':640},
                 {'parent_fresh_pair_experiment':False},{'pcm_session_audit':False},
                 {'pcm_gpio_trace_experiment':True},{'pcm_sdu_bytes':320},
                 {'pcm_period_us':20000},{'pcm_format':dict(f,bits=16)},
                 {'pcm_format':dict(f,channels=2)},{'pcm_format':dict(f,signed_samples=True)})
        for change in changes:
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        for key in ('pcm_format','pcm_period_us','pcm_sdu_bytes','pcm_20ms_experiment'):
            missing=dict(b);del missing[key]
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':missing})
        with self.assertRaises(ValueError):selected({'pcm_format':f})
        word=expected_wire(10000,psk4m=True,pcm1440=True);v=int.from_bytes(word,'little')
        self.assertEqual(len(word),56);self.assertEqual(int.from_bytes(word[8:10],'little'),26)
        self.assertEqual((v>>240)&0xfff,1440);self.assertEqual((v>>252)&0xfff,1440)
        self.assertEqual((v>>304)&0x7ff,1447);self.assertEqual((v>>326)&0x1ff,13)
        self.assertNotEqual(word,expected_wire(10000,psk4m=True))
        for kwargs in ({},{'psk4m':False},{'psk4m':True,'period_us':20000}):
            with self.assertRaises(ValueError):expected_wire(10000,pcm1440=True,**kwargs)
        # Explicit unsupported aggregate persists a FAIL report instead of
        # throwing from16bit helpers or interpreting high-format PCM as16bit.
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        from analyze_control import analyze
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);(path/'campaign.json').write_text(json.dumps({'expected_boards':{'a':dict(b,node=1),'b':dict(b,node=2)}}))
            (path/'a.uart.bin').write_bytes(b'high-format capture fixture')
            old=path/'control-result.json';old.write_text('historical result')
            with patch('analyze_control.property_checks',side_effect=AssertionError('unadapted16bit helper')):
                r=analyze(path,result_path=path/'separate-result.json')
            self.assertFalse(r['pass']);self.assertFalse(r['analysis_supported']);self.assertFalse(r['full_acceptance'])
            self.assertIsNone(r['public_pcm_pair_matches']);self.assertEqual(old.read_text(),'historical result')
            self.assertIsNone(r['boards']['b']['uart_sha256'])
            self.assertIsNotNone(r['boards']['a']['uart_sha256'])
            self.assertEqual(json.loads((path/'separate-result.json').read_text()),r)

    def test_1440_build_rejects_incomplete_mode_before_any_output(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for args in ([],['--pcm-1440-pool'],['--pcm-1440-pool','--pcm-psk4m']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',['build_audio','unused','--pcm-1440-session']+args),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_large_storage_is_explicit_and_not_a_large_radio_sdu(self):
        b={'pcm_secure_experiment':True,'pcm_layout_capture_experiment':True,
           'pcm_tx_align4_experiment':True,'pcm_psk4m_experiment':True,
           'pcm_1440_pool_experiment':True,'pcm_pool_capacity_bytes':1440}
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        for change in ({'pcm_1440_pool_experiment':False},{'pcm_1440_pool_experiment':1},
                       {'pcm_pool_capacity_bytes':640},{'pcm_pool_capacity_bytes':True},
                       {'pcm_psk4m_experiment':False}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
             patch('sys.argv',['build_audio','unused','--pcm-1440-pool']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:build_audio.main()
            self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_psk4m_pair_is_explicit_secure_aligned_and_never_inferred(self):
        b={'pcm_secure_experiment':True,'pcm_layout_capture_experiment':True,
           'pcm_tx_align4_experiment':True,'pcm_psk4m_experiment':True}
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        for change in ({'pcm_psk4m_experiment':False},{'pcm_psk4m_experiment':1},
                       {'pcm_secure_experiment':False},{'pcm_tx_align4_experiment':False}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})

    def test_gpio_trace_single_baseline_and_matching_selection(self):
        b={'pcm_session_audit':True,'pcm_gpio_trace_experiment':True,'pcm_duration_ms':3000}
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        for change in ({'pcm_gpio_trace_experiment':False},{'pcm_gpio_trace_experiment':1},
                       {'pcm_duration_ms':1000},{'pcm_restart_experiment':True},
                       {'pcm_recovery_experiment':True},{'pcm_wrong_key_role':0}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':b},peer_reset=True)
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for args in ([],['--pcm-session'],['--pcm-session','--pcm-duration-ms','1000'],
                     ['--pcm-session','--pcm-duration-ms','3000','--pcm-restart']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',['build_audio','unused','--pcm-gpio-trace']+args), \
                 contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_fresh_pair_requires_matching_secure_opt_in(self):
        b={'pcm_session_audit':True,'pcm_secure_experiment':True,'parent_fresh_pair_experiment':True}
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        for change in ({'parent_fresh_pair_experiment':False},{'parent_fresh_pair_experiment':1},
                       {'pcm_secure_experiment':False}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
             patch('sys.argv',['build_audio','unused','--parent-fresh-pair']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:build_audio.main()
            self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_wrong_key_requires_matching_explicit_aligned_role(self):
        for role in (0,1):
            b={'pcm_session_audit':True,'pcm_secure_experiment':True,
               'pcm_layout_capture_experiment':True,'pcm_tx_align4_experiment':True,
               'pcm_wrong_key_role':role}
            self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
            for change in ({'pcm_wrong_key_role':1-role},{'pcm_wrong_key_role':None},
                           {'pcm_wrong_key_role':True},{'pcm_wrong_key_role':2},
                           {'pcm_tx_align4_experiment':False}):
                with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
             patch('sys.argv',['build_audio','unused','--pcm-wrong-key-role','0','--pcm-secure']), \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:build_audio.main()
            self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_alignment_requires_matching_secure_captures(self):
        b={'pcm_secure_experiment':True,'pcm_layout_capture_experiment':True,
           'pcm_tx_align4_experiment':True,'pcm_session_audit':True}
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        for change in ({'pcm_tx_align4_experiment':False},{'pcm_tx_align4_experiment':1},
                       {'pcm_layout_capture_experiment':False},{'pcm_secure_experiment':False}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
             patch('sys.argv',['build_audio','unused','--pcm-tx-align4','--pcm-secure']), \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:build_audio.main()
            self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_layout_capture_requires_matching_secure_pair(self):
        b={'pcm_secure_experiment':True,'pcm_layout_capture_experiment':True,'pcm_session_audit':True}
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        for change in ({'pcm_layout_capture_experiment':False},{'pcm_layout_capture_experiment':1},
                       {'pcm_secure_experiment':False}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_secure_experiment=False),'b':dict(b,pcm_secure_experiment=False)})

    def test_layout_build_rejects_plain_entry_without_work(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
             patch('sys.argv',['build_audio','unused','--pcm-layout-capture','--pcm-session']), \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:build_audio.main()
            self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_secure_pair_and_no_unimplemented_reuse(self):
        b={'pcm_secure_experiment':True,'pcm_session_audit':True}
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        for change in ({'pcm_secure_experiment':False},{'pcm_secure_experiment':1},
                {'parent_auth_after_pcm_experiment':True},{'pcm_recovery_experiment':True},
                {'pcm_reconfigure_experiment':True},{'pcm_stop_test_node':1}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':b},peer_reset=True)

    def test_secure_build_rejects_mixed_modes_before_work(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for extra in ([],['--pcm-session','--parent-auth-after-pcm'],
                      ['--pcm-session','--initial-parent-interval-us','20000'],
                      ['--pcm-session','--pcm-20ms-experiment'],['--pcm-session','--pcm-recovery']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',['build_audio','unused','--pcm-secure',*extra]), \
                 contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_period_switch_pair_and_capture_budget(self):
        b={'pcm_period_switch_experiment':True,'pcm_reconfigure_experiment':True,
           'pcm_session_audit':True,'pcm_duration_ms':3000,'pcm_duration_explicit':True,
           'initial_parent_interval_us':10000}
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        self.assertEqual(capture_budget_ms({'a':b,'b':b}),24000)
        for change in ({'pcm_period_switch_experiment':False},{'pcm_period_switch_experiment':1},
                       {'pcm_reconfigure_experiment':False},{'pcm_recovery_experiment':True}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})
        with self.assertRaises(ValueError):
            capture_budget_ms({n:dict(b,pcm_duration_ms=1010) for n in ('a','b')})

    def test_period_switch_invalid_build_modes_do_no_work(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for extra in ([],['--pcm-session'],['--pcm-session','--pcm-reconfigure','--pcm-20ms-experiment'],
                      ['--pcm-session','--pcm-reconfigure','--pcm-duration-ms','1010']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',['build_audio','unused','--pcm-period-switch',*extra]), \
                 contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_reconfiguration_build_rejects_mixed_modes_before_work(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        for extra in ([],['--pcm-session','--pcm-restart'],['--pcm-session','--pcm-recovery'],
                      ['--pcm-session','--pcm-20ms-experiment'],
                      ['--pcm-session','--initial-parent-interval-us','20000'],
                      ['--pcm-session','--pcm-stop-node','2'],
                      ['--pcm-session','--pcm-fail-node','1'],
                      ['--pcm-session','--pcm-media-loss-node','2'],
                      ['--pcm-session','--hci-fragment-probe']):
            with self.subTest(extra=extra),tempfile.TemporaryDirectory() as tmp, \
                 patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',['build_audio','unused','--pcm-reconfigure',*extra]), \
                 contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_reconfiguration_pair_and_two_stream_capture_budget(self):
        b={'pcm_reconfigure_experiment':True,'pcm_session_audit':True,
           'pcm_duration_ms':3000,'pcm_duration_explicit':True,'initial_parent_interval_us':10000}
        pair={'a':b,'b':b}
        self.assertEqual(campaign_profile(pair),(10000,320,False))
        self.assertEqual(capture_budget_ms(pair),21000)
        default=dict(b,pcm_duration_ms=1000,pcm_duration_explicit=False)
        self.assertEqual(capture_budget_ms({'a':default,'b':default}),17000)
        self.assertEqual(capture_budget_ms({'a':{},'b':{}}),0)
        single=dict(b,pcm_reconfigure_experiment=False)
        self.assertEqual(capture_budget_ms({'a':single,'b':single}),18000)
        for key,value in [('pcm_reconfigure_experiment',False),('pcm_reconfigure_experiment',1),
                          ('pcm_session_audit',1),('initial_parent_interval_us',20000),
                          ('pcm_restart_experiment',True),('pcm_recovery_experiment',True),
                          ('pcm_stop_test_node',2),('pcm_media_loss_node',1),
                          ('pcm_fail_acquisition',2),('pcm_preinit_stop_probe',True),('hci_fragment_probe',True)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                campaign_profile({'a':b,'b':dict(b,**{key:value})})
        with self.assertRaises(ValueError):campaign_profile(pair,peer_reset=True)
        for key,value in [('pcm_duration_ms',4000),('pcm_duration_ms',True),('pcm_duration_ms',0),
                          ('pcm_duration_ms',1001),('pcm_duration_ms',86400010),
                          ('pcm_duration_explicit',False),('pcm_duration_explicit',1)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                capture_budget_ms({'a':b,'b':dict(b,**{key:value})})

    def test_source_lead_is_explicit_build_policy(self):
        base={'pcm_period_us':20000,'pcm_sdu_bytes':640,'pcm_20ms_experiment':True}
        changed=dict(base,pcm_source_lead_us=5000,pcm_source_5ms_lead_experiment=True)
        self.assertEqual(source_lead({}),5000);self.assertEqual(source_lead(base),10000)
        self.assertEqual(source_lead(changed),5000)
        self.assertEqual(paired({'a':changed,'b':changed}),(20000,640,True))
        with self.assertRaises(ValueError):paired({'a':changed,'b':base})
        for bad in (dict(base,pcm_source_lead_us=5000),dict(base,pcm_source_5ms_lead_experiment=True),
                    dict(changed,pcm_source_lead_us=True),dict(changed,pcm_source_lead_us=2000),
                    dict(changed,pcm_source_5ms_lead_experiment=1),dict(changed,pcm_source_5ms_lead_experiment=False),
                    dict(changed,pcm_period_us=10000,pcm_sdu_bytes=320,pcm_20ms_experiment=False)):
            with self.assertRaises(ValueError):source_lead(bad)

    def test_late_preparation_is_not_a5ms_audio_period(self):
        from pcm_observation_evidence import source_origin_observation as observe
        raw=(b'[AUDIOPCM] BOOT pcm_source_policy=lead5ms20\n'
             b'[AUDIOPCM] SOURCE_ORIGIN generation=1 producer_us=20000 origin_us=35000 pending=0 waiting=0 period_us=20000 lead_us=5000 irq=0\n'
             b'[AUDIOPCM] SOURCE_SAMPLE slot=0 generation=1 ticket=1 index=0 generated_us=35000 before_us=35200 accepted_us=35300 irq=0\n')
        r=observe(raw,20000,5000);self.assertTrue(r['pass'])
        self.assertEqual(r['rows'][0]['predicted_producer_us'],40000)
        self.assertEqual(r['rows'][0]['accepted_to_prediction_us'],4700)
        self.assertFalse(observe(raw,20000)['pass'])
        for bad in (raw.replace(b'lead5ms20',b'half'),raw.replace(b'lead5ms20',b'unknown'),
                    raw.split(b'\n',1)[1],raw.replace(b'origin_us=35000',b'origin_us=30000'),
                    raw.replace(b'period_us=20000',b'period_us=5000'),raw.replace(b'lead_us=5000',b'lead_us=10000')):
            self.assertFalse(observe(bad,20000,5000)['pass'])
        with self.assertRaises(ValueError):observe(raw,10000,10000)
        with self.assertRaises(ValueError):observe(raw,20000,True)

    def test_build_rejects_source_experiment_without20ms_before_work(self):
        import contextlib,io,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import build_audio
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
             patch('sys.argv',['build_audio','unused','--pcm-source-5ms-lead']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:build_audio.main()
            self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test20ms_campaign_preflight_allows_only_explicit_unmixed_recovery(self):
        b={'pcm_period_us':20000,'pcm_sdu_bytes':640,'pcm_20ms_experiment':True,
           'pcm_session_audit':True,'pcm_recovery_experiment':True}
        self.assertEqual(campaign_profile({'a':b,'b':b},True),(20000,640,True))
        self.assertEqual(campaign_profile({'a':{},'b':{}},True),(10000,320,False))
        for k in ('pcm_restart_experiment','pcm_stop_test_node','pcm_media_loss_node',
                  'pcm_fail_acquisition','pcm_preinit_stop_probe','hci_fragment_probe'):
            for reset in (False,True):
                with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**{k:True})},reset)
        for k in ('pcm_session_audit','pcm_recovery_experiment'):
            for value in (False,None,1):
                with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**{k:value})},True)
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':{}},True)

    def test_explicit_metadata_never_inferred_or_mixed(self):
        good={'pcm_period_us':20000,'pcm_sdu_bytes':640,'pcm_20ms_experiment':True}
        self.assertEqual(selected({}),(10000,320,False))
        self.assertEqual(paired({'a':good,'b':good}),(20000,640,True))
        for key,value in [('pcm_period_us',True),('pcm_period_us',5000),('pcm_sdu_bytes',320),('pcm_sdu_bytes','640'),('pcm_20ms_experiment',1),('pcm_20ms_experiment',False)]:
            with self.assertRaises(ValueError):selected(dict(good,**{key:value}))
        for key in good:
            with self.assertRaises(ValueError):selected({k:v for k,v in good.items() if k!=key})
        with self.assertRaises(ValueError):paired({'a':good,'b':{}})
        with self.assertRaises(ValueError):paired({'a':good})

    def test_configuration_vectors_keep_other_fields(self):
        a=codec();b=codec(20000)
        self.assertEqual(b,a.replace(b'\x06\x02\x40\x01',b'\x06\x02\x80\x02'))
        self.assertEqual(qos(20000),qos()[:5]+b'\x20\x4e\x00\x80\x02'+qos()[10:])
        self.assertEqual(vectors(3,1,1,20000)[1],vectors(3,1,1)[1])
        with self.assertRaises(ValueError):codec(5000)

    def test_duration20_keeps_delivery_and_retirement_gates(self):
        for node in (1,2):
            raw=samples20(pcm_cases.DurationEvidence.trace(node),node).replace(b'bytes=320 period_us=10000',b'bytes=640 period_us=20000')
            for a,b in [(b'submitted=6000',b'submitted=3000'),(b'received=6000',b'received=3000'),(b'tx_error=6000',b'tx_error=3000'),(b'consumed=5994',b'consumed=2997')]:raw=raw.replace(a,b)
            self.assertTrue(duration_observation(raw,node,60000,20000)['pass'])
            for policy in (b'half',b'lead5ms20'):
                marked=raw.replace(b'pcm_duration_ms=60000',b'pcm_duration_ms=60000 pcm_source_policy='+policy)
                self.assertTrue(duration_observation(marked,node,60000,20000)['pass'])
                self.assertFalse(duration_observation(marked.replace(b'bad=0',b'bad=1'),node,60000,20000)['pass'])
            self.assertFalse(duration_observation(raw,node,60000)['pass'])
            for a,b in [(b'received=3000',b'received=2996'),(b'rx_bytes=1920000',b'rx_bytes=960000'),(b'credits=2',b'credits=1'),(b'bad=0',b'bad=1'),(b'period_us=20000',b'period_us=10000')]:
                self.assertFalse(duration_observation(raw.replace(a,b),node,60000,20000)['pass'])
            self.assertTrue(_pcm_samples_valid(raw,node,1,1,20000))
            self.assertFalse(_pcm_samples_valid(raw.replace(b'bytes=640',b'bytes=639'),node,1,1,20000))
            self.assertFalse(_pcm_samples_valid(raw.replace(b'crc=',b'crc=0'),node,1,1,20000))

    def test_formal_method_and_callback_scope20(self):
        for node in (1,2):
            for role in (0,1):
                raw=samples20(trace(node,role),node).replace(vectors(3,1,1)[0].hex().encode(),vectors(3,1,1,20000)[0].hex().encode()).replace(b'rx_bytes=96000',b'rx_bytes=192000')
                args=(node,role,{'local_method':17,'peer_method':33},{'peer_media':1})
                checks,_=pcm_session_checks(raw,*args,period_us=20000)
                self.assertTrue(all(checks.values()),checks)
                bad,_=pcm_session_checks(raw,*args)
                self.assertFalse(bad['pcm_method_wire'] if node==1 else bad['pcm_service_wire']);self.assertFalse(bad['pcm_callback_digests'])
                unknown,_=pcm_session_checks(raw.replace(b'sent=300 tx_error=0',b'sent=0 tx_error=300'),*args,period_us=20000)
                self.assertFalse(unknown['pcm_tx_success']);self.assertTrue(unknown['pcm_completion_accounting'])

    def test_actual_parent_target20_and_late_sample_guards(self):
        for role in (0,1):
            raw=capture(20000,role).replace(b'initial_parent_interval_us=20000 native=160 target_us=10000',b'initial_parent_interval_us=10000 native=80 target_us=20000').replace(b'from_interval=160 interval=80',b'from_interval=80 interval=160').replace(b' interval=80',b' interval=160')
            self.assertTrue(update_observation(raw,10000,role,20000)['pass'])
            self.assertFalse(update_observation(raw,10000,role)['pass'])
            self.assertFalse(update_observation(raw.replace(b'interval=160 sequence',b'interval=80 sequence'),10000,role,20000)['pass'])
            if not role:self.assertFalse(update_observation(raw.replace(b'observed_us=200',b'observed_us=99'),10000,role,20000)['pass'])

    def test_experimental_marker_requires_manifest_selection(self):
        raw=b'[AUDIOPCM] OPEN_TIMING generation=1 epoch=1 role=0 radio_profile=ws63-pcm-gfsk1m-v2-experimental iob_open_lead_events=20 seen=31 queued_us=1 proposed_us=2 accepted_us=3 constructed_us=4 ready_us=5 reference=100 instant=1720 irq=0\n'
        self.assertTrue(open_timing_observation(raw,20,True)['pass'])
        self.assertFalse(open_timing_observation(raw,20)['pass'])
        for a,b in [(b'v2-experimental',b'v3'),(b'irq=0',b'irq=1'),(b'seen=31',b'seen=15')]:
            self.assertFalse(open_timing_observation(raw.replace(a,b),20,True)['pass'])

    def test_exact_wire_budget_and_source_phase(self):
        from pcm_observation_evidence import source_origin_observation
        wire=expected_wire(3220,20000)
        self.assertTrue(wire_matches(wire.hex(),20000))
        self.assertFalse(wire_matches(wire.hex(),10000))
        for index in range(6,len(wire)):
            changed=bytearray(wire);changed[index]^=1
            self.assertFalse(wire_matches(changed.hex(),20000),index)
        raw=(b'[AUDIOPCM] SOURCE_ORIGIN generation=1 producer_us=20000 origin_us=50000 pending=0 waiting=0 period_us=20000 lead_us=10000 irq=0\n'
             b'[AUDIOPCM] SOURCE_SAMPLE slot=0 generation=1 ticket=1 index=0 generated_us=50000 before_us=50200 accepted_us=50300 irq=0\n')
        self.assertTrue(source_origin_observation(raw,20000)['pass'])
        self.assertFalse(source_origin_observation(raw)['pass'])
        self.assertFalse(source_origin_observation(raw.replace(b'lead_us=10000',b'lead_us=5000'),20000)['pass'])

    def test_full_analyzer_parent_reference_and_wire_use_selected_period(self):
        import tempfile,json
        from pathlib import Path
        from analyze_control import analyze
        raw=samples20(trace(1),1).replace(vectors(3,1,1)[0].hex().encode(),vectors(3,1,1,20000)[0].hex().encode()).replace(expected_wire(10000).hex().encode(),expected_wire(10000,20000).hex().encode())
        raw=b'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT ws63-audio-control-node-1\nLLCP_BOUND acb=0 role=0 generation=1 host_tid=15\n'+raw
        for sample,remote in [(1,20000),(2,28000)]:
            raw+=(f'CLOCK_REFERENCE sample={sample} generation=1 role=0 seq={sample} event={sample} remote={remote} local={remote} fine=0 interval=160 age_us=50 instant={remote+800} delay_us=37 projected={remote+800} projected_fine=37 quality=uncalibrated irq=0\n'
                f'PARENT sample={sample} acb=0 generation=1 role=0 seq={sample} interval=160 duration88=8 duration92=8 timeout_native=200 addr_type=0 peer=026300000002 wire_map=feffbfffffffffffff3f sed_map=ffffffffffffffffff0f revalidated=1 prior_result=0 irq=0\n').encode()
        expected={'node':1,'pcm_session_audit':True,'service_channel_audit':True,'llcp_binding_audit':True,'radio_reference_audit':True,'parent_context_audit':True,'pcm_period_us':20000,'pcm_sdu_bytes':640,'pcm_20ms_experiment':True}
        with tempfile.TemporaryDirectory() as name:
            p=Path(name);(p/'campaign.json').write_text(json.dumps({'expected_boards':{'301':expected}}))
            for content,ok in [(raw,True),(raw.replace(b'interval=160',b'interval=80'),False)]:
                (p/'301.uart.bin').write_bytes(content);r=analyze(p);c=r['boards']['301']['checks']
                self.assertEqual(c['parent_fields'],ok);self.assertEqual(c['radio_reference_math'],ok)
                self.assertTrue(c['configured_radio_profile']);self.assertTrue(c['pcm_radio_wire'])
                self.assertFalse(r['pass']) # partial synthetic record is not a full trial
            expected.update(pcm_source_lead_us=5000,pcm_source_5ms_lead_experiment=True)
            (p/'campaign.json').write_text(json.dumps({'expected_boards':{'301':expected}}))
            marked=raw.replace(b'BOOT fixture',b'BOOT fixture pcm_source_policy=lead5ms20')
            marked+=(b'[AUDIOPCM] SOURCE_ORIGIN generation=1 producer_us=20000 origin_us=35000 pending=0 waiting=0 period_us=20000 lead_us=5000 irq=0\n'
                     b'[AUDIOPCM] SOURCE_SAMPLE slot=0 generation=1 ticket=1 index=0 generated_us=35000 before_us=35200 accepted_us=35300 irq=0\n')
            for content,ok in [(marked,True),(marked.replace(b'lead5ms20',b'half'),False),
                               (marked.replace(b'SOURCE_ORIGIN',b'MISSING'),False)]:
                (p/'301.uart.bin').write_bytes(content);r=analyze(p)
                self.assertEqual(r['boards']['301']['checks']['pcm_source_policy'],ok)
                self.assertFalse(r['pass'])
