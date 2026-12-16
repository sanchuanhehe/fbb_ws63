"""Per-STOP source phase populations from existing local stamps, not CPU/RF causes."""
import re
from secure_pcm_evidence import _row
PHASES=('due_to_generation_entry','generation','generated_to_Host','Host_to_flush','flush','flush_to_Host_exit')
BINS=((0,0),(1,249),(250,499),(500,999),(1000,1999),(2000,3999),(4000,7999),(8000,2**64-1))


def irq_custody(data, build):
    """Partition actual independent timer callbacks by work-slot state."""
    version = build.get('pcm_source_irq_custody_version', 0)
    if type(version) is not int or version not in (0, 1):
        raise ValueError('invalid source IRQ custody version')
    stage_marker = b'[AUDIOPCM] SOURCE_IRQ_STAGE '
    if not version:
        return dict(selected=False, observation_pass=not (
            stage_marker in data or b'[AUDIOPCM] SOURCE_IRQ_CUSTODY ' in data))
    stage_version = build.get('pcm_host_stage_version')
    if build.get('pcm_source_timer_version') != 3 or type(stage_version) is not int or stage_version not in (1, 2):
        raise ValueError('source IRQ custody requires the cadence timer and Host stages')
    fields = 'version result free producing in_flight early invalid saturated stage_version irq'
    custody = _row(data, 'SOURCE_IRQ_CUSTODY', fields, 'PCM')
    timer = _row(data, 'DEADLINE_SOURCE', 'version fired early active armed irq', 'PCM')
    stages = {}
    errors = []
    for line in re.findall(rb'^\[AUDIOPCM\] SOURCE_IRQ_STAGE [^\r\n]+\r?$', data, re.M):
        row = _row(line, 'SOURCE_IRQ_STAGE', 'stage fired irq', 'PCM')
        if (not row or set(row) != {'stage', 'fired', 'irq'} or row['irq'] or
                not 0 <= row['stage'] <= (22 if stage_version == 1 else 24) or
                not 0 < row['fired'] < 2**32 or row['stage'] in stages):
            errors.append('invalid or duplicate stage')
        else:
            stages[row['stage']] = row['fired']
    if len(stages) != data.count(stage_marker):
        errors.append('malformed stage coverage')
    if not custody or set(custody) != set(fields.split()) | {'scope'} or any(
            custody[k] != v for k, v in dict(version=1, result=0, invalid=0, saturated=0, irq=0,
                stage_version=stage_version, scope='independent-timer-lifetime').items()):
        errors.append('missing or invalid IRQ custody scope')
    if not timer or timer['version'] != 3 or any(timer[k] for k in ('active', 'armed', 'irq')):
        errors.append('missing or active source timer')
    total = None
    if not errors:
        keys = ('free', 'producing', 'in_flight', 'early')
        total = sum(custody[k] for k in keys) + sum(stages.values())
        if (not all(0 <= custody[k] < 2**32 for k in keys) or not 0 < timer['fired'] < 2**32 or
                timer['early'] != custody['early'] or timer['fired'] != total):
            errors.append('IRQ custody does not balance against timer firings')
    return dict(selected=True, observation_pass=not errors, errors=errors, total=total,
        custody=custody, stages=stages, scope='work-slot state at timer callback, not CPU or per-SDU causality')


def policy(build):
    v=build.get('pcm_source_distribution_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed source distribution version0/1 required')
    if v and any(type(build.get(k)) is not int or build[k]!=n for k,n in (
        ('pcm_body_restart_version',1),('pcm_relay_source_version',1),('pcm_post_phase_version',1),('pcm_source_job_version',2))):
        raise ValueError('source distribution requires existing retained relay/post-phase owner')
    return v


def observation(data,windows,transport,version):
    if type(version) is not int or version not in (0,1):raise ValueError('typed source distribution version0/1 required')
    tags=('CYCLE_SOURCE_BUDGET','CYCLE_SOURCE_PHASE')
    if not version:return dict(selected=False,observation_pass=not any(data.count(b'[AUDIOPCM] '+t.encode()+b' ') for t in tags),full_acceptance=False)
    def rows(tag,fields):
        lines=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\r\n]+\r?\n',data,re.M)
        if len(lines)!=data.count(b'[AUDIOPCM] '+tag.encode()+b' '):raise ValueError('malformed '+tag)
        out=[_row(x,tag,fields,'PCM') for x in lines]
        if any(not v or set(v)!=set(fields.split())|{'scope'} for v in out):raise ValueError('unexpected fields '+tag)
        return out
    errors=[];records=[]
    try:
        budgets=rows(tags[0],'version index parent generation result jobs complete partial invalid saturated total_us irq')
        phases=rows(tags[1],'version index parent generation phase count sum_us min_us max_us b0 b1 b2 b3 b4 b5 b6 b7 irq')
        sources=rows('CYCLE_SOURCE','version index generation generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors irq')
        if len(windows)!=2 or len(transport)!=2 or len(budgets)!=2 or len(phases)!=12 or len(sources)!=2:raise ValueError('two STOP populations/six phases required')
        for i,(b,w,t,s) in enumerate(zip(budgets,windows,transport,sources)):
            expected=dict(version=1,index=i,parent=w['parent'],generation=w['generation'],result=0,invalid=0,saturated=0,irq=0)
            if any(b[k]!=v for k,v in expected.items()) or b['scope']!='due-to-Host-exit-existing-stamps':raise ValueError('source owner/result mismatch')
            if s['version']!=2 or s['scope']!='actual-generation-completion-local' or s['index']!=i or s['generation']!=b['generation'] or s['irq'] or s['clock_errors'] or b['jobs']!=s['generated']:raise ValueError('source generation population mismatch')
            if b['jobs']!=b['complete']+b['partial']+b['invalid'] or b['jobs']<t['tx_attempts']:raise ValueError('job partition mismatch')
            for k,v in b.items():
                if k not in ('scope',) and (type(v) is not int or not 0<=v<(2**64 if k=='total_us' else 2**32)):raise ValueError('typed source range')
            selected=phases[i*6:i*6+6]
            for phase,p in enumerate(selected):
                if any(p[k]!=v for k,v in dict(version=1,index=i,parent=b['parent'],generation=b['generation'],phase=phase,count=b['complete'],irq=0).items()) or p['scope']!='local-wall-not-CPU-or-IRQ-cause':raise ValueError('phase owner/order mismatch')
                for k,v in p.items():
                    if k!='scope' and (type(v) is not int or not 0<=v<(2**64 if k in ('sum_us','min_us','max_us') else 2**32)):raise ValueError('typed phase range')
                bins=[p['b'+str(n)] for n in range(8)]
                if sum(bins)!=p['count']:raise ValueError('phase histogram count')
                if p['count']:
                    occupied=[n for n,v in enumerate(bins) if v]
                    slot=lambda n:next(j for j,(lo,hi) in enumerate(BINS) if lo<=n<=hi)
                    if not p['min_us']<=p['max_us'] or slot(p['min_us'])!=occupied[0] or slot(p['max_us'])!=occupied[-1]:raise ValueError('phase extrema/bin mismatch')
                    if not p['min_us']*p['count']<=p['sum_us']<=p['max_us']*p['count']:raise ValueError('phase mean bounds')
                    if not sum(n*BINS[j][0] for j,n in enumerate(bins))<=p['sum_us']<=sum(n*BINS[j][1] for j,n in enumerate(bins)):raise ValueError('phase weighted bins')
                elif any(p[k] for k in ('sum_us','min_us','max_us')):raise ValueError('invented empty phase')
            if sum(p['sum_us'] for p in selected)!=b['total_us']:raise ValueError('exhaustive phase sum mismatch')
            records.append(dict(budget=b,phases=selected))
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e))
    return dict(version=1,selected=True,records=records,errors=errors,observation_pass=not errors,
        complete_population=not errors and all(x['budget']['jobs']==x['budget']['complete'] for x in records),
        phase_names=PHASES,bins_us=BINS,scope='all recorded source jobs per STOP; local wall including IRQ/preemption,not per-SDU refusal/RF cause or latency bound',full_acceptance=False)


def core_policy(build):
    v=build.get('pcm_source_core_entry_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed source core entry version0/1 required')
    if v and (policy(build)!=1 or any(type(build.get(k)) is not int or build[k]!=1 for k in
            ('pcm_pre_tx_ingress_version','pcm_tx_flush_version','pcm_source_flush_version'))):
        raise ValueError('core entry requires retained source,guarded ingress,TX-only and flush owner')
    return v


def core_observation(data,windows,distribution,version):
    """Two same-board wall intervals, not pure RX/CPU/IRQ or a latency bound."""
    tags=('CYCLE_CORE_ENTRY','CYCLE_CORE_PREFIX')
    if type(version) is not int or version not in (0,1):raise ValueError('typed core entry version required')
    if not version:return dict(selected=False,observation_pass=not any(b'[AUDIOPCM] '+t.encode()+b' ' in data for t in tags),full_acceptance=False)
    def rows(tag,fields):
        lines=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\r\n]+\r?\n',data,re.M)
        if len(lines)!=data.count(b'[AUDIOPCM] '+tag.encode()+b' '):raise ValueError('malformed '+tag)
        out=[_row(x,tag,fields,'PCM') for x in lines]
        if any(not x or set(x)!=set(fields.split())|{'scope'} for x in out):raise ValueError('unexpected fields '+tag)
        for x in out:
            for k,v in x.items():
                if k!='scope' and (type(v) is not int or (k!='result' and not 0<=v<(2**64 if k.endswith(('_us','_sum','_max')) else 2**32))):raise ValueError('typed core entry range')
        return out
    errors=[];records=[]
    try:
        totals=rows(tags[0],'version index parent generation result jobs complete partial invalid saturated samples before_sum before_max core_sum core_max extra_clocks irq')
        prefix=rows(tags[1],'version index parent generation slot source_index ticket post result backend_us entry_us return_us irq')
        if len(windows)!=2 or len(totals)!=2 or distribution.get('observation_pass') is not True:raise ValueError('two verified source STOP scopes required')
        for i,(b,w,d) in enumerate(zip(totals,windows,distribution['records'])):
            if any(b[k]!=v for k,v in dict(version=1,index=i,parent=w['parent'],generation=w['generation'],result=0,invalid=0,saturated=0,extra_clocks=0,irq=0).items()) or b['scope']!='backend-return-core-first-clock-TX-return':raise ValueError('core entry owner/status')
            if b['jobs']!=d['budget']['jobs'] or b['jobs']!=b['complete']+b['partial']+b['invalid'] or b['samples']!=min(4,b['jobs']):raise ValueError('core entry population')
            for k in ('before','core'):
                if not (b[k+'_max']<=b[k+'_sum']<=b[k+'_max']*b['complete'] if b['complete'] else b[k+'_max']==b[k+'_sum']==0):raise ValueError('core entry extrema/mean')
            ps=[p for p in prefix if p['index']==i]
            if len(ps)!=b['samples']:raise ValueError('core prefix coverage')
            seen=set()
            for j,p in enumerate(ps):
                if any(p[k]!=v for k,v in dict(version=1,index=i,parent=b['parent'],generation=b['generation'],slot=j,irq=0).items()) or p['scope']!='same-source-post-existing-stamps':raise ValueError('core prefix owner/order')
                identity=(p['source_index'],p['ticket'],p['post'])
                if not p['ticket'] or not p['post'] or identity in seen:raise ValueError('core prefix duplicate identity')
                seen.add(identity)
                if p['result']!=0:
                    if p['entry_us'] or not b['partial']:raise ValueError('failed core poll borrowed stale stamp')
                elif not 0<p['backend_us']<=p['entry_us']<=p['return_us']:raise ValueError('core prefix clock order')
                elif p['entry_us']-p['backend_us']>b['before_max'] or p['return_us']-p['entry_us']>b['core_max']:raise ValueError('prefix exceeds population maximum')
            records.append(dict(budget=b,prefix=ps,unrecorded_prefix=b['jobs']-b['samples']))
        if len(prefix)!=sum(r['budget']['samples'] for r in records):raise ValueError('unowned core prefix')
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e))
    return dict(version=1,selected=True,records=records,errors=errors,observation_pass=not errors,
        complete_population=not errors and all(r['budget']['jobs']==r['budget']['complete'] for r in records),
        scope='backend return to core first clock includes ingress/setup;core first clock to TX return includes control/watchdog/TX and observer;local wall,not pure CPU/RX/IRQ cause or WCET',full_acceptance=False)


def linked(build):
    """Actual sized ELF call witnesses, not complete CFG/IRQ/WCET proof."""
    from pathlib import Path
    from kernel_context_evidence import image_layout,selected_functions
    build=Path(build);layout=image_layout(build);asm=(build/'linked.asm').read_text()
    wanted=('source_distribution_finish','source_host_leave','ws63_native_work_source_distribution_read')
    names=[]
    for name in wanted:
        found=[v['name'] for v in layout['functions'] if re.fullmatch(re.escape(name)+r'(?:\.(?:isra|constprop|part)\.\d+)?',v['name'])]
        if len(found)!=1:raise ValueError('one actual source distribution FUNC required: '+name)
        names.append(found[0])
    bodies=selected_functions(layout,asm,tuple(names));record=bodies[names[0]];leave=bodies[names[1]];read=bodies[names[2]]
    def calls(body):return [(a,args) for a,op,args in body['instructions'] if op in ('jal','jal16','call','tail','j','j16') and re.search(r'<[^>]+>$',args)]
    allowed=[]
    for at,arg in calls(record):
        m=re.search(r'<([^>]+)>$',arg);name=m[1]
        if name.startswith(names[0]+'+') or name=='source_distribution_bin':allowed.append(dict(address=at,target=name))
        else:raise ValueError('unexpected source record call: '+arg)
    checks=dict(actual_return_records=any(re.search('<'+re.escape(names[0])+'>$',arg) for _,arg in calls(leave)),
        record_no_indirect=not any(op in ('jalr','jr') and args!='ra' for _,op,args in record['instructions']),
        record_no_clock_alloc_output=not any(re.search(r'(tcxo|printk|alloc|Event|native_tx)',arg) for _,arg in calls(record)),
        read_no_clock_alloc_output=not any(re.search(r'(tcxo|printk|alloc|Event|native_tx)',arg) for _,arg in calls(read)))
    if not all(checks.values()):raise ValueError('source distribution call witness failed: '+repr(checks))
    return dict(scope='selected actual ELF record/getter/return witnesses only; source timestamps precede added bookkeeping,not full CFG/latency bound',checks=checks,
        functions={n:{k:bodies[n][k] for k in ('address','size')} for n in names},allowed_record_edges=allowed,full_acceptance=False)


def dispatch_policy(build):
    v=build.get('pcm_core_dispatch_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed core dispatch0/1 required')
    if v and (core_policy(build)!=1 or any(type(build.get(k)) is not int or build[k]!=1 for k in
            ('pcm_body_periodic_version','pcm_normal_stop_version','native_event_source_version','native_cancel_source_version'))):
        raise ValueError('core dispatch requires retained normal STOP BODY source/core evidence')
    return v


def dispatch_observation(data,core,version=0):
    tag=b'[AUDIOPCM] CYCLE_CORE_DISPATCH '
    if type(version) is not int or version not in (0,1):raise ValueError('typed core dispatch0/1 required')
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    errors=[];out=[]
    try:
        if not core or core.get('observation_pass') is not True or not core.get('complete_population'):
            raise ValueError('complete independently validated core populations required')
        fields='version index parent generation slot source_index ticket post dispatch_us extra_clocks irq'
        raw=re.findall(rb'^\[AUDIOPCM\] CYCLE_CORE_DISPATCH [^\r\n]+\r?\n',data,re.M)
        rows=[_row(x,'CYCLE_CORE_DISPATCH',fields,'PCM') for x in raw]
        expected=[p for c in core['records'] for p in c['prefix']]
        if len(raw)!=data.count(tag) or len(rows)!=len(expected) or not rows:raise ValueError('complete dispatch prefix required')
        for r,p in zip(rows,expected):
            if not r or set(r)!=set(fields.split())|{'scope'} or any(type(r[k]) is not int or not 0<=r[k]<2**(64 if k=='dispatch_us' else 32) for k in fields.split()):
                raise ValueError('typed dispatch fields')
            if any(r[k]!=p[k] for k in ('index','parent','generation','slot','source_index','ticket','post')) or r['version']!=1 or r['extra_clocks'] or r['irq'] or r['scope']!='existing-core-dispatch-before-backend':
                raise ValueError('same-source dispatch owner/order')
            if p['result'] or not p['entry_us']<=r['dispatch_us']<=p['return_us']:raise ValueError('dispatch outside actual core interval')
            out.append(dict(record=r,core=p,core_entry_to_dispatch_us=r['dispatch_us']-p['entry_us'],dispatch_to_core_return_us=p['return_us']-r['dispatch_us']))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(version=1,selected=True,records=out,errors=errors,observation_pass=not errors,
        scope='first4 each STOP; existing dispatch sample before input borrow,not native acceptance/CPU/RF or budget guarantee',full_population=False,CPU_bound=False,full_acceptance=False)


PRECLAIM_STAMPS=('origin_us','security_enter_us','security_leave_us','update_enter_us','update_leave_us')


def preclaim_trace_policy(build):
    version=build.get('pcm_preclaim_trace_version',0)
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed preclaim trace0/1 required')
    if version and (dispatch_policy(build)!=1 or build.get('pcm_secure_experiment') is not True or
            any(type(build.get(k)) is not int or build[k]!=1 for k in ('pcm_source_owner_version','pcm_body_media_update_version'))):
        raise ValueError('preclaim trace requires retained source dispatch and secure BODY MEDIA')
    return version


def preclaim_trace_observation(data,dispatch,version):
    from wake_budget_evidence import rows
    tag='CYCLE_PRECLAIM'
    if type(version) is not int or version not in (0,1):
        raise ValueError('typed preclaim trace0/1 required')
    if not version:
        return dict(selected=False,observation_pass=b'[AUDIOPCM] CYCLE_PRECLAIM ' not in data,full_acceptance=False)
    records=[];errors=[]
    identity='index parent generation slot source_index ticket post'.split()
    fields='version '+' '.join([*identity,'used','invalid',*PRECLAIM_STAMPS,'irq'])
    try:
        if not dispatch['selected'] or not dispatch['observation_pass']:
            raise ValueError('validated core dispatch prefix required')
        observed=rows(data,tag,fields)
        expected=dispatch['records']
        if not observed or len(observed)!=len(expected):
            raise ValueError('complete set of retained preclaim rows required')
        for row,d in zip(observed,expected):
            if set(row)!=set(fields.split()) or row['version']!=1 or row['irq'] or row['invalid'] or any(
                    row[k]!=d['record'][k] for k in identity):
                raise ValueError('preclaim recorder or identity failure')
            used=row['used'];times=[row[k] for k in PRECLAIM_STAMPS]
            if not 0<=used<=len(times) or any(times[used:]) or times[:used]!=sorted(times[:used]) or not all(
                    0<d['record']['dispatch_us']<=at<=d['core']['return_us']<2**64 for at in times[:used]):
                raise ValueError('preclaim stamp outside owning dispatch')
            records.append(dict(record=row,complete=used==len(times)))
    except (KeyError,TypeError,ValueError) as exc:
        errors.append(str(exc))
    return dict(selected=True,records=records,errors=errors,observation_pass=not errors,
        complete_samples=sum(r['complete'] for r in records),full_population=False,full_acceptance=False)


def preclaim_irq_policy(build):
    version=build.get('pcm_preclaim_irq_version',0)
    if type(version) is not int or version not in (0,1,2,3):
        raise ValueError('typed preclaim IRQ0/1/2/3 required')
    if version and (preclaim_trace_policy(build)!=1 or type(build.get('pcm_tx_irq_cost_version')) is not int or
            build['pcm_tx_irq_cost_version']!=1):
        raise ValueError('preclaim IRQ requires serial TX cost and preclaim observations')
    return version


def preclaim_irq_observation(data,dispatch,trace,version):
    from wake_budget_evidence import rows
    tag='CYCLE_PRECLAIM_SCHED'
    if type(version) is not int or version not in (0,1,2,3):
        raise ValueError('typed preclaim IRQ0/1/2/3 required')
    if not version:
        return dict(selected=False,observation_pass=b'[AUDIOPCM] CYCLE_PRECLAIM_SCHED ' not in data,full_acceptance=False)
    identity='index parent generation slot source_index ticket post'.split()
    values='begin_us end_us irq_us away_us calls switches irq_id handler task irq_begin_us irq_end_us task_begin_us task_end_us'.split()
    endpoint={2:['at_receipt'],3:['handoff']}.get(version,[])
    fields=' '.join(['version',*identity,'start','end','valid',*endpoint,*values,'irq'])
    records=[];errors=[]
    try:
        samples=rows(data,tag,fields)
        if not trace['selected'] or not trace['observation_pass'] or len(samples)!=len(trace['records']):
            raise ValueError('complete set of same-owner scheduler records required')
        for p,d,t in zip(samples,dispatch['records'],trace['records'],strict=True):
            bound=bool(endpoint and p[endpoint[0]])
            if (set(p)!=set(fields.split()) or p['version']!=version or p['irq'] or
                    any(p[k] not in (0,1) for k in endpoint) or any(p[k]!=t['record'][k] for k in identity)):
                raise ValueError('preclaim scheduler identity failure')
            if p['start'] or p['end']:
                if p['valid'] or any(p[k] for k in (*values,*endpoint)):
                    raise ValueError('unavailable scheduler window carries samples')
                record=dict(record=p,origin_bound=False)
                if version==2:record['receipt_bound']=False
                if version==3:record['timing_handoff']=False
                records.append(record)
                continue
            begin,end=p['begin_us'],p['end_us']
            if p['valid']!=1 or not 0<d['record']['dispatch_us']<=begin<=end<2**64:
                raise ValueError('scheduler window invalid or out of dispatch')
            for stamp,counter,total in (('irq','calls','irq_us'),('task','switches','away_us')):
                left,right=p[stamp+'_begin_us'],p[stamp+'_end_us']
                if not 0<=p[total]<=end-begin or not 0<=p[counter]<2**32 or (bool(left or right) and
                    not (p[counter] and begin<=left<=right<=end and right-left<=p[total])):
                    raise ValueError('scheduler span exceeds the saved window')
                if not p[counter] and (p[total] or left or right):
                    raise ValueError('scheduler time without a matching counter')
            origin=t['record']['origin_us']
            if ((version==1 and origin) or bound) and end>d['core']['return_us']:
                raise ValueError('scheduler end lies outside the source drain')
            if version==1 and origin and origin!=end:
                raise ValueError('scheduler end differs from the actual origin stamp')
            record=dict(record=p,origin_bound=version==1 and bool(origin),
                accounted_us=[max(p['irq_us'],p['away_us']),min(end-begin,p['irq_us']+p['away_us'])])
            if endpoint:
                if bound and (not t['record']['update_leave_us'] or not begin<=origin<=t['record']['update_leave_us']<=end):
                    raise ValueError('receipt flag without an ordered complete prefix')
                record['receipt_bound' if version==2 else 'timing_handoff']=bound
            records.append(record)
    except (KeyError,TypeError,ValueError) as exc:
        errors.append(str(exc))
    return dict(selected=True,records=records,errors=errors,observation_pass=not errors,
        complete_samples=sum(r['origin_bound'] or r.get('receipt_bound',False) or r.get('timing_handoff',False) for r in records),
        full_population=False,full_acceptance=False)


def critical_path(timing):
    """Join existing bounded observers, never nearby tickets or marginal maxima.

    Input is the normal periodic reader's normalized result. The command below
    independently replays that reader before using it. Missing intersections
    are explicit coverage gaps, not zero waits or evidence of a failed SDU.
    """
    errors=[];joined=[];unmatched=[]
    try:
        names=('source_flush','accepted_tx_prefix','native_tx_frontier','receipt','irq_cost','rejected_tx_cost')
        if any(not isinstance(timing[n],dict) or timing[n].get('observation_pass') is not True for n in names):
            raise ValueError('original bounded owner/clock readers must pass')
        flush=timing['source_flush'];scope=flush['record'];parent=scope['parent'];generation=scope['generation']
        def exact_index(rows,key):
            out={}
            for row in rows:
                k=key(row)
                if k in out:raise ValueError('duplicate bounded identity')
                out[k]=row
            return out
        accepted=exact_index(timing['accepted_tx_prefix']['records'],lambda q:q['ticket'])
        rejected=exact_index(timing['native_tx_frontier']['samples'],lambda q:q['rejection']['ticket'])
        if set(accepted)&set(rejected):raise ValueError('one ticket cannot be accepted and rejected')
        receipts=exact_index((q['record'] for q in timing['receipt']['samples']),lambda q:q['ticket'])
        costs={}
        for name in ('irq_cost','rejected_tx_cost'):
            for ticket,q in exact_index(timing[name]['records'],lambda q:q['ticket']).items():
                if ticket in costs:raise ValueError('duplicate cost owner')
                costs[ticket]=q
        seen=set()
        for prefix in flush['prefix']:
            f=prefix['record'];j=prefix['job'];ticket=f['ticket']
            if ticket in seen or any(j[k]!=f[k] for k in ('parent','generation','post','index','ticket')) or \
                    f['parent']!=parent or f['generation']!=generation or f['irq'] or j['irq'] or j['valid']!=1:
                raise ValueError('source/flush identity mismatch')
            seen.add(ticket)
            a=accepted.get(ticket);d=rejected.get(ticket)
            if a is None and d is None:
                unmatched.append(dict(parent=parent,generation=generation,ticket=ticket,post=f['post'],
                    reason='OUTSIDE_SAVED_TX_PREFIXES'));continue
            r=receipts.get(ticket)
            if not r or r['parent']!=parent or r['stream']!=generation or r['irq'] or r['kind']!=int(d is not None):
                raise ValueError('same-ticket complete SDU receipt required')
            if a is not None:
                h=a['header'];n=a['native'];selected=h['selected_us'];finished=h['finished_us'];observed=a['clock']['observed_us'];result=0
                if h['parent']!=parent or h['generation']!=generation or a['receipt']!=r:
                    raise ValueError('accepted prefix/receipt owner mismatch')
                classification='LOCAL_NATIVE_ACCEPTED_NOT_AIR_RESULT'
            else:
                h=d['rejection'];n=d.get('native');selected=d['frontier']['selected_us'];finished=h['finished_us'];observed=h['observed_us'];result=h['result']
                if h['generation']!=parent or h['source_generation']!=generation or h['generated_us']!=j['generated_us']:
                    raise ValueError('rejected prefix/source owner mismatch')
                classification=d.get('native_classification',d['classification'])
            if r['result']!=result or r['observed_us']!=observed:
                raise ValueError('receipt/result/clock contradiction')
            parts=prefix['intervals_us'];flush_begin=f['backend_us']-parts['session_refresh']
            from relay_source_evidence import source_service_us
            service='Host_claim' if j.get('host_claim_us') else 'Host_entry'
            points=[('due',j['due_us']),('generation_complete',j['generated_us']),(service,source_service_us(j)),
                ('flush_entry',flush_begin),('session_refresh_done',f['backend_us']),('SDU_claim_before',r['before_us']),
                ('SDU_claim_after',r['after_us'])]
            if a is not None:
                points.extend((('clock_transaction_before',a['clock_window']['begin_us']),('clock_transaction_after',a['clock_window']['end_us'])))
            points.append(('clock_observed',observed))
            if selected:points.append(('selection_done',selected))
            if n and n['valid']:
                if (n.get('native_generation',n['generation'])!=parent or n.get('native_source',n['source_generation'])!=generation or
                        n.get('native_ticket',n['ticket'])!=ticket or n['irq']):raise ValueError('native identity mismatch')
                points.extend((k,n[k]) for k in ('enter_us','locked_us','eligible_us','copied_us','published_us','unlock_us') if n[k])
            points.extend((('backend_submit_return',finished),('TX_drain_return',f['tx_us']),('BODY_RX_return',f['rx_us']),
                ('flush_return',f['rx_us']+parts['core_fallback_and_return']),('Host_exit',j['host_exit_us'])))
            if any(type(v) is not int or not 0<v<2**64 for _,v in points) or any(y[1]<x[1] for x,y in zip(points,points[1:])):
                raise ValueError('same-source timeline is not ordered')
            intervals=[dict(begin=x[0],end=y[0],begin_us=x[1],end_us=y[1],wall_us=y[1]-x[1]) for x,y in zip(points,points[1:])]
            if r['assigned']:
                for v in intervals:v['remaining_to_original_cutoff_us']=r['cutoff_us']-v['end_us']
            cost=costs.get(ticket);measured=bool(cost and cost.get('measured',True))
            if cost is None:raise ValueError('selected TX prefix has no cost coverage record')
            if measured:
                c,m,t=(cost[k] for k in ('cost','maximum','task'))
                for q in (c,m,t):
                    if q['parent']!=parent or q['generation']!=generation or q['ticket']!=ticket or q['irq']:
                        raise ValueError('cost/source identity mismatch')
                from service_timing_evidence import irq_cost_integrity
                irq_cost_integrity(c,m,t)
                if not r['after_us']<=c['begin_us']<=observed<=c['end_us']==finished:
                    raise ValueError('cost window is not this submit')
                for v in intervals:
                    # Only the saved MAXIMUM interval is attributable to a
                    # particular phase. Other IRQ/task residence is not located.
                    for name,q in (('maximum_IRQ_overlap_us',m),('maximum_task_overlap_us',t)):
                        v[name]=max(0,min(q['end_us'],v['end_us'])-max(q['begin_us'],v['begin_us']))
                cost_window=dict(begin_us=c['begin_us'],end_us=c['end_us'],outer_IRQ_us=c['total_us'],
                    task_away_us=t['away_us'],maximum_IRQ=m,maximum_task=t,residence_classes_may_overlap=True)
            else:cost_window=None
            joined.append(dict(parent=parent,generation=generation,ticket=ticket,post=f['post'],source_index=f['index'],
                outcome='accepted' if a else 'rejected',result=result,classification=classification,
                source_job_wall_us=j['host_exit_us']-j['due_us'],intervals=intervals,
                original_collection=dict(assigned=r['assigned'],target=r['target'] if r['assigned'] else None,
                    opening_us=r['opening_us'] if r['assigned'] else None,cutoff_us=r['cutoff_us'] if r['assigned'] else None),
                cost_measured=measured,cost_window=cost_window))
        unused=sorted((set(accepted)|set(rejected))-seen)
    except (ValueError,KeyError,TypeError) as exc:errors.append(str(exc));unused=[]
    return dict(version=1,records=joined,unmatched_source=unmatched,TX_tickets_outside_source_prefix=unused,
        errors=errors,observation_pass=not errors,source_prefix_complete=not errors and not unmatched,
        scope='intersection of LAST source first4 jobs and independent saved TX prefixes;local wall only',
        full_population=False,CPU_bound=False,physical_bound_verified=False,causation_proven=False,full_acceptance=False)


def tx_expiry_stage_bounds(row, known_selection):
    """Tight integer bounds from a STOP population, without joining tickets."""
    from pcm_restart_evidence import TX_REJECT_STAGES
    stages = {stage: row[stage] for stage in TX_REJECT_STAGES}
    rejected, expired = row['rejected'], row['expired']
    if (any(type(n) is not int or n < 0 for n in (*stages.values(), rejected, expired, known_selection))
            or sum(stages.values()) != rejected or not known_selection <= expired <= rejected
            or stages['select'] < known_selection):
        raise ValueError('inconsistent STOP stage/result marginals for expiry bounds')
    nonexpired = rejected - expired
    bounds = {}
    for stage, count in stages.items():
        known_here = known_selection if stage == 'select' else 0
        known_elsewhere = known_selection - known_here
        bounds[stage] = dict(min=max(known_here, count - nonexpired),
                             max=min(count, expired - known_elsewhere))
    return bounds


def tx_expiry_observation(formal,timing,*,stage_bounds=False):
    """Reconcile local expiry counters and separately locate the saved cutoff crossings."""
    cycles=[];samples=[];errors=[]
    try:
        archive=formal['stopped_tx_reject_archive']
        receipt=timing['receipt']
        frontier=timing['native_tx_frontier']
        costs=timing['rejected_tx_cost']
        fresh=receipt['selection_freshness']
        if any(q.get('observation_pass') is not True for q in (archive,receipt,frontier,costs,fresh)):
            raise ValueError('original STOP, receipt, freshness and rejected ticket readers must pass')
        stopped=archive['records'];last=stopped[-1];summary=receipt['record'];check=fresh['record']
        scope=frontier['scope_record']
        keys=('attempts','assigned','accepted','rejected','entry_late','clock_late')
        owner=(last['parent'],last['generation'])
        if (len(stopped)!=2 or [row['index'] for row in stopped]!=[0,1] or stopped[0]['parent']!=owner[0] or
            stopped[0]['generation']>=owner[1] or owner!=(summary['parent'],summary['stream']) or
            owner!=(check['parent'],check['stream']) or owner!=(scope['generation'],scope['source_generation']) or
            any(last[k]!=summary[k] for k in keys)):
            raise ValueError('STOP and last stream receipt populations differ')
        for row in stopped:
            freshness=check['late'] if row is last else None
            known=row['entry_late']+row['clock_late']+(freshness or 0)
            if known>min(row['select'],row['expired']):
                raise ValueError('known selection expiry causes exceed the STOP population')
            # Stage/result counters are marginals. Only a single-result
            # population gives an exact crossing for every stage.
            all_expired=row['expired']==row['rejected']
            cycle=dict(index=row['index'],parent=row['parent'],generation=row['generation'],
                total_rejected=row['rejected'],expired=row['expired'],entry_late=row['entry_late'],
                clock_late=row['clock_late'],selection_freshness_late=freshness,
                selection_expired=row['select'] if all_expired else None,
                selection_remaining=row['select']-known if all_expired else None,
                publish_expired=row['publish'] if all_expired else None)
            if stage_bounds:
                cycle['expired_by_stage_bounds']=tx_expiry_stage_bounds(row,known)
            cycles.append(cycle)
        saved=[q for q in receipt['samples'] if q['record']['kind']==1]
        native=frontier['samples'];cost=costs['records']
        if (len(saved)!=len(native) or len(saved)!=len(cost) or scope['rejected']!=last['rejected'] or
                scope['omitted']+len(saved)!=last['rejected']):
            raise ValueError('same rejected prefix and complete last population required')
        for q,signed,budget in zip(saved,native,cost):
            r=q['record'];a=signed['rejection'];e=signed['frontier'];ticket=r['ticket']
            if ((r['parent'],r['stream'])!=owner or (a['generation'],a['source_generation'])!=owner or
                (r['slot'],ticket,r['result'],r['observed_us'])!=(a['slot'],a['ticket'],a['result'],a['observed_us']) or
                (e['generation'],e['source_generation'],e['slot'],e['ticket'])!=(*owner,r['slot'],ticket) or
                budget['ticket']!=ticket):
                raise ValueError('rejected prefix owner, slot, ticket or clock mismatch')
            if r['result']!=-8:
                continue
            points={};first=None;cutoff=r['cutoff_us'] if r['assigned'] else None
            n=signed['native']
            if cutoff is not None:
                points=dict(claim_complete=r['after_us'],clock_observed=r['observed_us'],selection_done=e['selected_us'])
                if n['valid']:
                    points.update((k,n[k]) for k in ('enter_us','locked_us','eligible_us','copied_us','published_us') if n[k])
                clocks=list(points.values())
                if any(x>y for x,y in zip(clocks,clocks[1:])):
                    raise ValueError('unordered rejected timing boundaries')
                first=next((k for k,t in points.items() if t>cutoff),None)
            residence=None
            if budget['measured'] and cutoff is not None:
                residence={}
                for field in ('maximum','task'):
                    interval=budget[field]
                    if (interval['parent'],interval['generation'],interval['ticket'])!=(*owner,ticket):
                        raise ValueError('residence owner mismatch')
                    residence[field]=dict(begin_us=interval['begin_us'],end_us=interval['end_us'],
                        number=interval['number'],covers_cutoff=interval['begin_us']<=cutoff<interval['end_us'])
            samples.append(dict(parent=owner[0],stream=owner[1],ticket=ticket,stage=a['stage'],
                receipt_classification=q['classification'],native_classification=signed['native_classification'],
                cutoff_us=cutoff,first_past_collection_cutoff=first,
                offsets_us={k:t-cutoff for k,t in points.items()},residence=residence))
    except (KeyError,IndexError,TypeError,ValueError) as error:
        errors.append(str(error))
    return dict(cycles=cycles,samples=samples,errors=errors,observation_pass=not errors,
        scope='STOP counter populations and last stream bounded local cutoff crossings',
        per_packet_full_population=False,CPU_bound=False,RF_proven=False,full_acceptance=False)


def tx_cutoff_observation(data,build,formal,timing,expiry):
    """Two STOP checkpoints on one native owner. Keep mixed refusals separate."""
    from tx_acceptance_evidence import window_rejections
    outputs=[];samples=[];errors=[]
    stages=('input_enter','input_exit','native_enter','locked','eligible','unknown')
    guards=('receipt','before_copy','after_copy','publication')
    keys=('version','index','parent','generation','epoch','result')+guards+stages+('saturated',)
    marker=b'[AUDIOPCM] CYCLE_TX_CUTOFF '
    pattern=rb'^'+re.escape(marker)+b' '.join(k.encode()+rb'=(0|[1-9][0-9]{0,9})' for k in keys)
    rows=[dict(zip(keys,map(int,r),strict=True)) for r in
          re.findall(pattern+rb' scope=paused-owner-totals irq=0\r?\n',data,re.M)]
    try:
        for field in ('tx_cutoff_trace','body_restart','host_wall','retained_restart','tx_native_frontier',
                      'tx_prepare','input_single_lock'):
            key='pcm_'+field+'_version'
            v=build.get(key)
            if type(v) is not int or v!=int(field!='input_single_lock'):
                raise ValueError('missing or incompatible cutoff build field '+key)
        native=formal['native'];stop=formal['stopped_tx_reject_archive'];held=formal['retained']
        prepared=timing['tx_prepare']
        if not all(v['observation_pass'] is True for v in (expiry,native,stop,held,prepared)):
            raise ValueError('incomplete timing, STOP, retention or preparation evidence')
        if data.count(marker)!=2 or len(rows)!=2 or len(held['ids'])!=4:
            raise ValueError('two complete owner snapshots required')
        parent=rows[0]['parent'];epoch=rows[0]['epoch']
        final=window_rejections(data,parent)
        deadline=_row(data,'TX_ACCEPT_SCOPE','generation expired_before_copy expired_after_copy clock_errors saturated irq','PCM')
        if (not epoch or not final['observation_pass'] or not deadline or deadline['generation']!=parent or
                any(deadline[k] for k in ('expired_before_copy','expired_after_copy','clock_errors','saturated','irq'))):
            raise ValueError('missing or mixed native deadline observations')
        prior=dict.fromkeys(stages+guards,0)
        for i,(r,n,s) in enumerate(zip(rows,native['records']['CYCLE_NATIVE'],stop['records'],strict=True)):
            identity=(i,parent,s['generation'])
            if (max(r.values())>=2**32 or r['version']!=1 or r['result'] or r['saturated'] or
                any((p['index'],p['parent'],p['generation'])!=identity for p in
                    (r,n,s,*held['ids'][2*i:2*i+2])) or not n['paused'] or n['free']!=2 or
                n['result'] or n['queued'] or n['inflight'] or n['done'] or r['epoch']!=epoch or
                any(p['native_epoch']!=epoch for p in (n,*held['ids'][2*i:2*i+2]))):
                raise ValueError('unbound STOP, native epoch or resources')
            delta={k:r[k]-prior[k] for k in stages+guards}
            if min(delta.values())<0 or sum(delta[k] for k in stages)!=delta['before_copy']:
                raise ValueError('counter regression or first crossing disagreement')
            if sum(delta[k] for k in guards)>s['publish'] or sum(delta[k] for k in guards)>s['expired']:
                raise ValueError('guard count exceeds publisher or expiry population')
            outputs.append(dict(index=i,parent=parent,generation=s['generation'],epoch=epoch,
                unclassified_publish=s['publish']-sum(delta[k] for k in guards),**delta))
            prior=r
        if any(prior[k]!=final['record'][k] for k in guards):
            raise ValueError('native owner changed after last STOP')
        # Same-ticket last-generation prefix supplies independent lower bounds.
        for p in expiry['samples']:
            if p['first_past_collection_cutoff'] not in ('enter_us','locked_us','eligible_us'):continue
            match,=(v for v in prepared['records'] if v['kind']==1 and v['ticket']==p['ticket'])
            a,b=match['record'],match['native']
            times=(a['input_enter_us'],a['input_exit_us'],b['enter_us'],b['locked_us'],b['eligible_us'])
            if (not a['valid'] or not b['valid'] or b['flags']!=1 or b['result']!=-8 or
                (a['parent'],a['generation'],a['ticket'])!=(parent,prior['generation'],p['ticket']) or
                (b['native_generation'],b['native_source'],b['native_ticket'])!=(parent,p['stream'],p['ticket']) or
                not times[0] or tuple(sorted(times))!=times or times[-1]<=p['cutoff_us']):
                raise ValueError('invalid saved pre-copy crossing')
            stage=next(k for k,t in zip(stages[:-1],times) if t>p['cutoff_us'])
            samples.append(dict(ticket=p['ticket'],stage=stage))
        if any(sum(v['stage']==k for v in samples)>outputs[-1][k] for k in stages):
            raise ValueError('saved boundaries exceed last population')
        if prior['unknown']:raise ValueError('unobserved first crossing')
    except (KeyError,IndexError,TypeError,ValueError) as exc:
        errors.append(str(exc))
    return dict(version=1,observation_pass=not errors,errors=errors,records=rows,cycles=outputs,samples=samples,
        scope='first local late sample on pre-copy window rejects, includes task and IRQ wait',
        CPU_bound=False,RF_proven=False,full_acceptance=False)


def rx_admission_crossing(row):
    """Find the first saved boundary at or past the conditional RX target."""
    p=row['record']; host=row['host_post_context']; target=row['target_us']
    publication=(p['enqueue_before_us'],p['enqueue_after_us'])
    take=p['dequeued_us']; previous=host['previous_exit_us']; entry=host['host_enter_us']
    points=[('publication_begin',publication[0]),('publication_end',publication[1])]
    if not (p['time_valid'] and 0<publication[0]<=publication[1]<=take<=p['preproject_us']<=
            p['projected_us']<=row['decision_us'] and 0<entry<=take and row['decision_us']>=target>0):
        raise ValueError('invalid RX admission timestamps')
    # Previous Host entry is not available. Its exit is a local boundary,
    # not proof that this RX triggered, or was runnable during, that post.
    if publication[1]<=previous<=entry:
        points.append(('previous_host_exit',previous))
    if publication[1]<=entry:
        points.append(('host_entry',entry))
    points.extend((('fifo_dequeue',take),('projection_begin',p['preproject_us']),
                   ('projection_end',p['projected_us']),('admission_decision',row['decision_us'])))
    return dict(first_at_or_past_target=next(k for k,v in points if v>=target),
                offsets_us={k:v-target for k,v in points},
                queue_wait_us=[row['queue_wait_min_us'],row['queue_wait_max_us']])


def rx_expiry_observation(raw,formal,timing):
    """Compare STOP loss populations and the bounded saved RX failure prefix."""
    from wake_budget_evidence import r1_failure_observation
    cycles=[];samples=[];errors=[]
    try:
        chain=timing['retained_rx_chain']; scope=chain['record']
        streams=formal['streams']; deltas=formal['native']['deltas']; archives=chain['native_archives']
        if (not chain['observation_pass'] or not formal['observation_pass'] or
                len(streams)!=len(deltas) or len(streams)!=len(archives) or len(streams)!=2):
            raise ValueError('verified retained RX chain and both STOP populations required')
        parent=scope['parent']
        r=r1_failure_observation(raw,parent,streams[-1]['generation'],owner_revision=2,expected_cycles=2)
        if not r['observation_pass']:raise ValueError('verified retained R1 failure prefix required')
        for stream,delta,native in zip(streams,deltas,archives):
            if (native['parent'],native['generation'])!=(parent,stream['generation']):
                raise ValueError('STOP/RX stream owner mismatch')
            cycles.append(dict(generation=stream['generation'],admission_late=delta['push_late'],
                dispatch_late=delta['dispatch_late'],dispatch_incomplete=delta['dispatch_incomplete']))
        for key in ('admission_late','dispatch_late','dispatch_incomplete'):
            counter='incomplete' if key=='dispatch_incomplete' else key
            if sum(c[key] for c in cycles)!=r['record'][counter]:
                raise ValueError('STOP and lifetime RX failure counts differ')
        chain_rows={row['record']['slot']:row for row in chain['rows']}
        expected=[f['slot'] for f in r['records']['failures'] if f['kind']==1]
        if list(chain_rows)!=expected or len(chain_rows)!=len(chain['rows']) or len(chain_rows)!=scope['captured']:
            raise ValueError('saved RX admission slots do not match the owned prefix')
        history=timing.get('host_history',{})
        stages={h['slot']:h for h in history['samples']} if history.get('observation_pass') else {}
        for f,h,t,w in zip(r['records']['failures'],r['records']['hosts'],r['records']['timers'],r['samples']):
            owner={k:f[k] for k in ('parent','generation','epoch','ordinal','group','slot')}
            if f['kind']==1:
                row=chain_rows[f['slot']]
                if (any(row['record'][k]!=owner[k] for k in ('parent','generation','epoch','ordinal','slot')) or
                        (row['group'],row['target_us'],row['decision_us'])!=(f['group'],f['due_us'],f['observed_us'])):
                    raise ValueError('RX admission witness belongs to a different failure')
                samples.append(dict(owner,kind='admission_late',**rx_admission_crossing(row)))
            elif f['kind']==2:
                stage=stages.get(f['slot'])
                if stage and (not stage['markers_complete'] or stage['post']!=h['post'] or
                        any(stage[k]!=owner[k] for k in ('parent','generation','epoch','ordinal'))):stage=None
                cutoff=f['deadline_us']
                span=next((s['name'] for s in stage['intervals'] if s['begin_us']<=cutoff<s['end_us']),None) if stage else None
                same_arm=(not t['result'] and t['generation']==f['generation'] and t['due_us']==f['due_us'] and t['armed_us']>0)
                samples.append(dict(owner,kind='dispatch_late',deadline_stage=span,
                    complete_minus_target_us=f['complete_us']-f['due_us'] if f.get('complete_us') else None,
                    timer_arm_minus_target_us=t['armed_us']-f['due_us'] if same_arm else None,
                    exact_due_firing=w['exact_due_firing_observed'],late_past_deadline_us=f['observed_us']-cutoff))
            else:
                samples.append(dict(owner,kind='dispatch_incomplete' if f['kind']==3 else 'other',raw_kind=f['kind']))
    except (KeyError,IndexError,TypeError,ValueError) as error:errors.append(str(error))
    return dict(cycles=cycles,samples=samples,errors=errors,observation_pass=not errors,
        omitted=None if errors else r['record']['omitted'],
        scope='original conditional RX target and cutoff; bounded local stamps, not CPU, RF or physical r1',
        full_acceptance=False)


def preclaim_observation(path,dispatch,arm,trace=None,scheduler=None):
    """Locate the first sampled crossing of the same ticket's collection cutoff."""
    rows=[];errors=[]
    try:
        if not all(q.get('observation_pass') is True for q in (path,dispatch,arm)) or not dispatch.get('selected'):
            raise ValueError('validated source/TX/core/arm readers required')
        key=lambda r:(r['parent'],r['generation'],r['ticket'],r['post'])
        dispatched={key(d['record']):d for d in dispatch['records']}
        arms={key(a['record']):a for a in arm.get('samples',[])}
        extra={}
        if trace and trace['selected']:
            if not trace['observation_pass']:raise ValueError('preclaim trace witness rejected')
            extra={key(x['record']):x['record'] for x in trace['records']}
        scheduling={}
        if scheduler and scheduler['selected']:
            if not scheduler['observation_pass']:raise ValueError('preclaim scheduler witness rejected')
            scheduling={key(x['record']):x for x in scheduler['records']}
        if len(dispatched)!=len(dispatch['records']) or len(arms)!=len(arm.get('samples',[])):
            raise ValueError('duplicate dispatch or timer identity')
        seen=set()
        for r in path['records']:
            identity=key(r)
            d=dispatched.get(identity)
            if identity in seen or not d or d['record']['source_index']!=r['source_index']:
                raise ValueError('same-source dispatch witness required')
            seen.add(identity)
            steps=r['intervals'];t={steps[0]['begin']:steps[0]['begin_us']}
            t.update((s['end'],s['end_us']) for s in steps)
            core=d['core'];dispatch_at=d['record']['dispatch_us']
            if (core['backend_us'],core['return_us'])!=(t['session_refresh_done'],t['TX_drain_return']) or not (
                core['backend_us']<=core['entry_us']<=dispatch_at<=t['SDU_claim_before']<=t['SDU_claim_after']<=core['return_us']):
                raise ValueError('same-ticket core entry, dispatch and receipt do not bracket')
            service='Host_claim' if 'Host_claim' in t else 'Host_entry'
            stages=[(s,t[s]) for s in ('due','generation_complete',service,'flush_entry','session_refresh_done')]
            stages.extend((('core_entry',core['entry_us']),('core_dispatch',dispatch_at)))
            sample=extra.get(identity)
            if extra:
                if not sample or sample['used']!=len(PRECLAIM_STAMPS):
                    raise ValueError('same-ticket receipt lacks a complete selected preclaim trace')
                new_stamps=[(k.removesuffix('_us'),sample[k]) for k in PRECLAIM_STAMPS[:sample['used']]]
                if new_stamps[-1][1]>t['SDU_claim_before']:
                    raise ValueError('preclaim witness later than receipt')
                stages.extend(new_stamps)
            stages.extend((('SDU_claim_before',t['SDU_claim_before']),('SDU_claim_after',t['SDU_claim_after'])))
            group=r['original_collection']
            cutoff=group['cutoff_us'] if group['assigned'] else None
            margins=None;crossing=None;status='UNKNOWN_NO_ASSIGNED_WINDOW'
            if cutoff is not None:
                status='AT_OR_BEFORE_CUTOFF'
                margins={stage:cutoff-at for stage,at in stages}
                above=next((i for i,(_,at) in enumerate(stages) if at>cutoff),None)
                if above is not None:
                    if r['outcome']!='rejected' or r['result']!=-8:
                        raise ValueError('late receipt disagrees with the original local timeout')
                    status='LATE'
                    crossing=dict(previous=stages[above-1][0] if above else None,first_late=stages[above][0])
            a=arms.get(identity);timer=None
            if a:
                if a['record']['index']!=r['source_index']:
                    raise ValueError('same-source timer index mismatch')
                if a['arm_complete']:
                    witness=a['record']
                    if witness['timer_due_us']!=t['due'] or a['release']['fired_us']>t['generation_complete']:
                        raise ValueError('timer/source time mismatch')
                    timer=dict(classification=a['classification'],token=witness['timer_token'],
                        start_begin_us=witness['begin_us'],start_return_us=witness['return_us'],
                        fired_us=a['release']['fired_us'])
            rows.append(dict(parent=r['parent'],generation=r['generation'],ticket=r['ticket'],post=r['post'],
                source_index=r['source_index'],collection=group,source_result=r['result'],
                receipt_status=status,
                first_late_interval=crossing,points_us=dict(stages),remaining_us=margins,timer=timer))
            if scheduling:
                witness=scheduling[identity]
                point=witness['record']
                if witness['origin_bound'] and point['end_us']!=dict(stages)['origin']:
                    raise ValueError('scheduler window belongs to another origin')
                covers=None
                receipt_bound=witness.get('receipt_bound',False)
                handoff=witness.get('timing_handoff',False)
                if (receipt_bound or handoff) and point['end_us']<t['SDU_claim_after']:
                    raise ValueError('scheduler close precedes the same-ticket receipt')
                if handoff:
                    cost=r.get('cost_window')
                    if not cost or point['end_us']!=cost['begin_us'] or point['end_us']>t['clock_observed']:
                        raise ValueError('scheduler handoff does not meet the same-ticket TX window')
                if cutoff is not None and (witness['origin_bound'] or
                        (receipt_bound and cutoff<t['SDU_claim_before']) or
                        (handoff and point['begin_us']<=cutoff<point['end_us'])):
                    covers={kind:bool(point[kind+'_begin_us'] and point[kind+'_begin_us']<=cutoff<point[kind+'_end_us'])
                        for kind in ('irq','task')}
                rows[-1]['scheduler']=dict(**witness,maximum_interval_covers_cutoff=covers)
                if receipt_bound:
                    rows[-1]['scheduler']['receipt_to_close_us']=point['end_us']-t['SDU_claim_after']
                if handoff:
                    rows[-1]['scheduler']['receipt_to_handoff_us']=point['end_us']-t['SDU_claim_after']
                    rows[-1]['scheduler']['handoff_to_clock_us']=t['clock_observed']-point['end_us']
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        errors.append(str(exc))
    return dict(records=rows,unmatched_source=path.get('unmatched_source',[]),errors=errors,
        observation_pass=not errors,full_population=False,CPU_bound=False,causation_proven=False,
        scope='Same-ticket bounded local projection and stamps; timer witness independent of wake or CPU cause.',
        full_acceptance=False)


def residency_bounds(record):
    """Inclusion/exclusion for measured clock brackets, never pure CPU time.

    Only the maximum IRQ and task intervals have saved endpoints. Their
    intersection constrains the unknown intersection of the two total sets.
    Unbracketed hook tails and other observation work remain in the residual.
    """
    if record.get('cost_measured') is not True:
        return dict(available=False,reason='UNMEASURED',full_acceptance=False)
    errors=[];out={}
    try:
        c=record['cost_window'];begin=c['begin_us'];end=c['end_us']
        irq=c['outer_IRQ_us'];away=c['task_away_us']
        if any(type(v) is not int or not 0<=v<2**64 for v in (begin,end,irq,away)) or not 0<begin<end:
            raise ValueError('original bounded clock window required')
        wall=end-begin
        if max(irq,away)>wall:raise ValueError('inclusive residency exceeds window')
        intervals=[]
        for key,total in (('maximum_IRQ',irq),('maximum_task',away)):
            m=c[key];a=m['begin_us'];b=m['end_us']
            if any(type(v) is not int or not 0<=v<2**64 for v in (a,b)):
                raise ValueError('bounded original maximum interval required')
            if total:
                if not begin<=a<b<=end or b-a>total:raise ValueError('maximum interval outside original total/window')
            elif a or b:raise ValueError('empty total borrows a maximum interval')
            intervals.append((a,b))
        known=max(0,min(v[1] for v in intervals)-max(v[0] for v in intervals)) if irq and away else 0
        # Any intersection outside the two saved maxima must consume at
        # least one unit of the unsaved IRQ/task totals. In particular when
        # both maxima exhaust their totals,their saved intersection is exact.
        extra_irq=irq-(intervals[0][1]-intervals[0][0])
        extra_away=away-(intervals[1][1]-intervals[1][0])
        lower=max(0,irq+away-wall,known);upper=min(irq,away,known+extra_irq+extra_away)
        if lower>upper:raise ValueError('inconsistent overlap bounds')
        out=dict(window_us=wall,inclusive_IRQ_us=irq,inclusive_other_task_us=away,
            saved_maximum_intersection_us=known,unsaved_IRQ_us=extra_irq,unsaved_other_task_us=extra_away,
            recorded_intersection_exact=lower==upper,intersection_us=dict(lower=lower,upper=upper),
            union_us=dict(lower=irq+away-upper,upper=irq+away-lower),
            outside_recorded_IRQ_and_away_us=dict(lower=wall-irq-away+lower,upper=wall-irq-away+upper))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(version=2,available=not errors,errors=errors,**out,CPU_time_proven=False,full_acceptance=False,
        scope='set bounds inside original saved clock window;not pure CPU,busywait attribution,whole-source scope or WCET')


def _flush_brackets(flush,core,remainder):
    """Bound the last stream's refresh from a matching prefix and part maxima.

    The first STOP has no SOURCE_FLUSH_SCOPE. Never project the last stream's
    session refresh time backwards or assume the uncovered jobs cost zero.
    """
    k=core['budget'];n=k['jobs']
    if flush is None:
        return 0,remainder
    if not isinstance(flush,dict) or flush.get('observation_pass') is not True:
        raise ValueError('invalid flush observation')
    if flush.get('selected') is False and not any(key in flush for key in ('record','prefix')):
        return 0,remainder
    s=flush['record'];prefix=flush['prefix']
    if (flush['selected'] is not True or flush['all_jobs_profiled'] is not True or
            any(type(s[f]) is not int for f in ('parent','generation','completed','profiled','samples','omitted')) or
            (s['parent'],s['generation'])!=(k['parent'],k['generation']) or
            s['completed']!=n or s['profiled']!=n or s['samples']!=len(prefix) or
            s['omitted']!=n-len(prefix) or not 0<len(prefix)<=n):
        raise ValueError('flush observations belong to a different or incomplete population')
    ingress=s.get('pre_tx_ingress',0)
    if type(ingress) is not int or ingress not in (0,1):
        raise ValueError('invalid pre-TX ingress version')
    keys=('session_refresh','pre_TX_ingress_and_TX_drain' if ingress else 'TX_drain',
          'BODY_RX_guard','core_fallback_and_return')
    parts=[]
    for a,b in zip(prefix,core['prefix'],strict=True):
        r=a['record']
        if (any(type(r[f]) is not int for f in ('parent','generation','slot','ticket','post','index',
                                                 'backend_us','tx_us','rx_us')) or
                any(r[f]!=b[f] for f in ('parent','generation','slot','ticket','post')) or
                (r['index'],r['backend_us'],r['tx_us'])!=(b['source_index'],b['backend_us'],b['return_us'])):
            raise ValueError('flush prefix does not match its core sample')
        row=[a['intervals_us'][f] for f in keys]
        if (any(type(t) is not int or not 0<=t<2**64 for t in row) or sum(row)!=a['total_us']
                or row[1]!=r['tx_us']-r['backend_us'] or row[2]!=r['rx_us']-r['tx_us']):
            raise ValueError('invalid flush prefix intervals')
        parts.append(row)
    def bounds(prefix,maximum):
        if type(maximum) is not int or not max(prefix)<=maximum<2**64:
            raise ValueError('flush prefix exceeds maximum')
        # A maximum absent from the saved prefix occurred at least once later.
        low=sum(prefix)+(maximum if maximum>max(prefix) else 0)
        high=sum(prefix)+s['omitted']*maximum
        if low>high:raise ValueError('inconsistent full flush prefix')
        return low,high
    before,drain,rx,tail=[bounds(col,s['max_'+name+'_us'])
        for col,name in zip(zip(*parts),('backend','tx','rx','tail'),strict=True)]
    if not drain[0]<=k['before_sum']+k['core_sum']<=drain[1]:
        raise ValueError('TX span inconsistent with flush population')
    lo=max(before[0],remainder-rx[1]-tail[1])
    hi=min(before[1],remainder-rx[0]-tail[0])
    if lo>hi:raise ValueError('empty intersection for flush remainder')
    return lo,hi


def budget_partition(formal,*,last_flush=None):
    """Exact same-population sums and complementary endpoint bounds.

    TX drain returns on accepted AND rejected submissions. Its endpoint is
    neither native publication nor safe retirement. Preserve the original
    whole callback total; no shorter-path budget/quality verdict is minted.
    """
    records=[];errors=[]
    try:
        distribution=formal['source_distribution'];core=formal['source_core_entry'];streams=formal['streams']
        if any(q.get('observation_pass') is not True or q.get('complete_population') is not True
               for q in (distribution,core)):
            raise ValueError('two complete independently validated populations required')
        if any(len(q)!=2 for q in (distribution['records'],core['records'],streams)):
            raise ValueError('exactly two STOP populations required')
        for i,(d,c,s) in enumerate(zip(distribution['records'],core['records'],streams)):
            b=d['budget'];k=c['budget'];phases=d['phases'];n=b['jobs']
            def unsigned(value,bits):
                return type(value) is int and 0<=value<2**bits
            if any(not unsigned(b[x],32) or not unsigned(k[x],32) or b[x]!=k[x] for x in ('index','parent','generation','jobs','complete')) or \
                    b['index']!=i or not b['parent'] or not b['generation'] or not n or n!=b['complete'] or \
                    not unsigned(s['generation'],32) or not unsigned(s['generated'],32) or \
                    s['generation']!=b['generation'] or s['generated']!=n:
                raise ValueError('same owner and full generated population required')
            if any(b[x] or k[x] for x in ('partial','invalid','saturated','irq')) or \
                    b['result'] or k['result'] or k['extra_clocks']:
                raise ValueError('clean complete original budgets required')
            if len(phases)!=6:raise ValueError('six original phase sums required')
            sums=[]
            for j,p in enumerate(phases):
                if any(p[x]!=v for x,v in dict(index=i,parent=b['parent'],generation=b['generation'],phase=j,count=n,irq=0).items()) or \
                        not unsigned(p['sum_us'],64):
                    raise ValueError('same phase population/order/range required')
                sums.append(p['sum_us'])
            if not unsigned(b['total_us'],64) or sum(sums)!=b['total_us'] or \
                    not unsigned(k['before_sum'],64) or not unsigned(k['core_sum'],64):
                raise ValueError('bounded exhaustive original sums required')
            flush_remainder=sums[4]-k['before_sum']-k['core_sum']
            if flush_remainder<0:raise ValueError('core intervals exceed same flush population')
            # Step 0 follows session refresh. The residue spans BOTH ends
            # of the measured core interval; it is not all post-TX time.
            flush=last_flush if i==1 else None
            lo,hi=_flush_brackets(flush,c,flush_remainder)
            floor=sum(sums[:4])+k['before_sum']+k['core_sum']
            def bounds(a,z):
                return dict(sum_us=dict(lower=a,upper=z),mean_us=dict(lower=a/n,upper=z/n))
            parts=dict(zip(PHASES[:4],sums[:4]),backend_to_core_entry=k['before_sum'],
                core_entry_to_TX_drain_return=k['core_sum'],flush_before_backend_plus_after_TX_return=flush_remainder,
                flush_to_Host_exit=sums[5])
            records.append(dict(index=i,parent=b['parent'],generation=b['generation'],jobs=n,
                sum_us=parts,mean_us={key:value/n for key,value in parts.items()},
                flush_prefix_jobs=len(flush['prefix']) if flush and flush['selected'] else 0,
                flush_entry_to_backend_bounds=bounds(lo,hi),
                TX_drain_to_flush_return_bounds=bounds(flush_remainder-hi,flush_remainder-lo),
                due_to_TX_drain_return_bounds=bounds(floor+lo,floor+hi),
                TX_drain_return_to_Host_exit_bounds=bounds(b['total_us']-floor-hi,b['total_us']-floor-lo),
                whole_job=dict(sum_us=b['total_us'],mean_us=b['total_us']/n)))
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as error:errors.append(str(error))
    return dict(version=2,records=records,errors=errors,observation_pass=not errors,
        full_population=not errors,joined_extrema_available=False,per_job_budget_verdict_available=False,
        native_publication_proven=False,CPU_bound=False,causation_proven=False,full_acceptance=False,
        scope='Same-population wall sums. Bounds split the unassigned flush interval before refresh return and after TX drain, including refused calls. No CPU, WCET or quality verdict.')


def body_preparation_observation(data,timing):
    """Join BODY preparation to the same bounded receipt and IRQ/task records."""
    from wake_budget_evidence import rows
    fields='version kind slot parent generation ticket prepared_us irq'
    output=[];errors=[]
    try:
        receipt=timing['receipt']
        costs=(timing['irq_cost'],timing['rejected_tx_cost'])
        if any(q['observation_pass'] is not True for q in (receipt,*costs)):
            raise ValueError('original receipt and TX cost gates must pass')
        records=rows(data,'SERVICE_BODY_PREPARED',fields)
        if len(records)!=data.count(b'[AUDIOPCM] SERVICE_BODY_PREPARED '):
            raise ValueError('malformed BODY preparation record')
        expected={(q['record']['kind'],q['record']['slot']):q['record'] for q in receipt['samples']}
        by_ticket={q['ticket']:q for group in costs for q in group['records']}
        if len(by_ticket)!=sum(len(q['records']) for q in costs):
            raise ValueError('duplicate TX cost ticket')
        required={key for key,r in expected.items() if key[0]==0 or
            by_ticket.get(r['ticket'],{}).get('measured') is True}
        seen=set()
        for stamp in records:
            if set(stamp)!=set(fields.split()) or any(type(v) is not int for v in stamp.values()) or stamp['version']!=1 or stamp['irq']:
                raise ValueError('invalid BODY preparation record')
            key=(stamp['kind'],stamp['slot']);r=expected[key]
            at=stamp['prepared_us']
            if (key in seen or (stamp['parent'],stamp['generation'],stamp['ticket'])!=(r['parent'],r['stream'],r['ticket']) or
                not 0<r['after_us']<=at<=r['observed_us']<2**64):
                raise ValueError('BODY preparation receipt identity or order mismatch')
            seen.add(key)
            cutoff=r['cutoff_us'] if r['assigned'] else None
            clock=r['observed_us']
            crossing=None
            if cutoff is not None:
                for boundary,point in (('receipt',r['after_us']),('body_prepared',at),('clock_observed',clock)):
                    if point>cutoff:
                        crossing=boundary;break
            cost=by_ticket.get(r['ticket'],{})
            overlap=None;start=None
            if cost.get('measured',True) and cost:
                window=cost['cost'];start=window['begin_us']
                if not r['after_us']<=start<=clock<=window['end_us']:
                    raise ValueError('BODY preparation TX cost window mismatch')
                if cutoff is not None and start<=cutoff<window['end_us']:
                    overlap={kind:bool(cost[k]['begin_us'] and cost[k]['begin_us']<=cutoff<cost[k]['end_us'])
                        for kind,k in (('irq','maximum'),('task','task'))}
            output.append(dict(record=stamp,receipt_after_us=r['after_us'],observed_us=clock,cutoff_us=cutoff,
                receipt_to_prepared_us=at-r['after_us'],prepared_to_clock_observed_us=clock-at,
                collector_begin_us=start,collector_start_gap_us=None if start is None else start-r['after_us'],
                first_late_boundary=crossing,maximum_interval_covers_cutoff=overlap))
        if required-seen or not output:
            raise ValueError('missing BODY preparation for a required TX sample')
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(observation_pass=not errors,errors=errors,records=output,full_population=False,
        CPU_bound=False,full_acceptance=False)


def main():
    """Offline replay/join only. No device access, reset, flash or media change."""
    import argparse,hashlib,json,subprocess,sys
    from pathlib import Path
    from service_timing_evidence import periodic_body_capture
    p=argparse.ArgumentParser(description='Strict same-source flush/TX critical-path join; no hardware operation')
    p.add_argument('campaign',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--budget-partition',action='store_true',help='also join complete per-STOP source/core population sums;no new budget or quality verdict')
    p.add_argument('--preclaim',action='store_true',help='join the retained same-ticket core dispatch and timer witnesses to the original collection cutoff')
    p.add_argument('--body-preparation',action='store_true',help='require and join the same-ticket prepared BODY boundary and TX collector')
    p.add_argument('--tx-expiry',action='store_true',help='join STOP counters and same-ticket local collection cutoff crossings')
    p.add_argument('--tx-cutoff',action='store_true',help='require both native STOP cutoff snapshots and cross-check the last rejected prefix')
    p.add_argument('--tx-stage-bounds',action='store_true',
        help='with --tx-expiry, bound each stage from its count and the total expired; no ticket assignment')
    p.add_argument('--rx-expiry',action='store_true',help='join STOP RX losses and saved local admission/dispatch deadline crossings')
    p.add_argument('--replay-current',action='store_true',
        help='verify original replay with the frozen reader, then report joins using the current reader')
    args=p.parse_args()
    if args.tx_stage_bounds and not args.tx_expiry:p.error('--tx-stage-bounds requires --tx-expiry')
    if args.tx_cutoff and not args.tx_expiry:p.error('--tx-cutoff requires --tx-expiry')
    if args.output.exists():p.error('new output path required')
    folder=args.campaign;manifest=json.loads((folder/'campaign.json').read_bytes())
    tools=manifest['periodic_observer_tools']
    if not tools or any(Path(name).name!=name or hashlib.sha256((folder/name).read_bytes()).hexdigest()!=sha for name,sha in tools.items()):
        raise ValueError('frozen observer inputs changed')
    original=json.loads((folder/'control-result.json').read_bytes())
    if args.replay_current:
        if 'service_timing_evidence.py' not in tools:
            raise ValueError('frozen normal observer entry is required')
        script=(
            'import sys, json\n'
            'from pathlib import Path\n'
            'folder = Path(sys.argv[1])\n'
            'sys.path.insert(0, str(folder))\n'
            'from service_timing_evidence import periodic_body_capture\n'
            'result = periodic_body_capture(folder)\n'
            'print(json.dumps(result))\n'
        )
        replay=json.loads(subprocess.check_output([sys.executable,'-IB','-c',script,str(folder.resolve())]))
    else:
        replay=periodic_body_capture(folder)
    if json.loads(json.dumps(replay))!=original:raise ValueError('normal observer replay differs from retained result')
    result=periodic_body_capture(folder) if args.replay_current else replay
    if len(result['boards'])!=2 or set(result['boards'])!=set(manifest['expected_boards']) or \
            {b['node'] for b in result['boards'].values()}!={1,2}:
        raise ValueError('two original board identities required')
    boards={}
    for serial,b in result['boards'].items():
        expected=manifest['expected_boards'][serial]
        if policy(expected)!=1:raise ValueError('explicit source distribution1 campaign required')
        if b.get('observation_pass') is False and isinstance(b.get('error'),str) and ('timing' not in b or 'formal' not in b):
            # The original observer can stop before opening a boot or before
            # deriving formal timing. Do not join another boot's timing or
            # turn an absent source witness into a zero-length source window.
            boards[serial]=dict(node=b['node'],build=expected['build'],image_sha256=expected['image_sha256'],
                selection=b.get('selection'),observer_error=b['error'],source_actual_spans_us=None,
                critical_path=dict(observation_pass=False,records=[],errors=[b['error']]))
            continue
        q=critical_path(b['timing'])
        formal=b['formal']
        boards[serial]=dict(node=b['node'],native_role=b['role'],build=expected['build'],image_sha256=expected['image_sha256'],
            build_manifest_sha256=b['build_manifest_sha256'],selection=b['selection'],
            source_actual_spans_us=[s['actual_source_span_us'] for s in formal['streams']] or None,critical_path=q)
        if args.budget_partition:
            flush=b['timing'].get('source_flush')
            # Older reports may supply only a critical-path prefix. Without
            # declared coverage it may not narrow the retained STOP bounds.
            if isinstance(flush,dict) and flush.get('observation_pass') is True and (
                    'selected' not in flush and 'all_jobs_profiled' not in flush):
                flush=None
            boards[serial]['budget_partition']=budget_partition(b['formal'],last_flush=flush)
        if args.tx_expiry:boards[serial]['tx_expiry']=tx_expiry_observation(b['formal'],b['timing'],stage_bounds=args.tx_stage_bounds)
        if args.preclaim or args.body_preparation or args.rx_expiry or args.tx_cutoff:
            from secure_pcm_evidence import campaign_boot_epoch
            raw,selection=campaign_boot_epoch(folder/(serial+'.uart.bin'),folder/'campaign.json',b['node']-1)
            if selection!=b['selection']:raise ValueError('raw source boot identity changed')
        if args.rx_expiry:boards[serial]['rx_expiry']=rx_expiry_observation(raw,b['formal'],b['timing'])
        if args.body_preparation:
            boards[serial]['body_preparation']=body_preparation_observation(raw,b['timing'])
        if args.preclaim or args.tx_cutoff:
            from relay_source_evidence import arm_observation
            build_raw=(Path(expected['build'])/'manifest.json').read_bytes()
            if hashlib.sha256(build_raw).hexdigest()!=b['build_manifest_sha256']:
                raise ValueError('source timer policy build identity changed')
            build=json.loads(build_raw)
        if args.tx_cutoff:
            boards[serial]['tx_cutoff']=tx_cutoff_observation(raw,build,formal,b['timing'],boards[serial]['tx_expiry'])
        if args.preclaim:
            arm={}
            if q['observation_pass']:
                owner=b['timing']['source_flush']['record']
                arm=arm_observation(raw,owner['parent'],owner['generation'],build.get('pcm_source_arm_version',0))
            # A fault can leave the formal reader intact but no STOP owner.
            # Carry the unavailable join as a failed observation.
            boards[serial]['preclaim']=preclaim_observation(q,formal['source_core_dispatch'],arm,
                formal.get('preclaim_trace'),formal.get('preclaim_irq'))
        if args.budget_partition:
            boards[serial]['residency_bounds']=[dict(parent=r['parent'],generation=r['generation'],ticket=r['ticket'],
                source_index=r['source_index'],outcome=r['outcome'],measured=r['cost_measured'],
                bounds=residency_bounds(r)) for r in q['records']]
    out=dict(version=1,campaign=str(folder.resolve()),campaign_sha256=hashlib.sha256((folder/'campaign.json').read_bytes()).hexdigest(),
        original_result_sha256=hashlib.sha256((folder/'control-result.json').read_bytes()).hexdigest(),
        original_quality_pass=original['pass'],original_observer_replay_identical=True,frozen_observer_files_verified=len(tools),
        boards=boards,observation_pass=all(b['critical_path']['observation_pass'] for b in boards.values()),
        new_hardware_rounds=0,full_acceptance=False,goal_complete=False)
    if args.budget_partition:
        out['version']=2
        out['observation_pass'] &= all(r['bounds'].get('available') is True for b in boards.values()
            for r in b.get('residency_bounds',()) if r['measured'])
    for key in ('budget_partition','preclaim','body_preparation','tx_expiry','rx_expiry','tx_cutoff'):
        if getattr(args,key):
            out['observation_pass'] &= all(b.get(key,{}).get('observation_pass') is True for b in boards.values())
    if args.replay_current:
        out.update(join_reader='current',current_observer_pass=result['pass'],
            current_reader_board_checks={sn:dict(b.get('checks',{})) if 'observer_error' in boards[sn]
                else dict(b['checks']) for sn,b in result['boards'].items()})
    if args.tx_stage_bounds:
        out['TX_stage_bounds_version']=1
    with args.output.open('x') as f:json.dump(out,f,indent=2);f.write('\n')
    print(json.dumps(dict(output=str(args.output),observation_pass=out['observation_pass'],original_quality_pass=original['pass'],
        joined=sum(len(b['critical_path']['records']) for b in boards.values()))))
    return 0 if out['observation_pass'] else 1





def core_linked(build):
    """Sized direct-call witnesses only, not dominance/all-IRQ/WCET proof."""
    from pathlib import Path
    from kernel_context_evidence import image_layout,selected_functions
    build=Path(build);layout=image_layout(build);asm=(build/'linked.asm').read_text()
    roots=('source_core_finish','source_host_leave','ws63_native_work_source_core_entry','ws63_native_work_source_core_read','audio_ws63_host_flush_submissions')
    names=[]
    for n in roots:
        match=[v['name'] for v in layout['functions'] if re.fullmatch(re.escape(n)+r'(?:\.(?:isra|constprop|part)\.\d+)?',v['name'])]
        if len(match)!=1:raise ValueError('one actual core-entry FUNC required: '+n)
        names.append(match[0])
    bodies=selected_functions(layout,asm,tuple(names))
    def targets(n):return [m[1] for _,op,arg in bodies[n]['instructions'] if op in ('jal','jal16','call','tail','j','j16') and (m:=re.search(r'<([^>]+)>$',arg)) and not m[1].startswith(n+'+')]
    paths={n:targets(n) for n in names};host=paths[names[4]]
    checks=dict(return_records=names[0] in paths[names[1]],actual_TX_then_entry= 'audio_backend_poll_tx' in host and names[2] in host and host.index('audio_backend_poll_tx')<host.index(names[2]),
        no_extra_clock_in_observers=all(not any(re.search(r'(tcxo|printk|alloc|Event|native_tx)',v) for v in paths[n]) for n in (names[0],names[2],names[3])),
        no_indirect_record=not any(op in ('jalr','jr') and arg!='ra' for _,op,arg in bodies[names[0]]['instructions']))
    if not all(checks.values()):raise ValueError('core entry selected call witness failed '+repr(checks))
    return dict(version=1,checks=checks,functions={n:{k:bodies[n][k] for k in ('address','size')} for n in names},direct_targets=paths,
        scope='actual sized selected call witnesses;entry stamp semantics proven separately by actual core test/source ownership,not whole CFG or WCET',full_acceptance=False)

def dispatch_linked(build):
    from pathlib import Path
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    build=Path(build);layout=image_layout(build);asm=(build/'linked.asm').read_text()
    names=('tx_poll','ws63_audio_source_dispatch','ws63_native_work_source_dispatch')
    actual=[]
    for n in names:
        found=[v['name'] for v in layout['functions'] if re.fullmatch(re.escape(n)+r'(?:\.(?:isra|constprop|part)\.\d+)?',v['name'])]
        if len(found)!=1:raise ValueError('one actual dispatch FUNC required: '+n)
        actual.append(found[0])
    code=selected_functions(layout,asm,actual);hook=code[actual[2]]['instructions']
    checks=dict(actual_core_hook_once=len(_sites(code[actual[0]]['instructions'],actual[1]))==1,
        platform_forward_once=len(_sites(code[actual[1]]['instructions'],actual[2]))==1,
        platform_no_clock_alloc_queue=not any(op=='jalr' or re.search(r'<[^>]*(?:tcxo|printk|alloc|Event|timer_|notify|fsm_event)[^>]*>',arg) for _,op,arg in code[actual[1]]['instructions']),
        hook_no_clock_alloc_queue_callback=not any(op=='jalr' or re.search(r'<[^>]*(?:tcxo|printk|alloc|Event|timer_|notify|fsm_event)[^>]*>',arg) for _,op,arg in hook),
        hook_lock=bool(_sites(hook,'__wrap_osal_irq_lock')) and bool(_sites(hook,'__wrap_osal_irq_restore')))
    if not all(checks.values()):raise ValueError('core dispatch selected witness '+repr(checks))
    return dict(checks=checks,functions={n:{k:code[n][k] for k in ('address','size')} for n in actual},scope='selected sized call/clock-free record witnesses;not full CFG or temporal proof',full_acceptance=False)


def preclaim_trace_linked(build,*,irq=False):
    from pathlib import Path
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _reachable,_sites,logical_tail_sites
    build=Path(build)
    hook='ws63_native_work_source_preclaim'
    origin='platform_transmit'
    security='audio_session_backend_transmit_origin'
    update='ws63_service_update_submit_periodic'
    dispatch='ws63_native_work_source_dispatch'
    layout=image_layout(build)
    names=(hook,origin,security,update)
    if irq:
        resolved=[x['name'] for x in layout['functions'] if
            re.fullmatch(r'preclaim_irq_end(?:\.(?:constprop|isra)\.\d+)?',x['name'])]
        if len(resolved)!=1:raise ValueError('one actual preclaim IRQ close FUNC required')
        closer=resolved[0]
        handoff='ws63_native_work_source_tx_timing'
        claim='ws63_service_timing_submit_periodic'
        timing='ws63_service_timing_submit'
        names+=(dispatch,closer,handoff,claim,timing)
    code=selected_functions(layout,(build/'linked.asm').read_text(),names)
    def calls(source,target):
        return _sites(code[source]['instructions'],target)
    def bracketing(owner,operation):
        body=code[owner]['instructions']
        points,_=logical_tail_sites(body,hook)
        witness=calls(owner,operation)
        if len(points)!=2 or len(witness)!=1:return False
        enter,leave=points;guard=witness[0]
        # A successful guard may branch back to the joined leave site. GCC
        # also may share one hook tail between two different local calls.
        return (_reachable(body,enter,guard,{leave}) and _reachable(body,guard,leave,{enter}) and
            not _reachable(body,body[0][0],guard,{enter}))
    origin_points,_=logical_tail_sites(code[origin]['instructions'],hook)
    origin_query=calls(origin,'audio_backend_tx_origin')
    checks=dict(origin_after_query=len(origin_query)==1 and sum(x>origin_query[0] for x in origin_points)==1,
        secure_bracket=bracketing(security,'audio_service_session_security_ready'),
        update_bracket=bracketing(update,'ws63_native_iob_update_timeline'),
        one_local_clock_site=len(calls(hook,'uapi_tcxo_get_us'))==1,
        no_queue_allocation_or_logging=not any(op=='jalr' or re.search(
            r'<[^>]*(?:printk|alloc|Event|notify|timer_|fsm_event)[^>]*>',arg) for _,op,arg in code[hook]['instructions']))
    if irq:
        stamps,_=logical_tail_sites(code[claim]['instructions'],'uapi_tcxo_get_us')
        submits=calls(claim,timing)
        transfers=calls(timing,handoff)
        groups=calls(timing,'ws63_native_tx_current_group')
        starts=calls(claim,'ws63_irq_cost_begin')
        claim_code=code[claim]['instructions']
        if starts:
            # The measured and unmeasured branches each close the receipt.
            # Follow the actual CFG for the additional BODY-prepared stamp.
            before=stamps[0] if stamps else 0
            arm=starts[0]
            stamp_pair=len(stamps)==4 and len(submits)==1 and not _reachable(claim_code,claim_code[0][0],arm,{before})
            if stamp_pair:
                after=[p for p in stamps[1:] if _reachable(claim_code,before,p,{arm}) and
                    _reachable(claim_code,p,arm,set())]
                prepared=[p for p in stamps[1:] if _reachable(claim_code,arm,p,{submits[0]}) and
                    _reachable(claim_code,p,submits[0],set())]
                stamp_pair=len(after)==len(prepared)==1 and after[0]!=prepared[0]
            checks.update(receipt_arms_existing_collector=len(starts)==1 and len(calls(claim,'ws63_irq_cost_end'))==1,
                prepared_stamp_on_collected_path=stamp_pair)
        else:
            stamp_pair=len(stamps)==2 and len(submits)==1 and stamps[0]<stamps[1]<submits[0]
        checks.update(dispatch_starts_existing_observer=len(calls(dispatch,'ws63_irq_cost_begin'))==1,
            same_collector_handoff_and_cleanup=len(calls(handoff,closer))==1 and
                len(calls(closer,'ws63_irq_cost_split'))==len(calls(closer,'ws63_irq_cost_end'))==1,
            stamp_pair_precedes_submit=stamp_pair,
            submit_transfers_before_group=len(transfers)==len(groups)==1 and
                _reachable(code[timing]['instructions'],transfers[0],groups[0],set()))
    if not all(checks.values()):raise ValueError('preclaim selected call witness '+repr(checks))
    return dict(checks=checks,functions={n:{k:code[n][k] for k in ('address','size')} for n in names},
        scope='Selected sized ELF callsites. Source-owner and timing limits are checked separately.',full_acceptance=False)


if __name__=='__main__':raise SystemExit(main())
