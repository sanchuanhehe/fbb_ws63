"""Secondary ADC gap analysis on synthetic sequences only."""
from itertools import combinations, combinations_with_replacement, product
import unittest

import coupler_ft1_gaps as gaps


def observation(start, mhz=2440):
    return dict(start=start, seed=66, centre_mhz=mhz, channel=1, status='empty_control')


def slot(index, mhz=2440):
    return dict(nominal_us=index, event=index, role='T' if index % 2 else 'G', seed=66, mhz=mhz)


class Gaps(unittest.TestCase):
    def test_interval_lower_bound_charges_one_gate_not_one_per_hop(self):
        s=[[0], [158001], [316002]]
        w=gaps.interval_witness(s,[0,1,2],'GGG')
        self.assertEqual([r['required_at_least'] for r in w['hops']],[0,0])
        self.assertEqual(w['endpoints']['required_at_least'],1998)
        self.assertEqual(w['endpoints'],w['strongest'])
        self.assertEqual(gaps.interval_witness([[0,8],[158001],[316002,316010]],
                         [0,1,2],'GGG')['endpoints']['required_at_least'],1990)

    def test_interval_roles_and_invalid_or_crossed_clocks(self):
        for delta in (-1,0,1):
            q=gaps.interval_witness([[0],[24000+delta]],[0,0],'GT')
            self.assertEqual(q['strongest']['required_at_least'],max(0,-delta))
        for s, events, roles in (([[0],[26000]],[0,0],'TG'),([[0],[28001]],[0,0],'GT'),
                                ([[0],[]],[0,1],'TG'),([[0],[3]],[0,1],'G?'),
                                ([[3],[2]],[0,1],'TG'),([[True],[2]],[0,1],'TG')):
            with self.subTest(origins=s,roles=roles),self.assertRaises(ValueError):
                gaps.interval_witness(s,events,roles)

    def test_all_pairs_needed(self):
        p = [observation(n) for n in (0, 18, 36)]
        models = {'one': [slot(i) for i in range(3)]}
        self.assertFalse(list(gaps.solve(p, models, False, 2)))
        p[2]['start'] = 34
        self.assertEqual(len(list(gaps.solve(p, models, False, 2))), 1)
        with self.assertRaises(ValueError):
            list(gaps.solve(p[::-1], models, False, 2))
        with self.assertRaises(ValueError):
            list(gaps.solve(p[:1]*2, models, False, 2))

    def test_no_cross_policy_and_no_reuse(self):
        p = [observation(20), observation(36, 2442)]
        separate = {'one': [slot(0)], 'two': [slot(1, 2442)]}
        self.assertFalse(list(gaps.solve(p, separate, False)))
        self.assertFalse(list(gaps.solve([p[0], observation(36)], separate, False)))
        alias = {'one': [slot(0), slot(1, 2458)]}
        self.assertFalse(list(gaps.solve(p, alias, False)))
        self.assertEqual(len(list(gaps.solve(p, alias, True))), 1)

    def test_exhaustive_against_all_injected_integer_holes(self):
        choices = [slot(i) for i in range(5)]
        scale = gaps.SCANS_US
        for residual in product(range(-2, 3), repeat=3):
            starts = [i*scale + v + 5 for i, v in enumerate(residual)]
            series = [observation(s) for s in starts]
            paths = {tuple(s[1] for s in path): path
                     for _, path in gaps.solve(series, {'a': choices}, False, gate=2)}
            brute = {q for q in combinations(range(5), 3) if all(
                starts[j]-starts[i] <= (q[j]-q[i])*scale+2 for i, j in combinations(range(3), 2))}
            self.assertEqual(set(paths), brute)
            for q, path in paths.items():
                d = [s - i*scale for s, i in zip(starts, q)]
                best = min(last for first, last in combinations_with_replacement(range(2*scale+5), 2)
                           if max(v := [d[0], d[1]+first, d[2]+last]) - min(v) <= 2)
                self.assertEqual(gaps.minimum_hole(series, path, 2), best)
        with self.assertRaises(ValueError):
            gaps.minimum_hole([observation(0), observation(49)], [(0,), (40,)], 2)

    def test_control_header_is_only_a_cross_check(self):
        a, b = observation(2), observation(50)
        models = {'a': [slot(0), slot(1, 2442), slot(2), slot(3)]}
        base = gaps.characterize([a, b], models, [], False)
        e = observation(18, 2442)
        c = gaps.characterize([a, b], models, [e, dict(e, channel=2)], False)
        self.assertEqual(c['supported'], base['supported'])
        self.assertEqual(c['rx1'], c['rx2'])
        self.assertLess(c['rx1']['data_routes'], c['slots'])
        bad = dict(e, centre_mhz=2446, status='bad_data')
        d = gaps.characterize([a, b], models, [bad], False)
        self.assertEqual(d['controls'][0]['data_routes'], 0)
        self.assertEqual(d['supported'], c['supported'])

    def test_control_projection_keeps_policy_and_all_extensions_before_minimum(self):
        series = [observation(0),observation(8000)]
        control = [observation(4000,2442)]
        model = [slot(0),slot(250,2442),slot(390,2442),slot(550)]
        policies = dict(first=model,second=model[:2]+model[-1:])
        paths = set(gaps.solve(series,policies,False))
        summary,joint = gaps.project_routes(series,policies,control,False,paths)
        self.assertEqual(summary['data_routes'],2)
        self.assertEqual({k:dict(counts) for (k,_),counts in joint.items()},
                         {'first':{0:1,240:1},'second':{0:1}})
        with self.assertRaises(ValueError):
            gaps.project_routes(series,policies,control,False,set())

    def test_cfo_does_not_decide_an_ambiguous_tail(self):
        points = [dict(observation(i+1), status='crc24', crc24={'installed': True},
                       empty=0, reserved=0, length=324, cfo_khz=cfo, rail_words=400)
                  for i, cfo in enumerate((-10, -70, -10))]
        groups = [dict(views=[dict(channel=1, observation=i)]) for i in range(3)]
        g, t = (10, 'G', 2440), (14, 'T', 2440)
        result = gaps.frequency_check(groups, points, [[g], [t], [g, t]])
        self.assertFalse(result['used_to_select'])
        self.assertIsNone(result['rx1'][2]['role'])
        self.assertEqual(result['ranges_khz']['G']['count'], 1)
        with self.assertRaises(ValueError):
            gaps.frequency_check([dict(views=[])], points, [[t]])
