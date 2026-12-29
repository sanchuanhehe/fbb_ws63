from pathlib import Path
import copy
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pair_delivery as pair


class TestDUE(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = pair.review()
        cls.idle = pair.review(pair.IDLE, pair.IDLE_SUMS)
        path = pair.A/pair.DUE/'control-result.json'
        cls.tx = json.loads(pair.pinned(path,pair.PINS[pair.DUE][1]))['boards']['23121305']

    def test_two_windows_not_parent_totals(self):
        r = self.result
        self.assertIs(r['original']['pass'],False)
        self.assertIs(r['full_acceptance'],False)
        self.assertIs(r['per_frame_attribution'],False)
        for direction,answers in (
            ('23121305-to-23121301', [(299,0,47,252,252,249,249,50),(300,0,17,283,283,275,275,25)]),
            ('23121301-to-23121305', [(301,1,105,195,194,193,193,103),(299,1,92,206,205,205,205,92)])):
            d = r['directions'][direction]
            keys = 'generated before_transport tx_expired native_accepted pushes formal consumed zero'.split()
            self.assertEqual([tuple(g['counts'][k] for k in keys) for g in d['segments']],answers)
            self.assertEqual(sum(d['tx_expiry_total_by_stage'].values()),d['totals']['tx_expired'])
            for g in d['segments']:
                self.assertEqual(sum(g['tx_first_late'].values()),g['counts']['tx_expired'])
        t = r['directions']['23121301-to-23121305']
        self.assertEqual(t['lifetime_custody']['native_RX_blocked'],1)
        self.assertEqual(t['before_BODY_gates']['stopped'],1)
        self.assertEqual(sum(g['source_jobs']['wall']['generated_to_Host']['ge_1ms'] for g in t['segments']),98)

    def test_bounded_not_causal(self):
        tx = self.result['boards']
        g = {q['ticket']:q for q in tx['23121305']['last_stream']['samples']}
        self.assertEqual(g[303]['bracket_vs_cutoff_us'],[-484,507])
        self.assertEqual(g[303]['residence']['observed_bracket_us'],[502,502])
        self.assertEqual(g[303]['residence']['outside_window_us'],116)
        self.assertEqual(g[314]['residence']['observed_bracket_us'],[0,51])
        self.assertIsNone(g[316]['residence'])
        self.assertIsNone(g[304]['generated_to_cutoff_us'])
        t = {q['ticket']:q for q in tx['23121301']['last_stream']['samples']}
        self.assertEqual(t[382]['generated_to_cutoff_us'],-557)
        self.assertEqual(t[402]['first_late'],'input_exit')
        self.assertTrue(all(q['residence'] is None for q in t.values() if q['result']))

    def test_receiver_irq_scopes(self):
        src = self.result['boards']['23121301']['rx_saved']
        self.assertEqual(src['omitted'],7)
        rows = [(s['group'],s['irq_observation']['scope'],s['irq_observation']['tracked_irq_us'])
                for s in src['samples']]
        self.assertEqual(rows,[(191,'publication_to_reserve',[3156,3630]),
                               (230,'publication_to_entry',[3222,3720]),
                               (289,'publication_to_reserve',[4273,4825]),
                               (462,'publication_to_previous_exit',[725,3703])])

    def test_idle_preserves_failed_first_and_other_results(self):
        r = self.idle
        self.assertIs(r['original']['pass'],False)
        self.assertIs(r['same_first_packet_pair'],False)
        a,b = (r['directions'][key] for key in ('23121305-to-23121301','23121301-to-23121305'))
        self.assertFalse(a['same_first_packet_witness'])
        self.assertTrue(b['same_first_packet_witness'])
        self.assertEqual(a['first'], dict(source_first=dict(frame=0,counter=14),
                                          target_first=dict(frame=2,counter=16)))
        self.assertEqual((a['totals']['tx_other'],a['totals']['clock_reject'],b['totals']['clock_reject']),
                         (1,1,0))
        self.assertEqual([q['counts']['formal'] for q in a['segments']], [211,253])
        self.assertEqual([q['counts']['formal'] for q in b['segments']], [139,127])
        self.assertEqual(b['segments'][1]['counts']['tx_busy'],1)
        self.assertEqual(b['segments'][1]['tx_first_late']['selected'],55)
        self.assertEqual(sum(b['segments'][1]['tx_first_late'].values()),168)
        self.assertEqual(r['boards']['23121305']['first_late'][0]['clock_sample_unassigned'],1)
        for s,j in (('23121301',271),('23121305',508)):
            self.assertEqual(r['boards'][s]['native']['returned'],j)
            self.assertEqual(r['boards'][s]['outcomes']['unconfirmed'],j)

    def test_compare_by_role_and_keep_physical_keys(self):
        result = pair.contrast(self.result,self.idle)
        self.assertEqual(result['candidate_minus_reference']['T-to-G']['formal'],-132)
        self.assertEqual(result['candidate_minus_reference']['G-to-T']['formal'],-60)
        # In-memory comparator permutation only. The acquisition gate refuses changed roles.
        x = copy.deepcopy(self.idle)
        for k in ('boards','directions'):
            a,b = list(x[k])
            x[k][a],x[k][b] = x[k][b],x[k][a]
        swapped = pair.contrast(self.result,x)
        self.assertEqual(swapped['candidate_minus_reference'],result['candidate_minus_reference'])
        self.assertEqual(swapped['role_to_candidate']['T-to-G'],'23121305-to-23121301')
        self.assertEqual(swapped['role_to_reference']['T-to-G'],'23121301-to-23121305')
        with self.assertRaises(ValueError):
            pair.review(pair.IDLE,pair.IDLE_SUMS,g='23121301')
        with self.assertRaises(ValueError):
            pair.review(pair.IDLE,pair.IDLE_SUMS,builds_sha=pair.BUILD['idle'])

    def test_wrong_identities(self):
        with self.assertRaises(ValueError):
            pair.review(pair.DUE,'0'*64)
        with self.assertRaises(ValueError):
            pair.contrast(self.result,self.result)
        with self.assertRaises(ValueError):
            pair.review('../control-fake','0'*64)

    def test_regression_missing_or_wrong_owner(self):
        b = self.tx
        log = pair.pinned(pair.A/pair.DUE/'23121305.uart.bin',pair.PINS[pair.DUE][-1])
        m = json.loads(pair.pinned(pair.A/'build-host-relay-due-node1-20261217'/'manifest.json',
                                   pair.BUILD['due'][0]))
        bad = log.replace(b'before_copy=25 after_copy=4',b'before_copy=1 after_copy=4')
        self.assertNotEqual(log,bad)
        for data in (bad,log.replace(b'CYCLE_TX_CUTOFF ',b'LOST_CUTOFF ',1)):
            with self.assertRaises(ValueError):
                pair.board_summary(data,b,m,None)
        altered = copy.deepcopy(b)
        altered['timing']['rejected_tx_cost']['records'][1]['maximum']['generation'] += 1
        with self.assertRaises(ValueError):
            pair.board_summary(log,altered,m,None)

    def test_bad_union_and_no_coverage(self):
        cost = copy.deepcopy(self.tx['timing']['rejected_tx_cost']['records'][0])
        b = cost['cost']['begin_us']
        bracket = pair.irq_bounds(cost,b-2,b-1)
        self.assertIsNone(bracket['observed_bracket_us'])
        self.assertEqual(bracket['outside_window_us'],1)
        cost['cost']['total_us'] -= 1
        with self.assertRaises(ValueError):
            pair.irq_bounds(cost,b,b+10)


if __name__ == '__main__':
    unittest.main()
