#!/usr/bin/env python3
"""Create a hash-pinned weak-symbol overlay; never modify the vendor archive.

--wrap alone cannot reliably replace same-object defined calls. Four base
repairs, plus optional formal LLCP lifecycle/timing definitions, are weakened
so the new strong definitions win. Original fallbacks use explicit aliases.
The final ELF must be inspected separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / 'src/protocol/bt/controller/bgtp/ws63-liteos-app/libbgtp.a'
TOOL = ROOT / 'src/tools/bin/compiler/riscv/cc_riscv32_musl_105/cc_riscv32_musl/bin'
PIN = '017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f'
REPAIRS = {
    'evt_task_gle_iob.c.obj': ['evt_task_gle_iob_process_rx_content_isr'],
    'lm_gle_iob_disc.c.obj': ['lm_gle_send_llcp_iob_terminate_ind', 'lm_gle_iob_send_terminate_process'],
    'evt_task_gle_acb_isr.c.obj': ['evt_task_gle_acb_tx_ack_tx_node'],
}
HOST_LIB = ROOT / 'src/protocol/bt/host/gle/ws63-liteos-app/libbth_gle.a'
HOST_PIN = 'b7f381bef8098e6acdd881c040a7c391afc8b7010c5bcafb6bc43be6a6279fc0'
COMMON_LIB = ROOT/'src/protocol/bt/host/bg_common/ws63-liteos-app/libbg_common.a'
COMMON_PIN = 'c81835b9afd169ce619e09626478714a627ee82efa609035345829adf1a835e5'


def prepare_host(out):
    """Keep the original task sender under an alias; gate every relocated call."""
    if hashlib.sha256(HOST_LIB.read_bytes()).hexdigest() != HOST_PIN:
        raise RuntimeError('Host ABI hash changed; re-audit before overlaying')
    if hashlib.sha256(COMMON_LIB.read_bytes()).hexdigest() != COMMON_PIN:
        raise RuntimeError('Host FSM queue ABI hash changed; re-audit receive ownership')
    out.mkdir(parents=True, exist_ok=False)
    archive = out / HOST_LIB.name
    shutil.copy2(HOST_LIB, archive)
    obj = out / 'cs_ui.c.obj'
    obj.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',HOST_LIB,obj.name]))
    before = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',obj], text=True)
    (out/'cs_ui.before.asm').write_text(before)
    symbols = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-t',obj], text=True)
    if not any('.text.cs_task_send' in l and l.endswith(' cs_task_send') and l.startswith('00000000') for l in symbols.splitlines()):
        raise RuntimeError('Host sender section/offset no longer matches audited alias')
    subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
        '--add-symbol=native_cs_task_send=.text.cs_task_send:0,global,function',
        '--weaken-symbol=cs_task_send',obj],check=True)
    subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,obj],check=True)
    # Native tree registration copies member+2 into item+2. Type explicitly
    # claimed methods/events before that copy; preserve the original allocator.
    symbol='cs_reg_character'
    if not any(line.startswith('00000000') and '.text.'+symbol in line and line.endswith(' '+symbol) for line in symbols.splitlines()):
        raise RuntimeError('Host service registration ABI changed')
    subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
        '--add-symbol=native_'+symbol+'=.text.'+symbol+':0,global,function',
        '--weaken-symbol='+symbol,obj],check=True)
    subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,obj],check=True)
    after = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',obj], text=True)
    (out/'cs_ui.after.asm').write_text(after)
    nm = subprocess.check_output([TOOL/'riscv32-linux-musl-nm',obj],text=True)
    for symbol in ('cs_task_send','cs_reg_character'):
        if ' W '+symbol not in nm or ' T native_'+symbol not in nm:
            raise RuntimeError('Host overlay gate/alias binding mismatch: '+symbol)
    # Calls inside this object must still name cs_task_send, not a local alias.
    if 'R_RISCV_CALL\tcs_task_send' not in after and 'R_RISCV_CALL_PLT\tcs_task_send' not in after:
        raise RuntimeError('No interposable native task calls found')
    client = out / 'gle_ssap_client.c.obj'
    client.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',HOST_LIB,client.name]))
    (out/'ssap_client.before.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',client]))
    subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
        '--add-symbol=native_ssapc_exchange_info_task_send=.text.ssapc_exchange_info_task_send:0,global,function',client],check=True)
    subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,client],check=True)
    # Locate the owning object from the pinned archive rather than assume a name.
    symbol='ssapc_encode_discovery_service.isra.12'
    import re
    listing=subprocess.check_output([TOOL/'riscv32-linux-musl-nm','-A',HOST_LIB],text=True)
    owners=re.findall(r'^[^\n]*\.a:([^:]+):[0-9a-f]+ t '+re.escape(symbol)+r'$',listing,re.M)
    if len(owners)!=1: raise RuntimeError('Native discovery encoder owner changed')
    encoder=out/owners[0]
    if not encoder.exists():
        encoder.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',HOST_LIB,encoder.name]))
    (out/'discovery_encoder.before.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',encoder]))
    subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
        '--globalize-symbol='+symbol,encoder],check=True)
    subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
        '--add-symbol=native_ssapc_encode_discovery_service=.text.'+symbol+':0,global,function',
        '--weaken-symbol='+symbol,encoder],check=True)
    encoder_nm=subprocess.check_output([TOOL/'riscv32-linux-musl-nm',encoder],text=True)
    if ' W '+symbol not in encoder_nm or ' T native_ssapc_encode_discovery_service' not in encoder_nm:
        raise RuntimeError('Discovery encoder alias binding mismatch')
    (out/'discovery_encoder.after.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',encoder]))
    subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,encoder],check=True)
    manager=out/'gle_manager.c.obj'
    manager.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',HOST_LIB,manager.name]))
    (out/'gle_manager.before.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',manager]))
    symbol='gle_hci_cmd_send_proc_cbk'
    table=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-t',manager],text=True)
    if not any(line.startswith('00000000') and '.text.'+symbol in line and line.endswith(' '+symbol) for line in table.splitlines()):
        raise RuntimeError('Host command completion ABI changed')
    subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
        '--add-symbol=native_'+symbol+'=.text.'+symbol+':0,global,function','--weaken-symbol='+symbol,manager],check=True)
    manager_nm=subprocess.check_output([TOOL/'riscv32-linux-musl-nm',manager],text=True)
    if ' W '+symbol not in manager_nm or ' T native_'+symbol not in manager_nm:
        raise RuntimeError('Host command callback alias binding mismatch')
    (out/'gle_manager.after.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',manager]))
    subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,manager],check=True)
    # Command removal calls back before free, and same-object timeout paths
    # also call remove. Preserve original functions under exact aliases so
    # PCM ownership fences cover BOTH external and intra-object relocations.
    for object_name,names in (
        ('gle_hci_ui.c.obj',('gle_hci_command_send',)),
        ('gle_hci_cmd.c.obj',('gle_hci_command_remove','gle_hci_command_clear'))):
        cmd_obj=out/object_name
        cmd_obj.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',HOST_LIB,object_name]))
        table=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-t',cmd_obj],text=True)
        (out/(object_name+'.before.asm')).write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',cmd_obj]))
        for symbol in names:
            if not any(line.startswith('00000000') and '.text.'+symbol in line and line.endswith(' '+symbol) for line in table.splitlines()):
                raise RuntimeError('Command ownership ABI changed: '+symbol)
            subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
                '--add-symbol=native_'+symbol+'=.text.'+symbol+':0,global,function',
                '--weaken-symbol='+symbol,cmd_obj],check=True)
        listing=subprocess.check_output([TOOL/'riscv32-linux-musl-nm',cmd_obj],text=True)
        for symbol in names:
            if ' W '+symbol not in listing or ' T native_'+symbol not in listing:
                raise RuntimeError('Command ownership alias mismatch: '+symbol)
        (out/(object_name+'.after.asm')).write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',cmd_obj]))
        subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,cmd_obj],check=True)
    # gle_tm_init references a function defined in the same object: --wrap
    # cannot reliably intercept this registration. Keep the native fallback.
    tm=out/'gle_tm_ui.c.obj'
    tm.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',HOST_LIB,tm.name]))
    (out/'gle_tm_ui.before.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',tm]))
    symbol='gle_tm_data_recv'
    table=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-t',tm],text=True)
    if not any(line.startswith('00000000') and '.text.'+symbol in line and line.endswith(' '+symbol) for line in table.splitlines()):
        raise RuntimeError('Owned TM receive ABI changed')
    subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
        '--add-symbol=native_'+symbol+'=.text.'+symbol+':0,global,function','--weaken-symbol='+symbol,tm],check=True)
    tm_nm=subprocess.check_output([TOOL/'riscv32-linux-musl-nm',tm],text=True)
    if ' W '+symbol not in tm_nm or ' T native_'+symbol not in tm_nm:
        raise RuntimeError('Owned TM receive alias binding mismatch')
    (out/'gle_tm_ui.after.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',tm]))
    subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,tm],check=True)
    # Connection consumer is local in the pinned archive. Export its existing
    # symbol without replacing code or registration; the queue wrapper calls
    # this same original through the end of node/payload retirement.
    for object_name,symbol in [('sle_srv_cm.c.obj','btsrv_handle_sle_connection_msg'),
                               ('sle_srv_ssap_server_cb.c.obj','btsrv_handle_ssaps_msg'),
                               ('sle_srv_ssap_client.c.obj','btsrv_handle_sle_ssap_client_msg')]:
        cm=out/object_name
        cm.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',HOST_LIB,cm.name]))
        table=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-t',cm],text=True)
        if not any(line.startswith('00000000') and '.text.'+symbol in line and line.endswith(' '+symbol) for line in table.splitlines()):
            raise RuntimeError('Connection notification consumer ABI changed')
        (out/(object_name+'.before.asm')).write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',cm]))
        subprocess.run([TOOL/'riscv32-linux-musl-objcopy','--globalize-symbol='+symbol,cm],check=True)
        cm_nm=subprocess.check_output([TOOL/'riscv32-linux-musl-nm',cm],text=True)
        if ' T '+symbol not in cm_nm:raise RuntimeError('Connection consumer not exported')
        (out/(object_name+'.after.asm')).write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',cm]))
        subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,cm],check=True)
    (out/'manifest.json').write_text(json.dumps({
        'original':str(HOST_LIB),'original_sha256':HOST_PIN,
        'common_fsm':str(COMMON_LIB),'common_fsm_sha256':COMMON_PIN,
        'alias':'native_cs_task_send','weak':'cs_task_send',
        'command_completion_alias':'native_gle_hci_cmd_send_proc_cbk; owned command only',
        'command_lifetime_aliases':['native_gle_hci_command_send','native_gle_hci_command_remove','native_gle_hci_command_clear'],
        'discovery_encoder_alias':'native_ssapc_encode_discovery_service; claimed services member mask only',
        'service_registration_alias':'native_cs_reg_character; explicit claimed members only',
        'identity_alias':'native_ssapc_exchange_info_task_send (no code replacement)',
        'tm_receive_alias':'native_gle_tm_data_recv; owned native envelope lifetime gate',
        'connection_consumer_export':'btsrv_handle_sle_connection_msg (no code replacement)',
        'ssap_consumers_export':['btsrv_handle_ssaps_msg','btsrv_handle_sle_ssap_client_msg'],
        'overlay_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
        'scope':'link-time ABI adaptation; no channel binding or RF verification',
    },indent=2)+'\n')
    assert hashlib.sha256(HOST_LIB.read_bytes()).hexdigest() == HOST_PIN
    return archive


IOB_CONFIG_ALIASES = {
    'evt_task_fsm.c.obj': ['evt_task_comm_task_start'],
    'evt_task_gle_iob.c.obj': [
        'evt_task_gle_iob_init_sed', 'evt_task_gle_iob_update_sed',
        'evt_task_gle_iob_init_link_param', 'evt_task_gle_iob_create_es_task', 'evt_task_gle_iob_start_cbk',
        'evt_task_gle_iob_destory', 'evt_task_gle_iob_env_deinit',
        'evt_task_gle_iob_judge_flush', 'evt_task_gle_iob_cancel_cbk', 'evt_task_gle_iob_end_process',
        'evt_task_gle_iob_evt_cbk','evt_task_gle_iob_late_cbk','evt_task_gle_iob_sket_cbk'],
}


def initial_map_relocation_contract(text,target='memcmp'):
    """The pinned map object has ONE comparison, in this exact request body."""
    if target not in ('memcmp','ws63_initial_map_compare'):raise ValueError('invalid comparison target')
    section=None;found=[]
    for line in text.splitlines():
        m=re.fullmatch(r'RELOCATION RECORDS FOR \[(.+)\]:',line)
        if m:section=m[1]
        fields=line.split()
        if len(fields)==3 and fields[2] in ('memcmp','ws63_initial_map_compare'):
            found.append((section,fields[0],fields[1],fields[2]))
    expected=[('.text.lm_gle_req_map_upd_act','00000112','R_RISCV_CALL',target)]
    if found!=expected:raise ValueError('initial map comparison relocation changed: '+repr(found))
    return dict(section=found[0][0],offset=0x112,type=found[0][2],target=target)


def vendor_b0_copy_relocation(text, target='em_wr'):
    """Rebind the ACB programmer's single EM copy in the isolated fixture."""
    return _single_call(text, target, ('em_wr', 'ws63_vendor_b0_copy_to_em'),
                        'evt_task_gle_acb_prog_llcp', 0xcc)


def iob_length_relocation(text, target='evt_task_gle_get_rx_length'):
    return _single_call(text, target, ('evt_task_gle_get_rx_length', 'ws63_query_iob_rx_length'),
                        'evt_task_gle_iob_process_rx_desc_isr', 0x128)


def _single_call(text, target, allowed, caller, offset):
    if target not in allowed:
        raise ValueError('invalid call target in ' + caller)
    section = None
    found = []
    for line in text.splitlines():
        header = re.fullmatch(r'RELOCATION RECORDS FOR \[(.+)\]:', line)
        if header:
            section = header[1]
        fields = line.split()
        if len(fields) == 3 and fields[2] in allowed:
            found.append((section, fields[0], fields[1], fields[2]))
    if found != [('.text.'+caller, f'{offset:08x}', 'R_RISCV_CALL', target)]:
        raise ValueError(caller + ' relocation changed: ' + repr(found))
    return dict(section=found[0][0], offset=offset, relocation=found[0][2], target=target)


CANCEL_SOURCE_RELOCATIONS = {
    'evt_sched_util_ram.c.obj': [('.text.es_finetimer_get_first_target_time',0x168)],
    'evt_sched_mgr_ram.c.obj': [('.text.es_elt_cancel',0x58),('.text.es_task_insert',0xa2),
                             ('.text.es_refresh_eeq_ready_list',0x6e)],
    'evt_prog_ram.c.obj': [('.text.evt_prog_program_eeq',0x78)],
}


def cancel_source_relocations(member,text,target='es_move_to_cancel_list'):
    """Exact undefined RAM call sites only; no ROM patch or guessed caller."""
    if member not in CANCEL_SOURCE_RELOCATIONS or target not in ('es_move_to_cancel_list','ws63_native_cancel_enqueue'):
        raise ValueError('unknown CANCEL source member/target')
    section=None;found=[]
    for line in text.splitlines():
        m=re.fullmatch(r'RELOCATION RECORDS FOR \[(.+)\]:',line)
        if m:section=m[1]
        fields=line.split()
        if len(fields)==3 and fields[2] in ('es_move_to_cancel_list','ws63_native_cancel_enqueue'):
            found.append((section,int(fields[0],16),fields[1],fields[2]))
    expected=[(s,o,'R_RISCV_CALL',target) for s,o in CANCEL_SOURCE_RELOCATIONS[member]]
    if found!=expected:raise ValueError('CANCEL RAM relocation contract changed: '+repr(found))
    return found


def prepare_cancel_source(archive,out):
    records=[]
    for member in CANCEL_SOURCE_RELOCATIONS:
        obj=out/member
        obj.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',archive,member]))
        original=hashlib.sha256(obj.read_bytes()).hexdigest()
        table=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-t',obj],text=True)
        symbols=[line for line in table.splitlines() if line.endswith(' es_move_to_cancel_list')]
        if len(symbols)!=1 or '*UND*' not in symbols[0]:raise ValueError('CANCEL entry no longer undefined in '+member)
        before=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
        sites=cancel_source_relocations(member,before)
        (out/(member+'.cancel-before.reloc')).write_text(before)
        subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
            '--redefine-sym=es_move_to_cancel_list=ws63_native_cancel_enqueue',obj],check=True)
        after=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
        cancel_source_relocations(member,after,'ws63_native_cancel_enqueue')
        (out/(member+'.cancel-after.reloc')).write_text(after)
        subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,obj],check=True)
        records.append(dict(member=member,original_sha256=original,
                            overlay_sha256=hashlib.sha256(obj.read_bytes()).hexdigest(),sites=sites))
    return dict(version=1,ram_only=True,ROM_internal_calls_observed=False,members=records)


EEQ_PUSH_SITES=[('.text.es_prog_multi_eeq',0x8a),('.text.evt_prog_program_eeq',0xf8)]
def eeq_push_relocations(text,target='evt_prog_push_eeq'):
    if target not in ('evt_prog_push_eeq','ws63_native_eeq_push'):raise ValueError('unknown EEQ target')
    section=None;found=[]
    for line in text.splitlines():
        m=re.fullmatch(r'RELOCATION RECORDS FOR \[(.+)\]:',line)
        if m:section=m[1]
        p=line.split()
        if len(p)==3 and p[2] in ('evt_prog_push_eeq','ws63_native_eeq_push'):found.append((section,int(p[0],16),p[1],p[2]))
    if found!=[(s,o,'R_RISCV_CALL',target) for s,o in EEQ_PUSH_SITES]:raise ValueError('EEQ push relocations changed: '+repr(found))
    return found

def prepare_eeq_push(archive,out):
    obj=out/'evt_prog_ram.c.obj';obj.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',archive,obj.name]))
    table=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-t',obj],text=True)
    symbols=[line for line in table.splitlines() if line.endswith(' evt_prog_push_eeq')]
    if len(symbols)!=1 or '*UND*' not in symbols[0]:raise ValueError('EEQ delegate is no longer undefined')
    before=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
    sites=eeq_push_relocations(before);(out/'eeq-push-before.reloc').write_text(before)
    subprocess.run([TOOL/'riscv32-linux-musl-objcopy','--redefine-sym=evt_prog_push_eeq=ws63_native_eeq_push',obj],check=True)
    after=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
    eeq_push_relocations(after,'ws63_native_eeq_push');(out/'eeq-push-after.reloc').write_text(after)
    subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,obj],check=True)
    return dict(version=1,RAM_only=True,sites=sites,ROM_delegate='0x139104; unchanged three arguments,one original call')

def prepare(out, standard_llcp=False, native_config=False, parent_crypto=False,rx_event_observation=False,cancel_source=False,tx_mcs=False,period_cost=False,acb_timeout=False,*,vendor_b0_tx_length=False,query_media=False,vendor_turn=False):
    if type(vendor_turn) is not bool or vendor_turn and (not query_media or rx_event_observation):
        raise ValueError('Turn observation requires the protected query owner alone')
    if type(query_media) is not bool or query_media and not (standard_llcp and native_config and parent_crypto):
        raise ValueError('Query media length observation requires protected native LLCP')
    if vendor_b0_tx_length and not (standard_llcp and native_config):
        raise ValueError('B0 send length copy requires the native LLCP programmer')
    if type(acb_timeout) is not bool or acb_timeout and not (standard_llcp and native_config):
        raise ValueError('ACB timeout observation requires standard LLCP and native owner')
    if type(rx_event_observation) is not bool or rx_event_observation and not (standard_llcp and native_config):
        raise ValueError('native RX event observation requires standard LLCP and configured owner')
    if type(cancel_source) is not bool or cancel_source and not (standard_llcp and native_config):
        raise ValueError('CANCEL source requires standard LLCP and native owner')
    if type(tx_mcs) is not bool or tx_mcs and not (standard_llcp and native_config):
        raise ValueError('TX MCS requires standard LLCP and native owner')
    if type(period_cost) is not bool or period_cost and not (standard_llcp and native_config):
        raise ValueError('EEQ observation requires standard LLCP and native owner')
    digest = hashlib.sha256(LIB.read_bytes()).hexdigest()
    if digest != PIN:
        raise RuntimeError('Controller ABI hash changed; re-audit before overlaying')
    out.mkdir(parents=True, exist_ok=False)
    archive = out / 'libbgtp.a'
    shutil.copy2(LIB, archive)
    for name, symbols in REPAIRS.items():
        obj = out / name
        obj.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar', 'p', LIB, name]))
        (out/(name+'.before.asm')).write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',obj]))
        subprocess.run([TOOL/'riscv32-linux-musl-objcopy', *['--weaken-symbol='+s for s in symbols], obj], check=True)
        subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,obj], check=True)
    # Formal V2.2.0 control owns the old opcode0x22 collision. Repair probes
    # retain the legacy IMB table and receive/destruction functions unchanged.
    llcp_aliases = {
        'evt_task_gle_acb_isr.c.obj': ['evt_task_gle_acb_recv_llcp', 'evt_task_gle_acb_save_time_info',
                                      'evt_task_gle_acb_recv_data_isr'],
        'evt_task_gle_acb.c.obj': ['evt_task_gle_acb_destory', 'evt_task_gle_acb_env_deinit'],
        'evt_task_gle_iob.c.obj': ['evt_task_gle_iob_connection_established','evt_task_gle_iob_process_rx_desc_isr',
            'evt_task_gle_iob_prog_hci_data','evt_task_gle_iob_tx_node_free'],
        'lm_gle_iob_fsm_tbl.c.obj': ['lm_gle_iob_get_sta_tbl'],
        'evt_task_gle_acb_instant.c.obj': ['evt_task_gle_acb_add_instant_prog', 'evt_task_gle_acb_refresh_map_instant'],
        'lm_gle_acb_srv_map.c.obj': ['lm_gle_acb_map_instant_prog_cbk', 'lm_gle_map_ind_ack_act',
            'lm_gle_llcp_chnl_map_ind_act', 'lm_gle_acb_set_map', 'lm_gle_map_ind_ack_instant_past_act',
            'lm_gle_req_map_upd_act'],
    } if standard_llcp else {}
    aliases = {name:list(symbols) for name,symbols in llcp_aliases.items()}
    if acb_timeout:aliases.setdefault('evt_task_gle_acb.c.obj',[]).append('evt_task_gle_acb_disc_without_terminate')
    if tx_mcs:aliases.setdefault('evt_task_gle_iob.c.obj',[]).append('evt_task_gle_iob_fill_txpd')
    if native_config:
        for name,symbols in IOB_CONFIG_ALIASES.items():
            if name=='evt_task_fsm.c.obj' and not standard_llcp:continue
            aliases.setdefault(name,[]).extend(symbols)
    event_aliases=[]
    if rx_event_observation:
        event_aliases=([] if native_config else ['evt_task_gle_iob_evt_cbk'])+['evt_task_gle_iob_rx_cbk','evt_task_gle_iob_isr_cbk']
    if event_aliases:aliases.setdefault('evt_task_gle_iob.c.obj',[]).extend(event_aliases)
    if vendor_turn:
        turn_aliases=['evt_task_gle_iob_isr_cbk','evt_task_gle_iob_flush_and_free_txnode',
                      'evt_task_gle_iob_status']
        aliases['evt_task_gle_iob.c.obj'].extend(turn_aliases)
    if parent_crypto:
        aliases.setdefault('lm_gle_acb_srv_enc.c.obj',[]).append('lm_gle_acb_set_iv')
        # Same-member set_sm3_task calls must reach the checked source
        #publication order too; --wrap alone cannot replace that local edge.
        aliases.setdefault('enc_kd_sm3_ram.c.obj',[]).extend([
            'encrypt_set_hash_task','encrypt_done_sm3','encrypt_clear_sm3_tasks'])
        # ROM's fixed create/destroy trampolines resolve these RAM definitions.
        # Preserve ordinary tasks under native aliases; only the crypto entry
        # uses checked handle custody and delete-before-free ordering.
        aliases.setdefault('dts_task.c.obj',[]).extend(['dts_task_create','dts_task_destroy'])
    for name, names in aliases.items():
        obj=out/name
        # May already include the ACK repair above: extract from OVERLAY.
        obj.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',archive,name]))
        table = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-t',obj],text=True)
        for symbol in names:
            if not any(line.startswith('00000000') and '.text.'+symbol in line and
                       line.endswith(' '+symbol) for line in table.splitlines()):
                raise RuntimeError('Native alias section/offset changed: '+symbol)
            if name=='dts_task.c.obj' and symbol in ('dts_task_create','dts_task_destroy'):
                # Preserve the original FUNC st_size for bounded final-ELF
                # audits. Adding an alias normally yields size0. No same-member
                # reference may be renamed into a path bypassing the new gate.
                rel=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
                if re.search(r'^\s*[0-9a-f]+ R_RISCV_\S+\s+'+re.escape(symbol)+r'(?:\s|$)',rel,re.M):
                    raise RuntimeError('Cannot rename referenced native worker function: '+symbol)
                subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
                    '--redefine-sym='+symbol+'=native_'+symbol,
                    '--add-symbol='+symbol+'=.text.'+symbol+':0,weak,function',obj],check=True)
            else:
                subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
                    '--add-symbol=native_'+symbol+'=.text.'+symbol+':0,global,function',
                    '--weaken-symbol='+symbol,obj],check=True)
        if vendor_b0_tx_length and name == 'evt_task_gle_acb.c.obj':
            before = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump', '-r', obj], text=True)
            original = vendor_b0_copy_relocation(before)
            subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
                            '--redefine-sym=em_wr=ws63_vendor_b0_copy_to_em', obj], check=True)
            after = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump', '-r', obj], text=True)
            selected = vendor_b0_copy_relocation(after, 'ws63_vendor_b0_copy_to_em')
            (out/'vendor-b0-send-copy.json').write_text(json.dumps(dict(original=original, selected=selected),
                                                                 indent=2) + '\n')
        if query_media and name=='evt_task_gle_iob.c.obj':
            # Only this member's parser call. The adapter's own length check
            # and all other protocols still resolve the original symbol.
            before=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
            original=iob_length_relocation(before)
            subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
                '--redefine-sym=evt_task_gle_get_rx_length=ws63_query_iob_rx_length',obj],check=True)
            after=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
            selected=iob_length_relocation(after,'ws63_query_iob_rx_length')
            (out/'query-rx-length.json').write_text(json.dumps(dict(original=original,selected=selected),
                                                              indent=2)+'\n')
        if standard_llcp and name=='lm_gle_acb_srv_map.c.obj':
            # Rebind only this archive member's single request comparison.
            # No global memcmp replacement, code-byte patch or changed filter.
            before=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
            initial_map_relocation_contract(before)
            (out/'initial-map-comparison-before.txt').write_text(before)
            subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
                '--redefine-sym=memcmp=ws63_initial_map_compare',obj],check=True)
            after=subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-r',obj],text=True)
            initial_map_relocation_contract(after,'ws63_initial_map_compare')
            (out/'initial-map-comparison-after.txt').write_text(after)
        subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,obj],check=True)
    source_observation=prepare_cancel_source(archive,out) if cancel_source else {}
    if period_cost:
        (out/'eeq-push.json').write_text(json.dumps(prepare_eeq_push(archive,out),indent=2)+'\n')
    symbols = subprocess.check_output([TOOL/'riscv32-linux-musl-nm','-S',archive], text=True)
    for names in REPAIRS.values():
        for name in names:
            matches = [line for line in symbols.splitlines() if line.endswith(' '+name) and ' W ' in line]
            if len(matches) != 1:
                raise RuntimeError('Overlay symbol binding mismatch: '+name)
    for names in aliases.values():
        for name in names:
            if sum(' W ' in line and line.endswith(' '+name) for line in symbols.splitlines())!=1 or \
               sum(' T ' in line and line.endswith(' native_'+name) for line in symbols.splitlines())!=1:
                raise RuntimeError('Native alias binding mismatch: '+name)
    (out/'manifest.json').write_text(json.dumps({
        'original': str(LIB), 'original_sha256': digest, 'repairs': REPAIRS,
        'overlay_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
        'scope': 'link-time replacement, not evidence of on-air interoperability',
        'standard_llcp': standard_llcp, 'llcp_aliases': llcp_aliases,
        'initial_map_comparison':{'member':'lm_gle_acb_srv_map.c.obj','request_offset':0x112,
            'target':'ws63_initial_map_compare','scope':'opt-in first-parent preparation, native classification and constructor retained'} if standard_llcp else {},
        'native_config': native_config, 'iob_config_aliases': {name:symbols for name,symbols in IOB_CONFIG_ALIASES.items()
            if name!='evt_task_fsm.c.obj' or standard_llcp} if native_config else {},
        'parent_crypto_iv_alias': parent_crypto,
        'rx_event_observation':rx_event_observation,'rx_event_aliases':event_aliases,
        'query_rx_length':query_media,
        **({'vendor_turn_aliases':turn_aliases} if vendor_turn else {}),
        'tx_mcs_version':int(tx_mcs),
        'acb_timeout_version':int(acb_timeout),
        'cancel_source':source_observation,
    }, indent=2)+'\n')
    assert hashlib.sha256(LIB.read_bytes()).hexdigest() == PIN
    return archive


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('output', type=Path)
    print(prepare(parser.parse_args().output.resolve()))
