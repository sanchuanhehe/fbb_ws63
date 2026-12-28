"""Synthetic sensitivity guard tests. No files, device access or host event feedback."""
import unittest
from unittest.mock import patch

import numpy as np

import coupler_boot_b_prefix as review


class BPrefixTest(unittest.TestCase):
    def test_independent_interior(self):
        anchors = {2: [40000, 40001], 3: [1], 4: [360000, 360001]}
        bounds = review.interior(anchors, 3)
        self.assertIsNone(review.interior(anchors, 2))
        self.assertIsNone(review.interior(anchors, 4))
        del anchors[3]
        self.assertEqual(bounds, review.interior(anchors, 3))
        self.assertEqual(bounds[2]['max_hole'], 2001)
        self.assertGreater(bounds[0], 40001)
        self.assertLess(bounds[1], 360000)

    def test_no_possible_bracket(self):
        for right in (270000, 380000):
            with self.assertRaises(ValueError):
                review.interior({2:[40000], 4:[right]}, 3)

    def prefix(self,error=3,index=64,count=1):
        ft = review.ft
        n = (ft.PREFIX+ft.CONTROL)*ft.SPS
        v = dict(status='empty_control',inspected_scans=n,start=64,centre_mhz=2436,
                 preamble_errors=1,sync_errors=0,cfo_khz=0.,seed=72)
        iq = np.zeros((n+128,2),dtype='<i2')
        sampled = np.zeros(n+127)
        signs = ft.prefix(1)
        signs[error] *= -1
        sampled[64:64+ft.PREFIX*ft.SPS] = np.repeat(signs,ft.SPS)
        with patch.object(review.interval,'discriminator',return_value=sampled), \
             patch.object(ft,'acquire',return_value=([(0.85,index,0.,1,0)]*count,None)), \
             patch.object(ft,'decode',return_value=dict(status='empty_control',header28=4,seed=72)):
            return review.rejection(v,iq,dict(sync=1,crc_inputs={}))

    def test_redecoded_empty_is_still_ineligible(self):
        result = self.prefix()
        self.assertFalse(result['eligible'])
        self.assertEqual(result['observed_errors'],[1,0])
        self.assertEqual(result['error_bits_zero_based'],[3])

    def test_no_moved_start_or_peak_vote(self):
        for kwargs in (dict(index=63),dict(count=2),dict(error=4)):
            with self.assertRaises(ValueError):
                self.prefix(**kwargs)

    @staticmethod
    def rows():
        rejected = {6,34,35,37,39,42,52,57}
        ledger = [dict(index=i,population='unassigned' if i in rejected else 'primary') for i in range(87)]
        views = [dict(channel=1,start=100*i,centre_mhz=2440) for i in range(87)]
        for i,j in ((77,37),(83,52)):
            views[i].update(channel=2,length=324,status='crc24',crc24={'installed':True},
                            reserved=0,empty=0,rail_words=0)
            views[j].update(start=100*i+1,length=324,status='bad_data',rail_words=10)
        return views,ledger

    def test_two_independent_views_do_not_repair_other_adc(self):
        views,ledger = self.rows()
        only,counts = review.partition(views,ledger)
        self.assertEqual(counts,{'primary':77,'rx2_only':2,'unassigned':8})
        for i,j in only.items():
            self.assertEqual(ledger[j]['population'],'unassigned')
            self.assertEqual(ledger[i]['nearby_rejected_view'],j)

    def test_no_substitution_if_context_changes(self):
        for i,change in ((77,dict(rail_words=1)),(83,dict(status='bad_data')),
                         (37,dict(start=7702)),(52,dict(rail_words=0))):
            views,ledger = self.rows()
            views[i].update(change)
            with self.assertRaises(ValueError):
                review.partition(views,ledger)

    def test_context_only_requires_all_anchors(self):
        row = dict(start=2000,centre_mhz=2442,seed=88)
        table = [dict(event=0,g_rf={'hold_and':42},t_rf=42,seed=88)]
        self.assertFalse(review.compatible(row,(-1,1),table))
        context, = review.compatible(row,(0,1),table)
        self.assertEqual(context['residual_scans'],[2000,1999])
        self.assertFalse(context['same_bin'])
        self.assertTrue(context['same_seed'])

    def test_no_synthetic_rx1_origin(self):
        v = dict(channel=2,seed=88,centre_mhz=2444,start=2000,rail_words=0)
        table = [dict(seed=88,t_rf=42)]
        slot = (0,'T',2444)
        channels = {i:np.zeros((26000,2),dtype='<i2') for i in (1,2)}
        p = review.rx2_point(v,slot,{slot:0,(0,'G',2444):10},table,channels)
        self.assertEqual(p['starts'],{2:2000})
        self.assertFalse(p['gap_stable'])
        self.assertTrue(p['rx2_only'])
        with self.assertRaises(ValueError):
            review.rx2_point(v,slot,{slot:0,(0,'G',2444):0},table,channels)


if __name__=='__main__':
    unittest.main()
