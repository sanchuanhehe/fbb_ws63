"""Already-projected group continuity, offline; not physical drift/calibration."""
from secure_pcm_evidence import _row
from wake_budget_evidence import rows
from rx_identity_evidence import conditional_task_window

SCOPE='version parent stream active attempts compared failed saturated records capacity distinct omitted bad_ticket bad_result physical_bound irq'
BASE='version parent stream counter tick earliest_us latest_us group_ticks irq'
POINT='version slot parent stream ticket counter tick earliest_us latest_us expected_earliest_us expected_latest_us lower_us upper_us phase_us generated_us receipt_before_us receipt_after_us observed_us irq'
SAMPLE='version slot parent stream ticket before_us after_us local remote fine reference_parent sequence event ref_local ref_remote ref_fine interval ref_observed_us role irq'


def placement_observation(data,parent,stream,version=0):
    """Explicit build selection only; the old continuity evidence is unchanged."""
    if type(version) is not int or version not in (0,1):raise ValueError('typed source trace placement0/1 required')
    prefix=b'[AUDIOPCM] SOURCE_CLOCK_PLACEMENT '
    if not version:return dict(selected=False,observation_pass=prefix not in data,full_acceptance=False)
    q=_row(data,'SOURCE_CLOCK_PLACEMENT','version parent stream deferred irq','PCM')
    valid=bool(q and data.count(prefix)==1 and set(q)=={'version','parent','stream','deferred','scope','irq'} and
        q['version']==q['deferred']==1 and q['parent']==parent and q['stream']==stream and q['irq']==0 and
        q['scope']=='after-native-result-metadata')
    return dict(selected=True,record=q,observation_pass=valid,
        scope='declared diagnostic placement,not CPU saving,deadline/air/media or full CFG proof',full_acceptance=False)


def compare(base,point):
    if any(type(base.get(k)) is not int for k in ('counter','tick','earliest_us','latest_us','group_ticks')) or any(type(point.get(k)) is not int for k in ('counter','tick','earliest_us','latest_us')):
        raise ValueError('typed already-projected points required')
    if any(not 0<=p['counter']<2**39 or not 0<=p['tick']<2**30 or not 0<p['earliest_us']<=p['latest_us']<2**64 for p in (base,point)):
        raise ValueError('bounded group/time points required')
    ticks=base['group_ticks'];n=(point['counter']-base['counter'])*ticks
    if not 0<ticks<65536 or point['counter']<base['counter']:raise ValueError('ordered same-axis group counters required')
    phase=(point['tick']-base['tick']-n)%(2**30)
    if phase>=2**29:phase-=2**30
    if abs(phase)>=ticks:raise ValueError('unsupported whole-group phase change')
    delta=(n+phase)*125;low=base['earliest_us']+delta;high=base['latest_us']+delta
    if not 0<low<=high<2**64:raise ValueError('nominal group extrapolation outside TCXO range')
    return dict(expected_earliest_us=low,expected_latest_us=high,lower_us=point['earliest_us']-high,
        upper_us=point['latest_us']-low,phase_us=phase*125)


def sample_window(s,target):
    c=dict(before_us=s['before_us'],after_us=s['after_us'],local_tick=s['local'],remote=s['remote'],remote_fine=s['fine'])
    r=dict(sequence=s['sequence'],event=s['event'],local=s['ref_local'],remote=s['ref_remote'],fine=s['ref_fine'],interval=s['interval'],observed_us=s['ref_observed_us'],role=s['role'])
    return conditional_task_window(c,r,target)


def observation(data,parent,stream,version=0):
    if type(version) is not int or version not in (0,1):raise ValueError('typed source-clock diagnostic0/1 required')
    markers=(b'SOURCE_CLOCK_SCOPE ',b'SOURCE_CLOCK_BASE ',b'SOURCE_CLOCK_POINT ',b'SOURCE_CLOCK_SAMPLE ')
    present=any(b'[AUDIOPCM] '+m in data for m in markers)
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    checks={};scope=base=None;points=[];samples=[];errors=[]
    try:
        scope=_row(data,'SOURCE_CLOCK_SCOPE',SCOPE,'PCM');base=_row(data,'SOURCE_CLOCK_BASE',BASE,'PCM')
        points=rows(data,'SOURCE_CLOCK_POINT',POINT);samples=rows(data,'SOURCE_CLOCK_SAMPLE',SAMPLE)
        if not(scope and base):raise ValueError('missing source clock scope/base')
        checks['unique_scope']=data.count(b'[AUDIOPCM] SOURCE_CLOCK_SCOPE ')==data.count(b'[AUDIOPCM] SOURCE_CLOCK_BASE ')==1
        checks['owner']=all(r['version']==1 and r['parent']==parent and r['stream']==stream and r['irq']==0 for r in [scope,base,*points,*samples])
        receipt=_row(data,'SERVICE_SDU_RECEIPT_SCOPE','parent stream assigned','PCM')
        checks['count_closure']=scope['active']==1 and scope['physical_bound']==scope['failed']==scope['saturated']==0 and scope['attempts']==scope['compared']>0 and receipt and receipt['parent']==parent and receipt['stream']==stream and receipt['assigned']==scope['attempts'] and scope['bad_ticket']==scope['bad_result']==0
        checks['bounded_records']=scope['records']==scope['capacity']==3 and [p['slot'] for p in points]==[0,1,2] and [s['slot'] for s in samples]==[0,1,2] and scope['distinct']==len({p['ticket'] for p in points}) and scope['omitted']==scope['compared']-scope['distinct']>=0 and scope.get('scope')=='last-source-stream-projected-groups'
        origin=next((r for r in rows(data,'SERVICE_T_WINDOW','kind counter group earliest_us latest_us') if r['kind']==1),None)
        checks['actual_origin_point']=bool(origin and all(base[k]==origin[t] for k,t in (('counter','counter'),('tick','group'),('earliest_us','earliest_us'),('latest_us','latest_us'))))
        valid=True
        for p,s in zip(points,samples):
            valid &= p['ticket']==s['ticket'] and 0<p['ticket']<2**32 and 0<=p['counter']<2**39 and 0<=p['tick']<2**30 and s['reference_parent']==parent
            expected=compare(base,p);window=sample_window(s,p['tick'])
            valid &= all(p[k]==v for k,v in expected.items()) and p['earliest_us']==window['earliest_us'] and p['latest_us']==window['latest_us'] and 0<p['generated_us']<=p['receipt_before_us']<=p['receipt_after_us']<=p['observed_us']<2**64 and s['after_us']<=p['observed_us']
        checks['independent_points']=bool(valid and len(points)==len(samples)==3)
        checks['extrema_latest']=len(points)==3 and points[0]['lower_us']==min(p['lower_us'] for p in points) and points[1]['upper_us']==max(p['upper_us'] for p in points) and points[2]['ticket']==max(p['ticket'] for p in points)
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e));checks['syntax']=False
    return dict(selected=True,checks=checks,scope_record=scope,base=base,points=points,samples=samples,errors=errors,
        observation_pass=all(checks.values()),scope='Retained last source stream: difference of already projected group windows, normal sub-group phase accounted. Extremal/latest snapshots only, no full trajectory, physical drift/clock-error bound or E2E calibration.',full_acceptance=False)


def linked(assembly,build):
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('ws63_service_timing_submit','source_clock_observe','audio_iob_collect_compare')
    layout=image_layout(build);actual=[]
    for n in names:
        matches=[f['name'] for f in layout['functions'] if f['name']==n or f['name'].startswith(n+'.constprop.')]
        if len(matches)!=1:raise ValueError('one sized source-clock FUNC/constprop required: '+n)
        actual.append(matches[0])
    selected=selected_functions(layout,assembly,actual)
    chosen={n:selected[a] for n,a in zip(names,actual)};b={k:v['instructions'] for k,v in chosen.items()}
    checks=dict(actual_TX_assignment_observed=len(_sites(b[names[0]],actual[1]))==1,
        existing_projection_difference=len(_sites(b[names[1]],actual[2]))==1,
        no_extra_clock_queue_or_callback=not any(re.search(r'<[^>]*(?:tcxo|clock_latch|task_clock|task_project|printk|alloc|notify|callback)[^>]*>',a) for n in names[1:] for _,op,a in b[n] if op in ('jal','jal16','call','j','j16','tail')))
    if not all(checks.values()):raise ValueError('source clock link witnesses: '+repr(checks))
    return dict(checks=checks,selected=chosen,scope='Sized FUNC calls only; not complete CFG/projection correctness/calibration/WCET or media success',full_acceptance=False)


def arm_observation(data,parent,stream,version=0):
    """Endpoint-lifetime wake-selection ledger, not PCM or timer firing proof."""
    if type(version) is not int or version not in (0,1):raise ValueError('typed deferred-arm revision0/1 required')
    present=b'[AUDIOPCM] SOURCE_ARM_DEFER ' in data
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    checks={};r=None;errors=[]
    try:
        r=_row(data,'SOURCE_ARM_DEFER','version parent generation deferred settled cancelled invalid saturated pending before_flush irq','PCM')
        priority=_row(data,'SOURCE_PRIORITY','parent generation runs','PCM')
        post=_row(data,'POST_FLUSH_REARM','parent generation accepted gated errors saturated','PCM')
        if not r or not priority or not post:raise ValueError('missing original priority/post-flush or deferred wake ledger')
        checks['unique_owner']=data.count(b'[AUDIOPCM] SOURCE_ARM_DEFER ')==1 and r['version']==1 and r['parent']==priority['parent']==post['parent']==parent and r['generation']==priority['generation']==post['generation']==stream and r['irq']==0 and r.get('scope')=='endpoint-lifetime-next-wake-only'
        checks['bounded_ledger']=all(type(v) is int and 0<=v<2**32 for k,v in r.items() if k!='scope') and not any(r[k] for k in ('invalid','saturated','pending','before_flush')) and 0<r['deferred']==r['settled']+r['cancelled']<=priority['runs'] and r['settled']<=post['accepted'] and r['cancelled']<=post['gated'] and post['errors']==post['saturated']==0
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e));checks['syntax']=False
    return dict(selected=True,record=r,checks=checks,errors=errors,observation_pass=all(checks.values()),scope='Endpoint lifetime next-wake-only deferral to original absolute source/RX/sink selector; not per-frame trajectory, timer firing, WCET or media acceptance.',full_acceptance=False)


def arm_linked(assembly,build):
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('source_arm_before_flush','pcm_endpoint_poll_owned','audio_pcm_endpoint_poll_priority',
        'audio_pcm_endpoint_rearm_after_flush','pcm_priority_pass')
    layout=image_layout(build);actual=[]
    for n in names:
        m=[f['name'] for f in layout['functions'] if f['name']==n or f['name'].startswith(n+'.constprop.')]
        if len(m)!=1:raise ValueError('unique sized deferred-arm FUNC required: '+n)
        actual.append(m[0])
    selected=selected_functions(layout,assembly,actual);chosen={n:selected[a] for n,a in zip(names,actual)}
    body={n:f['instructions'] for n,f in chosen.items()}
    checks=dict(full_endpoint_poll_preserved=len(_sites(body[names[2]],'audio_pcm_endpoint_poll'))==1,
        relay_source_arm_boundary=len(_sites(body[names[1]],actual[0]))==1,
        original_selector_fallback=len(_sites(body[names[0]],'arm_stream_deadline'))==1,
        existing_post_flush_selector=len(_sites(body[names[3]],'arm_stream_deadline'))==1,
        control_original_flush_and_rearm=len(_sites(body[names[4]],'audio_ws63_host_flush_submissions'))==len(_sites(body[names[4]],actual[3]))==1,
        no_helper_clock_lock_callback=not any(op=='jalr' or re.search(r'<[^>]*(?:tcxo|irq_lock|printk|alloc|callback)[^>]*>',a) for _,op,a in body[names[0]]))
    if not all(checks.values()):raise ValueError('source arm link witnesses: '+repr(checks))
    return dict(checks=checks,selected=chosen,scope='Selected actual FUNC edges. Actual C tests exercise omission/STOP/fault/fallback; not full CFG or timing proof.',full_acceptance=False)
