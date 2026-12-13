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
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyze_control import native_sed_map
from channel_map_evidence import board, IDENTITY, MASK, _delta
from media_evidence import ws63, RXPD_DONE, RXPD_MASK
from sed_channels import RF, TWO_MHZ, as_hex, projections
from pcm_observation_evidence import native_counter_observation
from pcm_session_evidence import rx_phase_observation, rx_error_observation
from secure_pcm_evidence import _row
from syncword_reference import encode


REVERSE = tuple(int(f'{i:08b}'[::-1], 2) for i in range(256))
UART = Path('observe/23121309.uart.bin')
TRACK_CAPACITY = 384
BLOCK_EVENTS = 64
STAMP_CAPACITY = 24
STAMP_FIELDS = 'i n event scheduled status local fine remote remote_fine window ref age_us rx rx_fine'.split()
STAMP_ROW = re.compile(rb'\[AUDIOPCM\] RX_STAMP_ROW ' +
                       b' '.join(k.encode()+rb'=(0|[1-9][0-9]{0,9})' for k in STAMP_FIELDS) + rb' irq=0\r\n')
BASE_VALUES = re.compile(rb'first=(0|[1-9][0-9]{0,11}) second=(0|[1-9][0-9]{0,11}) irq=0\r\n')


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
        if m['checks'].get('vendor_b2_map') is True:
            first = edges[0]['g_candidates']['and'] if edges else as_hex(alternatives['and'])
            require(as_hex(actual) == first, 'B2 readback differs from initial intersection')
            forms.append('b2_centres')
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


def stamp_selection(track):
    """Recompute the bounded, non-wrapping sample order from all DONE classes."""
    counts = Counter(clean=0, sync=0, other=0)
    selected = []
    classes = []
    for e, code in enumerate(track['codes']):
        sig = track['legend'][code].get('signature', RXPD_DONE)
        kind = 'sync' if sig & 1 else 'other' if sig & RXPD_MASK else 'clean'
        classes.append(kind)
        counts[kind] += 1
        n = counts[kind]
        if n <= (2 if kind == 'sync' else 4) or (kind == 'other' and not n % 8):
            selected.append(e)
    return classes, counts, selected[:STAMP_CAPACITY], max(0, len(selected)-STAMP_CAPACITY)


def stamp_time(row, kind, anchor, reservation):
    """Local RXPD vs scheduler. The parent projection starts one guard tick earlier."""
    nominal = (anchor + 80*row['event']) & MASK
    expected = 125 * (_delta(nominal, row['remote']) - 1) - row['remote_fine']
    out = dict(expected_us=expected, offset_us=None, residual_us=None, timing_use='unusable',
               rx_timestamp_valid=False)
    if kind == 'sync':
        return dict(out, reason='bit0')
    if row['rx_fine'] > 125:
        return dict(out, reason='fine_out_of_range')
    if (row['rx'], row['rx_fine']) == (0, 0) and kind == 'other':
        return dict(out, reason='ambiguous_zero')
    # Raw zero carries into the next coarse tick. Keep 30-bit wrap arithmetic
    # identical to sync_in_reservation(), including its one-tick guard.
    fine = 125 - row['rx_fine']
    dt = _delta((row['rx'] + fine//125) & MASK, row['local']) * 125 + fine%125 - row['fine']
    if not 0 <= dt <= reservation + 125:
        return dict(out, reason='outside_reservation', offset_us=dt)
    return dict(out, timing_use='clean' if kind == 'clean' else 'conditional',
                rx_timestamp_valid=kind == 'clean', offset_us=dt, residual_us=dt-expected)


def stamp_base_read(line, scope, row):
    """Bind two raw 39-bit reads to the adjacent, already checked stamp."""
    identity = {k:row[k] for k in ('i', 'n', 'event')}
    prefix = (f'[AUDIOPCM] RX_STAMP_BASE version=1 generation={scope["generation"]} '
              f'handle={scope["handle"]} i={row["i"]} n={row["n"]} event={row["event"]} ').encode()
    match = line.startswith(prefix) and BASE_VALUES.fullmatch(line, len(prefix))
    require(match, 'RX stamp base row shape or identity')
    first, second = map(int, match.groups())
    require(max(first, second) < 1 << 39, 'RX stamp base outside 39 bits')
    return dict(identity, first=first, second=second, stable_raw=first if first == second else None)


def rx_stamp_report(raw, track, scope, maps, phase, errors, samples, required, *, base_reads=False):
    plan = maps['plan']
    classes, counts, selected, overflow = stamp_selection(track)
    lines = raw.splitlines(keepends=True)
    positions = [i for i, line in enumerate(lines) if b'RX_STAMP' in line]
    readings = []
    if positions:
        start = positions[0]
        stride = 2 if base_reads else 1
        expected = ('[AUDIOPCM] RX_STAMP_SCOPE version=1 result=0 '
                    f'generation={scope["generation"]} handle={scope["handle"]} descriptors={len(classes)} '
                    f'clean={counts["clean"]} sync={counts["sync"]} other={counts["other"]} '
                    f'missing=0 sampled={len(selected)} overflow={overflow} irq=0\r\n')
        previous = b'RX_ERROR_ROW' if errors else b'RX_ERROR'
        end = positions[-1] + 1
        require(start > 0 and lines[start-1].startswith(b'[AUDIOPCM] '+previous+b' ') and
                end < len(lines) and lines[end].startswith(b'[AUDIOPCM] RX_STATUS ') and
                lines[start] == expected.encode() and
                positions == list(range(start, start+1+stride*len(selected))), 'RX stamp scope or extent')
        require(not (required or base_reads) or not overflow, 'RX stamp overflow')
        source = []
        for i,e in enumerate(selected):
            index = start+1+stride*i
            match = STAMP_ROW.fullmatch(lines[index])
            require(match, 'RX stamp row shape')
            row = dict(zip(STAMP_FIELDS, map(int, match.groups())))
            require(row['i'] == i and row['n'] == e+1 and row['event'] == row['scheduled'] == e and
                    row['status'] <= 65535 and row['window'] <= 65535 and row['rx_fine'] <= 1023 and
                    all(row[k] <= MASK for k in ('rx','local','remote')) and
                    row['fine'] < 125 and row['remote_fine'] < 125 and 0 < row['ref'] <= 0xffffffff and
                    row['age_us'] <= 100000, 'RX stamp order or metadata')
            require(e not in samples or samples[e]['status'] == row['status'], 'RX stamp raw status conflict')
            for other in phase + errors:
                if other['event'] == e:
                    require(all(row[k] == other[k] for k in STAMP_FIELDS[1:]), 'RX stamp clock conflict')
            if base_reads:
                readings.append(stamp_base_read(lines[index+1], scope, row))
            source.append(row)
    else:
        require(not (required or base_reads), 'missing RX stamp scope')
        source, overflow = phase, None

    rows = []
    readbacks = {a['counter']:a for a in maps['startup'] + maps['before_changes'] +
                 maps['changes'] + [maps['current']]}
    for row in source:
        e = row['event']
        code = track['codes'][e]
        item = track['legend'][code]
        require(row['status'] & (RXPD_DONE | RXPD_MASK) == item.get('signature', RXPD_DONE),
                'RX stamp event class conflict')
        if e in readbacks:
            a = readbacks[e]
            require((row['local'], row['fine'], row['remote'], row['remote_fine'], row['ref'], row['age_us']) ==
                    (a['local'], a['local_fine'], a['remote'], a['remote_fine'], a['ref'], a['age']),
                    'RX stamp event map conflict')
        r = {k:row[k] for k in STAMP_FIELDS}
        r.update({'class':classes[e], 'track_code':code, 'bin_raw11':item.get('raw11')})
        r.update(stamp_time(row, classes[e], plan['anchor'], plan['reservation']))
        rows.append(r)
    by_class = {}
    for kind,total in counts.items():
        subset = [r for r in rows if r['class'] == kind]
        usable = [r for r in subset if r['residual_us'] is not None]
        group = dict(total=total, sampled=len(subset), usable=len(usable),
                     rx_timestamp_valid=sum(r['rx_timestamp_valid'] for r in subset),
                     timing_use=dict(Counter(r['timing_use'] for r in subset)))
        for key in ('offset', 'residual'):
            values = [r[key+'_us'] for r in usable]
            group[key+'_min_us'] = min(values, default=None)
            group[key+'_max_us'] = max(values, default=None)
            group[key+'_span_us'] = max(values)-min(values) if values else None
        by_class[kind] = group
    report = dict(version=1, mode='class_sampled' if positions else 'sparse_phase', overflow=overflow,
                complete_selection=bool(positions) and not overflow, by_class=by_class, rows=rows,
                scope='Offset from local schedule, residual vs parent projection of OPEN + event*80 ticks. '
                      'Other errors are conditional arithmetic only, sync denotes status bit 0. '
                      'No timestamp freshness, measured channel, authentication, matching packet or PCM proof.')
    if base_reads:
        require(readings, 'no RX stamp base samples')
        report['base_reads'] = dict(version=1, generation=scope['generation'], handle=scope['handle'],
            sampled=len(readings), mismatches=sum(r['stable_raw'] is None for r in readings), rows=readings,
            scope='Raw read agreement only. No sequence, freshness, MIC, frequency or recovery verdict.')
    return report


def predict(anchor, seed, total, edges):
    """Use one PRN for all projections. Only the T map itself is a readback."""
    for e in range(total):
        edge = next(b for b in reversed(edges) if b['event'] <= e)
        tick = (anchor + e*80) & MASK
        random = prn(tick, seed)
        live = int.from_bytes(bytes.fromhex(edge['t_live']), 'little')
        g_rf = {}
        for policy, origin in (('follow', edge), ('hold', edges[0])):
            for shape in ('and', 'merge'):
                candidate = int.from_bytes(bytes.fromhex(origin['g_candidates'][shape]), 'little')
                g_rf[policy+'_'+shape] = RF[physical(random, candidate)]
        yield e, live, dict(revision=edge['revision'], g_tick=tick, prn=random,
                            initial_physical=random % 76, t_rf=RF[physical(random, live)], g_rf=g_rf)


def compare(anchor, seed, total, edges, samples, bit0, track=None, *, predictions=None):
    """The T input is its actual SED; extra hardware filtering is unknown."""
    reports = {p+'_'+k: dict(same_total=0, same_bit0=[], same_clear=[], different_bit0=[], different_clear=[])
               for p in ('follow', 'hold') for k in ('and', 'merge')}
    if track:
        for summary in reports.values():
            summary['by_event_class'] = {k: dict(counts={}, bit0=0, signature_8010=0)
                                         for k in ('same', 'different')}
    direct = []
    if predictions is not None:
        require(track and len(track['codes']) == total <= TRACK_CAPACITY, 'complete event track required')
    for e, live, hop in predict(anchor, seed, total, edges):
        if track:
            code = track['codes'][e]
            sig = track['legend'][code].get('signature', RXPD_DONE)
        if predictions is not None:
            # §6.10.3.3: re-rank in the bandwidth-specific eligible set.
            # Filtering only a final odd RF would miss changes to the rank
            # of *even* centres reached via the full-table remap.
            initial = RF[hop['initial_physical']]
            filtered = RF[physical(hop['prn'], live & TWO_MHZ)]
            predictions.append(dict(event=e, code=code, literal_sample=e in samples,
                                    initial_rf=initial, t_2mhz_rf=filtered,
                                    t_sed_only_eligible=not (hop['t_rf'] & 1), **hop))
        for name, summary in reports.items():
            same = hop['g_rf'][name] == hop['t_rf']
            summary['same_total'] += int(same)
            if track:
                row = summary['by_event_class']['same' if same else 'different']
                row['counts'][code] = row['counts'].get(code, 0) + 1
                row['bit0'] += sig & 1
                row['signature_8010'] += int(sig == 0x8010)
            if e in samples:
                key = ('same' if same else 'different') + ('_bit0' if samples[e]['status'] & 1 else '_clear')
                summary[key].append(e)
        if e in samples:
            direct.append(dict(samples[e], **hop))
    # Bound the count by set intersection, leaving all missing statuses unassigned.
    for r in reports.values():
        lo = max(len(r['same_bit0']), bit0 - (total - r['same_total'] - len(r['different_clear'])))
        hi = min(bit0 - len(r['different_bit0']), r['same_total'] - len(r['same_clear']))
        require(lo <= hi, 'sample/histogram contradiction')
        r['same_bit0_count_bounds'] = [lo, hi]
    return reports, direct


def class_counts(rows, legend):
    counts = Counter(row['code'] for row in rows)
    return dict(total=sum(counts.values()), counts=dict(counts),
                bit0=sum(n for code, n in counts.items() if legend[code].get('signature', 0) & 1))


def model_counts(predictions, legend):
    projected = {}
    for name in predictions[0]['g_rf']:
        same, different = [], []
        for r in predictions:
            bucket = same if r['g_rf'][name] == r['t_2mhz_rf'] else different
            bucket.append(r)
        projected[name] = dict(same=class_counts(same, legend), different=class_counts(different, legend))
    return projected


def revision_counts(predictions, legend, edges):
    """Use the event readback cuts. Keep the original G hold prediction across cuts."""
    starts = [edge['event'] for edge in edges]
    require(starts and starts[0] == 0 and starts == sorted(set(starts)) and
            starts[-1] < len(predictions), 'invalid revision cuts')
    result = []
    for edge, stop in zip(edges, starts[1:] + [len(predictions)]):
        start = edge['event']
        part = predictions[start:stop]
        require(all(r['event'] == i and r['revision'] == edge['revision']
                    for i, r in enumerate(part, start)), 'revision track discontinuity')
        result.append(dict(first=start, last=stop-1, revision=edge['revision'],
                           effective=edge['effective'], t_live=edge['t_live'],
                           observed=class_counts(part, legend),
                           t_2mhz_models=model_counts(part, legend)))
    return result


def explain(predictions, legend):
    """Compare predicted centres against descriptor classes, never against inferred raw statuses."""
    def classes(rows):
        return class_counts(rows, legend)

    projected = model_counts(predictions, legend)
    return dict(version=1,
                scope='Predictions only. t_rf uses the T SED as-is, even outside valid 2 MHz centres. '
                      't_2mhz_rf intersects T SED with eligible centres before remapping. '
                      'Neither is a measured channel. Codes refer to event_track.legend.',
                sed_only_ineligible=classes(r for r in predictions if not r['t_sed_only_eligible']),
                changed_by_filter=classes(r for r in predictions if r['t_rf'] != r['t_2mhz_rf']),
                four_distinct_g=[r['event'] for r in predictions if len(set(r['g_rf'].values())) == 4],
                all_agree=classes(r for r in predictions
                                  if len({r['t_rf'], r['t_2mhz_rf'], *r['g_rf'].values()}) == 1),
                t_2mhz_models=projected, predictions=predictions)


def replay(raw, *, require_event_track=False, explain_events=False, rx_stamps=False,
           require_rx_stamps=False, vendor_child_map_version=0, vendor_rx_base_version=0,
           vendor_b2_map_version=0, vendor_tx_pd_version=0):
    require(raw.count(b'[AUDIOCTRL] FIRST_PARENT_MAP ') == 1, 'first parent witness count')
    require(type(vendor_child_map_version) is int and vendor_child_map_version in (0, 1),
            'unsupported T map policy')
    require(type(vendor_rx_base_version) is int and vendor_rx_base_version in (0, 1) and
            (not vendor_rx_base_version or vendor_child_map_version == 1), 'unsupported RX stamp base policy')
    base_reads = vendor_rx_base_version == 1
    require(type(vendor_b2_map_version) is int and vendor_b2_map_version in (0,1) and
            (not vendor_b2_map_version or
             (base_reads and type(vendor_tx_pd_version) is int and vendor_tx_pd_version == 1)),
            'unsupported B2 map profile')
    require((b'RX_STAMP_BASE' in raw) == base_reads, 'RX stamp base declaration mismatch')
    expected = dict(service_channel_map_binding_version=1)
    if vendor_child_map_version:
        expected.update(vendor_child_map_version=1, service_channel_first_parent_version=1)
    if vendor_b2_map_version:
        expected['vendor_b2_map_version'] = 1
    m = board(raw, expected)
    if vendor_child_map_version:
        require(m.get('checks', {}).get('vendor_child_map') is True, 'unbound T centre projection')
    edges = schedule(m)
    if vendor_child_map_version:
        model = 'b2_centres' if vendor_b2_map_version else 'and'
        require(all(model in edge['t_consistent_with'] for edge in edges),
                'unexpected T centre projection')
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
    rx_stamps = rx_stamps or require_rx_stamps or base_reads
    codes = track_codes(raw, s, require_event_track or explain_events or rx_stamps)
    track = event_track(codes, rows, sampled) if codes else None
    seed = p['sync0'] ^ p['sync1']
    predictions = [] if explain_events else None
    models, direct = compare(plan['anchor'], seed, n, edges, sampled, r['bit0'], track,
                             predictions=predictions)
    return dict(identity={k:h[k] for k in IDENTITY}, map_fault=h['fault'], anchor=plan['anchor'],
                group_ticks=plan['group'], sync_word=encode(pid, 0), seed=seed, events=n,
                timeline=edges, masked_status_counts={hex(k):v for k,v in bins.items()}, bit0=r['bit0'],
                sampled=len(direct), unsampled=n-len(direct), models=models, event_samples=direct,
                **({'event_track': track} if track else {}),
                **({'rx_stamps': rx_stamp_report(raw, track, s, m, phase['rows'], errors['rows'],
                                                sampled, require_rx_stamps, base_reads=base_reads)} if rx_stamps else {}),
                **({'channel_diagnostics': explain(predictions, track['legend'])} if explain_events else {}))


def window(directory, *, require_event_track=False, explain_events=False, rx_stamps=False,
           require_rx_stamps=False, by_revision=False):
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
        plan_path = directory / 'plan.json'
        plan = json.loads(plan_path.read_bytes()) if plan_path.exists() else {}
        require(isinstance(plan, dict), 'invalid trial plan')
        result.update(replay(raw, require_event_track=require_event_track, explain_events=explain_events or by_revision,
                             vendor_child_map_version=plan.get('vendor_child_map_version', 0),
                             vendor_rx_base_version=plan.get('vendor_rx_base_version', 0),
                             vendor_b2_map_version=plan.get('vendor_b2_map_version', 0),
                             vendor_tx_pd_version=plan.get('vendor_tx_pd_version', 0),
                             rx_stamps=rx_stamps, require_rx_stamps=require_rx_stamps))
        if by_revision:
            diag = result['channel_diagnostics']
            diag['by_revision'] = revision_counts(diag['predictions'], result['event_track']['legend'],
                                                  result['timeline'])
        result['replayable'] = True
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        result['insufficient'] = str(exc)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-event-track', action='store_true',
                        help='reject even complete absence of the per-event T descriptor classes')
    parser.add_argument('--explain-events', action='store_true',
                        help='require the full track and compare SED-only vs 2 MHz eligible-set predictions')
    parser.add_argument('--by-revision', action='store_true',
                        help='include --explain-events and split model counts at T live map boundaries')
    parser.add_argument('--rx-stamps', action='store_true',
                        help='join RX stamp samples or legacy sparse phase rows to the complete event track')
    parser.add_argument('--require-rx-stamps', action='store_true',
                        help='require a complete class-selected RX stamp block with no overflow')
    parser.add_argument('windows', nargs='+', type=Path, help='window with observe/23121309.uart.bin')
    args = parser.parse_args()
    windows = [window(d, require_event_track=args.require_event_track, explain_events=args.explain_events,
                      rx_stamps=args.rx_stamps, require_rx_stamps=args.require_rx_stamps,
                      by_revision=args.by_revision)
               for d in args.windows]
    coverage = ('Event samples cover literal rows. Channel diagnostics use all tracked classes. '
                if args.explain_events or args.by_revision else 'Event lists cover literal samples only. ')
    print(json.dumps(dict(version=1, scope='Model only. G tick = OPEN instant + counter * 80; '
                          'T uses reported live SED, G uses four hypotheses. RF number + 2402 = MHz. '
                          'same_total covers all starts. ' + coverage +
                          'No bit 0 cause, actual RF, PCM or retirement verdict.', windows=windows), indent=2))
    return 0 if all(w['replayable'] for w in windows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
