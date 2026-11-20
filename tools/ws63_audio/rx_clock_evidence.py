"""Offline parent-lifetime RX projection diagnostics. Never an RF/clock bound."""
from secure_pcm_evidence import _row


def observation(data,parent):
    from wake_budget_evidence import rows
    checks={};records=[];native=[];samples=[];causes=[];phases=[]
    scope=_row(data,'RX_CLOCK_SCOPE','version parent attempts succeeded task_failed project_failed samples capacity overflow saturated initial_polls continuation irq','PCM')
    try:
        causes=rows(data,'RX_CLOCK_CAUSE','version parent stage class count irq')
        phases=rows(data,'RX_CLOCK_PHASE','version parent phase count irq')
        records=rows(data,'RX_CLOCK_FAILURE','version slot parent stream rx_epoch native_epoch sdu counter group base event sed_group host_us enqueue_before_us enqueue_after_us dequeued_us target fine stage task_result result sample_valid irq')
        native=rows(data,'RX_CLOCK_NATIVE','version slot parent phase valid time_valid span_over result before_us after_us reference latch_valid initial last polls requested irq')
        samples=rows(data,'RX_CLOCK_SAMPLE','version slot parent before_us after_us tick remote fine ref_generation ref_sequence ref_local ref_remote ref_fine ref_event ref_observed_us ref_interval ref_role irq')
        checks['syntax']=True
    except ValueError:checks['syntax']=False
    checks['owner_and_policy']=bool(type(parent) is int and parent>0 and scope and scope['version']==1 and
        scope['parent']==parent and scope['irq']==0 and scope.get('lifetime')=='parent' and scope['capacity']==4 and
        scope['initial_polls']==256 and scope['continuation']==0 and scope['saturated']==0 and all(
            type(v) is int and 0<=v<2**32 for k,v in scope.items() if k not in ('lifetime',)))
    checks['rows_owned']=all(r['version']==1 and r['parent']==parent and r['irq']==0 for r in causes+phases+records+native+samples)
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
        0<=r['polls']<=256 and 0<=r['initial']<2**32 and 0<=r['last']<2**32 and
        (not r['time_valid'] or 0<r['before_us']<=r['after_us']<2**64) and
        (not r['span_over'] or r['time_valid'] and r['after_us']-r['before_us']>1000) for r in native)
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
    return dict(scope_record=scope,checks=checks,observation_pass=all(checks.values()),causes=causes,phases=phases,
        prefix=diagnoses,samples=samples,all_failure_details_complete=bool(scope and scope['overflow']==0 and all(checks.values())),
        scope='RX task-clock acquisition versus conditional projection; first4 failure metadata, parent lifetime. Not pure CPU time, clock error bound, RF or original watchdog site.',full_acceptance=False)
