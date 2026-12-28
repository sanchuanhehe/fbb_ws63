"""Closed PH01 T-only review. Keep the strict track failure and the final paused return."""
from collections import Counter
from functools import reduce
from hashlib import sha256
import json
from operator import or_
from pathlib import Path
import re
import sys

TOOLS=Path.cwd()/'tools/ws63_audio'
sys.path[:0]=[str(TOOLS/'hi3372_peer'),str(TOOLS)]
import ft2_p0_join as prior
import ft2_p0_media as m
from ft2_p0_media import q,turn,need,fields
from tx_retire_track import WORD,MARK

TRIAL=prior.P0.with_name('hi3372-ft2-phase-20261228')
FROZEN=TRIAL.with_name('hi3372-ft2-phase-design-20261228')/'frozen-review.json'
FROZEN_SHA='5eca04e50a8a99ed42cd1313cea37265cef6a5a7839178379f7d43e890993b1b'
PLAN='70f32cea5995044f37357ce63454a52c25410c57bf0b7b2a00c1e79b88df23b2'
UART='c6e213c2b560ad92683b1dcf2baf4cd055f9ef11e1a626a7141d6ce27c2c87c6'
ERROR='incomplete TX row identity, event or raw status'


def raw_t():
    return prior.pinned(TRIAL/'observe/23121309.uart.bin',UART)


def trace(raw,t,events):
    """Literal v2 frames, cross-checked without calling any row a successful air TX."""
    tx=t['ledger']['tx']
    n=tx['collected']
    cut=t['windows'][0]['tx']['submitted']
    fields(tx,submitted=n,programmed=n,returned=n,free=2,queued=0,inflight=0,done=0)
    fields(t['ledger']['outcomes'],unconfirmed=n,cancelled=0,failed=0,completed=0,expired=0)
    head=q._one(raw,'TX_RETIRE_TRACK',version=2,parent=1,epoch=1,handle=1,count=n,capacity=600,
                overflow=0,words=12,first_source=1,first_count=cut,second_source=2,identity_errors=0)
    lines=[s for s in raw.splitlines(keepends=True) if MARK in s]
    need(0<cut<n<=600 and len(lines)==raw.count(MARK)==1+(n+2)//3 and
         lines[0]==raw[head.at:head.stop],'track framing')
    rows=[]
    for line in lines[1:]:
        block=re.fullmatch(rb'\[AUDIOPCM\] TX_RETIRE_BLOCK offset=(0|[1-9][0-9]{0,2}) data=([0-9a-f]{48,144})\r?\n',line)
        need(block and int(block[1])==len(rows) and len(block[2])==48*min(3,n-len(rows)) and
             head.at<raw.index(line)<tx.at,'track offset or extent')
        for number,e,z,pd,h,w8,w10,flags,tick,deadline in WORD.iter_unpack(bytes.fromhex(block[2].decode())):
            need(number==len(rows)+1 and 0<=e<=z<len(events) and z-e<=1 and tick<1<<30 and
                 pd and h and (not rows or rows[-1]['event']<e) and events[e]['walk'] and
                 events[e]['walk']['ticket']==number,'ticket, event, descriptor or clock')
            rows.append(dict(ticket=number,generation=1 if number<=cut else 2,event=e,retire_event=z,
                        retire_delta=z-e,pd=pd,head=h,r8=w8,r10=w10,flags=flags,adjusted=tick,
                        deadline=deadline,track_row_valid=flags<=255 and flags&0x77==0x77,
                        t_rx=events[e]['category']))
    need([r['event'] for r in rows]==[a['event'] for a in events if a['walk']] and len(rows)==n,
         'different TURN ticket population')
    counts=Counter((r['r8']>>7&1)|(r['r10']>>6&2) for r in rows)
    fields(tx,last8=rows[-1]['r8'],last10=rows[-1]['r10'],
           **{name:counts[k] for k,name in enumerate(turn.retire.BINS)})
    turn._pd10(raw,rows)
    q._one(raw,'TX_COUNTER_SCOPE',generation=1,groups=n,quota_waits=0,faults=0,new_packets=1,
           wire_base=rows[-1]['event'],descriptor_base=rows[-1]['event']+1)
    q._one(raw,'TX_PHY',version=1,generation=1,applied=n,faults=0,before=2,after=10,
           scope='owned-construction-not-RF')
    # The raw-source counters increment only under raw_valid. The sole row
    # missing 0x02 is still UNCONFIRMED, so a nonzero context is required.
    q._one(raw,'TX_RAW_SCOPE',generation=1,returned=n,overflow=0)
    sources=q._rows(raw,'TX_RAW_SOURCE',2)
    need([r['flags'] for r in rows]==[255]*(n-1)+[253] and not rows[-1]['track_row_valid'],
         'different incomplete track, do not generalize')
    for i,(src,group) in enumerate(zip(sources,(rows[:-1],rows[-1:]),strict=True)):
        fields(src,slot=i,context=i,samples=len(group),pc=sources[0]['pc'],
               b13_00=len(group),b13_01=0,b13_10=0,b13_11=0,
               or8=reduce(or_,(r['r8'] for r in group)),or10=reduce(or_,(r['r10'] for r in group)))
        for r in group:r['paused_return']=bool(i)
    # Validate only the closed prefix with the existing TURN predicate.
    # The final ticket is recorded separately, never passed as a normal return.
    first_bad=rows[-1]['event']
    need(len(turn._tickets(events[:first_bad],rows[:-1]))==n-1,'prefix audit')
    return rows


def classes(events):
    return dict(Counter((e['category'] if e['signature']==0x8000 else hex(e['signature'])) for e in events))


def window(w,rows,events):
    s,rx,tx,b=w['source'],w['rx'],w['tx'],w['map']
    chosen=[t for t in rows if t['generation']==w['generation']]
    n=len(chosen)
    fields(tx,submitted=n,unconfirmed=n,rejected=0,skipped=0,credits=2,tx_used=0)
    fields(s,generated=n,clock_errors=0)
    fields(rx,received=len(b['t_indices']),valid_consumed=len(b['t_indices']),bad_rx=0,bad_consume=0)
    fields(w['tail'],native_quiet=1,result=0)
    need(n and [t['event'] for t in chosen]==list(range(chosen[0]['event'],chosen[0]['event']+n)),
         'T program interval')
    lo=b['sequence_base']
    fields(b['row'],changes=0,outside=0,dup=0,reorder=0,rx=rx['received'])
    if lo is not None:
        need(0<=lo<=len(events)-300 and
             [i for i in range(300) if events[lo+i]['category']=='clean_nonzero']==b['t_indices']
             and b['t_seq_by_ramp']==[[i,lo+i] for i in b['t_indices']],'T conditional axis')
    else:
        need(not b['t_indices'] and b['t_seq_by_ramp'] is None and not rx['received'],'unbound RX')
    return dict(generation=w['generation'],generated=n,not_generated=300-n,stop_kind=s['stop_kind'],
                source_us=s['stop_observed_us']-s['origin_us'],first_last_us=w['actual_source_span_us'],
                first_program=chosen[0]['event'],last_program=chosen[-1]['event'],
                program_rx=classes([events[t['event']] for t in chosen]),
                cross=sum(t['retire_delta'] for t in chosen),
                strict_cross=sum(t['retire_delta'] for t in chosen if t['track_row_valid']),
                t_rx_base=lo,conditional_rx=classes(events[lo:lo+300]) if lo is not None else None,
                t_callback=rx['received'],t_consumed=rx['valid_consumed'],t_zero=rx['zero'],
                conditional_absent=[i for i in range(300) if i not in b['t_indices']] if lo is not None else None,
                bad=rx['bad_rx']+rx['bad_consume'],samples=len(w['samples']),consume_indices=None)


def tally(raw,*,detail=False):
    """Only PH01 and sealed P0. No board, G callback, authorization or recovery decision."""
    need(type(raw) is bytes and sha256(raw).hexdigest()==UART,'PH01 UART')
    original=json.loads(prior.pinned(FROZEN,FROZEN_SHA))
    fields(original,trial=TRIAL.name,plan_sha256=PLAN,t_slice_sha256=UART,reusable=False,rf=None)
    doc=json.loads(prior.pinned(TRIAL/'plan.json',PLAN))
    old=json.loads(prior.pinned(prior.P0/'plan.json',prior.PLAN))
    fields(doc,ws63_serial='23121309',pcm_bytes=320,interval_us=10000,nominal_frames=[300,300],
           **{k:old[k] for k in ('ws63_elf','t_signed_sha256','t_flash_sha256','vendor_ft2_profile')})
    t=q.read_t(raw)
    fields(t,quiet=True,errors=[],exit_error=None,track_error=ERROR,retire_track=None,
           complete=False,full_acceptance=False)
    events=turn.decode(raw)['events']
    rx=m.v.rx_summary(raw)
    fields(original['result'],t=t,rx=rx,rx_turn_counts=dict(Counter(e['category'] for e in events)),
           normal_release=None,media_pass=None,full_acceptance=False)
    n=len(events)
    q._one(raw,'CTRL NATIVE_EVENT_FENCE',parent=1,child=1,role=1,handle=1,installation=1,result=0,
           next=n,settled=n,normal=n,late=0,skipped=0,cancelled=0,active=0,pending=0,fault=0)
    prefix,_,census=turn.retire._coverage(raw,rx)
    mapped=[e for w in t['windows'] for _,e in (w['map']['t_seq_by_ramp'] or [])]
    turn._population(events,prefix,census,mapped)
    turn._sparse(raw,events)
    rows=trace(raw,t,events)
    windows=[window(w,rows,events) for w in t['windows']]
    first,second=windows
    need(first['t_rx_base'] is not None and second['t_rx_base'] is None and
         (first['stop_kind'],second['stop_kind'])==(1,2),'different PH01 scope')
    lo=first['t_rx_base']
    p=prior.join()
    baseline=prior.turn_records(prior.pinned(prior.P0/'observe/23121309.uart.bin',prior.rxpd.UART))['events']
    ref=[dict(axis=a,rx=classes(baseline[a['first']:a['end_exclusive']])) for a in p['turn']['axes']]
    return dict(trial=TRIAL.name,uart_sha256=UART,original_errors=original['result']['errors'],
        quiet=t['quiet'],track_complete=False,valid_prefix=len(rows)-1,first_invalid=rows[-1],
        raw_sources=q._rows(raw,'TX_RAW_SOURCE',2),tx_pd10=q._one(raw,'TX_PD10_SCOPE'),
        zero_words=[r['ticket'] for r in rows if not r['r8'] and not r['r10']],
        tx=t['ledger']['tx'],outcomes=t['ledger']['outcomes'],tx_drain=t['ledger']['tx_drain'],
        rx_drain=t['ledger']['rx_drain'],windows=windows,turn_events=n,turn_rx=classes(events),
        before_first=classes(events[:lo]),after_first=classes(events[lo+300:]),
        retained_prefix=len(prefix),suffix_unlocated_by_prefix=census['tail'],
        turn_tail=classes(events[len(prefix):]),
        p0=dict(events=len(baseline),turn_rx=classes(baseline),windows=ref),
        normal_release=None,media_pass=None,full_acceptance=False,rf=None,g_callbacks=None,
        scope='T local only. A paused return remains invalid. Unconfirmed TX is not delivery. '
              'Absent a T RX base, no G source interval or missing count is inferred.',
        **(dict(tickets=rows,events=events) if detail else {}))


if __name__=='__main__':
    need(sys.argv[1:] in ([],['--events']),'only --events is supported')
    print(json.dumps(tally(raw_t(),detail=bool(sys.argv[1:])),sort_keys=True,indent=2))
