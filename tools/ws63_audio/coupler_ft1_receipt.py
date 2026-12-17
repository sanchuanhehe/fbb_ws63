#!/usr/bin/env python3
"""Offline selection in a retired, externally pinned protected media window.

No online or transport calls. No expected body, key, ticket, chosen scan number
or response is an input. Only public summary data leave the command line.
"""
import argparse
from dataclasses import dataclass
import hashlib
from itertools import product
import json
from pathlib import Path
import re
import sys

import numpy as np

import coupler_ft1_media as media

ft, it, check = media.ft, media.interval, media.require
fields = media.fields
RATE = media.gaps.SCANS_US
SIZE = 324
FRAME = (ft.PREFIX + ft.CONTROL + 8*SIZE + ft.CRC_WIDTH)*ft.SPS
SIGNATURE = '79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36'
G, T, ADC = media.G, media.T, media.ADC
CODE = {'acpu':'296baded6bec999fe9e3326e53796953168f78dd8677436bdc05b4443c7d7f74',
        'bt':'6b4fec7cecd0a5ff132414ea29d521d9792956614b0bd6ef520afd0dce17bc5e'}


class NoCandidate(ValueError):
    pass


@dataclass(frozen=True)
class Input:
    trial: Path
    seal_sha256: str
    plan_sha256: str
    scan: Path | None
    scan_sha256: str | None
    rx1: Path
    rx2: Path
    joint: Path | None = None


def regular(path):
    p = Path(path).absolute()
    check(p.resolve() == p and p.is_file(), 'missing or redirected file')
    return p


class Sealed(media.Archive):
    """Re-use the bounded file verifier, without current-device or plan access."""
    def __init__(self, spec):
        self.root = Path(spec.trial).absolute()
        check(self.root.resolve() == self.root and self.root.parent == media.stage.TRIAL.parent and
              re.fullmatch(r'hi3372-media-(guard|receipt)-[0-9]{8}', self.root.name), 'wrong trial')
        self.ac2 = self.guard = True
        self.seal, self.plan_sha = spec.seal_sha256, spec.plan_sha256
        check(all(type(x) is str and media.cdc.HASH.fullmatch(x) for x in (self.seal, self.plan_sha)),
              'invalid independent pins')
        manifest = regular(self.root/'SHA256SUMS').read_bytes()
        check(hashlib.sha256(manifest).hexdigest() == self.seal, 'different seal')
        self.checked, self.index = set(), {}
        for row in manifest.decode().splitlines():
            digest, name = row.split('  ', 1)
            name = name.removeprefix('./')
            check(media.cdc.HASH.fullmatch(digest) and name not in self.index and
                  not Path(name).is_absolute() and '..' not in Path(name).parts and str(Path(name)) == name,
                  'invalid seal entry')
            self.index[name] = digest
        check(self.index.get('plan.json') == self.plan_sha, 'different plan')

    def file(self, name, expected=None):
        check(name in self.index, 'unsealed input')
        regular(self.root/name)
        return super().file(name, expected)


def plan_gate(a):
    p = a.row('plan.json')
    fields(p, ws63_trial=a.root.name, hi3372_trial=a.root.name, role_order='FangGe G / WS63 23121309 T',
           controller=SIGNATURE, signed=media.stage.SIGNED, fangge_after=media.stage.FULL,
           vendor_ac2_version=1, vendor_ccm_selector_version=2, vendor_install=True,
           vendor_rxpd_window_version=1, vendor_slot_trace_version=1, vendor_rx_guard_version=1,
           vendor_tx_retire_version=1, pcm_bytes=SIZE-4, interval_us=10000, receive_first_us=400000,
           stock_bandwidth=1, rounds=1, retry=0, diagnostic_only=True, performance_eligible=False)
    check(not any(k in p for k in ('vendor_ac1_version','vendor_parent_iv_version','parent_protection_version')),
          'mixed configuration')
    return p


def stage_gate(pair, owner):
    gates = pair['fangge_checks']
    fields(gates, suite_binding=True, suite_both_ac1=False, suite_both_ac2=True,
           open_member=True, dual_path=True, same_member=True, start_reply=True, reverse_start=True)
    group = pair['group_install']
    active = [v for v in group['points'] if v['valid']]
    check(pair['owner'] == owner and active and all(p['header'] == 0 for p in active), 'wrong H or owner')
    fields(pair['member_auth'], state=0x11)
    fields(pair['member_auth']['indication'], crypto_algo=2, integr_chk_ind=0, both_enabled=True)
    suite = pair['suite']
    check(suite['algorithm'] == 'AES' and suite['key_deriv_algo']['T'] == 2 and
          all(suite['checks'][side]['observed'] > 0 and not suite['checks'][side]['mismatched_slots']
              for side in ('G','T')) and not any(v['mismatched_ordinals'] for v in suite['t_packets'].values()),
          'different observed selector')
    fields(pair['ws63_pools'], parent=owner[0], tx_used=0, rx_used=0, credits=2, native_rx=0,
           txpd=0, buffers=0, queued=0, inflight=0, completed=0, irq=0)
    retired = pair['fault_owners']
    fields(retired, group_counts=[0,0], list_empty=True)
    if not pair['normal_release']:
        fields(retired, same_member=True, both_cancelled=True)
        fields(retired['flags'], stop=True, cancel=True, invalid=False)
    return len(active)


def member(a, p):
    """Check operational retirement, not a clean PCM media verdict."""
    fields(a.row('observe-exits.json'), ws63=0, fangge=0)
    obs, marker = a.row(T+'result.json'), a.row(T+'announce-request.json')
    readback = a.row('readback309/result.json')
    fields(readback, serial='23121309', trial=a.root.name, plan_sha256=a.plan_sha,
           sha256_read=p['readback_309_expected'], whole_range_matches=True, same_signed_image=True,
           erased_pad=True, cpu_running_before_and_after=True, openocd_exit=0)
    a.file('readback309/application.bin', p['readback_309_expected'])
    fields(obs, image=p['ws63_signed'], package_sha256=p['ws63_package'],
           readback_sha256=p['readback_309_expected'])
    g = a.row(G+'result.json')
    fields(g, trial=a.root.name, plan_sha256=a.plan_sha, serial=media.stage.g.PROBE,
           confirmed=True, stage='retired', snapshot_exit=0, snapshot_verified=True, g_phase='disconnected',
           t_quiet='connected_then_disconnected', g_parent_down=True, same_boot_reuse=False, boot_exit=0,
           signed=p['signed'], hi3372_signed_sha256=p['signed'], hi3372_elf_sha256=p['elf'],
           flash_sha256=p['fangge_after'], t_signed_sha256=p['ws63_signed'],
           t_flash_sha256=p['readback_309_expected'], marker=marker,
           t_result_sha256=a.index['readback309/result.json'], t_window_sha256=a.index[T+'result.json'])
    idle = a.row(media.IDLE+'result.json')
    fields(idle, trial=a.root.name, plan_sha256=a.plan_sha, stage='idle', confirmed=True, snapshot_exit=0,
           snapshot_verified=True, flash_sha256=p['fangge_after'], signed=p['signed'])
    fields(g, idle_sha256=a.index[media.IDLE+'result.json'])
    for core, digest in CODE.items():
        for prefix, receipt in ((media.IDLE,idle), (G,g)):
            fields(receipt, **{core+'_live_code_info_sha256':digest})
            for kind in ('live','expected'):
                a.file(prefix+core+'-'+kind+'-code-info.bin', digest)
    uart = a.file(T+'23121309.uart.bin').read_bytes()
    raw = media.active_uart(uart, obs, marker)
    cleared = [r for r in raw.splitlines() if r.startswith(b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=1 ')]
    check(media.stage.quiet_t(raw) == g['t_quiet'] and len(cleared) == 1 and
          cleared[0].endswith(b' cleared=1 scope=private-copy-only irq=0'), 'not retired')
    cuts = media.stage.t.label_status_boundaries(uart, obs['reset_boundary']['offset'])
    check(cuts == {k:v['uart_offset'] for k,v in a.row(T+'label-status-boundaries.json').items()}
          and marker['uart_offset'] < cuts['connected'] < cuts['configured'] < cuts['disconnected'],
          'crossed observation boundaries')

    def fetch(tag):
        return a.file(G+tag+'.bin', g[tag+'_sha256']).read_bytes()

    ident, mapped, _ = media.cdc.bind_member(raw, p, fetch)
    pair = media.stage.join_media(fetch, raw, media.stage.local_media(fetch), ac2=True)
    t = ident['t']
    owner = (t['parent'], t['child'], int(ft.one(raw,'QUERY_VENDOR_RADIO')['acb']), t['handle'])
    h0 = stage_gate(pair, owner)
    return ident, ft.predict(mapped), pair['t_packets']['tx'], h0


def receiver(a, p, spec):
    """Read only the agreed two splits and the actual joint ADC capture."""
    raw = a.root/ADC/'transition.iq16'
    for path, name in ((raw if spec.joint is None else spec.joint, 'transition.iq16'),
                       (spec.rx1,'transition.rx1.iq16'), (spec.rx2,'transition.rx2.iq16')):
        check(regular(path) == a.root/ADC/name, 'wrong RX binding')
    iq, status = media.receiver(a, p)
    check(iq is not None and status['restored'] and status['scans'] == ft.SCANS and
          status['rate_hz'] == ft.RATE == 16_000_000, 'unavailable receiver')
    meta = a.row(ADC+'receiver.json')
    layout = meta['configured_dual']
    fields(layout, format='le:S12/16>>0', components=['rx1_i','rx1_q','rx2_i','rx2_q'],
           columns=[0,1,2,3], bytes_per_scan=8)
    fields(meta['actual'], in_voltage_sampling_frequency='16000000', in_voltage_rf_bandwidth='10000000',
           out_altvoltage0_RX_LO_frequency='2441000000', out_altvoltage1_TX_LO_powerdown='1')
    capture, = meta['captures']
    for ch, row in enumerate(capture['summary']['channels'], 1):
        check(row['path'] == f'transition.rx{ch}.iq16' and iq[ch].shape == (ft.SCANS,2)
              and iq[ch].dtype == np.dtype('<i2'), 'different split')
    return iq


def selected_rows(views, iq, ident):
    """Keep conflicting records. Never silently round or fuse different raw words."""
    primary = media.edges.populations(views, [])
    positions = {(v['start'], v['centre_mhz']) for v in views if it.valid(v)}
    intervals = sum((s+1, f) in positions for s, f in positions)
    check(intervals <= 2, 'unsupported one-scan ambiguity')
    if intervals:
        groups = [g for _,g in it.bound_groups(primary, iq, ident, pair_count=intervals)]
    else:
        groups = media.ac2_groups(primary, iq, ident)
    rows = [dict(views=g, scans=sorted({v['start'] for v in g}), bin_mhz=g[0]['centre_mhz'],
                 seed=g[0]['seed']) for g in groups]
    check(all(max(left['scans']) + left['views'][0]['frame_scans'] <= min(right['scans'])
              for left,right in zip(rows, rows[1:])), 'overlapping frames')
    check(len({g[0]['opaque_sha256'] for g in groups}) == len(groups), 'repeated opaque body')
    return rows


def bound_scan(spec, a, table):
    """An optional external survey cannot suppress or replace any raw detection."""
    check((spec.scan is None) == (spec.scan_sha256 is None), 'incomplete survey pins')
    if spec.scan is None:
        return None
    path = regular(spec.scan)
    check(path.name == 'scan.json' and path.stat().st_size <= 16*1024*1024
          and path.parent.parent == a.root.parent, 'wrong scan input')
    raw = path.read_bytes()
    check(hashlib.sha256(raw).hexdigest() == spec.scan_sha256, 'changed scan')
    old = json.loads(raw)
    fields(old, seal=a.seal, plan=a.plan_sha, table=[{k:r[k] for k in ('event','seed','g_rf','t_rf')}
                                                    for r in table])
    return old['primary']


def compare_scan(previous, views, rows):
    if previous is None:
        return
    public = ('channel','start','centre_mhz','seed','length','tx','rx','header28','rail_words',
              'cfo_khz','preamble_errors','sync_errors','status','frame_scans','crc24')
    old = [v for g in previous['groups'] for v in g['views']] + previous['other_views']
    current = [{k:v[k] for k in public if k in v} for v in views]
    check(sorted(old, key=it.key) == sorted(current, key=it.key) and
          [(r['scans'],r['bin_mhz']) for r in previous['groups']] ==
          [(r['scans'],r['bin_mhz']) for r in rows], 'survey differs from raw detections')


def choose(groups):
    """Freeze the first strict position, not the first that passes a later test."""
    eligible = []
    for row in groups:
        views, starts = row['views'], row['scans']
        if len(starts) != 1 or sorted(v['channel'] for v in views) != [1, 2]:
            continue
        if row['bin_mhz'] not in ft.CENTRES or not all(
                v['start'] == starts[0] and v['centre_mhz'] == row['bin_mhz'] and v['seed'] == row['seed'] and
                v['length'] == SIZE and v['frame_scans'] == FRAME and v['status'] == 'crc24'
                and v['crc24']['installed'] and v['preamble_errors'] == v['sync_errors'] == 0
                and (v['channel'] != 2 or v['rail_words'] == 0) for v in views):
            continue
        eligible.append(row)
    if not eligible:
        raise NoCandidate('no simultaneous primary candidate')
    first = min(r['scans'][0] for r in eligible)
    winners = [r for r in eligible if r['scans'][0] == first]
    check(len(winners) == 1, 'ambiguous first scan')
    return winners[0], len(eligible)


def check_view(iq, v, ident, *, control):
    """Repeat correlation at the recorded location, no tuning by CRC."""
    n = (ft.PREFIX+ft.CONTROL)*ft.SPS if control else FRAME
    i = v['start']
    raw = iq[i-64:i+n+64]
    check(len(raw) == n+128, 'truncated raw support')
    d = it.discriminator(raw, v['centre_mhz'])
    hits, _ = ft.acquire(d, ft.prefix(ident['sync']))
    check(len(hits) == 1 and hits[0][1] == 64 and hits[0][3:] == (0, 0)
          and abs(hits[0][2]*1000-v['cfo_khz']) < 0.001, 'prefix binding')
    rail = int(np.count_nonzero((raw[64:-64] == -2048) | (raw[64:-64] == 2047)))
    check(rail == v['rail_words'], 'unexpected clipping')
    word = d[64:64+n].reshape(-1, ft.SPS).mean(axis=1) > v['cfo_khz']/1000
    check(np.array_equal(word[:ft.PREFIX], ft.prefix(ident['sync']) > 0), 'different synchronization')
    decoded = ft.decode(word[ft.PREFIX:].astype('B'), ident['sync'], ident['crc_inputs'])
    check(all(decoded[k] == v[k] for k in ('header28','seed','length','status','tx','rx')),
          'different control')
    if control:
        check(decoded['status'] == 'empty_control' and decoded['header28'] == 4, 'nonempty control')
        return None
    check(it.valid(decoded) and decoded['length'] == SIZE and decoded['crc24'] == v['crc24']
          and decoded['frame_scans'] == n, 'invalid installed CRC or length')
    verified = it.fixed_word(iq, dict(v, **decoded, inspected_scans=n), i, ident)
    check(np.array_equal(verified, word), 'different complete word')
    return word, decoded['opaque_sha256']


def require_unique(series, slots, folded, start, expected):
    index, = [i for i, r in enumerate(series) if r['start'] == start]
    n = 0
    for _, path in media.gaps.solve(series, slots, folded):
        n += 1
        check(n <= 65536 and path[index][1:] == expected, 'ambiguous or unbounded direction')
    check(n, 'no joint direction')
    return n


def direction(rows, empty, table, start):
    """Primary only. Recheck both frequency models at ALL independent interval endpoints."""
    slots = {s:list(ft.locations(table, s)) for s in table[0]['g_rf']}
    timings = [[g['views'][0], g['views'][-1]] if len(g['scans']) > 1 else [g['views'][0]] for g in rows]
    fixed, controls, verdicts = set(), set(), []
    for choice in product(*timings):
        series = list(choice)
        at, = [i for i,v in enumerate(series) if v['start'] == start]
        for folded in (False, True):
            fits = ft.align(series, table, folded=folded)
            check(len(fits) == 1, 'no unique complete primary schedule')
            current = fits[0]['assignment'][at]
            key = media.identity.slot(current)
            check(key[1] == 'T' and key[2] == series[at]['centre_mhz'] and
                  media.identity.holdout(at, series, table, slots, current) is True, 'direction not held out')
            fixed.add(key)
            joint = sorted(series+empty, key=lambda v:v['start'])
            fits = ft.align(joint, table, folded=folded)
            check(len(fits) == 1, 'ambiguous control model')
            event = [(v,media.identity.slot(s)) for v,s in zip(joint,fits[0]['assignment'],strict=True)
                     if s['event'] == key[0]]
            check(len(event) == 2 and event[1][0]['start'] == start and event[1][1] == key and
                  event[0][1] == (key[0], 'G', key[2]) and event[0][0]['status'] == 'empty_control',
                  'missing empty lead')
            other = event[0][0]['start']
            controls.add(other)
            n = require_unique(joint, slots, folded, start, key)
            independent = require_unique([r for r in joint if r['start'] != other], slots, folded, start, key)
            verdicts.append(dict(folded=folded, joint_paths=n, paired_control_omitted_paths=independent))
    check(len(fixed) == len(controls) == 1, 'disagreeing primary models')
    return fixed.pop()[0], controls.pop(), verdicts


def _hashes(word, seed):
    """Private, host-local A3 slices. No plaintext or MIC interpretation."""
    bits = word[ft.PREFIX:]
    stop = ft.CONTROL+SIZE*8
    check(len(bits) == stop+ft.CRC_WIDTH, 'wrong A3 span')
    opaque = np.packbits(bits[ft.CONTROL:stop] ^ ft.stream(seed)[ft.CONTROL:stop], bitorder='little')
    try:
        check(opaque.nbytes == SIZE, 'wrong octet count')
        return hashlib.sha256(opaque[:320]).digest(), hashlib.sha256(opaque).digest()
    finally:
        opaque.fill(0)


def _verified(spec):
    a = Sealed(spec)
    p = plan_gate(a)
    ident, table, tx, h0 = member(a,p)
    old = bound_scan(spec, a, table)
    iq = receiver(a,p,spec)
    views = ft.dual_scan(iq, ident, 2)
    rows = selected_rows(views, iq, ident)
    compare_scan(old, views, rows)
    selected, count = choose(rows)
    start, mhz = selected['scans'][0], selected['bin_mhz']
    empty = [v for v in views if v['channel'] == 1 and v['status'] == 'empty_control']
    for v in empty:
        check_view(iq[1], v, ident, control=True)
    event, g, models = direction(rows, empty, table, start)
    check(tx['rows'], 'no first T timing reference')
    first = tx['rows'][0]
    check(first['ordinal'] == 1 and first['valid'] and first['length'] == SIZE and
          first['event'] == first['base'] == first['sed76'] and
          0 <= (event-first['event'])*p['interval_us'] < p['receive_first_us'], 'outside early T window')
    found = {}
    for v in selected['views']:
        ch = v['channel']
        hits = media.following_window(iq[ch], g, event, mhz, ident['sync'])['hits']
        check(len(hits) == 1 and hits[0]['scan'] == start, 'ambiguous following-slot check')
        found[ch] = check_view(iq[ch], v, ident, control=False)
    check(np.array_equal(found[1][0], found[2][0]), 'different raw words across channels')
    receipts = _hashes(found[2][0], selected['seed'])
    check(receipts[1].hex() == found[1][1] == found[2][1], 'independent unpack failed')
    body = start+(ft.PREFIX+ft.CONTROL)*ft.SPS
    public = dict(available=True, trial=a.root.name, primary_only=True, survey_supplied=old is not None,
                  primary_views=len(views), positions=len(rows), eligible_exact_pairs=count,
                  selected_positions=1, scan=start, digital_mhz=mhz, exclusive_end=start+FRAME,
                  start_us=start/RATE, duration_us=FRAME/RATE, body_scans=[body, body+SIZE*8*ft.SPS],
                  stages_retired=True, protocol_clear_observed=True, h0_samples=h0, suite_ac2=True,
                  installed_crc24=True, control_crc_unique=True, channel_word_equal=True,
                  rail_words={str(v['channel']): v['rail_words'] for v in selected['views']},
                  conditional_role='T', conditional_event=event, empty_control_scan=g, delta_us=(start-g)/RATE,
                  missing_scans='unknown', direction_is_conditional=True, held_out_primary=True, models=models,
                  hardware_joins=0, pcm_joins=0, mic_verified=None, performance_eligible=False,
                  scope_octets=[320, SIZE], full_digest_matches_both_views=True)
    return public, receipts


def candidate_hashes(spec):
    """Return two 32-byte SHA256 values in-process only. Any exception means no submission."""
    return _verified(spec)[1]


def review_and_hashes(spec):
    """For a local owner only. Retain the summary, never log the second result."""
    return _verified(spec)


def review(spec):
    """Metadata only. No fallback to another view, ticket or archive."""
    return _verified(spec)[0]


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for arg in ('trial','rx1','rx2','joint','scan'):
        cli.add_argument('--'+arg, type=Path, required=arg not in ('joint','scan'))
    for arg in ('seal','plan','scan'):
        cli.add_argument('--'+arg+'-sha256', required=arg != 'scan')
    try:
        result = review(Input(**vars(cli.parse_args())))
    except NoCandidate:
        print(json.dumps(dict(available=False, selected_positions=0, reason='no_strict_pair')))
        return 1
    except Exception:
        # Do not put parser exceptions, paths, payloads, or digests on stdout.
        print(json.dumps(dict(available=False, selected_positions=0, reason='verification_failed')))
        return 1
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
