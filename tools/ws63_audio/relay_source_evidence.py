"""Declared relay producer/Host metadata joins; no device actions or timing guarantee."""
from secure_pcm_evidence import _row


def revision(value):
    if type(value) is not int or value not in (0,1):
        raise ValueError('typed relay source revision0/1 required')
    return value


def epoch_attempts(data,parent,stream,scope,total,end):
    """Explicit v2: work stats reset at START; endpoint counters are cumulative."""
    from wake_budget_evidence import rows
    cycles=rows(data,'CYCLE','index generation submitted rejected irq')
    times=rows(data,'CYCLE_TIME','version index parent generation request_us start_us end_us period_us bytes valid frozen irq')
    source=_row(data,'SOURCE_RUN','version parent generation generated first_index last_index first_us last_us clock_errors irq','PCM')
    endpoint=_row(data,'RELAY_SOURCE_SCOPE','version parent generation produced pending running saturated irq','PCM')
    if (not scope or not total or not end or len(cycles)!=2 or len(times)!=2 or
        [c['index'] for c in cycles]!=[0,1] or [t['index'] for t in times]!=[0,1] or
        cycles[-1]['generation']!=stream or not 0<cycles[0]['generation']<stream<2**32):
        raise ValueError('v2 requires exact two retained source epochs')
    previous_submitted=previous_rejected=0;attempts=[]
    for c,t in zip(cycles,times):
        if (c['irq'] or c['generation']!=t['generation'] or t['version']!=2 or t['parent']!=parent or
            t['valid']!=1 or t['frozen']!=1 or t['irq'] or t['period_us']!=10000 or t['bytes']!=320 or
            not 0<t['request_us']<=t['start_us']<t['end_us']<2**64 or
            not previous_submitted<=c['submitted']<2**32 or not previous_rejected<=c['rejected']<2**32):
            raise ValueError('cycle source identity, chronology or monotonic counters')
        attempts.append(c['submitted']-previous_submitted+c['rejected']-previous_rejected)
        previous_submitted,previous_rejected=c['submitted'],c['rejected']
    if (times[1]['request_us']<times[0]['end_us'] or cycles[-1]['submitted']!=end['submitted'] or
        cycles[-1]['rejected']!=end['rejected'] or total['attempts']!=sum(attempts) or
        not endpoint or endpoint['parent']!=parent or endpoint['generation']!=stream or endpoint['produced']!=total['attempts'] or
        not source or any(source[k]!=v for k,v in dict(version=1,parent=parent,generation=stream,generated=attempts[-1],clock_errors=0,irq=0).items()) or
        not times[-1]['start_us']<=source['first_us']<=source['last_us']<=times[-1]['end_us'] or
        not 0<=source['first_index']<=source['last_index']<2**32 or not attempts[-1]):
        raise ValueError('per-START delta/public lifetime/source completion do not balance')
    return dict(attempts=attempts[-1],submitted=cycles[1]['submitted']-cycles[0]['submitted'],
        rejected=cycles[1]['rejected']-cycles[0]['rejected'])


def producers(data,parent,stream,jobs):
    from wake_budget_evidence import rows
    policy=_row(data,'RELAY_SOURCE_POLICY','version source_job irq','PCM')
    scope=_row(data,'RELAY_JOB_SCOPE','version parent generation max_producer_us max_producer_to_host_us irq','PCM')
    endpoint=_row(data,'RELAY_SOURCE_SCOPE','version parent generation produced pending deferred_host running saturated irq','PCM')
    if (not policy or policy['version']!=1 or policy['source_job']!=2 or policy['irq'] or
        policy.get('owner')!='existing-relay-slot' or policy.get('host')!='native-RX-TX-sink-timer' or policy.get('pool')!='existing-public-copy' or
        not scope or scope['version']!=1 or scope['parent']!=parent or scope['generation']!=stream or scope['irq'] or
        scope.get('total')!='due-to-Host-return' or scope.get('host')!='original-callback' or
        any(not 0<=scope[k]<2**64 for k in ('max_producer_us','max_producer_to_host_us')) or
        not endpoint or any(endpoint[k]!=v for k,v in dict(version=1,parent=parent,generation=stream,pending=0,running=0,saturated=0,irq=0).items()) or
        endpoint.get('owner')!='existing-relay-slot' or endpoint.get('scope')!='endpoint-lifetime' or
        not 0<endpoint['produced']<2**32 or not 0<=endpoint['deferred_host']<2**32):
        raise ValueError('missing/inconsistent declared relay policy or retired scopes')
    raw=rows(data,'RELAY_JOB_SAMPLE','version slot parent generation post index ticket producer_enter_us producer_exit_us irq')
    if len(raw)!=len(jobs):raise ValueError('missing/duplicate producer prefix')
    result=[]
    for p,j in zip(raw,jobs):
        if (p['version']!=1 or p['irq'] or any(p[k]!=j[k] for k in ('slot','parent','generation','post','index','ticket')) or
            not 0<j['due_us']<=p['producer_enter_us']<=j['generated_us']<=p['producer_exit_us']<=j['host_enter_us']<2**64):
            raise ValueError('producer/Host identity or nonoverlap changed')
        result.append(dict(j,producer_enter_us=p['producer_enter_us'],producer_exit_us=p['producer_exit_us']))
    if not result or endpoint['produced']<len(result):raise ValueError('producer lifetime coverage')
    if (scope['max_producer_us']<max(j['producer_exit_us']-j['producer_enter_us'] for j in result) or
        scope['max_producer_to_host_us']<max(j['host_enter_us']-j['producer_exit_us'] for j in result)):
        raise ValueError('producer prefix exceeds aggregate maximum')
    return result,dict(policy=policy,record=scope,endpoint=endpoint)


def failures(data,posts):
    from wake_budget_evidence import rows
    raw=rows(data,'R1_RELAY_JOB','version slot post kind source_post parent generation index ticket producer_enter_us producer_exit_us irq')
    if len(raw)!=len(posts):raise ValueError('missing/duplicate frozen producer source')
    result=[]
    for p,j in zip(raw,posts):
        if p['version']!=1 or p['irq'] or any(p[k]!=j[k] for k in ('slot','post','kind','source_post','parent','generation','index','ticket')):
            raise ValueError('frozen producer identity changed')
        if j['kind']:
            if not 0<j['due_us']<=p['producer_enter_us']<=j['generated_us']<=p['producer_exit_us']<=j['host_enter_us']<2**64:
                raise ValueError('frozen producer/Host clock order')
        elif p['producer_enter_us'] or p['producer_exit_us']:
            raise ValueError('unknown source invented a producer')
        result.append(dict(j,producer_enter_us=p['producer_enter_us'],producer_exit_us=p['producer_exit_us']))
    return result


def linked(assembly,build):
    """Sized selected call sites; not complete indirect dataflow, CFG or timing proof."""
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('audio_task','ws63_native_work_kick','audio_pcm_endpoint_produce',
        'audio_pcm_endpoint_poll_priority','ws63_native_work_source_external','execute')
    selected=selected_functions(image_layout(build),assembly,names)
    code={n:v['instructions'] for n,v in selected.items()}
    sites=lambda a,b:_sites(code[a],b)
    producer_calls=[a for a,op,_ in code['ws63_native_work_kick'] if op=='jalr']
    enqueue=sites('ws63_native_work_kick','__wrap_fsm_event_func_external')+sites('ws63_native_work_kick','fsm_event_func_external')
    forbidden=r'<[^>]*(?:audio_ws63_host_|ws63_native_(?:tx|iob|deadline)|audio_poll>|printk|malloc|kmalloc)[^>]*>'
    checks=dict(task_registers_producer=len(sites('audio_task','ws63_native_work_set_producer'))==1,
        producer_borrows_same_slot=bool(sites('audio_pcm_endpoint_produce','ws63_native_work_producer_owned') and sites('audio_pcm_endpoint_produce','ws63_native_work_producer_reasons')),
        pure_PCM_uses_public_copy=len(sites('audio_pcm_endpoint_produce','audio_submit_before'))==1,
        producer_before_original_enqueue=bool(len(producer_calls)==len(enqueue)==1 and producer_calls[0]<enqueue[0]),
        Host_receives_producer_note=len(sites('audio_pcm_endpoint_poll_priority','ws63_native_work_source_external'))==1,
        original_Host_callback=bool(sites('execute','source_host_enter') and sites('execute','source_host_leave') and sum(op=='jalr' for _,op,_ in code['execute'])==1),
        no_direct_native_or_log_in_producer=not any(re.search(forbidden,arg) for _,_,arg in code['audio_pcm_endpoint_produce']),
        no_active_observer_alloc_print_notify_or_timer=not any(re.search(r'<[^>]*(?:alloc|printk|notify|fsm_event|timer_(?:start|stop))[^>]*>',arg)
            for _,_,arg in code['ws63_native_work_source_external']))
    if not all(checks.values()):raise ValueError('relay producer/Host link boundary failed '+repr(checks))
    return dict(scope=linked.__doc__,checks=checks,selected=selected,
        registration_pointer_dataflow_proven=False,kernel_scheduling_proven=False,hardware_execution=False,full_acceptance=False)
