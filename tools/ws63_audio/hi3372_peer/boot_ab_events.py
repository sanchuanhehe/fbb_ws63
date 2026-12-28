"""Offline 309 boot A/B accounting. A diagnostic, never a release or RF gate."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import bmic_exit
import duplex_events as duplex
import query_rx_map
import rx_phase_transfer as phase
import tx_flush_first
import tx_retire_track as retire
from media_observe import fields, need

V9 = 'hi3372-bmic-timing-20261228'
ARMS = {f'hi3372-boot-{k}-20261228':k for k in ('a','b')}
G_SIGNED = '37b3b44bf042a2d1f2be18b699c4a9a87e7664054220054d5a63a8a6c57ed623'
VERSION = 1
OWNER = dict(parent=1, epoch=1, source=1, handle=1)
N = 300
PERIOD = 102400
LAGS = (40,41,42)


def _spec():
    need(phase.sha(phase.SPEC) == phase.FROZEN and (phase.SPLIT,phase.DELAY,phase.STEP) == (41,1625,10000),
         'different frozen phase criteria')
    fields(json.loads(phase.read(phase.SPEC)), periods_us=list(phase.PERIODS),
           subwindows_us_inclusive=list(map(list,phase.BANDS)))


def _lag(axis, k, start):
    pairs = [(x,y) for x,y in zip(axis[start:],axis[start+k:]) if x is not None and y is not None]
    eligible = sum(x for x,_ in pairs)
    hits = sum(x and y for x,y in pairs)
    return dict(pairs=len(pairs), eligible=eligible, hits=hits,
                hit_rate=hits/eligible if eligible else None)


def _fit(axis, period):
    """Use original event numbers. Missing observations cannot become negatives."""
    if len(axis) <= phase.SPLIT or None in axis[:phase.SPLIT]:
        return None
    test = [e for e,x in enumerate(axis) if e >= phase.SPLIT and x is not None]
    if not test:
        return None
    if None not in axis:
        return phase.transfer(axis,period)
    errors, origins = phase.fit(axis[:phase.SPLIT],period)
    hits = {e for e in test if axis[e]}
    scores = [phase.score(test,hits,a,period) for a in origins]
    return dict(train_errors=errors,ties=len(origins),origin_us=origins[0],test=scores[0],
                tied_test_range={k:[min(s[k] for s in scores),max(s[k] for s in scores)] for k in scores[0]})


def _split(rows, role):
    """Derive ratios only from the eligible local population for this direction."""
    if role == 'g':
        valid = [r for r in rows if r['t_rx_class'] is not None]
        hits = sum(r['t_rx_class']=='0x8001' for r in valid)
        loaded = [r for r in valid if r['t_rxpd_raw_length']==324]
        window = [r for r in valid if r['g_index_if_fixed_offset'] is not None]
        callbacks = [r for r in window if r['t_callback_ramp'] is not None]
        return dict(events=len(rows), known_rx=len(valid), unknown_rx=len(rows)-len(valid),
                    hits_8001=hits if valid else None, rate_8001=hits/len(valid) if valid else None,
                    rxpd_324=len(loaded), clean_324=sum(r['t_rx_class']=='clean_nonzero' for r in loaded),
                    conditional_source_slots=len(window),
                    conditional_8001=sum(r['t_rx_class']=='0x8001' for r in window) if window else None,
                    t_callbacks=len(callbacks) if window else None,
                    missing_if_fixed_offset=len(window)-len(callbacks) if window else None)
    tx = [r for r in rows if r['t_ticket'] is not None]
    timed = [r for r in tx if r['first_clock_event'] is not None]
    cross = [r for r in tx if r['t_retire_delta'] > 0]
    received = [r for r in tx if r['g_psn'] is not None]
    observed = [r for r in tx if r['g_consumed'] is not None]
    def outcome(r):
        edge = r['first_minus_deadline_ticks']
        key = 'unknown' if edge is None else ('before' if edge<0 else 'due_or_later')
        key += '/cross' if r['t_retire_delta'] else '/same'
        return key+('/unknown' if r['g_consumed'] is None else
                    ('/callback' if r['g_psn'] is not None else '/missing'))
    def bins(key):
        return dict(sorted(Counter(str(r[key]) for r in timed).items()))
    return dict(events=len(rows),programmed=len(tx),first_clock=len(timed),first_unknown=len(tx)-len(timed),
                clock_return_callback=dict(Counter(outcome(r) for r in tx)),
                first_status=dict(Counter(r['first_status'] for r in tx)),
                first_before_due=sum(r['first_minus_deadline_ticks']<0 for r in timed) if timed else None,
                first_after_group=sum(r['first_clock_event']>r['t_event'] for r in timed) if timed else None,
                first_minus_deadline_ticks=bins('first_minus_deadline_ticks'),
                first_to_retire_ticks=bins('first_to_retire_ticks'), first_phase_ticks=bins('first_phase_ticks'),
                txpd10=dict(Counter(f"{r['pd10_mask']:03x}" for r in tx)),
                cross_group=len(cross) if tx else None, cross_group_rate=len(cross)/len(tx) if tx else None,
                cross_group_callbacks=sum(r['g_psn'] is not None for r in cross) if cross and
                    all(r['g_consumed'] is not None for r in cross) else None,
                unknown_g=len(tx)-len(observed),g_callbacks=len(received) if observed else None,
                missing=len(observed)-len(received) if observed else None,
                g_consumed=sum(r['g_consumed'] for r in received) if observed else None)


def _series(axis):
    return dict(frozen=phase.FROZEN,train=[0,40],test_start=phase.SPLIT, events=len(axis),
                unknown_rx=axis.count(None),transfer={str(p):_fit(axis,p) for p in phase.PERIODS},
                lag_all={str(k):_lag(axis,k,0) for k in LAGS},
                lag_test={str(k):_lag(axis,k,phase.SPLIT) for k in LAGS})


def summarize(rows):
    """Score one typed event ledger. The same frozen fit serves the two directional clocks."""
    _spec()
    need(rows and all(type(r['t_event']) is int and r['t_event']==i for i,r in enumerate(rows)),
         'original E0-based event index required')
    axis, tickets, ramps = [], [], []
    for r in rows:
        e, tag = r['t_event'], r['t_rx_class']
        n, ticket = r['t_rxpd_raw_length'], r['t_ticket']
        need((tag is None and n is None) or (type(n) is int and 0 <= n <= 2047 and
             (tag=='clean_zero' and n==0 or tag=='clean_nonzero' and n==324 or
              isinstance(tag,str) and tag.startswith('0x') and len(tag)==6 and
              0x8000 < int(tag,16) <= 0xffff and tag==hex(int(tag,16)))), 'unknown RXPD category')
        need(r['projected_mhz'] is None or type(r['projected_mhz']) is int and
             r['projected_mhz']-2402 in phase.RF and r['projected_mhz']%2==0, 'projected centre')
        axis.append(None if tag is None else tag=='0x8001')
        idx, callback = r['g_index_if_fixed_offset'],r['t_callback_ramp']
        if idx is not None:
            need(type(idx) is int and 0<=idx<N and (not ramps or e-idx==ramps[0]), 'shifted G source axis')
            ramps.append(e-idx)
        if callback is not None:
            need(type(callback) is int and callback==idx and tag=='clean_nonzero', 'unbound T callback')
        if ticket is None:
            need(all(r[k] is None for k in ('t_retire_delta','g_psn','g_consumed','first_clock_event',
                 'first_minus_deadline_ticks','first_to_retire_ticks','first_phase_ticks','pd10_mask','first_status')),
                 'orphan TX evidence')
            continue
        need(type(ticket) is int and ticket==len(tickets)+1 <= N and type(r['t_retire_delta']) is int
             and 0<=r['t_retire_delta']<len(rows)-e and type(r['pd10_mask']) is int and r['pd10_mask'] in (0,128,256,384)
             and (r['g_consumed'] is None or type(r['g_consumed']) is bool)
             and ((type(r['g_psn']) is int and r['g_psn']==e and r['g_consumed'] is not None)
             or (r['g_psn'] is None and not r['g_consumed'])), 'unbound TX event')
        tickets.append(ticket)
        values = [r[k] for k in ('first_clock_event','first_minus_deadline_ticks',
                  'first_to_retire_ticks','first_phase_ticks')]
        need((all(x is None for x in values) and r['first_status'] in tx_flush_first.UNKNOWN) or
             (r['first_status']=='observed' and all(type(x) is int for x in values) and
             e<=values[0]<=e+min(1,r['t_retire_delta']) and values[2]>=0), 'partial or crossed first clock')
    out = dict(_series(axis),all_g=_split(rows,'g'),all_t=_split(rows,'t'),test_only=None)
    fits = out['transfer']
    if fits[str(PERIOD)] is None:
        return out
    origin = fits[str(PERIOD)]['origin_us']
    by = {}
    for side,delay in (('g',0),('t',phase.DELAY)):
        for inside in (True,False):
            selected = [r for r in rows[phase.SPLIT:]
                        if phase.inside(r['t_event'],origin,PERIOD,delay)==inside]
            by[side+('_inside' if inside else '_outside')] = _split(selected,side)
    fields(fits[str(PERIOD)]['test'], tp=by['g_inside']['hits_8001'] or 0,
           fn=by['g_outside']['hits_8001'] or 0)
    out['test_only'] = by
    # Same-group sensitivity uses T's projected 2 MHz centre, never E310 coverage.
    ready = [dict(predicted_mhz=r['projected_mhz'], inside_t=phase.inside(r['t_event'],origin,PERIOD,phase.DELAY),
                  g_observed=r['g_psn'] is not None) for r in rows[phase.SPLIT:] if r['t_ticket'] is not None
             and r['t_retire_delta']==0 and r['g_consumed'] is not None and r['projected_mhz'] is not None]
    out['same_group_test'] = {f'{lo}..{hi}':phase.band(ready,lo,hi)
                              for lo,hi in ((2408,2414),(2404,2420))} if ready else None
    return out


def _totals(raw, g, tail, tx, t_rx):
    """Keep SUBMITTED, callbacks, consumed, zero fill and retirement on separate ledgers."""
    import query_restart as q
    terminal = bmic_exit.normal_t(raw)
    end = q._one(raw,'END',node=2,fault=0,duplicate=0,bad=0,submitted=N,received=len(t_rx))
    src = q._one(raw,'SOURCE_RUN',generation=1,parent=1,generated=N,first_index=0,last_index=N-1,clock_errors=0)
    q._one(raw,'REPORT_EMIT_END',parent=1,session=1,dropped=0)
    q._one(raw,'STATS',tx_used=0,rx_used=0,credits=2,rx_bytes=320*len(t_rx))
    q._one(raw,'RX_CUSTODY',offered=len(t_rx),freed=len(t_rx),copied=len(t_rx),quarantined=0,
           copy_retired=len(t_rx),borrowed=0,used=0,active_bindings=0)
    q._one(raw,'RX_PERIODIC_TOTAL',epochs=1,active=0,accepted=len(t_rx),delivered=len(t_rx),used=0)
    public = q._one(raw,'RX_PUBLIC',delivered=len(t_rx),consumed=end['consumed'],used=0)
    played = q._one(raw,'CONSUMPTION',consumed=end['consumed'],zero=end['zero'])
    stop = q._one(raw,'STOP_TAIL',generation=1,phase=2,policy=0,native_quiet=1,result=0)
    outcome = q._one(raw,'TX_OUTCOME')
    keys = ('completed','unconfirmed','failed','cancelled','expired')
    need(sum(outcome[k] for k in keys)==len(tx) and stop['eligible']==stop['consumed'] and
         played['verified']+played['unverified']==played['consumed'] and
         0<src['first_us']<=src['last_us']<=src['stop_observed_us'] and
         end['consumed']<=end['received'], 'unbalanced T endpoint')
    fields(g,generation=1,member=162,generated=N,accepted=N,tx_indices=list(range(N)),invalid=0,repeat=0,
           initial_credit=16,stop_credit=16,final_credit=16,balanced=True,stopped=1,retired=1,fault=0)
    fields(tail,set=8,slot=0,member_handle=g['member'],generation=1,raw_total=N,conflict=0)
    for key,pending in (('before',1),('after',0),('down',0)):
        fields(tail['samples'][key],credit=16-pending,pending=pending)
    fields(g,callbacks=len(g['rx_indices']),valid=len(g['rx_indices']),consumed=len(g['sink_indices']))
    need(g['rx_indices']==sorted(set(g['rx_indices'])) and g['sink_indices']==sorted(set(g['sink_indices']))
         and set(g['sink_indices'])<=set(g['rx_indices'])<=set(range(N)) and
         g['rx_dli_by_ramp']==[[i,tx[i]['event']] for i in g['rx_indices']] and
         g['generation_span_us']==g['last_generated']-g['first_generated'] and
         g['source_elapsed_us']==g['source_end']-g['source_begin'], 'unbound G timeline')
    def counts(indices, consumed, zero, cancelled, span, elapsed):
        received = len(indices)
        return dict(generated=N, accepted=N, source_span_us=span, source_elapsed_us=elapsed,
                    callbacks=received, callback_bytes=320*received, consumed=consumed, consumed_bytes=320*consumed,
                    callback_not_consumed=received-consumed, zero=zero, cancelled=cancelled,
                    missing=sorted(set(range(N))-set(indices)), callback_fraction=received/N,
                    consumed_fraction=consumed/N, on_time_fraction=None, below_999_upper_bound=received*1000<999*N)
    forward = counts(t_rx.values(),end['consumed'],end['zero'],public['cancel_before']+public['cancel_after'],
                     g['generation_span_us'],g['source_elapsed_us'])
    forward.update(unfilled_source_slots=N-end['consumed']-end['zero'],expired=played['expired'],
                   verified=played['verified'],unverified=played['unverified'],drained=stop['consumed'])
    reverse = counts(g['rx_indices'],g['consumed'],g['zeros'],g['cancelled'],src['last_us']-src['first_us'],
                     src['stop_observed_us']-src['first_us'])
    reverse.update(late=g['late'],peak_late_us=g['peak_late_us'],retirement={k:outcome[k] for k in keys},
                   callback_not_consumed_indices=sorted(set(g['rx_indices'])-set(g['sink_indices'])))
    closure = dict(t_normal_lines=terminal,t_credit=2,t_collected=len(tx),g_credit=g['final_credit'],
                   g_returns=tail['raw_total'],g_stopped=g['stopped'],g_retired=g['retired'],
                   t_stop_tail=dict(stop))
    return forward,reverse,closure


def _event_rows(raw, mapped, g, classes, t_rx, tx):
    """T program and retirement clocks remain local. The G source offset is conditional."""
    fields(mapped['identity'], parent=1,child=1,handle=1,role=1,installation=1)
    fields(mapped,group_ticks=80,map_fault=0,events=len(classes))
    track = mapped['event_track']
    preds = mapped['channel_diagnostics']['predictions']
    hits = phase.spacing.projection_hits(track,preds)
    need(len(preds)==len(classes) and hits=={e for e,x in enumerate(classes) if x[0]=='0x8001'},
         'RXPD and 2 MHz event axis differ')
    offsets = {e-i for e,i in t_rx.items()}
    need(len(offsets)<=1 and len(set(t_rx.values()))==len(t_rx) and set(t_rx.values())<=set(range(N))
         and all(0<=e<len(classes) and classes[e]==('clean_nonzero',324) for e in t_rx),
         'ambiguous T callback basis')
    origin = next(iter(offsets),None)
    by = {r['event']:r for r in tx}
    need(len(by)==len(tx)==N and [r['event'] for r in tx]==sorted(by)
         and all(0<=t['event']<=t['retire_event']<len(classes) and t['flags']==255 for t in tx),
         'incomplete T trajectory')
    first = tx_flush_first.decode_first(raw,dict(scope=OWNER,rows=tx))
    groups = retire.clock_groups(tx,track,mapped['anchor'],80)
    clock = {r['event']:r['relative'] for r in groups['groups']}
    registered = {psn:i for i,psn in g['rx_dli_by_ramp']}
    consumed = set(g['sink_indices'])
    need(set(registered)<=set(by), 'G callback outside T programming')
    result = []
    for e,(tag,length) in enumerate(classes):
        t = by.get(e)
        x = first['by_ticket'][t['ticket']] if t else None
        phase_tick = (retire.relative_tick(x['first_adjusted'],mapped['anchor']+80*e)
                      if x and x['status']=='observed' else None)
        rf = preds[e]['t_2mhz_rf']
        need(0<rf<78 and rf in phase.RF and rf%2==0, 'invalid projected centre')
        result.append(dict(t_event=e,projected_mhz=2402+rf,t_rx_class=tag,t_rxpd_raw_length=length,
            g_index_if_fixed_offset=e-origin if origin is not None and 0<=e-origin<N else None,
            t_callback_ramp=t_rx.get(e),t_ticket=t and t['ticket'],t_retire_delta=t and t['retire_delta'],
            g_psn=e if e in registered else None,g_consumed=(t['ticket']-1 in consumed) if t else None,
            pd10_mask=(t['r10']&384) if t else None,t_pd=t and t['pd'],t_head=t and t['head'],
            t_retire_phase_ticks=clock[t['retire_event']] if t else None,
            first_status=x and x['status'], first_clock_event=x and x['first_event'],first_phase_ticks=phase_tick,
            first_minus_deadline_ticks=x and x['first_minus_deadline_ticks'],
            first_to_retire_ticks=x and x['first_to_retire_ticks']))
    return result


def _report(raw, identity, g, tail, mapped, classes, t_rx, tx):
    forward,reverse,closure = _totals(raw,g,tail,tx,t_rx)
    rows = _event_rows(raw,mapped,g,classes,t_rx,tx)
    score = summarize(rows)
    if identity['trial'] != V9:
        import coupler_fixed_levels as local
        local.check_masks(raw,OWNER,tx)
    failure = any(d['below_999_upper_bound'] for d in (forward,reverse))
    return dict(version=VERSION,identity=identity,overall='FAIL' if failure else 'UNASSESSED',
                performance_eligible=False,rf_assessed=False,calibrated_delay_us=None,
                g_to_t=forward,t_to_g=reverse,closure=closure,events=rows,score=score,
                scope='Local receiver events and confirmed endpoint records. Programmed TX and inferred G '
                      'source slots do not prove transmission. Rejected RXPD length can be stale. '
                      'Zero fill has no event identity. '
                      'These windows cannot certify latency, long-term reliability or causality.')


def _identity(p, pins, raw):
    trial = p['ws63_trial']
    need(trial in ARMS or trial==V9, 'unsupported boot trial')
    need(set(pins)=={'seal','plan_sha256','uart_sha256','t_receipt_sha256','g_receipt_sha256'},
         'unexpected identity fields')
    for key in pins:
        value = pins[key]
        need(type(value) is str and len(value)==64 and all(c in '0123456789abcdef' for c in value),
             'missing trial binding')
    need(all(type(p[k]) is str and len(p[k])==64 and all(c in '0123456789abcdef' for c in p[k])
             for k in ('ws63_signed','readback_309_expected')), 'missing T firmware identity')
    fields(pins,uart_sha256=sha256(raw).hexdigest())
    fields(p,hi3372_trial=trial,signed=G_SIGNED,role_order='FangGe G / WS63 23121309 T',
           rounds=1,retry=0,pcm_bytes=320,interval_us=10000,receive_first_us=400000,
           vendor_flush_first_version=1,vendor_tx_retire_version=1,performance_eligible=False)
    if trial != V9:
        fields(p,boot_arm=ARMS[trial],sle_only_boot_version=0 if ARMS[trial]=='a' else 2)
        need(len(p['pair_sha256'])==64 and p['pair_sha256']!=pins['plan_sha256'] and all(
             c in '0123456789abcdef' for c in p['pair_sha256']), 'missing deployment pair')
    else:
        fields(pins,seal=duplex.TIMING_SEAL,plan_sha256=V9_PLAN,uart_sha256=V9_UART)
    return dict(trial=trial,arm=ARMS.get(trial,'historical'),pair_sha256=p.get('pair_sha256'),
                g_signed=p['signed'],t_signed=p['ws63_signed'],
                t_readback=p['readback_309_expected'],**pins)


def from_pair(raw, body, mapped, *, plan, pins):
    """Use a verified reset slice and its own typed layers. Caller independently pins the two receipts."""
    identity = _identity(plan,pins,raw)
    fields(body,trial=identity['trial'],plan_sha256=pins['plan_sha256'],window_verified=True,
           t_receipt_sha256=pins['t_receipt_sha256'],g_receipt_sha256=pins['g_receipt_sha256'],
           normal_release=True,performance_eligible=False,same_boot_reuse=False)
    need(not body['errors'] and not body['peer_errors'], 'layer decode errors')
    fields(body['fangge_checks'],open_member=True,dual_path=True,same_member=True,start_reply=True,
           reverse_start=True,stop=True,retired=True,member_credit=True,suite_both_ac2=True)
    fields(body['ws63_checks'],generated=True,accepted=True,pools=True,rxpd=True)
    need(mapped==duplex.replay_window(raw,plan), 'different reset event map')
    classes = duplex.descriptor_axis(mapped['event_track'],body['t_packets']['rx']['rows'])
    trace = query_rx_map.join(raw,body,mapped,classes)
    need(trace['unknown'] is None and trace['event_ramp'] is not None, 'unbound T callback map')
    tx = retire.decode(raw,OWNER,N)
    ledger = duplex.one(body['ws63'],'TX_LEDGER')
    import query_restart as q
    fields(ledger,**q._one(raw,'TX_LEDGER'))
    first = [dict(ticket=x['ticket'],event=x['event'],pd=x['descriptor']['pd'],head=x['installed']['head'],
                  retire_delta=x['retire_delta'],words=x['words']) for x in body['tx_selection']['samples']]
    need(retire.reconcile(tx,first,ledger,tx[0]['event'],tx[-1]['event']),'unbound first TX samples')
    for r,p in zip(tx,body['t_packets']['tx']['rows'],strict=True):
        fields(p,event=r['event'],offset=r['pd'],length=324,valid=True)
    return _report(raw,identity,body['fangge'],body['credit_tail'],mapped,classes,dict(trace['event_ramp']),tx)


def _inputs(trial, seal, plan_sha):
    import coupler_fixed_levels as local
    need(trial in ARMS,'only A or B')
    a = local.Selected(trial,seal,plan_sha)
    p = a.row('plan.json')
    local.profile(p,trial)
    obs = a.row('observe/result.json')
    raw = local.media.active_uart(a.file('observe/23121309.uart.bin').read_bytes(),obs,
                                  a.row('observe/announce-request.json'))
    g = a.row('observed-3372/result.json')
    fields(obs,serial='23121309',image=p['ws63_signed'],package_sha256=p['ws63_package'],
           readback_sha256=p['readback_309_expected'])
    fields(g,trial=trial,plan_sha256=plan_sha,signed=p['signed'],t_window_sha256=a.index['observe/result.json'],
           t_signed_sha256=p['ws63_signed'],t_flash_sha256=p['readback_309_expected'])
    pins = dict(seal=seal,plan_sha256=plan_sha,uart_sha256=sha256(raw).hexdigest(),
                t_receipt_sha256=a.index['observe/result.json'],g_receipt_sha256=a.index['observed-3372/result.json'])
    return a,p,g,raw,pins,_identity(p,pins,raw)


def t_observation(trial, seal, plan_sha):
    """Independent T-only timing if full closure/callback reconciliation is unavailable."""
    import coupler_fixed_levels as local
    a,p,g,raw,_,identity = _inputs(trial,seal,plan_sha)
    local.readback(a,p,g)
    _spec()
    mapped = duplex.replay_window(raw,p)
    fields(mapped['identity'],parent=1,child=1,role=1,installation=1,handle=1)
    track = mapped['event_track']
    fields(track,first=0,cookie=1)
    k,n = len(track['codes']),mapped['events']
    need(0<k<=min(n,384),'unknown RX trace extent')
    hit = phase.spacing.projection_hits(track,mapped['channel_diagnostics']['predictions'][:k])
    axis = [e in hit for e in range(k)] + [None]*(n-k)
    result = _series(axis)
    return dict(identity=identity,score=result,observed_t_8001=len(hit),map_fault=mapped['map_fault'],
                overall='UNASSESSED',performance_eligible=False,rf_assessed=False,
                scope='T local RX event history only. Peer, loaded opportunities and cleanup unassessed.')


def single(trial, seal, plan_sha, *, layers=None):
    """Selected raw receipts only. Do not call any ADC, device, inventory or command-line stage."""
    import coupler_fixed_levels as local
    a,p,g,raw,pins,identity = _inputs(trial,seal,plan_sha)
    _,table,records,data = local.local(a,p)
    def fetch(name):
        need(name in local.SNAPSHOTS,'unexpected snapshot')
        return a.file('observed-3372/'+name+'.bin',g[name+'_sha256']).read_bytes()
    pair = local.media.cdc.media.paired_media(fetch,raw)[0]
    fields(pair,normal_release=True)
    mapped = duplex.replay_window(raw,p)
    classes = [(r['t_kind'],r['t_rxpd_length']) for r in table]
    callbacks = {r['event']:r['t_callback_ramp'] for r in table if r['t_callback_ramp'] is not None}
    tx = retire.decode(raw,OWNER,N)
    need(len(tx)==len(records)==data['tickets'] and len(callbacks)==data['t_callbacks'], 'local coverage')
    result = _report(raw,identity,pair['fangge']['endpoint'],pair['fangge']['tail'],mapped,classes,callbacks,tx)
    if layers is not None:
        need(result==from_pair(raw,layers,mapped,plan=p,pins=pins), 'layers disagree with original snapshots')
    return result


V9_PLAN = 'd2475fca06f3e795b6a6a958bd35274f6230780ff5db1d235d3644d192fc2b2e'
V9_UART = 'd98a6b6cef9e31201442d892c718cfc395c3d8d7cd0a254a7cafc24bf978eb5a'
V9_LAYERS = 'b699e3f35b43b25c70e19ad9289db6b2f9b97794d9dd91691dea987a61aafc07'


def v9():
    """Historical only. Rebuild the typed data and require every original CSV field to agree."""
    root = phase.ROOT/V9
    output = phase.ROOT/'hi3372-bmic-timing-result-20261228'
    def read(path,digest):
        data = phase.read(path)
        need(sha256(data).hexdigest()==digest,'different '+path.name)
        return data
    index = dict((n.removeprefix('./'),h) for h,n in
                 (line.split('  ',1) for line in read(root/'SHA256SUMS',duplex.TIMING_SEAL).decode().splitlines()))
    p = json.loads(read(root/'plan.json',V9_PLAN))
    raw = read(root/'observe/23121309.uart.bin',V9_UART)
    receipt = json.loads(read(root/'observe/result.json',index['observe/result.json']))
    fields(receipt,uart_sha256=V9_UART,serial='23121309',boot_count=1)
    fields(receipt['reset_boundary'],offset=0)
    body = json.loads(read(output/'layers.json',V9_LAYERS))
    mapped = duplex.replay_window(raw,p)
    pins = dict(seal=duplex.TIMING_SEAL,plan_sha256=V9_PLAN,uart_sha256=V9_UART,
                t_receipt_sha256=index['observe/result.json'],g_receipt_sha256=index['observed-3372/result.json'])
    result = from_pair(raw,body,mapped,plan=p,pins=pins)
    _, historical = duplex.summarize(raw,body,mapped,timing=True)
    expected = csv.DictReader(read(output/'events.csv',phase.SINGLES[1][4]).decode('ascii').splitlines())
    for row, old, item in zip(result['events'],historical,expected,strict=True):
        need(item=={k:'' if v is None else str(v) for k,v in old.items()},'historical data changed')
        fields(row,**{k:v for k,v in old.items() if k in row})
    return result


def compare(a,b):
    """Raw per-arm differences only. Same G, distinct T builds and independent observations."""
    for key,report in zip(('a','b'),(a,b),strict=True):
        fields(report,version=VERSION,performance_eligible=False,rf_assessed=False)
        fields(report['identity'],arm=key,trial=f'hi3372-boot-{key}-20261228',g_signed=G_SIGNED)
        need(report['score']==summarize(report['events']), 'altered score or event assignments')
    need(a['identity']['pair_sha256']==b['identity']['pair_sha256'] and
         len(a['identity']['pair_sha256'])==64,'different deployment pair')
    need(all(a['identity'][k]!=b['identity'][k] for k in
             ('t_signed','t_readback','seal','plan_sha256','uart_sha256','t_receipt_sha256','g_receipt_sha256')),
         'duplicate A/B identity')
    def pair(x,y):
        return dict(a=x,b=y,b_minus_a=None if x is None or y is None else y-x)
    changes = {}
    for side in ('g_to_t','t_to_g'):
        changes[side] = {k:pair(a[side][k],b[side][k]) for k in
                         ('generated','accepted','callbacks','callback_fraction','consumed','consumed_fraction',
                          'zero','cancelled','callback_not_consumed','source_span_us','source_elapsed_us')}
        changes[side]['missing'] = pair(len(a[side]['missing']),len(b[side]['missing']))
    for scope in ('lag_all','lag_test'):
        changes[scope] = {str(k):pair(*(x['score'][scope][str(k)]['hit_rate'] for x in (a,b))) for k in LAGS}
    sa, sb = a['score']['test_only'], b['score']['test_only']
    by_phase = {}
    if sa is not None and sb is not None:
        for side in sa:
            by_phase[side] = {k:pair(v,sb[side][k]) for k,v in sa[side].items() if not isinstance(v,dict)}
    return dict(a=a,b=b,changes=changes,test_only_changes=by_phase or None,performance_eligible=False,
                overall='FAIL' if any(x['overall']=='FAIL' for x in (a,b)) else 'UNASSESSED',
                scope='No randomized comparison, task audit, source attribution or RF verification.')


if __name__ == '__main__':
    print(json.dumps(v9(),sort_keys=True,indent=2,allow_nan=False))
