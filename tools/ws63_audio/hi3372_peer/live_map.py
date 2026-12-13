#!/usr/bin/env python3
"""Replay one FangGe child map sample and the paired 309 native map timeline, offline."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from map_replay import UART, board, require, schedule
from observe_309 import (LIVE_MAP_TRIAL, check_live_map_plan, MAP_INGRESS_TRIAL,
                         check_map_ingress_plan, MEMBER_RX_TRIAL, check_member_rx_plan,
                         TX_PD_TRIAL, check_tx_pd_plan, TX_WIRE_TRIAL, check_tx_wire_plan,
                         TX_PD_WINDOWS, B2_MAP_TRIAL, check_b2_map_plan, B2_MAP_WINDOWS,
                         RX_LEAD_TRIAL, check_rx_lead_plan, TX_DISPATCH_TRIAL, check_tx_dispatch_plan,
                         RX_HISTORY_TRIAL, check_rx_history_plan, INSTALL_CHECK_TRIAL, check_installation_plan)
from sed_channels import snapshot
from syncword_reference import encode


SAMPLE = re.compile(
    r'LIVE_MAP_SAMPLE via=(AP[02]) pc=(none|0x[0-9a-f]{1,8}) '
    r'env=(0x[0-9a-f]{1,8}) group=(0x[0-9a-f]{1,8}) ids=000001000200 group_ids=0008 '
    r'parent=([0-9a-f]{20}) child=([0-9a-f]{20}) event=([0-9]{1,10}) tx=([0-9]{1,12}) rx=([0-9]{1,12})')
END = re.compile(r'LIVE_MAP_END elapsed_ms=([0-9]{1,10}) restored=1')
ROUTE = re.compile(r'LIVE_MAP_ROUTE code0=(0x[0-9A-Fa-f]{8}) code1=(0x[0-9A-Fa-f]{8})')
ERRORS = (ValueError, KeyError, IndexError, TypeError, OSError)


def _records(trace):
    lines = trace.decode(errors='replace').splitlines()
    records = []
    for line in lines:
        match = re.search(r'LIVE_MAP_|OFFSET_TRACE cleanup=', line)
        if match:
            records.append(line[match.start():])
    missing = [v for v in records if v.startswith('LIVE_MAP_MISSING')]
    require(not missing, ' / '.join(missing))
    return records


def sample(trace):
    """Read only the single complete guarded capture, never partial register dumps."""
    return _sample(_records(trace))


def _sample(records):
    require(len(records) in (4, 5) and records[0] == 'LIVE_MAP_BEGIN', 'missing or repeated sample')
    route, read, end = ROUTE.fullmatch(records[1]), SAMPLE.fullmatch(records[-2]), END.fullmatch(records[-1])
    require(route and read and end, 'incomplete sample or unverified restoration')
    via, pc, env, group, parent, child, event, tx, rx = read.groups()
    env, group = int(env, 16), int(group, 16)
    require((via == 'AP0') == (pc == 'none'), 'stop PC inconsistent with AP')
    mapped = tuple(int(v, 16) for v in route.groups()) == (0x0c451503, 0xd80395be)
    require(mapped == (via == 'AP0') and records[2:-2] == ([] if mapped else ['OFFSET_TRACE cleanup=running']),
            'AP witness or hart restoration mismatch')
    require(all(a % 4 == 0 and 0x10000 <= a <= 0x20000-size
                for a, size in ((env, 480), (group, 116))) and
            (env+480 <= group or group+116 <= env), 'invalid or overlapping bmic owners')
    event, tx, rx = map(int, (event, tx, rx))
    require(event < 2**32 and max(tx, rx) < 2**39, 'invalid event or raw base width')
    maps = snapshot(*(int.from_bytes(bytes.fromhex(s), 'little') for s in (parent, child)))
    maps.pop('scope')  # This is a point sample, not a TXPD constructor stop.
    require(all(int(maps[k], 16) for k in ('parent', 'child')) and
            '2a3031312a3031312a30' not in (parent, child), 'empty or unavailable SED')
    return dict(via=via, pc=pc, env=hex(env), group=hex(group), elapsed_ms=int(end[1]),
                parent_raw=parent, child_raw=child, maps=maps, event=event, tx=tx, rx=rx,
                local_bases_equal_event=event == tx == rx)


MEMBER_RX = re.compile(
    r' ref=([0-9a-f]{8}) counts=([0-9a-f]{20}) length=([0-9a-f]{4}) route=([0-9a-f]{2})'
    r' h=([0-9a-f]{2}) ref_end=([0-9a-f]{8}) event_end=([0-9a-f]{8})$')
TX_PD = re.compile(
    r' tx_counts=(?P<done_unmarked>[0-9a-f]{4})(?P<retired_other>[0-9a-f]{4})'
    r' schedule124=(?P<schedule124>[0-9a-f]{8}) clean136=(?P<last_clean136>[0-9a-f]{8})'
    r' member48=(?P<member48>[0-9a-f]{4}) group36_38=(?P<group36>[0-9a-f]{4})(?P<group38>[0-9a-f]{4})'
    r' sed180_low9=(?P<sed180_low9>[0-9]{1,3}) sed26=(?P<sed26>[0-9a-f]{4})'
    r' sed100=(?P<sed100>[0-9a-f]{4}) sync=(?P<sync_word>[0-9a-f]{8})$')


def _pd_read(match):
    row = {k: int(v) if k == 'sed180_low9' else int.from_bytes(bytes.fromhex(v), 'little')
           for k, v in match.groupdict().items()}
    require(row['sed180_low9'] < 512, 'invalid SED+180 low bits')
    return row


def _pd_scope(reads, blocks):
    # bmic 3e156/160, 3e1b2/1ca and 3e1d0/1d6. Keep each comparison even
    # if the register values are changing between the two AP0 reads.
    config = ('member48', 'group36', 'group38', 'sed180_low9', 'sed26', 'sed100', 'sync_word')
    checks = [dict(member48_low9=r['sed180_low9'] == r['member48'] & 511,
                   group38=r['sed26'] == r['group38'], group36=r['sed100'] == r['group36'])
              for r in reads]
    a, b = reads
    x, y = blocks
    result = dict(reads=reads, install_checks=checks,
                  configuration_stable=all(a[k] == b[k] for k in config),
                  counter_delta=None, scope='G member counters and SED fields. +182 includes software '
                  'retirement. +136 may reflect empty RX. No TXPD length, RF, ACK or frame identity.')
    counters = ('done_unmarked', 'retired_other')
    if (0 < x['reference'] == x['reference_end'] == y['reference'] == y['reference_end'] < 1 << 30
            and x['event'] <= x['event_end'] <= y['event'] <= y['event_end']
            and all(a[k] <= b[k] for k in counters) and result['configuration_stable']
            and x['h'] == y['h'] and x['route'] == y['route']):
        result['counter_delta'] = {k: b[k] - a[k] for k in counters}
    return result


def _pd_peer(reads, control, t):
    """After transaction(), compare raw peer readbacks without equating event clocks."""
    rows = control['open']['vendor_install']['rows']
    phy, = rows['PHY_OBSERVE']
    radio, = rows['RADIO_BUDGET']
    require(all(int(r['generation']) == t['epoch'] and int(r['handle']) == t['handle']
                and int(r['result']) == int(r['irq']) == 0 and int(r['checks']) > 0 for r in (phy, radio))
            and int(radio['valid']) == 1 and int(radio['role']) == 1 and int(phy['mismatches']) == 0,
            'unbound T PHY or timing readback')
    low, high, upper0, upper1 = (int(phy[f'sync{i}']) for i in range(4))
    require(0 <= low <= 65535 and 0 <= high <= 65535 and upper0 == upper1 == 0,
            'unexpected T sync width')
    sync, model = low | high << 16, encode(int(t['pid'], 16), 0)
    ticks = int(radio['sed100'])
    return dict(t_sync_word=sync, pid_model=model, t_sed100=ticks,
                sync_matches_t=[r['sync_word'] == sync for r in reads],
                sed100_matches_t=[r['sed100'] == ticks for r in reads],
                t_matches_model=sync == model)


def _member_read(match, event):
    ref, raw, length, route, h, end, last = match.groups()
    def le(s):
        return int.from_bytes(bytes.fromhex(s), 'little')
    # +156 is a subset of +158. +152 is a subset of +160. Neither
    # should be added to the number of processed descriptors.
    nonempty, bit0, bit5, other, clean = (le(raw[i:i+4]) for i in range(0, 20, 4))
    return dict(event=event, event_end=le(last), reference=le(ref), reference_end=le(end),
                nonempty=nonempty, bit0=bit0, bit5=bit5, other=other, clean=clean,
                last_length=le(length), route=le(route), h=le(h))


def _member_scope(rows):
    a, b = rows
    result = dict(reads=rows, outcome='inconclusive', scope='G member statistics only. '
                  'Not an atomic event, lifetime total, Host delivery, payload or RF result.')
    if not 0 < a['reference'] == a['reference_end'] == b['reference'] == b['reference_end'] < 1 << 30:
        return dict(result, reason='missing or changed statistics reference')
    if not (a['event'] <= a['event_end'] <= b['event'] <= b['event_end']
            and a['route'] == b['route'] and a['h'] == b['h']):
        return dict(result, reason='unstable member configuration or event order')
    names = ('nonempty', 'bit0', 'bit5', 'other', 'clean')
    if (any(a[k] > b[k] for k in names) or
            any(r['nonempty'] > r['clean'] or r['bit5'] > r['other']
                or bool(r['nonempty']) != bool(r['last_length']) for r in rows)):
        return dict(result, reason='counter discontinuity or inconsistent length')
    if any(a[k] != b[k] for k in ('nonempty', 'last_length')):
        return dict(result, reason='nonempty count or length changed')
    if a['nonempty']:
        return dict(result, outcome='nonzero_rom_length_observed')
    if a['clean']:
        return dict(result, outcome='clean_without_nonzero_rom_length')
    if a['other'] or a['bit0']:
        return dict(result, outcome='only_error_counts_observed')
    return dict(result, reason='no processed descriptor evidence')


def rx_brackets(payload, start):
    """Short running reads. A matching counter is not evidence of RF gate timing."""
    control, nonempty, bit0, clean, mid, schedule, last_clean, length, end = struct.unpack(
        '<4H3IHI', bytes.fromhex(payload))
    require(start <= mid <= end, 'G event bracket moved backwards or wrapped')
    return dict(events=[start, mid, end], control=control, nonempty=nonempty, bit0=bit0, clean=clean,
                control_single_counter=start == mid, schedule_single_counter=mid == end,
                schedule124=schedule, last_clean136=last_clean, last_length=length)


def error_history(raw, member, bracket):
    """Decode one fixed 24-word observation. Never use a slot beyond the cursor.

    +232 advances before +234 is written. Discard the newest entry even if
    the cursor seems stable. Clean traffic and batches of 16 can reset the
    cursor. Bit-zero failures take a separate path and do not append here.
    """
    require(len(raw)==96, 'wrong error-history extent')
    w=struct.unpack('<24I',raw)
    events=[w[0],w[16],w[23]]
    require(bracket['events'][-1]<=events[0]<=events[1]<=events[2],
            'reordered G history or changed generation')
    n=w[4]&255
    end=w[12]&255
    other=[w[2]>>16,w[13]>>16]
    clean=[w[3]&65535,w[14]&65535]
    out=dict(sha256=hashlib.sha256(raw).hexdigest(),events=events,reference=[w[1],w[15]],
             cursor=[n,end],other=other,clean=clean,committed_prefix=[],branch_masks=[],
             accumulated_or=list(w[17:23]),or_single_counter=events[1]==events[2],
             outcome='unproven',scope='G local masked prefix only. Last entry excluded. Six shared OR '
             'words are separate, never individual descriptors, lengths, MIC results or packet identities.')
    require(n<=16 and end<=16,'invalid signed Controller error cursor')
    if not (0<w[1]==w[15]==member['reference']==member['reference_end']<1<<30):
        return dict(out,reason='changed statistics reference')
    if clean[0]!=clean[1] or clean[0]<bracket['clean'] or not member['other']<=other[0]<=other[1]:
        return dict(out,reason='clean arrival or counter discontinuity')
    if not (1<n<=end<16 and other[0]>=n-1 and other[1]-other[0]<15 and
            abs((end-n)-(other[1]-other[0]))<=1 and w[4]>>16==w[12]>>16):
        return dict(out,reason='no stable completed prefix or cursor reset')
    # The error-list mask retains bit 6, the branch predicate ignores it.
    prefix=list(struct.unpack_from('<15H',raw,18)[:n-1])
    require(all((x & ~0x3b7f)==0 and not x&1 and x&0x3b3f for x in prefix),
            'not a committed non-bit0 error mask')
    return dict(out,outcome='masked_prefix',committed_prefix=prefix,branch_masks=[x&0x3b3f for x in prefix])


def ap0_fields(trace, *, member_rx=False, tx_pd=False, bracket=False, history=False):
    """Keep both reads. Map stability cannot substitute for counter stability."""
    rows = _records(trace)
    require(not tx_pd or member_rx, 'TX timing requires member RX')
    require(not bracket or tx_pd, 'RX bracket requires TX timing')
    require(not history or bracket, 'error history requires bracketed AP0 RX')
    suffixes, pd, compact, histories = [], [], [], []
    if member_rx:
        for i in (2, 3):
            if history:
                match = re.search(r' rx_history=([0-9a-f]{192})$', rows[i]) if i < len(rows) else None
                require(match, 'missing G error history')
                histories.append(bytes.fromhex(match[1]))
                rows[i] = rows[i][:match.start()]
            if bracket:
                match = re.search(r' rx_bracket=([0-9a-f]{52})$', rows[i]) if i < len(rows) else None
                require(match, 'missing G short RX brackets')
                compact.append(match[1])
                rows[i] = rows[i][:match.start()]
            if tx_pd:
                match = TX_PD.search(rows[i]) if i < len(rows) else None
                require(match, 'missing G TX timing fields')
                pd.append(_pd_read(match))
                rows[i] = rows[i][:match.start()]
            match = MEMBER_RX.search(rows[i]) if i < len(rows) else None
            require(match, 'missing member RX bracket')
            suffixes.append(match)
            rows[i] = rows[i][:match.start()]
    require(len(rows) == 5 and all(SAMPLE.fullmatch(row) for row in rows[2:4]),
            'expected two adjacent AP0 records')
    reads = [_sample([*rows[:2], row, rows[-1]]) for row in rows[2:4]]
    a, b = reads
    require(a['via'] == b['via'] == 'AP0' and a['env'] == b['env'] and a['group'] == b['group'],
            'missing AP0 witness or changed owner')
    result = dict(reads=reads, map_bytes_equal=all(a[k] == b[k] for k in ('parent_raw', 'child_raw')),
                  whole_read_equal=a == b)
    if member_rx:
        blocks = [_member_read(s, r['event']) for s, r in zip(suffixes, reads)]
        result['member_rx'] = _member_scope(blocks)
        result['whole_read_equal'] &= (blocks[0] == blocks[1] and a['event'] == blocks[0]['event_end']
                                       and blocks[0]['reference'] == blocks[0]['reference_end'])
        if tx_pd:
            result['tx_pd'] = _pd_scope(pd, blocks)
            result['whole_read_equal'] &= pd[0] == pd[1]
            if bracket:
                short = [rx_brackets(raw, m['event_end']) for raw, m in zip(compact, blocks)]
                require(short[0]['events'][-1] <= b['event'], 'overlapping G reads or changed epoch')
                result['rx_brackets'] = short
                result['whole_read_equal'] &= short[0] == short[1] and a['event'] == short[1]['events'][-1]
                if history:
                    hist=[error_history(raw,m,t) for raw,m,t in zip(histories,blocks,short)]
                    require(hist[0]['events'][-1]<=b['event'],'overlapping G history samples')
                    result['error_history']=hist
                    result['whole_read_equal'] &= hist[0]==hist[1] and a['event']==hist[1]['events'][-1]
    return result


def follower(raw, *, b2=False):
    """Validate the T edge history separately from the RXPD ledger and STOP result."""
    require(raw.count(b'[AUDIOCTRL] FIRST_PARENT_MAP ') == 1, 'first parent witness count')
    expected = dict(service_channel_map_binding_version=1, vendor_child_map_version=1,
                    service_channel_first_parent_version=1)
    if b2:
        expected['vendor_b2_map_version'] = 1
    m = board(raw, expected)
    require(m['checks']['vendor_child_map'], 'unbound T centre projection')
    edges = schedule(m)
    model = 'b2_centres' if b2 else 'and'
    require(all(model in e['t_consistent_with'] for e in edges), 'unexpected T projection')
    plan = m['plan']
    return dict(parent=plan['parent'], epoch=plan['child'], handle=plan['handle'],
                installation=plan['installation'], instant=plan['anchor'],
                pid=bytes.fromhex(plan['wire'])[22:25][::-1].hex(),
                events=m['header']['events'], fault=m['header']['fault'], edges=edges)


def transaction(control, t):
    """Join internal slot 0 / member index 2 to the external set via the returned handle."""
    op, ctl = control['open'], control['controller']
    paths, hci = op['host_paths'], op['member_hci']
    require(control['protected'] and control['control_identity']['confirmed'] and
            op['ssap_open'] and op['hi3372_member_up'] and op['ws63_ready'] and
            op['label_before_create'] and hci['complete'] and not hci['overflow'],
            'missing protected OPEN or member')
    reply = ctl['raw_set']
    require(ctl['set_opcode'] == 0x2811 and ctl['configured'] and
            (reply['status'], reply['returned_set'], reply['returned_member_count'],
             reply['returned_member_handle']) == (0, 8, 1, 0xa2), 'wrong group receipt')
    # Do not compare a G-local generation or handle against T-local counters.
    require(paths['same_member'] and paths['ready'] and not paths['conflicts'] and
            (paths['connection'], paths['group_handle'], paths['set'], paths['label'],
             paths['handle']) == (1, 0, 8, 0, 0xa2) and
            (hci['generation'], hci['conn'], hci['set'], hci['handle']) ==
            (paths['generation'], 1, 8, 0xa2) and
            [(x['name'], x['confirmed']) for x in paths['operations'][:2]] ==
            [('set_tx', True), ('set_rx', True)], 'wrong G member or paths')
    ctx, ingress = op['vendor_context'], op['vendor_ingress']
    radio, install = op['vendor_radio'], op['vendor_install']
    require(ingress['complete'] and control['b2_queue']['confirmed'] and ctx['confirmed'] and
            radio['confirmed'] and install['confirmed'], 'unverified B2 or T installation')
    b0, b2 = ingress['records']
    require([b0['opcode'], b2['opcode']] == ['00b0', '00b2'] and
            b0['peer'] == b2['peer'] == 'eeef339b8d5c', 'unexpected B0/B2 or peer')
    context, = ctx['records']
    plan, = install['rows']['QUERY_VENDOR_PLAN']
    child, = install['rows']['QUERY_VENDOR_CHILD']
    edge = t['edges'][0]
    require((int(context['group']), int(context['label']), int(context['member'])) == (8, 0, 0)
            and int(context['generation']) == int(child['generation']) == t['parent']
            and int(plan['epoch']) == int(child['epoch']) == t['epoch']
            and int(child['handle']) == t['handle'] and plan['pid'] == t['pid']
            and int(plan['instant']) == int(context['instant']) == t['instant']
            and radio['maps'][0]['parent_sed'] == edge['parent_sed'],
            'T first live map or installation differs from B2')
    return dict(g_generation=paths['generation'], g_connection=paths['connection'],
                g_local_group=paths['group_handle'], g_handle=paths['handle'], external_set=paths['set'],
                label=paths['label'], member_slot=int(context['member']), t_acb=int(context['acb']),
                peer=b2['peer'], b2=b2['pdu'], instant=t['instant'], pid=t['pid'])


def compare(g, t):
    """Match by map contents. Do not assign a sampled field to an on-air event."""
    parent, child = g['maps']['parent'], g['maps']['child']
    edges = t['edges']
    first = edges[0]['g_candidates']['and']
    parents = [e for e in edges if e['parent_sed'] == parent]
    diagnostic = dict(first_intersection=first, matches_first=child == first,
                      parent_matches=[e['revision'] for e in parents],
                      t_child_matches=[e['revision'] for e in edges if child == e['t_live']],
                      selected='insufficient', discriminated=False)
    if len(parents) != 1:
        return dict(diagnostic, reason='parent absent or repeated')
    edge, = parents
    start = edge['event']
    stop = next((e['event'] for e in edges if e['event'] > start), t['events'])
    current = edge['g_candidates']['and']
    diagnostic.update(current_intersection=current, matches_current=child == current,
                      t_event_range=[start, stop-1], local_event_inside=start <= g['event'] < stop)
    if start == 0 or first == current:
        return dict(diagnostic, reason='no distinct updated parent projection')
    # Arbitrary-PC stops can bisect a base change. Keep the literal map comparisons even then.
    if not g['local_bases_equal_event'] or not start < g['event'] < stop-1:
        return dict(diagnostic, reason='raw counters disagree or outside revision interior')
    choice = ('first_intersection' if child == first else
              'updated_intersection' if child == current else 'neither_intersection')
    return dict(diagnostic, selected=choice, discriminated=True)


def ap0_words(lines, index, count):
    """Read CSW, saved TAR, DRW, restored TAR. Caller must pin the Tcl read order."""
    seq = lines[index:index+4*count]
    require(len(seq) == 4*count and all(re.fullmatch(r'0x[0-9a-f]{8}', v) for v in seq),
            'missing or interleaved AP0 word')
    require(all(seq[i] == '0x43800042' and seq[i+1] == seq[i+3] == '0x00000000'
                for i in range(0, len(seq), 4)), 'AP0 access mode or cursor changed')
    return [int(v, 16) for v in seq[2::4]]


def running_reads(trace):
    """Decode only the 64aefda8f AP0 echo sequence, never replace sample()."""
    lines = trace.decode(errors='replace').splitlines()
    route = 'LIVE_MAP_ROUTE code0=0x0c451503 code1=0xd80395be'
    missing = 'LIVE_MAP_MISSING reason=unstable running sample'
    require([s for s in lines if 'LIVE_MAP_' in s] == ['LIVE_MAP_BEGIN', route, missing]
            and lines.count('PEER_STAGE_OK=boot') == 1 and not any('OFFSET_TRACE' in s for s in lines),
            'not the failed running AP0 double read')
    start = lines.index(route) + 1
    stop = lines.index(missing)
    require(ap0_words(lines, start-9, 2) == [0x0c451503, 0xd80395be] and
            lines[start+160:stop] == ['0x00000001', '0x00000000', 'adapter speed: 100 kHz',
                '0x20000477', '0x00000000', '0x00000001', '0x74770001', '0x43800042',
                '0x00000000', '0x00000007', '0x00000000', '0x74770001', '0x43800042',
                '0x00000000', '0x000c0c82', '0x00000000', '0x00000001', '0x00000000'],
            'incomplete running aperture or post-read context')
    out = []
    for index in (start, start+80):
        row = ap0_words(lines, index, 20)
        limit, base, member, group, ids, slot, gid, back, event = row[:9]
        require(limit & 255 > 2 and base == 0x3778 and ids == 0x10000 and slot & 65535 == 2
                and gid & 65535 == 0x800 and back == member and not (group | member) & 3
                and 0x10000 <= member <= 0x20000-480 and 0x10000 <= group <= 0x20000-116
                and (member+480 <= group or group+116 <= member), 'inconsistent slot ancestry')

        def field(i):
            # +28 and +32 low, then +116 high and +120 low.
            a, b, c, d = row[i:i+4]
            return a | ((b & 65535) << 32) | ((c >> 16) << 48) | ((d & 65535) << 64)

        parent, child = field(9), field(13)
        maps = snapshot(parent, child)
        maps.pop('scope')
        require(all(int(maps[k], 16) for k in ('parent','child')), 'empty map')
        tx, mid, rx = row[17:]
        out.append(dict(log_lines=[index+1, index+80], env=hex(member), group=hex(group),
                        parent_raw=parent.to_bytes(10, 'little').hex(),
                        child_raw=child.to_bytes(10, 'little').hex(), maps=maps, event=event,
                        tx=tx | ((mid & 127) << 32), rx=(mid >> 16) | ((rx & 0x7fffff) << 16)))
    require(out[0]['env'] == out[1]['env'] and out[0]['group'] == out[1]['group']
            and out[0]['maps'] == out[1]['maps'], 'changed owner or map fields')
    require(any(out[0][k] != out[1][k] for k in ('event','tx','rx')), 'missing counter change')
    return out


def explain_unstable(trial, result):
    """Supplementary field observations. The original verdict and exit code stand."""
    from compare_native_parent import review as review_control
    require(not result['bound'] and 't' in result and list(result['errors']) == ['g'],
            'expected original unbound read with T evidence')
    manifest = (trial/'frozen.sha256').read_bytes()
    require(hashlib.sha256(manifest).hexdigest() ==
            'cc398924c5f169aa6d0426a828a2d7d572156c0ba29cc9b476fccf64503652bd',
            'unknown observer or transport version')
    trace = (trial/'observed-3372/normal-restart.log').read_bytes()
    require(hashlib.sha256(trace).hexdigest() ==
            '6da45f5394f871b5efa637a68540a6b341c8856b09cec20b16603ee408e9300f',
            'different AP0 echo sequence')
    identity = transaction(review_control(trial.resolve()), result['t'])
    reads = running_reads(trace)
    p, c = (reads[0]['maps'][name] for name in ('parent','child'))
    edges = result['t']['edges']
    return dict(scope='Non-atomic raw AP0 fields only. No accepted sample, event binding or RF attribution.',
                identity=identity, reads=reads, parent_revisions=[e['revision'] for e in edges if e['parent_sed']==p],
                child_revisions=[e['revision'] for e in edges if e['t_live']==c])


def review(trial):
    from compare_native_parent import review as review_control

    trial = trial.resolve()
    report = dict(version=1, trial=trial.name, diagnostic_only=True, performance_eligible=False,
                  bound=False, errors={}, scope='One G register sample vs T installed edges. Local counters '
                  'are a consistency check only. No cross-clock, exact RF event, lifetime or PCM verdict.')
    try:
        plan = (trial/'plan.json').read_bytes()
        ingress = trial.name != LIVE_MAP_TRIAL
        tx_pd = trial.name in TX_PD_WINDOWS
        member_rx = trial.name == MEMBER_RX_TRIAL or tx_pd
        history = trial.name in (RX_HISTORY_TRIAL, INSTALL_CHECK_TRIAL)
        if trial.name == INSTALL_CHECK_TRIAL:
            check_installation_plan(json.loads(plan))
        elif history:
            check_rx_history_plan(json.loads(plan))
        elif trial.name == TX_DISPATCH_TRIAL:
            check_tx_dispatch_plan(json.loads(plan))
        elif trial.name == RX_LEAD_TRIAL:
            check_rx_lead_plan(json.loads(plan))
        elif trial.name == B2_MAP_TRIAL:
            check_b2_map_plan(json.loads(plan))
        elif trial.name == TX_WIRE_TRIAL:
            check_tx_wire_plan(json.loads(plan))
        elif tx_pd:
            check_tx_pd_plan(json.loads(plan))
        elif member_rx:
            check_member_rx_plan(json.loads(plan))
        elif ingress:
            require(trial.name == MAP_INGRESS_TRIAL, 'wrong diagnostic window')
            check_map_ingress_plan(json.loads(plan))
        else:
            check_live_map_plan(json.loads(plan))
        directory = trial/'observed-3372'
        receipt = json.loads((directory/'result.json').read_bytes())
        trace = (directory/'normal-restart.log').read_bytes()
        report.update(plan_sha256=hashlib.sha256(plan).hexdigest(),
                      trace_sha256=hashlib.sha256(trace).hexdigest())
        require(receipt['vendor_install_boot_sha256'] == report['trace_sha256'] and
                receipt['plan_sha256'] == report['plan_sha256'] and receipt['boot_exit'] == 0 and
                receipt['live_map_trigger']['status'] == 'issued', 'unbound G trace or missing trigger')
        if ingress:
            if tx_pd:
                require(type(receipt.get('vendor_tx_pd_version')) is int and receipt['vendor_tx_pd_version'] == 1
                        and receipt.get('live_map_delay_ms') == json.loads(plan)['live_map_delay_ms'],
                        'missing G TX timing scope')
            else:
                require('vendor_tx_pd_version' not in receipt, 'unexpected G TX timing scope')
            if member_rx:
                require(receipt.get('member_rx_version') == 1 and receipt.get('live_map_ap0_only') is True,
                        'missing member RX scope')
            bracket = trial.name in B2_MAP_WINDOWS
            if bracket:
                require(all(type(receipt.get(k)) is int and receipt[k] == 1
                            for k in ('vendor_b2_map_version', 'rx_bracket_version')), 'unbound RX brackets')
            if history:
                require(type(receipt.get('rx_history_version')) is int and receipt['rx_history_version'] == 1,
                        'missing member RX history scope')
            else:
                require('rx_history_version' not in receipt, 'unexpected member RX history scope')
            report['ap0'] = ap0_fields(trace, member_rx=member_rx, tx_pd=tx_pd, bracket=bracket, history=history)
            if history:
                from iob_control_evidence import read_pair
                read_pair(trace, report['ap0'], bracket=True)
            require(report['ap0']['map_bytes_equal'], 'maps changed during AP0 reads')
            report['g'] = report['ap0']['reads'][0]
        else:
            report['g'] = sample(trace)
    except ERRORS as exc:
        report['errors']['g'] = str(exc)
    try:
        data = (trial/UART).read_bytes()
        t = json.loads((trial/'observe/result.json').read_bytes())
        start = t['reset_boundary']['offset']
        report['uart_sha256'] = hashlib.sha256(data).hexdigest()
        require(t['uart_sha256'] == report['uart_sha256'] and t['boot_count'] == 1 and
                0 <= start < len(data), 'T UART identity')
        report['t'] = follower(data[start:], b2=trial.name in B2_MAP_WINDOWS)
    except ERRORS as exc:
        report['errors']['t'] = str(exc)
    if not report['errors']:
        try:
            control = review_control(trial)
            report['identity'] = transaction(control, report['t'])
            report['comparison'] = compare(report['g'], report['t'])
            if ingress:
                report['ap0']['comparisons'] = [compare(s, report['t']) for s in report['ap0']['reads']]
                report['ap0']['map_fields_bound'] = True
                if tx_pd:
                    pd = report['ap0']['tx_pd']
                    pd['peer'] = _pd_peer(pd['reads'], control, report['t'])
                if not report['ap0']['whole_read_equal']:
                    report['comparison'].update(selected='insufficient', discriminated=False,
                                                reason='non-atomic AP0 reads')
                    raise ValueError('only stable map fields, no whole-event sample')
            report['bound'] = True
        except ERRORS as exc:
            report['errors']['join'] = str(exc)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('--explain-unstable', action='store_true',
                        help='retain FAIL and show separately reconstructed AP0 fields for the original window')
    args = parser.parse_args()
    result = review(args.trial)
    if args.explain_unstable:
        try:
            result['supplement'] = explain_unstable(args.trial, result)
        except ERRORS as exc:
            result['errors']['supplement'] = str(exc)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['bound'] and result['comparison']['discriminated'] else 1)
