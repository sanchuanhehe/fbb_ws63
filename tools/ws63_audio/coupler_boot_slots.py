"""Offline A/B supplement. Keep the frozen six-interval guard and strict map verdict intact."""
import argparse
from collections import Counter
from itertools import product
import json
from math import prod

import numpy as np

import coupler_fixed_levels as level

ft, media, labels = level.ft, level.media, level.labels
interval, need, fields = labels.interval, level.require, level.fields
gaps, identity = media.gaps, media.identity
A = 'hi3372-boot-a-20261228'
B = 'hi3372-boot-b-20261228'
SEAL = '84174af96832fe2c17a1d0f4d19c5d3c2e8b30865facb4991620041dcaa88ec4'
PLAN = 'c4fd98df22f9f0fb37e7f427f68c23518f4cd1e260d351e305b8b2e2132fb39c'
ORIGINAL = '9a7b31e7491ab619d328e96cc6b1d8093e99689d9521a4d3d9817dfec0213e96'
INITIAL = 'more than six one-scan ambiguities'


def pins(trial,seal,plan,initial):
    if trial==A:
        need((seal,plan,initial)==(SEAL,PLAN,ORIGINAL),'different A digests')
    else:
        need(trial==B and all(isinstance(h,str) and media.cdc.HASH.fullmatch(h)
                             for h in (seal,plan,initial)) and len({SEAL,PLAN,ORIGINAL,seal,plan,initial})==6,
             'B needs three independent digests')


def sources(trial,seal,plan,initial):
    pins(trial,seal,plan,initial)
    a = level.Selected(trial,seal,plan)
    p = a.row('plan.json')
    level.profile(p,trial)
    ident, table, records, local = level.local(a,p)
    channels, gains = level.receiver(a,p)
    folder = trial.replace('-20261228','-result-20261228')
    path = labels.receipt.regular(level.phase.ROOT/folder/'levels.json')
    need(ft.sha(path)==initial,'different original review')
    saved = json.loads(path.read_bytes())
    fields(saved,trial=trial,seal=seal,plan=plan,local=local,gains_db=gains,
           adc_sha256=a.index[level.ADC+'transition.iq16'],
           continuous_capture_proved=False,hardware_joins=0,pcm_joins=0,performance_eligible=False)
    if trial==A:
        fields(saved,positions=[],schedule_unavailable=INITIAL)
    cap, = a.row(level.ADC+'receiver.json')['captures']
    return saved, ident, channels, table, records, cap


def _controls(controls, channels, ident):
    """Keep RX1 as reference. A matching second control is an additional endpoint sensitivity."""
    groups = [[v] for v in controls if v['channel']==1]
    for v in (v for v in controls if v['channel']==2):
        candidates = [g for g in groups if abs(g[0]['start']-v['start'])<=1 and
                      all(v[k]==g[0][k] for k in ('centre_mhz','header28','seed'))]
        need(len(candidates)==1 and len(candidates[0])==1,'ambiguous control peer')
        candidates[0].append(v)
    for g in groups:
        for start in {v['start'] for v in g}:
            for v in g:
                n = (ft.PREFIX+ft.CONTROL)*ft.SPS
                raw = channels[v['channel']][start-64:start+n+64]
                need(len(raw)==n+128 and abs(v['cfo_khz'])<250, 'control extent or carrier')
                d = interval.discriminator(raw,v['centre_mhz'])
                bits = d[64:64+n].reshape(-1,ft.SPS).mean(axis=1)>v['cfo_khz']/1000
                need(np.array_equal(bits[:ft.PREFIX],ft.prefix(ident['sync'])>0),'control prefix differs')
                decoded = ft.decode(bits[ft.PREFIX:].astype('B'),ident['sync'],ident['crc_inputs'])
                fields(decoded,status='empty_control',header28=4,seed=v['seed'])
    return groups


def bind(pop, channels, ident):
    """Partition globally isolated pairs only. Use the original both-start fixed-word proof on each."""
    views = pop['observations']
    controls = []
    for v in views:
        control = v['status']=='empty_control' and not v['reserved']
        if control or interval.valid(v):
            labels.receipt.check_view(channels[v['channel']],v,ident,control=control)
        if control:
            controls.append(v)
    control_groups = _controls(controls,channels,ident)
    packets = [p for p in pop['packets'] if interval.valid(p)]
    need(len(packets)==pop['installed_candidates'] and len(set(map(interval.key,views)))==len(views),
         'duplicate or missing candidates')
    paired, indices = [], set()
    for i,left in enumerate(packets):
        for j,right in enumerate(packets[i+1:],i+1):
            if right['start']-left['start']!=1 or left['centre_mhz']!=right['centre_mhz']:
                continue
            need(j==i+1 and i not in indices and j not in indices,'interleaved pair')
            peers = [v for v in views if v['centre_mhz']==left['centre_mhz'] and
                     left['start']-1<=v['start']<=right['start']+1]
            need(len(peers)==2,'conflicting endpoint views')
            isolated = dict(observations=peers,packets=[left,right],installed_candidates=2)
            (_,g), = interval.bound_groups(isolated,channels,ident,pair_count=1)
            paired.append(g)
            indices.update((i,j))
    claimed = {interval.key(v) for g in paired for v in g}
    rest = [v for v in views if interval.key(v) not in claimed]
    singles = media.ac2_groups(media.edges.populations(rest,[]),channels,ident)
    loaded = sorted(paired+singles,key=lambda g:min(v['start'] for v in g))
    need(len(loaded)==len(packets)-len(paired) and len({g[0]['opaque_sha256'] for g in loaded})==len(loaded)
         and sum(map(len,loaded))==sum(map(interval.valid,views)),'repeated or omitted payload')
    for g in loaded:
        need(len({v['channel'] for v in g})==len(g) and any(v['channel']==1 for v in g)
             and all(v['length']==324 and ft.profile(v)==ft.profile(g[0]) and v['crc24']==g[0]['crc24']
                     for v in g),'missing RX1 or inconsistent payload')
    groups = sorted(loaded+control_groups,key=lambda g:min(v['start'] for v in g))
    need(all(max(v['start'] for v in g)<min(v['start'] for v in h) for g,h in zip(groups,groups[1:])),
         'overlapping intervals')
    return groups


def endpoints(groups):
    return [sorted({v['start'] for v in g}) for g in groups]


def continuous(groups,table,folded):
    """Exhaust the Cartesian product with the original fit function, including all mixed endpoints."""
    choices = [[next(v for v in g if v['start']==s) for s in starts]
               for g,starts in zip(groups,endpoints(groups),strict=True)]
    n = prod(map(len,choices))
    need(0<n<=2048,'A-arm endpoint bound')
    hist, policies = Counter(), Counter()
    projections = set()
    largest = 0
    for points in product(*choices):
        fits = ft.align(points,table,folded=folded)
        hist[len(fits)] += 1
        for fit in fits:
            policies[fit['policy']] += 1
            projections.add(tuple(map(identity.slot,fit['assignment'])))
            largest = max(largest,max(abs(x['delta_us']) for x in fit['assignment']))
    need(sum(hist.values())==n,'lost endpoint combination')
    common = hist[0]==0 and len(projections)==1
    return dict(hypotheses=n,fit_histogram=dict(hist),policies=dict(policies),largest_residual_us=largest,
                projections=len(projections),unanimous_projection=common,
                strict_unique=common and hist[1]==n and len(policies)==1), next(iter(projections)) if common else None


def compact_fit(groups,table,folded):
    """Factor the exact ft.align Cartesian fit by first scan and reference.

    For fixed reference and first scan, each later choice is independent.
    Two valid phases one sample apart cannot yield different slots (checked).
    Use a bit per fit and count intersections. Never assume endpoints independent
    across fits, discard a failed combination or score policy by frequency.
    """
    starts = endpoints(groups)
    need(starts and len(starts)<=128 and all(x and max(x)-min(x)<=1 for x in starts)
         and all(min(y)-max(x)>2*gaps.GATE for x,y in zip(starts,starts[1:])),
         'overlapping FT1 gate or excessive population')
    fits = []
    for policy in table[0]['g_rf']:
        model = list(ft.locations(table,policy))
        matching = [[s for s in model if identity.matches(g[0],s,folded)] for g in groups]
        for first,ref in product(starts[0],matching[0]):
            profile,projection,worst = [],[],0
            for i,(samples,slots) in enumerate(zip(starts,matching,strict=True)):
                available,chosen = set(),set()
                for sample in samples:
                    if not i and sample!=first:
                        continue
                    t = ref['nominal_us']*gaps.SCANS_US+sample-first
                    hits = [s for s in slots if abs(t-s['nominal_us']*gaps.SCANS_US)<=gaps.GATE]
                    if len(hits)==1:
                        s, = hits
                        available.add(sample)
                        chosen.add(identity.slot(s))
                        worst = max(worst,abs(t-s['nominal_us']*gaps.SCANS_US))
                if not available:
                    break
                need(len(chosen)==1,'phase-dependent target')
                profile.append(available)
                projection.extend(chosen)
            else:
                need(len(set(projection))==len(groups),'duplicate nominal slot')
                fits.append((policy,profile,tuple(projection),worst))
    counts = Counter({(1<<len(fits))-1:1})
    for i,samples in enumerate(starts):
        later = Counter()
        for sample in samples:
            mask = sum(1<<j for j,f in enumerate(fits) if sample in f[1][i])
            for active,n in counts.items():
                later[active & mask] += n
        need(len(later)<=65536,'fit state bound')
        counts = later
    hist,policies = Counter(),Counter()
    for bits,n in counts.items():
        hist[bits.bit_count()] += n
        for j,f in enumerate(fits):
            if bits & (1<<j):
                policies[f[0]] += n
    projections = {x[2] for x in fits}
    largest = max((x[3] for x in fits),default=0)/gaps.SCANS_US
    n = prod(map(len,starts))
    need(sum(hist.values())==n,'lost mixed phase')
    common = hist[0]==0 and len(projections)==1
    return dict(hypotheses=n,fit_histogram=dict(hist),policies=dict(policies),largest_residual_us=largest,
                projections=len(projections),unanimous_projection=common,
                strict_unique=common and hist[1]==n and len(policies)==1), next(iter(projections)) if common else None


def hole_routes(groups, model, folded, gate=gaps.GATE):
    """Count all (sample choices, slot sequence) histories for ONE policy.

    With d_i = ADC_i - nominal_i, the old solver requires d_j <= min(d_i, i<j) + gate
    and strictly increasing nominal times. Hence (last time, min d) is a sufficient state.
    Keep max d as well to reproduce minimum_hole. Back-propagate terminal costs so no
    impossible prefixes enter the per-position union. Multiplicities are not probabilities.
    """
    starts = endpoints(groups)
    need(groups and gate>=0 and all(max(u)<min(v) for u,v in zip(starts,starts[1:])),
         'empty or crossed aperture')
    prev = {(-1,float('inf'),float('-inf')):1}
    edges = []
    states = 1
    for group, samples in zip(groups,starts,strict=True):
        nxt, layer = Counter(), []
        for s in model:
            if not identity.matches(group[0],s,folded):
                continue
            t = s['nominal_us']*gaps.SCANS_US
            slot = identity.slot(s)
            for scan in samples:
                residual = scan-t
                for before,n in prev.items():
                    last,lo,hi = before
                    if last>=t or residual>lo+gate:
                        continue
                    after = (t,min(lo,residual),max(hi,residual))
                    nxt[after] += n
                    layer.append((before,after,slot))
        states += len(nxt)
        edges.append(layer)
        prev = nxt
        if not prev:
            return dict(histories=0,states=states,stopped_at=len(edges)-1), [{} for _ in groups]
    # For a feasible path minimum_hole's final inserted count is max(0,max(d)-min(d)-gate).
    cost = {end:max(0,end[2]-end[1]-gate) for end in prev}
    marginal = []
    for layer in reversed(edges):
        earlier, slots = {}, {}
        for before,after,slot in layer:
            if after in cost:
                c = cost[after]
                earlier[before] = min(earlier.get(before,c),c)
                slots[slot] = min(slots.get(slot,c),c)
        marginal.append(slots)
        cost = earlier
    need(len(cost)==1 and all(marginal),'invalid reverse pass')
    return dict(histories=sum(prev.values()),states=states,minimum_hole_scans=min(cost.values())), marginal[::-1]


def gap_union(groups,table):
    output, union = {}, [{} for _ in groups]
    for name,folded in (('direct',False),('modulo16',True)):
        reports = {}
        for policy in table[0]['g_rf']:
            summary, choices = hole_routes(groups,list(ft.locations(table,policy)),folded)
            reports[policy] = summary
            for acc, current in zip(union,choices,strict=True):
                for slot,hole in current.items():
                    acc[slot] = min(acc.get(slot,hole),hole)
        output[name] = reports
    return output,union


def clock_ceiling(cap):
    """Sensitivity only. All elapsed time, even startup and teardown, counts as possible sample time."""
    elapsed = cap['return_host_monotonic_ns'] - cap['launch_host_monotonic_ns']
    need(elapsed > 0 and elapsed / 10**9 == cap['host_elapsed_s'], 'inconsistent host aperture')
    ceiling = (elapsed * ft.RATE + 10**9 - 1)//10**9 - ft.SCANS
    need(ceiling >= 0, 'short host aperture')
    return dict(host_elapsed_ns=elapsed, conditional_max_hole_scans=ceiling,
                conditional_max_hole_us=ceiling/gaps.SCANS_US,
                assumption='Nominal sample rate, host elapsed covers all scans, absolute pair residuals '
                           'within 125 us after reinsertion. No credit for startup or first file output.')


def solve_all(groups,table,trial):
    reports, reference = {}, {}
    subsets = dict(payload=[g for g in groups if g[0]['length']], with_controls=groups)
    for name,subset in subsets.items():
        reports[name] = {}
        for label,folded in (('direct',False),('modulo16',True)):
            result, slots = compact_fit(subset,table,folded)
            if trial==A:
                need(slots and result['fit_histogram']=={2:result['hypotheses']}
                     and result['policies']==dict.fromkeys(('follow_and','hold_and'),result['hypotheses']),
                     'unreviewed A fit family')
            if reference.setdefault(name,slots)!=slots:
                reference[name]=None
            reports[name][label]=result
    projected = reference['with_controls']
    if not projected or tuple(s for s,g in zip(projected,groups,strict=True)
                              if g[0]['length'])!=reference['payload']:
        return reports,None
    return reports,projected


def followers(channels, sync, start, e, mhz, later):
    """Same original prefix gate on both channels. No detected energy participates in attribution."""
    taps = {f'rx{k}':media.following_window(channels[k],start,e,mhz,sync) for k in (1,2)}
    centre = taps['rx1']['nominal_scan']
    width = labels.receipt.FRAME
    record = dict(g_scan=start, taps=taps, nominal_324=level.levels(channels,centre,centre+width))
    if later:
        event,starts = later
        # This is an upper bound, conditional on the same absolute 125 us pair rule as minimum_hole.
        # A local gap may erase a prefix. A sufficiently long waveform still has a common interior.
        upper = ((ft.nominal_us(event,'G')-ft.nominal_us(e,'G'))*gaps.SCANS_US +
                 gaps.GATE - (min(starts)-start))
        need(upper>=0,'infeasible next first slot')
        lo,hi = centre+gaps.GATE,centre+width-gaps.GATE-upper
        record.update(next_g=event, local_max_hole_scans=upper,
                      nominal_324_core=level.levels(channels,lo,hi) if hi<=min(starts) else None)
    return record


def points_for(groups,projected,union,channels,table,sync,policies):
    slots,extra = [],[]
    for i,(group,slot,options) in enumerate(zip(groups,projected,union,strict=True)):
        e,role,mhz = slot
        ref, = [v for v in group if v['channel']==1]
        need(options.get(slot)==0 and sum(c==0 for c in options.values())==1,'projection vs pair model')
        row = dict(event=e,role=role,mhz=mhz,length=ref['length'],bin_mhz=ref['centre_mhz'],
                   seed=ref['seed'],rx1_gap_choices=sorted(options),rx1_gap_agrees=len(options)==1,
                   views=[dict(channel=v['channel'],scan=v['start'],rail_words=v['rail_words']) for v in group])
        x = dict(minimum_hole_for_other_slot=min((v for k,v in options.items() if k!=slot),default=None),
                 alternatives=[dict(slot=k,min_hole_scans=v) for k,v in sorted(options.items()) if k!=slot])
        starts, = endpoints([group])
        x['other_phase_levels'] = [level.levels(channels,s,s+ref['inspected_scans'])
                                   for s in starts if s!=ref['start']]
        if role=='G' and mhz==2402+table[e]['t_rf']:
            later = next(((p[0],endpoints([g])[0]) for p,g in zip(projected[i+1:],groups[i+1:])
                          if p[1]=='G'),None)
            x['followers'] = [followers(channels,sync,s,e,mhz,later) for s in starts]
            row['rx2_response'], = [a['taps']['rx2'] for a in x['followers'] if a['g_scan']==ref['start']]
        slots.append(row)
        extra.append(x)
    a,*others = [level.position_levels(dict(slots=slots,policy=p),channels,table) for p in policies]
    need(all(a==b for b in others),'map policies disagree at an observed position')
    return [dict(point,**x) for point,x in zip(a,extra,strict=True)]


def scope(points,events,ceiling):
    """Reproduce the old region state logic under a named sensitivity assumption, no hard joins."""
    seen,uncertain = {},set()
    for p in points:
        e,role = p['event_if_continuous'],p['role_if_continuous']
        alts = [x['slot'] for x in p['alternatives'] if ceiling is None or x['min_hole_scans']<=ceiling]
        if alts or not p['matches_t_bin']:
            uncertain.add((e,role))
            uncertain.update(s[:2] for s in alts)
        else:
            seen[e,role] = 'loaded' if p['length'] else 'control'
    def status(row,role):
        key = row['event'],role
        if row['projected_mhz'] not in ft.CENTRES:
            return 'outside_primary_bins'
        if key in uncertain:
            return 'ambiguous'
        return seen.get(key,'unassigned')
    rows = [dict(e,conditional_g=status(e,'G'),conditional_t=status(e,'T')) for e in events]
    counts = Counter()
    for row in rows:
        for side in ('g','t'):
            state = row['conditional_'+side]
            if state in ('loaded','control'):
                counts[side+'_'+state] += 1
    return rows,dict(stable_counts=dict(counts),stable=sum(counts.values()),blind=level.breakdown(rows))


def aperture(reference,event,role):
    """Conditional continuous scan support, including the gate and all possible first starts."""
    first,starts = reference
    distance = (ft.nominal_us(event,role)-ft.nominal_us(*first[:2]))*gaps.SCANS_US
    lo,hi = min(starts)+distance-gaps.GATE,max(starts)+distance+gaps.GATE
    if hi+labels.receipt.FRAME<=0 or lo>=ft.SCANS:
        return 'outside'
    return 'whole_324_gate' if lo>=64 and hi+labels.receipt.FRAME+64<=ft.SCANS else 'partial'


def breakdown(points,groups,projection,table,records,saved,ceiling):
    origin = saved['local']['origin_us']
    baseline = level.regions([],table,records,origin)
    original = level.regions(saved['positions'],table,records,origin)
    fields(saved,events=original,test_only=level.breakdown(original),phase_spec_sha256=level.phase.FROZEN,
           primary_bins_mhz=list(ft.CENTRES),scans=ft.SCANS,rate_hz=ft.RATE,sample_loss='unknown')
    data,diagnostics = {},{}
    for name,bound in (('any_holes',None),('nominal_host_ceiling',ceiling),('continuous',0)):
        data[name],diagnostics[name] = scope(points,baseline,bound)
    need(data['any_holes']==level.regions(points,table,records,origin),'old region logic disagrees')
    refs = [(projection[i],endpoints([groups[i]])[0]) for i in
            (0,next(i for i,g in enumerate(groups) if g[0]['length']))]
    primary = []
    for event in baseline:
        i = event['event']
        if event['projected_mhz'] not in ft.CENTRES:
            continue
        x = {k:v for k,v in event.items() if not k.startswith('conditional_')}
        x['train']=i<level.phase.SPLIT
        for role in ('G','T'):
            ranges = {aperture(ref,i,role) for ref in refs}
            x[role] = dict(continuous_support=next(iter(ranges)) if len(ranges)==1 else 'uncertain',
                           **{name:rows[i]['conditional_'+role.lower()] for name,rows in data.items()})
        primary.append(x)
    # This denominator requires the additional continuous-grid assumption. Keep it separate
    # from the original blind scope, which counts all recorded opportunities.
    for role in ('G','T'):
        for inside in (False,True):
            opportunities = [x for x in primary if not x['train'] and x['inside_'+role.lower()]==inside
                             and x[role]['continuous_support']=='whole_324_gate']
            key = role.lower()+('_inside' if inside else '_outside')
            contrast = dict(events=[x['event'] for x in opportunities],
                            positions=dict(Counter(x[role]['continuous'] for x in opportunities)))
            if role=='G':
                contrast['t_8001'] = [x['event'] for x in opportunities if x['t_rx']=='0x8001']
            else:
                programmed = [x for x in opportunities if x['t_tx']]
                contrast.update(programmed=len(programmed),
                                g_callback_missing=[x['event'] for x in programmed
                                                    if x['t_tx']['g_callback'] is None])
            diagnostics['continuous'].setdefault('blind_grid_and_primary',{})[key] = contrast
    return diagnostics,primary


def analyze(trial=A,seal=SEAL,plan=PLAN,initial=ORIGINAL):
    saved,ident,channels,table,records,cap = sources(trial,seal,plan,initial)
    clock = clock_ceiling(cap)
    views = ft.dual_scan(channels,ident,1)
    population = media.edges.populations(views,[])
    fields(saved,raw=level.population_stats(views,channels))
    if not saved['positions']:
        fields(saved,unassigned_views=level.unassigned_views(views,channels))
        need(saved.get('schedule_unavailable'),'missing original rejection')
    # Avoid replaying an unbounded DFS on B. Only invoke the original whole-window entry
    # where the six-pair guard is certain to fire before the DFS. Keep the pinned result.
    valid = {(v['start'],v['centre_mhz']) for v in views if interval.valid(v)}
    adjacent = sum((i+1,f) in valid for i,f in valid)
    if adjacent>6:
        try:
            level.slots(population,table,records,channels,ident,legacy=False)
        except ValueError as exc:
            need(str(exc)==INITIAL and saved.get('schedule_unavailable')==INITIAL,'changed original rejection')
        else:
            raise ValueError('original rejection not reproduced')
    else:
        need(saved.get('schedule_unavailable')!=INITIAL,'different old rejection count')
    groups = bind(population,channels,ident)
    need(any(not g[0]['length'] for g in groups),'missing control')
    models,projection = solve_all(groups,table,trial)
    stats,marginal = gap_union(groups,table)
    p_stats,p_marginal = gap_union([g for g in groups if g[0]['length']],table)
    family = [m for by_model in models.values() for m in by_model.values()]
    if not projection:
        return dict(trial=trial,seal=seal,plan=plan,original_sha256=initial,
                    original_schedule_unavailable=saved.get('schedule_unavailable'),
                    strict_policy_unique=False,continuous_capture_proved=False,hardware_joins=0,pcm_joins=0,
                    performance_eligible=False,mic_verified=None,sample_loss='unknown',conditional_positions=[],
                    raw=saved['raw'],continuous_models=models,all_pair_models=stats,payload_only_pair_models=p_stats,
                    unavailable='No unanimous full projection across every phase and frequency model')
    policies = sorted({p for m in models['with_controls'].values() for p in m['policies']})
    unique = all(x['strict_unique'] for x in family) and len({p for m in family for p in m['policies']})==1
    payload_iter = iter(p_marginal)
    points = points_for(groups,projection,marginal,channels,table,ident['sync'],policies)
    for p,slot in zip(points,projection,strict=True):
        if p['length']:
            choices = next(payload_iter)
            need(choices.get(slot)==0,'payload projection vs pair model')
            p['payload_only_gap_stable'] = len(choices)==1
            p['payload_only_min_other_scans'] = min((v for k,v in choices.items() if k!=slot),default=None)
    diagnostics,primary = breakdown(points,groups,projection,table,records,saved,
                                    clock['conditional_max_hole_scans'])
    return dict(trial=trial,seal=seal,plan=plan,original_sha256=initial,
                original_schedule_unavailable=saved.get('schedule_unavailable'),
                original_positions=saved['positions'],strict_policy_unique=unique,continuous_capture_proved=False,
                hardware_joins=0,pcm_joins=0,mic_verified=None,performance_eligible=False,
                sample_loss='unknown',adc_sha256=saved['adc_sha256'],raw=saved['raw'],views=len(views),
                scans=ft.SCANS,rate_hz=ft.RATE,clock=clock,gains_db=saved['gains_db'],
                recorded_events=len(table),continuous_models=models,all_pair_models=stats,
                payload_only_pair_models=p_stats,conditional_positions=points,
                gap_stable_levels=level.level_table(points),diagnostics=diagnostics,
                phase_spec_sha256=level.phase.FROZEN,origin_us=saved['local']['origin_us'],
                primary_event_sensitivity=primary,
                scope='Conditional FT1 hypotheses within the recorded table. No map selection, '
                      'continuity or RF-to-PCM proof. Unknown holes retained. Slot marginals cannot be '
                      'combined freely. A missing prefix cannot establish lack of transmission.')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--trial',choices=(A,B),required=True)
    for opt in ('--seal','--plan','--initial-sha256'):
        cli.add_argument(opt,required=True)
    args = cli.parse_args()
    output = analyze(args.trial,args.seal,args.plan,args.initial_sha256)
    print(json.dumps(output,sort_keys=True,indent=2,allow_nan=False))
