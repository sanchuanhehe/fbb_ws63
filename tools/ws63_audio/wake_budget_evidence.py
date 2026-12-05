"""Bounded task/IRQ timing and rejection witnesses; no RF/AUTO acceptance."""
import re
import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter
from secure_pcm_evidence import _row
from rx_identity_evidence import conditional_task_window
from stack_audit import instructions


def _body(assembly,name):
    m=re.findall(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
    if len(m)!=1:raise ValueError('missing/ambiguous wake function: '+name)
    return instructions(m[0])
def _sites(code,name):return [a for a,op,arg in code if op in ('jal','jal16','j','j16','call','tail') and re.search(r'<'+re.escape(name)+r'>$',arg)]
def logical_tail_sites(code,name):
    """Selected call witnesses including a bounded GCC local tail thunk.

    Caller supplies actual ELF FUNC instructions. Accept only jal-ra to a
    local, non-fallthrough, <=5-instruction register/read-only setup ending in
    an exact tail jump. No branch, SP/link write, store, indirect call or nested
    helper is accepted. Return invoking sites, not one shared jump counted as
    two independent calls. This is not whole-program CFG/dataflow proof.
    """
    physical=set(_sites(code,name));positions={a:i for i,(a,_,_) in enumerate(code)}
    expanded={};wrappers=[]
    for at,op,arg in code:
        m=re.fullmatch(r'ra,([0-9a-f]+) <[^>]+>',arg)
        if op!='jal' or not m or int(m[1],16) not in positions:continue
        start=positions[int(m[1],16)]
        if not start or code[start-1][1] not in ('j','j16','tail','ret','popret','jr'):continue
        for a,o,v in code[start:start+5]:
            if a in physical and o in ('j','j16','tail'):
                expanded.setdefault(a,[]).append(at);wrappers.append(dict(call=at,start=code[start][0],tail=a));break
            if o not in ('mv','li','lw','lhu','lbu','addi','add','lui') or v.split(',')[0] in ('sp','ra'):
                break
    return sorted((physical-set(expanded))|{a for calls in expanded.values() for a in calls}),wrappers
def _reachable(code,start,goal,blocked):
    # Compiler outlines cold blocks AFTER the indirect callback in address
    # order. Follow real local jumps; text order cannot prove execution.
    positions={a:i for i,(a,_,_) in enumerate(code)};todo=[start];visited=set()
    while todo:
        at=todo.pop()
        if at==goal:return True
        if at in visited or at in blocked or at not in positions:continue
        visited.add(at);i=positions[at];_,op,arg=code[i]
        nxt=code[i+1][0] if i+1<len(code) else None
        m=re.search(r'([0-9a-f]+) <[^>]+>$',arg);target=int(m[1],16) if m else None
        if op in ('ret','popret','jr'):continue
        if op in ('j','j16','tail'):
            if target in positions:todo.append(target)
        elif op.startswith('b'):
            if target in positions:todo.append(target)
            if nxt is not None:todo.append(nxt)
        elif nxt is not None:todo.append(nxt)
    return False


def _logical_clock_sites(code):
    """Recognize GCC's shared straight-line local helper with explicit link.

    A local jal sN/helper ... jr sN is an outline, not an extra callback or a
    missing clock. Require exactly two callers and one clock per return path;
    do not treat arbitrary internal jumps/indirect calls as verified clocks.
    """
    clocks=_sites(code,'trace_clock')
    if len(clocks)==2:return clocks,[]
    if len(clocks)!=1:return clocks,[]
    positions={a:i for i,(a,_,_) in enumerate(code)};outlines=[]
    for address,op,arg in code:
        m=re.fullmatch(r'(s\d+),([0-9a-f]+) <[^>]+>',arg)
        if op!='jal' or not m:continue
        register,target=m[1],int(m[2],16)
        if target not in positions:continue
        start=positions[target];path=[]
        for insn in code[start:start+8]:
            path.append(insn)
            if insn[1]=='jr':break
        if not path or path[-1][1:]!=('jr',register):continue
        if len(_sites(path,'trace_clock'))!=1:continue
        plain={'mv','addi','add','addshf','muliadd','lw','li'}
        if any(op not in plain and op!='jr' and not (op in ('jal','jal16') and '<trace_clock>' in arg)
               for _,op,arg in path):continue
        if start==0 or code[start-1][1] not in ('j','j16','jr','ret','popret'):continue
        outlines.append(dict(call=address,target=target,clock=clocks[0],return_register=register))
    if len(outlines)!=2 or len({(v['target'],v['return_register']) for v in outlines})!=1:
        raise ValueError('unproven outlined Host clocks')
    return [v['call'] for v in outlines],outlines


def linked_wake_budget(assembly):
    body=lambda name:_body(assembly,name)
    sites=_sites;reachable=_reachable
    irq=body('expired');observe=body('ws63_native_work_observe_deadline');execute=body('execute');kick=body('ws63_native_work_kick')
    seen=sites(irq,'ws63_native_work_observe_deadline');notify=sites(irq,'ws63_native_work_notify_deadline')
    clocks,outlines=_logical_clock_sites(execute);callbacks=[a for a,op,arg in execute if op=='jalr']
    posts=sites(kick,'__wrap_fsm_event_func_external');post_clocks=sites(kick,'trace_clock')
    post_helpers=[]
    if not post_clocks:
        # Adding a second native publication makes GCC share these two
        # existing observers. Validate exact helper bodies rather than
        # accepting an arbitrary call in place of either clock.
        end_names=re.findall(r'^[0-9a-f]+ <(trace_post_end(?:\.part\.\d+)?)>:',assembly,re.M)
        before=sites(kick,'trace_post_begin')
        after=sites(kick,end_names[0]) if len(end_names)==1 else []
        if len(before)==len(after)==1:
            names=('trace_post_begin',end_names[0])
            for name in names:
                helper=body(name);clock=sites(helper,'trace_clock')
                external=[arg for _,op,arg in helper if op in ('jal','jal16','call','tail','j','j16') and
                          '<' in arg and not re.search(r'<'+re.escape(name)+r'(?:\+0x[0-9a-f]+)?>$',arg)]
                if len(clock)!=1 or any(op=='jalr' for _,op,_ in helper) or len(external)!=1:
                    raise ValueError('unproven enqueue clock helper: '+name)
                post_helpers.append(dict(name=name,clock=clock[0]))
            post_clocks=before+after
    host_paths=[(before,callbacks[0],after) for before in clocks for after in clocks if
        len(callbacks)==1 and before!=after and
        reachable(execute,before,callbacks[0],{after}) and reachable(execute,callbacks[0],after,{before})]
    checks={'irq_observes_before_existing_notify':len(seen)==len(notify)==1 and seen[0]<notify[0],
        'observer_no_function_pointer_or_enqueue':not any(op=='jalr' for _,op,_ in observe) and not any(re.search(r'<[^>]*(?:alloc|fsm_event|osal_printk)[^>]*>',arg) for _,op,arg in observe if op in ('jal','jal16','j','j16','call','tail')),
        'selected_host_path_brackets_one_callback':len(clocks)==2 and len(callbacks)==1 and len(host_paths)==1,
        'bridge_clocks_bracket_real_enqueue':len(posts)==1 and len(post_clocks)==2 and post_clocks[0]<posts[0]<post_clocks[1],
        'quiet_report_reads_actual_samples':bool(sites(body('service_wake_report'),'ws63_native_work_wake_read')),
        'quiet_timing_report_calls_wake_report':bool(sites(body('service_timing_report'),'service_wake_report'))}
    if not all(checks.values()):raise ValueError('wake call-site witness failed: '+repr(checks))
    result=dict(scope='actual selected function call sites only; not all CFG/ROM/context paths, cycle bounds or RF acceptance',
        checks=checks,irq_observation_sites=seen,host_clock_sites=clocks,host_callback_sites=callbacks,selected_host_paths=host_paths,
        enqueue_sites=posts,bridge_clock_sites=post_clocks,full_acceptance=False)
    if outlines:result['host_outlined_clocks']=outlines
    if post_helpers:result['bridge_outlined_clocks']=post_helpers
    return result


def linked_source_jobs(assembly,*,relay=False):
    body=lambda name:_body(assembly,name)
    if type(relay) is not bool:raise ValueError('typed relay link mode required')
    execute=body('execute');callbacks=[a for a,op,_ in execute if op=='jalr']
    enter=_sites(execute,'source_host_enter');leave=_sites(execute,'source_host_leave')
    checks={'actual_callback_bracket':len(callbacks)==len(enter)==len(leave)==1 and
        _reachable(execute,enter[0],callbacks[0],set(leave)) and
        _reachable(execute,callbacks[0],leave[0],set(enter)),
        'endpoint_marks_actual_attempt':bool(_sites(body('audio_pcm_endpoint_poll_priority' if relay else 'pcm_endpoint_poll_owned'),'ws63_native_work_source_external' if relay else 'ws63_native_work_source_mark')),
        'endpoint_sets_scope_on_event':bool(_sites(body('event'),'ws63_native_work_source_scope')),
        'quiet_report_reads_owner':bool(_sites(body('source_job_report'),'ws63_native_work_source_read')),
        'timing_report_calls_owner_report':bool(_sites(body('service_timing_report'),'source_job_report')),
        'clocks_at_enter_and_return':all(len(_sites(body(name),'trace_clock'))==1 for name in ('source_host_enter','source_host_leave')),
        'no_alloc_print_enqueue_in_active_observer':all(not any(op=='jalr' or
            re.search(r'<[^>]*(?:alloc|fsm_event|printk|notify)[^>]*>',arg) for _,op,arg in body(name))
            for name in ('source_host_enter','source_host_leave','ws63_native_work_source_external' if relay else 'ws63_native_work_source_mark','ws63_native_work_source_scope'))}
    if not all(checks.values()):raise ValueError('actual source job link witness failed: '+repr(checks))
    return dict(scope='selected actual source/Host and quiet-report call edges; not all paths or measured overhead bounds',
        checks=checks,enter=enter,callback=callbacks,leave=leave,full_acceptance=False)


def rows(data,tag,fields):
    raw=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' ([^\r\n]+)\r?$',data,re.M)
    result=[_row(b'[AUDIOPCM] '+tag.encode()+b' '+v+b'\n',tag,fields,'PCM') for v in raw]
    if len(raw)!=data.count(b'[AUDIOPCM] '+tag.encode()+b' ') or any(v is None for v in result):
        raise ValueError('malformed '+tag)
    return result


def linked_r1_failures(assembly):
    body=lambda name:_body(assembly,name)
    capture=body('receive_failures');report=body('r1_failure_report')
    checks={'task_rx_and_poll_capture':bool(_sites(body('rx'),'receive_failures')) and bool(_sites(body('work'),'receive_failures')),
        'capture_reads_actual_host_and_timer':bool(_sites(capture,'ws63_native_work_snapshot')) and bool(_sites(capture,'ws63_native_deadline_snapshot')),
        'capture_no_function_pointer_alloc_or_print':not any(op=='jalr' or re.search(r'<[^>]*(?:alloc|printk|fsm_event|notify)[^>]*>',arg) for _,op,arg in capture),
        'host_snapshot_samples_clock':len(_sites(body('ws63_native_work_snapshot'),'trace_clock'))==1,
        'timer_snapshot_does_not_change_timer':not any(re.search(r'<[^>]*(?:timer_(?:start|stop|create)|notify|printk)[^>]*>',arg) for _,_,arg in body('ws63_native_deadline_snapshot')),
        'quiet_report_reads_frozen_records':bool(_sites(body('service_timing_report'),'r1_failure_report')) and not any(
            re.search(r'<[^>]*(?:snapshot|tcxo_get_us|timer_(?:start|stop))[^>]*>',arg) for _,_,arg in report)}
    if not all(checks.values()):raise ValueError('R1 failure call-site witness failed: '+repr(checks))
    return dict(scope='selected task capture and frozen quiet-report edges only, not all control/dataflow paths or future timing bounds',
        checks=checks,full_acceptance=False)


def wake_observation(data,stream):
    if type(stream) is not int or not 0<stream<2**32:raise ValueError('explicit stream owner required')
    scope=_row(data,'WAKE_SCOPE','result version samples seen overflow invalid clock_errors capacity irq','PCM')
    fields='slot generation token post state joined due_us fired_us enqueue_begin_us enqueue_end_us host_enter_us host_exit_us cancel_us irq'
    checks={'bounded_scope':bool(scope and scope['result']==scope['irq']==scope['invalid']==scope['clock_errors']==0 and
        scope['version']==1 and scope['capacity']==16 and 0<=scope['samples']<=16 and
        scope['seen']==scope['samples']+scope['overflow']+scope['invalid'] and
        all(0<=scope[k]<2**32 for k in ('seen','overflow'))),
        'exercised_prefix':bool(scope and scope['samples']==16),'unique_owned_records':False,'stage_order':False}
    samples=[];matches=[];errors=[];parsed=[]
    try:
        parsed=rows(data,'WAKE_SAMPLE',fields)
        checks['unique_owned_records']=bool(scope and len(parsed)==scope['samples'] and
            [v['slot'] for v in parsed]==list(range(len(parsed))) and
            len({v['token'] for v in parsed})==len(parsed) and
            all(v['generation']==stream and v['irq']==0 and 0<v['token']<2**32 and
                0<=v['post']<2**32 and 0<=v['state']<=6 and v['joined'] in (0,1) and
                all(0<=v[k]<2**64 for k in fields.split() if k.endswith('_us')) for v in parsed) and
            all(b['token']>a['token'] for a,b in zip(parsed,parsed[1:])))
        ordered=True
        for v in parsed:
            due,fire,begin,end,enter,leave,cancel=(v[k] for k in
                ('due_us','fired_us','enqueue_begin_us','enqueue_end_us','host_enter_us','host_exit_us','cancel_us'))
            ordered &= due>0 and fire>0
            s=dict(token=v['token'],post=v['post'],state=v['state'],joined_existing=bool(v['joined']),timer_lateness_us=fire-due)
            if v['state']==3:
                ordered &= (0<begin<=end and max(begin,fire)<=enter<=leave and cancel==0 and v['post']>0 and
                    (begin<=fire if v['joined'] else fire<=begin))
                s.update(enqueue_span_us=end-begin,fire_to_host_us=enter-fire,host_callback_us=leave-enter,
                    fire_to_enqueue_us=None if v['joined'] else begin-fire,
                    host_preempted_enqueue=enter<end)
            elif v['state'] in (4,5) or v['state']==6 and v['post']:
                ordered &= (v['post']>0 and max(begin,fire)<=cancel and end>=begin>0 and enter==leave==0)
            elif v['state']==6 or v['state']==0:
                ordered &= v['post']==begin==end==enter==leave==cancel==v['joined']==0
            elif v['state'] in (1,2):
                ordered &= v['post']>0 and end>=begin>0 and cancel==0
            samples.append(s)
        checks['stage_order']=ordered
        dispatch=rows(data,'RX_R1_SAMPLE','slot generation source_generation epoch group due_us deadline_us observed_us bytes status irq')
        for r in dispatch:
            candidates=[v for v in parsed if v['state']==3 and v['due_us']==r['due_us'] and
                v['host_enter_us']<=r['observed_us']<=v['host_exit_us'] and r['source_generation']==stream and r['irq']==0]
            matches.append(dict(group=r['group'],due_us=r['due_us'],status=r['status'],tokens=[v['token'] for v in candidates],
                matched_one=len(candidates)==1,host_enter_to_r1_us=r['observed_us']-candidates[0]['host_enter_us'] if len(candidates)==1 else None))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='first16 actual firings on ONE board; enqueue may be preempted and pending work may be joined; no cross-board or calibrated latency',
        observation_pass=all(checks.values()) and not errors,checks=checks,record=scope,records=parsed,samples=samples,
        r1_matches=matches,r1_tokens_observed=any(v['matched_one'] for v in matches),errors=errors,full_acceptance=False)


REASONS={'busy':-4,'credit':-5,'queue':-6,'state':-3,'expired':-8,'stale':-7,'security':-10,
    'context':-12,'argument':-1,'unsupported':-2,'data':-11,'resource':-13}


def source_job_observation(data,parent,stream,*,relay_version=0,accounting_version=0):
    """Direct callback ownership, independent of a deadline IRQ/wake prefix.

    Aggregate covers all attempted source jobs, first4 rows cross-check exact
    endpoint indices/tickets. Finite observations never establish future bounds.
    """
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,stream)):
        raise ValueError('explicit source job scope required')
    from relay_source_evidence import accounting_marker_matches,revision
    revision(relay_version)
    revision(accounting_version)
    if accounting_version and not relay_version:
        raise ValueError('Host accounting requires declared relay jobs')
    scope_fields='result version parent generation budget_us marks completed overrun rejected clock_errors samples saturated setup_result max_job_us max_callback_us capacity irq'
    scope=_row(data,'SOURCE_JOB_SCOPE',scope_fields,'PCM')
    total=_row(data,'SOURCE_TIMING','attempts irq','PCM')
    end=_row(data,'END','submitted rejected irq','PCM')
    epoch_errors=[];epoch=None
    attempts=total['attempts'] if total else None
    if relay_version:
        try:
            from relay_source_evidence import epoch_attempts
            epoch=epoch_attempts(data,parent,stream,scope,total,end)
            attempts=epoch['attempts']
        except (ValueError,KeyError,TypeError) as error:
            attempts=None;epoch_errors.append(str(error))
    checks=dict(complete_owned_scope=bool(scope and total and end and scope['parent']==parent and
        scope['generation']==stream and scope['version']==(2 if relay_version else 1) and scope['capacity']==4 and scope['budget_us']==3000 and
        scope['result']==scope['setup_result']==scope['irq']==scope['rejected']==scope['clock_errors']==scope['saturated']==total['irq']==end['irq']==0 and
        scope['marks']==scope['completed']==attempts and attempts is not None and attempts>0 and
        total['attempts']==end['submitted']+end['rejected']>0 and
        scope['samples']==min(4,scope['completed']) and 0<=scope['overrun']<=scope['completed'] and
        all(0<=scope[k]<2**32 for k in scope_fields.split() if k not in ('max_job_us','max_callback_us')) and
        all(0<scope[k]<2**64 for k in ('max_job_us','max_callback_us'))),
        declared_source_owner=bool(relay_version or not any(t in data for t in (b'] RELAY_SOURCE_POLICY ',b'] RELAY_JOB_SCOPE ',b'] RELAY_JOB_SAMPLE '))),
        owned_bounded_rows=False,endpoint_identity=False,aggregate_consistency=False)
    records=[];samples=[];errors=list(epoch_errors)
    try:
        if not accounting_marker_matches(data,accounting_version):
            raise ValueError('source accounting policy does not match selected revision')
        fields='slot parent generation index ticket post due_us generated_us host_enter_us host_exit_us valid result irq'
        records=rows(data,'SOURCE_JOB_SAMPLE',fields)
        relay=None
        if relay_version:
            from relay_source_evidence import producers
            records,relay=producers(data,parent,stream,records)
        checks['owned_bounded_rows']=bool(scope and len(records)==scope['samples'] and
            [r['slot'] for r in records]==list(range(len(records))) and
            all(r['parent']==parent and r['generation']==stream and r['valid']==1 and r['irq']==0 and
                0<=r['index']<2**32 and 0<r['post']<2**32 and -13<=r['result']<=0 and
                (0<r['ticket']<2**32 if r['result']==0 else r['ticket']==0) and
                0<r['due_us']<=r['generated_us']<=r['host_exit_us']<2**64 and
                0<r['host_enter_us'] and (relay_version or r['host_enter_us']<=r['generated_us']) for r in records) and
            all(a['index']<b['index'] and a['post']<b['post'] and a['host_exit_us']<=b['host_enter_us']
                for a,b in zip(records,records[1:])))
        schedules=rows(data,'SOURCE_SCHEDULE','generation ticket index scheduled_us generated_us irq')
        submitted=rows(data,'SOURCE_SAMPLE','generation ticket index generated_us before_us accepted_us irq')
        reject_fields='generation index due_us generated_us result irq'
        if accounting_version:
            reject_fields+=' attempted_us observed_us'
        rejected=rows(data,'SOURCE_REJECT',reject_fields)
        reject_plans=rows(data,'RELAY_REJECT_PLAN','version slot parent generation index generated_us result planned_us irq') if relay_version else []
        if relay_version:
            if len(reject_plans)!=len(rejected):raise ValueError('missing/duplicate relay rejection plan')
            for p,r in zip(reject_plans,rejected):
                if (p['version']!=1 or p['parent']!=parent or p['irq'] or p['slot']!=r.get('slot') or not 0<=p['slot']<8 or any(not 0<=p[k]<2**32 for k in ('parent','generation','index')) or any(p[k]!=r[k] for k in ('generation','index','generated_us','result')) or
                    not 0<p['planned_us']<=p['generated_us']<2**64):raise ValueError('relay rejection lost absolute planned identity')
                r['planned_us']=p['planned_us']
        identity=True
        for r in records:
            key=(r['generation'],r['index'],r['generated_us'])
            if r['result']==0:
                a=[s for s in schedules if (s['generation'],s['index'],s['generated_us'])==key and s['ticket']==r['ticket'] and s['scheduled_us']==r['due_us'] and s['irq']==0]
                b=[s for s in submitted if (s['generation'],s['index'],s['generated_us'])==key and s['ticket']==r['ticket'] and s['irq']==0]
                if len(b)==1:
                    before=b[0]['before_us']
                    snapshot=b[0]['accepted_us']
                    if accounting_version:
                        if r.get('host_claim_us'):
                            identity &= r['host_claim_us']<=before<=snapshot<=r['host_exit_us']
                        else:
                            identity &= r['generated_us']<=before<=r['producer_exit_us']<=snapshot<=r['host_exit_us']
                    else:
                        identity &= r['generated_us']<=before<=snapshot<=(r['producer_exit_us'] if relay_version else r['host_exit_us'])
                identity &= len(a)==len(b)==1
            else:
                a=[s for s in rejected if (s['generation'],s['index'],s['generated_us'])==key and s['planned_us' if relay_version else 'due_us']==r['due_us'] and s['result']==r['result'] and s['irq']==0]
                identity &= len(a)==1
                if accounting_version and len(a)==1:
                    if r.get('host_claim_us'):
                        identity &= r['host_claim_us']<=a[0]['attempted_us']<=a[0]['observed_us']<=r['host_exit_us']
                    else:
                        identity &= r['generated_us']<=a[0]['attempted_us']<=r['producer_exit_us']<=a[0]['observed_us']<=r['host_exit_us']
            samples.append(dict(index=r['index'],ticket=r['ticket'],post=r['post'],result=r['result'],
                planned_to_host_return_us=r['host_exit_us']-r['due_us'],
                host_callback_us=r['host_exit_us']-r['host_enter_us'],
                generated_to_host_return_us=r['host_exit_us']-r['generated_us']))
            if accounting_version and r['result']==0 and len(b)==1:
                samples[-1]['Host_accounting_snapshot_us']=snapshot
                samples[-1]['Host_accounting_precedes_source_job']=snapshot<r['host_enter_us']
        checks['endpoint_identity']=identity and bool(records)
        checks['aggregate_consistency']=bool(scope and samples and
            scope['overrun']>=sum(s['planned_to_host_return_us']>scope['budget_us'] for s in samples) and
            (scope['max_job_us']>scope['budget_us'])==(scope['overrun']>0) and
            scope['max_job_us']>=max(s['planned_to_host_return_us'] for s in samples) and
            scope['max_callback_us']>=max(s['host_callback_us'] for s in samples) and
            (scope['completed']>len(samples) or scope['max_job_us']==max(s['planned_to_host_return_us'] for s in samples)))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    integrity=all(checks.values()) and not errors
    return dict(scope='all attempted jobs: planned source due to actual owning Host return sample; first4 exact endpoint witnesses; finite observations, not CPU/RF/future bound',
        relay_version=relay_version,epoch=epoch,observation_pass=integrity,checks=checks,record=scope,records=records,samples=samples,errors=errors,
        observed_jobs_within_declared_budget=bool(integrity and scope['overrun']==0),
        physical_bound_verified=False,full_acceptance=False)


def linked_post_phases(assembly,build=None,*,relay=False):
    if type(relay) is not bool:raise ValueError('typed relay phase link mode required')
    source='ws63_native_work_source_external' if relay else 'ws63_native_work_source_mark'
    inputs=source if relay else 'ws63_native_work_source_inputs'
    endpoint='audio_pcm_endpoint_poll_priority' if relay else 'pcm_endpoint_poll_owned'
    names=tuple(dict.fromkeys(('ws63_audio_control_poll',endpoint,source,inputs,'ws63_native_work_flush_begin','ws63_native_work_flush_end',
        'source_phase_finish','source_host_leave','ws63_native_work_snapshot')))
    selected=None
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        selected=selected_functions(image_layout(build),assembly,names)
        bodies={k:v['instructions'] for k,v in selected.items()}
    else:bodies={k:_body(assembly,k) for k in names}
    control=bodies['ws63_audio_control_poll'];positions=[_sites(control,n) for n in
        ('ws63_native_work_flush_begin','audio_ws63_host_flush_submissions','ws63_native_work_flush_end')]
    edge=lambda a,b:bool(_sites(bodies[a],b))
    clocks=lambda n:len(_sites(bodies[n],'trace_clock'))+len(_sites(bodies[n],'uapi_tcxo_get_us'))
    checks=dict(source_begin_from_actual_loop=edge(endpoint,inputs),
        actual_sync_flush_bracket=all(len(v)==1 for v in positions) and positions[0][0]<positions[1][0]<positions[2][0],
        completed_job_keeps_phase_stats=edge('source_host_leave','source_phase_finish'),
        one_clock_per_submit_flush_boundary=clocks(source)==(0 if relay else 1) and all(clocks(n)==1 for n in
            ('ws63_native_work_flush_begin','ws63_native_work_flush_end')),
        source_started_reuses_clock=clocks(inputs)==0,
        snapshot_still_one_clock=clocks('ws63_native_work_snapshot')==1)
    pure=(inputs,'ws63_native_work_flush_begin','ws63_native_work_flush_end','source_phase_finish')
    checks['phase_metadata_no_alloc_notify_or_print']=not any(re.search(r'<[^>]*(?:alloc|printk|fsm_event|notify|timer_(?:start|stop))[^>]*>',arg)
        for n in pure for _,_,arg in bodies[n])
    if not all(checks.values()):raise ValueError('post phase link witness failed: '+repr(checks))
    return dict(scope='selected executable-symbol boundaries/order only, not whole-CFG or cycle/response proof',checks=checks,selected=selected,full_acceptance=False)


def post_phase_observation(data,parent,stream,*,relay_version=0,retained_cycles=None,accounting_version=0):
    """Same-post source intervals; failure RX and local TX are NOT one SDU.

    Capture kind1 is current source work; kind2 is the exact preceding returned
    callback. Other old sources remain UNKNOWN. Gaps include observation,
    preemption and IRQ time; they are not CPU costs or a scheduler/WCET proof.
    """
    jobs=source_job_observation(data,parent,stream,relay_version=relay_version,accounting_version=accounting_version)
    failure=r1_failure_observation(data,parent,stream,
        **(dict(owner_revision=2,expected_cycles=retained_cycles) if retained_cycles is not None else {}))
    sf='version parent generation attempts submit_returns flush_returns invalid max_generation_us max_submit_us max_before_flush_us max_flush_us irq'
    scope=_row(data,'SOURCE_POST_SCOPE',sf,'PCM');errors=[];prefix=[];failures=[];owners={}
    fields='version slot parent generation post index ticket mask generation_enter_us submit_enter_us submitted_us flush_enter_us flush_return_us flush_result irq'
    ff='version slot post kind source_post parent generation index ticket mask due_us generation_enter_us generated_us submit_enter_us submitted_us flush_enter_us flush_return_us host_enter_us host_exit_us valid submit_result flush_result irq'
    def remember(post,p,j):
        value={k:j[k] for k in ('parent','generation','index','ticket','due_us','generated_us','host_enter_us')}
        value.update(generation_enter_us=p['generation_enter_us'],submit_enter_us=p['submit_enter_us'],submitted_us=p['submitted_us'],
            submit_result=j.get('result',p.get('submit_result')))
        if p['mask']>=3:value['flush_enter_us']=p['flush_enter_us']
        if p['mask']==7:value.update(flush_return_us=p['flush_return_us'],flush_result=p['flush_result'])
        if j['host_exit_us']:value['host_exit_us']=j['host_exit_us']
        old=owners.setdefault(post,{})
        if any(k in old and old[k]!=v for k,v in value.items()):raise ValueError('one post changed source identity or observed boundary')
        old.update(value)
    def intervals(p,j,ceiling):
        origin=j.get('producer_enter_us',j['host_enter_us'])
        producer_end=j['producer_exit_us'] if accounting_version and not j.get('host_claim_us') else ceiling
        if p['mask']==0:
            if (not origin<=p['generation_enter_us']<=j['generated_us']<=min(producer_end,ceiling) or
                j.get('result',p.get('submit_result',0))==0 or
                any(p[k] for k in ('submit_enter_us','submitted_us','flush_enter_us','flush_return_us','flush_result'))):
                raise ValueError('skipped public API has invented acceptance/flush')
            return dict(control_prefix_us=None if relay_version else p['generation_enter_us']-j['host_enter_us'],generation_us=j['generated_us']-p['generation_enter_us'],
                prepare_submit_us=None,submit_us=None,before_flush_us=None,flush_us=None)
        if (p['mask'] not in (1,3,7) or not origin<=p['generation_enter_us']<=j['generated_us']<=p['submit_enter_us']<=p['submitted_us']<=min(producer_end,ceiling) or
            j.get('host_claim_us',0)>p['submit_enter_us'] or
            p['mask']==1 and (p['flush_enter_us'] or p['flush_return_us'] or p['flush_result']) or
            p['mask']>=3 and not p['submitted_us']<=p['flush_enter_us']<=ceiling or
            p['mask']==3 and (p['flush_return_us'] or p['flush_result']) or
            p['mask']==7 and (not p['flush_enter_us']<=p['flush_return_us']<=ceiling or not -(2**31)<=p['flush_result']<=0)):
            raise ValueError('unordered/invented source phase interval')
        return dict(control_prefix_us=None if relay_version else p['generation_enter_us']-j['host_enter_us'],
            generation_us=j['generated_us']-p['generation_enter_us'],prepare_submit_us=p['submit_enter_us']-j['generated_us'],
            submit_us=p['submitted_us']-p['submit_enter_us'],
            before_flush_us=p['flush_enter_us']-p['submitted_us'] if p['mask']>=3 else None,
            flush_us=p['flush_return_us']-p['flush_enter_us'] if p['mask']==7 else None)
    try:
        if not jobs['observation_pass'] or not failure['observation_pass']:raise ValueError('owned base source/failure records required')
        if (not scope or scope['version']!=1 or scope['parent']!=parent or scope['generation']!=stream or
            scope['attempts']!=jobs['record']['completed'] or not 0<=scope['flush_returns']<=scope['submit_returns']<=scope['attempts'] or
            scope['invalid'] or scope['irq'] or any(not 0<=scope[k]<2**64 for k in sf.split())):
            raise ValueError('invalid source post lifetime ledger/clock')
        if any(scope[k]>=2**32 for k in ('parent','generation','attempts','submit_returns','flush_returns','invalid')):raise ValueError('source counter width')
        accepted=_row(data,'END','submitted rejected irq','PCM')
        if scope['submit_returns']<(jobs['epoch']['submitted'] if relay_version else accepted['submitted']):raise ValueError('API acceptances exceed observed submit calls')
        captured=rows(data,'SOURCE_POST_SAMPLE',fields)
        api=rows(data,'SOURCE_SAMPLE','generation index ticket before_us accepted_us irq')
        if [p['slot'] for p in captured]!=[j['slot'] for j in jobs['records']]:raise ValueError('missing/duplicate prefix phase slots')
        for p,j in zip(captured,jobs['records']):
            if (p['version']!=1 or p['irq'] or any(p[k]!=j[k] for k in ('parent','generation','post','index','ticket')) or
                any(not 0<=p[k]<2**32 for k in ('parent','generation','post','index','ticket','mask')) or
                any(not 0<=p[k]<2**64 for k in fields.split() if k!='flush_result')):
                raise ValueError('phase prefix owner/version/range')
            split=intervals(p,j,j['host_exit_us'])
            remember(p['post'],p,j)
            submit_call=None
            if j['result']==0:
                observed=[a for a in api if all(a[k]==j[k] for k in ('generation','index','ticket'))]
                if len(observed)!=1 or observed[0]['before_us']!=p['submit_enter_us'] or not p['submit_enter_us']<=p['submitted_us']<=observed[0]['accepted_us']:
                    raise ValueError('submit return outside the real public API bracket')
                submit_call=p['submitted_us']-observed[0]['before_us']
            for k in ('generation_us','submit_us','before_flush_us','flush_us'):
                if split[k] is not None and split[k]>scope['max_'+k]:raise ValueError('prefix exceeds lifetime maximum')
            prefix.append(dict(record=p,intervals_us=split,submit_api_upper_us=submit_call))
        if scope['flush_returns']<sum(p['record']['mask']==7 for p in prefix):raise ValueError('prefix flush completions exceed lifetime ledger')
        if scope['submit_returns']<sum(p['record']['mask']!=0 for p in prefix):raise ValueError('prefix submit calls exceed lifetime ledger')
        captured=rows(data,'R1_SOURCE_POST',ff);hosts=failure['records']['hosts'];raw=failure['records']['failures']
        if relay_version:
            from relay_source_evidence import failures as producer_failures
            captured=producer_failures(data,captured)
        if [p['slot'] for p in captured]!=[f['slot'] for f in raw]:raise ValueError('missing/duplicate frozen failure source slots')
        for p,h,f in zip(captured,hosts,raw):
            if (p['version']!=1 or p['post']!=h['post'] or p['kind'] not in (0,1,2) or p['irq'] or
                any(not 0<=p[k]<2**32 for k in ('source_post','parent','generation','index','ticket','mask')) or
                any(not 0<=p[k]<2**64 for k in ff.split() if k not in ('submit_result','flush_result'))):
                raise ValueError('frozen source scope/version/range')
            split=None;after=None;overlap=None;partition=None;previous_tail=None
            if not p['kind']:
                if any(p[k] for k in ff.split() if k not in ('version','slot','post','irq')):raise ValueError('unknown source contains old/future metadata')
            else:
                if (h['result'] or not h['running'] or p['parent']!=parent or not 0<p['generation']<2**32 or
                    not -(2**31)<=p['submit_result']<=0 or (p['submit_result']==0 and not p['ticket']) or
                    not 0<p['host_enter_us'] or not 0<p['due_us']<=p['generated_us']):
                    raise ValueError('source identity or result')
                if p['kind']==1:
                    if p['source_post']!=h['post'] or p['host_enter_us']!=h['host_enter_us'] or p['host_exit_us'] or p['valid']:
                        raise ValueError('current source falsely retired/owned')
                    ceiling=h['captured_us']
                else:
                    if (p['source_post']!=h['previous_post'] or p['host_exit_us']!=h['previous_exit_us'] or p['valid']!=1 or
                        not p['host_enter_us']<=p['host_exit_us']<=h['host_enter_us']):raise ValueError('previous source is not exact returned post')
                    ceiling=p['host_exit_us'];overlap=max(0,ceiling-max(f['due_us'],p['host_enter_us']))
                split=intervals(p,p,ceiling)
                remember(p['source_post'],p,p)
                if p['generation']==stream and any(split[k] is not None and split[k]>scope['max_'+k]
                    for k in ('generation_us','submit_us','before_flush_us','flush_us')):raise ValueError('failure phase exceeds lifetime maximum')
                if p['kind']==2 and p['generation']==stream and (
                    p['host_exit_us']-p['host_enter_us']>jobs['record']['max_callback_us'] or
                    p['host_exit_us']-p['due_us']>jobs['record']['max_job_us']):raise ValueError('returned failure job exceeds lifetime maximum')
                if p['kind']==1 and p['mask']==7 and p['flush_return_us']<=f['observed_us']:
                    after=f['observed_us']-p['flush_return_us'];parts=dict(split,after_flush_us=after)
                    if relay_version:parts=dict(Host_before_flush_us=p['flush_enter_us']-h['host_enter_us'],flush_us=p['flush_return_us']-p['flush_enter_us'],after_flush_us=after)
                    partition=dict(intervals_us=parts,total_us=sum(parts.values()),host_to_failure_us=f['observed_us']-h['host_enter_us'])
                    if partition['total_us']!=partition['host_to_failure_us']:raise ValueError('current post interval partition does not balance')
                if p['kind']==2 and p['mask']==7:previous_tail=p['host_exit_us']-p['flush_return_us']
            failures.append(dict(slot=p['slot'],kind=p['kind'],record=p,intervals_us=split,
                flush_to_failure_us=after,current_partition=partition,previous_post_overlap_after_target_us=overlap,
                previous_after_flush_us=previous_tail))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='Current/exact previous local TX source post versus RX failure snapshot only; not matching SDUs, CPU/WCET, radio or latency acceptance',
        observation_pass=not errors,errors=errors,record=scope,prefix=prefix,failures=failures,
        failure_source_observed=any(p['kind'] for p in failures),full_acceptance=False,physical_bound_verified=False)


def source_flush_observation(data,parent,stream,revision,*,pre_tx_ingress=0,relay_version=0,retained_cycles=None,partial_revision=0,accounting_version=0):
    """Exact existing source jobs, three additional task clocks; no CPU/WCET proof."""
    result=dict(observation_pass=False,full_acceptance=False,physical_bound_verified=False,
        causation_proven=False,scope='same-source-flush-wall-includes-IRQ-preemption-and-observation')
    tags=(b'] SOURCE_FLUSH_SCOPE ',b'] SOURCE_FLUSH_SAMPLE ',b'] R1_SOURCE_FLUSH ')
    try:
        from relay_source_evidence import revision as relay_revision
        relay_revision(relay_version)
        relay_revision(partial_revision)
        if partial_revision and not relay_version:raise ValueError('partial identity requires declared relay jobs')
        if type(revision) is not int or revision not in (0,1) or relay_version and revision!=1:raise ValueError('typed source flush revision required')
        if type(pre_tx_ingress) is not int or pre_tx_ingress not in (0,1) or pre_tx_ingress and revision!=1:
            raise ValueError('typed selected pre-TX ingress requires source flush profile')
        if not revision:
            if any(t in data for t in tags):raise ValueError('unselected source flush records')
            return dict(result,observation_pass=True,selected=False)
        base=post_phase_observation(data,parent,stream,relay_version=relay_version,retained_cycles=retained_cycles,
            accounting_version=accounting_version)
        if not base['observation_pass']:raise ValueError('owned complete source/post/failure records required')
        sf='version parent generation completed profiled partial invalid samples capacity omitted max_backend_us max_tx_us max_rx_us max_tail_us extra_clocks irq'
        scope=_row(data,'SOURCE_FLUSH_SCOPE',sf,'PCM')
        jobs=source_job_observation(data,parent,stream,relay_version=relay_version,accounting_version=accounting_version)
        if (not scope or any(scope[k]!=v for k,v in dict(version=1,parent=parent,generation=stream,
                capacity=4,extra_clocks=3,irq=0,invalid=0).items()) or
            scope.get('scope')!='same-source-flush-wall-not-CPU' or scope.get('pre_tx_ingress',0)!=pre_tx_ingress or
            scope['completed']!=jobs['record']['completed'] or scope['samples']!=len(base['prefix']) or
            scope['samples']!=min(4,scope['completed']) or scope['omitted']!=scope['completed']-scope['samples'] or
            scope['profiled']+scope['partial']+scope['invalid']!=scope['completed'] or
            not 0<scope['profiled']<=scope['completed']<2**32 or
            any(not 0<=scope[k]<2**64 for k in sf.split())):
            raise ValueError('source flush lifetime/coverage ledger mismatch')
        def rows(tag,fields):
            values=[]
            for line in re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\r\n]+\r?$',data,re.M):
                r=_row(line+b'\n',tag,fields,'PCM')
                if r is None:raise ValueError('malformed flush record')
                values.append(r)
            if len(values)!=data.count(b'] '+tag.encode()+b' '):raise ValueError('unframed flush row')
            return values
        f='version slot parent generation post index ticket steps error backend_us tx_us rx_us irq'
        captured=rows('SOURCE_FLUSH_SAMPLE',f);prefix=[]
        if len(captured)!=scope['samples']:raise ValueError('missing/duplicate flush prefix')
        max_fields=('max_backend_us','max_tx_us','max_rx_us','max_tail_us')
        for r,p,j in zip(captured,base['prefix'],jobs['records']):
            post=p['record']
            if (r['version']!=1 or r['error'] or r['irq'] or r['steps']!=3 or
                any(r[k]!=j[k] for k in ('slot','parent','generation','post','index','ticket')) or post['mask']!=7):
                raise ValueError('flush prefix owner/steps changed')
            points=[post['flush_enter_us'],r['backend_us'],r['tx_us'],r['rx_us'],post['flush_return_us']]
            if not 0<points[0] or any(not 0<v<2**64 for v in points) or points!=sorted(points):
                raise ValueError('unordered flush bracket')
            parts=[b-a for a,b in zip(points,points[1:])]
            if any(v>scope[k] or scope[k]>base['record']['max_flush_us'] for v,k in zip(parts,max_fields)):
                raise ValueError('prefix exceeds aggregate flush part maximum')
            prefix.append(dict(record=r,intervals_us=dict(zip(('session_refresh','pre_TX_ingress_and_TX_drain' if pre_tx_ingress else 'TX_drain','BODY_RX_guard','core_fallback_and_return'),parts)),
                total_us=sum(parts),job=j))
        fields='version slot post kind source_post parent generation index ticket steps error backend_us tx_us rx_us irq'
        failures=rows('R1_SOURCE_FLUSH',fields);old=base['failures'];joined=[]
        if len(failures)!=len(old):raise ValueError('missing/duplicate failure flush snapshots')
        hosts={h['slot']:h for h in r1_failure_observation(data,parent,stream)['records']['hosts']}
        for r,scene in zip(failures,old):
            p=scene['record'];h=hosts[p['slot']]
            if (r['version']!=1 or r['error'] or r['irq'] or not 0<=r['steps']<=3 or
                any(r[k]!=p[k] for k in ('slot','post','kind','source_post','parent','generation','index','ticket'))):
                raise ValueError('failure flush owner mismatch')
            stamps=[r[k] for k in ('backend_us','tx_us','rx_us')]
            if any(stamps[i]!=0 for i in range(r['steps'],3)):raise ValueError('invented future flush marker')
            if r['kind']==0:
                if r['steps'] or any(stamps):raise ValueError('unknown source has invented flush')
                phase='NO_MATCHING_SOURCE'
            else:
                known=[p['flush_enter_us']]+stamps[:r['steps']]
                if r['steps'] and (p['mask']<3 or not known[0] or known!=sorted(known) or known[-1]>h['captured_us']):
                    raise ValueError('failure flush marker beyond actual capture')
                phase=('PREVIOUS_SOURCE_RETURNED' if r['kind']==2 else 'BEFORE_FLUSH' if p['mask']<3 else
                    ('SESSION_REFRESH','PRE_TX_INGRESS_OR_TX_DRAIN' if pre_tx_ingress else 'TX_DRAIN','BODY_RX_GUARD','CORE_FALLBACK_OR_RETURN')[r['steps']])
            joined.append(dict(record=r,local_phase=phase,scope='same local source post, not the received PCM frame',causation_proven=False))
        from relay_source_evidence import partials
        partial=partials(data,parent,stream,partial_revision,accounting_version=accounting_version)
        if not partial['observation_pass']:raise ValueError(partial.get('error','unselected partial records'))
        all_full=scope['profiled']==scope['completed']
        result.update(selected=True,record=scope,prefix=prefix,failures=joined,all_jobs_profiled=all_full,
            legacy_observation_pass=all_full,partial_identity=partial,
            all_accepted_jobs_profiled=bool(all_full or partial_revision and partial['all_rejected']),
            observation_pass=bool(all_full or partial_revision and partial['all_rejected']))
        if not result['observation_pass']:result['error']='unprofiled source jobs remain explicitly partial'
    except (ValueError,TypeError,KeyError,IndexError) as error:result['error']=str(error)
    return result


def _one_host_owner(matching,kind):
    """Several exact-due firings can join ONE post before its callback.

    They retain distinct timer observations. A common post+entry+exit proves
    only one serialized callback interval, never a unique timer token. Any
    differing owner/interval remains ambiguous and fails closed.
    """
    owners={(v['post'],v['host_enter_us'],v['host_exit_us']) for v in matching}
    if len(owners)>1:raise ValueError('ambiguous exact '+kind+' wake')
    return matching[0] if matching else None


def _retained_failure_windows(data,parent,stream,expected_cycles):
    """Require completed, disjoint owner receipts; numeric age is not proof.

    These are local lifecycle windows, not RX source clocks or RF success.
    The existing cycle verifier also checks copy retirement and APP counts.
    """
    from pcm_restart_evidence import cycle_time_observation
    timing=cycle_time_observation(data,expected_cycles,receive_budget=True,semantics_version=2)
    if not timing['observation_pass']:
        raise ValueError('retained stream receipts: '+repr(timing['errors']))
    windows=timing['records']['CYCLE_TIME']
    if windows[-1]['generation']!=stream or any(w['parent']!=parent for w in windows):
        raise ValueError('retained stream receipts do not belong to current parent/stream')
    return dict(windows={w['generation']:w for w in windows},
        sources={s['generation']:s for s in timing['records']['CYCLE_SOURCE']})


def _r1_held_arm(f,t,exact):
    complete,held=f['complete_us'],f['held_us']
    armed_from,fired_from=t['arm_origin'],t['fire_origin']
    if (type(complete) is not int or type(held) is not int or
        not (complete==held==0 or f['kind'] in (2,4) and 0<complete<=held<=f['observed_us'])):
        raise ValueError('invalid held RX time pair')
    origins=('UNKNOWN','DIRECT','STREAM','RX_ENTRY','RX_FULL','SOURCE','RX_RETRY')
    if (type(armed_from) is not int or type(fired_from) is not int or
        not 0<=armed_from<len(origins) or not 0<=fired_from<len(origins) or
        t['result'] and (armed_from or fired_from) or not t['fire_token'] and fired_from):
        raise ValueError('invalid timer arm origin')
    same_arm=(exact and t['generation']==f['generation'] and t['token']==t['fire_token'] and
        t['due_us']==f['due_us'] and 0<t['armed_us']<=t['fire_us'])
    if same_arm and armed_from!=fired_from:
        raise ValueError('timer arm origin changed under the same token')
    return dict(complete_us=complete or None,held_us=held or None,
        held_past_target_us=held-f['due_us'] if held else None,
        arm_origin=origins[armed_from] if same_arm else None,
        arm_past_held_us=t['armed_us']-held if same_arm and held else None)


def r1_failure_observation(data,parent,stream,*,owner_revision=1,expected_cycles=None):
    """Frozen task snapshots AFTER actual failure; not assumed causal wakes.

    An unrelated/latest timer firing stays raw. Derive timer/bridge/Host splits
    only with exact due+stream and temporal containment, never nearby tokens.
    Snapshot gaps and unfinished enqueue remain visible.
    """
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,stream)):
        raise ValueError('explicit R1 failure owners required')
    if (type(owner_revision) is not int or owner_revision not in (1,2) or
        (owner_revision==1 and expected_cycles is not None) or
        (owner_revision==2 and (type(expected_cycles) is not int or not 1<=expected_cycles<=3))):
        raise ValueError('typed owner revision; retained revision2 requires expected completed cycles1..3')
    sf='version parent generation seen admission_late dispatch_late incomplete samples omitted saturated invalid epochs epoch native_epoch epoch_seen capacity irq'
    scope=_row(data,'R1_FAILURE_SCOPE',sf,'PCM')
    late=bool(scope and scope['version']==2)
    if late:
        sf+=' query_errors epoch_query_errors'
        scope=_row(data,'R1_FAILURE_SCOPE',sf,'PCM')
    current=_row(data,'RX_R1_SCOPE','generation source_generation epoch late incomplete rejected_late irq','PCM')
    checks=dict(owned_balanced_scope=bool(scope and current and scope['parent']==current['generation']==parent and
        scope['generation']==current['source_generation']==stream and scope['epoch']<=scope['native_epoch']==current['epoch'] and
        scope['version'] in (1,2) and scope['capacity']==4 and scope['irq']==scope['saturated']==scope['invalid']==current['irq']==0 and
        0<scope['epochs'] and 0<scope['epoch'] and scope['seen']==sum(scope[k] for k in ('admission_late','dispatch_late','incomplete'))+(scope['query_errors'] if late else 0) and
        scope['samples']==min(4,scope['seen']) and scope['omitted']==scope['seen']-scope['samples'] and
        scope['seen']>=scope['epoch_seen']==sum(current[k] for k in ('late','incomplete','rejected_late'))+(scope['epoch_query_errors'] if late else 0) and
        all(0<=scope[k]<2**32 for k in sf.split())),
        owned_failure_records=False,atomic_snapshot_metadata=False,sampled_kinds_bounded=False)
    records={};samples=[];errors=[];retained=None
    if owner_revision==2:
        try:retained=_retained_failure_windows(data,parent,stream,expected_cycles)
        except (ValueError,KeyError,TypeError) as e:errors.append(str(e))
        checks['retained_stream_windows']=retained is not None
    # Reuse the versioned source-time parser. This is local lifecycle context,
    # not the RX SDU's source clock or proof that protocol STOP was accepted.
    from service_timing_evidence import runtime_time_observation
    source_time=runtime_time_observation(data,parent,stream)
    source=source_time['source']
    source_known=bool(source_time['source_well_formed'] and source['generated'] and
        source['first_us']>0 and not source['clock_errors'])
    source_context=dict(version=1,known=source_known,source=source,
        scope='same-board last local source stream/first close marker only; not RX SDU identity, STOP admission/completion, cancellation or an exclusion from failures')
    public_stop=None
    if b'[AUDIOPCM] STOP_ACCEPT ' in data:
        from service_timing_evidence import stop_acceptance_observation
        public_stop=stop_acceptance_observation(data)
    ff='slot parent generation epoch ordinal kind group due_us deadline_us observed_us length status irq'
    hf='slot result captured_us post running pending dirty enqueue_begin_us enqueue_end_us host_enter_us previous_post previous_exit_us irq'
    tf='slot result generation token active armed fault due_us armed_us fire_generation fire_token fire_due_us fire_us irq'
    try:
        failures=rows(data,'R1_FAILURE_SAMPLE',ff);hosts=rows(data,'R1_FAILURE_HOST',hf);timers=rows(data,'R1_FAILURE_TIMER',tf)
        records=dict(failures=failures,hosts=hosts,timers=timers)
        expected=list(range(scope['samples'])) if scope else []
        if not scope or any([r['slot'] for r in group]!=expected for group in (failures,hosts,timers)):
            raise ValueError('missing, duplicate or unordered failure/snapshot slots')
        held_arm=any('complete_us' in f or 'held_us' in f for f in failures) or any(
            'arm_origin' in t or 'fire_origin' in t for t in timers)
        checks['owned_failure_records']=(all(f['parent']==parent and
            (f['generation']==stream if owner_revision==1 else retained is not None and f['generation'] in retained['windows']) and
            0<f['epoch']<=scope['epoch'] and 0<=f['ordinal']<4 and f['kind'] in ((1,2,3,4) if late else (1,2,3)) and
            f['irq']==0 and (f['status'] in (0,2) if late and f['kind']==2 else f['status']==0 if f['kind']==4 else f['status']==2) and 0<=f['group']<2**64 and
            0<f['due_us']<f['deadline_us']<2**64 and f['deadline_us']-f['due_us']==2000 and
            f['due_us']<=f['observed_us']<2**64 and
            (0<=f['length']<=1440 if f['kind'] in (1,4) or late and f['kind']==2 and f['status']==0 else f['length']==0) and
            (f['observed_us']>=f['deadline_us'] if f['kind'] in (2,4) else True) for f in failures) and
            all((a['epoch'],a['ordinal'])<(b['epoch'],b['ordinal']) and a['observed_us']<=b['observed_us']
                for a,b in zip(failures,failures[1:])))
        if owner_revision==2:
            epoch_owners={}
            for f,h in zip(failures,hosts):
                w=retained['windows'].get(f['generation']) if retained else None
                if (not w or h['result'] or not w['request_us']<=f['observed_us']<=h['captured_us']<=w['end_us'] or
                    f['epoch']==scope['epoch'] and f['generation']!=stream or
                    f['epoch'] in epoch_owners and epoch_owners[f['epoch']]!=f['generation']):
                    checks['retained_stream_windows']=False
                epoch_owners[f['epoch']]=f['generation']
        snapshot_ok=True
        for f,h,t in zip(failures,hosts,timers):
            valid_host=h['result']==0;valid_timer=t['result']==0
            snapshot_ok &= h['irq']==t['irq']==0
            if valid_host:
                snapshot_ok &= (f['observed_us']<=h['captured_us']<2**64 and 0<h['post']<2**32 and
                    h['running'] in (0,1) and h['pending'] in (0,1) and h['dirty'] in (0,1) and
                    0<h['enqueue_begin_us']<=h['captured_us'] and
                    (h['enqueue_end_us']==0 or h['enqueue_begin_us']<=h['enqueue_end_us']<=h['captured_us']) and
                    0<=h['previous_post']<=h['post'] and 0<=h['previous_exit_us']<=h['captured_us'] and
                    bool(h['previous_post'])==bool(h['previous_exit_us']) and
                    (h['pending']==1 and h['previous_post']<h['post'] and h['enqueue_begin_us']<=h['host_enter_us']<=f['observed_us'] and
                     h['previous_exit_us']<=h['host_enter_us'] if h['running'] else h['host_enter_us']==0))
            else:
                snapshot_ok &= h['result'] in (-11,-12) and all(h[k]==0 for k in hf.split() if k not in ('slot','result'))
            if valid_timer:
                snapshot_ok &= (0<t['generation']<2**32 and all(0<=t[k]<2**32 for k in ('token','fire_token','fire_generation')) and
                    all(t[k] in (0,1) for k in ('active','armed','fault')) and
                    all(0<=t[k]<2**64 for k in ('due_us','armed_us','fire_due_us','fire_us')) and
                    (t['due_us']>0 and t['armed_us']>0 if t['token'] else t['due_us']==t['armed_us']==0) and
                    t['fire_token']<=t['token'] and
                    (t['fire_generation']>0 and t['fire_due_us']>0 and t['fire_us']>0 if t['fire_token'] else t['fire_generation']==t['fire_due_us']==t['fire_us']==0) and
                    (not valid_host or max(t['armed_us'],t['fire_us'])<=h['captured_us']))
            else:
                snapshot_ok &= t['result'] in (-12,-13) and all(t[k]==0 for k in tf.split() if k not in ('slot','result'))
            running=valid_host and h['running']==1
            exact=(valid_timer and t['fire_generation']==(f['generation'] if owner_revision==2 else stream) and t['fire_due_us']==f['due_us'] and
                0<t['fire_us']<=f['observed_us'])
            prehost=bool(exact and running and t['fire_us']<=h['host_enter_us'])
            bridge=bool(prehost and t['fire_us']<=h['enqueue_begin_us'])
            samples.append(dict(slot=f['slot'],kind=f['kind'],group=f['group'],epoch=f['epoch'],
                lateness_past_delivery_us=f['observed_us']-f['due_us'],
                deadline_slack_us=f['deadline_us']-f['observed_us'],
                snapshot_gap_us=h['captured_us']-f['observed_us'] if valid_host else None,
                executing_post=h['post'] if running else None,exact_due_firing_observed=bool(exact),
                actual_callback_already_late=bool(h['host_enter_us']>=f['deadline_us']) if running else None,
                timer_lateness_us=t['fire_us']-f['due_us'] if exact else None,
                fire_to_host_us=h['host_enter_us']-t['fire_us'] if prehost else None,
                fire_to_enqueue_begin_us=h['enqueue_begin_us']-t['fire_us'] if bridge else None,
                enqueue_begin_to_host_us=h['host_enter_us']-h['enqueue_begin_us'] if running else None,
                enqueue_return_observed=bool(h['enqueue_end_us']) if valid_host else None,
                host_to_failure_us=f['observed_us']-h['host_enter_us'] if running else None,
                previous_post_carryover_us=max(0,h['previous_exit_us']-f['due_us']) if valid_host else None))
            if held_arm:
                samples[-1]['held_arm']=_r1_held_arm(f,t,exact)
            own_source=(retained['sources'].get(f['generation']) if retained else None) if owner_revision==2 else source
            own_known=bool(own_source and own_source['generated'] and own_source['first_us']>0 and
                not own_source['clock_errors']) if owner_revision==2 else source_known
            close=own_source['stop_observed_us'] if own_known and own_source['stop_kind'] else None
            phase=('UNKNOWN' if not own_known else 'BEFORE_FIRST_GENERATION' if f['observed_us']<own_source['first_us'] else
                'CLOSE_NOT_OBSERVED' if close is None else 'BEFORE_LOCAL_CLOSE' if f['observed_us']<close else
                'AT_LOCAL_CLOSE' if f['observed_us']==close else 'AFTER_LOCAL_CLOSE')
            samples[-1]['local_source_context']=dict(version=1,phase=phase,
                observed_minus_close_us=f['observed_us']-close if close is not None else None)
            if public_stop is not None:
                a=public_stop['record'];known=bool(public_stop['clock_witness'] and a['generation']==f['generation'])
                phase=('UNKNOWN' if not known else 'BEFORE_PUBLIC_STOP' if f['observed_us']<a['before_us'] else
                    'AFTER_PUBLIC_STOP' if f['observed_us']>a['after_us'] else 'STOP_BRACKET_BOUNDARY')
                samples[-1]['public_stop_context']=dict(version=1,phase=phase,
                    observed_minus_accept_us=[f['observed_us']-a['after_us'],f['observed_us']-a['before_us']] if known else None)
        checks['atomic_snapshot_metadata']=bool(snapshot_ok)
        counts=Counter(f['kind'] for f in failures)
        checks['sampled_kinds_bounded']=all(counts[k]<=scope[name] for k,name in
            (((1,'admission_late'),(2,'dispatch_late'),(3,'incomplete'),(4,'query_errors')) if late else
             ((1,'admission_late'),(2,'dispatch_late'),(3,'incomplete'))))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    integrity=all(checks.values()) and not errors
    result=dict(scope='first4 actual timing failures over parent owner lifetime, snapshots AFTER failure/callback; latest unrelated timer is not its cause; no future bound',
        observation_pass=integrity,checks=checks,record=scope,records=records,samples=samples,errors=errors,local_source_context=source_context,
        failure_exercised=bool(scope and scope['seen']>0),no_recorded_timing_failure=bool(integrity and scope['seen']==0),
        physical_bound_verified=False,full_acceptance=False)
    if owner_revision==2:
        result['owner_semantics_version']=2
        result['retained_windows']=list(retained['windows'].values()) if retained else []
        for f,s in zip(records.get('failures',[]),samples):
            s.update(parent=f['parent'],generation=f['generation'],ordinal=f['ordinal'])
            s['local_source_context'].update(version=2,generation=f['generation'])
    return result


def runtime_budget_observation(data,generation,stream,epoch,role,wire,source_budget=False,clock_provider=0):
    """Join exact source tickets and deadline tokens on ONE serialized Host.

    Separate from the historical observer/verdict. Intersections are LOCAL
    callback wall intervals, not RF collisions, same-frame E2E, CPU cycles or
    worst-case bounds. Missing bounded-prefix witnesses stay missing.
    """
    from service_timing_evidence import service_timing_observation
    from tx_acceptance_evidence import acceptance_observation
    service=service_timing_observation(data,generation,stream,epoch,role,wire,source_budget,clock_provider)
    wake=wake_observation(data,stream)
    acceptance=acceptance_observation(data,generation,stream,1440)
    checks=dict(wake_integrity=wake['observation_pass'],acceptance_integrity=acceptance['observation_pass'],
        collection_windows=service['checks'].get('exact_collection_windows',False),
        accepted_target=service['checks'].get('target_bound_publication',False),
        source_schedule=service['checks'].get('absolute_source_schedule',False),
        rx_projection=service['checks'].get('owned_rx_projection',False),
        rx_targets=service['checks'].get('r1_matches_rx_target',False),source_records=False)
    if source_budget:checks['source_phase_policy']=service['checks'].get('source_phase_budget',False)
    sources=[];dispatches=[];errors=[]
    try:
        schedule=rows(data,'SOURCE_SCHEDULE','slot generation ticket index scheduled_us generated_us deadline_us irq')
        submitted=rows(data,'SOURCE_SAMPLE','slot generation ticket index generated_us before_us accepted_us irq')
        captures=[r for r in service['records']['SERVICE_T_CAPTURE'] if r['kind']==0]
        publish=acceptance['records'];windows=service['records']['TX_COLLECT']
        groups=(schedule,submitted,captures,publish,windows)
        if any(len(g)!=4 or len({r['ticket'] for r in g})!=4 for g in groups):
            raise ValueError('four unique exact tickets required in every source stage')
        by_ticket=[{r['ticket']:r for r in g} for g in groups]
        if any(set(g)!=set(by_ticket[0]) for g in by_ticket):raise ValueError('source stage ticket sets differ')
        for s in schedule:
            _,a,c,p,t=(g[s['ticket']] for g in by_ticket)
            if not (s['generation']==a['generation']==stream and s['irq']==a['irq']==0 and
                    s['slot']==a['slot'] and s['index']==a['index'] and
                    s['generated_us']==a['generated_us'] and
                    0<s['scheduled_us']<=a['generated_us']<=a['before_us']<=a['accepted_us']<=
                    c['observed_us']<=p['copy_begin_us']<=p['before_us']<=p['after_us']<=t['through_us']<2**64):
                raise ValueError('source ownership or stage order mismatch')
            matching=[v for v in wake['records'] if v['state']==3 and v['generation']==stream and
                v['due_us']==s['scheduled_us'] and v['host_enter_us']<=a['generated_us']<=v['host_exit_us']]
            v=_one_host_owner(matching,'source')
            sources.append(dict(ticket=s['ticket'],index=s['index'],scheduled_us=s['scheduled_us'],
                source_wake_token=v['token'] if len(matching)==1 else None,
                wake_host_enter_to_generated_us=a['generated_us']-v['host_enter_us'] if v else None,
                scheduled_to_generated_us=a['generated_us']-s['scheduled_us'],
                generated_to_public_accept_us=a['accepted_us']-a['generated_us'],
                public_accept_to_select_us=c['observed_us']-a['accepted_us'],
                select_to_copy_us=p['copy_begin_us']-c['observed_us'],
                copy_to_publication_us=[p['before_us']-p['copy_begin_us'],p['after_us']-p['copy_begin_us']],
                cutoff_slack_after_publication_us=t['through_us']-p['after_us']))
            if len(matching)>1:sources[-1].update(source_wake_post=v['post'],
                source_wake_tokens=[x['token'] for x in matching])
            if source_budget:sources[-1].update(
                source_job_observed_us=v['host_exit_us']-s['scheduled_us'] if v else None,
                within_declared_source_job=v['host_exit_us']-s['scheduled_us']<=3000 if v else None)
        checks['source_records']=True
        r1=service['r1_record']
        for r in service['records']['RX_R1_SAMPLE']:
            if not (r1 and r1['generation']==r['generation']==generation and
                    r1['source_generation']==r['source_generation']==stream and
                    0<r1['epoch']==r['epoch']<2**32 and r['irq']==0 and
                    0<r['due_us']<r['deadline_us']<2**64 and
                    r['due_us']<=r['observed_us']<2**64 and r['status'] in (0,1,2)):
                raise ValueError('foreign r1 dispatch')
            matching=[v for v in wake['records'] if v['state']==3 and v['due_us']==r['due_us'] and
                v['host_enter_us']<=r['observed_us']<=v['host_exit_us']]
            v=_one_host_owner(matching,'r1')
            # Multiple deadlines may join ONE pending post. Count its wall
            # interval once, retaining all observed tokens rather than
            # inventing multiple serialized callbacks from joined records.
            other={}
            for x in wake['records']:
                if (x['state']==3 and x['host_enter_us']<r['due_us']<x['host_exit_us'] and
                        (v is None or x['post']!=v['post'])):
                    key=(x['post'],x['host_enter_us'],x['host_exit_us'])
                    if key not in other:other[key]=dict(tokens=[],post=x['post'],host_exit_us=x['host_exit_us'],
                        carryover_past_due_us=x['host_exit_us']-r['due_us'],
                        remaining_after_callback_us=r['deadline_us']-x['host_exit_us'])
                    other[key]['tokens'].append(x['token'])
            dispatches.append(dict(group=r['group'],status=r['status'],due_us=r['due_us'],
                deadline_us=r['deadline_us'],observed_us=r['observed_us'],
                token=v['token'] if len(matching)==1 else None,other_host_callbacks_crossing_due=list(other.values()),
                timer_lateness_us=v['fired_us']-v['due_us'] if len(matching)==1 else None,
                fire_to_host_us=v['host_enter_us']-v['fired_us'] if len(matching)==1 else None,
                host_to_dispatch_us=r['observed_us']-v['host_enter_us'] if v else None,
                dispatch_slack_us=r['deadline_us']-r['observed_us']))
            if len(matching)>1:dispatches[-1].update(post=v['post'],deadline_token_observations=[dict(
                token=x['token'],timer_lateness_us=x['fired_us']-x['due_us'],
                fire_to_host_us=x['host_enter_us']-x['fired_us']) for x in matching])
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    result=dict(scope='bounded exact-ticket/token local Host wall-time budget witnesses; NOT CPU/RF/E2E or a future bound',
        observation_pass=all(checks.values()) and not errors,checks=checks,sources=sources,dispatches=dispatches,
        source_wake_matches=sum(v['source_wake_token'] is not None for v in sources),
        r1_wake_matches=sum(v['token'] is not None for v in dispatches),errors=errors,
        quality_without_rejection=service['quality_without_rejection'],physical_bound_verified=False,full_acceptance=False)
    if source_budget:result['declared_source_job_observed_prefix_pass']=bool(len(sources)==4 and
        all(v['within_declared_source_job'] is True for v in sources))
    return result


CLOCK_CAPTURE_FIELDS='version slot parent generation ticket phase valid time_valid span_over result before_us after_us reference latch_valid initial last polls requested irq'
CLOCK_CONTINUATION_FIELDS='version kind slot parent generation ticket valid stop checked_us busy256 checks irq'
CLOCK_READOUT_FIELDS=CLOCK_CONTINUATION_FIELDS+' ready post_reads'


def clock_continuation_check(c,d,kind,generation,stream,readout=False):
    if (d['version']!=(2 if readout else 1) or d['kind']!=kind or d['slot']!=c['slot'] or d['parent']!=generation or
        d['generation']!=stream or d['ticket']!=c['ticket'] or d['irq']!=0 or d['valid'] not in (0,1) or
        not 0<=d['checked_us']<2**64 or not 0<=d['busy256']<2**32 or not 0<=d['checks']<=3840):
        raise ValueError('continuation owner/range mismatch')
    if readout and (not 0<=d['ready']<2**32 or d['post_reads'] not in (0,1)):
        raise ValueError('invalid final readout range')
    if not d['valid']:
        if any(d[k] for k in ('stop','checked_us','busy256','checks')) or c['polls']>256 or readout and (d['ready'] or d['post_reads']):
            raise ValueError('unexercised continuation must retain legacy budget')
        return None
    if (not c['valid'] or not c['latch_valid'] or not c['requested'] or c['initial']&2**31 or
        not d['busy256']&2**31 or c['phase']<2 or not 256<=c['polls']<=4096):
        raise ValueError('continuation must own a pending256-read request')
    extra=c['polls']-256
    if readout:
        if d['stop'] in (1,5):
            if d['post_reads']!=1 or d['ready']&2**31:raise ValueError('ready then exactly one final read required')
        elif d['post_reads'] or d['ready']:raise ValueError('no final read before status ready')
    if d['stop'] in ((1,5) if readout else (1,)):
        if (not extra or d['checks']!=extra or bool(c['last']&2**31)!=(d['stop']==5) or
            not c['before_us']<=d['checked_us']<c['before_us']+1000 or
            c['time_valid'] and d['checked_us']>c['after_us']):
            raise ValueError('completed continuation guard/poll mismatch')
        if d['stop']==5:
            if c['phase']!=2 or c['result']!=-4:raise ValueError('busy readout must fail without publishing')
            return 'CONTINUATION_READOUT_BUSY'
        return 'CONTINUATION_COMPLETE'
    if c['phase']!=2 or not c['last']&2**31:raise ValueError('failed continuation is a pending latch failure')
    if d['stop']==2:
        if (c['result']!=-8 or d['checks']!=extra+1 or d['checked_us']<c['before_us']+1000 or
            c['time_valid'] and d['checked_us']>c['after_us']):raise ValueError('time budget not observed')
        return 'CONTINUATION_TIME_BUDGET'
    if d['stop']==3:
        if c['result']!=-7 or d['checks']!=extra+1 and not(d['checks']==extra==0):
            raise ValueError('invalid clock exit mismatch')
        # Only the final guard is retained: an intermediate backward jump cannot
        # be reconstructed. This is a reported exit, not a verified physical fault.
        return 'CONTINUATION_CLOCK_INVALID_REPORTED'
    if d['stop']==4:
        if (c['result']!=-8 or c['polls']!=4096 or d['checks']!=3840 or
            not c['before_us']<=d['checked_us']<c['before_us']+1000):raise ValueError('hard safety limit mismatch')
        return 'CONTINUATION_HARD_LIMIT'
    raise ValueError('unknown continuation exit')


def clock_policy_observation(data,generation,stream,scope,revision):
    errors=[];samples=[];parsed=[];continuations=[];r=None
    try:
        if type(revision) is not int or revision not in (0,1,2):raise ValueError('typed clock policy required')
        parsed=rows(data,'SERVICE_CLOCK_RESCUE',CLOCK_CAPTURE_FIELDS)
        continuations=rows(data,'SERVICE_CLOCK_CONTINUATION',CLOCK_READOUT_FIELDS if revision==2 else CLOCK_CONTINUATION_FIELDS)
        policy=rows(data,'SERVICE_CLOCK_POLICY','version parent generation calls continued completed usable timed invalid limited samples capacity acquisition_us initial_polls hard_polls irq'+(' readout_busy' if revision==2 else ''))
        if not revision:
            if parsed or continuations or policy:raise ValueError('undeclared clock deadline policy')
            return dict(observation_pass=True,exercised=False,full_acceptance=False,scope='clock deadline policy disabled')
        if len(policy)!=1:raise ValueError('one owned clock policy scope required')
        r=policy[0]
        if (r['version']!=revision or r['parent']!=generation or r['generation']!=stream or r['irq']!=0 or
            (r['acquisition_us'],r['initial_polls'],r['hard_polls'],r['capacity'])!=(1000,256,4096,4) or
            any(not 0<=v<2**32 for v in r.values()) or
            r['continued']!=sum(r[k] for k in ('completed','timed','invalid','limited')) or
            not r['usable']<=r['completed']-r.get('readout_busy',0)<=r['completed']<=r['continued']<=r['calls'] or
            r['calls']!=sum(scope[k] for k in ('clock','select','publish'))+scope['accepted'] or
            r['samples']!=min(4,r['usable']) or len(parsed)!=r['samples'] or
            {c['slot'] for c in parsed}!=set(range(r['samples']))):raise ValueError('clock policy ledger mismatch')
        rescues=[d for d in continuations if d['kind']==1]
        if len(rescues)!=len(parsed) or len({d['slot'] for d in rescues})!=len(rescues):raise ValueError('rescue continuation slots mismatch')
        for c in parsed:
            if (c['version']!=1 or c['parent']!=generation or c['generation']!=stream or not 0<c['ticket']<2**32 or c['irq']!=0 or
                (c['phase'],c['valid'],c['time_valid'],c['span_over'],c['result'],c['latch_valid'],c['requested'])!=(5,1,1,0,0,1,1) or
                not 0<c['before_us']<=c['after_us']<2**64 or c['after_us']-c['before_us']>1000 or
                not 0<c['reference']<2**32 or not 0<=c['initial']<2**32 or not 0<=c['last']<2**32 or
                c['initial']&2**31 or c['last']&2**31):raise ValueError('invalid usable clock witness')
            d=next(d for d in rescues if d['slot']==c['slot'])
            if clock_continuation_check(c,d,1,generation,stream,revision==2)!='CONTINUATION_COMPLETE':raise ValueError('rescue must actually complete')
            samples.append(dict(ticket=c['ticket'],polls=c['polls'],bracket_us=c['after_us']-c['before_us'],checks=d['checks'],**(dict(ready_word=d['ready'],final_word=c['last'],changed=d['ready']!=c['last'],coarse_delta_ticks=((c['last']&0x3fffffff)-(d['ready']&0x3fffffff))&0x3fffffff) if revision==2 else {})))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='local usable clock acquisition and first4 copies, NOT native SDU publish/retirement, RF, physical bounds or formal PCM delivery',
        observation_pass=not errors,record=r,records=parsed,continuations=continuations,samples=samples,errors=errors,
        exercised=bool(r and r['continued']),full_acceptance=False)


def clock_failure_observation(data,generation,stream,rejections,revision):
    """Owned first4 attempt details, not clock calibration or an RF result."""
    errors=[];parsed=[];samples=[]
    fields=CLOCK_CAPTURE_FIELDS
    try:
        if type(revision) is not int or revision not in (0,1,2,3):raise ValueError('typed clock capture revision required')
        parsed=rows(data,'SERVICE_CLOCK_FAILURE',fields)
        if not revision:
            if parsed:raise ValueError('undeclared clock failure capture')
            return dict(observation_pass=True,exercised=False,full_acceptance=False,scope='capture disabled')
        continuation_rows=rows(data,'SERVICE_CLOCK_CONTINUATION',CLOCK_READOUT_FIELDS if revision==3 else CLOCK_CONTINUATION_FIELDS) if revision>=2 else []
        failures=[d for d in continuation_rows if d['kind']==0]
        if revision>=2 and (len(failures)!=len(parsed) or len({d['slot'] for d in failures})!=len(failures) or
            any(d['kind'] not in (0,1) for d in continuation_rows)):
            raise ValueError('clock failure continuation slots mismatch')
        expected={r['slot']:r for r in rejections if r['stage']==1}
        if len(parsed)!=len(expected) or len({r['slot'] for r in parsed})!=len(parsed) or set(expected)!={r['slot'] for r in parsed}:
            raise ValueError('clock capture slots must match exactly the retained CLOCK failures')
        for c in parsed:
            f=expected[c['slot']]
            if (c['version']!=revision or c['parent']!=generation or c['generation']!=stream or c['ticket']!=f['ticket'] or c['irq']!=0 or
                any(c[k] not in (0,1) for k in ('valid','time_valid','span_over','latch_valid','requested')) or
                not all(0<=c[k]<2**64 for k in ('before_us','after_us')) or
                not all(0<=c[k]<2**32 for k in ('initial','last','reference')) or not 0<=c['polls']<=(4096 if revision>=2 else 256)):
                raise ValueError('clock capture identity/ranges/context mismatch')
            continued=clock_continuation_check(c,next(d for d in failures if d['slot']==c['slot']),0,generation,stream,revision==3) if revision>=2 else None
            if not c['valid']:
                if f['raw_result']==-8 or any(c[k] for k in fields.split() if k not in ('version','slot','parent','generation','ticket','irq')):
                    raise ValueError('uncaptured CLOCK failure cannot fabricate an acquisition timeout')
                samples.append(dict(slot=c['slot'],ticket=c['ticket'],captured=False,cause='UNKNOWN'));continue
            time_valid=bool(c['before_us'] and c['after_us'] and c['after_us']>=c['before_us'])
            span=c['after_us']-c['before_us'] if time_valid else None
            if (c['result']!=f['raw_result'] or c['phase'] not in (1,2,3,4) or c['time_valid']!=int(time_valid) or
                c['span_over']!=int(span is not None and span>1000) or
                time_valid and not(f['generated_us']<=c['before_us']<=c['after_us']<=f['observed_us'])):
                raise ValueError('clock capture phase/result/time facts mismatch')
            cause='UNKNOWN'
            if c['phase']==1:
                if c['reference'] or c['latch_valid'] or c['initial'] or c['last'] or c['polls'] or c['requested'] or c['result'] not in (-4,-7):
                    raise ValueError('reference rejection must precede MMIO')
                cause='REFERENCE'
            else:
                if not c['reference'] or not c['latch_valid']:raise ValueError('missing admitted reference/latch transaction')
                if c['phase']==2:
                    if continued:
                        if continued=='CONTINUATION_COMPLETE':raise ValueError('completed latch cannot fail at LATCH phase')
                        cause=continued
                    elif c['result']==-4:
                        if c['requested'] or c['polls'] or c['initial']!=c['last'] or not c['initial']&2**31:
                            raise ValueError('already-busy transaction must not request/poll again')
                        cause='LATCH_ALREADY_BUSY'
                    elif c['result']==-8:
                        if c['requested']!=1 or c['polls']!=256 or c['initial']&2**31 or not c['last']&2**31:
                            raise ValueError('latch exhaustion requires256 polls and an uncleared final request')
                        cause='LATCH_POLL_BUDGET'
                    else:raise ValueError('invalid raw latch failure')
                else:
                    if c['requested']!=1 or not 1<=c['polls']<=(4096 if continued else 256) or c['initial']&2**31 or c['last']&2**31:
                        raise ValueError('post-latch failure needs a completed raw transaction')
                    if c['phase']==3:
                        if not(c['result']==-8 and c['span_over'] or c['result']==-7 and not time_valid):
                            raise ValueError('span failure must retain its actual time predicate')
                        cause='ACQUISITION_SPAN' if c['result']==-8 else 'ACQUISITION_CLOCK_INVALID'
                    else:
                        if not time_valid or c['span_over'] or c['result'] not in (-1,-7,-11):raise ValueError('invalid projection failure')
                        cause='REFERENCE_PROJECTION'
            samples.append(dict(slot=c['slot'],ticket=c['ticket'],captured=True,cause=cause,raw_result=c['result'],
                phase=c['phase'],polls=c['polls'],requested=c['requested'],initial=c['initial'],last=c['last'],
                bracket_us=span,time_valid=time_valid,span_over=bool(c['span_over'])))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='retained first4 rejection records only; raw existing MMIO and local bracket, not all failures, calibrated clock, CPU bound or air outcome',
        observation_pass=not errors,records=parsed,samples=samples,errors=errors,
        exercised=any(s['captured'] for s in samples),full_acceptance=False)


def rejection_observation(data,generation,stream,role,wire,revision=0,capture_revision=0,clock_policy=0,clock_provider=0,receipt_revision=0):
    if (any(type(v) is not int or not 0<v<2**32 for v in (generation,stream)) or type(role) is not int or
        role not in (0,1) or type(wire) is not bytes or len(wire)!=56):raise ValueError('explicit owners/role/wire required')
    if type(revision) is not int or revision not in (0,1):raise ValueError('explicit TX rejection semantics revision required')
    if type(clock_provider) is not int or clock_provider not in (0,1):raise ValueError('explicit Controller clock provider revision0/1 required')
    if clock_provider and (revision!=1 or clock_policy):raise ValueError('Controller provider requires rejection1 and no continuation policy')
    if type(capture_revision) is not int or capture_revision not in (0,1,2,3):raise ValueError('explicit clock capture revision required')
    if capture_revision and revision!=1:raise ValueError('clock capture requires TX rejection semantics1')
    if type(clock_policy) is not int or clock_policy not in (0,1,2) or (clock_policy,capture_revision) not in ((0,0),(0,1),(1,2),(2,3)):raise ValueError('declared clock policy/capture pair mismatch')
    if type(receipt_revision) is not int or receipt_revision not in (0,1):raise ValueError('explicit SDU receipt revision0/1 required')
    reasons=dict(REASONS,clock_sample=-15) if revision else REASONS
    fields='generation source_generation group clock select publish busy credit queue state expired stale security context argument unsupported data resource other samples capacity irq'
    if revision:fields+=' version clock_sample'
    scope=_row(data,'SERVICE_REJECT_SCOPE',fields,'PCM')
    total=_row(data,'SERVICE_TIMING_SCOPE','generation source_generation attempts accepted rejected irq','PCM')
    target=_row(data,'TX_TARGET_SCOPE','generation waits missed rejected irq','PCM')
    public=_row(data,'TX_OUTCOME','completed unconfirmed expired cancelled failed irq','PCM') if revision else None
    checks={'owned_balanced_scope':bool(scope and total and target and
        scope['generation']==total['generation']==target['generation']==generation and scope['source_generation']==total['source_generation']==stream and
        scope['irq']==total['irq']==target['irq']==0 and scope['capacity']==4 and
        (scope.get('version')==1 and scope['clock_sample']<=scope['clock'] if revision else 'version' not in scope and 'clock_sample' not in scope) and
        all(0<=scope[k]<2**32 for k in fields.split()) and total['rejected']==sum(scope[k] for k in ('group','clock','select','publish'))==sum(scope[k] for k in (*reasons,'other')) and
        total['attempts']==total['accepted']+total['rejected'] and scope['samples']==min(4,total['rejected'])),'bounded_rows':False,'valid_partial_snapshots':False,'select_results_recomputed':False,'sampled_reason_totals':False}
    if revision:checks['public_failure_class_partition']=bool(scope and public and public['irq']==0 and
        all(0<=v<2**32 for v in public.values()) and public['failed']>=scope['clock_sample'] and public['expired']>=scope['expired'])
    samples=[];errors=[];records={}
    receipt_rows={}
    if receipt_revision:
        from service_timing_evidence import sdu_receipt_observation
        receipt=sdu_receipt_observation(data,generation,stream)
        checks['recorded_sdu_receipt_consistent']=receipt['observation_pass']
        records['sdu_receipt']=receipt
        receipt_rows={q['record']['slot']:q['record'] for q in receipt['samples'] if q['record']['kind']==1}
    bits=int.from_bytes(wire,'little');instant=(bits>>16)&0xffffffff;g=(bits>>48)&65535
    checks['explicit_conditional_profile']=(instant<2**30 and g==80 and (bits>>120)&0xffffff==8000 and
        (bits>>144)&0xffffff==6000 and (bits>>264)&0xfffff==10000 and (bits>>284)&0xfffff==10000 and
        all((bits>>offset)&mask==1 for offset,mask in ((344,15),(348,15),(416,255),(424,255))))
    try:
        parsed=rows(data,'SERVICE_REJECT','slot generation source_generation ticket stage flags result current group_ticks observed_us finished_us generated_us deadline_us target after_us through_us irq'+(' raw_result' if revision else ''))
        captures=rows(data,'SERVICE_REJECT_CAPTURE','slot generation before_us after_us local remote fine irq')
        refs=rows(data,'SERVICE_REJECT_REFERENCE','slot generation owner sequence event remote local fine interval observed_us role irq')
        records=dict(rejections=parsed,captures=captures,references=refs)
        if receipt_revision:records['sdu_receipt']=receipt
        checks['bounded_rows']=bool(scope and len(parsed)==scope['samples'] and [v['slot'] for v in parsed]==list(range(len(parsed))) and
            len({v['ticket'] for v in parsed})==len(parsed) and len({v['slot'] for v in captures})==len(captures) and len({v['slot'] for v in refs})==len(refs) and
            {v['slot'] for v in captures}=={v['slot'] for v in refs}=={v['slot'] for v in parsed if v['flags']&2})
        snapshots=prediction=True
        stage_counts=Counter(v['stage'] for v in parsed);codes=Counter(v['result'] for v in parsed)
        checks['sampled_reason_totals']=bool(scope and all(scope[k]>=stage_counts[i] for i,k in enumerate(('group','clock','select','publish'))) and
            all(scope[k]>=codes[value] for k,value in reasons.items()) and scope['other']>=sum(n for c,n in codes.items() if c not in reasons.values()))
        cm={v['slot']:v for v in captures};rm={v['slot']:v for v in refs}
        for v in parsed:
            flags=v['flags'];stage=v['stage']
            snapshots &= (v['generation']==generation and v['source_generation']==stream and v['irq']==0 and
                0<v['ticket']<2**32 and v['result']<0 and 0<=stage<=3 and
                flags in ((0,1) if stage==0 else (1,) if stage==1 else (3,) if stage==2 else (7,)) and
                0<v['generated_us']<=v['observed_us']<=v['finished_us']<2**64 and v['generated_us']<v['deadline_us']<2**64 and
                (0<=v['current']<2**39 and v['group_ticks']==g if flags&1 else v['current']==v['group_ticks']==0) and
                (0<=v['target']<2**39 and v['after_us']<v['through_us'] if flags&4 else v['target']==v['after_us']==v['through_us']==0))
            if revision:
                snapshots &= (v['raw_result']==-8 and stage==1 and v['observed_us']<v['deadline_us'] if v['result']==-15 else
                    v['raw_result']==v['result'] and (v['observed_us']>=v['deadline_us'] if stage==1 and v['result']==-8 else True))
            else:snapshots &= 'raw_result' not in v and v['result']!=-15
            item=dict(ticket=v['ticket'],stage=stage,result=v['result'],snapshot_flags=flags)
            if revision:item['raw_result']=v['raw_result']
            item['local_clock_acquisition_timeout']=(stage==1 and (v['raw_result'] if revision else v['result'])==-8)
            item['public_sdu_deadline_observed']=(v['observed_us']>=v['deadline_us'])
            if flags&2:
                c,r=cm[v['slot']],rm[v['slot']]
                snapshots &= c['generation']==r['generation']==r['owner']==generation and c['irq']==r['irq']==0 and r['role']==role and c['after_us']<=v['observed_us'] and v['observed_us']-c['after_us']<=100000
                if stage==2:
                    if (bits>>120)&0xffffff!=8000 or (bits>>144)&0xffffff!=6000 or g!=80:raise ValueError('rejection model is only A8/R6/G10ms/N1')
                    predicted=-7;windows=[]
                    for counter in range(v['current'],v['current']+3):
                        point=conditional_task_window(dict(c,local_tick=c['local'],remote_fine=c['fine']),r,(instant+counter*g)%2**30)
                        after=point['latest_us']-6000;through=point['earliest_us']-1000;next_open=point['earliest_us']+4000
                        windows.append(dict(counter=counter,after_us=after,through_us=through,next_open_us=next_open))
                        if receipt_revision:
                            claim=receipt_rows.get(v['slot'])
                            if claim is None:raise ValueError('matching first SDU receipt required')
                            if claim['before_us']<=after:predicted=-4;break
                            if claim['before_us']>point['latest_us']+4000:continue
                            if claim['after_us']>next_open:predicted=-4;break
                            prediction &= bool(claim['assigned'] and claim['target']==counter and
                                claim['opening_us']==after and claim['cutoff_us']==through)
                            predicted=-8 if max(claim['after_us'],v['observed_us'])>through else 0;break
                        if v['observed_us']<=after:predicted=-4;break
                        if v['observed_us']<=next_open:
                            predicted=-8 if v['observed_us']>through else 0;break
                    prediction &= predicted==v['result']
                    item.update(predicted_result=predicted,windows=windows)
            samples.append(item)
        checks.update(valid_partial_snapshots=snapshots,select_results_recomputed=prediction)
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    if capture_revision or b'[AUDIOPCM] SERVICE_CLOCK_FAILURE ' in data:
        detail=clock_failure_observation(data,generation,stream,records.get('rejections',[]),capture_revision)
        checks['clock_failure_capture_consistent']=revision==1 and detail['observation_pass']
        records['clock_failure_capture']=detail
    policy_scope=dict(scope or {},accepted=total['accepted'] if total else -1)
    policy=clock_policy_observation(data,generation,stream,policy_scope,clock_policy)
    checks['clock_policy_consistent']=policy['observation_pass']
    if clock_policy:records['clock_policy']=policy
    if clock_provider:
        from controller_clock_evidence import observation,stamp_match
        controller=observation(data,2);consistent=controller['observation_pass']
        cm={v['slot']:v for v in records.get('captures',[])};rm={v['slot']:v for v in records.get('references',[])}
        points={v['slot']:v for v in controller['points'] if v['kind']==2}
        consistent &= set(points)=={v['slot'] for v in records.get('rejections',[]) if v['stage']>=1}
        for v in records.get('rejections',[]):
            if v['stage']==0:continue
            p=points.get(v['slot'])
            consistent &= bool(p and p['parent']==generation and p['generation']==stream and p['ticket']==v['ticket'] and p['now_us']<=v['observed_us'])
            if not p:continue
            if v['stage']==1:consistent &= p['result']==v['raw_result'] and p['valid']==0
            else:
                c=cm.get(v['slot']);r=rm.get(v['slot'])
                consistent &= bool(c and r and stamp_match(dict(p,token=p['ticket'],kind=0),
                    dict(c,local_tick=c['local']),r,generation,stream,v['ticket'],0))
        checks['controller_provider_failures_accounted']=bool(consistent)
        records['controller_clock_provider']=controller
    return dict(scope='adapter rejection stage/reason totals and first4 raw failures; native rejection after successful choice remains raw, not air-result inference',
        semantics_revision=revision,receipt_revision=receipt_revision,observation_pass=all(checks.values()) and not errors,checks=checks,record=scope,target_record=target,public_outcome=public,records=records,
        samples=samples,errors=errors,physical_bound_verified=False,full_acceptance=False)


def main():
    """Separate offline report; never overwrite historical control/PHY verdicts."""
    from pcm_profile import campaign_profile,due_service_stage
    from secure_pcm_evidence import campaign_child_epoch
    p=argparse.ArgumentParser(description='Exact local runtime budget witnesses; no device access or PCM acceptance')
    p.add_argument('run',type=Path);p.add_argument('--phy',type=Path,required=True)
    a=p.parse_args()
    try:
        campaign=a.run/'campaign.json';manifest=json.loads(campaign.read_text());expected=manifest['expected_boards']
        campaign_profile(expected)
        phy=json.loads(a.phy.read_text());campaign_hash=hashlib.sha256(campaign.read_bytes()).hexdigest()
        if set(phy['boards'])!=set(expected) or phy['campaign_sha256']!=campaign_hash:
            raise ValueError('PHY report belongs to a different campaign')
        boards={}
        for serial,b in expected.items():
            if b.get('pcm_wake_budget_audit') is not True or b.get('pcm_service_timing_experiment') is not True:
                raise ValueError('explicit paired service/wake build required')
            role=b['node']-1;data,provenance=campaign_child_epoch(a.run/(serial+'.uart.bin'),campaign,role)
            observed=phy['boards'][serial]
            if observed['provenance']!=provenance or observed['register_observation_pass'] is not True:
                raise ValueError('PHY report provenance or native geometry mismatch')
            child=observed['child']['records']['child']
            stream=_row(data,'TX_STARTUP_SCOPE','parent generation count irq','PCM')
            if not stream or stream['parent']!=child['generation'] or stream['irq']:
                raise ValueError('missing exact native/source owner')
            boards[serial]=dict(runtime_budget_observation(data,child['generation'],stream['generation'],
                child['epoch'],role,bytes.fromhex(observed['wire']),b.get('pcm_source_budget_experiment',False),b.get('pcm_controller_clock_provider_version',0)),provenance=provenance)
            if b.get('pcm_stop_admission_version',0) in (1,2):
                from service_timing_evidence import receive_admission_observation
                admission=receive_admission_observation(data,child['generation'],revision=b['pcm_stop_admission_version'])
                boards[serial]['receive_admission']=admission
                boards[serial]['observation_pass'] &= admission['observation_pass']
            elif b'[AUDIOPCM] RX_ADMISSION_SCOPE ' in data:
                raise ValueError('undeclared local RX admission record')
            if b.get('pcm_delivery_distribution_version',0)==1:
                from service_timing_evidence import delivery_distribution_observation
                distribution=delivery_distribution_observation(data,child['generation'],stream['generation'])
                boards[serial]['delivery_distribution']=distribution
                boards[serial]['observation_pass'] &= distribution['observation_pass']
            elif any(tag in data for tag in (b'[AUDIOPCM] PERIODIC_DEVIATION ',b'[AUDIOPCM] APP_RX_DEVIATION ')):
                raise ValueError('undeclared delivery distribution records')
            if b.get('pcm_source_jobs_audit') is True:
                jobs=source_job_observation(data,child['generation'],stream['generation'],relay_version=b.get('pcm_relay_source_version',0),
                    accounting_version=b.get('pcm_source_accounting_version',0))
                boards[serial]['direct_source_jobs']=jobs
                boards[serial]['observation_pass'] &= jobs['observation_pass']
            if b.get('pcm_r1_failures_audit') is True:
                failure=r1_failure_observation(data,child['generation'],stream['generation'])
                boards[serial]['r1_failures']=failure
                boards[serial]['observation_pass'] &= failure['observation_pass']
            if b.get('pcm_due_guard_trace_version',0)==1:
                from due_guard_evidence import due_guard_observation
                guard=due_guard_observation(data,child['generation'],stream['generation'])
                boards[serial]['due_guard']=guard
                boards[serial]['observation_pass'] &= guard['observation_pass']
            elif any(tag in data for tag in (b'[AUDIOPCM] DUE_GUARD_SCOPE ',b'[AUDIOPCM] R1_DUE_GUARD ')):
                raise ValueError('undeclared due guard trace records')
            if b.get('pcm_host_stage_version',0) in (1,2):
                host_stages=host_stage_observation(data,child['generation'],stream['generation'])
                host_stages['checks']['declared_policy']=bool(host_stages['policy'] and host_stages['policy']['version']==b['pcm_host_stage_version'])
                host_stages['observation_pass'] &= host_stages['checks']['declared_policy']
                boards[serial]['host_stages']=host_stages
                boards[serial]['observation_pass'] &= host_stages['observation_pass']
            elif any(tag in data for tag in (b'[AUDIOPCM] HOST_STAGE_POLICY ',b'[AUDIOPCM] R1_HOST_STAGE ')):
                raise ValueError('undeclared Host stage records')
            if b.get('pcm_host_history_version',0)==1:
                history=host_history_observation(data,child['generation'],stream['generation'])
                boards[serial]['host_history']=history
                boards[serial]['observation_pass'] &= history['observation_pass']
            elif any(tag in data for tag in (b'[AUDIOPCM] HOST_HISTORY ',b'[AUDIOPCM] R1_STAGE_HISTORY ',b'[AUDIOPCM] R1_STAGE_POINT ')):
                raise ValueError('undeclared Host history records')
            if b.get('pcm_post_phase_version',0)==1:
                phase=post_phase_observation(data,child['generation'],stream['generation'],relay_version=b.get('pcm_relay_source_version',0),
                    retained_cycles=2 if b.get('pcm_relay_source_version',0) and b.get('pcm_host_history_version',0) else None,
                    accounting_version=b.get('pcm_source_accounting_version',0))
                boards[serial]['post_phases']=phase
                boards[serial]['observation_pass'] &= phase['observation_pass']
            elif any(tag in data for tag in (b'[AUDIOPCM] SOURCE_POST_',b'[AUDIOPCM] R1_SOURCE_POST ')):
                raise ValueError('undeclared source post phase records')
            if b.get('pcm_relay_budget_audit') is True:
                from relay_budget_evidence import relay_budget_observation
                relay=relay_budget_observation(data,child['generation'],stream['generation'])
                boards[serial]['relay_budget']=relay
                boards[serial]['observation_pass'] &= relay['observation_pass']
            if b.get('pcm_due_after_source_version',0)==0 and b'[AUDIOPCM] DUE_AFTER_SOURCE ' in data:
                raise ValueError('undeclared after-source runtime record')
            before=None
            if b.get('pcm_control_due_version',0)==1:
                from relay_budget_evidence import control_due_observation
                control=control_due_observation(data,stream['generation'])
                boards[serial]['control_due']=control
                boards[serial]['observation_pass'] &= control['observation_pass']
            elif b'[AUDIOPCM] CONTROL_DUE ' in data:
                raise ValueError('undeclared control due checkpoint records')
            if b.get('pcm_due_before_source_version',0)==1:
                from relay_budget_evidence import due_before_source_observation
                before=due_before_source_observation(data,stream['generation'])
                boards[serial]['due_before_source']=before
                boards[serial]['observation_pass'] &= before['observation_pass']
            elif b'[AUDIOPCM] DUE_BEFORE_SOURCE ' in data:
                raise ValueError('undeclared before-source runtime record')
            if b.get('pcm_submit_drain_version',0)==1:
                from relay_budget_evidence import submit_drain_observation
                drain=submit_drain_observation(data);boards[serial]['submit_drain']=drain
                boards[serial]['observation_pass'] &= drain['observation_pass']
            elif b'[AUDIOPCM] WORK_SUBMIT_DRAIN ' in data:
                raise ValueError('undeclared submission wake drain record')
            if b.get('pcm_due_service_experiment') is True:
                from relay_budget_evidence import due_service_observation
                due=due_service_observation(data,stream['generation'],due_service_stage(b))
                boards[serial]['due_service']=due
                boards[serial]['observation_pass'] &= due['observation_pass']
                after=None
                if b.get('pcm_due_after_source_version',0)==1:
                    from relay_budget_evidence import due_after_source_observation
                    after=due_after_source_observation(data,stream['generation'])
                    boards[serial]['due_after_source']=after
                    boards[serial]['observation_pass'] &= after['observation_pass']
                if b.get('pcm_due_priority_version',0)==1:
                    from relay_budget_evidence import due_priority_observation
                    priority=due_priority_observation(data,child['generation'],stream['generation'],due['record'],after['record'] if after else None,before['record'] if before else None)
                    boards[serial]['due_priority']=priority
                    boards[serial]['observation_pass'] &= priority['observation_pass']
            if b.get('pcm_rx_notification_audit') is True:
                from pcm_session_evidence import rx_notification_checks
                receive=rx_notification_checks(data)
                boards[serial]['rx_notification']=receive
                boards[serial]['observation_pass'] &= receive['observation_pass']
            if b.get('pcm_channel_due_version',0)==1:
                from relay_budget_evidence import channel_due_observation
                channel_due=channel_due_observation(data,child['generation'],stream['generation'])
                boards[serial]['channel_due']=channel_due
                boards[serial]['observation_pass'] &= channel_due['observation_pass']
            elif b'[AUDIOPCM] CHANNEL_DUE_SCOPE ' in data:
                raise ValueError('undeclared channel checkpoint runtime record')
            if b.get('pcm_rx_task_dispatch_version',0)==1:
                from relay_budget_evidence import rx_task_dispatch_observation
                rx_task=rx_task_dispatch_observation(data,child['generation'],stream['generation'])
                boards[serial]['rx_task_dispatch']=rx_task
                boards[serial]['observation_pass'] &= rx_task['observation_pass']
            elif b'[AUDIOPCM] RX_TASK_DISPATCH ' in data:
                raise ValueError('undeclared public RX task dispatch record')
        result=dict(scope='offline bounded runtime budget integrity; not original PCM/control verdict or full goal acceptance',
            campaign_sha256=campaign_hash,phy_sha256=hashlib.sha256(a.phy.read_bytes()).hexdigest(),
            tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),boards=boards,
            observation_pass=all(b['observation_pass'] for b in boards.values()),full_acceptance=False)
    except (OSError,ValueError,KeyError,TypeError) as error:
        result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2))
    return 0 if result['observation_pass'] else 1


HOST_STAGES={i+1:name for i,name in enumerate(('entry-held-due','ssap','llcp','properties','root-native-rx',
    'iob-cleanup','parent-auth','channel','public-core','control-rest','before-source-held-due',
    'source','source-flush','tail-held-due','after-source-held-due','channel-admission',
    'channel-check-before','channel-native-poll','channel-check-after','channel-tx-completion',
    'channel-radio-watch','channel-periodic-poll','control-after-llcp','control-after-auth'))}


def host_stage_observation(data,parent,stream,*,owner_revision=1,expected_cycles=None):
    """Last same-post call boundary, not a CPU partition or an SDU/TX join."""
    failure=r1_failure_observation(data,parent,stream,owner_revision=owner_revision,expected_cycles=expected_cycles)
    policy=_row(data,'HOST_STAGE_POLICY','version sites irq','PCM')
    checks=dict(policy=bool(policy and (policy['version'],policy['sites']) in ((1,22),(2,24)) and policy['irq']==0 and
        policy.get('scope')=='current-owned-post-last-boundary'),owned_r1=failure['observation_pass'],records=False)
    observations=[];errors=[];stages=[]
    try:
        stages=rows(data,'R1_HOST_STAGE','version slot post stage begin_us marks errors irq')
        fs=failure['records'].get('failures',[]);hs=failure['records'].get('hosts',[])
        if [s['slot'] for s in stages]!=list(range(len(fs))) or len(hs)!=len(fs):
            raise ValueError('missing, duplicate or unordered Host stage slots')
        for s,f,h in zip(stages,fs,hs):
            if not (all(0<=s[k]<2**32 for k in ('version','slot','post','stage','marks','errors','irq')) and
                s['version']==1 and s['irq']==s['errors']==0 and 0<=s['begin_us']<2**64 and
                (s['stage'] in HOST_STAGES and s['stage']<=policy['sites'] and h['result']==0 and h['running']==1 and
                 s['post']==h['post'] and s['marks']>0 and
                 0<h['host_enter_us']<=s['begin_us']<=h['captured_us'] or
                 s['stage']==s['post']==s['begin_us']==0)):
                raise ValueError('invalid Host stage identity/clock/context')
            known=bool(s['stage'] and s['begin_us']<=f['observed_us'])
            observations.append(dict(slot=s['slot'],post=h['post'],stage=s['stage'],
                classification=HOST_STAGES[s['stage']] if known else 'UNKNOWN',
                reason='same-post boundary precedes failure observation' if known else
                    'boundary unavailable or sampled after failure; do not label a different stage',
                stage_begin_us=s['begin_us'],failure_us=f['observed_us'],
                boundary_to_failure_us=f['observed_us']-s['begin_us'] if known else None,
                host_entry_to_boundary_us=s['begin_us']-h['host_enter_us'] if s['stage'] else None,
                pure_cpu=False,root_cause_proven=False,same_frame_tx_association_proven=False))
        assigned=[s for s in stages if s['stage']]
        if (any(a['marks']>b['marks'] for a,b in zip(stages,stages[1:])) or
            any(a['post']>b['post'] for a,b in zip(assigned,assigned[1:]))):
            raise ValueError('Host stage lifetime identity moved backwards')
        checks['records']=True
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='first4 frozen failures, last registered Host boundary on same post; includes preemption, no callee-only CPU, RF, E2E or future bound',
        policy=policy,records=stages,samples=observations,checks=checks,errors=errors,
        observation_pass=all(checks.values()) and not errors,exercised=bool(observations),
        full_acceptance=False,physical_bound_verified=False)


def linked_host_stages(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    names=('ws63_native_work_stage','ws63_native_work_snapshot','ws63_audio_control_poll')
    selected=selected_functions(image_layout(build),assembly,names)
    code={n:selected[n]['instructions'] for n in names}
    marker=code[names[0]]
    checks=dict(owner_marker_in_actual_control=bool(_sites(code[names[2]],names[0])),
        marker_clock=bool(_sites(marker,'trace_clock') or _sites(marker,'uapi_tcxo_get_us')),
        marker_no_named_protocol_or_callback=not any(op=='jalr' or re.search(
            r'<[^>]*(?:alloc|printk|notify|EventWrite|TaskPriSet|fsm_event|audio_backend|audio_poll)[^>]*>',arg)
            for _,op,arg in marker))
    if not all(checks.values()):raise ValueError('Host stage selected ELF witness failed: '+repr(checks))
    return dict(scope='selected actual ELF FUNC boundaries/calls only; not whole CFG, ROM/IRQ/WCET, metadata ordering or PCM acceptance',
        selected=selected,checks=checks,full_acceptance=False)



def host_history_observation(data,parent,stream,version=1,*,owner_revision=1,expected_cycles=None):
    """First32 existing markers per exact current Host post, not CPU spans."""
    if type(version) is not int or version not in (0,1):raise ValueError('typed Host history version required')
    present=any(t in data for t in (b'[AUDIOPCM] HOST_HISTORY ',b'[AUDIOPCM] R1_STAGE_HISTORY ',b'[AUDIOPCM] R1_STAGE_POINT '))
    if not version:return dict(version=0,observation_pass=not present,markers_complete=False,full_acceptance=False)
    failure=r1_failure_observation(data,parent,stream,owner_revision=owner_revision,expected_cycles=expected_cycles);policy=_row(data,'HOST_HISTORY','version points sites irq','PCM')
    marker_policy=_row(data,'HOST_STAGE_POLICY','version sites irq','PCM')
    checks=dict(policy=bool(policy and marker_policy and policy['version']==1 and policy['points']==32 and policy['sites'] in (22,24) and policy['irq']==0 and
        (marker_policy['version'],marker_policy['sites']) in ((1,22),(2,24)) and marker_policy['sites']==policy['sites'] and marker_policy['irq']==0),
        owned_r1=failure['observation_pass'],records=False)
    samples=[];errors=[];headers=[];points=[]
    try:
        headers=rows(data,'R1_STAGE_HISTORY','version slot parent generation epoch ordinal post history_post enter_us captured_us seen used errors irq')
        points=rows(data,'R1_STAGE_POINT','version slot i stage at_us mark irq')
        stages=rows(data,'R1_HOST_STAGE','version slot post stage begin_us marks errors irq')
        fs=failure['records'].get('failures',[]);hs=failure['records'].get('hosts',[])
        if [h['slot'] for h in headers]!=list(range(len(fs))) or len(hs)!=len(fs) or len(stages)!=len(fs):raise ValueError('one ordered history per frozen failure required')
        if any(p['slot']>=len(fs) for p in points):raise ValueError('unowned history point')
        previous_post=previous_mark=0
        for h,f,host,last in zip(headers,fs,hs,stages):
            ps=[p for p in points if p['slot']==h['slot']]
            if not (h['version']==1 and h['irq']==0 and h['parent']==parent and
                h['generation']==(f['generation'] if owner_revision==2 else stream) and
                all(h[k]==f[k] for k in ('epoch','ordinal')) and h['post']==host['post'] and
                h['enter_us']==host['host_enter_us'] and h['captured_us']==host['captured_us'] and
                all(0<=h[k]<2**32 for k in ('slot','post','history_post','seen','used','errors')) and
                h['errors'] in (0,1) and h['used']==min(32,h['seen']) and
                [p['i'] for p in ps]==list(range(h['used']))):raise ValueError('invalid history owner/header/capacity')
            known=host['result']==0 and host['running']==1 and h['history_post']==h['post'] and h['post']>0
            if known:
                if not all(p['version']==1 and p['irq']==0 and 1<=p['stage']<=policy['sites'] and
                    0<p['mark']<2**32 and 0<h['enter_us']<=p['at_us']<=h['captured_us']<2**64 for p in ps):raise ValueError('invalid stage clock/range/context')
                if any(a['at_us']>z['at_us'] or a['mark']+1!=z['mark'] for a,z in zip(ps,ps[1:])):raise ValueError('nonmonotonic or missing same-post marker')
                if ps and not h['errors'] and not (ps[0]['mark']+h['seen']-1==last['marks'] and
                    (h['used']<h['seen'] or (ps[-1]['stage'],ps[-1]['at_us'],ps[-1]['mark'])==(last['stage'],last['begin_us'],last['marks']))):raise ValueError('last marker disagrees with existing snapshot')
                if ps and not h['errors'] and last['begin_us']<ps[-1]['at_us']:raise ValueError('latest stage precedes stored marker prefix')
                if ps and h['post']>previous_post and ps[0]['mark']<=previous_mark:raise ValueError('history belongs to an earlier post')
                if ps:previous_post=h['post'];previous_mark=max(previous_mark,ps[-1]['mark'])
            elif h['history_post'] or ps or h['seen'] or h['errors']:raise ValueError('non-running snapshot reused an old history')
            complete=bool(known and ps and not h['errors'] and h['used']==h['seen'] and ps[0]['stage']==1 and
                h['enter_us']<=ps[0]['at_us']<=f['observed_us']<=h['captured_us'])
            intervals=[]
            if known and not h['errors'] and h['enter_us']<=f['observed_us']<=h['captured_us']:
                for i,p in enumerate(ps):
                    if p['at_us']>f['observed_us']:break
                    end=ps[i+1]['at_us'] if i+1<len(ps) else f['observed_us'] if complete else p['at_us']
                    end=min(end,f['observed_us'])
                    if end>p['at_us']:intervals.append(dict(stage=p['stage'],name=HOST_STAGES[p['stage']],begin_us=p['at_us'],end_us=end,elapsed_us=end-p['at_us']))
            span=f['observed_us']-h['enter_us'] if known and f['observed_us']>=h['enter_us'] else None
            covered=sum(i['elapsed_us'] for i in intervals)
            if span is not None and covered>span:raise ValueError('stage intervals exceed observed post span')
            samples.append(dict(slot=h['slot'],post=h['post'],markers_complete=complete,points=ps,seen=h['seen'],truncated=h['seen']>h['used'],marker_error=bool(h['errors']),
                host_entry_to_failure_us=span,covered_us=covered,unobserved_us=span-covered if span is not None else None,intervals=intervals,
                classification='OBSERVED_MARKER_SPANS' if intervals else 'UNKNOWN',pure_cpu=False,root_cause_proven=False))
            if owner_revision==2:samples[-1].update(parent=f['parent'],generation=f['generation'],epoch=f['epoch'],ordinal=f['ordinal'])
        checks['records']=True
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e))
    return dict(version=1,scope='Existing clock samples at call sites on the same Host post; intervals include IRQ/preemption/observer and caller tails, not pure CPU/callee time or causal proof',
        policy=policy,checks=checks,errors=errors,samples=samples,observation_pass=all(checks.values()) and not errors,
        markers_complete=all(s['markers_complete'] for s in samples) if samples else False,exercised=bool(samples),full_acceptance=False,physical_bound_verified=False)


def linked_host_history(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    names=('ws63_native_work_stage','ws63_native_work_snapshot','host_history_mark','host_history_copy','r1_failure_report')
    layout=image_layout(build);selected=selected_functions(layout,assembly,names);code={n:v['instructions'] for n,v in selected.items()}
    checks=dict(marker_reuses_sample=bool(_sites(code[names[0]],'host_history_mark')),
        snapshot_copies_owned_history=bool(_sites(code[names[1]],'host_history_copy')),
        helpers_no_clock=not any(_sites(code[n],c) for n in names[2:4] for c in ('trace_clock','uapi_tcxo_get_us','ws63_native_llcp_task_clock')))
    if not all(checks.values()):raise ValueError('Host history actual ELF calls failed: '+repr(checks))
    return dict(checks=checks,functions=selected,elf_sha256=layout['elf_sha256'],scope='Selected exact call edges; model verifies unchanged existing clock-read counts, no whole CFG/ROM/WCET proof',full_acceptance=False)


if __name__=='__main__':raise SystemExit(main())
