"""Explicit prepared-SDU policy and independent local ledgers, no devices."""
import unittest
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from test_body_restart_evidence import restart_build
from service_timing_evidence import ready_projection_observation


def sample():
    return (b'[AUDIOPCM] PERIODIC_PUSH_CAUSES version=1 parent=7 stream=2 epoch=3 archived=1 attempts=12 accepted=9 late=2 full=0 invalid=0 duplicate=1 stale=0 clock=0 other=0 irq=0\n'
        b'[AUDIOPCM] PERIODIC_DISPATCH_CAUSES version=1 parent=7 stream=2 epoch=3 archived=1 dispatches=9 valid=7 invalid=0 incomplete=0 host_late=2 irq=0\n'
        b'[AUDIOPCM] PERIODIC_READY_PROJECTION version=1 parent=7 stream=2 epoch=3 archived=1 projections=11 late_bind=4 completion_late=2 rollbacks=2 cutoff_us=2000 irq=0\n')


class ReadyProjection(unittest.TestCase):
    def test_local_accounting_does_not_erase_late_bind_or_claim_quality(self):
        q=ready_projection_observation(sample(),7,1)
        self.assertTrue(q['observation_pass'],q);self.assertEqual(q['records'][0]['late_bind'],4)
        self.assertFalse(q['full_acceptance']);self.assertFalse(q['physical_bound_verified'])
        for old,new in ((b'version=1 parent=7 stream=2 epoch=3 archived=1 projections',b'version=2 parent=7 stream=2 epoch=3 archived=1 projections'),
            (b'cutoff_us=2000',b'cutoff_us=4000'),(b'late_bind=4',b'late_bind=10'),
            (b'projections=11',b'projections=8'),(b'completion_late=2',b'completion_late=3'),
            (b'rollbacks=2',b'rollbacks=1'),(b'cutoff_us=2000 irq=0',b'cutoff_us=2000 irq=1')):
            with self.subTest(new=new):self.assertFalse(ready_projection_observation(sample().replace(old,new),7,1)['observation_pass'])
        self.assertFalse(ready_projection_observation(sample()+sample().splitlines(keepends=True)[-1],7,1)['observation_pass'])
        self.assertFalse(ready_projection_observation(sample(),8,1)['observation_pass'])
        self.assertFalse(ready_projection_observation(b'',7,1)['observation_pass'])
        self.assertFalse(ready_projection_observation(sample(),7,0)['observation_pass'])
        self.assertTrue(ready_projection_observation(b'',7,0)['observation_pass'])

    def test_policy_is_explicit_paired_and_retained_body_only(self):
        a=dict(restart_build(1),pcm_ready_project_version=1);b=dict(restart_build(2),pcm_ready_project_version=1)
        self.assertEqual(periodic_body_profile(a)['ready_project_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for key,value in (('pcm_ready_project_version',True),('pcm_ready_project_version','1'),('pcm_ready_project_version',2),
                ('pcm_body_restart_version',0),('pcm_source_priority_version',0)):
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{key:value}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_ready_project_version=0)})
