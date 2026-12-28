"""RS01 only. Additional T descriptor count bounds, never an event reconstruction."""
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rq01_retirement as retire

need, maps = retire.need, retire.review.maps
TARGET = '0x8008/324'
UART = 'fc0ee927e8605085e31a8320d828aaa8a9eaef23cf9bc988beb92fc0be817f03'


def _signature(label):
    return maps.RXPD_DONE if label in ('clean_zero','clean_nonzero') else int(label.split('/')[0],16)


def _anchors(raw, rx, census):
    """Replay the actual stamp_selected prefix before counting any suffix ranks."""
    legend = {code:dict(signature=_signature(label)) for code,label in rx['legend'].items()}
    classes,used,selected,overflow = maps.stamp_selection(dict(codes=rx['codes'],legend=legend))
    n,k = census['descriptors'],census['kept']
    need(len(classes)==k==maps.TRACK_CAPACITY<n and not overflow and used['clean']>=4 and
         used['sync']>=2 and used['other']>=4,'incomplete stamp prefix')
    tail = census['tail']
    # Sync has priority over other, exactly as in ws63_native_iob_rx_phase_record.
    rest = {c for c in tail if _signature(c)&maps.RXPD_MASK and not _signature(c)&1}
    need(rest=={TARGET},'remaining other status/length is not unique')
    clean = rx['clean_empty']+rx['clean_nonempty']
    sync = sum(v for c,v in rx['errors'].items() if _signature(c)&1)
    other = n-clean-sync
    need(other==used['other']+tail[TARGET], 'other histogram mismatch')
    # The first four were sampled in the prefix. Then only exact multiples of 8.
    ranks = list(range((used['other']//8+1)*8,other+1,8))
    size = len(selected)+len(ranks)
    need(size<=maps.STAMP_CAPACITY,'stamp capacity')
    lines = raw.splitlines(keepends=True)
    pos = [i for i,line in enumerate(lines) if b'RX_STAMP' in line]
    need(len(pos)==1+2*size and pos==list(range(pos[0],pos[0]+len(pos))) and
         pos[0]>0 and lines[pos[0]-1].startswith(b'[AUDIOPCM] RX_ERROR_ROW ') and
         pos[-1]+1<len(lines) and lines[pos[-1]+1].startswith(b'[AUDIOPCM] RX_STATUS '),
         'stamp block missing, truncated or out of order')
    expect = (f'[AUDIOPCM] RX_STAMP_SCOPE version=1 result=0 generation=1 handle=1 descriptors={n} '
              f'clean={clean} sync={sync} other={other} missing=0 sampled={size} overflow=0 irq=0\r\n')
    need(lines[pos[0]]==expect.encode(),'stamp census or owner')
    anchors = []
    prev = -1
    for i in range(size):
        j = pos[0]+1+2*i
        match = maps.STAMP_ROW.fullmatch(lines[j])
        need(match,'stamp row shape')
        row = dict(zip(maps.STAMP_FIELDS,map(int,match.groups()),strict=True))
        e = row['event']
        need(row['i']==i and row['n']==e+1 and row['scheduled']==e and prev<e<n and
             row['status']<=0xffff and row['window']<=0xffff and row['rx_fine']<=1023 and
             max(row['rx'],row['local'],row['remote'])<=maps.MASK and
             max(row['fine'],row['remote_fine'])<125 and 0<row['ref']<=0xffffffff and
             row['age_us']<=100000,'stamp event, order or metadata')
        prev = e
        base = maps.stamp_base_read(lines[j+1],dict(generation=1,handle=1),row)
        need(base['first']==base['second']==e,'stamp base mismatch')
        sig = row['status'] & (maps.RXPD_DONE|maps.RXPD_MASK)
        if i<len(selected):
            need(e==selected[i] and sig==legend[rx['codes'][e]]['signature'],'stamp prefix conflict')
        else:
            need(e>=k and sig==_signature(TARGET),'unexpected tail stamp')
            anchors.append((ranks[i-len(selected)],e))
    return used['other'],other,anchors


def _bounds(k,n,prior,total,anchors,lo,hi,mapped):
    """One-based other ranks, zero-based events. Count capacity inside gaps, never fill gaps."""
    need(k<=lo<hi<=n and 0<=prior<total and anchors,'uncovered interval or no tail anchor')
    fixed = low = high = 0
    last_rank, last_event = prior,k-1
    for rank,e in [*anchors,(total+1,n)]:
        need(last_rank<rank<=total+1 and last_event<e<=n and
             (rank==total+1)==(e==n) and e not in mapped,'rank order or mapped clean conflict')
        count = rank-last_rank-1
        capacity = sum(i not in mapped for i in range(last_event+1,e))
        inside = sum(i not in mapped for i in range(max(last_event+1,lo),min(e,hi)))
        need(count<=capacity,'other rank gap exceeds available descriptors')
        low += max(0,count-(capacity-inside))
        high += min(inside,count)
        fixed += int(lo<=e<hi)
        last_rank,last_event = rank,e
    return [low+fixed,high+fixed]


def supplement(raw, result):
    """Use the same inputs as ledger.summarize(result, raw), keeping its axes unchanged."""
    from restart_slots_ledger import receive_axis
    need(sha256(raw).hexdigest()==UART,'not the sealed RS01 T slice')
    j = result['joint']
    t = retire.q.read_t(raw)
    rx = retire.review.rx_summary(raw)
    need(result['verified'] is True and not result['issue'] and not j['review_errors'] and
         t['complete'] and t['quiet'] and t==j['t'] and rx==j['native_rx'],'changed RS01 evidence')
    prefix,span,census = retire._coverage(raw,rx)
    count = rx['clean_nonempty']
    retire.q._one(raw,'RX_IDENTITY_SCOPE',generation=1,seen=count,derived=count,mapped=count,
                  event_match=count,sed_match=count,invalid=0,clock_errors=0,saturated=0,origin=0)
    _,axis = receive_axis(prefix,census,span,t['windows'])
    lo,hi = axis['first'],axis['end_exclusive']
    mapped = {e for w in t['windows'] for _,e in w['map']['t_seq_by_ramp']}
    prior,total,anchors = _anchors(raw,rx,census)
    bounds = _bounds(len(prefix),census['descriptors'],prior,total,anchors,lo,hi,mapped)
    original = axis['counts_min_max'][TARGET]
    need(original[0]<=bounds[0]<=bounds[1]<=original[1],'inconsistent original axis')
    return dict(version=1,uart_sha256=UART,window=2,first=lo,end_exclusive=hi,category=TARGET,
                original_min_max=original,stamp_min_max=bounds,kept=len(prefix),other_prefix=prior,
                prefix_target=prefix.count(TARGET),other_total=total,tail_other=total-prior,
                sampled_other_tail=[dict(rank=r,event=e) for r,e in anchors],
                scope='Conditional on unchanged T sequence offsets. Descriptor counts only. No placement '
                      'of unsampled errors, RF time, packet identity, drop cause or acceptance verdict. '
                      'Error length fields may be stale.')


def review():
    """Read only the already archived result and T slice. No new capture or device actions."""
    import restart_slots_ledger as ledger
    path = ledger.trial.SETUP/'rs-review.json'
    data = path.read_bytes()
    need(sha256(data).hexdigest()==ledger.REVIEW,'changed RS01 review')
    sealed = json.loads(data)
    need(sealed['trial']==ledger.trial.W.name and sealed['t_slice_sha256']==UART,'RS01 trial identity')
    return supplement((ledger.trial.W/'observe/23121309.uart.bin').read_bytes(),sealed['result'])


if __name__ == '__main__':
    need(len(sys.argv)==1,'sealed RS01 replay only')
    print(json.dumps(review(),indent=2,sort_keys=True,allow_nan=False))
