"""Counterexamples for same-post call-site witnesses; no hardware pass."""
import unittest
from pcm_profile import campaign_profile,service_timing_policy
from test_service_timing_evidence import selected_build
from test_r1_failure_evidence import fixture
from test_wake_budget_evidence import line
from wake_budget_evidence import host_stage_observation,r1_failure_observation


def stages(empty=False):
    raw=fixture(empty=empty)
    raw+=line('HOST_STAGE_POLICY',version=1,sites=22,scope='current-owned-post-last-boundary',irq=0).encode()
    if not empty:
        for i,(stage,post,begin) in enumerate(((5,11,100060),(19,12,112000),(0,0,0))):
            raw+=line('R1_HOST_STAGE',version=1,slot=i,post=post,stage=stage,begin_us=begin,
                marks=100+i,errors=0,irq=0).encode()
    return raw


class HostStageEvidence(unittest.TestCase):
    def test_same_post_boundary_does_not_prove_root_cause_or_same_tx(self):
        raw=stages();r=host_stage_observation(raw,7,19)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual([s['classification'] for s in r['samples']],['root-native-rx','channel-check-after','UNKNOWN'])
        self.assertEqual([s['boundary_to_failure_us'] for s in r['samples']],[40,300,None])
        self.assertTrue(all(not s['root_cause_proven'] and not s['same_frame_tx_association_proven'] and
            not s['pure_cpu'] for s in r['samples']))
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        self.assertEqual(r1_failure_observation(raw,7,19)['record'],r1_failure_observation(fixture(),7,19)['record'])

    def test_boundary_recorded_after_failure_remains_unknown(self):
        r=host_stage_observation(stages().replace(b'begin_us=100060',b'begin_us=100150'),7,19)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['samples'][0]['classification'],'UNKNOWN')
        self.assertIsNone(r['samples'][0]['boundary_to_failure_us'])

    def test_unavailable_stage_is_explicit_unknown(self):
        raw=stages().replace(b'post=11 stage=5 begin_us=100060',b'post=0 stage=0 begin_us=0')
        r=host_stage_observation(raw,7,19);self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['samples'][0]['classification'],'UNKNOWN')

    def test_no_failures_is_not_exercised(self):
        r=host_stage_observation(stages(True),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['exercised'])

    def test_malformed_missing_duplicate_owner_context_clock_rejected(self):
        raw=stages()
        for a,b in ((b'HOST_STAGE_POLICY version=1',b'HOST_STAGE_POLICY version=2'),
                    (b'sites=22',b'sites=23'),(b'R1_HOST_STAGE version=1 slot=0',b'R1_HOST_STAGE version=1 slot=1'),
                    (b'post=11 stage=5',b'post=10 stage=5'),(b'post=11 stage=5',b'post=11 stage=23'),
                    (b'begin_us=100060',b'begin_us=100000'),(b'begin_us=100060',b'begin_us=100301'),
                    (b'marks=100 errors=0',b'marks=0 errors=0'),(b'marks=101 errors=0',b'marks=99 errors=0'),
                    (b'marks=100 errors=0',b'marks=100 errors=1'),(b'marks=100 errors=0 irq=0',b'marks=100 errors=0 irq=1'),
                    (b'post=0 stage=0 begin_us=0',b'post=13 stage=0 begin_us=0')):
            with self.subTest(a=a,b=b):self.assertFalse(host_stage_observation(raw.replace(a,b),7,19)['observation_pass'])
        row=next(l for l in raw.splitlines(True) if b'R1_HOST_STAGE version=1 slot=0 ' in l)
        for damaged in (raw.replace(row,b''),raw+row,raw.replace(b'R1_HOST_STAGE version=1 slot=0',b'R1_HOST_STAGE version=x slot=0')):
            self.assertFalse(host_stage_observation(damaged,7,19)['observation_pass'])

    def test_pair_metadata_is_typed_and_requires_real_r1_scope(self):
        b=dict(selected_build(),pcm_wake_budget_audit=True,pcm_source_budget_experiment=True,
            pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True,
            pcm_r1_failures_audit=True,pcm_host_stage_version=1)
        campaign_profile({'a':b,'b':dict(b)})
        for damaged in (dict(b,pcm_host_stage_version=True),dict(b,pcm_host_stage_version=2),
                        dict(b,pcm_host_stage_version=0),dict(b,pcm_r1_failures_audit=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':damaged})
