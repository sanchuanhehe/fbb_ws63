"""V2 FangGe diagnostic. One installed member, two source windows, one event-9 ledger.

Top-level PSNs are absolute. Every *_indices list inside windows is local to
its 300-frame source. No event-9 quantity is assigned to a PSN or a window.
The original tx_handoff module and its v1 byte extents remain unchanged.
"""
import struct

import tx_handoff as v1

PATH = ('generation', 'connection', 'set', 'label', 'handle', 'group_handle')
CREDIT = ('generation', 'conn', 'set', 'slot', 'member_handle', 'group_handle')
SOURCE = ('generation', 'conn', 'member')
FRAMES = 300
SCOPE = ('Same-member local SDK, Host, HCI and A4 observations only. Event 9 '
         'counts credits. Controller admission, air delivery, application callbacks '
         'and release require independent evidence.')


def _match(identity, record, names):
    if record is None:
        return
    if any(type(record.get(k)) is not int for k in names):
        raise ValueError('invalid TX owner')
    v1._match(identity, record, names)


def check_second_psn(second_psn):
    # No overlap, wrap, or use of the UINT16_MAX invalid receipt.
    if type(second_psn) is not int or not FRAMES <= second_psn <= 0xffff-FRAMES:
        raise ValueError('invalid second source PSN base')


def _split(raw, offset, *, second_psn=FRAMES):
    # Each half is independently padded. PSN B is bit 320 even when B != 300.
    return v1._ramp(raw, offset) + [second_psn+i for i in v1._ramp(raw, offset+40)]


def _indices(psns, base):
    return sorted(i-base for i in psns if base <= i < base+FRAMES)


def _sources(windows):
    if windows is None:
        return (None, None)
    if not isinstance(windows, (list, tuple)) or len(windows) != 2:
        raise ValueError('expected two source slots')
    a, b = windows
    for row in windows:
        if row is None:
            continue
        if not isinstance(row, dict) or any(type(row.get(k)) is not int for k in SOURCE):
            raise ValueError('invalid source owner')
        items = row.get('tx_indices')
        if (not isinstance(items, list) or type(row.get('accepted')) is not int or
                any(type(i) is not int or not 0 <= i < FRAMES for i in items) or
                len(set(items)) != len(items) or len(items) != row['accepted']):
            raise ValueError('invalid local TX bitmap')
        for k in ('linked', 'stopped', 'retired', 'fault'):
            if k in row and (type(row[k]) is not int or row[k] not in (0, 1)):
                raise ValueError('invalid source state')
        for k in ('source_begin', 'source_end', 'initial_credit', 'stop_credit', 'final_credit'):
            if k in row and (type(row[k]) is not int or not 0 <= row[k] <=
                             (255 if k.endswith('_credit') else (1 << 64)-1)):
                raise ValueError('invalid source clock or credit')
        if row.get('source_end') and not 0 < row.get('source_begin', 0) <= row['source_end']:
            raise ValueError('reversed source interval')
    if a and b:
        if any(a.get(k) != b.get(k) for k in (*SOURCE, 'linked')):
            raise ValueError('crossed source windows')
        if a.get('source_end') and b.get('source_begin') and a['source_end'] >= b['source_begin']:
            raise ValueError('overlapping or repeated source windows')
    return a, b


def _cumulative(windows):
    a, b = windows
    if not (a and b and a.get('linked') == b.get('linked') == 1):
        return None
    # v1 media_completions accepts this minimal owner. Never pass just the
    # second accepted count or treat an unread final credit as a real zero.
    return dict(generation=a['generation'], conn=a['conn'], member=a['member'], linked=1,
                accepted=a['accepted']+b['accepted'], initial_credit=a.get('initial_credit'),
                final_credit=b.get('final_credit'),
                retired=bool(b.get('retired') and 'initial_credit' in a and 'final_credit' in b))


def _possible_split(c, first, second):
    # A clean STOP fences the first member total before the second source.
    # With both windows nonempty, no single batch can span that boundary.
    # Test arithmetic feasibility only. The retained middle events are totals.
    n = c['member_events']
    if n < 2 or not first or not second:
        return False
    x, y = first-c['first_count'], second-c['last_count']
    return min(x, y) >= 0 and (x+254)//255+(y+254)//255 <= n-2 <= x+y


def decode_handoff(raw, paths=None, windows=None, completions=None, *, second_psn=FRAMES):
    """Read one cumulative 400-byte ledger. Absent source windows stay unknown."""
    check_second_psn(second_psn)
    if len(raw) != 400:
        raise ValueError('restart A4 extent')
    if not any(raw):
        return None
    v = dict(zip(v1.HEADER, struct.unpack_from('<20I', raw), strict=True))
    if ((v['magic'], v['version'], v['size']) != (0x544c4350, 2, 400) or
            not v['generation'] or v['conn'] >= 0xffff or v['set'] > 255 or v['slot'] > 255 or
            v['member'] > 0xfff or v['group_handle'] > 0xffff or v['member'] == v['group_handle'] or
            v['overflow'] > 1):
        raise ValueError('invalid restart A4 header')
    _match(v, paths, PATH)
    _match(v, completions, CREDIT)
    a, b = _sources(windows)
    for row in (a, b):
        if row and any(row[k] != v[k] for k in SOURCE):
            raise ValueError('crossed SDK source and A4 owner')
    for i, key in enumerate(v1.BITMAPS):
        v[key] = _split(raw, 80+i*80, second_psn=second_psn)
    entered, ok, errors, late = (set(v[k]) for k in v1.BITMAPS)
    returned = ok | errors
    if (ok & errors or not (returned | late) <= entered or
            bool(v['first_error_rc']) != bool(errors) or
            (v['entered_count'], v['returned_count'], v['late_count']) !=
            (len(entered), len(returned), len(late)) or
            (not v['overflow'] and v['seen'] !=
             sum(v[k] for k in ('foreign', 'malformed', 'duplicates', 'entered_count')))):
        raise ValueError('inconsistent cumulative A4 ledger')

    owner = _cumulative((a, b))
    bound = bool(paths and paths.get('initialized') and paths.get('ready') and
                 not paths.get('conflicts') and owner)
    clean = not any(v[k] for k in ('foreign', 'malformed', 'duplicates', 'irq',
                                  'overflow', 'conflict', 'late_count'))
    comparable = bound and clean
    sdk = set(a['tx_indices']) | {second_psn+i for i in b['tx_indices']} if owner else None
    ordered = bool(owner and 0 < a.get('source_begin', 0) < a.get('source_end', 0) <
                   b.get('source_begin', 0) < b.get('source_end', 0))
    v['windows'] = [dict(psn_base=base, sdk_indices=sorted(row['tx_indices']) if row else None,
                         **{k+'_indices': _indices(v[k], base) for k in v1.BITMAPS})
                    for base, row in ((0, a), (second_psn, b))]
    v.update(not_returned=sorted(entered-returned),
             sdk_missing=sorted(sdk-entered) if comparable else None,
             sdk_unexpected=sorted(entered-sdk) if comparable else None,
             sdk_nonzero=sorted(errors & sdk) if comparable else None,
             ok_minus_event9=None)
    c = completions or {}
    reliable = bool(comparable and entered <= sdk and entered == returned and not errors and
                    all(c.get('checks', {}).get(k) is True for k in
                        ('same_member', 'counts', 'first_event', 'clean', 'deltas')) and
                    c.get('member_events') == c.get('paired') == c.get('returns') and
                    c.get('member_events', 0) > 0 and c.get('accepted') == len(sdk) and
                    c.get('raw_total') == c.get('applied') and c.get('applied', 0) > 0)
    if reliable:
        v['ok_minus_event9'] = len(ok)-c['raw_total']
    balanced = bool(reliable and c.get('balanced') is True and v['ok_minus_event9'] == 0)
    v['checks'] = dict(bound=bound, clean=clean, sdk_nonempty=bool(sdk),
                       both_nonempty=bool(owner and a['accepted'] and b['accepted']),
                       ordered=ordered,
                       first_stopped=bool(a and a.get('stopped') == 1 and a.get('fault') == 0 and
                                          a.get('retired') == 0 and a.get('final_credit') == 0),
                       second_stopped=bool(b and b.get('stopped') == 1 and b.get('fault') == 0),
                       entered_matches_sdk=comparable and entered == sdk,
                       all_returned_ok=bool(entered) and ok == entered,
                       event9_consistent=balanced,
                       split_possible=bool(balanced and _possible_split(c, a['accepted'], b['accepted'])))
    v.update(complete=all(v['checks'].values()), scope=SCOPE)
    return v


def decode_dispatch(raw, handoff, *, second_psn=FRAMES):
    """Read v2 Host/HCI callbacks. Record pending or missed edges independently."""
    check_second_psn(second_psn)
    if len(raw) != 336:
        raise ValueError('restart dispatch extent')
    if not any(raw):
        return None
    if not handoff or (handoff.get('magic'), handoff.get('version'), handoff.get('size')) != (0x544c4350, 2, 400):
        raise ValueError('restart dispatch requires v2 A4 owner')
    if [w['psn_base'] for w in handoff['windows']] != [0, second_psn]:
        raise ValueError('crossed restart PSN bases')
    d = dict(zip(v1.DISPATCH, struct.unpack_from('<24I', raw), strict=True))
    if (d['magic'], d['version'], d['size']) != (0x44584350, 2, 336) or d['overflow'] > 1:
        raise ValueError('invalid restart dispatch header')
    _match(d, handoff, v1.IDENTITY)
    keys = ('host', 'hci', 'returned')
    for i, k in enumerate(keys):
        d[k] = _split(raw, 96+i*80, second_psn=second_psn)
    host, hci, returned = (set(d[k]) for k in keys)
    entered = set(handoff['entered'])
    clean = not any(d[k] for k in ('malformed', 'foreign', 'duplicates', 'irq', 'overflow', 'conflict'))
    if (not returned <= hci or (clean and
            (not hci <= host or (len(host), len(hci)) != (d['host_calls'], d['hci_calls'])))):
        raise ValueError('crossed or incomplete cumulative TX dispatch counts')
    comparable = bool(clean and all(handoff['checks'][k] for k in ('bound', 'clean', 'sdk_nonempty'))
                      and handoff['sdk_missing'] is not None and not handoff['sdk_unexpected'])
    d.update(comparable=comparable, sdk_before_host=None, host_before_hci=None,
             hci_without_return=None, returned_without_a4=None, first_observation=None)
    if clean:
        missing = returned-entered
        if handoff['checks']['clean'] and (not entered <= hci or len(missing) != d['missed']):
            raise ValueError('crossed HCI and A4 PSNs')
        if d['missed']:
            flags = d['first_flags']
            if (d['first_psn'] not in missing or flags & ~15 or d['first_credit'] > 255 or
                    d['down_at_return'] > 1 or (flags & 8 and not d['down_at_return'])):
                raise ValueError('invalid first missing restart A4')
            if flags & 1:
                if max(d['first_state'], d['first_pending']) > 255:
                    raise ValueError('invalid restart member row')
            elif flags & 6 or d['first_state'] != 0xffffffff or d['first_pending'] != 0xffffffff:
                raise ValueError('restart member values without group')
            d['first_observation'] = dict(psn=d['first_psn'], row=bool(flags & 1),
                handle=bool(flags & 2), connection=bool(flags & 4), down_on_entry=bool(flags & 8),
                down_on_return=bool(d['down_at_return']), credit=d['first_credit'],
                state=d['first_state'] if flags & 1 else None, pending=d['first_pending'] if flags & 1 else None)
        elif any(d[k] for k in v1.DISPATCH[18:]):
            raise ValueError('unbound restart dispatch sample')
        if comparable:
            sdk = entered | set(handoff['sdk_missing'])
            if not host <= sdk:
                raise ValueError('crossed restart SDK and Host PSNs')
            d.update(sdk_before_host=sorted(sdk-host), host_before_hci=sorted(host-hci),
                     hci_without_return=sorted(hci-returned), returned_without_a4=sorted(missing))
    d['windows'] = [dict(psn_base=base, **{k+'_indices': _indices(d[k], base) for k in keys})
                    for base in (0, second_psn)]
    d.update(complete=bool(comparable and handoff['complete'] and host == hci == returned == entered),
             scope=SCOPE)
    return d


def decode_first_order(raw, handoff, dispatch, completions):
    """A4O1 is still the first two calls of the installation, never per-window."""
    if any(raw) and (not handoff or handoff.get('version') != 2 or
                     not dispatch or dispatch.get('version') != 2):
        raise ValueError('A4 order requires v2 transport records')
    order = v1.decode_first_order(raw, handoff, dispatch, completions)
    if order:
        first = len(handoff['windows'][0]['entered_indices'])
        if (not first or order['entered'] > first or
                any((call['psn'] < FRAMES) != (n < first) for n, call in enumerate(order['calls']))):
            raise ValueError('A4 order crosses restart fence')
    return order


def observe_restart(fetch, paths, windows, *, first_order=None, second_psn=FRAMES):
    """Join v2 records and actual v1 event-9 bytes once, without changing v1 readers.

    windows is (first, second), using media() per-window local indices or None.
    first_order optionally supplies the original 76-byte A4O1 record.
    """
    check_second_psn(second_psn)
    from media_evidence import media_completions
    a, b = _sources(windows)
    owner = _cumulative((a, b))
    completion = media_completions(fetch('media-completions'), paths or {}, owner)
    handoff = decode_handoff(fetch('tx-handoff'), paths, (a, b), completion, second_psn=second_psn)
    dispatch = decode_dispatch(fetch('tx-dispatch'), handoff, second_psn=second_psn)
    result = dict(media_completions=completion, tx_handoff=handoff, tx_dispatch=dispatch,
                  tx_first_order=None, order_observed=False, credit_snapshots=None,
                  transport_complete=bool(dispatch and dispatch['complete']), scope=SCOPE)
    if first_order is not None:
        order = decode_first_order(first_order, handoff, dispatch, completion)
        result.update(tx_first_order=order, order_observed=bool(order))
    if (owner and a.get('stopped') and not a.get('retired') and a.get('final_credit') == 0 and
            b.get('stopped') and b.get('retired')):
        credits = [a.get('initial_credit'), a.get('stop_credit'), b.get('initial_credit'),
                   b.get('stop_credit'), b.get('final_credit')]
        if None not in credits:
            result['credit_snapshots'] = len(set(credits)) == 1 and credits[0] > 0
    return result
