"""RX-only continuation vectors and admission. No device actions."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from rx_clock_evidence import observation
from test_rx_clock_evidence import fixture
from test_periodic_body_psk4m import build


def continued():
    raw=fixture(0).decode().replace('version=1','version=2').replace('attempts=2 succeeded=2','attempts=3 succeeded=3').replace('continuation=0','continuation=1')
    raw+='[AUDIOPCM] RX_CLOCK_BUDGET version=1 parent=7 calls=3 continued=3 completed=3 usable=3 samples=2 capacity=2 omitted=1 acquisition_us=1000 initial_polls=256 hard_polls=4096 irq=0\n[AUDIOPCM] RX_CLOCK_STOP version=1 parent=7 stop=1 count=3 irq=0\n'
    for slot in range(2):
        raw+=f'[AUDIOPCM] RX_CLOCK_RESCUE version=2 slot={slot} parent=7 stream=2 rx_epoch=2 native_epoch=1 sdu={5+slot} counter={5+slot} group={5+slot} base={5+slot} event={5+slot} sed_group={5+slot} host_us=1000 enqueue_before_us=850 enqueue_after_us=860 dequeued_us=900 target=110 fine=0 stage=2 task_result=0 result=0 sample_valid=1 irq=0\n'
        raw+=f'[AUDIOPCM] RX_CLOCK_NATIVE version=2 slot={slot} parent=7 kind=1 phase=5 valid=1 time_valid=1 span_over=0 result=0 before_us=1001 after_us=1050 reference=8 latch_valid=1 initial=100 last=101 polls=300 requested=1 irq=0\n'
        raw+=f'[AUDIOPCM] RX_CLOCK_SAMPLE version=2 slot={slot} parent=7 kind=1 before_us=1001 after_us=1050 tick=101 remote=101 fine=0 ref_generation=7 ref_sequence=8 ref_local=100 ref_remote=100 ref_fine=0 ref_event=1 ref_observed_us=990 ref_interval=80 ref_role=0 irq=0\n'
        raw+=f'[AUDIOPCM] RX_CLOCK_CONTINUATION version=2 kind=1 slot={slot} parent=7 stream=2 counter={5+slot} valid=1 stop=1 checked_us=1045 busy256=2147483748 checks=44 ready=100 post_reads=1 irq=0\n'
    return raw.encode()


def readout_busy():
    raw=fixture().decode().replace('version=1','version=2').replace('continuation=0','continuation=1').replace('initial=2147483648 last=2147483648 polls=0 requested=0','initial=100 last=2147483749 polls=300 requested=1')
    raw+='[AUDIOPCM] RX_CLOCK_BUDGET version=1 parent=7 calls=3 continued=1 completed=1 usable=0 samples=0 capacity=2 omitted=0 acquisition_us=1000 initial_polls=256 hard_polls=4096 irq=0\n[AUDIOPCM] RX_CLOCK_STOP version=1 parent=7 stop=5 count=1 irq=0\n[AUDIOPCM] RX_CLOCK_CONTINUATION version=2 kind=0 slot=0 parent=7 stream=2 counter=5 valid=1 stop=5 checked_us=1005 busy256=2147483748 checks=44 ready=100 post_reads=1 irq=0\n'
    return raw.encode()


class RxBudget(unittest.TestCase):
    def test_usable_clock_is_separate_and_prefix_omitted(self):
        r=observation(continued(),7,version=2)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['budget']['record']['usable'],3)
        self.assertFalse(r['budget']['all_rescue_details_complete'])
        self.assertEqual(len(r['budget']['rescues']),2)
        self.assertFalse(r['full_acceptance'])
        self.assertFalse(observation(continued(),7)['observation_pass'])
        r=observation(readout_busy(),7,version=2)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['budget']['record']['usable'],0)
        self.assertEqual(r['scope_record']['task_failed'],1)

    def test_corrupt_owner_bounds_final_read_and_budget_are_rejected(self):
        raw=continued()
        for a,b in [(b'counter=5 valid=1',b'counter=6 valid=1'),(b'checks=44',b'checks=43'),(b'post_reads=1',b'post_reads=0'),
                (b'ready=100',b'ready=2147483748'),(b'acquisition_us=1000',b'acquisition_us=2000'),
                (b'hard_polls=4096',b'hard_polls=8192'),(b'checked_us=1045',b'checked_us=2001'),
                (b'count=3',b'count=2'),(b'usable=3',b'usable=4'),(b'ref_sequence=8',b'ref_sequence=0'),
                (b'tick=101',b'tick=102'),(b'last=101',b'last=102'),(b'reference=8',b'reference=9'),(b'RX_CLOCK_SAMPLE ',b'MISSING '),(b'stop=1 checked',b'stop=0 checked')]:
            with self.subTest(field=a):self.assertFalse(observation(raw.replace(a,b),7,version=2)['observation_pass'])
        for v in (True,0,4):
            with self.assertRaises(ValueError):observation(raw,7,version=v)
        self.assertFalse(observation(fixture(),7,version=2)['observation_pass'])
        self.assertFalse(observation(readout_busy().replace(b'result=-4',b'result=0'),7,version=2)['observation_pass'])

    def test_explicit_paired_rx_only_profile_and_builder(self):
        a=dict(build(1),pcm_rx_clock_trace_version=2,pcm_rx_clock_budget_version=1)
        b=dict(build(2),pcm_rx_clock_trace_version=2,pcm_rx_clock_budget_version=1)
        self.assertEqual(periodic_body_profile(a)['rx_clock_budget_version'],1)
        periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
        for key,value in [('pcm_rx_clock_budget_version',True),('pcm_rx_clock_budget_version',0),('pcm_rx_clock_trace_version',1),('pcm_rx_clock_trace_version',True),('pcm_controller_clock_provider_version',1)]:
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{key:value}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(build(2),node=2)})
        import build_audio
        flags=json.loads((Path(__file__).parent/'configs/pcm-rx-clock-trace.json').read_text())['arguments']
        class Reached(Exception):pass
        for node in (1,2):
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node',str(node),*flags,'--pcm-rx-clock-budget']):
                with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-rx-clock-budget'],flags+['--pcm-rx-clock-budget','--pcm-clock-deadline']):
            with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()


if __name__=='__main__':unittest.main()
