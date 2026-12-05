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
ROWS = 8
ROW_SIZE = 268
SIZE = 4 * len(HEADER) + ROWS * ROW_SIZE


def decode(raw):
    if len(raw) != SIZE:
        raise ValueError(f"expected {SIZE} bytes in snapshot")
    h = dict(zip(HEADER, struct.unpack_from("<23I", raw)))
    if (h["magic"], h["version"], h["size"]) != (0x374D4350, 1, SIZE):
        raise ValueError("missing Hi3372 candidate discovery ABI v1 header")
    if h["count"] > ROWS or h["phase"] > 4:
        raise ValueError("invalid record dimensions or phase")
    rows = []
    for i in range(h["count"]):
        p = 4 * len(HEADER) + i * ROW_SIZE
        addr_type, addr, event, rssi, length = struct.unpack_from("<B6sBb1xH", raw, p)
        if not 1 <= length <= 255:
            raise ValueError(f"invalid published length in slot {i}")
        body = raw[p + 12:p + 12 + length]
        row = dict(slot=i, address_type=addr_type, address_sdk=addr.hex(), event=event,
                   rssi_dbm=rssi, raw=body.hex())
        try:
            row["public_information"] = public_information([body])
        except (ValueError, UnicodeError) as exc:
            row["public_information_error"] = str(exc)
        rows.append(row)
    complete = h["phase"] == 4 and not (h["listening"] or h["copying"])
    accounting = h["reports"] == h["count"] + h["duplicate"] + h["overflow"] + h["invalid"]
    enabled = bool(h["stack_events"] and h["stack_state"] & 3 == 3)
    request_pair = h["used"] == 1 and h["start"] == h["stop"] == 0
    return dict(snapshot_sha256=hashlib.sha256(raw).hexdigest(), header=h, completed=complete,
                callbacks_accounted=accounting, stack_enabled_callback=enabled,
                pairing_mode_requests_accepted=request_pair, reports=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot", type=Path)
    args = cli.parse_args()
    print(json.dumps(decode(args.snapshot.read_bytes()), indent=2))
