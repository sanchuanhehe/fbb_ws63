"""Offline proof checks for the separate A-arm sensitivity. No ADC or device access."""
from itertools import product
from random import Random
import unittest

import coupler_boot_slots as review

ft,gaps = review.ft,review.gaps


def views(samples,seed=1):
    return [dict(start=s,seed=seed,centre_mhz=2444) for s in samples]


def brute(groups,model,folded,gate):
    result = [{} for _ in groups]
    count = 0
    for selection in product(*groups):
        for _,path in gaps.solve(selection, {'fixed':model},folded,gate):
            count += 1
            cost = gaps.minimum_hole(selection,path,gate)
            for bucket,(_,e,role,f) in zip(result,path,strict=True):
                slot = e,role,f
                bucket[slot] = min(bucket.get(slot,cost),cost)
    return count,result


class TestBootSlots(unittest.TestCase):
    def compare(self,groups,model,folded,gate):
        count,choices = brute(groups,model,folded,gate)
        actual,options = review.hole_routes(groups,model,folded,gate)
        self.assertEqual(count,actual['histories'])
        self.assertEqual(choices,options)
        if count:
            self.assertEqual(actual['minimum_hole_scans'],min(options[0].values()))
        return count,options

    def test_pair_rule_exactly_matches_frozen_dfs(self):
        rng = Random(2441)
        nonempty = 0
        for _ in range(96):
            groups = [views(range(i*32+8,i*32+8+rng.randrange(1,3)),rng.randrange(2))
                      for i in range(rng.randrange(2,5))]
            model = [dict(event=i//2,role='GT'[i%2],nominal_us=i*2,
                          seed=rng.randrange(2),mhz=rng.choice([2444,2444,2428,2442]))
                     for i in range(9)]
            for folded in (False,True):
                for gate in (0,1,32):
                    count,_ = self.compare(groups,model,folded,gate)
                    nonempty += count>0
        self.assertGreater(nonempty,100)
        self.assertLess(nonempty,576)

    def test_mixed_endpoints_and_dead_prefix(self):
        model = [dict(event=i,role='T',nominal_us=i*2,seed=i%3,mhz=2444) for i in range(4)]
        groups = [views((8,9),0),views((40,41),1),views((72,73),2)]
        count,choices = self.compare(groups,model,False,0)
        self.assertEqual(count,4)  # nonincreasing phases, including both mixed cases
        self.assertEqual(choices[0],{(0,'T',2444):0})
        # Each adjacent separation fits, but the first-to-last separation fails.
        self.assertEqual(self.compare([views((8,),0),views((41,),1),views((74,),2)],
                                      model,True,1)[0],0)

    def test_alias_and_witness(self):
        model = [dict(event=i,role='G',nominal_us=i*4,seed=min(i,1),mhz=2428 if i==2 else 2444)
                 for i in range(3)]
        groups = [views((8,9),0),views((72,73),1)]
        self.assertEqual(self.compare(groups,model,False,1)[0],4)
        n,choices = self.compare(groups,model,True,1)
        self.assertEqual(n,8)
        self.assertEqual(choices[1],{(1,'G',2444):0,(2,'G',2428):62})

    def test_disallow_overlap_or_truncation(self):
        with self.assertRaisesRegex(ValueError,'crossed'):
            review.hole_routes([views((5,6)),views((6,7))],[],False)
        with self.assertRaisesRegex(ValueError,'bound'):
            review.continuous([views((i*10,i*10+1)) for i in range(12)],[],False)

    def test_continuous_keeps_policy_ambiguity(self):
        table = [dict(event=i,seed=i,g_rf={'hold':42,'follow':42},t_rf=44) for i in range(3)]
        points = [views((i*160000,i*160000+1),i) for i in range(3)]
        report,slots = review.continuous(points,table,False)
        self.assertFalse(report['strict_unique'])
        self.assertEqual(report['fit_histogram'],{2:8})
        self.assertEqual(slots,tuple((e,'G',2444) for e in range(3)))
        points[1][1]['start']+=gaps.GATE+1
        report,slots = review.continuous(points,table,False)
        self.assertIsNone(slots)
        self.assertGreater(report['fit_histogram'][0],0)

    def test_folded_fit_matches_exhaustive_cartesian(self):
        rng = Random(362)
        for _ in range(32):
            table = [dict(event=i,seed=i%2,g_rf={'a':42,'b':26 if i%3 else 42},t_rf=42)
                     for i in range(5)]
            groups = []
            for i in range(4):
                t=160000*i+3200+rng.choice((-2001,-2000,-1,0,1,2000,2001) if i else (0,))
                groups.append(views((t,t+1),i%2))
            for folded in (False,True):
                self.assertEqual(review.compact_fit(groups,table,folded),
                                 review.continuous(groups,table,folded))

    def test_many_intervals_and_single_policy(self):
        table = [dict(event=i,seed=i,g_rf={'new':42,'old':46},t_rf=44) for i in range(32)]
        groups = [views((i*160000,i*160000+1),i) for i in range(32)]
        result,slots = review.compact_fit(groups,table,True)
        self.assertEqual(result['fit_histogram'],{1:2**32})
        self.assertTrue(result['strict_unique'])
        self.assertEqual(slots[-1],(31,'G',2444))
        with self.assertRaisesRegex(ValueError,'overlapping'):
            review.compact_fit(groups+groups,table,False)

    def test_pins_never_fall_back_to_other_arm(self):
        review.pins(review.A,review.SEAL,review.PLAN,review.ORIGINAL)
        review.pins(review.B,'a'*64,'b'*64,'c'*64)
        for args in ((review.B,review.SEAL,'b'*64,'c'*64), (review.B,'a'*64,'a'*64,'b'*64),
                     (review.A,'a'*64,'b'*64,'c'*64), ('../elsewhere','a'*64,'b'*64,'c'*64)):
            with self.assertRaises(ValueError):
                review.pins(*args)

    def test_elapsed_only_sensitivity(self):
        cap = dict(launch_host_monotonic_ns=20,return_host_monotonic_ns=2216330306,
                   host_elapsed_s=2.216330286,first_output_delay_s=0.08)
        self.assertEqual(review.clock_ceiling(cap)['conditional_max_hole_scans'],1_906_853)
        with self.assertRaisesRegex(ValueError,'inconsistent'):
            review.clock_ceiling(dict(cap,host_elapsed_s=2.1))
        ref = (9,'G',2442),[9513896]
        self.assertEqual(review.aperture(ref,120,'T'),'whole_324_gate')
        self.assertEqual(review.aperture(ref,161,'G'),'outside')

    def test_ambiguous_projection_is_not_credited(self):
        points = [dict(event_if_continuous=120,role_if_continuous='G',matches_t_bin=True,
                       length=324,alternatives=[dict(slot=(120,'T',2444),min_hole_scans=10)])]
        events = [dict(event=120,inside_g=True,inside_t=True,t_rx='0x8001',t_rxpd_length=0,
                       projected_mhz=2444,t_tx=None)]
        for limit in (None,10):
            rows,summary = review.scope(points,events,limit)
            self.assertEqual(summary['stable'],0)
            self.assertEqual(rows[0]['conditional_t'],'ambiguous')
        rows,summary = review.scope(points,events,9)
        self.assertEqual(rows[0]['conditional_t'],'unassigned')
        self.assertEqual(summary['stable_counts'],{'g_loaded':1})


if __name__ == '__main__':
    unittest.main()
