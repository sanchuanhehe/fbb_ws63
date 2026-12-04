#!/usr/bin/env python3
"""Compare two sealed PCM captures that exchange the same images across boards."""
import argparse
import hashlib
import json
from pathlib import Path

from application_radio_role import round_nodes
from source_owner_accounting import R, summarize
from verify_evidence import verify


def read(path):
    return json.loads(path.read_bytes())


def capture(folder):
    folder = folder.resolve()
    catalog = folder / 'evidence-index.json'
    integrity = verify(catalog, 'index')
    if not integrity['pass']:
        raise ValueError('sealed capture integrity failed')
    freeze = read(folder / 'capture-plan.json')
    plan = read(folder / 'matrix-plan.json')
    row = freeze['round']
    index = row['index']
    state = read(folder / f'round-{index:02}.json')
    source = R / 'artifacts/ws63-audio' / freeze['campaign']
    original = read(source / 'control-result.json')
    campaign = read(source / 'campaign.json')
    if (state['phase'] != 'terminal' or state['plan'] != row or state['name'] != freeze['campaign']
            or campaign['requested_seconds_after_resets'] != freeze.get('capture_seconds', 40)
            or campaign['termination_reason'] != 'observation_deadline'
            or not all(state['resources'][k] is True for k in ('resources_quiet', 'CPU_resumed'))
            or state['runtime_code']['pass_'] is not True
            or original['configured_channel_pair_matches'] is not True
            or original['live_maps']['observation_pass'] is not True):
        raise ValueError('complete frozen capture and exact retired image readback required')
    expected_paths = [
        folder / 'capture-plan.json', folder / 'matrix-plan.json', folder / f'round-{index:02}.json',
        folder / f'review-{index:02}.json', source / 'campaign.json', source / 'control-result.json',
    ]
    expected_paths.extend(folder / f'{index:02}-{serial}.selected.uart.bin' for serial, _ in round_nodes(plan, row))
    indexed = read(catalog)['files']
    if any(str(path.relative_to(R)) not in indexed for path in expected_paths):
        raise ValueError('required result and selected UART must be sealed')
    accounted = summarize(folder, index)
    metrics, = accounted['rounds']
    images = {}
    boards = {}
    profiles = {}
    runtime = {board['serial']: board for board in state['runtime_code']['boards']}
    for serial, node in round_nodes(plan, row):
        role = 'G' if serial == row['G'] else 'T'
        by_serial = original['boards'][serial]
        image = freeze['candidate'][node - 1]
        sealed = campaign['expected_boards'][serial]
        flashed = runtime[serial]
        image_hash = image['signed_sha256']
        if (image['node'] != node or sealed['node'] != node or by_serial['node'] != node
                or image_hash != sealed['image_sha256'] or by_serial['role'] != int(role == 'T')
                or sealed['pcm_client_radio_role'] != plan['client_radio_role']
                or by_serial['application_radio_role']['observation_pass'] is not True
                or Path(flashed['build']) != (R / image['build']).resolve()
                or flashed['pass_'] is not True):
            raise ValueError('capture does not match installed image and requested radio role')
        receipt = Path(flashed['flash_record'])
        if str(receipt.relative_to(R)) not in indexed or read(receipt)['image_sha256'] != image_hash:
            raise ValueError('matching sealed flash receipt required')
        wire = bytes.fromhex(by_serial['ready_wire'])
        if len(wire) != 56:
            raise ValueError('expected one complete configured OPEN')
        profiles[role] = dict(
            # Only the four-byte radio instant is session-local.
            configured_wire_without_instant=(wire[:2] + wire[6:]).hex(),
            nominal_source_ms=by_serial['formal']['declared_source_duration_ms'])
        images[node] = image_hash
        counters = metrics['boards'][serial]
        boards[serial] = dict(role=role, node=node, counts=counters['counts'],
                              source_windows=counters['source_windows'],
                              TX_rejections=counters['TX_rejections'])
    return dict(capture=str(folder), index_sha256=hashlib.sha256(catalog.read_bytes()).hexdigest(),
                role_to_board={r: row[r] for r in ('G', 'T')}, images=images, boards=boards, profiles=profiles,
                client_role=plan['client_radio_role'],
                capture_seconds=campaign['requested_seconds_after_resets'],
                original_quality_pass=metrics['original_quality_pass'],
                diagnostic_gate_pass=metrics['diagnostic_gate_pass'],
                failed_diagnostic_gates=metrics['failed_diagnostic_gates'])


def compare(forward, reversed_):
    captures = forward, reversed_
    a, b = (c['role_to_board'] for c in captures)
    if (set(a) != {'G', 'T'} or set(b) != {'G', 'T'} or a['G'] == a['T']
            or a['G'] != b['T'] or a['T'] != b['G']
            or any(forward[k] != reversed_[k] for k in ('images', 'client_role', 'capture_seconds', 'profiles'))):
        raise ValueError('same two images, role policy and capture window required with opposite board mappings')

    def per_board(c, serial):
        row = c['boards'][serial]
        role = row['role']
        peer = c['boards'][c['role_to_board']['T' if role == 'G' else 'G']]
        counts = row['counts']
        return dict(serial=serial, role=role, local_submission_count=counts['public_accepted'],
                    local_tx_expired=counts['tx_expired'],
                    local_tx_adapter_expired=sum(x['expired'] for x in row['TX_rejections']),
                    local_tx_native_queued_expired=counts['native_queued_expired'],
                    remote_submission_count=peer['counts']['public_accepted'],
                    local_formal_receive=counts['formal'], local_digital_consumption=counts['consumed'],
                    local_zero_fill=counts['zero'])

    return dict(captures=list(captures),
                by_physical_board={serial: [per_board(c, serial) for c in captures] for serial in a.values()},
                by_radio_role={role: [per_board(c, c['role_to_board'][role]) for c in captures] for role in a},
                scope='two finite cross-board captures; conditional association without independent application role or environmental controls',
                full_acceptance=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('forward', type=Path)
    parser.add_argument('reverse', type=Path)
    parser.add_argument('output', type=Path)
    options = parser.parse_args()
    try:
        report = compare(capture(options.forward), capture(options.reverse))
        with options.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    except (OSError, ValueError, KeyError, AssertionError) as error:
        parser.error(str(error))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
