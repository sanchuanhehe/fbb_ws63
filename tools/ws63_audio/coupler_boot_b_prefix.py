"""Sealed B-only sensitivity. Preserve every view and both previous whole-run failures."""
from collections import Counter
import json

import numpy as np

import coupler_boot_slots as slots

ft, level, need = slots.ft, slots.level, slots.need
interval, receipt = slots.interval, slots.labels.receipt
PINS = (slots.B,
        '2bcc391c6babeeca4c21b780f40c33d2366506679d1d568b6663835cff4a2ed0',
        '1a44290ebff5806c2aee297b5042c13e0e94fc51e5808300207b14007a322529',
        '16addc60ca2e52a0d97ef409f069989cb92b9cac4e16d3c32b133aa28c84b37e')
FAILURE = '25da2e8f23d91b7fdc15e1b3a10969e9f3fcdf592d94689c3152921a616da070'


def rejection(v,iq,ident):
    """Recompute the exact failed predicate at the original scan, without retiming."""
    start = v['start']
    n = (ft.PREFIX+ft.CONTROL)*ft.SPS
    need(v['status']=='empty_control' and n==v['inspected_scans'],'not the rejected control')
    raw = iq[start-64:start+n+64]
    need(len(raw)==n+128,'truncated prefix')
    d = interval.discriminator(raw,v['centre_mhz'])
    target = ft.prefix(ident['sync'])
    hits,_ = ft.acquire(d,target)
    need(len(hits)==1,'different peak count')
    score,index,offset,pe,se = hits[0]
    need(index==64 and abs(offset*1000-v['cfo_khz'])<0.001 and (pe,se)==(1,0)
         and pe==v['preamble_errors'] and se==v['sync_errors'],'different failed prefix')
    symbols = d[64:64+n].reshape(-1,ft.SPS).mean(axis=1)-offset
    errors = np.flatnonzero(symbols[:ft.PREFIX]*target<=0).tolist()
    need(errors==[3],'different error index')
    decoded = ft.decode((symbols[ft.PREFIX:]>0).astype('B'),ident['sync'],ident['crc_inputs'])
    slots.fields(decoded,status='empty_control',seed=v['seed'],header28=4)
    return dict(required_errors=[0,0],observed_errors=[pe,se],error_bits_zero_based=errors,
                hard_symbol_mhz=float(symbols[3]),expected_sign=int(target[3]),local_peak_index=index,
                local_correlation=score,local_cfo_khz=offset*1000,redecoded_control_only=decoded['status'],
                eligible=False)


def classify(views,channels,ident):
    ledger,matched,failed = [],[],[]
    for i,v in enumerate(views):
        control = v['status']=='empty_control' and not v['reserved']
        r = dict(index=i,channel=v['channel'],scan=v['start'],bin_mhz=v['centre_mhz'],
                 status=v['status'],length=v.get('length'),preamble_errors=v['preamble_errors'],
                 sync_errors=v['sync_errors'],cfo_khz=v['cfo_khz'],rail_words=v['rail_words'],
                 inspected_scans=v['inspected_scans'],population='unassigned',reason=v['status'])
        if control or interval.valid(v):
            try:
                receipt.check_view(channels[v['channel']],v,ident,control=control)
            except ValueError as exc:
                need(str(exc)=='prefix binding','additional rejected view')
                r.update(reason=str(exc),failure=rejection(v,channels[v['channel']],ident))
                failed.append(i)
            else:
                matched.append(i)
                r.update(population='primary',reason=None)
        ledger.append(r)
    need(failed==[6] and len(matched)==79 and len(views)==87,'different view partition')
    slots.fields(ledger[6],channel=1,scan=19495815,bin_mhz=2436,status='empty_control',rail_words=0)
    return ledger


def partition(views,ledger):
    """Only an independently verified RX2 view can enter the secondary population."""
    valid = [r['index'] for r in ledger if r['population']=='primary']
    only = {}
    for i in valid:
        v = views[i]
        if v['channel']!=2:
            continue
        candidates = [j for j,u in enumerate(views) if u['channel']==1 and
                      u['centre_mhz']==v['centre_mhz'] and abs(u['start']-v['start'])<=1]
        if set(valid).intersection(candidates):
            continue
        need(len(candidates)==1 and interval.valid(v) and v['length']==324,'unreviewed RX2 singleton')
        j, = candidates
        u = views[j]
        need(u['start']==v['start']+1 and u['status']=='bad_data' and u['length']==324
             and u['rail_words']>0 and not v['rail_words'],'different single-channel context')
        only[i]=j
    need(only=={77:37,83:52},'unexpected RX2-only set')
    for i,j in only.items():
        ledger[i].update(population='rx2_only',nearby_rejected_view=j)
    counts = Counter(x['population'] for x in ledger)
    need(counts=={'primary':77,'rx2_only':2,'unassigned':8},'incomplete accounting')
    return only,counts


def compatible(v,indices,table):
    """Post-fit timing context. Never feed failed samples to a slot or an aperture."""
    out = []
    for s in ft.locations(table,'hold_and'):
        offsets = [v['start']-x-s['nominal_us']*slots.gaps.SCANS_US for x in indices]
        if all(abs(x)<=slots.gaps.GATE for x in offsets):
            out.append(dict(event=s['event'],role=s['role'],expected_mhz=s['mhz'],
                            same_bin=s['mhz']==v['centre_mhz'],same_seed=s['seed']==v.get('seed'),
                            residual_scans=offsets))
    return out


def rx2_point(v,slot,options,table,channels):
    e,role,mhz = slot
    i = v['start']
    need(v['channel']==2 and role=='T' and mhz==v['centre_mhz']==2402+table[e]['t_rf']
         and v['seed']==table[e]['seed'] and options.get(slot)==0
         and sum(c==0 for c in options.values())==1,'RX2 projection or seed')
    frame = level.levels(channels,i,i+receipt.FRAME)
    slots.fields(frame['rx2'],rail_words=v['rail_words'])
    return dict(event_if_continuous=e,role_if_continuous=role,mhz=mhz,length=324,starts={2:i},
                gap_choices=sorted(options),gap_stable=len(options)==1,matches_t_bin=True,
                frame=frame,reference=level.levels(channels,i-128*16,i-16*16),
                alternatives=[dict(slot=k,min_hole_scans=v) for k,v in sorted(options.items()) if k!=slot],
                minimum_hole_for_other_slot=min((cost for k,cost in options.items() if k!=slot),default=None),
                rx2_only=True)


def fit(groups,table,records,channels,ident,saved,clock,ids):
    models,projection = slots.solve_all(groups,table,slots.B)
    need(projection and all(m['strict_unique'] and m['policies']=={'hold_and':m['hypotheses']}
                           for subset in models.values() for m in subset.values()),
         'not the unanimous B subset model')
    stats,union = slots.gap_union(groups,table)
    payload_stats,payload_union = slots.gap_union([g for g in groups if g[0]['length']],table)
    by_index = {}
    rows = list(zip(groups,projection,union,strict=True))
    primary = []
    for i,(g,p,o) in enumerate(rows):
        if any(v['channel']==1 for v in g):
            primary.append(i)
        else:
            v, = g
            by_index[i] = rx2_point(v,p,o,table,channels)
    gs,ps,us = zip(*(rows[i] for i in primary))
    selected = slots.points_for(gs,ps,us,channels,table,ident['sync'],['hold_and'])
    by_index.update(zip(primary,selected,strict=True))
    points = [by_index[i] for i in range(len(rows))]
    payload_iter = iter(payload_union)
    by_view = {}
    for p,g,slot in zip(points,groups,projection,strict=True):
        p['indices'] = [ids[interval.key(v)] for v in g]
        if p['length']:
            options = next(payload_iter)
            need(options.get(slot)==0,'payload changed projection')
            p.update(payload_only_gap_stable=len(options)==1,
                     payload_only_min_other_scans=min((v for k,v in options.items() if k!=slot),default=None))
        for i in p['indices']:
            need(i not in by_view,'reused view')
            by_view[i]=slot
    diagnostics,events = slots.breakdown(points,groups,projection,table,records,saved,
                                         clock['conditional_max_hole_scans'])
    anchors = sorted({x-ft.nominal_us(*projection[i][:2])*slots.gaps.SCANS_US
                      for i in (0,next(i for i,p in enumerate(points) if p['length']))
                      for x in points[i]['starts'].values()})
    return dict(positions=len(points),continuous_models=models,all_pair_models=stats,
                payload_only_pair_models=payload_stats,diagnostics=diagnostics,
                conditional_positions=points,primary_event_sensitivity=events,
                anchor_offsets_scans=anchors),by_view


def evaluate(saved,ident,channels,table,records,cap,views):
    """The entire original population must first reproduce the old rejection."""
    slots.fields(saved,schedule_unavailable='prefix binding',positions=[],
                 raw=level.population_stats(views,channels),
                 unassigned_views=level.unassigned_views(views,channels))
    pop = slots.media.edges.populations(views,[])
    try:
        level.slots(pop,table,records,channels,ident,legacy=False)
    except ValueError as exc:
        need(str(exc)=='prefix binding','changed whole-window failure')
    else:
        raise ValueError('missing original failure')
    ledger = classify(views,channels,ident)
    only,counts = partition(views,ledger)
    ids = {interval.key(v):i for i,v in enumerate(views)}
    need(len(ids)==len(views),'duplicate physical view')
    # Keep the seven original noncandidates for conflict checks. The single failed
    # control may not conceal any adjacent candidate at its own frequency.
    need(not any(i!=6 and v['centre_mhz']==views[6]['centre_mhz']
                 and abs(v['start']-views[6]['start'])<=1 for i,v in enumerate(views)),
         'adjacent to rejection')
    primary = [v for i,v in enumerate(views) if i!=6 and i not in only]
    groups = slots.bind(slots.media.edges.populations(primary,[]),channels,ident)
    extra = sorted(groups+[[views[i]] for i in only],key=lambda g:min(v['start'] for v in g))
    digests = [g[0]['opaque_sha256'] for g in extra if g[0]['length']]
    need(len(set(digests))==len(digests),'repeated independently valid payload')
    clock = slots.clock_ceiling(cap)
    args = table,records,channels,ident,saved,clock,ids
    strict,x = fit(groups,*args)
    secondary,y = fit(extra,*args)
    need(set(x)=={r['index'] for r in ledger if r['population']=='primary'}
         and set(y)==set(x)|set(only) and all(y[i]==p for i,p in x.items())
         and strict['anchor_offsets_scans']==secondary['anchor_offsets_scans'],
         'secondary changed, dropped or added a primary observation')
    for r,v in zip(ledger,views,strict=True):
        if r['population']=='unassigned':
            r['post_fit_gate_context_only'] = compatible(v,strict['anchor_offsets_scans'],table)
            r['adc'] = level.levels(channels,v['start'],v['start']+v['inspected_scans'])
    return dict(trial=slots.B,seal=PINS[1],plan=PINS[2],original_sha256=PINS[3],slots_log_sha256=FAILURE,
                original_schedule_unavailable=saved['schedule_unavailable'],
                original_secondary_error='changed original rejection',original_positions=[],
                whole_window_eligible=False,continuous_capture_proved=False,sample_loss='unknown',
                hardware_joins=0,pcm_joins=0,mic_verified=None,performance_eligible=False,
                raw=saved['raw'],adc_sha256=saved['adc_sha256'],clock=clock,gains_db=saved['gains_db'],
                phase_spec_sha256=level.phase.FROZEN,origin_us=saved['local']['origin_us'],
                local=saved['local'],view_counts=dict(counts),views=ledger,
                rx1_reference=strict,plus_independent_rx2=secondary,
                scope='Only conditional subsets. No rejected candidate assigns or anchors a slot. '
                      'RX2-only views are not matched RX1 data. No proof of transmitter, delivery or absence.')


def analyze():
    log = receipt.regular(level.phase.ROOT/'hi3372-boot-b-result-20261228/slots.log')
    need(ft.sha(log)==FAILURE,'different prior rejection')
    saved,ident,channels,table,records,cap = slots.sources(*PINS)
    return evaluate(saved,ident,channels,table,records,cap,ft.dual_scan(channels,ident,1))


def interior(anchors, event):
    """Exclude this event. Intersect all nominal replies consistent with the two neighbours."""
    left = max((i for i in anchors if i < event), default=None)
    right = min((i for i in anchors if i > event), default=None)
    if left is None or right is None:
        return None
    x, y = max(anchors[left]), min(anchors[right])
    gate, width, scale = slots.gaps.GATE, receipt.FRAME, slots.gaps.SCANS_US
    span = (ft.nominal_us(right, 'G') - ft.nominal_us(left, 'G')) * scale
    hole = span + gate - (y - x)
    need(0 <= hole < width - 2*gate, 'missing common interior')
    start = x + (ft.nominal_us(event, 'T') - ft.nominal_us(left, 'G')) * scale
    lo, hi = start + gate, start + width - gate - hole
    need(x < lo < hi < y, 'unbracketed aperture')
    return lo, hi, dict(earlier=left, later=right, earlier_scan_max=x, later_scan_min=y,
                        max_hole=hole, core_us=(hi-lo)/scale)


def bracket():
    """A second, conditional level check. Never use the failed E62 view as an anchor."""
    path = receipt.regular(level.phase.ROOT/'hi3372-boot-b-result-20261228/prefix.json')
    digest = '5785fcc2993cb279f6ca48f5a202d3592d69c2d253ade7deafd79ee9de9b97ef'
    raw = path.read_bytes()
    from hashlib import sha256
    need(sha256(raw).hexdigest() == digest, 'review changed')
    review = json.loads(raw)
    slots.fields(review, trial=PINS[0], seal=PINS[1], plan=PINS[2], original_sha256=PINS[3])
    saved, _, channels, *_ = slots.sources(*PINS)
    slots.fields(saved, adc_sha256=review['adc_sha256'])
    strict = review['rx1_reference']
    independent = {r['event']:r for r in review['plus_independent_rx2']['primary_event_sensitivity']}
    ceiling = review['clock']['conditional_max_hole_scans']
    anchors = {}
    for row in strict['conditional_positions']:
        if (row['role_if_continuous'] == 'G' and row['matches_t_bin'] and
                (row['gap_stable'] or row['minimum_hole_for_other_slot'] > ceiling)):
            e = row['event_if_continuous']
            need(e not in anchors, 'repeated anchor')
            anchors[e] = list(row['starts'].values())
    rows = []
    for r in strict['primary_event_sensitivity']:
        e = r['event']
        if not r['t_tx'] or r['T']['continuous_support'] != 'whole_324_gate':
            continue
        bounds = interior(anchors, e)
        if bounds is None:
            rows.append(dict(event=e, covered=False))
            continue
        lo, hi, limits = bounds
        rows.append(dict(event=e, covered=True, **limits, mhz=r['projected_mhz'],
                         core=level.levels(channels,lo,hi), primary=r['T']['continuous'],
                         with_rx2=independent[e]['T']['continuous'], t_rx=r['t_rx'],
                         first_delta=r['t_tx']['first_flush']['delta_ticks'],
                         g_callback=r['t_tx']['g_callback']))
    return dict(prefix_sha256=digest, adc_sha256=review['adc_sha256'],
                performance_eligible=False, hardware_joins=0, rows=rows,
                scope='Secondary RMS only. Use earlier and later eligible G slots, excluding target. '
                      'Conditional on projected grid, nominal rate and 125 us pair tolerance after reinsertion, '
                      'same-bin T waveform of 21664 scans at nominal +1625 us +/-125 us. No prefix recovery.')


if __name__=='__main__':
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--bracket', action='store_true', help='check reply power between adjacent independent anchors')
    args = cli.parse_args()
    print(json.dumps(bracket() if args.bracket else analyze(),sort_keys=True,indent=2,allow_nan=False))
