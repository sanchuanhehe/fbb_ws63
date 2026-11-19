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
    from wake_budget_evidence import _sites
    names=('ws63_service_channel_body_task_service',)
    selected=selected_functions(image_layout(build),assembly,names)
    code=selected[names[0]]['instructions'];sites=lambda n:_sites(code,n)
    checks=dict(two_same_due_paths=len(sites('ws63_service_channel_poll_due'))==2,
        two_same_public_RX_paths=len(sites('audio_backend_poll_rx'))==2,
        one_native_ingress=len(sites('ws63_service_channel_poll_rx_entry'))==1,
        held_readiness_queried=len(sites('audio_periodic_next_delivery'))==1,
        both_post_callback_STOP_fences=len(sites('receive_admission'))==2)
    if not all(checks.values()):raise ValueError('held-first selected call sites differ '+repr(checks))
    return dict(checks=checks,selected=selected,full_acceptance=False,
        scope='exact FUNC extent call-site multiplicity only; branch/order/STOP semantics tested with actual C and FIFO; no complete CFG/ROM/timing bound')
