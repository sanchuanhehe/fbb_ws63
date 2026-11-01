#!/usr/bin/env python3
"""Verify a retained Hi3322 static reference; never accesses devices or builds SDKs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from provenance import ROOT, repository_state

DEFAULT_REFERENCE = ROOT / 'artifacts/hi3322-audio-reference-jv8358sr'
DEFAULT_SDK = ROOT.parent / 'hs-fbb/src'
DEFAULT_TOOLS = DEFAULT_SDK / ('tools/bin/compiler/bisheng_26_03_1/'
                             'BiSheng-llvm-15.0.4-riscv-x86-linux-26.03.1/bin')
# Version contract: a different library is a new review, not an automatic pass.
PINNED = {
    'libbth_saf.a': ('c421e2a0ea6da963792e47fa2b7e1c87a4aaf9178365526025f7a4a5d6b64944', 64),
    'libsle_service.a': ('c70a98652b0a72c2b97784f7f1e03e8e46c39c8be986ee82933bcbde90d478ab', 83),
    'libbth_saf_private.a': ('809f1e004c3b5300c4dc986d035ad83da7623c912ee63774da2fc6d22aa8b327', 31),
    'libbth_gle.a': ('421cd40fc56be74d4ee1d1babfe6a566bff9e4e4a41797d853d777765cec1c75', None),
}
HOST_OBJECTS = ('gle_aa_iso_con_ui.c.obj', 'gle_isom_core.c.obj',
                'sapi_gle_iso_con.c.obj', 'sle_srv_isom.c.obj')
REVIEW_OBJECTS = (
    ('libsle_service', 'ssf_as_util.c.obj'),
    ('libsle_service', 'ssf_as_client.c.obj'),
    ('libsle_service', 'ssf_as_server.c.obj'),
    ('libsle_service', 'ssf_autorate_config.c.obj'),
    ('libsle_service', 'ssf_thread.c.obj'),
) + tuple(('libbth_gle', name) for name in HOST_OBJECTS)
LIFECYCLE_OBJECTS = {
    'libbth_gle.a': ('gle_hci_ev.c.obj', 'gle_hci_data.c.obj',
                     'gle_hci_imb_data.c.obj', 'gle_dm_isom_ui.c.obj',
                     'gle_aa_iso_con_ui.c.obj', 'gle_isom_core.c.obj',
                     'sapi_gle_iso_con.c.obj', 'sle_srv_isom.c.obj',
                     'gle_manager_ui.c.obj'),
    'libsle_service.a': ('ssf_auto_conn.c.obj', 'ssf_thread.c.obj'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lifecycle(reference, tool_dir, output):
    """Extract only the fixed-version completion/release/reconnect call frontier.

    Original reference files are not changed. A successful extraction is not a
    semantic proof; full objects preserve local outlined helpers/relocations.
    """
    output.mkdir(parents=True, exist_ok=False)
    report = {'scope': 'static lifecycle evidence, no hardware/semantic acceptance',
              'repository': repository_state(), 'inputs': {}, 'outputs': {},
              'commands': [], 'errors': []}
    try:
        data = (reference / 'manifest.json').read_bytes()
        report['inputs'][str(reference / 'manifest.json')] = sha(data)
        manifest = json.loads(data)
        for tool in ('llvm-ar', 'llvm-objdump', 'llvm-nm'):
            path = tool_dir / tool
            report['inputs'][str(path)] = sha(path.read_bytes())
        for name, members in LIFECYCLE_OBJECTS.items():
            source = Path(manifest[name]['source'])
            digest = sha(source.read_bytes())
            if digest != PINNED[name][0] or manifest[name]['sha256'] != digest:
                raise ValueError(f'{name}: archive SHA-256/version mismatch')
            report['inputs'][str(source)] = digest
            for member in members:
                obj = output / f'{source.stem}-{member}'
                for destination, command in (
                    (obj, [tool_dir / 'llvm-ar', 'p', source, member]),
                    (obj.with_suffix('.obj.asm'), [tool_dir / 'llvm-objdump', '-dr', obj]),
                    (obj.with_suffix('.obj.symbols'), [tool_dir / 'llvm-nm', '-a', obj]),
                    # Jump-table entries live in data, absent from -dr output.
                    (obj.with_suffix('.obj.relocations'), [tool_dir / 'llvm-objdump', '-r', obj]),
                ):
                    report['commands'].append([str(arg) for arg in command])
                    result = subprocess.run(command, capture_output=True, check=True)
                    if not result.stdout:
                        raise ValueError(f'Empty extraction: {command}')
                    destination.write_bytes(result.stdout)
                    report['outputs'][destination.name] = sha(result.stdout)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        report['errors'].append(str(error))
    report['passed'] = not report['errors']
    (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'passed': report['passed'], 'errors': report['errors'],
                      'result': str(output / 'result.json')}))
    return 0 if report['passed'] else 1


def object_path(reference, library, member):
    return reference / library / ('' if library == 'libbth_gle' else 'objects') / member


def check_record(reference, record, output):
    """Check unchanged evidence against a trusted prior audit, without extraction.

    This is a freshness check, not a new disassembly/semantic review or an
    authentication of the prior JSON. Its hash is retained for review.
    """
    output.mkdir(parents=True, exist_ok=False)
    report = {'scope': 'prior static audit freshness only; no new semantic/RF acceptance',
              'repository': repository_state(), 'record': str(record),
              'checked': {}, 'errors': []}

    def check(path, expected):
        actual = sha(path.read_bytes())
        if actual != expected:
            raise ValueError(f'{path}: recorded SHA-256 mismatch')
        report['checked'][str(path)] = actual

    try:
        data = record.read_bytes()
        report['record_sha256'] = sha(data)
        previous = json.loads(data)
        if previous['passed'] is not True or previous['errors']:
            raise ValueError('Prior audit did not pass')
        libraries = previous['libraries']
        if set(libraries) not in (set(PINNED), {'libbth_saf.a'}):
            raise ValueError('Unexpected prior library set')
        count = sum(len(lib['objects']) for lib in libraries.values())
        if count != (182 if len(libraries) == 4 else 2) or previous['verified_objects'] != count:
            raise ValueError('Unexpected prior object count')
        report['prior_verified_objects'] = count
        for name, lib in libraries.items():
            if lib['sha256'] != PINNED[name][0]:
                raise ValueError(f'{name}: pinned version mismatch')
            check(Path(lib['source']), lib['sha256'])
            for member, digest in lib['objects'].items():
                if Path(member).name != member:
                    raise ValueError('Invalid object name')
                check(object_path(reference, Path(name).stem, member), digest)
        if not previous['inputs'] or not previous['outputs']:
            raise ValueError('Missing prior evidence inventory')
        for name, digest in previous['inputs'].items():
            check(reference / name, digest)  # Absolute SDK/tool paths stay absolute.
        for name, digest in previous['outputs'].items():
            if Path(name).name != name:
                raise ValueError('Invalid output name')
            check(record.parent / name, digest)
    except (OSError, ValueError, KeyError, TypeError) as error:
        report['errors'].append(str(error))
    report['passed'] = not report['errors']
    (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'passed': report['passed'], 'checked_files': len(report['checked']),
                      'errors': report['errors'], 'result': str(output / 'result.json')}))
    return 0 if report['passed'] else 1


def audit(reference, sdk, tool_dir, output, configuration=False):
    output.mkdir(parents=True, exist_ok=False)
    report = {'scope': 'static provenance and regenerated evidence only; no RF/latency acceptance',
              'repository': repository_state(), 'libraries': {}, 'commands': [],
              'inputs': {}, 'outputs': {}, 'errors': []}

    def run(args):
        report['commands'].append([str(arg) for arg in args])
        result = subprocess.run(args, capture_output=True, check=False)
        if result.returncode:
            raise RuntimeError(f'{args[0]} exited {result.returncode}: '
                               + result.stderr.decode(errors='replace'))
        return result.stdout

    def save(name, data):
        (output / name).write_bytes(data)
        report['outputs'][name] = sha(data)

    try:
        manifest_bytes = (reference / 'manifest.json').read_bytes()
        report['inputs']['manifest.json'] = sha(manifest_bytes)
        manifest = json.loads(manifest_bytes)
        if set(manifest) != set(PINNED):
            raise ValueError('Manifest library set differs from reviewed version')
        selected_libraries = {'libbth_saf.a': PINNED['libbth_saf.a']} if configuration else PINNED
        configuration_objects = ('saf_asm_commom.c.obj', 'saf_asm_server.c.obj')
        for name, (expected_hash, count) in selected_libraries.items():
            entry = manifest[name]
            source = Path(entry['source'])
            actual = sha(source.read_bytes())
            if actual != expected_hash or entry['sha256'] != expected_hash:
                raise ValueError(f'{name}: archive SHA-256/version mismatch')
            members = run([tool_dir / 'llvm-ar', 't', source]).decode().splitlines()
            if len(members) != len(set(members)):
                raise ValueError(f'{name}: duplicate member names require explicit review')
            selected = list(configuration_objects) if configuration else members if count is not None else list(HOST_OBJECTS)
            if count is not None and (len(members) != count or entry['members'] != count):
                raise ValueError(f'{name}: member count mismatch')
            if count is None and entry['objects'] != selected:
                raise ValueError(f'{name}: selected Host object set mismatch')
            verified = {}
            for member in selected:
                if member not in members or Path(member).name != member:
                    raise ValueError(f'{name}: invalid/missing member {member}')
                retained = object_path(reference, source.stem, member).read_bytes()
                original = run([tool_dir / 'llvm-ar', 'p', source, member])
                if retained != original:
                    raise ValueError(f'{name}/{member}: retained object differs from archive')
                verified[member] = sha(retained)
            report['libraries'][name] = {'source': str(source), 'sha256': actual,
                                         'archive_members': len(members), 'objects': verified}
        # Old excerpts remain untouched. Re-derive complete reviewed objects so
        # local OUTLINED_FUNCTION names cannot be confused across object files.
        review = tuple(('libbth_saf', member) for member in configuration_objects) if configuration else REVIEW_OBJECTS
        for library, member in review:
            obj = object_path(reference, library, member)
            save(f'{library}-{member}.asm', run([tool_dir / 'llvm-objdump', '-dr', obj]))
            save(f'{library}-{member}.symbols', run([tool_dir / 'llvm-nm', '-a', obj]))
        for member, section in (() if configuration else (
            ('ssf_as_client.c.obj', 'g_sle_as_tws_music_group_param'),
            ('ssf_as_client.c.obj', 'g_sle_as_tws_tele_group_param'),
            ('ssf_autorate_config.c.obj', 'g_default_ssf_iso_group_param'),
        )):
            save(section + '.txt', run([tool_dir / 'llvm-objdump', '-s',
                 '--section=.data.' + section, object_path(reference, 'libsle_service', member)]))
        for rel in (() if configuration else ('protocol/bt/host/include/sle/sle_service/ssf_as_stru.h',
                    'include/middleware/services/bts/sle/sle_errcode.h')):
            header = sdk / rel
            data = header.read_bytes()
            report['inputs'][str(header)] = sha(data)
            save(header.name, data)
        # Inventory all side-thread inputs; these hashes identify what was read,
        # not a semantic endorsement of prose, symbols or previously cut excerpts.
        inventory = [reference/'manifest.json'] if configuration else sorted(reference.rglob('*'))
        for path in inventory:
            if path.is_file():
                report['inputs'][str(path.relative_to(reference))] = sha(path.read_bytes())
        for tool in ('llvm-ar', 'llvm-objdump', 'llvm-nm'):
            path = tool_dir / tool
            report['inputs'][str(path)] = sha(path.read_bytes())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        report['errors'].append(str(error))
    report['passed'] = not report['errors']
    report['review_scope'] = 'configuration: two SAF objects only' if configuration else 'full original reference set'
    report['verified_objects'] = sum(len(lib['objects']) for lib in report['libraries'].values())
    (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'passed': report['passed'], 'verified_objects': report['verified_objects'],
                      'errors': report['errors'], 'result': str(output / 'result.json')}))
    return 0 if report['passed'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='Fresh artifact directory name (single path component)')
    parser.add_argument('--reference', type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument('--sdk', type=Path, default=DEFAULT_SDK, help='Header source root')
    parser.add_argument('--tool-dir', type=Path, default=DEFAULT_TOOLS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--configuration', action='store_true', help='Incremental review of two SAF configuration objects only')
    mode.add_argument('--lifecycle', action='store_true', help='Extract fixed-version TX/credit/release/reconnect objects for review')
    mode.add_argument('--check-record', type=Path, help='Check a trusted prior result and its files without extracting/disassembling')
    args = parser.parse_args()
    if args.name in ('.', '..') or Path(args.name).name != args.name:
        parser.error('name must be one new directory name')
    if args.check_record:
        return check_record(args.reference.resolve(), args.check_record.resolve(),
                            ROOT / 'artifacts/ws63-audio' / args.name)
    if args.lifecycle:
        return lifecycle(args.reference.resolve(), args.tool_dir.resolve(),
                         ROOT / 'artifacts/ws63-audio' / args.name)
    return audit(args.reference.resolve(), args.sdk.resolve(), args.tool_dir.resolve(),
                 ROOT / 'artifacts/ws63-audio' / args.name, args.configuration)


if __name__ == '__main__':
    raise SystemExit(main())
