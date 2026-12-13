"""Reset the identified WS63 announcer once and save its live UART window."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from control_campaign import held_reset_boundary, reset_command
from coupler_rf import (FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR, FANGGE_VENDOR_MEDIA_PAIRS, peer_announcer_identity,
                        peer_announcer_interval, peer_announcer_metadata)
from hardware_session import ROOT, Session
from runtime_image import ap1_read_command

SERIAL = "23121309"
WAKE_DEPLOYMENT = "hi3372-b2-wake-window-20261213"
SED_TRIAL = "hi3372-txpd-sed-window-20261213"
WAKE_FLASH = "c393114f685e98859af6e8b3da0a073b5d4406f5679bec0d0e7a3ad1276eabe1"
WAKE_XIP = "be5a2188a3a10c96f6afed77c35e3a78f0feed1a27be43d69252a7abbe6c4b6d"
ANNOUNCE = b"[ACore] sle start announce in, adv_id:1"
BOOT = b"[AUDIOCTRL] BOOT ws63-audio-control-node-2 "
HS = ROOT.parent / "hs-openocd/output/openocd-linux-x64"


def receipt(path, record):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    temporary.replace(path)


def capture_policy(pair):
    """Only retired endpoint evidence can quantify the follower's actual source activity."""
    if pair in FANGGE_VENDOR_MEDIA_PAIRS:
        return dict(source_seconds=None, window_seconds=30, query_media=True, nominal_source_ms=3000)
    return dict(source_seconds=0, window_seconds=30)


def _deployment(trial):
    """Only the isolated SED window pairs a prior installation with a new AP1 read."""
    if trial.name != SED_TRIAL:
        return json.loads((trial / "flash309/metadata.json").read_text()), None
    root = ROOT / "artifacts/ws63-audio"
    if trial.resolve() != root / SED_TRIAL or (trial / "flash309").exists():
        raise ValueError("isolated SED window requires the original WAKE installation")
    raw = (trial / "plan.json").read_bytes()
    plan = json.loads(raw)
    expected = dict(original_309_deployment=WAKE_DEPLOYMENT, ws63_deployment=SED_TRIAL,
                    ws63_trial=SED_TRIAL, sed_map_trace_version=3, media_txpd_trace=True,
                    diagnostic_only=True, performance_eligible=False, rounds=1, retry=0,
                    ws63_signed=FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR[0],
                    ws63_package=FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR[1], readback_309_expected=WAKE_XIP)
    if any(type(plan.get(k)) is not type(v) or plan[k] != v for k, v in expected.items()):
        raise ValueError("unbound SED diagnostic plan")
    original = root / WAKE_DEPLOYMENT
    metadata = (original / "flash309/metadata.json").read_bytes()
    if hashlib.sha256(metadata).hexdigest() != WAKE_FLASH:
        raise ValueError("changed WAKE installation receipt")
    flash = json.loads(metadata)
    identity = _verified_image(original, flash)
    if ((identity["image"], identity["package_sha256"]) != FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR or
            identity["verified_scope"] != [0x230000, 0x3c3000] or identity["readback_sha256"] != WAKE_XIP):
        raise ValueError("unverified original WAKE image")
    return flash, hashlib.sha256(raw).hexdigest()


def _verified_image(trial, flash):
    before = json.loads((trial / "readback309/result.json").read_text())
    pair = (flash['image_sha256'], flash['package_sha256'])
    identity = peer_announcer_identity(*pair)
    if pair in FANGGE_VENDOR_MEDIA_PAIRS and flash.get('candidate_and_package_contract') != identity:
        raise ValueError("media follower receipt does not match its frozen image and package")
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


def verified_announcer(trial):
    flash, plan_sha = _deployment(trial)
    identity = _verified_image(trial, flash)
    if plan_sha is not None:
        output = trial.resolve() / "readback309"
        result = json.loads((output / "result.json").read_text())
        nonce = result.get("nonce", "")
        if (not isinstance(nonce, str) or len(nonce) != 32 or any(c not in "0123456789abcdef" for c in nonce)
                or result.get("original_309_deployment") != WAKE_DEPLOYMENT
                or result.get("plan_sha256") != plan_sha or identity["readback_sha256"] != WAKE_XIP):
            raise ValueError("missing fresh WAKE readback in SED window")
        marker = f"SED_AP1={plan_sha}-{nonce}"
        command = (output / "readback.cfg").read_text().splitlines()
        log = (output / "openocd.log").read_bytes()
        events = [line for line in log.decode(errors="replace").splitlines()
                  if line.startswith(("CODE_BEGIN=", "CODE_END=", "SED_AP1=", "READBACK_FAILED="))]
        if (result.get("log_sha256") != hashlib.sha256(log).hexdigest()
                or events != ["CODE_BEGIN=running", marker, "CODE_END=running"]
                or f"adapter serial {SERIAL}" not in command or "set WS63_FLASH 0" not in command
                or f"ws63_ap1_dump {{{output/'application.bin'}}} 0x230000 0x193000" not in command
                or f"echo {marker}" not in command):
            raise ValueError("AP1 observation does not belong to this SED window")
    return identity


def readback_announcer(trial, build, output):
    if (not trial.is_relative_to(ROOT / "artifacts/ws63-audio") or output != trial / "readback309"
            or any(char in str(output) for char in "{}\\\r\n")):
        raise ValueError("expected the trial's readback309 artifact directory")
    image = (build / "ws63-audio-sign.bin").read_bytes()
    package = (build / "ws63-audio-app.fwpkg").read_bytes()
    identity = peer_announcer_metadata(image, package)
    flash, plan_sha = _deployment(trial)
    if (flash.get("entry") != "ws63-audio" or flash.get("serial") != SERIAL or flash.get("coupler_rf")
            or flash.get("terminal") is not True or flash.get("phase") != "finished"
            or flash.get("reset_exit") != 0 or flash.get("flash_exit") != 0
            or any(flash.get(k) != v for k, v in identity.items())):
        raise ValueError("successful flash receipt for this exact 309 image and package required")
    begin, end = peer_announcer_interval(len(image))
    output.mkdir(mode=0o700, exist_ok=False)
    nonce = secrets.token_hex(16) if plan_sha is not None else None
    commands = (f"echo SED_AP1={plan_sha}-{nonce}",) if nonce else ()
    command = ap1_read_command(SERIAL, {"application": (begin, end - begin)}, output, read_commands=commands)
    with (output / "openocd.log").open("xb") as log:
        process = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=210)
    log_lines = (output / "openocd.log").read_text(errors="replace").splitlines()
    path = output / "application.bin"
    data = path.read_bytes() if path.is_file() else b""
    pad = bytes([255]) * (end - begin - len(image))
    result = dict(serial=SERIAL, scope=[begin, end], bytes_read=len(data), signed_image_length=len(image),
                  same_signed_image=data[:len(image)] == image, erased_pad=data[len(image):] == pad,
                  whole_range_matches=data == image + pad, sha256_read=hashlib.sha256(data).hexdigest(),
                  cpu_running_before_and_after=(process.returncode == 0 and "READBACK_FAILED=1" not in log_lines
                                                and "CODE_BEGIN=running" in log_lines and "CODE_END=running" in log_lines))
    if nonce:
        result.update(original_309_deployment=WAKE_DEPLOYMENT, plan_sha256=plan_sha, nonce=nonce,
                      log_sha256=hashlib.sha256((output / "openocd.log").read_bytes()).hexdigest())
    receipt(output / "result.json", result)
    return verified_announcer(trial)


def label_status_boundaries(data, offset):
    """Matched complete lines in the current acquisition, with byte offsets."""
    marks = {}
    connected = None
    cursor = offset
    for line in data[offset:].splitlines(keepends=True):
        if not line.endswith(b'\n'):
            break
        if line.startswith(b'[AUDIOCTRL] CONNECTION id='):
            address, _, rest = line.partition(b' state=')
            if connected is None and rest.startswith(b'1 '):
                connected = address
                marks['connected'] = cursor
            elif address == connected and rest.startswith(b'2 '):
                marks['disconnected'] = cursor
                break
        elif (connected is not None and 'configured' not in marks and
              line.startswith(b'[AUDIOCTRL] PCM_CONFIG_SERVE ') and b'error=0 ap1=7 ap2=7 ' in line):
            marks['configured'] = cursor
        cursor += len(line)
    return marks


def capture(trial, output, label_status_parent_window=False):
    verified = verified_announcer(trial)
    if not output.is_relative_to(ROOT / "artifacts/ws63-audio"):
        raise ValueError("capture must be under artifacts/ws63-audio")
    output.mkdir(exist_ok=False)
    session = Session(output, coupler_rf=True)
    session.mapping = {SERIAL: session.mapping[SERIAL]}
    (output / "devices.json").write_text(json.dumps(session.mapping, indent=2) + "\n")
    policy = capture_policy((verified["image"], verified["package_sha256"]))
    state = dict(serial=SERIAL, **verified, **policy, start_seen=False)
    status_marks = {}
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
                if label_status_parent_window and state["start_seen"] and 'disconnected' not in status_marks:
                    for key, position in label_status_boundaries(data, offset).items():
                        if key not in status_marks:
                            status_marks[key] = dict(uart_offset=position,host_unix_ns=time.time_ns())
                            receipt(output/'label-status-boundaries.json',status_marks)
                            if key=='disconnected':
                                receipt(output/'label-status-parent-retired.json',status_marks[key])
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
    parser.add_argument("--readback-build", type=Path,
                        help="verify 309 over AP1 after installation or in the pinned WAKE SED diagnostic; output must be TRIAL/readback309")
    parser.add_argument("--label-status-parent-window", action="store_true",
                        help="record the live UART control and retirement boundaries for a pinned trace")
    options = parser.parse_args()
    if options.readback_build is not None:
        if options.label_status_parent_window:
            parser.error("label status boundaries require a live control observation")
        print(json.dumps(readback_announcer(options.trial.resolve(), options.readback_build.resolve(),
                                            options.output.resolve()), indent=2))
        sys.exit(0)
    sys.exit(0 if capture(options.trial.resolve(),options.output.resolve(),options.label_status_parent_window) else 1)
