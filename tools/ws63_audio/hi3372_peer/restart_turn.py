"""Offline TURN v1, one protected 309 restart. No board, launch or acceptance decision."""
from collections import Counter
from hashlib import sha256
import re
import struct

import restart_slots_ledger as ledger
from tx_retire_track import relative_tick

need, retire = ledger.need, ledger.retire
q, maps = retire.q, retire.review.maps
MASK = (1<<30)-1
CAPACITY, PER_LINE = 768, 6
ROW = struct.Struct('>6H')
HEADER = re.compile(rb'\[AUDIOPCM\] RX_TURN version=1 parent=1 handle=1 install=1 '
                    rb'count=([1-9][0-9]{0,2}) capacity=768 errors=0 overflow=0 words=6 irq=0\r?\n')
BLOCK = re.compile(rb'\[AUDIOPCM\] RX_TURN_BLOCK offset=(0|[1-9][0-9]{0,2}) data=([0-9a-f]{24,144})\r?\n')


def _row(e, words):
    """ws63_vendor_turn.c stores TX first-clock observations by PROGRAM event."""
    status,rx,hi,lo,walk,first = words
    end = (rx>>13)&3
    from_rx,rx10 = bool(rx&0x800),bool(rx&0x1000)
    need(end in (1,2) and rx&0x8000 and (not from_rx or rx10) and
         status&maps.RXPD_DONE and hi&0xc000==0x4000,'TURN missing RXPD, END, STAT or impossible dispatch')
    sig,raw11 = status&(maps.RXPD_DONE|maps.RXPD_MASK),rx&0x7ff
    if sig==maps.RXPD_DONE:
        need(raw11 in (0,324),'TURN unexpected clean 320-byte profile length')
        label = 'clean_nonzero' if raw11 else 'clean_zero'
    else:
        label = f'0x{sig:04x}/{raw11}'
    tx = None
    if walk or first:
        ticket,mode = walk&1023,(walk>>10)&1
        reject,ready,other = (bool(walk&flag) for flag in (0x1000,0x2000,0x4000))
        age,delta = (first>>14)&1,(first&0x3fff)-8192
        need(walk&0x800 and first&0x8000 and 1<=ticket<=600 and not (reject and ready) and
             (mode or not (reject or ready or other)) and (not (reject or ready) or delta<0),
             'TURN invalid first word, ticket, mode or predicate')
        tx = dict(ticket=ticket,mode=mode,first_word=first,walk_word=walk,first_age=age,
                  first_event=e+age,first_minus_deadline_ticks=delta,
                  selected_predicate=1 if ready else 0 if reject else None,
                  other_head=other,other_free=bool(walk&0x8000))
    return dict(event=e,words=list(words),status=status,signature=sig,raw11=raw11,category=label,
                rx10=rx10,rx_from_10=from_rx,end_code=7+end,
                stats_shifted_tick=((hi&0x3fff)<<16)|lo,walk=tx)


def decode(raw):
    """Strict framing and word semantics only. crosscheck() binds both devices and both generations."""
    need(type(raw) is bytes and b'TX_FLUSH_FIRST_' not in raw,'TURN exact UART or mixed first-clock profile')
    lines = raw.splitlines(keepends=True)
    pos = [i for i,x in enumerate(lines) if b'RX_TURN' in x]
    need(pos and len(pos)==raw.count(b'RX_TURN') and pos[0]>=2 and pos[-1]+1<len(lines) and
         pos==list(range(pos[0],pos[-1]+1)) and lines[pos[0]-2].startswith(b'[AUDIOPCM] TX_RETIRE_BLOCK ')
         and lines[pos[0]-1].startswith(b'[AUDIOPCM] TX_PD10_SCOPE ') and
         raw.count(b'TX_PD10_SCOPE')==raw.count(b'[AUDIOPCM] TX_LEDGER ')==1 and
         lines[pos[-1]+1].startswith(b'[AUDIOPCM] TX_LEDGER '),'TURN block boundary or order')
    head = HEADER.fullmatch(lines[pos[0]])
    need(head,'TURN version, ownership, capacity, overflow or errors')
    n = int(head[1])
    need(n<=CAPACITY and len(pos)==1+(n+PER_LINE-1)//PER_LINE,'TURN count or block total')
    rows = []
    for at in pos[1:]:
        m = BLOCK.fullmatch(lines[at])
        need(m and int(m[1])==len(rows) and len(m[2])==2*ROW.size*min(PER_LINE,n-len(rows)),
             'TURN offset, order or extent')
        for words in ROW.iter_unpack(bytes.fromhex(m[2].decode('ascii'))):
            rows.append(_row(len(rows),words))
    ids = [r['walk']['ticket'] for r in rows if r['walk']]
    need(ids==list(range(1,len(ids)+1)), 'TURN non-contiguous or duplicate ticket')
    return dict(version=1,parent=1,handle=1,installation=1,count=n,uart_sha256=sha256(raw).hexdigest(),
                events=rows)


def _pd10(raw,tx):
    bins = Counter((r['r10']>>7)&3 for r in tx)
    n = len(tx)
    expected = dict(version=1,parent=1,epoch=1,handle=1,rows=n,omitted=0,returned=n,
                    m000=bins[0],m080=bins[1],m100=bins[2],m180=bins[3],irq=0)
    line = b'[AUDIOPCM] TX_PD10_SCOPE '+b' '.join(f'{k}={v}'.encode() for k,v in expected.items())
    need(line in raw.splitlines(),'TURN TX_PD10_SCOPE and returned TX words disagree')
    return expected


def _tickets(events,tx):
    """First raw observation and last raw return stay separate even when E is unchanged."""
    active = [row for row in events if row['walk']]
    need(len(active)==len(tx) and tx,'TURN ticket coverage')
    tickets = []
    for row,r in zip(active,tx,strict=True):
        w = row['walk']
        e,f,z = row['event'],w['first_event'],r['retire_event']
        need(w['ticket']==r['ticket']==len(tickets)+1 and e==r['event'] and
             e<=f<=z<len(events) and r['flags']==255 and 0<=r['adjusted']<=MASK and
             0<=r['deadline']<1<<32,'TURN ticket, first event, clock witness or retirement')
        # The full native deadline may carry high bits. Apply the 30-bit mask only to tick arithmetic.
        tick = (r['deadline']+w['first_minus_deadline_ticks'])&MASK
        elapsed = relative_tick(r['adjusted'],tick)
        # Both samples have the same guarded shift if the programmed event did not change.
        # Between STARTs a correction is allowed. Do not test elapsed across such a change.
        need(e!=z or elapsed>=0,'TURN last clock before first within programmed event')
        if w['selected_predicate']==1:
            need((z,r['adjusted'])==(f,tick),'TURN ready node not returned by the first walk')
        if w['other_free']:
            need(tickets and tickets[-1]['event']==e-1 and
                 (tickets[-1]['retire_event'],tickets[-1]['adjusted'])==(f,tick),
                 'TURN other free not the preceding ticket on this walk')
        tickets.append(dict(r,**{k:v for k,v in w.items() if k!='ticket'},first_shifted_tick=tick,
            first_minus_stats_ticks=relative_tick(tick,events[f]['stats_shifted_tick']),
            retire_minus_first_ticks=elapsed,
            retire_minus_deadline_ticks=relative_tick(r['adjusted'],r['deadline']),
            end_code=row['end_code'],rx_from_10=row['rx_from_10'],category=row['category']))
    return tickets


def _population(events,prefix,census,mapped):
    labels = [r['category'] for r in events]
    need(len(events)==census['descriptors'] and len(prefix)==census['kept'] and
         labels[:len(prefix)]==prefix and Counter(labels)==Counter(census['total']),
         'TURN event extent, retained RX prefix or full RX histogram')
    need(mapped==[e for e,k in enumerate(labels) if k=='clean_nonzero'],
         'TURN clean nonzero versus T formal callback event map')


def _sparse(raw,events):
    """Sparse native rows came from the same RXPD read. Never synthesize an unretained status."""
    rows = retire.review.media.ws63(raw)
    first = {}
    for r in events:
        first.setdefault(r['category'],r['event'])
    for tag in ('RXPD_HEAD','RXPD_ERROR'):
        for sample in rows.get(tag,[]):
            e = sample['event']
            need(0<=e<len(events) and sample['n']==e+1,'TURN RXPD ordinal')
            ledger.fields(events[e],status=sample['status'],raw11=sample['raw11'])
            need(tag=='RXPD_HEAD' or e==first[events[e]['category']],'TURN RXPD first bin')
    if b'RX_STAMP' in raw:
        codes = [r['signature'] for r in events]
        _,counts,selected,overflow = maps.stamp_selection(
            dict(codes=codes,legend={k:dict(signature=k) for k in set(codes)}))
        q._one(raw,'RX_STAMP_SCOPE',version=1,result=0,generation=1,handle=1,descriptors=len(events),
               **counts,missing=0,sampled=len(selected),overflow=overflow)
        for i,a in enumerate(q._rows(raw,'RX_STAMP_ROW',len(selected))):
            e = selected[i]
            ledger.fields(a,i=i,n=e+1,event=e,scheduled=e,status=events[e]['status'])


def _native(raw,events,rx,t):
    """Cross-check the old, independent prefix and full census. No inferred error positions."""
    prefix,span,census = retire._coverage(raw,rx)
    n = len(events)
    q._one(raw,'CTRL NATIVE_EVENT_FENCE',version=1,parent=1,child=1,role=1,handle=1,
           installation=1,result=0,next=n,settled=n,normal=n,late=0,skipped=0,cancelled=0,
           active=0,pending=0,fault=0)
    axes = ledger.receive_axis(prefix,census,span,t['windows'])
    mapped = [e for w in t['windows'] for _,e in w['map']['t_seq_by_ramp']]
    _population(events,prefix,census,mapped)
    _sparse(raw,events)
    err = [r['event'] for r in events if r['signature']!=maps.RXPD_DONE]
    phase = q._one(raw,'RX_PHASE',errors=len(err),bit0=sum(r['status']&1 for r in events))
    if err:
        ledger.fields(phase,first=err[0]+1,first_event=err[0],last=err[-1]+1,last_event=err[-1])
    regular = [e for e in range(n) if e<4 or not (e+1)%32][:16]
    ledger.fields(phase,samples=len(regular))
    for tag,positions in (('RX_PHASE_ROW',regular),('RX_ERROR_ROW',err[:4])):
        for i,a in enumerate(q._rows(raw,tag,len(positions))):
            e = positions[i]
            ledger.fields(a,i=i,n=e+1,event=e,scheduled=e,status=events[e]['status'])
    for axis,w in zip(axes,t['windows'],strict=True):
        lo,hi = axis['first'],axis['end_exclusive']
        for e in range(lo,hi):
            events[e]['g_window'] = w['generation']
            events[e]['g_index'] = e-lo
        for i,e in w['map']['t_seq_by_ramp']:
            events[e]['t_callback_index'] = i
    return [dict(number=i+1,first=a['first'],end_exclusive=a['end_exclusive']) for i,a in enumerate(axes)]


def crosscheck(raw,result):
    """Same sealed inputs as restart_slots_ledger.summarize(result, raw). No mutation or capture."""
    data = decode(raw)
    led = ledger.summarize(result,raw)
    j = result['joint']
    t = j['t']
    events = data['events']
    instant = t['identity']['instant']
    need(0<=instant<=MASK,'TURN native instant')
    for r in events:
        nominal = (instant+80*r['event'])&MASK
        r.update(nominal_tick=nominal,stats_minus_nominal_ticks=relative_tick(r['stats_shifted_tick'],nominal),
                 g_window=None,g_index=None,t_callback_index=None)
    axes = _native(raw,events,j['native_rx'],t)
    tx = t['retire_track']['rows']
    pd10 = _pd10(raw,tx)
    tickets = _tickets(events,tx)
    for row,item in zip(tickets,[r for w in led['windows'] for r in w['tickets']],strict=True):
        ledger.fields(item,ticket=row['ticket'],event=row['event'],retire_event=row['retire_event'])
        row.update(index=item['index'],head_relation=item['head'],g_dli=item['g_dli'],g_consumed=item['g_consumed'])
    return dict(data,tickets=tickets,tx_pd10=pd10,rx_axes=axes,instant=instant,
                scope='TURN shifted native coarse ticks modulo 2^30, 125 us each. Modes and predicate calls '
                      'belong to the first observed walk only. T receive axes assume unchanged sequence '
                      'offsets. Error lengths may be stale. No RF time, ACK, causality or acceptance verdict.')
