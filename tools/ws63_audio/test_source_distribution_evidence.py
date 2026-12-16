import unittest
import copy
import hashlib
from itertools import product
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from source_distribution_evidence import (observation,policy,critical_path,preclaim_observation,irq_custody,
                                          body_preparation_observation,tx_expiry_observation,tx_expiry_stage_bounds,tx_cutoff_observation,
                                          rx_admission_crossing,rx_expiry_observation)
from pcm_profile import periodic_body_capture_profile
from test_source_handoff import selected


class SourceIrqCustodyTests(unittest.TestCase):
    def test_closed_population_and_invalid_evidence(self):
        build = dict(pcm_source_irq_custody_version=1, pcm_source_timer_version=3, pcm_host_stage_version=1)
        base = (b'[AUDIOPCM] SOURCE_IRQ_CUSTODY version=1 result=0 free=2 producing=1 in_flight=3 '
                b'early=1 invalid=0 saturated=0 stage_version=1 scope=independent-timer-lifetime irq=0\n'
                b'[AUDIOPCM] DEADLINE_SOURCE version=3 fired=12 early=1 active=0 armed=0 irq=0\n')
        stages = (b'[AUDIOPCM] SOURCE_IRQ_STAGE stage=0 fired=1 irq=0\n'
                  b'[AUDIOPCM] SOURCE_IRQ_STAGE stage=10 fired=4 irq=0\n')
        result = irq_custody(base+stages, build)
        self.assertTrue(result['observation_pass'], result)
        self.assertEqual((result['total'], result['stages']), (12, {0: 1, 10: 4}))
        for record in (base, base+stages+stages, base+stages.replace(b'stage=10', b'stage=23'),
                       base.replace(b'saturated=0', b'saturated=1')+stages,
                       base.replace(b'fired=12', b'fired=13')+stages,
                       base.replace(b'armed=0', b'armed=1')+stages):
            self.assertFalse(irq_custody(record, build)['observation_pass'])
        self.assertTrue(irq_custody(b'', {})['observation_pass'])
        self.assertFalse(irq_custody(base+stages, {})['observation_pass'])


class BodyPreparationTests(unittest.TestCase):
    def fixture(self):
        base=dict(slot=0,parent=7,stream=2,after_us=100,observed_us=600,assigned=1,cutoff_us=250)
        receipt=dict(observation_pass=True,samples=[dict(record=dict(base,kind=0,ticket=5,cutoff_us=900)),
            dict(record=dict(base,kind=1,ticket=6))])
        accepted=dict(observation_pass=True,records=[dict(ticket=5,cost=dict(begin_us=401,end_us=800),
            maximum=dict(begin_us=0,end_us=0),task=dict(begin_us=0,end_us=0))])
        rejected=dict(observation_pass=True,records=[dict(ticket=6,measured=True,cost=dict(begin_us=102,end_us=750),
            maximum=dict(begin_us=160,end_us=340),task=dict(begin_us=0,end_us=0))])
        good=(b'[AUDIOPCM] SERVICE_BODY_PREPARED version=1 kind=0 slot=0 parent=7 generation=2 ticket=5 prepared_us=200 irq=0\n')
        late=(b'[AUDIOPCM] SERVICE_BODY_PREPARED version=1 kind=1 slot=0 parent=7 generation=2 ticket=6 prepared_us=400 irq=0\n')
        return good,late,dict(receipt=receipt,irq_cost=accepted,rejected_tx_cost=rejected)

    def test_only_covered_cutoff_uses_observed_scheduling_intervals(self):
        good,late,timing=self.fixture()
        r=body_preparation_observation(good+late,timing)
        self.assertTrue(r['observation_pass'],r)
        before,after=r['records']
        self.assertIsNone(before['maximum_interval_covers_cutoff'])
        self.assertIsNone(before['first_late_boundary'])
        self.assertEqual(after['collector_start_gap_us'],2)
        self.assertEqual(after['first_late_boundary'],'body_prepared')
        self.assertEqual(after['maximum_interval_covers_cutoff'],dict(irq=True,task=False))

    def test_reject_wrong_identity_and_incomplete_join(self):
        good,late,timing=self.fixture()
        for raw in (good,good+late+late,good+late.replace(b'ticket=6',b'ticket=5'),
                    good+late.replace(b'prepared_us=400',b'prepared_us=601')):
            self.assertFalse(body_preparation_observation(raw,timing)['observation_pass'])


class RxExpiryTests(unittest.TestCase):
    def admission(self):
        identity=dict(slot=0,parent=7,generation=1,epoch=3,ordinal=2)
        record=dict(identity,enqueue_before_us=800,enqueue_after_us=806,dequeued_us=1240,
                    preproject_us=1270,projected_us=1430,time_valid=1)
        post=dict(previous_exit_us=1100,host_enter_us=1170,post=6)
        return dict(record=record,host_post_context=post,group=34,target_us=1000,decision_us=1432,
                    cutoff_us=3000,queue_wait_min_us=434,queue_wait_max_us=440)

    def test_first_saved_boundary_includes_equality_and_publish_bracket(self):
        row=self.admission()
        for target,boundary in ((800,'publication_begin'),(805,'publication_end'),
                                (1000,'previous_host_exit'),(1120,'host_entry'),
                                (1240,'fifo_dequeue'),(1260,'projection_begin'),(1300,'projection_end'),
                                (1432,'admission_decision')):
            result=rx_admission_crossing(dict(row,target_us=target))
            self.assertEqual(result['first_at_or_past_target'],boundary)
            self.assertEqual(result['queue_wait_us'],[434,440])
        # Host entered before the frame was published. The old post cannot
        # be placed between publication and the actual queue take.
        row['host_post_context']=dict(previous_exit_us=650,host_enter_us=750,post=6)
        self.assertEqual(rx_admission_crossing(row)['first_at_or_past_target'],'fifo_dequeue')
        with self.assertRaises(ValueError):rx_admission_crossing(dict(row,target_us=1500))

    def test_stop_counts_separate_dispatch_from_admission_and_require_same_timer(self):
        row=self.admission(); owner={k:row['record'][k] for k in ('slot','parent','generation','epoch','ordinal')}
        admission=dict(owner,kind=1,group=34,due_us=1000,deadline_us=3000,observed_us=1432)
        dispatch=dict(owner,slot=1,ordinal=3,kind=2,group=36,due_us=2000,deadline_us=4000,
                      observed_us=4200,complete_us=1800)
        posts=[dict(post=6),dict(post=8)]
        timers=[{},dict(result=0,generation=1,due_us=2010,armed_us=3700)]
        failure=dict(observation_pass=True,record=dict(admission_late=1,dispatch_late=1,incomplete=0,omitted=0),
                     records=dict(failures=[admission,dispatch],hosts=posts,timers=timers),
                     samples=[{},dict(exact_due_firing_observed=False)])
        archives=[dict(parent=7,generation=n) for n in (1,2)]
        timing=dict(retained_rx_chain=dict(observation_pass=True,record=dict(parent=7,captured=1),
                    rows=[row],native_archives=archives),host_history=dict(observation_pass=True,samples=[
                        dict(owner,slot=1,ordinal=3,post=8,markers_complete=True,
                             intervals=[dict(name='poll',begin_us=3800,end_us=4200)])]))
        first=dict(push_late=1,dispatch_late=1,dispatch_incomplete=0)
        formal=dict(observation_pass=True,streams=archives,native=dict(deltas=[first,
                    dict(first,push_late=0,dispatch_late=0)]))
        with patch('wake_budget_evidence.r1_failure_observation',return_value=failure):
            result=rx_expiry_observation(b'',formal,timing)
            self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['full_acceptance'])
            self.assertEqual(result['samples'][0]['first_at_or_past_target'],'previous_host_exit')
            self.assertEqual(result['samples'][1]['deadline_stage'],'poll')
            self.assertIsNone(result['samples'][1]['timer_arm_minus_target_us'])
            timers[1]['due_us']=2000
            self.assertEqual(rx_expiry_observation(b'',formal,timing)['samples'][1]['timer_arm_minus_target_us'],1700)
            row['record']['epoch']=4
            self.assertFalse(rx_expiry_observation(b'',formal,timing)['observation_pass'])
            row['record']['epoch']=3
            first['dispatch_late']=2
            self.assertFalse(rx_expiry_observation(b'',formal,timing)['observation_pass'])


class TxExpiryTests(unittest.TestCase):
    def fixture(self):
        stopped=dict(parent=7,generation=2,index=1,attempts=10,assigned=10,accepted=4,rejected=6,
                     entry_late=2,clock_late=1,group=0,clock=0,select=4,publish=2,expired=6)
        scope=dict(stopped,stream=2)
        formal=dict(stopped_tx_reject_archive=dict(observation_pass=True,
                     records=[dict(stopped,index=0,generation=1,expired=5),stopped]))
        r=dict(parent=7,stream=2,kind=1,slot=0,ticket=55,result=-8,assigned=1,after_us=171,
               observed_us=180,cutoff_us=200)
        a=dict(generation=7,source_generation=2,slot=0,ticket=55,result=-8,observed_us=180,stage=3)
        e=dict(generation=7,source_generation=2,slot=0,ticket=55,selected_us=200)
        n=dict(valid=1,enter_us=230,locked_us=231,eligible_us=244,copied_us=0,published_us=0)
        m=dict(parent=7,generation=2,ticket=55,number=47,begin_us=200,end_us=220)
        timing=dict(receipt=dict(observation_pass=True,record=scope,
                    selection_freshness=dict(observation_pass=True,record=dict(parent=7,stream=2,late=1)),
                    samples=[dict(record=r,classification='NATIVE_OR_LATER_REFUSAL')]),
                    native_tx_frontier=dict(observation_pass=True,
                    scope_record=dict(generation=7,source_generation=2,rejected=6,omitted=5),
                    samples=[dict(rejection=a,frontier=e,native=n,native_classification='WINDOW_PASSED_BY_ENTRY_OBSERVATION')]),
                    rejected_tx_cost=dict(observation_pass=True,records=[dict(ticket=55,measured=True,
                    maximum=m,task=dict(m,number=6,begin_us=220,end_us=230))]))
        return formal,timing

    def test_stage_marginals_and_strict_first_crossing(self):
        formal,timing=self.fixture()
        out=tx_expiry_observation(formal,timing)
        self.assertTrue(out['observation_pass'],out)
        first,last=out['cycles']
        self.assertIsNone(first['publish_expired'])
        self.assertIsNone(first['selection_freshness_late'])
        self.assertEqual((last['selection_expired'],last['selection_remaining'],last['publish_expired']),(4,0,2))
        sample,=out['samples']
        self.assertEqual(sample['first_past_collection_cutoff'],'enter_us')
        self.assertEqual(sample['offsets_us']['selection_done'],0)
        self.assertTrue(sample['residence']['maximum']['covers_cutoff'])
        self.assertFalse(sample['residence']['task']['covers_cutoff'])

    def test_mixed_stage_bounds_do_not_replace_frozen_exact_fields(self):
        formal,timing=self.fixture()
        out=tx_expiry_observation(formal,timing,stage_bounds=True)
        self.assertTrue(out['observation_pass'],out)
        first,last=out['cycles']
        self.assertIsNone(first['publish_expired'])
        self.assertEqual(first['expired_by_stage_bounds']['publish'],dict(min=1,max=2))
        self.assertEqual(first['expired_by_stage_bounds']['select'],dict(min=3,max=4))
        self.assertEqual(last['expired_by_stage_bounds']['select'],dict(min=4,max=4))
        self.assertNotIn('expired_by_stage_bounds',tx_expiry_observation(formal,timing)['cycles'][0])

    def test_bounds_match_all_feasible_small_populations(self):
        stages=('group','clock','select','publish')
        for totals in product(range(3),repeat=len(stages)):
            possible=list(product(*(range(n+1) for n in totals)))
            for required in range(totals[2]+1):
                for expired in range(required,sum(totals)+1):
                    allowed=[counts for counts in possible if sum(counts)==expired and counts[2]>=required]
                    row=dict(zip(stages,totals),rejected=sum(totals),expired=expired)
                    expected={stage:dict(min=min(counts[i] for counts in allowed),max=max(counts[i] for counts in allowed))
                              for i,stage in enumerate(stages)}
                    self.assertEqual(tx_expiry_stage_bounds(row,required),expected)
        with self.assertRaises(ValueError):
            tx_expiry_stage_bounds(dict(group=0,clock=0,select=2,publish=2,rejected=3,expired=2),1)

    def test_stale_or_incomplete_evidence_fails_and_unmeasured_is_explicit(self):
        formal,timing=self.fixture()
        timing['rejected_tx_cost']['records'][0]['measured']=False
        self.assertIsNone(tx_expiry_observation(formal,timing)['samples'][0]['residence'])
        for section in ('duplicate_owner','bad_time','bad_count','bad_scope'):
            a,b=copy.deepcopy((formal,timing))
            if section=='duplicate_owner':b['native_tx_frontier']['samples'][0]['frontier']['ticket']=56
            if section=='bad_time':b['native_tx_frontier']['samples'][0]['frontier']['selected_us']=240
            if section=='bad_count':a['stopped_tx_reject_archive']['records'][1]['select']=1
            if section=='bad_scope':b['native_tx_frontier']['scope_record']['omitted']=0
            self.assertFalse(tx_expiry_observation(a,b)['observation_pass'],section)


class CutoffTests(unittest.TestCase):
    def setUp(self):
        self.raw=(
            b'[AUDIOPCM] CYCLE_TX_CUTOFF version=1 index=0 parent=7 generation=1 epoch=8 result=0 receipt=0 before_copy=1 after_copy=0 publication=1 input_enter=1 input_exit=0 native_enter=0 locked=0 eligible=0 unknown=0 saturated=0 scope=paused-owner-totals irq=0\r\n'
            b'[AUDIOPCM] CYCLE_TX_CUTOFF version=1 index=1 parent=7 generation=2 epoch=8 result=0 receipt=0 before_copy=2 after_copy=1 publication=1 input_enter=1 input_exit=1 native_enter=0 locked=0 eligible=0 unknown=0 saturated=0 scope=paused-owner-totals irq=0\r\n'
            b'[AUDIOPCM] TX_WINDOW_SCOPE version=1 generation=7 receipt=0 before_copy=2 after_copy=1 publication=1 saturated=0 scope=single-PDU-owner-lifetime irq=0\r\n'
            b'[AUDIOPCM] TX_ACCEPT_SCOPE generation=7 expired_before_copy=0 expired_after_copy=0 clock_errors=0 saturated=0 irq=0\r\n')
        self.build=dict(pcm_host_wall_version=1,pcm_tx_cutoff_trace_version=1,pcm_tx_prepare_version=1,
            pcm_body_restart_version=1,pcm_retained_restart_version=1,pcm_tx_native_frontier_version=1,
            pcm_input_single_lock_version=0)
        self.formal,self.timing=TxExpiryTests().fixture()
        rows=[dict(index=i,parent=7,generation=i+1,native_epoch=8,result=0,paused=1,free=2,
                   queued=0,inflight=0,done=0) for i in range(2)]
        self.formal.update(native=dict(observation_pass=True,records=dict(CYCLE_NATIVE=rows)),
                           retained=dict(observation_pass=True,ids=[dict(r) for r in rows for _ in range(2)]))
        p=dict(valid=1,parent=7,generation=2,ticket=55,input_enter_us=200,input_exit_us=201)
        n=dict(valid=1,native_ticket=55,native_source=2,native_generation=7,flags=1,result=-8,
               enter_us=202,locked_us=203,eligible_us=204)
        self.timing.update(tx_prepare=dict(observation_pass=True,records=[dict(kind=1,ticket=55,record=p,native=n)]))
        self.expiry=dict(observation_pass=True,samples=[dict(ticket=55,stream=2,cutoff_us=200,
                          first_past_collection_cutoff='enter_us')])

    def replay(self,raw=None):
        return tx_cutoff_observation(self.raw if raw is None else raw,self.build,self.formal,self.timing,self.expiry)

    def test_exact_cutoff_and_cumulative_stop(self):
        out=self.replay()
        self.assertTrue(out['observation_pass'],out)
        first,second=out['cycles']
        self.assertEqual((first['publication'],second['publication'],second['before_copy']),(1,0,1))
        self.assertEqual(out['samples'],[dict(ticket=55,stage='input_exit')])
        self.assertFalse(out['full_acceptance'])

    def test_reject_crossed_missing_and_unordered(self):
        for bad in [self.raw+self.raw,self.raw.split(b'\n',1)[1],
                    *[self.raw.replace(a,b) for a,b in (
                    (b'saturated=0',b'saturated=1'),(b'epoch=8',b'epoch=7'),(b'index=1',b'index=0'),
                    (b'result=0',b'result=-3'),(b'before_copy=1',b'before_copy=3'),
                    (b'input_exit=1',b'input_exit=0'),(b'input_exit=1 native_enter=0',b'input_exit=0 native_enter=1'),
                    (b'locked=0',b'locked=4294967296'),(b'expired_after_copy=0',b'expired_after_copy=1'),
                    (b'publication=1 saturated=0',b'publication=3 saturated=0'))]]:
            self.assertFalse(self.replay(bad)['observation_pass'])
        for key in self.build:
            before=self.build[key];self.build[key]=True
            self.assertFalse(self.replay()['observation_pass'])
            self.build[key]=before
        self.formal['retained']['ids'][2]['native_epoch']=9
        self.assertFalse(self.replay()['observation_pass'])

    def test_unknown_is_retained_even_when_balanced(self):
        raw=self.raw.replace(b'input_enter=1',b'input_enter=0').replace(b'unknown=0',b'unknown=1')
        result=self.replay(raw)
        self.assertFalse(result['observation_pass'])
        self.assertEqual([r['unknown'] for r in result['cycles']],[1,0])
        self.assertEqual(result['errors'],['unobserved first crossing'])

    def test_no_legacy_default_and_no_cross_source_witness(self):
        version=self.build.pop('pcm_tx_cutoff_trace_version')
        self.assertIn('pcm_tx_cutoff_trace_version',self.replay()['errors'][0])
        self.build['pcm_tx_cutoff_trace_version']=version
        self.timing['tx_prepare']['records'][0]['native']['native_source']=1
        self.assertFalse(self.replay()['observation_pass'])


class SourceDistributionTests(unittest.TestCase):
    def fixture(self):
        windows=[dict(parent=7,generation=i+1) for i in range(2)]
        transport=[dict(tx_attempts=4) for _ in range(2)]
        budgets=[];phases=[];sources=[]
        for i in range(2):
            budgets.append(dict(version=1,index=i,parent=7,generation=i+1,result=0,jobs=5,complete=3,partial=2,invalid=0,saturated=0,total_us=6300,irq=0,scope='due-to-Host-exit-existing-stamps'))
            sources.append(dict(version=2,index=i,generation=i+1,generated=5,first_index=0,last_index=4,first_us=100000,last_us=140000,stop_observed_us=200000,stop_kind=2,clock_errors=0,irq=0,scope='actual-generation-completion-local'))
            for p in range(6):
                value=(p+1)*100;b=1 if value<250 else 2 if value<500 else 3
                phases.append(dict(version=1,index=i,parent=7,generation=i+1,phase=p,count=3,sum_us=value*3,min_us=value,max_us=value,irq=0,scope='local-wall-not-CPU-or-IRQ-cause',**{'b'+str(j):3 if j==b else 0 for j in range(8)}))
        return budgets,phases,sources,windows,transport

    def encode(self,b,p,s):
        return ''.join('[AUDIOPCM] '+t+' '+' '.join(f'{k}={v}' for k,v in r.items())+'\n' for t,rr in [('CYCLE_SOURCE_BUDGET',b),('CYCLE_SOURCE_PHASE',p),('CYCLE_SOURCE',s)] for r in rr).encode()

    def test_populations_and_legacy(self):
        b,p,s,w,t=self.fixture();raw=self.encode(b,p,s);q=observation(raw,w,t,1)
        self.assertTrue(q['observation_pass']);self.assertFalse(q['complete_population'])
        self.assertFalse(observation(raw,w,t,0)['observation_pass']);self.assertTrue(observation(b'',w,t,0)['observation_pass'])
        for r in b:r['jobs']=3;r['partial']=0
        for r in s:r['generated']=3
        for r in t:r['tx_attempts']=3
        self.assertTrue(observation(self.encode(b,p,s),w,t,1)['complete_population'])

    def test_bad_budget_and_cross_owner(self):
        for k,v in [('index',1),('generation',2),('parent',8),('result',-3),('jobs',6),('complete',4),('invalid',1),('saturated',1),('irq',1),('total_us',6301),('scope','CPU')]:
            b,p,s,w,t=self.fixture();b[0][k]=v
            with self.subTest(k=k):self.assertFalse(observation(self.encode(b,p,s),w,t,1)['observation_pass'])
        b,p,s,w,t=self.fixture();t[0]['tx_attempts']=6
        self.assertFalse(observation(self.encode(b,p,s),w,t,1)['observation_pass'])

    def test_bad_phase_bounds_and_bins(self):
        for k,v in [('phase',1),('index',1),('count',2),('parent',8),('generation',2),('sum_us',301),('min_us',400),('max_us',99),('b1',2),('b7',1),('irq',1),('scope','RF'),('sum_us',2**64)]:
            b,p,s,w,t=self.fixture();p[0][k]=v
            with self.subTest(k=k):self.assertFalse(observation(self.encode(b,p,s),w,t,1)['observation_pass'])

    def test_no_missing_duplicate_or_reordered_records(self):
        b,p,s,w,t=self.fixture()
        for q in (p[:-1],p+[p[0]],[p[1],p[0]]+p[2:]):
            self.assertFalse(observation(self.encode(b,q,s),w,t,1)['observation_pass'])
        self.assertFalse(observation(self.encode(b+b[:1],p,s),w,t,1)['observation_pass'])
        self.assertFalse(observation(self.encode(b,p,s)+b'[AUDIOPCM] CYCLE_SOURCE_PHASE broken\n',w,t,1)['observation_pass'])

    def test_paired_policy(self):
        b=dict(selected(),pcm_relay_source_version=1,pcm_post_phase_version=1,pcm_source_job_version=2,pcm_source_distribution_version=1)
        self.assertEqual(policy(b),1)
        for k in ('pcm_body_restart_version','pcm_relay_source_version','pcm_post_phase_version','pcm_source_job_version'):
            with self.subTest(k=k),self.assertRaises(ValueError):policy(dict(b,**{k:0}))
        for v in (True,-1,2,'1',None):
            with self.subTest(v=v),self.assertRaises(ValueError):policy(dict(b,pcm_source_distribution_version=v))
            with self.assertRaises(ValueError):observation(b'',[],[],v)
        from test_relay_source import selected_relay
        a=dict(selected_relay(1),pcm_post_phase_version=1,pcm_source_distribution_version=1)
        other=dict(selected_relay(2),pcm_post_phase_version=1,pcm_source_distribution_version=1)
        periodic_body_capture_profile({'23121301':a,'23121305':other})
        # Normal paired owner versions are checked before any RF operation.
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(other,pcm_source_distribution_version=0)})


class CriticalSourcePathTests(unittest.TestCase):
    def fixture(self):
        # Use the real independent TX/IRQ parsers; only the source fixture is
        # synthetic. No board time, cost bound or hardware-quality proof.
        from test_tx_accept_prefix import irq_fixture
        from service_timing_evidence import tx_accept_prefix_observation,tx_irq_cost_observation
        a=tx_accept_prefix_observation(irq_fixture(),7,19,1)
        irq=tx_irq_cost_observation(irq_fixture(),7,19,1,a)
        self.assertTrue(a['observation_pass']);self.assertTrue(irq['observation_pass'])
        prefixes=[]
        for i,q in enumerate(a['records']):
            d=i*10000
            f=dict(slot=i,parent=7,generation=19,post=100+i,index=i,ticket=q['ticket'],backend_us=d+1050,
                tx_us=d+1600,rx_us=d+1630,irq=0)
            j=dict(f,due_us=d+800,generated_us=d+900,host_enter_us=d+950,host_exit_us=d+1700,valid=1)
            prefixes.append(dict(record=f,job=j,intervals_us=dict(session_refresh=70,
                pre_TX_ingress_and_TX_drain=550,BODY_RX_guard=30,core_fallback_and_return=20),total_us=670))
        return dict(source_flush=dict(observation_pass=True,record=dict(parent=7,generation=19),prefix=prefixes),
            accepted_tx_prefix=a,irq_cost=irq,native_tx_frontier=dict(observation_pass=True,samples=[]),
            rejected_tx_cost=dict(observation_pass=True,records=[]),receipt=dict(observation_pass=True,
                samples=[dict(record=copy.deepcopy(q['receipt'])) for q in a['records']]))

    def test_exact_exhaustive_timeline_and_maximum_overlap(self):
        q=critical_path(self.fixture());self.assertTrue(q['observation_pass'],q);self.assertTrue(q['source_prefix_complete'])
        r=q['records'][0]
        self.assertEqual(sum(v['wall_us'] for v in r['intervals']),r['source_job_wall_us'])
        self.assertEqual(r['source_job_wall_us'],900)
        s=next(v for v in r['intervals'] if v['begin']=='selection_done')
        self.assertEqual(s['maximum_IRQ_overlap_us'],60)
        self.assertEqual(r['cost_window']['outer_IRQ_us'],60)
        self.assertFalse(q['full_population']);self.assertFalse(q['CPU_bound']);self.assertFalse(q['full_acceptance'])

    def test_missing_intersection_is_unknown_coverage_not_zero_or_bad_pair(self):
        t=self.fixture();t['source_flush']['prefix'][0]['record']['ticket']=1000;t['source_flush']['prefix'][0]['job']['ticket']=1000
        q=critical_path(t);self.assertTrue(q['observation_pass']);self.assertFalse(q['source_prefix_complete'])
        self.assertEqual(q['unmatched_source'][0]['reason'],'OUTSIDE_SAVED_TX_PREFIXES')
        self.assertIn(10,q['TX_tickets_outside_source_prefix']);self.assertEqual(len(q['records']),3)

    def test_rejected_native_is_joined_by_same_ticket_not_first_accepted_slot(self):
        t=self.fixture();a=t['accepted_tx_prefix']['records'].pop(0);n=a['native']
        n=dict(n,result=-8,flags=1,copied_us=0,published_us=0,unlock_us=1490)
        d=dict(rejection=dict(generation=7,source_generation=19,ticket=10,generated_us=900,observed_us=1200,
            finished_us=1580,result=-8),frontier=dict(selected_us=1300),native=n,
            classification='NATIVE_INTERVAL_CROSSED_WINDOW',native_classification='WINDOW_PASSED_BY_ENTRY_OBSERVATION')
        t['native_tx_frontier']['samples']=[d]
        t['receipt']['samples'][0]['record'].update(kind=1,result=-8)
        t['rejected_tx_cost']['records']=[dict(t['irq_cost']['records'].pop(0),measured=True)]
        q=critical_path(t);self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['records'][0]['classification'],'WINDOW_PASSED_BY_ENTRY_OBSERVATION')
        self.assertEqual(q['records'][0]['outcome'],'rejected')
        self.assertNotIn('copied_us',[v['begin'] for v in q['records'][0]['intervals']])
        # A rejected sample outside the original first16 collector isn't a
        # zero-cost execution. Its cost remains explicitly unmeasured.
        t['rejected_tx_cost']['records'][0]=dict(ticket=10,measured=False,result=-4,cost=None,task=None)
        q=critical_path(t);self.assertTrue(q['observation_pass'],q)
        self.assertFalse(q['records'][0]['cost_measured']);self.assertIsNone(q['records'][0]['cost_window'])

    def test_selection_refusal_has_no_invented_native_and_keeps_negative_margin(self):
        t=self.fixture();a=t['accepted_tx_prefix']['records'].pop(0)
        t['native_tx_frontier']['samples']=[dict(rejection=dict(generation=7,source_generation=19,ticket=10,
            generated_us=900,observed_us=1200,finished_us=1580,result=-8),frontier=dict(selected_us=1300),
            native=dict(valid=0),classification='COLLECTION_SELECTION_TIMEOUT',native_classification='NOT_SUBMITTED')]
        t['receipt']['samples'][0]['record'].update(kind=1,result=-8,cutoff_us=1100)
        t['rejected_tx_cost']['records']=[dict(t['irq_cost']['records'].pop(0),measured=True)]
        q=critical_path(t);self.assertTrue(q['observation_pass'],q);r=q['records'][0]
        self.assertEqual(r['classification'],'NOT_SUBMITTED')
        self.assertNotIn('enter_us',[v['begin'] for v in r['intervals']])
        claim=next(v for v in r['intervals'] if v['end']=='SDU_claim_after')
        self.assertEqual(claim['remaining_to_original_cutoff_us'],-1)

    def test_failed_readers_duplicate_conflicting_and_missing_identity_fail_closed(self):
        for name in ('source_flush','accepted_tx_prefix','native_tx_frontier','receipt','irq_cost','rejected_tx_cost'):
            t=self.fixture();t[name]['observation_pass']=False
            with self.subTest(reader=name):self.assertFalse(critical_path(t)['observation_pass'])
        for name,path in (('source_flush','prefix'),('accepted_tx_prefix','records'),('irq_cost','records'),('receipt','samples')):
            t=self.fixture();t[name][path].append(copy.deepcopy(t[name][path][0]))
            with self.subTest(duplicate=name):self.assertFalse(critical_path(t)['observation_pass'])
        t=self.fixture();t['native_tx_frontier']['samples']=[dict(rejection=dict(ticket=10))]
        self.assertFalse(critical_path(t)['observation_pass'])
        for name,path,field,value in (
            ('source_flush','prefix','parent',8),('source_flush','prefix','post',999),
            ('accepted_tx_prefix','records','parent',8),('receipt','samples','stream',20),
            ('receipt','samples','result',-8),('receipt','samples','observed_us',1201),
            ('irq_cost','records','generation',20),('irq_cost','records','irq',1)):
            t=self.fixture();row=t[name][path][0]
            row=row['record'] if name in ('source_flush','receipt') else row['header'] if name=='accepted_tx_prefix' else row['cost']
            row[field]=value
            with self.subTest(owner=(name,field)):self.assertFalse(critical_path(t)['observation_pass'])

    def test_cross_source_time_domains_and_cost_outside_submit_fail(self):
        for field,value in (('due_us',True),('due_us',2**64),('generated_us',1101),('host_exit_us',1600)):
            t=self.fixture();t['source_flush']['prefix'][0]['job'][field]=value
            with self.subTest(field=field):self.assertFalse(critical_path(t)['observation_pass'])
        for key,value in (('begin_us',1000),('end_us',1581),('total_us',9999)):
            t=self.fixture();t['irq_cost']['records'][0]['cost'][key]=value
            with self.subTest(field=key):self.assertFalse(critical_path(t)['observation_pass'])

    def test_command_requires_immutable_reader_replay_and_new_output(self):
        from source_distribution_evidence import main
        policy=dict(pcm_source_distribution_version=1,pcm_body_restart_version=1,
            pcm_relay_source_version=1,pcm_post_phase_version=1,pcm_source_job_version=2)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);output=root/'derived.json';tool=root/'frozen.py';tool.write_bytes(b'old reader\n')
            manifest=dict(periodic_observer_tools={'frozen.py':hashlib.sha256(tool.read_bytes()).hexdigest()},
                expected_boards={s:dict(policy,build='synthetic-only',image_sha256='0'*64) for s in ('A','B')})
            (root/'campaign.json').write_text(json.dumps(manifest))
            original=dict(pass_=False,boards={s:dict(node=i+1,role=i,build_manifest_sha256='1'*64,timing=self.fixture(),selection=dict(selected_sha256='identity'),
                formal=dict(streams=[dict(actual_source_span_us=3000000)])) for i,s in enumerate(('A','B'))})
            original['pass']=original.pop('pass_')
            (root/'control-result.json').write_text(json.dumps(original))
            argv=['source_distribution_evidence',str(root),'--output',str(output)]
            with patch('sys.argv',argv),patch('service_timing_evidence.periodic_body_capture',return_value=copy.deepcopy(original)) as reader:
                self.assertEqual(main(),0);reader.assert_called_once_with(root)
                saved=json.loads(output.read_text());self.assertFalse(saved['original_quality_pass'])
                self.assertTrue(saved['original_observer_replay_identical']);self.assertEqual(saved['new_hardware_rounds'],0)
                before=output.read_bytes()
                with self.assertRaises(SystemExit):main()
                self.assertEqual(output.read_bytes(),before)
                output.unlink();tool.write_bytes(b'changed reader\n')
                with self.assertRaisesRegex(ValueError,'frozen observer'):main()
                self.assertFalse(output.exists());tool.write_bytes(b'old reader\n')
                reader.return_value=dict(original,pass_=True)
                with self.assertRaisesRegex(ValueError,'replay differs'):main()
                self.assertFalse(output.exists())
                reader.return_value=dict(original,boards={})
                (root/'control-result.json').write_text(json.dumps(reader.return_value))
                with self.assertRaisesRegex(ValueError,'two original board'):main()
                self.assertFalse(output.exists())

    def test_incomplete_boot_keeps_original_failure_with_unknown_source_extent(self):
        from source_distribution_evidence import main
        policy=dict(pcm_source_distribution_version=1,pcm_body_restart_version=1,
            pcm_relay_source_version=1,pcm_post_phase_version=1,pcm_source_job_version=2)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);output=root/'derived.json'
            original={'pass':False,'boards':{
                'A':dict(node=1,observation_pass=False,error='one PCM/control boot required after reset'),
                'B':dict(node=2,observation_pass=False,error='exact immutable first TX/RX captures required',
                    selection=dict(selected_sha256='retained'))}}
            # Exercise the subprocess path with an immutable fixture reader.
            tool=root/'service_timing_evidence.py'
            tool.write_text('def periodic_body_capture(folder):\n    return '+repr(original)+'\n')
            manifest=dict(periodic_observer_tools={tool.name:hashlib.sha256(tool.read_bytes()).hexdigest()},
                expected_boards={s:dict(policy,build='fixture',image_sha256='0'*64) for s in ('A','B')})
            (root/'campaign.json').write_text(json.dumps(manifest))
            (root/'control-result.json').write_text(json.dumps(original))
            argv=['source_distribution_evidence',str(root),'--output',str(output),'--replay-current',
                  '--rx-expiry','--tx-expiry','--budget-partition','--preclaim','--body-preparation']
            with patch('sys.argv',argv),patch('service_timing_evidence.periodic_body_capture',return_value=original):
                self.assertEqual(main(),1)
            report=json.loads(output.read_text())
            self.assertTrue(report['original_observer_replay_identical'])
            self.assertFalse(report['original_quality_pass'])
            self.assertFalse(report['observation_pass'])
            self.assertIsNone(report['boards']['A']['source_actual_spans_us'])
            self.assertEqual(report['boards']['B']['selection']['selected_sha256'],'retained')
            self.assertEqual(report['boards']['B']['observer_error'],original['boards']['B']['error'])
            self.assertEqual(report['boards']['B']['critical_path']['records'],[])

    def test_preclaim_keeps_fault_with_formal_reader_but_without_stop_owner(self):
        from source_distribution_evidence import main

        policy=dict(pcm_source_distribution_version=1,pcm_body_restart_version=1,
            pcm_relay_source_version=1,pcm_post_phase_version=1,pcm_source_job_version=2)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);output=root/'derived.json';build=root/'build';build.mkdir()
            build_raw=b'{}\n'
            (build/'manifest.json').write_bytes(build_raw)
            selection=dict(selected_sha256='fault-epoch')
            timing=self.fixture()
            timing['source_flush']=dict(observation_pass=False,error='missing STOP owner')
            original={'pass':False,'boards':{
                'A':dict(node=1,observation_pass=False,error='more than one boot'),
                'B':dict(node=2,role=0,selection=selection,checks={},timing=timing,
                    build_manifest_sha256=hashlib.sha256(build_raw).hexdigest(),
                    formal=dict(observation_pass=False,streams=[],source_core_dispatch=dict(selected=True)))}}
            tool=root/'service_timing_evidence.py'
            tool.write_text('def periodic_body_capture(folder):\n    return '+repr(original)+'\n')
            manifest=dict(periodic_observer_tools={tool.name:hashlib.sha256(tool.read_bytes()).hexdigest()},
                expected_boards={s:dict(policy,build=str(build),image_sha256='0'*64) for s in ('A','B')})
            (root/'campaign.json').write_text(json.dumps(manifest))
            (root/'control-result.json').write_text(json.dumps(original))
            argv=['source_distribution_evidence',str(root),'--output',str(output),'--replay-current','--preclaim']
            with patch('sys.argv',argv),patch('service_timing_evidence.periodic_body_capture',return_value=original),\
                 patch('secure_pcm_evidence.campaign_boot_epoch',return_value=(b'',selection)),\
                 patch('relay_source_evidence.arm_observation') as arm:
                self.assertEqual(main(),1)
                arm.assert_not_called()
            report=json.loads(output.read_text())
            self.assertTrue(report['original_observer_replay_identical'])
            self.assertFalse(report['original_quality_pass'])
            self.assertFalse(report['observation_pass'])
            board=report['boards']['B']
            self.assertIsNone(board['source_actual_spans_us'])
            self.assertFalse(board['preclaim']['observation_pass'])
            self.assertEqual(board['preclaim']['records'],[])




class PreclaimTests(unittest.TestCase):
    def fixture(self,cutoff=1059):
        stages=dict(due=900,generation_complete=950,Host_entry=990,flush_entry=1020,
                    session_refresh_done=1030,SDU_claim_before=1070,SDU_claim_after=1072,TX_drain_return=1300)
        points=list(stages.items())
        source=dict(parent=2,generation=8,source_index=3,ticket=22,post=50,outcome='rejected',result=-8,
                    original_collection=dict(assigned=1,target=72,opening_us=800,cutoff_us=cutoff),
                    intervals=[dict(begin=a,end=b,begin_us=x,end_us=y) for (a,x),(b,y) in zip(points,points[1:])])
        identity=dict(parent=source['parent'],generation=source['generation'],ticket=source['ticket'],post=source['post'])
        d=dict(record=dict(identity,source_index=3,dispatch_us=1050),core=dict(backend_us=1030,entry_us=1040,return_us=1300))
        a=dict(record=dict(identity,index=3,timer_due_us=900,timer_token=9,begin_us=901,return_us=904),
               arm_complete=True,release=dict(fired_us=924),classification='ARM_BEGAN_AT_OR_AFTER_DUE')
        return dict(observation_pass=True,records=[source]),dict(observation_pass=True,selected=True,records=[d]),dict(observation_pass=True,samples=[a])

    def test_same_ticket_clock_points_localize_the_first_late_interval(self):
        for cutoff,previous,late in ((1059,'core_dispatch','SDU_claim_before'),
                (1070,'SDU_claim_before','SDU_claim_after'),(980,'generation_complete','Host_entry'),(899,None,'due')):
            result=preclaim_observation(*self.fixture(cutoff))
            self.assertTrue(result['observation_pass'],result)
            row=result['records'][0]
            self.assertEqual(row['first_late_interval'],dict(previous=previous,first_late=late))
            self.assertEqual(row['timer']['classification'],'ARM_BEGAN_AT_OR_AFTER_DUE')
            self.assertEqual(row['remaining_us']['SDU_claim_after'],cutoff-1072)
            self.assertFalse(result['full_population'])
            self.assertFalse(result['causation_proven'])

    def test_equal_cutoff_stays_eligible_and_missing_window_or_arm_is_unknown(self):
        path,dispatch,arm=self.fixture(1072)
        arm['samples'][0]['arm_complete']=False
        row=preclaim_observation(path,dispatch,arm)['records'][0]
        self.assertEqual(row['receipt_status'],'AT_OR_BEFORE_CUTOFF')
        self.assertIsNone(row['timer'])
        path['records'][0]['original_collection']['assigned']=0
        row=preclaim_observation(path,dispatch,arm)['records'][0]
        self.assertEqual(row['receipt_status'],'UNKNOWN_NO_ASSIGNED_WINDOW')
        self.assertIsNone(row['remaining_us'])
        self.assertIsNone(row['first_late_interval'])

    def test_stale_misattributed_and_impossible_points_fail_closed(self):
        for role,section,field,bad in ((1,'record','source_index',4),(1,'record','post',49),
                (1,'record','generation',7),(1,'record','dispatch_us',1073),
                (1,'core','backend_us',1031),(1,'core','return_us',1301),
                (2,'record','timer_due_us',910),(2,'release','fired_us',951),(2,'record','index',4)):
            fixture=self.fixture()
            fixture[role]['records' if role==1 else 'samples'][0][section][field]=bad
            self.assertFalse(preclaim_observation(*fixture)['observation_pass'])
        path,d,a=self.fixture()
        path['records'][0]['result']=0
        self.assertFalse(preclaim_observation(path,d,a)['observation_pass'])
        path,d,a=self.fixture()
        d['records'].append(d['records'][0])
        self.assertFalse(preclaim_observation(path,d,a)['observation_pass'])


    def test_instrumented_security_crossing_uses_captured_boundaries(self):
        from source_distribution_evidence import preclaim_trace_observation,PRECLAIM_STAMPS
        path,dispatch,arm=self.fixture()
        dispatch['records'][0]['record'].update(index=1,slot=0)
        row=dict(version=1,**{k:dispatch['records'][0]['record'][k] for k in
            ('index','slot','parent','generation','source_index','ticket','post')},used=5,invalid=0,irq=0)
        row.update(zip(PRECLAIM_STAMPS,(1051,1053,1063,1066,1068)))
        def parse(r):
            raw=('[AUDIOPCM] CYCLE_PRECLAIM '+' '.join(f'{k}={v}' for k,v in r.items())+'\n').encode()
            return preclaim_trace_observation(raw,dispatch,1)
        trace=parse(row)
        self.assertTrue(trace['observation_pass'],trace)
        result=preclaim_observation(path,dispatch,arm,trace)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['records'][0]['first_late_interval'],dict(previous='security_enter',first_late='security_leave'))
        self.assertFalse(parse(dict(row,ticket=23))['observation_pass'])
        self.assertFalse(parse(dict(row,invalid=1))['observation_pass'])
        self.assertFalse(parse(dict(row,origin_us=1049))['observation_pass'])
        self.assertFalse(preclaim_observation(path,dispatch,arm,parse(dict(row,update_leave_us=1071)))['observation_pass'])
        trace=parse(dict(row,used=4,update_leave_us=0))
        self.assertTrue(trace['observation_pass'])
        self.assertEqual(trace['complete_samples'],0)
        self.assertFalse(preclaim_observation(path,dispatch,arm,trace)['observation_pass'])


    def test_scheduler_spans_are_attached_to_the_same_origin_and_may_overlap(self):
        from source_distribution_evidence import preclaim_irq_observation
        _,dispatch,_=self.fixture()
        d=dispatch['records'][0]['record']
        d.update(index=1,slot=0)
        keys=('index','slot','parent','generation','source_index','ticket','post')
        trace=dict(selected=True,observation_pass=True,records=[dict(record=dict(d,origin_us=1070))])
        sample=dict(version=1,**{k:d[k] for k in keys},start=0,end=0,valid=1,begin_us=1051,end_us=1070,
            irq_us=7,away_us=10,calls=1,switches=2,irq_id=47,handler=1200,task=8,
            irq_begin_us=1056,irq_end_us=1063,task_begin_us=1054,task_end_us=1064,irq=0)
        def parse(p,v=1):
            raw=('[AUDIOPCM] CYCLE_PRECLAIM_SCHED '+' '.join(f'{k}={n}' for k,n in p.items())+'\n').encode()
            return preclaim_irq_observation(raw,dispatch,trace,v)
        result=parse(sample)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['complete_samples'],1)
        self.assertEqual(result['records'][0]['accounted_us'],[10,17])
        for fields in (dict(post=51),dict(end_us=1071),dict(away_us=20),dict(calls=0),dict(start=-4),
                       dict(valid=0),dict(irq_begin_us=1050)):
            self.assertFalse(parse(dict(sample,**fields))['observation_pass'])
        self.assertFalse(parse(sample,0)['observation_pass'])

        path,_,arm=self.fixture()
        trace['records'][0]['record'].update(used=5,origin_us=1055,security_enter_us=1056,
            security_leave_us=1057,update_enter_us=1058,update_leave_us=1060)
        receipt_sample=dict(sample,version=2,at_receipt=1,end_us=1075)
        result=parse(receipt_sample,2)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['complete_samples'],1)
        joined=preclaim_observation(path,dispatch,arm,trace,result)
        self.assertTrue(joined['observation_pass'],joined)
        scheduler=joined['records'][0]['scheduler']
        self.assertEqual(scheduler['receipt_to_close_us'],3)
        self.assertEqual(scheduler['maximum_interval_covers_cutoff'],dict(irq=True,task=True))

        early_close=parse(dict(receipt_sample,end_us=1071),2)
        self.assertTrue(early_close['observation_pass'])
        self.assertFalse(preclaim_observation(path,dispatch,arm,trace,early_close)['observation_pass'])
        fallback=parse(dict(receipt_sample,at_receipt=0),2)
        self.assertTrue(fallback['observation_pass'])
        self.assertEqual(fallback['complete_samples'],0)
        self.assertFalse(parse(dict(receipt_sample,at_receipt=2),2)['observation_pass'])
        self.assertFalse(parse(receipt_sample)['observation_pass'])

        handoff_sample=dict(sample,version=3,handoff=1,end_us=1090)
        scheduler=parse(handoff_sample,3)
        self.assertTrue(scheduler['observation_pass'],scheduler)
        self.assertTrue(scheduler['records'][0]['timing_handoff'])
        row=path['records'][0]
        row['intervals'][-1:] = [dict(begin='SDU_claim_after',begin_us=1072,end='clock_observed',end_us=1110),
                                 dict(begin='clock_observed',begin_us=1110,end='TX_drain_return',end_us=1300)]
        for begin in (1090,1091,1089,None):
            row['cost_window']=dict(begin_us=begin) if begin is not None else None
            joined=preclaim_observation(path,dispatch,arm,trace,scheduler)
            self.assertEqual(joined['observation_pass'],begin==1090,joined)
        row['cost_window']=dict(begin_us=1090)
        joined=preclaim_observation(path,dispatch,arm,trace,scheduler)['records'][0]['scheduler']
        self.assertEqual((joined['receipt_to_handoff_us'],joined['handoff_to_clock_us']),(18,20))
        self.assertFalse(parse(dict(handoff_sample,handoff=2),3)['observation_pass'])


class CoreEntryTests(unittest.TestCase):
    def fixture(self):
        from source_distribution_evidence import core_observation
        windows=[dict(parent=7,generation=i+1) for i in range(2)]
        distribution=dict(observation_pass=True,records=[dict(budget=dict(jobs=5)) for _ in windows])
        budgets=[];prefix=[]
        for i in range(2):
            budgets.append(dict(version=1,index=i,parent=7,generation=i+1,result=0,jobs=5,complete=5,partial=0,invalid=0,saturated=0,samples=4,before_sum=500,before_max=100,core_sum=1500,core_max=300,extra_clocks=0,irq=0,scope='backend-return-core-first-clock-TX-return'))
            for j in range(4):prefix.append(dict(version=1,index=i,parent=7,generation=i+1,slot=j,source_index=j,ticket=j+1,post=j+10,result=0,backend_us=1100,entry_us=1200,return_us=1500,irq=0,scope='same-source-post-existing-stamps'))
        return budgets,prefix,windows,distribution
    def encode(self,b,p):
        return ''.join('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in r.items())+'\n' for tag,rs in [('CYCLE_CORE_ENTRY',b),('CYCLE_CORE_PREFIX',p)] for r in rs).encode()
    def observe(self,b,p,w,d,v=1):
        from source_distribution_evidence import core_observation
        return core_observation(self.encode(b,p),w,d,v)
    def test_population_and_version(self):
        b,p,w,d=self.fixture();q=self.observe(b,p,w,d)
        self.assertTrue(q['observation_pass'] and q['complete_population']);self.assertFalse(q['full_acceptance'])
        self.assertEqual([r['unrecorded_prefix'] for r in q['records']],[1,1])
        self.assertFalse(self.observe(b,p,w,d,0)['observation_pass'])
    def test_bad_totals(self):
        for key,value in [('parent',8),('generation',2),('result',-1),('jobs',6),('complete',4),('partial',1),('invalid',1),('saturated',1),('samples',5),('extra_clocks',1),('before_sum',99),('core_max',1600),('scope','CPU'),('before_sum',2**64)]:
            b,p,w,d=self.fixture();b[0][key]=value
            with self.subTest(key=key):self.assertFalse(self.observe(b,p,w,d)['observation_pass'])
    def test_bad_prefix_and_coverage(self):
        for key,value in [('parent',8),('generation',2),('slot',2),('ticket',0),('post',0),('result',-1),('entry_us',1099),('return_us',1199),('scope','RF'),('irq',1),('entry_us',2**64)]:
            b,p,w,d=self.fixture();p[0][key]=value
            with self.subTest(key=key):self.assertFalse(self.observe(b,p,w,d)['observation_pass'])
        b,p,w,d=self.fixture()
        for ps in (p[:-1],p+[p[0]],[p[1],p[0]]+p[2:]):self.assertFalse(self.observe(b,ps,w,d)['observation_pass'])
        d['observation_pass']=False;self.assertFalse(self.observe(b,p,w,d)['observation_pass'])
    def test_partial_poll_never_borrows_old_entry(self):
        b,p,w,d=self.fixture();b[0].update(complete=4,partial=1,before_sum=400,core_sum=1200);p[0].update(result=-2,entry_us=0)
        q=self.observe(b,p,w,d);self.assertTrue(q['observation_pass']);self.assertFalse(q['complete_population'])
        p[0]['entry_us']=1200;self.assertFalse(self.observe(b,p,w,d)['observation_pass'])
    def test_typed_and_paired_policy(self):
        from source_distribution_evidence import core_policy
        b=dict(pcm_source_core_entry_version=1,pcm_source_distribution_version=1,pcm_body_restart_version=1,pcm_relay_source_version=1,pcm_post_phase_version=1,pcm_source_job_version=2,pcm_pre_tx_ingress_version=1,pcm_tx_flush_version=1,pcm_source_flush_version=1)
        self.assertEqual(core_policy(b),1);self.assertEqual(core_policy({}),0)
        for key in b:
            if key=='pcm_source_core_entry_version':continue
            with self.subTest(key=key),self.assertRaises(ValueError):core_policy(dict(b,**{key:0}))
        for v in (True,2,-1,'1',None):
            with self.assertRaises(ValueError):core_policy(dict(b,pcm_source_core_entry_version=v))

class ResidencyBoundsTests(unittest.TestCase):
    def fixture(self,irq=400,away=500):
        return dict(cost_measured=True,cost_window=dict(begin_us=1000,end_us=2000,outer_IRQ_us=irq,
            task_away_us=away,maximum_IRQ=dict(begin_us=1100,end_us=1500),
            maximum_task=dict(begin_us=1400,end_us=1900)))

    def observe(self,r):
        from source_distribution_evidence import residency_bounds
        return residency_bounds(r)

    def test_saved_intersection_narrows_without_adding_marginals_as_disjoint(self):
        r=self.fixture();before=copy.deepcopy(r);q=self.observe(r)
        self.assertEqual(r,before);self.assertTrue(q['available'])
        self.assertEqual(q['intersection_us'],dict(lower=100,upper=100))
        self.assertEqual(q['union_us'],dict(lower=800,upper=800))
        self.assertEqual(q['outside_recorded_IRQ_and_away_us'],dict(lower=200,upper=200))
        self.assertFalse(q['CPU_time_proven']);self.assertTrue(q['recorded_intersection_exact'])

    def test_unsaved_totals_limit_how_much_more_overlap_can_exist(self):
        q=self.observe(self.fixture(450,550));self.assertTrue(q['available'])
        self.assertEqual(q['intersection_us'],dict(lower=100,upper=200))
        self.assertEqual((q['unsaved_IRQ_us'],q['unsaved_other_task_us']),(50,50))
        self.assertEqual(q['outside_recorded_IRQ_and_away_us'],dict(lower=100,upper=200))
        self.assertFalse(q['recorded_intersection_exact'])

    def test_inclusive_sum_can_exceed_scope_without_negative_residual(self):
        r=self.fixture(700,600);r['cost_window']['maximum_IRQ'].update(begin_us=1000,end_us=1700)
        r['cost_window']['maximum_task'].update(begin_us=1400,end_us=2000);q=self.observe(r)
        self.assertTrue(q['available']);self.assertEqual(q['intersection_us'],dict(lower=300,upper=300))
        self.assertEqual(q['outside_recorded_IRQ_and_away_us'],dict(lower=0,upper=0))

    def test_zero_and_unmeasured_are_distinct(self):
        r=self.fixture(0,0)
        for k in ('maximum_IRQ','maximum_task'):r['cost_window'][k]=dict(begin_us=0,end_us=0)
        q=self.observe(r);self.assertTrue(q['available'])
        self.assertEqual(q['outside_recorded_IRQ_and_away_us'],dict(lower=1000,upper=1000))
        q=self.observe(dict(cost_measured=False,cost_window=None));self.assertFalse(q['available'])
        self.assertEqual(q['reason'],'UNMEASURED');self.assertNotIn('window_us',q)

    def test_bad_window_totals_and_maxima_never_mint_a_bound(self):
        for k,v in (('begin_us',0),('end_us',999),('outer_IRQ_us',1001),('task_away_us',-1),
                    ('outer_IRQ_us',True),('task_away_us',2**64)):
            r=self.fixture();r['cost_window'][k]=v
            with self.subTest(key=k):self.assertFalse(self.observe(r)['available'])
        for owner in ('maximum_IRQ','maximum_task'):
            for k,v in (('begin_us',999),('end_us',2001),('end_us',1000),('begin_us',True)):
                r=self.fixture();r['cost_window'][owner][k]=v
                with self.subTest(owner=owner,key=k):self.assertFalse(self.observe(r)['available'])
        r=self.fixture(0,500);self.assertFalse(self.observe(r)['available'])
        r=self.fixture(399,500);self.assertFalse(self.observe(r)['available'])


class BudgetPartitionTests(unittest.TestCase):
    def fixture(self):
        from source_distribution_evidence import core_observation
        b,p,s,w,t=SourceDistributionTests().fixture()
        for row in b:row.update(complete=5,partial=0,total_us=10500)
        for row in p:
            value=(row['phase']+1)*100
            row.update(count=5,sum_us=value*5)
            for j in range(8):row['b'+str(j)]=5 if row['b'+str(j)] else 0
        dist=observation(SourceDistributionTests().encode(b,p,s),w,t,1)
        cb,cp,cw,_=CoreEntryTests().fixture()
        core=core_observation(CoreEntryTests().encode(cb,cp),cw,dist,1)
        self.assertTrue(dist['complete_population'] and core['complete_population'])
        return dict(source_distribution=dist,source_core_entry=core,
            streams=[dict(generation=i+1,generated=5) for i in range(2)])

    def observe(self,f):
        from source_distribution_evidence import budget_partition
        return budget_partition(f)

    def test_exact_sums_do_not_add_marginal_maxima_or_mint_budget_verdict(self):
        f=self.fixture();before=copy.deepcopy(f);q=self.observe(f)
        self.assertEqual(f,before);self.assertTrue(q['observation_pass'])
        self.assertEqual(q['version'],2)
        for r in q['records']:
            self.assertEqual(r['due_to_TX_drain_return_bounds']['sum_us'],dict(lower=7000,upper=7500))
            self.assertEqual(r['TX_drain_return_to_Host_exit_bounds']['sum_us'],dict(lower=3000,upper=3500))
            self.assertEqual(r['sum_us']['flush_before_backend_plus_after_TX_return'],500)
            self.assertNotIn('TX_drain_to_flush_return',r['sum_us'])
            self.assertNotIn('due_to_TX_drain_return',r)
            self.assertEqual(sum(r['sum_us'].values()),r['whole_job']['sum_us'])
        for k in ('joined_extrema_available','per_job_budget_verdict_available','native_publication_proven',
                  'CPU_bound','causation_proven','full_acceptance'):self.assertFalse(q[k])

    def last_flush(self,f):
        prefix=[]
        for p in f['source_core_entry']['records'][1]['prefix']:
            row=dict(p,tx_us=p['return_us'],rx_us=p['return_us']+50,index=p['source_index'])
            prefix.append(dict(record=row,intervals_us=dict(session_refresh=40,
                pre_TX_ingress_and_TX_drain=400,BODY_RX_guard=50,core_fallback_and_return=10),total_us=500))
        return dict(selected=True,observation_pass=True,all_jobs_profiled=True,prefix=prefix,
            record=dict(completed=5,profiled=5,samples=4,omitted=1,parent=7,generation=2,pre_tx_ingress=1,
                        max_backend_us=40,max_tx_us=400,max_rx_us=50,max_tail_us=10))

    def test_flush_absent_unselected_invalid_and_without_pre_tx_ingress(self):
        from source_distribution_evidence import budget_partition
        f=self.fixture()
        bare=dict(selected=False,observation_pass=True)
        self.assertEqual(budget_partition(f,last_flush=bare),self.observe(f))
        for invalid in ({},{'observation_pass':False},dict(bare,record={}),dict(bare,selected=0)):
            self.assertFalse(budget_partition(f,last_flush=invalid)['observation_pass'])
        x=self.last_flush(f)
        expected=budget_partition(f,last_flush=x)
        del x['record']['pre_tx_ingress']
        self.assertFalse(budget_partition(f,last_flush=x)['observation_pass'])
        for a in x['prefix']:
            row=a['intervals_us']
            row['TX_drain']=row.pop('pre_TX_ingress_and_TX_drain')
        self.assertEqual(budget_partition(f,last_flush=x),expected)
        x['prefix'][0]['record']['slot']=False
        self.assertFalse(budget_partition(f,last_flush=x)['observation_pass'])

    def test_split_complementary_intervals_only_on_matching_generation(self):
        from source_distribution_evidence import budget_partition
        f=self.fixture();x=self.last_flush(f)
        a,b=budget_partition(f,last_flush=x)['records']
        self.assertEqual(a['flush_prefix_jobs'],0)
        self.assertEqual(b['flush_prefix_jobs'],4)
        self.assertEqual(a['flush_entry_to_backend_bounds']['sum_us'],dict(lower=0,upper=500))
        self.assertEqual(b['flush_entry_to_backend_bounds']['sum_us'],dict(lower=200,upper=200))
        self.assertEqual(b['TX_drain_to_flush_return_bounds']['sum_us'],dict(lower=300,upper=300))
        self.assertEqual(b['due_to_TX_drain_return_bounds']['mean_us'],dict(lower=1440,upper=1440))
        self.assertEqual(b['TX_drain_return_to_Host_exit_bounds']['mean_us'],dict(lower=660,upper=660))
        # A maximum not in the prefix must be attained at least once.
        x['record']['max_backend_us']=80
        b=budget_partition(f,last_flush=x)['records'][1]
        self.assertEqual(b['flush_entry_to_backend_bounds']['sum_us'],dict(lower=240,upper=240))

    def test_flush_split_does_not_borrow_or_lose_jobs(self):
        from source_distribution_evidence import budget_partition
        f=self.fixture()
        for key,value in [('parent',8),('generation',1),('completed',4),('profiled',4),('samples',3),
                          ('omitted',2),('max_backend_us',39),('max_tx_us',401),('max_rx_us',110),
                          ('max_tail_us',True)]:
            x=self.last_flush(f);x['record'][key]=value
            with self.subTest(key=key):self.assertFalse(budget_partition(f,last_flush=x)['observation_pass'])
        for key in ('ticket','index','post','parent','generation','backend_us','tx_us','rx_us'):
            x=self.last_flush(f);x['prefix'][0]['record'][key]+=1
            with self.subTest(key=key):self.assertFalse(budget_partition(f,last_flush=x)['observation_pass'])
        x=self.last_flush(f);x['prefix'].reverse()
        self.assertFalse(budget_partition(f,last_flush=x)['observation_pass'])

    def test_different_tail_splits_have_the_same_retained_sums(self):
        from source_distribution_evidence import budget_partition
        f=self.fixture();d=f['source_distribution']['records'][1]
        d['budget']['total_us']-=50
        d['phases'][4].update(sum_us=2450,min_us=450,b2=1,b3=4)
        row=budget_partition(f,last_flush=self.last_flush(f))['records'][1]
        # The fifth job has 50 us left. Both (0,40,10) and (40,10,0)
        # are consistent with the saved refresh, RX and tail maxima.
        self.assertEqual(row['flush_entry_to_backend_bounds']['sum_us'],dict(lower=160,upper=200))
        self.assertEqual(row['TX_drain_to_flush_return_bounds']['sum_us'],dict(lower=250,upper=290))
        self.assertEqual(row['due_to_TX_drain_return_bounds']['sum_us'],dict(lower=7160,upper=7200))
        self.assertEqual(row['TX_drain_return_to_Host_exit_bounds']['sum_us'],dict(lower=3250,upper=3290))

    def test_incomplete_missing_and_failed_original_populations_are_not_estimates(self):
        for owner in ('source_distribution','source_core_entry'):
            for k in ('observation_pass','complete_population'):
                f=self.fixture();f[owner][k]=False
                with self.subTest(owner=owner,key=k):self.assertFalse(self.observe(f)['observation_pass'])
            f=self.fixture();f.pop(owner);self.assertFalse(self.observe(f)['observation_pass'])
            f=self.fixture();f[owner]['records'].pop();self.assertFalse(self.observe(f)['observation_pass'])

    def test_owner_counts_and_order_must_match_for_each_STOP(self):
        for owner in ('source_distribution','source_core_entry'):
            for k,v in (('parent',8),('generation',2),('index',1),('jobs',4),('complete',4),
                        ('parent',True),('jobs',True),('invalid',1),('partial',1),('saturated',1),('irq',1),('result',-3)):
                f=self.fixture();f[owner]['records'][0]['budget'][k]=v
                with self.subTest(owner=owner,key=k,value=v):self.assertFalse(self.observe(f)['observation_pass'])
        for k,v in (('generation',2),('generated',4),('generated',True)):
            f=self.fixture();f['streams'][0][k]=v;self.assertFalse(self.observe(f)['observation_pass'])
        f=self.fixture();f['source_core_entry']['records'].reverse();self.assertFalse(self.observe(f)['observation_pass'])

    def test_negative_tail_and_invalid_sums_are_rejected_without_partial_success(self):
        for k,v in (('before_sum',2501),('core_sum',2**64),('before_sum',-1),('core_sum',True),('extra_clocks',1)):
            f=self.fixture();f['source_core_entry']['records'][0]['budget'][k]=v
            with self.subTest(key=k):self.assertFalse(self.observe(f)['observation_pass'])
        for k,v in (('phase',1),('count',4),('sum_us',-1),('sum_us',2**64),('irq',1)):
            f=self.fixture();f['source_distribution']['records'][0]['phases'][0][k]=v
            with self.subTest(key=k):self.assertFalse(self.observe(f)['observation_pass'])
        f=self.fixture();f['source_distribution']['records'][0]['budget']['total_us']+=1
        self.assertFalse(self.observe(f)['observation_pass'])
        f=self.fixture();f['source_distribution']['records'][1]['phases'].pop()
        q=self.observe(f);self.assertFalse(q['observation_pass']);self.assertFalse(q['full_population'])
        self.assertEqual(len(q['records']),1)  # first scope retained as data,never whole-proof

    def test_explicit_CLI_partition_requires_complete_populations_and_keeps_original_FAIL(self):
        from source_distribution_evidence import main
        policy=dict(pcm_source_distribution_version=1,pcm_body_restart_version=1,
            pcm_relay_source_version=1,pcm_post_phase_version=1,pcm_source_job_version=2)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);tool=root/'frozen.py';tool.write_bytes(b'fixed reader fixture\n')
            manifest=dict(periodic_observer_tools={'frozen.py':hashlib.sha256(tool.read_bytes()).hexdigest()},
                expected_boards={s:dict(policy,build='fixture',image_sha256='0'*64) for s in ('A','B')})
            (root/'campaign.json').write_text(json.dumps(manifest))
            original={'pass':False,'boards':{}}
            for i,sn in enumerate(('A','B')):
                f=self.fixture()
                for s in f['streams']:s['actual_source_span_us']=3000000
                original['boards'][sn]=dict(node=i+1,role=i,build_manifest_sha256='1'*64,
                    timing=CriticalSourcePathTests().fixture(),selection={},formal=f)
            for bad in (False,True):
                result=copy.deepcopy(original)
                if bad:result['boards']['B']['formal']['source_core_entry']['complete_population']=False
                (root/'control-result.json').write_text(json.dumps(result));output=root/f'partition-{bad}.json'
                with patch('sys.argv',['source_distribution_evidence',str(root),'--output',str(output),'--budget-partition']),\
                     patch('service_timing_evidence.periodic_body_capture',return_value=result):
                    self.assertEqual(main(),1 if bad else 0)
                q=json.loads(output.read_text());self.assertEqual(q['version'],2)
                self.assertEqual(q['observation_pass'],not bad);self.assertFalse(q['original_quality_pass'])
                self.assertEqual(q['new_hardware_rounds'],0);self.assertFalse(q['full_acceptance'])


class CoreDispatchTests(unittest.TestCase):
    def fixture(self):
        from source_distribution_evidence import core_observation
        b,p,w,d=CoreEntryTests().fixture();core=core_observation(CoreEntryTests().encode(b,p),w,d,1)
        rows=[dict(version=1,**{k:q[k] for k in ('index','parent','generation','slot','source_index','ticket','post')},
            dispatch_us=1300,extra_clocks=0,scope='existing-core-dispatch-before-backend',irq=0) for q in p]
        return rows,core
    def encoded(self,rows):
        return ''.join('[AUDIOPCM] CYCLE_CORE_DISPATCH '+' '.join(f'{k}={v}' for k,v in q.items())+'\n' for q in rows).encode()
    def test_exact_prefix_and_legacy_absence(self):
        from source_distribution_evidence import dispatch_observation
        rows,core=self.fixture();raw=self.encoded(rows);q=dispatch_observation(raw,core,1)
        self.assertTrue(q['observation_pass']);self.assertEqual(len(q['records']),8)
        self.assertEqual(q['records'][0]['core_entry_to_dispatch_us'],100)
        self.assertEqual(q['records'][0]['dispatch_to_core_return_us'],200)
        self.assertFalse(q['full_population'] or q['CPU_bound'] or q['full_acceptance'])
        self.assertTrue(dispatch_observation(b'',None,0)['observation_pass'])
        self.assertFalse(dispatch_observation(raw,core,0)['observation_pass'])
    def test_no_wrong_owner_order_missing_or_unbracketed_point(self):
        from source_distribution_evidence import dispatch_observation
        for key,value in (('parent',8),('generation',2),('ticket',9),('post',11),('slot',1),
                          ('source_index',1),('dispatch_us',0),('dispatch_us',1199),('dispatch_us',1501),
                          ('dispatch_us',True),('extra_clocks',1),('irq',1),('scope','CPU')):
            rows,core=self.fixture();rows[0][key]=value
            with self.subTest(key=key,value=value):self.assertFalse(dispatch_observation(self.encoded(rows),core,1)['observation_pass'])
        rows,core=self.fixture()
        for changed in (rows[:-1],rows+rows[:1],[rows[1],rows[0]]+rows[2:]):
            self.assertFalse(dispatch_observation(self.encoded(changed),core,1)['observation_pass'])
        core['complete_population']=False
        self.assertFalse(dispatch_observation(self.encoded(rows),core,1)['observation_pass'])
    def test_actual_CLI_and_component_constraints(self):
        import sys,os,subprocess,contextlib,io
        import build_audio
        from unittest.mock import patch
        args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        arguments=['--control-node','1',*[x for x in args if x!='--pcm-stop-cancel'],'--pcm-normal-stop','--pcm-source-slack','--native-cancel-source','--pcm-fault-live','--native-event-source','--pcm-rx-wake-drain','--pcm-core-dispatch']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','model',*arguments]):
            with self.assertRaises(Reached):build_audio.main()
        for missing in ('--pcm-normal-stop','--native-event-source','--native-cancel-source','--pcm-pre-tx-ingress'):
            with patch.object(sys,'argv',['build','bad',*[v for v in arguments if v!=missing]]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
        text=(Path(__file__).resolve().parents[2]/'src/application/ws63/ws63_audio/component.cmake').read_text()
        code=text[text.index('# Observation only: the core lends'):]
        required=('WS63_AUDIO_PCM_CORE_DISPATCH','WS63_AUDIO_PCM_BODY_PERIODIC','WS63_AUDIO_PCM_RELAY_SOURCE','WS63_AUDIO_PCM_POST_PHASES','WS63_AUDIO_PCM_PRE_TX_INGRESS','WS63_AUDIO_PCM_NORMAL_STOP','WS63_AUDIO_NATIVE_EVENT_SOURCE','WS63_AUDIO_NATIVE_CANCEL_SOURCE')
        clean={k:v for k,v in os.environ.items() if not k.startswith('WS63_AUDIO_')}
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'guard.cmake';f.write_text('set(SOURCES "")\n'+code)
            for missing in (None,*required[1:]):
                env=dict(clean,**dict.fromkeys(required,'1'))
                if missing:env[missing]='0'
                result=subprocess.run(['cmake','-P',str(f)],env=env,capture_output=True)
                self.assertEqual(result.returncode==0,missing is None,(missing,result.stderr))

    def test_policy_and_paired_guard(self):
        from source_distribution_evidence import dispatch_policy
        from test_rx_wake_drain import build
        a,b=(dict(build(n),pcm_core_dispatch_version=1,pcm_source_core_entry_version=1,
                  pcm_source_distribution_version=1) for n in (1,2))
        self.assertEqual(dispatch_policy(a),1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_core_dispatch_version=0)})
        for k in ('pcm_source_core_entry_version','pcm_normal_stop_version','native_event_source_version','native_cancel_source_version'):
            with self.subTest(key=k),self.assertRaises(ValueError):dispatch_policy(dict(a,**{k:0}))
        for v in (True,2,-1,'1'):
            with self.assertRaises(ValueError):dispatch_policy(dict(a,pcm_core_dispatch_version=v))


if __name__=='__main__':unittest.main()
