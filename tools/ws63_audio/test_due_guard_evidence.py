"""Strict frozen-guard counterexamples. Synthetic records, no HW claims."""
import unittest
from due_guard_evidence import due_guard_observation,linked_due_guard
from unittest.mock import patch
from test_host_stage_evidence import stages
from test_wake_budget_evidence import line
from test_service_timing_evidence import selected_build
from pcm_profile import campaign_profile,service_timing_policy


def fixture(empty=False):
    raw=stages(empty)
    raw+=line('DUE_GUARD_SCOPE',version=1,parent=7,generation=19,started=80,clock_errors=0,saturated=0,
        phases=6,scope='owned-held-rx-wall-boundaries',irq=0).encode()
    if not empty:
        for i,p in enumerate(((100061,100065,100070,100075,100080,100120),
                              (112010,112050,112100,112150,112200,112350),(0,)*6)):
            raw+=line('R1_DUE_GUARD',version=1,slot=i,serial=50+i if i<2 else 0,steps=6 if i<2 else 0,
                active=int(i<2),clock_error=0,**dict(zip(('p1','p2','p3','p4','p5','p6'),p)),irq=0).encode()
    return raw


class DueGuardEvidence(unittest.TestCase):
    def test_same_active_guard_not_callee_cpu_or_cause(self):
        r=due_guard_observation(fixture(),7,19);self.assertTrue(r['observation_pass'],r)
        self.assertEqual([s['association'] for s in r['samples']],['same-active-guard','same-active-guard','UNKNOWN'])
        self.assertEqual(r['samples'][0]['intervals_us'],dict(query_and_admission=1,native_control=4,
            terminal=5,security=5,radio_and_parent=5,periodic_and_callbacks=40,periodic_to_failure=20))
        self.assertTrue(r['exercised']);self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        self.assertTrue(all(not s[k] for s in r['samples'] for k in ('pure_cpu','root_cause_proven','same_frame_tx_association_proven')))

    def test_failure_outside_current_guard_stays_unknown(self):
        for a,b in ((b'p5=100080',b'p5=100110'),(b'p6=100120',b'p6=100090'),
                    (b'p1=100061',b'p1=100059'),(b'p6=100120',b'p6=100301')):
            r=due_guard_observation(fixture().replace(a,b),7,19)
            self.assertTrue(r['observation_pass'],r);self.assertEqual(r['samples'][0]['association'],'UNKNOWN')
            self.assertIsNone(r['samples'][0]['intervals_us'])

    def test_missing_guard_not_implicitly_nearest(self):
        raw=fixture();row=next(v for v in raw.splitlines(True) if b'R1_DUE_GUARD version=1 slot=0 ' in v)
        replacement=line('R1_DUE_GUARD',version=1,slot=0,serial=0,steps=0,active=0,clock_error=0,
            p1=0,p2=0,p3=0,p4=0,p5=0,p6=0,irq=0).encode()
        r=due_guard_observation(raw.replace(row,replacement),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['samples'][0]['association'],'UNKNOWN')

    def test_partial_prefix_and_clock_failure_do_not_invent_spans(self):
        raw=fixture().replace(b'steps=6 active=1 clock_error=0 p1=100061 p2=100065 p3=100070 p4=100075 p5=100080 p6=100120',
            b'steps=2 active=1 clock_error=1 p1=100061 p2=100065 p3=0 p4=0 p5=0 p6=0')
        r=due_guard_observation(raw.replace(b'started=80 clock_errors=0',b'started=80 clock_errors=1'),7,19)
        self.assertFalse(r['observation_pass']);self.assertEqual(r['samples'][0]['association'],'UNKNOWN')

    def test_empty_not_exercised(self):
        r=due_guard_observation(fixture(True),7,19);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['exercised'])

    def test_malformed_duplicate_context_and_stale_data_fail(self):
        raw=fixture();row=next(v for v in raw.splitlines(True) if b'R1_DUE_GUARD version=1 slot=0 ' in v)
        damaged=[raw+row,raw.replace(row,b'')]
        for a,b in ((b'DUE_GUARD_SCOPE version=1',b'DUE_GUARD_SCOPE version=2'),(b'phases=6',b'phases=7'),
                    (b'parent=7 generation=19 started=80',b'parent=8 generation=19 started=80'),
                    (b'started=80 clock_errors=0',b'started=80 clock_errors=1'),(b'saturated=0 phases=6',b'saturated=1 phases=6'),
                    (b'R1_DUE_GUARD version=1 slot=0',b'R1_DUE_GUARD version=1 slot=1'),
                    (b'serial=50 steps=6',b'serial=81 steps=6'),(b'serial=51 steps=6',b'serial=49 steps=6'),
                    (b'p2=100065',b'p2=100060'),(b'serial=0 steps=0 active=0',b'serial=1 steps=0 active=0'),
                    (b'p6=100120 irq=0',b'p6=100120 irq=1')):
            damaged.append(raw.replace(a,b))
        for d in damaged:
            with self.subTest(d=d[-250:]):self.assertFalse(due_guard_observation(d,7,19)['observation_pass'])

    def test_typed_pair_requires_real_owners(self):
        b=dict(selected_build(),pcm_wake_budget_audit=True,pcm_source_budget_experiment=True,
            pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True,
            pcm_r1_failures_audit=True,pcm_relay_budget_audit=True,pcm_rx_notification_audit=True,
            pcm_due_service_experiment=True,pcm_due_service_stage='entry',pcm_host_stage_version=1,
            pcm_due_priority_version=1,pcm_due_guard_trace_version=1)
        campaign_profile({'a':b,'b':dict(b)})
        for bad in (dict(b,pcm_due_guard_trace_version=True),dict(b,pcm_due_guard_trace_version=2),
                    dict(b,pcm_due_guard_trace_version=0),dict(b,pcm_host_stage_version=0),dict(b,pcm_due_priority_version=0)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':bad})

    def test_link_audit_requires_actual_calls_and_bounded_helpers(self):
        names=('due_owned','due_guard_begin','due_guard_stamp','receive_failures','r1_failure_report')
        code={n:[] for n in names}
        code['due_owned']=[(10,'jal','ra,100 <due_guard_begin>')]+[(i,'jal','ra,200 <due_guard_stamp>') for i in range(20,25)]
        code['due_guard_stamp']=[(200,'jal','ra,300 <uapi_tcxo_get_us>')]
        def audit(c):
            with patch('kernel_context_evidence.image_layout',return_value={}),patch(
                'kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in c.items()}):
                return linked_due_guard('',None)
        self.assertTrue(all(audit(code)['checks'].values()))
        for name,mutate in (
            ('due_owned',lambda c:c[:-1]),('due_owned',lambda c:c[1:]),
            ('due_guard_stamp',lambda c:[]),('due_guard_stamp',lambda c:c+[(210,'jalr','a5')]),
            ('due_guard_begin',lambda c:c+[(110,'jal','ra,300 <uapi_tcxo_get_us>')]),
            ('due_guard_begin',lambda c:c+[(110,'jal','ra,300 <osal_mem_alloc>')]),
            ('r1_failure_report',lambda c:c+[(310,'jal','ra,300 <uapi_tcxo_get_us>')])):
            bad={n:list(v) for n,v in code.items()};bad[name]=mutate(bad[name])
            with self.assertRaises(ValueError):audit(bad)

    def test_link_audit_shared_suffix_requires_proven_wrapper(self):
        names=('due_owned','due_guard_begin','due_guard_stamp','receive_failures','r1_failure_report')
        code={n:[] for n in names}
        code['due_owned']=[(10,'jal','ra,100 <due_guard_begin>'),
            *[(i,'jal','ra,64 <due_owned+0x50>') for i in range(20,24)],
            (24,'jal','ra,66 <due_owned+0x52>'),(30,'ret',''),
            (100,'mv','s1,a0'),(102,'mv','a0,s6'),(104,'j','c8 <due_guard_stamp>')]
        code['due_guard_stamp']=[(200,'jal','ra,300 <uapi_tcxo_get_us>')]
        def audit(c):
            with patch('kernel_context_evidence.image_layout',return_value={}),patch(
                'kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in c.items()}):
                return linked_due_guard('',None)
        r=audit(code);self.assertEqual(len(r['stamp_sites']),5);self.assertEqual(len(r['suffixes']),1)
        for replacement in ((102,'sw','a0,0(s6)'),(102,'mv','sp,s6'),(102,'mv','ra,s6'),
                            (102,'jalr','a5'),(102,'j','c8 <due_guard_stamp>')):
            bad={n:list(v) for n,v in code.items()};bad['due_owned'][-2]=replacement
            with self.assertRaises(ValueError):audit(bad)
