import unittest
from post_tx_cost_evidence import observation
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from test_source_handoff import selected


def sample():
    return b'''[AUDIOPCM] SOURCE_JOB_SCOPE parent=7 generation=19 samples=1
[AUDIOPCM] SOURCE_JOB_SAMPLE slot=0 parent=7 generation=19 index=2 ticket=42 post=99 host_exit_us=1800 irq=0
[AUDIOPCM] SOURCE_FLUSH_SAMPLE version=1 slot=0 parent=7 generation=19 index=2 ticket=42 post=99 steps=3 error=0 tx_us=1100 rx_us=1650 irq=0
[AUDIOPCM] POST_TX_COST_OWNER version=1 slot=0 parent=7 generation=19 index=2 ticket=42 post=99 read=0 started=1 finished=1 begin_result=0 end_result=0 irq=0
[AUDIOPCM] POST_TX_COST version=1 slot=0 parent=7 generation=19 ticket=42 result=0 valid=1 begin_us=1200 end_us=1700 total_us=100 irq=0
[AUDIOPCM] POST_TX_COST_MAX version=1 slot=0 parent=7 generation=19 ticket=42 calls=1 completed=1 nested=0 depth=1 errors=0 overflow=0 number=47 handler=1364992 begin_us=1400 end_us=1500 irq=0
[AUDIOPCM] POST_TX_COST_TASK version=1 slot=0 parent=7 generation=19 ticket=42 switches=2 away_us=100 number=6 begin_us=1450 end_us=1550 irq=0
'''


class PostCostTests(unittest.TestCase):
    def test_owned_window_and_no_double_subtract(self):
        r=observation(sample(),1,7,19)
        self.assertTrue(r['observation_pass']);self.assertEqual(r['records'][0]['wall_us'],500)
        self.assertEqual(r['records'][0]['non_IRQ_wall_us'],400) # away overlaps IRQ, never CPU
        self.assertFalse(r['CPU_bound']);self.assertFalse(r['full_acceptance'])
        self.assertTrue(observation(b'',0,7,19)['observation_pass'])
        self.assertFalse(observation(sample(),0,7,19)['observation_pass'])

    def test_fail_closed(self):
        raw=sample()
        for a,b in ((b'samples=1',b'samples=2'),(b'post=99 read=',b'post=98 read='),
            (b'started=1',b'started=0'),(b'end_result=0',b'end_result=-5'),(b'valid=1',b'valid=0'),
            (b'overflow=0',b'overflow=1'),(b'completed=1',b'completed=0'),(b'total_us=100',b'total_us=501'),
            (b'begin_us=1200',b'begin_us=1000'),(b'end_us=1700 total',b'end_us=1801 total'),
            (b'away_us=100',b'away_us=600'),(b'number=6',b'number=128'),(b'rx_us=1650',b'rx_us=1900')):
            with self.subTest(a=a),self.subTest(b=b):self.assertFalse(observation(raw.replace(a,b),1,7,19)['observation_pass'])
        for v in (True,2,'1'):self.assertFalse(observation(raw,v,7,19)['observation_pass'])
        self.assertFalse(observation(raw+raw,1,7,19)['observation_pass'])
        self.assertFalse(observation(raw,1,7,20)['observation_pass'])

    def test_profile_pairs_scope(self):
        def profile(n):return dict(selected(n),pcm_post_tx_cost_version=1,pcm_tx_irq_cost_version=1,pcm_tx_accept_frontier_version=1)
        a,b=profile(1),profile(2)
        self.assertEqual(periodic_body_profile(a)['post_tx_cost_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_post_tx_cost_version',True),('pcm_post_tx_cost_version',2),('pcm_tx_irq_cost_version',0),('pcm_source_handoff_version',0)):
            with self.subTest(k=k),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':selected(2)})
