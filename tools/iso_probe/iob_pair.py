#!/usr/bin/env python3
"""Run a bounded, paired, ACB-clock-derived, IOB candidate experiment."""
import argparse
import json
import re
from pathlib import Path
import subprocess
import time
import serial

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--firmware", default="r15")
    parser.add_argument("--stream", action="store_true", help="16 sequence-tagged packets spaced500ms")
    parser.add_argument("--master", choices=["23121301", "23121305"], default="23121301")
    parser.add_argument("--wide", action="store_true", help="Fixed1000us T window, disables native first-RX transition; comparison only")
    parser.add_argument("--center", action="store_true", help="Advance native80us T window by40us at first RX; comparison only")
    parser.add_argument("--appwide", action="store_true", help="Formal task callback and CRC32; firmware-defined packet count, no payload snapshots")
    parser.add_argument("--apptrack", action="store_true", help="Formal task callback plus continuous receive-window timing candidate")
    parser.add_argument("--appnarrow", action="store_true", help="500us tracking window plus coherent hardware clock-offset update")
    parser.add_argument("--apprecover", action="store_true", help="500us tracking with actual1500us receive-window phase error until lost-state recovery")
    parser.add_argument("--appoverflow", action="store_true", help="Deliberately slow application callback to exercise bounded queue overflow/reclamation")
    parser.add_argument("--business", choices=["length", "wide", "sensor", "burst", "sustain", "recover", "overflow", "fragment", "rtt", "burstpaced", "stale", "wrap"], help="Full-byte formal business callback tests")
    parser.add_argument("--retain-failure-state", action="store_true", help="Keep failed hardware state for halted ABI inspection; requires explicit subsequent reset/recovery")
    args = parser.parse_args()
    if args.business:
        args.appwide = True
        args.appnarrow = args.business != "wide"
    if args.apprecover and args.appoverflow:
        parser.error("recovery and overflow are separate experiments")
    if args.apprecover or args.appoverflow:
        args.appnarrow = True
    if args.appnarrow:
        args.apptrack = True
    if args.apptrack:
        args.appwide = True
    if args.appwide:
        args.stream = True
        args.wide = True
    if args.center and (not args.stream or args.wide):
        parser.error("--center requires --stream and excludes --wide")
    if args.wide and not args.stream:
        parser.error("--wide requires --stream")
    if Path(args.name).name != args.name:
        parser.error("name must be one directory component")
    out = ROOT / "artifacts/ws63-iso" / args.name
    out.mkdir(exist_ok=False)
    (out / "host-script.py").write_bytes(Path(__file__).read_bytes())
    timeline = []
    started = time.monotonic()
    mapping = json.loads((ROOT / "artifacts/ws63-iso/initial/devices.json").read_text())
    ports, logs, data = {}, {}, {}
    need_reset = False

    def collect(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for sn, port in ports.items():
                chunk = port.read(16384)
                if chunk:
                    logs[sn].write(chunk)
                    logs[sn].flush()
                    data[sn].extend(chunk)
                    if b"Load access fault" in data[sn] or b"APP|exception:" in data[sn]:
                        raise RuntimeError(f"Board fault on {sn}")
            time.sleep(0.01)

    def send(sn, command):
        offset = len(data[sn])
        timeline.append({"seconds": time.monotonic()-started, "serial": sn, "command": command})
        ports[sn].write(f"AT+{command}\r\n".encode())
        ports[sn].flush()
        print(sn, command, flush=True)
        return offset

    def done(sn, index, offset, timeout=20):
        end = time.monotonic() + timeout
        while f"[ISO] COMMAND {index} DONE".encode() not in data[sn][offset:]:
            if time.monotonic() > end:
                raise RuntimeError(f"Command {index} timeout on {sn}")
            collect(0.1)
        collect(0.3)
        return bytes(data[sn][offset:])

    target = args.master
    peer = "23121305" if target == "23121301" else "23121301"
    result = {"master": target, "slave": peer}
    try:
        for sn, device in mapping.items():
            ports[sn] = serial.Serial(device["uart"], 115200, timeout=0, exclusive=True)
            logs[sn] = (out / f"{sn}.uart.bin").open("xb")
            data[sn] = bytearray()
        collect(0.5)
        for index, sn in enumerate(ports, 1):
            offset = send(sn, f"ISONODE{index}")
            response = done(sn, 8 + index, offset)
            if b"set_addr=0x0" not in response:
                raise RuntimeError("Node address not set")
        for sn in ports:
            offset = send(sn, "ISOSTAT")
            response = done(sn, 1, offset)
            if f"fedora-{args.firmware}-".encode() not in response or b"ready=1 enable_status=0x0" not in response:
                raise RuntimeError(f"Expected ready {args.firmware} firmware on {sn}")
        scan = send(target, "ISOSCAN")
        collect(1)
        tx = send(peer, "ISOBASE")
        done(peer, 2, tx)
        response = done(target, 6, scan)
        if b"match=1" not in response:
            raise RuntimeError("Ordinary peer scan failed")
        need_reset = True
        listen = send(peer, "ISOLISTEN")
        collect(1)
        connect = send(target, "ISOCONNECT")
        g_response = done(target, 8, connect, 25)
        t_response = done(peer, 7, listen, 25)
        prefixes = {}
        for sn, response, role in [(target, g_response, 0), (peer, t_response, 1)]:
            if b"LINK connected=1" not in response or f"role={role} ready={role}".encode() not in response:
                raise RuntimeError(f"ACB role/clock setup failed on {sn}")
            fields = re.findall(rb"ACB_CFG word=(\d+) values=([0-9a-f]+),([0-9a-f]+),([0-9a-f]+)", response)
            words = []
            for pos, a, b, c in fields:
                if int(pos) == 0:
                    words = []
                words.extend([int(a, 16), int(b, 16), int(c, 16)])
                if len(words) == 21:
                    prefixes[sn] = b"".join(v.to_bytes(4, "little") for v in words[:15])
            if sn not in prefixes:
                raise RuntimeError(f"No complete ACB config on {sn}")
        if prefixes[target] != prefixes[peer]:
            raise RuntimeError("ACB first60 bytes differ between peers")
        (out / "shared-prefix.bin").write_bytes(prefixes[target])
        prep = {}
        # Read master last so its time estimate is freshest.
        for sn in [peer, target]:
            offset = send(sn, "ISOPREP")
            response = done(sn, 12, offset)
            m = re.search(rb"PAIR_PREP valid=1 role=(\d+) capture=(\d+) current_capture=(\d+) connected=0 local_now=(\d+) master_now=(\d+) age=(\d+) delta=(\d+) fine=(\d+)", response)
            if not m:
                raise RuntimeError(f"PAIR_PREP failed on {sn}")
            prep[sn] = dict(zip(["role", "capture", "current_capture", "local_now", "master_now", "age", "delta", "fine"], map(int, m.groups())))
            if prep[sn]["capture"] != prep[sn]["current_capture"] or prep[sn]["age"] > 64000:
                raise RuntimeError("Stale synchronization capture")
        anchor = (prep[target]["master_now"] + 16000) & 0x3fffffff
        result.update(preparation=prep, master_anchor=anchor, expected_firmware=args.firmware)
        command = "ISOCENTER" if args.center else ("ISOWIDE" if args.wide else ("ISOSTREAM" if args.stream else "ISOPAIR"))
        if args.appwide:
            command = "ISOAPPNARROW" if args.appnarrow else ("ISOAPPTRACK" if args.apptrack else "ISOAPPWIDE")
        if args.apprecover:
            command = "ISOAPPRECOVER"
        if args.appoverflow:
            command = "ISOAPPOVERFLOW"
        if args.business:
            command = "ISOBIZ" + args.business.upper()
        result["business_mode"] = args.business
        command_id = {"ISOPAIR":13,"ISOSTREAM":14,"ISOWIDE":15,"ISOCENTER":16,"ISOAPPWIDE":20,
                      "ISOAPPTRACK":21,"ISOAPPNARROW":22,"ISOAPPRECOVER":23,"ISOAPPOVERFLOW":24,"ISOBIZLENGTH":25,"ISOBIZWIDE":26,"ISOBIZSENSOR":27,"ISOBIZBURST":28,"ISOBIZSUSTAIN":29,
                      "ISOBIZRECOVER":30,"ISOBIZOVERFLOW":31,"ISOBIZFRAGMENT":32,"ISOBIZRTT":33,"ISOBIZBURSTPACED":34,"ISOBIZSTALE":35,"ISOBIZWRAP":36}[command]
        result["application_recovery"] = args.apprecover
        result["application_overflow"] = args.appoverflow
        result["application_narrow"] = args.appnarrow
        result["application_tracking"] = args.apptrack
        result["application_delivery"] = args.appwide
        result["center_first_window"] = args.center
        result["wide_fixed"] = args.wide and not args.apptrack
        result["stream"] = args.stream
        offsets = {sn: send(sn, f"{command}={anchor}") for sn in ports}
        result["boards"] = {}
        for sn in ports:
            response = done(sn, command_id, offsets[sn], 850 if args.business == "wrap" else 150 if args.business else 40)
            (out / f"{sn}.candidate.txt").write_bytes(response)
            counts = re.findall(rb"IOB_NATIVE_RX noerr=(\d+) syncerr=(\d+) othererr=(\d+)", response)
            result["boards"][sn] = {
                "start_zero": b"IOB_CANDIDATE start=0 " in response,
                "released": b"IOB_CANDIDATE released=1 " in response,
                "reset_required": b"reset_required=0" not in response,
                "native_rx": [dict(zip(["noerr", "syncerr", "othererr"], map(int, v))) for v in counts],
                "callbacks": {int(i): int(n) for i, n in re.findall(rb"IOB_CALLBACK event=(\d+) count=(\d+)", response)},
                "rx_raw_status": [int(v, 16) for v in re.findall(rb"IOB_RX_RAW .*?status=([0-9a-f]+)", response)]}
            board = result["boards"][sn]
            hardware = []
            for stage, pending, programmed, head, pd, sed in re.findall(rb"IOB_HW stage=(\d+) pending=(\d+) programmed=(\d+) txhead=([0-9a-f]+) txpd=([0-9a-f]+) sed=([0-9a-f]+)", response):
                raw_sed, raw_pd = bytes.fromhex(sed.decode()), bytes.fromhex(pd.decode())
                u16 = lambda data, pos: int.from_bytes(data[pos:pos+2], "little")
                hardware.append({"stage": int(stage), "pending": int(pending), "programmed": int(programmed),
                    "txhead": int(head,16), "txpd": pd.decode(), "sed": sed.decode(),
                    "tx_length": u16(raw_pd,24)&0x7ff, "rx_window_word": u16(raw_sed,20),
                    "rx_window_low14": u16(raw_sed,20)&0x3fff, "fine_word": u16(raw_sed,2),
                    "sync_word": u16(raw_sed,82), "role_mode": u16(raw_sed,0)&31})
            board["hardware"] = hardware
            board["rx_anomalies"] = [{"index": int(i), "status": int(st,16), "length": int(n), "data": raw.decode(), "descriptor": desc.decode()}
                for i,st,n,raw,desc in re.findall(rb"IOB_RX_ANOMALY index=(\d+) status=([0-9a-f]+) raw_length=(\d+) data=([0-9a-f]+) desc=([0-9a-f]+)", response)]
            board["center_line"] = [v.decode() for v in re.findall(rb"IOB_CENTER [^\r\n]+", response)]
            board["content_line"] = [v.decode() for v in re.findall(rb"IOB_RX_CONTENT [^\r\n]+", response)]
            board["sync_line"] = [v.decode() for v in re.findall(rb"IOB_SYNC [^\r\n]+", response)]
            board["payload_queued"] = b"IOB_TX queued=1 length=16 " in response
            pools = re.search(rb"IOB_POOL buffers_before=(\d+) after=(\d+) descriptors_before=(\d+) after=(\d+)", response)
            board["pools"] = list(map(int, pools.groups())) if pools else None
            board["pools_restored"] = bool(pools and board["pools"][0] == board["pools"][1] and board["pools"][2] == board["pools"][3])
            samples = re.search(rb"IOB_RX_SAMPLES good=(\d+) syncerr=(\d+) othererr=(\d+)", response)
            board["rx_samples"] = dict(zip(["good", "syncerr", "othererr"], map(int, samples.groups()))) if samples else None
            good = re.findall(rb"IOB_RX_GOOD index=(\d+) raw_length=(\d+) data=([0-9a-f]+)", response)
            board["rx_good"] = [{"index": int(i), "length": int(n), "data": raw.decode()} for i, n, raw in good]
            remote_role = 1 if sn == target else 0
            sequences = range(1, 17) if args.stream else range(1, 2)
            expected = {seq: b"IOBP" + bytes([remote_role, 0xa5, 0x5a, seq]) + anchor.to_bytes(4, "little") + bytes.fromhex("10203040") for seq in sequences}
            board["expected_peer_payloads"] = {seq: raw.hex() for seq,raw in expected.items()}
            board["matched_sequences"] = sorted(seq for seq, packet in expected.items()
                if any(v["length"] == 16 and bytes.fromhex(v["data"])[:16] == packet for v in board["rx_good"]))
            board["peer_payload_matches"] = len(board["matched_sequences"])
            board["stream_tx"] = [{"sequence": int(seq), "queued": int(q), "clock": int(t)} for seq,q,t in re.findall(rb"IOB_STREAM_TX sequence=(\d+) queued=(-?\d+) clock=(\d+)", response)]
            board["rx_times"] = {int(i): int(t) for i,t in re.findall(rb"IOB_RX_TIME index=(\d+) clock=(\d+)", response)}
            board["rx_descriptors"] = []
            for index,raw in re.findall(rb"IOB_RX_DESC index=(\d+) data=([0-9a-f]+)", response):
                desc = bytes.fromhex(raw.decode())
                u16 = lambda pos: int.from_bytes(desc[pos:pos+2], "little")
                board["rx_descriptors"].append({"index": int(index), "data": raw.decode(),
                    "coarse": u16(18) | ((u16(20)&0x3fff)<<16), "fine": 125-(u16(16)&0x3ff), "status": u16(2)})
            board["all_sequences_received"] = board["matched_sequences"] == list(sequences)

        need_reset = not all(v["start_zero"] and v["released"] and not v["reset_required"] for v in result["boards"].values())
        result["lifecycle_pass"] = not need_reset
        result["bidirectional_raw_payload_match"] = all(v["peer_payload_matches"] > 0 for v in result["boards"].values())
        result["all_sequences_bidirectional"] = all(v["all_sequences_received"] for v in result["boards"].values())
        result["limit"] = "Queue acceptance is not transmission; native-accepted RX plus matching remote role/anchor payload is required. Native host delivery remains unimplemented."
        if args.appwide:
            result["limit"] = "Formal task-context adapter; independent application analyzer is authoritative. Synchronization tracking/recovery/overflow acceptance requires the corresponding per-run evidence."
            result["legacy_snapshot_fields_not_application_acceptance"] = True
        collect(1)
        print(json.dumps({"name": args.name, "lifecycle_pass": result["lifecycle_pass"],
            "all_sequences_bidirectional": result["all_sequences_bidirectional"],
            "boards": {sn: {key:b[key] for key in ("matched_sequences", "rx_samples", "content_line", "center_line", "pools_restored")} for sn,b in result["boards"].items()}}, indent=2), flush=True)
    except Exception as error:
        result["error"] = repr(error)
        print(result["error"], flush=True)
    finally:
        for port in ports.values():
            port.close()
        for log in logs.values():
            log.close()
        result["reset_performed"] = need_reset and not args.retain_failure_state
        result["failure_state_retained"] = need_reset and args.retain_failure_state
        if need_reset and not args.retain_failure_state:
            for sn in mapping:
                reset = subprocess.run(["python3", str(ROOT / "tools/iso_probe/reset_pin.py"),
                                        sn, str(out / f"recovery-reset-{sn}")],
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
                (out / f"recovery-console-{sn}.log").write_bytes(reset.stdout)
                result[f"reset_exit_{sn}"] = reset.returncode
        (out / "timeline.json").write_text(json.dumps(timeline, indent=2) + "\n")
        (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    if args.business:
        from analyze_iob_business import analyze
        return 0 if analyze(args.name) and not need_reset else 1
    if args.appwide:
        from analyze_iob_app import analyze
        return 0 if analyze(args.name) and not need_reset else 1
    return 0 if result.get("lifecycle_pass") and not need_reset else 1


if __name__ == "__main__":
    raise SystemExit(main())
