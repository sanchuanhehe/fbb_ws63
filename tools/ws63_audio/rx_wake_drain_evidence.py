"""Native FIFO-empty notification accounting; not SDU or timing acceptance."""
from secure_pcm_evidence import _row


def policy(build):
    v=build.get('pcm_rx_wake_drain_version',0)
    if type(v) is not int or v not in (0,1,2,3,4):raise ValueError('typed RX wake drain0/1/2/3/4 required')
    if v and (any(type(build.get(k)) is not int or build[k]!=1 for k in (
            'pcm_body_periodic_version','pcm_relay_source_version','pcm_body_task_service_version','pcm_normal_stop_version',
            'native_cancel_source_version','native_event_source_version')) or
        build.get('pcm_idle_timeout_version',0) not in (0,2) or
        build.get('pcm_idle_timeout_version',0)==2 and v!=4 or
        any(build.get(k,0) for k in ('pcm_submit_drain_version',
            'pcm_defer_source_arm_version','pcm_publish_atomic_version','pcm_tx_controller_first_version',
            'pcm_internal_handoff_version','pcm_host_continuation_version'))):
        raise ValueError('isolated retained BODY/normal STOP/event/CANCEL owners required')
    if v==4 and (type(build.get('pcm_source_prepare_version')) is not int or
                 build['pcm_source_prepare_version']!=1 or build.get('pcm_claim_before_root_rx_version',0)):
        raise ValueError('queued deferral requires source preparation and isolated Host ordering')
    return v


def observation(data,parent,version=0):
    if type(version) is not int or version not in (0,1,2,3,4):raise ValueError('typed RX wake drain0/1/2/3/4 required')
    tag=b'[AUDIOPCM] WORK_RX_DRAIN '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    fields='version parent read checks cleared preserved empty_wakes rejected mask saturated irq'
    if version>=2:fields+=' deferred'
    if version>=3:fields+=' relay_deferred'
    if version>=4:fields+=' queued_deferred'
    p=_row(data,'WORK_RX_DRAIN',fields,'PCM')
    valid=bool(data.count(tag)==1 and p and set(p)==set(fields.split())|{'scope'} and
        all(type(p[k]) is int and 0<=p[k]<2**32 for k in fields.split()) and
        p['version']==version and p['parent']==parent and p['read']==p['rejected']==p['saturated']==p['irq']==0 and
        p['mask']<=15 and p['cleared']<=p['checks'] and p['preserved']<=p['checks'] and
        p['scope']=='boot-native-FIFO-empty-not-SDU-count')
    if valid and version>=2:
        signals=_row(data,'RX_WAKE','signals irq','PCM')
        valid=bool(data.count(b'[AUDIOPCM] RX_WAKE ')==1 and signals and set(signals)=={'signals','irq'} and
                   type(signals['signals']) is int and p['deferred']<=signals['signals']<2**32 and signals['irq']==0)
    if valid and version>=3:
        wake=_row(data,'TX_WAKE','signals irq','PCM')
        valid=bool(data.count(b'[AUDIOPCM] TX_WAKE ')==1 and wake and wake['irq']==0 and
                   type(wake['signals']) is int and p['relay_deferred']+signals['signals']<=wake['signals']<2**32)
        if valid and version==4:
            valid=p['queued_deferred']+p['relay_deferred']+p['deferred']<=wake['signals']
    return dict(selected=True,record=p,observation_pass=valid,
        exercised=bool(valid and p['cleared']),stale_wake_skipped=bool(valid and p['empty_wakes']),
        scope='Boot wake accounting,not source-only counts/CPU/time benefit/SDU/RF proof',full_acceptance=False)


def relay_submit_counts(data):
    """Boot snapshot for the paired producer. No cause or time inferred.

    The bootstrap and each return from work_wait can kick at most once. A
    coalesced kick can run one preparation, counted on return. Discount all
    recorded preparations, all timeouts, bootstrap and one in-flight preparation.
    """
    wake='signals wakes timeouts posted executed coalesced context_errors errors submit_signals irq'
    w=_row(data,'TX_WAKE',wake,'PCM')
    p=_row(data,'SOURCE_PREPARE','version calls ready used irq','PCM')
    if not w or not p or any(not 0<=w[k]<2**32-1 for k in wake.split()) or not (
            w['irq']==w['errors']==w['context_errors']==p['irq']==0 and p['version']==1 and
            0<=p['used']<=p['ready']<=p['calls']<2**32-1 and w['submit_signals']<=w['signals'] and
            w['executed']<=w['posted'] and w['posted']+w['coalesced']<=1+w['wakes']+w['timeouts']):
        return None
    return dict(submit_signals=w['submit_signals'],wakes=w['wakes'],posted=w['posted'],
                timeouts=w['timeouts'],coalesced=w['coalesced'],prepare_calls=p['calls'],
                busy_event_lower_bound=max(0,w['coalesced']-w['timeouts']-p['calls']-2))


def relay_submit_observation(data,version=0):
    if type(version) is not int or version not in (0,1):raise ValueError('typed relay submit policy required')
    tag=b'[AUDIOPCM] RELAY_SUBMIT_WAKE '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    p=_row(data,'RELAY_SUBMIT_WAKE','version deferred restored irq','PCM')
    w=relay_submit_counts(data)
    valid=bool(data.count(tag)==1 and p and w and set(p)=={'version','deferred','restored','scope','irq'} and
        p['version']==1 and p['scope']=='boot-not-wakes-saved' and
        p['irq']==p['restored']==0 and 0<p['deferred']<=w['submit_signals'])
    return dict(selected=True,record=p,counts=w,observation_pass=valid,full_acceptance=False)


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


def after_llcp_policy(build):
    version=build.get('pcm_rx_after_llcp_version',0)
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed post-LLCP ingress revision required')
    timer=build.get('pcm_source_timer_version',0)
    if version and (not policy(build) or type(timer) is not int or timer not in (1,3)):
        raise ValueError('post-LLCP ingress requires retained timed BODY and RX wake drain')
    return version


def after_llcp_observation(data,parent,stream,epoch,version):
    tag=b'[AUDIOPCM] RX_AFTER_LLCP '
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed post-LLCP ingress revision required')
    if not version:
        return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    fields='version parent generation epoch checks ready runs accepted errors saturated budget irq'
    row=_row(data,'RX_AFTER_LLCP',fields,'PCM')
    valid=bool(data.count(tag)==1 and row and set(row)==set(fields.split())|{'scope'} and
        all(type(row[k]) is int and 0<=row[k]<2**32 for k in fields.split()) and
        (row['version'],row['parent'],row['generation'],row['epoch'],row['budget'])==(1,parent,stream,epoch,1) and
        row['errors']==row['saturated']==row['irq']==0 and
        row['accepted']<=row['runs']<=row['ready']<=row['checks'] and row['scope']=='timed-ingress-not-delivery')
    return dict(selected=True,record=row,observation_pass=valid,
        exercised=bool(valid and row['runs']),full_acceptance=False)


def source_after_llcp_policy(build):
    version=build.get('pcm_source_after_llcp_version',0)
    early=build.get('pcm_host_source_early_version',0)
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed post-LLCP source revision required')
    if version and (not after_llcp_policy(build) or type(early) is not int or early!=1):
        raise ValueError('post-LLCP source requires existing Host claim and post-LLCP RX ingress')
    return version


def source_after_llcp_observation(data,parent,version):
    tag=b'[AUDIOCTRL] SOURCE_AFTER_LLCP '
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed post-LLCP source revision required')
    if not version:
        return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    fields='version parent checks runs saturated irq'
    row=_row(data,'SOURCE_AFTER_LLCP',fields,'CTRL')
    valid=bool(data.count(tag)==1 and row and set(row)==set(fields.split())|{'scope'} and
        all(type(row[k]) is int and 0<=row[k]<2**32 for k in fields.split()) and
        (row['version'],row['parent'],row['saturated'],row['irq'])==(1,parent,0,0) and
        row['runs']<=row['checks'] and row['scope']=='guarded-host-poll')
    return dict(selected=True,record=row,observation_pass=valid,
        exercised=bool(valid and row['runs']),full_acceptance=False)


def check_auth_image(signed,version):
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed post-auth image revision required')
    for tag in (b'CYCLE_AUTH_CLAIM ',b'CYCLE_AUTH_SAMPLE '):
        if signed.count(tag)!=version or (version and tag+b'version=1 index=' not in signed):
            raise ValueError('post-auth image and selected record version disagree')


def source_after_auth_policy(build,signed=None):
    version=build.get('pcm_source_after_auth_version',0)
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed post-auth source revision required')
    if signed is not None:check_auth_image(signed,version)
    if not version:return 0
    required=dict(pcm_source_owner_version=1,pcm_host_source_claim_version=1,
        pcm_source_prepare_version=1,pcm_rx_last_good_version=2,pcm_rx_wake_drain_version=4,
        pcm_body_restart_version=1,pcm_host_wall_version=1,pcm_tx_cutoff_trace_version=1,
        pcm_host_deadline_defer_version=1)
    off=('pcm_relay_submit_defer_version','pcm_channel_tail_rx_version','pcm_claim_before_root_rx_version')
    if (source_after_llcp_policy(build)!=1 or build.get('pcm_secure_experiment') is not True or
        any(type(build.get(k)) is not int or build[k]!=v for k,v in required.items()) or
        any(type(build.get(k,0)) is not int or build.get(k,0)!=0 for k in off)):
        raise ValueError('post-auth claim requires the isolated secure retained Host comparison')
    return version


_AUTH_CLAIM='version index parent generation result checks blocked empty ready deferred taken calls accepted flushed errors saturated samples irq'
_AUTH_SAMPLE='version index parent generation slot post frame ticket due generated claimed submitted flush mask result status irq'


def _auth_claim_cycle(row,samples):
    if (row['result'] or row['errors'] or row['saturated'] or
        row['checks']!=row['blocked']+row['empty']+row['ready'] or
        row['ready']!=row['deferred']+row['taken'] or
        not len(samples)==row['samples']==min(row['taken'],2)):
        raise ValueError('post-auth partition or retained count')
    post=0
    frame=-1
    calls=accepted=flushed=0
    for slot,s in enumerate(samples):
        mask=s['mask']
        if not (s['slot']==slot and post<s['post'] and frame<s['frame'] and mask in (0,1,3,7) and
                0<s['due']<=s['generated']<=s['claimed'] and
                (s['claimed']<=s['submitted'] if mask else not s['submitted'] and s['result']<0) and
                (s['submitted']<=s['flush'] if mask==7 else not s['flush'] and not s['status']) and
                bool(s['ticket'])==(s['result']==0)):
            raise ValueError('post-auth sample order, phase or submit identity')
        post,frame=s['post'],s['frame']
        calls+=mask!=0
        accepted+=s['result']==0
        flushed+=mask==7
    # The unseen suffix must itself be feasible. A flush can return after a
    # failed submit, and a nonzero flush status is still a recorded return.
    remaining=row['taken']-len(samples)
    unseen_calls=row['calls']-calls
    if not (0<=unseen_calls<=remaining and 0<=row['accepted']-accepted<=unseen_calls and
            0<=row['flushed']-flushed<=unseen_calls):
        raise ValueError('post-auth prefix incompatible with totals')


def source_after_auth_observation(data,parent,stream,index,version):
    """Read one STOP from the whole boot, retaining the two claims in output order."""
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed post-auth source revision required')
    marker=b'CYCLE_AUTH_'
    if not version:
        return dict(selected=False,observation_pass=marker not in data,exercised=False,full_acceptance=False)
    groups={}
    result=dict(selected=True,record=None,samples=[],observation_pass=False,exercised=False,full_acceptance=False)
    try:
        if not (type(index) is int and index in (0,1) and
                all(type(x) is int and 0<x<2**32 for x in (parent,stream))):
            raise ValueError('invalid post-auth cycle selector')
        # Never filter by generation first: an orphan, torn line or stale sample
        # must not silently disappear when the other STOP is being inspected.
        prior=-1
        for line in data.splitlines(keepends=True):
            if marker not in line:continue
            claim=b'CYCLE_AUTH_CLAIM' in line
            tag,fields=('CYCLE_AUTH_CLAIM',_AUTH_CLAIM) if claim else ('CYCLE_AUTH_SAMPLE',_AUTH_SAMPLE)
            row=_row(line,tag,fields,'PCM') if len(line)<=512 else None
            if not row:raise ValueError('missing or malformed '+tag)
            # The firmware emits fixed decimal fields, including the final IRQ
            # marker and newline. _row alone also accepts unrelated text.
            wire=('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={row[k]}' for k in fields.split())).encode()
            if line not in (wire+b'\n',wire+b'\r\n'):
                raise ValueError('truncated or unexpected fields '+tag)
            for key,value in row.items():
                if key in ('result','status'):
                    valid=-(2**31)<=value<=0
                else:
                    valid=0<=value<(2**64 if key in ('due','generated','claimed','submitted','flush') else 2**32)
                if not valid:raise ValueError('invalid '+tag+' '+key)
            i=row['index']
            if row['version']!=1 or row['irq'] or row['parent']!=parent or not row['generation']:
                raise ValueError('post-auth owner, version or context')
            if claim:
                if i not in (0,1) or i<=prior or (prior>=0 and row['generation']<=groups[prior][0]['generation']):
                    raise ValueError('duplicate or stale post-auth cycle')
                groups[i]=(row,[])
                prior=i
            elif i not in groups or i!=prior or row['generation']!=groups[i][0]['generation'] or len(groups[i][1])>=2:
                raise ValueError('orphan or excess post-auth sample')
            else:
                groups[i][1].append(row)
        if index not in groups or groups[index][0]['generation']!=stream:
            raise ValueError('missing requested post-auth cycle')
        result['record'],result['samples']=groups[index]
        for row,samples in groups.values():_auth_claim_cycle(row,samples)
        result.update(observation_pass=True,exercised=bool(result['record']['taken']))
    except ValueError as exc:
        result['error']=str(exc)
    return result


def auth_cycles(data,parent,windows,version):
    """Do not credit a second generation from a previous STOP or a self-declared sample."""
    if not version:
        return source_after_auth_observation(data,parent,None,None,version)
    cycles=[source_after_auth_observation(data,parent,w['generation'],i,version)
            for i,w in enumerate(windows[:2])]
    valid=len(windows)==2 and all(w['parent']==parent and w['index']==i and
        w['valid']==w['frozen']==1 and (w['bytes'],w['period_us'])==(320,10000) and
        c['observation_pass'] and all(w['start_us']<=s['generated']<=s['claimed']<=w['end_us']
            for s in c['samples']) for i,(w,c) in enumerate(zip(windows,cycles)))
    return dict(selected=True,cycles=cycles,observation_pass=valid,
                exercised=valid and any(c['exercised'] for c in cycles),full_acceptance=False)


def channel_tail_policy(build):
    version=build.get('pcm_channel_tail_rx_version',0)
    if type(version) is not int or version not in (0,1) or version and not source_after_llcp_policy(build):
        raise ValueError('channel tail RX requires the typed post-LLCP source profile')
    return version


def channel_tail_observation(data,parent,version):
    tag=b'[AUDIOCTRL] CHANNEL_TAIL_RX '
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed channel tail RX revision required')
    if not version:
        return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    fields='version parent checks attempts saturated irq'
    row=_row(data,'CHANNEL_TAIL_RX',fields,'CTRL')
    valid=bool(data.count(tag)==1 and row and set(row)==set(fields.split())|{'scope'} and
        all(type(row[k]) is int and 0<=row[k]<2**32 for k in fields.split()) and
        (row['version'],row['parent'],row['saturated'],row['irq'])==(1,parent,0,0) and
        row['attempts']<=row['checks'] and row['scope']=='held-receive')
    return dict(selected=True,record=row,observation_pass=valid,
                exercised=bool(valid and row['attempts']),full_acceptance=False)


def linked_channel_tail_rx(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    control='ws63_audio_control_poll'
    checkpoint='pcm_channel_tail_rx'
    endpoint='audio_pcm_endpoint_service_channel_tail'
    held='audio_service_session_body_held_rx'
    layout=image_layout(build)
    selected=selected_functions(layout,assembly,(control,checkpoint,endpoint))
    calls=lambda fn,target:_sites(selected[fn]['instructions'],target)
    channel,tail,public=(calls(control,name) for name in
        ('audio_service_session_channel_poll',checkpoint,'audio_ws63_host_poll'))
    target,clock,rx=(calls(endpoint,name) for name in ('audio_ws63_host_next_receive','uapi_tcxo_get_us',held))
    checks=dict(channel_tail_before_public=len(channel)==len(tail)==len(public)==1 and channel[0]<tail[0]<public[0],
                one_endpoint_pass=len(calls(checkpoint,endpoint))==1,
                checks_fresh_target_before_held=len(target)==len(clock)==len(rx)==1 and target[0]<clock[0]<rx[0],
                no_new_ingress_or_public_poll=not any(calls(endpoint,name) for name in
                    ('audio_ws63_host_poll','audio_service_session_channel_poll_rx_entry',
                     'audio_service_session_body_task_service','audio_service_session_channel_poll')))
    if not all(checks.values()):
        raise ValueError('channel tail RX call witness '+repr(checks))
    return dict(checks=checks,elf_sha256=layout['elf_sha256'],scope='selected actual call edges',full_acceptance=False)


def _stream_auth_call(poll,auth,previous,gate,channel):
    """This secure profile also polls at stage 11 and at stages 12/13."""
    from wake_budget_evidence import _reachable
    checks=set(auth)
    if len(auth)!=len(checks) or len(checks)!=3:
        raise ValueError('expected streaming, confirmation and recheck auth calls '+repr(auth))
    candidates=[site for site in auth
                if _reachable(poll,previous,site,(checks-{site})|{gate,channel}) and
                _reachable(poll,site,gate,(checks-{site})|{previous,channel})]
    if len(candidates)!=1 or not _reachable(poll,gate,channel,checks|{previous}):
        raise ValueError('expected one auth checkpoint on the pre-CHANNEL path '+repr(candidates))
    return candidates[0]


def linked_after_auth(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites,logical_tail_sites
    control='ws63_audio_control_poll'
    gate='pcm_source_after_auth'
    endpoint='audio_pcm_endpoint_claim_after_auth'
    layout=image_layout(build)
    selected=selected_functions(layout,assembly,(control,gate,endpoint))
    poll=selected[control]['instructions']
    sites={name:_sites(poll,name) for name in ('pcm_source_after_llcp',gate,
        'audio_service_session_channel_poll')}
    auth,wrappers=logical_tail_sites(poll,'ws63_parent_auth_poll')
    for name in (endpoint,'pcm_priority_pass'):
        sites[name]=_sites(selected[gate]['instructions'],name)
    sites['ws63_native_work_auth_note']=_sites(selected[endpoint]['instructions'],'ws63_native_work_auth_note')
    if not all(len(v)==1 for v in sites.values()):
        raise ValueError('unresolved or duplicate post-auth call sites '+repr(sites))
    at={k:v[0] for k,v in sites.items()}
    at['ws63_parent_auth_poll']=_stream_auth_call(poll,auth,at['pcm_source_after_llcp'],
        at[gate],at['audio_service_session_channel_poll'])
    if not at[endpoint]<at['pcm_priority_pass']:
        raise ValueError('post-auth compiled call order '+repr(at))
    return dict(elf_sha256=layout['elf_sha256'],sites=at,auth_calls=auth,auth_wrappers=wrappers,
                scope='selected ELF call sites and local reachability only',
                full_acceptance=False)


def linked_after_llcp(assembly,build,*,source=False):
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    control='ws63_audio_control_poll'
    session='audio_service_session_rx_after_llcp'
    check='ws63_service_channel_poll_rx_after_llcp'
    entry='ws63_service_channel_poll_rx_entry'
    head='ws63_native_iob_rx_head_matches'
    source_gate='pcm_source_after_llcp'
    layout=image_layout(build)
    names=(control,session,check,entry,head)
    selected=selected_functions(layout,assembly,names+((source_gate,) if source else ()))
    calls=lambda fn,target:_sites(selected[fn]['instructions'],target)
    llcp,checkpoint,properties=(calls(control,target) for target in
        ('ws63_native_llcp_poll',session,'audio_service_properties_connections_poll'))
    ready,ingress=calls(check,head),calls(check,entry)
    checks=dict(ordered_control=len(llcp)==len(checkpoint)==len(properties)==1 and
                     llcp[0]<checkpoint[0]<properties[0],
        one_owned_session_call=len(calls(session,check))==1,
        matching_head_first=len(ready)==len(ingress)==1 and ready[0]<ingress[0],
        existing_bounded_receiver=len(calls(entry,'ws63_native_iob_poll_budget'))==1,
        no_extra_dispatch=not any(calls(fn,target) for fn in (session,check,head) for target in
            ('ws63_native_iob_poll','ws63_native_iob_poll_budget','audio_backend_poll_rx',
             'audio_periodic_poll_timed','ws63_native_work_notify_receive')))
    if source:
        gate=calls(control,source_gate)
        claim,flush=(calls(source_gate,target) for target in ('audio_pcm_endpoint_claim_prepared','pcm_priority_pass'))
        checks.update(source_after_ingress=len(checkpoint)==len(gate)==len(properties)==1 and
                          checkpoint[0]<gate[0]<properties[0],
                      source_uses_original_claim_flush=len(claim)==len(flush)==1 and claim[0]<flush[0])
    if not all(checks.values()):
        raise ValueError('post-LLCP ingress call witness '+repr(checks))
    return dict(checks=checks,elf_sha256=layout['elf_sha256'],scope='selected actual call edges',
        full_acceptance=False)
