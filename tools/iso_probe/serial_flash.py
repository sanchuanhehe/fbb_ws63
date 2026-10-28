#!/usr/bin/env python3
"""Application FWPKG flashing with a selected J-Link nRESET pulse.

Assert nRESET before starting the flasher, then release it. Never reset a device
after a flasher may already have begun programming.
"""
import argparse
import hashlib
import json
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
    p.add_argument("--entry", choices=["iso-probe", "ws63-audio"], default="iso-probe",
                   help="select existing diagnostic or formal audio package name")
    args = p.parse_args()
    package = (args.build / (args.entry + "-app.fwpkg")).resolve()
    image = args.build / (args.entry + "-sign.bin")
    if not package.is_file() or not (0 < image.stat().st_size <= 0x240000):
        p.error("Missing package or image exceeds the confirmed application partition")
    args.output.mkdir(parents=True, exist_ok=False)
    mapping = load_devices(args.output)
    hs = ROOT.parent / "hs-openocd/output/openocd-linux-x64"
    reset = [str(hs / "openocd"), "-s", str(hs), "-f", "jlink.cfg", "-c",
             f"adapter serial {args.serial}; adapter speed 4000; gdb_port disabled; "
             "tcl_port disabled; telnet_port disabled; set WS63_FLASH 0; "
             "reset_config srst_only srst_nogate", "-f", "ws63.cfg", "-c",
             "init; poll off; adapter assert srst; echo RESET_ASSERTED; sleep 3000; "
             "adapter deassert srst; echo RESET_RELEASED; shutdown"]
    flasher = Path('/home/sanchuanhehe/Documents/hispark-rs/hisiflash/target/debug/hisiflash')
    # This hisiflash build matches the requested name against enumerated tty
    # names; /dev/serial/by-path symlinks are rejected before opening the port.
    port_name = str(Path(mapping[args.serial]["uart"]).resolve(strict=True))
    flash = [str(flasher), "-p", port_name, "-c", "ws63",
             "-b", str(args.baud), "--non-interactive", "flash", str(package)]
    if args.verbose:
        flash.insert(1, "-vvv")
    reset_log = args.output / "reset.log"
    metadata = {"serial": args.serial, "entry": args.entry, "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "reset": reset, "flash": flash,
                "package_sha256": hashlib.sha256(package.read_bytes()).hexdigest()}
    with reset_log.open("wb") as log, (args.output / "flash.log").open("wb") as output:
        reset_process = subprocess.Popen(reset, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 15
        while b"RESET_ASSERTED" not in reset_log.read_bytes():
            if reset_process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("Reset did not assert; flasher not started")
            time.sleep(0.02)
        flash_process = subprocess.Popen(flash, stdout=output, stderr=subprocess.STDOUT)
        metadata["reset_exit"] = reset_process.wait(timeout=15)
        print("Reset pulse completed", flush=True)
        try:
            metadata["flash_exit"] = flash_process.wait(timeout=300)
        except subprocess.TimeoutExpired:
            flash_process.terminate()
            metadata["flash_exit"] = flash_process.wait(timeout=10)
            metadata["timed_out"] = True
    (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print((args.output / "flash.log").read_text(errors="replace")[-4000:])
    raise SystemExit(metadata["flash_exit"])


if __name__ == "__main__":
    main()
