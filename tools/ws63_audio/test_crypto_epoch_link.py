"""Synthetic parent KDF/argument witnesses; no native or security execution."""
import unittest
import audit_crypto_epoch as a
from audit_crypto_producers import _aes_message_one
from pcm_profile import campaign_profile


def fixture():
    rows={
        'ws63_crypto_epoch_admit':['li a4,0x321f00'],
        'ws63_crypto_epoch_bind':['jal <ws63_native_llcp_parent_alive>'],
        'ws63_crypto_epoch_close':['jal <ws63_native_llcp_parent_alive>'],
        'ws63_crypto_epoch_retire':['jal <ws63_native_crypto_tasks_quiescent>','jal <ws63_native_aes_tasks_quiescent>',
            'jal <ws63_native_aes_quiescent>','jal <ws63_native_crypto_worker_quiescent>','jal <ws63_native_crypto_messages_quiescent>'],
        'ws63_crypto_epoch_current':['ret'],
        'ws63_crypto_epoch_callback':['ret'],
        'ws63_parent_auth_arm':['jal <ws63_crypto_epoch_bind>'],
        'ws63_parent_auth_retire':['jal <ws63_crypto_epoch_close>','jal <parent_auth_queues>',
            'jal <ws63_crypto_epoch_retire>','jal <ws63_parent_crypto_retire>'],
        'ws63_crypto_task_begin':['jal <ws63_crypto_epoch_admit>'],
        'ws63_crypto_task_publish':['jal <ws63_crypto_epoch_current>'],
        'encrypt_done_sm3':['jal <ws63_crypto_epoch_callback>'],
        'ws63_native_aes_submit':['jal <ws63_crypto_epoch_admit>','jal <ws63_crypto_epoch_current>'],
        'ws63_native_aes_callback_proxy':['jal <ws63_crypto_epoch_callback>'],
        'parent_auth_retired':['jal <ws63_native_crypto_epoch_get_stats>'],
    }
    asm=[];nm=['00321f00 00000004 T lm_gle_acb_retrieve_sk']
    for i,(n,r) in enumerate(rows.items()):
        addr=0x321000+i*0x100;nm.append(f'{addr:08x} {4*len(r):08x} T {n}');asm.append(f'{addr:x} <{n}>:')
        asm.extend(f' {addr+4*k:x}: 00000013 {v}' for k,v in enumerate(r))
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


def original():
    return '''Disassembly of section .text.lm_gle_acb_set_sk_hash_task:
00000000 <lm_gle_acb_set_sk_hash_task>:
 0: 00000013 nop
 2: 00000013 lui s1,0x500
 18: 00000013 or s1,s1,a0
 2e: R_RISCV_CALL encrypt_set_hash_task
 66: R_RISCV_CALL encrypt_set_key_deriv_algo_task
 90: R_RISCV_48_LLUI lm_gle_acb_retrieve_sk
 96: 00000013 mv a3,s1
'''


class Witness(unittest.TestCase):
    def test_bound_call_and_callback_identity(self):
        q=a.linked(*fixture());self.assertEqual(len(q['checks']),14)
        self.assertFalse(q['hardware_execution']);self.assertFalse(q['secure_recovery_proved'])
        self.assertEqual(len(a.archive_contract(original())),5)

    def test_missing_guards_bad_identity_weak_or_duplicate_funcs_fail(self):
        asm,nm=fixture()
        for s in ('jal <ws63_crypto_epoch_bind>','jal <ws63_crypto_epoch_close>','jal <ws63_crypto_epoch_retire>',
                'jal <ws63_crypto_epoch_current>','jal <ws63_crypto_epoch_callback>',
                'jal <ws63_crypto_epoch_admit>','jal <ws63_native_crypto_messages_quiescent>',
                'jal <ws63_native_crypto_epoch_get_stats>','li a4,0x321f00'):
            with self.subTest(s=s),self.assertRaises(ValueError):a.linked(asm.replace(s,'nop'),nm)
        for names in (nm+nm,nm.replace('T ws63_crypto_epoch_admit','W ws63_crypto_epoch_admit')):
            with self.assertRaises(ValueError):a.linked(asm,names)

    def test_original_tag_callback_and_calls_cannot_be_guessed(self):
        for before,after in [('s1,0x500','s1,0x5000'),('s1,s1,a0','s1,s1,a1'),('a3,s1','a3,s0'),
                ('lm_gle_acb_retrieve_sk','other_callback'),('encrypt_set_hash_task','other_task'),
                ('encrypt_set_key_deriv_algo_task','other_aes')]:
            with self.assertRaises(ValueError):a.archive_contract(original().replace(before,after))

    def test_adjacent_data_or_print_cannot_supply_a_guard(self):
        asm,nm=fixture();asm=asm.replace('321800: 00000013 jal <ws63_crypto_epoch_admit>','321800: 00000013 nop')
        asm+='321804 <data>:\n321804: 00000013 jal <ws63_crypto_epoch_admit>\n'
        with self.assertRaises(ValueError):a.linked(asm,nm)
        asm,nm=fixture();asm=asm.replace('li a4,0x321f00','jal <osal_printk>\n321004: 00000013 li a4,0x321f00')
        nm=nm.replace('00000004 T ws63_crypto_epoch_admit','00000008 T ws63_crypto_epoch_admit')
        with self.assertRaises(ValueError):a.linked(asm,nm)

    def test_actual_message_argument_can_precede_only_bounded_stores(self):
        b=[(0,'lbu','s4,20(a0)'),(4,'beqi','s4,1,c <source+0xc>'),(8,'ret',''),
            (12,'mv','a0,s4'),(16,'sb','s3,55(s2)'),(20,'sb','zero,60(s2)'),(24,'jal','<fsm_msg_alloc>')]
        self.assertTrue(_aes_message_one(b,20));self.assertFalse(_aes_message_one(b,16))
        for row in ((16,'addi','a0,a0,1'),(16,'jal','<other>'),(16,'beqz','a0,18 <source>'),
                (16,'mv','s4,a1')):
            bad=list(b);bad[4]=row;self.assertFalse(_aes_message_one(bad,20),row)
        self.assertFalse(_aes_message_one([(0,'li','a0,1'),(4,'li','a0,2'),(8,'jal','<fsm_msg_alloc>')]))

    def test_paired_typed_epoch_requires_native_message_custody(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1,crypto_worker_custody_version=1,
            crypto_task_custody_version=1,crypto_aes_quiet_version=2,crypto_aes_task_custody_version=1,
            crypto_message_custody_version=1,crypto_parent_epoch_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,crypto_parent_epoch_version=v)})
        bad=dict(p);del bad['crypto_message_custody_version']
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})
        del p['crypto_parent_epoch_version'];self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))


if __name__=='__main__':unittest.main()
