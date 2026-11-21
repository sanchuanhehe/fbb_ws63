import unittest
from fault_live_evidence import observation, SCOPE


def fixture():
    return (f'[AUDIOPCM] FAULT_LIVE_SCOPE version=1 parent=1 session=1 node=1 seen=1 stream=2 core=2 event=3 op=4 state=7 result=-8 channel=0 rx=0 host=0 before_us=1090000 after_us=1090010 scope={SCOPE} irq=0\n'
        '[AUDIOPCM] FAULT_LIVE_CHANNEL parent=1 stream=2 native=1 rx_epoch=2 ready=1 busy=1 working=1 receiving=0 transmitting=0 closed=0 map_pending=0 lost=0 queued=0 inflight=1 streaming=1 associated=1 seen=210 pushed=200 failed=10 stopped=0 stale=0 invalid=0 irq=0\n'
        '[AUDIOPCM] FAULT_LIVE_RX parent=1 stream=2 generation=1 epoch=2 cookie=1 task=3 handle=1 acb=0 fault=0 active=1 paused=0 held=0 stop=0 stopping=0 dead=0 parent_dead=0 polling=0 head=2 tail=0 used=2 high=12 points=2 irq=0\n'
        '[AUDIOPCM] FAULT_LIVE_RX_TOTAL parent=1 stream=2 descriptors=230 errors=10 copied=220 delivered=210 full=18 stale=8 blocked=0 retired=218 cancelled=8 borrowed=0 saturated=0 irq=0\n'
        '[AUDIOPCM] FAULT_LIVE_FIFO parent=1 stream=2 row=0 slot=0 generation=1 epoch=2 handle=1 bytes=323 event=110 group=110 raw_status=0 metadata=1 base=100000 enq_before_us=1089000 enq_after_us=1089001 deq_us=0 irq=0\n'
        '[AUDIOPCM] FAULT_LIVE_FIFO parent=1 stream=2 row=1 slot=1 generation=1 epoch=2 handle=1 bytes=323 event=111 group=111 raw_status=0 metadata=1 base=110000 enq_before_us=1089500 enq_after_us=1089501 deq_us=0 irq=0\n'
        '[AUDIOPCM] FAULT_LIVE_TX parent=1 stream=2 submitted=200 programmed=198 returned=197 collected=196 cancelled=0 expired=0 free=0 queued=1 inflight=0 done=1 txpd=1 buffers=1 paused=0 irq=0\n'
        '[AUDIOPCM] FAULT_LIVE_HOST parent=1 stream=2 captured_us=1090005 enq_begin_us=1088000 enq_end_us=1088001 enter_us=1088010 previous_exit_us=1087000 post=21 previous_post=20 running=1 pending=0 dirty=0 stage=7 stage_post=21 stage_begin_us=1090001 marks=2 errors=0 history_used=1 history_errors=0 irq=0\n'
        '[AUDIOPCM] FAULT_LIVE_HOST_POINT parent=1 stream=2 row=0 post=21 at_us=1090001 stage=7 mark=2 irq=0\n').encode()


class FaultLive(unittest.TestCase):
    def test_metadata_does_not_prove_retirement_or_cause(self):
        q = observation(fixture()); self.assertTrue(q['snapshot_complete'], q)
        self.assertFalse(q['observation_pass']); self.assertEqual(q['capture_wall_us'], 10)
        raw = b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 fault=-9 notification_error=0 irq=0\n' + fixture()
        q = observation(raw); self.assertTrue(q['observation_pass'], q)
        for k in ('full_acceptance', 'root_cause_proven', 'air_delivery_proven', 'automatic_recovery_proven'):
            self.assertFalse(q[k])

    def test_missing_duplicate_truncated_old_generation_and_ring_shape(self):
        raw = fixture()
        for line in raw.splitlines(keepends=True):
            for bad in (raw.replace(line, b''), raw + line, raw.replace(line, line[:-2])):
                self.assertFalse(observation(bad)['snapshot_complete'])
        for old, new in ((b'scope='+SCOPE.encode(), b'scope=unknown'), (b'core=2', b'core=1'),
                (b'points=2', b'points=3'), (b'head=2', b'head=1'), (b'tail=0', b'tail=12'),
                (b'row=1 slot=1', b'row=1 slot=0'), (b'bytes=323', b'bytes=641'),
                (b'after_us=1090010', b'after_us=1089999'), (b'saturated=0', b'saturated=1'),
                (b'history_used=1', b'history_used=2'), (b'irq=0', b'irq=1'), (b'host=0', b'host=-3')):
            with self.subTest(old=old): self.assertFalse(observation(raw.replace(old, new))['snapshot_complete'])

    def test_manifest_is_typed_paired_and_requires_existing_history(self):
        from pcm_profile import periodic_body_capture_profile
        from test_periodic_body_psk4m import build
        boards = {sn:dict(build(n), node=n, pcm_fault_source_version=1, pcm_fault_stream_version=1,
            pcm_fault_live_version=1, pcm_body_host_history_version=1, pcm_host_stage_version=1,
            pcm_host_history_version=1, pcm_rx_admission_trace_version=1)
            for sn,n in (('23121301',1), ('23121305',2))}
        periodic_body_capture_profile(boards)
        for key, value in (('pcm_fault_live_version', True), ('pcm_fault_live_version', 2),
                ('pcm_fault_live_version', 0), ('pcm_fault_stream_version', 0),
                ('pcm_body_host_history_version', 0), ('pcm_rx_admission_trace_version', 0)):
            bad = {k:dict(v) for k,v in boards.items()}; bad['23121305'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError): periodic_body_capture_profile(bad)


if __name__ == '__main__': unittest.main()
