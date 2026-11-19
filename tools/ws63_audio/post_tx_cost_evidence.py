"""Bounded existing collector after pre-RX TX return; no CPU/RF/media pass."""
from secure_pcm_evidence import _row
from wake_budget_evidence import rows
from service_timing_evidence import irq_cost_integrity


def observation(data,version,parent,generation):
    tags=('POST_TX_COST_OWNER','POST_TX_COST','POST_TX_COST_MAX','POST_TX_COST_TASK')
    present=any(b'[AUDIOPCM] '+x.encode()+b' ' in data for x in tags)
    if type(version) is not int or version not in (0,1):return dict(observation_pass=False,errors=['typed post-TX cost required'])
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    errors=[];joined=[]
    try:
        scope=_row(data,'SOURCE_JOB_SCOPE','parent generation samples','PCM')
        if not scope or scope['parent']!=parent or scope['generation']!=generation or not 0<scope['samples']<=4:raise ValueError('current source scope required')
        jobs=rows(data,'SOURCE_JOB_SAMPLE','slot parent generation index ticket post host_exit_us')
        flush=rows(data,'SOURCE_FLUSH_SAMPLE','version slot parent generation index ticket post steps error tx_us rx_us')
        owner=rows(data,tags[0],'version slot parent generation index ticket post read started finished begin_result end_result irq')
        costs=rows(data,tags[1],'version slot parent generation ticket result valid begin_us end_us total_us irq')
        maximum=rows(data,tags[2],'version slot parent generation ticket calls completed nested depth errors overflow number handler begin_us end_us irq')
        tasks=rows(data,tags[3],'version slot parent generation ticket switches away_us number begin_us end_us irq')
        if any(len(a)!=scope['samples'] for a in (jobs,flush,owner,costs,maximum,tasks)):raise ValueError('missing/duplicate post-TX records')
        for i,(j,f,o,c,m,t) in enumerate(zip(jobs,flush,owner,costs,maximum,tasks)):
            if any(q['slot']!=i or q['parent']!=parent or q['generation']!=generation or q['ticket']!=j['ticket'] or q.get('irq',0) for q in (j,f,o,c,m,t)):raise ValueError('post-TX source owner mismatch')
            if any(q['version']!=1 for q in (f,o,c,m,t)) or any(o[k]!=j[k] or f[k]!=j[k] for k in ('index','post')):raise ValueError('post-TX version/post mismatch')
            if o['read'] or o['started']!=1 or o['finished']!=1 or o['begin_result'] or o['end_result'] or f['steps']!=3 or f['error']:raise ValueError('post-TX incomplete/foreign/failed collector')
            irq_cost_integrity(c,m,t)
            if not 0<f['tx_us']<=c['begin_us']<=f['rx_us']<=c['end_us']<=j['host_exit_us']:raise ValueError('post-TX interval outside actual source job')
            joined.append(dict(owner=o,cost=c,maximum=m,task=t,wall_us=c['end_us']-c['begin_us'],
                non_IRQ_wall_us=c['end_us']-c['begin_us']-c['total_us'],task_and_IRQ_may_overlap=True))
    except (KeyError,ValueError,TypeError) as e:errors.append(str(e))
    return dict(selected=True,records=joined,errors=errors,observation_pass=not errors,
        scope='current source first4: after TX return through guarded RX/rearm/callback return; IRQ hooks exclude entry/exit/observer overhead',CPU_bound=False,full_acceptance=False)


def linked(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('ws63_native_work_flush_step','post_tx_cost_begin','post_tx_cost_end','source_host_leave')
    chosen=selected_functions(image_layout(build),assembly,names);b={n:v['instructions'] for n,v in chosen.items()}
    checks=dict(step_calls_begin=bool(_sites(b[names[0]],names[1])),begin_original_collector=bool(_sites(b[names[1]],'ws63_irq_cost_begin')),
        callback_exit_calls_end=bool(_sites(b[names[3]],names[2])),end_original_collector=bool(_sites(b[names[2]],'ws63_irq_cost_end')))
    if not all(checks.values()):raise ValueError('post-TX cost linked boundary missing: '+repr(checks))
    return dict(checks=checks,selected=chosen,scope='sized ELF call witnesses; model proves step/owner selection, not full CFG/WCET',full_acceptance=False)
