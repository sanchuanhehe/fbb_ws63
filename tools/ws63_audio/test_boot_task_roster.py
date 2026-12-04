import struct
import unittest

from boot_task_roster import STRIDE, roster


class BootTaskRoster(unittest.TestCase):
    def test_unused_rows_are_excluded_and_active_identity_is_exact(self):
        data = bytearray(2 * STRIDE)
        struct.pack_into('<HH', data, 4, 1, 65535)
        struct.pack_into('<HH', data, STRIDE + 4, 16, 5)
        struct.pack_into('<II', data, STRIDE + 20, 1, 0x1000)
        names = {0x1000: ['tcpip_thread']}
        self.assertEqual(roster(bytes(data), 2, names), [dict(
            tid=1, state=16, priority=5, entry=0x1000, symbols=['tcpip_thread'])])

        with self.assertRaises(ValueError):
            roster(bytes(data[:-1]), 2, names)
        for offset, word in ((STRIDE + 20, 0), (STRIDE + 24, 0)):
            invalid = data.copy()
            struct.pack_into('<I', invalid, offset, word)
            with self.assertRaises(ValueError):
                roster(bytes(invalid), 2, names)
