"""Read the pinned FangGe SDK capability report and bounded RV32 cache from one trial."""
import argparse
import json
from pathlib import Path
import struct
import sys

from compare_services import SERVICE_IMAGE, sha, summarize, ws63_events
from read_connection import decode_capabilities
from observe_3372 import (CONFIG_SIGNED, CONTROLLER_IMAGES, DUPLEX_SIGNED, HOST_PATH_IMAGES, ISOLATED_ADDRESS_IMAGES, NATIVE_CONTROLLER_CROSS_SIGNED,
                         NATIVE_CONTROLLER_FIXED_SIGNED, NATIVE_CONTROLLER_RESULT_SIGNED, NATIVE_CONTROLLER_TRANSPORT_SIGNED,
                         NATIVE_CONTROLLER_SIGNED, NATIVE_CONTROLLER_WIRE_SIGNED, NATIVE_GROUP_SIGNED,
                         NATIVE_INCOMING_IMAGES, NATIVE_INCOMING_LABEL_SIGNED, NATIVE_INCOMING_READINESS_SIGNED,
                         NATIVE_INCOMING_RESPONSE_SIGNED,
                         NATIVE_MEMBER_TRACE_IMAGES, NATIVE_OPEN_SIGNED,
                         NATIVE_PARENT_SIGNED, SOURCE_SIGNED,
                         STANDARD_CONTROLLER_FIXED_SIGNED, STOCK_ACB_OFFSET_SIGNED, STOCK_ACB_PHASE_IMAGES,
                         STOCK_PEER_SCHEDULE_IMAGES, HOST_MEDIA_SIGNED, HOST_ICB_SIGNED, HOST_DOWN_SIGNED,
                         HOST_FLOW_SIGNED, HOST_CLOCK_SIGNED, HOST_TAIL_SIGNED, HOST_FAULT_SIGNED,
                         HOST_START_SIGNED, HOST_HANDOFF_SIGNED, HOST_LEAD_SIGNED, HOST_DISPATCH_SIGNED)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from peer_discovery_evidence import endpoints

CAPS_IMAGE = "0e90928cd6225682d3a07efeecbda8a1da39ffc98cc0fa63d199db3e7dea1c29"
CACHE_BASE = 0x6000f678
CACHE_BYTES = 1732
ARENA = 660
PROPERTY = struct.Struct("<HHH2xII")
DIRECTIONS = {"local_tx_remote_sink": (1, "tx_result"), "local_rx_remote_source": (2, "rx_result")}


def cache_view(raw, base=CACHE_BASE):
    """Translate only pointers into the captured object. Preserve partial progress on a failed read."""
    if len(raw) != CACHE_BYTES:
        raise ValueError("wrong RV32 cache object size")
    gen, cf, cl, af, al, table, count = struct.unpack_from("<I4HII", raw)
    used, state, enumerated, cursor, read_count, fault = struct.unpack_from("<H4B2xi", raw, 1720)
    if not gen or table != base + 20 or count > 32 or used > 1024 or cursor > count or read_count > count:
        raise ValueError("invalid captured property table or cache counters")
    rows = []
    consumed = 0
    for i in range(count):
        svc, uuid, handle, ptr, n = PROPERTY.unpack_from(raw, 20 + i * PROPERTY.size)
        ops, = struct.unpack_from("<I", raw, 532 + 4*i)
        if n:
            if n > 128 or n > used - consumed or ptr != base + ARENA + consumed:
                raise ValueError("value lies outside the sequential owned arena")
        elif ptr:
            raise ValueError("unexpected pointer for an unread property")
        value = raw[ARENA + consumed:ARENA + consumed + n]
        rows.append(dict(generation=gen, service=svc, uuid=uuid, handle=handle,
                         operations=ops, length=n, value=value.hex()))
        consumed += n
    if consumed != used or sum(bool(row["length"]) for row in rows) != read_count:
        raise ValueError("stored bytes and read count disagree")
    return dict(generation=gen, ranges=dict(control_first=cf, control_last=cl, capability_first=af, capability_last=al),
                state=state, enumerated=enumerated, cursor=cursor, fault=fault, rows=rows, used=used, reads=read_count)


def capability_verdict(report_bytes, cache_bytes, services, cache_base=CACHE_BASE):
    if len(report_bytes) != 96 or len(cache_bytes) != CACHE_BYTES:
        raise ValueError("incomplete capability snapshots")
    if not any(report_bytes):
        if any(cache_bytes):
            raise ValueError("untouched capability record accompanied by a nonzero cache")
        return dict(outcome="not_started", duplex_capability_confirmed=False)
    report = decode_capabilities(report_bytes)
    forward = services["hi3372_to_ws63"]
    owner = (report["generation"], report["client"], report["conn"])
    result = dict(outcome="query_incomplete", report=report, duplex_capability_confirmed=False)
    if not services["client_authenticated_services_found"] or owner != (forward["generation"], forward["client_id"], forward["local_conn"]):
        result["outcome"] = "authenticated_service_owner_unverified"
        return result
    if not any(cache_bytes):
        if report["phase_name"] == "reads_complete" or report["reads"]:
            raise ValueError("completed reads paired with an empty cache")
        return result
    cache = cache_view(cache_bytes,cache_base)
    result["cache"] = cache
    if cache["generation"] != report["generation"]:
        raise ValueError("cache and query generation disagree")
    if report["phase_name"] != "reads_complete" or report["result"]:
        result["outcome"] = "query_failed" if report["phase_name"] == "failed" else "query_incomplete"
        return result
    ranges = forward["primary"]["ranges"]
    expected = dict(zip(("control_first", "control_last", "capability_first", "capability_last"),
                        [*ranges["0605"], *ranges["0606"]]))
    if (cache["ranges"] != expected or cache["fault"] or cache["state"] != 3 or cache["enumerated"] != 3 or
            cache["cursor"] != len(cache["rows"]) or report["properties"] != len(cache["rows"]) or
            cache["reads"] != report["reads"] or report["overflow"] or report["native_request"]):
        raise ValueError("completed enumeration disagrees with ranges, owner, cursor or resource counters")
    if report["reads"] and report["native_reply"] != 0:
        raise ValueError("last value read lacks successful native completion")
    try:
        selected, reads, used = endpoints(cache["rows"], expected, report["generation"],
                                          require_duplex=False, uart_context=False)
    except ValueError as error:
        result.update(outcome="property_values_unusable", detail=str(error))
        return result
    if (reads, used) != (cache["reads"], cache["used"]):
        raise ValueError("independent value parser count differs")
    directions = {}
    for name, (direction, rc) in DIRECTIONS.items():
        actual = report[name]
        decoded = selected.get(direction)
        if decoded:
            endpoint = dict(ap_handle=decoded["handle"], group_handle=decoded["group_handle"],
                            capability_handle=decoded["capability"], type_handle=decoded["types"],
                            ap=decoded["ap"], group=decoded["group"])
            matches = report[rc] == 0 and actual == endpoint
        else:
            # The independent parser above accepted only unconfigured APs and valid rows.
            matches = report[rc] == -2 and not any(actual.values())  # AUDIO_E_UNSUPPORTED
        directions[name] = dict(selected_from_peer=decoded, sdk_result=report[rc], agrees=matches,
                                compatible=bool(decoded) and matches)
    duplex = all(v["compatible"] for v in directions.values())
    both_agree = all(v["agrees"] for v in directions.values())
    result.update(outcome="duplex_pcm_capability" if duplex else "no_duplex_intersection" if both_agree else "selection_mismatch",
                  directions=directions, duplex_capability_confirmed=duplex)
    return result


def property_reply_evidence(uart, services, cache):
    """Corroborate handle and length within the sole verified server lifetime."""
    result = dict(outcome="server_lifetime_unverified", replies=[])
    station = services["ws63_to_hi3372"]
    if not services["two_endpoint_connection_observed"]:
        return result
    lines = uart.splitlines()
    conn = str(station["local_conn"])
    generation = str(station["generation"])
    boundaries = []
    for index, line in enumerate(lines):
        for row in ws63_events(line, "CONNECTION"):
            boundaries.append((index, row.get("id"), row.get("state")))
    if len(boundaries) != 2 or [entry[1:] for entry in boundaries] != [(conn, "1"), (conn, "2")]:
        return result
    begin, end = boundaries[0][0], boundaries[1][0]
    lifetime = b"\n".join(lines[begin+1:end])
    if [row.get("generation") for row in ws63_events(lifetime, "BOUND")] != [generation]:
        return result
    replies = [dict((key, int(row[key])) for key in ("handle", "request", "status", "length", "result", "irq"))
               for row in ws63_events(lifetime, "PCM_PROPERTY_SERVE")]
    expected = sorted((row["handle"], row["length"]) for row in cache["rows"] if row["length"])
    actual = sorted((row["handle"], row["length"]) for row in replies)
    valid = all(not (row["status"] or row["result"] or row["irq"]) for row in replies)
    unique = len({row["request"] for row in replies}) == len(replies)
    result.update(outcome="reply_handles_and_lengths_match" if expected and expected == actual and valid and unique
                  else "reply_evidence_incomplete", replies=replies)
    return result


def cache_address(image):
    """Address of hi3372_pcm_peer_cache in the pinned ELF, never inferred from captured pointers."""
    return {NATIVE_OPEN_SIGNED: 0x6000fa78,
            **dict.fromkeys(NATIVE_INCOMING_IMAGES, 0x6000fab8),
            NATIVE_INCOMING_LABEL_SIGNED: 0x6000faf8,
            NATIVE_INCOMING_READINESS_SIGNED: 0x6000faf8,
            NATIVE_INCOMING_RESPONSE_SIGNED: 0x6000fd38,
            NATIVE_CONTROLLER_TRANSPORT_SIGNED: 0x6000f978, NATIVE_CONTROLLER_FIXED_SIGNED: 0x6000f9b8,
            STANDARD_CONTROLLER_FIXED_SIGNED: 0x6000f9b8, **dict.fromkeys(ISOLATED_ADDRESS_IMAGES, 0x6000f9b8),
            **dict.fromkeys(NATIVE_MEMBER_TRACE_IMAGES, 0x6000fc78),
            **dict.fromkeys((STOCK_ACB_OFFSET_SIGNED, *STOCK_ACB_PHASE_IMAGES), 0x6000fcf8),
            **dict.fromkeys(STOCK_PEER_SCHEDULE_IMAGES, 0x6000fdf8),
            **dict.fromkeys(HOST_PATH_IMAGES, 0x6000ff78),
            HOST_MEDIA_SIGNED: 0x60010af8,
            HOST_ICB_SIGNED: 0x60010ed8, HOST_DOWN_SIGNED: 0x60010ed8, HOST_FLOW_SIGNED: 0x60010f98,
            HOST_CLOCK_SIGNED: 0x60010f98, HOST_TAIL_SIGNED: 0x60011058, HOST_FAULT_SIGNED: 0x60011058,
            HOST_START_SIGNED: 0x60011098,
            HOST_HANDOFF_SIGNED: 0x60011198,
            HOST_LEAD_SIGNED: 0x600111d8,
            HOST_DISPATCH_SIGNED: 0x60011298,
            NATIVE_CONTROLLER_CROSS_SIGNED: 0x6000f8f8, NATIVE_CONTROLLER_RESULT_SIGNED: 0x6000f8f8,
            NATIVE_CONTROLLER_WIRE_SIGNED: 0x6000f8b8,
            NATIVE_CONTROLLER_SIGNED: 0x6000f878, NATIVE_GROUP_SIGNED: 0x6000f838,
            NATIVE_PARENT_SIGNED: 0x6000f7f8, DUPLEX_SIGNED: 0x6000f7b8,
            SOURCE_SIGNED: 0x6000f778, CONFIG_SIGNED: 0x6000f6f8}.get(image, CACHE_BASE)


def review(trial):
    board = trial / "observed-3372"
    receipt = json.loads((board / "result.json").read_text())
    image = receipt["hi3372_signed_sha256"]
    if image not in (*CONTROLLER_IMAGES, *NATIVE_INCOMING_IMAGES, NATIVE_GROUP_SIGNED, NATIVE_PARENT_SIGNED, DUPLEX_SIGNED,
                     SOURCE_SIGNED, CONFIG_SIGNED, CAPS_IMAGE, SERVICE_IMAGE):
        raise ValueError("unknown FangGe firmware ABI")
    services = summarize(trial, expected_image=image)
    result = dict(scope="remote PCM capability intersection only", services=services,
                  target=dict(rate=16000, bits=16, channels=1, interval_us=10000, sdu_bytes=320, stream_type=1),
                  unevaluated=["CONFIGURE", "ISO", "START", "PCM delivery", "sink consumption"])
    if image == SERVICE_IMAGE:
        result.update(outcome="not_built_in_this_image", duplex_capability_confirmed=False)
        return result
    snapshots = {}
    for name in ("capabilities", "peer-cache"):
        snapshots[name] = (board / (name + ".bin")).read_bytes()
        if sha(snapshots[name]) != receipt[name + "_sha256"]:
            raise ValueError(name + " snapshot hash mismatch")
    result["snapshot_sha256"] = {key: sha(value) for key, value in snapshots.items()}
    cache_base = cache_address(image)
    result.update(capability_verdict(snapshots["capabilities"], snapshots["peer-cache"], services,cache_base))
    if "cache" in result:
        uart = (trial / "observe/23121309.uart.bin").read_bytes()
        if sha(uart) != services["sha256"]["ws63_uart"]:
            raise ValueError("WS63 raw UART changed during verification")
        receipt = json.loads((trial / "observe/result.json").read_text())
        result["server_property_replies"] = property_reply_evidence(
            uart[receipt["reset_boundary"]["offset"]:], services, result["cache"])
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("trial", type=Path)
    args = cli.parse_args()
    try:
        evidence = review(args.trial)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps(dict(outcome="invalid_evidence", error=str(error), duplex_capability_confirmed=False), indent=2))
        raise SystemExit(2)
    print(json.dumps(evidence, indent=2))
    raise SystemExit(0 if evidence["duplex_capability_confirmed"] else 1)
