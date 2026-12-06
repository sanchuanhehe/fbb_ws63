import unittest

from cpup_progress import SYMBOL_SIZES, observations, read_commands as cpup_commands


def point(before=20, after=30, start=100, end=200, deltas=((0xfffffff0, 5),)):
    entries = (*deltas, *((0, 0),) * (3 - len(deltas)))
    data = ' '.join(hex(value) for pair in entries for value in pair)
    return f'CPUP_POINT 4|{before}|{after}|1|{start}|{end}|12|2|0|0|{data}'


class CpupProgressTest(unittest.TestCase):
    def setUp(self):
        self.watchdog = [{'index': 4, 'after': 20, 'history': 24, 'raw_masked': (0, 0), 'idle_feed_age_ticks': 500}]

    def test_completed_history_interval_keeps_task_cycle_wrap(self):
        interval, = observations(point(), self.watchdog)['intervals']
        self.assertTrue(interval['valid'])
        self.assertEqual(interval['task_cycles'][2], 21)
        self.assertEqual(interval['idle_task'], 2)

    def test_torn_missing_or_unfilled_interval_cannot_report_cpu_usage(self):
        for text in (point(before=19), point(after=8500), point(start=0), point(deltas=((42, 4),))):
            with self.subTest(text=text):
                interval, = observations(text, self.watchdog)['intervals']
                self.assertIsNone(interval['task_cycles'])
        gap, = observations('CPUP_GAP 4|pointer changed', self.watchdog)['gaps']
        self.assertEqual(gap['index'], 4)

    def test_reads_only_bounded_kernel_data_and_preserves_both_ring_witnesses(self):
        symbols = {name: (0xa10000 + idx * 0x80, size) for idx, (name, size) in enumerate(SYMBOL_SIZES.items())}
        text = '\n'.join(cpup_commands(symbols))
        self.assertEqual(text.count('read_memory 0xa10080 16 1'), 2)
        self.assertEqual(text.count('read_memory 0xa10000 32 1'), 2)
        self.assertIn('$ptr + 1792 > 0xa85f00', text)
        self.assertIn('foreach task [list $idle 11 12]', text)
        self.assertNotIn('write_memory', text)


if __name__ == '__main__':
    unittest.main()
