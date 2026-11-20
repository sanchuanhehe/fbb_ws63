"""Bounded RX-only diagnostics and typed admission; synthetic logs, no devices."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from rx_clock_evidence import observation
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from test_periodic_body_psk4m import build


def fixture(failed=1):
    total=failed+2;used=min(4,failed)
    raw=f'[AUDIOPCM] RX_CLOCK_SCOPE version=1 parent=7 attempts={total} succeeded=2 task_failed={failed} project_failed=0 samples={used} capacity=4 overflow={failed-used} saturated=0 initial_polls=256 continuation=0 lifetime=parent irq=0\n'
    if failed:raw+=f'[AUDIOPCM] RX_CLOCK_CAUSE version=1 parent=7 stage=1 class=0 count={failed} irq=0\n[AUDIOPCM] RX_CLOCK_PHASE version=1 parent=7 phase=2 count={failed} irq=0\n'
    for slot in range(used):
        raw+=f'[AUDIOPCM] RX_CLOCK_FAILURE version=1 slot={slot} parent=7 stream=2 rx_epoch=2 native_epoch=1 sdu={5+slot} counter={5+slot} group={5+slot} base={5+slot} event={5+slot} sed_group={5+slot} host_us=1000 enqueue_before_us=850 enqueue_after_us=860 dequeued_us=900 target=500 fine=4 stage=1 task_result=-4 result=-4 sample_valid=0 irq=0\n'
        raw+=f'[AUDIOPCM] RX_CLOCK_NATIVE version=1 slot={slot} parent=7 phase=2 valid=1 time_valid=1 span_over=0 result=-4 before_us=1001 after_us=1010 reference=8 latch_valid=1 initial=2147483648 last=2147483648 polls=0 requested=0 irq=0\n'
    return raw.encode()


class RxClockEvidence(unittest.TestCase):
    def test_zero_prefix_and_overflow_are_distinct(self):
        for n in (0,1,4,7):
            r=observation(fixture(n),7)
            self.assertTrue(r['observation_pass'],r)
            self.assertEqual(r['all_failure_details_complete'],n<=4)
            self.assertFalse(r['full_acceptance'])
            if n:self.assertEqual(r['prefix'][0]['reason'],'latch_initial_busy')
        r=observation(fixture().replace(b'initial=2147483648',b'initial=0').replace(b'polls=0 requested=0',b'polls=256 requested=1'),7)
        self.assertTrue(r['observation_pass']);self.assertEqual(r['prefix'][0]['reason'],'latch_256_poll_pending')

    def test_invalid_missing_stale_duplicate_or_policy_changes_fail(self):
        raw=fixture()
        for a,b in [(b'attempts=3',b'attempts=4'),(b'parent=7',b'parent=8'),(b'irq=0',b'irq=1'),
                (b'initial_polls=256',b'initial_polls=512'),(b'continuation=0',b'continuation=1'),
                (b'stage=1 class=0',b'stage=2 class=0'),(b'sample_valid=0',b'sample_valid=1'),
                (b'RX_CLOCK_NATIVE ',b'MISSING '),(b'polls=0',b'polls=257'),(b'saturated=0',b'saturated=1')]:
            with self.subTest(a=a):self.assertFalse(observation(raw.replace(a,b),7)['observation_pass'])
        self.assertFalse(observation(raw+raw,7)['observation_pass'])
        self.assertFalse(observation(raw.replace(b'after_us=1010',b'after_us=x'),7)['observation_pass'])

    def test_explicit_paired_profile_and_cli(self):
        a=dict(build(1),pcm_rx_clock_trace_version=1);b=dict(build(2),pcm_rx_clock_trace_version=1)
        self.assertEqual(periodic_body_profile(a)['rx_clock_trace_version'],1)
        self.assertNotIn('rx_clock_trace_version',periodic_body_profile(build(1)))
        periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
        for key,value in [('pcm_rx_clock_trace_version',True),('pcm_body_psk4m_version',0),('pcm_ready_project_version',0),('pcm_rx_admission_trace_version',0)]:
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{key:value}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(build(2),node=2)})
        import build_audio
        flags=json.loads((Path(__file__).parent/'configs/pcm-body-psk4m.json').read_text())['arguments']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node','1',*flags,'--pcm-rx-clock-trace']):
            with self.assertRaises(Reached):build_audio.main()
        with patch.object(sys,'argv',['build','bad','--pcm-rx-clock-trace']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):build_audio.main()


if __name__=='__main__':unittest.main()
