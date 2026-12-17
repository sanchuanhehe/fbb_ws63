"""Offline synthetic 309 CCM1 receipt. No board or credential access."""
import struct
import unittest

from ccm_selector import _t_config_image, _t_config_paths, _t_modes, follower_points


OWNER = (1, 1, 0, 1)


class FollowerConfigTest(unittest.TestCase):
    """Public mode numbers and instruction tuples. No session or device inputs."""

    def test_consistent_enum_sets_required(self):
        pairs = [('ALG_AES', 1), ('ALG_SM4', 2), ('WORK_MODE_CFB', 4), ('WORK_MODE_CCM', 5)]
        lines = [f'0x{i:04x}: DW_TAG_enumerator\n DW_AT_name ("CRYPTO_SYMC_{n}")\n'
                 f' DW_AT_const_value (0x{v:02x})\n' for i, (n, v) in enumerate(pairs * 9)]
        text = ''.join(lines)
        self.assertEqual(_t_modes(text), {'CRYPTO_SYMC_' + k: 9 for k, _ in pairs})
        for bad in (text.replace('(0x05)', '(0x04)', 1), ''.join(lines[1:]),
                    text.replace(lines[0], lines[4]), text.replace('ALG_SM4', 'ALG_X', 1)):
            with self.assertRaises(ValueError):
                _t_modes(bad)

    def test_readback_includes_padding(self):
        image = bytes(4000)
        flash = image + b'\xff' * 96
        self.assertEqual(_t_config_image(image, flash, 4096)['padding_bytes'], 96)
        self.assertEqual(_t_config_image(flash, flash, 4096)['padding_bytes'], 0)
        for data, span in ((image, 4096), (flash[:-1] + b'x', 4096), (b'x' + flash[1:], 4096),
                           (flash + b'\xff' * 4096, 8192), (image, 4000)):
            with self.assertRaises(ValueError):
                _t_config_image(image, data, span)

    def test_public_configuration_routes_and_limits(self):
        # Only instructions needed for both routes and the mode boundary.
        sites = {'3af5d4': 'jal ra,3ae81a', '3ae8c8': 'andi a5,a5,2', '3ae8ca': 'beqz a5,3ae8f6',
                 '3ae8d0': 'jal ra,3abe1c', '3ae8d4': 'mv s0,a0', '3ae8d6': 'bnez a0,3ae88a',
                 '3ae890': 'mv a0,s0', '3ae8f8': 'jal ra,3abd3e', '3ae8fc': 'j 3ae8d4',
                 '3abe44': 'jal ra,3abd3e', '3abe46': 'mv a4,a0', '3abe48': 'bnez a0,3abe3e',
                 '3abe3e': 'mv a0,a4', '3abe40': 'popret {ra,s0-s6},96',
                 '3abd40': 'mv a5,a0', '3abd42': 'lw a0,0(a0)', '3abd44': 'addi a4,a0,-1',
                 '3abd48': 'jal ra,3abdf8', '3abd4a': 'bgeui a4,2,3abd5a', '3abd4e': 'lw a1,4(a5)',
                 '3abd50': 'jal ra,3abdf8', '3abd52': 'bnei a0,1,3abd5e', '3abd56': 'bltui a1,7,3abd62',
                 '3abd5a': 'mv a0,a6', '3abd5c': 'popret {ra,s0},16', '3abd5e': 'bgeui a1,5,3abd5a',
                 '3abdf8': 'lui a6,0x44100', '3abdfc': 'ret'}
        code = {int(pc, 16): (v.partition(' ')[0], v.partition(' ')[2]) for pc, v in sites.items()}
        result = _t_config_paths(code)
        self.assertIs(result['generic_sm4_ccm_admitted'], False)
        self.assertIsNone(result['controller_support'])
        self.assertIsNone(result['actual_member_verdict'])
        for pc in code:
            with self.subTest(missing=hex(pc)), self.assertRaises(ValueError):
                _t_config_paths({a: v for a, v in code.items() if a != pc})
        for pc, change in [(0x3abd5e, ('bgeui', 'a1,6,3abd5a')), (0x3abdf8, ('lui', 'a6,0')),
                           (0x3abd52, ('bnei', 'a0,2,3abd5e')), (0x3ae8ca, ('beqz', 'a5,3ae8d8'))]:
            with self.subTest(changed=hex(pc)), self.assertRaises(ValueError):
                _t_config_paths({**code, pc: change})


def row(kind, event, ordinal, status=0, parent=0x1400, child=0x1400):
    sample = [parent, child, 0xf00, 0xf00, 3, 4, 0x25, 5, 6, 0x7b]
    meta = ([65535]*3 + [0]*7 if not kind else
            [event, 0, 1700, status, 0x71c0, 324, kind, ordinal, 1, 0] if kind == 1 else
            [event, 1, 1872, status, 0x58, 324, kind, ordinal, 0, 0])
    return meta + sample + sample


def line(rows, *, mask=15, invalid=0, tx=32, rx=32, version=1):
    raw = b''.join(struct.pack('<6H4B20H', *r) if r is not None else bytes(56) for r in rows)
    return (f'[AUDIOCTRL] CCM_SELECTOR_RETIRED version={version} generation=1 epoch=1 acb=0 iob=1 '
            f'mask={mask} invalid={invalid} tx={tx} rx={rx} raw={raw.hex()} irq=0\r\n').encode()


class FollowerPointsTest(unittest.TestCase):
    def setUp(self):
        self.rows = [row(0, 0, 0), row(1, 13, 1), row(2, 10, 1, 0x8090), row(2, 41, 32, 0x8000)]

    def test_two_distinct_32nd_points(self):
        rows = [row(0, 0, 0), row(1, 15, 1), row(2, 52, 1, 0x80d0),
                row(1, 46, 32), row(2, 87, 32, 0x80d0, parent=0)]
        r = follower_points(line(rows, version=2, mask=31), *OWNER, version=2)
        self.assertTrue(r['complete'])
        self.assertEqual(r['different'], [4])
        self.assertFalse(r['stable_at_samples'])
        self.assertEqual([(p['stage'],p['event']) for p in r['points'][3:]],
                         [('tx_32',46), ('rx_32',87)])
        self.assertTrue(r['points'][4]['rx_rejected'])
        self.assertIsNone(r['independent_mic'])
        self.assertIsNone(r['delivery'])
        rows[2][0] = 65530
        rows[4][0] = 25
        self.assertTrue(follower_points(line(rows, version=2, mask=31), *OWNER, version=2)['complete'])

    def test_v2_incomplete_cannot_reuse_other_direction(self):
        for tx, rx, mask, missing in [(32, 31, 15, [4]), (31, 32, 23, [3]), (31, 31, 7, [3, 4])]:
            rows = self.rows[:3] + [row(1,44,32) if tx == 32 else None, self.rows[3] if rx == 32 else None]
            r = follower_points(line(rows, version=2, mask=mask, tx=tx, rx=rx), *OWNER, version=2)
            self.assertFalse(r['complete'])
            self.assertEqual(r['missing'],missing)
            self.assertIsNone(r['stable_at_samples'])
        bad = row(2,41,32)
        bad[2:] = [0]*4 + [2,32,0,1] + [0]*20
        r = follower_points(line(self.rows[:3]+[row(1,44,32),bad], version=2, mask=31, invalid=16), *OWNER, version=2)
        self.assertEqual(r['unknown'],[4])
        self.assertEqual(r['points'][4]['first']['parent'], 'UNKNOWN')
        self.assertIsNone(r['points'][4]['rx_rejected'])

    def test_v2_rejects_format_aliases_and_bad_order(self):
        rows = self.rows[:3] + [row(1,44,32), self.rows[3]]
        for raw in (line(rows, version=1), line(self.rows, version=2),
                    line(rows, version=2, mask=15), line(rows, version=3, mask=31),
                    line(rows, version=2, mask=31, tx=31),
                    line(rows[:3]+rows[3:][::-1], version=2, mask=31),
                    line(rows[:4]+[row(1,45,32)], version=2, mask=31),
                    line(rows[:4]+[row(2,9,32,0x8090)], version=2, mask=31),
                    line(rows, version=2, mask=31) + line(self.rows)):
            with self.assertRaises(ValueError):
                follower_points(raw, *OWNER, version=2)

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
