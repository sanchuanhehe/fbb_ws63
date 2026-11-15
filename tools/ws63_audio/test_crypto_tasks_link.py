"""Positive compiled witnesses + counterexamples, not runtime KDF proof."""
import unittest
import audit_crypto_producers as audit
from test_crypto_producers import linked_fixture
from pcm_profile import campaign_profile


def fixture():
    functions={
        'encrypt_set_hash_task':['jal <ws63_crypto_task_begin>','li a0,80','jal <dts_malloc>',
            'jal <ws63_crypto_task_attach>','li a0,1','jal <fsm_msg_alloc>','jal <memcpy_s>',
            'jal <__wrap_dts_disable_int>','jal <ws63_crypto_task_publish>','jal <list_insert_back>',
            'jal <__wrap_dts_enable_int>','jal <fsm_send_msg>','jal <ws63_crypto_task_producer_end>',
            'jal <ws63_crypto_task_private_free>','jal <ws63_crypto_task_allocation_failed>','jal <fsm_msg_buf_free>'],
        'encrypt_done_sm3':['lw a0,52(a1)','lw a0,56(a1)','lbu a0,60(a1)','lbu a0,61(a1)',
            'jal <memcpy_s>','li a0,32','jal <osal_irq_restore>','jalr a5','jal <osal_irq_lock>',
            'li a0,0x39ffff','li a2,0xb004f','jal <fsm_send_basic_msg>','jal <list_pop>','jal <free_owned>'],
        '__wrap_encrypt_cancel_key_deriv_algo_tasks':['lbu a0,60(a1)','jal <list_pop>',
            'jal <list_insert_back>','jal <list_init>','jal <encrypt_cancel_key_deriv_algo_tasks>'],
        'encrypt_clear_sm3_tasks':['jal <native_encrypt_clear_sm3_tasks>'],
        'free_owned':['jal <dts_free>'],
        'ws63_crypto_task_private_free':['jal <free_owned>'],
        'parent_auth_queues':['jal <ws63_native_crypto_tasks_quiescent>'],
        'lm_gle_del_enc_change_srv_fsm_act':['jal <__wrap_encrypt_cancel_key_deriv_algo_tasks>'],
        'ws63_native_crypto_tasks_quiescent':['ret'],
        'lm_gle_acb_set_sk_hash_task':['jal <encrypt_set_hash_task>'],
        'encrypt_set_sm3_task':['j <encrypt_set_hash_task>'],
    }
    asm=[];nm=[]
    for i,(name,rows) in enumerate(functions.items()):
        base=0x320000+0x100*i;nm.append(f'{base:08x} {len(rows)*4:08x} T {name}')
        asm.append(f'{base:x} <{name}>:')
        asm.extend(f' {base+n*4:x}: 00000013 {r}' for n,r in enumerate(rows))
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


class Linked(unittest.TestCase):
    def test_task_profile_is_typed_paired_and_requires_checked_workers(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1,
            crypto_worker_custody_version=1,crypto_task_custody_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for value in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,crypto_task_custody_version=value)})
        wrong=dict(p,crypto_worker_custody_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':wrong,'b':dict(wrong)})
        old={k:v for k,v in p.items() if k!='crypto_task_custody_version'}
        self.assertEqual(campaign_profile({'a':old,'b':dict(old)}),(10000,320,False))

    def test_current_custody_and_original_publisher(self):
        asm,nm=fixture();q=audit.linked_task_ownership(asm,nm)
        self.assertEqual(len(q['checks']),12);self.assertFalse(q['hardware_execution'])
        self.assertFalse(q['secure_recovery_proved']);self.assertFalse(q['full_acceptance'])
        self.assertEqual(len(audit.linked_publish(asm,nm)['checks']),14)
        self.assertEqual(len(audit.linked_publish(*linked_fixture())['checks']),10)

    def test_active_layout_native_cancel_and_free_are_required(self):
        asm,nm=fixture()
        for before,after in (('lbu a0,60(a1)','lbu a0,62(a1)'),('lw a0,56(a1)','lw a0,58(a1)'),
                ('jal <encrypt_cancel_key_deriv_algo_tasks>','nop'),('jal <dts_free>','nop'),
                ('jal <ws63_native_crypto_tasks_quiescent>','nop'),('jal <list_init>','nop'),
                ('li a2,0xb004f','li a2,0xb004d'),('jal <native_encrypt_clear_sm3_tasks>','jal <fsm_list_free>')):
            with self.subTest(before=before),self.assertRaises(ValueError):
                audit.linked_task_ownership(asm.replace(before,after),nm)

    def test_missing_debt_or_early_publication_rejected(self):
        asm,nm=fixture()
        for text in (asm.replace('jal <ws63_crypto_task_producer_end>','nop'),
                     asm.replace('jal <ws63_crypto_task_begin>','nop'),
                     asm.replace('jal <ws63_crypto_task_private_free>','nop'),
                     asm.replace('jal <fsm_msg_buf_free>','nop'),
                     asm.replace('jal <ws63_crypto_task_publish>','nop')):
            with self.assertRaises(ValueError):audit.linked_publish(text,nm)

    def test_weak_missing_ambiguous_func_and_adjacent_data_rejected(self):
        asm,nm=fixture()
        for text,names in ((asm,nm.replace('T encrypt_done_sm3','W encrypt_done_sm3')),(asm,nm+nm),
            (asm,nm.replace('00320400 00000004 T free_owned','00320400 T free_owned')),
            (asm.replace('320400: 00000013 jal <dts_free>','320400: 00000013 nop')+
                '320404 <data>:\n 320404: 00000013 jal <dts_free>\n',nm)):
            with self.assertRaises(ValueError):audit.linked_task_ownership(text,names)

    def test_done_pop_must_follow_owner_message_and_no_new_heap(self):
        asm,nm=fixture()
        swapped=asm.replace('jal <fsm_send_basic_msg>','jal <list_pop>',1).replace(
            '320130: 00000013 jal <list_pop>','320130: 00000013 jal <fsm_send_basic_msg>')
        for text in (swapped,asm.replace('jalr a5','jal <dts_malloc>')):
            with self.assertRaises(ValueError):audit.linked_task_ownership(text,nm)

    def test_actual_byte_loads_and_exact_irq_trampolines(self):
        # Replace the two 32-bit loads without borrowing adjacent bytes.
        asm,nm=fixture()
        # The synthetic function has spare space; retain unique instruction
        # addresses and expand its declared FUNC size with the added rows.
        start=asm.index('320100 <encrypt_done_sm3>:');end=asm.index('320200 <',start)
        lines=asm[start:end].splitlines()[1:];rows=[]
        for line in lines:
            row=line.split('00000013 ',1)[1]
            if row in ('lw a0,52(a1)','lw a0,56(a1)'):
                off=52 if '52' in row else 56;rows.extend(f'lbu a0,{off+n}(a1)' for n in range(4))
            else:rows.append(row)
        body='320100 <encrypt_done_sm3>:\n'+''.join(f' {0x320100+4*n:x}: 00000013 {r}\n' for n,r in enumerate(rows))
        asm=asm[:start]+body+asm[end:];nm=nm.replace('00320100 00000038','00320100 '+f'{len(rows)*4:08x}')
        asm=asm.replace('<osal_irq_lock>','<__wrap_osal_irq_lock>').replace('<osal_irq_restore>','<__wrap_osal_irq_restore>')
        asm+='14cea8 <__wrap_osal_irq_lock>:\n 14cea8: 00000013 j <osal_irq_lock>\n14ceb8 <__wrap_osal_irq_restore>:\n 14ceb8: 00000013 j <osal_irq_restore>\n'
        nm+='0014cea8 T __wrap_osal_irq_lock\n0014ceb8 T __wrap_osal_irq_restore\n'
        self.assertTrue(all(audit.linked_task_ownership(asm,nm)['checks'].values()))
        for text,names in ((asm,nm.replace('0014cea8','0014cea4')),
                (asm.replace('j <osal_irq_restore>','j <other>'),nm),
                (asm.replace('lbu a0,55(a1)','lbu a0,54(a1)'),nm)):
            with self.assertRaises(ValueError):audit.linked_task_ownership(text,names)


class NativeLayout(unittest.TestCase):
    def test_explicit_original_queue_header_and_private_message(self):
        rows={
            'queue_head':['lw a0,0(a0)'],'queue_tail':['lw a0,4(a0)'],'queue_size':['lw a0,8(a0)'],
            'queue_init':['li a5,0','sw a5,0(a0)','sw a5,4(a0)','sw a5,8(a0)'],
            'private_message_alloc':['push {ra},-16','addi a0,a0,20','jal ra,0x1366fc','nop','nop','addi a0,a0,20'],
            'private_message_free':['addi a0,a0,-20','j 0x136706']}
        # This is an instruction witness fixture, not executable machine code.
        parts={k:'\n'.join(f' {audit.TASK_ROM_FUNCTIONS[k][0]+2*n:x}: 0001 {r}' for n,r in enumerate(v)) for k,v in rows.items()}
        # jal is four bytes in the actual pinned ROM.
        parts['private_message_alloc']=parts['private_message_alloc'].replace('13f5ce: 0001 nop','13f5ce: 0001 addi a0,a0,20')
        self.assertTrue(all(audit.task_rom_contract(parts).values()))
        for k,before,after in (('queue_tail','4(a0)','8(a0)'),('private_message_free','-20','-16'),
                ('private_message_free','0x136706','0x1366fc')):
            wrong=dict(parts);wrong[k]=wrong[k].replace(before,after)
            with self.assertRaises(ValueError):audit.task_rom_contract(wrong)


if __name__=='__main__':unittest.main()
