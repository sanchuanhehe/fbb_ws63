"""RQ01 closed second-START fault only. No I/O, operating permission, RF or lifecycle verdict."""
from collections import Counter

import same_member_review as review

q, need = review.qr, review.need
BINS = ('raw00', 'raw80', 'raw08', 'raw88')


def _coverage(raw, rx):
    """Position only retained codes. Histogram subtraction yields bounds, not event-by-event labels."""
    n, k = rx['descriptors'], rx['kept']
    q._one(raw,'RX_EVENT_TRACK',version=1,generation=1,handle=1,cookie=1,first=0,descriptors=n,
           kept=k,discontinuities=0,overflow=n-k)
    total = Counter(rx['errors'])
    ph = q._one(raw,'RX_PHASE',result=0,generation=1,event_step=1,group_ticks=80,descriptors=n,
                missing_done=0,saturated=0,errors=sum(total.values()))
    total.update(clean_zero=rx['clean_empty'], clean_nonzero=rx['clean_nonempty'])
    prefix = [rx['legend'][c] for c in rx['codes']]
    used = Counter(prefix)
    need(len(prefix)==k and sum(total.values())==n and used<=total, 'RXPD census')
    tail = total-used
    # Optional tightening only when the remaining error class is unique and every clean tail item is empty.
    # RX_PHASE.last counts from 1. Its event counts from 0. Neither depends on the packed-prefix length.
    pool = tail.copy()
    last = ph['last_event']
    errors = [c for c in tail if c not in ('clean_zero','clean_nonzero')]
    after = {}
    if len(errors)==1 and not tail['clean_nonzero']:
        need(k<=last<n and ph['last']==last+1 and ph['first']==ph['first_event']+1 and
             tail['clean_zero']>=n-last-1, 'contradictory last RX error')
        after = {last:errors[0], **{e:'clean_zero' for e in range(last+1,n)}}
        pool.subtract(after.values())
        need(min(pool.values())>=0 and sum(pool.values())==last-k,'RXPD suffix ledger')
    def span(lo,hi):
        need(0<=lo<=hi<=n, 'TX range outside T RX track')
        seen = Counter(prefix[lo:hi])
        fixed = Counter(c for e,c in after.items() if lo<=e<hi)
        covered = sum(seen.values())
        unplaced = hi-lo-covered-sum(fixed.values())
        need(0<=unplaced<=sum(pool.values()), 'RXPD range')
        # Independent minima/maxima; they cannot all occur at the same time.
        bounds = {}
        for c in total:
            known = seen[c]+fixed[c]
            bounds[c] = [known+max(0,unplaced-sum(pool.values())+pool[c]),known+min(unplaced,pool[c])]
        return dict(first=lo,end_exclusive=hi,retained=covered,prefix_counts=dict(seen),
                    unretained=hi-lo-covered,phase_constrained=dict(fixed),counts_min_max=bounds)
    return prefix, span, dict(descriptors=n,kept=k,unretained=n-k,total=dict(total),tail=dict(tail),
                              last_error_event=last if ph['errors'] else None,tail_tightened=bool(after))


def _window(i, gw, tw, receiver, rows, prefix, span, b):
    f, w = gw['fangge'], i+1
    need(gw['number']==w and gw['checks']['same_owner'] and gw['checks']['start_reply'] and
         (f['generation'],f['conn'],f['member'])==(b['g_generation'],b['g_connection'],b['g_handle'])
         and f['linked']==f['bound']==f['reply']==1, 'G owner or START')
    need(receiver==review.pair._g_rx(i,gw) and receiver['bitmap_counted'] and
         f['callbacks']==f['valid']==len(f['rx_indices']) and
         not any(f[k] for k in ('repeat','invalid','full','cancelled')), 'G offer ledger')
    dli, played = f['rx_dli_by_ramp'], f['sink_indices']
    received = dict(dli)
    need(len(dli)==len(received)==len(set(received.values())) and
         [a for a,_ in dli]==f['rx_indices']==sorted(received) and
         all(type(k) is int for k in played) and
         played==sorted(set(played)) and len(played)==f['consumed'] and set(played)<=set(received),
         'G DLI, callback or consumer ledger')
    count = len(rows)
    need(0<count==tw['tx']['submitted']==tw['source']['generated']<=300 and
         all(type(k) is int and 0<=k<count and type(p) is int and p==rows[k]['event'] for k,p in dli),
         'T source or G DLI outside same ramp/event')
    first,last = rows[0]['event'],rows[-1]['event']
    need([x['event'] for x in rows]==list(range(first,first+count)), 'noncontiguous local T events')
    details = []
    for index,x in enumerate(rows):
        event = x['event']
        bucket = BINS[((x['r8']>>7)&1) | ((x['r10']>>6)&2)]
        prior = rows[index-1] if index else None
        head = ('self' if x['pd']==x['head'] else 'prior_candidate'
                if prior and prior['pd']==x['head'] and prior['retire_event']>=event else 'unresolved')
        details.append(dict(index=index,ticket=x['ticket'],event=event,retire_event=x['retire_event'],
                      retire_delta=x['retire_delta'],head=head,r8=x['r8'],r10=x['r10'],flags=x['flags'],
                      bucket=bucket,g_dli=received.get(index),g_consumed=index in played,
                      t_rx_prefix=prefix[event] if event<len(prefix) else None))
    bins={}
    for name in BINS:
        group = [x for x in details if x['bucket']==name]
        bins[name] = dict(tickets=len(group),g_callbacks=sum(x['g_dli'] is not None for x in group),
                    g_consumed=sum(x['g_consumed'] for x in group),
                    retire_delta=dict(Counter(str(x['retire_delta']) for x in group)),
                    head=dict(Counter(x['head'] for x in group)))
    # G is on its own monotonic clock. This is the earliest eligible slot, not a logged return time.
    due = None
    lead=gw.get('rx_lead')
    if dli and played and played[0]==dli[0][0] and f['first_callback'] and lead and lead['complete']:
        due = f['first_callback']+60000
        end_due = due+(f['consumed']+f['zeros']-1)*10000
        need(0<=f['last_consume']-end_due<=f['peak_late_us'], 'inconsistent G consumption axis')
    return dict(window=w,t_source_generation=w,ramp_origin=0x8002+4*i,submitted=count,
          first_event=first,last_event=last,retired_unconfirmed=tw['tx']['unconfirmed'],
          g_callbacks=len(received),g_consumed=len(played),g_zeros=f['zeros'],
          g_icb_accounted=receiver['icb_accounted'],g_stop_recorded=gw['checks']['stop'],
          g_not_observed=count-len(received),g_callback_not_consumed=sorted(set(received)-set(played)),
          g_absent_except_raw88_events=[x['event'] for x in details if x['g_dli'] is None and x['bucket']!='raw88'],
          g_first_callback_us=f['first_callback'],g_first_eligible_us=due,
          g_first_consume_latest_possible_us=due+min(9999,f['peak_late_us']) if due else None,
          t_rx=span(first,last+1),bins=bins,tickets=details)


def reverse_ledger(joint, raw):
    """Pass the unmodified result.compare() mapping and its exact post-reset T bytes."""
    a=joint['association']
    need(type(raw) is bytes and a and not joint['review_errors'] and not joint['t']['quiet'] and
         all(a[k] for k in ('protected','b2_queue','t_install','labels')) and
         all(joint['binding'][k] for k in ('g_control_last','g_member_linked','g_paths_installed')),
         'missing binding or unexpected transaction')
    b=a['binding']
    q._one(raw,'OPEN_TIMING',generation=1,epoch=1,role=1,instant=b['instant'])
    t=review.t_windows(raw,b)
    receipt=joint['rq01_supplement']['t_silence']
    need(receipt and receipt['no_rx_us']==t['no_rx_us'] and
         receipt['t_sources']==[review.pair._t_source(i,t,w,True) for i,w in enumerate(t['windows'])],
         'source evidence does not match the fault report')
    rx=review.rx_summary(raw)
    need(joint['native_rx']==rx and t['retire_track']['complete'] and
         len(joint['windows'])==len(joint['g']['windows'])==2,'different T evidence')
    q._one(raw,'RX_IDENTITY_SCOPE',generation=1,seen=rx['clean_nonempty'],invalid=0,
           mapped=rx['clean_nonempty'],clock_errors=0,event_match=rx['clean_nonempty'],
           sed_match=rx['clean_nonempty'],saturated=0,origin=0)
    prefix,span,coverage=_coverage(raw,rx)
    windows=[]
    for i in (0,1):
        rows=[x for x in t['retire_track']['rows'] if x['generation']==i+1]
        windows.append(_window(i,joint['g']['windows'][i],t['windows'][i],
                       joint['windows'][i]['t_to_g']['receiver'],rows,prefix,span,b))
    p,r=windows
    need(p['last_event']<r['first_event'] and
         all(p['bins'][name]['tickets']+r['bins'][name]['tickets']==t['ledger']['tx'][name] for name in BINS),
         'crossed events or raw retirement census')
    return dict(windows=windows,coverage=coverage,
                no_new_t_load=span(p['last_event']+1,r['first_event']),
                scope='Authenticated joint and reset slice supplied by caller. Position by local ramp, ordered T ticket '
                      'and observed G DLI only. A missing DLI is not an RF loss verdict. Raw bins are +8/+10 bit 7. '
                      'No missing RXPD code is assigned from a TXPD flag. G time bounds are local only.')
