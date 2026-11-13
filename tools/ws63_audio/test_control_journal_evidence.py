import unittest
from control_journal_evidence import control_journal_observation


def fixture():
    records=[];windows=[];starts=[];handlers=[]
    def add(kind,g,t,line,op=0,n=0,m=0):
        i=len(records)
        records.append(f'[AUDIOPCM] CONTROL_RECORD version=1 parent=7 seq={i} kind={kind} generation={g} captured_us={t} opcode={op} bytes={n} reply_bytes={m} irq=0\n'+line+'\n')
    for op,t in ((0,10000),(1,20000),(2,30000)):
        add(0,1,t,f'[AUDIOPCM] EVENT type=0 op={op} result=0 state={op+1} sync=0 generation=1 irq=0')
    for i in range(2):
        g=i+1;t=90000+i*100000
        windows.append(dict(index=i,parent=7,generation=g,request_us=t-10000,start_us=t+40,end_us=t+60000))
        starts.append(dict(completed_us=t))
        add(3,g,t-100,f'[AUDIOCTRL] SERVICE_REMOTE_CALL opcode=3 handle=17 value=030102 irq=0',3,3)
        add(5,g,t-90,f'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=17 epoch={g} error=0 value=030102 irq=0',3,3)
        add(6,g,t-80,f'[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch={g} error=0 value=03010200 irq=0',3,4)
        add(4,g,t-70,f'[AUDIOCTRL] SERVICE_REMOTE_REPLY opcode=3 handle=17 value=03010200 irq=0',3,4)
        add(0,g,t+15,f'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation={g} irq=0')
        add(1,g,t+25,'[AUDIOPCM] HOST_STACK_PHASE phase=3 point=1 tid=15 size=8192 peak=3448 current=640 overflow=0 irq=0')
        add(0,g+1,t+60000,f'[AUDIOPCM] EVENT type=0 op=4 result=0 state=3 sync=0 generation={g+1} irq=0')
        handlers.append(f'[AUDIOPCM] CYCLE_START_HANDLER version=1 index={i} parent=7 generation={g} entry_us={t+10} stack_before_us={t+20} stack_after_us={t+30} origin_us={t+40} return_us={t+50} scope=task-callback-entry-stack-origin-return irq=0\n')
    add(0,4,300000,'[AUDIOPCM] EVENT type=0 op=5 result=0 state=0 sync=0 generation=4 irq=0')
    h=f'[AUDIOPCM] CONTROL_JOURNAL version=1 parent=7 generation=4 begin_us=1000 records={len(records)} capacity=48 record_bytes=48 dropped=0 invalid=0 clock_errors=0 saturated=0 gate=disconnected-channel-released-timer-quiescent scope=deferred-control-occurrence-order irq=0\n'
    end=f'[AUDIOPCM] CONTROL_JOURNAL_END version=1 parent=7 records={len(records)} irq=0\n'
    return (h+''.join(records)+end+''.join(handlers)).encode(),windows,starts


def fixture_v2():
    data,w,s=fixture()
    for tag in (b'CONTROL_JOURNAL ',b'CONTROL_RECORD ',b'CONTROL_JOURNAL_END '):
        data=data.replace(tag+b'version=1',tag+b'version=2')
    data=data.replace(b'gate=disconnected-channel-released-timer-quiescent',
        b'batch_records=1 gate=disconnected-media-released-control-local-idle-timer-quiescent')
    end=next(l for l in data.splitlines(True) if b'CONTROL_JOURNAL_END ' in l)
    data=data.replace(end,end.replace(b' irq=0',b' dropped=0 invalid=0 clock_errors=0 saturated=0 irq=0'))
    return data,w,s


class ColdControlEvidence(unittest.TestCase):
    def test_parent_only_baseline_audits_occurrences_without_inventing_stream_windows(self):
        import re
        data,_,_=fixture_v2()
        data=re.sub(rb'^\[AUDIOPCM\] CYCLE_START_HANDLER [^\n]+\n',b'',data,flags=re.M)
        r=control_journal_observation(data,[],[],version=2,baseline=True,expected_parent=7)
        self.assertTrue(r['observation_pass'],r['errors'])
        self.assertEqual(r['handlers'],[]);self.assertEqual(r['metrics'],[])
        self.assertFalse(r['full_acceptance'])
        self.assertFalse(control_journal_observation(data,[],[],version=2,baseline=True,expected_parent=8)['observation_pass'])
        for parent in (0,True,2**32,'7'):
            with self.assertRaises(ValueError):control_journal_observation(data,[],[],version=2,baseline=True,expected_parent=parent)
        with self.assertRaises(ValueError):control_journal_observation(data,[dict(parent=7)],[],version=2,baseline=True,expected_parent=7)
        with self.assertRaises(ValueError):control_journal_observation(data,[],[],version=2,expected_parent=7)

    def test_baseline_does_not_fabricate_handler_measurements(self):
        import re
        data,w,s=fixture_v2()
        plain=re.sub(rb'^\[AUDIOPCM\] CYCLE_START_HANDLER [^\n]+\n',b'',data,flags=re.M)
        r=control_journal_observation(plain,w,[],version=2,baseline=True)
        self.assertTrue(r['observation_pass'],r['errors'])
        self.assertFalse(r['full_acceptance']);self.assertEqual(r['handlers'],[])
        self.assertFalse(control_journal_observation(plain,w,[],version=2)['observation_pass'])
        self.assertFalse(control_journal_observation(data,w,s,version=2,baseline=True)['observation_pass'])
        for old,new in ((b'dropped=0',b'dropped=1'),(b'captured_us=10000',b'captured_us=0'),
                        (b'seq=0',b'seq=99'),(b'value=03010200',b'value=0301020c')):
            changed=plain.replace(old,new,1)
            self.assertNotEqual(changed,plain)
            # Rejected wire data remains valid observation: no fake successful
            # PCM result is inferred from the journal codec itself.
            if b'0301020c' not in new:
                self.assertFalse(control_journal_observation(changed,w,[],version=2,baseline=True)['observation_pass'])
        for mode in (1,0,'1'):
            with self.assertRaises(ValueError):control_journal_observation(plain,w,[],version=2,baseline=mode)
        with self.assertRaises(ValueError):control_journal_observation(plain,w,[],version=1,baseline=True)

    def test_complete_vendor_lines_do_not_repair_split_owned_values(self):
        data,w,s=fixture_v2()
        vendor=b'xo update temp:3,diff:0,xo:0x3083c\n'
        complete=b''.join(line+vendor for line in data.splitlines(True))
        self.assertTrue(control_journal_observation(complete,w,s,version=2)['observation_pass'])
        broken=data.replace(b'value=03010200',b'value='+vendor+b'03010200',1)
        result=control_journal_observation(broken,w,s,version=2)
        self.assertFalse(result['observation_pass'])
        self.assertIn('record does not match copied canonical type',result['errors'])

    def test_original_occurrences_and_local_handler_metrics_not_quality(self):
        data,w,s=fixture();r=control_journal_observation(data,w,s)
        self.assertTrue(r['observation_pass'],r['errors'])
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        self.assertEqual(r['metrics'][0],dict(index=0,generation=1,core_complete_to_callback_entry_us=10,
            stack_snapshot_us=10,entry_to_origin_us=30,callback_total_observed_us=40))
        self.assertEqual(r['records'][3]['payload_hex'],'030102')
    def test_incomplete_reordered_live_duplicate_and_bad_clocks_fail_closed(self):
        data,w,s=fixture()
        changes=((b'dropped=0',b'dropped=1'),(b'clock_errors=0',b'clock_errors=1'),
            (b'capacity=48',b'capacity=49'),(b'kind=3',b'kind=0'),(b'seq=0',b'seq=1'),
            (b'captured_us=10000',b'captured_us=0'),(b'opcode=3 bytes=3',b'opcode=4 bytes=3'),
            (b'opcode=3 bytes=3',b'opcode=3 bytes=4'),(b'entry_us=90010',b'entry_us=90030'),
            (b'stack_after_us=90030',b'stack_after_us=90024'),(b'origin_us=90040',b'origin_us=90041'),
            (b'gate=disconnected-channel-released-timer-quiescent',b'gate=ready'),
            (b'op=5 result=0 state=0',b'op=4 result=0 state=0'),(b'irq=0',b'irq=1'))
        for old,new in changes:
            self.assertFalse(control_journal_observation(data.replace(old,new),w,s)['observation_pass'],(old,new))
        for line in data.splitlines(True):
            if b'CONTROL_RECORD ' in line or b'CYCLE_START_HANDLER ' in line or b'CONTROL_JOURNAL_END ' in line:
                self.assertFalse(control_journal_observation(data.replace(line,b''),w,s)['observation_pass'])
                self.assertFalse(control_journal_observation(data+line,w,s)['observation_pass'])
        live=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
        self.assertFalse(control_journal_observation(live+data,w,s)['observation_pass'])
        self.assertFalse(control_journal_observation(data,[],s)['observation_pass'])

    def test_v2_bounded_pairs_preserve_interleaved_real_control(self):
        data,w,s=fixture_v2()
        inter=b'[AUDIOCTRL] SERVICE_REMOTE_REPLY opcode=5 handle=17 value=050201000200 irq=0\n'
        data=data.replace(b'[AUDIOPCM] CONTROL_RECORD version=2 parent=7 seq=1 ',
            inter+b'[AUDIOPCM] CONTROL_RECORD version=2 parent=7 seq=1 ')
        self.assertTrue(control_journal_observation(data,w,s,version=2)['observation_pass'])
        self.assertFalse(control_journal_observation(data,w,s)['observation_pass'])
        for old,new in ((b'batch_records=1',b'batch_records=2'),
                        (b'CONTROL_JOURNAL_END version=2',b'CONTROL_JOURNAL_END version=1'),
                        (b'records=18 dropped=0 invalid=0',b'records=18 dropped=0 invalid=1')):
            changed=data.replace(old,new)
            self.assertNotEqual(changed,data)
            self.assertFalse(control_journal_observation(changed,w,s,version=2)['observation_pass'])
        line=next(l for l in data.splitlines(True) if b' EVENT ' in l)
        self.assertFalse(control_journal_observation(data+line,w,s,version=2)['observation_pass'])
        # A normal output between metadata and its copied value breaks atomicity.
        bad=data.replace(line,inter+line,1)
        self.assertFalse(control_journal_observation(bad,w,s,version=2)['observation_pass'])

    def test_cold_link_witness_requires_defined_clone_and_real_instruction(self):
        from build_audio import cold_control_call_witness
        text='00001000 <owner.part.0>:\n 1000: 000000ef jal ra,2000 <idle.isra.0>\n\n00002000 <idle.isra.0>:\n 2000: 00008067 ret\n'
        self.assertTrue(cold_control_call_witness(text,'owner','idle'))
        for old,new in (('jal ra','jalr ra'),('jal ra,2000 <idle','jal ra,2004 <idle'),
                        ('<idle.isra.0>:', '<unrelated>:'),('jal ra,2000 <idle.isra.0>','nop # 2000 <idle.isra.0>')):
            self.assertFalse(cold_control_call_witness(text.replace(old,new),'owner','idle'))
