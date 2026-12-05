"""Run the fixed-span ACPU transfer against a RAM model of the documented loader protocol."""
import binascii
import struct
import tempfile
import unittest
from pathlib import Path

from loader_download import START, SPAN, XIP, FOTA, SAMPLE, ERASED, download_command, scratch_test, transmit


class Loader:
    def __init__(self, image, refuse=False, drop_seq=None, scratch=False):
        self.image = image
        self.refuse = refuse
        self.drop_seq = drop_seq
        self.seq = 0
        self.offset = 0
        self.pending = bytearray()
        self.ended = False
        self.completed = False
        self.scratch = scratch
        self.rx = bytearray()
        self.tx = bytearray()

    def send(self, data):
        if data[:4] == bytes.fromhex("efbeadde"):
            assert not self.seq and not self.pending
            assert struct.unpack("<IHBBIIIBBH", data)[:-1] == (0xdeadbeef, 24, 0xd2, 0x2d,
                    XIP + (FOTA if self.scratch else START), len(self.image), len(self.image), 0, 255)
            assert int.from_bytes(data[-2:], 'little') == binascii.crc_hqx(data[:-2], 0)
            ack = bytes.fromhex('efbeadde0c00e11e') + (b'\xa5\x01' if self.refuse else b'\x5a\xa5')
            self.pending += ack + struct.pack('<H', binascii.crc_hqx(ack,0))
            if not self.refuse:
                self.pending += b'C'
        elif data == b'\x04':
            assert self.offset == len(self.image)
            self.ended = True
            self.pending += b'\x06\x06C'
        else:
            flag, seq, inverse = data[:3]
            payload = data[3:-2]
            assert seq + inverse == 255 and binascii.crc_hqx(payload,0) == int.from_bytes(data[-2:],'big')
            if flag == 1:
                assert seq == 0 and len(payload) == 128
                if self.seq == 0:
                    name = b'scratch.bin' if self.scratch else b'application_signed.bin'
                    assert payload == (name + b'\0' + hex(len(self.image)).encode()).ljust(128, b'\0')
                    self.seq = 1
                    self.pending += b'\x06C'
                else:
                    assert self.ended and not any(payload)
                    self.completed = True
                    self.pending += b'\x06'
            else:
                assert flag == 2 and seq == self.seq % 256 and len(payload)==1024
                assert payload == self.image[self.offset:self.offset+1024]
                self.offset += 1024
                self.pending += b'\x15' if self.seq == self.drop_seq else b'\x06'
                self.seq += 1

    def take(self, count, seconds):
        assert len(self.pending) >= count
        out = bytes(self.pending[:count])
        del self.pending[:count]
        return out

    def ack(self, seconds):
        assert self.completed and not self.pending
        return 0x5a, 0xa5


class Downloads(unittest.TestCase):
    image = bytes([i%251 for i in range(1024)]) * (SPAN//1024)

    def test_application_transfer(self):
        m = Loader(self.image)
        transmit(m, self.image, lambda *a, **kw: None)
        self.assertEqual(m.offset, 1146880)
        self.assertTrue(m.completed)

    def test_refusal_and_block_failure(self):
        for m in (Loader(self.image, refuse=True), Loader(self.image, drop_seq=258)):
            with self.assertRaises(ValueError):
                transmit(m, self.image, lambda *a, **kw: None)
            self.assertFalse(m.completed)

    def test_reject_wrong_size_before_command(self):
        m = Loader(self.image)
        with self.assertRaises(ValueError):
            transmit(m, self.image[:-1], lambda *a, **kw: None)
        self.assertFalse(m.pending)
        self.assertEqual(len(download_command()), 24)

    def test_fixed_sector_restore_and_preserve_first_failure(self):
        for mismatch in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                m = Loader(SAMPLE, scratch=True)
                reads = []
                def upload(line, addr, size):
                    self.assertEqual((addr, size), (FOTA, 4096))
                    reads.append(len(reads))
                    if len(reads) == 1:
                        return ERASED
                    self.assertTrue(line.completed)
                    if len(reads) == 2:
                        line.__init__(ERASED, scratch=True)
                        return bytes(4096) if mismatch else SAMPLE
                    return ERASED
                out = Path(tmp) / 'results'
                if mismatch:
                    with self.assertRaisesRegex(ValueError, 'data mismatch'):
                        scratch_test(m, upload, out)
                else:
                    scratch_test(m, upload, out)
                self.assertEqual((out/'restored.bin').read_bytes(), ERASED)

    def test_sector_refuses_nonempty_preimage(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = Loader(SAMPLE, scratch=True)
            with self.assertRaisesRegex(ValueError, 'not erased'):
                scratch_test(m, lambda *args: bytes(4096), Path(tmp) / 'results')
            self.assertEqual(m.seq, 0)


if __name__ == '__main__':
    unittest.main()
