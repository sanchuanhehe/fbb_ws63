"""Host-only causal accounting for the optional producer wake comparison."""
import unittest
from pcm_profile import periodic_body_profile, relay_submit_policy
from rx_wake_drain_evidence import relay_submit_observation, relay_submit_counts
from test_rx_last_good import composed_manifest


class RelaySubmitWake(unittest.TestCase):
    def test_composed_only(self):
        original=composed_manifest(2,2)
        self.assertNotIn('relay_submit_defer_version',periodic_body_profile(original))
        candidate=dict(original,pcm_relay_submit_defer_version=1)
        self.assertEqual(periodic_body_profile(candidate)['relay_submit_defer_version'],1)
        for key,value in [('pcm_relay_submit_defer_version',True),('pcm_relay_submit_defer_version',2),
                          ('pcm_rx_last_good_version',0),('pcm_rx_wake_drain_version',3),
                          ('pcm_source_owner_version',0),('pcm_source_prepare_version',0)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                periodic_body_profile(dict(candidate,**{key:value}))

    def test_signed_declaration(self):
        old=composed_manifest(1,2)
        new=dict(old,pcm_relay_submit_defer_version=1)
        marker=b'RELAY_SUBMIT_WAKE version=1 deferred=%u'
        self.assertEqual({},relay_submit_policy(old,b'no marker'))
        self.assertEqual({'pcm_relay_submit_defer_version':1},relay_submit_policy(new,marker))
        for meta,data in ((old,marker),(new,b''),(new,marker*2),(new,marker.replace(b'=1 ',b'=2 ')),
                          (dict(old,pcm_relay_submit_defer_version=0),b'')):
            with self.subTest(data=data),self.assertRaises(ValueError):
                relay_submit_policy(meta,data)

    def test_missing_duplicate_stale_and_foreign(self):
        original=(b'[AUDIOPCM] TX_WAKE signals=18 wakes=17 timeouts=6 posted=9 executed=8 '
                  b'coalesced=15 submit_signals=7 context_errors=0 errors=0 irq=0\r\n'
                  b'[AUDIOPCM] SOURCE_PREPARE version=1 calls=3 ready=2 used=2 irq=0\r\n')
        self.assertEqual(relay_submit_counts(original)['busy_event_lower_bound'],4)
        for old,new in ((b'wakes=17',b'wakes=16'),(b'ready=2',b'ready=4'),
                        (b'signals=18',b'signals=2'),(b'calls=3',b'calls=4294967295')):
            with self.subTest(field=old):self.assertIsNone(relay_submit_counts(original.replace(old,new)))
        marker=b'[AUDIOPCM] RELAY_SUBMIT_WAKE version=1 deferred=4 restored=0 scope=boot-not-wakes-saved irq=0\r\n'
        self.assertTrue(relay_submit_observation(original)['observation_pass'])
        self.assertFalse(relay_submit_observation(original+marker)['observation_pass'])
        r=relay_submit_observation(original+marker,1)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
        for line in (original,marker,original+marker*2,original*2+marker,
                     original+marker.replace(b'=4 ',b'=8 '),original+marker.replace(b'=4 ',b'=0 '),
                     original+marker.replace(b'restored=0',b'restored=1'),
                     original.replace(b'errors=0',b'errors=1')+marker,
                     original+marker.replace(b'irq=0',b'irq=1')):
            self.assertFalse(relay_submit_observation(line,1)['observation_pass'])
        with self.assertRaises(ValueError):relay_submit_observation(original+marker,True)


if __name__=='__main__':unittest.main()
