#!/usr/bin/env python3
"""Offline FT1 replay of the sealed media-stages window. Public observations only."""
import argparse
from collections import Counter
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
G, T, ADC = 'observed-3372/', 'observe/', 'passive-transition/'


class Archive:
    """Check only inputs selected by this tool, never open paths supplied by metadata."""
    def __init__(self):
        self.root = stage.TRIAL
        path = self.root/'SHA256SUMS'
        require(path.resolve() == path and ft.sha(path) == SEAL, 'unsealed media input')
        self.index = {}
        for line in path.read_text().splitlines():
            digest, name = line.split('  ', 1)
            name = name.removeprefix('./')
            require(cdc.HASH.fullmatch(digest) and name not in self.index, 'invalid or duplicate path')
            self.index[name] = digest
        require(self.index.get('plan.json') == PLAN, 'different media plan')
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


def member(archive, plan):
    """Use the actual media-stages observer, then the shared protected OPEN/START binding."""
    root = archive.root
    base = stage.plan(root)
    fields(plan, g_entry_sha256=base['g_entry_sha256'], tcl_sha256=base['tcl_sha256'])
    archive.file('flash3372/after.bin', stage.FULL)
    archive.file('readback309/application.bin', stage.T_FULL)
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
           t_flash_sha256=stage.T_FULL, signed=stage.SIGNED, t_signed_sha256=stage.T_SIGN)
    raw = active_uart(uart, archive.row(T+'result.json'), witness['marker'])
    cuts = stage.t.label_status_boundaries(uart, offset)
    labels = archive.row(T+'label-status-boundaries.json')
    require(cuts == {k: v['uart_offset'] for k, v in labels.items()} and
            witness['marker']['uart_offset'] < cuts['connected'] < cuts['configured'] < cuts['disconnected'],
            'wrong T receipt boundary')

    def fetch(tag):
        return archive.file(G+tag+'.bin', g[tag+'_sha256']).read_bytes()

    ident, mapped, startup = cdc.bind_member(raw, plan, fetch)
    t = ident['t']
    owner = (t['parent'], t['child'], int(ft.one(raw, 'QUERY_VENDOR_RADIO')['acb']), t['handle'])
    points, packets = stage.t_stages(raw, owner)
    first, = (p for p in points['points'] if p['stage'] == 'first_rx')
    rx = packets['rx']
    cdc.rx_edge.reuse(mapped['rx_edge']['rows'], first, rx['rows'])
    valid, missing = ccm_evidence.bind_rx(rx['rows'], mapped['event_track'])
    require(valid and not missing and len(valid) == rx['valid'] and valid[0]['ordinal'] == 1
            and valid[0]['event'] == first['event'], 'partial or foreign T RXPD history')
    return ident, mapped, startup, valid


def receiver(archive, plan):
    """Verify the sealed local ADC and restoration. No SSH log or online access."""
    iq.check_auxiliary(plan, required=True)
    result, meta, trigger = (archive.row(ADC+x+'.json') for x in ('result', 'receiver', 'trigger'))
    fields(result, boot=iq.BOOT, serial=iq.DEVICE, plan_sha256=PLAN, complete=True,
           restored=True, trigger=trigger, delay_ns=iq.DELAY_NS)
    fields(archive.row(ADC+'armed.json'), boot=iq.BOOT, serial=iq.DEVICE, plan_sha256=PLAN,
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


def analyze(population, channels, ident, table):
    """Retain both original phases, the whole-window failures and every out-of-bound position."""
    groups = [views for _, views in interval.bound_groups(population, channels, ident)]
    models = {p: list(ft.locations(table, p)) for p in table[0]['g_rf']}
    bound = limit(groups, models)
    n = sum(g[0]['start'] <= bound['upper_scan_inclusive'] for g in groups)
    solutions, outcomes, endpoints = [], {}, []
    for name, side in (('early', 0), ('late', -1)):
        series = [g[side] for g in groups]
        prefix = series[:n]
        for mode, folded in (('direct', False), ('folded', True)):
            fits = ft.align(prefix, table, folded=folded)
            paths = list(gaps.solve(prefix, models, folded))
            if len(fits) == 1:
                fit = fits[0]['assignment']
                solutions.append((fit, gaps.choices_at(paths, n)))
                if not folded:
                    endpoints.append((prefix, fit))
            outcomes[name+'_'+mode] = dict(
                whole_fits=len(ft.align(series, table, folded=folded)),
                whole_gap_fit=next(gaps.solve(series, models, folded), None) is not None,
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
            held = all(identity.holdout(i, seq, table, models, fit[i]) is True
                       for seq, fit in endpoints)
            choices = [paths[i] for _, paths in solutions]
            rows.append(dict(event=event, role=role, mhz=mhz, scans=[v['start'] for v in group],
                             bin_mhz=group[0]['centre_mhz'], length=group[0]['length'],
                             gap_event=all({s[0] for s in c} == {event} for c in choices),
                             gap_slot=all(c == [key] for c in choices), held_out=held))
    return dict(positions=len(groups), prefix_count=n, bound=bound, models=outcomes,
                outside_scans=[g[0]['start'] for g in groups[n:]], conditional_slots=rows)


def compare_first(slots, views, first, mapped):
    """Compare after fitting, without selecting a solution by local status or length."""
    matches = [r for r in slots if r['event'] == first['event'] and r['role'] == 'G'
               and r['gap_slot'] and r['held_out']]
    if len(matches) != 1:
        return None
    candidate, = matches
    view, = (v for v in views if interval.valid(v) and v['channel'] == 1
             and v['start'] in candidate['scans'] and v['centre_mhz'] == candidate['bin_mhz'])
    edge, = (r for r in mapped['rx_edge']['rows'] if r['event'] == first['event'])
    stamp, = (r for r in mapped['rx_stamps']['rows'] if r['event'] == first['event'])
    return dict(event=first['event'], channel=view['channel'], scan=view['start'], bin_mhz=view['centre_mhz'],
                rail_words=view['rail_words'], length=view['length'], t_length=first['length'],
                t_status=hex(edge['status']), t_signature=hex(first['signature']),
                t_timestamp_valid=stamp['rx_timestamp_valid'], low_control=view['header28'] & 0xffff,
                low_control_agrees=(view['header28'] & 0xffff) == edge['control'],
                length_agrees=view['length'] == first['length'], hardware_join=False, mic_verified=None)


def histogram(views):
    good = [v for v in views if interval.valid(v)]
    return dict(status=Counter(v['status'] for v in views), installed_lengths=Counter(v['length'] for v in good),
                b0_crc_passes=sum(v.get('crc24', {}).get('b0', False) for v in views))


def replay(workers):
    archive = Archive()
    plan = archive.row('plan.json')
    ident, mapped, startup, valid = member(archive, plan)
    channels, instrument = receiver(archive, plan)
    table = ft.predict(mapped)
    views = ft.dual_scan(channels, ident, workers)
    main = cdc.summarize(views, table, startup)
    primary = dict(bins=ft.CENTRES, **histogram(views), strict_positions=main['installed_candidates'],
                   exact_dual=main['dual_same_scan'], direct_fits=len(main['direct_fits']),
                   folded_fits=len(main['modulo16_fits']))
    bounded = analyze(main, channels, ident, table)
    extra = ft.dual_scan(channels, ident, workers, edge_review=True)
    combined = analyze(edges.populations(views, extra), channels, ident, table)
    require(bounded['bound'] == combined['bound'], 'edge bins changed support')
    first = compare_first(bounded['conditional_slots'], views, valid[0], mapped)
    return dict(trial=stage.TRIAL.name, plan_sha256=PLAN, seal=SEAL, instrument=instrument,
                crc_inputs=ident['crc_inputs'], sync=ident['sync'], events=len(table),
                relative_gate_us=main['relative_gate_us'], primary=primary,
                supplement=dict(primary_intervals=bounded, edge_only=dict(bins=ft.EDGE_BINS, **histogram(extra)),
                                with_edges=combined, first_t_nonempty=first,
                                t_rx_signatures=Counter(hex(r['signature']) for r in valid)),
                hardware_joins=0, pcm_joins=0, mic_verified=None, performance_eligible=False)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workers', type=int, choices=range(1, 5), default=2)
    print(json.dumps(replay(cli.parse_args().workers), indent=2, allow_nan=False))
