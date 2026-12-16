"""Offline synthetic 309 CCM1 receipt. No board or credential access."""
import struct
import unittest

from ccm_selector import follower_points


OWNER = (1, 1, 0, 1)


def row(kind, event, ordinal, status=0, parent=0x1400, child=0x1400):
    sample = [parent, child, 0xf00, 0xf00, 3, 4, 0x25, 5, 6, 0x7b]
    meta = ([65535]*3 + [0]*7 if not kind else
            [event, 0, 1700, status, 0x71c0, 324, kind, ordinal, 1, 0] if kind == 1 else
            [event, 1, 1872, status, 0x58, 324, kind, ordinal, 0, 0])
    return meta + sample + sample


def line(rows, *, mask=15, invalid=0, tx=32, rx=32):
    raw = b''.join(struct.pack('<6H4B20H', *r) if r is not None else bytes(56) for r in rows)
    return (f'[AUDIOCTRL] CCM_SELECTOR_RETIRED version=1 generation=1 epoch=1 acb=0 iob=1 '
            f'mask={mask} invalid={invalid} tx={tx} rx={rx} raw={raw.hex()} irq=0\r\n').encode()


class FollowerPointsTest(unittest.TestCase):
    def setUp(self):
        self.rows = [row(0, 0, 0), row(1, 13, 1), row(2, 10, 1, 0x8090), row(2, 41, 32, 0x8000)]

    def test_bind_rejects_without_inferring_delivery(self):
        r = follower_points(b'first\r\n' + line(self.rows), *OWNER)
        self.assertTrue(r['complete'] and r['stable_at_samples'])
        self.assertEqual((r['different'], r['unknown'], r['missing']), ([], [], []))
        p = r['points'][2]
        self.assertTrue(p['rx_rejected'] and p['valid'])
        self.assertEqual((p['first']['tx_base'], p['last']['rx_base']), (0x2500040003, 0x7b00060005))
        self.assertEqual(p['first']['child'], 'SM4')
        self.assertIsNone(r['independent_mic'])
        self.assertIsNone(r['delivery'])

    def test_tx_stable_and_event_wrap(self):
        self.rows[1][0] = 65533
        self.rows[3] = row(1, 28, 32, child=0)
        r = follower_points(line(self.rows, rx=1), *OWNER)
        self.assertTrue(r['complete'])
        self.assertEqual(r['different'], [3])
        self.assertEqual(r['points'][3]['first']['child'], 'AES')
        self.assertFalse(r['stable_at_samples'])

    def test_lost_or_absent_never_implies_aes(self):
        for uart in (b'', line([self.rows[0], None, None, None], mask=1, tx=0, rx=0)):
            r = follower_points(uart, *OWNER)
            self.assertFalse(r['complete'])
            self.assertIn(2, r['missing'])
            self.assertIsNone(r['stable_at_samples'])
        self.rows[2] = row(2, 10, 1, 0x8090, child=0xc00)
        r = follower_points(line(self.rows), *OWNER)
        self.assertEqual(r['unknown'], [2])
        self.assertFalse(r['complete'])

    def test_failure_and_instability_retained(self):
        self.rows[0][9] = 2
        self.rows[0][21] = 0
        self.rows[1][9] = 4
        self.rows[1][13] = self.rows[1][23] = 0
        self.rows[2][2:] = [0]*4 + [2, 1, 0, 8] + [0x1400, 0x1400, 0xf00, 0xf00, 0, 0, 0, 0, 0, 0]*2
        self.rows[3][2:] = [0]*4 + [2, 32, 0, 1] + [0]*20
        r = follower_points(line(self.rows, invalid=15), *OWNER)
        self.assertFalse(r['complete'])
        self.assertEqual(r['unknown'], [0, 1, 2, 3])
        for p in r['points']:
            self.assertEqual((p['first']['parent'], p['last']['child']), ('UNKNOWN', 'UNKNOWN'))

    def test_bad_identity_counts_and_truncated_or_duplicate(self):
        raw = line(self.rows)
        for owner in ((0, 1, 0, 1), (True, 1, 0, 1), (1, 2, 0, 1), (1, 1, 1, 0), (1, 1, 1, 1)):
            with self.assertRaises(ValueError):
                follower_points(raw, *owner)
        for uart in (raw + raw, raw + raw[:40], raw[:-7], raw.replace(b'irq=0', b'irq=1'),
                     line(self.rows, mask=7, tx=1, rx=1), line(self.rows, tx=33),
                     line(self.rows, invalid=4), line(self.rows, rx=31), line(self.rows, tx=0)):
            with self.assertRaises(ValueError):
                follower_points(uart, *OWNER)

    def test_contradictory_row_or_unmasked_fields(self):
        for slot, index, value in ((0, 0, 3), (1, 4, 3), (1, 8, 0), (1, 9, 2), (1, 10, 1),
                                   (1, 12, 0x1f00), (2, 3, 0), (2, 16, 128), (2, 19, 128),
                                   (2, 21, 0), (2, 23, 0), (2, 9, 1), (3, 0, 9), (3, 2, 1800),
                                   (3, 7, 1), (3, 5, 2048)):
            with self.subTest(slot=slot, index=index):
                rows = [r[:] for r in self.rows]
                rows[slot][index] = value
                with self.assertRaises(ValueError):
                    follower_points(line(rows, invalid=1 << slot if index == 9 else 0), *OWNER)


if __name__ == '__main__':
    unittest.main()
