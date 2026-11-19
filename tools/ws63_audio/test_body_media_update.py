import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from test_relay_source import selected_relay
from pcm_profile import periodic_body_profile,periodic_body_capture_profile


def selected(node):
    return dict(selected_relay(node),pcm_ready_project_version=1,pcm_stop_cancel_version=2,
        pcm_application_radio_role_version=1,pcm_client_radio_role=1,
        pcm_body_media_update_version=1,iob_media_update_phase_version=1,iob_media_retirement_version=2,
        iob_parameter_exchange_version=1,iob_parameter_trace_version=1)


class BodyMediaUpdate(unittest.TestCase):
    def test_rejected_cost_is_explicit_paired_and_owned(self):
        for node in (1,2):
            self.assertEqual(periodic_body_profile(selected(node))['reject_cost_version'],0)
            self.assertEqual(periodic_body_profile(dict(selected(node),pcm_tx_reject_cost_version=1))['reject_cost_version'],1)
        for patch in ({'pcm_tx_reject_cost_version':True},{'pcm_tx_reject_cost_version':2},
                {'pcm_tx_reject_cost_version':1,'pcm_tx_irq_cost_version':0},
                {'pcm_tx_reject_cost_version':1,'pcm_host_history_version':0}):
            with self.assertRaises(ValueError):periodic_body_profile(dict(selected(1),**patch))
        with self.assertRaises(ValueError):periodic_body_capture_profile({
            '23121301':dict(selected(1),pcm_tx_reject_cost_version=1),'23121305':selected(2)})

    def test_explicit_matching_scope_preserves_default_rejection(self):
        for node in (1,2):self.assertEqual(periodic_body_profile(selected(node))['body_media_update_version'],1)
        periodic_body_capture_profile({'23121301':selected(1),'23121305':selected(2)})
        for k,v in (('pcm_body_media_update_version',True),('pcm_body_media_update_version',0),
            ('iob_media_update_phase_version',0),('iob_media_retirement_version',1),('pcm_client_radio_role',0),
            ('pcm_ready_project_version',0),('pcm_body_due_first_version',1),('pcm_host_continuation_version',1)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(selected(1),**{k:v}))
        with self.assertRaises(ValueError):
            periodic_body_capture_profile({'23121301':selected(1),'23121305':dict(selected(2),pcm_body_media_update_version=0)})

    def test_exact_build_candidate_and_no_accidental_direct_MEDIA(self):
        import build_audio
        flags=json.loads((Path(__file__).parent/'configs/pcm-body-media-update.json').read_text())['arguments']
        class Reached(Exception):pass
        for node in (1,2):
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node',str(node)]+flags):
                with self.assertRaises(Reached):build_audio.main()
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node',str(node)]+flags+['--pcm-tx-reject-cost']):
                with self.assertRaises(Reached):build_audio.main()
        for bad in ([x for x in flags if x!='--pcm-restart'],[x for x in flags if x!='--pcm-stop-cancel'],
            flags+['--pcm-body-due-first'],flags+['--pcm-controller-clock-capture','--pcm-controller-clock-use'],
            [x for x in flags if x!='--pcm-body-media-update']+['--iob-media-update']):
            with patch.object(sys,'argv',['build','bad','--control-node','1']+bad),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2)
        for bad in (['--pcm-tx-reject-cost'],[x for x in flags if x!='--pcm-tx-irq-cost']+['--pcm-tx-reject-cost']):
            with patch.object(sys,'argv',['build','bad']+bad),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2)


if __name__=='__main__':unittest.main()
