"""Checks for the offline paired control-word observations. No board access."""
import copy
import json
import unittest

from iob_control_evidence import (ARTIFACTS, CAPTURE, LEAD_MANIFEST, SDK, START_MANIFESTS, WINDOWS,
                                  checked_read, failure_order, getter_bit, lead_report, read_code_windows, review,
                                  schedule_position, timing_controls, unpack_control)


class ControlWords(unittest.TestCase):
    @unittest.skipUnless(SDK.is_dir() and (ARTIFACTS/CAPTURE/'session.log').exists() and
                         all((ARTIFACTS/n/'SHA256SUMS').exists() for n in LEAD_MANIFEST),
                         'local RX_LEAD receipt and signed SDK')
    def test_rx_lead_first_error_outside_head_and_missing_handoff(self):
        row, = review(lead=True)['observations']
        start = row['start']
        self.assertEqual(start['t_load_events'], [13,14,15,16])
        self.assertTrue(start['all_heads_selected'])
        self.assertEqual((start['t_first_nonzero_error'], start['first_raw'],
                          start['first_base_read']['stable_raw']), (48,0x80d0,48))
        self.assertEqual(start['first_load_length'], 0)
        self.assertEqual(start['g_last_clean_if_continuous'], dict(event=11, phase_ticks=12))
        self.assertFalse(start['same_last_clean_ordinal_if_continuous'])
        self.assertIsNone(row['packet_binding'])
        self.assertIsNone(row['mic_valid'])
        g = row['endpoints']['g']
        self.assertEqual((g['accepted'],g['a4_ok'],g['a4_missing'],g['event9_packets']), (96,95,[95],95))
        self.assertFalse(g['credit_live'] or g['retired'] or g['group_list_empty'])
        self.assertEqual(row['endpoints']['t']['unconfirmed'],98)
        self.assertEqual(row['t_failure_order']['live_minus_stop_us'],202951)
        uart = (ARTIFACTS/row['trial']/'observe/23121309.uart.bin').read_bytes()
        with self.assertRaises(ValueError):
            failure_order(uart, row['t'] | dict(child=9))
        with self.assertRaises(ValueError):
            failure_order(uart+uart, row['t'])
        recorded = json.loads((ARTIFACTS/row['trial']/'tx-selection.json').read_bytes())
        for key, attr, value in [('rx_lead','observed',recorded['fangge']['first_generated']+1),
                                 ('tx_selection','epoch',2), ('tx_handoff','sdk_missing',[]),
                                 ('credit_tail','consistent',False), ('fault_owners','same_member',False)]:
            bad = copy.deepcopy(recorded)
            bad[key][attr] = value
            with self.subTest(attr=attr), self.assertRaises(ValueError):
                lead_report(bad, row['g'], row['t'], start)

    def test_getter(self):
        self.assertEqual(getter_bit(bytes.fromhex('4831135535488280')), 11)
        self.assertEqual(getter_bit(bytes.fromhex('4831135525488280')), 10)
        for code in ('0831135535488280', '4831135585488280', '4831135535480080'):
            with self.assertRaises(ValueError):
                getter_bit(bytes.fromhex(code))

    @staticmethod
    def example(ctrl):
        owner = dict(env='0x12000', group='0x13000', event=7)
        member = dict(event=7, event_end=9, reference=53, reference_end=53, h=0)
        timing = dict(sed180_low9=13, sed26=26, sed100=26, sync_word=0x12345678)
        words = [3, 0x3778, 0x12000, 0x13000, 65536, 2, 2048, 0x12000] + [0]*40
        words[40:] = words[:8]
        words[8:10] = [7, 53]
        words[22:29] = [13, 26 << 16, 26, 0x56780000 | ctrl, 0xcafe1234, 53, 9]
        return words, owner, member, timing

    def test_no_assumed_mic(self):
        for ctrl, tx, rx in ((0x2342, False, False), (0x2b42, True, False),
                             (0x2742, False, True), (0x2f42, True, True)):
            row = unpack_control(*self.example(ctrl))
            self.assertEqual((row['tx_mic_enabled'], row['rx_mic_enabled']), (tx, rx))
            self.assertEqual(row['crc_low16'], 0xcafe)
            self.assertEqual(row['event_bracket'], [7, 9])

    def test_truncation_wrong_owner_or_offset(self):
        words, *fields = self.example(0x2f42)
        with self.assertRaises(ValueError):
            unpack_control(words[:-1], *fields)
        for index in (1, 2, 8, 9, 22, 24, 26, 27, 28, 42, 47):
            changed = words.copy()
            changed[index] ^= 1
            with self.subTest(index=index), self.assertRaises(ValueError):
                unpack_control(changed, *fields)
        words[25], words[26] = words[26], words[25]
        with self.assertRaises(ValueError):
            unpack_control(words, *fields)

    def test_group_position_only_inside_session(self):
        self.assertEqual(schedule_position(48840, 49572, 80, 135), dict(event=9, phase_ticks=12))
        self.assertEqual(schedule_position((1 << 30)-10, 71, 80, 2), dict(event=1, phase_ticks=1))
        for values in ((10, 9, 80, 100), (10, 90, 80, 1), (10, 10, 80, 0),
                       (0, 1 << 30, 10, 1), (1 << 30, 0, 10, 1), (0, 1, 0, 1),
                       (0, 1, 1, 1 << 29)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                schedule_position(*values)

    def test_short_fields_preserve_brackets_and_raw_checks(self):
        words, owner, member, timing = self.example(0x2f42)
        owner.update(parent_raw='00'*10, child_raw='00'*10)
        member.update(nonempty=0, bit0=0, bit5=0, other=0, clean=1, last_length=0, route=0)
        timing.update(schedule124=640, last_clean136=12)
        words[12], words[18], words[19] = 1, 640, 12
        bracket = dict(events=[9, 9, 10], control=0x2f42, nonempty=0, bit0=3, clean=1,
                       control_single_counter=True, schedule_single_counter=False,
                       schedule124=720, last_clean136=12, last_length=0)
        words[29:29] = [0x2f42, 3 << 16, 1, 9, 720, 12, 0, 10]
        self.assertEqual(checked_read(words, owner, member, timing, bracket)['short'], bracket)
        for i in (10, 12, 13, 18, 19, *range(29, 37), 37, 41, 48, 55):
            bad = words.copy()
            bad[i] ^= 1
            with self.subTest(i=i), self.assertRaises(ValueError):
                checked_read(bad, owner, member, timing, bracket)
        with self.assertRaises(ValueError):
            checked_read(words, owner, member, timing)

    @unittest.skipUnless(SDK.is_dir() and (ARTIFACTS/CAPTURE/'session.log').exists() and
                         all((ARTIFACTS/n/'SHA256SUMS').exists() for n in START_MANIFESTS),
                         'local signed SDK and three sealed observations')
    def test_start_edges_from_three_independent_installations(self):
        result = review(edges=True)
        self.assertEqual(result['version'], 2)
        x = [o['start'] for o in result['observations']]
        self.assertEqual([r['t_first_nonzero_error'] for r in x], [10, 11, 10])
        self.assertEqual([r['t_first_bit6_in_head'] for r in x], [13, 14, 13])
        self.assertEqual([r['t_first_programmed'] for r in x], [13, 14, 13])
        self.assertEqual([r['g_last_clean_if_continuous']['event'] for r in x], [9, 10, 9])
        self.assertTrue(all(r['same_last_clean_ordinal_if_continuous'] and
                            r['g_last_clean_if_continuous']['phase_ticks'] == 12 and
                            r['rf_match'] is None for r in x))
        self.assertEqual([r['short_schedule_same_counter'] for r in x[-1]['g_rows']], [True, False])
        self.assertEqual([v['live_minus_stop_us'] for v in timing_controls().values()],
                         [195894, 196957, 203093])

    @unittest.skipUnless((ARTIFACTS/CAPTURE/'session.log').exists(), 'local G code record not installed')
    def test_requires_exact_code_and_running_cores(self):
        log = (ARTIFACTS/CAPTURE/'session.log').read_text()
        read_code_windows(log, 'CTRL', WINDOWS)
        for tag in ('40993284', 'OFFSET_TRACE cleanup=running', 'CTRL_MCPU_AFTER', 'CTRL_ROM_OK'):
            with self.assertRaises(ValueError):
                read_code_windows(log.replace(tag, ''), 'CTRL', WINDOWS)

    @unittest.skipUnless((ARTIFACTS/CAPTURE/'session.log').exists() and SDK.is_dir(), 'local SDK and trials')
    def test_local_samples_still_not_packets(self):
        samples = review()['observations']
        self.assertEqual(len(samples), 2)
        for row in samples:
            self.assertTrue(row['both_enabled_all_reads'])
            self.assertTrue(row['errors'])
            self.assertFalse(row['atomic'])
            self.assertIsNone(row['packet_binding'])
            self.assertIsNone(row['mic_valid'])
            self.assertEqual([r['sed4'] for r in row['observed']], [0x2f42, 0x2f42])
            self.assertTrue(all(r['matches_t_crc_low16'] for r in row['observed']))
