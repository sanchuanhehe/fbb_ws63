#!/usr/bin/env python3
"""Offline ROM and AP0 cross-check for frozen FangGe TX timing windows.

The historical sync read straddled two aligned words. Its adjacent control
and CRC low halfwords are checked against the same member. The optional
start comparison cannot certify a packet, RX window, MIC check or session.
"""
import argparse
from collections import Counter
from itertools import combinations
import json
import re
import struct
from pathlib import Path

from audit_iob_install import (B2_MAP, MappedImage, PROFILES, ROM_SYMBOLS, SDK, allocated_bytes,
                               compressed_jump, jump_target, read_code_windows, sha, text_elf)
import live_map
from map_replay import UART, require, window
from media_evidence import RXPD_DONE, RXPD_MASK, systick_origin, tx_pd_startup, review as media_review, ws63
from observe_3372 import ARTIFACTS
from secure_pcm_evidence import _row, child_failure_observation, fault_source_observation


CAPTURE = 'hi3372-ctrl-words-20261213'
RX_CLASS = 'hi3372-rx-mask-20261213'
MANIFESTS = {
    live_map.TX_PD_TRIAL: '9f32e7bfca1f25ff2c72daefe445a31cce9221c6bf46490d5296b59148988c72',
    live_map.TX_WIRE_TRIAL: 'ef3dc998dda3794b88f964599d56eaf27899d01c98c53d94131272e4a6ac8faf',
}
AP0_SCRIPT = '03c1c48b65a2055218aa878820369496993dd87349b6f55781f71b7d8512cf32'
START_MANIFESTS = {**MANIFESTS,
    live_map.B2_MAP_TRIAL: '482895c99a31b82532a652130a2646a4a0d1c209c99130eb5e100656945afe1b'}
LEAD_MANIFEST = {live_map.RX_LEAD_TRIAL: 'a7dac0367f08eaa789a14088c7c16d2717cec5d95a37aa02f2bff1d3bbb35969'}
DISPATCH_MANIFESTS = {**LEAD_MANIFEST,
    live_map.TX_DISPATCH_TRIAL: '3851c908d486a624f6453cdb4f1a1300fdd665d99b36ef94791936e882391c64'}
HISTORY_MANIFEST = 'c347dc03090678373db8931968d11ec472c17ad784983d7ea2136ea4040ad782'
SETUP_MANIFEST = '99b76bde3f9bac167813219ba36d6358d82dbd8c80d77e9d565481df55ddc02b'
HISTORY_SCRIPT = '12b3db4681db78a755ff56b83f8237679ac4730e2ce8762c4cd1aedfcce15490'
B2_SCRIPT = '2d5a503e19dd96ed9af84fba40ccf968c5e641d49edf6de4c8a9c51b5f26f7cc'
OBSERVERS = {
    live_map.INSTALL_CHECK_TRIAL: 'b6edbc4af6615965e8a0f36b3f01704532e80fd63f8007e019ff13059c6f44b9',
    live_map.RX_HISTORY_TRIAL: 'cbb86cfb8a4d6c08c97fcf2cd452e0baa065bf5ef8e751c6b2019b51db98766e',
    live_map.TX_PD_TRIAL: 'aab949a8f5182706f7c00c3ad81da17dee8d6e83da6707d5e93c8ad78da7cefa',
    live_map.TX_WIRE_TRIAL: '8fe709edf207c9050161f187b74a622cd8c2aeac96199c38f4c7fa9d69a11994',
    live_map.B2_MAP_TRIAL: 'c678012b0dd000eeee3a9b9068756488115458faa9abbfff14562e605aacafdf',
    live_map.RX_LEAD_TRIAL: '35fa5b26d0f69d8eef2ed11a821e803ea8903054c29ea3c63bb1e0533e5b2291',
    live_map.TX_DISPATCH_TRIAL: '5658bfe0d948668ce815207a53b64aea3a40661ad7b502380d5599bdc51718e0',
}
WINDOWS = {
    0x9709e: ('encrypt_set_ccmctr_initial_vector', 4, '72326e254699f30f5312afe6c340b0206db6389e2c9a5242683518532eaea012'),
    0x96f52: ('encrypt_enable_aes_ccm_enc', 134, 'a7a17200c76f47af2258f647da4edec644fbaef86a77ea2ffa1fb1dda2f5f38c'),
    0x97002: ('encrypt_enable_sm4_ccm_enc', 134, 'd8b5db593a8313e0c43ee13c3833316a0ad2fb096724eb70b9a44093d73b9f3b'),
    0x970d2: ('encrypt_enable_ccmctr_enc', 34, 'ca5ab757dce378fd9034db4c2fd94940beb4ca8496eeb3582fb7fab18e2287e3'),
    0x97222: ('encrypt_is_tx_mic_en', 92, '81d98cff4798aa0b44c1508e208eb40c04919d2f41b3a343c4b588fafa6ea1f0'),
}


def getter_bit(code):
    # LBU a0,5(a0), SBEXTI a0,a0,k, RET in this ROM, bit in little-endian SED+4.
    load, test, ret = struct.unpack('<HIH', code)
    require(load == 0x3148 and test & ~(31 << 20) == 0x48055513 and ret == 0x8082,
            'unexpected MIC getter')
    bit = test >> 20 & 31
    require(bit < 8, 'test beyond SED control byte')
    return 8 + bit


def verify_code(log, sdk=SDK, export=None):
    rom = read_code_windows(log, 'CTRL', WINDOWS)
    sub, variant, pin, sym_pin = PROFILES['bmic']
    raw = (sdk/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').read_bytes()
    symbols = (sdk/sub/ROM_SYMBOLS).read_bytes()
    require((sha(raw), sha(symbols)) == (pin, sym_pin), 'wrong bmic image or symbols')
    im = MappedImage(raw)
    names = {pc: name for pc, (name, _, _) in WINDOWS.items()}
    names[0x97250] = 'encrypt_is_rx_mic_en'
    table = {}
    for i, alg in enumerate(('sm4', 'aes')):
        enable, tx, rx = struct.unpack('<3I', im.read(0x8a60 + 24*i + 12, 12))
        names[tx], names[rx] = (f'encrypt_is_{alg}_ccm_{side}_mic_en' for side in ('tx', 'rx'))
        require(names[enable] == f'encrypt_enable_{alg}_ccm_enc' and
                tx == enable+86 and rx == tx+24, 'unexpected algorithm table')
        bits = [getter_bit(rom[enable][off:off+8]) for off in (102, 126)]
        require(bits == [11, 10], 'algorithm controls disagree')
        table[alg] = dict(enable=enable, tx=tx, rx=rx, tx_bit=bits[0], rx_bit=bits[1])
    for pc, name in names.items():
        require(re.search(r'^-Wl,--defsym,'+name+f'={pc:#010x}\r?$', symbols.decode(), re.M),
                f'wrong symbol at {pc:#x}')
    for base, pc in ((0x970d2, 0x970dc), (0x97222, 0x9722c), (0x97222, 0x9725a)):
        call, = struct.unpack_from('<I', rom[base], pc-base)
        require(jump_target(pc, call, link=1) == 0x3270, 'unexpected ROM dispatch')
    require(jump_target(0x3270, int.from_bytes(im.read(0x3270, 4), 'little')) == 0x5111a and
            im.read(0x5111a, 22).hex() == '814505466367a600a565938505a6abf5a5182e858280',
            'wrong dispatch table')
    require(sha(im.read(0x3c454, 62)) == 'efb7eb9a548414c273be931d5ae431850f5cb45f4760e39f06382dc96c07d853'
            and jump_target(0x3c45e, int.from_bytes(im.read(0x3c45e, 4), 'little'), link=1) == 0x97222,
            'unexpected bmic length branch')
    if export:
        export.mkdir(exist_ok=False)
        for pc, code in rom.items():
            (export/f'{pc:#010x}.elf').write_bytes(text_elf(code, pc))
    return dict(bmic_sha256=pin, sdk_symbols_sha256=sym_pin, dispatch=table,
                rom=[dict(pc=pc, size=len(raw), sha256=sha(raw)) for pc, raw in rom.items()],
                tx_length_rule='Nonzero node length plus 4 when TX MIC enabled, low 13 bits to TXPD+24')


def unpack_control(words, owner, member, timing):
    """Decode exactly one TX_PD observation. No nearby word without both owner checks."""
    w = words
    require(len(w) == 48 and w[:8] == w[40:] and w[0] & 255 > 2 and w[1] == 0x3778
            and w[2] == w[7] == int(owner['env'], 16) and w[3] == int(owner['group'], 16)
            and (w[4], w[5] & 65535, w[6] & 65535) == (65536, 2, 2048), 'AP0 owner mismatch')
    require(w[8] == owner['event'] == member['event'] and w[28] == member['event_end']
            and w[9] == w[27] == member['reference'] == member['reference_end']
            and w[15] >> 8 & 255 == member['h'], 'unbound AP0 event bracket')
    ctrl, sync, crc = struct.unpack('<HIH', struct.pack('<II', w[25], w[26]))
    require(sync == timing['sync_word'] and w[24] & 65535 == timing['sed100']
            and w[22] & 511 == timing['sed180_low9'] and w[23] >> 16 == timing['sed26'],
            'AP0 timing or sync order differs')
    return dict(event_bracket=[w[8], w[28]], reference=w[9], h=member['h'], sed4=ctrl,
                tx_mic_enabled=bool(ctrl & 1 << 11), rx_mic_enabled=bool(ctrl & 1 << 10),
                sync=sync, crc_low16=crc)


def checked_read(words, owner, member, timing, bracket=None, history=None):
    """Check the independent, aligned read echoes against the packed Tcl output."""
    require(history is None or bracket is not None, 'history without bracket')
    require(len(words) == (80 if history is not None else 56 if bracket is not None else 48), 'wrong AP0 record size')
    w = words[:29] + words[-19:]
    result = unpack_control(w, owner, member, timing)
    require(struct.pack('<3I', *w[10:13])[:10] == struct.pack('<5H', *(
                member[k] for k in ('nonempty', 'bit0', 'bit5', 'other', 'clean')))
            and w[13] & 65535 == member['last_length'] and (w[14] >> 16 & 255) == member['route']
            and w[18:20] == [timing['schedule124'], timing['last_clean136']],
            'raw member counters or timestamps differ')
    for i, key in ((29, 'parent_raw'), (33, 'child_raw')):
        data = struct.pack('<4I', *w[i:i+4])
        require((data[:6] + data[10:14]).hex() == owner[key], 'raw channel map differs')
    # Three aligned echoes contain two *unaligned to each other* 48-bit
    # containers. Only the low 39 bits of each are the observed base.
    bases = struct.pack('<3I', *w[37:40])
    for i, direction in enumerate(('tx','rx')):
        require(int.from_bytes(bases[6*i:6*i+6], 'little') & ((1 << 39)-1) == owner[direction],
                'raw AP0 base differs')
    if bracket is not None:
        a = words[29:37]
        packed = struct.pack('<HIHIIIHI', a[0] & 65535, a[1], a[2] & 65535,
                             *a[3:6], a[6] & 65535, a[7])
        require(bracket == live_map.rx_brackets(packed.hex(), w[28]), 'raw RX bracket differs')
        result['short'] = bracket
    if history is not None:
        raw = struct.pack('<24I',*words[37:61])
        require(live_map.error_history(raw,member,bracket)==history,'raw RX error history differs')
        result['history']=history
    return result


def route_fields(words, pos, timing):
    """Public lanes of an already checked AP0 record. pos is the zero-based CSW line."""
    # live_field(m+422,1) and live_field(sed+180,2) perform aligned 32-bit reads.
    # The two preceding TAR/CSW echoes and the restored TAR are not register data.
    require(words[20] & 0xffff == timing['member48'] and
            words[21] == timing['group36'] | timing['group38'] << 16,
            'unbound member position or group timing')
    tx, rx = words[14] >> 8 & 255, words[14] >> 16 & 255
    sed = words[22] & 0xffff
    return dict(route_line=pos+14*4+3, sed_line=pos+22*4+3,
                member_tx421=tx, member_rx422=rx, both_dli=tx == rx == 0,
                sed180=sed, role_bit10=sed >> 10 & 1, offset_ticks=sed & 511)


def read_pair(trace, ap, *, bracket=False, routes=False):
    lines = trace.decode().splitlines()
    route = 'LIVE_MAP_ROUTE code0=0x0c451503 code1=0xd80395be'
    require(lines.count(route) == 1, 'AP0 route not unique')
    start = lines.index(route) + 1
    history=ap.get('error_history')
    require(history is None or (bracket and len(history)==2),'unpaired RX histories')
    width = 80 if history is not None else 56 if bracket else 48
    stop = start + width*8
    require(('rx_brackets' in ap) == bracket and
            live_map.ap0_words(lines, start-9, 2) == [0x0c451503, 0xd80395be] and
            lines[stop:stop+3] == ['0x00000001', '0x00000000', 'adapter speed: 100 kHz'],
            'wrong AP0 capture size or route')
    reads = []
    for i in range(2):
        pos = start + i*width*4
        words = live_map.ap0_words(lines, pos, width)
        timing = ap['tx_pd']['reads'][i]
        row = checked_read(words, ap['reads'][i],
                           ap['member_rx']['reads'][i], timing,
                           ap['rx_brackets'][i] if bracket else None,
                           history[i] if history is not None else None)
        if routes:
            row['route'] = route_fields(words, pos, timing)
        row['raw_word_lines'] = [pos+25*4+3, pos+26*4+3]
        reads.append(row)
    return reads


def schedule_position(anchor, stamp, ticks, limit):
    """Only resolve 30-bit timestamps within this short observed installation."""
    require(0 <= stamp < 1 << 30 and 0 <= anchor < 1 << 30 and
            0 < ticks and 0 < limit*ticks < 1 << 29, 'ambiguous group clock')
    event, phase = divmod((stamp-anchor) & ((1 << 30)-1), ticks)
    require(event < limit, 'timestamp outside observed groups')
    return dict(event=event, phase_ticks=phase)


def start_edges(raw, t, ap, *, lead=False):
    """Compare nominal group coordinates, not the two local clocks or RF identities."""
    tx = tx_pd_startup(raw)
    track, identity = t['event_track'], t['identity']
    require(tx['complete'] and tx['scope']['parent'] == identity['parent'] and
            tx['epoch'] == identity['child'] and tx['handle'] == identity['handle'] and
            track['first'] == 0 and len(track['codes']) == t['events'] and
            all(all(v for k, v in s['checks'].items() if k != 'selected') for s in tx['samples']),
            'unbound TX or RX timeline')
    bins = [track['legend'][key] for key in track['codes']]
    require(not any(x['kind'] == 'clean_nonzero' for x in bins), 'not an empty-only clean trace')
    clean = [i for i, b in enumerate(bins) if b['kind'] == 'clean_zero']
    errors = [i for i, b in enumerate(bins) if b.get('raw11', 0)]
    require(clean and errors, 'missing clean or nonempty transition')
    first, load = errors[0], tx['samples'][0]['event']
    heads = {x['event']: x for x in t['event_samples'] if 'RXPD_HEAD' in x['sources']}
    # The first nonempty error may be outside the head. Require the separate
    # first-error raw sample rather than reconstructing its bits from the bin.
    samples = {x['event']: x for x in t['event_samples'] if 'RXPD_ERROR' in x['sources']} if lead else heads
    require(set(heads) == set(range(16)) and first in samples and load in heads and
            samples[first]['raw11'] == bins[first]['raw11'],
            'missing first-descriptor evidence')
    first_bit6 = next((i for i in range(16) if heads[i]['status'] & 64), None)
    def position(tick):
        return schedule_position(t['anchor'], tick, t['group_ticks'], t['events'])
    rows = []
    for i, (m, pd) in enumerate(zip(ap['member_rx']['reads'], ap['tx_pd']['reads'], strict=True)):
        require(m['clean'] and m['reference'] == m['reference_end'] != 0, 'no clean member history')
        p = position(pd['schedule124'])
        row = dict(bracket=[m['event'], m['event_end']], clean=m['clean'], nonempty=m['nonempty'],
                   schedule=p, last_clean=position(pd['last_clean136']),
                   schedule_inside=m['event'] <= p['event'] <= m['event_end'] and p['phase_ticks'] == 0)
        if 'rx_brackets' in ap:
            b = ap['rx_brackets'][i]
            q = position(b['schedule124'])
            row.update(short_schedule=q, short_last_clean=position(b['last_clean136']),
                       short_schedule_same_counter=b['schedule_single_counter'] and
                       b['events'][1] == q['event'] and q['phase_ticks'] == 0)
        rows.append(row)
    require(len(rows) == 2, 'missing running sample')
    same = all(r['schedule_inside'] and r['last_clean'] == rows[0]['last_clean'] and
               r.get('short_last_clean', r['last_clean']) == r['last_clean'] for r in rows)
    result = dict(anchor=t['anchor'], ticks=t['group_ticks'], g_rows=rows,
                g_last_clean_if_continuous=rows[0]['last_clean'] if same else None,
                t_clean_zero=clean, t_first_nonzero_error=first, t_first_programmed=load,
                t_first_bit6_in_head=first_bit6, t_first_error_to_load_events=load-first,
                t_head_status=[heads[i]['status'] for i in range(16)],
                t_head_length=[heads[i]['raw11'] for i in range(16)],
                same_last_clean_ordinal_if_continuous=same and rows[0]['last_clean']['event'] == clean[-1],
                rf_match=None)
    if lead:
        for row, m, pd in zip(rows, ap['member_rx']['reads'], ap['tx_pd']['reads'], strict=True):
            row.update(bit0=m['bit0'], bit5=m['bit5'], other=m['other'], last_length=m['last_length'],
                       done_unmarked=pd['done_unmarked'], retired_other=pd['retired_other'])
        base = {s['event']:s for s in t['rx_stamps']['base_reads']['rows']}
        result.update(first_raw=samples[first]['status'], first_length=samples[first]['raw11'],
                      first_base_read=base.get(first), last_clean_zero=clean[-1],
                      first_load_status=heads[load]['status'], first_load_length=heads[load]['raw11'],
                      t_load_events=[s['event'] for s in tx['samples']], all_heads_selected=tx['selected'],
                      t_descriptors=len(bins), t_clean_zero_count=len(clean),
                      t_nonzero_rejected=len(errors), t_empty_error=len(bins)-len(clean)-len(errors))
    return result


def failure_order(raw, child):
    """Compare bounded TCXO reads within one T boot, not UART print order."""
    guard = child_failure_observation(raw)
    source = fault_source_observation(raw, 10000)
    first = _row(raw, 'FIRST_FAILURE', 'version parent session generation result observed_us irq', 'PCM')
    require(guard['observation_pass'] and source['observation_pass'] and source['source_exercised']
            and first and first['version'] == 1 and first['irq'] == 0, 'missing local rejection evidence')
    g, s = guard['record'], source['record']
    require((g['generation'],g['epoch']) == (child['parent'],child['child']) and
            first['parent'] == child['parent'] and first['result'] == s['fault'] and
            all(first[k] == s[k] for k in ('parent','session','generation')) and
            first.get('scope') == 'first-owner-task-endpoint-error-source-bound' and
            s['first_us'] <= first['observed_us'] <= s['captured_us'] and g['failures'] > 0,
            'crossed or ambiguous T fault boundaries')
    return dict(endpoint_fault=first['result'], endpoint_us=first['observed_us'],
                stop_us=s['stop_observed_us'], live_result=g['first'], reason=g['reason'],
                first_live_us=g['first_us'], live_minus_endpoint_us=g['first_us']-first['observed_us'],
                live_minus_stop_us=g['first_us']-s['stop_observed_us'],
                scope='T TCXO only. First observed local rejection, not onset of loss or MIC result.')


def lead_report(media, group, child, edges, *, dispatch=False):
    """Compare independent receipt domains, never assign an RF or SDK ACK."""
    fg, gate, ws = media['fangge'], media['rx_lead'], media['ws63']
    checks = media['fangge_checks']
    require(all(checks[k] for k in ('open_member','dual_path','same_member','start_reply','reverse_start',
                                    'source_order','media_clock','first_tx_handoff','exit_samples')) and
            gate.get('complete') and gate['observed'] <= fg['first_generated'] <= media['first_tx_icb']['observed_us']
            and (fg['generation'],fg['conn'],fg['member']) ==
                (group['g_generation'],group['g_connection'],group['g_handle']) and
            (media['local_ap']['set'],media['local_ap']['slot']) == (group['external_set'],group['label']),
            'unbound G lead or START')
    transfer, completed = media['tx_handoff'], media['media_completions']
    # A post-DOWN return may invalidate the live ledger even if every
    # originating PSN reached A4. Do not invent a per-PSN event 9 assignment.
    late = dispatch and media['loss_tail']['reconciled'] and not completed['balanced']
    require(transfer['checks']['bound'] and transfer['checks']['clean'] and
            transfer['checks']['all_returned_ok'] and (transfer['ok_minus_event9'] is not None or late) and
            completed['checks']['same_member'] and completed['checks']['counts'] and
            len(fg['tx_indices']) == fg['accepted'] and
            fg['tx_indices'] == sorted(transfer['entered'] + transfer['sdk_missing']) and
            not transfer['sdk_unexpected'], 'unbound or incomplete Host counts')
    native, = ws['RX_NATIVE']
    boundary, = ws['RX_BOUNDARY']
    end, = ws['END']
    parked, = ws['REARM_RETIRED']
    tx = media['tx_selection']
    final = ws['fault_tx_final']
    require(tx['complete'] and tx['scope']['parent']==child['parent']==parked['parent'] and
            (tx['epoch'],tx['handle'])==(child['child'],child['handle']) and
            final['accounted'] and final['record']['generation']==tx['scope']['generation'] and
            native['descriptors']==edges['t_descriptors'] and
            native['valid']==boundary['zero']==edges['t_clean_zero_count'] and
            native['errors']==edges['t_nonzero_rejected']+edges['t_empty_error'] and
            media['ws63_checks']['rx_length'] and media['ws63_checks']['rx_boundary'],
            'unbound T ledger or RX classification')
    owner = media['fault_owners']
    require(owner['same_member'] and media['credit_tail']['consistent'] and
            media['icb_accounting']['consistent'], 'unbound DOWN or ICB receipt')
    return dict(gate=gate,
                g=dict(generated=fg['generated'], accepted=fg['accepted'], span_us=fg['generation_span_us'],
                       source_elapsed_us=fg['source_elapsed_us'], first_a4=media['first_tx_icb']['observed_us'],
                       a4_ok=len(transfer['returned_ok']), a4_missing=transfer['sdk_missing'],
                       a4_ok_minus_event9=transfer['ok_minus_event9'],
                       event9=completed['member_events'], event9_packets=completed['raw_total'],
                       credit_live=completed['balanced'], down_order=media['credit_tail']['order'],
                       cancelled_paths=owner['both_cancelled'], group_counts=owner['group_counts'],
                       group_list_empty=owner['list_empty'], stop=checks['stop'], retired=checks['retired'],
                       icb_entries=media['boundary']['samples']['peer_stop_exit']['entries'],
                       callbacks=fg['callbacks'], valid=fg['valid'], consumed=fg['consumed'], zeros=fg['zeros']),
                t=dict(submitted=end['submitted'], span_us=ws['generation_span_us'], first_to_stop_us=ws['first_to_stop_us'],
                       received=end['received'], consumed=end['consumed'], zeros=end['zero'], queued=native['queued'],
                       parked_credits=parked['credits'], fault=parked['fault'], unconfirmed=final['record']['unconfirmed']),
                scope='G lead is local. ' +
                      ('T load precedes the first nonzero T RX descriptor only. '
                       if edges['t_first_programmed'] < edges['t_first_nonzero_error'] else
                       'The first nonzero T error length field is at or before the first T load. ') +
                      'No synchronized G generation time, individual RF, MIC, transmission or delivery proof.')


def base_order(ap):
    """Bound the observation time in member event coordinates, not engine inputs."""
    reads, short = ap['reads'], ap['rx_brackets']
    require(len(reads) == len(short) == 2, 'two successive AP0 reads required')
    out = []
    for i, (r, b) in enumerate(zip(reads, short, strict=True)):
        # The optional member history ends before the SED maps and bases.
        # Only the next sample has a member event after the base reads.
        lo = b['events'][-1]
        if 'error_history' in ap:
            history = ap['error_history']
            require(len(history) == 2 and lo <= history[i]['events'][0] <= history[i]['events'][-1],
                    'AP0 history order')
            lo = history[i]['events'][-1]
        hi = reads[i+1]['event'] if i+1 < len(reads) else None
        require(r['event'] <= lo and (hi is None or lo <= hi), 'AP0 event order')
        inside = {k: lo <= r[k] <= hi if hi is not None else None for k in ('tx','rx')}
        out.append(dict(event_before=lo, event_after=hi, tx=r['tx'], rx=r['rx'],
                        inside_nominal_range=inside, engine_match=None))
    return out


def history_image(sdk):
    sub,variant,pin,sym_pin=PROFILES['bmic']
    raw=(sdk/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').read_bytes()
    symbols=(sdk/sub/ROM_SYMBOLS).read_bytes()
    require((sha(raw),sha(symbols))==(pin,sym_pin) and b'memset_s=0x00087142' in symbols,
            'wrong bmic error history image or ROM symbols')
    return MappedImage(raw), symbols, pin, sym_pin


def history_program(sdk=SDK):
    """Pin the signed writer, separate per-member cursor and shared OR buffer."""
    im,_,pin,sym_pin=history_image(sdk)
    spans=[]
    for start,end,digest in (
        (0x3cd80,0x3ce46,'e98c5db27ccf39e518ffb89ea18d1d9771efe458543a695ebe9f16e507e53840'),
        (0x3cf02,0x3cf58,'80dcf06efe3cf73a3f185f37e405e8657c2ad208bd19914f02b719638df94268'),
        (0x3d0a2,0x3d230,'ae16d57510bc6ed2fecaec903127a8df05491d1c216486f8d69e6a750869a4cf'),
        (0x3d3d4,0x3d410,'7472d2b66f9f91c43b43a2262fd7b746480bcad28454af4bcb803a9dd5fe49f4'),
        (0x3d476,0x3d488,'d7faac3afed48144c93f6cd81abd0f8704014ec9e92b3478c73bdb206b3af6a6')):
        require(sha(im.read(start,end-start))==digest,'unexpected bmic status path')
        spans.append(dict(start=start,end=end,file_offset=im.file_offset(start,end-start),sha256=digest))
    for pc,target in ((0x3d2ba,0x3d0a2),(0x3d0cc,0x3cf02),(0x3d1b4,0x3cd80),
                      (0x3d480,0x3d3d4),(0x3d5de,0x3d3d4)):
        require(compressed_jump(pc,im.read(pc,2),True)==target,'wrong status call target')
    require(jump_target(0x3d40a,int.from_bytes(im.read(0x3d40a,4),'little'),0)==0x87142,
            'different shared status clear')
    def imm(pc):
        return int.from_bytes(im.read(pc,4),'little',signed=True)>>20
    masks=[(4<<12)+imm(pc) for pc in (0x3d158,0x3cd9c)]
    require(masks==[0x3b3f,0x3b7f],'wrong error predicate or retained mask')
    return dict(image=pin,symbols=sym_pin,spans=spans,branch_mask=masks[0],history_mask=masks[1],
                bit0_bypass=0x3d0d2,count_before_halfword=[0x3cdac,0x3cdb0],
                reset_on_batch_or_clean=[0x3ce40,0x3d1e4],member_read=[232,264],
                shared_or=[0x102fc,0x10314],scope='Static only. No RX length, event association or integrity verdict.')


RX_LENGTH = 'hi3372-rx-length-20261213'
RX_LENGTH_WINDOWS = {
    0x9709e: WINDOWS[0x9709e],
    0xaeebe: ('evt_task_gle_get_rx_length',40,'ea762566b2a3adf3e0d4e76aff18c7a6719a2caca247839dcbb4568ec47b1efd'),
}
RX_CLASS_WINDOWS = {
    0x9709e: WINDOWS[0x9709e],
    0xac186: ('evt_task_gle_rxpd_rx_error_func',130,'5be2212eb2ccc3abced5422a13dcc3373c7288d0705098009a893579000fcb85'),
    0xac690: ('evt_task_gle_acb_mic_err',128,'23a8ec150e9f11f6ebfc8228cfee9120db091cb44c49e34f15c456b5903555ac'),
    0xa9dc2: ('evt_task_gle_acb_send_mic_failure_terminate',46,'edf348d716ef747ea9950672f584eaa470c802bf89c93b3a1934e74f3d58aab4'),
    0xac29a: ('evt_task_gle_acb_process_rx_desc_isr',300,'ece017f7eee10d51bd8d0f746ba5e82cbbf5e118524d9163e2bf68496deacb13'),
}


def rx_symbols(symbols, windows):
    names = {int(pc,16):name for name,pc in re.findall(
        r'^-Wl,--defsym,(\w+)=0x([a-fA-F0-9]+)\r?$', symbols.decode(), re.M)}
    for pc,(name,size,_) in windows.items():
        require(names.get(pc)==name and (pc==0x9709e or min(a for a in names if a>pc)==pc+size),
                'different ROM function extent')
    return names


def rx_length_field(word, *, clean, rx_mic):
    """Reproduce the pinned getter only for the clean branch. Never parse an error as a usable SDU."""
    require(type(word) is int and 0 <= word <= 0xffff and type(clean) is bool and
            type(rx_mic) is bool, 'invalid RX length observation')
    raw = word & 0x1fff
    subtract = clean and rx_mic and raw != 0
    result = (raw - (4 if subtract else 0)) & 0xffff if clean else None
    return dict(raw13=raw, getter_result=result, underflow=subtract and raw < 4,
                effective_payload=None, mic_valid=None)


def rx_length_program(log, sdk=SDK, export=None):
    """Follow the member status split to the board's clean-only length function."""
    im, symbols, pin, sym_pin = history_image(sdk)
    rom = read_code_windows(log, 'RXLENGTH', RX_LENGTH_WINDOWS)
    names = rx_symbols(symbols, RX_LENGTH_WINDOWS)
    writer = history_program(sdk)
    raw = rom[0xaeebe]
    require(names.get(0x97250)=='encrypt_is_rx_mic_en' and
            jump_target(0xaeeda,int.from_bytes(raw[28:32],'little'),link=1)==0x97250 and
            jump_target(0x3d22c,int.from_bytes(im.read(0x3d22c,4),'little'),link=1)==0xaeebe,
            'unbound RX length or MIC-enable call')
    # Same 0x95c offset table, 72-byte descriptor stride and EM base as
    # s1 in the member ISR. s2 retains the descriptor index for the getter.
    require(raw[2:24]==bytes.fromhex('05660326c695ab75b64837068159b295ae2d2be4055a') and
            raw[24:28]==bytes.fromhex('11c40891') and raw[32:]==bytes.fromhex('11c171142091a098') and
            im.read(0x3d0ae,26)==bytes.fromhex('0325ca9593852400abfa2549b30555012b75254983d90500aa94') and
            im.read(0x3d162,8)==bytes.fromhex('1222337676013dca') and
            im.read(0x3d1b0,8)==bytes.fromhex('2285ca85f136d920') and
            sha(im.read(0x3d230,70))=='7ec61d04c925b50a87f17cbcedd2e2812646ed89527f0296797dfe93d0231f78',
            'different descriptor, length or status path')
    if export:
        export.mkdir(exist_ok=False)
        (export/'0x000aeebe.elf').write_bytes(text_elf(raw,0xaeebe))
    return dict(bmic=pin,symbols=sym_pin,rom_log=sha(log.encode()),getter=0xaeebe,sha256=sha(raw),
                rxpd=dict(em=0x59810000,pool_offset_word=0x95c,stride=72,status_offset=2,
                          length_offset=26,length_mask=0x1fff),
                clean=dict(call=0x3d22c,rx_mic_getter=0x97250,subtract_when_nonzero_and_enabled=4,
                           nonzero_route=0x3f968,recent_nonzero_offset=428),
                error=dict(predicate=writer['branch_mask'],before_append=0x3d1b0,append=0x3d1b4,
                           length_evaluated=False,actual_length=None),
                scope='Code read on an idle board. No traffic or recovered error-frame lengths.')


def rx_class_program(log, sdk=SDK, export=None):
    """Check the pinned ACB meaning and IOB status storage independently."""
    im, symbols, pin, sym_pin = history_image(sdk)
    rom = read_code_windows(log, 'RXCLASS', RX_CLASS_WINDOWS)
    names = rx_symbols(symbols, RX_CLASS_WINDOWS)
    for addr,name in ((0x31e8,'__wrap_em_free_sle_rx_desc'),(0x3780,'__wrap_evt_task_comm_rx_error_record'),
                      (0x97250,'encrypt_is_rx_mic_en'),(0x8ffa8,'fsm_msg_alloc'),(0x90010,'fsm_send_msg')):
        require(names.get(addr)==name,'different RX helper')
    spans = []
    for start,end,digest in (
        (0x33af0,0x33af8,'946e3b54b9f8275308152d4a761ddd39a1b333de24ac5caf6824dc433d2bcd0e'),
        (0x34088,0x34180,'7d4bbffc52b967a2f38d7853c89447e12a9be8555afdce5a10b299a213d9fed3'),
        (0x3d276,0x3d290,'67cddd2f5eacd6cd9da0eb3767cfb9c3f90637cb4be9b3b8a5a75723230f21a5')):
        require(sha(im.read(start,end-start))==digest,'unexpected bmic descriptor path')
        spans.append(dict(start=start,end=end,file_offset=im.file_offset(start,end-start),sha256=digest))

    def code(pc, length=4):
        for base,raw in rom.items():
            if base <= pc and pc+length <= base+len(raw):
                return raw[pc-base:pc-base+length]
        return im.read(pc,length)

    def word(pc):
        return int.from_bytes(code(pc),'little')

    def imm(pc):
        return int.from_bytes(code(pc),'little',signed=True)>>20

    calls = ((0x3416c,0xac186),(0xac3b8,0xac186),(0xac190,0x97250),(0xac1da,0x3780),
             (0xac1f8,0x31e8),(0x33af4,0xac690),(0xac6c2,0xa9dc2),(0xa9dc8,0x8ffa8),
             (0xa9dea,0x90010),(0x3d28c,0x31e8))
    for pc,target in calls:
        link = int(pc not in (0xa9dea,0x3d28c))
        require(jump_target(pc,word(pc),link)==target,'unexpected receive call')
    require(compressed_jump(0x3d1b6,code(0x3d1b6,2),True)==0x3d27c and
            compressed_jump(0x3d280,code(0x3d280,2))==0x3d28c,'different IOB retirement route')
    writer = history_program(sdk)
    # Fixed RV32 LUI 1 + signed LW displacement loads the shared RX pool offset.
    require({imm(pc) for pc in (0xac2ac,0x3409a,0x3d0ae,0x3cd8a)}=={-1700} and
            code(0xac2b2)==code(0x340a0)==code(0x3cd8e)==bytes.fromhex('2b75b548') and
            code(0xac302,2)==code(0x340e2,2)==code(0x3cd96,2)==bytes.fromhex('2a21') and
            (4<<12)+imm(0xac306)==(4<<12)+imm(0x340e6)==writer['branch_mask'],
            'RXPD address or status field changed')
    require(code(0xac3b0,6)==code(0x34164,6)==bytes.fromhex('ae21abe54542') and
            code(0xac1b0)==bytes.fromhex('2304941a') and code(0xac694)==bytes.fromhex('0345851a')
            and code(0xac6ae)==bytes.fromhex('2304041a') and code(0xa9ddc,2)==bytes.fromhex('6d47')
            and code(0xa9de6,2)==bytes.fromhex('98a2'), 'ACB bit or reason changed')
    if export:
        export.mkdir(exist_ok=False)
        for start,data in rom.items():
            (export/f'{start:#010x}.elf').write_bytes(text_elf(data,start))
    return dict(bmic=pin,symbols=sym_pin,rom_log=sha(log.encode()),spans=spans,calls=calls,
                rom=[dict(pc=pc,name=n,size=s,sha256=h) for pc,(n,s,h) in RX_CLASS_WINDOWS.items()],
                shared=dict(pool_offset_word=4096-1700,status_offset=2,branch_mask=writer['branch_mask'],
                            free=0x31e8), acb=dict(bit=4, requires_rx_mic=True,flag_offset=424,
                            conditional_reason=27, actual_termination=None),
                iob=dict(history_mask=writer['history_mask'],dedicated_reason=None,frame_length=None,
                         integrity_result=None), scope='ROM code read after disconnection and signed code. '
                         'ACB conditional behavior, no execution breakpoint or IOB per-frame cause.')


def base_program(sdk):
    """Identify the bmic counter writes and their callers, without reading any live SED."""
    sub, variant, pin, _ = PROFILES['bmic']
    raw = (sdk/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').read_bytes()
    require(sha(raw) == pin, 'wrong bmic counter image')
    im = MappedImage(raw)
    # The signed image is pinned in full. Decode executable calls through
    # its segment mapping, not a search for matching literals in disassembly.
    calls = []
    for pc, size, expected in ((0x3cd54,2,0x3c906), (0x3c9d8,2,0x3c5b6),
                               (0x3d4b2,4,0x3c5b6), (0x3d698,4,0x3c5b6), (0x3c5d2,2,0x3c52a)):
        code = im.read(pc,size)
        target = compressed_jump(pc,code,True) if size == 2 else jump_target(pc,int.from_bytes(code,'little'),1)
        require(target == expected, 'different bmic counter call')
        calls.append(dict(pc=pc, target=target))
    require(im.read(0x3d484,4) == bytes.fromhex('050568cc') and
            sha(im.read(0x3c52a,0x8c)) == 'bce1bc717a89e0fb9ac2c0520d294e0168048b0b30384691c1da3081ff6d4615',
            'different bmic member advance or SED writes')
    return dict(image=pin, calls=calls, increment_store=0x3d486, member_reads=[0x3c54a,0x3c582],
                store_offsets=[[64,66,68],[70,72,74]],
                scope='Static instruction sequence only. Member advance precedes separate SED stores.')


def dispatch_receipt(media, native):
    """Keep task flow, fault removal and normal path retirement independent."""
    g, flow = media['fangge'], media['tx_dispatch']
    h, c = media['tx_handoff'], media['media_completions']
    ctrl, gr = native['controller'], native['group']['host_record']
    require(flow and flow['comparable'] and media['fangge_checks']['dispatch_observed']
            and ctrl['configured'] and ctrl['set_opcode'] == 0x2811
            and (gr['generation'],gr['connection'],gr['set'],gr['group']) ==
                (flow['generation'],flow['conn'],flow['set'],flow['slot'])
            and ctrl['raw_set']['returned_member_handle'] == flow['member'] == g['member'],
            'unbound dispatch or group')
    same = all(g['tx_indices'] == row for row in (flow['host'],flow['hci'],flow['returned'],
                                                  h['entered'],h['returned_ok']))
    owner = media['fault_owners']
    removed = (gr['phase'] == 8 and ctrl.get('fault_remove_receipts') is True
               and ctrl['host_node_removed'] and not ctrl['retired']
               and owner['same_member'] and owner['both_cancelled'] and owner['list_empty']
               and not any(owner['group_counts']) and not owner['flags']['invalid'])
    return dict(same_psns_through_a4=same, member_events=c['member_events'], raw=c['raw_total'],
                applied_live=c['applied'], conflicts=c['conflict'], late=media['loss_tail'],
                group_removed_after_loss=removed, live_ledger_balanced=c['balanced'],
                normal_paths_retired=media['fangge_checks']['retired'], tx_air_result=None)


def member_history(ap, track, m):
    """Group-local status evidence. Never count a repeated G prefix twice."""
    samples = ap['error_history']
    require(len(samples) == 2 and all(len(x['events']) == 3 for x in samples), 'two G histories required')
    g = []
    for i, sample in enumerate(samples):
        prefix = sample['committed_prefix']
        g.append(dict(sample=i, events=sample['events'], cursor=sample['cursor'], outcome=sample['outcome'],
                      committed=len(prefix), masks=dict(Counter(f'0x{k:04x}' for k in prefix)),
                      predicates=dict(Counter(f'0x{k:04x}' for k in sample['branch_masks'])),
                      length=None, reason=sample.get('reason')))
    counts = Counter()
    for code in track['codes']:
        row = track['legend'][code]
        if row['kind'] == 'error':
            counts[row['signature'], row['raw11']] += 1
    observed = Counter()
    for (signature, _), n in counts.items():
        observed[signature] += n
    require(observed == {r['signature']:r['count'] for r in m['ws63']['RX_STATUS_BIN']},
            'T status ledger differs from event track')
    return dict(g=g, t=[dict(signature=f'0x{s:04x}', raw11=size, count=n)
                        for (s, size), n in sorted(counts.items())],
                g_unique_total=None, shared_or_as_packet=False, match=None, mic=None)


def child_setup_observation(raw):
    """Local setup and subsequent task samples, never a per-packet security verdict."""
    slots = 'version generation epoch iob checked matched samples mismatch first_us last_us saturated irq'
    s = _row(raw, 'CHILD_SETUP_RETIRED', slots, 'CTRL')
    owner = _row(raw, 'CHILD_CRYPTO_RETIRED',
                 'result generation epoch acb iob role attempted installed retired install_result '
                 'parent_protection child_protection counters_zero task_checks live_failures saturated irq', 'CTRL')
    require(s and owner and set(s) == set(slots.split()) | {'scope'}
            and s['scope'] == 'local-task-only' and s['version'] == 1
            and s['irq'] == owner['irq'] == owner['result'] == 0, 'missing or ambiguous setup receipt')
    require(all(s[k] == owner[k] for k in ('generation', 'epoch', 'iob'))
            and min(s['generation'], s['epoch']) > 0 and owner['role'] == 1
            and owner['acb'] != s['iob'] and owner['attempted'] == 1 and owner['retired'] in (0, 1),
            'crossed child or multiple installation attempts')
    require(0 <= s['matched'] <= s['checked'] <= 1 and 0 <= s['mismatch'] <= min(s['samples'], 1)
            and 0 <= s['samples'] <= owner['task_checks'] and s['saturated'] == owner['saturated'] == 0
            and owner['installed'] == s['matched']
            and ((s['samples'] == s['first_us'] == s['last_us'] == 0)
                 or (s['samples'] > 0 and s['matched'] and 0 < s['first_us'] <= s['last_us'])),
            'invalid setup counts or span')
    if s['matched']:
        require(owner['install_result'] == 0 and owner['counters_zero'] == 1
                and owner['parent_protection'] == owner['child_protection'] == 0xf00,
                'missing enabled child or invalid installation')
    state = 'incomplete'
    span = None
    if s['mismatch'] or s['checked'] > s['matched']:
        failure = _row(raw, 'CHILD_CRYPTO_FAILURE', 'version result generation epoch final_origin irq', 'CTRL')
        require(failure and failure['generation'] == s['generation'] and failure['epoch'] == s['epoch']
                and failure['version'] == 1 and failure['result'] == failure['irq'] == 0
                and failure['final_origin'] == 40, 'unbound setup fault')
        state = 'changed_after_setup' if s['mismatch'] else 'setup_rejected'
    elif s['matched'] and s['samples'] > 1 and owner['retired']:
        tx = tx_pd_startup(raw)
        if tx['complete']:
            first = tx['samples'][0]
            start, programmed = first['origin']['generated_us'], first['native']['programmed_us']
            require(tx['scope']['parent'] == s['generation'] and tx['handle'] == s['iob']
                    and tx['epoch'] == s['epoch'] and first['slot'] == 0 and first['ticket'] == 1
                    and start <= programmed, 'unbound first TX evidence')
            span = dict(first_generated_us=start, first_programmed_us=programmed,
                        event=first['event'], pre_us=start-s['first_us'], post_us=s['last_us']-programmed)
            if min(span['pre_us'], span['post_us']) >= 0:
                state = 'matched_at_samples'
    return dict(state=state, record=s, first_tx=span, owner_retired=owner['retired'],
                live_failures=owner['live_failures'], continuous_match=None, engine_inputs=None,
                mic_valid=None, delivery=None)


def link_setup_observation(raw, binding, plan, sync, group, *, parent_input=False):
    """Compare two local observations via the already bound B2 and public sync fields."""
    keys = ('version generation epoch acb iob checks unreadable changed selected parent child '
            'parent_sync child_sync parent_ctrl child_ctrl p168 p154 c168 c154 irq')
    row = _row(raw, 'LINK_SETUP_RETIRED', keys, 'CTRL')
    require(row and set(row) == set(keys.split()) | {'scope'} and row['version'] == 1
            and row['irq'] == 0 and row['scope'] == 'local-task-only', 'missing or ambiguous link receipt')
    child = child_setup_observation(raw)
    old = child['record']
    require((row['generation'],row['epoch'],row['acb'],row['iob']) ==
            (plan['parent'],plan['child'],binding['t_acb'],plan['handle']) ==
            (old['generation'],old['epoch'],binding['t_acb'],old['iob']),
            'different link owner, epoch or handle')
    count = row['checks']
    valid = count-row['unreadable']
    matched = old['matched']+old['samples']-old['mismatch']
    require(0 <= count == old['checked']+old['samples'] <= 0xffffffff
            and 0 <= row['unreadable'] <= count and 0 <= row['changed'] <= max(valid-1,0)
            and all(0 <= row[k] <= valid for k in ('selected','parent','child'))
            and row['child'] <= matched <= row['child']+row['unreadable']
            and all(0 <= row[k] < 4 for k in ('p168','p154','c168','c154')),
            'inconsistent paired link counts or selector widths')
    if valid:
        require(0 < row['parent_sync'] < 0xffffffff and 0 < row['child_sync'] < 0xffffffff
                and all(0 <= row[k] <= 0xffff and row[k]&0xf00 == 0xf00 for k in ('parent_ctrl','child_ctrl')),
                'invalid public sync or incomplete protection')
    else:
        require(not any(row[k] for k in ('parent_sync','child_sync','parent_ctrl','child_ctrl',
                                         'p168','p154','c168','c154')), 'public values without a readable sample')
    complete = bool(count and valid == count and not row['changed'] and
                    child['state'] == 'matched_at_samples' and group['complete'])
    bound = bool(complete and row['parent_sync'] != row['child_sync'] == sync
                 and all(p['parent_sync'] == row['parent_sync'] and p['child_sync'] == sync
                         for p in group['points']))
    matched_here = bool(bound and all(row[k] == count for k in ('selected','parent','child')))
    primary = bool(valid and row['p168'] != 2 and row['p154'] != 2)
    receipt = _row(raw, 'PARENT_IV_RETIRED', 'version generation epoch acb iob installed retired irq', 'CTRL')
    compat = b'BMIC_INPUT_RETIRED' in raw
    extra = {}
    if compat:
        # A match is against the profile-specific public installation check.
        # The old per-link comparison cannot be inferred from it. The caller
        # must also bind the exact firmware before using this as evidence.
        marker = _row(raw, 'BMIC_INPUT_RETIRED',
                      'version generation epoch acb iob installed checked matched retired irq', 'CTRL')
        require(not parent_input and b'PARENT_IV_RETIRED' not in raw and
                raw.count(b'BMIC_INPUT_RETIRED') == 1 and marker == dict(
                    version=1, generation=row['generation'], epoch=row['epoch'], acb=row['acb'],
                    iob=row['iob'], installed=1, checked=1, matched=1, retired=1, irq=0)
                and old['checked']==old['matched']==1, 'unbound BMIC input receipt')
        extra = dict(bmic_input=marker, observed_same_relation=bool(matched_here and
                     not any(row[k] for k in ('p168','p154','c168','c154')) and
                     group['common_relation']=='same_installed_input'), nonce_separation=None)
    elif parent_input:
        require(raw.count(b'PARENT_IV_RETIRED') == 1 and receipt == dict(
            version=1, generation=row['generation'], epoch=row['epoch'], acb=row['acb'], iob=row['iob'],
            installed=1, retired=1, source='parent-sed', scope='synthetic-single-member', irq=0),
            'missing or unbound installed-parent receipt')
        extra = dict(parent_input=receipt, observed_same_relation=bool(matched_here and
                     not any(row[k] for k in ('p168','p154','c168','c154')) and
                     group['common_relation']=='same_installed_input'), nonce_separation=None)
    else:
        require(b'PARENT_IV_RETIRED' not in raw, 'unexpected installed-parent receipt')
    return dict(**extra,record=row,child_setup=child,complete=complete,public_words_match=bound,
                t_parent_offset=(6 if primary else 182) if valid else None,
                t_matches_at_samples=matched_here,g_relation=group['common_relation'],
                observed_different_relation=bool(not (parent_input or compat) and matched_here and primary and not row['c168']
                                                 and not row['c154'] and group['common_relation']=='same_installed_input'),
                engine_inputs=None,mic_result=None,air_packet=None,delivery=None)


def error_length_boundaries(track, samples, quota, descriptor_length):
    """Lengths on rejected descriptors are raw fields, not proven PDU lengths."""
    require(0 < descriptor_length <= quota and track['first'] == 0, 'invalid descriptor reference')
    reported = {}
    for row in samples:
        if 'RXPD_ERROR' in row['sources']:
            require(row['event'] not in reported, 'ambiguous RXPD error sample')
            reported[row['event']] = row
    errors = {}
    for event, code in enumerate(track['codes']):
        row = track['legend'][code]
        if row['kind'] == 'error':
            require(0 <= row['raw11'] < 2048, 'invalid error length field')
            errors[event] = row
    require(all(e in errors and r['raw11'] == errors[e]['raw11'] and
                (r['status'] & (RXPD_DONE | RXPD_MASK)) == errors[e]['signature'] for e, r in reported.items()),
            'crossed descriptor sample')
    def group(choose):
        events = [e for e, b in errors.items() if choose(b['raw11'])]
        first = events[0] if events else None
        return dict(count=len(events), first=first, status=reported.get(first, {}).get('status'))
    return dict(quota=quota, descriptor_length=descriptor_length,
                above_quota=group(lambda n: n > quota), zero=group(lambda n: n == 0),
                descriptor_size=group(lambda n: n == descriptor_length),
                other=group(lambda n: 0 < n <= quota and n != descriptor_length),
                actual_pdu_length=None)


def iv_receive_counts(track, native, delivery, length=None, *, detail=False):
    """clean_empty/nonempty are legacy RAW fields. Only a real parser query
    and a bound content dispatch can establish a nonempty native handoff.
    Neither this flag nor an enqueue is an application callback.
    """
    codes, legend=track['codes'],track['legend']
    require(track['first']==0 and len(codes)==native['descriptors'] and
            set(codes)<=set(legend), 'incomplete T event coverage')
    errors=Counter()
    first={}
    for event,code in enumerate(codes):
        row=legend[code]
        if row['kind']=='error':
            key=(row['signature'],row['raw11'])
            errors[key]+=1
            first.setdefault(key,event)
    clean=sum(legend[c]['kind']=='clean_nonzero' for c in codes)
    empty=sum(legend[c]['kind']=='clean_zero' for c in codes)
    require(clean+empty==native['valid']==delivery['valid'] and empty==delivery['zero']
            and sum(errors.values())==native['errors']==len(codes)-clean-empty, 'T buckets do not close')
    raw=sum(n for (_,length),n in errors.items() if length>0)
    sig=sum(n for (status,length),n in errors.items() if status==0x8010 and length>0)
    observed = None
    if length is not None:
        queried, returned_zero = length['queried'], length['returned_zero']
        offered, unowned = delivery['forwarded'], delivery['unowned']
        require(0 <= returned_zero <= queried <= native['valid']
                and 0 <= native['queued'] <= offered and unowned >= 0
                and queried - returned_zero == offered + unowned
                and delivery['no_content'] == native['valid'] - queried + returned_zero,
                'unaccounted native content')
        observed = offered > 0
    counts = dict(events=len(codes),clean_empty=empty,clean_nonempty=clean,queued=native['queued'],
                rejected_nonzero_length_field=raw,rejected_zero_length_field=native['errors']-raw,
                signature_8010_nonzero_length_field=sig,other_nonzero_length_field=raw-sig,
                rejected=[dict(signature=hex(k[0]),raw11=k[1],count=errors[k],first_event=first[k])
                          for k in sorted(errors)],
                accepted_nonempty_observed=observed,rf_opportunities=None,
                scope='Raw status and length fields. Neither a MIC classification nor a count of transmitted frames.')
    if detail:
        require(length is not None, 'missing parser evidence')
        counts['content'] = dict(version=2, valid_raw_zero=empty, valid_raw_nonzero=clean,
            queried=queried, unqueried=native['valid']-queried, returned_zero=returned_zero,
            returned_nonzero=queried-returned_zero, forwarded=offered, unowned=unowned,
            queued=native['queued'], native_delivered=native['delivered'])
    return counts


def iv_window(trial, *, detail=False):
    """Use the signed-image, actual START and ownership gates of the existing paired reviewer."""
    from observe_309 import AC1_TRIAL, MEMBER_AUTH_TRIAL, PARENT_IV_TRIAL, CCM_DUAL_TRIAL
    if trial.name in (AC1_TRIAL, MEMBER_AUTH_TRIAL, PARENT_IV_TRIAL, CCM_DUAL_TRIAL):
        from tx_retire_relation import edge_profile
        edge_profile(trial.name)
        require(trial == ARTIFACTS/trial.name and trial.resolve() == trial, 'wrong protected phase')
    return _protected_window(trial,media_review(trial),detail=detail)


def _protected_track(trial,report):
    """The paired reviewer already checked the images, boot and complete seal."""
    import map_replay
    import observe_309 as t
    if trial.name in (t.MEMBER_QUEUE_TRIAL, t.MEMBER_AUTH_TRIAL, t.AC1_TRIAL, t.PARENT_IV_TRIAL,
                      t.CCM_DUAL_TRIAL):
        from rx_edge import replay_window
        from tx_retire_relation import edge_profile, read_window
        seal, check = edge_profile(trial.name)
        require(trial == ARTIFACTS/trial.name and trial.resolve() == trial and
                report.get('manifest') == seal and report.get('window') == trial.name,
                'unsealed or crossed RX_EDGE phase')
        active,plan,_,_,read = read_window(trial.name,{},seal=seal)
        check(plan)
        raw = read(UART)
        require(raw.endswith(active) and b'RX_EDGE' not in raw[:-len(active)], 'RX edge boot boundary')
        track = replay_window(active,plan)
        require(track['rx_edge'] == report.get('rx_edge'), 'RX edge differs from paired review')
        return raw,active,track
    raw=(trial/UART).read_bytes()
    receipt=json.loads((trial/'observe/result.json').read_bytes())
    active=raw[receipt['reset_boundary']['offset']:]
    require('rx_edge' not in report and b'RX_EDGE' not in active, 'RX edge on legacy phase')
    track=map_replay.replay(active,require_event_track=True,require_rx_stamps=True,
        vendor_child_map_version=1,vendor_rx_base_version=1,vendor_b2_map_version=1,vendor_tx_pd_version=1)
    return raw,active,track


def _cdc_no_fault(active, generation):
    # audio_pcm_endpoint.c:first_failure_report omits both CORE_FAULT
    # records when FIRST_FAILURE.result == 0. Require a positive clean
    # terminal witness instead of treating a missing record as success.
    first = _row(active, 'FIRST_FAILURE', 'version parent result irq', 'PCM')
    end = _row(active, 'END', 'node fault irq', 'PCM')
    source = _row(active, 'SOURCE_RUN', 'version parent irq', 'PCM')
    require(first and end and source and first['parent'] == source['parent'] == generation
            and first['version'] == source['version'] == 1 and end['node'] == 2
            and first['result'] == end['fault'] == first['irq'] == end['irq'] == source['irq'] == 0
            and b'[AUDIOPCM] CORE_FAULT' not in active and b'[AUDIOPCM] FAULT_SOURCE_RUN' not in active,
            'unbound CDC1 normal endpoint exit')


def _protected_window(trial,report, *, detail=False):
    raw,active,track=_protected_track(trial,report)
    link=report['link_setup']
    setup=link['record']
    ident=track['identity']
    require(track['sync_word']==setup['child_sync'] and
            (ident['parent'],ident['child'],ident['handle'])==
            (setup['generation'],setup['epoch'],setup['iob']), 'crossed T event and install record')
    fg,ws=report['fangge'],report['ws63']
    def single(name):
        require(len(ws.get(name,[]))==1, 'missing or duplicate '+name)
        return ws[name][0]
    end,cons=single('END'),single('CONSUMPTION')
    require(ws['boundary_accounted'] and ws['length_accounted'] and
            all(report['ws63_checks'][k] for k in ('rxpd','rx_boundary','rx_length')),
            'T event lengths are not accounted')
    counts=iv_receive_counts(track['event_track'],single('RX_NATIVE'),single('RX_BOUNDARY'),
                             single('RX_LENGTH'),detail=detail)
    samples=report['boundary']['samples']
    final=samples['peer_stop_exit']
    radio=_row(active,'QUERY_VENDOR_RADIO','version generation acb pdu_g pdu_t result irq','CTRL')
    require(radio and radio['version']==3 and (radio['generation'],radio['acb'])==
            (setup['generation'],setup['acb']) and radio['result']==radio['irq']==0 and
            radio['pdu_g']==radio['pdu_t']==327, 'different unicast configuration')
    tx=report['tx_selection']['samples']
    require(tx and all(s['checks']['length'] and s['length']==324 for s in tx),'different T descriptor')
    lengths=error_length_boundaries(track['event_track'],track['event_samples'],radio['pdu_g'],tx[0]['length'])
    g_trace=report['boundary']['complete'] and not any(v['overflow'] for v in samples.values())
    credit=report['credit_tail']['samples']
    run='FAULT_SOURCE_RUN' if 'FAULT_SOURCE_RUN' in ws else 'SOURCE_RUN'
    from observe_309 import CCM_DUAL_TRIAL
    if trial.name == CCM_DUAL_TRIAL and run == 'SOURCE_RUN' and end['fault'] == 0:
        _cdc_no_fault(active,setup['generation'])
        core = None
    else:
        core = single('CORE_FAULT')
    return dict(window=trial.name,manifest=report['manifest'],uart_sha256=sha(raw),binding=report['binding'],
                link=link,events=track['event_track'],t_native=counts,error_fields=lengths,
                first_t_loaded=tx[0]['event'],g_started=report['start'],g_install=report['group_install'],
                t_local_fault=failure_order(active,ident) if run=='FAULT_SOURCE_RUN' else None,
                g_native=dict(nonempty=None,signature_8010=None,scope='No native G histogram in this application.'),
                g_host=dict(valid_snapshot=g_trace,entries=final['entries'] if g_trace else None,
                            matched=final['matched'] if g_trace else None,
                            delivered=final['counts']['delivered'] if g_trace and final['counts'] else None),
                g_media={k:fg[k] for k in ('generated','accepted','generation_span_us','source_elapsed_us','callbacks','valid',
                                         'invalid','repeat','consumed','zeros','cancelled')},
                t_media=dict(generated=single(run)['generated'],generation_span_us=ws['generation_span_us'],
                             submitted=end['submitted'],received=end['received'],bad=end['bad'],
                             duplicate=end['duplicate'],consumed=cons['consumed'],zero=cons['zero']),
                t_rx_service=single('RX_SERVICE'),t_periodic=single('RX_PERIODIC'),
                t_core=core,t_stats=single('STATS'),
                t_tx=ws.get('fault_tx_final'),t_native_tx=single('TX_LEDGER'),t_pools=report['ws63_pools'],
                g_at_down=credit['down'],g_after_return=credit['after'],g_after_down=report['loss_tail'],
                normal_release=report['normal_release'],terminal_loss=report['terminal_loss'],
                formal_checks=dict(g=report['fangge_checks'],t=report['ws63_checks']))


def iv_comparison():
    import observe_309 as t
    a,b=[iv_window(ARTIFACTS/k) for k in t.LINK_WINDOWS]
    return dict(version=1,link_check=a,iv_last=b,engine_inputs=None,mic=None,actual_air_opportunities=None,
                same_packet=None,rf_samples=0,full_acceptance=False,
                scope='Two distinct protected sessions. G and T clocks are local. No RF, no inferred success from zero errors.')


def cadence_intervals(points, hz, period):
    """Necessary constraints for a fixed clock and consecutive one-event groups.

    The event was read somewhere inside each sample. Allow one tick of
    quantisation and a full period of relative phase in either direction.
    No assumption that the scheduled instant was actually executed.
    """
    require(0 < hz <= 1000000 and period > 0 and len(points) >= 2, 'bad cadence scale')
    ticks = []
    for p in points:
        begin, end = (systick_origin(p[k], hz) for k in ('begin_us', 'end_us'))
        require(p['valid'] and 0 <= p['event'] < 1 << 32 and
                begin is not None and end is not None and begin <= end and
                (not ticks or ticks[-1]['end'] <= begin), 'missing, crossed or unrepresentable sample')
        ticks.append(dict(event=p['event'], begin=begin, end=end))
    pairs = []
    for a, b in combinations(ticks, 2):
        groups = (b['event'] - a['event']) % (1 << 32)
        require(1 < groups < 1 << 31, 'ambiguous or insufficient member interval')
        lo, hi = max(0, b['begin']-a['end']-1), b['end']-a['begin']+1
        short, long = (groups-1)*period, (groups+1)*period
        pairs.append(dict(first=a['event'], last=b['event'], groups=groups,
                          ticks_min=lo, ticks_max=hi, span_min_us=lo*1000000/hz,
                          span_max_us=hi*1000000/hz, model_min_us=short, model_max_us=long,
                          excess_min_us=max(0,lo*1000000-hz*long)/hz,
                          shortfall_min_us=max(0,hz*short-hi*1000000)/hz,
                          hz_low=(lo*1000000+long-1)//long, hz_high=hi*1000000//short))
    low, high = max(p['hz_low'] for p in pairs), min(p['hz_high'] for p in pairs)
    return dict(ticks=ticks, pairs=pairs, nominal_consistent=low <= hz <= high,
                necessary_integer_hz=[low,high] if low <= high else None)


def member_cadence(report):
    """Only the authenticated G's fixed 0x2811, one event per group, four AS samples."""
    clock, group, control = (report[k] for k in ('media_clock','group_install','controller'))
    binding, record = report['binding'], control['record']
    wire = bytes.fromhex(record['sent_wire'])
    require(report['start'] and clock and clock['consistent'] and group['complete'] and
            control['configured'] and control['transport_verified'] and control['set_opcode']==0x2811 and
            record['sent_wire']==record['set_wire'] and len(wire)==36 and
            (record['generation'],record['connection'],record['member_handle'])==
            (clock['generation'],binding['g_connection'],binding['g_handle']) and
            clock['generation']==binding['g_generation'] and
            (wire[0],wire[1],wire[16],wire[17])==(binding['external_set'],0,binding['member_slot'],1),
            'not the same established single-event unicast member')
    # 0x2811 has its own 250 us units. Do not use the T's native 125 us unit.
    period = int.from_bytes(wire[10:12],'little')*250
    require(period==int.from_bytes(wire[2:5],'little')==int.from_bytes(wire[5:8],'little')==10000,
            'different group or source period')
    points = group['points']
    require([p['accepted'] for p in points]==[0,0,1,32], 'different sample boundaries')
    hz = clock['hz']
    intervals = cadence_intervals(points, hz, period)
    arm, request = (systick_origin(clock[k],hz) for k in ('armed_us','request_us'))
    require(arm and request and arm < request <= intervals['ticks'][0]['begin'], 'bad request interval')
    dt = clock['request_tcxo_us'] - clock['arm_tcxo_us']
    # The TCXO may restart in low power. Never select or apply this ratio.
    return dict(window=report['window'], seal=report['manifest'], generation=clock['generation'],
                connection=record['connection'], member=record['member_handle'], group=wire[0],
                source_scale_hz=hz, period_us=period, **intervals,
                request=dict(systick_delta=request-arm,tcxo_delta_us=dt,
                             conditional_hz=(request-arm)*1000000/dt if dt>0 else None),
                generation_span_at_source_scale_us=report['fangge']['generation_span_us'],
                physical_hz=None, actual_event_times=None, physical_source_span_us=None)


def member_segments(track,counters):
    """Compare half-open *nominal* group ranges. Never assign a G count to an individual packet."""
    points=counters['points']
    codes,legend=track['codes'],track['legend']
    require(track['first']==0 and len(points)==4 and set(codes)<=set(legend),
            'unexpected T event or G sample coverage')
    ranges=[]
    for prev,cur in zip(points,points[1:]):
        first,end=prev['event'],cur['event']
        row=dict(begin=first,end=end,comparable=False,t=None,g=cur['delta'])
        ranges.append(row)
        if cur['delta'] is None or not (prev['bound'] and cur['bound'] and 0<=first<end<=len(codes)):
            continue
        if not (cur['event_advance']==end-first and cur['scheduled_ticks']==80*(end-first)):
            continue
        events=[legend[k] for k in codes[first:end]]
        keys=Counter((f"error_{v['signature']:04x}_length_{v['raw11']}" if v['kind']=='error'
                      else v['kind']) for v in events)
        row.update(comparable=True,t=dict(sorted(keys.items())))
    return ranges


def member_clock_comparison():
    """Keep native counter subsets, timed opportunities and application results distinct."""
    from observe_309 import IV_LAST_TRIAL, MEMBER_CLOCK_TRIAL, member_clock_plan
    base,trial=(ARTIFACTS/k for k in (IV_LAST_TRIAL,MEMBER_CLOCK_TRIAL))
    same = ('role_order','ws63_signed','ws63_package','ws63_elf','ws63_source_revision','controller',
            'readback_309_expected','nominal_frames','pcm_bytes','interval_us','receive_first_us','rf_samples')
    plans=[json.loads((d/'plan.json').read_bytes()) for d in (base,trial)]
    require(all(plans[0][k]==plans[1][k] for k in same) and plans[1]==member_clock_plan(),
            'different T deployment, group controls or medium')
    data=[]
    for d in (base,trial):
        report=media_review(d)
        m=_protected_window(d,report)
        f=report['fangge']
        cadence=member_cadence(report) if report['group_install']['complete'] else None
        m['cadence']=cadence
        m['source_clock']=source_ticks(f,report['media_clock'])
        if d==trial:
            m['rate']=report['member_rate']
            m['segments']=member_segments(m['events'],report['member_counters'])
            m['g_native']=dict(**report['member_counters'],signature_8010=None,nonempty_total=None,
                measurement='Bracketed G counts only. No per-error lengths, direction matching or RF totals.')
        data.append(m)
    return dict(version=1,original=data[0],candidate=data[1],controller=plans[1]['controller'],
                cross_clock_error_us=None,actual_air_opportunities=None,rf_samples=0,
                same_packet=None,mic=None,full_acceptance=False,
                scope='Independent sessions and local clocks. RX errors and media timing are separate observations.')


def source_ticks(endpoint,clock):
    """Invert the actual endpoint samples, never the mathematical playout or source deadlines."""
    require(clock and clock['consistent'] and endpoint['generation']==clock['generation'] and
            endpoint['generated']>0,'no bound G generation')
    hz=clock['hz']
    first,last,end=(systick_origin(endpoint[k],hz) for k in ('first_generated','last_generated','source_end'))
    begin=endpoint['source_begin']
    require(first and last and end and first<=last<=end and begin<=endpoint['first_generated'] and
            endpoint['last_generated']-endpoint['first_generated']==endpoint['generation_span_us'] and
            endpoint['source_end']-begin==endpoint['source_elapsed_us'],'inconsistent local G timestamps')
    return dict(hz=hz,first=first,last=last,end=end,generated_ticks=last-first,
                generated_span_at_selected_hz_us=(last-first)*1000000/hz,
                reported_generation_span_us=endpoint['generation_span_us'],
                nominal_begin_to_exit_us=endpoint['source_elapsed_us'],physical_span_us=None)


def cadence_review():
    from observe_309 import GROUP_INSTALL_TRIAL, LINK_WINDOWS
    return dict(version=1, windows=[member_cadence(media_review(ARTIFACTS/k))
                                   for k in (GROUP_INSTALL_TRIAL,*LINK_WINDOWS)],
                scope='G only. Requires one clock scale, no schedule gaps and bounded event phase. '
                      'No TCXO continuity, delivery, engine error, RF or latency inference.')


def outbound_label_record(raw, binding, label_opcode):
    """Match a complete one-member G journal. Only the two public command bodies are returned."""
    from compare_native_parent import labels_before_create
    from observe_3372 import native_member_hci_record
    trace = native_member_hci_record(raw)
    fields = ('g_generation', 'g_connection', 'external_set', 'g_handle')
    generation, conn, group, handle = identity = tuple(binding[k] for k in fields)
    require(trace.get('complete') and not trace['overflow'] and labels_before_create(trace)
            and (trace['generation'], trace['conn'], trace['set'], trace['handle']) == identity,
            'missing or crossed G label/member')
    require(binding['label'] == binding['member_slot'] == 0 and label_opcode == 0xa80f,
            'unexpected label or member slot')
    rows = trace['entries']
    phases = [('queue',label_opcode), ('send',0x280f), ('send_return',0x280f), ('ingress',0x280f),
              ('retire',label_opcode), ('label_report',0), ('queue',0xa812), ('send',0x2812),
              ('send_return',0x2812), ('ingress',0x2812), ('retire',0xa812),
              ('member_callback',0), ('member_callback',0)]
    require([(r['stage'],r['opcode']) for r in rows] == phases, 'unexpected G member command sequence')
    label = struct.pack('<BBHH', group, 1, handle, conn)
    create = struct.pack('<BBBHH', group, binding['label'], 1, handle, conn)
    for start, body in ((0,label), (6,create)):
        queued, send, ret, reply, retired = rows[start:start+5]
        require(queued['detail'] == group and send['detail'] == 0xa1
                and all((r['length'],r['prefix']) == (len(body),body.hex()) for r in (queued,send))
                and (ret['length'],ret['detail']) == (len(body)+5,0)
                and (reply['event_type'],reply['status'],reply['length']) == (1,0,4)
                and reply['prefix'] == struct.pack('<HBB', send['opcode'],1,0).hex()
                and not retired['detail'], 'unmatched label/create submission, result or retirement')
    require((rows[11]['member_state'],rows[11]['reason'],rows[12]['member_state']) == (1,0,2),
            'missing G UP or DOWN')
    return dict(sha256=sha(raw),generation=generation,connection=conn,group=group,member=handle,
                used=len(rows),label=label.hex(),create=create.hex(),label_status=0,create_status=0,
                down_reason=rows[12]['reason'],explicit_configuration_rows=0,other_hci_commands=None)


def unicast_labels():
    from audit_iob_install import unicast_label_route
    from observe_309 import LINK_WINDOWS
    host = ARTIFACTS/'hi3372-group-install-20261213/checked/application.elf'
    route = unicast_label_route(host.read_bytes())
    runs = {}
    for name in LINK_WINDOWS:
        folder = ARTIFACTS/name
        report = media_review(folder)
        raw = (folder/'observed-3372/native-member-hci.bin').read_bytes()
        runs[name] = dict(manifest=report['manifest'], binding=report['binding'],
                          observed=outbound_label_record(raw, report['binding'], route['host_label']))
    return dict(version=1, static=route, windows=runs, engine_inputs=None, mic=None,
                scope='Per-window outbound member observer. No inbound, global HCI or air attribution.')


def replay(trial, *, edges=False, lead=False, dispatch=False, history=False, routes=False):
    from coupler_ft1 import binding
    manifest = (trial/'SHA256SUMS').read_bytes()
    require(not (lead and edges) and (not dispatch or lead), 'separate source orders')
    pins = DISPATCH_MANIFESTS if dispatch else LEAD_MANIFEST if lead else START_MANIFESTS if edges else MANIFESTS
    if history:
        require(dispatch, 'history requires the dispatch owner and source order')
        pins = {live_map.RX_HISTORY_TRIAL: HISTORY_MANIFEST, live_map.INSTALL_CHECK_TRIAL: SETUP_MANIFEST}
    require(sha(manifest) == pins.get(trial.name),
            'unreviewed observation manifest')
    if lead:
        # This endpoint report depends on the retained member, bitmap and
        # credit records as well as the two logs used by older timing reports.
        for row in manifest.decode().splitlines():
            digest, path = row.split('  ./', 1)
            require(sha((trial/path).read_bytes()) == digest, 'changed RX_LEAD input ' + path)
    for name in ('frozen.sha256', 'observed-3372/normal-restart.log', str(UART)):
        require(f'{sha((trial/name).read_bytes())}  ./{name}' in manifest.decode().splitlines(),
                f'changed capture {name}')
    bracket = trial.name in live_map.B2_MAP_WINDOWS
    frozen = (trial/'frozen.sha256').read_text().splitlines()
    for script, pin in [('live_map', HISTORY_SCRIPT if history else B2_SCRIPT if bracket else AP0_SCRIPT),
                        ('observe_3372', OBSERVERS[trial.name])]:
        require(f'{pin}  tools/ws63_audio/hi3372_peer/{script}.tcl' in frozen, 'unknown AP0 script')
    raw = (trial/UART).read_bytes()
    live = live_map.review(trial)
    t = window(trial, require_event_track=True, explain_events=True, require_rx_stamps=True, by_revision=True)
    identity = binding(raw, t, live)
    group, child = identity['g'], identity['t']
    retired = _row(raw, 'CHILD_CRYPTO_RETIRED',
                   'generation epoch id acb iob role installed retired child_protection live_failures', 'CTRL')
    require(retired and retired['generation'] == child['parent'] and retired['epoch'] == child['child']
            and retired['id'] == identity['pid'] and retired['acb'] == live['identity']['t_acb']
            and retired['role'] == child['role'] and retired['iob'] == child['handle']
            and retired['installed'] == retired['retired'] == 1, 'unbound T retirement')
    reads = read_pair((trial/'observed-3372/normal-restart.log').read_bytes(), live['ap0'],
                      bracket=bracket, routes=routes)
    for r in reads:
        r['matches_t_crc_low16'] = r['crc_low16'] == identity['crc_inputs']['installed'] & 65535
    extra = {}
    if edges or lead:
        extra['start'] = start_edges(raw, t, live['ap0'], lead=lead)
    if lead:
        media = media_review(trial, explain_tx_selection=True)
        has_trace = dispatch and trial.name in (live_map.TX_DISPATCH_TRIAL, live_map.RX_HISTORY_TRIAL,
                                                live_map.INSTALL_CHECK_TRIAL)
        extra['endpoints'] = lead_report(media, group, child, extra['start'], dispatch=has_trace)
        extra['t_failure_order'] = failure_order(raw, child)
        if dispatch:
            extra['base_order'] = base_order(live['ap0'])
        if has_trace:
            from compare_native_parent import review as native_review
            extra['dispatch'] = dispatch_receipt(media, native_review(trial))
        if history:
            extra['history'] = member_history(live['ap0'], t['event_track'], media)
            if trial.name == live_map.INSTALL_CHECK_TRIAL:
                setup = child_setup_observation(raw)
                radio = _row(raw, 'QUERY_VENDOR_RADIO', 'version generation acb pdu_g pdu_t result irq', 'CTRL')
                require(radio and radio['version'] == 3 and radio['generation'] == child['parent'] and
                        radio['acb'] == retired['acb'] and radio['result'] == radio['irq'] == 0 and
                        radio['pdu_g'] == radio['pdu_t'] == 327, 'missing paired PDU budget')
                extra['setup'] = setup
                samples = media['tx_selection']['samples']
                tx_lengths = {s['length'] for s in samples}
                require(len(tx_lengths) == 1 and all(s['checks']['length'] for s in samples),
                        'ambiguous T descriptor length')
                extra['length_fields'] = error_length_boundaries(
                    t['event_track'], t['event_samples'], radio['pdu_g'], tx_lengths.pop())
                extra['g_expired'] = media['fangge']['expired']
                if setup['state'] == 'matched_at_samples':
                    extra['t_failure_order']['endpoint_minus_last_task_us'] = (
                        extra['t_failure_order']['endpoint_us'] - setup['record']['last_us'])
    return dict(trial=trial.name, manifest=sha(manifest), g=group, t=child, pid=identity['pid'],
                observed=reads, t_installed_mask=retired['child_protection'],
                t_live_failures=retired['live_failures'], atomic=identity['atomic_g_read'],
                **extra,
                errors=live['errors'], both_enabled_all_reads=all(r['tx_mic_enabled'] and
                    r['rx_mic_enabled'] for r in reads), packet_binding=None, mic_valid=None)


def member_routes(root=ARTIFACTS, sdk=SDK):
    """Replay the three pinned read layouts. Do not upgrade the original sample verdict."""
    image, _, pin, _ = history_image(sdk)
    # Member initialization, TX/RX setters, consumers and the separate role writes.
    for pc, code in ((0x3e4fa, 'a302a41a2313a41a'), (0x3f9e6, 'a302951a'),
                     (0x3fa2e, '2303951a'), (0x4e73e, '0345551a'), (0x3f986, '83c6641a'),
                     (0x3e2ee, '0315440b1365054029a00355440b1375f5bf231aa40a')):
        require(image.read(pc, len(code)//2).hex() == code, 'bmic route instruction changed')
    windows = []
    for name in (*START_MANIFESTS, *DISPATCH_MANIFESTS, live_map.RX_HISTORY_TRIAL,
                 live_map.INSTALL_CHECK_TRIAL):
        history = name in (live_map.RX_HISTORY_TRIAL, live_map.INSTALL_CHECK_TRIAL)
        r = replay(root/name, routes=True, lead=name not in START_MANIFESTS,
                   edges=name in START_MANIFESTS, dispatch=name not in START_MANIFESTS,
                   history=history)
        require((r['g']['external_set'], r['g']['member_slot'], r['g']['g_connection'],
                 r['g']['g_handle']) == (8, 0, 1, 0xa2), 'unexpected G binding')
        reads = [dict(**s['route'], event_bracket=s['event_bracket'], h=s['h'])
                 for s in r['observed']]
        windows.append(dict(trial=name, manifest=r['manifest'], g=r['g'], t=r['t'],
                            atomic=r['atomic'], reads=reads))
    return dict(bmic=pin, windows=windows, actual_direction=None, packet_binding=None,
                mic_valid=None, scope='Historical task-independent AP0 observations only. '
                'No AC1/AC2 coverage, role-to-engine inference, peer delivery or updated verdict.')


def review_history(root=ARTIFACTS, sdk=SDK, *, installation=False):
    trial = root/(live_map.INSTALL_CHECK_TRIAL if installation else live_map.RX_HISTORY_TRIAL)
    return dict(version=1, program=history_program(sdk),
                observation=replay(trial, lead=True, dispatch=True, history=True),
                scope='Masked G prefixes and T error bins from one member. No RF packet identity, '
                      'G error length, MIC verdict, normal RELEASE or successful media claim.')


def review(root=ARTIFACTS, sdk=SDK, export=None, *, edges=False, lead=False, dispatch=False):
    log = (root/CAPTURE/'session.log').read_bytes()
    if dispatch:
        require(not (lead or edges), 'separate source orders')
        return dict(version=4, log_sha256=sha(log), code=verify_code(log.decode(), sdk, export),
                    counter_program=base_program(sdk),
                    observations=[replay(root/k,lead=True,dispatch=True) for k in DISPATCH_MANIFESTS],
                    scope='RX_LEAD and TX_DISPATCH. No RF identity, effective counter, MIC or normal RELEASE verdict.')
    windows = LEAD_MANIFEST if lead else START_MANIFESTS if edges else MANIFESTS
    return dict(version=3 if lead else 2 if edges else 1, log_sha256=sha(log), code=verify_code(log.decode(), sdk, export),
                observations=[replay(root/k, edges=edges, lead=lead) for k in windows],
                scope='Non-atomic samples. No MIC, algorithm, RF event, PCM or cleanup verdict.')


def timing_controls(root=ARTIFACTS):
    """Keep the original --start-edges report byte-identical."""
    results = {}
    for name in START_MANIFESTS:
        trial = root/name
        checked = replay(trial, edges=True)
        results[name] = failure_order((trial/UART).read_bytes(), checked['t'])
    return results


CONTROL_INDEXES = {
    'fault': '294ab115997d7ef791bb61e4dfab9a786c4ca5a3f690fc7ab19b8d6bbfd8f4ef',
    'hci-peer': '2c0540cafaad0d2d65c03f0e79934ff20a03d364458253d318726542829e7d8a',
}
FOLLOWER_ELF = 'build-fangge-media-309-b2-map-20261213/ws63-audio.elf'


def rejection_paths(elf):
    """Check the reviewed linked callers. ACB and IMB reasons do not name IOB bits."""
    require(sha(elf) == B2_MAP, 'wrong RX_LEAD follower ELF')
    # Check from allocated ELF instructions, independent of linked.asm text.
    def half(pc):
        return int.from_bytes(allocated_bytes(elf, pc, 2), 'little')

    def call(pc):
        return jump_target(pc, int.from_bytes(allocated_bytes(elf, pc, 4), 'little'), link=1)

    require(allocated_bytes(elf, 0x3421ca, 6) == bytes.fromhex('918393f51700') and
            compressed_jump(0x3421d2, allocated_bytes(elf, 0x3421d2, 2)) == 0x34204e and
            call(0x342486) == 0x33fed2 and half(0x33fede) == 0x47ed, 'ACB conditional bit 4 path')
    require(half(0x346104) == 0x8bc1 and half(0x34610c) == 0x466d and
            call(0x346110) == 0x344cb6, 'IMB conditional bit 4 path')
    mask = half(0x348da4) & ~0x40
    require(call(0x27f6f8) == 0x348d4e and half(0x348d6a) == 0x8b85 and mask == 0x3b3f and
            allocated_bytes(elf, 0x348daa, 6) == bytes.fromhex('93f7f7fbe1e7') and
            call(0x348e62) == 0x27eda2 and
            compressed_jump(0x348e7a, allocated_bytes(elf, 0x348e7a, 2), link=True) == 0x348b82 and
            allocated_bytes(elf, 0x348e84, 10) == bytes.fromhex('83d70b0b85072398fb0a'),
            'IOB bit 0 then shared error path')
    return dict(elf=FOLLOWER_ELF, sha256=B2_MAP, acb_imb_conditional_reason=27,
                iob_mask=mask, iob_bit0_counter_offset=174, iob_other_counter_offset=176,
                iob_bit4_dedicated_reason=None)


def rejection_endpoint(data, role):
    """One boot, one channel and one source. Keep RX, native TX and public counts independent."""
    from pcm_observation_evidence import native_tx_counter_observation
    from pcm_session_evidence import rx_error_observation, rx_phase_observation, rx_status_observation
    ready = _row(data, 'SERVICE_CHANNEL_READY',
                 'generation epoch role handle associated tx rx observed_generation irq', 'CTRL')
    child = _row(data, 'CHILD_CRYPTO_RETIRED', 'generation epoch iob role installed retired irq', 'CTRL')
    scope = _row(data, 'TX_STARTUP_SCOPE', 'parent generation count irq', 'PCM')
    # observed_generation and RX_STATUS use the parent generation. The
    # installation epoch and the PCM stream generation are separate domains.
    require(type(role) is int and role in (0,1) and ready and child and scope and
            ready['role'] == child['role'] == role and
            ready['generation'] == child['generation'] == scope['parent'] == ready['observed_generation'] > 0 and
            ready['epoch'] == child['epoch'] > 0 and
            child['iob'] == ready['handle'] and ready['associated'] == 3 and
            ready['tx'] == ready['rx'] == child['installed'] == child['retired'] == 1 and
            ready['irq'] == child['irq'] == scope['irq'] == 0 and scope['count'] == 4, 'channel identity')
    wire = bytes.fromhex(ready.get('wire', ''))
    require(len(wire) == 56 and int.from_bytes(wire[6:8], 'little') == 80, '10 ms group')
    phase = _row(data, 'RX_PHASE', 'bit0 group_ticks event_step', 'PCM')
    native = _row(data, 'RX_NATIVE', 'descriptors errors valid queued delivered masked missing_done irq', 'PCM')
    status = rx_status_observation(data, 1, child['generation'], child['iob'])
    errors = rx_error_observation(data)
    require(status['distribution_complete'] and errors['pass'] and phase and native, 'incomplete RX records')
    header = status['header']
    bins = {r['signature']:r['count'] for r in status['bins']}
    bit0 = sum(n for s,n in bins.items() if s & 1)
    require(phase['group_ticks'] == 80 and phase['event_step'] == 1 and phase['bit0'] == bit0 and
            header['descriptors'] == native['descriptors'] == native['valid'] + header['errors'] and
            header['errors'] == native['errors'] == native['masked'] and
            native['irq'] == native['missing_done'] == header['missing_done'] == 0 and
            0 <= native['delivered'] <= native['queued'] <= native['valid'], 'RX accounting')
    # The decimated phase and first-error views can share descriptor ordinals.
    # Demand agreement on the raw word (including bit 6), but count it once.
    samples = {}
    for r in rx_phase_observation(data)['rows'] + errors['rows']:
        key = (r['event'], r['status'])
        require(r['event'] == r['scheduled'] and samples.setdefault(r['n'],key) == key,
                'contradictory descriptor samples')
    observed = Counter(status & 0xbb3f for _,status in samples.values())
    require(observed.pop(0x8000,0) <= native['valid'] and not (observed - Counter(bins)),
            'sample counts vs histogram')
    early = [dict(event=r['event'], raw=r['status'], signature=r['status'] & 0xbb3f)
             for r in errors['rows']]
    tx = native_tx_counter_observation(data, 1, child['generation'], scope['generation'])
    require(tx['observation_pass'], 'TX ownership or counter scope')
    ledger = tx['ledger']
    raw = {k:ledger.get(k) for k in ('raw00','raw80','raw08','raw88')}
    require(all(type(n) is int and n >= 0 for n in raw.values()) and
            sum(raw.values()) == ledger['collected'] == ledger['programmed'], 'TX raw retirement bins')
    events = []
    for s in tx['samples']:
        require(s.get('bytes') == 320 and s.get('event') == s['wire'] % 65536 and
                s['wire'] < 65536, 'first load identity')
        events.append(s['event'])
    end = _row(data, 'END', 'node fault submitted received consumed bad duplicate zero irq', 'PCM')
    require(end and end['node'] == role+1 and end['irq'] == 0 and end['submitted'] >= ledger['submitted']
            and all(0 <= end[k] < 2**32 for k in ('submitted','received','consumed','bad','duplicate','zero')),
            'public end record')
    return dict(role='GT'[role], parent=child['generation'], epoch=child['epoch'], handle=child['iob'],
                stream=scope['generation'], wire_sha256=sha(wire), event_ticks=int.from_bytes(wire[8:10], 'little'),
                descriptors=header['descriptors'], clean=native['valid'], native_queued=native['queued'],
                signatures={f'0x{s:04x}':bins[s] for s in sorted(bins)}, bit0=bit0,
                other=header['errors']-bit0, first_errors=early, first_programmed_events=events,
                programmed=ledger['programmed'], collected=ledger['collected'], free=ledger['free'],
                tx_raw=raw, public={k:end[k] for k in ('fault','submitted','received','consumed','bad','duplicate','zero')})


def rejection_control(root, indexes, kind, g_serial):
    from secure_pcm_evidence import (campaign_boot_epoch, child_install_observation,
                                     wrong_key_fault_exit_observation)
    target = {'fault-gkey':0, 'fault-tkey':1, 'hci-peer':None}[kind]
    index = indexes['fault' if target is not None else 'hci-peer']
    name = f'control-security-{kind}-g{g_serial[-3:]}-20261115-r1'
    trial = root/name

    def verified(filename):
        path = trial/filename
        require(sha(path.read_bytes()) == index.get(f'artifacts/ws63-audio/{name}/{filename}'),
                'changed control input ' + str(path))
        return path

    campaign = verified('campaign.json')
    settings = json.loads(campaign.read_bytes())
    require(settings.get('reset_boundary_version') == 1, 'missing recorded reset boundary')
    original = json.loads(verified('control-result.json').read_bytes())['pass']
    ends = {}
    for serial in ('23121301','23121305'):
        role = int(serial != g_serial)
        expected = settings['expected_boards'][serial]
        require(expected['pcm_wrong_key_role'] == target and expected['pcm_rx_status_version'] == 1 and
                expected['pcm_format'] == dict(sample_rate_hz=16000,interval_us=10000,sdu_bytes=320,
                    bits=16,channels=1,signed_samples=1,little_endian=1), 'control configuration')
        verified(serial+'.reset.log')
        data, audit = campaign_boot_epoch(verified(serial+'.uart.bin'), campaign, role)
        observed = (child_install_observation(data,role) if target is None else
                    wrong_key_fault_exit_observation(data,role,target))
        require(observed['observation_pass'], 'wrong or incomplete child lifetime')
        row = rejection_endpoint(data, role)
        row.update(provenance=audit)
        ends[row['role']] = row
    require(ends['G']['wire_sha256'] == ends['T']['wire_sha256'], 'control wire mismatch')
    return dict(trial=name, target=None if target is None else 'GT'[target],
                original_pass=original, endpoints=ends)


def rejection_review(root=ARTIFACTS, sdk=SDK):
    """Only compare independently observed histograms. No cross-trial or time-based packet join."""
    paths = rejection_paths((root/FOLLOWER_ELF).read_bytes())
    lead, = review(root, sdk, lead=True)['observations']
    data = (root/lead['trial']/UART).read_bytes()
    follower = rejection_endpoint(data, 1)
    require(all(follower[k] == lead['t'][other] for k,other in
                [('parent','parent'),('epoch','child'),('handle','handle')]) and
            follower['first_programmed_events'] == lead['start']['t_load_events'], 'wrong RX_LEAD owner')
    records = ws63(data)
    require(all(records.get(name+'_accounted') for name in ('boundary','length','rxpd')),
            'RX_LEAD descriptor vs content dispatch')
    length, = records['RX_LENGTH']
    require(length['queried'] == length['returned_zero'] == follower['clean'] and
            length['handle'] == follower['handle'], 'unbound empty frames')
    follower.update(queries_returning_zero=length['returned_zero'],
                    rxpd_bins=[dict(first_event=b['event'], first_raw=b['status'], raw11=b['raw11'],
                                    signature=b['signature'], count=b['count']) for b in records['RXPD_ERROR']])
    indexes = {}
    for name,pin in CONTROL_INDEXES.items():
        raw = (root/f'security-{name}-hardware-20261115-r1/index.json').read_bytes()
        require(sha(raw) == pin, 'unreviewed control index ' + name)
        indexes[name] = json.loads(raw)['files']
    controls = [rejection_control(root, indexes, kind, serial) for kind in
                ('fault-gkey','fault-tkey','hci-peer') for serial in ('23121301','23121305')]
    totals = {}
    for case in ('fault','hci-peer'):
        totals[case] = {}
        for role in 'GT':
            rows = [r['endpoints'][role] for r in controls if (r['target'] is None) == (case == 'hci-peer')]
            totals[case][role] = dict(runs=len(rows),
                signatures=sum((Counter(r['signatures']) for r in rows),Counter()),
                tx_raw={k:sum(r['tx_raw'][k] for r in rows) for k in rows[0]['tx_raw']},
                received=sum(r['public']['received'] for r in rows))
    return dict(version=1, paths=paths, control_indexes=CONTROL_INDEXES, controls=controls, totals=totals,
                rx_lead=dict(manifest=lead['manifest'], follower=follower, start=lead['start']),
                mic_valid=None, same_packet=None, full_acceptance=False,
                scope='Local event ordinals, masked RX errors and retirement bins. Different PHY/schedule. '
                      'No inferred peer delivery, IOB MIC result, common cause or revision of a trial verdict.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ARTIFACTS)
    parser.add_argument('--sdk', type=Path, default=SDK)
    parser.add_argument('--export', type=Path, help='new folder for the selected ROM instruction excerpts')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--ccm-selector', action='store_true', help='verify both ROM algorithm writers and dispatch tables')
    mode.add_argument('--protection-request', action='store_true',
                      help='review the original parent request, response and child protection dispatch')
    mode.add_argument('--ccm-service-scope', action='store_true',
                      help='rebind the public interface survey to both exact CDC1 firmware images')
    mode.add_argument('--ccm-service-link', nargs='?', const='G', choices=('G', 'both'),
                      help='check CDC1 G generic CCM linkage, optionally also T SDK mode admission')
    mode.add_argument('--start-edges', action='store_true', help='include B2_MAP and compare group positions')
    mode.add_argument('--rx-lead', action='store_true', help='only the RX-first diagnostic and its two endpoint records')
    mode.add_argument('--dispatch-order', action='store_true', help='compare both sealed RX-first windows and post-DOWN evidence')
    mode.add_argument('--member-history', action='store_true', help='replay the separate AP0 error-history window')
    mode.add_argument('--member-routes', action='store_true', help='recover both G path IDs and the SED role field from checked AP0 reads')
    mode.add_argument('--install-check', action='store_true', help='replay the isolated 309 owner checks and raw RX lengths')
    mode.add_argument('--rx-class', action='store_true', help='verify receive status consumers in bmic and ROM')
    mode.add_argument('--rx-length', action='store_true', help='verify clean and rejected G RX descriptor boundaries')
    mode.add_argument('--rx-rejection', action='store_true', help='compare RX_LEAD against archived per-role RX errors')
    mode.add_argument('--control-order', action='store_true', help='local fault timing in the three earlier windows')
    mode.add_argument('--iv-order', action='store_true', help='compare the two frozen protected 309 initialization orders')
    mode.add_argument('--ccm-dual-flow', action='store_true', help='replay only the sealed CDC1 G/T receive flow')
    mode.add_argument('--parent-iv-flow', action='store_true', help='report receive flow for the single installed-parent input trial')
    mode.add_argument('--ac1-flow', action='store_true', help='verify the protected AC1 window and report its receive flow')
    mode.add_argument('--rx-flow', action='store_true', help='separate raw, queried, offered and queued counts in MEMBER_AUTH')
    mode.add_argument('--unicast-label', action='store_true', help='pair the G label producer with the two original journals')
    mode.add_argument('--member-cadence', action='store_true', help='test the G clock against bracketed event advances')
    mode.add_argument('--member-clock', action='store_true', help='compare the sealed G clock window with IV_LAST')
    args = parser.parse_args()
    if (args.ccm_service_scope or args.ccm_service_link or args.iv_order or
            args.rx_flow or args.ac1_flow or args.parent_iv_flow or args.ccm_dual_flow or
            args.unicast_label or args.member_cadence or args.member_clock) and (
            args.export or args.root!=ARTIFACTS or args.sdk!=SDK):
        parser.error('comparison requires the original sealed windows and no export')
    if (args.control_order or args.rx_rejection or args.member_history or args.install_check or args.member_routes) and args.export:
        parser.error('control comparisons have no ROM export')
    if args.member_routes:
        report = member_routes(args.root, args.sdk)
    elif args.protection_request:
        if args.export:
            parser.error('protection review does not export data')
        from ccm_selector import protection_request
        report = protection_request(args.root, args.sdk)
    elif args.ccm_selector:
        from ccm_selector import audit
        report = audit(args.root, args.sdk, args.export)
    elif args.ccm_service_scope or args.ccm_service_link:
        from ccm_selector import service_scope
        report = service_scope(args.root, args.sdk, link=args.ccm_service_link)
    elif args.rx_flow or args.ac1_flow or args.parent_iv_flow or args.ccm_dual_flow:
        from observe_309 import AC1_TRIAL, MEMBER_AUTH_TRIAL, PARENT_IV_TRIAL, CCM_DUAL_TRIAL
        target = (CCM_DUAL_TRIAL if args.ccm_dual_flow else PARENT_IV_TRIAL if args.parent_iv_flow else
                  AC1_TRIAL if args.ac1_flow else MEMBER_AUTH_TRIAL)
        flow = iv_window(ARTIFACTS/target, detail=True)
        report = {k:flow[k] for k in ('window','manifest','binding','uart_sha256','t_native','t_rx_service',
                                      't_periodic','t_media','g_host','g_media','normal_release')}
    elif args.member_clock:
        report = member_clock_comparison()
    elif args.member_cadence:
        report = cadence_review()
    elif args.unicast_label:
        report = unicast_labels()
    elif args.iv_order:
        report = iv_comparison()
    elif args.rx_length:
        report = rx_length_program((args.root/RX_LENGTH/'session.log').read_text(), args.sdk, args.export)
    elif args.rx_class:
        report = rx_class_program((args.root/RX_CLASS/'session.log').read_text(), args.sdk, args.export)
    elif args.member_history or args.install_check:
        report = review_history(args.root, args.sdk, installation=args.install_check)
    elif args.rx_rejection:
        report = rejection_review(args.root, args.sdk)
    elif args.control_order:
        report = timing_controls(args.root)
    else:
        report = review(args.root, args.sdk, args.export, edges=args.start_edges, lead=args.rx_lead, dispatch=args.dispatch_order)
    print(json.dumps(report, indent=2))
