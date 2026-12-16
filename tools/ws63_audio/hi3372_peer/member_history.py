"""Offline G member diagnostics only, for the pinned bmic and one owned AS task.

No decision about RF, causality, application delivery, or integrity algorithm.
+154 bypasses the list. +156 is a subset of +158. Only the clean branch
calls the length getter. A mask observation has no length or packet identity.
"""
from collections import Counter
import hashlib
import struct

HEADER = struct.Struct('<II')
POINT = struct.Struct('<QQII')
READ = struct.Struct('<4I11H2B16H')
STRIDE = POINT.size + 2*READ.size
LIMIT = 44
MASK = (1 << 30)-1
RX = ('clean_nonempty', 'bit0', 'bit5', 'other', 'clean')
EVENTS = ('starts', 'code9', 'code67', 'removed', 'code8')
NAMES = ('event', 'cursor', 'scheduled', 'window') + RX + EVENTS + ('last_nonzero', 'route', 'insert_failed')


def _read(raw, off):
    v = READ.unpack_from(raw, off)
    return dict(zip(NAMES, v[:-16], strict=True), slots=list(v[-16:]))


def _counts(c):
    return dict(clean_nonempty=c['clean_nonempty'], clean_empty=c['clean']-c['clean_nonempty'],
                rejected_bit0=c['bit0'], rejected_other=c['other'], rejected_other_bit5=c['bit5'])


def _subsets(c):
    return c['clean_nonempty'] <= c['clean'] and c['bit5'] <= c['other']


def _committed(a, b, d):
    """Intersect plausible modified slots, never assume the newest one is published.

    0x3cdac updates +232 before the slot store. The sixteenth slot wraps
    at 0x3ce40. Only afterwards does 0x3d1be count +158. One in-flight
    append can exist at each edge. 0x3d1e4 clears the cursor before
    0x3d228 counts a clean frame. No event is assigned to an individual slot.
    """
    n, start, end = d['other'], a['cursor'], b['cursor']
    if start >= 16 or end >= 16 or n >= 15:
        return [], 'transient cursor or too many appends'
    if d['clean']:
        # Only the last run survives. One entry may still be pending.
        if end > n+1:
            return [], 'inconsistent reset'
        common = set(range(max(0, end-1)))
    else:
        changed = {i for i in range(16) if a['slots'][i] != b['slots'][i]}
        possible = []
        for pending in (0, 1):
            first = (start-pending) % 16
            written = {(first+i) % 16 for i in range(n)}
            next_slot = (first+n) % 16
            for ahead in (0, 1):
                # A newly cleared cursor can precede the +160 update.
                if end != (next_slot+ahead) % 16 and not (end == 0 and not ahead):
                    continue
                if changed <= (written | ({next_slot} if ahead else set())):
                    possible.append(written)
        if not possible:
            return [], 'cursor or untouched slots inconsistent'
        common = set.intersection(*possible)
    rows = [dict(slot=i, stored=b['slots'][i], branch=b['slots'][i] & 0x3b3f) for i in sorted(common)]
    if any(r['stored'] & ~0x3b7f or r['stored'] & 1 or not r['branch'] for r in rows):
        return [], 'not a committed non-bit0 mask'
    bit5 = sum(bool(r['stored'] & 32) for r in rows)
    if not bit5 <= d['bit5'] <= bit5+n-len(rows):
        return [], 'bit5 accounting disagreement'
    return rows, None if len(rows) == n else 'reset or publication ambiguity'


def _interval(prev, item):
    if not (prev['statistics_valid'] and item['statistics_valid']):
        return 'unusable endpoint'
    x, y = prev['last'], item['first']
    step = (y['event']-x['event']) % (1 << 32)
    if (not 0 < 80*step < (1 << 29) or ((y['scheduled']-x['scheduled']) & MASK) != step*80 or
            item['begin_us'] < max(prev['end_us'], prev['begin_us']+80000) or
            prev['accepted'] > item['accepted']):
        return 'timing or schedule discontinuity'
    if x['window'] != y['window'] or x['route'] != y['route']:
        return 'changed statistics window or route'
    d = {k:y[k]-x[k] for k in RX + EVENTS + ('insert_failed',)}
    if min(d.values()) < 0 or not _subsets(d) or (not d['clean_nonempty'] and
            x['last_nonzero'] != y['last_nonzero']):
        return 'counter discontinuity'
    item.update(delta=d, counts_delta=_counts(d), event_advance=step)
    if not (step == d['starts'] == d['code9'] == d['clean']+d['bit0']+d['other'] and
            not (d['code67'] or d['removed'] or d['code8'] or d['insert_failed'])):
        reason = 'event accounting gap'
        rows = []
    else:
        rows, reason = _committed(x, y, d)
    item.update(committed=rows, mask_issue=reason, unresolved_other=d['other']-len(rows))
    return None


def possible_appends(before, after):
    """Conditional order in one no-reset interval. Never repair _interval.

    Assume one serialized writer, at most one in-flight append at each
    boundary, no clean resets, and no second overwrite. Retain both phases
    even if the untouched slots contain the same masks. Not event IDs.
    """
    if (after['point'] != before['point'] + 1 or _interval(before, dict(after)) or
            not after['delta'] or after['delta_issue']):
        raise ValueError('unusable or non-adjacent interval')
    x, y = before['last'], after['first']
    if before['first'] != x or after['last'] != y:
        raise ValueError('unequal double read')
    delta = {k: y[k] - x[k] for k in RX + EVENTS + ('insert_failed',)}
    n, left, right = delta['other'], x['cursor'], y['cursor']
    if (delta != after['delta'] or delta['clean'] or not 0 < n < 15 or
            not 0 < left < 16 or not 0 < right < 16 or any(
                s['event'] != s['code9'] or s['starts']-s['code9'] not in (0, 1) or
                s['clean'] + s['bit0'] + s['other'] != s['code9'] or
                s['code67'] or s['removed'] or s['code8'] or s['insert_failed'] for s in (x, y))):
        raise ValueError('not a short serialized append interval')
    changed = {i for i in range(16) if x['slots'][i] != y['slots'][i]}
    orders = []
    for prior in (0, 1):
        slots = [(left-prior+i) % 16 for i in range(n)]
        next_slot = (left-prior+n) % 16
        pending = (right-next_slot) % 16
        if pending > 1 or not changed <= (set(slots) | ({next_slot} if pending else set())):
            continue
        stored = [y['slots'][i] for i in slots]
        if (any(v & ~0x3b7f or v & 1 or not v & 0x3b3f for v in stored) or
                sum(bool(v & 32) for v in stored) != delta['bit5']):
            continue
        orders.append(dict(in_flight=[prior, pending], slots=slots, stored=stored,
                           branch=[v & 0x3b3f for v in stored]))
    common, _ = _committed(x, y, delta)
    if not orders or {r['slot'] for r in common} != set.intersection(*(set(v['slots']) for v in orders)):
        raise ValueError('inconsistent cursor or skipped write')
    return orders


def anchored_run(history):
    """Conditional order of +158 masks, never a mapping to radio events.

    For this one short, serialized, ordered bmic trace only. A full interval
    of bit0 advances with no clean or other count advancing rules out a
    pending cursor at its *left* edge. If k entries preceded the last reset,
    that cursor is (other-k)%16. The first post-reset sample bounds k < 16.
    Keep this stronger assumption separate from the adjacent-pair replay.
    """
    points = history['points']
    if not (history['bound'] and not history['capacity_reached'] and
            4 <= len(points) == history['used'] < LIMIT):
        raise ValueError('need a bounded member history')
    snapshots = []
    for i, point in enumerate(points):
        s = point['first']
        if (point['point'] != i or not point['statistics_valid'] or s != point['last']
                or (i and (point['delta_issue'] or not point['delta']))
                or s['event'] != s['code9'] or s['starts'] - s['code9'] not in (0, 1)
                or s['clean'] + s['bit0'] + s['other'] != s['code9']
                or s['code67'] or s['removed'] or s['code8'] or s['insert_failed']):
            raise ValueError('incomplete member accounting')
        snapshots.append(s)
    initial, first = snapshots[:2]
    if (initial['other'] or initial['cursor'] or any(initial['slots'])
            or first['clean'] <= initial['clean'] or not 0 < first['other'] < 15):
        raise ValueError('missing initial cursor or reset bound')
    stop = next((i for i in range(2, len(points)) if snapshots[i]['clean'] != first['clean']), len(points))
    last = snapshots[stop-1]
    if not last['cursor'] or last['other'] != snapshots[-1]['other']:
        raise ValueError('ambiguous final reset or second run')
    anchor = next((i for i in range(1, stop-1)
                   if snapshots[i+1]['bit0'] > snapshots[i]['bit0']
                   and snapshots[i+1]['other'] == snapshots[i]['other']), None)
    if anchor is None:
        raise ValueError('no bit0-only progress to exclude pending append')
    mask_order = []
    for i in range(1, stop):
        prev, curr = snapshots[i-1:i+1]
        count = curr['other'] - prev['other']
        if curr['cursor'] != curr['other'] % 16 or not 0 <= count < 15:
            raise ValueError('cursor phase or overwrite')
        touched = [(prev['other']+j) % 16 for j in range(count)]
        if any(x != y and k not in touched for k,(x,y) in enumerate(zip(prev['slots'], curr['slots'], strict=True))):
            raise ValueError('unaccounted slot change')
        stored = [curr['slots'][slot] for slot in touched]
        if (any(v & ~0x3b7f or v & 1 or not v & 0x3b3f for v in stored)
                or sum(bool(v & 32) for v in stored) != curr['bit5'] - prev['bit5']):
            raise ValueError('invalid stored mask or bit5 subset')
        mask_order.extend(stored)
    return dict(anchor_points=[anchor,anchor+1], last_point=stop-1, stored=mask_order)


def member_history(raw, binding, group, lead, fg):
    """Use the same sealed inputs as group_install_points. Never bridge an invalid point."""
    from syncword_reference import encode
    if len(raw) != HEADER.size+LIMIT*STRIDE:
        raise ValueError('member history extent')
    gen, used = HEADER.unpack_from(raw)
    if used > LIMIT or any(raw[HEADER.size+used*STRIDE:]):
        raise ValueError('member history used count or unused tail')
    fixed = dict(g_connection=1, g_local_group=0, g_handle=0xa2, external_set=8, label=0, member_slot=0)
    instant = binding.get('instant')
    if (any(type(binding.get(k)) is not int or binding[k] != v for k,v in fixed.items()) or
            type(instant) is not int or not 0 <= instant <= MASK or
            type(binding.get('g_generation')) is not int or not 0 < binding['g_generation'] < 1 << 32 or
            (gen and gen != binding['g_generation']) or
            any((r['generation'],r['conn'],r['member']) != (binding['g_generation'],1,0xa2)
                for r in (lead,fg))):
        raise ValueError('unbound member history')
    sync = encode(int(binding['pid'],16),0)
    anchor = next(iter(group['points']), None)
    bound = bool(gen and anchor and anchor['point'] == 0 and anchor['valid'] is True and
                 anchor['child_sync'] == sync and anchor['accepted'] == 0 and
                 lead['begin'] <= anchor['begin_us'] <= anchor['end_us'] < lead['due'])
    points = []
    for i in range(used):
        off = HEADER.size+i*STRIDE
        begin,end,accepted,valid = POINT.unpack_from(raw, off)
        first,last = (_read(raw, off+POINT.size+k*READ.size) for k in (0,1))
        item = dict(point=i, begin_us=begin, end_us=end, accepted=accepted, owner_valid=valid,
                    first=first, last=last, counts=None, counts_delta=None, delta=None, committed=[],
                    event_advance=None, unresolved_other=None, mask_issue='no usable interval')
        issue = None
        if not (bound and valid == 1 and anchor['end_us'] <= begin <= end and begin > 0 and
                accepted <= fg['accepted'] and ((not accepted and end <= lead['due']) or
                lead['due'] <= begin <= end <= fg['source_end'])):
            issue = 'owner or time bracket'
        elif first != last:
            issue = 'different reads'
        elif (first['scheduled'] != (instant+first['event']*80) & MASK or
              not 0 < first['window'] <= MASK or first['route'] not in (0,1,2,3,254)):
            issue = 'schedule, window or route'
        elif (not _subsets(first) or bool(first['clean_nonempty']) != bool(first['last_nonzero'])
              or first['last_nonzero'] > 0x1fff-4):
            issue = 'inconsistent counters or length'
        else:
            item['counts'] = _counts(first)
        item.update(statistics_valid=issue is None, statistics_issue=issue)
        item['delta_issue'] = _interval(points[-1],item) if i else 'baseline only'
        points.append(item)
    intervals = [p for p in points if p['delta'] is not None]
    def histogram(k):
        return dict(sorted(Counter(f"0x{row[k]:04x}" for p in intervals for row in p['committed']).items()))
    return dict(sha256=hashlib.sha256(raw).hexdigest(), generation=gen, used=used, bound=bound,
                capacity_reached=used == LIMIT, points=points,
                usable_intervals=len(intervals), rejected_other=sum(p['delta']['other'] for p in intervals),
                unresolved_other=sum(p['unresolved_other'] for p in intervals),
                stored_histogram=histogram('stored'), branch_histogram=histogram('branch'),
                interval_coverage=bool(2 <= used < LIMIT and len(intervals) == used-1 and
                                       all(p['mask_issue'] is None for p in intervals)),
                scope='Adjacent guarded G intervals only. No inferred length of rejected descriptors, '
                      'MIC verdict, ACK, RF identity, full-run coverage or application delivery.')
