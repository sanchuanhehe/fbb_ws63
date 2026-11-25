"""Actual existing DRAIN with explicit retained MEDIA scope;no hardware claim."""
import contextlib,copy,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from application_radio_role import normal_stop_policy,policy as role_policy,observation as role_observation
from body_restart_evidence import normal_stop_observation,stop_policy
from stop_tail_evidence import cycle_tails
from test_stop_tail_evidence import two_tails
from test_body_media_update import selected as cancel_build
from test_application_radio_role import log as role_log
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
ROOT=Path(__file__).resolve().parents[2]

def selected(node=1):return dict(cancel_build(node),pcm_stop_cancel_version=0,pcm_normal_stop_version=1)
def marker(node=1):return f'[AUDIOPCM] NORMAL_STOP_SCOPE version=1 node={node} local_policy=0 peer_policy=0 streams=2 scope=existing-bounded-drain-retained-channel irq=0\r\n'.encode()

class NormalStop(unittest.TestCase):
    def test_explicit_owned_scope_not_a_blanket_media_relaxation(self):
        for n in (1,2):
            b=selected(n);self.assertEqual(normal_stop_policy(b),1);self.assertEqual(role_policy(b),(1,1))
            self.assertEqual(periodic_body_profile(b)['normal_stop_version'],1)
            self.assertTrue(role_observation(role_log(n,1),b,n,1^(n==2))['observation_pass'])
        self.assertEqual(normal_stop_policy(cancel_build(1)),0)
        for k,v in [('pcm_normal_stop_version',True),('pcm_normal_stop_version',2),('pcm_normal_stop_version','1'),('pcm_normal_stop_version',None),('pcm_stop_cancel_version',2),('pcm_application_radio_role_version',0),('pcm_client_radio_role',0),('pcm_body_media_update_version',0),('pcm_body_restart_version',0),('pcm_relay_source_version',0),('pcm_ready_project_version',0),('pcm_secure_experiment',False),('pcm_host_continuation_version',1),('pcm_controller_clock_provider_version',1),('pcm_stop_slow_version',1)]:
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(selected(),**{k:v}))
        # Missing explicit normal scope keeps the prior strict rejection.
        with self.assertRaises(ValueError):periodic_body_profile(dict(selected(),pcm_normal_stop_version=0))
    def test_pair_selection_and_missing_marker(self):
        periodic_body_capture_profile({'23121301':selected(1),'23121305':selected(2)})
        for b in (cancel_build(2),dict(selected(2),pcm_normal_stop_version=0)):
            with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':selected(1),'23121305':b})
        data,w=two_tails();tail=cycle_tails(data,w)
        self.assertTrue(stop_policy(data,1,tail,0)['observation_pass'])
        self.assertTrue(normal_stop_observation(marker()+data,selected(),1,tail)['observation_pass'])
        for raw in (data,marker()+marker()+data,marker(2)+data,marker().replace(b'irq=0',b'irq=1')+data,marker().replace(b'local_policy=0',b'local_policy=1')+data,marker().replace(b'streams=2',b'streams=1')+data,marker()+data+b'[AUDIOPCM] STOP_CANCEL_SCOPE fake\n'):
            self.assertFalse(normal_stop_observation(raw,selected(),1,tail)['observation_pass'])
        wrong=copy.deepcopy(tail);wrong['cycles'][0]['record']['policy']=1
        self.assertFalse(normal_stop_observation(marker()+data,selected(),1,wrong)['observation_pass'])
        self.assertFalse(normal_stop_observation(marker()+data,cancel_build(1),1,tail)['observation_pass'])
        # Selecting DRAIN alone never asserts deadline/contents/retirement PASS.
        q=normal_stop_observation(marker()+data,selected(),1,tail);self.assertFalse(q['full_acceptance'])
    def test_cadence_g_client_requires_matching_roles_and_runtime_marker(self):
        g={sn:dict(selected(node),pcm_client_radio_role=0,pcm_source_timer_version=3)
           for node,sn in enumerate(('23121301','23121305'),1)}
        periodic_body_capture_profile(g)
        for node,b in enumerate(g.values(),1):
            self.assertEqual(role_policy(b),(1,0))
            self.assertTrue(role_observation(role_log(node,0),b,node,node-1)['observation_pass'])
            self.assertFalse(role_observation(role_log(node,1),b,node,node-1)['observation_pass'])
            for timer in (0,1,2,True,'3'):
                with self.assertRaises(ValueError):periodic_body_profile(dict(b,pcm_source_timer_version=timer))
        mixed={**g,'23121305':dict(g['23121305'],pcm_client_radio_role=1)}
        with self.assertRaises(ValueError):periodic_body_capture_profile(mixed)
    def test_build_selection_fails_before_artifact_creation(self):
        import build_audio
        flags=json.loads((ROOT/'tools/ws63_audio/configs/pcm-body-media-update.json').read_text())['arguments']
        flags=[x for x in flags if x!='--pcm-stop-cancel']+['--pcm-normal-stop']
        class Reached(Exception):pass
        for node in (1,2):
            with tempfile.TemporaryDirectory() as d,patch.object(build_audio,'ROOT',Path(d)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','normal','--control-node',str(node),*flags]):
                with self.assertRaises(Reached):build_audio.main()
        for bad in (flags+['--pcm-stop-cancel'],[x for x in flags if x!='--pcm-body-media-update'],[x for x in flags if x!='--pcm-restart'],flags+['--pcm-stop-sink-node','1'],flags+['--pcm-fail-node','1'],flags+['--pcm-host-continuation']):
            with tempfile.TemporaryDirectory() as d,patch.object(build_audio,'ROOT',Path(d)),patch.object(sys,'argv',['build','rejected','--control-node','1',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
                self.assertFalse((Path(d)/'artifacts').exists())

if __name__=='__main__':unittest.main()
