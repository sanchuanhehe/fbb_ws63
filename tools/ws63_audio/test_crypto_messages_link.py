"""Synthetic compiled/ROM counterexamples; no Controller or kernel execution."""
import unittest
import audit_crypto_messages as a
from pcm_profile import campaign_profile


def fixture():
    rows={
        '__wrap_fsm_common_msg_process':['jal <dts_disable_int>','jal <list_head>',
            'jal <crypto_message_enroll>','jal <list_pop>','jal <dts_enable_int>'],
        'crypto_message_enroll':['li a0,0x39ffff'],
        'crypto_message_dispatch':['jal <fsm_find_tbl_by_id>','jalr a5','jal <dts_free>'],
        '__wrap_LOS_MemFree':['jal <LOS_MemFree>','jal <crypto_message_retired>'],
        'crypto_message_retired':['ret'],
        'LOS_MemFree':['ret'],
        'ws63_native_crypto_messages_quiescent':['jal <list_head>','jal <list_tail>','jal <list_size>'],
        'bt_thread_handle':['jal <__wrap_fsm_common_msg_process>'],
        'osal_kfree':['lui a5,0xa48','mv a1,a0','lw a0,1440(a5)','jal <__wrap_LOS_MemFree>'],
        'parent_auth_queues':['jal <ws63_native_crypto_messages_quiescent>'],
    }
    asm=[];nm=[]
    for i,(n,body) in enumerate(rows.items()):
        addr=0x321000+0x100*i;nm.append(f'{addr:08x} {4*len(body):08x} T {n}')
        asm.append(f'{addr:x} <{n}>:');asm.extend(f' {addr+4*k:x}: 00000013 {v}' for k,v in enumerate(body))
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n00a485a0 00000004 B m_aucSysMem0\n'


def rom_fixture():
    # Minimal disassembly transcription; fixture words are placeholders.
    bodies={
        'dispatch':[(0x13f512,'l.li','s0,0x1827e4'),(0x13f518,'jal','ra,0x14caf0'),
            (0x13f51c,'addi','s2,s0,12'),(0x13f522,'jal','ra,0x134790'),(0x13f528,'jal','ra,0x14caf8'),
            (0x13f532,'lw','a0,12(s1)'),(0x13f534,'jal','ra,0x13f4ae'),(0x13f538,'lw','a5,24(s0)'),
            (0x13f53c,'jalr','a5'),(0x13f53e,'j','0x13f554'),(0x13f540,'lw','a5,12(a0)'),
            (0x13f542,'beqz','a5,0x13f55a'),(0x13f544,'lw','a0,16(a0)'),(0x13f548,'jalr','a5'),
            (0x13f54a,'beqz','a0,0x13f55a'),(0x13f54c,'bltz','a0,0x13f538'),
            (0x13f550,'bgei','a0,3,0x13f538'),(0x13f554,'jal','ra,0x14caf0'),
            (0x13f558,'j','0x13f520'),(0x13f55c,'jal','ra,0x136706')],
        'allocate':[(0x1365fc,'lw','a4,588(s4)'),(0x136600,'lui','s2,0x1'),
            (0x136604,'and','s2,a4,s2'),(0x13660e,'li','s2,12'),(0x136612,'add','a0,s2,s0'),(0x136616,'jal','ra,0x14ced0')],
        'free':[(0x136692,'lw','a5,588(a5)'),(0x136698,'slli','a4,a5,0x13'),
            (0x13669c,'bltz','a4,0x1366a6'),(0x1366a2,'j','0x14cec8'),(0x1366a8,'addi','s0,s0,-12'),
            (0x1366da,'mv','a0,s0'),(0x1366dc,'jal','ra,0x14cec8')],
        'free_entry':[(0x13670c,'j','0x13668c')],
        'basic':[(0x13f7fa,'li','a0,20'),(0x13f800,'jal','ra,0x1366fc'),
            (0x13f806,'addi','a3,a0,20'),(0x13f812,'j','0x13f7d8')],
    }
    out={}
    for key,(lo,hi) in a.ROM_FUNCTIONS.items():
        rows=[(lo,'nop','')]+bodies.get(key,[])
        out[key]='\n'.join(f'{addr:x}: 00000013 {op} {args}' for addr,op,args in rows)+'\n'
    return out


class Linked(unittest.TestCase):
    def test_actual_free_and_native_dispatch_edges(self):
        v=a.linked(*fixture());self.assertEqual(len(v['checks']),14)
        self.assertFalse(v['hardware_execution']);self.assertFalse(v['secure_recovery_proved'])

    def test_missing_edges_wrong_service_weak_or_duplicate_symbol(self):
        asm,nm=fixture()
        for x in ('jal <__wrap_fsm_common_msg_process>','jal <LOS_MemFree>','jal <crypto_message_retired>',
                'jal <crypto_message_enroll>','jal <dts_free>','jal <fsm_find_tbl_by_id>',
                'jal <__wrap_LOS_MemFree>','jal <ws63_native_crypto_messages_quiescent>',
                'jal <list_tail>','li a0,0x39ffff','jalr a5'):
            with self.subTest(x=x),self.assertRaises(ValueError):a.linked(asm.replace(x,'nop'),nm)
        for bad in (nm.replace('T __wrap_LOS_MemFree','W __wrap_LOS_MemFree'),nm+nm):
            with self.assertRaises(ValueError):a.linked(asm,bad)
        for before,after in [('mv a1,a0','mv a1,a2'),('lw a0,1440(a5)','lw a0,1444(a5)')]:
            with self.assertRaises(ValueError):a.linked(asm.replace(before,after),nm)

    def test_pop_before_registration_and_retire_before_actual_free_rejected(self):
        asm,nm=fixture()
        for first,second in [('jal <crypto_message_enroll>','jal <list_pop>'),
                ('jal <LOS_MemFree>','jal <crypto_message_retired>')]:
            changed=asm.replace(first,'TEMP').replace(second,first).replace('TEMP',second)
            with self.assertRaises(ValueError):a.linked(changed,nm)

    def test_adjacent_data_or_print_cannot_replace_proof(self):
        asm,nm=fixture();asm=asm.replace('321300: 00000013 jal <LOS_MemFree>','321300: 00000013 nop')
        asm+='321308 <data>:\n321308: 00000013 jal <LOS_MemFree>\n'
        with self.assertRaises(ValueError):a.linked(asm,nm)
        asm,nm=fixture();asm=asm.replace('li a0,0x39ffff','jal <osal_printk>\n321104: 00000013 li a0,0x39ffff')
        nm=nm.replace('00000004 T crypto_message_enroll','00000008 T crypto_message_enroll')
        with self.assertRaises(ValueError):a.linked(asm,nm)

    def test_wrapped_native_irq_requires_actual_fixed_trampolines(self):
        asm,nm=fixture()
        for name,addr in [('dts_disable_int',0x14caf0),('dts_enable_int',0x14caf8)]:
            asm=asm.replace('jal <'+name+'>','jal <__wrap_'+name+'>')
            asm+=f'{addr:x}: 00000013 j <{name}>\n';nm+=f'{addr:08x} T __wrap_{name}\n'
        self.assertTrue(a.linked(asm,nm)['checks']['retains_native_irq_and_fifo'])
        for changed in (asm.replace('j <dts_disable_int>','nop'),asm.replace('14caf0:','14caf4:')):
            with self.assertRaises(ValueError):a.linked(changed,nm)


class Rom(unittest.TestCase):
    def test_pinned_semantics(self):self.assertEqual(len(a.rom_contract(rom_fixture())),13)

    def test_header_mode_prefix_results_and_backend_counterexamples(self):
        original=rom_fixture()
        for key,before,after in [('dispatch','s2,s0,12','s2,s0,16'),
                ('dispatch','a0,16(a0)','a0,20(a0)'),('dispatch','a0,3,0x13f538','a0,2,0x13f538'),
                ('dispatch','a5,24(s0)','a5,28(s0)'),('allocate','s2,12','s2,8'),
                ('free','a4,a5,0x13','a4,a5,0x12'),('free','s0,s0,-12','s0,s0,-8'),
                ('free','j 0x14cec8','j 0x14ced0'),('basic','a0,20','a0,16')]:
            p=dict(original);self.assertIn(before,p[key]);p[key]=p[key].replace(before,after)
            with self.subTest(key=key,before=before),self.assertRaises(ValueError):a.rom_contract(p)

    def test_truncation_duplicate_or_adjacent_function_rejected(self):
        for change in ('duplicate','adjacent','truncated'):
            p=rom_fixture();p['dispatch']+=('13f510: 00000013 nop\n' if change=='duplicate' else
                '13f562: 00000013 jal 0x136706\n' if change=='adjacent' else '')
            if change=='truncated':p['dispatch']='\n'.join(p['dispatch'].splitlines()[1:])
            with self.assertRaises(ValueError):a.rom_contract(p)


class Profile(unittest.TestCase):
    def test_typed_paired_message_custody_requires_aes_task(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1,crypto_worker_custody_version=1,
            crypto_task_custody_version=1,crypto_aes_quiet_version=2,crypto_aes_task_custody_version=1,
            crypto_message_custody_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,crypto_message_custody_version=v)})
        legacy={k:v for k,v in p.items() if k!='crypto_message_custody_version'}
        self.assertEqual(campaign_profile({'a':legacy,'b':dict(legacy)}),(10000,320,False))
        for k in ('crypto_aes_task_custody_version','crypto_aes_quiet_version'):
            bad=dict(p);bad.pop(k)
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})


if __name__=='__main__':unittest.main()
