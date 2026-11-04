"""Independent counterexamples; synthetic metadata is not hardware success."""
import unittest
from wake_budget_evidence import wake_observation,rejection_observation,linked_wake_budget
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
        for old,new in [('j 104 <execute+0x4>','j 224 <execute+0x124>'),
            (' 220: 000000ef jal ra,800 <trace_clock>',''),('jalr s2','ret'),
            (' 30: 00008067 ret',' 30: 000000ef jal ra,940 <dts_malloc>'),
            ('930 <ws63_native_work_wake_read>','930 <fake>')]:
            with self.assertRaises(ValueError):linked_wake_budget(raw.replace(old,new))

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
