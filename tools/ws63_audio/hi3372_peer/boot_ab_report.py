"""Recompute the two boot ledgers offline. Never open a serial, debug or IQ device."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import boot_ab_events as events
import coupler_fixed_levels as iq
from media_observe import need


def tabulate(rows, *, start):
    """Group local observation tuples, not inferred on-air failures."""
    tx = Counter()
    rx = Counter()
    misses = []
    for r in rows:
        if r['t_event'] < start:
            continue
        tag = r['t_rx_class'] or 'unobserved'
        ramp = r['g_index_if_fixed_offset']
        if ramp is not None:
            valid = r['t_callback_ramp'] is not None
            rx[tag,r['t_rxpd_raw_length'],valid] += 1
            if not valid:
                misses.append(dict(index=ramp, event=r['t_event'], tag=tag))
        if r['t_ticket'] is not None:
            edge = r['first_minus_deadline_ticks']
            first = 'unknown' if edge is None else ('before' if edge<0 else 'due_or_later')
            disposition = ('unknown' if r['g_consumed'] is None else
                           'missing' if r['g_psn'] is None else
                           'consumed' if r['g_consumed'] else 'callback_only')
            tx[tag,first,r['t_retire_delta'],r['pd10_mask'],disposition] += 1
    return dict(g_source_projection=[dict(rxpd_mask=k[0],raw_length=k[1],t_callback=k[2],count=n)
                                     for k,n in rx.items()],
                t_programmed=[dict(rxpd_mask=k[0],first_vs_deadline=k[1],retire_groups=k[2],
                                   txpd10_mask=k[3],g_result=k[4],count=n) for k,n in tx.items()],
                g_missing_if_fixed_offset=misses, source_positions=sum(rx.values()),
                programmed=sum(tx.values()))


def join(arm):
    rows = arm['events']
    g, t = arm['g_to_t'], arm['t_to_g']
    need(arm['score']==events.summarize(rows), 'score differs from raw event rows')
    need([r['t_ticket'] for r in rows if r['t_ticket'] is not None]==list(range(1,t['accepted']+1)),
         'T programming scope')
    need([r['t_ticket']-1 for r in rows if r['t_ticket'] is not None and
          r['g_consumed'] is not None and r['g_psn'] is None]==t['missing'], 'T missing identity')
    need(sum(r['g_psn'] is not None for r in rows)==t['callbacks'] and
         sum(r['g_consumed'] is True for r in rows)==t['consumed'], 'G receipts')
    covered = [r['g_index_if_fixed_offset'] for r in rows if r['g_index_if_fixed_offset'] is not None]
    need([r['t_callback_ramp'] for r in rows if r['t_callback_ramp'] is not None]==
         sorted(set(range(g['generated']))-set(g['missing'])), 'T callback content identity')
    other = sorted(set(g['missing'])-set(covered))
    extra = tabulate(rows,start=0)
    need([e['index'] for e in extra['g_missing_if_fixed_offset']]==
         sorted(set(g['missing'])-set(other)), 'G conditional gap ledger')
    return dict(all_events=extra, test_events=tabulate(rows,start=events.phase.SPLIT),
                unprojected_g_missing=other,
                scope='One local T epoch per arm. G positions without a callback use a fixed offset '
                      'hypothesis, never a verified transmit time. No per-zero attribution or radio verdict.')


def augmented(arm):
    """Return a view for human review. Never shift a sample after the E0..40 fit."""
    fit=arm['score']['transfer'][str(events.PERIOD)]
    for r in arm['events']:
        e=r['t_event']
        row=dict(r)
        row['test']=int(e>=events.phase.SPLIT)
        for key,delay in (('g',0),('t',events.phase.DELAY)):
            row[key+'_inside']=int(events.phase.inside(e,fit['origin_us'],events.PERIOD,delay)) if fit else None
        if r['t_ticket'] is not None:
            row['t_index']=r['t_ticket']-1
            row['t_retire_event']=e+r['t_retire_delta']
        else:
            row.update(t_index=None,t_retire_event=None)
        yield row


def emit(path, data):
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        f.write('\n')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for letter in ('a','b'):
        p.add_argument('--'+letter, nargs=2, metavar=('SHA256SUMS_HASH','PLAN_HASH'),required=True)
    p.add_argument('--levels',action='store_true',help='also read the two sealed IQ recordings with NumPy')
    p.add_argument('--out',type=Path,required=True,help='new directory under artifacts/ws63-audio')
    args=p.parse_args(argv)
    out=args.out.resolve()
    need(out.parent==events.phase.ROOT and not out.exists(), 'fresh direct output directory required')
    source = {}
    for trial,key in events.ARMS.items():
        seal,plan=getattr(args,key)
        summary=events.single(trial,seal,plan)
        source[key]=summary
    result=events.compare(source['a'],source['b'])
    result['joint']={k:join(v) for k,v in source.items()}
    out.mkdir(mode=0o700)
    emit(out/'comparison.json',result)
    for k,v in source.items():
        rows=list(augmented(v))
        with (out/(k+'.csv')).open('x',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    if args.levels:
        for name,k in events.ARMS.items():
            emit(out/(k+'-levels.json'),iq.fixed(name,*getattr(args,k)))
    print(json.dumps(dict(direction_totals={k:[v['g_to_t']['callbacks'],v['t_to_g']['callbacks']]
                          for k,v in source.items()}, overall=result['overall'],output=str(out))))


if __name__=='__main__':
    main()
