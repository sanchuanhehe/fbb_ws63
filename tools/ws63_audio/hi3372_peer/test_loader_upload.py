import binascii
import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from loader_upload import (ACK, START, SPAN, CAP_SPAN, HOST_PATH_SPAN, MEDIA_SPAN, HOST_TAIL_SPAN, HOST_START_SPAN,
                           CCM_SELECTOR_SPAN, GROUP_INSTALL_SPAN, REGIONS, command, upload, verify_export)


def packet(seq, data, prefix=2):
    h = bytes((prefix, seq & 255, ~seq & 255))
    return h + data + struct.pack(">H", binascii.crc_hqx(data, 0))


class FakeLine:
    def __init__(self, source, damaged=False):
        self.tx = []
        meta = (b"upload.bin\0" + hex(len(source)).encode()).ljust(128, b'\0')
        self.stream = bytearray(packet(0, meta, 1))
        for i in range(0, len(source), 1024):
            body = packet(i // 1024 + 1, source[i:i + 1024])
            if damaged and i == 0:
                body = body[:-1] + bytes([body[-1] ^ 1])
            self.stream.extend(body)
        self.stream.extend(b'\x04' + packet(0, bytes(125) + bytes.fromhex("310145"), 1))
        self.acks = [(0x5a, 0), (0x5a, 0xa5)]

    def ack(self):
        return self.acks.pop(0)

    def take(self, n):
        b = bytes(self.stream[:n])
        del self.stream[:n]
        if len(b) != n:
            raise ValueError("fixture exhausted")
        return b

    def send(self, data):
        self.tx.append(data)


class ExportTest(unittest.TestCase):
    def test_extra_sector_evidence_is_the_actual_b4_exchange(self):
        self.check_export(START + SPAN, CAP_SPAN - SPAN)

    def test_media_reads_all_five_added_sectors_or_exact_whole_span(self):
        self.assertEqual((START + HOST_PATH_SPAN, START + MEDIA_SPAN), (0x14c000, 0x151000))
        self.check_export(0x14c000, 5 * 4096)
        self.check_export(START, MEDIA_SPAN)
        for offset, size in ((0x14c000, 4096), (0x14c000, 4 * 4096), (0x14d000, 5 * 4096),
                             (START, MEDIA_SPAN - 4096), (START, MEDIA_SPAN + 1)):
            with self.assertRaises(ValueError):
                command(offset, size)

    def test_host_tail_reads_only_its_exact_sector_or_full_expanded_span(self):
        self.assertEqual((START + MEDIA_SPAN, START + HOST_TAIL_SPAN), (0x151000, 0x152000))
        self.check_export(0x151000, 4096)
        self.check_export(START, HOST_TAIL_SPAN)
        for offset, size in ((0x150000,4096), (0x151000,8192), (START, HOST_TAIL_SPAN - 1)):
            with self.assertRaises(ValueError):
                command(offset, size)

    def test_handoff_reuses_full_start_window_including_unsigned_tail(self):
        self.assertEqual(REGIONS["host-start-span"], (START, 294 * 4096))
        for signed_bytes in (1201328, 1202032):
            with self.assertRaises(ValueError):
                command(START, signed_bytes)

    def test_host_start_reads_only_its_exact_sector_or_full_expanded_span(self):
        self.assertEqual((START + HOST_TAIL_SPAN, START + HOST_START_SPAN), (0x152000, 0x153000))
        self.check_export(0x152000, 4096)
        self.check_export(START, HOST_START_SPAN)
        for offset, size in ((0x152000,4095), (0x152000,8192), (START, HOST_START_SPAN - 1)):
            with self.assertRaises(ValueError):
                command(offset, size)

    def test_group_install_separate_export_and_exact_application_range(self):
        self.assertEqual(REGIONS["group-install-extra"], (0x153000,4096))
        self.assertEqual(START + GROUP_INSTALL_SPAN, 0x154000)
        self.check_export(0x153000,4096)
        self.check_export(START,GROUP_INSTALL_SPAN)
        self.assertEqual(REGIONS["group-install-span"], (START, 295 * 4096))
        for offset,size in ((0x153000,4095), (0x153000,8192), (START,1205392), (START,GROUP_INSTALL_SPAN+1)):
            with self.assertRaises(ValueError):
                command(offset, size)

    def test_ccm_selector_only_adds_the_296th_sector_and_full_window(self):
        self.assertEqual(REGIONS["ccm-selector-extra"], (0x154000,4096))
        self.assertEqual(REGIONS["ccm-selector-span"], (START,296 * 4096))
        self.assertEqual(START+CCM_SELECTOR_SPAN, 0x155000)
        self.check_export(0x154000,4096)
        self.check_export(START,CCM_SELECTOR_SPAN)
        for offset,size in ((0x154000,4095), (0x154000,8192), (0x155000,4096),
                            (START,1208976), (START,CCM_SELECTOR_SPAN+4096)):
            with self.assertRaises(ValueError):
                command(offset, size)

    def check_export(self, addr, size):
        source = bytes(range(256)) * (size // 256)
        line = FakeLine(source)
        body = bytes(line.stream)
        self.assertEqual(upload(line, addr, size), source)
        ack = bytes.fromhex("efbeadde0c00e11e5aa5dac7")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "flash.bin"
            path.write_bytes(source)
            (root / "rx.uart").write_bytes(ack + body + ack)
            (root / "tx.uart").write_bytes(b"".join(line.tx))
            report = dict(offset=addr, size=size, matches=True, flash_bytes_written=0, xip_address=0x70000000+addr,
                          actual_sha256=hashlib.sha256(source).hexdigest())
            (root / "result.json").write_text(json.dumps(report))
            self.assertEqual(verify_export(path, addr, size), source)
            with self.assertRaisesRegex(ValueError, "wrong-region"):
                verify_export(path, START if addr != START else START + HOST_PATH_SPAN, size)
            (root / "rx.uart").write_bytes(ack + body[:135] + ack)
            with self.assertRaises(ValueError):
                verify_export(path, addr, size)

    def test_wire_command_matches_typed_loader_frame(self):
        msg = command(START, 4096)
        fields = struct.unpack("<IHBBIIH", msg)
        self.assertEqual(fields[:6], (0xdeadbeef, 18, 0xb4, 0x4b, 4096, 0x7002d000))
        self.assertEqual(fields[-1], binascii.crc_hqx(msg[:-2], 0))
        for addr, length in ((0, 4096), (START, 8), (0x7002d000, 4096), (START, SPAN + 4)):
            with self.assertRaises(ValueError):
                command(addr, length)

    def test_raw_transfer(self):
        source = bytes(range(256)) * 16
        line = FakeLine(source)
        self.assertEqual(upload(line, START, len(source)), source)
        self.assertEqual(line.tx, [command(START, 4096), b'C', b'\x06C'] + [b'\x06'] * 4 + [b'C', b'\x06'])
        self.assertEqual(line.acks, [])

    def test_crc_and_rejected_loader(self):
        line = FakeLine(bytes(4096), damaged=True)
        with self.assertRaisesRegex(ValueError, "data CRC"):
            upload(line, START, 4096)
        self.assertEqual(len(line.tx), 3)
        line = FakeLine(bytes(4096))
        line.acks[0] = (0xa5, 1)
        with self.assertRaisesRegex(ValueError, "rejected"):
            upload(line, START, 4096)
        self.assertEqual(line.tx, [command(START, 4096)])

    def test_only_terminal_filename_and_crc_define_the_empty_header(self):
        for payload, corrupt, expected in ((b"upload.bin".ljust(128, b"\0"), False, "empty filename"),
                                           (bytes(125) + bytes.fromhex("310145"), True, "data CRC")):
            line = FakeLine(bytes(4096))
            end = bytearray(packet(0, payload, 1))
            if corrupt:
                end[-1] ^= 1
            line.stream[-133:] = end
            with self.assertRaisesRegex(ValueError, expected):
                upload(line, START, 4096)
            self.assertEqual(line.tx[-1], b"C")
