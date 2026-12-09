"""TX-only current-copy/original-Host route audit. Offline; no device operations."""
from controller_clock_evidence import _records,STAMP,stamp_match
from secure_pcm_evidence import _row
from wake_budget_evidence import rows

ROUTE='version kind slot parent generation ticket route copy_result host_result irq'
SCOPE='version parent generation calls copy host blocked host_failed usable empty reference age pair project admission age_limit_us span_limit_us bound_verified irq'
TIMEOUT_POINT='TX_TIMEOUT_COPY_POINT'


def prefixes(data):
    routes=_records(data,'TX_CLOCK_ROUTE',ROUTE)
    stamps=_records(data,'TX_CLOCK_COPY',STAMP)
    if len({(r['kind'],r['slot']) for r in routes})!=len(routes):raise ValueError('duplicate TX route')
    if len({(r['kind'],r['slot']) for r in stamps})!=len(stamps):raise ValueError('duplicate TX copy stamp')
    return routes,{(s['kind'],s['slot']):s for s in stamps}


def miss(result,reason):
    return result==-4 and reason in (1,4) or result==-7 and reason in (2,3)


def timeout_points(data):
    fields='version kind slot parent stream ticket query_us irq'
    points=rows(data,TIMEOUT_POINT,fields)
    keys=[(p['kind'],p['slot']) for p in points]
    if len(keys)!=len(set(keys)) or len(points)!=data.count(b'[AUDIOPCM] TX_TIMEOUT_COPY_POINT '):
        raise ValueError('duplicate or malformed fallback prefix')
    if any(set(p)!=set(fields.split()) or p['version']!=1 or p['kind'] not in (0,1) or
           not 0<=p['slot']<4 or p['irq'] or not 0<p['query_us']<2**64 for p in points):
        raise ValueError('invalid fallback prefix')
    return dict(zip(keys,points))


def check_timeout_point(p,receipt,clock,reference):
    query=p['query_us']
    if (any(p[k]!=receipt[k] for k in ('kind','slot','parent','stream','ticket')) or
        receipt['irq'] or clock['irq'] or reference['irq'] or
        clock['generation']!=reference['generation'] or clock['generation']!=reference['owner'] or
        clock['generation']!=p['parent'] or reference['role']!=1 or reference['sequence']<=0 or
        not 0<receipt['before_us']<=receipt['after_us']<=query<=receipt['observed_us'] or
        not 0<clock['before_us']<=clock['after_us']<=query or clock['after_us']-clock['before_us']>1000 or
        not 0<reference['observed_us']<=clock['before_us'] or query-reference['observed_us']>100000 or
        query-clock['after_us']>15000):
        raise ValueError('fallback copy, query or receipt identity/time mismatch')


def timeout_fallback(data,parent,role,version):
    """Counts an admitted clock read separately from accepted native work."""
    if type(version) is not int or version not in (0,1) or type(role) is not int or role not in (0,1):
        raise ValueError('typed TX timeout fallback policy and role required')
    label='TX_CLOCK_TIMEOUT_FALLBACK'
    if not version:return dict(selected=False,observation_pass=all(
        b'[AUDIOPCM] '+tag.encode()+b' ' not in data for tag in (label,TIMEOUT_POINT)))
    integers='version parent attempted usable published saturated first_stream first_ticket first_counter irq'
    ledger=_row(data,label,integers,'PCM')
    tx=_row(data,'SERVICE_TIMING_SCOPE','generation source_generation attempts accepted','PCM')
    valid=bool(ledger and tx and set(ledger)==set(integers.split())|{'scope'} and
        ledger['version']==version and tx['generation']==ledger['parent']==parent and
        ledger['irq']==ledger['saturated']==0 and ledger['scope']=='owned-T-body-local-timer-not-air' and
        0<=ledger['published']<=ledger['usable']<=ledger['attempted']<2**32 and
        (role==1 or ledger['attempted']==0) and
        (0<ledger['first_stream']<2**32 and 0<ledger['first_ticket']<2**32 and
         0<=ledger['first_counter']<2**64 if ledger['published'] else
         ledger['first_stream']==ledger['first_ticket']==ledger['first_counter']==0))
    points={};errors=[]
    totals=None
    try:
        # The timing summary only retains the final stream. The fallback
        # ledger survives normal STOP/START, so use all retired streams.
        cycles=rows(data,'CYCLE_TX_REJECT','version index parent generation valid attempts accepted rejected irq')
        if not cycles or any(r['version']!=1 or r['index']!=i or r['parent']!=parent or r['valid']!=1 or r['irq'] or
                not 0<r['generation']<2**32 or not 0<=r['accepted']<=r['attempts']<2**32 or
                r['attempts']!=r['accepted']+r['rejected'] for i,r in enumerate(cycles)):
            raise ValueError('incomplete retired TX populations')
        generations=[r['generation'] for r in cycles]
        if len(generations)!=len(set(generations)) or not tx or any(tx[k]!=cycles[-1][j]
                for k,j in (('source_generation','generation'),('attempts','attempts'),('accepted','accepted'))):
            raise ValueError('retired TX population and final timing summary disagree')
        totals={k:sum(r[k] for r in cycles) for k in ('attempts','accepted')}
        if valid and (ledger['attempted']>totals['attempts'] or ledger['published']>totals['accepted'] or
                ledger['published'] and not any(r['generation']==ledger['first_stream'] and r['accepted'] for r in cycles)):
            raise ValueError('fallback exceeds its parent TX population')
        points=timeout_points(data)
        if points:
            if not valid or role!=1 or len(points)>ledger['usable'] or sum(k[0]==0 for k in points)>ledger['published']:
                raise ValueError('fallback prefix exceeds owning T ledger')
            receipts=rows(data,'SERVICE_SDU_RECEIPT','kind slot parent stream ticket before_us after_us observed_us irq')
            for (kind,slot),p in points.items():
                def unique(tag,fields,kind_field=False):
                    matches=[q for q in rows(data,tag,'slot '+fields) if q['slot']==slot and (not kind_field or q['kind']==0)]
                    if len(matches)!=1:raise ValueError('missing or repeated '+tag)
                    return matches[0]
                matches=[q for q in receipts if (q['kind'],q['slot'])==(kind,slot)]
                if len(matches)!=1 or p['parent']!=parent:raise ValueError('missing or repeated fallback receipt')
                if kind==0:
                    cap=unique('SERVICE_T_CAPTURE','kind generation source_generation ticket before_us after_us observed_us counter irq',True)
                    ref=unique('SERVICE_T_REFERENCE','kind generation owner sequence role observed_us irq',True)
                    if (cap['source_generation'],cap['ticket'],cap['observed_us'])!=(p['stream'],p['ticket'],matches[0]['observed_us']):
                        raise ValueError('fallback accepted capture mismatch')
                    if (p['stream'],p['ticket'])==(ledger['first_stream'],ledger['first_ticket']) and cap['counter']!=ledger['first_counter']:
                        raise ValueError('first fallback counter mismatch')
                else:
                    rejected=unique('SERVICE_REJECT','generation source_generation ticket stage flags observed_us irq')
                    if (rejected['generation'],rejected['source_generation'],rejected['ticket'],rejected['observed_us'],rejected['irq'])!=(parent,p['stream'],p['ticket'],matches[0]['observed_us'],0) or rejected['stage'] not in (2,3) or not rejected['flags']&2:
                        raise ValueError('fallback rejected capture mismatch')
                    cap=unique('SERVICE_REJECT_CAPTURE','generation before_us after_us irq')
                    ref=unique('SERVICE_REJECT_REFERENCE','generation owner sequence role observed_us irq')
                check_timeout_point(p,matches[0],cap,ref)
        if valid and ledger['published']:
            accepted=rows(data,'SERVICE_T_CAPTURE','kind slot source_generation ticket')
            for a in accepted:
                if a['kind']==0 and (a['source_generation'],a['ticket'])==(ledger['first_stream'],ledger['first_ticket']) and (0,a['slot']) not in points:
                    raise ValueError('first retained fallback lacks its copy prefix')
    except (ValueError,KeyError,TypeError) as exc:
        errors.append(str(exc))
    return dict(selected=True,record=ledger,retired_tx_totals=totals,points=list(points.values()),errors=errors,
        observation_pass=valid and not errors,full_acceptance=False)


def observation(data,parent,version=0):
    if type(version) is not int or version not in (0,1):raise ValueError('typed TX copy-first version0/1 required')
    present=any(b'[AUDIOPCM] '+t in data for t in (b'TX_CLOCK_SCOPE ',b'TX_CLOCK_ROUTE ',b'TX_CLOCK_COPY '))
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    checks={};scope=None;routes=[];stamps={};errors=[]
    try:
        scope=_row(data,'TX_CLOCK_SCOPE',SCOPE,'PCM');routes,stamps=prefixes(data)
        if data.count(b'[AUDIOPCM] TX_CLOCK_SCOPE ')!=1 or not scope:raise ValueError('one typed TX scope required')
        checks['owner_policy']=scope['version']==1 and scope['parent']==parent and scope['irq']==scope['bound_verified']==0 and scope.get('lifetime')=='parent' and scope['age_limit_us']==15000 and scope['span_limit_us']==1000
        checks['ledger']=scope['calls']==scope['copy']+scope['host']+scope['blocked']==sum(scope[k] for k in ('usable','empty','reference','age','pair','project','admission')) and scope['copy']==scope['usable'] and scope['host_failed']<=scope['host'] and scope['calls']>0
        cap=rows(data,'SERVICE_T_CAPTURE','kind slot generation source_generation ticket before_us after_us local observed_us')
        refs=rows(data,'SERVICE_T_REFERENCE','kind slot generation owner sequence role')
        rejected=rows(data,'SERVICE_REJECT','slot generation source_generation ticket stage flags')
        accepted=[c for c in cap if c['kind']==0]
        wanted={(0,r['slot']) for r in accepted}|{(1,r['slot']) for r in rejected}
        checks['prefix_complete']=set((r['kind'],r['slot']) for r in routes)==wanted and set(stamps)=={(r['kind'],r['slot']) for r in routes if r['route']}
        valid=True
        for r in routes:
            key=r['kind'],r['slot'];stamp=stamps.get(key)
            valid &= r['version']==1 and r['parent']==parent and r['generation']==scope['generation'] and r['irq']==0 and r['route'] in range(4)
            point=next((p for p in (accepted if not r['kind'] else rejected) if p['slot']==r['slot']),None)
            valid &= bool(point and point['ticket']==r['ticket'])
            if r['route']==0:
                valid &= bool(r['kind']==1 and point and point['stage']==0 and stamp is None);continue
            valid &= bool(stamp and all(stamp[k]==r[k] for k in ('kind','slot','parent','generation','irq')) and stamp['token']==r['ticket'] and stamp['result']==r['copy_result'])
            if not stamp:continue
            ordinary=miss(r['copy_result'],stamp['reason'])
            valid &= (r['route']==1 and r['copy_result']==stamp['reason']==0 and stamp['valid']==1 and r['host_result']==-2 or
                      r['route']==2 and ordinary and stamp['valid']==0 or
                      r['route']==3 and r['copy_result']!=0 and not ordinary and stamp['valid']==0 and r['host_result']==-2)
            if not r['kind']:
                valid &= r['route'] in (1,2) and (r['route']!=2 or r['host_result']==0)
                if r['route']==1:
                    ref=next((p for p in refs if p['kind']==0 and p['slot']==r['slot']),{})
                    valid &= stamp_match(stamp,dict(point,local_tick=point['local']),ref,parent,r['generation'],r['ticket'],0)
        checks['prefix_routes']=bool(valid);checks['syntax']=True
    except (ValueError,KeyError,TypeError) as exc:errors.append(str(exc));checks['syntax']=False
    return dict(selected=True,scope_record=scope,checks=checks,routes=routes,stamps=list(stamps.values()),errors=errors,observation_pass=all(checks.values()),scope='Parent-lifetime route counts and bounded retained-stream accepted/rejected prefixes; not pure CPU/RF/clock-bound or peer delivery',full_acceptance=False)


def linked(assembly,build):
    from kernel_context_evidence import selected_functions,image_layout
    from relay_budget_evidence import _sites
    names=('ws63_service_timing_submit','tx_clock_copy','project_rx_owned','ws63_service_timing_origin','tx_clock_report','tx_clock_point')
    layout=image_layout(build);actual=[]
    for n in names:
        matches=[f['name'] for f in layout['functions'] if f['name']==n or f['name'].startswith(n+'.constprop.')]
        if len(matches)!=1:raise ValueError('one sized ELF function/constprop required: '+n)
        actual.append(matches[0])
    selected=selected_functions(layout,assembly,actual)
    chosen={n:selected[a] for n,a in zip(names,actual)};b={n:p['instructions'] for n,p in chosen.items()}
    checks=dict(TX_queries_existing_copy=len(_sites(b[names[0]],names[1]))==1,
        one_copy_query=len(_sites(b[names[1]],'ws63_native_llcp_controller_clock'))==1,
        original_Host_fallback=len(_sites(b[names[0]],'ws63_native_llcp_task_clock'))==1,
        strict_RX_unchanged=len(_sites(b[names[2]],'ws63_native_llcp_controller_clock'))==1 and not _sites(b[names[2]],'ws63_native_llcp_task_clock'),
        source_origin_unchanged=len(_sites(b[names[3]],'ws63_native_llcp_task_clock'))==1,
        no_online_log=not _sites(b[names[0]],'osal_printk') and not _sites(b[names[1]],'osal_printk'))
    if not all(checks.values()):raise ValueError('TX clock route link witnesses: '+repr(checks))
    return dict(checks=checks,selected=chosen,scope='Sized final ELF calls; fallback predicate exercised by actual C tests, not whole CFG/IRQ/ROM timing proof',full_acceptance=False)


def linked_timeout(assembly,build,*,split=False):
    from kernel_context_evidence import selected_functions,image_layout
    from relay_budget_evidence import _sites
    names=('ws63_service_timing_submit','tx_timeout_clock','project_rx_owned','ws63_service_timing_origin')
    layout=image_layout(build)
    actual=[]
    for name in names:
        matches=[f['name'] for f in layout['functions'] if f['name']==name or f['name'].startswith(name+'.constprop.')]
        if len(matches)!=1:raise ValueError('one sized ELF function required: '+name)
        actual.append(matches[0])
    found=selected_functions(layout,assembly,actual)
    selected={name:found[a] for name,a in zip(names,actual)}
    def calls(source,target):
        return len(_sites(selected[source]['instructions'],target))
    tx,rescue,rx,origin=names
    host='ws63_native_llcp_task_clock'
    controller='ws63_native_llcp_controller_clock'
    checks=dict(original_TX_Host=calls(tx,host)==1,
        one_TX_fallback=calls(tx,rescue)==1 and not calls(tx,controller),
        fallback_read_only=calls(rescue,controller)==1 and not calls(rescue,host),
        strict_RX=calls(rx,controller)==1 and not calls(rx,host),
        original_origin=calls(origin,host)==1 and not calls(origin,rescue),
        no_active_log=all(not calls(name,'osal_printk') for name in (tx,rescue)))
    if split:
        rx_controller='ws63_native_llcp_rx_controller_clock'
        del checks['strict_RX']
        checks['separate_RX']=calls(rx,rx_controller)==1 and not any((calls(rx,controller),calls(rx,host),
            calls(rescue,rx_controller),calls(tx,rx_controller)))
    if not all(checks.values()):raise ValueError('TX timeout clock link witnesses: '+repr(checks))
    return dict(checks=checks,functions={n:{k:v[k] for k in ('address','size')} for n,v in selected.items()},
        scope='Selected final ELF calls only; C tests exercise fallback predicates; no RF or WCET evidence',
        full_acceptance=False)
