"""Internal wake reason candidate; synthetic ledgers, no hardware success."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from source_handoff_evidence import internal_observation,internal_reason_witness
from test_controller_clock_evidence import row
from test_rx_controller_clock import candidate
from pcm_profile import periodic_body_profile,periodic_body_capture_profile


def selected(node=1):
    return dict(candidate(node),pcm_prepared_tx_first_version=1,pcm_source_due_diag_version=1,pcm_internal_handoff_version=1)


def fixture():
    return row('INTERNAL_HANDOFF_POLICY',version=1,parent=7,own_reason=32,urgent_mask=24,allowed_due=3,irq=0)+row(
        'SOURCE_DUE_SCOPE',parent=7,allowed=5,invalid=0,saturated=0)+row(
        'SOURCE_HANDOFF',version=1,parent=7,yields=5,resumes=5,stale=0,controls=5,pending=0,errors=0,owner='existing-host-slot',irq=0).replace(b'[AUDIOPCM]',b'[AUDIOCTRL]')


class InternalHandoff(unittest.TestCase):
    def test_original_control_progress_and_source_eligibility_are_separate(self):
        r=internal_observation(fixture(),7,1)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertTrue(internal_observation(b'',7)['observation_pass'])
        self.assertFalse(internal_observation(fixture(),7)['observation_pass'])

    def test_unexercised_missing_wrong_reason_or_starved_control_fails(self):
        data=fixture()
        for a,b in ((b'allowed_due=3',b'allowed_due=0'),(b'allowed_due=3',b'allowed_due=6'),(b'own_reason=32',b'own_reason=8'),
            (b'urgent_mask=24',b'urgent_mask=16'),(b'controls=5',b'controls=4'),(b'pending=0',b'pending=1'),
            (b'INTERNAL_HANDOFF_POLICY',b'MISSING'),(b'parent=7',b'parent=8'),(b'irq=0',b'irq=1')):
            with self.subTest(a=a):self.assertFalse(internal_observation(data.replace(a,b),7,1)['observation_pass'])
        self.assertFalse(internal_observation(data+data,7,1)['observation_pass'])
        with self.assertRaises(ValueError):internal_observation(data,7,True)

    def test_typed_paired_profile_and_explicit_cli(self):
        a,b=selected(1),selected(2)
        self.assertEqual(periodic_body_profile(a)['internal_handoff_version'],1)
        periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
        for key,value in (('pcm_internal_handoff_version',True),('pcm_prepared_tx_first_version',0),('pcm_source_due_diag_version',0),('pcm_source_handoff_version',0)):
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{key:value}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2,pcm_internal_handoff_version=0)})
        import build_audio
        args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node','1',*args,'--pcm-internal-handoff']):
            with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-internal-handoff'],[v for v in args if v!='--pcm-prepared-tx-first']+['--pcm-internal-handoff']):
            with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()

    def test_actual_instruction_shape_requires_same_word_write_and_rollback(self):
        code=[(0,'lw','s1,40(s0)'),(4,'ori','a5,s1,32'),(8,'sw','a5,40(s0)'),(12,'jal','ra,100 <LOS_EventWrite>'),(16,'sw','s1,40(s0)')]
        self.assertEqual(internal_reason_witness(code)['word'],'40(s0)')
        for i,op,arg in ((1,'ori','a5,s1,8'),(2,'sw','a5,44(s0)'),(3,'jal','ra,100 <other>'),(4,'sw','s1,44(s0)')):
            changed=list(code);changed[i]=(changed[i][0],op,arg)
            with self.assertRaises(ValueError):internal_reason_witness(changed)
        with self.assertRaises(ValueError):internal_reason_witness([code[0],(2,'li','s1,0'),*code[1:]])


if __name__=='__main__':unittest.main()
