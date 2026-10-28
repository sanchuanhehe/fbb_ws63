"""Resource audit counterexamples; no serial ports opened."""
import copy
import unittest
from analyze_resources import analyze
from resource_campaign import parse_snapshot


class ResourceAuditTests(unittest.TestCase):
    def setUp(self):
        fields = dict(clock_us=1, connected=0, buffers=6, txpd=12, seds=0, events=0,
                      heap_status=0, heap_used=100, heap_free=1000, heap_nodes=10,
                      rx_used=0, rx_queued=0, rx_delivered=0, rx_released=0)
        self.raw = b'[AUDIT] RESOURCE ' + ' '.join(f'{k}={v}' for k, v in fields.items()).encode() + b'\r\n'
        self.record = dict(completed=True, requested_rounds=3, snapshots=[
            dict(stage=f'acb-{i}-settled', boards={sn: fields.copy() for sn in ('23121301', '23121305')})
            for i in range(3)])
        self.record['snapshots'].append(dict(stage='final-idle-10s',
            boards={sn: fields.copy() for sn in ('23121301', '23121305')}))

    def test_fresh_complete_snapshot(self):
        self.assertEqual(parse_snapshot(self.raw)['txpd'], 12)
        for raw in (b'', self.raw+self.raw, self.raw.replace(b'heap_status=0', b'heap_status=1'),
                    self.raw.replace(b'txpd=12 ', b'')):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError): parse_snapshot(raw)

    def test_stability_is_not_implicit_in_completion(self):
        self.assertTrue(analyze(self.record)['post_first_round_stable'])
        for key, value in (('txpd', 11), ('heap_used', 101), ('events', 1), ('rx_used', 1)):
            altered = copy.deepcopy(self.record)
            altered['snapshots'][2]['boards']['23121301'][key] = value
            self.assertFalse(analyze(altered)['post_first_round_stable'])

    def test_incomplete_and_missing_rounds(self):
        self.record['completed'] = False
        self.assertFalse(analyze(self.record)['post_first_round_stable'])
        self.record['completed'] = True; self.record['snapshots'].pop(1)
        self.assertFalse(analyze(self.record)['post_first_round_stable'])

    def test_delayed_growth_is_not_ignored(self):
        self.record['snapshots'][-1]['boards']['23121301']['heap_used'] += 1
        self.assertFalse(analyze(self.record)['post_first_round_stable'])

    def test_release_requires_actual_reclamation(self):
        record = copy.deepcopy(self.record)
        record['mode'] = 'release-announcement'
        record['snapshots'] = [record['snapshots'][0], record['snapshots'][-1]]
        for before in record['snapshots'][0]['boards'].values():
            before.update(txpd=9, seds=1, events=1, heap_used=120)
        result = analyze(record)
        self.assertTrue(result['release_observed'])
        self.assertFalse(result['post_first_round_stable'])
        record['snapshots'][-1]['boards']['23121305']['events'] = 1
        self.assertFalse(analyze(record)['release_observed'])


if __name__ == '__main__': unittest.main()
