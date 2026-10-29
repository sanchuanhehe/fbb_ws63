#!/usr/bin/env python3
"""Integration checks for the real pinned reference and fail-closed corruptions."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import tempfile

from audit_hi3322_reference import (DEFAULT_REFERENCE, DEFAULT_SDK, DEFAULT_TOOLS,
                                    ROOT, audit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='Fresh artifact directory name')
    parser.add_argument('--configuration', action='store_true', help='Test the two-object incremental review')
    args = parser.parse_args()
    if args.name in ('.', '..') or Path(args.name).name != args.name:
        parser.error('name must be one new directory name')
    output = ROOT / 'artifacts/ws63-audio' / args.name
    output.mkdir(parents=True, exist_ok=False)
    checks = []

    def check(case, reference, expected_error=None):
        target = output / case
        with (output / (case + '.log')).open('w') as log, redirect_stdout(log):
            rc = audit(reference, DEFAULT_SDK, DEFAULT_TOOLS, target, args.configuration)
        result = json.loads((target / 'result.json').read_text())
        if expected_error:
            ok = (rc == 1 and not result['passed'] and
                  any(expected_error in error for error in result['errors']))
        else:
            ok = rc == 0 and result['passed'] and result['verified_objects'] == (2 if args.configuration else 182)
        checks.append({'case': case, 'passed': ok, 'returncode': rc,
                       'expected_error': expected_error, 'result': str(target / 'result.json')})

    check('matching', DEFAULT_REFERENCE)
    for case in ('manifest-hash', 'object-bytes'):
        with tempfile.TemporaryDirectory(prefix='ws63-hi3322-negative-') as tmp:
            reference = Path(tmp)
            manifest = json.loads((DEFAULT_REFERENCE / 'manifest.json').read_text())
            if case == 'manifest-hash':
                manifest['libbth_saf.a']['sha256'] = '0' * 64
            else:
                objects = reference / 'libbth_saf/objects'
                objects.mkdir(parents=True)
                sources=sorted((DEFAULT_REFERENCE / 'libbth_saf/objects').iterdir())
                if args.configuration:
                    sources=[src for src in sources if src.name in ('saf_asm_commom.c.obj','saf_asm_server.c.obj')]
                for index, src in enumerate(sources):
                    dst = objects / src.name
                    if index == 0:
                        dst.write_bytes(src.read_bytes() + b'bad')
                    else:
                        dst.symlink_to(src)
            (reference / 'manifest.json').write_text(json.dumps(manifest))
            check(case, reference, 'SHA-256/version mismatch' if case == 'manifest-hash'
                  else 'retained object differs from archive')
    report = {'passed': all(item['passed'] for item in checks), 'checks': checks,
              'scope': 'static integration checks; no hardware access'}
    (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
