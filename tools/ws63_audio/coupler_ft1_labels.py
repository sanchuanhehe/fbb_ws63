#!/usr/bin/env python3
"""Offline RX_LABEL and MEMBER_EVENTS. Bind local records before public FT1 interpretations.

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
MEMBER_NAME = 'hi3372-member-events-20261228'
MEMBER_PLAN = '92baad4d023ffed6ba9fb1d9395eb26d45269b0be4f05055458a5339f491e4e4'
MEMBER_SIGNED = '37b3b44bf042a2d1f2be18b699c4a9a87e7664054220054d5a63a8a6c57ed623'
MEMBER_ACPU_CODE = '2b5d1c1176770af3c16460bb882fd336ff6e785d9dc3b1c8fdc3c8ab13fc46ba'
# Freeze independently after retirement. Never accept a path, a CLI hash or an auto-discovered seal.
MEMBER_SEAL = '26f9f12d4f87313e9aa12f122352bc492bc66daca2e156236c950494b8a31848'


class LabelArchive(media.Archive):
    """Keep the new window out of the older active receipt selector."""
    def __init__(self, *, member_events=False):
        self.member_events = member_events
        if member_events:
            require(type(MEMBER_SEAL) is str and media.cdc.HASH.fullmatch(MEMBER_SEAL) and
                    MEMBER_SEAL not in (SEAL,PLAN,MEMBER_PLAN), 'MEMBER_EVENTS not sealed')
            self.root = stage.MEMBER
            self.plan_sha, self.seal = MEMBER_PLAN, MEMBER_SEAL
            require(self.root == stage.TRIAL.parent/MEMBER_NAME and self.root.resolve() == self.root and
                    stage.profile(self.root).version == 6, 'different MEMBER_EVENTS window')
        else:
            self.root = stage.RX_LABEL
            self.plan_sha, self.seal = PLAN, SEAL
            require(self.root == stage.TRIAL.parent/NAME and self.root.resolve() == self.root and
                    stage.profile(self.root) is stage.stock.RX_LABELLED, 'different RX_LABEL window')
        self.guard = self.ac2 = True
        self.verify_seal(206 if member_events else 193)

    def verify_seal(self, expected_count):
        """Verify a caller-pinned seal and every indexed file before the stage decoder runs."""
        manifest = receipt.regular(self.root/'SHA256SUMS')
        require(ft.sha(manifest) == self.seal and manifest.stat().st_nlink == 1, 'unsealed observation')
        self.checked, self.index = set(), {}
        for line in manifest.read_text().splitlines():
            digest, name = line.split('  ', 1)
            require(name.startswith('./') and not {'','.','..'}.intersection(name[2:].split('/'))
                    and name[2:] not in self.index and media.cdc.HASH.fullmatch(digest),
                    'invalid entry')
            self.index[name[2:]] = digest
        require((expected_count is None or len(self.index)==expected_count) and
                self.index.get('plan.json')==self.plan_sha,
                'different observation plan')
        # The operator decode reopens raw records. Verify its entire sealed tree first.
        for name in self.index:
            require(self.file(name).stat().st_nlink == 1, 'shared trial input')

    def file(self, name, expected=None):
        require(name in self.index, 'unsealed input')
        receipt.regular(self.root/name)
        return super().file(name, expected)


def check_plan(plan, *, member_events=False):
    fields(plan, ws63_deployment=NAME, rf_gate='Single passive dual observation. No comparison command or inferred MIC.')
    require('rf_selection_sha256' not in plan, 'selection window')
    for k, n in (('media_stages_version', 6 if member_events else 5), ('vendor_rx_label_version', 1),
                 ('vendor_receipt_version', 1), ('vendor_receipt_long_version', 1)):
        require(type(plan.get(k)) is int and plan[k] == n, 'different observation profile')
    if member_events:
        t = stage.stock.RX_LABELLED
        fields(plan, ws63_trial=MEMBER_NAME, hi3372_trial=MEMBER_NAME, prior_window=NAME, prior_t_window=NAME,
               ws63_reused=True, hi3372_reused=False, hi3372_original_deployment=MEMBER_NAME,
               member_events_version=1, early_owner_version=1, role_order='FangGe G / WS63 23121309 T',
               signed=MEMBER_SIGNED, elf=stage.member.ELF, fangge_after=stage.member.FULL,
               controller=receipt.SIGNATURE, ws63_signed=t.signed, ws63_package=t.package, ws63_elf=t.elf,
               readback_309_expected=t.full, ws63_preimage_sha256=t.full, vendor_ac2_version=1,
               vendor_ccm_selector_version=2, vendor_install=True, vendor_rxpd_window_version=1,
               vendor_slot_trace_version=1, vendor_rx_guard_version=1, vendor_tx_retire_version=1,
               pcm_bytes=320, interval_us=10000, receive_first_us=400000, stock_bandwidth=1,
               rounds=1, retry=0, diagnostic_only=True, performance_eligible=False)
        require(not any(k in plan for k in ('vendor_ac1_version','vendor_parent_iv_version',
                                             'parent_protection_version')), 'mixed configuration')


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


def member_anchors(a, p, pair, raw, obs):
    """The v6 operator already verified deployment, both snapshots and the full OPEN/START."""
    fields(a.row('observe-exits.json'), ws63=0, fangge=0)
    fields(a.row('readback309/result.json'), original_309_deployment=NAME, trial=MEMBER_NAME,
           serial='23121309', plan_sha256=MEMBER_PLAN, sha256_read=p['readback_309_expected'],
           whole_range_matches=True, same_signed_image=True, erased_pad=True,
           cpu_running_before_and_after=True, openocd_exit=0)
    a.file('readback309/application.bin',p['readback_309_expected'])
    fields(obs,image=p['ws63_signed'],package_sha256=p['ws63_package'],readback_sha256=p['readback_309_expected'])
    a.file('flash3372/before.bin',stage.FULL)
    a.file('flash3372/after.bin',p['fangge_after'])
    return peer_anchors(a,p,pair,raw,obs,a.index['readback309/result.json'])


def peer_anchors(a,p,pair,raw,obs,t_receipt):
    """Bind the common G image, both snapshots and a verified T installation."""
    for prefix, phase in ((media.IDLE,'idle'),(media.G,'retired')):
        snapshot = a.row(prefix+'result.json')
        fields(snapshot,trial=a.root.name,plan_sha256=a.plan_sha,stage=phase,confirmed=True,
               snapshot_exit=0,snapshot_verified=True,signed=MEMBER_SIGNED,serial=stage.g.PROBE,
               flash_sha256=p['fangge_after'],hi3372_signed_sha256=MEMBER_SIGNED,hi3372_elf_sha256=p['elf'])
        for core, digest in (('acpu',MEMBER_ACPU_CODE),('bt',receipt.CODE['bt'])):
            fields(snapshot, **{core+'_live_code_info_sha256':digest})
            for kind in ('live','expected'):
                a.file(prefix+core+'-'+kind+'-code-info.bin',digest)
        for key,size in (('member-events',96),('early-owner',1440)):
            record = a.file(prefix+key+'.bin',snapshot[key+'_sha256'])
            require(record.stat().st_size==size and (phase!='idle' or not any(record.read_bytes())),
                    'stale or incomplete member evidence')
    g = a.row(media.G+'result.json')
    marker = a.row(media.T+'announce-request.json')
    fields(g,g_phase='disconnected',t_quiet='connected_then_disconnected',g_parent_down=True,
           same_boot_reuse=False,boot_exit=0,marker=marker,idle_sha256=a.index[media.IDLE+'result.json'],
           t_signed_sha256=p['ws63_signed'],t_flash_sha256=p['readback_309_expected'],
           t_result_sha256=t_receipt,t_window_sha256=a.index[media.T+'result.json'])
    cleared = [s for s in raw.splitlines() if s.startswith(b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=1 ')]
    require(stage.quiet_t(raw)==g['t_quiet'] and len(cleared)==1 and
            cleared[0].endswith(b' cleared=1 scope=private-copy-only irq=0'), 'not retired')
    cuts = stage.t.label_status_boundaries(a.file(media.T+'23121309.uart.bin').read_bytes(),
                                           obs['reset_boundary']['offset'])
    require(cuts=={k:v['uart_offset'] for k,v in a.row(media.T+'label-status-boundaries.json').items()}
            and marker['uart_offset']<cuts['connected']<cuts['configured']<cuts['disconnected'],
            'crossed observation boundaries')
    def fetch(tag):
        return a.file(media.G+tag+'.bin',g[tag+'_sha256']).read_bytes()
    ident, mapped, _ = media.cdc.bind_member(raw,p,fetch)
    t = ident['t']
    owner = (t['parent'],t['child'],int(ft.one(raw,'QUERY_VENDOR_RADIO')['acb']),t['handle'])
    return ident, ft.predict(mapped), receipt.stage_gate(pair,owner)


def public_owner(pair):
    """Only closed G one-event intervals. Their indices never select an ADC model."""
    events, early = pair['member_events'], pair['early_owner']
    summary = dict(errors=pair['peer_errors'],member_fields_match=None,early_bound=None,intervals=[])
    if events:
        summary.update(member_fields_match=events['complete'], issues=events['issues'], unknown=events['unknown'])
    if early:
        summary.update(early_bound=early['bound'],attempted=early['attempted'],invalid=early['invalid'],
                       missing=early['missing'],stable_points=early['stable_points'])
        if early['bound']:
            for point in early['points']:
                if point['delta_issue'] is None:
                    summary['intervals'].append({k:point[k] for k in
                        ('point','event_if_serial','classification','nonempty_head_delta','unresolved_other')})
    return summary


def endpoints(a):
    p = a.row('plan.json') if a.member_events else receipt.plan_gate(a)
    check_plan(p,member_events=a.member_events)
    if not a.member_events:
        ident, table, _, active = receipt.member(a, p)
    pair = stage.operation(a.root, 'decode')
    fields(pair, trial=a.root.name, window_verified=True, plan_sha256=a.plan_sha, same_boot_reuse=False)
    obs = a.row(media.T+'result.json')
    uart = a.file(media.T+'23121309.uart.bin').read_bytes()
    raw = media.active_uart(uart, obs, a.row(media.T+'announce-request.json'))
    stage.t.public_kats(raw)
    if a.member_events:
        ident, table, active = member_anchors(a,p,pair,raw,obs)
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
    if a.member_events:
        local['g_owner'] = public_owner(pair)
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


def member_groups(primary, channels, ident):
    """Count all adjacent positions before fixed-phase checks. Do not select a subset."""
    positions = {(v['start'],v['centre_mhz']) for v in primary['observations'] if interval.valid(v)}
    count = sum((s+1,f) in positions for s,f in positions)
    if not count:
        return media.ac2_groups(primary,channels,ident)
    require(count<=6, 'more than six one-scan ambiguities')
    return [x for _,x in interval.bound_groups(primary,channels,ident,pair_count=count)]


def public_view(v):
    return {k:v[k] for k in ('channel','start','centre_mhz','status','seed','header28','length',
                              'cfo_khz','rail_words','crc24') if k in v}


def recorded_span(groups, controls, table):
    """Secondary v6 sensitivity only. No dropped in-span contradictions or extrapolated events.

    Even with holes, the ADC interval cannot exceed the largest possible first-to-last
    slot interval plus one gate. Use the earliest *folded* candidate for the first
    RX1 control. Derive the bound before testing any later bin, label or data fit.
    """
    gaps, identity = media.gaps, media.identity
    population = sorted([[v] for v in controls]+groups, key=lambda g:g[0]['start'])
    first = population[0][0]
    require(first['status']=='empty_control' and first['channel']==1 and
            all(max(v['start'] for v in a)<min(v['start'] for v in b)
                for a,b in zip(population,population[1:])), 'no leading RX1 control or crossed starts')
    slots = {k:list(ft.locations(table,k)) for k in table[0]['g_rf']}
    earliest = min((s['nominal_us'] for model in slots.values() for s in model
                    if identity.matches(first,s,True)),default=None)
    require(earliest is not None, 'first control unsupported')
    last = ft.nominal_us(table[-1]['event'],'T')
    bound = first['start']+(last-earliest)*gaps.SCANS_US+gaps.GATE
    require(not any(min(v['start'] for v in g)<=bound<max(v['start'] for v in g) for g in population),
            'phase-dependent table boundary')
    inside = [g for g in population if g[0]['start']<=bound]
    report = dict(first_scan=first['start'],earliest_us=earliest,latest_us=last,
                  gate_scans=gaps.GATE,max_scan=bound,range_events=[table[0]['event'],table[-1]['event']],
                  outside=[dict(views=list(map(public_view,g)),excess_scans=g[0]['start']-bound)
                           for g in population[len(inside):]],
                  models={},points=[dict(views=list(map(public_view,g))) for g in inside],
                  scope='Conditional on a shared schedule, leading RX1 control and scan gate. '
                        'No extension of the local event table or repair of the whole-trace result.')
    if not report['outside']:
        return dict(report,unavailable='no out-of-span observations')
    continuous_options = [set() for _ in inside]
    gap_options = [set() for _ in inside]
    supported = True
    for label, folded in [('direct',False),('modulo16',True)]:
        fits, routes = Counter(), Counter()
        policies = set()
        for series in views_for_model(inside,[]):
            data = [v for v in series if v['length']]
            data_fits = ft.align(data,table,folded=folded)
            full = ft.align(series,table,folded=folded)
            paths = list(gaps.solve(series,slots,folded))
            fits[len(full)] += 1
            routes[len(paths)] += 1
            standalone = {(f['policy'],tuple(map(identity.slot,f['assignment']))) for f in data_fits}
            projected = {(f['policy'],tuple(identity.slot(s) for s,v in zip(f['assignment'],series,strict=True)
                                             if v['length'])) for f in full}
            supported &= bool(full and paths and standalone==projected)
            for f in full:
                policies.add(f['policy'])
                for options,s in zip(continuous_options,f['assignment'],strict=True):
                    options.add(identity.slot(s))
            for options, possible in zip(gap_options,gaps.choices_at(paths,len(inside)),strict=True):
                options.update(possible)
        report['models'][label] = dict(continuous=dict(fits),with_holes=dict(routes),policies=sorted(policies))
    if not supported:
        return dict(report,unavailable='in-span conflict or controls changed the data projections')
    for p,cont,loss in zip(report['points'],continuous_options,gap_options,strict=True):
        p.update(continuous=sorted(cont),with_holes=sorted(loss))
        if len(cont)==1 and cont==loss:
            p['common'], = cont
    return report


def span_context(span,table,records,owner,channels,sync,*,edge=False):
    """Join only common RF-model indices after the fits, with no claim of packet identity."""
    slots = {}
    for point in span['points']:
        if 'common' not in point:
            continue
        e,role,mhz = point['common']
        slots[e,role,mhz] = point
        point.update(t_rx=classify(table[e]['descriptor']),t_tx=records.get(e),
                     g_if_serial=[p for p in owner['intervals'] if p['event_if_serial']==e])
        if role=='G' and mhz in ft.CENTRES and mhz==2402+table[e]['t_rf'] and len(point['views'])==1:
            point['rx2_response'] = media.following_window(channels[2],point['views'][0]['start'],e,mhz,sync)
    pairs = []
    for (e,role,mhz),left in slots.items():
        right = slots.get((e,'T',mhz))
        if role!='G' or not right:
            continue
        offsets = sorted({(b['start']-a['start'])/media.gaps.SCANS_US
                          for a,b in product(left['views'],right['views'])})
        if all(abs(d-1625)<=125 for d in offsets):
            pairs.append(dict(event=e,mhz=mhz,g_length=left['views'][0]['length'],
                              t_length=right['views'][0]['length'],offsets_us=offsets,g_rx_enabled=None))
    span['conditional_pairs'] = pairs
    bins = set(ft.CENTRES) | (set(ft.EDGE_BINS) if edge else set())
    span['nominal_t_opportunities'] = []
    for e,record in records.items():
        mhz = 2402+table[e]['t_rf']
        if mhz in bins:
            follower = slots.get((e,'T',mhz))
            span['nominal_t_opportunities'].append(dict(
                event=e,mhz=mhz,local=record,
                common_t_length=follower['views'][0]['length'] if follower else None,
                common_t_views=len(follower['views']) if follower else None))


def coverage(primary, table, records, channels, ident, *, edge=False, member_events=False):
    if member_events:
        groups = member_groups(primary,channels,ident)
    else:
        groups = [x for _,x in interval.bound_groups(primary,channels,ident,pair_count=6)]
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
        if member_events:
            try:
                out['recorded_span'] = recorded_span(groups,controls,table)
            except ValueError as error:
                out['recorded_span'] = dict(unavailable=str(error))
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


def opportunity_counts(out, table, records, owner):
    """Count conditional slots only after all alignment choices, without filling missed groups."""
    bins = set(ft.CENTRES)
    opportunities = [e for e in records if 2402+table[e]['t_rf'] in bins]
    slots = out['slots']
    supported = [s for s in slots if s['rx1_gap_agrees']]
    for s in supported:
        s['g_if_serial'] = [p for p in owner['intervals'] if p['event_if_serial']==s['event']]
    return dict(t_programmed=len(records),t_programmed_primary_bin=len(opportunities),
                t_programmed_other_bin=len(records)-len(opportunities),
                gap_ambiguous=len(slots)-len(supported) if slots else None,
                by_conditional_role={role:dict(
                    empty=sum(s['role']==role and s['length']==0 for s in supported),
                    payload=sum(s['role']==role and s['length']>0 for s in supported),
                    payload_324_same_event_t_program=sum(s['role']==role and s['length']==324 and
                                                        s['event'] in records for s in supported))
                    for role in ('G','T')} if supported else None,
                scope='conditional event index only, no ADC continuity, permission or packet identity')


def review(*, phy, edges=False, member_events=False):
    require(not edges or phy, 'edge bins require full replay')
    a = LabelArchive(member_events=member_events)
    plan, ident, table, records, local = endpoints(a)
    result = dict(trial=a.root.name, plan=a.plan_sha, seal=a.seal, local=local, continuous_capture_proved=False,
                  hardware_joins=0, pcm_joins=0, mic_verified=None, performance_eligible=False)
    if not phy:
        return result
    adc = a.root/media.ADC
    spec = receipt.Input(a.root, a.seal, a.plan_sha, None, None, adc/'transition.rx1.iq16',
                         adc/'transition.rx2.iq16', adc/'transition.iq16')
    channels = receipt.receiver(a, plan, spec)
    rows = ft.dual_scan(channels, ident, 2)
    result['sync'] = ident['sync']
    result['iq_sha256'] = a.index[media.ADC+'transition.iq16']
    for supplemental in range(1+int(edges)):
        extra = ft.dual_scan(channels,ident,2,edge_review=True) if supplemental else []
        population = media.edges.populations(rows,extra)
        if member_events:
            try:
                out = coverage(population,table,records,channels,ident,edge=bool(supplemental),member_events=True)
            except ValueError as error:
                # Preserve both receiver populations even if no defensible attribution exists.
                out = dict(unavailable=str(error),slots=[],models={})
            out['opportunities'] = opportunity_counts(out,table,records,local['g_owner'])
            if 'points' in out.get('recorded_span',{}):
                span_context(out['recorded_span'],table,records,local['g_owner'],channels,ident['sync'],
                             edge=bool(supplemental))
            out['other_views'] = [public_view(v) for v in population['observations'] if not interval.valid(v)
                                  and not (v['channel']==1 and v['status']=='empty_control' and not v['reserved'])]
        else:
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
    parser.add_argument('--member-events', action='store_true', help='Use only the separately sealed v6 window.')
    parser.add_argument('--phy', action='store_true', help='Decode the single frozen joint capture offline.')
    parser.add_argument('--edge-bins', action='store_true', help='Also test digital offsets ±7 MHz.')
    opts = parser.parse_args()
    print(json.dumps(review(phy=opts.phy, edges=opts.edge_bins, member_events=opts.member_events),
                     indent=2,allow_nan=False))
