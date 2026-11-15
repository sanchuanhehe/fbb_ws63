#!/usr/bin/env python3
"""Read-only Controller KDF/task/message ABI witnesses, never a recovery fence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from audit_timer import ROM_PIN
from compiled_evidence import Functions,edge,literal
from firmware_equivalence import allocated_bytes
from prepare_overlay import LIB,PIN,ROOT,TOOL
from provenance import repository_state
from stack_audit import instructions

FUNCTIONS={
    'select':('lm_gle_acb_srv_enc.c.obj','lm_gle_acb_set_sk_hash_task'),
    'delete':('lm_gle_acb_srv_enc.c.obj','lm_gle_del_enc_change_srv_fsm_act'),
    'submit':('enc_kd_sm3_ram.c.obj','encrypt_set_hash_task'),
    'adapter':('enc_kd_sm3_ram.c.obj','encrypt_set_sm3_task'),
    'execute':('enc_kd_sm3_ram.c.obj','encrypt_execute_sm3'),
    'done':('enc_kd_sm3_ram.c.obj','encrypt_done_sm3'),
}
ROM_FUNCTIONS={
    'derive':(0x138d32,0x138d62),
    'cancel':(0x138d8c,0x138df0),
    'aes_submit':(0x1387d0,0x138848),
    'aes_done':(0x138758,0x1387d0),
    'process':(0x138c20,0x138c88),
    'basic':(0x13f7f6,0x13f818),
    'enqueue':(0x13f780,0x13f7b6),
    'dispatch':(0x13f510,0x13f562),
}


def _ins(text,address,op,args):
    return any(a==address and o==op and s==args for a,o,s in instructions(text))


def _call(text,address,target):
    return (_ins(text,address,'auipc','ra,0x0') and _ins(text,address+4,'jalr','ra') and
        len(re.findall(r'^\s*'+format(address,'x')+r': R_RISCV_CALL\s+'+
            re.escape(target)+r'\s*$',text,re.M))==1)


def archive_contract(parts):
    for key,(_,name) in FUNCTIONS.items():
        text=parts[key]
        if (text.count('Disassembly of section .text.'+name+':')!=1 or
                len(re.findall(r'^00000000 <'+re.escape(name)+r'>:$',text,re.M))!=1):
            raise ValueError('exact original Controller function required: '+name)
        code=instructions(text)
        if len({a for a,_,_ in code})!=len(code):raise ValueError('duplicate archive instruction address')
    def i(key,a,op,arg):return _ins(parts[key],a,op,arg)
    def c(key,a,target):return _call(parts[key],a,target)
    checks={
        'select_branches_on_derivation_not_final_cipher':i('select',0x1a,'bnei','a1,1,70 <.L12>') and
            i('select',0x1e,'lbu','a0,2(a2)') and i('select',0x22,'beqi','a0,1,5e <.L15>'),
        'both_submit_calls_preserve_tag_and_callback':c('select',0x2e,'encrypt_set_hash_task') and
            c('select',0x66,'encrypt_set_key_deriv_algo_task') and i('select',2,'lui','s1,0x500') and
            i('select',0x18,'or','s1,s1,a0') and
            i('select',0x96,'mv','a3,s1') and bool(re.search(
                r'^\s*90: R_RISCV_48_LLUI\s+lm_gle_acb_retrieve_sk\s*$',parts['select'],re.M)),
        'native_service_delete_calls_tag_cancel':i('delete',0,'lw','a0,4(a1)') and
            bool(re.search(r'^\s*2: R_RISCV_CALL\s+encrypt_cancel_key_deriv_algo_tasks\s*$',parts['delete'],re.M)),
        'ram_allocates80':i('submit',4,'li','a0,80') and c('submit',0x10,'dts_malloc'),
        'ram_tag_callback_at52_56':i('submit',0x2a,'sw','s1,52(s0)') and i('submit',0x2c,'sw','s2,56(s0)'),
        'ram_publish_precedes_message_allocation':c('submit',0x48,'list_insert_back') and
            c('submit',0x5a,'fsm_msg_alloc') and i('submit',0x64,'bnez','a0,7e <.L3>') and
            bool(re.search(r'^\s*6a: R_RISCV_CALL\s+dts_free\s*$',parts['submit'],re.M)),
        'ram_adapter_inserts_hash_algorithm0':all(i('adapter',a,op,arg) for a,op,arg in (
            (0,'mv','a4,a3'),(2,'mv','a3,a2'),(4,'mv','a2,a1'),(6,'mv','a1,a0'),(8,'li','a0,0'))),
        'ram_execute_self_message_has_algorithm_byte':i('execute',0x2a,'li','a0,1') and c('execute',0x2c,'fsm_msg_alloc') and
            i('execute',0x38,'l.li','a1,0x39ffff') and i('execute',0x3e,'sb','zero,0(a0)') and
            i('execute',0x42,'l.li','a2,0xb004f') and i('execute',0x48,'mv','a0,a1') and c('execute',0x4a,'fsm_send_msg'),
        'ram_done_callback_then_owner_message_then_pop_free':i('done',0x50,'lw','a5,56(s0)') and
            i('done',0x52,'lw','a2,52(s0)') and i('done',0x54,'jalr','a5') and
            i('done',0x56,'lw','a1,52(s0)') and i('done',0x58,'l.li','a2,0xb004f') and
            i('done',0x5e,'l.li','a0,0x39ffff') and c('done',0x64,'fsm_send_basic_msg') and
            c('done',0x78,'list_pop') and c('done',0x84,'dts_free'),
    }
    if not all(checks.values()):raise ValueError('Controller archive witness changed: '+repr(checks))
    return checks


def rom_contract(parts):
    for key,(lo,hi) in ROM_FUNCTIONS.items():
        code=instructions(parts[key]);addresses=[a for a,_,_ in code]
        if (not code or addresses[0]!=lo or len(set(addresses))!=len(addresses) or
                any(not lo<=a<hi for a in addresses)):
            raise ValueError('exact bounded ROM function required: '+key)
    def all_i(key,rows):return all(_ins(parts[key],*r) for r in rows)
    checks={
        'derive_dispatch_is_table8_stride24':all_i('derive',(
            (0x138d3a,'bgeui','a5,2,0x138d60'),(0x138d3e,'l.li','a6,0x1802e8'),
            (0x138d44,'muliadd','a5,a6,a5,24'),(0x138d48,'lw','a5,8(a5)'),
            (0x138d5c,'mv','a3,a4'),(0x138d5e,'jr','a5'))),
        'cancel_two_queues_by_exact_tag52':all_i('cancel',(
            (0x138d8e,'mv','s2,a0'),(0x138d96,'l.li','a5,0x1802e8'),(0x138d9e,'lw','s0,4(a5)'),
            (0x138da2,'addi','s1,s1,24'),(0x138da4,'bnei','s1,48,0x138d96'),
            (0x138dda,'lw','a5,52(a0)'),(0x138dde,'bne','a5,s2,0x138de8'),
            (0x138de2,'jal','ra,0x136706'),(0x138dea,'jal','ra,0x13474a'))),
        'aes_allocates64_and_message_before_publish':all_i('aes_submit',(
            (0x1387d4,'li','a0,64'),(0x1387de,'jal','ra,0x1366fc'),(0x1387f4,'sw','s1,52(s0)'),
            (0x1387f6,'sw','s2,56(s0)'),(0x138800,'jal','ra,0x13f5c4'),
            (0x138806,'bnez','a0,0x138818'),(0x13880c,'j','0x136706'),
            (0x138824,'jal','ra,0x13474a'),(0x138834,'sb','a5,0(s1)'))),
        'aes_callback_owner_message_pop_free_order':all_i('aes_done',(
            (0x138786,'lw','a5,56(s0)'),(0x138788,'lw','a2,52(s0)'),(0x13878e,'jalr','a5'),
            (0x138790,'lw','a1,52(s0)'),(0x138792,'l.li','a2,0xb004f'),
            (0x138798,'l.li','a0,0x39ffff'),(0x13879e,'jal','ra,0x13f7f6'),
            (0x1387a4,'jal','ra,0x134790'),(0x1387a8,'jal','ra,0x136706'))),
        'aes_separate_self_kick_has_byte1':all_i('aes_done',(
            (0x1387ae,'jal','ra,0x13f5c4'),(0x1387b6,'li','a5,1'),
            (0x1387b8,'l.li','a1,0x39ffff'),(0x1387be,'sb','a5,0(a0)'),
            (0x1387c0,'l.li','a2,0xb004f'),(0x1387c6,'mv','a0,a1'),(0x1387ca,'j','0x13f7d8'))),
        'basic_allocates20_without_algorithm_payload':all_i('basic',(
            (0x13f7fa,'li','a0,20'),(0x13f800,'jal','ra,0x1366fc'),
            (0x13f806,'addi','a3,a0,20'),(0x13f812,'j','0x13f7d8'))),
        'message_header_source8_destination12_event4':all_i('enqueue',(
            (0x13f784,'sw','a0,-12(a3)'),(0x13f788,'sw','a1,-8(a3)'),(0x13f78c,'sw','a2,-16(a3)'))),
        'dispatch_selects_destination_and_frees_after_handler':all_i('dispatch',(
            (0x13f532,'lw','a0,12(s1)'),(0x13f534,'jal','ra,0x13f4ae'),
            (0x13f546,'mv','a1,s1'),(0x13f548,'jalr','a5'),
            (0x13f55a,'mv','a0,s1'),(0x13f55c,'jal','ra,0x136706'))),
        'crypto_process_selects_algorithm_and_done_then_start':all_i('process',(
            (0x138c22,'lbu','a5,20(a1)'),(0x138c26,'bgeui','a5,2,0x138c46'),
            (0x138c48,'bnei','a4,79,0x138c60'),(0x138c54,'lw','s1,12(a5)'),
            (0x138c56,'lw','a5,20(a5)'),(0x138c5a,'jalr','a5'),(0x138c5c,'jalr','s1'))),
    }
    if not all(checks.values()):raise ValueError('Controller ROM witness changed: '+repr(checks))
    return checks


def dispatch_table(elf,symbols):
    def addr(name):
        rows=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? [ADRTt] '+re.escape(name)+r'$',symbols,re.M)
        if len(rows)!=1:raise ValueError('missing/ambiguous KDF symbol '+name)
        return int(rows[0],16)
    table=addr('g_encrypt_key_deriv_tab')
    if table!=0x1802e8:raise ValueError('ROM KDF table address changed')
    data=allocated_bytes(elf,table,48);words=struct.unpack('<12I',data)
    names=(('g_sm3_state','g_sm3_queue','encrypt_set_sm3_task','encrypt_start_sm3','encrypt_execute_sm3','encrypt_done_sm3'),
           ('g_aes_state','g_aes_queue','encrypt_set_aes_task','encrypt_start_aes',None,None))
    records=[]
    for n,row in enumerate(names):
        actual=list(words[n*6:n*6+6]);expected=[addr(s) if s else 0 for s in row]
        if actual!=expected:raise ValueError('KDF table differs from exact saved-ELF targets: '+str(n))
        records.append(dict(algorithm_index=n,fields=dict(zip(('state','queue','submit','start','execute','done'),actual)),symbols=row))
    return dict(scope='saved ELF initial table data, not live selection or a runtime pointer snapshot',
        address=table,bytes=data.hex(),entries=records,full_acceptance=False)


def linked_publish(assembly,symbols):
    """Selected compiled publication edges; models validate the failure branch."""
    f=Functions(assembly,symbols);code=f.code;body=code('encrypt_set_hash_task')
    def sites(name):
        return [a for a,op,arg in body if op in ('jal','jal16','j','j16','call','tail') and
            re.search(r'<'+re.escape(name)+r'>$' ,arg)]
    order=[sites(n) for n in ('dts_malloc','fsm_msg_alloc','list_insert_back','fsm_send_msg')]
    checks=dict(strong_exact_source_symbol=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T encrypt_set_hash_task$',symbols,re.M)),
        original_selector_to_source=edge(code('lm_gle_acb_set_sk_hash_task'),'encrypt_set_hash_task'),
        original_adapter_to_source=edge(code('encrypt_set_sm3_task'),'encrypt_set_hash_task'),
        native_alloc80=literal(body,80,'a0'),message_alloc1=literal(body,1,'a0'),
        allocation_precedes_publication=all(len(x)==1 for x in order) and [x[0] for x in order]==sorted(x[0] for x in order),
        private_failure_native_free=edge(body,'dts_free'),
        original_secure_copy=edge(body,'memcpy_s'),
        native_queue_exclusion=edge(body,'__wrap_dts_disable_int') and edge(body,'__wrap_dts_enable_int'),
        no_original_publish_fallback=not edge(body,'native_encrypt_set_hash_task'))
    if not all(checks.values()):raise ValueError('Controller publication link changed: '+repr(checks))
    return dict(scope='exact source binding/call sites, not all-path CFG, OOM hardware, cancel or producer fence',
        checks=checks,full_acceptance=False)


def audit(out,rom,elf):
    rom_data=rom.read_bytes()
    if len(rom_data)!=0x4c000 or hashlib.sha256(rom_data).hexdigest()!=ROM_PIN:
        raise ValueError('pinned ROM changed')
    if hashlib.sha256(LIB.read_bytes()).hexdigest()!=PIN:raise ValueError('Controller archive changed')
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(tool,*args):
        command=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,args)];commands.append(command)
        return subprocess.check_output(command)
    parts={};objects={}
    for key,(obj,fn) in FUNCTIONS.items():
        if obj not in objects:
            p=out/obj;p.write_bytes(run('ar','p',LIB,obj));objects[obj]=p
            (out/(obj+'.relocations')).write_bytes(run('objdump','-r',p))
        text=run('objdump','-dr','--section=.text.'+fn,objects[obj]).decode()
        (out/(fn+'.asm')).write_text(text);parts[key]=text
    archive=archive_contract(parts);parts={}
    for key,(lo,hi) in ROM_FUNCTIONS.items():
        parts[key]=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            f'--start-address={lo}',f'--stop-address={hi}',rom).decode()
        (out/(key+'.rom.asm')).write_text(parts[key]);(out/(key+'.rom.bin')).write_bytes(rom_data[lo-0x100000:hi-0x100000])
    native=rom_contract(parts);symbols=run('nm','-n','-S',elf).decode();(out/'symbols.txt').write_text(symbols)
    table=dispatch_table(elf.read_bytes(),symbols);(out/'derive-table.bin').write_bytes(bytes.fromhex(table['bytes']))
    (out/'driver.py').write_bytes(Path(__file__).read_bytes())
    result=dict(scope='pinned static KDF/task/message custody boundaries only; not producer fencing or hardware acceptance',
        repository=repository_state(),commands=commands,archive_checks=archive,rom_checks=native,dispatch_table=table,
        inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in (LIB,rom,elf,TOOL/'riscv32-linux-musl-objdump',TOOL/'riscv32-linux-musl-nm')},
        conclusions=['ROM derivation dispatch index1 initially selects AES64B; RAM hash tasks use80B',
            'native service deletion has tag-scoped cancellation across two derivation queues',
            'owner completion and crypto self kick may share0xb004f but have different destinations/payloads',
            'callback return precedes owner-message retirement and native task free'],
        unknown=['live chosen derivation branch and runtime table changes','active task cancellation vs concurrent callback/engine work',
            'per-generation future-producer closure and native service/message retirement','RAM message-allocation failure global recovery'],
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False,
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()})
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name');p.add_argument('--rom',required=True,type=Path);p.add_argument('--elf',required=True,type=Path);a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('fresh artifacts directory name required')
    try:r=audit(ROOT/'artifacts/ws63-audio'/a.name,a.rom,a.elf)
    except (OSError,ValueError,struct.error,subprocess.CalledProcessError) as e:p.error(str(e))
    print(json.dumps(dict(archive_checks=len(r['archive_checks']),rom_checks=len(r['rom_checks']),
        result=str(ROOT/'artifacts/ws63-audio'/a.name/'result.json'),secure_recovery_proved=False)));return 0


if __name__=='__main__':raise SystemExit(main())
