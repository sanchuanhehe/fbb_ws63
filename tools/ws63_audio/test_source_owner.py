import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from relay_source_evidence import owner_observation


def row(tag,**values):
    return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\n').encode()


def fixture():
    windows=[dict(index=i,parent=7,generation=i+2) for i in range(2)]
    data=row('SOURCE_OWNER_POLICY',version=1,mode='serialized-relay',scratch='existing-endpoint',
        public_copy=1,lease='monotonic',native_retirement='separate',irq=0)
    for i in range(2):
        data+=row('SOURCE_OWNER_CYCLE',version=1,index=i,parent=7,generation=i+2,result=0,lease=i+1,
            active=0,busy=0,next=301,attempts=300,generated=300,accepted=299,rejected=1,skipped=1,
            scope='source-owner-not-native-retirement',irq=0)
        data+=row('CYCLE',index=i,generation=i+2,submitted=299*(i+1),rejected=i+1,skipped=i+1,irq=0)
        data+=row('CYCLE_SOURCE',index=i,generation=i+2,generated=300,last_index=300,irq=0)
    return data,windows


class SourceOwner(unittest.TestCase):
    def test_actual_build_admission_before_artifact_creation(self):
        import build_audio
        args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        flags=['--control-node','1',*[v for v in args if v!='--pcm-stop-cancel'],
            '--pcm-normal-stop','--pcm-source-owner']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as d,patch.object(build_audio,'ROOT',Path(d)),patch.object(
                build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate',*flags]):
            with self.assertRaises(Reached):build_audio.main()
        for bad in ([v for v in flags if v!='--pcm-normal-stop'],flags+['--pcm-gpio-trace'],
                flags+['--pcm-relay-ready-priority'],flags+['--pcm-idle-timeout']):
            with tempfile.TemporaryDirectory() as d,patch.object(build_audio,'ROOT',Path(d)),patch.object(
                    sys,'argv',['build','rejected',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
                self.assertFalse((Path(d)/'artifacts').exists())

    def test_exact_runtime_policy_and_pair(self):
        from relay_source_evidence import owner_policy
        from test_normal_stop import selected
        from pcm_profile import periodic_body_capture_profile
        a=dict(selected(1),pcm_source_owner_version=1,pcm_body_psk4m_version=1)
        self.assertEqual(owner_policy(a),1);self.assertEqual(owner_policy(selected()),0)
        for field,value in (('pcm_source_owner_version',True),('pcm_source_owner_version',2),
                ('pcm_body_psk4m_version',True),('pcm_normal_stop_version',0),('pcm_relay_ready_priority_version',1),
                ('pcm_idle_timeout_version',1),('pcm_publish_atomic_version',1)):
            with self.subTest(field=field),self.assertRaises(ValueError):owner_policy(dict(a,**{field:value}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':selected(2)})

    def test_typed_complete_accounting_not_delivery(self):
        data,windows=fixture();result=owner_observation(data,windows,1)
        self.assertTrue(result['observation_pass']);self.assertFalse(result['full_acceptance'])
        self.assertFalse(owner_observation(data,windows,0)['observation_pass'])
        self.assertTrue(owner_observation(b'',[],0)['observation_pass'])
        for version in (True,False,2,'1',None):
            with self.subTest(version=version),self.assertRaises(ValueError):owner_observation(data,windows,version)

    def test_no_reset_active_or_incomplete_owner(self):
        data,windows=fixture()
        for old,new in ((b'lease=2',b'lease=1'),(b'busy=0',b'busy=1'),(b'active=0',b'active=1'),
                (b'accepted=299',b'accepted=300'),(b'next=301',b'next=300'),
                (b'parent=7',b'parent=8'),(b'generated=300',b'generated=299'),
                (b'native_retirement=separate',b'native_retirement=success'),
                (b'mode=serialized-relay',b'mode=concurrent')):
            with self.subTest(old=old):self.assertFalse(owner_observation(data.replace(old,new,1),windows,1)['observation_pass'])
        self.assertFalse(owner_observation(data,windows[:1],1)['observation_pass'])
        self.assertFalse(owner_observation(data+row('SOURCE_OWNER_POLICY',version=1),windows,1)['observation_pass'])
        self.assertFalse(owner_observation(data.replace(b'lease=2',b'lease=no'),windows,1)['observation_pass'])


if __name__=='__main__':unittest.main()
