"""Compare a native Hi3372 scan callback with the coupled WS63's own UART record."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from read_record import decode, public_information

LOCAL = re.compile(rb"^\[AUDIODISC\] LOCAL type=(\d+) address=([0-9a-f]{12}) "
                   rb"announce=([0-9a-f]+) response=([0-9a-f]*) irq=0\r?$", re.M)


def compare(uart, observation, snapshot, *, expected_address="026300000002"):
    scan = decode(snapshot)
    if scan["header"]["version"] != 2:
        raise ValueError("native seek callback snapshot v2 required")
    if observation.get("serial") != "23121309" or observation.get("boot_count") != 1:
        raise ValueError("one completed coupled WS63 capture required")
    if hashlib.sha256(uart).hexdigest() != observation.get("uart_sha256"):
        raise ValueError("announcer UART hash mismatch")
    start = observation["reset_boundary"]["offset"]
    if not 0 <= start < len(uart):
        raise ValueError("invalid announcer reset boundary")
    matches = LOCAL.findall(uart[start:])
    result = dict(scope="standard discovery only", source_record_count=len(matches),
                  scan_started=scan["scan_started_callback"], scan_stopped=scan["scan_stopped_callback"],
                  scan_reports=scan["header"]["reports"], overflow=scan["header"]["overflow"],
                  invalid=scan["header"]["invalid"], same_announce_slots=[], same_response_slots=[])
    if len(matches) != 1:
        result["verdict"] = "missing or ambiguous announcer record"
        return result
    addr_type, addr, announce, response = matches[0]
    result["source_address_sdk"] = addr.decode()
    info = public_information([bytes.fromhex(v.decode()) for v in (announce, response)])
    result["public_information"] = info
    if (int(addr_type) != 0 or addr.decode() != expected_address or
            not {0x0605, 0x0606}.issubset(info["services"]) or info.get("streams") != (1, 1, 1)):
        result["verdict"] = "advertiser differs from the frozen audio endpoint"
        return result
    for row in scan["reports"]:
        if (row["address_type"] == int(addr_type) and row["address_sdk"] == addr.decode()
                and row["data_status"] == 0):
            if row["raw"] == announce.decode():
                result["same_announce_slots"].append(row["slot"])
            if response and row["raw"] == response.decode():
                result["same_response_slots"].append(row["slot"])
    completed = (observation.get("start_seen") and scan["completed"] and scan["stack_enabled_callback"] and scan["scan_requests_accepted"]
                 and scan["scan_started_callback"] and scan["scan_stopped_callback"]
                 and scan["callbacks_accounted"] and not result["invalid"] and not result["overflow"])
    result["verdict"] = ("incomplete scan evidence" if not completed else
                         "matching standard announcement observed" if result["same_announce_slots"] else
                         "no matching complete advertisement reported")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observation", type=Path, help="observe_309 output directory")
    parser.add_argument("snapshot", type=Path, help="native seek v2 RAM snapshot")
    args = parser.parse_args()
    capture = json.loads((args.observation / "result.json").read_text())
    result = compare((args.observation / "23121309.uart.bin").read_bytes(), capture, args.snapshot.read_bytes())
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["verdict"] == "matching standard announcement observed" else 1)
