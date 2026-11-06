"""Local phase/ring joins; neither selected intervals nor timeout prove CPU/wake."""
import unittest
from test_relay_budget_evidence import fixture as relay_fixture
from test_kernel_context_evidence import schedule_fixture
from test_wake_budget_evidence import line
from kernel_context_evidence import relay_schedule_observation,schedule_observation


def fixture(clipped=False,empty=False):
    raw=relay_fixture(empty)
    _,layout=schedule_fixture()
    raw+=line('SCHEDULE_SCOPE',version=1,result=0,end=0,installed=0,active=0,calls=100,seen=100,
        invalid=0,clock_errors=0,reentered=0,saturated=0,installations=1,removals=1,lost=0,
        snapshots=0 if empty else 3,omitted=0,begin_result=0,end_result=0,max_hook_us=10,
        max_capture_us=0 if empty else 10,capacity=16,irq=0).encode()
    if empty:return raw,layout
    ids=[15,2,14,4];entry={2:0xa0c234,14:0x240100,4:0x240000,15:0x240200};pri={2:31,14:25,4:4,15:11}
    for i,(due,observed) in enumerate(((100000,100100),(110000,112300),(120000,120100))):
        raw+=line('R1_SCHEDULE',slot=i,result=0,handle=i+1,parent=7,generation=19,epoch=1,ordinal=i,irq=0).encode()
        raw+=line('SCHEDULE_FROZEN',handle=i+1,parent=7,generation=19,epoch=1,ordinal=i,installation=1,
            seen=20*(i+1),count=16,active=1,due_us=due,observed_us=observed,
            begin_us=observed+50,end_us=observed+60,irq=0).encode()
        for j in range(16):
            old,new=ids[j%4],ids[(j+1)%4];at=due-1000+j*(100 if i==1 else 70)
            if i==1 and clipped:at+=1100
            raw+=line('SCHEDULE_SWITCH',handle=i+1,index=j,sequence=20*(i+1)-15+j,observed_us=at,
                old=old,new=new,old_priority=pri[old],new_priority=pri[new],old_entry=entry[old],
                new_entry=entry[new],flags=3,irq=0).encode()
    return raw,layout


class RelaySchedule(unittest.TestCase):
    def analyze(self,raw,layout):
        s=schedule_observation(raw,layout)
        return relay_schedule_observation(raw,layout,s)

    def test_exact_local_bracket_partition_has_no_wake_or_cpu_proof(self):
        raw,layout=fixture();r=self.analyze(raw,layout);self.assertTrue(r['observation_pass'],r)
        s=r['samples'][1];p=s['phases'];self.assertTrue(s['exact_due_firing'])
        self.assertEqual(p['fire_to_enqueue']['elapsed_us'],175)
        self.assertEqual(p['fire_to_enqueue']['covered_us'],175)
        self.assertEqual(p['notify_return_to_wait_sample']['elapsed_us'],155)
        self.assertEqual(p['wait_sample_to_enqueue']['elapsed_us'],10)
        self.assertEqual(p['enqueue_to_host']['elapsed_us'],800)
        self.assertTrue(all(v['association']=='FULL' for v in p.values()))
        self.assertFalse(s['wake_causality_proven']);self.assertFalse(s['pure_cpu'])
        self.assertTrue(s['overlapping_windows_not_additive']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(r['physical_bound_verified'])

    def test_already_enqueued_and_different_due_stay_unknown(self):
        raw,layout=fixture();r=self.analyze(raw,layout);self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['samples'][0]['phases']['fire_to_enqueue']['association'],'UNKNOWN')
        self.assertFalse(r['samples'][2]['exact_due_firing'])
        self.assertEqual(r['samples'][2]['phases']['target_to_fire']['association'],'UNKNOWN')
        self.assertEqual(r['samples'][2]['phases']['host_to_failure']['association'],'UNKNOWN')

    def test_clipped_ring_reports_missing_prefix_not_zero_delay(self):
        raw,layout=fixture(clipped=True);r=self.analyze(raw,layout);self.assertTrue(r['observation_pass'],r)
        p=r['samples'][1]['phases']['fire_to_enqueue'];self.assertEqual(p['association'],'PARTIAL')
        self.assertEqual(p['elapsed_us'],175);self.assertEqual(p['unobserved_us'],75);self.assertEqual(p['covered_us'],100)

    def test_timeout_does_not_claim_notification_lost(self):
        raw,layout=fixture();row=next(l for l in raw.splitlines(True) if b'R1_RELAY_HOST slot=1 ' in l)
        raw=raw.replace(row,row.replace(b'wait_result=0',b'wait_result=-8'))
        r=self.analyze(raw,layout);self.assertTrue(r['observation_pass'],r)
        s=r['samples'][1];self.assertEqual(s['wait_result'],-8);self.assertFalse(s['wake_causality_proven'])
        self.assertEqual(s['phases']['notify_return_to_wait_sample']['elapsed_us'],155)

    def test_wrong_post_owner_or_unverified_ring_fails(self):
        raw,layout=fixture()
        for before,after in ((b'R1_RELAY_HOST slot=1 post=12',b'R1_RELAY_HOST slot=1 post=11'),
            (b'R1_SCHEDULE slot=1 result=0 handle=2 parent=7',b'R1_SCHEDULE slot=1 result=0 handle=2 parent=8'),
            (b'SCHEDULE_SWITCH handle=2 index=0 sequence=25',b'SCHEDULE_SWITCH handle=2 index=0 sequence=24')):
            with self.subTest(before=before):self.assertFalse(self.analyze(raw.replace(before,after),layout)['observation_pass'])
        s=schedule_observation(raw,layout);s['observation_pass']=False
        self.assertFalse(relay_schedule_observation(raw,layout,s)['observation_pass'])

    def test_no_failures_is_not_exercised(self):
        raw,layout=fixture(empty=True);r=self.analyze(raw,layout)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['failure_exercised']);self.assertEqual(r['samples'],[])
