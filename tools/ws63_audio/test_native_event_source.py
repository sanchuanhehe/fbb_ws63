import unittest
from event_fence_evidence import event_source
from test_native_event_anomaly import fixture,data,line


def source(exercised=True):
    r=dict(version=1,parent=7,installation=3,result=0,valid=1,joined=1,captured_parent=7,captured_installation=3,
        handle=1,role=0,event=3,fine=20,info0=1234,info4=1250,caller=0x139330,queue_result=0,index=1,capacity=20,
        word0=0x8e000123,word1=0xa0045544,clock_result=0,sequence=20,coarse=1237,before_us=1000000,
        after_us=1000100,captured_us=1000120,saturated=0,label=0,scope='first-LATE-live-IRQ-queue-and-last-native-entry-clock',irq=0)
    if not exercised:
        for k in r:
            if k not in ('version','parent','installation','result','irq','scope'):r[k]=0
    return r


class EventSource(unittest.TestCase):
    def test_complete_source_and_unexercised_are_not_root_or_media_proof(self):
        for used in (False,True):
            raw=data(fixture(used))+line('NATIVE_EVENT_SOURCE',source(used));q=event_source(raw,7,2,0,1)
            self.assertTrue(q['observation_pass'],q);self.assertEqual(q['exercised'],used)
            self.assertFalse(q['root_cause_proven']);self.assertFalse(q['air_result_proven']);self.assertFalse(q['full_acceptance'])
            if used:
                self.assertEqual(q['native_clock_transaction_wall_us'],100);self.assertEqual(q['native_coarse_minus_scheduled_ticks'],3)
        r=source();r['captured_us']+=2000;r['after_us']+=2000
        self.assertEqual(event_source(data(fixture())+line('NATIVE_EVENT_SOURCE',r),7,2,0,1)['native_clock_transaction_wall_us'],2100)

    def test_missing_duplicate_queue_caller_scope_and_clock_fail_closed(self):
        old=data(fixture());row=line('NATIVE_EVENT_SOURCE',source());raw=old+row
        for bad in (old,raw+row,old+row[:-2]):self.assertFalse(event_source(bad,7,2,0,1)['observation_pass'])
        for k,v in (('joined',0),('captured_parent',8),('caller',0x139332),('word0',0x90000123),('queue_result',-3),
                ('index',20),('capacity',0),('clock_result',-5),('sequence',0),('coarse',1<<30),('after_us',999999),
                ('captured_us',1000099),('saturated',1),('info0',1235),('fine',21),('scope','unknown'),('irq',1),('label',1)):
            r=source();r[k]=v
            with self.subTest(key=k):self.assertFalse(event_source(old+line('NATIVE_EVENT_SOURCE',r),7,2,0,1)['observation_pass'])
        self.assertTrue(event_source(old,7,2,0,0)['observation_pass']);self.assertFalse(event_source(raw,7,2,0,0)['observation_pass'])

    def test_build_revision_pairs_existing_owner(self):
        from pcm_profile import periodic_body_capture_profile
        from test_rx_controller_clock import candidate
        b={sn:dict(candidate(n),node=n,pcm_fault_source_version=1,pcm_fault_stream_version=1,pcm_fault_live_version=1,
            pcm_body_host_history_version=1,pcm_host_stage_version=1,pcm_host_history_version=1,pcm_rx_admission_trace_version=1,
            native_event_anomaly_version=1,native_event_source_version=1) for sn,n in [('23121301',1),('23121305',2)]}
        periodic_body_capture_profile(b)
        for k,v in (('native_event_source_version',True),('native_event_source_version',2),('native_event_source_version',0),
                ('native_event_anomaly_version',0),('pcm_fault_live_version',0),('pcm_rx_controller_clock_version',0)):
            bad={k:dict(v) for k,v in b.items()};bad['23121305'][k]=v
            with self.subTest(key=k),self.assertRaises(ValueError):periodic_body_capture_profile(bad)


class PeriodCost(unittest.TestCase):
    @staticmethod
    def fixture(exercised=True):
        from empty_update_evidence import NATIVE,APPLIED
        f,h,x=fixture(exercised)
        if exercised:x['lease_sequence']=2
        raw=data((f,h,x))
        for i in range(2):
            event=2+i;tick=1000 if not i else 1234;start=10000+i*1000
            n={k:0 for k in NATIVE};n.update(version=1,index=i,handle=1,installation=3,lease=i+1,last_old=event-1,
                event=event,tick=tick,fine=20,programmed_us=start+100,map='00'*10)
            a={k:0 for k in APPLIED};a.update(version=1,index=i,parent=7,epoch=2,role=0,origin=event)
            c=dict(version=1,index=i,parent=7,child=2,installation=3,handle=1,lease=i+1,event=event,tick=tick,fine=20,
                mask=31,invalid=0,callback_irq=1,install_enter_us=start,install_return_us=start+200,
                native_enter_us=start+230,native_return_us=start+500,wrapper_return_us=start+600,
                programmed_us=start+100,native_result=0,wrapper_result=0,scope='prepare-wall-not-EEQ-commit',irq=0)
            raw+=line('IOB_UPDATE_NATIVE',n)+line('IOB_UPDATE_APPLIED',a)+line('IOB_UPDATE_COST',c)
        return raw

    def test_partitions_and_exact_boundary_join_not_root_proof(self):
        from event_fence_evidence import period_cost
        for exercised in (False,True):
            r=period_cost(self.fixture(exercised),7,2,0,1)
            self.assertTrue(r['observation_pass'],r)
            self.assertEqual(r['samples'][0]['wall'],dict(install_us=200,pre_native_us=30,original_native_us=270,post_native_us=100,total_us=600))
            self.assertEqual(len(r['first_anomaly_update_matches']),int(exercised))
            self.assertFalse(r['root_cause_proven']);self.assertFalse(r['full_acceptance'])
        # A wrap alias is not the same global group, even with identical event/local tick.
        raw=self.fixture().replace(b'group=3 ',b'group=65539 ').replace(b'next=4 ',b'next=65540 ').replace(b'settled=3 ',b'settled=65539 ')
        raw=raw.replace(b'next=5 settled=5 normal=4',b'next=65541 settled=65541 normal=65540')
        self.assertFalse(period_cost(raw,7,2,0,1)['first_anomaly_update_matches'])

    def test_cost_metadata_errors_fail_without_replacing_original_results(self):
        from event_fence_evidence import period_cost
        raw=self.fixture()
        self.assertTrue(period_cost(b'',7,2,0,0)['observation_pass'])
        self.assertFalse(period_cost(raw,7,2,0,0)['observation_pass'])
        cost=[l for l in raw.splitlines(keepends=True) if b'] IOB_UPDATE_COST ' in l][0]
        for old,new in ((b'parent=7',b'parent=8'),(b'child=2',b'child=3'),(b'installation=3',b'installation=4'),
                        (b'handle=1',b'handle=4'),(b'event=2',b'event=3'),(b'tick=1000',b'tick=1001'),
                        (b'mask=31',b'mask=15'),(b'invalid=0',b'invalid=1'),(b'callback_irq=1',b'callback_irq=2'),
                        (b'native_return_us=10500',b'native_return_us=10000'),(b'programmed_us=10100',b'programmed_us=10900'),
                        (b'wrapper_result=0',b'wrapper_result=-7'),(b'irq=0',b'irq=1'),(b'prepare-wall-not-EEQ-commit',b'RF-time')):
            bad=raw.replace(cost,cost.replace(old,new),1)
            self.assertFalse(period_cost(bad,7,2,0,1)['observation_pass'],(old,new))
        for bad in (raw+cost,raw.replace(cost,b''),raw.replace(cost,cost[:-2]),raw.replace(cost,cost.replace(b'mask=31',b'mask=31 mask=31'))):
            self.assertFalse(period_cost(bad,7,2,0,1)['observation_pass'])
        # Wrong lease only removes the boundary join; valid transaction metadata remains explicit.
        bad=raw.replace(b'lease_sequence=2',b'lease_sequence=1')
        self.assertFalse(period_cost(bad,7,2,0,1)['first_anomaly_update_matches'])

    def test_cost_version_is_explicit_paired_and_requires_real_update_owner(self):
        from pcm_profile import periodic_body_capture_profile
        from test_rx_controller_clock import candidate
        b={sn:dict(candidate(n),node=n,pcm_fault_source_version=1,pcm_fault_stream_version=1,pcm_fault_live_version=1,
            pcm_body_host_history_version=1,pcm_host_stage_version=1,pcm_host_history_version=1,pcm_rx_admission_trace_version=1,
            native_event_anomaly_version=1,native_event_source_version=1,native_period_cost_version=1)
            for sn,n in [('23121301',1),('23121305',2)]}
        periodic_body_capture_profile(b)
        from pcm_profile import periodic_body_profile
        self.assertEqual(periodic_body_profile(dict(b['23121301'],control_node=1))['native_period_cost_version'],1)
        both2={sn:dict(v,native_period_cost_version=2) for sn,v in b.items()}
        periodic_body_capture_profile(both2)
        self.assertEqual(periodic_body_profile(dict(both2['23121301'],control_node=1))['native_period_cost_version'],2)
        for key,value in [('native_period_cost_version',1),('native_period_cost_version',True),
                          ('native_period_cost_version',3),('native_event_source_version',2)]:
            bad={sn:dict(v) for sn,v in both2.items()};bad['23121305'][key]=value
            with self.assertRaises(ValueError):periodic_body_capture_profile(bad)
        for field,value in (('native_period_cost_version',True),('native_period_cost_version',3),
                            ('native_period_cost_version',0),('native_event_source_version',0)):
            bad={k:dict(v) for k,v in b.items()};bad['23121305'][field]=value
            with self.assertRaises(ValueError):periodic_body_capture_profile(bad)

    def test_selected_link_edges_reject_missing_clocks_and_side_effects(self):
        from event_fence_evidence import period_cost_linked
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from pathlib import Path
        call=lambda n:(0,'jal','ra,100 <'+n+'>')
        wrapper=[]
        for edge in range(1,5):
            if edge==3:wrapper.append((len(wrapper)*4,'jal','ra,100 <native_evt_task_gle_iob_start_cbk>'))
            wrapper.extend(((len(wrapper)*4,'li',f'a1,{edge}'),((len(wrapper)+1)*4,'jal','ra,100 <period_cost_mark>')))
        code=dict(period_cost_mark=[call('uapi_tcxo_get_us')],period_install=[call('period_cost_mark')],
            evt_task_gle_iob_start_cbk=wrapper,
            ws63_service_update_report=[(0,'ret','')])
        with TemporaryDirectory() as d:
            Path(d,'ws63-audio.bin').write_bytes(b'IOB_UPDATE_COST version=1')
            def run(c):
                with patch('kernel_context_evidence.image_layout',return_value={}),patch('kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in c.items()}):
                    return period_cost_linked('',d)
            self.assertTrue(all(run(code)['checks'].values()))
            for name,body in (('period_cost_mark',[call('osal_printk'),call('uapi_tcxo_get_us')]),
                              ('period_cost_mark',[call('clock_latch'),call('uapi_tcxo_get_us')]),
                              ('period_cost_mark',[call('uapi_tcxo_get_us')]*2),
                              ('period_install',[(0,'.word','100 <period_cost_mark>')]),
                              ('evt_task_gle_iob_start_cbk',[call('period_cost_mark')]*3+[call('native_evt_task_gle_iob_start_cbk')])):
                bad=dict(code);bad[name]=body
                with self.assertRaises(ValueError):run(bad)
            shared=[(a,op,('ra,300 <local>' if x.endswith('<period_cost_mark>') and wrapper[i-1][2] in ('a1,1','a1,3') else
                            'ra,302 <local+2>' if x.endswith('<period_cost_mark>') else x))
                    for i,(a,op,x) in enumerate(wrapper)]
            shared.extend(((0x300,'mv','a2,s3'),(0x302,'mv','a0,s0'),(0x304,'j','900 <period_cost_mark>')))
            q=dict(code,evt_task_gle_iob_start_cbk=shared);self.assertTrue(all(run(q)['checks'].values()))
            for index,row in ((-3,(0x300,'mv','a1,s3')),(-1,(0x304,'jal','900 <period_cost_mark>'))):
                bad=list(shared);bad[index]=row
                with self.assertRaises(ValueError):run(dict(code,evt_task_gle_iob_start_cbk=bad))

class EEQPush(unittest.TestCase):
    @staticmethod
    def fixture():
        raw=PeriodCost.fixture();records=[]
        for i in range(2):
            tick=1000 if not i else 1234
            r=dict(version=1,index=i,parent=7,child=2,installation=3,handle=1,lease=i+1,event=2+i,tick=tick,fine=20,
                seen=1,done=1,invalid=0,overflow=0,callback_irq=1,node=0xa000+32*i,configuration=0xb000,word12=tick,
                word16=tick,word20=1000,word28=20,sed_index=1,sed_offset=128,offset=3000+6*i,capacity=4,
                before=i,after=i+1,urgent=0,entry0=((tick&255)<<8)|20,entry1=324,entry2=2,control=0x4100,
                return_us=10700+1000*i,scope='post-original-push-readback-not-HW-time',irq=0)
            records.append(r);raw+=line('IOB_UPDATE_EEQ',r)
        return raw,records

    def test_real_identity_and_bounded_push_readback_are_separate_from_RF(self):
        from event_fence_evidence import period_cost
        raw,records=self.fixture();r=period_cost(raw,7,2,0,2)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['eeq_push']['samples'][0]['wrapper_to_push_return_us'],100)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['root_cause_proven'])
        old=PeriodCost.fixture();self.assertTrue(period_cost(old,7,2,0,1)['observation_pass'])
        for version in [0,1]:self.assertFalse(period_cost(raw,7,2,0,version)['observation_pass'])
        self.assertFalse(period_cost(old,7,2,0,2)['observation_pass'])
        # Preserve unknown bit7; do not assign hardware outcome semantics.
        for q in records:raw=raw.replace(line('IOB_UPDATE_EEQ',q),line('IOB_UPDATE_EEQ',dict(q,entry0=q['entry0']|128)))
        self.assertTrue(period_cost(raw,7,2,0,2)['observation_pass'])

    def test_stale_truncated_illegal_readback_and_time_fail_closed(self):
        from event_fence_evidence import period_cost
        raw,records=self.fixture();row=line('IOB_UPDATE_EEQ',records[0])
        for bad in [raw+row,raw.replace(row,b''),raw.replace(row,row[:-2])]:
            self.assertFalse(period_cost(bad,7,2,0,2)['observation_pass'])
        for k,v in [('parent',8),('lease',2),('node',3),('configuration',0),('seen',0),('done',0),('invalid',1),
                ('callback_irq',0),('word12',1001),('word16',999),('word28',21),('offset',3001),('capacity',0),
                ('before',4),('after',2),('entry0',0),('entry1',325),('entry2',0),('return_us',10600-1),('irq',1)]:
            with self.subTest(field=k):
                bad=raw.replace(row,line('IOB_UPDATE_EEQ',dict(records[0],**{k:v})))
                self.assertFalse(period_cost(bad,7,2,0,2)['observation_pass'])

    def test_exact_overlay_sites_and_actual_archive_composition(self):
        from prepare_overlay import eeq_push_relocations,prepare_eeq_push,prepare_cancel_source,TOOL,LIB
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import subprocess,shutil
        text='RELOCATION RECORDS FOR [.text.es_prog_multi_eeq]:\n0000008a R_RISCV_CALL evt_prog_push_eeq\nRELOCATION RECORDS FOR [.text.evt_prog_program_eeq]:\n000000f8 R_RISCV_CALL evt_prog_push_eeq\n'
        self.assertEqual(len(eeq_push_relocations(text)),2)
        for bad in [text.replace('000000f8','000000fc'),text+text,text.replace('R_RISCV_CALL','R_RISCV_32')]:
            with self.assertRaises(ValueError):eeq_push_relocations(bad)
        with TemporaryDirectory() as d:
            out=Path(d);archive=out/'libbgtp.a';shutil.copy2(LIB,archive)
            prepare_cancel_source(archive,out)
            result=prepare_eeq_push(archive,out);self.assertEqual(result['version'],1)
            member=subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',archive,'evt_prog_ram.c.obj'])
            self.assertIn(b'ws63_native_eeq_push',member);self.assertIn(b'ws63_native_cancel_enqueue',member)
            original=subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',LIB,'evt_prog_ram.c.obj'])
            self.assertIn(b'evt_prog_push_eeq',original)

class PeriodIRQClock(unittest.TestCase):
    @staticmethod
    def fixture():
        raw,_=EEQPush.fixture();records=[]
        for i in range(2):
            for phase in range(2):
                tick=1000 if not i else 1234
                r=dict(version=1,index=i,parent=7,child=2,installation=3,handle=1,lease=i+1,
                    event=i+2,tick=tick,fine=20,phase=phase,seen=1,result=0,sequence=20+i,coarse=tick-2,
                    before_us=9800+i*1000,after_us=9810+i*1000,
                    at_us=(10700 if phase else 10000)+i*1000,saturated=0,
                    scope='last-native-ISR-read-not-callback-entry',irq=0)
                records.append(r);raw+=line('IOB_UPDATE_IRQ_CLOCK',r)
        return raw,records

    def test_exact_owned_marks_are_not_physical_time_or_root_proof(self):
        from event_fence_evidence import period_cost,period_irq_clock
        raw,records=self.fixture();cost=period_cost(raw,7,2,0,2)
        q=period_irq_clock(raw,cost,1);self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['samples'][0]['native_coarse_minus_target_ticks'],-2)
        self.assertTrue(q['samples'][1]['same_last_native_read'])
        self.assertFalse(q['root_cause_proven']);self.assertFalse(q['full_acceptance'])
        r=records[1];changed=dict(r,sequence=r['sequence']+1,before_us=10010,after_us=10020,coarse=r['coarse']+1)
        q=period_irq_clock(raw.replace(line('IOB_UPDATE_IRQ_CLOCK',r),line('IOB_UPDATE_IRQ_CLOCK',changed)),cost,1)
        self.assertTrue(q['observation_pass'],q);self.assertFalse(q['samples'][1]['same_last_native_read'])
        self.assertTrue(period_irq_clock(b'',{},0)['observation_pass'])
        self.assertFalse(period_irq_clock(raw,cost,0)['observation_pass'])

    def test_missing_stale_illegal_or_unusable_raw_evidence_fails_closed(self):
        from event_fence_evidence import period_cost,period_irq_clock
        raw,records=self.fixture();cost=period_cost(raw,7,2,0,2);r=records[0];row=line('IOB_UPDATE_IRQ_CLOCK',r)
        for bad in (raw+row,raw.replace(row,b''),raw.replace(row,row[:-2])):
            self.assertFalse(period_irq_clock(bad,cost,1)['observation_pass'])
        for k,v in [('parent',8),('child',3),('lease',2),('event',9),('tick',1001),('phase',1),
            ('seen',0),('result',-7),('sequence',0),('coarse',1<<30),('before_us',0),
            ('after_us',10001),('at_us',10001),('saturated',1),('irq',1),('scope','physical-bound')]:
            with self.subTest(field=k):
                self.assertFalse(period_irq_clock(raw.replace(row,line('IOB_UPDATE_IRQ_CLOCK',dict(r,**{k:v}))),cost,1)['observation_pass'])
        r=records[1];row=line('IOB_UPDATE_IRQ_CLOCK',r)
        self.assertFalse(period_irq_clock(raw.replace(row,line('IOB_UPDATE_IRQ_CLOCK',dict(r,coarse=999))),cost,1)['observation_pass'])
        self.assertFalse(period_irq_clock(raw,{},1)['observation_pass'])
        for value in (True,None,2,'1'):
            with self.assertRaises(ValueError):period_irq_clock(raw,cost,value)

    def test_projection_and_pair_require_existing_cost_owner(self):
        from pcm_profile import coordinator_revisions,periodic_body_capture_profile
        from test_rx_controller_clock import candidate
        pair={sn:dict(candidate(n),node=n,pcm_fault_source_version=1,pcm_fault_stream_version=1,pcm_fault_live_version=1,
            pcm_body_host_history_version=1,pcm_host_stage_version=1,pcm_host_history_version=1,
            native_event_anomaly_version=1,native_event_source_version=1,native_period_cost_version=2,
            native_period_irq_clock_version=1) for sn,n in [('23121301',1),('23121305',2)]}
        self.assertEqual(coordinator_revisions(pair['23121301'])['native_period_irq_clock_version'],1)
        periodic_body_capture_profile(pair)
        for k,v in [('native_period_irq_clock_version',0),('native_period_irq_clock_version',True),
            ('native_period_irq_clock_version',2),('native_period_cost_version',1)]:
            bad={sn:dict(b) for sn,b in pair.items()};bad['23121305'][k]=v
            with self.subTest(field=k),self.assertRaises(ValueError):periodic_body_capture_profile(bad)

if __name__=='__main__':unittest.main()
