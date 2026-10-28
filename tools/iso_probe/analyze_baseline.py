#!/usr/bin/env python3
"""Check recorded dual_baseline evidence; this does not access hardware."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def connection_closures(links):
    """Pair this run's observed UP states with their subsequent local/remote DOWN.

    A failed initiation can emit DOWN without UP. Lifetime up==down is therefore
    not a valid closure predicate after an earlier failed connection attempt.
    """
    starts = {}
    for index, link in enumerate(links):
        if link[0] == '1':
            starts.setdefault(int(link[1]), (index, link))
    records = []
    for up, (index, start) in starts.items():
        close = None
        for later in links[index + 1:]:
            if int(later[1]) != up:
                break
            if later[0] == '0':
                close = later
                break
        valid = bool(close and int(close[2]) == int(start[2]) + 1 and
                     close[3] in ('0x10', '0x11') and close[4] == start[4])
        records.append(dict(up_count=up, down_at_up=int(start[2]),
                            closing_state=close, matched=valid))
    passed = (len(records) == 2 and records[1]['up_count'] == records[0]['up_count'] + 1
              and all(r['matched'] for r in records) and bool(links) and links[-1][0] == '0'
              and records[1]['down_at_up'] == int(records[0]['closing_state'][2])
              and links[-1][2] == records[1]['closing_state'][2]
              and {r['closing_state'][3] for r in records} == {'0x10', '0x11'})
    return passed, records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    args = parser.parse_args()
    out = ROOT / "artifacts/ws63-iso" / args.name
    logs = {p.stem.split('.')[0]: p.read_text(errors="replace") for p in out.glob("*.uart.bin")}
    result = {}
    for sn, data in logs.items():
        peer = "23121305" if sn == "23121301" else "23121301"
        sent = re.findall(r"TX sequence=(\d+) addr=([0-9a-f:]+)", logs[peer])
        received = re.findall(r"RX addr=([0-9a-f:]+) length=14 status=0 rssi=-?\d+ match=1 seq_hex=([0-9a-f]+)", data)
        expected = {(address, f"{int(seq) & 0xffff:04x}".encode().hex()) for seq, address in sent}
        matched = set(received)
        reports = [dict(reports=int(n), matches=int(m)) for n, m in
                   re.findall(r"SCAN reports=(\d+) matches=(\d+)", data)]
        blocks = data.split("[ISO] ID=")[1:]
        counts = [dict((int(i), int(n)) for i, n in re.findall(r"IRQ id=(\d+) count=(\d+)", b))
                  for b in blocks[-2:]]
        links = re.findall(r"LINK connected=(\d+) id=\d+ up=(\d+) down=(\d+) reason=(0x[0-9a-f]+) peer=([0-9a-f:]+)", data)
        closed, closures = connection_closures(links)
        checks = {
            "two_scans_have_matches": len(reports) == 2 and all(r["matches"] > 0 for r in reports),
            "peer_sequences_match": len(expected) == 2 and expected <= matched and matched <= expected,
            "scan_start_stop_ok": data.count("SCAN start_cb=1 status=0x0") == 2 and
                data.count("SCAN stop_request=0x0 callback=1 status=0x0") == 2,
            "announce_start_stop_ok": data.count("BASELINE start_cb=1 status=0x0") == 2 and
                data.count("BASELINE stop_request=0x0 callback=1 status=0x0") == 2,
            "two_new_connections_established": len({int(v[1]) for v in links if v[0] == "1"}) == 2,
            "both_connections_closed": closed,
            "resource_rounds_released": len(re.findall(r"RESOURCE .*?status=0x0 id=0x[0-9a-f]+ released=1", data)) == 6,
            "idle_irq_unchanged": len(counts) == 2 and bool(counts[0]) and counts[0] == counts[1],
            "no_fault": "Load access fault" not in data and "APP|exception:" not in data,
        }
        result[sn] = {"checks": checks, "pass": all(checks.values()), "scans": reports,
                      "matched_sequences": sorted(matched), "final_link": links[-1] if links else None,
                      "connection_closures": closures,
                      "idle_irq": counts, "listen_stop_status": re.findall(r"LISTEN stop=(0x[0-9a-f]+)", data)}
    passed = len(result) == 2 and all(r["pass"] for r in result.values())
    record = {"pass": passed, "boards": result,
              "caveat": "LISTEN stop may return STATUS_ERR after connection already ended. Ordinary SLE only; not ISO evidence."}
    (out / "observations.json").write_text(json.dumps(record, indent=2) + "\n")
    (out / "independent-analyzer.py").write_bytes(Path(__file__).read_bytes())
    print(json.dumps(record, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
