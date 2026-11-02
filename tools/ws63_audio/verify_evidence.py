#!/usr/bin/env python3
"""Read-only SHA-256 verification of existing WS63 evidence, not acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def verify(path, mode, root=ROOT):
    """Index paths are repository-relative/absolute; build paths stay in build."""
    if mode not in ('index', 'build'):
        raise ValueError('mode must be index or build')
    path = Path(path).resolve()
    root = Path(root).resolve()
    base = path.parent if mode == 'build' else root
    raw = path.read_bytes()
    data = json.loads(raw, object_pairs_hook=unique_object)
    records = data.get('files') if isinstance(data, dict) else None
    if not isinstance(records, dict) or not records:
        raise ValueError('nonempty files object required')
    failures = []
    matched = 0
    for name, record in records.items():
        expected = (record.get('sha256') if isinstance(record, dict) else None) if mode == 'build' else record
        if not isinstance(name, str) or not name or not isinstance(expected, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', expected):
            failures.append({'path': name, 'error': 'invalid path or SHA-256 record'})
            continue
        target = (base / name).resolve()
        if mode == 'build' and (Path(name).is_absolute() or not target.is_relative_to(base)):
            failures.append({'path': name, 'error': 'build entry escapes manifest directory'})
            continue
        try:
            actual = digest(target)
        except OSError as error:
            failures.append({'path': name, 'error': str(error)})
            continue
        if actual != expected.lower():
            failures.append({'path': name, 'expected': expected, 'actual': actual})
        else:
            matched += 1
    return {'scope': 'listed file integrity only; not provenance authenticity, hardware acceptance or complete evidence coverage',
            'mode': mode, 'input': str(path), 'input_sha256': hashlib.sha256(raw).hexdigest(),
            'root': str(base), 'listed': len(records), 'matched': matched,
            'failures': failures, 'pass': not failures, 'full_acceptance': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('index', 'build'))
    parser.add_argument('input', type=Path)
    parser.add_argument('--root', type=Path, default=ROOT,
                        help='repository root for relative index entries; build entries use manifest parent')
    args = parser.parse_args()
    try:
        result = verify(args.input, args.mode, args.root)
    except (OSError, ValueError) as error:
        result = {'pass': False, 'full_acceptance': False, 'error': str(error)}
    print(json.dumps(result, indent=2))
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
