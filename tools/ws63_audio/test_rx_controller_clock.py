"""RX-only Controller source policy/negative evidence. Synthetic, no devices."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from rx_clock_evidence import observation
from test_controller_clock_evidence import selected,row
from controller_clock_evidence import audit_selected
from test_periodic_body_psk4m import build
from test_rx_clock_evidence import fixture


def candidate(node=1):
    return dict(build(node),pcm_rx_clock_trace_version=3,pcm_rx_controller_clock_version=1,pcm_rx_controller_capture_version=1)


def data(failures=1):
    raw=fixture(failures).replace(b'version=1',b'version=3').replace(b'initial_polls=256',b'initial_polls=0')
    raw=b'\n'.join(v for v in raw.splitlines() if b'RX_CLOCK_NATIVE' not in v and b'RX_CLOCK_PHASE' not in v)+b'\n'
    raw+=row('RX_PROVIDER_SCOPE',version=1,parent=7,calls=failures+2,usable=2,empty=failures,reference=0,age=0,pair=0,project=0,admission=0,
        max_age_us=100,max_span_us=4,age_limit_us=15000,span_limit_us=1000,Host_latch=0,fallback=0,bound_verified=0,irq=0)
    for n in range(min(4,failures)):
        raw+=row('RX_CLOCK_PROVIDER',version=1,slot=n,parent=7,stream=2,counter=n+5,result=-4,reason=1,valid=0,
            now_us=1000,before_us=0,after_us=0,sequence=0,reference=0,current_reference=8,local=0,seen=0,stored=0,invalid=0,irq=0)
    return raw


class RxControllerClock(unittest.TestCase):
    def test_failure_ledger_and_missing_full_detail(self):
        for n in (0,1,4,7):
            r=observation(data(n),7,version=3)
            self.assertTrue(r['observation_pass'],r)
            self.assertEqual(r['all_failure_details_complete'],n<=4)
            self.assertFalse(r['full_acceptance'])
            if n:self.assertEqual(r['prefix'][0]['reason'],'empty')

    def test_mixed_forged_missing_metadata_fails(self):
        raw=data()
        for a,b in [(b'fallback=0',b'fallback=1'),(b'Host_latch=0',b'Host_latch=1'),(b'calls=3',b'calls=4'),
            (b'reason=1',b'reason=7'),(b'valid=0',b'valid=1'),(b'RX_CLOCK_PROVIDER',b'MISSING'),
            (b'stream=2 counter=5 result',b'stream=3 counter=5 result'),(b'age_limit_us=15000',b'age_limit_us=20000')]:
            with self.subTest(a=a):self.assertFalse(observation(raw.replace(a,b),7,version=3)['observation_pass'])
        self.assertFalse(observation(raw+raw,7,version=3)['observation_pass'])
        self.assertFalse(observation(raw+b'[AUDIOPCM] RX_CLOCK_NATIVE version=3\n',7,version=3)['observation_pass'])
        self.assertFalse(observation(raw,7,version=1)['observation_pass'])

    def test_usable_copy_with_failed_projection_keeps_sample(self):
        raw=data().replace(b'task_failed=1 project_failed=0',b'task_failed=0 project_failed=1')
        raw=raw.replace(b'usable=2 empty=1',b'usable=3 empty=0').replace(b'stage=1 class=0',b'stage=2 class=5')
        raw=raw.replace(b'stage=1 task_result=-4 result=-4 sample_valid=0',b'stage=2 task_result=0 result=-7 sample_valid=1')
        raw=raw.replace(b'result=-4 reason=1 valid=0',b'result=0 reason=0 valid=1').replace(
            b'before_us=0 after_us=0 sequence=0 reference=0 current_reference=8 local=0 seen=0 stored=0',
            b'before_us=900 after_us=904 sequence=3 reference=8 current_reference=8 local=500 seen=3 stored=3')
        raw+=row('RX_CLOCK_SAMPLE',version=3,slot=0,parent=7,kind=0,before_us=900,after_us=904,tick=500,remote=500,fine=0,
            ref_generation=7,ref_sequence=8,ref_local=500,ref_remote=500,ref_fine=0,ref_event=5,ref_observed_us=800,ref_interval=80,ref_role=1,irq=0)
        self.assertTrue(observation(raw,7,version=3)['observation_pass'])
        for a,b in [(b'ref_generation=7',b'ref_generation=8'),(b'tick=500',b'tick=501'),(b'current_reference=8',b'current_reference=9'),
            (b'now_us=1000',b'now_us=20000'),(b'ref_observed_us=800',b'ref_observed_us=950')]:
            with self.subTest(a=a):self.assertFalse(observation(raw.replace(a,b),7,version=3)['observation_pass'])

    def test_paired_manifest_and_explicit_cli(self):
        self.assertEqual(periodic_body_profile(candidate())['rx_controller_clock_version'],1)
        periodic_body_capture_profile({'23121301':dict(candidate(1),node=1),'23121305':dict(candidate(2),node=2)})
        for k,v in [('pcm_rx_controller_clock_version',True),('pcm_rx_controller_capture_version',0),('pcm_rx_clock_trace_version',1),
            ('pcm_rx_clock_budget_version',1),('pcm_controller_clock_provider_version',1)]:
            with self.subTest(k=k),self.assertRaises(ValueError):periodic_body_profile(dict(candidate(),**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(candidate(1),node=1),'23121305':dict(build(2),node=2)})
        import build_audio
        flags=json.loads((Path(__file__).parent/'configs/pcm-rx-clock-trace.json').read_text())['arguments']
        class Reached(Exception):pass
        for node in (1,2):
            with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node',str(node),*flags,'--pcm-rx-controller-clock']):
                with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-rx-controller-clock'],flags+['--pcm-rx-controller-clock','--pcm-rx-clock-budget'],flags+['--pcm-rx-controller-clock','--pcm-controller-clock-use']):
            with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()

    def test_no_rx_host_fallback_edge_but_tx_and_origin_retained(self):
        s=selected();s['project_rx_owned']={'address':0x301000,'instructions':[(0x301000,'jal16','300300 <ws63_native_llcp_controller_clock>')]}
        s['ws63_service_timing_submit']['instructions']=[(0x300600,'jal16','300900 <ws63_native_llcp_task_clock>')]
        self.assertTrue(audit_selected(s,rx_only=True)['checks']['RX_no_direct_host_latch_or_fallback'])
        for op,arg in [('jal16','300100 <ws63_native_llcp_task_clock>'),('jal16','300100 <ws63_native_clock_continue>'),('jalr','a5')]:
            bad=copy.deepcopy(s);bad['project_rx_owned']['instructions'].append((0x301010,op,arg))
            with self.assertRaises(ValueError):audit_selected(bad,rx_only=True)
        bad=copy.deepcopy(s);bad['ws63_service_timing_submit']['instructions']=[]
        with self.assertRaises(ValueError):audit_selected(bad,rx_only=True)


if __name__=='__main__':unittest.main()
