"""Public authentication indications only. No material, selection or device access."""
import struct

from map_replay import require
import rx_edge


def choice(algorithm, integrity):
    """Values from sle_auth_info_evt_t. Native indices belong to a different ABI."""
    require(type(algorithm) is int and type(integrity) is int and
            algorithm in (1, 2, 3, 4) and 0 <= integrity <= 3, 'undefined public auth indication')
    return dict(crypto_algo=algorithm, integr_chk_ind=integrity,
                both_enabled=integrity == 0, in_stock_ac_bitmap=algorithm in (1, 2),
                scope='parent_notification_only')


def require_ac1_selected(raw):
    """T-side evidence in one bounded post-reset UART. G indication checked separately."""
    prefix = b'[AUDIOCTRL] '
    tags = (b'QUERY_SUITE_', b'QUERY_NATIVE_AUTH_ARMED', b'QUERY_NATIVE_AUTH_READY')
    rows = [line for line in raw.splitlines() if any(tag in line for tag in tags)]
    expected = [
        b'QUERY_SUITE_READY version=1 generation=1 query=1c07 status=0 masks=01010302 readback=1 irq=0',
        b'QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=0 auth=1 enc=0 protection=0 initiator=0 irq=0',
        b'QUERY_SUITE_SELECTED version=1 generation=1 conn=0 acb=0 cipher=1 kdf=1 integrity=0 protection=3840 irq=0',
        b'QUERY_NATIVE_AUTH_READY generation=1 conn=0 acb=0 auth_seen=1 pair_seen=1 protection=3840 sealed=1 irq=0',
    ]
    # Initial authentication may or may not predate arm. Both fresh callbacks
    # and protection are required even when the old state was authenticated.
    if len(rows) == 4 and rows[1] == prefix + expected[1].replace(b'auth=1', b'auth=0'):
        expected[1] = expected[1].replace(b'auth=1', b'auth=0')
    require(rows == [prefix + item for item in expected], 'missing, crossed or stale AC1 negotiation')
    return dict(generation=1, conn=0, acb=0, protection=0xf00, key_deriv_algo=1, **choice(1, 0))


def split_history(raw, version):
    """Decode only the explicitly selected ABI. Never truncate an old record to fit."""
    from member_queue import SIZE
    require(type(version) is int and version in (0, 1), 'member auth ABI')
    if not version:
        # MEMBER_HISTORY and MEMBER_QUEUE each validate their own exact extent.
        require(len(raw) <= SIZE, 'unexpected member auth suffix')
        return raw, None
    require(len(raw) == SIZE + 8, 'member auth extent')
    return raw[:SIZE], raw[SIZE:]


def member_auth(suffix, services, binding, group, counters, queue, first_tx):
    """Independent CM indication and AS queue reads in the same retired G record."""
    require(len(suffix) == 8 and queue is not None, 'missing member auth or queue')
    generation, algorithm, integrity, state, levels = struct.unpack('<I4B', suffix)
    require(state in (0, 0x11, 0x12), 'unknown CM indication tag')
    require(services['generation'] == binding['g_generation'] == queue['generation'] != 0
            and services['conn'] == binding['g_connection'] == 1, 'crossed CM owner')
    indication = None
    if state == 0x11:
        require(generation == services['generation'] and services['authenticated'] == 1
                and not services['auth_status'] and services['auth_info_present'] == 1,
                'inconsistent public CM indication')
        indication = choice(algorithm, integrity)
    else:
        require(not (generation or algorithm or integrity), 'unpublished CM metadata')
    low, high = levels & 15, levels >> 4
    allowed = (4, 8, 9, 10, 11)
    require(not levels or (low in allowed and high in allowed), 'invalid AS queue nibbles')
    p = group['points'][2] if len(group['points']) > 2 else None
    c = counters['points'][2] if len(counters['points']) > 2 else None
    # AS records the nibbles *before* checking owner/event/time for the last time.
    # Failure of that final check invalidates the sample, not the CM notification.
    bound = bool(p and c and queue['host_prefix'] and p['valid'] and not p['reason']
                 and p['point'] == c['point'] == 2 and p['accepted'] == 1
                 and c['bound'] and c['statistics_valid'] and p['event'] == c['event']
                 and first_tx['observed_us'] <= p['begin_us'] < p['end_us'])
    if not bound:
        issue = 'unbound first acceptance'
    elif not levels:
        issue = 'not observed'
    elif 4 in (low, high):
        issue = 'outside single-entry range'
    elif low != high:
        issue = 'different reads'
    else:
        issue = None
    return dict(version=1, generation=services['generation'], conn=services['conn'],
                state=state, indication=indication, queue_code=levels, queue_issue=issue,
                event=p['event'] if bound else None,
                first_accepted_queue=None if issue else dict(
                    nonempty_heads=(low >> 1) & 1, depth=low & 1,
                    begin_us=p['begin_us'], end_us=p['end_us']),
                scope='CM reports parent policy. Separate local queue reads are not atomic and '
                      'do not prove TXPD selection, RF transmission or engine state.')


def _edge_record(raw):
    # Compare ALL the exported fields, including timestamps and physical slot
    # order. A generation, member or descriptor count alone can recur on reboot.
    _, scope, rows = rx_edge.split_block(raw)
    require(scope['generation'] == scope['handle'] == scope['cookie'] == 1
            and scope['first_n'] > 6 and len(rows) == 11, 'missing full retired 309 edge')
    by_n = {r['n']: r for r in rows}
    record = bytearray(struct.pack('<I', scope['first_n']))
    for n in rx_edge._slots(scope['descriptors'], scope['first_n']):
        r = by_n[n]
        record.extend(struct.pack('<II6H', n, r['coarse'], r['event'], r['index'],
                                  r['status'], r['control'], r['word'], r['fine_raw']))
    return bytes(record)


def retired_queue(raw, first_edge, second_edge, first_public, second_public):
    """For the two RX_EDGE peers, after both sealed fault exits and ELF checks."""
    require(len(first_edge) == 224 and first_edge == second_edge == _edge_record(raw),
            'changed or unrelated retired 309 edge')
    require(len(first_public) == 40 and first_public == second_public, 'unstable public status')
    # 40 bytes starting at ws63_parent_auth.generation (+352). Skip unrelated
    # metadata. Never accept a parent object, pointer or a live callback object.
    (generation, api, auth, pair, foreign, conn, acb, protection, fault, state, issuing,
     initiator, auth_seen, pair_seen, error, algorithm, integrity, authenticated, encrypted,
     initial) = struct.unpack('<5I3Hb7BxBx3B', first_public)
    require(generation == auth_seen == pair_seen == authenticated == encrypted == initial == 1
            and not (api or auth or pair or foreign or conn or acb or issuing or initiator or error)
            and protection == 0xf00 and fault == -9 and state == 5, 'unmatched retired 309 owner')
    expected = (b'QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=0 auth=1 enc=0 protection=0 initiator=0 irq=0',
                b'QUERY_NATIVE_AUTH_READY generation=1 conn=0 acb=0 auth_seen=1 pair_seen=1 protection=3840 sealed=1 irq=0',
                b'PARENT_AUTH_RETIRED generation=1 fault=-9 notification_error=0 scope=adapter-not-full-SM irq=0')
    tags = tuple(b'[AUDIOCTRL] ' + line.split()[0] + b' ' for line in expected)
    require([line for line in raw.splitlines() if line.startswith(tags)] ==
            [b'[AUDIOCTRL] ' + line for line in expected], 'ambiguous auth lifecycle')
    return dict(generation=generation, conn=conn, acb=acb, protection=protection,
                edge_records=11, reads=2, **choice(algorithm, integrity))


def compare_public(report, isolation, raw, first_edge, second_edge, first_public, second_public):
    """Join the two public CM indications only through one checked deployment.

    G and T connection numbers and generations are local. The verified B2
    binding in the media report links them, never a shared counter value.
    """
    require(report['manifest'] == isolation['manifest'] and report['window'] == isolation['window']
            and isolation['snapshot_verified'] and not isolation['same_boot_reuse'],
            'changed media or isolation')
    g, owner = report['member_auth'], report['binding']
    require(g['state'] == 0x11 and g['indication'] is not None
            and g['generation'] == owner['g_generation'] and g['conn'] == owner['g_connection'],
            'missing or unrelated G notification')
    identity = dict(generation=g['generation'], conn=g['conn'], member=owner['g_handle'],
                    set=owner['external_set'], slot=owner['member_slot'])
    require(isolation['member']['identity'] == identity, 'changed G member')
    t = retired_queue(raw, first_edge, second_edge, first_public, second_public)
    require(t['acb'] == owner['t_acb'] and t['generation'] == report['rx_edge']['generation'],
            'changed T owner')
    a = g['indication']
    require(a == choice(a['crypto_algo'], a['integr_chk_ind']), 'invalid G notification')
    return dict(window=report['window'], manifest=report['manifest'], identity=identity,
                g=a, t=t, algorithm_match=a['crypto_algo'] == t['crypto_algo'],
                integrity_match=a['integr_chk_ind'] == t['integr_chk_ind'],
                scope='Public parent notifications only. Child installation, engine inputs, '
                      'MIC and media delivery remain unverified.')


def replay():
    """Read only the original MEMBER_AUTH records and the later double reads."""
    import hashlib
    import subprocess
    from media_evidence import review
    import observe_3372 as g
    import observe_309 as t

    window = g.ARTIFACTS / t.MEMBER_AUTH_TRIAL
    root = g.ARTIFACTS / 'hi3372-member-auth-309-status-20261216'
    require(hashlib.sha256((root/'SHA256SUMS').read_bytes()).hexdigest() ==
            'a7e05973cf27632c47e108c84c5a21bfe05215f8df0e8e901bc4283db774be37', 'unexpected status archive')
    subprocess.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd=root, check=True)
    isolation = g._sealed_isolation(g.MEMBER_AUTH_ISOLATION,
        'ef16972d78fdb3fbb63aef18cdd617deddee986725495f9a50ba6f2a658152e2')
    status = root / 'status'
    for folder, count in ((root, 1), (status, 4)):
        lines = (folder/'openocd.log').read_text().splitlines()
        require(lines.count('CODE_BEGIN=running') == lines.count('CODE_END=running') == 1
                and lines.count('Dump image success!') == count and 'READBACK_FAILED=1' not in lines,
                'incomplete read or target state change')
    require(t.verified_announcer(window)['readback_sha256'] == t.RX_EDGE_READBACK
            and (root/'application.bin').read_bytes() == (window/'readback309/application.bin').read_bytes(),
            'changed 309 application')
    fields = [(status/f'{side}-{name}.bin').read_bytes() for name in ('edge', 'public')
              for side in ('first', 'second')]
    return compare_public(review(window), isolation, (window/'observe/23121309.uart.bin').read_bytes(),
                          *fields)


if __name__ == '__main__':
    import json
    print(json.dumps(replay(), indent=2, sort_keys=True))
