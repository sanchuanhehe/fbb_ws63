"""Run one FangGe native-connect boot on 309's fresh announcement request and read retired records."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import time

from observe_309 import ROOT, verified_announcer
from loader_boot import RESET, classify
from read_connection import decode as decode_connection, decode_services
from read_record import decode as decode_discovery
from rom_handshake import first_ack, p2_port


PROBE = 'F35E19CFB4F465E2EED7E97A8CEE09F0'
SIGNED = 'bf339ce773b4ee31563aa8f459e3cb6fda448bc6ddd6dbf7082c56cad6e466ec'
FULL = '4f40eea46c9bbdb8feb1b29e85e2341baa6d55a17cb87f6ee8eecd0d0eec16fd'
SDK = ROOT.parent / 'hs-openocd-hi3372'
BIN = SDK / 'output/hi3372-validation/chip-reset-linux-x64/openocd-linux-x64'
TCL = Path(__file__).with_suffix('.tcl')
ARTIFACTS = ROOT / 'artifacts/ws63-audio'
SERVICE_SIGNED = '4de5f201b56678b218af8531f6695e86d632f067d9382c0952f102452b4d94f9'
SERVICE_FULL = '4291dbb64d6e47013d4f7cc0424e49f5eac8f1c31c02e6879a06a87e8c19d3d0'
SERVICE_ELF = 'ca9b27ddb0381dbbf77ec54a7466ee938574d988288fc40d919d731eb2578372'


def service_install(proof, elf):
    if hashlib.sha256(elf.read_bytes()).hexdigest() != SERVICE_ELF:
        raise ValueError('unrecognized services ELF layout')
    before = (proof/'before.bin').read_bytes()
    after = (proof/'after.bin').read_bytes()
    if (len(before) != 0x118000 or len(after) != len(before)
            or hashlib.sha256(before).hexdigest() != FULL or hashlib.sha256(after).hexdigest() != SERVICE_FULL
            or hashlib.sha256(after[:1146608]).hexdigest() != SERVICE_SIGNED
            or before[1146608:] != after[1146608:]):
        raise ValueError('signed services application, predecessor or preserved tail differs')
    events = [json.loads(row) for row in (proof/'events.jsonl').read_text().splitlines()]
    if (len(events) < 2 or events[-2].get('stage') != 'loader-completed' or events[-2].get('result') != 0x5a
            or events[-1].get('stage') != 'readback-confirmed' or events[-1].get('bytes') != len(after)
            or events[-1].get('sha256') != SERVICE_FULL):
        raise ValueError('incomplete signed loader operation or B4 readback')


def normal_boot(directory, proof=None):
    receipt = json.loads((directory/'result.json').read_text())
    tx = (directory/'tx.bin').read_bytes()
    rx = (directory/'rx.uart').read_bytes()
    expected = classify(rx)
    if tx != RESET or not expected['reset_acknowledged'] or receipt.get('rx_sha256') != hashlib.sha256(rx).hexdigest():
        raise ValueError('missing matching normal signed-loader reset receipt')
    if proof is not None:
        if (receipt.get('command') != 'SEBOOT_RESET' or not receipt.get('reset_issued')
                or receipt.get('expected_sha256') != SERVICE_FULL
                or Path(receipt.get('receipt', '')).resolve() != proof.resolve()
                or (receipt.get('offset'), receipt.get('bytes')) != (0x2d000, 0x118000)
                or any(receipt.get(k) != v for k, v in expected.items())):
            raise ValueError('normal boot does not belong to this loader installation')
    else:
        ack, _ = first_ack(rx, 0)
        if receipt.get('command_hex') != tx.hex() or receipt.get('reset_ack') != ack:
            raise ValueError('invalid archived normal-boot receipt')
    return hashlib.sha256(rx).hexdigest()


def installed(proof_path):
    receipt = json.loads((proof_path / 'result.json').read_text())
    if (receipt['sha256'] != FULL or receipt['length'] != 0x118000
            or any(receipt.get(k) is not True for k in ('matches_expected', 'signed_acpu_body_and_header_match',
                                                        'sector_tail_matches_original', 'loop_resumed_after_each_read'))):
        raise ValueError('Hi3372 native-connect signed application requires its independent XIP proof')
    raw = b''.join((proof_path / f'acpu-{offset:06x}.bin').read_bytes() for offset in range(0, 0x118000, 65536))
    if hashlib.sha256(raw).hexdigest() != FULL or hashlib.sha256(raw[:1142976]).hexdigest() != SIGNED:
        raise ValueError('independent Hi3372 readback identity differs')


def accept_marker(marker, armed, seen):
    when = marker['receipt_monotonic_ns']
    if (marker['serial'] != '23121309' or marker['text'] != '[ACore] sle start announce in, adv_id:1'
            or not armed <= when <= seen or seen - when > 500_000_000):
        raise ValueError('expected a fresh 309 announcement request from this armed window')


def service_deployment(trial, proof, boot_check):
    deployment = proof.parent
    if proof.name != 'flash3372' or deployment.parent != ARTIFACTS:
        raise ValueError('expected original service deployment flash3372 directory')
    if deployment != trial:
        plan = json.loads((trial/'plan.json').read_text())
        if (boot_check or plan.get('hi3372_trial') != deployment.name
                or plan.get('signed') != SERVICE_SIGNED):
            raise ValueError('existing Hi3372 deployment must match this frozen trial')
    return deployment


def collect(fd, raw, wait):
    if select.select([fd], [], [], max(0, wait))[0]:
        data = os.read(fd, 4096)
        if not data or len(raw) + len(data) > 65536:
            raise ValueError('UART closed or receive capture full')
        raw.extend(data)


def run_debug(out, stage, service=False):
    log = out / ('normal-restart.log' if stage == 'boot' else 'records.log')
    args = [str(BIN / 'openocd'), '-l', str(log), '-f', str(BIN / 'cmsis-dap.cfg'), '-c',
            f'adapter serial {PROBE}; set HI3372_MCPU_DEBUG 1', '-f', str(SDK / 'opensource/openocd/tcl/target/hi3372.cfg'),
            '-c', 'gdb_port disabled; tcl_port disabled; telnet_port disabled; reset_config none', '-f', str(TCL)]
    return subprocess.Popen(args, env={**os.environ, 'READOUT': str(out), 'PEER_STAGE': stage,
                                       'PEER_LAYOUT': 'services' if service else 'connect'},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def collect_records(out, service):
    with run_debug(out, 'retired', service) as proc:
        status = proc.wait(timeout=45)
    if status or 'PEER_STAGE_OK=retired' not in (out/'records.log').read_text().splitlines():
        raise RuntimeError('post-window record or return to running not confirmed')
    records = [('discovery', decode_discovery), ('connection', decode_connection)]
    if service:
        records.append(('services', decode_services))
    hashes = {}
    for name, decode in records:
        data = (out / (name + '.bin')).read_bytes()
        (out / (name + '.json')).write_text(json.dumps(decode(data), indent=2) + '\n')
        hashes[name + '_sha256'] = hashlib.sha256(data).hexdigest()
    return hashes


def observe(trial, proof, service_elf=None, boot_check=False, announcer_trial=None):
    if not trial.is_relative_to(ARTIFACTS):
        raise ValueError('expected existing trial under artifacts/ws63-audio')
    marker = trial / 'observe/announce-request.json'
    if marker.exists():
        raise ValueError('announcement request already exists')
    if Path('/sys/bus/usb/devices/1-2.1.3.1/serial').read_text().strip() != PROBE:
        raise ValueError('incorrect or missing FangGe HSLink')
    if service_elf:
        deployment = service_deployment(trial, proof, boot_check)
        service_install(proof, service_elf)
        boot_hash = normal_boot(deployment/'first-boot', proof)
        check = deployment/'hi3372-boot-records'
        if boot_check:
            check.mkdir(mode=0o700)
            hashes = collect_records(check, True)
            (check / 'result.json').write_text(json.dumps(dict(signed=SERVICE_SIGNED, boot_rx=boot_hash,
                                                               **hashes), indent=2)+'\n')
            return
        checked = json.loads((check/'result.json').read_text())
        if checked.get('signed') != SERVICE_SIGNED or checked.get('boot_rx') != boot_hash:
            raise ValueError('missing post-install normal application records')
        for name, decode in [('discovery', decode_discovery), ('connection', decode_connection), ('services', decode_services)]:
            data = (check/(name+'.bin')).read_bytes()
            if hashlib.sha256(data).hexdigest() != checked.get(name+'_sha256'):
                raise ValueError('startup record hash mismatch')
            decode(data)
    else:
        if boot_check:
            raise ValueError('first-boot record check requires the signed service release and its ELF')
        installed(proof)
    if announcer_trial and (announcer_trial.parent != ARTIFACTS or
                            json.loads((trial/'plan.json').read_text()).get('ws63_trial') != announcer_trial.name):
        raise ValueError('309 deployment must match this frozen trial')
    identity = verified_announcer(announcer_trial or trial)
    out = trial / 'observed-3372'
    out.mkdir(mode=0o700)
    state = dict(serial=PROBE, paired_ws63=identity, ws63_deployment=str(announcer_trial or trial),
                 hi3372_signed_sha256=SERVICE_SIGNED if service_elf else SIGNED,
                 hi3372_install_proof=str(proof),
                 pcm_seconds=0)
    prior, raw = bytearray(), bytearray()
    try:
        with p2_port() as fd:
            armed = time.monotonic_ns()
            (out / 'armed').write_text(str(armed) + '\n')
            while not marker.exists():
                if time.monotonic_ns() - armed >= 150_000_000_000:
                    raise TimeoutError('timed out before announcement request')
                collect(fd, prior, 0.004)
            seen = time.monotonic_ns()
            announced = json.loads(marker.read_text())
            accept_marker(announced, armed, seen)
            state.update(marker=announced, marker_seen_ns=seen, pmu_launch_ns=time.monotonic_ns())
            with run_debug(out, 'boot') as proc:
                end = time.monotonic() + 30
                while time.monotonic() < end:
                    collect(fd, raw, min(0.2, end - time.monotonic()))
                state['boot_exit'] = proc.wait(timeout=5)
            if state['boot_exit'] or 'PEER_STAGE_OK=boot' not in (out/'normal-restart.log').read_text().splitlines():
                raise RuntimeError('normal PMU boot not confirmed')
        state['record_capture_ns'] = time.monotonic_ns()
        state.update(collect_records(out, bool(service_elf)), snapshot_exit=0)
    except Exception as exc:
        state['error'] = str(exc)
        raise
    finally:
        (out / 'pre-event.uart').write_bytes(prior)
        (out / 'uart.bin').write_bytes(raw)
        (out / 'result.json').write_text(json.dumps(state, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('proof', type=Path, help='native-connect XIP directory or native-discover completed loader receipts')
    parser.add_argument('--service-elf', type=Path, help='matching SDK ELF of the signed service-discovery release')
    parser.add_argument('--boot-check', action='store_true', help='only read the service objects after normal boot; no reset')
    parser.add_argument('--announcer-trial', type=Path, help='existing 309 flash/readback directory named by this plan')
    args = parser.parse_args()
    observe(args.trial.resolve(), args.proof.resolve(), args.service_elf, args.boot_check,
            args.announcer_trial.resolve() if args.announcer_trial else None)
