#!/usr/bin/env python3
"""Build the opt-in local WS63 probe and preserve versioned evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
SDK = ROOT / "src"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name", help="New artifact directory name, e.g. build-r1")
    args = parser.parse_args()
    if Path(args.name).name != args.name:
        parser.error("name must be a single directory component")
    out = ROOT / "artifacts/ws63-iso" / args.name
    out.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, WS63_ISO_PROBE="1", WS63_AUDIO="0",
               WS63_AUDIO_REPAIR_PROBE="0", CCACHE_DISABLE="1")
    venv = Path("/home/sanchuanhehe/.hs-fbb/venv/bin")
    env["PATH"] = str(venv) + os.pathsep + env["PATH"]
    target = "ws63-liteos-app"
    # SDK cache keys omit environment entry selectors; removed archive members
    # can otherwise survive a switch from the audio candidate to preserved r40.
    generated = SDK / "output/ws63/acore" / target
    stamp = generated / "cmake_command.txt"
    stamp.unlink(missing_ok=True)
    (generated / "application/ws63/ws63_liteos_application/libws63_liteos_app.a").unlink(missing_ok=True)
    started = time.time()
    with (out / "build.log").open("w") as log:
        result = subprocess.run([str(venv / "python3"), "build.py", target,
                                 "-j8", "-nhso", "-release"], cwd=SDK,
                                env=env, stdout=log, stderr=subprocess.STDOUT)
    stamp.unlink(missing_ok=True)
    if result.returncode:
        print((out / "build.log").read_text()[-8000:])
        return result.returncode
    base = SDK / "output/ws63/acore"
    raw = base / target / (target + ".bin")
    signed = base / target / (target + "-sign.bin")
    if signed.stat().st_mtime < started:
        raise RuntimeError("Refusing stale signed image")
    if b"ws63-iso-probe-fedora-" not in raw.read_bytes():
        raise RuntimeError("Probe marker missing")
    for suffix in (".bin", "-sign.bin", ".elf", ".map"):
        shutil.copy2(base / target / (target + suffix), out / ("iso-probe" + suffix))
    shutil.copy2(base / "boot_bin/root_loaderboot_sign.bin", out / "loaderboot.bin")
    shutil.copy2(SDK / "application/ws63/ws63_liteos_application/iso_probe.c", out / "iso_probe.c")
    shutil.copy2(SDK / "application/ws63/ws63_liteos_application/CMakeLists.txt", out / "CMakeLists.txt")
    for source in ("ws63_iob_rx.c", "ws63_iob_rx.h", "ws63_imb_rx.c", "ws63_imb_rx.h"):
        shutil.copy2(SDK / "application/ws63/ws63_liteos_application" / source, out / source)
    shutil.copy2(base / target / "mconfig.h", out / "mconfig.h")
    sys.path.insert(0, str(SDK / "tools/pkg"))
    from packet_create import packet_bin
    packet_bin(str(out / "iso-probe-app.fwpkg"), [
        f"{out / 'loaderboot.bin'}|0x0|0x200000|0",
        f"{out / 'iso-probe-sign.bin'}|0x230000|{signed.stat().st_size:#x}|1",
    ])
    manifest = {"target": target, "flash_address": "0x230000",
                "stage": "opt-in controller diagnostic; consult per-run results for verified capabilities",
                "controller_library": str(SDK / "protocol/bt/controller/bgtp" / target / "libbgtp.a"),
                "files": {}}
    for p in sorted(out.iterdir()) + [Path(manifest["controller_library"])]:
        if p.is_file():
            manifest["files"][str(p.relative_to(ROOT))] = {
                "size": p.stat().st_size,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
