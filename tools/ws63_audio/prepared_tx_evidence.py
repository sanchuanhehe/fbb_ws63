"""Prepared-source ordering witnesses, not TX/RF/latency acceptance. Offline only."""
from secure_pcm_evidence import _row
from wake_budget_evidence import rows


def observation(data,parent,version):
    if type(version) is not int or version not in (0,1):raise ValueError('typed prepared TX order version required')
    tags=(b'PREPARED_TX_ORDER ',b'PREPARED_TX_POINT ')
    present=any(b'[AUDIOPCM] '+t in data for t in tags)
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    checks={};points=[]
    scope=_row(data,'PREPARED_TX_ORDER','version parent checks preferred gated receive_urgent sink_urgent unknown clock_invalid saturated samples capacity omitted lead_us irq','PCM')
    try:
        points=rows(data,'PREPARED_TX_POINT','version slot parent generation ticket now_us receive_us sink_us irq')
        checks['syntax']=True
    except ValueError:checks['syntax']=False
    checks['scope']=bool(scope and scope['version']==1 and scope['parent']==parent and scope.get('scope')=='endpoint-lifetime-order-hint' and
        scope['irq']==scope['saturated']==0 and scope['capacity']==4 and scope['lead_us']==2250 and
        all(type(v) is int and 0<=v<2**32 for k,v in scope.items() if k!='scope'))
    checks['accounting']=bool(scope and scope['checks']==sum(scope[k] for k in ('preferred','gated','receive_urgent','sink_urgent','unknown','clock_invalid')) and
        scope['samples']==min(4,scope['preferred']) and scope['omitted']==max(0,scope['preferred']-4) and
        [p['slot'] for p in points]==list(range(scope['samples'])))
    checks['bounded_prefix']=bool(scope and all(p['version']==1 and p['parent']==parent and p['irq']==0 and
        0<p['generation']<2**32 and 0<p['ticket']<2**32 and 0<p['now_us']<2**64-scope['lead_us'] and
        all(p[k]==0 or p['now_us']+scope['lead_us']<p[k]<2**64 for k in ('receive_us','sink_us')) for p in points))
    checks['exercised']=bool(scope and scope['preferred']>0)
    return dict(selected=True,checks=checks,record=scope,points=points,observation_pass=all(checks.values()),
        scope='Read-only future-deadline preference for an already copied SDU. Prefix is not proof every preferred branch transmitted; original guards/receipt/retirement remain separate.',
        whole_IRQ_bound=False,RF_proven=False,full_acceptance=False)


def linked(assembly,build):
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('ws63_audio_control_poll','pcm_prepared_source_entry','audio_pcm_endpoint_prepared_tx_first','pcm_priority_pass',
        'audio_ws63_host_flush_submissions','audio_service_session_body_task_service')
    selected=selected_functions(image_layout(build),assembly,names);b={k:v['instructions'] for k,v in selected.items()}
    edge=lambda a,c:bool(_sites(b[a],c))
    checks=dict(root_uses_order_owner=edge(names[0],names[1]),fresh_endpoint_preference=edge(names[1],names[2]),
        same_priority_flush=edge(names[1],names[3]) and edge(names[3],names[4]),entry_service_retained=edge(names[1],names[5]),
        fresh_deadline_queries=all(edge(names[2],n) for n in ('audio_ws63_host_next_receive','audio_backend_next_playout','uapi_tcxo_get_us','audio_get_state','audio_backend_generation')),
        same_TX_guards=all(edge(names[4],n) for n in ('audio_session_backend_poll','audio_backend_poll_tx','audio_service_session_pre_tx_ingress',names[5])),
        preference_no_direct_data_or_radio=not any(op=='jalr' or re.search(r'<[^>]*(?:printk|alloc|transmit|audio_submit|native_|callback|notify)[^>]*>',arg) for _,op,arg in b[names[2]]))
    if not all(checks.values()):raise ValueError('prepared TX ordering call witness failed: '+repr(checks))
    return dict(version=1,checks=checks,selected=selected,scope='Sized ELF call witnesses plus actual C branch tests; not whole CFG/IRQ bound/RF/acceptance',full_acceptance=False)
