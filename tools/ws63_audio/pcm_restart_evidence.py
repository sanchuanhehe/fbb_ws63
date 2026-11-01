"""Two real public STOP/START streams: bounded callback and ownership observation.
Not a replacement for full PCM, calibrated latency, fault recovery or M5 gates.
"""
import re
import struct
import zlib
from pcm_session_evidence import rx_ownership_checks


def restart_observation(data,node):
    fields='index generation origin_us end_us submitted received consumed tx_error bad duplicate zero skipped rejected accepted delivered cancel_before cancel_after tx_used rx_used credits samples'.split()
    pattern=rb'\[AUDIOPCM\] CYCLE '+b' '.join(k.encode()+rb'=(\d+)' for k in fields)+rb' irq=0\r?\n'
    matches=list(re.finditer(pattern,data));rows=[dict(zip(fields,map(int,m.groups()))) for m in matches]
    samples=list(re.finditer(rb'\[AUDIOPCM\] CYCLE_SAMPLE cycle=(\d+) generation=(\d+) seq=(\d+) frame=(\d+) crc=([0-9a-f]{8}) capture_us=(\d+) irq=0\r?\n',data))
    events=list(re.finditer(rb'\[AUDIOPCM\] EVENT type=0 op=(\d+) result=0 state=(\d+) sync=0 generation=(\d+) irq=0\r?\n',data))
    expected=[(0,1,1),(1,2,1),(2,3,1),(3,4,1),(4,3,2),(3,4,2),(4,3,3),(5,0,4)]
    checks={'advertised':node in (1,2) and data.count(b'restart=1')==1 and data.count(b'duration_us=1000000')==1,
        'rows':len(rows)==data.count(b'[AUDIOPCM] CYCLE ')==2,
        'sample_rows':len(samples)==data.count(b'[AUDIOPCM] CYCLE_SAMPLE ')==8,
        'lifecycle':[tuple(map(int,m.groups())) for m in events]==expected and data.count(b'[AUDIOPCM] EVENT ')==8,
        'no_fault':not any(x in data for x in (b'[AUDIOCTRL] FAIL ',b'TRACE_FAULT ',b'APP|exception:',b'SP error!')),
        'generations':False,'time_bounds':False,'retirement':False,'callback_progress':False,'digests':False,'emission':False,'wire_restarts':False}
    if len(rows)==2:
        checks['generations']=[(r['index'],r['generation']) for r in rows]==[(0,1),(1,2)]
        checks['time_bounds']=all(0<r['origin_us']<r['end_us']<2**64 and 800000<=r['end_us']-r['origin_us']<2000000 for r in rows) and rows[0]['end_us']<rows[1]['origin_us']
        checks['retirement']=all(r['tx_used']==r['rx_used']==0 and r['credits']==2 and r['accepted']==r['delivered']+r['cancel_before'] and r['delivered']==r['received']==r['consumed']+r['cancel_after'] for r in rows)
        previous={k:0 for k in fields};progress=True
        for r in rows:
            r['delta']={k:r[k]-previous[k] for k in ('submitted','received','consumed','tx_error','accepted','delivered','cancel_before','cancel_after')}
            progress &= all(v>=0 for v in r['delta'].values()) and 80<=r['delta']['received']<=200 and 0<r['delta']['consumed']<=r['delta']['received']
            progress &= (r['delta']['submitted']==100 if node==1 else 100<=r['delta']['submitted']<=200)
            progress &= r['tx_error']<=r['submitted'] and not any(r[k] for k in ('bad','duplicate','zero','skipped','rejected'))
            previous=r
        checks['callback_progress']=bool(progress)
        valid=len(samples)==8
        for c,r in enumerate(rows):
            selected=[m for m in samples if int(m[1])==c];frames=[];times=[]
            valid &= len(selected)==r['samples']==4
            for m in selected:
                cycle,g,seq,frame=int(m[1]),int(m[2]),int(m[3]),int(m[4]);capture=int(m[6])
                base=(0x8002 if node==1 else 0x1001)+(g-1)*4
                pcm=struct.pack('<160H',*((base+frame*160+i)&65535 for i in range(160)))
                valid &= cycle==c and g==r['generation'] and seq<65536 and frame<1000 and int(m[5],16)==zlib.crc32(pcm) and r['origin_us']<=capture<=r['end_us']
                frames.append(frame);times.append(capture)
            valid &= len(set(frames))==4 and times==sorted(times)
        checks['digests']=bool(valid)
        end=data.find(b'[AUDIOPCM] END ')
        checks['emission']=len(events)==8 and all(events[-1].start()<m.start()<end for m in matches+samples)
    # Each side sends sink START and receives peer sink START twice. Retries may
    # be rejected with actual invalid-state responses; exactly two successes.
    calls=list(re.finditer(rb'SERVICE_REMOTE_CALL opcode=3 handle=\d+ value=030102 irq=0\r?\n',data))
    replies=list(re.finditer(rb'SERVICE_REMOTE_REPLY opcode=3 handle=\d+ value=030102(00|0c) irq=0\r?\n',data))
    local=list(re.finditer(rb'SERVICE_MEDIA_REQUEST handle=\d+ epoch=\d+ error=0 value=030102 irq=0\r?\n',data))
    answers=list(re.finditer(rb'SERVICE_MEDIA_REPLY epoch=\d+ error=0 value=030102(00|0c) irq=0\r?\n',data))
    checks['wire_restarts']=(len(calls)==len(replies)>=2 and len(local)==len(answers)>=2 and sum(m[1]==b'00' for m in replies)==sum(m[1]==b'00' for m in answers)==2 and all(a.start()<b.start() for a,b in zip(calls,replies)) and all(a.start()<b.start() for a,b in zip(local,answers)))
    checks['response_before_start']=False
    checks['stop_responses']=False
    if len(events)==8:
        good=[m for m in replies if m[1]==b'00'];ack=[m for m in answers if m[1]==b'00']
        checks['response_before_start']=len(good)==len(ack)==2 and all(
            events[2 if i==0 else 4].start()<r.start()<events[3 if i==0 else 5].start()
            for i in range(2) for r in (good[i],ack[i]))
        stop_pattern=(rb'SERVICE_REMOTE_REPLY opcode=4 handle=\d+ value=040201000200 irq=0' if node==1 else
                      rb'SERVICE_MEDIA_REPLY epoch=\d+ error=0 value=040201000200 irq=0')
        stops=list(re.finditer(stop_pattern+rb'\r?\n',data))
        checks['stop_responses']=len(stops)==2 and all(events[3 if i==0 else 5].start()<r.start()<events[4 if i==0 else 6].start() for i,r in enumerate(stops))
    checks['one_native_lifecycle']=data.count(b'SERVICE_CHANNEL_BIND ')==data.count(b'SERVICE_CHANNEL_READY ')==data.count(b'SERVICE_CHANNEL_RETIRED ')==1
    ownership=rx_ownership_checks(data,streams=2)
    checks['rx_lifetime']=ownership['pass']
    public=ownership['rows'].get('RX_PUBLIC',{})
    checks['cycle_lifetime_match']=len(rows)==2 and all(public.get(k)==rows[-1].get(k) for k in
        ('accepted','delivered','consumed','cancel_before','cancel_after'))
    ends=list(re.finditer(rb'\[AUDIOPCM\] END node=(\d+) fault=0 submitted=(\d+) skipped=0 rejected=0 received=(\d+) bad=0 duplicate=0 sent=(\d+) tx_error=(\d+) consumed=(\d+) zero=0 irq=0\r?\n',data))
    checks['final_callback_accounting']=(len(ends)==data.count(b'[AUDIOPCM] END ')==1 and len(rows)==2 and
        int(ends[0][1])==node and [int(ends[0][i]) for i in (2,3,5,6)]==
        [rows[-1][k] for k in ('submitted','received','tx_error','consumed')] and
        int(ends[0][4])+int(ends[0][5])==int(ends[0][2]))
    return {'pass':all(checks.values()),'checks':checks,'cycles':rows,'rx_ownership':ownership,
        'scope':'two initial 1s plaintext streams via public callbacks without reset; cumulative STOP snapshots, not full wire/air outcome, fragmented/multi-channel accounting, calibrated E2E, fault recovery or M5 acceptance'}
