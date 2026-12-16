#!/usr/bin/env python3
"""Reset the authorized pair and capture a one-shot normal SLE/SSAP exercise.
No flashing; requires the matching --control-node 1/2 builds already installed.
"""
import argparse
from pcm_profile import periodic_body_capture_profile,campaign_profile,source_lead,capture_budget_ms,coordinator_revisions,discovery_query_capture_profile,rx_reserve_irq_policy,relay_submit_policy
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess
import time
from hardware_session import ROOT, Session
from provenance import repository_state
from analyze_control import analyze
from parent_timeout import paired_timeout
from parent_update_evidence import paired_initial_interval
from commissioning import paired_policy, paired_open_lead
from startup import paired_startup


def both_streaming(data):
    """Both current boot epochs must still report completed STREAMING."""
    if len(data)!=2:return False
    pattern=rb'\[AUDIOPCM\] EVENT type=(\d+) op=(\d+) result=(-?\d+) state=(\d+) sync=(\d+) generation=(\d+) irq=0\r?\n'
    for raw in data.values():
        events=list(re.finditer(pattern,raw))
        starts=[m for m in events if m.groups()[:4]==(b'0',b'3',b'0',b'4')]
        if not starts or not events or events[-1][3]!=b'0' or events[-1][4]!=b'4':return False
        tail=raw[starts[-1].end():]
        if b'[AUDIOCTRL] FAIL ' in tail or re.search(rb'\[AUDIOCTRL\] CONNECTION [^\r\n]* state=2 ',tail):return False
    return True


def both_native_ready(data):
    """Live OPEN readiness, explicitly NOT public START or formal PCM proof."""
    from secure_pcm_evidence import _row
    if len(data)!=2:return False
    values=[]
    for raw in data.values():
        r=_row(raw,'SERVICE_CHANNEL_READY','generation epoch role handle associated tx rx observed_generation status irq','CTRL')
        if (not r or r['generation']!=1 or r['epoch']!=1 or r['observed_generation']!=1 or
            r['role'] not in (0,1) or not 0<=r['handle']<65535 or r['associated']!=3 or
            r['tx']!=1 or r['rx']!=1 or r['irq']!=0 or not 0<=r['status']<65536 or
            not re.fullmatch('[0-9a-f]{112}',str(r.get('wire'))) or
            not re.fullmatch('[0-9a-f]{20}',str(r.get('map')))):return False
        tail=raw[raw.find(b'[AUDIOCTRL] SERVICE_CHANNEL_READY '):]
        if any(tag in tail for tag in (b'[AUDIOCTRL] FAIL ',b'SERVICE_CHANNEL_RETIRED ',
            b'SERVICE_CHANNEL_FAULT_RETIRED ',b'[AUDIOCTRL] END ')) or re.search(rb'\[AUDIOCTRL\] CONNECTION [^\r\n]* state=2 ',tail):return False
        values.append(r)
    return {r['role'] for r in values}=={0,1} and values[0]['wire']==values[1]['wire'] and values[0]['map']==values[1]['map']


def current_boot(data, reset_offset, pcm_required=False):
    """Exclude pre-reset UART bytes and wait for the new control startup.

    PCM BOOT precedes CONTROL BOOT by the startup delay. During that gap old
    START events must not qualify, even when CONTROL BOOT has not arrived yet.
    A subsequent PCM reboot also invalidates the prior control epoch immediately.
    """
    raw=data[reset_offset:]
    control=raw.rfind(b'[AUDIOCTRL] BOOT ')
    if control<0:return b''
    if pcm_required:
        pcm=raw.rfind(b'[AUDIOPCM] BOOT ')
        if pcm<0 or pcm>control:return b''
    return raw[control:]


def fault_reset_request(client,server_delay=None,client_delay=None):
    """Select one authorized physical target, independently of G/T survivor."""
    if client not in ('23121301','23121305') or (server_delay is not None and client_delay is not None):
        raise ValueError('one authorized client and one fault target required')
    delay=server_delay if server_delay is not None else client_delay
    if delay is None:return None,None
    if not 50<=delay<=1000:raise ValueError('fault delay must be50..1000ms after the selected owned trigger')
    return (('23121305' if client=='23121301' else '23121301') if server_delay is not None else client),delay



def acquisition_fixture(expected):
    """Paired explicit opt-in; never preserve a window based only on UART text."""
    values=[b.get('pcm_fail_acquisition') for b in expected.values()]
    if not any(values):return None
    if len(values)!=2 or not values[0] or values[0]!=values[1]:raise ValueError('matching acquisition fixture on both builds required')
    probe=values[0]
    if probe.get('node') not in (1,2) or probe.get('after') not in range(7):raise ValueError('invalid acquisition fixture')
    if not all(b.get('pcm_recovery_experiment') and not b.get('pcm_stop_test_node') and
               not b.get('pcm_restart_experiment') and not b.get('hci_fragment_probe') for b in expected.values()):
        raise ValueError('acquisition fixture requires unmixed recovery builds')
    return probe


def media_loss_fixture(expected):
    values=[b.get('pcm_media_loss_node') for b in expected.values()]
    if all(v is None for v in values):return None
    if len(values)!=2 or any(type(v) is not int or v not in (1,2) for v in values) or values[0]!=values[1]:raise ValueError('matching media loss fixture required')
    if not all(b.get('pcm_recovery_experiment') and not b.get('pcm_stop_test_node') and
               not b.get('pcm_restart_experiment') and not b.get('pcm_fail_acquisition') and
               not b.get('hci_fragment_probe') for b in expected.values()):
        raise ValueError('media loss requires unmixed recovery builds')
    return {'node':values[0],'accepted_before_loss':20,'drop_window_us':1500000}


def capture_stop_reason(data,preserve_interval):
    if preserve_interval:return None
    if any(b'[AUDIOCTRL] FAIL' in raw for raw in data.values()):return 'control_failure'
    if data and all(b'[AUDIOCTRL] END' in raw for raw in data.values()):return 'control_complete'
    return None


def reset_command(hs,serial,capture_boundary=False,*,coupler_rf=False):
    allowed=('23121301','23121309') if coupler_rf is True else ('23121301','23121305')
    if type(coupler_rf) is not bool or serial not in allowed:raise ValueError('authorized reset serial required')
    body=('init; poll off; adapter assert srst; echo CAPTURE_RESET_ASSERTED; sleep 3000; '
          'adapter deassert srst; echo CAPTURE_RESET_RELEASED; sleep 100; shutdown') if capture_boundary else (
          'init; poll off; adapter assert srst; sleep 100; adapter deassert srst; sleep 100; shutdown')
    return [str(hs/'openocd'),'-s',str(hs),'-f','jlink.cfg','-c',
        f'adapter serial {serial}; adapter speed 4000; gdb_port disabled; tcl_port disabled; telnet_port disabled; set WS63_FLASH 0; reset_config srst_only srst_nogate',
        '-f','ws63.cfg','-c',body]


def held_reset_boundary(session,serial,log,clock=time.monotonic):
    """Record one host drain boundary while observed nRESET remains asserted.

    No UART bytes are deleted and this is not a physical USB/edge error bound.
    If assertion was not witnessed live, do not manufacture a reset offset.
    """
    started=clock();last_change=started;previous=len(session.data[serial]);asserted=None
    while clock()-started<2.5:
        session.collect(0.02);now=clock();raw=log.read_bytes()
        if raw.count(b'CAPTURE_RESET_ASSERTED')>1 or b'CAPTURE_RESET_RELEASED' in raw:
            raise RuntimeError('reset released/duplicated before verified UART drain boundary')
        if b'CAPTURE_RESET_ASSERTED' not in raw:continue
        if asserted is None:asserted=now;last_change=now
        current=len(session.data[serial])
        if current!=previous:previous=current;last_change=now
        if now-asserted>=0.5 and now-last_change>=0.2:
            return dict(version=1,offset=current,held_observed_s=now-asserted,quiet_observed_s=now-last_change,
                uart_offsets={peer:len(value) for peer,value in session.data.items()},
                scope='host UART drain while assertion marker observed and release not observed; not physical edge/USB latency bound')
    raise RuntimeError('no verified held-reset UART drain boundary; preserve capture and do not restart')


def save_campaign_manifest(out, manifest):
    checkpoint = out / 'campaign-progress.json'
    checkpoint.write_text(json.dumps(manifest, indent=2) + '\n')
    checkpoint.replace(out / 'campaign.json')


def main():
    p=argparse.ArgumentParser(); p.add_argument('name')
    p.add_argument('--node1-build',type=Path,required=True); p.add_argument('--node2-build',type=Path,required=True)
    p.add_argument('--client-serial',choices=('23121301','23121305','23121309'),default='23121301')
    p.add_argument('--coupler-rf',action='store_true',help='explicit authorized301/309 normal IOB scope; no factory commands or RF source control')
    fault=p.add_mutually_exclusive_group()
    fault.add_argument('--reset-server-after-stream-ms',type=int,
                   help='fault injection: nRESET the peer after both real public START events; normal verdict is NOT waived')
    fault.add_argument('--reset-client-after-stream-ms',type=int,
                   help='fault injection: nRESET the client so the server/T must retire its resources; no recovery success implied')
    p.add_argument('--seconds',type=int,default=100)
    p.add_argument('--full-window',action='store_true',help='retain requested observation duration after control FAIL/END; no device or verdict change')
    p.add_argument('--discovery-query-capture',action='store_true',help='explicit candidate client / known-peer standard server query; no PCM or media verdict')
    p.add_argument('--gfsk2m-capture',action='store_true',help='explicit dual WS63 opaque secure 2 MHz control, full window only')
    p.add_argument('--gfsk2m-ac1',action='store_true',help='only paired AC1 diagnostic images with --gfsk2m-capture')
    p.add_argument('--gfsk2m-stop-journal',action='store_true',help='G301 AC1 with T305 STOP-only journal, full window')
    p.add_argument('--periodic-body-capture',action='store_true',help='explicit secure periodic BODY/r1 bounded capture; separate observer, aggregate remains unqualified')
    p.add_argument('--periodic-body-fault-capture',action='store_true',help='explicit BODY peer-reset retirement capture; requires periodic capture and one reset target, never normal PCM or automatic recovery acceptance')
    p.add_argument('--periodic-body-fault-trigger',choices=('public-start','native-ready'),default='public-start',help='native-ready uses existing live OPEN records; not a public START witness, only for explicit BODY fault capture')
    p.add_argument('--body-transport-capture',action='store_true',help='explicit secure BODY-over-opaque envelope capture; dedicated observer only, aggregate remains unqualified')
    p.add_argument('--tx-pressure-capture',action='store_true',help='explicit bounded readonly NO_CREDIT trace, requires BODY capture; no retry or verdict waiver')
    a=p.parse_args()
    if a.gfsk2m_ac1 and not a.gfsk2m_capture:p.error('--gfsk2m-ac1 requires --gfsk2m-capture')
    if a.gfsk2m_stop_journal and (not a.gfsk2m_ac1 or a.client_serial!='23121301'):
        p.error('--gfsk2m-stop-journal requires --gfsk2m-ac1 and G301/T305')
    if a.discovery_query_capture and (a.periodic_body_capture or a.body_transport_capture or a.tx_pressure_capture or
        a.coupler_rf or a.periodic_body_fault_capture or a.reset_server_after_stream_ms is not None or a.reset_client_after_stream_ms is not None):
        p.error('discovery query capture excludes media/RF/fault injection')
    if a.tx_pressure_capture and not a.body_transport_capture:p.error('TX pressure requires explicit BODY capture')
    if a.gfsk2m_capture and (not a.full_window or a.discovery_query_capture or a.body_transport_capture
           or a.periodic_body_capture or a.coupler_rf or a.reset_server_after_stream_ms is not None
           or a.reset_client_after_stream_ms is not None):
        p.error('WS63 GFSK2M requires the full paired window without other diagnostics')
    if a.periodic_body_capture and (a.body_transport_capture or a.tx_pressure_capture):p.error('periodic and FIFO BODY captures are distinct scopes')
    if Path(a.name).name!=a.name or a.name in ('.','..'): p.error('new artifact directory name required')
    if not 15<=a.seconds<=90000: p.error('seconds15..90000 required')
    if a.coupler_rf and (a.client_serial not in ('23121301','23121309') or
        not a.periodic_body_capture or a.reset_server_after_stream_ms is not None or
        a.reset_client_after_stream_ms is not None or a.periodic_body_fault_capture):
        p.error('coupler scope requires normal301/309 periodic capture, no fault/reset injection')
    try:fault_serial,fault_delay=(None,None) if a.coupler_rf else fault_reset_request(a.client_serial,a.reset_server_after_stream_ms,a.reset_client_after_stream_ms)
    except ValueError as error:p.error(str(error))
    if a.periodic_body_fault_capture and (not a.periodic_body_capture or fault_delay is None):
        p.error('BODY fault capture requires periodic capture and exactly one peer-reset request')
    if a.periodic_body_fault_trigger!='public-start' and not a.periodic_body_fault_capture:
        p.error('native-ready fault trigger requires explicit periodic BODY fault capture')
    server=('23121309' if a.client_serial=='23121301' else '23121301') if a.coupler_rf else ('23121305' if a.client_serial=='23121301' else '23121301')
    order=[server,a.client_serial]; builds={a.client_serial:a.node1_build,server:a.node2_build}
    expected={}
    for sn,b in builds.items():
        raw_manifest=(b/'manifest.json').read_bytes()
        m=json.loads(raw_manifest); node=1 if sn==a.client_serial else 2
        try:lead=source_lead(m)
        except ValueError as error:p.error(str(error))
        if m.get('control_node')!=node: p.error('build control-node mismatch')
        image=b/'ws63-audio-sign.bin'; signed=image.read_bytes();digest=hashlib.sha256(signed).hexdigest()
        if digest!=m['files']['ws63-audio-sign.bin']['sha256']: p.error('build image hash mismatch')
        if a.gfsk2m_capture:
            from gfsk2m_profile import installed_profile
            try:installed_profile(m,signed)
            except ValueError as error:p.error(str(error))
            if a.gfsk2m_ac1!=('pcm_gfsk2m_ac1_version' in m):
                p.error('paired GFSK2M suite must match --gfsk2m-ac1 on both boards')
            if (a.gfsk2m_stop_journal and sn=='23121305')!=('pcm_gfsk2m_stop_journal_version' in m):
                p.error('STOP-only responder must match --gfsk2m-stop-journal')
        elif 'pcm_gfsk2m_version' in m or b'PCM_GFSK2M_' in signed:
            p.error('GFSK2M control requires explicit --gfsk2m-capture')
        timer_audit=m['files'].get('owned-hci-timer-link-audit.json')
        if timer_audit and hashlib.sha256((b/'owned-hci-timer-link-audit.json').read_bytes()).hexdigest()!=timer_audit['sha256']:
            p.error('owned HCI timer link audit hash mismatch')
        expected[sn]={'node':node,'build':str(b.resolve()),'image_sha256':digest,
                      'owned_hci_timer_audit':bool(timer_audit),
                      'sle_only_boot_version':m.get('sle_only_boot_version',0),
                      'llcp_binding_audit':m.get('llcp_binding_audit',False),
                      'service_channel_audit':m.get('service_channel_audit',False),
                      'native_tx_drain_version':m.get('native_tx_drain_version',0),
                      'native_rx_drain_version':m.get('native_rx_drain_version',0),
                      'pcm_stop_tail_version':m.get('pcm_stop_tail_version',0),
                      'pcm_stop_cancel_version':m.get('pcm_stop_cancel_version',0),
                      'pcm_normal_stop_version':m.get('pcm_normal_stop_version',0),
                      'native_acb_timeout_version':m.get('native_acb_timeout_version',0),
                      'pcm_irq_queue_version':m.get('pcm_irq_queue_version',0),
                      'pcm_relay_ready_priority_version':m.get('pcm_relay_ready_priority_version',0),
                      'pcm_application_radio_role_version':m.get('pcm_application_radio_role_version',0),
                      'pcm_client_radio_role':m.get('pcm_client_radio_role',-1),
                      'pcm_stop_slow_version':m.get('pcm_stop_slow_version',0),
                      'pcm_stop_slow_node':m.get('pcm_stop_slow_node',0),
                      'pcm_stop_slow_us':m.get('pcm_stop_slow_us',0),
                      'pcm_stop_failure_version':m.get('pcm_stop_failure_version',0),
                      'pcm_fault_source_version':m.get('pcm_fault_source_version',0),
                      'pcm_fault_stream_version':m.get('pcm_fault_stream_version',0),
                      'pcm_baseline_journal_version':m.get('pcm_baseline_journal_version',0),
                      'device_discovery_radio_version':m.get('device_discovery_radio_version',0),
                      'device_discovery_only':m.get('device_discovery_only',False),
                      'device_connect_version':m.get('device_connect_version',0),
                      'device_server_version':m.get('device_server_version',0),
                      'native_ssap_handoff_version':m.get('native_ssap_handoff_version',0),
                      'peer_discovery_version':m.get('peer_discovery_version',0),
                      'peer_discovery_only':m.get('peer_discovery_only',False),
                      'peer_session_version':m.get('peer_session_version',0),
                      'peer_prepare_version':m.get('peer_prepare_version',0),
                      'acquisition_normalization_version':m.get('acquisition_normalization_version',0),
                      'pcm_session_audit':m.get('pcm_session_audit',False),
                      'pcm_body_transport_version':m.get('pcm_body_transport_version',0),
                      'pcm_body_observation_version':m.get('pcm_body_observation_version',0),
                      'pcm_tx_pressure_version':m.get('pcm_tx_pressure_version',0),
                      'pcm_playout_wake_version':m.get('pcm_playout_wake_version',0),
                      'pcm_tx_counter_window_audit':m.get('pcm_tx_counter_window_audit',False),
                      'pcm_tx_origin_audit':m.get('pcm_tx_origin_audit',False),
                      'pcm_source_credit_audit':m.get('pcm_source_credit_audit',False),
                      'pcm_radio_task_clock_audit':m.get('pcm_radio_task_clock_audit',False),
                      'pcm_rx_identity_audit':m.get('pcm_rx_identity_audit',False),
                      'pcm_rx_task_window_audit':m.get('pcm_rx_task_window_audit',False),
                      'pcm_tx_acceptance_audit':m.get('pcm_tx_acceptance_audit',False),
                      'pcm_tx_checked_copy_experiment':m.get('pcm_tx_checked_copy_experiment',False),
                      'pcm_service_timing_experiment':m.get('pcm_service_timing_experiment',False),
                      'pcm_source_budget_experiment':m.get('pcm_source_budget_experiment',False),
                      'pcm_source_jobs_audit':m.get('pcm_source_jobs_audit',False),
                      'pcm_r1_failures_audit':m.get('pcm_r1_failures_audit',False),
                      'pcm_host_stage_version':m.get('pcm_host_stage_version',0),
                      'pcm_host_history_version':m.get('pcm_host_history_version',0),
                      'pcm_body_host_history_version':m.get('pcm_body_host_history_version',0),
                      'pcm_body_retained_identity_version':m.get('pcm_body_retained_identity_version',0),
                      'pcm_relay_budget_audit':m.get('pcm_relay_budget_audit',False),
                      'pcm_kernel_context_version':m.get('pcm_kernel_context_version',0),
                      'pcm_schedule_trace_version':m.get('pcm_schedule_trace_version',0),
                      'pcm_due_service_experiment':m.get('pcm_due_service_experiment',False),
                      'pcm_due_service_stage':m.get('pcm_due_service_stage','tail' if m.get('pcm_due_service_experiment',False) else None),
                      'pcm_due_priority_version':m.get('pcm_due_priority_version',0),
                      'pcm_channel_due_version':m.get('pcm_channel_due_version',0),
                      'pcm_rx_task_dispatch_version':m.get('pcm_rx_task_dispatch_version',0),
                      'pcm_due_after_source_version':m.get('pcm_due_after_source_version',0),
                      'radio_business_review_version':m.get('radio_business_review_version',0),
                      'radio_review_catalog_version':m.get('radio_review_catalog_version',1),
                      'radio_native_review_version':m.get('radio_native_review_version',0),
                      'radio_buffer_contract_version':m.get('radio_buffer_contract_version',0),
                      'radio_frame_contract_version':m.get('radio_frame_contract_version',0),
                      'iob_parameter_exchange_version':m.get('iob_parameter_exchange_version',0),
                      'iob_update_empty_phase_version':m.get('iob_update_empty_phase_version',0),
                      'iob_media_update_phase_version':m.get('iob_media_update_phase_version',0),
                      'pcm_body_media_update_version':m.get('pcm_body_media_update_version',0),
                      'pcm_body_media_return_version':m.get('pcm_body_media_return_version',0),
                      'pcm_tx_reject_cost_version':m.get('pcm_tx_reject_cost_version',0),
                      'pcm_input_single_lock_version':m.get('pcm_input_single_lock_version',0),
                      'pcm_source_clock_diag_version':m.get('pcm_source_clock_diag_version',0),
                      'pcm_core_fault_diag_version':m.get('pcm_core_fault_diag_version',0),
                      'native_event_anomaly_version':m.get('native_event_anomaly_version',0),
                      'pcm_channel_fault_diag_version':m.get('pcm_channel_fault_diag_version',0),
                      'pcm_source_slack_version':m.get('pcm_source_slack_version',0),
                      'pcm_parent_entry_timing_version':m.get('pcm_parent_entry_timing_version',0),
                      'pcm_idle_timeout_version':m.get('pcm_idle_timeout_version',0),
                      'pcm_defer_source_arm_version':m.get('pcm_defer_source_arm_version',0),
                      'pcm_publish_atomic_version':m.get('pcm_publish_atomic_version',0),
                      'pcm_tx_controller_first_version':m.get('pcm_tx_controller_first_version',0),
                      'pcm_internal_handoff_version':m.get('pcm_internal_handoff_version',0),
                      'pcm_prepared_tx_first_version':m.get('pcm_prepared_tx_first_version',0),
                      'pcm_rx_controller_clock_version':m.get('pcm_rx_controller_clock_version',0),
                      'pcm_rx_controller_capture_version':m.get('pcm_rx_controller_capture_version',0),
                      'pcm_rx_pair_diag_version':m.get('pcm_rx_pair_diag_version',0),
                      'pcm_rx_last_good_version':m.get('pcm_rx_last_good_version',0),
                      'pcm_rx_clock_budget_version':m.get('pcm_rx_clock_budget_version',0),
                      'pcm_rx_clock_trace_version':m.get('pcm_rx_clock_trace_version',0),
                      'pcm_body_psk4m_version':m.get('pcm_body_psk4m_version',0),
                      'iob_media_retirement_version':m.get('iob_media_retirement_version',0),
                      'iob_parameter_runtime_owner_version':m.get('iob_parameter_runtime_owner_version',0),
                      'iob_parameter_runtime_exercise_version':m.get('iob_parameter_runtime_exercise_version',0),
                      'iob_diagnostic_phase_version':m.get('iob_diagnostic_phase_version',0),
                      'pcm_zero_trace_version':m.get('pcm_zero_trace_version',0),
                      'pcm_default_zero_trace_version':m.get('pcm_default_zero_trace_version',0),
                      'pcm_rx_entry_version':m.get('pcm_rx_entry_version',0),
                      'pcm_rx_admission_trace_version':m.get('pcm_rx_admission_trace_version',0),
                      'iob_diagnostic_phase_ms':m.get('iob_diagnostic_phase_ms',500),
                      'iob_parameter_trace_version':m.get('iob_parameter_trace_version',0),
                      'pcm_retired_render_version':m.get('pcm_retired_render_version',0),
                      'pcm_receive_cache_profile_version':m.get('pcm_receive_cache_profile_version',0),
                      'pcm_receive_cache_ms':m.get('pcm_receive_cache_ms',60),
                      'iob_parameter_timing_version':m.get('iob_parameter_timing_version',0),
                      'native_reference_precheck_version':m.get('native_reference_precheck_version',0),
                      'pcm_delivery_semantics_version':m.get('pcm_delivery_semantics_version',0),
                      'pcm_tx_rejection_semantics_version':m.get('pcm_tx_rejection_semantics_version',0),
                      'pcm_clock_failure_capture_version':m.get('pcm_clock_failure_capture_version',0),
                      'pcm_clock_deadline_policy_version':m.get('pcm_clock_deadline_policy_version',0),
                      'pcm_controller_clock_capture_version':m.get('pcm_controller_clock_capture_version',0),
                      'pcm_controller_clock_provider_version':m.get('pcm_controller_clock_provider_version',0),
                      'pcm_rx_notification_audit':m.get('pcm_rx_notification_audit',False),
                      'pcm_wake_budget_audit':m.get('pcm_wake_budget_audit',False),
                      'pcm_service_timing_policy':m.get('pcm_service_timing_policy'),
                      'pcm_body_timing_policy_version':m.get('pcm_body_timing_policy_version',1 if m.get('pcm_body_periodic_version') else 0),
                      'pcm_body_host_budget_us':m.get('pcm_body_host_budget_us',1000),
                      'pcm_tx_frontier_version':m.get('pcm_tx_frontier_version',0),
                      'pcm_tx_native_frontier_version':m.get('pcm_tx_native_frontier_version',0),
                      'pcm_tx_accept_frontier_version':m.get('pcm_tx_accept_frontier_version',0),
                      'pcm_ready_project_version':m.get('pcm_ready_project_version',0),
                      'pcm_post_flush_rearm_version':m.get('pcm_post_flush_rearm_version',0),
                      'pcm_post_flush_held_rx_version':m.get('pcm_post_flush_held_rx_version',0),
                      'pcm_rx_after_llcp_version':m.get('pcm_rx_after_llcp_version',0),
                      'pcm_tx_irq_cost_version':m.get('pcm_tx_irq_cost_version',0),
                      'parent_auth_after_pcm_experiment':m.get('parent_auth_after_pcm_experiment',False),
                      'pcm_secure_experiment':m.get('pcm_secure_experiment',False),
                      'pcm_crypto_identity_encode_version':m.get('pcm_crypto_identity_encode_version',0),
                      'pcm_crypto_identity_cache_version':m.get('pcm_crypto_identity_cache_version',0),
                      'pcm_due_guard_trace_version':m.get('pcm_due_guard_trace_version',0),
                      'pcm_control_due_version':m.get('pcm_control_due_version',0),
                      'pcm_response_priority_version':m.get('pcm_response_priority_version',0),
                      'pcm_psk4m_experiment':m.get('pcm_psk4m_experiment',False),
                      'pcm_1440_pool_experiment':m.get('pcm_1440_pool_experiment',False),
                      'pcm_1440_session_experiment':m.get('pcm_1440_session_experiment',False),
                      'pcm_1440_wide_event_experiment':m.get('pcm_1440_wide_event_experiment',False),
                      **({'pcm_1440_event_margin':m['pcm_1440_event_margin']} if 'pcm_1440_event_margin' in m else {}),
                      'pcm_native_rx_flow_observation':m.get('pcm_native_rx_flow_observation',False),
                      'pcm_native_rx_event_observation':m.get('pcm_native_rx_event_observation',False),
                      'pcm_rx_checked_copy_version':m.get('pcm_rx_checked_copy_version',0),
                      'pcm_native_rx_checked_copy':m.get('pcm_native_rx_checked_copy',False),
                      'pcm_native_radio_timing_observation':m.get('pcm_native_radio_timing_observation',False),
                      **({'pcm_format':m['pcm_format']} if 'pcm_format' in m else {}),
                      'pcm_pool_capacity_bytes':m.get('pcm_pool_capacity_bytes',640),
                      'pcm_wrong_key_role':m.get('pcm_wrong_key_role'),
                      'pcm_tx_align4_experiment':m.get('pcm_tx_align4_experiment',False),
                      'pcm_tx_storage_version':m.get('pcm_tx_storage_version',0),
                      'pcm_tx_storage_alignment':m.get('pcm_tx_storage_alignment',0),
                      'pcm_tx_unaligned_probe':m.get('pcm_tx_unaligned_probe',False),
                      'pcm_layout_capture_experiment':m.get('pcm_layout_capture_experiment',False),
                      'pcm_tx_prefix_marker_version':m.get('pcm_tx_prefix_marker_version',0),
                      'pcm_retained_restart_version':m.get('pcm_retained_restart_version',0),
                      'pcm_body_restart_version':m.get('pcm_body_restart_version',0),
                      'pcm_rx_identity_diag_version':m.get('pcm_rx_identity_diag_version',1),
                      'pcm_body_fault_callbacks_version':m.get('pcm_body_fault_callbacks_version',0),
                      'pcm_secure_rebind_version':m.get('pcm_secure_rebind_version',0),
                      'pcm_tx_envelope_version':m.get('pcm_tx_envelope_version',0),
                      'pcm_rx_envelope_version':m.get('pcm_rx_envelope_version',0),
                      'pcm_rx_identity_version':m.get('pcm_rx_identity_version',0),
                      'pcm_gpio_trace_experiment':m.get('pcm_gpio_trace_experiment',False),
                      'parent_auth_ssap_recheck':m.get('parent_auth_ssap_recheck',False),
                      'parent_auth_existing_key':m.get('parent_auth_existing_key',False),
                      'parent_fresh_pair_experiment':m.get('parent_fresh_pair_experiment',False),
                      'security_hci_node_version':m.get('security_hci_node_version',0),
                      'security_hci_event_version':m.get('security_hci_event_version',0),
                      'security_hci_owner_version':m.get('security_hci_owner_version',0),
                      'crypto_worker_custody_version':m.get('crypto_worker_custody_version',0),
                      'crypto_task_custody_version':m.get('crypto_task_custody_version',0),
                      'crypto_aes_quiet_version':m.get('crypto_aes_quiet_version',0),
                      'crypto_aes_task_custody_version':m.get('crypto_aes_task_custody_version',0),
                      'crypto_message_custody_version':m.get('crypto_message_custody_version',0),
                      'crypto_parent_epoch_version':m.get('crypto_parent_epoch_version',0),
                      'crypto_task_heap_custody_version':m.get('crypto_task_heap_custody_version',0),
                      'crypto_ecc_boundary_version':m.get('crypto_ecc_boundary_version',0),
                      'crypto_host_mp_version':m.get('crypto_host_mp_version',0),
                      'crypto_pair_context_version':m.get('crypto_pair_context_version',0),
                      'crypto_hci_context_version':m.get('crypto_hci_context_version',0),
                      'parent_auth_native_material':m.get('parent_auth_native_material',False),
                      'pcm_playout_tracking_experiment':m.get('pcm_playout_tracking_experiment',False),
                      'pcm_receive_budget_version':m.get('pcm_receive_budget_version',0),
                      'pcm_late_complete_version':m.get('pcm_late_complete_version',0),
                      'pcm_tx_flush_version':m.get('pcm_tx_flush_version',0),
                      'pcm_late_retirement_version':m.get('pcm_late_retirement_version',0),
                      'pcm_late_response_us':m.get('pcm_late_response_us',0),
                      'pcm_late_clock_error_us':m.get('pcm_late_clock_error_us',0),
                      'pcm_service_duration_version':m.get('pcm_service_duration_version',0),
                      'pcm_delivery_distribution_version':m.get('pcm_delivery_distribution_version',0),
                      'pcm_time_observation_version':m.get('pcm_time_observation_version',0),
                      'pcm_stop_admission_version':m.get('pcm_stop_admission_version',0),
                      'pcm_due_before_source_version':m.get('pcm_due_before_source_version',0),
                      'pcm_submit_drain_version':m.get('pcm_submit_drain_version',0),
                      'pcm_post_phase_version':m.get('pcm_post_phase_version',0),
                      'pcm_source_flush_version':m.get('pcm_source_flush_version',0),
                      'pcm_core_dispatch_version':m.get('pcm_core_dispatch_version',0),
                      'pcm_source_core_entry_version':m.get('pcm_source_core_entry_version',0),
                      'pcm_pre_tx_ingress_version':m.get('pcm_pre_tx_ingress_version',0),
                      'pcm_post_tx_cost_version':m.get('pcm_post_tx_cost_version',0),
                      'pcm_source_handoff_version':m.get('pcm_source_handoff_version',0),
                      'pcm_relay_source_version':m.get('pcm_relay_source_version',0),
                      'pcm_source_due_diag_version':m.get('pcm_source_due_diag_version',0),
                      'pcm_host_continuation_version':m.get('pcm_host_continuation_version',0),
                      'pcm_body_due_first_version':m.get('pcm_body_due_first_version',0),
                      'pcm_body_controller_version':m.get('pcm_body_controller_version',0),
                      'pcm_tx_prepare_version':m.get('pcm_tx_prepare_version',0),
                      'pcm_source_partial_version':m.get('pcm_source_partial_version',0),
                      'pcm_source_job_version':m.get('pcm_source_job_version',1 if m.get('pcm_source_jobs_audit') else 0),
                      'pcm_source_priority_version':m.get('pcm_source_priority_version',0),
                      'pcm_body_control_service_version':m.get('pcm_body_control_service_version',0),
                      'pcm_20ms_experiment':m.get('pcm_20ms_experiment',False),
                      'pcm_period_us':m.get('pcm_period_us',10000),
                      'pcm_sdu_bytes':m.get('pcm_sdu_bytes',320),
                      'pcm_source_lead_us':lead,
                      'pcm_source_5ms_lead_experiment':m.get('pcm_source_5ms_lead_experiment',False),
                      'pcm_commissioning':m.get('pcm_commissioning'),
                      'pcm_startup':m.get('pcm_startup'),
                      'iob_open_lead_events':m.get('iob_open_lead_events'),
                      'initial_parent_interval_us':m.get('initial_parent_interval_us'),
                      'parent_timeout_ms':m.get('parent_timeout_ms'),
                      'pcm_duration_ms':m.get('pcm_duration_ms',3000),'pcm_duration_explicit':m.get('pcm_duration_explicit',False),
                      'pcm_restart_experiment':m.get('pcm_restart_experiment',False),
                      'pcm_cycle_time_version':m.get('pcm_cycle_time_version',0),
                      'pcm_cycle_tx_reject_version':m.get('pcm_cycle_tx_reject_version',0),
                      'pcm_timed_restart_version':m.get('pcm_timed_restart_version',0),
                      'pcm_reconfigure_experiment':m.get('pcm_reconfigure_experiment',False),
                      'pcm_period_switch_experiment':m.get('pcm_period_switch_experiment',False),
                      'pcm_rx_state_audit':m.get('pcm_rx_state_audit',False),
                      'pcm_rx_status_version':m.get('pcm_rx_status_version',0),
                      'pcm_recovery_experiment':m.get('pcm_recovery_experiment',False),
                      'pcm_stop_test_node':m.get('pcm_stop_test_node'),
                      'pcm_media_loss_node':m.get('pcm_media_loss_node'),
                      'pcm_fail_acquisition':m.get('pcm_fail_acquisition'),
                      'pcm_preinit_stop_probe':m.get('pcm_preinit_stop_probe',False),
                      'hci_fragment_probe':m.get('hci_fragment_probe',False),
                      'radio_reference_audit':m.get('radio_reference_audit',False),
                      'parent_context_audit':m.get('parent_context_audit',False),'map_transaction_audit':m.get('map_transaction_audit',False),
                      'map_update_audit':m.get('map_update_audit',False),'live_map_audit':m.get('live_map_audit',False),'pcm_pdu_audit':m.get('pcm_pdu_audit',False),'pcm_retirement_audit':m.get('pcm_retirement_audit',False),'pcm_observation_audit':m.get('pcm_observation_audit',False),'periodic_sdu_audit':m.get('periodic_sdu_audit',False),'tx_timing_audit':m.get('tx_timing_audit',False),'pcm_prefill_audit':m.get('pcm_prefill_audit',False),'pcm_source_stall_audit':m.get('pcm_source_stall_audit',False),'service_db_audit':m.get('service_db_audit',False),'service_properties_audit':m.get('service_properties_audit',False),'service_config_audit':m.get('service_config_audit',False),'service_event_audit':m.get('service_event_audit',False),
                      'syncword_audit':m.get('syncword_audit',False),
                      'iob_reject_audit':m.get('iob_reject_audit',False),
                      'iob_establish_audit':m.get('iob_establish_audit',False),
                      'channel_owner_audit':m.get('channel_owner_audit',False),
                      'event_map_audit':m.get('event_map_audit',False),
                      'iob_parent_loss_audit':m.get('iob_parent_loss_audit',False),
                      **coordinator_revisions(m),'identity_scope':'expected installed image; not device readback'}
        # Only this declared composition needs the extra private source-arm
        # identity at capture admission. Preserve legacy expected JSON when
        # absent; never invent values for a missing/invalid build declaration.
        if a.gfsk2m_capture:
            expected[sn].update(pcm_gfsk2m_version=m['pcm_gfsk2m_version'],
                                build_manifest_sha256=hashlib.sha256(raw_manifest).hexdigest())
            if a.gfsk2m_ac1:expected[sn]['pcm_gfsk2m_ac1_version']=m['pcm_gfsk2m_ac1_version']
            if a.gfsk2m_stop_journal and node==2:
                expected[sn]['pcm_gfsk2m_stop_journal_version']=m['pcm_gfsk2m_stop_journal_version']
        if m.get('pcm_idle_cancel_observation_version',0):
            expected[sn].update({k:m.get(k) for k in (
                'pcm_idle_cancel_observation_version','pcm_source_release_version','pcm_source_arm_version')})
        if m.get('pcm_rx_wake_drain_version',0):
            expected[sn]['pcm_rx_wake_drain_version']=m['pcm_rx_wake_drain_version']
        try:
            from rx_wake_drain_evidence import source_after_auth_policy
            source_after_auth_policy(m,signed)
            expected[sn].update(relay_submit_policy(m,signed))
            expected[sn].update(rx_reserve_irq_policy(m,signed))
        except ValueError as e:p.error(f'{sn}: {e}')
        if m.get('pcm_rx_last_good_version',0)==2:
            expected[sn].update({k:m.get(k) for k in (
                'native_cancel_source_version','native_cancel_trace_version',
                'pcm_tx_clock_fallback_version','pcm_host_deadline_defer_version')})
    if a.periodic_body_capture:
        for sn,record in expected.items():
            build=builds[sn];raw=(build/'manifest.json').read_bytes();meta=json.loads(raw)
            audit=meta['files'].get('body-periodic-control-journal-link-audit.json')
            if (not audit or hashlib.sha256((build/'body-periodic-control-journal-link-audit.json').read_bytes()).hexdigest()!=audit['sha256']):
                p.error('periodic capture requires verified actual cold-journal link audit')
            checks=json.loads((build/'body-periodic-control-journal-link-audit.json').read_text()).get('checks')
            from control_journal_evidence import required_link_edges
            keys={a+'->'+b for a,b in required_link_edges(body_periodic=True)}
            if type(checks) is not dict or set(checks)!=keys or any(v is not True for v in checks.values()):
                p.error('periodic journal link witness missing/failed')
            record['build_manifest_sha256']=hashlib.sha256(raw).hexdigest()
    body_fault_version=0
    try:
        if a.discovery_query_capture:
            profile=discovery_query_capture_profile(expected)
        elif a.periodic_body_capture:
            profile=periodic_body_capture_profile(expected,coupler_rf=True) if a.coupler_rf else periodic_body_capture_profile(expected)
            if fault_delay is not None:
                if not a.periodic_body_fault_capture:raise ValueError('periodic BODY fault requires its explicit capture scope')
                from body_fault_evidence import capture_profile
                sustained=all((b['pcm_service_duration_version'],b['pcm_duration_ms'])==(4,30000) for b in expected.values())
                body_fault_version=2 if sustained else 1
                if sustained and a.periodic_body_fault_trigger!='native-ready':
                    raise ValueError('sustained BODY fault capture requires paired native READY')
                capture_profile(expected,body_fault_version)
        elif a.body_transport_capture:
            from body_transport_evidence import capture_profile
            if fault_delay is not None:raise ValueError('BODY transport capture excludes fault injection')
            profile=capture_profile(expected,pressure=a.tx_pressure_capture)
        else:profile=campaign_profile(expected,peer_reset=fault_delay is not None)
    except ValueError as error:p.error(str(error))
    try:
        if a.discovery_query_capture:minimum_capture=15000
        elif a.periodic_body_capture:
            minimum_capture=max(b["pcm_duration_ms"]*(2 if b.get("pcm_body_restart_version")==1 else 1) for b in expected.values())+15000
        else:minimum_capture=16000 if a.body_transport_capture else capture_budget_ms(expected)
    except ValueError as error:p.error(str(error))
    if a.seconds*1000<minimum_capture:p.error('capture must cover every stream plus15s setup/cleanup margin')
    try:
        initial_interval=paired_initial_interval(expected)
        timeout_profile=paired_timeout(expected)
        commissioning_policy=paired_policy(expected)
        open_lead_profile=paired_open_lead(expected)
        paired_startup(expected)
        partial_fixture=acquisition_fixture(expected)
        loss_fixture=media_loss_fixture(expected)
    except ValueError as error:p.error(str(error))
    if loss_fixture and fault_delay is not None:p.error('media loss and peer reset are separate campaigns')
    if partial_fixture and fault_delay is not None:p.error('acquisition fixture and peer reset are separate campaigns')
    if fault_delay is not None and not all(v['pcm_session_audit'] for v in expected.values()):
        p.error('peer-reset injection requires two public PCM session builds')
    out=ROOT/'artifacts/ws63-audio'/a.name; out.mkdir(parents=True,exist_ok=False)
    for name in ('parent_auth_evidence.py','pcm_profile.py','control_campaign.py','analyze_control.py','parent_update_evidence.py','parent_timeout.py','commissioning.py','startup.py','stack_audit.py','lifecycle_evidence.py','service_config_evidence.py','service_event_evidence.py','service_channel_evidence.py','pcm_session_evidence.py','pcm_restart_evidence.py','pcm_observation_evidence.py','pcm_recovery_evidence.py','map_evidence.py','syncword_reference.py','hardware_session.py','provenance.py'):
        shutil.copy2(Path(__file__).with_name(name),out/name)
    observer_tools={}
    if a.periodic_body_capture or a.gfsk2m_capture:
        # Freeze the existing production tool modules, including transitive
        # read-only observers; never replay against later live module versions.
        for source in sorted(Path(__file__).parent.glob('*.py')):
            if source.name.startswith('test_'):continue
            shutil.copy2(source,out/source.name)
            observer_tools[source.name]=hashlib.sha256(source.read_bytes()).hexdigest()
    if a.body_transport_capture:shutil.copy2(Path(__file__).with_name('body_transport_evidence.py'),out/'body_transport_evidence.py')
    if a.tx_pressure_capture:shutil.copy2(Path(__file__).with_name('tx_pressure_evidence.py'),out/'tx_pressure_evidence.py')
    manifest={'scope':'normal SLE/SSAP control with optional IOB lifecycle / periodic PCM PDU exercise; not full PCM service/M1/security acceptance',
              'repository':repository_state(),'expected_boards':expected,'reset_commands':[],'reset_offsets':{},'reset_events':[],
              'reset_boundary_version':1,'reset_boundaries':{},'requested_seconds_after_resets':a.seconds,
              'body_transport_capture_version':int(a.body_transport_capture),
              'discovery_query_capture_version':int(a.discovery_query_capture),
              'periodic_body_capture_version':int(a.periodic_body_capture),'periodic_observer_tools':observer_tools if a.periodic_body_capture else {},
              **({'gfsk2m_capture_version':1,'gfsk2m_observer_tools':observer_tools} if a.gfsk2m_capture else {}),
              'periodic_body_fault_capture_version':body_fault_version,
              'tx_pressure_capture_version':int(a.tx_pressure_capture),
              'initial_parent_interval_us':initial_interval,'iob_open_lead_events':open_lead_profile,'parent_timeout_ms':timeout_profile,'pcm_commissioning':commissioning_policy,'acquisition_failure_probe':partial_fixture,'media_loss_probe':loss_fixture,'full_window_requested':a.full_window,'termination_reason':'observation_active'}
    if a.coupler_rf:manifest['coupler_rf_version']=1
    if fault_delay is not None:
        manifest['fault_injection']={'kind':'peer_nreset','serial':fault_serial,'target_node':expected[fault_serial]['node'],'after_stream_ms':fault_delay,
            'trigger':'both fresh post-reset PCM/control boots, then live public START records; host monotonic delay, not radio timing','trigger_version':2,'executed':False,
            'acceptance':'normal analyzer remains strict; recovery/cleanup require separate raw evidence'}
        if a.periodic_body_fault_trigger=='native-ready':
            manifest['fault_injection'].update(trigger_version=3,trigger_mode='paired-native-ready',
                trigger='both fresh matching live native OPEN READY records; host monotonic delay, NOT public START/media or radio timing')
    save_campaign_manifest(out, manifest)
    hs=ROOT.parent/'hs-openocd/output/openocd-linux-x64'
    observation_started=None
    try:
        with (Session(out,coupler_rf=True) if a.coupler_rf else Session(out)) as session:
            for sn in order:
                cmd=reset_command(hs,sn,True,coupler_rf=True) if a.coupler_rf else reset_command(hs,sn,True)
                manifest['reset_commands'].append(cmd)
                # Host process/collection boundaries only, not the physical
                # nRESET edge or a cross-device clock calibration. Keep every
                # board's UART offsets to investigate sequential-reset races.
                reset_event={'serial':sn,'started_s':time.monotonic()-session.started,
                    'uart_before':{peer:len(value) for peer,value in session.data.items()},
                    'scope':'host reset process and UART collection boundaries; not radio timing'}
                manifest['reset_events'].append(reset_event)
                with (out/f'{sn}.reset.log').open('wb') as log:
                    proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
                    reset_event['pid']=proc.pid
                    boundary=held_reset_boundary(session,sn,out/f'{sn}.reset.log')
                    manifest['reset_boundaries'][sn]=boundary;manifest['reset_offsets'][sn]=boundary['offset']
                    until=time.monotonic()+15
                    while proc.poll() is None and time.monotonic()<until: session.collect(0.1)
                    if proc.poll() is None: raise RuntimeError(f'live reset process {proc.pid} exceeded observation deadline; do not start another reset')
                    reset_event.update(exit=proc.returncode,finished_s=time.monotonic()-session.started,
                        uart_after={peer:len(value) for peer,value in session.data.items()})
                    if proc.returncode: raise RuntimeError(f'{sn} reset failed')
                    raw_log=(out/f'{sn}.reset.log').read_bytes()
                    if (raw_log.count(b'CAPTURE_RESET_ASSERTED')!=1 or raw_log.count(b'CAPTURE_RESET_RELEASED')!=1 or
                        raw_log.find(b'CAPTURE_RESET_ASSERTED')>=raw_log.find(b'CAPTURE_RESET_RELEASED')):
                        raise RuntimeError('reset marker lifecycle incomplete; preserve capture')
                # Retain each verified UART boundary even if collection is
                # interrupted. The active marker prevents a quality verdict.
                save_campaign_manifest(out, manifest)
                print('reset',sn,flush=True)
            observation_started=time.monotonic()
            until=observation_started+a.seconds; printed={sn:0 for sn in order};streaming_at=None
            while time.monotonic()<until:
                session.collect(0.2)
                for sn in order:
                    data=bytes(session.data[sn]); new=data[printed[sn]:]; cut=new.rfind(b'\n')
                    if cut>=0:
                        for line in new[:cut+1].splitlines():
                            if b'[AUDIO' in line: print(sn,line.decode(errors='replace'),flush=True)
                        printed[sn]+=cut+1
                current={sn:current_boot(bytes(session.data[sn]),manifest['reset_offsets'][sn],expected[sn]['pcm_session_audit']) for sn in order}
                if fault_delay is not None:
                    ready=both_native_ready(current) if a.periodic_body_fault_trigger=='native-ready' else both_streaming(current)
                    if not ready:streaming_at=None
                    elif streaming_at is None:
                        streaming_at=time.monotonic()
                        manifest['fault_injection']['trigger_observed_s']=streaming_at-session.started
                    if streaming_at is not None and not manifest['fault_injection']['executed'] and time.monotonic()-streaming_at>=fault_delay/1000:
                        # Fault hold remains the historical100ms; the longer
                        # initial capture/drain is not an injected outage.
                        command=reset_command(hs,fault_serial)
                        manifest['fault_injection'].update(executed=True,command=command,
                            reset_requested_s=time.monotonic()-session.started,
                            trigger_elapsed_s=time.monotonic()-streaming_at,
                            uart_offsets={sn:len(session.data[sn]) for sn in order},
                            control_epoch_offsets={sn:len(session.data[sn])-len(current[sn]) for sn in order})
                        with (out/f'{fault_serial}.fault-reset.log').open('wb') as log:
                            proc=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
                            deadline=time.monotonic()+15
                            while proc.poll() is None and time.monotonic()<deadline:session.collect(0.1)
                            if proc.poll() is None:raise RuntimeError(f'fault reset process{proc.pid} still live; do not reset again')
                            manifest['fault_injection']['exit']=proc.returncode
                            if proc.returncode:raise RuntimeError('fault peer reset failed')
                        print('fault reset',fault_serial,flush=True)
                    # Preserve the full observation interval, including failure
                    # cleanup and late events. Never turn injection into PASS.
                    continue
                reason=capture_stop_reason(current,bool(a.full_window or partial_fixture or loss_fixture or initial_interval==20000))
                if reason:
                    if reason=='control_complete':session.collect(1)
                    manifest['termination_reason']=reason
                    break
            else:
                manifest['termination_reason']='observation_deadline'
            if fault_delay is not None and not manifest['fault_injection']['executed']:
                raise RuntimeError('requested peer reset was not triggered; no fault experiment completed')
    except Exception as error:
        manifest['error']=str(error);manifest['termination_reason']='exception';print(str(error),flush=True)
    finally:
        if observation_started is not None:manifest['observed_seconds_after_resets']=time.monotonic()-observation_started
        save_campaign_manifest(out, manifest)
    result=analyze(out); print(json.dumps(result,indent=2)); return 0 if result['pass'] and 'error' not in manifest else 1


if __name__=='__main__': raise SystemExit(main())
