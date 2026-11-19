"""One native Host tail: cold boot ledger and selected linked call witnesses."""
from secure_pcm_evidence import _row


def observation(data,parent,version):
    marker=b'[AUDIOPCM] HOST_CONTINUATION '
    if type(version) is not int or version not in (0,1) or type(parent) is not int or not 0<parent<2**32:
        return dict(observation_pass=False,error='typed owner/revision0/1 required',full_acceptance=False)
    if not version:return dict(selected=False,observation_pass=marker not in data,full_acceptance=False)
    fields='version parent read checks posted executed cancelled deferred stale inline overflow deadline receive control queued epoch limit irq'
    r=_row(data,'HOST_CONTINUATION',fields,'PCM')
    checks=dict(owned=bool(r and r['version']==version and r['parent']==parent and r['read']==r['irq']==0 and
                          r['limit']==1 and r.get('scope')=='boot-native-work'),ledger=False,bounded=False,exercised=False)
    if checks['owned']:
        valid=all(0<=r[k]<2**32 for k in fields.split() if k!='read')
        checks['ledger']=bool(valid and r['queued']==0 and r['posted']==r['executed']+r['cancelled'])
        checks['bounded']=bool(valid and not r['inline'] and not r['overflow'] and
            r['checks']>=r['posted'] and 2*r['posted']<=r['epoch'] and
            max(r['deadline'],r['receive'],r['control'])<=r['posted']<=r['deadline']+r['receive']+r['control'])
        checks['exercised']=r['posted']>0 and r['executed']>0
    return dict(selected=True,record=r,checks=checks,observation_pass=all(checks.values()),
        scope='boot native work counter integrity/one-per-relay publication; not notification causality, response bound, PCM quality or RF',
        full_acceptance=False)


def linked(assembly,build):
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites
    names=('execute','host_continue','cancel','ws63_native_work_kick',
           'ws63_native_work_continuation_read','source_job_report','fsm_event_func_external')
    selected=selected_functions(image_layout(build),assembly,names);code={n:v['instructions'] for n,v in selected.items()}
    sites=lambda a,b:_sites(code[a],b)
    enqueue=lambda n:sites(n,'__wrap_fsm_event_func_external') or sites(n,'fsm_event_func_external')
    leave=sites('execute','source_host_leave');tail=sites('execute','host_continue')
    checks=dict(tail_after_original_job=len(leave)==len(tail)==1 and leave[0]<tail[0],
        one_tail_native_queue=len(enqueue('host_continue'))==1,
        original_relay_native_queue=len(enqueue('ws63_native_work_kick'))==1,
        pinned_native_queue_write=len(sites('fsm_event_func_external','fsm_q_buf_write'))==1,
        tail_checks_context=bool(sites('host_continue','osal_in_interrupt')) and bool(sites('host_continue','osal_get_current_tid')),
        cold_reader_used=bool(sites('source_job_report','ws63_native_work_continuation_read')),
        tail_has_no_direct_producer_radio_alloc_or_app=not any(op=='jalr' or re.search(r'<[^>]*(?:produce|audio_pcm|audio_poll|native_iob|native_tx|alloc|printk|free)[^>]*>',arg) for _,op,arg in code['host_continue']))
    if not all(checks.values()):raise ValueError('Host continuation sized link witnesses failed '+repr(checks))
    return dict(checks=checks,selected=selected,scope='selected exact ELF FUNC call-site order only; scalar identity/budget branches separately covered by actual C tests, not all CFG/ROM/kernel paths or timing proof',
        full_acceptance=False,hardware_execution=False)
