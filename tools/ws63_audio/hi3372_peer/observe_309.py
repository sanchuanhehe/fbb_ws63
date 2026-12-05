"""Reset the identified WS63 announcer once and save its live UART window."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from control_campaign import held_reset_boundary, reset_command
from coupler_rf import peer_announcer_identity, peer_announcer_interval
from hardware_session import ROOT, Session

SERIAL = "23121309"
ANNOUNCE = b"[ACore] sle start announce in, adv_id:1"
BOOT = b"[AUDIOCTRL] BOOT ws63-audio-control-node-2 "
HS = ROOT.parent / "hs-openocd/output/openocd-linux-x64"


def receipt(path, record):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    temporary.replace(path)


def verified_announcer(trial):
    before = json.loads((trial / "readback309/result.json").read_text())
    flash = json.loads((trial / "flash309/metadata.json").read_text())
    identity = peer_announcer_identity(flash['image_sha256'], flash['package_sha256'])
    length = before["signed_image_length"]
    begin, end = peer_announcer_interval(length)
    if (flash["serial"] != SERIAL or flash.get("entry") != "ws63-audio"
            or flash.get("peer_announcer") is not True or flash.get("coupler_rf")
            or flash.get("terminal") is not True or flash.get("phase") != "finished"
            or flash.get("reset_exit") != 0 or flash.get("flash_exit") != 0
            or before["serial"] != SERIAL or before["scope"] != [begin, end]
            or [flash["application_begin"], flash["application_end"]] != [begin, end]
            or before["bytes_read"] != end - begin
            or any(before.get(k) is not True for k in ("same_signed_image", "whole_range_matches",
                                                       "cpu_running_before_and_after", "erased_pad"))):
        raise ValueError("verified 309 standard announcer image required")
    data = (trial / "readback309/application.bin").read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if (len(data) != end - begin or actual != before["sha256_read"]
            or hashlib.sha256(data[:length]).hexdigest() != flash["image_sha256"]
            or data[length:] != b'\xff' * (end - begin - length)):
        raise ValueError("309 XIP bytes differ from the frozen signed image or its erased padding")
    return dict(image=flash["image_sha256"], package_sha256=flash["package_sha256"],
                candidate_and_package_contract=identity, verified_scope=[begin, end], readback_sha256=actual)


def capture(trial, output):
    verified = verified_announcer(trial)
    if not output.is_relative_to(ROOT / "artifacts/ws63-audio"):
        raise ValueError("capture must be under artifacts/ws63-audio")
    output.mkdir(exist_ok=False)
    session = Session(output, coupler_rf=True)
    session.mapping = {SERIAL: session.mapping[SERIAL]}
    (output / "devices.json").write_text(json.dumps(session.mapping, indent=2) + "\n")
    state = dict(serial=SERIAL, **verified, source_seconds=0,
                 window_seconds=30, start_seen=False)
    try:
        with session, (output / "reset.log").open("xb") as log:
            args = reset_command(HS, SERIAL, capture_boundary=True, coupler_rf=True)
            with subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT) as reset:
                log_path = output / "reset.log"
                state["reset_boundary"] = held_reset_boundary(session, SERIAL, log_path)
                if reset.wait(timeout=10) or b"CAPTURE_RESET_RELEASED" not in log_path.read_bytes():
                    raise RuntimeError("missing successful reset release")
            offset = state["reset_boundary"]["offset"]
            begin = time.monotonic()
            while time.monotonic() - begin < state["window_seconds"]:
                session.collect(0.025)
                data = session.data[SERIAL]
                boot = data.find(BOOT, offset)
                if not state["start_seen"] and boot >= 0:
                    started = data.find(ANNOUNCE, boot)
                    if started >= 0:
                        state["start_seen"] = True
                        receipt(output / "announce-request.json", dict(
                            serial=SERIAL, receipt_monotonic_ns=time.monotonic_ns(),
                            uart_offset=started, text=ANNOUNCE.decode(),
                            meaning="host saw live SDK start request; check actual completion independently"))
            state["elapsed_seconds"] = time.monotonic() - begin
            state["uart_sha256"] = hashlib.sha256(session.data[SERIAL]).hexdigest()
            state["boot_count"] = session.data[SERIAL].count(BOOT, offset)
    finally:
        receipt(output / "result.json", state)
    return state["start_seen"] and state["boot_count"] == 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path, help="directory with flash309 and readback309 receipts")
    parser.add_argument("output", type=Path, help="fresh directory for this observation")
    options = parser.parse_args()
    sys.exit(0 if capture(options.trial.resolve(), options.output.resolve()) else 1)
