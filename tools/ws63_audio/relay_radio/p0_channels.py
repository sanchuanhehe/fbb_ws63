"""Sealed FT2/2 MHz P0. Keep native T RX, T programming and TX retirement separate."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

TOOLS=Path.cwd()/'tools/ws63_audio'
sys.path[:0]=[str(Path(__file__).resolve().parent),str(TOOLS/'relay_radio'),str(TOOLS/'hi3372_peer')]
from relay_quality import need,pinned,signature
import ft2_p0_join as p0
from restart_slots_phase import binding,BANDS
from map_replay import MASK,RF,TWO_MHZ,physical,prn

SEAL='39a5ab43e02e9e0060b878096bcdbec0c914697c4f85487c7580f5ad76db1dc4'
CENSUS='22f98de80723149864bdb5f1a3a80ac0ab0181766817961567a93472092013bd'
fields=p0.fields


def source():
    """Reproduce the independent census, including original failures and literal TURN blocks."""
    seal=pinned(p0.RESULT/'SHA256SUMS',SEAL)
    need(seal.splitlines().count(f'{CENSUS}  ./census.json'.encode())==1,'wrong P0 seal')
    c=json.loads(pinned(p0.RESULT/'census.json',CENSUS))
    need(c==p0.join(),'different P0 census')
    return c,p0.turn_records(pinned(p0.P0/'observe/23121309.uart.bin',p0.rxpd.UART))


def schedule(a,n):
    """§6.10.3.2–3, conditional on T's checked fixed B2 child SED. No G tune witness."""
    m,b,phy=a['maps'],a['binding'],a['phy']
    fields(a['radio'],frame=1,bw=1,pilot=0,slot_g=11,slot_t=11,pdu_g=327,pdu_t=327,
           generation=1,acb=0,pid=b['pid'],period_g=10000,period_t=10000,stage=6,result=0)
    p=m['plan']
    fields(b,g_generation=1,g_handle=162,external_set=8,label=0,member_slot=0,t_acb=0)
    fields(m,events=n,switches=0)
    fields(p,parent=1,child=1,role=1,handle=1,installation=1,group=80,reservation=3250,
           anchor=b['instant'],map=m['child_sed'])
    fields(m['checks'],vendor_child_map=True,vendor_b2_map=True,native_readback=True,
           reservation_identity=True,event_order=True,same_installation=True,changes_accounted=True)
    fields(phy,profile=3,format_tx=2,format_rx=2,bw_tx=1,bw_rx=1,generation=1,handle=1,mismatches=0)
    b2=bytes.fromhex(a['b2'])
    need(a['b2']==b['b2'] and len(b2)==36 and int.from_bytes(b2[6:10],'little')==p['anchor']
         and p0.m.cm._event_sed(b2[11:21].hex(),True)==p['map'],'different B2 map or anchor')
    mask=int.from_bytes(bytes.fromhex(p['map']),'little')
    word=p0.m.sync.encode(int(b['pid'],16),1)
    need(mask.bit_count()>=2 and mask&~TWO_MHZ==0 and phy['checks']>=n and
         [phy[f'sync{i}'] for i in range(4)]==[word>>16*i&65535 for i in range(4)],'T FT2 sync or mask')
    # For a 64-bit synchronization sequence use the low 32 bits only.
    hop=phy['sync0']^phy['sync1']
    return [2402+RF[physical(prn((p['anchor']+e*80)&MASK,hop),mask)] for e in range(n)]


def rows(c,d):
    """For matched outputs from ft2_p0_join. Always bind tickets through the original events."""
    fields(d,version=1,parent=1,handle=1,installation=1,uart_sha256=c['t_rx']['uart_sha256'])
    n=d['count']
    fields(c['t_rx'],turn_census_verified=True,descriptors=n)
    fields(c['turn'],count=n)
    fields(c['t_tx'],returned=len(c['turn']['tickets']))
    fields(c['media']['t_ledger']['outcomes'],completed=0,failed=0,expired=0,
           cancelled=0,unconfirmed=len(c['turn']['tickets']))
    need(len(d['events'])==n and 0<n<65536,'incomplete TURN')
    rf=schedule(c['association'],n)
    tickets=c['turn']['tickets']
    need(len(tickets)==600 and len(c['turn']['axes'])==2,'expected two full T sources')
    agrees=binding(tickets,rf)
    pos,returned,axis={},{},{}
    for e,a in enumerate(d['events']):
        fields(a,**p0.m.turn._row(e,a['words']))
    need(Counter(a['category'] for a in d['events'])==c['turn']['classes'],'different RX population')
    for i,(span,w,pair) in enumerate(zip(c['turn']['axes'],c['media']['windows'],c['paired'],strict=True),1):
        fields(w,number=i)
        fields(pair,number=i)
        fields(span,number=i)
        need(p0.split_events(d['events'],span,w)==c['census'][i-1],'changed conditional source axis')
        for e in range(span['first'],span['end_exclusive']):
            need(e not in axis,'overlapping G axes')
            axis[e]=i
        group=pair['tickets']
        need(len(group)==w['t_to_g']['submitted']==300 and
             [k for k,t in enumerate(group) if t['g_dli'] is not None]==w['g_rx']['unique_indices'] and
             [k for k,t in enumerate(group) if t['g_consumed']]==w['g_rx']['consume_indices'],'wrong G receipt')
        for k,t in enumerate(group):
            number=(i-1)*300+k+1
            u=tickets[number-1]
            fields(u,ticket=number,generation=i)
            fields(t,index=k,**{a:u[a] for a in ('event','ticket','retire_event','retire_delta','flags','r8','r10')})
            e,z=t['event'],t['retire_event']
            need(t['g_dli'] is None or type(t['g_dli']) is int and t['g_dli']==e,'different G DLI ordinal')
            need(e not in pos and d['events'][e]['walk'] and
                 d['events'][e]['walk']['ticket']==number,'ticket not at T program event')
            pos[e]=dict(window=i,ticket=number,retired=z,g_callback=t['g_dli'] is not None)
            returned.setdefault(z,[]).append(dict(ticket=number,r8_low7=t['r8']&127))
    need([j for j,a in enumerate(d['events']) if a['walk']]==list(pos),'T program coverage')
    events=[]
    for e,a in enumerate(d['events']):
        s=signature(a['status'])
        need(s!='missing_done','unsettled RXPD')
        label=('clean_324' if a['raw11'] else 'clean_0') if s=='clean' else s
        events.append(dict(event=e,g_axis=axis.get(e),projected_mhz=rf[e],t_rx=label,
                           status=a['status'],masked=a['signature'],raw11=a['raw11'],t_program=pos.get(e),
                           returned=returned.get(e,[])))
    return events,agrees


def partition(events):
    """One row per event, including events without any local program or return."""
    rx=Counter()
    pr=Counter(tickets=0,cross=0,g_callback=0)
    rt=Counter(tickets=0,no_return=0,one=0,multiple=0)
    for e in events:
        label,p,r=e['t_rx'],e['t_program'],e['returned']
        rx[label]+=1
        if p:
            pr['tickets']+=1
            pr['cross']+=p['retired']!=e['event']
            pr['g_callback']+=p['g_callback']
        rt['tickets']+=len(r)
        rt['no_return' if not r else 'one' if len(r)==1 else 'multiple']+=1
    return dict(events=len(events),g_to_t_native=dict(rx),t_to_g_program=dict(pr),t_returns=dict(rt))


def band(events):
    """Descriptive only. Keep both G outcomes for same-event returns and every native T RX."""
    same=[a for a in events if (p:=a['t_program']) and p['retired']==a['event']]
    missing=[a['event'] for a in same if not a['t_program']['g_callback']]
    return dict(t_rx=len(events),t_rejected=sum(a['masked']!=0x8000 for a in events),
                t_same_return=len(same),g_missing=len(missing),g_missing_events=missing)


def summarize(c,d,*,detail=False):
    events,agrees=rows(c,d)
    by=defaultdict(list)
    for e in events:by[e['projected_mhz']].append(e)
    return dict(trial=c['trial'],uart_sha256=d['uart_sha256'],map_source='309 fixed protected B2 child SED',
        scope='One T RXPD per settled TURN event. Conditional 2 MHz model, not observed RF. '
              'G callback linked by T ticket, not its receive event. Multiple returns are not retries. '
              'Window 0 denotes no program or outside the conditional G source axes, respectively.',
        population=partition(events),r8_index_agreement=agrees,
        rx_status_raw11=c['turn']['classes'],t_tx_outcomes=c['media']['t_ledger']['outcomes'],
        bands={f'{lo}..{hi}':{side:band([e for e in events if (lo<=e['projected_mhz']<=hi)==inside])
                for side,inside in [('in',True),('out',False)]} for lo,hi in BANDS},
        by_t_program={str(i):partition([e for e in events if (e['t_program'] or {}).get('window',0)==i])
                      for i in (0,1,2)},
        by_t_rx={s:partition([e for e in events if e['t_rx']==s]) for s in sorted({e['t_rx'] for e in events})},
        by_g_axis={str(i):partition([e for e in events if (e['g_axis'] or 0)==i]) for i in (0,1,2)},
        projected_mhz={str(k):partition(v) for k,v in sorted(by.items())},
        source_windows=[dict(number=w['number'],g_to_t=w['g_to_t'],t_to_g=w['t_to_g'])
                        for w in c['media']['windows']],
        g_rx_event_identity=None,measured_channel_rows=0,unknown_actual_channel=len(events),
        actual_channel_opportunities=None,per_channel={},rssi_dbm=None,
        tx_acknowledged=None,t_rxpd_unknown=0,air_retry_identity=None,
        events_per_group=1,new_packets=1,flush_groups=1,configured_extra_retry_slots=0,
        actual_retries=None,air_duplicates=None,actual_air_attempts=None,rssi_valid=None,rf=None,
        original_errors=c['original_errors'],original_media=c['original_media'],full_acceptance=False,
        **({'events':events} if detail else {}))


if __name__=='__main__':
    need(sys.argv[1:] in ([],['--events']),'only --events is supported')
    print(json.dumps(summarize(*source(),detail=bool(sys.argv[1:])),sort_keys=True,indent=2))
