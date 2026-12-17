#!/usr/bin/env python3
"""Offline FT1 replay of a sealed media window. Public observations only."""
import argparse
from collections import Counter
from itertools import product
import json

import numpy as np

import coupler_ft1 as ft
from coupler_ft1 import require
import coupler_ft1_cdc as cdc
import coupler_ft1_edges as edges
import coupler_ft1_gaps as gaps
import coupler_ft1_identity as identity
import coupler_ft1_interval as interval
import ccm_evidence
import media_observe as stage
from media_observe import fields
import passive_rx2
import passive_transition as iq
from tx_retire_relation import active_uart


PLAN = '2f3b9be085eb035aad603f2d00f39c1e7314492d58f0347317e4905621551a29'
SEAL = 'bc94ad766bde16f1fb6d68893230617222e77c999a35300886301e2fa4b46fba'
# Lock these after plan review and after retirement. No caller-supplied paths or pins.
AC2_PLAN = 'eac71d4044737c9c85914f5dfe5cc3de71bb13e58af251e04dd113ddcf45b8be'
AC2_SEAL = 'bf18bb6956d0107d30a44d5b23cbc3155f6b39f176550c78d7bc887e77df727e'
AC2_PARKED = '800211dba2a9ebc83301a8890ff7fe97b9a809235f56d365ef459420cf11c9fc'
GUARD_NAME = 'hi3372-media-guard-20261217'
GUARD_PLAN = 'e63a232eb7dd9ebfa5e1813fd5b903e84bf026211b695422be63ea95e98ed4fe'
GUARD_SEAL = '26ef7daeffcb8bc2fc7a125bf8210f71663820994965673c736bd63c67a83cce'
G, T, ADC = 'observed-3372/', 'observe/', 'passive-transition/'
IDLE = 'hi3372-boot-records/'


class Archive:
    """Check only inputs selected by this tool, never open paths supplied by metadata."""
    def __init__(self, *, ac2=False, guard=False):
        require(not (ac2 and guard), 'select one media archive')
        self.guard = guard
        self.ac2 = ac2 or guard
        self.root, self.plan_sha, self.seal = stage.TRIAL, PLAN, SEAL
        if self.ac2:
            require(all(type(s) is str and cdc.HASH.fullmatch(s) for s in (AC2_PLAN, AC2_SEAL))
                    and len({PLAN, SEAL, AC2_PLAN, AC2_SEAL}) == 4, 'AC2 not frozen')
            require(stage.AC2 == stage.TRIAL.parent/'hi3372-media-ac2-20261217', 'wrong AC2 archive')
            self.root, self.plan_sha, self.seal = stage.AC2, AC2_PLAN, AC2_SEAL
        if guard:
            pins = [PLAN, SEAL, AC2_PLAN, AC2_SEAL, AC2_PARKED, GUARD_PLAN, GUARD_SEAL]
            require(all(type(s) is str and cdc.HASH.fullmatch(s) for s in pins)
                    and len(set(pins)) == len(pins), 'GUARD not frozen')
            require(stage.GUARD == stage.TRIAL.parent/GUARD_NAME, 'wrong GUARD archive')
            self.root, self.plan_sha, self.seal = stage.GUARD, GUARD_PLAN, GUARD_SEAL
        path = self.root/'SHA256SUMS'
        require(path.resolve() == path and ft.sha(path) == self.seal, 'unsealed media input')
        self.index = {}
        for line in path.read_text().splitlines():
            digest, name = line.split('  ', 1)
            name = name.removeprefix('./')
            require(cdc.HASH.fullmatch(digest) and name not in self.index, 'invalid or duplicate path')
            self.index[name] = digest
        require(self.index.get('plan.json') == self.plan_sha, 'different media plan')
        self.checked = set()

    def file(self, name, expected=None):
        path = self.root/name
        require(path.resolve() == path and self.root in path.parents and name in self.index
                and (expected is None or expected == self.index[name]), 'unbound file '+name)
        if name not in self.checked:
            require(ft.sha(path) == self.index[name], 'changed file '+name)
            self.checked.add(name)
        return path

    def row(self, name):
        return json.loads(self.file(name).read_bytes())


def guard_plan(archive, plan):
    """Only the fixed GUARD candidate may supply a new T image to the AC2 decoder."""
    profile = stage.profile(archive.root)
    previous = stage.profile(stage.AC2)
    require(profile.version == 3 and profile.build == stage.TRIAL.parent/'build-fangge-media-309-guard-20261217'
            and profile.full not in (stage.T_FULL, previous.full)
            and profile.signed not in (stage.T_SIGN, previous.signed), 'wrong GUARD T image')
    fields(plan, ws63_trial=GUARD_NAME, hi3372_trial=GUARD_NAME, ws63_deployment=GUARD_NAME,
           ws63_signed=profile.signed, ws63_package=profile.package, ws63_elf=profile.elf,
           readback_309_expected=profile.full, media_stages_version=3, vendor_rx_guard_version=1, vendor_ac2_version=1,
           vendor_rxpd_window_version=1, vendor_tx_retire_version=1, vendor_ccm_selector_version=2,
           vendor_slot_trace_version=1, hi3372_original_deployment=stage.TRIAL.name,
           hi3372_reused=True, prior_window=stage.AC2.name, prior_ack=AC2_PARKED)
    require(not any(k in plan for k in ('vendor_ac1_version','vendor_parent_iv_version')),
            'mixed GUARD plan')


def guard_prior(original):
    """AC2 supplies the last isolation receipt. MEDIA_STAGES owns the original G full readback."""
    ac2 = Archive(ac2=True)
    receipt = ac2.row(G+'result.json')
    original.file('flash3372/events.jsonl')
    installed = original.index['flash3372/events.jsonl']
    fields(receipt, trial=stage.AC2.name, plan_sha256=AC2_PLAN, confirmed=True, stage='retired',
           reused_from=stage.TRIAL.name, prior_install_sha256=installed, flash_sha256=stage.FULL,
           prior_g_receipt=original.index[G+'result.json'])
    path = stage.TRIAL.parent/'hi3372-media-ac2-isolation-20261217/isolation.json'
    require(path.resolve() == path and ft.sha(path) == AC2_PARKED, 'wrong AC2 isolation')
    prior = ac2.index[G+'result.json']
    fields(json.loads(path.read_bytes()), trial=stage.AC2.name, plan_sha256=AC2_PLAN,
           manifest=AC2_SEAL, prior_receipt_sha256=prior, serial=stage.g.PROBE, quarantine=True,
           normal_release=False, media_pass=False, same_boot_reuse=False, snapshot_verified=True,
           probe_exit=0)
    return dict(prior_ack=AC2_PARKED, prior_g_receipt=prior, prior_install_sha256=installed)


def reused_g(archive, base, retired):
    """Prior full readback, current boot and two live image witnesses. Never claim a fresh dump."""
    previous = Archive()
    previous.file('flash3372/after.bin', stage.FULL)
    require(not any(k.startswith(('flash3372/', 'first-boot/')) for k in archive.index),
            'unexpected G installation')
    proof = dict(reused_from=stage.TRIAL.name, prior_g_receipt=previous.index[G+'result.json'],
                 g_reset_sha256=archive.index['g-isolate/result.json'])
    if archive.guard:
        proof.update(guard_prior(previous))
    fields(retired, **proof, idle_sha256=archive.index[IDLE+'result.json'])
    reset = archive.row('g-isolate/result.json')
    archive.file('g-isolate/normal-restart.log', reset['log'])
    fields(reset, plan_sha256=archive.plan_sha, exit=0,
           log=stage.log_proof(archive.root/'g-isolate', 'boot'))
    idle = archive.row(IDLE+'result.json')
    fields(idle, **base, **proof, stage='idle', confirmed=True, snapshot_exit=0, snapshot_verified=True,
           flash_sha256=stage.FULL, signed=stage.SIGNED)
    for core in ('acpu', 'bt'):
        name = core+'-live-code-info.bin'
        prior = previous.file(G+name)
        require(prior.stat().st_size == 72, 'unexpected G code info size')
        digest = previous.index[G+name]
        for path, receipt in ((IDLE, idle), (G, retired)):
            fields(receipt, **{core+'_live_code_info_sha256': digest})
            archive.file(path+name, digest)
            archive.file(path+core+'-expected-code-info.bin', digest)
    for name, _ in stage.g.records_for(stage.g.CCM_SELECTOR_LAYOUT):
        archive.file(IDLE+name+'.bin', idle[name+'_sha256'])
    archive.file(IDLE+'tx-first-order.bin', idle['tx-first-order_sha256'])
    stage.idle_state(archive.root/IDLE)


def guard_coverage(raw, edge):
    """A separate T-side observation. It cannot select or merge any RF position."""
    guard = cdc.rx_edge.guard_fields(raw)
    fields(guard, **{k: edge[k] for k in ('generation','handle','cookie','descriptors','first_n')})
    return dict(coverage=guard['coverage'], no_opportunity=guard['no_opportunity'],
                scope=guard['scope'], associated=False)


def member(archive, plan, *, rf_only=False):
    """Use the actual media-stages observer, then the shared protected OPEN/START binding."""
    root = archive.root
    if archive.ac2:
        archive.file('operator.tcl', plan['tcl_sha256'])
    base = stage.plan(root)
    fields(plan, g_entry_sha256=base['g_entry_sha256'], tcl_sha256=base['tcl_sha256'])
    profile = stage.profile(root)
    t_full, t_signed = profile.full, profile.signed
    if archive.ac2:
        require(all(type(s) is str and cdc.HASH.fullmatch(s) for s in (t_full, t_signed))
                and t_full != stage.T_FULL and t_signed != stage.T_SIGN, 'AC2 T not pinned')
        fields(archive.row('readback309/result.json'), trial=root.name, plan_sha256=archive.plan_sha,
               serial=stage.t.SERIAL, sha256_read=t_full, openocd_exit=0,
               scope=[0x230000,profile.end], bytes_read=profile.end-0x230000,
               same_signed_image=True, erased_pad=True, whole_range_matches=True)
    else:
        archive.file('flash3372/after.bin', stage.FULL)
    archive.file('readback309/application.bin', t_full)
    for name in ('armed', 'tcl-preflight.json', 'window.json', 'mode-g-start.json',
                 'normal-restart.log', 'uart.bin'):
        archive.file(G+name)
    for name in ('result.json', '23121309.uart.bin', 'announce-request.json'):
        archive.file(T+name)
    archive.file(ADC+'armed.json')
    uart, offset, quiet = stage.t_window(root)
    require(quiet == 'connected_then_disconnected', 'incomplete T connection')
    witness = stage.window_witness(root, base, uart, offset)
    g = archive.row(G+'result.json')
    fields(g, **base, **witness, stage='retired', confirmed=True, snapshot_exit=0, snapshot_verified=True,
           t_quiet=quiet, g_parent_down=True, same_boot_reuse=False, flash_sha256=stage.FULL,
           t_flash_sha256=t_full, signed=stage.SIGNED, t_signed_sha256=t_signed)
    if archive.ac2:
        fields(g, t_result_sha256=archive.index['readback309/result.json'])
        reused_g(archive, base, g)
    raw = active_uart(uart, archive.row(T+'result.json'), witness['marker'])
    cuts = stage.t.label_status_boundaries(uart, offset)
    labels = archive.row(T+'label-status-boundaries.json')
    require(cuts == {k: v['uart_offset'] for k, v in labels.items()} and
            witness['marker']['uart_offset'] < cuts['connected'] < cuts['configured'] < cuts['disconnected'],
            'wrong T receipt boundary')

    def fetch(tag):
        return archive.file(G+tag+'.bin', g[tag+'_sha256']).read_bytes()

    ident, mapped, startup = cdc.bind_member(raw, plan, fetch)
    if archive.guard:
        require(b'RX_GUARD' not in uart[:offset], 'GUARD before T reset')
        mapped['guard_coverage'] = guard_coverage(raw, mapped['rx_edge'])
    t = ident['t']
    owner = (t['parent'], t['child'], int(ft.one(raw, 'QUERY_VENDOR_RADIO')['acb']), t['handle'])
    if archive.ac2:
        pair = stage.join_media(fetch, raw, stage.local_media(fetch), ac2=True)
        fields(pair['fangge_checks'], suite_binding=True, suite_both_ac1=False, suite_both_ac2=True)
        require(pair['owner'] == owner, 'different AC2 member')
        points, packets = pair['t_points'], pair['t_packets']
    else:
        points, packets = stage.t_stages(raw, owner)
    if rf_only:
        # Count the installed link's independent RF views even if a descriptor
        # snapshot was missed. Never use a neighbouring PD to fill its place.
        require(archive.ac2, 'RF-only mode requires the AC2 archive')
        return ident, mapped, startup, rx_coverage(packets['rx'], mapped)
    valid = local_rx(points, packets, mapped, ac2=archive.ac2)
    return ident, mapped, startup, valid


def rx_coverage(rx, mapped):
    valid, missing = ccm_evidence.bind_rx(rx['rows'], mapped['event_track'])
    require(len(valid)==rx['valid'] and len(rx['rows'])==rx['count'], 'crossed RXPD counts')
    return dict(count=rx['count'], valid=len(valid), invalid_ordinals=rx['invalid'],
                missing_events=missing, overflow=rx['overflow'],
                complete=bool(rx['complete'] and not missing), associated=False)


def local_rx(points, packets, mapped, *, ac2):
    firsts = [p for p in points['points'] if p['stage'] == 'first_rx']
    rx = packets['rx']
    valid, missing = ccm_evidence.bind_rx(rx['rows'], mapped['event_track'])
    if ac2 and not rx['rows']:
        require(not firsts and not missing and not rx['valid'] and not rx['overflow']
                and not mapped['rx_edge']['first_n'], 'unbound empty T history')
        return []
    first, = firsts
    cdc.rx_edge.reuse(mapped['rx_edge']['rows'], first, rx['rows'])
    require(valid and not missing and len(valid) == rx['valid'] and valid[0]['ordinal'] == 1
            and valid[0]['event'] == first['event'], 'partial or foreign T RXPD history')
    return valid


def receiver(archive, plan):
    """Verify the sealed local ADC and restoration. No SSH log or online access."""
    iq.check_auxiliary(plan, required=True)
    result = archive.row(ADC+'result.json')
    fields(result, boot=iq.BOOT, serial=iq.DEVICE, plan_sha256=archive.plan_sha, delay_ns=iq.DELAY_NS)
    if archive.ac2 and (result['complete'] is False or result['restored'] is False):
        require(all(type(result[k]) is bool for k in ('complete', 'restored')), 'invalid ADC state')
        return None, dict(reported_complete=result['complete'], reported_restored=result['restored'],
                          restored=None, scans=None)
    meta, trigger = (archive.row(ADC+x+'.json') for x in ('receiver', 'trigger'))
    fields(result, complete=True, restored=True, trigger=trigger)
    fields(archive.row(ADC+'armed.json'), boot=iq.BOOT, serial=iq.DEVICE, plan_sha256=archive.plan_sha,
           complete=False, restored=False, armed_monotonic_ns=result['armed_monotonic_ns'])
    fields(trigger, announcement=archive.row(T+'announce-request.json'),
           connected=archive.row(T+'label-status-boundaries.json')['connected'])
    fields(meta, boot_id=iq.BOOT, capture_capacity=1)
    fields(meta['actual'], out_altvoltage0_RX_LO_frequency='2441000000')
    restored = ft.restored_controls(meta)
    inv = meta['inventory']
    text = archive.file(ADC+'iio-configured_dual.txt').read_text()
    layout = passive_rx2.dual_inventory(text, inv['ad9361-phy'], inv['cf-ad9361-lpc'])
    require(layout == meta['configured_dual'] and layout['columns'] == [0,1,2,3]
            and layout['adc_rates'] == [ft.RATE]*4, 'different scan mapping')
    cap, = meta['captures']
    fields(cap, complete=True, summary=result['summary'], shared_scan=True, live_buffer_enabled=True,
           live_mask=[1]*4, columns=layout['columns'], bytes_per_scan=8, samples_requested=ft.SCANS,
           local_bytes=8*ft.SCANS, capture_exit=0, download_exit=0, capture_stderr='')
    require(result['armed_monotonic_ns'] <= trigger['announcement']['receipt_monotonic_ns'] <=
            trigger['request_monotonic_ns'] and iq.DELAY_NS <= trigger['age_ns'] <= iq.DELAY_NS+150_000_000 and
            cap['launch_host_monotonic_ns']-trigger['request_monotonic_ns'] == result['prepare_ns'] >= 0,
            'wrong T trigger or ADC launch')
    summary = cap['summary']
    fields(summary, scans=ft.SCANS, rate_hz=ft.RATE)
    joint = np.memmap(archive.file(ADC+'transition.iq16', summary['sha256']), '<i2', 'r').reshape(ft.SCANS, 4)
    channels, rails = {}, {}
    require(len(summary['channels']) == 2, 'expected both splits')
    for i, row in enumerate(summary['channels']):
        path = archive.file(ADC+f'transition.rx{i+1}.iq16', row['sha256'])
        x = np.memmap(path, '<i2', 'r').reshape(ft.SCANS, 2)
        require(np.array_equal(x, joint[:,2*i:2*i+2]) and -2048 <= x.min() and x.max() <= 2047,
                'split order, ADC values or extent')
        rails[i+1] = int(np.count_nonzero((x == -2048) | (x == 2047)))
        fields(row, clipped_words=rails[i+1])
        channels[i+1] = x
    return channels, dict(scans=ft.SCANS, rate_hz=ft.RATE, rail_words=rails, sample_loss=cap['sample_loss'],
                          trigger_ns=trigger['age_ns'], prepare_ns=result['prepare_ns'],
                          restored=restored['settings_restored'], remote_hash_rechecked=False)


def limit(groups, models):
    """One-sided bound. Missing ADC scans can shorten but never lengthen the separation."""
    slots = [s for model in models.values() for s in model]
    first = groups[0]
    starts = [s['nominal_us'] for s in slots if all(identity.matches(v, s, True) for v in first)]
    require(starts, 'no compatible first slot')
    last = max(s['nominal_us'] for s in slots)
    upper = max(v['start'] for v in first) + (last-min(starts))*gaps.SCANS_US + gaps.GATE
    require(all((g[0]['start'] <= upper) == (g[-1]['start'] <= upper) for g in groups),
            'interval straddles support boundary')
    return dict(earliest_slot_us=min(starts), last_slot_us=last, upper_scan_inclusive=upper)


def ac2_groups(population, channels, ident):
    """No presumed count of adjacent views. Keep the established isolated-pair rules."""
    rows = [v for v in population['observations'] if interval.valid(v)]
    positions = {(v['start'], v['centre_mhz']) for v in rows}
    if any((s+1, f) in positions for s, f in positions):
        # The interval model covers a single isolated pair only. With multiple
        # pairs, testing 'all early' / 'all late' would miss mixed assignments.
        return [views for _, views in interval.bound_groups(population, channels, ident)]
    groups = {}
    for v in rows:
        groups.setdefault(v['start'], []).append(v)
    require(len(groups) == population['installed_candidates'], 'conflicting same-scan candidates')
    for start, views in groups.items():
        reference = None
        for v in views:
            word = interval.fixed_word(channels[v['channel']], v, start, ident)
            require(reference is None or np.array_equal(reference, word), 'conflicting simultaneous words')
            reference = word
    return [groups[s] for s in sorted(groups)]


def analyze(population, channels, ident, table, *, ac2=False):
    """Retain both original phases, the whole-window failures and every out-of-bound position."""
    if ac2:
        partial = dict(strict_positions=population['installed_candidates'], positions=None, prefix_count=None,
                       bound=None, models={}, outside_scans=None, conditional_slots=[])
        if not population['installed_candidates']:
            return dict(partial, positions=0, unavailable='no installed CRC24 data')
        try:
            groups = ac2_groups(population, channels, ident)
            partial['positions'] = len(groups)
            require(all(a[-1]['start'] < b[0]['start'] for a,b in zip(groups, groups[1:])),
                    'non-unique ADC position')
            require(table and table[0]['g_rf'], 'no event model')
            return fit_groups(groups, table, ac2=True)
        except ValueError as exc:
            return dict(partial, unavailable=str(exc))
    groups = [views for _, views in interval.bound_groups(population, channels, ident)]
    return fit_groups(groups, table, ac2=False)


def following_window(iq, start, event, mhz, sync):
    """Look for all matching preambles. Never use a payload or a local PD to choose a start."""
    gap = (ft.nominal_us(event, 'T') - ft.nominal_us(event, 'G')) * gaps.SCANS_US
    centre = start + gap
    lo, hi = centre - gaps.GATE - 64, centre + gaps.GATE + ft.PREFIX*ft.SPS + 65
    require(0 <= lo < hi <= len(iq) and mhz in ft.CENTRES, 'missing following-slot support')
    raw = iq[lo:hi]
    hits, _ = ft.acquire(interval.discriminator(raw, mhz), ft.prefix(sync))
    block = gaps.SCANS_US*8
    x = raw[64:-64]
    power = np.var(x[:len(x)//block*block].astype('d').reshape(-1,block,2), axis=1).sum(axis=1)
    return dict(event=event, g_scan=start, bin_mhz=mhz, nominal_scan=centre,
                rails=int(np.count_nonzero((raw == -2048) | (raw == 2047))),
                peak_rms=round(float(np.sqrt(power.max())),3),
                hits=[dict(scan=lo+i, offset_us=(lo+i-start)/gaps.SCANS_US,
                           preamble_errors=pe, sync_errors=se)
                      for _,i,_,pe,se in hits if abs(lo+i-centre) <= gaps.GATE])


def following_slots(population, groups, iq, table, sync):
    """Conditional, continuous primary-grid interpretation. No attribution to either device."""
    controls = [v for v in population['observations'] if v['channel'] == 1 and v['status'] == 'empty_control']
    require(controls and all(not v['reserved'] for v in controls), 'missing or reserved RX1 control')
    reference = None
    for _, series in assignments(groups, True):
        merged = sorted(series+controls, key=lambda v: v['start'])
        require(all(a['start'] < b['start'] for a,b in zip(merged,merged[1:])), 'overlapping controls')
        for folded in (False, True):
            data = ft.align(series, table, folded=folded)
            fits = ft.align(merged, table, folded=folded)
            require(len(data) == len(fits) == 1 and data[0]['policy'] == fits[0]['policy'],
                    'no consistent continuous assignment')
            slots = fits[0]['assignment']
            require([identity.slot(s) for s in slots if s['scan'] in {v['start'] for v in series}] ==
                    [identity.slot(s) for s in data[0]['assignment']], 'control changed data assignment')
            require(len({identity.slot(s) for s in slots}) == len(slots), 'non-unique event and role')
            proof = [(identity.slot(s), v['start'] if s['role']=='G' else None, v['length'])
                     for v, s in zip(merged,slots,strict=True)]
            require(reference in (None, proof), 'role, frequency or initial start differs')
            reference = proof
    first = [(e,start,mhz,n) for (e,role,mhz),start,n in reference if role=='G']
    require(first and all(table[e]['event']==e and 2402+table[e]['t_rf']==mhz
                          for e,_,mhz,_ in first), 'non-matching response bins')
    return dict(controls=len(controls), sample_loss='unknown', continuous_assumption=True,
                windows=[dict(following_window(iq,start,e,mhz,sync), first_length=n) for e,start,mhz,n in first])


def paired_intervals(population, channels, ident, table, *, following=False):
    """Independent AC2 supplement. No role selection from receiver status or local timing."""
    result = dict(strict_positions=population['installed_candidates'], positions=None, pairs=[],
                  conditional_slots=[], hardware_joins=0, mic_verified=None)
    try:
        items = interval.bound_groups(population, channels, ident, pair_count=2)
        groups = [views for _, views in items]
        require(all(a[-1]['start'] < b[0]['start'] for a,b in zip(groups, groups[1:])),
                'non-unique ADC position')
        require(table and table[0]['g_rf'], 'no event model')
        pairs = [dict(indices=index, starts=[v['start'] for v in views], bin_mhz=views[0]['centre_mhz'],
                      symbols=views[0]['frame_scans']//ft.SPS, full_words_equal=True)
                 for index, views in items if len(index) == 2]
        result.update(fit_groups(groups, table, ac2=True, independent=True), pairs=pairs)
        if following:
            try:
                result['following'] = following_slots(population, groups, channels[2], table, ident['sync'])
            except ValueError as exc:
                result['following'] = dict(unavailable=str(exc))
    except ValueError as exc:
        return dict(result, unavailable=str(exc))
    return result


def assignments(groups, independent):
    if not independent:
        for name, side in (('early', 0), ('late', -1)):
            yield name, [g[side] for g in groups]
        return
    variable = [i for i, g in enumerate(groups) if g[0]['start'] != g[-1]['start']]
    require(len(variable) == 2, 'need two distinct interval endpoints')
    for ends in product((0, 1), repeat=2):
        series = [g[0] for g in groups]
        for i, side in zip(variable, ends, strict=True):
            series[i] = groups[i][-1 if side else 0]
        yield ''.join(map(str, ends)), series


def fit_groups(groups, table, *, ac2, independent=False):
    models = {p: list(ft.locations(table, p)) for p in table[0]['g_rf']}
    bound = limit(groups, models)
    n = sum(g[0]['start'] <= bound['upper_scan_inclusive'] for g in groups)
    solutions, outcomes, endpoints = [], {}, []
    for name, series in assignments(groups, independent):
        prefix = series[:n]
        for mode, folded in (('direct', False), ('folded', True)):
            fits = ft.align(prefix, table, folded=folded)
            paths = list(gaps.solve(prefix, models, folded))
            if len(fits) == 1 and (not ac2 or n >= 2):
                fit = fits[0]['assignment']
                solutions.append((fit, gaps.choices_at(paths, n)))
                if not folded:
                    endpoints.append((prefix, fit))
            outcomes[name+'_'+mode] = dict(
                whole_fits=len(ft.align(series, table, folded=folded)),
                whole_gap_fit=(n == len(series) and bool(paths)) if ac2 else
                              next(gaps.solve(series, models, folded), None) is not None,
                prefix_policies=[f['policy'] for f in fits], prefix_gap_paths=len(paths),
                alias_events=sorted({s['event'] for f in fits for s, p in zip(f['assignment'], prefix, strict=True)
                                     if s['mhz'] != p['centre_mhz']}))
    rows = []
    if len(solutions) == len(outcomes):
        for i, group in enumerate(groups[:n]):
            options = {identity.slot(fit[i]) for fit, _ in solutions}
            if len(options) != 1:
                continue
            key, = options
            event, role, mhz = key
            # holdout already requires both direct and folded prediction at each endpoint.
            held = None if ac2 and n < 3 else all(
                identity.holdout(i, seq, table, models, fit[i]) is True for seq, fit in endpoints)
            choices = [paths[i] for _, paths in solutions]
            rows.append(dict(event=event, role=role, mhz=mhz, scans=[v['start'] for v in group],
                             bin_mhz=group[0]['centre_mhz'], length=group[0]['length'],
                             gap_event=all({s[0] for s in c} == {event} for c in choices),
                             gap_slot=all(c == [key] for c in choices), held_out=held))
    return dict(positions=len(groups), prefix_count=n, bound=bound, models=outcomes,
                outside_scans=[g[0]['start'] for g in groups[n:]], conditional_slots=rows)


def compare_first(slots, views, first, mapped):
    """Compare after fitting, without selecting a solution by local status or length."""
    if first is None:
        return None
    matches = [r for r in slots if r['event'] == first['event'] and r['role'] == 'G'
               and r['gap_slot'] and r['held_out']]
    if len(matches) != 1:
        return None
    candidate, = matches
    antenna = [v for v in views if interval.valid(v) and v['channel'] == 1
               and v['start'] in candidate['scans'] and v['centre_mhz'] == candidate['bin_mhz']]
    edges = [r for r in mapped['rx_edge']['rows'] if r['event'] == first['event']]
    stamps = [r for r in mapped['rx_stamps']['rows'] if r['event'] == first['event']]
    if len(antenna) != 1 or len(edges) != 1 or len(stamps) > 1:
        return None
    view, edge = antenna[0], edges[0]
    return dict(event=first['event'], channel=view['channel'], scan=view['start'], bin_mhz=view['centre_mhz'],
                rail_words=view['rail_words'], length=view['length'], t_length=first['length'],
                t_status=hex(edge['status']), t_signature=hex(first['signature']),
                t_timestamp_valid=stamps[0]['rx_timestamp_valid'] if stamps else None,
                low_control=view['header28'] & 0xffff,
                low_control_agrees=(view['header28'] & 0xffff) == edge['control'],
                length_agrees=view['length'] == first['length'], hardware_join=False, mic_verified=None)


def histogram(views):
    good = [v for v in views if interval.valid(v)]
    return dict(status=Counter(v['status'] for v in views), installed_lengths=Counter(v['length'] for v in good),
                b0_crc_passes=sum(v.get('crc24', {}).get('b0', False) for v in views))


def replay(workers, *, ac2=False, guard=False, rf_only=False, two_pairs=False):
    require(not (ac2 and guard), 'select one media archive')
    use_ac2 = ac2 or guard
    require(not rf_only or use_ac2, 'RF-only mode requires an AC2 archive')
    require(not two_pairs or rf_only, 'two pairs require the separate AC2 RF-only review')
    archive = Archive(ac2=ac2, guard=guard)
    plan = archive.row('plan.json')
    if guard:
        guard_plan(archive, plan)
    channels, instrument = receiver(archive, plan)
    report = dict(trial=archive.root.name, plan_sha256=archive.plan_sha, seal=archive.seal, instrument=instrument)
    scope = dict(hardware_joins=0, pcm_joins=0, mic_verified=None, performance_eligible=False)
    if channels is None:
        return dict(report, unavailable='ADC capture or restoration not confirmed',
                    primary=None, supplement=None, **scope)
    if rf_only:
        ident, mapped, startup, coverage = member(archive, plan, rf_only=True)
        report.update(rf_only=True,rxpd_coverage=coverage)
        valid = []
    else:
        ident, mapped, startup, valid = member(archive, plan)
    if guard:
        report['rx_guard'] = mapped['guard_coverage']
    table = ft.predict(mapped)
    views = ft.dual_scan(channels, ident, workers)
    main = cdc.summarize(views, table, startup)
    primary = dict(bins=ft.CENTRES, **histogram(views), strict_positions=main['installed_candidates'],
                   exact_dual=main['dual_same_scan'], direct_fits=len(main['direct_fits']),
                   folded_fits=len(main['modulo16_fits']))
    bounded = analyze(main, channels, ident, table, ac2=use_ac2)
    extra = ft.dual_scan(channels, ident, workers, edge_review=True)
    with_edges = edges.populations(views, extra)
    combined = analyze(with_edges, channels, ident, table, ac2=use_ac2)
    first = None if rf_only else compare_first(bounded['conditional_slots'], views, valid[0] if valid else None, mapped)
    supplement = dict(primary_intervals=bounded, edge_only=dict(bins=ft.EDGE_BINS, **histogram(extra)),
                      with_edges=combined, first_t_nonempty=first,
                      t_rx_signatures=None if rf_only else Counter(hex(r['signature']) for r in valid))
    if use_ac2:
        report.update(suite_both_ac2=True, g_readback_trial=stage.TRIAL.name, g_live_code_verified=True)
        if two_pairs:
            supplement['two_pairs'] = {
                name: paired_intervals(pop, channels, ident, table, following=name=='primary')
                for name, pop in (('primary', main), ('with_edges', with_edges))}
        supplement['same_bound'] = (None if not bounded['bound'] or not combined['bound']
                                    else bounded['bound'] == combined['bound'])
    else:
        require(bounded['bound'] == combined['bound'], 'edge bins changed support')
    return dict(report, crc_inputs=ident['crc_inputs'], sync=ident['sync'], events=len(table),
                relative_gate_us=main['relative_gate_us'], primary=primary, supplement=supplement, **scope)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workers', type=int, choices=range(1, 5), default=2)
    windows = cli.add_mutually_exclusive_group()
    windows.add_argument('--ac2', action='store_true', help='use only the separately sealed AC2 window')
    windows.add_argument('--guard', action='store_true', help='use only the separately sealed AC2 GUARD window')
    cli.add_argument('--rf-only',action='store_true',help='AC2 only: no descriptor or payload attribution')
    cli.add_argument('--two-pairs',action='store_true',help='AC2 RF-only: audit both intervals in all four combinations')
    args = cli.parse_args()
    print(json.dumps(replay(args.workers, ac2=args.ac2, guard=args.guard,
                           rf_only=args.rf_only, two_pairs=args.two_pairs),
                     indent=2, allow_nan=False))
