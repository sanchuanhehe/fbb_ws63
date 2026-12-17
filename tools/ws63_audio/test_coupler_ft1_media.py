"""Synthetic media replay checks. No archived observations or device required."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import coupler_ft1_media as media
import test_coupler_ft1_interval as fixtures


class Media(unittest.TestCase):
    def test_seal_and_selected_file(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(media.stage, 'TRIAL', root))
        original, seal = root/'plan.json', root/'SHA256SUMS'
        original.write_text('{}')
        digest = media.ft.sha(original)
        self.enterContext(patch.object(media, 'PLAN', digest))
        seal.write_text(digest+'  ./plan.json\n')
        with self.assertRaisesRegex(ValueError, 'unsealed'):
            media.Archive()
        self.enterContext(patch.object(media, 'SEAL', media.ft.sha(seal)))
        self.assertEqual(media.Archive().row('plan.json'), {})
        original.write_text('[]')
        with self.assertRaisesRegex(ValueError, 'changed file'):
            media.Archive().row('plan.json')
        renamed = original.rename(root/'copy')
        original.symlink_to(renamed)
        with self.assertRaisesRegex(ValueError, 'unbound file'):
            media.Archive().file('plan.json')
        seal.write_text(seal.read_text()+digest+'  plan.json\n')
        with patch.object(media, 'SEAL', media.ft.sha(seal)), self.assertRaisesRegex(ValueError, 'duplicate'):
            media.Archive()

    def fixture(self, **kwargs):
        f = fixtures.Interval()
        self.addCleanup(f.doCleanups)
        f.setUp()
        main, channels = f.fixture(**kwargs)
        return main, channels, f.ident, f.table

    def test_whole_failure_retained_after_time_bound(self):
        main, channels, ident, table = self.fixture()
        # Deliberately shorten the event table. Never extend it to include the last view.
        report = media.analyze(main, channels, ident, table[:3])
        self.assertEqual((report['positions'], report['prefix_count']), (4, 3))
        self.assertEqual(report['outside_scans'], [main['packets'][-1]['start']])
        for result in report['models'].values():
            self.assertFalse(result['whole_fits'] or result['whole_gap_fit'])
            self.assertEqual(result['prefix_policies'], ['hold'])
        self.assertEqual([r['event'] for r in report['conditional_slots']], [0, 1, 2])
        self.assertNotIn(main['packets'][0]['opaque_sha256'], json.dumps(report))

    def test_alias_or_endpoint_disagreement_blocks_assignment(self):
        for skew in (0, 2000):
            main, channels, ident, table = self.fixture(skew=skew)
            if not skew:
                for e in table:
                    e['g_rf']['alias'] = 26
            report = media.analyze(main, channels, ident, table)
            self.assertEqual(report['models']['early_direct']['prefix_policies'], ['hold'])
            self.assertEqual(report['conditional_slots'], [])

    def test_latest_first_phase_and_inclusive_boundary(self):
        model = {'a': [dict(seed=64, mhz=2428, nominal_us=0), dict(seed=64, mhz=2444, nominal_us=10000)]}
        first = [dict(start=s, seed=64, centre_mhz=2444) for s in (100, 101)]
        upper = 101+160000+2000
        self.assertEqual(media.limit([first, [dict(start=upper)]], model)['upper_scan_inclusive'], upper)
        with self.assertRaisesRegex(ValueError, 'straddles'):
            media.limit([first, [dict(start=upper), dict(start=upper+1)]], model)

    def test_first_local_rx_never_selects_role_or_validates_mic(self):
        slot = dict(event=3, role='G', gap_slot=True, held_out=True, scans=[123], bin_mhz=2444)
        view = dict(start=123, channel=1, centre_mhz=2444, rail_words=0, header28=0, length=324,
                    crc24=dict(installed=True, b0=False), status='crc24', reserved=0, empty=0)
        first = dict(event=3, length=324, signature=0x8010)
        mapped = dict(rx_edge=dict(rows=[dict(event=3, status=0x80d0, control=0)]),
                      rx_stamps=dict(rows=[dict(event=3, rx_timestamp_valid=False)]))
        for wrong in (dict(role='T'), dict(gap_slot=False), dict(held_out=False), dict(event=4)):
            self.assertIsNone(media.compare_first([slot | wrong], [view], first, mapped))
        row = media.compare_first([slot], [view], first, mapped)
        self.assertTrue(row['low_control_agrees'] and row['length_agrees'])
        self.assertFalse(row['hardware_join'] or row['t_timestamp_valid'])
        self.assertIsNone(row['mic_verified'])
        changed = media.compare_first([slot], [view | dict(length=325, header28=1)], first, mapped)
        self.assertFalse(changed['length_agrees'] or changed['low_control_agrees'])

    def test_b0_only_never_qualifies(self):
        other = dict(status='crc24', crc24=dict(installed=False, b0=True))
        report = media.histogram([other])
        self.assertEqual(report['b0_crc_passes'], 1)
        self.assertFalse(report['installed_lengths'])


if __name__ == '__main__':
    unittest.main()
