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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    print(json.dumps(decode(parser.parse_args().record.read_bytes()), indent=2))
