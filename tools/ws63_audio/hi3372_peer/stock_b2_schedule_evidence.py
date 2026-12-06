"""Decode one bounded AP2 capture of the stock bmic primary B2 search."""
import re
import struct


def address_in_sram(address, size):
    return address % 4 == 0 and 0x10000 <= address <= 0x20000 - size


def inclusive_overlap(start, end, candidate, last, period):
    """Replay the verified unsigned tests at 0x466f4 for one search record."""
    return (start <= candidate <= end or start <= last <= end or
            candidate < start and last >= end or
            end >= period and end % period >= candidate or
            last >= period and last % period >= start)


def search_record(address, raw, key):
    nxt, record_key, period, duration = struct.unpack_from('<4I', raw)
    test_period, = struct.unpack_from('<H', raw, 32)
    start, end = struct.unpack_from('<2I', raw, 40)
    return dict(address=address, next=nxt, key=record_key, base_period=period, base_duration=duration,
                base_phase=struct.unpack_from('<I', raw, 20)[0], kind=raw[24], flags=raw[25],
                test_period=test_period, start=start, end=end, included=record_key != key and test_period >= 6)


def decode_parent(lines, schedule_end, group_address, records, phase):
    result = dict(verified=False, outcome='parent_binding_unverified')
    tagged = [line for line in lines if line.startswith('B2_PARENT ')]
    if len(tagged) != 1 or not lines.index(schedule_end) < lines.index(tagged[0]) < lines.index('OFFSET_TRACE cleanup=running'):
        return result
    row = re.fullmatch(
        r'B2_PARENT env=0x([0-9a-f]{8}) record=0x([0-9a-f]{8}) member_parent=(\d{1,5}) '
        r'group=0x([0-9a-f]{8}) group_phase=(\d{1,5}) link_phase=([0-9a-f]{4}|-)', tagged[0])
    if not row or not address_in_sram(group_address, 72):
        return result
    env, record = (int(value, 16) for value in row.groups()[:2])
    parent, group, group_phase = int(row[3]), int(row[4], 16), int(row[5])
    if (not address_in_sram(env, 56) or not 0 <= parent <= 0xffff or group != group_address or
            group_phase != phase or (record and (not address_in_sram(record, 52) or row[6] == '-'))):
        return result
    result.update(environment=env, record=record, member_parent=parent, group_address=group, group_phase=group_phase)
    if not record:
        return dict(result, outcome='parent_interval_unassociated' if row[6] == '-' else 'parent_binding_unverified')
    link_phase = int.from_bytes(bytes.fromhex(row[6]), 'little')
    matched = [entry for entry in records if entry['address'] == record]
    result['link_phase'] = link_phase
    if not matched:
        return dict(result, outcome='parent_interval_outside_search_list')
    entry = matched[0]
    if link_phase != (entry['base_phase'] & 0xffff):
        return dict(result, outcome='parent_interval_phase_changed')
    return dict(result, verified=True, outcome='same_acb_record_used_for_b2_phase',
                record_key=entry['key'], included_in_search=entry['included'])


def decode(log, status, *, with_parent=False):
    """Validate ordering, pointer chain, budget and restoration before replay."""
    result = dict(verified=False, outcome='schedule_capture_incomplete')
    lines = log.splitlines()
    tagged = [line for line in lines if line.startswith('B2_SCHEDULE ')]
    stage = 'schedule-parent-boot-trace' if with_parent else 'schedule-boot-trace'
    completion = f'PEER_STAGE_OK={stage}'
    if (status or not 5 <= len(tagged) <= 9 or tagged[0] != 'B2_SCHEDULE reset=confirmed' or
            not re.match(r'B2_SCHEDULE mcpu_after=DMSTATUS 0x[0-9a-f]{8} authenticated 1 allrunning 1 allhalted 0\b',
                         tagged[-1]) or
            lines.count('OFFSET_TRACE cleanup=running') != 1 or lines.count(completion) != 1):
        return result
    start = re.fullmatch(r'B2_SCHEDULE begin request=0x([0-9a-f]{8}) group=([0-9a-f]{8}) '
                         r'config=([0-9a-f]{8}) raw=([0-9a-f]{72})(?: group_address=0x([0-9a-f]{8}))?', tagged[1])
    root = re.fullmatch(r'B2_SCHEDULE list request=0x([0-9a-f]{8}) head=0x([0-9a-f]{8})', tagged[2])
    end = re.fullmatch(r'B2_SCHEDULE output request=0x([0-9a-f]{8}) phase=(\d{1,5}) limit=(\d{1,5}) '
                       r'remaining=0x([0-9a-f]{8}) raw=([0-9a-f]{72})', tagged[-2])
    if not (start and root and end) or not (lines.index(tagged[-2]) < lines.index('OFFSET_TRACE cleanup=running')
                                            < lines.index(tagged[-1]) < lines.index(completion)):
        return result
    request, copy, cursor = int(start[1], 16), int(root[1], 16), int(root[2], 16)
    phase, limit, remaining = int(end[2]), int(end[3]), int(end[4], 16)
    raw, processed = bytes.fromhex(start[4]), bytes.fromhex(end[5])
    key = struct.unpack_from('<I', raw)[0]
    interval, requested = struct.unpack_from('<2I', raw, 12)
    effective = struct.unpack_from('<I', processed, 16)[0]
    group = int(start[2][:2], 16)
    configured = int.from_bytes(bytes.fromhex(start[3]), 'little')
    if (not address_in_sram(request, len(raw)) or not address_in_sram(copy - 64, 64 + len(processed)) or
            request - copy != 112 or copy != int(end[1], 16) or configured != 40 or raw[:16] != processed[:16] or
            raw[20:24] != processed[20:24] or raw[28:33] != processed[28:33] or
            not 0 <= phase < limit <= interval <= 2000 or not 0 < effective <= requested <= interval):
        return dict(result, outcome='schedule_context_unverified')
    rows = []
    for line in tagged[3:-2]:
        match = re.fullmatch(r'B2_SCHEDULE entry address=0x([0-9a-f]{8}) raw=([0-9a-f]{104})', line)
        if (not match or int(match[1], 16) != cursor or not address_in_sram(cursor, 52) or
                any(row['address'] == cursor for row in rows)):
            return dict(result, outcome='schedule_record_chain_unverified')
        row = search_record(cursor, bytes.fromhex(match[2]), key)
        rows.append(row)
        cursor = row['next']
    if cursor != remaining:
        return dict(result, outcome='schedule_record_chain_unverified')
    result.update(group=group, configured=configured, key=key, interval=interval, requested_length=requested,
                  effective_length=effective, phase_raw=phase, limit=limit, remaining=remaining, records=rows)
    if remaining:
        return dict(result, outcome='schedule_capture_truncated')
    if with_parent:
        group_address = int(start[5], 16) if start[5] else 0
        result['parent'] = decode_parent(lines, tagged[-2], group_address, rows, phase)
    checked = [row for row in rows if row['included']]
    if any(not 0 <= row['start'] < row['test_period'] or not row['start'] <= row['end'] < 2 * row['test_period']
           for row in checked):
        return dict(result, outcome='schedule_interval_unverified')
    phases = []
    for candidate in range(phase + 1):
        conflicts = []
        for row in checked:
            modulo, period = candidate % row['test_period'], row['test_period']
            if inclusive_overlap(row['start'], row['end'], modulo, modulo + effective - 1, period):
                conflicts.append(row['key'])
        phases.append(dict(phase=candidate, conflicting_keys=conflicts))
    return dict(result, verified=not phases[-1]['conflicting_keys'], phases=phases,
                outcome='primary_intervals_replayed' if not phases[-1]['conflicting_keys'] else 'selected_interval_conflicts')


def join_radio(schedule, opening):
    member = opening['member']
    context = opening.get('vendor_context', {})
    radio = opening.get('vendor_radio', {})
    if not (schedule['verified'] and opening.get('label_before_create') and member.get('initialized') and
            schedule['group'] == member['set'] and context.get('confirmed') and radio.get('confirmed') and
            radio['stage'] >= 4):
        return dict(schedule, verified=False, outcome='schedule_or_proposal_identity_unverified')
    wire = context['records'][0]
    if ((int(wire['group']), int(wire['label']), int(wire['member']), int(wire['ticks'])) !=
            (member['set'], member['label'], 0, schedule['interval'])):
        return dict(schedule, verified=False, outcome='schedule_or_proposal_identity_unverified')
    phase_us = int(radio['maps'][0]['phase_us'])
    result = dict(schedule, proposal_instant=int(wire['instant']), proposal_generation=int(wire['generation']),
                  ws63_phase_us=phase_us, phase_matches_125_us_projection=phase_us == schedule['phase_raw'] * 125,
                  ws63_window_stage=radio['stage'], ws63_window_result=radio['result'])
    parent = result.get('parent')
    if parent and parent['verified'] and parent['member_parent'] != member.get('connection'):
        result['parent'] = dict(parent, verified=False, outcome='parent_handle_not_matched_to_host')
    return result
