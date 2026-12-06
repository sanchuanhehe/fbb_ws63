"""Exact retained standard BODY SDK two-stream observation, never full acceptance.

Reuses the native/periodic/callback/STOP parsers. Single-stream timing, first
raw packet and RF claims remain separate; no opaque result is promoted.
"""
from pcm_profile import body_restart_policy,service_duration_ms,cycle_tx_reject_policy
from pcm_restart_evidence import cycle_time_observation,cycle_sample_observation,cycle_native_observation,restart_observation,cycle_tx_reject_observation
from retained_restart_evidence import observation as retained_observation
from stop_tail_evidence import cycle_tails,cancel_observation
from control_journal_evidence import control_journal_observation
from secure_pcm_evidence import _row,retained_identity_observation


def stop_policy(data,node,tail,mode):
    """Explicit local CANCEL2 or the original normal DRAIN; no inferred mode."""
    if type(mode) is not int or mode not in (0,2):raise ValueError('typed BODY STOP mode0/2 required')
    if mode:return cancel_observation(data,node,tail,mode)
    records=[q.get('record') for q in tail.get('cycles',[])]
    checks=dict(no_cancel_marker=b'[AUDIOPCM] STOP_CANCEL_SCOPE ' not in data,
        actual_drain=len(records)==2 and all(q and q['policy']==0 for q in records))
    return dict(selected=False,checks=checks,observation_pass=all(checks.values()),full_acceptance=False)


def normal_stop_observation(data,build,node,tail):
    from application_radio_role import normal_stop_policy
    version=normal_stop_policy(build);marker=b'[AUDIOPCM] NORMAL_STOP_SCOPE '
    if not version:return dict(selected=False,observation_pass=marker not in data,full_acceptance=False)
    record=_row(data,'NORMAL_STOP_SCOPE','version node local_policy peer_policy streams irq','PCM')
    records=[x.get('record') for x in tail.get('cycles',[])]
    checks=dict(one_marker=data.count(marker)==1 and bool(record) and record==dict(version=1,node=node,local_policy=0,peer_policy=0,streams=2,scope='existing-bounded-drain-retained-channel',irq=0),
        no_cancel_marker=b'[AUDIOPCM] STOP_CANCEL_SCOPE ' not in data,
        actual_two_drains=len(records)==2 and all(r and r['policy']==0 for r in records))
    return dict(selected=True,record=record,checks=checks,observation_pass=all(checks.values()),full_acceptance=False,
        scope='declared local/peer policy and actual two STOP records;tail deadlines/contents/native quiet/restart verified separately')

def observation(data,build,node):
    if body_restart_policy(build)!=1 or type(node) is not int or node not in (1,2):
        raise ValueError('explicit typed retained BODY restart and node required')
    timing=cycle_time_observation(data,2,receive_budget=True,semantics_version=2)
    windows=timing['records']['CYCLE_TIME']
    from relay_source_evidence import owner_observation,owner_policy
    owner_version=owner_policy(build)
    owner=owner_observation(data,windows,owner_version,build.get('pcm_source_accounting_version',0))
    samples=cycle_sample_observation(data,node,windows)
    native=cycle_native_observation(data,windows)
    retained=retained_observation(data,1,windows)
    identity=retained_identity_observation(data,build.get('pcm_body_retained_identity_version',0),
        windows,native,retained)
    tail=cycle_tails(data,windows)
    cancel=build.get('pcm_stop_cancel_version',0)
    policy=stop_policy(data,node,tail,cancel)
    normal_stop=normal_stop_observation(data,build,node,tail)
    journal=control_journal_observation(data,windows,[],version=2,baseline=True)
    reject_version=cycle_tx_reject_policy(build)
    reject_archive=cycle_tx_reject_observation(data,windows,native['records']['CYCLE_TRANSPORT'],reject_version) if reject_version or b'[AUDIOPCM] CYCLE_TX_REJECT ' in data else None
    from source_distribution_evidence import policy as distribution_policy,observation as distribution_observation
    dv=distribution_policy(build)
    distribution=distribution_observation(data,windows,native['records']['CYCLE_TRANSPORT'],dv) if dv or b'[AUDIOPCM] CYCLE_SOURCE_BUDGET ' in data else None
    from source_distribution_evidence import core_policy,core_observation
    cv=core_policy(build)
    core_entry=core_observation(data,windows,distribution,cv) if cv or b'[AUDIOPCM] CYCLE_CORE_ENTRY ' in data else None
    from source_distribution_evidence import dispatch_policy,dispatch_observation
    dispatch_version=dispatch_policy(build);dispatch=dispatch_observation(data,core_entry,dispatch_version)
    from source_distribution_evidence import preclaim_trace_policy,preclaim_trace_observation,preclaim_irq_policy,preclaim_irq_observation
    preclaim=preclaim_trace_observation(data,dispatch,preclaim_trace_policy(build))
    preclaim_irq=preclaim_irq_observation(data,dispatch,preclaim,preclaim_irq_policy(build))
    # A rejected diagnostic component must still fail the strict observation,
    # but must not erase separately decoded PCM/STOP/native evidence. In
    # particular, one partial source job is not proof of zero received PCM or
    # different first-event maps. Keep the original dispatch reader unchanged.
    duration=service_duration_ms(build)
    legacy=restart_observation(data,node,duration_ms=duration)
    from rx_identity_evidence import diagnostic_observation
    diagnostic=diagnostic_observation(data,windows[0]['parent'] if windows else 1,build.get('pcm_rx_identity_diag_version',1))
    marker=_row(data,'BODY_RESTART','version parent completed expected body_bytes pcm_bytes period_us irq','PCM')
    end=_row(data,'END','node fault submitted received bad duplicate consumed zero irq','PCM')
    public_rejections=None
    if dispatch_version==1 and (b'[AUDIOPCM] SOURCE_REJECT ' in data or (end and end.get('rejected',0))):
        # Keep public admission separate from the native TX rejection archive.
        # This existing reader validates the bounded source identities and
        # post-rejection snapshots; it does not assign a native slot/cause.
        # Scope the additive fields to the explicit modern dispatch profile;
        # older profiles have different source-time contracts.
        from pcm_observation_evidence import source_rejection_observation
        public_rejections=source_rejection_observation(data,observed_origin=True)
    stats=_row(data,'STATS','tx_used rx_used credits','PCM')
    copy=_row(data,'TX_COPY_SCOPE','generation checked rejected irq','PCM')
    checked=build.get('pcm_tx_checked_copy_experiment',False)
    if type(checked) is not bool:raise ValueError('typed native copy backend required')
    checks=dict(declared_source_window=legacy['checks']['advertised'],scope=bool(marker and data.count(b'[AUDIOPCM] BODY_RESTART ')==1 and windows and
        marker==dict(version=1,parent=windows[0]['parent'],completed=2,expected=2,body_bytes=323,pcm_bytes=320,
            period_us=10000,scope='retained-ISO-two-media-generations',irq=0)),
        timing_ownership=timing['observation_pass'],diagnostic_accounting=diagnostic['observation_pass'],callback_crc=samples['observation_pass'],
        native_stopped=native['observation_pass'],retained_ISO=retained['observation_pass'],
        retained_identity=identity['observation_pass'],
        **({'tail_cancel':tail['observation_pass'] and policy['observation_pass']} if cancel else
           {'tail_drain':tail['observation_pass'] and policy['observation_pass']}),journal=journal['observation_pass'],
        normal_control=all(legacy['checks'][k] for k in ('lifecycle','no_fault','generations','retirement',
            'wire_restarts','response_before_start','stop_responses','one_native_lifecycle')),
        endpoint=bool(end and end['node']==node and end['fault']==end['bad']==end['duplicate']==end['irq']==0 and
            len(legacy['cycles'])==2 and all(end[k]==legacy['cycles'][-1][k] for k in ('submitted','received','consumed','zero'))),
        declared_copy_backend=bool((not checked and copy is None and b'[AUDIOPCM] TX_COPY_SCOPE' not in data) or
            checked and copy and windows and copy['generation']==windows[0]['parent'] and
            copy['checked']==1 and copy['rejected']==copy['irq']==0),
        public_resources=bool(stats and stats['tx_used']==stats['rx_used']==0 and stats['credits']==2))
    from source_handoff_evidence import observation as handoff_observation
    handoff=handoff_observation(data,build.get('pcm_source_handoff_version',0),windows[0]['parent'] if windows else 0)
    checks['source_handoff']=handoff['observation_pass']
    from post_tx_cost_evidence import observation as post_cost_observation
    post_cost=post_cost_observation(data,build.get('pcm_post_tx_cost_version',0),windows[-1]['parent'] if windows else 0,windows[-1]['generation'] if windows else 0)
    checks['post_TX_cost']=post_cost['observation_pass']
    from body_due_first_evidence import observation as due_first_observation
    held_first=due_first_observation(data,build.get('pcm_body_due_first_version',0),windows[-1]['parent'] if windows else 0)
    checks['held_first_entry']=held_first['observation_pass']
    if reject_archive:checks['stopped_tx_reject_archive']=reject_archive['observation_pass']
    if distribution:checks['source_distribution']=distribution['observation_pass']
    if owner_version or not owner['observation_pass']:checks['source_owner']=owner['observation_pass']
    if core_entry:checks['source_core_entry']=core_entry['observation_pass']
    if not dispatch['observation_pass']:checks['source_core_dispatch']=False
    if preclaim['selected'] or not preclaim['observation_pass']:checks['preclaim_trace']=preclaim['observation_pass']
    if preclaim_irq['selected'] or not preclaim_irq['observation_pass']:checks['preclaim_irq']=preclaim_irq['observation_pass']
    if public_rejections:checks['public_source_rejection_records']=public_rejections['pass']
    if normal_stop['selected'] or b'[AUDIOPCM] NORMAL_STOP_SCOPE ' in data:checks['normal_STOP']=normal_stop['observation_pass']
    streams=[]
    for w,rx,source in zip(windows,timing['records']['CYCLE_RX'],timing['records']['CYCLE_SOURCE']):
        streams.append(dict(generation=w['generation'],generated=source['generated'],first_us=source['first_us'],
            last_us=source['last_us'],actual_source_span_us=source['last_us']-source['first_us'],
            formal=rx['delivered'],consumed=rx['consumed'],zero=rx['zero'],cancel_before=rx['cancel_before'],
            cancel_after=rx['cancel_after'],expire_before=rx['expire_before'],expire_after=rx['expire_after']))
    if build.get('pcm_service_duration_version')==4:
        # First/last completion in each stream, allowing the exclusive final
        # deadline and one frame of edge timing. This proves elapsed activity
        # only; the separate sequence, count and delivery checks still apply.
        minimum_span_us=duration*1000-2*10000
        checks['sustained_source_spans']=len(streams)==2 and all(
            stream['actual_source_span_us']>=minimum_span_us for stream in streams)
    return dict(version=2 if cancel else 1,scope='two standard BODY media generations on one retained secure native channel; no RF/quality/E2E acceptance',
        checks=checks,observation_pass=all(checks.values()),timing=timing,samples=samples,native=native,
        post_TX_cost=post_cost,source_handoff=handoff,held_first_entry=held_first,retained=retained,retained_identity=identity,tail=tail,stop_policy=policy,journal=journal,legacy=legacy,streams=streams,copy_backend=copy,rx_diagnostic=diagnostic,
        **({'stopped_tx_reject_archive':reject_archive} if reject_archive else {}),
        **({'source_distribution':distribution} if distribution else {}),
        **({'source_core_entry':core_entry} if core_entry else {}),
        **({'source_owner':owner} if owner_version or not owner['observation_pass'] else {}),
        **({'source_core_dispatch':dispatch} if dispatch_version else {}),
        **({'preclaim_trace':preclaim} if preclaim['selected'] else {}),
        **({'preclaim_irq':preclaim_irq} if preclaim_irq['selected'] else {}),
        **({'public_source_rejection_version':1,'public_source_rejections':public_rejections}
            if public_rejections else {}),
        **({'evidence_failure':dict(version=1,component='source_core_dispatch',
            strict_result=False,errors=dispatch.get('errors',[]),
            scope='component evidence rejected; other decoded facts are not an acceptance substitute')}
            if not dispatch['observation_pass'] else {}),
        **({'normal_STOP':normal_stop} if normal_stop['selected'] or b'[AUDIOPCM] NORMAL_STOP_SCOPE ' in data else {}),
        declared_source_duration_ms=duration,
        full_acceptance=False,second_stream_raw_capture=False,standard_RF_proven=False,calibrated_E2E_proven=False)
