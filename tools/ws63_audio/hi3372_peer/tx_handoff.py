"""Offline FangGe single-member A4 transport ledger, one 300-frame ramp."""
import struct


HEADER = ('magic version size generation conn set slot member group_handle seen foreign '
          'malformed duplicates irq overflow conflict entered_count returned_count '
          'first_error_rc late_count').split()
BITMAPS = ('entered', 'returned_ok', 'returned_error', 'late')
IDENTITY = ('generation', 'conn', 'set', 'slot', 'member', 'group_handle')
DISPATCH = ('magic version size generation conn set slot member group_handle '
            'host_calls hci_calls malformed foreign duplicates irq overflow conflict '
            'missed first_psn first_flags first_state first_pending first_credit down_at_return').split()


def _match(record, other, names):
    if other is not None and any(other.get(name) != record[key]
                                 for key, name in zip(IDENTITY, names)):
        raise ValueError('crossed A4 handoff identity')


def _ramp(raw, offset):
    bits = int.from_bytes(raw[offset:offset+40], 'little')
    if bits >> 300:
        raise ValueError('A4 PSN outside ramp')
    return [i for i in range(300) if bits >> i & 1]


def decode_handoff(raw, paths=None, fg=None, completions=None):
    """Join local observations only. Event 9 has counts, never individual PSNs."""
    if len(raw) != 240:
        raise ValueError('A4 handoff extent')
    if not any(raw):
        return None
    v = dict(zip(HEADER, struct.unpack_from('<20I', raw)))
    if (v['magic'] != 0x544c4350 or v['version'] != 1 or v['size'] != len(raw) or
            not v['generation'] or v['conn'] >= 0xffff or v['set'] > 255 or v['slot'] > 255 or
            v['member'] > 0xfff or v['group_handle'] > 0xffff or
            v['member'] == v['group_handle'] or v['overflow'] > 1):
        raise ValueError('invalid A4 handoff header')
    _match(v, paths, ('generation', 'connection', 'set', 'label', 'handle', 'group_handle'))
    _match(v, completions, ('generation', 'conn', 'set', 'slot', 'member_handle', 'group_handle'))
    if fg is not None and any(v[k] != fg.get(k) for k in ('generation', 'conn', 'member')):
        raise ValueError('crossed A4 source identity')

    for key, off in zip(BITMAPS, range(80, 240, 40)):
        v[key] = _ramp(raw,off)
    entered, ok, errors, late = (set(v[k]) for k in BITMAPS)
    returned = ok | errors
    if (ok & errors or not (returned | late) <= entered or
            bool(v['first_error_rc']) != bool(errors) or
            (v['entered_count'], v['returned_count'], v['late_count']) !=
            (len(entered), len(returned), len(late)) or
            (not v['overflow'] and v['seen'] !=
             sum(v[k] for k in ('foreign', 'malformed', 'duplicates', 'entered_count')))):
        raise ValueError('inconsistent A4 handoff ledger')

    sdk = None
    if fg is not None:
        indices = fg.get('tx_indices')
        if (not isinstance(indices, list) or
                any(type(i) is not int or not 0 <= i < 300 for i in indices) or
                len(set(indices)) != len(indices) or len(indices) != fg.get('accepted')):
            raise ValueError('inconsistent SDK TX bitmap')
        sdk = set(indices)
    # The Host may have retired the path by the time these records are read.
    # The A4 late bits describe its state at entry and return.
    bound = bool(paths and paths.get('initialized') and paths.get('ready') and
                 not paths.get('conflicts') and fg and fg.get('linked'))
    clean = not any(v[k] for k in ('foreign', 'malformed', 'duplicates', 'irq',
                                  'overflow', 'conflict', 'late_count'))
    comparable = bound and clean
    v.update(not_returned=sorted(entered-returned),
             sdk_missing=sorted(sdk-entered) if comparable else None,
             sdk_unexpected=sorted(entered-sdk) if comparable else None,
             sdk_nonzero=sorted(errors & sdk) if comparable else None,
             ok_minus_event9=None)
    # A clean count can still differ from the number of SDK acceptances. In
    # particular, do not demand member_returns to expose this discrepancy.
    c = completions or {}
    checks = c.get('checks', {})
    reliable = bool(comparable and entered <= sdk and entered == returned and not errors and
                    all(checks.get(k) for k in ('same_member', 'counts', 'first_event',
                                               'clean', 'deltas')) and
                    c.get('member_events') == c.get('paired') == c.get('returns') and
                    c.get('member_events', 0) > 0 and c.get('accepted') == len(sdk) and
                    c.get('raw_total') == c.get('applied') and c.get('applied', 0) > 0)
    if reliable:
        v['ok_minus_event9'] = len(ok) - c['raw_total']
    v['checks'] = dict(bound=bound, clean=clean, sdk_nonempty=bool(sdk),
                       entered_matches_sdk=comparable and entered == sdk,
                       all_returned_ok=bool(entered) and ok == entered,
                       event9_consistent=bool(reliable and c.get('balanced') and
                                              v['ok_minus_event9'] == 0))
    v['complete'] = all(v['checks'].values())
    v['scope'] = ('Local SDK to A4 transport only. Event 9 is a member total, not a PSN '
                  'receipt. No Controller admission, RF delivery or application verdict.')
    return v


def decode_dispatch(raw, handoff):
    """Locate the first unobserved boundary per SDK PSN. Never settle resources here."""
    if len(raw)!=216:
        raise ValueError('TX dispatch extent')
    if not any(raw):
        return None
    if not handoff:
        raise ValueError('TX dispatch requires the same A4 ledger')
    d = dict(zip(DISPATCH,struct.unpack_from('<24I',raw),strict=True))
    if (d['magic'],d['version'],d['size'])!=(0x44584350,1,216) or d['overflow']>1:
        raise ValueError('invalid TX dispatch header')
    _match(d,handoff,IDENTITY)
    for k,off in zip(('host','hci','returned'),(96,136,176),strict=True):
        d[k] = _ramp(raw,off)
    host, hci, returned = (set(d[k]) for k in ('host','hci','returned'))
    entered = set(handoff['entered'])
    clean = not any(d[k] for k in ('malformed','foreign','duplicates','irq','overflow','conflict'))
    if (not returned<=hci or (clean and
            (not hci<=host or (len(host),len(hci))!=(d['host_calls'],d['hci_calls'])))):
        raise ValueError('crossed or incomplete TX dispatch counts')
    comparable = bool(clean and all(handoff['checks'][k] for k in ('bound','clean','sdk_nonempty'))
                      and handoff['sdk_missing'] is not None and not handoff['sdk_unexpected'])
    d.update(comparable=comparable, sdk_before_host=None, host_before_hci=None,
             hci_without_return=None, returned_without_a4=None, first_observation=None)
    if comparable:
        sdk = entered | set(handoff['sdk_missing'])
        missing = returned-entered
        if not host<=sdk or not entered<=hci or len(missing)!=d['missed']:
            raise ValueError('crossed SDK, dispatch or A4 PSNs')
        if missing:
            flags = d['first_flags']
            if (d['first_psn'] not in missing or flags & ~15 or d['first_credit']>255 or
                    d['down_at_return']>1 or (flags&8 and not d['down_at_return'])):
                raise ValueError('invalid first missing A4 entry')
            if flags&1:
                if max(d['first_state'],d['first_pending'])>255:
                    raise ValueError('invalid member row')
            elif flags&6 or d['first_state']!=0xffffffff or d['first_pending']!=0xffffffff:
                raise ValueError('member values without a matching group')
            d['first_observation'] = dict(psn=d['first_psn'], row=bool(flags&1),
                handle=bool(flags&2), connection=bool(flags&4), down_on_entry=bool(flags&8),
                down_on_return=bool(d['down_at_return']), credit=d['first_credit'],
                state=d['first_state'] if flags&1 else None, pending=d['first_pending'] if flags&1 else None)
        elif any(d[k] for k in DISPATCH[18:]):
            raise ValueError('unbound TX dispatch sample')
        d.update(sdk_before_host=sorted(sdk-host),host_before_hci=sorted(host-hci),
                 hci_without_return=sorted(hci-returned),returned_without_a4=sorted(missing))
    d['scope'] = ('Local observations only. Missing callbacks may still be pending. Entry snapshots '
                  'are not a vendor branch verdict, resource retirement, transmission or delivery.')
    return d


def decode_first_order(raw, handoff, dispatch, completions):
    """A4O1. Compare *local* call edges only, never assign a completion to a PSN."""
    if len(raw) != 76:
        raise ValueError('A4 order extent')
    if not any(raw):
        return None
    magic, version, size, *ids = struct.unpack_from('<9I', raw)
    if (magic, version, size) != (0x314f3441, 1, len(raw)) or not ids[0]:
        raise ValueError('A4 order header')
    identity = dict(zip(IDENTITY, ids, strict=True))
    if not handoff or not dispatch or not completions:
        raise ValueError('missing A4 order owner')
    _match(identity, handoff, IDENTITY)
    _match(identity, dispatch, IDENTITY)
    _match(identity, completions, ('generation','conn','set','slot','member_handle','group_handle'))
    if (not dispatch['comparable'] or dispatch['hci_without_return'] or
            not handoff['checks']['all_returned_ok'] or handoff['entered_count'] < 2 or
            not all(completions['checks'][k] for k in ('same_member','counts','first_event','clean','deltas'))):
        raise ValueError('incomplete first two A4 calls or member return')

    event, entered, returned, reserved = struct.unpack_from('<4H', raw, 48)
    if (reserved or event != entered + returned + 1 or entered > handoff['entered_count'] or
            returned > handoff['returned_count'] or entered - returned not in (0, 1)):
        raise ValueError('inconsistent local member event order')
    # Serialized calls. Only the first matching event consumes an extra ordinal.
    calls = []
    for i in range(2):
        psn, start, stop = struct.unpack_from('<3H', raw, 36+6*i)
        expected = tuple(k + (event <= k) for k in (2*i+1, 2*i+2))
        if ((start, stop) != expected or psn not in handoff['returned_ok'] or
                psn not in dispatch['returned'] or i and calls[0]['psn'] == psn):
            raise ValueError('inconsistent first A4 call')
        calls.append(dict(psn=psn, enter=start, leave=stop))
    first, flags, state, pending, credit = struct.unpack_from('<5I', raw, 56)
    if ((flags,state) != (7,6) or max(pending,credit) > 255 or
            first != calls[0]['psn'] or first not in dispatch['hci']):
        raise ValueError('first HCI sample not bound to the first linked A4')
    phase = 'before' if event < calls[1]['enter'] else 'inside' if event < calls[1]['leave'] else 'after'
    # If all pending increments occur *after* a serialized A4 return,
    # there can be no more new debits than completed transport calls.
    upper = pending + returned if entered else None
    seen = completions['first']['before_pending']
    return dict(**identity, calls=calls, first_event_order=event, entered=entered, returned=returned,
                second_call_phase=phase, first_hci_pending=pending, first_hci_credit=credit,
                member_pending=seen, sole_writer_pending_upper=upper,
                exceeds_upper=None if upper is None else seen > upper,
                completion_psn=None, actual_txpd=None, mic=None,
                scope='Local wrapper order only. Upper bound assumes no other writers or resets.')


def source_tail(fg, handoff, boundary, clock):
    """Explain a terminal -10 only after the caller verifies the HANDOFF binary.

    The ramp records one generated frame per visited slot. expired includes
    both skipped slots and late generators. Exclude the latter by conservation
    before inferring an index. No event 9 or over-the-air attribution.
    """
    if not all((fg, handoff, boundary, clock)):
        return None
    identity = boundary['identity']
    exit_sample = boundary['samples'].get('duplex_exit')
    if (not boundary['complete'] or not exit_sample or not clock['consistent'] or
            clock['generation'] != fg['generation'] or
            any(handoff[k] != identity[k] for k in ('generation', 'conn', 'member', 'set', 'slot')) or
            any(fg[k] != identity[k] for k in ('generation', 'conn', 'member')) or
            any(exit_sample[k] != fg[k] for k in ('generation', 'member')) or
            not all(handoff['checks'][k] for k in ('bound', 'clean', 'entered_matches_sdk', 'all_returned_ok'))):
        return None
    if (fg['sdk_reject'] != 1 or fg['last_sdk'] != 0xfffffff6 or
            fg['no_credit'] or fg['generated'] != fg['accepted'] + 1 or
            not fg['fault'] or exit_sample['authorized'] or
            not 0 < fg['source_begin'] <= fg['first_generated'] <= fg['last_generated']
            <= fg['source_end'] <= exit_sample['observed_us']):
        return None
    # hi3372_local_duplex breaks on this single rejection. Every previous
    # generated slot must therefore have a successful SDK and A4 bit.
    last = fg['accepted'] + fg['expired']
    if (last >= 300 or (fg['last_generated'] - fg['source_begin']) // 10000 != last or
            fg['tx_indices'] != handoff['returned_ok'] or len(fg['tx_indices']) != fg['accepted'] or
            any(i >= last for i in fg['tx_indices'])):
        return None
    skipped = sorted(set(range(last)) - set(fg['tx_indices']))
    if len(skipped) != fg['expired']:
        return None
    return dict(version=1, source_index=last, skipped_before_generation=skipped,
                origin='local_media_route', admission=-10, reached_sdk=False,
                scope='Inferred HANDOFF local ramp slots. The live route check failed. '
                      'No cause within that check, member event, RF or peer verdict.')
