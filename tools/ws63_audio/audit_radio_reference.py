#!/usr/bin/env python3
"""Collect version-pinned radio reference evidence; no build or device access.

An extraction PASS proves provenance only, never semantics or RF support.
Full objects retain local helpers and data relocations. Identical TX/RX archive
bytes are checked independently but disassembled only once.
"""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

from audit_hi3322_reference import DEFAULT_REFERENCE, DEFAULT_TOOLS, PINNED, sha
from prepare_overlay import HOST_LIB, HOST_PIN, LIB, PIN, ROOT, TOOL
from provenance import repository_state

HS = ROOT.parent / 'hs-fbb/src'
HI = ROOT.parent / 'hi3372/headset'
TX = HI / 'interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_tx'
RX = TX.parent / 'demo_bmic_rx'
LIVE_PIN = '6e894cc8a4e9a2e2fbb5e81bce9880eef094f4a1effdca8eb2c50b14b411a49c'
SERVICE_PIN = 'cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d'
ARCHIVES = (
    ('hi3322-service', HS / 'protocol/bt/host/service/sle_service/diting-community/libsle_service.a',
     PINNED['libsle_service.a'][0], ('ssf_autorate_calculate.c.obj',
     'ssf_autorate_process.c.obj', 'ssf_autorate_config.c.obj', 'subprocess_iso.c.obj',
     'ssf_as_util.c.obj')),
    ('hi3372-live-tx', TX / 'liblivemic_service.a', LIVE_PIN,
     ('bs_autorate.c.obj', 'bs_rx_main_process.c.obj', 'bs_config.c.obj', 'bs_api_up.c.obj')),
    ('hi3372-live-rx', RX / 'liblivemic_service.a', LIVE_PIN, ()),
    ('hi3372-service-tx', TX / 'libsle_service.a', SERVICE_PIN, ('ssf_as_util.c.obj',)),
    ('hi3372-service-rx', RX / 'libsle_service.a', SERVICE_PIN, ()),
    ('ws63-controller', LIB, PIN,
     ('lm_gle_acb_srv_phy_update.c.obj', 'evt_task_gle_acb.c.obj', 'evt_task_gle_imb.c.obj')),
    ('ws63-host', HOST_LIB, HOST_PIN, ()),
)
SOURCES = {
    'hi3322-autorate.h': HS / 'protocol/bt/host/include/sle/sle_service/ssf_autorate.h',
    'hi3372-ux_bs_sle.c': HI / 'application/ux/solution/bg/sle/ux_bs_sle.c',
    'hi3372-audio_service.c': HI / 'application/ux/activity/audio_activity/audio_service.c',
    'hi3372-audio_service_table.c': HI / 'application/ux/activity/audio_activity/audio_service_table.c',
    'hi3372-ux_api_audio_setting.c': HI / 'application/ux/solution/audio/setting/ux_api_audio_setting.c',
    'hi3372-ux_bs_autorate.c': HI / 'application/ux/solution/bg/common/ux_bs_autorate.c',
    'hi3372-sync_struct.h': HI / 'drivers/drivers/driver/audio/source/include/sync_struct.h',
    'hi3372-target_config.py': HI / 'build/config/target_config/socmn2/config.py',
    'hi3372-bs_autorate.c.xml': TX / 'build_hso_cfg/hso_database/xml/base/bth/bs_autorate.c.xml',
    'ws63-connection.h': ROOT / 'src/include/middleware/services/bts/sle/sle_connection_manager.h',
}
for name in ('lm_gle_iog_autorate', 'lm_gle_img_autorate', 'lm_gle_imb_autorate',
             'evt_task_gle_imb_autorate', 'evt_task_gle_iob'):
    SOURCES['hi3322-' + name + '.c.xml'] = HS / (
        'interim_binary/3322/bt/build_hso_cfg/hso_database/xml/base/bt_core/' + name + '.c.xml')
for name in ('README.md', 'manifest.json', 'PCM_FINDINGS.md'):
    SOURCES['prior-' + name] = DEFAULT_REFERENCE / name
for name in ('core/audio_iob_airtime.c', 'core/audio_iob_plan.c',
             'platform/ws63_native_iob_start.c'):
    SOURCES['ws63-' + Path(name).name] = ROOT / 'src/application/ws63/ws63_audio' / name


def collect(out):
    out.mkdir(parents=True, exist_ok=False)
    report = {'scope': 'static provenance only; no semantic/build/hardware acceptance',
              'repository': repository_state(), 'inputs': {}, 'outputs': {},
              'archives': {}, 'commands': [], 'errors': []}

    def save(name, data):
        (out / name).write_bytes(data)
        report['outputs'][name] = sha(data)

    def command(*args):
        report['commands'].append(list(map(str, args)))
        return subprocess.check_output(args)

    try:
        for tool in ('llvm-ar', 'llvm-nm', 'llvm-objdump'):
            path = DEFAULT_TOOLS / tool
            report['inputs'][str(path)] = sha(path.read_bytes())
        for tool in ('ar', 'nm', 'objdump'):
            path = TOOL / ('riscv32-linux-musl-' + tool)
            report['inputs'][str(path)] = sha(path.read_bytes())
        # Save the local driver and shared helpers, not an inferred clean commit.
        for name in ('audit_radio_reference.py', 'audit_hi3322_reference.py',
                     'prepare_overlay.py', 'provenance.py'):
            save('tool-' + name, (Path(__file__).parent / name).read_bytes())
        for label, path, expected, members in ARCHIVES:
            digest = sha(path.read_bytes())
            if digest != expected:
                raise ValueError(f'{label}: archive SHA-256 changed; re-review version')
            report['inputs'][str(path)] = digest
            report['archives'][label] = {'path': str(path), 'sha256': digest, 'members': list(members)}
            if not members:
                continue
            def binary(tool):
                # The WS63 ISA extensions differ: its own toolchain decodes
                # instructions that the Hi3322 LLVM marks <unknown>.
                return (TOOL / ('riscv32-linux-musl-' + tool) if label.startswith('ws63-')
                        else DEFAULT_TOOLS / ('llvm-' + tool))
            save(label + '.symbols', command(binary('nm'), '-A', path))
            for member in members:
                data = command(binary('ar'), 'p', path, member)
                if not data:
                    raise ValueError(f'{label}: empty member {member}')
                if label == 'hi3322-service':
                    retained = DEFAULT_REFERENCE / 'libsle_service/objects' / member
                    if retained.read_bytes() != data:
                        raise ValueError(f'retained member mismatch: {member}')
                    report['inputs'][str(retained)] = sha(data)
                name = label + '-' + member
                save(name, data)
                save(name + '.asm', command(binary('objdump'), '-dr', out / name))
                save(name + '.relocations', command(binary('objdump'), '-r', out / name))
                save(name + '.sections', command(binary('objdump'), '-t', '-s', out / name))
        for name, path in SOURCES.items():
            data = path.read_bytes()
            report['inputs'][str(path)] = sha(data)
            save(name, data)
        standards = ROOT.parent.parent / 'opensparklink/sparklink-standards'
        pdf_tool = shutil.which('pdftotext')
        if not pdf_tool:
            raise ValueError('pdftotext required for local standard text evidence')
        report['inputs'][pdf_tool] = sha(Path(pdf_tool).read_bytes())
        for prefix in ('T-XS-10002-2025_V2.2.0_', 'T-XS-30003-2025_V1.1.0_'):
            matches = sorted(standards.rglob(prefix + '*.pdf'))
            if len(matches) != 1:
                raise ValueError(f'unique standard required: {prefix}')
            path = matches[0]
            report['inputs'][str(path)] = sha(path.read_bytes())
            save(prefix + '.txt', command(pdf_tool, '-layout', path, '-'))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        report['errors'].append(str(error))
    report['passed'] = not report['errors']
    (out / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='new artifacts/ws63-audio directory')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('.', '..'):
        parser.error('fresh single directory name required')
    out = ROOT / 'artifacts/ws63-audio' / args.name
    report = collect(out)
    print(json.dumps({'passed': report['passed'], 'errors': report['errors'],
                      'result': str(out / 'result.json')}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
