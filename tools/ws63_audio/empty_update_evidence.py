#!/usr/bin/env python3
"""Read-only empty ISO phase installation evidence; never PCM/AUTO acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from business_review_evidence import decode_wire
from parameter_evidence import decode_parameters, _trace
from channel_map_evidence import campaign as map_campaign
from event_fence_evidence import campaign as fence_campaign
from verify_evidence import verify
from update_install_evidence import linked

HEADER='version parent epoch role used done fault deferred overflow irq scope'.split()
APPLIED='version parent epoch role index sequence tag result applied parent_close old_revision new_revision committed origin rx_epoch completed_us radio_us valid_before valid_after rx_held tx_held schedule_held irq'.split()
NATIVE='version index handle installation lease last_old event tick fine old_period new_period programmed_us published configured verified fault packet_before packet_after tx_before tx_after rx_before rx_after map_revision effective map_verified span_us map irq'.split()
WIRE='version index label old new indication irq'.split()
PROGRESS='version index sequence armed_us native_checkpoint guard0 result0 guard1 result1 saturated irq'.split()
ARBITER='version index sequence observed result parent scope procedure serial held ended deferred restores fault started_us deadline_us released_us queued_held saturated irq'.split()
ATTEMPT='version index sequence observed stage result retained groups last_old request_period request_tick request_event request_fine publication future future_result mismatch seen irq'.split()
CURSOR='version index sequence side period tick duration8 duration12 event fine processed pending pending_period pending_tick pending_event pending_fine irq'.split()
RETRY='version index sequence count deadline_us first_deadline_us irq'.split()
END='version index sequence phase parent installation lease next event normal captured_us irq'.split()
PARENT='version index sequence phase observed step result sampled_us parent acb head effective tail tail_effective approved settled truncated first_head first_revision first_effective selected selected_effective local fine span remote remote_fine ref connection_fsm map_fsm expected selected_map irq'.split()
WAIT='version index sequence step first_us last_us calls busy result irq'.split()
MASK=(1<<30)-1


def rows(data,tag,fields,strings=(),*,subsystem='CTRL'):
    if subsystem not in ('CTRL','PCM'):raise ValueError('known audio log subsystem required')
    prefix=b'[AUDIO'+subsystem.encode()+b'] '+tag.encode()+b' '
    found=re.findall(rb'^'+re.escape(prefix)+rb'([^\r\n]*)\r?$',data,re.M)
    result=[]
    for line in found:
        q={}
        for token in line.decode('ascii').split():
            key,value=token.split('=',1)
            if key in q:raise ValueError('duplicate '+tag+' field '+key)
            q[key]=value if key in strings else int(value)
        if set(q)!=set(fields):raise ValueError('incomplete '+tag+' fields')
        result.append(q)
    if len(found)!=data.count(prefix):raise ValueError('malformed '+tag+' record')
    return result


def attempt_valid(q,v,group):
    if v['version']!=1 or v['irq'] or v['index']!=q['index'] or v['sequence']!=q['sequence']:return False
    if [c['side'] for c in group]!=[0,1]:return False
    for c in group:
        if c['version']!=1 or c['irq'] or c['sequence']!=q['sequence'] or c['pending'] not in (0,1):return False
        if not(0<=c['tick']<=MASK and 0<=c['event']<65536 and 0<=c['processed']<65536 and 0<=c['fine']<125):return False
        if c['pending'] and not(0<c['pending_period']<=65535 and 0<=c['pending_tick']<=MASK and 0<=c['pending_event']<65536 and (0<=c['pending_fine']<125 or c['pending_fine']==65535)):return False
    if v['observed']==0:
        if any(v[k] for k in ATTEMPT if k not in ('version','index','sequence')):return False
        if any(c[k] for c in group for k in CURSOR if k not in ('version','index','sequence','side')):return False
    elif v['observed']==1:
        if not(1<=v['stage']<=10 and v['retained'] in (0,1) and 0<=v['publication']<=7 and
               0<=v['future']<=14 and 0<=v['mismatch']<65536 and 0<=v['seen']<=7 and
               0<=v['request_tick']<2**32 and 0<=v['request_fine']<65536 and 0<=v['request_event']<65536):return False
        if not v['future'] and (v['seen'] or v['mismatch']):return False
    else:return False
    return True


def cursor_retry_supported(a,before,after,version=6):
    advance=(after['event']-before['event'])&65535
    processed=(after['processed']-before['processed'])&65535
    remaining=(a['request_event']-after['event'])&65535
    ticks=advance*before['period'];target=(a['request_tick']-after['tick'])&MASK
    common=(a['observed']==1 and a['stage']==9 and a['result']==-7 and not a['retained'] and
        a['publication']==7 and a['future']==3 and a['future_result']==-7 and a['seen']==1 and
        0<before['period']==after['period'] and all(before[k]==after[k] for k in ('duration8','duration12','fine')) and
        not before['pending'] and not after['pending'] and a['groups']<=a['last_old']<2**64-1 and
        a['request_event']==(a['last_old']+1)&65535 and 0<remaining<32768 and 0<target<=8000)
    if not common:return False
    if version<7:return a['mismatch']==0x120 and not processed and 0<advance<32768 and ticks<=8000 and ((after['tick']-before['tick'])&MASK)==ticks
    if not a['mismatch'] or a['mismatch']&~0x520:return False
    if a['mismatch']&0x120:
        if a['mismatch']&0x120!=0x120 or not 0<advance<32768 or ticks>8000 or ((after['tick']-before['tick'])&MASK)!=ticks:return False
    elif advance or after['tick']!=before['tick']:return False
    if a['mismatch']&0x400:
        if not(0<processed<32768 and a['groups']>0 and after['processed']==(a['groups']-1)&65535 and processed<=a['groups']-1):return False
    elif processed:return False
    return True


def progress(data):
    """Separate diagnostic validity; absence/overflow never explains a failure.

    first/last span wall time across retries, not CPU cost or a clock bound.
    This diagnostic does not change the original installation verdict.
    """
    out=dict(available=b'[AUDIOCTRL] IOB_UPDATE_PROGRESS ' in data or b'[AUDIOCTRL] IOB_UPDATE_WAIT ' in data or b'[AUDIOCTRL] IOB_UPDATE_PARENT ' in data or b'[AUDIOCTRL] IOB_UPDATE_END ' in data or b'[AUDIOCTRL] IOB_UPDATE_MAP_ARBITER ' in data or b'[AUDIOCTRL] IOB_UPDATE_ATTEMPT ' in data or b'[AUDIOCTRL] IOB_UPDATE_CURSOR ' in data or b'[AUDIOCTRL] IOB_UPDATE_RETRY ' in data,
             complete=False,scope='local Host waits and native checkpoints only')
    try:
        p=rows(data,'IOB_UPDATE_PROGRESS',PROGRESS);w=rows(data,'IOB_UPDATE_WAIT',WAIT);parents=rows(data,'IOB_UPDATE_PARENT',PARENT,('expected','selected_map'));ends=rows(data,'IOB_UPDATE_END',END);arbiters=rows(data,'IOB_UPDATE_MAP_ARBITER',ARBITER);attempts=rows(data,'IOB_UPDATE_ATTEMPT',ATTEMPT);cursors=rows(data,'IOB_UPDATE_CURSOR',CURSOR);retries=rows(data,'IOB_UPDATE_RETRY',RETRY);first_attempts=rows(data,'IOB_UPDATE_RETRY_ATTEMPT',ATTEMPT);first_cursors=rows(data,'IOB_UPDATE_RETRY_CURSOR',CURSOR)
        out.update(available=bool(p or w or parents or ends or arbiters or attempts or cursors or retries or first_attempts or first_cursors),records=p,waits=w,parent=parents,ended=ends,arbiters=arbiters,attempts=attempts,cursors=cursors,retries=retries,first_attempts=first_attempts,first_cursors=first_cursors)
        if not p and not w and not parents and not ends and not arbiters and not attempts and not cursors and not retries and not first_attempts and not first_cursors:return out
        if not 1<=len(p)<=2 or [v['index'] for v in p]!=list(range(len(p))):return out
        if len(w)!=10*len(p):return out
        for q in p:
            if not(q['version'] in (1,2,3,4,5,6,7) and q['irq']==q['saturated']==0 and q['sequence']>0 and
                   0<=q['native_checkpoint']<=15 and 0<=q['guard0']<=6 and 0<=q['guard1']<=6):return out
            group=[v for v in w if v['index']==q['index']]
            if [v['step'] for v in group]!=list(range(10)):return out
            for v in group:
                if not(v['version']==1 and v['irq']==0 and v['sequence']==q['sequence'] and
                       0<=v['busy']<=v['calls']<2**32 and
                       ((v['calls']==0 and v['first_us']==v['last_us']==v['busy']==v['result']==0) or
                        (v['calls']>0 and 0<v['first_us']<=v['last_us']<2**64))):return out
        new=[q for q in p if q['version']>=2]
        if len(parents)!=2*len(new):return out
        for q in new:
            group=[v for v in parents if v['index']==q['index']]
            if [v['phase'] for v in group]!=[0,1]:return out
            for v in group:
                if v['version']!=1 or v['irq'] or v['sequence']!=q['sequence']:return out
                if v['observed']==0:
                    if any(v[k] for k in PARENT if k not in ('version','index','sequence','phase','expected','selected_map')):return out
                    if v['expected']!='00'*10 or v['selected_map']!='00'*10:return out
                elif v['observed']==1:
                    if not(1<=v['step']<=13 and 0<v['sampled_us']<2**64 and
                           v['connection_fsm'] in (0,1,2) and v['map_fsm'] in (0,1,2) and
                           all(re.fullmatch('[0-9a-f]{20}',v[k]) for k in ('expected','selected_map'))):return out
                else:return out
                outer=q['guard'+str(v['phase'])];result=q['result'+str(v['phase'])]
                if outer>=4:
                    if v['observed']!=1:return out
                    if outer==4 and v['result']!=result:return out
                    if outer>4 and (v['step']!=13 or v['result']):return out
                elif v['observed']:return out
        newest=[q for q in p if q['version']>=3]
        if len(ends)!=2*len(newest):return out
        for q in newest:
            group=[v for v in ends if v['index']==q['index']]
            if [v['phase'] for v in group]!=[0,1]:return out
            for v in group:
                if v['version']!=1 or v['irq'] or v['sequence']!=q['sequence']:return out
                if v['normal']==0:
                    if any(v[k] for k in ('parent','installation','lease','next','event','captured_us')):return out
                elif v['normal']==1:
                    if not(v['parent']>0 and v['installation']>0 and v['lease']>0 and 0<v['next']<2**64 and
                           v['event']==(v['next']-1)&65535 and q['armed_us']<=v['captured_us']<2**64):return out
                else:return out
        arbiters_expected=[q for q in p if q['version']>=4]
        if len(arbiters)!=len(arbiters_expected):return out
        for q,v in zip(arbiters_expected,arbiters):
            if v['version']!=1 or v['irq'] or v['index']!=q['index'] or v['sequence']!=q['sequence'] or v['saturated']:return out
            if v['observed']==0:
                if any(v[k] for k in ARBITER if k not in ('version','index','sequence','observed','result','irq')):return out
            elif v['observed']==1:
                if v['result'] or not(v['parent']>0 and v['scope']>0 and v['procedure']>0 and v['serial']>0):return out
                if v['held'] not in (0,1) or v['ended'] not in (0,1,2) or not(0<=v['deferred']<2**32 and 0<=v['restores']<=1):return out
            else:return out
        observed=[q for q in p if q['version']>=5]
        if len(attempts)!=len(observed) or len(cursors)!=2*len(observed):return out
        for q,v in zip(observed,attempts):
            group=[c for c in cursors if c['index']==q['index']]
            if not attempt_valid(q,v,group):return out
        retry_expected=[q for q in p if q['version']>=6]
        if len(retries)!=len(retry_expected) or len(first_attempts)!=len(retry_expected) or len(first_cursors)!=2*len(retry_expected):return out
        for q,v,a in zip(retry_expected,retries,first_attempts):
            group=[c for c in first_cursors if c['index']==q['index']]
            if v['version']!=1 or v['irq'] or v['index']!=q['index'] or v['sequence']!=q['sequence'] or not 0<=v['count']<2**32:return out
            if not attempt_valid(q,a,group):return out
            if not v['count']:
                if a['observed'] or v['first_deadline_us']:return out
            elif not(cursor_retry_supported(a,*group,version=q['version']) and 0<v['deadline_us']==v['first_deadline_us']<2**64):return out
        out['complete']=True
    except (ValueError,TypeError,UnicodeError) as error:out['error']=str(error)
    return out


def decode_indication(text):
    if not re.fullmatch('[0-9a-f]{18}',text):raise ValueError('exact9B IND required')
    b=bytes.fromhex(text)
    if b[0]&0xf0:raise ValueError('reserved IND tag')
    instant=int.from_bytes(b[3:7],'little')
    if instant>MASK:raise ValueError('IND instant reserved bits')
    return dict(tag=b[0],set_id=b[1],group_id=b[2],instant=instant,offset=int.from_bytes(b[7:9],'little'))


def board(data,identity,open_wire,*,media=False,sdu=320,reservation_us=None):
    if type(media) is not bool or (media and (type(sdu) is not int or sdu not in (320,1440) or
        type(reservation_us) is not int or reservation_us<=0)):raise ValueError('explicit media size/reservation required')
    checks=dict(complete_records=False,exact_owner=False,normal_labels=False,
        actual_target_readback=False,phase_wire_consistent=False,retired_then_new_rx=False,output_after_retirement=False)
    out=dict(checks=checks,observation_pass=False,full_acceptance=False,progress=progress(data))
    try:
        h=rows(data,'IOB_UPDATE_MEDIA' if media else 'IOB_UPDATE_EMPTY',HEADER,('scope',));a=rows(data,'IOB_UPDATE_APPLIED',APPLIED)
        n=rows(data,'IOB_UPDATE_NATIVE',NATIVE,('map',));w=rows(data,'IOB_UPDATE_WIRE',WIRE,('label','old','new','indication'))
        out.update(header=h,applied=a,native=n,wire=w)
        checks['complete_records']=(len(h)==1 and len(a)==len(n)==len(w)==2 and
            [q['index'] for q in a]==[q['index'] for q in n]==[q['index'] for q in w]==[0,1] and
            all(q['version']==1 and q['irq']==0 for q in h+a+n+w))
        if not checks['complete_records']:return out
        h=h[0]
        retired=list(re.finditer(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_RETIRED generation='+str(identity['parent']).encode()+
            rb' fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued=\d+ term_ack=\d+ term_rx=\d+ term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0\r?$',data,re.M))
        outputs=[m.start() for m in re.finditer(rb'^\[AUDIOCTRL\] IOB_UPDATE_(?:EMPTY|MEDIA|MEDIA_PREFIX|APPLIED|NATIVE|WIRE) ',data,re.M)]
        checks['output_after_retirement']=len(retired)==1 and bool(outputs) and min(outputs)>retired[0].end()
        checks['exact_owner']=(h['scope']==('running-PCM-phase-only' if media else 'empty-ISO-phase-only') and h['used']==2 and h['done']==1 and
            h['fault']==h['overflow']==0 and 0<=h['deferred']<2**32 and
            all(q['parent']==identity['parent'] and q['epoch']==identity['child'] and q['role']==identity['role'] for q in [h]+a) and
            all(q['handle']==identity['handle'] and q['installation']==identity['installation'] for q in n))
        labels=_trace(data,identity['role'],runtime=True)
        checks['normal_labels']=(len(labels)==3 and len({q['tag'] for q in a})==2 and
            all(any(s['tag']==q['tag'] and s['generation']==q['parent'] and s['epoch']==q['epoch'] and
                s['packets'][0]['canonical']==decode_parameters(0x23,v['label']) for s in labels)
                for q,v in zip(a,w)))
        checks['actual_target_readback']=all(
            q['result']==q['parent_close']==z['fault']==0 and q['applied']==1 and
            q['sequence']==i+1 and q['old_revision']==i+1 and q['new_revision']==q['committed']==i+2 and
            z['published']==z['configured']==z['verified']==z['map_verified']==1 and z['lease']>0 and
            z['old_period']==z['new_period']==80 and q['origin']==z['last_old']+1 and z['event']==q['origin']&65535 and
            0<=z['tick']<=MASK and 0<=z['fine']<125 and 0<z['programmed_us']<=q['completed_us'] and
            0<=z['packet_before']<=z['packet_after']<=z['tx_after']<2**39 and
            0<=z['tx_before']<=z['tx_after'] and 0<=z['rx_before']<=z['rx_after']<2**39 and
            z['map_revision']>0 and 0<=z['effective']<=MASK and re.fullmatch('[0-9a-f]{20}',z['map']) is not None and
            z['span_us']==(reservation_us+250 if media and type(reservation_us) is int else 6000 if identity['role']==0 else 6500)
            for i,(q,z) in enumerate(zip(a,n)))
        origin=0;old_hex=open_wire;wire_ok=True
        for i,(q,z,v) in enumerate(zip(a,n,w)):
            old,new,ind=decode_wire(v['old']),decode_wire(v['new']),decode_indication(v['indication'])
            parameter=decode_parameters(0x23,v['label']);canon={k:t for k,t in new.items() if k not in ('instant','slot','_r0','_r1')}
            parameter.pop('tag')
            wire_ok &= (v['old']==old_hex and canon==parameter and
                {k:t for k,t in old.items() if k!='instant'}=={k:t for k,t in new.items() if k!='instant'} and
                new['first_sdu']==new['second_sdu']==sdu and new['first_period_us']==new['second_period_us']==10000 and
                ind['tag']==q['tag'] and ind['set_id']==old['set_id'] and ind['group_id']==old['group_id'] and
                ind['offset']==(81 if i==0 else 79) and z['last_old']>=origin and
                ind['instant']==(old['instant']+(z['last_old']-origin)*80)&MASK and new['instant']==(ind['instant']+ind['offset'])&MASK)
            old_hex=v['new'];origin=q['origin']
        checks['phase_wire_consistent']=bool(wire_ok)
        checks['retired_then_new_rx']=(all(q['rx_held']==q['tx_held']==q['schedule_held']==0 and
            0<q['completed_us']<=q['radio_us']<2**64 and 0<=q['valid_before']<q['valid_after']<2**32 for q in a) and
            a[1]['rx_epoch']==a[0]['rx_epoch']+(0 if media else 1) and a[1]['completed_us']>a[0]['radio_us'] and
            a[1]['origin']>a[0]['origin'] and n[1]['tx_before']>=n[0]['tx_after'] and n[1]['rx_before']>=n[0]['rx_after'])
        out['installation_observation_pass']=all(checks.values())
        d=out['progress']
        if d['available'] and d['complete']:
            d['complete']=(len(d['records'])==len(a) and all(
                z['index']==q['index'] and z['sequence']==q['sequence'] and
                (not q['applied'] or 0<z['armed_us']<=q['completed_us']) and
                (not v['verified'] or (z['native_checkpoint']==15 and z['guard1']==6 and z['result1']==0))
                for z,q,v in zip(d['records'],a,n)))
        if d['available'] and d['complete']:
            for z,q,v in zip(d['records'],a,n):
                if z['version']<3 or not q['applied']:continue
                ended=[x for x in d['ended'] if x['index']==q['index']]
                d['complete'] &= (all(x['normal']==1 and x['parent']==q['parent'] and x['installation']==v['installation'] and
                    x['lease']==v['lease'] for x in ended) and ended[0]['next']<=v['last_old'] and
                    ended[1]['next']>=v['last_old']+2 and ended[0]['captured_us']<=ended[1]['captured_us'] and
                    v['programmed_us']<=ended[1]['captured_us']<=q['completed_us'])
        if d['available'] and d['complete']:
            for z,q,v in zip(d['records'],a,n):
                if z['version']<4 or not q['applied']:continue
                arb=[x for x in d['arbiters'] if x['index']==q['index']][0]
                if q['role']==1:
                    d['complete'] &= arb['observed']==0 and not arb['result']
                else:
                    ended=[x for x in d['ended'] if x['index']==q['index']]
                    d['complete'] &= (arb['observed']==1 and arb['parent']==q['parent'] and arb['scope']==q['epoch'] and
                        arb['held']==arb['fault']==arb['queued_held']==0 and arb['ended']==1 and
                        arb['restores']==int(arb['deferred']>0) and
                        0<arb['started_us']<=v['programmed_us']<=ended[1]['captured_us']<=arb['released_us']<=q['completed_us'] and
                        arb['released_us']<arb['deadline_us'])
        if d['available'] and d['complete']:
            for z,q,v in zip(d['records'],a,n):
                if z['version']<5 or not q['applied']:continue
                at=[x for x in d['attempts'] if x['index']==q['index']][0]
                before,after=[x for x in d['cursors'] if x['index']==q['index']]
                d['complete'] &= (at['observed']==1 and at['stage']==10 and at['result']==0 and at['retained']==1 and
                    at['publication']==7 and at['future']==14 and at['future_result']==0 and at['mismatch']==0 and at['seen']==7 and
                    at['last_old']==v['last_old'] and at['groups']<=at['last_old'] and
                    at['request_event']==v['event'] and at['request_tick']==v['tick'] and at['request_fine']==v['fine'] and at['request_period']==v['new_period'] and
                    before['pending']==0 and after['pending']==1 and after['pending_event']==at['request_event'] and
                    after['pending_tick']==at['request_tick'] and after['pending_fine']==at['request_fine'] and after['pending_period']==at['request_period'] and
                    all(before[k]==after[k] for k in ('period','tick','duration8','duration12','event','fine','processed')))
        if d['available'] and d['complete']:
            for z,q in zip(d['records'],a):
                if z['version']<6 or not q['applied']:continue
                retry=[x for x in d['retries'] if x['index']==q['index']][0]
                at=[x for x in d['attempts'] if x['index']==q['index']][0]
                d['complete'] &= q['completed_us']<retry['deadline_us']
                if retry['count']:
                    first=[x for x in d['first_attempts'] if x['index']==q['index']][0]
                    d['complete'] &= all(first[k]==at[k] for k in ('last_old','request_period','request_tick','request_event','request_fine'))
        out['observation_pass']=out['installation_observation_pass'] and (not out['progress']['available'] or out['progress']['complete'])
    except (ValueError,KeyError,TypeError,UnicodeError) as error:out['error']=str(error)
    return out


def pair(boards):
    if len(boards)!=2 or not all(b['observation_pass'] for b in boards.values()):return False
    a,b=list(boards.values())
    return ({a['header'][0]['role'],b['header'][0]['role']}=={0,1} and
        all(x['origin']==y['origin'] and x['tag']==y['tag'] for x,y in zip(a['applied'],b['applied'])) and
        all(x['event']==y['event'] and x['effective']==y['effective'] and x['map']==y['map'] for x,y in zip(a['native'],b['native'])) and
        all(x==y for x,y in zip(a['wire'],b['wire'])))


def campaign(path):
    path=Path(path);metadata=json.loads((path/'campaign.json').read_text());maps=map_campaign(path);fences=fence_campaign(path);boards={}
    for serial,expected in metadata['expected_boards'].items():
        build=Path(expected['build']);m=json.loads((build/'manifest.json').read_text())
        if (not verify(build/'manifest.json','build')['pass'] or type(expected.get('iob_update_empty_phase_version')) is not int or
            expected['iob_update_empty_phase_version']!=m.get('iob_update_empty_phase_version') or m.get('iob_update_empty_phase_version')!=1 or
            expected.get('pcm_session_audit') is True or m.get('pcm_session_audit') is True):raise ValueError('explicit verified EMPTY ISO update builds required')
        linked((build/'linked.asm').read_text())
        raw=(path/(serial+'.uart.bin')).read_bytes();data=raw[metadata.get('reset_offsets',{}).get(serial,0):]
        start=data.find(b'[AUDIOCTRL] BOOT ');data=data[start:] if start>=0 else b''
        if (hashlib.sha256(raw).hexdigest()!=maps['inputs'][serial]['raw_sha256'] or
            hashlib.sha256(data).hexdigest()!=maps['inputs'][serial]['selected_sha256']):raise ValueError('UART changed between reviews')
        identity=maps['boards'][serial]['header'];open_rows=re.findall(rb'SERVICE_CHANNEL_READY [^\r\n]* wire=([0-9a-f]{112}) map=',data)
        if not identity or len(open_rows)!=1:raise ValueError('actual native owner and unique OPEN required')
        boards[serial]=board(data,identity,open_rows[0].decode())
    return dict(scope=__doc__,source=str(path.resolve()),inputs=maps['inputs'],boards=boards,
        original_control_pass=maps['original_control_pass'],initial_live_map=maps['pair']['observation_pass'],
        final_native_retirement=fences['observation_pass'],pair_phase_and_map_match=pair(boards),
        observation_pass=maps['pair']['observation_pass'] and fences['observation_pass'] and pair(boards),
        full_acceptance=False,pcm_acceptance=False,auto_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:r=campaign(a.campaign)
    except (OSError,ValueError,KeyError,TypeError) as error:r=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(r,indent=2));return 0 if r['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
