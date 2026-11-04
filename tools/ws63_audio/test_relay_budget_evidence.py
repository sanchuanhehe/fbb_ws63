"""Exact diagnostic handoff partitions; missing causality remains unknown."""
import unittest
from relay_budget_evidence import relay_budget_observation,linked_relay_budget,_irq_clock_sites
from test_r1_failure_evidence import fixture as failures
from test_wake_budget_evidence import line
from test_service_timing_evidence import selected_build
from pcm_profile import campaign_profile,service_timing_policy


def fixture(empty=False):
    raw=failures(empty)
    raw+=line('RELAY_SCOPE',result=0,version=1,relay_tid=14,host_tid=15,relay_initial_priority=25,
        host_initial_priority=11,relay_priority=25,host_priority=11,waits=100,clock_errors=0,saturated=0,irq=0).encode()
    if empty:return raw
    for i,(begin,fire) in enumerate(((99990,100010),(110200,110025),(119900,118050))):
        raw+=line('R1_RELAY_HOST',slot=i,post=11+i,relay_tid=14,relay_priority=25,host_priority=11,
            wait_sequence=i+1,wait_begin_us=begin-5000,wait_return_us=begin-10,wait_result=0,irq=0).encode()
        raw+=line('R1_RELAY_TIMER',slot=i,generation=19,token=20+i,fire_token=20+i,
            fire_tid=15,fire_priority=11,fire_irq=1,notify_begin_us=fire+5,notify_return_us=fire+10,irq=0).encode()
    return raw


class RelayBudget(unittest.TestCase):
    def test_clock_trampoline_is_only_one_tail_with_three_ra_callers(self):
        code=[(0x100,'jal','ra,120 <expired+0x20>'),(0x104,'jal','ra,120 <expired+0x20>'),
            (0x108,'jal','ra,120 <expired+0x20>'),(0x110,'j','100 <expired>'),(0x120,'j16','800 <uapi_tcxo_get_us>')]
        self.assertEqual(_irq_clock_sites(code)[0],[0x100,0x104,0x108])
        for bad in (code[:2]+code[3:],code[:-2]+[(0x110,'nop','')]+code[-1:],code[:-1]+[(0x120,'jal','ra,800 <uapi_tcxo_get_us>')]):
            self.assertNotEqual(_irq_clock_sites(bad)[0],[0x100,0x104,0x108])

    def test_only_exact_due_and_ordered_wait_is_partitioned(self):
        r=relay_budget_observation(fixture(),7,19);self.assertTrue(r['observation_pass'],r)
        a,b,c=r['samples'];self.assertFalse(a['ordered_partition']);self.assertFalse(c['ordered_partition'])
        self.assertTrue(b['ordered_partition']);self.assertTrue(b['interrupted_host'])
        self.assertEqual(b['intervals_us'],dict(timer_lateness=25,fire_to_notify=5,notify_span=5,
            notify_return_to_wait_return=155,wait_return_to_enqueue=10,enqueue_to_host=800,host_to_failure=1300))
        self.assertEqual(sum(b['intervals_us'].values()),2300)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])

    def test_empty_is_unexercised_not_failure_coverage(self):
        r=relay_budget_observation(fixture(True),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['failure_exercised']);self.assertEqual(r['samples'],[])

    def test_timeout_or_old_wake_does_not_prove_timer_caused_wake(self):
        for before,after in ((b'wait_result=0',b'wait_result=-8'),(b'wait_return_us=110190',b'wait_return_us=110010')):
            r=relay_budget_observation(fixture().replace(before,after),7,19)
            self.assertTrue(r['observation_pass'],r);self.assertFalse(r['samples'][1]['ordered_partition'])

    def test_unknown_priority_is_preserved(self):
        r=relay_budget_observation(fixture().replace(b'host_priority=11',b'host_priority=65535'),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertIsNone(r['samples'][1]['host_priority'])

    def test_corrupt_or_missing_rows_fail_closed(self):
        raw=fixture()
        for before,after in ((b'waits=100',b'waits=1'),(b'clock_errors=0',b'clock_errors=1'),
            (b'post=12 relay_tid',b'post=13 relay_tid'),(b'notify_begin_us=110030',b'notify_begin_us=110000'),
            (b'wait_return_us=110190',b'wait_return_us=110210'),(b'fire_irq=1',b'fire_irq=0'),
            (b'host_priority=11',b'host_priority=32')):
            self.assertIn(before,raw);self.assertFalse(relay_budget_observation(raw.replace(before,after),7,19)['observation_pass'],before)
        row=next(r for r in raw.splitlines(keepends=True) if b' R1_RELAY_HOST slot=1 ' in r)
        for bad in (raw+row,raw.replace(row,b'')):
            self.assertFalse(relay_budget_observation(bad,7,19)['observation_pass'])

    def test_paired_typed_selection(self):
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_source_jobs_audit=True,pcm_r1_failures_audit=True,pcm_relay_budget_audit=True,
            pcm_service_timing_policy=service_timing_policy(True))
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for bad in (dict(b,pcm_relay_budget_audit=1),dict(b,pcm_relay_budget_audit=False),dict(b,pcm_r1_failures_audit=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':bad})

    def test_link_witness_requires_getters_clocks_and_no_setter(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000  jal ra,800 <{s}>\n' for i,s in enumerate(calls))+'\n'
        raw=fn('expired',['uapi_tcxo_get_us','LOS_CurTaskIDGet','LOS_TaskPriGet','uapi_tcxo_get_us','ws63_native_work_notify_deadline','uapi_tcxo_get_us'])
        raw+=fn('ws63_native_work_wait',['relay_clock','LOS_EventRead','relay_clock'])+fn('relay_clock',['uapi_tcxo_get_us'])
        raw+=fn('ws63_native_work_snapshot',['LOS_TaskPriGet','LOS_TaskPriGet'])+fn('ws63_native_work_relay_read',['LOS_TaskPriGet','LOS_TaskPriGet'])
        raw+=fn('execute',['LOS_TaskPriGet'])+fn('ws63_native_work_configure',['LOS_TaskPriGet'])+fn('r1_failure_report',['ws63_native_work_relay_read'])
        self.assertTrue(all(linked_relay_budget(raw)['checks'].values()))
        for before,after in (('<LOS_CurTaskIDGet>','<osal_get_current_tid>'),('<LOS_EventRead>','<missing>'),
            ('<ws63_native_work_notify_deadline>','<LOS_TaskPriSet>'),('<relay_clock>','<missing>')):
            with self.assertRaises(ValueError):linked_relay_budget(raw.replace(before,after,1))


if __name__=='__main__':unittest.main()
