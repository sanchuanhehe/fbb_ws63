"""Exact-firing synthetic snapshots are never callback-duration evidence."""
import unittest
from unittest.mock import patch
from kernel_context_evidence import kernel_context_observation,literal_loads
from test_wake_budget_evidence import line
from test_service_timing_evidence import selected_build
from pcm_profile import campaign_profile


def fixture(empty=False):
    layout=dict(functions=[dict(name='OsSwtmrTask',address=0xa0cc62,size=150),
        dict(name='example_timer',address=0x240000,size=100)],
        sections=[dict(address=0x240000,size=200,flags='AX'),dict(address=0xa0cc62,size=150,flags='AX')],
        symbols={'g_swtmrCBArray':dict(address=0xa3699c,size=576)})
    text=line('R1_FAILURE_SCOPE',version=1,parent=7,generation=19,samples=0 if empty else 1,
        capacity=4,saturated=0,invalid=0,irq=0)
    if empty:return text.encode(),layout
    text+=line('R1_FAILURE_TIMER',slot=0,result=0,generation=19,token=10,active=1,armed=0,fault=0,
        due_us=99990,armed_us=90000,fire_generation=19,fire_token=10,fire_due_us=99990,fire_us=100000,irq=0)
    text+=line('R1_RELAY_TIMER',slot=0,generation=19,token=10,fire_token=10,fire_tid=1,fire_priority=0,
        fire_irq=1,notify_begin_us=100007,notify_return_us=100012,irq=0)
    text+=line('R1_KERNEL_CONTEXT',version=1,slot=0,generation=19,fire_token=10,flags=31,tid=1,priority=0,
        entry=0xa0cc62,state=0x14,head=7,tail=8,free=15,cb=0xa3699c+3*36,handler=0x240000,
        interval=8,expiry=200,in_process=1,timer_id=35,begin_us=100001,end_us=100005,irq=0)
    return text.encode(),layout


class KernelContext(unittest.TestCase):
    def setUp(self):
        # The legacy R1 evidence has its own full tests. Isolate that boundary
        # here; this fixture exercises the NEW exact-firing kernel records.
        mock=patch('kernel_context_evidence.r1_failure_observation',side_effect=lambda data,parent,stream:
            dict(observation_pass=parent==7 and stream==19))
        mock.start();self.addCleanup(mock.stop)

    def test_pinned_literal_loads_track_global_not_offset_alone(self):
        code=[(0,'lui','a4,0xa4f'),(4,'lw','s1,588(a4)'),(8,'lui','s1,0xa13'),(12,'addi','s1,s1,-940')]
        loads,constants=literal_loads(code)
        self.assertEqual(loads,{0xa4f24c});self.assertIn(0xa12c54,constants)
        code.insert(1,(2,'jal','ra,240000 <external>'))
        self.assertNotIn(0xa4f24c,literal_loads(code)[0])

    def test_bad_legacy_owner_cannot_be_hidden_by_valid_kernel_rows(self):
        raw,layout=fixture()
        with patch('kernel_context_evidence.r1_failure_observation',return_value=dict(observation_pass=False)):
            self.assertFalse(kernel_context_observation(raw,layout)['observation_pass'])

    def test_exact_firing_and_symbol_only(self):
        raw,layout=fixture();r=kernel_context_observation(raw,layout)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['handler_observed'])
        self.assertEqual(r['samples'][0]['capture_us'],4)
        self.assertEqual(r['samples'][0]['handler']['symbols'],[dict(name='example_timer',offset=0)])
        self.assertFalse(r['full_acceptance'])

    def test_empty_requires_real_scope_not_missing_capture(self):
        raw,layout=fixture(True);r=kernel_context_observation(raw,layout)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['handler_observed']);self.assertFalse(r['failure_exercised'])
        self.assertFalse(kernel_context_observation(b'',layout)['observation_pass'])
        raw,_=fixture();raw=b'\n'.join(v for v in raw.splitlines() if b'R1_KERNEL_CONTEXT ' not in v)+b'\n'
        self.assertFalse(kernel_context_observation(raw,layout)['observation_pass'])

    def test_r1_version_two_requires_explicit_paired_late_mode(self):
        raw,layout=fixture(True)
        modern=raw.replace(b'version=1 parent=',b'version=2 parent=')
        self.assertFalse(kernel_context_observation(modern,layout)['observation_pass'])
        self.assertTrue(kernel_context_observation(modern,layout,True)['observation_pass'])
        self.assertFalse(kernel_context_observation(raw,layout,True)['observation_pass'])
        self.assertFalse(kernel_context_observation(modern,layout,1)['observation_pass'])

    def test_no_neighboring_timer_or_wrong_pool_attribution(self):
        raw,layout=fixture()
        changes=[(b'flags=31',b'flags=30'),(b'fire_token=10 flags=',b'fire_token=11 flags='),
            (b'entry=10538082',b'entry=10538084'),(b'tid=1 priority=0',b'tid=2 priority=0'),
            (b'free=15',b'free=16'),(b'timer_id=35',b'timer_id=34'),
            (b'in_process=1',b'in_process=0'),(b'end_us=100005',b'end_us=100008'),
            (b'handler=2359296',b'handler=2359297'),(b'head=7',b'head=16')]
        for before,after in changes:
            self.assertIn(before,raw)
            self.assertFalse(kernel_context_observation(raw.replace(before,after,1),layout)['observation_pass'],before)
        row=next(v for v in raw.splitlines(keepends=True) if b'R1_KERNEL_CONTEXT ' in v)
        for bad in (raw+row,raw.replace(row,row.replace(b' irq=0',b' irq=0 irq=0'))):
            self.assertFalse(kernel_context_observation(bad,layout)['observation_pass'])

    def test_full_ring_and_unresolved_address_remain_raw(self):
        raw,layout=fixture();raw=raw.replace(b'free=15',b'free=0').replace(b'tail=8',b'tail=7')
        self.assertTrue(kernel_context_observation(raw,layout)['observation_pass'])
        raw=raw.replace(b'handler=2359296',b'handler=1048576')
        r=kernel_context_observation(raw,layout);self.assertTrue(r['observation_pass'])
        self.assertFalse(r['samples'][0]['handler']['executable_in_exact_elf'])
        self.assertEqual(r['samples'][0]['handler']['symbols'],[])

    def test_revision_typed_paired_with_existing_relay(self):
        from pcm_profile import service_timing_policy
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True,
            pcm_r1_failures_audit=True,pcm_relay_budget_audit=True,pcm_kernel_context_version=1)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for value in (0,2,True,'1'):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_kernel_context_version=value)})
        b['pcm_relay_budget_audit']=False
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':b})


class LateSinkJoin(unittest.TestCase):
    def test_exact_identity_target_and_valid_status_not_nearest_time(self):
        from kernel_context_evidence import late_sink_schedule_observation
        data=(line('R1_FAILURE_SCOPE',parent=7,generation=19,irq=0)+
            line('R1_FAILURE_SAMPLE',slot=0,parent=7,generation=19,epoch=2,ordinal=0,kind=2,group=65537,
                due_us=10000,deadline_us=12000,observed_us=12010,length=1440,status=0,irq=0)).encode()
        frame=dict(metadata=3,parent=7,generation=19,seq=1,target_us=10000,dispatch_us=12100,
            callback_us=12500,consumed=1,consume_enter_us=61050,due_us=61000)
        relay=dict(observation_pass=True,samples=[dict(slot=0,group=65537,phases={})])
        with patch('service_timing_evidence.receive_budget_observation',return_value=dict(observation_pass=True,records=[frame])):
            r=late_sink_schedule_observation(data,relay);self.assertTrue(r['observation_pass']);self.assertEqual(r['joined'],1)
            self.assertEqual(r['samples'][0]['actual_consume_tardiness_us'],50);self.assertFalse(r['full_acceptance'])
            for a,b in [(b'parent=7 generation=19 epoch=',b'parent=8 generation=19 epoch='),
                        (b'due_us=10000',b'due_us=9999'),(b'group=65537',b'group=65538')]:
                missing=late_sink_schedule_observation(data.replace(a,b),relay)
                self.assertTrue(missing['observation_pass']);self.assertEqual(missing['joined'],0)
            for a,b in [(b'status=0',b'status=2'),(b'kind=2',b'kind=3'),(b'observed_us=12010',b'observed_us=13000')]:
                self.assertFalse(late_sink_schedule_observation(data.replace(a,b),relay)['observation_pass'])
            self.assertFalse(late_sink_schedule_observation(data,dict(relay,observation_pass=False))['observation_pass'])
        with patch('service_timing_evidence.receive_budget_observation',return_value=dict(observation_pass=False)):
            self.assertFalse(late_sink_schedule_observation(data,relay)['observation_pass'])




def schedule_fixture(clipped=False,empty=False):
    layout=dict(functions=[dict(name='frw_task',address=0x240000,size=100),dict(name='audio',address=0x240100,size=100),
        dict(name='schedule_loop',address=0x240200,size=100),dict(name='OsIdleTask',address=0xa0c234,size=16)],
        sections=[dict(address=0x240000,size=0x400,flags='AX')],symbols={})
    text=line('SCHEDULE_SCOPE',version=1,result=0,end=0,installed=0,active=0,calls=30,seen=30,invalid=0,
        clock_errors=0,reentered=0,saturated=0,installations=1,removals=1,lost=0,snapshots=0 if empty else 1,
        omitted=0,begin_result=0,end_result=0,max_hook_us=10,max_capture_us=0 if empty else 50,capacity=16,irq=0)
    text+=line('R1_FAILURE_SCOPE',version=1,parent=7,generation=19,samples=0 if empty else 1,capacity=4,irq=0)
    text+=line('RELAY_SCOPE',host_tid=15,relay_tid=14,host_priority=11,relay_priority=25,irq=0)
    if empty:return text.encode(),layout
    text+=line('R1_FAILURE_SAMPLE',slot=0,parent=7,generation=19,epoch=1,ordinal=0,kind=2,group=99,
        due_us=10000,deadline_us=11999,observed_us=12010,length=0,status=2,irq=0)
    text+=line('R1_SCHEDULE',slot=0,result=0,handle=1,parent=7,generation=19,epoch=1,ordinal=0,irq=0)
    text+=line('SCHEDULE_FROZEN',handle=1,parent=7,generation=19,epoch=1,ordinal=0,installation=1,
        seen=20,count=16,active=1,due_us=10000,observed_us=12010,begin_us=14050 if clipped else 12050,
        end_us=14100 if clipped else 12100,irq=0)
    ids=[2,14,4,15];entry={2:0xa0c234,14:0x240100,4:0x240000,15:0x240200};priority={2:31,14:25,4:4,15:11}
    for index in range(16):
        old,new=ids[index%4],ids[(index+1)%4]
        text+=line('SCHEDULE_SWITCH',handle=1,index=index,sequence=index+5,observed_us=8700+index*200+(2000 if clipped else 0),
            old=old,new=new,old_priority=priority[old],new_priority=priority[new],old_entry=entry[old],new_entry=entry[new],flags=3,irq=0)
    return text.encode(),layout


class ScheduleEvidence(unittest.TestCase):
    def setUp(self):
        mock=patch('kernel_context_evidence.r1_failure_observation',side_effect=lambda data,parent,stream:
            dict(observation_pass=parent==7 and stream==19))
        mock.start();self.addCleanup(mock.stop)

    def test_complete_partition_is_not_cpu_or_response_proof(self):
        from kernel_context_evidence import schedule_observation
        raw,layout=schedule_fixture();r=schedule_observation(raw,layout)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['samples'][0]['window_covered'])
        self.assertEqual(sum(v['between_stamps_us'] for v in r['samples'][0]['intervals']),2010)
        self.assertFalse(r['physical_bound_verified']);self.assertFalse(r['full_acceptance'])

    def test_clipped_prefix_does_not_invent_coverage(self):
        from kernel_context_evidence import schedule_observation
        raw,layout=schedule_fixture(clipped=True);r=schedule_observation(raw,layout)
        self.assertTrue(r['observation_pass'],r);sample=r['samples'][0]
        self.assertFalse(sample['window_covered']);self.assertEqual(sample['unobserved_prefix_us'],700)
        self.assertEqual(sum(v['between_stamps_us'] for v in sample['intervals']),1310)

    def test_bad_epoch_hook_ownership_clock_or_chain_is_not_accepted(self):
        from kernel_context_evidence import schedule_observation
        raw,layout=schedule_fixture()
        changes=[(b'begin_result=0',b'begin_result=-4'),(b'installed=0',b'installed=1'),(b'removals=1',b'removals=0'),
            (b'calls=30',b'calls=31'),(b'lost=0',b'lost=1'),(b'max_capture_us=50',b'max_capture_us=49'),
            (b'epoch=1 ordinal=0 kind=',b'epoch=2 ordinal=0 kind='),(b'sequence=5',b'sequence=4'),
            (b'old=14 new=4',b'old=15 new=4'),(b'old_priority=31',b'old_priority=32'),
            (b'new=14',b'new=129'),(b'observed_us=8900',b'observed_us=8600'),
            (b'max_hook_us=10',b'max_hook_us=-1')]
        for before,after in changes:
            self.assertIn(before,raw)
            self.assertFalse(schedule_observation(raw.replace(before,after,1),layout)['observation_pass'],before)
        row=next(v for v in raw.splitlines(keepends=True) if b'SCHEDULE_SWITCH ' in v)
        for bad in (raw+row,raw.replace(row,b'',1),raw.replace(row,row.replace(b' irq=0',b' irq=1'))):
            self.assertFalse(schedule_observation(bad,layout)['observation_pass'])

    def test_no_failure_still_requires_installed_retired_observer(self):
        from kernel_context_evidence import schedule_observation
        raw,layout=schedule_fixture(empty=True);r=schedule_observation(raw,layout)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['failure_exercised'])
        self.assertFalse(schedule_observation(b'',layout)['observation_pass'])

    def test_schedule_builds_require_exact_paired_kernel_revision(self):
        from pcm_profile import service_timing_policy
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True,
            pcm_r1_failures_audit=True,pcm_relay_budget_audit=True,pcm_kernel_context_version=1,pcm_schedule_trace_version=1)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for value in [0,2,True,'1']:
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_schedule_trace_version=value)})
        b['pcm_kernel_context_version']=0
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':b})

if __name__=='__main__':unittest.main()
