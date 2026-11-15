"""Compiled ownership witnesses/negative fixtures, never AES/RF execution."""
import unittest
import audit_crypto_producers as a
from pcm_profile import campaign_profile


def fixture(phase_derived=False):
    rows={
        '__wrap_encrypt_init':['jal <encrypt_init>','li a1,0x321300','li a1,0x321400'],
        '__wrap_encrypt_reset':['ret'],'__wrap_encrypt_deinit':['ret'],
        'ws63_native_aes_submit':['li a0,64','jal <dts_malloc>','li a0,1','jal <fsm_msg_alloc>',
            'jal <memcpy_s>','li a1,0x321500','jal <list_insert_back>','jal <fsm_send_msg>','jal <fsm_msg_buf_free>'],
        'ws63_native_aes_irq':['jal <encrypt_done_aes>','jal <aes_retired>'],
        'ws63_native_aes_callback_proxy':['jal <osal_in_interrupt>','jalr a5'],
        'ws63_native_aes_tasks_cancel':['jal <list_init>','jal <encrypt_cancel_key_deriv_algo_tasks>'],
        'aes_task_free':['jal <dts_free>','jal <aes_retired>'],
        'aes_retired':['ret'],
        'bt_init':['jal <__wrap_encrypt_init>'],
        '__wrap_encrypt_cancel_key_deriv_algo_tasks':['jal <ws63_native_aes_tasks_cancel>'],
        'parent_auth_queues':['jal <ws63_native_aes_tasks_quiescent>'],
        'bt_reset':['jal <__wrap_encrypt_reset>'],
        'bt_terminate':['jal <__wrap_encrypt_deinit>'],
        'bt_thread_handle':['jal <bt_init>','jal <fsm_common_msg_process>'],
    }
    if phase_derived:
        rows['ws63_native_aes_submit']=['li a0,64','jal <dts_malloc>','lbu s5,16(a4)',
            'beqi s5,1,321314 <ws63_native_aes_submit+0x14>','ret','nop','mv a0,s5',
            'jal <fsm_msg_alloc>','jal <memcpy_s>','li a1,0x321500','jal <list_insert_back>',
            'jal <fsm_send_msg>','jal <fsm_msg_buf_free>']
    asm=[];nm=[]
    for i,(n,r) in enumerate(rows.items()):
        addr=0x321000+0x100*i;nm.append(f'{addr:08x} {len(r)*4:08x} T {n}');asm.append(f'{addr:x} <{n}>:')
        asm.extend(f' {addr+4*k:x}: 00000013 {v}' for k,v in enumerate(r))
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


class Link(unittest.TestCase):
    def test_source_constructor_native_irq_and_free_return(self):
        q=a.linked_aes_tasks(*fixture());self.assertEqual(len(q['checks']),20)
        self.assertFalse(q['hardware_execution']);self.assertFalse(q['secure_recovery_proved'])

    def test_required_edges_and_proxies_cannot_be_removed(self):
        asm,nm=fixture()
        for before in ('jal <__wrap_encrypt_init>','jal <encrypt_init>','li a1,0x321400','li a0,64',
                'jal <fsm_msg_alloc>','li a1,0x321500','jal <encrypt_done_aes>','jal <aes_retired>',
                'jal <dts_free>','jal <ws63_native_aes_tasks_cancel>','jal <ws63_native_aes_tasks_quiescent>',
                'jal <encrypt_cancel_key_deriv_algo_tasks>','jal <list_init>','jal <fsm_msg_buf_free>'):
            with self.subTest(before=before),self.assertRaises(ValueError):a.linked_aes_tasks(asm.replace(before,'nop'),nm)

    def test_wrong_callback_context_weak_binding_or_added_execution_rejected(self):
        asm,nm=fixture()
        for text,names in ((asm.replace('jal <osal_in_interrupt>','nop'),nm),
            (asm,nm.replace('T ws63_native_aes_submit','W ws63_native_aes_submit')),
            (asm,nm+nm),(asm.replace('jal <memcpy_s>','jal <osal_printk>'),nm)):
            with self.assertRaises(ValueError):a.linked_aes_tasks(text,names)

    def test_adjacent_data_cannot_supply_native_free_return(self):
        asm,nm=fixture();asm=asm.replace('321700: 00000013 jal <dts_free>','321700: 00000013 nop')
        asm+='321708 <data>:\n 321708: 00000013 jal <dts_free>\n'
        with self.assertRaises(ValueError):a.linked_aes_tasks(asm,nm)

    def test_paired_task1_requires_snapshot2_and_legacy_remains_explicit(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1,crypto_worker_custody_version=1,
            crypto_task_custody_version=1,crypto_aes_quiet_version=2,crypto_aes_task_custody_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for key,values in [('crypto_aes_task_custody_version',(0,2,True,'1',None)),('crypto_aes_quiet_version',(0,1,True,'2',None))]:
            for v in values:
                with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,**{key:v})})
        old=dict(p,crypto_aes_quiet_version=1);del old['crypto_aes_task_custody_version']
        self.assertEqual(campaign_profile({'a':old,'b':dict(old)}),(10000,320,False))

    def test_compiler_reuses_checked_private_one_only_without_register_clobber(self):
        asm,nm=fixture(True);self.assertTrue(a.linked_aes_tasks(asm,nm)['checks']['original_message1'])
        for before,after in [('beqi s5,1','beqi s5,2'),('lbu s5,16','lbu s5,20'),
                ('321314: 00000013 nop','321314: 00000013 li s5,2'),
                ('321314 <ws63_native_aes_submit+0x14>','399000 <data>')]:
            with self.assertRaises(ValueError):a.linked_aes_tasks(asm.replace(before,after),nm)


if __name__=='__main__':unittest.main()
