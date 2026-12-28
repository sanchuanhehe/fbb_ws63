"""Offline synthetic two-START transport checks. No hardware or SDK required."""
import struct
import unittest

import tx_handoff as old
import tx_handoff_restart as tx


IDENTITY = (7, 1, 8, 0, 0x105, 0x99)
PATHS = dict(initialized=True, ready=True, conflicts=0, generation=7, connection=1,
             set=8, label=0, handle=0x105, group_handle=0x99)


def source(window, indices):
    start = 1_000_000 + window*4_000_000
    return dict(generation=7, conn=1, member=0x105, linked=1, stopped=1, fault=0,
                retired=window, source_begin=start, source_end=start+3_000_000,
                initial_credit=16, stop_credit=16, final_credit=16*window,
                accepted=len(indices), tx_indices=list(indices))


def marks(raw, offset, psns):
    for p in psns:
        w, i = divmod(p, 300)
        raw[offset+40*w+i//8] |= 1 << (i % 8)


def fixture(first=(0, 31, 32, 299), second=(0, 1, 288, 299)):
    windows = [source(0, first), source(1, second)]
    psns = list(first)+[300+i for i in second]
    n = len(psns)
    h, d = bytearray(400), bytearray(336)
    struct.pack_into('<20I', h, 0, 0x544c4350, 2, 400, *IDENTITY, n, 0, 0, 0, 0, 0, 0, n, n, 0, 0)
    struct.pack_into('<11I', d, 0, 0x44584350, 2, 336, *IDENTITY, n, n)
    for offset in (80, 160):
        marks(h, offset, psns)
    for offset in (96, 176, 256):
        marks(d, offset, psns)
    return {'tx-handoff': h, 'tx-dispatch': d, 'media-completions': credit(n, n, 1, 1)}, windows


def credit(total, events, first, last):
    raw = bytearray(160)
    struct.pack_into('<10I', raw, 0, 0x39434350, 1, 160, *IDENTITY, events)
    struct.pack_into('<4I', raw, 64, events, total, events, total)
    struct.pack_into('<3HB', raw, 96, 9, 3, 0x105, first)
    for off, count in ((104, first), (128, last)):
        struct.pack_into('<6I', raw, off, 7, count, 16-count, 0, 16, count)
    struct.pack_into('<2I', raw, 152, last, events)
    return raw


def order():
    raw = bytearray(76)
    struct.pack_into('<9I', raw, 0, 0x314f3441, 1, 76, *IDENTITY)
    struct.pack_into('<10H', raw, 36, 0, 1, 2, 31, 4, 5, 3, 1, 1, 0)
    struct.pack_into('<5I', raw, 56, 0, 7, 6, 0, 16)
    return raw


def assess(records, windows, **kw):
    return tx.observe_restart(records.__getitem__, PATHS, windows, **kw)


class RestartTransport(unittest.TestCase):
    def setUp(self):
        self.raw, self.windows = fixture()
        self.h, self.d = self.raw['tx-handoff'], self.raw['tx-dispatch']

    def test_full_600_and_independent_half_padding(self):
        raw, windows = fixture(range(300), range(300))
        raw['media-completions'] = credit(600, 76, 8, 4)
        r = assess(raw, windows)
        self.assertTrue(r['transport_complete'] and r['credit_snapshots'])
        self.assertEqual(r['tx_handoff']['returned_ok'], list(range(600)))
        self.assertEqual(r['tx_dispatch']['windows'][1]['returned_indices'], list(range(300)))
        self.assertEqual(r['media_completions']['accepted'], 600)
        self.assertIsNone(r['tx_first_order'])

    def test_sparse_and_first_order(self):
        r = assess(self.raw, self.windows, first_order=order())
        self.assertTrue(r['transport_complete'] and r['order_observed'])
        self.assertEqual(r['tx_handoff']['entered'], [0, 31, 32, 299, 300, 301, 588, 599])
        self.assertEqual(r['tx_handoff']['windows'][1]['sdk_indices'], [0, 1, 288, 299])
        self.assertIsNone(r['tx_first_order']['completion_psn'])
        bad = order()
        struct.pack_into('<H', bad, 42, 300)
        with self.assertRaises(ValueError):
            assess(self.raw, self.windows, first_order=bad)

    def test_frozen_v1_reader_is_not_used_for_v2_extents(self):
        for fn, args in ((old.decode_handoff, (self.h,)), (old.decode_dispatch, (self.d, {})),
                         (tx.decode_handoff, (bytes(240),)), (tx.decode_dispatch, (bytes(216), {}))):
            with self.assertRaises(ValueError):
                fn(*args)
        self.assertIsNone(tx.decode_handoff(bytes(400)))
        self.assertIsNone(tx.decode_dispatch(bytes(336), None))
        with self.assertRaises(ValueError):
            tx.decode_dispatch(self.d, dict(magic=0x544c4350, version=1, size=240))
        for raw in (self.d, self.h):
            raw[4] = 1
            with self.assertRaises(ValueError):
                assess(self.raw, self.windows)
            raw[4] = 2

    def test_padding_of_every_half_is_checked(self):
        for raw, start, n in ((self.h, 80, 8), (self.d, 96, 6)):
            for j in range(n):
                i = start+40*j+37
                raw[i] |= 16
                with self.subTest(offset=i), self.assertRaises(ValueError):
                    assess(self.raw, self.windows)
                raw[i] &= ~16

    def test_reset_headers_and_completion_ledger(self):
        for raw, i in ((self.h, 36), (self.h, 64), (self.h, 68), (self.d, 36), (self.d, 40)):
            raw[i] = 4
            with self.assertRaises(ValueError):
                assess(self.raw, self.windows)
            raw[i] = 8
        self.raw['media-completions'] = credit(4, 4, 1, 1)
        r = assess(self.raw, self.windows)
        self.assertEqual(r['tx_handoff']['ok_minus_event9'], 4)
        self.assertTrue(r['credit_snapshots'])
        self.assertFalse(r['transport_complete'] or r['media_completions']['balanced'])

    def test_reused_psn_block_does_not_prove_a_second_window(self):
        # A self-consistent single window and the same PSNs reused in the
        # other source must not become two observed local transfers.
        raw, _ = fixture(second=())
        a, _ = self.windows
        b = source(1, a['tx_indices'])
        r = assess(raw, [a, b])
        self.assertFalse(r['transport_complete'])
        self.assertEqual(r['tx_handoff']['sdk_missing'], [300, 331, 332, 599])
        self.assertEqual(r['tx_dispatch']['sdk_before_host'], [300, 331, 332, 599])
        self.assertEqual(r['tx_handoff']['windows'][1]['entered_indices'], [])
        self.assertEqual(r['media_completions']['accepted_minus_applied'], 4)
        # Replacing just event 9 with the expected total still cannot repair
        # a missing A4 ledger, even when all global credit reads are equal.
        raw['media-completions'] = credit(8, 8, 1, 1)
        r = assess(raw, [a, b])
        self.assertTrue(r['media_completions']['balanced'] and r['credit_snapshots'])
        self.assertEqual(r['tx_handoff']['ok_minus_event9'], -4)
        self.assertFalse(r['transport_complete'])

    def test_cumulative_balance_cannot_hide_an_impossible_stop_boundary(self):
        for events, first, last in ((1, 8, 8), (2, 5, 3), (3, 3, 3)):
            self.raw['media-completions'] = credit(8, events, first, last)
            r = assess(self.raw, self.windows)
            self.assertTrue(r['media_completions']['balanced'])
            self.assertFalse(r['tx_handoff']['checks']['split_possible'] or r['transport_complete'])
        self.raw['media-completions'] = credit(8, 2, 4, 4)
        self.assertTrue(assess(self.raw, self.windows)['transport_complete'])

    def test_crossed_owners_time_and_sdk_bitmap(self):
        a, b = self.windows
        for change in (dict(generation=8), dict(conn=True), dict(member=0x106), dict(linked=0),
                       dict(source_begin=a['source_end']), dict(source_begin=a['source_end']-1),
                       dict(source_end=b['source_begin']-1), dict(tx_indices=[0, 1, 288, 300]),
                       dict(tx_indices=[0, 1, 1, 299]), dict(tx_indices=[False, 1, 288, 299]),
                       dict(accepted=3), dict(stopped=2)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                assess(self.raw, (a, b | change))
        for data in self.raw.values():
            for i in range(12, 36, 4):
                data[i] ^= 1
                with self.subTest(i=i), self.assertRaises(ValueError):
                    assess(self.raw, self.windows)
                data[i] ^= 1

    def test_missing_evidence_preserves_local_records(self):
        a, b = self.windows
        for windows in ((None, b), (a, None), None, (a | dict(stopped=0), b),
                        (a | dict(retired=1), b), (a | dict(source_end=0), b),
                        (a, b | dict(stopped=0)), (a, b | dict(fault=1))):
            r = assess(self.raw, windows)
            self.assertFalse(r['transport_complete'])
            self.assertEqual(r['tx_handoff']['entered_count'], 8)
            self.assertEqual(r['media_completions']['raw_total'], 8)
        self.assertIsNone(assess(self.raw, (a, None))['media_completions']['accepted'])
        self.assertIsNone(assess(self.raw, (a, b | dict(retired=0)))['credit_snapshots'])
        self.assertFalse(assess(self.raw, (a, b | dict(final_credit=15)))['credit_snapshots'])
        self.raw['media-completions'] = bytes(160)
        self.assertFalse(assess(self.raw, self.windows)['transport_complete'])

    def test_new_psn_miss_and_stale_first_observation(self):
        self.h[36] = self.h[64] = self.h[68] = 7
        self.h[157] &= ~8
        self.h[237] &= ~8
        struct.pack_into('<7I', self.d, 68, 1, 599, 11, 0, 0, 16, 1)
        self.raw['media-completions'] = credit(7, 7, 1, 1)
        r = assess(self.raw, self.windows)
        self.assertFalse(r['transport_complete'])
        self.assertEqual(r['tx_handoff']['sdk_missing'], [599])
        self.assertEqual(r['tx_dispatch']['returned_without_a4'], [599])
        self.assertEqual(r['tx_dispatch']['first_observation']['psn'], 599)
        for i, value in ((68, 0), (72, 299), (72, 600), (76, 32), (92, 0)):
            old_value = struct.unpack_from('<I', self.d, i)[0]
            struct.pack_into('<I', self.d, i, value)
            with self.assertRaises(ValueError):
                assess(self.raw, self.windows)
            struct.pack_into('<I', self.d, i, old_value)

    def test_pending_and_error_do_not_become_success(self):
        self.d[333] &= ~8
        r = assess(self.raw, self.windows)
        self.assertEqual(r['tx_dispatch']['hci_without_return'], [599])
        self.assertFalse(r['transport_complete'])
        self.d[333] |= 8
        self.h[237] &= ~8
        self.h[317] |= 8
        self.h[72] = 19
        r = assess(self.raw, self.windows)
        self.assertEqual(r['tx_handoff']['sdk_nonzero'], [599])
        self.assertFalse(r['transport_complete'])
        self.h[237] |= 8
        with self.assertRaises(ValueError):
            assess(self.raw, self.windows)


if __name__ == '__main__':
    unittest.main()
