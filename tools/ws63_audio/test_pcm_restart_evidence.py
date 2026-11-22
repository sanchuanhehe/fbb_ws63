"""Synthetic counterexamples, never a hardware acceptance claim."""
import re
import copy
import struct
import unittest
import zlib
from pcm_restart_evidence import restart_observation,cycle_time_observation,timed_restart_observation,timed_restart_pair,_CYCLE_SCHEMAS,cycle_sample_observation,cycle_tx_reject_observation,TX_REJECT_STAGES,TX_REJECT_CODES


def trace(node):
    lines=['[AUDIOPCM] BOOT duration_us=1000000 restart=1 rx_ledger=1','SERVICE_CHANNEL_BIND generation=1']
    def event(op,state,g):lines.append(f'[AUDIOPCM] EVENT type=0 op={op} result=0 state={state} sync=0 generation={g} irq=0')
    event(0,1,1);event(1,2,1);lines.append('SERVICE_CHANNEL_READY generation=1');event(2,3,1)
    for c in range(2):
        lines.extend(['SERVICE_REMOTE_CALL opcode=3 handle=33 value=030102 irq=0','SERVICE_MEDIA_REQUEST handle=17 epoch=3 error=0 value=030102 irq=0','SERVICE_REMOTE_REPLY opcode=3 handle=33 value=03010200 irq=0','SERVICE_MEDIA_REPLY epoch=3 error=0 value=03010200 irq=0'])
        event(3,4,c+1)
        lines.append('SERVICE_REMOTE_REPLY opcode=4 handle=33 value=040201000200 irq=0' if node==1 else 'SERVICE_MEDIA_REPLY epoch=4 error=0 value=040201000200 irq=0')
        event(4,3,c+2)
    lines.extend(['SERVICE_CHANNEL_RETIRED generation=1',
        '[AUDIOPCM] RX_NATIVE descriptors=200 errors=0 valid=200 queued=200 delivered=200 released=200 overflow=0 invalid=0 stale=0 used=0 high=1 missing_done=0 masked=0 error_or=0 first_error=0 last_status=32896 irq=0',
        '[AUDIOPCM] RX_SERVICE seen=200 foreign=0 prestart=0 stopped=0 faulted=0 stale=0 invalid=0 pushed=200 push_failed=0 irq=0',
        '[AUDIOPCM] RX_PERIODIC fragments=1 accepted=100 delivered=100 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 used=0 irq=0',
        '[AUDIOPCM] RX_PERIODIC_TOTAL epochs=2 active=0 accepted=200 delivered=200 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 high=1 used=0 irq=0'])
    event(5,0,4)
    for c in range(2):
        start=1000000+c*2000000;end=start+1050000;count=(c+1)*100;consumed=(c+1)*94
        lines.append(f'[AUDIOPCM] CYCLE index={c} generation={c+1} origin_us={start} end_us={end} submitted={count} received={count} consumed={consumed} tx_error={count} bad=0 duplicate=0 zero=0 skipped=0 rejected=0 accepted={count} delivered={count} cancel_before=0 cancel_after={(c+1)*6} tx_used=0 rx_used=0 credits=2 samples=4 irq=0')
        for i in range(4):
            base=(0x8002 if node==1 else 0x1001)+c*4
            pcm=struct.pack('<160H',*((base+i*160+j)&65535 for j in range(160)))
            lines.append(f'[AUDIOPCM] CYCLE_SAMPLE cycle={c} generation={c+1} seq={c*1000+i} frame={i} crc={zlib.crc32(pcm):08x} capture_us={start+10000*i} irq=0')
    lines.append(f'[AUDIOPCM] END node={node} fault=0 submitted=200 skipped=0 rejected=0 received=200 bad=0 duplicate=0 sent=0 tx_error=200 consumed=188 zero=0 irq=0')
    lines.extend(['[AUDIOPCM] RX_PUBLIC ingress=200 accepted=200 delivered=200 consumed=188 reject_state=0 reject_stale=0 reject_invalid=0 reject_late=0 reject_duplicate=0 reject_full=0 cancel_before=0 cancel_after=12 expire_before=0 expire_after=0 used=0 irq=0',
        '[AUDIOPCM] SOURCE_STOP gates=2 irq=0', '[AUDIOPCM] TX_REJECT credit=0 full=0 state=0 busy=0 expired=0 irq=0','PCM_CONFIG_CLOSE '])
    return ('\n'.join(lines)+'\n').encode()


class RestartEvidence(unittest.TestCase):
    def test_v2_crc_window_is_public_start_not_local_source_origin(self):
        for node in (1,2):
            data=trace(node).replace(b'capture_us=1000000',b'capture_us=999900')
            windows=[dict(generation=1,start_us=999000,end_us=2050000),dict(generation=2,start_us=2999000,end_us=4050000)]
            self.assertFalse(restart_observation(data,node)['checks']['digests'])
            q=cycle_sample_observation(data,node,windows);self.assertTrue(q['observation_pass'],q)
            self.assertFalse(q['full_acceptance'])
    def test_v2_stale_crc_time_missing_duplicate_and_isr_never_pass(self):
        data=trace(1);windows=[dict(generation=1,start_us=999000,end_us=2050000),dict(generation=2,start_us=2999000,end_us=4050000)]
        sample=next(l for l in data.splitlines(True) if b'CYCLE_SAMPLE ' in l)
        for bad in (b'',data+sample,data.replace(sample,b''),data.replace(sample,sample.replace(b'irq=0',b'irq=1')),
                    data.replace(sample,sample.replace(b'capture_us=1000000',b'capture_us=998999')),
                    data.replace(sample,sample.replace(b'generation=1',b'generation=2')),
                    data.replace(sample,re.sub(rb'crc=[0-9a-f]{8}',b'crc=00000000',sample))):
            self.assertFalse(cycle_sample_observation(bad,1,windows)['observation_pass'])
        self.assertFalse(cycle_sample_observation(data,True,windows)['observation_pass'])
    def test_two_generations_with_unconfirmed_tx(self):
        for node in (1,2):
            r=restart_observation(trace(node),node);self.assertTrue(r['pass'],r)
            self.assertEqual(r['cycles'][1]['delta']['received'],100)
            self.assertEqual(r['cycles'][1]['delta']['tx_error'],100) # not air success
    def test_stale_content_resources_missing_and_bad_order(self):
        data=trace(1)
        for old,new in ((b'restart=1',b'restart=0'),(b'generation=2',b'generation=1'),
            (b'credits=2',b'credits=1'),(b'tx_used=0',b'tx_used=1'),(b'cancel_after=12',b'cancel_after=11'),
            (b'bad=0',b'bad=1'),(b'origin_us=3000000',b'origin_us=2000000'),
            (b'capture_us=3000000',b'capture_us=2999999'),(b'irq=0',b'irq=1'),(b'epochs=2 active=0',b'epochs=1 active=0'),
            (b'epochs=2 active=0',b'epochs=2 active=1'),(b'fault=0',b'fault=-3'),
            (b'consumed=188 reject_state',b'consumed=187 reject_state'),(b'accepted=200 delivered=200',b'accepted=100 delivered=100')):
            self.assertFalse(restart_observation(data.replace(old,new),1)['pass'],(old,new))
        samples=[l for l in data.splitlines(True) if b'CYCLE_SAMPLE ' in l]
        crc=samples[0].split(b' crc=')[1].split()[0]
        old=samples[4].split(b' crc=')[1].split()[0]
        self.assertFalse(restart_observation(data.replace(samples[4],samples[4].replace(old,crc)),1)['pass'])
        for line in samples:
            self.assertFalse(restart_observation(data.replace(line,b''),1)['pass'])
            self.assertFalse(restart_observation(data+line,1)['pass'])
        self.assertFalse(restart_observation(data+b'[AUDIOCTRL] FAIL test\n',1)['pass'])
        reply=b'SERVICE_REMOTE_REPLY opcode=3 handle=33 value=03010200 irq=0\n'
        moved=data.replace(reply,b'',1);moved=reply+moved
        self.assertFalse(restart_observation(moved,1)['pass'])


def cycle_time_trace():
    lines=[]
    for index in range(2):
        generation=index+1;start=1000000+index*1000000
        values={
            'CYCLE_TIME':dict(index=index,parent=7,session=1,generation=generation,start_us=start,
                end_us=start+170000,period_us=10000,bytes=320,valid=1,frozen=1),
            'CYCLE_SOURCE':dict(index=index,generation=generation,generated=12,first_index=0,last_index=11,
                first_us=start+5000,last_us=start+117000,stop_observed_us=start+170000,stop_kind=5,clock_errors=0),
            'CYCLE_RX':dict(index=index,generation=generation,accepted=12,delivered=12,consumed=12-index*4,
                expire_after=index*4,skipped=index*4,returned=12-index*4),
            'CYCLE_REJECT':dict(index=index,generation=generation,unknown=index,content_invalid=index,incomplete=index,host_late=index),
            'CYCLE_LATE':dict(index=index,generation=generation,accepted=4,dispatched=4,selected=4-index*3,
                returned=4-index*3,expire_after=index*3)}
        for tag,(fields,scope) in _CYCLE_SCHEMAS.items():
            lines.append('[AUDIOPCM] '+tag+' version=1 '+' '.join(f'{k}={values[tag].get(k,0)}' for k in fields.split())+
                ' scope='+scope+' irq=0')
        lines.append(f'[AUDIOPCM] CYCLE_APP_DEVIATION version=1 parent=7 generation={generation} epoch=0 '
            f'first_generation={generation} last_generation={generation} samples=12 invalid=0 early=0 cutoff=12 saturated=0 '
            f'min_us=2000 max_us=4000 b0=0 b1=0 b2=0 b3=0 b4=0 b5=8 b6=4 b7=0 max_generation={generation} '
            'max_sequence=2 max_target_us=1088000 max_observed_us=1092000 '
            'scope=per-stream-content-valid-callback-local-target physical_bound_verified=0 irq=0')
    return ('\n'.join(lines)+'\n').encode()


class CycleTimeEvidence(unittest.TestCase):
    def test_failures_and_actual_span_are_not_erased_by_consistent_ledger(self):
        result=cycle_time_observation(cycle_time_trace(),2,receive_budget=True)
        self.assertTrue(result['observation_pass'],result)
        self.assertFalse(result['full_acceptance']);self.assertFalse(result['physical_bound_verified'])
        self.assertEqual(result['streams'][1]['actual_source_span_us'],112000)
        self.assertEqual(result['streams'][1]['rx']['expire_after'],4)
        self.assertEqual(result['streams'][1]['rejected']['host_late'],1)
        self.assertEqual(result['app_distributions'][1]['cutoff'],12)
    def test_missing_duplicate_malformed_and_wrong_versions(self):
        data=cycle_time_trace()
        for line in data.splitlines(True):
            self.assertFalse(cycle_time_observation(data.replace(line,b'',1),2,receive_budget=True)['observation_pass'])
            self.assertFalse(cycle_time_observation(data+line,2,receive_budget=True)['observation_pass'])
        for old,new in ((b'version=1',b'version=2'),(b'irq=0',b'irq=1'),
                (b'parent=7 session=1 generation=2',b'parent=8 session=1 generation=2'),
                (b'frozen=1',b'frozen=0'),(b'valid=1 frozen',b'valid=0 frozen'),
                (b'first_us=1005000',b'first_us=999999'),(b'stop_observed_us=1170000',b'stop_observed_us=1170001'),
                (b'first_index=0',b'first_index=1'),(b'clock_errors=0',b'clock_errors=1'),
                (b'first_generation=2',b'first_generation=1'),(b'epoch=0',b'epoch=1'),
                (b'max_generation=2',b'max_generation=1'),(b'physical_bound_verified=0',b'physical_bound_verified=1'),
                (b'b5=8',b'b5=9'),(b'max_us=4000',b'max_us=4001'),
                (b'min_us=2000',b'min_us=1999'),
                (b'accepted=12',b'accepted=24'),(b'expire_after=4',b'expire_after=0'),
                (b'returned=8',b'returned=12'),(b'consumed=8',b'consumed=9'),
                (b'generated=12',b'generated=13'),(b'generated=12',b'generated=18446744073709551616'),
                (b'start_us=2000000',b'start_us=1100000')):
            self.assertNotEqual(data,data.replace(old,new),old)
            self.assertFalse(cycle_time_observation(data.replace(old,new),2,receive_budget=True)['observation_pass'],(old,new))
        self.assertFalse(cycle_time_observation(data,1,receive_budget=True)['observation_pass'])
        self.assertFalse(cycle_time_observation(data,2)['observation_pass'])
    def test_empty_source_has_no_invented_duration_and_inputs_are_typed(self):
        data=cycle_time_trace()
        for old,new in ((b'generated=12',b'generated=0'),(b'first_index=0 last_index=11',b'first_index=0 last_index=0'),
                (b'first_us=1005000 last_us=1117000',b'first_us=0 last_us=0'),
                (b'first_us=2005000 last_us=2117000',b'first_us=0 last_us=0')):data=data.replace(old,new)
        result=cycle_time_observation(data,2,receive_budget=True)
        self.assertTrue(result['observation_pass'],result)
        self.assertIsNone(result['streams'][0]['actual_source_span_us'])
        for count in (True,0,4,'2'):
            with self.assertRaises(ValueError):cycle_time_observation(data,count)
        with self.assertRaises(ValueError):cycle_time_observation(data,2,receive_budget=1)


def timed_trace(node):
    data=trace(node)
    first,rest=data.split(b'\n',1);data=first+b'\n[AUDIOCTRL] BOOT fixture\n'+rest
    data=re.sub(rb'^\[AUDIOPCM\] CYCLE(?:_SAMPLE)? [^\n]*\n',b'',data,flags=re.M)
    lines=[]
    for c in range(2):
        start=1000000+c*1000000;g=c+1;n=12*g;consumed=12 if c==0 else 20
        lines.append(f'[AUDIOPCM] CYCLE index={c} generation={g} origin_us={start+5000} end_us={start+170000} submitted={n} received={n} consumed={consumed} tx_error={n} bad=0 duplicate=0 zero=0 skipped=0 rejected=0 accepted={n} delivered={n} cancel_before=0 cancel_after=0 tx_used=0 rx_used=0 credits=2 samples=4 irq=0')
        for f in range(4):
            base=(0x8002 if node==1 else 0x1001)+c*4
            pcm=b''.join(((base+f*480+j)&0xffffff).to_bytes(3,'little') for j in range(480))
            lines.append(f'[AUDIOPCM] CYCLE_SAMPLE cycle={c} generation={g} seq={f} frame={f} crc={zlib.crc32(pcm):08x} capture_us={start+10000*f+5000} irq=0')
        lines.extend([
            f'[AUDIOPCM] CYCLE_NATIVE version=1 index={c} parent=7 generation={g} result=0 native_epoch=3 rx_epoch={g} captured_us={start+170000} source_valid=1 source_counter={100+c*100} source_observed_us={start+100} source_after_us={start+3000} free=2 queued=0 inflight=0 done=0 paused=1 scope=paused-TX-archived-assembler-ISO-retained irq=0',
            f'[AUDIOPCM] CYCLE_TRANSPORT version=1 index={c} generation={g} tx_attempts=12 tx_accepted=12 tx_rejected=0 rx_mapped_total={n} clock_errors_total=0 rx_accepted={n} rx_delivered={n} rx_expired=0 rx_cancelled=0 rx_epochs={g} scope=TX-stream-RX-parent-cumulative irq=0',
            f'[AUDIOPCM] CYCLE_PERIODIC version=1 index={c} generation={g} push_attempts={n} push_accepted={n} push_late=0 push_full=0 push_invalid=0 push_duplicate=0 push_stale=0 push_clock=0 push_other=0 dispatches={n} dispatch_valid={g*8} dispatch_invalid=0 dispatch_incomplete=0 dispatch_late={g*4} scope=parent-archived-causes irq=0'])
    data=data.replace(b'SERVICE_CHANNEL_RETIRED generation=1',b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=7 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0')
    timed=cycle_time_trace().replace(b'bytes=320',b'bytes=1440')
    for tag in _CYCLE_SCHEMAS:timed=timed.replace(tag.encode()+b' version=1',tag.encode()+b' version=2')
    timed=timed.replace(b'generation=1 start_us=',b'generation=1 request_us=999900 start_us=').replace(
        b'generation=2 start_us=',b'generation=2 request_us=1999900 start_us=').replace(
        b'scope=accepted-START-to-completed-STOP-local',b'scope=accepted-request-to-completed-STOP-local')
    data+=timed
    data=data.replace(b'unknown=1 valid=0 content_invalid=1 incomplete=1 host_late=1',
        b'unknown=0 valid=0 content_invalid=0 incomplete=0 host_late=0')
    replacements={
        'RX_NATIVE':'descriptors=24 errors=0 valid=24 queued=24 delivered=24 released=24 overflow=0 invalid=0 stale=0 used=0 high=1 missing_done=0 masked=0 error_or=0 first_error=0 last_status=32896',
        'RX_SERVICE':'seen=24 foreign=0 prestart=0 stopped=0 faulted=0 stale=0 invalid=0 pushed=24 push_failed=0',
        'RX_PERIODIC':'fragments=1 accepted=12 delivered=12 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 used=0',
        'RX_PERIODIC_TOTAL':'epochs=2 active=0 accepted=24 delivered=24 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 high=1 used=0',
        'RX_PUBLIC':'ingress=24 accepted=24 delivered=24 consumed=20 reject_state=0 reject_stale=0 reject_invalid=0 reject_late=0 reject_duplicate=0 reject_full=0 cancel_before=0 cancel_after=0 expire_before=0 expire_after=4 used=0'}
    for tag,fields in replacements.items():
        data=re.sub(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\n]+\n',b'[AUDIOPCM] '+tag.encode()+b' '+fields.encode()+b' irq=0\n',data,flags=re.M)
    data=re.sub(rb'^\[AUDIOPCM\] END [^\n]+\n',f'[AUDIOPCM] END node={node} fault=0 submitted=24 skipped=0 rejected=0 received=24 bad=0 duplicate=0 sent=0 tx_error=24 consumed=20 zero=0 irq=0\n'.encode(),data,flags=re.M)
    data+=('\n'.join(lines)+'\n[AUDIOPCM] TX_LEDGER generation=7 valid=1 submitted=24 programmed=24 returned=24 cancelled=0 expired=0 security=0 collected=24 queued=0 inflight=0 done=0 irq=0\n').encode()
    return data


class TimedRestartEvidence(unittest.TestCase):
    fmt=dict(sample_rate_hz=48000,interval_us=10000,sdu_bytes=1440,bits=24,channels=1,signed_samples=1,little_endian=1)
    def test_new_actual_native_custody_is_required_for_distinct_PD_copy_counts(self):
        from test_rx_custody_evidence import fixture
        data=timed_trace(1).replace(b'queued=24 delivered=24 released=24',b'queued=24 delivered=24 released=28')
        self.assertFalse(timed_restart_observation(data,1,self.fmt)['observation_pass'])
        self.assertFalse(timed_restart_observation(data,1,self.fmt,native_custody_version=1)['observation_pass'])
        rows=fixture().splitlines(True);data+=rows[0]+rows[2]
        current=timed_restart_observation(data,1,self.fmt,native_custody_version=1)
        self.assertTrue(current['observation_pass'],current['errors'])
        self.assertEqual(current['rx_balance']['native_custody']['record']['blocked'],4)
        self.assertFalse(timed_restart_observation(data,1,self.fmt)['observation_pass'])
        self.assertFalse(timed_restart_observation(data.replace(b'copy_retired=24',b'copy_retired=23'),1,self.fmt,native_custody_version=1)['observation_pass'])
        with self.assertRaises(ValueError):timed_restart_observation(data,1,self.fmt,native_custody_version=True)
    def test_distinct_air_unknown_formal_content_and_expiry(self):
        for node in (1,2):
            r=timed_restart_observation(timed_trace(node),node,self.fmt)
            self.assertTrue(r['observation_pass'],r['errors'])
            self.assertFalse(r['full_acceptance']);self.assertFalse(r['legacy_1s_plaintext_pass'])
            self.assertEqual(r['periodic_deltas'][1]['dispatch_late'],4)
            self.assertEqual(r['timing']['streams'][1]['rx']['expire_after'],4)
    def test_wrong_generation_counter_capacity_retirement_and_witness(self):
        data=timed_trace(1)
        for old,new in ((b'native_epoch=3 rx_epoch=2',b'native_epoch=4 rx_epoch=2'),
            (b'rx_epoch=2 captured',b'rx_epoch=1 captured'),(b'source_counter=200',b'source_counter=100'),
            (b'result=0 native_epoch',b'result=-5 native_epoch'),(b'free=2 queued=0',b'free=1 queued=0'),
            (b'paused=1',b'paused=0'),(b'collected=24',b'collected=23'),(b'txpd=0',b'txpd=1'),
            (b'push_attempts=24',b'push_attempts=12'),(b'tx_accepted=12',b'tx_accepted=11'),
            (b'seq=0 frame=0',b'seq=0 frame=1'),(b'source_valid=1',b'source_valid=0'),
            (b'captured_us=2170000',b'captured_us=2169999'),
            (b'released=24',b'released=23'),(b'RX_PUBLIC ingress=24',b'RX_PUBLIC ingress=25'),
            (b'RX_PERIODIC_TOTAL epochs=2 active=0 accepted=24',b'RX_PERIODIC_TOTAL epochs=2 active=0 accepted=25')):
            self.assertFalse(timed_restart_observation(data.replace(old,new),1,self.fmt)['observation_pass'],(old,new))
        for line in data.splitlines(True):
            if b'CYCLE_NATIVE ' in line or b'CYCLE_TRANSPORT ' in line or b'CYCLE_PERIODIC ' in line:
                self.assertFalse(timed_restart_observation(data+line,1,self.fmt)['observation_pass'])
                self.assertFalse(timed_restart_observation(data.replace(line,b''),1,self.fmt)['observation_pass'])
        self.assertFalse(timed_restart_observation(data+b'[AUDIOPCM] BOOT duplicate\n',1,self.fmt)['observation_pass'])
        self.assertFalse(timed_restart_observation(data+b'[AUDIOCTRL] FAIL injected\n',1,self.fmt)['observation_pass'])
        self.assertFalse(timed_restart_observation(data.replace(b'fault=0 submitted',b'fault=-3 submitted'),1,self.fmt)['observation_pass'])
        with self.assertRaises(ValueError):timed_restart_observation(data,1,dict(self.fmt,bits=16))
    def test_pair_keeps_failures_and_never_subtracts_two_clocks(self):
        import copy
        boards={str(n):timed_restart_observation(timed_trace(n),n,self.fmt) for n in (1,2)}
        r=timed_restart_pair(boards);self.assertTrue(r['observation_pass'],r)
        self.assertFalse(r['full_acceptance']);self.assertIsNone(r['end_to_end_latency_us'])
        self.assertEqual(r['directions'][0]['formal_callback_ratio'],1)
        self.assertEqual(r['directions'][0]['formal_before_local_cutoff_ratio'],0)
        self.assertEqual(r['directions'][1]['content_valid_sink_callbacks'],8)
        shifted=copy.deepcopy(boards)
        for row in shifted['2']['timing']['records']['CYCLE_SOURCE']:
            for key in ('first_us','last_us','stop_observed_us'):row[key]+=10**12
        self.assertEqual(r,timed_restart_pair(shifted))
        bad=copy.deepcopy(boards);bad['2']['legacy_cycle_counts'][1]['received']=25
        self.assertFalse(timed_restart_pair(bad)['observation_pass'])
        with self.assertRaises(ValueError):timed_restart_pair({'1':boards['1'],'2':boards['1']})
    def test_explicit_start_budget_separates_api_observation_from_wire(self):
        data=timed_trace(1);rows=[]
        for i in range(2):
            base=1000000+i*1000000
            fields=dict(version=1,index=i,parent=7,generation=i+1,token=4+i*2,result=0,valid=1,
                complete=1,saturated=0,clock_errors=0,request_us=base-80,first_poll_us=base-70,
                last_poll_us=base-20,request_first_us=base-60,request_last_us=base-60,reject_last_us=0,
                response_us=base-10,sink_us=base-20,source_us=base-10,completed_us=base-5,
                polls0=1,polls1=1,polls2=0,gap0_us=0,gap1_us=50,gap2_us=0,attempts=1,rejections=0)
            rows.append(('[AUDIOPCM] CYCLE_START '+' '.join(f'{k}={v}' for k,v in fields.items())+
                ' scope=coordinator-task-observations-not-wire-arrival irq=0\n').encode())
        data+=b''.join(rows)
        self.assertFalse(timed_restart_observation(data,1,self.fmt)['observation_pass'])
        r=timed_restart_observation(data,1,self.fmt,start_budget_version=1)
        self.assertTrue(r['observation_pass'],r['errors']);s=r['start_budget']
        self.assertFalse(s['physical_bound_verified']);self.assertFalse(s['full_acceptance'])
        self.assertEqual(s['metrics'][0]['response_to_completion_us'],5)
        self.assertEqual(s['metrics'][0]['completion_to_public_start_observation_us'],5)
        for bad in (data.replace(rows[0],b''),data+rows[0],data.replace(b'polls1=1',b'polls1=0'),
                data.replace(b'complete=1',b'complete=0'),data.replace(b'saturated=0',b'saturated=1'),
                data.replace(b'clock_errors=0 request_us=',b'clock_errors=1 request_us='),
                data.replace(b'response_us=999990',b'response_us=1000001'),
                data.replace(b'gap1_us=50',b'gap1_us=51'),data.replace(b'token=4',b'token=0'),
                data.replace(b'CYCLE_START version=1 index=0 parent=7',b'CYCLE_START version=1 index=0 parent=8')):
            self.assertFalse(timed_restart_observation(bad,1,self.fmt,start_budget_version=1)['observation_pass'])
        with self.assertRaises(ValueError):timed_restart_observation(data,1,self.fmt,start_budget_version=True)


class PendingStartRxEvidence(unittest.TestCase):
    def test_exact_versions_counts_and_real_start_window(self):
        from pcm_restart_evidence import pending_start_rx_observation
        windows=[dict(index=i,parent=7,generation=i+1,request_us=10000+i*100000) for i in range(2)]
        starts=[dict(completed_us=w['request_us']+5000) for w in windows]
        data=''.join(f"[AUDIOPCM] CYCLE_PENDING_RX version=1 index={i} parent=7 generation={i+1} queries=8 eligible=5 empty=3 arm_requests=2 due_passes=3 guard_busy=1 errors=0 first_arm_return_us={w['request_us']+1000} first_due_us={w['request_us']+3000} scope=accepted-START-native-RX-wake-not-completion irq=0\n" for i,w in enumerate(windows)).encode()
        r=pending_start_rx_observation(data,windows,starts,1)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(pending_start_rx_observation(data,windows,starts,0)['observation_pass'])
        for old,new in ((b'eligible=5',b'eligible=6'),(b'guard_busy=1',b'guard_busy=4'),(b'generation=1',b'generation=2'),
                        (b'errors=0',b'errors=1'),(b'first_arm_return_us=11000',b'first_arm_return_us=16000')):
            self.assertFalse(pending_start_rx_observation(data.replace(old,new),windows,starts,1)['observation_pass'])
        self.assertFalse(pending_start_rx_observation(data+data.splitlines(True)[0],windows,starts,1)['observation_pass'])
        self.assertTrue(pending_start_rx_observation(data.replace(b'CYCLE_PENDING_RX version=1',b'CYCLE_PENDING_RX version=2'),windows,starts,2)['observation_pass'])
        self.assertFalse(pending_start_rx_observation(data,windows,starts,2)['observation_pass'])
        for v in (True,3,'1'):
            with self.assertRaises(ValueError):pending_start_rx_observation(data,windows,starts,v)


class StartHoldEvidence(unittest.TestCase):
    def test_controlled_hold_requires_real_no_callback_interval_and_owned_fire(self):
        from pcm_restart_evidence import start_hold_observation
        w=[dict(index=0,parent=1,generation=2,request_us=1000)]
        a=[dict(token=9,response_us=2000,completed_us=30000)]
        pending=dict(records=[dict(arm_requests=2,due_passes=2)])
        row=b'[AUDIOPCM] CYCLE_START_HOLD version=1 index=0 parent=1 generation=2 token=9 effective_us=25000 ready_us=3000 until_us=28000 deadline_us=2001000 polls=5 accepted_before=10 accepted_after=13 delivered_before=8 delivered_after=8 have_pending=1 first_sequence=65535 timer_result=0 timer_generation=2 fire_generation=2 fire_token=77 fire_due_us=20000 fire_us=20100 scope=verified-ready-to-real-completion-task-observations irq=0\n'
        sample=b'[AUDIOPCM] CYCLE_SAMPLE cycle=0 generation=2 seq=65535 frame=0 crc=12345678 capture_us=31000 irq=0\n'
        data=row+sample;r=start_hold_observation(data,2,w,a,pending,1,2,25000)
        self.assertTrue(r['observation_pass']);self.assertTrue(r['early_rx_covered']);self.assertFalse(r['full_acceptance'])
        for old,new in ((b'delivered_after=8',b'delivered_after=9'),(b'until_us=28000',b'until_us=29000'),
                        (b'token=9',b'token=10'),(b'deadline_us=2001000',b'deadline_us=29000')):
            self.assertFalse(start_hold_observation(data.replace(old,new),2,w,a,pending,1,2,25000)['observation_pass'])
        for changed in (data.replace(b'fire_generation=2',b'fire_generation=1'),data.replace(sample,b''),data.replace(b'timer_result=0',b'timer_result=-3')):
            result=start_hold_observation(changed,2,w,a,pending,1,2,25000)
            self.assertTrue(result['observation_pass']);self.assertFalse(result['early_rx_covered'])
        self.assertFalse(start_hold_observation(data,2,w,a,pending,0,None,0)['observation_pass'])
        for value in (True,2,'1'):
            with self.assertRaises(ValueError):start_hold_observation(data,2,w,a,pending,value,2,25000)

class TimedStoppedTxArchive(unittest.TestCase):
    def test_explicit_timed_manifest_needs_archive_and_legacy_replays_without_it(self):
        fmt=dict(sample_rate_hz=48000,interval_us=10000,sdu_bytes=1440,bits=24,channels=1,signed_samples=1,little_endian=1)
        data=timed_trace(1);old=timed_restart_observation(data,1,fmt)
        self.assertTrue(old['observation_pass'])
        self.assertFalse(timed_restart_observation(data,1,fmt,cycle_reject_version=1)['observation_pass'])
        lines=[]
        for t,w in zip(old['records']['CYCLE_TRANSPORT'],old['timing']['records']['CYCLE_TIME']):
            row=dict(version=1,index=t['index'],parent=w['parent'],generation=w['generation'],valid=1,
                attempts=t['tx_attempts'],accepted=t['tx_accepted'],rejected=t['tx_rejected'])
            row.update({k:0 for k in TX_REJECT_STAGES+TX_REJECT_CODES});row.update(assigned=t['tx_accepted'],entry_late=0,clock_late=0,scope='TX-stream-existing-counters',irq=0)
            lines.append('[AUDIOPCM] CYCLE_TX_REJECT '+' '.join(f'{k}={v}' for k,v in row.items())+'\n')
        newdata=data+''.join(lines).encode();new=timed_restart_observation(newdata,1,fmt,cycle_reject_version=1)
        self.assertTrue(new['observation_pass'],new['errors']);self.assertFalse(new['full_acceptance'])
        self.assertFalse(timed_restart_observation(newdata,1,fmt)['observation_pass'])
        for v in (False,True,2):
            with self.assertRaises(ValueError):timed_restart_observation(data,1,fmt,cycle_reject_version=v)


class StoppedTxRejectionEvidence(unittest.TestCase):
    def fixture(self):
        windows=[dict(parent=7,generation=g) for g in (2,3)]
        transport=[dict(index=i,generation=g,tx_attempts=7+i,tx_accepted=2+i,tx_rejected=5) for i,g in enumerate((2,3))]
        rows=[]
        for i,g in enumerate((2,3)):
            q=dict(version=1,index=i,parent=7,generation=g,valid=1,attempts=7+i,accepted=2+i,rejected=5)
            q.update({k:0 for k in TX_REJECT_STAGES+TX_REJECT_CODES});q.update(clock=1,select=2,publish=2,expired=4,clock_sample=1,assigned=6+i,entry_late=1,clock_late=2)
            q.update(scope='TX-stream-existing-counters',irq=0);rows.append(q)
        return rows,windows,transport
    def encode(self,rows):return ''.join('[AUDIOPCM] CYCLE_TX_REJECT '+' '.join(f'{k}={v}' for k,v in r.items())+'\n' for r in rows).encode()
    def test_per_stream_marginals_and_legacy_default_do_not_prove_packet_causes(self):
        rows,w,t=self.fixture();q=cycle_tx_reject_observation(self.encode(rows),w,t,1)
        self.assertTrue(q['observation_pass'],q);self.assertFalse(q['per_SDU_cause_proven']);self.assertFalse(q['full_acceptance'])
        self.assertNotEqual(q['records'][0]['attempts'],q['records'][1]['attempts'])
        self.assertTrue(cycle_tx_reject_observation(b'',w,t,0)['observation_pass'])
        self.assertFalse(cycle_tx_reject_observation(self.encode(rows),w,t,0)['observation_pass'])
        for v in (False,True,2,-1):
            with self.assertRaises(ValueError):cycle_tx_reject_observation(b'',w,t,v)
    def test_missing_malformed_owner_counts_context_and_transport_fail_closed(self):
        good,w,t=self.fixture()
        for k,v in [('version',2),('index',1),('parent',8),('generation',3),('valid',0),('attempts',8),('accepted',3),('rejected',4),('group',1),('expired',3),('assigned',1),('entry_late',3),('clock_late',5),('irq',1),('scope','native-lifetime'),('busy',-1),('publish',2**32)]:
            rows=copy.deepcopy(good);rows[0][k]=v
            with self.subTest(k=k,v=v):self.assertFalse(cycle_tx_reject_observation(self.encode(rows),w,t,1)['observation_pass'])
        raw=self.encode(good)
        for data in (b'',self.encode(good[:1]),raw+self.encode(good[:1]),raw.replace(b'valid=1',b'valid=1 valid=1',1),raw.replace(b'expired=4',b'expired=4 extra=0',1),raw[:-1]):
            self.assertFalse(cycle_tx_reject_observation(data,w,t,1)['observation_pass'])
        for key in ('tx_attempts','tx_accepted','tx_rejected'):
            broken=copy.deepcopy(t);broken[0][key]+=1
            self.assertFalse(cycle_tx_reject_observation(raw,w,broken,1)['observation_pass'])
