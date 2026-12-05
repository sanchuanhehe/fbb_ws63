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
from read_connection import decode as decode_connection
from read_record import decode as decode_discovery
from rom_handshake import p2_port


PROBE = 'F35E19CFB4F465E2EED7E97A8CEE09F0'
SIGNED = 'bf339ce773b4ee31563aa8f459e3cb6fda448bc6ddd6dbf7082c56cad6e466ec'
FULL = '4f40eea46c9bbdb8feb1b29e85e2341baa6d55a17cb87f6ee8eecd0d0eec16fd'
SDK = ROOT.parent / 'hs-openocd-hi3372'
BIN = SDK / 'output/hi3372-validation/chip-reset-linux-x64/openocd-linux-x64'
TCL = Path(__file__).with_suffix('.tcl')
ARTIFACTS = ROOT / 'artifacts/ws63-audio'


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


def collect(fd, raw, wait):
    if select.select([fd], [], [], max(0, wait))[0]:
        data = os.read(fd, 4096)
        if not data or len(raw) + len(data) > 65536:
            raise ValueError('UART closed or receive capture full')
        raw.extend(data)


def run_debug(out, stage):
    log = out / ('normal-restart.log' if stage == 'boot' else 'records.log')
    args = [str(BIN / 'openocd'), '-l', str(log), '-f', str(BIN / 'cmsis-dap.cfg'), '-c',
            f'adapter serial {PROBE}; set HI3372_MCPU_DEBUG 1', '-f', str(SDK / 'opensource/openocd/tcl/target/hi3372.cfg'),
            '-c', 'gdb_port disabled; tcl_port disabled; telnet_port disabled; reset_config none', '-f', str(TCL)]
    return subprocess.Popen(args, env={**os.environ, 'READOUT': str(out), 'PEER_STAGE': stage},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def observe(trial, xip):
    if not trial.is_relative_to(ARTIFACTS):
        raise ValueError('expected existing trial under artifacts/ws63-audio')
    marker = trial / 'observe/announce-request.json'
    if marker.exists():
        raise ValueError('announcement request already exists')
    installed(xip)
    identity = verified_announcer(trial)
    if Path('/sys/bus/usb/devices/1-2.1.3.1/serial').read_text().strip() != PROBE:
        raise ValueError('incorrect or missing FangGe HSLink')
    out = trial / 'observed-3372'
    out.mkdir(mode=0o700)
    state = dict(serial=PROBE, paired_ws63=identity, hi3372_signed_sha256=SIGNED, pcm_seconds=0)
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
        with run_debug(out, 'retired') as proc:
            state['snapshot_exit'] = proc.wait(timeout=45)
        if state['snapshot_exit'] or 'PEER_STAGE_OK=retired' not in (out/'records.log').read_text().splitlines():
            raise RuntimeError('post-window record or return to running not confirmed')
        for name, decode in (('discovery', decode_discovery), ('connection', decode_connection)):
            data = (out / (name + '.bin')).read_bytes()
            (out / (name + '.json')).write_text(json.dumps(decode(data), indent=2) + '\n')
            state[name + '_sha256'] = hashlib.sha256(data).hexdigest()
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
    parser.add_argument('xip', type=Path, help='directory containing native-connect independent XIP chunks and result.json')
    args = parser.parse_args()
    observe(args.trial.resolve(), args.xip.resolve())
