"""Offline RS01 two-START accounting. No device actions and no change to the frozen verdict."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boot_ab_events as boot
import retained_schedule
import restart_slots_window as trial
import rq01_retirement as retire
from media_observe import fields, need, sha

REVIEW = '5c3329d77590188932366d651f0962036e839f5676611a5577c1a7d4b0be0f2e'
N = boot.N


def receive_axis(prefix, census, span, windows):
    """Position only retained RXPDs. Check the two distinct PCM ramp maps against them."""
    need(len(windows) == 2, 'not a restart pair')
    ids, axes = [], []
    for i, w in enumerate(windows):
        m, count = w['map'], w['rx']['received']
        fields(m['row'], generation=i+1, rx=count, changes=0, outside=0, dup=0, reorder=0, fault=0)
        base = m['sequence_base']
        pts = m['t_seq_by_ramp']
        need(count and type(base) is int and 0 <= base <= census['descriptors']-N
             and (not axes or base >= axes[-1]['end_exclusive'])
             and len(pts) == count and [k for k,_ in pts] == m['t_indices']
             and all(type(k) is int and 0 <= k < N and e == base+k for k,e in pts),
             'unproven, overlapping or nonuniform T source intervals')
        ids.extend(e for _,e in pts)
        axes.append(span(base,base+N))
    need(ids == sorted(set(ids)) and len(ids) == census['total']['clean_nonzero']
         and [e for e in ids if e < len(prefix)] == [e for e,c in enumerate(prefix) if c == 'clean_nonzero'],
         'T ramp receipts differ from clean nonempty coverage')
    return axes


def classify(tickets):
    """Same event only. A match uses a checked PCM index and received DLI, never a time guess."""
    def group(rows):
        seen = [r for r in rows if r['g_dli'] is not None]
        missed = [r['event'] for r in rows if r['g_dli'] is None]
        rx = Counter(r['t_rx_prefix'] for r in rows if r['t_rx_prefix'] is not None)
        return dict(count=len(rows), received=len(seen), consumed=sum(r['g_consumed'] for r in seen),
                    absent=missed, head_self=sum(r['head']=='self' for r in rows),
                    observed_rx=dict(rx), unknown_rx=len(rows)-sum(rx.values()))
    need(all(type(r['retire_delta']) is int and r['retire_delta'] >= 0 and
             (r['g_dli'] == r['event'] or (r['g_dli'] is None and not r['g_consumed']))
             for r in tickets), 'unbound T retirement or G RX')
    return dict(same=group([r for r in tickets if not r['retire_delta']]),
                cross=group([r for r in tickets if r['retire_delta']]))


def queue_windows(queue, binding):
    # Invalid observations in one segment must not be silently repaired by the next.
    need([w['number'] for w in queue['windows']] == [1,2], 'queue generation order')
    left,right = queue['windows']
    need(left['generation'] == right['generation'] == binding['g_generation'] and
         left['source_end'] < right['source_begin'], 'different G owner or overlapping STARTs')
    out = []
    for w in queue['windows']:
        try:
            projection = retained_schedule.project(w,binding['instant'])
            out.append(dict(number=w['number'], projection=projection, issue=None))
        except ValueError as exc:
            out.append(dict(number=w['number'], projection=None, issue=str(exc), original=w['issue']))
    return out


def direction(src, rx, *, fangge_tx):
    submitted = src['accepted' if fangge_tx else 'submitted']
    valid = rx['received' if fangge_tx else 'valid']
    need(src['generated'] == submitted == N and not src['rejected'] and
         0 <= rx['valid_consumed'] <= valid <= N, 'not a full source window')
    return dict(generated=N, submitted=submitted, elapsed_us=src['source_elapsed_us'],
                first_to_last_us=src['actual_source_span_us'], valid=valid, missing=N-valid,
                bad=rx['bad_rx' if fangge_tx else 'invalid'], consumed=rx['valid_consumed'],
                zero=rx['zero'], bad_consume=rx['bad_consume'],
                cancel=rx['cancel_after' if fangge_tx else 'cancelled'])


def summarize(result, raw):
    j = result['joint']
    a,t,g = j['association'],j['t'],j['g']
    b = a['binding']
    need(result['verified'] and not result['issue'] and not j['review_errors'] and
         all(a[k] for k in ('protected','t_install','b2_queue','labels','g_group_removed'))
         and all(a['first_map_checks'].values()) and j['rq01_supplement']['normal_transaction']
         and all(j['binding'][k] for k in ('control_pair','g_member_linked','g_paths_installed'))
         and t == retire.q.read_t(raw) and t['complete'] and t['quiet'] and j['t_data_validated']
         and t['retire_track']['complete'] and t['start_scope']['instant'] == b['instant'],
         'missing protected association, reciprocal evidence or two-stop T exit')
    native = retire.review.rx_summary(raw)
    need(native == j['native_rx'], 'changed RX observations')
    prefix,span,census = retire._coverage(raw,native)
    n = native['clean_nonempty']
    retire.q._one(raw,'RX_IDENTITY_SCOPE',generation=1,seen=n,derived=n,mapped=n,event_match=n,
                  sed_match=n,invalid=0,clock_errors=0,saturated=0,origin=0)
    ranges = receive_axis(prefix,census,span,t['windows'])
    boot._spec()
    series = boot._series([c.startswith('0x8001/') for c in prefix] + [None]*census['unretained'])
    queue = queue_windows(j['restart_queue'],b)
    windows = []
    track = t['retire_track']['rows']
    need(len(track) == 2*N, 'not two complete T return ledgers')
    for i,(gw,tw,pair,slots,axis) in enumerate(zip(g['windows'],t['windows'],j['windows'],
                                                  j['slot_mapping']['windows'],ranges,strict=True)):
        fields(slots, psn_base=result['projection']['second_psn'] if i else 0,
               transport_match=True, installation_psns=True, receiver_subset=True)
        fields(pair['control'], paired=True, g_start=True, g_stop=True, t_generation=i+1)
        rows = [r for r in track if r['generation']==i+1]
        need(len(rows) == N, 'wrong T generation split')
        fields(tw['tx'], unconfirmed=N, credits=2, tx_used=0, credit_errors=0)
        dst = pair['t_to_g']['receiver']
        bound = retire._window(i,gw,tw,dst,rows,prefix,span,b)
        source = retire.review.pair._t_source(i,t,tw,True)
        f = gw['fangge']
        windows.append(dict(number=i+1, psn_base=slots['psn_base'], rx_axis=axis,
            g_credit={k:f[k] if f['available'][k] else None
                      for k in ('initial_credit','stop_credit','final_credit')},
            t_credit=tw['tx']['credits'], t_duplicate=tw['map']['row']['dup'],
            g_duplicate=dst['duplicates'],
            g_to_t=direction(pair['g_to_t']['source'],tw['rx'],fangge_tx=True),
            t_to_g=direction(source,dst,fangge_tx=False), t_unconfirmed=len(rows),
            t_retirement=classify(bound['tickets']), tickets=bound['tickets']))
    return dict(windows=windows, rx=census, phase=series, queue_windows=queue,
                original_queue_issue=result['queue_issue'], original_queue_relation=j['restart_queue']['relation'],
                slot_projection=result['projection'], g_credit=g['transport']['media_completions'],
                t_credit=t['ledger']['tx'], lifecycle=j['lifecycle'],
                scope='T RX intervals assume unchanged sequence offsets. Counts outside retained RXPDs are bounded. '
                      'No inferred RF, ACK, calibrated latency, per-zero cause or acceptance.')


def review():
    path = trial.SETUP/'rs-review.json'
    need(sha(path) == REVIEW, 'changed frozen RS01 receipt')
    info,raw = trial.paired()
    need(trial.q.quiet_t(raw) is True, 'no normal T retirement')
    row,data = trial.r.extract(trial.W,'retired',info|dict(t_quiet='connected_then_disconnected'))
    fields(row, confirmed=True, g_parent_down=True)
    import restart_slots
    result = restart_slots.observe(data.__getitem__,raw)
    old = json.loads(path.read_bytes())
    need(old['plan_sha256']==info['plan_sha256'] and old['t_slice_sha256']==trial.tx.sha(raw) and
         json.loads(json.dumps(result,allow_nan=False))==old['result'], 'RS01 field replay changed')
    return dict(plan_sha256=info['plan_sha256'], review_sha256=REVIEW, **summarize(result,raw))


if __name__ == '__main__':
    need(len(sys.argv)==1, 'offline RS01 only')
    print(json.dumps(review(),sort_keys=True,indent=2,allow_nan=False))
