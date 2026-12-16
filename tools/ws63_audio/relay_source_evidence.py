"""Declared relay producer/Host metadata joins; no device actions or timing guarantee."""
from secure_pcm_evidence import _row


def owner_policy(build):
    version=build.get('pcm_source_owner_version',0)
    if type(version) is not int or version not in (0,1):raise ValueError('typed source owner0/1 required')
    slot=build.get('pcm_source_slot_version',0)
    if type(slot) is not int or slot not in (0,1) or slot and not version:
        raise ValueError('typed source-slot0/1 requires an actual source owner')
    accounting=build.get('pcm_source_accounting_version',0)
    if type(accounting) is not int or accounting not in (0,1) or accounting and (not version or not slot):
        raise ValueError('typed Host source-accounting0/1 requires source owner and slot')
    prepare=build.get('pcm_source_prepare_version',0)
    timer=build.get('pcm_source_timer_version',0)
    if type(prepare) is not int or prepare not in (0,1) or prepare and (
            not version or not accounting or type(timer) is not int or timer!=3):
        raise ValueError('scratch preparation requires the owned source and independent cadence')
    claim=build.get('pcm_host_source_claim_version',0)
    ready=build.get('pcm_relay_ready_priority_version',0)
    if type(claim) is not int or claim not in (0,1) or claim and (
            not prepare or type(ready) is not int or ready!=1):
        raise ValueError('Host claim requires the prepared source and the elevated relay')
    if version:
        from application_radio_role import normal_stop_policy
        if (normal_stop_policy(build)!=1 or type(build.get('pcm_body_psk4m_version')) is not int or
                build['pcm_body_psk4m_version']!=1 or (build.get('pcm_relay_ready_priority_version',0) and not prepare) or
                build.get('pcm_idle_timeout_version',0) not in (0,2) or any(build.get(k,0) for k in
                ('pcm_host_continuation_version','pcm_internal_handoff_version',
                 'pcm_defer_source_arm_version','pcm_publish_atomic_version','pcm_tx_controller_first_version'))):
            raise ValueError('source owner requires serialized normal-STOP PSK4M; elevated relay requires scratch preparation')
    return version


def source_service_us(job):
    """Actual source service boundary, keeping original callback entry separate."""
    claim=job.get('host_claim_us',0)
    if type(claim) is not int or not 0<=claim<2**64:
        raise ValueError('typed Host claim clock required')
    if claim and (not 0<job['host_enter_us']<=claim or
                  job.get('host_exit_us',0) and claim>job['host_exit_us']):
        raise ValueError('prepared claim outside its Host callback')
    return claim or job['host_enter_us']


def producer_clocks(job,relay):
    claim=relay.get('host_claim_us',0)
    begin,end=relay['producer_enter_us'],relay['producer_exit_us']
    point=source_service_us(dict(job,host_claim_us=claim))
    if not 0<job['due_us']<=begin<=job['generated_us']<=end<=point<2**64 or (
            claim and end!=job['generated_us']):
        raise ValueError('producer/Host clock order or scratch identity')
    return dict(job,producer_enter_us=begin,producer_exit_us=end,**({'host_claim_us':claim} if claim else {}))


def accounting_marker_matches(data,version):
    tag=b'[AUDIOPCM] SOURCE_ACCOUNT_POLICY '
    if not version:
        return tag not in data
    return data.count(tag)==1 and _row(data,'SOURCE_ACCOUNT_POLICY','version irq','PCM')==dict(
        version=1,mode='owning-host',note='existing-work',snapshots='host-after-source-return',irq=0)


def owner_observation(data,windows,version=0,accounting=0):
    """Local source lease/counters only; not native retirement or peer receipt."""
    from wake_budget_evidence import rows
    if type(version) is not int or version not in (0,1):raise ValueError('typed source owner0/1 required')
    if type(accounting) is not int or accounting not in (0,1) or accounting and not version:
        raise ValueError('typed Host accounting0/1 requires source owner')
    tags=(b'[AUDIOPCM] SOURCE_OWNER_POLICY ',b'[AUDIOPCM] SOURCE_OWNER_CYCLE ',b'[AUDIOPCM] SOURCE_ACCOUNT_POLICY ')
    if not version:return dict(selected=False,observation_pass=not any(t in data for t in tags),full_acceptance=False)
    checks={};records=[];errors=[]
    try:
        policy=_row(data,'SOURCE_OWNER_POLICY','version public_copy irq','PCM')
        checks['policy']=bool(data.count(tags[0])==1 and policy==dict(version=1,mode='serialized-relay',
            scratch='existing-endpoint',public_copy=1,lease='monotonic',native_retirement='separate',irq=0))
        checks['accounting_policy']=accounting_marker_matches(data,accounting)
        records=rows(data,'SOURCE_OWNER_CYCLE','version index parent generation result lease active busy next attempts generated accepted rejected skipped irq')
        cycles=rows(data,'CYCLE','index generation submitted rejected skipped irq')
        sources=rows(data,'CYCLE_SOURCE','index generation generated last_index irq')
        checks['coverage']=len(windows)==len(records)==len(cycles)==len(sources)==2 and len(records)==data.count(tags[1])
        checks['identity']=checks['quiescent']=checks['counts']=True
        previous=dict(submitted=0,rejected=0,skipped=0);prior_lease=0
        for i,(record,window,cycle,source) in enumerate(zip(records,windows,cycles,sources)):
            checks['identity'] &= (record['index']==window['index']==cycle['index']==source['index']==i and
                record['generation']==window['generation']==cycle['generation']==source['generation'] and
                record['parent']==window['parent'] and record['lease']==prior_lease+1)
            prior_lease=record['lease']
            checks['quiescent'] &= (record['version']==1 and record['result']==record['active']==record['busy']==record['irq']==0 and
                record.get('scope')=='source-owner-not-native-retirement' and cycle['irq']==source['irq']==0)
            checks['counts'] &= (all(type(record[k]) is int and 0<=record[k]<2**32 for k in
                ('lease','next','attempts','generated','accepted','rejected','skipped')) and
                record['attempts']==record['generated']==source['generated']>0 and
                record['attempts']==record['accepted']+record['rejected'] and
                record['next']==record['attempts']+record['skipped']==source['last_index']+1 and
                record['accepted']==cycle['submitted']-previous['submitted'] and
                record['rejected']==cycle['rejected']-previous['rejected'] and
                record['skipped']==cycle['skipped']-previous['skipped'])
            previous={k:cycle[k] for k in previous}
    except (KeyError,IndexError,TypeError,ValueError) as error:
        errors.append(str(error));checks['syntax']=False
    return dict(selected=True,records=records,checks=checks,errors=errors,
        observation_pass=bool(checks) and all(checks.values()),full_acceptance=False,
        scope='serialized source owner and copied/declined attempts only; public/native retirement, formal PCM and consumption remain separate')


def release_observation(data,parent,stream,version=0):
    """First retained matching timer IRQ WITH each first4 source job, not causation."""
    from wake_budget_evidence import rows
    if type(version) is not int or version not in (0,1,2):raise ValueError('typed source release0/1/2 required')
    tag=b'[AUDIOPCM] SOURCE_RELEASE '
    if not version:return dict(selected=False,observation_pass=tag not in data and b'[AUDIOPCM] SOURCE_DISPATCH ' not in data,full_acceptance=False)
    checks={};samples=[];errors=[]
    try:
        release=rows(data,'SOURCE_RELEASE','version slot parent generation index ticket post timer_generation timer_token timer_serial flags cache_evicted timer_due_us fired_us irq')
        jobs=rows(data,'SOURCE_JOB_SAMPLE','slot parent generation index ticket post due_us generated_us host_enter_us host_exit_us')
        relay=rows(data,'RELAY_JOB_SAMPLE','version slot parent generation index ticket post producer_enter_us producer_exit_us irq')
        dispatch=rows(data,'SOURCE_DISPATCH','version slot parent generation index ticket post entry_us id handler flags irq')
        checks['dispatch_version']=len(dispatch)==data.count(b'[AUDIOPCM] SOURCE_DISPATCH ')==(4 if version==2 else 0)
        checks['bounded_complete']=len(release)==len(jobs)==len(relay)==4 and data.count(tag)==4
        checks['unique_slots']=[r['slot'] for r in release]==[r['slot'] for r in jobs]==[r['slot'] for r in relay]==list(range(4))
        checks['owner']=True;checks['typed_bounds']=True
        for r,j,p in zip(release,jobs,relay):
            checks['owner'] &= all(r[k]==j[k]==p[k] for k in ('slot','parent','generation','index','ticket','post')) and r['parent']==parent and r['generation']==stream and r['version']==version and p['version']==1 and r['irq']==p['irq']==0 and r.get('scope')=='first-retained-IRQ-for-source-target-not-causal'
            checks['typed_bounds'] &= all(type(r[k]) is int and 0<=r[k]<2**32 for k in ('timer_generation','timer_token','timer_serial','flags','cache_evicted')) and 0<=r['timer_due_us']<2**64 and 0<=r['fired_us']<2**64 and r['flags'] in (0,1,2,3,5,7)
            j=producer_clocks(j,p)
            checks['typed_bounds'] &= source_service_us(j)<=j['host_exit_us']<2**64
            checks['typed_bounds'] &= bool(r['flags']) or all(r[k]==0 for k in ('timer_generation','timer_token','timer_due_us','fired_us'))
            valid=bool(r['flags']&1) and all(r[k]>0 for k in ('timer_generation','timer_token','timer_serial','timer_due_us','fired_us'))
            checks['typed_bounds'] &= not r['flags']&1 or valid
            checks['typed_bounds'] &= bool(r['flags']&2) or r['timer_serial']<2**32-1
            checks['typed_bounds'] &= r['cache_evicted']!=2**32-1 or bool(r['flags']&2)
            checks['typed_bounds'] &= not r['flags'] or r['fired_us']<=j['generated_us']
            classification=('NO_VALID_IRQ' if not r['flags'] else 'SATURATED' if r['flags']&2 else
                'OTHER_GENERATION' if r['timer_generation']!=stream else
                'FIRED_AFTER_PRODUCER_ENTRY' if r['fired_us']>p['producer_enter_us'] else
                'OTHER_DEADLINE' if r['timer_due_us']!=j['due_us'] else
                'EARLIER_FIRE_POSSIBLY_EVICTED' if r['flags']&4 else 'MATCHED_SOURCE_DEADLINE')
            checks['typed_bounds'] &= not r['flags'] or bool(r['flags']&6) or valid
            matched=valid and classification=='MATCHED_SOURCE_DEADLINE'
            samples.append(dict(record=r,job=j,relay=p,classification=classification,
                due_to_fire_us=r['fired_us']-j['due_us'] if matched else None,
                fire_to_producer_us=p['producer_enter_us']-r['fired_us'] if matched else None,
                producer_to_generation_us=j['generated_us']-p['producer_enter_us'],
                exact_wake_cause_proven=False))
            if version==2:
                d=dispatch[r['slot']]
                if (not all(d[k]==r[k] for k in ('slot','parent','generation','index','ticket','post')) or
                    d['version']!=1 or d['irq']!=0 or d.get('scope')!='active-OsIntHandle-timer1-not-physical-IRQ' or
                    type(d['entry_us']) is not int or not 0<=d['entry_us']<2**64 or
                    any(type(d[k]) is not int or not 0<=d[k]<2**32 for k in ('id','handler','flags')) or
                    d['flags'] not in (0,1,2,4,5,6) or
                    d['flags']==0 and any(d[k] for k in ('entry_us','id','handler'))):
                    raise ValueError('dispatch identity/encoding changed')
                if d['flags']==1 and (d['id']!=27 or d['handler']!=0x10aabc or not 0<d['entry_us']<=r['fired_us']):
                    raise ValueError('invalid claimed containing timer1 dispatch')
                known=matched and d['flags']==1
                samples[-1].update(dispatch=d,dispatch_association='SAME_ACTIVE_TIMER1_DISPATCH' if known else 'UNKNOWN',
                    due_to_dispatch_us=d['entry_us']-j['due_us'] if known else None,
                    dispatch_to_callback_us=r['fired_us']-d['entry_us'] if known else None,
                    physical_IRQ_assertion_known=False)
    except (KeyError,IndexError,TypeError,ValueError) as e:errors.append(str(e));checks['syntax']=False
    return dict(selected=True,checks=checks,samples=samples,errors=errors,
        dispatch_evidence_complete=bool(version==2 and len(samples)==4 and all(s.get('dispatch_association')=='SAME_ACTIVE_TIMER1_DISPATCH' for s in samples)),
        observation_pass=bool(checks) and all(checks.values()),
        scope='Current stream first4 completed source jobs only; shared local TCXO, not causal scheduler/IRQ attribution, CPU/WCET, peer receipt or calibrated E2E',full_acceptance=False)


def arm_observation(data,parent,stream,version=0):
    """Same-token software start brackets, not hardware install or IRQ causality."""
    from wake_budget_evidence import rows
    if type(version) is not int or version not in (0,1):raise ValueError('typed source arm0/1 required')
    tag=b'[AUDIOPCM] SOURCE_ARM '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    checks={};samples=[];errors=[]
    try:
        release=release_observation(data,parent,stream,2)
        if not release['observation_pass']:raise ValueError('original release/dispatch observation required')
        arms=rows(data,'SOURCE_ARM','version slot parent generation index ticket post timer_generation timer_token timer_due_us begin_us return_us wait_us flags irq')
        if len(arms)!=data.count(tag) or len(arms)!=4 or [a['slot'] for a in arms]!=list(range(4)):
            raise ValueError('four complete unique arm slots required')
        checks['identity']=checks['encoding']=True
        for a,s in zip(arms,release['samples']):
            r=s['record'];d=s['dispatch']
            checks['identity'] &= all(a[k]==r[k] for k in ('slot','parent','generation','index','ticket','post','timer_generation','timer_token','timer_due_us'))
            valid=(a['version']==1 and a['irq']==0 and a.get('scope')=='same-successful-start-not-HW-install' and
                all(type(a[k]) is int and 0<=a[k]<2**32 for k in ('version','slot','parent','generation','index','ticket','post','timer_generation','timer_token','wait_us','flags','irq')) and
                all(type(a[k]) is int and 0<=a[k]<2**64 for k in ('timer_due_us','begin_us','return_us')) and a['flags'] in (0,1,2))
            if a['flags']==0:valid &= not any(a[k] for k in ('begin_us','return_us','wait_us'))
            if a['flags']==1:valid &= 0<a['begin_us']<=a['return_us']<=r['fired_us'] and a['wait_us']>=50
            checks['encoding'] &= bool(valid)
            matched=(valid and checks['identity'] and a['flags']==1 and
                s.get('dispatch_association')=='SAME_ACTIVE_TIMER1_DISPATCH' and a['return_us']<=d['entry_us'])
            # Preserve signed values. An overdue or crossing API bracket is
            # useful evidence, not permission to move the original due time.
            classification=('UNKNOWN' if not matched else
                'ARM_BEGAN_AT_OR_AFTER_DUE' if a['begin_us']>=r['timer_due_us'] else
                'START_RETURNED_AT_OR_AFTER_DUE' if a['return_us']>=r['timer_due_us'] else
                'START_RETURNED_BEFORE_DUE')
            samples.append(dict(record=a,release=r,dispatch=d,classification=classification,
                arm_complete=matched,begin_to_due_us=r['timer_due_us']-a['begin_us'] if matched else None,
                return_to_due_us=r['timer_due_us']-a['return_us'] if matched else None,
                start_API_wall_us=a['return_us']-a['begin_us'] if matched else None,
                requested_return_to_dispatch_us=d['entry_us']-a['return_us']-a['wait_us'] if matched else None,
                due_to_dispatch_us=s.get('due_to_dispatch_us'),physical_bound_verified=False))
    except (KeyError,TypeError,ValueError) as error:errors.append(str(error));checks['syntax']=False
    return dict(selected=True,checks=checks,samples=samples,errors=errors,
        observation_pass=bool(checks) and all(checks.values()),
        arm_evidence_complete=len(samples)==4 and all(s['arm_complete'] for s in samples),
        scope=arm_observation.__doc__,full_acceptance=False)


def _arm_clock_sites(body):
    """Direct calls or a link to this FUNC's one-instruction clock tail.

    The WS63 size optimizer outlines repeated calls inside the same symbol.
    Resolve that exact shape only; never infer an arbitrary indirect/call graph.
    """
    import re
    from relay_budget_evidence import _sites
    sites=_sites(body['instructions'],'uapi_tcxo_get_us')
    tails={at for at,op,arg in body['instructions'] if op in ('j','j16','tail') and
           re.search(r'<uapi_tcxo_get_us>$',arg)}
    for at,op,arg in body['instructions']:
        if op not in ('jal','jal16','call'):continue
        target=re.search(r'([0-9a-f]+) <'+re.escape(body['name'])+r'\+0x([0-9a-f]+)>$',arg)
        if target and int(target[1],16)==body['address']+int(target[2],16) in tails:
            sites.append(at)
    return sorted(set(sites))


def source_copy_target(instructions):
    """One approved core copying constructor,never two independent submits."""
    from relay_budget_evidence import _sites
    found=[name for name in ('audio_submit_before','audio_submit_source_before')
        for _ in _sites(instructions,name)]
    return found[0] if len(found)==1 else None


def _release_before_copy(code, copy):
    """A sampled producer can return from a cold block to the hot submit.

    The prefix is optional. When present the reader must be reachable before
    the copy, never after it. Treat direct calls as returning. Reject local
    call targets that could themselves execute either measured site.
    """
    import re
    from wake_budget_evidence import _reachable, _sites
    reader = _sites(code, 'ws63_native_work_source_release_read')
    writer = _sites(code, copy)
    if len(reader) != 1 or len(writer) != 1:
        return False
    a, b = reader[0], writer[0]
    pos = {pc:i for i,(pc,_,_) in enumerate(code)}
    if len(pos) != len(code) or sorted(pos) != list(pos):
        return False
    start, last = code[0][0], code[-1][0]
    calls = ('jal','jal16','call')
    tails = ('j','j16','tail')
    for pc,op,arg in code:
        if op in ('jalr','jr','callr') or (op == 'jal' and not arg.startswith('ra,')):
            return False
        if op not in calls+tails and not op.startswith('b'):
            continue
        jump = re.search(r'([0-9a-f]+) <[^>]+>$',arg)
        if not jump:
            return False
        target = int(jump[1],16)
        if target in pos:
            if pc in (a,b):
                return False
            if op in calls and any(_reachable(code,target,site,set()) for site in (a,b)):
                return False
        elif start <= target <= last or op.startswith('b'):
            return False
    if code[pos[a]][1] not in calls or a == last:
        return False
    after = code[pos[a]+1][0]
    if not (_reachable(code,start,a,{b}) and _reachable(code,after,b,{a}) and
            not _reachable(code,after,a,set())):
        return False
    if code[pos[b]][1] in tails:
        return True
    return b != last and not any(_reachable(code,code[pos[b]+1][0],site,set()) for site in (a,b))


def release_linked(assembly,build,irq_entry=False,arm=False,source_owner=False,host_claim=False):
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    import re
    names=('audio_pcm_endpoint_produce','ws63_native_work_source_release_read',
        'ws63_native_work_observe_deadline','source_job_report')
    selected=selected_functions(image_layout(build),assembly,names)
    code={n:v['instructions'] for n,v in selected.items()}
    if type(source_owner) is not bool:raise ValueError('typed source owner required')
    if type(host_claim) is not bool or host_claim and not source_owner:
        raise ValueError('Host claim requires source owner')
    copy_owner='source_poll_owned' if host_claim else 'audio_pcm_source_poll_observed'
    if source_owner:
        selected.update(selected_functions(image_layout(build),assembly,(copy_owner,)))
        code.update({n:v['instructions'] for n,v in selected.items()})
    copy='audio_pcm_source_poll_observed' if source_owner else 'audio_submit_before'
    checks=dict(actual_producer_snapshot_before_public_copy=_release_before_copy(code[names[0]],copy),
        exclusive_borrow_checked=len(_sites(code[names[1]],'ws63_native_work_producer_owned'))==1,
        no_new_clock_timer_queue_or_log=not any(re.search(r'<[^>]*(?:tcxo|clock_latch|timer_|Event|printk|alloc|notify|fsm_event)[^>]*>',arg)
            for n in names[1:3] for _,op,arg in code[n] if op in ('jal','jal16','call','j','j16','tail')),
        cold_report_has_reader=bool(_sites(code[names[3]],'ws63_native_work_source_read')))
    if source_owner:
        checks['owner_has_one_public_copy']=source_copy_target(code[copy_owner]) is not None
        checks['no_second_public_copy_in_producer']=not _sites(code[names[0]],'audio_submit_before')
    binding=None
    if type(irq_entry) is not bool:raise ValueError('typed source dispatch selection required')
    if type(arm) is not bool or arm and not irq_entry:raise ValueError('typed arm audit requires dispatch selection')
    if irq_entry:
        from audit_timer import source_irq_binding
        binding=source_irq_binding(build)
        extra=('OsIntConsumeTimeEnter','OsIntConsumeTimeExit','ws63_native_work_source_irq_enter','ws63_native_work_source_irq_exit')
        selected.update(selected_functions(image_layout(build),assembly,extra))
        calls=lambda n,c:_sites(selected[n]['instructions'],c)
        checks.update(existing_enter_calls_observer=len(calls(extra[0],extra[2]))==1,
            existing_exit_calls_observer=len(calls(extra[1],extra[3]))==1,
            observer_no_clock_registration_queue_log_timer=not any(op=='jalr' or re.search(
                r'<[^>]*(?:tcxo|printk|alloc|Event|timer_|irq_request|irq_set|fsm_event)[^>]*>',arg)
                for n in extra[2:] for _,op,arg in selected[n]['instructions']))
    if arm:
        arm_names=('ws63_native_deadline_at','ws63_native_work_observe_arm')
        selected.update(selected_functions(image_layout(build),assembly,arm_names))
        start=_sites(selected[arm_names[0]]['instructions'],'uapi_timer_start')
        note=_sites(selected[arm_names[0]]['instructions'],arm_names[1])
        clocks=_arm_clock_sites(dict(selected[arm_names[0]],name=arm_names[0]))
        checks.update(successful_timer_start_observed=len(start)==len(note)==1 and start[0]<note[0] and
            any(a<start[0] for a in clocks) and any(start[0]<a<note[0] for a in clocks),
            arm_observer_no_clock_timer_queue_log=not any(op=='jalr' or re.search(
                r'<[^>]*(?:tcxo|printk|alloc|Event|timer_|irq_request|irq_set|fsm_event)[^>]*>',arg)
                for _,op,arg in selected[arm_names[1]]['instructions']))
    if not all(checks.values()):raise ValueError('source release link boundary: '+repr(checks))
    return dict(checks=checks,selected=selected,timer_binding=binding,scope='Sized selected calls only; no complete CFG, timer scheduling, dataflow or wall-time proof',full_acceptance=False)


def _timer_create_sites(body):
    """ROM calls and the exact two-instruction same-function timer1 tail."""
    import re
    instructions=body['instructions']
    tails={current[0] for current,nxt in zip(instructions,instructions[1:]) if
        current[1]=='li' and current[2]=='a0,1' and nxt[1] in ('j','j16','tail') and
        nxt[2].endswith('<uapi_timer_create>')}
    sites=[]
    for at,op,arg in instructions:
        if op not in ('jal','jal16','call'):continue
        if arg.endswith('<uapi_timer_create>'):
            sites.append(at)
            continue
        target=re.search(r'([0-9a-f]+) <ws63_native_deadline_init\+0x([0-9a-f]+)>$',arg)
        if target and int(target[1],16)==body['address']+int(target[2],16) in tails:
            sites.append(at)
    return sites


def source_timer_linked(assembly,build,*,prearm=False,cadence=False,rx_entry=False,rx_full=False,
        rx_retry=False,rx_guarded_retry=False,rx_advance=False):
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _reachable,_sites
    from wake_budget_evidence import logical_tail_sites
    names=('arm_stream_deadline','ws63_native_deadline_stream_at','ws63_native_deadline_init',
        'expired','source_expired','ws63_native_deadline_at','ws63_native_deadline_cancel','deadline_stop_locked')
    if prearm:names+=('pcm_endpoint_poll_owned','ws63_native_deadline_prearm_source')
    if cadence:names+=('deadline_roll_source_locked',)
    ingress,cover='ws63_service_channel_poll_rx_entry','ws63_native_deadline_cover_rx'
    if rx_entry:names+=(ingress,cover)
    if rx_full:
        if not rx_entry:raise ValueError('full RX wake coverage requires bounded RX entry')
        names+=('work','cover_rx_after_poll','ws63_native_channel_poll','ws63_native_channel_work')
    if (rx_retry and not rx_full) or (rx_guarded_retry and not rx_retry):
        raise ValueError('RX retry requires ordinary RX wake coverage')
    if rx_advance and not rx_guarded_retry:
        raise ValueError('successor coverage requires the guarded RX checkpoint')
    if rx_guarded_retry:names+=('due_owned',)
    selected=selected_functions(image_layout(build),assembly,names)
    def calls(function,target):
        return _sites(selected[function]['instructions'],target)
    checks=dict(stream_selector_calls_split=len(calls(names[0],names[1]))==1,
        two_fixed_leases=len(_timer_create_sites(selected[names[2]]))==2,
        paired_selector_starts=bool(calls(names[1],'uapi_timer_start')),
        host_only_start_preserved=bool(calls(names[5],'uapi_timer_start')),
        both_lanes_retire_through_native_stop=len(calls(names[6],names[7]))==2 and
            len(calls(names[7],'uapi_timer_stop'))==1)
    for callback in names[3:5]:
        checks[callback+'_wakes_and_observes']=(
            len(calls(callback,'ws63_native_work_observe_deadline'))==
            len(calls(callback,'ws63_native_work_notify_deadline'))==1)
        checks[callback+'_no_native_timer_mutation']=not any(calls(callback,s) for s in (
            'uapi_timer_start','uapi_timer_create','uapi_timer_stop','fsm_event_func_external'))
    if prearm:
        endpoint,early='pcm_endpoint_poll_owned','ws63_native_deadline_prearm_source'
        checks['prearm_from_owned_endpoint']=len(calls(endpoint,early))==1
        checks['prearm_native_start']=len(calls(early,'uapi_timer_start'))==1
        checks['prearm_no_host_mutation_or_notification']=not any(calls(early,s) for s in (
            'ws63_native_deadline_at','ws63_native_deadline_stream_at','ws63_native_deadline_cancel',
            'ws63_native_work_request_source_due','ws63_native_work_notify_deadline','fsm_event_func_external'))
    if cadence:
        roll='deadline_roll_source_locked'
        checks['paired_selector_rolls_from_absolute_grid']=len(calls(names[1],roll))==1
        checks['roll_uses_existing_timer_and_host_offer']=len(calls(roll,'uapi_timer_start'))==1 and (
            len(calls(roll,'ws63_native_work_request_source_due'))==1)
        checks['roll_does_not_run_producer_or_host']=not any(calls(roll,s) for s in (
            'audio_pcm_endpoint_produce','ws63_audio_control_poll','fsm_event_func_external'))
    if rx_entry:
        wake='cover_rx_after_poll' if rx_full else cover
        checks['rx_entry_covers_held_delivery']=len(calls(ingress,wake))==1
        checks['rx_cover_starts_existing_lane']=len(calls(cover,'uapi_timer_start'))==1
        checks['rx_cover_no_source_or_host_dispatch']=not any(calls(cover,s) for s in (
            'ws63_native_deadline_at','ws63_native_deadline_stream_at','ws63_native_deadline_cancel',
            'ws63_native_work_request_source_due','ws63_native_work_notify_deadline','fsm_event_func_external'))
    if rx_full:
        native=calls('work','ws63_native_channel_poll')
        body=selected['work']['instructions']
        # GCC may outline the common argument load and tail jump. Validate
        # the invoking sites so both native-return and periodic ordering hold.
        covered,shared_tail=logical_tail_sites(body,wake)
        selected['work']['rx_cover_calls']=dict(sites=covered,shared_tail=shared_tail)
        checks['full_rx_covers_after_native_return']=len(native)==1 and len(covered)==1+int(rx_retry) and all(
            _reachable(body,native[0],site,set()) and not _reachable(body,body[0][0],site,set(native))
            for site in covered)
        if rx_retry:
            dispatch=set(calls('work','audio_periodic_poll_timed')+calls('work','audio_periodic_poll'))
            checks['ordinary_rx_retry_after_periodic_service']=bool(dispatch) and sum(
                not _reachable(body,body[0][0],site,dispatch) for site in covered)==1
        checks['ordinary_channel_keeps_native_fifo']=(
            len(calls('ws63_native_channel_poll','ws63_native_channel_work'))==1 and
            len(calls('ws63_native_channel_work','ws63_native_iob_poll'))==1)
        checks['rx_drains_share_wake_only']=len(calls(wake,cover))==1 and not any(
            calls(wake,s) for s in ('audio_periodic_poll_timed','audio_backend_poll_rx',
                'ws63_native_iob_poll','ws63_native_iob_poll_budget','ws63_native_work_request_source_due',
                'ws63_native_work_notify_deadline','fsm_event_func_external'))
    if rx_guarded_retry:
        body=selected['due_owned']['instructions']
        query=calls('due_owned','audio_periodic_next_delivery')
        clock=calls('due_owned','uapi_tcxo_get_us')
        retry,shared_tail=logical_tail_sites(body,wake)
        selected['due_owned']['rx_cover_calls']=dict(sites=retry,shared_tail=shared_tail)
        checks['guarded_rx_retry_after_target_and_clock']=len(query)==1 and len(retry)==1+int(rx_advance) and bool(clock) and all(
            _reachable(body,query[0],site,set()) and
            not _reachable(body,body[0][0],site,set(query)) and
            not _reachable(body,body[0][0],site,set(clock)) for site in retry)
        if rx_advance:
            dispatch=set(calls('due_owned','audio_periodic_poll_timed'))
            checks['guarded_successor_coverage_after_dispatch']=len(dispatch)==1 and sum(
                not _reachable(body,body[0][0],site,dispatch) for site in retry)==1
    if not all(checks.values()):raise ValueError('source timer link boundary: '+repr(checks))
    return dict(checks=checks,selected=selected,
        scope='Selected ELF boundaries; pool use and shared timer IRQ behavior still require hardware',full_acceptance=False)


def ready_priority_observation(data,version=0):
    """Cold creation guard/readback only; not applied Host timing or WCET."""
    if type(version) is not int or version not in (0,1):raise ValueError('typed relay readiness priority0/1 required')
    tag=b'[AUDIOCTRL] RELAY_READY_PRIORITY '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    p=_row(data,'RELAY_READY_PRIORITY','version tid relay host irq','CTRL')
    checks=dict(one_marker=data.count(tag)==1,applied_relay=bool(p and type(p['tid']) is int and
        0<p['tid']<128 and p['version']==1 and p['relay']==10 and p['host']==11 and p['irq']==0 and
        p.get('native')=='unchanged' and p.get('scope')=='creation-not-response-bound'))
    return dict(version=1,selected=True,checks=checks,record=p,observation_pass=all(checks.values()),
        scope='actual cold producer getter after configure guard;Host invocation guard audited separately;not response/causation or PCM acceptance',full_acceptance=False)


def due_observation(data,parent,version=0):
    """Observed defer decisions, never uninterrupted wait/CPU/RF attribution."""
    if type(version) is not int or version not in (0,1):raise ValueError('typed source due diagnostic0/1 required')
    present=any(b'[AUDIOPCM] '+s in data for s in (b'SOURCE_DUE_SCOPE ',b'SOURCE_SKIP_ID '))
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    from wake_budget_evidence import rows
    fields='version parent checks pre_origin closed not_due due unclassified allowed deferred other dirty_only host_only both episodes attempted skipped cancelled active invalid saturated irq'
    scope=_row(data,'SOURCE_DUE_SCOPE',fields,'PCM')
    schedule=_row(data,'SOURCE_TIMING','skip_events records','PCM')
    relay=_row(data,'RELAY_SOURCE_SCOPE','parent deferred_host','PCM');checks={};points=[];old=[];times=[]
    try:
        points=rows(data,'SOURCE_SKIP_ID','version sample parent generation period_us origin_us observed_us next index queries first_us last_us first_reasons last_reasons first_host_due_us last_host_due_us irq')
        old=rows(data,'SOURCE_SKIP','sample index missed elapsed_us gap_us irq')
        times=rows(data,'CYCLE_TIME','version index parent generation request_us start_us end_us period_us bytes valid frozen irq')
        checks['syntax']=True
    except ValueError:checks['syntax']=False
    checks['scope']=bool(scope and scope['version']==1 and scope['parent']==parent and scope['irq']==0 and
        scope.get('scope')=='endpoint-lifetime' and all(type(scope[k]) is int and 0<=scope[k]<2**32 for k in fields.split()) and
        scope['unclassified']==scope['invalid']==scope['saturated']==scope['active']==0)
    checks['counter_closure']=bool(scope and relay and relay['parent']==parent and
        scope['checks']==sum(scope[k] for k in ('pre_origin','closed','not_due','due','unclassified')) and
        scope['due']==scope['allowed']+scope['deferred'] and scope['deferred']==scope['dirty_only']+scope['host_only']+scope['both'] and
        relay['deferred_host']==scope['deferred']+scope['other'] and
        scope['episodes']==scope['attempted']+scope['cancelled']+scope['active'] and
        scope['skipped']<=scope['attempted']<=scope['allowed'] and scope['episodes']<=scope['deferred'])
    checks['prefix_complete']=bool(schedule and 0<=schedule['skip_events']<2**32 and
        [p['sample'] for p in points]==[s['sample'] for s in old]==list(range(len(old))) and
        len(old)==schedule['records']==min(8,schedule['skip_events']))
    by_generation={t['generation']:t for t in times};details=[];valid=True;last=None
    checks['cycle_identity']=bool(times and len(by_generation)==len(times) and all(
        t['parent']==parent and t['irq']==0 and t['valid']==t['frozen']==1 and
        0<t['generation']<2**32 and 0<t['period_us']<2**32 and
        0<t['request_us']<=t['start_us']<t['end_us']<2**64 for t in times))
    for p,s in zip(points,old):
        t=by_generation.get(p['generation']);key=(p['generation'],p['index'])
        ok=bool(all(type(v) is int and 0<=v<2**64 for v in p.values()) and
            all(p[k]<2**32 for k in ('generation','next','index','queries','period_us','first_reasons','last_reasons')) and
            p['version']==1 and p['parent']==parent and p['irq']==0 and p['generation']>0 and p['period_us']>0 and
            0<p['origin_us']<=p['observed_us'] and p['observed_us']-p['origin_us']==s['elapsed_us'] and
            p['index']==s['index']==s['elapsed_us']//p['period_us'] and 0<=p['next']<p['index'] and
            p['index']-p['next']==s['missed'] and (last is None or last<key and (last[0]!=p['generation'] or p['next']>last[1])) and
            t and t['parent']==parent and t['period_us']==p['period_us'] and
            t['start_us']<=p['observed_us']<=t['end_us'])
        due=p['origin_us']+p['next']*p['period_us']
        if p['queries']:
            ok=ok and due<=p['first_us']<=p['last_us']<=p['observed_us'] and all(
                p[reasons]&24 or p[host] and p[host]<=p[when]
                for reasons,host,when in (('first_reasons','first_host_due_us','first_us'),('last_reasons','last_host_due_us','last_us')))
        else:ok=ok and all(p[k]==0 for k in ('first_us','last_us','first_reasons','last_reasons','first_host_due_us','last_host_due_us'))
        valid=valid and bool(ok);last=key
        details.append(dict(record=p,skipped_range=[p['next'],p['index']-1],observed_defer=bool(p['queries']),
            cause='observed_return_for_dirty_or_Host_hint' if p['queries'] else 'UNKNOWN_no_observed_defer',validated=bool(ok)))
    checks['identity_and_decisions']=valid
    checks['sample_bounds']=bool(scope and sum(p['queries'] for p in points)<=scope['deferred'] and
        sum(bool(p['queries']) for p in points)<=scope['skipped'])
    return dict(selected=True,checks=checks,observation_pass=all(checks.values()),record=scope,prefix=details,
        scope='Due eligibility and actual defer returns; same-generation skipped ordinal identity. First/last defer extent is not continuous wait, CPU time, sole skip cause, RF or PCM success.',full_acceptance=False)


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
        if p['version']!=1 or p['irq'] or any(p[k]!=j[k] for k in ('slot','parent','generation','post','index','ticket')):
            raise ValueError('producer/Host identity changed')
        result.append(producer_clocks(j,p))
    if not result or endpoint['produced']<len(result):raise ValueError('producer lifetime coverage')
    if (scope['max_producer_us']<max(j['producer_exit_us']-j['producer_enter_us'] for j in result) or
        scope['max_producer_to_host_us']<max(source_service_us(j)-j['producer_exit_us'] for j in result)):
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
            result.append(producer_clocks(j,p))
        else:
            if p['producer_enter_us'] or p['producer_exit_us'] or p.get('host_claim_us',0)!=0:
                raise ValueError('unknown source invented a producer')
            result.append(dict(j,producer_enter_us=0,producer_exit_us=0))
    return result


def linked(assembly,build,source_owner=False,source_prepare=False,host_claim=False,post_auth_claim=False):
    """Sized selected call sites; not complete indirect dataflow, CFG or timing proof."""
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _reachable,_sites
    names=('audio_task','ws63_native_work_kick','audio_pcm_endpoint_produce',
        'audio_pcm_endpoint_poll_priority','ws63_native_work_source_external','execute',
        'source_host_leave','source_flush_finish','source_job_report')
    selected=selected_functions(image_layout(build),assembly,names)
    if type(source_owner) is not bool:raise ValueError('typed serialized source owner required')
    if type(source_prepare) is not bool or source_prepare and not source_owner:
        raise ValueError('source preparation requires the owned PCM path')
    if type(host_claim) is not bool or host_claim and not source_prepare:
        raise ValueError('Host claim requires source preparation')
    if type(post_auth_claim) is not bool or post_auth_claim and not host_claim:
        raise ValueError('post-auth entry requires the existing Host claim')
    copy_owner='source_poll_owned' if host_claim else 'audio_pcm_source_poll_observed'
    if host_claim:
        selected.update(selected_functions(image_layout(build),assembly,
            (copy_owner,'audio_pcm_source_claim_prepared','audio_pcm_endpoint_claim_prepared')+
            (('audio_pcm_endpoint_claim_after_auth','claim_prepared') if post_auth_claim else ())))
    if source_owner:
        selected.update(selected_functions(image_layout(build),assembly,
            ('audio_pcm_source_poll_observed','source_owner_account','owner_context','source_run_closed')))
    if source_prepare:
        selected.update(selected_functions(image_layout(build),assembly,
            ('audio_pcm_endpoint_prepare','audio_pcm_source_prepare','source_generate')))
    code={n:v['instructions'] for n,v in selected.items()}
    sites=lambda a,b:_sites(code[a],b)
    producer_calls=[a for a,op,_ in code['ws63_native_work_kick'] if op=='jalr']
    enqueue=sites('ws63_native_work_kick','__wrap_fsm_event_func_external')+sites('ws63_native_work_kick','fsm_event_func_external')
    publish_calls=[a for a in producer_calls if len(enqueue)==1 and
        _reachable(code['ws63_native_work_kick'],a,enqueue[0],set())]
    forbidden=r'<[^>]*(?:audio_ws63_host_|ws63_native_(?:tx|iob|deadline)|audio_poll>|printk|malloc|kmalloc)[^>]*>'
    checks=dict(task_registers_producer=len(sites('audio_task','ws63_native_work_set_producer'))==1,
        producer_borrows_same_slot=bool(sites('audio_pcm_endpoint_produce','ws63_native_work_producer_owned') and sites('audio_pcm_endpoint_produce','ws63_native_work_producer_reasons')),
        pure_PCM_uses_public_copy=(len(sites('audio_pcm_endpoint_produce','audio_pcm_source_poll_observed'))==1 and
            source_copy_target(code[copy_owner]) is not None and
            not sites('audio_pcm_endpoint_produce','audio_submit_before')) if source_owner else
            len(sites('audio_pcm_endpoint_produce','audio_submit_before'))==1,
        producer_before_original_enqueue=len(producer_calls)==1+source_prepare and len(publish_calls)==1,
        Host_receives_producer_note=len(sites('audio_pcm_endpoint_poll_priority','ws63_native_work_source_external'))==1,
        partial_frozen_at_job_return=bool(sites('source_host_leave','source_flush_finish')),
        partial_only_cold_task_read=bool(sites('source_job_report','ws63_native_work_source_partial_read')),
        original_Host_callback=bool(sites('execute','source_host_enter') and sites('execute','source_host_leave') and sum(op=='jalr' for _,op,_ in code['execute'])==1),
        no_direct_native_or_log_in_producer=not any(re.search(forbidden,arg) for _,_,arg in code['audio_pcm_endpoint_produce']),
        no_active_observer_alloc_print_notify_or_timer=not any(re.search(r'<[^>]*(?:alloc|printk|notify|fsm_event|timer_(?:start|stop))[^>]*>',arg)
            for _,_,arg in code['ws63_native_work_source_external']))
    if source_owner:
        checks['Host_commits_source_note']=bool(sites('owner_context','source_owner_account') and
            sites('source_run_closed','source_owner_account'))
        checks['Host_account_never_regenerates_or_resubmits']=not any(re.search(
            r'<(?:audio_pcm_source_poll(?:_observed)?|audio_pcm_generate_frame|audio_submit(?:_source_before|_before)?)>',arg)
            for _,_,arg in code['source_owner_account'])
    if source_prepare:
        checks['task_registers_scratch_prepare']=len(sites('audio_task','ws63_native_work_set_source_prepare'))==1
        checks['scratch_prepare_uses_core_owner']=len(sites('audio_pcm_endpoint_prepare','audio_pcm_source_prepare'))==1
        checks['both_paths_use_same_generator']=(len(sites('audio_pcm_source_prepare','source_generate'))==
            len(sites(copy_owner,'source_generate'))==
            len(sites('source_generate','audio_pcm_generate_frame'))==1)
        checks['scratch_prepare_has_no_direct_publication']=not any(re.search(
            r'<[^>]*(?:audio_submit|audio_ws63_host_|fsm_event|ws63_native_(?:tx|iob|deadline)|printk)[^>]*>',arg)
            for name in ('audio_pcm_endpoint_prepare','audio_pcm_source_prepare','source_generate')
            for _,_,arg in code[name])
    if host_claim:
        shared='claim_prepared' if post_auth_claim else 'audio_pcm_endpoint_claim_prepared'
        if post_auth_claim:
            checks['guarded_claims_share_one_owner']=all(
                len(sites(n,shared))==1 and not sites(n,'audio_pcm_source_claim_prepared') and
                not sites(n,'audio_submit_source_before') and not sites(n,'audio_ws63_host_collect_retired')
                for n in ('audio_pcm_endpoint_claim_prepared','audio_pcm_endpoint_claim_after_auth'))
            checks['claim_keeps_retirement_gate']=len(sites(shared,'audio_ws63_host_collect_retired'))==1
        checks['both_claims_share_one_core_submit']=(len(sites('audio_pcm_source_poll_observed',copy_owner))==
            len(sites('audio_pcm_source_claim_prepared',copy_owner))==
            len(sites(shared,'audio_pcm_source_claim_prepared'))==1)
    if not all(checks.values()):raise ValueError('relay producer/Host link boundary failed '+repr(checks))
    return dict(scope=linked.__doc__,checks=checks,selected=selected,
        registration_pointer_dataflow_proven=False,kernel_scheduling_proven=False,hardware_execution=False,full_acceptance=False)


def partials(data,parent,stream,version,*,accounting_version=0):
    """Same returned job -> rejected API witness; never infer from equal totals."""
    from wake_budget_evidence import rows,source_job_observation
    revision(version)
    tags=(b'] SOURCE_PARTIAL_SCOPE ',b'] SOURCE_PARTIAL_SAMPLE ')
    if not version:
        return dict(selected=False,observation_pass=not any(t in data for t in tags),all_rejected=False,records=[],full_acceptance=False)
    result=dict(selected=True,observation_pass=False,all_rejected=False,records=[],full_acceptance=False)
    try:
        jobs=source_job_observation(data,parent,stream,relay_version=1,accounting_version=accounting_version)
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
            service=source_service_us(p)
            if (any(p[k]!=v for k,v in dict(version=1,read=0,parent=parent,generation=stream,valid=1,irq=0).items()) or
                not 0<=p['index']<2**32 or not 0<p['post']<2**32 or p['mask'] not in (0,1,3,7) or
                not 0<=p['steps']<=3 or p['steps']==3 and p['mask']==7 or
                not -15<=p['result']<=0 or not -15<=p['flush_result']<=0 or
                bool(p['ticket'])!=(p['result']==0) or not 0<=p['ticket']<2**32 or
                not 0<p['due_us']<=p['generated_us']<=service<=p['host_exit_us']<2**64 or
                not window['request_us']<=p['generated_us']<=service<=window['end_us']):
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


def idle_observation(data,parent,version=0):
    """Boot idle-fallback ledger only, not lost IRQ/CPU/media/latency proof."""
    if type(version) is not int or version not in (0,1,2):raise ValueError('typed idle timeout revision0/1/2 required')
    tag=b'[AUDIOPCM] HOST_IDLE_TIMEOUT '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    record=None;checks={}
    try:
        record=_row(data,'HOST_IDLE_TIMEOUT','version parent read checks skipped state dirty lease clock offers invalid saturated hint timeouts irq','PCM')
        if not record:raise ValueError('missing idle timeout ledger')
        checks['one_owned_scope']=data.count(tag)==1 and record['version']==version and record['parent']==parent and record.get('scope')=='boot-fallback-only' and record['read']==record['irq']==0
        checks['typed_bounded']=all(type(v) is int and 0<=v<2**32 for k,v in record.items() if k!='scope')
        checks['closed_decisions']=record['checks']==sum(record[k] for k in ('skipped','state','dirty','lease','clock')) and record['checks']<=record['timeouts']
        checks['healthy_retired_scope']=record['invalid']==record['saturated']==record['hint']==0 and (record['skipped']==0 or record['offers']>0)
    except (ValueError,TypeError,KeyError) as e:checks['syntax']=False;checks['error']=str(e)
    valid=all(v is True for k,v in checks.items() if k!='error')
    return dict(selected=True,record=record,checks=checks,observation_pass=valid,
        exercised=bool(valid and record['skipped']),scope=idle_observation.__doc__,full_acceptance=False)


def idle_linked(assembly,build,version=1):
    """Selected actual FUNC edges; not full CFG, timer latency or scheduling proof."""
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('audio_task','ws63_native_work_kick_timeout','ws63_native_deadline_future',
           'audio_pcm_endpoint_rearm_after_flush','audio_service_session_pcm_idle_eligible',
           'ws63_native_work_idle_offer','idle_timeout_report','ws63_native_work_idle_read')
    if version==2:names+=('arm_stream_deadline','ws63_native_deadline_idle_pair')
    layout=image_layout(build);actual=[]
    for name in names:
        matches=[f['name'] for f in layout['functions'] if f['name']==name or f['name'].startswith(name+'.constprop.')]
        if len(matches)!=1:raise ValueError('one sized idle timeout FUNC required: '+name)
        actual.append(matches[0])
    selected=selected_functions(layout,assembly,actual)
    code={n:selected[a]['instructions'] for n,a in zip(names,actual)}
    sites=lambda n,callee:_sites(code[n],callee)
    selector=names[8] if version==2 else names[3]
    checks=dict(timeout_entry=len(sites(names[0],actual[1]))==1,
        exact_timer_lease=len(sites(names[1],actual[2]))==1,
        fresh_public_state=len(sites(names[1],'audio_ws63_relay_idle_ready'))==1,
        original_kick_fallback=len(sites(names[1],'ws63_native_work_kick'))==1,
        post_flush_control_guard=len(sites(selector,actual[4]))==1,
        post_flush_offer=bool(sites(selector,actual[5])),
        original_timer_selector=len(sites(names[3],actual[8] if version==2 else 'arm_stream_deadline'))==1,
        cold_task_report=len(sites(names[6],actual[7]))==1,
        no_direct_queue_print_timer_or_callback=not any(op=='jalr' or re.search(r'<[^>]*(?:printk|alloc|fsm_event|timer_(?:start|stop)|callback)[^>]*>',arg)
            for name in names[1:6] for _,op,arg in code[name]),
        timer_validation_no_clock_or_hardware_call=not any(re.search(r'<[^>]*(?:tcxo|timer_|clock_latch|read_cur_clock)[^>]*>',arg) for _,op,arg in code[names[2]]))
    if version==2:
        pair=sites(names[5],actual[9])
        arm=sites(selector,'ws63_native_deadline_stream_at')
        offer=sites(selector,actual[5])
        checks['certify_timer_pair']=len(pair)==len(arm)==len(offer)==1 and arm[0]<offer[0]
    if not all(checks.values()):raise ValueError('idle timeout link witnesses: '+repr(checks))
    return dict(checks=checks,selected={n:selected[a] for n,a in zip(names,actual)},scope=idle_linked.__doc__,full_acceptance=False)
