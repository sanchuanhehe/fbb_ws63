#!/usr/bin/env python3
"""Offline resource deltas; finishing a campaign is not resource acceptance."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
METRICS = ('txpd', 'buffers', 'seds', 'events', 'heap_used', 'heap_free', 'heap_nodes')


def analyze(record):
    snapshots = record.get('snapshots', [])
    result = {'scope': 'idle observations around ordinary SLE; not PCM/IOB or endurance acceptance',
              'campaign_completed': record.get('completed', False), 'transitions': [],
              'boards': {}, 'post_first_round_stable': False,
              'counter_semantics': 'seds/events count allocated objects, not scheduled/running events'}
    for previous, current in zip(snapshots, snapshots[1:]):
        delta = {sn: {k: current['boards'][sn][k] - before[k] for k in METRICS}
                 for sn, before in previous['boards'].items()}
        result['transitions'].append({'from': previous['stage'], 'to': current['stage'], 'delta': delta})
    if record.get('mode') == 'release-announcement':
        result['release_observed'] = False
        if len(snapshots) < 2 or snapshots[-1]['stage'] != 'final-idle-10s': return result
        before, after = snapshots[0]['boards'], snapshots[-1]['boards']
        for sn, first in before.items():
            last = after[sn]
            result['boards'][sn] = {'before': first, 'after': last,
                'delta': {k: last[k] - first[k] for k in METRICS},
                'release_observed': first['seds'] > 0 and first['events'] > 0 and
                    last['seds'] == 0 and last['events'] == 0 and last['connected'] == 0 and
                    last['heap_status'] == 0 and last['rx_used'] == 0 and
                    last['txpd'] > first['txpd'] and last['buffers'] == first['buffers'] and
                    last['heap_used'] < first['heap_used']}
        result['release_observed'] = bool(record.get('completed') and len(result['boards']) == 2 and
            all(b['release_observed'] for b in result['boards'].values()))
        result['boundary'] = 'Observed announcement resource reclamation only; neither cold-baseline restoration nor leak freedom.'
        return result
    settled = [s for s in snapshots if re.fullmatch(r'acb-\d+-settled', s['stage'])]
    if not settled: return result
    final = [s for s in snapshots if s['stage'] == 'final-idle-10s']
    compared = settled + final
    for sn, first in settled[0]['boards'].items():
        changes = [{k: s['boards'][sn][k] - first[k] for k in METRICS} for s in compared[1:]]
        ready = all(s['boards'][sn]['connected'] == 0 and s['boards'][sn]['heap_status'] == 0 and
                    s['boards'][sn]['rx_used'] == 0 for s in compared)
        result['boards'][sn] = {'first_settled': first, 'later_deltas': changes,
                                'stable': bool(changes) and ready and all(not any(d.values()) for d in changes)}
    expected_stages = [f'acb-{i}-settled' for i in range(record.get('requested_rounds', 0))]
    result['post_first_round_stable'] = bool(record.get('completed') and len(result['boards']) == 2 and len(final) == 1 and
        [s['stage'] for s in settled] == expected_stages and
        all(b['stable'] for b in result['boards'].values()))
    result['boundary'] = 'First ACB round is the comparison baseline; initial/discovery deltas remain above. Stable samples do not prove allocation ownership.'
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('name'); a = p.parse_args()
    if Path(a.name).name != a.name or a.name in ('.', '..'): p.error('one evidence directory name required')
    out = ROOT / 'artifacts/ws63-audio' / a.name
    result = analyze(json.loads((out / 'result.json').read_text()))
    (out / 'resource-observations.json').write_text(json.dumps(result, indent=2) + '\n')
    (out / 'resource-analyzer.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result.get('release_observed', result['post_first_round_stable']) else 1)
