"""RS01 only. Compare locked nominal phase with callback gaps and T retirement, offline."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restart_slots_ledger as ledger
import map_replay as maps
from media_observe import fields, need

boot = ledger.boot
phase = boot.phase
TRIAL = 'hi3372-restart-slots-20261228'
RAW = 'e3883d0b7e0d9a4946ae98da5d738e14e1aacbecf59e9426d63da81350bab7fb'
SETUP = 'a0563d1aa883bce2c118c69cfa3dd5ea488df5e2e912571d7cd63b33d5904446'
RESULT = '0e674bdda5319380d2892f0fe690fa82cd8095143d7da21bbe09a1ff235e2939'
BANDS = ((2408,2414),(2404,2420))


def sealed(parent, digest, name):
    """Pin each loaded file to its original directory manifest. Never scan a live folder."""
    index = (parent/'SHA256SUMS').read_bytes()
    need(sha256(index).hexdigest()==digest, 'RS01 manifest mismatch')
    data = (parent/name).read_bytes()
    need(index.splitlines().count(f'{sha256(data).hexdigest()}  ./{name}'.encode())==1,
         'missing or changed closed input')
    return data


def load():
    def path(part):
        return phase.ROOT/TRIAL.replace('slots-', 'slots-'+part)
    raw = sealed(path(''), RAW, maps.UART)
    review = sealed(path('setup-'), SETUP, 'rs-review.json')
    receipt = json.loads(sealed(path('result-'), RESULT, 'receipt.json'))
    snap = json.loads(review)
    need(sha256(raw).hexdigest()==snap['t_slice_sha256'] and snap['trial']==TRIAL and
         receipt['review_sha256']==sha256(review).hexdigest()==ledger.REVIEW and
         receipt['plan_sha256']==snap['plan_sha256']==sha256(sealed(path(''),RAW,'plan.json')).hexdigest(),
         'crossed archived evidence')
    expected = ledger.summarize(snap['result'], raw)
    need(dict(plan_sha256=snap['plan_sha256'], review_sha256=ledger.REVIEW, **expected)==receipt,
         'receipt differs from archived observations')
    return raw,snap['result']['joint'],receipt


def map_axis(raw, association, count):
    """Use the audited B2 centre projection at every actual parent revision, not a new hop fit."""
    m = maps.board(raw, dict(service_channel_map_binding_version=1,vendor_child_map_version=1,
                             service_channel_first_parent_version=1,vendor_b2_map_version=1))
    edges = maps.schedule(m)
    h,plan = m['header'],m['plan']
    p = maps._row(raw,'PHY_OBSERVE','result generation profile checks mismatches format_tx format_rx '
                  'bw_tx bw_rx sed92 sync0 sync1 sync2 sync3 handle irq',subsystem='PCM')
    b = maps._row(raw,'VENDOR_B2_FENCE','version generation acb child group label checks updates overflow irq',
                  subsystem='CTRL')
    need(p and b, 'missing PHY or B2 fence')
    fields(h,events=count,role=1,fault=0,switches=0)
    fields(b,version=1,generation=h['parent'],child=h['child'],checks=count,updates=0,overflow=0,irq=0)
    fields(p,result=0,generation=h['child'],handle=h['handle'],profile=2,mismatches=0,
           format_rx=0,format_tx=0,bw_tx=1,bw_rx=1,sync2=0,sync3=0,irq=0)
    pid = int.from_bytes(bytes.fromhex(plan['wire'])[22:25],'little')
    need(p['checks']>=count and p['sed92']&0x6707==0x0101 and
         p=={k:int(v) for k,v in association['t_phy'].items()} and
         p['sync0']|p['sync1']<<16==association['sync']==maps.encode(pid,0) and
         plan==association['plan'] and plan['anchor']==association['binding']['instant'] and
         m['checks']['vendor_b2_map'] and m['checks']['vendor_child_map'] and
         all('b2_centres' in e['t_consistent_with'] and e['t_live']==plan['map'] for e in edges),
         'changed B2 assignment or PHY')
    rf = []
    for e,mask,hop in maps.predict(plan['anchor'],p['sync0']^p['sync1'],count,edges):
        need(e==len(rf) and mask==mask & maps.TWO_MHZ and 0<hop['t_rf']<78 and
             hop['t_rf']%2==0 and hop['t_rf'] in maps.RF,'non-centre or discontinuous map')
        rf.append(2402+hop['t_rf'])
    return rf,[(x['event'],x['revision']) for x in edges]


def binding(tickets, rf):
    """r8[6:0] is compared to the centre index at BOTH positions, before stratification."""
    out = Counter()
    for x in tickets:
        e,r = x['event'],x['retire_event']
        need(x['flags']==255 and all(type(u) is int for u in (e,r,x['retire_delta'],x['r8'])) and
             0<=e<=r<len(rf) and r-e==x['retire_delta'] in (0,1) and 0<=x['r8']<=65535,'ticket coverage')
        i=x['r8']&127
        need(i<len(maps.RF), 'bad r8 index')
        centre=2402+maps.RF[i]
        out['rows']+=1
        out['program']+=centre==rf[e]
        out['retire']+=centre==rf[r]
        out['cross_same_centre']+=r!=e and rf[e]==rf[r]
        out['cross']+=r!=e
        out['same_retire_match']+=e==r and centre==rf[r]
        out['cross_retire_match']+=r!=e and centre==rf[r]
    return dict(out)


def callbacks(t, source):
    """Negative positions depend on the same fixed offset as QUERY_RX_MAP. Never imply an RXPD."""
    m=t['map']
    row=m['row']
    b=m['sequence_base']
    fields(row,base=b,generation=source['number'],changes=0,dup=0,outside=0,reorder=0,fault=0)
    n=source['g_to_t']['generated']
    fields(source['rx_axis'],first=b,end_exclusive=b+n)
    need(type(b) is int and b>=0 and isinstance(row['map'],str) and len(row['map'])==75,'bad axis')
    mask=int(row['map'],16)
    hit=[i for i in range(n) if mask>>i & 1]
    need(n==boot.N and 0<mask<1<<n and mask.bit_count()==row['rx']==source['g_to_t']['valid']
         and hit==m['t_indices'] and [[i,b+i] for i in hit]==m['t_seq_by_ramp'],
         'wrong sequence basis or content map')
    return {b+i:i not in hit for i in range(n)}


def lag(axis,start=0):
    """Include only pairs of observed (or both conditionally positioned) events within one segment."""
    first,last=min(axis),max(axis)
    values=[axis.get(e) for e in range(first,last+1)]
    return {str(k):boot._lag(values,k,max(0,start-first)) for k in boot.LAGS}


def overlap(condition, gaps):
    """At T programmed E, compare G→T gap at E+d. Never wrap, bridge a STOP, or fill a hole."""
    out={}
    for d in (-1,0,1):
        available=[e for e in condition if e+d in gaps]
        starts=[e for e in available if condition[e]]
        out[str(d)]=dict(pairs=len(available),eligible=len(starts),hits=sum(gaps[e+d] for e in starts))
    return out


def split(axis, origin, period, delay):
    """Confusion table for a gap indicator. Keep full counts outside too."""
    n=sum(axis.values())
    selected=[e for e in axis if phase.inside(e,origin,period,delay)]
    hits=sum(axis[e] for e in selected)
    return dict(inside=len(selected),inside_hits=hits,outside=len(axis)-len(selected),outside_hits=n-hits)


def band_tables(axis,rf,origin,delay):
    # Preserve original A/B 102400 us, closed frequency bins, test-only and timing splits.
    rows=[dict(predicted_mhz=rf[e],inside_t=phase.inside(e,origin,boot.PERIOD,delay),
               g_observed=not flag) for e,flag in axis.items() if e>=phase.SPLIT]
    return {f'{a}..{b}':phase.band(rows,a,b) for a,b in BANDS}


def fit(native, locked):
    boot._spec()
    need(len(native)>phase.SPLIT and all(type(v) is bool for v in native[:phase.SPLIT]) and
         boot._series(native)==locked, 'changed original A/B phase replay')
    out={}
    for period in phase.PERIODS:
        loss,ties=phase.fit(native[:phase.SPLIT],period)
        old=locked['transfer'][str(period)]
        fields(old,train_errors=loss,ties=len(ties),origin_us=ties[0])
        out[str(period)]=dict(first=ties[0],all_us=ties,errors=loss)
    return out


def segment(w, t, rf, fits):
    gaps=callbacks(t,w)
    items=w['tickets']
    tx={v['event']:v for v in items}
    need(len(items)==len(tx)==boot.N and min(gaps)>=phase.SPLIT and max(gaps)<len(rf)
         and all(e==v['g_dli'] or v['g_dli'] is None for e,v in tx.items()),
         'unaligned source or T ticket basis')
    cross={e:v['retire_delta']==1 for e,v in tx.items()}
    rev={e:v['g_dli'] is None for e,v in tx.items()}
    same={e:rev[e] for e in tx if not cross[e]}
    test={e:v for e,v in cross.items() if e>=phase.SPLIT}
    origin=fits[str(boot.PERIOD)]['first']
    def by_centre(centre):
        def sample(axis):
            sel=[v for e,v in axis.items() if e>=phase.SPLIT and rf[e]==centre]
            return [sum(sel),len(sel)]
        return [sample(aa) for aa in (gaps,cross,same)]
    def assess(period,a):
        return dict(origin_us=a, t_gap=split(gaps,a,period,0),cross_at_g=split(test,a,period,0),
                    cross_at_t=split(test,a,period,phase.DELAY))
    periods={p:[assess(int(p),a) for a in f['all_us']] for p,f in fits.items()}
    return dict(number=w['number'],conditional_rx=[min(gaps),max(gaps)],tickets=[min(tx),max(tx)],
        gap_total=sum(gaps.values()),cross_total=sum(cross.values()),g_gap_total=sum(rev.values()),
        r8=binding(items,rf),projections=periods, lag_t_gap=lag(gaps),lag_cross=lag(cross),
        lag_cross_test=lag(cross,phase.SPLIT),lag_g_gap=lag(rev),joint_cross=overlap(cross,gaps),
        joint_same_missed=overlap(same,gaps),joint_g_missing=overlap(rev,gaps),
        joint_not_cross=overlap({e:not v for e,v in cross.items()},gaps),
        per_mhz_test={str(v):by_centre(v) for v in sorted(set(rf))},
        bands=dict(t_gap=band_tables(gaps,rf,origin,0),
                   cross=band_tables(cross,rf,origin,phase.DELAY),
                   same_g_gap=band_tables(same,rf,origin,phase.DELAY)))


def report():
    raw,j,r=load()
    n=j['native_rx']
    axis=[n['legend'][x].startswith('0x8001/') for x in n['codes']]
    need(n['kept']==len(axis) and phase.SPLIT<len(axis)<=n['descriptors'],'bad prefix')
    axis.extend([None]*(n['descriptors']-len(axis)))
    fits=fit(axis,r['phase'])
    rf,edges=map_axis(raw,j['association'],len(axis))
    windows=[segment(w,t,rf,fits) for w,t in zip(r['windows'],j['t']['windows'],strict=True)]
    return dict(scope='RS01. Fixed QUERY_RX_MAP offsets only. No attribution, RF observation or verdict. '
                'All tied origins in training order. Bands are exploratory first 102400 origin only. '
                'Positive joint delay compares T callback gap at later E. Unknown RXPDs remain unknown.',
         frequency_scope='T centre hypothesis. E>=41. Each per_mhz_test row is [T callback gap, '
             'cross-group return, same-group G callback gap] with [hits, opportunities] for each. '
             'band1 = inside inclusive MHz limits. time1 = inside lead (T gaps) or follow (T transmission).',
         seals=[RAW,SETUP,RESULT],condition=r['phase']['frozen'],native=r['phase'],fits=fits,
         map_revisions=edges,windows=windows)


if __name__=='__main__':
    need(len(sys.argv)==1,'sealed RS01 replay only')
    print(json.dumps(report(),indent=2,sort_keys=True,allow_nan=False))
