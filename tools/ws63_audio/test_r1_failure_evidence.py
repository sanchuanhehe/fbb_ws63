"""Synthetic failure scenes; host models/metadata never claim hardware pass."""
import unittest
from wake_budget_evidence import r1_failure_observation,linked_r1_failures
from test_wake_budget_evidence import line
from test_service_timing_evidence import selected_build
from pcm_profile import campaign_profile,service_timing_policy


def fixture(empty=False,extra=0):
    total=4+extra if extra else 3
    fields=dict(version=1,parent=7,generation=19,seen=0 if empty else total,
        admission_late=0 if empty else 1,dispatch_late=0 if empty else total-2,incomplete=0 if empty else 1,
        samples=0 if empty else min(4,total),omitted=max(0,total-4),saturated=0,invalid=0,epochs=2,epoch=1,native_epoch=1,epoch_seen=0 if empty else total,capacity=4,irq=0)
    text=line('R1_FAILURE_SCOPE',**fields)
    text+=line('RX_R1_SCOPE',generation=7,source_generation=19,epoch=1,late=fields['dispatch_late'],
        incomplete=fields['incomplete'],rejected_late=fields['admission_late'],irq=0)
    if empty:return text.encode()
    scenes=[(1,100100,100050,99990,100010),(2,112300,111000,110200,110025),(3,120100,0,119900,118050)]
    if extra:scenes.append((2,132300,131000,130200,130025))
    for i,(kind,observed,enter,begin,fire) in enumerate(scenes):
        due=100000+i*10000
        text+=line('R1_FAILURE_SAMPLE',slot=i,parent=7,generation=19,epoch=1,ordinal=i,kind=kind,
            group=100+i,due_us=due,deadline_us=due+2000,observed_us=observed,length=1440 if kind==1 else 0,status=2,irq=0)
        text+=line('R1_FAILURE_HOST',slot=i,result=0,captured_us=observed+200,post=11+i,running=int(enter>0),
            pending=1,dirty=0,enqueue_begin_us=begin,enqueue_end_us=begin+10,host_enter_us=enter,
            previous_post=10+i,previous_exit_us=begin-100,irq=0)
        text+=line('R1_FAILURE_TIMER',slot=i,result=0,generation=19,token=20+i,active=1,armed=0,fault=0,
            due_us=due if kind!=3 else 118000,armed_us=due-5000,fire_generation=19,fire_token=20+i,
            fire_due_us=due if kind!=3 else 118000,fire_us=fire,irq=0)
    return text.encode()


class R1Failures(unittest.TestCase):
    def test_exact_due_decomposition_and_unrelated_timer_unknown(self):
        r=r1_failure_observation(fixture(),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['failure_exercised'])
        self.assertFalse(r['no_recorded_timing_failure']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(r['physical_bound_verified'])
        a,b,c=r['samples'];self.assertEqual(a['timer_lateness_us'],10)
        self.assertEqual(a['fire_to_host_us'],40);self.assertIsNone(a['fire_to_enqueue_begin_us'])
        self.assertEqual((b['timer_lateness_us'],b['fire_to_enqueue_begin_us'],b['enqueue_begin_to_host_us'],b['host_to_failure_us']),(25,175,800,1300))
        self.assertEqual(sum((b['timer_lateness_us'],b['fire_to_enqueue_begin_us'],b['enqueue_begin_to_host_us'],b['host_to_failure_us'])),2300)
        self.assertEqual(b['snapshot_gap_us'],200);self.assertFalse(c['exact_due_firing_observed'])
        self.assertIsNone(c['timer_lateness_us']);self.assertIsNone(c['executing_post']);self.assertIsNone(c['host_to_failure_us'])

    def test_empty_trace_valid_but_no_failure_exercised(self):
        r=r1_failure_observation(fixture(True),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['failure_exercised'])
        self.assertTrue(r['no_recorded_timing_failure']);self.assertEqual(r['samples'],[])

    def test_failures_beyond_four_raw_rows_are_counted_and_omission_explicit(self):
        r=r1_failure_observation(fixture(extra=2),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['record']['seen'],6)
        self.assertEqual((len(r['samples']),r['record']['omitted']),(4,2))
        self.assertFalse(r['no_recorded_timing_failure'])

    def test_lost_radio_fence_does_not_relabel_old_assembler_statistics(self):
        raw=fixture().replace(b'native_epoch=1',b'native_epoch=2').replace(
            b'RX_R1_SCOPE generation=7 source_generation=19 epoch=1',b'RX_R1_SCOPE generation=7 source_generation=19 epoch=2')
        r=r1_failure_observation(raw,7,19);self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['record']['epoch'],1);self.assertEqual(r['record']['native_epoch'],2)
        self.assertTrue(all(s['epoch']==1 for s in r['samples']))
        recovered=fixture().replace(b'epochs=2 epoch=1 native_epoch=1 epoch_seen=3',
            b'epochs=3 epoch=3 native_epoch=3 epoch_seen=0').replace(
            b'RX_R1_SCOPE generation=7 source_generation=19 epoch=1 late=1 incomplete=1 rejected_late=1',
            b'RX_R1_SCOPE generation=7 source_generation=19 epoch=3 late=0 incomplete=0 rejected_late=0')
        r=r1_failure_observation(recovered,7,19);self.assertTrue(r['observation_pass'],r)
        self.assertTrue(all(s['epoch']==1 for s in r['samples']));self.assertEqual(r['record']['seen'],3)

    def test_preempted_enqueue_and_callback_already_running_at_irq(self):
        raw=fixture().replace(b'enqueue_end_us=110210',b'enqueue_end_us=0')
        raw=raw.replace(b'host_enter_us=111000',b'host_enter_us=110000')
        raw=raw.replace(b'enqueue_begin_us=110200',b'enqueue_begin_us=109800').replace(b'previous_exit_us=110100',b'previous_exit_us=109700')
        r=r1_failure_observation(raw,7,19);self.assertTrue(r['observation_pass'],r)
        x=r['samples'][1];self.assertFalse(x['enqueue_return_observed'])
        self.assertTrue(x['exact_due_firing_observed']);self.assertIsNone(x['fire_to_host_us'])
        self.assertIsNone(x['fire_to_enqueue_begin_us']);self.assertEqual(x['host_to_failure_us'],2300)

    def test_later_snapshot_cannot_assign_new_firing_to_old_failure(self):
        raw=fixture().replace(b'fire_us=110025',b'fire_us=112400')
        r=r1_failure_observation(raw,7,19);self.assertTrue(r['observation_pass'],r)
        self.assertFalse(r['samples'][1]['exact_due_firing_observed']);self.assertIsNone(r['samples'][1]['timer_lateness_us'])
        raw=fixture().replace(b'fire_generation=19',b'fire_generation=18')
        self.assertTrue(r1_failure_observation(raw,7,19)['observation_pass'])
        self.assertFalse(r1_failure_observation(raw,7,19)['samples'][0]['exact_due_firing_observed'])

    def test_missing_native_snapshot_is_visible_unknown(self):
        raw=fixture();first=next(l for l in raw.splitlines(keepends=True) if b' R1_FAILURE_TIMER slot=0 ' in l)
        tokens=first.decode().split();zero=' '.join(p if not '=' in p or p.startswith('slot=') else 'result=-12' if p.startswith('result=') else p.split('=')[0]+'=0' for p in tokens)+'\n'
        r=r1_failure_observation(raw.replace(first,zero.encode()),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertIsNone(r['samples'][0]['timer_lateness_us'])

    def test_corrupt_owner_epoch_deadline_status_snapshots_and_totals_rejected(self):
        raw=fixture()
        for old,new in ((b'parent=7',b'parent=8'),(b'seen=3 admission',b'seen=4 admission'),
            (b'epoch_seen=3',b'epoch_seen=2'),(b'omitted=0',b'omitted=1'),(b'saturated=0',b'saturated=1'),
            (b'ordinal=1',b'ordinal=0'),(b'status=2',b'status=0'),(b'deadline_us=112000',b'deadline_us=112001'),
            (b'captured_us=112500',b'captured_us=112200'),(b'host_enter_us=111000',b'host_enter_us=112400'),
            (b'previous_post=10',b'previous_post=11'),(b'fire_token=20',b'fire_token=30'),
            (b'enqueue_end_us=100000',b'enqueue_end_us=99900'),(b'result=0 captured_us',b'result=-12 captured_us')):
            self.assertIn(old,raw)
            self.assertFalse(r1_failure_observation(raw.replace(old,new,1),7,19)['observation_pass'],old)
        row=next(l for l in raw.splitlines(keepends=True) if b' R1_FAILURE_HOST slot=0 ' in l)
        for bad in (raw+row,raw.replace(row,b'')):
            self.assertFalse(r1_failure_observation(bad,7,19)['observation_pass'])

    def test_matching_typed_build_selection(self):
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_source_jobs_audit=True,pcm_r1_failures_audit=True,pcm_service_timing_policy=service_timing_policy(True))
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for bad in (dict(b,pcm_r1_failures_audit=1),dict(b,pcm_source_jobs_audit=False),dict(b,pcm_r1_failures_audit=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':bad})

    def test_link_edges_require_task_capture_and_frozen_report(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000  jal ra,800 <{s}>\n' for i,s in enumerate(calls))+'\n'
        assembly=fn('receive_failures',['ws63_native_work_snapshot','ws63_native_deadline_snapshot'])
        assembly+=fn('rx',['receive_failures'])+fn('work',['receive_failures'])
        assembly+=fn('ws63_native_work_snapshot',['trace_clock'])+fn('ws63_native_deadline_snapshot',[])
        assembly+=fn('r1_failure_report',['osal_printk'])+fn('service_timing_report',['r1_failure_report'])
        self.assertTrue(all(linked_r1_failures(assembly)['checks'].values()))
        for old,new in (('800 <ws63_native_work_snapshot>','800 <missing>'),
            ('800 <trace_clock>','800 <osal_printk>'),('800 <osal_printk>','800 <uapi_tcxo_get_us>')):
            with self.assertRaises(ValueError):linked_r1_failures(assembly.replace(old,new,1))


if __name__=='__main__':unittest.main()
