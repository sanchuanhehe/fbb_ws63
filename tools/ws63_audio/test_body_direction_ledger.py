"""Offline, synthetic accounting and rejection checks. No device or build."""
import copy
import unittest

from body_direction_ledger import contrast, expiry_split, first_late_sample, same_cycle, segment


class FirstLate(unittest.TestCase):
    def setUp(self):
        owner = dict(index=1, parent=17, generation=42)
        self.stop = dict(owner, attempts=15, accepted=5, rejected=10, group=0, clock=0,
                         select=6, publish=4, busy=2, expired=8, assigned=13, entry_late=2, clock_late=1)
        self.native = dict(owner, receipt=0, unknown=0, unclassified_publish=0, before_copy=2,
                           after_copy=1, publication=1, input_enter=0, input_exit=1,
                           native_enter=1, locked=0, eligible=0)

    def test_unassigned_busy_is_not_selection_expiry(self):
        value = first_late_sample(self.stop, self.native, 1)
        self.assertEqual(value['first_late']['selected'], 1)
        self.assertEqual(sum(value['first_late'].values()), 8)
        self.assertEqual(value['busy_unassigned'], 2)
        self.assertTrue(value['selected_cross_checked'])
        self.assertFalse(first_late_sample(self.stop, self.native, None)['selected_cross_checked'])

    def test_refuse_ambiguous_frontiers(self):
        for data in (self.stop, self.native):
            for field in data:
                with self.subTest(stage=field), self.assertRaises(ValueError):
                    s, n = self.stop.copy(), self.native.copy()
                    (s if data is self.stop else n)[field] += 1
                    first_late_sample(s, n, 1)
        with self.assertRaises(ValueError):
            first_late_sample(self.stop, self.native, 0)
        with self.assertRaises(ValueError):
            first_late_sample(dict(self.stop, clock_late=3), self.native, None)

    def test_clock_sample_is_not_clock_late(self):
        from pcm_restart_evidence import TX_REJECT_CODES
        s = dict.fromkeys(TX_REJECT_CODES, 0)
        s.update(self.stop)
        s.update(attempts=16, rejected=11, clock=1, clock_sample=1)
        with self.assertRaisesRegex(ValueError, 'unresolved rejection'):
            first_late_sample(s, self.native, 1)
        v = first_late_sample(s, self.native, 1, split_clock=True)
        self.assertEqual(v['clock_sample_unassigned'], 1)
        self.assertFalse(v['legacy_frontier_compatible'])
        self.assertEqual(v['busy_unassigned'], 2)
        self.assertEqual(v['first_late']['clock'], 1)
        self.assertEqual(sum(v['first_late'].values()), 8)
        for change in (dict(clock=0), dict(clock_sample=0), dict(clock_sample=True),
                       dict(assigned=14), dict(other=1), dict(queue=1, busy=1),
                       dict(clock=2, select=5), dict(group=1), dict(clock_sample=2**32-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                first_late_sample(dict(s, **change), self.native, 1, split_clock=True)
        for change in (dict(unknown=1), dict(unclassified_publish=1), dict(receipt=1), dict(parent=16)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                first_late_sample(s, dict(self.native, **change), 1, split_clock=True)
        s.pop('clock_sample')
        with self.assertRaises(ValueError):
            first_late_sample(s, self.native, 1, split_clock=True)

    def test_empty_segment(self):
        keys = {'index','parent','generation'}
        s, n = ({k:(v if k in keys else 0) for k,v in record.items()}
                for record in (self.stop,self.native))
        self.assertEqual(sum(first_late_sample(s,n,0)['first_late'].values()), 0)


class LocalIdentity(unittest.TestCase):
    def test_crossed_stage_and_callback_snapshots(self):
        row = dict(index=1, generation=5, parent=4)
        app = dict(parent=4, generation=5, samples=27, first_generation=5, last_generation=5, max_generation=5)
        chain = [row] * 4 + [app]
        same_cycle(1, *chain)
        for i, record in enumerate(chain):
            for key in set(record) - {'samples'}:
                if i == 1 and key == 'parent':
                    continue  # CYCLE_TRANSPORT carries no parent.
                bad = list(chain)
                bad[i] = {**record, key: record[key] + 1}
                with self.subTest(row=i, key=key), self.assertRaises(ValueError):
                    same_cycle(1, *bad)


class Expiry(unittest.TestCase):
    def test_zero_deadline_selects_only_cursor(self):
        split = expiry_split([2, 2], 0)
        self.assertEqual(split['cursor'], 4)
        self.assertEqual(split['selected_deadline'], 0)
        for w in split['windows']:
            self.assertTrue(w['unique_counts'])
            self.assertEqual(w['cursor_bounds'], [2, 2])
            self.assertEqual(w['selected_deadline_bounds'], [0, 0])

    def test_mixed_lifetime_is_not_per_stream(self):
        split = expiry_split([2, 3], 4)
        self.assertEqual(split['cursor'], 1)
        self.assertEqual([w['selected_deadline_bounds'] for w in split['windows']], [[1, 2], [2, 3]])
        self.assertFalse(any(w['unique_counts'] for w in split['windows']))

    def test_single_active_generation(self):
        a, b = expiry_split([0, 2], 1)['windows']
        self.assertEqual(a['cursor_bounds'], [0, 0])
        self.assertEqual(b['cursor_bounds'], [1, 1])
        self.assertEqual(b['selected_deadline_bounds'], [1, 1])

    def test_expiry_mismatch(self):
        for after, deadline in [([0, 0], 1), ([1], 1), ([-1, 2], 1), ([False, 1], 1), ([1, 1], -1)]:
            with self.assertRaises(ValueError):
                expiry_split(after, deadline)


class Segments(unittest.TestCase):
    def setUp(self):
        # Deliberately distinct local generation numbers. RX clocks are parent totals.
        owner = dict(next=25, skipped=2, generated=23, accepted=23, rejected=0)
        source = dict(generation=11, generated=23, first_us=10, last_us=240010)
        tx = dict(attempts=22, accepted=18, rejected=4, expired=3, busy=1)
        self.tx = dict(source_owner=dict(records=[None, owner]),
                       timing=dict(records=dict(CYCLE_SOURCE=[None, source])),
                       stopped_tx_reject_archive=dict(records=[None, tx]))
        self.core = dict(generation=21, accepted=11, delivered=11, consumed=8, returned=8,
                         return_invalid=0, expire_before=0, expire_after=2, cancel_before=0,
                         cancel_after=1, zero=5, skipped=3)
        self.causes = dict(push_attempts=16, push_other=1, push_late=3, push_accepted=12,
                           dispatches=12, dispatch_valid=11, dispatch_late=1)
        transport = [dict(rx_mapped_total=100, clock_errors_total=4),
                     dict(rx_mapped_total=115, clock_errors_total=5, tx_rejected=2)]
        self.local = dict(index=1, generation=21, clock=0, clock_sample=0, rejected=2)
        self.rx = dict(timing=dict(records=dict(CYCLE_RX=[None, self.core],
                                                CYCLE_REJECT=[None, dict(host_late=1)]),
                                   app_distributions=[None, dict(samples=11, cutoff=4)]),
                       stopped_tx_reject_archive=dict(records=[None, self.local]),
                       native=dict(deltas=[None, self.causes], records=dict(CYCLE_TRANSPORT=transport)))

    def test_only_same_board_tx_sample_is_excluded_from_rx_delta(self):
        self.tx['stopped_tx_reject_archive']['records'][1].update(clock=2, clock_sample=2)
        self.assertNotIn('local_tx_clock_errors', segment(self.tx, self.rx, 1))
        self.local.update(clock=1, clock_sample=1)
        current = self.rx['native']['records']['CYCLE_TRANSPORT'][1]
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)  # no extra clock error to partition
        current['clock_errors_total'] = 6
        row = segment(self.tx, self.rx, 1)
        self.assertEqual((row['local_tx_clock_errors'], row['counts']['clock_reject']), (1, 1))
        current['clock_errors_total'] += 1
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)  # unexplained remainder

    def test_clock_requires_exact_generation_and_unsaturated_counts(self):
        self.rx['native']['records']['CYCLE_TRANSPORT'][1]['clock_errors_total'] = 6
        for field, value in (('clock', True), ('clock_sample', 0), ('generation', 11),
                             ('index', 0), ('rejected', 0), ('rejected', 2**32-1)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                candidate = copy.deepcopy(self.rx)
                local = candidate['stopped_tx_reject_archive']['records'][1]
                local.update(clock=1, clock_sample=1)
                local[field] = value
                segment(self.tx, candidate, 1)
        self.rx['native']['records']['CYCLE_TRANSPORT'][0]['clock_errors_total'] = 2**32 - 2
        self.rx['native']['records']['CYCLE_TRANSPORT'][1]['clock_errors_total'] = 2**32 - 1
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)

    def test_partition_keeps_overlapping_observations_separate(self):
        r = segment(self.tx, self.rx, 1)
        self.assertEqual((r['tx_generation'], r['rx_generation']), (11, 21))
        c = r['counts']
        self.assertEqual((c['clock_reject'], c['mapped'], c['r1_reject'], c['dispatch_late']), (1, 15, 3, 1))
        self.assertEqual((c['formal'], c['callback_cutoff'], c['consumed']), (11, 4, 8))
        self.assertEqual((c['source_grid'], c['skipped'], c['generated'], c['before_transport']), (25, 2, 23, 1))
        self.assertEqual((c['tx_expired'], c['tx_busy'], c['native_minus_push']), (3, 1, 2))
        self.assertEqual((c['zero'], c['sink_skipped'], c['expire_after'], c['cancel_after']), (5, 3, 2, 1))
        self.assertNotIn('native_TX_to_RX_offered_UNKNOWN', c)

    def test_bad_parent_delta(self):
        self.rx['native']['records']['CYCLE_TRANSPORT'][1]['clock_errors_total'] = 1
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)

    def test_late_dispatch_mismatch(self):
        self.causes['dispatch_late'] = 2
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)

    def test_cancellation_not_expiry(self):
        self.core['expire_after'] = 3
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)

    def test_excess_accepted_is_not_an_extra_cancellation(self):
        self.core.update(accepted=12, cancel_before=1)
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)
        self.core.update(cancel_before=0, expire_before=1)
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)

    def test_public_rejection_is_not_a_transport_expiry(self):
        self.tx['source_owner']['records'][1].update(accepted=22, rejected=1)
        with self.assertRaises(ValueError):
            segment(self.tx, self.rx, 1)


class Contrast(unittest.TestCase):
    def test_reject_replay_and_changed_conditions(self):
        a = dict(control_sha256='a', boards={'A':dict(role=1, timing_policy={}, duration_ms=3000, uart_sha256='x')},
                 directions={'A-to-B':dict(totals=dict(consumed=100))}, original={'pass':False})
        b = copy.deepcopy(a)
        with self.assertRaises(ValueError):
            contrast(a,b)
        b['control_sha256'] = 'b'
        with self.assertRaises(ValueError):
            contrast(a,b)
        b['boards']['A'].update(uart_sha256='y', role=0)
        with self.assertRaises(ValueError):
            contrast(a,b)
        b['boards']['A'].update(role=1, timing_policy={'dispatch_grace_us':4000})
        with self.assertRaises(ValueError):
            contrast(a,b)
        b['boards']['A']['timing_policy'] = {}
        b['directions']['A-to-B']['totals']['consumed'] = 99
        result = contrast(a,b)
        self.assertEqual(result['candidate_minus_reference']['A-to-B']['consumed'], -1)
        self.assertFalse(result['reference']['original']['pass'])
        self.assertFalse(result['full_acceptance'])
        self.assertFalse(result['causal_claim'])


if __name__ == '__main__':
    unittest.main()
