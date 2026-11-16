import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from retained_restart_evidence import observation,ID,TX

WINDOWS=[dict(parent=1,generation=1,request_us=100,start_us=200,end_us=1500),
    dict(parent=1,generation=2,request_us=2000,start_us=2200,end_us=3500)]


def fixture():
    out=b'[AUDIOPCM] RETAINED_SCOPE version=1 capacity=4 seen=4 overflow=0 irq=0\n'
    for n,(index,point) in enumerate(((0,0),(0,1),(1,0),(1,1))):
        stamp=(150,1400,2100,3400)[n];counter=(0,100,100,200)[n];have=int(n>0)
        a=dict(zip(ID,[1,index,point,0,1,index+1,5,7,1+index*2,0,1,0,3,0 if point else 3,
            1-point,1-point,point,stamp,stamp+1]))
        z=dict(zip(TX,[1,index,point,1,counter,counter,counter,counter,counter-1 if have else 0,
            have,have,point,2,0,0,0,0,1,29416,30948]))
        for tag,row in (('ID',a),('TX',z)):
            out+=('[AUDIOPCM] RETAINED_'+tag+' '+' '.join(f'{k}={v}' for k,v in row.items())+' irq=0\n').encode()
    return out


class RetainedRestart(unittest.TestCase):
    def test_one_iso_two_streams_counter_continuation_is_not_cipher_or_air_proof(self):
        q=observation(fixture(),1,WINDOWS);self.assertTrue(q['observation_pass'],q)
        for key in ('full_acceptance','cipher_or_nonce_proven','header_owner_proven','standard_sdu_identity_proven'):self.assertFalse(q[key])
        self.assertTrue(observation(b'',0,[])['observation_pass'])
        self.assertFalse(observation(fixture(),0,[])['observation_pass'])
        for v in (None,True,2):
            with self.assertRaises(ValueError):observation(b'',v,[])

    def test_missing_duplicate_overflow_unknown_records_and_changed_tuple_are_fail_closed(self):
        raw=fixture();line=next(v+b'\n' for v in raw.splitlines() if b'RETAINED_ID version=1 index=0 point=0' in v)
        for bad in (b'',raw+raw,raw.replace(line,b''),raw+line,line+raw.replace(line,b''),
            raw.replace(b'overflow=0',b'overflow=1'),raw.replace(b'seen=4',b'seen=3'),
            b'[AUDIOPCM] RETAINED_UNKNOWN value=1 irq=0\n'+raw,
            raw.replace(b'index=1 point=0 result=0 parent=1',b'index=1 point=0 result=-6 parent=1'),
            raw.replace(b'native_epoch=5',b'native_epoch=6',1),raw.replace(b'crypto_epoch=7',b'crypto_epoch=8',1),
            raw.replace(b'handle=1',b'handle=2',1),raw.replace(b'acb=0',b'acb=1',1),
            raw.replace(b'parent=1',b'parent=4294967296',1),raw.replace(b'role=0',b'role=2',1),
            raw.replace(b'offset0=29416',b'offset0=29414'),raw.replace(b'index0=0 index1=1',b'index0=1 index1=1'),
            raw.replace(b'paused=1 free=2',b'paused=0 free=2'),raw.replace(b'queued=0',b'queued=1',1),
            raw.replace(b'before_us=150 after_us=151',b'before_us=150 after_us=149'),
            raw.replace(b'irq=0',b'irq=1',1)):
            self.assertFalse(observation(bad,1,WINDOWS)['observation_pass'],bad[:150])

    def test_counter_reset_uncollected_done_old_rx_epoch_and_clock_boundaries_fail(self):
        raw=fixture()
        for before,after in ((b'descriptor=100 wire=99',b'descriptor=0 wire=0'),
            (b'collected=100',b'collected=99'),(b'collected=200',b'collected=199'),
            (b'rx_epoch=3',b'rx_epoch=1'),(b'descriptor=200 wire=199',b'descriptor=100 wire=99'),
            (b'submitted=100 programmed=100 collected=100',b'submitted=101 programmed=100 collected=101')):
            self.assertFalse(observation(raw.replace(before,after,1),1,WINDOWS)['observation_pass'])
        self.assertFalse(observation(raw,1,[])['observation_pass'])
        bad=[dict(w) for w in WINDOWS];bad[1]['start_us']=2100
        self.assertFalse(observation(raw,1,bad)['observation_pass'])

    def test_strict_profile_and_cli_accept_only_baseline_without_device_side_effects(self):
        from pcm_profile import campaign_profile,capture_budget_ms
        b=dict(pcm_session_audit=True,pcm_secure_experiment=True,pcm_restart_experiment=True,
            parent_fresh_pair_experiment=True,pcm_duration_ms=1000,pcm_cycle_time_version=2,
            pcm_secure_rebind_version=1,pcm_retained_restart_version=1)
        self.assertEqual(campaign_profile(dict(a=b,b=b)),(10000,320,False))
        explicit=dict(b,pcm_duration_explicit=True)
        self.assertEqual(capture_budget_ms(dict(a=explicit,b=explicit)),17000)
        for key,value in (('pcm_retained_restart_version',0),('pcm_retained_restart_version',True),
            ('pcm_retained_restart_version',2),('parent_fresh_pair_experiment',False),
            ('pcm_secure_rebind_version',0),('pcm_duration_ms',3000),('pcm_service_timing_experiment',True)):
            bad=dict(b,**{key:value})
            with self.assertRaises(ValueError):campaign_profile(dict(a=b,b=bad))
        import build_audio
        class Accepted(Exception):pass
        args=['build_audio','unused','--control-node','1','--service-db','--service-properties',
            '--service-config','--service-channel','--pcm-session','--pcm-secure','--pcm-restart',
            '--parent-fresh-pair','--pcm-duration-ms','1000','--startup-policy','ready-gate']
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),patch('sys.argv',args), \
             patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Accepted):
            with self.assertRaises(Accepted):build_audio.main()
        for extra in (['--pcm-duration-ms','3000'],['--pcm-recovery'],['--pcm-psk4m'],['--pcm-layout-capture']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',args+extra),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])
