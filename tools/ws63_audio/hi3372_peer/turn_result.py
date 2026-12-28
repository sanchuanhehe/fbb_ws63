"""Replay the failed TURN observation. No acquisition, exit permission or RF verdict."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restart_turn as turn
import restart_slots_phase as phase
import turn_media

need = turn.need


def assemble(raw,short,t,native):
    """Same event checks as the original join. No normal-exit fallback or substitute bytes."""
    turn.ledger.fields(short,failed_window=True,reusable=False,normal_release=False,media_pass=False,
                       t_prefix=turn.sha256(raw).hexdigest())
    data=turn.decode(raw)
    events=data['events']
    instant=t['identity']['instant']
    need(0<=instant<=turn.MASK,'bad B2 instant')
    for row in events:
        tick=(instant+80*row['event'])&turn.MASK
        row.update(nominal_tick=tick,stats_minus_nominal_ticks=turn.relative_tick(row['stats_shifted_tick'],tick),
                   g_window=None,g_index=None,t_callback_index=None)
    axes=turn._native(raw,events,native,t)
    tx=t['retire_track']['rows']
    pd10=turn._pd10(raw,tx)
    tickets=turn._tickets(events,tx)
    for row,item in zip(tickets,[r for w in short['windows'] for r in w['tickets']],strict=True):
        turn.ledger.fields(item,ticket=row['ticket'],event=row['event'],retire_event=row['retire_event'])
        row.update(index=item['index'],head_relation=item['head'],g_dli=item['g_dli'],g_consumed=item['g_consumed'])
    return dict(data,tickets=tickets,tx_pd10=pd10,rx_axes=axes,instant=instant)


def source(tag):
    raw,short,t,native,hops=turn_media.review()
    meta={k:short[k] for k in ('trial','plan_sha256','t_sha256','t_prefix','g_sha256','rf',
                                'failed_window','media_pass','normal_release','reusable')}
    if tag=='ledger':
        return short
    full=assemble(raw,short,t,native)
    if tag=='turn':
        return dict(meta,**full)
    if tag=='report':
        return dict(meta,**report(full))
    need(tag=='phase','unknown replay input')
    rf=hops['centres_mhz']
    axis=[e['signature']==0x8001 for e in full['events']]
    fitted=phase.fit(axis,phase.boot._series(axis))
    # The pre-existing truncated ledger must yield the same training result.
    prefix=[native['legend'][i].startswith('0x8001/') for i in native['codes']]
    truncated=prefix+[None]*(len(axis)-len(prefix))
    need(phase.fit(truncated,phase.boot._series(truncated))==fitted,
         'first 41 training events changed')
    paired=[phase.segment(w,x,rf,fitted) for w,x in zip(short['windows'],t['windows'],strict=True)]
    return dict(meta,projected_mhz=rf,windows=paired,local_map=hops['mask'],map_checks=hops['checks'],
                ticket_check=phase.binding(full['tickets'],rf),fits=fitted,
                phase=phase.boot._series(axis),nonempty_errors=phase.boot._series(
                    [e['category']=='0x8008/324' for e in full['events']]),
                scope='0x8001 held-out after E40. 0x8008 separately fitted exploration. '
                      'B2 frequency projections and T return snapshots are not measured RF channels.')


def disposition(x):
    p=x['selected_predicate']
    delta=x['first_minus_deadline_ticks']
    need(type(x['mode']) is int and x['mode'] in (0,1) and type(delta) is int and
         (p is None or (type(p) is int and p in (0,1) and x['mode']==1 and delta<0)),
         'non-observable predicate')
    if p is not None:
        return 'early_true' if p else 'early_false'
    return 'due_no_predicate' if delta>=0 else 'early_not_visited'


def group(tickets):
    items=list(tickets)
    need(items,'no opportunities')
    def counts(field):
        return dict(sorted(Counter(str(x[field]) for x in items).items()))
    def limits(field):
        a=[x[field] for x in items]
        return [min(a),max(a)]
    return dict(n=len(items),g_callback=sum(r['g_dli'] is not None for r in items),
                g_consumed=sum(r['g_consumed'] for r in items),
                g_missing=[r['event'] for r in items if r['g_dli'] is None],
                head=counts('head_relation'),mode=counts('mode'),first_age=counts('first_age'),
                predicate=dict(Counter(map(disposition,items))),other_free=counts('other_free'),
                other_head=counts('other_head'),end=counts('end_code'),rx_from_10=counts('rx_from_10'),
                first_minus_due=limits('first_minus_deadline_ticks'),
                first_minus_stats=limits('first_minus_stats_ticks'),
                retire_minus_due=limits('retire_minus_deadline_ticks'),
                stats_phase=limits('stats_phase'),first_phase=limits('first_phase'))


def report(full):
    events,tickets=full['events'],full['tickets']
    need(len(tickets)==600 and [x['ticket'] for x in tickets]==list(range(1,601)) and
         [r['event'] for r in events]==list(range(len(events))),'TURN population')
    result=[]
    for i in (1,2):
        src=[e for e in events if e['g_window']==i]
        rows=[r for r in tickets if r['generation']==i]
        need(len(src)==len(rows)==300 and len({r['event'] for r in rows})==300,'window extent')
        classes=defaultdict(list)
        for r in rows:
            e=r['event']
            f=r['first_event']
            need(0<=e<=f<=r['retire_event']<len(events) and r['retire_event']-e==r['retire_delta'] in (0,1)
                 and (r['g_dli']==e or (r['g_dli'] is None and not r['g_consumed'])) and
                 events[e]['category']==r['category'],'shifted or mixed delivery')
            key=('cross' if r['retire_delta'] else 'same')+'/'+r['category']
            classes[key].append(dict(r,stats_phase=events[e]['stats_minus_nominal_ticks'],
                                     first_phase=turn.relative_tick(r['first_shifted_tick'],events[f]['nominal_tick'])))
        result.append(dict(number=i,g_source_event_interval=[src[0]['event'],src[-1]['event']+1],
                           rx=dict(Counter(r['category'] for r in src)),
                           tx={k:group(v) for k,v in sorted(classes.items())}))
    return dict(windows=result,events=len(events),population=dict(Counter(r['category'] for r in events)),
                scope='Only full linked evidence. G window assumes fixed T offsets. TX rows keyed by T program event. '
                      'First clock phase uses its actual observed event, not the source event. '
                      'All differences in local 125 us ticks. No timing calibration, RF or attribution.')


if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2 and
         sys.argv[1] in ('ledger','turn','phase','report'),'use python3 -IB with one replay section')
    print(json.dumps(source(sys.argv[1]),sort_keys=True,allow_nan=False,indent=2))
