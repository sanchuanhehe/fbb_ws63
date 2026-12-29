"""Explicit build-selected PCM observation dimensions, never inferred from UART."""

EVENT_PROFILES={
    'none':('ws63-pcm-psk4m-mcs10-v6-1440-experimental',13,13),
    'both':('ws63-pcm-psk4m-mcs10-v7-wide-event-diagnostic',17,17),
    'first':('ws63-pcm-psk4m-mcs10-v8-first-margin-diagnostic',17,13),
    'second':('ws63-pcm-psk4m-mcs10-v9-second-margin-diagnostic',13,17)}
EVENT_PROFILES.update({f'first{n}':(f'ws63-pcm-psk4m-mcs10-v10-first{n}-margin-diagnostic',13+n,13)
                       for n in (1,2,3)})

BODY_SUSTAINED_DURATION_MS=30000

COORDINATOR_REVISIONS=('pcm_start_commit_version','pcm_start_budget_version','pcm_cold_control_version','pcm_pending_start_rx_version','pcm_start_hold_version','pcm_auth_budget_version','pcm_core_scan_version')
TRANSPORT_REVISIONS=('pcm_host_continuation_version','pcm_body_controller_version','pcm_tx_prepare_version','pcm_source_partial_version','pcm_relay_source_version','pcm_post_tx_cost_version','pcm_source_handoff_version','pcm_rx_checked_copy_version','pcm_body_retained_identity_version','pcm_body_host_history_version','pcm_post_flush_rearm_version','pcm_ready_project_version','pcm_tx_irq_cost_version','pcm_tx_accept_frontier_version','pcm_crypto_identity_encode_version','pcm_body_restart_version','pcm_tx_block_start_version','pcm_body_task_service_version','child_crypto_failure_version','native_crypto_publication_version','pcm_sdu_receipt_version','pcm_body_periodic_journal_version','pcm_body_periodic_version','native_llcp_tx_identity_version','service_channel_live_map_version','service_channel_map_binding_version','service_channel_open_map_arbiter_version','service_channel_open_map_entry_version','service_channel_clock_retry_version','service_channel_open_admission_version','service_channel_first_parent_version','service_channel_selected_parent_version','service_channel_initial_map_version','native_rx_custody_version','pcm_retired_report_version','pcm_fault_source_version')
TRANSPORT_REVISIONS+=('pcm_source_trace_defer_version',)
TRANSPORT_REVISIONS+=('pcm_source_owner_version','pcm_source_slot_version','pcm_source_accounting_version')
TRANSPORT_REVISIONS+=('pcm_source_overdue_wake_version',)
TRANSPORT_REVISIONS+=('pcm_tx_clock_fallback_version',)
TRANSPORT_REVISIONS+=('native_cancel_trace_version',)
TRANSPORT_REVISIONS+=('native_cancel_source_version',)
TRANSPORT_REVISIONS+=('pcm_tx_mcs_version',)
TRANSPORT_REVISIONS+=('pcm_fault_stream_version',)
TRANSPORT_REVISIONS+=('pcm_fault_live_version',)
TRANSPORT_REVISIONS+=('native_event_source_version',)
TRANSPORT_REVISIONS+=('native_period_cost_version','native_period_irq_clock_version')
TRANSPORT_REVISIONS+=('native_acb_timeout_version',)
TRANSPORT_REVISIONS+=('pcm_irq_queue_version',)
TRANSPORT_REVISIONS+=('pcm_relay_ready_priority_version',)
TRANSPORT_REVISIONS+=('pcm_core_dispatch_version','native_prepare_sram_version','pcm_submit_sram_version','pcm_cycle_tx_reject_version','pcm_submit_o2_version','pcm_rx_handoff_copy_version','pcm_source_distribution_version','pcm_source_core_entry_version','pcm_normal_stop_version')
TRANSPORT_REVISIONS+=('pcm_preclaim_trace_version','pcm_preclaim_irq_version')
TRANSPORT_REVISIONS+=('pcm_source_timer_version','pcm_source_prepare_version','pcm_host_source_claim_version')
TRANSPORT_REVISIONS+=('pcm_rx_entry_wake_version',)
TRANSPORT_REVISIONS+=('pcm_rx_after_llcp_version','pcm_source_after_llcp_version','pcm_channel_tail_rx_version')
TRANSPORT_REVISIONS+=('pcm_post_flush_held_rx_version',)
TRANSPORT_REVISIONS+=('pcm_body_prepared_view_version',)
TRANSPORT_REVISIONS+=('pcm_collect_opening_reuse_version',)


def rx_handoff_copy_policy(build):
    """Explicit composition of existing serialized relay and checked ISR copy."""
    value=build.get('pcm_rx_handoff_copy_version',0)
    if type(value) is not int or value not in (0,1):raise ValueError('typed RX/handoff composition0/1 required')
    if value and (any(type(build.get(k)) is not int or build.get(k)!=1 for k in
            ('pcm_source_handoff_version','pcm_rx_checked_copy_version','pcm_relay_source_version','pcm_body_media_update_version')) or
            build.get('pcm_native_rx_checked_copy') is not True or build.get('pcm_crypto_identity_cache_version',0)):
        raise ValueError('RX/handoff composition requires retained MEDIA relay,checked native RX and original identity guards')
    return value


def idle_cancel_observation_policy(build):
    """Explicit composition of the existing idle guard and passive CANCEL trace."""
    value=build.get('pcm_idle_cancel_observation_version',0)
    if type(value) is not int or value not in (0,1):raise ValueError('typed idle/CANCEL observation composition0/1 required')
    selected=build.get('native_cancel_source_version',0)==1 and build.get('pcm_idle_timeout_version',0)==1
    if bool(value)!=selected or value and any(type(build.get(k)) is not int or build[k]!=v for k,v in (
            ('pcm_normal_stop_version',1),('native_event_source_version',1),
            ('pcm_source_release_version',2),('pcm_source_arm_version',1))):
        raise ValueError('idle/CANCEL composition requires declared normal STOP/event-source and exact source dispatch/arm evidence')
    return value


def _guarded_phase(build):
    if build.get('pcm_source_slack_version')!=3:
        return 2
    required=(('pcm_source_after_auth_version',1),('pcm_idle_timeout_version',2),
              ('pcm_host_source_claim_version',1),('pcm_source_timer_version',3))
    if any(type(build.get(k)) is not int or build[k]!=v for k,v in required):
        raise ValueError('reserved release without the paired Host and source timer')
    return 3


def cancel_source_policy(build):
    idle_cancel_observation_policy(build)
    value=build.get('native_cancel_source_version',0)
    if type(value) is not int or value not in (0,1):raise ValueError('typed RAM CANCEL source revision0/1 required')
    if value and (any(type(build.get(k)) is not int or build[k]!=v for k,v in
        (('native_cancel_trace_version',1),('pcm_rx_controller_clock_version',1),
         ('pcm_prepared_tx_first_version',1),('pcm_source_slack_version',_guarded_phase(build)))) or
        build.get('pcm_rx_last_good_version',0) not in (0,2) or
        any(build.get(k,0) for k in ('pcm_source_trace_defer_version',
            'pcm_tx_controller_first_version','pcm_internal_handoff_version',
            'pcm_publish_atomic_version','pcm_defer_source_arm_version'))):
        raise ValueError('RAM CANCEL source requires isolated retained strict RX/prepared/source-slack2')
    return value


def source_trace_defer_policy(build):
    value=build.get('pcm_source_trace_defer_version',0)
    if type(value) is not int or value not in (0,1):raise ValueError('typed source trace placement0/1 required')
    if value and (any(type(build.get(k)) is not int or build[k]!=v for k,v in
        (('pcm_source_clock_diag_version',1),('pcm_source_slack_version',2),
         ('pcm_prepared_tx_first_version',1),('pcm_relay_source_version',1))) or
        any(build.get(k,0) for k in ('pcm_idle_timeout_version','pcm_defer_source_arm_version',
            'pcm_publish_atomic_version','pcm_tx_controller_first_version','pcm_internal_handoff_version','pcm_host_continuation_version'))):
        raise ValueError('deferred source trace requires isolated prepared source-slack owner')
    return value


def tx_storage_policy(build):
    """Versioned owned storage, distinct from the retained ALIGN4 test alias."""
    version=build.get('pcm_tx_storage_version',0);alignment=build.get('pcm_tx_storage_alignment',0)
    probe=build.get('pcm_tx_unaligned_probe',False)
    if type(version) is not int or version not in (0,1) or type(alignment) is not int or type(probe) is not bool:
        raise ValueError('typed owned-TX storage policy required')
    if not version:
        if alignment or probe:raise ValueError('legacy storage metadata cannot claim a new policy')
        return version,alignment,probe
    if alignment!=(1 if probe else 4) or build.get('pcm_session_audit') is not True:
        raise ValueError('owned-TX storage policy requires matching PCM entry')
    if probe and (any(build.get(k) is not True for k in
        ('pcm_secure_experiment','pcm_layout_capture_experiment','parent_fresh_pair_experiment')) or
        type(build.get('pcm_tx_envelope_version')) is not int or build['pcm_tx_envelope_version']!=1 or
        build.get('pcm_tx_align4_experiment') or build.get('pcm_1440_session_experiment')):
        raise ValueError('unaligned storage is a fresh secure envelope counterexample only')
    return version,alignment,probe

def tx_block_start_policy(build):
    """Explicit single-variable storage candidate, never inferred from bytes."""
    v=build.get('pcm_tx_block_start_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed block-start version required')
    if v and (any(build.get(k) is not True for k in ('pcm_secure_experiment','parent_fresh_pair_experiment','pcm_layout_capture_experiment')) or
        any(type(build.get(k)) is not int or build[k]!=n for k,n in
            (('pcm_body_periodic_version',1),('pcm_body_transport_version',2),('pcm_body_task_service_version',1),
             ('pcm_post_phase_version',1),('pcm_tx_storage_version',1),('pcm_tx_storage_alignment',4),
             ('pcm_tx_envelope_version',1),('pcm_rx_envelope_version',1))) or build.get('pcm_tx_unaligned_probe',False) is not False):
        raise ValueError('block-start requires the exact secure BODY task-service envelope baseline')
    return v


def zero_trace_policy(build):
    v=build.get('pcm_zero_trace_version',0)
    default=build.get('pcm_default_zero_trace_version',0)
    if (type(v) is not int or v not in (0,1,2) or type(default) is not int or default not in (0,1) or
        default!=(1 if v==2 else 0)):raise ValueError('typed matching zero trace/default revisions required')
    if v==2:
        required={'pcm_period_us':10000,'pcm_sdu_bytes':320,'pcm_receive_cache_ms':60,
            'pcm_duration_ms':3000,'pcm_retired_report_version':2,'pcm_time_observation_version':1,
            'pcm_cold_control_version':0,'pcm_rx_admission_trace_version':0,'pcm_timed_restart_version':0}
        if (any(type(build.get(k)) is not int or build[k]!=value for k,value in required.items()) or
            any(build.get(k) is not True for k in ('pcm_session_audit','service_channel_audit','pcm_tx_origin_audit')) or
            any(build.get(k) is not False for k in ('pcm_secure_experiment','pcm_restart_experiment','pcm_reconfigure_experiment','pcm_service_timing_experiment'))):
            raise ValueError('default zero trace requires explicit single3000ms plaintext320B/10ms/60ms post-parent2 owner')
    if v==1 and (rx_admission_policy(build)!=1 or any(type(build.get(k)) is not int or build[k]!=1 for k in
            ('pcm_timed_restart_version','pcm_receive_budget_version')) or
            type(build.get('pcm_cold_control_version')) is not int or build['pcm_cold_control_version'] not in (1,2)):
        raise ValueError('zero trace requires timed owned RX, receive budget and retired reporting')
    return v

def rx_entry_policy(build):
    revision=build.get('pcm_rx_entry_version',0)
    if type(revision) is not int or revision not in (0,1,2):raise ValueError('typed RX entry version required')
    if revision==2:
        # Same bounded owner/STOP worker; a different build admission contract.
        # Do not silently inherit the high-SDU observer/restart prerequisites.
        node=build.get('control_node',build.get('node'))
        if 'node' in build and build['node']!=node:raise ValueError('RX entry node identity mismatch')
        periodic_body_profile(dict(build,control_node=node))
        return revision
    if revision and (rx_admission_policy(build)!=1 or any(type(build.get(k)) is not int or build[k]!=v for k,v in
            (('pcm_control_due_version',1),('pcm_host_stage_version',2),('pcm_timed_restart_version',1)))):
        raise ValueError('RX entry requires same-entry trace and timed owned control checkpoints')
    return revision


RX_RESERVE_IRQ_VERSION=2
RX_ENTRY_IRQ_VERSION=1


def check_rx_reserve_irq_image(signed,revision,entry=0):
    """Match exactly one format per enabled receipt, including the cold parts companion."""
    if type(entry) is not int or entry not in (0,RX_ENTRY_IRQ_VERSION) or (entry and revision!=2):
        raise ValueError('Host entry IRQ requires GAP v2')
    for label,version in ((b'R1_RX_GAP',revision),(b'R1_IRQ_PART',1 if revision==2 else 0),
                          (b'R1_ENTRY_IRQ',entry)):
        if signed.count(label+b' ')!=int(bool(version)) or (
                version and label+b' version='+str(version).encode()+b' slot=' not in signed):
            raise ValueError('inter-post IRQ marker and firmware declaration disagree')


def relay_submit_policy(build, signed=None):
    """Pin the opt-in local producer policy to its signed, retired marker."""
    field='pcm_relay_submit_defer_version'
    version=build.get(field,0)
    if field in build and (type(version) is not int or version!=1):
        raise ValueError('unsupported relay submission policy')
    if signed is not None:
        tag=b'RELAY_SUBMIT_WAKE '
        if signed.count(tag)!=version or (version and tag+b'version=1 deferred=' not in signed):
            raise ValueError('relay submission policy and firmware marker disagree')
    if not version:
        return {}
    required={'pcm_rx_last_good_version':2,'pcm_source_prepare_version':1,
              'pcm_source_owner_version':1,'pcm_rx_wake_drain_version':4,
              'pcm_host_deadline_defer_version':1}
    if any(type(build.get(k)) is not int or build[k]!=v for k,v in required.items()):
        raise ValueError('producer deferral needs the queued Host and prepared source')
    return {field:1}


def rx_reserve_irq_policy(build, signed=None):
    """Keep historical Host wall builds distinct from cross-post IRQ receipts."""
    enabled='pcm_rx_reserve_irq_version' in build
    revision=build.get('pcm_rx_reserve_irq_version',0)
    if enabled and (type(revision) is not int or revision not in (1,2)):
        raise ValueError('unsupported inter-post IRQ format')
    field='pcm_rx_entry_irq_version'
    entry=build.get(field,0)
    if field in build and (type(entry) is not int or entry!=RX_ENTRY_IRQ_VERSION or revision!=2):
        raise ValueError('Host entry IRQ requires a typed GAP v2 companion')
    if signed is not None:
        check_rx_reserve_irq_image(signed,revision,entry)
    if not enabled:
        return {}
    required=dict(pcm_rx_reserve_irq_version=revision,pcm_host_wall_version=1,pcm_runtime_irq_totals_version=2)
    if entry:required[field]=entry
    if any(type(build.get(k)) is not int or build[k]!=v
           for k,v in dict(required,pcm_rx_wake_drain_version=4).items()):
        raise ValueError('inter-post observation needs the typed Host, IRQ and RX owners')
    return required


def rx_admission_policy(build):
    version=build.get('pcm_rx_admission_trace_version',0)
    if type(version) is not int or version not in (0,1):raise ValueError('typed RX admission trace version required')
    if version:
        legacy=(build.get('pcm_1440_session_experiment') is True and
            type(build.get('pcm_timed_restart_version')) is int and build['pcm_timed_restart_version']==1)
        body=(build.get('pcm_1440_session_experiment',False) is False and build.get('pcm_secure_experiment') is True and
            all(type(build.get(k)) is int and build[k]==n for k,n in
                (('pcm_body_periodic_version',1),('pcm_body_transport_version',2),('pcm_body_task_service_version',1),
                 ('pcm_post_phase_version',1),('pcm_sdu_bytes',320),('pcm_period_us',10000))) and
            (build.get('pcm_restart_experiment',False) is False or body_restart_policy(build)==1))
        if build.get('pcm_r1_failures_audit') is not True or build.get('pcm_service_timing_experiment') is not True or not (legacy or body):
            raise ValueError('RX admission trace requires timed high-SDU or explicit BODY task-service R1 evidence')
    return version


def diagnostic_phase_policy(build):
    revision=build.get('iob_diagnostic_phase_version',0);ms=build.get('iob_diagnostic_phase_ms',500)
    if (type(revision) is not int or revision not in (0,1) or type(ms) is not int or ms not in (250,500,750) or
            not revision and ms!=500):raise ValueError('typed diagnostic phase policy required; historical default500ms')
    if revision and ('iob_diagnostic_phase_ms' not in build or any(type(build.get(k)) is not int or build[k]!=1 for k in
        ('iob_parameter_runtime_exercise_version','iob_parameter_timing_version','iob_parameter_trace_version',
         'pcm_retired_render_version','pcm_timed_restart_version'))):
        raise ValueError('diagnostic phase requires timed runtime exercise, timing and retired rendering')
    return dict(version=revision,delay_ms=ms,delay_us=ms*1000)


def receive_cache_policy(build):
    if not isinstance(build,dict):raise ValueError('build object required')
    revision=build.get('pcm_receive_cache_profile_version',0)
    ms=build.get('pcm_receive_cache_ms',60)
    if (type(revision) is not int or revision not in (0,1) or type(ms) is not int or ms not in (60,40,30,20) or
            not revision and ms!=60):
        raise ValueError('explicit typed cache profile required; historical default is60ms')
    if revision and ('pcm_receive_cache_ms' not in build or build.get('pcm_1440_session_experiment') is not True or
            type(build.get('pcm_cold_control_version')) is not int or build['pcm_cold_control_version'] not in (1,2) or
            any(type(build.get(k)) is not int or build[k]!=1 for k in
            ('pcm_receive_budget_version','pcm_retired_render_version','pcm_timed_restart_version','iob_parameter_trace_version'))):
        raise ValueError('cache experiment requires receive budget, retired rendering and timed restart')
    return dict(version=revision,buffer_ms=ms,buffer_us=ms*1000)

def coordinator_revisions(manifest):
    """Copy exact typed build values to capture inputs; never infer from UART."""
    return {**{key:manifest.get(key,0) for key in COORDINATOR_REVISIONS+TRANSPORT_REVISIONS},
        **({'pcm_host_source_early_version':manifest.get('pcm_host_source_early_version',0)}
           if manifest.get('pcm_source_after_llcp_version',0) else {}),
        **({k:manifest.get(k) for k in ('pcm_source_after_auth_version','pcm_host_wall_version',
            'pcm_tx_cutoff_trace_version')} if 'pcm_source_after_auth_version' in manifest else {}),
        **{key:manifest.get(key,default) for key,default in (('pcm_start_hold_node',None),('pcm_start_hold_us',0),('pcm_start_hold_effective_us',0))}}

def service_timing_policy(source_budget=False,*,body_periodic=False,body_host_us=None):
    if type(source_budget) is not bool or type(body_periodic) is not bool:raise ValueError('explicit timing selections required')
    if body_host_us is not None and (not body_periodic or type(body_host_us) is not int or
            not 1000<=body_host_us<=4000 or body_host_us%125):
        raise ValueError('explicit BODY Host model input1000..4000us in125us steps required')
    if body_periodic:
        if not source_budget:raise ValueError('periodic BODY requires source phase budget')
        return dict(version=3,anchor_mode='derived-at-open',reference_mode='minimum-A-then-source-window-R',
            setup_us=1000,dispatch_grace_us=2000,physical_bound_verified=False,
            source_phase_policy=dict(version=1,minimum_us=250,preferred_us=2000,quantum_us=125,source_job_us=3000,handoff_us=500),
            body_policy=dict(version=2 if body_host_us is not None else 1,interval_us=10000,sdu_bytes=320,body_bytes=323,
                quantum_us=125,host_us=1000 if body_host_us is None else body_host_us,clock_us=250,ready_phase_us=2625,ready_radius_us=2375,
                reference_lt_period=True,buffer_origin='complete-SDU'))
    p=dict(version=2 if source_budget else 1,anchor_us=8000,reference_us=6000,
        setup_us=1000,dispatch_grace_us=2000,physical_bound_verified=False)
    if source_budget:p['source_phase_policy']=dict(version=1,minimum_us=250,preferred_us=2000,
        quantum_us=125,source_job_us=3000,handoff_us=500)
    else:p['source_phase_us']=2000
    return p


def _same_policy(a,b):
    if type(a) is not dict or set(a)!=set(b):return False
    return all(_same_policy(a[k],v) if type(v) is dict else type(a[k]) is type(v) and a[k]==v for k,v in b.items())


def body_timing_policy(build):
    """Typed model contract; absent fields retain historical policy1 exactly."""
    if type(build) is not dict:raise ValueError('build object required')
    version=build.get('pcm_body_timing_policy_version',1)
    host=build.get('pcm_body_host_budget_us',1000)
    if type(version) is not int or version not in (1,2) or type(host) is not int:
        raise ValueError('typed BODY timing revision and budget required')
    if version==1 and host!=1000 or version==2 and (not 1000<=host<=4000 or host%125):
        raise ValueError('unknown BODY timing model input')
    if version==2 and (build.get('pcm_secure_experiment') is not True or
        build.get('pcm_tx_block_start_version',0)!=0 or
        any(type(build.get(k)) is not int or build[k]!=1 for k in
            ('pcm_body_periodic_version','pcm_body_task_service_version','pcm_post_phase_version',
             'pcm_rx_admission_trace_version','pcm_tx_envelope_version','pcm_rx_envelope_version'))):
        raise ValueError('policy2 requires the isolated secure BODY/trace/envelope owner')
    return dict(version=version,host_us=host)


def periodic_review_policy(build):
    """One typed contract for preregistration and independent v5 replay."""
    timing=body_timing_policy(build)
    required=dict(radio_business_review_version=5,pcm_body_periodic_version=1,pcm_late_complete_version=0,
                  pcm_receive_budget_version=1,radio_native_review_version=2,
                  radio_buffer_contract_version=1,radio_frame_contract_version=1)
    if any(type(build.get(k)) is not int or build[k]!=v for k,v in required.items()):
        raise ValueError('strict periodic review requires frozen BODY timing and receive owner')
    policy=service_timing_policy(True,body_periodic=True,body_host_us=timing['host_us'] if timing['version']==2 else None)
    if not _same_policy(build.get('pcm_service_timing_policy'),policy):
        raise ValueError('BODY timing declaration differs from its build')
    body=policy['body_policy']
    bounds=dict(source_bound_us=policy['source_phase_policy']['handoff_us'],host_bound_us=body['host_us'],
                clock_error_us=body['clock_us'],ready_phase_us=body['ready_phase_us'],
                jitter_us=body['ready_radius_us'],cutoff_us=-policy['setup_us'])
    return bounds,receive_cache_policy(build)['buffer_us'],policy['dispatch_grace_us']


def body_restart_policy(build):
    """Typed exact SDK two-stream BODY entry; legacy single-stream is unchanged."""
    v=build.get('pcm_body_restart_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed BODY restart version required')
    identity=build.get('pcm_body_retained_identity_version',0)
    cache=build.get('pcm_crypto_identity_cache_version',0)
    if type(identity) is not int or identity not in (0,1) or type(cache) is not int or cache not in (0,1):
        raise ValueError('typed retained identity/cache selections required')
    if identity!=int(bool(v and cache)):raise ValueError('retained identity checkpoint must match the installed BODY cache scope')
    if not v:
        if build.get('pcm_body_periodic_version')==1 and build.get('pcm_restart_experiment',False) is not False:
            raise ValueError('BODY restart requires explicit revision1')
        return 0
    yes=('pcm_restart_experiment','pcm_secure_experiment','parent_fresh_pair_experiment','pcm_layout_capture_experiment')
    ints=dict(pcm_body_periodic_version=1,pcm_retained_restart_version=1,pcm_secure_rebind_version=1,
        pcm_cycle_time_version=2,pcm_source_priority_version=1,pcm_tx_native_frontier_version=1,
        pcm_pre_tx_ingress_version=1,pcm_body_task_service_version=1,pcm_body_timing_policy_version=2,
        pcm_body_host_budget_us=2000,pcm_tx_envelope_version=1,pcm_rx_envelope_version=1)
    if any(build.get(k) is not True for k in yes) or any(type(build.get(k)) is not int or build[k]!=n for k,n in ints.items()) or any(
        build.get(k,0)!=0 for k in ('pcm_body_control_service_version','pcm_tx_block_start_version')):
        raise ValueError('BODY restart requires exact secure source-priority baseline and retained checkpoints')
    return v


VENDOR_FT2_P0=dict(version=1,frame=1,bandwidth=1,pilot=0,mcs=6,pdu=327,mic=4,flush=1,
                   bn=1,slots=[11,11],residual_us=223)


def tx_mcs_policy(build):
    v=build.get('pcm_tx_mcs_version',0)
    if 'vendor_ft2_p0' in build or 'vendor_ft2_profile' in build:
        import json
        row=build.get('vendor_ft2_profile')
        if (json.dumps(row,sort_keys=True)!=json.dumps(VENDOR_FT2_P0,sort_keys=True) or
            any(build.get(k) is not True for k in ('vendor_ft2_p0','pcm_secure_experiment','query_vendor_install',
                'query_native_auth','query_media','query_native_open')) or
            any(type(build.get(k)) is not int or build[k]!=n for k,n in dict(
                vendor_turn_version=1,vendor_bmic_input_version=1,pcm_tx_mcs_version=1,control_node=2,
                query_restart_version=1,pcm_retired_output_pacing_version=1,radio_review_catalog_version=3,
                pcm_body_transport_version=0,pcm_body_psk4m_version=0,pcm_body_restart_version=0).items())):
            raise ValueError('invalid paired stock FT2 P0 PHY receipt')
        return v
    if type(v) is not int or v not in (0,1) or v and (
        build.get('pcm_body_psk4m_version')!=1 or build.get('pcm_secure_experiment') is not True or
        build.get('pcm_body_restart_version')!=1 or build.get('pcm_tx_envelope_version')!=1):
        raise ValueError('typed per-PDU MCS requires secure PSK4M BODY restart and existing envelope')
    return v


def periodic_body_profile(build):
    """Read-only explicit v1 candidate policy, NOT hardware capture admission."""
    radio=build.get('pcm_body_psk4m_version',0)
    tx_mcs_policy(build)
    if (type(radio) is not int or radio not in (0,1) or
        build.get('pcm_psk4m_experiment',False) is not bool(radio) or radio and (
            build.get('pcm_secure_experiment') is not True or build.get('pcm_body_host_budget_us')!=2000 or
            build.get('pcm_tx_storage_version')!=1 or build.get('pcm_tx_storage_alignment')!=4 or
            any(build.get(k,0) for k in ('pcm_input_single_lock_version','pcm_controller_clock_provider_version','pcm_tx_block_start_version')))):
        raise ValueError('typed periodic PSK4M selection requires secure original align4/clock/input and2000us declared Host model')
    rx_trace=build.get('pcm_rx_clock_trace_version',0)
    rx_provider=build.get('pcm_rx_controller_clock_version',0)
    rx_capture=build.get('pcm_rx_controller_capture_version',0)
    if any(type(v) is not int or v not in (0,1) for v in (rx_provider,rx_capture)) or rx_provider!=rx_capture or bool(rx_provider)!=(rx_trace==3):
        raise ValueError('RX-only Controller source requires matching typed native capture and trace3')
    pair_diag=build.get('pcm_rx_pair_diag_version',0)
    if type(pair_diag) is not int or pair_diag not in (0,1) or pair_diag and not rx_provider:
        raise ValueError('raw pair diagnostic requires typed RX-only Controller owner')
    retention=build.get('pcm_rx_last_good_version',0)
    if type(retention) is not int or retention not in (0,1,2) or retention and not (pair_diag and radio and
        build.get('pcm_prepared_tx_first_version')==1 and build.get('pcm_source_slack_version')==_guarded_phase(build) and
        not any(build.get(k,0) for k in ('pcm_tx_controller_first_version','pcm_internal_handoff_version',
            'pcm_publish_atomic_version','pcm_source_trace_defer_version','pcm_defer_source_arm_version'))):
        raise ValueError('last-good policy requires isolated original strict RX/source-slack2 baseline')
    relay_submit=bool(relay_submit_policy(build))
    if retention==1 and build.get('pcm_idle_timeout_version',0):
        raise ValueError('RX last-good v1 excludes the idle policy')
    if retention==2 and any(type(build.get(k)) is not int or build[k]!=v for k,v in (
            ('pcm_idle_timeout_version',2),('pcm_host_deadline_defer_version',1),
            ('native_cancel_source_version',1),('pcm_tx_clock_fallback_version',1))):
        raise ValueError('RX last-good v2 requires paired idle, strict TX fallback and original CANCEL/Host deadline scopes')
    prepared=build.get('pcm_prepared_tx_first_version',0)
    if type(prepared) is not int or prepared not in (0,1) or prepared and (not rx_provider or not build.get('pcm_relay_source_version') or not build.get('pcm_source_priority_version') or
            any(build.get(k,0) for k in ('pcm_body_due_first_version','pcm_host_continuation_version','pcm_body_control_service_version'))):
        raise ValueError('prepared TX ordering requires its isolated RX-only relay owner')
    internal=build.get('pcm_internal_handoff_version',0)
    if type(internal) is not int or internal not in (0,1) or internal and not (prepared and build.get('pcm_source_handoff_version')==1 and build.get('pcm_source_due_diag_version')==1):
        raise ValueError('internal handoff reason requires the isolated prepared relay with source diagnostics')
    publication=build.get('pcm_publish_atomic_version',0)
    if type(publication) is not int or publication not in (0,1) or publication and not (radio and rx_provider and prepared and not internal and not build.get('pcm_tx_controller_first_version',0) and not build.get('pcm_input_single_lock_version',0)):
        raise ValueError('atomic publication requires isolated prepared PSK4M/strict RX baseline')
    tx_copy=build.get('pcm_tx_controller_first_version',0)
    if type(tx_copy) is not int or tx_copy not in (0,1) or tx_copy and not (radio and rx_provider and prepared and not internal):
        raise ValueError('TX copy-first requires isolated prepared PSK4M/strict RX provider')
    rx_budget=build.get('pcm_rx_clock_budget_version',0)
    if type(rx_budget) is not int or rx_budget not in (0,1) or bool(rx_budget)!=(rx_trace==2):
        raise ValueError('RX budget requires explicit trace revision2; legacy trace1 remains256 polls')
    if type(rx_trace) is not int or rx_trace not in (0,1,2,3) or rx_trace and not (radio and build.get('pcm_ready_project_version')==1 and build.get('pcm_rx_admission_trace_version')==1):
        raise ValueError('RX clock trace requires typed PSK4M BODY ready/RX identity metadata')
    restart=body_restart_policy(build)
    composition=rx_handoff_copy_policy(build)
    media=build.get('pcm_body_media_update_version',0)
    returned=build.get('pcm_body_media_return_version',0)
    if type(returned) is not int or returned not in (0,1) or returned and media!=1:
        raise ValueError('typed deferred return witness requires explicit BODY MEDIA')
    if type(media) is not int or media not in (0,1) or type(build.get('iob_media_update_phase_version',0)) is not int or build.get('iob_media_update_phase_version',0)!=media:
        raise ValueError('BODY MEDIA requires matching typed intersection/phase versions')
    from application_radio_role import normal_stop_policy,media_client_role_allowed
    normal_stop=normal_stop_policy(build)
    irq_queue=build.get('pcm_irq_queue_version',0)
    if type(irq_queue) is not int or irq_queue not in (0,1) or irq_queue and (
        not normal_stop or build.get('pcm_body_psk4m_version')!=1 or build.get('pcm_tx_reject_cost_version')!=1):
        raise ValueError('IRQ queue metadata requires normal STOP PSK4M and original rejection collector')
    relay_ready=build.get('pcm_relay_ready_priority_version',0)
    if type(relay_ready) is not int or relay_ready not in (0,1) or relay_ready and (
        not normal_stop or irq_queue!=1 or build.get('pcm_relay_source_version')!=1 or
        type(build.get('pcm_response_priority_version',0)) is not int or build.get('pcm_response_priority_version',0)!=0):
        raise ValueError('relay readiness priority requires normal STOP IRQ baseline and unchanged Host11')
    acb_timeout=build.get('native_acb_timeout_version',0)
    if type(acb_timeout) is not int or acb_timeout not in (0,1) or acb_timeout and (
        not normal_stop or build.get('pcm_body_psk4m_version',0)!=1 or build.get('pcm_recovery_experiment',False)):
        raise ValueError('passive ACB timeout requires exact normal STOP PSK4M/no-recovery scope')
    if media and (restart!=1 or build.get('iob_media_retirement_version')!=2 or
        any(build.get(k)!=v for k,v in (('pcm_relay_source_version',1),('pcm_ready_project_version',1),
            ('pcm_stop_cancel_version',0 if normal_stop else 2),('pcm_application_radio_role_version',1))) or
        not media_client_role_allowed(build) or
        any(build.get(k,0) for k in ('pcm_body_due_first_version','pcm_host_continuation_version',
            'pcm_controller_clock_provider_version','pcm_crypto_identity_cache_version')) or
        (build.get('pcm_rx_checked_copy_version',0) and not composition)):
        raise ValueError('BODY MEDIA1 requires exact retained relay/ready and a supported client role')
    diagnostic=build.get('pcm_rx_identity_diag_version',1)
    if type(diagnostic) is not int or diagnostic not in (1,2):raise ValueError('typed RX diagnostic revision1/2 required')
    budget=body_timing_policy(build)
    duration=service_duration_ms(build)
    duration_revision=build.get('pcm_service_duration_version')
    if duration_revision not in (2,3,4) or (duration_revision in (3,4) and restart!=1):
        raise ValueError('explicit periodic BODY requires source-duration revision 2, 3 or 4')
    ints=dict(pcm_body_periodic_version=1,pcm_body_transport_version=2,
        pcm_period_us=10000,pcm_sdu_bytes=320,pcm_pool_capacity_bytes=640,pcm_receive_cache_ms=60,
        parent_timeout_ms=5000,iob_open_lead_events=20)
    yes=('pcm_session_audit','service_channel_audit','service_db_audit','service_properties_audit','service_config_audit',
         'pcm_service_timing_experiment','pcm_source_budget_experiment','pcm_source_jobs_audit','pcm_tx_acceptance_audit',
         'pcm_tx_origin_audit','pcm_rx_task_window_audit','pcm_duration_explicit')
    no=('pcm_1440_session_experiment','pcm_reconfigure_experiment',
        'pcm_recovery_experiment','hci_fragment_probe')
    zero=('pcm_late_complete_version','pcm_tx_pressure_version',
          'pcm_stop_slow_version','pcm_stop_slow_node','pcm_stop_slow_us')
    if (not isinstance(build,dict) or any(type(build.get(k)) is not int or build[k]!=v for k,v in ints.items()) or
        any(build.get(k) is not True for k in yes) or
        any(build.get(k,False) is not False for k in no) or
        any(type(build.get(k,0)) is not int or build.get(k,0)!=0 for k in zero) or
        type(build.get('control_node')) is not int or build['control_node'] not in (1,2) or
        type(build.get('pcm_body_periodic_journal_version',0)) is not int or build.get('pcm_body_periodic_journal_version',0) not in (0,1) or
        type(build.get('pcm_rx_entry_version',0)) is not int or build.get('pcm_rx_entry_version',0) not in (0,2) or
        type(build.get('pcm_crypto_identity_cache_version',0)) is not int or build.get('pcm_crypto_identity_cache_version',0) not in (0,1) or
        type(build.get('child_crypto_failure_version',0)) is not int or build.get('child_crypto_failure_version',0) not in (0,1) or
        type(build.get('pcm_post_phase_version',0)) is not int or build.get('pcm_post_phase_version',0) not in (0,1) or
        type(build.get('pcm_body_task_service_version',0)) is not int or build.get('pcm_body_task_service_version',0) not in (0,1) or
        build.get('pcm_body_task_service_version',0)==1 and (build.get('pcm_secure_experiment') is not True or
            build.get('pcm_post_phase_version')!=1 or build.get('pcm_rx_entry_version')!=2 or
            build.get('pcm_rx_task_dispatch_version')!=1 or build.get('pcm_tx_flush_version')!=1) or
        build.get('pcm_post_phase_version',0)==1 and build.get('pcm_r1_failures_audit') is not True or
        build.get('pcm_crypto_identity_cache_version',0)==1 and build.get('pcm_secure_experiment') is not True or
        build.get('pcm_startup')!='ready-gate' or
        type(build.get('pcm_secure_experiment')) is not bool or
        build.get('parent_fresh_pair_experiment') is not build['pcm_secure_experiment'] or
        build.get('pcm_receive_budget_version')!=1 or type(build.get('pcm_receive_budget_version')) is not int or
        not _same_policy(build.get('pcm_service_timing_policy'),service_timing_policy(True,body_periodic=True,body_host_us=budget['host_us'] if budget['version']==2 else None))):
        raise ValueError('explicit periodic BODY v1 candidate and exact declared policy required')
    provider=build.get('pcm_controller_clock_provider_version',0)
    capture=build.get('pcm_controller_clock_capture_version',0)
    body_provider=build.get('pcm_body_controller_version',0)
    if (any(type(v) is not int for v in (provider,capture,body_provider)) or provider not in (0,1) or
        capture!=(2 if provider else 0) or body_provider!=provider or provider and not (
            restart==1 and build.get('pcm_ready_project_version')==1 and build.get('pcm_pre_tx_ingress_version')==1)):
        raise ValueError('BODY Controller clock requires exact capture2/provider1, retained ready projection and pre-TX')
    encoding=build.get('pcm_crypto_identity_encode_version',0)
    if type(encoding) is not int or encoding not in (0,1) or encoding and build.get('pcm_secure_experiment') is not True:
        raise ValueError('typed single-encode identity proof requires secure BODY')
    selected=build.get('service_channel_selected_parent_version',0)
    if type(selected) is not int or selected not in (0,2) or selected and (
        build.get('service_channel_first_parent_version')!=1 or build.get('service_channel_map_binding_version')!=1 or
        build.get('iob_media_update_phase_version',0)!=media):
        raise ValueError('BODY selected-parent revision2 requires first/binding evidence and excludes MEDIA update')
    flush=build.get('pcm_source_flush_version',0)
    if type(flush) is not int or flush not in (0,1) or flush and (build.get('pcm_body_task_service_version')!=1 or
        build.get('pcm_post_phase_version')!=1 or build.get('pcm_source_jobs_audit') is not True):
        raise ValueError('typed flush subphases require the selected BODY task/source owner')
    pre=build.get('pcm_pre_tx_ingress_version',0)
    if type(pre) is not int or pre not in (0,1) or pre and (not flush or budget['version']!=2 or build.get('pcm_tx_block_start_version',0)!=0):
        raise ValueError('typed pre-TX ingress requires original-layout BODY timing2/flush evidence')
    frontier=build.get('pcm_tx_native_frontier_version',0)
    if type(frontier) is not int or frontier not in (0,1) or frontier and not pre:
        raise ValueError('typed native TX frontier requires the selected pre-TX BODY owner')
    prepare=build.get('pcm_tx_prepare_version',0)
    single_lock=build.get('pcm_input_single_lock_version',0)
    if type(single_lock) is not int or single_lock not in (0,1) or type(prepare) is not int or prepare not in (0,1,2) or prepare and not frontier or bool(single_lock)!=(prepare==2):
        raise ValueError('typed TX preparation requires the selected native BODY frontier')
    accepted=build.get('pcm_tx_accept_frontier_version',0)
    if type(accepted) is not int or accepted not in (0,1) or accepted and not frontier:
        raise ValueError('typed accepted TX prefix requires the native frontier owner')
    priority=build.get('pcm_source_priority_version',0)
    if type(priority) is not int or priority not in (0,1) or priority and not (frontier and pre):
        raise ValueError('typed source priority requires the pre-TX BODY/native-frontier owner')
    rearm=build.get('pcm_post_flush_rearm_version',0)
    if type(rearm) is not int or rearm not in (0,1) or rearm and not (priority and build.get('pcm_body_task_service_version')==1):
        raise ValueError('typed post-flush rearm requires the BODY task/source owner')
    held_rearm=build.get('pcm_post_flush_held_rx_version',0)
    if type(held_rearm) is not int or held_rearm not in (0,1) or held_rearm and (
            rearm!=1 or build.get('pcm_source_timer_version',0) not in (1,3)):
        raise ValueError('held RX before rearm requires the independent Host/source timers')
    ready=build.get('pcm_ready_project_version',0)
    if type(ready) is not int or ready not in (0,1) or ready and not (priority and restart):
        raise ValueError('typed complete-before-projection requires the retained BODY source owner')
    history=build.get('pcm_body_host_history_version',0)
    if type(history) is not int or history not in (0,1) or history and not (priority and restart):
        raise ValueError('typed BODY history requires the retained task/source owner')
    if any(type(build.get(k,0)) is not int or build.get(k,0)!=history for k in
           ('pcm_host_stage_version','pcm_host_history_version')):
        raise ValueError('BODY history explicitly pairs the original stages and existing history')
    irq_cost=build.get('pcm_tx_irq_cost_version',0)
    if type(irq_cost) is not int or irq_cost not in (0,1) or irq_cost and not (accepted and priority and restart):
        raise ValueError('typed IRQ cost requires the retained BODY accepted/source owner')
    rejected_cost=build.get('pcm_tx_reject_cost_version',0)
    if type(rejected_cost) is not int or rejected_cost not in (0,1) or rejected_cost and not (media and irq_cost and history):
        raise ValueError('typed rejected TX cost requires explicit BODY MEDIA, IRQ cost and Host history')
    if single_lock and not (media and rejected_cost):
        raise ValueError('single-lock input requires the explicit BODY MEDIA rejected-cost baseline')
    control=build.get('pcm_body_control_service_version',0)
    if type(control) is not int or control not in (0,1,2) or control and not priority:
        raise ValueError('typed BODY control service requires the selected source-priority owner')
    checked=build.get('pcm_tx_checked_copy_experiment',False)
    if type(checked) is not bool or checked and not restart:
        raise ValueError('BODY checked copy requires the exact retained two-stream profile')
    rx_copy=build.get('pcm_rx_checked_copy_version',0)
    native_copy=build.get('pcm_native_rx_checked_copy',False)
    if type(rx_copy) is not int or rx_copy not in (0,1) or type(native_copy) is not bool or native_copy!=bool(rx_copy) or rx_copy and not restart:
        raise ValueError('BODY RX checked copy requires the paired retained profile and actual native selection')
    handoff=build.get('pcm_source_handoff_version',0)
    if type(handoff) is not int or handoff not in (0,1) or handoff and not (restart and priority and rearm and history and checked and not ((rx_copy and not composition) or build.get('pcm_crypto_identity_cache_version',0))):
        raise ValueError('source handoff requires retained BODY history/checked-TX; cacheOFF and explicit checked-RX composition')
    post_cost=build.get('pcm_post_tx_cost_version',0)
    if type(post_cost) is not int or post_cost not in (0,1) or post_cost and not (handoff and irq_cost and history):
        raise ValueError('post-TX cost requires retained handoff, TX IRQ and Host history')
    relay=build.get('pcm_relay_source_version',0)
    core_fault=build.get('pcm_core_fault_diag_version',0)
    if type(core_fault) is not int or core_fault not in (0,1):raise ValueError('typed core-fault diagnostic0/1 required')
    event_diag=build.get('native_event_anomaly_version',0)
    if type(event_diag) is not int or event_diag not in (0,1):raise ValueError('typed native event anomaly revision0/1 required')
    event_source=build.get('native_event_source_version',0)
    if type(event_source) is not int or event_source not in (0,1) or event_source and not (event_diag and build.get('pcm_fault_live_version')==1 and rx_provider):
        raise ValueError('native event source requires existing fault-live and ISR Controller clock owner')
    period_cost=build.get('native_period_cost_version',0)
    if type(period_cost) is not int or period_cost not in (0,1,2) or period_cost and not (event_source and media):
        raise ValueError('target update cost requires event source and normal BODY media updates')
    irq_clock=build.get('native_period_irq_clock_version',0)
    if type(irq_clock) is not int or irq_clock not in (0,1) or irq_clock and period_cost!=2:
        raise ValueError('period IRQ clock requires typed v1 and original v2 cost/push owner')
    prepare_sram=build.get('native_prepare_sram_version',0)
    if type(prepare_sram) is not int or prepare_sram not in (0,1) or prepare_sram and period_cost!=2:
        raise ValueError('prepare SRAM requires typed v1 selection and v2 prepare/push observation')
    submit_sram=build.get('pcm_submit_sram_version',0)
    if type(submit_sram) is not int or submit_sram not in (0,1) or submit_sram and not prepare_sram:
        raise ValueError('submit SRAM requires typed v1 selection and prepare SRAM baseline')
    submit_o2=build.get('pcm_submit_o2_version',0)
    if type(submit_o2) is not int or submit_o2 not in (0,1) or submit_o2 and not (prepare_sram and not submit_sram and radio and restart):
        raise ValueError('submit O2 requires typed paired v1, retained PSK4M/prepare SRAM and original submit placement')
    cancel_source=cancel_source_policy(build)
    cancel_trace=build.get('native_cancel_trace_version',0)
    if type(cancel_trace) is not int or cancel_trace not in (0,1):raise ValueError('typed CANCEL trace revision0/1 required')
    channel_fault=build.get('pcm_channel_fault_diag_version',0)
    if type(channel_fault) is not int or channel_fault not in (0,1) or channel_fault and not core_fault:
        raise ValueError('typed channel-fault diagnostic requires first core-fault owner')
    idle=build.get('pcm_idle_timeout_version',0)
    from rx_wake_drain_evidence import policy as rx_wake_drain_policy,after_llcp_policy,source_after_llcp_policy,channel_tail_policy
    rx_drain=rx_wake_drain_policy(build)
    after_llcp=after_llcp_policy(build)
    source_after_llcp=source_after_llcp_policy(build)
    from rx_wake_drain_evidence import source_after_auth_policy
    source_after_auth=source_after_auth_policy(build)
    channel_tail=channel_tail_policy(build)
    if type(idle) is not int or idle not in (0,1,2) or idle and not (radio and relay and prepared and not any((build.get('pcm_defer_source_arm_version',0),publication,tx_copy,internal,build.get('pcm_host_continuation_version',0)))):
        raise ValueError('idle timeout requires isolated prepared PSK4M relay')
    if idle==2 and not (rx_drain==4 and source_after_llcp==1 and
            type(build.get('pcm_source_timer_version')) is int and build['pcm_source_timer_version']==3 and
            type(build.get('pcm_source_owner_version')) is int and build['pcm_source_owner_version']==1):
        raise ValueError('paired idle leases require the retained independent cadence and post-LLCP owner')
    arm_defer=build.get('pcm_defer_source_arm_version',0)
    if type(arm_defer) is not int or arm_defer not in (0,1) or arm_defer and not (radio and relay and prepared and not publication and not tx_copy and not internal and not build.get('pcm_host_continuation_version',0)):
        raise ValueError('deferred source arm requires isolated prepared PSK4M relay')
    slack=build.get('pcm_source_slack_version',0)
    if type(slack) is not int or slack not in (0,1,_guarded_phase(build)) or slack and not (radio and relay and prepared and not any((arm_defer,publication,tx_copy,internal,build.get('pcm_host_continuation_version',0)))):
        raise ValueError('source slack requires isolated prepared PSK4M relay')
    clock_diag=build.get('pcm_source_clock_diag_version',0)
    if type(clock_diag) is not int or clock_diag not in (0,1) or clock_diag and not (radio and relay):
        raise ValueError('source clock continuity requires explicit PSK4M relay owner')
    trace_defer=source_trace_defer_policy(build)
    source_due=build.get('pcm_source_due_diag_version',0)
    if type(source_due) is not int or source_due not in (0,1) or source_due and not relay:
        raise ValueError('typed source due diagnostic requires its existing relay owner')
    job=build.get('pcm_source_job_version',1)
    if type(relay) is not int or relay not in (0,1) or type(job) is not int or job!=(2 if relay else 1) or relay and not (handoff and post_cost):
        raise ValueError('typed relay source requires exact retained handoff/post-TX and source job version2')
    continuation=build.get('pcm_host_continuation_version',0)
    if type(continuation) is not int or continuation not in (0,1) or continuation and not (relay and handoff and ready and not provider):
        raise ValueError('Host continuation requires the exact retained relay/ready owner and ordinary clock')
    cancel=build.get('pcm_stop_cancel_version',0)
    if type(cancel) is not int or cancel not in (0,2) or cancel and not (restart and relay and ready and not continuation and not provider):
        raise ValueError('BODY local CANCEL2 requires retained original relay/ready; excludes clock/Host continuation')
    from application_radio_role import policy as application_role_policy
    application_role_policy(build)
    due_first=build.get('pcm_body_due_first_version',0)
    if type(due_first) is not int or due_first not in (0,1) or due_first and not (relay and ready and restart and not (provider or continuation or control)):
        raise ValueError('held-first entry requires original retained relay/ready BODY')
    partial=build.get('pcm_source_partial_version',0)
    if type(partial) is not int or partial not in (0,1) or partial and not relay:
        raise ValueError('typed partial source observation requires relay owner')
    block=tx_block_start_policy(build)
    chain=rx_admission_policy(build)
    return dict(**({'native_period_irq_clock_version':irq_clock} if irq_clock else {}),**({'relay_ready_priority_version':relay_ready} if relay_ready else {}),**({'rx_handoff_copy_version':composition} if composition else {}),**({'pcm_submit_o2_version':submit_o2} if submit_o2 else {}),**({'pcm_submit_sram_version':submit_sram} if submit_sram else {}),**({'native_prepare_sram_version':prepare_sram} if prepare_sram else {}),**({'native_period_cost_version':period_cost} if period_cost else {}),**({'native_event_source_version':event_source} if event_source else {}),**({'idle_timeout_version':idle} if idle else {}),**({'native_event_anomaly_version':event_diag} if event_diag else {}),**({'source_slack_version':slack} if slack else {}),**({'channel_fault_diag_version':channel_fault} if channel_fault else {}),**({'core_fault_diag_version':core_fault} if core_fault else {}),**({'defer_source_arm_version':arm_defer} if arm_defer else {}),**({'source_clock_diag_version':clock_diag} if clock_diag else {}),**({'publish_atomic_version':publication} if publication else {}),**({'tx_controller_first_version':tx_copy} if tx_copy else {}),**({'internal_handoff_version':internal} if internal else {}),**({'source_due_diag_version':source_due} if source_due else {}),**({'rx_last_good_version':retention} if retention else {}),**({'rx_pair_diag_version':pair_diag} if pair_diag else {}),**({'prepared_tx_first_version':prepared} if prepared else {}),**({'rx_controller_clock_version':rx_provider} if rx_provider else {}),**({'rx_clock_budget_version':rx_budget} if rx_budget else {}),**({'rx_clock_trace_version':rx_trace} if rx_trace else {}),**({'body_psk4m_version':radio} if radio else {}),**({'normal_stop_version':normal_stop} if normal_stop else {}),body_media_update_version=media,stop_cancel_version=cancel,host_continuation_version=continuation,controller_clock_provider_version=provider,period_us=10000,business_bytes=320,native_bytes=323,mic_bytes=4 if build['pcm_secure_experiment'] else 0,
        **({'source_trace_defer_version':trace_defer} if trace_defer else {}),**({'native_cancel_trace_version':cancel_trace} if cancel_trace else {}),**({'native_cancel_source_version':cancel_source} if cancel_source else {}),rx_checked_copy_version=rx_copy,ready_project_version=ready,body_restart_version=restart,block_start_version=block,rx_admission_trace_version=chain,timing_budget=budget,source_flush_version=flush,pre_tx_ingress_version=pre,
        journal_version=build.get('pcm_body_periodic_journal_version',0),
        rx_entry_version=build.get('pcm_rx_entry_version',0),
        identity_cache_version=build.get('pcm_crypto_identity_cache_version',0),
        retained_identity_version=build.get('pcm_body_retained_identity_version',0),
        child_failure_version=build.get('child_crypto_failure_version',0),
        post_phase_version=build.get('pcm_post_phase_version',0),
        task_service_version=build.get('pcm_body_task_service_version',0),
        tx_prepare_version=prepare,input_single_lock_version=single_lock,native_frontier_version=frontier,accept_frontier_version=accepted,irq_cost_version=irq_cost,reject_cost_version=rejected_cost,
        source_partial_version=partial,relay_source_version=relay,source_job_version=job,post_tx_cost_version=post_cost,source_handoff_version=handoff,source_priority_version=priority,post_flush_rearm_version=rearm,host_history_version=history,
        **({'post_flush_held_rx_version':held_rearm} if held_rearm else {}),
        **({'rx_after_llcp_version':after_llcp} if after_llcp else {}),
        **({'source_after_llcp_version':source_after_llcp} if source_after_llcp else {}),
        **({'source_after_auth_version':source_after_auth} if source_after_auth else {}),
        **({'channel_tail_rx_version':channel_tail} if channel_tail else {}),
        **({'relay_submit_defer_version':1} if relay_submit else {}),
        body_control_service_version=control,**({'rx_wake_drain_version':rx_drain} if rx_drain else {}),
        checked_copy=checked,rx_identity_diag_version=diagnostic,source_duration_ms=duration,
        physical_bound_verified=False,full_acceptance=False)


def periodic_body_capture_profile(expected,*,coupler_rf=False):
    """Explicit secure periodic capture admission; never ordinary acceptance."""
    pair={'23121301','23121309'} if coupler_rf is True else {'23121301','23121305'}
    if (type(coupler_rf) is not bool or not isinstance(expected,dict) or set(expected)!=pair or
        any(not isinstance(b,dict) for b in expected.values())):
        raise ValueError('two authorized explicit periodic BODY capture builds required')
    if any(type(b.get('node')) is not int for b in expected.values()) or sorted(b['node'] for b in expected.values())!=[1,2]:
        raise ValueError('distinct typed application nodes1/2 required')
    if len({tuple(sorted(rx_reserve_irq_policy(b).items())) for b in expected.values()})!=1:
        raise ValueError('matching inter-post IRQ capture owners required')
    from relay_source_evidence import owner_policy
    if len({owner_policy(b) for b in expected.values()})!=1:
        raise ValueError('matching typed PCM source owners required')
    if len({b.get('pcm_source_slot_version',0) for b in expected.values()})!=1:
        raise ValueError('matching source-slot/retirement contract required')
    if len({b.get('pcm_source_accounting_version',0) for b in expected.values()})!=1:
        raise ValueError('matching source-accounting contract required')
    for b in expected.values():
        p=periodic_body_profile(dict(b,control_node=b['node']))
        if (p['journal_version']!=1 or b.get('pcm_secure_experiment') is not True or
            b.get('pcm_layout_capture_experiment') is not True or
            any(type(b.get(k)) is not int or b[k]!=1 for k in
                ('pcm_body_observation_version','pcm_tx_envelope_version','pcm_rx_envelope_version','pcm_rx_identity_version',
                 'pcm_sdu_receipt_version','pcm_tx_storage_version','pcm_playout_wake_version',
                 'service_channel_live_map_version','service_channel_map_binding_version')) or
            type(b.get('pcm_tx_storage_alignment')) is not int or b['pcm_tx_storage_alignment']!=4):
            raise ValueError('periodic capture requires secure native envelopes/identity and cold journal1')
    if len({body_restart_policy(b) for b in expected.values()})!=1:
        raise ValueError('matching single or two-stream BODY profiles required')
    if len({b.get('pcm_body_media_update_version',0) for b in expected.values()})!=1:
        raise ValueError('matching explicit BODY MEDIA selections required')
    from application_radio_role import policy as role_policy
    if len({role_policy(b) for b in expected.values()})!=1:
        raise ValueError('matching explicit application/radio role policy required')
    if len({b.get('pcm_body_media_return_version',0) for b in expected.values()})!=1:
        raise ValueError('matching BODY deferred return witness versions required')
    if len({b.get('pcm_tx_reject_cost_version',0) for b in expected.values()})!=1:
        raise ValueError('matching rejected TX observation versions required')
    if len({b.get('pcm_input_single_lock_version',0) for b in expected.values()})!=1:
        raise ValueError('matching input-lock execution versions required')
    if len({b.get('pcm_body_psk4m_version',0) for b in expected.values()})!=1:
        raise ValueError('matching explicit periodic BODY radio selections required')
    if len({tx_mcs_policy(b) for b in expected.values()})!=1:
        raise ValueError('matching per-PDU MCS execution policy required')
    if len({b.get('pcm_rx_clock_trace_version',0) for b in expected.values()})!=1:
        raise ValueError('matching RX clock observation versions required')
    return _campaign_profile_common(expected,periodic_body=True)


def cycle_tx_reject_policy(build):
    v=build.get('pcm_cycle_tx_reject_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed stopped TX rejection schema0/1 required')
    kinds=[build.get(k,0) for k in ('pcm_timed_restart_version','pcm_body_restart_version')]
    if v and (any(type(k) is not int or k not in (0,1) for k in kinds) or build.get('pcm_service_timing_experiment') is not True or build.get('pcm_cycle_time_version')!=2 or
        not (build.get('pcm_timed_restart_version')==1 or build.get('pcm_body_restart_version')==1)):
        raise ValueError('stopped TX rejection archive requires real timed/BODY two-stream retirement')
    return v


def service_duration_ms(build):
    """Diagnostic source window, not a radio capability or timing guarantee.

    Missing revision retains the historical explicit3s fixture. Revision1 uses
    the existing bounded source/control timers and explicit10ms-aligned duration.
    Revision2 preserves the explicit1s BODY fixture. Revision3 admits only the
    explicit3s retained secure BODY STOP/START fixture; no fault/rebind expansion.
    Revision4 holds the same normally stopped secure BODY stream for 30s.
    A longer requested window is not evidence the source actually ran that long.
    """
    revision=build.get('pcm_service_duration_version',0)
    duration=build.get('pcm_duration_ms',3000)
    if type(revision) is not int or revision not in (0,1,2,3,4) or type(duration) is not int:
        raise ValueError('typed service source-duration revision and milliseconds required')
    if revision==4:
        required=('pcm_body_periodic_version','pcm_body_restart_version','pcm_normal_stop_version')
        if (duration!=BODY_SUSTAINED_DURATION_MS or build.get('pcm_duration_explicit') is not True or
                build.get('pcm_secure_experiment') is not True or
                any(type(build.get(key)) is not int or build[key]!=1 for key in required)):
            raise ValueError('duration revision4 requires explicit30s secure BODY with retained normal STOP')
    elif revision==3:
        if (type(build.get("pcm_body_periodic_version")) is not int or build["pcm_body_periodic_version"]!=1 or
            duration!=3000 or build.get("pcm_duration_explicit") is not True):
            raise ValueError("duration revision3 is the explicit3s retained secure periodic BODY candidate only")
    elif revision==2:
        if type(build.get('pcm_body_periodic_version')) is not int or build['pcm_body_periodic_version']!=1 or duration!=1000 or build.get('pcm_duration_explicit') is not True:
            raise ValueError('duration revision2 is the explicit1s periodic BODY candidate only')
    elif revision==0:
        if duration!=3000:raise ValueError('legacy service timing requires3s source duration')
    elif build.get('pcm_duration_explicit') is not True or not 3000<=duration<=86400000 or duration%10:
        raise ValueError('service source duration requires explicit3000..86400000ms in10ms units')
    return duration


def due_service_stage(build):
    enabled=build.get('pcm_due_service_experiment',False)
    if type(enabled) is not bool:raise ValueError('typed due service selection required')
    stage=build.get('pcm_due_service_stage','tail' if enabled else None)
    if (enabled and (type(stage) is not str or stage not in ('tail','entry'))) or (not enabled and stage is not None):
        raise ValueError('explicit consistent due service stage required')
    return stage


def event_margin(expected):
    """Versioned diagnostic selection, with the retained V7 boolean alias.

    A missing new key preserves recorded old manifests. Never infer a margin
    from UART wire bytes, successful callbacks or the requested SDU size.
    """
    wide=expected.get('pcm_1440_wide_event_experiment',False)
    mode=expected.get('pcm_1440_event_margin','both' if wide else 'none')
    if (type(wide) is not bool or type(mode) is not str or mode not in EVENT_PROFILES or
        wide!=(mode=='both')):
        raise ValueError('explicit consistent diagnostic event-margin selection required')
    return mode

def dimensions(period_us=10000):
    if type(period_us) is not int or period_us not in (10000,20000):
        raise ValueError('only explicit10ms/20ms PCM observation profiles exist')
    return period_us*32//1000


def selected(expected):
    large=expected.get('pcm_1440_session_experiment',False)
    if type(large) is not bool:raise ValueError('explicit boolean1440B session selection required')
    keys=('pcm_period_us','pcm_sdu_bytes','pcm_20ms_experiment')
    if not any(k in expected for k in keys):
        if large or 'pcm_format' in expected:raise ValueError('complete PCM profile/format required')
        return 10000,320,False
    if not all(k in expected for k in keys):raise ValueError('incomplete PCM build profile')
    p,n,x=(expected[k] for k in keys)
    if type(n) is not int or type(x) is not bool or type(p) is not int or n!=(1440 if large else dimensions(p)) or x!=(p==20000) or large and p!=10000:
        raise ValueError('PCM build size/period/experimental flag mismatch')
    fmt=_format(p,n,large)
    if 'pcm_format' in expected:
        value=expected['pcm_format']
        if type(value) is not dict or value!=fmt or any(type(v) is not int for v in value.values()):
            raise ValueError('PCM format contract mismatch')
    elif large:raise ValueError('explicit1440B format contract required')
    return p,n,x


def _format(period,size,large):
    return {'sample_rate_hz':48000 if large else 16000,'interval_us':period,'sdu_bytes':size,
            'bits':24 if large else 16,'channels':1,'signed_samples':1,'little_endian':1}


def format_contract(expected):
    period,size,_=selected(expected)
    return _format(period,size,expected.get('pcm_1440_session_experiment',False))


def source_lead(expected):
    """Local preparation experiment pinned by build metadata, never UART inference."""
    period,_,experimental=selected(expected)
    timing=expected.get('pcm_service_timing_experiment',False)
    if type(timing) is not bool:raise ValueError('explicit service timing boolean required')
    if timing:
        if expected.get('pcm_source_lead_us')!=0 or type(expected.get('pcm_source_lead_us')) is not int or expected.get('pcm_source_5ms_lead_experiment') is not False:
            raise ValueError('service timing uses an explicit radio collection phase, no legacy producer lead')
        return 0
    keys=('pcm_source_lead_us','pcm_source_5ms_lead_experiment')
    if not any(k in expected for k in keys):return period//2
    if not all(k in expected for k in keys):raise ValueError('incomplete PCM source policy')
    lead,changed=(expected[k] for k in keys)
    if (type(lead) is not int or type(changed) is not bool or
            changed and not experimental or lead!=(5000 if changed else period//2)):
        raise ValueError('PCM source preparation policy mismatch')
    return lead


def paired(expected):
    profiles=[selected(e) for e in expected.values()]
    if len(profiles)!=2 or profiles[0]!=profiles[1]:raise ValueError('matching PCM build profiles required')
    if len({source_lead(e) for e in expected.values()})!=1:raise ValueError('matching experimental source policies required')
    return profiles[0]


def paired_peer_discovery(expected):
    """Explicit non-media entry only. Never downgrade an audited PCM pair.
    The returned profile below describes the local compatibility REQUEST,
    not a configured/installed/observed wireless stream."""
    boards=list(expected.values());flags=[b.get('peer_discovery_only',False) for b in boards]
    versions=[b.get('peer_discovery_version',0) for b in boards]
    if len(boards)!=2 or any(type(v) is not bool for v in flags) or any(type(v) is not int for v in versions):
        raise ValueError('two typed peer-discovery policies required')
    if flags==[False,False] and versions==[0,0]:return False
    fmt=dict(sample_rate_hz=16000,interval_us=10000,sdu_bytes=320,bits=16,channels=1,signed_samples=1,little_endian=1)
    if flags!=[True,True] or versions!=[1,1] or any(b.get('pcm_session_audit') is not False or
        b.get('service_channel_audit') is not False or b.get('device_discovery_only',False) is not False or
        b.get('pcm_secure_experiment',False) is not False or b.get('pcm_format')!=fmt for b in boards):
        raise ValueError('matching non-media peer-only baseline requests required')
    return True

def campaign_profile(expected,peer_reset=False):
    if any(type(b.get('pcm_tx_pressure_version',0)) is not int or b.get('pcm_tx_pressure_version',0)!=0
           for b in expected.values()):raise ValueError('TX pressure is an explicitly selected BODY observer only')
    if any(type(b.get('pcm_body_periodic_version',0)) is not int or b.get('pcm_body_periodic_version',0)!=0 for b in expected.values()):
        raise ValueError('periodic BODY candidate requires its own hardware evidence contract')
    for build in expected.values():
        version=build.get('pcm_body_transport_version',0)
        observation=build.get('pcm_body_observation_version',0)
        if type(version) is not int or version or type(observation) is not int or observation:
            raise ValueError('BODY-over-opaque transport requires dedicated evidence; ordinary PCM campaign refuses this scope')
    return _campaign_profile_common(expected,peer_reset)


def discovery_query_capture_profile(expected):
    """Explicit candidate client / known-peer server capture, never media.

    Compiled radio frame/buffer modules may be present without an installed
    channel. Keep the ordinary PCM campaign gate unchanged; this scope requests
    capabilities only and cannot accept an audited/active media profile.
    """
    if not paired_peer_discovery(expected):raise ValueError('explicit non-media peer discovery pair required')
    boards={b.get('node'):b for b in expected.values()}
    if set(boards)!={1,2}:raise ValueError('one actual client/node1 and server/node2 required')
    handoffs=[b.get('native_ssap_handoff_version',0) for b in boards.values()]
    if any(type(v) is not int or v not in (0,1,2) for v in handoffs) or len(set(handoffs))!=1:
        raise ValueError('matching typed native SSAP handoff versions required')
    # A discovery-only build can link the review code, never a live BODY owner.
    review=[b.get('radio_native_review_version',0) for b in boards.values()]
    if any(type(v) is not int or v not in (0,1) for v in review) or len(set(review))!=1:
        raise ValueError('query requires paired non-media native review versions')
    for node,b in boards.items():
        declarations={'device_discovery_radio_version':2 if node==1 else 3,
            'device_connect_version':2 if node==1 else 0}
        server=b.get('device_server_version')
        if type(server) is not int or (server!=0 if node==1 else server not in (1,2)):
            raise ValueError('typed known-peer server version required')
        if server==2 and handoffs[0]!=2:raise ValueError('deferred server requires overflow-tagged custody version2')
        if any(type(b.get(k)) is not int or b[k]!=v for k,v in declarations.items()):
            raise ValueError('typed candidate client / known-peer server versions required')
        if b.get('device_discovery_only') is not False:raise ValueError('radio-only entry is not a query server')
        if any(b.get(k,0) for k in ('peer_session_version','pcm_body_transport_version','pcm_body_periodic_version',
            'pcm_body_restart_version','pcm_timed_restart_version','pcm_recovery_experiment','pcm_restart_experiment',
            'pcm_reconfigure_experiment','pcm_service_timing_experiment','iob_parameter_exchange_version',
            'iob_update_empty_phase_version','iob_media_update_phase_version','pcm_source_priority_version',
            'pcm_relay_source_version','pcm_source_handoff_version','security_hci_owner_version')):
            raise ValueError('query capture excludes media/security/update/source experiments')
        for k in ('radio_frame_contract_version','radio_buffer_contract_version'):
            if type(b.get(k)) is not int or b[k]!=1:raise ValueError('compiled baseline contract identity required')
    return 10000,320,False # Local compatibility REQUEST, not a configured SDU.


def _campaign_profile_common(expected,peer_reset=False,*,periodic_body=False):
    if any('pcm_gfsk2m_version' in x for x in expected.values()):
        from gfsk2m_profile import pair_profile
        pair_profile(expected,peer_reset=peer_reset,periodic_body=periodic_body)
    if len({cycle_tx_reject_policy(b) for b in expected.values()})!=1:raise ValueError('paired stopped TX rejection schema required')
    from source_distribution_evidence import policy as source_distribution_policy,core_policy as core_entry_policy,dispatch_policy,preclaim_trace_policy,preclaim_irq_policy
    if len({source_distribution_policy(b) for b in expected.values()})!=1:raise ValueError('paired source distribution required')
    if len({core_entry_policy(b) for b in expected.values()})!=1:raise ValueError('paired core entry observation required')
    if len({dispatch_policy(b) for b in expected.values()})!=1:raise ValueError('paired core dispatch observation required')
    if len({preclaim_trace_policy(b) for b in expected.values()})!=1:raise ValueError('paired preclaim trace required')
    if len({preclaim_irq_policy(b) for b in expected.values()})!=1:raise ValueError('paired preclaim IRQ observation required')
    prepared=[b.get('pcm_prepared_tx_first_version',0) for b in expected.values()]
    if len(prepared)!=2 or any(type(v) is not int or v not in (0,1) for v in prepared) or prepared[0]!=prepared[1] or prepared[0] and not periodic_body:
        raise ValueError('prepared-source ordering requires paired explicit periodic owners')
    core_fault=[b.get('pcm_core_fault_diag_version',0) for b in expected.values()]
    if len(core_fault)!=2 or any(type(v) is not int or v not in (0,1) for v in core_fault) or core_fault[0]!=core_fault[1]:
        raise ValueError('paired typed core-fault diagnostic0/1 required')
    event_diag=[b.get('native_event_anomaly_version',0) for b in expected.values()]
    if len(event_diag)!=2 or any(type(v) is not int or v not in (0,1) for v in event_diag) or event_diag[0]!=event_diag[1]:raise ValueError('paired typed native event anomaly required')
    cancel_trace=[b.get('native_cancel_trace_version',0) for b in expected.values()]
    if len(cancel_trace)!=2 or any(type(v) is not int or v not in (0,1) for v in cancel_trace) or cancel_trace[0]!=cancel_trace[1]:raise ValueError('paired typed CANCEL trace required')
    channel_fault=[b.get('pcm_channel_fault_diag_version',0) for b in expected.values()]
    if len(channel_fault)!=2 or any(type(v) is not int or v not in (0,1) for v in channel_fault) or channel_fault[0]!=channel_fault[1] or channel_fault[0] and not core_fault[0]:
        raise ValueError('paired typed channel-fault diagnostic requires first core-fault owner')
    from rx_wake_drain_evidence import policy as rx_wake_drain_policy,after_llcp_policy,source_after_llcp_policy,channel_tail_policy
    rx_drain=[rx_wake_drain_policy(b) for b in expected.values()]
    if len(rx_drain)!=2 or rx_drain[0]!=rx_drain[1]:raise ValueError('paired RX wake drain required')
    after_llcp=[after_llcp_policy(b) for b in expected.values()]
    if len(after_llcp)!=2 or after_llcp[0]!=after_llcp[1] or after_llcp[0] and not periodic_body:
        raise ValueError('paired post-LLCP ingress requires periodic BODY')
    source_after_llcp=[source_after_llcp_policy(b) for b in expected.values()]
    if source_after_llcp[0]!=source_after_llcp[1]:raise ValueError('paired post-LLCP source claim required')
    from rx_wake_drain_evidence import source_after_auth_policy
    if len({source_after_auth_policy(b) for b in expected.values()})!=1:
        raise ValueError('paired post-auth source claim required')
    channel_tail=[channel_tail_policy(b) for b in expected.values()]
    if channel_tail[0]!=channel_tail[1]:raise ValueError('paired channel tail RX required')
    idle=[b.get('pcm_idle_timeout_version',0) for b in expected.values()]
    if len(idle)!=2 or any(type(v) is not int or v not in (0,1,2) for v in idle) or idle[0]!=idle[1] or idle[0] and not periodic_body:
        raise ValueError('idle timeout requires paired explicit periodic owners')
    composition=[idle_cancel_observation_policy(b) for b in expected.values()]
    if len(composition)!=2 or composition[0]!=composition[1]:
        raise ValueError('paired idle/CANCEL observation composition required')
    arm_defer=[b.get('pcm_defer_source_arm_version',0) for b in expected.values()]
    if len(arm_defer)!=2 or any(type(v) is not int or v not in (0,1) for v in arm_defer) or arm_defer[0]!=arm_defer[1] or arm_defer[0] and not periodic_body:
        raise ValueError('deferred source arm requires paired explicit periodic owners')
    slack=[b.get('pcm_source_slack_version',0) for b in expected.values()]
    if len(slack)!=2 or any(type(v) is not int or v not in (0,1,2,3) for v in slack) or slack[0]!=slack[1] or slack[0] and not periodic_body:
        raise ValueError('source slack requires paired explicit periodic owners')
    clock_diag=[b.get('pcm_source_clock_diag_version',0) for b in expected.values()]
    if len(clock_diag)!=2 or any(type(v) is not int or v not in (0,1) for v in clock_diag) or clock_diag[0]!=clock_diag[1] or clock_diag[0] and not periodic_body:
        raise ValueError('source clock continuity requires paired periodic owners')
    trace_defer=[source_trace_defer_policy(b) for b in expected.values()]
    if len(trace_defer)!=2 or trace_defer[0]!=trace_defer[1] or trace_defer[0] and not periodic_body:
        raise ValueError('deferred source trace requires paired explicit periodic owners')
    publication=[b.get('pcm_publish_atomic_version',0) for b in expected.values()]
    if len(publication)!=2 or any(type(v) is not int or v not in (0,1) for v in publication) or publication[0]!=publication[1] or publication[0] and not periodic_body:
        raise ValueError('atomic publication requires paired explicit periodic owners')
    tx_copy=[b.get('pcm_tx_controller_first_version',0) for b in expected.values()]
    if len(tx_copy)!=2 or any(type(v) is not int or v not in (0,1) for v in tx_copy) or tx_copy[0]!=tx_copy[1] or tx_copy[0] and not periodic_body:
        raise ValueError('TX copy-first requires paired explicit periodic owners')
    internal=[b.get('pcm_internal_handoff_version',0) for b in expected.values()]
    if len(internal)!=2 or any(type(v) is not int or v not in (0,1) for v in internal) or internal[0]!=internal[1] or internal[0] and not periodic_body:
        raise ValueError('internal handoff reason requires paired explicit periodic owners')
    due_versions=[b.get('pcm_source_due_diag_version',0) for b in expected.values()]
    if len(due_versions)!=2 or any(type(v) is not int or v not in (0,1) for v in due_versions) or due_versions[0]!=due_versions[1] or due_versions[0] and not periodic_body:
        raise ValueError('source due diagnostic requires paired periodic owners')
    pairs=[b.get('pcm_rx_pair_diag_version',0) for b in expected.values()]
    if len(pairs)!=2 or any(type(v) is not int or v not in (0,1) for v in pairs) or pairs[0]!=pairs[1] or pairs[0] and not periodic_body:
        raise ValueError('raw pair diagnostic requires paired explicit periodic owners')
    retention=[b.get('pcm_rx_last_good_version',0) for b in expected.values()]
    if (len(retention)!=2 or any(type(v) is not int or v not in (0,1,2) for v in retention) or
        (1 in retention and retention[0]!=retention[1]) or (any(retention) and not periodic_body)):
        raise ValueError('RX last-good requires explicit periodic owners; v1 remains a paired comparison')
    traces=[b.get('pcm_rx_clock_trace_version',0) for b in expected.values()]
    if len(traces)!=2 or any(type(v) is not int or v not in (0,1,2,3) for v in traces) or traces[0]!=traces[1] or traces[0] and not periodic_body:
        raise ValueError('typed RX clock trace requires its explicit paired periodic owner')
    radios=[b.get('pcm_body_psk4m_version',0) for b in expected.values()]
    if len({tx_mcs_policy(b) for b in expected.values()})!=1:
        raise ValueError('matching per-PDU MCS policy required')
    if len(radios)!=2 or any(type(v) is not int or v not in (0,1) for v in radios) or radios[0]!=radios[1] or radios[0] and not periodic_body:
        raise ValueError('typed matching PSK4M BODY revision requires its explicit capture owner')
    if not periodic_body and any(b.get('pcm_relay_source_version',0) for b in expected.values()):
        raise ValueError('relay source is admitted only by the retained periodic BODY profile')
    """Shared control/capture constraints AFTER explicit transport selection.

    Not an ordinary PCM acceptance escape hatch. The isolated BODY observer
    validates its own exact version/configuration before using this helper.
    """
    if type(periodic_body) is not bool:raise ValueError('explicit periodic capture selection required')
    publication=[b.get('native_crypto_publication_version',0) for b in expected.values()]
    if len(publication)!=2 or any(type(v) is not int or v not in (0,1) for v in publication) or publication[0]!=publication[1]:
        raise ValueError('matching typed native crypto publication versions required for controlled capture')
    failure=[b.get('child_crypto_failure_version',0) for b in expected.values()]
    if (len(failure)!=2 or any(type(v) is not int or v not in (0,1) for v in failure) or failure[0]!=failure[1] or
        failure[0] and not all(b.get('pcm_secure_experiment') is True or b.get('parent_auth_after_pcm_experiment') is True for b in expected.values())):
        raise ValueError('matching typed child failure records require a parent-auth profile')
    if periodic_body:
        if peer_reset:raise ValueError('periodic BODY capture excludes fault reset')
        for b in expected.values():periodic_body_profile(dict(b,control_node=b.get('node')))
    pre=[b.get('pcm_pre_tx_ingress_version',0) for b in expected.values()]
    if len(pre)!=2 or any(type(v) is not int or v not in (0,1) for v in pre) or pre[0]!=pre[1] or pre[0] and not periodic_body:
        raise ValueError('matching selected BODY pre-TX ingress revisions required')
    frontier=[b.get('pcm_tx_native_frontier_version',0) for b in expected.values()]
    if len(frontier)!=2 or any(type(v) is not int or v not in (0,1) for v in frontier) or frontier[0]!=frontier[1]:
        raise ValueError('matching typed native TX frontier revisions required')
    priority=[b.get('pcm_source_priority_version',0) for b in expected.values()]
    if (len(priority)!=2 or any(type(v) is not int or v not in (0,1) for v in priority) or priority[0]!=priority[1] or
        priority[0] and not periodic_body):raise ValueError('matching selected BODY source priority revisions required')
    control=[b.get('pcm_body_control_service_version',0) for b in expected.values()]
    if (len(control)!=2 or any(type(v) is not int or v not in (0,1,2) for v in control) or control[0]!=control[1] or
        control[0] and not periodic_body):raise ValueError('matching selected BODY control-service revisions required')
    flush=[b.get('pcm_source_flush_version',0) for b in expected.values()]
    if (len(flush)!=2 or any(type(v) is not int or v not in (0,1) for v in flush) or flush[0]!=flush[1] or
            flush[0] and not periodic_body):raise ValueError('matching selected BODY flush profiles required')
    body_task=[b.get('pcm_body_task_service_version',0) for b in expected.values()]
    if (len(body_task)!=2 or any(type(v) is not int or v not in (0,1) for v in body_task) or body_task[0]!=body_task[1] or
        body_task[0] and not periodic_body):
        raise ValueError('matching typed BODY task service is isolated to periodic BODY capture')
    wake=[b.get('pcm_playout_wake_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in wake) or len(set(wake))!=1 or \
       any(v and b.get('pcm_session_audit') is not True for v,b in zip(wake,expected.values())):
        raise ValueError('matching typed ordinary playout wake revisions required')
    framing=[b.get('radio_frame_contract_version',0) for b in expected.values()]
    if (len(framing)!=2 or any(type(v) is not int or v not in (0,1) for v in framing) or len(set(framing))!=1 or
        framing[0] and not all(b.get('service_channel_audit') is True for b in expected.values())):
        raise ValueError('matching explicit frame contract records required')
    native_review=[b.get('radio_native_review_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1,2) for v in native_review) or len(set(native_review))!=1 or
        native_review[0] and not framing[0] or native_review[0]==2 and not periodic_body):
        raise ValueError('matching native review policy and explicit frame contract required')
    buffers=[b.get('radio_buffer_contract_version',0) for b in expected.values()]
    if (len(buffers)!=2 or any(type(v) is not int or v not in (0,1) for v in buffers) or len(set(buffers))!=1 or
        buffers[0] and not all(b.get('service_channel_audit') is True for b in expected.values())):
        raise ValueError('matching explicit native buffer contracts required')
    block=[tx_block_start_policy(b) for b in expected.values()]
    if len(block)!=2 or block[0]!=block[1] or block[0] and not periodic_body:raise ValueError('paired block-start requires explicit periodic BODY capture')
    policies=[tx_storage_policy(b) for b in expected.values()]
    if len(policies)!=2 or policies[0]!=policies[1]:raise ValueError('matching owned-TX storage policies required')
    security_hci=[b.get('security_hci_owner_version',0) for b in expected.values()]
    if (len(security_hci)!=2 or any(type(v) is not int or v not in (0,1,2) for v in security_hci) or
        len(set(security_hci))!=1 or security_hci[0] and not all(b.get('pcm_session_audit') is True and
            (b.get('pcm_secure_experiment') is True or b.get('parent_auth_after_pcm_experiment') is True)
            for b in expected.values())):raise ValueError('paired typed encryption HCI owner requires actual parent authentication profile')
    events=[b.get('security_hci_event_version',0) for b in expected.values()]
    if (len(events)!=2 or any(type(v) is not int or v not in (0,1) for v in events) or
        len(set(events))!=1 or events[0] and security_hci!=[2,2]):
        raise ValueError('paired typed internal HCI event custody requires four-class parent-auth ownership')
    nodes=[b.get('security_hci_node_version',0) for b in expected.values()]
    if (len(nodes)!=2 or any(type(v) is not int or v not in (0,1) for v in nodes) or
        len(set(nodes))!=1 or nodes[0] and events!=[1,1]):raise ValueError('native node custody requires paired internal event ownership')
    workers=[b.get('crypto_worker_custody_version',0) for b in expected.values()]
    if (len(workers)!=2 or any(type(v) is not int or v not in (0,1) for v in workers) or
        len(set(workers))!=1 or workers[0] and nodes!=[1,1]):
        raise ValueError('crypto worker custody requires paired typed native-node parent-auth ownership')
    tasks=[b.get('crypto_task_custody_version',0) for b in expected.values()]
    if (len(tasks)!=2 or any(type(v) is not int or v not in (0,1) for v in tasks) or
        len(set(tasks))!=1 or tasks[0] and workers!=[1,1]):
        raise ValueError('RAM crypto task custody requires paired checked crypto workers')
    aes=[b.get('crypto_aes_quiet_version',0) for b in expected.values()]
    if (len(aes)!=2 or any(type(v) is not int or v not in (0,1,2) for v in aes) or
        len(set(aes))!=1 or aes[0] and tasks!=[1,1]):
        raise ValueError('native AES queue gate requires paired RAM task custody')
    aes_tasks=[b.get('crypto_aes_task_custody_version',0) for b in expected.values()]
    if (len(aes_tasks)!=2 or any(type(v) is not int or v not in (0,1) for v in aes_tasks) or
        len(set(aes_tasks))!=1 or (aes_tasks[0]==1)!=(aes==[2,2])):
        raise ValueError('native AES task custody requires paired snapshot2')
    crypto_messages=[b.get('crypto_message_custody_version',0) for b in expected.values()]
    if (len(crypto_messages)!=2 or any(type(v) is not int or v not in (0,1) for v in crypto_messages) or
        len(set(crypto_messages))!=1 or crypto_messages[0] and aes_tasks!=[1,1]):
        raise ValueError('Controller message custody requires paired AES64 task ownership')
    crypto_epochs=[b.get('crypto_parent_epoch_version',0) for b in expected.values()]
    if (len(crypto_epochs)!=2 or any(type(v) is not int or v not in (0,1) for v in crypto_epochs) or
        len(set(crypto_epochs))!=1 or crypto_epochs[0] and crypto_messages!=[1,1]):
        raise ValueError('parent KDF epoch requires paired Controller message custody')
    task_heap=[b.get('crypto_task_heap_custody_version',0) for b in expected.values()]
    if (len(task_heap)!=2 or any(type(v) is not int or v not in (0,1) for v in task_heap) or
        len(set(task_heap))!=1 or task_heap[0] and crypto_epochs!=[1,1]):
        raise ValueError('actual RAM/AES kernel-free custody requires paired parent KDF epoch')
    ecc_boundary=[b.get('crypto_ecc_boundary_version',0) for b in expected.values()]
    if (len(ecc_boundary)!=2 or any(type(v) is not int or v not in (0,1) for v in ecc_boundary) or
        len(set(ecc_boundary))!=1 or ecc_boundary[0] and task_heap!=[1,1]):
        raise ValueError('ECC loan boundary requires paired task heap custody')
    pair_context=[b.get('crypto_pair_context_version',0) for b in expected.values()]
    if (len(pair_context)!=2 or any(type(v) is not int or v not in (0,1,2) for v in pair_context) or
        len(set(pair_context))!=1 or pair_context[0] and ecc_boundary!=[1,1]):
        raise ValueError('pairing context guard requires paired native security custody')
    hci_context=[b.get('crypto_hci_context_version',0) for b in expected.values()]
    if (len(hci_context)!=2 or any(type(v) is not int or v not in (0,1) for v in hci_context) or
        len(set(hci_context))!=1 or hci_context[0] and (pair_context!=[2,2] or events!=[1,1])):
        raise ValueError('encryption-change context guard requires paired SM-context2/internal-event1 custody')
    empty_update=[b.get('iob_update_empty_phase_version',0) for b in expected.values()]
    if (len(empty_update)!=2 or any(type(v) is not int or v not in (0,1) for v in empty_update) or
        len(set(empty_update))!=1 or empty_update[0] and (peer_reset or not all(
            b.get('service_channel_audit') is True and b.get('pcm_session_audit') is not True and
            b.get('iob_parameter_exchange_version')==1 and b.get('iob_parameter_trace_version')==1 and
            not b.get('device_discovery_version') and not b.get('peer_discovery_version') and
            not b.get('iob_parameter_runtime_exercise_version') for b in expected.values()))):
        raise ValueError('matching typed empty-ISO phase experiment requires channel/labels/retired trace and forbids PCM/recovery/discovery')
    media_update=[b.get('iob_media_update_phase_version',0) for b in expected.values()]
    if (len(media_update)!=2 or any(type(v) is not int or v not in (0,1) for v in media_update) or
        len(set(media_update))!=1 or media_update[0] and (peer_reset or empty_update[0] or not all(
            b.get('pcm_session_audit') is True and b.get('service_channel_audit') is True and
            b.get('pcm_service_timing_experiment') is True and b.get('pcm_source_jobs_audit') is True and
            b.get('pcm_source_budget_experiment') is True and b.get('iob_parameter_exchange_version')==1 and
            b.get('iob_parameter_trace_version')==1 and not b.get('iob_parameter_runtime_exercise_version')
            for b in expected.values()))):
        raise ValueError('matching typed running media phase experiment requires formal timed PCM/labels/source/retired trace')
    retirement=[b.get('iob_media_retirement_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1,2) for v in retirement) or len(set(retirement))!=1 or
        retirement[0] and not media_update[0]):
        raise ValueError('matching typed post-retirement media witness requires running media phase experiment')
    due_first=[b.get('pcm_body_due_first_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in due_first) or len(set(due_first))!=1 or due_first[0] and not periodic_body:
        raise ValueError('matching typed held-first entry revision required')
    from application_radio_role import policy as application_role_policy
    radio=[application_role_policy(b) for b in expected.values()]
    if len(set(radio))!=1 or radio[0][0] and not periodic_body:
        raise ValueError('matching typed application/radio role selection requires periodic BODY')
    stop_cancel=[b.get('pcm_stop_cancel_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1,2) for v in stop_cancel) or len(set(stop_cancel))!=1 or
        stop_cancel[0] and ((media_update[0] and not (periodic_body and all(b.get('pcm_body_media_update_version')==1 for b in expected.values()))) or empty_update[0] or peer_reset or not all(
            b.get('pcm_session_audit') is True and b.get('pcm_restart_experiment') is True and
            not b.get('pcm_recovery_experiment') and not b.get('pcm_reconfigure_experiment') for b in expected.values()))):
        raise ValueError('matching typed local CANCEL mode requires normal two-stream PCM reuse')
    slow=[(b.get('pcm_stop_slow_version',0),b.get('pcm_stop_slow_node',0),b.get('pcm_stop_slow_us',0)) for b in expected.values()]
    if (any(any(type(v) is not int for v in values) for values in slow) or len(set(slow))!=1 or
        slow[0]!=(0,0,0) and (slow[0][0]!=1 or slow[0][1] not in (1,2) or
        not 100000<slow[0][2]<=500000 or slow[0][2]%1000 or stop_cancel[0] or media_update[0] or
        empty_update[0] or peer_reset or not all(b.get('pcm_session_audit') is True and
            b.get('pcm_restart_experiment') is True and not b.get('pcm_recovery_experiment') and
            not b.get('pcm_reconfigure_experiment') for b in expected.values()))):
        raise ValueError('matching typed controlled slow STOP requires isolated DRAIN/START and finite delay')
    peer_session=[b.get('peer_session_version',0) for b in expected.values()]
    peer_format=dict(sample_rate_hz=16000,interval_us=10000,sdu_bytes=320,bits=16,channels=1,signed_samples=1,little_endian=1)
    if (len(peer_session)!=2 or any(type(v) is not int or v not in (0,1) for v in peer_session) or
        len(set(peer_session))!=1 or peer_session[0] and (peer_reset or any(
            b.get('pcm_session_audit') is not True or b.get('service_channel_audit') is not True or
            b.get('peer_discovery_only',False) is not False or b.get('device_discovery_only',False) is not False or
            b.get('pcm_secure_experiment',False) is not False or b.get('pcm_format')!=peer_format
            for b in expected.values()))):
        raise ValueError('matching typed formal selected-peer PCM sessions required')
    preparation=[b.get('peer_prepare_version',0) for b in expected.values()]
    if (len(preparation)!=2 or any(type(v) is not int or v not in (0,1) for v in preparation) or
        len(set(preparation))!=1 or preparation[0] and peer_session!=[1,1]):
        raise ValueError('matching typed selected-peer pre-CONFIGURE revalidation required')
    if paired_peer_discovery(expected):
        if peer_reset:raise ValueError('peer property discovery is not a media recovery fixture')
        return 10000,320,False
    """Shared capture/offline boundary; other20ms fault fixtures are unadapted."""
    stop_admission=[b.get('pcm_stop_admission_version',0) for b in expected.values()]
    if (len(stop_admission)!=2 or any(type(v) is not int or v not in (0,1,2) for v in stop_admission) or
        len(set(stop_admission))!=1 or stop_admission[0] and not all(b.get('pcm_session_audit') is True for b in expected.values())):
        raise ValueError('matching typed formal PCM stop admission revisions required')
    parameters=[b.get('iob_parameter_exchange_version',0) for b in expected.values()]
    precheck=[b.get('native_reference_precheck_version',0) for b in expected.values()]
    if (len(precheck)!=2 or any(type(v) is not int or v not in (0,1) for v in precheck) or precheck[0]!=precheck[1]):
        raise ValueError('matching typed native reference precheck revisions required')
    time_version=[b.get('pcm_time_observation_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in time_version) or time_version[0]!=time_version[1]:
        raise ValueError('matching typed source/consume time observation revisions required')
    if time_version[0] and not all(b.get('pcm_session_audit') is True for b in expected.values()):
        raise ValueError('source/consume observations require formal PCM session')
    cycle_time=[b.get('pcm_cycle_time_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1,2) for v in cycle_time) or len(set(cycle_time))!=1 or
        cycle_time[0] and not all(b.get('pcm_session_audit') is True and
            (b.get('pcm_restart_experiment') is True or b.get('pcm_reconfigure_experiment') is True)
            for b in expected.values())):
        raise ValueError('matching typed cycle-time observations require explicit public multi-stream fixtures')
    timed_restart=[b.get('pcm_timed_restart_version',0) for b in expected.values()]
    if any(b.get('service_channel_open_admission_version',0) and b.get('service_channel_audit') is not True for b in expected.values()):
        raise ValueError('OPEN admission observations require the configured channel owner')
    if any(b.get('service_channel_first_parent_version',0) and b.get('service_channel_map_binding_version')!=1 for b in expected.values()):
        raise ValueError('first-parent witnesses require the first-event map binding')
    selected_parent=[b.get('service_channel_selected_parent_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in ((0,2) if periodic_body else (0,1)) for v in selected_parent) or
        len(set(selected_parent))!=1 or any(v and
            ((not periodic_body and (type(b.get('iob_media_update_phase_version')) is not int or b['iob_media_update_phase_version']!=1)) or
             type(b.get('service_channel_first_parent_version')) is not int or b['service_channel_first_parent_version']!=1)
            for b,v in zip(expected.values(),selected_parent))):
        raise ValueError('selected-parent witnesses require matching MEDIA1 or BODY2 and first-parent evidence')
    if any(b.get('service_channel_initial_map_version',0) and (b.get('service_channel_audit') is not True or
        b.get('service_channel_map_binding_version')!=1 or b.get('service_channel_open_map_arbiter_version')!=2) for b in expected.values()):
        raise ValueError('initial-map preparation requires the configured owner and first-event/map arbitration fences')
    if any(b.get('pcm_retired_report_version',0) and (b.get('pcm_session_audit') is not True or
        b.get('service_channel_audit') is not True or b.get('pcm_cold_control_version',0)!=0) for b in expected.values()):
        raise ValueError('retired report policy requires the default formal PCM owner, outside cold-control')
    if any(b.get('pcm_fault_source_version',0) and (b.get('pcm_session_audit') is not True or
        b.get('service_channel_audit') is not True or b.get('pcm_cold_control_version',0)!=0) for b in expected.values()):
        raise ValueError('fault source metadata requires the default formal PCM/channel owner')
    if any(b.get('pcm_fault_stream_version',0) and (not periodic_body or b.get('pcm_fault_source_version')!=1 or
        b.get('pcm_cold_control_version',0)!=0 or not (b.get('pcm_restart_experiment') is True or
        b.get('pcm_reconfigure_experiment') is True)) for b in expected.values()):
        raise ValueError('fault stream history requires the existing non-cold BODY multi-stream source owner')
    if any(b.get('pcm_retired_report_version')==3 and
        (type(b.get('pcm_baseline_journal_version')) is not int or b['pcm_baseline_journal_version']!=1 or
         b.get('pcm_restart_experiment') is not True) for b in expected.values()):
        raise ValueError('retired report3 requires the explicitly declared baseline restart journal')
    if any(b.get('pcm_retired_report_version')==4 and (not periodic_body or
        type(b.get('pcm_body_periodic_journal_version')) is not int or b['pcm_body_periodic_journal_version']!=1)
        for b in expected.values()):
        raise ValueError('retired report4 requires the explicitly selected periodic BODY single-session journal')
    if any(b.get('service_channel_open_map_arbiter_version',0) and b.get('service_channel_map_binding_version')!=1 for b in expected.values()):
        raise ValueError('OPEN map arbitration requires first-event map binding')
    if any(b.get('service_channel_clock_retry_version',0) and (b.get('service_channel_audit') is not True or b.get('service_channel_map_binding_version')!=1) for b in expected.values()):
        raise ValueError('publication clock retry evidence requires configured channel ownership and map binding')
    if any(b.get('service_channel_open_map_entry_version',0) and b.get('service_channel_open_map_arbiter_version')!=b.get('service_channel_open_map_entry_version') for b in expected.values()):
        raise ValueError('OPEN map entry evidence requires arbitration metadata')
    if any(b.get('pcm_ready_project_version',0) for b in expected.values()) and not periodic_body:
        raise ValueError('complete-before-projection is isolated to retained BODY capture')
    if any(b.get('pcm_tx_irq_cost_version',0) for b in expected.values()) and not periodic_body:
        raise ValueError('IRQ cost is isolated to retained BODY capture')
    if any(b.get('pcm_input_single_lock_version',0) or b.get('pcm_tx_prepare_version',0)==2 for b in expected.values()) and not periodic_body:
        raise ValueError('single-lock input is isolated to explicit BODY capture')
    for key in TRANSPORT_REVISIONS:
        values=[b.get(key,0) for b in expected.values()]
        if key=='pcm_retired_report_version':
            allowed=(0,1,2,3,4)
        elif key in ('pcm_source_timer_version','pcm_preclaim_irq_version'):
            allowed=(0,1,2,3)
        elif key in ('pcm_tx_prepare_version','service_channel_open_map_arbiter_version',
                     'service_channel_open_map_entry_version','service_channel_selected_parent_version',
                     'native_period_cost_version','pcm_source_overdue_wake_version','pcm_body_prepared_view_version',
                     'pcm_collect_opening_reuse_version'):
            allowed=(0,1,2)
        else:
            allowed=(0,1)
        if any(type(v) is not int or v not in allowed for v in values) or len(set(values))!=1:
            raise ValueError('matching typed native transport revisions required')
    if any(b.get('pcm_rx_entry_wake_version',0) and (not periodic_body or
           not b.get('pcm_source_timer_version',0) or b.get('pcm_rx_entry_version')!=2)
           for b in expected.values()):
        raise ValueError('RX wake coverage requires an independent timer and periodic RX entry')
    if not periodic_body and any(b.get('pcm_body_prepared_view_version',0) for b in expected.values()):
        raise ValueError('prepared BODY view requires periodic capture')
    if any(b.get('pcm_tx_clock_fallback_version',0) and (not periodic_body or
           b.get('pcm_source_owner_version')!=1 or b.get('pcm_rx_controller_clock_version')!=1 or
           b.get('pcm_tx_controller_first_version',0) or b.get('pcm_rx_last_good_version',0) not in (0,2))
           for b in expected.values()):
        raise ValueError('TX timeout fallback requires the retained BODY source owner and strict RX Controller copy')
    if any(b.get('pcm_fault_live_version',0) and (not periodic_body or
        b.get('pcm_fault_stream_version')!=1 or b.get('pcm_body_host_history_version')!=1 or
        b.get('pcm_rx_admission_trace_version')!=1) for b in expected.values()):
        raise ValueError('fault-event native snapshot requires existing retained BODY and Host/RX history')
    if any(b.get('native_rx_custody_version',0) and
        (b.get('pcm_session_audit') is not True or b.get('service_channel_audit') is not True or
         type(b.get('native_rx_drain_version')) is not int or b['native_rx_drain_version']!=1) for b in expected.values()):
        raise ValueError('RX custody requires formal PCM/channel and native RX drain observations')
    if any(b.get('service_channel_map_binding_version',0) and (b.get('service_channel_live_map_version')!=1 or b.get('service_channel_audit') is not True) for b in expected.values()):
        raise ValueError('map binding requires declared live map evidence and actual service channel')
    if any(b.get('service_channel_live_map_version',0) and b.get('service_channel_audit') is not True for b in expected.values()):
        raise ValueError('live map evidence requires the actual service channel')
    for key in COORDINATOR_REVISIONS:
        values=[b.get(key,0) for b in expected.values()]
        if any(type(v) is not int or v not in ((0,1,2) if key in ('pcm_cold_control_version','pcm_pending_start_rx_version') else (0,1)) for v in values) or len(set(values))!=1:
            raise ValueError('matching typed coordinator START revisions required')
        if values[0] and not all(b.get('pcm_session_audit') is True for b in expected.values()):
            raise ValueError('coordinator START requires public PCM session')
    if any(b.get('pcm_start_budget_version',0) and (b.get('pcm_timed_restart_version')!=1 or
            b.get('pcm_start_commit_version')!=1) for b in expected.values()):
        raise ValueError('START budget requires explicit timed restart and verified commit revision')
    if any(b.get('pcm_auth_budget_version',0) and not (b.get('pcm_secure_experiment') is True) for b in expected.values()):
        raise ValueError('AUTH budget requires the real secure PCM path')
    if any(b.get('pcm_core_scan_version',0) and not (b.get('pcm_secure_experiment') is True and
        b.get('pcm_rx_task_dispatch_version')==1 and b.get('pcm_host_history_version')==1) for b in expected.values()):
        raise ValueError('core scan comparison requires secure task RX and Host history')
    held=list(expected.values())
    if not any(b.get('pcm_start_hold_version',0) for b in held) and any(b.get('pcm_start_hold_node') is not None or b.get('pcm_start_hold_us',0)!=0 or b.get('pcm_start_hold_effective_us',0)!=0 for b in held):
        raise ValueError('hold settings require explicit revision')
    if any(b.get('pcm_start_hold_version',0) for b in held):
        node=held[0].get('pcm_start_hold_node');duration=held[0].get('pcm_start_hold_us')
        if type(node) is not int or node not in (1,2) or type(duration) is not int or not 1<=duration<=50000:
            raise ValueError('explicit bounded START hold node/duration required')
        for b in held:
            own=b.get('control_node',b.get('node'))
            if (b.get('pcm_pending_start_rx_version')!=2 or b.get('pcm_start_hold_node')!=node or
                b.get('pcm_start_hold_us')!=duration or type(b.get('pcm_start_hold_us')) is not int or
                type(own) is not int or own not in (1,2) or
                type(b.get('pcm_start_hold_effective_us')) is not int or
                b['pcm_start_hold_effective_us']!=(duration if own==node else 0)):
                raise ValueError('matching hold fixture and exact effective application node required')
    if any(b.get('pcm_pending_start_rx_version',0) and (b.get('pcm_cold_control_version')!=2 or
            b.get('pcm_timed_restart_version')!=1 or b.get('pcm_due_priority_version')!=1 or
            b.get('pcm_channel_due_version')!=1 or b.get('pcm_due_service_stage')!='entry') for b in expected.values()):
        raise ValueError('pending START RX requires explicit cold2/timed/guarded entry-channel revisions')
    if any(b.get('pcm_cold_control_version',0) and (b.get('pcm_timed_restart_version')!=1 or
            b.get('pcm_start_budget_version')!=1) for b in expected.values()):
        raise ValueError('cold control requires explicit timed restart and START budget observations')
    if any(type(v) is not int or v not in (0,1) for v in timed_restart) or len(set(timed_restart))!=1:
        raise ValueError('matching typed timed-restart revisions required')
    if timed_restart[0] and not all(b.get('pcm_restart_experiment') is True and
        b.get('pcm_secure_experiment') is True and b.get('pcm_service_timing_experiment') is True and
        b.get('pcm_source_budget_experiment') is True and b.get('pcm_source_jobs_audit') is True and
        b.get('pcm_receive_budget_version')==1 and b.get('pcm_late_complete_version')==1 and
        b.get('pcm_cycle_time_version')==2 and b.get('pcm_duration_explicit') is True and
        b.get('pcm_delivery_semantics_version')==1 for b in expected.values()):
        raise ValueError('timed restart requires explicit secure timing/late/source and cycle observations')
    delivery=[b.get('pcm_delivery_semantics_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in delivery) or len(set(delivery))!=1:
        raise ValueError('matching typed periodic delivery semantics revision required')
    if delivery[0] and not all(b.get('pcm_service_timing_experiment') is True for b in expected.values()):
        raise ValueError('periodic delivery metadata requires explicit service timing')
    tx_reason=[b.get('pcm_tx_rejection_semantics_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in tx_reason) or len(set(tx_reason))!=1 or
        tx_reason[0] and not all(b.get('pcm_service_timing_experiment') is True for b in expected.values())):
        raise ValueError('matching typed TX rejection semantics require explicit service timing')
    capture=[b.get('pcm_clock_failure_capture_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1,2,3) for v in capture) or len(set(capture))!=1 or
        capture[0] and tx_reason[0]!=1):
        raise ValueError('matching typed clock failure captures require TX rejection semantics1')
    clock_policy=[b.get('pcm_clock_deadline_policy_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1,2) for v in clock_policy) or len(set(clock_policy))!=1 or
        (clock_policy[0],capture[0]) not in ((0,0),(0,1),(1,2),(2,3))):
        raise ValueError('clock policy/capture pair requires0/legacy,1/2 or2/3')
    controller=[b.get('pcm_controller_clock_capture_version',0) for b in expected.values()]
    provider=[b.get('pcm_controller_clock_provider_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1,2) for v in controller) or len(set(controller))!=1 or
        controller[0] and (clock_policy[0] or not all(b.get('pcm_service_timing_experiment') is True for b in expected.values()))):
        raise ValueError('matching typed Controller clock observations require service timing and exclude continuation')
    if (any(type(v) is not int or v not in (0,1) for v in provider) or len(set(provider))!=1 or
        (controller[0],provider[0]) not in ((0,0),(1,0),(2,1)) or provider[0] and tx_reason[0]!=1):
        raise ValueError('Controller capture/provider revisions require0/0,1/0 or2/1')
    receive=[b.get('pcm_receive_budget_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in receive) or len(set(receive))!=1:
        raise ValueError('matching explicit receive budget revisions required')
    if receive[0] and (delivery[0]!=1 or any(b.get('pcm_playout_tracking_experiment') is not False for b in expected.values())):
        raise ValueError('receive budget requires delivery metadata and excludes arrival tracking')
    late=[b.get('pcm_late_complete_version',0) for b in expected.values()]
    response=[b.get('pcm_late_response_us',0) for b in expected.values()]
    error=[b.get('pcm_late_clock_error_us',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in late) or len(set(late))!=1 or
        any(type(v) is not int for v in response+error) or len(set(response))!=1 or len(set(error))!=1):
        raise ValueError('matching typed late-complete policy and budgets required')
    if late[0]:
        if not (receive[0]==1 and 1<=response[0]<=100000 and 0<=error[0]<=100000 and
                all(b.get('pcm_secure_experiment') is True and b.get('pcm_rx_task_dispatch_version')==1 and
                    b.get('pcm_r1_failures_audit') is True for b in expected.values())):
            raise ValueError('late-complete requires secure receive-budget/task/R1 and bounded explicit budgets')
    elif response[0] or error[0]:raise ValueError('late budgets present without enabled policy')
    history=[b.get('pcm_host_history_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in history) or len(set(history))!=1 or
        history[0] and not all(b.get('pcm_host_stage_version',0) in (1,2) and b.get('pcm_r1_failures_audit') is True and
            b.get('pcm_source_jobs_audit') is True and b.get('pcm_post_phase_version')==1 for b in expected.values())):
        raise ValueError('matching typed Host history requires Host/source/R1/post-phase owners')
    rx_status=[b.get('pcm_rx_status_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in rx_status) or len(set(rx_status))!=1 or
        rx_status[0] and not all(b.get('pcm_session_audit') is True for b in expected.values())):
        raise ValueError('matching typed RX status evidence version required')
    tx_flush=[b.get('pcm_tx_flush_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in tx_flush) or len(set(tx_flush))!=1 or
        tx_flush[0] and not all(b.get('pcm_secure_experiment') is True and b.get('pcm_source_jobs_audit') is True and
            b.get('pcm_post_phase_version')==1 and b.get('pcm_source_budget_experiment') is True and
            b.get('pcm_rx_task_dispatch_version')==1 for b in expected.values())):
        raise ValueError('matching typed TX-only flush requires secure source/post-phase/task-RX owners')
    retirement=[b.get('pcm_late_retirement_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1,2) for v in retirement) or len(set(retirement))!=1 or
        retirement[0] and late[0]!=1):
        raise ValueError('matching typed late retirement requires the enabled paired late policy')
    distribution=[b.get('pcm_delivery_distribution_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in distribution) or len(set(distribution))!=1 or
        distribution[0] and receive[0]!=1):
        raise ValueError('matching typed delivery distribution revisions require receive budget')
    if (len(parameters)!=2 or any(type(v) is not int or v not in (0,1) for v in parameters) or parameters[0]!=parameters[1] or
        parameters[0] and not all(b.get('service_channel_audit') is True for b in expected.values())):
        raise ValueError('matching explicit IOB parameter owner requires service channels')
    runtime_parameters=[b.get('iob_parameter_runtime_owner_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in runtime_parameters) or len(set(runtime_parameters))!=1 or
        runtime_parameters[0] and parameters[0]!=1):
        raise ValueError('matching typed runtime IOB owners require label exchange')
    runtime_exercise=[b.get('iob_parameter_runtime_exercise_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in runtime_exercise) or len(set(runtime_exercise))!=1 or
        runtime_exercise[0] and (runtime_parameters[0]!=1 or not all(b.get('pcm_session_audit') is True for b in expected.values()))):
        raise ValueError('matching typed runtime label exercise requires owner and PCM session')
    parameter_trace=[b.get('iob_parameter_trace_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in parameter_trace) or len(set(parameter_trace))!=1 or
        parameter_trace[0] and (parameters[0]!=1 or not (empty_update[0] or media_update[0]) and not all(type(b.get('pcm_cold_control_version')) is int and
            b['pcm_cold_control_version'] in (1,2) for b in expected.values()))):
        raise ValueError('matching typed retired parameter trace requires label owner and cold reports')
    retired_render=[b.get('pcm_retired_render_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in retired_render) or len(set(retired_render))!=1 or
        retired_render[0] and parameter_trace[0]!=1):
        raise ValueError('matching typed retired render policy requires copied retired trace')
    cache=[receive_cache_policy(b) for b in expected.values()]
    if len(cache)!=2 or cache[0]!=cache[1]:
        raise ValueError('matching explicit receive-cache profile requires timed budget and retired rendering')
    parameter_timing=[b.get('iob_parameter_timing_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in parameter_timing) or len(set(parameter_timing))!=1 or
        parameter_timing[0] and (runtime_exercise[0]!=1 or not all(type(b.get('pcm_cold_control_version')) is int and
            b['pcm_cold_control_version'] in (1,2) for b in expected.values()))):
        raise ValueError('matching typed parameter timing requires runtime exercise and cold reports')
    phase=[diagnostic_phase_policy(b) for b in expected.values()]
    if len(phase)!=2 or phase[0]!=phase[1]:raise ValueError('matching diagnostic phase policies required')
    zeros=[zero_trace_policy(b) for b in expected.values()]
    if len(zeros)!=2 or zeros[0]!=zeros[1]:raise ValueError('matching zero trace observation policies required')
    entry=[rx_entry_policy(b) for b in expected.values()]
    if len(entry)!=2 or entry[0]!=entry[1]:raise ValueError('matching RX entry execution policies required')
    chain=[rx_admission_policy(b) for b in expected.values()]
    if len(chain)!=2 or chain[0]!=chain[1]:raise ValueError('matching RX admission trace policies required')
    guard=[b.get('pcm_due_guard_trace_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in guard) or len(set(guard))!=1 or
        guard[0] and not all(b.get('pcm_host_stage_version') in (1,2) and b.get('pcm_r1_failures_audit') is True and
            b.get('pcm_due_priority_version')==1 for b in expected.values())):
        raise ValueError('matching typed due guard trace requires R1/Host stages/held-RX')
    profile=paired(expected)
    security=[b.get('pcm_secure_experiment',False) for b in expected.values()]
    diagnostic=[b.get('pcm_rx_identity_diag_version',1) for b in expected.values()]
    if any(type(v) is not int or v not in (1,2) for v in diagnostic) or diagnostic[0]!=diagnostic[1] or diagnostic[0]==2 and not periodic_body:
        raise ValueError('matching RX diagnostic2 requires explicit periodic BODY')
    identity_cache=[b.get('pcm_crypto_identity_cache_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in identity_cache) or identity_cache[0]!=identity_cache[1] or
        identity_cache[0] and not all(v is True for v in security)):
        raise ValueError('matching typed crypto identity cache requires explicit secure PCM')
    gpio=[b.get('pcm_gpio_trace_experiment',False) for b in expected.values()]
    if any(type(v) is not bool for v in gpio) or gpio[0]!=gpio[1]:
        raise ValueError('matching explicit GPIO trace fixtures required')
    if gpio[0] and (profile[2] or peer_reset or any(b.get('pcm_duration_ms')!=3000 for b in expected.values()) or any(b.get(k) for b in expected.values()
            for k in ('pcm_recovery_experiment','pcm_restart_experiment','pcm_reconfigure_experiment',
                      'pcm_period_switch_experiment','pcm_stop_test_node','pcm_media_loss_node',
                      'pcm_fail_acquisition','hci_fragment_probe')) or any(b.get('pcm_wrong_key_role') is not None for b in expected.values())):
        raise ValueError('GPIO trace requires single3s baseline without fault/reuse fixtures')
    retained=[b.get('pcm_retained_restart_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in retained) or retained[0]!=retained[1] or
        retained[0] and not all(selected(b)==(10000,320,False) and b.get('pcm_secure_experiment') is True and b.get('pcm_restart_experiment') is True and
            b.get('parent_fresh_pair_experiment') is True and b.get('pcm_secure_rebind_version')==1 and
            (periodic_body or b.get('pcm_duration_ms')==1000) and b.get('pcm_cycle_time_version')==2 and
            (not b.get('pcm_service_timing_experiment') or body_restart_policy(b)==1) and
            not any(b.get(k) for k in ('pcm_recovery_experiment',
                'pcm_reconfigure_experiment','pcm_1440_session_experiment')) and
            (not b.get('pcm_psk4m_experiment') or periodic_body and b.get('pcm_body_psk4m_version')==1)
            for b in expected.values())):
        raise ValueError('matching typed retained restart requires fresh secure baseline1s or explicit periodic BODY duration')
    fresh=[b.get('parent_fresh_pair_experiment',False) for b in expected.values()]
    rebind=[b.get('pcm_secure_rebind_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in rebind) or rebind[0]!=rebind[1] or
        rebind[0] and not all(security)):
        raise ValueError('matching typed retained secure rebind policies require encrypted PCM')
    if any(type(v) is not bool for v in fresh) or fresh[0]!=fresh[1] or (fresh[0] and not all(security)):
        raise ValueError('matching explicit secure fresh-pairing fixtures required')
    capture=[b.get('pcm_layout_capture_experiment',False) for b in expected.values()]
    envelope=[b.get('pcm_tx_envelope_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in envelope) or envelope[0]!=envelope[1] or
        envelope[0] and not all(capture)):
        raise ValueError('matching typed TX envelope revision requires paired layout captures')
    prefix_marker=[b.get('pcm_tx_prefix_marker_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in prefix_marker) or prefix_marker[0]!=prefix_marker[1] or
        prefix_marker[0] and (envelope!=[1,1] or fresh!=[True,True] or not all(security) or
            any(b.get('pcm_tx_unaligned_probe',False) for b in expected.values()))):
        raise ValueError('matching typed prefix marker requires paired fresh secure aligned envelopes')
    rx_envelope=[b.get('pcm_rx_envelope_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in rx_envelope) or rx_envelope[0]!=rx_envelope[1] or
        rx_envelope[0] and envelope!=[1,1]):
        raise ValueError('matching typed RX envelope revision requires paired TX envelopes')
    rx_identity=[b.get('pcm_rx_identity_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in rx_identity) or rx_identity[0]!=rx_identity[1] or
        rx_identity[0] and rx_envelope!=[1,1]):
        raise ValueError('matching typed raw RX identity revision requires paired RX envelopes')
    align=[b.get('pcm_tx_align4_experiment',False) for b in expected.values()]
    wrong=[b.get('pcm_wrong_key_role') for b in expected.values()]
    if any(v is not None and (type(v) is not int or v not in (0,1)) for v in wrong) or wrong[0]!=wrong[1] or (wrong[0] is not None and not all(align)):
        raise ValueError('matching explicit aligned wrong-key test roles required')
    if any(type(v) is not bool for v in align) or align[0]!=align[1] or (align[0] and not all(capture)):
        raise ValueError('matching explicit secure TX alignment captures required')
    if any(type(v) is not bool for v in capture) or capture[0]!=capture[1] or (capture[0] and not all(security)):
        raise ValueError('matching secure PCM layout capture experiments required')
    psk=[b.get('pcm_psk4m_experiment',False) for b in expected.values()]
    if any(type(v) is not bool for v in psk) or psk[0]!=psk[1] or (psk[0] and
            (profile[0]!=10000 or not all(security) or not (all(align) or periodic_body and
                all(b.get('pcm_body_psk4m_version')==1 and b.get('pcm_tx_storage_alignment')==4 for b in expected.values())))):
        raise ValueError('PSK4M requires matching explicit secure aligned10ms comparison builds')
    pools=[b.get('pcm_1440_pool_experiment',False) for b in expected.values()]
    capacities=[b.get('pcm_pool_capacity_bytes',640) for b in expected.values()]
    if (any(type(v) is not bool for v in pools) or pools[0]!=pools[1] or
        any(type(v) is not int or v!=(1440 if large else 640) for v,large in zip(capacities,pools)) or
        pools[0] and not all(psk)):
        raise ValueError('matching explicit storage ABI required;1440B pools need PSK4M comparison')
    sessions=[b.get('pcm_1440_session_experiment',False) for b in expected.values()]
    tx_window=[b.get('pcm_tx_counter_window_audit',False) for b in expected.values()]
    origin=[b.get('pcm_tx_origin_audit',False) for b in expected.values()]
    acceptance=[b.get('pcm_tx_acceptance_audit',False) for b in expected.values()]
    checked=[b.get('pcm_tx_checked_copy_experiment',False) for b in expected.values()]
    if (any(type(v) is not bool for v in checked) or checked[0]!=checked[1] or
        checked[0] and not (all(acceptance+sessions+align+security) or
            periodic_body and all(acceptance+security) and all(body_restart_policy(b)==1 for b in expected.values()))):
        raise ValueError('matching checked TX copies require secure aligned1440B native acceptance audits')
    service=[b.get('pcm_service_timing_experiment',False) for b in expected.values()]
    service_durations=[b.get('pcm_service_duration_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in ((0,1,2,3,4) if periodic_body else (0,1)) for v in service_durations) or
        service_durations[0]!=service_durations[1] or service_durations[0] and not all(v is True for v in service)):
        raise ValueError('matching typed service source-duration revisions require service timing')
    if all(v is True for v in service) and len({service_duration_ms(b) for b in expected.values()})!=1:
        raise ValueError('matching explicit service source durations required')
    wake=[b.get('pcm_wake_budget_audit',False) for b in expected.values()]
    if any(type(v) is not bool for v in wake) or wake[0]!=wake[1] or wake[0] and not all(service):
        raise ValueError('matching explicit wake/rejection diagnostics require conditional service timing')
    source_budget=[b.get('pcm_source_budget_experiment',False) for b in expected.values()]
    if any(type(v) is not bool for v in source_budget) or source_budget[0]!=source_budget[1] or source_budget[0] and not all(service+wake):
        raise ValueError('matching explicit source budget placement requires service/wake builds')
    budget=None
    if periodic_body:
        budgets=[body_timing_policy(b) for b in expected.values()]
        if budgets[0]!=budgets[1]:raise ValueError('matching explicit BODY timing inputs required')
        budget=budgets[0]['host_us'] if budgets[0]['version']==2 else None
    timing_policy=service_timing_policy(source_budget[0],body_periodic=periodic_body,body_host_us=budget)
    source_jobs=[b.get('pcm_source_jobs_audit',False) for b in expected.values()]
    if any(type(v) is not bool for v in source_jobs) or source_jobs[0]!=source_jobs[1] or source_jobs[0] and not all(source_budget+service+wake):
        raise ValueError('matching explicit source job observations require source/service/wake budgets')
    r1_failures=[b.get('pcm_r1_failures_audit',False) for b in expected.values()]
    if any(type(v) is not bool for v in r1_failures) or r1_failures[0]!=r1_failures[1] or r1_failures[0] and not all(source_jobs):
        raise ValueError('matching explicit R1 failure snapshots require actual Host job observation')
    host_stage=[b.get('pcm_host_stage_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1,2) for v in host_stage) or host_stage[0]!=host_stage[1] or host_stage[0] and not all(r1_failures):
        raise ValueError('matching typed Host stages require owned R1 snapshots')
    post_phase=[b.get('pcm_post_phase_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in post_phase) or post_phase[0]!=post_phase[1] or post_phase[0] and not all(r1_failures):
        raise ValueError('matching typed post-phase observations require owned R1/source jobs')
    relay=[b.get('pcm_relay_budget_audit',False) for b in expected.values()]
    if any(type(v) is not bool for v in relay) or relay[0]!=relay[1] or relay[0] and not all(r1_failures):
        raise ValueError('matching explicit relay budget observations require R1 failure snapshots')
    kernel=[b.get('pcm_kernel_context_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in kernel) or kernel[0]!=kernel[1] or kernel[0] and not all(relay):
        raise ValueError('matching explicit pinned kernel context requires relay audits')
    schedule=[b.get('pcm_schedule_trace_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in schedule) or schedule[0]!=schedule[1] or schedule[0] and not all(kernel):
        raise ValueError('matching explicit scheduler trace requires checked kernel builds')
    review=[b.get('radio_business_review_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1,2,3,4,5) for v in review) or review[0]!=review[1]:
        raise ValueError('matching explicit Host business review revisions required')
    if review[0]>=4 and not all(b.get('pcm_receive_budget_version')==1 and b.get('service_channel_audit') is True for b in expected.values()):
        raise ValueError('receive-origin business review requires receive-budget service owners')
    if review[0]==5:
        for b in expected.values():
            periodic_review_policy(b)
    due_service=[b.get('pcm_due_service_experiment',False) for b in expected.values()]
    if any(type(v) is not bool for v in due_service) or due_service[0]!=due_service[1] or due_service[0] and not all(relay):
        raise ValueError('matching explicit due service requires relay audit')
    due_stages=[due_service_stage(b) for b in expected.values()]
    if due_stages[0]!=due_stages[1]:raise ValueError('matching due service stages required')
    priority=[b.get('pcm_due_priority_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in priority) or priority[0]!=priority[1] or priority[0] and due_stages[0]!='entry':
        raise ValueError('matching explicit held RX priority requires entry due service')
    control=[b.get('pcm_control_due_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in control) or len(set(control))!=1 or
        (host_stage[0]==2)!=(control[0]==1) or control[0] and (priority[0]!=1 or not all(b.get('pcm_secure_experiment') is True for b in expected.values()))):
        raise ValueError('matching typed control checkpoints require guarded entry and Host stages2')
    response=[b.get('pcm_response_priority_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in response) or len(set(response))!=1 or
        response[0] and (control[0]!=1 or schedule[0]!=1)):
        raise ValueError('matching typed response priority requires control checkpoints and scheduler trace')
    after=[b.get('pcm_due_after_source_version',0) for b in expected.values()]
    channel_due=[b.get('pcm_channel_due_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in channel_due) or channel_due[0]!=channel_due[1] or
        channel_due[0] and (priority[0]!=1 or not all(b.get('pcm_controller_clock_provider_version',0)==1 for b in expected.values()))):
        raise ValueError('matching typed channel checkpoints require priority and native clock provider')
    rx_task=[b.get('pcm_rx_task_dispatch_version',0) for b in expected.values()]
    if (any(type(v) is not int or v not in (0,1) for v in rx_task) or rx_task[0]!=rx_task[1] or
        rx_task[0] and ((channel_due[0]!=1 and body_task[0]!=1) or receive[0]!=1)):
        raise ValueError('matching typed task RX dispatch requires channel checkpoints and receive budget')
    if any(type(v) is not int or v not in (0,1) for v in after) or after[0]!=after[1] or after[0] and priority[0]!=1:
        raise ValueError('matching explicit after-source service requires held RX priority')
    before=[b.get('pcm_due_before_source_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in before) or before[0]!=before[1] or before[0] and after[0]!=1:
        raise ValueError('matching explicit before-source service requires after-source owner')
    drain=[b.get('pcm_submit_drain_version',0) for b in expected.values()]
    if any(type(v) is not int or v not in (0,1) for v in drain) or drain[0]!=drain[1] or drain[0] and before[0]!=1:
        raise ValueError('matching typed submission wake drain requires before-source comparison')
    rx_notify=[b.get('pcm_rx_notification_audit',False) for b in expected.values()]
    if any(type(v) is not bool for v in rx_notify) or rx_notify[0]!=rx_notify[1]:
        raise ValueError('matching explicit RX notification revisions required')
    if due_stages[0]=='entry' and not all(rx_notify):raise ValueError('entry service requires owned RX notifications')
    if (any(type(v) is not bool for v in service) or service[0]!=service[1] or service[0] and
        (not periodic_body and (not all(checked) or any(event_margin(b)!='first1' for b in expected.values())) or
         any(not _same_policy(b.get('pcm_service_timing_policy'),timing_policy) for b in expected.values()))):
        raise ValueError('matching explicit checked1440B/first1/versioned-duration conditional service timing required')
    if (any(type(v) is not bool for v in acceptance) or acceptance[0]!=acceptance[1] or
        acceptance[0] and not all(origin)):
        raise ValueError('matching explicit native acceptance audits require actual source origins')
    credit=[b.get('pcm_source_credit_audit',False) for b in expected.values()]
    task_clock=[b.get('pcm_radio_task_clock_audit',False) for b in expected.values()]
    rx_identity=[b.get('pcm_rx_identity_audit',False) for b in expected.values()]
    rx_window=[b.get('pcm_rx_task_window_audit',False) for b in expected.values()]
    if (any(type(v) is not bool for v in rx_window) or rx_window[0]!=rx_window[1] or
        rx_window[0] and (not all(rx_identity) or not all(task_clock))):
        raise ValueError('matching RX task windows require RX identity and actual task clock audits')
    if (any(type(v) is not bool for v in rx_identity) or rx_identity[0]!=rx_identity[1] or
        rx_identity[0] and any(b.get('pcm_session_audit') is not True for b in expected.values())):
        raise ValueError('matching explicit RX counter/group observations require PCM sessions')
    if (any(type(v) is not bool for v in task_clock) or task_clock[0]!=task_clock[1] or
        task_clock[0] and any(b.get('pcm_session_audit') is not True for b in expected.values())):
        raise ValueError('matching explicit task/radio clock observations require PCM sessions')
    if (any(type(v) is not bool for v in credit) or credit[0]!=credit[1] or credit[0] and not all(origin)):
        raise ValueError('matching explicit credit collection requires observed source origins')
    if (any(type(v) is not bool for v in origin) or origin[0]!=origin[1] or
        origin[0] and any(b.get('pcm_session_audit') is not True for b in expected.values())):
        raise ValueError('matching explicit source completion-origin observations required')
    if (any(type(v) is not bool for v in tx_window) or tx_window[0]!=tx_window[1] or
        tx_window[0] and any(b.get('pcm_session_audit') is not True for b in expected.values())):
        raise ValueError('matching explicit PCM native TX counter-window observations required')
    timing=[b.get('pcm_native_radio_timing_observation',False) for b in expected.values()]
    if any(type(v) is not bool for v in timing) or timing[0]!=timing[1] or timing[0] and not all(sessions):
        raise ValueError('matching explicit1440B raw radio timing observations required')
    margins=[event_margin(b) for b in expected.values()]
    if margins[0]!=margins[1] or margins[0]!='none' and not all(sessions):
        raise ValueError('matching explicit1440B event-margin diagnostic builds required')
    flow=[b.get('pcm_native_rx_flow_observation',False) for b in expected.values()]
    if any(type(v) is not bool for v in flow) or flow[0]!=flow[1] or flow[0] and not all(sessions):
        raise ValueError('matching explicit1440B native RX observations required')
    events=[b.get('pcm_native_rx_event_observation',False) for b in expected.values()]
    if any(type(v) is not bool for v in events) or events[0]!=events[1] or events[0] and not all(flow):
        raise ValueError('matching explicit native RX event traces require1440B flow observation')
    checked_copy=[b.get('pcm_native_rx_checked_copy',False) for b in expected.values()]
    if (any(type(v) is not bool for v in checked_copy) or checked_copy[0]!=checked_copy[1] or
        checked_copy[0] and not (all(events) or all(b.get('pcm_rx_checked_copy_version')==1 and body_restart_policy(b)==1 for b in expected.values()))):
        raise ValueError('matching explicit native checked-copy candidates require1440B event traces')
    if (sessions[0]!=sessions[1] or sessions[0] and
        (not all(pools) or not all(psk) or not all(fresh) or any(gpio) or
         any(b.get('pcm_session_audit') is not True for b in expected.values()))):
        raise ValueError('1440B session requires matching explicit format/pool/PSK4M/fresh-pair builds')
    if any(type(v) is not bool for v in security) or security[0]!=security[1]:
        raise ValueError('matching explicit PCM security profiles required')
    if security[0] and (profile[2] or peer_reset or
        not (timed_restart[0] or retained[0]) and any(b.get('pcm_restart_experiment') for b in expected.values()) or any(b.get(k) for b in expected.values()
            for k in ('parent_auth_after_pcm_experiment','pcm_recovery_experiment',
                      'pcm_reconfigure_experiment','pcm_period_switch_experiment','pcm_stop_test_node',
                      'pcm_media_loss_node','pcm_fail_acquisition','hci_fragment_probe'))):
        raise ValueError('secure candidate requires a single10ms session or a versioned normal retained restart; fault/recovery reuse remains unsupported')
    reconfigure=[b.get('pcm_reconfigure_experiment',False) for b in expected.values()]
    if any(type(v) is not bool for v in reconfigure) or reconfigure[0]!=reconfigure[1]:
        raise ValueError('matching explicit reconfiguration modes required')
    switching=[b.get('pcm_period_switch_experiment',False) for b in expected.values()]
    if (any(type(v) is not bool for v in switching) or switching[0]!=switching[1] or
            switching[0] and not reconfigure[0]):
        raise ValueError('period switch requires matching explicit normal reconfiguration builds')
    if reconfigure[0]:
        incompatible=('pcm_restart_experiment','pcm_recovery_experiment','pcm_stop_test_node',
                      'pcm_media_loss_node','pcm_fail_acquisition','pcm_preinit_stop_probe','hci_fragment_probe')
        if (profile[2] or peer_reset or
                any(b.get('pcm_session_audit') is not True or b.get('initial_parent_interval_us',10000)!=10000
                    or any(b.get(k) for k in incompatible) for b in expected.values())):
            raise ValueError('normal reconfiguration requires two baseline10ms PCM builds without fault fixtures')
    if profile[2]:
        fixtures=('pcm_restart_experiment','pcm_stop_test_node','pcm_media_loss_node',
                  'pcm_fail_acquisition','pcm_preinit_stop_probe','hci_fragment_probe')
        if any(b.get(k) for b in expected.values() for k in fixtures):
            raise ValueError('20ms supports normal sessions or peer reset only; other fixtures remain10ms')
        if peer_reset and any(b.get(k) is not True for b in expected.values()
                for k in ('pcm_session_audit','pcm_recovery_experiment')):
            raise ValueError('20ms peer reset requires two explicit public PCM recovery builds')
    return profile


def capture_budget_ms(expected):
    """Two-cycle fixture durations are per stream; no device access here."""
    campaign_profile(expected)
    boards=list(expected.values())
    explicit=[b.get('pcm_duration_explicit',False) for b in boards]
    reconfigure=boards[0].get('pcm_reconfigure_experiment',False)
    if not any(explicit) and not reconfigure:return 0 # preserve legacy capture policy
    durations=[b.get('pcm_duration_ms') for b in boards]
    if (any(type(v) is not bool for v in explicit) or explicit[0]!=explicit[1] or
            any(type(v) is not int or v<1000 or v>86400000 or v%10 for v in durations) or
            durations[0]!=durations[1]):
        raise ValueError('per-stream duration and explicit policy must match on both boards')
    switching=boards[0].get('pcm_period_switch_experiment',False)
    if switching and durations[0]%20:raise ValueError('period-switch duration must be divisible by20ms')
    return durations[0]*(3 if switching else 2 if reconfigure or boards[0].get('pcm_timed_restart_version')==1 or
        boards[0].get('pcm_retained_restart_version')==1 else 1)+15000


def expected_wire(instant,period_us=10000,*,psk4m=False,logical_id=0x123456,pcm1440=False,wide_event=False,margin_mode=None,service_timing=False):
    """Independent T/XS10002 ESTABLISH packing for the selected service rows.
    This is negotiated-wire evidence, not an installed-register observation.
    """
    if type(pcm1440) is not bool or pcm1440 and (not psk4m or period_us!=10000):
        raise ValueError('1440B wire requires explicit10ms PSK4M selection')
    selection={'pcm_1440_wide_event_experiment':wide_event}
    if margin_mode is not None:selection['pcm_1440_event_margin']=margin_mode
    margin=event_margin(selection)
    if type(service_timing) is not bool or service_timing and (not pcm1440 or not psk4m or margin!='first1'):
        raise ValueError('service timing wire requires explicit1440B PSK4M first1')
    if margin!='none' and not pcm1440:raise ValueError('event margin is an explicit1440B diagnostic only')
    n=1440 if pcm1440 else dimensions(period_us);offset=23 if period_us==10000 else 44
    if type(instant) is not int or not 0<=instant<2**30:raise ValueError('invalid instant')
    if type(psk4m) is not bool or type(logical_id) is not int or not 0<logical_id<=0xffffff:
        raise ValueError('explicit radio selection and24bit PID required')
    if psk4m and period_us!=10000:raise ValueError('PSK4M comparison only10ms')
    if psk4m:offset=13 if pcm1440 else 4
    first=second=offset
    if pcm1440:_,first,second=EVENT_PROFILES[margin]
    frame,bandwidth,pilot=(1,2,2) if psk4m else (0,0,3)
    fields=[(1,8),(1,8),(instant,32),(period_us//125,16),(first+second,16),(125,16),(125,16),(1,8),
        (8000 if service_timing else 0,24),(6000 if service_timing else 0,24),(4,3),(0,2),(1,1),(0,1),(0,1),
        (logical_id,24),(logical_id,24),(frame,4),(frame,4),(bandwidth,2),(bandwidth,2),(pilot,2),(pilot,2),
        (n,12),(n,12),(period_us,20),(period_us,20),(n+7,11),(n+7,11),
        (first,9),(second,9),(1,4),(1,4),(0x555555,32),(0x555555,32),
        (1,8),(1,8),(0,1),(0,1),(26,6),(7,3),(0,5)]
    value=shift=0
    for field,width in fields:
        if not 0<=field<2**width:raise ValueError('wire field overflow')
        value|=field<<shift;shift+=width
    assert shift==448
    return value.to_bytes(56,'little')


def wire_matches(hex_wire,period_us):
    try:
        wire=bytes.fromhex(hex_wire)
        return len(wire)==56 and wire==expected_wire(int.from_bytes(wire[2:6],'little'),period_us)
    except (ValueError,TypeError):return False
