#!/usr/bin/env python3
"""Read-only OPEN label trace comparison; no PCM/ISO-update acceptance waiver."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from business_review_evidence import decode_wire
from secure_pcm_evidence import _row


def decode_parameters(opcode, hexadecimal):
    """Actual counts, canonical ESTABLISH/G->T order, independent of C ABI.

    Reuse the existing standard field reader: insert a zero instant and replace
    the five tag bits by the ESTABLISH slot4 field in a LOCAL decoding copy.
    This never rewrites a device packet or implies other slot modes supported.
    """
    if type(opcode) is not int or opcode not in (0x23, 0x24):
        raise ValueError('REQ/RSP opcode required')
    if not isinstance(hexadecimal, str) or not re.fullmatch('[0-9a-fA-F]{104}', hexadecimal):
        raise ValueError('exact52B parameter packet required')
    raw = bytes.fromhex(hexadecimal)
    if raw[17] & 0x10:
        raise ValueError('reserved tag bit')
    tag = raw[17] & 15
    local = bytearray(raw[:2] + bytes(4) + raw[2:])
    local[21] = (local[21] & ~31) | 4
    value = decode_wire(local.hex())
    for lane in ('first', 'second'):
        if value[lane+'_frame'] > 13 or value[lane+'_bw'] > 2:
            raise ValueError('reserved frame/bandwidth')
        if opcode == 0x23 and (not value[lane+'_max_time'] or not value[lane+'_new_packets']):
            raise ValueError('zero actual REQ count')
        if opcode == 0x24:
            value[lane+'_max_time'] += 1
            value[lane+'_new_packets'] += 1
        value[lane+'_flush'] += 1
    if value['first_feedback'] > 34:
        raise ValueError('reserved feedback')
    if opcode == 0x24:
        value['receiver_order'] ^= 1
    for key in ('instant', 'slot', '_r0', '_r1'):
        value.pop(key)
    return dict(value, tag=tag)


def _open_trace(data, role):
    packets = []
    scopes = []
    marker = rb'\[AUDIOCTRL\] IOB_PARAMETER_PACKET '
    pattern = (marker + rb'generation=(\d+) epoch=(\d+) side=(tx|rx) opcode=(35|36) '
               rb'length=52 irq=0 bytes=([0-9a-f]{104})\r?$')
    matches = list(re.finditer(rb'^'+pattern, data, re.M))
    if len(matches) != data.count(b'[AUDIOCTRL] IOB_PARAMETER_PACKET ') or len(matches) > 8:
        raise ValueError('missing/malformed/excess control packet record')
    for m in matches:
        g, e, side, op, payload = m.groups()
        packets.append(dict(generation=int(g), epoch=int(e), side=side.decode(), opcode=int(op),
                            payload=payload.decode(), canonical=decode_parameters(int(op), payload.decode()),
                            offset=m.start()))
    fields = ('version generation epoch role sequence tag result accepted requests responses acks '
              'cancelled timeouts parent_close origin iso_update irq')
    for m in re.finditer(rb'^\[AUDIOCTRL\] IOB_PARAMETERS_SCOPE [^\r\n]+\r?$', data, re.M):
        row = _row(m[0]+b'\n', 'IOB_PARAMETERS_SCOPE', fields, 'CTRL')
        if row is None or row['version'] != 2 or row['role'] != role or row['irq'] or row['iso_update']:
            raise ValueError('invalid scope revision/identity')
        if row['origin'] != 1:
            raise ValueError('OPEN-only observer cannot certify runtime procedures')
        if (not row['generation'] or not row['epoch'] or not row['sequence'] or not 0 <= row['tag'] < 16 or
                row['result'] or row['accepted'] != 1 or row['parent_close'] or row['cancelled'] or row['timeouts'] or
                row['requests'] < row['sequence'] or row['responses'] < row['sequence'] or row['acks'] < row['sequence']):
            raise ValueError('OPEN label not successfully completed')
        rows = [p for p in packets if p['generation'] == row['generation'] and p['epoch'] == row['epoch']]
        expected = {(0x23, 'tx' if role == 0 else 'rx'), (0x24, 'rx' if role == 0 else 'tx')}
        if (len(rows) != 2 or {(p['opcode'], p['side']) for p in rows} != expected or
                any(p['offset'] >= m.start() or p['canonical']['tag'] != row['tag'] for p in rows) or
                rows[0]['canonical'] != rows[1]['canonical']):
            raise ValueError('missing/mismatched request/response before completion')
        scopes.append(dict(row, packets=rows, offset=m.start()))
    if not scopes or len(scopes) > 8 or len(scopes) != data.count(b'[AUDIOCTRL] IOB_PARAMETERS_SCOPE '):
        raise ValueError('complete bounded OPEN scopes required')
    if len(packets) != 2*len(scopes) or len({s['tag'] for s in scopes}) != len(scopes):
        raise ValueError('unscoped packets or ambiguous reused OPEN tags')
    return scopes


def open_exchange_observation(g_data, t_data):
    """Caller supplies one selected boot per board; no cross-board clock math."""
    result = dict(scope='selected OPEN-only label records; not runtime update, RF ACK capture, PCM or full acceptance',
                  full_acceptance=False, observation_pass=False)
    try:
        g, t = _open_trace(g_data, 0), _open_trace(t_data, 1)
        if len(g) != len(t):
            raise ValueError('different number of OPEN procedures')
        pairs = []
        for gs, ts in zip(g, t):
            if gs['tag'] != ts['tag']:
                raise ValueError('different OPEN tags')
            gp, tp = {p['opcode']: p for p in gs['packets']}, {p['opcode']: p for p in ts['packets']}
            if any(gp[op]['payload'] != tp[op]['payload'] for op in (0x23, 0x24)):
                raise ValueError('opposite endpoint bytes differ')
            pairs.append(dict(g_generation=gs['generation'], g_epoch=gs['epoch'], g_sequence=gs['sequence'],
                              t_generation=ts['generation'], t_epoch=ts['epoch'], t_sequence=ts['sequence'],
                              tag=gs['tag'], canonical=gp[0x23]['canonical'], packets=gp,
                              ack_reported_g=gs['acks'], ack_reported_t=ts['acks']))
        result.update(observation_pass=True, procedures=pairs)
    except (ValueError, TypeError, KeyError) as error:
        result['error'] = str(error)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('g_selected', type=Path)
    p.add_argument('t_selected', type=Path)
    a = p.parse_args()
    g, t = a.g_selected.read_bytes(), a.t_selected.read_bytes()
    result = open_exchange_observation(g, t)
    result['inputs'] = {str(a.g_selected): hashlib.sha256(g).hexdigest(),
                        str(a.t_selected): hashlib.sha256(t).hexdigest()}
    print(json.dumps(result, indent=2))
    return 0 if result['observation_pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
