"""Explicit profile and real raw-schema counterexamples, not hardware evidence."""
import contextlib
import copy
import io
import os
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch

from pcm_profile import zero_trace_policy
from zero_trace_evidence import default_board
from test_zero_trace_evidence import fixture, raw


def expected():
    return dict(pcm_zero_trace_version=2,pcm_default_zero_trace_version=1,
        pcm_period_us=10000,pcm_sdu_bytes=320,pcm_receive_cache_ms=60,pcm_duration_ms=3000,
        pcm_retired_report_version=2,pcm_time_observation_version=1,pcm_cold_control_version=0,
        pcm_rx_admission_trace_version=0,pcm_timed_restart_version=0,pcm_session_audit=True,
        service_channel_audit=True,pcm_tx_origin_audit=True,pcm_secure_experiment=False,
        pcm_restart_experiment=False,pcm_reconfigure_experiment=False,pcm_service_timing_experiment=False)


def context():
    _,z,e,_,_=fixture();e.update(target_us=0,push_result=0)
    data=raw(z,e).replace(b'[AUDIOPCM] ZERO_SCOPE ',
        b'[AUDIOPCM] REPORT_CAPTURE version=2 parent=91 session=9 captured_us=2000 stored=1 capacity=2 dropped=0 irq=0\n'
        b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE upstream-context-stub\n'
        b'[AUDIOPCM] ZERO_DEFAULT_SCOPE version=1 parent=91 session=9 generation=11 protocol_target=NONE tx_window=UNOBSERVED retired=1 irq=0\n[AUDIOPCM] ZERO_SCOPE ')
    data+=b'[AUDIOPCM] PERIODIC_PUSH_CAUSES version=1 parent=91 stream=11 epoch=3 archived=1 irq=0\n'
    data+=b'[AUDIOPCM] REPORT_EMIT_BEGIN version=2 parent=91 session=9 captured_us=2000 irq=0\n'
    dim=dict(report_contract=dict(observation_consistent=True,retired_scope=[dict(_at=data.find(b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE '))],legacy_ownership=dict(rows={
        'RX_PERIODIC_TOTAL':dict(epochs=1,active=0),'RX_RADIO_DELIVERY':dict(lost=0,resyncs=0)})),
        source_contract=dict(observation_consistent=True,runtime=dict(source=dict(generation=11))),
        application_delivery=dict(observed=True),safe_retirement=dict(pass_result=True),digital_consumption=dict(zero=1))
    dim['safe_retirement']['pass']=True
    mapped=dict(observation_complete=True,header=dict(parent=91,child=4))
    return data,dim,mapped


class DefaultZero(unittest.TestCase):
    def test_actual_cmake_guard_keeps_old_dependencies_and_rejects_bad_default_env(self):
        source=Path(__file__).resolve().parents[2]/'src/application/ws63/ws63_audio/component.cmake'
        text=source.read_text();start=text.index('if("$ENV{WS63_AUDIO_PCM_DEFAULT_ZERO_TRACE}"')
        code=text[start:text.index('if("$ENV{WS63_AUDIO_PCM_RX_ADMISSION_TRACE}"',start)]
        with tempfile.TemporaryDirectory() as tmp:
            script=Path(tmp)/'guard.cmake';script.write_text('set(SOURCES "")\n'+code)
            clean={k:v for k,v in os.environ.items() if not k.startswith('WS63_AUDIO_')}
            good=dict(WS63_AUDIO_PCM_ZERO_TRACE='1',WS63_AUDIO_PCM_DEFAULT_ZERO_TRACE='1',
                WS63_AUDIO_PCM_SESSION='1',WS63_AUDIO_SERVICE_CHANNEL='1',WS63_AUDIO_PCM_DURATION_MS='3000')
            for k,v in ((None,None),('WS63_AUDIO_PCM_ZERO_TRACE','0'),('WS63_AUDIO_PCM_SESSION','0'),
                        ('WS63_AUDIO_PCM_DURATION_MS','1000'),('WS63_AUDIO_PCM_SECURE','1'),('WS63_AUDIO_PCM_SERVICE_TIMING','1')):
                env=dict(clean,**good)
                if k:env[k]=v
                proc=subprocess.run(['cmake','-P',str(script)],env=env,capture_output=True,text=True)
                self.assertEqual(proc.returncode==0,k is None,proc.stderr)
            old=dict(clean,WS63_AUDIO_PCM_ZERO_TRACE='1')
            self.assertNotEqual(subprocess.run(['cmake','-P',str(script)],env=old,capture_output=True).returncode,0)
            old.update(WS63_AUDIO_PCM_RX_ADMISSION_TRACE='1',WS63_AUDIO_PCM_COLD_CONTROL='1',WS63_AUDIO_PCM_RECEIVE_BUDGET='1')
            self.assertEqual(subprocess.run(['cmake','-P',str(script)],env=old,capture_output=True).returncode,0)

    def test_typed_profile_is_separate_and_old_timed_dependency_remains(self):
        self.assertEqual(zero_trace_policy(expected()),2)
        for k,v in (('pcm_zero_trace_version',True),('pcm_default_zero_trace_version',False),
                    ('pcm_sdu_bytes',640),('pcm_period_us',5000),('pcm_receive_cache_ms',20),
                    ('pcm_duration_ms',1000),('pcm_secure_experiment',True),('pcm_retired_report_version',1),
                    ('pcm_time_observation_version',True),('pcm_cold_control_version',1)):
            with self.assertRaises(ValueError):zero_trace_policy(dict(expected(),**{k:v}))
        with self.assertRaises(ValueError):zero_trace_policy(dict(expected(),pcm_zero_trace_version=1,pcm_default_zero_trace_version=0))

    def test_native_epoch_and_rx_epoch_distinct_and_unknown_is_retained(self):
        data,dim,mapped=context();r=default_board(data,expected(),dim,mapped)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['epoch_binding'][11],dict(native_epoch=4,rx_epoch=3))
        self.assertFalse(r['zeros'][0]['attribution']['proven_local_mechanism'])
        self.assertFalse(r['zeros'][0]['attribution']['air_loss_proven'])
        self.assertFalse(r['full_acceptance'])

    def test_target_window_scope_clock_and_epoch_cannot_be_inferred(self):
        data,dim,mapped=context()
        for a,b in ((b'target_us=0',b'target_us=950'),(b'native_epoch=4',b'native_epoch=3'),
                    (b'rx_epoch=3',b'rx_epoch=4'),(b'epoch=3 archived',b'epoch=4 archived'),
                    (b'protocol_target=NONE',b'protocol_target=R1'),(b'tx_window=UNOBSERVED',b'tx_window=VALID'),
                    (b'ZERO_DEFAULT_SCOPE version=1 parent=91 session=9',b'ZERO_DEFAULT_SCOPE version=1 parent=91 session=8'),
                    (b'enter_us=1012',b'enter_us=1010')):
            self.assertFalse(default_board(data.replace(a,b),expected(),dim,mapped)['observation_pass'],a)
        changed=copy.deepcopy(dim);changed['report_contract']['legacy_ownership']['rows']['RX_PERIODIC_TOTAL']['epochs']=2
        self.assertFalse(default_board(data,expected(),changed,mapped)['observation_pass'])

    def test_overflow_keeps_rows_but_cannot_close_observation(self):
        data,dim,mapped=context();dim['digital_consumption']['zero']=2
        data=data.replace(b'seen=1 records=1 overflow=0',b'seen=2 records=1 overflow=1')
        r=default_board(data,expected(),dim,mapped)
        self.assertFalse(r['observation_pass']);self.assertEqual(len(r['zeros']),1)

    def test_builder_rejects_incompatible_inputs_before_creating_outputs(self):
        import build_audio
        base=['--control-node','1','--service-db','--service-properties','--service-config',
              '--service-channel','--pcm-session','--pcm-duration-ms','3000','--pcm-default-zero-trace']
        for extra in (['--pcm-secure'],['--pcm-zero-trace'],['--pcm-20ms-experiment'],['--pcm-restart'],
                      ['--pcm-duration-ms','1000'],['--pcm-service-timing'],['--pcm-gpio-trace']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                    patch('sys.argv',['build_audio','unused',*base,*extra]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:build_audio.main()
                self.assertEqual(caught.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])


if __name__=='__main__':unittest.main()
