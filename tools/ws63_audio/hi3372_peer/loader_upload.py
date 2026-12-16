"""Read a fixed FangGe NOR window through the running signed loader's export protocol."""
import argparse
import binascii
import hashlib
import io
import json
import os
from pathlib import Path
import re
import select
import struct
import time

from rom_handshake import ACK, p2_port

START = 0x2d000
SPAN = 280 * 4096
CAP_SPAN = SPAN + 2 * 4096
CONFIG_SPAN = CAP_SPAN + 4096
SOURCE_SPAN = CONFIG_SPAN + 4096
CONTROLLER_SPAN = SOURCE_SPAN + 4096
MEMBER_TRACE_SPAN = CONTROLLER_SPAN + 4096
HOST_PATH_SPAN = MEMBER_TRACE_SPAN + 4096
MEDIA_SPAN = 292 * 4096
HOST_TAIL_SPAN = MEDIA_SPAN + 4096
# START and HANDOFF share the same sector-aligned export including the preserved tail.
HOST_START_SPAN = HOST_TAIL_SPAN + 4096
GROUP_INSTALL_SPAN = HOST_START_SPAN + 4096
CCM_SELECTOR_SPAN = GROUP_INSTALL_SPAN + 4096
APPLICATION_WINDOWS = (SPAN, CAP_SPAN, CONFIG_SPAN, SOURCE_SPAN, CONTROLLER_SPAN, MEMBER_TRACE_SPAN,
                       HOST_PATH_SPAN, MEDIA_SPAN, HOST_TAIL_SPAN, HOST_START_SPAN, GROUP_INSTALL_SPAN,
                       CCM_SELECTOR_SPAN)
REGIONS = {"header": (START, 4096), "fota-sector": (0x670000, 4096), "app-span": (START, SPAN),
           "capability-extra": (START + SPAN, CAP_SPAN - SPAN), "capability-span": (START, CAP_SPAN),
           "configure-extra": (START + CAP_SPAN, CONFIG_SPAN - CAP_SPAN), "configure-span": (START, CONFIG_SPAN),
           "source-extra": (START + CONFIG_SPAN, SOURCE_SPAN - CONFIG_SPAN), "source-span": (START, SOURCE_SPAN),
           "controller-extra": (START + SOURCE_SPAN, CONTROLLER_SPAN - SOURCE_SPAN),
           "controller-span": (START, CONTROLLER_SPAN),
           "member-trace-extra": (START + CONTROLLER_SPAN, 4096),
           "member-trace-span": (START, MEMBER_TRACE_SPAN),
           "host-path-extra": (START + MEMBER_TRACE_SPAN, 4096),
           "host-path-span": (START, HOST_PATH_SPAN),
           "media-extra": (START + HOST_PATH_SPAN, MEDIA_SPAN - HOST_PATH_SPAN),
           "media-span": (START, MEDIA_SPAN),
           "host-tail-extra": (START + MEDIA_SPAN, HOST_TAIL_SPAN - MEDIA_SPAN),
           "host-tail-span": (START, HOST_TAIL_SPAN),
           "host-start-extra": (START + HOST_TAIL_SPAN, HOST_START_SPAN - HOST_TAIL_SPAN),
           "host-start-span": (START, HOST_START_SPAN),
           "group-install-extra": (START + HOST_START_SPAN, 4096),
           "group-install-span": (START, GROUP_INSTALL_SPAN),
           "ccm-selector-extra": (START + GROUP_INSTALL_SPAN, CCM_SELECTOR_SPAN - GROUP_INSTALL_SPAN),
           "ccm-selector-span": (START, CCM_SELECTOR_SPAN)}
WIRE_BASE = 0x70000000
SOH = 1
BLOCKS = {1: 128, 2: 1024, 0xa: 2048, 0xb: 4096, 0xc: 8192}
MAX_TRAFFIC = 16 * 1024 * 1024


class Line:
    def __init__(self, fd):
        self.fd = fd
        self.rx = bytearray()
        self.tx = bytearray()
        self.pending = bytearray()

    def send(self, data):
        if len(self.tx) + len(data) > MAX_TRAFFIC:
            raise ValueError("transmit capture full")
        end = time.monotonic() + 3
        while data:
            if not select.select([], [self.fd], [], max(0, end - time.monotonic()))[1]:
                raise TimeoutError("UART send timeout")
            n = os.write(self.fd, data)
            if not n:
                raise IOError("UART closed")
            self.tx.extend(data[:n])
            data = data[n:]

    def take(self, n, seconds=3):
        end = time.monotonic() + seconds
        while len(self.pending) < n:
            if not select.select([self.fd], [], [], max(0, end - time.monotonic()))[0]:
                raise TimeoutError(f"UART timed out with {len(self.pending)}/{n} bytes")
            data = os.read(self.fd, 8192)
            if not data or len(self.rx) + len(data) > MAX_TRAFFIC:
                raise IOError("UART closed or capture full")
            self.rx.extend(data)
            self.pending.extend(data)
        data = bytes(self.pending[:n])
        del self.pending[:n]
        return data

    def ack(self, seconds=3):
        end = time.monotonic() + seconds
        prefix = bytearray()
        for _ in range(8192):
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            prefix.extend(self.take(1, remaining))
            if prefix.endswith(ACK):
                body = self.take(4, max(0, end - time.monotonic()))
                if binascii.crc_hqx(ACK + body[:2], 0) != int.from_bytes(body[2:], "little"):
                    raise ValueError("invalid loader ACK CRC")
                return body[0], body[1]
        raise ValueError("no complete SEBOOT ACK")

    def quiet(self):
        # Preserve unsolicited loader banner or stale input separately. No control commands.
        if self.pending:
            raise ValueError("unconsumed loader input from prior transaction")
        prior = bytearray()
        while select.select([self.fd], [], [], 0)[0]:
            msg = os.read(self.fd, 4096)
            if not msg or len(prior) + len(msg) > 8192:
                raise IOError("UART closed or stale data limit")
            prior.extend(msg)
        return bytes(prior)


def command(address, size):
    if (address, size) not in REGIONS.values():
        raise ValueError("outside frozen FangGe export selection")
    # BurnTool Channel.h SEBOOT_UPLOAD_DATA: size in bytes, then the XIP address.
    header = struct.pack("<IHBBII", 0xdeadbeef, 18, 0xb4, 0x4b, size, WIRE_BASE + address)
    return header + struct.pack("<H", binascii.crc_hqx(header, 0))


def block(line, flag, seq):
    size = BLOCKS.get(flag)
    if size is None:
        raise ValueError(f"unrecognised YMODEM block flag {flag:#x}")
    header = line.take(2)
    if header != bytes([seq & 255, ~seq & 255]):
        raise ValueError(f"unexpected YMODEM sequence {header.hex()} (wanted {seq & 255})")
    payload = line.take(size)
    if int.from_bytes(line.take(2), "big") != binascii.crc_hqx(payload, 0):
        raise ValueError("invalid YMODEM data CRC")
    return payload


def check_ack(line):
    code, detail = line.ack()
    if code != 0x5a:
        raise ValueError(f"loader rejected operation: {code:#x}/{detail:#x}")


def upload(line, address, size):
    line.send(command(address, size))
    check_ack(line)
    line.send(b"C")
    if line.take(1) != b"\x01":
        raise ValueError("expected upload filename header")
    meta = block(line, SOH, 0)
    name, length, *_ = meta.split(b"\0")
    if name != b"upload.bin" or not re.fullmatch(rb"(?:0[xX][0-9a-fA-F]+|[0-9]+)", length):
        raise ValueError("unrecognised loader filename or length")
    if int(length, 16 if length.lower().startswith(b"0x") else 10) != size:
        raise ValueError("loader reported unexpected file length")
    line.send(b"\x06C")
    received = bytearray()
    seq = 1
    while len(received) < size:
        payload = block(line, line.take(1)[0], seq)
        received.extend(payload[:size - len(received)])
        seq += 1
        line.send(b"\x06")
    if line.take(1) != b"\x04":
        raise ValueError("expected EOT after requested bytes")
    line.send(b"C")
    # The SDK terminates export with an empty NUL filename. The unused bytes
    # after it are padding and can be nonzero; the CRC covers all 128 bytes.
    if line.take(1) != b"\x01" or block(line, SOH, 0)[0] != 0:
        raise ValueError("expected verified YMODEM terminator with empty filename")
    line.send(b"\x06")
    check_ack(line)
    return bytes(received)


def verify_export(path, address, size):
    """Verify a saved standalone B4 export and replay its complete control/data frames offline."""
    if path.name != "flash.bin":
        raise ValueError("expected a loader B4 flash.bin and its original capture")
    record = json.loads(path.with_name("result.json").read_text())
    if ((record["offset"], record["size"], record["xip_address"]) != (address, size, WIRE_BASE + address)
            or record["matches"] is not True or record["flash_bytes_written"] != 0 or record.get("error")):
        raise ValueError("unsuccessful or wrong-region B4 capture")
    rx = io.BytesIO(path.with_name("rx.uart").read_bytes())
    tx = io.BytesIO(path.with_name("tx.uart").read_bytes())

    class Playback:
        ack = Line.ack

        def send(self, data):
            if tx.read(len(data)) != data:
                raise ValueError("B4 capture sent different control bytes")

        def take(self, n, seconds=3):
            data = rx.read(n)
            if len(data) != n:
                raise ValueError("short B4 response capture")
            return data

    actual = upload(Playback(), address, size)
    digest = hashlib.sha256(actual).hexdigest()
    if tx.read(1) or record["actual_sha256"] != digest or path.read_bytes() != actual:
        raise ValueError("B4 raw capture differs from the saved export")
    return actual


def run(args):
    address, size = REGIONS[args.region]
    expected = args.expected.read_bytes()
    if len(expected) != size:
        raise ValueError("reference must be the exact requested length")
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {"offset": address, "xip_address": WIRE_BASE + address, "size": size,
              "reference": str(args.expected), "reference_sha256": hashlib.sha256(expected).hexdigest(),
              "flash_bytes_written": 0, "matches": False}
    with p2_port() as fd:
        line = Line(fd)
        try:
            (args.out / "pre-command.uart").write_bytes(line.quiet())
            actual = upload(line, address, size)
            (args.out / "flash.bin").write_bytes(actual)
            report.update(actual_sha256=hashlib.sha256(actual).hexdigest(), matches=(actual == expected))
            if actual != expected:
                raise ValueError("export differs from reference")
        except BaseException as error:
            report["error"] = str(error) or type(error).__name__
            raise
        finally:
            (args.out / "rx.uart").write_bytes(line.rx)
            (args.out / "tx.uart").write_bytes(line.tx)
            (args.out / "result.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("region", choices=REGIONS)
    p.add_argument("expected", type=Path, help="verified exact bytes for this fixed window")
    p.add_argument("out", type=Path, help="a new artifact directory")
    run(p.parse_args())
