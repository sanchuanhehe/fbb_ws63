"""Synthetic observer boundaries only; no board, clock or CPU/WCET claim."""
import re
import unittest
import test_r1_failure_evidence as r1_test
from test_wake_budget_evidence import line
from wake_budget_evidence import post_phase_observation,source_flush_observation


def fixture():
    raw=r1_test.R1Failures.post_fixture();base=post_phase_observation(raw,7,19)
    raw+=line('SOURCE_FLUSH_SCOPE',version=1,parent=7,generation=19,completed=300,profiled=300,partial=0,
        invalid=0,samples=4,capacity=4,omitted=296,max_backend_us=10,max_tx_us=10,max_rx_us=10,max_tail_us=10,
        extra_clocks=3,scope='same-source-flush-wall-not-CPU',irq=0).encode()
    for x in base['prefix']:
        p=x['record'];begin=p['flush_enter_us']
        raw+=line('SOURCE_FLUSH_SAMPLE',version=1,**{k:p[k] for k in ('slot','parent','generation','post','index','ticket')},
            steps=3,error=0,backend_us=begin+5,tx_us=begin+15,rx_us=begin+25,irq=0).encode()
    for x in base['failures']:
        p=x['record'];b=p['flush_enter_us']
        raw+=line('R1_SOURCE_FLUSH',version=1,**{k:p[k] for k in ('slot','post','kind','source_post','parent','generation','index','ticket')},
            steps=3 if p['kind'] else 0,error=0,backend_us=b+2 if b else 0,tx_us=b+4 if b else 0,rx_us=b+6 if b else 0,irq=0).encode()
    return raw


class SourceFlushEvidence(unittest.TestCase):
    def test_same_owned_prefix_and_failure_are_separate_scopes(self):
        r=source_flush_observation(fixture(),7,19,1)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['all_jobs_profiled'])
        self.assertEqual(r['prefix'][0]['total_us'],30)
        self.assertEqual(r['prefix'][0]['intervals_us'],dict(session_refresh=5,TX_drain=10,BODY_RX_guard=10,core_fallback_and_return=5))
        self.assertEqual([x['local_phase'] for x in r['failures']],['CORE_FALLBACK_OR_RETURN','PREVIOUS_SOURCE_RETURNED','NO_MATCHING_SOURCE'])
        self.assertFalse(r['causation_proven']);self.assertFalse(r['full_acceptance'])

    def test_pre_TX_selection_changes_stage_meaning_without_moving_clock_points(self):
        raw=fixture().replace(b'extra_clocks=3 scope=',b'extra_clocks=3 pre_tx_ingress=1 scope=')
        self.assertFalse(source_flush_observation(raw,7,19,1)['observation_pass'])
        r=source_flush_observation(raw,7,19,1,pre_tx_ingress=1)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['prefix'][0]['intervals_us']['pre_TX_ingress_and_TX_drain'],10)
        self.assertNotIn('TX_drain',r['prefix'][0]['intervals_us'])
        for version in (True,'1',2,None):self.assertFalse(source_flush_observation(raw,7,19,1,pre_tx_ingress=version)['observation_pass'])

    def test_current_partial_flush_is_not_falsely_returned(self):
        raw=fixture();row=next(x for x in raw.splitlines(keepends=True) if b'R1_SOURCE_POST version=1 slot=0 ' in x)
        altered=re.sub(rb'flush_return_us=\d+',b'flush_return_us=0',row).replace(b'mask=7',b'mask=3')
        raw=raw.replace(row,altered,1)
        row=next(x for x in raw.splitlines(keepends=True) if b'R1_SOURCE_FLUSH version=1 slot=0 ' in x)
        raw=raw.replace(row,re.sub(rb'rx_us=\d+',b'rx_us=0',row).replace(b'steps=3',b'steps=2'),1)
        r=source_flush_observation(raw,7,19,1)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['failures'][0]['local_phase'],'BODY_RX_GUARD')
        self.assertFalse(r['causation_proven'])

    def test_missing_duplicate_clock_owner_and_aggregate_errors_fail_closed(self):
        raw=fixture()
        for before,after in ((b'max_tx_us=10',b'max_tx_us=0'),(b'extra_clocks=3',b'extra_clocks=2'),
            (b'omitted=296',b'omitted=0'),(b'profiled=300 partial=0',b'profiled=299 partial=1'),
            (b'error=0',b'error=1'),(b'SOURCE_FLUSH_SAMPLE version=1 slot=0 parent=7',b'SOURCE_FLUSH_SAMPLE version=1 slot=0 parent=8'),
            (b'steps=3',b'steps=4'),(b'scope=same-source-flush-wall-not-CPU irq=0',b'scope=same-source-flush-wall-not-CPU irq=1')):
            with self.subTest(before=before):self.assertFalse(source_flush_observation(raw.replace(before,after,1),7,19,1)['observation_pass'])
        for tag in (b'SOURCE_FLUSH_SCOPE ',b'SOURCE_FLUSH_SAMPLE ',b'R1_SOURCE_FLUSH '):
            row=next(x for x in raw.splitlines(keepends=True) if b'] '+tag in x)
            for data in (raw+row,raw.replace(row,b'',1)):
                self.assertFalse(source_flush_observation(data,7,19,1)['observation_pass'])
        self.assertFalse(source_flush_observation(raw,7,19,0)['observation_pass'])
        self.assertTrue(source_flush_observation(b'',7,19,0)['observation_pass'])
        for revision in (True,'1',None,2):self.assertFalse(source_flush_observation(raw,7,19,revision)['observation_pass'])
