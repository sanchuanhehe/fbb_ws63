#!/usr/bin/env python3
"""Isolated idle-board mapping/identity experiment, with an independent LA capture."""
import argparse
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent


def wait_capture_ready(capture, log):
    """Wait for the driver started event before any target operation."""
    deadline = time.monotonic()+10
    while 'event=103' not in log.read_text():
        if capture.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError('capture did not become ready; DUT not operated')
        time.sleep(.05)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='New directory name under artifacts/ws63-audio')
    parser.add_argument('--serial', choices=('23121301', '23121305'), required=True)
    parser.add_argument('--operation', choices=('gpio', 'i2c'), required=True)
    parser.add_argument('--capture-binary', type=Path, required=True)
    parser.add_argument('--resources', type=Path, default=Path.home()/'.local/share/DSView/res')
    parser.add_argument('--openocd-dir', type=Path, default=ROOT.parent/'hs-openocd/output/openocd-linux-x64')
    parser.add_argument('--pins', choices=('spare', 'mclk-din', 'gpio08'), default='spare')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('.', '..'):
        parser.error('name must be a single new directory name')
    out = ROOT/'artifacts/ws63-audio'/args.name
    out.mkdir(parents=True, exist_ok=False)
    script = HERE/('gpio_identify.tcl' if args.operation == 'gpio' else 'i2c_identity.tcl')
    cmd = [str(args.openocd_dir/'openocd'), '-s', str(args.openocd_dir), '-f', 'jlink.cfg',
           '-c', f'adapter serial {args.serial}; adapter speed 4000; gdb_port disabled; tcl_port disabled; telnet_port disabled; set WS63_FLASH 0',
           '-f', 'ws63.cfg']
    if args.operation == 'gpio' and args.pins == 'mclk-din':
        cmd += ['-c', 'set WS63_MAP_PINS {7 9}']
    if args.operation == 'gpio' and args.pins == 'gpio08':
        cmd += ['-c', 'set WS63_MAP_PINS {8}']
    cmd += ['-f', str(script)]
    capture_cmd = [str(args.capture_binary.resolve()), str(args.resources), 'DSLogic U3Pro32', '20', str(out/'capture.raw')]
    result = {'serial': args.serial, 'operation': args.operation, 'pins': args.pins,
              'capture_command': capture_cmd, 'dut_command': cmd, 'hardware_acceptance': False}
    dut = None
    with (out/'capture.log').open('x') as caplog, (out/'dut.log').open('x') as dutlog:
        capture = subprocess.Popen(capture_cmd, stdout=caplog, stderr=subprocess.STDOUT)
        try:
            wait_capture_ready(capture, out/'capture.log')
            result['dut_start_monotonic'] = time.monotonic()
            dut = subprocess.Popen(cmd, stdout=dutlog, stderr=subprocess.STDOUT)
            # Never kill a process that may still own a temporarily changed GPIO.
            result['dut_rc'] = dut.wait()
            result['dut_end_monotonic'] = time.monotonic()
            result['capture_rc'] = capture.wait()
        finally:
            if dut is not None and dut.poll() is None:
                dut.wait()
            if capture.poll() is None:
                capture.wait()
            (out/'run.json').write_text(json.dumps(result, indent=2)+'\n')
    print(out)
    return int(result['dut_rc'] != 0 or result['capture_rc'] != 0)


if __name__ == '__main__':
    raise SystemExit(main())
