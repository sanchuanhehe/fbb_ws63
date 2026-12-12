"""Offline check of hi3372_pcm_iso_paths_record v1/v2 on demo_bmic_rx.

The Host records one operation per direction and opcode. This checks the DLI
body, original Command Complete and ISO slot 8/9 callback independently. It
cannot establish SSAP success, timing, credit retirement or application RX.
"""
import argparse
import json
from pathlib import Path
from struct import Struct

_HEADER = Struct("<13I")
_OP = Struct("<4I2H13s8s7BH2B")
SIZE = _HEADER.size + 4 * _OP.size
_NAMES = ("set_tx", "set_rx", "remove_tx", "remove_rx")


def _operation(raw, index, owner, version):
    (submitted, result, timeout, callbacks, size, length, command, completion,
     group, kind, direction, status, has_id, label, phase, conn, matched, rejected) = _OP.unpack(raw)
    removing = index >= 2
    opcode = 0x280E if removing else 0x280D
    command = command[:size]
    completion = completion[:length]
    # The set payload carries direction, DLI ID=0, codec candidate=0,
    # no company/vendor fields, controller delay or configuration tail.
    expected = owner['handle'].to_bytes(2, "little") + bytes([index % 2])
    if not removing:
        expected += bytes(10)
    wire_matches = size == len(expected) and command == expected
    event_matches = (length == 6 and int.from_bytes(completion[:2], "little") == opcode and
                     int.from_bytes(completion[4:], "little") == owner['handle'])
    callback_matches = (callbacks == 1 and has_id == 1 and kind == 0 and direction == index % 2 and
                        (group, label, conn) == (owner['set'], owner['label'], owner['connection']))
    controller_status = completion[3] if event_matches else None
    complete = (submitted == 1 and wire_matches and event_matches and callback_matches and
                status == controller_status and not timeout)
    if version == 2:
        # Only removal callbacks sample a live member. A confirmed DOWN
        # between callback and consumption cannot precede a new request.
        valid_phase = phase in (1, 3) if removing and callbacks else phase == 0
        complete = complete and valid_phase
    if not any(raw):
        outcome = 'not_observed'
    elif submitted != 1:
        outcome = 'submission_unverified'
    elif not wire_matches:
        outcome = 'command_unverified'
    elif not event_matches:
        outcome = 'completion_unverified'
    elif timeout:
        outcome = 'callback_timeout'
    elif not callback_matches:
        outcome = 'callback_identity_unverified'
    elif status != controller_status:
        outcome = 'callback_status_mismatch'
    elif version == 2 and not valid_phase:
        outcome = 'removal_owner_unverified'
    elif controller_status:
        outcome = 'controller_rejected'
    elif result != 3 or matched != 1 or rejected:
        outcome = 'host_result_unverified'
    else:
        outcome = 'confirmed'
    callback = dict(set=group, type=kind, direction=direction, status=status, has_id=has_id,
                    label=label if has_id else None, connection=conn if has_id else None)
    if version == 2:
        callback['removal_phase'] = phase
    return dict(name=_NAMES[index], opcode=opcode, direction=index % 2, submitted=submitted,
                result=result, timed_out=timeout, callbacks=callbacks,
                callback=callback if callbacks else None, command_bytes=size, command=command.hex(),
                completion_bytes=length, completion=completion.hex(), controller_status=controller_status,
                matched=matched, rejected=rejected, complete=complete,
                confirmed=outcome == 'confirmed', outcome=outcome)


def decode(raw):
    if len(raw) != SIZE:
        raise ValueError('expected one 260-byte Host path record')
    if not any(raw):
        return dict(initialized=False, confirmed=False, complete=False, outcome='not_initialized',
                    ready=False, retired=False, operations=[])
    (magic, version, size, generation, connection, group, label, handle, group_handle,
     pending, ready, retired, conflicts) = _HEADER.unpack_from(raw)
    if (magic, size) != (0x50444350, SIZE) or version not in (1, 2):
        raise ValueError('unexpected Host path record ABI')
    if (not generation or connection >= 65535 or group > 255 or label > 255 or handle > 4095 or
            group_handle >= 65535 or pending > 4 or ready > 1 or retired > 1):
        raise ValueError('invalid Host path owner or state')
    owner = dict(initialized=True, generation=generation, connection=connection, set=group, label=label,
                 handle=handle, group_handle=group_handle, pending=pending,
                 ready=bool(ready), retired=bool(retired), conflicts=conflicts)
    operations = []
    for index in range(4):
        pos = _HEADER.size + _OP.size * index
        operations.append(_operation(raw[pos:pos+_OP.size], index, owner, version))
    complete = not pending and not conflicts and all(op['complete'] for op in operations)
    # Execution order differs from the layout: the owner uninstalls RX before TX.
    failed = next((operations[i] for i in (0, 1, 3, 2) if not operations[i]['confirmed']), None)
    if version == 2:
        owner['version'] = 2
        if (operations[3]['callback'] or {}).get('removal_phase') == 3 and (operations[2]['submitted'] or retired):
            return dict(owner, operations=operations, complete=False, confirmed=False,
                        outcome='invalid_retirement_after_rx_down')
    if conflicts:
        outcome = 'path_observation_conflict'
    elif failed:
        outcome = failed['name'] + '_' + failed['outcome']
    elif pending or not ready or not retired:
        outcome = 'path_lifetime_unverified'
    else:
        outcome = 'host_paths_confirmed_and_removed'
    return dict(owner, operations=operations, complete=complete,
                confirmed=bool(complete and not failed and ready and retired), outcome=outcome)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record', type=Path)
    report = decode(parser.parse_args().record.read_bytes())
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['confirmed'] else 1)
