"""Read-only join of sealed 300-frame duplex windows. Never treats a TX retirement as RF."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmic_exit as exit_check
import early_owner
import media_observe as observer
import query_rx_map
import tx_flush_first
from media_observe import analyse, bind_labels, fields, get, need, read
from member_exit import _inventory
from rx_edge import replay_window
from secure_pcm_evidence import _row
import tx_retire_track as retire

COUNT = 300
PAYLOAD = 320
PERIOD = 10_000
WINDOW_SEAL = '60f37cf4c8d0041c3b380bce7707e4983a7fe5b66e91a0ff78a514d3232eac10'
SETUP_SEAL = '6ca300dd60765528cea07d878cd32bba92fe789d0bbd621c86cc4b1604be26a3'
TIMING_SEAL = '8b9eb7036f62e91201b4013be42a38bde0d6b42a838a4192dbb36947068b9ec8'
TIMING_SETUP = 'd1d5907673e3708eec7a842f3ec5aaacdce037a9123bbc9fdc07853f40ce84b2'


def one(rows, key):
    row, = rows[key]
    return row


def records(raw, tag, names):
    prefix = b'[AUDIOPCM] '+tag.encode()+b' '
    for line in raw.splitlines():
        if not line.startswith(prefix):
            continue
        row = _row(line, tag, names+' generation irq', 'PCM')
        need(row is not None, 'bad '+tag)
        fields(row, generation=1, irq=0)
        yield row


def samples(raw, clean):
    """Preserved PCM samples only. A fixed offset is not a full source bitmap."""
    scope, = records(raw, 'RX_IDENTITY_SCOPE', 'samples')
    n = len(clean)
    fields(scope, seen=n, derived=n, invalid=0, mapped=n, clock_errors=0, event_match=n, sed_match=n,
           samples=4, capacity=4, origin=0, saturated=0)
    samples = list(records(raw, 'SAMPLE', 'seq frame bytes'))
    ids = list(records(raw, 'RX_IDENTITY', 'slot'))
    profiles = list(records(raw, 'RX_IDENTITY_PROFILE', 'slot'))
    need(len(ids)==len(profiles)==len(samples)==4, 'incomplete T sample set')
    for i, (item, identity, profile) in enumerate(zip(samples, ids, profiles)):
        e = clean[i]
        fields(item, seq=e, frame=e-clean[0], bytes=PAYLOAD)
        fields(identity, slot=i, epoch=1, source_generation=1, native_event=e, sed_group=e,
               group=e, sdu=e, fragment=0, bytes=PAYLOAD)
        fields(profile, slot=i, epoch=1, period_us=PERIOD, group_ticks=80, new_packets=1,
               flush=1, sdu_bytes=PAYLOAD)
    return {s['seq']:s['frame'] for s in samples}


def descriptor_axis(track, nonempty):
    """Only raw nonempty RXPD observations can assign an observed nonzero length."""
    fields(track, first=0, cookie=1)
    codes = track['codes']
    rows = {p['event']:p for p in nonempty}
    need(len(rows)==len(nonempty) and set(rows)<=set(range(len(codes))), 'RXPD duplicate/outside track')
    classes = []
    for e, c in enumerate(codes):
        item = track['legend'][c]
        k = item['kind']
        need(k in ('clean_zero','clean_nonzero','error'), 'unknown descriptor class')
        length = PAYLOAD+4 if k=='clean_nonzero' else (0 if k=='clean_zero' else item['raw11'])
        need((e in rows)==bool(length), 'RXPD coverage')
        label = k if k!='error' else f"0x{item['signature']:04x}"
        if length:
            fields(rows[e], valid=True, length=length, rx_rejected=k=='error',
                   signature=item.get('signature',0x8000))
        classes.append((label,length))
    return classes


def peer_axis(g, first, tx, *, timing=False):
    """Bind G callback ramp and PSN on every received frame, independently of G/T local epochs."""
    fields(first, pb=0, ts=0, status=0, length=PAYLOAD, handle=g['member'])
    origin = first['sequence']
    need(len(tx)==COUNT and all(x['event']==origin+i and x['ticket']==i+1
                               for i,x in enumerate(tx)), 'unbound T event positions')
    received = g['rx_indices']
    need(received and received[0]==0 and received[-1]==COUNT-1 and
         received==sorted(set(received)), 'incomplete or ambiguous G source axis')
    played = g['sink_indices']
    need(played == sorted(set(played)) and set(played) <= set(received), 'unbound G sink')
    late = len(received)-len(played)
    if late:
        # Preserve the v8 contract. Timing diagnostics keep the loss *and*
        # require the late path and a full-period overrun to account for it.
        need(timing and g['peak_late_us'] >= PERIOD, 'unaccounted G callback without consumption')
    fields(g, tx_indices=list(range(COUNT)),
           rx_dli_by_ramp=[[i,origin+i] for i in received],
           callbacks=len(received), valid=len(received), consumed=len(played),
           zeros=COUNT-len(played), invalid=0, full=0, late=late, repeat=0, cancelled=0)
    fields(g['icb'], status0=len(received), delivered=len(received), refused=0)
    return dict(g['rx_dli_by_ramp'])


def cross_tab(rows, key):
    out = {}
    for row in rows:
        if row['t_ticket'] is None:
            continue
        bucket = out.setdefault(row[key], {'g_received':0, 'g_missing':0})
        bucket['g_received' if row['g_psn'] is not None else 'g_missing'] += 1
    return out


def events(classes, tx, psn, sample):
    clean = [e for e,(label,_) in enumerate(classes) if label=='clean_nonzero']
    lo, hi = clean[0], clean[-1]
    need(hi-lo+1==COUNT and tx[-1]['event']<len(classes), 'active slots not bracketed')
    by_event = {x['event']:x for x in tx}
    out = []
    for e,(label,length) in enumerate(classes):
        t = by_event.get(e,{})
        index = t['ticket']-1 if t else None
        item = dict(t_event=e, t_rx_class=label, t_rxpd_raw_length=length,
                    g_index_if_fixed_offset=e-lo if lo<=e<=hi else None,
                    t_observed_ramp=sample.get(e), t_ticket=t.get('ticket'),
                    t_program_index=index, g_psn=psn.get(index),
                    t_retire_delta=t.get('retire_delta'), t_bucket=t.get('observed'),
                    t_head_observation=t.get('head_owner'), t_pd=t.get('pd'),
                    t_head=t.get('head'), t_retired_coarse=t.get('adjusted'),
                    t_retire_minus_deadline_ticks=t.get('delta'))
        out.append(item)
    return out


def summarize(raw, body, mapped, *, timing=False):
    need(not body['errors'] and not body['peer_errors'], 'layer decode errors')
    fields(body, normal_release=True, performance_eligible=False, rf_assessed=False, independent_mic=None)
    fields(body['link_setup'], observed_same_relation=True, observed_different_relation=False,
           engine_inputs=None, mic_result=None)
    fields(body['fangge_checks'], open_member=True, dual_path=True, same_member=True, start_reply=True,
           reverse_start=True, stop=True, retired=True, suite_both_ac2=True, member_credit=True)
    fields(body['ws63_checks'], generated=True, accepted=True, pools=True, rxpd=True)
    g, t = body['fangge'], body['ws63']
    fields(g, member=0xa2, generation=1, generated=COUNT, accepted=COUNT,
           initial_credit=16, stop_credit=16, final_credit=16, balanced=True)
    tail = body['credit_tail']
    fields(tail, set=8, slot=0, member_handle=g['member'], raw_total=COUNT, conflict=0)
    for key,pending in [('before',1),('after',0),('down',0)]:
        fields(tail['samples'][key], credit=16-pending, pending=pending)
    fields(t, rxpd_accounted=True, length_accounted=True, boundary_accounted=True)
    fields(mapped['identity'], parent=1, child=1, role=1, handle=1, installation=1)
    need(not mapped['map_fault'], 'map fault')
    classes = descriptor_axis(mapped['event_track'], body['t_packets']['rx']['rows'])
    clean = [i for i,(k,_) in enumerate(classes) if k=='clean_nonzero']
    n = len(clean)
    empty = classes.count(('clean_zero',0))
    fields(one(t,'RX_NATIVE'), descriptors=len(classes), errors=len(classes)-n-empty,
           valid=n+empty, queued=n, delivered=n, released=n, used=0, overflow=0)
    fields(one(t,'RX_CUSTODY'), offered=n, copied=n, copy_retired=n, freed=n, delivered=n,
           quarantined=0, borrowed=0, active_bindings=0)
    fields(one(t,'RX_LENGTH'), minus_four=n, nonzero=PAYLOAD, other=0)
    fields(one(t,'RX_SERVICE'), seen=n, pushed=n, push_failed=0)
    fields(one(t,'RX_PERIODIC'), accepted=n, delivered=n, fragments=1, expired=0, cancelled=0)
    fields(one(t,'RX_PUBLIC'), ingress=n, delivered=n, consumed=n, cancel_before=0, cancel_after=0)
    fields(one(t,'STATS'), rx_bytes=PAYLOAD*n, rx_duplicate=0, rx_reordered=0, rx_late=0,
           rx_overflow=0, rx_used=0, tx_used=0, credits=2)
    end = one(t,'END')
    fields(end, received=n, consumed=n, bad=0, duplicate=0, submitted=COUNT, fault=0)
    fields(one(t,'CONSUMPTION'), consumed=n, expired=0, skipped=0, zero=end['zero'])
    fields(one(t,'TX_OUTCOME'), unconfirmed=COUNT, completed=0, cancelled=0, expired=0, failed=0)
    stop, = records(raw, 'STOP_TAIL', 'eligible accepted_us consume_due_us')
    fields(stop, policy=0, phase=2, consumed=stop['eligible'], cancel_before=0, cancel_after=0,
           expired=0, native_quiet=1, result=0)
    sample = samples(raw, clean)

    tx = body['tx_selection']
    scope = tx['scope']
    ledger = one(t,'TX_LEDGER')
    fields(ledger, submitted=COUNT, programmed=COUNT, returned=COUNT, collected=COUNT, free=2)
    program = retire.decode(raw, dict(parent=scope['parent'],source=scope['generation'],
                            epoch=tx['epoch'],handle=tx['handle']),COUNT)
    first = [dict(ticket=x['ticket'], event=x['event'], pd=x['descriptor']['pd'],
                  head=x['installed']['head'], retire_delta=x['retire_delta'], words=x['words'])
             for x in tx['samples']]
    need(retire.reconcile(program,first,ledger,program[0]['event'],program[-1]['event']),
         'TX retirement flags')
    for x, p in zip(program,body['t_packets']['tx']['rows'],strict=True):
        fields(p, event=x['event'], offset=x['pd'], valid=True, length=PAYLOAD+4)
    psn = peer_axis(g,body['first_icb'],program,timing=timing)
    data = events(classes, program, psn, sample)
    clock = retire.clock_groups(program, mapped['event_track'], mapped['anchor'], mapped['group_ticks'])
    phases = {x['event']:x['relative'] for x in clock['groups']}
    for r in data:
        r['t_retire_phase_ticks'] = (None if r['t_ticket'] is None else
                                     phases[r['t_event']+r['t_retire_delta']])
    lo, hi = clean[0], clean[-1]
    inside = classes[lo:hi+1]
    bins = Counter(f'{k}/{length}' for k,length in classes)
    gaps = [x['t_event'] for x in data[lo:hi+1] if x['t_rx_class']!='clean_nonzero']
    missing = [i for i in range(COUNT) if i not in psn]
    report = dict(
        version=1, trial=exit_check.T.name, inputs_sha256=WINDOW_SEAL,
        original_gate=False, release_verified=body['normal_release'],
        performance_eligible=body['performance_eligible'], overall='FAIL',
        rf_captures=0, unique_rf_packets=0, mic_independent=body['independent_mic'], calibrated_one_way_us=None,
        g_to_t=dict(generated=g['generated'], accepted=g['accepted'],
                    source_span_us=g['generation_span_us'], source_elapsed_us=g['source_elapsed_us'],
                    received=n, consumed=n, pcm_bytes=n*PAYLOAD, bad=end['bad'], duplicate=end['duplicate'],
                    zero=end['zero'], cancelled=stop['cancel_after'], drained=stop['consumed'],
                    unfilled_slots=COUNT-n-end['zero'], t_direct_samples=sample,
                    t_clean_bounds=[lo,hi], bracket_counts=Counter(k for k,_ in inside),
                    t_gap_events=gaps, per_gap_source_assignment='conditional fixed offset only',
                    all_t_descriptors=bins, observed_8010=sum(k=='0x8010' for k,_ in classes)),
        t_to_g=dict(generated=one(t,'SOURCE_RUN')['generated'], accepted=end['submitted'],
                    source_span_us=t['generation_span_us'], first_to_stop_us=t['first_to_stop_us'],
                    received=g['valid'], consumed=g['consumed'], pcm_bytes=g['consumed']*PAYLOAD,
                    zero=g['zeros'], cancelled=g['cancelled'], bad=g['invalid'], duplicate=g['repeat'],
                    missing_source_indices=missing, dli_offset=program[0]['event'],
                    unconfirmed=one(t,'TX_OUTCOME')['unconfirmed']),
        reverse_by_t_rx=cross_tab(data,'t_rx_class'), reverse_by_retire=cross_tab(data,'t_bucket'),
        reverse_by_head=cross_tab(data,'t_head_observation'), reverse_by_delta=cross_tab(data,'t_retire_delta'),
        clock_ticks_us=clock['units_us'], paired_return_events=clock['dual_returns'],
        deadline_from_program_group=clock['deadline_from_program_group'],
        phase_from_retire_group=Counter(r['t_retire_phase_ticks'] for r in data if r['t_ticket'] is not None),
        overlap_by_t_rx=cross_tab(data[lo:hi+1],'t_rx_class'),
        credit=dict(t_free=ledger['free'], t_collected=ledger['collected'], g_free=g['final_credit'],
                    g_returned=tail['raw_total']),
        scope='local controller descriptors and endpoint delivery only; no RF identity or failure cause')
    if timing:
        join_timing(report,data,raw,body,mapped,classes,program)
    return report, data


def lag_counts(rows, tag='0x8001', limit=123):
    """Count pairs on the complete local event axis. Descriptive only."""
    need(all(r['t_event']==i for i,r in enumerate(rows)), 'discontinuous event index')
    series = [x['t_rx_class']==tag for x in rows]
    def at(lag):
        left,right = series[:-lag],series[lag:]
        return dict(pairs=sum(a and b for a,b in zip(left,right)),
                    preceding=sum(left), following=sum(right), opportunities=len(left))
    return {lag:at(lag) for lag in range(1,min(limit+1,len(rows)))}


def history_intervals(points, data, anchor, period):
    """Compare guarded G counter increments only on [previous.last, current.first)."""
    comparisons, skipped = [], []
    for prev,item in zip(points,points[1:]):
        issue = item['delta_issue'] or item['mask_issue']
        if issue:
            skipped.append(dict(point=item['point'], reason=issue))
            continue
        x,y = prev['last'],item['first']
        a,b = x['event'],y['event']
        need(prev['statistics_valid'] and item['statistics_valid'] and
             0 <= a < b <= len(data) and (not comparisons or a>=comparisons[-1]['end']) and
             all(v['scheduled']==(anchor+period*v['event']) & retire.MASK for v in (x,y)),
             'G interval owner, range or nominal schedule')
        d = item['delta']
        fields(d,starts=b-a,code9=b-a,code67=0,code8=0,removed=0,insert_failed=0)
        need(d['clean']+d['bit0']+d['other']==b-a,'unclosed G interval')
        part = data[a:b]
        missing = sum(r['t_rx_class']=='0x8001' for r in part)
        accepted = sum(r['g_psn'] is not None for r in part)
        comparisons.append(dict(begin=a,end=b,g_bit0=d['bit0'],t_8001=missing,
                                g_clean_nonempty=d['clean_nonempty'],g_callbacks=accepted,
                                counts_agree=d['bit0']==missing and d['clean_nonempty']==accepted))
    return dict(covered=sum(i['end']-i['begin'] for i in comparisons),
                counters={k:sum(i[k] for i in comparisons)
                          for k in ('g_bit0','t_8001','g_clean_nonempty','g_callbacks')},
                compared=comparisons,skipped=skipped,
                scope='Adjacent guarded counts only. No event-level G bit assignment.')


def join_timing(report, data, raw, body, mapped, classes, program):
    """Add only recorded T callbacks and clocks. Never fill gaps with predicted ramp values."""
    fields(body,window_verified=True,trial=observer.BMIC.name,media_pass=None)
    fields(body['fangge_checks'],callbacks=False,consumption=False)
    fields(body['ws63_checks'],callbacks=False,consumption=False)
    trace = query_rx_map.join(raw,body,mapped,classes)
    need(trace['unknown'] is None and trace['event_ramp'], 'incomplete callback map')
    delivered = dict(trace['event_ramp'])
    fields(trace['peer'],received_source_indices=sorted(delivered.values()))
    tx = body['tx_selection']
    scope = dict(parent=tx['scope']['parent'],source=tx['scope']['generation'],
                 epoch=tx['epoch'],handle=tx['handle'])
    first = tx_flush_first.decode_first(raw,dict(scope=scope,rows=program))
    need(first['status']=='observed', 'incomplete first clock coverage')
    played = set(body['fangge']['sink_indices'])
    received = set(body['fangge']['rx_indices'])
    for row in data:
        e,ticket = row['t_event'],row['t_ticket']
        frame = delivered.get(e)
        need((frame is not None)==(row['t_rx_class']=='clean_nonzero') and
             (frame is None or frame==row['g_index_if_fixed_offset']), 'unmatched T callback')
        row.update(t_callback_ramp=frame, g_consumed=None, first_clock_event=None,
                   first_phase_ticks=None, first_minus_deadline_ticks=None,
                   first_to_retire_ticks=None, first_against_deadline=None)
        if ticket is None:
            continue
        x = first['by_ticket'][ticket]
        fields(x,event=e,retire_event=e+row['t_retire_delta'])
        phase = retire.relative_tick(x['first_adjusted'],mapped['anchor']+e*mapped['group_ticks'])
        row.update(g_consumed=ticket-1 in played, first_clock_event=x['first_event'],
                   first_phase_ticks=phase, first_minus_deadline_ticks=x['first_minus_deadline_ticks'],
                   first_to_retire_ticks=x['first_to_retire_ticks'],
                   first_against_deadline='before' if x['first_minus_deadline_ticks']<0 else 'due_or_later')
    del report['original_gate']  # v8 abort field has no corresponding failure in v9.
    report.update(version=2, trial=body['trial'], inputs_sha256=TIMING_SEAL,
                  window_verified=body['window_verified'],plan_sha256=body['plan_sha256'],
                  original_media_pass=body['media_pass'],
                  member_intervals=history_intervals(body['member_history']['points'],data,
                                                     mapped['anchor'],mapped['group_ticks']),
                  first_clock=first['counts'], reverse_by_first=cross_tab(data,'first_against_deadline'),
                  reverse_by_first_tick=cross_tab(data,'first_phase_ticks'),
                  reverse_by_first_delta=cross_tab(data,'first_minus_deadline_ticks'),
                  reverse_by_age=cross_tab(data,'first_to_retire_ticks'),
                  first_scope='Adjusted local flush clock, no proof of queue head, TX, ACK or air time')
    report['g_to_t'].update(callback_origin=trace['local']['sequence_base'],
                            missing_source_indices=trace['peer']['missing_source_indices'],
                            per_gap_source_assignment='absent in callback bitmap, local event from stable sequence offset')
    report['t_to_g'].update(callback_not_consumed=sorted(received-played),
                            late=body['fangge']['late'],peak_late_us=body['fangge']['peak_late_us'],
                            callback_pcm_bytes=PAYLOAD*len(received))


def timing_replay():
    """Only the pinned timing run. No hardware stage, no new trial or pass decision."""
    trial = observer.BMIC
    _inventory(trial,TIMING_SEAL,143)
    _inventory(observer.bmic.SETUP,TIMING_SETUP,40)
    observer.operation(trial,'check')
    body = observer.operation(trial,'decode')
    uart,off,quiet = observer.t_window(trial)
    need(quiet=='connected_then_disconnected','missing T exit')
    raw = uart[off:]
    return summarize(raw, body, replay_window(raw,get(trial/'plan.json')), timing=True)


def replay():
    _inventory(exit_check.T, WINDOW_SEAL, 144)
    _inventory(exit_check.w.INPUT_SETUP, SETUP_SEAL, 30)
    fields(exit_check.verify(), snapshot_verified=True, g_parent_down=True,
           original_window_gate=False, decode_error=None)
    uart = read(exit_check.T/'observe/23121309.uart.bin')
    off = get(exit_check.T/'observe/result.json')['reset_boundary']['offset']
    raw = uart[off:]
    plan = get(exit_check.T/'plan.json')

    def fetch(name):
        return read(exit_check.G/(name+'.bin'))

    body = analyse(fetch, raw, ac2=True)
    body.update(early_owner.observe_peer(fetch,raw,body,body))
    body['rx_labels'] = bind_labels(uart,off,plan,body.get('tx_selection'))
    return summarize(raw,body,replay_window(raw,plan))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--events', action='store_true', help='write CSV instead of JSON to stdout')
    parser.add_argument('--timing',action='store_true',help='v9 first flush and full callback map')
    parser.add_argument('--lags',action='store_true',help='local error pairs at lags 1..123')
    args = parser.parse_args()
    if args.events and args.lags:
        parser.error('choose either CSV events or lag pairs')
    report, rows = timing_replay() if args.timing else replay()
    if args.lags:
        report = dict(trial=report['trial'],inputs_sha256=report['inputs_sha256'],
                      local_events=len(rows),group_period_us=PERIOD,scope='exploratory, no RF attribution',
                      by_signature={key:lag_counts(rows,key) for key in ('0x8001','0x8008')})
    if args.events:
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    else:
        print(json.dumps(report, indent=2))
