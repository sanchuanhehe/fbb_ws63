"""Read-only summary/prefix and paired-version tests; no device operations."""
import unittest
from parameter_evidence import post_flush_rearm_observation
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from test_body_restart_evidence import restart_build

def sample():
    return (b'[AUDIOPCM] POST_FLUSH_REARM version=1 parent=7 generation=19 checks=12 gated=2 accepted=10 errors=0 saturated=0 scope=absolute-minimum-not-delivery irq=0\n'
        b'[AUDIOPCM] POST_FLUSH_TIMER version=1 parent=7 generation=19 earlier=1 other=9 snapshot_errors=0 records=1 omitted=0 capacity=4 scope=metadata-not-fire irq=0\n'
        b'[AUDIOPCM] POST_FLUSH_EARLIER version=1 parent=7 slot=0 generation=18 next=12 before_token=40 after_token=41 before_due_us=120000 after_due_us=111000 source_due_us=120000 irq=0\n')

class PostFlush(unittest.TestCase):
    def test_owned_timer_metadata_is_not_quality_or_fire(self):
        raw=sample();r=post_flush_rearm_observation(raw,7,19,1)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertFalse(r['physical_bound_verified']);self.assertEqual(r['prefix'][0]['generation'],18)
        for old,new in ((b'checks=12',b'checks=13'),(b'errors=0',b'errors=1'),(b'saturated=0',b'saturated=1'),
            (b'snapshot_errors=0',b'snapshot_errors=1'),(b'omitted=0',b'omitted=1'),(b'capacity=4',b'capacity=5'),
            (b'after_token=41',b'after_token=40'),(b'after_due_us=111000',b'after_due_us=120000'),
            (b'generation=18 next',b'generation=20 next'),(b'source_due_us=120000',b'source_due_us=110000'),
            (b'slot=0',b'slot=1'),(b'irq=0',b'irq=1')):
            with self.subTest(new=new):self.assertFalse(post_flush_rearm_observation(raw.replace(old,new),7,19,1)['observation_pass'])
        for raw in (b'',sample()+sample(),sample().splitlines(keepends=True)[0]):
            self.assertFalse(post_flush_rearm_observation(raw,7,19,1)['observation_pass'])
        self.assertFalse(post_flush_rearm_observation(sample(),8,19,1)['observation_pass'])
        self.assertFalse(post_flush_rearm_observation(sample(),7,19,0)['observation_pass'])
        self.assertTrue(post_flush_rearm_observation(b'',7,19,0)['observation_pass'])
        for revision in (True,'1',2):self.assertFalse(post_flush_rearm_observation(sample(),7,19,revision)['observation_pass'])

    def test_no_earlier_target_and_declared_omissions_are_not_fabricated(self):
        raw=sample().replace(b'earlier=1 other=9',b'earlier=0 other=10').replace(b'records=1',b'records=0')
        raw=b'\n'.join(raw.splitlines()[:2])+b'\n'
        self.assertTrue(post_flush_rearm_observation(raw,7,19,1)['observation_pass'])
        raw=sample().replace(b'earlier=1 other=9',b'earlier=6 other=4').replace(b'records=1 omitted=0',b'records=4 omitted=2')
        row=raw.splitlines(keepends=True)[-1]
        raw+=b''.join(row.replace(b'slot=0',('slot='+str(i)).encode()) for i in (1,2,3))
        r=post_flush_rearm_observation(raw,7,19,1)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['all_replacements_saved'])

    def test_paired_typed_version_does_not_relabel_historical_firmware(self):
        a=dict(restart_build(1),pcm_post_flush_rearm_version=1)
        b=dict(restart_build(2),pcm_post_flush_rearm_version=1)
        self.assertEqual(periodic_body_profile(a)['post_flush_rearm_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_post_flush_rearm_version',True),('pcm_post_flush_rearm_version',2),('pcm_source_priority_version',0)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_post_flush_rearm_version=0)})

    def test_held_rx_passes_share_owner_and_do_not_prove_delivery(self):
        held=(b'[AUDIOPCM] POST_FLUSH_HELD_RX version=1 parent=7 generation=19 passes=3 '
              b'scope=held-rx-before-absolute-rearm irq=0\n')
        result=post_flush_rearm_observation(sample()+held,7,19,1,held_revision=1)
        self.assertTrue(result['observation_pass'])
        self.assertEqual(result['held_rx_passes']['passes'],3)
        self.assertFalse(result['full_acceptance'])
        for raw in (sample(),sample()+held+held,sample()+held.replace(b'generation=19',b'generation=18'),
                    sample()+held.replace(b'passes=3',b'passes=11')):
            self.assertFalse(post_flush_rearm_observation(raw,7,19,1,held_revision=1)['observation_pass'])
        self.assertFalse(post_flush_rearm_observation(sample()+held,7,19,1)['observation_pass'])
        self.assertTrue(post_flush_rearm_observation(sample()+held.replace(b'passes=3',b'passes=0'),
                                                     7,19,1,held_revision=1)['observation_pass'])

if __name__=='__main__':unittest.main()
