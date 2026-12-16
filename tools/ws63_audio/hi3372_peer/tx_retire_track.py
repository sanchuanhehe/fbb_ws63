#!/usr/bin/env python3
"""Offline retirement evidence for pinned 309 and G application pairs. No RF or delivery verdict."""
import argparse
from collections import Counter
import json
import re
import struct
import sys

from map_replay import replay, require
import media_evidence as media
import tx_retire_relation as old
from observe_309 import (TX_RETIRE_BUILD, TX_RETIRE_TRIAL, check_tx_retire_build,
                         check_tx_retire_plan, MEMBER_HISTORY_TRIAL, check_member_history_plan,
                         MEMBER_QUEUE_TRIAL, MEMBER_AUTH_TRIAL, check_rx_edge_build,
                         CCM_DUAL_TRIAL, CCM_DUAL_BUILD, PARENT_IV_TRIAL, PARENT_IV_BUILD,
                         AC1_TRIAL, AC1_BUILD, AC1_MANIFEST, AC1_ELF, AC1_READBACK, AC1_REVISION, check_ac1_build,
                         RX_EDGE_BUILD, RX_EDGE_MANIFEST, RX_EDGE_ELF, RX_EDGE_READBACK, RX_EDGE_REVISION)
from sed_channels import RF

WORD = struct.Struct('>8H2I')
MARK = b'[AUDIOPCM] TX_RETIRE_'
HALF = 1 << 29
MASK = (1 << 30) - 1
PC = 0x3494c2  # TX_RETIRE only


def edge_return_pc(elf, symbols, *, build=RX_EDGE_BUILD):
    """Keep layout-specific pins and check the actual retirement and RX hook edges."""
    from native_prepare_evidence import section_bytes
    require(build in (RX_EDGE_BUILD, AC1_BUILD, PARENT_IV_BUILD, CCM_DUAL_BUILD), 'unknown RX_EDGE build')
    plat = 0x238690
    dual = build == CCM_DUAL_BUILD
    if dual:
        plen, btc = 0x6f424, 0x337fc0
        flush, teardown, free, clock, sample = 0x34a558, 0x34b2fc, 0x28fff0, 0x278f0e, 0x28f212
        isr, phase, edge, selector = 0x2804fa, 0x282dc8, 0x27f702, 0x2916fc
    elif build == PARENT_IV_BUILD:
        plen, btc = 0x6ec64, 0x337800
        flush, teardown, free, clock, sample = 0x349d98, 0x34ab3c, 0x28fe08, 0x278da6, 0x28f06e
        isr, phase, edge = 0x280396, 0x282c24, 0x27f59e
    elif build == AC1_BUILD:
        plen, btc = 0x6eae4, 0x337680
        flush, teardown, free, clock, sample = 0x349c18, 0x34a9bc, 0x28fd50, 0x278cee, 0x28efb6
        isr, phase, edge = 0x2802de, 0x282b6c, 0x27f4e6
    else:
        plen, btc = 0x6e71c, 0x3372b8
        flush, teardown, free, clock, sample = 0x349850, 0x34a5f4, 0x28f9c4, 0x278b4e, 0x28ec2a
    host = section_bytes(elf, dict(index=21, address=plat, size=plen))
    controller = section_bytes(elf, dict(index=24, address=btc, size=0x235ea))
    expected = {'evt_task_gle_iob_flush_and_free_txnode': (flush, 126),
                'evt_task_gle_iob_free_tx_prog_queue': (teardown, 60),
                'evt_task_gle_iob_tx_node_free': (free, 356),
                '__wrap_dts_gle_read_cur_clock': (clock, 30),
                'ws63_native_tx_flush_clock': (sample, 160)}
    if build != RX_EDGE_BUILD:
        expected.update(evt_task_gle_iob_process_rx_desc_isr=(isr, 0x464 if dual else 0x424),
                        ws63_native_iob_rx_phase_record=(phase, 0x32e), rxpd_edge=(edge, 0x92))
        if dual:
            expected['ws63_ccm_selector_pd_locked'] = (selector, 0x290)
    names = [p for line in symbols.splitlines() if (p := line.split()) and p[-1] in expected]
    require(sorted(names) == sorted([f'{address:08x}', f'{size:08x}', 't' if name == 'rxpd_edge' else 'T', name]
                                    for name, (address, size) in expected.items()), 'RX_EDGE FUNC identity')

    def jal(code, base, site, target):
        word, = struct.unpack_from('<I', code, site-base)
        offset = ((word>>21 & 1023)<<1 | (word>>20 & 1)<<11 | (word & 0xff000)) - ((word>>31)<<20)
        require(word & 0xfff == 0xef and site+offset == target, 'RX_EDGE retirement JAL')
        return site+4

    # The wrapper recognizes the clock call by return address flush+12.
    jal(controller, btc, flush+8, clock)
    i = clock-plat+8
    require(host[i:i+8] == b'\x9f\x07'+struct.pack('<I',flush)+b'\xb1\x07', 'RX_EDGE clock caller')
    jal(host, plat, clock+22, sample)
    if build != RX_EDGE_BUILD:
        # Independently bind the receive window to the linked descriptor hook.
        # Phase sampling precedes the DONE gate on word+26. rxpd_edge runs
        # before the 0x3b3f software rejection, not at application delivery.
        if dual:
            jal(host, plat, isr+0xf6, phase)
            jal(host, plat, isr+0x162, edge)
            jal(host, plat, isr+0x1e0, selector)
            gates = (
                (isr+0xfa, '12478147635607003c2c383c9ba7e710'),  # DONE, +26/+27 or zero
                (isr+0x134, '93da5700'),                         # length = word >> 5
                (isr+0x182, '1f0a3f3b0000337a4c01'),             # mask after RX_EDGE
                (isr+0x1b8, 'c20a93da0a0163830a02'),             # skip selector on zero
                (isr+0x1d8, 'd6886a8789466e86'),                 # length, event, RX
                (isr+0x1e4, 'e3070ce29247e3d407e2e3120ae2'))     # owner, DONE, mask
        else:
            jal(host, plat, isr+0xf8, phase)
            jal(host, plat, isr+0x168, edge)
            gates = ((isr+0xfc, '014a63d70b003c2c034ab4011baa4711'),  # DONE, +26/+27
                     (isr+0x186, '9f0a3f3b0000b37a5c01'))             # mask after capture
        for site, literal in (*gates,
                (clock+0x12, '6394f400'),                   # clock return-PC guard
                (edge+0x28, '13d4570019cc23209522'),       # first non-empty word >> 5
                (edge+0x74, '63560700d821dc319b27f710')):  # DONE, +4/+5
            value = bytes.fromhex(literal)
            require(host[site-plat:site-plat+len(value)] == value, 'AC1 observation gate')
    jal(controller, btc, teardown+44, free)  # same free function, never the normal return PC
    return jal(controller, btc, flush+94, free)


def checked_edge_pc(build):
    if build.name == CCM_DUAL_BUILD:
        old.t.check_ccm_dual_build(build)
        digest, revision, elf = old.t.CCM_DUAL_MANIFEST, old.t.CCM_DUAL_REVISION, old.t.CCM_DUAL_ELF
    elif build.name == PARENT_IV_BUILD:
        old.t.check_parent_iv_build(build)
        digest, revision, elf = old.t.PARENT_IV_MANIFEST, old.t.PARENT_IV_REVISION, old.t.PARENT_IV_ELF
    elif build.name == AC1_BUILD:
        check_ac1_build(build)
        digest, revision, elf = AC1_MANIFEST, AC1_REVISION, AC1_ELF
    else:
        check_rx_edge_build(build)
        digest, revision, elf = RX_EDGE_MANIFEST, RX_EDGE_REVISION, RX_EDGE_ELF
    manifest = json.loads(old.read_checked(build/'manifest.json', digest))
    require(manifest['repository']['base_commit'] == revision and
            manifest['files']['ws63-audio.elf']['sha256'] == elf and
            not (build/'symbols.txt').is_symlink(), 'RX_EDGE linked image')
    symbols = old.read_checked(build/'symbols.txt', manifest['files']['symbols.txt']['sha256'])
    return edge_return_pc(old.read_checked(build/'ws63-audio.elf', elf), symbols.decode(), build=build.name)


def decode(raw, identity, count):
    """The 12 text words start with the high nibble, regardless of CPU byte order."""
    scope = old.row(raw, 'TX_RETIRE_TRACK',
                    'version parent source epoch handle count capacity overflow words')
    require(4 <= count <= 300 and scope == dict(identity, version=1, count=count, capacity=300,
            overflow=0, words=12, irq=0), 'track scope or coverage')
    lines = [x for x in raw.splitlines(keepends=True) if MARK in x]
    require(lines[0].startswith(MARK + b'TRACK ') and lines[0].endswith(b'\n')
            and len(lines) == raw.count(MARK) == 1 + (count+2)//3, 'track framing')
    rows = []
    for line in lines[1:]:
        block = re.fullmatch(rb'\[AUDIOPCM\] TX_RETIRE_BLOCK offset=(0|[1-9][0-9]{0,2}) '
                             rb'data=([0-9a-f]{48,144})\r?\n', line)
        require(block and int(block[1]) == len(rows)
                and len(block[2]) == min(count-len(rows), 3)*2*WORD.size, 'block order or size')
        for values in WORD.iter_unpack(bytes.fromhex(block[2].decode('ascii'))):
            ticket, event, retired, pd, head, r8, r10, flags, coarse, deadline = values
            require(ticket == len(rows)+1 and coarse <= MASK and event <= retired
                    and pd > 0 and head > 0, 'bad ticket or event')
            delta = (coarse-deadline) & MASK
            # This is an observed operand relation. Sampling does not prove atomicity.
            expiry = delta <= HALF if flags & 8 else None
            rows.append(dict(ticket=ticket, event=event, retire_event=retired,
                             retire_delta=retired-event, pd=pd, head=head, r8=r8, r10=r10, flags=flags,
                             observed=old.raw_bucket(r8, r10), adjusted=coarse, deadline=deadline,
                             delta=delta, deadline_met=expiry, either_status=bool((r8 | r10) & 128)))
    return rows


def reconcile(rows, first, ledger, lo, hi):
    require(len(rows) == hi-lo+1 == ledger['returned'] and len(first) == 4, 'coverage')
    require(all(sum(x['observed'] == name for x in rows) == ledger[name] for name in old.BINS)
            and (rows[-1]['r8'], rows[-1]['r10']) == (ledger['last8'], ledger['last10']),
            'retired words vs TX_LEDGER')
    for n, x in enumerate(rows):
        require(x['event'] == lo+n, 'non-contiguous programming')
        if n < 4:
            a = first[n]
            require(all(x[k] == a[k] for k in ('ticket', 'event', 'head', 'pd', 'retire_delta'))
                    and all(x[k] == a['words'][k] for k in ('r8', 'r10', 'retire_event')), 'startup')
        prior = rows[n-1] if n else None
        x['head_owner'] = ('self' if x['head'] == x['pd'] else
                           'previous_candidate' if prior and prior['pd'] == x['head']
                           and prior['retire_event'] >= x['event'] else 'unknown')
    # A same-event relation alone cannot establish intra-event ordering.
    return all(x['flags'] == 255 for x in rows)


def distribution(rows, key):
    return dict(sorted(Counter(str(x[key]) for x in rows).items()))


def relative_tick(sample, nominal):
    """Signed displacement in the native 30-bit, 125 us coarse domain."""
    delta = (sample - nominal) & MASK
    require(delta != HALF, 'ambiguous half-cycle displacement')
    return delta if delta < HALF else delta - MASK - 1


def after_program(rows, budget):
    """One-packet FT1 follower only. Use a lower bound on configuration-to-deadline.

    For the frozen ELF, judge_flush occurs before programming. With one
    new packet, repetition and interval, role T adds first time + 1.
    The unsigned latency byte can only increase that increment. This
    constrains the clock read, not RF airtime or which END path was used.
    """
    require(budget['role'] == budget['valid'] == budget['env_events'] == 1
            and budget['sed62'] & 8191 == (budget['sed98'] >> 8) & 15 == 1
            and budget['sed100'] == 26 and budget['sed156'] & 511 == 13, 'different deadline profile')
    by_event = {x['event']: x for x in rows}
    require(len(by_event) == len(rows), 'multiple loads in one event')
    for x in rows:
        j = x['retire_event']
        current = by_event.get(j)
        bound = None
        if current is x:
            reason = 'same_event'
        elif (current and x['event'] + 1 == j and current['head'] == x['pd']
              and current['pd'] != x['pd'] and current['ticket'] == x['ticket'] + 1):
            bound = relative_tick(x['adjusted'] + (budget['sed156'] & 511) + 1, current['deadline'])
            reason = 'later_clock' if bound > 0 else 'unresolved'
        else:
            reason = 'unresolved'
        x['coarse_lower_bound'] = bound
        x['after_program'] = reason
    return distribution(rows, 'after_program')


def clock_groups(rows, track, anchor, period):
    """Condition on the installed nominal group clock, not on local TX time.

    Two nodes may retire together. A shared adjusted value does not prove
    that the same invocation returned both, so count *events*, never calls.
    """
    require(0 <= anchor <= MASK and period == 80 and track['first'] == 0, 'anchor or group period')
    groups = {}
    deadlines = Counter()
    for x in rows:
        j = x['retire_event']
        require(x['flags'] == 255 and j < len(track['codes']), 'retirement outside clock coverage')
        adjusted = x['adjusted']
        phase = relative_tick(adjusted, anchor + j*period)
        expires = relative_tick(x['deadline'], anchor + x['event']*period)
        deadlines[expires] += 1
        kind = old.rx_class(track['legend'][track['codes'][j]])
        g = groups.setdefault(j, dict(event=j, rx_class=kind, adjusted=adjusted, relative=phase, tickets=[]))
        require(g['adjusted'] == adjusted and len(g['tickets']) < 2, 'split samples in retirement group')
        g['tickets'].append(x['ticket'])
    bins = {}
    for g in groups.values():
        bins.setdefault(str(g['rx_class']), Counter())[g['relative']] += 1
    return dict(anchor=anchor, group_ticks=period, units_us=125, groups=list(groups.values()),
                dual_returns=sum(len(g['tickets']) == 2 for g in groups.values()),
                by_rx_class=bins, deadline_from_program_group=deadlines,
                scope='Conditional T adjusted coarse clock at retirement. No END, TX, MIC or RF verdict.')


def assess(rows, track, predictions, ledger):
    require([v['event'] for v in predictions] == list(range(len(predictions))) and track['first'] == 0
            and [v['code'] for v in predictions] == list(track['codes']), 'different RX prediction domain')
    physical = [RF.index(v['t_2mhz_rf']) for v in predictions]
    def matches(x, when):
        return (x['r8'] & 127) == physical[when] if when < len(physical) else None
    for x in rows:
        event = x['event']
        require(event < len(physical), 'missing programmed RX group')
        x['rx_class'] = old.rx_class(track['legend'][track['codes'][event]])
        x['program_index_match'] = matches(x, event)
        x['retire_index_match'] = matches(x, x['retire_event'])
    summary = {k: distribution(rows,k) for k in ('rx_class','observed','head_owner','flags','r10',
               'deadline_met','either_status','retire_delta','program_index_match','retire_index_match')}
    controls = {}
    for shift in old.SHIFTS:
        model = old.compare(track, rows[0]['event'], rows[-1]['event'], rows[:4], ledger, shift)
        if model['supported']:
            failed = [x['ticket'] for x,b in zip(rows,model['predicted_by_base'])
                      if b != x['observed'] or x['retire_delta'] != int(b == 'raw88')]
            model.update(matches=len(rows)-len(failed), mismatches=failed)
        controls[str(shift)] = model
    return dict(distributions=summary, controls=controls)


def fault_outlet(raw, scope):
    """Observe local output wall time only, after the parked session boundary."""
    from secure_pcm_evidence import fault_source_observation
    a = old.row(raw, 'QUERY_FAULT_DETAIL',
                'version parent child handle begin_us end_us tx_final raw ledger radio')
    source = fault_source_observation(raw, 10000)
    require(source['observation_pass'] and source['source_exercised'], 'source fault sample')
    s = source['record']
    require(a['version'] == a['tx_final'] == a['raw'] == a['ledger'] == a['radio'] == 1
            and a['parent'] == s['parent'] == scope['parent'] and a['child'] == scope['epoch']
            and s['generation'] == scope['source'] and a['handle'] == scope['handle']
            and s['last_us'] <= s['stop_observed_us'] <= s['captured_us']
            <= a['begin_us'] <= a['end_us'] <= s['emitted_us'], 'retired reporting scope or order')
    return dict(record=a, source=s, output_wall_us=a['end_us']-a['begin_us'],
                capture_to_outlet_us=a['begin_us']-s['captured_us'],
                last_generated_to_stop_us=s['stop_observed_us']-s['last_us'])


def report(window=TX_RETIRE_TRIAL):
    """Never accept a free-form path, unpinned seal or a different G's otherwise valid T."""
    out = dict(window=window, complete=False)
    try:
        variant = window == PARENT_IV_TRIAL
        dual = window == CCM_DUAL_TRIAL
        ac1 = variant or dual or window == AC1_TRIAL
        edge = ac1 or window in (MEMBER_QUEUE_TRIAL, MEMBER_AUTH_TRIAL)
        if edge:
            seal, check = old.edge_profile(window)
            build = (CCM_DUAL_BUILD if dual else PARENT_IV_BUILD if variant else
                     AC1_BUILD if ac1 else RX_EDGE_BUILD)
            pc = checked_edge_pc(old.BASE / build)
        else:
            require(window in (TX_RETIRE_TRIAL, MEMBER_HISTORY_TRIAL), 'unsupported paired window')
            if window == MEMBER_HISTORY_TRIAL:
                seal, check = media.MEMBER_HISTORY_SEAL, check_member_history_plan
            else:
                seal, check = media.TX_RETIRE_SEAL, check_tx_retire_plan
            require(seal, 'window not sealed')
            check_tx_retire_build(old.BASE / TX_RETIRE_BUILD)
            pc = PC
        raw, plan, verified, marker, read = old.read_window(window, out, seal=seal)
        check(plan)
        require(edge == ('vendor_rxpd_window_version' in plan) == (b'RX_EDGE' in raw), 'crossed RX_EDGE profile')
        require(ac1 == ('vendor_ac1_version' in plan) == (b'QUERY_SUITE_' in raw), 'crossed AC1 profile')
        require(variant == ('vendor_parent_iv_version' in plan)
                and raw.count(b'PARENT_IV_RETIRED ') == raw.count(b'[AUDIOCTRL] PARENT_IV_RETIRED ') == int(variant),
                'crossed PARENT_IV profile')
        require(dual == ('ccm_dual_version' in plan), 'crossed CCM_DUAL profile')
        if ac1:
            from auth_choice import require_ac1_selected
            if dual:
                expected = old.t.CCM_DUAL_ELF, old.t.CCM_DUAL_READBACK
                require(out['g_readback_sha256'] == old.t.CCM_SELECTOR_AFTER, 'crossed G readback')
            else:
                expected = (old.t.PARENT_IV_ELF, old.t.PARENT_IV_READBACK) if variant else (AC1_ELF, AC1_READBACK)
            signed = old.t.CCM_SELECTOR_SIGNED if dual else old.t.MEMBER_AUTH_SIGNED
            require((out['t_elf'], out['t_ap1']) == expected and out['g_signed'] == signed,
                    'crossed protected pair')
            out['t_cm_selection'] = require_ac1_selected(raw)
            out['normal_retire_pc'] = pc
        elif edge:
            require(out['t_elf'] == RX_EDGE_ELF and out['t_ap1'] == RX_EDGE_READBACK,
                    'crossed RX_EDGE T image')
        tx = media.tx_pd_startup(raw)
        lo, hi = old.program_span(raw, tx, pc, out, check_outlet=variant or dual)
        peer, start = old.start_binding(raw, plan, verified, marker, read)
        if edge:
            from rx_edge import replay_window
            m = replay_window(raw, plan)
        else:
            m = replay(raw, require_event_track=True, explain_events=True, require_rx_stamps=True,
                       vendor_child_map_version=1, vendor_rx_base_version=1, vendor_tx_pd_version=1,
                       vendor_b2_map_version=1)
        old.event_binding(raw, m, peer, start, tx)
        if 'rx_edge' in m:
            out['rx_edge'] = m['rx_edge']
        track = m['event_track']
        require(track['cookie'] > 0, 'RX track owner')
        scope = dict(parent=tx['scope']['parent'], source=tx['scope']['generation'],
                     epoch=tx['epoch'], handle=tx['handle'])
        rows = decode(raw, scope, hi-lo+1)
        out.update(peer=peer, identity=m['identity'], scope=scope, track=track, rows=rows)
        coverage = reconcile(rows, out['first_four'], out['ledger'], lo, hi)
        out.update(assess(rows, track, m['channel_diagnostics']['predictions'], out['ledger']))
        require(coverage, 'incomplete record flags')
        require(all(a['words']['w22'] == (x['deadline'] & 0xffff)
                    for a, x in zip(out['first_four'], rows)), 'first deadline low words')
        radio = old.row(raw, 'QUERY_VENDOR_RADIO', 'version generation slot_g slot_t frame bw result', 'CTRL')
        require(radio['generation'] == scope['parent'] and radio['version'] == 3
                and radio['slot_g'] == radio['slot_t'] == 13 and radio['bw'] == 1
                and radio['frame'] == radio['result'] == 0, 'different radio schedule')
        out['group_clock'] = clock_groups(rows, track, m['anchor'], m['group_ticks'])
        out['after_program'] = after_program(rows, old.row(raw, 'RADIO_BUDGET',
            'valid role env_events sed62 sed98 sed100 sed156'))
        if b'[AUDIOPCM] FAULT_SOURCE_RUN ' in raw:
            out['fault_output'] = fault_outlet(raw, scope)
        if variant or dual:
            out['retirement_scope'] = ('T-local ticket coverage only. Zero non-empty observations cannot '
                                       'establish improvement. No RF, delivery, fault cleanup or normal STOP verdict.')
        out['complete'] = True
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        out['reason'] = str(exc)
    return out


def _mask_sections(p):
    """Bracket the first G submission with two different local observations."""
    from member_history import anchored_run, RX, EVENTS
    h, g = p['member_history'], p['fangge']
    anchored = anchored_run(h)
    points = h['points']
    m = p['member_counters']['points'][2]
    a = p['group_install']['points'][2]
    pre = max((q for q in points if q['end_us'] < g['first_generated'] and not q['accepted']),
              key=lambda q: q['point'], default=None)
    require(pre is not None and pre['point'] < anchored['last_point'] and
            a['valid'] and a['accepted'] == 1 and a['point'] == m['point'] == 2 and
            a['event'] == m['event'] == p['member_auth']['event'] and
            m['bound'] and m['statistics_valid'] and m['first'] == m['last'] and
            g['first_generated'] <= a['begin_us'] <= a['end_us'], 'first G admission bracket')
    after = points[pre['point']+1]
    left, mid, right = pre['last'], m['first'], after['first']
    require(a['end_us'] < after['begin_us'] and after['accepted'] >= 1 and
            mid['code9'] == a['event'] == mid['clean'] + mid['bit0'] + mid['other'] and
            all(left[k] <= mid[k] <= right[k] for k in RX+EVENTS+('insert_failed',)) and
            left['window'] == mid['window'] == right['window'] and
            left['route'] == mid['route'] == right['route'], 'G counters cross an unobserved boundary')
    def histogram(values):
        return dict(sorted(Counter(f'0x{x:04x}' for x in values).items()))
    lo,hi = left['other'],mid['other']
    stored = anchored['stored']
    return dict(anchor_points=anchored['anchor_points'], last_run_point=anchored['last_point'],
                before_generation_through_event=left['event'], after_accept_sample_event=a['event'],
                before_generation=histogram(stored[:lo]), straddling_submission=histogram(stored[lo:hi]),
                later=histogram(stored[hi:]), branch=histogram(v & 0x3b3f for v in stored),
                original_unresolved=h['unresolved_other'], final_counts=points[-1]['counts'])


def _contrast_window(window, p, t):
    """Both reports must refer to the same sealed run, roles and child schedule."""
    b = p['binding']
    variant = window == PARENT_IV_TRIAL
    checks = ('open_member', 'dual_path', 'start_reply', 'reverse_start', 'same_member',
              'paired_observation', 'suite_both_ac1', 'suite_binding', 'source_order')
    require(window in (PARENT_IV_TRIAL, AC1_TRIAL) and t['complete'] and
            window == p['window'] == t['window'] and p['manifest'] == t['seal_sha256'] and
            t['peer'] == dict(connection=b['g_connection'], generation=b['g_generation'],
                              set=b['external_set'], handle=b['g_handle'], label=b['label']) and
            t['group_clock']['anchor'] == b['instant'] and
            all(p['fangge_checks'][k] for k in checks), 'crossed or incomplete pair')
    link = p['link_setup']
    require(link['complete'] and link['public_words_match'] and link['t_matches_at_samples'] and
            link['observed_same_relation' if variant else 'observed_different_relation'] and
            t['scope']['parent'] == link['record']['generation'] and
            t['scope']['epoch'] == link['record']['epoch'] and t['scope']['handle'] == link['record']['iob']
            and b['t_acb'] == link['record']['acb'], 'protected input observation')
    sections = _mask_sections(p)
    boundary = sections['after_accept_sample_event']
    rows = t['rows']
    require([r['event'] for r in rows] == list(range(t['lo'],t['hi']+1)) and
            t['lo'] < boundary <= t['hi'], 'T ticket range or group index')
    ws, fg = p['ws63'], p['fangge']
    source, = ws['FAULT_SOURCE_RUN']
    end, = ws['END']
    require(t['scope']['source'] == source['generation'] and source['generated'] == len(rows)
            and p['member_history']['generation'] == b['g_generation'] == fg['generation'],
            'source generation or coverage')
    split = boundary-t['lo']
    return dict(window=window, manifest=p['manifest'], binding=b, g_masks=sections,
                g_source_span_us=fg['last_generated']-fg['first_generated'],
                g_media={k:fg[k] for k in ('generated','accepted','callbacks','valid','consumed','zeros')},
                t_source_span_us=source['last_us']-source['first_us'],
                t_media={k:end[k] for k in ('submitted','received','consumed','zero')},
                t_loaded_range=[t['lo'],t['hi']], t_status_bins=ws['RX_STATUS_BIN'],
                t_rx_before_index=dict(Counter(r['rx_class'] for r in rows[:split])),
                t_rx_from_index=dict(Counter(r['rx_class'] for r in rows[split:])),
                t_retire_exceptions=[r['ticket'] for r in rows if not r['retire_index_match']])


def iv_contrast():
    result = dict(complete=False, windows=[], scope=(
        'Offline conditional G mask order under single-writer, ordered visibility and no hidden reset or wrap. '
        'T split uses the same scheduled group number only. No packet join, RF, MIC, causal or delivery verdict.'))
    try:
        for name in (AC1_TRIAL, PARENT_IV_TRIAL):
            result['windows'].append(_contrast_window(name, media.review(old.BASE/name), report(name)))
        result['complete'] = True
    except (ValueError, OSError, TypeError, KeyError, IndexError) as exc:
        result['reason'] = str(exc)
    return result


def selected_window(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    pair = parser.add_mutually_exclusive_group()
    pair.add_argument('--member-history', action='store_const', dest='window', const=MEMBER_HISTORY_TRIAL,
                      help='replay the second G with its own sealed manifest')
    pair.add_argument('--member-queue', action='store_const', dest='window', const=MEMBER_QUEUE_TRIAL,
                      help='replay the sealed member queue G and RX_EDGE T pair')
    pair.add_argument('--member-auth', action='store_const', dest='window', const=MEMBER_AUTH_TRIAL,
                      help='replay the separately sealed member auth G and re-read RX_EDGE T')
    pair.add_argument('--ac1', action='store_const', dest='window', const=AC1_TRIAL,
                      help='replay the separate AC1 T window with its unchanged MEMBER_AUTH G')
    pair.add_argument('--ccm-dual', action='store_const', dest='window', const=CCM_DUAL_TRIAL,
                      help='replay the separately sealed CDC1 images, START and T retirements')
    pair.add_argument('--parent-iv', action='store_const', dest='window', const=PARENT_IV_TRIAL,
                      help='replay the sealed PARENT_IV T window with the unchanged MEMBER_AUTH G')
    pair.add_argument('--iv-contrast', action='store_const', dest='window', const='iv-contrast',
                      help='compare two sealed protected trials with conditional G cursor evidence')
    return parser.parse_args(argv).window or TX_RETIRE_TRIAL


if __name__ == '__main__':
    selected = selected_window()
    result = iv_contrast() if selected == 'iv-contrast' else report(selected)
    print(json.dumps(result, sort_keys=True, indent=2))
    sys.exit(0 if result['complete'] else 1)
