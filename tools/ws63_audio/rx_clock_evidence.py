"""Offline parent-lifetime RX projection diagnostics. Never an RF/clock bound."""
from secure_pcm_evidence import _row


def observation(data,parent,*,version=1):
    if type(version) is not int or version not in (1,2):raise ValueError("typed RX clock trace revision1/2 required")
    from wake_budget_evidence import rows
    checks={};records=[];native=[];samples=[];causes=[];phases=[];all_native=[];all_samples=[]
    scope=_row(data,'RX_CLOCK_SCOPE','version parent attempts succeeded task_failed project_failed samples capacity overflow saturated initial_polls continuation irq','PCM')
    try:
        causes=rows(data,'RX_CLOCK_CAUSE','version parent stage class count irq')
        phases=rows(data,'RX_CLOCK_PHASE','version parent phase count irq')
        records=rows(data,'RX_CLOCK_FAILURE','version slot parent stream rx_epoch native_epoch sdu counter group base event sed_group host_us enqueue_before_us enqueue_after_us dequeued_us target fine stage task_result result sample_valid irq')
        native=rows(data,'RX_CLOCK_NATIVE','version slot parent phase valid time_valid span_over result before_us after_us reference latch_valid initial last polls requested irq')
        samples=rows(data,'RX_CLOCK_SAMPLE','version slot parent before_us after_us tick remote fine ref_generation ref_sequence ref_local ref_remote ref_fine ref_event ref_observed_us ref_interval ref_role irq')
        all_native=native;all_samples=samples
        native=[r for r in native if r.get('kind',0)==0];samples=[r for r in samples if r.get('kind',0)==0]
        checks['syntax']=True
    except ValueError:checks['syntax']=False
    checks['owner_and_policy']=bool(type(parent) is int and parent>0 and scope and scope['version']==version and
        scope['parent']==parent and scope['irq']==0 and scope.get('lifetime')=='parent' and scope['capacity']==4 and
        scope['initial_polls']==256 and scope['continuation']==int(version==2) and scope['saturated']==0 and all(
            type(v) is int and 0<=v<2**32 for k,v in scope.items() if k not in ('lifetime',)))
    checks['rows_owned']=all(r['version']==version and r['parent']==parent and r['irq']==0 for r in causes+phases+records+native+samples)
    checks['cause_dictionary']=len({(r['stage'],r['class']) for r in causes})==len(causes) and all(
        r['stage'] in (1,2) and 0<=r['class']<14 and 0<r['count']<2**32 for r in causes)
    checks['phase_dictionary']=len({r['phase'] for r in phases})==len(phases) and all(0<=r['phase']<6 and 0<r['count']<2**32 for r in phases)
    failed=scope['task_failed']+scope['project_failed'] if scope else -1
    checks['count_closure']=bool(scope and scope['attempts']==scope['succeeded']+failed and
        all(sum(r['count'] for r in causes if r['stage']==stage)==scope[key] for stage,key in ((1,'task_failed'),(2,'project_failed'))) and
        sum(r['count'] for r in phases)==failed and scope['samples']==min(4,failed) and scope['overflow']==max(0,failed-4))
    slots=list(range(min(4,max(0,failed))))
    checks['prefix_complete']=bool(scope and [r['slot'] for r in records]==slots and [r['slot'] for r in native]==slots and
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
    if version==2:
        budget=_budget(data,parent,scope,records,all_native,all_samples)
        extra['budget']=budget;checks['RX_budget_evidence']=budget['observation_pass']
    elif any(b'[AUDIOPCM] '+tag in data for tag in (b'RX_CLOCK_BUDGET ',b'RX_CLOCK_RESCUE ',b'RX_CLOCK_CONTINUATION ',b'RX_CLOCK_STOP ')) or any(r.get('kind',0)!=0 for r in all_native+all_samples):
        checks['undeclared_RX_budget']=False
    return dict(**extra,scope_record=scope,checks=checks,observation_pass=all(checks.values()),causes=causes,phases=phases,
        prefix=diagnoses,samples=samples,all_failure_details_complete=bool(scope and scope['overflow']==0 and all(checks.values())),
        scope='RX task-clock acquisition versus conditional projection; first4 failure metadata, parent lifetime. Not pure CPU time, clock error bound, RF or original watchdog site.',full_acceptance=False)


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
