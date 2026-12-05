"""Cold RomBoot handshake and one stock signed Hi3372 RAM loader on FangGe P2."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from loader_download import LOADER, acknowledged, packet
from loader_upload import Line
from rom_handshake import first_ack, p2_port, probe


SIZE = 0x7800
BANNERS = (b"Loadboot Uart Init Succ!\r\n", b"Flash Init Succ!\r\n",
           b"flash chip id =0x1760C8\r\n")


def check_image(image):
    if len(image) != SIZE or hashlib.sha256(image).hexdigest() != LOADER:
        raise ValueError("expected frozen signed socmn2 loaderboot")


def ready(line, handshake, raw):
    ack, end = first_ack(raw, 0)
    if (not ack or ack != handshake.get("ack") or (ack["result"], ack["error"]) != (0x5a, 0)
            or hashlib.sha256(raw).hexdigest() != handshake.get("rx_sha256")):
        raise ValueError("missing confirmed RomBoot response in this handshake")
    # probe() may already have read part of a repeated HELLO acknowledgement.
    line.pending.extend(raw[end:])
    until = time.monotonic() + 5
    for _ in range(2048):
        char = line.take(1, max(0, until - time.monotonic()))
        if char == b"C":
            if line.pending and line.pending.strip(b"C"):
                raise ValueError("expected standalone receiver C")
            line.pending.clear()
            return
        if char == b"\xef":
            frame = char + line.take(11, max(0, until - time.monotonic()))
            if frame != bytes.fromhex(ack["frame"]):
                raise ValueError("conflicting or invalid duplicate RomBoot response")
        elif char[0] < 0xf0:
            raise ValueError("unexpected data before YMODEM receiver C")
    raise ValueError("excessive preamble before YMODEM receiver C")


def signed_loader(line, image):
    check_image(image)
    header = b"loaderboot_signed.bin\0" + hex(SIZE).encode("ascii")
    line.send(packet(0, header.ljust(128, b"\0")))
    acknowledged(line, 4)
    for offset in range(0, SIZE, 1024):
        line.send(packet(offset // 1024 + 1, image[offset:offset + 1024]))
        acknowledged(line, 4, ignore_c=offset == 0)
    line.send(b"\x04")
    end = line.take(1, 4)
    # The stock cold-window recording has two ACKs before the EOT request C.
    for _ in range(2):
        if end != b"\x06":
            break
        end = line.take(1, 4)
    if end != b"C":
        raise ValueError("missing end-of-batch request")
    line.send(packet(0, bytes(128)))
    acknowledged(line, 4)
    start = len(line.rx) - len(line.pending)
    result = line.ack(8)
    if tuple(result) != (0x5a, 0xa5):
        raise ValueError(f"unexpected final signed loader response {result!r}")
    # ack() consumed the final response and any preceding loader diagnostics.
    before_ack = line.rx[start:len(line.rx) - len(line.pending) - 12]
    pos = 0
    for banner in BANNERS:
        at = before_ack.find(banner, pos)
        if at < 0:
            raise ValueError("missing loader initialization message: " + banner.decode().strip())
        pos = at + len(banner)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="SDK loaderboot_signed.bin")
    parser.add_argument("out", type=Path, help="new private evidence directory")
    parser.add_argument("--seconds", type=int, choices=range(1, 61), metavar="1..60", default=60)
    args = parser.parse_args()
    image = args.image.read_bytes()
    check_image(image)
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    state = {"loader_sha256": LOADER, "complete": False, "nor_write_commands": 0}
    line = None
    try:
        # Retain exclusive ownership of the exact same port and powered session.
        with p2_port() as fd:
            handshake_dir = args.out / "handshake"
            handshake = probe(fd, handshake_dir, args.seconds)
            line = Line(fd)
            ready(line, handshake, (handshake_dir / "rx.uart").read_bytes())
            state["receiver_ready"] = True
            state["final_result"] = signed_loader(line, image)
            state.update(complete=True, accepted_loader_bytes=SIZE, flash_id="0x1760c8",
                         handshake_sha256=handshake["rx_sha256"])
    except Exception as exc:
        state["error"] = str(exc)
        raise
    finally:
        if line is not None:
            (args.out / "loader-rx.uart").write_bytes(line.rx)
            (args.out / "loader-tx.uart").write_bytes(line.tx)
        (args.out / "result.json").write_text(json.dumps(state, indent=2) + "\n")


if __name__ == "__main__":
    main()
