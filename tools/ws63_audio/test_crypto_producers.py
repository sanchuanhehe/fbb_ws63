"""Pinned archive and synthetic ROM/table counterexamples; no device actions."""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

import audit_crypto_producers as audit
from test_firmware_equivalence import image


def archive_fixture(functions):
    if hashlib.sha256(audit.LIB.read_bytes()).hexdigest()!=audit.PIN:
        raise ValueError('requires pinned Controller SDK, never skip an ABI change')
    parts={}
    with tempfile.TemporaryDirectory() as tmp:
        objects={}
        for obj,_ in functions.values():
            if obj in objects:continue
            p=Path(tmp)/obj;p.write_bytes(subprocess.check_output([audit.TOOL/'riscv32-linux-musl-ar','p',audit.LIB,obj]));objects[obj]=p
        for key,(obj,name) in functions.items():
            parts[key]=subprocess.check_output([audit.TOOL/'riscv32-linux-musl-objdump','-dr','--section=.text.'+name,objects[obj]],text=True)
    return parts


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts=archive_fixture(audit.FUNCTIONS)

    def changed(self,key,old,new):
        self.assertIn(old,self.parts[key]);parts=dict(self.parts);parts[key]=parts[key].replace(old,new)
        with self.assertRaises(ValueError):audit.archive_contract(parts)

    def test_actual_archive(self):
        self.assertEqual(len(audit.archive_contract(self.parts)),9)

    def test_derivation_selector_tag_and_callback_are_not_final_cipher(self):
        for old,new in (('lbu\ta0,2(a2)','lbu\ta0,1(a2)'),('lui\ts1,0x500','lui\ts1,0x501'),
                        ('mv\ta3,s1','mv\ta3,s0'),('R_RISCV_48_LLUI\tlm_gle_acb_retrieve_sk','R_RISCV_48_LLUI\tother_callback')):
            self.changed('select',old,new)

    def test_native_tag_cancel_is_a_separate_boundary(self):
        self.changed('delete','lw\ta0,4(a1)','lw\ta0,8(a1)')
        self.changed('delete','R_RISCV_CALL\tencrypt_cancel_key_deriv_algo_tasks','R_RISCV_CALL\tencrypt_clear_sm3_tasks')

    def test_ram_publish_and_allocation_failure_order(self):
        self.changed('submit','li\ta0,80','li\ta0,64')
        self.changed('submit','R_RISCV_CALL\tlist_insert_back','R_RISCV_CALL\tlist_pop')
        self.changed('submit','R_RISCV_CALL\tdts_free','R_RISCV_CALL\tunproven_free')

    def test_callback_before_native_free_is_not_safe_retirement(self):
        self.changed('done','lw\ta1,52(s0)','lw\ta1,56(s0)')
        self.changed('done','R_RISCV_CALL\tdts_free','R_RISCV_CALL\tbtos_free')
        self.changed('done','R_RISCV_CALL\tfsm_send_basic_msg','R_RISCV_CALL\tfsm_send_msg')

    def test_self_message_has_its_own_payload_and_destination(self):
        self.changed('execute','li\ta0,1','li\ta0,0')
        self.changed('execute','l.li\ta1,0x39ffff','l.li\ta1,0x500000')
        self.changed('execute','sb\tzero,0(a0)','sb\tzero,1(a0)')

    def test_wrong_section_or_duplicate_addresses_do_not_form_a_witness(self):
        parts=dict(self.parts);parts['done']+=self.parts['done']
        with self.assertRaises(ValueError):audit.archive_contract(parts)
        self.changed('done','Disassembly of section .text.encrypt_done_sm3:','Disassembly of section .rodata.encrypt_done_sm3:')


def rom_fixture():
    # Only instruction-contract fixtures. The CLI separately pins/extracts the
    # real ROM bytes; these strings are NEVER hardware or full ROM CFG proof.
    rows={
      'derive':[(0x138d3a,'bgeui','a5,2,0x138d60'),(0x138d3e,'l.li','a6,0x1802e8'),(0x138d44,'muliadd','a5,a6,a5,24'),(0x138d48,'lw','a5,8(a5)'),(0x138d5c,'mv','a3,a4'),(0x138d5e,'jr','a5')],
      'cancel':[(0x138d8e,'mv','s2,a0'),(0x138d96,'l.li','a5,0x1802e8'),(0x138d9e,'lw','s0,4(a5)'),(0x138da2,'addi','s1,s1,24'),(0x138da4,'bnei','s1,48,0x138d96'),(0x138dda,'lw','a5,52(a0)'),(0x138dde,'bne','a5,s2,0x138de8'),(0x138de2,'jal','ra,0x136706'),(0x138dea,'jal','ra,0x13474a')],
      'aes_submit':[(0x1387d4,'li','a0,64'),(0x1387de,'jal','ra,0x1366fc'),(0x1387f4,'sw','s1,52(s0)'),(0x1387f6,'sw','s2,56(s0)'),(0x138800,'jal','ra,0x13f5c4'),(0x138806,'bnez','a0,0x138818'),(0x13880c,'j','0x136706'),(0x138824,'jal','ra,0x13474a'),(0x138834,'sb','a5,0(s1)')],
      'aes_done':[(0x138786,'lw','a5,56(s0)'),(0x138788,'lw','a2,52(s0)'),(0x13878e,'jalr','a5'),(0x138790,'lw','a1,52(s0)'),(0x138792,'l.li','a2,0xb004f'),(0x138798,'l.li','a0,0x39ffff'),(0x13879e,'jal','ra,0x13f7f6'),(0x1387a4,'jal','ra,0x134790'),(0x1387a8,'jal','ra,0x136706'),(0x1387ae,'jal','ra,0x13f5c4'),(0x1387b6,'li','a5,1'),(0x1387b8,'l.li','a1,0x39ffff'),(0x1387be,'sb','a5,0(a0)'),(0x1387c0,'l.li','a2,0xb004f'),(0x1387c6,'mv','a0,a1'),(0x1387ca,'j','0x13f7d8')],
      'basic':[(0x13f7fa,'li','a0,20'),(0x13f800,'jal','ra,0x1366fc'),(0x13f806,'addi','a3,a0,20'),(0x13f812,'j','0x13f7d8')],
      'enqueue':[(0x13f784,'sw','a0,-12(a3)'),(0x13f788,'sw','a1,-8(a3)'),(0x13f78c,'sw','a2,-16(a3)')],
      'dispatch':[(0x13f532,'lw','a0,12(s1)'),(0x13f534,'jal','ra,0x13f4ae'),(0x13f546,'mv','a1,s1'),(0x13f548,'jalr','a5'),(0x13f55a,'mv','a0,s1'),(0x13f55c,'jal','ra,0x136706')],
      'process':[(0x138c22,'lbu','a5,20(a1)'),(0x138c26,'bgeui','a5,2,0x138c46'),(0x138c48,'bnei','a4,79,0x138c60'),(0x138c54,'lw','s1,12(a5)'),(0x138c56,'lw','a5,20(a5)'),(0x138c5a,'jalr','a5'),(0x138c5c,'jalr','s1')],
    }
    for key,(lo,_) in audit.ROM_FUNCTIONS.items():
        if rows[key][0][0]!=lo:rows[key].insert(0,(lo,'nop',''))
    return {key:'\n'.join(f'{a:x}: 00000013 {op}\t{arg}' for a,op,arg in value)+'\n' for key,value in rows.items()}


class Rom(unittest.TestCase):
    def test_explicit_instruction_fixture(self):
        self.assertEqual(len(audit.rom_contract(rom_fixture())),9)

    def test_wrong_target_layout_tag_or_message_kind_rejected(self):
        for key,old,new in (('derive','a5,8(a5)','a5,12(a5)'),('cancel','a5,52(a0)','a5,56(a0)'),
              ('aes_submit','a0,64','a0,80'),('aes_done','a1,52(s0)','a1,56(s0)'),
              ('aes_done','a1,0x39ffff','a1,0x500000'),('basic','a0,20','a0,21'),
              ('enqueue','a1,-8(a3)','a1,-12(a3)'),('dispatch','a0,12(s1)','a0,8(s1)'),
              ('process','a5,20(a1)','a5,16(a1)')):
            parts=rom_fixture();self.assertIn(old,parts[key]);parts[key]=parts[key].replace(old,new)
            with self.subTest(key=key),self.assertRaises(ValueError):audit.rom_contract(parts)

    def test_duplicate_or_adjacent_instruction_cannot_stand_in_for_real_function(self):
        for extra in ('\n138d32: 00000013 nop\n','\n138d62: 00000013 nop\n'):
            parts=rom_fixture();parts['derive']+=extra
            with self.assertRaises(ValueError):audit.rom_contract(parts)


def retirement_rom_fixture():
    # Explicit instruction witnesses only. Never a scheduler/engine simulation.
    rows={
      'engine_trigger':[(0x136474,'l.li','a2,0xb0098'),(0x13647a,'l.li','a1,0x5ffff'),(0x136480,'l.li','a0,0x39ffff'),(0x136486,'jal','ra,0x13f7f6'),(0x13648a,'li','a0,0')],
      'engine_select':[(0x138df4,'lbu','a5,1845(a4)'),(0x138df8,'beqz','a5,0x138e0a'),(0x138e00,'lw','a5,16(a5)'),(0x138e02,'sb','zero,1845(a4)'),(0x138e06,'beqz','a5,0x138e14'),(0x138e08,'jr','a5')],
      'engine_create':[(0x13637c,'l.li','s1,0x1825a0'),(0x136382,'lbu','s0,0(s1)'),(0x136384,'bnez','s0,0x1363ce'),(0x136396,'l.li','a1,0x14c9d8'),(0x1363a2,'jal','ra,0x14cb30'),(0x1363a6,'l.li','a5,0x18259c'),(0x1363ac,'sw','a0,0(a5)'),(0x1363c4,'sb','a5,0(s1)')],
      'engine_need_delete':[(0x1363d0,'l.li','a4,0x1825a1'),(0x1363d6,'li','a5,1'),(0x1363d8,'sb','a5,0(a4)')],
      'engine_check_delete':[(0x1363e4,'lbu','a5,0(s0)'),(0x1363e6,'beqz','a5,0x136402'),(0x1363ee,'lw','a0,0(s1)'),(0x1363f0,'jal','ra,0x14cb38'),(0x1363fc,'sb','a5,0(s0)'),(0x1363fe,'sb','a5,0(a4)'),(0x136400,'sw','a5,0(s1)')],
      'aes_start':[(0x13885c,'jal','ra,0x13471e'),(0x138862,'sb','a5,60(a0)'),(0x1388d0,'ori','a5,a5,1'),(0x1388d4,'sw','a5,672(s0)'),(0x1388d8,'li','a5,1'),(0x1388dc,'popret','{ra,s0},16')],
    }
    parts=rom_fixture()
    for key,(lo,_) in audit.RETIRE_ROM_FUNCTIONS.items():
        if rows[key][0][0]!=lo:rows[key].insert(0,(lo,'nop',''))
        parts[key]='\n'.join(f'{a:x}: 00000013 {op}\t{arg}' for a,op,arg in rows[key])+'\n'
    parts['dispatch']+='\n'.join(f'{a:x}: 00000013 {op}\t{arg}' for a,op,arg in (
        (0x13f522,'jal','ra,0x134790'),(0x13f528,'jal','ra,0x14caf8'),
        (0x13f54a,'beqz','a0,0x13f55a'),(0x13f54c,'bltz','a0,0x13f538'),
        (0x13f550,'bgei','a0,3,0x13f538'),(0x13f558,'j','0x13f520')))+'\n'
    parts['process']+='\n'.join(f'{a:x}: 00000013 {op}\t{arg}' for a,op,arg in (
        (0x138c42,'sb','a0,0(s0)'),(0x138c5e,'j','0x138c42')))+'\n'
    return parts


class Retirement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive=archive_fixture(audit.RETIRE_FUNCTIONS)

    def rejected(self,key,old,new,*,archive=False):
        a=dict(self.archive);r=retirement_rom_fixture();parts=a if archive else r
        self.assertIn(old,parts[key]);parts[key]=parts[key].replace(old,new)
        with self.assertRaises(ValueError):audit.retirement_contract(a,r)

    def test_actual_archive_with_explicit_rom_fixture_has_no_fence_claim(self):
        result=audit.retirement_contract(self.archive,retirement_rom_fixture())
        self.assertEqual(len(result['checks']),13)
        for k in ('hardware_execution','secure_recovery_proved','full_acceptance'):
            self.assertFalse(result[k])

    def test_async_trigger_and_owner_cannot_be_replaced_by_inline_or_crypto_owner(self):
        for key,old,new in (('engine_trigger','a2,0xb0098','a2,0xb004f'),
            ('engine_trigger','a1,0x5ffff','a1,0x39ffff'),
            ('engine_create','a1,0x14c9d8','a1,0x138df0'),
            ('engine_create','a5,0x18259c','a5,0x1825a0'),
            ('aes_start','a5,60(a0)','a5,52(a0)')):
            with self.subTest(key=key):self.rejected(key,old,new)

    def test_worker_return_trigger_clear_and_delete_are_distinct_boundaries(self):
        for key,old,new in (('engine_select','sb\tzero,1845(a4)','sb\tzero,1844(a4)'),
            ('engine_select','a5,16(a5)','a5,20(a5)'),
            ('engine_need_delete','a4,0x1825a1','a4,0x18259c'),
            ('engine_check_delete','ra,0x14cb38','ra,0x136706')):
            with self.subTest(key=key):self.rejected(key,old,new)
        self.rejected('worker','R_RISCV_CALL\tdts_btc_crypto_task_need_delete',
            'R_RISCV_CALL\tdts_btc_crypto_task_chk_del',archive=True)
        self.rejected('start_sm3','sb\ts0,60(a0)','sb\ts0,52(a0)',archive=True)

    def test_cancel_active_read_and_allocator_are_not_silently_accepted(self):
        self.rejected('cancel','ra,0x136706','ra,0x13f5d6')
        parts=retirement_rom_fixture();parts['cancel']+='138de4: 00000013 lbu a4,60(a0)\n'
        with self.assertRaises(ValueError):audit.retirement_contract(self.archive,parts)

    def test_dispatch_retained_1_2_and_popped_active_message_are_preserved(self):
        for old,new in (('beqz\ta0,0x13f55a','bnez\ta0,0x13f55a'),
            ('a0,3,0x13f538','a0,2,0x13f538'),('ra,0x134790','ra,0x13471e'),
            ('j\t0x13f520','j\t0x13f55a')):
            self.rejected('dispatch',old,new)

    def test_state_write_must_follow_done_and_next_start(self):
        self.rejected('process','j\t0x138c42','j\t0x138c46')
        self.rejected('process','sb\ta0,0(s0)','sb\tzero,0(s0)')

    def test_global_clear_is_not_a_tag_scoped_safe_cancel(self):
        self.rejected('clear_sm3','R_RISCV_CALL\tfsm_list_free',
            'R_RISCV_CALL\tencrypt_cancel_key_deriv_algo_tasks',archive=True)

    def test_duplicate_wrong_section_or_adjacent_rom_region_is_rejected(self):
        self.rejected('worker','Disassembly of section .text.bt_crypto_thread_handle:',
            'Disassembly of section .rodata.bt_crypto_thread_handle:',archive=True)
        for extra in ('\n1363dc: 00000013 nop\n','\n136404: 00000013 nop\n'):
            r=retirement_rom_fixture();r['engine_check_delete']+=extra
            with self.assertRaises(ValueError):audit.retirement_contract(self.archive,r)


def retirement_link_fixture():
    rows={
        'bt_crypto_thread_handle':(0x320000,['jal <encrypt_execute_task>',
            'jal <dts_btc_crypto_task_need_delete>','j <dts_thread_set_sem>']),
        '__wrap_bt_crypto_thread_handle':(0x14c9d8,['j <bt_crypto_thread_handle>']),
        'dm_co_encrypt_execute_task_act':(0x320100,['jal <dts_btc_crypto_task_create>']),
        '__wrap_dts_task_create':(0x14cb30,['j <dts_task_create>']),
        '__wrap_dts_task_destroy':(0x14cb38,['j <dts_task_destroy>']),
        'dts_task_create':(0x320200,['jal <osal_kthread_create>']),
        'dts_task_destroy':(0x320300,['li a1,0','j <osal_kthread_destroy>']),
    }
    asm=[];nm=[]
    for name,(addr,body) in rows.items():
        nm.append(f'{addr:08x} {len(body)*4:08x} T {name}')
        asm.append(f'{addr:x} <{name}>:')
        asm.extend(f' {addr+4*i:x}: 00000013 {text}' for i,text in enumerate(body))
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


class RetirementLinked(unittest.TestCase):
    def test_explicit_saved_elf_contract_has_no_live_claim(self):
        result=audit.linked_retirement(*retirement_link_fixture())
        self.assertEqual(len(result['checks']),7)
        self.assertFalse(result['hardware_execution']);self.assertFalse(result['secure_recovery_proved'])

    def test_wrong_trampoline_missing_edge_order_or_owner_rejected(self):
        asm,nm=retirement_link_fixture()
        for text,names in ((asm,nm.replace('0014c9d8','0014c9dc')),
            (asm,nm+nm),
            (asm.replace('j <bt_crypto_thread_handle>','j <other_worker>'),nm),
            (asm.replace('320000: 00000013 jal <encrypt_execute_task>',
                         '320000: 00000013 jal <dts_btc_crypto_task_need_delete>').replace(
                         '320004: 00000013 jal <dts_btc_crypto_task_need_delete>',
                         '320004: 00000013 jal <encrypt_execute_task>'),nm),
            (asm.replace('li a1,0','li a1,1'),nm)):
            with self.assertRaises(ValueError):audit.linked_retirement(text,names)

    def test_adjacent_nonfunction_data_cannot_supply_native_destroy(self):
        asm,nm=retirement_link_fixture();asm=asm.replace('j <osal_kthread_destroy>','nop')
        asm+='320308 <data>:\n 320308: 00000013 j <osal_kthread_destroy>\n'
        with self.assertRaises(ValueError):audit.linked_retirement(asm,nm)


def table_fixture():
    symbols={
        'g_encrypt_key_deriv_tab':0x1802e8,'g_sm3_state':0x182734,'g_sm3_queue':0x182728,
        'encrypt_set_sm3_task':0x320100,'encrypt_start_sm3':0x320200,
        'encrypt_execute_sm3':0x320300,'encrypt_done_sm3':0x320400,
        'g_aes_state':0x182724,'g_aes_queue':0x182718,
        'encrypt_set_aes_task':0x1387d0,'encrypt_start_aes':0x138848}
    words=[symbols[n] for n in ('g_sm3_state','g_sm3_queue','encrypt_set_sm3_task','encrypt_start_sm3','encrypt_execute_sm3','encrypt_done_sm3','g_aes_state','g_aes_queue','encrypt_set_aes_task','encrypt_start_aes')]+[0,0]
    raw=bytearray(image(text=struct.pack('<12I',*words),debug=b''))
    struct.pack_into('<I',raw,52+8,0x1802e8);struct.pack_into('<I',raw,256+40+12,0x1802e8)
    nm='\n'.join(f'{v:08x} A {n}' for n,v in symbols.items())+'\n'
    return bytes(raw),nm


class Table(unittest.TestCase):
    def test_saved_table_is_not_live_algorithm_selection(self):
        raw,nm=table_fixture();q=audit.dispatch_table(raw,nm)
        self.assertEqual(q['entries'][1]['fields']['submit'],0x1387d0)
        self.assertFalse(q['full_acceptance'])

    def test_ambiguous_symbol_wrong_pointer_or_nonbacked_table_fails(self):
        raw,nm=table_fixture();wrong=bytearray(raw);struct.pack_into('<I',wrong,128+8*4,0x320100)
        for data,names in ((bytes(wrong),nm),(raw,nm+nm),(raw,nm.replace('001802e8','001802ec')),
                           (raw[:200],nm),(raw,nm.replace('encrypt_done_sm3','missing'))):
            with self.subTest(names=names[:30]),self.assertRaises((ValueError,struct.error)):
                audit.dispatch_table(data,names)


def linked_fixture():
    functions={
      'encrypt_set_hash_task':['li a0,80','jal <dts_malloc>','li a0,1','jal <fsm_msg_alloc>',
        'jal <memcpy_s>','jal <__wrap_dts_disable_int>','jal <list_insert_back>',
        'jal <__wrap_dts_enable_int>','jal <fsm_send_msg>','jal <dts_free>'],
      'lm_gle_acb_set_sk_hash_task':['jal <encrypt_set_hash_task>'],
      'encrypt_set_sm3_task':['j <encrypt_set_hash_task>']}
    assembly=[];symbols=[]
    for i,(name,rows) in enumerate(functions.items()):
        base=0x1000+i*0x100;symbols.append(f'{base:08x} {len(rows)*4:08x} T {name}')
        assembly.append(f'{base:08x} <{name}>:')
        assembly.extend(f' {base+4*n:x}: 00000013 {row}' for n,row in enumerate(rows))
    return '\n'.join(assembly)+'\n','\n'.join(symbols)+'\n'


class Linked(unittest.TestCase):
    def test_explicit_source_order_contract(self):
        asm,nm=linked_fixture();q=audit.linked_publish(asm,nm)
        self.assertEqual(len(q['checks']),10);self.assertFalse(q['full_acceptance'])

    def test_old_order_wrong_target_or_weak_source_rejected(self):
        asm,nm=linked_fixture()
        bad=asm.replace('jal <fsm_msg_alloc>','jal <list_insert_back>').replace(
            '1018: 00000013 jal <list_insert_back>','1018: 00000013 jal <fsm_msg_alloc>')
        for text,names in ((bad,nm),(asm.replace('<encrypt_set_hash_task>','<native_encrypt_set_hash_task>'),nm),
                           (asm,nm.replace(' T encrypt_set_hash_task',' W encrypt_set_hash_task'))):
            with self.assertRaises(ValueError):audit.linked_publish(text,names)

    def test_adjacent_data_does_not_supply_missing_free(self):
        asm,nm=linked_fixture();asm=asm.replace('1024: 00000013 jal <dts_free>','1024: 00000013 nop')
        asm+='2000 <not_a_function>:\n 2000: 00000013 jal <dts_free>\n'
        with self.assertRaises(ValueError):audit.linked_publish(asm,nm)


if __name__=='__main__':unittest.main()
