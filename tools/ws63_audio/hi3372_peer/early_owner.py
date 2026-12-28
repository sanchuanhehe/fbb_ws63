"""Offline EO01, for one pinned G image, member and parked capture.

The caller supplies the same binding, decoded member_history, RX lead and
endpoint as the legacy diagnostics. No changes to their verdicts. Times are
on the G task clock. No T event number or packet is inferred here.
"""
import hashlib
import struct

import member_history as h

HEADER = struct.Struct('<8I')
QUEUE = struct.Struct('<HBB')
STRIDE = h.STRIDE + 2*QUEUE.size
LIMIT = 8
SIZE = HEADER.size + LIMIT*STRIDE
PERIOD = 10000
FAULTS = ('code67', 'removed', 'code8', 'insert_failed')
COUNTERS = h.RX + h.EVENTS + ('insert_failed',)
SCOPE = ('G member statistics only. +152 counts clean nonzero lengths, +428 is the last one. '
         'clean_empty is the count difference only. Missing samples cannot exclude traffic. '
         '+154 bypasses the list, +156 is a subset of +158. A stored mask supplies neither '
         'length nor rejection cause. +178 precedes DONE filtering and +369 is instantaneous. '
         'No TXPD selection, RF identity, MIC verdict, ACK or application delivery.')


def _anchor(gen, conn, member, binding, history, lead, fg):
    expected = dict(g_generation=gen, g_connection=1, g_local_group=0, g_handle=0xa2,
                    external_set=8, label=0, member_slot=0)
    if (not gen or (conn, member) != (1, 0xa2) or
            any(type(binding.get(k)) is not int or binding[k] != v for k, v in expected.items()) or
            type(binding.get('instant')) is not int or not 0 <= binding['instant'] <= h.MASK or
            any((r['generation'], r['conn'], r['member']) != (gen, conn, member) for r in (lead, fg)) or
            history['generation'] != gen or not 0 < history['used'] == len(history['points']) <= h.LIMIT or
            not 0 < lead['begin'] or lead['due'] != lead['begin'] + 400000):
        raise ValueError('unbound early owner')
    a = history['points'][0]
    if (history['bound'] is True and a['point'] == 0 and a['owner_valid'] == 1 and
            a['statistics_valid'] is True and a['first'] == a['last'] and a['accepted'] == 0 and
            a['first']['scheduled'] == (binding['instant'] + a['first']['event']*80) & h.MASK and
            lead['begin'] <= a['begin_us'] <= a['end_us'] < lead['due']):
        return a
    return None


def _timing(p, anchor, lead, fg):
    i, begin, end = p['point'], p['begin_us'], p['end_us']
    if not anchor:
        return 'unusable history anchor'
    if not anchor['end_us'] <= begin < end:
        return 'time order'
    due = lead['due']
    if i < 6:
        at = anchor['begin_us'] + (i+2)*PERIOD
        if p['accepted'] or not at <= begin < at+5000 or end >= at+5000:
            return 'outside RX-first window'
    else:
        n, tx = i-3, fg['tx_indices']
        # The hardware gate checks generated == accepted at entry. A skipped
        # generation still advances the absolute deadline in the source loop.
        if (p['accepted'] != n or not lead['complete'] or fg['source_begin'] != due or
                not n <= len(tx) == fg['accepted'] <= fg['generated'] <= 300 or
                any(type(v) is not int or not 0 <= v < 300 for v in tx) or tx != sorted(set(tx)) or
                not due <= fg['first_generated'] <= begin < end <= fg['source_end'] or
                (fg['first_generated']-due)//PERIOD != tx[0]):
            return 'source or acceptance mismatch'
        index = tx[n-1]
        p['source_index'] = index
        due += (index+1)*PERIOD
        if begin < due-PERIOD:
            return 'before accepted source period'
    p['deadline_us'] = due
    # The entry clock was read before the saved begin. If the 5 ms margin
    # cannot be corroborated from begin, keep the raw sample only.
    if due-begin < 5000 or due-end < 2000:
        return 'unconfirmed entry or end margin'
    return None


def _consistent(a, b):
    """Same-window cumulative statistics, without recovering events across gaps."""
    d = {k: b[k]-a[k] for k in COUNTERS}
    return (a['event'] <= b['event'] and min(d.values()) >= 0 and h._subsets(d) and
            (d['clean_nonempty'] > 0 or a['last_nonzero'] == b['last_nonzero']))


def _snapshot(p, anchor, binding, history):
    x, q = p['first'], p['queue_first']
    if x != p['last'] or q != p['queue_last']:
        return 'different reads'
    a = anchor['last']
    if (x['scheduled'] != (binding['instant'] + x['event']*80) & h.MASK or
            x['window'] != a['window'] or x['route'] != a['route'] or x['event'] < a['event']):
        return 'schedule, window or route'
    if (x['event'] != x['code9'] or x['starts']-x['code9'] not in (0, 1) or
            x['clean'] + x['bit0'] + x['other'] > x['starts'] or
            not h._subsets(x) or bool(x['clean_nonempty']) != bool(x['last_nonzero']) or
            x['last_nonzero'] > 0x1fff-4 or q['heads'] > x['starts'] or
            x['cursor'] >= 16 or x['cursor'] > x['other']+1):
        return 'counter, length or cursor'
    # The 80 ms owner shares this task. Stable legacy samples can rule out
    # inconsistent epochs, but never stand in for an unobserved EO01 slot.
    for old in history['points']:
        if not old['statistics_valid']:
            continue
        y = old['first']
        if y['window'] != x['window'] or y['route'] != x['route']:
            continue
        if old['end_us'] <= p['begin_us']:
            compatible = old['accepted'] <= p['accepted'] and _consistent(y, x)
        elif p['end_us'] <= old['begin_us']:
            compatible = p['accepted'] <= old['accepted'] and _consistent(x, y)
        else:
            compatible = False
        if not compatible:
            return 'legacy history conflict'
    return None


def _closed(x):
    return (x['event'] == x['starts'] == x['code9'] == x['clean'] + x['bit0'] + x['other']
            and not any(x[k] for k in FAULTS))


def _interval(prev, p):
    """Only adjacent slots in the same phase. Keep unassigned deltas separate."""
    if not prev['statistics_valid'] or not p['statistics_valid']:
        return 'unusable endpoint'
    if p['begin_us'] < prev['end_us']:
        return 'overlapping samples'
    x, y = prev['last'], p['first']
    step = y['event'] - x['event']
    d = {k: y[k]-x[k] for k in COUNTERS}
    heads = p['queue_first']['heads']-prev['queue_last']['heads']
    p.update(event_advance=step, observed_delta=d, observed_heads_delta=heads)
    if (step != 1 or ((y['scheduled']-x['scheduled']) & h.MASK) != 80 or
            (p['point'] == 7 and p['source_index'] != prev['source_index']+1)):
        return 'not one consecutive event or source period'
    if not (_consistent(x, y) and 0 <= heads <= 1 and _closed(x) and _closed(y)):
        return 'open event, discontinuity or accounting gap'
    rows, reason = h._committed(x, y, d)
    # A list cursor can be ahead of the store. Do not turn the last slot
    # into a mask, even for a single +158 increment.
    p.update(counts_delta=h._counts(d), nonempty_head_delta=heads,
             committed=rows, mask_issue=reason, unresolved_other=d['other']-len(rows),
             event_if_serial=x['event'])
    if d['other']:
        p['classification'] = 'rejected_other'
    elif d['bit0']:
        p['classification'] = 'rejected_bit0'
    elif d['clean_nonempty']:
        p['classification'] = 'clean_nonempty'
    else:
        p['classification'] = 'clean_no_nonempty_increment'
    return None


def early_owner(raw, binding, history, lead, fg):
    """Decode a fixed EO01 object without inferring coverage across gaps."""
    if len(raw) != SIZE:
        raise ValueError('early owner extent')
    magic, version, size, gen, conn, member, attempted, invalid = HEADER.unpack_from(raw)
    anchor = None
    if any(raw):
        if ((magic, version, size) != (0x31304f45, 1, SIZE) or
                not 0 < attempted < 1 << LIMIT or invalid & ~attempted):
            raise ValueError('early owner header or bitmaps')
        anchor = _anchor(gen, conn, member, binding, history, lead, fg)
    points = []
    for i in range(LIMIT):
        off = HEADER.size + i*STRIDE
        used = bool(attempted & (1 << i))
        if not used and any(raw[off:off+STRIDE]):
            raise ValueError('unattempted early owner slot')
        begin, end, accepted, valid = h.POINT.unpack_from(raw, off)
        if used and valid != int(not (invalid & (1 << i))):
            raise ValueError('inconsistent early owner validity')
        reads = [h._read(raw, off+h.POINT.size+j*h.READ.size) for j in (0, 1)]
        queues = []
        for j in (0, 1):
            heads, depth, reserved = QUEUE.unpack_from(raw, off+h.STRIDE+j*QUEUE.size)
            if reserved:
                raise ValueError('early owner reserved byte')
            queues.append(dict(heads=heads, depth=depth))
        p = dict(point=i, attempted=used, begin_us=begin, end_us=end, accepted=accepted,
                 owner_valid=valid, first=reads[0], last=reads[1], queue_first=queues[0],
                 queue_last=queues[1], source_index=None, deadline_us=None, counts=None,
                 event_advance=None, observed_delta=None, observed_heads_delta=None,
                 counts_delta=None, nonempty_head_delta=None, classification=None,
                 committed=[], mask_issue='no usable interval', unresolved_other=None,
                 event_if_serial=None)
        if not used:
            issue = 'not sampled'
        elif not valid:
            issue = 'owner or guard invalid'
        else:
            issue = _timing(p, anchor, lead, fg) or _snapshot(p, anchor, binding, history)
        p.update(statistics_valid=issue is None, statistics_issue=issue)
        if not issue:
            p['counts'] = h._counts(p['first'])
        p['delta_issue'] = 'phase baseline' if i in (0, 6) else _interval(points[-1], p)
        points.append(p)
    stable = [p for p in points if p['statistics_valid']]
    intervals = [p for p in points if p['delta_issue'] is None]
    return dict(sha256=hashlib.sha256(raw).hexdigest(), initialized=bool(attempted),
                version=version, generation=gen, conn=conn, member=member, bound=bool(anchor),
                attempted=attempted, invalid=invalid, missing=0xff ^ attempted, points=points,
                stable_points=len(stable), usable_intervals=len(intervals),
                clean_nonempty_observed=any(p['first']['clean_nonempty'] for p in stable) if stable else None,
                unresolved_other=sum(p['unresolved_other'] for p in intervals) if intervals else None,
                interval_coverage=len(intervals) == 6 and all(p['mask_issue'] is None for p in intervals),
                scope=SCOPE + ' Only five RX-first pairs and one source pair. event_if_serial '
                      'assumes ordered START and completion with no reset or pending event.')


def observe_peer(fetch, uart, local, joined):
    """Attach the two optional G diagnostics to a single, verified AC2 window.

    fetch is the parked object reader, uart is the selected post-reset slice.
    Pass local_media(fetch) and join_media(fetch, uart, local, ac2=True), or
    their combined analyse result. Never transfer a media verdict here.
    """
    import ac2_evidence
    import auth_choice
    import media_evidence as m
    import member_events
    from member_queue import PREFIX

    errors, records, raw = {}, {}, {}
    out = dict(member_events=None, early_owner=None, peer_errors=errors, peer_records=records)
    failures = (OSError, ValueError, KeyError, IndexError, TypeError, struct.error)
    for key, size in (('member_events', member_events.SIZE), ('early_owner', SIZE)):
        try:
            data = fetch(key.replace('_', '-'))
            if not isinstance(data, (bytes, bytearray)):
                raise TypeError('expected bytes')
            records[key] = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                                all_zero=not any(data))
            if len(data) != size:
                errors[key] = 'unexpected extent'
            elif key == 'early_owner' and records[key]['all_zero']:
                out[key] = early_owner(data, None, None, None, None)
            else:
                raw[key] = bytes(data)
        except failures as exc:
            errors[key] = 'unavailable record (%s)' % type(exc).__name__
    if not raw:
        return out
    if not isinstance(uart, (bytes, bytearray)) or not local or not joined:
        errors['binding'] = 'missing paired window'
        return out

    # join_media omits the public B2 wire. Re-obtain it inside the original
    # typed parser only. Do not return that wire or the source UART.
    try:
        report, control, _, plan, sync = m.paired_media(fetch, uart)
        choice = ac2_evidence.require_ac2_selected(uart)
        binding = report['binding']
        prefix, suffix = auth_choice.split_history(fetch('member-history'), 1)
        fg = local['fangge']
        public = {k: v for k, v in binding.items() if k not in ('peer', 'b2')}
        owner = (plan['parent'], plan['child'], binding['t_acb'], plan['handle'])
        if (not control['protected'] or public != joined['binding'] or tuple(joined['owner']) != owner or
                (choice['generation'], choice['acb']) != (owner[0], owner[2]) or
                fg != report['fangge']['endpoint'] or local['paths'] != report['fangge']['paths']):
            errors['binding'] = 'different protected member, endpoint or installation'
            return out
    except failures as exc:
        errors['binding'] = 'unavailable protected member context (%s)' % type(exc).__name__
        return out

    if 'member_events' in raw:
        try:
            first = m.first_tx_icb(fetch('first-tx-icb'), local['paths'])
            auth = auth_choice.member_auth(suffix, m.decode_services(fetch('services')), binding,
                                           joined['group_install'], joined['member_counters'],
                                           joined['member_queue'], first)
            if auth != joined['member_auth'] or first != local['first_tx_icb']:
                errors['member_events'] = 'different G indication or first A4'
            else:
                out['member_events'] = member_events.member_events(
                    raw['member_events'], binding, control, auth, choice, first, version=1)
        except failures as exc:
            errors['member_events'] = 'control evidence unavailable (%s)' % type(exc).__name__
    if 'early_owner' in raw:
        try:
            lead = m.rx_lead(fetch('rx-lead'), fg)
            group = m.group_install_points(fetch('install-check'), binding, lead, fg, sync)
            history = h.member_history(prefix[:PREFIX], binding, group, lead, fg)
            if (lead != joined['rx_lead'] or group != joined['group_install'] or
                    history != joined['member_history']):
                errors['early_owner'] = 'different G lead, installation or member history'
            else:
                out['early_owner'] = early_owner(raw['early_owner'], binding, history, lead, fg)
        except failures as exc:
            errors['early_owner'] = 'owner evidence unavailable (%s)' % type(exc).__name__
    return out
