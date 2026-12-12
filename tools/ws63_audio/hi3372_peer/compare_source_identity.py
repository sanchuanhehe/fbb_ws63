"""Verify the reciprocal 0614/106f read from one authenticated control trial."""
import argparse
import json
from pathlib import Path
import struct

from compare_configuration import review as review_configuration
from compare_services import sha, summarize, ws63_events
from observe_3372 import HOST_MEDIA_SIGNED, SOURCE_SIGNED, source_record


def control_identity(control, ap_read, publisher):
    """Decode peer_source_identity.c's retained 0605 and AP read records only."""
    def fields(data, layout, names, magic):
        record = struct.Struct(layout)
        if len(data) != record.size:
            raise ValueError('truncated or extended FangGe control record')
        if not any(data):
            return None
        row = dict(zip(names.split(), record.unpack(data), strict=True))
        if (row['magic'], row['version'], row['size']) != (magic, 1, record.size):
            raise ValueError('unexpected FangGe control ABI')
        return row

    c = fields(control, '<21I4H2B6s',
        'magic version size phase callbacks_rc add_rc method_rc event_rc route_rc start_rc start_status '
        'start_events invalid generation connection requests denied malformed reply_rc replies busy '
        'service method event request server reply_length reply', 0x54434350)
    ap = fields(ap_read, '<17I6H4B128s128s',
        'magic version size add1 add2 generation connection reads denied malformed unavailable invalid busy '
        'reply_rc1 reply_rc2 replies1 replies2 ap1 ap2 request1 request2 length1 length2 '
        'status1 status2 reserved1 reserved2 value1 value2', 0x50414350)
    result = dict(confirmed=False, control=c, ap_read=ap)
    if c:
        c['reply'] = c['reply'].hex()
    if ap:
        for field in ('value1','value2'):
            ap[field] = ap[field].hex()
    if not c or not ap or not publisher['initialized']:
        return dict(result, outcome='control_or_publisher_not_started')
    if ((c['phase'], c['start_events'], c['server']) != (2, 1, publisher['server']) or
            any(c[k] for k in ('callbacks_rc','add_rc','method_rc','event_rc','route_rc','start_rc','start_status')) or
            not publisher['instance'] < c['service'] < ap['ap1'] < ap['ap2'] < c['method'] < c['event'] < 65535):
        return dict(result, outcome='control_registration_unverified')
    if ((ap['generation'], ap['connection']) != (publisher['generation'], publisher['connection']) or
            any(ap[k] for k in ('add1','add2','denied','malformed','unavailable','invalid','busy','reply_rc2',
                                 'replies1','length1','status2','reserved1','reserved2')) or
            (ap['reads'], ap['replies2'], ap['length2'], ap['value2'][:8]) != (1, 1, 4, '02020000')):
        return dict(result, outcome='unconfigured_ap2_read_unverified')
    return dict(result, confirmed=True, outcome='local_0605_and_ap2_reply_observed')


def reciprocal_read(uart, link, remote, publisher, *, control=None):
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
    if control is not None:
        tags += (b'PEER_SINK_VERIFIED', b'PEER_CONTROL_BOUND')
    events = []
    for line in lines[bounds[0][0]:bounds[1][0]]:
        for tag in tags:
            if line.startswith(b'[AUDIOCTRL] ' + tag + b' '):
                events.append((tag, ws63_events(line, tag.decode())[0]))
    order = [tags[0]]*3 + [tags[1]] if control is None else [tags[0]]*5 + [tags[2], tags[3], tags[1]]
    if [tag for tag, _ in events] != order:
        return 'reciprocal_requests_or_completion_missing'
    if any((row.get('generation'), row.get('irq')) != (generation, '0') or
           (tag in tags[:2] and row.get('conn') != conn) for tag, row in events):
        return 'reciprocal_connection_unverified'
    expected = ((1,1,65535), (2,publisher['service'],publisher['instance']), (3,publisher['instance'],0))
    if control is not None:
        if not control['confirmed']:
            return control['outcome']
        c, ap = control['control'], control['ap_read']
        lifetime = b'\n'.join(lines[bounds[0][0]:bounds[1][0]])
        owner = ws63_events(lifetime, 'BOUND')
        sink, binding = events[5][1], events[6][1]
        if (len(owner) != 1 or owner[0].get('generation') != generation or not owner[0].get('lcid') or
                sink.get('lcid') != owner[0]['lcid'] or binding.get('lcid') != owner[0]['lcid'] or
                (sink.get('group'), sink.get('ap'), sink.get('handle')) != ('2','2',str(ap['ap2'])) or
                (binding.get('method'), binding.get('event')) != (str(c['method']), str(c['event']))):
            return 'reciprocal_sink_or_control_owner_unverified'
        typed = ws63_events(lifetime, 'SERVICE_DB_DISCOVERY')
        if ([row.get('type') for row in typed] != ['4', '5'] or
                any(row.get('irq') != '0' or row.get('count') != '1' or row.get('status') != '0' or
                    row.get('first') != str(c['service']) or row.get('last') != str(c['event']) or
                    row.get('method') != str(c['method']) for row in typed) or
                typed[1].get('event') != str(c['event'])):
            return 'reciprocal_typed_discovery_unverified'
        expected = (*expected[:2], (5,c['service'],c['event']), (6,ap['ap2'],0), expected[2])
    for (_, row), fields in zip(events[:len(expected)], expected, strict=True):
        if tuple(row.get(k) for k in ('phase','first','last','rc')) != (*map(str, fields), '0'):
            return 'reciprocal_handles_unverified'
    if events[-1][1].get('instance') != str(publisher['media']):
        return 'reciprocal_value_mismatch'
    return 'authenticated_source_identity_confirmed'


def review(trial, expected_image=SOURCE_SIGNED):
    plan = json.loads((trial/'plan.json').read_text())
    media = expected_image == HOST_MEDIA_SIGNED
    source_seconds = None if media else 0
    if ((plan['rounds'], plan['source_seconds'], plan['rf_samples'], plan['signed']) != (1, source_seconds, 0, expected_image)
            or media and plan.get('nominal_source_ms') != 3000):
        raise ValueError('unexpected source identity trial scope')
    evidence = summarize(trial, expected_image=expected_image)
    candidate = trial/'observed-3372'
    receipt = json.loads((candidate/'result.json').read_text())
    observation = json.loads((trial/'observe/result.json').read_text())
    if (observation['image'], observation['package_sha256'], observation['source_seconds']) != (
            plan['ws63_signed'], plan['ws63_package'], source_seconds):
        raise ValueError('unexpected WS63 signed image pair or source activity')
    raw = (candidate/'source-identity.bin').read_bytes()
    uart = (trial/'observe/23121309.uart.bin').read_bytes()
    if (sha(raw), sha(uart)) != (receipt['source-identity_sha256'], evidence['sha256']['ws63_uart']):
        raise ValueError('source identity snapshots differ from their receipts')
    publisher = source_record(raw)
    configured = review_configuration(trial)
    result = dict(confirmed=False, source_seconds=source_seconds, rf_samples=0, publisher=publisher,
                  ap1_outcome=configured['outcome'], services=evidence)
    if media:
        def snapshot(name):
            data = (candidate/(name+'.bin')).read_bytes()
            if sha(data) != receipt[name+'_sha256']:
                raise ValueError('unexpected FangGe '+name+' snapshot hash')
            return data
        result['control_identity'] = control_identity(snapshot('control'), snapshot('ap-read'), publisher)
    if not evidence['authenticated_primary_services_confirmed'] or not configured['confirmed']:
        return dict(result, outcome='authenticated_ap1_prerequisite_incomplete')
    outcome = reciprocal_read(uart[observation['reset_boundary']['offset']:], evidence['ws63_to_hi3372'],
                              evidence['hi3372_to_ws63'], publisher, control=result.get('control_identity'))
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
