"""PH01 local G observations. Supply the same verified _windows pair and binding.
No file access, gate override, RF inference or synthetic completion.
"""
from hashlib import sha256
from struct import Struct

from media_evidence import systick_origin
from tx_handoff_restart import check_second_psn

HEADER = Struct('<4IQ4H')
SAMPLE = Struct('<QQ3I2H')
POINT = Struct('<5Q2I')
QUEUE = Struct('<3I3H2B')
POSITIONS = (1, 9, 250, 270, 290)
STRIDE = POINT.size + 2*QUEUE.size
OFFSET = HEADER.size + 2*SAMPLE.size
SIZE = OFFSET + len(POSITIONS)*STRIDE
MASK = (1 << 30)-1
PERIOD = 10000


def _need(ok, reason):
    if not ok:
        raise ValueError('PH01 '+reason)


def _check(row, **expected):
    for name, value in expected.items():
        _need(type(row.get(name)) is type(value) and row[name] == value, 'crossed '+name)


def _tick(t, hz):
    value = systick_origin(t, hz) if type(t) is int and t > 0 else None
    _need(value is not None, 'unrepresentable SysTick')
    return value


def _axes(j, b, projection):
    g = j['g']
    _need(b == j['association']['binding'], 'different binding')
    _check(b, g_generation=1, g_connection=1, g_handle=162, g_local_group=0,
           external_set=8, member_slot=0, label=0, t_acb=0)
    _check(j['association'], protected=True, labels=True, t_install=True, b2_queue=True)
    _check(j['binding'], g_member_linked=True, g_paths_installed=True)
    _check(g, assigned=True, ordered=True)
    instant, clock = b['instant'], g['media_clock']
    _need(type(instant) is int and 0 <= instant <= MASK, 'invalid B2 instant')
    _check(j['t']['start_scope'], instant=instant)
    _check(clock, consistent=True, generation=b['g_generation'])
    hz = clock['hz']
    _need(type(hz) is int and 33185 <= hz <= 34161, 'clock scale')
    origins = []
    _need(len(g['windows']) == len(j['windows']) == 2, 'expected two windows')
    for i, (w, joint) in enumerate(zip(g['windows'], j['windows'])):
        f, lead, src = w['fangge'], w['rx_lead'], joint['g_to_t']['source']
        _check(joint['control'], paired=True, g_start=True, g_stop=True, g_window=i+1, t_generation=i+1)
        _check(w['checks'], same_owner=True, start_reply=True, source_order=True)
        _check(f, linked=1, bound=1, reply=1, streaming=3)
        for r in (f, lead, w['boundary']['identity']):
            _check(r, generation=b['g_generation'], conn=b['g_connection'], member=b['g_handle'])
        _check(w['boundary']['identity'], set=8, slot=0)
        linked = w['boundary']['samples']['source_linked']['observed_us']
        for t in (linked, lead['begin'], lead['observed'], f['first_generated']):
            _tick(t, hz)
        _check(lead, complete=True, opened=1, due=lead['begin']+400000)
        _check(src, lead_gate=True, rx_lead_us=400000, origin_us=lead['due'],
               first_us=f['first_generated'], host_hci_a4_match=True)
        _need(linked <= lead['begin'] and f['source_begin'] == lead['due'] <= lead['observed']
              <= f['first_generated'] < lead['due']+PERIOD and f['tx_indices'] == src['sdk_indices']
              == src['returned_a4_indices'], 'lead or SDK/Host/A4 mismatch')
        origins.append(f['source_begin'])
    _check(j['windows'][0]['g_to_t']['source'], psn_base=0)
    _check(g['checks'], first_tx_handoff=True, order_observed=True)
    psn = j['windows'][1]['g_to_t']['source']['psn_base']
    check_second_psn(psn)
    gap = origins[1]-origins[0]
    residual = gap-(psn-1)*PERIOD
    _need(gap > 0 and abs(residual) < 2*PERIOD, 'retained source interval')
    second = dict(first_origin_us=origins[0], origin_us=origins[1], gap_us=gap, residual_us=residual,
                  psn=psn, anchor=None, first_unseen_start=None,
                  index0_target=None, slot_projection_checked=None)
    if projection is not None:
        p = projection
        _check(p, instant=instant, source_delta_us=gap, residual_us=residual, second_psn=psn)
        a, epoch, phase, paired, active = (p[k] for k in
             ('anchor','epoch','window_phase_ticks','paired_ends','start_seen'))
        _need(all(type(v) is int and v >= 0 for v in (a,epoch,phase,paired,active))
              and phase < 80 and active <= 1 and paired < 65536 and (a+psn-1)*80 < 1<<29,
              'RS01 statistics')
        u = epoch+paired+int(epoch != 0)+active
        _check(p, first_unseen_start=u, index0_target=u+1)
        _need(a+psn == u+1, 'RS01 anchor')
        second.update(anchor=a, first_unseen_start=u, index0_target=u+1, slot_projection_checked=True)
    return hz, second


def _edge(raw, result, j, instant, hz):
    first = j['g']['windows'][0]
    clock, lead = j['g']['media_clock'], first['rx_lead']
    entered = result['entered_us']
    _tick(clock['request_us'], hz)
    _tick(entered, hz)
    _need(max(clock['request_us'], first['boundary']['samples']['source_linked']['observed_us'])
          <= entered, 'preparation before START')
    _need(2 <= result['attempts'] <= 16 and result['skips'] <= result['attempts']-2,
          'edge attempts')
    pair = []
    for i in (0,1):
        start, end, event, scheduled, window, starts, ends = SAMPLE.unpack_from(raw, HEADER.size+i*SAMPLE.size)
        lo, hi = _tick(start, hz), _tick(end, hz)
        _need(entered <= start < end <= entered+14000 and end-start < 2000, 'read duration')
        _need(0 < event == ends < 65534 and starts-ends in (0,1) and
              0 < window <= MASK and ((window-instant)&MASK) < 80 and
              scheduled == (instant+80*event)&MASK, 'schedule or initial counters')
        pair.append(dict(begin_us=start, end_us=end, begin_tick=lo, end_tick=hi, event=event,
                         starts=starts, ends=ends, scheduled=scheduled, window=window))
    old, new = pair
    width = new['end_us']-old['begin_us']
    _need(old['end_us'] <= new['begin_us'] and new['end_us'] == lead['begin'] and width <= 4000 and
          old['window'] == new['window'] and 0 <= new['event']-old['event'] <= 2 and
          new['starts'] == old['starts']+1, 'no bounded START edge')
    # SysTick truncation is bounded on the fixed local scale only. Allow a
    # whole tick at either edge. BT START count visibility can lag the radio.
    tick = (1000000+hz-1)//hz
    first_event = new['starts']-1
    rx = first['fangge']['first_callback']
    if rx:
        _tick(rx, hz)
        _need(first['boundary']['samples']['source_linked']['observed_us'] <= rx, 'unbound receive')
    return dict(old=old, next=new, first_event=first_event, nominal_due_event=first_event+40,
                prepare_us=new['end_us']-entered, edge_span_us=width, tick_ceil_us=tick,
                first_callback_from_lead_us=rx-lead['begin'] if rx else None,
                callbacks_at_gate=lead['callbacks'], consumed_at_gate=lead['consumed'],
                visibility_bracket_us=[old['begin_us']-tick, new['end_us']+tick],
                bracket_bound_us=width+2*tick, lead_begin_us=lead['begin'], due_us=lead['due'],
                observed_us=lead['observed'], slip_us=lead['observed']-lead['due'])


def _queue(raw, off, previous, latest):
    event, group, target, starts, ends, heads, depth, valid = QUEUE.unpack_from(raw, off)
    _need(valid in (0,1), 'queue validity')
    d = dict(valid=bool(valid), event=event, group=group, raw_target=target,
             starts=starts, ends=ends, heads=heads, depth=depth, issue=None,
             group_minus_event=None, first_unseen_start=None, target_minus_event=None,
             target_minus_unseen=None, latest_target=latest, matches_latest=None)
    if not valid:
        d['issue'] = 'missing or unstable queue read'
        return d
    d['group_minus_event'] = group-event
    # These samples omit +148. Only the initial absolute counter relation
    # permits a conditional projection. Do not infer reset times or repair it.
    if (not 0 < event == ends < 65534 or starts-ends not in (0,1) or heads > starts or
            any(d[k] < previous[k] for k in ('event','starts','ends','heads'))):
        d['issue'] = 'statistics reset, discontinuity or unpaired counters'
        return d
    d['first_unseen_start'] = event+starts-ends
    if latest is not None and target < 1<<31:
        d.update(target_minus_event=target-event, target_minus_unseen=target-d['first_unseen_start'],
                 matches_latest=target == latest)
    return d


def _positions(raw, out, j, hz):
    f = j['g']['windows'][0]['fangge']
    base, first = f['source_begin'], j['g']['first_tx_icb']
    anchor = out['second']['anchor']
    seen = dict(out['edge']['next'], heads=0)
    prev, last = base, 0
    for k, n in enumerate(POSITIONS):
        off = OFFSET+k*STRIDE
        if not any(raw[off:off+STRIDE]):
            out['points'].append(dict(n=n, observed=False, pre=None, post=None))
            out['issues'].append(f'n{n} missing')
            continue
        gen, submit, returned, end, consume, count, accepted = POINT.unpack_from(raw, off)
        deadline = base+n*PERIOD
        _need(count == n and accepted in (0,1) and bool(accepted) == (n-1 in f['tx_indices']),
              'wrong position or G acceptance')
        for t in (gen,submit,returned,end):
            _tick(t,hz)
        _need(max(prev,deadline-PERIOD) <= gen <= submit < deadline and
              submit <= returned <= end <= f['source_end'], 'submit chronology')
        if n == 1:
            _check(first, psn=0, generation=f['generation'], conn=1, member=162, returned=1)
            # SDK acceptance and A4 entry are separate task observations.
            _tick(first['observed_us'], hz)
            _need(gen == f['first_generated'] and submit <= first['observed_us'] <= f['source_end'],
                  'first A4 chronology')
        if consume:
            _tick(consume,hz)
            _need(f['first_callback'] and f['first_callback']+60000 <= consume <= f['last_consume'],
                  'sink clock')
        _need(last <= consume <= gen and (consume or not j['g']['windows'][0]['rx_lead']['consumed']),
              'sink chronology')
        prev, last = end, consume
        row = dict(n=n, observed=True, index=n-1, generated_us=gen, submit_us=submit,
                   returned_us=returned, end_us=end, accepted=bool(accepted), deadline_us=deadline,
                   last_consume_us=consume or None, since_consume_us=gen-consume if consume else None,
                   submit_remaining_us=deadline-submit, return_remaining_us=deadline-returned,
                   end_remaining_us=deadline-end, pre_span_us=submit-gen, call_span_us=returned-submit,
                   post_span_us=end-returned, first_a4_us=first['observed_us'] if n==1 else None,
                   a4_minus_return_us=first['observed_us']-returned if n==1 else None, delta=None)
        for i, side in enumerate(('pre','post')):
            # The first pre-submit field may contain a sentinel. A later read
            # can still show an older target even after SDK acceptance.
            limit = n-1+i
            latest = None
            if anchor is not None and limit and f['tx_indices'][:limit] == list(range(limit)):
                latest = anchor+limit-1
            z = row[side] = _queue(raw, off+POINT.size+i*QUEUE.size, seen, latest)
            if z['issue']:
                out['issues'].append(f'n{n} {side}: '+z['issue'])
            else:
                seen = z
        l, r = row['pre'], row['post']
        if not l['issue'] and not r['issue']:
            row['delta'] = {key:r[key]-l[key] for key in ('event','group','starts','ends','heads','depth')}
        out['points'].append(row)


def read_origin(raw, j, *, binding, projection=None):
    """Use _windows(fetch,uart,assoc)'s j and optionally its report['projection'].
    Unstable reads stay local. False input identity or impossible clocks raise.
    """
    _need(type(raw) in (bytes,bytearray) and len(raw) == SIZE, 'extent')
    try:
        hz, second = _axes(j, binding, projection)
        magic, gen, status, attempts, entered, conn, member, skips, pad = HEADER.unpack_from(raw)
        out = dict(observed=bool(any(raw)), status=status, entered_us=entered, attempts=attempts,
                   skips=skips, edge=None, points=[], second=second, issues=[], rf=None,
                   sha256=sha256(raw).hexdigest(), hz=hz,
                   scope='Local START-count visibility and queue snapshots only. No TXPD, expiry or RF verdict.')
        if not out['observed']:
            out['issues'].append('no PH01 record')
            return out
        _need(magic == 0x31304850 and not pad and 1 <= status <= 6 and attempts <= 16
              and skips <= attempts, 'header')
        _check(binding,g_generation=gen,g_connection=conn,g_handle=member)
        if status != 5:
            _need(not any(raw[OFFSET:]), 'positions without an edge')
            out['issues'].append('no verified START edge')
            return out
        e = out['edge'] = _edge(raw, out, j, binding['instant'], hz)
        e['anchor_minus_nominal'] = (None if second['anchor'] is None else
                                     second['anchor']-e['nominal_due_event'])
        _positions(raw,out,j,hz)
        return out
    except (TypeError, KeyError, AttributeError, IndexError) as exc:
        raise ValueError('PH01 missing or invalid companion') from exc
