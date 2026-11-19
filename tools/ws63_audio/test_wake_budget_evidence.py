"""Independent counterexamples; synthetic metadata is not hardware success."""
import unittest
from wake_budget_evidence import wake_observation,rejection_observation,clock_failure_observation,clock_policy_observation,linked_wake_budget,linked_source_jobs,runtime_budget_observation,source_job_observation,rows
from pcm_profile import expected_wire,campaign_profile
from test_service_timing_evidence import selected_build


def line(tag,**fields):return '[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in fields.items())+'\n'


def wake_fixture():
    text=line('WAKE_SCOPE',result=0,version=1,samples=16,seen=200,overflow=184,invalid=0,clock_errors=0,capacity=16,irq=0)
    for i in range(16):
        base=1000000+i*10000
        fields=dict(slot=i,generation=19,token=i+1,post=i+1,state=3,joined=0,due_us=base-10,
            fired_us=base+50,enqueue_begin_us=base+70,enqueue_end_us=base+80,host_enter_us=base+90,host_exit_us=base+250,cancel_us=0,irq=0)
        if i==0:fields.update(host_enter_us=1010090,host_exit_us=1010250)
        if i==1:fields.update(post=1,joined=1,enqueue_begin_us=1000070,enqueue_end_us=1000080)
        if i==2:fields['enqueue_end_us']=base+300
        if i==3:fields.update(state=4,host_enter_us=0,host_exit_us=0,cancel_us=base+100)
        if i==4:fields.update(state=6,post=0,enqueue_begin_us=0,enqueue_end_us=0,host_enter_us=0,host_exit_us=0)
        text+=line('WAKE_SAMPLE',**fields)
    text+=line('RX_R1_SAMPLE',slot=0,generation=7,source_generation=19,epoch=2,group=5,due_us=999990,
        deadline_us=1010300,observed_us=1010200,bytes=0,status=2,irq=0)
    return text.encode()


def reject_fixture(role=0):
    reasons={k:0 for k in 'busy credit queue state expired stale security context argument unsupported data resource other'.split()};reasons['expired']=4
    text=line('SERVICE_TIMING_SCOPE',generation=7,source_generation=19,attempts=300,accepted=296,rejected=4,irq=0)
    text+=line('SERVICE_REJECT_SCOPE',generation=7,source_generation=19,group=0,clock=0,select=4,publish=0,**reasons,samples=4,capacity=4,irq=0)
    text+=line('TX_TARGET_SCOPE',generation=7,waits=2,missed=0,rejected=0,irq=0)
    for i in range(4):
        base=10000000+i*10000;counter=65534+i;group=(10000+counter*80)%2**30
        text+=line('SERVICE_REJECT',slot=i,generation=7,source_generation=19,ticket=i+1,stage=2,flags=3,result=-8,
            current=counter,group_ticks=80,observed_us=base-490,finished_us=base-450,generated_us=base-2500,
            deadline_us=base+97500,target=0,after_us=0,through_us=0,irq=0)
        text+=line('SERVICE_REJECT_CAPTURE',slot=i,generation=7,before_us=base-500,after_us=base-495,
            local=(group+(400 if role else 0)-4)%2**30,remote=(group-4)%2**30,fine=0,irq=0)
        text+=line('SERVICE_REJECT_REFERENCE',slot=i,generation=7,owner=7,sequence=100+i,event=counter%65536,
            remote=group,local=(group+(400 if role else 0))%2**30,fine=0,interval=80,observed_us=base-1000,role=role,irq=0)
    return text.encode(),expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3,margin_mode='first1',service_timing=True)


class WakeBudget(unittest.TestCase):
    def test_raw_clock_exhaustion_requires_exact_owned_attempt(self):
        failure=dict(slot=1,ticket=17,stage=1,raw_result=-8,generated_us=1000,observed_us=1400)
        c=dict(version=1,slot=1,parent=7,generation=19,ticket=17,phase=2,valid=1,time_valid=1,span_over=0,
            result=-8,before_us=1200,after_us=1250,reference=8,latch_valid=1,initial=1140,last=2**31,polls=256,requested=1,irq=0)
        raw=line('SERVICE_CLOCK_FAILURE',**c).encode()
        r=clock_failure_observation(raw,7,19,[failure],1)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['exercised'])
        self.assertEqual(r['samples'][0]['cause'],'LATCH_POLL_BUDGET');self.assertEqual(r['samples'][0]['bracket_us'],50)
        overlap=dict(c,after_us=2201,span_over=1)
        r=clock_failure_observation(line('SERVICE_CLOCK_FAILURE',**overlap).encode(),7,19,[dict(failure,observed_us=3000)],1)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['samples'][0]['span_over'])
        self.assertEqual(r['samples'][0]['cause'],'LATCH_POLL_BUDGET')
        for k,v in (('polls',255),('last',0),('initial',2**31),('requested',0),('result',-7),('ticket',18),
            ('slot',0),('parent',8),('generation',20),('irq',1),('before_us',900),('after_us',1500),('version',2),('valid',0),('time_valid',0)):
            bad=line('SERVICE_CLOCK_FAILURE',**dict(c,**{k:v})).encode()
            self.assertFalse(clock_failure_observation(bad,7,19,[failure],1)['observation_pass'],k)
        self.assertFalse(clock_failure_observation(raw+raw,7,19,[failure],1)['observation_pass'])
        self.assertFalse(clock_failure_observation(b'',7,19,[failure],1)['observation_pass'])
        self.assertFalse(clock_failure_observation(raw,7,19,[failure],0)['observation_pass'])
        for rev in (True,False,-1,2,'1',None):
            self.assertFalse(clock_failure_observation(raw,7,19,[failure],rev)['observation_pass'])

    def test_clock_capture_preserves_other_failure_exits_and_unknown(self):
        f=dict(slot=0,ticket=18,stage=1,raw_result=-8,generated_us=1000,observed_us=4000)
        c=dict(version=1,slot=0,parent=7,generation=19,ticket=18,phase=3,valid=1,time_valid=1,span_over=1,
            result=-8,before_us=1200,after_us=2201,reference=8,latch_valid=1,initial=1140,last=1140,polls=1,requested=1,irq=0)
        for raw_result,change,cause in (
            (-8,{},'ACQUISITION_SPAN'),
            (-7,dict(after_us=1199,time_valid=0,span_over=0),'ACQUISITION_CLOCK_INVALID'),
            (-1,dict(phase=4,after_us=1250,span_over=0),'REFERENCE_PROJECTION'),
            (-4,dict(phase=2,after_us=1250,span_over=0,initial=2**31,last=2**31,polls=0,requested=0),'LATCH_ALREADY_BUSY'),
            (-7,dict(phase=1,after_us=1250,span_over=0,reference=0,latch_valid=0,initial=0,last=0,polls=0,requested=0),'REFERENCE')):
            row=dict(c,**change,result=raw_result);r=clock_failure_observation(line('SERVICE_CLOCK_FAILURE',**row).encode(),7,19,[dict(f,raw_result=raw_result)],1)
            self.assertTrue(r['observation_pass'],r);self.assertEqual(r['samples'][0]['cause'],cause)
        unknown={k:0 for k in c};unknown.update(version=1,slot=0,parent=7,generation=19,ticket=18)
        r=clock_failure_observation(line('SERVICE_CLOCK_FAILURE',**unknown).encode(),7,19,[dict(f,raw_result=-7)],1)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['exercised']);self.assertEqual(r['samples'][0]['cause'],'UNKNOWN')
        self.assertFalse(clock_failure_observation(line('SERVICE_CLOCK_FAILURE',**unknown).encode(),7,19,[f],1)['observation_pass'])
        r=clock_failure_observation(b'',7,19,[],1);self.assertTrue(r['observation_pass']);self.assertFalse(r['exercised'])

    @staticmethod
    def continuation_fixture(stop=2):
        f=dict(slot=0,ticket=17,stage=1,raw_result=-8,generated_us=1000,observed_us=2500)
        c=dict(version=2,slot=0,parent=7,generation=19,ticket=17,phase=2,valid=1,time_valid=1,span_over=0,
            result=-8,before_us=1200,after_us=2200,reference=8,latch_valid=1,initial=1140,last=2**31,polls=300,requested=1,irq=0)
        d=dict(version=1,kind=0,slot=0,parent=7,generation=19,ticket=17,valid=1,stop=stop,
            checked_us=2200,busy256=2**31,checks=45,irq=0)
        if stop==4:c.update(polls=4096,after_us=1250);d.update(checks=3840,checked_us=1240)
        if stop==3:c.update(result=-7,after_us=1250);f['raw_result']=-7;d['checked_us']=1239
        return f,c,d

    def test_deadline_clock_failure_exits_and_counterexamples(self):
        for stop,cause in ((2,'CONTINUATION_TIME_BUDGET'),(3,'CONTINUATION_CLOCK_INVALID_REPORTED'),(4,'CONTINUATION_HARD_LIMIT')):
            f,c,d=self.continuation_fixture(stop)
            raw=(line('SERVICE_CLOCK_FAILURE',**c)+line('SERVICE_CLOCK_CONTINUATION',**d)).encode()
            r=clock_failure_observation(raw,7,19,[f],2)
            self.assertTrue(r['observation_pass'],r);self.assertEqual(r['samples'][0]['cause'],cause)
            self.assertFalse(clock_failure_observation(raw,7,19,[f],1)['observation_pass'])
            for change in (dict(parent=8),dict(generation=20),dict(ticket=18),dict(kind=1),dict(checks=4097),dict(busy256=0),dict(stop=5)):
                bad=(line('SERVICE_CLOCK_FAILURE',**c)+line('SERVICE_CLOCK_CONTINUATION',**dict(d,**change))).encode()
                self.assertFalse(clock_failure_observation(bad,7,19,[f],2)['observation_pass'],change)
            self.assertFalse(clock_failure_observation(raw+line('SERVICE_CLOCK_CONTINUATION',**d).encode(),7,19,[f],2)['observation_pass'])
        f,c,d=self.continuation_fixture()
        bad=(line('SERVICE_CLOCK_FAILURE',**c)+line('SERVICE_CLOCK_CONTINUATION',**dict(d,checked_us=2199))).encode()
        self.assertFalse(clock_failure_observation(bad,7,19,[f],2)['observation_pass'])

    def test_usable_clock_is_not_sdu_publish_or_pcm_success(self):
        _,c,d=self.continuation_fixture()
        c.update(version=1,phase=5,result=0,after_us=1270,polls=257,last=1140)
        d.update(kind=1,stop=1,checked_us=1269,checks=1)
        policy=dict(version=1,parent=7,generation=19,calls=20,continued=2,completed=1,usable=1,
            timed=1,invalid=0,limited=0,samples=1,capacity=4,acquisition_us=1000,initial_polls=256,hard_polls=4096,irq=0)
        scope=dict(clock=1,select=2,publish=7,accepted=10)
        raw=(line('SERVICE_CLOCK_RESCUE',**c)+line('SERVICE_CLOCK_CONTINUATION',**d)+line('SERVICE_CLOCK_POLICY',**policy)).encode()
        r=clock_policy_observation(raw,7,19,scope,1)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['exercised']);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['samples'][0]['bracket_us'],70)
        self.assertFalse(clock_policy_observation(raw,7,19,scope,0)['observation_pass'])
        for bad in (raw.replace(b'checks=1',b'checks=2'),raw.replace(b'checked_us=1269',b'checked_us=2200'),
                    raw.replace(b'after_us=1270',b'after_us=2201'),raw.replace(b'usable=1',b'usable=2'),
                    raw.replace(b'calls=20',b'calls=21'),raw.replace(b'stop=1',b'stop=0'),raw+raw):
            self.assertFalse(clock_policy_observation(bad,7,19,scope,1)['observation_pass'])

    def test_post_ready_read_failure_is_not_timeout_or_usable_clock(self):
        f,c,d=self.continuation_fixture();f['raw_result']=-4
        c.update(version=3,phase=2,result=-4,after_us=1270,polls=257,last=2**31|1177)
        d.update(version=2,stop=5,checked_us=1269,checks=1,ready=1140,post_reads=1)
        raw=(line('SERVICE_CLOCK_FAILURE',**c)+line('SERVICE_CLOCK_CONTINUATION',**d)).encode()
        r=clock_failure_observation(raw,7,19,[f],3)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['samples'][0]['cause'],'CONTINUATION_READOUT_BUSY')
        for change in (dict(post_reads=0),dict(post_reads=2),dict(ready=2**31),dict(version=1),dict(stop=1)):
            bad=(line('SERVICE_CLOCK_FAILURE',**c)+line('SERVICE_CLOCK_CONTINUATION',**dict(d,**change))).encode()
            self.assertFalse(clock_failure_observation(bad,7,19,[f],3)['observation_pass'],change)
        # Ready/readout can succeed but still fail the unchanged final span.
        c.update(phase=3,result=-8,after_us=2201,span_over=1,last=1177);f['raw_result']=-8;d['stop']=1
        raw=(line('SERVICE_CLOCK_FAILURE',**c)+line('SERVICE_CLOCK_CONTINUATION',**d)).encode()
        r=clock_failure_observation(raw,7,19,[f],3)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['samples'][0]['cause'],'ACQUISITION_SPAN')

    def test_final_read_word_and_declared_policy_are_preserved(self):
        _,c,d=self.continuation_fixture()
        c.update(version=1,phase=5,result=0,after_us=1270,polls=257,last=1177)
        d.update(version=2,kind=1,stop=1,checked_us=1269,checks=1,ready=1140,post_reads=1)
        policy=dict(version=2,parent=7,generation=19,calls=20,continued=2,completed=2,usable=1,
            timed=0,invalid=0,limited=0,readout_busy=1,samples=1,capacity=4,acquisition_us=1000,initial_polls=256,hard_polls=4096,irq=0)
        scope=dict(clock=1,select=2,publish=7,accepted=10)
        raw=(line('SERVICE_CLOCK_RESCUE',**c)+line('SERVICE_CLOCK_CONTINUATION',**d)+line('SERVICE_CLOCK_POLICY',**policy)).encode()
        r=clock_policy_observation(raw,7,19,scope,2)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['samples'][0]['ready_word'],1140)
        self.assertEqual(r['samples'][0]['final_word'],1177);self.assertEqual(r['samples'][0]['coarse_delta_ticks'],37)
        self.assertTrue(r['samples'][0]['changed']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(clock_policy_observation(raw,7,19,scope,1)['observation_pass'])
        for bad in (raw.replace(b'post_reads=1',b'post_reads=0'),raw.replace(b'ready=1140',b'ready=2147483648'),
                    raw.replace(b'readout_busy=1',b'readout_busy=3')):
            self.assertFalse(clock_policy_observation(bad,7,19,scope,2)['observation_pass'])

    @staticmethod
    def source_jobs_fixture(later_overrun=False,failed_first=False,role=0):
        raw,wire=WakeBudget.runtime_fixture(source_budget=True,role=role)
        schedules=rows(raw,'SOURCE_SCHEDULE','slot generation ticket index scheduled_us generated_us deadline_us irq')
        text=line('SOURCE_TIMING',attempts=300,irq=0)
        text+=line('END',submitted=299 if failed_first else 300,rejected=int(failed_first),irq=0)
        text+=line('SOURCE_JOB_SCOPE',result=0,version=1,parent=7,generation=19,budget_us=3000,
            marks=300,completed=300,overrun=int(later_overrun),rejected=0,clock_errors=0,samples=4,saturated=0,
            setup_result=0,max_job_us=3500 if later_overrun else 2500,max_callback_us=3436 if later_overrun else 2436,capacity=4,irq=0)
        for i,s in enumerate(schedules):
            result=-5 if failed_first and i==0 else 0
            text+=line('SOURCE_JOB_SAMPLE',slot=i,parent=7,generation=19,index=s['index'],ticket=0 if result else s['ticket'],
                post=70+i,due_us=s['scheduled_us'],generated_us=s['generated_us'],host_enter_us=s['scheduled_us']+64,
                host_exit_us=s['scheduled_us']+2500,valid=1,result=result,irq=0)
            if result:text+=line('SOURCE_REJECT',slot=0,generation=19,index=s['index'],due_us=s['scheduled_us'],generated_us=s['generated_us'],result=result,irq=0)
        return raw+text.encode(),wire

    def test_actual_source_post_does_not_need_same_due_irq(self):
        raw,_=self.source_jobs_fixture()
        # No deadline rows: this could be ordinary or retirement-triggered Host
        # work. Ownership is direct, never guessed from adjacent/future IRQs.
        raw=b'\n'.join(l for l in raw.splitlines() if b' WAKE_' not in l)+b'\n'
        r=source_job_observation(raw,7,19)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['observed_jobs_within_declared_budget'])
        self.assertEqual([s['post'] for s in r['samples']],[70,71,72,73])
        self.assertEqual([s['planned_to_host_return_us'] for s in r['samples']],[2500]*4)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])

    def test_actual_source_aggregate_late_after_raw_capacity_is_failure_of_budget(self):
        raw,_=self.source_jobs_fixture(later_overrun=True);r=source_job_observation(raw,7,19)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['observed_jobs_within_declared_budget'])
        self.assertEqual(r['record']['completed'],300);self.assertEqual(r['record']['overrun'],1)
        self.assertTrue(all(s['planned_to_host_return_us']==2500 for s in r['samples']))

    def test_failed_submit_remains_a_measured_source_job(self):
        raw,_=self.source_jobs_fixture(failed_first=True);r=source_job_observation(raw,7,19)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual((r['samples'][0]['result'],r['samples'][0]['ticket']),(-5,0))

    def test_direct_source_bad_owner_time_identity_totals_and_censored_overrun(self):
        raw,_=self.source_jobs_fixture()
        changes=[(b'version=1 parent=7 generation=19',b'version=1 parent=8 generation=19'),
            (b'marks=300 completed=300',b'marks=300 completed=299'),
            (b'attempts=300',b'attempts=301'),(b'rejected=0 clock_errors=0',b'rejected=1 clock_errors=0'),
            (b'valid=1 result=0',b'valid=0 result=0'),(b'post=71',b'post=70'),
            (b'ticket=1 post=70',b'ticket=2 post=70'),(b'host_exit_us=9996756',b'host_exit_us=9994256'),
            (b'max_job_us=2500',b'max_job_us=2400'),(b'overrun=0',b'overrun=1'),
            (b'max_callback_us=2436 capacity=4 irq=0',b'max_callback_us=2436 capacity=4 irq=1')]
        prefix,tail=raw.split(b'[AUDIOPCM] SOURCE_TIMING ',1)
        for old,new in changes:
            self.assertIn(old,tail)
            bad=prefix+b'[AUDIOPCM] SOURCE_TIMING '+tail.replace(old,new,1)
            self.assertFalse(source_job_observation(bad,7,19)['observation_pass'],old)
        row=next(l for l in raw.splitlines(keepends=True) if b' SOURCE_JOB_SAMPLE slot=0 ' in l)
        for bad in (raw+row,raw.replace(row,b'')):
            self.assertFalse(source_job_observation(bad,7,19)['observation_pass'])

    def test_source_job_build_requires_matching_typed_explicit_phase_policy(self):
        from pcm_profile import service_timing_policy
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for other in (dict(b,pcm_source_jobs_audit=False),dict(b,pcm_source_jobs_audit=1),
            dict(b,pcm_source_budget_experiment=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':other})

    def test_actual_job_link_requires_real_bracket_and_no_active_print(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000  {op} {arg}\n' for i,(op,arg) in enumerate(calls))+'\n'
        assembly=fn('execute',[('jal','ra,800 <source_host_enter>'),('jalr','s0'),('jal','ra,900 <source_host_leave>')])
        assembly+=fn('pcm_endpoint_poll_owned',[('jal','ra,1000 <ws63_native_work_source_mark>')])
        assembly+=fn('event',[('jal','ra,1100 <ws63_native_work_source_scope>')])
        assembly+=fn('source_job_report',[('jal','ra,1200 <ws63_native_work_source_read>')])
        assembly+=fn('service_timing_report',[('jal','ra,1300 <source_job_report>')])
        for name in ('source_host_enter','source_host_leave'):assembly+=fn(name,[('jal','ra,1400 <trace_clock>')])
        for name in ('ws63_native_work_source_mark','ws63_native_work_source_scope'):assembly+=fn(name,[('ret','')])
        self.assertTrue(all(linked_source_jobs(assembly)['checks'].values()))
        for bad in (assembly.replace('800 <source_host_enter>','800 <missing>'),
            assembly.replace('1400 <trace_clock>','1400 <osal_printk>',1)):
            with self.assertRaises(ValueError):linked_source_jobs(bad)

    @staticmethod
    def runtime_fixture(role=0,joined=False,source_budget=False,source_job_us=2500):
        from test_service_timing_evidence import fixture,source_budget_fixture
        raw,wire=(source_budget_fixture if source_budget else fixture)(role)
        # Independently chosen callback intervals: source index1 occupies the
        # same Host across RX group65534's due time. This is LOCAL scheduling,
        # not identity between that source ticket and that received SDU.
        import re
        for tag,extra in [('RX_R1_SAMPLE',300),('SAMPLE',400)]:
            key=b'observed_us=' if tag=='RX_R1_SAMPLE' else b'capture_us='
            old_extra=40 if tag=='RX_R1_SAMPLE' else 100
            raw=re.sub(rb'(\[AUDIOPCM\] '+tag.encode()+rb' [^\n]*?'+key+rb')(\d+)',
                lambda m:m[1]+str(int(m[2])-old_extra+extra).encode(),raw)
        source=rows(raw,'SOURCE_SCHEDULE','slot generation ticket index scheduled_us generated_us deadline_us irq')
        rx=rows(raw,'RX_R1_SAMPLE','slot generation source_generation epoch group due_us deadline_us observed_us bytes status irq')
        points=[]
        for s in source:
            t=s['scheduled_us'];points.append(dict(due=t,fire=t+20,begin=t+30,end=t+40,enter=t+70,
                leave=t+(source_job_us if source_budget else 1800)))
        for r in rx:
            t=r['due_us'];points.append(dict(due=t,fire=t+25,begin=t+200,end=t+210,enter=t+250,leave=t+350))
        for i in range(8):
            t=10100000+i*10000;points.append(dict(due=t,fire=t+20,begin=t+30,end=t+40,enter=t+70,leave=t+90))
        if joined:
            points.pop();p=dict(points[1]);p.update(due=p['due']+5,fire=p['fire']+10,post=2,joined=1);points.append(p)
        text=line('WAKE_SCOPE',result=0,version=1,samples=16,seen=200,overflow=184,invalid=0,clock_errors=0,capacity=16,irq=0)
        for i,p in enumerate(sorted(points,key=lambda v:v['fire'])):
            text+=line('WAKE_SAMPLE',slot=i,generation=19,token=i+1,post=p.get('post',i+1),state=3,joined=p.get('joined',0),
                due_us=p['due'],fired_us=p['fire'],enqueue_begin_us=p['begin'],enqueue_end_us=p['end'],
                host_enter_us=p['enter'],host_exit_us=p['leave'],cancel_us=0,irq=0)
        return raw+text.encode(),wire

    def test_runtime_budget_exact_tickets_and_local_callback_intersection(self):
        for role in (0,1):
            raw,wire=self.runtime_fixture(role);r=runtime_budget_observation(raw,7,19,2,role,wire)
            self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
            self.assertFalse(r['physical_bound_verified']);self.assertEqual(r['source_wake_matches'],4)
            self.assertEqual(r['r1_wake_matches'],4)
            first=r['sources'][0]
            self.assertEqual(first['scheduled_to_generated_us'],94)
            self.assertEqual(first['generated_to_public_accept_us'],2)
            self.assertEqual(first['copy_to_publication_us'],[100,107])
            d=r['dispatches'][0];self.assertEqual(d['dispatch_slack_us'],1700)
            self.assertEqual((d['timer_lateness_us'],d['fire_to_host_us'],d['host_to_dispatch_us']),(25,225,50))
            # The literal T capture/reference fixture differs by7us.
            self.assertEqual(d['other_host_callbacks_crossing_due'][0]['carryover_past_due_us'],168 if role else 175)
            self.assertEqual(d['other_host_callbacks_crossing_due'][0]['remaining_after_callback_us'],1832 if role else 1825)

    def test_runtime_missing_exact_wake_never_uses_adjacent_pulse(self):
        raw,wire=self.runtime_fixture()
        changed=raw.replace(b'due_us=9996006 fired_us=',b'due_us=9996007 fired_us=',1)
        self.assertNotEqual(raw,changed)
        r=runtime_budget_observation(changed,7,19,2,0,wire)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['source_wake_matches'],3)
        self.assertIsNone(r['sources'][0]['source_wake_token'])

    def test_runtime_joined_deadlines_do_not_double_count_other_callback(self):
        raw,wire=self.runtime_fixture(joined=True);r=runtime_budget_observation(raw,7,19,2,0,wire)
        self.assertTrue(r['observation_pass'],r)
        other=r['dispatches'][0]['other_host_callbacks_crossing_due']
        self.assertEqual(len(other),1);self.assertEqual(other[0]['tokens'],[2,3])
        self.assertEqual(other[0]['carryover_past_due_us'],175)

    def test_same_due_tokens_keep_one_exact_post_but_never_invent_unique_timer(self):
        import re
        raw,wire=self.runtime_fixture()
        source=rows(raw,'SOURCE_SCHEDULE','scheduled_us')[0]
        rx=rows(raw,'RX_R1_SAMPLE','due_us')[0]
        wake=rows(raw,'WAKE_SAMPLE','slot generation token post state joined due_us fired_us enqueue_begin_us enqueue_end_us host_enter_us host_exit_us cancel_us irq')
        # Reuse an irrelevant row (not its identity) to model an extra firing
        # BEFORE enqueue, with the identical actual callback interval.
        def duplicate(target,old_token):
            original=next(v for v in wake if v['due_us']==target);d=dict(original)
            d.update(slot=old_token-1,token=old_token,fired_us=original['fired_us']+1)
            old=next(l for l in raw.splitlines(keepends=True) if l.startswith(f'[AUDIOPCM] WAKE_SAMPLE slot={old_token-1} '.encode()))
            return old,line('WAKE_SAMPLE',**d).encode(),original
        source_old,source_new,s=duplicate(source['scheduled_us'],15)
        rx_old,rx_new,r=duplicate(rx['due_us'],16)
        changed=raw.replace(source_old,source_new).replace(rx_old,rx_new)
        # Rows must stay in firing/token order; token identity need not be
        # adjacent to a source, and these exact samples are enough for join.
        changed=re.sub(rb'(?m)^\[AUDIOPCM\] WAKE_SAMPLE [^\n]+\n',b'',changed)
        points=[dict(v) for v in wake if v['token'] not in (15,16)]
        for v in (source_new,rx_new):points+=rows(v,'WAKE_SAMPLE','token fired_us')
        points.sort(key=lambda v:v['fired_us'])
        tokens={}
        for i,p in enumerate(points):
            tokens.setdefault(p['due_us'],[]).append(i+1)
            p.update(slot=i,token=i+1);changed+=line('WAKE_SAMPLE',**p).encode()
        result=runtime_budget_observation(changed,7,19,2,0,wire)
        self.assertTrue(result['observation_pass'],result)
        first=result['sources'][0];dispatch=result['dispatches'][0]
        self.assertIsNone(first['source_wake_token']);self.assertEqual(first['source_wake_tokens'],tokens[s['due_us']])
        self.assertEqual(first['source_wake_post'],s['post']);self.assertIsNone(dispatch['token'])
        self.assertIsNone(dispatch['timer_lateness_us']);self.assertIsNone(dispatch['fire_to_host_us'])
        self.assertEqual(len(dispatch['deadline_token_observations']),2)
        self.assertEqual(dispatch['host_to_dispatch_us'],50)
        # One differing post or interval is still a real ambiguity; direct
        # source ownership never licenses accepting a contradictory wake.
        duplicate_token=tokens[s['due_us']][1]
        target=next(l for l in changed.splitlines(keepends=True) if f'token={duplicate_token} '.encode() in l and b' WAKE_SAMPLE ' in l)
        for old,new in ((f'post={s["post"]}'.encode(),b'post=99'),
            (f'host_enter_us={s["host_enter_us"]}'.encode(),f'host_enter_us={s["host_enter_us"]+1}'.encode())):
            self.assertFalse(runtime_budget_observation(changed.replace(target,target.replace(old,new)),7,19,2,0,wire)['observation_pass'])

    def test_declared_source_job_budget_is_checked_against_real_wake_wall_interval(self):
        for duration,within in ((2500,True),(3500,False)):
            raw,wire=self.runtime_fixture(source_budget=True,source_job_us=duration)
            r=runtime_budget_observation(raw,7,19,2,0,wire,True)
            self.assertTrue(r['observation_pass'],r)
            self.assertEqual(r['declared_source_job_observed_prefix_pass'],within)
            self.assertEqual([v['source_job_observed_us'] for v in r['sources']],[duration]*4)
            self.assertFalse(r['physical_bound_verified']);self.assertFalse(r['full_acceptance'])

    def test_runtime_owner_ticket_order_missing_and_duplicate_fail_closed(self):
        raw,wire=self.runtime_fixture()
        for old,new in [(b'accepted_us=9996102',b'accepted_us=9996501'),
            (b'ticket=1 index=0',b'ticket=2 index=0'),(b'epoch=5 group=65534',b'epoch=6 group=65534')]:
            self.assertIn(old,raw)
            self.assertFalse(runtime_budget_observation(raw.replace(old,new,1),7,19,2,0,wire)['observation_pass'],old)
        row=next(r for r in raw.splitlines(keepends=True) if b'SOURCE_SAMPLE slot=0 ' in r)
        for bad in (raw+row,raw.replace(row,b'')):
            self.assertFalse(runtime_budget_observation(bad,7,19,2,0,wire)['observation_pass'])

    def test_runtime_command_pins_campaign_and_selected_bytes_without_changing_verdict(self):
        import contextlib,hashlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import wake_budget_evidence as module
        for damage in ('none','campaign','provenance','geometry','jobs-none','jobs-owner','r1-none','r1-owner'):
            with tempfile.TemporaryDirectory() as tmp:
                run=Path(tmp);expected={};boards={};selected={}
                for role in (0,1):
                    jobs=damage.startswith(('jobs-','r1-'))
                    serial=str(role);raw,wire=self.source_jobs_fixture(role=role) if jobs else self.runtime_fixture(role)
                    if damage=='jobs-owner' and role==1:
                        raw=raw.replace(b'version=1 parent=7 generation=19',b'version=1 parent=8 generation=19')
                    if damage.startswith('r1-'):
                        epoch=rows(raw,'RX_R1_SCOPE','epoch')[0]['epoch']
                        raw+=line('R1_FAILURE_SCOPE',version=1,parent=8 if damage=='r1-owner' and role==1 else 7,
                            generation=19,seen=0,admission_late=0,dispatch_late=0,incomplete=0,samples=0,
                            omitted=0,saturated=0,invalid=0,epochs=2,epoch=epoch,native_epoch=epoch,epoch_seen=0,capacity=4,irq=0).encode()
                    raw+=b'[AUDIOPCM] TX_STARTUP_SCOPE parent=7 generation=19 count=4 irq=0\n'
                    uart=run/(serial+'.uart.bin');uart.write_bytes(raw)
                    selected[serial]=(raw,dict(serial=serial,selected_sha256=hashlib.sha256(raw).hexdigest()))
                    expected[serial]=dict(selected_build(),node=role+1,pcm_wake_budget_audit=True)
                    if jobs:
                        from pcm_profile import service_timing_policy
                        expected[serial].update(pcm_source_jobs_audit=True,pcm_source_budget_experiment=True,
                            pcm_service_timing_policy=service_timing_policy(True))
                    if damage.startswith('r1-'):expected[serial]['pcm_r1_failures_audit']=True
                    boards[serial]=dict(provenance=selected[serial][1],register_observation_pass=True,
                        child=dict(records=dict(child=dict(generation=7,epoch=2))),wire=wire.hex())
                campaign=run/'campaign.json';campaign.write_text(json.dumps(dict(expected_boards=expected)))
                verdict=run/'control-result.json';verdict.write_text('{"pass": false}')
                sha=hashlib.sha256(campaign.read_bytes()).hexdigest()
                if damage=='campaign':sha='0'*64
                if damage=='provenance':boards['0']['provenance']={}
                if damage=='geometry':boards['0']['register_observation_pass']=False
                phy=run/'observation.json';phy.write_text(json.dumps(dict(boards=boards,campaign_sha256=sha)))
                output=io.StringIO()
                def selection(uart,*args):return selected[uart.name.split('.')[0]]
                with patch('sys.argv',['wake_budget_evidence',tmp,'--phy',str(phy)]), \
                    patch('secure_pcm_evidence.campaign_child_epoch',side_effect=selection),contextlib.redirect_stdout(output):
                    code=module.main()
                result=json.loads(output.getvalue())
                passed=damage in ('none','jobs-none','r1-none')
                self.assertEqual(code,0 if passed else 1)
                self.assertEqual(result['observation_pass'],passed);self.assertFalse(result['full_acceptance'])
                if jobs:self.assertIn('direct_source_jobs',result['boards']['0'])
                if damage.startswith('r1-'):self.assertIn('r1_failures',result['boards']['0'])
                self.assertEqual(verdict.read_text(),'{"pass": false}')

    def test_linked_cold_block_paths_follow_jumps_not_address_order(self):
        raw='''00000020 <expired>:
 20: 000000ef jal ra,900 <ws63_native_work_observe_deadline>
 24: 000000ef jal ra,910 <ws63_native_work_notify_deadline>
00000030 <ws63_native_work_observe_deadline>:
 30: 00008067 ret
00000100 <execute>:
 100: 0000006f j 200 <execute+0x100>
 104: 00009002 jalr s2
 108: 0000006f j 220 <execute+0x120>
 200: 000000ef jal ra,800 <trace_clock>
 204: 0000006f j 104 <execute+0x4>
 220: 000000ef jal ra,800 <trace_clock>
 224: 00008067 ret
00000300 <ws63_native_work_kick>:
 300: 000000ef jal ra,800 <trace_clock>
 304: 000000ef jal ra,920 <__wrap_fsm_event_func_external>
 308: 000000ef jal ra,800 <trace_clock>
00000400 <service_wake_report>:
 400: 000000ef jal ra,930 <ws63_native_work_wake_read>
00000500 <service_timing_report>:
 500: 0000006f j 400 <service_wake_report>
'''
        r=linked_wake_budget(raw);self.assertTrue(all(r['checks'].values()));self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['selected_host_paths'],[(0x200,0x104,0x220)])
        shared=raw.replace(' 300: 000000ef jal ra,800 <trace_clock>',
            ' 300: 000000ef jal ra,600 <trace_post_begin>').replace(
            ' 308: 000000ef jal ra,800 <trace_clock>',
            ' 308: 000000ef jal ra,620 <trace_post_end.part.3>')+'''
00000600 <trace_post_begin>:
 600: 000000ef jal ra,800 <trace_clock>
 604: 00008067 ret
00000620 <trace_post_end.part.3>:
 620: 000000ef jal ra,800 <trace_clock>
 624: 00008067 ret
'''
        self.assertEqual(len(linked_wake_budget(shared)['bridge_outlined_clocks']),2)
        for old,new in [('620: 000000ef jal ra,800 <trace_clock>','620: 00009002 jalr s2'),
            (' 624: 00008067 ret',' 624: 000000ef jal ra,900 <dts_malloc>'),
            ('308: 000000ef jal ra,620 <trace_post_end.part.3>','308: 000000ef jal ra,600 <trace_post_begin>')]:
            with self.assertRaises(ValueError):linked_wake_budget(shared.replace(old,new))
        for old,new in [('j 104 <execute+0x4>','j 224 <execute+0x124>'),
            (' 220: 000000ef jal ra,800 <trace_clock>',''),('jalr s2','ret'),
            (' 30: 00008067 ret',' 30: 000000ef jal ra,940 <dts_malloc>'),
            ('930 <ws63_native_work_wake_read>','930 <fake>')]:
            with self.assertRaises(ValueError):linked_wake_budget(raw.replace(old,new))
        outlined=raw.replace(' 200: 000000ef jal ra,800 <trace_clock>',
            ' 200: 000000ef jal s3,260 <execute+0x160>').replace(
            ' 220: 000000ef jal ra,800 <trace_clock>',' 220: 000000ef jal s3,260 <execute+0x160>').replace(
            ' 224: 00008067 ret',' 224: 00008067 ret\n 260: 000000ef jal ra,800 <trace_clock>\n 264: 00008067 jr s3')
        r=linked_wake_budget(outlined)
        self.assertEqual(r['selected_host_paths'],[(0x200,0x104,0x220)])
        self.assertEqual(len(r['host_outlined_clocks']),2)
        for old,new in [('jr s3','jr s2'),('jal s3,260','jal s3,264'),
            ('jal ra,800 <trace_clock>\n 264','jalr s0\n 264')]:
            with self.assertRaises(ValueError):linked_wake_budget(outlined.replace(old,new,1))

    def test_join_and_preemption_not_negative_queue_delay(self):
        r=wake_observation(wake_fixture(),19)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertIsNone(r['samples'][1]['fire_to_enqueue_us'])
        self.assertTrue(r['samples'][2]['host_preempted_enqueue']);self.assertTrue(r['r1_tokens_observed'])
        self.assertEqual(r['r1_matches'][0]['status'],2) # missing, NEVER successful PCM.
        self.assertEqual(r['r1_matches'][0]['tokens'],[1])

    def test_bad_owner_stage_clock_missing_duplicate_and_empty_fail(self):
        raw=wake_fixture()
        for old,new in [(b'overflow=184',b'overflow=183'),(b'generation=19',b'generation=7'),
            (b'token=1 ',b'token=2 '),(b'state=3',b'state=7'),(b'joined=1',b'joined=0'),
            (b'host_enter_us=1010090',b'host_enter_us=1000000'),(b'capacity=16',b'capacity=32'),
            (b'clock_errors=0',b'clock_errors=1'),(b'irq=0',b'irq=1')]:
            self.assertFalse(wake_observation(raw.replace(old,new,1),19)['observation_pass'],old)
        row=next(v for v in raw.splitlines(keepends=True) if b'WAKE_SAMPLE slot=0 ' in v)
        for bad in (raw+row,raw.replace(row,b'',1),b''):
            self.assertFalse(wake_observation(bad,19)['observation_pass'])
        for owner in (0,True,'19'):
            with self.assertRaises(ValueError):wake_observation(raw,owner)

    def test_rejection_nominal_cutoff_recomputed_both_roles(self):
        for role in (0,1):
            raw,wire=reject_fixture(role);r=rejection_observation(raw,7,19,role,wire)
            self.assertTrue(r['observation_pass'],r);self.assertFalse(r['physical_bound_verified']);self.assertFalse(r['full_acceptance'])
            self.assertTrue(all(v['predicted_result']==-8 for v in r['samples']))

    def test_received_sdu_is_not_reassigned_after_clock_wait_both_roles(self):
        from rx_identity_evidence import conditional_task_window
        for role in (0,1):
            raw,wire=reject_fixture(role)
            raw=raw.replace(b'attempts=300 accepted=296',b'attempts=4 accepted=0')
            captures=rows(raw,'SERVICE_REJECT_CAPTURE','slot generation before_us after_us local remote fine irq')
            refs=rows(raw,'SERVICE_REJECT_REFERENCE','slot generation owner sequence event remote local fine interval observed_us role irq')
            parts=[]
            for v in raw.splitlines():
                if b'SERVICE_REJECT ' in v:
                    q=dict(x.split('=') for x in v.decode().split()[2:]);i=int(q['slot']);base=10000000+i*10000
                    v=v.replace(f'observed_us={base-490}'.encode(),f'observed_us={base+6000}'.encode()).replace(
                        f'finished_us={base-450}'.encode(),f'finished_us={base+6040}'.encode())
                parts.append(v)
            raw=b'\n'.join(parts)+b'\n'
            raw+=line('SERVICE_SDU_RECEIPT_SCOPE',version=1,parent=7,stream=19,attempts=4,assigned=4,entry_late=0,
                clock_late=4,accepted=0,rejected=4,accepted_samples=0,rejected_samples=4,omitted=0,capacity=8,
                boundary='controller-adapter-claim',irq=0).encode()
            instant=(int.from_bytes(wire,'little')>>16)&0xffffffff
            for i,(c,r) in enumerate(zip(captures,refs)):
                base=10000000+i*10000;counter=65534+i
                point=conditional_task_window(dict(c,local_tick=c['local'],remote_fine=c['fine']),r,(instant+counter*80)%2**30)
                raw+=line('SERVICE_SDU_RECEIPT',version=1,kind=1,slot=i,parent=7,stream=19,ticket=i+1,
                    before_us=base-2000,after_us=base-1999,observed_us=base+6000,assigned=1,target=counter,
                    opening_us=point['latest_us']-6000,cutoff_us=point['earliest_us']-1000,result=-8,irq=0).encode()
            old=rejection_observation(raw,7,19,role,wire)
            self.assertFalse(old['checks']['select_results_recomputed'])
            new=rejection_observation(raw,7,19,role,wire,receipt_revision=1)
            self.assertTrue(new['observation_pass'],new)
            self.assertTrue(new['records']['sdu_receipt']['all_attempts_recorded'])
            self.assertFalse(new['full_acceptance'])
            self.assertFalse(rejection_observation(raw.replace(b'target=65534',b'target=65535'),7,19,role,wire,receipt_revision=1)['observation_pass'])
            for revision in (True,-1,2):
                with self.assertRaises(ValueError):rejection_observation(raw,7,19,role,wire,receipt_revision=revision)

    def test_clock_acquisition_failure_is_not_sdu_expiry(self):
        for role in (0,1):
            raw,wire=reject_fixture(role);parts=[]
            for row in raw.splitlines():
                if b'SERVICE_REJECT_SCOPE ' in row:
                    row=row.replace(b'clock=0',b'clock=1').replace(b'select=4',b'select=3').replace(b'expired=4',b'expired=3')
                    row+=b' version=1 clock_sample=1'
                if b'SERVICE_REJECT ' in row:
                    row+=b' raw_result=-8'
                    if b'slot=0 ' in row:
                        row=row.replace(b'stage=2',b'stage=1').replace(b'flags=3',b'flags=1').replace(b'result=-8 current=',b'result=-15 current=')
                if (b'SERVICE_REJECT_CAPTURE slot=0 ' in row or b'SERVICE_REJECT_REFERENCE slot=0 ' in row):continue
                parts.append(row)
            raw=b'\n'.join(parts)+b'\n'+line('TX_OUTCOME',completed=0,unconfirmed=296,expired=3,cancelled=0,failed=1,irq=0).encode()
            result=rejection_observation(raw,7,19,role,wire,1)
            self.assertTrue(result['observation_pass'],result)
            self.assertTrue(result['samples'][0]['local_clock_acquisition_timeout'])
            self.assertEqual(result['samples'][0]['raw_result'],-8)
            self.assertEqual(result['samples'][0]['result'],-15)
            self.assertTrue(all(r['predicted_result']==-8 for r in result['samples'][1:]))
            self.assertFalse(result['samples'][0]['public_sdu_deadline_observed'])
            for past in (0,1):
                deadline=str(9999510-past).encode()
                both=raw.replace(b'deadline_us=10097500',b'deadline_us='+deadline,1).replace(b'result=-15 current=',b'result=-8 current=',1)
                both=both.replace(b'clock_sample=1',b'clock_sample=0').replace(b'expired=3',b'expired=4').replace(b'failed=1',b'failed=0')
                r=rejection_observation(both,7,19,role,wire,1)
                self.assertTrue(r['observation_pass'],r)
                self.assertTrue(r['samples'][0]['local_clock_acquisition_timeout'])
                self.assertTrue(r['samples'][0]['public_sdu_deadline_observed'])
            self.assertFalse(rejection_observation(raw,7,19,role,wire,0)['observation_pass'])
            for old,new in ((b'clock_sample=1',b'clock_sample=2'),(b'raw_result=-8',b'raw_result=-7'),
                (b'version=1',b'version=2'),(b'stage=1',b'stage=2'),(b'result=-15 current=',b'result=-8 current='),
                (b'failed=1',b'failed=0'),(b'expired=3 cancelled=',b'expired=2 cancelled=')):
                self.assertIn(old,raw)
                self.assertFalse(rejection_observation(raw.replace(old,new,1),7,19,role,wire,1)['observation_pass'],old)
            for rev in (True,False,2,-1,'1',None):
                with self.assertRaises(ValueError):rejection_observation(raw,7,19,role,wire,rev)

    def test_new_rejection_revision_requires_raw_fields_even_without_clock_error(self):
        raw,wire=reject_fixture()
        self.assertFalse(rejection_observation(raw,7,19,0,wire,1)['observation_pass'])
        rows=[]
        for row in raw.splitlines():
            if b'SERVICE_REJECT_SCOPE ' in row:row+=b' version=1 clock_sample=0'
            if b'SERVICE_REJECT ' in row:row+=b' raw_result=-8'
            rows.append(row)
        new=b'\n'.join(rows)+b'\n'+line('TX_OUTCOME',completed=0,unconfirmed=296,expired=4,cancelled=0,failed=0,irq=0).encode()
        self.assertTrue(rejection_observation(new,7,19,0,wire,1)['observation_pass'])
        self.assertFalse(rejection_observation(new.replace(b'raw_result=-8',b'raw_result=-11',1),7,19,0,wire,1)['observation_pass'])

    def test_rejection_scope_partial_snapshot_or_clock_mismatch_rejected(self):
        raw,wire=reject_fixture()
        for old,new in [(b'expired=4',b'expired=3'),(b'select=4',b'select=3'),(b'flags=3',b'flags=7'),
            (b'target=0',b'target=123'),(b'owner=7',b'owner=8'),(b'source_generation=19',b'source_generation=7'),
            (b'result=-8',b'result=-4'),(b'remote=5252716',b'remote=5252717'),
            (b'finished_us=9999550',b'finished_us=9999400')]:
            self.assertIn(old,raw)
            self.assertFalse(rejection_observation(raw.replace(old,new,1),7,19,0,wire)['observation_pass'],old)
        row=next(v for v in raw.splitlines(keepends=True) if b'SERVICE_REJECT_CAPTURE slot=0 ' in v)
        for bad in (raw+row,raw.replace(row,b'',1),b''):
            self.assertFalse(rejection_observation(bad,7,19,0,wire)['observation_pass'])
        with self.assertRaises(ValueError):rejection_observation(raw,7,True,0,wire)

    def test_manifest_requires_paired_explicit_service_scope(self):
        base=selected_build();b=dict(base,pcm_wake_budget_audit=True)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for bad in (base,dict(b,pcm_wake_budget_audit=1),dict(b,pcm_service_timing_experiment=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':bad})

    def test_campaign_requires_new_witnesses_only_for_explicit_builds(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import phy_evidence
        for enabled,damage,passed in ((False,'missing',True),(True,'good',True),(True,'missing',False)):
            b=dict(selected_build(),pcm_wake_budget_audit=enabled)
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp);(p/'campaign.json').write_text(json.dumps({'expected_boards':{str(role):dict(b,node=role+1) for role in (0,1)}}))
                for role in (0,1):
                    raw,wire=reject_fixture(role);raw+=b'[AUDIOPCM] TX_STARTUP_SCOPE parent=7 generation=19 count=4 irq=0\n'
                    if damage!='missing':raw+=wake_fixture()
                    (p/(str(role)+'.uart.bin')).write_bytes(raw)
                def selected(uart,*args):return uart.read_bytes(),{'reset_offset':0}
                def field(data,role,*args):return dict(register_observation_pass=True,child={'records':{'child':{'generation':7,'epoch':2}}},wire=wire.hex(),pcm1440={'observation_pass':True})
                output=io.StringIO()
                with patch('sys.argv',['phy_evidence',tmp]),patch.object(phy_evidence,'campaign_boot_epoch',side_effect=selected), \
                     patch.object(phy_evidence,'campaign_child_epoch',side_effect=selected),patch.object(phy_evidence,'field_observation',side_effect=field), \
                     patch.object(phy_evidence,'service_timing_observation',return_value={'observation_pass':True}), \
                     patch.object(phy_evidence,'native_tx_origin_observation',return_value={'observation_pass':True}), \
                     patch.object(phy_evidence,'acceptance_observation',return_value={'observation_pass':True}), \
                     patch.object(phy_evidence,'copy_observation',return_value={'observation_pass':True}),contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit) as e:phy_evidence.main()
                result=json.loads(output.getvalue());self.assertEqual(e.exception.code,0 if passed else 1)
                if enabled:self.assertEqual(result['wake_budget_pair_observed'],passed);self.assertTrue(result['rejection_pair_observed'])
                else:self.assertNotIn('wake_budget_pair_observed',result)
                self.assertFalse(result['full_acceptance'])


if __name__=='__main__':unittest.main()
