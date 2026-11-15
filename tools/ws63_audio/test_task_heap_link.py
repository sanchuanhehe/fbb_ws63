"""Synthetic task kernel-return call witnesses; no native/kernel execution."""
import unittest
import audit_task_heap as a
from pcm_profile import campaign_profile


def fixture():
    rows={
        'ws63_native_task_heap_free':['jal <ws63_crypto_task_heap_claim>','jal <ws63_aes_task_heap_claim>',
            'jal <LOS_MemFree>','jal <ws63_crypto_task_heap_finish>','jal <ws63_aes_task_heap_finish>'],
        '__wrap_LOS_MemFree':['jal <ws63_native_task_heap_free>'],
        'ws63_crypto_task_attach':['jal <ws63_task_heap_attach>'],
        'free_owned':['jal <ws63_task_heap_prepare>','jal <dts_free>','jal <ws63_task_heap_ok>'],
        'ws63_crypto_task_heap_claim':['jal <ws63_task_heap_match>','jal <ws63_task_heap_claim>'],
        'ws63_crypto_task_heap_finish':['jal <ws63_task_heap_finish>'],
        'ws63_native_aes_submit':['jal <ws63_task_heap_attach>'],
        'aes_task_free':['jal <ws63_task_heap_prepare>','jal <dts_free>','jal <ws63_task_heap_ok>','jal <aes_retired>'],
        'ws63_native_aes_irq':['jal <ws63_task_heap_prepare>','jal <encrypt_done_aes>','jal <ws63_task_heap_ok>','jal <aes_retired>'],
        'ws63_aes_task_heap_claim':['jal <ws63_task_heap_match>','jal <ws63_task_heap_claim>'],
        'ws63_aes_task_heap_finish':['jal <ws63_task_heap_finish>'],
        'parent_auth_queues':['jal <ws63_native_task_heap_quiescent>'],
        'ws63_crypto_epoch_retire':['jal <ws63_native_task_heap_quiescent>'],
        'parent_auth_retired':['jal <ws63_native_task_heap_get_stats>'],
        'ws63_task_heap_prepare':['ret'],'ws63_task_heap_claim':['ret'],
        'ws63_task_heap_finish':['ret'],'ws63_native_task_heap_quiescent':['ret'],
    }
    asm=[];nm=[]
    for i,(n,r) in enumerate(rows.items()):
        addr=0x321000+i*0x100;nm.append(f'{addr:08x} {4*len(r):08x} T {n}');asm.append(f'{addr:x} <{n}>:')
        asm.extend(f' {addr+4*k:x}: 00000013 {v}' for k,v in enumerate(r))
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


class Witness(unittest.TestCase):
    def test_native_router_both_owners_and_real_kernel(self):
        q=a.linked(*fixture());self.assertEqual(len(q['checks']),16)
        self.assertFalse(q['hardware_execution']);self.assertFalse(q['secure_recovery_proved'])

    def test_removed_receipt_or_checks_cannot_pass(self):
        asm,nm=fixture()
        for before in ('jal <LOS_MemFree>','jal <ws63_native_task_heap_free>','jal <ws63_crypto_task_heap_claim>',
                'jal <ws63_aes_task_heap_claim>','jal <ws63_crypto_task_heap_finish>','jal <ws63_aes_task_heap_finish>',
                'jal <ws63_task_heap_prepare>','jal <ws63_task_heap_ok>','jal <ws63_task_heap_attach>',
                'jal <ws63_native_task_heap_quiescent>','jal <ws63_native_task_heap_get_stats>'):
            with self.subTest(before=before),self.assertRaises(ValueError):a.linked(asm.replace(before,'nop'),nm)

    def test_kernel_recursion_or_early_owner_end_or_weak_funcs_fail(self):
        asm,nm=fixture()
        for changed in (asm.replace('jal <LOS_MemFree>','jal <__wrap_LOS_MemFree>'),
            asm.replace('321008: 00000013 jal <LOS_MemFree>','321008: 00000013 jal <ws63_crypto_task_heap_finish>').replace(
                '32100c: 00000013 jal <ws63_crypto_task_heap_finish>','32100c: 00000013 jal <LOS_MemFree>')):
            with self.assertRaises(ValueError):a.linked(changed,nm)
        for bad in (nm+nm,nm.replace('T ws63_native_task_heap_free','W ws63_native_task_heap_free')):
            with self.assertRaises(ValueError):a.linked(asm,bad)

    def test_adjacent_data_or_sync_print_cannot_replace_evidence(self):
        asm,nm=fixture();asm=asm.replace('321500: 00000013 jal <ws63_task_heap_finish>','321500: 00000013 nop')
        asm+='321504 <data>:\n321504: 00000013 jal <ws63_task_heap_finish>\n'
        with self.assertRaises(ValueError):a.linked(asm,nm)
        asm,nm=fixture();asm=asm.replace('321e00: 00000013 ret','321e00: 00000013 jal <osal_printk>')
        with self.assertRaises(ValueError):a.linked(asm,nm)

    def test_typed_paired_task_heap_requires_parent_epoch(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1,crypto_worker_custody_version=1,
            crypto_task_custody_version=1,crypto_aes_quiet_version=2,crypto_aes_task_custody_version=1,
            crypto_message_custody_version=1,crypto_parent_epoch_version=1,crypto_task_heap_custody_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,crypto_task_heap_custody_version=v)})
        bad=dict(p);del bad['crypto_parent_epoch_version']
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})
        del p['crypto_task_heap_custody_version'];self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))


if __name__=='__main__':unittest.main()
