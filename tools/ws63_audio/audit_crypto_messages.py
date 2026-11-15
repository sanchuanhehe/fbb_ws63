#!/usr/bin/env python3
"""Pinned native message/free ABI and compiled call witnesses; no device I/O."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from audit_timer import ROM_PIN
from compiled_evidence import Functions,edge,literal
from firmware_equivalence import allocated_bytes
from prepare_overlay import LIB,PIN,ROOT,TOOL
from provenance import repository_state
from stack_audit import instructions

ROM_FUNCTIONS={'dispatch':(0x13f510,0x13f562),'allocate':(0x1365f6,0x13668c),
    'free':(0x13668c,0x1366fc),'free_entry':(0x136706,0x13670e),
    'basic':(0x13f7f6,0x13f818),'lookup':(0x13f4ae,0x13f4c6)}
LINKED=('__wrap_fsm_common_msg_process','crypto_message_enroll','crypto_message_dispatch',
    'crypto_message_retired','__wrap_LOS_MemFree','ws63_native_crypto_messages_quiescent',
    'bt_thread_handle','osal_kfree','LOS_MemFree','parent_auth_queues')
OSAL_SOURCE='src/kernel/osal/src/liteos/osal_addr.c'
OSAL_PIN='562f71ac240165c8621e0235d45ff31c5ec3ed32b8105436b3f3ab6ad06ac7f1'
KERNEL_SOURCE='src/kernel/liteos/liteos_v208.5.0/Huawei_LiteOS/kernel/base/mem/bestfit/los_memory.c'
KERNEL_PIN='3b258b0be66244954f3f6f2a774677fa61db966f68c0d389340ba20f8a22e32a'


def rom_contract(parts):
    def has(key,*rows):
        code=instructions(parts[key]);return all(row in code for row in rows)
    for key,(lo,hi) in ROM_FUNCTIONS.items():
        code=instructions(parts[key]);addresses=[a for a,_,_ in code]
        if not code or addresses[0]!=lo or len(set(addresses))!=len(addresses) or any(not lo<=a<hi for a in addresses):
            raise ValueError('bounded ROM function required: '+key)
    checks=dict(
        queue_at_native_main12=has('dispatch',(0x13f512,'l.li','s0,0x1827e4'),(0x13f51c,'addi','s2,s0,12')),
        pop_under_native_irq_then_enable=has('dispatch',(0x13f518,'jal','ra,0x14caf0'),
            (0x13f522,'jal','ra,0x134790'),(0x13f528,'jal','ra,0x14caf8')),
        lookup_destination12=has('dispatch',(0x13f532,'lw','a0,12(s1)'),(0x13f534,'jal','ra,0x13f4ae')),
        handler12_context16=has('dispatch',(0x13f540,'lw','a5,12(a0)'),(0x13f544,'lw','a0,16(a0)'),(0x13f548,'jalr','a5')),
        null_handler_and_zero_result_free=has('dispatch',(0x13f542,'beqz','a5,0x13f55a'),
            (0x13f54a,'beqz','a0,0x13f55a'),(0x13f55c,'jal','ra,0x136706')),
        result_one_two_keep_native_ownership=has('dispatch',(0x13f54c,'bltz','a0,0x13f538'),
            (0x13f550,'bgei','a0,3,0x13f538'),(0x13f554,'jal','ra,0x14caf0'),(0x13f558,'j','0x13f520')),
        exception24_has_no_automatic_free=has('dispatch',(0x13f538,'lw','a5,24(s0)'),
            (0x13f53c,'jalr','a5'),(0x13f53e,'j','0x13f554')),
        allocation_debug_bit12_and_prefix12=has('allocate',(0x1365fc,'lw','a4,588(s4)'),
            (0x136600,'lui','s2,0x1'),(0x136604,'and','s2,a4,s2'),(0x13660e,'li','s2,12'),
            (0x136612,'add','a0,s2,s0'),(0x136616,'jal','ra,0x14ced0')),
        free_debug_bit12=has('free',(0x136692,'lw','a5,588(a5)'),
            (0x136698,'slli','a4,a5,0x13'),(0x13669c,'bltz','a4,0x1366a6')),
        debug_free_subtracts12=has('free',(0x1366a8,'addi','s0,s0,-12'),(0x1366da,'mv','a0,s0')),
        both_free_paths_reach_fixed_backend=has('free',(0x1366a2,'j','0x14cec8'),(0x1366dc,'jal','ra,0x14cec8')),
        native_free_entry_reaches_helper=has('free_entry',(0x13670c,'j','0x13668c')),
        basic_message_owns20byte_native_header=has('basic',(0x13f7fa,'li','a0,20'),
            (0x13f800,'jal','ra,0x1366fc'),(0x13f806,'addi','a3,a0,20'),(0x13f812,'j','0x13f7d8')),
    )
    if not all(checks.values()):raise ValueError('native message/free ABI changed: '+repr(checks))
    return checks


def linked(assembly,symbols):
    f=Functions(assembly,symbols);code=f.code
    dispatch=code('__wrap_fsm_common_msg_process');deliver=code('crypto_message_dispatch',part=True)
    free=code('__wrap_LOS_MemFree');enroll=code('crypto_message_enroll',part=True)
    quiet=code('ws63_native_crypto_messages_quiescent')
    def native_irq(body,name,address):
        if edge(body,name):return True
        rows=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? T __wrap_'+name+r'$',symbols,re.M)
        return len(rows)==1 and int(rows[0],16)==address and edge(body,'__wrap_'+name) and edge(
            [i for i in f.insns if i[0]==address],name)
    def calls(body,name):return [a for a,o,v in body if edge([(a,o,v)],name)]
    registered=calls(dispatch,'crypto_message_enroll');popped=calls(dispatch,'list_pop')
    native=calls(free,'LOS_MemFree');retired=calls(free,'crypto_message_retired')
    osal=code('osal_kfree');pool=re.findall(r'^([0-9a-f]+) [0-9a-f]+ [Bb] m_aucSysMem0$',symbols,re.M)
    pool_arg=False
    if len(pool)==1 and len(osal)==4 and osal[0][1]=='lui' and osal[1][1:] == ('mv','a1,a0') and osal[2][1]=='lw':
        high=re.fullmatch(r'(\w+),(0x[0-9a-f]+)',osal[0][2])
        load=re.fullmatch(r'a0,(-?\d+)\((\w+)\)',osal[2][2])
        pool_arg=bool(high and load and high[1]==load[2] and (int(high[2],0)<<12)+int(load[1])==int(pool[0],16))
    checks=dict(
        strong_source_entries=all(bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T '+n+r'$',symbols,re.M)) for n in
            ('__wrap_fsm_common_msg_process','__wrap_LOS_MemFree','ws63_native_crypto_messages_quiescent')),
        native_controller_calls_owned_dispatch=edge(code('bt_thread_handle'),'__wrap_fsm_common_msg_process'),
        enroll_before_existing_queue_pop=bool(registered) and bool(popped) and min(registered)<min(popped),
        retains_native_irq_and_fifo=native_irq(dispatch,'dts_disable_int',0x14caf0) and
            native_irq(dispatch,'dts_enable_int',0x14caf8) and all(edge(dispatch,n) for n in ('list_head','list_pop')),
        source_selects_crypto_service=literal(enroll,0x39ffff) or literal(dispatch,0x39ffff),
        native_lookup_and_free=all(edge(deliver,n) for n in ('fsm_find_tbl_by_id','dts_free')),
        native_handler_and_exception_remain_indirect=any(o in ('jalr','jr') for _,o,v in deliver),
        actual_kernel_free_precedes_ticket_retirement=bool(native) and bool(retired) and min(native)<max(retired),
        real_kernel_is_a_distinct_function=bool(code('LOS_MemFree')) and not edge(code('LOS_MemFree'),'__wrap_LOS_MemFree'),
        osal_void_free_calls_result_aware_wrapper=edge(code('osal_kfree'),'__wrap_LOS_MemFree'),
        osal_forwards_raw_pointer_and_system_pool=pool_arg,
        parent_checks_message_debt=edge(code('parent_auth_queues'),'ws63_native_crypto_messages_quiescent'),
        bounded_queue_gate_reads_shape=all(edge(quiet,n) for n in ('list_head','list_tail','list_size')),
        no_new_media_pool_task_or_sync_print=not any(edge(body,n) for body in (dispatch,deliver,free,enroll,quiet) for n in
            ('LOS_MemAlloc','dts_malloc','fsm_msg_alloc','osal_kthread_create','osal_printk','audio_pcm_submit')),
    )
    if not all(checks.values()):raise ValueError('compiled crypto message custody changed: '+repr(checks))
    return dict(version=1,checks=checks,scope='exact FUNC call/literal witnesses, not full CFG, all native producers or kernel/RF execution',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def audit(out,rom,elf):
    if hashlib.sha256(rom.read_bytes()).hexdigest()!=ROM_PIN or hashlib.sha256(LIB.read_bytes()).hexdigest()!=PIN:
        raise ValueError('pinned Controller/ROM required')
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(tool,*args):
        command=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,args)];commands.append(command)
        return subprocess.check_output(command).decode()
    parts={}
    for n,(lo,hi) in ROM_FUNCTIONS.items():
        parts[n]=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            f'--start-address={lo}',f'--stop-address={hi}',rom)
        (out/(n+'.rom.asm')).write_text(parts[n])
    checks=rom_contract(parts)
    nm=run('nm','-n','-S',elf);(out/'symbols.txt').write_text(nm)
    # Exact full FUNC ranges prevent adjacent data from satisfying a witness.
    asm=run('objdump','-d',elf);(out/'linked.asm').write_text(asm);candidate=linked(asm,nm)
    trampoline=run('objdump','-d','--start-address=0x14cec8','--stop-address=0x14ced0',elf)
    rows=instructions(trampoline)
    if len(rows)!=1 or rows[0][0]!=0x14cec8 or not edge(rows,'osal_kfree'):
        raise ValueError('fixed ROM free backend no longer reaches OSAL')
    (out/'free-trampoline.asm').write_text(trampoline)
    # Verify actual fixed data symbols as well as source pointer arithmetic.
    for value,name in ((0x1827e4,'g_fsm_main'),(0x18024c,'g_macro_cfg_flags')):
        found=[int(p[0],16) for line in nm.splitlines() if (p:=line.split()) and p[-1]==name]
        if found!=[value]:raise ValueError('native environment identity changed: '+name)
    source=ROOT/OSAL_SOURCE;kernel=ROOT/KERNEL_SOURCE
    if hashlib.sha256(source.read_bytes()).hexdigest()!=OSAL_PIN or hashlib.sha256(kernel.read_bytes()).hexdigest()!=KERNEL_PIN:
        raise ValueError('native OSAL/kernel allocator source changed; re-audit required')
    result=dict(scope='static native dispatcher/allocator/kernel-return binding only',repository=repository_state(),
        commands=commands,rom_checks=checks,linked=candidate,trampoline=rows,
        fixed_backend_bytes=allocated_bytes(elf.read_bytes(),0x14cec8,8).hex(),
        inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in (LIB,rom,elf,source,kernel)},
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)
    (out/'driver.py').write_bytes(Path(__file__).read_bytes());(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name');p.add_argument('--rom',required=True,type=Path);p.add_argument('--elf',required=True,type=Path);a=p.parse_args()
    if Path(a.name).name!=a.name:p.error('new artifact directory name required')
    result=audit(ROOT/'artifacts/ws63-audio'/a.name,a.rom,a.elf)
    print(json.dumps(dict(rom_checks=len(result['rom_checks']),linked_checks=len(result['linked']['checks']),hardware_execution=False)))


if __name__=='__main__':main()
