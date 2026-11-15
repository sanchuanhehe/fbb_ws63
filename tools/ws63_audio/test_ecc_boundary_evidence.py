"""Synthetic ECC witnesses/logs; never hardware, keys or an ECC known-answer test."""
import unittest
import audit_ecc_boundary as a
from ecc_boundary_evidence import observe,compiled_valid,FIELDS,SCOPE
from pcm_profile import campaign_profile


def fixture():
    rows={
        '__wrap_encrypt_init_ext':['jal <encrypt_init_ext>'],
        'ws63_native_ecc_submit':['jal <encrypt_set_ecc_task>'],
        'ws63_native_ecc_done':['jal <encrypt_done_ecc>'],
        'ws63_native_ecc_quiescent':['ret'],
        'ws63_native_ecc_lifecycle_ready':['ret'],
        'bt_init':['jal <__wrap_encrypt_init_ext>'],
        'encrypt_init_ext':['ret'],
        'encrypt_start_ecc':['jal <dts_malloc>'],
        'encrypt_execute_ecc':['jal <dts_ecdh_p256_gen_key>','jal <dts_ecdh_p256_dhkey>','jal <dts_free>','jal <fsm_send_msg>'],
        'parent_auth_queues':['jal <ws63_native_ecc_quiescent>'],
        'ws63_crypto_epoch_retire':['jal <ws63_native_ecc_quiescent>'],
        '__wrap_encrypt_init':['jal <ws63_native_ecc_lifecycle_ready>'],
        'aes_lifecycle':['jal <ws63_native_ecc_lifecycle_ready>'],
        'parent_auth_retired':['jal <ws63_native_ecc_boundary_get_stats>'],
        'ecc_snapshot':['ret'],
        'ecc_binding':[],
    }
    addresses={n:0x321000+i*0x100 for i,n in enumerate(rows)}
    rows['ecc_binding']=[f'li a5,0x{addresses[n]:x}' for n in (
        'ws63_native_ecc_submit','ws63_native_ecc_done','encrypt_start_ecc','encrypt_execute_ecc')]+['li a5,0x138942','li a5,0x138aec']
    asm=[];nm=[]
    for n,body in rows.items():
        lo=addresses[n];nm.append(f'{lo:08x} {4*len(body):08x} T {n}');asm.append(f'{lo:x} <{n}>:')
        asm.extend(f'{lo+4*i:x}: 00000013 {v}' for i,v in enumerate(body))
    nm+=['00182738 A g_ecc_queue','00182744 A g_ecc_state','00a48000 00000004 B g_current_ke_task_data',
        '00180318 00000030 D g_encrypt_key_exchange_tab']
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


def log(submissions=1):
    q={k:0 for k in FIELDS};q.update(version=1,generation=9,init_calls=1,binds=1,
        submissions=submissions,submit_returns=submissions,done_calls=submissions,done_returns=submissions,
        checks=3,quiet=2,busy=1,max_queued=1,bound=1,table_bound=1,owner=6)
    return ('[AUDIOCTRL] SECURITY_ECC_BOUNDARY_RETIRED '+' '.join(f'{k}={q[k]}' for k in FIELDS)+f' scope={SCOPE}\r\n'+
        '[AUDIOCTRL] PARENT_AUTH_RETIRED generation=9 fault=0 notification_error=0 scope=test irq=0\r\n').encode()


def originals():
    parts={}
    for key,(_,name) in a.ARCHIVE.items():
        parts[key]=f'Disassembly of section .text.{name}:\n00000000 <{name}>:\n0: 00000013 nop\n'
    def ins(k,at,op,arg):parts[k]+=f'{at:x}: 00000013 {op} {arg}\n'
    def call(k,at,target):
        ins(k,at,'auipc','ra,0x0');ins(k,at+4,'jalr','ra');parts[k]+=f'{at:x}: R_RISCV_CALL {target}\n'
    for at,name in ((0,'g_encrypt_key_exchange_tab'),(6,'encrypt_start_ecc'),(14,'encrypt_execute_ecc')):
        parts['init']+=f'{at:x}: R_RISCV_48_LLUI {name}\n'
    ins('init',12,'sw','a4,36(a5)');ins('init',20,'sw','a4,40(a5)')
    ins('start',0x28,'li','a0,129');call('start',0x2c,'dts_malloc');ins('start',0x3a,'sw','a0,0(s0)')
    call('start',0x72,'dts_trigger_crypto_engine');parts['start']+='34: R_RISCV_48_LLUI .LANCHOR0\n'
    parts['execute']+='14: R_RISCV_48_LLUI .LANCHOR0\n'
    for at,target in ((0x26,'dts_ecdh_p256_gen_key'),(0x5c,'dts_ecdh_p256_dhkey'),(0xa4,'dts_free'),(0xb2,'fsm_msg_alloc')):
        call('execute',at,target)
    ins('execute',0xae,'sw','zero,0(s1)');ins('execute',0xc8,'l.li','a2,0xb0050')
    rom={k:f'{lo:x}: 00000013 nop\n' for k,(lo,_) in a.ROM_RANGES.items()}
    def r(k,at,op,arg):rom[k]+=f'{at:x}: 00000013 {op} {arg}\n'
    for at,op,arg in ((0x138946,'li','a0,144'),(0x138950,'jal','ra,0x1366fc'),
            (0x13895a,'jal','ra,0x13f5c4'),(0x1389bc,'jal','ra,0x13474a'),(0x1389dc,'j','0x13f7d8'),
            (0x1389a4,'sb','a5,132(s0)'),(0x1389a8,'sw','s4,136(s0)'),(0x1389ac,'sw','s5,140(s0)')):
        r('submit',at,op,arg)
    for at,op,arg in ((0x138af8,'jal','ra,0x134790'),(0x138b16,'lw','a5,140(s0)'),
            (0x138b1a,'jalr','a5'),(0x138b34,'j','0x136706'),(0x138b0e,'li','a1,64'),(0x138b3c,'li','a1,32')):
        r('done',at,op,arg)
    r('clear',0x138bb0,'sb','zero,0(a5)');r('clear',0x138bb4,'jal','ra,0x13f5dc')
    for at,op,arg in ((0x138c6e,'bnei','a4,80,0x138c46'),(0x138c7a,'lw','s1,12(a5)'),
            (0x138c7c,'lw','a5,20(a5)'),(0x138c5a,'jalr','a5'),(0x138c5c,'jalr','s1')):
        r('process',at,op,arg)
    return parts,rom


class Witness(unittest.TestCase):
    def test_original_function_only_witnesses(self):
        parts,rom=originals();self.assertEqual(len(a.archive_contract(parts)),5);self.assertEqual(len(a.rom_contract(rom)),7)

    def test_original_sizes_callback_and_event_cannot_be_guessed(self):
        parts,rom=originals()
        for key,before,after in (('start','a0,129','a0,128'),('execute','dts_free','other_free'),
                ('init','a4,40(a5)','a4,44(a5)')):
            bad=dict(parts);bad[key]=bad[key].replace(before,after)
            with self.assertRaises(ValueError):a.archive_contract(bad)
        for key,before,after in (('submit','a0,144','a0,140'),('done','a5,140(s0)','a5,136(s0)'),
                ('done','ra,0x134790','ra,0x13471e'),('process','a4,80,0x138c46','a4,79,0x138c46')):
            bad=dict(rom);bad[key]=bad[key].replace(before,after)
            with self.assertRaises(ValueError):a.rom_contract(bad)

    def test_constant_data_outside_function_is_not_a_call(self):
        _,rom=originals();rom['clear']+='138bc0: 00000013 jal ra,0x136706\n'
        with self.assertRaises(ValueError):a.rom_contract(rom)

    def test_compiled_positive(self):
        q=a.linked(*fixture());self.assertEqual(len(q['checks']),12);self.assertTrue(compiled_valid(q))
        self.assertFalse(q['secure_recovery_proved'])

    def test_missing_calls_pointers_and_aliases_rejected(self):
        asm,nm=fixture()
        for before in ('jal <__wrap_encrypt_init_ext>','jal <encrypt_init_ext>','jal <encrypt_set_ecc_task>',
                'jal <encrypt_done_ecc>','jal <dts_ecdh_p256_dhkey>','jal <ws63_native_ecc_quiescent>',
                'jal <ws63_native_ecc_lifecycle_ready>','jal <ws63_native_ecc_boundary_get_stats>','li a5,0x138aec'):
            with self.subTest(before=before),self.assertRaises(ValueError):a.linked(asm.replace(before,'nop'),nm)
        for changed in (nm+nm,nm.replace('T ws63_native_ecc_submit','W ws63_native_ecc_submit'),
                nm.replace('00182738 A','00182728 A'),nm.replace('00000030 D','0000002c D')):
            with self.assertRaises(ValueError):a.linked(asm,changed)

    def test_adjacent_data_cannot_supply_call(self):
        asm,nm=fixture();asm=asm.replace('321000: 00000013 jal <encrypt_init_ext>','321000: 00000013 nop')
        asm+='321004 <data>:\n321004: 00000013 jal <encrypt_init_ext>\n'
        with self.assertRaises(ValueError):a.linked(asm,nm)

    def test_new_sync_print_or_heap_use_rejected(self):
        asm,nm=fixture()
        for name in ('osal_printk','fsm_msg_alloc','dts_malloc','LOS_MemFree'):
            with self.assertRaises(ValueError):a.linked(asm.replace('321e00: 00000013 ret',f'321e00: 00000013 jal <{name}>'),nm)

    def test_strict_compiled_result(self):
        q=a.linked(*fixture())
        for k,v in (('version',True),('full_acceptance',True),('secure_recovery_proved',True),('hardware_execution',True)):
            self.assertFalse(compiled_valid(dict(q,**{k:v})))
        for checks in ({},dict(q['checks'],extra=True),dict(q['checks'],parent_gate=1)):
            self.assertFalse(compiled_valid(dict(q,checks=checks)))

    def test_normal_loans_do_not_prove_kernel_or_algorithm(self):
        q=observe(log());self.assertTrue(q['observation_pass']);self.assertEqual(q['activity_scope'],'SUBMISSION_LOANS_OBSERVED')
        for k in ('actual_kernel_free_proved','algorithm_or_known_answer_proved','future_source_fence_proved','secure_recovery_proved','full_acceptance'):
            self.assertFalse(q[k])

    def test_zero_is_not_exercised(self):
        q=observe(log(0));self.assertTrue(q['observation_pass']);self.assertEqual(q['activity_scope'],'NOT_EXERCISED')

    def test_debts_binding_or_fault_fail(self):
        raw=log()
        for field,value in (('producing',1),('completing',1),('state',1),('scratch',1),('queue',1),
                ('faults',1),('context_errors',1),('irq',1),('bound',0),('table_bound',0),
                ('submit_returns',0),('done_returns',0),('owner',128)):
            before=next(t for t in raw.split() if t.startswith((field+'=').encode()))
            with self.subTest(field=field):self.assertFalse(observe(raw.replace(before,f'{field}={value}'.encode()))['observation_pass'])

    def test_missing_duplicate_unknown_fields_and_order_fail(self):
        raw=log();line=raw.splitlines(keepends=True)[0]
        for changed in (raw+line,raw.replace(b' checks=3',b''),raw.replace(b' checks=3',b' checks=3 extra=1'),
                raw.replace(b'generation=9 fault',b'generation=8 fault'),raw.splitlines(keepends=True)[1]+line):
            try:q=observe(changed)
            except ValueError:continue
            self.assertFalse(q['observation_pass'])

    def test_typed_pair_requires_heap_and_preserves_legacy(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1,crypto_worker_custody_version=1,
            crypto_task_custody_version=1,crypto_aes_quiet_version=2,crypto_aes_task_custody_version=1,
            crypto_message_custody_version=1,crypto_parent_epoch_version=1,crypto_task_heap_custody_version=1,
            crypto_ecc_boundary_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for value in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,crypto_ecc_boundary_version=value)})
        bad=dict(p);del bad['crypto_task_heap_custody_version']
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})
        del p['crypto_ecc_boundary_version'];self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))


if __name__=='__main__':unittest.main()
