import struct
import unittest
import zlib
from pcm_recovery_evidence import observe,observe_partial,observe_media_loss,observe_control_timing,observe_retired_reports


def retired_trace():
    identity=b'[AUDIOPCM] SESSION id=1 parent=1 pattern_base=1 irq=0\n'
    totals=b'[AUDIOPCM] END node=1 fault=-7 received=3 consumed=2 bad=0 irq=0\n'
    stats=b'[AUDIOPCM] STATS tx_used=1 rx_used=1 credits=1\n'
    detail=(identity+b'[AUDIOPCM] TRACE end_us=900 samples=0 sync_records=1 irq=0\n'+
        b'[AUDIOPCM] SYNC_CAPTURE generation=1 irq=0\n'+totals+stats)
    detail+=b''.join(b'[AUDIOPCM] '+tag+b' irq=0\n' for tag in
        (b'RX_PUBLIC',b'SOURCE_STOP',b'TX_REJECT',b'TX_OUTCOME',b'TX_PUBLIC_DELAY',
         b'SOURCE_TIMING',b'SOURCE_ORIGIN',b'DEADLINE'))
    return (identity+totals+stats+
        b'[AUDIOPCM] RETIRED_REPORT_CAPTURE session=1 parent=1 captured_us=1000 stored=1 held=1 dropped=0 irq=0\n'+
        trace()+b'[AUDIOPCM] RETIRED_REPORT_BEGIN session=1 parent=1 captured_us=1000 irq=0\n'+
        detail.replace(b'[AUDIOPCM]',b'[AUDIOPCM_RETIRED]')+
        b'[AUDIOPCM] RETIRED_REPORT_END session=1 parent=1 irq=0\n')


class RetiredReports(unittest.TestCase):
    def test_actual_crlf_with_nonempty_retired_samples(self):
        raw=retired_trace().replace(b'samples=0',b'samples=2')
        samples=(b'[AUDIOPCM_RETIRED] SAMPLE seq=0 frame=0 bytes=320 crc=12345678 irq=0\n'
                 b'[AUDIOPCM_RETIRED] SAMPLE seq=1 frame=1 bytes=320 crc=87654321 irq=0\n')
        raw=raw.replace(b'[AUDIOPCM_RETIRED] SYNC_CAPTURE',samples+b'[AUDIOPCM_RETIRED] SYNC_CAPTURE')
        for eol in (raw,raw.replace(b'\n',b'\r\n')):
            r=observe_retired_reports(eol);self.assertTrue(r['pass'],r)
            self.assertEqual(r['snapshots'][0]['sample_records'],2)
            self.assertFalse(observe_retired_reports(eol.replace(b'samples=2',b'samples=3'))['pass'])

    def test_frozen_summary_matches_and_never_becomes_live_rx(self):
        raw=retired_trace();r=observe_retired_reports(raw)
        self.assertTrue(r['pass'],r);self.assertFalse(r['full_acceptance'])
        # No boot marker between capture and flush in a real single boot.
        raw=raw.replace(b'[AUDIOPCM] BOOT restart=1\n',b'')
        resumed=observe(raw,1)
        self.assertTrue(resumed['formal_rx_resumed'],resumed)
        self.assertTrue(resumed['retired_reports']['pass'])
        self.assertEqual(resumed['metrics']['received'],195)

    def test_lost_overflow_duplicate_wrong_identity_and_early_output_fail(self):
        raw=retired_trace()
        changes=((b'stored=1',b'stored=0'),(b'dropped=0',b'dropped=1'),
            (b'held=1',b'held=3'),(b'[AUDIOPCM_RETIRED] END node=1 fault=-7 received=3',
             b'[AUDIOPCM_RETIRED] END node=1 fault=-7 received=4'),
            (b'[AUDIOPCM_RETIRED] SESSION id=1',b'[AUDIOPCM_RETIRED] SESSION id=9'),
            (b'samples=0',b'samples=1'),(b'sync_records=1',b'sync_records=0'),
            (b'end_us=900',b'end_us=1001'),(b'captured_us=1000 irq=0',b'captured_us=1001 irq=0'),
            (b'fault=0',b'fault=-7'),(b'RETIRED_REPORT_END',b'LOST_END'),(b'irq=0',b'irq=1'),
            (b'[AUDIOPCM_RETIRED] RX_PUBLIC',b'[AUDIOPCM_RETIRED] LOST_RX_PUBLIC'))
        for a,b in changes:
            self.assertFalse(observe_retired_reports(raw.replace(a,b))['pass'],(a,b))
        for bad in (b'',raw+raw,raw+b'[AUDIOPCM_RETIRED] END fault=0\n',
                    raw+b'[AUDIOCTRL] RETIRED_REPORT_UNAVAILABLE generation=2 result=-3 irq=0\n'):
            self.assertFalse(observe_retired_reports(bad)['pass'])


def trace(node=1,period_us=10000):
    lines=['[AUDIOPCM] BOOT restart=1',
      '[AUDIOPCM] FAULT_POOLS tx_used=0 rx_used=0 native_rx=0 txpd=0 buffers=0 queued=0 inflight=0 completed=0 credits=2',
      '[AUDIOPCM] REARM_RETIRED session=1 parent=1 core_generation=2 irq=0',
      '[AUDIOCTRL] RECOVERY_BEGIN generation=2 irq=0',
      '[AUDIOPCM] RESUME session=2 parent=2 core_generation=2 irq=0',
      '[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 generation=2 irq=0',
      '[AUDIOCTRL] RECOVERY_PCM generation=2 elapsed_ms=5366 irq=0',
      '[AUDIOPCM] SESSION id=2 parent=2 pattern_base=2']
    count=period_us*16//1000
    if period_us==20000:lines[0]=f'[AUDIOPCM] BOOT test node={node} bytes=640 period_us=20000 buffer_us=60000'
    for frame in range(4):
        base=0x8002 if node==1 else 0x1001
        pcm=struct.pack(f'<{count}H',*((base+frame*count+i)&65535 for i in range(count)))
        lines.append(f'[AUDIOPCM] SAMPLE seq={frame} frame={frame} bytes={count*2} crc={zlib.crc32(pcm):08x} quality=0 capture_us={1000+frame} generation=2 irq=0')
    lines+=[f'[AUDIOPCM] END node={node} fault=0 received=195 consumed=182 bad=0 duplicate=0 zero=1 tx_error=200 submitted=200 irq=0',
            '[AUDIOPCM] STATS tx_used=0 rx_used=0 credits=2',
            '[AUDIOCTRL] END scope=control-only']
    return ('\n'.join(lines)+'\n').encode()


def media_loss_trace(node=1):
    raw=trace(node).replace(b'core_generation=2 irq=0\n[AUDIOCTRL] RECOVERY_BEGIN',
        b'core_generation=2 received=20 irq=0\n[AUDIOCTRL] RECOVERY_BEGIN')
    injection=(b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 generation=1 irq=0\n'
        b'[AUDIOPCM] MEDIA_LOSS_ARM parent=1 generation=1 accepted=20 start_us=200000 end_us=1700000 irq=0\n'
        b'[AUDIOPCM] EVENT type=3 op=3 result=-8 state=7 generation=1 irq=0\n'
        b'[AUDIOPCM] MEDIA_LOSS_FAULT parent=1 generation=1 reason=-8 dropped=99 first_us=210000 last_us=1190000 max_gap_us=10000 fault_us=1201000 irq=0\n')
    return raw.replace(b'[AUDIOPCM] FAULT_POOLS',injection+b'[AUDIOPCM] FAULT_POOLS')


class MediaLoss(unittest.TestCase):
    def test_directed_drop_recovery_remains_bounded_evidence(self):
        for node in (1,2):
            r=observe_media_loss(media_loss_trace(node),node)
            self.assertTrue(r['pass'],r)
            self.assertFalse(r['recovery']['local_fault_to_rx_within_5s'])
            self.assertFalse(r['full_acceptance'])

    def test_missing_stale_or_non_timeout_fault_cannot_pass(self):
        raw=media_loss_trace()
        changes=((b'accepted=20',b'accepted=19'),(b'reason=-8',b'reason=-3'),
            (b'dropped=99',b'dropped=2'),(b'max_gap_us=10000',b'max_gap_us=500001'),
            (b'last_us=1190000',b'last_us=1201001'),(b'fault_us=1201000',b'fault_us=300000'),
            (b'end_us=1700000',b'end_us=2700000'),(b'received=20 irq',b'received=0 irq'),
            (b'generation=1 reason',b'generation=2 reason'),(b'parent=1 generation',b'parent=2 generation'),
            (b'type=3 op=3 result=-8',b'type=3 op=3 result=-3'),
            (b'txpd=0',b'txpd=1'),(b'bytes=320',b'bytes=319'),(b'irq=0',b'irq=1'))
        for a,b in changes:
            self.assertFalse(observe_media_loss(raw.replace(a,b),1)['pass'],(a,b))
        for data in (b'',trace(),raw+raw,raw+b'[AUDIOPCM] BOOT restart=1\n'):
            self.assertFalse(observe_media_loss(data,1)['pass'])
        self.assertFalse(observe_media_loss(raw,2)['pass'])


class Recovery(unittest.TestCase):
    def test_explicit20ms_uses_actual_frame_size_identity_and_single_boot(self):
        for node in (1,2):
            raw=trace(node,20000).replace(b'[AUDIOPCM] FAULT_POOLS',
                b'[AUDIOCTRL] BOOT control-node\n[AUDIOPCM] FAULT_POOLS')
            result=observe(raw,node,20000)
            self.assertTrue(result['formal_rx_resumed'],result)
            self.assertFalse(result['full_acceptance'])
            self.assertFalse(observe(raw,node)['formal_rx_resumed'])
            self.assertFalse(observe(trace(node),node,20000)['formal_rx_resumed'])
            for a,b in ((b'bytes=640',b'bytes=320'),(b'period_us=20000',b'period_us=10000'),
                (b'buffer_us=60000',b'buffer_us=80000'),(b'crc=',b'crc=0'),
                (b'pattern_base=2',b'pattern_base=1'),(b'credits=2',b'credits=1'),
                (b'core_generation=2',b'core_generation=1'),(b'irq=0',b'irq=1')):
                self.assertFalse(observe(raw.replace(a,b),node,20000)['formal_rx_resumed'],(a,b))
            self.assertFalse(observe(raw+raw,node,20000)['formal_rx_resumed'])
            self.assertFalse(observe(raw,3-node,20000)['formal_rx_resumed'])

    def test20ms_cli_requires_manifest_and_reset_boundary(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from pcm_recovery_evidence import main
        b={'pcm_period_us':20000,'pcm_sdu_bytes':640,'pcm_20ms_experiment':True,
           'pcm_session_audit':True,'pcm_recovery_experiment':True}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=b'[AUDIOPCM] BOOT old capture\n'
            (root/'305.uart.bin').write_bytes(old+trace(2,20000))
            campaign={'expected_boards':{'301':dict(b,node=1),'305':dict(b,node=2)},
                'fault_injection':{'serial':'301','executed':True,'exit':0},'reset_offsets':{'305':len(old)}}
            for i,offset in enumerate((len(old),0,None,True,-1)):
                campaign['reset_offsets']['305']=offset
                (root/'campaign.json').write_text(json.dumps(campaign))
                output=root/f'result{i}.json'
                with patch('sys.argv',['recovery',str(root),'--output',str(output)]), \
                    contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    if i<2:self.assertEqual(main(),i)
                    else:
                        with self.assertRaises(SystemExit):main()
                        self.assertFalse(output.exists())

    def test_fast_retirement_requires_a_new_actual_quiet_snapshot(self):
        # The earlier hardware trace's nonzero timed observation still fails.
        raw=trace().replace(b'txpd=0',b'txpd=2')
        self.assertFalse(observe(raw,1)['formal_rx_resumed'])
        final=b'[AUDIOPCM] REARM_POOLS parent=1 tx_used=0 rx_used=0 credits=2 native_rx=0 txpd=0 buffers=0 queued=0 inflight=0 completed=0 irq=0\n'
        patched=raw.replace(b'[AUDIOPCM] REARM_RETIRED',final+b'[AUDIOPCM] REARM_RETIRED')
        self.assertTrue(observe(patched,1)['formal_rx_resumed'])
        for bad in (final.replace(b'parent=1',b'parent=2'),final.replace(b'txpd=0',b'txpd=1'),
                    final.replace(b'irq=0',b'irq=1'),final+final):
            self.assertFalse(observe(raw.replace(b'[AUDIOPCM] REARM_RETIRED',bad+b'[AUDIOPCM] REARM_RETIRED'),1)['formal_rx_resumed'])
        self.assertFalse(observe(raw+final,1)['formal_rx_resumed'])

    def test_callback_is_not_full_acceptance(self):
        result=observe(trace(),1)
        self.assertTrue(result['formal_rx_resumed'],result)
        self.assertFalse(result['zero_fill_free'])
        self.assertFalse(result['local_fault_to_rx_within_5s'])
        self.assertFalse(result['full_acceptance'])
        self.assertIn('unverified',result['peer_ready_to_rx_5s'])

    def test_missing_stale_corrupt_or_unretired_cannot_pass(self):
        raw=trace()
        for bad in (b'',b'[AUDIOCTRL] RECOVERY_PCM generation=2 elapsed_ms=1 irq=0\n',
                    raw.replace(b'parent=2',b'parent=1'),
                    raw.replace(b'bytes=320',b'bytes=319'),raw.replace(b'pattern_base=2',b'pattern_base=1'),
                    raw.replace(b'bad=0',b'bad=1'),raw.replace(b'txpd=0',b'txpd=1'),
                    raw.replace(b'credits=2',b'credits=0'),raw.replace(b'irq=0',b'irq=1')):
            self.assertFalse(observe(bad,1)['formal_rx_resumed'],bad)
        self.assertFalse(observe(raw+raw.split(b'\n',1)[1],1)['formal_rx_resumed'])
        self.assertFalse(observe(raw,2)['formal_rx_resumed'])
        self.assertFalse(observe(raw+b'[AUDIOPCM] BOOT restart=1\n',1)['formal_rx_resumed'])


def partial_trace(step=0):
    mask=(0,1,3,7,15,31,63)[step]
    lines=['[AUDIOPCM] BOOT restart=0',
      '[AUDIOCTRL] CONNECTION id=0 state=1 irq=0',
      f'[AUDIOCTRL] PARTIAL_FAIL_PROBE node=1 step={step} generation=1 acquired={mask} tid=15 irq=0',
      f'[AUDIOCTRL] FAIL where=partial_acquisition_probe code={step} stage=4',
      '[AUDIOCTRL] CONNECTION id=0 state=2 irq=0',
      '[AUDIOCTRL] CONNECTION_RETIRED submitted=2 completed=2 rejected=0 pending=0 faults=0 irq=0',
      f'[AUDIOCTRL] PARTIAL_CONTROL_RETIRED generation=1 conn=0 acquired={mask} pcm_attached=0 irq=0',
      '[AUDIOCTRL] RECOVERY_RETIRED generation=1 result=0 attempt=0 due_ms=1250 irq=0',
      '[AUDIOCTRL] RECOVERY_BEGIN generation=2 attempt=1 elapsed_ms=250 irq=0',
      '[AUDIOCTRL] CONNECTION id=0 state=1 irq=0',
      '[AUDIOPCM] ATTACH session=1 parent=2 core_generation=1 irq=0',
      '[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 generation=1 irq=0',
      '[AUDIOCTRL] RECOVERY_PCM generation=2 elapsed_ms=3500 irq=0',
      '[AUDIOPCM] SESSION id=1 parent=2 pattern_base=1']
    for frame in range(4):
        pcm=struct.pack('<160H',*((0x8002+frame*160+i)&65535 for i in range(160)))
        lines.append(f'[AUDIOPCM] SAMPLE seq={frame} frame={frame} bytes=320 crc={zlib.crc32(pcm):08x} quality=0 capture_us={1000+frame} generation=1 irq=0')
    lines+=['[AUDIOPCM] END node=1 fault=0 received=295 consumed=282 bad=0 duplicate=0 zero=0 tx_error=300 submitted=300 irq=0',
            '[AUDIOPCM] STATS tx_used=0 rx_used=0 credits=2']
    return ('\n'.join(lines)+'\n').encode()


class PartialRecovery(unittest.TestCase):
    def test_all_acquisition_prefixes_are_only_bounded_observations(self):
        for step in range(7):
            result=observe_partial(partial_trace(step),1,step)
            self.assertTrue(result['formal_pcm_after_partial_retirement'],result)
            self.assertTrue(result['zero_fill_free'])
            self.assertFalse(result['full_acceptance'])

    def test_missing_corrupt_or_out_of_order_cannot_pass(self):
        raw=partial_trace()
        changes=[(b'step=0',b'step=6'),(b'acquired=0',b'acquired=63'),
            (b'parent=2',b'parent=1'),(b'ATTACH ',b'MISSING_ATTACH '),(b'core_generation=1',b'core_generation=2'),(b'conn=0',b'conn=1'),(b'pending=0',b'pending=1'),
            (b'completed=2',b'completed=1'),(b'pcm_attached=0',b'pcm_attached=1'),
            (b'attempt=1',b'attempt=2'),(b'result=0',b'result=-3'),(b'credits=2',b'credits=0'),
            (b'bytes=320',b'bytes=319'),(b'pattern_base=1',b'pattern_base=2'),(b'bad=0',b'bad=1'),
            (b'irq=0',b'irq=1'),(b'tid=15',b'tid=0')]
        for a,b in changes:
            self.assertFalse(observe_partial(raw.replace(a,b),1,0)['formal_pcm_after_partial_retirement'],(a,b))
        self.assertFalse(observe_partial(raw,2,0)['formal_pcm_after_partial_retirement'])
        for bad in (b'',raw+raw,raw+b'[AUDIOCTRL] FAIL where=other code=1 stage=99\n',
                    raw+b'[AUDIOPCM] BOOT restart=0\n',
                    raw.replace(b'[AUDIOCTRL] RECOVERY_BEGIN',b'[AUDIOCTRL] MISSING_BEGIN')):
            self.assertFalse(observe_partial(bad,1,0)['formal_pcm_after_partial_retirement'])
        # A healthy second connection alone, or PCM produced before retirement,
        # is insufficient even when a later summary claims fresh delivery.
        early=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 generation=1 irq=0\n'
        self.assertFalse(observe_partial(raw.replace(b'[AUDIOCTRL] PARTIAL_FAIL_PROBE',early+b'[AUDIOCTRL] PARTIAL_FAIL_PROBE'),1,0)['formal_pcm_after_partial_retirement'])


class ControlTiming(unittest.TestCase):
    def test_local_only_zero_timestamp_and_optional_points(self):
        raw=(b'[AUDIOPCM] END node=1 irq=0\n'
             b'[AUDIOCTRL] TIMING_SCOPE records=2 dropped=0 invalid=0 scope=local-observation-not-peer-ready irq=0\n'
             b'[AUDIOCTRL] TIMING generation=1 point=0 capture_us=0 irq=0\n'
             b'[AUDIOCTRL] TIMING generation=1 point=1 capture_us=100 irq=0\n'
             b'[AUDIOCTRL] TIMING generation=2 point=2 capture_us=200 irq=0\n')
        r=observe_control_timing(raw);self.assertTrue(r['pass'],r)
        self.assertEqual(r['generations']['1']['interval_us']['enable_call'],100)
        self.assertFalse(r['full_acceptance'])
        for a,b in [(b'capture_us=100',b'capture_us=300'),(b'point=1',b'point=0'),
                    (b'point=2',b'point=14'),(b'dropped=0',b'dropped=1'),
                    (b'invalid=0',b'invalid=1'),(b'records=2',b'records=1'),
                    (b'irq=0',b'irq=1'),(b'[AUDIOPCM] END',b'[AUDIOPCM] MISSING')]:
            self.assertFalse(observe_control_timing(raw.replace(a,b))['pass'],(a,b))
        self.assertFalse(observe_control_timing(raw+raw)['pass'])
        self.assertFalse(observe_control_timing(b'')['pass'])
