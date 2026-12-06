"""Two real public STOP/START streams: bounded callback and ownership observation.
Not a replacement for full PCM, calibrated latency, fault recovery or M5 gates.
"""
import re
import struct
import zlib
from pcm_session_evidence import rx_ownership_checks
from pcm_profile import BODY_SUSTAINED_DURATION_MS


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


def cycle_time_observation(data,expected_cycles,*,receive_budget=False,semantics_version=1):
    """One endpoint lifetime/boot, never concatenate boots or opposite boards.

    Only completed safe STOP windows are frozen; an aborted/unrecorded stream
    cannot pass by being omitted. The caller supplies the expected count from
    its paired build contract. Raw cause counts may be nonzero on a consistent
    observation: they are retained failures, not air loss or protocol success.
    """
    if (type(expected_cycles) is not int or not 1<=expected_cycles<=3 or type(receive_budget) is not bool or
            type(semantics_version) is not int or semantics_version not in (1,2)):
        raise ValueError('explicit cycle count1..3 and typed receive-budget mode required')
    schemas=dict(_CYCLE_SCHEMAS)
    if semantics_version==2:
        schemas['CYCLE_TIME']=('index parent session generation request_us start_us end_us period_us bytes valid frozen',
            'accepted-request-to-completed-STOP-local')
    errors=[];records={};distributions=[]
    for tag,(fields,scope) in schemas.items():
        rows=[]
        pattern=(rb'\[AUDIOPCM\] '+tag.encode()+b' version='+str(semantics_version).encode()+b' '+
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
        if semantics_version==2 and not 0<window['request_us']<=window['start_us']:
            errors.append(f'cycle{index}: missing/backwards accepted request observation')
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
    return dict(version=semantics_version,scope='Per-stream local timing/owned-copy observations only; expected completed STOP windows',
        observation_pass=not errors,errors=errors,records=records,streams=streams,app_distributions=distributions,
        complete_local_app_observations=receive_budget and not errors and
            all(not r['invalid'] and not r['early'] and not r['saturated'] for r in distributions),
        physical_bound_verified=False,full_acceptance=False,
        unassessed=['native/RF missing causes','normal wire negotiation','content beyond retained witnesses',
            'TX safe retirement and credit','calibrated E2E','M0-M5 quality/recovery/security/SLE/long tests'])


def cycle_sample_observation(data,node,windows):
    """v2 callback CRC witnesses use the public START window, not local TX origin.
    Full payloads/physical time are unobserved; legacy digests remain unchanged.
    """
    pattern=rb'\[AUDIOPCM\] CYCLE_SAMPLE cycle=(\d+) generation=(\d+) seq=(\d+) frame=(\d+) crc=([0-9a-f]{8}) capture_us=(\d+) irq=0\r?\n'
    rows=list(re.finditer(pattern,data));errors=[];samples=[]
    if type(node) is not int or node not in (1,2) or len(windows)!=2:
        errors.append('two declared windows/eight complete sample records required')
    # Both cardinalities are necessary: malformed extra records must not hide.
    if len(rows)!=8 or data.count(b'[AUDIOPCM] CYCLE_SAMPLE ')!=8:errors.append('sample coverage')
    for i,w in enumerate(windows):
        selected=[m for m in rows if int(m[1])==i];frames=[];times=[];sequences=[]
        if len(selected)!=4:errors.append('four witnesses per cycle required')
        for m in selected:
            generation,sequence,frame,captured=int(m[2]),int(m[3]),int(m[4]),int(m[6])
            identity=(generation==w['generation'] and 0<generation<2**32 and sequence<65536 and frame<1000)
            within=0<w['start_us']<=captured<=w['end_us']<2**64
            crc=None
            if type(node) is int and node in (1,2) and 0<generation<2**32 and frame<1000:
                base=(0x8002 if node==1 else 0x1001)+(generation-1)*4
                pcm=struct.pack('<160H',*((base+frame*160+n)&65535 for n in range(160)))
                crc=zlib.crc32(pcm)
            if not (identity and within and crc==int(m[5],16)):errors.append('wrong callback identity/CRC/public START window')
            samples.append(dict(cycle=i,generation=generation,sequence=sequence,frame=frame,
                captured_us=captured,identity_matches=identity,within_public_window=within,
                crc_match=crc==int(m[5],16) if crc is not None else False))
            frames.append(frame);times.append(captured);sequences.append(sequence)
        if len(set(frames))!=4 or len(set(sequences))!=4 or times!=sorted(times):errors.append('duplicate/unordered witnesses')
    return dict(version=2,scope='retained callback CRC/public START windows only, not full payload or calibrated E2E',
        samples=samples,errors=errors,observation_pass=not errors,full_acceptance=False)


def restart_observation(data,node,*,duration_ms=1000):
    fields='index generation origin_us end_us submitted received consumed tx_error bad duplicate zero skipped rejected accepted delivered cancel_before cancel_after tx_used rx_used credits samples'.split()
    pattern=rb'\[AUDIOPCM\] CYCLE '+b' '.join(k.encode()+rb'=(\d+)' for k in fields)+rb' irq=0\r?\n'
    matches=list(re.finditer(pattern,data));rows=[dict(zip(fields,map(int,m.groups()))) for m in matches]
    samples=list(re.finditer(rb'\[AUDIOPCM\] CYCLE_SAMPLE cycle=(\d+) generation=(\d+) seq=(\d+) frame=(\d+) crc=([0-9a-f]{8}) capture_us=(\d+) irq=0\r?\n',data))
    events=list(re.finditer(rb'\[AUDIOPCM\] EVENT type=0 op=(\d+) result=0 state=(\d+) sync=0 generation=(\d+) irq=0\r?\n',data))
    expected=[(0,1,1),(1,2,1),(2,3,1),(3,4,1),(4,3,2),(3,4,2),(4,3,3),(5,0,4)]
    if type(duration_ms) is not int or duration_ms not in (1000,3000,BODY_SUSTAINED_DURATION_MS):
        raise ValueError('explicit 1s/3s/30s restart source window required')
    advertised_duration=re.findall(rb'(?<!\S)duration_us=(\d+)(?!\S)',data)
    checks={'advertised':node in (1,2) and data.count(b'restart=1')==1 and advertised_duration==[str(duration_ms*1000).encode()],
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


def pending_start_rx_observation(data,windows,starts,revision):
    """Task wake observations only, not START/RF or formal quality acceptance."""
    from secure_pcm_evidence import _row
    if type(revision) is not int or revision not in (0,1,2):raise ValueError('typed pending START RX revision required')
    tag=b'[AUDIOPCM] CYCLE_PENDING_RX '
    if not revision:return dict(version=0,observation_pass=tag not in data,full_acceptance=False)
    fields='version index parent generation queries eligible empty arm_requests due_passes guard_busy errors first_arm_return_us first_due_us irq'
    lines=[l+b'\n' for l in data.splitlines() if l.startswith(tag)];rows=[];errors=[]
    if len(lines)!=len(windows) or len(starts)!=len(windows) or not windows:errors.append('pending RX stream coverage')
    for i,(l,w,a) in enumerate(zip(lines,windows,starts)):
        r=_row(l,'CYCLE_PENDING_RX',fields,'PCM')
        if not r or set(r)!=set((fields+' scope').split()):errors.append('pending RX format');continue
        rows.append(r)
        if (any(not 0<=r[k]<(2**64 if k.endswith('_us') else 2**32) for k in fields.split()) or
            r['version']!=revision or r['index']!=i or r['parent']!=w['parent'] or r['generation']!=w['generation'] or
            r['errors'] or r['irq'] or r['queries']!=r['eligible']+r['empty'] or
            not r['eligible']>=r['arm_requests'] or not r['eligible']>=r['due_passes']>=r['guard_busy'] or
            r['scope']!='accepted-START-native-RX-wake-not-completion'):
            errors.append('pending RX owner/range/accounting')
        if r['arm_requests']:
            if not (w['request_us']<=r['first_arm_return_us']<=a['completed_us'] and r['first_due_us']>0):
                errors.append('pending RX arm is not within accepted START')
        elif r['first_arm_return_us'] or r['first_due_us']:errors.append('pending RX absent-arm timestamps')
    return dict(version=revision,observation_pass=not errors,errors=errors,records=rows,
        scope='bounded accepted START task wake requests; not timer/RF/peer/app success or physical time bound',full_acceptance=False)


def start_hold_observation(data,node,windows,starts,pending,revision,held_node,duration):
    """Controlled START completion hold; coverage != normal media acceptance."""
    from secure_pcm_evidence import _row
    if type(revision) is not int or revision not in (0,1):raise ValueError('typed START hold revision required')
    tag=b'[AUDIOPCM] CYCLE_START_HOLD '
    if not revision:return dict(version=0,observation_pass=tag not in data,early_rx_covered=False,full_acceptance=False)
    if type(held_node) is not int or held_node not in (1,2) or type(duration) is not int or not 1<=duration<=50000:
        raise ValueError('explicit hold node/duration required')
    fields='version index parent generation token effective_us ready_us until_us deadline_us polls accepted_before accepted_after delivered_before delivered_after have_pending first_sequence timer_result timer_generation fire_generation fire_token fire_due_us fire_us irq'
    lines=[l+b'\n' for l in data.splitlines() if l.startswith(tag)];records=[];errors=[];coverage=[]
    pp=pending.get('records',[]) if isinstance(pending,dict) else []
    if not windows or len(lines)!=len(windows) or len(starts)!=len(windows) or len(pp)!=len(windows):errors.append('hold stream coverage')
    samples=re.findall(rb'^\[AUDIOPCM\] CYCLE_SAMPLE cycle=(\d+) generation=(\d+) seq=(\d+) frame=(\d+) crc=([0-9a-f]{8}) capture_us=(\d+) irq=0\r?$',data,re.M)
    for i,(line,w,a) in enumerate(zip(lines,windows,starts)):
        r=_row(line,'CYCLE_START_HOLD',fields,'PCM')
        if not r or set(r)!=set((fields+' scope').split()):errors.append('hold format');continue
        records.append(r);effective=duration if node==held_node else 0
        if (any(not 0<=r[k]<(2**64 if k.endswith('_us') or k.endswith('_before') or k.endswith('_after') else 2**32) for k in fields.split() if k!='timer_result') or
            not -(2**31)<=r['timer_result']<2**31 or r['version']!=1 or r['index']!=i or
            r['parent']!=w['parent'] or r['generation']!=w['generation'] or r['token']!=a['token'] or
            r['effective_us']!=effective or r['irq'] or r['have_pending'] not in (0,1) or r['first_sequence']>=65536 or
            r['scope']!='verified-ready-to-real-completion-task-observations' or
            not a['response_us']<=r['ready_us']<=r['until_us']<=a['completed_us']<r['deadline_us'] or
            r['until_us']-r['ready_us']!=effective or
            r['accepted_after']<r['accepted_before'] or r['delivered_after']!=r['delivered_before'] or
            (effective and not r['polls']) or (not effective and r['polls'])):
            errors.append('hold owner/readiness/deadline/callback counters')
        rx=r['accepted_after']-r['accepted_before']
        witness=any(int(z[0])==i and int(z[1])==r['generation'] and int(z[2])==r['first_sequence'] and
            int(z[5])>=a['completed_us'] for z in samples)
        wake=i<len(pp) and pp[i]['arm_requests']>0 and pp[i]['due_passes']>0
        fire=(r['timer_result']==0 and r['timer_generation']==r['fire_generation']==r['generation'] and
            r['fire_token']>0 and 0<r['fire_due_us']<=r['fire_us'] and r['ready_us']<=r['fire_us']<=a['completed_us'])
        coverage.append(dict(index=i,generation=r['generation'],accepted_during_backend_START=rx,
            app_callbacks_before_completion=r['delivered_after']-r['delivered_before'],formal_sequence_witness=witness,
            pending_arm_and_due=bool(wake),owned_timer_fire=bool(fire),
            early_rx_covered=bool(effective and rx>0 and r['have_pending'] and wake and fire and witness)))
    return dict(version=1,node=node,held_node=held_node,duration_us=duration,observation_pass=not errors,
        errors=errors,records=records,coverage=coverage,
        early_rx_covered=bool(node==held_node and len(coverage)==len(windows) and coverage and all(z['early_rx_covered'] for z in coverage)),
        scope='controlled task completion delay after real protocol readiness; no original quality/RF/physical timing pass',full_acceptance=False)


TX_REJECT_STAGES='group clock select publish'.split()
TX_REJECT_CODES='busy credit queue state expired stale security context argument unsupported data resource other clock_sample'.split()

def cycle_tx_reject_observation(data,windows,transport,version):
    """Existing TX per-stream marginals, never a per-SDU/air classification."""
    from secure_pcm_evidence import _row
    if type(version) is not int or version not in (0,1):raise ValueError('typed cycle reject schema0/1 required')
    tag=b'[AUDIOPCM] CYCLE_TX_REJECT '
    lines=re.findall(rb'^'+re.escape(tag)+rb'[^\r\n]+\r?\n',data,re.M)
    if not version:
        return dict(selected=False,observation_pass=not data.count(tag),full_acceptance=False)
    keys='version index parent generation valid attempts accepted rejected'.split()+TX_REJECT_STAGES+TX_REJECT_CODES+'assigned entry_late clock_late irq'.split()
    records=[];errors=[]
    if len(windows)!=2 or len(transport)!=2 or len(lines)!=2 or data.count(tag)!=2:errors.append('exactly two original retired stream rows required')
    for i,line in enumerate(lines):
        row=_row(line,'CYCLE_TX_REJECT',' '.join(keys),'PCM')
        if not row or set(row)!=set(keys)|{'scope'} or any(type(row[k]) is not int or not 0<=row[k]<2**32 for k in keys) or row['scope']!='TX-stream-existing-counters' or row['version']!=1 or row['valid']!=1 or row['irq']:
            errors.append('invalid typed rejection snapshot');continue
        records.append(row)
        if i>=len(windows) or i>=len(transport):continue
        w,t=windows[i],transport[i]
        if row['index']!=i or row['index']!=t['index'] or row['parent']!=w['parent'] or row['generation']!=w['generation'] or row['generation']!=t['generation']:
            errors.append('wrong retired stream identity')
        if any(row[k]!=t['tx_'+k] for k in ('attempts','accepted','rejected')):errors.append('CYCLE_TRANSPORT mismatch')
        if (row['attempts']!=row['accepted']+row['rejected'] or sum(row[k] for k in TX_REJECT_STAGES)!=row['rejected'] or
            sum(row[k] for k in TX_REJECT_CODES)!=row['rejected'] or not row['accepted']<=row['assigned']<=row['attempts'] or
            row['entry_late']+row['clock_late']>min(row['assigned'],row['expired'])):
            errors.append('inconsistent counter partition')
    return dict(version=1,selected=True,records=records,errors=errors,observation_pass=not errors,
        scope='two per-stream existing stage/code/receipt marginals; mixed codes are not a stage-to-result cross product; not native-lifetime totals, per-SDU causes, air outcome or a quality waiver',
        per_SDU_cause_proven=False,full_acceptance=False)


def cycle_native_observation(data,windows):
    """Shared exact stopped native/transport/cause records, no PCM format inference."""
    from secure_pcm_evidence import _row
    errors=[]
    schemas={
        'CYCLE_NATIVE':('index parent generation result native_epoch rx_epoch captured_us source_valid source_counter source_observed_us source_after_us free queued inflight done paused','paused-TX-archived-assembler-ISO-retained'),
        'CYCLE_TRANSPORT':('index generation tx_attempts tx_accepted tx_rejected rx_mapped_total clock_errors_total rx_accepted rx_delivered rx_expired rx_cancelled rx_epochs','TX-stream-RX-parent-cumulative'),
        'CYCLE_PERIODIC':('index generation push_attempts push_accepted push_late push_full push_invalid push_duplicate push_stale push_clock push_other dispatches dispatch_valid dispatch_invalid dispatch_incomplete dispatch_late','parent-archived-causes')}
    records={}
    for tag,(fields,scope) in schemas.items():
        lines=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\r\n]+\r?\n',data,re.M)
        if len(lines)!=2 or len(lines)!=data.count(b'[AUDIOPCM] '+tag.encode()+b' '):errors.append(tag+': count')
        records[tag]=[]
        for line in lines:
            row=_row(line,tag,'version '+fields+' irq','PCM')
            if not row or set(row)!=set(('version '+fields+' irq scope').split()) or row['version']!=1 or row['irq'] or row['scope']!=scope or any(
                not 0<=row[k]<2**64 for k in ('version '+fields+' irq').split()):
                errors.append(tag+': format/version/range');continue
            records[tag].append(row)
    deltas=[]
    if all(len(records[k])==2 for k in schemas) and len(windows)==2:
        for i,w in enumerate(windows):
            n=records['CYCLE_NATIVE'][i];t=records['CYCLE_TRANSPORT'][i];c=records['CYCLE_PERIODIC'][i]
            if not all(r['index']==i and r['generation']==w['generation'] for r in (n,t,c)):
                errors.append(f'cycle{i}: wrong original stream')
            if not (n['parent']==w['parent'] and n['result']==0 and n['source_valid']==1 and
                n['native_epoch']>0 and n['rx_epoch']>0 and n['captured_us']>=w['end_us'] and
                w['start_us']<=n['source_observed_us']<=n['captured_us'] and n['free']==2 and
                n['paused']==1 and n['queued']==n['inflight']==n['done']==0):
                errors.append(f'cycle{i}: unsafe or unavailable stopped snapshot')
            if i and not (records['CYCLE_NATIVE'][0]['native_epoch']==n['native_epoch'] and
                records['CYCLE_NATIVE'][0]['rx_epoch']<n['rx_epoch'] and
                records['CYCLE_NATIVE'][0]['source_counter']<n['source_counter'] and
                records['CYCLE_NATIVE'][0]['captured_us']<=w['start_us']):
                errors.append('counter/epoch reuse, overlapping snapshot or replaced ISO')
            if t['tx_attempts']!=t['tx_accepted']+t['tx_rejected']:
                errors.append(f'cycle{i}: TX attempt partition')
            for row,keys in ((t,'rx_accepted rx_delivered rx_expired rx_cancelled rx_epochs rx_mapped_total clock_errors_total'),
                    (c,' '.join(c.keys()-{'version','index','generation','irq','scope'}))):
                prev=records['CYCLE_TRANSPORT' if row is t else 'CYCLE_PERIODIC'][i-1] if i else {}
                if any(row[k]<prev.get(k,0) for k in keys.split()):errors.append(f'cycle{i}: cumulative rollback')
            if c['push_attempts']!=sum(c['push_'+k] for k in ('accepted','late','full','invalid','duplicate','stale','clock','other')) or c['dispatches']!=sum(c['dispatch_'+k] for k in ('valid','invalid','incomplete','late')):
                errors.append(f'cycle{i}: periodic cause partition')
            previous=records['CYCLE_PERIODIC'][i-1] if i else {}
            deltas.append({k:c[k]-previous.get(k,0) for k in c.keys()-{'version','index','generation','irq','scope'}})
    return dict(records=records,deltas=deltas,errors=errors,observation_pass=not errors,full_acceptance=False)


def timed_restart_observation(data,node,pcm_format,*,start_budget_version=0,cold_control_version=0,pending_start_version=0,start_hold_version=0,start_hold_node=None,start_hold_us=0,native_custody_version=0,cycle_reject_version=0):
    """Explicit v1 secure1440B fixture; independent ledgers, NOT M3/M4/M5.
    Format is caller's paired build input, never inferred from UART payloads.
    Legacy quality verdicts and original local cutoff misses stay unchanged.
    """
    from secure_pcm_evidence import _row,child_install_observation
    expected=dict(sample_rate_hz=48000,interval_us=10000,sdu_bytes=1440,bits=24,channels=1,
        signed_samples=1,little_endian=1)
    if type(node) is not int or node not in (1,2) or not isinstance(pcm_format,dict) or any(
        type(pcm_format.get(k)) is not int or pcm_format[k]!=v for k,v in expected.items()):
        raise ValueError('explicit current secure1440B/10ms/LE24/mono format and node required')
    timing=cycle_time_observation(data,2,receive_budget=True,semantics_version=2);errors=list(timing['errors'])
    if type(start_budget_version) is not int or start_budget_version not in (0,1):
        raise ValueError('explicit typed START budget revision required')
    start_budget=start_budget_observation(data,timing['records']['CYCLE_TIME']) if start_budget_version else None
    if start_budget and not start_budget['observation_pass']:errors.append('coordinator START observations incomplete')
    if not start_budget_version and b'[AUDIOPCM] CYCLE_START ' in data:
        errors.append('START observation rows require explicit paired revision')
    if type(cold_control_version) is not int or cold_control_version not in (0,1,2) or cold_control_version and start_budget_version!=1:
        raise ValueError('explicit typed cold control revision requires START budget1')
    cold=None
    if cold_control_version:
        from control_journal_evidence import control_journal_observation
        cold=control_journal_observation(data,timing['records']['CYCLE_TIME'],start_budget['records'],version=cold_control_version)
        if not cold['observation_pass']:errors.append('cold control/handler occurrence evidence incomplete')
    elif b'[AUDIOPCM] CONTROL_JOURNAL ' in data or b'[AUDIOPCM] CYCLE_START_HANDLER ' in data:
        errors.append('cold control rows require explicit paired revision')
    if pending_start_version and cold_control_version!=2:raise ValueError('pending START RX requires explicit cold2')
    pending_rx=pending_start_rx_observation(data,timing['records']['CYCLE_TIME'],
        start_budget['records'] if start_budget else [],pending_start_version)
    if not pending_rx['observation_pass']:errors.append('pending START RX observations incomplete')
    if start_hold_version and pending_start_version!=2:raise ValueError('START hold requires explicit pending2')
    hold=start_hold_observation(data,node,timing['records']['CYCLE_TIME'],start_budget['records'] if start_budget else [],
        pending_rx,start_hold_version,start_hold_node,start_hold_us)
    if not hold['observation_pass']:errors.append('controlled START hold observations incomplete')
    if data.count(b'[AUDIOPCM] BOOT')!=1 or data.count(b'[AUDIOCTRL] BOOT')!=1:
        errors.append('one selected PCM/control boot required')
    native=cycle_native_observation(data,timing['records']['CYCLE_TIME'])
    records=native['records'];deltas=native['deltas'];errors.extend(native['errors'])
    archive=cycle_tx_reject_observation(data,timing['records']['CYCLE_TIME'],records['CYCLE_TRANSPORT'],cycle_reject_version) if cycle_reject_version or b'[AUDIOPCM] CYCLE_TX_REJECT ' in data else None
    if type(cycle_reject_version) is not int or cycle_reject_version not in (0,1):raise ValueError('typed cycle reject schema0/1 required')
    if archive and not archive['observation_pass']:errors.append('stopped TX rejection archive missing/inconsistent')
    legacy=restart_observation(data,node)
    if not legacy['checks']['no_fault']:errors.append('original control/exception failure retained')
    endpoint=_row(data,'END','node fault submitted received bad duplicate consumed zero irq','PCM')
    if not endpoint or endpoint['node']!=node or endpoint['fault'] or endpoint['irq']:
        errors.append('missing/failed endpoint completion')
    if endpoint and len(legacy['cycles'])==2 and any(endpoint.get(k)!=legacy['cycles'][-1][k]
            for k in ('submitted','received','consumed','bad','duplicate','zero','skipped','rejected','tx_error')):
        errors.append('STOP snapshots disagree with final endpoint counters')
    if len(legacy['cycles'])!=2:errors.append('legacy cumulative cycle record coverage')
    for i,(old,w) in enumerate(zip(legacy['cycles'],timing['records']['CYCLE_TIME'])):
        if old['generation']!=w['generation'] or old['end_us']!=w['end_us'] or not w['start_us']<=old['origin_us']<=w['end_us']:
            errors.append(f'cycle{i}: contradictory cumulative time/identity')
        if i<len(timing['streams']):
            rx=timing['streams'][i]['rx'];previous=legacy['cycles'][i-1] if i else {}
            if any(old[k]-previous.get(k,0)!=rx[k] for k in ('accepted','delivered','cancel_before','cancel_after')) or old['received']-previous.get('received',0)>rx['delivered'] or old['consumed']-previous.get('consumed',0)>rx['consumed']:
                errors.append(f'cycle{i}: cumulative/per-stream public ledger mismatch')
    wire={k:legacy['checks'][k] for k in ('wire_restarts','response_before_start','stop_responses','one_native_lifecycle')}
    if not all(wire.values()):errors.append('normal wire START/STOP responses/lifecycle incomplete')
    samples=re.findall(rb'^\[AUDIOPCM\] CYCLE_SAMPLE cycle=(\d+) generation=(\d+) seq=(\d+) frame=(\d+) crc=([0-9a-f]{8}) capture_us=(\d+) irq=0\r?$',data,re.M)
    witnesses=len(samples)==data.count(b'[AUDIOPCM] CYCLE_SAMPLE ')==8
    windows=timing['records']['CYCLE_TIME']
    for i,w in enumerate(windows):
        chosen=[s for s in samples if int(s[0])==i];seen=[]
        witnesses &= len(chosen)==4 and w['period_us']==10000 and w['bytes']==1440
        for s in chosen:
            _,g,seq,frame=map(int,s[:4]);capture=int(s[5]);base=(0x8002 if node==1 else 0x1001)+(g-windows[0]['generation'])*4
            pcm=b''.join(((base+frame*480+j)&0xffffff).to_bytes(3,'little') for j in range(480))
            witnesses &= g==w['generation'] and seq<65536 and w['start_us']<=capture<=w['end_us'] and int(s[4],16)==zlib.crc32(pcm)
            seen.append(frame)
        witnesses &= len(set(seen))==4
    if not witnesses:errors.append('per-stream selected formal PCM content witnesses')
    tx=_row(data,'TX_LEDGER','generation valid submitted programmed returned cancelled expired security collected queued inflight done irq','PCM')
    retired=_row(data,'SERVICE_CHANNEL_RETIRED','generation fault owner_fault native tx rx associated queued inflight term_failed rx_used txpd buffers irq','CTRL')
    if not (tx and retired and tx['valid']==1 and 0<tx['generation']==retired['generation']<2**32 and
        all(0<=tx[k]<2**64 for k in ('submitted','programmed','returned','cancelled','expired','security','collected')) and
        tx['submitted']==tx['collected']==tx['returned']+tx['cancelled']+tx['expired']+tx['security'] and
        all(tx[k]==0 for k in ('queued','inflight','done','irq')) and
        all(retired[k]==0 for k in ('fault','owner_fault','native','tx','rx','associated','queued','inflight','term_failed','rx_used','txpd','buffers','irq'))):
        errors.append('final actual native retirement/resource ledger')
    if tx and len(records['CYCLE_TRANSPORT'])==2 and tx['submitted']!=sum(t['tx_accepted'] for t in records['CYCLE_TRANSPORT']):
        errors.append('per-stream accepted TX does not match final native total')
    if tx and len(records['CYCLE_NATIVE'])==2 and tx['generation']!=records['CYCLE_NATIVE'][0]['parent']:
        errors.append('final TX parent differs from STOP snapshots')
    rx_balance=timed_restart_rx_balance(data,records,timing['streams'],native_custody_version=native_custody_version)
    if not rx_balance['observation_pass']:errors.append('native queue/Host/periodic/public retirement scope mismatch')
    return dict(version=1,node=node,pcm_format=expected,scope='two secure timed streams: normal-wire, original identity and owned-resource observations only',
        observation_pass=not errors,errors=errors,timing=timing,records=records,periodic_deltas=deltas,
        wire_checks=wire,selected_pcm_witnesses=bool(witnesses),legacy_1s_plaintext_pass=legacy['pass'],
        legacy_cycle_counts=legacy['cycles'],tx_ledger=tx,final_retired=retired,
        endpoint=endpoint,
        start_budget=start_budget,
        cold_control=cold,pending_start_rx=pending_rx,start_hold=hold,
        rx_balance=rx_balance,
        **({'stopped_tx_reject_archive':archive} if archive else {}),
        child_install=child_install_observation(data,node-1),physical_bound_verified=False,full_acceptance=False)


def start_budget_observation(data,windows):
    """Task observations around normal APIs; not wire/CPU/physical bounds."""
    from secure_pcm_evidence import _row
    fields=('version index parent generation token result valid complete saturated clock_errors '
        'request_us first_poll_us last_poll_us request_first_us request_last_us reject_last_us response_us '
        'sink_us source_us completed_us polls0 polls1 polls2 gap0_us gap1_us gap2_us attempts rejections irq')
    lines=re.findall(rb'^\[AUDIOPCM\] CYCLE_START [^\r\n]+\r?\n',data,re.M)
    rows=[];errors=[];metrics=[]
    if not windows or len(lines)!=len(windows) or len(lines)!=data.count(b'[AUDIOPCM] CYCLE_START '):
        errors.append('one original START observation per completed stream required')
    for i,(line,w) in enumerate(zip(lines,windows)):
        r=_row(line,'CYCLE_START',fields,'PCM')
        if not r or set(r)!=set((fields+' scope').split()) or r['scope']!='coordinator-task-observations-not-wire-arrival':
            errors.append('START row malformed');continue
        rows.append(r)
        if (any(type(r[k]) is not int or not 0<=r[k]<(2**64 if k.endswith('_us') else 2**32) for k in fields.split()) or
                r['version']!=1 or r['index']!=i or r['parent']!=w['parent'] or r['generation']!=w['generation'] or
                not r['token'] or r['result'] or r['valid']!=1 or r['complete']!=1 or
                r['saturated'] or r['clock_errors'] or r['irq']):
            errors.append('START row identity/validity/range')
        if not (w['request_us']<=r['request_us']<=r['first_poll_us']<=r['request_first_us']<=r['request_last_us']<=r['response_us']<=r['completed_us']<=w['start_us'] and
                r['first_poll_us']<=r['last_poll_us']<=r['completed_us'] and
                r['first_poll_us']<=r['sink_us']<=r['completed_us'] and
                r['first_poll_us']<=r['source_us']<=r['completed_us'] and r['polls0']>=r['attempts'] and r['polls1']>=r['attempts'] and
                r['attempts']==r['rejections']+1 and all(r[f'gap{k}_us']<=r['last_poll_us']-r['first_poll_us'] for k in range(3)) and
                (r['request_first_us']<=r['reject_last_us']<=r['request_last_us'] if r['rejections'] else r['reject_last_us']==0)):
            errors.append('START clocks/phase/attempt relationship')
        metrics.append(dict(index=i,generation=w['generation'],request_to_public_start_us=w['start_us']-r['request_us'],
            request_to_first_poll_us=r['first_poll_us']-r['request_us'],response_to_completion_us=r['completed_us']-r['response_us'],
            completion_to_public_start_observation_us=w['start_us']-r['completed_us'],attempts=r['attempts'],rejections=r['rejections']))
    return dict(version=1,scope='coordinator task API observations; poll gaps include work and scheduling, not causal CPU/wire decomposition',
        observation_pass=not errors,errors=errors,records=rows,metrics=metrics,physical_bound_verified=False,full_acceptance=False)


def timed_restart_rx_balance(data,records,streams,*,native_custody_version=0):
    """One-PDU, archived parent ledger. Descriptor errors are NOT SDU losses.
    Explicit unknown for unsupported malformed/duplicate fragment paths; never
    equate old fragment accepted counters with successful API returns there.
    """
    from secure_pcm_evidence import _row
    if type(native_custody_version) is not int or native_custody_version not in (0,1):
        raise ValueError('typed native RX custody revision required')
    specs={'RX_NATIVE':'queued delivered released used',
        'RX_SERVICE':'seen foreign prestart stopped faulted stale invalid pushed push_failed',
        'RX_PERIODIC':'fragments accepted delivered expired cancelled used',
        'RX_PERIODIC_TOTAL':'epochs active accepted delivered expired cancelled used',
        'RX_PUBLIC':'ingress accepted delivered consumed reject_state reject_stale reject_invalid reject_late reject_duplicate reject_full cancel_before cancel_after expire_before expire_after used'}
    rows={tag:_row(data,tag,fields+' irq','PCM') for tag,fields in specs.items()}
    radio=_row(data,'RX_RADIO_DELIVERY','dropped irq','PCM')
    checks={'rows':all(rows.values()),'stopped_snapshots':all(len(records[k])==2 for k in ('CYCLE_TRANSPORT','CYCLE_PERIODIC')),
        'radio_row':b'[AUDIOPCM] RX_RADIO_DELIVERY ' not in data or bool(radio)}
    balance={};custody=None
    if all(checks.values()):
        n,s,p,u=(rows[k] for k in ('RX_NATIVE','RX_SERVICE','RX_PERIODIC_TOTAL','RX_PUBLIC'))
        c=records['CYCLE_PERIODIC'][-1];t=records['CYCLE_TRANSPORT'][-1];dropped=radio['dropped'] if radio else 0
        checks['ranges']=all(0<=row[k]<2**64 and row['irq']==0 for tag,row in rows.items() for k in specs[tag].split())
        checks['radio_range']=radio is None or (0<=radio['dropped']<2**32 and radio['irq']==0)
        checks['one_pdu_archived']=rows['RX_PERIODIC']['fragments']==1 and p['active']==0
        checks['latest_epoch_is_subset']=all(rows['RX_PERIODIC'][k]<=p[k] for k in ('accepted','delivered','expired','cancelled'))
        checks['native_queue']=n['queued']==n['delivered']==n['released']==s['seen']
        if native_custody_version:
            from rx_custody_evidence import observe
            parents=records.get('CYCLE_NATIVE',[])
            if len(parents)==2 and parents[0]['parent']==parents[1]['parent']:
                custody=observe(data,native_custody_version,parents[0]['parent'])
            checks['native_queue']=bool(custody and custody['observation_pass'] and n['delivered']==s['seen'])
        elif b'[AUDIOPCM] RX_CUSTODY ' in data:
            checks['undeclared_native_custody']=False
        gates=sum(s[k] for k in ('foreign','prestart','stopped','faulted','stale','invalid'))+dropped
        checks['service_partition']=s['seen']==gates+s['pushed']+s['push_failed']
        checks['push_api_partition']=s['pushed']+s['push_failed']==c['push_attempts'] and s['pushed']==c['push_accepted']
        known=not any(c[k] for k in ('push_invalid','push_duplicate','push_stale','push_clock','push_other'))
        checks['fragment_lifetime_known']=known
        checks['fragment_lifetime']=known and p['accepted']==c['push_accepted']==c['dispatches']+p['cancelled']
        checks['archived_snapshots']=all(t['rx_'+k]==p[k] for k in ('accepted','delivered','expired','cancelled')) and t['rx_epochs']==p['epochs']
        kept=p['delivered']-c['dispatch_valid']
        checks['private_outcomes']=0<=kept<=c['dispatch_late'] and p['delivered']<=c['dispatches']
        checks['public_admission']=u['ingress']==c['dispatches']==u['accepted']+sum(u[k] for k in specs['RX_PUBLIC'].split() if k.startswith('reject_'))
        checks['public_retirement']=u['accepted']==u['delivered']+u['cancel_before']+u['expire_before'] and u['delivered']==u['consumed']+u['cancel_after']+u['expire_after']
        checks['cycle_public_totals']=len(streams)==2 and all(sum(r['rx'][k] for r in streams)==u[k] for k in ('accepted','delivered','consumed','cancel_before','cancel_after','expire_before','expire_after'))
        checks['quiescent']=n['used']==p['used']==u['used']==0
        balance=dict(native_queued_records=n['queued'],host_gated_records=gates,push_attempts=c['push_attempts'],
            push_late=c['push_late'],assembler_cancelled=p['cancelled'],periodic_dispatches=c['dispatches'],
            timely_private_valid=c['dispatch_valid'],host_dispatch_late=c['dispatch_late'],late_retained=kept,
            private_unusable=c['dispatches']-p['delivered'],public_ingress=u['ingress'],public_valid=u['delivered'],
            sink_selected=u['consumed'],cancel_after_callback=u['cancel_after'])
    result=dict(scope='one-PDU queued records and SDU custody, parent totals versus per-stream deltas; no pre-queue/RF loss claim',
        observation_pass=all(checks.values()),checks=checks,rows=rows,balance=balance,full_acceptance=False)
    if native_custody_version:result.update(native_custody_version=native_custody_version,native_custody=custody)
    return result


def timed_restart_pair(observations):
    """Explicit caller-paired START/STOP ordinal aggregates, not frame pairing.
    Each duration is formed on ONE source clock. No receiver timestamp is
    subtracted from any transmitter timestamp. Local target is conditional,
    not a physical protocol-r1 tolerance or calibrated E2E success criterion.
    """
    if not isinstance(observations,dict) or set(observations)!= {'1','2'} or any(
        not isinstance(observations[k],dict) or type(observations[k].get('node')) is not int or
        observations[k]['node']!=int(k) for k in observations):
        raise ValueError('two explicitly labelled application-role observations required')
    errors=[];directions=[]
    if not all(r.get('observation_pass') is True for r in observations.values()):
        errors.append('one or both original board observations are incomplete')
    for receiver in ('1','2'):
        source='2' if receiver=='1' else '1';rx=observations[receiver];tx=observations[source]
        if rx.get('pcm_format')!=tx.get('pcm_format'):errors.append('format mismatch');continue
        frames=rx['timing']['streams'];sources=tx['timing']['records']['CYCLE_SOURCE']
        legacy=rx['legacy_cycle_counts'];apps=rx['timing']['app_distributions']
        if any(len(a)!=2 for a in (frames,sources,legacy,apps)):
            errors.append('two complete source/receiver ordinal windows required');continue
        previous={}
        for i,(r,s,l,a) in enumerate(zip(frames,sources,legacy,apps)):
            counts={k:l[k]-previous.get(k,0) for k in ('received','consumed','bad','duplicate')};previous=l
            if any(v<0 for v in counts.values()):errors.append('cumulative endpoint rollback');continue
            active=s['stop_observed_us']-s['first_us'] if s['generated'] else None
            if active is not None and active<=0:errors.append('unavailable source active observation');active=None
            actual_span=s['last_us']-s['first_us'] if s['generated'] else None
            callback=counts['received'];valid_bytes=callback*rx['pcm_format']['sdu_bytes'];expected=s['generated']
            deficit=expected-callback
            if deficit<0:errors.append('callback count exceeds peer generated count; do not clamp')
            before_cutoff=callback-a['cutoff'] if a['samples']==callback and not any(a[k] for k in ('invalid','early','saturated')) else None
            directions.append(dict(source_node=int(source),receiver_node=int(receiver),cycle=i,
                source_generation=s['generation'],receiver_generation=r['generation'],generated=expected,
                actual_source_span_us=actual_span,source_first_to_close_observation_us=active,
                formal_content_callbacks=callback,formal_deficit=deficit,valid_pcm_bytes=valid_bytes,
                formal_callback_ratio=callback/expected if expected else None,
                valid_pcm_bytes_per_source_active_second=valid_bytes*1000000/active if active else None,
                local_target_cutoff_exceeded=a['cutoff'],formal_before_local_cutoff=before_cutoff,
                formal_before_local_cutoff_ratio=before_cutoff/expected if before_cutoff is not None and expected else None,
                content_valid_sink_callbacks=counts['consumed'],core_consume_returns=r['rx']['returned'],
                consume_return_invalid=r['rx']['return_invalid'],zero_filled=r['rx']['zero'],
                cancelled_after_callback=r['rx']['cancel_after'],expired_after_callback=r['rx']['expire_after'],
                bad=counts['bad'],duplicates=counts['duplicate']))
    return dict(version=1,scope='caller-paired normal START/STOP ordinal counts; durations use source-local observations only',
        observation_pass=not errors,errors=errors,directions=directions,
        physical_bound_verified=False,full_acceptance=False,end_to_end_latency_us=None,
        unassessed=['per-frame cross-device association','physical r1/clock error','E2E latency/jitter',
            'steady-state99.9%/long-run quality','cause of every absent formal callback'])


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Read-only per-stream local timing ledger, never PCM/M5 acceptance')
    parser.add_argument('uart',type=Path,help='one selected boot/endpoint lifetime, raw UART bytes')
    parser.add_argument('--expected-cycles',type=int,required=True,choices=(1,2,3),help='from the actual build contract')
    parser.add_argument('--receive-budget',action='store_true',help='require per-stream completion-budget APP/return witnesses')
    parser.add_argument('--cycle-semantics',type=int,choices=(1,2),default=1,help='explicit from paired build; v2 includes pending-START admission')
    parser.add_argument('--timed-native-build',type=Path,help='explicit v1 paired build manifest for secure1440B/native ledgers')
    parser.add_argument('--node',type=int,choices=(1,2))
    parser.add_argument('--peer-observation',type=Path,help='explicit opposite-role JSON from the same campaign; aggregate counts only')
    args=parser.parse_args()
    if args.timed_native_build:
        from pcm_profile import campaign_profile
        build=json.loads(args.timed_native_build.read_text());campaign_profile({'a':build,'b':dict(build)})
        if build.get('pcm_timed_restart_version')!=1 or args.expected_cycles!=2 or args.node is None:
            parser.error('timed-native requires version1, two cycles and explicit node')
        result=timed_restart_observation(args.uart.read_bytes(),args.node,build['pcm_format'],
            start_budget_version=build.get('pcm_start_budget_version',0),cold_control_version=build.get('pcm_cold_control_version',0),pending_start_version=build.get('pcm_pending_start_rx_version',0),start_hold_version=build.get('pcm_start_hold_version',0),start_hold_node=build.get('pcm_start_hold_node'),start_hold_us=build.get('pcm_start_hold_us',0),native_custody_version=build.get('native_rx_custody_version',0),cycle_reject_version=build.get('pcm_cycle_tx_reject_version',0))
    else:result=cycle_time_observation(args.uart.read_bytes(),args.expected_cycles,receive_budget=args.receive_budget,semantics_version=args.cycle_semantics)
    if args.peer_observation:
        if not args.timed_native_build:parser.error('peer aggregation requires an explicit timed-native build')
        result={'board':result,'pair':timed_restart_pair({str(args.node):result,
            str(3-args.node):json.loads(args.peer_observation.read_text())})}
    print(json.dumps(result,indent=2,sort_keys=True))
    raise SystemExit(0 if result.get('pair',result)['observation_pass'] else 1)
