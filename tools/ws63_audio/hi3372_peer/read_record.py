"""Decode a completed or partial Hi3372 discovery RAM snapshot. Reads local files only."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from discovery_evidence import public_information

HEADER = "magic version size phase role_rc init_rc callback_rc enable_rc stack_events stack_state at_register start stop states state reports count duplicate overflow invalid listening copying used".split()
HEADER_V2 = HEADER.copy()
HEADER_V2[4:7] = ["device_cb_rc", "discovery_cb_rc", "param_rc"]
HEADER_V2 += ["disable_events", "disable_result", "power_events", "power_result"]
ROWS = 8
ROW_SIZE = 268
SIZE = 4 * len(HEADER) + ROWS * ROW_SIZE


def decode(raw):
    if len(raw) < 12:
        raise ValueError("short discovery header")
    magic, version, size = struct.unpack_from("<3I", raw)
    if magic != 0x374D4350 or version not in (1, 2):
        raise ValueError("unknown discovery snapshot")
    fields = HEADER if version == 1 else HEADER_V2
    if len(raw) != size or size != 4 * len(fields) + ROWS * ROW_SIZE:
        raise ValueError("discovery snapshot length disagrees with ABI")
    h = dict(zip(fields, struct.unpack_from(f"<{len(fields)}I", raw)))
    if h["count"] > ROWS or h["phase"] > 4:
        raise ValueError("invalid record dimensions or phase")
    rows = []
    for i in range(h["count"]):
        p = 4 * len(fields) + i * ROW_SIZE
        addr_type, addr, event, rssi, length = struct.unpack_from("<B6sBb1xH", raw, p)
        if not 1 <= length <= 255:
            raise ValueError(f"invalid published length in slot {i}")
        body = raw[p + 12:p + 12 + length]
        row = dict(slot=i, address_type=addr_type, address_sdk=addr.hex(), event=event,
                   rssi_dbm=rssi, raw=body.hex())
        if version == 2:
            row["data_status"] = raw[p + 9]
        try:
            row["public_information"] = public_information([body])
        except (ValueError, UnicodeError) as exc:
            row["public_information_error"] = str(exc)
        rows.append(row)
    complete = h["phase"] == 4 and not (h["listening"] or h["copying"])
    accounting = h["reports"] == h["count"] + h["duplicate"] + h["overflow"] + h["invalid"]
    accepted = h["used"] == 1 and h["start"] == h["stop"] == 0
    out = dict(snapshot_sha256=hashlib.sha256(raw).hexdigest(), header=h, completed=complete,
               callbacks_accounted=accounting, reports=rows)
    if version == 1:
        out.update(stack_enabled_callback=bool(h["stack_events"] and h["stack_state"] & 3 == 3),
                   pairing_mode_requests_accepted=accepted)
    else:
        out.update(stack_enabled_callback=bool(h["stack_events"] and h["stack_state"] == 0),
                   scan_requests_accepted=accepted,
                   scan_started_callback=bool(h["states"] and h["state"] == 0),
                   scan_stopped_callback=bool(h["disable_events"] and h["disable_result"] == 0))
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot", type=Path)
    args = cli.parse_args()
    print(json.dumps(decode(args.snapshot.read_bytes()), indent=2))
