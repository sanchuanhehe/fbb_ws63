"""Real local partition arithmetic; modeled upstream lifecycle/native parsers.

Independent original UART replay supplies the integration evidence. No device
or radio is used here and observer integrity never grants a quality verdict.
"""
import copy
import unittest
from unittest.mock import patch
from contextlib import ExitStack
from host_failure_evidence import source_prefix_review,_source_prefix_partition
from test_wake_budget_evidence import line
from test_body_restart_evidence import restart_build


def fixture():
    text='[AUDIOCTRL] BOOT node=1\n[AUDIOPCM] BOOT node=1\n'
    windows=[dict(parent=7,generation=1,request_us=1,end_us=90000,period_us=10000),
             dict(parent=7,generation=2,request_us=100000,end_us=150000,period_us=10000)]
    sources=[dict(generation=1,generated=4,first_index=0,last_index=3,first_us=1200,last_us=31200),
             dict(generation=2,generated=4,first_index=0,last_index=3,first_us=101200,last_us=131200)]
    lifecycle=dict(observation_pass=True,timing=dict(records=dict(CYCLE_TIME=windows,CYCLE_SOURCE=sources)),
                   legacy=dict(cycles=[dict(submitted=4,rejected=0),dict(submitted=8,rejected=0)]))
    accepted=dict(observation_pass=True,records=[])
    text+=line('SOURCE_JOB_SCOPE',result=0,version=1,parent=7,generation=2,budget_us=3000,marks=4,completed=4,
        overrun=4,rejected=0,clock_errors=0,samples=4,saturated=0,setup_result=0,max_job_us=4000,max_callback_us=4100,capacity=4,irq=0)
    text+=line('SOURCE_TIMING',attempts=8,irq=0)+line('END',submitted=8,rejected=0,irq=0)
    text+=line('SOURCE_POST_SCOPE',version=1,parent=7,generation=2,attempts=4,submit_returns=4,flush_returns=4,
        invalid=0,max_generation_us=100,max_submit_us=30,max_before_flush_us=60,max_flush_us=1900,irq=0)
    text+=line('SOURCE_FLUSH_SCOPE',version=1,parent=7,generation=2,completed=4,profiled=4,partial=0,invalid=0,
        samples=4,capacity=4,omitted=0,max_backend_us=100,max_tx_us=1000,max_rx_us=600,max_tail_us=200,
        extra_clocks=3,pre_tx_ingress=1,scope='same-source-flush-wall-not-CPU',irq=0)
    text+=line('SOURCE_PHASE_BUDGET',generation=7,source_generation=2,valid=1,source_job_us=3000,handoff_us=500,
        due_us=101000,source_end_us=104000,rx_ready_us=104500,collection_slack_us=2000,receive_slack_us=100,irq=0)
    for i in range(4):
        due=101000+i*10000;ids=dict(slot=i,parent=7,generation=2,post=10+i,index=i,ticket=5+i)
        text+=line('SOURCE_JOB_SAMPLE',**ids,due_us=due,generated_us=due+200,host_enter_us=due-100,
                   host_exit_us=due+4000,valid=1,result=0,irq=0)
        text+=line('SOURCE_POST_SAMPLE',version=1,**ids,mask=7,generation_enter_us=due+100,
            submit_enter_us=due+210,submitted_us=due+240,flush_enter_us=due+300,flush_return_us=due+2200,flush_result=0,irq=0)
        text+=line('SOURCE_FLUSH_SAMPLE',version=1,**ids,steps=3,error=0,backend_us=due+400,tx_us=due+1400,rx_us=due+2000,irq=0)
        accepted['records'].append(dict(ticket=5+i,header=dict(parent=7,generation=2,ticket=5+i,finished_us=due+1300),
            native=dict(generation=7,source_generation=2,ticket=5+i,published_us=due+1100),
            receipt=dict(parent=7,stream=2,ticket=5+i,before_us=due+500,after_us=due+501,cutoff_us=due+5000)))
    return text.encode(),dict(restart_build(),pcm_tx_accept_frontier_version=1),lifecycle,accepted

def relay_fixture():
    from test_rx_controller_clock import candidate
    raw,_,life,accepted=fixture();text=raw.decode().replace('result=0 version=1 parent=7 generation=2 budget_us=','result=0 version=2 parent=7 generation=2 budget_us=')
    text+=line('RELAY_SOURCE_POLICY',version=1,source_job=2,owner='existing-relay-slot',host='native-RX-TX-sink-timer',pool='existing-public-copy',irq=0)
    text+=line('RELAY_JOB_SCOPE',version=1,parent=7,generation=2,max_producer_us=200,max_producer_to_host_us=30,total='due-to-Host-return',host='original-callback',irq=0)
    text+=line('RELAY_SOURCE_SCOPE',version=1,parent=7,generation=2,produced=8,pending=0,deferred_host=0,running=0,saturated=0,owner='existing-relay-slot',scope='endpoint-lifetime',irq=0)
    for i in range(4):
        due=101000+i*10000;text=text.replace('host_enter_us='+str(due-100),'host_enter_us='+str(due+280))
        text+=line('RELAY_JOB_SAMPLE',version=1,slot=i,parent=7,generation=2,post=10+i,index=i,ticket=5+i,producer_enter_us=due+50,producer_exit_us=due+250,irq=0)
    return text.encode(),candidate(1),life,accepted


class SourcePrefixBudget(unittest.TestCase):
    def invoke(self,f):
        raw,m,life,accepted=f
        with ExitStack() as stack:
            stack.enter_context(patch('body_restart_evidence.observation',return_value=copy.deepcopy(life)))
            stack.enter_context(patch('service_timing_evidence.tx_accept_prefix_observation',return_value=copy.deepcopy(accepted)))
            return source_prefix_review(raw,m,7)

    def test_current_stream_counts_preserve_cumulative_and_legacy_FAIL(self):
        r=self.invoke(fixture());self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['current_API_counts'],dict(accepted=4,rejected=0))
        self.assertEqual(r['preserved_job_scope']['overrun'],4)
        self.assertFalse(r['legacy_single_stream']['jobs']['observation_pass'])
        for p in r['prefixes']:
            self.assertEqual(p['due_to_native_publication_us'],1100)
            self.assertEqual(p['due_to_BODY_RX_service_return_us'],2000)
            self.assertEqual(p['due_to_Host_return_us'],4000)
            self.assertEqual(p['native_return_to_Host_return_us'],2700)
            self.assertEqual(sum(p['partition_us'].values()),4000)
            self.assertFalse(p['publication_is_air_result'])
        self.assertFalse(r['quality_pass']);self.assertFalse(r['physical_bound_verified']);self.assertFalse(r['full_acceptance'])

    def test_ticket_join_is_not_zip_or_adjacent_order(self):
        x=fixture();x[3]['records'].reverse();r=self.invoke(x)
        self.assertTrue(r['observation_pass']);self.assertEqual([p['source']['ticket'] for p in r['prefixes']],[5,6,7,8])
        x=fixture();x[3]['records'][0]['ticket']=99
        r=self.invoke(x);self.assertFalse(r['observation_pass']);self.assertFalse(r['all_bounded_sources_joined'])
        self.assertEqual(len(r['unmatched_sources']),1)

    def test_relay_v2_preserves_actual_producer_then_Host_order(self):
        r=self.invoke(relay_fixture());self.assertTrue(r['observation_pass'],r);self.assertEqual(r['owner_semantics_version'],3)
        for p in r['prefixes']:
            self.assertEqual(p['partition_us']['due->producer_enter'],50)
            self.assertEqual(p['partition_us']['producer_exit->Host_enter'],30)
            self.assertEqual(p['points']['Host_enter']-p['points']['generated'],80)
            self.assertEqual(sum(p['partition_us'].values()),4000)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['legacy_single_stream']['jobs']['observation_pass'])
        self.assertEqual(self.invoke(fixture())['owner_semantics_version'],2)

    def test_relay_v2_missing_wrong_generation_or_clock_fails_closed(self):
        x=relay_fixture()
        for a,b in ((b'producer_exit_us=101250',b'producer_exit_us=101281'),
                    (b'producer_enter_us=101050',b'producer_enter_us=101201'),
                    (b'RELAY_JOB_SAMPLE version=1 slot=0 parent=7',b'RELAY_JOB_SAMPLE version=1 slot=0 parent=8'),
                    (b'result=0 version=2 parent=7 generation=2 budget_us=',b'result=0 version=1 parent=7 generation=2 budget_us=')):
            self.assertFalse(self.invoke((x[0].replace(a,b),*copy.deepcopy(x[1:])))['observation_pass'],a)
        row=next(r+b'\n' for r in x[0].splitlines() if b'] RELAY_JOB_SAMPLE ' in r)
        self.assertFalse(self.invoke((x[0].replace(row,b''),*copy.deepcopy(x[1:])))['observation_pass'])

    def test_missing_upstream_scope_receipts_and_counter_deltas_fail_closed(self):
        for case in range(8):
            x=list(fixture())
            if case==0:x[2]['observation_pass']=False
            if case==1:x[3]['observation_pass']=False
            if case==2:x[2]['timing']['records']['CYCLE_TIME'][0]['parent']=8
            if case==3:x[2]['legacy']['cycles'][0]['submitted']=3
            if case==4:x[0]=x[0].replace(b'attempts=8',b'attempts=4')
            if case==5:x[0]=x[0].replace(b'overrun=4',b'overrun=0')
            if case==6:x[0]=x[0].replace(b'version=1 parent=7 generation=2 attempts=4',b'version=2 parent=7 generation=2 attempts=4')
            if case==7:x[0]+=b'[AUDIOPCM] BOOT node=1\n'
            with self.subTest(case=case):self.assertFalse(self.invoke(x)['observation_pass'])

    def test_wrong_owner_clock_shape_duplicates_and_source_axis_fail_closed(self):
        raw,*rest=fixture()
        for a,b in ((b'host_exit_us=105000',b'host_exit_us=105001'),
                    (b'post=10 index=0 ticket=5',b'post=10 index=0 ticket=50'),
                    (b'generation_enter_us=101100',b'generation_enter_us=100999'),
                    (b'due_us=111000',b'due_us=111001')):
            self.assertIn(a,raw)
            with self.subTest(a=a):self.assertFalse(self.invoke((raw.replace(a,b,1),*copy.deepcopy(rest)))['observation_pass'])
        for tag in (b'SOURCE_JOB_SCOPE ',b'SOURCE_POST_SAMPLE ',b'SOURCE_FLUSH_SAMPLE '):
            row=next(r+b'\n' for r in raw.splitlines() if b'] '+tag in r)
            for altered in (raw+row,raw.replace(row,b'',1)):
                self.assertFalse(self.invoke((altered,*copy.deepcopy(rest)))['observation_pass'])
        for case in range(4):
            x=list(fixture());a=x[3]['records'][0]
            if case==0:a['native']['source_generation']=1
            if case==1:a['header']['parent']=8
            if case==2:a['header']['finished_us']=110000
            if case==3:a['receipt']['before_us']=0
            with self.subTest(case=case):self.assertFalse(self.invoke(x)['observation_pass'])


if __name__=='__main__':unittest.main()
