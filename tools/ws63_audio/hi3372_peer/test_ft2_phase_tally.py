"""PH01, archived public statistics and in-memory negative controls."""
from pathlib import Path
import copy
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ft2_phase_tally as a


class Tally(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=a.raw_t()
        cls.report=a.tally(cls.raw,detail=True)
        cls.t=a.q.read_t(cls.raw)

    def test_final_context_preserves_original_failure(self):
        r=self.report
        self.assertTrue(r['quiet'])
        self.assertFalse(self.t['complete'] or r['track_complete'] or r['full_acceptance'])
        self.assertEqual(self.t['track_error'],a.ERROR)
        self.assertIsNone(self.t['retire_track'])
        self.assertEqual((r['valid_prefix'],r['zero_words']),(341,[20]))
        last=r['tickets'][-1]
        self.assertEqual(last,r['first_invalid'])
        self.assertEqual([last[k] for k in ('ticket','event','retire_event','r8','r10','flags')],
                         [342,417,418,180,136,253])
        self.assertTrue(last['paused_return'] and not last['track_row_valid'])
        self.assertEqual(r['tickets'][19]['t_rx'],'0xa006/0')
        self.assertTrue(r['tickets'][19]['track_row_valid'])
        self.assertEqual([r['tx'][k] for k in ('submitted','returned','collected','free')],[342,342,342,2])
        self.assertEqual(r['outcomes']['unconfirmed'],342)
        for k in ('media_pass','normal_release','g_callbacks','rf'):self.assertIsNone(r[k])

    def test_sources_opportunities_and_tails(self):
        r=self.report
        x,y=r['windows']
        self.assertEqual((x['generated'],y['generated'],y['not_generated']),(300,42,258))
        self.assertEqual((x['source_us'],y['source_us']),(3000607,417753))
        self.assertEqual((x['t_callback'],x['t_consumed'],x['t_zero'],len(x['conditional_absent'])),(221,221,78,79))
        self.assertEqual((x['cross'],y['cross'],x['strict_cross'],y['strict_cross']),(48,11,48,10))
        self.assertEqual((x['samples'],y['samples']),(4,0))
        self.assertIsNone(y['t_rx_base'])
        self.assertIsNone(y['conditional_absent'])
        self.assertEqual(r['turn_tail'],{'clean_zero':36,'0x8001':11})
        self.assertEqual(r['turn_rx'],dict(clean_zero=103,clean_nonzero=221,
                         **{'0x8001':73,'0x8008':28,'0xa000':5,'0xa006':1}))
        self.assertEqual(r['p0']['windows'][0]['rx']['clean_zero'],178)
        self.assertNotIn('clean_zero',x['conditional_rx'])

    def test_no_relabel_or_synthetic_completion(self):
        for old,new in ((b'context=1 samples=1 ',b'context=0 samples=1 '),
                        (b'context=1 samples=1 ',b'context=1 samples=2 '),
                        (b'00b4008800fd',b'00b4008800ff'),
                        (b'TX_RETIRE_BLOCK offset=339 ',b'TX_RETIRE_BLOCK offset=338 '),
                        (b'm000=1 m080=59',b'm000=0 m080=60')):
            self.assertEqual(self.raw.count(old),1)
            bad=self.raw.replace(old,new)
            self.assertRaises(ValueError,a.tally,bad)
            self.assertRaises(ValueError,a.trace,bad,self.t,self.report['events'])
        w=copy.deepcopy(self.t['windows'][1])
        w['map']['sequence_base']=0
        self.assertRaises(ValueError,a.window,w,self.report['tickets'],self.report['events'])


if __name__=='__main__':unittest.main()
