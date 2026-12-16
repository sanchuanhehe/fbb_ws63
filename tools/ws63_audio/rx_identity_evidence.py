"""Offline owned RX counter/group witnesses, not a clock or delivery proof."""
import re
from secure_pcm_evidence import _row


FIELDS = {
    'RX_IDENTITY': 'slot generation source_generation epoch base counter group sdu ordinal position fragment group_start delivery delivery_fine native_event sed_group control bytes irq',
    'RX_IDENTITY_TIME': 'slot generation epoch result raw raw_fine local local_fine remote remote_fine reference phase_us irq',
    'RX_IDENTITY_PROFILE': 'slot generation epoch first instant group_ticks period_us sdu_bytes pdu_bytes new_packets flush anchor_us reference_us irq',
}


def conditional_task_window(c,r,target,fine=0):
    """Independent offset-only projection from raw capture/reference fields.

    Shared by RX and collection auditors; validates nominal association/fresh
    brackets only. It cannot manufacture a physical clock-error bound.
    """
    cv=('before_us','after_us','local_tick','remote','remote_fine')
    rv=('sequence','event','remote','local','fine','interval','observed_us','role')
    if (any(type(c.get(k)) is not int for k in cv) or any(type(r.get(k)) is not int for k in rv) or
        type(target) is not int or type(fine) is not int or not 0<=target<2**30 or not 0<=fine<125 or
        not 0<c['before_us']<=c['after_us']<2**64 or c['after_us']-c['before_us']>1000 or
        not 0<r['observed_us']<=c['before_us'] or c['after_us']-r['observed_us']>100000 or
        not 0<r['sequence']<2**32 or not 0<=r['event']<65536 or not 0<r['interval']<65536 or r['role'] not in (0,1) or
        any(not 0<=v<2**30 for v in (c['local_tick'],c['remote'],r['remote'],r['local'])) or
        not 0<=c['remote_fine']<125 or not 0<=r['fine']<125 or
        r['role']==0 and (r['remote']!=r['local'] or r['fine']!=0)):
        raise ValueError('fresh coherent nominal clock capture required')
    d=(c['local_tick']-r['local'])%2**30
    if d>=2**29:d-=2**30
    displacement=d*125-r['fine']
    remote=(r['remote']*125+displacement)%(2**30*125)
    if abs(displacement)>1000000 or c['remote']*125+c['remote_fine']!=remote:
        raise ValueError('capture projection mismatch')
    d=(target-c['remote'])%2**30
    if d>=2**29:d-=2**30
    delta=d*125+fine-c['remote_fine'];low=c['before_us']+delta-126;high=c['after_us']+delta+1
    if abs(delta)>1000000 or not 0<=low<=high<2**64:raise ValueError('target outside nominal projection horizon')
    return dict(earliest_us=low,latest_us=high,delta_us=delta)


def diagnostic_observation(data,generation,version=1):
    """Diagnostic work accounting, never a clock accuracy or PCM verdict."""
    if type(version) is not int or version not in (1,2) or type(generation) is not int or not 0<generation<2**32:
        raise ValueError('typed diagnostic revision1/2 and parent required')
    scope=_row(data,'RX_IDENTITY_SCOPE','generation seen derived invalid mapped clock_errors event_match sed_match phase_in_group samples capacity saturated origin irq','PCM')
    row=_row(data,'RX_IDENTITY_DIAG','version parent attempted omitted projections projection_failures capacity irq','PCM')
    checks=dict(owned_scope=bool(scope and scope['generation']==generation and scope['capacity']==4 and
        scope['saturated']==scope['irq']==scope['origin']==0 and all(type(v) is int and 0<=v<2**32 for v in scope.values()) and
        scope['seen']==scope['derived']+scope['invalid'] and scope['samples']==min(4,scope['derived'])),accounting=False)
    if checks['owned_scope']:
        if version==1:
            checks['accounting']=row is None and b'[AUDIOPCM] RX_IDENTITY_DIAG' not in data and scope['mapped']+scope['clock_errors']==scope['derived']
        else:
            checks['accounting']=bool(row and set(row)==set('version parent attempted omitted projections projection_failures capacity irq scope'.split()) and
                row['scope']=='parent-lifetime-diagnostic-prefix-formal-projection-per-frame' and
                all(type(v) is int and 0<=v<2**32 for k,v in row.items() if k!='scope') and
                row['version']==2 and row['parent']==generation and row['irq']==0 and row['capacity']==4 and
                row['attempted']==scope['samples'] and row['attempted']+row['omitted']==scope['derived'] and
                scope['mapped']+scope['clock_errors']==row['attempted'] and
                row['projections']==scope['derived'] and row['projection_failures']<=row['projections'])
    return dict(version=version,checks=checks,record=row,identity_scope=scope,
        observation_pass=all(checks.values()),full_acceptance=False,physical_clock_bound_verified=False)


def rx_identity_observation(data, generation, epoch, role, wire,*,diagnostic_version=1):
    """ONE normal OPEN and stream. Wider periodic models are not admission.

    Independently decode the actual accepted IND, never synthesize it from the
    printed RX profile. SED76 is retained as unknown; it is not a proof gate.
    An event/phase mismatch is reported separately from record integrity and
    formal PCM delivery, and must not be fitted to the first received payload.
    """
    if (any(type(v) is not int or not 0 < v < 2**32 for v in (generation, epoch)) or
        type(role) is not int or role not in (0, 1) or type(wire) is not bytes or len(wire) != 56):
        raise ValueError('explicit owned normal OPEN, role and accepted 56B IND required')
    bits = int.from_bytes(wire, 'little')
    def field(offset, size):
        return (bits >> offset) & ((1 << size) - 1)
    profile = dict(first=role, instant=field(16, 32), group_ticks=field(48, 16),
        period_us=field(264 if role else 284, 20),
        sdu_bytes=field(240 if role else 252, 12), pdu_bytes=field(304 if role else 315, 11),
        new_packets=field(344 if role else 348, 4), flush=field(416 if role else 424, 8),
        anchor_us=field(120, 24), reference_us=field(144, 24))
    group_us = profile['group_ticks'] * 125
    period, sdu, pdu = (profile[k] for k in ('period_us', 'sdu_bytes', 'pdu_bytes'))
    n = group_us // period if period else 0
    fragments = (sdu+pdu-1)//pdu if pdu else 0
    supported = (profile['instant'] < 2**30 and group_us > 0 and period > 0 and
        group_us % period == 0 and n == fragments == profile['new_packets'] == profile['flush'] == 1 and
        sdu > 0 and pdu > 0)
    scope = _row(data, 'RX_IDENTITY_SCOPE', 'generation seen derived invalid mapped clock_errors event_match sed_match phase_in_group samples capacity saturated origin irq', 'PCM')
    diagnostic=diagnostic_observation(data,generation,diagnostic_version)
    trace = _row(data, 'TRACE', 'generation', 'PCM')
    checks = dict(single_owned_scope=bool(scope and trace and scope['generation'] == generation and
        0 < trace['generation'] < 2**32 and scope['origin'] == scope['irq'] == scope['saturated'] == 0),
        bounded_accounting=False, four_unique_records=True, owned_samples=False,
        accepted_profile=False, exact_counter_identity=False, exact_radio_arithmetic=False,
        normalized_local_time=False, mapped_time=False, supported_native_layout=supported)
    records = {}
    for tag, names in FIELDS.items():
        raw = re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' ([^\r\n]+)\r?$', data, re.M)
        parsed = [_row(b'[AUDIOPCM] '+tag.encode()+b' '+line+b'\n', tag, names, 'PCM') for line in raw]
        checks['four_unique_records'] &= (len(raw) == data.count(b'[AUDIOPCM] '+tag.encode()+b' ') == 4 and
            all(r is not None for r in parsed) and [r['slot'] for r in parsed] == list(range(4)))
        records[tag] = parsed
    if scope:
        checks['bounded_accounting'] = (all(0 <= scope[k] < 2**32 for k in
            'seen derived invalid mapped clock_errors event_match sed_match phase_in_group'.split()) and
            scope['seen'] == scope['derived']+scope['invalid'] and scope['derived'] >= 4 and
            diagnostic['observation_pass'] and
            0 <= scope['event_match'] <= scope['derived'] and 0 <= scope['sed_match'] <= scope['derived'] and
            0 <= scope['phase_in_group'] <= scope['mapped'] and scope['samples'] == scope['capacity'] == 4)
    witnesses = []
    if checks['four_unique_records'] and supported:
        owned = accepted = counters = arithmetic = normalized = mapped = True
        for r, t, p in zip(*(records[tag] for tag in FIELDS)):
            owned &= (all(x['generation'] == generation and x['epoch'] == epoch and x['irq'] == 0 for x in (r,t,p)) and
                bool(trace and r['source_generation'] == trace['generation']))
            accepted &= all(p[k] == v for k,v in profile.items())
            base, ordinal = r['base'], (r['control'] >> 3) & 31
            bn = profile['new_packets']
            group = base//bn
            position, fragment = ordinal//fragments, ordinal % fragments
            counters &= (0 <= base < 2**39 and base % bn == 0 and base+bn <= 2**39 and
                0 <= r['control'] < 65536 and 0 <= ordinal < bn and r['ordinal'] == ordinal and
                r['counter'] == base+ordinal and r['group'] == group and
                r['position'] == position and r['fragment'] == fragment and r['sdu'] == group*n+position and
                0 < r['bytes'] <= pdu and 0 <= r['native_event'] < 65536 and 0 <= r['sed_group'] < 65536)
            start = (profile['instant']+group*profile['group_ticks']) % 2**30
            delivery = (start*125+profile['anchor_us']+(profile['flush']-1)*group_us+position*period) % (2**30*125)
            arithmetic &= (r['group_start'] == start and
                r['delivery'] == delivery//125 and r['delivery_fine'] == delivery % 125)
            raw_ok = 0 <= t['raw'] < 2**30 and 0 <= t['raw_fine'] <= 125
            local = (t['raw']*125+t['raw_fine']) % (2**30*125)
            normalized &= raw_ok and t['local'] == local//125 and t['local_fine'] == local % 125
            ticks = (t['remote']-start) % 2**30
            if ticks >= 2**29:
                ticks -= 2**30
            phase = ticks*125+t['remote_fine']
            mapped &= (t['result'] == 0 and 0 < t['reference'] < 2**32 and
                0 <= t['remote'] < 2**30 and 0 <= t['remote_fine'] < 125 and t['phase_us'] == phase)
            witnesses.append(dict(counter=r['counter'],group=r['group'],native_event=r['native_event'],
                sed76_unknown=r['sed_group'],phase_us=phase,reference=t['reference'],
                event_matches=r['native_event'] == group % 65536, phase_in_group=0 <= phase < group_us))
        checks.update(owned_samples=owned, accepted_profile=accepted, exact_counter_identity=counters,
            exact_radio_arithmetic=arithmetic, normalized_local_time=normalized, mapped_time=mapped)
    integrity = all(checks.values())
    origin = bool(integrity and scope['invalid'] == scope['clock_errors'] == 0 and
        scope['event_match'] == scope['derived'] and scope['phase_in_group'] == scope['mapped'] and
        all(w['event_matches'] and w['phase_in_group'] for w in witnesses))
    return dict(scope='one normal BN1/FT1 RX lifetime, bounded task metadata; NOT multi-SDU/flush, calibrated clock error, scheduled A/R delivery, every payload or M0-M5 acceptance',
        observation_pass=origin, integrity_pass=integrity, zero_origin_observation_supported=origin,
        full_phase_attempt_coverage=diagnostic_version==1,
        checks=checks, record=scope, profile=profile, records=records, witnesses=witnesses,diagnostic=diagnostic,
        uninterpreted=['SED76 semantic meaning', 'future clock error/rate bound'], full_acceptance=False)


def rx_task_window_observation(data,generation,epoch,role,wire,clock_provider=0,*,diagnostic_version=1,
                               diagnose_phase=False):
    """Conditional offset-only TCXO windows for accepted G delivery targets.

    Each sample has a fresh, actually captured reference and TCXO bracket.
    This independently verifies arithmetic and ownership, never the unknown
    oscillator/association bounds or actual execution of the delivery target.
    diagnose_phase also replays intact records that fail the group-origin
    gate. That gate remains mandatory for observation_pass.
    """
    if type(clock_provider) is not int or clock_provider not in (0,1):raise ValueError('explicit clock provider revision0/1 required')
    identity=rx_identity_observation(data,generation,epoch,role,wire,diagnostic_version=diagnostic_version)
    fields={
        'RX_TASK_CAPTURE':'slot generation epoch result before_us after_us local_tick remote remote_fine irq',
        'RX_TASK_REFERENCE':'slot generation epoch owner sequence event remote local fine interval observed_us role irq',
        'RX_TASK_WINDOW':'slot generation epoch result host_us earliest_us latest_us delta_us margin_us horizon_us rate_ppm association_us read_us bound_verified irq'}
    checks={'owned_identity':identity['observation_pass'],'four_unique_records':True,
        'fresh_capture_ownership':False,'exact_radio_projection':False,'explicit_conditional_model':False,
        'exact_target_window':False}
    records={};samples=[]
    for tag,names in fields.items():
        raw=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' ([^\r\n]+)\r?$',data,re.M)
        rows=[_row(b'[AUDIOPCM] '+tag.encode()+b' '+line+b'\n',tag,names,'PCM') for line in raw]
        checks['four_unique_records'] &= (len(rows)==data.count(b'[AUDIOPCM] '+tag.encode()+b' ')==4 and
            all(r is not None for r in rows) and [r['slot'] for r in rows]==list(range(4)))
        records[tag]=rows
    if clock_provider:
        from controller_clock_evidence import _records,STAMP,stamp_match,observation
        try:stamps=_records(data,'RX_CONTROLLER_CLOCK',STAMP)
        except ValueError:stamps=[]
        records['RX_CONTROLLER_CLOCK']=stamps
        checks['four_owned_controller_stamps']=len(stamps)==4 and [s['slot'] for s in stamps]==list(range(4))
        controller=observation(data,2)
        checks['controller_query_scope']=bool(controller['observation_pass'] and
            controller['scopes'][1]['parent']==generation and controller['scopes'][1]['usable']>=len(stamps))
        sm={s['slot']:s for s in stamps}
    if checks['four_unique_records'] and (checks['owned_identity'] or
                                         (diagnose_phase and identity['integrity_pass'])):
        owned=projection=model=windows=True
        for c,r,w,i in zip(*(records[k] for k in fields),identity['records']['RX_IDENTITY']):
            owned &= (all(x['generation']==generation and x['epoch']==epoch and x['irq']==0 for x in (c,r,w)) and
                c['result']==w['result']==0 and r['owner']==generation and r['role']==role and
                0<r['sequence']<2**32 and 0<=r['event']<65536 and 0<r['interval']<65536 and
                0<c['before_us']<=c['after_us']<2**64 and c['after_us']-c['before_us']<=1000 and
                (stamp_match(sm.get(c['slot']),c,r,generation,i['source_generation'],epoch,1) and
                 0<w['host_us']<=sm[c['slot']]['now_us'] if clock_provider else 0<w['host_us']<=c['before_us']) and
                0<r['observed_us']<=c['before_us'] and c['after_us']-r['observed_us']<=100000)
            model &= (w['horizon_us']==1000000 and w['rate_ppm']==w['association_us']==w['bound_verified']==0 and
                w['read_us']==1 and w.get('model')=='offset-only')
            try:
                point=conditional_task_window(c,r,i['delivery'],i['delivery_fine'])
                delta=point['delta_us']
                windows &= (w['delta_us']==delta and w['margin_us']==1 and
                    w['earliest_us']==point['earliest_us'] and w['latest_us']==point['latest_us'])
                samples.append(dict(slot=w['slot'],capture_width_us=c['after_us']-c['before_us'],
                    target_delta_us=delta,conditional_window_us=[w['earliest_us'],w['latest_us']],
                    host_minus_target_window_us=[w['host_us']-w['latest_us'],w['host_us']-w['earliest_us']],
                    scope='conditional nominal G-target conversion, not actual timed delivery or end-to-end latency'))
            except ValueError as error:
                projection=windows=False;samples.append(dict(slot=w['slot'],error=str(error)))
        checks.update(fresh_capture_ownership=owned,exact_radio_projection=projection,
            explicit_conditional_model=model,exact_target_window=windows)
    result=dict(scope='four owned accepted-G-target to TCXO conditional windows; NOT verified physical error bounds, A/R execution, calibrated latency or AUTO',
        observation_pass=all(checks.values()),checks=checks,records=records,samples=samples,
        physical_bound_verified=False,full_acceptance=False)
    if clock_provider:result['controller_clock_provider_version']=clock_provider
    return result
