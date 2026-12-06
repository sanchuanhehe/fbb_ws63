"""Correlate the pinned Hi3372 group HCI snapshot with retired IPC rings."""

import argparse
import hashlib
import json
import struct
from pathlib import Path

from observe_3372 import native_acb_offset_record, native_controller_record


HEADER = struct.Struct('<BBBBHHI')
ELEMENT = struct.Struct('<BBH')
PIPES = {'tx': (2, 0, 0x87000000, 0x87000200), 'rx': (0, 2, 0x87000e00, 0x87001000)}
HCI = 77
RING_BYTES = 3072
STANDARD_MODE_OFFSET = 7  # After the five-byte A1 wrapper.
VENDOR_MODE_OFFSET = 8
# btsdk_tl_send_data_test in the pinned standard and vendor ACPU ELFs.
STANDARD_TRANSPORT = 0x700d5f18
VENDOR_TRANSPORT = 0x700d5e80
STOCK_OFFSET_TRANSPORT = 0x700d6a70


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
    envelope = reply_envelope(data)
    if envelope is not None:
        event, body = envelope
        if len(body) >= 4 and event in (1, 2) and opcode == int.from_bytes(body[:2], 'little'):
            return dict(event=event, credit=body[2], status=body[3], length=len(body))
    return None


def reply_offset(data):
    return 4 + int.from_bytes(data[2:4], 'little')


def reply_envelope(data):
    if not reply_packet(data):
        return None
    start = reply_offset(data)
    if len(data) - start < 5 or data[start] != 0xa2:
        return None
    event, size = struct.unpack_from('<HH', data, start + 1)
    body = data[start + 5:]
    return (event, body) if size == len(body) else None


def capture(directory, direction):
    source, dest, control, address = PIPES[direction]
    prefix = f'{direction}-' if (directory / f'{direction}-mailbox.bin').exists() else ''
    data = (directory / f'{prefix}mailbox.bin').read_bytes()
    if any((directory / f'{prefix}mailbox-{edge}.bin').read_bytes() != data[:HEADER.size]
           for edge in ('before', 'after')):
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
    if not any(stage in log for stage in ('PEER_STAGE_OK=retired', 'PEER_STAGE_OK=offset-ipc')):
        raise ValueError('read did not confirm resuming the main CPU')
    mailbox = Mailbox(data, source, dest)
    identity = dict(address=address, read=mailbox.read, write=mailbox.write, empty=mailbox.empty,
                    sha256=sha(data))
    return mailbox, identity


def attributed_command(transport):
    expected = bytes.fromhex(transport['wire'])
    if ((transport['calls'], transport['returns'], transport['status'], transport['truncated'])
            != (1, 1, 0, False) or not send_packet(expected) or transport['length'] != len(expected)):
        raise ValueError('expected a single attributed Host command')
    return expected


def exact_command_offsets(tx, retired, expected):
    candidates = [offset for offset in range(tx.size)
                  if tx.packet(offset) == (expected, len(expected) + ELEMENT.size)]
    return candidates, [offset for offset in candidates if offset in retired]


def vendor_exchange(tx, retired, rx_packets, record, name, opcode, expected):
    candidates, offsets = exact_command_offsets(tx, retired, expected)
    matching = {}
    for offset, packet in rx_packets.items():
        decoded = group_reply(packet, opcode)
        if decoded is not None:
            matching[offset] = dict(decoded, body=packet[reply_offset(packet) + 5:].hex())
    ingress = record[f'{name}_ingress']
    terminal = record[f'{name}_result']
    confirmed = False
    if len(matching) == 1:
        reply = next(iter(matching.values()))
        body = dict(events=1, length=reply['length'], prefix=reply['body'], truncated=False)
        confirmed = (len(candidates) == len(offsets) == 1 and reply['event'] == 2 and reply['status'] == 0
                     and ingress == dict(body, reason=2) and terminal == dict(body, reason=0))
    return dict(opcode=f'{opcode:#06x}', tx_candidates=candidates, tx_retired_matches=offsets,
                rx_matching_status_or_complete=matching, host_controller_ingress=ingress,
                host_retirement=terminal, confirmed=confirmed)


def inspect(tx_dir, rx_dir, reference, *, vendor_fixed=False):
    linked_transport = VENDOR_TRANSPORT if vendor_fixed else STANDARD_TRANSPORT
    for name in ('acpu', 'bt'):
        filename = f'{name}-expected-code-info.bin'
        if (tx_dir / filename).read_bytes() != (rx_dir / filename).read_bytes():
            raise ValueError(f'{name} code identity differs between ring captures')
    for path in (tx_dir, rx_dir):
        if (path / 'native-controller.bin').read_bytes() != reference:
            raise ValueError('live HCI record differs from the frozen reference')
        tl = (path / 'tl-functions.bin').read_bytes()
        if len(tl) != 16 or struct.unpack_from('<I', tl, 12)[0] != linked_transport:
            raise ValueError('unexpected linked Host transport')
    record = native_controller_record(reference)
    if not record.get('initialized') or record.get('version') != (5 if vendor_fixed else 6):
        raise ValueError('unexpected resource mode 1 HCI snapshot layout')
    expected = attributed_command(record['set_transport'])
    opcode = 0x2811 if vendor_fixed else 0x2802
    if (expected[:5] != struct.pack('<BHH', 0xa1, opcode, 36 if vendor_fixed else 35)
            or expected[5:].hex() != record['sent_wire']
            or expected[5 + (VENDOR_MODE_OFFSET if vendor_fixed else STANDARD_MODE_OFFSET)] != 1):
        raise ValueError('expected the selected resource mode 1 fixed command')
    tx, tx_identity = capture(tx_dir, 'tx')
    rx, rx_identity = capture(rx_dir, 'rx')
    retired = tx.retired_suffix(send_packet)
    rx_retired = rx.retired_suffix(reply_packet)
    rx_packets = {offset: rx.packet(offset)[0] for offset in rx_retired}
    if vendor_fixed:
        remove = attributed_command(record['remove_transport'])
        if remove != struct.pack('<BHHB', 0xa1, 0x2804, 1, expected[5]):
            raise ValueError('remove command does not target the configured group')
        configured = vendor_exchange(tx, retired, rx_packets, record, 'set', opcode, expected)
        removed = vendor_exchange(tx, retired, rx_packets, record, 'remove', 0x2804, remove)
        configure_before_remove = False
        if configured['confirmed'] and removed['confirmed']:
            configure_before_remove = (
                retired.index(configured['tx_retired_matches'][0]) > retired.index(removed['tx_retired_matches'][0])
                and rx_retired.index(next(iter(configured['rx_matching_status_or_complete'])))
                > rx_retired.index(next(iter(removed['rx_matching_status_or_complete']))))
        return dict(resource_mode=1, record_sha256=sha(reference), tx=tx_identity, rx=rx_identity,
                    tx_retired_suffix_records=len(retired), rx_retired_suffix_records=len(rx_retired),
                    rx_complete_transaction_history=False, configured=configured, removed=removed,
                    vendor_transport_confirmed=configure_before_remove)
    tx_candidates, offsets = exact_command_offsets(tx, retired, expected)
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


def compare_fixed_mode1(standard, vendor):
    """Compare two independently captured boots of the same Controller."""
    standard_tx, standard_rx, standard_hci = standard
    vendor_tx, vendor_rx, vendor_hci = vendor
    reference = inspect(standard_tx, standard_rx, standard_hci)
    control = inspect(vendor_tx, vendor_rx, vendor_hci, vendor_fixed=True)
    filename = 'bt-live-code-info.bin'
    controller_matches = (standard_tx / filename).read_bytes() == (vendor_tx / filename).read_bytes()
    standard_command = attributed_command(native_controller_record(standard_hci)['set_transport'])
    vendor_command = attributed_command(native_controller_record(vendor_hci)['set_transport'])
    # 0x2811 alone carries the extra byte immediately after the set ID.
    body_matches = vendor_command[6] == 0 and standard_command[5:] == vendor_command[5:6] + vendor_command[7:]
    timeout = reference['host_retirement']
    standard_timeout = (reference['tx_peer_cursor_past_unique_match'] and
                        not reference['rx_matching_status_or_complete'] and
                        reference['host_controller_ingress']['events'] == 0 and
                        (timeout['events'], timeout['reason'], timeout['length'], timeout['prefix']) ==
                        (1, 0x102, 6, '0d0002280000'))
    return dict(resource_mode=1, controller_code_info_matches=controller_matches,
                comparable_command_bodies=body_matches, standard_host_timeout_observed=standard_timeout,
                comparison_confirmed=(controller_matches and body_matches and standard_timeout and
                                      control['vendor_transport_confirmed']),
                standard=reference, vendor=control)


def inspect_stock_offset(tx_dir, rx_dir, reference):
    record = native_acb_offset_record(reference)
    if not record.get('initialized'):
        raise ValueError('missing stock ACB offset snapshot')
    expected = attributed_command(dict(calls=record['sends'], returns=record['returns'], status=record['send_rc'],
                                      truncated=False, length=11, wire=record['wire']))
    if expected != bytes.fromhex('a10bfc0600050128000000'):
        raise ValueError('unexpected stock ACB offset request')
    for name in ('acpu', 'bt'):
        filename = f'{name}-expected-code-info.bin'
        if (tx_dir / filename).read_bytes() != (rx_dir / filename).read_bytes():
            raise ValueError(f'{name} code identity differs between ring captures')
    for directory in (tx_dir, rx_dir):
        if (directory / 'acb-offset.bin').read_bytes() != reference:
            raise ValueError('live ACB offset record differs from the frozen reference')
        slots = (directory / 'tl-functions.bin').read_bytes()
        if len(slots) != 16 or struct.unpack_from('<I', slots, 12)[0] != STOCK_OFFSET_TRANSPORT:
            raise ValueError('unexpected linked ACB offset Host transport')
    tx, tx_identity = capture(tx_dir, 'tx')
    rx, rx_identity = capture(rx_dir, 'rx')
    retired = tx.retired_suffix(send_packet)
    rx_packets = {offset: rx.packet(offset)[0] for offset in rx.retired_suffix(reply_packet)}
    result = vendor_exchange(tx, retired, rx_packets, dict(offset_ingress=record['ingress'],
                             offset_result=record['retirement']), 'offset', 0xfc0b, expected)
    result['confirmed'] = result['confirmed'] and record['confirmed']
    envelopes = []
    for offset, packet in rx_packets.items():
        envelope = reply_envelope(packet)
        if envelope is not None:
            event, body = envelope
            envelopes.append(dict(offset=offset, event=event, body=body.hex()))
    return dict(**result, record_sha256=sha(reference), tx=tx_identity, rx=rx_identity,
                tx_peer_cursor_past_unique_match=len(result['tx_candidates']) == len(result['tx_retired_matches']) == 1,
                tx_retired_suffix_records=len(retired), rx_retired_suffix_records=len(rx_packets),
                rx_a2_envelopes=envelopes, rx_complete_transaction_history=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tx_capture', type=Path)
    parser.add_argument('rx_capture', type=Path)
    parser.add_argument('retired_hci', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--vendor-fixed', action='store_true', help='correlate vendor configure and remove')
    mode.add_argument('--stock-acb-offset', action='store_true', help='correlate the stock offset and raw reply envelopes')
    parser.add_argument('--against-standard', type=Path, nargs=3, metavar=('TX', 'RX', 'HCI'),
                        help='compare the vendor control with a captured standard mode-1 trial')
    args = parser.parse_args()
    if args.against_standard:
        if not args.vendor_fixed:
            parser.error('--against-standard requires --vendor-fixed')
        tx, rx, hci = args.against_standard
        evidence = compare_fixed_mode1((tx, rx, hci.read_bytes()),
                                       (args.tx_capture, args.rx_capture, args.retired_hci.read_bytes()))
    elif args.stock_acb_offset:
        evidence = inspect_stock_offset(args.tx_capture, args.rx_capture, args.retired_hci.read_bytes())
    else:
        evidence = inspect(args.tx_capture, args.rx_capture, args.retired_hci.read_bytes(),
                           vendor_fixed=args.vendor_fixed)
    print(json.dumps(evidence, indent=2))
    if args.vendor_fixed and not evidence.get('comparison_confirmed' if args.against_standard else
                                              'vendor_transport_confirmed'):
        raise SystemExit(1)
    if args.stock_acb_offset and not evidence['confirmed']:
        raise SystemExit(1)
