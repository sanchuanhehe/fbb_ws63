import unittest
from unittest.mock import patch
from pathlib import Path

import cpup_progress
from watchdog_progress import PROGRESS, WORDS, capture_plan, elapsed, read_observation, sample_commands


def row(index, before, after, *, history=0, feed=(0, 0), nmi=0):
    fields = {name: (0,) * count for name, count in WORDS.items()}
    fields.update(before=(before,), after=(after,), history=(history,), idle_feed=feed, evidence=(0,) * 9+(nmi,))
    return f'WDT_SAMPLE {index}|{1000 + index * 250}|' + '|'.join(
        ' '.join(hex(word) for word in words) for words in fields.values())


class WatchdogProgressTest(unittest.TestCase):
    def test_inaccessible_reads_are_gaps_and_reset_history_stays_separate(self):
        raw = '\n'.join(('CODE_BEGIN=running', row(0, 900, 910, feed=(850, 7)),
                         'WDT_GAP 1|1250|transport read failed',
                         row(2, 20, 30, history=1, feed=(25, 2), nmi=1), 'CODE_END=running'))
        result = read_observation(raw)
        self.assertTrue(result['cpu_running'])
        self.assertEqual(result['gaps'][0]['index'], 1)
        self.assertEqual(result['rtc_backwards'], [2])
        self.assertEqual(result['history_wdt_rises'], [2])
        self.assertEqual(result['nmi_entries'], [2])
        self.assertEqual([item['idle_feed_age_ticks'] for item in result['samples']], [60, 5])

    def test_rtc_wrap_is_forward_but_torn_and_uninitialized_samples_have_no_age(self):
        self.assertEqual(elapsed(3, 0xffffffff), 4)
        raw = '\n'.join((row(0, 0xffffffe0, 0xfffffff0), row(1, 2, 7, feed=(8, 1))))
        result = read_observation(raw)
        self.assertEqual(result['rtc_backwards'], [])
        self.assertEqual([item['idle_feed_age_ticks'] for item in result['samples']], [None, None])

    def test_rejects_a_missing_gap_marker_or_sample(self):
        with self.assertRaises(ValueError):
            read_observation(row(1, 10, 20))

    def test_batch_is_bounded_and_never_reads_the_watchdog_clear_or_latch(self):
        addresses = {name: (0xa20000+i*0x40, size//4) for i, (name, size) in enumerate(PROGRESS.items())}
        commands = '\n'.join(sample_commands(addresses, 360, 250))
        for address in ('0x4000600c', '0x40006014', '0x40006028', '0x400000a4'):
            self.assertNotIn(address, commands)
        for limit in ((401, 250), (360, 300), (8, 199)):
            with self.assertRaises(ValueError):
                sample_commands(addresses, *limit)

    def test_capture_preflight_requires_exact_cpup_layout_and_sample_budget(self):
        sizes = PROGRESS | cpup_progress.SYMBOL_SIZES
        symbols = {name: (0xa20000 + i * 128, size // 4) for i, (name, size) in enumerate(sizes.items())}
        build = Path('fixture')
        audited = sorted(cpup_progress.AUDITED_ELFS)[0]
        with patch('watchdog_progress.pinned_symbols', return_value=('different-elf', symbols)):
            with self.assertRaisesRegex(ValueError, 'CPUP layout'):
                capture_plan(build, 360, 250, cpup=True)
        with patch('watchdog_progress.pinned_symbols', return_value=(audited, symbols)) as reader:
            digest, validated, reads = capture_plan(build, 360, 250, cpup=True)
            self.assertEqual((digest, validated), (audited, symbols))
            reader.assert_called_with(build, extra_sizes=cpup_progress.SYMBOL_SIZES)
            self.assertTrue(any('CPUP_POINT' in row for row in reads))
            with self.assertRaisesRegex(ValueError, 'observation budget'):
                capture_plan(build, 360, 300, cpup=True)


if __name__ == '__main__':
    unittest.main()
