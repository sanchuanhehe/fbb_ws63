"""Confirm two native PCM CONFIGURE replies on one authenticated FangGe–309 link."""
import argparse
import json
from pathlib import Path

from compare_capabilities import review as review_capabilities
from compare_services import sha, ws63_events
from compare_source_identity import review as review_source
from observe_3372 import DUPLEX_SIGNED, HOST_MEDIA_IMAGES, NATIVE_OPEN_IMAGES, sink_configuration_record


def vendor_b0_control_tail(row):
    """Expected OPEN rejection and RELEASE for the single no-channel probe."""
    return (row.get('error') == '0' and row.get('irq') == '0' and
            (row.get('request'), row.get('response'), row.get('ap1'), row.get('ap2')) in (
                ('02020102', '0202010c020c', '7', '7'), ('050201010201', '050201000200', '0', '0')))


def compare_sink_reply(uart, station, record, media, *, open_trial=False, b0_probe=False, release_only=False,
                       query_media=False):
    prefix = f"[AUDIOCTRL] CONNECTION id={station['local_conn']} state=".encode()
    lines = uart.splitlines()
    link = [(i, line[len(prefix):].split()[:1]) for i, line in enumerate(lines) if line.startswith(prefix)]
    if [state for _, state in link] != [[b'1'], [b'2']]:
        return 'unknown_connection_lifetime'
    events = []
    tail = []
    for line in lines[link[0][0]:link[1][0]]:
        for tag in ('PCM_CONFIG_SERVE', 'PEER_SOURCE_VERIFIED'):
            for row in ws63_events(line, tag):
                if b0_probe and tag == 'PCM_CONFIG_SERVE' and vendor_b0_control_tail(row):
                    tail.append((len(events), row['request'][:2]))
                    continue
                if open_trial and tag == 'PCM_CONFIG_SERVE' and row.get('request', '').startswith('02'):
                    continue
                events.append((tag, row))
    expected_tail = [(3, '05')] if release_only else [(3, '02'), (3, '05')]
    if [tag for tag, _ in events] != ['PCM_CONFIG_SERVE', 'PEER_SOURCE_VERIFIED', 'PCM_CONFIG_SERVE'] or (
            b0_probe and tail != expected_tail):
        return 'missing_or_reordered_control_transactions'
    ap1, _, ap2 = (row for _, row in events)
    if (ap2.get('handle'), ap2.get('irq'), ap2.get('error'), ap2.get('ap1'), ap2.get('ap2')) != (
            str(record['method']), '0', '0', '7', '7'):
        return 'sink_state_unverified'
    if ap2.get('response') != record['response']:
        return 'endpoints_disagree_on_sink_response'
    if query_media:
        # AP2 CONFIGURE is held until the public follower is attached. The
        # earlier PCM_CONFIG_SERVE records the decision, not its submission.
        lifetime = b'\n'.join(lines[link[0][0]:link[1][0]])
        deferred = [row for row in ws63_events(lifetime, 'SERVICE_MEDIA_REPLY')
                    if row.get('epoch') == '0' or row.get('value', '').startswith('01')]
        if (len(deferred) != 1 or tuple(deferred[0].get(k) for k in ('epoch', 'value', 'error', 'irq')) !=
                ('0', record['response'], '0', '0')):
            return 'deferred_ap2_response_unverified'
    source_request = bytes.fromhex(ap1['request'])
    sink_request = bytes.fromhex(ap2['request'])
    # The already verified 320B/10ms profile is shared by both directions.
    # Only the access point and independently established media ID differ.
    if len(source_request) != 72 or sink_request != source_request[:2] + bytes((record['ap'],)) + source_request[3:-1] + bytes((media,)):
        return 'sink_wire_or_source_identity_mismatch'
    return 'duplex_configuration_confirmed'


def retire_control(uart, station, remote):
    generation = str(station['generation'])
    evidence = {}
    for tag, completed in (('TM_RETIRED', 'delivered'), ('HCI_QUEUE_RETIRED', 'executed')):
        records = [row for row in ws63_events(uart, tag) if row.get('generation') == generation]
        if len(records) != 1:
            return dict(confirmed=False, records=evidence)
        row = evidence[tag] = records[0]
        counters = ('discarded', 'cancelled', 'rejected')
        if tag == 'HCI_QUEUE_RETIRED':
            counters += ('pending', 'invalid', 'context_errors')
        if (row.get('irq') != '0' or row.get('queued') != row[completed] or int(row['queued']) <= 0 or
                any(row.get(key) != '0' for key in counters)):
            return dict(confirmed=False, records=evidence)
    return dict(confirmed=remote['client_unregistered'] and remote['disconnect_reason'] is not None, records=evidence)


def review(trial, expected_image=DUPLEX_SIGNED, *, b0_probe=False, release_only=False):
    source = review_source(trial, expected_image)
    result = dict(confirmed=False, source_seconds=source['source_seconds'], rf_samples=0, source=source)
    directory = trial/'observed-3372'
    receipt = json.loads((directory/'result.json').read_text())
    raw = (directory/'sink-configuration.bin').read_bytes()
    if sha(raw) != receipt['sink-configuration_sha256']:
        raise ValueError('Hi3372 sink configuration snapshot hash mismatch')
    sink = result['sink'] = sink_configuration_record(raw)
    if not source['confirmed']:
        return dict(result, outcome='source_identity_prerequisite_incomplete')
    if not sink['initialized']:
        return dict(result, outcome='sink_configuration_not_started')
    capabilities = review_capabilities(trial)
    direction = capabilities['directions']['local_tx_remote_sink']
    link = source['services']['hi3372_to_ws63']
    expected = direction['selected_from_peer']
    if not direction['compatible'] or (sink['generation'], sink['connection'], sink['ap'], sink['access_point'], sink['media']) != (
            link['generation'], link['local_conn'], expected['ap'], expected['handle'], source['publisher']['media']):
        return dict(result, outcome='sink_identity_unverified')
    expected_response = bytes((1,1,sink['ap'],0)).hex()
    if sink['phase'] != 3 or sink['call_rc'] or sink['invalid'] or sink['response'] != expected_response:
        return dict(result, outcome='sink_configuration_incomplete')
    uart = (trial/'observe/23121309.uart.bin').read_bytes()
    window = json.loads((trial/'observe/result.json').read_text())['reset_boundary']['offset']
    if sha(uart) != source['services']['sha256']['ws63_uart']:
        raise ValueError('WS63 UART changed during verification')
    raw_uart, station = uart[window:], source['services']['ws63_to_hi3372']
    outcome = compare_sink_reply(raw_uart, station, sink, source['publisher']['media'],
                                 open_trial=expected_image in NATIVE_OPEN_IMAGES,
                                 b0_probe=b0_probe, release_only=release_only,
                                 query_media=expected_image in HOST_MEDIA_IMAGES)
    retirement = retire_control(raw_uart, station, link)
    return dict(result, outcome=outcome, retirement=retirement,
                confirmed=outcome=='duplex_configuration_confirmed' and retirement['confirmed'])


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
