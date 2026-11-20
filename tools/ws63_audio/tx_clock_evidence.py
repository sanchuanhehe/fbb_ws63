"""TX-only current-copy/original-Host route audit. Offline; no device operations."""
from controller_clock_evidence import _records,STAMP,stamp_match
from secure_pcm_evidence import _row
from wake_budget_evidence import rows

ROUTE='version kind slot parent generation ticket route copy_result host_result irq'
SCOPE='version parent generation calls copy host blocked host_failed usable empty reference age pair project admission age_limit_us span_limit_us bound_verified irq'


def prefixes(data):
    routes=_records(data,'TX_CLOCK_ROUTE',ROUTE)
    stamps=_records(data,'TX_CLOCK_COPY',STAMP)
    if len({(r['kind'],r['slot']) for r in routes})!=len(routes):raise ValueError('duplicate TX route')
    if len({(r['kind'],r['slot']) for r in stamps})!=len(stamps):raise ValueError('duplicate TX copy stamp')
    return routes,{(s['kind'],s['slot']):s for s in stamps}


def miss(result,reason):
    return result==-4 and reason in (1,4) or result==-7 and reason in (2,3)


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
