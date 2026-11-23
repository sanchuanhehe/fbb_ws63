"""Native FIFO-empty notification accounting; not SDU or timing acceptance."""
from secure_pcm_evidence import _row


def policy(build):
    v=build.get('pcm_rx_wake_drain_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed RX wake drain0/1 required')
    if v and (any(type(build.get(k)) is not int or build[k]!=1 for k in (
            'pcm_body_periodic_version','pcm_relay_source_version','pcm_body_task_service_version','pcm_normal_stop_version',
            'native_cancel_source_version','native_event_source_version')) or
        any(build.get(k,0) for k in ('pcm_idle_timeout_version','pcm_submit_drain_version',
            'pcm_defer_source_arm_version','pcm_publish_atomic_version','pcm_tx_controller_first_version',
            'pcm_internal_handoff_version','pcm_host_continuation_version'))):
        raise ValueError('isolated retained BODY/normal STOP/event/CANCEL owners required')
    return v


def observation(data,parent,version=0):
    if type(version) is not int or version not in (0,1):raise ValueError('typed RX wake drain0/1 required')
    tag=b'[AUDIOPCM] WORK_RX_DRAIN '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    fields='version parent read checks cleared preserved empty_wakes rejected mask saturated irq'
    p=_row(data,'WORK_RX_DRAIN',fields,'PCM')
    valid=bool(data.count(tag)==1 and p and set(p)==set(fields.split())|{'scope'} and
        all(type(p[k]) is int and 0<=p[k]<2**32 for k in fields.split()) and
        p['version']==1 and p['parent']==parent and p['read']==p['rejected']==p['saturated']==p['irq']==0 and
        p['mask']<=15 and p['cleared']<=p['checks'] and p['preserved']<=p['checks'] and
        p['scope']=='boot-native-FIFO-empty-not-SDU-count')
    return dict(selected=True,record=p,observation_pass=valid,
        exercised=bool(valid and p['cleared']),stale_wake_skipped=bool(valid and p['empty_wakes']),
        scope='Boot wake accounting,not source-only counts/CPU/time benefit/SDU/RF proof',full_acceptance=False)


def linked(assembly,build):
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('ws63_native_iob_poll_budget','ws63_native_work_receive_drained',
        'ws63_native_work_kick_notified','audio_task','tx_ledger_report','osal_irq_lock','osal_irq_restore')
    code=selected_functions(image_layout(build),assembly,names)
    calls=lambda n,t:_sites(code[n]['instructions'],t)
    checks=dict(native_fifo_ack_once=len(calls(names[0],names[1]))==1,
        ack_irq_lock=len(calls(names[1],'__wrap_osal_irq_lock'))==1 and len(calls(names[1],'__wrap_osal_irq_restore'))==1,
        ack_current_owner=bool(calls(names[1],'osal_get_current_tid')),
        ack_no_clock_callback_queue_log=not any(op=='jalr' or re.search(
            r'<[^>]*(?:tcxo|printk|alloc|Event|timer_|notify|fsm_event)[^>]*>',arg)
            for _,op,arg in code[names[1]]['instructions']),
        task_retains_fallback_and_event_paths=all(calls(names[3],target) for target in (
            'ws63_native_work_wait','ws63_native_work_kick','ws63_native_work_kick_notified')),
        notified_uses_existing_kick=len(calls(names[2],'ws63_native_work_kick'))==1,
        retired_report_reads_stats=bool(calls(names[4],'ws63_native_work_receive_stats')))
    from pathlib import Path
    from stack_audit import instructions
    ins=instructions(assembly);symbols=(Path(build)/'symbols.txt').read_text().splitlines()
    for n,target in (('__wrap_osal_irq_lock','osal_irq_lock'),('__wrap_osal_irq_restore','osal_irq_restore')):
        addresses=[int(p[0],16) for line in symbols if (p:=line.split()) and p[-1]==n]
        checks[n+'_fixed_forward']=len(addresses)==1 and [(op,arg) for at,op,arg in ins
            if addresses[0]<=at<addresses[0]+4]==[('j16',f'{code[target]["address"]:x} <{target}>')]
    checks['kernel_irq_lock']=len(calls('osal_irq_lock','ArchIntLock'))==1
    checks['kernel_irq_restore']=len(calls('osal_irq_restore','ArchIntRestore'))==1
    if not all(checks.values()):raise ValueError('RX wake drain sized-call witness '+repr(checks))
    return dict(checks=checks,functions={n:{k:v[k] for k in ('address','size')} for n,v in code.items()},
        scope='Selected sized call witnesses only;actual C tests cover FIFO/atomicity,not complete CFG or latency bound',full_acceptance=False)
