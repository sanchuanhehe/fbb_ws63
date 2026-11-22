import unittest
from source_handoff_evidence import observation
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from test_body_restart_evidence import restart_build


def selected(node=1):
    return dict(restart_build(node),pcm_source_handoff_version=1,pcm_body_host_history_version=1,
        pcm_host_stage_version=1,pcm_host_history_version=1,pcm_post_flush_rearm_version=1,
        pcm_tx_checked_copy_experiment=True)


class HandoffTests(unittest.TestCase):
    def test_selected_profile(self):
        self.assertEqual(periodic_body_profile(selected())['source_handoff_version'],1)
        a,b=selected(1),selected(2)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_source_handoff_version',True),('pcm_source_handoff_version',2),
                    ('pcm_body_restart_version',0),('pcm_host_history_version',0),
                    ('pcm_post_flush_rearm_version',0),('pcm_tx_checked_copy_experiment',False),
                    ('pcm_crypto_identity_cache_version',1),('pcm_rx_checked_copy_version',1)):
            with self.subTest(k=k),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':restart_build(2)})

    def test_ledger(self):
        raw=b'[AUDIOCTRL] SOURCE_HANDOFF version=1 parent=7 yields=600 resumes=600 stale=0 controls=600 pending=0 errors=0 owner=existing-host-slot irq=0\n'
        self.assertTrue(observation(raw,1,7)['observation_pass'])
        self.assertFalse(observation(raw,0,7)['observation_pass'])
        self.assertTrue(observation(b'',0,7)['observation_pass'])
        for b in (b'',raw+raw,raw.replace(b'parent=7',b'parent=8'),raw.replace(b'yields=600',b'yields=0'),
                  raw.replace(b'resumes=600',b'resumes=599'),raw.replace(b'controls=600',b'controls=0'),
                  raw.replace(b'pending=0',b'pending=1'),raw.replace(b'stale=0',b'stale=1'),
                  raw.replace(b'errors=0',b'errors=1'),raw.replace(b'irq=0',b'irq=1')):
            self.assertFalse(observation(b,1,7)['observation_pass'])
        self.assertFalse(observation(raw,True,7)['observation_pass'])


class CheckedCopyComposition(unittest.TestCase):
    def test_only_explicit_composition_opens_old_exclusion(self):
        import copy
        from test_body_media_update import selected as media
        a,b=media(1),media(2)
        old=periodic_body_profile(a)
        self.assertNotIn('rx_handoff_copy_version',old)
        self.assertEqual(old,periodic_body_profile(dict(a,pcm_rx_handoff_copy_version=0)))
        for x in (a,b):x.update(pcm_rx_handoff_copy_version=1,pcm_rx_checked_copy_version=1,pcm_native_rx_checked_copy=True)
        self.assertEqual(periodic_body_profile(a)['rx_handoff_copy_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for key,value in [('pcm_rx_handoff_copy_version',0),('pcm_rx_handoff_copy_version',True),
                ('pcm_rx_handoff_copy_version','1'),('pcm_rx_handoff_copy_version',2),
                ('pcm_source_handoff_version',0),('pcm_relay_source_version',0),
                ('pcm_body_media_update_version',0),('pcm_rx_checked_copy_version',0),
                ('pcm_native_rx_checked_copy',False),('pcm_crypto_identity_cache_version',1)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{key:value}))
        bad=copy.deepcopy(b);bad['pcm_rx_handoff_copy_version']=0
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':bad})

    def test_existing_flag_composes_only_under_the_retained_media_relay(self):
        import build_audio,contextlib,io,json,sys,tempfile
        from pathlib import Path
        from unittest.mock import patch
        # Source-controlled argument recipe, extended only to the already-required MEDIA baseline.
        args=json.loads((Path(__file__).parent/'configs/pcm-body-media-update.json').read_text())['arguments']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','compose','--control-node','1',*args,'--pcm-rx-checked-copy']):
            with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-rx-checked-copy','--pcm-source-handoff'],[x for x in args if x!='--pcm-relay-source']+['--pcm-rx-checked-copy']):
            with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
