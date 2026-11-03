#!/usr/bin/env python3
"""Inspect raw DSLogic LA_CROSS_DATA, not an automatic GPIO identity verdict."""
import argparse
import json
from pathlib import Path
import re
import numpy as np


def inspect(path, channels=32, rate=1_000_000):
    size = path.stat().st_size
    if not size or size % (channels * 8):
        raise ValueError('empty/truncated cross-channel data')
    raw = np.memmap(path, dtype='u1', mode='r').reshape(-1, channels, 8)
    result = {'raw_bytes': size, 'sample_rate': rate,
              'samples': size * 8 // channels, 'gpio_mapping_verified': False, 'channels': []}
    for channel in range(channels):
        bits = np.unpackbits(raw[:, channel, :].reshape(-1), bitorder='little')
        edges = np.flatnonzero(bits[1:] != bits[:-1]) + 1
        result['channels'].append({'channel': channel, 'initial': int(bits[0]),
                                   'high_samples': int(bits.sum()), 'edge_count': len(edges),
                                   'first_edge_samples': edges[:64].tolist()})
    return result


def gpio08_mapping(capture, metadata, dut_log, capture_log):
    """One isolated three-pulse trial; not PCM event identity or latency."""
    serial = metadata.get('serial')
    channel = {'23121305': 24, '23121301': 25}.get(serial)
    rows = capture.get('channels', [])
    starts = re.findall(r'^event=103 monotonic_us=(\d+)$', capture_log, re.M)
    ends = re.findall(r'^event=102 monotonic_us=(\d+)$', capture_log, re.M)
    checks = {
        'selected_operation': channel is not None and metadata.get('operation') == 'gpio'
            and metadata.get('pins') == 'gpio08',
        'processes_succeeded': metadata.get('dut_rc') == metadata.get('capture_rc') == 0,
        'capture_complete': capture.get('sample_rate') == 1_000_000
            and capture.get('samples', 0) >= 20_000_000 and len(rows) == 32
            and re.findall(r'^bytes=(\d+) ended=1 failed=0$', capture_log, re.M)
                == [str(capture.get('raw_bytes'))],
        'rate_and_layout_readback': capture_log.count('read_config=30000 value=uint64 1000000\n') == 1
            and capture_log.count('read_config=30008 value=false\n') == 1,
        'only_gpio08_driven': re.findall(r'^GPIO_BEGIN pin=(\d+) ', dut_log, re.M) == ['8']
            and len(re.findall(r'^GPIO_HIGH pin=8 ', dut_log, re.M)) == 3
            and len(re.findall(r'^GPIO_LOW pin=8 ', dut_log, re.M)) == 3,
        'input_restored': re.findall(r'^GPIO_END pin=8 restored_direction=(0x[0-9a-f]+)$', dut_log, re.M)
            == re.findall(r'^GPIO_BEGIN pin=8 direction=(0x[0-9a-f]+) ', dut_log, re.M)
            and len(re.findall(r'^GPIO_END pin=', dut_log, re.M)) == 1,
        'capture_encloses_dut': False, 'pulse_signature': False, 'other_board_quiet': False,
    }
    if len(starts) == len(ends) == 1:
        lo, hi = metadata.get('dut_start_monotonic'), metadata.get('dut_end_monotonic')
        checks['capture_encloses_dut'] = (isinstance(lo, (int, float)) and isinstance(hi, (int, float))
            and int(starts[0]) <= lo*1_000_000 < hi*1_000_000 <= int(ends[0]))
    widths, gaps = [], []
    if channel is not None and len(rows) == 32 and [r.get('channel') for r in rows] == list(range(32)):
        chosen = rows[channel]; edges = chosen.get('first_edge_samples', [])
        if chosen.get('initial') == 0 and chosen.get('edge_count') == len(edges) == 6:
            widths = [edges[i+1]-edges[i] for i in (0, 2, 4)]
            gaps = [edges[i+1]-edges[i] for i in (1, 3)]
            checks['pulse_signature'] = (0 < edges[0] < edges[-1] < capture['samples']
                and all(80_000 <= w <= 160_000 for w in widths)
                and all(50_000 <= g <= 120_000 for g in gaps)
                and chosen.get('high_samples') == sum(widths))
        checks['other_board_quiet'] = rows[49-channel].get('edge_count') == 0
    return {'scope': 'GPIO08 three-pulse board/channel identity only; NOT PCM latency or analog voltage measurement',
            'serial': serial, 'channel': channel, 'checks': checks, 'high_us': widths, 'low_gaps_us': gaps,
            'gpio_mapping_verified': all(checks.values()), 'full_acceptance': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw', type=Path)
    p.add_argument('--gpio08-run', type=Path, help='verify an isolated run.py --pins gpio08 trial using its logs')
    a = p.parse_args()
    result = inspect(a.raw)
    if a.gpio08_run:
        run = a.gpio08_run.resolve()
        if a.raw.resolve() != run/'capture.raw':
            p.error('raw must be the selected run capture.raw')
        result['mapping'] = gpio08_mapping(result, json.loads((run/'run.json').read_text()),
            (run/'dut.log').read_text(), (run/'capture.log').read_text())
        result['gpio_mapping_verified'] = result['mapping']['gpio_mapping_verified']
    print(json.dumps(result, indent=2))
    if a.gpio08_run and not result['gpio_mapping_verified']:
        raise SystemExit(1)
