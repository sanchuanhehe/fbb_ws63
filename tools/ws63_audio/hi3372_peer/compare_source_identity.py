"""Verify the reciprocal 0614/106f read from one authenticated control trial."""
import argparse
import json
from pathlib import Path

from compare_configuration import review as review_configuration
from compare_services import sha, summarize, ws63_events
from observe_3372 import SOURCE_SIGNED, source_record


def reciprocal_read(uart, link, remote, publisher):
    if not publisher['initialized']:
        return 'publisher_not_started'
    if (publisher['phase'] != 2 or publisher['start_events'] != 1 or any(publisher[k] for k in
            ('register_rc', 'callbacks_rc', 'add_rc', 'name_rc', 'instance_rc', 'start_rc', 'start_status', 'invalid'))):
        return 'publisher_start_unverified'
    if ((publisher['generation'], publisher['connection'], publisher['active']) !=
            (remote['generation'], remote['local_conn'], 0) or
            not 0 < publisher['service'] < publisher['name'] < publisher['instance'] or not publisher['media']):
        return 'publisher_connection_or_handles_unverified'
    if (publisher['reads'], publisher['instance_reads'], publisher['last_read'], publisher['wait_expired']) != (
            1, 1, publisher['instance'], 0):
        return 'publisher_read_unverified'
    conn, generation = str(link['local_conn']), str(link['generation'])
    prefix = f'[AUDIOCTRL] CONNECTION id={conn} state='.encode()
    lines = uart.splitlines()
    bounds = [(idx, line[len(prefix):].split()[:1]) for idx, line in enumerate(lines) if line.startswith(prefix)]
    if [state for _, state in bounds] != [[b'1'], [b'2']]:
        return 'connection_lifetime_unverified'
    tags = (b'PEER_SOURCE_REQUEST', b'PEER_SOURCE_VERIFIED')
    events = []
    for line in lines[bounds[0][0]:bounds[1][0]]:
        for tag in tags:
            if line.startswith(b'[AUDIOCTRL] ' + tag + b' '):
                events.append((tag, ws63_events(line, tag.decode())[0]))
    if [tag for tag, _ in events] != [tags[0]]*3 + [tags[1]]:
        return 'reciprocal_requests_or_completion_missing'
    if any((row.get('generation'), row.get('conn'), row.get('irq')) != (generation, conn, '0') for _, row in events):
        return 'reciprocal_connection_unverified'
    expected = ((1,1,65535), (2,publisher['service'],publisher['instance']), (3,publisher['instance'],0))
    for (_, row), fields in zip(events[:3], expected, strict=True):
        if tuple(row.get(k) for k in ('phase','first','last','rc')) != (*map(str, fields), '0'):
            return 'reciprocal_handles_unverified'
    if events[-1][1].get('instance') != str(publisher['media']):
        return 'reciprocal_value_mismatch'
    return 'authenticated_source_identity_confirmed'


def review(trial, expected_image=SOURCE_SIGNED):
    plan = json.loads((trial/'plan.json').read_text())
    if (plan['rounds'], plan['source_seconds'], plan['rf_samples'], plan['signed']) != (1, 0, 0, expected_image):
        raise ValueError('unexpected source identity trial scope')
    evidence = summarize(trial, expected_image=expected_image)
    candidate = trial/'observed-3372'
    receipt = json.loads((candidate/'result.json').read_text())
    observation = json.loads((trial/'observe/result.json').read_text())
    if (observation['image'], observation['package_sha256'], observation['source_seconds']) != (
            plan['ws63_signed'], plan['ws63_package'], 0):
        raise ValueError('unexpected WS63 signed image pair or source activity')
    raw = (candidate/'source-identity.bin').read_bytes()
    uart = (trial/'observe/23121309.uart.bin').read_bytes()
    if (sha(raw), sha(uart)) != (receipt['source-identity_sha256'], evidence['sha256']['ws63_uart']):
        raise ValueError('source identity snapshots differ from their receipts')
    publisher = source_record(raw)
    configured = review_configuration(trial)
    result = dict(confirmed=False, source_seconds=0, rf_samples=0, publisher=publisher,
                  ap1_outcome=configured['outcome'], services=evidence)
    if not evidence['authenticated_primary_services_confirmed'] or not configured['confirmed']:
        return dict(result, outcome='authenticated_ap1_prerequisite_incomplete')
    outcome = reciprocal_read(uart[observation['reset_boundary']['offset']:], evidence['ws63_to_hi3372'],
                              evidence['hi3372_to_ws63'], publisher)
    result.update(outcome=outcome, confirmed=outcome=='authenticated_source_identity_confirmed')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    args = parser.parse_args()
    try:
        result = review(args.trial)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps(dict(outcome='invalid_evidence', error=str(error)), indent=2))
        raise SystemExit(2)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['confirmed'] else 1)
