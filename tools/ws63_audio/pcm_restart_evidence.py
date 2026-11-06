"""Two real public STOP/START streams: bounded callback and ownership observation.
Not a replacement for full PCM, calibrated latency, fault recovery or M5 gates.
"""
import re
import struct
import zlib
from pcm_session_evidence import rx_ownership_checks


# Separate, versioned observation. Never relax restart_observation's legacy
# plaintext/content/normal-wire checks or reuse its pass as a timing verdict.
_CYCLE_SCHEMAS={
    'CYCLE_TIME':('index parent session generation start_us end_us period_us bytes valid frozen',
        'accepted-START-to-completed-STOP-local'),
    'CYCLE_SOURCE':('index generation generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors',
        'actual-generation-completion-local'),
    'CYCLE_RX':('index generation accepted delivered consumed cancel_before cancel_after expire_before expire_after zero skipped returned return_invalid return_over_target',
        'per-stream-core-delta'),
    'CYCLE_REJECT':('index generation unknown valid content_invalid incomplete host_late',
        'public-validity-gate-not-RF-loss'),
    'CYCLE_LATE':('index generation accepted dispatched selected returned cancel_before cancel_after expire_before expire_after',
        'per-stream-owned-v3-retirement')}


def cycle_time_observation(data,expected_cycles,*,receive_budget=False):
    """One endpoint lifetime/boot, never concatenate boots or opposite boards.

    Only completed safe STOP windows are frozen; an aborted/unrecorded stream
    cannot pass by being omitted. The caller supplies the expected count from
    its paired build contract. Raw cause counts may be nonzero on a consistent
    observation: they are retained failures, not air loss or protocol success.
    """
    if type(expected_cycles) is not int or not 1<=expected_cycles<=3 or type(receive_budget) is not bool:
        raise ValueError('explicit cycle count1..3 and typed receive-budget mode required')
    errors=[];records={};distributions=[]
    for tag,(fields,scope) in _CYCLE_SCHEMAS.items():
        rows=[]
        pattern=(rb'\[AUDIOPCM\] '+tag.encode()+rb' version=1 '+
            b' '.join(k.encode()+rb'=(\d+)' for k in fields.split())+
            rb' scope='+scope.encode()+rb' irq=0\r?\n')
        matches=list(re.finditer(pattern,data))
        if len(matches)!=expected_cycles or len(matches)!=data.count(b'[AUDIOPCM] '+tag.encode()+b' '):
            errors.append(tag+': missing/duplicate/version/scope/format')
        for m in matches:
            row=dict(zip(fields.split(),map(int,m.groups())))
            if any(v>=2**64 for v in row.values()):errors.append(tag+': integer range')
            rows.append(row)
        records[tag]=rows
    windows=records['CYCLE_TIME'];streams=[]
    for index,window in enumerate(windows):
        identity=window['generation'];selected={}
        if not (window['index']==index and 0<identity<2**32 and 0<window['parent']<2**32 and
                0<window['session']<2**32 and window['valid']==window['frozen']==1 and
                0<window['start_us']<=window['end_us']<2**64 and
                0<window['period_us']<2**32 and 0<window['bytes']<2**16):
            errors.append(f'cycle{index}: window/identity/not frozen')
        if index and not (windows[index-1]['generation']<identity and
                windows[index-1]['end_us']<=window['start_us'] and
                windows[index-1]['parent']==window['parent'] and windows[index-1]['session']==window['session']):
            errors.append(f'cycle{index}: overlap/old generation/mixed endpoint')
        for tag,rows in records.items():
            matches=[r for r in rows if r['index']==index and r['generation']==identity]
            if len(matches)!=1:errors.append(f'{tag}: cycle{index} owner mismatch')
            else:selected[tag]=matches[0]
        if len(selected)!=len(_CYCLE_SCHEMAS):continue
        source=selected['CYCLE_SOURCE'];rx=selected['CYCLE_RX'];late=selected['CYCLE_LATE']
        if source['clock_errors'] or source['stop_kind'] not in range(1,6) or not (
                window['start_us']<=source['stop_observed_us']<=window['end_us']):
            errors.append(f'cycle{index}: source clock/stop boundary')
        span=None
        if source['generated']:
            if not (window['start_us']<=source['first_us']<=source['last_us']<=source['stop_observed_us'] and
                    source['first_index']<=source['last_index']<2**32 and
                    source['generated']<=source['last_index']-source['first_index']+1):
                errors.append(f'cycle{index}: actual generation bounds')
            span=source['last_us']-source['first_us']
        elif any(source[k] for k in ('first_us','last_us','first_index','last_index')):
            errors.append(f'cycle{index}: fabricated empty-source span')
        if not (rx['accepted']==rx['delivered']+rx['cancel_before']+rx['expire_before'] and
                rx['delivered']==rx['consumed']+rx['cancel_after']+rx['expire_after'] and
                rx['returned']+rx['return_invalid']<=rx['consumed'] and rx['return_over_target']<=rx['returned']):
            errors.append(f'cycle{index}: public owned-copy/return ledger')
        if receive_budget and rx['returned']+rx['return_invalid']!=rx['consumed']:
            errors.append(f'cycle{index}: missing budgeted consume-return observation')
        if not (late['accepted']==late['dispatched']+late['cancel_before']+late['expire_before'] and
                late['dispatched']==late['selected']+late['cancel_after']+late['expire_after'] and
                late['returned']<=late['selected']<=rx['consumed'] and late['accepted']<=rx['accepted']):
            errors.append(f'cycle{index}: v3 owned-copy ledger')
        if selected['CYCLE_REJECT']['valid']:
            errors.append(f'cycle{index}: VALID cannot be a rejected-invalid cause')
        streams.append(dict(index=index,generation=identity,actual_source_span_us=span,
            generated=source['generated'],rx=rx,rejected=selected['CYCLE_REJECT'],late=late))
    # Per-stream APP distributions are additional witnesses. Lifetime APP and
    # retained-assembler epoch distributions keep their original scopes.
    lines=re.findall(rb'\[AUDIOPCM\] CYCLE_APP_DEVIATION [^\n]*\n',data)
    if len(lines)!=(expected_cycles if receive_budget else 0):errors.append('APP distribution coverage/mode mismatch')
    for index,line in enumerate(lines):
        pairs=re.findall(rb'(\w+)=(\d+)(?=\s)',line)
        row={k.decode():int(v) for k,v in pairs};distributions.append(row)
        fields=('version parent generation epoch first_generation last_generation samples invalid early cutoff saturated '
            'min_us max_us b0 b1 b2 b3 b4 b5 b6 b7 max_generation max_sequence max_target_us max_observed_us physical_bound_verified irq').split()
        if (set(row)!=set(fields) or len(pairs)!=len(fields) or index>=len(windows) or
                b' scope=per-stream-content-valid-callback-local-target physical_bound_verified=0 irq=0' not in line):
            errors.append('APP distribution malformed');continue
        generation=windows[index]['generation'];n=sum(row['b'+str(i)] for i in range(8))
        if not (row['version']==1 and row['parent']==windows[index]['parent'] and row['generation']==generation and
                row['epoch']==row['physical_bound_verified']==row['irq']==0 and
                all(0<=v<(2**64 if k.endswith('_us') else 2**32) for k,v in row.items()) and
                row['samples']==n+row['invalid']+row['early'] and row['cutoff']<=n and row['max_sequence']<65536 and
                row['saturated'] in (0,1) and (not row['saturated'] or row['samples']==2**32-1)):
            errors.append(f'cycle{index}: APP identity/partition/range')
        if row['samples'] and (row['first_generation']!=generation or row['last_generation']!=generation):
            errors.append(f'cycle{index}: APP relabelled history')
        if not row['samples'] and (row['first_generation'] or row['last_generation']):
            errors.append(f'cycle{index}: fabricated empty APP history')
        if n and not (row['max_generation']==generation and row['min_us']<=row['max_us'] and
                row['max_observed_us']-row['max_target_us']==row['max_us']):
            errors.append(f'cycle{index}: APP maximum identity/time')
        if n:
            def bin_for(value):
                return 0 if value==0 else 1 if value<250 else 2 if value<500 else 3 if value<1000 else 4 if value<2000 else 5 if value<4000 else 6 if value<8000 else 7
            occupied=[i for i in range(8) if row['b'+str(i)]]
            if bin_for(row['min_us'])!=occupied[0] or bin_for(row['max_us'])!=occupied[-1]:
                errors.append(f'cycle{index}: APP extrema/bin mismatch')
        elif any(row[k] for k in ('min_us','max_us','max_generation','max_sequence','max_target_us','max_observed_us')):
            errors.append(f'cycle{index}: fabricated empty APP extrema')
        if index<len(streams) and row['samples']>streams[index]['rx']['delivered']:
            errors.append(f'cycle{index}: more content-valid callbacks than formal dispatches')
    return dict(version=1,scope='Per-stream local timing/owned-copy observations only; expected completed STOP windows',
        observation_pass=not errors,errors=errors,records=records,streams=streams,app_distributions=distributions,
        complete_local_app_observations=receive_budget and not errors and
            all(not r['invalid'] and not r['early'] and not r['saturated'] for r in distributions),
        physical_bound_verified=False,full_acceptance=False,
        unassessed=['native/RF missing causes','normal wire negotiation','content beyond retained witnesses',
            'TX safe retirement and credit','calibrated E2E','M0-M5 quality/recovery/security/SLE/long tests'])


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


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Read-only per-stream local timing ledger, never PCM/M5 acceptance')
    parser.add_argument('uart',type=Path,help='one selected boot/endpoint lifetime, raw UART bytes')
    parser.add_argument('--expected-cycles',type=int,required=True,choices=(1,2,3),help='from the actual build contract')
    parser.add_argument('--receive-budget',action='store_true',help='require per-stream completion-budget APP/return witnesses')
    args=parser.parse_args()
    result=cycle_time_observation(args.uart.read_bytes(),args.expected_cycles,receive_budget=args.receive_budget)
    print(json.dumps(result,indent=2,sort_keys=True))
    raise SystemExit(0 if result['observation_pass'] else 1)
