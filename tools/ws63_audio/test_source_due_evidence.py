"""Source ordinal/defer diagnostic, synthetic logs; no device or RF results."""
import unittest
from relay_source_evidence import due_observation
from test_controller_clock_evidence import row
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from test_rx_controller_clock import candidate


def fixture():
    return (row('SOURCE_DUE_SCOPE',version=1,parent=7,checks=10,pre_origin=1,closed=1,not_due=2,due=6,unclassified=0,
        allowed=3,deferred=3,other=4,dirty_only=1,host_only=1,both=1,episodes=2,attempted=1,skipped=1,
        cancelled=1,active=0,invalid=0,saturated=0,scope='endpoint-lifetime',irq=0)+
        row('RELAY_SOURCE_SCOPE',version=1,parent=7,generation=1,produced=3,pending=0,deferred_host=7,running=0,saturated=0,irq=0)+
        row('SOURCE_TIMING',skip_events=1,records=1,irq=0)+
        row('CYCLE_TIME',version=2,index=0,parent=7,generation=1,request_us=990000,start_us=999000,end_us=2000000,period_us=10000,bytes=320,valid=1,frozen=1,irq=0)+
        row('SOURCE_SKIP',sample=0,index=3,missed=2,elapsed_us=30050,gap_us=30050,irq=0)+
        row('SOURCE_SKIP_ID',version=1,sample=0,parent=7,generation=1,period_us=10000,origin_us=1000000,observed_us=1030050,
            next=1,index=3,queries=2,first_us=1010200,last_us=1029000,first_reasons=8,last_reasons=0,
            first_host_due_us=0,last_host_due_us=1028000,irq=0))


class SourceDueEvidence(unittest.TestCase):
    def test_counter_and_skip_identity_without_causality_inflation(self):
        result=due_observation(fixture(),7,1)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['prefix'][0]['skipped_range'],[1,2])
        self.assertTrue(result['prefix'][0]['observed_defer'])
        self.assertFalse(result['full_acceptance'])

    def test_no_observed_defer_is_unknown(self):
        data=fixture().replace(b'queries=2',b'queries=0').replace(b'first_us=1010200 last_us=1029000',b'first_us=0 last_us=0').replace(
            b'first_reasons=8',b'first_reasons=0').replace(b'last_host_due_us=1028000',b'last_host_due_us=0')
        result=due_observation(data,7,1)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['prefix'][0]['cause'],'UNKNOWN_no_observed_defer')

    def test_invalid_clock_scope_generation_predicate_or_ledger_fails(self):
        data=fixture()
        for a,b in ((b'checks=10',b'checks=11'),(b'deferred_host=7',b'deferred_host=8'),(b'attempted=1',b'attempted=0'),
            (b'saturated=0',b'saturated=1'),(b'SOURCE_SKIP_ID ',b'MISSING '),(b'period_us=10000 origin',b'period_us=5000 origin'),
            (b'generation=1 period_us',b'generation=2 period_us'),(b'next=1',b'next=2'),(b'origin_us=1000000',b'origin_us=1000001'),
            (b'first_reasons=8',b'first_reasons=1'),(b'last_host_due_us=1028000',b'last_host_due_us=1030000'),
            (b'first_us=1010200',b'first_us=1009999'),(b'last_us=1029000',b'last_us=1031000'),
            (b'queries=2',b'queries=4'),(b'active=0',b'active=1'),(b'irq=0',b'irq=1')):
            with self.subTest(a=a):self.assertFalse(due_observation(data.replace(a,b),7,1)['observation_pass'])
        self.assertFalse(due_observation(data+data.splitlines()[-1]+b'\n',7,1)['observation_pass'])
        self.assertFalse(due_observation(data.replace(b'next=1',b'next=x'),7,1)['observation_pass'])
        self.assertFalse(due_observation(data.replace(b'skip_events=1 records=1',b'skip_events=9 records=1'),7,1)['observation_pass'])

    def test_legacy_and_paired_typed_policy(self):
        self.assertTrue(due_observation(b'',7)['observation_pass'])
        self.assertFalse(due_observation(fixture(),7)['observation_pass'])
        for v in (True,2,-1):
            with self.assertRaises(ValueError):due_observation(fixture(),7,v)
        a=dict(candidate(1),pcm_source_due_diag_version=1);b=dict(candidate(2),pcm_source_due_diag_version=1)
        self.assertEqual(periodic_body_profile(a)['source_due_diag_version'],1)
        self.assertNotIn('source_due_diag_version',periodic_body_profile(candidate()))
        periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(candidate(2),node=2)})
        for v in (True,2):
            with self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_source_due_diag_version=v))


if __name__=='__main__':unittest.main()
