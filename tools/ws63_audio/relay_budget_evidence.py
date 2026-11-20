"""Diagnostic relay interval samples; no scheduler-causality or RF proof.

Imported by the existing build and runtime evidence tools. No device access.
Only exact owner/due/post joins may yield a partition. Event bit1 is shared;
even an ordered partition does not identify the notification that woke a task.
"""
import re
from secure_pcm_evidence import _row
from wake_budget_evidence import _body, _sites, _reachable, rows, r1_failure_observation,logical_tail_sites


def _irq_clock_sites(code,expected=3):
    direct=_sites(code,'uapi_tcxo_get_us')
    if len(direct)==expected:return direct,[]
    # GCC may outline the identical call into one final tail trampoline. It
    # must consist ONLY of that clock tail and have exactly three ra callers;
    # never count arbitrary local jumps as clocks.
    if len(direct)!=1:return direct,[]
    address,op,_=code[-1]
    if address!=direct[0] or op not in ('j','j16','tail') or len(code)<2 or code[-2][1] not in ('j','j16','ret','popret'):
        return direct,[]
    calls=[a for a,op,arg in code if op=='jal' and re.fullmatch(r'ra,'+format(address,'x')+r' <expired\+0x[0-9a-f]+>',arg)]
    if len(calls)!=expected:return direct,[]
    return calls,[dict(target=address,clock=direct[0],callers=calls)]


def linked_submit_drain(assembly,build=None):
    names=('audio_task','audio_ws63_host_flush_submissions','ws63_native_work_submission_drained',
        'ws63_native_work_kick_notified','ws63_native_work_kick')
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        selected=selected_functions(image_layout(build),assembly,names)
        code={n:selected[n]['instructions'] for n in names}
    else:
        selected={};code={n:_body(assembly,n) for n in names}
    edge=lambda a,b:bool(_sites(code[a],b))
    wrapped=edge('ws63_native_work_kick','__wrap_fsm_event_func_external')
    if wrapped:
        if build is not None:
            extra=selected_functions(image_layout(build),assembly,('__wrap_fsm_event_func_external',))
            selected.update(extra);code['__wrap_fsm_event_func_external']=extra['__wrap_fsm_event_func_external']['instructions']
        else:code['__wrap_fsm_event_func_external']=_body(assembly,'__wrap_fsm_event_func_external')
    prohibited=r'<[^>]*(?:alloc|printk|TaskPriSet|timer_start|audio_backend_tx_done|audio_backend_complete)[^>]*>'
    checks=dict(bootstrap_or_timeout_preserved=edge('audio_task','ws63_native_work_kick'),
        notified_loop_uses_checked_gate=edge('audio_task','ws63_native_work_kick_notified'),
        normal_flush_still_uses_session_core=edge('audio_ws63_host_flush_submissions','audio_ws63_host_poll'),
        empty_check_ack_uses_work_owner=edge('audio_ws63_host_flush_submissions','ws63_native_work_submission_drained'),
        notified_uses_original_reservation=edge('ws63_native_work_kick_notified','ws63_native_work_kick'),
        original_task_enqueue_preserved=edge('ws63_native_work_kick','fsm_event_func_external') or
            wrapped and edge('__wrap_fsm_event_func_external','fsm_event_func_external'),
        drain_and_gate_no_indirect_resource_timer_or_priority_calls=not any(o=='jalr' or re.search(prohibited,v)
            for n in ('ws63_native_work_submission_drained','ws63_native_work_kick_notified') for _,o,v in code[n]))
    if not all(checks.values()):raise ValueError('submission drain selected-call witness failed: '+repr(checks))
    return dict(scope='selected actual ELF function call edges when build supplied; not whole CFG/IRQ exclusion, queue safety, WCET or PCM acceptance',
        actual_elf_bounds=build is not None,enqueue_via_wrapper=wrapped,checks=checks,selected=selected,full_acceptance=False)


def submit_drain_observation(data):
    fields='version checks cleared preserved empty_wakes rejected source_mask saturated irq'
    r=_row(data,'WORK_SUBMIT_DRAIN',fields,'PCM')
    valid=bool(r and r['version']==1 and r.get('scope')=='work-lifetime-wake-reasons-not-resources' and
        all(0<=r[k]<2**32 for k in fields.split()) and r['irq']==0 and r['source_mask']<32 and
        r['cleared']<=r['checks'] and r['preserved']<=r['checks'] and r['saturated'] in (0,1) and r['rejected']==0)
    return dict(scope='Work-lifetime notification reasons consumed after public queue emptiness; NOT credits, buffer retirement, saved CPU or timing acceptance',
        record=r,observation_pass=bool(valid and not r['saturated']),exercised=bool(valid and r['cleared'] and r['empty_wakes']),full_acceptance=False)


def linked_relay_budget(assembly,kernel_context=False,response_priority=False):
    body=lambda name:_body(assembly,name)
    irq=body('expired');wait=body('ws63_native_work_wait')
    expected=5 if kernel_context else 3
    clock,outlines=_irq_clock_sites(irq,expected);notify=_sites(irq,'ws63_native_work_notify_deadline')
    wc=_sites(wait,'relay_clock');read=_sites(wait,'LOS_EventRead')
    paths=[(a,read[0],b) for a in wc for b in wc if len(read)==1 and a!=b and
        _reachable(wait,a,read[0],{b}) and _reachable(wait,read[0],b,{a})]
    active=('expired','relay_clock','ws63_native_work_wait','ws63_native_work_snapshot','ws63_native_work_relay_read')
    checks=dict(
        notify_clock_bracket=len(clock)==expected and len(notify)==1 and clock[0]<clock[-2]<notify[0]<clock[-1],
        direct_interrupted_task_getters=len(_sites(irq,'LOS_CurTaskIDGet'))==len(_sites(irq,'LOS_TaskPriGet'))==1,
        actual_wait_bracket=len(wc)==2 and len(paths)==1,
        wait_clock_is_read_only=len(_sites(body('relay_clock'),'uapi_tcxo_get_us'))==1,
        snapshot_reads_actual_priorities=len(_sites(body('ws63_native_work_snapshot'),'LOS_TaskPriGet'))==2,
        initial_priority_reads=all(len(_sites(body(n),'LOS_TaskPriGet'))==(2 if response_priority else 1) for n in ('execute','ws63_native_work_configure')),
        quiet_report_reads_owner=bool(_sites(body('r1_failure_report'),'ws63_native_work_relay_read')),
        no_setter_alloc_or_logging=all(not any(op=='jalr' or re.search(
            r'<[^>]*(?:TaskPriSet|set_priority|alloc|printk|fsm_event)[^>]*>',arg)
            for _,op,arg in body(n)) for n in active))
    if kernel_context:
        capture=_sites(irq,'ws63_kernel_context_read')
        checks['explicit_kernel_capture_bracket']=len(clock)==5 and len(capture)==1 and clock[1]<capture[0]<clock[2]
    if not all(checks.values()):raise ValueError('relay link witness failed: '+repr(checks))
    return dict(scope='selected linked call sites, not all CFG/ROM paths or overhead bounds',
        checks=checks,wait_paths=paths,notify_sites=notify,irq_clocks=clock,irq_clock_outlines=outlines,full_acceptance=False)


def due_service_bodies(assembly,build=None,after_source=False,need_endpoint=True):
    """Follow the actual called common worker, keeping old direct images.

    Production selects exact ELF FUNC ranges/addresses; headings-only reading
    is retained solely for synthetic fixtures and old offline tests.
    """
    names=('audio_pcm_endpoint_service_due','ws63_audio_control_poll')
    if need_endpoint:names+=('pcm_endpoint_poll_owned',)
    if after_source:names+=('audio_pcm_endpoint_service_after_source',)
    selected=None
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        layout=image_layout(build)
        helpers=[f['name'] for f in layout['functions'] if f['name'].startswith('endpoint_due_pass')]
        selected=selected_functions(layout,assembly,(*names,*helpers))
        bodies={n:v['instructions'] for n,v in selected.items()}
    else:
        helpers=re.findall(r'^[0-9a-f]+ <(endpoint_due_pass[^>]*)>:',assembly,re.M)
        bodies={n:_body(assembly,n) for n in (*names,*helpers)}
    # Real returns may precede a trailing inline data/format region.
    if selected is None:
        for n,body in bodies.items():
            bodies[n]=[i for i in body if _reachable(body,body[0][0],i[0],set())] if body else []
    wrapper=bodies['audio_pcm_endpoint_service_due']
    called=[h for h in helpers if _sites(wrapper,h)]
    if len(called)>1:raise ValueError('ambiguous actual due worker')
    helper=called[0] if called else None
    if selected and helper:
        target=selected[helper]['address']
        for _,op,arg in wrapper:
            if op in ('jal','jal16','j','j16','call','tail') and re.search('<'+re.escape(helper)+'>$',arg):
                m=re.search(r'(?:^|,)([0-9a-f]+) <',arg)
                if not m or int(m[1],16)!=target:raise ValueError('due worker address mismatch')
    return bodies,helper,selected


def linked_due_service(assembly,stage='tail',priority=False,build=None,after_source=False):
    if stage not in ('tail','entry'):raise ValueError('explicit due service stage required')
    if type(priority) is not bool or priority and stage!='entry':raise ValueError('held priority requires entry')
    if type(after_source) is not bool or after_source and not priority:raise ValueError('after-source requires held priority')
    bodies,helper,selected=due_service_bodies(assembly,build,after_source,stage=='entry')
    wrapper=bodies['audio_pcm_endpoint_service_due'];control=bodies['ws63_audio_control_poll']
    tail=bodies[helper] if helper else wrapper
    flush=_sites(control,'audio_ws63_host_flush_submissions');service=_sites(control,'audio_pcm_endpoint_service_due')
    channel=_sites(tail,'audio_service_session_channel_poll_due' if priority else 'audio_service_session_channel_poll');host=_sites(tail,'audio_ws63_host_poll');arm=_sites(tail,'arm_stream_deadline')
    forbidden=lambda body:any(op=='jalr' or re.search(r'<[^>]*(?:printk|alloc|source_pcm_frame|audio_submit|pcm_endpoint_poll_owned|audio_pcm_endpoint_poll>)[^>]*>',arg)
        for _,op,arg in body)
    checks=dict(actual_due_query=bool(_sites(tail,'audio_ws63_host_next_receive')),
        no_source_retry_or_print=not forbidden(tail) and not forbidden(wrapper))
    if stage=='tail':checks.update(
        after_actual_tx_dispatch=len(flush)==len(service)==1 and _reachable(control,flush[0],service[0],set()),
        normal_channel_then_core_then_rearm=len(channel)==len(host)==len(arm)==1 and
            _reachable(tail,channel[0],host[0],set(arm)) and _reachable(tail,host[0],arm[0],set(channel)))
    else:
        polls=[_sites(control,name) for name in ('ws63_native_ssap_poll','ws63_native_llcp_poll')]
        optional=_sites(control,'ws63_native_iob_poll')
        # The standalone IOB_ESTABLISH driver is not compiled into the formal
        # service-channel candidate. Check its controller call only if present;
        # normal private-channel safety/polling remains mandatory below.
        valid=bool(len(service)==1 and all(len(p)==1 for p in polls) and len(optional)<=1)
        if optional:polls.append(optional)
        checks.update(entry_before_bulk_polls=valid and _reachable(control,control[0][0],service[0],{p[0] for p in polls}) and
            all(_reachable(control,service[0],p[0],set()) and not _reachable(control,p[0],service[0],set()) for p in polls),
            normal_channel_then_core=len(channel)==len(host)==1 and _reachable(tail,channel[0],host[0],set()),
            entry_does_not_rearm_source=len(arm)==0 and not _sites(wrapper,'arm_stream_deadline'),
            regular_endpoint_still_owns_rearm=bool(_sites(bodies['pcm_endpoint_poll_owned'],'arm_stream_deadline')))
    after_calls=_sites(control,'audio_pcm_endpoint_service_after_source')
    if not after_source and after_calls:raise ValueError('undeclared after-source pass')
    after_checks=None
    if after_source:
        after=bodies['audio_pcm_endpoint_service_after_source']
        source=_sites(control,'audio_pcm_endpoint_poll')
        common=_sites(after,helper) if helper else []
        if selected and helper:
            for _,op,arg in after:
                if op in ('jal','jal16','j','j16','call','tail') and re.search('<'+re.escape(helper)+'>$',arg):
                    m=re.search(r'(?:^|,)([0-9a-f]+) <',arg)
                    if not m or int(m[1],16)!=selected[helper]['address']:raise ValueError('after-source worker address mismatch')
        after_checks=dict(same_actual_common_worker=bool(helper and len(_sites(wrapper,helper))==len(common)==1),
            after_source_and_actual_flush=len(source)==len(flush)==len(after_calls)==1 and
                _reachable(control,source[0],flush[0],set(after_calls)) and
                _reachable(control,flush[0],after_calls[0],set(source)),
            no_source_retry_or_print=not forbidden(after),
            refresh_absolute_wake=bool(_sites(after,'arm_stream_deadline')),
            stopped_state_can_cancel=bool(_sites(after,'ws63_native_deadline_cancel')))
        if not all(after_checks.values()):raise ValueError('after-source link witness failed: '+repr(after_checks))
    if not all(checks.values()):raise ValueError('due service link witness failed: '+repr(checks))
    result=dict(scope='one linked normal channel/core '+stage+', not all paths or certified timing',checks=checks,full_acceptance=False)
    if stage=='entry':result['stage']='entry'
    if stage=='entry':result['controller_iob_poll_sites']=optional
    if helper:result['common_worker']=dict(name=helper,entry_sites=_sites(wrapper,helper),selected=selected)
    if after_source:result['after_source']=dict(checks=after_checks,sites=after_calls,full_acceptance=False)
    if priority:result['priority']=linked_due_priority(assembly,build)
    return result


def linked_due_priority(assembly,build=None):
    names=('audio_service_session_channel_poll_due','ws63_service_channel_poll_due','due_owned',
        'ws63_native_channel_poll_control','ws63_native_iob_poll_budget')
    selected=None
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        layout=image_layout(build)
        extra=[f['name'] for f in layout['functions'] if f['name'].startswith('ws63_native_channel_work')]
        selected=selected_functions(layout,assembly,(*names,*extra))
        body={name:v['instructions'] for name,v in selected.items()}
    else:body={name:_body(assembly,name) for name in names}
    edge=lambda a,b:bool(_sites(body[a],b))
    native=[body['ws63_native_channel_poll_control']]+[v for n,v in body.items() if n.startswith('ws63_native_channel_work')]
    zero=[]
    for code in native:
        calls=set(_sites(code,'ws63_native_iob_poll_budget'))
        zero += [a for i,(a,_,_) in enumerate(code) if a in calls and i and code[i-1][1:] == ('li','a0,0')]
    owned=body['due_owned']
    checks=dict(session_uses_owning_service=edge('audio_service_session_channel_poll_due','ws63_service_channel_poll_due'),
        owner_guarded_worker=edge('ws63_service_channel_poll_due','due_owned'),
        same_native_lifecycle=edge('due_owned','ws63_native_channel_poll_control'),
        zero_queue_drain_argument=len(zero)==1,
        current_terminal_check=edge('due_owned','ws63_native_iob_terminal'),
        current_security_check=edge('due_owned','ws63_native_iob_secure'),
        current_radio_check=edge('due_owned','radio_poll'),
        parent_checked_twice=len(logical_tail_sites(owned,'ws63_native_llcp_parent_alive')[0])==2,
        same_real_clock_deadline_delivery=edge('due_owned','audio_periodic_poll_timed'),
        no_new_rx_tx_source_or_print=not any(re.search(r'<[^>]*(?:tx_completions|ws63_native_iob_poll>|printk|alloc|source_pcm_frame|audio_submit)[^>]*>',v)
            for _,_,v in owned),
        regular_channel_poll_remains=bool(_sites(_body(assembly,'ws63_audio_control_poll'),'audio_service_session_channel_poll')))
    if not all(checks.values()):raise ValueError('held RX priority call witness failed: '+repr(checks))
    return dict(scope='selected ELF FUNC/call/zero-budget witnesses; C models cover branch/ownership, not whole CFG/ROM/WCET',
        checks=checks,selected=selected,zero_budget_sites=zero,full_acceptance=False)


def linked_channel_due(assembly,build=None):
    names=('work','channel_due_checkpoint')
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        selected=selected_functions(image_layout(build),assembly,names)
        body={n:v['instructions'] for n,v in selected.items()}
    else:selected=None;body={n:_body(assembly,n) for n in names}
    work=body['work'];checkpoints,outlines=logical_tail_sites(work,'channel_due_checkpoint')
    batch=_sites(work,'ws63_native_channel_poll');tx=_sites(work,'tx_completions')
    ordered=bool(len(checkpoints)==2 and len(batch)==len(tx)==1 and
        _reachable(work,checkpoints[0],batch[0],set(checkpoints[1:])) and
        _reachable(work,batch[0],checkpoints[1],set(tx)) and
        _reachable(work,checkpoints[1],tx[0],set(batch)) and
        not _reachable(work,work[0][0],batch[0],{checkpoints[0]}) and
        not _reachable(work,batch[0],tx[0],{checkpoints[1]}))
    owned=body['channel_due_checkpoint']
    checks=dict(checkpoints_bracket_normal_batch_before_tx=ordered,
        same_guarded_worker=bool(_sites(owned,'due_owned')),
        callback_stop_fence=bool(_sites(owned,'receive_admission')),
        no_indirect_tx_drain_source_or_print=not any(o=='jalr' or re.search(
            r'<[^>]*(?:tx_completions|ws63_native_tx_|ws63_native_iob_poll|alloc|printk|audio_submit|source_pcm)[^>]*>',v)
            for _,o,v in owned))
    if not all(checks.values()):raise ValueError('channel checkpoint call/CFG witness failed: '+repr(checks))
    return dict(scope='selected ELF function/call/CFG witnesses only; guards covered by held-RX audit and models, not WCET/ROM/hardware acceptance',
        checks=checks,selected=selected,checkpoint_sites=checkpoints,local_tail_outlines=outlines,
        batch_sites=batch,tx_sites=tx,full_acceptance=False)


def channel_due_observation(data,parent,stream):
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,stream)):raise ValueError('explicit parent/stream required')
    found=rows(data,'CHANNEL_DUE_SCOPE','version stage parent generation checks runs deferred delivered late incomplete errors max_us irq')
    valid=bool(len(found)==2 and sorted(r['stage'] for r in found)==[0,1])
    for r in found:
        valid &= bool(r['version']==1 and r['parent']==parent and r['generation']==stream and r['irq']==r['errors']==0 and
            all(0<=r[k]<2**32 for k in ('checks','runs','deferred','delivered','late','incomplete')) and
            r['checks']==r['runs']+r['deferred'] and 0<r['checks'] and
            r['delivered']+r['late']+r['incomplete']<=12*r['runs'] and 0<=r['max_us']<2**64)
    return dict(scope='two separate Host-owned held-RX checkpoint counters; not RF outcome, saved latency or future response bound',
        observation_pass=bool(valid),records=found,exercised=bool(valid and any(r['runs'] for r in found)),full_acceptance=False)


def linked_source_priority(assembly,build=None,*,post_flush=False,prepared=False):
    """Selected real call/order witnesses; not whole-CFG dataflow or WCET."""
    names=('ws63_audio_control_poll','pcm_priority_pass','audio_pcm_endpoint_poll_priority',
        'audio_pcm_endpoint_poll','audio_ws63_host_flush_submissions')
    if type(post_flush) is not bool or type(prepared) is not bool:raise ValueError('typed post-flush/entry selections required')
    if prepared:names+=('pcm_prepared_source_entry',)
    if post_flush:names+=('audio_pcm_endpoint_rearm_after_flush','arm_stream_deadline')
    selected=None
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        selected=selected_functions(image_layout(build),assembly,names)
        bodies={k:v['instructions'] for k,v in selected.items()}
    else:bodies={n:_body(assembly,n) for n in names}
    c=bodies['ws63_audio_control_poll'];p=bodies['pcm_priority_pass']
    early=_sites(c,'pcm_prepared_source_entry' if prepared else 'pcm_priority_pass');ssap=_sites(c,'ws63_native_ssap_poll')
    bracket=[_sites(p,n) for n in ('ws63_native_work_flush_begin','audio_ws63_host_flush_submissions','ws63_native_work_flush_end')]
    checks=dict(one_priority_entry=len(early)==1,
        priority_before_bulk=bool(len(early)==len(ssap)==1 and _reachable(c,c[0][0],early[0],set(ssap)) and
            _reachable(c,early[0],ssap[0],set()) and not _reachable(c,ssap[0],early[0],set())),
        existing_endpoint_poll=bool(_sites(bodies['audio_pcm_endpoint_poll_priority'],'audio_pcm_endpoint_poll')),
        original_tail_remains=bool(_sites(c,'audio_pcm_endpoint_poll') and _sites(c,'audio_ws63_host_flush_submissions')),
        priority_uses_due_owner=bool(_sites(p,'audio_pcm_endpoint_poll_priority')),
        same_guarded_flush=bool(all(len(x)==1 for x in bracket) and bracket[0][0]<bracket[1][0]<bracket[2][0]),
        flush_security_and_TX_retained=all(_sites(bodies['audio_ws63_host_flush_submissions'],n) for n in
            ('audio_session_backend_poll','audio_backend_poll_tx','audio_service_session_pre_tx_ingress','audio_service_session_body_task_service')),
        no_new_direct_native_or_log=not any(re.search(r'<[^>]*(?:printk|alloc|native_tx_submit|fsm_event|free)[^>]*>',arg)
            for _,_,arg in p))
    if prepared:checks['prepared_entry_keeps_priority']=bool(_sites(bodies['pcm_prepared_source_entry'],'pcm_priority_pass'))
    if post_flush:
        rearm=_sites(p,'audio_pcm_endpoint_rearm_after_flush')
        tail_rearm=_sites(c,'audio_pcm_endpoint_rearm_after_flush')
        tail_flush=_sites(c,'audio_ws63_host_flush_submissions')
        checks.update(post_flush_priority_order=bool(len(rearm)==1 and len(bracket[2])==1 and bracket[2][0]<rearm[0]),
            post_flush_tail_order=bool(len(tail_rearm)==len(tail_flush)==1 and tail_flush[0]<tail_rearm[0]),
            same_absolute_selector=bool(_sites(bodies['audio_pcm_endpoint_rearm_after_flush'],'arm_stream_deadline') and
                _sites(bodies['arm_stream_deadline'],'audio_ws63_host_next_receive') and
                _sites(bodies['arm_stream_deadline'],'audio_backend_next_playout') and
                _sites(bodies['arm_stream_deadline'],'ws63_native_deadline_at')))
    if not all(checks.values()):raise ValueError('source priority link witnesses failed: '+repr(checks))
    return dict(scope=linked_source_priority.__doc__,checks=checks,selected=selected,
        once_per_Host_dataflow_proven=False,hardware_execution=False,full_acceptance=False)


def linked_body_task_service(assembly,build=None,*,control_service=False,control_revision=1,held_first=False,prepared=False):
    if type(control_service) is not bool:raise ValueError('typed BODY control-service selection required')
    if type(control_revision) is not int or control_revision not in (1,2):raise ValueError('typed BODY control revision required')
    if type(held_first) is not bool or held_first and (control_service or build is None):
        raise ValueError('explicit held-first requires actual ELF and excludes control checkpoints')
    names=('ws63_audio_control_poll','audio_service_session_body_task_service','ws63_service_channel_body_task_service',
        'ws63_service_channel_poll_rx_entry','ws63_native_iob_poll_budget','ws63_service_channel_poll_due','due_owned',
        'audio_backend_poll_rx','rx_poll','audio_ws63_host_flush_submissions')
    if type(prepared) is not bool or prepared and (control_service or held_first or build is None):raise ValueError('prepared entry requires its isolated actual ELF')
    if prepared:names+=('pcm_prepared_source_entry',)
    if control_service and control_revision==2:names+=('body_control_ready',)
    if held_first:names+=('body_dispatch_owned',)
    selected=None
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        from stack_audit import instructions
        layout=image_layout(build);selected=selected_functions(layout,assembly,names);code=instructions(assembly);bridges=[]
        for f in layout['functions']:
            if f['name']!='received':continue
            b=[i for i in code if f['address']<=i[0]<f['address']+f['size']]
            if _sites(b,'audio_backend_receive'):bridges.append(dict(**f,instructions=b))
        if len(bridges)!=1:raise ValueError('one actual BODY service receive bridge required')
        selected['bridge_received']=bridges[0];bodies={n:f['instructions'] for n,f in selected.items()}
    else:bodies={n:_body(assembly,n) for n in (*names,'bridge_received')}
    h=bodies['ws63_service_channel_body_task_service'];core=bodies['audio_backend_poll_rx'];due=bodies['due_owned']
    ing=_sites(h,'ws63_service_channel_poll_rx_entry');held=_sites(h,'ws63_service_channel_poll_due');app=_sites(h,'audio_backend_poll_rx')
    ordered=bool(h and len(ing)==len(held)==len(app)==1 and
        _reachable(h,ing[0],held[0],set()) and _reachable(h,held[0],app[0],set()) and
        not _reachable(h,h[0][0],app[0],set(held if control_service else ing+held)))
    edge=lambda a,b:bool(_sites(bodies[a],b))
    checks=dict(entry_and_post_TX_use_same_service=edge('pcm_prepared_source_entry' if prepared else 'ws63_audio_control_poll','audio_service_session_body_task_service') and
            edge('audio_ws63_host_flush_submissions','audio_service_session_body_task_service'),
        exact_channel_owner=edge('audio_service_session_body_task_service','ws63_service_channel_body_task_service'),
        ingress_then_guarded_due_then_public_RX=ordered,
        existing_FIFO_and_due_workers=edge('ws63_service_channel_poll_rx_entry','ws63_native_iob_poll_budget') and
            edge('ws63_service_channel_poll_due','due_owned'),
        original_due_guards=all(_sites(due,n) for n in ('receive_admission','ws63_native_channel_poll_control',
            'ws63_native_iob_terminal','ws63_native_iob_secure','radio_poll','audio_periodic_poll_timed')),
        receive_bridge_only_admits=bool(_sites(bodies['bridge_received'],'audio_backend_receive')) and
            not _sites(bodies['bridge_received'],'session_rx_task_dispatch'),
        same_public_worker=edge('audio_backend_poll_rx','rx_poll'),
        callback_STOP_fence=bool(_sites(h,'receive_admission')),
        normal_control_public_poll_retained=all(edge('ws63_audio_control_poll',n) for n in
            ('ws63_native_ssap_poll','ws63_native_llcp_poll','audio_service_session_channel_poll','audio_ws63_host_poll')),
        no_new_queue_source_or_log=not any(re.search(r'<[^>]*(?:alloc|printk|transmit|audio_submit|source_pcm|fsm_event|free)[^>]*>',arg) for _,_,arg in h),
        core_RX_only=not any(re.search(r'<[^>]*(?:tx_poll|sink_poll|control_poll|radio_poll|transmit|notify|alloc|printk)[^>]*>',arg) for _,_,arg in core))
    held_proof=None
    if held_first:
        from body_due_first_evidence import linked as held_linked
        held_proof=held_linked(assembly,build)
        del checks['ingress_then_guarded_due_then_public_RX']
        checks['held_then_ingress_then_same_dispatch']=all(held_proof['checks'].values())
        checks['callback_STOP_fence']=edge('body_dispatch_owned','receive_admission')
        checks['no_new_queue_source_or_log'] &= not any(re.search(r'<[^>]*(?:alloc|printk|transmit|audio_submit|source_pcm|fsm_event|free)[^>]*>',arg) for _,_,arg in bodies['body_dispatch_owned'])
    if control_service:
        root=bodies['ws63_audio_control_poll'];points,service_thunks=logical_tail_sites(root,'audio_service_session_body_task_service')
        llcp=_sites(root,'ws63_native_llcp_poll');prop=_sites(root,'audio_service_properties_connections_poll')
        auth,auth_thunks=logical_tail_sites(root,'ws63_parent_auth_poll');channel=_sites(root,'audio_service_session_channel_poll')
        checks['three_root_service_sites']=len(points)==3
        checks['LLCP_checkpoint_before_properties']=bool(len(llcp)==len(prop)==1 and any(
            _reachable(root,llcp[0],p,set(prop)) and _reachable(root,p,prop[0],set(llcp)) for p in points))
        # Startup/auth states share the same GCC auth tail. Only the one
        # invocation reaching this streaming checkpoint before channel work
        # qualifies; other callsites must not be counted as extra checkpoints.
        auth_paths=[(a,p) for a in auth for p in points if len(channel)==1 and
            _reachable(root,a,p,set(channel)|(set(auth)-{a})) and _reachable(root,p,channel[0],set(auth))]
        checks['auth_checkpoint_before_channel']=len(auth_paths)==1
        if control_revision==2:
            ready=bodies['body_control_ready'];peek=_sites(h,'body_control_ready')
            checks['readiness_before_original_full_guard']=bool(len(peek)==1 and len(held)==1 and
                _reachable(h,peek[0],held[0],set(app)))
            checks['readiness_queries_existing_axis']=bool(_sites(ready,'audio_periodic_next_delivery') and _sites(ready,'uapi_tcxo_get_us'))
            checks['readiness_is_not_a_callback_or_health_permit']=not any(op=='jalr' or re.search(
                r'<[^>]*(?:ws63_native_|receive_admission|audio_backend_|audio_poll|transmit|audio_submit|printk|alloc|free|notify|timer)[^>]*>',arg)
                for _,op,arg in ready)
    if not all(checks.values()):raise ValueError('BODY task-service ELF witnesses failed: '+repr(checks))
    return dict(version=4 if held_first else 1+control_revision if control_service else 1,checks=checks,selected=selected,
        held_first_proof=held_proof,
        control_sites=points if control_service else [],
        control_tail_thunks=service_thunks+auth_thunks if control_service else [],
        auth_checkpoint_paths=auth_paths if control_service else [],
        scope='selected actual ELF edges/local CFG only; constant boundary selection/no-ingress semantics covered by actual C models, not all dataflow/CFG/IRQ/WCET or hardware quality',full_acceptance=False)


def linked_rx_task_dispatch(assembly,build=None,body_task_service=False,*,control_service=False,control_revision=1,held_first=False,prepared=False):
    if type(body_task_service) is not bool:raise ValueError('typed BODY task selection required')
    if type(control_service) is not bool or control_service and not body_task_service:raise ValueError('typed BODY control service requires BODY task selection')
    if type(control_revision) is not int or control_revision not in (1,2):raise ValueError('typed BODY control revision required')
    if type(held_first) is not bool or held_first and not body_task_service:raise ValueError('typed held-first BODY selection required')
    if body_task_service:return linked_body_task_service(assembly,build,control_service=control_service,control_revision=control_revision,held_first=held_first,prepared=prepared)
    names=('session_rx_task_dispatch','audio_backend_poll_rx','rx_poll','audio_session_backend_poll')
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        layout=image_layout(build);selected=selected_functions(layout,assembly,names)
        # Endpoint and service bridge both have a static `received`. Select
        # the exact ELF FUNC calling the new helper, never the other spelling
        # or a data heading outside a real function boundary.
        from stack_audit import instructions
        code=instructions(assembly);matches=[]
        for f in layout['functions']:
            if f['name']!='received':continue
            body=[i for i in code if f['address']<=i[0]<f['address']+f['size']]
            if _sites(body,'session_rx_task_dispatch'):matches.append(dict(**f,instructions=body))
        if len(matches)!=1:raise ValueError('one actual RX bridge caller required')
        selected['bridge_received']=matches[0]
        bodies={n:v['instructions'] for n,v in selected.items()}
    else:selected=None;bodies={n:_body(assembly,n) for n in (*names,'bridge_received')}
    bridge=bodies['bridge_received'];gate=bodies['session_rx_task_dispatch'];core=bodies['audio_backend_poll_rx']
    admitted=_sites(bridge,'audio_backend_receive');dispatch=_sites(bridge,'session_rx_task_dispatch')
    parent=_sites(gate,'audio_session_backend_poll');public=_sites(gate,'audio_backend_poll_rx')
    checks=dict(bridge_admits_before_task_dispatch=bool(len(admitted)==len(dispatch)==1 and
            _reachable(bridge,admitted[0],dispatch[0],set()) and not _reachable(bridge,bridge[0][0],dispatch[0],set(admitted))),
        exact_task_identity_getters=bool(_sites(gate,'osal_in_interrupt') and _sites(gate,'osal_get_current_tid')),
        same_session_gate_before_public_rx=bool(len(parent)==len(public)==1 and
            _reachable(gate,parent[0],public[0],set()) and not _reachable(gate,gate[0][0],public[0],set(parent))),
        same_core_rx_worker=bool(_sites(core,'rx_poll')),
        no_tx_control_sink_or_source_entry=not any(re.search(
            r'<[^>]*(?:tx_poll|sink_poll|playout_poll|control_poll|radio_poll|transmit|notify|source_pcm|alloc|printk)[^>]*>',arg)
            for _,_,arg in core))
    if not all(checks.values()):raise ValueError('task RX dispatch selected call/CFG witness failed: '+repr(checks))
    return dict(scope='exact bridge ELF FUNC and selected call/CFG witnesses; C models cover steady/control guards. Backend locks/clocks and app callback are indirect, not WCET/full CFG/ROM proof',
        checks=checks,selected=selected,full_acceptance=False)


def rx_task_dispatch_observation(data,parent,stream):
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,stream)):raise ValueError('explicit parent/stream required')
    fields='version parent generation first_generation last_generation calls runs delivered busy state stale context errors max_us irq'
    r=_row(data,'RX_TASK_DISPATCH',fields,'PCM');formal=_row(data,'RX_PUBLIC','delivered','PCM')
    counts=('calls','runs','delivered','busy','state','stale','context','errors','max_us')
    valid=bool(r and formal and r['version']==1 and r['parent']==parent and r['generation']==stream and
        r.get('scope')=='core-lifetime-task-owned-rx-only' and r['irq']==r['stale']==r['context']==r['errors']==0 and
        all(0<=r[k]<2**64 for k in counts) and
        r['calls']==sum(r[k] for k in ('runs','busy','state','stale','context','errors')) and
        r['delivered']<=12*r['runs'] and r['delivered']<=formal['delivered'] and
        (0<r['first_generation']<=r['last_generation']==stream if r['runs'] else
            r['first_generation']==r['last_generation']==r['delivered']==r['max_us']==0))
    return dict(scope='core-lifetime owner-task dispatch counts/max; admitted RX subset, not all ingress, radio result, saved time or calibrated E2E',
        record=r,formal=formal,observation_pass=valid,exercised=bool(valid and r['delivered']),full_acceptance=False)


def linked_channel_edge(assembly,target,build=None):
    """Keep the original secure start witness through ONE shared lifecycle.

    A helper merely existing in the image is insufficient: both actual call
    edges must be present. Production uses ELF FUNC bounds, fixtures headings.
    """
    entry='ws63_native_channel_poll'
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        layout=image_layout(build)
        helpers=[f['name'] for f in layout['functions'] if f['name'].startswith('ws63_native_channel_work')]
        selected=selected_functions(layout,assembly,(entry,*helpers))
        bodies={n:v['instructions'] for n,v in selected.items()}
    else:
        helpers=re.findall(r'^[0-9a-f]+ <(ws63_native_channel_work[^>]*)>:',assembly,re.M)
        bodies={n:_body(assembly,n) for n in (entry,*helpers)}
    direct=_sites(bodies[entry],target)
    paths=[dict(helper=h,entry_sites=_sites(bodies[entry],h),start_sites=_sites(bodies[h],target))
        for h in helpers if _sites(bodies[entry],h) and _sites(bodies[h],target)]
    return dict(pass_=bool(direct or paths),direct_sites=direct,shared_paths=paths,
        scope='selected direct or one shared-body call chain, not complete start/lifecycle proof')


def linked_channel_owned_start(assembly,build=None,workspace=False):
    return linked_channel_edge(assembly,'ws63_native_iob_start_into' if workspace else 'ws63_native_iob_start_owned',build)


def due_priority_observation(data,parent,stream,due,after=None,before=None):
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,stream)):raise ValueError('explicit parent/stream required')
    r=_row(data,'DUE_PRIORITY_SCOPE','version parent generation checks runs deferred delivered late incomplete errors irq','PCM')
    counts_valid=all(isinstance(v,dict) and all(type(v.get(k)) is int and 0<=v[k]<2**32 for k in ('runs','busy'))
        for v in ([due]+([after] if after is not None else [])+([before] if before is not None else [])))
    valid=bool(counts_valid and r and r['version']==1 and r['parent']==parent and r['generation']==stream and
        r['irq']==r['errors']==0 and r['checks']==r['runs']+r['deferred'] and
        0<r['checks']<2**32 and all(0<=r[k]<2**32 for k in ('runs','deferred','delivered','late','incomplete')) and
        r['delivered']+r['late']+r['incomplete']<=12*r['runs'] and
        due and r['checks']==due['runs']+(after['runs'] if after else 0)+(before['runs'] if before else 0) and
        r['deferred']==due['busy']+(after['busy'] if after else 0)+(before['busy'] if before else 0))
    return dict(scope='actual held-RX priority calls and unchanged-deadline results; not PCM quality or future response bound',
        observation_pass=valid,record=r,exercised=bool(valid and r['runs']>0),full_acceptance=False)


def due_service_observation(data,stream,stage='tail'):
    if type(stream) is not int or not 0<stream<2**32:raise ValueError('explicit due service owner required')
    if stage not in ('tail','entry'):raise ValueError('explicit due service stage required')
    row=_row(data,'DUE_SERVICE','generation checks runs busy errors max_us irq','PCM')
    valid=bool(row and row['generation']==stream and row['irq']==row['errors']==0 and
        0<=row['busy']<=row['runs']<=row['checks']<2**32 and 0<=row['max_us']<2**64 and
        (row['max_us']>0 if row['runs'] else row['max_us']==0) and
        (row.get('stage',0)==0 if stage=='tail' else type(row.get('stage')) is int and row['stage']==1))
    return dict(scope='bounded due-pass counters, not PCM quality or future budget proof',
        observation_pass=valid,record=row,exercised=bool(valid and row['runs']>0),full_acceptance=False)


def due_after_source_observation(data,stream):
    if type(stream) is not int or not 0<stream<2**32:raise ValueError('explicit after-source owner required')
    r=_row(data,'DUE_AFTER_SOURCE','version generation calls checks runs busy errors max_us total_max_us rearms cancels alignment_waits irq','PCM')
    counters=('calls','checks','runs','busy','errors','rearms','cancels','alignment_waits')
    valid=bool(r and r['version']==1 and r['generation']==stream and r['irq']==r['errors']==0 and
        all(type(r[k]) is int and 0<=r[k]<2**32 for k in counters) and
        r['busy']<=r['runs']<=r['checks']<=r['calls'] and
        r['rearms']+r['alignment_waits']+r['cancels']<=r['calls'] and
        r['rearms']+r['alignment_waits']<=r['runs'] and 0<=r['max_us']<=r['total_max_us']<2**64 and
        (r['max_us']>0 if r['runs'] else r['max_us']==0) and
        (r['total_max_us']>0 if r['calls'] else r['total_max_us']==0))
    return dict(scope='separate after-source due attempts/rearm/cancel counters; no PCM quality or future response bound',
        observation_pass=valid,record=r,exercised=bool(valid and r['runs']>0),full_acceptance=False)


def due_before_source_observation(data,stream):
    if type(stream) is not int or not 0<stream<2**32:raise ValueError('explicit before-source owner required')
    r=_row(data,'DUE_BEFORE_SOURCE','version generation checks runs busy errors max_us irq','PCM')
    valid=bool(r and r['version']==1 and r['generation']==stream and r['irq']==r['errors']==0 and
        0<=r['busy']<=r['runs']<=r['checks']<2**32 and 0<=r['max_us']<2**64 and
        (r['max_us']>0 if r['runs'] else r['max_us']==0))
    return dict(scope='separate single before-source pass counters; not successful SDUs or a future response bound',
        observation_pass=valid,record=r,exercised=bool(valid and r['runs']),full_acceptance=False)


def linked_before_source(assembly,build=None):
    bodies,helper,selected=due_service_bodies(assembly,build,after_source=True,need_endpoint=False)
    name='audio_pcm_endpoint_service_before_source'
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        bodies[name]=selected_functions(image_layout(build),assembly,(name,))[name]['instructions']
    else:bodies[name]=_body(assembly,name)
    c=bodies['ws63_audio_control_poll'];host=_sites(c,'audio_ws63_host_poll');middle=_sites(c,name);source=_sites(c,'audio_pcm_endpoint_poll')
    ordered=bool(len(host)==len(middle)==len(source)==1 and
        _reachable(c,host[0],middle[0],set(source)) and _reachable(c,middle[0],source[0],set(host)) and
        not _reachable(c,host[0],source[0],set(middle)))
    checks=dict(actual_middle_dominates_producer=ordered,
        same_guarded_worker=bool(helper and _sites(bodies[name],helper)),
        no_extra_source_timer_or_print=not any(o=='jalr' or re.search(r'<[^>]*(?:native_deadline|source_pcm|audio_submit|alloc|printk|notify)[^>]*>',v)
            for _,o,v in bodies[name]))
    if not all(checks.values()):raise ValueError('before-source selected call/CFG witness failed: '+repr(checks))
    return dict(scope='selected ELF call/CFG order on one function, not all branches/ROM/CPU bounds or hardware acceptance',
        checks=checks,host_sites=host,before_sites=middle,source_sites=source,worker=helper,full_acceptance=False)


def linked_rx_notification(assembly):
    from stack_audit import instructions
    def actual_callee(code,name,*,repeated=False):
        calls=[arg for _,op,arg in code if op in ('jal','jal16','j','j16','call','tail') and re.search(r'<'+re.escape(name)+r'>$',arg)]
        if not calls or not repeated and len(calls)!=1:raise ValueError('one actual callee required: '+name)
        targets={m[1] for arg in calls for m in [re.search(r'(?:^|,)([0-9a-f]+) <',arg)] if m}
        if len(targets)!=1:raise ValueError('ambiguous actual callee address: '+name)
        address=targets.pop()
        definitions=re.findall(r'^0*'+address+r' <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if len(definitions)!=1:raise ValueError('selected callee not found: '+name)
        return instructions(definitions[0])
    receive=_body(assembly,'receive_descriptor');notify=_body(assembly,'ws63_native_work_notify_receive')
    # Other SDK objects have private functions named notify too. Follow the
    # actual target address, never pick the first same-name static function.
    common=actual_callee(notify,'notify');signal=actual_callee(common,'signal_locked')
    publish=_sites(receive,'ws63_native_work_notify_receive');release=_sites(receive,'em_free_gle_rx_desc');outlines=[]
    named=_sites(receive,'release_rx_descriptor')
    if named:
        helper=actual_callee(receive,'release_rx_descriptor',repeated=True)
        frees=_sites(helper,'em_free_gle_rx_desc')
        # The production counter wrapper unconditionally frees the RXPD before
        # its diagnostic increments. Do not turn an arbitrary helper, branch,
        # indirect call, early return or decoy free into an ownership barrier.
        prefix=[(op,arg) for address,op,arg in helper if frees and address<frees[0]]
        control=('jal','jal16','jalr','j','j16','call','tail','ret','popret','jr')
        if len(frees)!=1 or any(op.startswith('b') or op in control for op,arg in prefix):
            raise ValueError('RX free helper has an unproven path before actual free')
        release+=named
        # High-SDU GCC may share mv a0,sN; tail release_rx_descriptor in the
        # MIDDLE of this function, protected from ordinary fallthrough by a
        # preceding unconditional exit. Treat only its real ra callers as
        # logical frees; the generic CFG resumes directly after an internal jal.
        for site in named:
            i=next(i for i,row in enumerate(receive) if row[0]==site)
            if (i>=2 and receive[i][1] in ('j','j16','tail') and receive[i-1][1]=='mv' and
                re.fullmatch(r'a0,s\d+',receive[i-1][2]) and receive[i-2][1] in ('j','j16','ret','popret')):
                target=receive[i-1][0]
                callers=[a for a,op,arg in receive if op in ('jal','jal16') and
                    re.fullmatch(r'ra,'+format(target,'x')+r' <receive_descriptor\+0x[0-9a-f]+>',arg)]
                if callers:
                    release+=callers;outlines.append(dict(target=target,release=site,callers=callers,helper='release_rx_descriptor'))
    # GCC shares descriptor free through a two-instruction local trampoline:
    # mv a0,sN; tail em_free_gle_rx_desc. Count actual ra callers as barriers,
    # because the generic intraprocedural CFG deliberately resumes after jal.
    if len(release)==1 and len(receive)>=3 and receive[-1][0]==release[0] and receive[-1][1] in ('j','j16','tail') and \
        receive[-2][1]=='mv' and re.fullmatch(r'a0,s\d+',receive[-2][2]) and receive[-3][1] in ('j','j16','ret','popret'):
        target=receive[-2][0]
        calls=[a for a,op,arg in receive if op=='jal' and re.fullmatch(r'ra,'+format(target,'x')+r' <receive_descriptor\+0x[0-9a-f]+>',arg)]
        if len(calls)==2:
            outlines=[dict(target=target,release=release[0],callers=calls)];release=calls
    checks=dict(one_publication_signal=len(publish)==1,
        release_dominates_signal=bool(publish and release and not _reachable(receive,receive[0][0],publish[0],set(release))),
        signal_uses_existing_event=bool(_sites(notify,'notify')) and len(_sites(common,'signal_locked'))==1,
        signal_no_enqueue_allocation_or_app=all(not any(op=='jalr' or re.search(r'<[^>]*(?:alloc|printk|fsm_event)[^>]*>',arg)
            for _,op,arg in code) for code in (notify,common,signal)),
        fixed_event_write=bool(_sites(signal,'LOS_EventWrite')))
    if not all(checks.values()):raise ValueError('RX notification link witness failed: '+repr(checks))
    return dict(scope='selected copy/release/event call edges; not full ISR bound or application/RF acceptance',checks=checks,
        logical_release_sites=release,release_outlines=outlines,full_acceptance=False)


def relay_budget_observation(data,parent,stream):
    base=r1_failure_observation(data,parent,stream)
    sf='result version relay_tid host_tid relay_initial_priority host_initial_priority relay_priority host_priority waits clock_errors saturated irq'
    scope=_row(data,'RELAY_SCOPE',sf,'PCM')
    priority=lambda v:0<=v<32 or v==65535
    checks=dict(failure_snapshots=base['observation_pass'],owned_scope=bool(scope and
        scope['version']==1 and scope['result']==scope['irq']==scope['clock_errors']==scope['saturated']==0 and
        0<=scope['relay_tid']<2**32 and 0<=scope['host_tid']<2**32 and scope['relay_tid']!=scope['host_tid'] and
        all(priority(scope[k]) for k in ('relay_initial_priority','host_initial_priority','relay_priority','host_priority')) and
        0<scope['waits']<2**32),paired_records=False,valid_samples=False)
    records={};samples=[];errors=[]
    hf='slot post relay_tid relay_priority host_priority wait_sequence wait_begin_us wait_return_us wait_result irq'
    tf='slot generation token fire_token fire_tid fire_priority fire_irq notify_begin_us notify_return_us irq'
    try:
        hs=rows(data,'R1_RELAY_HOST',hf);ts=rows(data,'R1_RELAY_TIMER',tf)
        records=dict(hosts=hs,timers=ts)
        failures=base['records']['failures'];hosts=base['records']['hosts'];timers=base['records']['timers']
        expected=list(range(len(failures)))
        if not scope or [r['slot'] for r in hs]!=expected or [r['slot'] for r in ts]!=expected:
            raise ValueError('missing/duplicate/unordered relay rows')
        checks['paired_records']=True;valid=True
        for f,h,t,r,n,b in zip(failures,hosts,timers,hs,ts,base['samples']):
            valid &= r['irq']==n['irq']==0 and all(0<=r[k]<2**64 for k in ('wait_begin_us','wait_return_us'))
            if h['result']==0:
                valid &= r['post']==h['post'] and r['relay_tid']==scope['relay_tid'] and priority(r['relay_priority']) and priority(r['host_priority'])
                valid &= (0<r['wait_sequence']<=scope['waits'] and 0<r['wait_begin_us']<=r['wait_return_us']<=h['enqueue_begin_us'] and
                    r['wait_result'] in (0,-3,-8,-13) if r['wait_sequence'] else r['wait_begin_us']==r['wait_return_us']==r['wait_result']==0)
            else:valid &= all(r[k]==0 for k in hf.split() if k!='slot')
            if t['result']==0:
                valid &= all(n[k]==t[k] for k in ('generation','token','fire_token'))
                if t['fire_token']:
                    valid &= (0<=n['fire_tid']<2**32 and priority(n['fire_priority']) and n['fire_irq']==1 and
                        0<t['fire_us']<=n['notify_begin_us']<=n['notify_return_us']<2**64 and
                        (h['result']!=0 or n['notify_return_us']<=h['captured_us']))
                else:valid &= all(n[k]==0 for k in ('fire_tid','fire_priority','fire_irq','notify_begin_us','notify_return_us'))
            else:valid &= all(n[k]==0 for k in tf.split() if k!='slot')
            partition=bool(h['result']==t['result']==0 and b['exact_due_firing_observed'] and h['running'] and
                r['wait_sequence'] and r['wait_result']==0 and r['wait_begin_us']<=t['fire_us']<=n['notify_begin_us']<=
                n['notify_return_us']<=r['wait_return_us']<=h['enqueue_begin_us']<=h['host_enter_us']<=f['observed_us'])
            item=dict(slot=f['slot'],group=f['group'],kind=f['kind'],ordered_partition=partition,
                relay_priority=None if r['relay_priority']==65535 else r['relay_priority'],
                host_priority=None if r['host_priority']==65535 else r['host_priority'],
                interrupted_priority=None if n['fire_priority']==65535 else n['fire_priority'],
                interrupted_host=n['fire_tid']==scope['host_tid'] if t['fire_token'] else None,
                interrupted_relay=n['fire_tid']==scope['relay_tid'] if t['fire_token'] else None,
                intervals_us=None)
            if partition:
                item['intervals_us']=dict(timer_lateness=t['fire_us']-f['due_us'],fire_to_notify=n['notify_begin_us']-t['fire_us'],
                    notify_span=n['notify_return_us']-n['notify_begin_us'],notify_return_to_wait_return=r['wait_return_us']-n['notify_return_us'],
                    wait_return_to_enqueue=h['enqueue_begin_us']-r['wait_return_us'],enqueue_to_host=h['host_enter_us']-h['enqueue_begin_us'],
                    host_to_failure=f['observed_us']-h['host_enter_us'])
            samples.append(item)
        checks['valid_samples']=bool(valid)
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='frozen first4 failures; wait/notify timestamps are sampled intervals, shared event bits do not prove wake causality or pure scheduler delay',
        observation_pass=all(checks.values()) and not errors,checks=checks,record=scope,records=records,samples=samples,errors=errors,
        failure_exercised=base['failure_exercised'],physical_bound_verified=False,full_acceptance=False)


def control_due_observation(data,stream):
    """Two completed control-phase checkpoints, not a deadline or RF pass."""
    found=[];errors=[]
    try:
        found=rows(data,'CONTROL_DUE','version generation boundary checks runs busy errors max_us irq')
        if [r['boundary'] for r in found]!=[0,1]:raise ValueError('two ordered control checkpoint rows required')
        for r in found:
            if not (all(0<=r[k]<2**32 for k in ('version','generation','boundary','checks','runs','busy','errors','irq')) and
                r['version']==1 and r['generation']==stream and r['irq']==r['errors']==0 and
                r.get('scope')=='guarded-held-rx-no-rearm' and r['busy']<=r['runs']<=r['checks'] and
                0<=r['max_us']<2**64 and bool(r['max_us'])==bool(r['runs'])):
                raise ValueError('control checkpoint owner/count/time/context invalid')
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='two task-owned phase-boundary guarded held-RX passes; wall includes guards/core/IRQ, no source/rearm or RF/future bound',
        records=found,errors=errors,observation_pass=not errors,exercised=any(r['runs'] for r in found),full_acceptance=False)


def linked_control_due(assembly,build,auth_budget=False):
    if type(auth_budget) is not bool:raise ValueError('typed AUTH budget link selection required')
    from kernel_context_evidence import image_layout,selected_functions
    names=('ws63_audio_control_poll','audio_pcm_endpoint_service_control','endpoint_due_pass')+ (('auth_budget_poll',) if auth_budget else ())
    selected=selected_functions(image_layout(build),assembly,names)
    c={n:selected[n]['instructions'] for n in names};worker=c['ws63_audio_control_poll']
    points,outlined=logical_tail_sites(worker,'audio_pcm_endpoint_service_control')
    llcp=_sites(worker,'ws63_native_llcp_poll');auth,auth_outlined=logical_tail_sites(worker,'auth_budget_poll' if auth_budget else 'ws63_parent_auth_poll')
    prefix_auth=[a for a in auth if len(points)==2 and _reachable(worker,a,points[1],set(points[:1]))]
    # All sources retain their actual per-call guards. This checks selected
    # boundary reachability, not complete state/data flow or a timing bound.
    positions={a:i for i,(a,_,_) in enumerate(worker)}
    arguments=[worker[positions[a]-1][1:] if positions[a] else None for a in points]
    checks=dict(two_distinct_calls=len(points)==2,
        boundary_arguments=arguments==[('li','a0,0'),('li','a0,1')],
        first_after_llcp=bool(len(points)==2 and len(llcp)==1 and _reachable(worker,llcp[0],points[0],set(points[1:]))),
        second_after_parent_auth=bool(len(points)==2 and len(prefix_auth)==1),
        shared_guarded_worker=bool(_sites(c[names[1]],'endpoint_due_pass')),
        guarded_session_and_core=bool(_sites(c[names[2]],'audio_service_session_channel_poll_due') and _sites(c[names[2]],'audio_ws63_host_poll')),
        wrapper_no_source_or_rearm=not any(re.search(r'<[^>]*(?:generate|source_mark|deadline_at|deadline_cancel|arm_stream_deadline|transmit|alloc|printk|notify)[^>]*>',a)
            for _,_,a in c[names[1]]))
    if auth_budget:
        checks['observed_auth_calls_original']=bool(_sites(c['auth_budget_poll'],'ws63_parent_auth_poll') and _sites(c['auth_budget_poll'],'ws63_parent_auth_budget_phase') and _sites(c['auth_budget_poll'],'uapi_tcxo_get_us'))
    if not all(checks.values()):raise ValueError('control due link witness failed: '+repr(checks))
    return dict(scope='selected actual FUNC/CFG call edges, not complete state/data flow, ROM/IRQ/WCET or RF proof',checks=checks,
        points=points,arguments=arguments,parent_auth=prefix_auth,parent_auth_outlines=auth_outlined,outlines=outlined,full_acceptance=False)
