"""Retained FT2 RS02, replay without live access, RF or a revised media verdict."""
from collections import Counter
from functools import cache
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'relay_radio')]
import ft2_edge_origin as edge
import ft2_edge_observe as ob
import ft2_phase_origin as phase
import ft2_phase_result as earlier
import ft2_p0_join as p0
import ft2_sync64 as sync
import p0_channels as channels
from ft2_p0_join import fields, need, pinned, m

W=ob.W
RESULT=W.with_name('hi3372-ft2-edge-result-20261228')
DESIGN=W.with_name('hi3372-ft2-edge-design-20261228')
SEAL='f699abc3fc32d39d4b3e540058b89bf136df4a9cdb163985f447ae4cb4a566e5'
FROZEN='f96ae5a501bb97adf5892e3ed1aa8562761fbbcffc8aae4cc20940db83a68731'
PLAN='165181418d99aaad329589cbacca1aec8a2027cedd1994f268c5163c049b4ebf'
UART='8abd2f619215ce3a9ba8ac9f3f8a251d6913d36b73cbd89fa8f2faf226ea4ff3'


def inputs():
    root=W.parents[2]
    need(Path.cwd()==root,'run from repository root')
    rows=pinned(RESULT/'input.sha256',SEAL).decode().splitlines()
    need(len(rows)==len(set(rows))==228,'RS02 input count')
    for row in rows:
        digest,name=row.split('  ',1)
        pinned(root/name,digest)
    frozen=json.loads(pinned(DESIGN/'review.json',FROZEN))
    fields(frozen,trial=W.name,plan_sha256=PLAN,objects=54,reusable=False,rf=None,t_slice_sha256=UART)
    fields(frozen['result'],normal_release=True,media_pass=False,full_acceptance=False,errors={})
    directory=W/'observed-3372'
    retained=json.loads(pinned(directory/'result.json',frozen['g_retired']))
    @cache
    def fetch(name):
        return pinned(directory/(name+'.bin'),retained[name+'_sha256'])
    raw=pinned(W/'observe/23121309.uart.bin',UART)
    # Preserve the original verifier output. Compare through JSON, including
    # integer-key tables, before adding any new conditional interpretation.
    need(json.loads(json.dumps(m.review(fetch,raw)))==frozen['result'],'frozen review changed')
    return fetch,raw,frozen


def sink_edges(t):
    """Infer counts only, conditional on the original uninterrupted sink cursor.
    No individual late/zero timestamps were retained in this profile.
    """
    rx,c,b,tail=(t[k] for k in ('rx','core_rx','map','tail'))
    seq=b['t_indices']
    fields(b['row'],fault=0,changes=0,dup=0,reorder=0,outside=0,rx=len(seq))
    need(seq and seq==sorted(set(seq)) and 0<=seq[0]<=seq[-1]==299,'non-monotone or open tail')
    fields(rx,received=len(seq),bad_rx=0,bad_consume=0,valid_consumed=len(seq),rx_used=0)
    fields(c,skipped=0,accepted=len(seq),delivered=len(seq),consumed=len(seq),zero=rx['zero'],
           cancel_before=0,cancel_after=0,expire_before=0,expire_after=0)
    n=tail['eligible']
    fields(tail,phase=2,policy=0,consumed=n,cancel_before=0,cancel_after=0,expired=0,
           result=0,native_quiet=1,generation=t['generation'])
    need(0<n<len(seq) and tail['accepted_us']<=tail['consume_us']<=tail['completed_us'] and
         tail['consume_us']<tail['deadline_us'],'missing bounded tail')
    # The receiver starts at its first accepted sequence, not at application
    # ramp index zero. During drain an empty tick does not emit silence.
    pos=seq[0]+len(seq)-n+c['zero']
    need(seq[-n-1]<pos<=seq[-n] and len([i for i in seq if i>=pos])==n,'inconsistent drain cursor')
    return dict(leading_gap=seq[0],cursor=pos,zeros=c['zero'],drain_gaps=300-pos-n,
                drain_consumed=seq[-n:],zero_timestamps=None,
                scope='Conditional on continuous local sequence, no rebuffer and ordered consumption. '
                      'Not independent per-slot evidence, STOP cancellations or radio timing.')


def pair_tickets(rows,events,gw):
    """Use each decoded T event. The 384-entry RX prefix need not cover window two."""
    need(len(rows)==300,'T source span')
    counts=Counter()
    for i,t in enumerate(rows):
        e=t['event']
        delta=t['retire_event']-e
        fields(t,index=i,retire_delta=delta)
        need(0<=e<len(events) and delta in (0,1),'T ordinal')
        rx=events[e]
        fields(rx['walk'],ticket=t['ticket'])
        delivered=t['g_dli'] is not None
        need((not delivered or t['g_dli']==e) and
             delivered==(i in gw['unique_indices'])==(i in gw['consume_indices'])==t['g_consumed'],
             'G application, ticket, DLI and sink disagree')
        key=hex(rx['signature']) if rx['signature']!=0x8000 else rx['category']
        counts[(key,delta,delivered)]+=1
    return [dict(native=k,retire_delta=d,g_consumed=ok,n=n)
            for (k,d,ok),n in sorted(counts.items())]

def simultaneous(rows,i):
    """Count by G reservation axis and T program event, never by retirement time."""
    other=[x for x in rows if x['g_axis']==i]
    own=[x for x in rows if x['t_program'] and x['t_program']['window']==i]
    need(len(other)==len(own)==300 and all(x['g_axis'] in (None,i) for x in own),
         'different event owners')
    overlap=Counter()
    for x in own:
        if x['g_axis'] is not None:
            delivered_g=x['t_program']['g_callback']
            delivered_t=x['t_rx']=='clean_324'  # Already matched to the T callback map.
            key=('both' if delivered_t and delivered_g else 't_only' if delivered_t
                 else 'g_only' if delivered_g else 'neither')
            overlap[key]+=1
    return dict(common=sum(overlap.values()),first_t=own[0]['event'],first_g=other[0]['event'],
                counts={k:overlap[k] for k in ('both','g_only','t_only','neither')})


def join(*,detail=False):
    fetch,raw,frozen=inputs()
    life=m.group.lifetime(fetch)
    fields(life,phase=4,local_release=True)
    fields(life['controller'],configured=True,retired=True,host_node_removed=True)
    assoc=m._air(fetch,raw,life)
    fields(assoc,protected=True,t_install=True,b2_queue=True,ssap_release=True,g_open_and_release=True)
    b=assoc['binding']
    sed=sync.read_sed(fetch('ft2-sed'),fetch('install-check'),fetch('member-samples'),
                      generation=b['g_generation'],pid=int(b['pid'],16))
    fields(sed,complete=True,p0_fields_at_all_points=True,sync64_matches_pid=True)
    j,media=m._windows(fetch,raw,assoc)
    g,t=j['g'],j['t']
    fields(j['lifecycle'],g_member_retired=True,g_host_paths_removed=True,g_host_hci_a4_credit=True,
           t_two_drains_and_retired=True,t_release_reply_and_channel_retired=True,
           t_normal_exit=True,t_credit_restored=True,t_tx_retire_track=True)
    fields(media['g_credit'],paired=600,returns=600,balanced=True,global_credit_restored=True)
    fields(t['ledger']['tx'],queued=0,inflight=0,done=0,free=2,submitted=600,programmed=600,
           returned=600,collected=600,cancelled=0,expired=0)
    fields(g['transport']['tx_dispatch'],host_calls=600,hci_calls=600)
    fields(g['transport']['tx_handoff'],entered_count=600,returned_count=600)
    first,last=g['windows']
    proof=edge.on_axis(fetch(ob.PROBE),fetch('restart-slots'),instant=b['instant'],generation=b['g_generation'],
                       first_begin=first['fangge']['source_begin'],second_begin=last['fangge']['source_begin'],
                       observed=last['rx_lead']['observed'],generated=last['fangge']['first_generated'])
    p=proof['projection']
    need(p==media['projection'],'unmatched second source PSN')
    orig=phase.read_origin(fetch(ob.PHASE),j,binding=b,projection=p)
    need(orig['edge'] and orig['points'][0]['post']['raw_target']==p['anchor'] and
         orig['points'][1]['post']['raw_target']==p['anchor']+8,'unmatched first source anchors')
    vis=earlier.visibility(fetch('install-check'),fetch('member-samples'),dict(orig,first_anchor=p['anchor']),
                           g['first_tx_icb']['observed_us'],b['instant'])
    decoded=m.turn.decode(raw)
    rx=m.v.rx_summary(raw)
    fields(decoded,uart_sha256=UART)
    fields(rx,histogram_verified=True,descriptors=decoded['count'])
    # _turn calls the original _native / _population, requiring the prefix,
    # the complete histogram and mapped nonempty positions before returning.
    turn=m._turn(raw,t,decoded,rx)
    paired=m._paired_events(raw,j,rx,decoded,turn)
    axes=turn['axes']
    events=decoded['events']
    need([x['first'] for x in axes]==[p['anchor'],p['index0_target']],'different stream axes')
    totals=[]
    for i,(axis,w,tp,tw) in enumerate(zip(axes,media['windows'],paired,t['windows'],strict=True)):
        fields(w['g_rx'],invalid=0,bad_consume=0,duplicates=0,icb_accounted=True,cancelled=0,stopping=0)
        summary=p0.split_events(events,axis,w)
        totals.append(summary)
        fields(tw['tail'],associated=1-i)
    packet=dict(trial=W.name,association=assoc,t_rx=dict(rx,uart_sha256=decoded['uart_sha256'],
                turn_census_verified=True),turn=turn,t_tx=m._tx(raw,t),media=media,census=totals,paired=paired,
                original_errors=frozen['result']['errors'],original_media=frozen['result']['media_pass'])
    quality=channels.summarize(packet,decoded,detail=True)
    overlap=[simultaneous(quality['events'],i) for i in (1,2)]
    if not detail:
        del quality['events']
    windows=[dict(number=i+1,g_to_t=w['g_to_t'],t_to_g=w['t_to_g'],t_sink=sink_edges(t['windows'][i]),
                  g_rx_offsets=w['g_rx']['dli_offsets_mod16'],g_rx_duplicates=w['g_rx']['duplicates'],
                  g_rx_reordered=None,t_receipt=t['windows'][i]['tail'],
                  t_tickets=pair_tickets(paired[i]['tickets'],events,w['g_rx']))
             for i,w in enumerate(media['windows'])]
    return dict(trial=W.name,input_sha256=SEAL,plan_sha256=PLAN,original_sha256=FROZEN,
                uart_sha256=UART,original_errors=frozen['result']['errors'],
                g_group=life,radio=assoc,sed=sed,first=orig,visibility=vis,restart=proof,
                queue=p0.queue_brackets(fetch,j,axes),windows=windows,census=totals,quality=quality,overlap=overlap,
                lifecycle=j['lifecycle'],resources=g['resources'],g_credit=media['g_credit'],
                t_credit=t['ledger']['tx'],tx_outcomes=media['t_ledger']['outcomes'],
                g_dli_watermark=g['rx_dli_watermark'],g_checks=g['checks'],
                normal_release=True,media_pass=False,full_acceptance=False,rf=None,latency=None,
                reusable=False,scope='Closed RS02. Controller counts are not air ACKs. '
                'Ramps, local event ordinals and transport sequence numbers are separate.')


if __name__=='__main__':
    need(sys.argv[1:] in ([],['--events']),'only --events is supported')
    print(json.dumps(join(detail=bool(sys.argv[1:])),sort_keys=True,indent=2))
