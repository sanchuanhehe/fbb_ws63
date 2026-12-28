#!/usr/bin/env python3
"""Sealed CDC1 supplement only. Compare two ADC views at both *original* starts.

Keep every primary observation. A common hard codeword, even with both CRCs,
is not a proof of a single radiating transmitter, a TX descriptor or a PCM frame.
No hardware access. No session parameters, codewords or payloads are exported.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

import coupler_ft1_cdc as c
from coupler_ft1 import require
import coupler_ft1_identity as audit


ft = c.ft
AIR_SHA256 = '99348f545acade0aef1a562465bcc679f05dea493a9a4055cf11264b98683d0f'


def key(v):
    return v['channel'], v['start'], v['centre_mhz']


def valid(p):
    return (p['status'] == 'crc24' and p['crc24']['installed'] and p['length'] > 0
            and not p['reserved'] and not p['empty'])


def discriminator(part, mhz):
    z = np.ascontiguousarray(part, dtype='f').view('c8').ravel()
    mix = np.exp(-2j*np.pi*(mhz-2441)*np.arange(16)/16).astype('c8')
    y = np.convolve(z*np.resize(mix,len(z)), ft.KERNEL, 'same')
    return np.angle(y[1:]*y[:-1].conj())*(8/np.pi)


def fixed_word(channel, row, first, identity):
    """Independent fixed-phase check. No peak search, CRC-guided tuning or interpolation."""
    scans = row['frame_scans']
    require(first >= 64 and first+scans+64 <= len(channel)
            and row['inspected_scans'] == scans and abs(row['cfo_khz']) < 250,
            'incomplete ADC support or unbound carrier correction')
    f = discriminator(channel[first-64:first+scans+64], row['centre_mhz'])
    # Mean of each original eight-sample symbol. Keep the view's measured CFO.
    hard = (f[64:64+scans].reshape(-1,ft.SPS).mean(axis=1) > row['cfo_khz']/1000)
    sync = identity['sync']
    require(np.array_equal(hard[:ft.PREFIX], ft.prefix(sync)>0),
            'imperfect preamble or synchronization word')
    decoded = ft.decode(hard[ft.PREFIX:].astype(np.uint8), sync, identity['crc_inputs'])
    require(decoded['status'] == 'crc24' and decoded['crc24']['installed']
            and all(row.get(k) == v for k,v in decoded.items()), 'ADC word does not reproduce recorded A3 and CRC')
    return hard


def bound_groups(primary, channels, identity, *, pair_count=1):
    """Require the declared isolated intervals and verify both ADC views at both starts."""
    # An explicit number is required before reading the views. Six independent
    # two-phase intervals bound the exhaustive endpoint search to 64 series.
    require(type(pair_count) is int and 1 <= pair_count <= 6, 'unsupported interval count')
    rows = primary['observations']
    views = {key(v):v for v in rows}
    require(len(views) == len(rows), 'duplicate view')
    items = []
    for n,p in enumerate(primary['packets']):
        if not valid(p):
            continue
        source = [views[ch,p['start'],p['centre_mhz']] for ch in p['views']]
        require(all(valid(v) and ft.profile(v) == ft.profile(p) and p['crc24'] == v['crc24']
                    for v in source), 'inconsistent primary records')
        items.append(([n],source))
    require(len(items) == primary['installed_candidates'], 'candidate count mismatch')
    pairs = []
    for i, (_,left) in enumerate(items):
        a = left[0]
        for j, (_,right) in enumerate(items[i+1:], i+1):
            b = right[0]
            if b['start'] - a['start'] != 1 or a['centre_mhz'] != b['centre_mhz']:
                continue
            require(len(left) == len(right) == 1 and {a['channel'],b['channel']} == {1,2}
                    and ft.profile(a) == ft.profile(b) and a['crc24'] == b['crc24']
                    and a['frame_scans'] == b['frame_scans'], 'adjacency alone cannot bind a codeword')
            peers = [v for v in rows if v['centre_mhz'] == a['centre_mhz'] and
                     a['start']-1 <= v['start'] <= b['start']+1]
            require(len(peers) == 2, 'ambiguous or conflicting ADC views')
            pairs.append((i,j))
    require(len(pairs) == pair_count, 'need exactly one isolated one-scan pair' if pair_count == 1
            else 'need exactly two isolated one-scan pairs' if pair_count == 2
            else f'need exactly {pair_count} isolated one-scan pairs')
    end = len(items)
    for lo, hi in reversed(pairs):
        require(hi == lo+1 and hi < end, 'interleaved candidate')
        a, b = items[lo], items[hi]
        items[lo:hi+1] = [(a[0]+b[0], a[1]+b[1])]
        end = lo
    require(sum(len(v) for _,v in items) == sum(valid(v) for v in rows), 'missing source view')
    for _,source in items:
        reference = None
        for start in sorted({v['start'] for v in source}):
            for v in source:
                word = fixed_word(channels[v['channel']], v, start, identity)
                require(reference is None or np.array_equal(reference, word),
                        'inconsistent full codewords at interval endpoints')
                reference = word
    return items


def alternatives(valid_packets, index, table):
    """Explain a failed holdout, predicting without using the omitted seed or bin."""
    p = valid_packets[index]
    others = valid_packets[:index]+valid_packets[index+1:]
    alt = []
    for folded in (False,True):
        for fit in ft.align(others,table,folded=folded):
            ref = fit['assignment'][0]
            used = {s['nominal_us'] for s in fit['assignment']}
            target = ref['nominal_us'] + (p['start']-ref['scan'])/16
            guesses = [audit.slot(s) for s in ft.locations(table,fit['policy'])
                       if s['nominal_us'] not in used and abs(s['nominal_us']-target)<=125]
            alt.append(dict(folded=folded,policy=fit['policy'],predictions=guesses))
    return alt


def endpoint(primary, items, side, table, startup, identity, record):
    """Use one timing representative per whole group without moving any ADC scan."""
    views = next(v for _,v in items if v[0]['start'] != v[-1]['start'])
    representative = views[side]
    # Both observations have independently reproduced the entire word here.
    # Keep one timing anchor for this interval. All other rows keep their scans.
    indices = [i for i,v in enumerate(primary['observations']) if key(v) in {key(x) for x in views}]
    require(len(indices) == 2, 'missing or repeated endpoint')
    rows = [v for i,v in enumerate(primary['observations']) if i not in indices or key(v) == key(representative)]
    require(len(rows)+1 == len(primary['observations']), 'endpoint projection count')
    projected = c.summarize(rows,table,startup)
    require(projected['installed_candidates'] == len(items) and
            projected['data_packets']+1 == primary['data_packets'], 'endpoint projection mismatch')
    matrix = audit.packet_matrix(projected,table,identity,record)
    timing = dict(scan=representative['start'],
                  direct=[f['policy'] for f in projected['direct_fits']],
                  folded=[f['policy'] for f in projected['modulo16_fits']],
                  held_out_matches=matrix['held_out_matches'],control_only=matrix['control_only'])
    points = []
    packets = [p for p in projected['packets'] if valid(p)]
    for i,(row,(_,source)) in enumerate(zip(matrix['packets'],items,strict=True)):
        expect = source[side]['start'] if len(source)>1 else source[0]['start']
        require(row['scan'] == expect, 'reordered observation')
        delta = None if i == 0 else expect - points[-1]['scan']
        point = dict(scan=expect, previous_delta_scans=delta, previous_delta_us=None if i==0 else delta/16,
                     held_out_match=row['held_out_match'], event=None,role=None,mhz=None,
                     seed=row['a3']['seed'],residual_us=None,t_model_mhz=None,
                     t_receive_class_same_event=None,t_programmed_tickets_same_event=[])
        if row['conditional']:
            fit = row['conditional']
            point.update(event=fit['event'],role=fit['model_role'],mhz=fit['scheduled_mhz'],
                         residual_us=fit['residual_us'], t_model_mhz=fit['t_model_mhz'],
                         t_receive_class_same_event=fit['t_receive_class_same_event'],
                         t_programmed_tickets_same_event=fit['t_programmed_tickets_same_event'])
            if row['held_out_match'] is False:
                point['holdout_alternatives'] = alternatives(packets,i,table)
        points.append(point)
    return timing, points, matrix['packets']


def compare(primary, table, startup, identity, record, channels):
    items = bound_groups(primary,channels,identity)
    early, a, support = endpoint(primary,items,0,table,startup,identity,record)
    late, b, check = endpoint(primary,items,1,table,startup,identity,record)
    groups = []
    ordinal = {key(v):n for n,v in enumerate(primary['observations'])}
    fields = ('ordered_direct','ordered_folded','direct_alone','folded_alone','a3','crc24','bin_mhz','filter_edge')
    for i,(numbers,source) in enumerate(items):
        require(all(support[i][k] == check[i][k] for k in fields), 'endpoint order or fields changed')
        views = [dict(observation=ordinal[key(v)],channel=v['channel'],start=v['start'],
                      end=v['start']+v['frame_scans'],rail_words=v['rail_words']) for v in source]
        groups.append(dict(source_packets=numbers, views=views, scan_lo=views[0]['start'],
                           scan_hi=views[-1]['start'], earliest=a[i],latest=b[i],
                           span_us=(views[-1]['start']-views[0]['start'])/16,
                           common_scans=views[0]['end']-views[-1]['start'],
                           symbols=source[0]['frame_scans']//ft.SPS,
                           full_word_checks=len(source)*len({v['start'] for v in views}),
                           full_words_equal=True if len(source)>1 else None,
                           observation_only=True, actual_sender=None,hardware_join=False,
                           **{k:support[i][k] for k in fields}))
    agree = all(x['event'] is not None and audit.slot(x)==audit.slot(y) for x,y in zip(a,b,strict=True))
    return dict(version=1, agreement=agree, adc_hz=ft.RATE, gate_us=125, sample_loss=record['sample_loss'],
                original=dict(views=len(primary['observations']),data_views=primary['data_views'],
                              statuses=dict(Counter(v['status'] for v in primary['observations'])),
                              packets=primary['data_packets'],direct=len(primary['direct_fits']),
                              folded=len(primary['modulo16_fits']),exact_dual=primary['dual_same_scan']),
                original_scans=[dict(channel=v['channel'],scan=v['start'],bin_mhz=v['centre_mhz'],status=v['status'])
                                for v in primary['observations']],
                earliest=early, latest=late, groups=groups,
                unique_hardware_joins=0,unique_pcm_joins=0, mic_verified=False, performance_eligible=False,
                scope='Conditional schedule only. Agreement requires the same assignment at both observed '
                      'extremes. No lossless ADC, physical direction, on-air group or single emission assumed.')


def verified_inputs(trial, air, *, diagnose_agc=False):
    """Bind the original six bins before any optional secondary analysis."""
    blob = air.read_bytes()
    require(hashlib.sha256(blob).hexdigest() == AIR_SHA256, 'wrong primary report')
    saved = json.loads(blob)
    record,ident,channels,mapped,startup = c.evidence(trial,diagnose_agc=diagnose_agc)
    require(saved['trial']==c.WINDOW and saved['seal']==c.INPUT_SEAL and saved['plan_sha256']==c.PLAN_SHA256
            and saved['instrument']==record and saved['identity']==ident, 'unbound instrument or member')
    table = ft.predict(mapped)
    primary = c.summarize(saved['observations'],table,startup)
    require(all(saved[k] == v for k,v in primary.items()), 'primary replay changed')
    return record, ident, channels, table, startup, primary


def replay(trial, air, *, diagnose_agc=False):
    """Return the verified decoder inputs alongside the interval replay."""
    record, ident, channels, table, startup, primary = verified_inputs(
        trial, air, diagnose_agc=diagnose_agc)
    result = compare(primary,table,startup,ident,record,channels)
    report = dict(trial=c.WINDOW,seal=c.INPUT_SEAL,air_sha256=AIR_SHA256,plan_sha256=c.PLAN_SHA256,
                  iq_sha256=record['sha256'],agc=record.get('agc_review'),sync=ident['sync'], **result)
    return report, primary, table


def review(trial, air, *, diagnose_agc=False):
    return replay(trial, air, diagnose_agc=diagnose_agc)[0]


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial',type=Path)
    parser.add_argument('air',type=Path)
    parser.add_argument('--diagnose-agc',action='store_true',help='use original CDC1 readback diagnosis')
    args = parser.parse_args()
    print(json.dumps(review(args.trial.absolute(),args.air,diagnose_agc=args.diagnose_agc),
                     indent=2,allow_nan=False))
