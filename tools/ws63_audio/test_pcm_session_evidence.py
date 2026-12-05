"""Synthetic evidence and counterexamples only; no device access."""
import re
import struct
import unittest
import zlib
from pcm_session_evidence import pcm_session_checks,pcm_session_pair_matches,fault_pool_checks,tx_credit_checks,tx_notification_checks,cadence_observation,deadline_observation,fault_deadline_checks,rx_phase_observation,rx_error_observation,pcm_boot_epoch,rx_tracking_observation
from service_config_evidence import vectors
from analyze_control import iob_reject_payload
from test_service_channel_evidence import deferred_release_trace


def trace(node,role=None,retry=False):
    role=node-1 if role is None else role
    req={1:vectors(3,1,1)[0].hex(),2:'02020102',3:'030102',4:'04020102',5:'050201010201'}
    rsp={op:(bytes((3,1,2,0)) if op==3 else bytes((op,2,1,0,2,0))).hex() for op in req}
    out=[f'SERVICE_CHANNEL_BIND generation=1 role={role} irq=0']
    def local(op):out.append(f'SERVICE_LOCAL opcode={op} error=0 request={req[op]} response={rsp[op]} irq=0')
    def call(op,negative=False):
        out.append(f'SERVICE_REMOTE_CALL opcode={op} handle=33 value={req[op]} irq=0')
        out.append(f'SERVICE_REMOTE_REPLY opcode={op} handle=33 value={"0301020c" if negative else rsp[op]} irq=0')
    def served(op):out.append(f'PCM_CONFIG_SERVE handle=17 error=0 ap1=7 ap2=7 request={req[op]} response={rsp[op]} irq=0')
    def media(op,negative=False):
        epoch=0 if negative else op
        out.append(f'SERVICE_MEDIA_REQUEST handle=17 epoch={epoch} error=0 value={req[op]} irq=0')
        out.append(f'SERVICE_MEDIA_REPLY epoch={epoch} error=0 value={"0301020c" if negative else rsp[op]} irq=0')
    def event(op,state,g=1):out.append(f'[AUDIOPCM] EVENT type=0 op={op} result=0 state={state} sync=0 generation={g} irq=0')
    event(0,1)
    if node==1:local(1);call(1)
    else:served(1)
    event(1,2)
    if node==1:
        if role==0:call(2);local(2)
        else:local(2);call(2)
    else:served(2)
    out.append(f'SERVICE_CHANNEL_READY generation=1 epoch=1 role={role} handle=3 associated=3 tx=1 rx=1 observed_generation=1 status=32768 irq=0 wire={iob_reject_payload(10000,True).hex()} map=ffffffffffffffffff0f')
    event(2,3)
    if retry:call(3,True);media(3,True)
    call(3);media(3);event(3,4)
    for frame in range(4):
        offset=0x8002 if node==1 else 0x1001
        pcm=struct.pack('<160H',*((offset+frame*160+j)&65535 for j in range(160)))
        out.append(f'[AUDIOPCM] SAMPLE seq={frame} frame={frame} bytes=320 crc={zlib.crc32(pcm):08x} quality=0 irq=0')
    if node==1:local(4);call(4)
    else:media(4)
    event(4,3,2)
    if node==1:call(5)
    else:served(5)
    out.append(f'SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued={int(node==2)} term_ack={int(node==2)} term_rx={int(node==1)} term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0')
    if node==1:local(5)
    event(5,0,3)
    out.extend([f'[AUDIOPCM] END node={node} fault=0 submitted=300 skipped=0 rejected=0 received=300 bad=0 duplicate=0 sent=300 tx_error=0 consumed=294 zero=0 irq=0',
        '[AUDIOPCM] STATS rx_bytes=96000 rx_late=0 rx_duplicate=0 rx_reordered=0 rx_overflow=0 tx_used=0 rx_used=0 credits=2 tx_high=2 rx_high=7 verified=0 unverified=294 local_max_us=60000',
        '[AUDIOPCM] HOST_STACK tid=15 size=8192 peak=5000 current=640 overflow=0 irq=0',
        'PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0'])
    return ('\n'.join(out)+'\n').encode()


class PublicPCMEvidence(unittest.TestCase):
    def test_deferred_release_requires_retirement_before_response(self):
        def check(data,node):
            return pcm_session_checks(data,node,node-1,{'local_method':17,'peer_method':33},{'peer_media':1})
        boards={}
        for node in (1,2):
            checks,row=check(deferred_release_trace(trace(node)),node)
            self.assertTrue(all(checks.values()),checks)
            self.assertEqual(row,check(trace(node),node)[1])
            boards[node]={'node':node,'pcm_session':row}
        self.assertTrue(pcm_session_pair_matches(boards))
        data=deferred_release_trace(trace(2))
        response=b'SERVICE_MEDIA_REPLY epoch=5 error=0 value=050201000200 irq=0\n'
        early=data.replace(response,b'').replace(b'SERVICE_CHANNEL_RETIRED ',response+b'SERVICE_CHANNEL_RETIRED ')
        for damaged in (early,data.replace(response,b''),data.replace(b'REPLY epoch=5',b'REPLY epoch=6'),
                data.replace(b'deferred=1',b'deferred=2'),data.replace(b'CONTRACT generation=1',b'CONTRACT generation=2'),
                data+data.splitlines(keepends=True)[0],data.replace(b'term_ack=1',b'term_ack=0')):
            self.assertFalse(all(check(damaged,2)[0].values()))
        self.assertFalse(check(data.replace(b'tx_error=0',b'tx_error=300'),2)[0]['pcm_tx_success'])

    def test_native_fragment_probe_never_certifies_pcm(self):
        for marker,manifest in ((b'HCI_FRAGMENT_PROBE retained=1\n',False),(b'',True),(b'HCI_FRAGMENT_PROBE_RESULT pass=1\n',True)):
            checks,_=pcm_session_checks(trace(1)+marker,1,0,{'local_method':17,'peer_method':33},{'peer_media':1},diagnostic_build=manifest)
            self.assertFalse(checks['pcm_no_diagnostic_substitute'])
            self.assertFalse(all(checks.values()))
    def test_fault_deadline_does_not_certify_pcm_or_rx_recovery(self):
        import json
        import tempfile
        from pathlib import Path
        from analyze_control import analyze
        data=(b'[AUDIOCTRL] BOOT\n[AUDIOPCM] BOOT fault_deadline=1\n'
              b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
              b'[AUDIOPCM] EVENT type=3 op=4 result=-3 state=7 sync=3 generation=1 irq=0\n'
              b'HOST_STACK_PHASE phase=7 point=0\nHOST_STACK_PHASE phase=8 point=0\n')
        for i,t in enumerate((0,2002,5002)):
            data+=f'[AUDIOPCM] FAULT_POOLS sample={i} elapsed_ms={t} tx_used=0 rx_used=0 credits=2 rx_cancelled=0 native_rx=0 txpd=0 buffers=0 queued=0 inflight=0 completed=0 irq=0\n'.encode()
            data+=f'[AUDIOPCM] FAULT_DEADLINE sample={i} elapsed_ms={t} arms=24 fired=23 cancelled=1 stale=0 errors=0 early=0 allocated=1 active=0 armed=0 generation=1 late_max_us=80 deadline_signals=23 irq=0\n'.encode()
        self.assertTrue(fault_deadline_checks(data)['pass'])
        self.assertFalse(fault_pool_checks(data)['pass']) # no RX cancellation exercise
        for old,new in ((b'arms=24',b'arms=25'),(b'active=0',b'active=1'),(b'armed=0',b'armed=1'),
                        (b'errors=0',b'errors=1'),(b'allocated=1',b'allocated=0'),(b'early=0',b'early=24'),
                        (b'deadline_signals=23',b'deadline_signals=24'),(b'irq=0',b'irq=1'),
                        (b'generation=1',b'generation=2'),(b'elapsed_ms=5002',b'elapsed_ms=2001'),
                        (b'sample=2',b'sample=1'),(b'stale=0',b'stale=1')):
            self.assertFalse(fault_deadline_checks(data.replace(old,new,1))['pass'],old)
        for bad in (b'',data+data,data+b'[AUDIOCTRL] BOOT\n',
                    b'\n'.join(x for x in data.split(b'\n') if b'FAULT_DEADLINE' not in x)):
            self.assertFalse(fault_deadline_checks(bad)['pass'])
        # The analyzer requires actual peer injection; timer-only PASS must never
        # override global PCM or the separately unmet pending-RX cleanup check.
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            for executed in (False,True):
                (out/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{'node':1,'pcm_session_audit':True}},
                    'fault_injection':{'serial':'305','executed':executed,'exit':0}}))
                (out/'301.uart.bin').write_bytes(data)
                result=analyze(out)
                self.assertFalse(result['pass'])
                self.assertFalse(result['fault_pool_observation']['301']['pass'])
                self.assertEqual(result['fault_deadline_observation']['301']['pass'],executed)
            (out/'301.uart.bin').write_bytes(b'\n'.join(x for x in data.split(b'\n') if b'FAULT_DEADLINE' not in x))
            self.assertFalse(analyze(out)['fault_deadline_observation']['301']['pass'])

    def test_deadline_lease_and_arm_accounting_is_not_pcm_success(self):
        data=(b'[AUDIOPCM] DEADLINE arms=301 fired=299 cancelled=2 stale=1 errors=0 early=3 allocated=1 active=0 armed=0 generation=1 late_max_us=78 irq=0\n'
              b'[AUDIOPCM] TX_WAKE signals=999 deadline_signals=299 irq=0\n')
        self.assertTrue(deadline_observation(data)['pass'])
        for old,new in [(b'arms=301',b'arms=300'),(b'active=0',b'active=1'),(b'armed=0',b'armed=1'),
                        (b'errors=0',b'errors=1'),(b'allocated=1',b'allocated=2'),(b'early=3',b'early=300'),
                        (b'deadline_signals=299',b'deadline_signals=300'),(b'irq=0',b'irq=1')]:
            self.assertFalse(deadline_observation(data.replace(old,new))['pass'],old)
        self.assertFalse(deadline_observation(data+data)['pass'])
    def test_independent_source_deadline_must_retire_and_balance_both_wakes(self):
        host=b'[AUDIOPCM] DEADLINE arms=313 fired=309 cancelled=4 stale=1 errors=0 early=3 allocated=1 active=0 armed=0 generation=2 late_max_us=78 irq=0\n'
        source=b'[AUDIOPCM] DEADLINE_SOURCE version=1 arms=612 fired=606 cancelled=6 stale=0 errors=0 early=1 allocated=1 active=0 armed=0 generation=2 late_max_us=41 irq=0\n'
        wake=b'[AUDIOPCM] TX_WAKE signals=1600 deadline_signals=915 irq=0\n'
        self.assertTrue(deadline_observation(host+source+wake,1)['pass'])
        self.assertFalse(deadline_observation(host+source+wake)['pass'])
        self.assertFalse(deadline_observation(host+wake,1)['pass'])
        self.assertFalse(deadline_observation(host+source+source+wake,1)['pass'])
        for old,new in ((b'active=0',b'active=1'),(b'generation=2',b'generation=1'),
                        (b'arms=612',b'arms=611'),(b'allocated=1',b'allocated=0')):
            self.assertFalse(deadline_observation(host+source.replace(old,new)+wake,1)['pass'])
        self.assertFalse(deadline_observation(host+source+wake.replace(b'915',b'309'),1)['pass'])
    def test_source_wake_once_requires_versioned_repeat_count(self):
        host=b'[AUDIOPCM] DEADLINE arms=4 fired=3 cancelled=1 stale=0 errors=0 early=0 allocated=1 active=0 armed=0 generation=2 late_max_us=2 irq=0\n'
        source=b'[AUDIOPCM] DEADLINE_SOURCE version=2 arms=5 fired=5 cancelled=0 stale=0 errors=0 early=1 allocated=1 active=0 armed=0 generation=2 late_max_us=20 repeat_skipped=3 irq=0\n'
        wake=b'[AUDIOPCM] TX_WAKE signals=8 deadline_signals=8 irq=0\n'
        data=host+source+wake
        result=deadline_observation(data,2)
        self.assertTrue(result['pass'])
        self.assertEqual(result['source_rows'][0]['repeat_skipped'],3)
        self.assertFalse(deadline_observation(data,1)['pass'])
        self.assertFalse(deadline_observation(data.replace(b' repeat_skipped=3',b''),2)['pass'])
        self.assertFalse(deadline_observation(data.replace(b'repeat_skipped=3',b'repeat_skipped=4294967296'),2)['pass'])
        cadence=source.replace(b'version=2',b'version=3').replace(b' irq=0',b' cadence_arms=2 irq=0')
        self.assertTrue(deadline_observation(host+cadence+wake,3)['pass'])
        self.assertFalse(deadline_observation(data,3)['pass'])
        self.assertFalse(deadline_observation(host+cadence+wake,2)['pass'])
        self.assertFalse(deadline_observation(host+cadence.replace(b'cadence_arms=2',b'cadence_arms=6')+wake,3)['pass'])

    def test_cadence_and_raw_rx_are_separate_observations(self):
        data=(b'[AUDIOPCM] END node=1 fault=0 submitted=4 skipped=2 rejected=1 received=3 rest\n'
              b'[AUDIOPCM] SOURCE_TIMING polls=10 attempts=5 skip_events=1 records=1 gap_max_us=30000 phase_sum_us=1500 phase_max_us=500 scope=local-tcxo irq=0\n'
              b'[AUDIOPCM] SOURCE_SKIP sample=0 index=3 missed=2 elapsed_us=30321 gap_us=30000 irq=0\n'
              b'[AUDIOPCM] RX_NATIVE descriptors=8 errors=3 valid=5 queued=4 delivered=3 released=4 overflow=0 invalid=0 stale=1 used=0 high=1 missing_done=1 masked=3 error_or=32771 first_error=32769 last_status=32768 irq=0\n')
        self.assertTrue(cadence_observation(data)['pass'])
        for old,new in [(b'attempts=5',b'attempts=4'),(b'records=1',b'records=2'),(b'missed=2',b'missed=1'),
                        (b'sample=0',b'sample=1'),(b'index=3',b'index=4'),(b'gap_us=30000',b'gap_us=40000'),
                        (b'phase_max_us=500',b'phase_max_us=10000'),(b'valid=5',b'valid=6'),
                        (b'masked=3',b'masked=4'),(b'queued=4',b'queued=5'),(b'first_error=32769',b'first_error=32772'),
                        (b'received=3',b'received=4'),(b'irq=0',b'irq=1')]:
            self.assertFalse(cadence_observation(data.replace(old,new))['pass'],old)
        self.assertFalse(cadence_observation(data+data)['pass'])
        self.assertFalse(cadence_observation(data.split(b'[AUDIOPCM] RX_NATIVE')[0])['pass'])
        # Observation does not create any of the actual PCM success checks.
        self.assertNotIn('pcm_tx_success',cadence_observation(data)['checks'])
    def test_late_source_skip_uses_recorded_timeline_not_ten_second_cutoff(self):
        for period,index in ((10000,1000),(10000,430000),(20000,2160000)):
            # Last attempted index=index, with two intentionally missed source
            # periods. These are valid failure observations, never loss-free PCM.
            attempts=index-1
            elapsed=index*period+321
            data=(f'[AUDIOPCM] END node=1 fault=0 submitted={attempts-1} skipped=2 rejected=1 received=3 rest\n'
                  f'[AUDIOPCM] SOURCE_TIMING polls={attempts} attempts={attempts} skip_events=1 records=1 gap_max_us={3*period} phase_sum_us=500 phase_max_us=500 scope=local-tcxo irq=0\n'
                  f'[AUDIOPCM] SOURCE_SKIP sample=0 index={index} missed=2 elapsed_us={elapsed} gap_us={3*period} irq=0\n'
                  '[AUDIOPCM] RX_NATIVE descriptors=8 errors=3 valid=5 queued=4 delivered=3 released=4 overflow=0 invalid=0 stale=1 used=0 high=1 missing_done=1 masked=3 error_or=32771 first_error=32769 last_status=32768 irq=0\n').encode()
            self.assertTrue(cadence_observation(data,period)['pass'])
            for bad in (
                data.replace(f'index={index} missed'.encode(),f'index={index+1} missed'.encode()).replace(
                    f'elapsed_us={elapsed}'.encode(),f'elapsed_us={elapsed+period}'.encode()),
                data.replace(f'elapsed_us={elapsed}'.encode(),f'elapsed_us={elapsed&0xffffffff}'.encode()) if elapsed>0xffffffff else data.replace(b'elapsed_us=',b'elapsed_us=-'),
                data.replace(b'missed=2',f'missed={index+1}'.encode()),
                data.replace(b'sample=0',b'sample=1'),
            ):
                self.assertFalse(cadence_observation(bad,period)['pass'])
            self.assertNotIn('pcm_tx_success',cadence_observation(data,period)['checks'])
    def test_fault_pool_evidence_is_narrow_and_requires_real_snapshots(self):
        data=b'[AUDIOCTRL] BOOT\nHOST_STACK_PHASE phase=7 point=0\nHOST_STACK_PHASE phase=8 point=0\n'
        data+=b''.join(f'[AUDIOPCM] FAULT_POOLS sample={i} elapsed_ms={t} tx_used=0 rx_used=0 credits=2 rx_cancelled=6 native_rx=0 txpd=0 buffers=0 queued=0 inflight=0 completed=0 irq=0\n'.encode()
            for i,t in enumerate([0,2004,5001]))
        self.assertTrue(fault_pool_checks(data)['pass'])
        for old,new in [(b'rx_used=0',b'rx_used=1'),(b'txpd=0',b'txpd=2'),(b'inflight=0',b'inflight=1'),
                        (b'credits=2',b'credits=1'),(b'rx_cancelled=6',b'rx_cancelled=0'),
                        (b'elapsed_ms=2004',b'elapsed_ms=1000'),(b'irq=0',b'irq=1'),
                        (b'sample=2',b'sample=1'),(b'phase=8',b'phase=9')]:
            self.assertFalse(fault_pool_checks(data.replace(old,new))['pass'])
        self.assertFalse(fault_pool_checks(data+b'[AUDIOCTRL] BOOT\n')['pass'])
    def parse(self,data,node,role=None):
        return pcm_session_checks(data,node,node-1 if role is None else role,{'local_method':17,'peer_method':33},{'peer_media':1})
    def test_phase_watermarks_required_when_advertised(self):
        phases=b''.join(f'[AUDIOPCM] HOST_STACK_PHASE phase={phase} point={point} tid=15 size=8192 peak=5000 current=640 overflow=0 irq=0\n'.encode()
                        for phase,point in [(p,1) for p in range(7)]+[(8,0)])
        data=b'stack_phases=1\n'+trace(1)+phases
        self.assertTrue(all(self.parse(data,1)[0].values()))
        for bad in (data.replace(b'phase=2 point=1',b'phase=9 point=1'),
                    data.replace(b'peak=5000 current=640',b'peak=7169 current=640'),
                    data.replace(b'stack_phases=1',b''),
                    data.replace(b'phase=6 point=1',b'phase=6 point=2'),
                    b'stack_phases=1\n'+trace(1)):
            self.assertFalse(self.parse(bad,1)[0]['pcm_host_stack_phases'])
    def test_both_roles_and_legitimate_negative_start_retry(self):
        for reverse in (False,True):
            for retry in (False,True):
                boards={}
                for n in (1,2):
                    role=2-n if reverse else n-1
                    checks,row=self.parse(trace(n,role,retry),n,role)
                    self.assertTrue(all(checks.values()),checks);boards[n]={'node':n,'pcm_session':row}
                self.assertTrue(pcm_session_pair_matches(boards))
                boards[2]['pcm_session']['responses'][0]='00'
                self.assertFalse(pcm_session_pair_matches(boards))
    def test_content_counters_and_cleanup_counterexamples(self):
        for n in (1,2):
            data=trace(n)
            for old,new in ((b'fault=0',b'fault=-3'),(b'term_failed=0',b'term_failed=1'),(b'txpd=0',b'txpd=1'),
                (b'irq=0',b'irq=1'),(b'bad=0',b'bad=1'),(b'duplicate=0',b'duplicate=1'),
                (b'tx_error=0',b'tx_error=1'),(b'received=300',b'received=0'),(b'consumed=294',b'consumed=0'),
                (b'rx_bytes=96000',b'rx_bytes=95999'),(b'quality=0',b'quality=1'),(b'frame=0',b'frame=1'),
                (b'bytes=320',b'bytes=319'),(b'op=4 result=0 state=3',b'op=4 result=0 state=4'),
                (b'SERVICE_MEDIA_REQUEST',b'MISSING'),(b'SERVICE_MEDIA_REPLY',b'MISSING'),
                (b'credits=2',b'credits=1'),(b'verified=0',b'verified=294'),
                (b'peak=5000',b'peak=7169'),(b'size=8192',b'size=4096'),(b'overflow=0 irq=0',b'overflow=1 irq=0')):
                self.assertNotEqual(data,data.replace(old,new,1),(n,old))
                self.assertFalse(all(self.parse(data.replace(old,new,1),n)[0].values()),(n,old))
            self.assertFalse(all(self.parse(data+data,n)[0].values()))
            self.assertFalse(all(self.parse(data.split(b'[AUDIOPCM] END')[0],n)[0].values()))
    def test_local_echo_and_reordered_lifecycle_are_not_success(self):
        for n in (1,2):
            data=trace(n);other=trace(3-n)
            samples=[x for x in data.splitlines(True) if b' SAMPLE ' in x]
            echoed=[x for x in other.splitlines(True) if b' SAMPLE ' in x]
            for a,b in zip(samples,echoed):data=data.replace(a,b)
            self.assertFalse(all(self.parse(data,n)[0].values()))
            data=trace(n);line=next(x for x in data.splitlines(True) if b'op=4 result=0 state=3' in x)
            self.assertFalse(all(self.parse(line+data.replace(line,b''),n)[0].values()))


class TxCreditEvidence(unittest.TestCase):
    def trace(self):
        return (b'[AUDIOPCM] TX_LEDGER generation=1 valid=1 submitted=5 programmed=3 returned=3 cancelled=1 expired=1 security=0 collected=5 free=2 queued=0 inflight=0 done=0 raw00=1 raw80=0 raw08=1 raw88=1 last8=128 last10=128 irq=0\n'+
                b''.join(f'[AUDIOPCM] TX_DELAY generation=1 stage={i} samples={n} invalid=0 sum_us=300 max_us=100 scope=local-tcxo irq=0\n'.encode() for i,n in enumerate((3,3,5))))
    def test_retired_errors_are_accounted_not_promoted_to_tx_success(self):
        result=tx_credit_checks(self.trace())
        self.assertTrue(result['pass']);self.assertEqual(result['timings'][2]['mean_us'],60)
        self.assertEqual(result['ledgers'][0]['raw80'],0)
        self.assertIn('NOT air outcome',result['scope'])
    def test_corrupt_incomplete_or_duplicate_ledgers_fail(self):
        data=self.trace()
        for old,new in ((b'valid=1',b'valid=0'),(b'submitted=5',b'submitted=6'),
                        (b'returned=3',b'returned=2'),(b'free=2',b'free=1'),
                        (b'raw88=1',b'raw88=2'),(b'invalid=0',b'invalid=1'),
                        (b'samples=5',b'samples=4'),(b'sum_us=300',b'sum_us=301'),
                        (b'stage=2',b'stage=1'),(b'irq=0',b'irq=1'),
                        (b'last10=128',b'last10=65536')):
            self.assertFalse(tx_credit_checks(data.replace(old,new))['pass'],(old,new))
        for bad in (b'',data+data,data.split(b'[AUDIOPCM] TX_DELAY')[0]):
            self.assertFalse(tx_credit_checks(bad)['pass'])
    def test_notification_does_not_promote_unknown_outcomes(self):
        data=(self.trace()+b'[AUDIO] tx_completion_notify=0\n'+
              b'[AUDIOPCM] TX_WAKE signals=4 wakes=3 rearms=1 timeouts=7 errors=0 posted=9 executed=8 coalesced=1 context_errors=0 irq=0\n'+
              b'[AUDIOPCM] TX_OUTCOME completed=0 unconfirmed=3 expired=1 cancelled=1 failed=0 irq=0\n'+
              b'[AUDIOPCM] END node=1 fault=0 submitted=5 skipped=0 rejected=0 received=2 bad=0 duplicate=0 sent=0 tx_error=5 consumed=2 zero=3 irq=0\n')
        self.assertTrue(tx_notification_checks(data)['pass'])
        for old,new in ((b'notify=0',b'notify=-3'),(b'signals=4',b'signals=3'),
                        (b'wakes=3',b'wakes=6'),(b'errors=0 posted',b'errors=1 posted'),
                        (b'context_errors=0',b'context_errors=1'),(b'irq=0',b'irq=1'),
                        (b'unconfirmed=3',b'unconfirmed=4'),(b'completed=0 unconfirmed',b'completed=3 unconfirmed'),
                        (b'tx_error=5',b'tx_error=0')):
            self.assertFalse(tx_notification_checks(data.replace(old,new))['pass'],(old,new))
        self.assertFalse(tx_notification_checks(data+data)['pass'])
        hint=b'[AUDIOPCM] SOURCE_OVERDUE_WAKE version=1 signals=1 scope=boot-level-host-hint irq=0\n'
        self.assertFalse(tx_notification_checks(data,overdue_source_version=1)['pass'])
        self.assertFalse(tx_notification_checks(data+hint)['pass'])
        with_hint=data.replace(b'signals=4',b'signals=5')+hint
        self.assertTrue(tx_notification_checks(with_hint)['pass'])
        self.assertEqual(tx_notification_checks(with_hint,overdue_source_version=1)['overdue_source_signals'],1)
        self.assertFalse(tx_notification_checks(with_hint+hint)['pass'])
        for corrupted in (hint.replace(b'irq=0',b'irq=1'),hint.replace(b'signals=1',b'signals=4294967296'),b''):
            self.assertFalse(tx_notification_checks(with_hint.replace(hint,corrupted))['pass'])
        request=hint.replace(b'version=1 signals=',b'version=2 requests=')
        retained=tx_notification_checks(data+request,overdue_source_version=2)
        self.assertTrue(retained['pass'])
        self.assertEqual(retained['overdue_source_requests'],1)
        self.assertFalse(tx_notification_checks(data+request,overdue_source_version=1)['pass'])
        self.assertFalse(tx_notification_checks(with_hint,overdue_source_version=2)['pass'])
        self.assertFalse(tx_notification_checks(data+request.replace(b'requests=1',b'requests=2'))['pass'])
        self.assertFalse(tx_notification_checks(data+request+hint)['pass'])
        modern=(data.replace(b'signals=4',b'signals=9').replace(b'context_errors=0 irq=0',b'context_errors=0 submit_signals=5 irq=0')+
                b'[AUDIOPCM] TX_PUBLIC_DELAY samples=5 invalid=0 sum_us=1000 max_us=300 scope=local-tcxo irq=0\n')
        self.assertTrue(tx_notification_checks(modern)['pass'])
        for old,new in ((b'submit_signals=5',b'submit_signals=4'),(b'samples=5 invalid=0 sum_us=1000',b'samples=4 invalid=0 sum_us=1000'),
                        (b'samples=5 invalid=0 sum_us=1000',b'samples=5 invalid=1 sum_us=1000'),
                        (b' max_us=300',b' max_us=30'),(b'TX_PUBLIC_DELAY ',b'MISSING_PUBLIC_DELAY ')):
            self.assertFalse(tx_notification_checks(modern.replace(old,new))['pass'],(old,new))


    def test_control_wakes_require_explicit_source_count(self):
        data=(self.trace()+b'[AUDIO] tx_completion_notify=0\n'+
              b'[AUDIOPCM] TX_WAKE signals=5 wakes=3 rearms=1 timeouts=7 errors=0 posted=9 executed=8 coalesced=1 context_errors=0 control_signals=1 irq=0\n'+
              b'[AUDIOPCM] TX_OUTCOME completed=0 unconfirmed=3 expired=1 cancelled=1 failed=0 irq=0\n'+
              b'[AUDIOPCM] END node=1 fault=0 submitted=5 skipped=0 rejected=0 received=2 bad=0 duplicate=0 sent=0 tx_error=5 consumed=2 zero=3 irq=0\n')
        observed=tx_notification_checks(data)
        self.assertTrue(observed['pass'])
        self.assertEqual(observed['wakes'][0]['control_signals'],1)
        self.assertEqual(observed['outcomes'][0]['unconfirmed'],3)
        for old,new in ((b' control_signals=1',b''),(b'control_signals=1',b'control_signals=0'),
                        (b'control_signals=1',b'control_signals=2'),(b'control_signals=1',b'control_signals=1 control_signals=1'),
                        (b'control_signals=1',b'control_signals=-1'),(b'signals=5 ',b'signals=4 ')):
            self.assertFalse(tx_notification_checks(data.replace(old,new))['pass'],(old,new))

    def test_rx_publication_wakes_are_separate_from_tx_retirement(self):
        from pcm_session_evidence import rx_notification_checks
        data=(self.trace()+b'[AUDIO] tx_completion_notify=0\n'+
            b'[AUDIOPCM] TX_WAKE signals=6 wakes=3 rearms=1 timeouts=7 errors=0 posted=9 executed=8 coalesced=1 context_errors=0 irq=0\n'+
            b'[AUDIOPCM] RX_WAKE signals=2 irq=0\n'+b'[AUDIOPCM] RX_NATIVE queued=2 used=0 irq=0\n'+
            b'[AUDIOPCM] TX_OUTCOME completed=0 unconfirmed=3 expired=1 cancelled=1 failed=0 irq=0\n'+
            b'[AUDIOPCM] END node=1 fault=0 submitted=5 skipped=0 rejected=0 received=2 bad=0 duplicate=0 sent=0 tx_error=5 consumed=2 zero=3 irq=0\n')
        r=rx_notification_checks(data);self.assertTrue(r['observation_pass'],r);self.assertTrue(r['exercised'])
        self.assertEqual(r['combined_notification']['outcomes'][0]['unconfirmed'],3)
        for before,after in ((b'RX_WAKE signals=2',b'RX_WAKE signals=3'),(b'queued=2 used',b'queued=1 used'),
            (b'used=0',b'used=1'),(b'signals=6 wakes',b'signals=4 wakes'),(b'RX_WAKE signals=2 irq=0\n',b'')):
            self.assertFalse(rx_notification_checks(data.replace(before,after))['observation_pass'],before)
        self.assertFalse(rx_notification_checks(data+b'[AUDIOPCM] RX_WAKE signals=2 irq=0\n')['observation_pass'])


class RxPhaseEvidence(unittest.TestCase):
    def trace(self):
        lines=['[AUDIOCTRL] BOOT',
            '[AUDIOPCM] RX_NATIVE descriptors=416 errors=247 extra=0',
            '[AUDIOPCM] RX_PHASE result=0 generation=1 group_ticks=80 event_step=1 descriptors=416 errors=247 bit0=247 missing_done=0 samples=16 saturated=0 first=170 last=416 first_event=169 last_event=415 irq=0']
        for i,n in enumerate([1,2,3,4]+list(range(32,385,32))):
            # Cross both the 16-bit event and 30-bit coarse clock boundaries.
            event=(65530+n)&65535
            remote=((1<<30)-500+n*80)&((1<<30)-1)
            bad=n>=170
            lines.append(f'[AUDIOPCM] RX_PHASE_ROW i={i} n={n} event={event} scheduled={event} status={0x8081 if bad else 0x8080} local={remote} fine=20 remote={remote} remote_fine={30+n//32} window=80 ref={n} age_us=456 rx=999 rx_fine={999 if bad else 100} irq=0')
        return ('\n'.join(lines)+'\n').encode()
    def test_wrap_and_bad_timestamp_do_not_fake_clock_evidence(self):
        result=rx_phase_observation(self.trace())
        self.assertTrue(result['pass'],result['checks'])
        self.assertEqual(result['rows'][-1]['relative_parent_phase_us'],12)
        self.assertFalse(result['rows'][-1]['rx_timestamp_valid'])
        self.assertTrue(result['rows'][0]['rx_timestamp_valid'])
        # Corrupted RX clock never changes the independent parent projection.
        changed=rx_phase_observation(self.trace().replace(b'rx=999',b'rx=123456'))
        self.assertEqual(changed['rows'][-1]['relative_parent_phase_us'],12)
    def test_event_step_is_not_assumed_one(self):
        data=self.trace().replace(b'event_step=1',b'event_step=2').replace(b'group_ticks=80',b'group_ticks=160')
        result=rx_phase_observation(data)
        self.assertTrue(result['pass'])
        self.assertEqual(result['rows'][-1]['relative_parent_phase_us'],12)
    def test_corrupt_or_incomplete_observations_fail(self):
        data=self.trace()
        for old,new in ((b'samples=16',b'samples=15'),(b'errors=247',b'errors=0'),
            (b'bit0=247',b'bit0=0'),(b'first=170',b'first=400'),(b'result=0',b'result=-3'),
            (b'group_ticks=80',b'group_ticks=0'),(b'event_step=1',b'event_step=0'),(b'saturated=0',b'saturated=1'),
            (b'age_us=456',b'age_us=100001'),(b'irq=0',b'irq=1'),(b'i=15 n=384',b'i=15 n=383'),
            (b'rx_fine=999',b'rx_fine=1024'),(b'fine=20',b'fine=125'),
            (b'descriptors=416',b'descriptors=4294967296'),(b'ref=1 ',b'ref=0 ')):
            self.assertFalse(rx_phase_observation(data.replace(old,new))['pass'],(old,new))
        self.assertFalse(rx_phase_observation(data+data)['pass'])
        self.assertFalse(rx_phase_observation(data+b'[AUDIOCTRL] BOOT\n')['pass'])
        self.assertFalse(rx_phase_observation(b'')['pass'])


class RxErrorEvidence(unittest.TestCase):
    def trace(self):
        data=RxPhaseEvidence().trace()
        data+=b'[AUDIOPCM] RX_ERROR result=0 generation=1 seen=247 samples=4 omitted=243 irq=0\n'
        for i in range(4):
            data+=(f'[AUDIOPCM] RX_ERROR_ROW i={i} n={170+i} event={169+i} scheduled={169+i} status=32897 local=100 fine=20 remote=200 remote_fine=30 window=80 ref=123 age_us=456 rx=999 rx_fine=999 irq=0\n').encode()
        return data
    def test_bounded_error_rows_and_untrusted_timestamp(self):
        d=self.trace();r=rx_error_observation(d)
        self.assertTrue(r['pass'],r['checks'])
        self.assertTrue(all(not v['rx_timestamp_valid'] for v in r['rows']))
        changed=rx_error_observation(d.replace(b'rx=999',b'rx=123456'))
        self.assertTrue(changed['pass'])
        self.assertFalse(changed['rows'][0]['rx_timestamp_valid'])
        mismatch=rx_error_observation(d.replace(b'event=169 scheduled=169',b'event=169 scheduled=170'))
        self.assertTrue(mismatch['pass']);self.assertFalse(mismatch['rows'][0]['scheduled_event_matches'])
    def test_incomplete_corrupt_or_irq_records_fail(self):
        d=self.trace()
        for old,new in ((b'seen=247',b'seen=246'),(b'omitted=243',b'omitted=242'),
            (b'samples=4 omitted',b'samples=3 omitted'),(b'RX_ERROR result=0 generation=1',b'RX_ERROR result=0 generation=2'),
            (b'i=0 n=170',b'i=0 n=171'),(b'i=1 n=171',b'i=1 n=170'),
            (b'status=32897',b'status=32896'),(b'rx_fine=999',b'rx_fine=1024'),
            (b'RX_ERROR_ROW i=3',b'RX_ERROR_ROW i=2'),(b'irq=0',b'irq=1')):
            self.assertFalse(rx_error_observation(d.replace(old,new))['pass'],(old,new))
        self.assertFalse(rx_error_observation(d[:d.rfind(b'[AUDIOPCM] RX_ERROR_ROW')])['pass'])
        self.assertFalse(rx_error_observation(d+d)['pass'])
        self.assertFalse(rx_error_observation(RxPhaseEvidence().trace())['pass'])
    def test_zero_errors_requires_zero_rows(self):
        d=RxPhaseEvidence().trace().replace(b'errors=247',b'errors=0').replace(b'bit0=247',b'bit0=0')
        d=d.replace(b'first=170 last=416 first_event=169 last_event=415',b'first=0 last=0 first_event=0 last_event=0')
        d=d.replace(b'status=32897',b'status=32896')
        d+=b'[AUDIOPCM] RX_ERROR result=0 generation=1 seen=0 samples=0 omitted=0 irq=0\n'
        self.assertTrue(rx_error_observation(d)['pass'])


class RxTrackingEvidence(unittest.TestCase):
    def test_accepted_applied_and_cancelled_are_distinct(self):
        phase=RxPhaseEvidence().trace()
        line=b'[AUDIOPCM] RX_TRACK result=0 generation=1 seen=300 requested=8 applied=7 cancelled=1 busy=18 invalid=0 pending=0 fault=0 last_us=2 max_us=5 irq=0\n'
        result=rx_tracking_observation(phase+line,1)
        self.assertTrue(result['pass']);self.assertTrue(result['correction_exercised'])
        for old,new in ((b'applied=7',b'applied=8'),(b'cancelled=1',b'cancelled=0'),
            (b'pending=0',b'pending=1'),(b'invalid=0',b'invalid=1'),(b'fault=0',b'fault=-7'),
            (b'generation=1',b'generation=2'),(b'max_us=5',b'max_us=33'),
            (b'seen=300',b'seen=500'),(b'last_us=2',b'last_us=-6'),(b'irq=0',b'irq=1')):
            self.assertFalse(rx_tracking_observation(phase+line.replace(old,new),1)['pass'],(old,new))
        self.assertFalse(rx_tracking_observation(phase+line+line,1)['pass'])
        self.assertFalse(rx_tracking_observation(phase,1)['pass'])
        self.assertFalse(rx_tracking_observation(phase+line,0)['pass'])
        idle=b'[AUDIOPCM] RX_TRACK result=0 generation=1 seen=0 requested=0 applied=0 cancelled=0 busy=0 invalid=0 pending=0 fault=0 last_us=0 max_us=0 irq=0\n'
        self.assertTrue(rx_tracking_observation(phase+idle,0)['pass'])
        self.assertFalse(rx_tracking_observation(phase+idle,1)['pass'])
        self.assertFalse(rx_tracking_observation(phase+idle,0)['correction_exercised'])


def deferred_trace(node):
    out=[b'[AUDIOPCM] BOOT stack_phases=1 deferred_trace=1']
    original=trace(node).splitlines();samples=[l for l in original if b'[AUDIOPCM] SAMPLE ' in l]
    for line in original:
        if b'[AUDIOPCM] SAMPLE ' in line:continue
        if b'[AUDIOPCM] END ' in line:
            out.append(b'[AUDIOPCM] TRACE generation=1 origin_us=1000000 end_us=4000000 samples=4 sync_count=2 sync_records=2 scope=local-callback-capture irq=0')
            for i,sample in enumerate(samples):
                out.append(sample.replace(b' irq=0',f' capture_us={1000000+i*10000} generation=1 irq=0'.encode()))
            for i in range(2):out.append(f'[AUDIOPCM] SYNC_CAPTURE sample={i} type=2 op=3 result=0 state=4 sync={i+1} generation=1 capture_us={1010000+i*200000} irq=0'.encode())
        out.append(line)
        event=re.search(rb'\[AUDIOPCM\] EVENT type=0 op=(\d)',line)
        if event:out.append(b'[AUDIOPCM] HOST_STACK_PHASE phase='+event[1]+b' point=1 tid=15 size=8192 peak=5000 current=640 overflow=0 irq=0')
        if b'[AUDIOPCM] HOST_STACK ' in line:
            out.append(b'[AUDIOPCM] HOST_STACK_CAPTURE samples=3 records=3 saturated=0 irq=0')
            for i in range(3):out.append(f'[AUDIOPCM] HOST_STACK_PHASE phase=6 point=1 tid=15 size=8192 peak=5000 current=640 overflow=0 capture_us={1000000+i*1000000} sample={i} deferred=1 irq=0'.encode())
    out.append(b'[AUDIOPCM] HOST_STACK_PHASE phase=8 point=0 tid=15 size=8192 peak=5000 current=480 overflow=0 irq=0')
    return b'\n'.join(out)+b'\n'


class DeferredTraceEvidence(unittest.TestCase):
    def check(self,data,node=1):
        return pcm_session_checks(data,node,node-1,{'local_method':17,'peer_method':33},{'peer_media':1})[0]
    def test_captured_callbacks_survive_deferred_emission(self):
        for node in (1,2):
            data=deferred_trace(node);checks=self.check(data,node)
            self.assertTrue(all(checks.values()),checks)
            self.assertFalse(self.check(data.replace(b'sent=300 tx_error=0',b'sent=0 tx_error=300'),node)['pcm_tx_success'])
    def test_protocol_deferred_marker_is_not_a_stack_sample(self):
        for node in (1,2):
            data=deferred_release_trace(deferred_trace(node))
            checks=self.check(data,node);self.assertTrue(all(checks.values()),checks)
            extra=next(line for line in data.splitlines(True) if b'HOST_STACK_PHASE phase=6 ' in line)
            for corrupted in (data+extra,data+extra.replace(b'phase=6',b'phase=7'),
                    data.replace(extra,extra.replace(b'capture_us=',b'broken='))):
                self.assertFalse(self.check(corrupted,node)['pcm_deferred_trace'])
    def test_capture_bounds_generation_and_missing_evidence(self):
        data=deferred_trace(1)
        for old,new in ((b'capture_us=1010000',b'capture_us=4000001'),
            (b'capture_us=1000000',b'capture_us=999999'),(b'generation=1 irq=0',b'generation=2 irq=0'),
            (b'origin_us=1000000',b'origin_us=4000000'),(b'sync_count=2',b'sync_count=3'),
            (b'deferred_trace=1',b''),(b'deferred=1',b''),(b'saturated=0',b'saturated=1'),
            (b'samples=3 records=3',b'samples=4 records=3'),(b'capture_us=3000000 sample=2',b'capture_us=3000000 sample=1'),
            (b'peak=5000',b'peak=7169'),(b'irq=0',b'irq=1')):
            self.assertFalse(all(self.check(data.replace(old,new)).values()),(old,new))
        sample=next(l for l in data.splitlines(True) if b'[AUDIOPCM] SAMPLE ' in l)
        self.assertFalse(all(self.check(data+sample).values()))
        self.assertFalse(all(self.check(data.replace(sample,b'')).values()))
        # Dumping while streaming is not accepted even if the timestamps look valid.
        moved=data.replace(sample,b'').replace(b'[AUDIOPCM] EVENT type=0 op=4',sample+b'[AUDIOPCM] EVENT type=0 op=4')
        self.assertFalse(self.check(moved)['pcm_deferred_trace'])
        self.assertFalse(self.check(data+b'[AUDIOPCM] TRACE_FAULT generation=99 state=4 irq=0\n')['pcm_deferred_trace'])


def ownership_trace(node):
    data=deferred_trace(node).replace(b'deferred_trace=1',b'deferred_trace=1 rx_ledger=1')
    native=b'[AUDIOPCM] RX_NATIVE descriptors=332 errors=0 valid=332 queued=305 delivered=305 released=305 overflow=0 invalid=0 stale=0 used=0 high=1 missing_done=0 masked=0 error_or=0 first_error=0 last_status=32896 irq=0\n'
    service=b'[AUDIOPCM] RX_SERVICE seen=305 foreign=0 prestart=0 stopped=5 faulted=0 stale=0 invalid=0 pushed=300 push_failed=0 irq=0\n'
    periodic=b'[AUDIOPCM] RX_PERIODIC fragments=1 accepted=300 delivered=300 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 used=0 irq=0\n'
    public=b'[AUDIOPCM] RX_PUBLIC ingress=300 accepted=300 delivered=300 consumed=294 reject_state=0 reject_stale=0 reject_invalid=0 reject_late=0 reject_duplicate=0 reject_full=0 cancel_before=0 cancel_after=6 expire_before=0 expire_after=0 used=0 irq=0\n'
    source=b'[AUDIOPCM] SOURCE_STOP gates=1 irq=0\n[AUDIOPCM] TX_REJECT credit=0 full=0 state=0 busy=0 expired=0 irq=0\n'
    data=data.replace(b'[AUDIOPCM] EVENT type=0 op=5',native+service+periodic+b'[AUDIOPCM] EVENT type=0 op=5')
    return data.replace(b'[AUDIOPCM] HOST_STACK tid=',public+source+b'[AUDIOPCM] HOST_STACK tid=')


class OwnershipEvidence(unittest.TestCase):
    def test_accounting_uses_the_declared_rounds(self):
        from source_owner_accounting import frozen_rounds

        reverse = {'index': 2, 'G': '23121305', 'T': '23121301'}
        plan = {'source_owner_version': 1, 'rounds': [reverse]}
        self.assertEqual(frozen_rounds(plan, None), ({2: reverse}, []))
        self.assertEqual(frozen_rounds(plan, 2), ({2: reverse}, []))
        with self.assertRaises(ValueError):
            frozen_rounds(plan, 1)

        forward = {'index': 1, 'G': '23121301', 'T': '23121305'}
        plan['rounds'].insert(0, forward)
        self.assertEqual(frozen_rounds(plan, 2), ({2: reverse}, [1]))
        self.assertEqual(frozen_rounds(plan, None), ({1: forward, 2: reverse}, []))

    def test_accounting_rejects_invalid_frozen_round_identities(self):
        from source_owner_accounting import frozen_rounds

        for indices in ([], [1, 1], [0], [True], ['1']):
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                frozen_rounds({'source_owner_version': 1, 'rounds': [{'index': i} for i in indices]}, None)

    def test_two_stream_accounting_keeps_consumption_and_nonplayed_callbacks_separate(self):
        from source_owner_accounting import post_delivery_retirement

        data=ownership_trace(1).replace(b'cancel_after=6 expire_before=0 expire_after=0',
            b'cancel_after=5 expire_before=0 expire_after=1')
        data+=b'[AUDIOPCM] RX_PERIODIC_TOTAL epochs=2 active=0 accepted=300 delivered=300 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 high=7 used=0 irq=0\n'
        data+=b'[AUDIOPCM] CYCLE_RX index=0 generation=1 delivered=150 consumed=149 cancel_after=0 expire_after=1 irq=0\n'
        data+=b'[AUDIOPCM] CYCLE_RX index=1 generation=2 delivered=150 consumed=145 cancel_after=5 expire_after=0 irq=0\n'
        end={'received':300,'consumed':294}
        self.assertEqual(post_delivery_retirement(data,end,[1,2]),
            dict(delivered=300,consumed=294,cancel_after=5,expire_after=1))
        for old,new in ((b'consumed=149',b'consumed=150'),(b'cancel_after=5',b'cancel_after=6'),
                        (b'index=1 generation=2',b'index=1 generation=1'),
                        (b'expire_after=1 used=0',b'expire_after=1 used=1')):
            with self.assertRaises(ValueError):
                post_delivery_retirement(data.replace(old,new),end,[1,2])
        with self.assertRaises(ValueError):
            post_delivery_retirement(data,dict(end,consumed=300),[1,2])

    def test_radio_resync_ownership_accounting(self):
        data=ownership_trace(1)
        radio=b'[AUDIOPCM] RX_RADIO_DELIVERY generation=1 dropped=1 resyncs=1 lost=0 irq=0\n'
        total=b'[AUDIOPCM] RX_PERIODIC_TOTAL epochs=2 active=0 accepted=300 delivered=300 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 high=7 used=0 irq=0\n'
        data=data.replace(b'queued=305 delivered=305',b'queued=306 delivered=306').replace(b'seen=305',b'seen=306')
        data=data.replace(b'RX_PERIODIC fragments=1 accepted=300 delivered=300',b'RX_PERIODIC fragments=1 accepted=100 delivered=100')
        data=data.replace(b'[AUDIOPCM] EVENT type=0 op=5',total+radio+b'[AUDIOPCM] EVENT type=0 op=5')
        self.assertTrue(self.check(data)['pcm_rx_ownership'])
        for old,new in ((b'dropped=1',b'dropped=0'),(b'resyncs=1',b'resyncs=0'),
                        (b'epochs=2',b'epochs=1'),(b'lost=0',b'lost=2'),(b'generation=1 dropped',b'generation=0 dropped')):
            self.assertFalse(self.check(data.replace(old,new))['pcm_rx_ownership'],(old,new))
        self.assertFalse(self.check(data+radio)['pcm_rx_ownership'])
        self.assertFalse(self.check(data.replace(total,b''))['pcm_rx_ownership'])

    def check(self,data,node=1):
        return pcm_session_checks(data,node,node-1,{'local_method':17,'peer_method':33},{'peer_media':1})[0]
    def test_cross_layer_stop_accounting_is_not_tx_success(self):
        for node in (1,2):
            data=ownership_trace(node);c=self.check(data,node);self.assertTrue(all(c.values()),c)
            self.assertFalse(self.check(data.replace(b'sent=300 tx_error=0',b'sent=0 tx_error=300'),node)['pcm_tx_success'])
        # A state-gated drop in the public engine instead of the service is
        # a different observed boundary, with the same rejected/not-received result.
        data=ownership_trace(1).replace(b'stopped=5',b'stopped=0').replace(b'pushed=300',b'pushed=305')
        data=data.replace(b'RX_PERIODIC fragments=1 accepted=300 delivered=300',b'RX_PERIODIC fragments=1 accepted=305 delivered=305')
        data=data.replace(b'ingress=300',b'ingress=305').replace(b'reject_state=0',b'reject_state=5')
        self.assertTrue(self.check(data)['pcm_rx_ownership'])
    def test_missing_malformed_and_unbalanced_ownership_fail(self):
        data=ownership_trace(1)
        for old,new in ((b'rx_ledger=1',b''),(b'seen=305',b'seen=306'),(b'stopped=5',b'stopped=4'),
            (b'fragments=1',b'fragments=2'),(b'ingress=300',b'ingress=301'),(b'cancel_after=6',b'cancel_after=5'),
            (b'cancel_before=0',b'cancel_before=1'),(b'expire_after=0',b'expire_after=1'),
            (b'faulted=0',b'faulted=1'),(b'used=0',b'used=1'),(b'gates=1',b'gates=2'),
            (b'full=0 state=0',b'full=0 state=1'),(b'irq=0',b'irq=1')):
            self.assertFalse(self.check(data.replace(old,new))['pcm_rx_ownership'],(old,new))
        for label in (b'RX_SERVICE',b'RX_PERIODIC',b'RX_PUBLIC',b'SOURCE_STOP'):
            line=next(l for l in data.splitlines(True) if b'[AUDIOPCM] '+label+b' ' in l)
            self.assertFalse(self.check(data.replace(line,b''))['pcm_rx_ownership'])
            self.assertFalse(self.check(data+line)['pcm_rx_ownership'])
        # Reporting a public accepted frame as callback success must also match END.
        self.assertFalse(self.check(data.replace(b'consumed=294 reject_state',b'consumed=295 reject_state').replace(b'cancel_after=6',b'cancel_after=5'))['pcm_rx_ownership'])


class PcmBootEpoch(unittest.TestCase):
    def test_old_close_does_not_replace_new_lifecycle_or_tx_failure(self):
        current=b'[AUDIOPCM] BOOT candidate\n[AUDIOCTRL] BOOT node\n'+trace(2)
        old=b'PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0\n'
        def check(data):
            return pcm_session_checks(data,2,1,{'local_method':17,'peer_method':33},{'peer_media':1})[0]
        self.assertFalse(check(old+current)['pcm_close'])
        scoped,_=pcm_boot_epoch(old+current)
        self.assertTrue(all(check(scoped).values()))
        unconfirmed=scoped.replace(b'sent=300 tx_error=0',b'sent=0 tx_error=300')
        self.assertFalse(check(unconfirmed)['pcm_tx_success'])
        self.assertFalse(check(scoped+old)['pcm_close'])
    def test_delayed_previous_shutdown_is_excluded_only_before_new_boot(self):
        prefix=b'partial old line\n[AUDIOCTRL] PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0\n'
        current=b'[AUDIOPCM] BOOT candidate\n[AUDIOCTRL] BOOT node\n[AUDIOCTRL] PCM_CONFIG_CLOSE new\n'
        scoped,offset=pcm_boot_epoch(prefix+current)
        self.assertEqual(scoped,current);self.assertEqual(offset,len(prefix))
        self.assertEqual(pcm_boot_epoch(current),(current,0))
        # Exceptions are never removed from the original reset slice by caller.
        failed=current+b'APP|exception: fault\n'
        self.assertIn(b'APP|exception:',pcm_boot_epoch(failed)[0])
    def test_reboot_incomplete_or_reordered_boot_is_rejected(self):
        p=b'[AUDIOPCM] BOOT candidate\n';c=b'[AUDIOCTRL] BOOT node\n'
        for data in (b'',p,c,c+p,p+c+p,p+c+c,p+c+b'[AUDIOPCM] BOOT',p[:-1]+c):
            self.assertEqual(pcm_boot_epoch(data),(b'',None),data)


class DurationEvidence(unittest.TestCase):
    @staticmethod
    def trace(node=1,duration_ms=60000,origin_us=1000000):
        frames=duration_ms//10
        out=[f'[AUDIOPCM] BOOT x node={node} bytes=320 period_us=10000 buffer_us=60000 duration_us={duration_ms*1000} security=plaintext time=LOCAL pcm_duration_ms={duration_ms}',
             '[AUDIOPCM] ATTACH session=1 parent=1 core_generation=1 irq=0',
             '[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 generation=1 irq=0',
             '[AUDIOPCM] EVENT type=0 op=4 result=0 state=3 generation=2 irq=0',
             '[AUDIOPCM] EVENT type=0 op=5 result=0 state=0 generation=3 irq=0',
             f'[AUDIOPCM] TRACE generation=1 origin_us={origin_us} end_us={origin_us+duration_ms*1000+50000} irq=0']
        for frame in (2046,2047,0,1):
            base=0x8002 if node==1 else 0x1001
            pcm=struct.pack('<160H',*((base+frame*160+i)&65535 for i in range(160)))
            out.append(f'[AUDIOPCM] SAMPLE seq={frame} frame={frame} bytes=320 crc={zlib.crc32(pcm):08x} quality=0 capture_us={origin_us+1} generation=1 irq=0')
        out += ['[AUDIOPCM] SESSION id=1 parent=1 pattern_base=1 irq=0',
                f'[AUDIOPCM] END node={node} fault=0 submitted={frames} skipped=0 rejected=0 received={frames} bad=0 duplicate=0 sent=0 tx_error={frames} consumed={frames-6} zero=0 irq=0',
                f'[AUDIOPCM] STATS rx_bytes={320*frames} tx_used=0 rx_used=0 credits=2 rx_late=0 rx_reordered=0 rx_overflow=0 local_max_us=61000']
        return ('\n'.join(out)+'\n').encode()
    def test_explicit_local_interval_both_roles(self):
        from pcm_session_evidence import duration_observation
        for node in (1,2):
            r=duration_observation(self.trace(node),node,60000)
            self.assertTrue(r['pass'],r);self.assertTrue(r['zero_fill_free']);self.assertFalse(r['full_acceptance'])
            self.assertEqual(r['metrics']['observed_local_stream_us'],60050000)
    def test_hour_and_day_widths_do_not_promote_incomplete_or_recovered_runs(self):
        from pcm_session_evidence import duration_observation
        for node in (1,2):
            for duration in (3600000,86400000):
                origin=4200000000
                raw=self.trace(node,duration,origin)
                result=duration_observation(raw,node,duration)
                self.assertTrue(result['pass'],result)
                self.assertFalse(result['full_acceptance'])
                self.assertEqual(result['metrics']['received_bytes'],duration//10*320)
                self.assertEqual(result['metrics']['observed_local_stream_us'],duration*1000+50000)
                end=origin+duration*1000+50000
                # No uint32 truncation, short capture or recovering session can
                # stand in for the requested uninterrupted observation window.
                for truncated in (end&0xffffffff,origin+duration*1000-1):
                    bad=raw.replace(f'end_us={end}'.encode(),f'end_us={truncated}'.encode())
                    self.assertFalse(duration_observation(bad,node,duration)['pass'])
                for suffix in (b'[AUDIOPCM] RESUME session=2\n',
                               b'[AUDIOCTRL] FAIL source_stalled\n'):
                    self.assertFalse(duration_observation(raw+suffix,node,duration)['pass'])
                self.assertFalse(duration_observation(self.trace(node),node,duration)['pass'])
    def test_does_not_promote_gaps_corruption_or_retained_resources(self):
        from pcm_session_evidence import duration_observation
        raw=self.trace()
        for old,new in ((b'end_us=61050000',b'end_us=60999999'),(b'bad=0',b'bad=1'),
                        (b'duplicate=0',b'duplicate=1'),(b'skipped=0',b'skipped=1'),
                        (b'received=6000',b'received=5900'),(b'tx_used=0',b'tx_used=1'),
                        (b'parent=1',b'parent=2'),(b'state=0',b'state=7'),
                        (b'pcm_duration_ms=60000',b'pcm_duration_ms=3000')):
            self.assertFalse(duration_observation(raw.replace(old,new),1,60000)['pass'],(old,new))
        for suffix in (raw,b'[AUDIOCTRL] FAIL broken\n',b'[AUDIOPCM] RESUME session=2\n',b'APP|exception: broken\n'):
            self.assertFalse(duration_observation(raw+suffix,1,60000)['pass'])
        for value in (None,True,0,999,1001,86400001):
            self.assertFalse(duration_observation(raw,1,value)['pass'])
        zero=duration_observation(raw.replace(b'zero=0',b'zero=1'),1,60000)
        self.assertTrue(zero['pass']);self.assertFalse(zero['zero_fill_free'])

    def test_duration_marker_is_in_the_unique_boot_with_known_suffix(self):
        from pcm_session_evidence import duration_observation
        raw=self.trace()
        key=b'pcm_duration_ms=60000'
        marked=raw.replace(key,key+b' pcm_source_policy=half')
        for data in (raw,marked,marked.replace(b'\n',b'\r\n')):
            self.assertTrue(duration_observation(data,1,60000)['pass'])
        for policy in (b'fixed',b'bounded-local-phase-v1'):
            tracked=marked.replace(b'pcm_source_policy=half',b'pcm_source_policy=half pcm_playout_policy='+policy)
            self.assertTrue(duration_observation(tracked,1,60000)['pass'])
            self.assertTrue(duration_observation(tracked.replace(b'\n',b'\r\n'),1,60000)['pass'])
            for invalid in (tracked+b'pcm_playout_policy='+policy+b'\n',
                            tracked.replace(b'pcm_playout_policy='+policy,b'pcm_playout_policy=unknown'),
                            tracked.replace(b'pcm_playout_policy='+policy,b'pcm_playout_policy='+policy+b' pcm_playout_policy='+policy),
                            tracked.replace(b'BOOT x',b'BOOT x pcm_playout_policy='+policy)):
                self.assertFalse(duration_observation(invalid,1,60000)['checks']['one_boot'])
        for data in (raw.replace(key,b'')+key+b'\n',
                     raw.replace(key,key+b'0'),raw+key+b'\n',
                     marked.replace(b'=half',b'=unknown'),
                     marked.replace(b'=half',b'=lead5ms20'),
                     marked.replace(key,key+b' '+key),
                     marked.replace(b'=half',b'=half pcm_source_policy=half'),
                     marked.replace(b'BOOT x',b'BOOT x pcm_source_policy=half'),
                     marked+b'pcm_source_policy=half\n',
                     marked.replace(b'=half',b'=half unexpected=1'),
                     marked+marked.split(b'\n',1)[0]+b'\n'):
            self.assertFalse(duration_observation(data,1,60000)['checks']['one_boot'],data)


class StartFailureEvidence(unittest.TestCase):
    @staticmethod
    def trace(stage=6,**changes):
        names='result generation stage error role valid scheduled step event local fine previous_event previous_local previous_fine expected track_event track_tick track_fine'.split()
        row=dict.fromkeys(names,0)
        row.update(generation=1,stage=stage)
        if stage:row.update(error=-7,role=1,valid=1,scheduled=1,step=1,event=1,local=1169,fine=20,previous_local=1000,previous_fine=20,expected=1160)
        row.update(changes)
        raw=b'[AUDIOPCM] BOOT start_fault=1\n[AUDIOCTRL] BOOT node\n'
        raw+=b'[AUDIOPCM] RX_PHASE result=0 generation=1 group_ticks=160 event_step=1 descriptors=1 irq=0\n'
        return raw+('[AUDIOPCM] START_FAULT '+' '.join(f'{n}={row[n]}' for n in names)+' irq=0\n').encode()

    def test_no_failure_and_actual_rejections_are_distinct_from_success(self):
        from pcm_session_evidence import start_fault_observation as observe
        for raw,label in ((self.trace(0),'none'),(self.trace(),'coarse_phase'),
            (self.trace(1,expected=0),'event_map'),(self.trace(5,event=0,expected=0),'event_step'),
            (self.trace(4,track_tick=1000,track_fine=21),'track_apply'),
            (self.trace(9,valid=0,error=-11,expected=0),'input')):
            result=observe(raw,1);self.assertTrue(result['pass'],result)
            self.assertEqual(result['rows'][0]['stage_name'],label)
            self.assertFalse(result['full_acceptance'])
        raw=self.trace();second=raw[raw.index(b'[AUDIOPCM] RX_PHASE '):].replace(b'generation=1',b'generation=2')
        self.assertTrue(observe(raw+second,1)['pass'])

    def test_corruption_missing_records_and_false_failure_do_not_pass(self):
        from pcm_session_evidence import start_fault_observation as observe
        raw=self.trace()
        for key,value in (('stage',10),('error',0),('error',-8),('valid',0),('role',0),
            ('expected',1159),('step',0),('local',1168),('event',0),('scheduled',0),('fine',65536)):
            self.assertFalse(observe(self.trace(**{key:value}),1)['pass'],(key,value))
        for bad in (b'',raw+raw,raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'START_FAULT',b'MISSING'),raw.replace(b'group_ticks=160',b'group_ticks=80'),
                    self.trace(0,local=1)):
            self.assertFalse(observe(bad,1)['pass'])


class TxResidency(unittest.TestCase):
    def trace(self,**changes):
        r=dict(generation=1,samples=2,invalid=0,ticket=2,bytes=640,event=65535,
               submitted_us=20000,programmed_us=21000,returned_us=61000,collected_us=62000,result=-14)
        r.update(changes)
        return (b'[AUDIOPCM] TX_LEDGER generation=1 valid=1 submitted=3 programmed=2 returned=2 cancelled=1 irq=0\n'+
            ('[AUDIOPCM] TX_RESIDENCY '+' '.join(f'{k}={v}' for k,v in r.items())+' irq=0\n').encode())

    def test_same_ticket_not_sum_of_stage_maxima(self):
        from pcm_observation_evidence import tx_residency_observation as observe
        r=observe(self.trace(),20000)
        self.assertTrue(r['pass']);self.assertFalse(r['full_acceptance'])
        self.assertEqual([r['rows'][0][k] for k in ('native_queue_us','native_hold_us','done_wait_us','total_us')],
                         [1000,40000,1000,42000])
        self.assertTrue(r['rows'][0]['exceeds_two_periods'])
        self.assertTrue(observe(self.trace(result=-9),20000)['pass'])
        self.assertTrue(observe(self.trace(bytes=320),10000)['pass'])
        self.assertTrue(observe(self.trace()+self.trace().replace(b'generation=1',b'generation=2'),20000)['pass'])

    def test_missing_corrupt_duplicate_and_false_success(self):
        from pcm_observation_evidence import tx_residency_observation as observe
        for k,v in [('samples',3),('invalid',1),('ticket',0),('bytes',320),('event',65536),
                    ('result',0),('result',-8),('submitted_us',22000),('returned_us',63000),
                    ('collected_us',2**64),('generation',0),('ticket',2**32)]:
            self.assertFalse(observe(self.trace(**{k:v}),20000)['pass'],(k,v))
        for bad in (b'',self.trace()+self.trace(),self.trace().replace(b'irq=0',b'irq=1'),
                    self.trace().replace(b'TX_RESIDENCY',b'MISSING'),self.trace().replace(b'TX_LEDGER',b'MISSING')):
            self.assertFalse(observe(bad,20000)['pass'])

    def test_no_programmed_sample_is_explicitly_empty(self):
        from pcm_observation_evidence import tx_residency_observation as observe
        empty=self.trace(samples=0,ticket=0,bytes=0,event=0,submitted_us=0,programmed_us=0,
                         returned_us=0,collected_us=0,result=0).replace(b'returned=2',b'returned=0')
        self.assertTrue(observe(empty,20000)['pass'])
        self.assertFalse(observe(empty.replace(b'ticket=0',b'ticket=1'),20000)['pass'])


if __name__=='__main__':unittest.main()
