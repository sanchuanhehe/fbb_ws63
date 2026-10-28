#!/usr/bin/env python3
"""Audit diagnostic native RX callbacks; never accept payload snapshots as RX."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/iso_probe'))
from analyze_iob_app import analyze as analyze_application


def native_checks(raw, application, generation):
    matches = re.findall(
        rb'\[NATIVE\] RX detach=(-?\d+) queued=(\d+) delivered=(\d+) overflow=(\d+) '
        rb'invalid=(\d+) released=(\d+) quarantined=(\d+) used=(\d+) high=(\d+)', raw)
    counters = dict(zip(('detach', 'queued', 'delivered', 'overflow', 'invalid',
                         'released', 'quarantined', 'used', 'high'), map(int, matches[-1]))) if matches else {}
    frames = application.get('frames', [])
    checks = {
        'native_attach': len(re.findall(rb'\[NATIVE\] RX attach=0 id=\d+', raw)) == 1,
        'native_detach': len(matches) == 1 and counters.get('detach') == 0,
        'native_empty': counters.get('used') == 0,
        'native_cumulative_accounting': bool(counters) and
            counters['queued'] == counters['delivered'] == counters['released'] and
            counters['delivered'] >= len(frames),
        'native_no_errors_or_overflow': bool(counters) and all(
            counters[k] == 0 for k in ('invalid', 'overflow', 'quarantined')),
        'task_callbacks_valid_generation': bool(frames) and all(
            f['valid'] and f['generation'] == generation for f in frames),
        'native_bounded_pool': 0 < counters.get('high', 0) <= 12,
        'native_resources_restored': application.get('lifecycle', False),
        'no_snapshot_acceptance': application.get('diagnostics_disabled', False) and
                                  application.get('diagnostic_payloads_absent', False),
    }
    config = re.search(rb'APP_CONFIG packets=(\d+) delay_ms=(\d+) mode=(\d+)', raw)
    tx = [(int(seq), int(clock)) for seq, clock in re.findall(
        rb'IOB_STREAM_TX sequence=(\d+) queued=1 clock=(\d+)', raw)]
    # Native dts clock is 125us/tick. Compare times only within this sender;
    # this is neither a remote clock subtraction nor a one-way latency claim.
    span_us = ((tx[-1][1] - tx[0][1]) & 0x3fffffff) * 125 if len(tx) > 1 else 0
    pacing = {'configured_packets': int(config[1]) if config else None,
              'configured_delay_ms': int(config[2]) if config else None,
              'observed_tx_sequence_range': [tx[0][0], tx[-1][0]] if tx else [],
              'local_tx_span_us': span_us,
              'observed_submit_hz': (len(tx) - 1) * 1e6 / span_us if span_us else None,
              'one_way_latency': 'not measured; remote clocks not subtracted'}
    return {'checks': checks, 'cumulative_native_counters': counters, 'pacing': pacing,
            'received': len(application.get('received', [])),
            'missing': application.get('missing', []),
            'duplicates': application.get('duplicates'), 'reorder': application.get('reorder'),
            'invalid': application.get('invalid'), 'callback_ownership_pass': all(checks.values())}


def analyze(name):
    if Path(name).name != name or name in ('.', '..'):
        raise ValueError('one evidence directory name required')
    out = ROOT / 'artifacts/ws63-iso' / name
    app_pass = analyze_application(name)
    app = json.loads((out / 'application-observations.json').read_text())
    run = json.loads((out / 'result.json').read_text())
    boards = {}
    for serial, application in app['boards'].items():
        boards[serial] = native_checks((out / f'{serial}.candidate.txt').read_bytes(),
                                       application, run['master_anchor'])
    result = {'scope': 'diagnostic 16B task callbacks only; not normal ISO or PCM acceptance',
              'counter_scope': 'native counters cumulative since boot; no per-run delta inferred',
              'normal_negotiation': False, 'peer_llcp_termination_tested': False,
              'boards': boards, 'full_sequence_pass': app_pass,
              'pass': len(boards) == 2 and app_pass and all(b['callback_ownership_pass'] for b in boards.values())}
    (out / 'native-rx-observations.json').write_text(json.dumps(result, indent=2) + '\n')
    (out / 'native-rx-analyzer.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(result, indent=2))
    return result['pass']


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('name'); a = p.parse_args()
    raise SystemExit(0 if analyze(a.name) else 1)
