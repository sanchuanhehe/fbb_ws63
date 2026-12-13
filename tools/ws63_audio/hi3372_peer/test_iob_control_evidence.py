"""Checks for the offline paired control-word observations. No board access."""
import unittest

from iob_control_evidence import (ARTIFACTS, CAPTURE, SDK, WINDOWS, getter_bit,
                                  read_code_windows, review, unpack_control)


class ControlWords(unittest.TestCase):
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
