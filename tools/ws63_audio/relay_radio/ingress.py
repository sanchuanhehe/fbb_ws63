"""Supplemental INGRESS cross-check on one selected, retained two-START boot."""
from bisect import bisect_right
import re

import queue_slack
from queue_slack import PRODUCERS, UINT, split_family

# Source in the pinned build manifest distinguishes missing output from legacy.
PRODUCER = '532394db35368959c0f3e74424906eda10ce8e6605862d442d86ea0d33cabda2'
LIMITS = (250, 500, 1000, 2000, 3000)
FIFO = rb'parent slot stream epoch n err ov max_us bins:6 active:2 unknown peak:4'
NOTICE = (rb'slot parent generation epoch ordinal group notify_token notify_post '
          rb'stage_version notify_stage notify_age_us')


def check(ok, reason):
    if not ok:
        raise ValueError('INGRESS '+reason)


def rows(data, tag, fields, count, tail=b''):
    specs = [key.partition(b':') for key in fields.split()]
    def field(key, _, size):
        pattern = UINT if key != b'group' else rb'(0|[1-9][0-9]{0,19})'
        return key+b'='+b','.join([pattern]*int(size or 1))
    regex = (rb'^\[AUDIOPCM\] '+tag+rb' version=1 '+b' '.join(field(*s) for s in specs)
             +tail+rb' irq=0\r?\n')
    matches = re.findall(regex, data, re.M)
    check(len(matches) == count == data.count(tag), tag.decode()+' lost, extra or malformed')
    result = []
    for match in matches:
        numbers = iter(map(int, match))
        row = {}
        for key, _, size in specs:
            values = [next(numbers) for _ in range(int(size or 1))]
            check(max(values) < 2**(64 if key == b'group' else 32), 'counter width')
            row[key.decode()] = values if size else values[0]
        result.append(row)
    return result


def route(w):
    if w['valid'] and not w['cancelled']:
        if w['route'] in (3,4):
            return 'queued_or_write'
        if w['route'] == 2 and (w['state'] & 7) == 5 and w['notify_post'] and w['notify_token']:
            for i,key in enumerate(('same','cross')):
                if all(w['take_'+k] == w['notify_'+k]+i for k in ('token','post')):
                    return key
    return 'unknown'


def notices(data, build, timing, wake, archives):
    chain = timing['retained_rx_chain']
    check(chain['observation_pass'] and chain['bounded_prefix_valid'] and
          wake['observation_pass'] and wake['entry_irq'] == timing['retained_entry_irq'],
          'invalid retained admission, wake or entry')
    version = build['pcm_host_stage_version']
    sites = {1:22, 2:24}.get(version)
    check(type(version) is int and sites and data.count(b'HOST_STAGE_POLICY') == 1 and
          re.search(rb'^\[AUDIOPCM\] HOST_STAGE_POLICY version=%d sites=%d scope=current-owned-post-last-boundary irq=0\r?\n'
                    % (version, sites), data, re.M), 'Host stage policy')
    result = []
    lines = rows(data, b'R1_RX_NOTICE', NOTICE, wake['captured'])
    for n,c,w,e in zip(lines,chain['rows'],wake['rows'],wake['entry_irq']['rows'],strict=True):
        r,w,e = c['record'],w['receipt'],e['record']
        a = archives.get(n['generation'])
        # The saved failure names the assembler epoch. RX_AFTER_LLCP uses
        # the retained native installation epoch even during the next START.
        check(a and all(n[k] == w[k] == e[k] == r[k] for k in ('slot','parent','generation','epoch','ordinal')) and
              n['group'] == e['group'] == w['group'] == c['group'] and
              n['notify_token'] == w['notify_token'] and n['notify_post'] == w['notify_post'] and
              n['parent'] == a['parent'] and n['epoch'] == r['native_rx_epoch'] == a['rx_epoch'] and
              n['stage_version'] == version and n['notify_stage'] <= sites, 'crossed notice')
        stage,age = n['notify_stage'],n['notify_age_us']
        begin = r['enqueue_after_us'] - age
        if stage:
            check(w['valid'] and not w['cancelled'] and (w['state'] & 7) == 5 and
                  0 < w['notify_post'] == e['post'] and 0 < w['notify_token'] == e['token'] and
                  0 < e['at_us'] <= begin <= r['enqueue_before_us'], 'unbound notice age')
        else:
            check(not age, 'unknown stage with age')
        us = r['dequeued_us']-r['enqueue_after_us']
        upper = r['dequeued_us']-r['enqueue_before_us']
        check(0 <= us == c['queue_wait_min_us'] <= upper == c['queue_wait_max_us'], 'saved wait')
        result.append(dict(n, wait_us=us, wait_upper_us=upper, route_class=route(w),
                           stage_begin_us=begin if stage else None,
                           raw=[r['event'],w['route'],w['notify_post'],w['take_post']]))
    return result


def population(row, samples):
    n, bins, high = row['n'],row['bins'],row['max_us']
    same,cross = row['active']
    unknown = row['unknown']
    left = dict(same=same,cross=cross,unknown=unknown,queued_or_write=n-same-cross-unknown)
    peak = row['peak']
    event,kind,notify,take = peak
    check(not row['err'] and not row['ov'] and 0 < n == sum(bins) < 65536 and
          min(left.values()) >= 0 and event < 65536 and kind <= 5 and
          (not kind or (take and notify <= take)), 'invalid wait, overflow or route')
    bucket = bisect_right(LIMITS,high)
    check(not any(bins[bucket+1:]), 'bin beyond maximum')
    available = bins.copy()
    for w in samples:
        check(w['wait_us'] <= high, 'saved wait above maximum')
        available[bisect_right(LIMITS,w['wait_us'])] -= 1
        left[w['route_class']] -= 1
    check(min(available+list(left.values())) >= 0, 'saved waits exceed bins or route counts')
    # Peak lacks tokens, cancellation and state. Test feasibility, never infer them.
    if not any(w['raw'] == peak and w['wait_us'] == high for w in samples):
        check(available[bucket] and (left['unknown'] or
              (kind in (3,4) and left['queued_or_write']) or
              (kind == 2 and notify and ((notify == take and left['same']) or
                                        (notify+1 == take and left['cross'])))), 'uncovered maximum')
    return dict(row, queued_or_write=n-same-cross-unknown, no_unknown_route=not unknown, notices=samples)


def checkpoints(data, timing, last, totals, streams):
    fields = b'parent slot edge checks empty held play invalid ready runs accepted late errors saturated'
    marks = rows(data, b'RX_CHECKPOINT', fields, 6, b' budget=1')
    parent = last['parent']
    for index, x in enumerate(marks):
        check((x['parent'],x['slot'],x['edge']) == (parent,index//3,index%3) and
              not (x['saturated'] or x['errors']) and
              x['checks'] == sum(x[k] for k in ('empty','held','play','invalid','ready')) and
              x['accepted']+x['late'] <= x['runs'] <= x['ready'], 'incomplete ingress edge')
    for i, stream in enumerate(streams):
        arm = marks[3*i:3*i+3]
        check(sum(x['accepted'] for x in arm) <= stream['push_accepted'] and
              sum(x['late'] for x in arm) <= stream['push_late'], 'ingress edge outside its START')
    keys = 'checks empty held play invalid ready runs accepted late errors saturated'.split()
    combined = [dict(parent=parent, **{k:marks[i][k]+marks[i+3][k] for k in keys}) for i in range(3)]
    before = combined[0]
    held, = rows(data,b'RESERVED_RX',b'parent due advanced late saturated',1,b' scope=held-passes-after-llcp')
    entry,after = timing['rx_entry'],timing['rx_after_llcp']
    check(all(x['selected'] and x['observation_pass'] for x in (entry,after)), 'entry or LLCP')
    e,a = entry['record'],after['record']
    check(all(x['parent'] == last['parent'] for x in (before,held,e,a)) and
          (a['generation'],a['epoch']) == (last['generation'],last['native_epoch']) and
          not (before['errors'] or before['saturated'] or held['saturated']) and
          before['accepted'] <= before['runs'] <= before['ready'] <= before['checks'] and
          e['checks'] == e['runs']+e['gated'] and a['runs']+sum(x['runs'] for x in combined) <= e['runs'] and
          sum(x['ready']-x['runs'] for x in (*combined,a)) <= e['gated'] and
          a['accepted']+sum(x['accepted'] for x in combined) <= totals['push_accepted'] and
          held['late'] <= held['advanced'] <= held['due'] <= a['checks']-a['ready'] and
          held['late'] <= totals['dispatch_late'] and held['advanced'] <= totals['dispatches'],
          'checkpoint ownership, saturation or population')
    return dict(before_public=before, after_public=combined[1], after_source=combined[2],
                records=marks, after_llcp=a, reserved_rx=held, entry=e)


def sink_split(data, formal, report, *, phase=False, auth=False, tail=False, old=False, gap_role=None):
    """Reuse the full TURN verifier even when the lifecycle reader returns early."""
    from turn_counts import turn
    fields = b'parent slot stream turn_due:2 held_due:2 rx_due:3 no_hint:3 early_play dispatch delivered late'
    split = rows(data,b'SINK_SPLIT',fields,2)
    order = re.findall(rb'^\[AUDIOPCM\] (TX_TURN|UPDATE_TURN|RX_FIRST_BARRIER|TAIL_PLAY|AUTH_PLAY|SINK_SPLIT|QUEUE_SLACK|RX_FIFO_WAIT|RX_FIFO_PHASE) ',data,re.M)
    fifo = [b'RX_FIFO_WAIT'] + ([b'RX_FIFO_PHASE']*2 if phase else [])
    segment = ([b'TAIL_PLAY'] if tail else []) + ([b'AUTH_PLAY'] if auth else []) + [b'SINK_SPLIT',b'QUEUE_SLACK']
    if old:
        segment.insert(0,b'UPDATE_TURN')
        fifo.insert(1,b'RX_FIRST_BARRIER')
    check(order == [b'TX_TURN']+segment*2+fifo*2,
          'misplaced SINK_SPLIT')
    times = formal['timing']['records']
    windows = []
    for i,(a,s) in enumerate(zip(formal['stopped_tx_reject_archive']['records'],times['CYCLE_SOURCE'],strict=True)):
        check(a['index'] == s['index'] == i and a['generation'] == s['generation'] and
              a['parent'] == report['parent'], 'source split identity')
        windows.append(dict(index=i,tx_generation=a['generation'],generated=s['generated'],
            accepted=a['accepted'],tx_expired=a['expired'],tx_other=a['rejected']-a['expired'],
            stale=a['stale'],select=a['select'],cancel_before_transport=s['generated']-a['attempts']))
    trace = turn(data,report['parent'],windows,require_edges=True)
    if old:
        report['old_turn'] = old_turn(data,report,trace['edges']['by_START'])
        if gap_role is not None:
            import turn_gap
            report['turn_gap'] = turn_gap.audit(data,report,trace,gap_role,formal['native']['deltas'])
    for i,(r,w) in enumerate(zip(split,trace['edges']['by_START'],strict=True)):
        tx = [w['before'],w['after']]
        rx = report['lifetime']['records'][3*i:3*i+3]
        c = times['CYCLE_RX'][i]
        d = formal['native']['deltas'][i]
        check(r['parent'] == report['parent'] and r['slot'] == w['index'] == c['index'] == i and
              r['stream'] == w['generation'] == c['generation'] == report['streams'][i]['stream'],
              'crossed SINK_SPLIT')
        check(all(a <= t['sink'] and b <= t['held'] for a,b,t in
                  zip(r['turn_due'],r['held_due'],tx,strict=True)), 'TURN due subset')
        # A missing target is in the not-yet-due PLAY guard, never in play_due.
        check(all(a+b <= p['play'] for a,b,p in zip(r['rx_due'],r['no_hint'],rx,strict=True)), 'RX play subset')
        # A successful consume may then recheck the fence and record another first decision.
        pre = tx[0]
        check(r['early_play'] <= min(c['consumed'],pre['checks']-pre['priority']-pre['control']-pre['empty']),
              'early consume outside pre-PUBLIC or sink')
        # One after-PUBLIC call can retire multiple slots. These are two independent change flags.
        check(max(r['delivered'],r['late']) <= r['dispatch'] <= rx[1]['checks'] and
              r['delivered'] <= d['dispatch_valid'] and r['late'] <= d['dispatch_late'], 'post-PUBLIC dispatch')
        r.update(turn_sink=[t['sink'] for t in tx],turn_held=[t['held'] for t in tx],
                 rx_play=[p['play'] for p in rx],pre_checks=pre['checks'],consumed=c['consumed'],
                 post_checks=rx[1]['checks'],dispatch_valid=d['dispatch_valid'],dispatch_late=d['dispatch_late'])
    return dict(version=1,streams=split,scope='By START. Due subsets of TURN sink/held and RX play. '
        'Early consumption can precede another decision. Delivered and late count calls, may overlap.')


def old_turn(data, report, edges):
    tx = rows(data,b'UPDATE_TURN',b'parent slot stream waiting eligible due bound published expired other',2)
    rx = rows(data,b'RX_FIRST_BARRIER',b'parent slot stream epoch n:6 late:6 edge:3 edge_late:3 '
              b'early past rest unknown pending span:4',2)
    for i,(s,w,r,t) in enumerate(zip(report['streams'],edges,rx,tx,strict=True)):
        check(all(s[k] == r[k] == t[k] for k in ('parent','slot','stream')) and
              s['epoch'] == r['epoch'], 'old axis identity')
        a = w['after']
        check(t['bound'] <= t['due'] <= t['eligible'] <= t['waiting'] <= a['checks'] and
              t['waiting']-t['eligible'] <= a['owner'] and
              t['bound'] == sum(t[k] for k in ('published','expired','other')) and
              all(t[k] <= a[k] for k in ('bound','published','expired','other')),
              'old axis issue or ticket closure')
        c = report['lifetime']['records'][3*i:3*i+3]
        check(sum(r['n']) == sum(r['edge']) <= s['n'] and
              sum(r['late']) == sum(r['edge_late']) == s['push_late'] - r['rest'] and
              r['early'] + r['past'] <= sum(r['late']) and
              all(x <= y for x,y in zip(r['late'],r['n'])) and
              all(x <= y <= z['play']+z['held'] for x,y,z in zip(r['edge_late'],r['edge'],c,strict=True)),
              'FIFO deferral outside dispatch or play decisions')
        span,covered,other,unclassified = r['span']
        check(not r['pending'] and not r['unknown'] and
              covered+other+unclassified == span <= s['n'] and covered+other <= s['push_late'],
              'missing head, unresolved identity or rejected-span accounting')
    return dict(version=1,tx=tx,rx=rx,full_acceptance=False,
                scope='First same-head barrier only. Rest = no matching barrier on late pushes. '
                      'Spans bracket rejected reads during FIFO wait, not execution costs.')


def auth_play(data, board, build, report):
    """D2c. Count guarded sink calls separately from TX ownership."""
    from pcm_restart_evidence import cycle_time_observation
    from rx_wake_drain_evidence import auth_cycles, source_after_auth_policy
    play = rows(data,b'AUTH_PLAY',b'parent slot stream checked consumed open',2)
    times = cycle_time_observation(data,2,receive_budget=True,semantics_version=2)
    t = board['timing']
    check(times['observation_pass'] and times['records'] == board['formal']['timing']['records'] and
          source_after_auth_policy(build) == 1, 'AUTH_PLAY missing STOP or claim policy')
    claims = auth_cycles(data,report['parent'],times['records']['CYCLE_TIME'],1)
    check(claims['observation_pass'] and claims == t['source_after_auth'] and
          t['checks']['selected_post_auth_claims'] is True, 'AUTH_PLAY claim evidence')
    for r,s,c,a in zip(play,report['sink_split']['streams'],times['records']['CYCLE_RX'],claims['cycles'],strict=True):
        q = a['record']
        check((r['parent'],r['slot'],r['stream']) == (s['parent'],s['slot'],s['stream']) ==
              (q['parent'],q['index'],q['generation']), 'crossed AUTH_PLAY')
        # Both early sites use consume_due with a nonzero generation. It
        # rejects missing PCM before zero-fill. A callback may close RX.
        check(r['open'] <= r['consumed'] <= r['checked'] <= q['ready'] and
              s['early_play']+r['consumed'] <= c['consumed'], 'AUTH_PLAY population')
        r.update(ready=q['ready'],taken=q['taken'],early_play=s['early_play'],
                 sink_pcm=c['consumed'],sink_zero=c['zero'])
    return dict(version=1,streams=play,full_acceptance=False,
                scope='Guarded after-auth calls, core OK and local RX still open. '
                      'Separate from pre-PUBLIC, TX taken, delivery and retirement.')


def tail_play(data, report):
    """An already delivered frame can be consumed by only one of three early sites."""
    play = rows(data,b'TAIL_PLAY',b'parent slot stream checked consumed open',2)
    for r,a in zip(play,report['auth_play']['streams'],strict=True):
        check(all(r[k] == a[k] for k in ('parent','slot','stream')), 'crossed TAIL_PLAY')
        check(r['open'] <= r['consumed'] <= r['checked'] and
              a['early_play']+a['consumed']+r['consumed'] <= a['sink_pcm'], 'TAIL_PLAY population')
    return dict(version=1,streams=play,full_acceptance=False,
                scope='Valid due consumption before ordinary rearm. '
                      'No claim of FIFO admission or saved latency from consumption alone.')


def fifo_phase(data, report, chain):
    """D2b. ACTIVE phases only. Each copy of all and adjacent names the whole START."""
    fields = b'parent slot stream epoch cross n:6 late:6 all:3 adjacent:3'
    counts = rows(data,b'RX_FIFO_PHASE',fields,4)
    streams = []
    for i,s in enumerate(report['streams']):
        pair = counts[2*i:2*i+2]
        a,b = pair
        check(a['all'] == b['all'] and a['adjacent'] == b['adjacent'], 'different phase copies')
        nonactive = s['push_late'] - sum(sum(r['late']) for r in pair)
        check(sum(a['all']) == s['push_late'] and s['push_late']+s['push_accepted'] <= s['n'] and
              0 <= nonactive <= s['queued_or_write']+s['unknown'], 'phase late population')
        for j,r in enumerate(pair):
            check(r['cross'] == j and all(r[k] == s[k] for k in ('parent','slot','stream','epoch')) and
                  sum(r['n']) == s['active'][j] and all(x <= y for x,y in zip(r['late'],r['n'])),
                  'phase slot, route or marker')
        # R1 saves late pushes only. Never allocate missing marker or deadline samples.
        left = [r['late'].copy() for r in pair]
        taken = a['all'].copy()
        outside = nonactive
        samples = (c for c in chain if c['record']['generation'] == s['stream'])
        for w,c in zip(s['notices'],samples,strict=True):
            if w['route_class'] in ('same','cross'):
                k = {0:0,22:1,9:2,13:3,5:4}.get(w['notify_stage'],5)
                left[w['route_class']=='cross'][k] -= 1
            else:
                outside -= 1
            r = c['record']
            # An existing held SDU can have a due time without a fresh projection.
            missing = not r['projected_us'] or not c['target_us']
            taken[2 if missing else int(r['dequeued_us'] < c['target_us'])] -= 1
        check(min(left[0]+left[1]+taken+[outside]) >= 0, 'saved late pushes exceed phase bins')
        # Adjacent can enter PLAY or READY. It cannot be play_due or a missing target.
        split = report['sink_split']['streams'][i]
        edges = report['lifetime']['records'][3*i:3*i+3]
        upper = [p['play']-d-h+p['ready'] for p,d,h in zip(edges,split['rx_due'],split['no_hint'],strict=True)]
        check(all(x <= y and (not x or s['push_accepted']) for x,y in zip(a['adjacent'],upper)),
              'adjacent outside checkpoint opportunities')
        streams.append(dict(parent=a['parent'],slot=i,stream=a['stream'],epoch=a['epoch'],all=a['all'],
            adjacent=a['adjacent'],late_outside_active=nonactive,
            routes=[dict(cross=r['cross'],n=r['n'],late=r['late']) for r in pair]))
    return dict(version=1,streams=streams,markers=['missing','periodic','public','flush','root_rx','other'],
                late_order=['at_take','after_take','no_target'],
                scope='All late admissions by START. ACTIVE by same or next post and token. '
                      'Adjacent counts hints per checkpoint, not distinct SDUs or accepted pushes.')


def audit(data, board, build, *, wake=None):
    """After pair_delivery.load. None for uninstrumented boots, never a quality verdict."""
    # source_contract checks the whole publisher tuple first. TURN reuses
    # WINDOW's channel. Do not mistake missing rows on a new build for legacy.
    channel = build['files']['source/platform/ws63_service_channel.c']['sha256']
    family = split_family(build)
    arms = queue_slack.strict_arms()
    phase = family in arms
    tail = phase and arms[family][2] == 'tailplay'
    auth = tail or (phase and arms[family][2] == 'authplay')
    rejoined = family == 'rejoin'
    check(rejoined == (b'TURN_REJOIN' in data), 'missing or unexpected TURN_REJOIN')
    gap = rejoined or family == 'rxgap'
    old = gap or family == 'oldturn'
    for k in (b'RX_CROSS',b'TURN_GAP',b'GAP_BARRIER'):
        check(gap == (k in data), 'missing or unexpected '+k.decode())
    check(gap or b'RX_PRIOR_' not in data, 'unexpected RX_PRIOR')
    for k in (b'UPDATE_TURN',b'RX_FIRST_BARRIER'):
        check(old == (k in data), 'missing or unexpected '+k.decode())
    check(tail == (b'TAIL_PLAY' in data), 'missing or unexpected TAIL_PLAY')
    check(auth == (b'AUTH_PLAY' in data), 'missing or unexpected AUTH_PLAY')
    check(phase == (b'RX_FIFO_PHASE' in data), 'missing or unexpected RX_FIFO_PHASE')
    check(bool(family) == (b'SINK_SPLIT' in data), 'missing or unexpected SINK_SPLIT')
    if channel != PRODUCER and not family:
        check(build['pcm_source_slack_version'] == 2 or
              (build['pcm_source_slack_version'] == 3 and channel in {p[0] for p in PRODUCERS}),
              'unreviewed channel')
        check(not any(k in data for k in (b'RX_FIFO_WAIT',b'RX_CHECKPOINT',b'R1_RX_NOTICE')),
              'unexpected producer')
        return None
    t,native = board['timing'],board['formal']['native']
    records = native['records']
    cycles,periods = records['CYCLE_NATIVE'],records['CYCLE_PERIODIC']
    check(build['pcm_source_slack_version'] == 3 and native['observation_pass'] and
          len(cycles) == len(periods) == len(native['deltas']) == 2 and
          cycles[0]['generation'] < cycles[1]['generation'], 'two retained STARTs required')
    last = cycles[-1]
    if wake is None:
        from service_timing_evidence import periodic_body_rx_wake_observation
        wake = periodic_body_rx_wake_observation(data, build, last['parent'], last['generation'],
                                                 last['native_epoch'], board['role'])
    saved = notices(data,build,t,wake,{a['generation']:a for a in cycles})
    check(t['retained_rx_chain']['native_archives'] == cycles and
          len(saved)+wake['omitted'] == wake['admission_late'] == periods[-1]['push_late'],
          'crossed admission archive')
    streams = []
    prior = {}
    for i,row in enumerate(rows(data,b'RX_FIFO_WAIT',FIFO,2)):
        a,c,d = cycles[i],periods[i],native['deltas'][i]
        check(i == row['slot'] == a['index'] == c['index'] and
              row['parent'] == a['parent'] == last['parent'] > 0 and
              row['stream'] == a['generation'] == c['generation'] > 0 and
              row['epoch'] == a['rx_epoch'] == i+1 and
              a['native_epoch'] == last['native_epoch'] and
              row['n']+row['err'] == d['push_attempts'] and
              all(0 <= d[k] == c[k]-prior.get(k,0) for k in
                  ('push_attempts','push_accepted','push_late','dispatch_late')),
              'FIFO slot, parent, stream, RX epoch or STOP delta')
        prior = c
        saved_here = [s for s in saved if s['generation'] == row['stream']]
        check(len(saved_here) <= d['push_late'], 'admission prefix exceeds late pushes')
        streams.append(dict(population(row,saved_here),push_attempts=d['push_attempts'],
                            push_accepted=d['push_accepted'],push_late=d['push_late'],
                            dispatch_late=d['dispatch_late'], admission_omitted=d['push_late']-len(saved_here),
                            stage_observed=sum(bool(s['notify_stage']) for s in saved_here)))
    out = dict(version=1,parent=last['parent'],streams=streams,limits_us=list(LIMITS),
                total=prior['push_attempts'],bins=[sum(x) for x in zip(*(s['bins'] for s in streams),strict=True)],
                admission_omitted=wake['omitted'],lifetime=checkpoints(data,t,last,periods[-1],streams),
                scope='Per-START push attempts. FIFO bins use enqueue_after to dequeue, lower edges inclusive. '
                      'Notices are saved late admissions only. Last Host marker, not a cause. '
                      'Checkpoints are lifetime owner calls, not delivered SDUs.',
                full_acceptance=False)
    if family:
        out['sink_split'] = sink_split(data,board['formal'],out,phase=phase,auth=auth,tail=tail,old=old,
                                      gap_role=board['role'] if gap else None)
        if old:
            check(board['role'] in (0,1) and (board['role'] or
                  all(t['eligible']==0 for t in out['old_turn']['tx'])), 'passive opportunity on G')
    if phase:
        out['fifo_phase'] = fifo_phase(data,out,t['retained_rx_chain']['rows'])
    if rejoined:
        import turn_gap
        out['rejoin'] = turn_gap.rejoin(data,out['turn_gap'])
    if gap:
        import rx_cross
        out['rx_cross'] = rx_cross.audit(data,out,build['pcm_host_stage_version'],
                                         t['retained_rx_chain']['rows'],wake=wake)
    if auth:
        out['auth_play'] = auth_play(data,board,build,out)
    if tail:
        out['tail_play'] = tail_play(data,out)
    return out
