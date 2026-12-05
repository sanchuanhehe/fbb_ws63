"""Decode an offline Hi3372 native connection record; addresses are in SDK order."""
import argparse
import json
from pathlib import Path
import struct

FIELDS = ("magic version size generation phase slot register_rc connect_rc cancel_rc disconnect_rc "
          "connect_timeout cleanup_timeout connected disconnected conn_id connected_generation "
          "pair_state_at_connect disconnect_id disconnect_reason unmatched_callbacks "
          "pair_requests_rejected pair_reject_rc").split()
PHASES = ("ready", "register_failed", "scan_incomplete", "no_match", "connecting", "connected",
          "cancelling", "disconnecting", "request_rejected", "disconnected")


def decode(data):
    layout = struct.Struct("<22IB6sB")
    if len(data) != layout.size:
        raise ValueError("incomplete native connection snapshot")
    *words, addr_type, addr, reserved = layout.unpack(data)
    record = dict(zip(FIELDS, words))
    if (record["magic"], record["version"], record["size"]) != (0x434d4350, 1, layout.size):
        raise ValueError("unsupported native connection snapshot")
    if record["phase"] >= len(PHASES) or reserved:
        raise ValueError("invalid native connection record")
    return dict(record, phase_name=PHASES[record["phase"]], address_type=addr_type, address_sdk=addr.hex())


SERVICE_FIELDS = (
    "magic version size generation conn active phase callbacks_rc register_rc client unregister_rc "
    "exchange_rc exchange_events exchange_status mtu ssap_version initial_pair_state pair_rc offers confirm_rc "
    "paired pair_status authenticated auth_status auth_info_present find_rc results invalid completed "
    "complete_status complete_type as_start as_end ap_start ap_end stale"
).split()
SERVICE_PHASES = ("idle", "link", "exchange", "pair", "find", "found", "failed", "timed_out", "lost_link")


def decode_services(raw):
    layout = struct.Struct(f"<{len(SERVICE_FIELDS)}I")
    if len(raw) != layout.size:
        raise ValueError("incomplete Hi3372 remote service snapshot")
    s = dict(zip(SERVICE_FIELDS, layout.unpack(raw)))
    if (s["magic"], s["version"], s["size"]) != (0x44534350, 1, layout.size) or s["phase"] >= len(SERVICE_PHASES):
        raise ValueError("unsupported Hi3372 remote service snapshot")
    return dict(s, phase_name=SERVICE_PHASES[s["phase"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--services", action="store_true", help="decode the distinct Hi3372 SSAP primary discovery record")
    args = parser.parse_args()
    print(json.dumps((decode_services if args.services else decode)(args.record.read_bytes()), indent=2))
