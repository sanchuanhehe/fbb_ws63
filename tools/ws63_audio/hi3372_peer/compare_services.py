"""Independently review one normal FangGe client / WS63 309 trial from both endpoints."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from compare_discovery import compare
from coupler_rf import (FANGGE_ADDRESS_ISOLATED_309, FANGGE_ADDRESS_ISOLATED_PAIR, FANGGE_BROADCAST_ADDRESS_PAIR,
                        FANGGE_VENDOR_CONTEXT_PAIR, FANGGE_VENDOR_OPEN_CAPTURE_PAIR, FANGGE_VENDOR_PRECURSOR_CAPTURE_PAIR,
                        FANGGE_VENDOR_RADIO_PAIR, FANGGE_VENDOR_RADIO_2M_PAIR, FANGGE_VENDOR_CRC_PAIR, FANGGE_VENDOR_INSTALL_PAIR,
                        FANGGE_VENDOR_B0_ISOLATED_PAIR, FANGGE_VENDOR_B2_ISOLATED_PAIR, FANGGE_VENDOR_GUARD_PAIR,
                        FANGGE_VENDOR_MEDIA_PAIRS)
from observe_309 import capture_policy, verified_announcer
from observe_3372 import (ISOLATED_ADDRESS_IMAGES, NATIVE_INCOMING_ISOLATED_IMAGES, NATIVE_INCOMING_LABEL_SIGNED,
                         NATIVE_INCOMING_B2_IMAGES,
                          STOCK_ACB_OFFSET_SIGNED, STOCK_ACB_PHASE_IMAGES, STOCK_PEER_GFSK_2M_SIGNED, LOCAL_UPDATE_SIGNED, HOST_PATH_SIGNED,
                          HOST_GUARD_SIGNED, MEDIA_PROFILES, VENDOR_OPEN_CAPTURE_SIGNED,
                          media_pair_matches, check_refresh_receipt)
from read_connection import decode, decode_services

UNSET = 0xffffffff
END = {0, 0x0b, 0x8000610b}
FANGGE = "eeef339b8d5c"
PEER = "026300000002"
PROBE = "F35E19CFB4F465E2EED7E97A8CEE09F0"
SERVICE_IMAGE = "4de5f201b56678b218af8531f6695e86d632f067d9382c0952f102452b4d94f9"
PASSIVE_MTU_IMAGE = "57b1c18827437a81e84883357e2d7ac44426427b5071b5fae2866dbff22db372"
GFSK_2M_CAPTURE_PAIRS = (FANGGE_VENDOR_RADIO_2M_PAIR,FANGGE_VENDOR_CRC_PAIR,FANGGE_VENDOR_INSTALL_PAIR)
VENDOR_CAPTURE_PAIRS = (FANGGE_VENDOR_OPEN_CAPTURE_PAIR, FANGGE_VENDOR_PRECURSOR_CAPTURE_PAIR,
                        FANGGE_VENDOR_CONTEXT_PAIR, FANGGE_VENDOR_RADIO_PAIR, *GFSK_2M_CAPTURE_PAIRS,
                        FANGGE_VENDOR_GUARD_PAIR, *FANGGE_VENDOR_MEDIA_PAIRS)


def vendor_capture_pair_matches(image, pair):
    if image in MEDIA_PROFILES or pair in FANGGE_VENDOR_MEDIA_PAIRS:
        return media_pair_matches(image, pair)
    if image == HOST_GUARD_SIGNED or pair == FANGGE_VENDOR_GUARD_PAIR:
        return image == HOST_GUARD_SIGNED and pair == FANGGE_VENDOR_GUARD_PAIR
    if image == HOST_PATH_SIGNED:
        return pair == FANGGE_VENDOR_INSTALL_PAIR
    if image == LOCAL_UPDATE_SIGNED:
        return pair == FANGGE_VENDOR_RADIO_2M_PAIR
    if image == STOCK_PEER_GFSK_2M_SIGNED or pair in GFSK_2M_CAPTURE_PAIRS:
        return image == STOCK_PEER_GFSK_2M_SIGNED and pair in GFSK_2M_CAPTURE_PAIRS
    if image == VENDOR_OPEN_CAPTURE_SIGNED:
        return pair in VENDOR_CAPTURE_PAIRS
    if image in (STOCK_ACB_OFFSET_SIGNED, *STOCK_ACB_PHASE_IMAGES):
        return pair == FANGGE_VENDOR_RADIO_PAIR
    return pair not in VENDOR_CAPTURE_PAIRS


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def request(status):
    return "not_issued" if status == UNSET else "accepted" if status == 0 else "rejected"


def completion(count, status):
    if count == 0:
        return "unobserved" if status == UNSET else "inconsistent_record"
    if count != 1 or status == UNSET:
        return "inconsistent_record"
    return "completed" if status == 0 else "failed"


def primary(s):
    ranges = {"0605": [s["as_start"], s["as_end"]], "0606": [s["ap_start"], s["ap_end"]]}
    found = sum(0 < low <= high <= 0xffff for low, high in ranges.values())
    accepted = request(s["find_rc"])
    if accepted == "not_issued":
        outcome = "not_issued"
        if s["completed"] or s["results"] or any(a or b for a, b in ranges.values()):
            outcome = "inconsistent_record"
    elif accepted == "rejected":
        outcome = "request_rejected"
    elif not s["completed"]:
        outcome = "invalid_result" if s["invalid"] else "completion_unobserved"
    elif s["completed"] != 1 or s["complete_type"] != 1 or s["invalid"]:
        outcome = "invalid_result"
    elif s["complete_status"] not in END:
        outcome = "completion_failed"
    elif any((a or b) and not (0 < a <= b <= 0xffff) for a, b in ranges.values()) or s["results"] < found:
        outcome = "invalid_result"
    elif found == 2 and s["as_end"] >= s["ap_start"] and s["ap_end"] >= s["as_start"]:
        outcome = "invalid_result"
    elif found == 2 and s["phase_name"] != "found":
        outcome = "inconsistent_record"
    elif found == 2:
        outcome = "both_services_found"
    else:
        outcome = "required_service_missing"
    return dict(request=accepted, outcome=outcome, results=s["results"], completions=s["completed"],
                status=s["complete_status"], type=s["complete_type"], invalid=s["invalid"], ranges=ranges)


def forward(s, c, *, expected_address=PEER):
    linked = (c["connected"] == 1 and c["register_rc"] == 0 and c["connect_rc"] == 0 and
              c["generation"] != 0 and c["connected_generation"] == s["generation"] == c["generation"] and
              c["conn_id"] == s["conn"] and c["pair_state_at_connect"] == s["initial_pair_state"] and
              c["address_type"] == 0 and c["address_sdk"] == expected_address)
    exchange = completion(s["exchange_events"], s["exchange_status"])
    pair = completion(s["paired"], s["pair_status"])
    auth = completion(s["authenticated"], s["auth_status"])
    remote = s["initial_pair_state"] == 3
    authenticated = auth == "completed" and s["auth_info_present"] == 1
    discovery = primary(s)
    if not linked or s["register_rc"] or s["callbacks_rc"] or s["client"] > 255:
        verdict = "connection_or_client_unverified"
    elif exchange == "failed":
        verdict = "exchange_failed"
    elif request(s["exchange_rc"]) != "accepted" or exchange != "completed" or not (s["mtu"] and s["ssap_version"]):
        verdict = "exchange_incomplete"
    elif pair == "failed":
        verdict = "pair_failed"
    elif auth == "failed":
        verdict = "authentication_failed"
    elif pair == "inconsistent_record" or auth == "inconsistent_record":
        verdict = "inconsistent_record"
    elif not (pair == "completed" or remote) or not authenticated:
        verdict = "pair_or_authentication_incomplete" if discovery["outcome"] == "not_issued" else "security_gate_unverified"
    else:
        verdict = discovery["outcome"]
    return dict(client="Hi3372", server="WS63", verdict=verdict, linked=linked, local_conn=s["conn"],
                generation=s["generation"], local_phase=s["phase_name"], client_id=s["client"],
                exchange=dict(request=request(s["exchange_rc"]), completion=exchange, status=s["exchange_status"],
                              mtu=s["mtu"], version=s["ssap_version"]),
                pairing=dict(at_connect=s["initial_pair_state"], previously_paired_state=remote,
                             request=request(s["pair_rc"]), request_rc=s["pair_rc"], offers=s["offers"],
                             confirm=request(s["confirm_rc"]), completion=pair, status=s["pair_status"]),
                authentication=dict(completion=auth, status=s["auth_status"], info_present=bool(s["auth_info_present"])),
                primary=discovery, client_unregistered=s["unregister_rc"] == 0,
                disconnect_reason=c["disconnect_reason"] if c["disconnected"] else None)


def ws63_events(raw, tag):
    prefix = b"[AUDIOCTRL] " + tag.encode() + b" "
    return [dict((k.decode(), v.decode()) for k, v in re.findall(rb"(\w+)=([^\s]+)", line[len(prefix):]))
            for line in raw.splitlines() if line.startswith(prefix)]


def offline_primary_requests(raw, station):
    """Decode the bounded native SSAP observation for one unambiguous parent lifetime."""
    output = {"scope": "offline captured native SSAP ingress only", "requests": []}
    def positions(tag):
        prefix = b"[AUDIOCTRL] " + tag.encode() + b" "
        return [(i, ws63_events(line, tag)[0]) for i, line in enumerate(raw.splitlines(), 1)
                if line.startswith(prefix)]

    watches, bounds, parents = positions("PREBIND_WATCH"), positions("BOUND"), positions("CONNECTION")
    if (station.get("address_handoffs") != 1 or station.get("handoff_address") != FANGGE or
            len(watches) != 1 or len(bounds) != 1 or len(parents) != 2):
        return dict(output, outcome="ambiguous_parent_lifetime")
    (watch_line, watch), (bound_line, bound) = watches[0], bounds[0]
    (up_line, up), (down_line, down) = parents
    gen, conn = str(station.get("generation")), str(station.get("local_conn"))
    lcid = bound.get("lcid", "")
    if (watch.get("generation") != gen or bound.get("generation") != gen or
            not re.fullmatch(r"[0-9]{1,5}", lcid) or int(lcid) > 65535 or
            up.get("id") != conn or down.get("id") != conn or up.get("state") != "1" or
            down.get("state") != "2" or not watch_line < up_line < bound_line < down_line):
        return dict(output, outcome="ambiguous_parent_lifetime")
    for line, row in positions("SERVICE_DB_WIRE"):
        if (row.get("lcid") != lcid or row.get("irq") != "0" or
                not bound_line < line < down_line):
            continue
        payload = row.get("pdu", "")
        if row.get("length") != "6" or not re.fullmatch(r"04[0-9a-fA-F]{10}", payload):
            continue
        pdu = bytes.fromhex(payload)
        control = pdu[1]
        scope = (control >> 3) & 3
        first, last = int.from_bytes(pdu[2:4], "little"), int.from_bytes(pdu[4:6], "little")
        if (control & 7) != 1 or (control & 0xc0) or scope == 3 or not 0 < first <= last:
            continue
        output["requests"].append(dict(uart_line=line, pdu=payload, lcid=int(lcid),
                                       generation=int(gen), parent=int(conn), control=control,
                                       entry_scope=("standard", "vendor", "mixed")[scope],
                                       multiple_responses=bool(control & 0x20), first=first, last=last))
    return dict(output, outcome="observed" if output["requests"] else "unobserved")


def reverse(raw):
    handoffs = [r for r in ws63_events(raw, "DEVICE_SERVER_HANDOFF") if r.get("type") == "0" and
                r.get("address") == FANGGE and r.get("known_peer_only") == "1" and r.get("irq") == "0"]
    result = dict(client="WS63", server="Hi3372", verdict="unobserved", address_handoffs=len(handoffs))
    if len(handoffs) != 1:
        return result
    generation, conn = handoffs[0]["generation"], handoffs[0]["parent"]
    def owned(tag):
        return [r for r in ws63_events(raw, tag)
                if ("generation" not in r or r["generation"] == generation) and ("conn" not in r or r["conn"] == conn)]
    links = [r for r in ws63_events(raw, "CONNECTION") if r.get("id") == conn]
    result.update(local_conn=int(conn), generation=int(generation), handoff_address=FANGGE,
                  link_connected=sum(r.get("state") == "1" for r in links),
                  disconnect_reasons=[int(r["reason"]) for r in links if r.get("state") == "2"])
    states = [r for r in owned("DISCOVERY") if r.get("client") == "0"]
    ranges = owned("PEER_RANGES")
    config = ws63_events(raw, "QUERY_RESPONDER")
    passive = len(config) == 1 and config[0].get("reverse_find") == "0"
    result.update(primary_completions=[int(r["status"], 0) for r in states],
                  info_completions=[dict(status=int(r["status"], 0), mtu=int(r["mtu"]))
                                    for r in owned("INFO") if r.get("client") == "0"],
                  ranges=ranges, failure_events=ws63_events(raw, "FAIL"),
                  security_traffic=owned("PARENT_AUTH_CONFIRMED"))
    if len(states) == 1:
        status = int(states[0]["status"], 0)
        result["verdict"] = "completion_observed" if status in END else "completion_failed"
        if len(ranges) == 1:
            pairs = [(int(ranges[0][k+"_first"]), int(ranges[0][k+"_last"])) for k in ("control","capability")]
            if status in END and any(lo == hi == 0 for lo, hi in pairs):
                result["verdict"] = "required_service_missing"
            elif status in END and all(0 < lo <= hi <= 0xffff for lo, hi in pairs):
                if pairs[0][1] < pairs[1][0] or pairs[1][1] < pairs[0][0]:
                    result["verdict"] = "both_service_ranges_reported"
                else:
                    result["verdict"] = "invalid_ranges"
    elif states:
        result["verdict"] = "multiple_completions_unresolved"
    elif passive and not ranges:
        result["verdict"] = "not_issued_by_design"
    return result


def responder(raw, station):
    """WS63's server sees incoming requests; its own client observes a separate transaction."""
    rows = [r for r in ws63_events(raw, "QUERY_RESPONDER_END")
            if r.get("generation") == str(station.get("generation")) and
            r.get("conn") == str(station.get("local_conn")) and r.get("irq") == "0" and
            r.get("scope") == "server-local-not-client-completion"]
    if len(rows) != 1:
        return {"records": len(rows)}
    row = rows[0]
    fields = ("down", "reason", "pair_events", "pair_status", "auth_events", "auth_status",
              "auth_info", "foreign", "primary_requests", "invalid", "request_lcid", "first", "last")
    return {"records": 1, **{k: int(row[k], 0) for k in fields}}


def passive_mtu(raw, station, client_exchange, expected):
    rows = ws63_events(raw, "QUERY_MTU_END")
    if not rows and not expected:
        return {"outcome": "not_instrumented", "records": 0}
    if len(rows) != 1:
        return {"outcome": "missing_or_ambiguous_record", "records": len(rows)}
    row = rows[0]
    result = {"records": 1, **{k: int(row[k], 0) for k in
              ("generation", "conn", "events", "status", "present", "mtu", "callback_version", "foreign", "conflict")}}
    if row.get("version") != "1" or row.get("initiator") != "peer" or row.get("irq") != "0":
        outcome = "invalid_record"
    elif not result["events"]:
        outcome = "server_completion_unobserved"
    elif (result["generation"] != station.get("generation") or result["conn"] != station.get("local_conn") or
          result["conflict"] or result["foreign"]):
        outcome = "ambiguous_or_stale"
    elif result["status"]:
        outcome = "server_completion_failed"
    elif result["present"] != 1 or not result["mtu"]:
        outcome = "invalid_server_result"
    elif client_exchange["completion"] != "completed":
        outcome = "client_completion_unverified"
    elif result["mtu"] != client_exchange["mtu"] or result["mtu"] != 251:
        outcome = "mtu_disagreement_or_outside_campaign"
    else:
        outcome = "mtu_confirmed_by_client_and_server"
    result["outcome"] = outcome
    return result


def check_media_receipts(trial, identity, server):
    """Pin the 309 XIP receipt independently of the two UART observation records."""
    verified = verified_announcer(trial)
    pair = (verified['image'], verified['package_sha256'])
    if pair not in FANGGE_VENDOR_MEDIA_PAIRS:
        raise ValueError('media trial requires its own 309 XIP image and package')
    if any(identity.get(k) != v or server.get(k) != v for k,v in verified.items()):
        raise ValueError('media pair differs from the verified 309 application')
    policy = capture_policy(pair)
    if any(k not in server or type(server[k]) is not type(v) or server[k] != v for k,v in policy.items()):
        raise ValueError('media observation must distinguish the 30s capture from actual source activity')


def summarize(trial, expected_image=SERVICE_IMAGE):
    client, server = trial/"observed-3372", trial/"observe"
    creceipt = json.loads((client/"result.json").read_text())
    sreceipt = json.loads((server/"result.json").read_text())
    marker = json.loads((server/"announce-request.json").read_text())
    if (creceipt["serial"] != PROBE or creceipt["hi3372_signed_sha256"] != expected_image or
            creceipt["snapshot_exit"] != 0 or creceipt["boot_exit"] != 0 or creceipt["marker"] != marker):
        raise ValueError("Hi3372 target, image, snapshot or cross-board observation marker mismatch")
    identity = creceipt["paired_ws63"]
    for k in ("image", "package_sha256", "verified_scope", "readback_sha256"):
        if not identity.get(k) or identity[k] != sreceipt.get(k):
            raise ValueError("WS63 image or observed readback identity mismatch")
    raw = {k: (client/(k+".bin")).read_bytes() for k in ("discovery","connection","services")}
    if any(sha(data) != creceipt[k+"_sha256"] for k, data in raw.items()):
        raise ValueError("Hi3372 binary snapshot hash mismatch")
    uart = (server/"23121309.uart.bin").read_bytes()
    start = sreceipt["reset_boundary"]["offset"]
    pos = marker["uart_offset"]
    announce = b"[ACore] sle start announce in, adv_id:1"
    if (marker["serial"] != "23121309" or marker["text"] != announce.decode() or
            not start <= pos < len(uart) or not uart.startswith(announce, pos) or
            not 0 <= creceipt["marker_seen_ns"] - marker["receipt_monotonic_ns"] <= 500_000_000 or
            not creceipt["marker_seen_ns"] <= creceipt["pmu_launch_ns"] < creceipt["record_capture_ns"]):
        raise ValueError("announcement marker does not identify this recorded observation window")
    isolated = expected_image in ISOLATED_ADDRESS_IMAGES
    installed_pair = (identity["image"], identity["package_sha256"])
    b0_isolated = expected_image in (*NATIVE_INCOMING_ISOLATED_IMAGES, *NATIVE_INCOMING_B2_IMAGES)
    if installed_pair == FANGGE_VENDOR_B2_ISOLATED_PAIR:
        if expected_image not in (NATIVE_INCOMING_LABEL_SIGNED, *NATIVE_INCOMING_B2_IMAGES):
            raise ValueError("long B2 requires the pinned FangGe T Host observation image")
    elif b0_isolated != (installed_pair == FANGGE_VENDOR_B0_ISOLATED_PAIR):
        raise ValueError("both sides must match the isolated B0 reverse pair")
    capture = installed_pair in VENDOR_CAPTURE_PAIRS
    if not vendor_capture_pair_matches(expected_image, installed_pair):
        raise ValueError("vendor OPEN capture requires both frozen applications")
    if installed_pair in FANGGE_VENDOR_MEDIA_PAIRS:
        check_media_receipts(trial, identity, sreceipt)
        check_refresh_receipt(trial, creceipt)
    if isolated != (capture or installed_pair in (FANGGE_ADDRESS_ISOLATED_PAIR, FANGGE_BROADCAST_ADDRESS_PAIR)):
        raise ValueError("both sides must match the isolated 309 address trial")
    address = FANGGE_ADDRESS_ISOLATED_309 if isolated or b0_isolated else PEER
    scan = compare(uart, sreceipt, raw["discovery"], expected_address=address)
    c = decode(raw["connection"])
    client_result = forward(decode_services(raw["services"]), c, expected_address=address)
    server_result = reverse(uart[start:])
    ingress = responder(uart[start:], server_result)
    mtu = passive_mtu(uart[start:], server_result, client_result["exchange"], sreceipt["image"] == PASSIVE_MTU_IMAGE)
    bound = (scan["verdict"] == "matching standard announcement observed" and c["slot"] in scan["same_announce_slots"]
             and client_result["linked"] and server_result.get("link_connected") == 1)
    found = bound and client_result["verdict"] == "both_services_found"
    corroborated = (ingress["records"] == 1 and ingress["primary_requests"] > 0 and
                    ingress["invalid"] == 0 and 0 < ingress["first"] <= ingress["last"] <= 0xffff)
    return dict(scope="one boot; authenticated primary service discovery", source_seconds=sreceipt["source_seconds"],
                ws63_image=sreceipt["image"], hi3372_signed=expected_image,
                sha256=dict(ws63_uart=sha(uart), **{k: sha(v) for k, v in raw.items()}),
                discovery=scan, two_endpoint_connection_observed=bound, hi3372_to_ws63=client_result,
                ws63_to_hi3372=server_result,
                ws63_passive_mtu=mtu,
                offline_recovered_primary_requests=offline_primary_requests(uart[start:], server_result),
                ws63_incoming_server_observation=ingress, client_authenticated_services_found=found,
                authenticated_primary_services_confirmed=(found and corroborated and mtu["outcome"] in
                    ("not_instrumented", "mtu_confirmed_by_client_and_server")),
                unevaluated=["bond persistence", "PCM capability", "ISO", "media security", "PCM delivery", "RF"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    args = parser.parse_args()
    try:
        report = summarize(args.trial)
    except (ValueError, KeyError, OSError) as error:
        print(json.dumps({"evidence_invalid": str(error), "authenticated_primary_services_confirmed": False}, indent=2))
        raise SystemExit(2)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["authenticated_primary_services_confirmed"] else 1)
