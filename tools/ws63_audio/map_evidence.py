"""Strict native map transaction evidence; not IOB SED/PCM success."""
import re

FIELDS=('sample','result','generation','revision','instant','queued','refreshed',
        'pre','effective','acked','late','failed','approved','seen_pre','seen_effective')
PATTERN=(rb'MAP '+b' '.join(f.encode()+(rb'=(-?\d+)' if f=='result' else rb'=(\d+)') for f in FIELDS)+
         rb' old=([0-9a-f]{20}) new=([0-9a-f]{20}) scope=native-transaction-not-child-map irq=0\r?\n')


def map_records(data,tag=b'MAP'):
    rows=[]
    for match in re.findall(PATTERN.replace(b'MAP ',tag+b' ',1),data):
        row=dict(zip(FIELDS,map(int,match[:len(FIELDS)])))
        row.update(old=match[-2].decode(),new=match[-1].decode())
        rows.append(row)
    return rows


def transaction_complete(r,role):
    return (r['result']==0 and r['approved']==1 and r['failed']==0 and
        r['queued']+r['late']>0 and (r['late']>0 or (r['pre']>0 and r['effective']>0 and
        r['seen_pre']==1 and r['seen_effective']==1)) and (role==1 or r['acked']>0))


def map_transaction_checks(data,role,parents,references):
    rows=map_records(data)
    checks={'map_record_count':len(rows)==2 and data.count(b'] MAP ')==2,
            'map_record_fields':False,'map_native_completion':False,'map_committed_matches':False}
    if len(rows)!=2 or len(parents)!=2 or len(references)!=2:
        return checks,rows
    checks['map_record_fields']=all(r['sample']==n+1 and r['result'] in (0,-4) and
        (r['result']==-4 or (r['generation']==1 and r['revision']>0 and 0<=r['instant']<2**30 and
         r['failed']==0 and r['approved'] in (0,1))) for n,r in enumerate(rows))
    r=rows[-1]
    checks['map_native_completion']=transaction_complete(r,role)
    checks['map_committed_matches']=(r['result']==0 and int(r['new'],16)!=0 and
        r['new']==parents[-1]['wire_map'] and 0<=(references[-1]['remote']-r['instant'])%2**30<8000)
    return checks,rows


def map_pair_matches(boards):
    rows=[b.get('map_transactions',[]) for b in boards.values()]
    return (len(rows)==2 and all(len(r)==2 for r in rows) and
            rows[0][-1]['result']==rows[1][-1]['result']==0 and
            rows[0][-1]['instant']==rows[1][-1]['instant'] and
            rows[0][-1]['new']==rows[1][-1]['new'] and rows[0][-1]['old']==rows[1][-1]['old'])


def classification_checks(data,role,rows,*,adaptive=False):
    """Submission, actual Host completion and resulting map are separate gates."""
    submitted=re.findall(rb'MAP_SUBMIT result=0 generation=1 map=([0-9a-f]{20}) irq=0\r?\n',data)
    completed=re.findall(rb'MAP_COMPLETE generation=1 result=0 native=0 controller=0 length=4 irq=0\r?\n',data)
    if role==1:
        return {'map_no_T_classification':not submitted and not completed and
                b'MAP_SUBMIT ' not in data and b'MAP_COMPLETE ' not in data}
    effect=False
    if len(submitted)==1 and len(rows)==2:
        requested=int(submitted[0],16); old=int(rows[-1]['old'],16); new=int(rows[-1]['new'],16)
        # Pinned lm_gle_req_map_upd_act copies Host classification then invokes
        # lm_chnl_scan_get_gle_chnl_map: air-use/scan may remove more channels.
        # Keep a strict exclusion test, not equality to a requested final map.
        # Minimum-channel compensation outside the request is NOT accepted by
        # this test profile and needs a separate explicitly instrumented test.
        allowed=int('feffbfffffffffffff3f',16)
        request_valid=(requested&~allowed==0 and requested.bit_count()>=2) if adaptive else submitted[0]==b'00ffbfffffffffffff3f'
        effect=(request_valid and (adaptive or old&~requested!=0) and
                new&~requested==0 and new.bit_count()>=2 and old!=new)
    return {'map_host_submission':len(submitted)==1 and data.count(b'MAP_SUBMIT ')==1,
            'map_host_completion':len(completed)==1 and data.count(b'MAP_COMPLETE ')==1,
            'map_requested_exclusions_applied':effect}


def startup_sync_checks(data,role,frames):
    counts=re.findall(rb'IOB_RX_COUNTS descriptors=(\d+) valid=(\d+) errors=(\d+) last_status=(\d+) irq=0\r?\n',data)
    clocks=re.findall(rb'IOB_CLOCK adjustments=(\d+) acquisition=(\d+) irq=0\r?\n',data)
    events=[tuple(map(int,m)) for m in re.findall(rb'IOB_EVENT sample=(\d+) local=(\d+) fine=(\d+) event=(\d+) data_id=(\d+) window=(\d+) offset=(\d+) irq=0\r?\n',data)]
    checks={'live_rx_accounting':False,'live_acquisition_transition':False,'live_hopping_clock_continuity':False}
    if len(counts)==1 and data.count(b'] IOB_RX_COUNTS ')==1:
        total,valid,errors,status=map(int,counts[0])
        checks['live_rx_accounting']=(total==valid+errors and valid==frames and errors==0 and
                                      status&0x8000!=0 and status&0x3b3f==0)
    if len(events)!=8 or data.count(b'] IOB_EVENT ')!=8 or len(clocks)!=1 or data.count(b'] IOB_CLOCK ')!=1:
        return checks
    checks['live_acquisition_transition']=(tuple(map(int,clocks[0]))==((1,1) if role else (0,0)) and
        all(n==event==data_id==i and 0<=tick<2**30 and 0<=fine<125 and
            window==(80 if role and i>=2 else 0x8008) for i,(n,tick,fine,event,data_id,window,offset) in enumerate(events)))
    # An anchor move must preserve native hopping time, including30-bit wrap.
    checks['live_hopping_clock_continuity']=all(
        ((b[1]+b[6])-(a[1]+a[6]))%2**30==80 for a,b in zip(events,events[1:]))
    return checks


def live_map_checks(data,role,convert_map):
    fields=('sample','generation','events','switches','revision','instant','ref','age','begin','fault','frames')
    pattern=(rb'IOB_MAP '+b' '.join(f.encode()+rb'=(-?\d+)' for f in fields)+
             rb' map=([0-9a-f]{20}) irq=0 scope=installed-map-empty-frames\r?\n')
    samples=[dict(zip(fields,map(int,m[:-1])),map=m[-1].decode()) for m in re.findall(pattern,data)]
    rows=map_records(data,b'LIVE_MAP')
    checks={'live_map_records':len(samples)==len(rows)==2 and data.count(b'] IOB_MAP ')==2 and data.count(b'] LIVE_MAP ')==2,
            'live_map_fields':False,'live_map_transition':False,'live_map_native_transaction':False,
            'live_map_event_installation':False,'live_map_receive_continues':False,'live_map_order':False}
    checks.update(classification_checks(data,role,rows,adaptive=True))
    if len(samples)!=2 or len(rows)!=2:return checks,samples,rows
    a,b=samples;r=rows[-1]
    checks.update(startup_sync_checks(data,role,b['frames']))
    checks['live_map_fields']=all(s['sample']==i+1 and s['generation']==1 and s['events']>0 and
        s['ref']>0 and 0<=s['age']<=100000 and 0<=s['begin']<2**30 and s['fault']==0 for i,s in enumerate(samples))
    checks['live_map_transition']=(b['switches']>a['switches'] and b['revision']>a['revision'] and a['map']!=b['map'])
    if role==0:
        requested=re.findall(rb'MAP_SUBMIT result=0 generation=1 map=([0-9a-f]{20}) irq=0\r?\n',data)
        checks['live_requested_exclusions']=False
        if len(requested)==1:
            mask=int.from_bytes(convert_map(bytes.fromhex(requested[0].decode())),'little')
            checks['live_requested_exclusions']=(int.from_bytes(bytes.fromhex(a['map']),'little')&~mask!=0 and
                int.from_bytes(bytes.fromhex(b['map']),'little')&~mask==0)
    checks['live_map_native_transaction']=(r['generation']==1 and transaction_complete(r,role) and
        r['revision']>rows[0]['revision'] and r['sample']==2 and rows[0]['sample']==1)
    checks['live_map_event_installation']=(b['revision']==r['revision'] and b['instant']==r['instant'] and
        b['map']==convert_map(bytes.fromhex(r['new'])).hex() and 0<=(b['begin']-r['instant'])%2**30<24000)
    checks['live_map_receive_continues']=(b['frames']>=a['frames']+50 and b['events']>=a['events']+50 and b['ref']>a['ref'])
    positions=[data.find(b'] IOB_OBSERVED '),data.find(b'] IOB_MAP sample=1 '),data.find(b'] IOB_MAP sample=2 '),data.find(b'] IOB_END ')]
    checks['live_map_order']=all(p>=0 for p in positions) and positions==sorted(positions)
    if role==0:
        checks['live_map_order'] &= positions[1]<data.find(b'] MAP_SUBMIT ')<data.find(b'] MAP_COMPLETE ')<positions[2]<data.find(b'] IOB_STOP_SUBMIT ')<positions[3]
    return checks,samples,rows


def event_map_checks(data, role, lifecycle):
    """Bounded first-eight programmed maps; never PCM or clock calibration proof."""
    header_fields = 'generation role anchor group count events fault'.split()
    headers = list(re.finditer(rb'IOB_EVENT_MAPS generation=(\d+) role=(\d+) anchor=(\d+) group=(\d+) count=(\d+) events=(\d+) fault=(-?\d+) irq=0\r?\n', data))
    fields = 'sample local event remote fine revision instant ref age span before after native'.split()
    pattern = rb'IOB_EVENT_MAP ' + b' '.join(f.encode()+(rb'=(-?\d+)' if f=='native' else rb'=(\d+)') for f in fields) + rb' map=([0-9a-f]{20}) irq=0\r?\n'
    matches = list(re.finditer(pattern,data))
    checks = {'event_map_count':len(headers)==data.count(b'IOB_EVENT_MAPS ')==1 and len(matches)==data.count(b'IOB_EVENT_MAP ')==8,
              'event_map_fields':False,'event_map_order':False}
    if not checks['event_map_count']:return checks,{}
    h=dict(zip(header_fields,map(int,headers[0].groups())))
    rows=[dict(zip(fields,map(int,m.groups()[:-1])),map=m.groups()[-1].decode()) for m in matches]
    valid=(h['generation']==1 and h['role']==role and h['count']==8 and h['events']>=8 and h['fault']==0 and
           h['group']==80 and h['anchor']==lifecycle.get('start',{}).get('remote') and 0<=h['anchor']<2**30)
    for i,r in enumerate(rows):
        delta=(r['remote']-h['anchor'])%2**30
        if delta>=2**29:delta-=2**30
        offset=delta*125+r['fine'];period=h['group']*125
        index=(offset+period//2)//period if period else -1
        r['group_index']=index;r['offset_us']=offset-index*period
        valid=valid and (r['sample']==i and 0<=r['local']<2**30 and 0<=r['remote']<2**30 and r['event']<65536 and
            0<=r['fine']<125 and 0<=r['instant']<2**30 and r['ref']>0 and r['age']<=100000 and
            r['span']==(6000 if role==0 else 6500) and r['before']==r['after']==1 and r['native']==0 and
            0<int.from_bytes(bytes.fromhex(r['map']),'little')<2**76 and abs(r['offset_us'])<=1000 and index==i)
    checks['event_map_fields']=bool(valid)
    checks['event_map_order']=(0<=data.find(b'IOB_OWNER_CLOSED ')<headers[0].start()<matches[0].start() and
        all(a.end()<=b.start() for a,b in zip(matches,matches[1:])) and matches[-1].end()<=data.find(b'[AUDIOCTRL] IOB_END '))
    return checks,{'header':h,'samples':rows}


def event_map_pair_matches(boards):
    """Same negotiated group, G-reference window and installed SED bits.

    Local revision numbers need not agree. This strengthens evidence but does
    not waive construction-map equality or prove all subsequent RF events.
    """
    rows=[b.get('event_maps',{}) for b in boards.values()]
    if len(rows)!=2 or not all(rows):return False
    a,b=rows
    if (a['header']['anchor'],a['header']['group'])!=(b['header']['anchor'],b['header']['group']):return False
    if sorted([a['header']['role'],b['header']['role']])!=[0,1]:return False
    if len(a['samples'])!=8 or len(b['samples'])!=8:return False
    return all(x['group_index']==y['group_index']==i and x['map']==y['map'] and
               abs(x['offset_us']-y['offset_us'])<=1000 and x['before']==x['after']==y['before']==y['after']==1 and
               x['native']==y['native']==0 for i,(x,y) in enumerate(zip(a['samples'],b['samples'])))
