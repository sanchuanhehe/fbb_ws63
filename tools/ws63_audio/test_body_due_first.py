import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from body_due_first_evidence import observation
from test_relay_source import selected_relay
from pcm_profile import periodic_body_profile,periodic_body_capture_profile

def sample():
    return b'''[AUDIOPCM] BODY_DUE_FIRST_POLICY version=1 entry_only=1 native_budget=1 max_passes=2 scope=held-before-ingress-same-guards irq=0
[AUDIOPCM] BODY_TASK_SERVICE version=1 parent=7 generation=2 epoch=9 entry=100 post_tx=40 gated=10 deferred=20 dispatch_runs=4 errors=0 reentry=0 running=0 saturated=0 scope=owner-lifetime-calls-not-SDU-counts irq=0
[AUDIOPCM] BODY_DUE_FIRST_SCOPE version=1 parent=7 generation=2 epoch=9 queries=80 due=4 completed=4 scope=owned-entry-passes-not-SDU-results irq=0
'''

class HeldFirst(unittest.TestCase):
    def test_default_off_and_cold_ledger_is_not_SDU_success(self):
        self.assertTrue(observation(b'',0,7)['observation_pass'])
        self.assertFalse(observation(sample(),0,7)['observation_pass'])
        q=observation(sample(),1,7);self.assertTrue(q['observation_pass'],q);self.assertFalse(q['full_acceptance'])
        for a,b in ((b'max_passes=2',b'max_passes=3'),(b'queries=80',b'queries=101'),
            (b'due=4 completed=4',b'due=4 completed=5'),(b'due=4 completed=4',b'due=0 completed=0'),
            (b'epoch=9 queries',b'epoch=10 queries'),(b'saturated=0',b'saturated=1'),(b'irq=0',b'irq=1')):
            self.assertFalse(observation(sample().replace(a,b),1,7)['observation_pass'])
        self.assertFalse(observation(sample()+sample(),1,7)['observation_pass'])
    def test_exact_owner_selection_and_pairing(self):
        a=dict(selected_relay(1),pcm_ready_project_version=1,pcm_body_due_first_version=1)
        b=dict(selected_relay(2),pcm_ready_project_version=1,pcm_body_due_first_version=1)
        periodic_body_profile(a);periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_body_due_first_version',True),('pcm_body_due_first_version',2),
            ('pcm_relay_source_version',0),('pcm_ready_project_version',0),
            ('pcm_host_continuation_version',1),('pcm_controller_clock_provider_version',1),('pcm_body_control_service_version',1)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_body_due_first_version=0)})
    def test_build_admission_before_device_or_output(self):
        import build_audio
        root=Path(__file__).resolve().parents[2]
        flags=['--control-node','1',*json.loads((root/'tools/ws63_audio/configs/pcm-body-client-t.json').read_text())['arguments'],'--pcm-body-due-first']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),patch.object(
            build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate',*flags]):
            with self.assertRaises(Reached):build_audio.main()
        for bad in ([x for x in flags if x!='--pcm-restart'],flags+['--pcm-host-continuation']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),patch.object(sys,'argv',['build','rejected',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
                self.assertFalse((Path(tmp)/'artifacts').exists())
    def test_explicit_candidate_local_CFG_keeps_same_guarded_dispatch(self):
        from body_due_first_evidence import linked
        import copy
        h=[(16,'jal','ra,400 <audio_periodic_next_delivery>'),(20,'beqz','a0,20 <native>'),
            (24,'jal','ra,100 <body_dispatch_owned>'),(28,'j','20 <native>'),
            (32,'jal','ra,500 <ws63_service_channel_poll_rx_entry>'),(36,'jal','ra,100 <body_dispatch_owned>'),(40,'ret','')]
        d=[(256,'jal','ra,600 <ws63_service_channel_poll_due>'),(260,'bnez','a0,114 <done>'),
            (264,'jal','ra,700 <audio_backend_poll_rx>'),(268,'jal','ra,800 <receive_admission>'),(272,'ret',''),(276,'ret','')]
        def check(main,dispatch):
            selected={n:dict(instructions=v) for n,v in (('ws63_service_channel_body_task_service',main),('body_dispatch_owned',dispatch))}
            with patch('kernel_context_evidence.image_layout',return_value={}),patch('kernel_context_evidence.selected_functions',return_value=selected):
                return linked('SYNTHETIC CFG only',Path('/not-a-firmware'))
        self.assertTrue(all(check(h,d)['checks'].values()))
        for main,dispatch in ((h[1:],d),(h,d[:3]+d[4:]),(h+[(44,'jal','ra,700 <audio_backend_poll_rx>')],d),
            (h,[(252,'j','108 <bypass>')]+d)):
            with self.assertRaises(ValueError):check(main,dispatch)

if __name__=='__main__':unittest.main()
