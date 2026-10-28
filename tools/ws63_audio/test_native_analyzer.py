"""Fail closed on native ownership errors even when legacy counters look good."""
import unittest
from analyze_native_rx import native_checks


class NativeAuditTests(unittest.TestCase):
    def setUp(self):
        self.raw = (b'[NATIVE] RX attach=0 id=1\n'
                    b'[NATIVE] RX detach=0 queued=240 delivered=240 overflow=0 invalid=0 '
                    b'released=240 quarantined=0 used=0 high=1\n')
        self.app = dict(frames=[dict(valid=True, generation=7)], received=[1], missing=[],
                        duplicates=0, reorder=0, invalid=0, lifecycle=True,
                        diagnostics_disabled=True, diagnostic_payloads_absent=True)

    def test_current_callbacks_and_cumulative_counters(self):
        self.assertTrue(native_checks(self.raw, self.app, 7)['callback_ownership_pass'])

    def test_native_failure_not_hidden_by_legacy_success(self):
        for before, after in ((b'used=0', b'used=1'), (b'released=240', b'released=239'),
                              (b'detach=0', b'detach=-1'), (b'quarantined=0', b'quarantined=1'),
                              (b'overflow=0', b'overflow=1'), (b'high=1', b'high=13')):
            with self.subTest(after=after):
                self.assertFalse(native_checks(self.raw.replace(before, after), self.app, 7)['callback_ownership_pass'])

    def test_missing_duplicate_native_summary(self):
        for raw in (b'', self.raw + self.raw):
            self.assertFalse(native_checks(raw, self.app, 7)['callback_ownership_pass'])

    def test_stale_generation_and_invalid_application(self):
        self.assertFalse(native_checks(self.raw, self.app, 8)['callback_ownership_pass'])
        self.app['frames'][0]['valid'] = False
        self.assertFalse(native_checks(self.raw, self.app, 7)['callback_ownership_pass'])


if __name__ == '__main__':
    unittest.main()
