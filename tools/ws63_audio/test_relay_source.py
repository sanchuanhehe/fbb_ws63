import re
import unittest
from test_wake_budget_evidence import line
import test_wake_budget_evidence as wake_models
import test_r1_failure_evidence as failure_models
from test_source_handoff import selected
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from wake_budget_evidence import rows,source_job_observation,post_phase_observation


class SourceRelease(unittest.TestCase):
    def test_release_reader_can_be_outlined_after_owner(self):
        from relay_source_evidence import _release_before_copy
        submit='audio_pcm_source_poll_observed'
        read='ra,340 <ws63_native_work_source_release_read>'
        send='ra,380 <'+submit+'>'
        code=[(0x100,'bltu','a5,a4,110 <producer+0x10>'),
              (0x104,'jal',send),(0x108,'popret','{ra},16'),
              (0x110,'jal',read),(0x114,'j','104 <producer+0x4>')]
        self.assertTrue(_release_before_copy(code,submit))
        self.assertTrue(_release_before_copy(
            [(0x100,'jal',read),(0x104,'jal',send),(0x108,'ret','')],submit))
        self.assertTrue(_release_before_copy(
            [(0x100,'jal',read),(0x104,'j','380 <audio_submit_before>')],'audio_submit_before'))
        for pc,op,arg in ((0x100,'j','104 <producer+0x4>'),        # dead reader
                          (0x100,'bnez','a5,112 <producer+0x12>'), # into an instruction
                          (0x100,'jal','ra,110 <producer+0x10>'), # local call re-enters submit
                          (0x108,'bnez','a5,110 <producer+0x10>'), # reachable after submit
                          (0x108,'j','104 <producer+0x4>'),        # repeated submit
                          (0x108,'jal',read),                      # duplicated reader
                          (0x110,'j',read.split(',')[1]),          # cannot return locally
                          (0x114,'jalr','ra,a5'),                  # unresolved target
                          (0x114,'j','110 <producer+0x10>'),       # repeated reader
                          (0x114,'beqz','a5,not-resolved'),
                          (0x114,'ret','')):                       # reader cannot reach submit
            with self.subTest(pc=pc,op=op,arg=arg):
                broken=[(a,op,arg) if a==pc else (a,b,c) for a,b,c in code]
                self.assertFalse(_release_before_copy(broken,submit))

    def test_low_reader_address_alone_does_not_prove_release_order(self):
        from relay_source_evidence import _release_before_copy
        submit='audio_pcm_source_poll_observed'
        code=[(0x100,'j','110 <producer+0x10>'),
              (0x104,'jal','ra,300 <ws63_native_work_source_release_read>'),
              (0x108,'ret',''),(0x110,'jal','ra,380 <'+submit+'>'),
              (0x114,'j','104 <producer+0x4>')]
        self.assertFalse(_release_before_copy(code,submit))

    def test_split_timer_create_audit_follows_only_exact_local_tail(self):
        from relay_source_evidence import _timer_create_sites
        body=dict(address=0x100,instructions=[
            (0x100,'jal','ra,120 <ws63_native_deadline_init+0x20>'),
            (0x104,'jal','ra,120 <ws63_native_deadline_init+0x20>'),
            (0x108,'jal','ra,120 <ws63_native_deadline_init+0x24>'),
            (0x120,'li','a0,1'),(0x122,'j16','10a76c <uapi_timer_create>')])
        self.assertEqual(_timer_create_sites(body),[0x100,0x104])
        body['instructions'][-2]=(0x120,'li','a0,2')
        self.assertEqual(_timer_create_sites(body),[])

    @staticmethod
    def release_fixture(**overrides):
        data=fixture();jobs=rows(data,'SOURCE_JOB_SAMPLE','slot parent generation index ticket post due_us')
        for j in jobs:
            fields={k:j[k] for k in ('slot','parent','generation','index','ticket','post')}
            fields.update(version=1,timer_generation=19,timer_token=j['slot']+1,timer_serial=j['slot']+20,
                flags=1,cache_evicted=30,timer_due_us=j['due_us'],fired_us=j['due_us']+100,irq=0,
                scope='first-retained-IRQ-for-source-target-not-causal')
            if j['slot']==0:fields.update(overrides)
            data+=line('SOURCE_RELEASE',**fields).encode()
        return data

    def test_matched_local_decomposition_is_not_causation(self):
        from relay_source_evidence import release_observation
        r=release_observation(self.release_fixture(),7,19,1)
        self.assertTrue(r['observation_pass'],r)
        self.assertTrue(all(s['classification']=='MATCHED_SOURCE_DEADLINE' for s in r['samples']))
        self.assertEqual(r['samples'][0]['due_to_fire_us'],100)
        self.assertEqual(r['samples'][0]['fire_to_producer_us'],1544)
        self.assertFalse(r['samples'][0]['exact_wake_cause_proven']);self.assertFalse(r['full_acceptance'])

    def test_unrelated_missing_saturated_early_and_after_entry_are_separate(self):
        from relay_source_evidence import release_observation
        for change,expected in ((dict(timer_generation=18),'OTHER_GENERATION'),
              (dict(timer_due_us=9994255),'OTHER_DEADLINE'),(dict(fired_us=9996000),'FIRED_AFTER_PRODUCER_ENTRY'),
              (dict(flags=3,timer_serial=2**32-1),'SATURATED'),
              (dict(flags=5),'EARLIER_FIRE_POSSIBLY_EVICTED'),
              (dict(flags=0,timer_generation=0,timer_token=0,timer_due_us=0,fired_us=0),'NO_VALID_IRQ')):
            r=release_observation(self.release_fixture(**change),7,19,1)
            self.assertTrue(r['observation_pass'],r);s=r['samples'][0]
            self.assertEqual(s['classification'],expected)
            self.assertIsNone(s['due_to_fire_us']);self.assertIsNone(s['fire_to_producer_us'])
        r=release_observation(self.release_fixture(fired_us=9994255),7,19,1)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['samples'][0]['due_to_fire_us'],-1)

    def test_owner_missing_duplicate_invalid_input_cannot_pass(self):
        from relay_source_evidence import release_observation
        raw=self.release_fixture()
        for k,bad in (('parent',8),('generation',20),('ticket',9),('slot',4),('post',99),
                      ('timer_token',0),('flags',4),('irq',1),('timer_serial',2**32),
                      ('flags',0),('version',2)):
            self.assertFalse(release_observation(self.release_fixture(**{k:bad}),7,19,1)['observation_pass'],(k,bad))
        one=next(l+b'\n' for l in raw.splitlines() if b'SOURCE_RELEASE ' in l and b' slot=0 ' in l)
        for bad in (raw.replace(one,b''),raw+one,fixture(),raw.replace(b'producer_enter_us=9995900',b'producer_enter_us=9997000')):
            self.assertFalse(release_observation(bad,7,19,1)['observation_pass'])
        for bad in (dict(flags=5,timer_token=0),dict(flags=5,timer_serial=2**32-1),dict(cache_evicted=2**32-1)):
            self.assertFalse(release_observation(self.release_fixture(**bad),7,19,1)['observation_pass'])

    def test_selection_is_explicit_and_legacy_has_no_new_requirement(self):
        from relay_source_evidence import release_observation
        self.assertTrue(release_observation(fixture(),7,19)['observation_pass'])
        self.assertFalse(release_observation(self.release_fixture(),7,19)['observation_pass'])
        for v in (True,3,None):
            with self.assertRaises(ValueError):release_observation(fixture(),7,19,v)

    @staticmethod
    def dispatch_fixture(**overrides):
        raw=re.sub(rb'(SOURCE_RELEASE[^\r\n]* version=)1',rb'\g<1>2',SourceRelease.release_fixture())
        for j in rows(raw,'SOURCE_JOB_SAMPLE','slot parent generation index ticket post due_us'):
            d={k:j[k] for k in ('slot','parent','generation','index','ticket','post')}
            d.update(version=1,entry_us=j['due_us']+40,id=27,handler=0x10aabc,flags=1,
                scope='active-OsIntHandle-timer1-not-physical-IRQ',irq=0)
            if j['slot']==0:d.update(overrides)
            raw+=line('SOURCE_DISPATCH',**d).encode()
        return raw

    def test_dispatch_is_same_callback_not_physical_assertion(self):
        from relay_source_evidence import release_observation
        r=release_observation(self.dispatch_fixture(),7,19,2)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['samples'][0]['due_to_dispatch_us'],40)
        self.assertEqual(r['samples'][0]['dispatch_to_callback_us'],60)
        self.assertTrue(r['dispatch_evidence_complete'])
        self.assertFalse(r['samples'][0]['physical_IRQ_assertion_known'])
        for changes in (dict(flags=0,entry_us=0,id=0,handler=0),dict(flags=2),dict(flags=5)):
            r=release_observation(self.dispatch_fixture(**changes),7,19,2)
            self.assertTrue(r['observation_pass'],r)
            self.assertEqual(r['samples'][0]['dispatch_association'],'UNKNOWN')
            self.assertFalse(r['dispatch_evidence_complete'])
            self.assertIsNone(r['samples'][0]['dispatch_to_callback_us'])

    def test_dispatch_mismatch_missing_or_false_valid_never_passes(self):
        from relay_source_evidence import release_observation
        raw=self.dispatch_fixture();one=next(l+b'\n' for l in raw.splitlines() if b'SOURCE_DISPATCH ' in l and b' slot=0 ' in l)
        for bad in (raw.replace(one,b''),raw+one,raw.replace(one,one.replace(b' slot=0 ',b' slot=4 ')),self.release_fixture()):
            self.assertFalse(release_observation(bad,7,19,2)['observation_pass'])
        for changes in (dict(parent=8),dict(id=28),dict(handler=0x10aabe),dict(flags=3),dict(entry_us=2**64),dict(entry_us=9997000),dict(flags=0)):
            self.assertFalse(release_observation(self.dispatch_fixture(**changes),7,19,2)['observation_pass'],changes)
        self.assertFalse(release_observation(raw,7,19,1)['observation_pass'])


class SourceArm(unittest.TestCase):
    def test_actual_local_link_to_single_clock_tail_is_resolved(self):
        from relay_source_evidence import _arm_clock_sites
        body=dict(name='arm',address=0x100,size=0x42,instructions=[
            (0x100,'jal','ra,140 <arm+0x40>'),(0x104,'jal16','140 <arm+0x40>'),
            (0x108,'jal16','200 <uapi_tcxo_get_us>'),(0x140,'j16','200 <uapi_tcxo_get_us>')])
        self.assertEqual(_arm_clock_sites(body),[0x100,0x104,0x108,0x140])

    def test_wrong_local_target_indirect_or_branch_is_not_a_clock_call(self):
        from relay_source_evidence import _arm_clock_sites
        body=dict(name='arm',address=0x100,size=0x42,instructions=[
            (0x100,'jal','ra,13e <arm+0x40>'),(0x104,'j','140 <arm+0x40>'),
            (0x108,'jalr','ra,a0,0'),(0x10c,'jal','ra,140 <other+0x40>'),
            (0x140,'j16','200 <uapi_tcxo_get_us>')])
        self.assertEqual(_arm_clock_sites(body),[0x140])

    @staticmethod
    def arm_fixture(**changes):
        data=SourceRelease.dispatch_fixture()
        for j in rows(data,'SOURCE_RELEASE','slot parent generation index ticket post timer_generation timer_token timer_due_us'):
            a=dict(j,version=1,begin_us=j['timer_due_us']-2000,return_us=j['timer_due_us']-1990,
                wait_us=2000,flags=1,scope='same-successful-start-not-HW-install',irq=0)
            if j['slot']==0:a.update(changes)
            data+=line('SOURCE_ARM',**a).encode()
        return data

    def test_same_token_start_is_not_hardware_install(self):
        from relay_source_evidence import arm_observation
        r=arm_observation(self.arm_fixture(),7,19,1)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['arm_evidence_complete'])
        s=r['samples'][0];self.assertEqual(s['classification'],'START_RETURNED_BEFORE_DUE')
        self.assertEqual(s['start_API_wall_us'],10);self.assertEqual(s['return_to_due_us'],1990)
        self.assertEqual(s['requested_return_to_dispatch_us'],30)
        self.assertFalse(s['physical_bound_verified']);self.assertFalse(r['full_acceptance'])

    def test_late_start_and_crossing_bracket_remain_late(self):
        from relay_source_evidence import arm_observation
        for change,classification in ((dict(begin_us=9994256,return_us=9994260,wait_us=50),'ARM_BEGAN_AT_OR_AFTER_DUE'),
                (dict(begin_us=9994255,return_us=9994260,wait_us=50),'START_RETURNED_AT_OR_AFTER_DUE')):
            r=arm_observation(self.arm_fixture(**change),7,19,1)
            self.assertTrue(r['observation_pass'],r);self.assertTrue(r['arm_evidence_complete'])
            self.assertEqual(r['samples'][0]['classification'],classification)

    def test_absent_invalid_and_after_dispatch_are_unknown(self):
        from relay_source_evidence import arm_observation
        for changes in (dict(flags=0,begin_us=0,return_us=0,wait_us=0),dict(flags=2),
                        dict(begin_us=9994300,return_us=9994310)):
            r=arm_observation(self.arm_fixture(**changes),7,19,1)
            self.assertTrue(r['observation_pass'],r);self.assertFalse(r['arm_evidence_complete'])
            self.assertEqual(r['samples'][0]['classification'],'UNKNOWN')

    def test_wrong_token_generation_due_missing_or_duplicate_rejects(self):
        from relay_source_evidence import arm_observation
        for changes in (dict(timer_token=999),dict(timer_generation=20),dict(timer_due_us=9994257),
                        dict(ticket=100),dict(version=2),dict(wait_us=49),dict(return_us=1),dict(irq=1),
                        dict(flags=0),dict(flags=3),dict(begin_us=2**64)):
            self.assertFalse(arm_observation(self.arm_fixture(**changes),7,19,1)['observation_pass'],changes)
        raw=self.arm_fixture();one=next(s+b'\n' for s in raw.splitlines() if b'SOURCE_ARM ' in s and b' slot=0 ' in s)
        for data in (raw.replace(one,b''),raw+one,SourceRelease.dispatch_fixture()):
            self.assertFalse(arm_observation(data,7,19,1)['observation_pass'])
        self.assertTrue(arm_observation(SourceRelease.dispatch_fixture(),7,19)['observation_pass'])
        self.assertFalse(arm_observation(raw,7,19)['observation_pass'])
        for v in (True,None,2):
            with self.assertRaises(ValueError):arm_observation(raw,7,19,v)


def selected_relay(node=1):
    return dict(selected(node),pcm_post_tx_cost_version=1,pcm_tx_irq_cost_version=1,
        pcm_tx_accept_frontier_version=1,pcm_relay_source_version=1,pcm_source_job_version=2)


def fixture(*,post=False,failed=False,retained=False):
    data=failure_models.R1Failures.post_fixture() if post else wake_models.WakeBudget.source_jobs_fixture(failed_first=failed)[0]
    jobs=rows(data,'SOURCE_JOB_SAMPLE','slot parent generation post index ticket due_us generated_us host_enter_us host_exit_us valid result irq')
    data=data.replace(b'SOURCE_JOB_SCOPE result=0 version=1',b'SOURCE_JOB_SCOPE result=0 version=2')
    data=data.replace(b'SOURCE_TIMING attempts=300',b'SOURCE_TIMING attempts=600')
    data=data.replace(b'END submitted=300 rejected=0',b'END submitted=600 rejected=0').replace(b'END submitted=299 rejected=1',b'END submitted=599 rejected=1')
    text=line('RELAY_SOURCE_POLICY',version=1,source_job=2,owner='existing-relay-slot',host='native-RX-TX-sink-timer',pool='existing-public-copy',irq=0)
    text+=line('RELAY_SOURCE_SCOPE',version=1,parent=7,generation=19,produced=600,pending=0,deferred_host=12,running=0,saturated=0,owner='existing-relay-slot',scope='endpoint-lifetime',irq=0)
    text+=line('RELAY_JOB_SCOPE',version=1,parent=7,generation=19,max_producer_us=1000,max_producer_to_host_us=1000,total='due-to-Host-return',host='original-callback',irq=0)
    for j in jobs:
        changed=dict(j,host_enter_us=j['generated_us']+4)
        data=re.sub(rb'^\[AUDIOPCM\] SOURCE_JOB_SAMPLE slot='+str(j['slot']).encode()+rb' [^\r\n]+\n',line('SOURCE_JOB_SAMPLE',**changed).encode(),data,flags=re.M)
        text+=line('RELAY_JOB_SAMPLE',version=1,slot=j['slot'],parent=7,generation=19,post=j['post'],index=j['index'],ticket=j['ticket'],producer_enter_us=j['generated_us']-200,producer_exit_us=j['generated_us']+3,irq=0)
    for index,generation,submitted,rejected,start,end in ((0,18,300,0,6000000,9000000),(1,19,599 if failed else 600,int(failed),9900000,13000000)):
        text+=line('CYCLE',index=index,generation=generation,submitted=submitted,rejected=rejected,irq=0)
        text+=line('CYCLE_TIME',version=2,index=index,parent=7,session=1,generation=generation,request_us=start-1000,start_us=start,end_us=end,period_us=10000,bytes=320,valid=1,frozen=1,scope='accepted-request-to-completed-STOP-local',irq=0)
        if retained:
            from pcm_restart_evidence import _CYCLE_SCHEMAS
            first=jobs[0]['generated_us'] if index else start+1000
            values=dict(index=index,generation=generation,generated=300,first_index=0,last_index=299,
                first_us=first,last_us=first+2990000,stop_observed_us=end-1,stop_kind=1,clock_errors=0)
            for tag,(fields,scope) in _CYCLE_SCHEMAS.items():
                if tag=='CYCLE_TIME':continue
                text+=line(tag,version=2,**{k:values.get(k,0) for k in fields.split()},scope=scope,irq=0)
            text+=line('CYCLE_APP_DEVIATION',version=1,parent=7,generation=generation,epoch=0,
                first_generation=0,last_generation=0,samples=0,invalid=0,early=0,cutoff=0,saturated=0,
                min_us=0,max_us=0,**{'b'+str(i):0 for i in range(8)},max_generation=0,max_sequence=0,
                max_target_us=0,max_observed_us=0,scope='per-stream-content-valid-callback-local-target',physical_bound_verified=0,irq=0)
    text+=line('SOURCE_RUN',version=1,parent=7,generation=19,generated=300,first_index=0,last_index=299,first_us=jobs[0]['generated_us'],last_us=jobs[0]['generated_us']+2990000,clock_errors=0,irq=0)
    if failed:
        r=rows(data,'SOURCE_REJECT','slot generation index generated_us result due_us irq')[0]
        text+=line('RELAY_REJECT_PLAN',version=1,slot=r['slot'],parent=7,generation=r['generation'],index=r['index'],generated_us=r['generated_us'],result=r['result'],planned_us=r['due_us'],irq=0)
        # Host clock query remains unavailable; its old due_us is NOT the local plan.
        data=re.sub(rb'(SOURCE_REJECT [^\n]*\bdue_us=)\d+',rb'\g<1>0',data)
    if post:
        data=data.replace(b'max_before_flush_us=30',b'max_before_flush_us=60')
        for p in rows(data,'R1_SOURCE_POST','version slot post kind source_post parent generation index ticket mask due_us generation_enter_us generated_us submit_enter_us submitted_us flush_enter_us flush_return_us host_enter_us host_exit_us valid submit_result flush_result irq'):
            if p['kind']:
                p.update(generation_enter_us=10100010,generated_us=10100020,submit_enter_us=10100025,submitted_us=10100030)
                data=re.sub(rb'^\[AUDIOPCM\] R1_SOURCE_POST version=1 slot='+str(p['slot']).encode()+rb' [^\r\n]+\n',line('R1_SOURCE_POST',**p).encode(),data,flags=re.M)
            text+=line('R1_RELAY_JOB',version=1,**{k:p[k] for k in ('slot','post','kind','source_post','parent','generation','index','ticket')},producer_enter_us=10100000 if p['kind'] else 0,producer_exit_us=10100030 if p['kind'] else 0,irq=0)
    return data+text.encode()


class RelaySource(unittest.TestCase):
    def test_host_accounting_snapshot_and_producer_submit_have_distinct_bounds(self):
        data=fixture(post=True,retained=True)
        marker=line('SOURCE_ACCOUNT_POLICY',version=1,mode='owning-host',note='existing-work',
            snapshots='host-after-source-return',irq=0).encode()
        jobs=source_job_observation(data,7,19,relay_version=1)['records']
        for job in jobs:
            sample=next(x for x in data.splitlines(keepends=True)
                if b' SOURCE_SAMPLE ' in x and f"ticket={job['ticket']} ".encode() in x)
            data=data.replace(sample,re.sub(rb'accepted_us=\d+',f"accepted_us={job['host_enter_us']+1}".encode(),sample))
        data+=marker
        def observe(raw):
            return post_phase_observation(raw,7,19,relay_version=1,retained_cycles=2,accounting_version=1)
        self.assertTrue(observe(data)['observation_pass'])
        self.assertFalse(source_job_observation(data,7,19,relay_version=1)['observation_pass'])
        self.assertFalse(observe(data.replace(marker,b''))['observation_pass'])
        self.assertFalse(observe(data+marker)['observation_pass'])
        first=jobs[0]
        at_host=f"accepted_us={first['host_enter_us']+1}".encode()
        for bad_time in (first['producer_exit_us']-1,first['host_exit_us']+1):
            self.assertFalse(observe(data.replace(at_host,f'accepted_us={bad_time}'.encode(),1))['observation_pass'])
        earlier=data.replace(at_host,f"accepted_us={first['producer_exit_us']}".encode(),1)
        prior=source_job_observation(earlier,7,19,relay_version=1,accounting_version=1)
        self.assertTrue(prior['observation_pass'])
        self.assertTrue(prior['samples'][0]['Host_accounting_precedes_source_job'])
        phase=next(x for x in data.splitlines(keepends=True) if b' SOURCE_POST_SAMPLE version=1 slot=0 ' in x)
        reordered=re.sub(rb'submitted_us=\d+',f"submitted_us={first['host_enter_us']}".encode(),phase)
        self.assertFalse(observe(data.replace(phase,reordered))['observation_pass'])

    def test_declared_retained_failure_owner_requires_complete_receipts(self):
        raw=fixture(post=True,retained=True)
        r=post_phase_observation(raw,7,19,relay_version=1,retained_cycles=2)
        self.assertTrue(r['observation_pass'],r)
        time=next(l for l in raw.splitlines(keepends=True) if b'CYCLE_TIME version=2 index=0 ' in l)
        for bad in (raw.replace(time,b''),raw+time,raw.replace(time,time.replace(b'parent=7',b'parent=8'))):
            self.assertFalse(post_phase_observation(bad,7,19,relay_version=1,retained_cycles=2)['observation_pass'])

    def test_typed_matching_manifest(self):
        self.assertEqual(periodic_body_profile(selected_relay())['relay_source_version'],1)
        periodic_body_capture_profile({'23121301':selected_relay(1),'23121305':selected_relay(2)})
        for key,val in (('pcm_relay_source_version',True),('pcm_relay_source_version',2),('pcm_source_job_version',1),
                        ('pcm_source_job_version',True),('pcm_post_tx_cost_version',0),('pcm_source_handoff_version',0)):
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_profile(dict(selected_relay(),**{key:val}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':selected_relay(1),'23121305':selected(2)})

    def test_rx_wake_coverage_requires_paired_independent_timers(self):
        def pair(**updates):
            return {serial:dict(selected_relay(node),pcm_rx_entry_version=2,
                               pcm_source_timer_version=3,**updates)
                    for node,serial in enumerate(('23121301','23121305'),1)}
        periodic_body_capture_profile(pair(pcm_rx_entry_wake_version=1))
        for key,value in (('pcm_rx_entry_wake_version',0),('pcm_rx_entry_wake_version',True),
                          ('pcm_rx_entry_version',0),('pcm_source_timer_version',0)):
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                builds=pair(pcm_rx_entry_wake_version=1)
                builds['23121301'][key]=value
                periodic_body_capture_profile(builds)

    def test_explicit_producer_clock_and_original_total(self):
        raw=fixture();r=source_job_observation(raw,7,19,relay_version=1)
        self.assertTrue(r['observation_pass'],r)
        self.assertTrue(all(s['planned_to_host_return_us']==2500 for s in r['samples']))
        self.assertLess(r['records'][0]['generated_us'],r['records'][0]['host_enter_us'])
        self.assertFalse(source_job_observation(raw,7,19)['observation_pass'])
        bad=raw.replace(b'max_job_us=2500',b'max_job_us=3500').replace(b'overrun=0',b'overrun=1')
        r=source_job_observation(bad,7,19,relay_version=1)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['observed_jobs_within_declared_budget'])
        self.assertFalse(r['physical_bound_verified']);self.assertFalse(r['full_acceptance'])

    def test_missing_conflicting_or_late_producer_is_not_accepted(self):
        raw=fixture();p=rows(raw,'RELAY_JOB_SAMPLE','slot producer_enter_us producer_exit_us')[0]
        sample=next(l for l in raw.splitlines(keepends=True) if b' RELAY_JOB_SAMPLE version=1 slot=0 ' in l)
        for bad in (raw.replace(sample,b''),raw+sample,raw.replace(b'source_job=2',b'source_job=1'),
                    raw.replace(sample,sample.replace(b'post=70',b'post=69')),raw.replace(b'pending=0',b'pending=1'),
                    raw.replace(b'max_producer_us=1000',b'max_producer_us=1'),
                    raw.replace(b'index=0 generation=18 submitted=300',b'index=0 generation=18 submitted=301'),
                    raw.replace(b'produced=600',b'produced=300'),
                    raw.replace(b'CYCLE_TIME version=2 index=1 parent=7',b'CYCLE_TIME version=2 index=1 parent=8'),
                    raw.replace(sample,sample.replace(str(p['producer_exit_us']).encode(),str(p['producer_exit_us']+1000).encode())),
                    raw.replace(sample,sample.replace(b'irq=0',b'irq=1'))):
            self.assertFalse(source_job_observation(bad,7,19,relay_version=1)['observation_pass'])
        with self.assertRaises(ValueError):source_job_observation(raw,7,19,relay_version=True)

    def test_rejected_source_preserves_independent_absolute_plan(self):
        raw=fixture(failed=True);r=source_job_observation(raw,7,19,relay_version=1)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['records'][0]['result'],-5)
        row=next(l for l in raw.splitlines(keepends=True) if b' RELAY_REJECT_PLAN ' in l)
        for bad in (raw.replace(row,b''),raw+row,raw.replace(row,row.replace(b'parent=7',b'parent=8'))):
            self.assertFalse(source_job_observation(bad,7,19,relay_version=1)['observation_pass'])

    def test_prefix_and_frozen_failure_partitions_keep_both_owners(self):
        raw=fixture(post=True);r=post_phase_observation(raw,7,19,relay_version=1)
        self.assertTrue(r['observation_pass'],r)
        self.assertIsNone(r['prefix'][0]['intervals_us']['control_prefix_us'])
        self.assertEqual(r['failures'][0]['current_partition']['total_us'],50)
        self.assertTrue(all(v>=0 for v in r['failures'][0]['current_partition']['intervals_us'].values()))
        row=next(l for l in raw.splitlines(keepends=True) if b' R1_RELAY_JOB version=1 slot=0 ' in l)
        for bad in (raw.replace(row,b''),raw+row,raw.replace(row,row.replace(b'ticket=66',b'ticket=67'))):
            self.assertFalse(post_phase_observation(bad,7,19,relay_version=1)['observation_pass'])
