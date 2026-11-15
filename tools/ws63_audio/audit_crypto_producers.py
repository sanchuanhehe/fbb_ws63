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
RETIRE_FUNCTIONS={
    'start_sm3':('enc_kd_sm3_ram.c.obj','encrypt_start_sm3'),
    'clear_sm3':('enc_kd_sm3_ram.c.obj','encrypt_clear_sm3_tasks'),
    'worker':('bt_thread.c.obj','bt_crypto_thread_handle'),
    'create_act':('dm_co_ram.c.obj','dm_co_encrypt_execute_task_act'),
}
RETIRE_ROM_FUNCTIONS={
    'engine_trigger':(0x136472,0x13648e),
    'engine_select':(0x138df0,0x138e16),
    'engine_create':(0x13637a,0x1363d0),
    'engine_need_delete':(0x1363d0,0x1363dc),
    'engine_check_delete':(0x1363dc,0x136404),
    'aes_start':(0x138848,0x1388ee),
}
RETIRE_LINKED=(
    'bt_crypto_thread_handle','__wrap_bt_crypto_thread_handle',
    'dm_co_encrypt_execute_task_act','__wrap_dts_task_create',
    '__wrap_dts_task_destroy','dts_task_create','dts_task_destroy',
)
WORKER_LINKED=('native_dts_task_create','native_dts_task_destroy','ws63_crypto_worker_identity',
    'ws63_native_crypto_worker_quiescent','parent_auth_queues','LOS_TaskDelete','LOS_CurTaskIDGet','OsTaskEntry',
    'osal_kthread_lock','osal_kthread_unlock','__wrap_osal_kthread_lock','__wrap_osal_kthread_unlock','osal_kthread_create')
TASK_LINKED=('encrypt_set_hash_task','encrypt_done_sm3','encrypt_clear_sm3_tasks',
    '__wrap_encrypt_cancel_key_deriv_algo_tasks','lm_gle_del_enc_change_srv_fsm_act',
    'lm_gle_acb_set_sk_hash_task','encrypt_set_sm3_task','free_owned',
    'ws63_crypto_task_private_free','ws63_native_crypto_tasks_quiescent',
    '__wrap_osal_irq_lock','__wrap_osal_irq_restore')
TASK_ROM_FUNCTIONS={'queue_head':(0x13471e,0x134722),'queue_tail':(0x134722,0x134726),
    'queue_size':(0x134726,0x13472a),'queue_init':(0x13472a,0x134734),
    'private_message_alloc':(0x13f5c4,0x13f5d6),'private_message_free':(0x13f5d6,0x13f5dc)}
AES_BOUNDARY_ROM_FUNCTIONS={'aes_init':(0x1388ee,0x138922),'aes_clear':(0x138922,0x138942),
    'isr_register':(0x13417e,0x13418c)}


def _ins(text,address,op,args):
    return any(a==address and o==op and s==args for a,o,s in instructions(text))


def _call(text,address,target):
    return (_ins(text,address,'auipc','ra,0x0') and _ins(text,address+4,'jalr','ra') and
        len(re.findall(r'^\s*'+format(address,'x')+r': R_RISCV_CALL\s+'+
            re.escape(target)+r'\s*$',text,re.M))==1)


def _archive_ranges(parts,functions):
    for key,(_,name) in functions.items():
        text=parts[key]
        if (text.count('Disassembly of section .text.'+name+':')!=1 or
                len(re.findall(r'^00000000 <'+re.escape(name)+r'>:$',text,re.M))!=1):
            raise ValueError('exact original Controller function required: '+name)
        code=instructions(text)
        if len({a for a,_,_ in code})!=len(code):raise ValueError('duplicate archive instruction address')


def archive_contract(parts):
    _archive_ranges(parts,FUNCTIONS)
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


def _rom_ranges(parts,functions):
    for key,(lo,hi) in functions.items():
        code=instructions(parts[key]);addresses=[a for a,_,_ in code]
        if (not code or addresses[0]!=lo or len(set(addresses))!=len(addresses) or
                any(not lo<=a<hi for a in addresses)):
            raise ValueError('exact bounded ROM function required: '+key)


def rom_contract(parts):
    _rom_ranges(parts,ROM_FUNCTIONS)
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


def retirement_contract(archive,rom):
    """Positive instruction witnesses, not a native all-path/retirement proof.

    In particular, the absence of a +60 load in cancel is restricted to the
    pinned function/range. It does not establish that cancellation races a
    worker in an actual execution, or that the caller lacks other barriers.
    """
    _archive_ranges(archive,RETIRE_FUNCTIONS)
    _rom_ranges(rom,{**RETIRE_ROM_FUNCTIONS,
        'cancel':ROM_FUNCTIONS['cancel'],'dispatch':ROM_FUNCTIONS['dispatch'],
        'process':ROM_FUNCTIONS['process']})
    def a(key,addr,op,args):return _ins(archive[key],addr,op,args)
    def c(key,addr,target):return _call(archive[key],addr,target)
    def r(key,rows):return all(_ins(rom[key],*row) for row in rows)
    checks={
        'ram_start_marks_head_active_before_async_trigger':
            c('start_sm3',0x26,'list_head') and a('start_sm3',0x30,'sb','s0,60(a0)') and
            c('start_sm3',0x34,'dts_trigger_crypto_engine') and
            a('start_sm3',0x3c,'beqz','a0,54 <.L11>') and
            a('start_sm3',0x5a,'sb','s0,0(a5)'),
        'trigger_posts_to_separate_dm_owner_not_inline_execute':r('engine_trigger',(
            (0x136474,'l.li','a2,0xb0098'),(0x13647a,'l.li','a1,0x5ffff'),
            (0x136480,'l.li','a0,0x39ffff'),(0x136486,'jal','ra,0x13f7f6'),
            (0x13648a,'li','a0,0'))),
        'dm_action_requests_native_task_creation':c('create_act',2,'dts_btc_crypto_task_create') and
            a('create_act',0xa,'li','a0,0'),
        'task_creation_has_global_exist_handle_and_wrapped_worker':r('engine_create',(
            (0x13637c,'l.li','s1,0x1825a0'),(0x136382,'lbu','s0,0(s1)'),
            (0x136384,'bnez','s0,0x1363ce'),(0x136396,'l.li','a1,0x14c9d8'),
            (0x1363a2,'jal','ra,0x14cb30'),(0x1363a6,'l.li','a5,0x18259c'),
            (0x1363ac,'sw','a0,0(a5)'),(0x1363c4,'sb','a5,0(s1)'))),
        'worker_executes_then_requests_delete_then_wakes_controller':
            c('worker',2,'encrypt_execute_task') and c('worker',0xa,'dts_btc_crypto_task_need_delete') and
            bool(re.search(r'^\s*14: R_RISCV_CALL\s+dts_thread_set_sem\s*$',archive['worker'],re.M)),
        'triggered_flag_cleared_before_indirect_worker_execute':r('engine_select',(
            (0x138df4,'lbu','a5,1845(a4)'),(0x138df8,'beqz','a5,0x138e0a'),
            (0x138e00,'lw','a5,16(a5)'),(0x138e02,'sb','zero,1845(a4)'),
            (0x138e06,'beqz','a5,0x138e14'),(0x138e08,'jr','a5'))),
        'delete_request_sets_global_flag_not_per_parent_completion':r('engine_need_delete',(
            (0x1363d0,'l.li','a4,0x1825a1'),(0x1363d6,'li','a5,1'),
            (0x1363d8,'sb','a5,0(a4)'))),
        'delete_check_calls_destroy_then_clears_handle_and_flags':r('engine_check_delete',(
            (0x1363e4,'lbu','a5,0(s0)'),(0x1363e6,'beqz','a5,0x136402'),
            (0x1363ee,'lw','a0,0(s1)'),(0x1363f0,'jal','ra,0x14cb38'),
            (0x1363fc,'sb','a5,0(s0)'),(0x1363fe,'sb','a5,0(a4)'),
            (0x136400,'sw','a5,0(s1)'))),
        'aes_start_marks_active_and_programs_engine_before_return':r('aes_start',(
            (0x13885c,'jal','ra,0x13471e'),(0x138862,'sb','a5,60(a0)'),
            (0x1388d0,'ori','a5,a5,1'),(0x1388d4,'sw','a5,672(s0)'),
            (0x1388d8,'li','a5,1'),(0x1388dc,'popret','{ra,s0},16'))),
        'cancel_has_tag_free_branch_without_active_field_read':r('cancel',(
            (0x138dda,'lw','a5,52(a0)'),(0x138dde,'bne','a5,s2,0x138de8'),
            (0x138de2,'jal','ra,0x136706'))) and not any(
                op in ('lb','lbu','lh','lhu','lw') and re.search(r',60\([^)]+\)$',args)
                for _,op,args in instructions(rom['cancel'])),
        'dispatcher_pops_before_handler_and_frees_only_zero_result':r('dispatch',(
            (0x13f522,'jal','ra,0x134790'),(0x13f528,'jal','ra,0x14caf8'),
            (0x13f548,'jalr','a5'),(0x13f54a,'beqz','a0,0x13f55a'),
            (0x13f54c,'bltz','a0,0x13f538'),(0x13f550,'bgei','a0,3,0x13f538'),
            (0x13f558,'j','0x13f520'),(0x13f55c,'jal','ra,0x136706'))),
        'normal_state_write_is_after_done_and_next_start':r('process',(
            (0x138c42,'sb','a0,0(s0)'),(0x138c54,'lw','s1,12(a5)'),
            (0x138c56,'lw','a5,20(a5)'),(0x138c5a,'jalr','a5'),
            (0x138c5c,'jalr','s1'),(0x138c5e,'j','0x138c42'))),
        'global_ram_clear_resets_state_trigger_and_frees_list':
            a('clear_sm3',0xe,'sb','zero,0(a5)') and
            a('clear_sm3',0x1c,'sb','zero,0(a5)') and c('clear_sm3',0x20,'fsm_list_free'),
    }
    if not all(checks.values()):raise ValueError('Controller retirement witness changed: '+repr(checks))
    return dict(scope='exact pinned task/engine/message instructions; not complete CFG or concurrency execution',
        checks=checks,hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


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


def linked_retirement(assembly,symbols):
    """Resolve the ROM-called RAM trampolines in the exact saved ELF."""
    f=Functions(assembly,symbols)
    def trampoline(name,address,target):
        found=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? T '+re.escape(name)+r'$',symbols,re.M)
        if len(found)!=1 or int(found[0],16)!=address:return False
        return edge([i for i in f.insns if address<=i[0]<address+8],target)
    worker=f.code('bt_crypto_thread_handle')
    names=('encrypt_execute_task','dts_btc_crypto_task_need_delete','dts_thread_set_sem')
    sites=[[a for a,op,arg in worker if edge([(a,op,arg)],name)] for name in names]
    checked=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T ws63_native_crypto_worker_quiescent$',symbols,re.M))
    platform_prefix='native_' if checked else ''
    checks=dict(
        rom_worker_trampoline=trampoline('__wrap_bt_crypto_thread_handle',0x14c9d8,'bt_crypto_thread_handle'),
        worker_execute_delete_wake_order=all(len(s)==1 for s in sites) and
            [s[0] for s in sites]==sorted(s[0] for s in sites),
        dm_action_native_create=edge(f.code('dm_co_encrypt_execute_task_act'),'dts_btc_crypto_task_create'),
        rom_create_trampoline=trampoline('__wrap_dts_task_create',0x14cb30,'dts_task_create'),
        rom_destroy_trampoline=trampoline('__wrap_dts_task_destroy',0x14cb38,'dts_task_destroy'),
        platform_create=edge(f.code(platform_prefix+'dts_task_create'),'osal_kthread_create'),
        platform_destroy=edge(f.code(platform_prefix+'dts_task_destroy'),'osal_kthread_destroy') and
            literal(f.code(platform_prefix+'dts_task_destroy'),0,'a1'))
    if not all(checks.values()):raise ValueError('saved ELF crypto worker binding changed: '+repr(checks))
    ownership=linked_worker_ownership(assembly,symbols) if checked else None
    return dict(scope='exact saved ELF FUNC/trampoline targets, not runtime task identity or OS destroy-return proof',
        checks=checks,checked_worker_custody=ownership,
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def linked_worker_ownership(assembly,symbols):
    """Mandatory AUTH-build binding/layout witnesses; models check branches."""
    f=Functions(assembly,symbols);create=f.code('dts_task_create');destroy=f.code('dts_task_destroy')
    identity=f.code('ws63_crypto_worker_identity');kernel=f.code('LOS_TaskDelete')
    def has(body,op,args):return any(o==op and re.fullmatch(args,a) for _,o,a in body)
    def site(body,name):return [a for a,o,v in body if edge([(a,o,v)],name)]
    def symbol(name,size=None,address=None):
        rows=re.findall(r'^([0-9a-f]+)(?: ([0-9a-f]+))? [ABDTb] '+re.escape(name)+r'$',symbols,re.M)
        return len(rows)==1 and (size is None or rows[0][1] and int(rows[0][1],16)==size) and (
            address is None or int(rows[0][0],16)==address)
    def trampoline(name,address,target):
        rows=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? T '+re.escape(name)+r'$',symbols,re.M)
        return len(rows)==1 and int(rows[0],16)==address and edge(
            [i for i in f.insns if address<=i[0]<address+8],target)
    def scheduler_edge(name,address,target):
        return (edge(destroy,name) or edge(destroy,'__wrap_'+name) and
            trampoline('__wrap_'+name,address,name)) and edge(f.code(name),target)
    deleted=site(destroy,'LOS_TaskDelete');freed=site(destroy,'__wrap_LOS_MemFree' if any(n=='__wrap_LOS_MemFree' for _,_,n in f.symbols) else 'LOS_MemFree')
    backing=re.findall(r'^[0-9a-f]+ ([0-9a-f]+) [Bb] g_taskCBArray$',symbols,re.M)
    checks=dict(
        strong_create_destroy=all(bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T '+n+r'$',symbols,re.M))
            for n in ('dts_task_create','dts_task_destroy')),
        exact_rom_trampolines=trampoline('__wrap_dts_task_create',0x14cb30,'dts_task_create') and
            trampoline('__wrap_dts_task_destroy',0x14cb38,'dts_task_destroy'),
        native_alias_fallbacks=edge(create,'native_dts_task_create') and edge(destroy,'native_dts_task_destroy'),
        sized_native_platform_aliases=edge(f.code('native_dts_task_create'),'osal_kthread_create') and
            edge(f.code('native_dts_task_destroy'),'osal_kthread_destroy') and
            literal(f.code('native_dts_task_destroy'),0,'a1'),
        native_constructor_detached=literal(f.code('osal_kthread_create'),256) and
            edge(f.code('osal_kthread_create'),'LOS_TaskCreate'),
        identity_before_delete_free=edge(destroy,'ws63_crypto_worker_identity') and
            len(deleted)==len(freed)==1 and site(destroy,'ws63_crypto_worker_identity')[0]<deleted[0]<freed[0],
        scheduler_exclusion=scheduler_edge('osal_kthread_lock',0x14ced8,'LOS_TaskLock') and
            scheduler_edge('osal_kthread_unlock',0x14cee0,'LOS_TaskUnlock'),
        no_old_void_destroy_for_selected_delete=not edge(destroy,'osal_kthread_destroy'),
        auth_queue_gate=edge(f.code('parent_auth_queues'),'ws63_native_crypto_worker_quiescent'),
        original_kernel_globals=all(symbol(n,4) for n in ('g_osTaskCBArray','g_taskMaxNum','m_aucSysMem0')),
        actual_task_backing_stride=len(backing)==1 and 0<int(backing[0],16)<=128*108 and int(backing[0],16)%108==0,
        native_worker_globals=symbol('g_btc_crypto_task',address=0x18259c) and
            symbol('g_btc_crypto_task_exist',address=0x1825a0) and
            symbol('g_btc_crypto_task_need_delete',address=0x1825a1),
        original_kernel_stride=literal(kernel,108),
        original_kernel_state_flags=has(kernel,'lhu',r'\w+,4\(\w+\)') and has(kernel,'lw',r'\w+,8\(\w+\)'),
        original_kernel_identity=has(f.code('LOS_CurTaskIDGet'),'lw',r'\w+,20\(\w+\)') and
            has(f.code('OsTaskEntry'),'lw',r'\w+,24\(\w+\)'),
        selected_identity_layout=has(identity,'lw',r'\w+,20\(\w+\)') and has(identity,'lw',r'\w+,24\(\w+\)') and
            has(identity,'lhu',r'\w+,4\(\w+\)') and has(identity,'lw',r'\w+,8\(\w+\)'),
        bounded_identity_no_kernel_info_or_allocation=not any(o=='jalr' or re.search(
            r'<[^>]*(?:alloc|print|TaskInfo|MemFree|TaskDelete)[^>]*>',v) for _,o,v in identity),
    )
    if not all(checks.values()):raise ValueError('compiled crypto-worker custody changed: '+repr(checks))
    return dict(scope='selected source FUNC/call order and pinned kernel witnesses only; models check branches, not full CFG or future producers',
        checks=checks,version=1,hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def linked_publish(assembly,symbols):
    """Selected compiled publication edges; models validate the failure branch."""
    f=Functions(assembly,symbols);code=f.code;body=code('encrypt_set_hash_task')
    def sites(name):
        return [a for a,op,arg in body if op in ('jal','jal16','j','j16','call','tail') and
            re.search(r'<'+re.escape(name)+r'>$' ,arg)]
    order=[sites(n) for n in ('dts_malloc','fsm_msg_alloc','list_insert_back','fsm_send_msg')]
    custody=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T ws63_native_crypto_tasks_quiescent$',symbols,re.M))
    checks=dict(strong_exact_source_symbol=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T encrypt_set_hash_task$',symbols,re.M)),
        original_selector_to_source=edge(code('lm_gle_acb_set_sk_hash_task'),'encrypt_set_hash_task'),
        original_adapter_to_source=edge(code('encrypt_set_sm3_task'),'encrypt_set_hash_task'),
        native_alloc80=literal(body,80,'a0'),message_alloc1=literal(body,1,'a0'),
        allocation_precedes_publication=all(len(x)==1 for x in order) and [x[0] for x in order]==sorted(x[0] for x in order),
        private_failure_native_free=edge(body,'ws63_crypto_task_private_free' if custody else 'dts_free'),
        original_secure_copy=edge(body,'memcpy_s'),
        native_queue_exclusion=edge(body,'__wrap_dts_disable_int') and edge(body,'__wrap_dts_enable_int'),
        no_original_publish_fallback=not edge(body,'native_encrypt_set_hash_task'))
    if custody:
        begin=sites('ws63_crypto_task_begin');attach=sites('ws63_crypto_task_attach');commit=sites('ws63_crypto_task_publish')
        checks.update(producer_registered_before_allocation=len(begin)==len(attach)==len(commit)==1 and
            bool(order[0]) and bool(order[2]) and begin[0]<order[0][0]<attach[0]<commit[0]<order[2][0],
            producer_return=edge(body,'ws63_crypto_task_producer_end'),
            allocation_failure=edge(body,'ws63_crypto_task_allocation_failed'),
            unpublished_message_return=edge(body,'fsm_msg_buf_free'))
    if not all(checks.values()):raise ValueError('Controller publication link changed: '+repr(checks))
    return dict(scope='exact source binding/call sites, not all-path CFG, OOM hardware, cancel or producer fence',
        checks=checks,full_acceptance=False)


def linked_task_ownership(assembly,symbols):
    """Compiled bindings/order witnesses for RAM80 custody, not a CFG fence."""
    f=Functions(assembly,symbols);code=f.code
    done=code('encrypt_done_sm3');cancel=code('__wrap_encrypt_cancel_key_deriv_algo_tasks')
    clear=code('encrypt_clear_sm3_tasks');free=code('free_owned',part=True)
    def sites(body,name):return [a for a,o,v in body if edge([(a,o,v)],name)]
    def has(body,op,args):return any(o==op and re.fullmatch(args,v) for _,o,v in body)
    def word_at(offset):
        return has(done,'lw',rf'\w+,{offset}\(\w+\)') or all(
            has(done,'lbu',rf'\w+,{offset+n}\(\w+\)') for n in range(4))
    def irq_edge(name,address):
        wrapped='__wrap_'+name
        rows=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? T '+wrapped+r'$',symbols,re.M)
        return edge(done,name) or edge(done,wrapped) and len(rows)==1 and int(rows[0],16)==address and edge(
            [i for i in f.insns if address<=i[0]<address+8],name)
    notify=sites(done,'fsm_send_basic_msg');pop=sites(done,'list_pop')
    aes_owned=any(n=='ws63_native_aes_tasks_cancel' for _,_,n in f.symbols)
    checks=dict(
        strong_source_bindings=all(bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T '+n+r'$',symbols,re.M)) for n in
            ('encrypt_set_hash_task','encrypt_done_sm3','encrypt_clear_sm3_tasks','__wrap_encrypt_cancel_key_deriv_algo_tasks')),
        native_service_uses_cancel_wrapper=edge(code('lm_gle_del_enc_change_srv_fsm_act'),'__wrap_encrypt_cancel_key_deriv_algo_tasks'),
        cancel_preserves_native_aes=(edge(cancel,'ws63_native_aes_tasks_cancel') and
            edge(code('ws63_native_aes_tasks_cancel'),'encrypt_cancel_key_deriv_algo_tasks') if aes_owned else
            edge(cancel,'encrypt_cancel_key_deriv_algo_tasks')) and
            edge(cancel,'list_init') and edge(cancel,'list_pop') and edge(cancel,'list_insert_back'),
        cancel_checks_active60=has(cancel,'lbu',r'\w+,60\(\w+\)'),
        done_native_layout=word_at(52) and word_at(56) and
            has(done,'lbu',r'\w+,60\(\w+\)') and has(done,'lbu',r'\w+,61\(\w+\)'),
        done_original_result_and_owner_message=edge(done,'memcpy_s') and literal(done,32) and
            literal(done,0x39ffff) and literal(done,0xb004f) and len(notify)==len(pop)==1 and notify[0]<pop[0],
        callback_is_indirect_in_task_context=any(o=='jalr' for _,o,v in done) and
            irq_edge('osal_irq_restore',0x14ceb8) and irq_edge('osal_irq_lock',0x14cea8),
        callback_then_actual_free=edge(done,'free_owned') and edge(free,'dts_free'),
        private_failure_uses_same_free=edge(code('ws63_crypto_task_private_free'),'free_owned'),
        original_idle_clear_only=edge(clear,'native_encrypt_clear_sm3_tasks') and not edge(clear,'fsm_list_free'),
        auth_retirement_gate=edge(code('parent_auth_queues'),'ws63_native_crypto_tasks_quiescent'),
        bounded_no_new_payload_allocator=not any(edge(code(n),a) for n in
            ('encrypt_done_sm3','__wrap_encrypt_cancel_key_deriv_algo_tasks','encrypt_clear_sm3_tasks') for a in
            ('dts_malloc','malloc','LOS_MemAlloc')),
    )
    if not all(checks.values()):raise ValueError('compiled RAM task custody changed: '+repr(checks))
    return dict(version=1,scope='pinned RAM80 producer/callback/free-return witnesses; branch models separate; not AES engine, owner-message or future-producer fence',
        checks=checks,hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def task_rom_contract(parts):
    _rom_ranges(parts,TASK_ROM_FUNCTIONS)
    rows={
        'queue_head':((0x13471e,'lw','a0,0(a0)'),),
        'queue_tail':((0x134722,'lw','a0,4(a0)'),),
        'queue_size':((0x134726,'lw','a0,8(a0)'),),
        'queue_init':((0x13472c,'sw','a5,0(a0)'),(0x13472e,'sw','a5,4(a0)'),(0x134730,'sw','a5,8(a0)')),
        'private_message_alloc':((0x13f5c6,'addi','a0,a0,20'),(0x13f5c8,'jal','ra,0x1366fc'),(0x13f5ce,'addi','a0,a0,20')),
        'private_message_free':((0x13f5d6,'addi','a0,a0,-20'),(0x13f5d8,'j','0x136706')),
    }
    checks={k:all(_ins(parts[k],*r) for r in required) for k,required in rows.items()}
    if not all(checks.values()):raise ValueError('pinned RAM task queue/message layout changed: '+repr(checks))
    return checks


def aes_boundary_contract(parts):
    _rom_ranges(parts,AES_BOUNDARY_ROM_FUNCTIONS)
    rows={
        'aes_init':((0x1388f0,'l.li','a5,0x182724'),(0x1388f6,'l.li','a0,0x182718'),
            (0x1388fc,'sb','zero,0(a5)'),(0x138900,'jal','ra,0x13472a'),
            (0x138910,'l.li','a1,0x138758'),(0x13891a,'li','a0,13'),(0x13891e,'j','0x13417e')),
        'aes_clear':((0x138924,'jal','ra,0x14caf0'),(0x138928,'l.li','a5,0x182724'),
            (0x13892e,'l.li','a0,0x182718'),(0x138934,'sb','zero,0(a5)'),
            (0x138938,'jal','ra,0x13f5dc'),(0x13893e,'j','0x14caf8')),
        'isr_register':((0x13417e,'l.li','a5,0x180194'),(0x134184,'addshf','a0,a5,a0,sll,2'),
            (0x134188,'sw','a1,0(a0)')),
    }
    checks={k:all(_ins(parts[k],*r) for r in required) for k,required in rows.items()}
    if not all(checks.values()):raise ValueError('pinned AES ISR/clear boundary changed: '+repr(checks))
    return checks


def linked_aes_quiet(assembly,symbols):
    f=Functions(assembly,symbols);gate=f.code('ws63_native_aes_quiescent')
    ble=f.code('ble_isr');irq_entry=f.code('dts_osal_ble_isr');irq_init=f.code('dts_ble_intc_init')
    def symbol(name,address,size=None):
        rows=re.findall(r'^([0-9a-f]+)(?: ([0-9a-f]+))? [AD] '+name+r'$',symbols,re.M)
        return len(rows)==1 and int(rows[0][0],16)==address and (size is None or rows[0][1] and int(rows[0][1],16)==size)
    def irq(name,address):
        return edge(gate,name) or (edge(gate,'__wrap_'+name) and symbol_wrapper(name,address))
    def symbol_wrapper(name,address):
        rows=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? T __wrap_'+name+r'$',symbols,re.M)
        return len(rows)==1 and int(rows[0],16)==address and edge([i for i in f.insns if address<=i[0]<address+8],name)
    irq_storage=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) B isr_reg_list$',symbols,re.M)
    irq_address=int(irq_storage[0][0],16) if len(irq_storage)==1 and int(irq_storage[0][1],16)==20 else None
    checks=dict(
        strong_gate=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T ws63_native_aes_quiescent$',symbols,re.M)),
        original_queue_state=symbol('g_aes_queue',0x182718) and symbol('g_aes_state',0x182724),
        original_tables=symbol('g_ble_isr_process_tbl',0x180194,100) and symbol('g_encrypt_key_deriv_tab',0x1802e8,48),
        original_function_addresses=all(symbol(n,a) for n,a in (
            ('encrypt_done_aes',0x138758),('encrypt_set_aes_task',0x1387d0),('encrypt_start_aes',0x138848))),
        actual_binding_comparisons=all(literal(gate,v) for v in (0x138758,0x1387d0,0x138848)),
        task_context=edge(gate,'osal_in_interrupt') and edge(gate,'osal_get_current_tid'),
        snapshot_irq_exclusion=irq('osal_irq_lock',0x14cea8) and irq('osal_irq_restore',0x14ceb8),
        parent_gate=edge(f.code('parent_auth_queues'),'ws63_native_aes_quiescent'),
        no_algorithm_or_indirect_execution=not any(o=='jalr' for _,o,v in gate) and not any(edge(gate,n) for n in
            ('encrypt_start_aes','encrypt_done_aes','encrypt_set_aes_task','dts_malloc','dts_free','osal_printk')),
        native_irq_handler_registered=f.pointer(irq_init,'dts_osal_ble_isr','a1') and
            (edge(irq_init,'osal_irq_request') or edge(irq_init,'__wrap_osal_irq_request')),
        native_irq_indirect_entry=irq_address is not None and literal(irq_entry,irq_address) and any(o=='jalr' for _,o,v in irq_entry),
        native_irq_callback_storage=irq_address is not None and literal(f.code('dts_ble_int_func_reg'),irq_address) and
            any(o=='sw' and re.fullmatch(r'a0,0\(\w+\)',v) for _,o,v in f.code('dts_ble_int_func_reg')),
        boot_installs_actual_ble_isr=f.pointer(f.code('bt_init'),'ble_isr','a0') and edge(f.code('bt_init'),'dts_ble_int_func_reg'),
        native_ble_isr_dispatches_table=literal(ble,0x180194) and any(o=='jalr' for _,o,v in ble) and
            any(o=='andi' and re.fullmatch(r'\w+,\w+,63',v) for _,o,v in ble),
    )
    if not all(checks.values()):raise ValueError('compiled native AES queue gate changed: '+repr(checks))
    owned=any(n=='ws63_native_aes_tasks_binding_mode' for _,_,n in f.symbols)
    if owned and not edge(gate,'ws63_native_aes_tasks_binding_mode'):
        raise ValueError('AES source binding mode must reach snapshot')
    return dict(version=2 if owned else 1,checks=checks,scope='native AES queue/state snapshot and pinned bindings only; task custody separate, not engine/message or future-source fence',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def _aes_message_one(body,phase_offset=16):
    """Selected compiler witness: PRIVATE==1 in a saved register used for
    msg_alloc. This is not a general dataflow/dominance or all-path proof."""
    calls=[i for i,x in enumerate(body) if edge([x],'fsm_msg_alloc')]
    if len(calls)!=1 or not calls[0]:return False
    call=calls[0];argument=call-1
    # GCC may schedule only stores between argument setup and the call.
    # Calls/branches/arithmetic/register writes are deliberately not skipped.
    while argument>=max(0,call-8) and body[argument][1] in ('sb','sh','sw'):argument-=1
    if argument<max(0,call-8):return False
    _,op,args=body[argument]
    if op in ('li','l.li') and args=='a0,1':return True
    move=re.fullmatch(r'a0,(s\d+)',args) if op=='mv' else None
    if not move:return False
    reg=move[1];addresses={v[0] for v in body}
    for i,(addr,op,args) in enumerate(body[:call]):
        branch=re.fullmatch(re.escape(reg)+r',1,([0-9a-f]+) <[^>]+>',args) if op=='beqi' else None
        if not branch or not i:continue
        target=int(branch[1],16)
        if not addr<target<body[call][0] or target not in addresses:continue
        if body[i-1][1]!='lbu' or not re.fullmatch(re.escape(reg)+','+str(phase_offset)+r'\(\w+\)',body[i-1][2]):continue
        block=[(o,v) for a,o,v in body if target<=a<body[call][0]]
        if any((v.startswith(reg+',') and not o.startswith('b') and o not in ('sb','sh','sw')) or
                o.startswith('pop') and re.search(r'\b'+re.escape(reg)+r'\b',v) for o,v in block):continue
        return True
    return False


def linked_aes_tasks(assembly,symbols,*,message_custody=False):
    f=Functions(assembly,symbols);code=f.code
    ctor=code('ws63_native_aes_submit');irq=code('ws63_native_aes_irq');proxy=code('ws63_native_aes_callback_proxy')
    init=code('__wrap_encrypt_init');cancel=code('ws63_native_aes_tasks_cancel')
    free=code('aes_task_free',part=True)
    def sites(body,name):return [a for a,o,v in body if edge([(a,o,v)],name)]
    calls=sites(irq,'encrypt_done_aes');retire=sites(irq,'aes_retired')
    thread=code('bt_thread_handle');boot=sites(thread,'bt_init');dispatch=sites(thread,'__wrap_fsm_common_msg_process' if message_custody else 'fsm_common_msg_process')
    checks=dict(
        strong_source_entries=all(bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T '+n+r'$',symbols,re.M)) for n in
            ('__wrap_encrypt_init','__wrap_encrypt_reset','__wrap_encrypt_deinit','ws63_native_aes_submit',
             'ws63_native_aes_irq','ws63_native_aes_callback_proxy','ws63_native_aes_tasks_cancel')),
        boot_calls_checked_init=edge(code('bt_init'),'__wrap_encrypt_init'),
        reset_calls_checked_entry=edge(code('bt_reset'),'__wrap_encrypt_reset'),
        terminate_calls_checked_entry=edge(code('bt_terminate'),'__wrap_encrypt_deinit'),
        controller_initializes_before_dispatch=bool(boot) and bool(dispatch) and min(boot)<min(dispatch),
        checked_init_calls_native=edge(init,'encrypt_init'),
        init_binds_real_constructor=f.pointer(init,'ws63_native_aes_submit',None),
        init_binds_real_irq=f.pointer(init,'ws63_native_aes_irq',None),
        original_alloc64=literal(ctor,64,'a0') and edge(ctor,'dts_malloc'),
        original_message1=_aes_message_one(ctor,20 if any(n=='ws63_crypto_epoch_admit' for _,_,n in f.symbols) else 16) and edge(ctor,'fsm_msg_alloc'),
        original_copy_queue_send=all(edge(ctor,n) for n in ('memcpy_s','list_insert_back','fsm_send_msg')),
        private_message_cleanup=edge(ctor,'fsm_msg_buf_free'),
        proxy_pointer_installed=f.pointer(ctor,'ws63_native_aes_callback_proxy',None),
        native_completion_before_retirement=bool(calls) and bool(retire) and min(calls)<min(retire),
        callback_keeps_native_irq_affinity=edge(proxy,'osal_in_interrupt') and any(o=='jalr' for _,o,v in proxy),
        safe_local_free_uses_native_allocator=edge(free,'dts_free') and edge(free,'aes_retired'),
        cancel_reaches_original_only_after_isolation=edge(cancel,'list_init') and edge(cancel,'encrypt_cancel_key_deriv_algo_tasks'),
        ram_cancel_routes_to_owned_aes=edge(code('__wrap_encrypt_cancel_key_deriv_algo_tasks'),'ws63_native_aes_tasks_cancel'),
        parent_checks_task_debt=edge(code('parent_auth_queues'),'ws63_native_aes_tasks_quiescent'),
        no_new_algorithm_or_pcm_pool=not any(edge(body,n) for body in (ctor,irq,proxy,cancel) for n in
            ('LOS_MemAlloc','osal_kthread_create','audio_pcm_submit','osal_printk')),
    )
    if not all(checks.values()):raise ValueError('compiled AES64 task custody changed: '+repr(checks))
    return dict(version=1,checks=checks,scope='AES64 source/IRQ/native callback/native return witnesses, not full CFG, engine, owner-message or future-source fence',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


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
    for key,(obj,fn) in {**FUNCTIONS,**RETIRE_FUNCTIONS}.items():
        if obj not in objects:
            p=out/obj;p.write_bytes(run('ar','p',LIB,obj));objects[obj]=p
            (out/(obj+'.relocations')).write_bytes(run('objdump','-r',p))
        text=run('objdump','-dr','--section=.text.'+fn,objects[obj]).decode()
        (out/(fn+'.asm')).write_text(text);parts[key]=text
    archive_parts=parts;archive=archive_contract(parts);parts={}
    for key,(lo,hi) in {**ROM_FUNCTIONS,**RETIRE_ROM_FUNCTIONS,**TASK_ROM_FUNCTIONS,**AES_BOUNDARY_ROM_FUNCTIONS}.items():
        parts[key]=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            f'--start-address={lo}',f'--stop-address={hi}',rom).decode()
        (out/(key+'.rom.asm')).write_text(parts[key]);(out/(key+'.rom.bin')).write_bytes(rom_data[lo-0x100000:hi-0x100000])
    native=rom_contract(parts);retirement=retirement_contract(archive_parts,parts);task_rom=task_rom_contract(parts)
    aes_boundary=aes_boundary_contract(parts)
    symbols=run('nm','-n','-S',elf).decode();(out/'symbols.txt').write_text(symbols)
    selected=RETIRE_LINKED+(WORKER_LINKED if re.search(
        r'^[0-9a-f]+ [0-9a-f]+ T ws63_native_crypto_worker_quiescent$',symbols,re.M) else ())
    task_custody=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T ws63_native_crypto_tasks_quiescent$',symbols,re.M))
    if task_custody:selected+=TASK_LINKED
    aes_gate=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T ws63_native_aes_quiescent$',symbols,re.M))
    if aes_gate:selected+=('ws63_native_aes_quiescent','ble_isr','dts_osal_ble_isr','dts_ble_intc_init','dts_ble_int_func_reg','bt_init')
    aes_owned=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T ws63_native_aes_tasks_quiescent$',symbols,re.M))
    if aes_owned:selected+=('__wrap_encrypt_init','__wrap_encrypt_reset','__wrap_encrypt_deinit','ws63_native_aes_submit',
        'ws63_native_aes_irq','ws63_native_aes_callback_proxy','ws63_native_aes_tasks_cancel','aes_task_free','aes_retired',
        'ws63_native_aes_tasks_binding_mode','ws63_native_aes_tasks_quiescent','bt_reset','bt_terminate','bt_thread_handle')
    linked='\n'.join(run('objdump','-d','--disassemble='+name,elf).decode() for name in selected)
    (out/'retirement-linked.asm').write_text(linked)
    linked_custody=linked_retirement(linked,symbols)
    tasks=linked_task_ownership(linked,symbols) if task_custody else None
    aes=linked_aes_quiet(linked,symbols) if aes_gate else None
    owned=linked_aes_tasks(linked,symbols,message_custody=bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T __wrap_fsm_common_msg_process$',symbols,re.M))) if aes_owned else None
    table=dispatch_table(elf.read_bytes(),symbols);(out/'derive-table.bin').write_bytes(bytes.fromhex(table['bytes']))
    (out/'driver.py').write_bytes(Path(__file__).read_bytes())
    result=dict(scope='pinned static KDF/task/message custody boundaries only; not producer fencing or hardware acceptance',
        repository=repository_state(),commands=commands,archive_checks=archive,rom_checks=native,
        retirement=retirement,linked_retirement=linked_custody,dispatch_table=table,
        ram_queue_message_checks=task_rom,linked_ram_task_custody=tasks,
        aes_boundary_checks=aes_boundary,linked_aes_quiet=aes,
        linked_aes_task_custody=owned,
        inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in (LIB,rom,elf,TOOL/'riscv32-linux-musl-objdump',TOOL/'riscv32-linux-musl-nm')},
        conclusions=['ROM derivation dispatch index1 initially selects AES64B; RAM hash tasks use80B',
            'native service deletion has tag-scoped cancellation across two derivation queues',
            'owner completion and crypto self kick may share0xb004f but have different destinations/payloads',
            'callback return precedes owner-message retirement and native task free',
            'SM3 trigger posts0xb0098 to DM before a separate native worker is created',
            'triggered flag is cleared before worker execute; zero is not a worker-return fence',
            'dispatch handler result1/2 does not take the normal native message-free branch'],
        unknown=['live chosen derivation branch and runtime table changes','active task cancellation vs concurrent callback/engine work',
            'per-generation future-producer closure and native service/message retirement',
            'global clear/cancel versus active engine and retained message ownership',
            'RAM message-allocation failure global recovery'],
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False,
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()})
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name');p.add_argument('--rom',required=True,type=Path);p.add_argument('--elf',required=True,type=Path);a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('fresh artifacts directory name required')
    try:r=audit(ROOT/'artifacts/ws63-audio'/a.name,a.rom,a.elf)
    except (OSError,ValueError,struct.error,subprocess.CalledProcessError) as e:p.error(str(e))
    print(json.dumps(dict(archive_checks=len(r['archive_checks']),rom_checks=len(r['rom_checks']),
        retirement_checks=len(r['retirement']['checks']),
        result=str(ROOT/'artifacts/ws63-audio'/a.name/'result.json'),secure_recovery_proved=False)));return 0


if __name__=='__main__':raise SystemExit(main())
