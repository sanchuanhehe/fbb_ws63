import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from hci_mailbox_evidence import (ELEMENT, HEADER, Mailbox, RING_BYTES, compare_fixed_mode1, group_reply,
                                  reply_envelope, reply_packet, send_packet, vendor_exchange)


CAPACITY = RING_BYTES - HEADER.size


def fixture(read, write, empty, *elements):
    ring = bytearray(CAPACITY)
    for offset, data in elements:
        record = ELEMENT.pack(77, 1, len(data)) + data
        for index, value in enumerate(record):
            ring[(offset + index) % CAPACITY] = value
    return Mailbox(HEADER.pack(2, 0, 1, empty, read, write, CAPACITY) + ring, 2, 0)


class HciMailboxTest(unittest.TestCase):
    def test_wrapped_command_and_later_record_already_retired(self):
        command = b'\xa1\x02\x28\x02\x00\x08\x10'
        later = b'\xa1\x03\x14\x01\x00\x01'
        start = CAPACITY - 5
        box = fixture(16, 16, 1, (start, command), (6, later))
        self.assertEqual(box.retired_suffix(send_packet), [6, start])
        self.assertEqual(box.packet(start)[0], command)

    def test_pending_command_is_not_proved_retired(self):
        command = b'\xa1\x02\x28\x02\x00\x08\x10'
        box = fixture(10, 21, 0, (10, command))
        self.assertEqual(box.packet(10)[0], command)
        self.assertEqual(box.retired_suffix(send_packet), [])

    def test_no_cursor_inference_across_an_unframed_gap(self):
        command = b'\xa1\x02\x28\x02\x00\x08\x10'
        box = fixture(30, 30, 1, (10, command))
        self.assertEqual(box.retired_suffix(send_packet), [])

    def test_reply_requires_right_event_and_opcode(self):
        # Original 0x2811 result body from the successful isolated control.
        body = bytes.fromhex('112801000801a200')
        inner = b'\xa2' + struct.pack('<HH', 2, len(body)) + body
        message = struct.pack('<HH', len(inner), 0) + inner
        self.assertEqual(group_reply(message, 0x2811), dict(event=2, credit=1, status=0, length=8))
        self.assertIsNone(group_reply(message, 0x2802))
        self.assertIsNone(group_reply(message[:-1], 0x2811))
        self.assertIsNone(group_reply(message[:5] + b'\x09' + message[6:], 0x2811))
        prefixed = struct.pack('<HH', len(inner) + 4, 4) + bytes(4) + inner
        self.assertTrue(reply_packet(prefixed))
        self.assertEqual(group_reply(prefixed, 0x2811), group_reply(message, 0x2811))

    def test_invalid_empty_cursor(self):
        with self.assertRaisesRegex(ValueError, 'invalid mailbox'):
            fixture(3, 4, 1)

    def test_short_a2_remains_observable_without_counting_as_command_completion(self):
        message = bytes.fromhex('08000000a20200030000d701')
        self.assertEqual(reply_envelope(message), (2, bytes.fromhex('00d701')))
        self.assertIsNone(group_reply(message, 0xfc0b))
        self.assertIsNone(group_reply(message, 0xd700))
        self.assertIsNone(reply_envelope(message[:-1]))

    def test_vendor_delete_requires_unique_retired_command_and_equal_raw_completion(self):
        command = bytes.fromhex('a10428010008')
        body = bytes.fromhex('0428010008')
        inner = b'\xa2' + struct.pack('<HH', 2, len(body)) + body
        reply = struct.pack('<HH', len(inner), 0) + inner
        receipt = dict(events=1, reason=0, length=len(body), prefix=body.hex(), truncated=False)
        record = dict(remove_ingress=dict(receipt, reason=2), remove_result=receipt)
        tx = fixture(10, 10, 1, (0, command))
        retired = tx.retired_suffix(send_packet)
        passed = vendor_exchange(tx, retired, {20: reply}, record, 'remove', 0x2804, command)
        self.assertTrue(passed['confirmed'])
        for suffix, packets, snapshot in (
                ([], {20: reply}, record),
                (retired, {20: reply, 40: reply}, record),
                (retired, {20: reply}, dict(record, remove_result=dict(receipt, prefix='0428010009')))):
            with self.subTest(suffix=suffix, packets=packets, snapshot=snapshot):
                result = vendor_exchange(tx, suffix, packets, snapshot, 'remove', 0x2804, command)
                self.assertFalse(result['confirmed'])

    def test_fixed_mode1_comparison_requires_matching_body_and_controller(self):
        reference = dict(tx_peer_cursor_past_unique_match=True, rx_matching_status_or_complete={},
                         host_controller_ingress=dict(events=0),
                         host_retirement=dict(events=1, reason=0x102, length=6, prefix='0d0002280000'))
        with TemporaryDirectory() as directory:
            standard, vendor = Path(directory) / 'standard', Path(directory) / 'vendor'
            for path in (standard, vendor):
                path.mkdir()
                (path / 'bt-live-code-info.bin').write_bytes(b'same')
            for identity, prefix, event, rounds_match in (
                    (b'same', 'a111280300080001', {}, True),
                    (b'other', 'a111280300080001', {}, False),
                    (b'same', 'a111280300080002', {}, False),
                    (b'same', 'a111280300080001', {5: dict(status=0)}, False)):
                with self.subTest(identity=identity, prefix=prefix, event=event):
                    (vendor / 'bt-live-code-info.bin').write_bytes(identity)
                    with (patch('hci_mailbox_evidence.inspect', side_effect=[
                            dict(reference, rx_matching_status_or_complete=event),
                            dict(vendor_transport_confirmed=True)]),
                          patch('hci_mailbox_evidence.native_controller_record', side_effect=[
                            dict(set_transport=dict(calls=1, returns=1, status=0, truncated=False,
                                                    length=7, wire='a1022802000801')),
                            dict(set_transport=dict(calls=1, returns=1, status=0, truncated=False,
                                                    length=8, wire=prefix))])):
                        result = compare_fixed_mode1((standard, standard, b'std'), (vendor, vendor, b'vnd'))
                        self.assertEqual(result['comparison_confirmed'], rounds_match)


if __name__ == '__main__':
    unittest.main()
