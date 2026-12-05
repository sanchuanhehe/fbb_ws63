#!/usr/bin/env python3
"""Application FWPKG flashing with a selected J-Link nRESET pulse.

Assert nRESET before starting the flasher, then release it. Never reset a device
after a flasher may already have begun programming. Wait for actual process
termination; an observation deadline must not kill an in-flight flash.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from devices import load_devices

ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("serial", choices=["23121301", "23121305", "23121309"])
    p.add_argument("build", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--flasher", type=Path,
                   default=Path('/home/sanchuanhehe/Documents/hispark-rs/hisiflash/target/debug/hisiflash'),
                   help="explicit existing hisiflash executable; checked before nRESET")
    p.add_argument("--entry", choices=["iso-probe", "ws63-audio"], default="iso-probe",
                   help="select existing diagnostic or formal audio package name")
    scope = p.add_mutually_exclusive_group()
    scope.add_argument('--coupler-rf', action='store_true',
                   help='explicit authorized301/309 audio scope; exact frozen candidate and FWPKG only')
    scope.add_argument('--peer-announcer', action='store_true',
                       help='install the frozen standard audio discovery server on coupler board 23121309')
    p.add_argument('--coupler-rf-repaired',action='store_true',help='explicit newly authorized8db candidates and3d8000 end; requires --coupler-rf')
    args = p.parse_args()
    if args.coupler_rf_repaired and not args.coupler_rf:p.error('repaired scope requires explicit coupler selection')
    use_coupler_uart = args.coupler_rf or args.peer_announcer
    if args.serial == '23121309' and not use_coupler_uart:
        p.error('309 requires an explicit coupler firmware scope')
    if args.peer_announcer and (args.serial != '23121309' or args.entry != 'ws63-audio'):
        p.error('peer announcer requires 23121309 and the ws63-audio entry')
    if args.coupler_rf and (args.serial not in ('23121301','23121309') or args.entry != 'ws63-audio'):
        p.error('coupler scope is audio301/309 only')
    package = (args.build / (args.entry + "-app.fwpkg")).resolve()
    image = args.build / (args.entry + "-sign.bin")
    if not package.is_file() or not image.is_file() or not (0 < image.stat().st_size <= 0x240000):
        p.error("Missing package or image exceeds the confirmed application partition")
    if use_coupler_uart:
        sys.path.insert(0, str(ROOT/'tools/ws63_audio'))
        from coupler_rf import mapping as coupler_mapping, serial_package_contract, peer_announcer_metadata
        try:
            if args.peer_announcer:
                announcer = peer_announcer_metadata(image.read_bytes(), package.read_bytes())
            else:
                serial_package_contract(image.read_bytes(), package.read_bytes(), repaired=args.coupler_rf_repaired)
        except ValueError as error:
            p.error(str(error))
    hs = ROOT.parent / "hs-openocd/output/openocd-linux-x64"
    flasher = args.flasher.resolve()
    if not flasher.is_file() or not os.access(flasher, os.X_OK):
        p.error("hisiflash executable unavailable; no reset performed: " + str(flasher))
    if not (hs / "openocd").is_file() or not os.access(hs / "openocd", os.X_OK):
        p.error("OpenOCD executable unavailable; no reset performed")
    args.output.mkdir(parents=True, exist_ok=False)
    mapping = coupler_mapping(args.output) if use_coupler_uart else load_devices(args.output)
    reset = [str(hs / "openocd"), "-s", str(hs), "-f", "jlink.cfg", "-c",
             f"adapter serial {args.serial}; adapter speed 4000; gdb_port disabled; "
             "tcl_port disabled; telnet_port disabled; set WS63_FLASH 0; "
             "reset_config srst_only srst_nogate", "-f", "ws63.cfg", "-c",
             "init; poll off; adapter assert srst; echo RESET_ASSERTED; sleep 3000; "
             "adapter deassert srst; echo RESET_RELEASED; shutdown"]
    # This hisiflash build matches the requested name against enumerated tty
    # names; /dev/serial/by-path symlinks are rejected before opening the port.
    port_name = str(Path(mapping[args.serial]["uart"]).resolve(strict=True))
    flash = [str(flasher), "-p", port_name, "-c", "ws63",
             "-b", str(args.baud), "--non-interactive", "flash", str(package)]
    if args.verbose:
        flash.insert(1, "-vvv")
    reset_log = args.output / "reset.log"
    metadata = {"serial": args.serial, "entry": args.entry, "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "reset": reset, "flash": flash,
                "flasher_sha256": hashlib.sha256(flasher.read_bytes()).hexdigest(),
                "package_sha256": hashlib.sha256(package.read_bytes()).hexdigest()}
    if args.coupler_rf:
        metadata.update(coupler_rf=True, application_begin=0x230000, application_end=0x3d8000 if args.coupler_rf_repaired else 0x3d6000,
                        candidate_and_package_contract='exact frozen8db91df31' if args.coupler_rf_repaired else 'exact frozen9ecfbd1b; default device scope unchanged')
    if args.peer_announcer:
        if (metadata['image_sha256'], metadata['package_sha256']) != (announcer['image_sha256'], announcer['package_sha256']):
            raise ValueError('announcer input changed after preflight')
        metadata.update(announcer)
    def save():
        (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    with reset_log.open("wb") as log, (args.output / "flash.log").open("wb") as output:
        reset_process = subprocess.Popen(reset, stdout=log, stderr=subprocess.STDOUT)
        metadata.update(reset_pid=reset_process.pid, phase="awaiting_reset_assertion", terminal=False)
        save()
        while b"RESET_ASSERTED" not in reset_log.read_bytes():
            if reset_process.poll() is not None:
                metadata.update(reset_exit=reset_process.returncode, phase="reset_assertion_missing", terminal=True)
                save()
                raise RuntimeError("Reset did not assert; flasher not started")
            time.sleep(0.02)
        flash_process = subprocess.Popen(flash, stdout=output, stderr=subprocess.STDOUT)
        metadata.update(flash_pid=flash_process.pid, phase="waiting_reset_and_flash")
        save()
        metadata["reset_exit"] = reset_process.wait()
        metadata["phase"] = "waiting_flash_terminal"
        save()
        print("Reset pulse completed", flush=True)
        metadata["flash_exit"] = flash_process.wait()
        metadata.update(phase="finished", terminal=True)
        save()
    print((args.output / "flash.log").read_text(errors="replace")[-4000:])
    raise SystemExit(metadata["flash_exit"])


if __name__ == "__main__":
    main()
