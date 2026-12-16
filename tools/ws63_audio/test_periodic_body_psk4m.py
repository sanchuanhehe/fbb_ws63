"""Typed PSK4M BODY admission and independent register/wire vectors; no RF."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pcm_profile import periodic_body_profile, periodic_body_capture_profile, expected_wire
from service_timing_evidence import periodic_body_scope
from phy_evidence import field_observation
from test_body_media_update import selected
from test_periodic_body_evidence import fixture as body_fixture
from test_phy_evidence import fixture as phy_fixture


def build(node):
    return dict(selected(node), pcm_body_psk4m_version=1, pcm_psk4m_experiment=True)


def trace(role):
    raw,_,ready=phy_fixture(role)
    raw=raw.replace(b'PHY_OBSERVE ',b'PHY_OBSERVE handle=1 ')
    original=expected_wire(10000,psk4m=True,logical_id=3)
    wire=original[:15]+(3125).to_bytes(3,'little')+(6500).to_bytes(3,'little')+original[21:]
    raw=raw.replace(ready,ready.replace(original.hex().encode(),wire.hex().encode()))
    body,_=body_fixture(role,True,host_us=2000)
    for line in body.splitlines():
        if line.startswith((b'[AUDIOCTRL] BODY_TRANSPORT ',b'[AUDIOPCM] BODY_PERIODIC_POLICY ',b'[AUDIOPCM] BODY_BUDGET_CONTRACT ')):
            raw+=line.replace(b'anchor=8125',b'anchor=3125')+b'\n'
    return raw,wire


class PeriodicBodyPsk4m(unittest.TestCase):
    def test_strict_review_is_paired_and_does_not_inherit_late_policy(self):
        a,b=[dict(build(node),node=node,radio_business_review_version=5,radio_native_review_version=2,
                  radio_buffer_contract_version=1,radio_frame_contract_version=1,pcm_late_complete_version=0)
             for node in (1,2)]
        def profile(g,t):
            return periodic_body_capture_profile({'23121301':g,'23121305':t})
        self.assertEqual(profile(a,b),(10000,320,False))
        with self.assertRaises(ValueError):
            profile(a,dict(b,radio_business_review_version=4))
        with self.assertRaises(ValueError):
            profile(dict(a,pcm_late_complete_version=1),dict(b,pcm_late_complete_version=1))
        for field,wrong in (('radio_frame_contract_version',0),('radio_buffer_contract_version',True),
                            ('radio_native_review_version',1),('pcm_late_complete_version',False),
                            ('pcm_service_timing_policy',dict(a['pcm_service_timing_policy'],physical_bound_verified=0))):
            with self.subTest(field=field),self.assertRaises(ValueError):
                profile(*(dict(peer,**{field:wrong}) for peer in (a,b)))

    def test_native_body_review_pair(self):
        a,b=[dict(build(node),node=node,radio_frame_contract_version=1,
            radio_native_review_version=2) for node in (1,2)]
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for v in (True,1,3):
            with self.assertRaises(ValueError):
                periodic_body_capture_profile({'23121301':a,'23121305':dict(b,radio_native_review_version=v)})

    def test_mcs_execution_policy_is_typed_paired_and_explicit(self):
        from pcm_profile import tx_mcs_policy
        self.assertEqual(tx_mcs_policy(build(1)),0)
        b={sn:dict(build(node),node=node,pcm_tx_mcs_version=1) for sn,node in (('23121301',1),('23121305',2))}
        periodic_body_capture_profile(b)
        for key,value in [('pcm_tx_mcs_version',True),('pcm_tx_mcs_version',2),
                          ('pcm_body_psk4m_version',0),('pcm_body_restart_version',0),('pcm_tx_envelope_version',0)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                tx_mcs_policy(dict(b['23121301'],**{key:value}))
        b['23121305']['pcm_tx_mcs_version']=0
        with self.assertRaises(ValueError):periodic_body_capture_profile(b)

    def test_explicit_paired_admission_preserves_legacy_shape(self):
        self.assertNotIn('body_psk4m_version',periodic_body_profile(selected(1)))
        self.assertEqual(periodic_body_profile(build(1))['body_psk4m_version'],1)
        periodic_body_capture_profile({'23121301':dict(build(1),node=1),'23121305':dict(build(2),node=2)})
        for key,value in [('pcm_body_psk4m_version',True),('pcm_body_psk4m_version',0),
                ('pcm_psk4m_experiment',False),('pcm_body_host_budget_us',1000),
                ('pcm_secure_experiment',False),('pcm_tx_storage_alignment',2),
                ('pcm_tx_storage_version',0),('pcm_tx_block_start_version',1),
                ('pcm_input_single_lock_version',1),('pcm_controller_clock_provider_version',1)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                periodic_body_profile(dict(build(1),**{key:value}))
        with self.assertRaises(ValueError):
            periodic_body_capture_profile({'23121301':dict(build(1),node=1),'23121305':dict(selected(2),node=2)})

    def test_full_airtime_model_and_actual_readback_are_both_required(self):
        for role in (0,1):
            raw,wire=trace(role)
            args=dict(body_budget={'version':2,'host_us':2000},body_psk4m_version=1)
            result=periodic_body_scope(raw,7,19,2,role,wire,**args)
            self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['standard_RF_proven'])
            self.assertTrue(field_observation(raw,role,body_delays_us=(3125,6500))['register_observation_pass'])
            self.assertFalse(field_observation(raw,role)['register_observation_pass'])
            for old,new in [(b'PHY_OBSERVE ',b'PHY_MISSING '),(b'mismatches=0',b'mismatches=1'),
                    (b'sed92=25604',b'sed92=1028'),(b'stage=6',b'stage=5'),
                    (b'PHY_OBSERVE handle=1 ',b'PHY_OBSERVE handle=2 ')]:
                with self.subTest(role=role,field=old):
                    self.assertFalse(periodic_body_scope(raw.replace(old,new),7,19,2,role,wire,**args)['observation_pass'])
            # Correct RAM register values cannot bless stale/mismatched wire A/R.
            bad=wire[:15]+(3250).to_bytes(3,'little')+wire[18:]
            self.assertFalse(periodic_body_scope(raw,7,19,2,role,bad,**args)['observation_pass'])
            self.assertFalse(periodic_body_scope(raw,7,19,2,role,wire,body_budget=args['body_budget'])['observation_pass'])
        for value in (True,2):
            with self.assertRaises(ValueError):periodic_body_scope(raw,7,19,2,role,wire,body_budget=args['body_budget'],body_psk4m_version=value)

    def test_explicit_builder_only_and_no_device_actions(self):
        import build_audio
        flags=json.loads((Path(__file__).parent/'configs/pcm-input-single-lock.json').read_text())['arguments_A']
        class Reached(Exception):pass
        for node in (1,2):
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node',str(node),*flags,'--pcm-body-psk4m']):
                with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-body-psk4m'],flags+['--pcm-psk4m'],
                flags+['--pcm-body-psk4m','--pcm-input-single-lock'],
                flags+['--pcm-body-psk4m','--pcm-tx-block-start']):
            with patch.object(sys,'argv',['build','bad','--control-node','1',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2)


if __name__=='__main__':unittest.main()
