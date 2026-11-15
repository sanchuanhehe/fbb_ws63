"""Exact pinned AES queue/IRQ evidence fixtures, not crypto or RF execution."""
import unittest
import audit_crypto_producers as a
from pcm_profile import campaign_profile


def fixture():
    funcs={
        'ws63_native_aes_quiescent':(0x320000,['li a1,0x138758','li a1,0x1387d0','li a1,0x138848',
            'jal <osal_in_interrupt>','jal <osal_get_current_tid>','jal <osal_irq_lock>','jal <osal_irq_restore>']),
        'parent_auth_queues':(0x320100,['jal <ws63_native_aes_quiescent>']),
        'ble_isr':(0x320200,['li a1,0x180194','andi s2,a2,63','jalr a5']),
        'dts_osal_ble_isr':(0x14d3f0,['li a5,0x183790','jalr a5']),
        'dts_ble_intc_init':(0x320300,['li a1,0x14d3f0','jal <__wrap_osal_irq_request>']),
        'dts_ble_int_func_reg':(0x320400,['li a5,0x183790','sw a0,0(a5)']),
        'bt_init':(0x320500,['li a0,0x320200','jal <dts_ble_int_func_reg>']),
    }
    asm=[];nm=[]
    for n,(addr,rows) in funcs.items():
        nm.append(f'{addr:08x} {len(rows)*4:08x} T {n}');asm.append(f'{addr:x} <{n}>:')
        asm.extend(f' {addr+4*i:x}: 00000013 {r}' for i,r in enumerate(rows))
    nm+=['00182718 A g_aes_queue','00182724 A g_aes_state',
        '00180194 00000064 D g_ble_isr_process_tbl','001802e8 00000030 D g_encrypt_key_deriv_tab',
        '00138758 A encrypt_done_aes','001387d0 A encrypt_set_aes_task','00138848 A encrypt_start_aes',
        '00183790 00000014 B isr_reg_list']
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


class Link(unittest.TestCase):
    def test_platform_irq_storage_is_relocated_but_rom_callback_table_is_fixed(self):
        asm,nm=fixture();moved=asm.replace('0x183790','0x1837f8');names=nm.replace('00183790','001837f8')
        self.assertTrue(a.linked_aes_quiet(moved,names)['checks']['native_irq_indirect_entry'])
        for text,syms in [(moved,nm),(asm,names),(moved,names.replace('00000014 B isr_reg_list','00000018 B isr_reg_list'))]:
            with self.assertRaises(ValueError):a.linked_aes_quiet(text,syms)

    def test_positive_scope_is_a_snapshot_not_fence(self):
        r=a.linked_aes_quiet(*fixture());self.assertEqual(len(r['checks']),14)
        self.assertFalse(r['hardware_execution']);self.assertFalse(r['secure_recovery_proved'])

    def test_wrong_pinned_symbol_or_size_or_weak_gate_fails(self):
        asm,nm=fixture()
        for before,after in (('00182718','0018271c'),('00180194 00000064','00180194 00000068'),
                ('001802e8 00000030','001802e8 0000002c'),('00138758','0013875c'),
                ('T ws63_native_aes_quiescent','W ws63_native_aes_quiescent')):
            with self.subTest(before=before),self.assertRaises(ValueError):a.linked_aes_quiet(asm,nm.replace(before,after))
        with self.assertRaises(ValueError):a.linked_aes_quiet(asm,nm+nm)

    def test_source_gate_and_native_irq_chain_edges_required(self):
        asm,nm=fixture()
        for before in ('jal <ws63_native_aes_quiescent>','li a1,0x138758','jal <osal_irq_restore>',
                'jal <osal_in_interrupt>','li a1,0x14d3f0','jal <__wrap_osal_irq_request>',
                'li a1,0x180194','li a0,0x320200','sw a0,0(a5)','andi s2,a2,63'):
            with self.subTest(before=before),self.assertRaises(ValueError):a.linked_aes_quiet(asm.replace(before,'nop'),nm)

    def test_gate_must_not_call_engine_or_allocate(self):
        asm,nm=fixture()
        for call in ('jalr a5','jal <encrypt_start_aes>','jal <dts_malloc>','jal <osal_printk>'):
            with self.assertRaises(ValueError):a.linked_aes_quiet(asm.replace('li a1,0x138848',call),nm)

    def test_adjacent_data_cannot_supply_gate_or_native_isr_witness(self):
        asm,nm=fixture()
        wrong=asm.replace('320004: 00000013 li a1,0x1387d0','320004: 00000013 nop')
        wrong+='32001c <data>:\n 32001c: 00000013 li a1,0x1387d0\n'
        with self.assertRaises(ValueError):a.linked_aes_quiet(wrong,nm)

    def test_current_typed_pair_and_old_pair_are_distinct(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1,
            crypto_worker_custody_version=1,crypto_task_custody_version=1,crypto_aes_quiet_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,crypto_aes_quiet_version=v)})
        for key in ('crypto_task_custody_version','crypto_worker_custody_version'):
            b=dict(p,**{key:0})
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b)})
        old={k:v for k,v in p.items() if k!='crypto_aes_quiet_version'}
        self.assertEqual(campaign_profile({'a':old,'b':dict(old)}),(10000,320,False))


class Native(unittest.TestCase):
    def test_original_aes_registers_actual_irq_callback_and_clear_is_global(self):
        rows={
            'aes_init':[(0x1388ee,'push {ra},-16'),(0x1388f0,'l.li a5,0x182724'),(0x1388f6,'l.li a0,0x182718'),
                (0x1388fc,'sb zero,0(a5)'),(0x138900,'jal ra,0x13472a'),(0x138910,'l.li a1,0x138758'),
                (0x13891a,'li a0,13'),(0x13891e,'j 0x13417e')],
            'aes_clear':[(0x138922,'push {ra},-16'),(0x138924,'jal ra,0x14caf0'),(0x138928,'l.li a5,0x182724'),
                (0x13892e,'l.li a0,0x182718'),(0x138934,'sb zero,0(a5)'),(0x138938,'jal ra,0x13f5dc'),(0x13893e,'j 0x14caf8')],
            'isr_register':[(0x13417e,'l.li a5,0x180194'),(0x134184,'addshf a0,a5,a0,sll,2'),(0x134188,'sw a1,0(a0)')],
        }
        parts={k:'\n'.join(f' {addr:x}: 00000013 {r}' for addr,r in v) for k,v in rows.items()}
        self.assertTrue(all(a.aes_boundary_contract(parts).values()))
        for key,before,after in (('aes_init','li a0,13','li a0,12'),('aes_init','0x138758','0x13875c'),
                ('isr_register','sll,2','sll,3'),('aes_clear','0x13f5dc','0x136706')):
            wrong=dict(parts);wrong[key]=wrong[key].replace(before,after)
            with self.assertRaises(ValueError):a.aes_boundary_contract(wrong)


if __name__=='__main__':unittest.main()
