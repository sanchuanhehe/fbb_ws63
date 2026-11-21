import unittest
from secure_pcm_evidence import fault_source_observation,fault_stream_observation


class FaultStreamHistory(unittest.TestCase):
    def test_build_capture_revision_is_explicit_typed_and_paired(self):
        from pcm_profile import periodic_body_capture_profile
        from test_periodic_body_psk4m import build
        boards={sn:dict(build(node),node=node,pcm_fault_source_version=1,pcm_fault_stream_version=1)
            for sn,node in (('23121301',1),('23121305',2))}
        periodic_body_capture_profile(boards)
        for key,value in (('pcm_fault_stream_version',True),('pcm_fault_stream_version',2),
                          ('pcm_fault_stream_version',0),('pcm_fault_source_version',0),('pcm_restart_experiment',False)):
            bad={k:dict(v) for k,v in boards.items()};bad['23121305'][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_capture_profile(bad)

    @staticmethod
    def fixture():
        return (
            '[AUDIOPCM] END node=1 fault=-8 submitted=40 received=28 consumed=25 zero=12 rejected=0 skipped=0 irq=0\n'
            '[AUDIOPCM] RETIRED_REPORT_CAPTURE session=1 parent=7 captured_us=2200000 stored=1 held=1 dropped=0 irq=0\n'
            '[AUDIOPCM] REARM_RETIRED session=1 parent=7 fault=-8 core_generation=3 tx_used=0 rx_used=0 credits=2 state=parked irq=0\n'
            '[AUDIOCTRL] PARENT_AUTH_RETIRED generation=7 fault=-9 notification_error=0 irq=0\n'
            '[AUDIOPCM] FAULT_SOURCE_RUN version=1 parent=7 session=1 generation=2 period_us=10000 fault=-8 generated=10 first_index=0 last_index=9 first_us=2000000 last_us=2090000 stop_observed_us=2100000 stop_kind=4 clock_errors=0 captured_us=2200000 emitted_us=2250000 slot=0 capacity=1 dropped=0 scope=frozen-local-generation-completion-not-observation-window irq=0\n'
            '[AUDIOPCM] FAULT_STREAM_SCOPE version=1 parent=7 session=1 rows=2 completed=1 capacity=2 overflow=0 invalid=0 captured_us=2200000 emitted_us=2250000 scope=frozen-existing-cycles-before-rearm irq=0\n'
            '[AUDIOPCM] FAULT_STREAM_RUN version=1 parent=7 session=1 index=0 generation=1 completed=1 period_us=10000 bytes=320 request_us=900000 start_us=950000 end_us=1350000 generated=30 first_index=0 last_index=29 first_us=1000000 last_us=1290000 stop_observed_us=1300000 stop_kind=1 clock_errors=0 submitted_total=30 received_total=20 consumed_total=18 zero_total=10 rejected_total=0 skipped_total=0 samples=1 scope=endpoint-cumulative-at-stream-boundary irq=0\n'
            '[AUDIOPCM] FAULT_STREAM_CALLBACK version=1 parent=7 session=1 index=0 slot=0 generation=1 seq=65535 frame=1 bytes=320 crc=01234567 capture_us=1200000 irq=0\n'
            '[AUDIOPCM] FAULT_STREAM_RUN version=1 parent=7 session=1 index=1 generation=2 completed=0 period_us=10000 bytes=320 request_us=1900000 start_us=1950000 end_us=2200000 generated=10 first_index=0 last_index=9 first_us=2000000 last_us=2090000 stop_observed_us=2100000 stop_kind=4 clock_errors=0 submitted_total=40 received_total=28 consumed_total=25 zero_total=12 rejected_total=0 skipped_total=0 samples=1 scope=endpoint-cumulative-at-stream-boundary irq=0\n'
            '[AUDIOPCM] FAULT_STREAM_CALLBACK version=1 parent=7 session=1 index=1 slot=0 generation=2 seq=0 frame=2 bytes=320 crc=abcdef01 capture_us=2050000 irq=0\n').encode()

    def test_cross_generation_counts_without_changing_historical_verdict(self):
        raw=self.fixture();old=fault_source_observation(raw);q=fault_stream_observation(raw,10000)
        self.assertFalse(old['observation_pass']);self.assertFalse(old['checks']['source_counts'])
        self.assertEqual(q['legacy'],old);self.assertTrue(q['observation_pass'])
        self.assertEqual([s['submitted'] for s in q['stream_deltas']],[30,10])
        self.assertEqual([s['received'] for s in q['stream_deltas']],[20,8])
        self.assertEqual([s['source_completion_span_us'] for s in q['stream_deltas']],[290000,90000])
        self.assertEqual(q['callback_metadata'][0]['crc'],0x01234567)
        for key in ('full_acceptance','automatic_recovery_proven','calibrated_e2e_proved','callback_content_CRC_verified'):
            self.assertFalse(q[key])
        self.assertFalse(fault_stream_observation(raw,20000)['observation_pass'])

    def test_absent_duplicate_truncated_and_unordered_history_fail_closed(self):
        raw=self.fixture();lines=raw.splitlines(keepends=True)
        for tag in (b'FAULT_STREAM_SCOPE ',b'FAULT_STREAM_RUN ',b'FAULT_STREAM_CALLBACK '):
            line=next(x for x in lines if tag in x)
            for bad in (raw.replace(line,b''),raw+line,raw.replace(line,line[:-2])):
                with self.subTest(tag=tag):self.assertFalse(fault_stream_observation(bad)['observation_pass'])
        scope=next(x for x in lines if b'FAULT_STREAM_SCOPE ' in x)
        raw=raw.replace(scope,b'');self.assertFalse(fault_stream_observation(scope+raw)['observation_pass'])

    def test_owner_counter_rollback_clock_overflow_and_old_events_are_not_repaired(self):
        raw=self.fixture()
        cases=((b'rows=2 completed=1',b'rows=1 completed=1'),(b'overflow=0',b'overflow=1'),
            (b'invalid=0',b'invalid=1'),(b'capacity=2 overflow',b'capacity=4 overflow'),
            (b'captured_us=2200000 emitted_us=2250000 scope=frozen-existing',b'captured_us=2200001 emitted_us=2250000 scope=frozen-existing'),
            (b'submitted_total=40',b'submitted_total=29'),(b'submitted_total=40',b'submitted_total=41'),
            (b'received_total=28',b'received_total=29'),(b'generated=10 first_index=0 last_index=9 first_us=2000000',b'generated=9 first_index=0 last_index=9 first_us=2000000'),
            (b'request_us=1900000',b'request_us=1300000'),(b'last_us=2090000 stop_observed_us=2100000 stop_kind=4 clock_errors=0 submitted_total',
                b'last_us=2200001 stop_observed_us=2100000 stop_kind=4 clock_errors=0 submitted_total'),
            (b'index=1 generation=2 completed=0',b'index=1 generation=1 completed=0'),
            (b'index=1 slot=0 generation=2',b'index=1 slot=0 generation=1'),
            (b'seq=0 frame=2',b'seq=65536 frame=2'),(b'crc=abcdef01',b'crc=abc'),
            (b'capture_us=2050000',b'capture_us=2200001'),(b'samples=1 scope=endpoint',b'samples=2 scope=endpoint'),
            (b'FAULT_STREAM_SCOPE version=1',b'FAULT_STREAM_SCOPE version=2'),
            (b'fault=-9 notification_error=0',b'fault=-9 notification_error=1'))
        for old,new in cases:
            with self.subTest(old=old):
                self.assertIn(old,raw);self.assertFalse(fault_stream_observation(raw.replace(old,new))['observation_pass'])

    def test_old_hardware_with_no_history_stays_missing(self):
        from test_secure_pcm_evidence import FaultSourceEvidence
        raw=FaultSourceEvidence().fixture()
        self.assertTrue(fault_source_observation(raw)['observation_pass'])
        self.assertFalse(fault_stream_observation(raw)['observation_pass'])


if __name__=='__main__':unittest.main()
