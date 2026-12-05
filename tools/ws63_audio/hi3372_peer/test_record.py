import struct
import unittest

from read_record import decode, HEADER, HEADER_V2, SIZE


class RecordTest(unittest.TestCase):
    def snapshot(self):
        h = dict.fromkeys(HEADER, 0)
        h.update(magic=0x374D4350, version=1, size=SIZE, phase=4, stack_events=1, stack_state=3,
                 start=0, stop=0, used=1, reports=2, count=1, duplicate=1)
        b = bytearray(SIZE)
        struct.pack_into("<23I", b, 0, *h.values())
        body = bytes.fromhex("0704050606060b0158")
        struct.pack_into("<B6sBb1xH", b, 92, 0, b"123456", 4, -72, len(body))
        b[104:104+len(body)] = body
        return b

    def test_report(self):
        value = decode(self.snapshot())
        self.assertTrue(value["completed"] and value["callbacks_accounted"])
        self.assertTrue(value["stack_enabled_callback"] and value["pairing_mode_requests_accepted"])
        row, = value["reports"]
        self.assertEqual((row["address_sdk"], row["rssi_dbm"]), ("313233343536", -72))
        self.assertEqual(row["public_information"]["services"], [0x605, 0x606])

    def test_rejects_stale_header_and_overrun(self):
        with self.assertRaises(ValueError):
            decode(bytes(SIZE))
        raw = self.snapshot()
        struct.pack_into("<H", raw, 102, 256)
        with self.assertRaises(ValueError):
            decode(raw)

    def test_native_active_seek(self):
        prior = self.snapshot()
        raw = prior[:92] + bytearray(16) + prior[92:]
        struct.pack_into("<2I", raw, 4, 2, len(raw))
        struct.pack_into("<I", raw, 36, 0)
        struct.pack_into("<I", raw, 52, 1)
        struct.pack_into("<2I", raw, 92, 1, 0)
        self.assertEqual(len(HEADER_V2), 27)
        res = decode(raw)
        self.assertTrue(res["scan_requests_accepted"] and res["scan_started_callback"] and res["scan_stopped_callback"])
        self.assertTrue(res["stack_enabled_callback"] and "pairing_mode_requests_accepted" not in res)
        self.assertEqual(res["reports"][0]["data_status"], 0)

    def test_incomplete(self):
        raw = self.snapshot()
        struct.pack_into("<I", raw, 12, 3)
        struct.pack_into("<I", raw, 60, 5)
        res = decode(raw)
        self.assertFalse(res["completed"] or res["callbacks_accounted"])


if __name__ == "__main__":
    unittest.main()
