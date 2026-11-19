"""Use actual SDK enum header; wire/Controller negotiation is hardware-only."""
import contextlib,io,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from application_radio_role import policy,observation
from test_body_restart_evidence import restart_build
from test_relay_source import selected_relay
from pcm_profile import periodic_body_capture_profile

ROOT=Path(__file__).resolve().parents[2]
def build(node=1,role=1):
    return dict(selected_relay(node),pcm_ready_project_version=1,
        pcm_stop_cancel_version=2,pcm_application_radio_role_version=1,pcm_client_radio_role=role)
def log(node=1,role=1):
    actual=role^(node==2)
    return (f'[AUDIOCTRL] LLCP_BOUND acb=0 role={actual} generation=1 host_tid=9\n'
        f'[AUDIOCTRL] APPLICATION_RADIO_ROLE version=1 node={node} client={role} expected={actual} actual={actual} acb=0 generation=1 result=1 irq=0\n'
        'SERVICE_CHANNEL_READY placeholder\n').encode()

class ApplicationRadioRole(unittest.TestCase):
    def test_actual_C_header_with_pinned_SDK_enum(self):
        include=ROOT/'src/include/middleware/services/bts/sle'
        header=ROOT/'src/application/ws63/ws63_audio/app/audio_control_radio_role.h'
        for mode,announce,roles in ((0,0,(255,255)),(1,2,(0,1)),(2,3,(1,0))):
            code=f'#include "{header}"\nint main(void) {{return !(audio_control_announce_role()=={announce} && audio_control_expected_role(1)=={roles[0]} && audio_control_expected_role(2)=={roles[1]});}}\n'
            with tempfile.TemporaryDirectory() as tmp:
                cmd=['cc','-std=c11','-Wall','-Werror',f'-DWS63_AUDIO_PCM_CLIENT_RADIO_ROLE={mode}',f'-I{include}',f'-I{ROOT}/src/include','-x','c','-','-o',tmp+'/role']
                result=subprocess.run(cmd,input=code.encode(),capture_output=True)
                self.assertEqual(result.returncode,0,result.stderr.decode())
                subprocess.run([tmp+'/role'],check=True)
    def test_actual_bound_and_READY_required_for_both_application_roles(self):
        for node in (1,2):
            for role in (0,1):
                raw=log(node,role);b=build(node,role);actual=role^(node==2)
                self.assertTrue(observation(raw,b,node,actual)['observation_pass'])
                for bad in (raw+raw,raw.replace(b'result=1',b'result=0'),raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'generation=1 result',b'generation=2 result'),raw.replace(b'LLCP_BOUND',b'NO_BOUND'),b''):
                    self.assertFalse(observation(bad,b,node,actual)['observation_pass'])
                self.assertFalse(observation(raw,b,node,1-actual)['observation_pass'])
    def test_legacy_has_no_requested_role_claim_and_pair_must_match(self):
        self.assertEqual(policy(restart_build()),(0,-1))
        self.assertTrue(observation(b'',restart_build(),1,0)['observation_pass'])
        self.assertFalse(observation(log(),restart_build(),1,0)['observation_pass'])
        for role in (0,1):periodic_body_capture_profile({'23121301':build(1,role),'23121305':build(2,role)})
        for other in (build(2,0),restart_build(2)):
            with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':build(),'23121305':other})
        for k,v in (('pcm_application_radio_role_version',True),('pcm_application_radio_role_version',2),
            ('pcm_client_radio_role',True),('pcm_client_radio_role',-1),('pcm_stop_cancel_version',0),
            ('pcm_relay_source_version',0),('pcm_ready_project_version',0),('pcm_host_continuation_version',1),
            ('pcm_controller_clock_provider_version',1)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):policy(dict(build(),**{k:v}))
    def test_build_admission_before_any_artifacts(self):
        import build_audio
        args=json.loads((ROOT/'tools/ws63_audio/configs/pcm-body-stop-cancel.json').read_text())['arguments']
        class Reached(Exception):pass
        for role in ('G','T'):
            flags=['--control-node','1',*args,'--pcm-client-radio-role',role]
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),patch.object(
                build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate',*flags]):
                with self.assertRaises(Reached):build_audio.main()
            for bad in ([x for x in flags if x!='--pcm-stop-cancel'],flags+['--pcm-host-continuation']):
                with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),patch.object(sys,'argv',['build','rejected',*bad]),contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):build_audio.main()
                    self.assertFalse((Path(tmp)/'artifacts').exists())

if __name__=='__main__':unittest.main()
