#!/usr/bin/env python3
"""Offline ROM and AP0 cross-check for frozen FangGe TX timing windows.

The historical sync read straddled two aligned words. Its adjacent control
and CRC low halfwords are checked against the same member. The optional
start comparison cannot certify a packet, RX window, MIC check or session.
"""
import argparse
import json
import re
import struct
from pathlib import Path

from audit_iob_install import (MappedImage, PROFILES, ROM_SYMBOLS, SDK, jump_target,
                               read_code_windows, sha, text_elf)
import live_map
from map_replay import UART, require, window
from media_evidence import tx_pd_startup
from observe_3372 import ARTIFACTS
from secure_pcm_evidence import _row


CAPTURE = 'hi3372-ctrl-words-20261213'
MANIFESTS = {
    live_map.TX_PD_TRIAL: '9f32e7bfca1f25ff2c72daefe445a31cce9221c6bf46490d5296b59148988c72',
    live_map.TX_WIRE_TRIAL: 'ef3dc998dda3794b88f964599d56eaf27899d01c98c53d94131272e4a6ac8faf',
}
AP0_SCRIPT = '03c1c48b65a2055218aa878820369496993dd87349b6f55781f71b7d8512cf32'
START_MANIFESTS = {**MANIFESTS,
    live_map.B2_MAP_TRIAL: '482895c99a31b82532a652130a2646a4a0d1c209c99130eb5e100656945afe1b'}
B2_SCRIPT = '2d5a503e19dd96ed9af84fba40ccf968c5e641d49edf6de4c8a9c51b5f26f7cc'
OBSERVERS = {
    live_map.TX_PD_TRIAL: 'aab949a8f5182706f7c00c3ad81da17dee8d6e83da6707d5e93c8ad78da7cefa',
    live_map.TX_WIRE_TRIAL: '8fe709edf207c9050161f187b74a622cd8c2aeac96199c38f4c7fa9d69a11994',
    live_map.B2_MAP_TRIAL: 'c678012b0dd000eeee3a9b9068756488115458faa9abbfff14562e605aacafdf',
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


def checked_read(words, owner, member, timing, bracket=None):
    """Check the independent, aligned read echoes against the packed Tcl output."""
    require(len(words) == (56 if bracket is not None else 48), 'wrong AP0 record size')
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
    if bracket is not None:
        a = words[29:37]
        packed = struct.pack('<HIHIIIHI', a[0] & 65535, a[1], a[2] & 65535,
                             *a[3:6], a[6] & 65535, a[7])
        require(bracket == live_map.rx_brackets(packed.hex(), w[28]), 'raw RX bracket differs')
        result['short'] = bracket
    return result


def read_pair(trace, ap, *, bracket=False):
    lines = trace.decode().splitlines()
    route = 'LIVE_MAP_ROUTE code0=0x0c451503 code1=0xd80395be'
    require(lines.count(route) == 1, 'AP0 route not unique')
    start = lines.index(route) + 1
    width = 56 if bracket else 48
    stop = start + width*8
    require(('rx_brackets' in ap) == bracket and
            live_map.ap0_words(lines, start-9, 2) == [0x0c451503, 0xd80395be] and
            lines[stop:stop+3] == ['0x00000001', '0x00000000', 'adapter speed: 100 kHz'],
            'wrong AP0 capture size or route')
    reads = []
    for i in range(2):
        pos = start + i*width*4
        row = checked_read(live_map.ap0_words(lines, pos, width), ap['reads'][i],
                           ap['member_rx']['reads'][i], ap['tx_pd']['reads'][i],
                           ap['rx_brackets'][i] if bracket else None)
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


def start_edges(raw, t, ap):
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
    require(set(heads) == set(range(16)) and first in heads and load in heads and
            heads[first]['raw11'] == bins[first]['raw11'],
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
    return dict(anchor=t['anchor'], ticks=t['group_ticks'], g_rows=rows,
                g_last_clean_if_continuous=rows[0]['last_clean'] if same else None,
                t_clean_zero=clean, t_first_nonzero_error=first, t_first_programmed=load,
                t_first_bit6_in_head=first_bit6, t_first_error_to_load_events=load-first,
                t_head_status=[heads[i]['status'] for i in range(16)],
                t_head_length=[heads[i]['raw11'] for i in range(16)],
                same_last_clean_ordinal_if_continuous=same and rows[0]['last_clean']['event'] == clean[-1],
                rf_match=None)


def replay(trial, *, edges=False):
    from coupler_ft1 import binding
    manifest = (trial/'SHA256SUMS').read_bytes()
    require(sha(manifest) == (START_MANIFESTS if edges else MANIFESTS).get(trial.name),
            'unreviewed observation manifest')
    for name in ('frozen.sha256', 'observed-3372/normal-restart.log', str(UART)):
        require(f'{sha((trial/name).read_bytes())}  ./{name}' in manifest.decode().splitlines(),
                f'changed capture {name}')
    bracket = trial.name == live_map.B2_MAP_TRIAL
    frozen = (trial/'frozen.sha256').read_text().splitlines()
    for script, pin in [('live_map', B2_SCRIPT if bracket else AP0_SCRIPT),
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
    reads = read_pair((trial/'observed-3372/normal-restart.log').read_bytes(), live['ap0'], bracket=bracket)
    for r in reads:
        r['matches_t_crc_low16'] = r['crc_low16'] == identity['crc_inputs']['installed'] & 65535
    return dict(trial=trial.name, manifest=sha(manifest), g=group, t=child, pid=identity['pid'],
                observed=reads, t_installed_mask=retired['child_protection'],
                t_live_failures=retired['live_failures'], atomic=identity['atomic_g_read'],
                **({'start': start_edges(raw, t, live['ap0'])} if edges else {}),
                errors=live['errors'], both_enabled_all_reads=all(r['tx_mic_enabled'] and
                    r['rx_mic_enabled'] for r in reads), packet_binding=None, mic_valid=None)


def review(root=ARTIFACTS, sdk=SDK, export=None, *, edges=False):
    log = (root/CAPTURE/'session.log').read_bytes()
    return dict(version=2 if edges else 1, log_sha256=sha(log), code=verify_code(log.decode(), sdk, export),
                observations=[replay(root/k, edges=edges) for k in (START_MANIFESTS if edges else MANIFESTS)],
                scope='Non-atomic samples. No MIC, algorithm, RF event, PCM or cleanup verdict.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ARTIFACTS)
    parser.add_argument('--sdk', type=Path, default=SDK)
    parser.add_argument('--export', type=Path, help='new folder for the five ROM instruction excerpts')
    parser.add_argument('--start-edges', action='store_true', help='include B2_MAP and compare group positions')
    args = parser.parse_args()
    print(json.dumps(review(args.root, args.sdk, args.export, edges=args.start_edges), indent=2))
