"""Normal Hi3372 loader reset following a verified complete ACPU transfer."""
import binascii
import hashlib
import json
import os
import select
import struct
import time

from flash_span import START, check_readback
from loader_upload import APPLICATION_WINDOWS, SPAN
from rom_handshake import ACK

PREFIX = struct.pack("<IHBBH", 0xdeadbeef, 12, 0x87, 0x78, 0)
RESET = PREFIX + struct.pack("<H", binascii.crc_hqx(PREFIX, 0))
RESET_NOTICE = b"Reset device..."
LIMIT = 64 * 1024


def receipt(path, before, after, window=SPAN):
    if window not in APPLICATION_WINDOWS or len(before) != window or len(after) != window:
        raise ValueError("unexpected ACPU boot range")
    check_readback((path / "before.bin").read_bytes(), before, "installation before.bin")
    check_readback((path / "after.bin").read_bytes(), after, "installation after.bin")
    events = [json.loads(row) for row in (path / "events.jsonl").read_text().splitlines()]
    expected = ["preimage-confirmed", "d2-command-sent", "command-response", "loader-ready",
                "all-data-acknowledged", "loader-completed", "readback-confirmed"]
    core = [e for e in events if e["stage"] not in ("loader-diagnostic", "data-acknowledged")]
    if [e["stage"] for e in core] != expected or events[-1]["stage"] != expected[-1]:
        raise ValueError("incomplete or failed installation receipt")
    if (core[0]["sha256"] != hashlib.sha256(before).hexdigest() or
        core[-1]["sha256"] != hashlib.sha256(after).hexdigest() or
        not all(e["bytes"] == window for e in (core[4], core[6])) or
        not all((e["result"], e["detail"]) == (0x5a, 0xa5) for e in (core[2], core[5]))):
        raise ValueError("installation receipt does not match the verified transfer")
    if not all((path / f).is_file() and (path / f).stat().st_size > window for f in ("rx.uart", "tx.uart")):
        raise ValueError("missing full-duplex installation UART evidence")


def classify(data):
    notice = data.find(RESET_NOTICE)
    offset = data.find(ACK, notice + len(RESET_NOTICE)) if notice >= 0 else -1
    packet = data[offset:offset + 12] if offset >= 0 else b""
    crc_ok = len(packet) == 12 and binascii.crc_hqx(packet[:10], 0) == int.from_bytes(packet[10:], "little")
    return {"notice_offset": notice, "ack_offset": offset, "ack_hex": packet.hex(), "crc_valid": crc_ok,
            "reset_acknowledged": crc_ok and packet[8:10] == bytes((0x5a, 0xa5)),
            "application_banner_observed": b"[sample]" in data, "application_identity": "requires target snapshot"}


def capture(fd, data, reads):
    start = time.monotonic_ns()
    cutoff = start + 12_000_000_000
    while len(data) < LIMIT:
        left = (cutoff - time.monotonic_ns()) / 1e9
        if left <= 0 or not select.select([fd], [], [], left)[0]:
            break
        block = os.read(fd, min(2048, LIMIT - len(data)))
        if not block:
            raise OSError("P2 closed during boot capture")
        reads.append((time.monotonic_ns(), len(data), len(block)))
        data.extend(block)


def boot(line, before, after, receipt_path, out, verified=None, upload=None, capture_rx=capture, window=SPAN):
    """verified comes only from apply's final B4 in the same open P2 session."""
    receipt(receipt_path, before, after, window)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    data = bytearray()
    reads = []
    result = {"command": "SEBOOT_RESET", "receipt": str(receipt_path),
              "expected_sha256": hashlib.sha256(after).hexdigest(), "offset": START, "bytes": len(after),
              "same_session_install_readback": verified is not None, "reset_issued": False}
    try:
        if verified is None:
            try:
                verified = upload(line, START, window)
            finally:
                (out / "preflight-rx.uart").write_bytes(line.rx)
                (out / "preflight-tx.uart").write_bytes(line.tx)
            (out / "live-before-boot.bin").write_bytes(verified)
        check_readback(verified, after, "live boot preimage")
        prior = bytes(line.pending)
        line.pending.clear()
        prior += line.quiet()
        (out / "prior.uart").write_bytes(prior)
        if any(x not in (10, 13, 9) and not 32 <= x < 127 for x in prior):
            raise ValueError("unexpected binary data before normal reset")
        result["start_monotonic_ns"] = time.monotonic_ns()
        tx_pos = len(line.tx)
        try:
            line.send(RESET)
            result["reset_issued"] = True
        finally:
            (out / "tx.bin").write_bytes(line.tx[tx_pos:])
        capture_rx(line.fd, data, reads)
        if not classify(data)["reset_acknowledged"]:
            raise ValueError("no confirmed command-specific normal reset response")
    except BaseException as exc:
        result["error"] = str(exc)
        raise
    finally:
        result.update(classify(data))
        result.update(rx_bytes=len(data), capture_full=len(data)==LIMIT, reads=reads,
                      rx_sha256=hashlib.sha256(data).hexdigest())
        (out / "rx.uart").write_bytes(data)
        (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
