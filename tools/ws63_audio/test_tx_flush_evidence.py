"""Explicit task-drain mode/paired admission; no devices or timing claim."""
import unittest
from pathlib import Path
from unittest.mock import patch
from pcm_profile import campaign_profile
from service_timing_evidence import linked_tx_flush,tx_flush_observation
from test_late_complete_evidence import profile

class TxFlush(unittest.TestCase):
    def test_typed_matching_pair_keeps_required_owners(self):
        b=dict(profile(),pcm_tx_flush_version=1,pcm_post_phase_version=1)
        self.assertEqual(campaign_profile({'g':b,'t':dict(b)}),(10000,1440,False))
        for value in (0,True,None,2,'1'):
            with self.assertRaises(ValueError):campaign_profile({'g':b,'t':dict(b,pcm_tx_flush_version=value)})
        for key in ['pcm_secure_experiment','pcm_source_jobs_audit','pcm_source_budget_experiment','pcm_rx_task_dispatch_version','pcm_post_phase_version']:
            bad=dict(b,**{key:False if type(b[key]) is bool else 0})
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})
    def test_marker_only_proves_declared_local_mode(self):
        data=b'[AUDIOPCM] TX_FLUSH_POLICY version=1 mode=tx-control-ready irq=0\n'
        self.assertTrue(tx_flush_observation(data,1)['observation_pass']);self.assertFalse(tx_flush_observation(data,1)['full_acceptance'])
        self.assertTrue(tx_flush_observation(b'',0)['observation_pass'])
        for raw,mode in [(data,0),(b'',1),(data+data,1),(data.replace(b'irq=0',b'irq=1'),1),(data.replace(b'tx-control-ready',b'full'),1)]:
            self.assertFalse(tx_flush_observation(raw,mode)['observation_pass'])
        with self.assertRaises(ValueError):tx_flush_observation(data,True)
    def test_exact_link_mode_requires_session_refresh_and_ready_fallback(self):
        def fn(name,calls):return dict(name=name,instructions=[(10+i*4,'jal','ra,200 <'+c+'>') for i,c in enumerate(calls)])
        outer=fn('audio_ws63_host_flush_submissions',['audio_session_backend_poll','audio_backend_poll_tx','audio_poll'])
        tx=fn('audio_backend_poll_tx',['control_poll','tx_poll'])
        with patch('kernel_context_evidence.image_layout',return_value={'elf_sha256':'fixture'}),patch('kernel_context_evidence.selected_functions',return_value={outer['name']:outer,tx['name']:tx}):
            self.assertTrue(all(linked_tx_flush('',Path('/no-device'),True)['checks'].values()))
            with self.assertRaises(ValueError):linked_tx_flush('',Path('/no-device'),False)
            for missing in ['audio_session_backend_poll','audio_backend_poll_tx','audio_poll']:
                old=outer['instructions'];outer['instructions']=[r for r in old if '<'+missing+'>' not in r[2]]
                with self.assertRaises(ValueError):linked_tx_flush('',Path('/no-device'),True)
                outer['instructions']=old
            tx['instructions'].append((30,'jal','ra,200 <rx_poll>'))
            with self.assertRaises(ValueError):linked_tx_flush('',Path('/no-device'),True)

if __name__=='__main__':unittest.main()
