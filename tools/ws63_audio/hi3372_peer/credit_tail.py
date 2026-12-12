"""Read the final member event-9 pair and the first DOWN in local lock order.

An observable delta in a cleared Host row does not repair the original live
credit ledger. No conclusion about an SDU, peer delivery or native release.
"""
import struct


_HEADER = ('magic version size generation conn set slot member_handle group_handle '
           'ordinal raw_total last_count down_count down_reason conflict saturated').split()
_ROW = 'order flags member_events returns raw_total row_state row_conn pending credit'.split()
_ID = 'generation conn set slot member_handle group_handle'.split()
_RETAINED, _AUTHORIZED, _LIVE, _DOWN, _CANCELLED = 1, 2, 4, 8, 16
_MATCH, _LINKED, _CLEARED = 32, 64, 128
_ROW_FLAGS = _RETAINED | _AUTHORIZED | _LIVE | _DOWN | _CANCELLED | _MATCH | _LINKED | _CLEARED


def _valid_row(row, conn):
    flags = row['flags']
    # IRQ, missing group, row conflict and all unknown bits invalidate a read.
    if (not row['order'] or flags & ~_ROW_FLAGS or
            flags & (_RETAINED | _MATCH) != (_RETAINED | _MATCH) or
            max(row['pending'], row['credit']) > 255):
        return False
    kind = flags & (_LINKED | _CLEARED)
    if flags & _LIVE and (kind != _LINKED or not flags & _AUTHORIZED or flags & _CANCELLED):
        return False
    if kind == _LINKED:
        return not flags & _DOWN and (row['row_state'], row['row_conn']) == (6, conn)
    return kind == _CLEARED and (row['row_state'], row['row_conn']) == (0, 0xffff)


def _phase_order(before, after, down, n, total, count, first):
    """Every before, after and first DOWN has a separate local order stamp."""
    if not before['order'] < after['order'] or not down['order']:
        return 'unknown'
    for row in (before, after, down):
        events, returns = row['member_events'], row['returns']
        if (not 0 <= events - returns <= 1 or
                row['order'] != events + returns + int(row is down or row['order'] > down['order']) or
                bool(row['flags'] & _DOWN) != (row['order'] >= down['order'])):
            return 'unknown'
    for row, returns in ((before, n-1), (after, n)):
        if (row['member_events'], row['returns'], row['raw_total']) != (n, returns, total):
            return 'unknown'
    if down['order'] < before['order']:
        # Earlier events may be batched. DOWN can be inside a previous call.
        earlier = down['member_events']
        remaining = n-1-earlier
        delta = total-count-down['raw_total']
        prior = down['raw_total'] - first if earlier else down['raw_total']
        unknown = max(0, earlier - 1)
        if (0 <= earlier < n and unknown <= prior <= 255*unknown
                and remaining <= delta <= 255*remaining):
            return 'down_before_event'
    elif down['member_events'] == n and down['raw_total'] == total:
        if before['order'] < down['order'] < after['order'] and down['returns'] == n-1:
            return 'down_during_event'
        if down['order'] > after['order'] and down['returns'] == n:
            return 'down_after_event'
    return 'unknown'


def decode_tail(blob: bytes, completed: dict) -> dict:
    """Pair a v1 tail with media_evidence.media_completions, without mutating it."""
    if len(blob) != 172:
        raise ValueError('credit tail size')
    if not any(blob):
        return dict(initialized=False, consistent=False, order='unknown', delta_observed=None)
    if struct.unpack_from('<3I', blob) != (0x54434350, 1, 172):
        raise ValueError('credit tail identity or version')
    out = dict(zip(_HEADER, struct.unpack_from('<16I', blob)))
    samples = {name: dict(zip(_ROW, struct.unpack_from('<9I', blob, off)))
               for name, off in (('before', 64), ('after', 100), ('down', 136))}
    before, after, down = (samples[k] for k in ('before', 'after', 'down'))
    n, total, count = out['ordinal'], out['raw_total'], out['last_count']
    receipt = completed or {}
    prior = receipt.get('checks', {})
    last = receipt.get('last', {})
    first = receipt.get('first_count') or 0
    same = (all(prior.get(k) is True for k in ('same_member', 'counts', 'first_event'))
            and all(out[k] == receipt.get(k) for k in _ID)
            and out['generation'] > 0 and out['conn'] < 0xffff
            and max(out['set'], out['slot']) <= 255
            and max(out['member_handle'], out['group_handle']) <= 0xffff
            and out['member_handle'] != out['group_handle'])
    extent = (first == count == total if n == 1
              else n >= 2 and n-2 <= total-count-first <= 255*(n-2))
    matched = (extent and 0 < count <= 255 and 0 < first <= 255
               and not receipt.get('zero') and not last.get('flags', 0) & ~15
               and (n != 1 or receipt.get('first') == last)
               and (n, n, total, count) == tuple(receipt.get(k) for k in
                    ('member_events', 'returns', 'raw_total', 'last_count')))
    for side, bit in (('before', 1), ('after', 2)):
        row = samples[side]
        live = bool(row['flags'] & _LIVE)
        matched &= bool(last.get('flags', 0) & bit) == live and all(
            last.get(side+'_'+k) == (row[k] if live else 0) for k in ('pending', 'credit'))
    phase = _phase_order(before, after, down, n, total, count, first)
    checks = dict(same_member=same, event=matched,
                  single_down=out['down_count'] == 1 and out['down_reason'] <= 255,
                  clean=not out['saturated'] and not out['conflict'],
                  rows=all(_valid_row(row, out['conn']) for row in samples.values()),
                  no_reuse=not (before['flags'] & _CLEARED and after['flags'] & _LINKED),
                  ordering=phase != 'unknown')
    valid = all(checks.values())
    delta = (before['pending'] - after['pending'] == count ==
             after['credit'] - before['credit']) if valid else None
    out.update(initialized=True, samples=samples, checks=checks, consistent=valid,
               order=phase if valid else 'unknown', delta_observed=delta,
               scope='local final event and DOWN only, no live ledger override or retirement verdict')
    return out
