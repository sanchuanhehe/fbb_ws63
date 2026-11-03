"""Bounded multi-channel reconfiguration observation; never whole PCM/M5 acceptance.

Consume actual channel scope markers, not invented generation changes or an
edited single-channel transcript. Retirement remains distinct from air result.
"""
import re
import struct
import zlib
from pcm_profile import wire_matches
from pcm_session_evidence import tx_credit_checks
from pcm_observation_evidence import tx_residency_observation


def _rows(data,prefix,fields,hex_fields=()):
    names=fields.split();pattern=re.escape(prefix)+b' '+b' '.join(
        k.encode()+ (rb'=([0-9a-f]+)' if k in hex_fields else rb'=(\d+)') for k in names)+rb' irq=0\r?\n'
    rows=[]
    for m in re.finditer(pattern,data):
        r={k:(v.decode() if k in hex_fields else int(v)) for k,v in zip(names,m.groups())}
        r['_at']=m.start();rows.append(r)
    return rows,len(rows)==data.count(prefix+b' ')


def reconfiguration_observation(data,node,duration_ms,period_switch=False):
    periods=[10000,20000,10000] if period_switch is True else [10000,10000]
    count=len(periods)
    checks={'input':node in (1,2) and type(period_switch) is bool and type(duration_ms) is int and 1000<=duration_ms<=86400000 and duration_ms%(20 if period_switch else 10)==0}
    contract,ok=_rows(data,b'[AUDIOPCM] RECONFIGURE_CONTRACT','cycles parent period_us pcm_reconfigure')
    checks['contract']=ok and len(contract)==1 and all(contract[0][k]==v for k,v in
        [('cycles',count),('parent',1),('period_us',10000),('pcm_reconfigure',1)])
    events,ok=_rows(data,b'[AUDIOPCM] EVENT','type op result state sync generation')
    sequence=[(0,1,1)]
    for i in range(count):
        g=2*i+1
        if i and node==2:sequence += [(5,0,g),(0,1,g)]
        sequence += [(1,2,g),(2,3,g),(3,4,g),(4,3,g+1)]
    sequence += [(5,0,2*count+1)]
    if period_switch:
        marker=b'[AUDIOPCM] PERIOD_SWITCH_CONTRACT periods_us=10000,20000,10000 bytes=320,640,320 pcm_period_switch=1 irq=0'
        checks['period_switch_contract']=sum(line.rstrip(b'\r\n')==marker for line in data.splitlines(True))==data.count(b'[AUDIOPCM] PERIOD_SWITCH_CONTRACT ')==1
    checks['public_lifecycle']=ok and [(r['op'],r['state'],r['generation']) for r in events]==sequence and all(r['type']==r['result']==r['sync']==0 for r in events)
    scopes,ok=_rows(data,b'[AUDIOCTRL] SERVICE_CHANNEL_SCOPE','generation epoch')
    checks['three_channel_scopes' if period_switch else 'two_channel_scopes']=ok and len(scopes)==count and all(r['generation']==1 and r['epoch']>0 for r in scopes) and all(a['epoch']<b['epoch'] for a,b in zip(scopes,scopes[1:]))
    channels=[]
    for i,s in enumerate(scopes):
        chunk=data[s['_at']:scopes[i+1]['_at'] if i+1<len(scopes) else len(data)]
        # READY places irq before wire/map, unlike the regular numeric records.
        ready=list(re.finditer(rb'SERVICE_CHANNEL_READY generation=1 epoch=(\d+) role=([01]) handle=(\d+) associated=3 tx=1 rx=1 observed_generation=1 status=(\d+) irq=0 wire=([0-9a-f]{112}) map=([0-9a-f]{20})\r?\n',chunk))
        retired=list(re.finditer(rb'SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued=(\d+) term_ack=(\d+) term_rx=(\d+) term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0\r?\n',chunk))
        c={'epoch':s['epoch'],'ready':len(ready)==chunk.count(b'SERVICE_CHANNEL_READY ')==1,
           'retired':len(retired)==chunk.count(b'SERVICE_CHANNEL_RETIRED ')==1,'wire_valid':False,'order':False,
           'tx':tx_credit_checks(chunk),'wire':None,'map':None,'termination':None}
        if c['ready']:
            q=ready[0];c.update(wire=q[5].decode(),map=q[6].decode(),role=int(q[2]))
            status=int(q[4]);c['wire_valid']=int(q[1])==s['epoch'] and int(q[3])<256 and status<65536 and bool(status&0x8000) and not status&0x3b3f and int(c['map'],16)!=0 and i<count and wire_matches(c['wire'],periods[i])
            if c['retired']:
                c['ready_at']=s['_at']+q.start();c['retired_at']=s['_at']+retired[0].start()
                c['order']=q.start()<retired[0].start()<chunk.find(b'[AUDIOPCM] TX_LEDGER ')
                c['termination']=list(map(int,retired[0].groups()))
        c['tx']['same_parent']=all(r['generation']==1 for r in c['tx']['ledgers'])
        if b'[AUDIOPCM] TX_RESIDENCY ' in chunk and i<count:
            c['residency']=tx_residency_observation(chunk,periods[i])
        channels.append(c)
    checks['channel_retirement']=len(channels)==count and all(c['ready'] and c['retired'] and c['wire_valid'] and c['order'] and c['tx']['pass'] and c['tx']['same_parent'] for c in channels)
    checks['public_native_order']=False
    if checks['public_lifecycle'] and checks['channel_retirement']:
        configured=[r['_at'] for r in events if r['op']==1]
        enabled=[r['_at'] for r in events if r['op']==2]
        stopped=[r['_at'] for r in events if r['op']==4]
        checks['public_native_order']=all(configured[i]<c['ready_at']<enabled[i]<stopped[i]<c['retired_at']<
            (configured[i+1] if i+1<count else events[-1]['_at']) for i,c in enumerate(channels))
    windows,ok=_rows(data,b'[AUDIOPCM] CYCLE_WINDOW','index generation start_us end_us period_us bytes')
    checks['windows']=ok and len(windows)==count and [(w['index'],w['generation']) for w in windows]==[(i,2*i+1) for i in range(count)] and all(0<w['start_us']<w['end_us']<2**64 and w['period_us']==periods[i] and w['bytes']==periods[i]*32//1000 for i,w in enumerate(windows)) and all(a['end_us']<b['start_us'] for a,b in zip(windows,windows[1:]))
    samples,ok=_rows(data,b'[AUDIOPCM] CYCLE_SAMPLE','cycle generation seq frame crc capture_us',('crc',))
    checks['sample_rows']=ok and len(samples)==4*count
    valid=checks['windows'] and checks['sample_rows']
    if valid:
        for i,w in enumerate(windows):
            chosen=[r for r in samples if r['cycle']==i];valid &= len(chosen)==4
            for r in chosen:
                base=(0x8002 if node==1 else 0x1001)+(w['generation']-1)*4
                n=w['bytes']//2
                pcm=struct.pack('<'+str(n)+'H',*((base+r['frame']*n+j)&65535 for j in range(n)))
                valid &= r['generation']==w['generation'] and r['seq']<65536 and 0<=r['frame']<1024 and len(r['crc'])==8 and int(r['crc'],16)==zlib.crc32(pcm) and w['start_us']<=r['capture_us']<=w['end_us']
            valid &= len({r['frame'] for r in chosen})==4 and [r['capture_us'] for r in chosen]==sorted(r['capture_us'] for r in chosen)
    checks['callback_sample_digests']=bool(valid)
    counts='submitted received consumed tx_error bad duplicate zero skipped rejected accepted delivered cancel_before cancel_after'.split()
    cycles,ok=_rows(data,b'[AUDIOPCM] CYCLE','index generation origin_us end_us '+' '.join(counts)+' tx_used rx_used credits samples')
    checks['cycle_accounting']=ok and len(cycles)==count and checks['windows'] and checks['channel_retirement']
    # A repeated parent generation is not a unique media scope. A retained
    # longest-ticket sample must fit its own public cycle, not an adjacent one.
    # This observation remains separate from PCM acceptance and never turns a
    # quality failure into success. Historical logs without a sample omit it.
    for i,c in enumerate(channels):
        if 'residency' not in c:continue
        observation=c['residency'];rows=observation['rows']
        observation['checks']['cycle_window']=bool(checks['windows'] and ok and len(cycles)==count and
            i<count and len(rows)==1 and cycles[i]['generation']==windows[i]['generation'] and
            windows[i]['start_us']<=cycles[i]['origin_us']<=rows[0]['submitted_us']<=
            rows[0]['collected_us']<=cycles[i]['end_us']==windows[i]['end_us'])
        observation['pass']=all(observation['checks'].values())
    if checks['cycle_accounting']:
        prior={k:0 for k in counts}
        for i,c in enumerate(cycles):
            c['delta']={k:c[k]-prior[k] for k in counts}
            ledger=channels[i]['tx']['ledgers'][0];w=windows[i]
            checks['cycle_accounting'] &= (c['index']==i and c['generation']==w['generation'] and
                w['start_us']<=c['origin_us']<c['end_us']==w['end_us'] and c['samples']==4 and
                c['tx_used']==c['rx_used']==0 and c['credits']==2 and
                all(v>=0 for v in c['delta'].values()) and c['delta']['submitted']==ledger['submitted'] and
                0<c['delta']['received'] and c['tx_error']<=c['submitted'] and
                c['accepted']==c['delivered']+c['cancel_before'] and
                c['delivered']==c['received']==c['consumed']+c['cancel_after'] and
                not any(c[k] for k in ('bad','duplicate','zero','skipped','rejected')))
            prior=c
    checks['post_release_report']=bool(checks['public_lifecycle'] and checks['windows'] and checks['sample_rows'] and
        all(r['_at']>events[-1]['_at'] for r in windows+samples+cycles))
    checks['no_fault']=not any(x in data for x in (b'[AUDIOCTRL] FAIL ',b'TRACE_FAULT ',b'APP|exception:',b'SP error!'))
    result={'pass':all(checks.values()),'checks':checks,'channels':channels,'windows':windows,
            'samples':samples,'events':events,'cycles':cycles,'duration_ms_per_stream':duration_ms,'full_acceptance':False,
            'scope':'two native channel scopes, local retirement/credit and sampled formal callbacks only; not complete method/ownership/delivery-rate ledger, calibrated latency, air ACK or M0-M5 acceptance'}
    if period_switch:
        result['period_switch_experiment']=True
        result['scope']='three native channels and per-cycle PCM samples/retirement only; parent update/complete ownership/calibrated consumption and M0-M5 remain separate'
    return result


def reconfiguration_pair_observation(boards):
    """Compare both endpoints of each channel; epochs are locally owned."""
    by_node={b['node']:b.get('reconfiguration_observation') for b in boards.values()}
    checks={'pair':len(boards)==2 and set(by_node)=={1,2} and all(by_node.values()),'local':False,'wire_map':False,'termination':False,'delivery_bounds':False}
    delivery=[]
    if checks['pair']:
        a,b=by_node[1],by_node[2];count=3 if a.get('period_switch_experiment') else 2
        checks['local']=a.get('period_switch_experiment')==b.get('period_switch_experiment') and a['pass'] and b['pass'] and a['duration_ms_per_stream']==b['duration_ms_per_stream']
        if len(a['channels'])==len(b['channels'])==count:
            checks['wire_map']=all(x.get('wire') and x.get('map') and x['wire']==y['wire'] and x['map']==y['map'] and x.get('role') in (0,1) and y.get('role')==1-x['role'] for x,y in zip(a['channels'],b['channels']))
            checks['termination']=all(x['termination']==[0,0,i+1] and y['termination']==[i+1,i+1,0] for i,(x,y) in enumerate(zip(a['channels'],b['channels'])))
        # Keep useful counters when a delivery-quality gate (e.g. zero fill)
        # fails. Never require a passing experiment before reporting its loss.
        counts_available=all(len(o['cycles'])==count and all(
            isinstance(c.get('delta'),dict) and all(type(c['delta'].get(k)) is int and c['delta'][k]>=0
                for k in ('received','submitted')) for c in o['cycles']) for o in (a,b))
        if counts_available:
            for node,rx,tx in ((1,a,b),(2,b,a)):
                for i in range(count):
                    received=rx['cycles'][i]['delta']['received'];submitted=tx['cycles'][i]['delta']['submitted']
                    delivery.append({'receiver_node':node,'cycle':i,'peer_submitted':submitted,'formal_received':received,
                        'difference':submitted-received,'callback_ratio':received/submitted if submitted else None})
            checks['delivery_bounds']=all(0<r['formal_received']<=r['peer_submitted'] for r in delivery)
    return {'pass':all(checks.values()),'checks':checks,'delivery':delivery,'full_acceptance':False,
            'scope':'pair topology/retirement and raw callback ratios, includes start/stop boundaries; ratios are not calibrated timely-consumption rate or confirmed air-loss classification'}
