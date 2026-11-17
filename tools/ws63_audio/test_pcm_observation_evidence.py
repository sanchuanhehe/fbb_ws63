import unittest
import re
from pcm_observation_evidence import observation_checks, tx_raw_observation, connection_notification_observation, native_counter_observation
from lifecycle_evidence import pcm_pdu_digest


class OpenPreflightObservation(unittest.TestCase):
    raw=b'[AUDIOPCM] OPEN_PREFLIGHT generation=7 epoch=2 checks=1 reference=10 entered_us=100 observed_us=105 sampled_us=110 result=0 irq=0\n'

    def test_local_ordering_and_advance_are_not_root_cause_or_publication(self):
        from pcm_observation_evidence import pcm_open_preflight_observation as check
        r=check(self.raw,7,2);self.assertTrue(r['observation_pass']);self.assertTrue(r['executed'])
        self.assertTrue(r['reference_newer_than_entry']);self.assertEqual(r['capture_elapsed_us'],10)
        self.assertEqual(r['reference_age_us'],5);self.assertFalse(r['full_acceptance'])
        r=check(self.raw.replace(b'observed_us=105',b'observed_us=95'),7,2)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['reference_newer_than_entry'])
        self.assertFalse(check(self.raw,8,2)['observation_pass'])
        self.assertFalse(check(self.raw,7,3)['observation_pass'])
        for args in ((0,2),(7,0),(True,2),(7,2**32)):
            with self.assertRaises(ValueError):check(self.raw,*args)

    def test_missing_duplicate_unexecuted_stale_future_or_failed_cannot_pass(self):
        from pcm_observation_evidence import pcm_open_preflight_observation as check
        self.assertFalse(check(b'',7,2)['record_available'])
        r=check(self.raw.replace(b'checks=1',b'checks=0'),7,2)
        self.assertFalse(r['executed']);self.assertIsNone(r['capture_elapsed_us'])
        for a,b in ((b'checks=1',b'checks=0'),(b'checks=1',b'checks=-1'),
                    (b'checks=1',b'checks=4294967296'),(b'reference=10',b'reference=0'),
                    (b'entered_us=100',b'entered_us=111'),(b'observed_us=105',b'observed_us=111'),
                    (b'observed_us=105',b'observed_us=-1'),(b'entered_us=100',b'entered_us=0'),
                    (b'sampled_us=110',b'sampled_us=100106'),(b'sampled_us=110',b'sampled_us=18446744073709551616'),
                    (b'result=0',b'result=-7'),(b'irq=0',b'irq=1'),(b'irq=0',b'irq=0 irq=0')):
            self.assertFalse(check(self.raw.replace(a,b),7,2)['observation_pass'],(a,b))
        self.assertFalse(check(self.raw+self.raw,7,2)['observation_pass'])
        self.assertFalse(check(self.raw.replace(b'AUDIOPCM',b'AUDIOCTRL'),7,2)['record_available'])


class NativeRxFlow(unittest.TestCase):
    raw=b"""[AUDIOPCM] RX_FLOW result=0 polls=32 busy=0 descriptors=3 queued=2 dequeued=2 admitted=1 stale=1 saturated=0 generation=1 handle=1 event=15 length=1440 first_stale_gate=2 last_gate=2 irq=0
[AUDIOPCM] RX_FLOW_RADIO descriptor_first_us=100 descriptor_last_us=1100 queue_first_us=300 queue_last_us=1000 descriptor_last_event=17 irq=0
[AUDIOPCM] RX_FLOW_HOST poll_first_us=50 poll_last_us=1300 dequeue_first_us=400 dequeue_last_us=1200 admit_first_us=400 admit_last_us=400 stale_first_us=1200 stale_last_us=1200 irq=0
[AUDIOPCM] RX_NATIVE descriptors=3 queued=2 delivered=1 stale=1 used=0 irq=0
"""
    def test_local_admission_and_stale_are_not_formal_delivery(self):
        from pcm_observation_evidence import native_rx_flow_observation as check
        r=check(self.raw)
        self.assertTrue(r['observation_consistent'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['first_queue_to_dequeue_us'],100)
        self.assertEqual(r['first_stale_gate_name'],'fault_already_latched')
        self.assertEqual(r['records']['RX_FLOW']['admitted'],1)

    def test_missing_duplicate_width_clock_gate_and_counter_conflicts(self):
        from pcm_observation_evidence import native_rx_flow_observation as check
        for a,b in ((b'irq=0',b'irq=1'),(b'saturated=0',b'saturated=1'),(b'result=0',b'result=-3'),
                    (b'length=1440',b'length=1441'),(b'first_stale_gate=2',b'first_stale_gate=0'),
                    (b'last_gate=2',b'last_gate=7'),(b'queued=2 dequeued',b'queued=1 dequeued'),
                    (b'delivered=1',b'delivered=2'),(b'used=0',b'used=1'),
                    (b'queue_first_us=300',b'queue_first_us=401'),(b'poll_first_us=50',b'poll_first_us=401'),
                    (b'admit_first_us=400',b'admit_first_us=399'),(b'stale_last_us=1200',b'stale_last_us=1201'),
                    (b'queue_last_us=1000',b'queue_last_us=0'),(b'event=15',b'event=65536'),
                    (b'polls=32',b'polls=4294967296'),(b'descriptor_last_us=1100',b'descriptor_last_us=18446744073709551616')):
            r=check(self.raw.replace(a,b));self.assertFalse(r['observation_consistent'],(a,b,r))
            self.assertIsNone(r['first_queue_to_dequeue_us'])
        for line in self.raw.splitlines(keepends=True):
            self.assertFalse(check(self.raw+line)['observation_consistent'])
            self.assertFalse(check(self.raw.replace(line,b''))['observation_consistent'])

    def test_component_pause_has_separate_versioned_cause(self):
        from pcm_observation_evidence import native_rx_flow_observation as check
        changed=self.raw.replace(b'first_stale_gate=2 last_gate=2',b'first_stale_gate=7 last_gate=7')
        self.assertFalse(check(changed)['observation_consistent'])
        ext=b'[AUDIOPCM] RX_DRAIN_NATIVE version=1 blocked_descriptors=1 discarded_copies=1 scope=component-lifetime-not-air irq=0\n'
        r=check(changed+ext);self.assertTrue(r['observation_consistent']);self.assertEqual(r['first_stale_gate_name'],'component_admission_paused')
        self.assertFalse(check(changed+ext+ext)['observation_consistent'])
        self.assertFalse(check(changed+ext.replace(b'version=1',b'version=2'))['observation_consistent'])

    def test_no_data_is_consistent_empty_observation_with_no_latency(self):
        from pcm_observation_evidence import native_rx_flow_observation as check
        raw=re.sub(rb'=\d+',b'=0',self.raw)
        r=check(raw);self.assertTrue(r['observation_consistent'],r)
        self.assertFalse(r['full_acceptance']);self.assertIsNone(r['first_queue_to_dequeue_us'])


class Pcm1440Observation(unittest.TestCase):
    fmt={'sample_rate_hz':48000,'interval_us':10000,'sdu_bytes':1440,'bits':24,
         'channels':1,'signed_samples':1,'little_endian':1}
    @staticmethod
    def trace(role):
        import struct,zlib
        base=0x8002 if role==0 else 0x1001
        lines=[b'[AUDIOPCM] FORMAT rate_hz=48000 bits=24 channels=1 signed=1 endian=LE bytes=1440 period_us=10000 pcm_1440_session=1 irq=0',
               b'[AUDIOPCM] TRACE generation=7 origin_us=1000 end_us=3001000 samples=4 irq=0',
               f'[AUDIOPCM] END node={role+1} fault=0 submitted=300 received=300 consumed=294 bad=0 duplicate=0 zero=1 irq=0'.encode(),
               b'[AUDIOPCM] STATS rx_bytes=432000 tx_used=0 rx_used=0 credits=2']
        for frame in range(4):
            # Independent packing path: strip each LE32 container to3 bytes.
            raw=b''.join(struct.pack('<I',base+frame*480+i)[:3] for i in range(480))
            lines.append(f'[AUDIOPCM] SAMPLE seq={frame} frame={frame} bytes=1440 crc={zlib.crc32(raw):08x} quality=1 capture_us={1001+frame*10000} generation=7 irq=0'.encode())
        return b'\n'.join(lines)+b'\n'

    def test_real_format_counts_and_bounded_crc_witness_scope(self):
        from pcm_observation_evidence import pcm1440_observation as check
        for role in (0,1):
            raw=self.trace(role);r=check(raw,role,self.fmt)
            self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
            self.assertEqual(r['zero_filled'],1) # Exposed; NOT delivery/latency acceptance.
            self.assertEqual(len(r['samples']),4)
            self.assertEqual(r['formal_callback_bytes'],432000)
            self.assertEqual(r['valid_consumed_business_bytes'],423360)
            self.assertEqual(r['formal_callback_bytes_per_s_local_tcxo'],144000)
            self.assertFalse(check(raw,1-role,self.fmt)['observation_pass'])
        for fmt in (None,dict(self.fmt,bits=16),dict(self.fmt,channels=2),dict(self.fmt,signed_samples=True)):
            with self.assertRaises(ValueError):check(self.trace(0),0,fmt)

    def test_failed_partial_epoch_keeps_bytes_and_format_separate_from_pass(self):
        from pcm_observation_evidence import pcm1440_observation as check
        raw=self.trace(0).replace(b'fault=0',b'fault=-8')
        raw=b'\n'.join(x for x in raw.splitlines() if b'TRACE ' not in x and b'SAMPLE ' not in x)+b'\n'
        r=check(raw,0,self.fmt)
        self.assertFalse(r['observation_pass']);self.assertFalse(r['full_acceptance'])
        self.assertTrue(r['checks']['format_matches']);self.assertTrue(r['checks']['callback_byte_accounting'])
        self.assertFalse(r['checks']['formal_counts_and_pool_drain'])
        self.assertFalse(r['checks']['four_callback_crc_witnesses'])
        self.assertEqual(r['formal_callback_bytes'],432000);self.assertEqual(r['valid_consumed_business_bytes'],423360)
        self.assertIsNone(r['local_trace_elapsed_us']);self.assertIsNone(r['formal_callback_bytes_per_s_local_tcxo'])
        self.assertEqual(r['zero_filled'],1)

    def test_wrong_length_crc_identity_context_or_counter_cannot_pass(self):
        from pcm_observation_evidence import pcm1440_observation as check
        raw=self.trace(0)
        changes=((b'bits=24',b'bits=16'),(b'endian=LE',b'endian=BE'),
                 (b'pcm_1440_session=1',b'pcm_1440_session=0'),(b'bytes=1440',b'bytes=320'),
                 (b'rx_bytes=432000',b'rx_bytes=431999'),(b'bad=0',b'bad=1'),
                 (b'duplicate=0',b'duplicate=1'),(b'credits=2',b'credits=1'),
                 (b'fault=0',b'fault=-7'),(b'consumed=294',b'consumed=301'),
                 (b'seq=1',b'seq=0'),(b'frame=1',b'frame=0'),
                 (b'frame=0',b'frame=524288'),(b'capture_us=1001',b'capture_us=999'),
                 (b'quality=1',b'quality=8'),(b'irq=0',b'irq=1'),(b'samples=4',b'samples=3'))
        for a,b in changes:self.assertFalse(check(raw.replace(a,b),0,self.fmt)['observation_pass'],(a,b))
        for line in raw.splitlines(keepends=True):
            self.assertFalse(check(raw+line,0,self.fmt)['observation_pass'])
            self.assertFalse(check(raw.replace(line,b''),0,self.fmt)['observation_pass'])
        sample=next(x for x in raw.splitlines(keepends=True) if b'SAMPLE seq=0' in x)
        corrupt=re.sub(rb'crc=[0-9a-f]{8}',b'crc=00000000',sample)
        self.assertFalse(check(raw.replace(sample,corrupt),0,self.fmt)['observation_pass'])


class StorageObservation(unittest.TestCase):
    def test_session_capability_is_explicit_and_cannot_pass_as_pool_only(self):
        from pcm_observation_evidence import pcm_storage_observation as check
        raw=b'[AUDIOPCM] STORAGE pcm_pool_max_sdu=1440 tx_slots=8 rx_slots=12 capability=pcm1440-experimental irq=0\n[AUDIOPCM] BOOT test\n'
        self.assertTrue(check(raw,1440,'pcm1440-experimental')['observation_pass'])
        self.assertFalse(check(raw,1440)['observation_pass'])
        self.assertFalse(check(raw.replace(b'pcm1440-experimental',b'unchanged'),1440,'pcm1440-experimental')['observation_pass'])
        with self.assertRaises(ValueError):check(raw,640,'pcm1440-experimental')

    def test_reported_capacity_is_separate_from_supported_format(self):
        from pcm_observation_evidence import pcm_storage_observation as check
        for capacity in (640,1440):
            raw=f'[AUDIOPCM] STORAGE pcm_pool_max_sdu={capacity} tx_slots=8 rx_slots=12 capability=unchanged irq=0\n[AUDIOPCM] BOOT test\n'.encode()
            r=check(raw,capacity);self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
            self.assertFalse(check(raw,2080-capacity)['observation_pass'])
            for line in raw.splitlines(keepends=True):
                self.assertFalse(check(raw+line,capacity)['observation_pass'])
                self.assertFalse(check(raw.replace(line,b''),capacity)['observation_pass'])
            for old,new in ((b'tx_slots=8',b'tx_slots=9'),(b'rx_slots=12',b'rx_slots=13'),
                            (b'irq=0',b'irq=1'),(b'capability=unchanged',b'capability=expanded'),
                            (b'irq=0',b'irq=0 irq=0')):
                self.assertFalse(check(raw.replace(old,new),capacity)['observation_pass'])
            lines=raw.splitlines(keepends=True)
            self.assertFalse(check(lines[1]+lines[0],capacity)['observation_pass'])
        legacy=check(b'[AUDIOPCM] BOOT legacy\n',640)
        self.assertFalse(legacy['record_available']);self.assertFalse(legacy['observation_pass'])
        for capacity in (True,None,1441):
            with self.assertRaises(ValueError):check(b'',capacity)


class LayeredPcmObservation(unittest.TestCase):
    @staticmethod
    def trace(role=0):
        # Reduced normal-stop ledger with three native RX errors, two public
        # state rejections and six callbacks cancelled before consumption.
        return (f'[AUDIOPCM] END node={role+1} fault=0 submitted=300 received=297 consumed=291 bad=0 duplicate=0 zero=3 irq=0\n'
            '[AUDIOPCM] TX_LEDGER generation=7 valid=1 submitted=300 programmed=300 returned=300 cancelled=0 expired=0 security=0 collected=300 free=2 queued=0 inflight=0 done=0 irq=0\n'
            '[AUDIOPCM] RX_NATIVE descriptors=330 errors=3 valid=327 queued=303 delivered=303 released=303 overflow=0 invalid=0 stale=0 used=0 irq=0\n'
            '[AUDIOPCM] RX_SERVICE seen=303 foreign=0 prestart=0 stopped=4 faulted=0 stale=0 invalid=0 pushed=299 push_failed=0 irq=0\n'
            '[AUDIOPCM] RX_RADIO_DELIVERY generation=7 dropped=0 resyncs=0 lost=0 irq=0\n'
            '[AUDIOPCM] RX_PERIODIC fragments=1 accepted=299 delivered=299 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 used=0 irq=0\n'
            '[AUDIOPCM] RX_PERIODIC_TOTAL epochs=1 active=0 accepted=299 delivered=299 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 used=0 irq=0\n'
            '[AUDIOPCM] RX_PUBLIC ingress=299 accepted=297 delivered=297 consumed=291 reject_state=2 reject_stale=0 reject_invalid=0 reject_late=0 reject_duplicate=0 reject_full=0 cancel_before=0 cancel_after=6 expire_before=0 expire_after=0 used=0 irq=0\n'
            '[AUDIOPCM] CONSUMPTION consumed=291 zero=3 skipped=0 expired=0 verified=0 unverified=291 local_max_us=60559 calibrated_max_us=0 scope=core-lifetime irq=0\n'
            '[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=7 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued=0 term_ack=0 term_rx=1 term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0\n'
            '[AUDIOCTRL] END node=99 fault=0 unrelated=1 irq=0\n').encode()

    def test_balanced_losses_and_zero_fill_are_never_success(self):
        from pcm_observation_evidence import layered_pcm_observation as check
        for role in (0,1):
            r=check(self.trace(role),role)
            self.assertTrue(r['accounting_consistent'],r['checks'])
            self.assertTrue(r['formal_content_clean'])
            self.assertFalse(r['no_native_rx_errors']);self.assertFalse(r['no_zero_fill'])
            self.assertEqual(r['tx_air_result'],'UNCONFIRMED');self.assertFalse(r['full_acceptance'])
            self.assertNotIn('delivery_ratio',r)
        dirty=check(self.trace().replace(b'bad=0 duplicate=0',b'bad=1 duplicate=2'),0)
        self.assertTrue(dirty['accounting_consistent']);self.assertFalse(dirty['formal_content_clean'])

    def test_each_layer_rejects_unexplained_differences(self):
        from pcm_observation_evidence import layered_pcm_observation as check
        raw=self.trace()
        for old,new in ((b'programmed=300',b'programmed=299'),(b'collected=300',b'collected=299'),
                        (b'returned=300',b'returned=299'),(b'security=0',b'security=1'),
                        (b'free=2',b'free=1'),(b'queued=0',b'queued=1'),
                        (b'valid=327',b'valid=328'),(b'delivered=303',b'delivered=302'),
                        (b'released=303',b'released=302'),(b'stopped=4',b'stopped=3'),
                        (b'epochs=1',b'epochs=2'),(b'fragments=1',b'fragments=2'),
                        (b'accepted=299',b'accepted=298'),(b'cancel_before=0',b'cancel_before=1'),
                        (b'reject_state=2',b'reject_state=1'),(b'cancel_after=6',b'cancel_after=5'),
                        (b'received=297',b'received=291'),(b'unverified=291',b'unverified=290'),
                        (b'zero=3',b'zero=0'),(b'used=0',b'used=1'),
                        (b'term_rx=1',b'term_rx=0'),(b'txpd=0',b'txpd=1'),
                        (b'generation=7',b'generation=8'),(b'irq=0',b'irq=1'),
                        (b'fault=0',b'fault=-9'),(b'node=1',b'node=2'),
                        (b'calibrated_max_us=0',b'calibrated_max_us=1000')):
            self.assertFalse(check(raw.replace(old,new,1),0)['accounting_consistent'],(old,new))

    def test_missing_duplicate_malformed_overflow_and_wrong_domain(self):
        from pcm_observation_evidence import layered_pcm_observation as check
        raw=self.trace();lines=raw.splitlines(keepends=True)
        for line in lines[:-1]:
            self.assertFalse(check(raw.replace(line,b''),0)['accounting_consistent'])
            self.assertFalse(check(raw+line,0)['accounting_consistent'])
        for bad in (b'',raw.replace(b'errors=3',b'errors=x'),
                    raw.replace(b'errors=3',b'errors=3 errors=3'),
                    raw.replace(b'errors=3',b'errors=-3'),
                    raw.replace(b'descriptors=330',b'descriptors=4294967296'),
                    raw.replace(b'consumed=291',b'consumed=18446744073709551616'),
                    raw.replace(b'[AUDIOPCM] END',b'[AUDIOCTRL] END'),
                    raw.replace(b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED',b'[AUDIOPCM] SERVICE_CHANNEL_RETIRED')):
            self.assertFalse(check(bad,0)['accounting_consistent'])
        for role in (True,None,-1,2):
            with self.assertRaises(ValueError):check(raw,role)

    def test_cancel_and_expiry_can_balance_without_rf_success(self):
        from pcm_observation_evidence import layered_pcm_observation as check
        raw=self.trace().replace(b'programmed=300 returned=300 cancelled=0 expired=0 security=0',
            b'programmed=297 returned=297 cancelled=1 expired=1 security=1')
        raw=raw.replace(b'delivered=297 consumed=291 reject_state=',b'delivered=295 consumed=291 reject_state=')
        raw=raw.replace(b'cancel_before=0 cancel_after=6 expire_before=0 expire_after=0',
            b'cancel_before=1 cancel_after=3 expire_before=1 expire_after=1')
        raw=raw.replace(b'received=297',b'received=295')
        r=check(raw,0);self.assertTrue(r['accounting_consistent'],r['checks'])
        self.assertEqual(r['tx_air_result'],'UNCONFIRMED')


class PlayoutSampleObservation(unittest.TestCase):
    @staticmethod
    def trace(reason,changes=None):
        fields=dict(reason=reason,generation=3,observation=2,period_us=10000,
            sequence=1,next_sequence=0,previous_sequence=0,previous_valid=1,fraction=0,
            arrival_us=1010000,observed_us=1010000,previous_us=1000000,due_us=1060000)
        fields.update({0:dict(observed_us=1020001),1:dict(sequence=0),
            2:dict(sequence=33,arrival_us=1330000,observed_us=1330000),
            3:dict(arrival_us=1000100,observed_us=1000100),4:dict(due_us=1010000),
            5:dict(due_us=1066000),6:dict(due_us=1010001,next_sequence=65531,fraction=-63)}.get(reason,{}))
        fields.update(changes or {})
        names='age order gap spacing cursor phase bounds argument'.split()
        return ('[AUDIOPCM] PLAYOUT_CLOCK observations=100 ignored=1 advance_us=0 delay_us=0 scope=local-phase-only irq=0\n'+
            '[AUDIOPCM] PLAYOUT_REJECT '+' '.join(f'{n}={int(i==reason)}' for i,n in enumerate(names))+' scope=local-phase-only irq=0\n'+
            '[AUDIOPCM] PLAYOUT_SAMPLE '+' '.join(f'{n}={v}' for n,v in fields.items())+' irq=0\n'+
            '[AUDIOPCM] PLAYOUT_SAMPLE_SCOPE capacity=8 stored=1 query_errors=0 scope=core-lifetime-first-per-reason irq=0\n').encode()
    def test_recomputes_pre_adjust_reason_including_gap_and_wrap(self):
        from pcm_observation_evidence import playout_sample_observation as check
        for reason in range(7):
            r=check(self.trace(reason));self.assertTrue(r['pass'],r);self.assertFalse(r['full_acceptance'])
        wrapped=self.trace(5,dict(sequence=0,previous_sequence=65535,next_sequence=65535))
        self.assertTrue(check(wrapped)['pass'])
        self.assertEqual(check(self.trace(5))['rows'][0]['projected_phase_error_us'],-6000)
        self.assertFalse(check(self.trace(7))['pass']) # Missing pointer/argument evidence is not inferred.
        self.assertFalse(check(self.trace(6,dict(fraction=-62)))['pass']) # -63/64 truncates to0.
        self.assertFalse(check(self.trace(5,dict(arrival_us=1000100)))['pass']) # Earlier spacing gate wins.
    def test_wrong_counters_context_width_and_partial_data_fail_closed(self):
        from pcm_observation_evidence import playout_sample_observation as check
        raw=self.trace(5)
        for broken in (b'',raw+raw,raw[:-1],raw.replace(b'query_errors=0',b'query_errors=1'),
                       raw.replace(b'stored=1',b'stored=0'),raw.replace(b'phase=1',b'phase=0'),
                       raw.replace(b'observation=2',b'observation=101'),raw.replace(b'irq=0',b'irq=1'),
                       raw.replace(b'due_us=1066000',b'due_us=18446744073709551616')):
            self.assertFalse(check(broken)['pass'])
    def test_empty_samples_require_zero_rejected_reasons(self):
        from pcm_observation_evidence import playout_sample_observation as check
        raw=self.trace(5);raw=b'\n'.join(l for l in raw.split(b'\n') if b'PLAYOUT_SAMPLE reason=' not in l)
        raw=raw.replace(b'stored=1',b'stored=0').replace(b'ignored=1',b'ignored=0').replace(b'phase=1',b'phase=0')
        self.assertTrue(check(raw)['pass'])
        self.assertFalse(check(raw.replace(b'phase=0',b'phase=1'))['pass'])


class ConsumptionObservation(unittest.TestCase):
    @staticmethod
    def trace():
        return (b'[AUDIOPCM] CONSUMPTION consumed=4294967300 zero=2 skipped=3 expired=1 verified=0 unverified=4294967300 local_max_us=60200 calibrated_max_us=0 scope=core-lifetime irq=0\n'
                b'[AUDIOPCM] RX_PUBLIC ingress=4294967300 accepted=4294967300 delivered=4294967300 consumed=4294967300 used=0 irq=0\n')
    def test_full_width_counts_do_not_hide_missing_timeline_or_claim_calibration(self):
        from pcm_observation_evidence import consumption_observation as check
        raw=self.trace();r=check(raw)
        self.assertTrue(r['pass']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(r['no_skipped_consumption']);self.assertFalse(r['no_zero_fill'])
        self.assertEqual(r['rows'][0]['consumed'],4294967300)
        self.assertTrue(check(raw.replace(b'skipped=3',b'skipped=0'))['no_skipped_consumption'])
        for old,new in ((b'consumed=4294967300',b'consumed=4'),(b'expired=1',b'expired=3'),
                        (b'calibrated_max_us=0',b'calibrated_max_us=1000'),
                        (b'unverified=4294967300',b'unverified=4294967299'),
                        (b'skipped=3',b'skipped=18446744073709551616')):
            self.assertFalse(check(raw.replace(old,new,1))['pass'])
    def test_duplicate_truncated_or_wrong_context_is_not_evidence(self):
        from pcm_observation_evidence import consumption_observation as check
        raw=self.trace()
        for broken in (b'',raw+raw,raw[:-1],raw.replace(b'irq=0',b'irq=1'),
                       raw.replace(b'scope=core-lifetime',b'scope=session'),
                       raw.replace(b'[AUDIOPCM] RX_PUBLIC',b'[AUDIOPCM_RETIRED] RX_PUBLIC')):
            self.assertFalse(check(broken)['pass'])


class PlayoutClockObservation(unittest.TestCase):
    def test_reject_reason_partition_is_not_quality_acceptance(self):
        from pcm_observation_evidence import playout_clock_observation as check
        row=b'[AUDIOPCM] PLAYOUT_REJECT age=1 order=1 gap=1 spacing=1 cursor=3 phase=1 bounds=1 argument=1 scope=local-phase-only irq=0\n'
        self.assertTrue(check(self.trace()+row,True)['pass'])
        self.assertNotIn('reject_rows',check(self.trace(),True))
        for bad in (row+row,row[:-1],row.replace(b'cursor=3',b'cursor=4'),
                    row.replace(b'irq=0',b'irq=1'),row.replace(b'age=1',b'age=18446744073709551616')):
            self.assertFalse(check(self.trace()+bad,True)['pass'])
    @staticmethod
    def trace():
        return (b'BOOT pcm_playout_policy=bounded-local-phase-v1\n'
                b'[AUDIOPCM] PLAYOUT_CLOCK observations=100 ignored=10 advance_us=800 delay_us=100 scope=local-phase-only irq=0\n')
    def test_local_slew_is_not_e2e(self):
        from pcm_observation_evidence import playout_clock_observation as check
        r=check(self.trace(),True);self.assertTrue(r['pass']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(check(self.trace(),False)['pass'])
        fixed=self.trace().replace(b'bounded-local-phase-v1',b'fixed')
        self.assertFalse(check(fixed,False)['pass'])
        for a in (b'observations=100',b'ignored=10',b'advance_us=800',b'delay_us=100'):
            fixed=fixed.replace(a,a.split(b'=')[0]+b'=0')
        self.assertTrue(check(fixed,False)['pass'])
    def test_corrupt_or_missing_accounting(self):
        from pcm_observation_evidence import playout_clock_observation as check
        raw=self.trace()
        for data in (b'',raw+raw,raw.replace(b'ignored=10',b'ignored=101'),
                     raw.replace(b'advance_us=800',b'advance_us=801'),raw[:-1],
                     raw.replace(b'irq=0',b'irq=1'),raw.replace(b'observations=100',b'observations=18446744073709551616')):
            self.assertFalse(check(data,True)['pass'])
        self.assertFalse(check(raw,True,5000)['pass'])


class SourceRejectionObservation(unittest.TestCase):
    def test_observed_generation_keeps_absolute_schedule_separate(self):
        from pcm_observation_evidence import source_rejection_observation as check
        raw=(b'[AUDIOPCM] SOURCE_REJECT_SCOPE records=2 rejected=2 capacity=8 irq=0\n'
            b'[AUDIOPCM] SOURCE_ORIGIN generation=1 producer_us=995000 origin_us=1000000 pending=0 waiting=0 period_us=10000 lead_us=5000 irq=0\n'
            b'[AUDIOPCM] SOURCE_REJECT slot=0 generation=1 index=2 period_us=10000 result=-5 generated_us=1020005 attempted_us=1020100 observed_us=1020200 tx_used=2 credits=0 reference_result=-4 producer_us=0 due_us=0 irq=0\n'
            b'[AUDIOPCM] SOURCE_REJECT slot=1 generation=1 index=3 period_us=10000 result=-5 generated_us=1030017 attempted_us=1030100 observed_us=1030200 tx_used=2 credits=0 reference_result=-4 producer_us=0 due_us=0 irq=0\n'
            b'[AUDIOPCM] END node=1 rejected=2 rest\n')
        self.assertFalse(check(raw)['pass']) # historical nominal-clock contract remains strict
        r=check(raw,observed_origin=True);self.assertTrue(r['pass'],r)
        self.assertEqual([s['nominal_to_generation_observation_us'] for s in r['rows']],[5,17])
        for a,b in ((b'SOURCE_ORIGIN ',b'MISSING '),(b'origin_us=1000000',b'origin_us=1000006'),
                    (b'SOURCE_ORIGIN generation=1',b'SOURCE_ORIGIN generation=2'),
                    (b'waiting=0',b'waiting=1'),(b'period_us=10000 lead',b'period_us=20000 lead'),
                    (b'generated_us=1030017',b'generated_us=1019999')):
            self.assertFalse(check(raw.replace(a,b),observed_origin=True)['pass'],(a,b))
        with self.assertRaises(ValueError):check(raw,observed_origin=1)

    @staticmethod
    def trace():
        return (b'[AUDIOPCM] SOURCE_REJECT_SCOPE records=1 rejected=1 capacity=8 irq=0\n'
            b'[AUDIOPCM] SOURCE_REJECT slot=0 generation=1 index=2 period_us=10000 result=-5 generated_us=1020000 attempted_us=1020100 observed_us=1020200 tx_used=2 credits=0 reference_result=0 producer_us=1019000 due_us=1024000 irq=0\n'
            b'[AUDIOPCM] END node=1 fault=0 submitted=2 skipped=0 rejected=1 received=1 rest\n')
    def test_valid_rejection_and_failed_reference_are_observations_not_success(self):
        from pcm_observation_evidence import source_rejection_observation as check
        raw=self.trace();r=check(raw);self.assertTrue(r['pass'])
        self.assertEqual(r['rows'][0]['observation_span_us'],100)
        self.assertEqual(r['rows'][0]['preparation_due_delta_us'],3800)
        self.assertNotIn('pcm_tx_success',r['checks'])
        busy=raw.replace(b'reference_result=0',b'reference_result=-4').replace(b'producer_us=1019000 due_us=1024000',b'producer_us=0 due_us=0')
        self.assertTrue(check(busy)['pass']);self.assertIsNone(check(busy)['rows'][0]['preparation_due_delta_us'])
        delayed=raw.replace(b'observed_us=1020200',b'observed_us=1026000')
        self.assertTrue(check(delayed)['pass']);self.assertEqual(check(delayed)['rows'][0]['preparation_due_delta_us'],-2000)
        zero=b'[AUDIOPCM] SOURCE_REJECT_SCOPE records=0 rejected=0 capacity=8 irq=0\n[AUDIOPCM] END node=1 rejected=0 rest\n'
        self.assertTrue(check(zero)['pass'])
        self.assertFalse(check(zero,'unknown')['pass'])
        twenty=raw.replace(b'period_us=10000',b'period_us=20000').replace(b'due_us=1024000',b'due_us=1034000')
        self.assertTrue(check(twenty,'lead5ms20')['pass']);self.assertFalse(check(twenty)['pass'])
    def test_bounded_records_keep_generation_and_source_order(self):
        from pcm_observation_evidence import source_rejection_observation as check
        lines=['[AUDIOPCM] SOURCE_REJECT_SCOPE records=8 rejected=10 capacity=8 irq=0']
        for i in range(8):
            g=1000000+i*10000
            lines.append(f'[AUDIOPCM] SOURCE_REJECT slot={i} generation={1 if i<4 else 3} index={i%4} period_us=10000 result=-5 generated_us={g} attempted_us={g+100} observed_us={g+200} tx_used=2 credits=0 reference_result=-4 producer_us=0 due_us=0 irq=0')
        lines.append('[AUDIOPCM] END node=1 rejected=10 rest')
        raw=('\n'.join(lines)+'\n').encode();self.assertTrue(check(raw)['pass'])
        for old,new in ((b'slot=5 generation=3 index=1',b'slot=5 generation=1 index=1'),
                        (b'slot=1 generation=1 index=1',b'slot=1 generation=1 index=0'),
                        (b'generated_us=1010000',b'generated_us=1010001'),
                        (b'attempted_us=1010100',b'attempted_us=1000100')):
            self.assertFalse(check(raw.replace(old,new))['pass'])
    def test_incomplete_or_contradictory_rows_fail_closed(self):
        from pcm_observation_evidence import source_rejection_observation as check
        raw=self.trace()
        for a,b in ((b'records=1',b'records=2'),(b'rejected=1',b'rejected=9'),(b'capacity=8',b'capacity=9'),
                    (b'slot=0',b'slot=1'),(b'result=-5',b'result=0'),(b'generation=1',b'generation=0'),
                    (b'credits=0',b'credits=1'),(b'tx_used=2',b'tx_used=8'),(b'index=2',b'index=200'),
                    (b'attempted_us=1020100',b'attempted_us=1010000'),(b'due_us=1024000',b'due_us=1024001'),
                    (b'reference_result=0',b'reference_result=-4'),(b'irq=0',b'irq=1')):
            self.assertFalse(check(raw.replace(a,b))['pass'],(a,b))
        for bad in (b'',raw+raw,raw.replace(b'SOURCE_REJECT slot=',b'MISSING slot=')):
            self.assertFalse(check(bad)['pass'])
        self.assertFalse(check(raw,'lead5ms20')['pass'])


class RetiredCreditGap(unittest.TestCase):
    @staticmethod
    def trace():
        return SourceOrigin.trace()+(b'[AUDIOPCM] TX_STARTUP_SCOPE parent=2 generation=9 count=4 irq=0\n'
            b'[AUDIOPCM] TX_RESIDENCY generation=2 samples=9 invalid=0 ticket=9 bytes=1440 event=10 submitted_us=100000 programmed_us=105000 returned_us=106000 collected_us=107000 result=-14 irq=0\n'
            b'[AUDIOPCM] TX_LEDGER generation=2 valid=1 submitted=9 programmed=9 returned=9 collected=9 cancelled=0 expired=0 security=0 free=2 queued=0 inflight=0 done=0 irq=0\n'
            b'[AUDIOPCM] SOURCE_REJECT_SCOPE records=1 rejected=1 capacity=8 irq=0\n'
            b'[AUDIOPCM] SOURCE_ORIGIN generation=9 producer_us=0 origin_us=0 pending=0 waiting=0 period_us=10000 lead_us=5000 irq=0\n'
            b'[AUDIOPCM] SOURCE_REJECT slot=0 generation=9 index=10 period_us=10000 result=-5 generated_us=106100 attempted_us=106500 observed_us=106600 tx_used=2 credits=0 reference_result=-4 producer_us=0 due_us=0 irq=0\n'
            b'[AUDIOPCM] END node=1 rejected=1 rest\n')
    def test_known_returned_ticket_and_stream_are_distinct(self):
        from pcm_observation_evidence import retired_credit_gap_observation as observe
        r=observe(self.trace(),2,9,1440);self.assertTrue(r['integrity_pass'],r)
        self.assertFalse(r['full_acceptance']);self.assertEqual(r['witnesses'],[
            {'source_index':10,'native_ticket':9,'since_retirement_at_attempt_us':500,
             'remaining_to_collection_us':500,'native_hold_us':1000,'done_wait_us':1000}])
        for raw in (self.trace().replace(b'result=-5 ',b'result=-6 '),
                    self.trace().replace(b'collected_us=107000',b'collected_us=106500')):
            r=observe(raw,2,9,1440);self.assertTrue(r['integrity_pass']);self.assertEqual(r['witnesses'],[])
    def test_missing_mixed_or_unsafe_records_cannot_explain_credit(self):
        from pcm_observation_evidence import retired_credit_gap_observation as observe
        raw=self.trace()
        for a,b in ((b'parent=2',b'parent=3'),(b'SOURCE_ORIGIN generation=9',b'SOURCE_ORIGIN generation=2'),
                    (b'returned_us=106000',b'returned_us=108000'),(b'bytes=1440',b'bytes=320'),
                    (b'free=2',b'free=1'),(b'irq=0',b'irq=1'),(b'invalid=0',b'invalid=1'),
                    (b'TX_RESIDENCY ',b'MISSING '),(b'TX_ORIGIN slot=0',b'MISSING slot=0')):
            r=observe(raw.replace(a,b,1),2,9,1440);self.assertFalse(r['integrity_pass'],(a,b));self.assertEqual(r['witnesses'],[])
        for bad in (b'',raw+raw):self.assertFalse(observe(bad,2,9,1440)['integrity_pass'])
        for args in ((True,9,1440),(2,0,1440),(2,9,1000)):
            with self.assertRaises(ValueError):observe(raw,*args)

    def test_explicit_ticket_origin_fences_old_or_malformed_stream_identity(self):
        from pcm_observation_evidence import retired_credit_gap_observation as observe
        origin=b'[AUDIOPCM] TX_RESIDENCY_ORIGIN generation=2 source_generation=9 ticket=9 valid=1 irq=0\n'
        r=observe(self.trace()+origin,2,9,1440)
        self.assertTrue(r['integrity_pass']);self.assertEqual(len(r['witnesses']),1)
        self.assertEqual(r['sample_stream_generation'],9)
        self.assertNotIn('lacks its own',r['scope'])
        r=observe(self.trace()+origin.replace(b'source_generation=9',b'source_generation=8'),2,9,1440)
        self.assertTrue(r['integrity_pass']);self.assertEqual(r['witnesses'],[])
        for bad in (origin+origin,origin.replace(b'source_generation=9',b'source_generation=10'),
                    origin.replace(b'ticket=9',b'ticket=8'),origin.replace(b'valid=1',b'valid=0'),
                    origin.replace(b'generation=2 ',b'generation=3 '),origin.replace(b'irq=0',b'irq=1')):
            r=observe(self.trace()+bad,2,9,1440)
            self.assertFalse(r['integrity_pass']);self.assertEqual(r['witnesses'],[])


class RadioTaskClockObservation(unittest.TestCase):
    @staticmethod
    def trace(role=0,wrap=False):
        rows=['[AUDIOCTRL] CLOCK_REPORT generation=7 samples=2 error=0 scope=deferred-after-media-quiet irq=0']
        for n in (1,2):
            coarse=((2**30-4000 if wrap else 8000)+(n-1)*8000)%(2**30)
            local_ref=(coarse-8)%(2**30);remote_ref=(local_ref-500 if role else local_ref)%(2**30)
            mapped=(coarse*125-(500*125+124 if role else 0))%((2**30)*125)
            before=n*1000000;seq=n+100;fine=124 if role else 0
            rows.extend((f'[AUDIOCTRL] CLOCK_TASK sample={n} generation=7 role={role} result=0 local_tick={coarse} before_us={before} after_us={before+3} resolution_us=125 quality=uncalibrated irq=0',
                f'[AUDIOCTRL] CLOCK_TASK_REFERENCE sample={n} generation=7 seq={seq} event={(65500+(n-1)*100)%65536} remote={remote_ref} local={local_ref} fine={fine} interval=80 observed_us={before-1000} mapped={mapped//125} mapped_fine={mapped%125} irq=0'))
        return ('\n'.join(rows)+'\n').encode()

    def test_actual_brackets_and_offset_projection_never_grant_calibrated_time(self):
        from pcm_observation_evidence import radio_task_clock_observation as observe
        for role in (0,1):
            for wrap in (False,True):
                r=observe(self.trace(role,wrap),7,role);self.assertTrue(r['observation_pass'],r)
                self.assertFalse(r['full_acceptance']);self.assertFalse(r['oscillator_bound_verified'])
                self.assertEqual(r['elapsed_observation']['coarse_elapsed_us'],1000000)
                self.assertEqual(r['elapsed_observation']['tcxo_elapsed_window_us'],[999995,1000005])
                self.assertEqual(r['elapsed_observation']['tcxo_minus_coarse_window_us'],[-130,130])
                self.assertEqual(r['samples'][0]['capture_width_us'],3)
                self.assertEqual(r['samples'][1]['reference_age_us'],1003)

    def test_missing_mixed_or_misclassified_clocks_are_not_accepted(self):
        from pcm_observation_evidence import radio_task_clock_observation as observe
        raw=self.trace(1)
        for a,b in ((b'quality=uncalibrated',b'quality=calibrated'),(b'resolution_us=125',b'resolution_us=1'),
                    (b'CLOCK_TASK sample=1 generation=7',b'CLOCK_TASK sample=1 generation=8'),
                    (b'samples=2',b'samples=1'),(b'error=0',b'error=-7'),
                    (b'before_us=1000000',b'before_us=0'),(b'after_us=1000003',b'after_us=999999'),
                    (b'after_us=1000003',b'after_us=1001001'),(b'observed_us=999000',b'observed_us=899999'),
                    (b'observed_us=999000',b'observed_us=1000001'),(b'fine=124',b'fine=125'),
                    (b'local_tick=8000',b'local_tick=1073741824'),(b'mapped=7499',b'mapped=7500'),
                    (b'role=1',b'role=0'),(b'seq=102',b'seq=101'),(b'event=64',b'event=65500'),
                    (b'interval=80',b'interval=65536'),(b'irq=0',b'irq=1'),(b'result=0',b'result=-4'),
                    (b'CLOCK_TASK_REFERENCE sample=1',b'MISSING sample=1')):
            r=observe(raw.replace(a,b),7,1);self.assertFalse(r['observation_pass'],(a,b));self.assertIsNone(r['elapsed_observation'])
        for bad in (b'',raw+raw,raw.replace(b'CLOCK_REPORT ',b'MISSING ')):
            self.assertFalse(observe(bad,7,1)['observation_pass'])
        for args in ((0,1),(True,1),(7,2),(7,True)):
            with self.assertRaises(ValueError):observe(raw,*args)


class SourceCreditObservation(unittest.TestCase):
    @staticmethod
    def records():
        return (b'[AUDIOPCM] SOURCE_CREDIT generation=9 polls=300 checks=2 collected=2 restored=2 errors=0 scope=latest-stream irq=0\n'
            b'[AUDIOPCM] TX_RESIDENCY_ORIGIN generation=2 source_generation=9 ticket=9 valid=1 irq=0\n')

    def test_bounded_actual_takes_distinct_from_branch_exercise_and_credit_snapshot(self):
        from pcm_observation_evidence import source_credit_observation as observe
        raw=RetiredCreditGap.trace()+self.records()
        r=observe(raw,2,9);self.assertTrue(r['observation_pass'],r)
        self.assertTrue(r['zero_credit_path_exercised']);self.assertTrue(r['native_collection_exercised'])
        self.assertTrue(r['credits_observed_returned']);self.assertFalse(r['full_acceptance'])
        idle=raw.replace(b'checks=2 collected=2 restored=2',b'checks=0 collected=0 restored=0')
        r=observe(idle,2,9);self.assertTrue(r['observation_pass'])
        for k in ('zero_credit_path_exercised','native_collection_exercised','credits_observed_returned'):
            self.assertFalse(r[k])
        # Normal public poll may also return a previously queued completion.
        mixed=raw.replace(b'checks=2 collected=2 restored=2',b'checks=2 collected=1 restored=2')
        self.assertTrue(observe(mixed,2,9)['observation_pass'])
        # The longest native residency can belong to an earlier stream.
        old=raw.replace(b'source_generation=9 ticket=9 valid',b'source_generation=8 ticket=9 valid')
        self.assertTrue(observe(old,2,9)['observation_pass'])

    def test_missing_duplicate_width_generation_and_counter_conflicts_fail_closed(self):
        from pcm_observation_evidence import source_credit_observation as observe
        raw=RetiredCreditGap.trace()+self.records()
        for a,b in ((b'polls=300',b'polls=0'),(b'polls=300',b'polls=1'),
                    (b'checks=2 collected=2',b'checks=0 collected=2'),(b'restored=2',b'restored=5'),
                    (b'checks=2 collected=2',b'checks=10 collected=10'),(b'errors=0',b'errors=1'),
                    (b'polls=300',b'polls=4294967296'),(b'restored=2',b'restored=-1'),
                    (b'source_generation=9 ticket=9 valid',b'source_generation=10 ticket=9 valid'),
                    (b'source_generation=9 ticket=9 valid',b'source_generation=9 ticket=8 valid'),
                    (b'valid=1 irq=0',b'valid=0 irq=0'),(b'scope=latest-stream',b'scope=lifetime'),
                    (b'SOURCE_CREDIT generation=9',b'SOURCE_CREDIT generation=2'),
                    (b'TX_RESIDENCY_ORIGIN generation=2',b'TX_RESIDENCY_ORIGIN generation=3'),
                    (b'irq=0',b'irq=1')):
            self.assertFalse(observe(raw.replace(a,b),2,9)['observation_pass'],(a,b))
        for bad in (b'',raw+raw,raw+self.records(),raw.replace(b'TX_RESIDENCY_ORIGIN ',b'MISSING ')):
            self.assertFalse(observe(bad,2,9)['observation_pass'])
        for args in ((True,9),(0,9),(2,2**32)):
            with self.assertRaises(ValueError):observe(raw,*args)


class RxStateObservation(unittest.TestCase):
    def test_partition_and_public_total_without_success_reclassification(self):
        from pcm_observation_evidence import rx_state_observation
        raw=(b'[AUDIOPCM] RX_PUBLIC ingress=10 accepted=8 reject_state=2 used=0 irq=0\n'
             b'[AUDIOPCM] RX_STATE_REJECT total=2 fault=0 radio_lost=0 stopping=2 ready=0 other=0 irq=0\n')
        self.assertTrue(rx_state_observation(raw)['pass'])
        for old,new in ((b'total=2',b'total=3'),(b'stopping=2',b'stopping=0'),
                        (b'reject_state=2',b'reject_state=1'),(b'irq=0',b'irq=1'),
                        (b'other=0',b'other=-1'),(b'RX_STATE_REJECT',b'MISSING')):
            self.assertFalse(rx_state_observation(raw.replace(old,new))['pass'])
        for line in raw.splitlines(True):
            self.assertFalse(rx_state_observation(raw+line)['pass'])
            self.assertFalse(rx_state_observation(raw.replace(line,b''))['pass'])
        self.assertFalse(rx_state_observation(b'')['pass'])


def trace(missing=(),extra_pd=0):
    mask=(1<<80)-1
    for n in missing:mask&=~(1<<(n-1))
    count=80-len(missing)
    digest=pcm_pdu_digest(1,[n for n in range(1,81) if n not in missing]).decode()
    lines=[f'PCM_PDU_RESULT sent=80 native_done=0 expired=80 cancelled=0 rx={count} bytes={count*320} irq=0',
           f'PCM_PDU_DIGEST peer_role=1 fnv1a={digest} bytes={count*320} irq=0 scope=task-callback-bytes',
           'PCM_SDU_RESULT accepted=80',
           f'PCM_CALLBACK_SET frames=80 seen={mask:020x} missing={len(missing)} irq=0 scope=validated-task-callback-pattern']
    for stage,owned in enumerate((0,2,2,0)):
        pd=10-owned+(extra_pd if stage>=2 else 0)
        lines.append(f'PCM_TX_POOL stage={stage} txpd={pd} buffers={6-owned} owned_txpd={owned} owned_buffers={owned} free={owned} queued=0 inflight=0 completed=0 irq=0 scope=global-and-local-not-ACB-attribution')
    lines.append('PCM_PDU_VERDICT result=0')
    return ('\n'.join(lines)+'\n').encode()


class Observations(unittest.TestCase):
    def test_owned_timer_retirement_is_not_coverage(self):
        from pcm_observation_evidence import hci_timer_observation
        owner=b'[AUDIOCTRL] HCI_COMMANDS_RETIRED model\n'
        idle=b'[AUDIOCTRL] HCI_TIMERS_RETIRED created=0 create_failed=0 queued=0 executed=0 cancelled=0 deleted=0 stale=0 failures=0 pending=0 high=0 owner=0 scope=selected-command-timers irq=0\n'
        exercised=idle.replace(b'created=0',b'created=1').replace(b'deleted=0',b'deleted=1').replace(b'high=0',b'high=1').replace(b'owner=0',b'owner=15')
        r=hci_timer_observation(owner+idle);self.assertTrue(r['pass']);self.assertFalse(r['creation_exercised']);self.assertFalse(r['timeout_exercised']);self.assertFalse(r['full_acceptance'])
        self.assertTrue(hci_timer_observation(owner+idle+owner+exercised)['pass'])
        for raw in (owner,owner+idle+owner,owner+idle.replace(b'irq=0',b'irq=1'),
                    owner+exercised.replace(b'deleted=1',b'deleted=0'),
                    owner+exercised.replace(b'pending=0',b'pending=1'),
                    owner+exercised.replace(b'failures=0',b'failures=1'),
                    owner+exercised.replace(b'high=1',b'high=9'),
                    owner+exercised.replace(b'executed=0',b'executed=1'),
                    owner+exercised+owner+idle):
            self.assertFalse(hci_timer_observation(raw)['pass'],raw)

    def test_radio_scope_requires_old_fault_generation(self):
        from pcm_observation_evidence import radio_sync_observation
        old=b'[AUDIOPCM] RX_RADIO result=0 generation=1 closed=159 missing=36 losses=1 recovered=0 invalid=0 lost=1 expired=0 irq=0\n'
        fresh=b'[AUDIOPCM] RX_RADIO result=0 generation=2 closed=6000 missing=0 losses=0 recovered=0 invalid=0 lost=0 expired=0 irq=0\n'
        scopes=(b'[AUDIOPCM] TX_RAW_SCOPE generation=1 returned=154 overflow=0 irq=0\n'
                b'[AUDIOPCM] TX_RAW_SCOPE generation=2 returned=6000 overflow=0 irq=0\n')
        self.assertTrue(radio_sync_observation(scopes+old+fresh)['pass'])
        for raw in (scopes+fresh,scopes+old,scopes+old+fresh+old,
                    scopes.replace(b'generation=2',b'generation=1')+old,
                    scopes.replace(b'irq=0',b'irq=1')+old+fresh):
            self.assertFalse(radio_sync_observation(raw)['pass'])
        # Without a retirement inventory this is only standalone record validity.
        self.assertTrue(radio_sync_observation(old)['pass'])

    def test_radio_sync_records(self):
        from pcm_observation_evidence import radio_sync_observation
        clean=b'[AUDIOPCM] RX_RADIO result=0 generation=1 closed=6000 missing=0 losses=0 recovered=0 invalid=0 lost=0 expired=0 irq=0\r\n'
        lost=b'[AUDIOPCM] RX_RADIO result=0 generation=1 closed=65 missing=32 losses=2 recovered=1 invalid=3 lost=1 expired=1 irq=0\r\n'
        for raw in (clean,lost,clean+lost.replace(b'generation=1',b'generation=2')):
            r=radio_sync_observation(raw)
            self.assertTrue(r['pass'],r)
            self.assertFalse(r['full_acceptance'])
        for raw in (b'',clean+clean,clean[:-1],lost.replace(b'irq=0',b'irq=1'),
                    clean.replace(b'result=0',b'result=-3'),clean.replace(b'generation=1',b'generation=0'),
                    clean.replace(b'invalid=0',b'invalid=4294967296'),
                    clean.replace(b'expired=0',b'expired=1'),lost.replace(b'missing=32',b'missing=31'),
                    lost.replace(b'closed=65',b'closed=33'),lost.replace(b'recovered=1',b'recovered=2'),
                    lost.replace(b'lost=1',b'lost=2'),lost.replace(b'missing=32',b'missing=66')):
            self.assertFalse(radio_sync_observation(raw)['pass'],raw)

    def test_initial_source_origin_is_not_drift_or_air_proof(self):
        from pcm_observation_evidence import source_origin_observation
        good=(b'[AUDIOPCM] SOURCE_ORIGIN generation=2 producer_us=20000 origin_us=35000 pending=0 waiting=0 period_us=10000 lead_us=5000 irq=0\n'
              b'[AUDIOPCM] SOURCE_SAMPLE slot=0 generation=2 ticket=40 index=0 generated_us=35000 before_us=35200 accepted_us=35300 irq=0\n')
        r=source_origin_observation(good)
        self.assertTrue(r['pass']);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['rows'][0]['accepted_to_prediction_us'],4700)
        # Late source does not manufacture an earlier timestamp or an air verdict.
        late=good.replace(b'before_us=35200 accepted_us=35300',b'before_us=41000 accepted_us=41200')
        self.assertEqual(source_origin_observation(late)['rows'][0]['accepted_to_prediction_us'],-1200)
        for bad in (b'',good+good,good.replace(b'irq=0',b'irq=1'),
                    good.replace(b'pending=0',b'pending=1'),good.replace(b'waiting=0',b'waiting=1'),
                    good.replace(b'lead_us=5000',b'lead_us=1000'),good.replace(b'producer_us=20000',b'producer_us=20001'),
                    good.replace(b'index=0',b'index=1'),good.replace(b'generated_us=35000',b'generated_us=34000'),
                    good.replace(b'before_us=35200',b'before_us=34000'),good.split(b'[AUDIOPCM] SOURCE_SAMPLE')[0]):
            self.assertFalse(source_origin_observation(bad)['pass'],bad)

    def test_full_and_missing_set(self):
        checks,row=observation_checks(trace(),True);self.assertTrue(all(checks.values()),checks)
        self.assertEqual(row['global_plus_local_txpd'],[10]*4)
        checks,row=observation_checks(trace((17,32,65,80)),True)
        self.assertTrue(checks['pcm_callback_set_count']);self.assertFalse(checks['pcm_callback_set_complete'])
        self.assertTrue(checks['pcm_callback_set_digest'])
        self.assertEqual(row['missing_sequences'],[17,32,65,80])

    def test_external_change_is_not_local_leak_proof(self):
        checks,row=observation_checks(trace(extra_pd=1),True)
        self.assertTrue(checks['pcm_local_reservations'])
        self.assertEqual(row['global_plus_local_txpd'],[10,10,11,11])
        self.assertIn('unproven',row['other_owner_attribution'])

    def test_missing_duplicate_context_and_counts(self):
        good=trace()
        for bad in (b'',good+good,good.replace(b'irq=0',b'irq=1'),
                    good.replace(b'missing=0',b'missing=4'),good.replace(b'rx=80',b'rx=79'),
                    good.replace(b'owned_txpd=2',b'owned_txpd=1',1),
                    good.replace(b'stage=2',b'stage=3'),good.replace(b'PCM_PDU_VERDICT',b'NO_VERDICT')):
            self.assertFalse(all(observation_checks(bad,True)[0].values()))
        self.assertFalse(all(observation_checks(good,False)[0].values()))
        self.assertTrue(all(observation_checks(b'',False)[0].values()))
        # Same frame count with a different claimed missing frame must fail
        # the independent digest over the received set, not silently agree.
        bad=trace((80,)).replace(b'seen=7fffffffffffffffffff',b'seen=bfffffffffffffffffff')
        self.assertFalse(observation_checks(bad,True)[0]['pcm_callback_set_digest'])


class TxRaw(unittest.TestCase):
    def test_bit13_integrity_is_not_semantics(self):
        raw=(b'[AUDIOPCM] TX_RAW_SCOPE generation=1 returned=4 overflow=0 irq=0\n'
             b'[AUDIOPCM] TX_RAW_SOURCE slot=0 pc=1234 context=0 samples=4 b13_00=1 b13_01=1 b13_10=1 b13_11=1 or8=8320 or10=128 irq=0\n')
        result=tx_raw_observation(raw)
        self.assertTrue(result['pass'],result)
        self.assertEqual(result['programmed_bit13_set'],2)
        self.assertEqual(result['retired_bit13_set'],2)
        self.assertIn('UNCONFIRMED',result['scope'])
        for bad in (b'',raw+raw,raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'overflow=0',b'overflow=1'),raw.replace(b'returned=4',b'returned=5'),
                    raw.replace(b'samples=4',b'samples=3'),raw.replace(b'or8=8320',b'or8=128'),
                    raw.replace(b'context=0',b'context=4'),raw.replace(b'slot=0',b'slot=4')):
            self.assertFalse(tx_raw_observation(bad)['pass'],bad)


class ConnectionNotification(unittest.TestCase):
    def test_native_drain_is_not_recovery(self):
        raw=(b'[AUDIOCTRL] READY node=1 client=1 server=1 host_tid=15\n'
             b'[AUDIOCTRL] CONNECTION_CONTEXT producer_tid=9 generation=1 queued_error=0 irq=0\n'
             b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=0 irq=0\n'
             b'[AUDIOCTRL] CONNECTION_CONTEXT producer_tid=9 generation=1 queued_error=0 irq=0\n'
             b'[AUDIOCTRL] CONNECTION_RETIRED submitted=2 completed=2 rejected=0 pending=0 high=1 faults=0 producer=15 consumer=9 scope=connection-state-only irq=0\n')
        self.assertTrue(connection_notification_observation(raw)['pass'])
        for bad in (b'',raw+raw,raw.replace(b'completed=2',b'completed=1'),
                    raw.replace(b'pending=0',b'pending=1'),raw.replace(b'faults=0',b'faults=1'),
                    raw.replace(b'producer=15',b'producer=6'),raw.replace(b'consumer=9',b'consumer=15'),
                    raw.replace(b'state=2',b'state=1'),raw.replace(b'irq=0',b'irq=1')):
            self.assertFalse(connection_notification_observation(bad)['pass'],bad)


class NativeTxWindow(unittest.TestCase):
    @staticmethod
    def trace(count):
        groups=4//count;wire=4-count
        rows=[f'[AUDIOPCM] TX_COUNTER_SCOPE generation=1 groups={groups} quota_waits=1 faults=0 new_packets={count} used={count} batch_high={count} descriptor_base={wire+count} wire_base={wire} irq=0',
              '[AUDIOPCM] TX_LEDGER generation=1 valid=1 submitted=4 programmed=4 returned=4 collected=4 cancelled=0 expired=0 security=0 free=2 queued=0 inflight=0 done=0 irq=0']
        rows.extend(f'[AUDIOPCM] TX_STARTUP slot={i} generation=1 ticket={i+1} raw=1 packet={i+count} wire={i} irq=0' for i in range(4))
        return ('\n'.join(rows)+'\n').encode()

    def test_separate_descriptor_and_actual_wire_domains(self):
        from pcm_observation_evidence import native_tx_counter_observation as observe
        for count in (1,2):
            raw=self.trace(count);r=observe(raw,count,1)
            self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
            self.assertEqual(r['samples'][0]['packet']-r['samples'][0]['wire'],count)
            self.assertFalse(observe(raw,3-count,1)['observation_pass'])
            self.assertFalse(observe(raw,count,2)['observation_pass'])
            for a,b in ((b'faults=0',b'faults=1'),(b'quota_waits=1',b'quota_waits=-1'),
                        (b'used='+str(count).encode(),b'used=0'),(b'batch_high='+str(count).encode(),b'batch_high=3'),
                        (b'groups='+str(4//count).encode(),b'groups=1'),(b'wire_base='+str(4-count).encode(),b'wire_base=-1'),
                        (b'descriptor_base=4',b'descriptor_base=549755813888'),(b'collected=4',b'collected=3'),
                        (b'returned=4',b'returned=3'),(b'queued=0',b'queued=1'),(b'irq=0',b'irq=1'),
                        (b'generation=1 ticket',b'generation=2 ticket'),(b'ticket=1',b'ticket=2'),
                        (b'raw=1',b'raw=0'),(b'wire=3',b'wire=1')):
                self.assertFalse(observe(raw.replace(a,b),count,1)['observation_pass'],(count,a,b))
            for damaged in (b'',raw+raw,raw.replace(b'TX_STARTUP slot=3',b'MISSING slot=3')):
                self.assertFalse(observe(damaged,count,1)['observation_pass'])
        for count in (True,0,3,1.0):
            with self.assertRaises(ValueError):observe(b'',count,1)
        for generation in (True,0,2**32,1.0):
            with self.assertRaises(ValueError):observe(b'',1,generation)


class NativeCounter(unittest.TestCase):
    def test_two_wraps_and_bad_ledgers(self):
        raw=b'[AUDIOPCM] NATIVE_COUNTER result=0 generation=1 starts=139859 cancels=141 wraps=2 high=2 low=8928 fault=0 irq=0\n'
        self.assertTrue(native_counter_observation(raw)['pass'])
        for bad in (b'',raw+raw,raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'fault=0',b'fault=-3'),raw.replace(b'result=0',b'result=-1'),
                    raw.replace(b'low=8928',b'low=8927'),raw.replace(b'high=2',b'high=0'),
                    raw.replace(b'wraps=2',b'wraps=1'),raw.replace(b'cancels=141',b'cancels=-1'),
                    raw.replace(b'generation=1',b'generation=0')):
            self.assertFalse(native_counter_observation(bad)['pass'],bad)


class StartupTiming(unittest.TestCase):
    @staticmethod
    def trace(generation=1,parent=1):
        rows=[f'[AUDIOPCM] TX_STARTUP_SCOPE parent={parent} generation={generation} count=4 irq=0']
        for i,wire in enumerate((14,16,17,18)):
            t=100000+i*10000;programmed=101000+(i+(i>0))*10000
            rows.append(f'[AUDIOPCM] SOURCE_SAMPLE slot={i} generation={generation} ticket={i+1} index={i} generated_us={t} before_us={t+5} accepted_us={t+10} irq=0')
            rows.append(f'[AUDIOPCM] TX_STARTUP slot={i} parent={parent} generation={generation} ticket={i+1} bytes=320 raw=1 packet={wire} wire={wire} event={wire} submitted_us={t+100} programmed_us={programmed} returned_us={programmed+6000} collected_us={programmed+6100} result=-14 irq=0')
        return ('\n'.join(rows)+'\n').encode()

    def test_slot_gap_does_not_become_source_loss_or_air_success(self):
        from pcm_observation_evidence import startup_timing_observation
        r=startup_timing_observation(self.trace()+self.trace(2,2))
        self.assertTrue(r['pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(len(r['streams']),2)
        for s in r['streams']:
            self.assertEqual(s['steps'][0],{'source_index_delta':1,'native_wire_delta':2,
                'program_delta_us':20000,'native_submit_delta_us':10000})
            self.assertEqual(s['samples'][1]['native_queue_us'],10900)

    def test_missing_ambiguous_or_nonprogrammed_samples_fail(self):
        from pcm_observation_evidence import startup_timing_observation
        raw=self.trace()
        for a,b in ((b'count=4',b'count=3'),(b'parent=1 generation=1 ticket',b'parent=2 generation=1 ticket'),
                    (b'index=0',b'index=-1'),(b'ticket=1',b'ticket=2'),(b'irq=0',b'irq=1'),
                    (b'raw=1',b'raw=0'),(b'bytes=320',b'bytes=319'),
                    (b'programmed_us=101000',b'programmed_us=100001'),
                    (b'accepted_us=100010',b'accepted_us=100101'),(b'index=1',b'index=3')):
            self.assertFalse(startup_timing_observation(raw.replace(a,b))['pass'],(a,b))
        for bad in (b'',raw+raw,raw.replace(b'SOURCE_SAMPLE',b'NO_SOURCE'),
                    raw.replace(b'TX_STARTUP slot=3',b'MISSING slot=3')):
            self.assertFalse(startup_timing_observation(bad)['pass'])


class SourceOrigin(unittest.TestCase):
    @staticmethod
    def trace():
        rows=[]
        for i in range(4):
            scheduled=i*10000;generated=scheduled+1250
            common=f'slot={i} generation=9 ticket={i+1} index={i}'
            rows.extend((
                f'[AUDIOPCM] SOURCE_SAMPLE {common} generated_us={generated} before_us={generated+2} accepted_us={generated+10} irq=0',
                f'[AUDIOPCM] SOURCE_SCHEDULE {common} scheduled_us={scheduled} generated_us={generated} deadline_us={scheduled+100000} irq=0',
                f'[AUDIOPCM] TX_ORIGIN slot={i} generation=2 source_generation=9 ticket={i+1} valid=1 generated_us={generated} deadline_us={scheduled+100000} submitted_us={generated+5} programmed_us={generated+30} irq=0',
                f'[AUDIOPCM] TX_STARTUP slot={i} parent=2 generation=9 ticket={i+1} submitted_us={generated+5} programmed_us={generated+30} irq=0'))
        return ('\n'.join(rows)+'\n').encode()

    def test_exact_observation_distinct_generation_and_preempted_return(self):
        from pcm_observation_evidence import native_tx_origin_observation as observe
        r=observe(self.trace(),2)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['samples'][0]['scheduled_to_completion_observation_us'],1250)
        # Timestamp zero remains a valid source observation, not "unknown".
        raw=self.trace().replace(b'generated_us=1250 ',b'generated_us=0 ')
        self.assertTrue(observe(raw,2)['observation_pass'])

    def test_missing_mixed_or_extended_expiry_fails(self):
        from pcm_observation_evidence import native_tx_origin_observation as observe
        raw=self.trace()
        for a,b in ((b'source_generation=9',b'source_generation=2'),
                    (b'valid=1',b'valid=0'),(b'parent=2',b'parent=3'),
                    (b'generated_us=1250',b'generated_us=1251'),
                    (b'index=1',b'index=-1'),(b'irq=0',b'irq=1'),
                    (b'deadline_us=100000',b'deadline_us=101250'),
                    (b'scheduled_us=0',b'scheduled_us=2000'),
                    (b'programmed_us=1280',b'programmed_us=100000'),
                    (b'SOURCE_SCHEDULE slot=3',b'MISSING slot=3')):
            self.assertFalse(observe(raw.replace(a,b,1),2)['observation_pass'],(a,b))
        for bad in (b'',raw+raw):self.assertFalse(observe(bad,2)['observation_pass'])
        for generation in (True,0,-1,2**32):
            with self.assertRaises(ValueError):observe(raw,generation)


class SourceAlignmentObservationTests(unittest.TestCase):
    @staticmethod
    def trace(**changes):
        values=dict(version=1,parent=7,session=2,cycle=4294967295,generation=19,period_us=10000,
            attempts=1,busy=0,missed_origin=0,saturated=0,queried=1,
            first_before_us=1000000,before_us=1000000,after_us=1000001,producer_us=1000001,
            origin_us=1005001,wake_us=0,deadline_us=1100000,query_result=0,decision=0,arm_result=0)
        values.update(changes)
        return ('[AUDIOPCM] SOURCE_ALIGNMENT '+' '.join(f'{k}={v}' for k,v in values.items())+
                ' scope=latest-query-per-start-local-tcxo irq=0\n').encode()

    clean_error=(b'[AUDIOPCM] FIRST_FAILURE version=1 parent=7 session=2 generation=0 phase=0 line=0 result=0 observed_us=0 '
                 b'scope=first-owner-task-endpoint-error-source-bound irq=0\n')

    def test_fresh_producer_and_latest_only_scope(self):
        from pcm_observation_evidence import source_alignment_observation as observe
        row=self.trace(attempts=4,busy=3)
        result=observe(row+self.clean_error)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['earlier_attempts_not_recorded'],3)
        self.assertFalse(result['full_acceptance'])
        for raw in (b'',row,row+row+self.clean_error,row+self.clean_error+self.clean_error,row+self.clean_error[:-1],
                    (row+self.clean_error).replace(b'irq=0',b'irq=1'),
                    self.trace(version=2)+self.clean_error,
                    self.trace(producer_us=1000002)+self.clean_error,
                    self.trace(saturated=1)+self.clean_error,
                    self.trace(origin_us=1000000)+self.clean_error,
                    self.trace(after_us=1100000)+self.clean_error,
                    self.trace(attempts=-1)+self.clean_error):
            self.assertFalse(observe(raw)['observation_pass'],raw)

    def test_busy_and_expired_query_are_not_pcm_success(self):
        from pcm_observation_evidence import source_alignment_observation as observe
        for row in (self.trace(query_result=-4,decision=-4,busy=1,producer_us=0,origin_us=0,wake_us=1001001),
                    self.trace(decision=-4,busy=1,missed_origin=1,origin_us=1000001,wake_us=1001001),
                    self.trace(decision=-4,busy=1,arm_result=-13,query_result=-4,wake_us=1001001),
                    self.trace(decision=-8,queried=0,query_result=0,before_us=1100000,after_us=1100000,origin_us=0,producer_us=0)):
            error=self.clean_error
            if b'decision=-8' in row or b'arm_result=-13' in row:
                code=b'-8' if b'decision=-8' in row else b'-13'
                error=error.replace(b'generation=0 phase=0 line=0 result=0 observed_us=0',
                    b'generation=19 phase=4 line=2011 result='+code+b' observed_us=1100000')
                self.assertFalse(observe(row+self.clean_error)['observation_pass'])
            result=observe(row+error)
            self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['full_acceptance'])
        for row in (self.trace(decision=-4,busy=0,wake_us=1001001),
                    self.trace(query_result=-4,decision=-4,busy=1,wake_us=1100001),
                    self.trace(query_result=-4,decision=-4,busy=1,wake_us=1000001)):
            self.assertFalse(observe(row+self.clean_error)['observation_pass'])

    def test_first_error_preserves_data_and_does_not_claim_root(self):
        from pcm_observation_evidence import source_alignment_observation as observe
        error=self.clean_error.replace(b'generation=0 phase=0 line=0 result=0 observed_us=0',
                                      b'generation=19 phase=4 line=2011 result=-11 observed_us=1000001')
        result=observe(self.trace(decision=-11,producer_us=1000002)+error)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['first_errors'][0]['result'],-11)
        self.assertEqual(result['failed_latest_decisions'],1)
        self.assertFalse(result['full_acceptance'])
        for raw in (error.replace(b'line=2011',b'line=0'),
                    error.replace(b'result=-11',b'result=1'),
                    error.replace(b'version=1',b'version=2')):
            self.assertFalse(observe(self.trace()+raw)['observation_pass'])


if __name__=='__main__':unittest.main()
