"""Synthetic CDC1 metadata only. No device, file, payload or secret inputs."""
import unittest

from ccm_selector import follower_packets
from test_ccm_selector_follower import line, row


def packet(tx, n):
    event = 12+n if tx else 9+n
    return [event, 1700, 13, 3, 4, 0x1425, 0, 0x71c0, 324, 3, 0] if tx else [
        event, 1872, 10, 5, 6, 0x147b, 0x8090 if n == 1 else 0x8000, 0x58, (324 << 5) | 29, 0, 0]


def track(tx, rows, overflow=0):
    header = f'[AUDIOCTRL] CCM_PD version=1 tx={tx} count={len(rows)} overflow={overflow} words=11 irq=0\r\n'
    for offset in range(0, len(rows), 3):
        data = ''.join(f'{v:04x}' for r in rows[offset:offset+3] for v in r)
        header += f'[AUDIOCTRL] CCM_BLOCK tx={tx} offset={offset} data={data}\r\n'
    return header.encode()


def sample(tx, rx, overflow=0, first=None):
    slots = [row(0, 0, 0), row(1, 13, 1) if tx else None,
             row(2, 10, 1, 0x8090) if rx else None,
             row(2, 41, 32, 0x8000) if len(rx) >= 32 else row(1, 44, 32) if len(tx) >= 32 else None]
    if first is not None:
        slots[1] = first
    mask = sum(1 << i for i, slot in enumerate(slots) if slot is not None)
    return (line(slots, mask=mask, tx=min(len(tx), 32), rx=min(len(rx), 32))
            + track(1, tx, overflow) + track(0, rx))


class FollowerPacketsTest(unittest.TestCase):
    def setUp(self):
        self.tx = [packet(1, n) for n in range(1, 33)]
        self.rx = [packet(0, n) for n in range(1, 33)]

    def test_schema_is_pinned_by_the_build(self):
        archived = sample(self.tx, self.rx)
        for version in (True, 0, 2, 3, '1'):
            with self.assertRaises(ValueError):
                follower_packets(archived, version=version)
        slots = [row(0,0,0), row(1,13,1), row(2,10,1,0x8090), row(1,44,32), row(2,41,32,0x8000)]
        current = line(slots, version=2, mask=31) + track(1, self.tx) + track(0, self.rx)
        with self.assertRaises(ValueError):
            follower_packets(current)

    def test_v2_requires_both_32nd_descriptors(self):
        slots = [row(0,0,0), row(1,13,1), row(2,10,1,0x8090), row(1,44,32), row(2,41,32,0x8000)]
        def parse():
            return follower_packets(line(slots, version=2, mask=31) + track(1, self.tx) + track(0, self.rx), version=2)
        r = parse()
        self.assertTrue(r['complete'] and r['stable_at_samples'])
        self.assertIsNone(r['independent_mic'])
        self.rx[31][6] = 0x80d0
        r = parse()
        self.assertFalse(r['complete'])
        self.assertEqual(r['rx']['unresolved_slots'], [4])
        self.assertIsNone(r['stable_at_samples'])
        self.tx[31][0] += 1
        with self.assertRaises(ValueError):
            parse()

    def test_producer_order_and_identity(self):
        self.rx[5][0] = self.rx[4][0]
        self.rx[6][9] = 64
        r = follower_packets(b'prior\n' + sample(self.tx, self.rx) + b'later\n')
        self.assertTrue(r['complete'])
        self.assertEqual((r['generation'], r['epoch'], r['acb'], r['iob']), (1, 1, 0, 1))
        tx, rx = r['tx'], r['rx']
        self.assertEqual(tx['rows'][0]['tx_sn'], 3)
        self.assertEqual(tx['rows'][-1]['base'], 0x2500040003)
        self.assertEqual((rx['count'], rx['repeated_events'], rx['rejected']), (32, 1, 1))
        self.assertEqual(rx['signatures'], {'0x8010': 1, '0x8000': 31})
        self.assertEqual(rx['rows'][0]['words'], self.rx[0])
        self.assertEqual(rx['lengths'], {324: 32})
        for i, record in enumerate(rx['rows'], 1):
            self.assertEqual((record['ordinal'], record['rx_low5'], record['tx_sn']), (i, 29, None))
        self.assertEqual(rx['rows'][6]['bit6'], 1)
        self.assertIsNone(r['independent_mic'])
        self.assertIsNone(r['delivery'])

    def test_wrap_regression_and_disagreement(self):
        self.tx[0][0] = 65535
        self.tx[1][0] = 0
        first = row(1, 65535, 1)
        self.assertTrue(follower_packets(sample(self.tx, self.rx, first=first))['complete'])
        self.tx[1][0] = 65534
        self.rx[0][3] += 1
        r = follower_packets(sample(self.tx, self.rx, first=first))
        self.assertFalse(r['complete'])
        self.assertEqual(r['tx']['regressions'], [2])
        self.assertEqual(r['rx']['unresolved_slots'], [2])

    def test_missing_empty_saturated(self):
        self.assertFalse(follower_packets(b'no evidence')['complete'])
        self.assertFalse(follower_packets(sample([], []))['complete'])
        self.assertFalse(follower_packets(sample(self.tx, []))['complete'])
        rows = [packet(1, n) for n in range(1, 301)]
        self.assertTrue(follower_packets(sample(rows, self.rx))['complete'])
        tx = follower_packets(sample(rows, self.rx, 65535))['tx']
        self.assertTrue(tx['overflow_saturated'])
        self.assertFalse(tx['complete'])
        self.assertEqual(tx['valid'], 300)
        for bad in (sample(rows, self.rx, 65536), sample(rows + [rows[0]], self.rx),
                    sample(self.tx, self.rx, 1)):
            with self.assertRaises(ValueError):
                follower_packets(bad)

    def test_invalid_and_unstable_are_not_aes(self):
        self.tx[1] = [14] + [0]*9 + [1]
        self.tx[2] = [15] + [0]*9 + [8]
        self.tx[3][5] = 0x25
        self.tx[3][10] = 2
        self.tx[4][10] = 4
        self.tx[5][5] = 0x2825
        r = follower_packets(sample(self.tx, self.rx))
        self.assertFalse(r['complete'])
        self.assertEqual(r['tx']['invalid'], [2, 3, 4, 5, 6])
        self.assertEqual(r['tx']['unstable'], [4])
        self.assertTrue(all(t['child'] == 'UNKNOWN' for t in r['tx']['rows'][1:6]))

    def test_order_duplicates_truncation_and_extra_data(self):
        raw = sample(self.tx, self.rx)
        lines = raw.splitlines(keepends=True)
        for bad in (raw[:-2], raw + raw, raw + lines[2], raw + b'CCM_BLOCK',
                    b''.join(lines[1:]), b''.join(lines[:2] + lines[3:]),
                    b''.join(lines[:2] + [lines[3], lines[2]] + lines[4:]),
                    raw.replace(b'data=', b'data=0000', 1), raw.replace(b'data=', b'data=A', 1),
                    raw.replace(b'offset=3 ', b'offset=03 ', 1), raw.replace(b'words=11', b'words=10', 1),
                    raw.replace(b'irq=0', b'irq=1'), raw.replace(b'count=32', b'count=31', 1),
                    raw.replace(b'tx=0 ', b'tx=1 ', 1), raw.replace(b'CCM_PD ', b'CCM_PD x=1 ', 1)):
            with self.assertRaises(ValueError):
                follower_packets(bad)

    def test_selector_change_and_unstable_reject_preserve_raw_counts(self):
        self.tx[3][5] = 0x25
        r = follower_packets(sample(self.tx, self.rx))
        self.assertTrue(r['complete'])
        self.assertFalse(r['stable_at_samples'])
        self.rx[0][10] = 2
        r = follower_packets(sample(self.tx, self.rx))
        self.assertFalse(r['complete'])
        self.assertIsNone(r['stable_at_samples'])
        self.assertEqual((r['rx']['raw_rejected'], r['rx']['rejected']), (1, 0))

    def test_non_public_bits_and_descriptor_domain(self):
        for tx, index, field, value in ((1, 1, 5, 0x80), (1, 1, 5, 0xc000), (1, 1, 9, 32),
                                        (0, 1, 9, 1), (0, 1, 10, 1), (0, 1, 10, 16),
                                        (0, 1, 6, 0x10), (0, 1, 8, 31), (0, 1, 1, 65500),
                                        (1, 1, 7, 11), (1, 1, 8, 0), (0, 0, 0, 11)):
            with self.subTest(tx=tx, field=field, value=value):
                rows = [[r[:] for r in items] for items in (self.rx, self.tx)]
                rows[tx][index][field] = value
                with self.assertRaises(ValueError):
                    follower_packets(sample(rows[1], rows[0]))


if __name__ == '__main__':
    unittest.main()
