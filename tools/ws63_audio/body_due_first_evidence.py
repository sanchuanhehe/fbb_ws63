"""Cold selected order/ledger witnesses; no claim that a pass delivered an SDU."""
from secure_pcm_evidence import _row


def observation(data,version,parent):
    if type(version) is not int or version not in (0,1) or type(parent) is not int or not 0<parent<2**32:
        return dict(observation_pass=False,error='typed revision and parent required',full_acceptance=False)
    marker=b'[AUDIOPCM] BODY_DUE_FIRST_'
    if not version:return dict(selected=False,observation_pass=marker not in data,full_acceptance=False)
    p=_row(data,'BODY_DUE_FIRST_POLICY','version entry_only native_budget max_passes irq','PCM')
    q=_row(data,'BODY_DUE_FIRST_SCOPE','version parent generation epoch queries due completed irq','PCM')
    t=_row(data,'BODY_TASK_SERVICE','version parent generation epoch entry post_tx gated deferred dispatch_runs errors reentry running saturated irq','PCM')
    checks=dict(policy=p==dict(version=1,entry_only=1,native_budget=1,max_passes=2,scope='held-before-ingress-same-guards',irq=0),
        owner=bool(q and t and q['version']==t['version']==1 and q['parent']==t['parent']==parent and
            q['generation']==t['generation']>0 and q['epoch']==t['epoch']>0 and q['irq']==t['irq']==0 and
            t['errors']==t['reentry']==t['running']==t['saturated']==0),ledger=False,exercised=False)
    if q and t:
        checks['ledger']=bool(all(0<=q[k]<2**32 for k in ('queries','due','completed')) and
            q['completed']<=q['due']<=q['queries']<=t['entry'])
        checks['exercised']=q['completed']>0
    return dict(selected=True,policy=p,record=q,service=t,checks=checks,observation_pass=all(checks.values()),
        full_acceptance=False,scope='same-owner entry pass counters, not successful SDU/CPU/latency/RF; formal content/consumption/cutoff gates remain separate')


def linked(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites,_reachable,logical_tail_sites
    names=('ws63_service_channel_body_task_service','body_dispatch_owned')
    selected=selected_functions(image_layout(build),assembly,names)
    code=selected[names[0]]['instructions'];dispatch=selected[names[1]]['instructions']
    calls,thunks=logical_tail_sites(code,'body_dispatch_owned')
    ingress=_sites(code,'ws63_service_channel_poll_rx_entry');peek=_sites(code,'audio_periodic_next_delivery')
    due=_sites(dispatch,'ws63_service_channel_poll_due');app=_sites(dispatch,'audio_backend_poll_rx');fence=_sites(dispatch,'receive_admission')
    pre=[p for p in calls if len(peek)==1 and _reachable(code,peek[0],p,set(ingress))]
    post=[p for p in calls if len(ingress)==1 and _reachable(code,ingress[0],p,set(calls)-{p})]
    checks=dict(two_same_guarded_dispatch_invocations=len(calls)==2,
        one_native_ingress=len(ingress)==1,held_readiness_queried=len(peek)==1,
        held_before_ingress=len(pre)==1 and _reachable(code,pre[0],ingress[0],set(post)),
        original_dispatch_after_ingress=len(post)==1 and not set(pre)&set(post),
        same_due_public_STOP_path=bool(len(due)==len(app)==len(fence)==1 and
            _reachable(dispatch,due[0],app[0],set()) and _reachable(dispatch,app[0],fence[0],set()) and
            not _reachable(dispatch,dispatch[0][0],app[0],set(due))),
        outer_has_no_direct_application_delivery=not _sites(code,'audio_backend_poll_rx'))
    if not all(checks.values()):raise ValueError('held-first selected call sites differ '+repr(checks))
    return dict(checks=checks,selected=selected,thunks=thunks,full_acceptance=False,
        scope='exact FUNC extents and selected local call/CFG witnesses; actual C tests cover readiness/STOP/ownership. Not whole CFG/dataflow/ROM/IRQ/timing proof')
