"""FangGe 0x87 receipt, stale device and command-correlation regressions; no serial port."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from loader_boot import RESET, SPAN, boot, classify
from loader_upload import START

# Exact target response from hi3372-first-boot/rx.uart of the pinned signed loader.
OK = bytes.fromhex("0a5265736574206465766963652e2e2e0a0d0aefbeadde0c00e11e5aa5dac7622e0d0a")


class Fake:
    fd = -1

    def __init__(self):
        self.pending = bytearray()
        self.rx = bytearray()
        self.tx = bytearray()

    def quiet(self):
        return b""

    def send(self, command):
        self.tx.extend(command)


class Boot(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory()
        self.addCleanup(stage.cleanup)
        self.path = Path(stage.name)
        self.out = self.path / "boot"
        self.before = bytes(SPAN)
        self.after = b"a" * SPAN
        (self.path / "before.bin").write_bytes(self.before)
        (self.path / "after.bin").write_bytes(self.after)
        for name in ("rx.uart", "tx.uart"):
            with (self.path / name).open("wb") as f:
                f.truncate(SPAN + 20)
        self.events = [
            dict(stage="preimage-confirmed", sha256=hashlib.sha256(self.before).hexdigest()),
            dict(stage="d2-command-sent"), dict(stage="command-response", result=90, detail=165),
            dict(stage="loader-ready"), dict(stage="all-data-acknowledged", bytes=SPAN),
            dict(stage="loader-completed", result=90, detail=165),
            dict(stage="readback-confirmed", sha256=hashlib.sha256(self.after).hexdigest(), bytes=SPAN)]
        self.events_file = self.path / "events.jsonl"
        self.events_file.write_text("\n".join(map(json.dumps, self.events)))
        self.line = Fake()

    def run_boot(self, live, answer=OK, integrated=False):
        def upload(line, start, size):
            self.assertIs(line, self.line)
            self.assertEqual((start, size), (START, SPAN))
            return live

        def capture(fd, data, reads):
            self.assertEqual(fd, -1)
            data.extend(answer)
            reads.append((1234, 0, len(answer)))

        boot(self.line, self.before, self.after, self.path, self.out,
             verified=live if integrated else None, upload=None if integrated else upload, capture_rx=capture)

    def test_prior_real_response(self):
        self.run_boot(self.after)
        self.assertEqual(self.line.tx.hex(), "efbeadde0c00877800006194")
        r = json.loads((self.out / "result.json").read_text())
        self.assertEqual((r["ack_offset"], r["reset_acknowledged"], r["application_banner_observed"]), (19, True, False))
        self.assertEqual(r["rx_sha256"], "89c2348c9eff469cc00a59cb64be0aacf4ca727bce46f63aee59e10809fc04a8")

    def test_same_session_retains_b4_trailer(self):
        self.line.pending.extend(b"Execution Successful")
        self.run_boot(self.after, integrated=True)
        self.assertEqual((self.out / "prior.uart").read_bytes(), b"Execution Successful")
        self.assertEqual(self.line.tx, RESET)

    def test_correct_saved_receipt_but_board_changed(self):
        with self.assertRaisesRegex(ValueError, "first differing NOR offset"):
            self.run_boot(self.before)
        self.assertFalse(self.line.tx)
        self.assertEqual((self.out / "live-before-boot.bin").read_bytes(), self.before)

    def test_missing_stage_or_wrong_saved_image_never_resets(self):
        for index in range(len(self.events)):
            self.events_file.write_text("\n".join(map(json.dumps, self.events[:index] + self.events[index+1:])))
            with self.assertRaisesRegex(ValueError, "receipt"):
                self.run_boot(self.after)
        self.events_file.write_text("\n".join(map(json.dumps, self.events)))
        (self.path / "before.bin").write_bytes(self.after)
        with self.assertRaisesRegex(ValueError, "differing"):
            self.run_boot(self.after)
        self.assertFalse(self.line.tx)

    def test_invalid_ack_even_if_application_like_or_stale(self):
        for data in (OK[19:], OK[19:31] + b"Reset device...", OK[:30], OK[:29]+b"\0\0"+OK[19:31],
                     OK.replace(bytes.fromhex("5aa5dac7"),bytes.fromhex("a5000000")), b"[sample]"):
            self.assertFalse(classify(data)["reset_acknowledged"])
        with self.assertRaisesRegex(ValueError, "normal reset response"):
            self.run_boot(self.after, b"[sample]")
        self.assertEqual(self.line.tx, RESET)
        self.assertEqual((self.out / "rx.uart").read_bytes(), b"[sample]")

    def test_unexpected_binary_before_reset(self):
        self.line.pending.extend(OK[19:31])
        with self.assertRaisesRegex(ValueError, "binary data"):
            self.run_boot(self.after, integrated=True)
        self.assertFalse(self.line.tx)
