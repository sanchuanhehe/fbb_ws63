"""Check one authenticated source CONFIGURE response and its WS63-side state."""
import argparse
import json
from pathlib import Path

from compare_capabilities import review as review_capabilities
from compare_services import sha, ws63_events
from observe_3372 import (CONFIG_SIGNED, CONTROLLER_IMAGES, DUPLEX_SIGNED, NATIVE_GROUP_SIGNED, NATIVE_INCOMING_IMAGES,
                         NATIVE_PARENT_SIGNED, SOURCE_SIGNED)
from read_connection import decode_configuration


def review(trial):
    client = trial/"observed-3372"
    receipt = json.loads((client/"result.json").read_text())
    if receipt["hi3372_signed_sha256"] not in (CONFIG_SIGNED, SOURCE_SIGNED, DUPLEX_SIGNED, NATIVE_PARENT_SIGNED,
                                                NATIVE_GROUP_SIGNED, *NATIVE_INCOMING_IMAGES, *CONTROLLER_IMAGES):
        raise ValueError("expected the frozen Hi3372 source configuration ABI")
    raw = (client/"configuration.bin").read_bytes()
    if sha(raw) != receipt["configuration_sha256"]:
        raise ValueError("Hi3372 configuration record hash mismatch")
    config = decode_configuration(raw)
    caps = review_capabilities(trial)
    result = dict(confirmed=False, client=config, capability_outcome=caps["outcome"],
                  source_seconds=caps["services"]["source_seconds"])
    selected = caps.get("directions",{}).get("local_rx_remote_source",{})
    if not (config["initialized"] and selected.get("compatible")):
        return dict(result, outcome="client_source_not_ready")
    services = caps["services"]
    link = services["hi3372_to_ws63"]
    if ((config["generation"],config["client"],config["conn"]) !=
            (link["generation"],link["client_id"],link["local_conn"])):
        raise ValueError("configuration lost the authenticated connection identity")
    expected = bytes((1,1,selected["selected_from_peer"]["ap"],0)).hex()
    if (config["phase_name"] != "configured" or config["response"] != expected or config["call_rc"]):
        return dict(result, outcome="client_configuration_incomplete")
    uart = (trial/"observe/23121309.uart.bin").read_bytes()
    if sha(uart) != services["sha256"]["ws63_uart"]:
        raise ValueError("WS63 raw UART hash mismatch")
    server = services["ws63_to_hi3372"]
    conn = str(server["local_conn"])
    gen = str(server["generation"])
    bound = ws63_events(uart,"QUERY_SOURCE_BOUND")
    if len(bound)!=1 or bound[0].get("generation")!=gen or bound[0].get("ap")!="1":
        return dict(result,outcome="source_owner_unverified")
    prefix = f"[AUDIOCTRL] CONNECTION id={conn} state=".encode()
    lines = uart.splitlines()
    boundaries = [(i,line[len(prefix):].split()[0]) for i,line in enumerate(lines) if line.startswith(prefix)]
    if [state for _,state in boundaries] != [b"1",b"2"]:
        return dict(result,outcome="source_owner_unverified")
    replies = ws63_events(b"\n".join(lines[boundaries[0][0]:boundaries[1][0]]),"PCM_CONFIG_SERVE")
    matches = [row for row in replies if row.get("handle")==str(config["handle"])
               and row.get("request","")[:6]=="010101" and row.get("response")==expected
               and all(row.get(key)==val for key,val in (("error","0"),("ap1","7"),("ap2","0"),("irq","0")))]
    result["server_replies"] = replies
    result["confirmed"] = len(matches)==1
    return dict(result,outcome="configured_on_both_endpoints" if result["confirmed"] else "server_reply_unverified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial",type=Path)
    args = parser.parse_args()
    try:
        result = review(args.trial)
    except (ValueError,OSError,KeyError,TypeError) as error:
        print(json.dumps(dict(outcome="invalid_evidence",error=str(error)),indent=2))
        raise SystemExit(2)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["confirmed"] else 1)
