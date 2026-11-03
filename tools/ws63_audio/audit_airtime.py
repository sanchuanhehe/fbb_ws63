#!/usr/bin/env python3
"""Independently check host C PSK2 airtime records; no device operations."""
import argparse
from functools import lru_cache
from fractions import Fraction
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess

from provenance import repository_state

ROOT = Path(__file__).resolve().parents[2]
STANDARD_SHA256 = '2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7'
# V2.2 table20 and table24, transcribed after checking rendered PDF pages75/84.
KCB = {5: (640, 316, 156, 74, 36), 6: (768, 382, 189, 90, 45),
       7: (896, 446, 221, 106, 53)}
SEGMENTS = ((0, 0, 0), (0, 0, 1), (0, 0, 2), (0, 1, 1), (0, 1, 2),
            (0, 2, 1), (0, 2, 2), (1, 1, 1), (1, 1, 2), (1, 2, 1),
            (1, 2, 2), (2, 1, 1), (2, 1, 2), (2, 2, 1), (2, 2, 2))


@lru_cache(maxsize=None)
def segment(data_bits, numerator):
    rate = Fraction(numerator, 8)
    count = math.floor((data_bits - 904 * rate) / (1024 * rate)) if data_bits > 1920 * rate else 0
    remaining = data_bits - count * KCB[numerator][0]
    index = math.floor(Fraction(remaining - 1) / (128 * rate))
    if not 0 <= index < len(SEGMENTS):
        raise ValueError('published table20 does not define this index')
    blocks = (count, *SEGMENTS[index])
    rest = remaining - sum(blocks[i] * KCB[numerator][i] for i in (1, 2, 3))
    if rest <= 0:
        raise ValueError('nonpositive final block remainder')
    blocks += (math.ceil(Fraction(rest, KCB[numerator][4])),)
    coded = sum(blocks[i] * (1024 >> i) for i in range(5))
    return blocks, coded


def expected(row):
    length, crc, mcs, pilot, bandwidth = row[:5]
    numerator = mcs if mcs in (5, 6, 7) else mcs - 4
    blocks, coded = segment(8 * length + (24, 32)[crc], numerator)
    width = 2 if mcs < 9 else 3
    symbols = math.ceil(Fraction(coded, width))
    if pilot == 3:
        control, pilots = 1, 0
    else:
        span = (4, 8, 16)[pilot]
        complete, tail = divmod(symbols, span)
        control, pilots = 2, complete - (tail == 0)
    total = 64 + control + symbols + pilots
    time_us = 10 + Fraction(total, (1, 2, 4)[bandwidth])
    return (*blocks, coded, symbols, control, pilots, total, int(time_us * 4), math.ceil(time_us))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='new artifacts/ws63-audio directory')
    parser.add_argument('--host-build', required=True, type=Path, help='completed test_host output directory')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('.', '..'):
        parser.error('new directory name required')
    host = args.host_build.resolve()
    binary = host / 'build/test_psk2_airtime'
    host_result = json.loads((host / 'result.json').read_text())
    if not host_result.get('pass') or not binary.is_file():
        parser.error('successful retained host build with PSK2 test required')
    standards = list((ROOT.parent.parent / 'opensparklink/sparklink-standards/10_接入层').glob('T-XS-10002-2025_V2.2.0_*.pdf'))
    if len(standards) != 1 or hashlib.sha256(standards[0].read_bytes()).hexdigest() != STANDARD_SHA256:
        parser.error('unique pinned V2.2 standard required; recheck formulas/table references after changes')
    out = ROOT / 'artifacts/ws63-audio' / args.name
    out.mkdir(parents=True, exist_ok=False)
    command = [str(binary), '--dump']
    env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0')
    mismatches = []
    count = 0
    expected_inputs = ((length, crc, mcs, pilot, bandwidth)
                       for mcs in (5, 6, 7, 9, 10, 11) for crc in range(2)
                       for pilot in range(4) for bandwidth in range(3) for length in range(1, 2048))
    with (out / 'stderr.log').open('wb') as stderr, gzip.open(out / 'c-records.csv.gz', 'wt') as capture:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=stderr, text=True, env=env)
        try:
            for line in process.stdout:
                capture.write(line)
                row = tuple(map(int, line.rstrip().split(',')))
                count += 1
                identity = next(expected_inputs, None)
                if len(row) != 17 or row[:5] != identity or row[5:] != expected(row):
                    if len(mismatches) < 20:
                        mismatches.append({'line': count, 'actual': row, 'expected_identity': identity})
            code = process.wait()
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait()
    complete = count == 294768 and next(expected_inputs, None) is None
    sources = {}
    for name in ('result.json', 'source/core/audio_iob_airtime.c', 'source/core/audio_iob_airtime.h',
                 'source/tests/test_psk2_airtime.c'):
        path = host / name
        sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    result = {'scope': 'standard frame2 arithmetic only; no native ABI, scheduler admission or hardware pass',
              'repository': repository_state(), 'command': command, 'ASAN_OPTIONS': env['ASAN_OPTIONS'],
              'standard': {'path': str(standards[0]), 'sha256': STANDARD_SHA256,
                           'sections': ['6.3.3', '6.9.1.2/table20', '6.10.5/table22', '6.10.6/table24']},
              'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(), 'inputs': sources,
              'records': count, 'complete': complete, 'mismatches': mismatches, 'exit': code,
              'pass': code == 0 and complete and not mismatches, 'hardware_execution': False}
    (out / 'audit_airtime.py').write_bytes(Path(__file__).read_bytes())
    result['outputs'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in sorted(out.iterdir()) if p.is_file()}
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'pass': result['pass'], 'records': count, 'result': str(out / 'result.json')}, indent=2))
    raise SystemExit(0 if result['pass'] else 1)


if __name__ == '__main__':
    main()
