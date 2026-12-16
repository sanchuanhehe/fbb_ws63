"""Read-only cold control occurrence/handler observations; never acceptance.

Canonical rows inside this tagged block are delayed output of copied values,
not live UART arrival timestamps or replayed protocol operations. Retains all
original quality/late/unknown outcomes. No device access or clock calibration.
"""
import re
from secure_pcm_evidence import _row


TAGS=('EVENT','HOST_STACK_PHASE','SERVICE_LOCAL','SERVICE_REMOTE_CALL',
      'SERVICE_REMOTE_REPLY','SERVICE_MEDIA_REQUEST','SERVICE_MEDIA_REPLY','PCM_CONFIG_SERVE')
PATTERNS=(
    rb'\[AUDIOPCM\] EVENT type=(\d+) op=(\d+) result=(-?\d+) state=(\d+) sync=(\d+) generation=(\d+) irq=0',
    rb'\[AUDIOPCM\] HOST_STACK_PHASE phase=(\d+) point=(\d+) tid=(\d+) size=(\d+) peak=(\d+) current=(\d+) overflow=(\d+) irq=0',
    rb'\[AUDIOCTRL\] SERVICE_LOCAL opcode=(\d+) error=(\d+) request=([0-9a-f]{0,12}) response=([0-9a-f]{0,12}) irq=0',
    rb'\[AUDIOCTRL\] SERVICE_REMOTE_CALL opcode=(\d+) handle=(\d+) value=([0-9a-f]{0,12}) irq=0',
    rb'\[AUDIOCTRL\] SERVICE_REMOTE_REPLY opcode=(\d+) handle=(\d+) value=([0-9a-f]{0,12}) irq=0',
    rb'\[AUDIOCTRL\] SERVICE_MEDIA_REQUEST handle=(\d+) epoch=(\d+) error=(\d+) value=([0-9a-f]{0,12}) irq=0',
    rb'\[AUDIOCTRL\] SERVICE_MEDIA_REPLY epoch=(\d+) error=(\d+) value=([0-9a-f]{0,12}) irq=0',
    rb'\[AUDIOCTRL\] PCM_CONFIG_SERVE handle=(\d+) error=(\d+) ap1=(\d+) ap2=(\d+) request=([0-9a-f]{0,12}) response=([0-9a-f]{0,12}) irq=0')


def required_link_edges(*,body_periodic=False,stop_only=False):
    """Shared static call-witness contract; not a runtime/CFG proof."""
    if (type(body_periodic) is not bool or type(stop_only) is not bool or
            body_periodic and stop_only):raise ValueError('explicit journal profile required')
    edges=(('audio_pcm_endpoint_attach','ws63_control_journal_begin'),
           ('event','ws63_control_journal_event'),('stack_snapshot','ws63_control_journal_stack'),
           ('cold_wire','ws63_control_journal_wire'),
           ('audio_service_session_method','cold_wire'),
           ('audio_service_session_channel_poll','cold_wire'),
           ('audio_service_session_remote_result','cold_wire'),
           ('audio_pcm_endpoint_reports_flush','audio_service_session_reports_ready'),
           ('audio_pcm_endpoint_reports_flush','ws63_control_journal_flush'),
           ('audio_pcm_endpoint_reports_flush','audio_service_session_reports_flush'),
           ('audio_service_session_reports_ready','ws63_native_llcp_parent_retired'),
           ('ws63_control_journal_flush','audio_service_session_reports_ready' if body_periodic or stop_only else 'audio_service_session_report_ready'),
           ('ws63_control_journal_flush','ws63_native_deadline_quiescent'),
           ('ws63_control_journal_flush','render'))
    if stop_only:
        return tuple(e for e in edges if e[0] not in ('event','stack_snapshot','audio_service_session_remote_result'))
    return edges


def control_journal_observation(data,windows,starts,*,version=1,baseline=False,expected_parent=None,stop_only=False):
    if type(version) is not int or version not in (1,2):raise ValueError("explicit cold control revision1/2 required")
    if type(baseline) is not bool or baseline and version!=2:raise ValueError('baseline copy/output mode requires explicit journal2')
    if type(stop_only) is not bool or stop_only and (expected_parent is None or not baseline):
        raise ValueError('STOP pair requires explicit parent and baseline clock contract')
    # The report contract can audit copied occurrences without claiming media
    # window coverage. Only baseline mode has no timed START handler dependency;
    # stream/callback/tail coverage remains the separate cycle evidence gate.
    if expected_parent is not None and (not baseline or windows or starts or
            type(expected_parent) is not int or not 0<expected_parent<2**32):
        raise ValueError('explicit parent-only audit requires baseline journal2 and no invented windows')
    parent=expected_parent if expected_parent is not None else (windows[0]['parent'] if windows else None)
    errors=[];records=[];metrics=[]
    hf='version parent generation begin_us records capacity record_bytes dropped invalid clock_errors saturated irq'
    h=_row(data,'CONTROL_JOURNAL',hf,'PCM')
    end_fields='version parent records irq'+(' dropped invalid clock_errors saturated' if version==2 else '')
    end=_row(data,'CONTROL_JOURNAL_END',end_fields,'PCM')
    mf='version parent seq kind generation captured_us opcode bytes reply_bytes irq'
    if parent is None or not h or not end or set(h)!=set((hf+' gate scope'+(' batch_records' if version==2 else '')).split()):
        return dict(observation_pass=False,errors=['complete original journal/window required'],full_acceptance=False)
    if (any(not 0<=h[k]<(2**64 if k.endswith('_us') else 2**32) for k in hf.split()) or
        h['version']!=version or h['parent']!=parent or h['capacity']!=(2 if stop_only else 48) or h['record_bytes']!=48 or
        not 0<h['records']<=h['capacity'] or h['records']>48 or any(h[k] for k in ('dropped','invalid','clock_errors','saturated','irq')) or
        h['gate']!=('disconnected-channel-released-timer-quiescent' if version==1 else 'disconnected-media-released-control-local-idle-timer-quiescent') or
        version==2 and h['batch_records']!=1 or h['scope']!='deferred-control-occurrence-order' or
        set(end)!=set(end_fields.split()) or end!={k:h[k] for k in end_fields.split()}):
        errors.append('journal scope/range/overflow/incomplete retirement output')
    begin=data.find(b'[AUDIOPCM] CONTROL_JOURNAL ');finish=data.find(b'[AUDIOPCM] CONTROL_JOURNAL_END ')
    if finish<=begin:errors.append('journal block order')
    block=[l.rstrip(b'\r') for l in data[begin:finish].splitlines()[1:] if l.startswith(b'[AUDIO')]
    if version==2:
        # Only whole pairs are emitted per Host invocation. Unrelated control
        # may progress BETWEEN pairs, never inside the atomic metadata/value.
        pairs=[];pos=0
        while pos<len(block):
            if block[pos].startswith(b'[AUDIOPCM] CONTROL_RECORD '):
                pairs.extend(block[pos:pos+2]);pos+=2
            else:pos+=1
        block=pairs
    if len(block)!=2*h['records'] or len(block)>96:errors.append('journal contiguous metadata/value coverage')
    if data.count(b'[AUDIOPCM] CONTROL_RECORD ')!=h['records']:
        errors.append('missing/duplicate/outside occurrence metadata')
    previous=h['begin_us'];canonical=[]
    for i in range(min(len(block)//2,48)):
        metadata,line=block[2*i:2*i+2]
        m=_row(metadata+b'\n','CONTROL_RECORD',mf,'PCM')
        if not m or set(m)!=set(mf.split()) or not 0<=m['kind']<len(PATTERNS):
            errors.append('record metadata malformed');continue
        if (any(not 0<=m[k]<(2**64 if k.endswith('_us') else 2**32) for k in mf.split()) or
            m['version']!=version or m['parent']!=h['parent'] or m['seq']!=i or m['irq'] or
            not 0<previous<=m['captured_us'] or m['generation']>h['generation'] or
            m['bytes']>6 or m['reply_bytes']>6 or (m['kind']<2 and (not m['generation'] or m['opcode'] or m['bytes'] or m['reply_bytes']))):
            errors.append('record original order/owner/time/range')
        previous=m['captured_us'];match=re.fullmatch(PATTERNS[m['kind']],line)
        if not match:errors.append('record does not match copied canonical type');continue
        values=match.groups();r=dict(m,tag=TAGS[m['kind']],text=line.decode('ascii'))
        if m['kind']==0:
            v=list(map(int,values));r['event']=dict(zip('type op result state sync generation'.split(),v))
            if v[0]!=0 or v[2] or v[5]!=m['generation']:errors.append('completion event mismatch/failure')
        elif m['kind']==1:
            r['stack']=dict(zip('phase point tid size peak current overflow'.split(),map(int,values)))
            s=r['stack']
            if s['phase']>9 or s['point']>1 or s['size']!=8192 or s['peak']>7168 or s['overflow']:
                errors.append('phase stack evidence failed')
        else:
            value,replied=values[-1],b''
            if m['kind'] in (2,7):value,replied=values[-2:]
            try:payload=bytes.fromhex(value.decode());reply=bytes.fromhex(replied.decode())
            except ValueError:errors.append('odd/invalid copied bytes');continue
            if (m['opcode'] not in (3,4) or len(payload)!=m['bytes'] or len(reply)!=m['reply_bytes'] or
                m['kind'] not in (2,7) and m['reply_bytes'] or
                m['kind'] in (2,3,4) and int(values[0])!=m['opcode']):
                errors.append('copied START/STOP identity/length')
            r.update(payload_hex=payload.hex(),reply_hex=reply.hex())
        canonical.append(line);records.append(r)
    if len(records)!=h['records']:errors.append('incomplete typed records')
    completed=[r for r in records if r['kind']==0]
    if stop_only:
        if (h['generation']!=1 or [r['kind'] for r in records]!=[5,6] or
                any(r['generation']!=1 or r['opcode']!=4 for r in records)):
            errors.append('STOP pair owner/order/coverage')
    elif not completed or completed[-1]['event']['op']!=5 or completed[-1]['event']['state']!=0 or completed[-1]['generation']!=h['generation']:
        errors.append('no final original RELEASE completion')
    # Every selected canonical tag is represented in the block. Steady phase6
    # and non-media configure/open/release output keep their historical scopes.
    selected=[]
    for l in data.splitlines():
        l=l.rstrip(b'\r')
        if stop_only:
            if re.match(rb'^\[AUDIOCTRL\] SERVICE_MEDIA_(REQUEST|REPLY) .* value=04',l):selected.append(l)
            continue
        phase=re.search(rb'^\[AUDIOPCM\] HOST_STACK_PHASE phase=(\d+) ',l)
        if l.startswith(b'[AUDIOPCM] EVENT ') or (phase and int(phase[1])<=5):
            selected.append(l)
        elif l.startswith(b'[AUDIOCTRL] '):
            if (any(l.startswith(b'[AUDIOCTRL] '+t.encode()+b' ') for t in TAGS[2:]) and
                (re.search(rb'opcode=[34] ',l) or re.search(rb'(?:value|request)=0[34]',l))):selected.append(l)
    if selected!=canonical:errors.append('live/duplicate/missing selected canonical rows')
    handler_fields='version index parent generation entry_us stack_before_us stack_after_us origin_us return_us irq'
    lines=re.findall(rb'^\[AUDIOPCM\] CYCLE_START_HANDLER [^\r\n]+\r?\n',data,re.M)
    if baseline:
        if lines or starts:errors.append('baseline journal must not invent timed START handler evidence')
    elif len(lines)!=len(windows) or len(starts)!=len(windows):errors.append('START handler coverage')
    handlers=[]
    for i,(l,w,a) in enumerate(zip(lines,windows,starts)):
        r=_row(l,'CYCLE_START_HANDLER',handler_fields,'PCM')
        if not r or set(r)!=set((handler_fields+' scope').split()):errors.append('handler format');continue
        handlers.append(r)
        if (r['version']!=1 or r['index']!=i or r['parent']!=h['parent'] or r['generation']!=w['generation'] or
            r['irq'] or r['scope']!='task-callback-entry-stack-origin-return' or
            any(not 0<=r[k]<(2**64 if k.endswith('_us') else 2**32) for k in handler_fields.split()) or
            not 0<a['completed_us']<=r['entry_us']<=r['stack_before_us']<=r['stack_after_us']<=r['origin_us']<=r['return_us']<=w['end_us'] or
            r['origin_us']!=w['start_us']):errors.append('handler owner/clock/boundary')
        ev=[z for z in records if z['kind']==0 and z['generation']==w['generation'] and z['event']['op']==3]
        st=[z for z in records if z['kind']==1 and z['generation']==w['generation'] and z['stack']['phase']==3 and z['stack']['point']==1]
        if (len(ev)!=1 or len(st)!=1 or not r['entry_us']<=ev[0]['captured_us']<=r['stack_before_us'] or
            not r['stack_before_us']<=st[0]['captured_us']<=r['stack_after_us']):errors.append('handler/journal phase mismatch')
        metrics.append(dict(index=i,generation=w['generation'],core_complete_to_callback_entry_us=r['entry_us']-a['completed_us'],
            stack_snapshot_us=r['stack_after_us']-r['stack_before_us'],entry_to_origin_us=r['origin_us']-r['entry_us'],
            callback_total_observed_us=r['return_us']-r['entry_us']))
    return dict(version=version,scope='copied task control occurrences and START callback phases; no UART arrival/physical clock/WCET/E2E guarantee',
        observation_pass=not errors,errors=errors,header=h,records=records,handlers=handlers,metrics=metrics,
        physical_bound_verified=False,full_acceptance=False)
