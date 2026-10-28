#!/usr/bin/env python3
"""Exercise ordinary SLE in both directions; retain raw UART and host timeline."""
import argparse
import json
from pathlib import Path
import time
import serial

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name", help="New evidence directory under artifacts/ws63-iso")
    parser.add_argument("--connect", action="store_true", help="Also test bounded ordinary connections (r3 firmware)")
    parser.add_argument("--node-addresses", action="store_true", help="Set distinct test addresses (r4 firmware)")
    args = parser.parse_args()
    if Path(args.name).name != args.name:
        parser.error("name must be one directory component")
    out = ROOT / "artifacts/ws63-iso" / args.name
    out.mkdir(exist_ok=False)
    devices = json.loads((ROOT / "artifacts/ws63-iso/initial/devices.json").read_text())
    ports, logs, received, timeline = {}, {}, {}, []
    start = time.monotonic()

    def collect(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for sn, port in ports.items():
                data = port.read(16384)
                if data:
                    logs[sn].write(data)
                    logs[sn].flush()
                    received[sn].extend(data)
                    if b"Load access fault" in received[sn] or b"APP|exception:" in received[sn]:
                        raise RuntimeError(f"Board exception on {sn}; cancelling remaining tests")
            time.sleep(0.01)

    def send(sn, command):
        timeline.append({"seconds": time.monotonic() - start, "serial": sn, "command": command})
        print(sn, command, flush=True)
        ports[sn].write(f"AT+{command}\r\n".encode())
        ports[sn].flush()

    def wait_done(sn, command_id, offset, timeout):
        marker = f"[ISO] COMMAND {command_id} DONE".encode()
        end = time.monotonic() + timeout
        while marker not in received[sn][offset:]:
            if time.monotonic() > end:
                raise RuntimeError(f"Command {command_id} timed out on {sn}")
            collect(0.1)
        collect(0.3)

    try:
        for sn, device in devices.items():
            ports[sn] = serial.Serial(device["uart"], 115200, timeout=0, exclusive=True)
            logs[sn] = (out / f"{sn}.uart.bin").open("xb")
            received[sn] = bytearray()
        collect(1)
        if args.node_addresses:
            for index, sn in enumerate(ports, 1):
                offset = len(received[sn])
                send(sn, f"ISONODE{index}")
                wait_done(sn, 8 + index, offset, 8)
                if b"set_addr=0x0" not in received[sn][offset:]:
                    raise RuntimeError(f"Setting node address failed on {sn}")
        for sn in ports:
            offset = len(received[sn])
            send(sn, "ISOSTAT")
            wait_done(sn, 1, offset, 8)
            if b"ready=1 enable_status=0x0" not in received[sn][offset:]:
                raise RuntimeError(f"SLE is not ready on {sn}")
        ids = list(ports)
        for rx, tx in (ids, ids[::-1]):
            for _ in range(2):
                scan_offset = len(received[rx])
                send(rx, "ISOSCAN")
                collect(1)
                tx_offset = len(received[tx])
                send(tx, "ISOBASE")
                wait_done(tx, 2, tx_offset, 20)
                wait_done(rx, 6, scan_offset, 20)
                collect(1)
        if args.connect:
            for server, client in (ids, ids[::-1]):
                server_offset = len(received[server])
                send(server, "ISOLISTEN")
                collect(1)
                client_offset = len(received[client])
                send(client, "ISOCONNECT")
                wait_done(client, 8, client_offset, 25)
                wait_done(server, 7, server_offset, 30)
                collect(1)
        for sn in ports:
            offset = len(received[sn])
            send(sn, "ISORES")
            wait_done(sn, 5, offset, 8)
            send(sn, "ISOSTAT")
        collect(2)
        collect(10)
        for sn in ports:
            offset = len(received[sn])
            send(sn, "ISOSTAT")
            wait_done(sn, 1, offset, 8)
    finally:
        (out / "timeline.json").write_text(json.dumps(timeline, indent=2) + "\n")
        for log in logs.values():
            log.close()
        for port in ports.values():
            port.close()
    print(out)


if __name__ == "__main__":
    main()
