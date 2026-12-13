"""Offline FangGe single-member A4 transport ledger, one 300-frame ramp."""
import struct


HEADER = ('magic version size generation conn set slot member group_handle seen foreign '
          'malformed duplicates irq overflow conflict entered_count returned_count '
          'first_error_rc late_count').split()
BITMAPS = ('entered', 'returned_ok', 'returned_error', 'late')
IDENTITY = ('generation', 'conn', 'set', 'slot', 'member', 'group_handle')


def _match(record, other, names):
    if other is not None and any(other.get(name) != record[key]
                                 for key, name in zip(IDENTITY, names)):
        raise ValueError('crossed A4 handoff identity')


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
        bits = int.from_bytes(raw[off:off+40], 'little')
        if bits >> 300:
            raise ValueError('A4 PSN outside ramp')
        v[key] = [i for i in range(300) if bits >> i & 1]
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
