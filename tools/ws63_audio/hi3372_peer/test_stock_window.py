import struct
import unittest

from stock_window import retired


class RetiredSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.owner = bytearray(128)
        struct.pack_into('<II3B', self.owner, 0, 1, 0, 1, 5, 1)
        struct.pack_into('<6Q', self.owner, 32, 1, 2, 3, 4, 5, 5)
        struct.pack_into('<8I', self.owner, 96, 1, 1, 1, 1, 1, 0, 1, 0)
        self.local = bytearray(168)
        self.local[:6] = bytes.fromhex('070405060606')
        self.local[28:31] = b'\x0b\x01A'
        struct.pack_into('<II', self.local, 160, 6, 3)

    def test_last_poll_may_advance_after_retirement(self):
        later = self.owner.copy()
        later[24] = 12
        result = retired(self.owner, later, self.local, self.local)
        self.assertEqual(result['changed_owner_offsets'], [24])
        self.assertEqual(result['public_information']['services'], [0x0605, 0x0606])

    def test_changed_callback_or_payload_invalidates_double_read(self):
        later = self.owner.copy()
        later[108] = 0
        with self.assertRaisesRegex(ValueError, 'unstable'):
            retired(self.owner, later, self.local, self.local)
        body = self.local.copy()
        body[30] = ord('B')
        with self.assertRaisesRegex(ValueError, 'unstable'):
            retired(self.owner, self.owner, self.local, body)

    def test_matched_reads_with_invalid_sizes_still_rejected(self):
        struct.pack_into('<I', self.local, 160, 29)
        with self.assertRaisesRegex(ValueError, 'lengths'):
            retired(self.owner, self.owner, self.local, self.local)

    def test_missing_enabled_event_cannot_be_reported_as_success(self):
        self.owner[108] = 0
        with self.assertRaisesRegex(ValueError, 'counters'):
            retired(self.owner, self.owner, self.local, self.local)
