import copy
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from pcm_session_evidence import playout_wake_observation
from body_transport_evidence import capture_profile
from test_body_transport_evidence import build
from test_body_transport_evidence import fixture
from stop_tail_evidence import stop_failure
import test_stop_tail_evidence as tail_fixtures


class PlayoutWakeContract(unittest.TestCase):
    def test_new_report_does_not_change_legacy_or_infer_drift_support(self):
        marker=b'[AUDIOPCM] PLAYOUT_WAKE version=1 source=1 playout=1 irq=0\r\n'
        self.assertTrue(playout_wake_observation(b'',0)['observation_pass'])
        self.assertFalse(playout_wake_observation(marker,0)['observation_pass'])
        self.assertTrue(playout_wake_observation(marker,1)['observation_pass'])
        self.assertFalse(playout_wake_observation(marker,1)['full_acceptance'])
        for raw in (b'',marker+marker,marker.replace(b'irq=0',b'irq=1'),marker.replace(b'playout=1',b'playout=0'),
                    marker.replace(b'version=1',b'version=2'),marker.replace(b'irq=0',b'irq=0 drift=1'),b'[AUDIOPCM] PLAYOUT_WAKE broken\n'):
            self.assertFalse(playout_wake_observation(raw,1)['observation_pass'])
        for v in (True,None,'1',2):
            with self.assertRaises(ValueError):playout_wake_observation(marker,v)
    def test_pair_requires_same_typed_revision_before_io(self):
        builds={n:dict(build(n),pcm_playout_wake_version=1) for n in (1,2)}
        self.assertEqual(capture_profile(builds),(10000,320,False))
        self.assertFalse(builds[1].get('pcm_playout_tracking_experiment',False))
        for v in (0,True,None,'1',2):
            bad=copy.deepcopy(builds);bad[2]['pcm_playout_wake_version']=v
            with self.assertRaises(ValueError):capture_profile(bad)
    def test_body_capture_requires_its_declared_cold_marker(self):
        from body_transport_evidence import analyze_capture
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);m=dict(body_transport_capture_version=1,expected_boards={str(n):dict(build(n),pcm_playout_wake_version=1) for n in (1,2)})
            (p/'campaign.json').write_text(json.dumps(m))
            marker=b'[AUDIOPCM] PLAYOUT_WAKE version=1 source=1 playout=1 irq=0\n'
            for n in (1,2):(p/f'{n}.uart.bin').write_bytes(fixture(n)+marker)
            selected=lambda path,*args:(path.read_bytes(),{'has_failure_or_exception':False})
            with patch('body_transport_evidence.campaign_boot_epoch',side_effect=selected):r=analyze_capture(p)
            self.assertTrue(r['transport_content_observed']);self.assertFalse(r['pass'])
            (p/'2.uart.bin').write_bytes(fixture(2))
            with patch('body_transport_evidence.campaign_boot_epoch',side_effect=selected):r=analyze_capture(p)
            self.assertFalse(r['transport_content_observed']);self.assertFalse(r['boards']['2']['checks']['playout_wake_contract'])
    def test_capture_keeps_build_revision_before_any_device_io(self):
        import control_campaign as c
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);paths=[]
            for n in (1,2):
                d=root/str(n);d.mkdir();image=b'no-device-fixture';(d/'ws63-audio-sign.bin').write_bytes(image)
                m=dict(build(n),control_node=n,pcm_playout_wake_version=1,
                    files={'ws63-audio-sign.bin':{'sha256':hashlib.sha256(image).hexdigest()}})
                (d/'manifest.json').write_text(json.dumps(m));paths.append(str(d))
            args=['control_campaign','wake-model','--node1-build',paths[0],'--node2-build',paths[1],'--body-transport-capture']
            with patch.object(sys,'argv',args),patch.object(c,'ROOT',root),patch.object(c,'Session',side_effect=RuntimeError('MODEL before IO')) as session, \
                 patch.object(c,'analyze',return_value={'pass':False}),contextlib.redirect_stdout(io.StringIO()):self.assertEqual(c.main(),1)
            session.assert_called_once()
            m=json.loads((root/'artifacts/ws63-audio/wake-model/campaign.json').read_text())
            self.assertEqual({b['pcm_playout_wake_version'] for b in m['expected_boards'].values()},{1})
    def test_cursor_due_at_stop_accept_is_not_assumed_to_start_during_drain(self):
        # Same validated cursor branch, different STOP acceptance on either
        # side of its already fixed period deadline. No cause/timer inference.
        raw=tail_fixtures.ActualFailureEvidence().trace()
        early=stop_failure(raw)
        self.assertTrue(early['first_decision_proved'])
        q=early['record'];t=early['tail'];deadline=q['frame_due_us']+q['period_us']
        for accepted,expired in ((deadline-1,False),(deadline,True)):
            self.assertLessEqual(accepted,q['decision_us'])
            d=raw.replace(f'accepted_us={t["accepted_us"]} '.encode(),f'accepted_us={accepted} '.encode())
            r=stop_failure(d);self.assertTrue(r['first_decision_proved'])
            self.assertEqual(r['at_stop_accept']['cursor_already_expired'],expired)
            self.assertFalse(r['stop_policy_pass']);self.assertFalse(r['full_acceptance'])


if __name__=='__main__':unittest.main()
