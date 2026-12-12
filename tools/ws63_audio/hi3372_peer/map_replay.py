#!/usr/bin/env python3
"""Offline G/T map hypotheses for one FangGe G, 309 T, GFSK 2 MHz installation.

The T event readbacks, sparse RXPD rows and optional class track are observations. Predicting
the same centre frequency does not establish reception, nor identify bit 0.
No board verdict is modified. Takes window directories, emits JSON to stdout.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyze_control import native_sed_map
from channel_map_evidence import board, IDENTITY, MASK, _delta
from media_evidence import ws63, RXPD_DONE, RXPD_MASK
from pcm_observation_evidence import native_counter_observation
from pcm_session_evidence import rx_phase_observation, rx_error_observation
from secure_pcm_evidence import _row
from syncword_reference import encode


# T/XS 10002 V2.2.0 table 45: physical 0..75, not RF 0..75.
RF = tuple(i for i in range(1, 78) if i != 22)
TWO_MHZ = sum(1 << i for i, rf in enumerate(RF) if rf % 2 == 0)
REVERSE = tuple(int(f'{i:08b}'[::-1], 2) for i in range(256))
UART = Path('observe/23121309.uart.bin')
TRACK_CAPACITY = 384
BLOCK_EVENTS = 64


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def prn(tick, seed):
    """§6.10.3.2. tick is the G scheduling slot, not T's RX window start."""
    x = (tick & 0xffff) ^ seed
    for _ in range(3):
        x = ((REVERSE[x >> 8] << 8 | REVERSE[x & 255]) * 17 + seed) & 0xffff
    return x ^ seed


def physical(random, sed):
    """§6.10.3.3.1–2, conditional on this being the effective usable set."""
    require(0 < sed < 1 << 76, 'invalid physical map')
    first = random % 76
    if sed & (1 << first):
        return first
    rank = (random * sed.bit_count()) >> 16
    for _ in range(rank):
        sed &= sed - 1
    return (sed & -sed).bit_length() - 1


def projections(parent):
    # bmic 79ff4ed4, 0x3c652 and 0x3611c. The latter merges the previous
    # physical bit, plus the upper edge neighbour at physical 19 and 74.
    # These are alternatives, not a standard rule for merging measurements.
    edges = (1 << 19) | (1 << 74)
    return {'and': parent & TWO_MHZ,
            'merge': (parent | parent << 1 | (parent >> 1 & edges)) & TWO_MHZ}


def as_hex(bits):
    return bits.to_bytes(10, 'little').hex()


def schedule(m):
    """Validate one *prefix* of started events, including a later failed start."""
    needed = ('exact_record_shapes', 'same_installation', 'native_readback', 'event_order',
              'plan_matches_original_ready', 'changes_accounted', 'reservation_identity',
              'parent_history_complete_at_retirement', 'first_map_binding')
    missing = [k for k in needed if not m['checks'][k]]
    require(not missing, 'map evidence: ' + ', '.join(missing))
    h, plan = m['header'], m['plan']
    n = h['events']
    require(h['version'] == h['role'] == 1 and 8 <= n < 65536 and
            h['startup'] == h['capacity'] == h['change_capacity'] == len(m['startup']) == 8 and
            h['changes'] == h['kept'] == len(m['changes']) == len(m['before_changes']) <= 8 and
            h['result'] == h['overflow'] == h['invalid'] == h['saturated'] == h['irq'] == 0 and
            m['map_transition_overlap'] is False, 'incomplete or overlapping event timeline')
    fault = m['fault_evidence'].get('fault')
    if h['fault'] or m['fault_evidence']['present']:
        require(fault and all(fault[k] == h[k] for k in IDENTITY) and
                h['fault'] == fault['fault'] == fault['error'] == -9 and
                fault['starts'] == fault['event'] == n and fault['valid'] == fault['scheduled'] == 1 and
                fault['cancels'] == fault['counter_fault'] == fault['irq'] == 0,
                'fault not isolated to the next event')
    wire = bytes.fromhex(plan['wire'])
    require(wire[14] == 1 and plan['group'] == 80 and wire[28] == 0 and wire[29] & 15 == 5
            and wire[22:25] == wire[25:28], 'expected single event 10 ms GFSK 2 MHz')
    history = m['parent_transitions']
    require(all(0 <= r['effective'] <= MASK and r['approved'] == r['settled'] == 1 for r in history),
            'pending parent transition')
    for parent in history:
        for field in ('old', 'new'):
            bits = int.from_bytes(bytes.fromhex(parent[field]), 'little')
            require(bits < 1 << 78 and not bits & (1 | 1 << 22) and bits.bit_count() >= 2,
                    'invalid parent protocol map')
    # The generic first-parent verifier assumes an unfiltered child. Check
    # the pinned parent against the unmodified history also for filtered T.
    pins = m.get('first_parent_witnesses', [])
    first_parent = history[m['first']['revision'] - 1]
    require(len(pins) == 1 and all(pins[0][k] == first_parent[k] for k in IDENTITY +
            ['version','result','revision','effective','old','new','approved','settled','failed']),
            'missing or inconsistent pinned parent')
    # Use the reported before/after counter edges. The plan snapshot alone
    # cannot establish which revision ran on a later event.
    cuts = [m['first']] + m['changes']
    edges = []
    for row in cuts:
        parent = history[row['revision'] - 1]
        full = int.from_bytes(native_sed_map(bytes.fromhex(parent['new'])), 'little')
        alternatives = projections(full)
        require(all(alternatives.values()), 'empty G candidate')
        actual = int.from_bytes(bytes.fromhex(row['live']), 'little')
        forms = [k for k, v in dict(full=full, **alternatives).items() if v == actual]
        require(forms, 'T readback outside tested projections')
        edges.append(dict(event=row['counter'], revision=row['revision'], effective=row['effective'],
                          parent_wire=parent['new'], parent_sed=as_hex(full), t_live=row['live'],
                          t_consistent_with=forms, g_candidates={k: as_hex(v) for k,v in alternatives.items()}))
    for row in m['startup'] + m['before_changes'] + cuts + [m['current']]:
        e = row['counter']
        require(0 <= e == row['ordinal'] - 1 == row['group_index'] < n, 'counter/ordinal mismatch')
        edge = next(c for c in reversed(cuts) if c['counter'] <= e)
        require(all(row[k] == edge[k] for k in ('revision', 'effective', 'live')),
                'contradictory event map')
        require(all(_delta(row['remote'], later['effective']) * 125 + row['remote_fine'] +
                    row['span'] <= 0 for later in history[row['revision']:]),
                'later parent transition already effective')
    return edges


def sampled_events(rows, phase, errors):
    """Deduplicate literal samples. A histogram count never supplies ordinals."""
    total = rows['RXPD_SCOPE'][0]['descriptors']
    observed = {}
    for tag, group in [('RXPD_HEAD', rows['RXPD_HEAD']), ('RXPD_ERROR', rows.get('RXPD_ERROR', [])),
                       ('RX_PHASE_ROW', phase), ('RX_ERROR_ROW', errors)]:
        for r in group:
            e = r['event']
            require(0 <= e == r.get('scheduled', e) == r['n'] - 1 < total and
                    r['status'] & RXPD_DONE, 'unbound event sample')
            item = observed.setdefault(e, dict(event=e, status=r['status'], sources=[]))
            require(item['status'] == r['status'] and tag not in item['sources'], 'conflicting RXPD')
            item['sources'].append(tag)
            if 'word' in r:
                require(item.setdefault('word', r['word']) == r['word'], 'conflicting length word')
                item['raw11'] = r['raw11']
    bins = {r['signature']:r['count'] for r in rows.get('RX_STATUS_BIN', [])}
    observed_bins = Counter(r['status'] & (RXPD_DONE | RXPD_MASK) for r in observed.values()
                            if r['status'] & RXPD_MASK)
    require(all(n <= bins.get(sig, 0) for sig,n in observed_bins.items()) and
            len(observed) - sum(observed_bins.values()) <= total - sum(bins.values()),
            'literal samples exceed histogram')
    return observed


def track_codes(raw, scope, required):
    """One complete contiguous task dump. Bind its header to the checked RXPD scope."""
    if b'RX_EVENT_TRACK' not in raw and b'RX_EVENT_BLOCK' not in raw:
        require(not required, 'missing RX event track')
        return None
    n = scope['descriptors']
    require(0 < n <= TRACK_CAPACITY, 'RX event track capacity')
    lines = [line.removesuffix(b'\r') for line in raw.split(b'\n')]
    indices = [i for i, line in enumerate(lines) if b'RX_EVENT_TRACK' in line or b'RX_EVENT_BLOCK' in line]
    first, last = indices[0], indices[-1]
    require(first > 0 and last+1 < len(lines) and
            lines[first-1].startswith((b'[AUDIOPCM] RXPD_HEAD ', b'[AUDIOPCM] RXPD_ERROR ')) and
            lines[last+1].startswith(b'[AUDIOPCM] RX_NATIVE ') and
            last-first == len(indices)-1 == (n+BLOCK_EVENTS-1)//BLOCK_EVENTS,
            'missing, repeated or misplaced RX event block')
    identity = ' '.join(f'{k}={scope[k]}' for k in ('generation', 'handle', 'cookie'))
    expected = (f'[AUDIOPCM] RX_EVENT_TRACK version=1 {identity} first=0 descriptors={n} kept={n} '
                f'capacity={TRACK_CAPACITY} discontinuities=0 overflow=0 irq=0')
    require(lines[first] == expected.encode(), 'incomplete, stale or discontinuous RX event track')
    codes = ''
    for line in lines[first+1:last+1]:
        prefix = f'[AUDIOPCM] RX_EVENT_BLOCK offset={len(codes)} codes='.encode()
        require(line.startswith(prefix) and len(line)-len(prefix) == min(n-len(codes), BLOCK_EVENTS),
                'RX event block offset or extent')
        codes += line[len(prefix):].decode('ascii')
    return codes


def event_track(codes, rows, samples):
    """Class only. The error length field may be stale and is never a payload witness."""
    boundary, phase, length = (rows[k][0] for k in ('RX_BOUNDARY', 'RX_PHASE', 'RX_LENGTH'))
    legend = {'1': dict(kind='clean_zero'), '2': dict(kind='clean_nonzero')}
    expected = {'1': boundary['zero'], '2': boundary['valid']-boundary['zero']}
    for i, row in enumerate(rows.get('RXPD_ERROR', [])):
        code = format(i+3, 'x')
        legend[code] = dict(kind='error', signature=row['signature'], raw11=row['raw11'])
        expected[code] = row['count']
        require(codes.find(code) == row['event'], 'RX event first error bin')
    require(Counter(codes) == Counter(expected), 'RX event code or histogram')
    rejected = [i for i, code in enumerate(codes) if code not in '12']
    if rejected:
        require((phase['first'], phase['first_event'], phase['last'], phase['last_event']) ==
                (rejected[0]+1, rejected[0], rejected[-1]+1, rejected[-1]), 'RX event error range')
    require([row['event'] for row in rows.get('RX_ERROR_ROW', [])] == rejected[:4],
            'RX event first errors')
    for e, sample in samples.items():
        code = codes[e]
        item = legend[code]
        require((sample['status'] & (RXPD_DONE | RXPD_MASK)) == item.get('signature', RXPD_DONE),
                'RX event signature conflict')
        if 'raw11' in sample:
            value = sample['raw11']
            require((code == ('2' if value else '1')) if code in '12' else item['raw11'] == value,
                    'RX event length conflict')
    if boundary['gt4']:
        require(boundary['event'] < len(codes) and codes[boundary['event']] == '2',
                'RX event first long frame')
    if length['queried']:
        e = length['event']
        require(e < len(codes) and codes[e] == ('2' if length['first_raw'] else '1') and
                (length['queried'] != boundary['valid'] or not any(c in '12' for c in codes[:e])),
                'RX event first length query')
    if length['nonzero']:
        e = length['nonzero_event']
        require(e < len(codes) and codes[e] in '12', 'RX event nonzero length query')
    return dict(version=1, first=0, cookie=boundary['cookie'], codes=codes, legend=legend,
                scope='T descriptor classes indexed by event, no inferred raw words or peer packets')


def compare(anchor, seed, total, edges, samples, bit0, track=None):
    """The T input is its actual SED; extra hardware filtering is unknown."""
    reports = {p+'_'+k: dict(same_total=0, same_bit0=[], same_clear=[], different_bit0=[], different_clear=[])
               for p in ('follow', 'hold') for k in ('and', 'merge')}
    if track:
        for summary in reports.values():
            summary['by_event_class'] = {k: dict(counts={}, bit0=0, signature_8010=0)
                                         for k in ('same', 'different')}
    direct = []
    for e in range(total):
        edge = next(b for b in reversed(edges) if b['event'] <= e)
        tick = (anchor + e*80) & MASK
        random = prn(tick, seed)
        t_phy = physical(random, int.from_bytes(bytes.fromhex(edge['t_live']), 'little'))
        g_rf = {}
        for name, summary in reports.items():
            policy, shape = name.split('_')
            origin = edge if policy == 'follow' else edges[0]
            g_map = int.from_bytes(bytes.fromhex(origin['g_candidates'][shape]), 'little')
            g_phy = physical(random, g_map)
            g_rf[name] = RF[g_phy]
            same = g_phy == t_phy
            summary['same_total'] += int(same)
            if track:
                code = track['codes'][e]
                sig = track['legend'][code].get('signature', RXPD_DONE)
                row = summary['by_event_class']['same' if same else 'different']
                row['counts'][code] = row['counts'].get(code, 0) + 1
                row['bit0'] += sig & 1
                row['signature_8010'] += int(sig == 0x8010)
            if e in samples:
                key = ('same' if same else 'different') + ('_bit0' if samples[e]['status'] & 1 else '_clear')
                summary[key].append(e)
        if e in samples:
            direct.append(dict(samples[e], revision=edge['revision'], g_tick=tick, prn=random,
                               initial_physical=random % 76, t_rf=RF[t_phy], g_rf=g_rf))
    # Bound the count by set intersection, leaving all missing statuses unassigned.
    for r in reports.values():
        lo = max(len(r['same_bit0']), bit0 - (total - r['same_total'] - len(r['different_clear'])))
        hi = min(bit0 - len(r['different_bit0']), r['same_total'] - len(r['same_clear']))
        require(lo <= hi, 'sample/histogram contradiction')
        r['same_bit0_count_bounds'] = [lo, hi]
    return reports, direct


def replay(raw, *, require_event_track=False):
    require(raw.count(b'[AUDIOCTRL] FIRST_PARENT_MAP ') == 1, 'first parent witness count')
    m = board(raw, dict(service_channel_map_binding_version=1))
    edges = schedule(m)
    h, plan = m['header'], m['plan']
    counter = native_counter_observation(raw)
    phase, errors = rx_phase_observation(raw), rx_error_observation(raw)
    rows = ws63(raw)
    require(counter['pass'] and phase['pass'] and errors['pass'] and rows.get('rxpd_accounted'),
            'counter, phase, error or RXPD accounting')
    p = _row(raw, 'PHY_OBSERVE', 'result generation profile checks mismatches format_tx format_rx '
             'bw_tx bw_rx sed92 sync0 sync1 sync2 sync3 handle irq', subsystem='PCM')
    n = h['events']
    pid = int.from_bytes(bytes.fromhex(plan['wire'])[22:25], 'little')
    require(p and p['profile'] == 2 and p['checks'] >= n and p['result'] == p['irq'] ==
            p['mismatches'] == p['format_tx'] == p['format_rx'] == p['sync2'] == p['sync3'] == 0 and
            p['bw_tx'] == p['bw_rx'] == 1 and p['sed92'] & 0x6707 == 0x0101 and
            0 <= p['sync0'] <= 65535 and 0 <= p['sync1'] <= 65535 and
            p['sync0'] | p['sync1'] << 16 == encode(pid, 0), 'PHY/sync readback')
    c, s, r = counter['rows'][0], rows['RXPD_SCOPE'][0], phase['headers'][0]
    require(h['handle'] == s['handle'] == p['handle'] and
            h['child'] == c['generation'] == s['generation'] == r['generation'] == p['generation'] and
            r['group_ticks'] == 80 and r['event_step'] == 1 and c['cancels'] == c['wraps'] == 0 and
            n == c['starts'] == s['descriptors'] == r['descriptors'], 'one descriptor per start')
    bins = {x['signature']:x['count'] for x in rows.get('RX_STATUS_BIN', [])}
    require(r['bit0'] == sum(v for k,v in bins.items() if k & 1), 'bit 0 histogram')
    sampled = sampled_events(rows, phase['rows'], errors['rows'])
    codes = track_codes(raw, s, require_event_track)
    track = event_track(codes, rows, sampled) if codes else None
    seed = p['sync0'] ^ p['sync1']
    models, direct = compare(plan['anchor'], seed, n, edges, sampled, r['bit0'], track)
    return dict(identity={k:h[k] for k in IDENTITY}, map_fault=h['fault'], anchor=plan['anchor'],
                group_ticks=plan['group'], sync_word=encode(pid, 0), seed=seed, events=n,
                timeline=edges, masked_status_counts={hex(k):v for k,v in bins.items()}, bit0=r['bit0'],
                sampled=len(direct), unsampled=n-len(direct), models=models, event_samples=direct,
                **({'event_track': track} if track else {}))


def window(directory, *, require_event_track=False):
    result = dict(window=str(directory), replayable=False)
    try:
        raw = (directory / UART).read_bytes()
        result['sha256'] = hashlib.sha256(raw).hexdigest()
        manifest = directory / 'SHA256SUMS'
        if manifest.is_file():
            matches = [v[0] for line in manifest.read_text().splitlines()
                       if len(v := line.split(maxsplit=1)) == 2 and v[1] in (str(UART), './'+str(UART))]
            require(matches == [result['sha256']], 'missing, duplicated or mismatched UART SHA256SUMS')
        result['checked_manifest'] = manifest.is_file()
        result.update(replay(raw, require_event_track=require_event_track), replayable=True)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        result['insufficient'] = str(exc)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-event-track', action='store_true',
                        help='reject even complete absence of the per-event T descriptor classes')
    parser.add_argument('windows', nargs='+', type=Path, help='window with observe/23121309.uart.bin')
    args = parser.parse_args()
    windows = [window(d, require_event_track=args.require_event_track) for d in args.windows]
    print(json.dumps(dict(version=1, scope='Model only. G tick = OPEN instant + counter * 80; '
                          'T uses reported live SED, G uses four hypotheses. RF number + 2402 = MHz. '
                          'same_total covers all starts. Event lists cover literal samples only. '
                          'No bit 0 cause, actual RF, PCM or retirement verdict.', windows=windows), indent=2))
    return 0 if all(w['replayable'] for w in windows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
