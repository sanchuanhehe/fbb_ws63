"""Synthetic counter/schema checks; not a hardware or kernel error result."""
import unittest
from audit_task_heap import CHECKS,linked,kernel_sites
from task_heap_evidence import observe,compiled_valid,SCOPE
from test_task_heap_link import fixture
from test_security_hci_evidence import line


def capture(**change):
    q=dict(version=1,generation=7,ram_calls=1,ram_freed=1,ram_failed=0,ram_blocked=0,ram_irq=0,ram_last=0,
        aes_calls=1,aes_freed=1,aes_failed=0,aes_blocked=0,aes_irq=1,aes_last=0,pending=0,faults=0,irq=0,scope=SCOPE)
    q.update(change)
    return line('SECURITY_CRYPTO_TASKS_RETIRED',generation=7,allocated=q['ram_freed'],freed=q['ram_freed'],pending=0,producing=0,faults=0,irq=0)+line(
        'SECURITY_AES_TASKS_RETIRED',generation=7,allocated=q['aes_freed'],freed=q['aes_freed'],pending=0,producing=0,faults=0,irq=0)+line(
        'SECURITY_CRYPTO_TASK_HEAP_RETIRED',**q)+line('PARENT_AUTH_RETIRED',generation=7,fault=-9,notification_error=0,scope='adapter-not-full-SM',irq=0)


class Snapshot(unittest.TestCase):
    def test_both_actual_kernel_receipts_and_outer_loans_not_future_fence(self):
        q=observe(capture());self.assertTrue(q['observation_pass'],q)
        for k in ('kernel_failure_hardware_proved','per_task_parent_identity_proved','controller_producer_fence_proved','secure_recovery_proved','full_acceptance'):
            self.assertFalse(q[k])

    def test_missing_one_kind_is_not_exercised(self):
        q=observe(capture(aes_calls=0,aes_freed=0,aes_irq=0));self.assertTrue(q['retirement_snapshot_pass']);self.assertEqual(q['status'],'NOT_EXERCISED')

    def test_failed_unbalanced_or_invalid_normal_receipts_fail(self):
        for k,v in [('ram_calls',2),('aes_calls',2),('ram_freed',2),('aes_freed',2),('ram_last',1),('aes_last',1),
                ('ram_failed',1),('aes_failed',1),('ram_blocked',1),('aes_blocked',1),('pending',1),('faults',1),
                ('ram_irq',2),('aes_irq',2),('irq',1),('generation',8),('version',2),('ram_calls',2**32),('scope','full-fence')]:
            self.assertFalse(observe(capture(**{k:v}))['observation_pass'],(k,v))
        self.assertFalse(observe(capture().replace(b'pending=0',b'pending=1',1))['observation_pass'])

    def test_missing_duplicate_and_malformed_rows_fail(self):
        raw=capture();a,b,c,d=raw.splitlines(keepends=True)
        for data in (b'',a+b+c,a+b+d,raw+c,raw+d,a+b+d+c):self.assertFalse(observe(data)['observation_pass'])
        for data in (raw.replace(b'ram_calls=1',b'ram_calls=bad'),raw.replace(b'ram_calls=1',b'ram_calls=1 ram_calls=1'),
                raw.replace(b'ram_calls=1',b'ram_calls=1 extra=1')):
            with self.assertRaises(ValueError):observe(data)

    def test_compiled_contract_requires_all_boolean_checks(self):
        q=linked(*fixture());self.assertTrue(compiled_valid(q))
        for bad in ({},dict(q,version=True),dict(q,checks={}),dict(q,checks=dict.fromkeys(CHECKS,1)),
                dict(q,checks=dict.fromkeys(CHECKS+['extra'],True)),dict(q,hardware_execution=True)):
            self.assertFalse(compiled_valid(bad))

    def test_kernel_tail_thunk_must_stay_in_function_and_move_only(self):
        body=[(0,'jal','ra,10 <ws63_native_task_heap_free+0x10>'),(4,'ret',''),
            (16,'mv','a1,s3'),(20,'mv','a0,s4'),(24,'j','32 <LOS_MemFree>')]
        self.assertIn(0,kernel_sites(body))
        for row in ((16,'jal','other <other>'),(16,'lw','a1,0(s3)'),(16,'bnez','a0,18 <source>')):
            bad=list(body);bad[2]=row;self.assertNotIn(0,kernel_sites(bad))
        self.assertNotIn(0,kernel_sites(body[:2]))




from task_heap_evidence import observe_host_mp,host_mp_declared,host_mp_compiled_valid,MP_FIELDS,MP_SCOPE
from test_audit_service_abi import custody_fixture
from audit_service_abi import host_mp_linked,HOST_MP_CUSTODY_CHECKS


def mp_capture(**changes):
    q=dict.fromkeys(MP_FIELDS,0)
    q.update(version=1,generation=9,init_calls=2,init_returns=2,free_calls=2,free_returns=2,allocated=2,
             retired=2,kernel_calls=2,kernel_freed=2,checks=5,serial=2,cache_state=2,owner=10,scope=MP_SCOPE)
    q.update(changes)
    return (b'[AUDIOCTRL] SECURITY_CRYPTO_TASK_HEAP_RETIRED version=1\n'+
        ('[AUDIOCTRL] SECURITY_HOST_MP_RETIRED '+' '.join(f'{k}={v}' for k,v in q.items())+'\n').encode()+
        b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=9 fault=0 notification_error=0 scope=adapter-not-full-SM irq=0\n')


class HostMpReceipts(unittest.TestCase):
    def test_cli_missing_evidence_returns_failure(self):
        import subprocess,sys,tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory(prefix='ws63-host-mp-cli-') as d:
            p=subprocess.run([sys.executable,str(Path(__file__).with_name('task_heap_evidence.py')),d],capture_output=True,text=True)
        self.assertEqual(p.returncode,1);self.assertFalse(json.loads(p.stdout)['observation_pass'])

    def test_actual_selected_kernel_and_native_return_closure(self):
        q=observe_host_mp(mp_capture());self.assertTrue(q['observation_pass']);self.assertTrue(q['actual_kernel_success_observed'])
        self.assertFalse(q['ROM_internal_callers_fenced']);self.assertFalse(q['per_calculation_parent_identity_proved']);self.assertFalse(q['full_acceptance'])

    def test_zero_is_not_exercised_and_not_a_kernel_receipt(self):
        q=observe_host_mp(mp_capture(init_calls=0,init_returns=0,free_calls=0,free_returns=0,allocated=0,retired=0,
            kernel_calls=0,kernel_freed=0,serial=0,owner=-1,cache_state=0))
        self.assertTrue(q['retirement_snapshot_pass']);self.assertFalse(q['observation_pass']);self.assertEqual(q['status'],'NOT_EXERCISED')

    def test_failed_unknown_or_unbalanced_rows_cannot_pass(self):
        for key,value in [('version',2),('generation',8),('init_calls',3),('init_returns',1),('free_calls',1),('free_returns',1),
            ('allocated',3),('retired',1),('kernel_calls',3),('kernel_freed',1),('kernel_failed',1),('last_kernel',7),
            ('pending',1),('phase',1),('faults',1),('serial',3),('checks',0),('busy',6),('prefix',12),('cache_state',1),
            ('cache_state',3),('owner',-1),('owner',128),('irq',1),('kernel_calls',2**32),('scope','full-fence')]:
            with self.subTest(key=key,value=value):self.assertFalse(observe_host_mp(mp_capture(**{key:value}))['observation_pass'])
        self.assertTrue(observe_host_mp(mp_capture(prefix=4))['observation_pass'])

    def test_missing_duplicate_order_and_ambiguous_fields_fail(self):
        a,b,c=mp_capture().splitlines(keepends=True)
        for raw in (b'',a+c,b+c,a+b,b+a+c,a+c+b,a+b+b+c):
            self.assertFalse(observe_host_mp(raw)['observation_pass'])
        for raw in (mp_capture().replace(b'allocated=2',b'allocated=bad'),mp_capture().replace(b'allocated=2',b'allocated=2 allocated=2'),
                    mp_capture().replace(b'allocated=2',b'allocated=2 extra=1')):
            with self.assertRaises(ValueError):observe_host_mp(raw)

    def test_paired_version_preserves_legacy_and_rejects_bool_or_mismatch(self):
        self.assertEqual(host_mp_declared({},{}),0);self.assertEqual(host_mp_declared({'crypto_host_mp_version':1},{'crypto_host_mp_version':1}),1)
        for v in (True,'1',2,-1):
            with self.assertRaises(ValueError):host_mp_declared({'crypto_host_mp_version':v},{'crypto_host_mp_version':v})
        with self.assertRaises(ValueError):host_mp_declared({'crypto_host_mp_version':1},{})

    def test_compiled_witness_must_be_exact_and_non_runtime(self):
        q=host_mp_linked(*custody_fixture());self.assertTrue(host_mp_compiled_valid(q))
        for bad in ({},dict(q,version=True),dict(q,checks={}),dict(q,checks=dict.fromkeys(HOST_MP_CUSTODY_CHECKS,1)),
                    dict(q,hardware_execution=True),dict(q,full_acceptance=True)):
            self.assertFalse(host_mp_compiled_valid(bad))


if __name__=='__main__':unittest.main()
