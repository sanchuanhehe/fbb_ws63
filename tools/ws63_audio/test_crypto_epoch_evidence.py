"""Strict synthetic normal-KDF snapshots, not a hardware closure claim."""
import unittest
from crypto_epoch_evidence import observe,compiled_valid,SCOPE
from audit_crypto_epoch import CHECKS,linked
from test_crypto_epoch_link import fixture
from test_security_hci_evidence import line


def capture(**change):
    q=dict(version=1,generation=7,acb=3,phase=3,binds=1,closed=1,retired=1,admitted=1,
        unscoped=0,foreign=0,denied=0,callbacks=1,callback_blocked=0,faults=0,owner=15,irq=0,scope=SCOPE)
    q.update(change)
    return line('PARENT_MATERIAL_READY',generation=7,acb=3,algorithm=1,key_seen=1,iv_seen=1,sealed=1,irq=0)+line(
        'SECURITY_CRYPTO_EPOCH_RETIRED',**q)+line('PARENT_AUTH_RETIRED',generation=7,fault=-9,
        notification_error=0,scope='adapter-not-full-SM',irq=0)


class Snapshot(unittest.TestCase):
    def test_normal_scoped_lifetime_not_old_generation_recovery(self):
        q=observe(capture());self.assertTrue(q['observation_pass'],q)
        for k in ('close_rejection_hardware_proved','native_reuse_barrier_proved','controller_producer_fence_proved','secure_recovery_proved','full_acceptance'):
            self.assertFalse(q[k])

    def test_empty_or_only_admission_is_not_exercised_callback(self):
        for p in (dict(admitted=0,callbacks=0),dict(admitted=1,callbacks=0)):
            q=observe(capture(**p));self.assertTrue(q['retirement_snapshot_pass']);self.assertFalse(q['observation_pass'])
            self.assertEqual(q['status'],'NOT_EXERCISED')

    def test_unbound_foreign_denied_blocked_fault_or_bad_identity_fails_normal_observer(self):
        for k,v in [('version',2),('generation',8),('acb',4),('phase',1),('binds',2),('closed',0),('retired',0),
                ('unscoped',1),('foreign',1),('denied',1),('callbacks',2),('callback_blocked',1),('faults',1),
                ('owner',-1),('irq',1),('scope','full-native-fence'),('admitted',2**32)]:
            self.assertFalse(observe(capture(**{k:v}))['observation_pass'],(k,v))

    def test_missing_duplicate_or_malformed_rows_do_not_pass(self):
        raw=capture();a,b,c=raw.splitlines(keepends=True)
        for d in (b'',a+b,a+c,b+c,raw+b,raw+c,a+c+b):self.assertFalse(observe(d)['observation_pass'])
        for d in (raw.replace(b'admitted=1',b'admitted=no'),raw.replace(b'admitted=1',b'admitted=1 admitted=1'),
                raw.replace(b'admitted=1',b'admitted=1 extra=1')):
            with self.assertRaises(ValueError):observe(d)

    def test_compiled_contract_requires_all_boolean_checks(self):
        q=linked(*fixture());self.assertTrue(compiled_valid(q))
        for bad in ({},dict(q,version=True),dict(q,checks={}),dict(q,checks=dict.fromkeys(CHECKS,1)),
                dict(q,checks=dict.fromkeys(CHECKS+['extra'],True)),dict(q,hardware_execution=True)):
            self.assertFalse(compiled_valid(bad))


if __name__=='__main__':unittest.main()
