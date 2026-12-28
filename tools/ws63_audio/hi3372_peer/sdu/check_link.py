"""Check the two real demo_bmic_rx FSM handler addresses in a linked RV32 ELF."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


HCI_TX = 'gle_hci_internal_imb_data_send'
SPLIT_TX = 'gle_hci_iso_data_send2tl'
MEMBER_LOOKUP = 'gle_dm_iso_get_member_info_from_group_by_member_id'
THUNK = '__RISCV_TRANSFERThunk_'


def return_path(read, symbols):
    """Pin the OEM Host consumer, including the common *local* free on rejection.

    The SDK can move these functions at link time. Keep the actual encodings
    of every branch and register move. Normalize cross-function JALs only
    after checking their target names; inspect both out-of-line tail jumps
    at the actual call targets because different thunks can share a name.
    """
    names = (HCI_TX, MEMBER_LOOKUP, SPLIT_TX, 'btos_free')
    text = read('llvm-objdump','-d','--disassemble-symbols='+','.join(names))
    insn = re.compile(r'^([0-9a-f]+): ((?:[0-9a-f]{2} )+)\s*(\S+)\s*(.*)$',re.M)
    jumps = {}
    digest = hashlib.sha256()
    for name in names:
        marker = f'{symbols[name]:08x} <{name}>:\n'
        if text.count(marker) != 1:
            raise ValueError('missing Host function '+name)
        body = text.split(marker)[1].split('\n\n')[0]
        pc = symbols[name]
        for address, raw, op, args in insn.findall(body):
            if int(address,16) != pc:
                raise ValueError('gap in Host function '+name)
            data = bytes.fromhex(raw)
            call = re.fullmatch(r'(ra|zero|t0), 0x([a-f0-9]+) <(\w+)>',args)
            offset = pc - symbols[name]
            if op == 'jal' and call:
                reg, dest, label = call.groups()
                target = int(dest,16)
                if not label.startswith((THUNK,'OUTLINED_FUNCTION_')) and symbols.get(label) != target:
                    raise ValueError('Host JAL target changed '+label)
                jumps[name,offset] = target
                digest.update(f'{offset}:{reg}:{label}'.encode())
            elif name == 'btos_free' and offset in (0x38,0x3c):
                # The heap statistics logger uses a relocated AUIPC/JALR pair.
                mask, opcode = (0xfff,0x97) if offset==0x38 else (0xfffff,0x80e7)
                if int.from_bytes(data,'little') & mask != opcode:
                    raise ValueError('btos_free logger no longer returns')
            else:
                digest.update(data)
            pc += len(data)
    if digest.hexdigest() != 'c493ded98c558a986dfdfdcbdb9c7f8b5a54660accd603c9f70804c03458aa43':
        raise ValueError('changed demo_bmic_rx TX return path '+digest.hexdigest())

    def tail(caller,offset,target):
        pc = jumps[caller,offset]
        asm = read('llvm-objdump','-d',f'--start-address={pc}',f'--stop-address={pc+8}')
        code = {int(a,16):(op,args) for a,_,op,args in insn.findall(asm)}
        if target == 'osal_kfree':
            first = re.fullmatch(r't3, (\d+)',code[pc][1])
            last = re.match(r'zero, t3, (-?\d+)\b',code[pc+4][1])
            ok = (code[pc][0]=='auipc' and code[pc+4][0]=='jalr' and first and last and
                  (pc+(int(first[1])<<12)+int(last[1])) & 0xffffffff == symbols[target])
        else:
            ok = code[pc] == ('jal',f'zero, {symbols[target]:#x} <{target}>')
        if not ok:
            raise ValueError('unexpected Host transfer to '+target)
        return dict(site=hex(symbols[caller]+offset),thunk=hex(pc),target=hex(symbols[target]))
    return dict(sha256=digest.hexdigest(), member_state_gate=hex(symbols[HCI_TX]+0x48),
                unicast_send_state=6,a4=tail(SPLIT_TX,0x8e,'__wrap_hci_data_send'),
                debit=hex(symbols[SPLIT_TX]+0x92),pending=hex(symbols[SPLIT_TX]+0xa0),
                message=tail(HCI_TX,0x6c,'btos_free'),heap=tail('btos_free',0x44,'osal_kfree'),
                scope='Pinned Host code only. A return is neither a Controller completion nor an RF ACK.')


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


def checked_owner_route(read, symbols):
    """Follow the particular parent_locked tail call. Thunk names are not unique."""
    owner = 'hi3372_control_authorized_locked'
    asm = read('llvm-objdump','-d','--disassemble-symbols=parent_locked')
    sites = re.findall(r'^([a-f0-9]+):.*\bjal\s+zero, 0x([a-f0-9]+) <((?:'+THUNK+')?'+owner+')>$',asm,re.M)
    if len(sites)!=1:
        raise ValueError('unbound parent authorization')
    site,dest,name = sites[0]
    address = int(dest,16)
    route = dict(site=site,call=name,target=symbols[owner])
    if name == owner:
        if address != symbols[owner]:
            raise ValueError('wrong direct authorization address')
    else:
        stub = read('llvm-objdump','-d',f'--start-address={address}',f'--stop-address={address+4}')
        if not re.search(r'^'+dest+r':.*\bjal\s+zero, '+hex(symbols[owner])+r' <'+owner+'>$',
                         stub,re.M):
            raise ValueError('wrong parent authorization thunk')
        route['thunk'] = address
    return route


def check(elf, tools, paths=False, media=False, start_response=False, native_media=False, first_tx=False,
          fault_group=False, tx_handoff=False, tx_dispatch=False, retire_host_drop=False, media_restart=False,
          restart_queue=False, restart_slots=False, stock_peer_ft2_2m=False, first_phase=False,
          restart_edge=False):
    if restart_edge and not first_phase:
        raise ValueError("restart edge requires first phase")
    if first_phase and not stock_peer_ft2_2m:
        raise ValueError("first phase requires the FT2 member")
    if stock_peer_ft2_2m and not restart_slots:
        raise ValueError("FT2 requires the complete retained-slot audit")
    if restart_slots and not restart_queue:
        raise ValueError("restart slots require the retained queue audit")
    if restart_queue and not media_restart:
        raise ValueError("queue observations require the retained member audit")
    if media_restart and not retire_host_drop:
        raise ValueError("restart requires the full Host retirement and dispatch audit")
    if retire_host_drop and not (fault_group and tx_dispatch):
        raise ValueError('Host cancellation requires both dispatch and fault ownership checks')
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
    if any(stock_peer_ft2_2m != (name in symbols) for name in ("hi3372_ft2_events","hi3372_ft2_sed")):
        raise ValueError("FT2 profile and linked events disagree")
    if restart_slots != ("hi3372_restart_slots" in symbols):
        raise ValueError("restart slots profile and linked witness disagree")
    if restart_edge != ("hi3372_restart_probe" in symbols):
        raise ValueError("restart profile and probe disagree")
    if first_phase != ("hi3372_first_phase" in symbols):
        raise ValueError("first phase profile and witness disagree")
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
                # Current builds require this symbol. Keep inspection of old
                # binaries reproducible without crediting them with this edge.
                if "hi3372_pcm_sdu_commit_start_locked" in symbols:
                    edges["hi3372_local_duplex"] += ("hi3372_pcm_sdu_commit_start_locked",)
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
                if media_restart:
                    expected_records += [("hi3372_media_methods",144), ("hi3372_rx_lead",64),
                                         ("hi3372_first_media_methods",144), ("hi3372_first_rx_lead",64),
                                         ("hi3372_first_media_boundary",544), ("hi3372_first_media_record",960)]
                    edges["run_started_window"] = edges["hi3372_peer_run_open"]
                    edges["hi3372_peer_run_open"] = ("hi3372_local_rearm", "run_started_window")
                    edges["hi3372_local_rearm"] = ("hi3372_peer_media_restart_locked",
                                                    "hi3372_pcm_sdu_sample_locked")
                    edges["hi3372_peer_media_restart_locked"] = ("hi3372_peer_media_drained_locked",
                                                                   "tx_settled_locked")
                    edges["hi3372_local_duplex"] += ("hi3372_pcm_media_sink_restart",)
                    edges["hi3372_pcm_media_sink_restart"] = ("hi3372_pcm_sdu_restart",)
                    edges["channel_method"] = ("hi3372_control_media_restart_locked",)
                    if restart_queue:
                        expected_records.append(("hi3372_restart_queue",648))
                        if restart_slots:
                            expected_records.append(("hi3372_restart_slots",64))
                            if stock_peer_ft2_2m:
                                expected_records.extend((("hi3372_ft2_events",96),("hi3372_ft2_sed",96)))
                            if first_phase:
                                expected_records.append(("hi3372_first_phase",536))
                                if restart_edge:
                                    expected_records.append(("hi3372_restart_probe",248))
                                edges["hi3372_local_duplex"] += ("first_phase_origin","phase_snapshot")
                            edges["hi3372_local_duplex"] += ("bind_restart_slots",)
                            edges["bind_restart_slots"] = ("queue_fields", "hi3372_peer_media_slots_locked")
                            edges["hi3372_peer_media_slots_locked"] = ("hi3372_peer_media_drained_locked",)
                        edges["hi3372_local_duplex"] += ("restart_idle",)
                        edges["restart_idle"] = ("queue_fields",)
                        edges["hi3372_control_media_restart_locked"] = ("reverse_reply_locked",)
                        edges["hi3372_control_media_fault_closed_locked"] = ("reverse_reply_locked",)
                if first_tx:
                    expected_records.append(("hi3372_first_tx_icb",400))
                    edges[send] += ("hi3372_control_authorized_locked",)
                if tx_handoff:
                    expected_records.append(("hi3372_tx_handoff",400 if media_restart else 240))
                    result['parent_route'] = checked_owner_route(read,symbols)
                    edges["parent_locked"] = (result['parent_route']['call'],)
                    edges[send] += ("handoff_owner_locked",)
                    edges["handoff_owner_locked"] = ("hi3372_peer_media_live_locked",
                        "__RISCV_TRANSFERThunk_hi3372_control_authorized_locked")
                    asm = read("llvm-objdump", "-d", "--disassemble-symbols=" + send)
                    calls = re.findall(r"\bjal\s+ra, 0x[0-9a-f]+ <(handoff_owner_locked|hci_data_send)>", asm)
                    if calls.count("hci_data_send") != 1 or calls.count("handoff_owner_locked") != 2:
                        raise ValueError("need a single real send and two owner checks")
                if tx_dispatch:
                    expected_records.append(("hi3372_tx_dispatch",336 if media_restart else 216))
                    # New builds require this symbol separately. Keep the old
                    # sealed ELF layouts exactly replayable when it is absent.
                    if "hi3372_tx_first_order" in symbols:
                        expected_records.append(("hi3372_tx_first_order",76))
                    result['host_return'] = return_path(read,symbols)
                    if retire_host_drop:
                        # In this link both branches call the shared credit checker.
                        retire = 'hi3372_peer_iso_group_retire'
                        terminal = 'terminal_host_cancel_locked'
                        settled = 'lost_credit_settled_locked'
                        edges[retire] = tuple(settled if k=='gle_tx_icb_data_num_get' else k
                                              for k in edges[retire]) + (terminal,)
                        edges[settled] = ('gle_tx_icb_data_num_get',)
                        edges[terminal] = ('hi3372_local_fault_tx_matches_locked',)
                        expected = [terminal,settled,'sle_iso_remove_group',terminal]
                        extra = ''
                        if media_restart:
                            # Both terminal cancellation gates tail-call the same
                            # checker as the clean, complete second-window path.
                            edges['tx_settled_locked'] = edges[terminal]
                            edges[terminal] = ('tx_settled_locked',)
                            edges[retire] += ('tx_settled_locked',)
                            expected.insert(1, 'tx_settled_locked')
                            extra = '|tx_settled_locked'
                        asm = read('llvm-objdump','-d','--disassemble-symbols='+retire)
                        order = re.findall(r'\bjal\s+ra, 0x([a-f0-9]+) <('+terminal+'|'+settled+
                                           extra+r'|sle_iso_remove_group)>',asm)
                        if ([name for _,name in order] != expected
                                or any(int(pc,16)!=symbols[name] for pc,name in order)):
                            raise ValueError('unbound pre/post cancellation or Controller retirement')
                        result['fault_retirement'] = order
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
                    if name=="hi3372_restart_probe" and int(hits[0][0],16)%8:
                        raise ValueError("restart probe alignment")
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
    parser.add_argument("--media-restart", action="store_true", help="check the retained-member edges and v2 ledgers")
    parser.add_argument("--restart-queue", action="store_true", help="verify the RQ01 task sampler and second reverse reply gate")
    parser.add_argument("--restart-slots", action="store_true", help="verify the second START slot witness")
    parser.add_argument("--stock-peer-ft2-2m", action="store_true", help="require the FT2 event pair")
    parser.add_argument("--restart-edge", action="store_true", help="require bounded restart snapshots")
    parser.add_argument("--first-phase", action="store_true", help="require phase acquisition and the submit brackets")
    parser.add_argument("--retire-host-drop", action="store_true", help="check local cancellation owner and credit fence")
    parser.add_argument("--fault-group", action="store_true", help="require the fault retirement owner and guard calls")
    parser.add_argument("--start-response", action="store_true", help="also require the SSF START response path")
    args = parser.parse_args()
    print(json.dumps(check(args.elf, args.llvm_tools, args.paths, args.media, args.start_response,
                           args.native_media, args.first_tx, args.fault_group, args.tx_handoff,
                           args.tx_dispatch, args.retire_host_drop, args.media_restart, args.restart_queue,
                           args.restart_slots, args.stock_peer_ft2_2m, args.first_phase, args.restart_edge), indent=2))
