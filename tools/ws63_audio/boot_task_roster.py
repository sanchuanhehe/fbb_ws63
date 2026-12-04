#!/usr/bin/env python3
"""Capture the live task roster of a verified, retired audio board."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

from periodic_native_snapshot import AUDIO_PAIR, GDB, QUIET, ROOT, locations
from retired_task_owners import _capture
from verify_evidence import verify


STRIDE = 108  # WS63 LiteOS LosTaskCB, independently checked against each ELF
BT = frozenset(('bt_thread_handle', 'btsrv_task_body', 'sdk_msg_thread'))
BACKGROUND = frozenset(('frw_task_process', 'tcpip_thread', 'radar_driver_task', 'radar_feature_task'))


def roster(blob, count, names):
    if type(count) is not int or not 0 < count <= 128 or len(blob) != count * STRIDE:
        raise ValueError('complete bounded TaskCB array required')
    live = []
    for i in range(count):
        state, priority = struct.unpack_from('<HH', blob, i * STRIDE + 4)
        if state & 1:  # OS_TASK_STATUS_UNUSED
            continue
        tid, entry = struct.unpack_from('<II', blob, i * STRIDE + 20)
        if tid != i or not entry or priority > 31:
            raise ValueError(f'invalid active TaskCB row {i}')
        live.append(dict(tid=tid, state=state, priority=priority, entry=entry,
                         symbols=names.get(entry, [])))
    return live


def capture(serial, build, runtime_path, output):
    build = build.resolve()
    output = output.resolve()
    if serial not in AUDIO_PAIR or not output.is_relative_to(ROOT / 'artifacts') or output.exists():
        raise ValueError('authorized audio board and new artifact output required')
    if not verify(build / 'manifest.json', 'build')['pass']:
        raise ValueError('build integrity check failed')
    manifest = json.loads((build / 'manifest.json').read_text())
    runtime_bytes = runtime_path.read_bytes()
    runtime = json.loads(runtime_bytes)
    boot = manifest.get('sle_only_boot_version', 0)
    flash = json.loads(Path(runtime['flash_record']).read_text())
    if (type(boot) is not int or boot not in (0, 1, 2) or runtime['serial'] != serial or
            Path(runtime['build']) != build or runtime['phase'] != 'terminal' or
            not all(runtime[k] is True for k in ('pass_', 'CPU_running', 'whole_application_matches')) or
            flash['image_sha256'] != manifest['files']['ws63-audio-sign.bin']['sha256']):
        raise ValueError('matching successful retired application readback required')

    fields = dict(QUIET, task_array='g_osTaskCBArray', task_count='g_taskMaxNum')
    gdb = [str(GDB), '-nx', '-batch', '-ex', 'file ' + str(build / 'ws63-audio.elf')]
    queries = [v for expr in fields.values() for v in ('-ex', 'p/x &' + expr, '-ex', 'p sizeof(' + expr + ')')]
    loc = subprocess.check_output(gdb + queries, text=True, stderr=subprocess.STDOUT)
    probe = ['p sizeof(*g_osTaskCBArray)', *(f'p/x &((LosTaskCB*)0)->{name}'
             for name in ('taskStatus', 'priority', 'taskId', 'taskEntry'))]
    abi = subprocess.check_output(gdb + [v for expr in probe for v in ('-ex', expr)],
                                  text=True, stderr=subprocess.STDOUT)
    if [int(line.split(' = ')[1], 0) for line in abi.splitlines() if line.startswith('$')] != [STRIDE, 4, 6, 20, 24]:
        raise ValueError('linked TaskCB offsets disagree with the roster decoder')

    layout = locations(loc, fields)
    output.mkdir(parents=True)
    (output / 'gdb-layout.txt').write_text(loc + abi)
    header = _capture(serial, output, layout, 'header')
    base, count = header['task_array'], header['task_count']
    if not (0 < count <= 128 and base % 4 == 0 and 0xa00000 <= base < base + count * STRIDE <= 0xa80000):
        raise ValueError('bounded SRAM TaskCB range required')
    current = _capture(serial, output, dict(layout, task_roster=dict(address=base, size=count * STRIDE)), 'roster')
    if current['task_array'] != base or current['task_count'] != count:
        raise ValueError('TaskCB storage changed between retired snapshots')

    names = {}
    for row in (build / 'symbols.txt').read_text().splitlines():
        columns = row.split()
        if len(columns) == 4 and columns[2] in ('T', 't', 'W', 'w'):
            names.setdefault(int(columns[0], 16), []).append(columns[3])
    blob = bytes.fromhex(json.loads((output / 'roster.json').read_text())['arrays']['task_roster'])
    live = roster(blob, count, names)
    active = {name for task in live for name in task['symbols']}
    background = sorted(active & BACKGROUND)
    report = dict(serial=serial, build=str(build), runtime_receipt=str(runtime_path.resolve()),
                  runtime_receipt_sha256=hashlib.sha256(runtime_bytes).hexdigest(),
                  installed_signed_sha256=flash['image_sha256'], sle_only_boot_version=boot, live=live,
                  bt_workers=sorted(active & BT), background_workers=background,
                  pass_=active >= BT and (not background if boot else active >= BACKGROUND),
                  scope='one coherent retired TaskCB roster', full_acceptance=False)
    (output / 'summary.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial', choices=AUDIO_PAIR)
    parser.add_argument('build', type=Path)
    parser.add_argument('runtime_receipt', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = capture(args.serial, args.build, args.runtime_receipt, args.output)
    print(json.dumps({k: result[k] for k in ('serial', 'background_workers', 'bt_workers', 'pass_')}))
    return 0 if result['pass_'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
