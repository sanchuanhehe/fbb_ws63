"""Offline parent-lifetime RX projection diagnostics. Never an RF/clock bound."""
from secure_pcm_evidence import _row


def observation(data,parent,*,version=1,pair_version=0,last_good_version=0):
    if type(version) is not int or version not in (1,2,3):raise ValueError("typed RX clock trace revision1/2/3 required")
    if type(pair_version) is not int or pair_version not in (0,1) or pair_version and version!=3:raise ValueError('typed raw pair diagnostic requires RX trace3')
    if type(last_good_version) is not int or last_good_version not in (0,1,2) or last_good_version and (version!=3 or pair_version!=1):raise ValueError('last-good requires explicit RX3/pair1')
    from wake_budget_evidence import rows
    checks={};records=[];native=[];providers=[];samples=[];causes=[];phases=[];all_native=[];all_samples=[]
    scope=_row(data,'RX_CLOCK_SCOPE','version parent attempts succeeded task_failed project_failed samples capacity overflow saturated initial_polls continuation irq','PCM')
    try:
        causes=rows(data,'RX_CLOCK_CAUSE','version parent stage class count irq')
        phases=rows(data,'RX_CLOCK_PHASE','version parent phase count irq')
        records=rows(data,'RX_CLOCK_FAILURE','version slot parent stream rx_epoch native_epoch sdu counter group base event sed_group host_us enqueue_before_us enqueue_after_us dequeued_us target fine stage task_result result sample_valid irq')
        native=rows(data,'RX_CLOCK_NATIVE','version slot parent phase valid time_valid span_over result before_us after_us reference latch_valid initial last polls requested irq')
        samples=rows(data,'RX_CLOCK_SAMPLE','version slot parent before_us after_us tick remote fine ref_generation ref_sequence ref_local ref_remote ref_fine ref_event ref_observed_us ref_interval ref_role irq')
        if version==3:providers=rows(data,'RX_CLOCK_PROVIDER',PROVIDER_FIELDS)
        all_native=native;all_samples=samples
        native=[r for r in native if r.get('kind',0)==0];samples=[r for r in samples if r.get('kind',0)==0]
        checks['syntax']=True
    except ValueError:checks['syntax']=False
    checks['owner_and_policy']=bool(type(parent) is int and parent>0 and scope and scope['version']==version and
        scope['parent']==parent and scope['irq']==0 and scope.get('lifetime')=='parent' and scope['capacity']==4 and
        scope['initial_polls']==(0 if version==3 else 256) and scope['continuation']==int(version==2) and scope['saturated']==0 and all(
            type(v) is int and 0<=v<2**32 for k,v in scope.items() if k not in ('lifetime',)))
    checks['rows_owned']=all(r['version']==version and r['parent']==parent and r['irq']==0 for r in causes+phases+records+native+samples)
    checks['cause_dictionary']=len({(r['stage'],r['class']) for r in causes})==len(causes) and all(
        r['stage'] in (1,2) and 0<=r['class']<14 and 0<r['count']<2**32 for r in causes)
    checks['phase_dictionary']=len({r['phase'] for r in phases})==len(phases) and all(0<=r['phase']<6 and 0<r['count']<2**32 for r in phases)
    failed=scope['task_failed']+scope['project_failed'] if scope else -1
    checks['count_closure']=bool(scope and scope['attempts']==scope['succeeded']+failed and
        all(sum(r['count'] for r in causes if r['stage']==stage)==scope[key] for stage,key in ((1,'task_failed'),(2,'project_failed'))) and
        (not phases if version==3 else sum(r['count'] for r in phases)==failed) and scope['samples']==min(4,failed) and scope['overflow']==max(0,failed-4))
    slots=list(range(min(4,max(0,failed))))
    checks['prefix_complete']=bool(scope and [r['slot'] for r in records]==slots and [r['slot'] for r in (providers if version==3 else native)]==slots and
        [r['slot'] for r in samples]==[r['slot'] for r in records if r['sample_valid']==1])
    checks['prefix_valid']=all(0<r['stream']<2**32 and 0<r['rx_epoch']<2**32 and 0<r['native_epoch']<2**32 and
        0<=r['sdu']<2**39 and 0<=r['counter']<2**39 and 0<=r['group']<2**39 and 0<=r['base']<2**39 and
        0<=r['event']<2**16 and 0<=r['sed_group']<2**16 and 0<=r['target']<2**30 and 0<=r['fine']<125 and
        r['stage'] in (1,2) and r['sample_valid']==int(r['stage']==2) and r['result']!=0 and
        ((r['task_result']==0) if r['stage']==2 else r['task_result']==r['result']) for r in records)
    checks['native_valid']=all(r['phase'] in range(6) and all(r[k] in (0,1) for k in ('valid','time_valid','span_over','latch_valid','requested')) and
        0<=r['polls']<=(4096 if version==2 else 256) and 0<=r['initial']<2**32 and 0<=r['last']<2**32 and
        (not r['time_valid'] or 0<r['before_us']<=r['after_us']<2**64) and
        (not r['span_over'] or r['time_valid'] and r['after_us']-r['before_us']>1000) for r in all_native)
    result_class={-4:0,-5:1,-6:2,-3:3,-8:4,-7:5,-10:6,-12:7,-1:8,-2:9,-11:10,-13:11,-15:13}
    checks['prefix_cause_join']=all(sum(result_class.get(r['result'],12)==c['class'] and r['stage']==c['stage'] for r in records)<=c['count'] for c in causes) and all(
        any(c['stage']==r['stage'] and c['class']==result_class.get(r['result'],12) for c in causes) for r in records)
    checks['native_result_join']=all(not c['valid'] or c['result']==r['task_result'] for r,c in zip(records,native))
    diagnoses=[]
    for record,capture in zip(records,native):
        reason='UNKNOWN'
        if record['stage']==2:reason='conditional_projection'
        elif capture['valid']:
            reason={1:'parent_reference',2:'latch_unclassified',3:'sample_bracket',4:'reference_transform'}.get(capture['phase'],'UNKNOWN')
            if capture['phase']==2 and capture['latch_valid']:
                if capture['initial']&(1<<31) and not capture['requested'] and capture['polls']==0:reason='latch_initial_busy'
                elif capture['requested'] and capture['polls']==256 and capture['last']&(1<<31):reason='latch_256_poll_pending'
        diagnoses.append(dict(slot=record['slot'],reason=reason,record=record,capture=capture))
    extra={}
    if version==3:
        copy=_provider(data,parent,scope,records,providers,samples)
        extra['provider']=copy;checks['RX_copy_evidence']=copy['observation_pass']
        diagnoses=[dict(slot=p['slot'],reason=('conditional_projection' if r['stage']==2 else PROVIDER_REASONS[p['reason']]),record=r,provider=p) for r,p in zip(records,providers) if p['reason'] in range(7)]
    if pair_version:
        rejected=_pair_rejections(data,parent,scope,providers)
        extra['pair_rejections']=rejected;checks['raw_pair_evidence']=rejected['observation_pass']
    elif b'[AUDIOPCM] RX_PAIR_REJECT ' in data:checks['undeclared_pair_diagnostic']=False
    if last_good_version:
        retained=_retention(data,parent,scope)
        extra['retention']=retained;checks['last_good_evidence']=retained['observation_pass']
    elif any(b'[AUDIOPCM] '+tag in data for tag in (b'RX_RETAIN_SCOPE ',b'RX_RETAIN_CAUSE ',b'RX_RETAIN_POINT ')):
        checks['undeclared_last_good']=False
    if version==2:
        budget=_budget(data,parent,scope,records,all_native,all_samples)
        extra['budget']=budget;checks['RX_budget_evidence']=budget['observation_pass']
    elif any(b'[AUDIOPCM] '+tag in data for tag in (b'RX_CLOCK_BUDGET ',b'RX_CLOCK_RESCUE ',b'RX_CLOCK_CONTINUATION ',b'RX_CLOCK_STOP ')) or any(r.get('kind',0)!=0 for r in all_native+all_samples):
        checks['undeclared_RX_budget']=False
    return dict(**extra,scope_record=scope,checks=checks,observation_pass=all(checks.values()),causes=causes,phases=phases,
        prefix=diagnoses,samples=samples,all_failure_details_complete=bool(scope and scope['overflow']==0 and all(checks.values())),
        scope='RX task-clock acquisition versus conditional projection; first4 failure metadata, parent lifetime. Not pure CPU time, clock error bound, RF or original watchdog site.',full_acceptance=False)


def _retention(data,parent,clock_scope):
    from wake_budget_evidence import rows
    header='version parent considered usable projection_failed samples omitted saturated capacity age_limit_us span_limit_us physical_bound_verified irq'
    fields='version slot parent stream counter projection_result retained consistent valid reason now_us before_us after_us local sequence reference current_reference reference_generation reference_observed_us condition bad_before_us bad_after_us bad_coarse bad_seen bad_sequence irq'
    q=_row(data,'RX_RETAIN_SCOPE',header,'PCM')
    provider=_row(data,'RX_PROVIDER_SCOPE','version parent calls usable empty reference age pair project admission irq','PCM')
    causes=[];points=[];checks={}
    try:
        causes=rows(data,'RX_RETAIN_CAUSE','version parent reason count irq')
        points=rows(data,'RX_RETAIN_POINT',fields)
        checks['syntax']=True
    except ValueError:checks['syntax']=False
    checks['header']=bool(q and all(type(v) is int and 0<=v<2**32-1 for v in q.values()) and
        q['version']==1 and q['parent']==parent and q['capacity']==2 and q['saturated']==q['irq']==q['physical_bound_verified']==0 and
        (q['age_limit_us'],q['span_limit_us'])==(15000,1000))
    counts={c['reason']:c['count'] for c in causes}
    checks['causes']=len(counts)==len(causes) and all(c['version']==1 and c['parent']==parent and c['irq']==0 and
        c['reason'] in range(7) and type(c['count']) is int and 0<c['count']<2**32-1 for c in causes)
    checks['closure']=bool(q and clock_scope and provider and provider['version']==1 and provider['parent']==parent and provider['irq']==0 and q['considered']==sum(counts.values())<=clock_scope['attempts'] and
        q['usable']==counts.get(0,0) and q['usable']<=clock_scope['succeeded']+clock_scope['project_failed'] and
        q['projection_failed']<=min(q['usable'],clock_scope['project_failed']) and
        q['samples']==min(2,q['usable']) and q['omitted']==max(0,q['usable']-2) and
        all(counts.get(n,0)<=provider[name] for n,name in enumerate(('usable','empty','reference','age','pair','project','admission'))))
    checks['prefix']=bool(q and [p['slot'] for p in points]==list(range(q['samples'])) and
        len({(p['stream'],p['counter']) for p in points})==len(points) and
        sum(p['projection_result']!=0 for p in points)<=q['projection_failed'])
    details=[]
    for p in points:
        valid=(all(type(v) is int and (-128 if k=='projection_result' else 0)<=v<(1 if k=='projection_result' else 2**64) for k,v in p.items()) and
            p['version']==1 and p['parent']==p['reference_generation']==parent and p['irq']==p['reason']==0 and
            p['retained']==p['consistent']==p['valid']==1 and 0<p['stream']<2**32 and p['condition']==3 and
            0<p['sequence']==p['bad_sequence']<=p['bad_seen']<2**32 and
            0<p['reference']==p['current_reference']<2**32 and p['local']<2**30 and p['bad_coarse']<2**30 and
            0<p['reference_observed_us']<=p['before_us']<=p['after_us']<=p['bad_before_us']<p['bad_after_us']<=p['now_us'] and
            p['after_us']-p['before_us']<=1000 and p['bad_after_us']-p['bad_before_us']>1000 and
            p['now_us']-p['after_us']<=15000 and p['now_us']-p['reference_observed_us']<=100000)
        delta=(p['bad_coarse']-p['local'])&((1<<30)-1)
        low=max(0,delta*125-125);high=delta*125+p['after_us']-p['before_us']+125
        valid=valid and delta<=129 and low<=p['bad_after_us']-p['before_us'] and high>=p['bad_before_us']-p['before_us']
        details.append(dict(record=p,coarse_delta=delta,necessary_interval_overlap=valid))
    checks['original_guard_and_continuity']=all(p['necessary_interval_overlap'] for p in details)
    return dict(checks=checks,record=q,causes=causes,prefix=details,observation_pass=all(checks.values()),
        exercised=bool(q and q['usable']),all_usable_details_complete=bool(q and not q['omitted'] and all(checks.values())),
        scope='Only old valid Controller sample after SPAN; necessary continuity, same reference and original age checks. Not a new timestamp, physical error bound, formal PCM delivery or quality waiver.',full_acceptance=False)


POINT_FIELDS='version slot parent stream rx_epoch native_epoch sdu counter group base event sed_group host_us enqueue_before_us enqueue_after_us dequeued_us target fine stage task_result result sample_valid irq'
CONT_FIELDS='version kind slot parent stream counter valid stop checked_us busy256 checks ready post_reads irq'


def _budget(data,parent,scope,failures,captures,samples):
    from wake_budget_evidence import rows,clock_continuation_check
    from rx_identity_evidence import conditional_task_window
    checks={};rescues=[];cont=[];stops=[];details=[];transactions=[]
    policy=_row(data,'RX_CLOCK_BUDGET','version parent calls continued completed usable samples capacity omitted acquisition_us initial_polls hard_polls irq','PCM')
    try:
        rescues=rows(data,'RX_CLOCK_RESCUE',POINT_FIELDS)
        cont=rows(data,'RX_CLOCK_CONTINUATION',CONT_FIELDS)
        stops=rows(data,'RX_CLOCK_STOP','version parent stop count irq')
        checks['syntax']=True
    except ValueError:checks['syntax']=False
    checks['scope']=bool(scope and policy and policy['version']==1 and policy['parent']==parent and policy['irq']==0 and
        policy['capacity']==2 and policy['acquisition_us']==1000 and policy['initial_polls']==256 and policy['hard_polls']==4096 and
        all(type(v) is int and 0<=v<2**32 for v in policy.values()) and policy['calls']==scope['attempts'] and
        len({r['stop'] for r in stops})==len(stops) and all(r['version']==1 and r['parent']==parent and r['irq']==0 and 1<=r['stop']<=5 and 0<r['count']<2**32 for r in stops))
    count={r['stop']:r['count'] for r in stops}
    checks['counter_closure']=bool(policy and policy['continued']==sum(count.values())<=policy['calls'] and
        policy['completed']==count.get(1,0)+count.get(5,0) and policy['usable']<=count.get(1,0) and
        policy['samples']==min(2,policy['usable']) and policy['omitted']==max(0,policy['usable']-2))
    points={(0,r['slot']):r for r in failures}|{(1,r['slot']):r for r in rescues}
    def owned(r):return r['version']==2 and r['parent']==parent and r['irq']==0
    keys=lambda items:[(r.get('kind',0),r['slot']) for r in items]
    checks['point_identity']=all(owned(r) for r in rescues+captures+samples+cont) and all(r.get('kind',0) in (0,1) for r in captures+samples+cont)
    checks['prefix_complete']=bool(policy and [r['slot'] for r in rescues]==list(range(min(2,policy['usable']))) and
        len(set(keys(captures)))==len(captures) and set(keys(captures))==set(points) and
        len(set(keys(cont)))==len(cont) and set(keys(cont))==set(points) and
        len(set(keys(samples)))==len(samples) and set(keys(samples))=={key for key,r in points.items() if r['sample_valid']==1})
    checks['rescues_are_clock_usable']=all(r['stage']==2 and r['task_result']==0 and r['sample_valid']==1 and
        0<r['stream']<2**32 and 0<r['rx_epoch']<2**32 and 0<r['native_epoch']<2**32 and
        all(0<=r[k]<2**39 for k in ('sdu','counter','group','base')) for r in rescues)
    try:
        cap={key:r for key,r in zip(keys(captures),captures)};sm={key:r for key,r in zip(keys(samples),samples)}
        for d in cont:
            key=(d['kind'],d['slot']);p=points[key];c=cap[key]
            if d['stream']!=p['stream'] or d['counter']!=p['counter']:raise ValueError('RX identity differs')
            # Reuse the versioned native transaction checker. The generic
            # equality token is this RX counter, NOT an application TX ticket.
            cc=dict(c,ticket=p['counter']);dd=dict(d,generation=p['stream'],ticket=p['counter'])
            reason=clock_continuation_check(cc,dd,d['kind'],parent,p['stream'],True)
            transactions.append(dict(kind=d['kind'],slot=d['slot'],stream=d['stream'],counter=d['counter'],reason=reason,record=d))
            if d['kind']==1:
                if not c['valid'] or not c['time_valid'] or c['span_over']:raise ValueError('invalid successful bracket')
                if reason!='CONTINUATION_COMPLETE' or c['phase']!=5 or c['result']!=0:raise ValueError('not a usable continued clock')
                a=sm[key]
                if (a['ref_generation']!=parent or a['ref_sequence']!=c['reference'] or a['tick']!=(c['last']&((1<<30)-1)) or
                    (a['before_us'],a['after_us'])!=(c['before_us'],c['after_us'])):raise ValueError('different sample')
                window=conditional_task_window(dict(a,local_tick=a['tick'],remote_fine=a['fine']),
                    dict(sequence=a['ref_sequence'],event=a['ref_event'],remote=a['ref_remote'],local=a['ref_local'],fine=a['ref_fine'],interval=a['ref_interval'],observed_us=a['ref_observed_us'],role=a['ref_role']),p['target'],p['fine'])
                details.append(dict(identity=p,capture=c,continuation=d,sample=a,conditional_window=window))
        # The two prefix dictionaries can overlap at one failed projection;
        # don't count a repeated physical attempt twice against stop totals.
        distinct={ (d['stream'],d['counter'],cap[(d['kind'],d['slot'])]['before_us']):d for d in cont if d['valid'] }
        if any(sum(d['stop']==stop for d in distinct.values())>count.get(stop,0) for stop in range(1,6)):raise ValueError('prefix exceeds aggregate')
        checks['same_request_and_final_read']=True
    except (ValueError,KeyError):checks['same_request_and_final_read']=False
    return dict(checks=checks,observation_pass=all(checks.values()),record=policy,stops=stops,rescues=details,transactions=transactions,
        all_rescue_details_complete=bool(policy and policy['omitted']==0 and all(checks.values())),
        scope='Same RX latch transaction only. Usable clock is not media acceptance, calibrated timing, RF or whole-IRQ bound.',full_acceptance=False)


PROVIDER_FIELDS='version slot parent stream counter result reason valid now_us before_us after_us sequence reference current_reference local seen stored invalid irq'


def _pair_rejections(data,parent,scope,providers):
    """Only the existing first4 query failures; never all ISR rejections/RF."""
    from wake_budget_evidence import rows
    checks={};items=[];details=[]
    try:
        items=rows(data,'RX_PAIR_REJECT','version slot parent stream counter condition seen sequence coarse before_us after_us irq')
        checks['syntax']=True
    except ValueError:checks['syntax']=False
    selected=[p for p in providers if p['reason']==4]
    checks['prefix_complete']=[r['slot'] for r in items]==[p['slot'] for p in selected]
    labels={1:'zero_before',2:'reversed_pair',3:'span_over_1000us',4:'coarse_outside_30bit',5:'sequence_exhausted'}
    checks['identity_and_first_predicate']=True
    for r,p in zip(items,selected):
        valid=(all(type(v) is int and 0<=v<2**64 for v in r.values()) and
            r['version']==1 and r['parent']==parent and r['irq']==0 and
            all(r[k]==p[k] for k in ('slot','stream','counter','seen','sequence')) and
            all(r[k]<2**32 for k in ('coarse','seen','sequence','condition')) and
            p['valid']==0 and p['result']==-4 and p['before_us']==p['after_us']==p['local']==0)
        before,after=r['before_us'],r['after_us']
        condition=(1 if not before else 2 if after<before else 3 if after-before>1000 else
            4 if r['coarse']>=2**30 else 5 if r['sequence']==2**32-1 else 0)
        valid=valid and condition==r['condition'] and condition in labels
        checks['identity_and_first_predicate'] &= valid
        details.append(dict(record=r,reason=labels.get(condition,'UNKNOWN'),predicate_verified=valid))
    checks['counter_bound']=bool(scope and len(items)<=scope['task_failed'] and len(items)<=4)
    return dict(checks=checks,observation_pass=all(checks.values()),prefix=details,
        scope='Original ISR inputs at latest rejected publication copied into first4 failed RX queries. Not all producer rejections, not a usable sample or calibrated clock bound.',full_acceptance=False)
PROVIDER_REASONS=('usable','empty','reference','age','pair','project','admission')

def _provider(data,parent,scope,points,providers,samples):
    checks={};details=[]
    policy=_row(data,'RX_PROVIDER_SCOPE','version parent calls usable empty reference age pair project admission max_age_us max_span_us age_limit_us span_limit_us Host_latch fallback bound_verified irq','PCM')
    checks['policy']=bool(policy and policy['version']==1 and policy['parent']==parent and policy['irq']==0 and
        all(type(v) is int and 0<=v<2**64 for v in policy.values()) and
        policy['Host_latch']==policy['fallback']==policy['bound_verified']==0 and
        policy['age_limit_us']==15000 and policy['span_limit_us']==1000 and
        policy['max_age_us']<=15000 and policy['max_span_us']<=1000 and
        (policy['usable'] or policy['max_age_us']==policy['max_span_us']==0))
    checks['closure']=bool(scope and policy and policy['calls']==scope['attempts']==sum(policy[k] for k in PROVIDER_REASONS) and
        policy['usable']==scope['succeeded']+scope['project_failed'] and
        scope['task_failed']==sum(policy[k] for k in PROVIDER_REASONS[1:]))
    checks['no_host_or_mixed_provider_records']=not any(b'[AUDIOPCM] '+tag in data for tag in
        (b'RX_CLOCK_NATIVE ',b'RX_CLOCK_PHASE ',b'CONTROLLER_CLOCK_SCOPE ',b'CONTROLLER_CLOCK ',b'RX_CLOCK_BUDGET '))
    checks['prefix_identity']=len(providers)==len(points) and all(p['version']==1 and p['parent']==parent and p['irq']==0 and
        all(type(v) is int and (-(1<<31)<=v<(1<<31) if k=='result' else 0<=v<2**64) for k,v in p.items()) and
        p['slot']==r['slot'] and p['stream']==r['stream'] and p['counter']==r['counter'] and p['result']==r['task_result'] and
        p['reason'] in range(7) and p['valid'] in (0,1) and bool(p['valid'])==(p['reason']==0)==(p['result']==0) and
        p['stored']+p['invalid']==p['seen'] and p['sequence']<=p['stored'] and p['local']<2**30
        for r,p in zip(points,providers))
    checks['prefix_aggregate']=bool(policy and all(sum(p['reason']==n for p in providers)<=policy[key] for n,key in enumerate(PROVIDER_REASONS)))
    try:
        sm={r['slot']:r for r in samples}
        for r,p in zip(points,providers):
            if not p['valid']:continue
            if not (0<p['before_us']<=p['after_us']<=p['now_us'] and p['sequence'] and p['reference']==p['current_reference']>0 and
                p['now_us']-p['after_us']<=policy['max_age_us']<=15000 and
                p['after_us']-p['before_us']<=policy['max_span_us']<=1000):raise ValueError('copy bracket/age/reference')
            a=sm[r['slot']]
            if (a.get('kind',0)!=0 or a['ref_generation']!=parent or a['ref_sequence']!=p['reference'] or a['tick']!=p['local'] or
                (a['before_us'],a['after_us'])!=(p['before_us'],p['after_us'])):raise ValueError('copy sample join')
            if (not 0<a['ref_observed_us']<=a['before_us'] or p['now_us']-a['ref_observed_us']>100000 or
                any(not 0<=a[k]<2**30 for k in ('tick','remote','ref_local','ref_remote')) or
                any(not 0<=a[k]<125 for k in ('fine','ref_fine')) or a['ref_role'] not in (0,1) or
                not 0<a['ref_interval']<2**16 or not 0<=a['ref_event']<2**16):raise ValueError('invalid copied reference fields')
            window=None  # result is explicitly projection failure; positive RX windows checked separately
            # Only failed projections are sampled here: preserve invalid model
            # evidence as a failure, don't require it to reconstruct successfully.
            details.append(dict(identity=r,provider=p,sample=a,conditional_window=window))
        checks['sample_join']=True
    except (KeyError,TypeError,ValueError):checks['sample_join']=False
    return dict(record=policy,checks=checks,observation_pass=all(checks.values()),points=providers,details=details,
        scope='RX-only actual Controller copy query, strict current reference; no Host fallback. Failure prefix only; successful RX samples use RX_IDENTITY. Not physical calibration or RF.',full_acceptance=False)
