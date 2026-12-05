"""Synthetic failure scenes; host models/metadata never claim hardware pass."""
import unittest
from wake_budget_evidence import r1_failure_observation,linked_r1_failures,post_phase_observation,linked_post_phases,source_job_observation
from test_wake_budget_evidence import line,WakeBudget
import re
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
    def test_held_and_arm_times_require_valid_interval_and_exact_token(self):
        lines=fixture().splitlines(keepends=True)
        for i,text in enumerate(lines):
            if b'] R1_FAILURE_SAMPLE ' in text:
                stamp=b'complete_us=109500 held_us=110012' if b'slot=1 ' in text else b'complete_us=0 held_us=0'
                lines[i]=text.replace(b'irq=0',stamp+b' irq=0')
            elif b'] R1_FAILURE_TIMER ' in text:
                lines[i]=text.replace(b'irq=0',b'arm_origin=2 fire_origin=2 irq=0')
        raw=b''.join(lines)
        result=r1_failure_observation(raw,7,19)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['samples'][1]['held_arm'],
            dict(complete_us=109500,held_us=110012,held_past_target_us=12,
                arm_origin='STREAM',arm_past_held_us=-5012))
        retried=r1_failure_observation(raw.replace(b'arm_origin=2 fire_origin=2',b'arm_origin=6 fire_origin=6'),7,19)
        self.assertTrue(retried['observation_pass'],retried)
        self.assertEqual(retried['samples'][1]['held_arm']['arm_origin'],'RX_RETRY')
        unrelated=raw.replace(b'token=21 active=',b'token=22 active=')
        value=r1_failure_observation(unrelated,7,19)
        self.assertTrue(value['observation_pass'],value)
        self.assertIsNone(value['samples'][1]['held_arm']['arm_origin'])
        self.assertEqual(value['samples'][1]['held_arm']['held_us'],110012)
        for bad in (raw.replace(b'held_us=110012',b'held_us=109499'),
                    raw.replace(b' held_us=110012',b''),
                    raw.replace(b'arm_origin=2 fire_origin=2',b'arm_origin=2 fire_origin=4')):
            self.assertFalse(r1_failure_observation(bad,7,19)['observation_pass'])

    def test_v2_retained_content_and_query_errors_still_are_cutoff_failures(self):
        data=fixture().replace(b'R1_FAILURE_SCOPE version=1',b'R1_FAILURE_SCOPE version=2').replace(
            b'capacity=4 irq=0',b'capacity=4 query_errors=0 epoch_query_errors=0 irq=0')
        lines=data.splitlines(keepends=True)
        for i,line in enumerate(lines):
            if b'R1_FAILURE_SAMPLE slot=1 ' in line:lines[i]=line.replace(b'length=0 status=2',b'length=1440 status=0')
        data=b''.join(lines);r=r1_failure_observation(data,7,19)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['no_recorded_timing_failure'])
        self.assertEqual(r['records']['failures'][1]['status'],0);self.assertFalse(r['full_acceptance'])
        unknown=data.replace(b'dispatch_late=1',b'dispatch_late=0').replace(b'epoch=1 late=1',b'epoch=1 late=0').replace(
            b'query_errors=0 epoch_query_errors=0',b'query_errors=1 epoch_query_errors=1').replace(b'ordinal=1 kind=2',b'ordinal=1 kind=4')
        u=r1_failure_observation(unknown,7,19);self.assertTrue(u['observation_pass'],u)
        self.assertEqual(u['records']['failures'][1]['kind'],4);self.assertFalse(u['no_recorded_timing_failure'])
        for bad in (unknown.replace(b'R1_FAILURE_SCOPE version=2',b'R1_FAILURE_SCOPE version=1'),
                    unknown.replace(b'query_errors=1 epoch_query_errors=1',b'query_errors=2 epoch_query_errors=1'),
                    unknown.replace(b'length=1440 status=0',b'length=1440 status=2'),
                    unknown.replace(b' epoch_query_errors=1',b'')):
            self.assertFalse(r1_failure_observation(bad,7,19)['observation_pass'])

    def test_public_stop_uses_actual_bracket_without_excluding_failed_frames(self):
        raw=fixture()+line('STOP_ACCEPT',version=1,generation=19,token=45,current_generation=21,state=0,active=0,
            before_us=112300,after_us=112300,clock_valid=1,scope='core-lifetime-last-stop',irq=0).encode()
        r=r1_failure_observation(raw,7,19);old=r1_failure_observation(fixture(),7,19)
        self.assertTrue(r['observation_pass']);self.assertEqual(r['record'],old['record']);self.assertEqual(r['records'],old['records'])
        self.assertEqual([s['public_stop_context']['phase'] for s in r['samples']],
            ['BEFORE_PUBLIC_STOP','STOP_BRACKET_BOUNDARY','AFTER_PUBLIC_STOP'])
        self.assertEqual(r['samples'][2]['public_stop_context']['observed_minus_accept_us'],[7800,7800])
        for bad in (raw.replace(b'STOP_ACCEPT version=1 generation=19',b'STOP_ACCEPT version=1 generation=20'),
                    raw.replace(b'after_us=112300 clock_valid=1',b'after_us=112299 clock_valid=0')):
            u=r1_failure_observation(bad,7,19)
            self.assertTrue(all(s['public_stop_context']['phase']=='UNKNOWN' for s in u['samples']))

    @staticmethod
    def source_close(**changes):
        fields=dict(version=1,parent=7,generation=19,generated=2,first_index=0,last_index=1,
            first_us=90000,last_us=100000,stop_observed_us=112300,stop_kind=1,clock_errors=0,irq=0)
        fields.update(changes)
        return line('SOURCE_RUN',**fields).encode()

    def test_local_close_context_never_excludes_a_failed_delivery(self):
        before=r1_failure_observation(fixture(),7,19)
        r=r1_failure_observation(fixture()+self.source_close(),7,19)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual([v['local_source_context']['phase'] for v in r['samples']],
            ['BEFORE_LOCAL_CLOSE','AT_LOCAL_CLOSE','AFTER_LOCAL_CLOSE'])
        self.assertEqual([v['local_source_context']['observed_minus_close_us'] for v in r['samples']],[-12200,0,7800])
        self.assertEqual(r['record'],before['record']);self.assertEqual(r['records'],before['records'])
        self.assertTrue(r['failure_exercised']);self.assertFalse(r['no_recorded_timing_failure'])
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])

    def test_missing_bad_or_other_source_clock_context_stays_unknown(self):
        for extra in (b'',self.source_close(parent=8),self.source_close(generation=20),self.source_close(version=2),
                      self.source_close(clock_errors=1),self.source_close(stop_observed_us=99999),
                      self.source_close(irq=1),self.source_close(first_us=0),self.source_close()+self.source_close()):
            r=r1_failure_observation(fixture()+extra,7,19)
            self.assertTrue(r['observation_pass'],r);self.assertFalse(r['local_source_context']['known'])
            self.assertTrue(all(v['local_source_context']==dict(version=1,phase='UNKNOWN',observed_minus_close_us=None) for v in r['samples']))

    def test_local_close_not_observed_does_not_invent_a_stop(self):
        r=r1_failure_observation(fixture()+self.source_close(stop_observed_us=0,stop_kind=0),7,19)
        self.assertTrue(r['local_source_context']['known'])
        self.assertTrue(all(v['local_source_context']==dict(version=1,phase='CLOSE_NOT_OBSERVED',observed_minus_close_us=None) for v in r['samples']))
        r=r1_failure_observation(fixture()+self.source_close(first_us=105000,last_us=110000),7,19)
        self.assertEqual(r['samples'][0]['local_source_context']['phase'],'BEFORE_FIRST_GENERATION')

    @staticmethod
    def post_fixture():
        raw,_=WakeBudget.source_jobs_fixture()
        raw=b'\n'.join(s for s in raw.splitlines() if not s.startswith(b'[AUDIOPCM] RX_R1_SCOPE '))+b'\n'
        raw=raw.replace(b'max_job_us=2500',b'max_job_us=20000').replace(b'max_callback_us=2436',b'max_callback_us=20000').replace(b'overrun=0',b'overrun=1')
        jobs=source_job_observation(raw,7,19)['records']
        raw+=line('SOURCE_POST_SCOPE',version=1,parent=7,generation=19,attempts=300,submit_returns=300,flush_returns=300,invalid=0,
            max_generation_us=100,max_submit_us=20,max_before_flush_us=30,max_flush_us=30,irq=0).encode()
        for j in jobs:raw+=line('SOURCE_POST_SAMPLE',version=1,slot=j['slot'],parent=7,generation=19,post=j['post'],
            index=j['index'],ticket=j['ticket'],mask=7,generation_enter_us=j['generated_us']-100,submit_enter_us=j['generated_us']+1,
            submitted_us=j['generated_us']+2,flush_enter_us=j['generated_us']+32,flush_return_us=j['generated_us']+62,flush_result=0,irq=0).encode()
        failed=fixture()
        failed=re.sub(rb'(\w+_us)=(\d+)',lambda m:m[1]+b'='+str(int(m[2])+10000000 if int(m[2]) else 0).encode(),failed)
        failed=re.sub(rb'\bpost=(\d+)',lambda m:b'post='+str(int(m[1])+89).encode(),failed)
        failed=re.sub(rb'previous_post=(\d+)',lambda m:b'previous_post='+str(int(m[1])+89).encode(),failed)
        raw+=failed
        identity=dict(parent=7,generation=19,index=20,ticket=66,mask=7,due_us=10099999,generation_enter_us=10100051,
            generated_us=10100060,submit_enter_us=10100065,submitted_us=10100070,flush_enter_us=10100080,flush_return_us=10100090,
            host_enter_us=10100050,submit_result=0,flush_result=0,irq=0)
        raw+=line('R1_SOURCE_POST',version=1,slot=0,post=100,kind=1,source_post=100,host_exit_us=0,valid=0,**identity).encode()
        raw+=line('R1_SOURCE_POST',version=1,slot=1,post=101,kind=2,source_post=100,host_exit_us=10110100,valid=1,**identity).encode()
        raw+=line('R1_SOURCE_POST',version=1,slot=2,post=102,kind=0,source_post=0,
            **{k:0 for k in (*identity,'host_exit_us','valid')}).encode()
        return raw

    def test_same_post_phases_and_exact_returned_predecessor(self):
        raw=self.post_fixture();r=post_phase_observation(raw,7,19)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['prefix'][0]['intervals_us']['generation_us'],100)
        self.assertEqual(r['failures'][0]['flush_to_failure_us'],10)
        self.assertEqual(r['failures'][0]['current_partition']['total_us'],50)
        self.assertEqual(r['failures'][1]['previous_post_overlap_after_target_us'],100)
        self.assertEqual(r['failures'][1]['previous_after_flush_us'],10010)
        self.assertIsNone(r['failures'][2]['intervals_us'])
        self.assertTrue(r['failure_source_observed'])
        # Current snapshot can stop at flush entry. Zero return is UNKNOWN,
        # not a zero-duration flush; the later exact previous post completes it.
        partial=raw.replace(b'mask=7 due_us=10099999',b'mask=3 due_us=10099999',1).replace(b'flush_return_us=10100090',b'flush_return_us=0',1)
        p=post_phase_observation(partial,7,19);self.assertTrue(p['observation_pass'],p)
        self.assertIsNone(p['failures'][0]['intervals_us']['flush_us'])
        for bad in (raw+raw.splitlines(keepends=True)[-1],raw.replace(b'source_post=100',b'source_post=99'),
                    raw.replace(b'invalid=0 max_generation_us',b'invalid=1 max_generation_us'),
                    raw.replace(b'kind=1 source_post=100',b'kind=0 source_post=100'),
                    raw.replace(b'ticket=66',b'ticket=4294967296'),raw.replace(b'flush_return_us=10100090',b'flush_return_us=10100079'),
                    raw.replace(b'submit_returns=300',b'submit_returns=299'),raw.replace(b'max_flush_us=30',b'max_flush_us=29'),
                    raw.replace(b'flush_returns=300',b'flush_returns=3'),
                    raw.replace(b'host_exit_us=10110100',b'host_exit_us=10110101')):
            self.assertFalse(post_phase_observation(bad,7,19)['observation_pass'],bad)
        # A conflicting timestamp for the SAME post must not be accepted just
        # because each separate snapshot has internally ordered timestamps.
        inconsistent=raw.replace(b'generated_us=10100060',b'generated_us=10100061',1)
        self.assertFalse(post_phase_observation(inconsistent,7,19)['observation_pass'])
        first=source_job_observation(raw,7,19)['records'][0]['generated_us']
        outside=raw.replace(f'submitted_us={first+2}'.encode(),f'submitted_us={first+3}'.encode(),1)
        self.assertFalse(post_phase_observation(outside,7,19)['observation_pass'])

    def test_post_phase_link_order_and_no_hidden_dispatch(self):
        edges={'ws63_audio_control_poll':['ws63_native_work_flush_begin','audio_ws63_host_flush_submissions','ws63_native_work_flush_end'],
            'pcm_endpoint_poll_owned':['ws63_native_work_source_inputs','ws63_native_work_source_mark'],
            'ws63_native_work_source_mark':['trace_clock'],'ws63_native_work_source_inputs':[],
            'ws63_native_work_flush_begin':['trace_clock'],'ws63_native_work_flush_end':['trace_clock'],
            'source_phase_finish':[],'source_host_leave':['source_phase_finish'],'ws63_native_work_snapshot':['trace_clock']}
        def assembly(e):
            return ''.join('100 <'+n+'>:\n'+''.join(f' {0x100+i*4:x}: 000000ef jal ra,800 <{v}>\n' for i,v in enumerate(c))+
                f' {0x100+len(c)*4:x}: 8082 ret\n\n' for n,c in e.items())
        self.assertTrue(all(linked_post_phases(assembly(edges))['checks'].values()))
        for n,c in (('ws63_audio_control_poll',list(reversed(edges['ws63_audio_control_poll']))),
                    ('source_phase_finish',['osal_printk']),('ws63_native_work_flush_end',['trace_clock','trace_clock']),
                    ('ws63_native_work_source_inputs',['trace_clock'])):
            with self.assertRaises(ValueError):linked_post_phases(assembly(dict(edges,**{n:c})))

    def test_generation_failure_is_not_a_public_submit_return(self):
        raw=self.post_fixture();j=source_job_observation(raw,7,19)['records'][0];out=[]
        for row in raw.decode().splitlines():
            if row.startswith(('[AUDIOPCM] SOURCE_SAMPLE slot=0 ','[AUDIOPCM] SOURCE_SCHEDULE slot=0 ')):continue
            if row.startswith('[AUDIOPCM] SOURCE_JOB_SAMPLE slot=0 '):row=row.replace('ticket=1 ','ticket=0 ').replace('result=0','result=-1')
            if row.startswith('[AUDIOPCM] SOURCE_POST_SAMPLE version=1 slot=0 '):
                row=row.replace('ticket=1 ','ticket=0 ').replace('mask=7','mask=0')
                row=re.sub(r'\b(submit_enter_us|submitted_us|flush_enter_us|flush_return_us)=\d+',r'\1=0',row)
            row=row.replace('[AUDIOPCM] END submitted=300 rejected=0','[AUDIOPCM] END submitted=299 rejected=1')
            row=row.replace('submit_returns=300 flush_returns=300','submit_returns=299 flush_returns=299')
            out.append(row+'\n')
        raw=''.join(out).encode()+line('SOURCE_REJECT',generation=19,index=0,due_us=j['due_us'],generated_us=j['generated_us'],result=-1,irq=0).encode()
        r=post_phase_observation(raw,7,19);self.assertTrue(r['observation_pass'],r)
        self.assertIsNone(r['prefix'][0]['intervals_us']['submit_us']);self.assertIsNone(r['prefix'][0]['submit_api_upper_us'])
        self.assertEqual(r['record']['attempts']-r['record']['submit_returns'],1)

    def test_post_phase_revision_is_paired_and_requires_failure_ownership(self):
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,pcm_service_timing_policy=service_timing_policy(True),
            pcm_source_jobs_audit=True,pcm_r1_failures_audit=True,pcm_post_phase_version=1)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for v in (True,False,-1,0,2,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_post_phase_version=v)})
        bad=dict(b,pcm_r1_failures_audit=False)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})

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
