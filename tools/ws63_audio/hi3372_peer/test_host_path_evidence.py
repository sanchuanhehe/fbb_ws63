import struct
import unittest

from host_path_evidence import decode


def fixture():
    raw = bytearray(260)
    struct.pack_into('<13I', raw, 0, 0x50444350, 1, 260, 1, 3, 8, 0, 0x105, 0, 0, 1, 1, 0)
    for i in range(4):
        pos = 52 * (i + 1)
        struct.pack_into('<4I2H', raw, pos, 1, 3, 0, 1, 13 if i < 2 else 3, 6)
        struct.pack_into('<HB', raw, pos+20, 0x105, i % 2)
        struct.pack_into('<HBBH', raw, pos+33, 0x280D if i < 2 else 0x280E, 1, 0, 0x105)
        struct.pack_into('<6BxH2B', raw, pos+41, 8, 0, i % 2, 0, 1, 0, 3, 1, 0)
    return raw


class TestHostPathEvidence(unittest.TestCase):
    def test_owner_with_distinct_full_handles(self):
        out = decode(fixture())
        self.assertTrue(out['confirmed'] and out['complete'])
        self.assertEqual((out['connection'], out['handle'], out['group_handle']), (3, 0x105, 0))
        self.assertEqual([op['name'] for op in out['operations']], ['set_tx','set_rx','remove_tx','remove_rx'])
        self.assertEqual(out['operations'][1]['completion'], '0d2801000501')

    def test_phase_requires_live_owner_and_preserves_unsubmitted_tx(self):
        raw = fixture()
        raw[4] = 2
        self.assertFalse(decode(raw)['confirmed'])
        raw[156+47] = raw[208+47] = 1
        self.assertTrue(decode(raw)['confirmed'])
        raw[156+47] = 3
        self.assertTrue(decode(raw)['confirmed'])
        raw[156+47] = 2
        self.assertEqual(decode(raw)['outcome'], 'remove_tx_removal_owner_unverified')
        raw[208+47] = 3
        self.assertEqual(decode(raw)['outcome'], 'invalid_retirement_after_rx_down')
        raw[156:208] = bytes(52)
        raw[44] = 0
        out = decode(raw)
        self.assertTrue(out['operations'][3]['confirmed'])
        self.assertEqual(out['outcome'], 'remove_tx_not_observed')
        self.assertFalse(out['confirmed'])
        self.assertEqual(out['operations'][3]['callback']['removal_phase'], 3)
        raw[208+47] = 1
        raw[52+47] = 1
        self.assertFalse(decode(raw)['operations'][0]['confirmed'])

    def test_uninitialized_or_wrong_layout(self):
        self.assertFalse(decode(bytes(260))['initialized'])
        for raw in (fixture()[:-1], fixture()+b'\0', b'x'+fixture()[1:]):
            with self.assertRaises(ValueError):
                decode(raw)

    def test_independent_fields_in_all_operations(self):
        for i in range(4):
            for offset in (0,4,8,12,16,18,20,21,22,33,34,36,37,38,41,42,43,44,45,46,48,50,51):
                raw = fixture()
                raw[52*(i+1)+offset] ^= 1
                self.assertFalse(decode(raw)['confirmed'], (i,offset))
        for offset in range(23,33):
            raw = fixture()
            raw[52+offset] = 1
            self.assertFalse(decode(raw)['confirmed'])

    def test_callback_only_raw_missing_or_anonymous(self):
        raw = fixture()
        raw[52+18] = 0
        op = decode(raw)['operations'][0]
        self.assertIsNone(op['controller_status'])
        self.assertFalse(op['confirmed'])
        raw = fixture()
        raw[52+45] = 0
        self.assertIsNone(decode(raw)['operations'][0]['callback']['connection'])
        raw = fixture()
        raw[52:104] = bytes(52)
        self.assertEqual(decode(raw)['outcome'],'set_tx_not_observed')

    def test_rejection_is_preserved(self):
        raw = fixture()
        raw[104+36] = raw[104+44] = 0x0B
        raw[104+4] = 2
        raw[104+51] = 1
        out = decode(raw)
        self.assertFalse(out['confirmed'])
        self.assertEqual(out['outcome'], 'set_rx_controller_rejected')
        self.assertEqual(out['operations'][1]['controller_status'], 0x0B)

    def test_conflicts_missing_retirement_and_wrong_direction(self):
        for offset in (36,40,44,48):
            raw = fixture()
            raw[offset] ^= 1
            self.assertFalse(decode(raw)['confirmed'])
        raw = fixture()
        raw[156+43] = 1
        self.assertEqual(decode(raw)['outcome'], 'remove_tx_callback_identity_unverified')
