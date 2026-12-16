"""One retired TX_RETIRE binding. RXPD bit patterns only, no packet or delivery inference."""
from collections import Counter
import re

import map_replay as maps
from map_replay import RXPD_DONE, RXPD_MASK, require


_SCOPE = 'version generation handle cookie descriptors first_n ambiguous irq'
_ROW = 'n event index status control word coarse fine_raw'
_PROFILE = dict(vendor_child_map_version=1, vendor_rx_base_version=1,
                vendor_tx_pd_version=1, vendor_b2_map_version=1)


def _read(line, tag, keys):
    pattern = rb'\[AUDIOPCM\] RX_EDGE_' + tag + b''.join(
        b' ' + key.encode() + rb'=(0|[1-9][0-9]{0,9})' for key in keys.split()) + rb'\r\n'
    match = re.fullmatch(pattern, line)
    require(match, 'RX edge row shape')
    return dict(zip(keys.split(), map(int, match.groups())))


def _slots(total, first):
    # C emits physical order, not chronological order. Trigger at n=1 or 2
    # uses a head slot. Without a trigger the last four keep rotating.
    slots = {}
    for n in range(1, min(total, first+4 if first else total)+1):
        slot = n-1 if n <= 2 else 2+(n-1)%4 if not first or n < first else 6+n-first
        slots[slot] = n
    return [slots[i] for i in sorted(slots)]


def split_block(raw):
    """Syntax and storage only. A missing DONE keeps zero placeholders, no attribution."""
    lines = raw.splitlines(keepends=True)
    pos = [i for i, line in enumerate(lines) if b'RX_EDGE' in line]
    require(1 <= len(pos) <= 12, 'RX edge block count')
    start, end = pos[0], pos[-1]+1
    require(start and end < len(lines) and end-start == len(pos)
            and lines[start-1].startswith(b'[AUDIOPCM] RX_EVENT_BLOCK ')
            and lines[end].startswith(b'[AUDIOPCM] RX_NATIVE '), 'misplaced RX edge block')
    s = _read(lines[start], b'SCOPE', _SCOPE)
    total, first = s['descriptors'], s['first_n']
    require(s['version'] == 1 and not s['irq'] and not s['ambiguous']
            and 0 < s['cookie'] <= 0xffffffff and 0 < s['generation'] <= 0xffffffff
            and s['handle'] <= 65535 and first <= total and 0 < total <= maps.TRACK_CAPACITY,
            'RX edge scope')
    rows = [_read(line, b'ROW', _ROW) for line in lines[start+1:end]]
    require([r['n'] for r in rows] == _slots(total, first), 'RX edge physical slots')
    for r in rows:
        done = bool(r['status'] & RXPD_DONE)
        require(r['index'] < 255 and r['coarse'] <= maps.MASK and r['fine_raw'] <= 1023
                and max(r[k] for k in ('event','status','control','word')) <= 65535
                and (done or not (r['control'] or r['word'])), 'RX edge field range or missing DONE')
        r.update(done=done, raw11=r['word']>>5 if done else None,
                 low5=r['word']&31 if done else None, bits_3_7=(r['control']>>3)&31 if done else None)
    return b''.join(lines[:start]+lines[end:]), s, sorted(rows, key=lambda r:r['n'])


def _bind(scope, rows, records, mapped, raw):
    track = mapped['event_track']
    codes, legend = track['codes'], track['legend']
    header = records['RXPD_SCOPE'][0]
    require(all(scope[k] == header[k] for k in ('generation','handle','cookie','descriptors'))
            and scope['cookie'] == track['cookie'] and scope['descriptors'] == len(codes),
            'RX edge binding')
    first = next((n for n,c in enumerate(codes, 1) if c == '2' or legend[c].get('raw11')), 0)
    require(scope['first_n'] == first, 'RX edge trigger')
    head = records['RXPD_HEAD']
    literal = head + records.get('RXPD_ERROR', [])
    stamps = (mapped['rx_stamps']['rows'] + maps.rx_phase_observation(raw)['rows']
              + maps.rx_error_observation(raw)['rows'])
    boundary, length = records['RX_BOUNDARY'][0], records['RX_LENGTH'][0]
    clean = {}
    for r in rows:
        n, e = r['n'], r['event']
        require(r['done'] and e == n-1, 'RX edge event or DONE')
        code = codes[e]
        item = legend[code]
        value = r['raw11']
        require(r['status'] & (RXPD_DONE | RXPD_MASK) == item.get('signature', RXPD_DONE)
                and (code == ('2' if value else '1') if code in '12' else value == item['raw11']),
                'RX edge class conflict')
        require(all(r[k] == hit[k] for hit in literal if hit['n'] == n
                    for k in ('event','index','status','word')), 'RX edge raw conflict')
        require(all((r['event'],r['status'],r['coarse'],r['fine_raw']) ==
                    (hit['event'],hit['status'],hit['rx'],hit['rx_fine'])
                    for hit in stamps if hit['n'] == n), 'RX edge clock conflict')
        # evt_task_gle_iob.c:951 in the pinned library. The stock error
        # branch skips this log. Preserve raw projections there, never claim
        # sequence validity, ACK, or that the logger actually ran.
        r.update(track_code=code, bits_8_12=(r['control']>>8)&31, bits_14_15=r['control']>>14,
                 stock_fields=None)
        if code in '12':
            # RXPD+24 bit 6 supplies the missing bit. +26 is a different word.
            r['stock_fields'] = dict(rxsn=r['bits_3_7'], nesn=r['bits_8_12'],
                                     rxbit_low2=r['bits_14_15'], rxbit=None)
            if length['queried'] and e == length['event']:
                require(value == length['first_raw'], 'RX edge length query')
            if boundary['gt4'] and e == boundary['event']:
                require(value == boundary['first_gt4'], 'RX edge first long word')
            require(value <= 4 or e >= boundary['event'], 'RX edge early long word')
            clean[n] = value
    clean.update((h['n'],h['raw11']) for h in head if not h['rejected'])
    counts = Counter('zero' if not v else 'lt4' if v < 4 else 'four' if v == 4 else 'gt4'
                     for v in clean.values())
    require(all(counts[k] <= boundary[k] for k in counts), 'RX edge clean histogram')
    return dict(**scope, rows=rows,
                scope='Retired descriptor words only. Rejected slots may contain stale data. '
                      'Raw clock fields can wrap. No packet identity or delivery conclusion.')


def replay_window(raw, plan):
    """Call after checking the signed pair, plan, UART digest and selected boot."""
    require(isinstance(plan, dict), 'RX edge trial plan')
    declared = 'vendor_rxpd_window_version' in plan
    require(declared == (b'RX_EDGE' in raw), 'RX edge version/record mismatch')
    if declared:
        for k in ('vendor_rxpd_window_version','vendor_tx_retire_version', *_PROFILE):
            v = plan.get(k, _PROFILE.get(k))
            require(type(v) is int and v == 1, 'unsupported RX edge profile: '+k)
        raw, scope, rows = split_block(raw)
    mapped = maps.replay(raw, require_event_track=True, explain_events=True,
                         require_rx_stamps=True, **_PROFILE)
    if declared:
        mapped['rx_edge'] = _bind(scope, rows, maps.ws63(raw), mapped, raw)
    return mapped


def reuse(rows, first, packets):
    """Compare bounded samples of the same physical T slot, never substitute stale fields."""
    require(first['valid'] and first['stage']=='first_rx' and first['ordinal']==1 and
            0 <= first['index'] < 255, 'no first RX snapshot')
    origin = first['offset'] - 72*first['index']
    require(0 <= origin <= 65536-72 and origin % 2 == 0, 'invalid RXPD origin')
    previous, changes, observed = {}, [], set()
    last = -1
    for r in rows:
        e, index = r['event'],r['index']
        require(last < e and r['n']==e+1 and 0 <= index < 255 and origin+72*(index+1) <= 65536,
                'different event order or invalid slot')
        last = e
        if r['raw11']:
            require(r['done'] and r['raw11']==r['word']>>5, 'invalid edge length')
            pd = [p for p in packets if p['valid'] and p['event']==e]
            require(len(pd)==1 and (pd[0]['offset'],pd[0]['status'],pd[0]['control'],pd[0]['length_word']) ==
                    (origin+72*index,r['status'],r['control'],r['word']), 'edge disagrees with local PD')
            p = previous.get(index)
            changes.append(dict(event=e, index=index, offset=pd[0]['offset'],
                previous_observed=None if p is None else p['event'],
                consecutive_coverage=p is not None and all(k in observed for k in range(p['event'],e)),
                changed=None if p is None else [k for k in ('status','control','word','coarse','fine_raw')
                                               if p[k]!=r[k]],
                actual_sender=None, field_freshness=None))
        previous[index] = r
        observed.add(e)
    require(changes and changes[0]['event']==first['event'] and changes[0]['offset']==first['offset'],
            'first descriptor owner mismatch')
    leading = next(r for r in rows if r['event']==first['event'])
    require((leading['status'],leading['control'],leading['raw11']) ==
            (first['status'],first['control'],first['length']), 'first descriptor read mismatch')
    return dict(origin=origin, changes=changes,
                scope='Only observed contents of reused T slots. Neither freshness of each word nor sender identity.')


def clock_intervals(rows, stamps, report, primary, first):
    """Keep ADC and local T intervals separate. Error timestamps remain conditional."""
    rates = primary['instrument']['layout']['adc_rates']
    require(rates==[16000000]*4, 'unexpected CDC1 scan rate')
    constraints = [report[k]['missing_scans']['folded']['rx1'] for k in ('earliest','latest')]
    require(constraints[0]==constraints[1], 'different RX1 empty-control hypotheses')
    scans = constraints[0]
    empty, = (s for s,targets in zip(scans['scans'],scans['candidates'],strict=True)
              if len(targets)==1 and targets[0][:2]==[first-1,'G'])
    control, = (v for v in primary['observations']+report['edge_observations']
                if v['channel']==1 and v['start']==empty and v['status']=='empty_control')
    adc = {first-1: (empty,control['header28'])}
    for p in report['positions']:
        # Neither a held-out failure nor a second feasible sender can be
        # resolved by importing the T descriptor or by taking the closest scan.
        options = [o for o in p['options'] if o['with_holes']]
        if not p['holdout_match'] or len(options)!=1 or not options[0]['continuous']:
            continue
        fit = options[0]['comparison']
        if fit['sender_if_fit_holds']=='G':
            e = fit['event_if_fit_holds']
            s, = (s for ch,s,_ in p['observations'] if ch==1)
            require(e not in adc, 'repeated G slot')
            adc[e] = s,p['header28']
    window = {r['event']:r for r in rows}
    require(len(window)==len(rows), 'multiple RX views for one event')
    local = []
    for event in (first-1,first,first+1):
        require(event in adc and event in window, 'unresolved transition position')
        r = window[event]
        require(r['done'] and r['fine_raw']<=125 and (r['coarse'] or r['fine_raw'])
                and not r['status'] & 1, 'missing clock input')
        start, header = adc[event]
        item = dict(event=event, rxpd_index=r['index'], status=hex(r['status']), raw_length=r['raw11'],
                    control=r['control'], adc_scan=start, header_length=header>>17,
                    same_low_control=r['control']==(header & 0xffff),
                    coarse=r['coarse'], fine_raw=r['fine_raw'], rejected=bool(r['status'] & RXPD_MASK))
        if local:
            prev = local[-1]
            require(start > prev['adc_scan'], 'nonmonotonic ADC scans')
            item.update(t_raw_interval_us=maps._delta(r['coarse'],prev['coarse'])*125
                        +prev['fine_raw']-r['fine_raw'], adc_delta_scans=start-prev['adc_scan'],
                        status_xor=hex(r['status']^int(prev['status'],16)))
        local.append(item)
    bases = {r['event']:r for r in stamps['base_reads']['rows']}
    aligned = [dict(event=r['event'], nominal_residual_us=r['residual_us'], use=r['timing_use'],
                    validated=r['rx_timestamp_valid'], base=bases[r['event']]['stable_raw'])
               for r in stamps['rows'] if r['event'] in adc and r['event']>=first]
    return dict(positions=local, stamp_intersection=aligned, rate_hz=rates[0], delay_us=None,
                scope='Observed fields and separate within-clock differences only. No calibrated timing or identity.')
