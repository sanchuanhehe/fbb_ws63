"""CDC1 sensitivity to missing ADC scans. No device access or payload export.

This is a secondary timing model for the two original interval endpoints.
Neither receiver decisions nor power, frequency error or expected content
participate in the fits. No timing hypothesis establishes hardware identity.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import coupler_ft1 as ft
import coupler_ft1_identity as identity
import coupler_ft1_interval as interval
from coupler_ft1 import require

SCANS_US = ft.RATE // 1_000_000
GATE = 125 * SCANS_US


def solve(series, slots, folded, gate=GATE):
    """One map policy, strictly ordered slots and a constraint on EVERY pair.

    A hole can shorten a scan interval, not lengthen it. If d is observed
    minus nominal start, require d[j] <= min(d[:j]) + gate at every step.
    """
    require(series and gate >= 0 and all(x['start'] < y['start'] for x, y in zip(series, series[1:])),
            'need distinct ordered scans')

    def walk(path, low):
        if len(path) == len(series):
            yield path
            return
        for entry in choices[len(path)]:
            if path and entry[0] <= path[-1][0]:
                continue
            residual = series[len(path)]['start'] - entry[0]
            if residual <= low + gate:
                yield from walk(path + (entry,), min(low, residual))

    for policy, model in slots.items():
        choices = [[(s['nominal_us'] * SCANS_US, *identity.slot(s))
                    for s in model if identity.matches(p, s, folded)] for p in series]
        yield from ((policy, seq) for seq in walk((), float('inf')))


def minimum_hole(series, path, gate=GATE):
    """Additional assumption: after reinsertion absolute pair residuals fit the gate.

    Raising each residual to at least max(d)-gate with nondecreasing cumulative
    corrections achieves the lower bound when the original one-sided test holds.
    """
    d = [r['start'] - s[0] for r, s in zip(series, path, strict=True)]
    peak = max(d)
    inserted = 0
    for i, value in enumerate(d):
        inserted = max(inserted, peak - gate - value)
        require((i or not inserted) and value + inserted <= peak, 'not a feasible path')
    return inserted


def interval_witness(starts, events, roles):
    """Necessary scan deficits for a fixed route, including uncertain starts.

    Use the widest possible observed interval. Subtract the pair gate once,
    even across multiple hops. Overlapping lower bounds cannot be added.
    """
    require(len(starts)==len(events)==len(roles)>=2, 'incomplete slot interval')
    stamps=[ft.nominal_us(e,r)*SCANS_US for e,r in zip(events,roles,strict=True)]
    for i,s in enumerate(starts):
        require(s and all(type(t) is int and t>=0 for t in s), 'missing ADC origin')
        if i:
            require(max(starts[i-1])<min(s) and stamps[i-1]<stamps[i], 'crossed FT1 interval')
    def pair(i,j):
        nominal=stamps[j]-stamps[i]
        observed=max(starts[j])-min(starts[i])
        require(min(starts[j])-max(starts[i])<=nominal+GATE, 'impossible inter-slot separation')
        return dict(left=i,right=j,nominal=nominal,observed_max=observed,
                    required_at_least=max(0,nominal-observed-GATE))
    pairs=[pair(i,j) for i in range(len(starts)-1) for j in range(i+1,len(starts))]
    return dict(endpoints=pair(0,len(starts)-1),hops=[p for p in pairs if p['right']==1+p['left']],
                strongest=max(pairs,key=lambda p:p['required_at_least']))


def choices_at(paths, count):
    return [sorted({p[i][1:] for _, p in paths}) for i in range(count)]


def project_routes(series, slots, extra, folded, paths):
    """Preserve joint data slots and every control extension's lower bound.

    The marginal choices at two positions need not be mutually feasible.
    Fit all constraints before dropping control slots, never endpoint records.
    """
    starts = {v['start'] for v in series}
    expanded = sorted(series + extra, key=lambda s: s['start'])
    complete = list(solve(expanded, slots, folded))
    joint = {}
    for policy, path in complete:
        data = tuple(s for s, r in zip(path, expanded, strict=True) if r['start'] in starts)
        require((policy, data) in paths, 'a control header cannot repair a data contradiction')
        counts = joint.setdefault((policy, data), Counter())
        counts[minimum_hole(expanded, path)] += 1
    answers = choices_at(complete, len(expanded))
    summary = dict(scans=sorted(v['start'] for v in extra), data_routes=len(joint),
                   candidates=[q for v, q in zip(expanded, answers) if v['start'] not in starts],
                   supported=choices_at(joint, len(series)),
                   min_insertions=sorted({n for counts in joint.values() for n in counts}))
    return summary, joint


def characterize(series, slots, controls, folded):
    paths = set(solve(series, slots, folded))
    require(paths, 'unsupported timing model')

    def cross(extra):
        summary, _ = project_routes(series, slots, extra, folded, paths)
        return summary

    # Keep the two views separate, including the repeated empty headers.
    independent = [dict(cross([v]), channel=v['channel'], status=v['status']) for v in controls]
    empty = [v for v in controls if v['status'] == 'empty_control']
    checks = {f'rx{n}': cross([v for v in empty if v['channel'] == n]) for n in (1, 2)}
    # Sensitivity only. Discard all possible empty/empty pairs, then
    # separately retain just the two bounding controls around the early loads.
    isolated = [v for v in empty if v['channel'] == 1 and not any(
        u['channel'] == 1 and u is not v and abs(u['start']-v['start']) < 10000 * SCANS_US
        and u['seed'] == v['seed'] and u['centre_mhz'] == v['centre_mhz'] for u in empty)]
    if isolated:
        checks['isolated_rx1'] = cross(isolated)
        if len(isolated) > 1:
            checks['outer_rx1'] = cross([isolated[0], isolated[-1]])
    profiles = sorted((k, ''.join(s[2] for s in p), minimum_hole(series, p)) for k, p in paths)
    return dict(by_policy=Counter(k for k, p in paths), slots=len({p for k, p in paths}),
                supported=choices_at(paths, len(series)), policy_roles_min_insertions=profiles,
                controls=independent, **checks)


def frequency_check(groups, rows, constrained):
    """Describe RX1 preamble measurements *after* fitting. No direction test.

    Use both extremes of the per-packet frequency error among the fixed
    model slots. A noisy or ambiguous view stays visible and cannot resolve
    the late tail, change framing, or reject a schedule alternative.
    """
    values = []
    for g, supported in zip(groups, constrained, strict=True):
        points = [rows[v['observation']] for v in g['views'] if v['channel'] == 1]
        require(len(points) == 1 and interval.valid(points[0]), 'missing unique RX1 frequency reference')
        v = points[0]
        values.append(dict(scan=v['start'], cfo_khz=v['cfo_khz'], rail_words=v['rail_words'],
                           supported=supported, role=supported[0][1] if len(supported) == 1 else None))
    bands = {}
    for role in ('G', 'T'):
        offsets = [p['cfo_khz'] for p in values if p['role'] == role]
        if offsets:
            bands[role] = dict(count=len(offsets), minimum=min(offsets), maximum=max(offsets))
    return dict(rx1=values, ranges_khz=bands, used_to_select=False)


def analyze(report, primary, table):
    require(report['gate_us'] * SCANS_US == GATE and report['adc_hz'] == ft.RATE, 'different ADC grid')
    slots = {k: list(ft.locations(table, k)) for k in table[0]['g_rf']}
    groups, rows = report['groups'], primary['observations']
    controls = sorted((p for p in rows if p['status'] in ('empty_control', 'bad_data')),
                      key=lambda p: (p['start'], p['channel']))
    data = [p for p in primary['packets'] if interval.valid(p)]
    require([n for g in groups for n in g['source_packets']] ==
            [n for n, p in enumerate(primary['packets']) if interval.valid(p)], 'unbound interval rows')
    require(len(groups) == 15 and len(data) == 16 and len(table) == 117, 'CDC1 scope changed')
    results = []
    for side in (0, -1):
        series = [primary['packets'][g['source_packets'][side]] for g in groups]
        for folded in (False, True):
            result = characterize(series, slots, controls, folded)
            require(not results or result == results[0], 'sensitivity to sampling phase or frequency alias')
            results.append(result)
    detail = results[0]
    cfo = frequency_check(groups, rows, detail['rx1']['supported'])
    return dict(trial=report['trial'], seal=report['seal'], iq_sha256=report['iq_sha256'],
                air_sha256=report['air_sha256'], gate_scans=GATE, sample_loss=report['sample_loss'],
                both_phases_direct_and_folded_agree=True, model=detail, cross_check=cfo,
                bad_control_scans=[p['start'] for p in rows if p['status'] == 'bad_control'],
                unique_hardware_pairs=0, independent_mic=None, verified_directions=0,
                scope='Timing sensitivity only. No ADC loss bound, endpoint identity or calibrated delay.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('air', type=Path)
    parser.add_argument('--diagnose-agc', action='store_true', help='recheck the original CDC1 AGC diagnosis')
    args = parser.parse_args()
    inputs = interval.replay(args.trial.absolute(), args.air, diagnose_agc=args.diagnose_agc)
    print(json.dumps(analyze(*inputs), sort_keys=True, indent=2, allow_nan=False))
