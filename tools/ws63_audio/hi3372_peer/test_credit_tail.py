"""Offline event-9 and DOWN order fixtures for the FangGe Host observer."""
import copy
import struct
import unittest

from credit_tail import decode_tail
from media_evidence import media_completions


LIVE = 1 | 2 | 4 | 32 | 64
CLEARED = 1 | 8 | 32 | 128


def fixture(phase='before'):
    # Two member events return 2 and 1 credits. Only a live read can
    # contribute to media_completions. DOWN can land inside the second call.
    identity = (7, 1, 8, 0, 0xa2, 0)
    paths = dict(initialized=True, generation=7, connection=1, set=8, label=0,
                 handle=0xa2, group_handle=0)
    fg = dict(generation=7, conn=1, member=0xa2, accepted=3, linked=1, retired=0)
    raw = bytearray(160)
    struct.pack_into('<10I', raw, 0, 0x39434350, 1, 160, *identity, 2)
    paired = int(phase == 'after')
    struct.pack_into('<6I', raw, 56, 1-paired, 0, 2, 3, 1+paired, 2+paired)
    struct.pack_into('<3HB', raw, 96, 9, 3, 0xa2, 2)
    struct.pack_into('<6I', raw, 104, 7, 3, 13, 1, 15, 2)
    last = {'before': (0, 0, 0, 0, 0, 0), 'during': (1, 1, 15, 0, 0, 0),
            'after': (7, 1, 15, 0, 16, 1)}[phase]
    struct.pack_into('<8I', raw, 128, *last, 1, 2)
    done = media_completions(raw, paths, fg)

    def row(order, flags, events, returns, total, pending):
        state, conn = (6, 1) if flags & 64 else (0, 0xffff)
        return (order, flags, events, returns, total, state, conn, pending, 16-pending)

    down = {'before': row(3, CLEARED, 1, 1, 2, 1),
            'during': row(4, CLEARED, 2, 1, 3, 1),
            'after': row(5, CLEARED, 2, 2, 3, 0)}[phase]
    start = row(4 if phase == 'before' else 3, CLEARED if phase == 'before' else LIVE, 2, 1, 3, 1)
    end = row(4 if phase == 'after' else 5, LIVE if phase == 'after' else CLEARED, 2, 2, 3, 0)
    tail = struct.pack('<43I', 0x54434350, 1, 172, *identity, 2, 3, 1, 1, 0x13, 0, 0,
                       *start, *end, *down)
    return tail, done


def changed(blob, word, value):
    data = bytearray(blob)
    struct.pack_into('<I', data, 4*word, value)
    return bytes(data)


class CreditTail(unittest.TestCase):
    def rejected(self, blob, done):
        result = decode_tail(blob, done)
        self.assertFalse(result['consistent'])
        self.assertEqual(result['order'], 'unknown')
        self.assertIsNone(result['delta_observed'])

    def test_each_down_order_is_distinct_from_original_verdict(self):
        for phase in ('before', 'during', 'after'):
            raw, done = fixture(phase)
            original = copy.deepcopy(done)
            v = decode_tail(raw, done)
            self.assertTrue(v['consistent'])
            self.assertEqual(v['order'], f'down_{phase}_event')
            self.assertTrue(v['delta_observed'])
            self.assertEqual(v['down_reason'], 0x13)
            self.assertEqual(done, original)
            self.assertEqual(done['balanced'], phase == 'after')
            self.assertIsNone(done['global_credit_restored'])

    def test_cleared_delta_may_be_absent_without_faking_a_credit(self):
        raw, done = fixture()
        raw = changed(raw, 17, CLEARED | 16)
        raw = changed(raw, 26, CLEARED | 16)
        for word, val in ((32, 1), (33, 15)):
            v = decode_tail(changed(raw, word, val), done)
            self.assertTrue(v['consistent'])
            self.assertFalse(v['delta_observed'])
        self.assertFalse(done['balanced'])

    def test_wrong_parent_group_member_or_stale_ledger(self):
        raw, done = fixture()
        for word in range(3, 13):
            self.rejected(changed(raw, word, raw[word*4]+1), done)
        for field in ('same_member', 'first_event', 'counts'):
            stale = dict(done, checks=dict(done['checks'], **{field: False}))
            self.rejected(raw, stale)
        self.rejected(raw, None)
        self.rejected(raw, {})
        _, other = fixture('after')
        self.rejected(raw, other)

    def test_relinked_or_unowned_row_cannot_substitute_for_down(self):
        raw, done = fixture()
        for base in (16, 25, 34):
            for flags in (CLEARED ^ 1, CLEARED ^ 8, CLEARED ^ 32, CLEARED ^ 128,
                          CLEARED | 4, CLEARED | 64, CLEARED | 256, CLEARED | 512,
                          CLEARED | 1024, CLEARED | 2048):
                self.rejected(changed(raw, base+1, flags), done)
            for word, val in ((0, 0), (5, 6), (6, 1), (7, 256), (8, 256)):
                self.rejected(changed(raw, base+word, val), done)
            row = changed(changed(changed(raw, base+1, 1|32|64|8), base+5, 6), base+6, 1)
            self.rejected(row, done)

    def test_old_live_receipt_and_tail_must_agree(self):
        raw, done = fixture('after')
        for base in (16, 25):
            for flags in (LIVE ^ 2, LIVE ^ 4, LIVE | 16):
                self.rejected(changed(raw, base+1, flags), done)
            for word in (5, 6, 7, 8):
                self.rejected(changed(raw, base+word, raw[(base+word)*4]+1), done)
        for flags in (16, 23, 255):
            self.rejected(raw, dict(done, last=dict(done['last'], flags=flags)))
        self.rejected(raw, dict(done, first_count=1))

    def test_single_unbatched_event_after_down(self):
        raw, done = fixture()
        done.update(first_count=1, first=done['last'].copy(), first_wire='09000300a20001',
                    member_events=1, returns=1, raw_total=1, seen=1, paired=0,
                    applied=0, accepted=1, accepted_minus_applied=1)
        data = list(struct.unpack('<43I', raw))
        data[9:11] = [1, 1]
        for base in (16, 25, 34):
            data[base] -= 2
            data[base+2] -= 1
            data[base+3] -= 1
            data[base+4] -= 2
        raw = struct.pack('<43I', *data)
        v = decode_tail(raw, done)
        self.assertEqual(v['order'], 'down_before_event')
        self.assertTrue(v['delta_observed'])
        self.rejected(raw, dict(done, first_count=2))
        self.rejected(changed(raw, 38, 1), done)

    def test_out_of_order_stale_or_saturated_snapshot(self):
        for phase in ('before', 'during', 'after'):
            raw, done = fixture(phase)
            for word in (12, 14, 15, 16, 18, 19, 20, 25, 27, 28, 29, 34, 36, 37, 38):
                with self.subTest(phase=phase, word=word):
                    self.rejected(changed(raw, word, raw[word*4]+1), done)
            self.rejected(changed(raw, 13, 256), done)
            self.rejected(raw[:136]+bytes(36), done)
            self.rejected(changed(raw, 12, 0), done)

    def test_missing_and_malformed_layout(self):
        raw, done = fixture()
        self.rejected(bytes(172), done)
        for bad in (raw[:-1], raw+b'0', changed(raw, 0, 1), changed(raw, 1, 2),
                    changed(raw, 2, 160)):
            with self.assertRaises(ValueError):
                decode_tail(bad, done)
