"""Six owning-Host wall-clock boundaries, never callee CPU or RF evidence."""
from secure_pcm_evidence import _row
from wake_budget_evidence import rows, r1_failure_observation, host_stage_observation


def due_guard_observation(data,parent,stream):
    failure=r1_failure_observation(data,parent,stream)
    stages=host_stage_observation(data,parent,stream)
    scope=_row(data,'DUE_GUARD_SCOPE','version parent generation started clock_errors saturated phases irq','PCM')
    checks=dict(scope=bool(scope and scope['version']==1 and scope['parent']==parent and scope['generation']==stream and
        scope['phases']==6 and scope['irq']==scope['clock_errors']==scope['saturated']==0 and
        scope.get('scope')=='owned-held-rx-wall-boundaries' and 0<=scope['started']<2**32),
        owned_r1=failure['observation_pass'],owned_stage=stages['observation_pass'],records=False)
    records=[];samples=[];errors=[]
    try:
        records=rows(data,'R1_DUE_GUARD','version slot serial steps active clock_error p1 p2 p3 p4 p5 p6 irq')
        fs=failure['records'].get('failures',[]);hs=failure['records'].get('hosts',[])
        ss=stages['records']
        if [s['slot'] for s in records]!=list(range(len(fs))) or len(hs)!=len(fs) or len(ss)!=len(fs):
            raise ValueError('missing, duplicate or unordered due guard slots')
        for g,f,h,s in zip(records,fs,hs,ss):
            p=[g['p'+str(i)] for i in range(1,7)]
            if not (all(0<=g[k]<2**32 for k in ('version','slot','serial','steps','active','clock_error','irq')) and
                g['version']==1 and g['irq']==0 and g['active'] in (0,1) and g['clock_error'] in (0,1) and
                all(0<=v<2**64 for v in p)):
                raise ValueError('invalid due guard types/ranges')
            if not g['active']:
                if any(p) or g['serial'] or g['steps'] or g['clock_error']:
                    raise ValueError('unavailable guard contains stale metadata')
            elif not (1<=g['steps']<=6 and 0<g['serial']<=scope['started'] and p[0]>0 and
                all(a<=b for a,b in zip(p[:g['steps']],p[1:g['steps']])) and
                not any(p[g['steps']:])):
                raise ValueError('invalid due guard prefix/clock/serial')
            # An active prefix can precede a saved older failure. Keep UNKNOWN;
            # never attach the nearest invocation or assume a same-SDU TX join.
            known=bool(g['active'] and g['steps']==6 and not g['clock_error'] and
                h['result']==0 and h['running']==1 and h['post']==s['post'] and s['stage'] and
                0<h['host_enter_us']<=s['begin_us']<=p[0]<=p[4]<=f['observed_us']<=p[5]<=h['captured_us'])
            durations=dict(query_and_admission=p[0]-s['begin_us'],native_control=p[1]-p[0],
                terminal=p[2]-p[1],security=p[3]-p[2],radio_and_parent=p[4]-p[3],
                periodic_and_callbacks=p[5]-p[4],periodic_to_failure=f['observed_us']-p[4]) if known else None
            samples.append(dict(slot=g['slot'],serial=g['serial'],association='same-active-guard' if known else 'UNKNOWN',
                intervals_us=durations,phase_us=p,failure_us=f['observed_us'],pure_cpu=False,
                root_cause_proven=False,same_frame_tx_association_proven=False))
        assigned=[g for g in records if g['active']]
        if any(a['serial']>b['serial'] for a,b in zip(assigned,assigned[1:])):
            raise ValueError('guard serial moved backwards')
        checks['records']=True
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='first4 R1 failures only; local TCXO guard wall intervals include IRQ/preemption and observer overhead; no CPU/RF/E2E or future bound',
        policy=scope,records=records,samples=samples,checks=checks,errors=errors,
        observation_pass=all(checks.values()) and not errors,exercised=any(s['association']=='same-active-guard' for s in samples),
        full_acceptance=False,physical_bound_verified=False)


def linked_due_guard(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites,logical_tail_sites
    names=('due_owned','due_guard_begin','due_guard_stamp','receive_failures','r1_failure_report')
    selected=selected_functions(image_layout(build),assembly,names)
    code={n:selected[n]['instructions'] for n in names}
    stamp_sites,outlines=logical_tail_sites(code['due_owned'],'due_guard_stamp')
    # GCC shares a return-value-saving prefix for four calls and enters its
    # already-proven straight-line suffix for the fifth void boundary. Accept
    # only a suffix of an independently bounded local wrapper, never arbitrary
    # fallthrough/data labels or a second unproven indirect target.
    import re
    owned=code['due_owned'];positions={a:i for i,(a,_,_) in enumerate(owned)}
    suffixes=[]
    for at,op,arg in owned:
        m=re.fullmatch(r'ra,([0-9a-f]+) <[^>]+>',arg)
        if op!='jal' or not m or at in stamp_sites:continue
        target=int(m[1],16)
        for w in outlines:
            if target not in positions or not w['start']<target<w['tail']:continue
            path=owned[positions[target]:positions[w['tail']]+1]
            if (path[-1][1] in ('j','j16','tail') and '<due_guard_stamp>' in path[-1][2] and
                all(o in ('mv','li','lw','lhu','lbu','addi','add','lui') and
                    v.split(',')[0] not in ('sp','ra') for _,o,v in path[:-1])):
                stamp_sites.append(at);suffixes.append(dict(call=at,start=target,tail=w['tail'],
                    proven_wrapper_start=w['start']));break
    stamp_sites.sort()
    def has_local_entry(at):
        i=positions[at]
        if not i or owned[i-1][1] not in ('j','j16','tail','ret','popret','jr'):return True
        return any(o in ('jal','jal16','j','j16') or o.startswith('b') for _,o,v in owned
            if (m:=re.search(r'([0-9a-f]+) <[^>]+>$',v)) and int(m[1],16)==at)
    checks=dict(one_begin=len(_sites(code['due_owned'],'due_guard_begin'))==1,
        five_stamp_boundaries=len(stamp_sites)==5 and all(has_local_entry(at) for at in stamp_sites),
        one_clock_per_stamp=len(_sites(code['due_guard_stamp'],'uapi_tcxo_get_us'))==1,
        begin_reuses_existing_clock=not _sites(code['due_guard_begin'],'uapi_tcxo_get_us'),
        metadata_no_alloc_print_or_indirect=not any(op=='jalr' or
            any(v in arg for v in ('alloc','printk','fsm_event','notify'))
            for n in ('due_guard_begin','due_guard_stamp') for _,op,arg in code[n]),
        quiet_report_no_live_clock=not _sites(code['r1_failure_report'],'uapi_tcxo_get_us'))
    if not all(checks.values()):raise ValueError('due guard link witness failed: '+repr(checks))
    return dict(checks=checks,stamp_sites=stamp_sites,outlines=outlines,suffixes=suffixes,
        scope='selected actual FUNC call-site witnesses; not complete control/data flow, context cost or WCET',full_acceptance=False)
