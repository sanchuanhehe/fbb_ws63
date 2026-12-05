#!/usr/bin/env python3
"""Read-only OPEN label trace comparison; no PCM/ISO-update acceptance waiver."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from business_review_evidence import decode_wire
from secure_pcm_evidence import _row


def decode_parameters(opcode, hexadecimal):
    """Actual counts, canonical ESTABLISH/G->T order, independent of C ABI.

    Reuse the existing standard field reader: insert a zero instant and replace
    the five tag bits by the ESTABLISH slot4 field in a LOCAL decoding copy.
    This never rewrites a device packet or implies other slot modes supported.
    """
    if type(opcode) is not int or opcode not in (0x23, 0x24):
        raise ValueError('REQ/RSP opcode required')
    if not isinstance(hexadecimal, str) or not re.fullmatch('[0-9a-fA-F]{104}', hexadecimal):
        raise ValueError('exact52B parameter packet required')
    raw = bytes.fromhex(hexadecimal)
    if raw[17] & 0x10:
        raise ValueError('reserved tag bit')
    tag = raw[17] & 15
    local = bytearray(raw[:2] + bytes(4) + raw[2:])
    local[21] = (local[21] & ~31) | 4
    value = decode_wire(local.hex())
    for lane in ('first', 'second'):
        if value[lane+'_frame'] > 13 or value[lane+'_bw'] > 2:
            raise ValueError('reserved frame/bandwidth')
        if opcode == 0x23 and (not value[lane+'_max_time'] or not value[lane+'_new_packets']):
            raise ValueError('zero actual REQ count')
        if opcode == 0x24:
            value[lane+'_max_time'] += 1
            value[lane+'_new_packets'] += 1
        value[lane+'_flush'] += 1
    if value['first_feedback'] > 34:
        raise ValueError('reserved feedback')
    if opcode == 0x24:
        value['receiver_order'] ^= 1
    for key in ('instant', 'slot', '_r0', '_r1'):
        value.pop(key)
    return dict(value, tag=tag)


def _trace(data, role, runtime=False):
    packets = []
    scopes = []
    marker = rb'\[AUDIOCTRL\] IOB_PARAMETER_PACKET '
    pattern = (marker + rb'generation=(\d+) epoch=(\d+) side=(tx|rx) opcode=(35|36) '
               rb'length=52 irq=0 bytes=([0-9a-f]{104})\r?$')
    matches = list(re.finditer(rb'^'+pattern, data, re.M))
    if len(matches) != data.count(b'[AUDIOCTRL] IOB_PARAMETER_PACKET ') or len(matches) > 8:
        raise ValueError('missing/malformed/excess control packet record')
    for m in matches:
        g, e, side, op, payload = m.groups()
        packets.append(dict(generation=int(g), epoch=int(e), side=side.decode(), opcode=int(op),
                            payload=payload.decode(), canonical=decode_parameters(int(op), payload.decode()),
                            offset=m.start()))
    fields = ('version generation epoch role sequence tag result accepted requests responses acks '
              'cancelled timeouts parent_close origin iso_update irq')
    for m in re.finditer(rb'^\[AUDIOCTRL\] IOB_PARAMETERS_SCOPE [^\r\n]+\r?$', data, re.M):
        row = _row(m[0]+b'\n', 'IOB_PARAMETERS_SCOPE', fields, 'CTRL')
        if row is None or row['version'] != 2 or row['role'] != role or row['irq'] or row['iso_update']:
            raise ValueError('invalid scope revision/identity')
        if row['origin'] not in ((1, 2 if role == 0 else 3) if runtime else (1,)):
            raise ValueError('OPEN-only observer cannot certify runtime procedures')
        if (not row['generation'] or not row['epoch'] or not row['sequence'] or not 0 <= row['tag'] < 16 or
                row['result'] or row['accepted'] != 1 or row['parent_close'] or row['cancelled'] or row['timeouts'] or
                row['requests'] < row['sequence'] or row['responses'] < row['sequence'] or row['acks'] < row['sequence']):
            raise ValueError('OPEN label not successfully completed')
        rows = [p for p in packets if p['generation'] == row['generation'] and p['epoch'] == row['epoch'] and
                (not runtime or p['canonical']['tag'] == row['tag'])]
        expected = {(0x23, 'tx' if role == 0 else 'rx'), (0x24, 'rx' if role == 0 else 'tx')}
        if (len(rows) != 2 or {(p['opcode'], p['side']) for p in rows} != expected or
                any(p['offset'] >= m.start() or p['canonical']['tag'] != row['tag'] for p in rows) or
                rows[0]['canonical'] != rows[1]['canonical']):
            raise ValueError('missing/mismatched request/response before completion')
        scopes.append(dict(row, packets=rows, offset=m.start()))
    if not scopes or len(scopes) > 8 or len(scopes) != data.count(b'[AUDIOCTRL] IOB_PARAMETERS_SCOPE '):
        raise ValueError('complete bounded OPEN scopes required')
    if len(packets) != 2*len(scopes) or len({s['tag'] for s in scopes}) != len(scopes):
        raise ValueError('unscoped packets or ambiguous reused OPEN tags')
    return scopes


def _open_trace(data, role):
    return _trace(data, role)


def open_exchange_observation(g_data, t_data):
    """Caller supplies one selected boot per board; no cross-board clock math."""
    result = dict(scope='selected OPEN-only label records; not runtime update, RF ACK capture, PCM or full acceptance',
                  full_acceptance=False, observation_pass=False)
    try:
        g, t = _open_trace(g_data, 0), _open_trace(t_data, 1)
        if len(g) != len(t):
            raise ValueError('different number of OPEN procedures')
        pairs = []
        for gs, ts in zip(g, t):
            if gs['tag'] != ts['tag']:
                raise ValueError('different OPEN tags')
            gp, tp = {p['opcode']: p for p in gs['packets']}, {p['opcode']: p for p in ts['packets']}
            if any(gp[op]['payload'] != tp[op]['payload'] for op in (0x23, 0x24)):
                raise ValueError('opposite endpoint bytes differ')
            pairs.append(dict(g_generation=gs['generation'], g_epoch=gs['epoch'], g_sequence=gs['sequence'],
                              t_generation=ts['generation'], t_epoch=ts['epoch'], t_sequence=ts['sequence'],
                              tag=gs['tag'], canonical=gp[0x23]['canonical'], packets=gp,
                              ack_reported_g=gs['acks'], ack_reported_t=ts['acks']))
        result.update(observation_pass=True, procedures=pairs)
    except (ValueError, TypeError, KeyError) as error:
        result['error'] = str(error)
    return result


def runtime_exercise_observation(g_data, t_data, diagnostic_phase_ms=None):
    """Explicit two-stream exercise v1, not a general update/PCM verifier."""
    result = dict(scope='selected OPEN plus two same-geometry runtime label procedures; not ISO update/AUTO/PCM acceptance',
                  full_acceptance=False, observation_pass=False)
    try:
        g, t = _trace(g_data, 0, True), _trace(t_data, 1, True)
        headers = [_row(d, 'IOB_PARAMETER_EXERCISE', 'version generation role records fault iso_update irq', 'CTRL')
                   for d in (g_data, t_data)]
        if any(h is None or h['version'] != 1 or h['role'] != role or h['records'] != (0 if role else 2) or
               h['fault'] or h['irq'] or h['iso_update'] for role, h in enumerate(headers)):
            raise ValueError('missing/malformed/failed exercise reports')
        if (len(g) != 3 or len(t) != 3 or [s['origin'] for s in g] != [1, 2, 2] or
                [s['origin'] for s in t] != [1, 3, 3] or [s['sequence'] for s in g] != [1, 2, 3] or
                [s['sequence'] for s in t] != [1, 2, 3]):
            raise ValueError('OPEN and two sequential runtime completions required')
        fields = ('version generation epoch stream sequence tag startup_returns periodic_delivered eligible_us '
                  'requested_us deadline_us finished_us result accepted finished iso_update irq')
        records = []
        for match in re.finditer(rb'^\[AUDIOCTRL\] IOB_PARAMETER_RUNTIME [^\r\n]+\r?$', g_data, re.M):
            row = _row(match[0]+b'\n', 'IOB_PARAMETER_RUNTIME', fields, 'CTRL')
            if row is None:
                raise ValueError('malformed runtime receipt')
            records.append(row)
        if len(records) != 2 or g_data.count(b'[AUDIOCTRL] IOB_PARAMETER_RUNTIME ') != 2 or b'[AUDIOCTRL] IOB_PARAMETER_RUNTIME ' in t_data:
            raise ValueError('two G receipts and passive T required')
        pairs = []
        for i, (gs, ts) in enumerate(zip(g, t)):
            gp, tp = {p['opcode']: p for p in gs['packets']}, {p['opcode']: p for p in ts['packets']}
            if (gs['tag'] != ts['tag'] or any(gp[op]['payload'] != tp[op]['payload'] for op in (35, 36)) or
                    gs['generation'] != headers[0]['generation'] or ts['generation'] != headers[1]['generation'] or
                    gs['epoch'] != g[0]['epoch'] or ts['epoch'] != t[0]['epoch']):
                raise ValueError('parent/ISO epoch or opposite-endpoint packet mismatch')
            canonical = gp[35]['canonical']
            if {k: v for k, v in canonical.items() if k != 'tag'} != {k: v for k, v in g[0]['packets'][0]['canonical'].items() if k != 'tag'}:
                raise ValueError('exercise must retain actual radio/PCM geometry')
            if i:
                r = records[i-1]
                if (r['version'] != 1 or r['generation'] != gs['generation'] or r['epoch'] != gs['epoch'] or
                        r['stream'] != i or r['sequence'] != gs['sequence'] or r['tag'] != gs['tag'] or
                        r['startup_returns'] < 4 or r['periodic_delivered'] < 4 or r['result'] or r['accepted'] != 1 or
                        r['finished'] != 1 or r['iso_update'] or r['irq'] or not 0 < r['eligible_us'] <= r['requested_us'] < r['finished_us'] < r['deadline_us'] or
                        r['deadline_us']-r['requested_us'] != 2000000):
                    raise ValueError('runtime receipt identity/activity/deadline failure')
            pairs.append(dict(tag=gs['tag'], g_epoch=gs['epoch'], t_epoch=ts['epoch'],
                              sequence=gs['sequence'], canonical=canonical))
        if records[1]['requested_us'] <= records[0]['finished_us']:
            raise ValueError('runtime procedures overlap or clocks regress')
        phase=None
        if diagnostic_phase_ms is None:
            if any(b'] IOB_PARAMETER_PHASE' in d for d in (g_data,t_data)):
                raise ValueError('diagnostic phase observations require an explicit matching selection')
        else:
            if type(diagnostic_phase_ms) is not int or diagnostic_phase_ms not in (250,500,750):
                raise ValueError('explicit diagnostic phase250/500/750ms required')
            arms=[]
            for role,data in enumerate((g_data,t_data)):
                h=_row(data,'IOB_PARAMETER_PHASE','version generation role delay_us records irq','CTRL')
                if (h is None or h['version']!=1 or h['generation']!=headers[role]['generation'] or
                        h['role']!=role or h['delay_us']!=diagnostic_phase_ms*1000 or h['records']!=(0 if role else 2) or h['irq']):
                    raise ValueError('diagnostic phase header differs from selected policy')
                rows=[]
                for m in re.finditer(rb'^\[AUDIOCTRL\] IOB_PARAMETER_PHASE_ROW [^\r\n]+\r?$',data,re.M):
                    a=_row(m[0]+b'\n','IOB_PARAMETER_PHASE_ROW','version generation epoch stream sequence armed_us irq','CTRL')
                    if a is None:raise ValueError('malformed diagnostic arm record')
                    rows.append(a)
                if len(rows)!=(0 if role else 2) or len(rows)!=data.count(b'] IOB_PARAMETER_PHASE_ROW '):
                    raise ValueError('diagnostic arm record coverage differs')
                for a,r in zip(rows,records):
                    if (a['version']!=1 or a['irq'] or any(a[k]!=r[k] for k in ('generation','epoch','stream','sequence')) or
                            not 0<a['armed_us']<r['eligible_us'] or r['eligible_us']-a['armed_us']!=diagnostic_phase_ms*1000):
                        raise ValueError('actual arm-to-eligibility delay/owner differs')
                if not role:arms=rows
            phase=dict(version=1,delay_ms=diagnostic_phase_ms,arms=arms)
        result.update(observation_pass=True, procedures=pairs, runtime_receipts=records)
        if phase:result['diagnostic_phase']=phase
    except (ValueError, TypeError, KeyError) as error:
        result['error'] = str(error)
    return result


def runtime_source_observation(runtime, timing):
    """Join already validated local cycle windows; never compare board clocks."""
    result = dict(scope='G local TCXO request/receipt inside the same actual source window; not RF RTT or E2E',
                  observation_pass=False, full_acceptance=False)
    try:
        if runtime.get('observation_pass') is not True or timing.get('observation_pass') is not True or timing.get('version') != 2:
            raise ValueError('successful runtime and validated cycle-time2 observations required')
        records = timing['records']
        windows, sources = records['CYCLE_TIME'], records['CYCLE_SOURCE']
        receipts = runtime['runtime_receipts']
        if len(windows) != len(sources) or len(windows) != len(receipts) or len(windows) != 2:
            raise ValueError('exactly two owned cycle windows required')
        joins = []
        for w, s, r in zip(windows, sources, receipts):
            values = [w[k] for k in ('parent', 'generation', 'request_us', 'start_us', 'end_us')]+[
                s[k] for k in ('generation', 'generated', 'first_us', 'last_us', 'stop_observed_us')]
            if any(type(v) is not int for v in values):
                raise ValueError('typed source window fields required')
            if (w['parent'] != r['generation'] or w['generation'] != r['stream'] or s['generation'] != r['stream'] or
                    s['generated'] < 4 or not 0 < w['request_us'] <= w['start_us'] <= s['first_us'] <= r['eligible_us'] <=
                    r['requested_us'] < r['finished_us'] <= s['last_us'] <= s['stop_observed_us'] <= w['end_us']):
                raise ValueError('runtime transaction outside its actual source generation/window')
            if 'diagnostic_phase' in runtime:
                arms=[a for a in runtime['diagnostic_phase']['arms'] if a['stream']==r['stream'] and a['sequence']==r['sequence']]
                if len(arms)!=1 or not s['first_us']<=arms[0]['armed_us']<r['eligible_us']:
                    raise ValueError('actual diagnostic arm is outside its local source stream')
            joins.append(dict(stream=r['stream'], sequence=r['sequence'], tag=r['tag'], source_first_us=s['first_us'],
                              requested_us=r['requested_us'], finished_us=r['finished_us'], source_last_us=s['last_us'],
                              local_request_to_receipt_us=r['finished_us']-r['requested_us']))
        result.update(observation_pass=True, joins=joins)
    except (ValueError, TypeError, KeyError) as error:
        result['error'] = str(error)
    return result


def parameter_timing_observation(data, role, trace_version=0):
    """Six bounded maxima/totals; measured walls are not pure CPU or WCET."""
    result = dict(scope='packet encoding/printing, scope printing, full validation walls; include preemption/IRQ',
                  observation_pass=False, rows=[], full_acceptance=False)
    try:
        if type(role) is not int or role not in (0, 1) or type(trace_version) is not int or trace_version not in (0,1):
            raise ValueError('explicit G0/T1 role required')
        h = _row(data, 'IOB_PARAMETER_TIMING', 'version generation role buckets invalid_stage irq', 'CTRL')
        if (h is None or h['version'] != 1 or h['generation'] <= 0 or h['role'] != role or h['buckets'] != 6 or
                h['invalid_stage'] or h['irq'] or h.get('scope') != 'wall-includes-preemption-not-WCET' or
                b'IOB_PARAMETER_TIMING_UNAVAILABLE ' in data):
            raise ValueError('missing/invalid timing header or report fence')
        if h.get('output','live') != ('retired' if trace_version else 'live'):
            raise ValueError('timing output policy differs; encode/copy must not be labelled encode/print')
        result['scope'] = ('packet encode/copy, scope copy, full validation walls; output retired; include preemption/IRQ'
                           if trace_version else result['scope'])
        fields = ('version generation role stage phase calls valid invalid saturated min_us total_us max_us before_us after_us '
                  'epoch stream sequence tag opcode origin media result irq')
        seen = set()
        for m in re.finditer(rb'^\[AUDIOCTRL\] IOB_PARAMETER_TIMING_ROW [^\r\n]+\r?$', data, re.M):
            r = _row(m[0]+b'\n', 'IOB_PARAMETER_TIMING_ROW', fields, 'CTRL')
            if r is None:
                raise ValueError('malformed timing bucket')
            result['rows'].append(r)
            key = r['stage'], r['phase']
            if (key in seen or r['stage'] not in (0, 1, 2) or r['phase'] not in (0, 1) or
                    r['version'] != 1 or r['generation'] != h['generation'] or r['role'] != role or r['irq']):
                raise ValueError('wrong/duplicate timing identity')
            seen.add(key)
            if (r['calls'] != r['valid']+r['invalid'] or r['invalid'] or r['saturated'] or
                    any(r[k] < 0 for k in fields.split() if k != 'result')):
                raise ValueError('invalid/saturated timing evidence')
            if r['valid']:
                if (not 0 < r['before_us'] <= r['after_us'] or r['after_us']-r['before_us'] != r['max_us'] or
                        not r['min_us'] <= r['max_us'] or not r['min_us']*r['valid'] <= r['total_us'] <= r['max_us']*r['valid'] or
                        not r['epoch'] or not r['sequence'] or r['tag'] > 15 or r['origin'] not in (1, 2, 3) or
                        r['media'] not in (0, 1, 2, 3) or bool(r['media']) != bool(r['phase']) or
                        (r['stage'] == 0 and r['opcode'] not in (3, 35, 36)) or (r['stage'] != 0 and r['opcode'])):
                    raise ValueError('invalid maximum interval, counters or owned metadata')
            elif any(r[k] for k in ('min_us','max_us','total_us','before_us','after_us','epoch','stream','sequence','tag','opcode','origin','media','result')):
                raise ValueError('empty bucket has fabricated sample')
        if seen != {(s, p) for s in range(3) for p in range(2)} or data.count(b'[AUDIOCTRL] IOB_PARAMETER_TIMING_ROW ') != 6:
            raise ValueError('complete six timing buckets required')
        rows = { (r['stage'], r['phase']): r for r in result['rows'] }
        if any(rows[(stage, phase)]['valid'] != count for stage, phase, count in ((0,0,2),(0,1,4),(1,0,1),(1,1,2))) or any(
                rows[(2, phase)]['valid'] < count for phase, count in ((0,2),(1,4))):
            raise ValueError('expected OPEN plus two runtime procedures not measured')
        result.update(observation_pass=True, generation=h['generation'], role=role)
    except (ValueError, TypeError, KeyError) as error:
        result['error'] = str(error)
    return result


def parameter_trace_observation(data, role, render_version=0):
    """Strict finite fixture: copied OPEN plus two runtime transactions.

    Raw packet and scope readers remain unchanged. This verifies the deferred
    value-record identity/order and no loss, not PCM or ISO-update acceptance.
    """
    result=dict(observation_pass=False, rows=[], full_acceptance=False)
    try:
        h=_row(data,'IOB_PARAMETER_TRACE','version generation role records overflow invalid saturated retired irq','CTRL')
        if (type(role) is not int or role not in (0,1) or h is None or h['version']!=1 or h['generation']<=0 or
                h['role']!=role or h['records']!=9 or h['retired']!=1 or
                any(h[k] for k in ('overflow','invalid','saturated','irq')) or
                b'IOB_PARAMETER_TRACE_UNAVAILABLE ' in data):
            raise ValueError('complete retired trace without overflow/invalid/saturation required')
        if type(render_version) is not int or render_version not in (0,1) or h.get('render')!=('whole-line' if render_version else None):
            raise ValueError('explicit retired rendering revision required')
        # Ignore complete unrelated non-CTRL lines only. Never repair a line
        # split by another writer or remove a malformed owned record.
        lines=[line for line in data.splitlines() if line.startswith(b'[AUDIOCTRL]')]
        header=next(i for i,line in enumerate(lines) if b'] IOB_PARAMETER_TRACE ' in line)
        retired=_row(b'\n'.join(lines[:header])+b'\n','SERVICE_CHANNEL_RETIRED','generation','CTRL')
        if retired is None or retired['generation']!=h['generation']:
            raise ValueError('trace lacks prior retirement of the same parent')
        fields='version generation ordinal captured_us epoch stream sequence kind tag origin media result irq'
        stamp=0;epoch=None
        for i in range(9):
            r=_row(lines[header+1+2*i]+b'\n','IOB_PARAMETER_TRACE_ROW',fields,'CTRL')
            transaction,part=divmod(i,3)
            if (r is None or r['version']!=1 or r['generation']!=h['generation'] or r['ordinal']!=i or
                    r['captured_us']<stamp or not r['captured_us'] or r['sequence']!=transaction+1 or
                    r['tag']!=transaction or r['stream']!=max(1,transaction) or r['kind']!=int(part==2) or
                    r['origin']!=(1 if not transaction else (2 if not role else 3)) or r['result'] or r['irq'] or
                    (not r['media'] if transaction else r['media']) or r['media'] not in (0,1,2,3) or not r['epoch']):
                raise ValueError('invalid captured record owner/order/time')
            if epoch is not None and epoch!=r['epoch']:raise ValueError('unexpected native lifecycle replacement')
            epoch=r['epoch'];stamp=r['captured_us'];payload=lines[header+2+2*i]
            if part<2:
                q=_row(payload+b'\n','IOB_PARAMETER_PACKET','generation epoch opcode length irq','CTRL')
                raw=re.search(rb' bytes=([0-9a-f]{104})$',payload)
                if (q is None or q['generation']!=h['generation'] or q['epoch']!=epoch or q['opcode']!=35+part or
                        q['length']!=52 or q['irq'] or q['side']!=('tx' if (part==0)==(role==0) else 'rx') or
                        raw is None or decode_parameters(q['opcode'],raw[1].decode())['tag']!=transaction):
                    raise ValueError('raw packet not adjacent to its captured identity')
            else:
                q=_row(payload+b'\n','IOB_PARAMETERS_SCOPE','generation epoch sequence tag origin result','CTRL')
                if q is None or any(q[k]!=r[k] for k in ('generation','epoch','sequence','tag','origin','result')):
                    raise ValueError('terminal result not adjacent to its captured identity')
            result['rows'].append(r)
        if data.count(b'[AUDIOCTRL] IOB_PARAMETER_TRACE_ROW ')!=9:
            raise ValueError('duplicate/unframed copied trace rows')
        result.update(observation_pass=True,generation=h['generation'],role=role,output_policy='retired')
    except (ValueError,TypeError,KeyError,IndexError,StopIteration) as error:
        result['error']=str(error)
    return result


def parameter_failure_joins(timing, failure_review, cycle_observation):
    """Explicit epoch-domain join for the retained-ISO two-stream fixture.

    Timing epoch is native ISO; R1 failure epoch is RX. Only the validated
    CYCLE_NATIVE archive connects them. Empty joins never exclude a cause.
    This does not support unobserved in-stream ISO replacement/updates.
    """
    result = dict(scope='owned local wall maximum inside a retained failure stage, via native/RX epoch mapping',
                  observation_pass=False, exercised=False, matches=[], full_acceptance=False)
    try:
        if (timing.get('observation_pass') is not True or failure_review.get('observation_pass') is not True or
                failure_review.get('owner_semantics_version') != 2 or cycle_observation.get('observation_pass') is not True or
                cycle_observation.get('wire_checks', {}).get('one_native_lifecycle') is not True):
            raise ValueError('validated timing, owner2 failure review and one retained native lifecycle required')
        parent = timing['generation']
        if failure_review['parent'] != parent:
            raise ValueError('different parent owners')
        cycles = cycle_observation['timing']
        if cycles.get('observation_pass') is not True or cycles.get('version') != 2:
            raise ValueError('validated cycle-time2 owner windows required')
        native, windows = {}, {}
        for n in cycle_observation['records']['CYCLE_NATIVE']:
            key = n['parent'], n['generation']
            if (key in native or key[0] != parent or any(type(n[k]) is not int or n[k] <= 0 for k in
                    ('parent','generation','native_epoch','rx_epoch')) or n['result']):
                raise ValueError('ambiguous/invalid native-to-RX archive')
            native[key] = n
        for w in cycles['records']['CYCLE_TIME']:
            key = w['parent'], w['generation']
            if key in windows or key[0] != parent:
                raise ValueError('ambiguous cycle owner')
            windows[key] = w
        if (len(native) != 2 or set(native) != set(windows) or
                len({n['native_epoch'] for n in native.values()}) != 1):
            raise ValueError('exact retained-ISO two-stream mapping required')
        for f in failure_review['local_budget_parts']:
            n = native.get((f['parent'], f['generation']))
            if n is None or f['epoch'] != n['rx_epoch']:
                raise ValueError('R1 RX epoch not owned by archived stream')
        assessed = 0
        for sample in timing['rows']:
            if not sample['phase'] or not sample['valid']:
                continue
            key = parent, sample['stream']
            n, w = native.get(key), windows.get(key)
            if (n is None or sample['epoch'] != n['native_epoch'] or
                    not w['request_us'] <= sample['before_us'] <= sample['after_us'] <= w['end_us']):
                raise ValueError('timing native epoch/time not owned by archived stream')
            assessed += 1
            for f in failure_review['local_budget_parts']:
                if f['parent'] != parent or f['generation'] != sample['stream']:
                    continue
                for stage in f['intervals']:
                    if stage['begin_us'] <= sample['before_us'] and sample['after_us'] <= stage['end_us']:
                        result['matches'].append(dict(parent=parent, stream=sample['stream'], native_epoch=n['native_epoch'],
                            rx_epoch=n['rx_epoch'], sequence=sample['sequence'], tag=sample['tag'], function_stage=sample['stage'],
                            maximum_us=sample['max_us'], before_us=sample['before_us'], after_us=sample['after_us'],
                            post=f['post'], group=f['group'], host_stage=stage['name'],
                            host_stage_wall_us=stage['end_us']-stage['begin_us'], target_us=f['target_us'],cutoff_us=f['cutoff_us'],
                            pure_CPU=False,exclusive_root_cause=False))
        result.update(observation_pass=True, assessed_live_maxima=assessed, exercised=bool(result['matches']))
    except (ValueError, TypeError, KeyError) as error:
        result['error'] = str(error)
    return result


def admission_phase_observation(timing, failure_review, cycle, trace, runtime=None):
    """Same-board association only; neither enqueue time nor causation inferred.

    Reuse the validated native/RX archive join. A nearby copied control record
    is not the control request's air time. Source is this board's local source,
    not the generation clock of the received peer SDU.
    """
    result=dict(scope='sampled admission decisions versus same-board source/control copies; no RF/CPU/root-cause or physical-r1 claim',
        observation_pass=False,rows=[],full_acceptance=False,causation_proven=False,
        native_enqueue_time_available=False)
    try:
        joined=parameter_failure_joins(timing,failure_review,cycle)
        if not joined['observation_pass'] or trace.get('observation_pass') is not True:
            raise ValueError('validated owner2 failure/native mapping and copied trace required')
        parent=failure_review['parent'];role=trace['role']
        if trace['generation']!=parent or type(role) is not int or role not in (0,1):
            raise ValueError('same local parent/role required')
        if role==0:
            source_join=runtime_source_observation(runtime or {},cycle['timing'])
            if not source_join['observation_pass']:raise ValueError('local G runtime receipts/source windows required')
        elif runtime is not None:
            raise ValueError('do not subtract remote G request clocks from T observations')
        windows={w['generation']:w for w in cycle['timing']['records']['CYCLE_TIME']}
        sources={s['generation']:s for s in cycle['timing']['records']['CYCLE_SOURCE']}
        native={n['generation']:n for n in cycle['records']['CYCLE_NATIVE']}
        receipts={r['stream']:r for r in runtime['runtime_receipts']} if role==0 else {}
        for r in trace['rows']:
            if r['origin']==1:continue
            n=native[r['stream']];w=windows[r['stream']]
            if r['generation']!=parent or r['epoch']!=n['native_epoch'] or not w['request_us']<=r['captured_us']<=w['end_us']:
                raise ValueError('copied runtime record is outside its native/stream owner')
        failures=failure_review['failure']['records']['failures'];hosts=failure_review['failure']['records']['hosts']
        if len(failures)!=len(hosts):raise ValueError('failure/snapshot coverage differs')
        for f,h in zip(failures,hosts):
            if f['kind']!=1:continue
            n=native[f['generation']];w=windows[f['generation']];s=sources[f['generation']]
            if (f['parent']!=parent or f['epoch']!=n['rx_epoch'] or f['slot']!=h['slot'] or h['result'] or
                    h['running']!=1 or not s['first_us']<=h['host_enter_us']<=f['observed_us']<=w['end_us'] or
                    not f['due_us']<=f['observed_us'] or f['deadline_us']-f['due_us']!=2000):
                raise ValueError('admission owner, native/RX epoch or local window mismatch')
            copies=[r for r in trace['rows'] if r['generation']==parent and r['stream']==f['generation'] and
                r['epoch']==n['native_epoch'] and r['origin']==(2 if role==0 else 3) and
                s['first_us']<=r['captured_us']<=f['observed_us']]
            nearest=max(copies,key=lambda r:r['captured_us']) if copies else None
            parts=[p for p in failure_review['local_budget_parts'] if p['slot']==f['slot'] and p['post']==h['post']]
            if len(parts)!=1:raise ValueError('exact same-post stage observation required')
            receipt=receipts.get(f['generation'])
            result['rows'].append(dict(parent=parent,stream=f['generation'],native_epoch=n['native_epoch'],rx_epoch=f['epoch'],
                slot=f['slot'],group=f['group'],post=h['post'],source_first_us=s['first_us'],
                target_us=f['due_us'],decision_us=f['observed_us'],cutoff_us=f['deadline_us'],
                host_enter_lead_us=f['due_us']-h['host_enter_us'],admission_late_us=f['observed_us']-f['due_us'],
                cutoff_slack_us=f['deadline_us']-f['observed_us'],local_source_to_decision_us=f['observed_us']-s['first_us'],
                local_request_after_source_us=receipt['requested_us']-s['first_us'] if receipt else None,
                last_local_control_copy=nearest,
                copy_to_decision_us=f['observed_us']-nearest['captured_us'] if nearest else None,
                llcp_stage_walls_us=[p['end_us']-p['begin_us'] for p in parts[0]['intervals'] if p['name']=='llcp'],
                reason='HOST_ADMISSION_AT_OR_AFTER_CONDITIONAL_TARGET',cause='UNKNOWN'))
        total=failure_review['failure']['record']['admission_late']
        complete=len(result['rows'])==total
        result.update(observation_pass=complete,metadata_consistent=True,admission_total=total,
            admission_samples=len(result['rows']),complete_admission_samples=complete,exercised=bool(result['rows']))
        if not complete:result['error']='admission samples do not cover all recorded admission decisions'
    except (ValueError,TypeError,KeyError) as error:result['error']=str(error)
    return result


def body_control_service_observation(data,parent,stream,epoch,revision):
    """Retired call ledger only. A checkpoint is not an SDU or quality proof."""
    result=dict(observation_pass=False,full_acceptance=False)
    try:
        if type(revision) is not int or revision not in (0,1,2):raise ValueError('typed BODY control-service selection required')
        if not revision:
            if b'] BODY_CONTROL_SERVICE ' in data:raise ValueError('unselected BODY control-service evidence')
            return dict(result,observation_pass=True,selected=False)
        readiness='ready_gated ready_empty ready_future ready_due ready_fallback ready_errors'
        r=_row(data,'BODY_CONTROL_SERVICE','version parent generation epoch after_llcp after_auth irq'+(' '+readiness if revision==2 else ''),'PCM')
        b=_row(data,'BODY_TASK_SERVICE','version parent generation epoch entry post_tx gated deferred dispatch_runs errors reentry running saturated irq','PCM')
        owner=dict(parent=parent,generation=stream,epoch=epoch,irq=0)
        if (not r or not b or any(row[k]!=v for row in (r,b) for k,v in owner.items()) or
            r['version']!=revision or b['version']!=1 or
            r.get('scope')!=('held-SDU-readiness-no-ingress' if revision==2 else 'held-SDU-only-no-ingress') or b.get('scope')!='owner-lifetime-calls-not-SDU-counts' or
            any(not 0<r[k]<2**32 for k in ('after_llcp','after_auth')) or
            any(b[k]!=0 for k in ('errors','reentry','running','saturated')) or
            any(not 0<=b[k]<2**32 for k in ('entry','post_tx','gated','deferred','dispatch_runs')) or
            b['gated']+b['deferred']+b['dispatch_runs']!=b['entry']+b['post_tx']+r['after_llcp']+r['after_auth']):
            raise ValueError('owned bounded held-SDU control-service call ledger required')
        if revision==2 and (any(not 0<=r[k]<2**32 for k in readiness.split()) or r['ready_errors']!=0 or
            sum(r[k] for k in readiness.split())!=r['after_llcp']+r['after_auth'] or
            r['ready_gated']>b['gated'] or r['ready_empty']+r['ready_future']>b['deferred']):
            raise ValueError('readiness only defers; bounded call partition and original full-guard ledger required')
        return dict(result,observation_pass=True,selected=True,record=r,service=b)
    except (ValueError,TypeError) as error:result['error']=str(error)
    return result


def source_priority_observation(data,parent,stream,revision):
    """Retired endpoint call ledger; no per-SDU ordering or quality proof."""
    result=dict(observation_pass=False,full_acceptance=False)
    try:
        if type(revision) is not int or revision not in (0,1):raise ValueError('typed source priority selection required')
        if not revision:
            if b'] SOURCE_PRIORITY ' in data:raise ValueError('unselected source priority evidence')
            return dict(result,observation_pass=True,selected=False)
        fields='version parent session generation checks runs gated query_errors poll_errors saturated once_per_host irq'
        r=_row(data,'SOURCE_PRIORITY',fields,'PCM')
        if (not r or any(r[k]!=v for k,v in dict(version=1,parent=parent,generation=stream,
            query_errors=0,poll_errors=0,saturated=0,once_per_host=1,irq=0).items()) or
            r.get('scope')!='endpoint-calls-not-SDUs' or not 0<r['session']<2**32 or
            not 0<r['runs']<=r['checks']<2**32 or r['checks']!=r['runs']+r['gated']+r['query_errors']):
            raise ValueError('owned bounded source priority call ledger required')
        return dict(result,observation_pass=True,selected=True,record=r)
    except (ValueError,TypeError) as error:result['error']=str(error)
    return result


def post_flush_rearm_observation(data,parent,stream,revision,*,held_revision=0):
    """Absolute timer selection and declared first-four prefix, not timer fire or PCM quality."""
    result=dict(observation_pass=False,full_acceptance=False,physical_bound_verified=False)
    try:
        if type(revision) is not int or revision not in (0,1):raise ValueError('typed post-flush selection required')
        if type(held_revision) is not int or held_revision not in (0,1) or held_revision and not revision:
            raise ValueError('typed held RX requires the post-flush selector')
        if not held_revision and b'] POST_FLUSH_HELD_RX ' in data:
            raise ValueError('unselected post-flush held RX evidence')
        tags=(b'] POST_FLUSH_REARM ',b'] POST_FLUSH_TIMER ',b'] POST_FLUSH_EARLIER ')
        if not revision:
            if any(t in data for t in tags):raise ValueError('unselected post-flush evidence')
            return dict(result,observation_pass=True,selected=False)
        r=_row(data,'POST_FLUSH_REARM','version parent generation checks gated accepted errors saturated irq','PCM')
        t=_row(data,'POST_FLUSH_TIMER','version parent generation earlier other snapshot_errors records omitted capacity irq','PCM')
        if not r or not t:raise ValueError('unique complete post-flush summary required')
        for row in (r,t):
            if any(type(v) is int and not 0<=v<2**32 for v in row.values()):raise ValueError('bounded counters required')
            if any(row[k]!=v for k,v in dict(version=1,parent=parent,generation=stream,irq=0).items()):
                raise ValueError('same owning parent/last stream required')
        if (r['errors'] or r['saturated'] or t['snapshot_errors'] or not r['accepted'] or
            r['checks']!=r['gated']+r['accepted']+r['errors'] or
            r['accepted']!=t['earlier']+t['other']+t['snapshot_errors'] or
            t['capacity']!=4 or t['records']!=min(4,t['earlier']) or t['omitted']!=t['earlier']-t['records'] or
            r.get('scope')!='absolute-minimum-not-delivery' or t.get('scope')!='metadata-not-fire'):
            raise ValueError('post-flush attempts/metadata partition required')
        if held_revision:
            held=_row(data,'POST_FLUSH_HELD_RX','version parent generation passes irq','PCM')
            if (not held or (held['version'],held['parent'],held['generation'],held['irq'])!=(1,parent,stream,0) or
                not 0<=held['passes']<=r['accepted'] or held.get('scope')!='held-rx-before-absolute-rearm'):
                raise ValueError('owned held RX pass count required')
            result['held_rx_passes']=held
        lines=[x for x in data.splitlines() if tags[2] in x]
        if len(lines)!=t['records']:raise ValueError('exact declared first-four prefix required')
        rows=[]
        fields='version parent slot generation next before_token after_token before_due_us after_due_us source_due_us irq'
        for i,line in enumerate(lines):
            q=_row(line+b'\n','POST_FLUSH_EARLIER',fields,'PCM')
            if (not q or any(q[k]!=v for k,v in dict(version=1,parent=parent,slot=i,irq=0).items()) or
                not 0<q['generation']<=stream or not 0<=q['next']<2**32 or
                not 0<q['before_token']<q['after_token']<2**32 or
                not 0<q['after_due_us']<q['before_due_us']<2**64 or
                not 0<=q['source_due_us']<2**64 or
                q['source_due_us'] and q['after_due_us']>q['source_due_us']):
                raise ValueError('owned earlier accepted-token prefix required')
            rows.append(q)
        return dict(result,observation_pass=True,selected=True,record=r,timer=t,prefix=rows,
            prefix_only=True,all_replacements_saved=t['omitted']==0)
    except (ValueError,TypeError) as error:result['error']=str(error)
    return result


def pre_tx_ingress_observation(data,parent,stream,epoch,revision):
    """Owner call counters/selection only; never an RX SDU or app-delivery count."""
    result=dict(observation_pass=False,full_acceptance=False)
    try:
        if type(revision) is not int or revision not in (0,1):raise ValueError('typed pre-TX ingress selection required')
        if not revision:
            if b'] PRE_TX_INGRESS ' in data:raise ValueError('unselected pre-TX ingress evidence')
            return dict(result,observation_pass=True,selected=False)
        fields='version parent generation epoch checks runs gated errors saturated budget irq'
        r=_row(data,'PRE_TX_INGRESS',fields,'PCM')
        if (not r or any(r[k]!=v for k,v in dict(version=1,parent=parent,generation=stream,epoch=epoch,errors=0,saturated=0,budget=1,irq=0).items()) or
            r.get('dispatch')!='deferred' or r.get('scope')!='owner-calls-not-SDUs' or
            not 0<r['runs']<=r['checks']<2**32 or r['checks']!=r['runs']+r['gated']+r['errors']):
            raise ValueError('owned bounded pre-TX ingress ledger required')
        return dict(result,observation_pass=True,selected=True,record=r)
    except (ValueError,TypeError) as error:result['error']=str(error)
    return result


def rx_entry_observation(data, parent, revision, *, body_timing_revision=1):
    result=dict(observation_pass=False,full_acceptance=False,scope='retired Host entry calls, not SDUs, CPU/WCET or quality acceptance')
    try:
        if type(revision) is not int or revision not in (0,1,2):raise ValueError('explicit RX entry revision required')
        if type(body_timing_revision) is not int or body_timing_revision not in (1,2) or body_timing_revision==2 and revision!=2:
            raise ValueError('typed selected BODY timing revision required')
        if not revision:
            if b'] RX_ENTRY_SCOPE ' in data:raise ValueError('unselected RX entry scope present')
            return dict(result,observation_pass=True,selected=False)
        if revision==2:
            if body_timing_revision==1:
                if b'BODY_TRANSPORT version=2 ' not in data or b'BODY_PERIODIC_POLICY version=1 ' not in data:
                    raise ValueError('BODY RX entry requires explicit periodic transport records')
            else:
                # The caller selected/validated manifest policy2; never infer
                # a new policy from UART, accept any version or waive counters.
                b=_row(data,'BODY_TRANSPORT','version parent policy irq','CTRL')
                p=_row(data,'BODY_PERIODIC_POLICY','version parent irq','PCM')
                if (not b or not p or (b['version'],b['parent'],b['policy'],b['irq'])!=(2,parent,2,0) or
                        (p['version'],p['parent'],p['irq'])!=(2,parent,0)):
                    raise ValueError('owned exact policy2 BODY transport records required')
        h=_row(data,'RX_ENTRY_SCOPE','version parent checks runs gated errors saturated max_records stage irq','PCM')
        if (h is None or h['version']!=1 or h['parent']!=parent or not 0<h['runs']<=h['checks']<2**32 or
                h['gated']<0 or h['checks']!=h['runs']+h['gated'] or h['errors'] or h['saturated'] or
                h['max_records']!=1 or h['stage']!=5 or h['irq']):
            raise ValueError('complete bounded RX entry owner/counters required')
        result.update(observation_pass=True,selected=True,record=h)
    except (ValueError,TypeError) as error:result['error']=str(error)
    return result


def rx_admission_records(data,h):
    fields=('version slot parent generation epoch ordinal native_parent native_rx_epoch handle event sed_group air_control '
            'native_base enqueue_before_us enqueue_after_us dequeued_us preproject_us projected_us time_valid irq')
    raw=[]
    for m in re.finditer(rb'^\[AUDIOPCM\] R1_RX_CHAIN [^\r\n]+\r?$',data,re.M):
        c=_row(m[0]+b'\n','R1_RX_CHAIN',fields,'PCM')
        if c is None:raise ValueError('malformed admission-chain record')
        raw.append(c)
    if len(raw)!=h['captured'] or len(raw)!=data.count(b'] R1_RX_CHAIN '):
        raise ValueError('missing/duplicate/unframed admission-chain records')
    return raw


def rx_admission_local_parts(c,f,host,native_epoch):
    values=[c[k] for k in ('enqueue_before_us','enqueue_after_us','dequeued_us','preproject_us','projected_us')]+[f['observed_us']]
    valid=(0<values[0] and all(0<=v<2**64 for v in values) and values==sorted(values) and
        host['host_enter_us']<=values[2])
    if c['time_valid']!=int(valid):raise ValueError('admission-chain clock validity differs from raw values')
    result=dict(record=c,group=f['group'],native_epoch=native_epoch,
        target_us=f['due_us'],decision_us=f['observed_us'],cutoff_us=f['deadline_us'],
        queue_relation=('UNKNOWN_CLOCK' if not valid else 'PUBLISHED_BEFORE_CONDITIONAL_TARGET' if values[1]<f['due_us'] else
            'PUBLICATION_AT_OR_AFTER_CONDITIONAL_TARGET' if values[0]>=f['due_us'] else 'PUBLICATION_STRADDLES_TARGET'),
        queue_wait_min_us=values[2]-values[1] if valid else None,
        queue_wait_max_us=values[2]-values[0] if valid else None,
        host_post_context=dict(post=host['post'],previous_post=host.get('previous_post'),
            enqueue_begin_us=host.get('enqueue_begin_us'),enqueue_end_us=host.get('enqueue_end_us'),
            previous_exit_us=host.get('previous_exit_us'),host_enter_us=host['host_enter_us'],
            publication_to_host_enter_us=host['host_enter_us']-values[1] if valid else None,
            host_enter_to_take_us=values[2]-host['host_enter_us'] if valid else None,
            publication_to_previous_host_exit_us=(host['previous_exit_us']-values[1]
                if valid and host.get('previous_exit_us',0)>0 else None),
            post_enqueue_to_host_enter_us=(host['host_enter_us']-host['enqueue_begin_us']
                if valid and 0<host.get('enqueue_begin_us',0)<=host['host_enter_us'] else None),
            post_submission_attributable_to_this_rx=False),
        take_to_preproject_us=values[3]-values[2] if valid else None,
        projection_wall_us=values[4]-values[3] if valid else None,
        projection_to_decision_us=values[5]-values[4] if valid else None)
    return result,valid


def rx_admission_chain_observation(data, timing, failure_review, cycle):
    """Bounded same-entry publication/take/projection witnesses, local TCXO.

    Queue publication is an interval after the checked copy, not native RX or
    RF arrival. Missing/invalid observations cannot establish an earlier stage
    or change a media verdict. Event/SED words retain their raw meanings.
    """
    result=dict(observation_pass=False,rows=[],full_acceptance=False,causation_proven=False,
        scope='same-entry queue publication through failed Host admission; local wall time, no RF/CPU/physical-r1 guarantee')
    try:
        joined=parameter_failure_joins(timing,failure_review,cycle)
        if not joined['observation_pass']:raise ValueError('validated owner2/native-to-RX archive required')
        parent=failure_review['parent'];h=_row(data,'R1_RX_CHAIN_SCOPE',
            'version parent admission_late captured omitted invalid capacity irq','PCM')
        total=failure_review['failure']['record']['admission_late']
        if (h is None or h['version']!=1 or h['parent']!=parent or h['admission_late']!=total or
                h['capacity']!=4 or not 0<=h['captured']<=min(4,total) or h['omitted']!=total-h['captured'] or
                not 0<=h['invalid']<=h['captured'] or h['irq']):
            raise ValueError('bounded admission-chain scope/counts differ')
        raw=rx_admission_records(data,h)
        failures={f['slot']:f for f in failure_review['failure']['records']['failures']}
        hosts={v['slot']:v for v in failure_review['failure']['records']['hosts']}
        archives={n['generation']:n for n in cycle['records']['CYCLE_NATIVE']}
        child=cycle['child_install']['records']['child']
        if cycle['child_install']['observation_pass'] is not True or child['generation']!=parent:
            raise ValueError('verified child installation owner required')
        seen=set();invalid=0
        for c in raw:
            f=failures.get(c['slot']);n=archives.get(c['generation'])
            host=hosts.get(c['slot'])
            if (f is None or n is None or c['slot'] in seen or c['version']!=1 or c['irq'] or
                    host is None or host['result'] or host['running']!=1 or
                    f['kind']!=1 or any(c[k]!=f[k] for k in ('parent','generation','epoch','ordinal')) or
                    c['parent']!=c['native_parent'] or c['parent']!=parent or c['native_rx_epoch']!=f['epoch'] or
                    c['epoch']!=n['rx_epoch'] or child['epoch']!=n['native_epoch'] or c['handle']!=child['iob'] or
                    any(not 0<=c[k]<=65535 for k in ('event','sed_group','air_control')) or not 0<=c['native_base']<2**64):
                raise ValueError('admission-chain owner/slot/native-RX mapping differs')
            seen.add(c['slot'])
            parts,valid=rx_admission_local_parts(c,f,host,n['native_epoch'])
            invalid+=int(not valid);result['rows'].append(parts)
        if invalid!=h['invalid']:raise ValueError('admission-chain invalid count differs')
        result.update(record=h,metadata_consistent=True,exercised=bool(raw),
            observation_pass=not (h['omitted'] or invalid))
        if not result['observation_pass']:result['error']='admission-chain missing coverage or invalid clock; cause remains UNKNOWN'
    except (ValueError,TypeError,KeyError) as error:result['error']=str(error)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('g_selected', type=Path)
    p.add_argument('t_selected', type=Path)
    p.add_argument('--runtime-exercise', action='store_true', help='explicit v1 OPEN plus two runtime-label exercise observer')
    p.add_argument('--parameter-timing', action='store_true', help='also require version1 six-bucket retired timing observations')
    p.add_argument('--retired-trace', action='store_true', help='require finite raw-copy trace v1, fail on missing/overflow; timing stages then mean copy, not printing')
    p.add_argument('--retired-render',action='store_true',help='require whole-line retired rendering v1, keep legacy fragmented trace as explicit default')
    p.add_argument('--diagnostic-phase-ms',type=int,choices=(250,500,750),help='explicit expected diagnostic arm-to-eligibility delay; require matching retired evidence')
    p.add_argument('--admission-phase',action='store_true',help='also associate sampled admission failures with local source/control times; no cause inference')
    p.add_argument('--rx-entry',action='store_true',help='require explicit bounded Host-entry RX execution policy/counters with same-entry evidence')
    p.add_argument('--rx-admission-trace',action='store_true',help='require explicit bounded same-entry RX queue/admission witnesses; requires --admission-phase and matching builds')
    p.add_argument('--g-build',type=Path,help='paired G build directory for admission-phase observation')
    p.add_argument('--t-build',type=Path,help='paired T build directory for admission-phase observation')
    a = p.parse_args()
    if a.parameter_timing and not a.runtime_exercise:
        p.error('--parameter-timing requires --runtime-exercise')
    if a.retired_render and not a.retired_trace:
        p.error('--retired-render requires --retired-trace')
    if a.retired_trace and not a.runtime_exercise:
        p.error('--retired-trace requires --runtime-exercise')
    if a.admission_phase and not (a.parameter_timing and a.retired_trace and a.g_build and a.t_build):
        p.error('--admission-phase requires timing, retired trace and both build directories')
    if a.diagnostic_phase_ms is not None and not a.runtime_exercise:p.error('--diagnostic-phase-ms requires --runtime-exercise')
    if a.rx_admission_trace and not a.admission_phase:p.error('--rx-admission-trace requires --admission-phase')
    if a.rx_entry and not a.rx_admission_trace:p.error('--rx-entry requires --rx-admission-trace')
    g, t = a.g_selected.read_bytes(), a.t_selected.read_bytes()
    result = runtime_exercise_observation(g,t,a.diagnostic_phase_ms) if a.runtime_exercise else open_exchange_observation(g,t)
    if not a.retired_trace and any(b'] IOB_PARAMETER_TRACE ' in data for data in (g,t)):
        result.update(observation_pass=False,error='deferred output requires explicit --retired-trace observation; raw-only success is insufficient')
    if a.runtime_exercise:
        from pcm_restart_evidence import cycle_time_observation
        timing = cycle_time_observation(g, 2, receive_budget=True, semantics_version=2)
        result['source_windows'] = runtime_source_observation(result, timing)
        result['observation_pass'] &= result['source_windows']['observation_pass']
    if a.parameter_timing:
        result['parameter_timing'] = {side: parameter_timing_observation(data, role, int(a.retired_trace))
                                      for side, data, role in (('g', g, 0), ('t', t, 1))}
        result['observation_pass'] &= all(v['observation_pass'] for v in result['parameter_timing'].values())
    if a.retired_trace:
        result['retired_trace']={side:parameter_trace_observation(data,role,int(a.retired_render)) for side,data,role in (('g',g,0),('t',t,1))}
        result['observation_pass'] &= all(v['observation_pass'] for v in result['retired_trace'].values())
    if a.admission_phase:
        from pcm_restart_evidence import timed_restart_observation
        from host_failure_evidence import review
        result['admission_phase']={}
        result['phase_build_inputs']={}
        for side,data,node,path in (('g',g,1,a.g_build),('t',t,2,a.t_build)):
            m=json.loads((path/'manifest.json').read_text())
            from pcm_profile import diagnostic_phase_policy,rx_admission_policy,rx_entry_policy
            policy=diagnostic_phase_policy(m)
            if rx_entry_policy(m)!=int(a.rx_entry):raise ValueError('explicit RX entry policy differs from paired build')
            if rx_admission_policy(m)!=int(a.rx_admission_trace):raise ValueError('explicit RX admission trace selection differs from paired build')
            if (policy['delay_ms'] if policy['version'] else None)!=a.diagnostic_phase_ms:
                raise ValueError('explicit diagnostic phase selection differs from paired build')
            result['phase_build_inputs'][str(path/'manifest.json')]=hashlib.sha256((path/'manifest.json').read_bytes()).hexdigest()
            cycle=timed_restart_observation(data,node,m['pcm_format'],start_budget_version=m['pcm_start_budget_version'],
                cold_control_version=m['pcm_cold_control_version'],pending_start_version=m['pcm_pending_start_rx_version'],native_custody_version=m.get('native_rx_custody_version',0),cycle_reject_version=m.get('pcm_cycle_tx_reject_version',0))
            parent=result['retired_trace'][side].get('generation')
            try:
                failures=review(data,m,parent)
                observed=admission_phase_observation(result['parameter_timing'][side],failures,cycle,
                    result['retired_trace'][side],result if side=='g' else None)
                observed['rx_entry']=rx_entry_observation(data,parent,int(a.rx_entry))
                observed['observation_pass'] &= observed['rx_entry']['observation_pass']
                if a.rx_admission_trace:
                    observed['rx_chain']=rx_admission_chain_observation(data,result['parameter_timing'][side],failures,cycle)
                    observed['observation_pass'] &= observed['rx_chain']['observation_pass']
            except (ValueError,KeyError,TypeError) as error:
                observed=dict(observation_pass=False,error=str(error),full_acceptance=False)
            result['admission_phase'][side]=observed
            result['observation_pass'] &= observed['observation_pass']
    result['inputs'] = {str(a.g_selected): hashlib.sha256(g).hexdigest(),
                        str(a.t_selected): hashlib.sha256(t).hexdigest()}
    print(json.dumps(result, indent=2))
    return 0 if result['observation_pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
