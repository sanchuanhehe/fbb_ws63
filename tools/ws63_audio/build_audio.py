#!/usr/bin/env python3
"""Build an isolated audio candidate, archive source/ELF/map/log/hash; no flash."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time
import struct
from prepare_overlay import prepare, prepare_host, ROOT, TOOL, REPAIRS
from provenance import repository_state
from service_tx_link import service_tx_submit_link
from parent_timeout import verify_linked_timeout
from parent_update_evidence import linked_initial_interval
from commissioning import linked_policy, linked_open_lead
from startup import linked_boot_tasks,linked_startup
from audit_timer import owned_timer_edges
from rx_event_evidence import native_event_fence_link,linked_rx_events,linked_rx_copy
from tx_drain_evidence import linked as linked_tx_drain
from pcm_profile import BODY_SUSTAINED_DURATION_MS,EVENT_PROFILES,VENDOR_FT2_P0,service_timing_policy,service_duration_ms
from pcm_profile import RX_RESERVE_IRQ_VERSION,RX_ENTRY_IRQ_VERSION,check_rx_reserve_irq_image


def audit_host_link(nm, disassembly,control=False):
    """Check final call sites too: strong symbol presence alone is insufficient."""
    def body(name):
        match=re.search(r'^([0-9a-f]+) <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not match: raise RuntimeError('Missing linked function: '+name)
        return match.group(2)
    wrapper=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' __wrap_ssap_recv_tm_data_cbk')),16)
    init=body('gle_tm_init')
    pattern=r'l\.li\s+a1,0x'+format(wrapper,'x')+r'\n[^\n]*\bli\s+a0,10\n[^\n]*<gle_tm_reg_fixed_tcid_cbk>'
    checks={
        'transport_tcid10_callback_is_wrapper':bool(re.search(pattern,init)),
        'native_queue_start_is_gated':'<cs_task_send>' in body('cs_task_create_tl_connection'),
        'native_queue_completion_is_gated':'<cs_task_send>' in body('cs_task_complete'),
        'gate_has_original_fallback':'<native_cs_task_send>' in body('cs_task_send'),
        'original_sender_does_not_reenter_gate':'<cs_task_send>' not in body('native_cs_task_send'),
        'unowned_receive_has_original_fallback':'<ssap_recv_tm_data_cbk>' in body('__wrap_ssap_recv_tm_data_cbk'),
        'disconnect_closes_method_owner':'<__wrap_gle_ssap_delete_tl_link_by_addr>' in body('gle_disconnect_create_cfm'),
        'cleanup_closes_method_owner':'<__wrap_gle_ssap_delete_tl_link_by_addr>' in body('gle_device_link_remove_all'),
        'close_has_native_cleanup':'<gle_ssap_delete_tl_link_by_addr>' in body('__wrap_gle_ssap_delete_tl_link_by_addr'),
        'info_request_validated':'<__wrap_ssaps_exchange_info_req_handle>' in body('ssap_recv_data_ind_cbk'),
        'info_response_validated':'<__wrap_ssapc_exchange_info_rsp_handle>' in body('ssap_recv_data_ind_cbk'),
    }
    if control:checks['llcp_callback_checks_native_ack_identity']='<ws63_native_llcp_delivery>' in body('llcp_event')
    def address(name):
        return next(l.split()[0] for l in nm.splitlines() if l.endswith(' '+name))
    fsm_post='__wrap_fsm_event_func_external' if ' __wrap_fsm_event_func_external' in nm else 'fsm_event_func_external'
    tm_gate=body('gle_tm_data_recv')
    tm_address=format(int(address('gle_tm_data_recv'),16),'x')
    checks['tm_owned_producer_registered']=bool(re.search(r'l\.li\s+a0,0x'+tm_address+
        r'\n[^\n]*<gle_access_trans_acb_data_handler_reg>',init))
    checks['tm_unowned_keeps_native_producer']='<native_gle_tm_data_recv>' in tm_gate
    checks['tm_native_producer_does_not_reenter']='<gle_tm_data_recv>' not in body('native_gle_tm_data_recv')
    checks['tm_owned_producer_posts_fsm']='<'+fsm_post+'>' in tm_gate
    checks['tm_guard_retains_original_consumer']='<gle_tm_data_recv_core>' in body('native_finish')
    checks['tm_guard_rechecks_native_lcid_node']='<gle_dm_trans_find_lcid_node_by_lcid>' in body('native_finish')
    for callback in ('native_execute','native_cancel'):
        checks['tm_queue_installs_'+callback]=bool(re.search(r'\bl\.li\s+a[12],0x'+format(int(address(callback),16),'x')+r'\b',tm_gate))
    ingress=body('__wrap_ssap_recv_tm_data_cbk')
    queue=body('native_enqueue')
    checks['guarded_receive_reaches_owned_queue']='<native_enqueue>' in ingress
    checks['bound_legacy_receive_posts_native_fsm']='<'+fsm_post+'>' in queue
    checks['legacy_execute_uses_epoch_guard']='<native_finish>' in body('native_execute')
    checks['legacy_cancel_uses_owner_cleanup']='<native_finish>' in body('native_cancel')
    checks['legacy_guard_keeps_original_consumer']='<ssap_recv_data_ind_cbk>' in body('native_finish')
    native_free='__wrap_btos_free' if ' __wrap_btos_free' in nm else 'btos_free'
    checks['legacy_guard_has_native_release']='<'+native_free+'>' in body('native_finish')
    if native_free!='btos_free':
        checks['diagnostic_free_preserves_native_release']='<btos_free>' in body(native_free)
        checks['native_free_does_not_reenter_observer']='<__wrap_btos_free>' not in body('btos_free')
    for callback in ('native_execute','native_cancel'):
        checks['legacy_queue_installs_'+callback]=bool(re.search(r'\bl\.li\s+a[12],0x'+format(int(address(callback),16),'x')+r'\b',queue))
    checks['service_tree_calls_typed_adapter']='<cs_reg_character>' in body('cs_server_reg_tree')
    checks['typed_adapter_keeps_native_allocator']='<native_cs_reg_character>' in body('cs_reg_character')
    checks['original_registration_does_not_reenter']='<cs_reg_character>' not in body('native_cs_reg_character')
    checks['discovery_response_calls_member_encoder']='<ssapc_encode_discovery_service.isra.12>' in body('ssapc_discovery_service_rsp')
    checks['member_encoder_keeps_original']='<native_ssapc_encode_discovery_service>' in body('ssapc_encode_discovery_service.isra.12')
    checks['original_encoder_does_not_reenter']='<ssapc_encode_discovery_service.isra.12>' not in body('native_ssapc_encode_discovery_service')
    checks['info_task_identity_alias_matches']=address('native_ssapc_exchange_info_task_send')==address('ssapc_exchange_info_task_send')
    completion=int(address('gle_hci_cmd_send_proc_cbk'),16)
    checks['command_removal_callback_is_owner_hook']=bool(re.search(
        r'l\.li\s+a0,0x'+format(completion,'x')+r'\n[^\n]*<gle_hci_reg_cmd_rmv_cbk>',body('gle_manager_init')))
    checks['foreign_command_keeps_original_completion']='<native_gle_hci_cmd_send_proc_cbk>' in body('gle_hci_cmd_send_proc_cbk')
    checks['original_completion_does_not_reenter']='<gle_hci_cmd_send_proc_cbk>' not in body('native_gle_hci_cmd_send_proc_cbk')
    if ' ws63_native_hci_owner_quiescent' in nm:
        checks.update({
            'parameter_command_uses_owned_send':'<gle_hci_command_send>' in body('gle_hci_cmd_send_proc'),
            'owned_send_keeps_internal_queue':'<native_gle_hci_command_send>' in body('gle_hci_command_send'),
            'internal_queue_not_reentered':'<gle_hci_command_send>' not in body('native_gle_hci_command_send'),
            'status_retirement_uses_owned_remove':'<gle_hci_command_remove>' in body('gle_hci_ev_command_status'),
            'same_object_timeout_uses_owned_remove':'<gle_hci_command_remove>' in body('gle_hci_command_rtx'),
            'owned_remove_keeps_original':'<native_gle_hci_command_remove>' in body('gle_hci_command_remove'),
            'owned_clear_keeps_original':'<native_gle_hci_command_clear>' in body('gle_hci_command_clear'),
            'native_cleanup_uses_owned_clear':'<gle_hci_command_clear>' in body('gle_hci_cleanup'),
            'original_remove_keeps_free':'<'+native_free+'>' in body('native_gle_hci_command_remove'),
            'original_clear_keeps_free':'<'+native_free+'>' in body('native_gle_hci_command_clear'),
            'completion_marks_actual_clear_nodes':'<ws63_native_hci_owner_completion>' in body('gle_hci_cmd_send_proc_cbk'),
            'watch_retirement_checks_command_nodes':'<ws63_native_hci_owner_quiescent>' in body('retire_pcm_watch'),
            'watch_retirement_reports_command_nodes':'<ws63_native_hci_owner_get_stats>' in body('retire_pcm_watch'),
        })
        # Classification is an optional MAP_UPDATE fixture; normal PCM builds
        # deliberately garbage-collect its public entry points. Check them
        # when present, never claim absent code was exercised or linked.
        if ' ws63_native_hci_classify' in nm:
            checks['classification_uses_owned_send']='<gle_hci_command_send>' in body('ws63_native_hci_classify')
        if ' ws63_native_hci_take_result' in nm:
            checks['take_result_checks_node_retirement']='<ws63_native_hci_owner_quiescent>' in body('ws63_native_hci_take_result')
    if not all(checks.values()): raise RuntimeError('Host call-site audit failed: '+repr(checks))
    return {'scope':'static ELF/ABI inspection only; no runtime verification','checks':checks}


def audit_connection_link(nm,disassembly):
    """Pinned service producer/consumer interposition; not runtime acceptance."""
    def body(name):
        m=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not m:raise RuntimeError('Missing connection function: '+name)
        return m.group(1)
    def pointer(name,register,text):
        address=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' '+name)),16)
        return bool(re.search(r'\bl\.li\s+'+register+r',0x'+format(address,'x')+r'\b',text))
    checks={
        'native_state_producer_uses_gate':'<__wrap_btsrv_send_simple_msg>' in body('btsrv_sle_conn_state_cbk'),
        'native_parameter_request_producer_uses_gate':'<__wrap_btsrv_send_simple_msg>' in body('btsrv_sle_conn_update_req_cbk'),
        'native_parameter_complete_producer_uses_gate':'<__wrap_btsrv_send_simple_msg>' in body('btsrv_sle_conn_update_cbk'),
        'native_auth_producer_uses_gate':'<__wrap_btsrv_send_simple_msg>' in body('btsrv_sle_authentication_complete_cbk'),
        'native_pair_removal_producer_uses_gate':'<__wrap_btsrv_send_simple_msg>' in body('btsrv_sle_remove_pair_cbk'),
        'native_encryption_producer_uses_gate':'<__wrap_btsrv_send_simple_msg>' in body('btsrv_sle_encrypt_complete_cbk'),
        'registration_uses_gate':'<__wrap_btsrv_register_msg_handle_func>' in body('btsrv_sle_connection_init'),
        'registration_keeps_original_identity':pointer('btsrv_handle_sle_connection_msg','a1',body('btsrv_sle_connection_init')),
        'gate_installs_dispatch':pointer('connection_dispatch','a1',body('__wrap_btsrv_register_msg_handle_func')),
        'dispatch_calls_original':'<original_dispatch>' in body('connection_dispatch') and '<btsrv_handle_sle_connection_msg>' in body('original_dispatch'),
        'dispatch_keeps_client':'<btsrv_handle_sle_ssap_client_msg>' in body('original_dispatch'),
        'dispatch_keeps_server':'<btsrv_handle_ssaps_msg>' in body('original_dispatch'),
        'client_registration_uses_gate':'<__wrap_btsrv_register_msg_handle_func>' in body('btsrv_sle_ssapc_init'),
        'server_registration_uses_gate':'<__wrap_btsrv_register_msg_handle_func>' in body('btsrv_sle_ssap_server_callback_register'),
        'producer_keeps_queue':'<btsrv_send_simple_msg>' in body('__wrap_btsrv_send_simple_msg'),
        'registration_keeps_native':'<btsrv_register_msg_handle_func>' in body('__wrap_btsrv_register_msg_handle_func'),
        'queue_does_not_reenter':'<__wrap_btsrv_send_simple_msg>' not in body('btsrv_send_simple_msg'),
        'native_consumer_keeps_free':'<bt_os_free>' in body('btsrv_handle_sle_connection_msg'),
        'retirement_checks_notification_drain':'<ws63_native_connection_quiescent>' in body('retire_pcm_watch'),
        'retirement_reports_security_notifications':'<ws63_native_security_notifications_get_stats>' in body('retire_pcm_watch'),
        'retirement_reports_parameter_notifications':'<ws63_native_parameter_notifications_get_stats>' in body('retire_pcm_watch'),
    }
    if not all(checks.values()):raise RuntimeError('Connection call-site audit failed: '+repr(checks))
    return {'scope':'static call-site verification only; state/parameter/auth/encryption/SSAP messages, not all Host FSM events','checks':checks}


def audit_recovery_link(disassembly,stop_probe=False):
    def body(name):
        m=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not m:raise RuntimeError('Missing recovery function: '+name)
        return m.group(1)
    control=body('ws63_audio_control_poll')
    checks={name:('<'+name+'>' in control) for name in (
        'audio_reconnect_begin','audio_reconnect_retired','audio_reconnect_received',
        'audio_reconnect_cancel','audio_pcm_endpoint_resume','audio_pcm_endpoint_received_frames',
        'ws63_native_connection_quiescent','ws63_native_llcp_quiescent')}
    checks['resume_checks_real_backend']= '<audio_ws63_host_ready>' in body('audio_pcm_endpoint_resume')
    checks['fault_poll_closes_late_parent']='<audio_parent_close_poll>' in control
    checks['application_stop_uses_endpoint']='<audio_pcm_endpoint_request_stop>' in control
    if stop_probe or re.search(r'^[0-9a-f]+ <ws63_audio_control_request_stop>:',disassembly,re.M):
        stop=body('ws63_audio_control_request_stop')
        checks['stop_wake_is_control_not_tx']=('<ws63_native_work_notify_control>' in stop and '<ws63_native_work_notify>' not in stop)
    checks['close_callback_uses_native_request']='<sle_disconnect_remote_device>' in body('parent_close_request')
    address=re.search(r'^([0-9a-f]+) <parent_close_request>:',disassembly,re.M).group(1)
    checks['close_policy_receives_native_callback']=bool(re.search(
        r'\bl\.li\s+a4,0x'+format(int(address,16),'x')+r'\b',control))
    if not all(checks.values()):raise RuntimeError('Recovery call-site audit failed: '+repr(checks))
    return {'scope':'static calls only; NOT successful reconnect, fresh PCM or timing acceptance','checks':checks}



def audit_acquisition_probe_link(disassembly,selected):
    probe=re.search(r'^[0-9a-f]+ <fail_acquired>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    control=re.search(r'^[0-9a-f]+ <ws63_audio_control_poll>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    call=bool(control and re.search(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]+\s+)+(?:jal(?:16)?|jalr|j(?:16)?|jr|call)\b[^\n]*<fail_acquired>',control.group(1),re.M))
    checks={'control_present':bool(control),'fixture_definition_matches_selection':bool(probe)==selected,
            'fixture_call_matches_selection':call==selected}
    if not all(checks.values()):raise RuntimeError('Acquisition failure call-site audit failed: '+repr(checks))
    return {'scope':'default-off fixture definition/call only; not native cleanup or recovery proof','selected':selected,'checks':checks}


def audit_stop_probe_link(disassembly,selected):
    match=re.search(r'^[0-9a-f]+ <audio_task>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    if not match:raise RuntimeError('Missing audio entry task for stop probe audit')
    body=match.group(1)
    def direct_call(symbol):
        call=re.search(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]+\s+)+(?:jal(?:16)?|jalr|j(?:16)?|jr|call)\b[^\n]*<'+re.escape(symbol)+r'>',body,re.M)
        return call.start() if call else -1
    request=direct_call('ws63_audio_control_request_stop');init=direct_call('ws63_audio_control_init')
    checks={'control_initialization_present':init>=0,
            'selected_probe_present_or_peer_absent':(request>=0)==selected,
            'request_precedes_init':0<=request<init if selected else request<0}
    if not all(checks.values()):raise RuntimeError('Pre-init stop call-site audit failed: '+repr(checks))
    return {'scope':'ELF direct call sites only; runtime rejection and clean startup still require hardware',
            'selected_node':selected,'checks':checks}


def audit_hci_rx_link(nm,disassembly):
    """Verify the actual native queue boundary and destruction ordering."""
    def body(name):
        match=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not match:raise RuntimeError('Missing HCI receive function: '+name)
        return match.group(1)
    def pointer(name,register,text):
        address=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' '+name)),16)
        return bool(re.search(r'\bl\.li\s+'+register+r',0x'+format(address,'x')+r'\b',text))
    producer=body('gle_hci_tl_recv_data_buff');gate=body('__wrap_fsm_event_func_external')
    checks={
        'native_hci_posts_through_gate':'<__wrap_fsm_event_func_external>' in producer,
        'native_hci_registers_original_consumer':pointer('hci_tl_gle_recv_acb_data_proc','a1',producer),
        'native_hci_registers_original_cancel':pointer('fsm_free','a2',producer),
        'native_parameter_posts_through_gate':'<__wrap_fsm_event_func_external>' in body('gle_connection_param_update_request'),
        'native_parameter_registers_original_consumer':pointer('gle_connection_param_update','a1',body('gle_connection_param_update_request')),
        'native_parameter_registers_original_cancel':pointer('gle_fsm_free_arg','a2',body('gle_connection_param_update_request')),
        'parameter_guard_keeps_original_consumer':'<gle_connection_param_update>' in body('hci_rx_finish'),
        'parameter_guard_keeps_original_disposal':'<gle_fsm_free_arg>' in body('hci_rx_finish'),
        'parameter_guard_resolves_native_peer':'<gle_device_link_get_by_rmt_addr>' in gate,
        'retirement_reports_parameter_queue':'<ws63_native_parameter_queue_get_stats>' in body('retire_pcm_watch'),
        'gate_keeps_native_queue':'<fsm_event_func_external>' in gate,
        'gate_installs_epoch_execute':pointer('hci_rx_execute','a1',gate),
        'gate_installs_epoch_cancel':pointer('hci_rx_cancel','a2',gate),
        'execute_checks_epoch':'<hci_rx_finish>' in body('hci_rx_execute'),
        'cancel_checks_ownership':'<hci_rx_finish>' in body('hci_rx_cancel'),
        'guard_keeps_original_consumer':'<hci_tl_gle_recv_acb_data_proc>' in body('hci_rx_finish'),
        'guard_keeps_original_disposal':'<fsm_free>' in body('hci_rx_finish'),
        'native_queue_does_not_reenter_gate':'<__wrap_fsm_event_func_external>' not in body('fsm_event_func_external'),
        'llcp_retirement_checks_hci_queue':'<ws63_native_hci_rx_quiescent>' in body('ws63_native_llcp_quiescent'),
        'watch_retirement_checks_hci_queue':'<ws63_native_hci_rx_quiescent>' in body('retire_pcm_watch'),
        'local_disconnect_reaches_fragment_guard':'<__wrap_gle_device_link_remove>' in body('gle_disconnect_create_cfm'),
        'peer_disconnect_reaches_fragment_guard':'<__wrap_gle_device_link_remove>' in body('gle_connect_create_cfm'),
        'fragment_guard_keeps_native_clear':'<gle_hci_clear_recv_buffer>' in body('__wrap_gle_device_link_remove'),
        'fragment_guard_keeps_native_unlink':'<gle_device_link_remove>' in body('__wrap_gle_device_link_remove'),
        'fragment_guard_clears_before_unlink':0<=body('__wrap_gle_device_link_remove').find('<gle_hci_clear_recv_buffer>')<body('__wrap_gle_device_link_remove').find('<gle_device_link_remove>'),
        'native_unlink_does_not_reenter_guard':'<__wrap_gle_device_link_remove>' not in body('gle_device_link_remove'),
        'global_teardown_keeps_native_fragment_cleanup':'<gle_hci_clear_recv_buffer>' in body('gle_device_link_remove_all'),
    }
    for parent,mark,original,done in (
        ('evt_task_gle_acb_destory','ws63_native_hci_rx_retire','native_evt_task_gle_acb_destory','ws63_native_hci_rx_retired'),
        ('evt_task_gle_acb_env_deinit','ws63_native_hci_rx_retire_all','native_evt_task_gle_acb_env_deinit','ws63_native_hci_rx_retired_all')):
        code=body(parent);start=code.find('<'+mark+'>');end=code.find('<'+original+'>')
        checks[parent+'_invalidates_before_native_free']=0<=start<end
        checks[parent+'_finishes_after_native_free']=0<=end<code.find('<'+done+'>')
    if not all(checks.values()):raise RuntimeError('HCI receive call-site audit failed: '+repr(checks))
    return {'scope':'native HCI queue/epoch call sites only; no RF or full transport-recovery proof','checks':checks}


def initial_map_comparison_link(disassembly):
    """Actual instruction edges, including the SDK's libc trampoline."""
    from stack_audit import instructions
    def body(name):
        m=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not m:raise ValueError('missing initial comparison function: '+name)
        return m[1]
    def edges(text,name):
        return [a for a,op,args in instructions(text) if op in ('j','j16','jal','jal16','jalr') and
            re.search(r'<'+re.escape(name)+r'>$',args)]
    helper=body('ws63_initial_map_compare');direct=edges(helper,'memcmp');via=edges(helper,'__wrap_memcmp')
    bridge=edges(helper,'ws63_native_llcp_initial_map_compare');native=edges(body('native_lm_gle_req_map_upd_act'),'ws63_initial_map_compare')
    trampoline=True
    if via:
        ins=instructions(body('__wrap_memcmp'))
        trampoline=(len(ins)==1 and ins[0][1] in ('j','j16') and len(edges(body('__wrap_memcmp'),'memcmp'))==1)
    libc=body('memcmp')
    checks=dict(single_native_comparison=len(native)==1,
        actual_libc_before_bridge=len(direct)+len(via)==1 and len(bridge)==1 and (direct+via)[0]<bridge[0],
        sdk_wrapper_is_only_libc_jump=trampoline,
        libc_does_not_reenter=not edges(libc,'ws63_initial_map_compare') and not edges(libc,'ws63_native_llcp_initial_map_compare'))
    return dict(checks=checks,pass_=all(checks.values()),scope='actual linked comparison edges; not a runtime MAP acceptance')


def event_map_clock_link(map_body, time_body, locked_body, converter_body, *, query_server=False):
    """Verify the protected shared time worker and the audited pure converter."""
    from stack_audit import instructions
    lock_names={'osal_irq_lock','__wrap_osal_irq_lock'}
    restore_names={'osal_irq_restore','__wrap_osal_irq_restore'}
    def targets(code):
        return [arg.split('<',1)[1][:-1] for _,op,arg in instructions(code)
                if op in ('jal','jal16','call','tail','j','j16') and '<' in arg and arg.endswith('>')]
    # Only a confirmed non-media query server may discard the public, unused
    # time wrapper. Its event-map wrapper and shared locked worker stay live.
    maps,locked=map(targets,(map_body,locked_body))
    wrappers=[maps]
    if time_body is not None or not query_server:
        wrappers.append(targets(time_body or ''))
    def once(steps,names):return sum(step in names for step in steps)==1
    raw=b''.join(int(word,16).to_bytes(len(word)//2,'little') for word in
        re.findall(r'^\s*[0-9a-f]+:\s+([0-9a-f]{8}|[0-9a-f]{4})\s+[a-z]\w*',converter_body,re.M))
    return dict(event_map_consumes_fresh_parent_time='event_time_locked' in maps and
                'ws63_native_llcp_event_time' not in maps and all('event_time_locked' in steps for steps in wrappers) and
                all(name in locked for name in ('controller_live','uapi_tcxo_get_us','reference_locked_at','audio_radio_unproject')),
        event_time_uses_one_exclusion=all(once(steps,lock_names) and once(steps,restore_names)
                                        for steps in wrappers) and not (lock_names|restore_names).intersection(locked),
        event_map_cache_pins_pure_conversion=len(raw)==124 and hashlib.sha256(raw).hexdigest()==
            '0e76774a08b571fab7862d51b6a8458a48e9042f21e441b10bff4bd376bb0c27')


def audit_llcp_link(disassembly, secure=False,build=None,workspace=False,*,query_server=False,vendor_context=False,
                    vendor_b0_tx_length=False,vendor_turn=False):
    def body(name,optional=False):
        match=re.search(r'^([0-9a-f]+) <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not match:
            if optional:return None
            raise RuntimeError('Missing LLCP function: '+name)
        return match.group(2)
    from relay_budget_evidence import linked_channel_owned_start
    selected_start=linked_channel_owned_start(disassembly,build,workspace=workspace) if secure or workspace else None
    start_body='ws63_native_iob_start_into' if re.search(r'^[0-9a-f]+ <ws63_native_iob_start_into>:',disassembly,re.M) else 'ws63_native_iob_start_owned'
    parent_snapshot = body('ws63_native_llcp_parent')
    if '<snapshot_locked>' in parent_snapshot:
        parent_snapshot += body('snapshot_locked')
    checks={
        'receive_isr_uses_owner':'<evt_task_gle_acb_recv_llcp>' in body('evt_task_gle_acb_recv_llcp_isr'),
        'owner_keeps_original_rx_fallback':'<native_evt_task_gle_acb_recv_llcp>' in body('evt_task_gle_acb_recv_llcp'),
        'descriptor_lookup_uses_selected_version':'<__wrap_evt_task_gle_acb_get_llcp_desc_tbl>' in body('evt_task_gle_acb_llcp_find_desc'),
        'opcode_lookup_uses_selected_version':'<__wrap_evt_task_gle_acb_get_llcp_desc_tbl>' in body('evt_task_gle_acb_llcp_find_opcode'),
        'native_tx_uses_selected_lengths':'<__wrap_evt_task_gle_acb_get_llcp_desc_tbl>' in body('evt_task_gle_acb_prog_llcp'),
        'actual_txpd_ack_checks_owner':'<ws63_native_llcp_ack>' in body('evt_task_gle_acb_tx_ack_tx_node'),
        'scheduler_stop_invalidates_binding':'<evt_task_gle_acb_destory>' in body('lm_gle_acb_event_sched_stop_act'),
        'destroy_preserves_native_free':'<native_evt_task_gle_acb_destory>' in body('evt_task_gle_acb_destory'),
        'reset_preserves_native_deinit':'<native_evt_task_gle_acb_env_deinit>' in body('evt_task_gle_acb_env_deinit'),
        'L2_reset_invalidates_bindings':'<evt_task_gle_acb_env_deinit>' in body('L2_reset'),
        'L2_deinit_invalidates_bindings':'<evt_task_gle_acb_env_deinit>' in body('L2_deinit'),
        'original_destroy_does_not_reenter':'<evt_task_gle_acb_destory>' not in body('native_evt_task_gle_acb_destory'),
        'event_completion_observes_sync':'<evt_task_gle_acb_save_time_info>' in body('evt_task_gle_acb_evt_cbk'),
        'sync_observer_keeps_native_update':'<native_evt_task_gle_acb_save_time_info>' in body('evt_task_gle_acb_save_time_info'),
        'sync_observer_avoids_radio_clock_latch':'<dts_gle_read_cur_clock>' not in body('evt_task_gle_acb_save_time_info'),
        'parent_snapshot_uses_native_map_converter':'<lm_gle_acb_llcp_map_to_sed_map>' in parent_snapshot,
        'parent_validation_reads_live_snapshot':'<ws63_native_llcp_parent>' in body('ws63_native_llcp_parent_validate'),
        'parent_snapshot_avoids_radio_clock_latch':'<dts_gle_read_cur_clock>' not in parent_snapshot,
        'raw_rx_readiness_interposed':'<evt_task_gle_iob_connection_established>' in body('native_evt_task_gle_iob_process_rx_desc_isr'),
        'all_rx_descriptors_observed':'<evt_task_gle_iob_process_rx_desc_isr>' in body('evt_task_gle_iob_recv_data_isr'),
        'rx_observer_keeps_native_parser':'<native_evt_task_gle_iob_process_rx_desc_isr>' in body('evt_task_gle_iob_process_rx_desc_isr'),
        'valid_rx_preserves_native_transition':'<native_evt_task_gle_iob_connection_established>' in body('evt_task_gle_iob_connection_established'),
        'valid_rx_repairs_acquisition_transition':'<ws63_native_iob_sync_acquired>' in body('evt_task_gle_iob_connection_established'),
        'acquisition_uses_native_future_instant':'<__wrap_evt_sched_update_acl_param_with_instant>' in body('ws63_native_iob_sync_acquired'),
        'future_instant_trampoline_targets_native':'<evt_sched_update_acl_param_with_instant>' in body('__wrap_evt_sched_update_acl_param_with_instant'),
        'readiness_no_alias_recursion':'<evt_task_gle_iob_connection_established>' not in body('native_evt_task_gle_iob_connection_established'),
        'parent_destroy_retires_child':'<ws63_native_iob_parent_retire>' in body('evt_task_gle_acb_destory'),
        'parent_reset_retires_children':'<ws63_native_iob_parent_retire>' in body('evt_task_gle_acb_env_deinit'),
        'parent_snapshot_checks_pending_map':'<lm_gle_acb_fsm_find_srv>' in parent_snapshot,
        'selected_start_uses_owned':selected_start['pass_'] if secure or workspace else '<ws63_native_iob_start_owned>' in body('ws63_native_iob_start_negotiated'),
        'owned_start_uses_translation':'<ws63_native_iob_translate_owned>' in body(start_body),
        'owned_start_uses_installer':'<ws63_native_iob_start_configured>' in body(start_body),
        'publication_guard_revalidates_parent':'<reference_check>' in body('native_start_admit') and
            '<ws63_native_llcp_parent_validate>' in body('reference_check'),
        'construction_prechecks_same_reference':'<reference_check>' in body(start_body),
        'reference_precheck_projects_actual_instant':'<audio_radio_project>' in body('reference_check'),
        'publication_guard_binds_rx':'<ws63_native_iob_bind>' in body('native_start_admit'),
        'iob_fsm_uses_extended_state_table':'<lm_gle_iob_get_sta_tbl>' in body('lm_gle_iob_fsm_create'),
        'local_stop_wait_ack_cancels_timer':'<btc_timer_cancel>' in body('ws63_iob_local_stop_wait_ack'),
        'local_stop_wait_ack_uses_native_stop':'<lm_gle_iob_disc_without_terminate_act>' in body('ws63_iob_local_stop_wait_ack'),
        'map_program_creation_interposed':'<evt_task_gle_acb_add_instant_prog>' in body('lm_gle_acb_map_add_instant_prog'),
        'map_program_keeps_native_allocation':'<native_evt_task_gle_acb_add_instant_prog>' in body('evt_task_gle_acb_add_instant_prog'),
        'map_tx_refresh_interposed':'<evt_task_gle_acb_refresh_map_instant>' in body('evt_task_gle_acb_refresh_llcp_instant'),
        'map_tx_refresh_keeps_native':'<native_evt_task_gle_acb_refresh_map_instant>' in body('evt_task_gle_acb_refresh_map_instant'),
        'map_effective_keeps_native':'<native_lm_gle_acb_map_instant_prog_cbk>' in body('lm_gle_acb_map_instant_prog_cbk'),
        'map_ack_keeps_native':'<native_lm_gle_map_ind_ack_act>' in body('lm_gle_map_ind_ack_act'),
        'map_late_T_set_map_interposed':'<lm_gle_acb_set_map>' in body('native_lm_gle_llcp_chnl_map_ind_act'),
        'map_late_G_ack_set_map_interposed':'<lm_gle_acb_set_map>' in body('native_lm_gle_map_ind_ack_instant_past_act'),
        'map_set_keeps_native':'<native_lm_gle_acb_set_map>' in body('lm_gle_acb_set_map'),
        'map_request_arbitrates_open':'<ws63_native_llcp_open_map_defer>' in body('lm_gle_req_map_upd_act'),
        'map_request_preserves_native':'<native_lm_gle_req_map_upd_act>' in body('lm_gle_req_map_upd_act'),
        'initial_map_compare_is_member_local':'<ws63_initial_map_compare>' in body('native_lm_gle_req_map_upd_act') and '<memcmp>' not in body('native_lm_gle_req_map_upd_act'),
        'initial_map_compare_keeps_libc':initial_map_comparison_link(disassembly)['pass_'],
        'initial_map_request_scope_enters':'<ws63_native_llcp_initial_map_enter>' in body('lm_gle_req_map_upd_act'),
        'initial_map_request_scope_leaves':'<ws63_native_llcp_initial_map_leave>' in body('lm_gle_req_map_upd_act'),
        'initial_map_compare_does_not_seed_timeline':'<audio_map_record>' not in body('ws63_native_llcp_initial_map_compare'),
        'open_map_uses_native_save':'<fsm_msg_save_to_tail_ext>' in body('ws63_native_llcp_open_map_defer'),
        'event_map_consumes_fresh_parent_time':'<ws63_native_llcp_event_time>' in body('ws63_native_llcp_event_map'),
        'event_map_selects_actual_timeline':'<audio_map_select>' in body('ws63_native_llcp_event_map'),
        'event_map_converts_protocol_bits':'<lm_gle_acb_llcp_map_to_sed_map>' in body('ws63_native_llcp_event_map'),
        'native_records_publish_timeline':'<audio_map_record>' in body('ws63_native_llcp_map_record'),
        'first_event_rechecks_map_lease':'<ws63_native_llcp_first_map_check>' in body('evt_task_gle_iob_start_cbk'),
        'first_map_uses_actual_timeline':'<ws63_native_llcp_event_map>' in body('ws63_native_llcp_first_map'),
        'publication_rechecks_first_map':'<first_map_validate>' in body('native_start_admit'),
        'iob_event_uses_map_consumer':'<ws63_native_llcp_event_map>' in body('evt_task_gle_iob_start_cbk'),
        'iob_event_fault_requests_task_cleanup':'<ws63_native_iob_fail>' in body('evt_task_gle_iob_start_cbk'),
        'publication_guard_avoids_unbounded_clock':'<dts_gle_read_cur_clock>' not in body('native_start_admit'),
        'tx_program_uses_bounded_owner':'<evt_task_gle_iob_prog_hci_data>' in body('evt_task_gle_iob_prog_tx'),
        'tx_owner_keeps_native_reconfigure':'<native_evt_task_gle_iob_prog_hci_data>' in body('evt_task_gle_iob_prog_hci_data'),
        'tx_owner_uses_native_programmer':'<evt_task_gle_iob_prog_tx_node>' in body('evt_task_gle_iob_prog_hci_data'),
        'tx_owner_uses_native_base_counter':'<evt_task_gle_iob_cal_basecnt>' in body('evt_task_gle_iob_prog_hci_data'),
        'tx_flush_uses_owner_release':'<evt_task_gle_iob_tx_node_free>' in body(
            ('native_' if vendor_turn else '')+'evt_task_gle_iob_flush_and_free_txnode'),
        'tx_teardown_uses_owner_release':'<evt_task_gle_iob_tx_node_free>' in body('evt_task_gle_iob_free_tx_prog_queue'),
        'tx_foreign_release_keeps_native':'<native_evt_task_gle_iob_tx_node_free>' in body('evt_task_gle_iob_tx_node_free'),
        'tx_unbind_waits_for_pool_close':'<ws63_native_tx_attached>' in body('ws63_native_iob_unbind'),
        'tx_wire_counter_reads_actual_sed':'<evt_task_gle_iob_get_base>' in body('evt_task_gle_iob_prog_hci_data'),
        'rx_metadata_reads_actual_sed':'<evt_task_gle_iob_get_base>' in body('receive_descriptor'),
    }
    if vendor_b0_tx_length:
        composer = body('evt_task_gle_acb_prog_llcp')
        checks.update(vendor_b0_uses_native_copy=composer.count('<ws63_vendor_b0_copy_to_em>') == 1 and
                      '<em_wr>' not in composer and '<em_wr>' in body('ws63_vendor_b0_copy_to_em'))
    if workspace:checks['open_map_uses_native_restore']='<fsm_msg_restore_to_head_ext>' in body('ws63_native_llcp_open_map_release')
    if vendor_context:
        descriptor_rx=body('evt_task_gle_acb_process_rx_desc_isr')
        content_rx=body('evt_task_gle_acb_process_rx_content_isr')
        owner=body('evt_task_gle_acb_recv_llcp')
        enqueue=body('vendor_enqueue')
        protection=re.search(r'<(vendor_protected(?:\.isra\.\d+)?)>',enqueue)
        callers=re.findall(r'(?m)^ +[0-9a-f]+:[^\n]* <evt_task_gle_acb_recv_llcp>$',disassembly)
        checks.update(
            vendor_entry_only_from_native_rx=len(callers)==1 and
                '<evt_task_gle_acb_recv_llcp>' in body('evt_task_gle_acb_recv_llcp_isr'),
            vendor_native_error_gate=bool(re.search(r'\b3b7f\b[^\n]*\n(?:[^\n]*\n){1,3}[^\n]*\bbnez\b', descriptor_rx)) and
                '<evt_task_gle_rxpd_rx_error_func>' in descriptor_rx and
                '<evt_task_gle_acb_process_rx_content_isr>' in descriptor_rx and
                '<evt_task_gle_acb_recv_llcp_isr>' in content_rx and
                '<encrypt_is_rx_mic_en>' in body('evt_task_gle_rxpd_rx_error_func') and
                '<encrypt_is_rx_mic_en>' in body('evt_task_gle_get_rx_length'),
            vendor_checks_live_mic='<vendor_enqueue>' in owner and (
                '<encrypt_is_rx_mic_en>' in enqueue or bool(protection and
                 '<encrypt_is_rx_mic_en>' in body(protection.group(1)))),
        )
    time_entry='not selected'
    if workspace or secure or query_server or re.search(r'^[0-9a-f]+ <event_time_locked>:',disassembly,re.M):
        if query_server and (not workspace or not body('ws63_device_discovery_begin_server') or body('audio_ws63_host_attach',optional=True)):
            raise RuntimeError('Expected non-media discovery-server build for optional time wrapper')
        time_body=body('ws63_native_llcp_event_time',optional=query_server)
        time_entry='audited' if time_body is not None else 'absent in query-only server'
        checks.update(event_map_clock_link(body('ws63_native_llcp_event_map'),time_body,
            body('event_time_locked'),body('lm_gle_acb_llcp_map_to_sed_map'),query_server=query_server))
    callback=re.search(r'^([0-9a-f]+) <lm_gle_acb_map_instant_prog_cbk>:',disassembly,re.M)
    checks['map_program_callback_is_observer']=bool(callback and re.search(
        r'l\.li\s+\w+,0x'+format(int(callback.group(1),16),'x')+r'\b',
        body('lm_gle_acb_map_add_instant_prog')))
    if not all(checks.values()): raise RuntimeError('LLCP call-site audit failed: '+repr(checks))
    return {'scope':'static native call sites only; no ISO readiness claim','checks':checks,
            'selected_start':selected_start,'standalone_event_time':time_entry}


def schedule_end_link(disassembly,acquisition_gate=True):
    """Actual end/acquisition edges only, not runtime STOP/retirement proof."""
    from stack_audit import instructions
    def body(name):
        m=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not m:raise ValueError('missing schedule-end function: '+name)
        return m[1]
    def edges(name,target):
        return [a for a,op,args in instructions(body(name)) if op in ('j','j16','jal','jal16','jalr') and re.search(r'<'+re.escape(target)+r'>$',args)]
    hook='evt_task_gle_iob_end_process';native='native_'+hook
    checks={name+'_interposed':len(edges('evt_task_gle_iob_'+name,hook))==1 for name in ('task_end','ending_event_abnormal','ending_event_int')}
    checks['end_delegates_once']=len(edges(hook,native))==1 and not edges(native,hook)
    direct=edges(native,'evt_task_comm_task_end');via=edges(native,'__wrap_evt_task_comm_task_end')
    checks['native_end_reaches_scheduler_end']=len(direct)+len(via)==1
    if via:
        bridge=instructions(body('__wrap_evt_task_comm_task_end'))
        checks['end_rom_redirect']=len(bridge)==1 and bridge[0][1] in ('j','j16') and len(edges('__wrap_evt_task_comm_task_end','evt_task_comm_task_end'))==1
    checks['native_end_deletes_scheduler']=len(edges('evt_task_comm_task_end','evt_sched_delete_task'))==1
    if acquisition_gate:
        caller='evt_task_gle_iob_connection_established';g=edges(caller,'ws63_native_iob_schedule_acquire_gate');n=edges(caller,'native_'+caller);sync=edges(caller,'ws63_native_iob_sync_acquired')
        checks['acquisition_gate_before_owned_producer']=len(g)==len(sync)==1 and any(g[0]<a<sync[0] for a in n)
    if not all(checks.values()):raise ValueError('schedule-end call-site audit failed: '+repr(checks))
    return dict(scope='static native instruction edges only; not callback/RF/lease retirement success',checks=checks,acquisition_gate=acquisition_gate)


def channel_resource_link(disassembly):
    """Refuse a plaintext/priority image which compiled away the reap fence."""
    from stack_audit import instructions
    bodies=re.findall(r'^[0-9a-f]+ <(ws63_native_channel_(?:work|poll)[^>]*)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    rows=[]
    for name,body in bodies:
        rows.extend(dict(caller=name,address=a,target=args) for a,op,args in instructions(body)
            if op in ('j','j16','jal','jal16','jalr') and re.search(r'<ws63_native_iob_reap_configured>$',args))
    if not rows:raise ValueError('selected native channel lacks actual configured-resource reap edge')
    return dict(scope='actual compiled channel/reap instruction edge, not runtime retirement',edges=rows,pass_=True)




def period_program_link(disassembly):
    pairs=(('evt_task_gle_iob_start_cbk','period_install'),
           ('evt_task_gle_iob_start_cbk','period_programmed'),
           ('period_install','ws63_native_schedule_read'),
           ('period_install','ws63_native_event_check'),
           ('period_install','ws63_native_iob_tx_live'),
           ('period_programmed','period_fields'),
           ('period_fields','ws63_native_schedule_read'))
    checks={a+'->'+b:cold_control_call_witness(disassembly,a,b) for a,b in pairs}
    if not all(checks.values()):raise RuntimeError('Native period execution hooks missing: '+repr(checks))
    return dict(scope='actual linked private target-program/readback/fence calls only; no armed instance or standard update/AUTO acceptance',
        selected=True,checks=checks,protocol_owner_registered=False,hardware_acceptance=False)


def audit_config_link(disassembly,rx_event_observation=False,lease_gate=True,channel_selected=False):
    if type(rx_event_observation) is not bool:raise ValueError('explicit RX event audit selection required')
    def body(name):
        match=re.search(r'^([0-9a-f]+) <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not match: raise RuntimeError('Missing configuration function: '+name)
        return match.group(2)
    pairs={
        'event_start_is_interposed':('native_evt_task_gle_iob_isr_cbk' if rx_event_observation else 'evt_task_gle_iob_isr_cbk','evt_task_gle_iob_start_cbk'),
        'carry_point_interposed':('native_evt_task_gle_iob_start_cbk','evt_task_gle_iob_judge_flush'),
        'cancel_carry_interposed':('evt_task_gle_iob_sw_cbk','evt_task_gle_iob_cancel_cbk'),
        'initialization_interposed':('evt_task_gle_iob_init','evt_task_gle_iob_init_sed'),
        'syncword_update_interposed':('native_evt_task_gle_iob_init_sed','evt_task_gle_iob_update_sed'),
        'event_count_interposed':('native_evt_task_gle_iob_init_sed','evt_task_gle_iob_init_link_param'),
        'before_scheduler_gate':('evt_task_gle_iob_create','evt_task_gle_iob_create_es_task'),
        'scheduler_behind_original':('native_evt_task_gle_iob_create_es_task','__wrap_evt_task_comm_task_start'),
        'scheduler_rom_redirect':('__wrap_evt_task_comm_task_start','evt_task_comm_task_start'),
        'scheduler_inserts_task':('native_evt_task_comm_task_start' if lease_gate else 'evt_task_comm_task_start','evt_sched_insert_task'),
        'stop_retires_binding':('lm_gle_iob_event_sched_stop_act','evt_task_gle_iob_destory'),
        'reset_retires_binding':('L2_reset','evt_task_gle_iob_env_deinit'),
        'deinit_retires_binding':('L2_deinit','evt_task_gle_iob_env_deinit'),
        'destroy_retires_rx':('evt_task_gle_iob_destory','ws63_native_iob_retire'),
        'reset_retires_rx':('evt_task_gle_iob_env_deinit','ws63_native_iob_retire_all'),
    }
    if lease_gate:pairs['scheduler_capture_keeps_original']=('evt_task_comm_task_start','native_evt_task_comm_task_start')
    checks={label:'<'+callee+'>' in body(caller) for label,(caller,callee) in pairs.items()}
    if lease_gate:checks['scheduler_original_does_not_reenter_capture']='<evt_task_comm_task_start>' not in body('native_evt_task_comm_task_start')
    if rx_event_observation:
        checks['event_dispatch_observer_delegates']='<native_evt_task_gle_iob_isr_cbk>' in body('evt_task_gle_iob_isr_cbk')
    for name in ('init_sed','update_sed','init_link_param','create_es_task','destory','env_deinit','start_cbk','judge_flush','cancel_cbk','end_process'):
        symbol='evt_task_gle_iob_'+name
        checks[name+'_original_fallback']='<native_'+symbol+'>' in body(symbol)
        checks[name+'_no_alias_recursion']='<'+symbol+'>' not in body('native_'+symbol)
    start=body('native_evt_task_gle_iob_start_cbk')
    increment=re.search(r'\bsh\s+\w+,164\(\w+\)',start)
    checks['counter_order_sed_increment_carry_tx']=bool(increment and
        0<=start.find('<evt_task_gle_iob_event_start_config_sed>')<increment.start()<
        start.find('<evt_task_gle_iob_judge_flush>')<start.find('<evt_task_gle_iob_prog_tx>'))
    if not all(checks.values()): raise RuntimeError('IOB configuration call-site audit failed: '+repr(checks))
    return {'scope':'static native call sites only; no successful normal ISO establishment', 'checks':checks,
            'period_program':period_program_link(disassembly) if channel_selected else {'selected':False},
            'schedule_end':schedule_end_link(disassembly,lease_gate),
            'channel_resources':channel_resource_link(disassembly) if channel_selected else {'selected':False}}


def audit_open_map_dispatch(elf,nm):
    """Read the final table's data word; do not disassemble data as calls."""
    def address(name):
        rows=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? [A-Za-z] '+re.escape(name)+r'$',nm,re.M)
        if len(rows)!=1:raise ValueError('missing/duplicate map symbol '+name)
        return int(rows[0],16)
    if len(elf)<52 or elf[:7]!=b'\x7fELF\x01\x01\x01' or struct.unpack_from('<H',elf,18)[0]!=243:
        raise ValueError('RV32LE ELF required')
    shoff=struct.unpack_from('<I',elf,32)[0];stride,count=struct.unpack_from('<HH',elf,46)
    if stride!=40 or not count or shoff+stride*count>len(elf):raise ValueError('invalid ELF section table')
    table=address('g_lm_gle_acb_conn_tbl');target=table+0x98;found=[]
    for i in range(count):
        s=struct.unpack_from('<10I',elf,shoff+i*stride)
        if s[1]==1 and s[2]&2 and s[3]<=target and target+8<=s[3]+s[5]:
            off=s[4]+target-s[3]
            if off+8>len(elf):raise ValueError('truncated map table')
            found.append(elf[off:off+8])
    if len(found)!=1:raise ValueError('map dispatch not uniquely file-backed')
    opcode,action=struct.unpack('<II',found[0]);wrapper=address('lm_gle_req_map_upd_act');native=address('native_lm_gle_req_map_upd_act')
    if opcode!=0xb007f or action!=wrapper or wrapper==native:raise ValueError('map timer bypasses OPEN arbiter')
    return dict(scope='final ELF dispatch data only; not hardware/native queue execution',table=table,offset=0x98,
        opcode=opcode,action=action,wrapper=wrapper,native=native,bytes=found[0].hex(),full_acceptance=False)


def audit_service_channel_link(disassembly):
    """The configured build must actually call its single consumer."""
    def body(name):
        found=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not found: raise RuntimeError('Missing configured-session function: '+name)
        return found.group(1)
    edges={
        'host_polls_session':('ws63_audio_control_poll','audio_service_session_channel_poll'),
        'host_binds_session':('ws63_audio_control_poll','audio_service_session_channel_bind'),
        'llcp_routes_session':('llcp_event','audio_service_session_channel_event'),
        'session_binds_consumer':('audio_service_session_channel_bind','ws63_service_channel_bind'),
        'session_requests_initial_map':('audio_service_session_channel_bind','ws63_native_llcp_initial_map_request'),
        'initial_map_request_uses_normal_message':('ws63_native_llcp_initial_map_request','fsm_send_basic_msg'),
        'session_polls_consumer':('audio_service_session_channel_poll','ws63_service_channel_poll'),
        'session_routes_llcp':('audio_service_session_channel_event','ws63_service_channel_event'),
        'session_close_waits_unbind':('audio_service_session_close','ws63_service_channel_unbind'),
        'consumer_installs_admission':('ws63_service_channel_bind','audio_as_owner_channel_backend'),
        'consumer_installs_task_rx':('ws63_service_channel_bind','ws63_native_iob_init'),
        'media_method_reserves_response':('audio_service_session_method','ws63_native_ssap_defer'),
        'media_poll_completes_response':('audio_service_session_channel_poll','ws63_native_ssap_respond'),
        'configuration_uses_checked_planner':('audio_as_owner_method','audio_as_plan_configure_checked'),
        'open_uses_radio_profile':('admit','audio_ws63_pcm_pair'),
        'peer_uses_radio_profile':('work_open','audio_ws63_pcm_peer_supported'),
        'normal_map_report_uses_shared_rows':('audio_channel_map_report','map_report'),
        'retired_map_report_uses_native_status':('map_report','ws63_native_iob_map_status'),
        'retired_map_report_uses_bounded_rows':('channel_map_row','ws63_native_iob_map_trace_read'),
        'fault_report_after_media_quiescent':('audio_service_session_media_quiescent','audio_channel_map_fault_report'),
        'fault_map_report_uses_shared_rows':('audio_channel_map_fault_report','map_report'),
        'historical_map_report_uses_retained_metadata':('parent_maps','ws63_native_llcp_map_retained'),
        'open_releases_map_after_observation':('work_open','ws63_native_llcp_open_map_release'),
    }
    checks={label:'<'+callee+'>' in body(caller) for label,(caller,callee) in edges.items()}
    # The target compiler may inline the pair check into configure_admit, or
    # keep the shared compatibility function as an explicit call boundary.
    direct=cold_control_call_witness(disassembly,'configure_admit','audio_ws63_pcm_configuration')
    via_compatibility=(not direct and cold_control_call_witness(disassembly,'configure_admit','audio_ws63_pcm_compatible_configuration') and
        cold_control_call_witness(disassembly,'audio_ws63_pcm_compatible_configuration','audio_ws63_pcm_configuration'))
    checks['configuration_uses_radio_profile']=direct or via_compatibility
    checks['initial_map_request_does_not_seed_timeline']='<audio_map_record>' not in body('ws63_native_llcp_initial_map_request')
    policy=re.search(r'^([0-9a-f]+) <configure_admit>:',disassembly,re.M)
    checks['consumer_installs_configuration_policy']=bool(policy and re.search(
        r'\bl\.li\s+\w+,0x'+format(int(policy.group(1),16),'x')+r'\b',body('ws63_service_channel_bind')))
    checks['diagnostic_lifecycle_absent']=not re.search(r'^[0-9a-f]+ <audio_iob_lifecycle_init>:',disassembly,re.M)
    if not all(checks.values()): raise RuntimeError('Configured-session call-site audit failed: '+repr(checks))
    route='direct' if direct else 'via_compatibility'
    return {'scope':'actual static session/consumer call sites, not hardware completion','checks':checks,
        'configuration_radio_profile_route':route}


def audit_pcm_host_stack_inputs(out):
    """Pin and retain the cross-object create_thread ABI before --wrap usage."""
    out.mkdir(exist_ok=False)
    inputs=(('bt','libbt_host.a','osdep.c.obj','a3d5ae2b862c35a86c9e66d61ee1637fa2be816688ac0b6a4d9e11946e52ec30'),
            ('bg_common','libbg_common.a','fsm.c.obj','c81835b9afd169ce619e09626478714a627ee82efa609035345829adf1a835e5'))
    records=[];assembly={}
    for folder,lib,obj,pin in inputs:
        path=ROOT/'src/protocol/bt/host'/folder/'ws63-liteos-app'/lib
        if hashlib.sha256(path.read_bytes()).hexdigest()!=pin:raise RuntimeError('Host stack ABI library changed: '+lib)
        target=out/obj;target.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',path,obj]))
        asm=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',target],text=True)
        (out/(obj+'.asm')).write_text(asm);assembly[obj]=asm
        records.append({'library':str(path),'sha256':pin,'object':obj})
    osdep=assembly['osdep.c.obj'];fsm=assembly['fsm.c.obj']
    body=re.search(r'<create_thread>:\n(.*?)(?=\nDisassembly|\Z)',osdep,re.S).group(1)
    if not (re.search(r'lui\s+a3,0x1',body) and re.search(r'li\s+a4,11',body) and 'sys_bt_thread_new' in body and 'create_thread' in fsm):
        raise RuntimeError('Pinned schedule thread calling convention changed')
    (out/'manifest.json').write_text(json.dumps({'inputs':records,'native_bytes':4096,'pcm_bytes':8192,'priority':11,
        'scope':'static task-creation ABI only; runtime watermark still required'},indent=2)+'\n')


def ac1_responder_link(disassembly):
    return {'protected_suite_'+callee:cold_control_call_witness(disassembly,caller,callee)
            for caller,callee in (
                ('gle_hci_command_remove','observe_suite_query'),
                ('ws63_audio_control_poll','ws63_native_hci_select_ac1'),
                ('ws63_native_hci_select_ac1','uapi_gle_set_secu_params'),
                ('uapi_gle_set_secu_params','sapi_gle_set_security_params'),
                ('sapi_gle_set_security_params','gle_sm_set_security_params'),
                ('ws63_parent_auth_poll','ws63_native_hci_ac1_current'))}


def ac2_responder_link(disassembly,nm):
    """No setter, fallback to the synthetic AC1 policy, or missing cold-query witness."""
    checks={'stock_suite_'+callee:cold_control_call_witness(disassembly,caller,callee)
            for caller,callee in (
                ('gle_hci_command_remove','observe_suite_query'),
                ('ws63_audio_control_poll','ws63_native_hci_observe_ac2'),
                ('ws63_parent_auth_poll','ws63_native_hci_ac2_current'))}
    checks['stock_suite_no_setter']=not re.search(
        r'\b(?:ws63_native_hci_(?:select_ac1|ac1_current)|uapi_gle_set_secu_params|'
        r'sapi_gle_set_security_params|gle_sm_set_security_params)\b',nm)
    return checks


def vendor_suite_markers(image,ac1,ac2):
    ready=b'[AUDIOCTRL] QUERY_SUITE_READY version=1 '
    selected=b'[AUDIOCTRL] QUERY_SUITE_SELECTED version=1 '
    if ac1 and ac2 or image.count(ready)!=int(ac1 or ac2) or image.count(selected)!=int(ac1 or ac2):
        return False
    masks=ready+b'generation=%u query=1c07 status=0 masks='
    return (image.count(masks+b'01010302 readback=1 irq=0')==int(ac1) and
            image.count(masks+b'03030302 readback=1 irq=0')==int(ac2))


def cold_control_call_witness(assembly,caller,callee):
    """Actual direct/tail instruction to a defined named source clone only."""
    from stack_audit import instructions
    variant=lambda name:re.escape(name)+r'(?:\.(?:constprop|isra|part)\.\d+)*'
    targets={int(a,16) for a in re.findall(r'^([0-9a-f]+) <'+variant(callee)+r'>:',assembly,re.M)}
    bodies=re.findall(r'^[0-9a-f]+ <'+variant(caller)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
    for body in bodies:
        for _,op,arg in instructions(body):
            if op not in ('jal','jal16','j','j16','call','tail'):continue
            m=re.search(r'\b([0-9a-f]+) <'+variant(callee)+r'>$' ,arg)
            if m and int(m[1],16) in targets:return True
    return False


def pcm_owner_calls(assembly, nm, edges):
    """Require the same sized owner for both sides of each call chain.

    GCC may keep just a specialized clone of a local function. The clone
    suffix alone is insufficient: check the symbol, addresses, instruction
    and exact callee, and never join a caller to a different clone's exits.
    """
    from stack_audit import instructions
    owners={'receive_identity','arm_stream_deadline'}
    needed={k:v for k,v in edges.items() if owners.intersection(v)}
    names={name for pair in needed.values() for name in pair}
    locations={n:[] for n in names}
    for address,size,symbol in re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [TtWw] (\S+)$',nm,re.M):
        name=re.sub(r'(?:\.(?:isra|constprop|part)\.\d+)+$','',symbol)
        if name in names and int(size,16):
            locations[name].append((int(address,16),symbol,int(size,16)))
    defined={(int(a,16),n) for a,n in re.findall(r'^([0-9a-f]+) <([^>]+)>:',assembly,re.M)}
    sites={}
    for name in {src for src,_ in needed.values()}:
        if len(locations[name])!=1:
            continue
        start,sym,size=locations[name][0]
        body=re.search(r'^0*'+format(start,'x')+r' <'+re.escape(sym)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.S|re.M)
        if not body:continue
        for pc,op,arg in instructions(body[1]):
            if not start<=pc<start+size or op not in ('jal','jal16','j','j16','call','tail'):continue
            dest=re.search(r'\b([0-9a-f]+) <([^>]+)>$',arg)
            if dest:
                sites[(name,int(dest[1],16),dest[2])]=pc
    evidence={}
    for label,(caller,callee) in needed.items():
        if len(locations[callee])!=1:continue
        to,target,_=locations[callee][0]
        pc=sites.get((caller,to,target))
        if pc is not None and (to,target) in defined:
            evidence[label]=dict(caller=locations[caller][0][1],site=pc,callee=target,target=to)
    return needed,evidence


def sized_function_assembly(assembly,nm):
    """Keep declared function extents, never objdump-decoded following strings.

    Unsized symbols remain target headings only, not caller-body evidence.
    This is not CFG/indirect-call reachability analysis.
    """
    sizes={m[3]:int(m[2],16) for m in re.finditer(r'^([0-9a-f]+) ([0-9a-f]+) [TtWw] (\S+)$',nm,re.M)}
    lines=[];end=0
    for line in assembly.splitlines():
        m=re.match(r'^([0-9a-f]+) <([^>]+)>:$',line)
        if m:
            end=int(m[1],16)+sizes.get(m[2],0);lines.append(line);continue
        m=re.match(r'^\s*([0-9a-f]+):',line)
        if m and int(m[1],16)<end:lines.append(line)
    return '\n'.join(lines)+'\n'


def child_init_order(assembly, nm):
    """Ordered direct ROM sites in the bounded child owner only, not execution evidence."""
    from stack_audit import instructions
    targets = {0x138e8a:'encrypt_set_ccmctr_initial_vector',
               0x138ea6:'encrypt_set_ccmctr_session_key', 0x138ec2:'encrypt_enable_ccmctr_enc'}
    bodies = re.findall(r'^([0-9a-f]+) <ws63_parent_crypto_install_iob>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',
                        sized_function_assembly(assembly,nm),re.M|re.S)
    if len(bodies)!=1:
        return ()
    calls = []
    for _,op,arg in instructions(bodies[0][1]):
        if op not in ('jal','jal16','call'):
            continue
        match = re.fullmatch(r'(?:ra,\s*)?([0-9a-f]+) <([^>]+)>',arg)
        if match and int(match[1],16) in targets:
            if targets[int(match[1],16)]!=match[2]:
                return ()
            calls.append(int(match[1],16))
    return tuple(calls)


def query_rx_length_link(assembly, nm):
    """Pinned native alias has no ELF size. Use only the call/zero-test/tail
    sequence inside the known parser prefix, not any following data."""
    from stack_audit import instructions
    native='native_evt_task_gle_iob_process_rx_desc_isr'
    gate='ws63_query_iob_rx_length'
    content='evt_task_gle_iob_process_rx_content_isr'
    m=re.search(r'^([0-9a-f]+) <'+native+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
    targets={name:int(a,16) for a,name in re.findall(r'^([0-9a-f]+) <(\w+)>:',assembly,re.M)
             if name in (gate,content)}
    if not m or len(targets)!=2:return False
    start=int(m[1],16)
    code=[i for i in instructions(m[2]) if start<=i[0]<=start+0x13c]
    calls=[i for i,(_,op,arg) in enumerate(code) if op in ('jal','jal16') and
           arg.endswith(f'{targets[gate]:x} <{gate}>') and arg.split(',')[-1]==f'{targets[gate]:x} <{gate}>']
    if len(calls)!=1:return False
    seq=code[calls[0]:calls[0]+7]
    return (len(seq)==7 and seq[0][0]<=start+0x128 and
            [op for _,op,_ in seq[1:]]==['beqz','mv','mv','mv','pop','j'] and
            seq[1][2]==f'a0,{start+0x2a:x} <{native}+0x2a>' and
            seq[-1][2]==f'{targets[content]:x} <{content}>' and
            cold_control_call_witness(sized_function_assembly(assembly,nm),gate,'evt_task_gle_get_rx_length'))


def query_peer_control_link(assembly, nm, *, media=False):
    """Only accept calls made by the authenticated query and its binding owner."""
    bounded = sized_function_assembly(assembly, nm)
    edges = (('audio_service_properties_query_peer_source', 'audio_service_catalog_peer_control'),
             ('ws63_audio_control_poll', 'audio_service_session_bind_remote_source'),
             ('audio_service_session_bind_remote_source', 'ws63_native_ssap_events'))
    if media:
        # The follower prepares the already authenticated parent. The shared
        # secure PCM link audit checks the backend and native ownership below.
        edges += (('audio_service_session_bind_remote_source', 'audio_service_properties_peer_sink'),
                  ('ws63_audio_control_poll', 'query_media_attach'),
                  ('query_media_attach', 'audio_service_session_parent_prepare'),
                  ('query_media_attach', 'audio_ws63_host_attach'),
                  ('query_media_attach', 'audio_pcm_endpoint_attach'),
                  ('audio_ws63_host_attach', 'audio_session_backend_attach'),
                  ('ws63_audio_control_poll', 'audio_pcm_endpoint_poll'),
                  ('ws63_audio_control_poll', 'audio_ws63_host_flush_submissions'),
                  ('ws63_audio_control_poll', 'fault_endpoint_parked_report'),
                  ('fault_endpoint_parked_report', 'query_open_ingress_report'))
    return {f'{caller}->{callee}': cold_control_call_witness(bounded, caller, callee)
            for caller, callee in edges}


def audit_tx_pressure_link(assembly,nm):
    """Defined direct/tail instruction edges only; not a timing/RF proof."""
    assembly=sized_function_assembly(assembly,nm)
    edges=(('pressure_capture','audio_backend_tx_pressure'),
        ('pressure_capture','audio_service_session_pcm_pressure'),
        ('pressure_capture','__wrap_osal_irq_lock'),('pressure_capture','__wrap_osal_irq_restore'),
        ('audio_service_session_pcm_pressure','ws63_native_tx_pressure_get'),
        ('audio_pcm_endpoint_reports_flush','audio_pcm_endpoint_pressure_report'),
        ('audio_pcm_endpoint_pressure_report','audio_service_session_media_quiescent'),
        ('audio_pcm_endpoint_pressure_report','ws63_native_deadline_quiescent'),
        ('audio_pcm_endpoint_pressure_report','audio_get_stats'))
    checks={a+'->'+b:cold_control_call_witness(assembly,a,b) for a,b in edges}
    checks['actual_rejection_outlet']=(cold_control_call_witness(assembly,'audio_pcm_endpoint_poll','pressure_capture') or
        (cold_control_call_witness(assembly,'audio_pcm_endpoint_poll','pcm_endpoint_poll_owned') and
         cold_control_call_witness(assembly,'pcm_endpoint_poll_owned','pressure_capture')) or
        (cold_control_call_witness(assembly,'audio_pcm_endpoint_poll','source_reject_record') and
         cold_control_call_witness(assembly,'source_reject_record','pressure_capture')))
    for caller in ('pressure_capture','audio_backend_tx_pressure','ws63_native_tx_pressure_get'):
        for forbidden in ('osal_printk','audio_poll','audio_backend_tx_done','audio_service_session_pcm_collect_tx',
                          'ws63_native_tx_take','ws63_native_tx_drain_take','ws63_native_tx_submit','ws63_native_tx_close'):
            checks[caller+'!'+forbidden]=not cold_control_call_witness(assembly,caller,forbidden)
    if not all(checks.values()):raise RuntimeError('TX pressure linked call contract failed: '+repr(checks))
    return dict(scope='sized function instruction call sites; IRQ wrapper/runtime, indirect calls and temporal bounds remain separate; no RF outcome',checks=checks)


def cold_record_link(assembly,nm,tx=False,rx=False):
    """Exact compiled record formatter edges; no console atomicity inference."""
    from compiled_evidence import Functions
    f=Functions(assembly,nm);code=f.code('pcm_record_data',part=True)
    prints=[x for x in code if x[1] in ('jal','jal16','call','tail','j','j16') and re.search(r'<osal_printk>$',x[2])]
    bounded=sized_function_assembly(assembly,nm)
    checks={'one_print_callsite':len(prints)==1,
        'layout_uses_formatter':cold_control_call_witness(bounded,'ws63_pcm_layout_report','pcm_record_data')}
    for selected,report,helper,label in ((tx,'envelope_report','envelope_data','tx'),(rx,'rx_envelope_report','rx_envelope_data','rx')):
        if selected:
            checks[label+'_uses_formatter']=(cold_control_call_witness(bounded,report,'pcm_record_data') or
                (cold_control_call_witness(bounded,report,helper) and cold_control_call_witness(bounded,helper,'pcm_record_data')))
    if not all(checks.values()):raise RuntimeError('cold record formatter call contract failed: '+repr(checks))
    return dict(scope='sized compiled formatter and selected report call sites; local buffer/synchronous formatting, not IRQ/console latency or atomicity proof',
        formatter_print_addresses=[x[0] for x in prints],checks=checks)


def baseline_journal_link(assembly,*,body_periodic=False):
    """Baseline copy/output call sites; no timing or hardware inference."""
    if type(body_periodic) is not bool:raise ValueError('explicit journal profile required')
    from control_journal_evidence import required_link_edges
    edges=required_link_edges(body_periodic=body_periodic)
    checks={caller+'->'+callee:cold_control_call_witness(assembly,caller,callee) for caller,callee in edges}
    if not all(checks.values()):raise ValueError('baseline journal call sites incomplete: '+repr(checks))
    return dict(scope='static owned-copy and original parent-retired output call sites only; no runtime or WCET proof',checks=checks)


def discovery_radio_link(assembly,connect=False,server=False):
    edges=(('ws63_audio_control_init','ws63_device_discovery_callbacks'),
           ('ws63_audio_control_poll','ws63_device_discovery_poll'),
           ('ws63_device_discovery_poll','audio_discovery_event'),
           ('ws63_device_discovery_poll','audio_discovery_report_captured' if connect else 'audio_discovery_report'),
           ('ws63_device_discovery_poll','sle_start_seek'),('ws63_device_discovery_poll','sle_stop_seek'),
           ('ws63_device_discovery_poll','sle_start_announce'),('ws63_device_discovery_poll','sle_stop_announce'),
           ('ws63_device_discovery_poll','sle_remove_announce'))
    if type(connect) is not bool or type(server) is not bool or (connect and server):
        raise ValueError('explicit disjoint discovery scope required')
    if server:
        edges += (('ws63_audio_control_poll','device_server_begin'),
            ('device_server_begin','ws63_native_ssap_watch_peer'),
            ('device_server_begin','ws63_device_discovery_begin_server'),
            ('ws63_device_discovery_begin_server','discovery_begin_owned'),
            ('ws63_audio_control_poll','device_server_handoff'),
            ('ws63_audio_control_poll','device_server_report'),
            ('device_server_report','ws63_device_discovery_report'),
            ('device_server_report','osal_printk'),
            ('device_server_handoff','ws63_device_discovery_server_quiet'),
            ('ws63_audio_control_poll','device_server_unused_watch_ready'),
            ('device_server_unused_watch_ready','ws63_device_discovery_server_radio_retired'),
            ('connection','device_server_connection'),
            ('device_server_connection','ws63_device_discovery_parent_admit'))
    else:
        edges += (('ws63_audio_control_poll','ws63_device_discovery_begin'),
            ('ws63_device_discovery_begin','discovery_begin_owned'))
    edges += (('discovery_begin_owned','audio_device_info_encode'),)
    checks={a+'->'+b:cold_control_call_witness(assembly,a,b) for a,b in edges}
    checks['radio_mode_does_not_prebind_peer']=not cold_control_call_witness(assembly,'ws63_audio_control_poll','ws63_native_ssap_watch_peer')
    checks['copied_ingress_wakes_existing_Host']=cold_control_call_witness(assembly,'post','ws63_native_work_notify_control')
    if type(connect) is not bool:raise ValueError('explicit candidate connection scope required')
    if connect:
        for caller,callee in (('ws63_audio_control_poll','device_connect_request'),
            ('ws63_audio_control_poll','device_connect_parent'),
            ('device_connect_request','ws63_device_discovery_select'),
            ('device_connect_request','ws63_device_discovery_validate'),
            ('device_connect_request','ws63_native_ssap_watch_peer'),
            ('device_connect_request','sle_default_connection_param_set'),
            ('device_connect_request','sle_connect_remote_device'),
            ('ws63_device_discovery_select','audio_discovery_select'),
            ('ws63_device_discovery_validate','audio_discovery_select')):
            checks[caller+'->'+callee]=cold_control_call_witness(assembly,caller,callee)
        checks['no_fixed_peer_connect_fallback']=not cold_control_call_witness(assembly,'ws63_audio_control_poll','sle_connect_remote_device')

    if server:
        checks['handoff_does_not_print']=not cold_control_call_witness(assembly,'device_server_handoff','osal_printk')
        checks['server_no_second_radio_owner']=not any(cold_control_call_witness(assembly,'ws63_audio_control_poll',callee)
            for callee in ('sle_start_announce','sle_stop_announce','sle_remove_announce'))
    if not all(checks.values()):raise ValueError('discovery radio SDK edges missing: '+repr(checks))
    return dict(scope='compiled SDK radio/copy/codec call edges; not runtime/PCM/interop acceptance',checks=checks)


def ssap_handoff_link(assembly, *, pcm_session):
    # The application CMake enables --wrap for PCM session builds only.
    base_post='fsm_event_func_external'
    wrapped_post='__wrap_fsm_event_func_external'
    post,other=(wrapped_post,base_post) if pcm_session else (base_post,wrapped_post)
    edges=(('native_finish','gle_tm_data_recv_core'),('native_finish','ssap_recv_data_ind_cbk'),
        ('native_enqueue','btos_new'))
    checks={a+'->'+b:cold_control_call_witness(assembly,a,b) for a,b in edges}
    for caller in ('native_finish','native_enqueue','gle_tm_data_recv'):
        checks[caller+'->'+post]=cold_control_call_witness(assembly,caller,post)
        checks[caller+' excludes '+other]=not cold_control_call_witness(assembly,caller,other)
    if not all(checks.values()):raise ValueError('native SSAP handoff call sites missing: '+repr(checks))
    return dict(version=2,fsm_post=post,scope='linked original TM/SSAP consumers and configured deferred repost',checks=checks)


def audit_pcm_session_link(disassembly,reconfigure=False,period_switch=False,playout_tracking=False,secure=False,service_timing=False,receive_budget=False,clock_capture=False,clock_deadline=False,clock_provider=False,late_complete=False,cold_control=False,pending_start=False,start_hold=False,hold_selected=False,pending_tail=False,*,media_update=False,stop_cancel=False,stop_slow=False,body_transport=False,body_periodic=False,symbols=None,ready_project=False,relay_source=False,rx_clock_trace=False,rx_clock_budget=False,rx_controller=False,direct_shape=False,source_owner=False,source_slot=False,source_timer=False,prepared_view=False,prepared_plan=False,rx_retention_entry=False,post_auth_claim=False):
    """Require boot, public API and owning Host-worker call edges, not just symbols."""
    if type(source_slot) is not bool or source_slot and not source_owner:
        raise ValueError("typed source-slot requires the actual source owner")
    if type(source_timer) is not bool or source_timer and not source_owner:
        raise ValueError("typed source timer requires the actual source owner")
    if type(post_auth_claim) is not bool or post_auth_claim and not (source_owner and secure and body_periodic):
        raise ValueError("post-auth claim requires the secure periodic source owner")
    edges={
        'boot_selects_policy':('audio_task','audio_ws63_init_policy'),
        'boot_installs_endpoint':('audio_task','audio_pcm_endpoint_init'),
        'host_attaches_backend':('ws63_audio_control_poll','audio_ws63_host_attach'),
        'public_rediscovery_checks_retirement':('audio_session_backend_request','audio_service_session_reuse'),
        'passive_follow_ack_from_public_coordinator':('audio_session_backend_poll','audio_service_session_follow_ready'),
        'passive_follow_rechecks_retirement':('audio_service_session_follow_ready','audio_service_session_reuse'),
        'reuse_requires_live_parent':('audio_service_session_reuse','ws63_native_llcp_parent_alive'),
        'host_prepares_actual_parent':('ws63_audio_control_poll','audio_service_session_parent_prepare'),
        'preparation_can_request_real_update':('audio_service_session_parent_prepare','ws63_parent_update_begin'),
        'preparation_can_repeat_real_update':('audio_service_session_parent_prepare','ws63_parent_update_next'),
        'preparation_waits_actual_completion':('audio_service_session_parent_prepare','ws63_parent_update_poll'),
        'preparation_reads_actual_parent':('audio_service_session_parent_prepare','ws63_native_llcp_parent'),
        'manager_dispatches_sdk_request':('ws63_parent_update_begin','parent_update_issue'),
        'repeat_dispatches_sdk_request':('ws63_parent_update_next','parent_update_issue'),
        'manager_uses_sdk_update':('parent_update_issue','sle_update_connect_param'),
        'sdk_callback_forwards_borrowed_value':('parameter_updated','audio_service_session_parent_notify'),
        'callback_copies_to_manager':('audio_service_session_parent_notify','ws63_parent_update_notify'),
        'host_retires_parent_operation':('ws63_audio_control_poll','audio_service_session_parent_retire'),
        'session_retires_manager':('audio_service_session_parent_retire','ws63_parent_update_retire'),
        'rearm_waits_parent_operation':('audio_service_session_quiescent','audio_service_session_parent_retire'),
        'host_runs_public_worker':('ws63_audio_control_poll','audio_ws63_host_poll'),
        'host_runs_endpoint':('ws63_audio_control_poll','audio_pcm_endpoint_poll'),
        'host_checks_media_before_fault_detach':('ws63_audio_control_poll','audio_service_session_media_quiescent'),
        'host_rearms_retired_endpoint':('ws63_audio_control_poll','audio_pcm_endpoint_rearm'),
        'endpoint_cancels_before_rearm':('audio_pcm_endpoint_rearm','ws63_native_deadline_cancel'),
        'endpoint_requires_healthy_quiet_timer':('audio_pcm_endpoint_rearm','ws63_native_deadline_quiescent'),
        'endpoint_uses_guarded_host_rearm':('audio_pcm_endpoint_rearm','audio_ws63_host_rearm'),
        'host_uses_session_rearm':('audio_ws63_host_rearm','audio_session_backend_rearm'),
        'session_checks_transport_quiescence':('audio_session_backend_rearm','audio_service_session_quiescent'),
        'session_rearms_real_core':('audio_session_backend_rearm','audio_backend_rearm'),
        'host_watches_peer_before_bind':('ws63_audio_control_poll','ws63_native_ssap_watch_peer'),
        'host_checks_prebind_faults':('ws63_audio_control_poll','ws63_native_ssap_watch_status'),
        'host_retires_prebind_owner':('ws63_audio_control_poll','retire_pcm_watch'),
        'prebind_retirement_checks_owner':('retire_pcm_watch','ws63_native_ssap_watch_retire'),
        'host_retires_peer_catalog':('ws63_audio_control_poll','audio_service_catalog_retire'),
        'host_retires_peer_properties':('ws63_audio_control_poll','audio_service_properties_retire'),
        'host_drains_connection_transitions':('ws63_audio_control_poll','audio_service_properties_connections_poll'),
        'native_connection_posts_transition':('connection','audio_service_properties_post_connection'),
        'catalog_retire_checks_native_rx_quiet':('audio_service_catalog_retire','ws63_native_ssap_quiescent'),
        'property_retire_checks_native_rx_quiet':('audio_service_properties_retire','ws63_native_ssap_quiescent'),
        'control_attaches_endpoint_parent':('ws63_audio_control_poll','audio_pcm_endpoint_attach'),
        'initial_endpoint_checks_actual_backend':('audio_pcm_endpoint_attach','audio_ws63_host_ready'),
        'worker_runs_public_core':('audio_ws63_host_poll','audio_poll'),
        'session_preserves_public_fault_reason':('audio_session_backend_poll','audio_backend_failure'),
        'worker_runs_real_session':('audio_ws63_host_poll','audio_session_backend_poll'),
        'endpoint_serializes_worker':('audio_pcm_endpoint_poll','pcm_endpoint_poll_owned'),
        'endpoint_requests_public_control':('pcm_endpoint_poll_owned','audio_request'),
        'endpoint_submits_public_pcm':('audio_pcm_endpoint_produce' if relay_source else 'pcm_endpoint_poll_owned','audio_submit_before'),
        'platform_reads_owned_origin':('platform_transmit','audio_backend_tx_origin'),
        'platform_preserves_source_origin':('platform_transmit','audio_session_backend_transmit_origin'),
        'backend_submits_real_service':('audio_session_backend_transmit_origin','audio_service_session_pcm_submit_origin'),
        'service_preserves_source_origin':('audio_service_session_pcm_submit_origin','ws63_service_channel_submit_origin'),
        'channel_preserves_source_origin':('ws63_service_channel_submit_origin','ws63_service_timing_submit' if service_timing else 'ws63_native_tx_submit_origin'),
        ('Host_collects_retired_for_next_source' if relay_source else 'source_collects_retired_before_generation'):('pcm_endpoint_poll_owned','audio_ws63_host_collect_retired'),
        'source_collection_uses_service_owner':('audio_ws63_host_collect_retired','audio_service_session_pcm_collect_tx'),
        'source_collection_uses_public_worker':('audio_ws63_host_collect_retired','audio_ws63_host_poll'),
        'service_collection_uses_channel_owner':('audio_service_session_pcm_collect_tx','ws63_service_channel_collect_tx'),
        'channel_collection_uses_bounded_takes':('ws63_service_channel_collect_tx','tx_completions'),
        'retirement_collection_uses_native_take':('tx_completions','ws63_native_tx_take'),
        'task_clock_is_actually_captured':('sample_clock_reference','ws63_native_llcp_task_clock'),
        'task_clock_uses_bounded_latch':('ws63_native_llcp_task_clock','ws63_native_clock_latch'),
        'publication_reuses_bounded_latch':('native_start_admit','ws63_native_clock_latch'),
        'rx_uses_owned_counter_identity':('rx','receive_identity'),
        'rx_derives_group_from_accepted_profile':('receive_identity','audio_iob_periodic_identify_at'),
        'rx_projects_actual_radio_observation':('resolve_receive' if ready_project else 'receive_identity','ws63_native_llcp_event_time'),
        'rx_captures_actual_task_bracket':('ws63_service_timing_project' if service_timing else 'receive_identity','ws63_native_llcp_task_clock'),
        'rx_converts_protocol_target_window':('ws63_service_timing_project' if service_timing else 'receive_identity','audio_radio_task_project'),
        'rx_identity_report_waits_media_quiet':('radio_report_if_quiet','rx_identity_report'),
        'schedule_creation_wrapped':('init_schedule','__wrap_create_thread'),
        'pcm_thread_uses_native_creator':('__wrap_create_thread','sys_bt_thread_new'),
        'other_threads_use_original':('__wrap_create_thread','create_thread'),
        'host_checks_watermark':('ws63_audio_control_poll','ws63_host_stack_report'),
        'watermark_snapshot':('ws63_host_stack_report','stack_snapshot'),
        'watermark_uses_kernel_info':('stack_snapshot','LOS_TaskInfoGet'),
        'phase_watermark_snapshot':('ws63_host_stack_checkpoint','stack_snapshot'),
        'boot_enables_completion_wake':('audio_task','ws63_native_work_signal_enable'),
        'bridge_waits_completion_event':('audio_task','ws63_native_work_wait'),
        'completion_wait_uses_kernel':('ws63_native_work_wait','LOS_EventRead'),
        'wake_has_static_initialization':('ws63_native_work_signal_enable','LOS_EventInit'),
        'native_retirement_signals_worker':('evt_task_gle_iob_tx_node_free','ws63_native_work_notify'),
        'native_rx_tracks_valid_pcm_phase':('evt_task_gle_iob_process_rx_desc_isr','ws63_native_iob_sync_track'),
        'tracking_uses_native_future_instant':('ws63_native_iob_sync_track','__wrap_evt_sched_update_acl_param_with_instant'),
        'future_instant_trampoline_reaches_native':('__wrap_evt_sched_update_acl_param_with_instant','evt_sched_update_acl_param_with_instant'),
        'native_rx_records_bounded_phase':('evt_task_gle_iob_process_rx_desc_isr','ws63_native_iob_rx_phase_record'),
        'retired_report_reads_phase':('tx_ledger_report','ws63_native_iob_rx_phase_read'),
        'boot_leases_deadline_timer':('audio_task','ws63_native_deadline_init'),
        'endpoint_selects_absolute_deadline':('pcm_endpoint_poll_owned','arm_stream_deadline'),
        'endpoint_arms_absolute_deadline':('arm_stream_deadline','ws63_native_deadline_at'),
        'control_budget_uses_endpoint_duration':('ws63_audio_control_poll','audio_pcm_endpoint_duration_ms'),
        'deadline_uses_native_start':('ws63_native_deadline_at','uapi_timer_start'),
        'deadline_cancels_native_timer':('ws63_native_deadline_cancel','uapi_timer_stop'),
    }
    if relay_source:
        # The pre-generation collector is legacy-only: its full public poll
        # would drain the copy already accepted by the relay before this flush.
        for key in ('Host_collects_retired_for_next_source','source_collection_uses_service_owner',
                    'source_collection_uses_public_worker','service_collection_uses_channel_owner',
                    'channel_collection_uses_bounded_takes'):
            edges.pop(key)
        edges['relay_flush_refreshes_real_session']=('audio_ws63_host_flush_submissions','audio_session_backend_poll')
        edges['relay_flush_uses_guarded_public_TX']=('audio_ws63_host_flush_submissions','audio_backend_poll_tx')
        edges['relay_regular_owner_collects_retired']=('work','tx_completions')
    if type(stop_cancel) is not bool:raise ValueError('typed local CANCEL call audit required')
    if stop_cancel:edges['endpoint_requests_public_cancel']=('pcm_endpoint_poll_owned','audio_request_stop')
    if type(stop_slow) is not bool:raise ValueError('typed slow STOP call audit required')
    if stop_slow:
        edges['controlled_consumer_yields_in_task']=('stop_trial_delay','osal_msleep')
        edges['stop_trace_is_actual_core_snapshot']=('stop_trial_capture','audio_backend_stop_trace')
    if type(media_update) is not bool:raise ValueError('typed media-update call audit required')
    if media_update:
        edges['media_witness_checks_application_return']=('ws63_service_update_delivered','audio_backend_rx_returned')
        edges['channel_preserves_source_origin']=('ws63_service_channel_submit_origin','ws63_service_update_submit')
        edges['media_preserves_source_origin']=('ws63_service_update_submit','ws63_service_timing_submit')
        edges['media_cutover_preserves_source_origin']=('ws63_service_update_submit','ws63_service_timing_submit_cutover')
        edges['media_cutover_uses_same_submit']=('ws63_service_timing_submit_cutover','ws63_service_timing_submit')
    if clock_capture:
        edges['task_clock_uses_bounded_latch']=('ws63_native_llcp_task_clock_observed','ws63_native_clock_latch_observed')
        edges['ordinary_task_clock_uses_same_capture']=('ws63_native_llcp_task_clock','ws63_native_llcp_task_clock_observed')
        edges['ordinary_latch_uses_same_transaction']=('ws63_native_clock_latch','ws63_native_clock_latch_observed')
        edges['tx_clock_supplies_owned_capture']=('ws63_service_timing_submit','ws63_native_llcp_task_clock_observed')
    if clock_deadline:
        edges['task_clock_uses_bounded_latch']=('task_clock_owned','ws63_native_clock_latch_observed')
        edges['observed_clock_uses_same_owner']=('ws63_native_llcp_task_clock_observed','task_clock_owned')
        edges['tx_clock_supplies_owned_capture']=('ws63_service_timing_submit','ws63_native_llcp_task_clock_budgeted')
        edges['budgeted_clock_uses_same_owner']=('ws63_native_llcp_task_clock_budgeted','task_clock_owned')
        edges['owner_can_continue_same_request']=('task_clock_owned','ws63_native_clock_continue')
        edges['continuation_checks_tcxo']=('ws63_native_clock_continue','uapi_tcxo_get_us')
    if clock_provider:
        edges['tx_clock_supplies_owned_capture']=('ws63_service_timing_submit','controller_observe')
        edges['rx_captures_actual_task_bracket']=('ws63_service_timing_project','controller_observe')
        edges['data_clock_uses_owned_native_copy']=('controller_observe','ws63_native_llcp_controller_clock')
    if secure:
        # This candidate admits an already-matched10ms protected parent. The
        # plaintext normal-update entry is intentionally unreachable here.
        del edges['preparation_can_request_real_update']
        del edges['manager_dispatches_sdk_request']
        edges['preparation_requires_private_security']=('audio_service_session_parent_prepare','ws63_parent_crypto_ready')
    if type(source_owner) is not bool or source_owner and not relay_source:
        raise ValueError('explicit serialized relay source-owner selection required')
    if source_owner:
        split=cold_control_call_witness(disassembly,'audio_pcm_source_poll_observed','source_poll_owned')
        copy_owner='source_poll_owned' if split else 'audio_pcm_source_poll_observed'
        edges['endpoint_submits_public_pcm']=('audio_pcm_endpoint_produce','audio_pcm_source_poll_observed')
        edges.update(source_owner_public_copy=(copy_owner,'audio_submit_source_before' if source_slot else 'audio_submit_before'),
            source_owner_actual_generator=(copy_owner,'audio_pcm_generate_frame'),
            source_owner_initialized=('audio_pcm_endpoint_init_format','audio_pcm_source_init'),
            source_owner_live_alignment=('source_alignment_poll','audio_pcm_source_start'),
            source_owner_closes_before_reuse=('source_run_closed','audio_pcm_source_stop'),
            source_owner_stop_snapshot=('source_run_closed','audio_pcm_source_read'),
            source_owner_preserves_borrow_guard=('source_owner_admit','ws63_native_work_producer_owned'))
        if cold_control_call_witness(disassembly,copy_owner,'source_generate'):
            edges['source_owner_actual_generator']=('source_generate','audio_pcm_generate_frame')
            edges['source_owner_uses_shared_generator']=(copy_owner,'source_generate')
        if cold_control_call_witness(disassembly,'audio_task','ws63_native_work_set_source_prepare'):
            edges.update(source_prepare_uses_core_lease=('audio_pcm_endpoint_prepare','audio_pcm_source_prepare'),
                source_prepare_uses_shared_generator=('audio_pcm_source_prepare','source_generate'))
        if post_auth_claim and not split:
            raise ValueError('post-auth endpoint lacks the original Host claim')
        if split:
            shared='claim_prepared' if post_auth_claim else 'audio_pcm_endpoint_claim_prepared'
            if post_auth_claim:
                edges.update(host_tail_claim_shared=('audio_pcm_endpoint_claim_prepared',shared),
                    host_auth_claim_shared=('audio_pcm_endpoint_claim_after_auth',shared))
            edges.update(host_claim_at_control_tail=('ws63_audio_control_poll','audio_pcm_endpoint_claim_prepared'),
                host_claim_uses_core=(shared,'audio_pcm_source_claim_prepared'),
                host_claim_uses_one_public_copy=('audio_pcm_source_claim_prepared','source_poll_owned'),
                relay_credit_pressure_prepares_source=('audio_pcm_endpoint_produce','audio_pcm_source_prepare'),
                host_claim_collects_safe_retirements=(shared,'audio_ws63_host_collect_retired'),
                claim_collection_uses_service=('audio_ws63_host_collect_retired','audio_service_session_pcm_collect_tx'),
                claim_collection_refreshes_session=('audio_ws63_host_collect_retired','audio_session_backend_poll'),
                claim_collection_releases_only_completed=('audio_ws63_host_collect_retired','audio_backend_poll_tx_completions'),
                claim_service_uses_channel=('audio_service_session_pcm_collect_tx','ws63_service_channel_collect_tx'),
                claim_channel_collects_native=('ws63_service_channel_collect_tx','tx_completions'))
            for other in ('audio_ws63_host_poll','audio_backend_poll_tx','audio_poll'):
                if cold_control_call_witness(disassembly,'audio_ws63_host_collect_retired',other):
                    raise ValueError('Host claim collection must not dispatch public queues')
    edges['deadline_reads_public_playout']=('arm_stream_deadline','audio_backend_next_playout')
    if receive_budget:
        edges.update(receive_budget_validation=('audio_backend_receive','audio_receive_clock_check'),
            receive_budget_anchor=('audio_backend_receive','audio_receive_clock_begin'),
            protocol_projection_tracking=('audio_poll','audio_receive_clock_adjust'),
            completion_capture_init=('receive_init','audio_periodic_init_late_budgeted' if late_complete else 'audio_periodic_init_budgeted'))
    if reconfigure:
        edges.update({
            'endpoint_enables_passive_follow':('audio_pcm_endpoint_attach','audio_ws63_host_follow'),
            'follow_enters_public_coordinator':('audio_ws63_host_follow','audio_session_backend_follow'),
            'follow_sets_actual_service_fence':('audio_session_backend_follow','audio_service_session_follow'),
            'endpoint_waits_real_peer_format':('pcm_endpoint_poll_owned','audio_ws63_host_peer_format'),
            'peer_format_enters_coordinator':('audio_ws63_host_peer_format','audio_session_backend_peer_format'),
            'peer_format_reads_actual_owner':('audio_session_backend_peer_format','audio_service_session_observe'),
        })
    if period_switch:
        edges.update({
            'configured_waits_parent':('configure_finish','audio_service_session_parent_align'),
            'accepted_parent_reconfigure':('audio_service_session_parent_align','audio_service_session_parent_reconfigure'),
            'parent_reconfigure_prepare':('audio_service_session_parent_reconfigure','audio_service_session_parent_prepare'),
            'parent_prepare_next':('audio_service_session_parent_prepare','ws63_parent_update_next'),
        })
    if cold_control:
        edges.update({
            'cold_scope_starts_at_owned_attach':('audio_pcm_endpoint_attach','ws63_control_journal_begin'),
            'cold_complete_copies_real_event':('event','ws63_control_journal_event'),
            'cold_phase_copies_kernel_snapshot':('stack_snapshot','ws63_control_journal_stack'),
            'cold_wire_copies_owned_bytes':('cold_wire','ws63_control_journal_wire'),
            'cold_remote_result_uses_journal':('audio_service_session_remote_result','cold_wire'),
            'cold_peer_method_uses_journal':('audio_service_session_method','cold_wire'),
            'cold_peer_reply_uses_journal':('audio_service_session_channel_poll','cold_wire'),
            'cold_report_requires_release':('report','ws63_control_journal_flush'),
            'cold_flush_checks_core_state':('ws63_control_journal_flush','audio_get_state'),
            'cold_flush_checks_media_and_control':('ws63_control_journal_flush','audio_service_session_report_ready'),
            'cold_report_checks_native_release':('audio_service_session_report_ready','audio_service_session_channel_released'),
            'cold_report_checks_local_control':('audio_service_session_report_ready','ws63_native_ssap_local_idle'),
            'cold_local_control_checks_native_task':('ws63_native_ssap_local_idle','native_idle'),
            'cold_flush_checks_timer':('ws63_control_journal_flush','ws63_native_deadline_quiescent'),
            'cold_only_flush_renders':('ws63_control_journal_flush','render'),
            'cold_terminal_only_details':('audio_service_session_rx_events_report','retired_detail_report'),
        })
    if pending_start:
        edges.update({
            'pending_query_requires_real_queue':('audio_ws63_host_pending_start_receive','audio_service_session_pcm_next_delivery'),
            'pending_query_checks_owner':('audio_ws63_host_pending_start_receive','audio_service_session_observe'),
            'pending_endpoint_uses_actual_generation':('pending_start_receive','audio_ws63_host_pending_start_receive'),
            'pending_endpoint_arms_absolute_target':('arm_pending_start_receive','ws63_native_deadline_at'),
            'pending_endpoint_leases_exact_generation':('arm_pending_start_receive','ws63_native_deadline_ensure'),
            'pending_complete_preserves_lease':('event','ws63_native_deadline_ensure'),
            'pending_lease_uses_original_begin':('ws63_native_deadline_ensure','ws63_native_deadline_begin')})
    if pending_start and pending_tail:
        edges['pending_tail_preserves_absolute_target']=('audio_pcm_endpoint_service_after_source','arm_pending_start_receive')
    if start_hold:
        edges.update({
            'hold_dispatched_by_real_backend':('audio_session_backend_poll','start'),
            'hold_after_verified_start':('start','start_hold_gate'),
            'hold_exact_request_baseline':('audio_session_backend_request','audio_backend_start_snapshot'),
            'hold_exact_live_state':('start_hold_gate','audio_backend_start_snapshot'),
            'hold_real_completion':('start','finish'),
            'hold_queues_original_completion':('finish','audio_backend_complete')})
        if hold_selected:edges['hold_compact_timer_history']=('start_hold_gate','ws63_native_deadline_fire_read')
    if body_transport:
        edges['channel_preserves_source_origin']=('ws63_service_channel_submit_origin','ws63_native_tx_submit_input_origin')
        edges['body_receive_validates_standard_identity']=('rx','audio_periodic_push_identified_local')
        edges['body_submit_uses_owned_SDU_encoder']=('body_submit','ws63_service_tx_submit_periodic_fifo')
    if body_periodic:
        if not body_transport or not service_timing or not receive_budget:raise ValueError('periodic BODY requires timed/receive owners')
        edges['channel_preserves_source_origin']=('ws63_service_channel_submit_origin','ws63_native_tx_submit_input_window')
        edges['body_receive_validates_standard_identity']=('rx','audio_periodic_push_identified_resolved' if ready_project else 'audio_periodic_push_identified')
        edges['body_submit_uses_owned_SDU_encoder']=('body_submit','ws63_service_timing_submit_periodic')
        if media_update:
            for key in ('media_preserves_source_origin','media_cutover_preserves_source_origin','media_cutover_uses_same_submit'):edges.pop(key)
            edges['body_submit_uses_owned_SDU_encoder']=('body_submit','ws63_service_update_submit_periodic')
            edges.update(body_accepted_axis=('ws63_service_update_submit_periodic','ws63_native_iob_update_timeline'),
                body_current_axis=('ws63_service_update_submit_periodic','ws63_service_timing_submit_periodic'),
                body_cutover_axis=('ws63_service_update_submit_periodic','ws63_service_timing_submit_periodic_cutover'),
                body_same_encoder=('ws63_service_timing_submit_periodic_cutover','ws63_service_timing_submit_periodic'))
    if type(rx_clock_budget) is not bool or rx_clock_budget and not rx_clock_trace:raise ValueError('explicit traced RX budget scope required')
    if type(rx_clock_trace) is not bool:raise ValueError('explicit RX clock link scope required')
    if rx_clock_trace:
        if not (service_timing and body_periodic and ready_project) or clock_capture or clock_deadline or clock_provider:
            raise ValueError('RX-only clock audit requires unchanged ready BODY clock policy')
        edges.update(task_clock_uses_bounded_latch=('ws63_native_llcp_task_clock_observed','ws63_native_clock_latch_observed'),
            ordinary_task_clock_uses_same_capture=('ws63_native_llcp_task_clock','ws63_native_llcp_task_clock_observed'),
            ordinary_latch_uses_same_transaction=('ws63_native_clock_latch','ws63_native_clock_latch_observed'),
            rx_uses_projection_trace=('resolve_receive','ws63_service_timing_project_rx'),
            rx_trace_uses_owned_workspace=('ws63_service_timing_project_rx','project_rx_owned'),
            rx_captures_actual_task_bracket=('project_rx_owned','ws63_native_llcp_task_clock_observed'),
            rx_converts_protocol_target_window=('project_rx_owned','audio_radio_task_project'))
    if rx_clock_budget:
        edges.update(task_clock_uses_bounded_latch=('task_clock_owned','ws63_native_clock_latch_observed'),
            rx_captures_actual_task_bracket=('project_rx_owned','ws63_native_llcp_task_clock_rx_budgeted'),
            rx_budget_uses_same_owner=('ws63_native_llcp_task_clock_rx_budgeted','task_clock_owned'),
            ordinary_clock_uses_same_owner=('ws63_native_llcp_task_clock_observed','task_clock_owned'),
            RX_same_request_continuation=('task_clock_owned','ws63_native_clock_continue'))
    if type(rx_controller) is not bool or rx_controller and (not rx_clock_trace or rx_clock_budget):raise ValueError('typed RX Controller source requires its trace')
    if type(rx_retention_entry) is not bool or rx_retention_entry and not rx_controller:
        raise ValueError('separate RX retention entry requires RX-only clock source')
    if rx_controller:
        getter='ws63_native_llcp_rx_controller_clock' if rx_retention_entry else 'ws63_native_llcp_controller_clock'
        edges['rx_captures_actual_task_bracket']=('project_rx_owned',getter)
    tx_sdu_map=service_tx_submit_link(disassembly,edges['channel_preserves_source_origin'][1],body_transport=body_transport,body_periodic=body_periodic,symbols=symbols,media_update=media_update and body_periodic,direct_shape=direct_shape,prepared_view=prepared_view,prepared_plan=prepared_plan)
    if source_timer:
        edges['deadline_cancels_native_timer']=('deadline_stop_locked','uapi_timer_stop')
        edges['deadline_cancel_reaches_stop_helper']=('ws63_native_deadline_cancel','deadline_stop_locked')
    owner_edges,owner_sites=pcm_owner_calls(disassembly,symbols or '',edges)
    checks={}
    for label,(caller,callee) in edges.items():
        # GCC already splits the baseline report into report.part.N. Accept
        # only named source clones for these new edges, never arbitrary callers.
        if label=='channel_preserves_source_origin':
            checks[label]=tx_sdu_map['pass_']
        elif label in owner_edges:
            checks[label]=label in owner_sites
        elif label.startswith(('cold_','pending_','hold_')):
            checks[label]=cold_control_call_witness(disassembly,caller,callee)
        else:
            found=re.search(r'^[0-9a-f]+ <'+re.escape(caller)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
            checks[label]=bool(found and '<'+callee+'>' in found.group(1))
    wrapper=re.search(r'^[0-9a-f]+ <__wrap_create_thread>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    checks['retirement_routes_owned_sdu']=cold_control_call_witness(disassembly,'tx_completions','ws63_service_tx_collected')
    checks['stop_waits_sdu_metadata']=cold_control_call_witness(disassembly,'tx_drain_finish','ws63_service_tx_quiet')
    checks['pcm_stack_8192']=bool(wrapper and re.search(r'lui\s+a3,0x2',wrapper.group(1)))
    if not all(checks.values()): raise RuntimeError('Public PCM call-site audit failed: '+repr(checks))
    return {'scope':'boot/public API call edges only; no RF, security or PCM acceptance','checks':checks,
            'owner_sites':owner_sites,'tx_sdu_map':tx_sdu_map}


def media_loss_link_audit(disassembly):
    # Multiple objects have static received/fault symbols. Select their actual
    # unique call bodies, not the first same-named function in the ELF.
    bodies=re.findall(r'^([0-9a-f]+) <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    rx=[(a,n,c) for a,n,c in bodies if '<audio_media_loss_probe_drop>' in c]
    faults=[(a,n,c) for a,n,c in bodies if '<audio_media_loss_probe_report>' in c]
    if len(rx)!=1 or len(faults)!=1:raise RuntimeError('Ambiguous media loss call-site owners')
    code=rx[0][2]
    instructions=[(int(a,16),op,args.strip()) for a,op,args in re.findall(
        r'^\s*([0-9a-f]+):\s+[0-9a-f]+\s+(\S+)\s*(.*)$',code,re.M)]
    def call(name):
        found=[i for i,(_,op,args) in enumerate(instructions) if op in ('jal','jal16','j') and '<'+name+'>' in args]
        if len(found)!=1:raise RuntimeError('Missing or ambiguous media loss edge:'+name)
        return found[0]
    drop=call('audio_media_loss_probe_drop');ingress=call('audio_backend_receive')
    arm=call('audio_media_loss_probe_accepted');by_address={a:i for i,(a,_,_) in enumerate(instructions)}
    def target(i,op,prefix=''):
        if i>=len(instructions) or instructions[i][1]!=op:return None
        m=re.fullmatch(re.escape(prefix)+r'([0-9a-f]+) <[^>]+>',instructions[i][2])
        return by_address.get(int(m[1],16)) if m else None
    # GCC lays the drop block AFTER ingress and branches backward on allow.
    # Text order is not execution order. Require the actual branch destinations:
    # STREAMING enters drop, zero returns to ingress, nonzero goes to popret.
    allowed=target(drop+1,'beqz','a0,');rejected=target(drop+2,'j')
    streaming=[target(i,'beqi','a0,4,') for i in range(ingress)]
    plain={'lw','mv','lbu','lhu','addi'}
    checks={'streaming_enters_drop_block':any(t is not None and ingress<t<=drop and
                all(op in plain or '<uapi_tcxo_get_us>' in args for _,op,args in instructions[t:drop]) for t in streaming),
            'allowed_ingress_after_drop':allowed is not None and allowed<=ingress and
                all(op in plain for _,op,_ in instructions[allowed:ingress]),
            'rejected_drop_returns_without_ingress':rejected is not None and instructions[rejected][1]=='popret',
            'arm_after_public_ingress':ingress<arm,
            'fault_reports_fixture':len(faults)==1}
    if not all(checks.values()):raise RuntimeError('Media loss fixture call order:'+repr(checks))
    return {'scope':'test-only Host drop placement; not hardware recovery acceptance','checks':checks,
            'receive_function':rx[0][:2],'fault_function':faults[0][:2]}


def rx_status_image_contract(image, *, pcm_session, service_channel):
    """Common report code can survive GC without an active PCM endpoint.

    Empty ISO uses the shared service owner, whose retired media branch keeps
    the report reachable in the image. Runtime media_enabled still gates it.
    A linked string grants no PCM observation; selected PCM must retain it.
    """
    if not isinstance(image,bytes) or type(pcm_session) is not bool or type(service_channel) is not bool:
        raise ValueError('image bytes and explicit boolean selections required')
    linked=b'RX_STATUS version=1 result=' in image
    if pcm_session and (not service_channel or not linked):
        raise ValueError('selected PCM requires the service owner and native RX report')
    if linked and not service_channel:
        raise ValueError('native RX report outside the shared service owner')
    return dict(report_linked=linked,pcm_observation_version=int(pcm_session))


def validate_vendor_install(parser, args):
    """Only the frozen authenticated pair may consume the private plan."""
    # Check before inferred flags and defaults can turn a different campaign into
    # the same apparent profile. New experimental switches opt out by default.
    profile = dict(control_node=2, service_db=True, service_properties=True,
        service_config=True, service_channel=True, pcm_session=True, startup_policy='ready-gate',
        iob_open_lead_events=20, parent_timeout_ms=5000, device_discovery=True,
        peer_discovery=True, device_server=True, device_server_peer='eeef339b8d5c',
        device_server_address='026300000309', query_responder=True, query_responder_passive_mtu=True,
        query_source_config=True, query_peer_source=True, query_native_parent=True,
        query_native_auth=True, query_native_open=True, pcm_secure=True,
        query_vendor_context=True, query_vendor_install=True)
    if args.query_peer_control:
        profile['query_peer_control'] = True
        if args.query_media:
            profile['query_media'] = True
            if getattr(args,'vendor_child_map',False):
                profile['vendor_child_map'] = True
                if getattr(args,'vendor_rx_base',False):
                    profile['vendor_rx_base'] = True
                    if getattr(args,'vendor_tx_pd',False):
                        profile['vendor_tx_pd'] = True
                        if getattr(args,'vendor_b2_map',False):
                            profile['vendor_b2_map'] = True
                            if getattr(args,'vendor_install_check',False):
                                profile['vendor_install_check'] = True
                                if getattr(args,'vendor_link_check',False):
                                    profile['vendor_link_check'] = True
                                    if getattr(args,'vendor_iv_last',False):
                                        profile['vendor_iv_last'] = True
                                        if getattr(args,'vendor_tx_retire',False):
                                            profile['vendor_tx_retire'] = True
                                            if getattr(args,'vendor_rxpd_window',False):
                                                profile['vendor_rxpd_window'] = True
                                                if getattr(args,'vendor_ac1',False):
                                                    profile['vendor_ac1'] = True
                                                elif getattr(args,'vendor_ac2',False):
                                                    profile['vendor_ac2'] = True
    if profile.get('vendor_ac1') and getattr(args, 'vendor_parent_iv', False):
        profile['vendor_parent_iv'] = True
    if (profile.get('vendor_ac1') or profile.get('vendor_ac2')) and getattr(args, 'vendor_ccm_selector', False):
        profile['vendor_ccm_selector'] = True
        if profile.get('vendor_ac2') and getattr(args, 'vendor_rx_guard', False):
            profile['vendor_rx_guard'] = True
            if getattr(args, 'vendor_receipt', False):
                profile['vendor_receipt'] = True
            elif getattr(args, 'vendor_bmic_input', False):
                profile['vendor_bmic_input'] = True
                if getattr(args, 'query_restart', False):
                    profile['query_restart'] = True
                    if getattr(args, 'vendor_turn', False):
                        profile['vendor_turn'] = True
                        if getattr(args, 'pcm_retired_output_pacing', False):
                            profile['pcm_retired_output_pacing'] = True
                            if getattr(args, 'vendor_ft2_p0', False):
                                profile['vendor_ft2_p0'] = True
                elif getattr(args, 'vendor_flush_first', False):
                    profile['vendor_flush_first'] = True
                    # One bounded encrypted 309 T profile. This cannot enable
                    # the isolation arm for OPEN-only, other peers or restart.
                    if getattr(args, 'sle_only_boot', False):
                        profile['sle_only_boot'] = True
    if profile.get('vendor_ac1') and getattr(args, 'parent_protection_probe', False):
        profile['parent_protection_probe'] = True
    mismatches = ['--' + key.replace('_', '-') for key, value in vars(args).items()
                  if key not in ('name', 'artifact_root') and value != profile.get(key, parser.get_default(key))]
    if mismatches:
        parser.error('--query-vendor-install requires the frozen 309 T / FangGe G authenticated '
                     '320B/10ms query. Check ' + ', '.join(mismatches))


def main():
    p=argparse.ArgumentParser(); p.add_argument('name')
    p.add_argument('--artifact-root',type=Path,help='new build directories under repository artifacts/ws63-audio or a /tmp child; source/ABI owner stays this repository; persist temporary outputs before ending the experiment')
    p.add_argument('--repair-probe',action='store_true',help='diagnostic r40-derived native RX test, NOT formal PCM')
    p.add_argument('--resource-audit',action='store_true',help='with --repair-probe: task-context Controller/heap resource snapshots')
    p.add_argument('--native-config-audit',action='store_true',help='with --repair-probe: pre-scheduler native field experiment, not normal ISO')
    p.add_argument('--native-timing-profile',choices=('baseline','offset23'),default='baseline',help='native diagnostic timing only, no PCM payload claim')
    p.add_argument('--control-node',type=int,choices=(1,2),help='M0 normal SLE/SSAP control exercise; no PCM capability claim')
    p.add_argument('--sle-only-boot',action='store_true',help='control-node isolation: omit Wi-Fi Host and Radar boot tasks, retain shared address and clock setup')
    p.add_argument('--iob-establish',action='store_true',help='with --control-node: normal IOB lifecycle, empty frames, no PCM claim')
    p.add_argument('--iob-parent-loss',action='store_true',help='with --iob-establish: drop the parent while IOB is active')
    p.add_argument('--require-map-transaction',action='store_true',help='with --control-node: require an observed completed native map transaction; does not trigger one')
    p.add_argument('--map-update',action='store_true',help='with --control-node: submit native Host classification and require actual completion/map transaction')
    p.add_argument("--live-map-update",action="store_true",help="with --iob-establish: classify while IOB is running, validate persistent event map")
    p.add_argument('--pcm-pdu',action='store_true',help='with --iob-establish:80 raw320B PCM ramp PDUs through bounded native TX/task RX; not service acceptance')
    p.add_argument('--service-db',action='store_true',help='explicit standard method/event registration and remote discovery fixture; not full audio service')
    p.add_argument('--service-config',action='store_true',help='with --service-properties: pre-channel method configuration/readback; partial MCP identity only, not ISO acceptance')
    p.add_argument('--service-channel',action='store_true',help='with --service-config: one-end initiated configured native OPEN/RELEASE; excludes diagnostic IOB/PCM exercise')
    p.add_argument('--iob-parameters',action='store_true',help='with --service-channel: OPEN and independently owned runtime label exchange; no native update/AUTO claim')
    p.add_argument('--iob-update-empty',action='store_true',help='default-OFF empty ISO only: real normal0x25/26 phase+125us/return installation; no PCM/AUTO capability')
    p.add_argument('--iob-media-update',action='store_true',help='isolated running timed PCM: two normal phase-only updates, old-prefix retirement and continuous epochs; not full parameters/AUTO')
    p.add_argument('--iob-runtime-exercise',action='store_true',help='default-OFF two-stream G runtime label request/take during PCM; current geometry only, not ISO update/AUTO')
    p.add_argument('--iob-retired-trace',action='store_true',help='default-OFF fixed raw parameter/terminal trace, printed only after cold retirement; requires parameters and cold-control')
    p.add_argument('--iob-parameter-timing',action='store_true',help='default-OFF bounded packet/scope/validation wall timing; requires runtime exercise and cold-control retirement reporting')
    p.add_argument('--pcm-zero-trace',action='store_true',help='default-OFF bounded per-zero decision/custody and source TX outcome metadata, retired task output only')
    p.add_argument('--pcm-default-zero-trace',action='store_true',help='isolated default plaintext320B/10ms/60ms single3000ms zero witnesses; no protocol target or TX-window proof')
    p.add_argument('--pcm-rx-entry',action='store_true',help='default-OFF bounded raw RX admission at owning Host entry before bulk control; requires same-entry evidence, preserves targets and guards')
    p.add_argument('--pcm-rx-admission-trace',action='store_true',help='default-OFF same-entry enqueue/dequeue/time-projection witnesses in bounded admission failure records; not RF timestamps')
    p.add_argument('--iob-diagnostic-phase-ms',type=int,choices=(250,500,750),help='isolated active runtime request delay after warm-up, normal OPEN unchanged; default500, explicit policy evidence retired')
    p.add_argument('--pcm-20ms-experiment',action='store_true',help='explicit unvalidated640B/20ms radio candidate; retains320B row, requires PCM session')
    p.add_argument('--pcm-source-5ms-lead',action='store_true',help='explicit20ms only: prepare source5ms before predicted producer; default half-period remains')
    p.add_argument('--pcm-playout-tracking',action='store_true',help='explicit receiver-local bounded phase follower experiment; not calibrated E2E or new radio capability')
    p.add_argument('--pcm-receive-cache-ms',type=int,choices=(60,40,30,20),help='isolated unvalidated cache profile through normal SSAP; requires timed restart, receive budget and retired trace; default60 unchanged')
    p.add_argument('--pcm-receive-budget',action='store_true',help='isolated completion-based receive cache and absolute protocol-projection playout; no physical clock proof')
    p.add_argument('--pcm-late-complete',action='store_true',help='default-OFF v3 complete-late content retention within the current absolute playout budget; not protocol/E2E success')
    p.add_argument('--pcm-tx-only-flush',action='store_true',help='default-OFF task TX/control-only source drain, with normal session/security refresh; no rejection retry or RX/sink deadline change')
    p.add_argument('--pcm-late-response-us',type=int,help='explicit receiver response reserve1..100000us; engineering declaration, not WCET')
    p.add_argument('--pcm-late-clock-error-us',type=int,help='explicit conditional clock reserve0..100000us; zero is an unverified local model, not physical calibration')
    p.add_argument('--pcm-secure',action='store_true',help='experimental320B/10ms encrypted PCM after normal parent authentication; no recovery/reuse yet')
    p.add_argument('--pcm-gfsk2m',action='store_true',help='two WS63 peers, protected 320B/10ms opaque GFSK2M control only, no vendor LLCP or AUTO')
    p.add_argument('--pcm-gfsk2m-ac1',action='store_true',help='paired GFSK2M only, cold AC1 responder, verify negotiated AC1/HA1 on both WS63 peers')
    p.add_argument('--pcm-gfsk2m-stop-journal',action='store_true',help='AC1 node 2 only, defer incoming STOP wire logs to parent retirement')
    p.add_argument('--pcm-psk4m',action='store_true',help='isolated320B/10ms encrypted frame2/4MHz/MCS10/pilot16 candidate; not validated capability or AUTO')
    p.add_argument('--pcm-1440-pool',action='store_true',help='explicit1440B fixed storage with existing320B PSK4M session; no expanded capability')
    p.add_argument('--pcm-1440-session',action='store_true',help='isolated48k24 mono10ms/1440B encrypted PSK4M single-SDU candidate; not stereo5ms or AUTO')
    margins=p.add_mutually_exclusive_group()
    margins.add_argument('--pcm-1440-wide-event',action='store_true',help='retained V7 diagnostic:17/17 slots; requires1440B session, no supported/AUTO claim')
    margins.add_argument('--pcm-1440-event-margin',choices=('first','second'),help='diagnostic17/13 or13/17, both30-slot total; not a supported/AUTO profile')
    margins.add_argument('--pcm-1440-first-margin-ticks',type=int,choices=(1,2,3),help='isolated first-direction sweep:1..3 extra125us ticks, second unchanged; not supported/AUTO')
    p.add_argument('--pcm-source-budget',action='store_true',help='conditional service experiment: derive local source phase from collection/RX deadlines and declared Host job budget; no verified bound or AUTO claim')
    p.add_argument('--pcm-source-jobs',action='store_true',help='observe every source attempt on its actual executing Host post; bounded diagnostics, no bound or admission proof')
    p.add_argument('--pcm-post-phases',action='store_true',help='isolated same-post submit/flush boundaries and frozen failure correlation; extra bounded clock reads, no scheduling change')
    p.add_argument('--pcm-crypto-identity-cache',action='store_true',help='isolated constructor-validated identity cache; every live auth/cipher/native check remains, no key or result caching')
    p.add_argument('--pcm-control-due',action='store_true',help='isolated guarded held-RX checkpoints after LLCP and parent-auth phases; no deadline/rearm/source change')
    p.add_argument('--pcm-response-priority',action='store_true',help='isolated creation-time Host2/relay3 response experiment; requires secure control checkpoints and scheduler trace; default remains11/25, no latency guarantee')
    p.add_argument('--pcm-due-guard-trace',action='store_true',help='isolated six owning-Host due-guard boundaries; no deadline or safety policy change')
    p.add_argument('--pcm-host-stages',action='store_true',help='isolated owning-Host phase at actual R1 failures; one clock per boundary, no scheduling/deadline change')
    p.add_argument('--pcm-host-history',action='store_true',help='bounded same-post stage history from existing clock reads; no scheduling/deadline change')
    p.add_argument('--pcm-r1-failures',action='store_true',help='bounded timing-failure metadata plus atomic timer/current-Host snapshots after the prefix; no relaxed RX deadline')
    p.add_argument('--pcm-relay-budget',action='store_true',help='measure notify/wait handoff and actual kernel priorities; requires R1 failure snapshots, no priority or deadline change')
    p.add_argument('--pcm-kernel-context',action='store_true',help='isolated pinned-kernel task/expiry-head snapshots at deadline IRQ; requires relay audit, no callback argument dereference')
    p.add_argument('--pcm-schedule-trace',action='store_true',help='isolated empty-slot-only task-switch ring and frozen R1 timelines; requires checked kernel context, no priority change')
    p.add_argument('--pcm-due-service',action='store_true',help='one bounded normal-channel RX due pass; requires relay audit, defaults to retained tail comparison')
    p.add_argument('--pcm-due-service-stage',choices=('tail','entry'),help='with --pcm-due-service: process held due RX at Host entry before bulk control polls, or retained tail comparison')
    p.add_argument('--pcm-due-priority',action='store_true',help='entry candidate: same native lifecycle, zero new-RX drain, then held due RX before ordinary work')
    p.add_argument('--pcm-channel-due',action='store_true',help='isolated guarded held-RX checkpoints before/after normal native batch; unchanged delivery/playout deadlines')
    p.add_argument('--pcm-rx-task-dispatch',action='store_true',help='isolated owner-task dispatch of admitted public RX using normal session/security/STOP gates; no TX/sink work or deadline change')
    p.add_argument('--pcm-due-after-source',action='store_true',help='isolated held-priority candidate: a second bounded due pass after source/flush, then refresh the absolute wake; no source retry or relaxed deadline')
    p.add_argument('--pcm-due-before-source',action='store_true',help='isolated bounded due pass after regular Host work and before producer/control-clock work; same guarded worker, no rearm or source retry')
    p.add_argument('--pcm-submit-drain',action='store_true',help='isolated submission wake consumption after atomic empty-queue check; notified relay skips stale event bits, preserves periodic fallback and other reasons')
    p.add_argument('--pcm-clock-deadline',action='store_true',help='isolated TX clock continuation: same pending request within original1000us span; 4096 status-poll safety cap plus one post-ready read, requires owned capture; no SDU retry or radio-target change')
    p.add_argument('--pcm-controller-clock-capture',action='store_true',help='isolated pinned gle_isr native-clock/TCXO copies and paired Host observation; no new radio request, selection or RX/sink policy change; excludes clock-deadline')
    p.add_argument('--pcm-controller-clock-use',action='store_true',help='explicit provider v1: use pinned native clock copies for TX/RX projection; requires capture, fails closed with no Host-latch fallback; initial origin/guard unchanged')
    p.add_argument('--pcm-clock-failure-capture',action='store_true',help='isolated owned first4 clock failures: existing latch-register values/poll count/phase; extra TCXO read on early failure, no extra latch MMIO, retry or relaxed budget')
    p.add_argument('--parent-fresh-pair',action='store_true',help='secure test only: normal SDK unpair of the designated peer before connect; may persist its key removal; require fresh auth0 entry')
    p.add_argument('--parent-auth-after-pcm',action='store_true',help='explicit normal SDK pairing AFTER plaintext PCM release; parent only, not encrypted ISO; no recovery/reuse')
    p.add_argument('--pcm-session',action='store_true',help='with --service-channel: explicit plaintext public PCM source/sink and lifecycle, short experiment only')
    p.add_argument('--iob-open-lead-events',type=int,choices=(20,40),help='IOB OPEN future parent events;20 is comparison only,default40')
    p.add_argument('--startup-policy',choices=('legacy-delay','ready-gate'),default='legacy-delay',help='PCM boot prerequisite experiment; default retains3s delay')
    p.add_argument('--initial-parent-interval-us',type=int,choices=(10000,20000),help='PCM-only: establish this parent interval, then normally update to the10ms PCM baseline; not640B support')
    p.add_argument('--parent-timeout-ms',type=int,choices=(2000,5000),help='explicit initial public parent timeout;2000ms is experimental, default5000ms')
    p.add_argument('--pcm-duration-ms',type=int,help='explicit single-stream duration1000..86400000ms, multiple of10; excludes failure/stop/restart/fragment fixtures')
    p.add_argument('--pcm-media-loss-node',type=int,choices=(1,2),help='test-only: one1500ms Host media drop after20 admitted frames on selected node; requires recovery, excludes other injections')
    p.add_argument('--pcm-recovery',action='store_true',help='enable guarded post-fault connection/session recovery candidate; not recovery acceptance')
    p.add_argument('--pcm-stop-node',type=int,choices=(1,2),help='test-only: node requests stop from its 40th formal PCM RX callback; excludes automatic restart')
    p.add_argument('--pcm-fail-node',type=int,choices=(1,2),help='test-only: fail one connected attempt on this node after a successful acquisition')
    p.add_argument('--pcm-fail-after',type=int,choices=range(7),help='with --pcm-fail-node:0 connected cache,1 SSAP,2 catalog,3 properties,4 LLCP,5 service,6 channel')
    p.add_argument('--pcm-period-switch',action='store_true',help='with --pcm-reconfigure: experimental10/20/10ms normal configuration on one parent; not hardware acceptance')
    p.add_argument('--pcm-reconfigure',action='store_true',help='two same-format10ms streams separated by normal READY CONFIGURE and passive parent retention; experimental')
    p.add_argument('--pcm-restart',action='store_true',help='with --pcm-session: two 1s streams separated by real STOP/START, no intermediate reset')
    p.add_argument('--pcm-normal-stop',action='store_true',help='explicit retained secure BODY MEDIA normal STOP: both endpoints use existing bounded DRAIN; excludes local CANCEL and injected faults')
    p.add_argument('--pcm-relay-ready-priority',action='store_true',help='isolated normal-STOP IRQ baseline: existing producer10,unchanged Host11/native priorities;creation guards,not response-time proof')
    p.add_argument('--pcm-stop-cancel',action='store_true',help='explicit normal restart exercise: local initiating endpoint uses public CANCEL; peer STOP keeps DRAIN, no protocol field or recovery override')
    p.add_argument('--pcm-stop-sink-node',type=int,choices=(1,2),help='controlled negative: delay the first nonmissing DRAIN tail consumer once per stream on this node, no policy/limit change')
    p.add_argument('--pcm-stop-sink-delay-us',type=int,help='with --pcm-stop-sink-node:101000..500000 in whole milliseconds; default120000; actual return time is measured')
    p.add_argument('--pcm-timed-restart',action='store_true',help='version1: explicit secure service-timing restart with per-stream STOP observations; normal protocol, no recovery/reconfiguration support')
    p.add_argument('--pcm-auth-budget',action='store_true',help='secure PCM only: bounded AUTH IRQ envelope/stage observations, no safety or deadline changes')
    p.add_argument('--pcm-core-scan',action='store_true',help='isolated comparison: scan up to4 idle slot states per lock; original per-slot work and callback fences remain')
    p.add_argument('--pcm-start-hold-node',type=int,choices=(1,2),help='controlled test: defer real START completion on one application node after verified protocol readiness')
    p.add_argument('--pcm-start-hold-us',type=int,help='controlled completion hold1..50000us; default25000, requires --pcm-start-hold-node')
    p.add_argument('--pcm-pending-start-rx',action='store_true',help='isolated exact-generation held-RX wake during accepted START; application callbacks still require normal completion')
    p.add_argument('--pcm-cold-control',action='store_true',help='explicit timed-restart comparison: bounded task control journal, emit only after actual media release; no deadline/radio change')
    p.add_argument('--pcm-baseline-journal',action='store_true',help='plain320B two-start comparison: reuse bounded control journal after normal parent retirement; default OFF')
    p.add_argument('--device-server',action='store_true',help='single known-peer control-node2 standard advertiser -> real parent/capability query; no wildcard pairing or PCM')
    p.add_argument('--query-responder-passive-mtu',action='store_true',help='wait for the selected client to initiate the channel information exchange')
    p.add_argument('--query-source-config',action='store_true',help='enable authenticated pre-channel methods for the local PCM source')
    p.add_argument('--query-peer-source',action='store_true',help='read the authenticated peer media source after AP1 configuration')
    p.add_argument('--query-native-parent',action='store_true',help='observe the live Controller parent after both PCM APs are configured')
    p.add_argument('--query-native-auth',action='store_true',help='arm the existing native crypto owner before the known peer starts normal pairing')
    p.add_argument('--query-native-open',action='store_true',help='bind the real IOB channel after authenticated duplex CONFIGURE; control-only')
    p.add_argument('--query-vendor-context',action='store_true',help='accept single-member bmic B0/B2 for the armed known peer as 309 T; control context only')
    p.add_argument('--query-vendor-install',action='store_true',help='opt in to native empty ISO installation for the frozen protected 309 T / FangGe G --query-vendor-context only')
    p.add_argument('--query-peer-control',action='store_true',
                   help='discover and bind reciprocal control on --query-vendor-install only, no PCM by default')
    p.add_argument('--vendor-child-map',action='store_true',
                   help='isolated FangGe G / 309 T media candidate using the 2 MHz centre intersection')
    p.add_argument('--vendor-tx-pd',action='store_true',
                   help='capture first four owned TXPD selections on the isolated --vendor-rx-base follower')
    p.add_argument('--vendor-b2-map',action='store_true',
                   help='isolate the B2 child centre policy on the protected FangGe --vendor-tx-pd follower')
    p.add_argument('--vendor-install-check',action='store_true',
                   help='check owned child installation locally on the isolated --vendor-b2-map follower')
    p.add_argument('--vendor-link-check',action='store_true',
                   help='observe both local SED selectors on the isolated --vendor-install-check follower')
    p.add_argument('--vendor-tx-retire',action='store_true',
                   help='observe owned T retirements against the original flush clock on the IV_LAST follower')
    p.add_argument('--vendor-rxpd-window',action='store_true',
                   help='observe RXPD words at the first nonzero length on the TX_RETIRE follower')
    p.add_argument('--vendor-ac1',action='store_true',
                   help='one cold protected AC1 negotiation diagnostic on the RX_EDGE 309 follower')
    p.add_argument('--vendor-ac2',action='store_true',
                   help='observe normal protected AC2/HA2 negotiation on the CCM v2 309 follower')
    p.add_argument('--vendor-ccm-selector',action='store_true',
                   help='sample masked parent and child protection on the protected follower')
    p.add_argument('--vendor-receipt',action='store_true',
                   help='single retired synthetic TX comparison, restricted to the AC2 RX guard')
    p.add_argument('--vendor-bmic-input',action='store_true',
                   help='single protected FangGe bmic G and 309 T member, fixed setter ABI, synthetic PCM only')
    p.add_argument('--vendor-flush-first',action='store_true',
                   help='retain the first native flush clock during each protected bmic TX lease')
    p.add_argument('--query-restart',action='store_true',
                   help='one retained member, two 300-frame windows on the protected 309 follower')
    p.add_argument('--vendor-turn',action='store_true',
                   help='observe RX/end and first TX flush on the retained protected 309 follower only')
    p.add_argument('--vendor-ft2-p0',action='store_true',
                   help='protected TURN follower only: FT2 2 MHz MCS6 pilot 4:1, one opportunity and flush period 1')
    p.add_argument('--vendor-rx-guard',action='store_true',
                   help='observe public T gate fields around retained native RX edges on protected AC2')
    p.add_argument('--parent-protection-probe',action='store_true',
                   help='309 T cold parent only, terminal after CM disconnect, no service or media admission')
    p.add_argument('--vendor-parent-iv',action='store_true',
                   help='FangGe lab only: one synthetic 309 T member with the installed parent IV. '
                        'Shared nonce space, never for real data or production')
    p.add_argument('--vendor-iv-last',action='store_true',
                   help='compare enable/key/vector order on the unpublished protected --vendor-link-check child')
    p.add_argument('--vendor-rx-base',action='store_true',
                   help='sample the RX base twice at existing stamps on the isolated --vendor-child-map follower')
    p.add_argument('--query-media',action='store_true',
                   help='attach the secure 309 T PCM follower only on --query-peer-control (320B/10ms, nominal 3s)')
    p.add_argument('--vendor-b0-tx-length', action='store_true',
                   help='isolated authenticated reverse query: correct the B0 length at the existing EM copy, without enabling B0 publication')
    p.add_argument('--vendor-b0-probe', action='store_true',
                   help='send a single protected stock B0 in the reverse FangGe query, with standard OPEN and media disarmed')
    p.add_argument('--vendor-b2-probe', action='store_true',
                   help='after the native B0 ACK and lease retirement, observe one long B2 using the live parent map')
    p.add_argument('--query-responder',action='store_true',help='serve a single known client without reciprocal service discovery')
    p.add_argument('--device-server-peer',metavar='12HEX',
                   help='known public peer for --device-server, six bytes in SLE SDK array order')
    p.add_argument('--device-server-address',metavar='12HEX',
                   help='local address of the isolated known-peer test server, six bytes in SLE SDK array order')
    p.add_argument('--device-connect',action='store_true',help='single boot control-node1 client: standard candidate discovery -> actual connection -> real peer capabilities; no PCM configuration or safe reopen claim')
    p.add_argument('--device-discovery',action='store_true',help='radio-only standard discovery campaign; requires baseline service database/Host owner; no connection, pairing or PCM')
    p.add_argument('--peer-discovery',action='store_true',help='bound real SSAP dynamic AP/group/capability read campaign; fixed peer connection, no configure/open/PCM')
    p.add_argument('--peer-session',action='store_true',help='formal baseline PCM with actual selected peer APs, source-media identity and configured AP readback; fixed peer connection')
    p.add_argument('--hci-fragment-probe',action='store_true',help='diagnostic only: retain one native Host fragment after PCM release and observe its teardown; NOT RF/PCM acceptance')
    p.add_argument('--service-properties',action='store_true',help='with --service-db: PCM property discovery/read; not configuration acceptance')
    p.add_argument('--pcm-prefill',action='store_true',help='with --pcm-pdu:20ms local TX prebuffer and bounded credit retry')
    p.add_argument('--pcm-source-stall',action='store_true',help='with --pcm-pdu: skip source generation in one10ms interval; test-only')
    p.add_argument('--pcm-gpio-trace',action='store_true',help='explicit single3s baseline: sparse task GPIO08 generation/consume markers and fixed identity ledger')
    p.add_argument('--pcm-layout-capture',action='store_true',help='secure test only: one bounded raw TX/RX PCM buffer sample per boot, emitted after retirement')
    p.add_argument('--pcm-tx-prefix-marker',action='store_true',help='isolated fresh secure aligned envelope: seed/retire/restore owned four-byte prefixes once per boot; not a standard head')
    p.add_argument('--pcm-tx-envelope',action='store_true',help='secure <=640B layout test: bounded first-TX owned block/PD and post-original-START SED; no header injection')
    p.add_argument('--pcm-rx-envelope',action='store_true',help='paired envelope diagnostic: first checked RXPD and redacted SED before free, reusing the existing RX PCM capture')
    p.add_argument('--pcm-tx-align4',action='store_true',help='secure layout experiment: align owned TX storage forward to4 bytes, restore allocator metadata after retirement')
    p.add_argument('--pcm-tx-unaligned-probe',action='store_true',help='isolated secure envelope counterexample ONLY: bypass default owned align4; not a supported PCM storage policy')
    p.add_argument('--pcm-tx-checked-copy',action='store_true',help='isolated secure1440B or retained BODY: original memcpy_s backend; unchanged IRQ ownership/deadlines')
    p.add_argument('--pcm-rx-checked-copy',action='store_true',help='isolated retained BODY: reuse original synchronous checked EM RX copy, unchanged ownership/deadlines')
    p.add_argument('--pcm-ready-project',action='store_true',help='isolated retained BODY: complete actual standard SDU copy before live projection; unchanged r1/dispatch cutoff')
    p.add_argument('--pcm-input-single-lock',action='store_true',help='isolated BODY/MEDIA: freeze single-PDU input under the existing final native owner lock; no early restore/relock')
    p.add_argument('--pcm-tx-irq-cost',action='store_true',help='isolated retained BODY accepted-prefix IRQ residency; pinned weak kernel hooks, no media policy change')
    p.add_argument('--pcm-runtime-irq-totals',action='store_true',help='isolated watchdog comparison: cumulative kernel handler residency for AP1, no media policy change')
    p.add_argument('--pcm-host-wall',action='store_true',help='observe the first 192 Host posts after a source job, using existing stages and IRQ clocks')
    p.add_argument('--pcm-tx-cutoff-trace',action='store_true',help='archive both stopped BODY windows and the first observed late pre-copy point')
    p.add_argument('--pcm-tx-native-frontier',action='store_true',help='isolated MEDIA or secure pre-TX BODY diagnostic: existing last native TX attempt clocks across IRQ exclusion; no policy change')
    p.add_argument('--pcm-service-timing',action='store_true',help='isolated conditional A8ms/R6ms complete-SDU group collection and task r1 delivery; no calibrated clock/AUTO claim')
    p.add_argument('--pcm-body-periodic',action='store_true',help='isolated320B periodic BODY: implies timed/source-budget/source-jobs/receive-budget; no RF or hardware acceptance claim')
    p.add_argument('--pcm-body-host-budget-us',type=int,help='explicit unverified RF-end to owned-complete-SDU model budget1000..4000us in125us steps; solver derives standard OPEN A/R, not a local r1 offset')
    p.add_argument('--pcm-pre-tx-ingress',action='store_true',help='isolated BODY: original bounded native RX ingress before public TX drain, no app dispatch; preserves post-TX service and all deadlines')
    p.add_argument('--pcm-rx-after-llcp',action='store_true',help='timed BODY: take one matching native RX head after LLCP through the original ingress, no application dispatch')
    p.add_argument('--pcm-post-tx-cost',action='store_true',help='first4 marked source post-TX IRQ/task observation using existing collector, no media outcome change')
    p.add_argument('--pcm-source-handoff',action='store_true',help='isolated retained BODY: after source/flush/rearm return existing Host slot and resume controls on its next event; no new task/queue/timer')
    p.add_argument('--pcm-relay-source',action='store_true',help='retained BODY: existing relay produces pure PCM into the public fixed pool under the work-slot lease; v2 producer/Host total timing, same native/STOP/deadline owners')
    p.add_argument('--pcm-source-owner',action='store_true',help='default OFF: actual leased PCM generator on the original serialized relay; same public copying API, deadline and native owners; not concurrent scheduling proof')
    p.add_argument('--pcm-source-priority',action='store_true',help='isolated pre-TX BODY: one already-due absolute source poll/flush before bulk controls; same guarded producer, no second source call in that Host callback')
    p.add_argument('--pcm-host-continuation',action='store_true',help='isolated retained relay BODY: one already-notified urgent native Host tail per relay publication; scalar stale-event identity, no producer or ISR app work')
    p.add_argument('--pcm-body-control-service',action='store_true',help='isolated source-priority BODY: guarded already-held SDU delivery after LLCP and auth; no native ingress, source, new deadline or queue')
    p.add_argument('--pcm-body-task-service',action='store_true',help='isolated secure BODY task media service at Host entry and after TX; requires post-phase evidence, no deadline/queue/radio change')
    p.add_argument('--pcm-tx-block-start',action='store_true',help='default-OFF secure periodic BODY F=B storage comparison; same BODY/PCM/lengths, original node restored after safe retirement')
    p.add_argument('--pcm-body-transport',action='store_true',help='isolated baseline320B standard BODY over opaque native input; no RF header-owner/conformance claim')
    p.add_argument('--pcm-tx-pressure',action='store_true',help='BODY capture only: four readonly NO_CREDIT snapshots; output after actual retirement, no submit retry')
    p.add_argument('--pcm-wrong-key-role',type=int,choices=(0,1),help='negative secure test: flip one child-key bit at installation on G0 or T1 only; parent key unchanged')
    p.add_argument('--pcm-client-radio-role',choices=('G','T'),help='isolated retained BODY or native OPEN query: normal SDK announcer requests the opposite role and checks the actual bind')
    p.add_argument('--pcm-body-due-first',action='store_true',help='isolated retained relay BODY: serve already-due held SDUs before native ingress at Host entry using original full guards; no deadline/radio/queue change')
    p.add_argument('--pcm-body-media-update',action='store_true',help='isolated retained standard BODY: reuse normal phase-only MEDIA installer and accepted SDU axes; no full geometry/AUTO claim')
    p.add_argument('--pcm-body-psk4m',action='store_true',help='explicit secure320B periodic BODY on the existing PSK4M/MCS10 native association; normal OPEN derives airtime/A/R, not AUTO or RF qualification')
    p.add_argument('--pcm-tx-mcs',action='store_true',help='isolated PSK4M BODY: copy admitted SED modulation/coding into each owned TXPD before native queue publication')
    p.add_argument('--pcm-fault-live',action='store_true',help='once on task FAULT before logging: freeze existing native FIFO/TX/Host metadata for retired-only output; no policy change')
    p.add_argument('--native-event-source',action='store_true',help='first owned LATE: copy live ISR queue entry and existing native ISR clock bracket; retired-only output, no fresh radio clock')
    p.add_argument('--pcm-submit-o2',action='store_true',help='default-OFF pinned GCC O2 on three existing submit/collection functions; no section, algorithm, timing or resource changes')
    p.add_argument('--pcm-submit-sram',action='store_true',help='isolated selected complete-SDU submit/collection functions in existing SRAM section; requires existing prepare SRAM baseline')
    p.add_argument('--native-prepare-sram',action='store_true',help='isolated selected prepare functions in existing SDK SRAM boot-copy section; requires v2 period-cost comparison, no protocol/timing changes')
    p.add_argument('--native-period-cost',action='store_true',help='v2: five target START TCXO marks plus one after original EEQ push, bounded readback and retired output; not exact HW/RF time')
    p.add_argument('--native-period-irq-clock',action='store_true',help='copy existing native ISR clock at target install/push marks; no new radio/TCXO sample, not exact callback entry')
    p.add_argument('--native-acb-timeout',action='store_true',help='default-OFF first-attempt reason28 pre-cleanup register/env prefix; original native decision and cleanup retained, no halt or extra clock')
    p.add_argument('--pcm-irq-queue',action='store_true',help='default-OFF: bounded GLE head metadata paired with existing maximum outer IRQ stamps; no extra clock or dequeue,not per-callback time')
    p.add_argument('--pcm-irq-iob-span',action='store_true',help='observe one owned IOB START wrapper inside the existing maximum IRQ record')
    p.add_argument('--pcm-tx-reject-cost',action='store_true',help='isolated BODY MEDIA: same IRQ collector, bounded first16-attempt rejection coverage and switch-in task identity; no policy change')
    p.add_argument('--pcm-rx-clock-trace',action='store_true',help='RX-only failure-stage metadata on explicit PSK4M BODY; same256-poll clock, no retry or policy change')
    p.add_argument('--pcm-source-slack',action='store_true',help='default-OFF local source objective: maximize residual budget within the unchanged accepted collection/RX windows')
    p.add_argument('--pcm-source-trace-defer',action='store_true',help='default-OFF: move pure already-projected source diagnostics after native result metadata; no protocol or deadline change')
    p.add_argument('--pcm-idle-timeout',action='store_true',help='default-OFF: skip empty relay timeout posts only under an exact healthy future media timer lease')
    p.add_argument('--pcm-core-dispatch',action='store_true',help='default-OFF: record existing core TX dispatch clock in same-source fixed prefix; no new TCXO read')
    p.add_argument('--pcm-preclaim-trace',action='store_true',help='timestamp origin, security and update boundaries for the first four owned dispatches per stream')
    p.add_argument('--pcm-preclaim-irq',action='store_true',help='reuse the TX IRQ/task collector from the selected dispatch through origin lookup')
    p.add_argument('--pcm-source-timer',action='store_true',help='independent absolute source wake in the retained secure PCM profile')
    p.add_argument('--pcm-source-wake-once',action='store_true',help='retain an expired source target instead of repeatedly arming its native timer')
    p.add_argument('--pcm-source-prepare',action='store_true',help='prepare one current PCM ordinal in existing task scratch while a Host item holds custody')
    p.add_argument('--pcm-host-source-claim',action='store_true',help='allow the running Host to consume one prepared current PCM frame after normal receive service')
    p.add_argument('--pcm-host-source-early',action='store_true',help='try the same guarded Host claim immediately after root RX service')
    p.add_argument('--pcm-claim-before-root-rx',action='store_true',help='try the existing guarded prepared-source claim before root RX; keep the original retry')
    p.add_argument('--pcm-source-after-llcp',action='store_true',help='retry the same guarded prepared-source claim after LLCP and bounded RX')
    p.add_argument('--pcm-tx-reserve',action='store_true',
        help='reserve early PCM preparation in the live 4 MHz collection window, with guarded Host release')
    p.add_argument('--pcm-source-after-auth',action='store_true',
                   help='compare one same-job claim after confirmed parent authentication and before CHANNEL')
    p.add_argument('--pcm-system-nmi',action='store_true',
        help='30-second retained BODY only: capture raw system NMI, normal Idle feed and Host callback progress')
    p.add_argument('--pcm-channel-tail-rx',action='store_true',help='service due held PCM after regular channel work and before public core, preserving the original cutoffs')
    p.add_argument('--pcm-rx-wake-drain',action='store_true',help='default-OFF: acknowledge empty RX FIFO and coalesce wakes during Host ownership; source timer and bootstrap kept')
    p.add_argument('--pcm-rx-queued-wake-defer',action='store_true',
        help='retain ordinary wake reasons when the existing Host item has already been queued')
    p.add_argument('--pcm-relay-submit-defer',action='store_true',
        help='retain SUBMIT on its own pending relay reservation without writing a self-wake')
    p.add_argument('--pcm-host-deadline-defer',action='store_true',
        help='retain a Host-only timer wake on the queued/running Host item while keeping source wakes immediate')
    p.add_argument('--pcm-retired-output-pacing', action='store_true',
        help='delay the Host task between batches of normal retired BODY or protected TURN report lines')
    p.add_argument('--pcm-defer-source-arm',action='store_true',help='default-OFF prepared relay: defer redundant pre-flush next-wake selection to existing post-flush selector; full lifecycle poll preserved')
    p.add_argument('--pcm-publish-atomic',action='store_true',help='default-OFF exact320B PSK4M: one capacity/lease/native-publication IRQ transaction;400us finite measurement gate, not WCET')
    p.add_argument('--pcm-tx-controller-first',action='store_true',help='TX-only current valid Controller copy, ordinary copy miss falls back once to original Host clock; strict RX unchanged')
    p.add_argument('--pcm-tx-clock-fallback',action='store_true',help='on an owned T-side BODY TX task-clock timeout, read one strict current Controller copy; same receipt and deadlines')
    p.add_argument('--pcm-internal-handoff',action='store_true',help='separate internal mandatory control-resume wake from urgent external control; same Host anti-starvation and RX/sink gates')
    p.add_argument('--pcm-prepared-tx-first',action='store_true',help='guarded prepared-source order: fresh future RX/sink deadlines, same native pre/post RX and original control/security checks')
    p.add_argument('--pcm-rx-controller-clock',action='store_true',help='RX-only existing Controller copy; strict reference/age, no Host fallback, TX/source/guard remain ordinary')
    p.add_argument('--native-cancel-source',action='store_true',help='default-OFF bounded RAM-only native cancel enqueue identity; original ROM call and media policy retained')
    p.add_argument('--pcm-rx-last-good',action='store_true',help='default-OFF strict RX: preserve an already-valid same-reference sample after SPAN alone; bounded continuity and all original age/owner checks')
    p.add_argument('--pcm-rx-clock-budget',action='store_true',help='explicit RX-only same pending request continuation within existing1000us sample bracket,4096 status polls plus final read; no TX/source/guard extension or SDU retry')
    a=p.parse_args()
    if a.pcm_gfsk2m_stop_journal and (not a.pcm_gfsk2m_ac1 or a.control_node!=2):
        p.error('--pcm-gfsk2m-stop-journal requires --pcm-gfsk2m-ac1 and --control-node 2')
    if a.pcm_gfsk2m_ac1 and not a.pcm_gfsk2m:
        p.error('--pcm-gfsk2m-ac1 requires --pcm-gfsk2m')
    if a.pcm_gfsk2m:
        # Keep every other experiment opt-out, including future CLI additions.
        expected=vars(p.parse_args([a.name]))
        expected.update(pcm_gfsk2m=True,pcm_gfsk2m_ac1=a.pcm_gfsk2m_ac1,service_db=True,service_properties=True,service_config=True,
            pcm_gfsk2m_stop_journal=a.pcm_gfsk2m_stop_journal,
            service_channel=True,pcm_session=True,pcm_secure=True,parent_fresh_pair=True,
            pcm_layout_capture=True,pcm_tx_envelope=True,pcm_rx_envelope=True,pcm_duration_ms=1000,
            iob_open_lead_events=20,parent_timeout_ms=5000,startup_policy='ready-gate')
        diff=sorted(k for k,v in expected.items() if k not in ('artifact_root','control_node') and getattr(a,k)!=v)
        if a.control_node not in (1,2):diff.append('control_node')
        if diff:p.error('--pcm-gfsk2m requires the isolated 1s protected WS63 profile, check '+', '.join(diff))
    idle_timeout_version=(2 if a.pcm_source_timer else 1) if a.pcm_idle_timeout else 0
    retention_composed=(a.pcm_rx_last_good and a.native_cancel_source and idle_timeout_version==2 and
                        a.pcm_tx_clock_fallback and a.pcm_host_deadline_defer)
    retention_version=2 if retention_composed else int(a.pcm_rx_last_good)
    if a.query_responder_passive_mtu and not a.query_responder:
        p.error('--query-responder-passive-mtu requires --query-responder')
    if a.query_source_config and not (a.query_responder_passive_mtu and a.service_config and
                                      a.service_channel and a.pcm_session):
        p.error('--query-source-config requires passive MTU and the existing audio session')
    if a.query_peer_source and not a.query_source_config:
        p.error('--query-peer-source requires --query-source-config')
    if a.query_native_parent and not a.query_peer_source:
        p.error('--query-native-parent requires --query-peer-source')
    reverse_open_fresh_pair = (a.query_native_open and a.pcm_client_radio_role=='T' and
                               a.device_server and a.device_server_peer is not None)
    if a.query_native_auth and not (a.query_native_parent and a.pcm_secure and
                                    (not a.parent_fresh_pair or reverse_open_fresh_pair)):
        p.error('--query-native-auth requires --query-native-parent --pcm-secure; only explicit reverse OPEN may remove its known peer bond')
    if a.query_native_open and not a.query_native_auth:
        p.error('--query-native-open requires --query-native-auth')
    if a.query_vendor_context and not (a.query_native_open and a.query_responder and a.device_server and
                                       a.device_server_peer and not a.pcm_client_radio_role):
        p.error('--query-vendor-context requires the known-peer authenticated --query-native-open target in native T role')
    if a.vendor_b0_tx_length and not (a.query_native_open and a.query_responder and a.device_server and
                                      a.device_server_peer and a.pcm_client_radio_role == 'T'):
        p.error('--vendor-b0-tx-length requires the known authenticated reverse query with WS63 as G')
    if a.vendor_b0_probe and not (a.vendor_b0_tx_length and a.device_server_peer.lower() == 'eeef339b8d5c'):
        p.error('--vendor-b0-probe requires --vendor-b0-tx-length and the pinned FangGe peer')
    if a.vendor_b2_probe and not (a.vendor_b0_probe and a.device_server_address == '026300000309' and
                                  a.iob_open_lead_events is not None):
        p.error('--vendor-b2-probe requires the isolated reverse B0 pair and an explicit parent-event lead')
    if a.query_responder and a.pcm_secure and not a.query_native_auth:
        p.error('secure known-peer queries require --query-native-auth')
    if a.query_responder and not (a.device_server and a.device_server_peer):
        p.error('--query-responder requires --device-server and an explicit public --device-server-peer')
    if a.device_server_address is not None:
        if not (a.device_server and a.device_server_peer and re.fullmatch('[0-9A-Fa-f]{12}', a.device_server_address)):
            p.error('--device-server-address requires a known-peer server and six hex bytes in SDK order')
        a.device_server_address=a.device_server_address.lower()
        if a.device_server_address in ('000000000000','ffffffffffff'):
            p.error('--device-server-address must identify a local public device')
    if a.device_server_peer is not None:
        if not a.device_server or not re.fullmatch('[0-9A-Fa-f]{12}', a.device_server_peer):
            p.error('--device-server-peer requires --device-server and exactly six hex bytes in SDK order')
        a.device_server_peer=a.device_server_peer.lower()
        if a.device_server_peer in ('000000000000','ffffffffffff',a.device_server_address or '026300000002'):
            p.error('--device-server-peer must identify a remote public device')
    if a.vendor_child_map and not a.query_media:
        p.error('--vendor-child-map requires the protected --query-media follower')
    if a.vendor_install_check and not a.vendor_b2_map:
        p.error('--vendor-install-check requires --vendor-b2-map')
    if a.vendor_link_check and not a.vendor_install_check:
        p.error('--vendor-link-check requires --vendor-install-check')
    if a.vendor_iv_last and not a.vendor_link_check:
        p.error('--vendor-iv-last requires --vendor-link-check')
    if a.vendor_rxpd_window and (not a.vendor_tx_retire or not a.query_media):
        p.error('--vendor-rxpd-window requires --vendor-tx-retire and --query-media')
    if a.vendor_ac1 and not (a.vendor_rxpd_window and a.query_vendor_install and a.query_native_auth
                             and a.pcm_secure and a.control_node==2):
        p.error('--vendor-ac1 requires the protected --vendor-rxpd-window 309 T profile')
    if a.vendor_ac2 and (a.vendor_ac1 or a.vendor_parent_iv or a.parent_protection_probe or
                         a.pcm_gfsk2m_ac1 or a.pcm_wrong_key_role is not None or
                         not (a.vendor_ccm_selector and a.vendor_rxpd_window and a.query_vendor_install and
                              a.query_native_auth and a.pcm_secure and a.control_node==2)):
        p.error('--vendor-ac2 requires the stock protected --vendor-ccm-selector 309 T profile alone')
    if a.query_restart and not (a.vendor_bmic_input and a.vendor_tx_pd and a.vendor_tx_retire
                                and not a.vendor_flush_first):
        p.error('--query-restart needs the protected 309 follower and its own two-window TX ledger')
    if a.vendor_turn and not (a.query_restart and a.vendor_rxpd_window and a.vendor_rx_guard
                              and not a.sle_only_boot and not a.pcm_1440_session):
        p.error('--vendor-turn needs the normal protected --query-restart RXPD and TX observations')
    if a.vendor_ft2_p0 and not (a.query_vendor_install and a.vendor_turn and a.vendor_bmic_input and
                               a.pcm_retired_output_pacing and not a.pcm_tx_mcs):
        p.error('--vendor-ft2-p0 requires the paced protected TURN follower and its own per-PDU check')
    if a.vendor_flush_first and not (a.vendor_bmic_input and a.vendor_tx_pd and a.vendor_tx_retire):
        p.error('--vendor-flush-first requires the protected --vendor-bmic-input TX retirement trace')
    if a.vendor_bmic_input and not (a.vendor_rx_guard and a.vendor_ac2 and a.pcm_secure and
            a.vendor_iv_last and a.query_media and a.query_native_auth and a.control_node==2 and
            not a.vendor_receipt and not a.vendor_parent_iv and a.pcm_wrong_key_role is None and
            not a.pcm_tx_unaligned_probe and not a.pcm_tx_block_start):
        p.error('--vendor-bmic-input requires only the protected, aligned AC2 RX guard on the 309 T')
    if a.vendor_receipt and not (a.vendor_rx_guard and a.pcm_secure and not a.pcm_tx_unaligned_probe
                                 and not a.pcm_tx_block_start and not a.vendor_parent_iv and a.pcm_wrong_key_role is None):
        p.error('--vendor-receipt requires the protected, aligned AC2 RX guard and normal child')
    if a.vendor_rx_guard and not (a.vendor_ac2 and a.vendor_ccm_selector and a.control_node==2):
        p.error('--vendor-rx-guard requires --vendor-ac2 on the protected T')
    if a.vendor_parent_iv and not a.vendor_ac1:
        p.error('--vendor-parent-iv requires the isolated --vendor-ac1 synthetic 309 T profile')
    if a.vendor_ccm_selector and (not (a.vendor_ac1 or a.vendor_ac2) or a.vendor_parent_iv):
        p.error('--vendor-ccm-selector requires --vendor-ac1 or --vendor-ac2 with normal child initialization')
    if a.parent_protection_probe and (not a.vendor_ac1 or a.vendor_parent_iv or a.vendor_ccm_selector
                                      or not a.query_responder_passive_mtu):
        p.error('--parent-protection-probe requires the passive AC1 T without child experiments')
    if a.vendor_tx_retire and (not a.vendor_iv_last or a.pcm_controller_clock_capture):
        p.error('--vendor-tx-retire requires --vendor-iv-last and exclusive use of the clock observer')
    if a.vendor_b2_map and not a.vendor_tx_pd:
        p.error('--vendor-b2-map requires --vendor-tx-pd')
    if a.vendor_tx_pd and not a.vendor_rx_base:
        p.error('--vendor-tx-pd requires --vendor-rx-base')
    if a.vendor_rx_base and not a.vendor_child_map:
        p.error('--vendor-rx-base requires --vendor-child-map')
    if a.query_media and not a.query_peer_control:
        p.error('--query-media requires --query-peer-control')
    if a.query_peer_control and not a.query_vendor_install:
        p.error('--query-peer-control requires --query-vendor-install')
    if a.query_vendor_install:
        validate_vendor_install(p, a)
    if a.pcm_tx_clock_fallback and not (a.pcm_body_periodic and a.pcm_source_owner and a.pcm_rx_controller_clock and
            (not a.pcm_rx_last_good or retention_composed) and not a.pcm_tx_controller_first):
        p.error('--pcm-tx-clock-fallback requires the retained source owner and a strict TX Controller copy')
    if a.pcm_rx_controller_clock:
        if not (a.pcm_rx_clock_trace and a.pcm_body_psk4m) or a.pcm_rx_clock_budget or a.pcm_controller_clock_use:
            p.error('--pcm-rx-controller-clock requires traced PSK4M BODY and excludes other clock execution policies')
        a.pcm_controller_clock_capture=True
    if a.native_cancel_source and not (a.pcm_rx_controller_clock and a.pcm_prepared_tx_first and a.pcm_source_slack and
            not any((a.pcm_rx_last_good and not retention_composed,a.pcm_tx_controller_first,a.pcm_internal_handoff,a.pcm_publish_atomic,
                     a.pcm_source_trace_defer,a.pcm_defer_source_arm))):
        p.error('--native-cancel-source requires isolated original source-slack/strict RX/prepared baseline')
    if a.native_cancel_source and idle_timeout_version==1 and not (
            a.pcm_normal_stop and a.native_event_source and a.pcm_tx_irq_cost and a.pcm_relay_source and a.pcm_post_phases):
        p.error('idle/CANCEL observation composition requires normal STOP/event source and exact source dispatch/arm scope')
    if a.pcm_rx_last_good and not (a.pcm_rx_controller_clock and a.pcm_prepared_tx_first and a.pcm_source_slack and
            not any((a.pcm_tx_controller_first,a.pcm_internal_handoff,a.pcm_publish_atomic,a.pcm_idle_timeout and not retention_composed,
                     a.pcm_source_trace_defer,a.pcm_defer_source_arm))):
        p.error('--pcm-rx-last-good requires isolated original source-slack/strict RX/prepared baseline')
    if a.pcm_rx_clock_budget and not a.pcm_rx_clock_trace:
        p.error('--pcm-rx-clock-budget requires its explicit RX trace')
    if a.pcm_rx_clock_trace and not (a.pcm_body_psk4m and a.pcm_ready_project and a.pcm_rx_admission_trace and not a.pcm_clock_failure_capture and not a.pcm_clock_deadline):
        p.error('--pcm-rx-clock-trace requires explicit PSK4M BODY ready/RX timing, unchanged clock policy')
    if a.pcm_body_psk4m:
        if not (a.pcm_body_periodic and a.pcm_secure and a.pcm_body_host_budget_us==2000):
            p.error('--pcm-body-psk4m requires explicit secure periodic BODY and2000us declared Host budget')
        a.pcm_psk4m=True
    if a.pcm_body_media_update:
        if not a.pcm_body_periodic:p.error('--pcm-body-media-update requires the explicit periodic BODY profile')
        a.iob_media_update=True
    body_sustained=(a.pcm_body_periodic and a.pcm_duration_ms==BODY_SUSTAINED_DURATION_MS and
        a.pcm_restart and a.pcm_normal_stop and a.pcm_secure)
    if a.pcm_body_periodic:
        defaults=vars(p.parse_args([a.name]));allowed={'name','artifact_root','control_node','service_db','service_properties','service_config','pcm_body_media_update','iob_media_update','pcm_tx_reject_cost','pcm_input_single_lock','pcm_body_psk4m','pcm_psk4m','pcm_rx_clock_trace','pcm_rx_clock_budget','pcm_rx_controller_clock','pcm_rx_last_good','native_cancel_source',
            'service_channel','pcm_session','startup_policy','sle_only_boot','iob_open_lead_events','parent_timeout_ms','pcm_duration_ms',
            'pcm_idle_timeout','pcm_source_slack','pcm_source_trace_defer','pcm_defer_source_arm','pcm_publish_atomic','pcm_tx_controller_first','pcm_internal_handoff','pcm_prepared_tx_first','pcm_body_periodic','pcm_body_due_first','pcm_stop_cancel','pcm_normal_stop','pcm_client_radio_role','pcm_host_continuation','pcm_controller_clock_capture','pcm_controller_clock_use','pcm_relay_source','pcm_post_tx_cost','pcm_source_handoff','pcm_restart','pcm_tx_checked_copy','pcm_rx_checked_copy','pcm_body_transport','pcm_secure','parent_fresh_pair','pcm_layout_capture','pcm_tx_envelope','pcm_rx_envelope','pcm_rx_entry','pcm_crypto_identity_cache','pcm_post_phases','pcm_body_task_service','pcm_tx_block_start','pcm_rx_admission_trace','pcm_body_host_budget_us','pcm_pre_tx_ingress','pcm_tx_native_frontier','pcm_source_priority','pcm_body_control_service','pcm_tx_irq_cost','pcm_ready_project','pcm_host_stages','pcm_host_history'}
        allowed.add('pcm_tx_mcs')
        allowed.add('pcm_source_owner')
        allowed.add('pcm_fault_live')
        allowed.add('native_event_source')
        allowed.add('native_period_cost')
        allowed.add('native_period_irq_clock')
        allowed.add('native_acb_timeout')
        allowed.add('pcm_irq_queue')
        allowed.add('pcm_irq_iob_span')
        allowed.add('pcm_relay_ready_priority')
        allowed.add('native_prepare_sram')
        allowed.add('pcm_submit_sram')
        allowed.add('pcm_submit_o2')
        allowed.add('pcm_rx_wake_drain')
        allowed.add('pcm_rx_queued_wake_defer')
        allowed.add('pcm_host_deadline_defer')
        allowed.add('pcm_relay_submit_defer')
        allowed.add('pcm_retired_output_pacing')
        allowed.add('pcm_rx_after_llcp')
        allowed.add('pcm_core_dispatch')
        allowed.add('pcm_preclaim_trace')
        allowed.add('pcm_preclaim_irq')
        allowed.add('pcm_source_timer')
        allowed.add('pcm_source_wake_once')
        allowed.add('pcm_source_prepare')
        allowed.add('pcm_host_source_claim')
        allowed.add('pcm_host_source_early')
        allowed.add('pcm_claim_before_root_rx')
        allowed.add('pcm_source_after_llcp')
        allowed.update(('pcm_source_after_auth','pcm_tx_reserve'))
        allowed.add('pcm_system_nmi')
        allowed.add('pcm_runtime_irq_totals')
        allowed.add('pcm_host_wall')
        allowed.add('pcm_tx_cutoff_trace')
        allowed.add('pcm_channel_tail_rx')
        allowed.add('pcm_tx_clock_fallback')
        if not a.pcm_rx_controller_clock and a.pcm_controller_clock_capture!=a.pcm_controller_clock_use:
            p.error('periodic BODY clock experiment requires the paired existing Controller capture+provider')
        if a.pcm_psk4m!=a.pcm_body_psk4m or a.pcm_body_psk4m and any((a.pcm_input_single_lock,a.pcm_controller_clock_use,a.pcm_tx_block_start)):
            p.error('periodic PSK4M requires explicit BODY PSK selection and original input/clock/storage policies')
        if a.iob_media_update and not a.pcm_body_media_update:p.error('BODY MEDIA requires its explicit intersection selection')
        if a.pcm_controller_clock_use and not (a.pcm_ready_project and a.pcm_restart and a.pcm_pre_tx_ingress):
            p.error('BODY Controller provider requires retained ready-projection/pre-TX baseline')
        capture=(a.pcm_layout_capture,a.pcm_tx_envelope,a.pcm_rx_envelope)
        if a.pcm_host_stages!=a.pcm_host_history or a.pcm_host_history and not (
                a.pcm_restart and a.pcm_post_phases and a.pcm_body_task_service and a.pcm_source_priority):
            p.error('BODY Host history requires paired stages/history on the retained task/source owner')
        if (a.control_node not in (1,2) or not all((a.service_db,a.service_properties,a.service_config,a.service_channel,a.pcm_session)) or
            a.startup_policy!='ready-gate' or a.iob_open_lead_events!=20 or a.parent_timeout_ms!=5000 or
            (a.pcm_duration_ms not in (1000,3000) and not body_sustained) or
            (a.pcm_duration_ms==3000 and not a.pcm_restart) or a.pcm_secure!=a.parent_fresh_pair or
            (any(capture) and (not all(capture) or not a.pcm_secure)) or
            any(value!=defaults[key] for key,value in vars(a).items() if key not in allowed)):
            p.error('--pcm-body-periodic requires ready-gated baseline services,1000ms or retained3000ms/30000ms,lead20/parent5000; 30000ms requires secure normal STOP')
        a.pcm_body_transport=a.pcm_service_timing=a.pcm_source_budget=a.pcm_source_jobs=a.pcm_receive_budget=True
        if a.pcm_post_phases:a.pcm_r1_failures=True
        if a.pcm_body_task_service:
            if not (a.pcm_secure and a.pcm_post_phases):p.error('--pcm-body-task-service requires secure BODY and --pcm-post-phases')
            a.pcm_rx_entry=a.pcm_rx_task_dispatch=a.pcm_tx_only_flush=True
    elif a.pcm_body_task_service:p.error('--pcm-body-task-service requires --pcm-body-periodic')
    if a.pcm_body_host_budget_us is not None and (not 1000<=a.pcm_body_host_budget_us<=4000 or
        a.pcm_body_host_budget_us%125 or not (a.pcm_body_periodic and a.pcm_body_task_service and a.pcm_post_phases and
        a.pcm_rx_admission_trace and a.pcm_secure and a.pcm_layout_capture and a.pcm_tx_envelope and a.pcm_rx_envelope) or a.pcm_tx_block_start):
        p.error('--pcm-body-host-budget-us requires explicit secure BODY/trace/envelopes,1000..4000us in125us steps, and no block-start')
    if a.pcm_pre_tx_ingress and not (a.pcm_body_periodic and a.pcm_body_task_service and a.pcm_post_phases and
        a.pcm_rx_admission_trace and a.pcm_secure and a.pcm_tx_envelope and a.pcm_rx_envelope and a.pcm_body_host_budget_us is not None and not a.pcm_tx_block_start):
        p.error('--pcm-pre-tx-ingress requires explicit secure BODY timing/task/phase/envelope/trace and original layout')
    if a.pcm_core_dispatch and not (a.pcm_body_periodic and a.pcm_relay_source and a.pcm_post_phases and a.pcm_pre_tx_ingress and a.pcm_normal_stop and a.native_event_source and a.native_cancel_source):
        p.error('--pcm-core-dispatch requires retained normal STOP BODY source/core and event/CANCEL evidence')
    if a.pcm_preclaim_trace and not (a.pcm_core_dispatch and a.pcm_source_owner and a.pcm_secure and a.pcm_body_media_update):
        p.error('--pcm-preclaim-trace requires retained source dispatch and secure BODY MEDIA')
    if a.pcm_preclaim_irq and not (a.pcm_preclaim_trace and a.pcm_tx_irq_cost):
        p.error('--pcm-preclaim-irq requires serial TX cost and preclaim observations')
    if a.pcm_source_timer and not (a.pcm_preclaim_irq and a.pcm_service_timing):
        p.error('--pcm-source-timer uses the retained secure source trace')
    if a.pcm_source_wake_once and not a.pcm_source_timer:
        p.error('--pcm-source-wake-once requires --pcm-source-timer')
    if a.pcm_source_prepare and not (a.pcm_source_wake_once and a.pcm_source_owner):
        p.error('--pcm-source-prepare requires the independent source cadence and the PCM source owner')
    if a.pcm_host_source_claim and not (a.pcm_source_prepare and a.pcm_relay_ready_priority):
        p.error('--pcm-host-source-claim requires the retained preparation and elevated-relay comparison')
    if a.pcm_host_source_early and not (a.pcm_host_source_claim and a.pcm_prepared_tx_first):
        p.error('--pcm-host-source-early requires --pcm-host-source-claim and --pcm-prepared-tx-first')
    if a.pcm_claim_before_root_rx and not (a.pcm_body_periodic and a.pcm_host_source_early and a.pcm_rx_wake_drain):
        p.error('--pcm-claim-before-root-rx requires BODY, --pcm-host-source-early and --pcm-rx-wake-drain for retained FIFO custody')
    if a.pcm_source_after_llcp and not (a.pcm_host_source_early and a.pcm_rx_after_llcp):
        p.error('--pcm-source-after-llcp requires --pcm-host-source-early and --pcm-rx-after-llcp')
    if a.pcm_tx_reserve and not (a.pcm_source_after_auth and a.pcm_source_slack and
            idle_timeout_version==2 and a.pcm_body_psk4m and a.pcm_normal_stop):
        p.error('--pcm-tx-reserve requires the secure IDLE/PSK4M source timer with post-auth claim and normal STOP')
    if a.pcm_source_after_auth and not (retention_composed and a.pcm_body_periodic and
            a.pcm_restart and a.pcm_secure and a.pcm_source_after_llcp and a.pcm_host_source_claim and
            a.pcm_source_owner and a.pcm_relay_source and a.pcm_source_prepare and a.pcm_host_wall and
            a.pcm_tx_cutoff_trace and not any((a.pcm_relay_submit_defer, a.pcm_channel_tail_rx,
                                               a.pcm_claim_before_root_rx))):
        p.error('--pcm-source-after-auth requires the secure composed restart, retained post-LLCP claim, Host wall and TX cutoff, without other claim or relay comparisons')
    if a.pcm_system_nmi and not (a.pcm_body_periodic and a.pcm_secure and a.pcm_normal_stop and
            (a.pcm_duration_ms==30000 or (a.pcm_host_wall and a.pcm_duration_ms==3000))):
        p.error('--pcm-system-nmi requires the 30-second secure BODY NORMAL STOP experiment or its 3-second Host wall observation')
    if a.pcm_host_wall and not (a.pcm_runtime_irq_totals and a.pcm_host_history and a.pcm_host_stages and
            a.pcm_rx_admission_trace and a.pcm_rx_queued_wake_defer and a.pcm_host_deadline_defer):
        p.error('--pcm-host-wall requires runtime IRQ totals, Host stages/history, RX admission and paired deferred wakes')
    if a.pcm_runtime_irq_totals and not (a.pcm_system_nmi and a.pcm_tx_irq_cost):
        p.error('--pcm-runtime-irq-totals requires the retained IRQ hook and watchdog observations')
    if a.pcm_channel_tail_rx and not a.pcm_source_after_llcp:
        p.error('--pcm-channel-tail-rx requires the retained --pcm-source-after-llcp profile')
    if a.pcm_rx_queued_wake_defer and not (a.pcm_rx_wake_drain and a.pcm_source_prepare and not a.pcm_claim_before_root_rx):
        p.error('--pcm-rx-queued-wake-defer requires RX wake drain and source preparation without the earlier claim comparison')
    if a.pcm_relay_submit_defer and not (retention_composed and a.pcm_body_periodic and
            a.pcm_relay_source and a.pcm_source_owner and a.pcm_source_prepare):
        p.error('--pcm-relay-submit-defer requires the composed periodic owner and retained Host deadline')
    if a.pcm_host_deadline_defer and not (a.pcm_source_timer and a.pcm_rx_queued_wake_defer):
        p.error('--pcm-host-deadline-defer requires separate timed lanes and the queued Host owner')
    if a.pcm_retired_output_pacing and not (a.pcm_session and not a.pcm_cold_control and
            (a.pcm_body_periodic or (a.vendor_turn and a.query_restart and a.query_vendor_install))):
        p.error('--pcm-retired-output-pacing requires periodic BODY or the protected TURN report outlet')
    if a.pcm_rx_wake_drain and not (a.pcm_body_periodic and a.pcm_relay_source and a.pcm_body_task_service and a.pcm_normal_stop and
            a.native_cancel_source and a.native_event_source and not any((idle_timeout_version==1,a.pcm_submit_drain,
            a.pcm_defer_source_arm,a.pcm_publish_atomic,a.pcm_tx_controller_first,a.pcm_internal_handoff,a.pcm_host_continuation))):
        p.error('--pcm-rx-wake-drain requires isolated retained BODY/normal STOP/event/CANCEL owners')
    if a.pcm_idle_timeout and not (a.pcm_body_psk4m and a.pcm_prepared_tx_first and a.pcm_relay_source and not any((a.pcm_defer_source_arm,a.pcm_publish_atomic,a.pcm_tx_controller_first,a.pcm_internal_handoff,a.pcm_host_continuation))):
        p.error('--pcm-idle-timeout requires isolated prepared PSK4M relay')
    if idle_timeout_version==2 and not (a.pcm_source_wake_once and a.pcm_source_owner and
            a.pcm_rx_queued_wake_defer and a.pcm_source_after_llcp):
        p.error('paired idle leases require the retained independent source cadence, queued RX deferral and post-LLCP source')
    if a.pcm_source_slack and not (a.pcm_body_psk4m and a.pcm_prepared_tx_first and a.pcm_relay_source and not any((a.pcm_defer_source_arm,a.pcm_publish_atomic,a.pcm_tx_controller_first,a.pcm_internal_handoff,a.pcm_host_continuation))):
        p.error('--pcm-source-slack requires isolated prepared PSK4M relay')
    if a.pcm_source_trace_defer and not (a.pcm_source_slack and a.pcm_body_psk4m and a.pcm_prepared_tx_first and a.pcm_relay_source and not any((a.pcm_idle_timeout,a.pcm_defer_source_arm,a.pcm_publish_atomic,a.pcm_tx_controller_first,a.pcm_internal_handoff,a.pcm_host_continuation))):
        p.error('--pcm-source-trace-defer requires isolated source-slack prepared PSK4M relay')
    if a.pcm_defer_source_arm and not (a.pcm_body_psk4m and a.pcm_prepared_tx_first and a.pcm_relay_source and not any((a.pcm_publish_atomic,a.pcm_tx_controller_first,a.pcm_internal_handoff,a.pcm_host_continuation))):
        p.error('--pcm-defer-source-arm requires isolated prepared PSK4M relay')
    if a.pcm_publish_atomic and not (a.pcm_rx_controller_clock and a.pcm_body_psk4m and a.pcm_prepared_tx_first and not any((a.pcm_tx_controller_first,a.pcm_internal_handoff,a.pcm_input_single_lock,a.pcm_host_continuation))):
        p.error('--pcm-publish-atomic requires isolated prepared PSK4M/strict RX; no other TX/lock/handoff candidate')
    if a.pcm_tx_controller_first and not (a.pcm_rx_controller_clock and a.pcm_body_psk4m and a.pcm_prepared_tx_first and not a.pcm_internal_handoff and not a.pcm_host_continuation):
        p.error('--pcm-tx-controller-first requires isolated strict RX-copy/prepared PSK4M, excludes internal handoff/Host continuation')
    if a.pcm_internal_handoff and not (a.pcm_prepared_tx_first and a.pcm_source_handoff and a.pcm_relay_source and not a.pcm_host_continuation):
        p.error('--pcm-internal-handoff requires isolated prepared relay/source handoff and excludes Host continuation')
    if a.pcm_prepared_tx_first and not (a.pcm_rx_controller_clock and a.pcm_source_priority and a.pcm_relay_source and
        a.pcm_body_task_service and a.pcm_pre_tx_ingress and not any((a.pcm_body_due_first,a.pcm_host_continuation,a.pcm_body_control_service))):
        p.error('--pcm-prepared-tx-first requires RX-only Controller prepared relay BODY and excludes other entry ordering experiments')
    if a.pcm_host_continuation and not (a.pcm_relay_source and a.pcm_source_handoff and a.pcm_body_task_service and
            a.pcm_restart and a.pcm_ready_project and not a.pcm_controller_clock_use):
        p.error('--pcm-host-continuation requires the retained relay/handoff BODY ready baseline, excludes Controller provider')
    if a.pcm_body_due_first and not (a.pcm_body_periodic and a.pcm_restart and a.pcm_relay_source and
            a.pcm_ready_project and not a.pcm_host_continuation and not a.pcm_controller_clock_use and not a.pcm_body_control_service):
        p.error('--pcm-body-due-first requires original retained relay/ready BODY')
    if (a.pcm_client_radio_role and not (a.query_native_open and a.pcm_client_radio_role=='T') and
        not (a.pcm_body_periodic and (a.pcm_stop_cancel or a.pcm_normal_stop) and a.pcm_restart and
            a.pcm_relay_source and a.pcm_ready_project and not a.pcm_host_continuation and not a.pcm_controller_clock_use)):
        p.error('--pcm-client-radio-role requires retained relay/ready BODY with STOP policy or reverse native OPEN query')
    if a.pcm_body_periodic and a.pcm_stop_cancel and not (a.pcm_restart and a.pcm_relay_source and
            a.pcm_ready_project and not a.pcm_host_continuation and not a.pcm_controller_clock_use):
        p.error('BODY local CANCEL requires the original retained relay/ready baseline; excludes clock/Host continuation experiments')
    if a.pcm_source_priority and not (a.pcm_pre_tx_ingress and a.pcm_tx_native_frontier):
        p.error('--pcm-source-priority requires isolated pre-TX BODY and native TX frontier evidence')
    if a.pcm_tx_reject_cost and not (a.pcm_body_media_update and a.pcm_tx_irq_cost and a.pcm_host_history):
        p.error('--pcm-tx-reject-cost requires exact BODY MEDIA/IRQ-cost/Host-history candidate')
    if a.pcm_input_single_lock and not (a.pcm_body_media_update and a.pcm_tx_reject_cost):
        p.error('--pcm-input-single-lock requires explicit BODY/MEDIA rejected-cost baseline')
    if a.pcm_body_control_service and not a.pcm_source_priority:
        p.error('--pcm-body-control-service requires the isolated source-priority BODY owner')
    if a.pcm_rx_after_llcp and not (a.pcm_body_task_service and a.pcm_source_timer and a.pcm_rx_wake_drain and a.pcm_normal_stop):
        p.error('--pcm-rx-after-llcp requires retained timed BODY with the existing RX wake owner')
    if a.pcm_tx_block_start and not (a.pcm_body_periodic and a.pcm_body_task_service and a.pcm_secure and
        a.parent_fresh_pair and a.pcm_layout_capture and a.pcm_tx_envelope and a.pcm_rx_envelope and a.pcm_post_phases):
        p.error('--pcm-tx-block-start requires the isolated secure BODY task-service/post-phase/envelope baseline')
    if a.pcm_body_transport and not a.pcm_body_periodic:
        defaults=vars(p.parse_args([a.name]));allowed={'name','artifact_root','control_node','service_db','service_properties','service_config',
            'service_channel','pcm_session','startup_policy','iob_open_lead_events','parent_timeout_ms','pcm_duration_ms',
            'pcm_body_transport','pcm_secure','parent_fresh_pair','pcm_layout_capture','pcm_tx_envelope','pcm_rx_envelope','pcm_tx_pressure'}
        body_capture=(a.pcm_layout_capture,a.pcm_tx_envelope,a.pcm_rx_envelope)
        if (a.control_node not in (1,2) or not all((a.service_db,a.service_properties,a.service_config,a.service_channel,a.pcm_session)) or
            a.startup_policy!='ready-gate' or a.iob_open_lead_events!=20 or a.parent_timeout_ms!=5000 or
            a.pcm_duration_ms!=1000 or a.pcm_secure!=a.parent_fresh_pair or
            (any(body_capture) and (not all(body_capture) or not a.pcm_secure)) or
            any(value!=defaults[key] for key,value in vars(a).items() if key not in allowed)):
            p.error('--pcm-body-transport requires isolated ready-gated baseline services, 1000ms source, lead20/parent5000; secure requires fresh-pair, no mixed experiments')
    if a.pcm_tx_pressure and not (a.pcm_body_transport and a.pcm_secure and a.parent_fresh_pair and
            a.pcm_layout_capture and a.pcm_tx_envelope and a.pcm_rx_envelope):
        p.error('--pcm-tx-pressure requires the complete secure BODY capture profile')
    if a.pcm_ready_project and not (a.pcm_body_periodic and a.pcm_restart and a.pcm_tx_native_frontier and a.pcm_source_priority):
        p.error('--pcm-ready-project requires the explicit retained BODY/native-frontier/source-priority baseline')
    if a.pcm_tx_irq_cost and not (a.pcm_body_periodic and a.pcm_restart and a.pcm_tx_native_frontier and a.pcm_source_priority):
        p.error('--pcm-tx-irq-cost requires the explicit retained BODY/native-frontier/source-priority baseline')
    if a.pcm_tx_native_frontier and not (a.iob_media_update or (a.pcm_body_periodic and a.pcm_pre_tx_ingress)):
        p.error('--pcm-tx-native-frontier requires isolated --iob-media-update or --pcm-pre-tx-ingress BODY')
    if a.iob_media_update:
        if not (a.service_channel and a.pcm_session and a.pcm_service_timing and a.pcm_source_budget and a.pcm_source_jobs) or any((
            a.iob_update_empty,a.iob_runtime_exercise,a.device_discovery,a.peer_discovery,a.peer_session,a.map_update,
            a.live_map_update,a.iob_parent_loss,a.pcm_recovery,a.parent_auth_after_pcm,a.pcm_gpio_trace,a.pcm_playout_tracking)):
            p.error('--iob-media-update requires formal timed PCM/source budget/jobs and excludes EMPTY/other active experiments')
        a.iob_parameters=a.iob_retired_trace=True
    if a.iob_update_empty:
        if not a.service_channel or any((a.pcm_session,a.iob_establish,a.pcm_pdu,
            a.device_discovery,a.peer_discovery,a.peer_session,a.iob_runtime_exercise,a.iob_parent_loss,
            a.map_update,a.live_map_update,a.parent_fresh_pair,a.parent_auth_after_pcm)):
            p.error('--iob-update-empty requires --service-channel and excludes media/discovery/recovery/map experiments')
        a.iob_parameters=a.iob_retired_trace=True
    dynamic_peer=a.peer_discovery or a.peer_session
    media_session=a.pcm_session and not a.peer_discovery
    # The vendor follower has its own control owner, not the ordinary pair's
    # coordinator. Require the same endpoint policies without claiming its audits.
    media_endpoint=media_session or a.query_media
    if a.peer_session and not (a.pcm_session and a.service_channel and a.service_properties and
        a.service_config and a.service_db and a.startup_policy=='ready-gate' and not any((
        a.peer_discovery,a.device_discovery,a.pcm_secure,a.pcm_psk4m,a.pcm_1440_session,
        a.pcm_reconfigure,a.pcm_period_switch,a.pcm_recovery,a.pcm_20ms_experiment,
        a.pcm_cold_control,a.iob_parameters,a.parent_fresh_pair,a.parent_auth_after_pcm,a.pcm_service_timing,
        a.pcm_timed_restart,a.pcm_receive_cache_ms is not None,a.pcm_playout_tracking))):
        p.error('--peer-session requires baseline ready-gated formal services/PCM; no mixed discovery/security/radio/reconfiguration experiments')
    if a.device_server and not (a.device_discovery and a.peer_discovery and a.control_node==2 and not a.peer_session and not a.device_connect):
        p.error('--device-server requires --device-discovery --peer-discovery and control-node2, without --peer-session/--device-connect')
    if a.device_connect and not (a.device_discovery and a.peer_discovery and a.control_node==1 and not a.peer_session):
        p.error('--device-connect requires --device-discovery --peer-discovery and control-node1, without --peer-session')
    if a.peer_discovery and not (a.pcm_session and a.service_channel and a.service_properties and
        a.startup_policy=='ready-gate' and not any((a.peer_session,a.device_discovery and not (a.device_connect or a.device_server),
        a.pcm_secure and not a.query_native_auth,a.pcm_psk4m,a.pcm_1440_session,
        a.pcm_restart,a.pcm_reconfigure,a.pcm_period_switch,a.pcm_recovery,a.pcm_20ms_experiment,
        a.pcm_baseline_journal,a.pcm_cold_control,a.iob_parameters,a.parent_fresh_pair and not reverse_open_fresh_pair,
        a.parent_auth_after_pcm,a.pcm_service_timing,a.pcm_duration_ms is not None))):
        p.error('--peer-discovery requires baseline ready-gated service/Host ownership and excludes media/security experiments')
    if a.device_discovery and not (a.pcm_session and a.service_channel and a.service_properties and
        a.startup_policy=='ready-gate' and not any((a.pcm_secure and not a.query_native_auth,a.pcm_psk4m,a.pcm_1440_session,
        a.pcm_restart,a.pcm_reconfigure,a.pcm_period_switch,a.pcm_recovery,a.pcm_20ms_experiment,
        a.pcm_baseline_journal,a.pcm_cold_control,a.iob_parameters,a.parent_fresh_pair and not reverse_open_fresh_pair,
        a.parent_auth_after_pcm,a.pcm_duration_ms is not None))):
        p.error('--device-discovery requires the baseline ready-gated service/Host owner and excludes PCM/security experiments')
    a.pcm_body_restart=bool(a.pcm_body_periodic and a.pcm_restart)
    if a.pcm_tx_cutoff_trace and not (a.pcm_host_wall and a.pcm_body_restart and
            a.pcm_tx_native_frontier and not a.pcm_input_single_lock and not a.pcm_publish_atomic):
        p.error('--pcm-tx-cutoff-trace requires the retained two-lock BODY Host wall profile')
    a.pcm_rx_handoff_copy=bool(a.pcm_rx_checked_copy and a.pcm_source_handoff)
    if a.pcm_rx_handoff_copy and not (a.pcm_body_media_update and a.pcm_relay_source):
        p.error('checked RX/source handoff composition requires the existing retained MEDIA relay')
    media_client=(a.pcm_client_radio_role=='T' or
        a.pcm_client_radio_role=='G' and a.pcm_normal_stop and a.pcm_source_wake_once)
    if a.pcm_body_media_update and not (a.pcm_body_restart and a.pcm_secure and a.parent_fresh_pair and
        a.pcm_source_priority and a.pcm_relay_source and a.pcm_source_handoff and a.pcm_ready_project and
        a.pcm_tx_checked_copy and (a.pcm_stop_cancel or a.pcm_normal_stop) and media_client and
        (a.pcm_duration_ms==3000 or body_sustained) and a.pcm_body_host_budget_us==2000 and
        not any((a.pcm_body_due_first,a.pcm_host_continuation,a.pcm_body_control_service,a.pcm_tx_block_start,
            a.pcm_controller_clock_use,a.pcm_crypto_identity_cache)) and
        (not a.pcm_rx_checked_copy or a.pcm_rx_handoff_copy)):
        p.error('BODY MEDIA requires retained secure relay/ready, explicit STOP and a supported client role')
    if a.pcm_normal_stop and (not a.pcm_body_media_update or a.pcm_stop_cancel or a.pcm_recovery or
            a.pcm_stop_sink_node or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node or a.pcm_wrong_key_role is not None):
        p.error('--pcm-normal-stop requires exact retained secure BODY MEDIA,excludes CANCEL/fault/slow fixtures')
    if a.pcm_body_restart and not (a.pcm_secure and a.parent_fresh_pair and a.pcm_source_priority and
        a.pcm_rx_admission_trace and a.pcm_body_host_budget_us==2000 and
        a.pcm_layout_capture and a.pcm_tx_envelope and a.pcm_rx_envelope and
        not any((a.pcm_body_control_service,a.pcm_tx_block_start))):
        p.error("periodic BODY restart requires the unchanged secure source-priority2000us envelope baseline")
    if a.pcm_source_handoff and not (a.pcm_body_restart and a.pcm_body_task_service and a.pcm_post_phases and a.pcm_host_history and a.pcm_tx_checked_copy and not (a.pcm_crypto_identity_cache or (a.pcm_rx_checked_copy and not a.pcm_rx_handoff_copy))):
        p.error('--pcm-source-handoff requires retained BODY history/checked-TX; cacheOFF and explicit checked-RX composition')
    if a.pcm_post_tx_cost and not (a.pcm_source_handoff and a.pcm_tx_irq_cost):
        p.error('--pcm-post-tx-cost requires exact retained source handoff and existing TX IRQ cost')
    if a.pcm_relay_source and not (a.pcm_source_handoff and a.pcm_post_tx_cost and a.pcm_body_restart):
        p.error('--pcm-relay-source requires the exact retained source-handoff/post-TX baseline and v2 source timing')
    if a.pcm_source_owner and not (a.pcm_relay_source and a.pcm_body_psk4m and a.pcm_normal_stop and not any((
            a.pcm_gpio_trace,a.pcm_relay_ready_priority and not a.pcm_source_prepare,a.pcm_host_continuation,a.pcm_internal_handoff,
            a.pcm_defer_source_arm,a.pcm_publish_atomic,a.pcm_tx_controller_first,idle_timeout_version==1))):
        p.error('--pcm-source-owner requires serialized submission/normal STOP/PSK4M; elevated relay requires --pcm-source-prepare')
    a.pcm_retained_restart=bool(a.pcm_secure and a.pcm_restart and not a.pcm_timed_restart)
    if a.pcm_retained_restart and not a.pcm_body_restart and (not a.parent_fresh_pair or a.pcm_duration_ms!=1000 or
        a.startup_policy!='ready-gate' or not (a.control_node and a.service_channel and a.service_db and a.service_properties and a.service_config) or any((
        a.pcm_psk4m,a.pcm_1440_pool,a.pcm_1440_session,a.pcm_service_timing,a.pcm_recovery,
        a.pcm_reconfigure,a.pcm_period_switch,a.pcm_20ms_experiment,a.pcm_stop_cancel,
        a.pcm_stop_sink_node,a.pcm_layout_capture,a.pcm_gpio_trace,a.iob_parameters,
        a.iob_media_update,a.iob_runtime_exercise,a.parent_auth_after_pcm))):
        p.error('secure baseline STOP/START requires fresh-pair ready-gate explicit1000ms, unchanged320B profile and no mixed experiment')
    if a.pcm_baseline_journal and not (a.pcm_session and a.pcm_restart and not any((
        a.pcm_cold_control,a.pcm_timed_restart,a.pcm_secure,a.pcm_reconfigure,a.pcm_period_switch,
        a.pcm_recovery,a.pcm_20ms_experiment,a.pcm_1440_session,a.pcm_psk4m,a.pcm_duration_ms is not None))):
        p.error('--pcm-baseline-journal requires plain320B --pcm-session --pcm-restart without timing/secure/recovery/format experiments')
    if a.pcm_cold_control and not a.pcm_timed_restart:p.error('--pcm-cold-control requires explicit --pcm-timed-restart')
    if a.pcm_timed_restart and not (a.pcm_restart and a.pcm_service_timing and a.pcm_secure and
        a.pcm_receive_budget and a.pcm_late_complete and a.pcm_source_budget and a.pcm_source_jobs and
        a.pcm_duration_ms is not None):
        p.error('--pcm-timed-restart requires restart, secure timed receive-budget/late/source jobs and explicit per-stream duration')
    if a.iob_parameters and not a.service_channel:p.error('--iob-parameters requires --service-channel')
    if a.iob_runtime_exercise and not (a.iob_parameters and a.pcm_session):p.error('--iob-runtime-exercise requires --iob-parameters and --pcm-session')
    if a.pcm_receive_cache_ms is not None and not (a.pcm_timed_restart and a.pcm_receive_budget and a.iob_retired_trace and not a.pcm_playout_tracking):p.error('--pcm-receive-cache-ms requires timed restart, receive budget, retired trace and excludes arrival tracking')
    if a.iob_retired_trace and not (a.iob_parameters and (a.pcm_cold_control or a.iob_update_empty or a.iob_media_update)):p.error('--iob-retired-trace requires labels and a cold/EMPTY/media retirement outlet')
    if a.iob_parameter_timing and not (a.iob_runtime_exercise and a.pcm_cold_control):p.error('--iob-parameter-timing requires --iob-runtime-exercise and --pcm-cold-control')
    if a.pcm_zero_trace and not (a.pcm_rx_admission_trace and a.pcm_receive_budget and a.pcm_cold_control and a.pcm_timed_restart):p.error('--pcm-zero-trace requires timed same-entry RX, receive budget and retired reporting')
    if a.pcm_default_zero_trace and (not a.pcm_session or not a.service_channel or a.pcm_duration_ms!=3000 or
        a.pcm_zero_trace or a.pcm_secure or a.pcm_restart or a.pcm_reconfigure or a.pcm_recovery or
        a.pcm_period_switch or a.pcm_20ms_experiment or a.pcm_1440_session or a.pcm_1440_pool or
        a.pcm_service_timing or a.pcm_playout_tracking or a.pcm_receive_cache_ms is not None or
        a.pcm_gpio_trace or a.hci_fragment_probe or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node or
        a.pcm_wrong_key_role is not None or a.pcm_fail_after is not None or a.iob_runtime_exercise):
        p.error('--pcm-default-zero-trace requires the isolated single3000ms default320B/10ms/60ms plaintext session')
    if a.pcm_rx_entry and not (a.pcm_body_periodic or (a.pcm_rx_admission_trace and a.pcm_control_due and a.pcm_host_stages and a.pcm_timed_restart)):p.error('--pcm-rx-entry requires isolated periodic BODY or timed same-entry trace, control checkpoints and Host stages')
    if a.pcm_rx_admission_trace and not (a.pcm_service_timing and a.pcm_r1_failures and
        ((a.pcm_1440_session and a.pcm_timed_restart) or (a.pcm_body_periodic and a.pcm_body_task_service and a.pcm_post_phases))):
        p.error('--pcm-rx-admission-trace requires timed high-SDU restart or explicit secure BODY task-service/post-phase R1 records')
    if a.iob_diagnostic_phase_ms is not None and not (a.iob_runtime_exercise and a.iob_parameter_timing and a.iob_retired_trace and a.pcm_timed_restart):p.error('--iob-diagnostic-phase-ms requires timed runtime exercise, timing and retired trace')
    a.pcm_1440_event_margin=(f'first{a.pcm_1440_first_margin_ticks}' if a.pcm_1440_first_margin_ticks else
                           'both' if a.pcm_1440_wide_event else a.pcm_1440_event_margin or 'none')
    if a.pcm_1440_pool and not a.pcm_psk4m:p.error('--pcm-1440-pool requires explicit --pcm-psk4m')
    if a.pcm_1440_session and (not a.pcm_1440_pool or not a.pcm_psk4m or not a.parent_fresh_pair or a.pcm_gpio_trace):
        p.error('--pcm-1440-session requires explicit pool/PSK4M/fresh-pair and excludes unadapted GPIO trace')
    if a.pcm_1440_event_margin!='none' and not a.pcm_1440_session:
        p.error('event-margin diagnostics require explicit1440B session')
    if a.pcm_psk4m and (not a.pcm_secure or not (a.pcm_tx_align4 or a.pcm_body_psk4m)):p.error('--pcm-psk4m requires secure aligned PCM comparison entry')
    if a.pcm_wrong_key_role is not None and not a.pcm_tx_align4:p.error('--pcm-wrong-key-role requires --pcm-tx-align4')
    if a.pcm_tx_align4 and not a.pcm_layout_capture:p.error('--pcm-tx-align4 requires --pcm-layout-capture')
    if a.pcm_tx_unaligned_probe and (not a.pcm_secure or not a.pcm_layout_capture or not a.pcm_tx_envelope or
        not a.parent_fresh_pair or not a.pcm_session or a.pcm_tx_align4 or a.pcm_1440_session):
        p.error('--pcm-tx-unaligned-probe requires fresh secure baseline envelope capture and excludes the legacy align flag/high session')
    if a.pcm_tx_envelope and (not a.pcm_layout_capture or not a.pcm_session or a.pcm_1440_session):
        p.error('--pcm-tx-envelope requires secure <=640B PCM layout session;1440B capture is not implemented')
    if a.pcm_tx_prefix_marker and (not a.pcm_secure or not a.pcm_tx_envelope or not a.parent_fresh_pair or
        not a.pcm_session or a.pcm_1440_session or a.pcm_tx_unaligned_probe):
        p.error('--pcm-tx-prefix-marker requires fresh secure aligned baseline envelope capture')
    if a.pcm_rx_envelope and not a.pcm_tx_envelope:p.error('--pcm-rx-envelope requires --pcm-tx-envelope')
    if a.pcm_rx_checked_copy and not a.pcm_body_restart:
        p.error('--pcm-rx-checked-copy requires the exact secure retained BODY restart')
    if a.pcm_tx_checked_copy and not (a.pcm_body_restart or (a.pcm_session and a.pcm_secure and a.pcm_tx_align4 and a.pcm_1440_session)):
        p.error('--pcm-tx-checked-copy requires secure1440B or exact retained BODY restart')
    if a.pcm_tx_mcs and not (a.pcm_body_psk4m and a.pcm_body_restart and a.pcm_tx_envelope):
        p.error('--pcm-tx-mcs requires secure PSK4M BODY restart and existing TX envelope observation')
    if a.pcm_fault_live and not (a.pcm_body_psk4m and a.pcm_body_restart and a.pcm_host_history and a.pcm_host_stages and a.pcm_rx_admission_trace):
        p.error('--pcm-fault-live requires retained secure PSK4M BODY with existing Host/R1/RX history')
    if a.native_event_source and not (a.pcm_fault_live and a.pcm_rx_controller_clock):
        p.error('--native-event-source requires existing fault-live BODY and native ISR clock capture')
    if a.native_acb_timeout and not (a.pcm_normal_stop and a.pcm_body_psk4m and not a.pcm_recovery):
        p.error('--native-acb-timeout requires current normal STOP PSK4M BODY without recovery')
    if a.pcm_irq_queue and not (a.pcm_normal_stop and a.pcm_body_psk4m and a.pcm_tx_irq_cost and
        a.pcm_tx_reject_cost and a.pcm_tx_native_frontier):
        p.error('--pcm-irq-queue requires current normal STOP PSK4M with original TX/IRQ/rejection frontier')
    if a.pcm_irq_iob_span and not a.pcm_irq_queue:
        p.error('--pcm-irq-iob-span requires --pcm-irq-queue')
    if a.pcm_relay_ready_priority and not (a.pcm_normal_stop and a.pcm_body_psk4m and a.pcm_relay_source and
            a.pcm_irq_queue and not a.pcm_response_priority):
        p.error('--pcm-relay-ready-priority requires normal STOP PSK4M relay/IRQ baseline and unchanged Host11')
    if a.pcm_submit_o2 and not (a.native_prepare_sram and a.pcm_body_periodic and a.pcm_body_psk4m and a.pcm_body_restart and not a.pcm_submit_sram):
        p.error('--pcm-submit-o2 requires retained PSK4M periodic BODY/prepare SRAM and original submit placement')
    if a.pcm_submit_sram and not a.native_prepare_sram:
        p.error('--pcm-submit-sram requires existing --native-prepare-sram baseline')
    if a.native_prepare_sram and not a.native_period_cost:
        p.error('--native-prepare-sram requires v2 target/push observer')
    if a.native_period_cost and not (a.native_event_source and a.pcm_body_media_update):
        p.error('--native-period-cost requires existing event-source and normal BODY media updates')
    if a.native_period_irq_clock and not a.native_period_cost:
        p.error('--native-period-irq-clock requires existing period cost/event-source observers')
    if a.pcm_service_timing and not a.pcm_body_periodic and (not a.pcm_tx_checked_copy or a.pcm_1440_event_margin!='first1' or
        a.pcm_wrong_key_role is not None or a.pcm_gpio_trace or a.pcm_recovery or
        (a.pcm_restart and not (a.pcm_timed_restart or a.pcm_retained_restart)) or a.pcm_reconfigure or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node):
        p.error('--pcm-service-timing requires checked1440B/first-margin1, without fault/reuse/GPIO fixtures')
    duration_revision=0
    if a.pcm_service_timing:
        duration_revision=1 if not a.pcm_body_periodic else 4 if body_sustained else 3 if a.pcm_duration_ms==3000 else 2
        try:service_duration_ms(dict(pcm_service_duration_version=duration_revision,
            pcm_body_periodic_version=int(a.pcm_body_periodic),pcm_body_restart_version=int(a.pcm_body_restart),
            pcm_duration_ms=a.pcm_duration_ms,pcm_duration_explicit=a.pcm_duration_ms is not None,
            pcm_secure_experiment=a.pcm_secure,pcm_normal_stop_version=int(a.pcm_normal_stop)))
        except ValueError as error:p.error(str(error))
    if a.pcm_source_budget and not a.pcm_service_timing:p.error('--pcm-source-budget requires --pcm-service-timing')
    if a.pcm_source_jobs and not a.pcm_source_budget:p.error('--pcm-source-jobs requires --pcm-source-budget')
    if a.pcm_crypto_identity_cache and not a.pcm_secure:p.error('--pcm-crypto-identity-cache requires --pcm-secure')
    if a.pcm_control_due and not (a.pcm_host_stages and a.pcm_due_priority and a.pcm_due_service_stage=='entry' and a.pcm_secure):p.error('--pcm-control-due requires secure PCM, Host stages and guarded entry held-RX')
    if a.pcm_response_priority and not (a.pcm_control_due and a.pcm_schedule_trace):p.error('--pcm-response-priority requires control checkpoints and scheduler trace')
    if a.pcm_due_guard_trace and not (a.pcm_host_stages and a.pcm_r1_failures and a.pcm_due_priority):p.error('--pcm-due-guard-trace requires Host stages/R1/held-RX')
    if a.pcm_host_history and not (a.pcm_host_stages and a.pcm_source_jobs and a.pcm_r1_failures and a.pcm_post_phases):p.error('--pcm-host-history requires existing Host/source/R1/post-phase owners')
    if a.pcm_host_stages and not a.pcm_r1_failures:p.error('--pcm-host-stages requires --pcm-r1-failures')
    if a.pcm_r1_failures and not a.pcm_source_jobs:p.error('--pcm-r1-failures requires --pcm-source-jobs')
    if a.pcm_post_phases and not a.pcm_r1_failures:p.error('--pcm-post-phases requires --pcm-r1-failures')
    if a.pcm_relay_budget and not a.pcm_r1_failures:p.error('--pcm-relay-budget requires --pcm-r1-failures')
    if a.pcm_kernel_context and not a.pcm_relay_budget:p.error('--pcm-kernel-context requires --pcm-relay-budget')
    if a.pcm_schedule_trace and not a.pcm_kernel_context:p.error('--pcm-schedule-trace requires --pcm-kernel-context')
    if a.pcm_due_service and not a.pcm_relay_budget:p.error('--pcm-due-service requires --pcm-relay-budget')
    if a.pcm_due_service_stage is not None and not a.pcm_due_service:p.error('--pcm-due-service-stage requires --pcm-due-service')
    if a.pcm_due_service and a.pcm_due_service_stage is None:a.pcm_due_service_stage='tail'
    if a.pcm_auth_budget and not a.pcm_secure:p.error('--pcm-auth-budget requires --pcm-secure')
    if a.pcm_core_scan and not (a.pcm_secure and a.pcm_rx_task_dispatch and a.pcm_host_history):p.error('--pcm-core-scan requires secure task RX and Host history')
    if a.pcm_start_hold_us is not None and not a.pcm_start_hold_node:p.error('--pcm-start-hold-us requires --pcm-start-hold-node')
    if a.pcm_start_hold_node and not a.pcm_pending_start_rx:p.error('--pcm-start-hold-node requires --pcm-pending-start-rx')
    if a.pcm_start_hold_us is not None and not 1<=a.pcm_start_hold_us<=50000:p.error('--pcm-start-hold-us must be1..50000')
    a.pcm_start_hold_us=(a.pcm_start_hold_us or 25000) if a.pcm_start_hold_node else 0
    if a.pcm_pending_start_rx and not (a.pcm_cold_control and a.pcm_due_priority and a.pcm_due_service_stage=='entry' and a.pcm_channel_due):p.error('--pcm-pending-start-rx requires cold timed restart and guarded entry/channel RX due paths')
    if a.pcm_due_priority and (not a.pcm_due_service or a.pcm_due_service_stage!='entry'):p.error('--pcm-due-priority requires --pcm-due-service --pcm-due-service-stage entry')
    if a.pcm_channel_due and not (a.pcm_due_priority and a.pcm_controller_clock_use):p.error('--pcm-channel-due requires --pcm-due-priority and --pcm-controller-clock-use')
    if a.pcm_rx_task_dispatch and not ((a.pcm_channel_due or a.pcm_body_task_service) and a.pcm_receive_budget):p.error('--pcm-rx-task-dispatch requires guarded channel/BODY service and --pcm-receive-budget')
    if a.pcm_tx_only_flush and not (a.pcm_session and a.pcm_source_jobs and a.pcm_source_budget and a.pcm_post_phases and a.pcm_rx_task_dispatch and a.pcm_secure):
        p.error('--pcm-tx-only-flush requires secure session/source budget/jobs/post phases and task RX dispatch')
    if a.pcm_late_complete:
        if not (a.pcm_receive_budget and a.pcm_rx_task_dispatch and a.pcm_secure and a.pcm_r1_failures):
            p.error('--pcm-late-complete requires secure receive-budget task dispatch and R1 evidence')
        if (a.pcm_late_response_us is None or not 1<=a.pcm_late_response_us<=100000 or
            a.pcm_late_clock_error_us is None or not 0<=a.pcm_late_clock_error_us<=100000):
            p.error('--pcm-late-complete requires explicit bounded response and conditional clock budgets')
    elif a.pcm_late_response_us is not None or a.pcm_late_clock_error_us is not None:
        p.error('late budgets require --pcm-late-complete')
    if a.pcm_due_after_source and not a.pcm_due_priority:p.error('--pcm-due-after-source requires --pcm-due-priority')
    if a.pcm_due_before_source and not a.pcm_due_after_source:p.error('--pcm-due-before-source requires --pcm-due-after-source')
    if a.pcm_submit_drain and not a.pcm_due_before_source:p.error('--pcm-submit-drain requires --pcm-due-before-source')
    if a.pcm_clock_deadline and not a.pcm_clock_failure_capture:p.error('--pcm-clock-deadline requires --pcm-clock-failure-capture')
    if a.pcm_controller_clock_capture and (not a.pcm_service_timing or a.pcm_clock_deadline):
        p.error('--pcm-controller-clock-capture requires --pcm-service-timing and excludes --pcm-clock-deadline')
    if a.pcm_controller_clock_use and not a.pcm_controller_clock_capture:
        p.error('--pcm-controller-clock-use requires --pcm-controller-clock-capture')
    if a.pcm_clock_failure_capture and not a.pcm_service_timing:p.error('--pcm-clock-failure-capture requires --pcm-service-timing')
    if a.pcm_gpio_trace and (not a.pcm_session or a.pcm_duration_ms!=3000 or a.pcm_recovery or a.pcm_restart or a.pcm_reconfigure or a.pcm_period_switch or a.pcm_20ms_experiment or a.pcm_wrong_key_role is not None or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node or a.hci_fragment_probe):
        p.error('--pcm-gpio-trace requires explicit3000ms baseline and excludes restart/reconfigure/fault fixtures')
    parent_auth=a.parent_auth_after_pcm or a.pcm_secure
    if a.parent_fresh_pair and not a.pcm_secure:p.error('--parent-fresh-pair requires --pcm-secure')
    if a.pcm_layout_capture and not a.pcm_secure:p.error('--pcm-layout-capture requires --pcm-secure')
    if a.pcm_secure and (a.parent_auth_after_pcm or a.initial_parent_interval_us==20000):
        p.error('--pcm-secure excludes post-PCM authentication and initial20ms parent')
    if parent_auth and (not a.pcm_session or a.pcm_recovery or (a.pcm_restart and not (a.pcm_timed_restart or a.pcm_retained_restart)) or a.pcm_reconfigure or a.pcm_period_switch or a.pcm_20ms_experiment or a.hci_fragment_probe or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node):
        p.error('parent authentication requires single baseline PCM and excludes recovery/reconfiguration/fault fixtures')
    if a.pcm_period_switch and (not a.pcm_reconfigure or not a.pcm_session or a.pcm_20ms_experiment):
        p.error('--pcm-period-switch requires normal PCM reconfiguration and excludes fixed20ms')
    if a.pcm_period_switch and a.pcm_duration_ms is not None and a.pcm_duration_ms%20:
        p.error('period-switch per-stream duration must be divisible by20ms')
    if a.pcm_stop_cancel and (not a.pcm_session or not a.pcm_restart or a.pcm_recovery or a.pcm_reconfigure or
        a.pcm_period_switch or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node or (a.iob_media_update and not a.pcm_body_media_update)):
        p.error('--pcm-stop-cancel requires isolated normal PCM STOP/START and excludes recovery/parameter-update/fault fixtures')
    if a.pcm_stop_sink_delay_us is not None and not a.pcm_stop_sink_node:p.error('--pcm-stop-sink-delay-us requires --pcm-stop-sink-node')
    if a.pcm_stop_sink_node:
        if (not a.pcm_session or not a.pcm_restart or a.pcm_stop_cancel or a.pcm_recovery or a.pcm_reconfigure or
            a.pcm_period_switch or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node or a.iob_media_update or a.pcm_start_hold_node):
            p.error('--pcm-stop-sink-node requires isolated normal DRAIN/START without other fault/update fixtures')
        if a.pcm_stop_sink_delay_us is None:a.pcm_stop_sink_delay_us=120000
        if not 100000<a.pcm_stop_sink_delay_us<=500000 or a.pcm_stop_sink_delay_us%1000:p.error('STOP sink delay requires101..500 whole milliseconds')
    if a.pcm_reconfigure and (not a.pcm_session or a.pcm_restart or a.pcm_recovery or a.pcm_20ms_experiment or a.initial_parent_interval_us==20000 or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node or a.hci_fragment_probe):
        p.error('--pcm-reconfigure requires baseline10ms PCM and excludes recovery/other fixtures')
    if a.iob_open_lead_events is not None and not (a.service_channel and a.pcm_session):p.error('--iob-open-lead-events requires service-channel PCM')
    if a.initial_parent_interval_us is not None and not a.pcm_session:p.error('--initial-parent-interval-us requires PCM')
    if a.initial_parent_interval_us==20000 and (a.pcm_restart or a.pcm_stop_node or a.pcm_fail_node or a.pcm_media_loss_node or a.hci_fragment_probe):p.error('initial20ms parent experiment excludes other failure/restart fixtures')
    if a.startup_policy=='ready-gate' and not a.pcm_session:p.error('--startup-policy ready-gate requires PCM')
    if a.parent_timeout_ms is not None and not a.control_node:p.error('--parent-timeout-ms requires --control-node')
    if a.pcm_20ms_experiment and not a.pcm_session:p.error('--pcm-20ms-experiment requires --pcm-session')
    if a.pcm_source_5ms_lead and not a.pcm_20ms_experiment:p.error('--pcm-source-5ms-lead requires --pcm-20ms-experiment')
    if a.pcm_20ms_experiment and a.pcm_duration_ms is not None and a.pcm_duration_ms%20:p.error('20ms candidate duration must be divisible by20ms')
    if a.pcm_duration_ms is not None:
        if not a.pcm_session or not 1000<=a.pcm_duration_ms<=86400000 or a.pcm_duration_ms%10:
            p.error('--pcm-duration-ms requires PCM and1000..86400000ms in10ms units')
        if (a.pcm_restart and not (a.pcm_timed_restart or a.pcm_retained_restart)) or a.pcm_stop_node or a.pcm_fail_node or a.hci_fragment_probe:
            p.error('explicit duration excludes restart/stop/acquisition/fragment fixtures')
    if a.pcm_media_loss_node and (not a.pcm_recovery or a.pcm_restart or a.pcm_stop_node or a.pcm_fail_node or a.hci_fragment_probe or (a.pcm_duration_ms is not None and a.pcm_duration_ms<3000)):
        p.error('media loss requires recovery and>=3000ms duration; excludes restart/stop/acquisition/fragment fixtures')
    if a.pcm_recovery and not a.pcm_session:p.error('--pcm-recovery requires --pcm-session')
    if a.pcm_playout_tracking and not a.pcm_session:p.error('--pcm-playout-tracking requires --pcm-session')
    if a.pcm_playout_tracking and a.pcm_period_switch:p.error('--pcm-playout-tracking currently requires a fixed-period session')
    if a.pcm_receive_budget and (not a.pcm_service_timing or a.pcm_playout_tracking or a.pcm_period_switch):
        p.error('--pcm-receive-budget requires service timing and excludes arrival tracking/period-switch fixtures')
    if a.pcm_recovery and a.hci_fragment_probe:p.error('--pcm-recovery excludes fragment injection')
    if a.pcm_stop_node and (not a.pcm_recovery or a.pcm_restart):p.error('--pcm-stop-node requires --pcm-recovery and excludes --pcm-restart')
    if bool(a.pcm_fail_node)!=(a.pcm_fail_after is not None):p.error('--pcm-fail-node and --pcm-fail-after are required together')
    if a.pcm_fail_node and (not a.pcm_recovery or a.pcm_restart or a.pcm_stop_node):p.error('acquisition failure requires recovery and excludes restart/stop fixtures')
    if a.pcm_restart and not a.pcm_session:p.error('--pcm-restart requires --pcm-session')
    if a.hci_fragment_probe and not a.pcm_session:p.error('--hci-fragment-probe requires --pcm-session')
    if a.pcm_session and not a.service_channel: p.error('--pcm-session requires --service-channel')
    if (a.pcm_prefill or a.pcm_source_stall) and not a.pcm_pdu: p.error('PCM source options require --pcm-pdu')
    if a.service_db and not a.control_node: p.error('--service-db requires --control-node')
    if a.pcm_pdu and (not a.iob_establish or a.iob_parent_loss or a.live_map_update or a.map_update): p.error('--pcm-pdu requires --iob-establish and separate map/parent-loss campaigns')
    if a.live_map_update and (not a.iob_establish or a.map_update or a.iob_parent_loss): p.error("--live-map-update requires --iob-establish and excludes pre-start map update/parent loss")
    if a.map_update and not a.control_node: p.error('--map-update requires --control-node')
    if a.require_map_transaction and not a.control_node: p.error('--require-map-transaction requires --control-node')
    if a.iob_parent_loss and not a.iob_establish: p.error('--iob-parent-loss requires --iob-establish')
    if a.iob_establish and not a.control_node: p.error('--iob-establish requires --control-node')
    if a.native_timing_profile!='baseline' and not a.native_config_audit: p.error('--native-timing-profile requires --native-config-audit')
    if a.native_config_audit and not a.repair_probe: p.error('--native-config-audit requires --repair-probe')
    if a.resource_audit and not a.repair_probe: p.error('--resource-audit requires --repair-probe')
    if a.control_node and a.repair_probe: p.error('--control-node is a formal component entry, not a repair probe')
    if a.sle_only_boot and not a.control_node:p.error('--sle-only-boot requires an explicit control node')
    if Path(a.name).name!=a.name or a.name in ('.','..'): p.error('new directory name required')
    artifact_root=(a.artifact_root or ROOT/'artifacts/ws63-audio').resolve()
    if artifact_root!=ROOT/'artifacts/ws63-audio' and not (len(artifact_root.parts)>=3 and artifact_root.is_relative_to(Path('/tmp'))):
        p.error('--artifact-root must be the repository audio artifacts directory or a /tmp child')
    out=artifact_root/a.name; out.mkdir(parents=True,exist_ok=False)
    # Keep the driver invocation even when an ABI/build/link audit later fails.
    # `command` below remains the SDK subprocess, not this driver's argv.
    driver_command={'argv':[sys.executable,*sys.argv],'cwd':str(Path.cwd().resolve())}
    (out/'driver-command.json').write_text(json.dumps(driver_command,indent=2)+'\n')
    if a.pcm_session:audit_pcm_host_stack_inputs(out/'host-stack-abi')
    if parent_auth:
        # Existing pinned ABI audit owns these hashes; fail closed on new libraries.
        from audit_service_abi import HOST_LIB, HOST_PIN, COMMON_LIB, COMMON_PIN, LIB, PIN
        inputs = {str(path): pin for path,pin in ((HOST_LIB,HOST_PIN),(COMMON_LIB,COMMON_PIN),(LIB,PIN))}
        if any(hashlib.sha256(Path(path).read_bytes()).hexdigest()!=pin for path,pin in inputs.items()):
            raise RuntimeError('Parent security ABI changed; re-audit before building')
        (out/'parent-auth-abi.json').write_text(json.dumps(inputs,indent=2)+'\n')
    provenance=repository_state()
    if a.service_config and not a.service_properties: p.error('--service-config requires --service-properties')
    if a.service_channel and (not a.service_config or not a.control_node or a.iob_establish or a.map_update):
        p.error('--service-channel requires --control-node and --service-config; excludes --iob-establish/--map-update')
    if a.service_properties and not a.service_db: p.error('--service-properties requires --service-db')
    native_config=not a.repair_probe or a.native_config_audit
    overlay=prepare(out/'controller-overlay',standard_llcp=not a.repair_probe,native_config=native_config,
                    parent_crypto=parent_auth,rx_event_observation=a.pcm_1440_session,cancel_source=a.native_cancel_source,tx_mcs=a.pcm_tx_mcs or a.vendor_ft2_p0,period_cost=a.native_period_cost,acb_timeout=a.native_acb_timeout,
                    vendor_b0_tx_length=a.vendor_b0_tx_length,query_media=a.query_media,vendor_turn=a.vendor_turn)
    host_overlay=prepare_host(out/'host-overlay') if not a.repair_probe else None
    if a.vendor_ac1 or a.vendor_ac2 or a.pcm_gfsk2m_ac1:
        # prepare_host pins the source archive. Verify the five particular
        # unchanged objects too (archive headers include timestamps).
        from prepare_overlay import HOST_LIB
        for obj in ('gle_sm_ui', 'gle_sm_proc', 'gle_sm_cmd', 'sapi_gle_secu_manager', 'uapi_gle_secu_manager'):
            def member(path):
                return subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',path,obj+'.c.obj'])
            original=member(HOST_LIB)
            if not original or member(host_overlay)!=original:
                raise RuntimeError('Protected suite Host ABI drift: '+obj)
    component=ROOT/'src/application/ws63/ws63_audio'
    shutil.copytree(component,out/'source')
    shutil.copytree(Path(__file__).parent,out/'tools',ignore=shutil.ignore_patterns('__pycache__'))
    sdk=ROOT/'src'; venv=Path('/home/sanchuanhehe/.hs-fbb/venv/bin')
    env=dict(os.environ,WS63_AUDIO='1',WS63_ISO_PROBE='0',WS63_AUDIO_REPAIR_PROBE='0',
             WS63_AUDIO_BGTP_OVERLAY=str(overlay),WS63_AUDIO_HOST_OVERLAY=str(host_overlay or ''),
             WS63_AUDIO_CONTROL_NODE=str(a.control_node or 0),WS63_AUDIO_NATIVE_CONFIG=str(int(native_config)),CCACHE_DISABLE='1')
    env['WS63_AUDIO_LIVE_MAP_UPDATE']=str(int(a.live_map_update))
    env['WS63_AUDIO_SLE_ONLY_BOOT']=str(int(a.sle_only_boot))
    env['WS63_AUDIO_SERVICE_DB']=str(int(a.service_db))
    env['WS63_AUDIO_SERVICE_CONFIG']=str(int(a.service_config))
    env['WS63_AUDIO_SERVICE_CHANNEL']=str(int(a.service_channel))
    env['WS63_AUDIO_PCM_20MS_EXPERIMENT']=str(int(a.pcm_20ms_experiment))
    env['WS63_AUDIO_PCM_SOURCE_5MS_LEAD']=str(int(a.pcm_source_5ms_lead))
    env['WS63_AUDIO_PARENT_AUTH']=str(int(parent_auth))
    env['WS63_AUDIO_PARENT_FRESH_PAIR']=str(int(a.parent_fresh_pair))
    env['WS63_AUDIO_PCM_SECURE']=str(int(a.pcm_secure))
    env['WS63_AUDIO_PCM_GFSK2M_DIAG']=str(int(a.pcm_gfsk2m))
    env['WS63_AUDIO_PCM_GFSK2M_AC1']=str(int(a.pcm_gfsk2m_ac1))
    env['WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL']=str(int(a.pcm_gfsk2m_stop_journal))
    env['WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE']=str(int(a.pcm_crypto_identity_cache))
    env['WS63_AUDIO_PCM_PSK4M']=str(int(a.pcm_psk4m))
    env['WS63_AUDIO_PCM_1440_POOL']=str(int(a.pcm_1440_pool))
    env['WS63_AUDIO_PCM_1440_SESSION']=str(int(a.pcm_1440_session))
    env['WS63_AUDIO_PCM_1440_WIDE_EVENT']=str(int(a.pcm_1440_wide_event))
    env['WS63_AUDIO_PCM_1440_EVENT_MARGIN']=str({'first':1,'second':2}.get(a.pcm_1440_event_margin,0))
    env['WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS']=str(a.pcm_1440_first_margin_ticks or 0)
    env['WS63_AUDIO_PCM_GPIO_TRACE']=str(int(a.pcm_gpio_trace))
    env['WS63_AUDIO_PCM_LAYOUT_CAPTURE']=str(int(a.pcm_layout_capture))
    env['WS63_AUDIO_PCM_TX_PREFIX_MARKER']=str(int(a.pcm_tx_prefix_marker))
    env['WS63_AUDIO_PCM_TX_ENVELOPE']=str(int(a.pcm_tx_envelope))
    env['WS63_AUDIO_PCM_RX_ENVELOPE']=str(int(a.pcm_rx_envelope))
    env['WS63_AUDIO_PCM_TX_ALIGN4']=str(int(a.pcm_tx_align4))
    env['WS63_AUDIO_PCM_TX_UNALIGNED_PROBE']=str(int(a.pcm_tx_unaligned_probe))
    env['WS63_AUDIO_PCM_BODY_HOST_US']='' if a.pcm_body_host_budget_us is None else str(a.pcm_body_host_budget_us)
    env['WS63_AUDIO_PCM_PRE_TX_INGRESS']=str(int(a.pcm_pre_tx_ingress))
    env['WS63_AUDIO_PCM_POST_TX_COST']=str(int(a.pcm_post_tx_cost))
    env['WS63_AUDIO_PCM_SOURCE_HANDOFF']=str(int(a.pcm_source_handoff))
    env['WS63_AUDIO_PCM_HOST_CONTINUATION']=str(int(a.pcm_host_continuation))
    env['WS63_AUDIO_PCM_BODY_DUE_FIRST']=str(int(a.pcm_body_due_first))
    env['WS63_AUDIO_PCM_CLIENT_RADIO_ROLE']=str({'G':1,'T':2}.get(a.pcm_client_radio_role,0))
    env['WS63_AUDIO_PCM_RELAY_SOURCE']=str(int(a.pcm_relay_source))
    env['WS63_AUDIO_PCM_SOURCE_OWNER']=str(int(a.pcm_source_owner))
    env['WS63_AUDIO_PCM_SOURCE_PRIORITY']=str(int(a.pcm_source_priority))
    env['WS63_AUDIO_PCM_BODY_CONTROL_SERVICE']=str(int(a.pcm_body_control_service))
    env['WS63_AUDIO_PCM_TX_BLOCK_START']=str(int(a.pcm_tx_block_start))
    env['WS63_AUDIO_PCM_RX_CHECKED_COPY']=str(int(a.pcm_rx_checked_copy))
    env['WS63_AUDIO_PCM_RX_HANDOFF_COPY']=str(int(a.pcm_rx_handoff_copy))
    env['WS63_AUDIO_PCM_TX_CHECKED_COPY']=str(int(a.pcm_tx_checked_copy))
    env['WS63_AUDIO_VENDOR_FT2_P0']=str(int(a.vendor_ft2_p0))
    env['WS63_AUDIO_PCM_TX_MCS_FROM_SED']=str(int(a.pcm_tx_mcs or a.vendor_ft2_p0))
    env['WS63_AUDIO_PCM_FAULT_LIVE']=str(int(a.pcm_fault_live))
    env['WS63_AUDIO_NATIVE_EVENT_SOURCE']=str(int(a.native_event_source))
    env['WS63_AUDIO_NATIVE_PREP_SRAM']=str(int(a.native_prepare_sram))
    env['WS63_AUDIO_SUBMIT_SRAM']=str(int(a.pcm_submit_sram))
    env['WS63_AUDIO_SUBMIT_O2']=str(int(a.pcm_submit_o2))
    env['WS63_AUDIO_NATIVE_PERIOD_COST']=str(int(a.native_period_cost))
    env['WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK']=str(int(a.native_period_irq_clock))
    env['WS63_AUDIO_NATIVE_ACB_TIMEOUT']=str(int(a.native_acb_timeout))
    env['WS63_AUDIO_PCM_IRQ_QUEUE']=str(int(a.pcm_irq_queue))
    env['WS63_AUDIO_PCM_IRQ_IOB_SPAN']=str(int(a.pcm_irq_iob_span))
    env['WS63_AUDIO_PCM_RELAY_READY_PRIORITY']=str(int(a.pcm_relay_ready_priority))
    env['WS63_AUDIO_PCM_TX_NATIVE_FRONTIER']=str(int(a.pcm_tx_native_frontier))
    env['WS63_AUDIO_PCM_READY_PROJECT']=str(int(a.pcm_ready_project))
    env['WS63_AUDIO_PCM_TX_IRQ_COST']=str(int(a.pcm_tx_irq_cost))
    env['WS63_AUDIO_PCM_SERVICE_TIMING']=str(int(a.pcm_service_timing))
    env['WS63_AUDIO_PCM_BODY_TRANSPORT']=str(int(a.pcm_body_transport))
    env['WS63_AUDIO_PCM_BODY_PERIODIC']=str(int(a.pcm_body_periodic))
    env['WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK']=str(int(a.pcm_rx_controller_clock))
    env['WS63_AUDIO_PCM_RX_LAST_GOOD']=str(int(a.pcm_rx_last_good))
    env['WS63_AUDIO_PCM_RX_LAST_GOOD_COMPOSED']=str(int(retention_composed))
    env['WS63_AUDIO_NATIVE_CANCEL_SOURCE']=str(int(a.native_cancel_source))
    env['WS63_AUDIO_PCM_RX_CLOCK_BUDGET']=str(int(a.pcm_rx_clock_budget))
    env['WS63_AUDIO_PCM_RX_CLOCK_TRACE']=str(int(a.pcm_rx_clock_trace))
    env['WS63_AUDIO_PCM_BODY_PSK4M']=str(int(a.pcm_body_psk4m))
    env['WS63_AUDIO_PCM_BODY_RESTART']=str(int(a.pcm_body_restart))
    env['WS63_AUDIO_PCM_TX_PRESSURE']=str(int(a.pcm_tx_pressure))
    env['WS63_AUDIO_PCM_SOURCE_BUDGET']=str(int(a.pcm_source_budget))
    env['WS63_AUDIO_PCM_SOURCE_JOBS']=str(int(a.pcm_source_jobs))
    env['WS63_AUDIO_PCM_POST_PHASES']=str(int(a.pcm_post_phases))
    env['WS63_AUDIO_PCM_TX_RESERVE']=str(int(a.pcm_tx_reserve))
    env['WS63_AUDIO_PCM_SOURCE_SLACK']=str(int(a.pcm_source_slack))
    env['WS63_AUDIO_PCM_SOURCE_TRACE_DEFER']=str(int(a.pcm_source_trace_defer))
    env['WS63_AUDIO_PCM_IDLE_TIMEOUT']=str(int(a.pcm_idle_timeout))
    env['WS63_AUDIO_PCM_CORE_DISPATCH']=str(int(a.pcm_core_dispatch))
    env['WS63_AUDIO_PCM_PRECLAIM_TRACE']=str(int(a.pcm_preclaim_trace))
    env['WS63_AUDIO_PCM_PRECLAIM_IRQ']=str(int(a.pcm_preclaim_irq))
    env['WS63_AUDIO_PCM_SOURCE_TIMER']=str(int(a.pcm_source_timer))
    env['WS63_AUDIO_PCM_SOURCE_WAKE_ONCE']=str(int(a.pcm_source_wake_once))
    env['WS63_AUDIO_PCM_SOURCE_PREPARE']=str(int(a.pcm_source_prepare))
    env['WS63_AUDIO_PCM_HOST_SOURCE_CLAIM']=str(int(a.pcm_host_source_claim))
    env['WS63_AUDIO_PCM_HOST_SOURCE_EARLY']=str(int(a.pcm_host_source_early))
    env['WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX']=str(int(a.pcm_claim_before_root_rx))
    env['WS63_AUDIO_PCM_SOURCE_AFTER_LLCP']=str(int(a.pcm_source_after_llcp))
    env['WS63_AUDIO_PCM_SOURCE_AFTER_AUTH']=str(int(a.pcm_source_after_auth))
    env['WS63_AUDIO_PCM_CHANNEL_TAIL_RX']=str(int(a.pcm_channel_tail_rx))
    env['WS63_AUDIO_SYSTEM_NMI']=str(int(a.pcm_system_nmi))
    env['WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS']=str(int(a.pcm_runtime_irq_totals))
    env['WS63_AUDIO_PCM_HOST_WALL']=str(int(a.pcm_host_wall))
    env['WS63_AUDIO_PCM_TX_CUTOFF_TRACE']=str(int(a.pcm_tx_cutoff_trace))
    env['WS63_AUDIO_PCM_RX_WAKE_DRAIN']=str(int(a.pcm_rx_wake_drain))
    env['WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER']=str(int(a.pcm_rx_queued_wake_defer))
    env['WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER']=str(int(a.pcm_relay_submit_defer))
    env['WS63_AUDIO_PCM_HOST_DEADLINE_DEFER']=str(int(a.pcm_host_deadline_defer))
    env['WS63_AUDIO_PCM_RETIRED_PACING']=str(int(a.pcm_retired_output_pacing))
    env['WS63_AUDIO_PCM_RX_AFTER_LLCP']=str(int(a.pcm_rx_after_llcp))
    env['WS63_AUDIO_PCM_IDLE_CANCEL_OBSERVATION']=str(int(a.native_cancel_source and idle_timeout_version==1))
    env['WS63_AUDIO_PCM_DEFER_SOURCE_ARM']=str(int(a.pcm_defer_source_arm))
    env['WS63_AUDIO_PCM_PUBLISH_ATOMIC']=str(int(a.pcm_publish_atomic))
    env['WS63_AUDIO_PCM_TX_CONTROLLER_FIRST']=str(int(a.pcm_tx_controller_first))
    env['WS63_AUDIO_PCM_TX_CLOCK_FALLBACK']=str(int(a.pcm_tx_clock_fallback))
    env['WS63_AUDIO_PCM_INTERNAL_HANDOFF']=str(int(a.pcm_internal_handoff))
    env['WS63_AUDIO_PCM_PREPARED_TX_FIRST']=str(int(a.pcm_prepared_tx_first))
    env['WS63_AUDIO_PCM_BODY_TASK_SERVICE']=str(int(a.pcm_body_task_service))
    env['WS63_AUDIO_PCM_R1_FAILURES']=str(int(a.pcm_r1_failures))
    env['WS63_AUDIO_PCM_HOST_STAGES']=str(int(a.pcm_host_stages))
    env['WS63_AUDIO_PCM_HOST_HISTORY']=str(int(a.pcm_host_history))
    env['WS63_AUDIO_PCM_DUE_GUARD_TRACE']=str(int(a.pcm_due_guard_trace))
    env['WS63_AUDIO_PCM_CONTROL_DUE']=str(int(a.pcm_control_due))
    env['WS63_AUDIO_PCM_RESPONSE_PRIORITY']=str(int(a.pcm_response_priority))
    env['WS63_AUDIO_PCM_RELAY_BUDGET']=str(int(a.pcm_relay_budget))
    env['WS63_AUDIO_PCM_KERNEL_CONTEXT']=str(int(a.pcm_kernel_context))
    env['WS63_AUDIO_PCM_SCHEDULE_TRACE']=str(int(a.pcm_schedule_trace))
    env['WS63_AUDIO_PCM_DUE_SERVICE']=str(int(a.pcm_due_service))
    env['WS63_AUDIO_PCM_DUE_SERVICE_STAGE']=a.pcm_due_service_stage or ''
    env['WS63_AUDIO_PCM_DUE_PRIORITY']=str(int(a.pcm_due_priority))
    env['WS63_AUDIO_PCM_CHANNEL_DUE']=str(int(a.pcm_channel_due))
    env['WS63_AUDIO_PCM_RX_TASK_DISPATCH']=str(int(a.pcm_rx_task_dispatch))
    env['WS63_AUDIO_PCM_DUE_AFTER_SOURCE']=str(int(a.pcm_due_after_source))
    env['WS63_AUDIO_PCM_DUE_BEFORE_SOURCE']=str(int(a.pcm_due_before_source))
    env['WS63_AUDIO_PCM_SUBMIT_DRAIN']=str(int(a.pcm_submit_drain))
    env['WS63_AUDIO_PCM_CLOCK_CAPTURE']=str(int(a.pcm_clock_failure_capture))
    env['WS63_AUDIO_PCM_CLOCK_DEADLINE']=str(int(a.pcm_clock_deadline))
    env['WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE']=str(int(a.pcm_controller_clock_capture))
    env['WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE']=str(int(a.pcm_controller_clock_use))
    env['WS63_AUDIO_IOB_PARAMETERS']=str(int(a.iob_parameters))
    env['WS63_AUDIO_IOB_UPDATE_EMPTY']=str(int(a.iob_update_empty))
    env['WS63_AUDIO_IOB_MEDIA_UPDATE']=str(int(a.iob_media_update))
    env['WS63_AUDIO_PCM_TX_REJECT_COST']=str(int(a.pcm_tx_reject_cost))
    env['WS63_AUDIO_PCM_INPUT_SINGLE_LOCK']=str(int(a.pcm_input_single_lock))
    env['WS63_AUDIO_PCM_BODY_MEDIA_UPDATE']=str(int(a.pcm_body_media_update))
    env['WS63_AUDIO_IOB_RUNTIME_EXERCISE']=str(int(a.iob_runtime_exercise))
    env['WS63_AUDIO_PCM_RECEIVE_CACHE_MS']=str(a.pcm_receive_cache_ms or 0)
    env['WS63_AUDIO_IOB_RETIRED_TRACE']=str(int(a.iob_retired_trace))
    env['WS63_AUDIO_IOB_PARAMETER_TIMING']=str(int(a.iob_parameter_timing))
    env['WS63_AUDIO_PCM_ZERO_TRACE']=str(int(a.pcm_zero_trace or a.pcm_default_zero_trace))
    env['WS63_AUDIO_PCM_DEFAULT_ZERO_TRACE']=str(int(a.pcm_default_zero_trace))
    env['WS63_AUDIO_PCM_RX_ENTRY']=str(int(a.pcm_rx_entry))
    env['WS63_AUDIO_PCM_RX_ADMISSION_TRACE']=str(int(a.pcm_rx_admission_trace))
    env['WS63_AUDIO_IOB_PARAMETER_PHASE_MS']=str(a.iob_diagnostic_phase_ms or 0)
    env['WS63_AUDIO_PCM_WRONG_KEY_ROLE']='' if a.pcm_wrong_key_role is None else str(a.pcm_wrong_key_role)
    env['WS63_AUDIO_PCM_SESSION']=str(int(a.pcm_session))
    env['WS63_AUDIO_PCM_PLAYOUT_TRACKING']=str(int(a.pcm_playout_tracking))
    env['WS63_AUDIO_PCM_RECEIVE_BUDGET']=str(int(a.pcm_receive_budget))
    env['WS63_AUDIO_PCM_LATE_COMPLETE']=str(int(a.pcm_late_complete))
    env['WS63_AUDIO_PCM_TX_ONLY_FLUSH']=str(int(a.pcm_tx_only_flush))
    env['WS63_AUDIO_PCM_LATE_RESPONSE_US']=str(a.pcm_late_response_us if a.pcm_late_complete else 0)
    env['WS63_AUDIO_PCM_LATE_CLOCK_ERROR_US']=str(a.pcm_late_clock_error_us if a.pcm_late_complete else 0)
    env['WS63_AUDIO_STARTUP_POLICY']=a.startup_policy
    env['WS63_AUDIO_PCM_RECOVERY']=str(int(a.pcm_recovery))
    env['WS63_AUDIO_PCM_MEDIA_LOSS_NODE']=str(a.pcm_media_loss_node or 0)
    env['WS63_AUDIO_PCM_STOP_NODE']=str(a.pcm_stop_node or 0)
    env['WS63_AUDIO_PCM_FAIL_NODE']=str(a.pcm_fail_node or 0)
    env['WS63_AUDIO_PCM_FAIL_AFTER']=str(a.pcm_fail_after if a.pcm_fail_after is not None else -1)
    env['WS63_AUDIO_PCM_RETAINED_RESTART']=str(int(a.pcm_retained_restart))
    env['WS63_AUDIO_PCM_RESTART']=str(int(a.pcm_restart))
    env['WS63_AUDIO_PCM_STOP_CANCEL']=str(int(a.pcm_stop_cancel))
    env['WS63_AUDIO_PCM_NORMAL_STOP']=str(int(a.pcm_normal_stop))
    env['WS63_AUDIO_PCM_STOP_SLOW_NODE']=str(a.pcm_stop_sink_node or 0)
    env['WS63_AUDIO_PCM_STOP_SLOW_US']=str(a.pcm_stop_sink_delay_us or 0)
    env['WS63_AUDIO_PCM_TIMED_RESTART']=str(int(a.pcm_timed_restart))
    env['WS63_AUDIO_PCM_AUTH_BUDGET']=str(int(a.pcm_auth_budget))
    env['WS63_AUDIO_PCM_CORE_SCAN']=str(int(a.pcm_core_scan))
    env['WS63_AUDIO_PCM_COLD_CONTROL']=str(int(a.pcm_cold_control))
    env['WS63_AUDIO_PCM_BASELINE_JOURNAL']=str(int(a.pcm_baseline_journal))
    env['WS63_AUDIO_DEVICE_DISCOVERY']=str(int(a.device_discovery))
    env['WS63_AUDIO_DEVICE_CONNECT']=str(int(a.device_connect))
    env['WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU']=str(int(a.query_responder_passive_mtu))
    env['WS63_AUDIO_QUERY_SOURCE_CONFIG']=str(int(a.query_source_config))
    env['WS63_AUDIO_QUERY_PEER_SOURCE']=str(int(a.query_peer_source))
    env['WS63_AUDIO_QUERY_PEER_CONTROL']=str(int(a.query_peer_control))
    env['WS63_AUDIO_QUERY_MEDIA']=str(int(a.query_media))
    env['WS63_AUDIO_QUERY_RESTART']=str(int(a.query_restart))
    env['WS63_AUDIO_VENDOR_TURN']=str(int(a.vendor_turn))
    env['WS63_AUDIO_VENDOR_CHILD_MAP']=str(int(a.vendor_child_map))
    env['WS63_AUDIO_VENDOR_TX_PD']=str(int(a.vendor_tx_pd))
    env['WS63_AUDIO_VENDOR_B2_MAP']=str(int(a.vendor_b2_map))
    env['WS63_AUDIO_VENDOR_INSTALL_CHECK']=str(int(a.vendor_install_check))
    env['WS63_AUDIO_VENDOR_LINK_CHECK']=str(int(a.vendor_link_check))
    env['WS63_AUDIO_VENDOR_IV_LAST']=str(int(a.vendor_iv_last))
    env['WS63_AUDIO_VENDOR_TX_RETIRE']=str(int(a.vendor_tx_retire))
    env['WS63_AUDIO_VENDOR_RXPD_WINDOW']=str(int(a.vendor_rxpd_window))
    env['WS63_AUDIO_VENDOR_AC1']=str(int(a.vendor_ac1))
    env['WS63_AUDIO_VENDOR_AC2']=str(int(a.vendor_ac2))
    env['WS63_AUDIO_VENDOR_PARENT_IV']=str(int(a.vendor_parent_iv))
    env['WS63_AUDIO_VENDOR_CCM_SELECTOR']=str(int(a.vendor_ccm_selector))
    env['WS63_AUDIO_VENDOR_RX_GUARD']=str(int(a.vendor_rx_guard))
    env['WS63_AUDIO_VENDOR_RECEIPT']=str(int(a.vendor_receipt))
    env['WS63_AUDIO_VENDOR_BMIC_INPUT']=str(int(a.vendor_bmic_input))
    env['WS63_AUDIO_VENDOR_FLUSH_FIRST']=str(int(a.vendor_flush_first))
    env['WS63_AUDIO_PARENT_PROTECTION_PROBE']=str(int(a.parent_protection_probe))
    env['WS63_AUDIO_VENDOR_RX_BASE']=str(int(a.vendor_rx_base))
    env['WS63_AUDIO_QUERY_NATIVE_PARENT']=str(int(a.query_native_parent))
    env['WS63_AUDIO_QUERY_NATIVE_AUTH']=str(int(a.query_native_auth))
    env['WS63_AUDIO_QUERY_NATIVE_OPEN']=str(int(a.query_native_open))
    env['WS63_AUDIO_QUERY_VENDOR_CONTEXT']=str(int(a.query_vendor_context))
    env['WS63_AUDIO_VENDOR_INSTALL']=str(int(a.query_vendor_install))
    env['WS63_AUDIO_VENDOR_B0_TX_LENGTH']=str(int(a.vendor_b0_tx_length))
    env['WS63_AUDIO_VENDOR_B0_PROBE']=str(int(a.vendor_b0_probe))
    env['WS63_AUDIO_VENDOR_B2_PROBE']=str(int(a.vendor_b2_probe))
    env['WS63_AUDIO_QUERY_RESPONDER']=str(int(a.query_responder))
    env['WS63_AUDIO_DEVICE_SERVER']=str(int(a.device_server))
    env['WS63_AUDIO_DEVICE_SERVER_PEER']=a.device_server_peer or ''
    env['WS63_AUDIO_DEVICE_SERVER_ADDRESS']=a.device_server_address or ''
    env['WS63_AUDIO_PEER_DISCOVERY']=str(int(dynamic_peer))
    env['WS63_AUDIO_PEER_SESSION']=str(int(a.peer_session))
    env['WS63_AUDIO_PCM_PENDING_START_RX']=str(int(a.pcm_pending_start_rx))
    env['WS63_AUDIO_PCM_START_HOLD']=str(int(bool(a.pcm_start_hold_node)))
    env['WS63_AUDIO_PCM_START_HOLD_US']=str(a.pcm_start_hold_us if a.pcm_start_hold_node==a.control_node else 0)
    env['WS63_AUDIO_PCM_RECONFIGURE']=str(int(a.pcm_reconfigure))
    env['WS63_AUDIO_PCM_PERIOD_SWITCH']=str(int(a.pcm_period_switch))
    env['WS63_AUDIO_PCM_DURATION_MS']=str(a.pcm_duration_ms or 0)
    env['WS63_AUDIO_IOB_OPEN_LEAD_EVENTS']=str(a.iob_open_lead_events or 40)
    env['WS63_AUDIO_INITIAL_PARENT_US']=str(a.initial_parent_interval_us or 10000)
    env['WS63_AUDIO_PARENT_TIMEOUT_MS']=str(a.parent_timeout_ms or 5000)
    env['WS63_AUDIO_HCI_FRAGMENT_PROBE']=str(int(a.hci_fragment_probe))
    env['WS63_AUDIO_SERVICE_PROPERTIES']=str(int(a.service_properties))
    env['WS63_AUDIO_PCM_PREFILL']=str(int(a.pcm_prefill))
    env['WS63_AUDIO_PCM_SOURCE_STALL']=str(int(a.pcm_source_stall))
    env['WS63_AUDIO_PCM_PDU']=str(int(a.pcm_pdu))
    env['WS63_AUDIO_MAP_UPDATE']=str(int(a.map_update))
    env['WS63_AUDIO_IOB_ESTABLISH']=str(int(a.iob_establish))
    env['WS63_AUDIO_IOB_PARENT_LOSS']=str(int(a.iob_parent_loss))
    prefix='ws63-audio'; marker=b'ws63-audio-m0-candidate-1'
    if a.repair_probe:
        from make_repair_probe import generate, RESOURCE_FIRMWARE, CONFIG_FIRMWARE, TIMING_FIRMWARE
        source=out/'iso_probe_native.c'; generate(ROOT,source,resources=a.resource_audit,native_config=a.native_config_audit,timing_profile=a.native_timing_profile)
        for old in ('iso_probe.c','ws63_iob_rx.c','ws63_iob_rx.h','ws63_imb_rx.c','ws63_imb_rx.h'):
            shutil.copy2(sdk/'application/ws63/ws63_liteos_application'/old,out/old)
        env.update(WS63_AUDIO='0',WS63_ISO_PROBE='1',WS63_AUDIO_REPAIR_PROBE='1',WS63_AUDIO_PROBE_SOURCE=str(source))
        prefix='iso-probe'; marker=b'ws63-iso-probe-fedora-r41native-'
        if a.resource_audit: marker=f'ws63-iso-probe-fedora-{RESOURCE_FIRMWARE}-'.encode()
        if a.native_config_audit:
            firmware=CONFIG_FIRMWARE if a.native_timing_profile=='baseline' else TIMING_FIRMWARE
            marker=f'ws63-iso-probe-fedora-{firmware}-'.encode()
    env['PATH']=str(venv)+os.pathsep+env['PATH']
    command=[str(venv/'python3'),'build.py','ws63-liteos-app','-j8','-nhso','-release']
    # SDK archives are updated in-place with ar; removed SOURCES can otherwise
    # remain as stale members (e.g. iso_probe/ws63_imb_rx) in a different entry.
    generated=sdk/'output/ws63/acore/ws63-liteos-app/application/ws63/ws63_liteos_application/libws63_liteos_app.a'
    generated.unlink(missing_ok=True)
    cmake_stamp=sdk/'output/ws63/acore/ws63-liteos-app/cmake_command.txt'
    cmake_stamp.unlink(missing_ok=True)  # environment selectors are not in the SDK's command cache key
    started=time.time()
    with (out/'build.log').open('w') as log:
        result=subprocess.run(command,cwd=sdk,env=env,stdout=log,stderr=subprocess.STDOUT)
    cmake_stamp.unlink(missing_ok=True)  # next ordinary/probe build must reconfigure too
    if result.returncode:
        print((out/'build.log').read_text()[-7000:]); return result.returncode
    base=sdk/'output/ws63/acore/ws63-liteos-app'
    raw=base/'ws63-liteos-app.bin'; signed=base/'ws63-liteos-app-sign.bin'
    if signed.stat().st_mtime < started or marker not in raw.read_bytes():
        raise RuntimeError('stale image or missing audio marker')
    if not a.repair_probe and b'ws63-iso-probe-fedora-' in raw.read_bytes(): raise RuntimeError('probe linked into formal audio entry')
    if a.control_node and f'ws63-audio-control-node-{a.control_node}'.encode() not in raw.read_bytes():
        raise RuntimeError('missing expected control-node marker')
    if (b'SERVICE_TX_FRONTIER_SCOPE version=1' in raw.read_bytes())!=a.pcm_service_timing:
        raise RuntimeError('timed-TX frontier metadata/compiled record mismatch')
    if (b'SERVICE_REJECT_NATIVE version=1' in raw.read_bytes())!=a.pcm_tx_native_frontier:
        raise RuntimeError('native TX frontier metadata/compiled record mismatch')
    if (b'BODY_DUE_FIRST_POLICY version=1' in raw.read_bytes())!=a.pcm_body_due_first:
        raise RuntimeError('held-first entry compiled/manifest mismatch')
    if (b'APPLICATION_RADIO_ROLE version=1' in raw.read_bytes())!=bool(a.pcm_client_radio_role):
        raise RuntimeError('application/radio role compiled/manifest mismatch')
    if (b'HOST_CONTINUATION version=1' in raw.read_bytes())!=a.pcm_host_continuation:
        raise RuntimeError('Host continuation compiled/manifest mismatch')
    prepare_version=2 if a.pcm_input_single_lock else 1
    if (f'SERVICE_TX_PREPARE version={prepare_version}'.encode() in raw.read_bytes())!=bool(a.pcm_tx_native_frontier and a.pcm_body_periodic) or (f'SERVICE_TX_PREPARE version={3-prepare_version}'.encode() in raw.read_bytes()):
        raise RuntimeError('BODY TX preparation marker/selection mismatch')
    if (b'SERVICE_ACCEPT_FRONTIER_SCOPE version=1' in raw.read_bytes())!=a.pcm_tx_native_frontier:
        raise RuntimeError('accepted TX prefix metadata/compiled record mismatch')
    if (b'SERVICE_SELECTION_FRESHNESS version=1' in raw.read_bytes())!=a.pcm_service_timing:
        raise RuntimeError('final selection guard metadata/compiled record mismatch')
    if (b'PERIODIC_READY_PROJECTION version=1' in raw.read_bytes())!=a.pcm_ready_project:
        raise RuntimeError('complete-before-projection metadata/compiled record mismatch')
    if (b'SERVICE_ACCEPT_IRQ version=1' in raw.read_bytes())!=a.pcm_tx_irq_cost:
        raise RuntimeError('accepted IRQ observation metadata/compiled record mismatch')
    if any((tag in raw.read_bytes())!=a.pcm_tx_reject_cost for tag in
           (b'SERVICE_REJECT_IRQ version=1',b'SERVICE_REJECT_IRQ_MAX version=1',b'SERVICE_REJECT_TASK version=1')):
        raise RuntimeError('rejected IRQ/task observation metadata/compiled record mismatch')
    if (b'POST_TX_COST_OWNER version=1' in raw.read_bytes())!=a.pcm_post_tx_cost:
        raise RuntimeError('Post-TX cost marker/selection mismatch')
    if (b'SOURCE_HANDOFF version=1' in raw.read_bytes())!=a.pcm_source_handoff:
        raise RuntimeError('Source handoff marker/selection mismatch')
    if (b'RELAY_SOURCE_POLICY version=1' in raw.read_bytes())!=a.pcm_relay_source:
        raise RuntimeError('Relay source marker/selection mismatch')
    if (b'SOURCE_OWNER_POLICY version=1' in raw.read_bytes())!=a.pcm_source_owner:
        raise RuntimeError('PCM source owner marker/selection mismatch')
    if (b'SOURCE_PREPARE version=1 calls=' in raw.read_bytes())!=a.pcm_source_prepare:
        raise RuntimeError('PCM source preparation marker/selection mismatch')
    if (b'SOURCE_HOST_CLAIM version=1 used=' in raw.read_bytes())!=a.pcm_host_source_claim:
        raise RuntimeError('PCM Host source claim marker/selection mismatch')
    if (b'SOURCE_ACCOUNT_POLICY version=1' in raw.read_bytes())!=a.pcm_source_owner:
        raise RuntimeError('PCM source Host accounting marker/selection mismatch')
    if (b'SOURCE_DEADLINE_WAKE version=1' in raw.read_bytes())!=a.pcm_source_owner:
        raise RuntimeError('PCM source deadline handoff marker/selection mismatch')
    if (b'SOURCE_PARTIAL_SCOPE version=1' in raw.read_bytes())!=a.pcm_relay_source:
        raise RuntimeError('Partial source marker/selection mismatch')
    for job_version in (1,2):
        selected_job=2 if a.pcm_relay_source else 1
        if (f'SOURCE_JOB_SCOPE result=%d version={job_version} '.encode() in raw.read_bytes())!=bool(a.pcm_source_jobs and selected_job==job_version):
            raise RuntimeError('Source job semantic version/compiled record mismatch')
    if (b'SOURCE_PRIORITY version=1' in raw.read_bytes())!=a.pcm_source_priority:
        raise RuntimeError('source priority metadata/compiled record mismatch')
    if (b'POST_FLUSH_REARM version=1' in raw.read_bytes())!=bool(a.pcm_source_priority and a.pcm_body_task_service):
        raise RuntimeError('post-flush absolute wake metadata/compiled record mismatch')
    if (b'POST_FLUSH_HELD_RX version=1' in raw.read_bytes())!=bool(a.pcm_source_priority and a.pcm_body_task_service and a.pcm_source_timer):
        raise RuntimeError('post-flush held RX metadata/compiled record mismatch')
    if (b'RX_AFTER_LLCP version=1' in raw.read_bytes())!=a.pcm_rx_after_llcp:
        raise RuntimeError('post-LLCP ingress metadata/compiled record mismatch')
    if (b'SOURCE_AFTER_LLCP version=1' in raw.read_bytes())!=a.pcm_source_after_llcp:
        raise RuntimeError('post-LLCP source metadata/compiled record mismatch')
    from rx_wake_drain_evidence import check_auth_image
    check_auth_image(raw.read_bytes(),int(a.pcm_source_after_auth))
    if (b'CHANNEL_TAIL_RX version=1' in raw.read_bytes())!=a.pcm_channel_tail_rx:
        raise RuntimeError('channel tail RX metadata/compiled record mismatch')
    if (b'AUDIO_NMI_HW version=1' in raw.read_bytes())!=a.pcm_system_nmi:
        raise RuntimeError('system NMI metadata/compiled record mismatch')
    if (b'BODY_CONTROL_SERVICE version=2' in raw.read_bytes())!=a.pcm_body_control_service:
        raise RuntimeError('BODY control-service metadata/compiled record mismatch')
    if (b'PEER_DISCOVERY_BUILD version=1 only=1' in raw.read_bytes())!=(a.peer_discovery and not a.query_responder):
        raise RuntimeError('Peer capability discovery scope/build mismatch')
    if (b'QUERY_RESPONDER version=1' in raw.read_bytes())!=a.query_responder:
        raise RuntimeError('Server-initiated discovery role mismatch')
    if (b'PEER_SESSION_BUILD version=1' in raw.read_bytes())!=a.peer_session:
        raise RuntimeError('Selected peer formal session scope/build mismatch')
    if not a.control_node and b'ws63-audio-control-node-' in raw.read_bytes():
        raise RuntimeError('active control exercise leaked into an idle/repair entry')
    if (b'ws63-audio-iob-lifecycle-1' in raw.read_bytes())!=a.iob_establish:
        raise RuntimeError('IOB lifecycle campaign marker mismatch')
    if (b'parent_auth_ssap_recheck=1' in raw.read_bytes())!=a.parent_auth_after_pcm:
        raise RuntimeError('Parent secure SSAP experiment presence mismatch')
    if (b'existing_authenticated_parent=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Parent existing-key entry contract presence mismatch')
    if (b'SECURITY_FRESH_PAIR enabled=1' in raw.read_bytes())!=a.parent_fresh_pair:
        raise RuntimeError('Fresh pairing fixture presence mismatch')
    if (b'SECURITY_HCI_NODE_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled native HCI node ownership scope mismatch')
    if (b'SECURITY_HCI_EVENT_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled internal HCI event ownership scope mismatch')
    if (b'SECURITY_CRYPTO_WORKER_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled Controller worker handle custody mismatch')
    if (b'SECURITY_CRYPTO_TASKS_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled Controller RAM task custody mismatch')
    if (b'SECURITY_AES_NATIVE_SNAPSHOT version=2' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled native AES queue/state gate mismatch')
    if (b'SECURITY_CRYPTO_TASK_HEAP_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled RAM/AES actual kernel-free custody mismatch')
    if (b'SECURITY_HOST_MP_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled Host MP custody/report mismatch')
    if (b'SECURITY_CRYPTO_EPOCH_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled parent KDF epoch gate mismatch')
    if (b'SECURITY_CRYPTO_MESSAGES_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled Controller crypto message custody mismatch')
    if (b'SECURITY_AES_TASKS_RETIRED version=1' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled AES64 task custody mismatch')
    if (b'SECURITY_HCI_RETIRED version=2' in raw.read_bytes())!=parent_auth:
        raise RuntimeError('Compiled encryption command ownership scope mismatch')
    if (b'PCM_KEY_FAULT_SCOPE target_role=' in raw.read_bytes())!=(a.pcm_wrong_key_role is not None):
        raise RuntimeError('linked PCM wrong-key policy mismatch')
    if (b'PCM_TX_ALIGN_SCOPE alignment=4' in raw.read_bytes())!=a.pcm_tx_align4:
        raise RuntimeError('linked PCM TX alignment policy mismatch')
    storage_line=(b'PCM_TX_STORAGE version=1 alignment=1 allocator_headroom=2 restore=0 probe=1' if a.pcm_tx_unaligned_probe else
                  b'PCM_TX_STORAGE version=1 alignment=4 allocator_headroom=2 restore=1 probe=0')
    if a.pcm_session:
        if raw.read_bytes().count(storage_line)!=1 or raw.read_bytes().count(b'PCM_TX_STORAGE version=1')!=1:
            raise RuntimeError('linked owned-TX storage contract mismatch')
    elif b'PCM_TX_STORAGE version=1' in raw.read_bytes():raise RuntimeError('PCM storage policy leaked into a non-PCM entry')
    block_line=b'PCM_TX_FRAME_START version=1 allocator_headroom=2 frame_headroom=0 body_header=3 restore=1 experimental=1'
    if raw.read_bytes().count(block_line)!=int(a.pcm_tx_block_start) or raw.read_bytes().count(b'PCM_TX_FRAME_START ')!=int(a.pcm_tx_block_start):
        raise RuntimeError('exact explicit block-start policy required in firmware')
    if (b'GPIO_TRACE version=1' in raw.read_bytes())!=a.pcm_gpio_trace:
        raise RuntimeError('GPIO trace marker/build selection mismatch')
    if (b'PCM_LAYOUT_SCOPE version=1' in raw.read_bytes())!=a.pcm_layout_capture:
        raise RuntimeError('linked PCM layout capture policy mismatch')
    if (b'TX_ENVELOPE_SCOPE version=1' in raw.read_bytes())!=a.pcm_tx_envelope:
        raise RuntimeError('linked PCM TX envelope capture policy mismatch')
    if (b'TX_PRESSURE_SCOPE version=1' in raw.read_bytes())!=a.pcm_tx_pressure:
        raise RuntimeError('linked TX pressure selection mismatch')
    if (b'PLAYOUT_WAKE version=1' in raw.read_bytes())!=media_endpoint:
        raise RuntimeError('linked ordinary source/playout wake selection mismatch')
    if (b'BODY_RESTART version=1' in raw.read_bytes())!=a.pcm_body_restart:
        raise RuntimeError('periodic BODY restart marker mismatch')
    if (b'RETAINED_ID version=1' in raw.read_bytes())!=a.pcm_retained_restart:
        raise RuntimeError('retained restart selection/link mismatch')
    if (b'TX_PREFIX_SCOPE version=1' in raw.read_bytes())!=a.pcm_tx_prefix_marker:
        raise RuntimeError('owned prefix marker flag/link mismatch')
    if (b'RX_ENVELOPE_SCOPE version=1' in raw.read_bytes())!=a.pcm_rx_envelope:
        raise RuntimeError('linked PCM RX envelope capture policy mismatch')
    if (b'RXPD_IDENTITY_SCOPE version=1' in raw.read_bytes())!=a.pcm_rx_envelope:
        raise RuntimeError('linked raw RX identity capture policy mismatch')
    rx_status_image=rx_status_image_contract(raw.read_bytes(),pcm_session=a.pcm_session,service_channel=a.service_channel)
    if (b'HOST_HISTORY version=1 points=' in raw.read_bytes())!=a.pcm_host_history:
        raise RuntimeError('linked Host history declaration mismatch')
    if (b'SERVICE_TIMING_SCOPE generation=' in raw.read_bytes())!=a.pcm_service_timing:
        raise RuntimeError('linked complete-SDU service timing policy mismatch')
    if (b'SOURCE_PHASE_BUDGET generation=' in raw.read_bytes())!=a.pcm_source_budget:
        raise RuntimeError('linked source phase budget selection mismatch')
    if (b'SOURCE_JOB_SCOPE result=' in raw.read_bytes())!=a.pcm_source_jobs:
        raise RuntimeError('linked actual source job observation mismatch')
    if (b'CRYPTO_IDENTITY_CACHE version=' in raw.read_bytes())!=a.pcm_crypto_identity_cache:
        raise RuntimeError('linked identity cache policy mismatch')
    if (b'CYCLE_IDENTITY version=1' in raw.read_bytes())!=bool(a.pcm_body_restart and a.pcm_crypto_identity_cache):
        raise RuntimeError('retained identity checkpoint metadata/image mismatch')
    if (b'CONTROL_DUE version=' in raw.read_bytes())!=a.pcm_control_due:
        raise RuntimeError('control due image declaration mismatch')
    if (b'RESPONSE_PRIORITY version=' in raw.read_bytes())!=a.pcm_response_priority:
        raise RuntimeError('response priority image declaration mismatch')
    if (b'RELAY_READY_PRIORITY version=' in raw.read_bytes())!=a.pcm_relay_ready_priority:
        raise RuntimeError('relay readiness priority image declaration mismatch')
    if (b'R1_DUE_GUARD version=' in raw.read_bytes())!=a.pcm_due_guard_trace:
        raise RuntimeError('due guard trace image declaration mismatch')
    if (b'R1_HOST_STAGE version=' in raw.read_bytes())!=a.pcm_host_stages:
        raise RuntimeError('linked Host stage witness mismatch')
    if (b'R1_FAILURE_SCOPE version=' in raw.read_bytes())!=a.pcm_r1_failures:
        raise RuntimeError('linked R1 failure snapshots mismatch')
    if (b'RELAY_SCOPE result=' in raw.read_bytes())!=a.pcm_relay_budget:
        raise RuntimeError('linked relay budget observation mismatch')
    if (b'DUE_SERVICE generation=' in raw.read_bytes())!=a.pcm_due_service:
        raise RuntimeError('linked due service selection mismatch')
    if (b'DUE_PRIORITY_SCOPE version=' in raw.read_bytes())!=a.pcm_due_priority:
        raise RuntimeError('linked held RX priority selection mismatch')
    if (b'CHANNEL_DUE_SCOPE version=' in raw.read_bytes())!=a.pcm_channel_due:
        raise RuntimeError('linked channel checkpoint selection mismatch')
    if (b'RX_TASK_DISPATCH version=' in raw.read_bytes())!=a.pcm_rx_task_dispatch:
        raise RuntimeError('linked public RX task dispatch selection mismatch')
    if (b'IOB_PARAMETERS_SCOPE version=' in raw.read_bytes())!=a.iob_parameters:
        raise RuntimeError('linked IOB parameter owner selection mismatch')
    if (b'IOB_PARAMETERS_SCOPE version=2 ' in raw.read_bytes())!=a.iob_parameters:
        raise RuntimeError('linked runtime IOB parameter owner revision mismatch')
    if (b'IOB_PARAMETER_EXERCISE version=1 ' in raw.read_bytes())!=a.iob_runtime_exercise:
        raise RuntimeError('linked runtime parameter exercise selection mismatch')
    if (b'IOB_UPDATE_EMPTY version=1 ' in raw.read_bytes())!=a.iob_update_empty:
        raise RuntimeError('linked empty ISO installation experiment mismatch')
    if (b'IOB_UPDATE_MEDIA version=1 ' in raw.read_bytes())!=a.iob_media_update:
        raise RuntimeError('linked running PCM phase experiment mismatch')
    if (b'IOB_UPDATE_MEDIA_PREFIX version=3 ' in raw.read_bytes())!=a.iob_media_update:
        raise RuntimeError('linked post-retirement media witness revision mismatch')
    if (b'STOP_CANCEL_SCOPE version=2 ' in raw.read_bytes())!=a.pcm_stop_cancel:
        raise RuntimeError('linked local CANCEL exercise mismatch')
    if (b'NORMAL_STOP_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_normal_stop:
        raise RuntimeError('normal STOP compiled marker mismatch')
    if (b'STOP_SLOW_SCOPE version=1 ' in raw.read_bytes())!=bool(a.pcm_stop_sink_node):
        raise RuntimeError('linked controlled slow STOP consumer mismatch')
    if (b'ZERO_SCOPE version=1 ' in raw.read_bytes())!=(a.pcm_zero_trace or a.pcm_default_zero_trace):
        raise RuntimeError('linked zero trace selection mismatch')
    if (b'ZERO_DEFAULT_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_default_zero_trace:
        raise RuntimeError('linked default zero trace selection mismatch')
    if (b'RX_ENTRY_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_rx_entry:
        raise RuntimeError('linked bounded RX entry selection mismatch')
    if (b'R1_RX_CHAIN_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_rx_admission_trace:
        raise RuntimeError('linked RX admission trace selection mismatch')
    check_rx_reserve_irq_image(raw.read_bytes(),RX_RESERVE_IRQ_VERSION if a.pcm_host_wall else 0,
                                 RX_ENTRY_IRQ_VERSION if a.pcm_host_wall else 0)
    if (b'IOB_PARAMETER_PHASE version=1 ' in raw.read_bytes())!=(a.iob_diagnostic_phase_ms is not None):
        raise RuntimeError('linked diagnostic phase policy declaration mismatch')
    if (b'RECEIVE_CACHE_PROFILE version=1 ' in raw.read_bytes())!=(a.pcm_receive_cache_ms is not None):
        raise RuntimeError('linked receive cache profile declaration mismatch')
    if a.pcm_receive_cache_ms is not None and f'buffer_us={a.pcm_receive_cache_ms*1000} duration_us=%llu'.encode() not in raw.read_bytes():
        raise RuntimeError('linked actual receive buffer differs from declared cache profile')
    if (b'retired=1 render=whole-line irq=0' in raw.read_bytes())!=a.iob_retired_trace:
        raise RuntimeError('linked retired text render policy mismatch')
    if (b'IOB_PARAMETER_TRACE version=1 ' in raw.read_bytes())!=a.iob_retired_trace:
        raise RuntimeError('linked retired parameter trace policy mismatch')
    if (b'IOB_PARAMETER_TIMING version=1 ' in raw.read_bytes())!=a.iob_parameter_timing:
        raise RuntimeError('linked parameter wall timing selection mismatch')
    if (b'DUE_AFTER_SOURCE version=' in raw.read_bytes())!=a.pcm_due_after_source:
        raise RuntimeError('linked after-source selection mismatch')
    if (b'DUE_BEFORE_SOURCE version=' in raw.read_bytes())!=a.pcm_due_before_source:
        raise RuntimeError('linked before-source selection mismatch')
    if (b'WORK_SUBMIT_DRAIN version=' in raw.read_bytes())!=a.pcm_submit_drain:
        raise RuntimeError('linked submission wake drain selection mismatch')
    rx_version=b'3' if a.pcm_rx_controller_clock else b'2' if a.pcm_rx_clock_budget else b'1'
    if (b'CORE_FAULT version=1 ' in raw.read_bytes())!=bool(a.pcm_session):
        raise RuntimeError('linked core fault diagnostic selection mismatch')
    if (b'SOURCE_CLOCK_SCOPE version=1 ' in raw.read_bytes())!=bool(a.pcm_body_psk4m and a.pcm_relay_source):
        raise RuntimeError('linked source clock continuity selection mismatch')
    raw_phase=raw.read_bytes()
    if ((b'SOURCE_PHASE_POLICY version=2 ' in raw_phase)!=(a.pcm_source_slack and not a.pcm_tx_reserve)
            or (b'SOURCE_PHASE_POLICY version=3 ' in raw_phase)!=a.pcm_tx_reserve):
        raise RuntimeError('Source phase objective marker mismatch')
    if (b'SOURCE_CLOCK_PLACEMENT version=1 ' in raw.read_bytes())!=a.pcm_source_trace_defer:
        raise RuntimeError('linked source diagnostic placement declaration mismatch')
    if (b'PARENT_ENTRY_SCOPE version=1 ' in raw.read_bytes())!=bool(a.pcm_session):
        raise RuntimeError('Parent entry trace marker disagrees with PCM selection')
    if (b'ACB_TIMEOUT_SCOPE version=1 ' in raw.read_bytes())!=a.native_acb_timeout:
        raise RuntimeError('Native ACB timeout trace marker disagrees with explicit selection')
    if (b'SERVICE_IRQ_QUEUE version=1 ' in raw.read_bytes())!=a.pcm_irq_queue:
        raise RuntimeError('IRQ queue trace marker disagrees with explicit selection')
    if (b'SERVICE_IRQ_IOB_SPAN version=1 ' in raw.read_bytes())!=a.pcm_irq_iob_span:
        raise RuntimeError('IRQ IOB span marker disagrees with explicit selection')
    irq_entry_clock=a.pcm_irq_queue and a.native_period_irq_clock
    if (b'SERVICE_IRQ_ENTRY_CLOCK version=1 ' in raw.read_bytes())!=irq_entry_clock:
        raise RuntimeError('IRQ entry-clock marker disagrees with queue and period-clock selection')
    if any((f'HOST_IDLE_TIMEOUT version={v} '.encode() in raw.read_bytes())!=(v==idle_timeout_version) for v in (1,2)):
        raise SystemExit('idle timeout image marker mismatch')
    rx_wake_version=(4 if a.pcm_rx_queued_wake_defer else 3) if a.pcm_rx_wake_drain else 0
    rx_wake_markers=raw.read_bytes()
    if any((f'WORK_RX_DRAIN version={v} '.encode() in rx_wake_markers)!=(v==rx_wake_version) for v in (3,4)):
        raise SystemExit('RX wake drain image marker mismatch')
    if (b'RELAY_SUBMIT_WAKE version=1 ' in rx_wake_markers)!=a.pcm_relay_submit_defer:
        raise RuntimeError('Relay submit wake policy image marker mismatch')
    if (b'HOST_DEADLINE_WAKE version=1 ' in rx_wake_markers)!=a.pcm_host_deadline_defer:
        raise RuntimeError('Host deadline wake policy image marker mismatch')
    if (b'SOURCE_ARM_DEFER version=1 ' in raw.read_bytes())!=a.pcm_defer_source_arm:
        raise RuntimeError('linked deferred source arm selection mismatch')
    if (b'PUBLISH_ATOMIC_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_publish_atomic:
        raise RuntimeError('linked atomic publication policy mismatch')
    if (b'TX_CLOCK_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_tx_controller_first:
        raise RuntimeError('linked TX copy-first policy mismatch')
    if (b'INTERNAL_HANDOFF_POLICY version=1 ' in raw.read_bytes())!=a.pcm_internal_handoff:
        raise RuntimeError('linked internal handoff policy selection mismatch')
    if (b'SOURCE_DUE_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_relay_source:
        raise RuntimeError('linked source due diagnostic selection mismatch')
    if (b'PREPARED_TX_ORDER version=1 ' in raw.read_bytes())!=a.pcm_prepared_tx_first:
        raise RuntimeError('linked prepared-source ordering selection mismatch')
    if (b'RX_PROVIDER_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_rx_controller_clock:
        raise RuntimeError('linked RX Controller source selection mismatch')
    if (b'RX_PAIR_REJECT version=1 ' in raw.read_bytes())!=a.pcm_rx_controller_clock:
        raise RuntimeError('linked RX pair diagnostic selection mismatch')
    if (b'NATIVE_CANCEL_SOURCE_SCOPE version=1 ' in raw.read_bytes())!=a.native_cancel_source:
        raise RuntimeError('linked RAM CANCEL source selection mismatch')
    if (b'RX_RETAIN_SCOPE version=1 ' in raw.read_bytes())!=a.pcm_rx_last_good:
        raise RuntimeError('linked RX last-good policy selection mismatch')
    if (b'RX_CLOCK_BUDGET version=1 ' in raw.read_bytes())!=a.pcm_rx_clock_budget:
        raise RuntimeError('linked RX budget selection mismatch')
    if any((marker+b' version='+rx_version+b' ' in raw.read_bytes())!=a.pcm_rx_clock_trace for marker in
           ((b'RX_CLOCK_SCOPE',b'RX_CLOCK_FAILURE') if a.pcm_rx_controller_clock else (b'RX_CLOCK_SCOPE',b'RX_CLOCK_FAILURE',b'RX_CLOCK_NATIVE'))):
        raise RuntimeError('linked RX-only clock trace selection mismatch')
    clock_marker=b'SERVICE_CLOCK_FAILURE version='+ (b'3' if a.pcm_clock_deadline else b'1')+b' '
    if (clock_marker in raw.read_bytes())!=a.pcm_clock_failure_capture:
        raise RuntimeError('linked clock failure capture selection mismatch')
    if (b'SERVICE_CLOCK_POLICY version=2 ' in raw.read_bytes())!=a.pcm_clock_deadline:
        raise RuntimeError('linked clock deadline policy selection mismatch')
    controller_marker=b'CONTROLLER_CLOCK_SCOPE version='+ (b'2' if a.pcm_controller_clock_use else b'1')+b' '
    if (controller_marker in raw.read_bytes())!=(a.pcm_controller_clock_capture and not a.pcm_rx_controller_clock):
        raise RuntimeError('linked native Controller clock observation selection mismatch')
    if (b'RX_CONTROLLER_CLOCK' in raw.read_bytes())!=(a.pcm_controller_clock_use or a.pcm_rx_controller_clock):
        raise RuntimeError('linked Controller clock provider selection mismatch')
    if any((marker in raw.read_bytes())!=a.pcm_service_timing for marker in
           (b'WAKE_SCOPE result=',b'SERVICE_REJECT_SCOPE generation=',
            b'other=%u clock_sample=%u version=1 samples=%u capacity=4 irq=0',
            b'result=%d raw_result=%d current=%llu group_ticks=')):
        raise RuntimeError('linked bounded wake/rejection audit selection mismatch')
    if (b'pcm_secure=1 scope=encrypted-PCM-candidate' in raw.read_bytes())!=a.pcm_secure:
        raise RuntimeError('linked secure PCM policy mismatch')
    if (b'parent_auth_after_pcm=1' in raw.read_bytes())!=a.parent_auth_after_pcm:
        raise RuntimeError('Parent authentication experiment presence mismatch')
    if (b'ws63-audio-pcm-session-1' in raw.read_bytes())!=a.pcm_session:
        raise RuntimeError('Public PCM experiment marker mismatch')
    if (b'TM_HANDOFF_RETIRED version=2' in raw.read_bytes())!=a.pcm_session:
        raise RuntimeError('Native SSAP handoff observation marker mismatch')
    if (b'[AUDIODISC] SCOPE version=1' in raw.read_bytes())!=(a.device_discovery and not (a.device_connect or a.device_server)):
        raise RuntimeError('Radio-only discovery selection mismatch')
    for marker in (b'[AUDIODISC] SCOPE version=3',b'DEVICE_SERVER_BUILD version=2',b'DEVICE_SERVER_HANDOFF version=2'):
        if (marker in raw.read_bytes())!=a.device_server:raise RuntimeError('Known-peer server marker mismatch')
    if (b'RX_IDENTITY_DIAG version=2' in raw.read_bytes())!=a.pcm_body_periodic:
        raise RuntimeError('periodic BODY diagnostic prefix marker mismatch')
    if (b'FAULT_CALLBACK_SCOPE version=1' in raw.read_bytes())!=a.pcm_body_periodic:
        raise RuntimeError('periodic BODY retired callback marker mismatch')
    body_marker=b'[AUDIOCTRL] BODY_TRANSPORT version='+str(2 if a.pcm_body_periodic else 1).encode()
    if (body_marker in raw.read_bytes())!=a.pcm_body_transport:
        raise RuntimeError('BODY transport scope marker mismatch')
    if (b'[AUDIODISC] SCOPE version=2' in raw.read_bytes())!=a.device_connect:
        raise RuntimeError('Candidate discovery scope mismatch')
    for marker in (b'DEVICE_CONNECT_BUILD version=2',b'DEVICE_CONNECT_REQUEST version=2',b'DEVICE_CONNECT_PARENT version=1'):
        if (marker in raw.read_bytes())!=a.device_connect:raise RuntimeError('Candidate connection marker mismatch')
    if (b'pcm_reconfigure=1' in raw.read_bytes())!=a.pcm_reconfigure:
        raise RuntimeError('PCM reconfiguration experiment marker mismatch')
    if (b'pcm_period_switch=1' in raw.read_bytes())!=a.pcm_period_switch:
        raise RuntimeError('PCM period-switch experiment marker mismatch')
    if not vendor_suite_markers(raw.read_bytes(),a.vendor_ac1,a.vendor_ac2):
        raise RuntimeError('Protected diagnostic suite marker mismatch')
    from gfsk2m_profile import suite_markers
    if not suite_markers(raw.read_bytes(),a.control_node,a.pcm_gfsk2m_ac1):
        raise RuntimeError('Paired AC1 diagnostic image/role mismatch')
    if (b'[AUDIOCTRL] PARENT_IV_RETIRED version=1 ' in raw.read_bytes())!=a.vendor_parent_iv:
        raise RuntimeError('FangGe diagnostic vector source marker mismatch')
    marker=b'[AUDIOCTRL] CCM_SELECTOR_RETIRED '
    selector_image=raw.read_bytes()
    if selector_image.count(b'[AUDIOCTRL] BMIC_INPUT_RETIRED version=1 ')!=int(a.vendor_bmic_input):
        raise RuntimeError('bmic installation marker mismatch')
    for diagnostic, enabled in ((b'QUERY_RX_MAP version=1 ', a.vendor_bmic_input),
                                (b'QUERY_RESTART version=1 ', a.query_restart),
                                (b'QUERY_WINDOW version=1 ', a.query_restart),
                                (b'QUERY_WINDOW_TX version=1 ', a.query_restart),
                                (b'QUERY_WINDOW_RX version=1 ', a.query_restart),
                                (b'QUERY_TX_FINAL version=1 ', a.query_restart),
                                (b'TX_RETIRE_TRACK version=2 ', a.query_restart),
                                (b'RX_TURN version=1 ', a.vendor_turn),
                                (b'RX_TURN_BLOCK offset=', a.vendor_turn),
                                (b'TX_FLUSH_FIRST_SCOPE version=1 ', a.vendor_flush_first),
                                (b'TX_FLUSH_FIRST_BLOCK offset=', a.vendor_flush_first)):
        if selector_image.count(b'[AUDIOPCM] '+diagnostic)!=int(enabled):
            raise RuntimeError('bmic trace marker mismatch: '+diagnostic.decode())
    if (selector_image.count(marker)!=int(a.vendor_ccm_selector) or
            selector_image.count(marker+b'version=2 ')!=int(a.vendor_ccm_selector)):
        raise RuntimeError('FangGe protection selector marker mismatch')
    if selector_image.count(b'[AUDIOPCM] SLOT_SPAN version=1 ')!=int(a.vendor_ccm_selector):
        raise RuntimeError('FangGe follower slot observation marker mismatch')
    for marker in (b'[AUDIOPCM] RX_GUARD_SCOPE version=1 ',b'[AUDIOPCM] RX_GUARD_ROW n=',
                   b'[AUDIOPCM] RX_LABEL_SCOPE version=1 ',b'[AUDIOPCM] RX_LABEL_ROW n='):
        if selector_image.count(marker)!=int(a.vendor_rx_guard):
            raise RuntimeError('FangGe native RX guard marker mismatch')
    for marker in (b'[AUDIOCTRL] RF_KAT version=1 ', b'[AUDIOCTRL] RF_MEDIA_KAT version=1 ',
                   b'[AUDIOCTRL] RF_IMPORT_KAT version=1 ', b'[AUDIOCTRL] RF_CHECK_TIME version=1 ',
                   b'[AUDIOCTRL] RF_RECEIPTS version=1 ',
                   b'[AUDIOCTRL] RF_COMPARE version=1 '):
        if selector_image.count(marker)!=int(a.vendor_receipt):
            raise RuntimeError('FangGe retired comparison marker mismatch')
    if selector_image.count(b'[AUDIOCTRL] PARENT_MODE version=1 ')!=int(a.parent_protection_probe):
        raise RuntimeError('CM-only protection observer marker mismatch')
    del selector_image
    for marker in (b'[AUDIOPCM] RX_EDGE_SCOPE version=1 ',b'[AUDIOPCM] RX_EDGE_ROW n='):
        if (marker in raw.read_bytes())!=a.vendor_rxpd_window:
            raise RuntimeError('Vendor RXPD transition marker mismatch')
    for marker,required in ((b'[AUDIOPCM] TX_RETIRE_TRACK version=1 ',a.vendor_tx_retire and not a.query_restart),
                            (b'[AUDIOPCM] TX_RETIRE_BLOCK offset=',a.vendor_tx_retire)):
        if (marker in raw.read_bytes())!=required:
            raise RuntimeError('Vendor retirement trace marker mismatch')
    if (b'CYCLE_NATIVE version=1' in raw.read_bytes())!=(a.pcm_timed_restart or a.pcm_body_restart):
        raise RuntimeError('PCM timed-restart STOP observation marker mismatch')
    if (b'CYCLE_START version=1' in raw.read_bytes())!=a.pcm_timed_restart:
        raise RuntimeError('PCM coordinator START observation marker mismatch')
    if (b'AUTH_BUDGET version=1' in raw.read_bytes())!=a.pcm_auth_budget:raise RuntimeError('AUTH budget marker mismatch')
    if (b'CORE_SCAN version=1' in raw.read_bytes())!=a.pcm_core_scan:raise RuntimeError('Core scan marker mismatch')
    if (b'CYCLE_START_HOLD version=1' in raw.read_bytes())!=bool(a.pcm_start_hold_node):raise RuntimeError('START completion hold marker mismatch')
    if (b'CYCLE_PENDING_RX version=2' in raw.read_bytes())!=a.pcm_pending_start_rx:raise RuntimeError('Pending START RX build marker mismatch')
    journal_expected=a.pcm_cold_control or a.pcm_baseline_journal or a.pcm_body_periodic or a.pcm_gfsk2m_stop_journal
    if (b'CONTROL_JOURNAL version=2' in raw.read_bytes())!=journal_expected or (b'CYCLE_START_HANDLER version=1' in raw.read_bytes())!=a.pcm_cold_control:
        raise RuntimeError('PCM cold control journal/handler marker mismatch')
    if media_endpoint:
        if b'RX_STATE_REJECT total=' not in raw.read_bytes():raise RuntimeError('missing linked public RX state partition')
        expected_duration=a.pcm_duration_ms or (1000 if (a.pcm_restart or a.pcm_reconfigure) else 3000)
        markers=re.findall(rb'pcm_duration_ms=([0-9]+)\x00',raw.read_bytes())
        if markers!=[str(expected_duration).encode()]:raise RuntimeError('linked PCM duration differs from requested configuration')
        source_policy=b'radio-collection-conditional' if a.pcm_service_timing else b'lead5ms20' if a.pcm_source_5ms_lead else b'half'
        playout_policy=b'receive-budget-timeline-v1' if a.pcm_receive_budget else b'bounded-local-phase-v1' if a.pcm_playout_tracking else b'fixed'
        if re.findall(rb'pcm_playout_policy=([a-z0-9-]+)\x00',raw.read_bytes())!=[playout_policy]:
            raise RuntimeError('linked PCM playout policy mismatch')
        if re.findall(rb'pcm_source_policy=([a-z0-9-]+)\x00',raw.read_bytes())!=[source_policy]:
            raise RuntimeError('linked PCM source preparation policy mismatch')
    if a.service_channel:
        linked_open_lead(raw.read_bytes(),a.iob_open_lead_events or 40)
        expected_profile=((b'ws63-pcm-psk4m-body-periodic-v1-secure-experimental' if a.pcm_body_psk4m else b'ws63-pcm-gfsk1m-body-periodic-v1-secure-experimental' if a.pcm_secure else b'ws63-pcm-gfsk1m-body-periodic-v1-plain-experimental') if a.pcm_body_periodic else EVENT_PROFILES[a.pcm_1440_event_margin][0].encode() if a.pcm_1440_session else
            b'ws63-pcm-ft2-2m-mcs6-p0-v1-secure-experimental' if a.vendor_ft2_p0 else
            b'ws63-pcm-gfsk2m-v1-secure-diagnostic' if a.pcm_gfsk2m else
            b'ws63-pcm-psk4m-mcs10-v5-experimental' if a.pcm_psk4m else b'ws63-pcm-gfsk1m-v4-secure-experimental' if a.pcm_secure else b'ws63-pcm-gfsk1m-v3-switch-experimental' if a.pcm_period_switch else
            b'ws63-pcm-gfsk1m-v2-experimental' if a.pcm_20ms_experiment else b'ws63-pcm-gfsk1m-v1')
        if re.findall(rb'radio_profile=([^ ]+) iob_open_lead_events=',raw.read_bytes())!=[expected_profile]:
            raise RuntimeError('linked radio profile differs from explicit build selection')
        for label in (b'[AUDIOCTRL] PCM_GFSK2M_MAP version=1 ',b'[AUDIOPCM] PCM_GFSK2M_CRC version=1 '):
            if raw.read_bytes().count(label)!=int(a.pcm_gfsk2m):
                raise RuntimeError('linked GFSK2M diagnostic observation mismatch')
    if a.control_node:
        verify_linked_timeout(raw.read_bytes(),a.parent_timeout_ms or 5000)
        linked_initial_interval(raw.read_bytes(),a.initial_parent_interval_us or 10000)
    for suffix in ('.elf','.map','.bin','-sign.bin'):
        shutil.copy2(base/('ws63-liteos-app'+suffix),out/(prefix+suffix))
    shutil.copy2(base/'mconfig.h',out/'mconfig.h')
    # Collect only this component's fresh compiler reports, preserving paths.
    for report in base.rglob('*.su'):
        if 'ws63_audio' not in report.parts or report.stat().st_mtime < started:continue
        target=out/'stack-usage'/report.relative_to(base)
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(report,target)
    for source in ('application/ws63/ws63_liteos_application/main.c','application/ws63/ws63_liteos_application/CMakeLists.txt','protocol/bt/controller/bgtp/ws63.cmake',
                   'protocol/bt/controller/bgtp/audio_overlay.cmake','protocol/bt/host/gle/bth_gle.cmake'):
        shutil.copy2(sdk/source,out/Path(source).name)
    if a.pcm_system_nmi:
        for source in ('middleware/chips/ws63/exception/exception_riscv.c',
                       'middleware/chips/ws63/exception/CMakeLists.txt',
                       'drivers/chips/ws63/porting/liteos/riscv31/idle_config.c',
                       'drivers/chips/ws63/porting/liteos/CMakeLists.txt',
                       'kernel/liteos/liteos_v208.5.0/Huawei_LiteOS/targets/ws63/board.c',
                       'kernel/liteos/liteos_v208.5.0/Huawei_LiteOS/targets/CMakeLists.txt'):
            target=out/'nmi-sdk'/source
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(sdk/source,target)
    nm=subprocess.check_output([TOOL/'riscv32-linux-musl-nm','-S',out/(prefix+'.elf')],text=True)
    (out/'symbols.txt').write_text(nm)
    if a.control_node and not a.repair_probe:
        (out/'open-map-dispatch-audit.json').write_text(json.dumps(audit_open_map_dispatch((out/(prefix+'.elf')).read_bytes(),nm),indent=2)+'\n')
    if not a.repair_probe:
        addresses=[]
        for name in ('cs_task_send','native_cs_task_send','__wrap_ssap_recv_tm_data_cbk','ws63_native_ssap_bind','ws63_native_ssap_poll'):
            lines=[l for l in nm.splitlines() if l.endswith(' '+name)]
            if len(lines)!=1 or ' T ' not in lines[0]:
                raise RuntimeError('Host implementation not linked: '+name)
            addresses.append(lines[0].split()[0])
        if addresses[0]==addresses[1]: raise RuntimeError('Host gate aliases itself')
    for names in REPAIRS.values():
        for name in names:
            lines=[l for l in nm.splitlines() if l.endswith(' '+name)]
            if len(lines)!=1 or ' T ' not in lines[0] or int(lines[0].split()[1],16)<=12:
                raise RuntimeError('new implementation not linked: '+name)
    disassembly=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-d',out/(prefix+'.elf')],text=True)
    if a.pcm_gfsk2m_ac1:
        checks=(ac1_responder_link(disassembly) if a.control_node==2 else {
            'initiator_no_cold_policy':not re.search(r'\b(?:ws63_native_hci_(?:select_ac1|ac1_current)|observe_suite_query)\b',nm)})
        if not all(checks.values()):raise RuntimeError('GFSK2M AC1 owner link mismatch: '+str(checks))
        (out/'gfsk2m-ac1-link-audit.json').write_text(json.dumps(checks,indent=2)+'\n')
    if a.pcm_gfsk2m_stop_journal:
        from control_journal_evidence import required_link_edges
        edges=required_link_edges(stop_only=True)
        checks={x+'->'+y:cold_control_call_witness(disassembly,x,y) for x,y in edges}
        if not all(checks.values()):raise RuntimeError('missing STOP journal owner edge: '+str(checks))
        (out/'gfsk2m-stop-journal-link-audit.json').write_text(json.dumps(checks,indent=2)+'\n')
    if a.pcm_system_nmi:
        from system_nmi_evidence import linked as linked_system_nmi
        (out/'system-nmi-link-audit.json').write_text(json.dumps(linked_system_nmi(disassembly,nm),indent=2)+'\n')
    if a.sle_only_boot or a.vendor_flush_first:
        elf=out/(prefix+'.elf')
        section_text=subprocess.check_output([TOOL/'riscv32-linux-musl-readelf','-SW',elf],text=True)
        boot_tasks=linked_boot_tasks(elf.read_bytes(),section_text,disassembly,nm,sle_only=a.sle_only_boot)
        (out/'boot-tasks-link-audit.json').write_text(json.dumps(boot_tasks,indent=2)+'\n')
    if a.pcm_layout_capture:
        (out/'cold-record-link-audit.json').write_text(json.dumps(cold_record_link(disassembly,nm,a.pcm_tx_envelope,a.pcm_rx_envelope),indent=2)+'\n')
    if a.pcm_tx_pressure:
        (out/'tx-pressure-link-audit.json').write_text(json.dumps(audit_tx_pressure_link(disassembly,nm),indent=2)+'\n')
    if a.pcm_retained_restart:
        from retained_restart_evidence import linked as linked_retained_restart
        (out/'retained-restart-link-audit.json').write_text(json.dumps(linked_retained_restart(disassembly),indent=2)+'\n')
    if a.pcm_zero_trace or a.pcm_default_zero_trace:
        checks={f'{caller}->{callee}':cold_control_call_witness(disassembly,caller,callee)
            for caller,callee in (('audio_poll','audio_zero_decision_locked'),
                                  ('audio_backend_receive','audio_zero_late_locked'))}
        if not all(checks.values()):raise RuntimeError('zero decision/late ingress core edge missing: '+str(checks))
        (out/'zero-trace-link-audit.json').write_text(json.dumps(dict(scope='two selected actual core edges, not whole path/CPU/RF proof',checks=checks),indent=2)+'\n')
    if a.pcm_body_periodic:
        edges=(('evt_task_gle_iob_start_cbk','ws63_native_llcp_map_witness'),
            ('map_report','selected_parent_report'),('selected_parent_report','ws63_native_iob_selected_parent_read'))
        checks={f'{a}->{b}':cold_control_call_witness(disassembly,a,b) for a,b in edges}
        if not all(checks.values()):raise RuntimeError('BODY selected-parent witness edge missing: '+str(checks))
        (out/'body-selected-parent-link-audit.json').write_text(json.dumps(dict(version=2,checks=checks,
            scope='actual selected-map capture/task outlet only; no MEDIA update or RF proof'),indent=2)+'\n')
    if a.pcm_host_source_early:
        entry='pcm_prepared_source_entry'
        edges=((entry,'audio_service_session_body_task_service'),(entry,'audio_pcm_endpoint_claim_prepared'),
            (entry,'pcm_priority_pass'),('ws63_audio_control_poll','audio_pcm_endpoint_claim_prepared'))
        checks={f'{caller}->{callee}':cold_control_call_witness(disassembly,caller,callee) for caller,callee in edges}
        if not all(checks.values()):raise RuntimeError('early Host source call edge missing: '+str(checks))
        (out/'early-host-source-link-audit.json').write_text(json.dumps(dict(version=1,checks=checks),indent=2)+'\n')
    if (b'SOURCE_BEFORE_ROOT_RX version=1 ' in raw.read_bytes())!=a.pcm_claim_before_root_rx:
        raise ValueError('claim-before-root retirement record mismatch')
    if a.pcm_rx_entry:
        edges=((('ws63_audio_control_poll','audio_service_session_body_task_service'),
                ('audio_service_session_body_task_service','ws63_service_channel_body_task_service'),
                ('ws63_service_channel_body_task_service','ws63_service_channel_poll_rx_entry')) if a.pcm_body_task_service else
               (('ws63_audio_control_poll','audio_service_session_channel_poll_rx_entry'),))+(
               ('audio_service_session_channel_poll_rx_entry','ws63_service_channel_poll_rx_entry'),
               ('ws63_service_channel_poll_rx_entry','ws63_native_iob_poll_budget'))
        if a.pcm_body_task_service:edges=tuple(e for e in edges if e[0]!='audio_service_session_channel_poll_rx_entry')
        if a.pcm_prepared_tx_first:
            edges=tuple(e for e in edges if e!=('ws63_audio_control_poll','audio_service_session_body_task_service'))+(
                ('ws63_audio_control_poll','pcm_prepared_source_entry'),('pcm_prepared_source_entry','audio_service_session_body_task_service'))
        checks={f'{caller}->{callee}':cold_control_call_witness(disassembly,caller,callee) for caller,callee in edges}
        if not all(checks.values()):raise RuntimeError('RX entry native admission edge missing: '+str(checks))
        (out/'rx-entry-link-audit.json').write_text(json.dumps(dict(scope='actual edges plus retained source call-site order; runtime/physical budget not proven',checks=checks),indent=2)+'\n')
    if media_endpoint:
        from pcm_session_evidence import linked_rx_status
        (out/'rx-status-link-audit.json').write_text(json.dumps(linked_rx_status(disassembly,out),indent=2)+'\n')
    (out/'linked.asm').write_text(disassembly)
    if a.native_cancel_source:
        from event_fence_evidence import cancel_source_linked
        (out/'cancel-source-link-audit.json').write_text(json.dumps(cancel_source_linked(disassembly,out),indent=2)+'\n')
    if a.pcm_rx_last_good:
        from controller_clock_evidence import linked_last_good
        (out/'rx-last-good-link-audit.json').write_text(json.dumps(
            linked_last_good(out,split=True,strict_tx=retention_composed),indent=2)+'\n')
    if a.iob_update_empty or a.iob_media_update:
        from update_install_evidence import linked as linked_update_install
        (out/'update-install-link-audit.json').write_text(json.dumps(linked_update_install(disassembly,
            media=a.iob_media_update,selected_parent=a.iob_media_update,body_periodic=a.pcm_body_media_update,
            body_return=a.pcm_body_media_update,opening_reuse=a.pcm_body_media_update),indent=2)+'\n')
    if a.pcm_session and a.service_channel:
        from rx_custody_evidence import linked as linked_rx_custody
        (out/'rx-custody-link-audit.json').write_text(json.dumps(linked_rx_custody(disassembly),indent=2)+'\n')
    if media_endpoint:
        pool=1440 if a.pcm_1440_pool else 640
        marker=f'pcm_pool_max_sdu={pool}'.encode()
        other=f'pcm_pool_max_sdu={640 if a.pcm_1440_pool else 1440}'.encode()
        body=re.search(r'<audio_pool_capacity>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.S)
        if marker not in raw.read_bytes() or other in raw.read_bytes() or not body or not re.search(r'\bli\s+a0,'+str(pool)+r'\b',body[1]):
            raise RuntimeError('selected fixed storage ABI not linked consistently')
        candidate=EVENT_PROFILES[a.pcm_1440_event_margin][0].encode()
        format_marker=b'pcm_1440_session=1'
        if (candidate in raw.read_bytes())!=a.pcm_1440_session or (format_marker in raw.read_bytes())!=a.pcm_1440_session:
            raise RuntimeError('selected1440B session contract not linked consistently')
        if a.pcm_1440_session and b'ws63-pcm-psk4m-mcs10-v5-experimental' in raw.read_bytes():
            raise RuntimeError('mixed320B/1440B service profiles in session image')
        if (b'RX_FLOW_HOST poll_first_us=' in raw.read_bytes())!=a.pcm_1440_session:
            raise RuntimeError('selected1440B native RX observation not linked consistently')
        if (b'RX_EVENTS_END generation=' in raw.read_bytes())!=a.pcm_1440_session:
            raise RuntimeError('selected1440B native callback trace not linked consistently')
        (out/'rx-event-link-audit.json').write_text(json.dumps(linked_rx_events(disassembly,nm,
            (out/(prefix+'.map')).read_text(),a.pcm_1440_session,
            turn_elf=(out/(prefix+'.elf')).read_bytes() if a.vendor_turn else None),indent=2)+'\n')
        (out/'rx-copy-link-audit.json').write_text(json.dumps(linked_rx_copy(disassembly,nm,
            a.pcm_1440_session or a.pcm_rx_checked_copy),indent=2)+'\n')
    linked_policy(raw.read_bytes(),disassembly,a.pcm_session)
    review_version=5 if a.pcm_body_periodic and not a.pcm_late_complete else (4 if a.pcm_receive_budget else 3)
    if a.service_channel:
        from event_fence_evidence import anomaly_linked,cancel_linked
        (out/'event-anomaly-link-audit.json').write_text(json.dumps(anomaly_linked(disassembly,out),indent=2)+'\n')
        if a.native_event_source:
            from event_fence_evidence import event_source_linked
            (out/'event-source-link-audit.json').write_text(json.dumps(event_source_linked(disassembly,out),indent=2)+'\n')
        if a.native_period_cost:
            from native_prepare_evidence import linked_placement
            (out/'native-prepare-placement.json').write_text(json.dumps(linked_placement(out,a.native_prepare_sram,a.pcm_submit_sram,opening_reuse=a.pcm_submit_sram),indent=2)+'\n')
            from event_fence_evidence import period_cost_linked
            (out/'period-cost-link-audit.json').write_text(json.dumps(period_cost_linked(disassembly,out),indent=2)+'\n')
            if a.native_period_irq_clock:
                from event_fence_evidence import period_irq_clock_linked
                (out/'period-irq-clock-link-audit.json').write_text(json.dumps(period_irq_clock_linked(disassembly,out),indent=2)+'\n')
        (out/'cancel-trace-link-audit.json').write_text(json.dumps(cancel_linked(disassembly,out),indent=2)+'\n')
        from business_review_evidence import linked_business_review
        (out/'business-review-link-audit.json').write_text(json.dumps(linked_business_review(disassembly,out,version=review_version,buffer_version=1,frame_version=1),indent=2)+'\n')
    if not a.repair_probe:
        (out/'startup-link-audit.json').write_text(json.dumps(linked_startup(raw.read_bytes(),disassembly,nm,a.startup_policy),indent=2)+'\n')
    if a.service_channel and not a.peer_discovery:
        (out/'service-channel-link-audit.json').write_text(json.dumps(audit_service_channel_link(disassembly),indent=2)+'\n')
    if a.pcm_service_timing:
        if a.pcm_controller_clock_capture:
            from controller_clock_evidence import linked_controller_clock
            (out/'controller-clock-link-audit.json').write_text(json.dumps(
                linked_controller_clock(out,a.pcm_controller_clock_use,rx_only=a.pcm_rx_controller_clock,
                                        split=a.pcm_rx_last_good),indent=2)+'\n')
        from service_timing_evidence import linked_service_timing,linked_deferred_reporting
        from wake_budget_evidence import linked_wake_budget
        from audit_radio_math import linked_math,linked_periodic_math
        if a.pcm_session:
            from fault_origin_evidence import linked as fault_origin_linked
            (out/'core-fault-link-audit.json').write_text(json.dumps(fault_origin_linked(disassembly,out,tx_order=True),indent=2)+'\n')
            from channel_fault_evidence import linked as channel_fault_linked
            (out/'channel-fault-link-audit.json').write_text(json.dumps(channel_fault_linked(disassembly,out),indent=2)+'\n')
        if a.pcm_body_psk4m and a.pcm_relay_source:
            from source_clock_evidence import linked
            (out/'source-clock-link-audit.json').write_text(json.dumps(linked(disassembly,out),indent=2)+'\n')
        if a.pcm_rx_wake_drain:
            from rx_wake_drain_evidence import linked as rx_wake_drain_linked
            (out/'rx-wake-drain-link-audit.json').write_text(json.dumps(rx_wake_drain_linked(disassembly,out),indent=2)+'\n')
        if a.pcm_idle_timeout:
            from relay_source_evidence import idle_linked
            (out/'idle-timeout-link-audit.json').write_text(json.dumps(idle_linked(disassembly,out,idle_timeout_version),indent=2)+'\n')
        if a.pcm_defer_source_arm:
            from source_clock_evidence import arm_linked
            (out/'source-arm-link-audit.json').write_text(json.dumps(arm_linked(disassembly,out),indent=2)+'\n')
        if a.pcm_publish_atomic:
            from publish_atomic_evidence import linked
            (out/'publish-atomic-link-audit.json').write_text(json.dumps(linked(disassembly,out),indent=2)+'\n')
        if a.pcm_tx_controller_first:
            from tx_clock_evidence import linked
            (out/'tx-clock-link-audit.json').write_text(json.dumps(linked(disassembly,out),indent=2)+'\n')
        if a.pcm_tx_clock_fallback:
            from tx_clock_evidence import linked_timeout
            (out/'tx-timeout-clock-link-audit.json').write_text(json.dumps(linked_timeout(disassembly,out,split=retention_composed),indent=2)+'\n')
        (out/'service-timing-link-audit.json').write_text(json.dumps(linked_service_timing(disassembly,a.pcm_source_budget,True,a.pcm_receive_budget,a.pcm_clock_failure_capture,a.pcm_clock_deadline,a.pcm_controller_clock_use,a.pcm_late_complete,radio_anchor=True,media_update=a.iob_media_update,retirement_join=True,receipt=True,body_periodic=a.pcm_body_periodic,symbols=nm,ready_project=a.pcm_ready_project,rx_clock_trace=a.pcm_rx_clock_trace,rx_clock_budget=a.pcm_rx_clock_budget,rx_controller=a.pcm_rx_controller_clock,rx_retention_entry=a.pcm_rx_last_good,direct_shape=True,prepared_view=a.pcm_body_periodic,prepared_plan=a.pcm_body_periodic,opening_reuse=True),indent=2)+'\n')
        from service_timing_evidence import linked_tx_flush
        (out/'tx-flush-link-audit.json').write_text(json.dumps(linked_tx_flush(disassembly,out,a.pcm_tx_only_flush),indent=2)+'\n')
        if a.pcm_late_complete:
            from service_timing_evidence import linked_late_complete
            (out/'late-complete-link-audit.json').write_text(json.dumps(linked_late_complete(disassembly,out,
                a.pcm_late_response_us,a.pcm_late_clock_error_us),indent=2)+'\n')
        (out/'deferred-report-link-audit.json').write_text(json.dumps(linked_deferred_reporting(disassembly,nm,
            body_periodic=a.pcm_body_periodic,paced=a.pcm_retired_output_pacing),indent=2)+'\n')
        (out/'wake-budget-link-audit.json').write_text(json.dumps(linked_wake_budget(disassembly),indent=2)+'\n')
        if a.pcm_source_jobs:
            from wake_budget_evidence import linked_source_jobs
            (out/'source-job-link-audit.json').write_text(json.dumps(linked_source_jobs(disassembly,relay=a.pcm_relay_source),indent=2)+'\n')
        if a.pcm_r1_failures:
            from wake_budget_evidence import linked_r1_failures
            (out/'r1-failure-link-audit.json').write_text(json.dumps(linked_r1_failures(disassembly),indent=2)+'\n')
        if a.pcm_control_due:
            from relay_budget_evidence import linked_control_due
            (out/'control-due-link-audit.json').write_text(json.dumps(linked_control_due(disassembly,out,auth_budget=a.pcm_auth_budget),indent=2)+'\n')
        if a.pcm_due_guard_trace:
            from due_guard_evidence import linked_due_guard
            (out/'due-guard-link-audit.json').write_text(json.dumps(linked_due_guard(disassembly,out),indent=2)+'\n')
        if a.pcm_host_history:
            from wake_budget_evidence import linked_host_history
            (out/'host-history-link-audit.json').write_text(json.dumps(linked_host_history(disassembly,out),indent=2)+'\n')
        if a.pcm_host_stages:
            from wake_budget_evidence import linked_host_stages
            (out/'host-stage-link-audit.json').write_text(json.dumps(linked_host_stages(disassembly,out),indent=2)+'\n')
        if a.pcm_post_phases:
            from wake_budget_evidence import linked_post_phases
            (out/'post-phase-link-audit.json').write_text(json.dumps(linked_post_phases(disassembly,out,relay=a.pcm_relay_source),indent=2)+'\n')
        if a.pcm_relay_budget:
            from relay_budget_evidence import linked_relay_budget
            (out/'relay-budget-link-audit.json').write_text(json.dumps(linked_relay_budget(disassembly,a.pcm_kernel_context,a.pcm_response_priority),indent=2)+'\n')
        if a.pcm_kernel_context:
            from kernel_context_evidence import linked_kernel_context
            (out/'kernel-context-link-audit.json').write_text(json.dumps(linked_kernel_context(out),indent=2)+'\n')
        if a.pcm_schedule_trace:
            from kernel_context_evidence import linked_schedule_trace
            (out/'schedule-trace-link-audit.json').write_text(json.dumps(linked_schedule_trace(out),indent=2)+'\n')
        from kernel_context_evidence import linked_response_priority
        (out/'response-priority-link-audit.json').write_text(json.dumps(linked_response_priority(disassembly,out,a.pcm_response_priority,
            relay_ready=a.pcm_relay_ready_priority),indent=2)+'\n')
        if a.pcm_due_service:
            from relay_budget_evidence import linked_due_service
            (out/'due-service-link-audit.json').write_text(json.dumps(linked_due_service(disassembly,a.pcm_due_service_stage,a.pcm_due_priority,out,after_source=a.pcm_due_after_source),indent=2)+'\n')
        if a.pcm_due_before_source:
            from relay_budget_evidence import linked_before_source
            (out/'before-source-link-audit.json').write_text(json.dumps(linked_before_source(disassembly,out),indent=2)+'\n')
        if a.pcm_channel_due:
            from relay_budget_evidence import linked_channel_due
            (out/'channel-due-link-audit.json').write_text(json.dumps(linked_channel_due(disassembly,out),indent=2)+'\n')
        if a.pcm_rx_task_dispatch:
            from relay_budget_evidence import linked_rx_task_dispatch
            (out/'rx-task-dispatch-link-audit.json').write_text(json.dumps(linked_rx_task_dispatch(disassembly,out,a.pcm_body_task_service,
                control_service=a.pcm_body_control_service,control_revision=2 if a.pcm_body_control_service else 1,held_first=a.pcm_body_due_first,prepared=a.pcm_prepared_tx_first),indent=2)+'\n')
        if a.pcm_rx_after_llcp:
            from rx_wake_drain_evidence import linked_after_llcp
            (out/'rx-after-llcp-link-audit.json').write_text(json.dumps(
                linked_after_llcp(disassembly,out,source=a.pcm_source_after_llcp),indent=2)+'\n')
        if a.pcm_source_after_auth:
            from rx_wake_drain_evidence import linked_after_auth
            (out/'source-after-auth-link-audit.json').write_text(json.dumps(
                linked_after_auth(disassembly,out),indent=2)+'\n')
        if a.pcm_channel_tail_rx:
            from rx_wake_drain_evidence import linked_channel_tail_rx
            (out/'channel-tail-rx-link-audit.json').write_text(json.dumps(
                linked_channel_tail_rx(disassembly,out),indent=2)+'\n')
        if a.pcm_submit_drain:
            from relay_budget_evidence import linked_submit_drain
            (out/'submit-drain-link-audit.json').write_text(json.dumps(linked_submit_drain(disassembly,out),indent=2)+'\n')
        (out/'radio-math-link-audit.json').write_text(json.dumps(linked_math(disassembly,radio_anchor=True,opening_reuse=True),indent=2)+'\n')
        (out/'periodic-identity-math-link-audit.json').write_text(json.dumps(linked_periodic_math(disassembly,out,radio_anchor=True),indent=2)+'\n')
    if a.control_node:
        (out/'ssap-handoff-link-audit.json').write_text(json.dumps(ssap_handoff_link(disassembly,pcm_session=a.pcm_session),indent=2)+'\n')
    if a.device_discovery:
        (out/'discovery-radio-link-audit.json').write_text(json.dumps(discovery_radio_link(disassembly,a.device_connect,a.device_server),indent=2)+'\n')
    if a.query_responder:
        checks={name:not cold_control_call_witness(disassembly,'ws63_audio_control_poll',name)
                for name in ('ssapc_find_structure','audio_service_properties_discovery_begin','audio_ws63_host_attach')}
        checks['native_ingress']=cold_control_call_witness(disassembly,'__wrap_ssap_recv_tm_data_cbk','ws63_query_responder_ingress')
        checks['server_wait']=cold_control_call_witness(disassembly,'ws63_audio_control_poll','query_responder_wait')
        checks['configured_mtu_direction']=cold_control_call_witness(disassembly,'ws63_audio_control_poll','ssapc_exchange_info_req') != a.query_responder_passive_mtu
        if a.query_responder_passive_mtu:
            checks['formal_server_callback_gate']=cold_control_call_witness(disassembly,'ws63_audio_control_poll','query_responder_mtu_result')
        checks['local_source_bind']=cold_control_call_witness(
            disassembly,'ws63_audio_control_poll','audio_service_session_bind_local_source') == a.query_source_config
        checks['peer_source_read']=cold_control_call_witness(
            disassembly,'ws63_audio_control_poll','audio_service_properties_query_peer_source') == a.query_peer_source
        if a.query_native_parent:
            checks['native_parent_after_configuration']=all(cold_control_call_witness(disassembly,caller,callee)
                for caller,callee in (('ws63_audio_control_poll','query_native_parent'),
                    ('query_native_parent','audio_service_session_configured_pair'),
                    ('query_native_parent','ws63_native_llcp_parent')))
        if a.query_native_auth:
            checks['native_auth_armed_before_pairing']=all(cold_control_call_witness(disassembly,caller,callee)
                for caller,callee in (('ws63_audio_control_poll','query_native_auth_arm'),
                    ('query_native_auth_arm','ws63_parent_auth_arm_before_media')))
            initiating = a.query_native_open and a.pcm_client_radio_role == 'T'
            auth_start = 'query_native_auth_start'
            starter = 'ws63_audio_control_poll' if initiating else 'query_native_auth_arm'
            other = 'query_native_auth_arm' if initiating else 'ws63_audio_control_poll'
            checks['native_auth_starts_from_expected_owner'] = (
                cold_control_call_witness(disassembly, starter, auth_start) and
                not cold_control_call_witness(disassembly, other, auth_start) and
                cold_control_call_witness(disassembly, auth_start, 'ws63_parent_auth_begin'))
            if a.parent_fresh_pair:
                checks['native_auth_uses_existing_peer_removal'] = all(cold_control_call_witness(disassembly,caller,callee)
                    for caller,callee in (('ws63_audio_control_poll','ws63_parent_unpair_begin'),
                        ('ws63_audio_control_poll','ws63_parent_unpair_poll'),
                        ('ws63_parent_unpair_begin','sle_remove_paired_remote_device')))
        if a.query_native_open:
            after_config = 'query_vendor_b0' if a.vendor_b0_probe else 'audio_service_session_channel_bind'
            checks['native_open_after_configuration']=all(cold_control_call_witness(disassembly,caller,callee)
                for caller,callee in (('ws63_audio_control_poll','query_native_open_arm'),
                    ('query_native_open_arm','audio_service_session_configured_pair'),
                    ('query_native_open_arm',after_config)))
            if a.query_vendor_install:
                checks['vendor_plan_from_active_open']=cold_control_call_witness(
                    disassembly,'work_open','ws63_vendor_open_plan')
                checks['vendor_guard_on_first_map']=cold_control_call_witness(
                    disassembly,'first_map_capture','ws63_vendor_first_guard')
                if a.vendor_b2_map:
                    checks['vendor_b2_event_guard']=cold_control_call_witness(
                        disassembly,'evt_task_gle_iob_start_cbk','ws63_vendor_b2_map_check')
                if a.vendor_install_check:
                    for entry in ('ws63_parent_crypto_install_iob','ws63_parent_crypto_iob_live'):
                        checks[entry+'_readback']=cold_control_call_witness(
                            disassembly,entry,'ws63_child_install_matches')
                        if a.vendor_link_check:
                            checks[entry+'_link_check']=cold_control_call_witness(
                                disassembly,entry,'ws63_link_setup_sample')
                    if a.vendor_iv_last:
                        checks['child_enable_key_iv_sites']=child_init_order(
                            disassembly,nm)==(0x138ec2,0x138ea6,0x138e8a)
                    if a.vendor_bmic_input:
                        for callee in ('ws63_bmic_distinct_input','ws63_bmic_setter_args'):
                            checks[callee]=cold_control_call_witness(disassembly,'ws63_parent_crypto_install_iob',callee)
                        checks['bmic_verified_parent_delivery']=cold_control_call_witness(
                            disassembly,'capture','ws63_crypto_task_ac2_delivery_locked')
                    if a.vendor_parent_iv:
                        checks['parent_iv_owned_copy']=cold_control_call_witness(
                            disassembly,'ws63_parent_crypto_install_iob','ws63_copy_parent_input')
                    if a.vendor_tx_retire:
                        checks['retire_clock_call']=cold_control_call_witness(
                            disassembly,('native_' if a.vendor_turn else '')+'evt_task_gle_iob_flush_and_free_txnode',
                            '__wrap_dts_gle_read_cur_clock')
                        checks['retire_clock_sample']=cold_control_call_witness(
                            disassembly,'__wrap_dts_gle_read_cur_clock','ws63_native_tx_flush_clock')
                        checks['retire_after_close']=cold_control_call_witness(
                            disassembly,'tx_ledger_report','tx_retire_report')
                    if a.vendor_rxpd_window:
                        checks['edge_at_descriptor']=cold_control_call_witness(
                            disassembly,'evt_task_gle_iob_process_rx_desc_isr','rxpd_edge')
                        checks['edge_after_close']=cold_control_call_witness(
                            disassembly,'tx_ledger_report','rx_event_report')
                if a.vendor_ac1:
                    checks.update(ac1_responder_link(disassembly))
                if a.vendor_ac2:
                    checks.update(ac2_responder_link(disassembly,nm))
                if a.query_peer_control:
                    checks.update(query_peer_control_link(disassembly, nm, media=a.query_media))
                    if a.query_media:
                        checks['native_rx_length_zero_and_content']=query_rx_length_link(disassembly,nm)
            if a.vendor_b0_probe:
                checks['isolated_vendor_b0_publisher']=(
                    cold_control_call_witness(disassembly,'query_vendor_b0','ws63_native_llcp_vendor_b0_send') and
                    cold_control_call_witness(disassembly,'query_vendor_b0','ws63_native_llcp_release_owned') and
                    not cold_control_call_witness(disassembly,'query_native_open_arm','audio_service_session_channel_bind'))
            if a.vendor_b2_probe:
                checks['isolated_vendor_b2_publisher']=all(cold_control_call_witness(disassembly,caller,callee)
                    for caller,callee in (
                        ('query_native_open_arm','query_vendor_b2'),
                        ('query_vendor_b2','ws63_native_llcp_initial_map_request'),
                        ('query_vendor_b2','ws63_native_llcp_vendor_b2_send'),
                        ('query_vendor_b2','ws63_native_llcp_open_map_release')))
        if not all(checks.values()):raise RuntimeError('Passive query role mismatch: '+repr(checks))
        (out/'query-responder-link-audit.json').write_text(json.dumps(checks,indent=2)+'\n')
    if dynamic_peer and not a.query_responder:
        checks={f'{caller}->{callee}':cold_control_call_witness(disassembly,caller,callee)
            for caller,callee in (
                ('ws63_audio_control_poll','audio_service_properties_discovery_begin'),
                ('ws63_audio_control_poll','audio_service_properties_discovery_poll'),
                ('ws63_audio_control_poll','audio_service_properties_discovery_snapshot'),
                ('audio_service_properties_read','audio_service_peer_client_read'),
                ('audio_service_properties_found','audio_service_peer_client_found'),
                ('audio_service_peer_client_begin','audio_as_peer_cache_begin'),
                ('audio_service_peer_client_poll','ws63_native_connection_quiescent'),
                ('audio_service_peer_client_poll','ws63_native_ssap_local_idle'),
                ('audio_service_peer_client_poll','audio_as_peer_cache_store'),
                ('audio_service_peer_client_poll','audio_as_peer_cache_select'),
                ('audio_service_peer_client_poll','peer_read_issue'),
                ('peer_read_issue','ssapc_read_req'),
                ('audio_as_peer_cache_select','audio_as_peer_select_pcm'),
                ('audio_service_peer_client_retire','ws63_native_ssap_quiescent'),
                ('audio_service_peer_client_retire','audio_as_peer_cache_retire'))}
        if a.peer_session:
            for caller,callee in (
                ('ws63_audio_control_poll','audio_service_properties_discovery_media'),
                ('ws63_audio_control_poll','audio_service_session_bind_peer'),
                ('ws63_audio_control_poll','audio_ws63_host_attach'),
                ('ws63_audio_control_poll','audio_pcm_endpoint_attach'),
                ('audio_service_session_peer_prepare','audio_service_properties_discovery_prepare'),
                ('audio_service_properties_discovery_prepare','audio_service_peer_client_prepare'),
                ('audio_service_peer_client_prepare','prepare_cache_begin'),
                ('prepare_cache_begin','audio_as_peer_cache_begin'),
                ('audio_service_peer_client_prepare','audio_as_peer_cache_store'),
                ('audio_service_peer_client_prepare','audio_as_peer_cache_select'),
                ('audio_service_peer_client_prepare','ws63_native_connection_quiescent'),
                ('audio_service_peer_client_prepare','ws63_native_ssap_local_idle'),
                ('audio_service_peer_client_prepare','peer_read_issue'),
                ('configure_finish','audio_service_session_peer_readback'),
                ('audio_service_session_peer_readback','audio_service_properties_discovery_verify'),
                ('audio_service_properties_discovery_verify','audio_service_peer_client_verify'),
                ('audio_service_peer_client_verify','audio_as_peer_check_ap'),
                ('audio_service_peer_client_verify','peer_read_issue')):
                checks[caller+'->'+callee]=cold_control_call_witness(disassembly,caller,callee)
            # configure() may inline into the actual coordinator. Require
            # the complete positive path, never just an uncalled helper symbol.
            checks['backend_configure_path->peer_prepare']=(
                cold_control_call_witness(disassembly,'audio_session_backend_poll','audio_service_session_peer_prepare') or
                cold_control_call_witness(disassembly,'audio_session_backend_poll','configure') and
                cold_control_call_witness(disassembly,'configure','audio_service_session_peer_prepare'))
        else:
            for callee in ('audio_ws63_host_attach','audio_pcm_endpoint_attach','audio_service_session_bind','pcm_commission_begin'):
                checks['no_control_attach_'+callee]=not cold_control_call_witness(disassembly,'ws63_audio_control_poll',callee)
        if not all(checks.values()):raise RuntimeError('Peer discovery link scope mismatch: '+repr(checks))
        (out/('peer-session-link-audit.json' if a.peer_session else 'peer-discovery-link-audit.json')).write_text(json.dumps({
            'scope':'linked actual discovery/identity/configured-AP verification/formal session; no hardware acceptance' if a.peer_session else
            'real peer reads/selection only; not media or generic connection acceptance','checks':checks},indent=2)+'\n')
        # These ownership contracts also apply without a media endpoint. Keep
        # the actual native queue/producer/timer proofs, not PCM acceptance.
        (out/'owned-hci-timer-link-audit.json').write_text(json.dumps(owned_timer_edges(disassembly,nm,(out/(prefix+'.map')).read_text(),free_gate=parent_auth or a.hci_fragment_probe),indent=2)+'\n')
        (out/'connection-link-audit.json').write_text(json.dumps(audit_connection_link(nm,disassembly),indent=2)+'\n')
        (out/'hci-rx-link-audit.json').write_text(json.dumps(audit_hci_rx_link(nm,disassembly),indent=2)+'\n')
    if a.pcm_session and not a.peer_discovery:
        if a.pcm_tx_envelope:
            from pcm_session_evidence import linked_tx_envelope
            (out/'tx-envelope-link-audit.json').write_text(json.dumps(linked_tx_envelope(disassembly,out),indent=2)+'\n')
        if a.pcm_rx_envelope:
            from pcm_session_evidence import linked_rx_envelope
            (out/'rx-envelope-link-audit.json').write_text(json.dumps(linked_rx_envelope(disassembly,out),indent=2)+'\n')
        from relay_budget_evidence import linked_rx_notification
        from service_timing_evidence import linked_receive_admission
        (out/'receive-admission-link-audit.json').write_text(json.dumps(linked_receive_admission(disassembly,out,a.pcm_due_priority,revision=2,cold_control=a.pcm_cold_control),indent=2)+'\n')
        (out/'rx-notification-link-audit.json').write_text(json.dumps(linked_rx_notification(disassembly),indent=2)+'\n')
        if not a.device_discovery and not a.peer_discovery:
            (out/'pcm-session-link-audit.json').write_text(json.dumps(audit_pcm_session_link(disassembly,a.pcm_reconfigure,a.pcm_period_switch,a.pcm_playout_tracking,a.pcm_secure,a.pcm_service_timing,a.pcm_receive_budget,a.pcm_clock_failure_capture,a.pcm_clock_deadline,a.pcm_controller_clock_use,a.pcm_late_complete,a.pcm_cold_control,a.pcm_pending_start_rx,bool(a.pcm_start_hold_node),a.pcm_start_hold_node==a.control_node,a.pcm_due_after_source,media_update=a.iob_media_update,stop_cancel=a.pcm_stop_cancel,stop_slow=bool(a.pcm_stop_sink_node),body_transport=a.pcm_body_transport,body_periodic=a.pcm_body_periodic,symbols=nm,ready_project=a.pcm_ready_project,relay_source=a.pcm_relay_source,rx_clock_trace=a.pcm_rx_clock_trace,rx_clock_budget=a.pcm_rx_clock_budget,rx_controller=a.pcm_rx_controller_clock,rx_retention_entry=a.pcm_rx_last_good,direct_shape=True,source_owner=a.pcm_source_owner,source_slot=a.pcm_source_owner,source_timer=a.pcm_source_timer,prepared_view=a.pcm_body_periodic,prepared_plan=a.pcm_body_periodic,post_auth_claim=a.pcm_source_after_auth),indent=2)+'\n')
        if a.pcm_baseline_journal or a.pcm_body_periodic:
            journal_audit='body-periodic-control-journal-link-audit.json' if a.pcm_body_periodic else 'baseline-journal-link-audit.json'
            (out/journal_audit).write_text(json.dumps(baseline_journal_link(disassembly,body_periodic=a.pcm_body_periodic),indent=2)+'\n')
        (out/'owned-hci-timer-link-audit.json').write_text(json.dumps(owned_timer_edges(disassembly,nm,(out/(prefix+'.map')).read_text(),free_gate=parent_auth or a.hci_fragment_probe),indent=2)+'\n')
        if a.pcm_recovery:(out/'recovery-link-audit.json').write_text(json.dumps(audit_recovery_link(disassembly,bool(a.pcm_stop_node)),indent=2)+'\n')
        (out/'acquisition-probe-link-audit.json').write_text(json.dumps(audit_acquisition_probe_link(disassembly,a.pcm_fail_node==a.control_node),indent=2)+'\n')
        if a.pcm_stop_node:(out/'preinit-stop-link-audit.json').write_text(json.dumps(audit_stop_probe_link(disassembly,a.control_node==a.pcm_stop_node),indent=2)+'\n')
        (out/'connection-link-audit.json').write_text(json.dumps(audit_connection_link(nm,disassembly),indent=2)+'\n')
        (out/'hci-rx-link-audit.json').write_text(json.dumps(audit_hci_rx_link(nm,disassembly),indent=2)+'\n')
        present=' ws63_native_hci_fragment_probe' in nm
        if present!=a.hci_fragment_probe:raise RuntimeError('Diagnostic fragment probe presence mismatch')
        if a.hci_fragment_probe:
            def probe_body(name):
                m=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
                if not m:raise RuntimeError('Missing probe function: '+name)
                return m.group(1)
            checks={
                'probe_called_after_endpoint':'<ws63_native_hci_fragment_probe>' in probe_body('ws63_audio_control_poll'),
                'uses_native_allocator':'<btos_new>' in probe_body('ws63_native_hci_fragment_probe'),
                'uses_native_reassembly':'<gle_hci_acb_data_recv>' in probe_body('ws63_native_hci_fragment_probe'),
                'clear_calls_observed_native_free':'<__wrap_btos_free>' in probe_body('gle_hci_clear_recv_buffer'),
                'observer_preserves_native_free':'<btos_free>' in probe_body('__wrap_btos_free'),
                'report_on_retirement':'<ws63_native_hci_fragment_probe_report>' in probe_body('retire_pcm_watch'),
            }
            if not all(checks.values()):raise RuntimeError('Fragment diagnostic call-site mismatch: '+repr(checks))
            (out/'hci-fragment-probe-link-audit.json').write_text(json.dumps({'scope':'diagnostic native retention/free only; NOT RF/PCM acceptance','checks':checks},indent=2)+'\n')
    if native_config and not a.peer_discovery:
        (out/'config-link-audit.json').write_text(json.dumps(audit_config_link(disassembly,a.pcm_1440_session or a.vendor_turn,not a.repair_probe,a.service_channel),indent=2)+'\n')
        if not a.repair_probe:
            (out/'event-fence-link-audit.json').write_text(json.dumps(native_event_fence_link(disassembly,a.pcm_1440_session or a.vendor_turn),indent=2)+'\n')
    if a.service_channel and not a.peer_discovery:
        (out/'tx-drain-link-audit.json').write_text(json.dumps(linked_tx_drain(disassembly),indent=2)+'\n')
    if not a.repair_probe:
        (out/'host-link-audit.json').write_text(json.dumps(audit_host_link(nm,disassembly,bool(a.control_node)),indent=2)+'\n')
        if parent_auth:
            from hci_event_evidence import linked as hci_event_link, linked_nodes as hci_node_link, linked_context as hci_context_link
            (out/'hci-event-link-audit.json').write_text(json.dumps(hci_event_link(disassembly,nm,nodes=True),indent=2)+'\n')
            (out/'hci-context-link-audit.json').write_text(json.dumps(hci_context_link(disassembly,nm),indent=2)+'\n')
            (out/'hci-node-link-audit.json').write_text(json.dumps(hci_node_link(disassembly,nm,(out/(prefix+'.map')).read_text()),indent=2)+'\n')
            from security_hci_evidence import linked as security_hci_link
            (out/'security-hci-link-audit.json').write_text(json.dumps(security_hci_link(disassembly,nm,version=2),indent=2)+'\n')
        (out/'llcp-link-audit.json').write_text(json.dumps(audit_llcp_link(disassembly,secure=a.pcm_secure,
            build=out,workspace=a.service_channel,query_server=a.device_server and not media_endpoint,
            vendor_context=a.query_vendor_context,vendor_b0_tx_length=a.vendor_b0_tx_length,
            vendor_turn=a.vendor_turn),indent=2)+'\n')
        plan=next((line for line in nm.splitlines() if line.endswith(' audio_iob_plan_build')),None)
        if not plan or ' T ' not in plan: raise RuntimeError('IOB plan compiler not linked')
        required_airtime='audio_iob_psk2_airtime' if a.pcm_psk4m or a.vendor_ft2_p0 else 'audio_iob_gfsk_airtime'
        if not any(line.endswith(' '+required_airtime) and ' T ' in line for line in nm.splitlines()):
            raise RuntimeError('selected standard airtime calculator not linked: '+required_airtime)
        (out/'iob-plan-link.json').write_text(json.dumps({
            'symbol':plan,'scope':'typed plan compiler linked; no native scheduler installation or RF validation',
            'verified_native_airtime_adapter':False,'normal_iso_ready':False},indent=2)+'\n')
    if parent_auth:
        from audit_crypto_producers import linked_publish,linked_worker_ownership,linked_task_ownership,linked_aes_quiet,linked_aes_tasks
        (out/'crypto-publish-link-audit.json').write_text(json.dumps(linked_publish(disassembly,nm),indent=2)+'\n')
        (out/'crypto-worker-link-audit.json').write_text(json.dumps(linked_worker_ownership(disassembly,nm),indent=2)+'\n')
        (out/'crypto-tasks-link-audit.json').write_text(json.dumps(linked_task_ownership(disassembly,nm),indent=2)+'\n')
        (out/'crypto-aes-quiet-link-audit.json').write_text(json.dumps(linked_aes_quiet(disassembly,nm),indent=2)+'\n')
        (out/'crypto-aes-tasks-link-audit.json').write_text(json.dumps(linked_aes_tasks(disassembly,nm,message_custody=True),indent=2)+'\n')
        from audit_crypto_messages import linked as linked_crypto_messages
        (out/'crypto-messages-link-audit.json').write_text(json.dumps(linked_crypto_messages(disassembly,nm),indent=2)+'\n')
        from audit_crypto_epoch import linked as linked_crypto_epoch
        (out/'crypto-parent-epoch-link-audit.json').write_text(json.dumps(linked_crypto_epoch(disassembly,nm),indent=2)+'\n')
        from audit_task_heap import linked as linked_task_heap
        (out/'crypto-task-heap-link-audit.json').write_text(json.dumps(linked_task_heap(disassembly,nm),indent=2)+'\n')
        from audit_ecc_boundary import linked as linked_ecc_boundary
        (out/'crypto-ecc-boundary-link-audit.json').write_text(json.dumps(linked_ecc_boundary(disassembly,nm),indent=2)+'\n')
        from audit_service_abi import host_mp_linked,pair_context_linked
        (out/'host-mp-link-audit.json').write_text(json.dumps(host_mp_linked(disassembly,nm),indent=2)+'\n')
        (out/'security-pair-context-link-audit.json').write_text(json.dumps(pair_context_linked(disassembly,nm,version=2),indent=2)+'\n')
        from audit_timer import sm_timer_edges
        (out/'owned-sm-timer-link-audit.json').write_text(json.dumps(sm_timer_edges(disassembly,nm,(out/(prefix+'.map')).read_text(),free_gate=True),indent=2)+'\n')
        from parent_auth_evidence import linked_auth, linked_iso_install, linked_secure_pcm, linked_security_queue
        (out/'security-queue-link-audit.json').write_text(json.dumps(linked_security_queue(nm,disassembly),indent=2)+'\n')
        (out/'parent-auth-link-audit.json').write_text(json.dumps(linked_auth(disassembly,ssap_recheck=a.parent_auth_after_pcm,material=True,
            before_media=a.pcm_secure,auth_budget=a.pcm_auth_budget,query_responder=a.query_native_auth,
            query_initiator=a.query_native_open and a.pcm_client_radio_role=='T'),indent=2)+'\n')
        if a.pcm_auth_budget:
            from auth_budget_evidence import linked as linked_auth_budget
            (out/'auth-budget-link-audit.json').write_text(json.dumps(linked_auth_budget(disassembly,out),indent=2)+'\n')
        if a.pcm_core_scan:
            from core_scan_evidence import linked as linked_core_scan
            (out/'core-scan-link-audit.json').write_text(json.dumps(linked_core_scan(disassembly,out),indent=2)+'\n')
        (out/'private-iso-install-link-audit.json').write_text(json.dumps(linked_iso_install(disassembly,out,publication=True),indent=2)+'\n')
        if a.pcm_crypto_identity_cache:
            from parent_auth_evidence import linked_identity_cache
            (out/'crypto-identity-cache-link-audit.json').write_text(json.dumps(linked_identity_cache(disassembly,out),indent=2)+'\n')
            if a.pcm_body_restart:
                from parent_auth_evidence import linked_retained_identity
                (out/'retained-identity-link-audit.json').write_text(json.dumps(linked_retained_identity(disassembly,out),indent=2)+'\n')
        if a.pcm_secure:
            from audit_syncword_math import linked as linked_syncword_math,linked_validation
            (out/'syncword-math-link-audit.json').write_text(json.dumps(linked_syncword_math(disassembly,nm),indent=2)+'\n')
            (out/'syncword-validation-link-audit.json').write_text(json.dumps(linked_validation(disassembly,nm),indent=2)+'\n')
            from parent_auth_evidence import linked_identity_encoding
            (out/'crypto-identity-encoding-link-audit.json').write_text(json.dumps(linked_identity_encoding(disassembly,out),indent=2)+'\n')
        if a.pcm_secure and (not a.query_native_auth or a.query_media):
            (out/'secure-pcm-link-audit.json').write_text(json.dumps(linked_secure_pcm(disassembly,out,media_rebind=True,
                vendor_ft2_p0=a.vendor_ft2_p0),indent=2)+'\n')
    # Produce the same loader/app package shape used by the authorized flasher,
    # while the candidate retains a distinct name and never rewrites backups.
    shutil.copy2(sdk/'output/ws63/acore/boot_bin/root_loaderboot_sign.bin',out/'loaderboot.bin')
    sys.path.insert(0,str(sdk/'tools/pkg')); from packet_create import packet_bin
    packet_bin(str(out/(prefix+'-app.fwpkg')),[
        f"{out/'loaderboot.bin'}|0x0|0x200000|0",
        f"{out/(prefix+'-sign.bin')}|0x230000|{signed.stat().st_size:#x}|1",
    ])
    if a.pcm_session and not a.peer_discovery:
        from tx_acceptance_evidence import linked_acceptance
        (out/'tx-acceptance-link-audit.json').write_text(json.dumps(linked_acceptance(disassembly,
            'ws63_native_tx_submit_input_window' if a.pcm_body_periodic else
            'ws63_native_tx_submit_input_origin' if a.pcm_body_transport else
            'ws63_native_tx_submit_window' if a.pcm_service_timing else 'ws63_native_tx_submit_origin'),indent=2)+'\n')
        if a.pcm_tx_checked_copy:
            from tx_acceptance_evidence import linked_copy
            (out/'tx-copy-link-audit.json').write_text(json.dumps(linked_copy(disassembly,composition=a.pcm_body_periodic),indent=2)+'\n')
        if a.pcm_tx_native_frontier:
            from tx_acceptance_evidence import linked_native_frontier
            (out/'tx-native-frontier-link-audit.json').write_text(json.dumps(linked_native_frontier(disassembly,input_single_lock=a.pcm_input_single_lock),indent=2)+'\n')
        if a.pcm_tx_native_frontier and a.pcm_body_periodic:
            from tx_acceptance_evidence import linked_preparation
            (out/'tx-prepare-link-audit.json').write_text(json.dumps(linked_preparation(disassembly,out,version=2 if a.pcm_input_single_lock else 1),indent=2)+'\n')
        if a.pcm_tx_irq_cost:
            from kernel_context_evidence import audit_irq_cost
            (out/'tx-irq-cost-link-audit.json').write_text(json.dumps(audit_irq_cost(out,rejected=a.pcm_tx_reject_cost),indent=2)+'\n')
        if a.pcm_prepared_tx_first:
            from prepared_tx_evidence import linked as prepared_linked
            (out/'prepared-tx-link-audit.json').write_text(json.dumps(prepared_linked(disassembly,out),indent=2)+'\n')
        if a.pcm_source_priority:
            from relay_budget_evidence import linked_source_priority
            (out/'source-priority-link-audit.json').write_text(json.dumps(linked_source_priority(disassembly,out,post_flush=a.pcm_body_task_service,prepared=a.pcm_prepared_tx_first),indent=2)+'\n')
        if a.pcm_body_due_first:
            from body_due_first_evidence import linked
            (out/'body-due-first-link-audit.json').write_text(json.dumps(linked(disassembly,out),indent=2)+'\n')
        if a.pcm_host_continuation:
            from host_continuation_evidence import linked
            (out/'host-continuation-link-audit.json').write_text(json.dumps(linked(disassembly,out),indent=2)+'\n')
        if a.pcm_body_restart and a.pcm_relay_source and a.pcm_post_phases:
            from source_distribution_evidence import linked as source_distribution_linked
            (out/'source-distribution-link-audit.json').write_text(json.dumps(source_distribution_linked(out),indent=2)+'\n')
            if a.pcm_pre_tx_ingress and a.pcm_tx_only_flush:
                from source_distribution_evidence import core_linked
                (out/'source-core-entry-link-audit.json').write_text(json.dumps(core_linked(out),indent=2)+'\n')
        if a.pcm_core_dispatch:
            from source_distribution_evidence import dispatch_linked
            (out/'source-core-dispatch-link-audit.json').write_text(json.dumps(dispatch_linked(out),indent=2)+'\n')
        if a.pcm_preclaim_trace:
            from source_distribution_evidence import preclaim_trace_linked
            (out/'source-preclaim-trace-link-audit.json').write_text(json.dumps(preclaim_trace_linked(out,irq=a.pcm_preclaim_irq),indent=2)+'\n')
        if a.pcm_source_timer:
            from relay_source_evidence import source_timer_linked
            guarded_rx=a.pcm_rx_entry and (a.pcm_due_priority or a.pcm_body_task_service)
            (out/'source-timer-link-audit.json').write_text(json.dumps(
                source_timer_linked(disassembly,out,prearm=a.pcm_source_wake_once,
                    cadence=a.pcm_source_wake_once,rx_entry=a.pcm_rx_entry,rx_full=a.pcm_rx_entry,
                    rx_retry=a.pcm_rx_entry,rx_guarded_retry=guarded_rx,rx_advance=guarded_rx),indent=2)+'\n')
        if a.pcm_source_handoff:
            from source_handoff_evidence import linked
            (out/'source-handoff-link-audit.json').write_text(json.dumps(linked(disassembly,out,internal=a.pcm_internal_handoff),indent=2)+'\n')
        if a.pcm_relay_source:
            from relay_source_evidence import linked as relay_linked,source_copy_target
            relay_audit=relay_linked(disassembly,out,source_owner=a.pcm_source_owner,source_prepare=a.pcm_source_prepare,
                host_claim=a.pcm_host_source_claim,post_auth_claim=a.pcm_source_after_auth)
            if a.pcm_source_owner:
                copy_owner='source_poll_owned' if a.pcm_host_source_claim else 'audio_pcm_source_poll_observed'
                entry=source_copy_target(relay_audit['selected'][copy_owner]['instructions'])
                if entry!='audio_submit_source_before':raise RuntimeError('source-slot v1 requires the actual stamped core constructor')
                relay_audit['source_slot_version']=1;relay_audit['source_copy_entry']=entry
            (out/'relay-source-link-audit.json').write_text(json.dumps(relay_audit,indent=2)+'\n')
            if a.pcm_source_jobs and a.pcm_service_timing:
                from relay_source_evidence import release_linked
                if b'SOURCE_RELEASE version=%u ' not in raw.read_bytes():
                    raise RuntimeError('linked source release metadata missing')
                if a.pcm_tx_irq_cost and b'SOURCE_ARM version=1 ' not in raw.read_bytes():
                    raise RuntimeError('linked same-token timer arm metadata missing')
                (out/'source-release-link-audit.json').write_text(json.dumps(release_linked(disassembly,out,irq_entry=a.pcm_tx_irq_cost,arm=a.pcm_tx_irq_cost,source_owner=a.pcm_source_owner,host_claim=a.pcm_host_source_claim),indent=2)+'\n')
        if a.pcm_post_tx_cost:
            from post_tx_cost_evidence import linked
            (out/'post-tx-cost-link-audit.json').write_text(json.dumps(linked(disassembly,out),indent=2)+'\n')
        selected=a.pcm_media_loss_node==a.control_node
        present=' audio_media_loss_probe_drop' in nm
        if selected!=present:raise RuntimeError('Media loss diagnostic presence mismatch')
        if selected:
            checks=media_loss_link_audit(disassembly)
            (out/'media-loss-link-audit.json').write_text(json.dumps(checks,indent=2)+'\n')
    files={str(q.relative_to(out)):{'size':q.stat().st_size,'sha256':hashlib.sha256(q.read_bytes()).hexdigest()}
           for q in sorted(out.rglob('*')) if q.is_file()}
    (out/'manifest.json').write_text(json.dumps({'command':command,'driver_command':driver_command,'entry':prefix,
        'status':'M0 integration candidate; normal SSAP/ISO/backend incomplete; NOT an accepted audio release',
        'repository':provenance,'control_node':a.control_node,'llcp_binding_audit':bool(a.control_node),
        'service_channel_audit':a.service_channel and not a.peer_discovery,
        'service_channel_context':a.service_channel,
        'pcm_session_context':a.pcm_session,
        'native_tx_drain_version':1 if a.service_channel else 0,
        'native_rx_drain_version':1 if a.service_channel else 0,
        'native_rx_custody_version':int(a.pcm_session and a.service_channel),
        'acquisition_normalization_version':2 if a.service_channel else 0,
        'radio_business_review_version':review_version if a.service_channel else 0,
        'radio_review_catalog_version':3 if a.vendor_ft2_p0 else 2 if a.query_vendor_context or a.pcm_gfsk2m else 1,
        'radio_native_review_version':(2 if a.pcm_body_periodic else 1) if a.service_channel else 0,
        **({'pcm_gfsk2m_version':1} if a.pcm_gfsk2m else {}),
        **({'pcm_gfsk2m_ac1_version':1} if a.pcm_gfsk2m_ac1 else {}),
        **({'pcm_gfsk2m_stop_journal_version':1} if a.pcm_gfsk2m_stop_journal else {}),
        'radio_buffer_contract_version':int(a.service_channel),
        'radio_frame_contract_version':int(a.service_channel),
        'iob_parameter_exchange_version':1 if a.iob_parameters else 0,
        'iob_update_empty_phase_version':int(a.iob_update_empty),
        'iob_media_update_phase_version':int(a.iob_media_update),
        'pcm_body_media_update_version':int(a.pcm_body_media_update),
        'pcm_body_media_return_version':int(a.pcm_body_media_update),
        'iob_media_retirement_version':2*int(a.iob_media_update),
        'iob_parameter_runtime_owner_version':1 if a.iob_parameters else 0,
        'iob_parameter_runtime_exercise_version':1 if a.iob_runtime_exercise else 0,
        'pcm_zero_trace_version':2 if a.pcm_default_zero_trace else int(a.pcm_zero_trace),
        'pcm_default_zero_trace_version':int(a.pcm_default_zero_trace),
        'native_llcp_tx_identity_version':int(bool(a.control_node)),
        'service_channel_live_map_version':int(bool(a.service_channel)),
        'service_channel_map_binding_version':int(bool(a.service_channel)),
        'service_channel_open_map_arbiter_version':2 if a.service_channel else 0,
        'service_channel_open_map_entry_version':2 if a.service_channel else 0,
        'service_channel_clock_retry_version':1 if a.service_channel else 0,
        'service_channel_open_admission_version':1 if a.service_channel else 0,
        'service_channel_first_parent_version':1 if a.service_channel else 0,
        'service_channel_selected_parent_version':2 if a.pcm_body_periodic else int(a.iob_media_update),
        'service_channel_initial_map_version':1 if a.service_channel else 0,
        'pcm_retired_report_version':(4 if a.pcm_body_periodic else 3 if a.pcm_baseline_journal else 2) if a.pcm_session and not a.pcm_cold_control else 0,
        'pcm_fault_source_version':1 if a.pcm_session and not a.pcm_cold_control else 0,
        'pcm_fault_stream_version':int(a.pcm_body_periodic and (a.pcm_restart or a.pcm_reconfigure) and not a.pcm_cold_control),
        'pcm_baseline_journal_version':1 if a.pcm_baseline_journal else 0,
        'device_discovery_radio_version':(3 if a.device_server else 2 if a.device_connect else 1) if a.device_discovery else 0,
        'device_discovery_only':a.device_discovery and not (a.device_connect or a.device_server),
        'query_responder_passive_mtu':a.query_responder_passive_mtu,
        'query_source_config':a.query_source_config,
        'query_peer_source':a.query_peer_source,
        'query_native_parent':a.query_native_parent,
        'query_native_auth':a.query_native_auth,
        'query_native_open':a.query_native_open,
        'query_vendor_context':a.query_vendor_context,
        'query_vendor_install':a.query_vendor_install,
        **({'query_peer_control':True} if a.query_peer_control else {}),
        **({'query_media':True,'query_media_link_audit':True} if a.query_media else {}),
        **({'query_restart_version':1, 'query_restart_frames':[300,300],
            'query_restart_ramp_offsets':[0,4],'query_retire_track_version':2} if a.query_restart else {}),
        **({'vendor_child_map_version':1} if a.vendor_child_map else {}),
        **({'vendor_tx_pd_version':1} if a.vendor_tx_pd else {}),
        **({'vendor_b2_map_version':1} if a.vendor_b2_map else {}),
        **({'vendor_install_check_version':1} if a.vendor_install_check else {}),
        **({'vendor_link_check_version':1} if a.vendor_link_check else {}),
        **({'vendor_iv_last_version':1} if a.vendor_iv_last else {}),
        **({'vendor_tx_retire_version':2 if a.query_restart else 1} if a.vendor_tx_retire else {}),
        **({'vendor_rxpd_window_version':1} if a.vendor_rxpd_window else {}),
        **({'vendor_ac1_version':1} if a.vendor_ac1 else {}),
        **({'vendor_ac2_version':1} if a.vendor_ac2 else {}),
        **({'parent_protection_probe_version':1} if a.parent_protection_probe else {}),
        **({'vendor_parent_iv_version':1} if a.vendor_parent_iv else {}),
        **({'vendor_bmic_input_version':1} if a.vendor_bmic_input else {}),
        **({'vendor_query_rx_map_version':1} if a.vendor_bmic_input else {}),
        **({'vendor_flush_first_version':1} if a.vendor_flush_first else {}),
        **({'vendor_turn_version':1} if a.vendor_turn else {}),
        **({'vendor_ft2_p0':True,'vendor_ft2_profile':VENDOR_FT2_P0} if a.vendor_ft2_p0 else {}),
        **({'vendor_ccm_selector_version':2, 'vendor_slot_trace_version':1} if a.vendor_ccm_selector else {}),
        **({'vendor_rx_guard_version':1,'vendor_rx_label_version':1} if a.vendor_rx_guard else {}),
        **({'vendor_receipt_version':1,'vendor_receipt_long_version':1,
            'vendor_receipt_ac2_order_version':1} if a.vendor_receipt else {}),
        **({'vendor_rx_base_version':1} if a.vendor_rx_base else {}),
        'vendor_b0_probe':a.vendor_b0_probe,
        'vendor_b2_probe':a.vendor_b2_probe,
        'query_responder_version':1 if a.query_responder else 0,
        'query_responder_primary_observation_version':2 if a.query_responder else 0,
        'device_server_version':2 if a.device_server else 0,
        'device_server_peer_sdk_order':(a.device_server_peer or '026300000001') if a.device_server else None,
        'device_server_address_sdk_order':(a.device_server_address or '026300000002') if a.device_server else None,
        'native_ssap_handoff_version':2*int(bool(a.control_node)),
        'device_connect_version':2 if a.device_connect else 0,
        'pcm_body_transport_version':(2 if a.pcm_body_periodic else 1) if a.pcm_body_transport else 0,
        'pcm_body_periodic_version':int(a.pcm_body_periodic),
        'pcm_core_fault_diag_version':int(a.pcm_session),
        'pcm_channel_fault_diag_version':int(a.pcm_session),
        'native_event_anomaly_version':int(bool(a.service_channel)),
        'native_event_source_version':int(a.native_event_source),
        'native_period_cost_version':2 if a.native_period_cost else 0,
        'native_period_irq_clock_version':int(a.native_period_irq_clock),
        'native_acb_timeout_version':int(a.native_acb_timeout),
        'pcm_irq_queue_version':int(a.pcm_irq_queue),
        'pcm_irq_iob_span_version':int(a.pcm_irq_iob_span),
        **({'pcm_irq_entry_clock_version':1} if irq_entry_clock else {}),
        'pcm_relay_ready_priority_version':int(a.pcm_relay_ready_priority),
        'native_prepare_sram_version':int(a.native_prepare_sram),
        'pcm_submit_sram_version':int(a.pcm_submit_sram),
        'pcm_submit_o2_version':int(a.pcm_submit_o2),
        'native_cancel_trace_version':int(bool(a.service_channel)),
        'native_cancel_source_version':int(a.native_cancel_source),
        'pcm_idle_cancel_observation_version':int(a.native_cancel_source and idle_timeout_version==1),
        'pcm_source_clock_diag_version':int(a.pcm_body_psk4m and a.pcm_relay_source),
        'pcm_source_slack_version':3 if a.pcm_tx_reserve else 2 if a.pcm_source_slack else 0,
        'pcm_source_trace_defer_version':int(a.pcm_source_trace_defer),
        'pcm_parent_entry_timing_version':int(bool(a.pcm_session)),
        'pcm_idle_timeout_version':idle_timeout_version,
        'pcm_rx_wake_drain_version':rx_wake_version,
        **({'pcm_relay_submit_defer_version':1} if a.pcm_relay_submit_defer else {}),
        **({'pcm_host_deadline_defer_version':1} if a.pcm_host_deadline_defer else {}),
        **({'pcm_retired_output_pacing_version':1} if a.pcm_retired_output_pacing else {}),
        'pcm_defer_source_arm_version':int(a.pcm_defer_source_arm),
        'pcm_publish_atomic_version':int(a.pcm_publish_atomic),
        'pcm_tx_controller_first_version':int(a.pcm_tx_controller_first),
        'pcm_tx_clock_fallback_version':int(a.pcm_tx_clock_fallback),
        'pcm_internal_handoff_version':int(a.pcm_internal_handoff),
        'pcm_prepared_tx_first_version':int(a.pcm_prepared_tx_first),
        'pcm_rx_controller_clock_version':int(a.pcm_rx_controller_clock),
        'pcm_rx_controller_capture_version':int(a.pcm_rx_controller_clock),
        'pcm_rx_pair_diag_version':int(a.pcm_rx_controller_clock),
        'pcm_rx_last_good_version':retention_version,
        'pcm_rx_clock_trace_version':(3 if a.pcm_rx_controller_clock else 2 if a.pcm_rx_clock_budget else 1) if a.pcm_rx_clock_trace else 0,
        'pcm_rx_clock_budget_version':int(a.pcm_rx_clock_budget),
        'pcm_body_psk4m_version':int(a.pcm_body_psk4m),
        'pcm_rx_identity_diag_version':2 if a.pcm_body_periodic else 1,
        'pcm_body_fault_callbacks_version':int(a.pcm_body_periodic),
        'pcm_body_restart_version':int(a.pcm_body_restart),
        'pcm_body_timing_policy_version':(2 if a.pcm_body_host_budget_us is not None else 1) if a.pcm_body_periodic else 0,
        'pcm_body_host_budget_us':a.pcm_body_host_budget_us if a.pcm_body_host_budget_us is not None else 1000,
        'pcm_body_periodic_journal_version':int(a.pcm_body_periodic),
        'pcm_body_observation_version':int(a.pcm_body_transport and a.pcm_layout_capture and a.pcm_tx_envelope and a.pcm_rx_envelope),
        'pcm_tx_pressure_version':int(a.pcm_tx_pressure),
        'pcm_playout_wake_version':int(media_endpoint),
        'peer_discovery_version':1 if a.peer_discovery else 0,
        'peer_discovery_only':a.peer_discovery and not a.query_media,
        'peer_session_version':1 if a.peer_session else 0,
        'peer_prepare_version':1 if a.peer_session else 0,
        'pcm_rx_entry_version':(2 if a.pcm_body_periodic else 1) if a.pcm_rx_entry else 0,
        'native_crypto_publication_version':int(parent_auth),
        'child_crypto_failure_version':int(parent_auth),
        'pcm_rx_admission_trace_version':1 if a.pcm_rx_admission_trace else 0,
        'iob_diagnostic_phase_version':1 if a.iob_diagnostic_phase_ms is not None else 0,
        'iob_diagnostic_phase_ms':a.iob_diagnostic_phase_ms or 500,
        'iob_parameter_trace_version':1 if a.iob_retired_trace else 0,
        'pcm_retired_render_version':1 if a.iob_retired_trace else 0,
        'pcm_receive_cache_profile_version':1 if a.pcm_receive_cache_ms is not None else 0,
        'pcm_receive_cache_ms':a.pcm_receive_cache_ms or 60,
        'iob_parameter_timing_version':1 if a.iob_parameter_timing else 0,
        'native_reference_precheck_version':1 if a.service_channel else 0,
        'pcm_delivery_semantics_version':1 if a.pcm_service_timing else 0,
        'pcm_tx_rejection_semantics_version':1 if a.pcm_service_timing else 0,
        'pcm_sdu_receipt_version':1 if a.pcm_service_timing else 0,
        'pcm_selection_freshness_version':int(a.pcm_service_timing),
        'pcm_clock_failure_capture_version':(3 if a.pcm_clock_deadline else 1) if a.pcm_clock_failure_capture else 0,
        'pcm_clock_deadline_policy_version':2 if a.pcm_clock_deadline else 0,
        'pcm_controller_clock_capture_version':(2 if a.pcm_controller_clock_use else 1) if a.pcm_controller_clock_capture and not a.pcm_rx_controller_clock else 0,
        'pcm_controller_clock_provider_version':1 if a.pcm_controller_clock_use else 0,
        'pcm_session_audit':media_session,
        'pcm_stop_admission_version':2 if a.pcm_session else 0,
        'pcm_stop_tail_version':1 if a.pcm_session else 0,
        'pcm_stop_cancel_version':2*int(a.pcm_stop_cancel),
        'pcm_normal_stop_version':int(a.pcm_normal_stop),
        'pcm_application_radio_role_version':int(bool(a.pcm_client_radio_role)),
        'pcm_client_radio_role':{'G':0,'T':1}.get(a.pcm_client_radio_role,-1),
        'pcm_stop_slow_version':int(bool(a.pcm_stop_sink_node)),
        'pcm_stop_slow_node':a.pcm_stop_sink_node or 0,
        'pcm_stop_slow_us':a.pcm_stop_sink_delay_us or 0,
        'pcm_stop_failure_version':1 if a.pcm_session else 0,
        'pcm_tx_counter_window_audit':media_session,
        'pcm_tx_origin_audit':media_session,
        'pcm_source_credit_audit':media_session,
        'pcm_radio_task_clock_audit':media_session,
        'pcm_rx_identity_audit':media_session,
        'iob_radio_anchor_version':1 if a.service_channel else 0,
        'pcm_rx_task_window_audit':media_session,
        'pcm_tx_acceptance_audit':media_session,
        'native_tx_window_counter_version':1 if media_session else 0,
        'pcm_tx_checked_copy_experiment':a.pcm_tx_checked_copy,
        'pcm_tx_mcs_version':int(a.pcm_tx_mcs or a.vendor_ft2_p0),
        'pcm_fault_live_version':int(a.pcm_fault_live),
        'pcm_service_timing_experiment':a.pcm_service_timing,
        'pcm_source_budget_experiment':a.pcm_source_budget,
        'pcm_source_jobs_audit':a.pcm_source_jobs,
        'pcm_post_phase_version':1 if a.pcm_post_phases else 0,
        'pcm_source_flush_version':int(a.pcm_post_phases and a.pcm_body_task_service),
        'pcm_pre_tx_ingress_version':int(a.pcm_pre_tx_ingress),
        'pcm_post_tx_cost_version':int(a.pcm_post_tx_cost),
        'pcm_source_handoff_version':int(a.pcm_source_handoff),
        'pcm_relay_source_version':int(a.pcm_relay_source),
        'pcm_source_owner_version':int(a.pcm_source_owner),
        'pcm_source_accounting_version':int(a.pcm_source_owner),
        'pcm_source_relay_custody_version':int(a.pcm_source_owner),
        'pcm_source_deadline_wake_version':int(a.pcm_source_owner),
        'pcm_source_overdue_wake_version':2 if a.pcm_source_owner else 0,
        'pcm_source_slot_version':int(a.pcm_source_owner),
        'pcm_source_due_diag_version':int(a.pcm_relay_source),
        'pcm_source_release_version':(2 if a.pcm_tx_irq_cost else 1) if a.pcm_relay_source and a.pcm_source_jobs and a.pcm_service_timing else 0,
        'pcm_source_arm_version':1 if a.pcm_tx_irq_cost and a.pcm_relay_source and a.pcm_source_jobs and a.pcm_service_timing else 0,
        'pcm_host_continuation_version':int(a.pcm_host_continuation),
        'pcm_body_due_first_version':int(a.pcm_body_due_first),
        'pcm_body_controller_version':int(a.pcm_body_periodic and a.pcm_controller_clock_use),
        'pcm_tx_prepare_version':2 if a.pcm_input_single_lock else int(a.pcm_tx_native_frontier and a.pcm_body_periodic),
        'pcm_input_single_lock_version':int(a.pcm_input_single_lock),
        'pcm_source_partial_version':int(a.pcm_relay_source),
        'pcm_source_job_version':2 if a.pcm_relay_source else 1 if a.pcm_source_jobs else 0,
        'pcm_source_priority_version':int(a.pcm_source_priority),
        'pcm_post_flush_rearm_version':int(a.pcm_source_priority and a.pcm_body_task_service),
        'pcm_post_flush_held_rx_version':int(a.pcm_source_priority and a.pcm_body_task_service and a.pcm_source_timer),
        'pcm_rx_after_llcp_version':int(a.pcm_rx_after_llcp),
        **({'pcm_source_after_llcp_version':1} if a.pcm_source_after_llcp else {}),
        **({'pcm_source_after_auth_version':1} if a.pcm_source_after_auth else {}),
        **({'pcm_system_nmi_version':1} if a.pcm_system_nmi else {}),
        **({'pcm_runtime_irq_totals_version':2} if a.pcm_runtime_irq_totals else {}),
        **({'pcm_host_wall_version':1,'pcm_rx_reserve_irq_version':RX_RESERVE_IRQ_VERSION,
            'pcm_rx_entry_irq_version':RX_ENTRY_IRQ_VERSION} if a.pcm_host_wall else {}),
        **({'pcm_tx_cutoff_trace_version':1} if a.pcm_tx_cutoff_trace else {}),
        **({'pcm_channel_tail_rx_version':1} if a.pcm_channel_tail_rx else {}),
        'pcm_body_control_service_version':2 if a.pcm_body_control_service else 0,
        'pcm_body_task_service_version':1 if a.pcm_body_task_service else 0,
        'pcm_r1_failures_audit':a.pcm_r1_failures,
        'pcm_host_stage_version':(2 if a.pcm_control_due else 1) if a.pcm_host_stages else 0,
        'pcm_host_history_version':int(a.pcm_host_history),
        'pcm_body_host_history_version':int(a.pcm_body_periodic and a.pcm_host_history),
        'pcm_control_due_version':1 if a.pcm_control_due else 0,
        'pcm_response_priority_version':1 if a.pcm_response_priority else 0,
        'pcm_due_guard_trace_version':1 if a.pcm_due_guard_trace else 0,
        'pcm_relay_budget_audit':a.pcm_relay_budget,
        'pcm_kernel_context_version':1 if a.pcm_kernel_context else 0,
        'pcm_schedule_trace_version':1 if a.pcm_schedule_trace else 0,
        'pcm_due_service_experiment':a.pcm_due_service,
        'pcm_due_service_stage':a.pcm_due_service_stage,
        'pcm_due_priority_version':1 if a.pcm_due_priority else 0,
        'pcm_channel_due_version':1 if a.pcm_channel_due else 0,
        'pcm_rx_task_dispatch_version':1 if a.pcm_rx_task_dispatch else 0,
        'pcm_due_after_source_version':1 if a.pcm_due_after_source else 0,
        'pcm_due_before_source_version':1 if a.pcm_due_before_source else 0,
        'pcm_submit_drain_version':1 if a.pcm_submit_drain else 0,
        'pcm_rx_notification_audit':media_session,
        'pcm_wake_budget_audit':a.pcm_service_timing,
        'pcm_service_timing_policy':(service_timing_policy(a.pcm_source_budget,body_periodic=a.pcm_body_periodic,body_host_us=a.pcm_body_host_budget_us) if a.pcm_service_timing else None),
        'pcm_tx_frontier_version':int(a.pcm_service_timing),
        'pcm_tx_native_frontier_version':int(a.pcm_tx_native_frontier),
        'pcm_tx_accept_frontier_version':int(a.pcm_tx_native_frontier),
        'pcm_tx_irq_cost_version':int(a.pcm_tx_irq_cost),
        'pcm_tx_reject_cost_version':int(a.pcm_tx_reject_cost),
        'pcm_ready_project_version':int(a.pcm_ready_project),
        'parent_auth_after_pcm_experiment':a.parent_auth_after_pcm,
        'parent_auth_ssap_recheck':a.parent_auth_after_pcm,
        'parent_auth_existing_key':parent_auth,
        'parent_fresh_pair_experiment':a.parent_fresh_pair,
        'security_hci_owner_version':2 if parent_auth else 0,
        'security_hci_event_version':int(parent_auth),
        'security_hci_node_version':int(parent_auth),
        'pcm_secure_experiment':a.pcm_secure,
        'pcm_retained_restart_version':int(a.pcm_retained_restart),
        'pcm_secure_rebind_version':int(a.pcm_secure),
        'pcm_crypto_identity_encode_version':int(a.pcm_secure),
        'pcm_crypto_identity_cache_version':1 if a.pcm_crypto_identity_cache else 0,
        'pcm_body_retained_identity_version':int(a.pcm_body_restart and a.pcm_crypto_identity_cache),
        'pcm_psk4m_experiment':a.pcm_psk4m,
        'pcm_1440_pool_experiment':a.pcm_1440_pool,
        'pcm_1440_session_experiment':a.pcm_1440_session,
        'pcm_1440_wide_event_experiment':a.pcm_1440_wide_event,
        'pcm_1440_event_margin':a.pcm_1440_event_margin,
        'pcm_native_rx_flow_observation':a.pcm_1440_session,
        'pcm_native_rx_event_observation':a.pcm_1440_session,
        'pcm_native_rx_checked_copy':a.pcm_1440_session or a.pcm_rx_checked_copy,
        'pcm_rx_checked_copy_version':int(a.pcm_rx_checked_copy),
        'pcm_rx_handoff_copy_version':int(a.pcm_rx_handoff_copy),
        'pcm_native_radio_timing_observation':a.pcm_1440_session,
        'pcm_pool_capacity_bytes':1440 if a.pcm_1440_pool else 640,
        'pcm_layout_capture_experiment':a.pcm_layout_capture,
        'pcm_tx_prefix_marker_version':int(a.pcm_tx_prefix_marker),
        'pcm_tx_envelope_version':int(a.pcm_tx_envelope),
        'pcm_rx_envelope_version':int(a.pcm_rx_envelope),
        'pcm_rx_identity_version':int(a.pcm_rx_envelope),
        'pcm_gpio_trace_experiment':a.pcm_gpio_trace,
        'pcm_tx_align4_experiment':a.pcm_tx_align4,
        'pcm_tx_storage_version':int(a.pcm_session),
        'pcm_tx_storage_alignment':(1 if a.pcm_tx_unaligned_probe else 4) if a.pcm_session else 0,
        'pcm_tx_block_start_version':1 if a.pcm_tx_block_start else 0,
        'pcm_tx_unaligned_probe':a.pcm_tx_unaligned_probe,
        'pcm_wrong_key_role':a.pcm_wrong_key_role,
        'parent_auth_native_material':parent_auth,
        'crypto_worker_custody_version':int(parent_auth),
        'crypto_task_custody_version':int(parent_auth),
        'crypto_aes_quiet_version':2 if parent_auth else 0,
        'crypto_aes_task_custody_version':int(parent_auth),
        'crypto_message_custody_version':int(parent_auth),
        'crypto_parent_epoch_version':int(parent_auth),
        'crypto_task_heap_custody_version':int(parent_auth),
        'crypto_ecc_boundary_version':int(parent_auth),
        'crypto_host_mp_version':int(parent_auth),
        'crypto_pair_context_version':2 if parent_auth else 0,
        'crypto_hci_context_version':int(parent_auth),
        'pcm_playout_tracking_experiment':a.pcm_playout_tracking,
        'pcm_receive_budget_version':1 if a.pcm_receive_budget else 0,
        'pcm_late_complete_version':1 if a.pcm_late_complete else 0,
        'pcm_tx_flush_version':1 if a.pcm_tx_only_flush else 0,
        'pcm_late_retirement_version':1 if a.pcm_late_complete else 0,
        'pcm_late_response_us':a.pcm_late_response_us if a.pcm_late_complete else 0,
        'pcm_late_clock_error_us':a.pcm_late_clock_error_us if a.pcm_late_complete else 0,
        'pcm_service_duration_version':duration_revision,
        'pcm_delivery_distribution_version':1 if a.pcm_receive_budget else 0,
        'pcm_time_observation_version':1 if a.pcm_session else 0,
        'pcm_startup':a.startup_policy if not a.repair_probe else None,
        **({'sle_only_boot_version':2} if a.sle_only_boot else {}),
        'pcm_commissioning':'protocol-only' if media_endpoint else None,
        'iob_open_lead_events':(a.iob_open_lead_events or 40) if a.service_channel else None,
        'initial_parent_interval_us':(a.initial_parent_interval_us or 10000) if a.control_node else None,
        'parent_timeout_ms':(a.parent_timeout_ms or 5000) if a.control_node else None,
        'pcm_duration_ms':a.pcm_duration_ms or (1000 if (a.pcm_restart or a.pcm_reconfigure) else 3000),
        'pcm_20ms_experiment':a.pcm_20ms_experiment,
        'pcm_period_us':20000 if a.pcm_20ms_experiment else 10000,
        'pcm_sdu_bytes':1440 if a.pcm_1440_session else 640 if a.pcm_20ms_experiment else 320,
        'pcm_format':{'sample_rate_hz':48000 if a.pcm_1440_session else 16000,
            'interval_us':20000 if a.pcm_20ms_experiment else 10000,
            'sdu_bytes':1440 if a.pcm_1440_session else 640 if a.pcm_20ms_experiment else 320,
            'bits':24 if a.pcm_1440_session else 16,'channels':1,'signed_samples':1,'little_endian':1},
        'pcm_source_5ms_lead_experiment':a.pcm_source_5ms_lead,
        'pcm_source_lead_us':0 if a.pcm_service_timing else 5000 if a.pcm_source_5ms_lead or not a.pcm_20ms_experiment else 10000,
        'pcm_duration_explicit':a.pcm_duration_ms is not None,
        'pcm_reconfigure_experiment':a.pcm_reconfigure,
        'pcm_period_switch_experiment':a.pcm_period_switch,
        'pcm_rx_state_audit':media_endpoint,
        'pcm_rx_status_version':rx_status_image['pcm_observation_version'],
        'native_rx_status_report_linked':int(rx_status_image['report_linked']),
        'pcm_restart_experiment':a.pcm_restart,'pcm_recovery_experiment':a.pcm_recovery,
        'pcm_cycle_time_version':2 if a.pcm_restart or a.pcm_reconfigure or a.query_restart else 0,
        'pcm_cycle_tx_reject_version':int(a.pcm_timed_restart or a.pcm_body_restart),
        'pcm_source_distribution_version':int(a.pcm_body_restart and a.pcm_relay_source and a.pcm_post_phases),
        'pcm_core_dispatch_version':int(a.pcm_core_dispatch),
        'pcm_preclaim_trace_version':int(a.pcm_preclaim_trace),
        'pcm_preclaim_irq_version':3 if a.pcm_preclaim_irq else 0,
        'pcm_source_timer_version':3 if a.pcm_source_wake_once else int(a.pcm_source_timer),
        **({'pcm_rx_entry_wake_version':1,'pcm_rx_cover_retry_version':1,'pcm_rx_cover_advance_version':1}
           if a.pcm_source_timer and a.pcm_rx_entry else {}),
        **({'pcm_body_prepared_view_version':2} if a.pcm_body_periodic else {}),
        **({'pcm_collect_opening_reuse_version':2} if a.pcm_service_timing else {}),
        'pcm_source_irq_custody_version':int(a.pcm_source_wake_once and a.pcm_host_stages),
        'pcm_source_prepare_version':int(a.pcm_source_prepare),
        'pcm_host_source_claim_version':int(a.pcm_host_source_claim),
        **({'pcm_host_source_early_version':1} if a.pcm_host_source_early else {}),
        **({'pcm_claim_before_root_rx_version':1} if a.pcm_claim_before_root_rx else {}),
        'pcm_source_core_entry_version':int(a.pcm_body_restart and a.pcm_relay_source and a.pcm_post_phases and a.pcm_pre_tx_ingress and a.pcm_tx_only_flush),
        'pcm_timed_restart_version':int(a.pcm_timed_restart),
        'pcm_start_commit_version':int(a.pcm_session),
        'pcm_start_budget_version':int(a.pcm_timed_restart),
        'pcm_auth_budget_version':1 if a.pcm_auth_budget else 0,
        'pcm_core_scan_version':1 if a.pcm_core_scan else 0,
        'pcm_cold_control_version':2 if a.pcm_cold_control else 0,
        'pcm_pending_start_rx_version':2 if a.pcm_pending_start_rx else 0,
        'pcm_start_hold_version':1 if a.pcm_start_hold_node else 0,
        'pcm_start_hold_node':a.pcm_start_hold_node,
        'pcm_start_hold_us':a.pcm_start_hold_us,
        'pcm_start_hold_effective_us':a.pcm_start_hold_us if a.pcm_start_hold_node==a.control_node else 0,
        'pcm_stop_test_node':a.pcm_stop_node,
        'pcm_media_loss_node':a.pcm_media_loss_node,
        'pcm_fail_acquisition':{'node':a.pcm_fail_node,'after':a.pcm_fail_after} if a.pcm_fail_node else None,
        'pcm_preinit_stop_probe':bool(a.pcm_stop_node),
        'hci_fragment_probe':a.hci_fragment_probe,
        'pcm_host_stack_bytes':8192 if a.pcm_session else None,
        'iob_reject_audit': bool(a.control_node) and not a.iob_establish and not a.service_channel, 'iob_establish_audit':a.iob_establish,'channel_owner_audit':a.iob_establish,'event_map_audit':a.iob_establish,'iob_parent_loss_audit':a.iob_parent_loss,
        'syncword_audit': bool(a.control_node), 'radio_reference_audit':bool(a.control_node),
        'parent_context_audit':bool(a.control_node),'map_transaction_audit':a.require_map_transaction or a.map_update,'map_update_audit':a.map_update,'live_map_audit':a.live_map_update,'pcm_pdu_audit':a.pcm_pdu,'pcm_retirement_audit':a.pcm_pdu,'pcm_observation_audit':a.pcm_pdu,'periodic_sdu_audit':a.pcm_pdu,'tx_timing_audit':a.pcm_pdu,'pcm_prefill_audit':a.pcm_prefill,'pcm_source_stall_audit':a.pcm_source_stall,'service_db_audit':a.service_db,'service_properties_audit':a.service_properties,'service_config_audit':a.service_config,'service_event_audit':a.service_config and not a.service_channel,
        'native_config_installer_linked':native_config,'native_config_audit':a.native_config_audit,
        'native_timing_profile':a.native_timing_profile,
        'hardware_execution':False,'files':files},indent=2)+'\n')
    if a.native_acb_timeout:
        from prehost_failure_evidence import passive_timeout_linked
        (out/'acb-timeout-link-audit.json').write_text(json.dumps(passive_timeout_linked(out),indent=2)+'\n')
    if a.pcm_irq_queue:
        from irq_queue_evidence import linked as linked_irq_queue
        (out/'irq-queue-link-audit.json').write_text(json.dumps(linked_irq_queue(out),indent=2)+'\n')
    print(out); return 0


if __name__=='__main__': raise SystemExit(main())
