"""Correlate the pinned Hi3372 group HCI snapshot with retired IPC rings."""

import argparse
import hashlib
import json
import struct
from pathlib import Path

from observe_3372 import native_controller_record


HEADER = struct.Struct('<BBBBHHI')
ELEMENT = struct.Struct('<BBH')
PIPES = {'tx': (2, 0, 0x87000000, 0x87000200), 'rx': (0, 2, 0x87000e00, 0x87001000)}
HCI = 77
RING_BYTES = 3072
STANDARD_MODE_OFFSET = 7  # After the five-byte A1 wrapper.


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Mailbox:
    def __init__(self, data, source, dest):
        if len(data) != RING_BYTES:
            raise ValueError('wrong mailbox span')
        src, dst, channel, empty, self.read, self.write, size = HEADER.unpack_from(data)
        if ((src, dst, channel) != (source, dest, 1) or size != len(data) - HEADER.size or
                empty not in (0, 1) or max(self.read, self.write) >= size or
                (empty and self.read != self.write)):
            raise ValueError('invalid mailbox header')
        self.empty = bool(empty)
        self.size = size
        self.data = data[HEADER.size:] * 2

    def packet(self, offset):
        message, priority, length = ELEMENT.unpack_from(self.data, offset)
        if message != HCI or priority != 1 or not 0 < length <= self.size - ELEMENT.size:
            return None
        span = ELEMENT.size + length
        return self.data[offset + ELEMENT.size:offset + span], span

    def retired_suffix(self, valid):
        """Follow uniquely framed HCI records backward from the current read cursor."""
        pending = 0 if self.empty else ((self.write - self.read) % self.size or self.size)
        predecessors = {}
        for offset in range(self.size):
            element = self.packet(offset)
            if element is not None and valid(element[0]):
                _, span = element
                predecessors.setdefault((offset + span) % self.size, []).append((offset, span))
        suffix = []
        cursor = self.read
        budget = self.size - pending
        while len(predecessors.get(cursor, ())) == 1:
            offset, span = predecessors[cursor][0]
            if span > budget:
                break
            suffix.append(offset)
            cursor = offset
            budget -= span
        return suffix


def send_packet(data):
    return len(data) >= 5 and data[0] == 0xa1 and int.from_bytes(data[3:5], 'little') == len(data) - 5


def reply_packet(data):
    if len(data) < 5:
        return False
    length, skip = struct.unpack_from('<HH', data)
    return length == len(data) - 4 and skip < length


def group_reply(data, opcode):
    if not reply_packet(data):
        return None
    start = reply_offset(data)
    if len(data) - start < 9 or data[start] != 0xa2:
        return None
    event, size, actual, credit, status = struct.unpack_from('<HHHBB', data, start + 1)
    if size == len(data) - start - 5 and event in (1, 2) and opcode == actual:
        return dict(event=event, credit=credit, status=status, length=size)
    return None


def reply_offset(data):
    return 4 + int.from_bytes(data[2:4], 'little')


def capture(directory, direction):
    source, dest, control, address = PIPES[direction]
    data = (directory / 'mailbox.bin').read_bytes()
    if any((directory / f'mailbox-{edge}.bin').read_bytes() != data[:HEADER.size] for edge in ('before', 'after')):
        raise ValueError('mailbox header changed during capture')
    if struct.unpack('<2I', (directory / f'{direction}-pointers.bin').read_bytes()) != (control, address):
        raise ValueError('live IPC pointers do not match the selected pipe')
    config = (directory / f'{direction}-config.bin').read_bytes()
    if struct.unpack('<BBBBIIBBBBII', config) != (
            source, dest, 0, 0, control, 512, source, dest, 1, 0, address, RING_BYTES):
        raise ValueError('live IPC configuration does not match')
    for name in ('acpu', 'bt'):
        expected = (directory / f'{name}-expected-code-info.bin').read_bytes()
        if len(expected) != 72 or expected != (directory / f'{name}-live-code-info.bin').read_bytes():
            raise ValueError(f'{name} code identity mismatch')
    log = (directory / 'records.log').read_text().splitlines()
    if 'PEER_STAGE_OK=retired' not in log:
        raise ValueError('read did not confirm resuming the main CPU')
    mailbox = Mailbox(data, source, dest)
    identity = dict(address=address, read=mailbox.read, write=mailbox.write, empty=mailbox.empty,
                    sha256=sha(data))
    return mailbox, identity


def inspect(tx_dir, rx_dir, reference):
    for path in (tx_dir, rx_dir):
        if (path / 'native-controller.bin').read_bytes() != reference:
            raise ValueError('live HCI record differs from the frozen reference')
    record = native_controller_record(reference)
    transport = record['set_transport']
    expected = bytes.fromhex(transport['wire'])
    if ((transport['calls'], transport['returns'], transport['status'], transport['truncated'])
            != (1, 1, 0, False) or not send_packet(expected) or transport['length'] != len(expected)
            or expected[5:].hex() != record['sent_wire']):
        raise ValueError('expected a single attributed Host command')
    opcode, = struct.unpack_from('<H', expected, 1)
    if opcode != 0x2802 or len(expected) != 40 or expected[5 + STANDARD_MODE_OFFSET] != 1:
        raise ValueError('expected the frozen resource mode 1 standard command')
    tx, tx_identity = capture(tx_dir, 'tx')
    rx, rx_identity = capture(rx_dir, 'rx')
    for path in (tx_dir, rx_dir):
        tl = (path / 'tl-functions.bin').read_bytes()
        if len(tl) != 16 or struct.unpack_from('<I', tl, 12)[0] != 0x700d5f18:
            raise ValueError('unexpected linked Host transport')
    tx_candidates = [offset for offset in range(tx.size) if tx.packet(offset) == (expected, len(expected) + ELEMENT.size)]
    retired = tx.retired_suffix(send_packet)
    offsets = [offset for offset in tx_candidates if offset in retired]
    rx_retired = rx.retired_suffix(reply_packet)
    rx_packets = {offset: rx.packet(offset)[0] for offset in rx_retired}
    replies = {offset: reply for offset, packet in rx_packets.items()
               if (reply := group_reply(packet, opcode)) is not None}
    return dict(opcode=f'{opcode:#06x}', resource_mode=1, record_sha256=sha(reference), tx=tx_identity,
                tx_candidates=tx_candidates, tx_retired_matches=offsets,
                tx_retired_suffix_records=len(retired),
                tx_peer_cursor_past_unique_match=len(tx_candidates) == len(offsets) == 1,
                rx=rx_identity, rx_retired_suffix_records=len(rx_retired), rx_a2_records=sum(
                    packet[reply_offset(packet)] == 0xa2 for packet in rx_packets.values()),
                rx_matching_status_or_complete=replies, rx_complete_transaction_history=False,
                host_retirement=record['set_result'], host_controller_ingress=record['set_ingress'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tx_capture', type=Path)
    parser.add_argument('rx_capture', type=Path)
    parser.add_argument('retired_hci', type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.tx_capture, args.rx_capture, args.retired_hci.read_bytes()), indent=2))
