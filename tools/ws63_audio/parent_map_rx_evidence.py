"""Decode the bounded T-side parent-map journal sampled by watchdog_progress."""

import re
import struct


SLOTS = 2
RECORDS = 8
RECORD = struct.Struct('<IIIIHH10sBB')
SLOT_BYTES = 4 + RECORDS * RECORD.size
SYMBOL = 'parent_map_rx_journal'
MASK = (1 << 32) - 1


def read_commands(address, words):
    if words * 4 != SLOTS * SLOT_BYTES:
        raise ValueError('unexpected parent map RX journal size')
    commands = []
    for slot in range(SLOTS):
        start = address + slot * SLOT_BYTES
        commands.extend([
            'if {[catch {',
            f'set map_seq [read_memory {start:#x} 32 1]',
            'if {$map_seq & 1} {error "map RX write in progress"}',
            f'if {{$map_seq && (![info exists map_last{slot}] || $map_seq != $map_last{slot})}} {{',
            f'set map_body [read_memory {start:#x} 32 {SLOT_BYTES // 4}]',
            f'set map_end [read_memory {start:#x} 32 1]',
            'if {$map_seq != $map_end || [lindex $map_body 0] != $map_seq} {error "map RX sequence changed"}',
            f'set map_last{slot} $map_seq',
            f'echo "MAP_RX_POINT $i|{slot}|$map_body"',
            '} else {',
            f'set map_last{slot} $map_seq',
            f'echo "MAP_RX_IDLE $i|{slot}|$map_seq"',
            '}',
            '} map_error]} {',
            f'echo "MAP_RX_GAP $i|{slot}|$map_error"',
            '}',
        ])
    return commands


def words(text, count):
    values = text.split()
    if len(values) != count or any(not re.fullmatch(r'0x[0-9a-fA-F]{1,8}', value) for value in values):
        raise ValueError('invalid map RX sample words')
    return [int(value, 16) for value in values]


def decode_slot(data):
    if len(data) != SLOT_BYTES:
        raise ValueError('short map RX slot')
    sequence = int.from_bytes(data[:4], 'little')
    if not sequence or sequence & 1:
        raise ValueError('empty or changing map RX slot')
    end = sequence // 2
    rows = []
    for ordinal in range(max(1, end - RECORDS + 1), end + 1):
        offset = 4 + ((ordinal - 1) % RECORDS) * RECORD.size
        order, generation, instant, reference, acb, event, channel_map, stage, phase = RECORD.unpack_from(data, offset)
        if (order != ordinal or not generation or instant >= 1 << 30 or not reference and event
                or stage not in (1, 2, 3) or phase not in ((3, 5) if stage == 3 else (0,))):
            raise ValueError('incoherent map RX slot entry')
        rows.append(dict(ordinal=order, generation=generation, instant=instant, reference=reference,
                         acb=acb, event=event, channel_map=channel_map.hex(), stage=stage, phase=phase))
    return sequence, rows


def observations(raw, watchdog):
    anchors = {row['index']: row for row in watchdog['samples']}
    resets = set(watchdog['rtc_backwards']) | set(watchdog['history_wdt_rises'])
    tags = ('MAP_RX_POINT', 'MAP_RX_IDLE', 'MAP_RX_GAP')
    seen, records, gaps, lost = set(), [], [], []
    last = [0] * SLOTS
    epoch = 0
    prev_sample = -1
    for line in raw.splitlines():
        tag, _, value = line.partition(' ')
        if tag not in tags:
            continue
        index, slot, field = value.split('|', maxsplit=2)
        index, slot = int(index), int(slot)
        if index not in anchors or not 0 <= slot < SLOTS or (index, slot) in seen or index < prev_sample:
            raise ValueError('duplicate or unanchored map RX sample')
        if index != prev_sample and index in resets:
            epoch += 1
            last = [0] * SLOTS
        prev_sample = index
        seen.add((index, slot))
        if tag == 'MAP_RX_GAP':
            gaps.append(dict(index=index, slot=slot, error=field))
            continue
        if tag == 'MAP_RX_IDLE':
            sequence = words(field, 1)[0]
            if sequence != last[slot]:
                gaps.append(dict(index=index, slot=slot, error='publication changed without snapshot'))
            continue
        packed = b''.join(word.to_bytes(4, 'little') for word in words(field, SLOT_BYTES // 4))
        sequence, rows = decode_slot(packed)
        if sequence <= last[slot]:
            gaps.append(dict(index=index, slot=slot, error='publication reset or duplicate within observed boot'))
            continue
        if rows[0]['ordinal'] > last[slot] // 2 + 1:
            lost.append(dict(index=index, slot=slot, first=last[slot] // 2 + 1, last=rows[0]['ordinal'] - 1))
        records.extend(dict(boot_epoch=epoch, slot=slot, sample=index, **row)
                       for row in rows if row['ordinal'] > last[slot] // 2)
        last[slot] = sequence
    missing = sorted([(index, slot) for index in anchors for slot in range(SLOTS) if (index, slot) not in seen])
    saturated = [i for i, seq in enumerate(last) if seq == MASK - 1]
    return dict(records=records, gaps=gaps, recorder_overwrites=lost, missing=missing,
                saturated_slots=saturated, observed_window_complete=bool(anchors) and not (gaps or lost or missing or saturated),
                scope='controller ingress, native LM action entry, or accepted settled timeline; not RF or map hardware readback')
