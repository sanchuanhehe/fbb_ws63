"""Offline only. Additive G -> T endpoint evidence for a single sealed 320 B / 10 ms run."""
import re
import struct
import zlib

_COUNT, _MASK = 300, 0xffff
_KEYS = 'version parent session generation fault rx outside dup reorder base changes at seq frame map irq'.split()


def _need(ok, what):
    if not ok:
        raise ValueError(what)


class _Unknown(Exception):
    """Missing evidence. Do not silently turn contradictory fields into absence."""


def _rows(raw, tag):
    prefix = b'[AUDIOPCM] ' + tag.encode() + b' '
    result = []
    for m in re.finditer(rb'^' + re.escape(prefix) + rb'([^\r\n]+)\r?\n', raw, re.M):
        d = {}
        for token in m[1].split(b' '):
            _need(re.fullmatch(rb'[a-zA-Z0-9_]+=[-a-zA-Z0-9_.]+', token), 'malformed '+tag)
            k, v = token.decode('ascii').split('=')
            _need(k not in d, 'duplicate '+tag+' key')
            d[k] = v if k in ('map', 'crc') or not re.fullmatch(r'0|-?[1-9][0-9]{0,19}', v) else int(v)
        _need(d.get('irq') == 0, 'missing or active irq '+tag)
        result.append((m.start(), d))
    _need(len(result) == raw.count(prefix), 'truncated or spliced '+tag)
    return result


def _fields(d, **expected):
    if d is None:
        raise _Unknown('missing typed record')
    for key, v in expected.items():
        _need(type(d.get(key)) is type(v) and d[key] == v, 'inconsistent '+key)


def _one(raw, tag, **expected):
    rows = _rows(raw, tag)
    if not rows:
        raise _Unknown('missing '+tag)
    _need(len(rows) == 1, 'multiple '+tag)
    _fields(rows[0][1], **expected)
    return rows[0]


def decode(raw):
    """Return None for old windows, raise for malformed present records. No peer claim."""
    _need(type(raw) is bytes, 'reset-bounded raw UART bytes required')
    if b'QUERY_RX_MAP' not in raw:
        return None
    rows = _rows(raw, 'QUERY_RX_MAP')
    _need(len(rows) == raw.count(b'QUERY_RX_MAP') == 1, 'ambiguous QUERY_RX_MAP')
    _, r = rows[0]
    _need(list(r) == _KEYS and re.fullmatch('[0-9a-f]{75}', r['map']), 'map layout')
    for k in _KEYS:
        if k == 'map':
            continue
        low, high = (-2**31, 2**31) if k == 'fault' else (0, 2**32)
        _need(type(r[k]) is int and low <= r[k] < high, 'invalid '+k)
    _fields(r, version=1, irq=0)
    _need(min(r['parent'], r['session'], r['generation']) and max(r['base'], r['seq']) <= _MASK
          and r['frame'] < 2048, 'owner or 16-bit ramp range')
    bits = int(r['map'], 16)
    indices = [i for i in range(_COUNT) if bits >> i & 1]
    n = len(indices)
    _need(n + r['dup'] + r['outside'] == r['rx'] and r['reorder'] <= max(0,n-1), 'callback totals')
    if not n:
        _fields(r, base=0, dup=0, changes=0)
    change = None
    if r['changes']:
        i = r['frame']
        _need(2 <= r['at'] <= r['rx']-r['changes']+1 and (r['seq']-i) & _MASK != r['base']
              and (i in indices if i < _COUNT else r['outside'] > 0), 'first deviation')
        change = {k:r[k] for k in ('at','seq','frame')}
    else:
        _fields(r, at=0, seq=0, frame=0)
    return dict(row=r, t_indices=indices, sequence_base=r['base'] if n else None,
                first_change=change, t_seq_by_ramp=None if change or not n else
                [[i,(r['base']+i)&_MASK] for i in indices])


def _local(raw, m):
    """Only the issuing T report. Do not borrow normal retirement from a different slot."""
    r = m['row']
    parent, gen = r['parent'], r['generation']
    owner = dict(parent=parent, session=r['session'])
    pos, _ = _one(raw, 'QUERY_RX_MAP')
    attach, _ = _one(raw, 'ATTACH', **owner)
    if r['fault']:
        begin, _ = _one(raw, 'FAULT_SOURCE_RUN', version=1, generation=gen, fault=r['fault'],
                        period_us=10000, dropped=0, **owner)
        _need(attach < begin < pos, 'fault snapshot order')
        return None
    start, _ = _one(raw, 'REPORT_EMIT_BEGIN', version=2, **owner)
    sess, _ = _one(raw, 'SESSION', id=r['session'], parent=parent, pattern_base=gen)
    n = min(4, r['rx'])
    trace, _ = _one(raw, 'TRACE', generation=gen, samples=n)
    end, e = _one(raw, 'END', node=2, fault=0, received=r['rx'])
    run, _ = _one(raw, 'SOURCE_RUN', version=1, parent=parent, generation=gen)
    done, _ = _one(raw, 'REPORT_EMIT_END', version=2, dropped=0, **owner)
    _need(attach < start < sess < trace < end < run < pos < done, 'T report order')
    if not r['outside']:
        _fields(e, duplicate=r['dup'])
    samples = _rows(raw, 'SAMPLE')
    _need(len(samples) <= n, 'excess samples')
    if len(samples) < n:
        raise _Unknown('incomplete SAMPLE prefix')
    seen, changes, dup, outside, reorder = set(), [], 0, 0, 0
    pairs = []
    for at, (p, s) in enumerate(samples, 1):
        seq, i = s.get('seq'), s.get('frame')
        _need(trace < p < end and type(seq) is int and 0 <= seq <= _MASK and
              type(i) is int and 0 <= i < 2048, 'sample position or range')
        # Public G test ramp only. No captured payload or controller buffers.
        crc = zlib.crc32(struct.pack('<160H', *((0x1001+i*160+j)&_MASK for j in range(160))))
        _fields(s, generation=gen, bytes=320, crc=f'{crc:08x}')
        if seen and (seq-i)&_MASK != r['base']:
            changes.append(dict(at=at, seq=seq, frame=i))
        if i >= _COUNT:
            outside += 1
        else:
            _need(i in m['t_indices'] and (seen or (seq-i)&_MASK == r['base']), 'sample ramp or base')
            dup += i in seen
            reorder += i not in seen and bool(seen) and i < max(seen)
            seen.add(i)
        pairs.append([seq,i])
    _need((changes[0] if changes else None) == (m['first_change'] if r['at'] <= n else None),
          'sample deviation')
    for k, count in dict(dup=dup, outside=outside, reorder=reorder, changes=len(changes)).items():
        _need(count <= r[k] <= count+r['rx']-n, 'sample '+k)
    return pairs


def _known(ok, reason):
    if not ok:
        raise _Unknown(reason)


def _peer(raw, m, body):
    r = m['row']
    _known(body and body.get('errors') == {} and not body.get('peer_errors'), 'unverified pair')
    _known(all(body.get(k) for k in ('binding','owner','tx_selection','fangge','fangge_checks',
                 'ws63','rx_lead')), 'incomplete typed pair')
    checks = body['fangge_checks']
    _known(all(checks[k] is True for k in ('same_member','open_member','dual_path','start_reply',
           'reverse_start','source_order','suite_binding','suite_both_ac2')), 'incomplete OPEN or START binding')
    if r['fault']:
        raise _Unknown('fault snapshot has no normal closure')
    b, tx, g = body['binding'], body['tx_selection'], body['fangge']
    _fields(tx['scope'], parent=r['parent'], generation=r['generation'])
    owner = (r['parent'], tx['epoch'], b['t_acb'], tx['handle'])
    _need(tuple(body['owner']) == owner, 'crossed T installation')
    for tag in ('END','SOURCE_RUN'):
        rows = body['ws63'][tag]
        _known(rows, 'missing T '+tag)
        _need(len(rows) == 1, 'ambiguous T '+tag)
        _, src = _one(raw, tag)
        # ws63() retains all numeric fields, including the T stream timestamps.
        _fields(rows[0], **{k:v for k,v in src.items() if type(v) is int})
    _fields(b, member_slot=0)
    _fields(g, generation=b['g_generation'], conn=b['g_connection'], member=b['g_handle'], streaming=3)
    ident = dict(generation=g['generation'], conn=g['conn'], member=g['member'])
    lead = body['rx_lead']
    _fields(lead, **ident, complete=True, due=g['source_begin'])
    _need(lead['begin'] > 0 and lead['begin']+400000 == lead['due'] <= lead['observed']
          <= g['first_generated'] <= g['last_generated'] <= g['source_end'], 'G source origin')
    sdk = g['tx_indices']
    _need(type(sdk) is list and all(type(i) is int and 0 <= i < _COUNT for i in sdk)
          and sdk == sorted(set(sdk)) and len(sdk) == g['accepted'] <= g['generated'] <= _COUNT, 'G SDK bitmap')
    h, d, f = (body[k] for k in ('tx_handoff','tx_dispatch','first_tx_icb'))
    _known(sdk and f and h and d and body['first_tx_handoff'] is True and d['comparable'] is True,
           'no G source witness')
    ident.update(set=b['external_set'], slot=b['label'])
    for entry in (h,d,f):
        _fields(entry, **ident)
    for entry in (h,d):
        _fields(entry, group_handle=b['g_local_group'])
    _need(f['observed_us'] >= max(g['first_generated'], lead['due']+sdk[0]*10000), 'early first G TX')
    _fields(f, pb=0, ts=0, length=329, dli_extent=324, sdu_field=320, complete_vector=True,
            psn_matches_ramp=True, transport_return=0, irq=0, psn=sdk[0], ramp_index=sdk[0])
    _known(all(q[k] == sdk for q, keys in ((h,('entered','returned_ok')), (d,('host','hci','returned')))
               for k in keys), 'SDK/A4 coverage differs')
    received, accepted = set(m['t_indices']), set(sdk)
    _need(received <= accepted, 'T ramp absent from same-source SDK/A4')
    return dict(t_owner=list(owner), t_generation=r['generation'], g_owner=ident,
                source_begin_us=g['source_begin'], first_g_psn=f['psn'], g_sdk_a4_indices=sdk[:],
                received_source_indices=sorted(received), missing_source_indices=sorted(accepted-received))


def _events(raw, m, samples, body, mapped, classes):
    r = m['row']
    _known(classes and mapped and samples and not any(r[k] for k in ('dup','outside','changes','reorder')),
           'no stable one-to-one callback axis')
    t, tx, b = body['ws63'], body['tx_selection'], body['binding']
    _fields(mapped['identity'], parent=r['parent'], child=tx['epoch'], handle=tx['handle'], role=1)
    _fields(mapped, anchor=b['instant'], group_ticks=80, events=len(classes))
    _known(not mapped['map_fault'] and mapped['identity']['installation'] > 0, 'unconfirmed T event axis')
    track = mapped['event_track']
    _fields(track, first=0)
    _need(len(track['codes']) == len(classes) <= 384, 'descriptor extent')
    clean = []
    for e, ((kind,length), code) in enumerate(zip(classes, track['codes'])):
        k = track['legend'][code]['kind']
        _need((kind == 'clean_nonzero') == (k == 'clean_nonzero'), 'different clean RXPD axis')
        if kind == 'clean_nonzero':
            _need(length == 324, 'clean RXPD length')
            clean.append(e)
    n = len(clean)
    _known(n == r['rx'] and not t['END'][0]['bad'], 'RXPD to callback coverage')
    for tag, keys in [('RX_NATIVE','queued delivered released'), ('RX_SERVICE','seen pushed'),
                      ('RX_PERIODIC','accepted delivered'), ('RX_PUBLIC','ingress delivered')]:
        _known(t[tag], 'missing '+tag)
        row, = t[tag]
        _known(all(row[k] == n for k in keys.split()), 'incomplete '+tag)
    _, s = _one(raw, 'RX_IDENTITY_SCOPE', generation=r['parent'], capacity=4, origin=0)
    _known(all(s[k] == n for k in ('seen','derived','mapped','event_match','sed_match')) and
           s['samples'] == len(samples) and not (s['invalid'] or s['clock_errors'] or s['saturated']),
           'incomplete RX_IDENTITY_SCOPE')
    ids, profiles = (_rows(raw, tag) for tag in ('RX_IDENTITY', 'RX_IDENTITY_PROFILE'))
    _known(len(ids) == len(profiles) == len(samples), 'missing identity prefix')
    for i, (seq, frame) in enumerate(samples):
        p = dict(slot=i, generation=r['parent'], epoch=tx['epoch'])
        _fields(ids[i][1], **p, source_generation=r['generation'], native_event=seq,
                sed_group=seq, group=seq, sdu=seq, fragment=0, bytes=320)
        _fields(profiles[i][1], **p, instant=b['instant'], group_ticks=80, period_us=10000,
                sdu_bytes=320, new_packets=1, flush=1)
        _need(clean[i] == seq and (seq-frame)&_MASK == r['base'], 'callback prefix vs actual T event')
    pairs = sorted([seq,i] for i,seq in m['t_seq_by_ramp'])
    _need([seq for seq,_ in pairs] == clean, 'clean events vs anchored local sequences')
    return pairs


def join(raw, body=None, mapped=None, classes=None):
    """Caller supplies one verified reset slice and its own analyse/replay_window/descriptor_axis.
    No original verdict changes. A missing slot is never labelled as an RF loss."""
    m = decode(raw)
    out = dict(local=m, direct_seq_ramp=None, peer=None, event_ramp=None, unknown=None)
    if m is None:
        out['unknown'] = 'missing QUERY_RX_MAP'
        return out
    try:
        out['direct_seq_ramp'] = _local(raw, m)
        out['peer'] = _peer(raw, m, body)
        out['event_ramp'] = _events(raw, m, out['direct_seq_ramp'], body, mapped, classes)
    except _Unknown as exc:
        out['unknown'] = str(exc)
    except KeyError as exc:
        out['unknown'] = 'missing field '+str(exc)
    return out
