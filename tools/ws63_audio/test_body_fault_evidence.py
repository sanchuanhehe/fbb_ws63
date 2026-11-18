"""Read-only admission/retirement models; no physical reset, RF or recovery claims."""
import contextlib
import io
import unittest
from unittest.mock import patch
from body_fault_evidence import capture_profile,retirement
from test_body_restart_evidence import restart_build
import test_secure_pcm_evidence as secure_fixture


def pair():
    return {sn:dict(restart_build(n),pcm_rx_identity_diag_version=2,
        pcm_tx_checked_copy_experiment=True,pcm_recovery_experiment=False)
        for sn,n in (('23121301',1),('23121305',2))}


class BodyFaultEvidence(unittest.TestCase):
    def test_same_normal_BODY_admission_with_no_automatic_recovery(self):
        capture_profile(pair())
        for key,value in (('pcm_recovery_experiment',True),('pcm_recovery_experiment',0),
            ('pcm_rx_identity_diag_version',True),('pcm_rx_identity_diag_version',1),
            ('pcm_tx_checked_copy_experiment',False),('pcm_body_restart_version',0),
            ('pcm_sdu_bytes',640),('pcm_receive_cache_ms',20)):
            p=pair();p['23121305'][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):capture_profile(p)

    def test_strict_local_retirement_is_not_quality_or_recovery(self):
        raw=secure_fixture.FaultSourceEvidence().fixture();q=retirement(raw)
        self.assertTrue(q['observation_pass']);self.assertFalse(q['full_acceptance'])
        self.assertFalse(q['automatic_recovery_proven']);self.assertFalse(q['whole_Controller_fence_proven'])
        self.assertEqual(q['records']['end']['received'],0) # never calls this a PCM success

    def test_missing_duplicate_old_owner_and_live_resources_reject(self):
        raw=secure_fixture.FaultSourceEvidence().fixture()
        for tag in ('END','SERVICE_CHANNEL_FAULT_RETIRED','FAULT_CONTROL_RETIRED','REARM_POOLS',
                    'REARM_RETIRED','TX_LEDGER','PARENT_MATERIAL_RETIRED','PARENT_AUTH_RETIRED','FAULT_SOURCE_RUN'):
            row=next(x+b'\n' for x in raw.splitlines() if (' '+tag+' ').encode() in x)
            with self.subTest(tag=tag):
                self.assertFalse(retirement(raw.replace(row,b''))['observation_pass'])
                self.assertFalse(retirement(raw+row)['observation_pass'])
        for old,new in ((b'epoch=2 fault=',b'epoch=0 fault='),(b'parent=7 tx_used=0',b'parent=8 tx_used=0'),
            (b'native_retired=1',b'native_retired=0'),(b'parent_alive=0',b'parent_alive=1'),
            (b'collected=30',b'collected=29'),(b'credits=2',b'credits=1'),
            (b'fault=-8 submitted=',b'fault=0 submitted='),(b'cleared=1',b'cleared=0'),
            (b'dropped=0',b'dropped=1')):
            with self.subTest(old=old):self.assertFalse(retirement(raw.replace(old,new))['observation_pass'])
        self.assertFalse(retirement(raw+b'[AUDIOCTRL] RECOVERY_BEGIN generation=8\n')['observation_pass'])
        self.assertFalse(retirement(raw+b'APP|exception: fault\n')['observation_pass'])

    def test_fault_reset_cli_requires_explicit_scope_before_device_access(self):
        import control_campaign as c
        base=['campaign','model','--node1-build','/not/a/build','--node2-build','/not/a/build']
        for options in (['--periodic-body-fault-capture'],
                        ['--periodic-body-fault-capture','--reset-client-after-stream-ms','250'],
                        ['--periodic-body-fault-capture','--periodic-body-capture']):
            with patch('sys.argv',base+options),patch.object(c,'Session') as device,contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):c.main()
                device.assert_not_called()
