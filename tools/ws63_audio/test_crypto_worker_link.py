"""Explicit compiled-reader fixtures, never an OS/native-worker execution."""
import unittest
import audit_crypto_producers as audit


def fixture():
    functions={
        'dts_task_create':(0x320000,['jal <native_dts_task_create>']),
        'dts_task_destroy':(0x320100,['j <native_dts_task_destroy>','jal <osal_kthread_lock>',
            'jal <ws63_crypto_worker_identity>','jal <LOS_TaskDelete>','jal <LOS_MemFree>',
            'jal <osal_kthread_unlock>']),
        '__wrap_dts_task_create':(0x14cb30,['j <dts_task_create>']),
        '__wrap_dts_task_destroy':(0x14cb38,['j <dts_task_destroy>']),
        'ws63_crypto_worker_identity':(0x320200,['lw a0,20(a1)','lw a2,24(a1)',
            'lhu a3,4(a1)','lw a4,8(a1)']),
        'parent_auth_queues':(0x320300,['jal <ws63_native_crypto_worker_quiescent>']),
        'LOS_TaskDelete':(0x320400,['li a1,108','lhu a2,4(a1)','lw a3,8(a1)']),
        'LOS_CurTaskIDGet':(0x320500,['lw a0,20(a1)']),
        'OsTaskEntry':(0x320600,['lw a0,24(a1)']),
        'osal_kthread_lock':(0x320700,['j <LOS_TaskLock>']),
        'osal_kthread_unlock':(0x320800,['j <LOS_TaskUnlock>']),
        '__wrap_osal_kthread_lock':(0x14ced8,['j <osal_kthread_lock>']),
        '__wrap_osal_kthread_unlock':(0x14cee0,['j <osal_kthread_unlock>']),
        'native_dts_task_create':(0x320900,['jal <osal_kthread_create>']),
        'native_dts_task_destroy':(0x320a00,['li a1,0','j <osal_kthread_destroy>']),
        'osal_kthread_create':(0x320b00,['li a0,256','jal <LOS_TaskCreate>']),
    }
    asm=[];nm=[]
    for name,(addr,rows) in functions.items():
        nm.append(f'{addr:08x} {len(rows)*4:08x} T {name}');asm.append(f'{addr:x} <{name}>:')
        asm.extend(f' {addr+4*i:x}: 00000013 {row}' for i,row in enumerate(rows))
    nm+=['00a00000 00000004 B g_osTaskCBArray','00a00004 00000004 B g_taskMaxNum',
        '00a00008 00000004 B m_aucSysMem0','00a01000 00000c3c b g_taskCBArray',
        '0018259c A g_btc_crypto_task','001825a0 A g_btc_crypto_task_exist',
        '001825a1 A g_btc_crypto_task_need_delete']
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


class WorkerLink(unittest.TestCase):
    def test_explicit_fixture_is_static_only(self):
        report=audit.linked_worker_ownership(*fixture())
        self.assertEqual(len(report['checks']),17)
        self.assertFalse(report['hardware_execution']);self.assertFalse(report['secure_recovery_proved'])

    def test_old_void_delete_order_missing_gate_and_wrong_exclusion_rejected(self):
        asm,nm=fixture()
        variants=[asm.replace('32010c: 00000013 jal <LOS_TaskDelete>',
            '32010c: 00000013 jal <LOS_MemFree>').replace(
            '320110: 00000013 jal <LOS_MemFree>','320110: 00000013 jal <LOS_TaskDelete>'),
            asm.replace('<LOS_TaskDelete>','<osal_kthread_destroy>'),
            asm.replace('jal <ws63_native_crypto_worker_quiescent>','nop'),
            asm.replace('jal <osal_kthread_lock>','nop'),
            asm.replace('jal <osal_kthread_unlock>','nop')]
        for bad in variants:
            with self.assertRaises(ValueError):audit.linked_worker_ownership(bad,nm)

    def test_wrapped_scheduler_edges_require_exact_trampolines_and_kernel_targets(self):
        asm,nm=fixture();wrapped=asm.replace('jal <osal_kthread_lock>','jal <__wrap_osal_kthread_lock>').replace(
            'jal <osal_kthread_unlock>','jal <__wrap_osal_kthread_unlock>')
        self.assertTrue(audit.linked_worker_ownership(wrapped,nm)['checks']['scheduler_exclusion'])
        for text,names in ((wrapped,nm.replace('0014ced8','0014cedc')),
            (wrapped.replace('j <LOS_TaskUnlock>','j <wrong_unlock>'),nm),
            (wrapped.replace('j <osal_kthread_lock>','j <wrong_lock>'),nm)):
            with self.assertRaises(ValueError):audit.linked_worker_ownership(text,names)

    def test_kernel_layout_global_pin_and_backing_stride_rejected(self):
        asm,nm=fixture()
        for text,names in ((asm.replace('li a1,108','li a1,112'),nm),
            (asm.replace('lw a0,20(a1)','lw a0,16(a1)'),nm),
            (asm.replace('lw a2,24(a1)','lw a2,28(a1)'),nm),
            (asm.replace('li a0,256','li a0,128'),nm),
            (asm,nm.replace('00000c3c b g_taskCBArray','00000c40 b g_taskCBArray')),
            (asm,nm.replace('001825a1 A','001825a2 A')),
            (asm,nm.replace('00000004 B m_aucSysMem0','00000008 B m_aucSysMem0')),
            (asm,nm.replace('0014cb38','0014cb3c')),(asm,nm+nm)):
            with self.assertRaises(ValueError):audit.linked_worker_ownership(text,names)

    def test_weak_source_and_nonbounded_or_indirect_identity_rejected(self):
        asm,nm=fixture()
        for text,names in ((asm,nm.replace('T dts_task_create','W dts_task_create')),
            (asm.replace('lw a4,8(a1)','jal <LOS_TaskInfoGet>'),nm),
            (asm.replace('lw a4,8(a1)','jalr a5'),nm)):
            with self.assertRaises(ValueError):audit.linked_worker_ownership(text,names)

    def test_adjacent_data_cannot_supply_source_free(self):
        asm,nm=fixture();asm=asm.replace('320110: 00000013 jal <LOS_MemFree>',
            '320110: 00000013 nop')
        asm+='320118 <data>:\n 320118: 00000013 jal <LOS_MemFree>\n'
        with self.assertRaises(ValueError):audit.linked_worker_ownership(asm,nm)

    def test_native_alias_requires_real_function_size(self):
        asm,nm=fixture()
        with self.assertRaises(ValueError):audit.linked_worker_ownership(
            asm,nm.replace('00320900 00000004 T native_dts_task_create',
            '00320900 T native_dts_task_create'))


if __name__=='__main__':unittest.main()
