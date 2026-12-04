#!/usr/bin/env python3
"""Compiled empty-ISO update routing only; not execution, RF, PCM or AUTO proof."""
import re
from stack_audit import instructions


def linked(assembly,*,media=False,selected_parent=False,application_return=False,body_periodic=False,body_return=False,opening_reuse=False):
    if type(body_periodic) is not bool or body_periodic and not media:raise ValueError('BODY update requires explicit MEDIA owner')
    if type(body_return) is not bool or body_return and not body_periodic:raise ValueError('deferred return witness requires BODY update')
    if type(selected_parent) is not bool or selected_parent and not media:
        raise ValueError('selected parent routing requires explicit MEDIA profile')
    if type(application_return) is not bool or application_return and not media:
        raise ValueError('application return routing requires explicit MEDIA profile')
    if type(opening_reuse) is not bool or opening_reuse and not body_periodic:
        raise ValueError('opening reuse requires timed BODY update')
    bodies={}
    for m in re.finditer(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S):
        bodies.setdefault(m[1],[]).append(m[2])
    if body_periodic and 'receive_identity' not in bodies:
        clones=[name for name in bodies if re.fullmatch(r'receive_identity(?:\.(?:isra|constprop)\.\d+)+',name)]
        if len(clones)!=1:raise ValueError('unique BODY receive_identity source clone required')
        bodies['receive_identity']=bodies[clones[0]]
    def calls(name):
        if name not in bodies:raise ValueError('missing update function '+name)
        if len(bodies[name])!=1:raise ValueError('ambiguous update audit function '+name)
        return {m[1] for _,op,args in instructions(bodies[name][0]) if op in ('j','j16','jal','jal16','jalr')
                for m in [re.search(r'<([^>]+)>$',args)] if m}
    def reachable(name):
        pending=[name];seen=set();edges=set()
        while pending:
            n=pending.pop()
            if n in seen:continue
            seen.add(n);new=calls(n);edges.update(new)
            pending.extend(x for x in new if x in bodies and (x.startswith(('install_','update_','sync_advance','parent_guard','end_receipt','submit','period_arm_owned','schedule_publish_owned','future_owned','__wrap_evt_sched_update_acl_param_with_instant')) or
                media and x in ('ws63_native_iob_update_install_bind_media','ws63_service_update_submit','ws63_service_timing_submit_cutover','ws63_service_timing_submit',
                    'body_submit','ws63_service_update_submit_periodic','ws63_service_timing_submit_periodic_cutover','ws63_service_timing_submit_periodic','body_formal_returned')))
        return edges
    requirements={
        'ws63_service_channel_poll':{'ws63_service_update_poll'},
        'ws63_service_channel_event':{'ws63_service_update_event'},
        'ws63_service_update_poll':{'ws63_native_iob_update_install_bind','audio_iob_update_poll',
            'audio_iob_update_request','ws63_native_iob_update_commit','audio_iob_update_take',
            'ws63_native_iob_rx_phase_read'},
        'ws63_service_update_event':{'ws63_native_llcp_delivery','ws63_native_iob_update_control_event'},
        'install_arm':{'ws63_native_tx_drain_begin','ws63_native_iob_rx_drain_begin'},
        'install_readback':{'ws63_native_iob_schedule_claim','ws63_native_iob_schedule_refresh',
            'ws63_native_iob_period_arm_observe','ws63_native_iob_period_read','ws63_native_iob_update_checkpoint'},
        'install_publication_guard':{'ws63_native_llcp_update_guard_observe','audio_radio_unproject','audio_iob_parent_measure'},
        'ws63_native_llcp_update_guard_observe':{'lm_gle_acb_fsm_find_srv','ws63_native_llcp_event_map','ws63_native_llcp_first_map_check'},
        'ws63_native_iob_period_arm_observe':{'ws63_native_schedule_future_observe'},
        'ws63_native_schedule_future_observe':{'evt_sched_update_acl_param_with_instant'},
        '__wrap_evt_sched_update_acl_param_with_instant':{'evt_sched_update_acl_param_with_instant'},
        'ws63_native_iob_update_map_retire':{'ws63_native_llcp_update_map_release'},
        'ws63_native_llcp_send_update_owned':{'first_map_ready','fsm_send_msg'},
        'install_retired':{'ws63_native_iob_update_map_retire','ws63_native_llcp_update_map_read','ws63_native_iob_schedule_release','ws63_native_iob_rx_drain_quiescent',
            'ws63_native_iob_rx_epoch','ws63_native_iob_rx_drain_end','ws63_native_tx_drain_end'},
        'ws63_native_iob_event_leave':{'ws63_native_event_complete','end_receipt_capture'},
        'end_receipt_capture':{'ws63_native_event_check'},
        'evt_task_gle_iob_process_rx_desc_isr':{'ws63_native_iob_sync_track'},
        'evt_task_gle_iob_start_cbk':{'audio_sync_watch_event'},
        'audio_service_session_media_quiescent':{'ws63_service_update_report','ws63_service_channel_parameter_trace_report'},
    }
    if media:
        requirements['ws63_service_update_poll'].remove('ws63_native_iob_update_install_bind')
        requirements['ws63_service_update_poll'].add('ws63_native_iob_update_install_bind_media')
        requirements.update({
            'install_arm':{'ws63_native_iob_schedule_claim','install_media_prefix'},
            'install_media_prefix':{'ws63_iob_update_position','ws63_native_tx_prefix_read','ws63_native_iob_rx_prefix_read'},
            'ws63_native_tx_prefix_read':{'ws63_native_tx_current_group','list_head','list_size','security_ok'},
            'ws63_native_iob_rx_prefix_read':{'osal_in_interrupt','rx_owner','rx_healthy'},
            'install_retired':{'install_media_prefix','ws63_native_iob_schedule_release','ws63_native_iob_update_map_retire'},
            'receive_identity':{'ws63_native_iob_update_rx_axis','audio_iob_periodic_identify_at'},
            'ws63_native_iob_update_rx_axis':{'ws63_native_iob_update_timeline','ws63_native_iob_period_read'},
            'ws63_service_channel_submit_origin':{'ws63_service_update_submit','ws63_service_timing_submit_cutover'},
            'ws63_service_timing_submit':{'audio_iob_collect_select_cutover','ws63_native_tx_submit_window'},
            'audio_iob_collect_select_cutover':{'audio_iob_collect_at_cutover'},
            'update_receive':{'ws63_service_update_delivered'},
            'update_empty_guard':{'audio_get_state','audio_backend_generation'},
        })
        if body_periodic:
            requirements['ws63_service_channel_submit_origin']={'ws63_service_update_submit_periodic','ws63_service_timing_submit_periodic_cutover'}
            requirements['ws63_service_timing_submit']={'audio_iob_collect_assign_received_cutover'}
            requirements.pop('audio_iob_collect_select_cutover')
            requirements['audio_iob_collect_assign_received_cutover']={'audio_iob_collect_at_cutover'}
            if opening_reuse:
                requirements['audio_iob_collect_assign_received_cutover']={'collect_at_cutover'}
                requirements['collect_at_cutover']={'audio_iob_collect_project_origin','audio_radio_task_project'}
            requirements['ws63_service_update_submit_periodic']={'ws63_native_iob_update_timeline','ws63_service_timing_submit_periodic'}
    if selected_parent:
        requirements.update({
            'evt_task_gle_iob_start_cbk':{'audio_sync_watch_event','ws63_native_llcp_map_witness'},
            'map_report':{'selected_parent_report'},
            'selected_parent_report':{'ws63_native_iob_selected_parent_read'},
            'ws63_native_iob_selected_parent_read':{'osal_in_interrupt','__wrap_osal_irq_lock','__wrap_osal_irq_restore'},
        })
    if application_return:
        requirements['ws63_service_update_delivered']={'audio_backend_rx_returned'}
    if body_return:
        requirements['ws63_service_update_poll'].add('body_formal_returned')
        requirements['body_formal_returned']={'audio_backend_rx_returned','audio_get_state'}
    checks={name:required<=reachable(name) for name,required in requirements.items()}
    if not all(checks.values()):raise ValueError('empty ISO update instruction routes missing: '+repr(checks))
    return dict(scope='Compiled running PCM phase/prefix/timeline routing only; no execution or AUTO proof' if media else __doc__,
                profile='body-media' if body_periodic else 'media' if media else 'empty',selected_parent_version=int(selected_parent),
                application_return_version=int(application_return),
                body_return_version=int(body_return),
                checks=checks,full_acceptance=False,hardware_execution=False)
