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


if __name__=='__main__':unittest.main()
