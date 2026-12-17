"""Supplemental CDC1 edge-bin audit. Offline, no plaintext or tag outputs.

Do not relabel digital bins as RF frequencies. Apply the original acquisition
to the two outer bins, test both timing endpoints and retain conflicting fits.
The receiver's classification and the local TX queue never select a fit.
"""
import argparse
from bisect import bisect_left
from collections import Counter
import hashlib
import json
from pathlib import Path

import coupler_ft1_cdc as c
import coupler_ft1_gaps as gaps
import coupler_ft1_interval as interval
from coupler_ft1 import require
import ccm_evidence as ccm

ft = c.ft


def populations(primary, extra):
    """An additional view must not erase or shift any primary observation."""
    by_key = {interval.key(v) for v in primary + extra}
    require(len(by_key) == len(primary) + len(extra), 'duplicate observation')
    for rows, bins in ((primary, ft.CENTRES), (extra, ft.EDGE_BINS)):
        require(all(v['channel'] in (1, 2) and v['centre_mhz'] in bins for v in rows),
                'outside declared search')
    packets = [dict(v, span=c.extent(v)) for v in ft.combine(primary + extra)]
    return dict(observations=primary+extra, packets=packets,
                installed_candidates=sum(interval.valid(p) for p in packets))


def timing(series, controls, table):
    """Run both models. A folded result cannot repair a direct-model failure."""
    slots = {k: list(ft.locations(table, k)) for k in table[0]['g_rf']}
    direct = ft.align(series, table)
    folded = ft.align(series, table, folded=True)
    losses = {}
    for mode, alias in (('direct', False), ('folded', True)):
        losses[mode] = (gaps.characterize(series, slots, controls, alias)
                        if next(gaps.solve(series, slots, alias), None) is not None else None)
    return dict(direct=direct, folded=folded, missing_scans=losses,
                withheld=[interval.alternatives(series, i, table) for i in range(len(series))])


def ordered_views(report, primary):
    """Bind all valid views to their original positions and retain the RX1 controls."""
    observations = primary['observations'] + report['edge_observations']
    empty = [v for v in observations if v['channel']==1 and v['status']=='empty_control']
    views = {interval.key(v): v for v in observations if interval.valid(v)}
    require(empty and len(views)==sum(map(interval.valid, observations)), 'missing controls or duplicate views')
    paired = []
    for position in report['positions']:
        keys = list(map(tuple,position['observations']))
        require(1 <= len(keys) <= 2 and all(k in views for k in keys) and len(set(keys))==len(keys),
                'missing or reused view')
        rows = sorted((views.pop(k) for k in keys),key=lambda v:v['start'])
        require(rows[-1]['start']-rows[0]['start']<=1 and
                len({r['channel'] for r in rows})==len(rows) and
                all(ft.profile(r)==(position['bin_mhz'],position['seed'],position['header28'],
                                    position['opaque_sha256']) for r in rows),'crossed codewords')
        paired.append(rows)
    require(paired and not views, 'incomplete ADC views')
    return paired, empty


def joint_timing(report, primary, table):
    """Replay the sealed edge population. No local TX, RX or power selects a path."""
    paired, empty = ordered_views(report, primary)
    models = {p:list(ft.locations(table,p)) for p in table[0]['g_rf']}
    results = {}
    for phase, index in (('earliest',0),('latest',-1)):
        series = [rows[index] for rows in paired]
        results[phase] = {}
        for mode, folded in (('direct',False),('folded',True)):
            base = set(gaps.solve(series,models,folded))
            saved = report[phase]['missing_scans'][mode]
            require(bool(base)==bool(saved),'changed data-only fit')
            if not base:
                continue
            summary,joint = gaps.project_routes(series,models,empty,folded,base)
            require(json.dumps(summary,sort_keys=True)==json.dumps(saved['rx1'],sort_keys=True),
                    'changed joint fit projection')
            results[phase][mode] = joint
    return results


def predicted_at_both(answers, withheld):
    """Agree with one whole-window slot without using the omitted seed or bin."""
    if len(answers) != 1 or len(withheld) != 2:
        return False
    target, = answers
    return all(rows and all(row['predictions'] == [target] for row in rows) for rows in withheld)


def annotate(packet, index, checks, table, local, held):
    """Annotate only slots permitted by the RF-only model, including alternatives."""
    answers, choices, controls = set(), set(), set()
    withheld = []
    for check in checks:
        for mode in ('direct', 'folded'):
            for fit in check[mode]:
                row = fit['assignment'][index]
                answers.add((row['event'], row['role'], row['mhz']))
            loss = check['missing_scans'][mode]
            if loss is not None:
                choices.update(map(tuple, loss['supported'][index]))
                controls.update(map(tuple, loss['rx1']['supported'][index]))
        withheld.append(check['withheld'][index])
    options = answers | choices
    require(controls <= choices, 'control constraints widened the data fit')
    rows = []
    for event, role, mhz in sorted(options):
        label = event, role, mhz
        slot = dict(event=event, role=role, seed=table[event]['seed'], start=packet['start'])
        candidate = ccm.local_candidate(slot, packet, local['packets'])
        # G snapshots are in the calling task. Neither a zero nor a nonzero
        # head word is the descriptor selected by the controller at airtime.
        points = []
        for item in local['g']['points']:
            if not item['valid'] or item['first']['event'] != event:
                continue
            first = item['first']
            points.append(dict(slot=item['slot'], stage=item['stage'], heads=first['heads'],
                               word=first['head_word'], base=first['tx_base' if role == 'G' else 'rx_base'],
                               algorithm=first['child']))
        rows.append(dict(mhz_if_model=mhz, continuous=label in answers, with_holes=label in choices,
                         with_holes_and_rx1_empty=label in controls, g_task=points,
                         t_held=held.get(event, []) if role == 'T' else [],
                         # V1 archive field. Always local RX at T, even for
                         # outbound T. See ccm_evidence --directional-pds.
                         t_descriptor_class=table[event]['descriptor'], comparison=candidate))
    both = all(check['direct'] or check['folded'] for check in checks)
    return dict(options=rows, holdout=withheld, holdout_match=both and predicted_at_both(answers, withheld),
                actual_direction=None, actual_count=None,
                sender_mic=None, receiver_mic=None, unique_tx_rf_rx=False)


def bind(local, rec, ident):
    """Match the pinned member, not just a pair of temporally adjacent records."""
    member = local['member']
    require(local['window'] == c.WINDOW and local['seal'] == c.INPUT_SEAL
            and local['plan'] == c.PLAN_SHA256 and local['uart'] == rec['raw_uart_sha256'],
            'unbound descriptor evidence')
    require(member['pid'] == f"{ident['pid']:06x}" and member['instant'] == ident['anchor']
            and all(member[k] == v for k,v in ident['g'].items())
            and local['owner'] == (ident['t']['parent'], ident['t']['child'],
                                   member['t_acb'], ident['t']['handle']), 'unrelated group or epoch')


def review(trial, air, workers, diagnose_agc, *, rejected=False):
    rec, ident, channels, table, _, primary = interval.verified_inputs(trial, air, diagnose_agc=diagnose_agc)
    extra = ft.dual_scan(channels, ident, workers, edge_review=True)
    combined = populations(primary['observations'], extra)
    items = interval.bound_groups(combined, channels, ident)
    controls = sorted((v for v in combined['observations'] if v['status'] in ('empty_control', 'bad_data')),
                      key=lambda v: (v['start'], v['channel']))
    packets = combined['packets']
    separate = [p for p in packets if interval.valid(p)]
    unmerged = {k: ft.align(separate, table, folded=f)
                for k,f in (('direct', False), ('folded', True))}
    checks = [timing([packets[ix[side]] for ix, _ in items], controls, table) for side in (0, -1)]
    # Both phases include the same views. These hypotheses are not a capture
    # clock calibration or proof that a particular transmitter was selected.
    local = ccm.review()
    bind(local, rec, ident)
    held = ccm.tx_holds(local['coverage'], local['packets']['tx']['rows'])
    rows = []
    for n,(indexes, views) in enumerate(items):
        p = packets[indexes[0]]
        rows.append(dict(indexes=indexes, observations=[interval.key(v) for v in views],
                         rails=[v['rail_words'] for v in views], bin_mhz=p['centre_mhz'],
                         seed=p['seed'], header28=p['header28'], opaque_sha256=p['opaque_sha256'],
                         adc_ranges=[ccm.a3_ranges(packets[i]) for i in indexes],
                         **annotate(p, n, checks, table, local, held)))
    report = dict(trial=c.WINDOW, seal=c.INPUT_SEAL, air_sha256=interval.AIR_SHA256,
                iq_sha256=rec['sha256'], sample_loss=rec['sample_loss'], parent_member=local['member'],
                t_owner=local['owner'], suite=local['selectors'], edge_observations=extra,
                edge_counts=Counter(v['status'] for v in extra), primary_views=primary['data_views'],
                primary_packets=primary['data_packets'], combined_exact=len(separate),
                unmerged_fits=unmerged, earliest=checks[0], latest=checks[1], positions=rows,
                unique_pairs=0, independent_mic_checks=0, status_8010_is_mic=None,
                scope='Supplemental ADC bins at +/-7 MHz. No calibrated frequency, timing or MIC verdict.')
    return rejected_data(report, primary, table, channels, ident) if rejected else report


def reference_word(row, segment, identity, spec):
    """Same timing/CFO, separate float64 discriminator, whitening and polynomial division."""
    import numpy as np
    from scipy.signal import firwin

    n = row['inspected_scans']
    require(len(segment) == n+128 and n >= 736 and n%8 == 0, 'truncated reference window')
    x = segment[:,0] + 1j*segment[:,1]
    x *= np.exp(-2j*np.pi*(row['centre_mhz']-2441)*np.arange(len(x))/16)
    z = np.convolve(x, firwin(49,1.1,fs=16), mode='same')
    f = np.angle(z[65:65+n]*z[64:64+n].conj())*(8/np.pi)
    word = (f.reshape(-1,8).mean(axis=1) > row['cfo_khz']/1000).astype('B').tolist()
    sync = identity['sync']
    parity, whiten = spec['parity'], spec['whiten']
    require(word[20:52] == spec['bits'](sync,32), 'reference sync')
    headers = []
    for seed in range(64,128):
        ctrl = whiten(word[52:92],seed)
        if parity(ctrl[:28],12,0x80f,sync & 4095) == ctrl[28:]:
            headers.append((seed, sum(j<<i for i,j in enumerate(ctrl[:28]))))
    expected = [] if row['status']=='bad_control' else [(row['seed'],row['header28'])]
    require(headers == expected, 'reference control')
    if not row.get('length'):
        return None
    data = whiten(word[52:],headers[0][0])[40:]
    require(len(data)==row['length']*8+24, 'reference A3')
    checks = {k:parity(data[:-24],24,0x65b,s)==data[-24:] for k,s in identity['crc_inputs'].items()}
    opaque = np.packbits(data[:-24],bitorder='little').tobytes()
    require(checks == row['crc24'] and hashlib.sha256(opaque).hexdigest() == row['opaque_sha256'],
            'reference data disagreement')
    return opaque if checks['installed'] else None


def cross_check(trial, air, report, reference):
    """Use the fixed standard reference on this replay. Only comparisons leave the process."""
    import numpy as np
    import runpy

    digest = '4c84ec10f8a2d32e535dc1bc095aa6a9ccd13ff77ca1c02b586ae48ce57dce1f'
    require(reference.is_file() and ft.sha(reference) == digest, 'unknown standard reference')
    spec = runpy.run_path(str(reference))
    require(ft.sha(air) == interval.AIR_SHA256 and report['seal'] == c.INPUT_SEAL, 'wrong input pair')
    saved = json.loads(air.read_bytes())
    iq = c.seal(trial)('passive-transition/transition.iq16')
    require(ft.sha(iq)==report['iq_sha256']==saved['instrument']['sha256'], 'different IQ')
    samples = np.memmap(iq, '<i2', mode='r').reshape(-1,2,2)
    words, results = {}, []
    for v in saved['observations'] + report['edge_observations']:
        start, ch, n = v['start'], v['channel'], v['inspected_scans']
        require(ch in (1,2) and start >= 64 and start+n+64 <= len(samples), 'ADC extent')
        hard = reference_word(v, samples[start-64:start+n+64,ch-1], saved['identity'], spec)
        if hard is not None:
            words[interval.key(v)] = hard
        results.append(dict(scan=start, channel=ch, status=v['status'],
                            header_ok='seed' in v, data_crc=v.get('crc24')))
    dual = []
    for pos in report['positions']:
        sources = [words.pop(tuple(key)) for key in pos['observations']]
        require(1 <= len(sources) <= 2 and all(len(w)==324 and
                hashlib.sha256(w).hexdigest()==pos['opaque_sha256'] for w in sources), 'reference coverage')
        if len(sources)==2:
            a,b = sources
            dual.append(dict(scans=pos['observations'], protected_region_equal=a[:-4]==b[:-4],
                             last_four_equal=a[-4:]==b[-4:]))
    require(not words, 'omitted reference view')
    raw = json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+'\n'
    return dict(spec_sha256=digest, audit_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                rows=results, counts=Counter(v['status'] for v in results), dual=dual, mic_checked=False)


def exact_adc(samples, start, centre, identity):
    """One fixed FT1 hypothesis. No peak search, neighbour CFO or payload input."""
    import numpy as np
    count = ft.SPS * (ft.PREFIX + ft.CONTROL + 324*8 + ft.CRC_WIDTH)
    require(centre in ft.CENTRES + ft.EDGE_BINS and samples.ndim == 2 and
            samples.shape[1] == 2 and start >= 64 and start+count+64 <= len(samples),
            'wrong paired ADC region')
    iq = np.ascontiguousarray(samples[start-64:start+count+64], dtype='f').view('c8').ravel()
    lo = np.exp(-2j*np.pi*(centre-2441)*np.arange(16)/16).astype('c8')
    y = np.convolve(iq*np.resize(lo, len(iq)), ft.KERNEL, 'same')
    phase = np.angle(y[65:65+count]*y[64:64+count].conj())*(8/np.pi)
    # The prefix slice allows exactly one start. Keep the same correlation,
    # gain, CFO and preamble/sync error gates even on the weaker receiver.
    peaks, _ = ft.acquire(phase[:ft.SPS*ft.PREFIX], ft.prefix(identity['sync']))
    body = 64 + ft.SPS * (ft.PREFIX + ft.CONTROL)
    signal = y[body:body+320*8*ft.SPS]
    if not peaks:
        return dict(status='no_sync'), None, signal
    (_, offset, cfo, _, _), = peaks
    require(offset == 0, 'unexpected ADC phase shift')
    bits = (phase.reshape(-1,ft.SPS).mean(axis=1)[ft.PREFIX:] > cfo).astype(np.uint8)
    dec = ft.decode(bits, identity['sync'], identity['crc_inputs'])
    word = None
    if interval.valid(dec) and dec['length'] == 324:
        data = (bits ^ ft.stream(dec['seed'])[:len(bits)])[ft.CONTROL:-ft.CRC_WIDTH]
        word = np.packbits(data, bitorder='little').tobytes()
        require(len(word)==324 and hashlib.sha256(word).hexdigest()==dec['opaque_sha256'],
                'paired ADC word disagreement')
    return dec, word, signal


def block_similarity(left, right):
    """Diagnostic only. Same scanning clock, no lag/phase search or role vote."""
    import numpy as np
    def blocks(signal):
        a = np.asarray(signal, dtype=np.complex128)
        require(a.shape==(320*8*ft.SPS,) and np.isfinite(a).all(), 'invalid paired samples')
        a = a.reshape(8,-1)[:,32:-32]
        a = a-a.mean(axis=1, keepdims=True)
        energy = np.linalg.norm(a,axis=1,keepdims=True)
        return None if np.any(energy == 0) else a/energy
    x, y = blocks(left), blocks(right)
    if x is None or y is None:
        return None
    power = np.abs(x@y.conj().T)**2
    same, other = np.diag(power), power[~np.eye(8,dtype=bool)]
    return dict(aligned=[round(float(v), 8) for v in same], shifted_pairs=len(other),
                largest_shifted=round(float(other.max()),8),
                all_aligned_above_shifted=bool(same.min()>other.max()))


def unused_slots(scan, starts, path, model):
    """Insert one scan into an existing feasible path using time alone."""
    require(len(starts) == len(path) and all(x < y for x, y in zip(starts, starts[1:])),
            'invalid path order')
    i = bisect_left(starts, scan)
    require(0 < i < len(starts) and scan != starts[i], 'no exclusive internal scan')
    for slot in model:
        when = slot['nominal_us'] * gaps.SCANS_US
        if not path[i-1][0] < when < path[i][0]:
            continue
        # gaps.solve has checked all old pairs. Test every new pair,
        # including those with empty controls, without fitting an offset.
        if all(abs(scan - observed) <= abs(when - reference[0]) + gaps.GATE
               for observed, reference in zip(starts, path, strict=True)):
            yield dict(slot)


def omitted_predictions(report, primary, table, scan):
    """Preserve every complete trajectory, including routes with no free slot."""
    paired, empty = ordered_views(report, primary)
    models = {p: list(ft.locations(table, p)) for p in table[0]['g_rf']}
    predictions = {}
    for phase, idx in (('earliest', 0), ('latest', -1)):
        fit = sorted([v[idx] for v in paired] + empty, key=lambda x: x['start'])
        starts = [s['start'] for s in fit]
        rows = []
        for policy, path in gaps.solve(fit, models, True):
            candidates = list(unused_slots(scan, starts, path, models[policy]))
            rows.append(dict(policy=policy, route=[s[1:3] for s in path], candidates=candidates))
        require(rows, 'no complete control and data trajectory')
        predictions[phase] = rows
    return predictions


def rejected_data(report, primary, table, channels, ident):
    """Test rejected views only after slot prediction. They never enter a fit."""
    rejected = [v for v in primary['observations'] + report['edge_observations']
                if v['status'] == 'bad_data']
    rows = []
    require(rejected, 'no rejected data views to audit')
    for v in sorted(rejected, key=lambda r: r['start']):
        require(v['channel'] == 1 and v['length'] == 324 and v['tx'] == v['empty'] == 0,
                'outside CDC1 rejected view scope')
        scan, centre = v['start'], v['centre_mhz']
        predictions = omitted_predictions(report, primary, table, scan)
        (rx1, _, left), (rx2, _, right) = [exact_adc(channels[ch], scan, centre, ident) for ch in (1, 2)]
        require(all(rx1.get(k) == v[k] for k in ('status', 'header28', 'seed', 'length', 'crc24')),
                'rejected ADC view not reproduced')
        for paths in predictions.values():
            for path in paths:
                for slot in path['candidates']:
                    slot['seed_matches'] = slot['seed'] == rx1['seed']
                    slot['folded_bin_matches'] = (centre - slot['mhz']) % gaps.SCANS_US == 0
        rows.append(dict(scan=scan, bin_mhz=centre, seed=rx1['seed'], rail_words=v['rail_words'],
                         rx1=rx1['status'], rx2=rx2['status'], similarity=block_similarity(left, right),
                         predictions=predictions, actual_direction=None))
    return dict(iq_sha256=report['iq_sha256'], air_sha256=report['air_sha256'], rows=rows,
                unique_tx_rf_rx=0, independent_mic_checks=0, sender_mic=None,
                receiver_mic=None, status_8010_is_mic=None,
                scope='Excluded data CRC failures. Timing predictions never validate a packet or direction.')


def paired_position(samples, position, identity):
    """One row per saved timing option. Only booleans leave the word comparison."""
    require(samples.ndim==3 and samples.shape[1:]==(2,2), 'dual interleaved ADC required')
    views = position['observations']
    centre = position['bin_mhz']
    starts = sorted({scan for _,scan,_ in views})
    require(1<=len(views)<=2 and len({ch for ch,_,_ in views})==len(views)
            and all(ch in (1,2) and mhz==centre for ch,_,mhz in views)
            and starts[-1]-starts[0]<=1, 'invalid ADC view identity')
    checks = []
    for start in starts:
        pair = [exact_adc(samples[:,ch], start, centre, identity) for ch in (0,1)]
        received = []
        for ch,(rec,word,_) in enumerate(pair,1):
            original = any(k==ch and s==start for k,s,_ in views)
            if original:
                require(word is not None and all(rec[k]==position[k] for k in
                        ('seed','header28','opaque_sha256')), 'original ADC view not reproduced')
            received.append(dict(channel=ch, original=original, status=rec['status'],
                                 installed_324=word is not None))
        (a,x,u),(b,y,v) = pair
        both = x is not None and y is not None
        checks.append(dict(scan=start, receivers=received,
                           same_control=(a['seed'],a['header28'])==(b['seed'],b['header28']) if both else None,
                           same_first_320=x[:-4]==y[:-4] if both else None,
                           same_final_four=x[-4:]==y[-4:] if both else None,
                           similarity=block_similarity(u,v)))
    return dict(centre_mhz=centre, hypotheses=checks)


def cross_channel(trial, air, report):
    """Supplementary fixed-start checks on the same dual capture, never new packets."""
    import numpy as np
    require(ft.sha(air)==interval.AIR_SHA256 and report['air_sha256']==interval.AIR_SHA256
            and report['seal']==c.INPUT_SEAL and report['trial']==c.WINDOW, 'wrong input pair')
    saved = json.loads(air.read_bytes())
    iq = c.seal(trial)('passive-transition/transition.iq16')
    require(ft.sha(iq)==report['iq_sha256']==saved['instrument']['sha256'] and
            iq.stat().st_size==8*ft.SCANS, 'unbound dual ADC')
    samples = np.memmap(iq, '<i2', mode='r').reshape(-1,2,2)
    rows = [dict(position=i, **paired_position(samples,p,saved['identity']))
            for i,p in enumerate(report['positions'])]
    checks = [c for row in rows for c in row['hypotheses']]
    other = [r for h in checks for r in h['receivers'] if not r['original']]
    def matched(h):
        return all(h[k] for k in ('same_control','same_first_320','same_final_four'))
    return dict(iq_sha256=report['iq_sha256'], air_sha256=report['air_sha256'],
                edge_sha256=hashlib.sha256((json.dumps(report,sort_keys=True,indent=2,
                        allow_nan=False)+'\n').encode()).hexdigest(),
                original_views=sum(r['original'] for h in checks for r in h['receivers']),
                opposite_checks=len(other), opposite_status=Counter(r['status'] for r in other),
                compared_starts=len(checks), paired_starts=sum(map(matched,checks)),
                paired_positions=sum(any(map(matched,row['hypotheses'])) for row in rows),
                rows=rows, unique_tx_rf_rx=0, independent_mic_checks=0,
                sender_mic=None, receiver_mic=None, status_8010_is_mic=None,
                scope='Same ADC starts only. Similarity cannot select direction, identity, loss, MIC or delivery.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('air', type=Path)
    parser.add_argument('--workers', type=int, default=1, choices=range(1, 7))
    parser.add_argument('--diagnose-agc', action='store_true', help='recheck original AGC restoration separately')
    diagnostic = parser.add_mutually_exclusive_group()
    diagnostic.add_argument('--cross-reference', type=Path, help='use the pinned FT1 reference on fixed ADC regions')
    diagnostic.add_argument('--cross-channel', action='store_true', help='compare both receivers at each exact start')
    diagnostic.add_argument('--rejected-data', action='store_true', help='predict unused slots for failed data CRC views')
    args = parser.parse_args()
    trial = args.trial.absolute()
    report = review(trial, args.air, args.workers, args.diagnose_agc, rejected=args.rejected_data)
    if args.cross_reference:
        report = cross_check(trial, args.air, report, args.cross_reference)
    elif args.cross_channel:
        report = cross_channel(trial, args.air, report)
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
