"""Owned storage is a production default; the bad-address path is explicit."""
import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import build_audio
from pcm_profile import campaign_profile,tx_storage_policy
from pcm_session_evidence import native_tx_storage_observation

ROOT=Path(__file__).resolve().parents[2]


def policy(secure=False,probe=False):
    return dict(pcm_session_audit=True,pcm_secure_experiment=secure,
        pcm_tx_storage_version=1,pcm_tx_storage_alignment=1 if probe else 4,
        pcm_tx_unaligned_probe=probe,pcm_layout_capture_experiment=probe,
        pcm_tx_envelope_version=int(probe),parent_fresh_pair_experiment=probe)


class NativeTxStorage(unittest.TestCase):
    def test_formal_plain_and_secure_need_no_capture_or_legacy_alias(self):
        for secure in (False,True):
            b=policy(secure);self.assertEqual(tx_storage_policy(b),(1,4,False))
            self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
            raw=b'[AUDIOPCM] PCM_TX_STORAGE version=1 alignment=4 allocator_headroom=2 restore=1 probe=0 irq=0\n'
            self.assertTrue(native_tx_storage_observation(raw,b)['observation_pass'])
            for bad in (b'',raw+raw,raw.replace(b'alignment=4',b'alignment=1'),
                        raw.replace(b'restore=1',b'restore=0'),raw.replace(b'irq=0',b'irq=1')):
                self.assertFalse(native_tx_storage_observation(bad,b)['observation_pass'])

    def test_probe_and_legacy_metadata_do_not_silently_become_production(self):
        b=policy(True,True);self.assertEqual(tx_storage_policy(b),(1,1,True))
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,320,False))
        for key,value in (('pcm_tx_storage_version',True),('pcm_tx_storage_alignment',4),
            ('pcm_tx_unaligned_probe',1),('pcm_secure_experiment',False),
            ('pcm_layout_capture_experiment',False),('parent_fresh_pair_experiment',False),
            ('pcm_tx_envelope_version',0),('pcm_tx_align4_experiment',True)):
            with self.assertRaises(ValueError):tx_storage_policy(dict(b,**{key:value}))
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':policy(True)})
        self.assertEqual(tx_storage_policy({}),(0,0,False))
        for bad in ({'pcm_tx_storage_alignment':4},{'pcm_tx_unaligned_probe':True}):
            with self.assertRaises(ValueError):tx_storage_policy(bad)
        self.assertFalse(native_tx_storage_observation(b'[AUDIOPCM] PCM_TX_STORAGE version=1',{})['observation_pass'])

    def test_cli_rejects_unscoped_counterexample_before_any_work(self):
        for extra in ([],['--pcm-secure'],['--pcm-secure','--pcm-session','--pcm-layout-capture']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',['build_audio','unused','--pcm-tx-unaligned-probe']+extra),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_actual_c_header_enforces_default_and_isolated_override(self):
        source='#include "ws63_native_tx.h"\nconst char *contract=WS63_TX_STORAGE_BOOT;\n'
        command=['gcc','-E','-P','-x','c','-I'+str(ROOT/'src/application/ws63/ws63_audio/platform'),
            '-I'+str(ROOT/'src/application/ws63/ws63_audio/include'),'-']
        for defs,accepted,alignment in (([],True,4),(['WS63_AUDIO_PCM_SECURE'],True,4),
            (['WS63_AUDIO_PCM_TX_UNALIGNED_PROBE'],False,0),
            (['WS63_AUDIO_PCM_TX_UNALIGNED_PROBE','WS63_AUDIO_PCM_SECURE','WS63_AUDIO_PCM_LAYOUT_CAPTURE'],False,0),
            (['WS63_AUDIO_PCM_TX_UNALIGNED_PROBE','WS63_AUDIO_NATIVE_TEST'],True,1),
            (['WS63_AUDIO_PCM_TX_UNALIGNED_PROBE','WS63_AUDIO_NATIVE_TEST','WS63_AUDIO_PCM_TX_ALIGN4'],False,0)):
            result=subprocess.run(command[:-1]+['-D'+d+'=1' for d in defs]+command[-1:],input=source,text=True,capture_output=True)
            self.assertEqual(result.returncode==0,accepted,result.stderr)
            if accepted:self.assertIn(f'alignment={alignment}',result.stdout)


if __name__=='__main__':unittest.main()
