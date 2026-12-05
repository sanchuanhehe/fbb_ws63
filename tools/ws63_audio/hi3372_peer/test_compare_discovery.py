import hashlib
import struct
import unittest

from compare_discovery import compare
from read_record import HEADER_V2, ROWS, ROW_SIZE


ANNOUNCE = bytes.fromhex("010101020102070405060606030e0606010000000100000001000000")
ADDR = bytes.fromhex("026300000002")
UART = (b"[AUDIODISC] LOCAL type=0 address=" + ADDR.hex().encode()
        + b" announce=" + ANNOUNCE.hex().encode() + b" response=0b0957533633415544494f irq=0\r\n")


def callback(address=ADDR, status=0, overflow=0):
    h = dict.fromkeys(HEADER_V2, 0)
    h.update(magic=0x374d4350, version=2, size=4*len(h)+ROWS*ROW_SIZE, phase=4,
             stack_events=1, states=1, disable_events=1, used=1, reports=1+overflow, count=1,
             overflow=overflow)
    raw = bytearray(h["size"])
    struct.pack_into("<27I", raw, 0, *h.values())
    struct.pack_into("<B6sBbBH", raw, 4*len(h), 0, address, 1, -62, status, len(ANNOUNCE))
    pos = 4*len(h)+12
    raw[pos:pos+len(ANNOUNCE)] = ANNOUNCE
    return raw


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.capture = dict(serial="23121309", boot_count=1, start_seen=True,
                            uart_sha256=hashlib.sha256(UART).hexdigest(), reset_boundary={"offset": 0})

    def test_exact_complete_report(self):
        r = compare(UART, self.capture, callback())
        self.assertEqual(r["same_announce_slots"], [0])
        self.assertEqual(r["same_response_slots"], [])
        self.assertEqual(r["verdict"], "matching standard announcement observed")

    def test_distinct_peer_status_and_capacity(self):
        for row in [callback(address=ADDR[::-1]), callback(status=1)]:
            self.assertEqual(compare(UART, self.capture, row)["verdict"], "no matching complete advertisement reported")
        self.assertEqual(compare(UART, self.capture, callback(overflow=1))["verdict"], "incomplete scan evidence")

    def test_stale_or_wrong_sender_log(self):
        self.capture["reset_boundary"]["offset"] = 1
        self.assertEqual(compare(UART, self.capture, callback())["source_record_count"], 0)
        with self.assertRaisesRegex(ValueError, "hash"):
            compare(UART+b"x", self.capture, callback())
