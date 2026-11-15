"""Synthetic worker snapshots/schema, never a hardware or KDF execution result."""
import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from hci_event_evidence import observe_worker,worker_audit_valid,WORKER_CHECKS,CHECKS,NODE_CHECKS,campaign
from test_security_hci_evidence import line
from test_crypto_worker_link import fixture
from audit_crypto_producers import linked_worker_ownership
from pcm_profile import campaign_profile
from test_hci_event_evidence import node_capture


def capture(**change):
    q=dict(version=1,generation=7,requested=4,allocated=4,create_failed=0,deleted=3,
        already_gone=1,freed=4,pending=0,faults=0,rejected=0,last_delete=0,last_free=0,
        serial=4,owner=6,scope='boot-worker-handle-not-engine-or-future-fence',irq=0)
    q.update(change)
    return line('SECURITY_CRYPTO_WORKER_RETIRED',**q)+line('PARENT_AUTH_RETIRED',
        generation=7,fault=-9,notification_error=0,scope='adapter-not-full-SM',irq=0)


class WorkerEvidence(unittest.TestCase):
    def test_nonempty_handle_custody_does_not_prove_generation_engine_or_recovery(self):
        q=observe_worker(capture());self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['parent']['fault'],-9);self.assertTrue(q['handle_retirement_exercised'])
        for name in ('per_worker_parent_identity_proved','controller_producer_fence_proved',
            'secure_recovery_proved','full_acceptance','delete_failure_exercised','free_failure_exercised'):
            self.assertFalse(q[name])

    def test_empty_or_only_failed_creation_is_not_nonempty_retirement(self):
        q=observe_worker(capture(requested=0,allocated=0,deleted=0,already_gone=0,freed=0,
            serial=0,owner=-1));self.assertTrue(q['retirement_snapshot_pass'],q)
        self.assertFalse(q['observation_pass']);self.assertEqual(q['status'],'NOT_EXERCISED')
        q=observe_worker(capture(requested=4,allocated=0,create_failed=4,deleted=0,
            already_gone=0,freed=0));self.assertTrue(q['retirement_snapshot_pass'],q)
        self.assertFalse(q['observation_pass'])

    def test_raw_last_result_matches_the_retirement_classes(self):
        self.assertTrue(observe_worker(capture(deleted=0,already_gone=4,last_delete=0x0200020a))['observation_pass'])
        self.assertTrue(observe_worker(capture(deleted=4,already_gone=0))['observation_pass'])
        self.assertTrue(observe_worker(capture(create_failed=1,requested=5,serial=5))['observation_pass'])
        for changes in (dict(deleted=0,already_gone=4,last_delete=0),dict(deleted=4,already_gone=0,last_delete=0x0200020a),
            dict(last_delete=0x02000212),dict(last_free=1)):
            self.assertFalse(observe_worker(capture(**changes))['observation_pass'],changes)

    def test_unbalanced_fault_wrong_generation_owner_or_scope_fails(self):
        for k,v in (('version',2),('generation',8),('requested',5),('allocated',5),('deleted',4),
            ('freed',3),('create_failed',1),('serial',5),('owner',-1),('owner',2**31),('irq',1),
            ('pending',1),('faults',1),('rejected',1),('requested',2**32),
            ('scope','full-controller-fence')):
            self.assertFalse(observe_worker(capture(**{k:v}))['observation_pass'],(k,v))

    def test_missing_duplicate_wrong_order_and_malformed_records_fail(self):
        raw=capture();a,b=raw.splitlines(keepends=True)
        for data in (b'',a,b,raw+a,raw+b,b+a):self.assertFalse(observe_worker(data)['observation_pass'])
        for data in (raw.replace(b'freed=4',b'freed=4 extra=1'),
            raw.replace(b'freed=4',b'freed=4 freed=4'),raw.replace(b'freed=4',b'freed=bad'),
            b'x'+raw):
            with self.assertRaises(ValueError):observe_worker(data)

    def test_compiled_gate_matches_producer_and_rejects_vacuous_or_truthy_fields(self):
        q=linked_worker_ownership(*fixture());self.assertTrue(worker_audit_valid(q))
        for value in ({},dict(q,version=True),dict(q,checks={}),dict(q,hardware_execution=True),
            dict(q,checks=dict.fromkeys(WORKER_CHECKS,1)),dict(q,checks=dict.fromkeys(WORKER_CHECKS+['unknown'],True))):
            self.assertFalse(worker_audit_valid(value))

    def test_typed_pair_requires_native_nodes_and_preserves_legacy_mode(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1,crypto_worker_custody_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for value in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,crypto_worker_custody_version=value)})
        old={k:v for k,v in p.items() if k!='crypto_worker_custody_version'}
        self.assertEqual(campaign_profile({'a':old,'b':dict(old)}),(10000,320,False))
        bad=dict(p,security_hci_node_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})

    def test_selection_is_explicit_boolean_before_reading_a_capture(self):
        for value in (0,1,None,'1'):
            with self.assertRaises(ValueError):campaign('/no/capture',value)

    def test_campaign_requires_real_build_contract_and_keeps_default_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);expected={}
            worker=capture().splitlines(keepends=True)[0]
            base=node_capture();index=base.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')
            raw=base[:index]+worker+base[index:]
            for i,sn in enumerate(('23121301','23121305'),1):
                b=p/sn;b.mkdir()
                e=dict(node=i,build=str(b),security_hci_owner_version=2,security_hci_event_version=1,
                    security_hci_node_version=1,crypto_worker_custody_version=1)
                expected[sn]=e
                (b/'manifest.json').write_text(json.dumps(dict(e,control_node=i)))
                (b/'hci-event-link-audit.json').write_text(json.dumps(dict(version=1,node_gate_version=1,
                    checks=dict.fromkeys(CHECKS,True))))
                (b/'hci-node-link-audit.json').write_text(json.dumps(dict(version=1,checks=dict.fromkeys(NODE_CHECKS,True))))
                (b/'crypto-worker-link-audit.json').write_text(json.dumps(linked_worker_ownership(*fixture())))
                (p/(sn+'.uart.bin')).write_bytes(raw)
            (p/'campaign.json').write_text(json.dumps(dict(expected_boards=expected)))
            with patch('hci_event_evidence.verify',return_value={'pass':True}),patch(
                'hci_event_evidence.campaign_boot_epoch',return_value=(raw,dict(has_failure_or_exception=False))):
                q=campaign(p,True);self.assertTrue(q['observation_pass'],q)
                self.assertEqual(q['crypto_worker_observation_version'],1)
                legacy=campaign(p);self.assertNotIn('crypto_worker_observation_version',legacy)
                self.assertTrue(all('crypto_worker' not in b for b in legacy['boards'].values()))
                b=p/'23121301';m=json.loads((b/'manifest.json').read_text())
                (b/'manifest.json').write_text(json.dumps(dict(m,crypto_worker_custody_version=0)))
                with self.assertRaises(ValueError):campaign(p,True)
                (b/'manifest.json').write_text(json.dumps(m))
                (b/'crypto-worker-link-audit.json').write_text(json.dumps(dict(version=1,checks={})))
                with self.assertRaises(ValueError):campaign(p,True)
                (b/'crypto-worker-link-audit.json').write_text(json.dumps(linked_worker_ownership(*fixture())))
                with patch('hci_event_evidence.campaign_boot_epoch',return_value=(raw,dict(has_failure_or_exception=True))):
                    failed=campaign(p,True);self.assertFalse(failed['observation_pass'])
                    self.assertTrue(all(not x['crypto_worker']['observation_pass'] for x in failed['boards'].values()))
                    self.assertTrue(all(x['crypto_worker']['status']=='FAIL_OR_MISSING' for x in failed['boards'].values()))
                del expected['23121301']['crypto_worker_custody_version']
                (p/'campaign.json').write_text(json.dumps(dict(expected_boards=expected)))
                with self.assertRaises(ValueError):campaign(p,True)


if __name__=='__main__':unittest.main()
