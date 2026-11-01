#!/usr/bin/env python3
"""Integration checks for the real pinned reference and fail-closed corruptions."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import tempfile

from audit_hi3322_reference import (DEFAULT_REFERENCE, DEFAULT_SDK, DEFAULT_TOOLS,
                                    ROOT, audit, check_record, lifecycle, controller_tx, CONTROLLER_REFERENCE)


def lifecycle_tests(output):
    checks = []
    for case in ('matching', 'manifest-hash', 'missing-archive'):
        with tempfile.TemporaryDirectory(prefix='ws63-hi3322-lifecycle-') as tmp:
            reference = Path(tmp)
            manifest = json.loads((DEFAULT_REFERENCE / 'manifest.json').read_text())
            if case == 'manifest-hash':
                manifest['libbth_gle.a']['sha256'] = '0' * 64
            elif case == 'missing-archive':
                manifest['libbth_gle.a']['source'] = str(reference / 'absent.a')
            (reference / 'manifest.json').write_text(json.dumps(manifest))
            with (output / (case + '.log')).open('w') as log, redirect_stdout(log):
                rc = lifecycle(reference, DEFAULT_TOOLS, output / case)
            result = json.loads((output / case / 'result.json').read_text())
            ok = (rc == 0 and result['passed'] and len(result['outputs']) == 44) if case == 'matching' else (
                rc == 1 and not result['passed'] and not result['outputs'])
            if case == 'matching' and ok:
                # Data jump tables cannot be reconstructed from text calls alone.
                relocs=(output/case/'libbth_gle-sle_srv_isom.c.obj.relocations').read_text()
                host=(output/case/'libbth_gle-gle_isom_core.c.obj.relocations').read_text()
                manager=(output/case/'libbth_gle-gle_manager_ui.c.obj.asm').read_text()
                ok=('.rodata.btsrv_handle_sle_iso_connection_msg' in relocs and
                    'R_RISCV_ADD16' in relocs and '.LBB26_21' in relocs and
                    '.rodata.gle_iso_exter_cbk' in host and 'R_RISCV_ADD8' in host and
                    '<gle_manager_reg_exter_cbks>' in manager)
            checks.append({'case': case, 'passed': ok, 'returncode': rc})
    report = {'passed': all(c['passed'] for c in checks), 'checks': checks,
              'scope': 'static extraction fail-closed checks, no semantic/hardware acceptance'}
    (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


def record_tests(record, output):
    """Corrupt only temporary prior records/evidence; never modify originals."""
    checks = []
    cases = ('matching', 'failed-audit', 'input-bytes', 'output-bytes',
             'missing-output', 'archive-pin', 'object-count')
    for case in cases:
        with tempfile.TemporaryDirectory(prefix='ws63-hi3322-record-') as tmp:
            copied = Path(tmp)
            prior = json.loads(record.read_text())
            for name in prior['outputs']:
                (copied / name).symlink_to(record.parent / name)
            expected = None
            if case == 'failed-audit':
                prior['passed'] = False
                expected = 'did not pass'
            elif case == 'input-bytes':
                # Alter expected bytes; the source itself must remain intact.
                prior['inputs']['manifest.json'] = '0' * 64
                expected = 'recorded SHA-256 mismatch'
            elif case in ('output-bytes', 'missing-output'):
                target = copied / next(iter(prior['outputs']))
                target.unlink()
                if case == 'output-bytes':
                    target.write_bytes(b'corrupted retained evidence')
                    expected = 'recorded SHA-256 mismatch'
                else:
                    expected = 'No such file'
            elif case == 'archive-pin':
                prior['libraries']['libbth_saf.a']['sha256'] = '0' * 64
                expected = 'pinned version mismatch'
            elif case == 'object-count':
                prior['verified_objects'] = 0
                expected = 'Unexpected prior object count'
            candidate = copied / 'result.json'
            candidate.write_text(json.dumps(prior))
            with (output / (case + '.log')).open('w') as log, redirect_stdout(log):
                rc = check_record(DEFAULT_REFERENCE, candidate, output / case)
            result = json.loads((output / case / 'result.json').read_text())
            ok = (rc == 0 and result['passed']) if expected is None else (
                rc == 1 and not result['passed'] and
                any(expected in error for error in result['errors']))
            checks.append({'case': case, 'passed': ok, 'returncode': rc,
                           'expected_error': expected})
    report = {'passed': all(c['passed'] for c in checks), 'checks': checks,
              'scope': 'prior-record freshness tests only; no extraction/device access'}
    (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


def controller_tests(output):
    checks=[]
    for case in ('matching','wrong-image','wrong-segment'):
        with tempfile.TemporaryDirectory(prefix='ws63-controller-tx-') as tmp:
            temporary=Path(tmp);sdk=DEFAULT_SDK;reference=CONTROLLER_REFERENCE
            if case=='wrong-image':
                sdk=temporary;image=sdk/'tools/pkg/bin/3322/bt_signed.bin'
                image.parent.mkdir(parents=True);image.write_bytes(b'wrong firmware')
            if case=='wrong-segment':
                reference=temporary;(reference/'hs_fbb_bt_segment_7.bin').write_bytes(b'wrong segment')
            with (output/(case+'.log')).open('w') as log,redirect_stdout(log):
                rc=controller_tx(sdk,reference,DEFAULT_TOOLS,output/case)
            result=json.loads((output/case/'result.json').read_text())
            ok=(rc==0 and len(result.get('instruction_anchors',{}))==11) if case=='matching' else (
                rc==1 and not result['passed'] and not result['outputs'])
            checks.append({'case':case,'passed':ok,'returncode':rc})
    result={'passed':all(x['passed'] for x in checks),'checks':checks,
            'scope':'pinned Controller provenance/decoder guards, not semantic or RF acceptance'}
    (output/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
    return 0 if result['passed'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='Fresh artifact directory name')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--configuration', action='store_true', help='Test the two-object incremental review')
    mode.add_argument('--controller-tx',action='store_true',help='Test Controller image/segment pins and instruction anchors')
    mode.add_argument('--lifecycle', action='store_true', help='Test fixed-version lifecycle extraction and rejection')
    mode.add_argument('--check-record', type=Path, help='Test prior-record freshness without re-extraction')
    args = parser.parse_args()
    if args.name in ('.', '..') or Path(args.name).name != args.name:
        parser.error('name must be one new directory name')
    output = ROOT / 'artifacts/ws63-audio' / args.name
    output.mkdir(parents=True, exist_ok=False)
    if args.controller_tx:
        return controller_tests(output)
    if args.check_record:
        return record_tests(args.check_record.resolve(), output)
    if args.lifecycle:
        return lifecycle_tests(output)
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
