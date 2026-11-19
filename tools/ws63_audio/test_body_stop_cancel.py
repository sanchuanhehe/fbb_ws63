"""New retained periodic BODY CANCEL entry; legacy DRAIN remains distinct."""
import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from body_restart_evidence import stop_policy
from test_relay_source import selected_relay
from test_stop_tail_evidence import two_tails

class BodyCancel(unittest.TestCase):
    def test_typed_retained_original_owner_and_matching_pair(self):
        def b(node):return dict(selected_relay(node),pcm_ready_project_version=1,pcm_stop_cancel_version=2)
        a,z=b(1),b(2)
        self.assertEqual(periodic_body_profile(a)['stop_cancel_version'],2)
        periodic_body_capture_profile({'23121301':a,'23121305':z})
        for key,value in (('pcm_stop_cancel_version',True),('pcm_stop_cancel_version',1),
                ('pcm_relay_source_version',0),('pcm_body_restart_version',0),
                ('pcm_ready_project_version',0),('pcm_host_continuation_version',1),('pcm_stop_slow_version',1)):
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{key:value}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(z,pcm_stop_cancel_version=0)})

    def test_explicit_local_cancel_and_peer_drain_are_not_inferred(self):
        data,windows=two_tails()
        from stop_tail_evidence import cycle_tails
        normal=cycle_tails(data,windows)
        self.assertTrue(stop_policy(data,1,normal,0)['observation_pass'])
        cancelled=data.replace(b'policy=0 ',b'policy=1 ').replace(b'consumed=2 ',b'consumed=0 ').replace(b'cancel_after=0 ',b'cancel_after=2 ').replace(b'result=0 ',b'result=-9 ')
        tail=cycle_tails(cancelled,windows)
        marker=b'[AUDIOPCM] STOP_CANCEL_SCOPE version=2 node=1 local_policy=1 peer_policy=0 streams=2 scope=local-initiator-only irq=0\r\n'
        self.assertTrue(stop_policy(marker+cancelled,1,tail,2)['observation_pass'])
        self.assertFalse(stop_policy(cancelled,1,tail,2)['observation_pass'])
        self.assertFalse(stop_policy(marker+cancelled,1,tail,0)['observation_pass'])
        self.assertFalse(stop_policy(cancelled,1,tail,0)['observation_pass'])
        self.assertFalse(stop_policy(marker+data,1,normal,2)['observation_pass'])
        peer=marker.replace(b'node=1 local_policy=1',b'node=2 local_policy=0')
        self.assertTrue(stop_policy(peer+data,2,normal,2)['observation_pass'])
        self.assertFalse(stop_policy(peer+cancelled,2,tail,2)['observation_pass'])
        for mode in (True,1,'2'):
            with self.assertRaises(ValueError):stop_policy(data,1,normal,mode)

    def test_build_admission_reaches_only_the_existing_cancel_flag(self):
        import build_audio
        flags=json.loads((Path(__file__).parent/'configs/pcm-body-tx-prepare.json').read_text())['arguments']+['--pcm-stop-cancel']
        class Reached(Exception):pass
        for node in (1,2):
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node',str(node)]+flags):
                with self.assertRaises(Reached):build_audio.main()
        for mixed in (flags+['--pcm-host-continuation'],flags+['--pcm-controller-clock-capture','--pcm-controller-clock-use'],[x for x in flags if x!='--pcm-restart'],[x for x in flags if x!='--pcm-relay-source']):
            with patch.object(sys,'argv',['build','candidate','--control-node','1']+mixed),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2)
