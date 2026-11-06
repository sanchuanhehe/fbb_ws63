"""Exact same-post call-site spans; no CPU/cause or hardware acceptance."""
import unittest
from pathlib import Path
from unittest.mock import patch
from test_host_stage_evidence import stages
from test_wake_budget_evidence import line
from test_late_complete_evidence import profile
from wake_budget_evidence import host_history_observation,r1_failure_observation,rows,linked_host_history
from pcm_profile import campaign_profile

def history(empty=False):
    data=stages(empty)
    for i in range(3):data=data.replace(f'marks={100+i} errors=0'.encode(),f'marks={200+i*10} errors=0'.encode())
    data+=line('HOST_HISTORY',version=1,points=32,sites=22,irq=0).encode()
    r=r1_failure_observation(data,7,19);fs=r['records']['failures'];hs=r['records']['hosts']
    last=rows(data,'R1_HOST_STAGE','version slot post stage begin_us marks errors irq')
    for i,(f,h,s) in enumerate(zip(fs,hs,last)):
        known=bool(h['running'] and s['stage']);seen=2 if known else 0
        data+=line('R1_STAGE_HISTORY',version=1,slot=i,parent=7,generation=19,epoch=f['epoch'],ordinal=f['ordinal'],post=h['post'],
            history_post=h['post'] if known else 0,enter_us=h['host_enter_us'],captured_us=h['captured_us'],seen=seen,used=seen,errors=0,irq=0).encode()
        if known:
            data+=line('R1_STAGE_POINT',version=1,slot=i,i=0,stage=1,at_us=h['host_enter_us']+5,mark=s['marks']-1,irq=0).encode()
            data+=line('R1_STAGE_POINT',version=1,slot=i,i=1,stage=s['stage'],at_us=s['begin_us'],mark=s['marks'],irq=0).encode()
    return data

class HostHistory(unittest.TestCase):
    def test_marker_spans_include_preemption_and_unknown_remains_unknown(self):
        r=host_history_observation(history(),7,19);self.assertTrue(r['observation_pass'],r)
        self.assertEqual(len(r['samples']),3);a,b,c=r['samples']
        self.assertTrue(a['markers_complete']);self.assertEqual(a['intervals'][-1]['elapsed_us'],40)
        self.assertEqual(a['unobserved_us'],5);self.assertEqual(b['intervals'][-1]['elapsed_us'],300)
        self.assertEqual(c['classification'],'UNKNOWN');self.assertFalse(c['markers_complete']);self.assertFalse(r['markers_complete'])
        self.assertFalse(a['pure_cpu']);self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
    def test_empty_trace_is_not_exercised_and_legacy_unclaimed_records_fail(self):
        r=host_history_observation(history(True),7,19);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['exercised'])
        self.assertTrue(host_history_observation(b'',7,19,0)['observation_pass'])
        self.assertFalse(host_history_observation(history(),7,19,0)['observation_pass'])
        with self.assertRaises(ValueError):host_history_observation(history(),7,19,True)
    def test_corruption_identity_clock_missing_duplicate_and_late_marker(self):
        data=history()
        mutations=[(b'HOST_HISTORY version=1',b'HOST_HISTORY version=2'),(b'points=32',b'points=33'),
            (b'history_post=11',b'history_post=12'),(b'seen=2 used=2',b'seen=1 used=2'),
            (b'at_us=100055',b'at_us=99999'),(b'mark=199',b'mark=198'),
            (b'i=1 stage=5',b'i=2 stage=5'),(b'mark=200 irq=0',b'mark=200 irq=1'),
            (b'R1_STAGE_HISTORY version=1 slot=0 parent=7',b'R1_STAGE_HISTORY version=1 slot=0 parent=8')]
        for old,new in mutations:
            with self.subTest(new=new):
                self.assertIn(old,data)
                self.assertFalse(host_history_observation(data.replace(old,new),7,19)['observation_pass'])
        point=next(x for x in data.splitlines(True) if b'R1_STAGE_POINT version=1 slot=0 i=0 ' in x)
        for d in (data.replace(point,b''),data+point):self.assertFalse(host_history_observation(d,7,19)['observation_pass'])
        # A later boundary must not be attributed backwards through a failure.
        r=r1_failure_observation(data,7,19);h=r['records']['hosts'][0];f=r['records']['failures'][0]
        later=f['observed_us']+1;self.assertLessEqual(later,h['captured_us'])
        changed=data.replace(b'R1_STAGE_HISTORY version=1 slot=0',b'R1_STAGE_HISTORY version=1 slot=0',1)
        old=next(x for x in changed.splitlines(True) if b'R1_STAGE_HISTORY version=1 slot=0 ' in x)
        changed=changed.replace(old,old.replace(b'seen=2 used=2',b'seen=3 used=3'))
        stage=next(x for x in changed.splitlines(True) if b'R1_HOST_STAGE version=1 slot=0 ' in x)
        changed=changed.replace(stage,stage.replace(b'stage=5',b'stage=9').replace(b'begin_us=100060',f'begin_us={later}'.encode()).replace(b'marks=200',b'marks=201'))
        changed+=line('R1_STAGE_POINT',version=1,slot=0,i=2,stage=9,at_us=later,mark=201,irq=0).encode()
        q=host_history_observation(changed,7,19);self.assertTrue(q['observation_pass'],q)
        self.assertNotIn(9,[x['stage'] for x in q['samples'][0]['intervals']])
    def test_errors_do_not_create_complete_markers(self):
        data=history();old=next(x for x in data.splitlines(True) if b'R1_STAGE_HISTORY version=1 slot=0 ' in x)
        q=host_history_observation(data.replace(old,old.replace(b'errors=0',b'errors=1')),7,19)
        self.assertTrue(q['observation_pass'],q);self.assertFalse(q['samples'][0]['markers_complete']);self.assertFalse(q['samples'][0]['intervals'])
    def test_capacity_is_an_unknown_tail_not_a_full_interval(self):
        data=history();header=next(x for x in data.splitlines(True) if b'R1_STAGE_HISTORY version=1 slot=0 ' in x)
        data=data.replace(header,header.replace(b'seen=2 used=2',b'seen=40 used=32'))
        data=b''.join(x for x in data.splitlines(True) if b'R1_STAGE_POINT version=1 slot=0 ' not in x)
        last=next(x for x in data.splitlines(True) if b'R1_HOST_STAGE version=1 slot=0 ' in x)
        data=data.replace(last,last.replace(b'marks=200',b'marks=199').replace(b'begin_us=100060',b'begin_us=100110'))
        for i in range(32):data+=line('R1_STAGE_POINT',version=1,slot=0,i=i,stage=1 if i==0 else 5,at_us=100055+i,mark=160+i,irq=0).encode()
        r=host_history_observation(data,7,19);self.assertTrue(r['observation_pass'],r)
        q=r['samples'][0];self.assertTrue(q['truncated']);self.assertFalse(q['markers_complete']);self.assertEqual(q['unobserved_us'],19)
    def test_paired_explicit_dependencies(self):
        p=dict(profile(),pcm_post_phase_version=1,pcm_host_history_version=1)
        self.assertEqual(campaign_profile({'g':p,'t':dict(p)}),(10000,1440,False))
        for v in (0,True,None,2,'1'):
            with self.assertRaises(ValueError):campaign_profile({'g':p,'t':dict(p,pcm_host_history_version=v)})
        for k in ('pcm_r1_failures_audit','pcm_source_jobs_audit','pcm_post_phase_version','pcm_host_stage_version'):
            v=False if type(p[k]) is bool else 0;bad=dict(p,**{k:v})
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})
    def test_actual_elf_calls_no_extra_clock_in_helpers(self):
        def fn(n,c):return dict(name=n,instructions=[(i*4+10,'jal','ra,200 <'+x+'>') for i,x in enumerate(c)])
        names=('ws63_native_work_stage','ws63_native_work_snapshot','host_history_mark','host_history_copy','r1_failure_report')
        fs={n:fn(n,c) for n,c in zip(names,(['host_history_mark'],['host_history_copy'],[],[],[]))}
        with patch('kernel_context_evidence.image_layout',return_value={'elf_sha256':'fixture'}),patch('kernel_context_evidence.selected_functions',return_value=fs):
            self.assertTrue(all(linked_host_history('',Path('/no-device'))['checks'].values()))
            fs['host_history_mark']['instructions']=[(1,'jal','ra,200 <trace_clock>')]
            with self.assertRaises(ValueError):linked_host_history('',Path('/no-device'))

if __name__=='__main__':unittest.main()
