"""Check the two real demo_bmic_rx FSM handler addresses in a linked RV32 ELF."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def dispatch_registration(asm, wrapper, real, symbols, handler):
    """Require the producer's address and a single forwarding edge, not just symbols."""
    match = re.findall(r'\baddi\s+a0, (a[01]), (-?\d+) <'+re.escape(handler)+r'>', asm)
    if len(match)!=1:
        raise ValueError('unexpected TX FSM registration '+handler)
    register, low = match[0]
    high = re.findall(r'\blui\s+'+register+r', (\d+)\b', asm)
    if len(high)!=1 or ((int(high[0])<<12)+int(low))&0xffffffff != symbols.get(handler):
        raise ValueError('unbound TX FSM target '+handler)
    calls = re.findall(r'\bjal\s+(?:zero|ra), 0x([\da-f]+) <(dispatch_enter|'+re.escape(real)+r')>', wrapper)
    if ([s for _,s in calls]!=['dispatch_enter',real] or
            any(int(pc,16)!=symbols.get(s) for pc,s in calls)):
        raise ValueError('missing, repeated or misbound TX FSM forwarding '+handler)
    return dict(handler=handler, address=hex(symbols[handler]), forwards_to=real,
                original=hex(symbols[real]))


def check(elf, tools, paths=False, media=False, start_response=False, native_media=False, first_tx=False,
          fault_group=False, tx_handoff=False, tx_dispatch=False):
    if tx_dispatch and not tx_handoff:
        raise ValueError("TX dispatch requires the A4 handoff ledger")
    if tx_handoff and not first_tx:
        raise ValueError("A4 ledger requires --first-tx")
    if fault_group and not native_media:
        raise ValueError("fault group audit requires --native-media")
    if first_tx and not native_media:
        raise ValueError("the first TX capture requires --native-media")
    if native_media and (media or start_response):
        raise ValueError("select the native member owner or the SSF owner")
    media = media or start_response or native_media
    def read(tool, *args):
        return subprocess.check_output([tools / tool, *args, elf], text=True)

    symbols = {parts[2]: int(parts[0], 16)
               for row in read("llvm-nm", "--defined-only").splitlines()
               if len(parts := row.split()) == 3}
    rows = []
    for kind, expected in (("icb", "__wrap_hci_tl_gle_recv_icb_data_proc"),
                           ("imb", "hci_tl_gle_recv_imb_data_proc")):
        producer = "hci_tl_recv_data_buff_gle_" + kind
        asm = read("llvm-objdump", "-d", "--disassemble-symbols=" + producer)
        # The pinned product builds a1 using this LUI/ADDI pair and passes
        # it to the original FSM. A changed producer requires another audit.
        targets = re.findall(r"\blui\s+a1, (\d+)\b.*?\baddi\s+a1, a1, (-?\d+)\b"
                             r".*?\bjal\s+ra, [^\n]*fsm_event_func_external", asm, flags=re.S)
        if len(targets) != 1:
            raise ValueError(f"unrecognized FSM handler construction in {producer}")
        high, low = map(int, targets[0])
        address = ((high << 12) + low) & 0xffffffff
        if symbols.get(expected) != address:
            raise ValueError(f"{producer} installs {address:#x}, expected {expected}")
        rows.append({"producer": producer, "handler": expected, "address": hex(address)})
    result = {"elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest(), "registrations": rows}
    if paths or media:
        edges = {
            "hi3372_pcm_path_setup": ("resolve_pcm_handles", "sle_iso_set_data_path"),
            "hi3372_pcm_path_remove": ("pcm_handles_match", "sle_iso_remove_data_path"),
            "hi3372_pcm_path_result": ("pcm_handles_match",),
            "resolve_pcm_handles": ("sle_iso_get_link_hdl",),
            "hi3372_pcm_sdu_bind": ("hi3372_pcm_path_current",),
            "gle_iso_set_data_path_handle": ("gle_aa_iso_set_data_path",),
            "gle_iso_remove_data_path_handle": ("gle_aa_iso_remove_data_path",),
        }
        if start_response:
            edges["hi3372_pcm_media_start_respond"] = (
                "audio_as_owner_method", "audio_as_owner_channel_take", "hi3372_pcm_media_sink_start",
                "bs_sle_ssaps_send_method_response", "audio_as_owner_channel_finish",
                "audio_as_owner_channel_fault", "hi3372_pcm_sdu_stop")
        if media:
            edges.update({
                "hi3372_pcm_media_sink_start": ("media_route", "hi3372_pcm_sdu_bind"),
                "hi3372_pcm_media_submit": ("media_route", "gle_tx_icb_data_len_get",
                    "hi3372_pcm_path_current", "gle_tx_icb_data_num_get", "sle_iso_send_data"),
                "sle_iso_send_data": ("sapi_gle_iso_send_data",),
                "gle_iso_send_data_handle": ("gle_aa_iso_send_data",),
                "gle_aa_iso_send_data": ("gle_hci_imb_data_send",),
                "gle_hci_internal_imb_data_send": ("gle_hci_iso_data_send2tl",),
            })
            send = "__wrap_hci_data_send" if native_media else "hci_data_send"
            thunk = "__RISCV_TRANSFERThunk_" + send
            edges["gle_hci_iso_data_send2tl"] = ("gle_tx_icb_data_len_get", thunk, "gle_tx_icb_num_sub")
            edges[thunk] = (send,)
            if native_media:
                # This owner checks the authenticated parent and the installed
                # set/slot/member instead of looking up an SSF device ID.
                edges.update({
                    send: ("hci_data_send",),
                    "parent_locked": ("__RISCV_TRANSFERThunk_hi3372_control_authorized_locked",),
                    "__RISCV_TRANSFERThunk_hi3372_control_authorized_locked": ("hi3372_control_authorized_locked",),
                    "hi3372_local_associate": ("hi3372_peer_iso_paths_current",),
                    "hi3372_peer_iso_borrow": ("hi3372_peer_iso_paths_current",),
                    "__RISCV_TRANSFERThunk_hi3372_peer_iso_borrow": ("hi3372_peer_iso_borrow",),
                    "hi3372_local_duplex": ("__RISCV_TRANSFERThunk_hi3372_peer_iso_borrow",
                        "hi3372_pcm_media_sink_start", "hi3372_control_media_finish", "hi3372_pcm_media_submit"),
                    "hi3372_peer_run_open": ("hi3372_local_duplex", "hi3372_local_stop", "hi3372_local_sample"),
                    "hi3372_local_source_started": ("hi3372_local_sample",),
                    "hi3372_local_sample": ("hi3372_pcm_sdu_sample_locked",
                        "__RISCV_TRANSFERThunk_gle_tx_icb_data_num_get"),
                    "__wrap_hci_tl_gle_recv_icb_data_proc": ("fsm_free",),
                })
                if fault_group:
                    edges["hi3372_peer_run_open"] += ("hi3372_peer_media_cancel_lost_locked",)
                    edges.update({
                        "hi3372_caps_query": ("hi3372_peer_iso_group_retire",),
                        "hi3372_peer_iso_group_retire": ("hi3372_configure_fault_closed_locked",
                            "hi3372_local_fault_quiet_locked", "gle_tx_icb_data_num_get", "sle_iso_remove_group"),
                        "hi3372_configure_fault_closed_locked": ("hi3372_control_media_fault_closed_locked",),
                        "hi3372_local_fault_quiet_locked": ("hi3372_pcm_sdu_sample_locked",),
                    })
                layout = {}
                objects = read("llvm-nm", "--defined-only", "--print-size").splitlines()
                expected_records = [("hi3372_media_boundary",544), ("hi3372_media_record",960),
                                    ("hi3372_local_audio_record",52), ("hi3372_first_icb",24)]
                if first_tx:
                    expected_records.append(("hi3372_first_tx_icb",400))
                    edges[send] += ("hi3372_control_authorized_locked",)
                if tx_handoff:
                    expected_records.append(("hi3372_tx_handoff",240))
                    # This link reaches the same authorization gate directly from
                    # parent_locked. The transport observer still uses its thunk.
                    edges["parent_locked"] = ("hi3372_control_authorized_locked",)
                    edges[send] += ("handoff_owner_locked",)
                    edges["handoff_owner_locked"] = ("hi3372_peer_media_live_locked",
                        "__RISCV_TRANSFERThunk_hi3372_control_authorized_locked")
                    asm = read("llvm-objdump", "-d", "--disassemble-symbols=" + send)
                    calls = re.findall(r"\bjal\s+ra, 0x[0-9a-f]+ <(handoff_owner_locked|hci_data_send)>", asm)
                    if calls.count("hci_data_send") != 1 or calls.count("handoff_owner_locked") != 2:
                        raise ValueError("need a single real send and two owner checks")
                if tx_dispatch:
                    expected_records.append(("hi3372_tx_dispatch",216))
                    result["tx_registrations"] = []
                    for producer,real in (("sapi_gle_iso_send_data","gle_iso_send_data_handle"),
                                          ("gle_hci_imb_data_send","gle_hci_internal_imb_data_send")):
                        handler = "__wrap_"+real
                        reg = dispatch_registration(
                            read("llvm-objdump","-d","--disassemble-symbols="+producer),
                            read("llvm-objdump","-d","--disassemble-symbols="+handler),
                            real,symbols,handler)
                        result["tx_registrations"].append(dict(producer=producer,**reg))
                for name, size in expected_records:
                    hits = [row.split() for row in objects if row.split()[-1:] == [name]]
                    if len(hits)!=1 or int(hits[0][1],16)!=size or hits[0][2] not in ("B","b"):
                        raise ValueError("unexpected native media record: "+name)
                    layout[name] = dict(address=hex(int(hits[0][0],16)), size=size)
                result["native_layout"] = layout
            else:
                edges["media_route"] = ("sle_get_device_id_by_conn_id",)
        for caller, targets in edges.items():
            asm = read("llvm-objdump", "-d", "--disassemble-symbols=" + caller)
            for target in targets:
                if not re.search(r"\bjal\s+(?:ra|zero), 0x[0-9a-f]+ <" + target + ">", asm):
                    raise ValueError(f"missing SDK call or tail call {caller} -> {target}")
        result["path_calls"] = edges
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("llvm_tools", type=Path)
    parser.add_argument("--paths", action="store_true", help="also verify native path requests and START gate")
    parser.add_argument("--media", action="store_true", help="verify the combined SSAP and SDU media adapters")
    parser.add_argument("--native-media", action="store_true", help="verify the FangGe G owner and exit records")
    parser.add_argument("--first-tx", action="store_true", help="require the first native ICB TX record and owner guard")
    parser.add_argument("--tx-handoff", action="store_true", help="check the single A4 transport and PSN ledger")
    parser.add_argument("--tx-dispatch", action="store_true", help="verify both pre-A4 FSM callbacks")
    parser.add_argument("--fault-group", action="store_true", help="require the fault retirement owner and guard calls")
    parser.add_argument("--start-response", action="store_true", help="also require the SSF START response path")
    args = parser.parse_args()
    print(json.dumps(check(args.elf, args.llvm_tools, args.paths, args.media, args.start_response,
                           args.native_media, args.first_tx, args.fault_group, args.tx_handoff,
                           args.tx_dispatch), indent=2))
