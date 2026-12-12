"""Check the two real demo_bmic_rx FSM handler addresses in a linked RV32 ELF."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def check(elf, tools, paths=False, media=False, start_response=False):
    media = media or start_response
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
                "media_route": ("sle_get_device_id_by_conn_id",),
                "hi3372_pcm_media_submit": ("media_route", "gle_tx_icb_data_len_get",
                    "hi3372_pcm_path_current", "gle_tx_icb_data_num_get", "sle_iso_send_data"),
                "sle_iso_send_data": ("sapi_gle_iso_send_data",),
                "gle_iso_send_data_handle": ("gle_aa_iso_send_data",),
                "gle_aa_iso_send_data": ("gle_hci_imb_data_send",),
                "gle_hci_internal_imb_data_send": ("gle_hci_iso_data_send2tl",),
                "gle_hci_iso_data_send2tl": ("gle_tx_icb_data_len_get",
                    "__RISCV_TRANSFERThunk_hci_data_send", "gle_tx_icb_num_sub"),
                "__RISCV_TRANSFERThunk_hci_data_send": ("hci_data_send",),
            })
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
    parser.add_argument("--start-response", action="store_true", help="also require the SSF START response path")
    args = parser.parse_args()
    print(json.dumps(check(args.elf, args.llvm_tools, args.paths, args.media, args.start_response), indent=2))
