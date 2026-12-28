#!/usr/bin/env python3
"""Offline RX_LABEL. Bind local records before testing public FT1 interpretations.

Only the archived, protected 309 follower experiment is in scope. No calls to
devices, receipt requests, packet selection, payload or MIC outputs.
"""
import argparse
from collections import Counter
from itertools import product
import json
import struct

import coupler_ft1_receipt as receipt
from coupler_ft1 import require
import tx_handoff
import tx_retire_track as retire

ft, media, interval = receipt.ft, receipt.media, receipt.it
stage, fields = media.stage, media.fields
PLAN = '50894e2578d2462258303362d403d864f0df989121b4fec7e805f48e8945a5ae'
SEAL = '288dd184f701f55f8b258196d9e3b9f7a610534cd872253140e78b431734c2d4'
NAME = 'hi3372-rx-label-20261228'


class LabelArchive(media.Archive):
    """Keep the new window out of the older active receipt selector."""
    def __init__(self):
        self.root = stage.RX_LABEL
        self.plan_sha, self.seal = PLAN, SEAL
        self.guard = self.ac2 = True
        require(self.root == stage.TRIAL.parent/NAME and self.root.resolve() == self.root and
                stage.profile(self.root) is stage.stock.RX_LABELLED, 'different RX_LABEL window')
        manifest = receipt.regular(self.root/'SHA256SUMS')
        require(ft.sha(manifest) == SEAL, 'unsealed RX_LABEL')
        self.checked, self.index = set(), {}
        for line in manifest.read_text().splitlines():
            digest, name = line.split('  ', 1)
            require(name.startswith('./') and name[2:] not in self.index and media.cdc.HASH.fullmatch(digest),
                    'invalid entry')
            self.index[name[2:]] = digest
        require(len(self.index) == 193 and self.index.get('plan.json') == PLAN, 'different RX_LABEL plan')
        # The operator decode reopens raw records. Verify its entire sealed tree first.
        for name in self.index:
            require(self.file(name).stat().st_nlink == 1, 'shared trial input')

    def file(self, name, expected=None):
        require(name in self.index, 'unsealed input')
        receipt.regular(self.root/name)
        return super().file(name, expected)


def check_plan(plan):
    fields(plan, ws63_deployment=NAME, rf_gate='Single passive dual observation. No comparison command or inferred MIC.')
    require('rf_selection_sha256' not in plan, 'selection window')
    for k, n in (('media_stages_version', 5), ('vendor_rx_label_version', 1),
                 ('vendor_receipt_version', 1), ('vendor_receipt_long_version', 1)):
        require(type(plan.get(k)) is int and plan[k] == n, 'different observation profile')


def local_edges(raw, pair):
    """Independent prefix observation. Never replace the strict full-session verdict."""
    h, d, c = (pair[k] for k in ('tx_handoff', 'tx_dispatch', 'media_completions'))
    require(len(raw) == 76 and struct.unpack_from('<3I', raw) == (0x314f3441, 1, 76), 'A4O1 layout')
    row = dict(zip(tx_handoff.IDENTITY, struct.unpack_from('<6I', raw, 12), strict=True))
    for other in (h, d, dict(c, member=c['member_handle'])):
        fields(other, **row)
    require(row['generation'] and d['comparable'] and h['checks']['all_returned_ok'] and
            not d['hci_without_return'] and all(c['checks'][k] for k in ('first_event','counts','same_member')),
            'A4 prefix owner or missing HCI returns')
    calls = [struct.unpack_from('<3H', raw, offset) for offset in (36, 42)]
    event, entered, returned, spare = struct.unpack_from('<4H', raw, 48)
    psn, flags, state, pending, credit = struct.unpack_from('<5I', raw, 56)
    require((event, entered, returned, spare) == (3, 1, 1, 0) and
            [r[1:] for r in calls] == [(1, 2), (4, 5)] and calls[0][0] != calls[1][0] and
            all(i in h['returned_ok'] and i in d['hci'] and i in d['returned'] for i, _, _ in calls)
            and (psn, flags, state, pending, credit) == (calls[0][0], 7, 6, 0, 16) and
            pair['first_tx_icb']['psn'] == psn, 'different A4 prefix')
    fields(c['first'], flags=7, before_pending=1, before_credit=15, after_pending=0, after_credit=16, applied=1)
    return dict(calls=calls, member_event_order=event, completion_psn=None, first_member_change=c['first'],
                full_checks=c['checks'], strict_first_order=pair['order_observed'],
                strict_error=pair.get('order_error'), actual_first_tx=None)


def classify(desc):
    return retire.old.rx_class(desc) or 'unclassified'


def match_retirements(rows, pd, ledger, table):
    """Allow documented empty programming slots, never fill gaps by ticket number."""
    require([s['event'] for s in table] == list(range(len(table))) and
            len(rows) == ledger['submitted'] == ledger['returned'] == ledger['collected'] ==
            ledger['programmed'] and len(pd) == 4, 'incomplete local coverage')
    require(all(ledger[k] == sum(r['observed'] == k for r in rows) for k in retire.old.BINS) and
            (rows[-1]['r8'], rows[-1]['r10']) == (ledger['last8'], ledger['last10']), 'different retire ledger')
    by_event = {}
    for i, r in enumerate(rows):
        event, end = r['event'], r['retire_event']
        require(r['flags'] == 255 and 0 <= event <= end < len(table) and r['ticket'] == i+1 and
                (i == 0 or rows[i-1]['event'] < event), 'unstable PD, repeated or crossed group')
        if i < len(pd):
            p = pd[i]
            require((p['ticket'], p['programmed'], p['returned'], p['pd'], p['head_match']) ==
                    (i+1, event, end, r['pd'], r['head'] == r['pd']) and p['length'] == 324,
                    'first four TX descriptors disagree')
        by_event[event] = dict(ticket=r['ticket'], programmed=event, returned=end, local_head=r['head']==r['pd'],
                               raw=r['observed'], rx=classify(table[event]['descriptor']),
                               program_index=(r['r8'] & 127) == table[event]['index'],
                               return_index=(r['r8'] & 127) == table[end]['index'])
    return by_event


def local_statistics(records, table):
    dist, controls = Counter(), {}
    for event, q in records.items():
        delta = q['returned']-event
        dist[(q['rx'], q['raw'], delta)] += 1
    for shift in (-1, 0, 1):
        matches = compared = bucket_matches = 0
        previous = False
        for n, q in records.items():
            delayed = None
            if 0 <= n+shift < len(table):
                rx = classify(table[n+shift]['descriptor'])
                if rx != 'unclassified':
                    delayed = rx in ('0x8010','0x8001')
                    compared += 1
                    timing = q['returned']-n == int(delayed)
                    matches += timing
                    if delayed or previous is not None:
                        predicted = 'raw88' if delayed else 'raw80' if previous else 'raw00'
                        bucket_matches += timing and predicted == q['raw']
            # Previous programmed ticket, not a synthetic ticket for a skipped group.
            previous = delayed
        controls[str(shift)] = dict(compared=compared, delay_matches=matches, delay_and_bucket=bucket_matches)
    return dict(count=len(records), skipped_groups=sorted(set(range(min(records),max(records)+1))-records.keys()),
                rx_raw_delta=[dict(rx=k[0], bucket=k[1], return_delta=k[2], count=n) for k,n in sorted(dist.items())],
                program_index_matches=sum(q['program_index'] for q in records.values()),
                return_index_matches=sum(q['return_index'] for q in records.values()),
                conditional_rule_shifts=controls, unconfirmed=len(records))


def endpoints(a):
    p = receipt.plan_gate(a)
    check_plan(p)
    ident, table, _, active = receipt.member(a, p)
    pair = stage.operation(a.root, 'decode')
    fields(pair, trial=NAME, window_verified=True, plan_sha256=PLAN, same_boot_reuse=False)
    obs = a.row(media.T+'result.json')
    uart = a.file(media.T+'23121309.uart.bin').read_bytes()
    raw = media.active_uart(uart, obs, a.row(media.T+'announce-request.json'))
    stage.t.public_kats(raw)
    mapped = media.cdc.rx_edge.replay_window(raw, p)
    labels = pair['rx_labels']
    require(labels['complete'] and labels == mapped['rx_labels'] and ident['t'] == mapped['identity'] and
            ft.predict(mapped) == table, 'different installation, RX track or missing labels')
    first = ft.first_pd(ft.tx_pd_startup(raw), table)
    parent, epoch, _, handle = pair['owner']
    ledger, = pair['ws63']['TX_LEDGER']
    identity = dict(parent=parent, source=ledger['generation'], epoch=epoch, handle=handle)
    rows = retire.decode(raw, identity, ledger['returned'])
    records = match_retirements(rows, first, ledger, table)
    local = dict(owner=identity, binding=pair['binding'], g_active_samples=active,
                 prefix=local_edges(a.file(media.G+'tx-first-order.bin').read_bytes(), pair),
                 tx=local_statistics(records, table), labels=labels,
                 t_class_counts=dict(Counter(classify(e['descriptor']) for e in table)),
                 formal_rx=dict(g=pair['fangge']['valid'], t=pair['ws63']['END'][0]['received']),
                 strict_errors=pair['errors'], normal_release=pair['normal_release'])
    return p, ident, table, records, local


def views_for_model(groups, controls):
    """Enumerate all endpoints, including mixed phases, before using a local PD."""
    choices = [([g[0], g[-1]] if g[0]['start'] != g[-1]['start'] else [g[0]]) for g in groups]
    require(choices and sum(len(c) == 2 for c in choices) <= 6, 'unsupported timing hypotheses')
    for endpoints in product(*choices):
        points = sorted((*endpoints, *controls), key=lambda v: v['start'])
        require(all(a['start'] < b['start'] for a,b in zip(points,points[1:])), 'overlapping observations')
        yield points


def continuous(groups, controls, table, *, folded):
    """Intersect the assignments without voting on failures, payload, power or CFO."""
    reference = None
    fits = Counter()
    for points in views_for_model(groups, controls):
        models = ft.align(points, table, folded=folded)
        fits[len(models)] += 1
        if len(models) != 1:
            continue
        model, = models
        result = (model['policy'], [(media.identity.slot(s), v['length']) for s,v in
                                    zip(model['assignment'], points, strict=True)])
        if reference is None:
            reference = result
        elif result != reference:
            return dict(fits=dict(fits), conflicting=True), None
    unique = set(fits) == {1}
    return dict(fits=dict(fits), conflicting=False, common=unique), reference if unique else None


def coverage(primary, table, records, channels, ident, *, edge=False):
    grouped = interval.bound_groups(primary, channels, ident, pair_count=6)
    groups = [x for _,x in grouped]
    views = primary['observations']
    controls = [v for v in views if v['channel']==1 and v['status']=='empty_control' and not v['reserved']]
    require(controls and all(sum(v['channel']==1 for v in g)==1 for g in groups), 'unpaired population')
    ref_data = [next(v for v in g if v['channel']==1) for g in groups]
    series = sorted(ref_data + controls, key=lambda v:v['start'])
    out = dict(positions=len(groups), dual_views=sum(len(g)==2 for g in groups), controls=len(controls),
               conditions='125 us discrimination, relative ADC spacing, no proof of continuous capture',
               models={}, slots=[])
    slots = {k:list(ft.locations(table,k)) for k in table[0]['g_rf']}
    common, gap_options = [], [set() for _ in series]
    for label, folded in [('direct',False), ('modulo16',True)]:
        data, d = continuous(groups, [], table, folded=folded)
        both, b = continuous(groups, controls, table, folded=folded)
        paths = list(media.gaps.solve(series, slots, folded))
        for options, possibilities in zip(gap_options,media.gaps.choices_at(paths,len(series)),strict=True):
            options.update(possibilities)
        out['models'][label] = dict(payload=data, with_controls=both, rx1_gap_paths=len(paths))
        if b and d and (b[0], [x for x in b[1] if x[1]]) == d:
            common.append((label,b))
    if not common or any(b!=common[0][1] for _,b in common) or (not edge and len(common)!=2):
        out['unavailable'] = 'no full consistent assignment'
        return out
    out['model_support'] = [label for label,_ in common]
    out['policy'], allocation = common[0][1]
    require(len({s for s,_ in allocation}) == len(series), 'repeated slot')
    # RX1 is the primary antenna record. For each assigned first slot, independently
    # search the follower aperture on RX2. A non-hit is not a non-transmission.
    rx1 = {v['start']:g for g in groups for v in g if v['channel']==1}
    for ((e,role,mhz),size), v, choices in zip(allocation,series,gap_options,strict=True):
        require(size==v['length'] and table[e]['event']==e, 'slot order')
        point = dict(event=e, role=role, mhz=mhz, length=size, bin_mhz=v['centre_mhz'],
                     seed=v['seed'], t_rx=classify(table[e]['descriptor']), t_tx=records.get(e),
                     rx1_gap_choices=sorted(choices), rx1_gap_agrees=choices=={(e,role,mhz)},
                     views=[dict(channel=w['channel'], scan=w['start'], cfo_khz=w['cfo_khz'],
                                 rail_words=w['rail_words'], header28=w['header28'])
                            for w in rx1.get(v['start'],[v])])
        if role=='G' and point['rx1_gap_agrees'] and not edge and mhz==2402+table[e]['t_rf']:
            point['rx2_response'] = media.following_window(channels[2],v['start'],e,mhz,ident['sync'])
        out['slots'].append(point)
    return out


def review(*, phy, edges=False):
    require(not edges or phy, 'edge bins require full replay')
    a = LabelArchive()
    plan, ident, table, records, local = endpoints(a)
    result = dict(trial=NAME, plan=PLAN, seal=SEAL, local=local, continuous_capture_proved=False,
                  hardware_joins=0, pcm_joins=0, mic_verified=None, performance_eligible=False)
    if not phy:
        return result
    adc = a.root/media.ADC
    spec = receipt.Input(a.root, SEAL, PLAN, None, None, adc/'transition.rx1.iq16',
                         adc/'transition.rx2.iq16', adc/'transition.iq16')
    channels = receipt.receiver(a, plan, spec)
    rows = ft.dual_scan(channels, ident, 2)
    result['sync'] = ident['sync']
    result['iq_sha256'] = a.index[media.ADC+'transition.iq16']
    for supplemental in range(1+int(edges)):
        extra = ft.dual_scan(channels,ident,2,edge_review=True) if supplemental else []
        population = media.edges.populations(rows,extra)
        out = coverage(population,table,records,channels,ident,edge=bool(supplemental))
        for ch in channels:
            current = sorted((v for v in rows+extra if v['channel']==ch),key=lambda v:v['start'])
            checked = [v for v in current if interval.valid(v)]
            out['rx'+str(ch)] = dict(status=dict(Counter(v['status'] for v in current)),
                                  b0_match=sum(v['crc24']['b0'] for v in checked),
                                  control_words=dict(Counter(str(v['header28']) for v in checked)),
                                  direct_fits=len(ft.align(checked,table)), clipped=sum(v['rail_words']>0 for v in checked))
        result['including_edges' if supplemental else 'primary'] = out
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--phy', action='store_true', help='Decode the single frozen joint capture offline.')
    parser.add_argument('--edge-bins', action='store_true', help='Also test digital offsets ±7 MHz.')
    opts = parser.parse_args()
    print(json.dumps(review(phy=opts.phy, edges=opts.edge_bins),indent=2,allow_nan=False))
