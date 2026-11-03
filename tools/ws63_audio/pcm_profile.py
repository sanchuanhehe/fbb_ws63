"""Explicit build-selected PCM observation dimensions, never inferred from UART."""

def dimensions(period_us=10000):
    if type(period_us) is not int or period_us not in (10000,20000):
        raise ValueError('only explicit10ms/20ms PCM observation profiles exist')
    return period_us*32//1000


def selected(expected):
    keys=('pcm_period_us','pcm_sdu_bytes','pcm_20ms_experiment')
    if not any(k in expected for k in keys):return 10000,320,False
    if not all(k in expected for k in keys):raise ValueError('incomplete PCM build profile')
    p,n,x=(expected[k] for k in keys)
    if type(n) is not int or type(x) is not bool or n!=dimensions(p) or x!=(p==20000):
        raise ValueError('PCM build size/period/experimental flag mismatch')
    return p,n,x


def source_lead(expected):
    """Local preparation experiment pinned by build metadata, never UART inference."""
    period,_,experimental=selected(expected)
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


def campaign_profile(expected,peer_reset=False):
    """Shared capture/offline boundary; other20ms fault fixtures are unadapted."""
    profile=paired(expected)
    security=[b.get('pcm_secure_experiment',False) for b in expected.values()]
    gpio=[b.get('pcm_gpio_trace_experiment',False) for b in expected.values()]
    if any(type(v) is not bool for v in gpio) or gpio[0]!=gpio[1]:
        raise ValueError('matching explicit GPIO trace fixtures required')
    if gpio[0] and (profile[2] or peer_reset or any(b.get('pcm_duration_ms')!=3000 for b in expected.values()) or any(b.get(k) for b in expected.values()
            for k in ('pcm_recovery_experiment','pcm_restart_experiment','pcm_reconfigure_experiment',
                      'pcm_period_switch_experiment','pcm_stop_test_node','pcm_media_loss_node',
                      'pcm_fail_acquisition','hci_fragment_probe')) or any(b.get('pcm_wrong_key_role') is not None for b in expected.values())):
        raise ValueError('GPIO trace requires single3s baseline without fault/reuse fixtures')
    fresh=[b.get('parent_fresh_pair_experiment',False) for b in expected.values()]
    if any(type(v) is not bool for v in fresh) or fresh[0]!=fresh[1] or (fresh[0] and not all(security)):
        raise ValueError('matching explicit secure fresh-pairing fixtures required')
    capture=[b.get('pcm_layout_capture_experiment',False) for b in expected.values()]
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
            (profile[0]!=10000 or not all(security) or not all(align))):
        raise ValueError('PSK4M requires matching explicit secure aligned10ms comparison builds')
    pools=[b.get('pcm_1440_pool_experiment',False) for b in expected.values()]
    capacities=[b.get('pcm_pool_capacity_bytes',640) for b in expected.values()]
    if (any(type(v) is not bool for v in pools) or pools[0]!=pools[1] or
        any(type(v) is not int or v!=(1440 if large else 640) for v,large in zip(capacities,pools)) or
        pools[0] and not all(psk)):
        raise ValueError('matching explicit storage ABI required;1440B pools need PSK4M comparison')
    if any(type(v) is not bool for v in security) or security[0]!=security[1]:
        raise ValueError('matching explicit PCM security profiles required')
    if security[0] and (profile[2] or peer_reset or any(b.get(k) for b in expected.values()
            for k in ('parent_auth_after_pcm_experiment','pcm_recovery_experiment','pcm_restart_experiment',
                      'pcm_reconfigure_experiment','pcm_period_switch_experiment','pcm_stop_test_node',
                      'pcm_media_loss_node','pcm_fail_acquisition','hci_fragment_probe'))):
        raise ValueError('secure candidate supports one10ms session without unimplemented fault/reuse modes')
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
    return durations[0]*(3 if switching else 2 if reconfigure else 1)+15000


def expected_wire(instant,period_us=10000,*,psk4m=False,logical_id=0x123456):
    """Independent T/XS10002 ESTABLISH packing for the selected service rows.
    This is negotiated-wire evidence, not an installed-register observation.
    """
    n=dimensions(period_us);offset=23 if period_us==10000 else 44
    if type(instant) is not int or not 0<=instant<2**30:raise ValueError('invalid instant')
    if type(psk4m) is not bool or type(logical_id) is not int or not 0<logical_id<=0xffffff:
        raise ValueError('explicit radio selection and24bit PID required')
    if psk4m and period_us!=10000:raise ValueError('PSK4M comparison only10ms')
    if psk4m:offset=4
    frame,bandwidth,pilot=(1,2,2) if psk4m else (0,0,3)
    fields=[(1,8),(1,8),(instant,32),(period_us//125,16),(offset*2,16),(125,16),(125,16),(1,8),
        (0,24),(0,24),(4,3),(0,2),(1,1),(0,1),(0,1),
        (logical_id,24),(logical_id,24),(frame,4),(frame,4),(bandwidth,2),(bandwidth,2),(pilot,2),(pilot,2),
        (n,12),(n,12),(period_us,20),(period_us,20),(n+7,11),(n+7,11),
        (offset,9),(offset,9),(1,4),(1,4),(0x555555,32),(0x555555,32),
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
