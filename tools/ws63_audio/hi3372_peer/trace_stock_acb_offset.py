"""Trace one boot of the already deployed FangGe stock-offset image, without writing Flash."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from observe_3372 import (ARTIFACTS, PROBE, STOCK_ACB_OFFSET_LAYOUT, collect_identified_records, normal_boot,
                          run_debug, service_install)


def summarize(text, status, identity):
    lines = text.splitlines()
    stages = [line for line in lines if line.startswith('OFFSET_TRACE ')]
    boot = [line for line in stages if re.fullmatch(r'OFFSET_TRACE pmu_reset_elapsed_ms=\d+', line)]
    cleanup = stages.count('OFFSET_TRACE cleanup=running') == 1
    resumed = any(line.startswith('OFFSET_TRACE mcpu_after=') and ' allrunning 1 ' in line for line in stages)
    result = dict(debug_exit=status, live_identity_matched=identity, reset_receipts=len(boot),
                  bcpu_running_restored=cleanup, mcpu_running_confirmed=resumed, stages=stages,
                  reply_context=None, offset_value_readback=None, verified=False)
    decode = re.compile(r'OFFSET_TRACE decoded_input payload=050128000000 destination=(0x[0-9a-fA-F]+)')
    reply = re.compile(r'OFFSET_TRACE reply request=(0x[0-9a-fA-F]+) buffer=(0x[0-9a-fA-F]+) '
                       r'kind=0x30002 value_bytes=([0-9a-f]{8}) body=([0-9a-f]{14})')
    if (len(stages) != 7 or boot != stages[:1] or stages[1] != 'OFFSET_TRACE armed'
            or stages[3] != 'OFFSET_TRACE store_input address=0x100b0 value=0x00000028'
            or stages[5] != 'OFFSET_TRACE cleanup=running' or not resumed or not identity or not cleanup):
        return result
    command, raw_reply = decode.fullmatch(stages[2]), reply.fullmatch(stages[4])
    if not command or not raw_reply or int(raw_reply[1], 16) + 24 != int(command[1], 16):
        return result
    value = int.from_bytes(bytes.fromhex(raw_reply[3]), 'little')
    result.update(reply_context=dict(request=raw_reply[1], buffer=raw_reply[2], body=raw_reply[4]),
                  offset_value_readback=value,
                  verified=status == 0 and value == 40 and lines.count('PEER_STAGE_OK=offset-boot-trace') == 1)
    return result


def trace(trial, elf, out, *, ipc_only=False):
    if trial.parent != ARTIFACTS or not out.is_relative_to(ARTIFACTS) or any(ch in str(out) for ch in '{}\\\r\n'):
        raise ValueError('expected deployment and new output directories under artifacts/ws63-audio')
    if Path('/sys/bus/usb/devices/1-2.1.3.1/serial').read_text().strip() != PROBE:
        raise ValueError('incorrect or missing FangGe HSLink')
    installation = trial / 'flash3372'
    release = service_install(installation, elf)
    if release.layout != STOCK_ACB_OFFSET_LAYOUT:
        raise ValueError('expected the signed stock offset application')
    normal_boot(trial / 'first-boot', installation, release)
    out.mkdir(mode=0o700)
    if ipc_only:
        hashes = collect_identified_records(out, release.layout, installation, stage='offset-ipc')
        result = dict(reset_receipts=0, signed=release.signed, records=hashes)
        (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        return result
    # The existing OpenOCD target cannot be halted a second time after debug
    # release in the same process. Verify and release before opening the reset session.
    before = out / 'before'
    before.mkdir(mode=0o700)
    preflight = collect_identified_records(before, release.layout, installation)

    with run_debug(out, 'offset-boot-trace', release.layout) as proc:
        status = proc.wait(timeout=45)
    log = (out / 'offset-boot-trace.log').read_bytes()
    result = summarize(log.decode(errors='replace'), status, identity=True)
    result.update(log_sha256=hashlib.sha256(log).hexdigest(), signed=release.signed, before=preflight)
    if result['mcpu_running_confirmed'] and result['reset_receipts'] == 1:
        retired = out / 'retired'
        retired.mkdir(mode=0o700)
        try:
            result['retired'] = collect_identified_records(retired, release.layout, installation)
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
            result['retired_error'] = str(error)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('deployment', type=Path)
    cli.add_argument('elf', type=Path)
    cli.add_argument('out', type=Path)
    cli.add_argument('--ipc-only', action='store_true', help='read the two same-boot IPC rings without resetting')
    args = cli.parse_args()
    result = trace(args.deployment.resolve(), args.elf, args.out.resolve(), ipc_only=args.ipc_only)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if args.ipc_only or result['verified'] else 1)
