"""Probe the FangGe P2 two-wire RomBoot receiver, using only its fixed handshake."""
import argparse
import array
import binascii
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import select
import sys
import termios
import time
import tty

# Hi3372 branch of fbb_burntool 1e38b51 code/BurnToolCommon/Global.cpp.
HELLO = bytes.fromhex("efbeadde1200f00f00c2010008010000e064")
ACK = bytes.fromhex("efbeadde0c00e11e")
P2 = Path("/dev/serial/by-path/pci-0000:c5:00.3-usb-0:2.1.3.4:1.0-port0")
PERIOD = 2_000_000
WIRE_NS = len(HELLO) * 10 * 1_000_000_000 // 115200
RX_LIMIT = 1024 * 1024


def first_ack(raw, start):
    """Stop even on a refusal or unknown result. Return offset past checked bytes."""
    while True:
        i = raw.find(ACK, start)
        if i < 0:
            return None, max(start, len(raw) - len(ACK) + 1)
        if len(raw) - i < 12:
            return None, i
        frame = raw[i:i + 12]
        if binascii.crc_hqx(frame[:10], 0) == int.from_bytes(frame[10:], "little"):
            return {"offset": i, "frame": frame.hex(), "result": frame[8], "error": frame[9]}, i + 12
        start = i + 1


def outstanding(fd):
    count = array.array("i", [0])
    fcntl.ioctl(fd, termios.TIOCOUTQ, count, True)
    return count[0]


@contextmanager
def p2_port():
    node = P2.resolve(strict=True)
    usb = (Path("/sys/class/tty") / node.name / "device").resolve(strict=True).parent.parent
    if (usb.name, (usb / "idVendor").read_text().strip(), (usb / "idProduct").read_text().strip()) != (
            "1-2.1.3.4", "1a86", "7522"):
        raise ValueError("FangGe CH340 USB identity mismatch")
    fd = os.open(node, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.ioctl(fd, termios.TIOCEXCL)
        saved = termios.tcgetattr(fd)
        try:
            tty.setraw(fd, termios.TCSANOW)
            settings = termios.tcgetattr(fd)
            settings[2] &= ~(termios.CSTOPB | termios.CRTSCTS | termios.HUPCL)
            settings[2] |= termios.CLOCAL | termios.CREAD
            settings[4] = settings[5] = termios.B115200
            termios.tcsetattr(fd, termios.TCSANOW, settings)
            yield fd
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, saved)
    finally:
        os.close(fd)


def probe(fd, out, seconds, at_reset=False):
    if not 1 <= seconds <= 60:
        raise ValueError("window must be 1..60 seconds")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    raw = bytearray()
    writes = []
    reads = []
    evidence = {"hello": HELLO.hex(), "port": str(P2), "period_ns": PERIOD, "uart": "115200 8N1",
                "window_s": seconds, "ack": None, "at_reset_requested": at_reset,
                "skipped_busy": 0, "skipped_late": 0, "skipped_close": 0, "partial_write_bytes": 0}
    try:
        if outstanding(fd):
            raise RuntimeError("serial driver already has outstanding transmit data")
        prior = bytearray()
        while select.select([fd], [], [], 0)[0]:
            data = os.read(fd, 4096)
            if not data or len(prior) + len(data) > RX_LIMIT:
                raise RuntimeError("pre-arm UART closed or continuously busy")
            prior.extend(data)
        (out / "pre-arm.uart").write_bytes(prior)
        if at_reset:
            command = b"AT^RESET\r\n"
            evidence["at_reset_write_ns"] = time.monotonic_ns()
            if os.write(fd, command) != len(command):
                raise RuntimeError("partial AT reset command")
        origin = time.monotonic_ns()
        (out / "armed").write_text(str(origin) + "\n")
        evidence["armed_monotonic_ns"] = origin
        print("FangGe P2 handshake armed", flush=True)
        deadline = origin + seconds * 1_000_000_000
        due = origin
        last_write = 0
        scan = 0
        while time.monotonic_ns() < deadline:
            wait = max(0, min(due, deadline) - time.monotonic_ns()) / 1e9
            if select.select([fd], [], [], wait)[0]:
                chunk = os.read(fd, 8192)
                if not chunk or len(raw) + len(chunk) > RX_LIMIT:
                    raise RuntimeError("UART closed or receive capture full")
                reads.append([time.monotonic_ns(), len(raw), len(chunk)])
                raw.extend(chunk)
                if writes:
                    evidence["ack"], scan = first_ack(raw, scan)
                    if evidence["ack"]:
                        break
                else:
                    scan = len(raw)
            now = time.monotonic_ns()
            if now < due or now >= deadline:
                continue
            missed = (now - due) // PERIOD
            evidence["skipped_late"] += missed
            due += (missed + 1) * PERIOD
            if now - last_write < WIRE_NS:
                evidence["skipped_close"] += 1
                continue
            if outstanding(fd):
                evidence["skipped_busy"] += 1
                continue
            when = time.monotonic_ns()
            try:
                n = os.write(fd, HELLO)
            except BlockingIOError:
                evidence["skipped_busy"] += 1
                continue
            if n != len(HELLO):
                evidence["partial_write_bytes"] = n
                raise RuntimeError("partial RomBoot request")
            last_write = time.monotonic_ns()
            writes.append([when, last_write])
    except BaseException as exc:
        evidence["error"] = str(exc) or type(exc).__name__
        raise
    finally:
        evidence["finished_monotonic_ns"] = time.monotonic_ns()
        evidence["rx_bytes"] = len(raw)
        evidence["rx_sha256"] = hashlib.sha256(raw).hexdigest()
        evidence["stock_rx_init_count"] = raw.count(b"[sample] microphone RX init")
        evidence["tx_requests"] = len(writes)
        intervals = sorted(b[0] - a[0] for a, b in zip(writes, writes[1:]))
        if intervals:
            evidence["host_tx_delta_ns"] = {"min": intervals[0], "median": intervals[len(intervals) // 2],
                                            "max": intervals[-1]}
        (out / "rx.uart").write_bytes(raw)
        (out / "times.json").write_text(json.dumps({"tx_start_end_ns": writes, "rx_time_offset_size": reads}))
        (out / "result.json").write_text(json.dumps(evidence, indent=2) + "\n")
    return evidence


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path, help="new artifact directory")
    cli.add_argument("--seconds", type=int, choices=range(1, 61), metavar="1..60", default=8)
    cli.add_argument("--at-reset", action="store_true", help="send one stock AT^RESET before the first request")
    args = cli.parse_args()
    with p2_port() as port:
        result = probe(port, args.out, args.seconds, args.at_reset)
    ack = result["ack"]
    print("RomBoot ACK:", ack, "requests:", result["tx_requests"])
    sys.exit(0 if ack and ack["result"] == 0x5a else 1)
