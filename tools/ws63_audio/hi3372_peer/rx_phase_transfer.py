"""Retrospective test of the proposed three phase windows. No probe, RF or pass decision."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rx_spacing as spacing
import tx_retire_track as tx
from media_observe import need, read, sha
from map_replay import RF, TWO_MHZ, MASK, UART, physical, prn

ROOT = Path(__file__).resolve().parents[3]/'artifacts/ws63-audio'
SPEC = ROOT/'hi3372-32-plus-4-20261228/scope.json'
FROZEN = '2431277bd048d479fa9663a8830ac6dd779ae62a0830d6fdb448bc8d04ccbc0c'
SINGLES = (
    ('v8','input',15200,'60f37cf4c8d0041c3b380bce7707e4983a7fe5b66e91a0ff78a514d3232eac10',
     'a2755438f7295995cd6364570e1b7c3a1f6853feb9095e0f1f8847c6b8adc02d'),
    ('v9','timing',75200,'8b9eb7036f62e91201b4013be42a38bde0d6b42a838a4192dbb36947068b9ec8',
     '9072c20f0adee3d18746bb07d7a6c284d4e042a663c506a22db9fb95ea35d91d'))
BANDS = ((0,3600),(24400,27600),(38400,42000))
PERIODS = (102300,102400,102500)
STEP, SPLIT, DELAY = 10000,41,1625


def inside(e, origin, period, delay=0):
    phase=(STEP*e+delay-origin)%period
    return any(lo<=phase<=hi for lo,hi in BANDS)


def score(events, hits, origin, period):
    expected={e for e in events if inside(e,origin,period)}
    actual=hits.intersection(events)
    return dict(tp=len(expected & actual),fn=len(actual-expected),fp=len(expected-actual),
                tn=len(events)-len(expected|actual))


def fit(prefix, period):
    need(period in PERIODS and len(prefix)==SPLIT and all(type(x) is bool for x in prefix),
         'fit requires exactly E0..40')
    actual={e for e,hit in enumerate(prefix) if hit}
    losses=[]
    for a in range(0,period,100):
        s=score(range(SPLIT),actual,a,period)
        losses.append((s['fn']+s['fp'],a))
    loss=min(losses)[0]
    return loss,[a for n,a in losses if n==loss]


def transfer(axis, period):
    need(len(axis)>SPLIT and all(type(x) is bool for x in axis),'missing or unclassified event')
    loss,origins=fit(axis[:SPLIT],period)
    hits={e for e,x in enumerate(axis) if x}
    test=range(SPLIT,len(axis))
    scores=[score(test,hits,a,period) for a in origins]
    return dict(train_errors=loss,ties=len(origins),origin_us=origins[0],test=scores[0],
                tied_test_range={k:[min(s[k] for s in scores),max(s[k] for s in scores)]
                                 for k in scores[0]})


def lag(axis, n):
    starts=[e for e,x in enumerate(axis[:-n]) if x]
    return dict(eligible=len(starts),hits=sum(axis[e+n] for e in starts))


def single(builds, name, seal, digest):
    path=ROOT/f'hi3372-bmic-{name}-20261228'
    record,m=spacing.read_track(path,builds)
    track=m['event_track']
    p=m['channel_diagnostics']['predictions']
    need(record['seal']==seal and record['map_fault']==0 and track['first']==0 and
         len(p)==record['event_count'],'session or track coverage')
    hit=spacing.projection_hits(track,p)
    axis=[e in hit for e in range(len(p))]
    rows=tx.decode(read(path/UART),dict(parent=1,source=1,epoch=1,handle=1),300)
    content=read(ROOT/f'hi3372-bmic-{name}-result-20261228/events.csv')
    need(sha256(content).hexdigest()==digest,'different joint ledger')
    ledger=list(csv.DictReader(content.decode('ascii').splitlines()))
    need(len(ledger)==len(axis) and all(int(x['t_event'])==e and
         (not x['g_psn'] or int(x['g_psn'])==e) for e,x in enumerate(ledger)),'DLI event axis')
    for x in rows:
        d=ledger[x['event']]
        need([int(d[k]) for k in ('t_ticket','t_pd','t_head','t_retire_delta')]==
             [x[k] for k in ('ticket','pd','head','retire_delta')],'different T ticket')
    return axis,rows,{int(x['g_psn']) for x in ledger if x['g_psn']},[x['t_2mhz_rf'] for x in p],record['uart']


def retained():
    path=ROOT/'hi3372-same-member-20261228'
    joint=path.parent/(path.name.replace('member-','member-result-'))/'fault-joint.json'
    need(sha(joint)=='07807bfbd3a8adcccda5e6c1986f65c628c1c06c6f792bb5a3154a5b6a2e6435','fault evidence')
    j=json.loads(read(joint))
    a,n=j['association'],j['native_rx']
    plan=a['plan']
    u=read(path/UART)
    need(sha256(u).hexdigest()==j['evidence']['uart_sha256'] and
         u.count(b'CHANNEL_MAP_SCOPE ')==1 and b'events=493 switches=0 fault=-9' in u and
         all(a['first_map_checks'].values()) and plan['group']==80 and
         plan['anchor']==a['binding']['instant'] and n['kept']==len(n['codes'])==384,'map or prefix')
    axis=[n['legend'][x].split('/')[0]=='0x8001' for x in n['codes']]
    seed=(a['sync']^(a['sync']>>16))&65535
    mask=int.from_bytes(bytes.fromhex(plan['map']),'little')&TWO_MHZ
    rf=[RF[physical(prn((plan['anchor']+e*80)&MASK,seed),mask)] for e in range(n['descriptors'])]
    rows=j['fault_only']['t']['retire_track']['rows']
    received=set()
    for i,w in enumerate(j['g']['windows'],1):
        owner=[x['event'] for x in rows if x['generation']==i]
        for ramp,psn in w['fangge']['rx_dli_by_ramp']:
            need(0<=ramp<len(owner) and owner[ramp]==psn and psn not in received,'retained ramp identity')
            received.add(psn)
    return axis,rows,received,rf,j['evidence']['uart_sha256']


def tally(rows, received, rf, axis, origin):
    events=[r['event'] for r in rows]
    need(events==sorted(set(events)) and received.issubset(events),'duplicate or orphan event')
    out=[]
    for i,x in enumerate(rows):
        e,b=x['event'],x['retire_event']
        need(0<=e<=b<len(rf) and b-e==x['retire_delta'] and x['flags']==255 and
             x['ticket']==i+1 and 0<rf[e]<78 and rf[e] in RF,'retirement or map scope')
        p=x['r8']&127
        out.append(dict(event=e,retire=b,observed_pd=x['pd'],head=x['head'],r10=x['r10'],
                        physical_at_retire=p,retire_matches=p<len(RF) and RF[p]==rf[b],
                        predicted_mhz=2402+rf[e],phase_us=(e*STEP+DELAY)%102400,
                        inside_t=inside(e,origin,102400,DELAY),g_observed=e in received,
                        local_8001=axis[e] if e<len(axis) else None))
    return out


def band(rows, lo, hi):
    def table(r):
        return dict(n=len(r),missing=sum(not x['g_observed'] for x in r))
    return {f'band{int(b)}_time{int(t)}':table([x for x in rows if
            (lo<=x['predicted_mhz']<=hi)==b and x['inside_t']==t])
            for b in (False,True) for t in (False,True)}


def evaluate(inputs,reported=None):
    axis,rows,received,rf,uart=inputs
    curves={str(k):transfer(axis,k) for k in PERIODS}
    origin=reported if reported is not None else curves['102400']['origin_us']
    items=tally(rows,received,rf,axis,origin)
    same=[x for x in items if x['retire']==x['event']]
    classes=Counter((x['retire']-x['event'],x['r10'],str(x['local_8001']),x['g_observed']) for x in items)
    return dict(uart_sha256=uart,events=len(axis),hits=sum(axis),unknown_suffix=len(rf)-len(axis),
                lag={str(n):lag(axis,n) for n in (40,41,42,256)},transfer=curves,
                origin_from='supplied report' if reported is not None else 'E0..40 only',
                origin_us=origin,whole_axis=score(range(len(axis)),{i for i,h in enumerate(axis) if h},origin,102400),
                retire_matches=sum(x['retire_matches'] for x in items),tickets=len(items),
                joint=[dict(delta=d,r10=f'{v:04x}',local_8001=s,registered=ok,count=n)
                       for (d,v,s,ok),n in sorted(classes.items())],
                same_group_tables={f'{a}..{b}':band(same,a,b) for a,b in ((2408,2414),(2404,2420))},
                same_group_missing=[x for x in same if not x['g_observed']],events_ledger=items)


def run():
    need(sha(SPEC)==FROZEN,'different phase criteria')
    s=json.loads(read(SPEC))
    need(s['periods_us']==list(PERIODS) and s['subwindows_us_inclusive']==list(map(list,BANDS)) and
         s['reported_origins_102400_us']=={k:o for k,_,o,_,_ in SINGLES},'criteria mismatch')
    builds=spacing.firmware()
    result={k:evaluate(single(builds,name,seal,digest),origin) for k,name,origin,seal,digest in SINGLES}
    result['v10']=evaluate(retained())
    return dict(windows=result,spec_sha256=FROZEN,scope='Nominal 10 ms, prospective rules applied retrospectively. '
                'DLI identity only where an observed ramp has an event binding. No measured RF or attribution.')


if __name__=='__main__':
    print(json.dumps(run(),indent=2,sort_keys=True))
