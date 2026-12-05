import binascii
import hashlib
import unittest
from unittest.mock import patch

from loader_upload import Line
import rom_loader as r
from rom_handshake import ACK, first_ack


def result(code, flag):
    prefix = ACK + bytes((code, flag))
    return prefix + binascii.crc_hqx(prefix, 0).to_bytes(2, "little")


class Replay(Line):
    def __init__(self, data):
        super().__init__(None)
        self.data = bytearray(data)

    def take(self, n, seconds=3):
        if len(self.pending) < n:
            msg = self.data[:n - len(self.pending)]
            del self.data[:len(msg)]
            self.rx.extend(msg)
            self.pending.extend(msg)
        if len(self.pending) < n:
            raise TimeoutError
        msg = bytes(self.pending[:n])
        del self.pending[:n]
        return msg

    def send(self, data):
        self.tx.extend(data)


class SignedLoader(unittest.TestCase):
    def test_live_receiver_requires_same_handshake(self):
        ok = result(0x5a, 0)
        raw = ok + ok[:4]
        record = dict(ack=first_ack(raw, 0)[0], rx_sha256=hashlib.sha256(raw).hexdigest())
        line = Replay(ok[4:] + b"\xff\xfaC")
        r.ready(line, record, raw)
        for stream in (b"STA", result(0xa5, 0), b""):
            with self.assertRaises((ValueError, TimeoutError)):
                r.ready(Replay(stream), record, raw)
        for broken in (record | {"rx_sha256": "0"*64}, record | {"ack": None}):
            with self.assertRaises(ValueError):
                r.ready(Replay(b"C"), broken, raw)

    def test_signed_loader_requires_ordered_banner_and_own_final_status(self):
        image = bytes(range(256)) * 120
        notes = b"".join(r.BANNERS)
        good = result(0x5a, 0xa5)
        acked = b"\x06" * 31 + b"C\x06"
        with patch.object(r, "LOADER", hashlib.sha256(image).hexdigest()):
            line = Replay(acked + notes + good)
            self.assertEqual(r.signed_loader(line, image), (0x5a, 0xa5))
            board_eot = b"\x06" * 33 + b"C\x06"
            self.assertEqual(r.signed_loader(Replay(board_eot + notes + good), image), (0x5a, 0xa5))
            frames = line.tx
            self.assertEqual(frames[:3], bytes((1, 0, 255)))
            for i in range(30):
                start = 133 + 1029*i
                self.assertEqual(frames[start:start+1029], r.packet(i + 1, image[i*1024:(i+1)*1024]))
            self.assertEqual(frames[133+30*1029:], b"\x04" + r.packet(0, bytes(128)))
            for tail in (notes + result(0x5a, 0), good, b"".join(reversed(r.BANNERS)) + good,
                         notes + good[:-1] + b"\0"):
                with self.assertRaises(ValueError):
                    r.signed_loader(Replay(acked + tail), image)
            with self.assertRaises(ValueError):
                r.signed_loader(Replay(b"\x15"), image)
            empty = Replay(b"")
            with self.assertRaises(ValueError):
                r.signed_loader(empty, image[:-1])
            self.assertEqual(empty.tx, b"")


if __name__ == "__main__":
    unittest.main()
