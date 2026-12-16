#!/usr/bin/env python3
"""Offline CDC1 FT1/A3 replay. Public status, ADC extents and digests only.

A separate decision from TX_WIRE. No receiver calls, cipher inputs, MIC test,
delivery claims or implicit enrollment of a new trial or self-issued manifest.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

import coupler_ft1 as ft
from coupler_ft1 import require
import media_evidence as media
import observe_309 as follower
import observe_3372 as leader
import rx_edge
from tx_retire_relation import active_uart, event_binding


WINDOW = 'hi3372-ccm-dual-window-20261216'
# Fill separately after reviewing the frozen plan, then the original input seal.
# No runtime pin arguments. Neither a directory name nor a checksum inside it enrolls a trial.
PLAN_SHA256 = '0ba06f7a46f844239c8b750cf0bb29e501d82af1808e6ab5f4bac1136a64c74e'
INPUT_SEAL = '5e7d5fefa2bd414181a8e68bc6a7589e55a08abad8b993c0c04fde2c6c774990'
HASH = re.compile('[0-9a-f]{64}')
PASSIVE = ('result.json', 'armed.json', 'receiver.json', 'trigger.json', 'ssh.jsonl',
           'transition.iq16', 'transition.rx1.iq16', 'transition.rx2.iq16')


def seal(trial):
    """Verify selected sealed inputs only. Do not follow arbitrary paths from the inventory."""
    require(trial == follower.ROOT/'artifacts/ws63-audio'/WINDOW and trial.resolve() == trial,
            'not the CDC1 archive')
    require(all(type(s) is str and HASH.fullmatch(s) for s in (PLAN_SHA256, INPUT_SEAL))
            and INPUT_SEAL != PLAN_SHA256, 'CDC1 not frozen')
    path = trial/'SHA256SUMS'
    require(path.resolve() == path and ft.sha(path) == INPUT_SEAL, 'CDC1 unsealed input manifest')
    entries = {}
    for line in path.read_text().splitlines():
        digest, name = line.split('  ', 1)
        name = name.removeprefix('./')
        require(HASH.fullmatch(digest) and name not in entries, 'invalid or duplicate sealed path')
        entries[name] = digest
    require(entries.get('plan.json') == PLAN_SHA256, 'different frozen CDC1 plan')

    def checked(name):
        p = trial/name
        require(p.resolve() == p and trial in p.parents and name in entries
                and p.is_file() and ft.sha(p) == entries[name], 'missing, changed or redirected CDC1 input')
        return p

    return checked


def check_plan(plan):
    from passive_transition import check_auxiliary
    require(follower.CCM_DUAL_TRIAL == WINDOW and 'tx_wire_version' not in plan
            and 'parked_ingress' not in plan, 'wrong or mixed CDC1 profile')
    follower.check_ccm_dual_plan(plan)
    check_auxiliary(plan, required=True)
    expected = dict(ccm_dual_version=1, ws63_trial=WINDOW, signed=follower.CCM_SELECTOR_SIGNED,
                    elf=follower.CCM_SELECTOR_ELF, fangge_after=follower.CCM_SELECTOR_AFTER,
                    role_order='FangGe G / WS63 23121309 T', rounds=1, retry=0,
                    vendor_rxpd_window_version=1, vendor_tx_retire_version=1,
                    diagnostic_only=True, performance_eligible=False, pcm_bytes=320, interval_us=10000,
                    stock_bandwidth=1, receive_first_us=400000)
    require(all(type(plan.get(k)) is type(v) and plan[k] == v for k,v in expected.items())
            and (plan['ws63_signed'],plan['ws63_package']) == follower.FANGGE_VENDOR_CCM_PAIR,
            'wrong CDC1 observer, controller or role')


def check_g_readback(before, after, plan):
    """Verified application span [0x2d000,0x155000). Keep the unprogrammed 3440 B."""
    signed = 1_208_976
    require(len(before) == len(after) == 1_212_416
            and hashlib.sha256(after).hexdigest() == plan['fangge_after'] == follower.CCM_SELECTOR_AFTER
            and hashlib.sha256(after[:signed]).hexdigest() == plan['signed'] == follower.CCM_SELECTOR_SIGNED
            and before[signed:] == after[signed:], 'G readback, image or retained tail')


def bind_member(raw, plan, read):
    """Bind G task snapshots rather than invent a legacy atomic AP0 observation."""
    report, control, tx, _, sync = media.paired_media(read, raw)
    require(control['protected'] and report['start'], 'unbound protected OPEN or START')
    g = report['binding']
    endpoint = report['fangge']['endpoint']
    paths = report['fangge']['paths']
    lead = media.rx_lead(read('rx-lead'), endpoint)
    snapshots = media.group_install_points(read('install-check'), g, lead, endpoint, sync)
    active = [r for r in snapshots['points'] if r['valid']]
    require(active and all(r['child_sync'] == sync for r in active), 'no bound G child sync')
    mapped = rx_edge.replay_window(raw, plan)
    start = media.start_decisions(raw, media.methods(read('media-methods')), paths)
    event_binding(raw, mapped, paths, start, tx)
    identity = ft.radio_identity(raw, mapped, g)
    require(identity['sync'] == sync and mapped['seed'] == (sync & 65535) ^ (sync >> 16)
            and all(0 <= v < 1 << 24 for v in identity['crc_inputs'].values()),
            'public child sync, hop seed or CRC24 width')
    # Do not export the full firmware log, PDU, peer address or security records.
    identity.pop('phy')
    identity.update(g_sync_source='CCM_SELECTOR install-check task samples',
                    g_sync_points=[r['point'] for r in active], g_sync_complete=snapshots['complete'],
                    hop_seed=mapped['seed'], crc_inputs_distinct=len(set(identity['crc_inputs'].values())) == 2)
    return identity, mapped, tx


def evidence(trial, *, diagnose_agc=False):
    check = seal(trial)
    def data(name):
        return check(name).read_bytes()
    def record(name):
        return json.loads(data(name))
    plan_bytes = data('plan.json')
    plan = json.loads(plan_bytes)
    check_plan(plan)
    check_g_readback(data('flash3372/before.bin'), data('flash3372/after.bin'), plan)
    t, g = record('observe/result.json'), record('observed-3372/result.json')
    gate = record('passive-transition/tcl-preflight.json')
    arm = int(data('observed-3372/armed'))
    require(gate['window'] == WINDOW and gate['flags'] == 'ccm-selector-1'
            and gate['stage'] == 'before-init' and gate['signed'] == plan['signed']
            and HASH.fullmatch(gate['tcl_sha256']) and
            record('observed-3372/tcl-preflight.json') == dict(gate,armed_ns=arm,plan_sha256=PLAN_SHA256),
            'unmatched G pre-init receipts')
    marker = record('observe/announce-request.json')
    uart = data('observe/23121309.uart.bin')
    raw = active_uart(uart, t, marker)
    verified = g['paired_ws63']
    ap1 = record('readback309/result.json')
    image = check('readback309/application.bin')
    require(record('observe-exits.json') == dict(ws63=0, fangge=0)
            and g['serial'] == leader.PROBE and g['marker'] == marker
            and g['boot_exit'] == g['snapshot_exit'] == 0
            and g['hi3372_signed_sha256'] == plan['signed']
            and g['vendor_install_boot_sha256'] == ft.sha(check('observed-3372/normal-restart.log'))
            and marker['receipt_monotonic_ns'] <= g['marker_seen_ns'] <= g['pmu_launch_ns'] < g['record_capture_ns']
            and all(t[k] == v for k,v in verified.items())
            and verified['image'] == plan['ws63_signed'] and verified['package_sha256'] == plan['ws63_package']
            and ap1['serial'] == '23121309' and ap1['plan_sha256'] == PLAN_SHA256
            and all(ap1[k] is True for k in ('whole_range_matches','same_signed_image','erased_pad',
                                            'cpu_running_before_and_after'))
            and ap1['scope'] == plan['ws63_flash_range'] == verified['verified_scope']
            and image.stat().st_size == ap1['bytes_read']
            and ap1['bytes_read'] == ap1['scope'][1] - ap1['scope'][0]
            and ap1['sha256_read'] == verified['readback_sha256'] == plan['readback_309_expected']
            and ft.sha(image) == ap1['sha256_read'], 'CDC1 paired boot or readback')
    length = ap1['signed_image_length']
    require(0 < length <= ap1['bytes_read'], 'T image size')
    with image.open('rb') as src:
        require(hashlib.sha256(src.read(length)).hexdigest() == plan['ws63_signed']
                and src.read() == b'\xff'*(ap1['bytes_read']-length), 'T signed bytes or padding')

    def g_read(tag):
        blob = data('observed-3372/'+tag+'.bin')
        require(hashlib.sha256(blob).hexdigest() == g[tag+'_sha256'], 'unbound G record')
        return blob

    identity, mapped, startup = bind_member(raw, plan, g_read)
    for filename in PASSIVE:
        check('passive-transition/'+filename)
    check('observe/label-status-boundaries.json')
    armed, receipt = (record('passive-transition/'+s+'.json') for s in ('armed','result'))
    aux = plan['passive_iq_auxiliary']
    require(armed['delay_ns'] == aux['trigger_delay_ns'] and armed['complete'] is False and armed['restored'] is False and armed['plan_sha256']==PLAN_SHA256
            and armed['serial']==aux['serial'] and armed['boot']==aux['boot']
            and armed['armed_monotonic_ns']==receipt['armed_monotonic_ns'] <= arm <= marker['receipt_monotonic_ns']
            <= receipt['trigger']['request_monotonic_ns']
            and receipt['trigger']['announcement'] == marker and receipt['delay_ns']==aux['trigger_delay_ns'],
            'foreign or stale receiver arm')
    rec, channels, raw_bytes = ft.dual_record(trial, plan_bytes, diagnose_agc=diagnose_agc)
    require(raw_bytes == uart and rec['raw_uart_sha256'] == t['uart_sha256'], 'T UART changed')
    return rec, identity, channels, mapped, startup


def extent(view):
    """Half-open ADC spans. Never infer unobserved symbols for a short/ambiguous header."""
    start = view['start']
    out = dict(prefix_start=start, control_start=start + ft.PREFIX*ft.SPS,
               centre_on_filter_edge=view['centre_mhz'] in (2436,2446), alias_excluded=False)
    require(0 <= start < ft.SCANS, 'ADC scan index')
    if 'seed' not in view:
        return out
    out['control_end'] = start + (ft.PREFIX + ft.CONTROL)*ft.SPS
    require(0 <= start < out['control_end'] <= ft.SCANS, 'A3 extent')
    if 'frame_scans' in view:
        end = start+view['frame_scans']
        crc = end - ft.CRC_WIDTH*ft.SPS
        require(view['inspected_scans'] == view['frame_scans'] and
                0 < view['length'] <= 2047 and crc == out['control_end'] + view['length']*8*ft.SPS
                and end <= ft.SCANS and HASH.fullmatch(view['opaque_sha256']), 'bad FT1 extent')
        out.update(opaque_start=out['control_end'], crc24_start=crc, end=end)
    return out


def summarize(rows, table, startup):
    """Only exact simultaneous views of a CRC-valid data codeword may collapse."""
    by_bin = defaultdict(list)
    for view in rows:
        require(view['channel'] in (1,2) and view['centre_mhz'] in ft.CENTRES, 'unexpected ADC channel or centre')
        key = (view['start'], view['centre_mhz'])
        require(not any(x['channel']==view['channel'] for x in by_bin[key]), 'duplicate ADC view')
        by_bin[key].append(view)
    packets = [dict(packet, span=extent(packet)) for k in sorted(by_bin)
               for packet in ft.combine(by_bin[k])]
    valid = [r for r in packets if r['status']=='crc24' and r['crc24']['installed']
             and r['length']>0 and not r['reserved'] and not r['empty']]
    # CRC agreement with the B0-only alternative never silently qualifies the installed model.
    direct = ft.align(valid,table)
    folded = ft.align(valid,table,folded=True)
    unique_slots = []
    if len(valid) >= 2 and direct and folded:
        hypotheses = {tuple((s['event'], s['role'], s['mhz']) for s in fit['assignment'])
                      for fit in direct+folded}
        if len(hypotheses) == 1:
            for slot, packet in zip(direct[0]['assignment'], valid, strict=True):
                ev = table[slot['event']]
                unique_slots.append(dict(start=packet['start'],event=slot['event'],role=slot['role'],
                        seed=slot['seed'],revision=ev['revision'],g_tick=ev['g_tick'],t_rx_class=ev['descriptor'],
                        t_slot_is_local_tx=slot['role']=='T',tx=packet['tx'],rx=packet['rx']))
    return dict(observations=rows, packets=packets, data_views=sum(r['status']=='crc24' for r in rows),
                data_packets=sum(r['status']=='crc24' for r in packets), installed_candidates=len(valid),
                dual_same_scan=sum(len(p['views'])==2 for p in packets),
                direct_fits=direct, modulo16_fits=folded, conditional_slots=unique_slots,
                relative_gate_us=125, first_pd=ft.first_pd(startup,table),
                count_bound=False, rf_to_pd_joins=0, rf_to_pcm_joins=0, mic_verified=False,
                absolute_frequency_verified=False, calibrated_error_us=None, performance_eligible=False)


def review(trial, workers, *, packet_evidence=False, diagnose_agc=False):
    record, ident, channels, mapped, startup = evidence(trial, diagnose_agc=diagnose_agc)
    rows = ft.dual_scan(channels, ident, workers)
    table = ft.predict(mapped)
    summary = summarize(rows,table,startup)
    if packet_evidence:
        from coupler_ft1_identity import packet_matrix
        summary['packet_matrix'] = packet_matrix(summary, table, ident, record)
    return dict(version=1, trial=WINDOW, seal=INPUT_SEAL, plan_sha256=PLAN_SHA256, identity=ident,
                instrument=record, centres_mhz=list(ft.CENTRES),
                scope='CDC1 only. FT1 2 MHz digital bins. Frequency and role assignments conditional '
                      'on map models and complete samples. CRC24 is not MIC or proof of media.',
                **summary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial',type=Path)
    parser.add_argument('--workers',type=int,default=1,choices=range(1,7))
    parser.add_argument('--packet-evidence',action='store_true',
                        help='audit per-channel rails, event ambiguity and leave-one-out schedule fits')
    parser.add_argument('--diagnose-agc',action='store_true',
                        help='separate changing slow-attack telemetry from restored RF controls')
    args = parser.parse_args()
    print(json.dumps(review(args.trial.absolute(),args.workers,packet_evidence=args.packet_evidence,
                            diagnose_agc=args.diagnose_agc),indent=2,allow_nan=False))
