import binascii
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import pty
import select
import tempfile
import threading
import time
import tty
import unittest
from unittest.mock import patch

from rom_handshake import ACK, HELLO, WIRE_NS, first_ack, probe


def frame(result=0x5a):
    prefix = ACK + bytes([result, 0])
    return prefix + binascii.crc_hqx(prefix, 0).to_bytes(2, "little")


class RomHandshakeTest(unittest.TestCase):
    def test_decoder(self):
        good = frame()
        damaged = good[:-1] + bytes([good[-1] ^ 1])
        data = b"boot\r\n" + HELLO + damaged + frame(0xa5)
        for end in range(len(ACK) + 1):
            result, offset = first_ack(data[:len(data) - 12 + end], 0)
            self.assertIsNone(result)
            actual, _ = first_ack(data, offset)
            self.assertEqual(actual["result"], 0xa5)
            self.assertEqual(actual["offset"], len(data) - 12)

    def run_pty(self, kind):
        master, slave = pty.openpty()
        tty.setraw(slave)
        os.set_blocking(slave, False)
        observed = bytearray()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r1"

            def peer():
                end = time.monotonic() + 2
                while time.monotonic() < end:
                    if select.select([master], [], [], 0.05)[0]:
                        observed.extend(os.read(master, 1024))
                        if observed.count(HELLO) >= 3:
                            os.write(master, b"[sample] microphone RX init\r\n" + HELLO + frame()[:5])
                            time.sleep(0.001)
                            os.write(master, frame()[5:])
                            return

            thread = threading.Thread(target=peer) if kind == "ack" else None
            try:
                if thread:
                    thread.start()
                    with redirect_stdout(io.StringIO()):
                        summary = probe(slave, out, 1, at_reset=True)
                else:
                    with redirect_stdout(io.StringIO()), patch("rom_handshake.outstanding", side_effect=lambda fd:
                              int((out / "armed").exists())):
                        summary = probe(slave, out, 1)
                times = json.loads((out / "times.json").read_text())
                return summary, bytes(observed), times
            finally:
                if thread:
                    thread.join()
                os.close(master)
                os.close(slave)

    def test_capture_with_report_echo_and_split_ack(self):
        summary, got, times = self.run_pty("ack")
        self.assertEqual(summary["ack"]["result"], 0x5a)
        self.assertEqual(summary["stock_rx_init_count"], 1)
        self.assertGreaterEqual(got.count(HELLO), 3)
        self.assertEqual(got, b"AT^RESET\r\n" + HELLO * got.count(HELLO))
        self.assertGreaterEqual(summary["host_tx_delta_ns"]["min"], WIRE_NS)
        self.assertEqual(len(times["tx_start_end_ns"]), summary["tx_requests"])

    def test_busy_driver_does_not_accumulate_requests(self):
        summary, got, _ = self.run_pty("busy")
        self.assertEqual(got, b"")
        self.assertIsNone(summary["ack"])
        self.assertGreater(summary["skipped_busy"], 0)
        self.assertEqual(summary["tx_requests"], 0)
