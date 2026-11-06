"""Synthetic counterexamples, never a hardware acceptance claim."""
import struct
import unittest
import zlib
from pcm_restart_evidence import restart_observation,cycle_time_observation,_CYCLE_SCHEMAS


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
