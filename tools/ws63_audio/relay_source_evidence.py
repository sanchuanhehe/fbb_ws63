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
        'audio_pcm_endpoint_poll_priority','ws63_native_work_source_external','execute',
        'source_host_leave','source_flush_finish','source_job_report')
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
        partial_frozen_at_job_return=bool(sites('source_host_leave','source_flush_finish')),
        partial_only_cold_task_read=bool(sites('source_job_report','ws63_native_work_source_partial_read')),
        original_Host_callback=bool(sites('execute','source_host_enter') and sites('execute','source_host_leave') and sum(op=='jalr' for _,op,_ in code['execute'])==1),
        no_direct_native_or_log_in_producer=not any(re.search(forbidden,arg) for _,_,arg in code['audio_pcm_endpoint_produce']),
        no_active_observer_alloc_print_notify_or_timer=not any(re.search(r'<[^>]*(?:alloc|printk|notify|fsm_event|timer_(?:start|stop))[^>]*>',arg)
            for _,_,arg in code['ws63_native_work_source_external']))
    if not all(checks.values()):raise ValueError('relay producer/Host link boundary failed '+repr(checks))
    return dict(scope=linked.__doc__,checks=checks,selected=selected,
        registration_pointer_dataflow_proven=False,kernel_scheduling_proven=False,hardware_execution=False,full_acceptance=False)


def partials(data,parent,stream,version):
    """Same returned job -> rejected API witness; never infer from equal totals."""
    from wake_budget_evidence import rows,source_job_observation
    revision(version)
    tags=(b'] SOURCE_PARTIAL_SCOPE ',b'] SOURCE_PARTIAL_SAMPLE ')
    if not version:
        return dict(selected=False,observation_pass=not any(t in data for t in tags),all_rejected=False,records=[],full_acceptance=False)
    result=dict(selected=True,observation_pass=False,all_rejected=False,records=[],full_acceptance=False)
    try:
        jobs=source_job_observation(data,parent,stream,relay_version=1)
        if not jobs['observation_pass']:raise ValueError('complete declared relay job ownership required')
        scope=_row(data,'SOURCE_PARTIAL_SCOPE','version parent generation seen samples overflow capacity irq','PCM')
        flush=_row(data,'SOURCE_FLUSH_SCOPE','parent generation partial invalid','PCM')
        if (not scope or not flush or any(scope[k]!=v for k,v in dict(version=1,parent=parent,generation=stream,capacity=4,irq=0).items()) or
            flush['parent']!=parent or flush['generation']!=stream or flush['invalid'] or
            not 0<=scope['seen']==flush['partial']<=jobs['record']['completed']<2**32 or
            scope['samples']!=min(4,scope['seen']) or scope['overflow']!=scope['seen']-scope['samples'] or scope['overflow']):
            raise ValueError('partial coverage/owner/overflow')
        samples=rows(data,'SOURCE_PARTIAL_SAMPLE','version slot read parent generation index ticket post valid steps mask result flush_result due_us generated_us host_enter_us host_exit_us irq')
        rejected=rows(data,'SOURCE_REJECT','slot generation index result generated_us irq')
        plans=rows(data,'RELAY_REJECT_PLAN','version slot parent generation index generated_us result planned_us irq')
        windows=[w for w in rows(data,'CYCLE_TIME','generation request_us end_us') if w['generation']==stream]
        if len(windows)!=1 or [p['slot'] for p in samples]!=list(range(scope['samples'])):
            raise ValueError('missing/duplicate partial rows or stream window')
        window=windows[0];joined=[]
        for p in samples:
            if (any(p[k]!=v for k,v in dict(version=1,read=0,parent=parent,generation=stream,valid=1,irq=0).items()) or
                not 0<=p['index']<2**32 or not 0<p['post']<2**32 or p['mask'] not in (0,1,3,7) or
                not 0<=p['steps']<=3 or p['steps']==3 and p['mask']==7 or
                not -15<=p['result']<=0 or not -15<=p['flush_result']<=0 or
                bool(p['ticket'])!=(p['result']==0) or not 0<=p['ticket']<2**32 or
                not 0<p['due_us']<=p['generated_us']<=p['host_enter_us']<=p['host_exit_us']<2**64 or
                not window['request_us']<=p['generated_us']<=p['host_enter_us']<=window['end_us']):
                raise ValueError('partial job identity or chronology')
            classification='ACCEPTED_JOB_INCOMPLETE_FLUSH'
            if p['result']<0:
                key=('generation','index','generated_us','result')
                matches=[q for q in rejected if all(q[k]==p[k] for k in key) and not q['irq']]
                plans_match=[q for q in plans if all(q[k]==p[k] for k in key) and q['version']==1 and q['parent']==parent and not q['irq'] and q['planned_us']==p['due_us']]
                if len(matches)!=len(plans_match) or len(matches)!=1 or matches[0]['slot']!=plans_match[0]['slot']:
                    raise ValueError('rejected partial has no unique public rejection/absolute plan')
                classification='PUBLIC_REJECTED_NO_NEW_COPY' if p['mask'] else 'SOURCE_REJECTED_NO_PUBLIC_CALL'
            joined.append(dict(record=p,classification=classification))
        if any(a['record']['index']>=b['record']['index'] or a['record']['post']>=b['record']['post'] or
               a['record']['host_exit_us']>b['record']['host_enter_us'] for a,b in zip(joined,joined[1:])):
            raise ValueError('duplicate or reordered partial jobs')
        result.update(observation_pass=True,record=scope,records=joined,all_rejected=all(p['record']['result']<0 for p in joined))
    except (ValueError,KeyError,TypeError) as error:result['error']=str(error)
    return result
