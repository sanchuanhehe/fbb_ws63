"""Retired P0 RXPD overflow supplement. The original histogram stays FAIL.

Caller verifies the original UART/turn transport and both image/boot identities.
No TURN transport repair, per-packet RF attribution or acceptance decision.
"""
from collections import Counter
from hashlib import sha256

import restart_turn as turn

q, maps, media = turn.q, turn.maps, turn.retire.review.media
need, fields = turn.need, turn.ledger.fields
UART = '4ac8f2412581727d2be528b3c361c5b51467006c869dff2e168045ed50daafbe'
N, K, BINS = 726, 384, 8


def _projection(raw, decoded):
    """Only compare the supplied TURN rows with literal UART words. Never omit a block."""
    fields(decoded, version=1, parent=1, handle=1, installation=1, count=N, uart_sha256=sha256(raw).hexdigest())
    q._one(raw, 'RX_TURN', version=1, parent=1, handle=1, install=1, count=N, capacity=768, errors=0,
           overflow=0, words=6)
    events = decoded['events']
    need(len(events)==N and turn.PER_LINE==6, 'TURN count')
    blocks = [line for line in raw.splitlines() if b'RX_TURN_BLOCK' in line]
    encoded = []
    for e,r in enumerate(events):
        w = r['words']
        need(len(w)==6 and all(type(x) is int and 0<=x<=65535 for x in w), 'TURN words')
        status, length = w[0], w[1]&2047
        sig = status & (media.RXPD_DONE|media.RXPD_MASK)
        need(status & media.RXPD_DONE, 'TURN missing DONE')
        if sig == media.RXPD_DONE:
            need(length in (0,324), 'TURN clean raw11')
            category = 'clean_nonzero' if length else 'clean_zero'
        else:
            category = f'0x{sig:04x}/{length}'
        fields(r,event=e,status=status,signature=sig,raw11=length,category=category)
        encoded.append(turn.ROW.pack(*w).hex())
    need(blocks==[f'[AUDIOPCM] RX_TURN_BLOCK offset={i} data={"".join(encoded[i:i+6])}'.encode()
                  for i in range(0,N,6)], 'TURN original block mismatch')
    return events


def _fold(raw, decoded):
    events = _projection(raw, decoded)
    rows = media.ws63(raw)
    fields(rows, boundary_accounted=True, length_accounted=True, rxpd_accounted=False)
    base = dict(version=1,result=0,generation=1,handle=1,cookie=1)
    s = q._one(raw,'RXPD_SCOPE',**base,descriptors=N,missing=0,head=16,omitted=N-16,bins=BINS,overflow=2)
    q._one(raw,'CTRL NATIVE_EVENT_FENCE',version=1,parent=1,child=1,role=1,handle=1,installation=1,
           result=0,next=N,settled=N,normal=N,late=0,skipped=0,cancelled=0,active=0,pending=0,fault=0)
    head, bins = rows['RXPD_HEAD'], rows['RXPD_ERROR']
    need(len(head)==16 and len(bins)==BINS and [r['n'] for r in head]==list(range(1,17)), 'RXPD extent')
    need(all(r['done'] and r['rejected'] for r in bins), 'RXPD bin is not a rejection')
    for r in bins:
        if r['n']<=16:
            fields(r,**head[r['n']-1])
    # Replay rxpd_classify in acquisition order. A never-retained key consumes
    # one overflow count on *each* hit. It does not acquire a ninth code.
    legend = {'1':'clean_zero','2':'clean_nonzero'}
    seen, errors, statuses, omitted, codes = {}, Counter(), Counter(), [], []
    rejected, clean, error_or = [], [], 0
    for r in events:
        label, event = r['category'], r['event']
        if r['signature']==media.RXPD_DONE:
            code = '2' if r['raw11'] else '1'
            if r['raw11']:
                clean.append(event)
        else:
            rejected.append(event)
            errors[label]+=1
            statuses[r['signature']]+=1
            error_or |= r['status']
            if label not in seen and len(seen)<BINS:
                i=len(seen)
                fields(bins[i], n=event+1,event=event,status=r['status'],signature=r['signature'],raw11=r['raw11'])
                seen[label]=format(i+3,'x')
                legend[seen[label]]=label
            code=seen.get(label,'0')
            if code=='0':
                omitted.append(dict(n=event+1,event=event,status=r['status'],signature=r['signature'],
                                    raw11=r['raw11'],word=None,index=None))
        if event<K:
            codes.append(code)
    need(len(seen)==BINS and len(omitted)==s['overflow'] and '0' not in codes, 'overflow selection')
    need([r['count'] for r in bins]==[errors[k] for k in seen] and
         sum(r['count'] for r in bins)+len(omitted)==len(rejected), 'RXPD first-eight counts')
    bad=len(rejected)
    nz=len(clean)
    empty=N-bad-nz
    need(nz and events[0]['category']=='clean_zero', 'P0 clean length positions')
    b=q._one(raw,'RX_BOUNDARY',**base,valid=N-bad,zero=empty,lt4=0,four=0,gt4=nz,first_gt4=324,
             event=clean[0],forwarded=nz,unowned=0,no_content=empty,ambiguous=0)
    length=q._one(raw,'RX_LENGTH',**base,queried=N-bad,returned_zero=empty,unchanged=empty,minus_four=nz,
                  other=0,first_raw=0,first_returned=0,event=0,nonzero=320,nonzero_event=clean[0])
    track=q._one(raw,'RX_EVENT_TRACK',version=1,generation=1,handle=1,cookie=1,first=0,
                 descriptors=N,kept=K,capacity=K,discontinuities=0,overflow=N-K)
    edge=q._one(raw,'RX_EDGE_SCOPE',version=1,generation=1,handle=1,cookie=1,descriptors=N,first_n=clean[0]+1,ambiguous=0)
    native=q._one(raw,'RX_NATIVE',descriptors=N,errors=bad,valid=N-bad,masked=bad,missing_done=0,queued=nz,
                  delivered=nz,released=nz,overflow=0,invalid=0,stale=0,used=0,error_or=error_or,
                  first_error=events[rejected[0]]['status'],last_status=events[-1]['status'])
    ph=q._one(raw,'RX_PHASE',result=0,generation=1,descriptors=N,errors=bad,missing_done=0,saturated=0,
              group_ticks=80,event_step=1,bit0=sum(r['status']&1 for r in events),samples=16,first=rejected[0]+1,
              last=rejected[-1]+1,first_event=rejected[0],last_event=rejected[-1])
    err=q._one(raw,'RX_ERROR',result=0,generation=1,seen=bad,samples=4,omitted=bad-4)
    status=q._one(raw,'RX_STATUS',version=1,result=0,generation=1,handle=1,descriptors=N,errors=bad,missing_done=0,
                  bins=len(statuses),overflow=0,saturated=0,mask=media.RXPD_MASK,done=media.RXPD_DONE)
    q._ordered(b,length,s,track,edge,native,ph,err,status)
    expected=[dict(i=i,signature=k,count=v,irq=0) for i,(k,v) in enumerate(statuses.items())]
    need(rows['RX_STATUS_BIN']==expected, 'RX_STATUS order or count')
    # Strict literal scope, ordering and continuity, including the 384-entry
    # original event prefix. No extension of that prefix from TURN.
    def literal(tag,row):
        keys=media.RXPD_FIELDS[tag].split() if tag in media.RXPD_FIELDS else list(row)
        return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={row[k]}' for k in keys)).encode()
    codes=''.join(codes)
    dump=[literal('RXPD_SCOPE',s)]+[literal(tag,r) for tag in ('RXPD_HEAD','RXPD_ERROR') for r in rows[tag]]
    dump+=[literal('RX_EVENT_TRACK',track)]+[f'[AUDIOPCM] RX_EVENT_BLOCK offset={i} codes={codes[i:i+64]}'.encode()
                                           for i in range(0,K,64)]
    need(raw[length.stop:edge.at].splitlines()==dump and raw.count(b'RXPD_')==25 and raw.count(b'RX_EVENT_')==7,
         'RXPD or prefix block framing')
    need(raw[status.stop:].splitlines()[:len(expected)]==[literal('RX_STATUS_BIN',x) for x in expected]
         and raw.count(b'RX_STATUS_BIN')==len(expected),'RX_STATUS bin framing')
    phase=q._rows(raw,'RX_PHASE_ROW',16)
    error_rows=q._rows(raw,'RX_ERROR_ROW',4)
    for group,positions in ((phase,list(range(4))+list(range(31,K,32))), (error_rows,rejected[:4])):
        for i,(row,e) in enumerate(zip(group,positions,strict=True)):
            fields(row,i=i,n=e+1,event=e,scheduled=e,status=events[e]['status'])
    samples=maps.sampled_events(rows,phase,error_rows)
    for e,item in samples.items():
        fields(events[e],status=item['status'])
    need(raw.count(b'RX_STAMP_SCOPE ')==1, 'P0 sparse stamp scope')
    turn._sparse(raw,events)
    return dict(descriptors=N,kept=K,not_positioned=N-K,histogram_verified=False,rxpd_accounted=False,
                turn_census_verified=True,overflow_rows=omitted,legend=legend,codes=codes,errors=dict(errors),
                clean_empty=empty,clean_nonempty=nz,length=dict(length),rejected_8010_raw324=errors['0x8010/324'],
                status_bins=expected,uart_sha256=decoded['uart_sha256'],
                scope='P0 TURN-assisted census only. Original RXPD overflow FAIL retained. No RF or media verdict.')


def supplement(raw,decoded):
    """Require the pinned original raw UART and the caller's strictly verified TURN result."""
    need(type(raw) is bytes and sha256(raw).hexdigest()==UART,'not the sealed P0 UART')
    return _fold(raw,decoded)
