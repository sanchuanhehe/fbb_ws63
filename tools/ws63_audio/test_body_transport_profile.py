"""Isolated build/evidence scope tests, no compiler or device execution."""
import contextlib
import io
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
import build_audio
from pcm_profile import campaign_profile,service_timing_policy,coordinator_revisions


class BodyTransportProfile(unittest.TestCase):
    def test_mixed_or_incomplete_builds_rejected_before_artifacts(self):
        base=['--control-node','1','--service-db','--service-properties','--service-config','--service-channel',
              '--pcm-session','--startup-policy','ready-gate','--iob-open-lead-events','20','--parent-timeout-ms','5000',
              '--pcm-duration-ms','1000','--pcm-body-transport']
        bad=[['--pcm-body-transport'],base+['--pcm-restart'],base+['--pcm-service-timing'],
            base+['--pcm-psk4m'],base+['--pcm-secure'],base+['--parent-fresh-pair'],
            base+['--peer-session'],base+['--device-discovery'],base+['--pcm-tx-align4']]
        bad += [base+['--pcm-layout-capture'],base+['--pcm-secure','--parent-fresh-pair','--pcm-tx-envelope'],
                base+['--pcm-secure','--parent-fresh-pair','--pcm-layout-capture','--pcm-tx-envelope']]
        bad += [['--pcm-tx-pressure'],base+['--pcm-tx-pressure'],
                base+['--pcm-tx-pressure','--pcm-secure','--parent-fresh-pair']]
        shorter=base.copy();shorter[shorter.index('--pcm-duration-ms')+1]='3000';bad.append(shorter)
        with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)):
            for flags in bad:
                with patch.object(sys,'argv',['build_audio.py','not-built']+flags),contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertFalse((Path(folder)/'artifacts').exists())
    def test_ordinary_campaign_never_infers_body_mode_or_rf_conformance(self):
        for version in (1,True,False,None,'1',2):
            with self.assertRaises(ValueError):campaign_profile({1:{'pcm_body_transport_version':version},2:{}})


class PeriodicBodyBuild(unittest.TestCase):
    base=['--control-node','1','--service-db','--service-properties','--service-config','--service-channel',
          '--pcm-session','--startup-policy','ready-gate','--iob-open-lead-events','20','--parent-timeout-ms','5000',
          '--pcm-duration-ms','1000','--pcm-body-periodic']

    def test_explicit_build_reaches_source_audit_before_any_sdk_operation(self):
        class SourceAuditReached(Exception):pass
        for flags in (self.base,self.base+['--pcm-secure','--parent-fresh-pair']):
            with self.subTest(flags=flags),tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),\
                 patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=SourceAuditReached):
                with patch.object(sys,'argv',['build_audio.py','candidate']+flags):
                    with self.assertRaises(SourceAuditReached):build_audio.main()
                self.assertTrue((Path(folder)/'artifacts/ws63-audio/candidate/driver-command.json').is_file())

    def test_explicit_host_budget_requires_same_owned_trace_profile_before_build(self):
        class SourceAuditReached(Exception):pass
        flags=self.base+['--pcm-secure','--parent-fresh-pair','--pcm-layout-capture',
            '--pcm-tx-envelope','--pcm-rx-envelope','--pcm-post-phases','--pcm-body-task-service',
            '--pcm-rx-admission-trace']
        for host in ('1000','2000','4000'):
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),\
                patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=SourceAuditReached),\
                patch.object(sys,'argv',['build_audio.py','candidate']+flags+['--pcm-body-host-budget-us',host]):
                with self.assertRaises(SourceAuditReached):build_audio.main()
        bad=[flags+['--pcm-body-host-budget-us',v] for v in ('999','4001','2100','x')]
        bad += [flags+['--pcm-body-host-budget-us','2000','--pcm-tx-block-start'],
            self.base+['--pcm-body-host-budget-us','2000']]
        for f in bad:
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),\
                patch.object(sys,'argv',['build_audio.py','rejected']+f),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertFalse((Path(folder)/'artifacts').exists())

    def test_pre_TX_option_requires_explicit_isolated_timing_and_original_layout(self):
        class Reached(Exception):pass
        flags=self.base+['--pcm-secure','--parent-fresh-pair','--pcm-layout-capture','--pcm-tx-envelope','--pcm-rx-envelope',
            '--pcm-post-phases','--pcm-body-task-service','--pcm-rx-admission-trace','--pcm-body-host-budget-us','2000','--pcm-pre-tx-ingress']
        with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),\
            patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build_audio.py','candidate']+flags):
            with self.assertRaises(Reached):build_audio.main()
        for f in (self.base+['--pcm-pre-tx-ingress'],flags+['--pcm-tx-block-start']):
            with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),\
                patch.object(sys,'argv',['build_audio.py','rejected']+f),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
                self.assertFalse((Path(folder)/'artifacts').exists())

    def test_missing_owners_and_mixed_modes_fail_before_artifacts(self):
        bad=[['--pcm-body-periodic']]
        for extra in ('--pcm-restart','--pcm-service-timing','--pcm-recovery','--pcm-psk4m','--pcm-tx-pressure',
                      '--pcm-source-budget','--pcm-secure','--parent-fresh-pair','--device-discovery'):
            bad.append(self.base+[extra])
        for flags in bad:
            with self.subTest(flags=flags),tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),\
                 patch.object(sys,'argv',['build_audio.py','rejected']+flags),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertFalse((Path(folder)/'artifacts').exists())

    def test_policy_records_derivation_without_fabricated_runtime_values(self):
        p=service_timing_policy(True,body_periodic=True)
        self.assertEqual(p['version'],3);self.assertNotIn('anchor_us',p);self.assertNotIn('reference_us',p)
        self.assertEqual(p['body_policy']['ready_radius_us'],2375)
        self.assertFalse(p['physical_bound_verified'])
        self.assertEqual(service_timing_policy(True)['anchor_us'],8000)
        for args in ((False,True),(True,1),(1,False)):
            with self.assertRaises(ValueError):service_timing_policy(args[0],body_periodic=args[1])
        self.assertEqual(coordinator_revisions({'pcm_body_periodic_version':1})['pcm_body_periodic_version'],1)

    def test_build_candidate_cannot_inherit_ordinary_hardware_acceptance(self):
        for value in (1,True,'1',False):
            with self.assertRaises(ValueError):campaign_profile({1:{'pcm_body_periodic_version':value},2:{}})


if __name__=='__main__':unittest.main()
