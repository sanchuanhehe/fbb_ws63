#!/usr/bin/env python3
"""Pulse one selected J-Link nRESET pin and capture the corresponding UART."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import serial

ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("serial", choices=["23121301", "23121305"])
    p.add_argument("output", type=Path, help="New output directory")
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    mapping = json.loads((ROOT / "artifacts/ws63-iso/initial/devices.json").read_text())
    hs = ROOT.parent / "hs-openocd/output/openocd-linux-x64"
    command = [str(hs / "openocd"), "-s", str(hs), "-f", "jlink.cfg", "-c",
               f"adapter serial {args.serial}; adapter speed 4000; gdb_port disabled; "
               "tcl_port disabled; telnet_port disabled; set WS63_FLASH 0; "
               "reset_config srst_only srst_nogate", "-f", "ws63.cfg", "-c",
               "init; poll off; adapter assert srst; sleep 100; adapter deassert srst; sleep 100; shutdown"]
    with serial.Serial(mapping[args.serial]["uart"], 115200, timeout=0.1, exclusive=True) as port:
        with (args.output / "openocd.log").open("wb") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
            deadline = time.monotonic() + 12
            captured = bytearray()
            with (args.output / "uart.bin").open("xb") as uart:
                while time.monotonic() < deadline:
                    data = port.read(8192)
                    uart.write(data)
                    captured.extend(data)
            result = process.wait(timeout=10)
    (args.output / "metadata.json").write_text(json.dumps({"serial": args.serial,
        "uart": mapping[args.serial]["uart"], "command": command, "openocd_exit": result,
        "probe_boot_seen": b"[ISO] BOOT" in captured}, indent=2) + "\n")
    print("OpenOCD exit", result)
    print(captured.decode(errors="replace")[-6000:])
    raise SystemExit(result)


if __name__ == "__main__":
    main()
