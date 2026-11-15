"""Snapshot counterexamples, not native/RF/security execution."""
import unittest
from crypto_message_evidence import observe,compiled_valid,CHECKS,SCOPE
from test_security_hci_evidence import line
from test_crypto_messages_link import fixture
from audit_crypto_messages import linked


def capture(**change):
    q=dict(version=1,generation=7,enrolled=8,redispatched=1,handlers=9,exceptions=0,
        framework_free=7,freed=8,retained=1,free_failed=0,rejected=0,faults=0,pending=0,high=2,serial=8,
        dispatch_calls=30,dispatching=0,freeing=0,queue=0,selected=0,scans=12,scan_incomplete=0,last_free=0,
        owner=6,capacity=20,scope=SCOPE,irq=0)
    q.update(change)
    return line('SECURITY_CRYPTO_MESSAGES_RETIRED',**q)+line('PARENT_AUTH_RETIRED',generation=7,
        fault=-9,notification_error=0,scope='adapter-not-full-SM',irq=0)


class Snapshot(unittest.TestCase):
    def test_balanced_native_message_snapshot_is_not_future_fence(self):
        q=observe(capture());self.assertTrue(q['observation_pass'],q)
        for k in ('per_message_parent_identity_proved','controller_producer_fence_proved','secure_recovery_proved','full_acceptance'):
            self.assertFalse(q[k])

    def test_empty_is_not_exercised(self):
        q=observe(capture(enrolled=0,serial=0,freed=0,handlers=0,redispatched=0,framework_free=0,retained=0,high=0))
        self.assertTrue(q['retirement_snapshot_pass']);self.assertFalse(q['observation_pass']);self.assertEqual(q['status'],'NOT_EXERCISED')

    def test_all_custody_debts_errors_and_impossible_counters_rejected(self):
        for k,v in [('pending',1),('dispatching',1),('freeing',1),('free_failed',1),('rejected',1),('faults',1),
                ('last_free',1),('freed',7),('serial',9),('framework_free',9),('handlers',10),('exceptions',10),
                ('retained',10),('high',21),('queue',21),('selected',1),('owner',-1),('owner',2**31),
                ('dispatch_calls',0),('scans',0),('generation',8),('irq',1),('capacity',21),('version',2),
                ('scope','full-fence'),('enrolled',2**32)]:
            self.assertFalse(observe(capture(**{k:v}))['observation_pass'],(k,v))

    def test_only_latest_complete_scan_claimed_noncrypto_future_not_fenced(self):
        q=observe(capture(scan_incomplete=3,queue=3));self.assertTrue(q['observation_pass'])
        self.assertFalse(q['controller_producer_fence_proved'])

    def test_missing_duplicate_order_and_strict_rows(self):
        raw=capture();a,b=raw.splitlines(keepends=True)
        for d in (b'',a,b,raw+a,raw+b,b+a):self.assertFalse(observe(d)['observation_pass'])
        for d in (b'x'+raw,raw.replace(b'freed=8',b'freed=8 freed=8'),
                raw.replace(b'freed=8',b'freed=no'),raw.replace(b'freed=8',b'freed=8 extra=1')):
            with self.assertRaises(ValueError):observe(d)

    def test_compiled_contract_requires_all_boolean_witnesses(self):
        q=linked(*fixture());self.assertTrue(compiled_valid(q))
        for bad in ({},dict(q,version=True),dict(q,checks={}),dict(q,checks=dict.fromkeys(CHECKS,1)),
                dict(q,checks=dict.fromkeys(CHECKS+['invented'],True)),dict(q,hardware_execution=True)):
            self.assertFalse(compiled_valid(bad))


if __name__=='__main__':unittest.main()
