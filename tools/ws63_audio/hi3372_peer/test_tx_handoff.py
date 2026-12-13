import struct
import unittest

from media_evidence import media_completions
from tx_handoff import decode_handoff, source_tail


def ledger(entered=(0, 32, 299), ok=None, error=(), late=()):
    ok = set(entered) - set(error) if ok is None else ok
    raw = bytearray(240)
    struct.pack_into('<20I', raw, 0, 0x544c4350, 1, 240, 7, 1, 8, 0, 162, 0,
                     len(entered), 0, 0, 0, 0, 0, 0, len(entered), len(ok)+len(error),
                     0x80006001 if error else 0, len(late))
    for base, values in zip((80, 120, 160, 200), (entered, ok, error, late)):
        for i in values:
            raw[base+i//8] |= 1 << (i % 8)
    return raw


class LocalSourceExit(unittest.TestCase):
    def setUp(self):
        owner = dict(generation=7, conn=1, member=162)
        identity = dict(owner, set=8, slot=0)
        self.fg = dict(owner, linked=1, accepted=2, generated=3, expired=1, no_credit=0,
                       sdk_reject=1, last_sdk=0xfffffff6, fault=1, tx_indices=[0, 1],
                       source_begin=100, first_generated=110, last_generated=30100, source_end=30200)
        self.exit = dict(owner, observed_us=30230, authorized=0)
        self.trace = dict(identity=identity, complete=True, samples=dict(duplex_exit=self.exit))
        self.clock = dict(consistent=True, generation=7)
        paths = dict(initialized=True, ready=True, conflicts=0, generation=7, connection=1,
                     set=8, label=0, handle=162, group_handle=0)
        self.handoff = decode_handoff(ledger((0, 1)), paths, self.fg)

    def test_local_rejection_does_not_need_or_manufacture_a_member_return(self):
        result = source_tail(self.fg, self.handoff, self.trace, self.clock)
        self.assertEqual(result['skipped_before_generation'], [2])
        self.assertEqual(result['source_index'], 3)
        self.assertFalse(result['reached_sdk'])
        self.assertIsNone(self.handoff['ok_minus_event9'])
        self.assertFalse(self.handoff['complete'])

    def test_do_not_infer_an_index_across_ambiguous_counters_or_clocks(self):
        for change in (dict(last_generated=30099), dict(generated=4), dict(no_credit=1),
                       dict(sdk_reject=2), dict(last_sdk=0x80006003), dict(expired=300),
                       dict(tx_indices=[0, 3]), dict(generation=8)):
            with self.subTest(change=change):
                self.assertIsNone(source_tail(self.fg | change, self.handoff, self.trace, self.clock))

    def test_require_clean_local_evidence_from_one_member(self):
        for record, key, value in ((self.exit, 'authorized', 1), (self.exit, 'observed_us', 29999),
                                   (self.handoff, 'slot', 1), (self.handoff['checks'], 'clean', False),
                                   (self.clock, 'consistent', False), (self.trace, 'complete', False)):
            old = record[key]
            record[key] = value
            with self.subTest(key=key):
                self.assertIsNone(source_tail(self.fg, self.handoff, self.trace, self.clock))
            record[key] = old


class TransportHandoff(unittest.TestCase):
    def setUp(self):
        self.paths = dict(initialized=True, ready=True, conflicts=0, generation=7, connection=1,
                          set=8, label=0, handle=162, group_handle=0)
        self.fg = dict(generation=7, conn=1, member=162, accepted=3, linked=1, retired=0,
                       tx_indices=[0, 32, 299])

    def credits(self, count=3):
        # One batched member event. Decoded by the existing event-9 reader.
        raw = bytearray(160)
        struct.pack_into('<10I', raw, 0, 0x39434350, 1, 160, 7, 1, 8, 0, 162, 0, 1)
        struct.pack_into('<4I', raw, 64, 1, count, 1, count)
        struct.pack_into('<3HB', raw, 96, 9, 3, 162, count)
        for off in (104, 128):
            struct.pack_into('<6I', raw, off, 7, count, 16-count, 0, 16, count)
        struct.pack_into('<2I', raw, 152, count, 1)
        return media_completions(raw, self.paths, self.fg)

    def assess(self, raw, count=3):
        return decode_handoff(raw, self.paths, self.fg, self.credits(count))

    def test_sparse_ramp_and_batch(self):
        v = self.assess(ledger())
        self.assertTrue(v['complete'])
        self.assertEqual(v['entered'], [0, 32, 299])
        self.assertEqual(v['returned_ok'], v['entered'])
        self.assertEqual(v['ok_minus_event9'], 0)
        self.assertEqual(v['sdk_missing'], [])

    def test_source_ingress_and_return_are_distinct(self):
        v = self.assess(ledger(entered=(0, 299)), 2)
        self.assertEqual((v['sdk_missing'], v['ok_minus_event9']), ([32], 0))
        self.assertFalse(v['complete'])
        v = self.assess(ledger(entered=(0, 1, 299)))
        self.assertEqual((v['sdk_missing'], v['sdk_unexpected']), ([32], [1]))
        self.assertIsNone(v['ok_minus_event9'])
        v = self.assess(ledger(error=(0,)))
        self.assertEqual((v['sdk_nonzero'], v['first_error_rc']), ([0], 0x80006001))
        self.assertIsNone(v['ok_minus_event9'])
        v = self.assess(ledger(ok=(32, 299)))
        self.assertEqual(v['not_returned'], [0])
        self.assertIsNone(v['ok_minus_event9'])

    def test_no_psn_from_event_count(self):
        v = self.assess(ledger(), 2)
        self.assertFalse(v['complete'])
        self.assertEqual((v['ok_minus_event9'], v['sdk_missing'], v['not_returned']), (1, [], []))
        c = self.credits()
        c['checks']['clean'] = False
        v = decode_handoff(ledger(), self.paths, self.fg, c)
        self.assertIsNone(v['ok_minus_event9'])
        self.assertFalse(v['complete'])

    def test_ambiguous_trace_preserves_only_raw_psns(self):
        for off in (40, 44, 48, 52, 56, 60, None):
            raw = ledger(late=(299,) if off is None else ())
            if off is not None:
                raw[off] = 1
                if off <= 48:
                    raw[36] += 1
            v = self.assess(raw)
            self.assertFalse(v['complete'], off)
            self.assertEqual(v['entered'], self.fg['tx_indices'])
            for k in ('sdk_missing', 'sdk_unexpected', 'sdk_nonzero', 'ok_minus_event9'):
                self.assertIsNone(v[k], off)

    def test_decode_only_and_no_media(self):
        self.assertIsNone(decode_handoff(bytes(240)))
        for v in (decode_handoff(ledger()), decode_handoff(ledger(), self.paths, self.fg),
                  decode_handoff(ledger(), self.paths, None, self.credits())):
            self.assertFalse(v['complete'])
            self.assertIsNone(v['ok_minus_event9'])
        self.fg.update(accepted=0, tx_indices=[])
        self.assertFalse(self.assess(ledger(entered=()))['complete'])

    def test_wrong_identity_and_wire_format(self):
        for off in (*range(0, 40, 4), 64, 68, 72, 76, 119, 159, 199, 239):
            raw = ledger()
            raw[off] ^= 1
            with self.assertRaises(ValueError, msg=off):
                self.assess(raw)
        for raw in (bytes(239), bytes(241), ledger(entered=(300,)), ledger(late=(2,)),
                    ledger(ok=(0, 32), error=(32,)), ledger(ok=(0, 1))):
            with self.assertRaises(ValueError):
                decode_handoff(raw)
        for fg in (dict(self.fg, member=161), dict(self.fg, accepted=2),
                   dict(self.fg, tx_indices=[0, 32, 32])):
            with self.assertRaises(ValueError):
                decode_handoff(ledger(), self.paths, fg)
        with self.assertRaises(ValueError):
            decode_handoff(ledger(), self.paths, self.fg, dict(self.credits(), slot=1))


if __name__ == '__main__':
    unittest.main()
