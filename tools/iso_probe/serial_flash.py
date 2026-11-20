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
import time
from devices import load_devices

ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("serial", choices=["23121301", "23121305"])
    p.add_argument("build", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--flasher", type=Path,
                   default=Path('/home/sanchuanhehe/Documents/hispark-rs/hisiflash/target/debug/hisiflash'),
                   help="explicit existing hisiflash executable; checked before nRESET")
    p.add_argument("--entry", choices=["iso-probe", "ws63-audio"], default="iso-probe",
                   help="select existing diagnostic or formal audio package name")
    args = p.parse_args()
    package = (args.build / (args.entry + "-app.fwpkg")).resolve()
    image = args.build / (args.entry + "-sign.bin")
    if not package.is_file() or not image.is_file() or not (0 < image.stat().st_size <= 0x240000):
        p.error("Missing package or image exceeds the confirmed application partition")
    hs = ROOT.parent / "hs-openocd/output/openocd-linux-x64"
    flasher = args.flasher.resolve()
    if not flasher.is_file() or not os.access(flasher, os.X_OK):
        p.error("hisiflash executable unavailable; no reset performed: " + str(flasher))
    if not (hs / "openocd").is_file() or not os.access(hs / "openocd", os.X_OK):
        p.error("OpenOCD executable unavailable; no reset performed")
    args.output.mkdir(parents=True, exist_ok=False)
    mapping = load_devices(args.output)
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
