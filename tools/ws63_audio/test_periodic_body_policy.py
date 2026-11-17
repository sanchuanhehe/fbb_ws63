"""Compile real candidate headers; no device/build/firmware capability claim."""
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[2]/'src/application/ws63/ws63_audio'
FLAGS={'WS63_AUDIO_PCM_BODY_PERIODIC','WS63_AUDIO_PCM_BODY_TRANSPORT',
       'WS63_AUDIO_PCM_SERVICE_TIMING','WS63_AUDIO_PCM_SOURCE_BUDGET','WS63_AUDIO_PCM_RECEIVE_BUDGET'}


class PeriodicBodyPolicy(unittest.TestCase):
    def compile(self,flags):
        command=['/usr/bin/clang','-x','c','-std=c11','-fsyntax-only','-']
        for folder in ('include','core','platform','tests/native_stubs'):command+=['-I'+str(ROOT/folder)]
        command+=['-D'+name+'=1' for name in sorted(flags)]
        return subprocess.run(command,input='#include "audio_ws63_profile.h"\n#include "ws63_service_channel.h"\n',
                              capture_output=True,text=True,timeout=30)

    def test_plain_and_secure_consumer_headers(self):
        for secure in (False,True):
            with self.subTest(secure=secure):
                result=self.compile(FLAGS|({'WS63_AUDIO_PCM_SECURE'} if secure else set()))
                self.assertEqual(result.returncode,0,result.stderr)

    def test_each_missing_owner_rejected(self):
        for owner in FLAGS-{'WS63_AUDIO_PCM_BODY_PERIODIC'}:
            with self.subTest(owner=owner):
                result=self.compile(FLAGS-{owner})
                self.assertNotEqual(result.returncode,0)
                self.assertIn('Periodic BODY candidate requires',result.stderr)

    def test_higher_format_modes_remain_separate(self):
        for mode in ('WS63_AUDIO_PCM_1440_SESSION','WS63_AUDIO_PCM_PSK4M',
                     'WS63_AUDIO_IOB_MEDIA_UPDATE','WS63_AUDIO_PCM_20MS_EXPERIMENT','WS63_AUDIO_PCM_PERIOD_SWITCH'):
            with self.subTest(mode=mode):
                result=self.compile(FLAGS|{mode})
                self.assertNotEqual(result.returncode,0)
                self.assertIn('Periodic BODY candidate requires',result.stderr)

    def test_legacy_body_cannot_silently_mix_timing(self):
        result=self.compile({'WS63_AUDIO_PCM_BODY_TRANSPORT','WS63_AUDIO_PCM_SERVICE_TIMING',
                             'WS63_AUDIO_PCM_1440_SESSION','WS63_AUDIO_PCM_1440_POOL',
                             'WS63_AUDIO_PCM_PSK4M','WS63_AUDIO_PCM_SECURE'})
        self.assertNotEqual(result.returncode,0)
        self.assertIn('BODY transport experiment is baseline local320 only',result.stderr)


if __name__=='__main__':unittest.main()
