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
    """Only for MEMBER_QUEUE + RX_EDGE, after both sealed fault exits and ELF checks."""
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
