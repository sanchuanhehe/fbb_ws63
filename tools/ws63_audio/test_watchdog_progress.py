import unittest
from unittest.mock import patch
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cpup_progress
from watchdog_progress import (PROGRESS, WORDS, capture, capture_plan, elapsed, irq_total_observations,
                               read_observation, sample_commands)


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

    def test_capture_reports_cpup_after_successful_transport(self):
        raw = '\n'.join(('CODE_BEGIN=running',row(0,100,110),
                         'CPUP_POINT 0|110|117|0|1000|1100|12|2|0|0|0x0 0x2 0x0 0x14 0x0 0x4e',
                         'CODE_END=running')) + '\n'

        def read_adapter(command, *, stdout, **kwargs):
            stdout.write(raw.encode())
            return subprocess.CompletedProcess(command, 0)

        with TemporaryDirectory() as folder:
            root = Path(folder)
            out = root/'artifacts'/'observed'
            out.parent.mkdir()
            with patch('watchdog_progress.ROOT',root), \
                 patch('watchdog_progress.capture_plan',return_value=('fixture',{},[])), \
                 patch('watchdog_progress.ap1_read_command',return_value=['adapter-fixture']), \
                 patch('watchdog_progress.subprocess.run',side_effect=read_adapter):
                result=capture('23121301',Path('fixture'),out,1,250,cpup=True)
        self.assertTrue(result['complete'])
        points=result['cpup']['intervals']
        self.assertEqual(len(points),1)
        self.assertTrue(points[0]['valid'])
        self.assertEqual(points[0]['task_cycles'],{2:2,11:20,12:78})

    def test_scheduler_requires_audited_task_layout_and_cpup(self):
        sizes = PROGRESS | cpup_progress.SYMBOL_SIZES | cpup_progress.SCHEDULER_SYMBOL_SIZES
        symbols = {name: (0xa20000 + i * 4096, size // 4) for i, (name, size) in enumerate(sizes.items())}
        build = Path('fixture')
        with self.assertRaisesRegex(ValueError, 'requires CPUP'):
            capture_plan(build, 8, 250, scheduler=True)
        cpup_only = next(iter(cpup_progress.AUDITED_ELFS - cpup_progress.AUDITED_SCHEDULER_ELFS))
        with patch('watchdog_progress.pinned_symbols', return_value=(cpup_only, symbols)):
            with self.assertRaisesRegex(ValueError, 'scheduler layout'):
                capture_plan(build, 8, 250, cpup=True, scheduler=True)
        audited = next(iter(cpup_progress.AUDITED_SCHEDULER_ELFS))
        with patch('watchdog_progress.pinned_symbols', return_value=(audited, symbols)):
            reads = '\n'.join(capture_plan(build, 8, 250, cpup=True, scheduler=True)[2])
        self.assertIn('selected TCB outside live task table', reads)
        self.assertIn('scheduler state changed', reads)
        self.assertIn('SCHED_POINT', reads)
        self.assertIn('CPUP_POINT', reads)

    def test_scheduler_keeps_gaps_and_rejects_incoherent_samples(self):
        raw = '\n'.join((
            row(0, 0xffffffe0, 0xfffffff0),
            'SCHED_POINT 0|0xfffffff8|0x7|0x2|0xb|0x100001|0x1|0x1f0004 0xa0010 0xb0004 0xa0010',
            row(1, 30, 32), row(2, 33, 34), row(3, 34, 35), row(4, 35, 36),
            'SCHED_GAP 4|scheduler state changed'))
        anchors = read_observation(raw)['samples']
        report = cpup_progress.scheduler_observations(raw, anchors)
        point, = report['points']
        self.assertTrue(point['valid'])
        self.assertEqual((point['read_ticks'], point['highest_ready_priority'], point['irq_nesting']), (15, 11, 1))
        self.assertEqual(point['states']['relay'], dict(status=16, priority=10, flags=['running']))
        self.assertEqual(report['gaps'], [dict(index=4, error='scheduler state changed')])
        torn = raw.replace('0xb0004 0xa0010', '0xb0004 0xa0004')
        self.assertFalse(cpup_progress.scheduler_observations(torn, anchors)['points'][0]['valid'])
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            cpup_progress.scheduler_observations(raw + '\nSCHED_GAP 0|duplicate', anchors)

    def test_irq_totals_records_are_bounded_and_require_a_built_in_record(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            manifest = path/'manifest.json'
            manifest.write_text('{"pcm_runtime_irq_totals_version": true}')
            with self.assertRaisesRegex(ValueError, 'built-in cumulative'):
                capture_plan(path, 8, 250, irq_totals=True)
            manifest.write_text('{"pcm_runtime_irq_totals_version": 1}')
            symbols = {name: (0xa20000 + i * 64, size//4) for i, (name, size) in enumerate(PROGRESS.items())}
            symbols['irq_runtime_progress'] = (0xa21300, 8)
            with patch('watchdog_progress.pinned_symbols', return_value=('fixture', symbols)):
                reads = '\n'.join(capture_plan(path, 8, 250, irq_totals=True)[2])
            self.assertIn('read_memory 0xa21300 32 8', reads)
            self.assertIn('IRQ_TOTAL_POINT', reads)
            self.assertNotIn('CPUP_POINT', reads)
            manifest.write_text('{"pcm_runtime_irq_totals_version": 2}')
            symbols['irq_runtime_progress'] = (0xa21300, 9)
            with patch('watchdog_progress.pinned_symbols', return_value=('fixture', symbols)) as reader:
                reads = '\n'.join(capture_plan(path, 8, 250, irq_totals=True)[2])
            self.assertIn('read_memory 0xa21300 32 9', reads)
            self.assertEqual(reader.call_args.kwargs['extra_sizes']['irq_runtime_progress'], 36)

    def test_irq_totals_distinguish_coherent_wrap_and_missing_samples(self):
        raw = ('IRQ_TOTAL_POINT 0|0xfffffff0|0x6|0xfffffffe 0x1 0xfffffffe 0x1 0x9 0xffffffff 0x4 0x6\n'
               'IRQ_TOTAL_GAP 4|IRQ totals changed\n'
               'IRQ_TOTAL_POINT 8|0x10|0x18|0x2 0x1 0x1 0x0 0xf 0x9 0x3 0x2')
        anchors = [dict(index=i, after=after) for i, after in ((0, 0xfffffff0), (4, 12), (8, 16), (12, 50))]
        evidence = irq_total_observations(raw, anchors)
        self.assertEqual(evidence['missing'], [12])
        self.assertEqual(evidence['gaps'], [dict(index=4, error='IRQ totals changed')])
        self.assertEqual([p['valid'] for p in evidence['points']], [True, False])
        self.assertEqual(evidence['points'][0]['read_ticks'], 22)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            irq_total_observations(raw + '\nIRQ_TOTAL_GAP 0|duplicate', anchors)

    def test_irq_total_publication_retains_its_own_rtc_across_reader_samples(self):
        raw = ('IRQ_TOTAL_POINT 0|0xfffffff0|0x6|0x2 0x1 0x11 0x0 0x19 0x10 0x4 0x5 0xffffffed\n'
               'IRQ_TOTAL_POINT 4|0x3a|0x3d|0x2 0x1 0x11 0x0 0x19 0x10 0x4 0x5 0xffffffed')
        anchors = [dict(index=0, after=0xfffffff0), dict(index=4, after=0x3a)]
        evidence = irq_total_observations(raw, anchors)
        self.assertTrue(all(p['valid'] for p in evidence['points']))
        self.assertEqual([p['publish_age_ticks'] for p in evidence['points']], [25, 80])
        future = raw.replace('0xffffffed', '0x100')
        self.assertFalse(any(p['valid'] for p in irq_total_observations(future, anchors)['points']))


if __name__ == '__main__':
    unittest.main()
