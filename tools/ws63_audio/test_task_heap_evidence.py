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


if __name__=='__main__':unittest.main()
