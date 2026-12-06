import unittest

from host_deadline_evidence import observations, read_commands


class HostDeadlineEvidenceTest(unittest.TestCase):
    def test_samples_separate_resets_and_inconsistent_counts(self):
        watchdog = dict(samples=[dict(index=i) for i in (0, 4, 8, 9, 12, 16, 20)],
                        history_wdt_rises=[9], rtc_backwards=[9])
        raw = '\n'.join(('HOST_TIMER_POINT 0|0x8 0x2 0x3',
                         'HOST_TIMER_POINT 4|0xa 0x4 0x3',
                         'HOST_TIMER_POINT 8|0xb 0x6 0x6',
                         'HOST_TIMER_POINT 12|0x0 0x0 0x0',
                         'HOST_TIMER_GAP 16|changed'))
        result = observations(raw, watchdog)
        self.assertEqual([(row['boot_epoch'], row['signals']) for row in result['points']], [(0,8), (0,10), (1,0)])
        self.assertEqual([row['index'] for row in result['gaps']], [8, 16])
        self.assertEqual(result['missing'], [20])
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            observations(raw+'\nHOST_TIMER_POINT 12|0x0 0x0 0x0', watchdog)

    def test_read_sequence_is_bounded(self):
        script = '\n'.join(read_commands(0xa10000))
        self.assertEqual(script.count('read_memory 0xa10000 32 3'), 2)
        self.assertIn('$i % 4 == 0', script)
        self.assertNotIn('halt', script)
        self.assertNotIn('write_memory', script)
