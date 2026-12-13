#!/usr/bin/env python3
"""Read-only first-event map evidence. Never rewrites the original control verdict."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from service_channel_evidence import native_channel_rows
from pcm_session_evidence import pcm_boot_epoch

HEADER='version parent child role handle installation result events switches fault startup capacity changes kept change_capacity overflow invalid saturated irq'.split()
PLAN='version parent child role handle installation anchor group reservation'.split()
EVENT='version parent child role handle installation sample ordinal local local_fine begin begin_fine remote remote_fine counter revision effective ref age span before after lm_after native'.split()
BIND='version parent child role handle installation valid bound_parent acb head revision effective begin begin_fine remote remote_fine span ref age'.split()
PARENT_HEADER='version parent child role handle installation result latest count truncated'.split()
PARENT_ROW='version parent child role handle installation result revision effective queued refreshed pre applied acked late failed approved settled'.split()
SELECTED_PARENT_ROW=PARENT_ROW[:6]+['index']+PARENT_ROW[6:]
IDENTITY='parent child role handle installation'.split()
ARBITER='version parent child role handle installation result generation scope procedure serial held ended deferred restores fault started_us deadline_us released_us irq'.split()
ENTRY='version parent child role handle installation generation scope serial calls held_calls irq_calls other_owner existing unavailable map_queued_held parent_table parent_state owner_tid caller_tid first_held_tid reason first_reason saturated irq'.split()
ENTRY2=ENTRY[:ENTRY.index('parent_table')]+['event','destination']+ENTRY[ENTRY.index('parent_table'):]
CLOCK_RETRY='version parent child count first_us last_us deadline_us handle reference stage published native_status result irq'.split()
REPORT_SCOPE='version parent child role handle installation captured_us begin_us end_us parent_result map_result dropped released idle irq'.split()
INITIAL_PREPARE='version parent role requests actions comparisons forced forwarded forced_forwarded requested_us handled_us send_result native_result enabled requested saturated irq'.split()
FAULT='version parent child role handle installation fault state retired owned phase_result phase_parent starts cancels counter_fault stage error valid scheduled event local fine expected irq'.split()
REJECT='version parent child role handle installation observed revision effective remote remote_fine ref age selection_only'.split()
EVENT_MAP_REJECT=('version parent child role handle installation event step error checked_us reference_us sequence '
    'reference_invalid t_valid ref_interval live_interval remote_valid remote remote_fine history truncated oldest '
    'latest latest_us timeline_fault irq').split()
MAP_ACK_PATH=('version parent child role handle installation event revision instant tx_seen tx_ref unmatched '
    'action action_ref approved irq').split()
MAP_ACK_PATH_2=MAP_ACK_PATH[:-1]+['refresh_paths','irq']
MAP_TXPD=('version parent child role handle installation event revision instant state walked matches '
          'head head_status10 position index payload status8 status10 irq').split()
MAP_TX_CURSOR=('version parent child role handle installation event revision instant descriptor '
               'now_valid now_ptr now_event now_ref now_return now_selected now_payload now_status10 '
               'refresh_valid refresh_ptr refresh_event refresh_ref refresh_return refresh_selected '
               'refresh_cursor_payload refresh_status10 refresh_payload irq').split()
RETIRED_FAULT='generation epoch fault native_fault owner_fault state native_retired native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive irq'.split()
TAGS=('FIRST_EVENT_MAP','STARTUP_EVENT_MAP','CURRENT_MAP','BEFORE_TRANSITION_MAP','TRANSITION_MAP')
MASK=(1<<30)-1


def _rows(data,tag,fields,hex_fields=()):
    pattern=rb'\[AUDIOCTRL\] '+tag.encode()+b' '+b' '.join(x.encode()+rb'=(-?\d+)' for x in fields)
    for key,n in hex_fields:pattern+=b' '+key.encode()+rb'=([0-9a-f]{'+str(n).encode()+rb'})'
    if 'irq' not in fields:pattern+=rb' irq=(0)'
    pattern+=rb'\r?\n'
    matches=list(re.finditer(pattern,data));rows=[]
    for m in matches:
        row=dict(zip(fields,map(int,m.groups()[:len(fields)])))
        row.update({key:m.groups()[len(fields)+i].decode() for i,(key,_) in enumerate(hex_fields)})
        row['_at']=m.start();rows.append(row)
    return rows,len(matches)==data.count(b'[AUDIOCTRL] '+tag.encode()+b' ')


def _delta(a,b):
    d=(a-b)&MASK
    return d if d<1<<29 else d-(1<<30)


def _inside(row,instant):
    start=_delta(row['remote'],instant)*125+row['remote_fine']
    return start<0<start+row['span']


def retired_report(data,expected,identity):
    version=expected.get('pcm_retired_report_version',0)
    fields=REPORT_SCOPE[:-1]+['parent_retired','irq'] if type(version) is int and version in (2,3,4) else REPORT_SCOPE
    rows,valid=_rows(data,'RETIRED_DETAIL_SCOPE',fields)
    if type(version) is not int or version not in (0,1,2,3,4):return False,rows
    if not version:return valid and not rows,rows
    if (not valid or len(rows)!=1 or not identity or expected.get('pcm_session_audit') is not True or
        expected.get('service_channel_audit') is not True or expected.get('pcm_cold_control_version',0)!=0):return False,rows
    q=rows[0]
    completed=list(re.finditer(rb'^\[AUDIOPCM\] EVENT type=0 op=5 result=0 state=0 sync=0 generation=([1-9]\d*) irq=0\r?\n',data,re.M))
    tags=(b'[AUDIOPCM] TX_RAW_SCOPE ',b'[AUDIOPCM] RX_RADIO ',b'[AUDIOPCM] TX_LEDGER ',b'[AUDIOCTRL] CHANNEL_MAP_SCOPE ')
    bulk=[m.start() for tag in tags for m in re.finditer(re.escape(tag),data)]
    ok=(q['version']==version and all(q[k]==identity[k] for k in IDENTITY) and
        q['parent_result']==q['map_result']==q['dropped']==q['irq']==0 and q['released']==q['idle']==1 and
        0<q['captured_us']<=q['begin_us']<=q['end_us']<2**64 and len(completed)>0 and bulk and
        completed[-1].end()<=min(bulk) and max(bulk)<q['_at'])
    if version in (2,3,4):
        # V1 remains a historical local-idle observation, including its original
        # failure. V2 explicitly separates frozen values from post-parent output.
        def pcm(tag,fields):
            pattern=rb'^\[AUDIOPCM\] '+tag.encode()+b' '+b' '.join(k.encode()+rb'=(\d+)' for k in fields)+rb' irq=0\r?\n'
            found=list(re.finditer(pattern,data,re.M))
            return [dict(zip(fields,map(int,m.groups())),_at=m.start(),_end=m.end()) for m in found],len(found)==data.count(b'[AUDIOPCM] '+tag.encode()+b' ')
        captured,cok=pcm('REPORT_CAPTURE','version session parent captured_us stored capacity dropped'.split())
        emitted,eok=pcm('REPORT_EMIT_BEGIN','version session parent captured_us'.split())
        finished,fok=pcm('REPORT_EMIT_END','version session parent dropped'.split())
        disconnected=list(re.finditer(rb'^\[AUDIOCTRL\] CONNECTION id=\d+ state=2 [^\r\n]*irq=0\r?\n',data,re.M))
        closed=list(re.finditer(rb'^\[AUDIOCTRL\] PCM_CONFIG_CLOSE generation='+str(identity['parent']).encode()+rb' active=0 ap1=0 ap2=0 irq=0\r?\n',data,re.M))
        summaries=list(re.finditer(rb'^\[AUDIOPCM\] END [^\r\n]+irq=0\r?\n',data,re.M))
        ok &= (q['parent_retired']==1 and cok and eok and fok and len(captured)==len(emitted)==len(finished)==1 and
            len(disconnected)>0 and len(closed)>0 and len(summaries)==1)
        if ok:
            c,e,f=captured[0],emitted[0],finished[0]
            ok &= (all(r['version']==version and r['parent']==identity['parent'] for r in (c,e,f)) and
                0<c['session']==e['session']==f['session'] and c['stored']==1 and c['capacity'] in (1,2) and
                c['dropped']==f['dropped']==0 and c['captured_us']==e['captured_us'] and
                q['captured_us']<=c['captured_us']<=q['begin_us'] and
                c['_at']<disconnected[-1].start() and
                max(disconnected[-1].end(),closed[-1].end())<=min(bulk) and
                q['_at']<e['_at']<summaries[0].start()<f['_at'])
            if version==2:
                ok &= completed[-1].end()<=c['_at']
            else:
                # The two explicit deferred contracts share the SAME copied
                # journal/retirement proof. V3 restart and explicit V4 BODY modes must
                # not be selected by relabelling a legacy V2 UART capture.
                from control_journal_evidence import control_journal_observation
                journal=control_journal_observation(data,[],[],version=2,baseline=True,
                    expected_parent=identity['parent'])
                records=journal.get('records',[])
                release=[r for r in records if r['kind']==0 and r['event']['op']==5]
                jbegin=data.find(b'[AUDIOPCM] CONTROL_JOURNAL ')
                jend=re.search(rb'^\[AUDIOPCM\] CONTROL_JOURNAL_END [^\r\n]*\r?\n',data,re.M)
                source_contract=(type(expected.get('pcm_baseline_journal_version')) is int and
                    expected['pcm_baseline_journal_version']==1 and expected.get('pcm_restart_experiment') is True) if version==3 else False
                if version==4:
                    from pcm_profile import periodic_body_profile
                    try:
                        periodic_body_profile(dict(expected,control_node=expected.get('control_node',expected.get('node'))))
                        source_contract=(type(expected.get('pcm_body_periodic_journal_version')) is int and
                            expected['pcm_body_periodic_journal_version']==1)
                        completed_events=[z['event'] for z in records if z['kind']==0]
                        g=completed_events[0]['generation'] if completed_events else 0
                        following=lambda n:((n+1)&0xffffffff) or 1
                        from pcm_profile import body_restart_policy
                        restart=body_restart_policy(expected)
                        g1=following(g);g2=following(g1)
                        ops=[0,1,2,3,4,3,4,5] if restart else [0,1,2,3,4,5]
                        states=[1,2,3,4,3,4,3,0] if restart else [1,2,3,4,3,0]
                        generations=[g,g,g,g,g1,g1,g2,following(g2)] if restart else [g,g,g,g,g1,g2]
                        source_contract &= (0<g<2**32 and
                            [z['op'] for z in completed_events]==ops and
                            [z['state'] for z in completed_events]==states and
                            [z['generation'] for z in completed_events]==generations)
                    except ValueError:source_contract=False
                ok &= (source_contract and
                    journal['observation_pass'] and len(release)==1 and jend is not None and
                    max(disconnected[-1].end(),closed[-1].end())<=jbegin and
                    completed[-1].end()<=jend.end()<=min(bulk))
                if ok:
                    r=release[0]
                    ok &= (r['event']['type']==r['event']['result']==r['event']['state']==r['event']['sync']==0 and
                        r['generation']==int(completed[-1][1]) and
                        0<r['captured_us']<=c['captured_us'] and
                        all(z['captured_us']<=c['captured_us'] for z in records))
    return bool(ok),rows


def initial_map_prepare(data,expected,identity,parent_entries):
    rows,valid=_rows(data,'INITIAL_MAP_PREPARE',INITIAL_PREPARE)
    version=expected.get('service_channel_initial_map_version',0)
    if type(version) is not int or version not in (0,1):return False,rows
    if version==0:return bool(valid and not rows),rows
    if not valid or len(rows)!=1 or not identity:return False,rows
    q=rows[0];ok=(q['version']==1 and q['parent']==identity['parent'] and q['role']==identity['role'] and q['role'] in (0,1) and
        q['saturated']==q['irq']==q['send_result']==0 and q['enabled'] in (0,1) and q['requested'] in (0,1) and
        q['requests']==q['requested'] and q['requests']<=1 and q['native_result'] in (0,1,2) and
        0<=q['forced_forwarded']<=q['forced']<=q['comparisons']<=q['actions']<2**32 and
        q['forced_forwarded']<=q['forwarded']<=q['actions'])
    if q['requests']==0 or q['role']==1:
        ok &= all(q[k]==0 for k in INITIAL_PREPARE if k not in ('version','parent','role'))
    else:
        ok &= (0<q['requested_us']<=q['handled_us']<2**64 and q['actions']>0)
    if q['forced_forwarded']:
        # Forwarded is native ownership transfer, not an ACK. Independent first
        # parent/actual-event checks must STILL prove acceptance/settled/live map.
        # Refresh was eligible only at native revision0: its actual transaction
        # is revision1, not necessarily the head selected by the first child.
        # Natural updates may legitimately finish before OPEN publication.
        refresh=[p for p in parent_entries if p['revision']==1]
        fields=('revision','effective','old','new','approved','settled')
        ok &= (q['forced_forwarded']==1 and len(refresh)>0 and
            refresh[0]['old']==refresh[0]['new'] and refresh[0]['approved']==refresh[0]['settled']==1 and
            all(all(p[k]==refresh[0][k] for k in fields) for p in refresh))
    return bool(ok),rows


def _event_sed(protocol,projected):
    """The authenticated parent is never filtered. Only its child uses 2 MHz centres."""
    from analyze_control import native_sed_map
    wire=bytes.fromhex(protocol)
    if projected:
        # RF indices, before compression to the 76 physical SED bits. The
        # pinned 309 chnl_calc_gle_2m_phy_chnl_map_from_1m operates in this domain.
        if wire[0]&1 or wire[2]&0x40 or wire[9]&0xc0:return None
        wire=bytes(x&m for x,m in zip(wire,bytes.fromhex('54551555555555555515')))
        if int.from_bytes(wire,'little').bit_count()<2:return None
    return native_sed_map(wire).hex()


def _b2_event_fence(data,h,p,lease,wire):
    """The per-event checks are independent of any assumed G channel policy."""
    fields={
        'VENDOR_B2_FENCE':'child group label checks updates overflow',
        'QUERY_VENDOR_CONTEXT':'group label precursor proposal member instant ticks sdu_g sdu_t rejected duplicates error retired',
        'QUERY_VENDOR_MAP_SCOPE':'group label entries stale short outside unprotected protected delegated armed after_b2 overflow',
        'QUERY_VENDOR_MAP_RX':'op13 ref13 bad13 op209 ref209 len209 not35 decl209 not32 r03_13 r0c_13 r03_209 r0c_209 r03_203 r0c_203 bad_reply'}
    records=[]
    for tag,names in fields.items():
        rows,valid=_rows(data,tag,('version generation acb '+names).split())
        if not valid or len(rows)!=1:return False
        row=rows[0]
        if (row['version']!=1 or row['generation']!=h['parent'] or row['acb']!=lease['acb'] or
            any(row[k]<0 or row[k]>=2**32 for k in names.split()) or
            ('group' in row and (row['group'],row['label'])!=tuple(wire[:2]))):return False
        records.append(row)
    fence,context,scope,rx=records
    return (wire[:2]==b'\x08\x00' and fence['child']==h['child'] and
        fence['checks']==h['events'] and fence['updates']==fence['overflow']==h['switches']==0 and
        context['precursor']==context['proposal']==context['retired']==1 and
        context['member']==context['rejected']==context['duplicates']==context['error']==0 and
        context['instant']==p['anchor'] and context['ticks']==p['group']==80 and
        context['sdu_g']==context['sdu_t']==320 and
        scope['stale']==scope['short']==scope['outside']==scope['overflow']==0 and
        scope['entries']==scope['protected']+scope['unprotected']<=65535 and
        2<=scope['armed']<=scope['protected'] and scope['after_b2']<=scope['armed'] and
        rx['op13']<=scope['delegated']<=scope['protected']-2 and
        all(rx[k]==0 for k in ('bad13','op209','ref209','len209','not35','decl209','not32','bad_reply')))


def _vendor_child_policy(data,expected,h,p,lease):
    """None keeps the legacy contract. Neither matching bytes nor UART alone opt in."""
    version=expected.get('vendor_child_map_version',0)
    marker=b'[AUDIOCTRL] VENDOR_CHILD_MAP'
    b2='vendor_b2_map_version' in expected
    if b2:
        if (type(expected['vendor_b2_map_version']) is not int or expected['vendor_b2_map_version']!=1
            or type(version) is not int or version!=1):return False
    elif b'[AUDIOCTRL] VENDOR_B2_FENCE' in data:return False
    if type(version) is int and version==0 and marker not in data:return None
    if (type(version) is not int or version!=1 or data.count(marker)!=1 or
        type(expected.get('service_channel_map_binding_version')) is not int or
        expected['service_channel_map_binding_version']!=1 or not lease or h['role']!=1 or
        any(r['version']!=1 or any(r[k]!=h[k] for k in IDENTITY) for r in (h,p,lease))):
        return False
    ident=' '.join(f'{k}={h[k]}' for k in IDENTITY)
    policy=marker+f' version=1 {ident} policy={2 if b2 else 1} irq=0'.encode()
    if not re.search(rb'^'+re.escape(policy)+rb'\r?\n',data,re.M):return False
    # Require the protected long B2, including group/label, member, instant
    # and parent map. Its packet carries no bandwidth: check the radio report
    # and both PHY fields of the plan independently.
    wire=bytes.fromhex(p['wire'])
    if b2 and not _b2_event_fence(data,h,p,lease,wire):return False
    owner=f"generation={h['parent']} acb={lease['acb']}".encode()
    b2=re.findall(rb'^\[AUDIOCTRL\] QUERY_VENDOR_OPEN_RX version=2 index=\d+ '+owner+
        rb' role=1 peer_type=\d+ peer=[0-9a-f]{12} reference=[1-9]\d* protection=3840 '
        rb'opcode=00b2 related=00b2 length=36 pdu=([0-9a-f]{72}) irq=0\r?\n',data,re.M)
    if len(b2)!=1 or data.count(b' opcode=00b2 related=00b2 ')!=1:return False
    packet=bytes.fromhex(b2[0].decode())
    parent=packet[11:21].hex()
    if (packet[:10]!=b'\xb2\x00\x21'+wire[:2]+b'\x00'+wire[2:6] or packet[10]&7 or
        wire[28:30]!=b'\x00\xf5' or wire[22:25]!=wire[25:28] or not any(wire[22:25]) or
        lease['map']!=_event_sed(parent,False) or p['map']!=_event_sed(parent,True)):
        return False
    pid=wire[22:25][::-1].hex().encode()
    radio=rb'^\[AUDIOCTRL\] QUERY_VENDOR_RADIO version=3 '+owner+b' pid='+pid+(
        rb' period_g=10000 period_t=10000 pdu_g=327 pdu_t=327 slot_g=13 slot_t=13 '
        rb'frame=0 bw=1 pilot=3 stage=6 result=0 irq=0\r?\n')
    maps,valid=_rows(data,'QUERY_VENDOR_RADIO_MAP',
        'version generation acb local_begin phase_us ref reservation revision effective'.split(),
        (('peer',20),('parent_sed',20)))
    return bool(data.count(b'[AUDIOCTRL] QUERY_VENDOR_RADIO ')==1 and re.search(radio,data,re.M) and
        valid and len(maps)==1 and maps[0]['version']==1 and maps[0]['generation']==h['parent'] and
        all(maps[0][k]==lease[k] for k in ('acb','revision','effective')) and
        maps[0]['peer']==parent and maps[0]['parent_sed']==lease['map'])


def pcm_gfsk2m_wire(hexadecimal):
    """Only the standard, protected, symmetric WS63 diagnostic plan."""
    from business_review_evidence import decode_wire
    w=decode_wire(hexadecimal)
    fixed=dict(set_id=1,group_id=1,group_interval=80,event_interval=26,intra_us=125,
        inter_us=125,events=1,anchor_delay_us=0,reference_delay_us=0,slot=4,
        receiver_order=1,first_feedback=26,second_feedback=7)
    side=dict(adaptation=0,frame=0,bw=1,pilot=3,sdu=320,period_us=10000,
        pdu=327,max_time=13,new_packets=1,crc=0x555555,flush=1,crc_type=0)
    for prefix in ('first_','second_'):
        fixed.update({prefix+k:v for k,v in side.items()})
    if not (0<=w['instant']<=MASK and 0<w['first_id']==w['second_id'] and
            all(w[k]==v for k,v in fixed.items())):
        raise ValueError('unexpected 2 MHz diagnostic wire')
    return w


def _pcm_gfsk2m_policy(data,expected,h,p,lease):
    """Independent opt-in; do not accept a B2 witness or a T-only override."""
    marker=b'[AUDIOCTRL] PCM_GFSK2M_MAP'
    versions=('pcm_gfsk2m_version','service_channel_live_map_version',
              'service_channel_map_binding_version','service_channel_first_parent_version')
    if (any(type(expected.get(k)) is not int or expected[k]!=1 for k in versions) or
        any(expected.get(k) is not True for k in ('pcm_secure_experiment','pcm_session_audit','service_channel_audit')) or
        type(expected.get('node')) is not int or expected['node']!=1+h['role'] or
        'vendor_b2_map_version' in expected or
        any(type(expected.get(k,0)) is not int or expected.get(k,0)!=0 for k in
            ('vendor_child_map_version','vendor_install_version','pcm_body_transport_version','pcm_body_periodic_version')) or
        any(t in data for t in (b'[AUDIOCTRL] VENDOR_',b'[AUDIOCTRL] QUERY_VENDOR_')) or
        not lease or data.count(marker)!=1 or p['reservation']!=3250+500*h['role'] or
        any(r['version']!=1 or any(r[k]!=h[k] for k in IDENTITY) for r in (h,p,lease))):
        return False
    ident=' '.join(f'{k}={h[k]}' for k in IDENTITY)
    policy=marker+f' version=1 {ident} policy=1 irq=0'.encode()
    try:pcm_gfsk2m_wire(p['wire'])
    except ValueError:return False
    return bool(re.search(rb'^'+re.escape(policy)+rb'\r?\n',data,re.M))


def _event_readback(expected,projected,pin,proof,event):
    # A different B2 source never excuses an invalid or unprojectable live parent.
    current=_event_sed(proof['new'],projected)
    if current is None:return False
    chosen=_event_sed(pin['new'],True) if projected and 'vendor_b2_map_version' in expected else current
    return chosen==event['selected']==event['live']


def first_parent_evidence(expected,rows,shape_ok,identity,parent,history,first,events,*,projected=False):
    """Declared new evidence, never retroactive repair of a legacy FAIL.

    One actual first-event witness plus the unchanged four-entry working tail.
    The union must still cover EVERY revision1..latest without gaps. Six or
    more revisions cannot be certified by this bounded facility alone.
    """
    version=expected.get('service_channel_first_parent_version',1 if projected else 0)
    valid=(type(version) is int and version in (0,1) and shape_ok)
    if version!=1:return bool(valid and not rows),history
    valid &= expected.get('service_channel_map_binding_version')==1 and len(rows)==1
    if not valid:return False,history
    pin=rows[0]
    valid &= (pin['version']==1 and all(pin[k]==identity[k] for k in IDENTITY) and
        pin['result']==pin['failed']==0 and pin['approved']==pin['settled']==1 and
        pin['revision']==first['revision'] and pin['effective']==first['effective'] and
        _event_sed(pin['new'],projected)==first['selected']==first['live'])
    valid &= (parent['result']==0 and 0<parent['count']==len(history)<=4 and
        parent['count']==min(parent['latest'],4) and parent['truncated']==int(parent['latest']>4) and
        [e['revision'] for e in history]==list(range(parent['latest']-parent['count']+1,parent['latest']+1)))
    merged={e['revision']:e for e in history}
    if pin['revision'] in merged:
        other=merged[pin['revision']]
        valid &= all(pin[k]==other[k] for k in ('revision','effective','old','new','approved','settled'))
    else:merged[pin['revision']]=pin
    union=sorted(merged.values(),key=lambda e:e['revision'])
    def protocol(s):
        raw=bytes.fromhex(s)
        return not(raw[0]&1 or raw[2]&0x40 or raw[9]&0xc0) and int.from_bytes(raw,'little').bit_count()>=2
    valid &= (0<len(union)==parent['latest']<=5 and
        [e['revision'] for e in union]==list(range(1,parent['latest']+1)) and
        all(e['version']==1 and all(e[k]==identity[k] for k in IDENTITY) and e['result']==e['failed']==0 and
            e['approved'] in (0,1) and e['settled'] in (0,1) and protocol(e['old']) and protocol(e['new']) for e in union) and
        all(e['approved']==e['settled']==1 for e in union[:-1]) and
        all(a['new']==b['old'] and _delta(b['effective'],a['effective'])>0 for a,b in zip(union,union[1:])) and
        all(e['revision'] in merged and merged[e['revision']]['effective']==e['effective'] and
            merged[e['revision']]['approved']==merged[e['revision']]['settled']==1 and
            _event_readback(expected,projected,pin,merged[e['revision']],e) for e in events))
    return bool(valid),union


def selected_parent_evidence(expected,rows,shape_ok,identity,parent,history,pinned,changes,events,*,projected=False):
    """Declared MEDIA1/BODY2 scopes, never a repair of legacy capture history.

    Retain actual selection witnesses plus first-event pin and working tail.
    Require a complete contiguous union, approved/settled selected revisions,
    matching readbacks and the entire event reservation between transitions.
    The8 change cap is unchanged; missing/overflow remains FAIL elsewhere.
    """
    version=expected.get('service_channel_selected_parent_version',0)
    if type(version) is not int or version not in (0,1,2) or not shape_ok:return False,history
    if not version:return not rows,history
    if version==2:
        from pcm_profile import periodic_body_profile
        try:profile=periodic_body_profile(dict(expected,control_node=expected.get("control_node",expected.get("node"))))
        except (ValueError,TypeError,KeyError):return False,history
        # BODY2 retains the SAME complete-union/span/readback equations. Its
        # newly explicit MEDIA intersection has already passed the exact BODY
        # profile check; an unselected phase flag remains rejected there.
        scope=expected.get('iob_media_update_phase_version',0)==profile['body_media_update_version']
    else:scope=type(expected.get('iob_media_update_phase_version')) is int and expected['iob_media_update_phase_version']==1
    if (not scope or
        type(expected.get('service_channel_first_parent_version')) is not int or expected['service_channel_first_parent_version']!=1 or
        expected.get('service_channel_map_binding_version')!=1 or len(pinned)!=1 or not events or
        not 0<=len(rows)==len(changes)<=8):return False,history
    first=events[0];pin=pinned[0]
    if (pin['revision']!=first['revision'] or pin['effective']!=first['effective'] or
        [r['index'] for r in rows]!=list(range(len(rows))) or
        parent['result']!=0 or not 0<parent['count']==len(history)<=4 or
        parent['count']!=min(parent['latest'],4) or parent['truncated']!=int(parent['latest']>4) or
        [r['revision'] for r in history]!=list(range(parent['latest']-parent['count']+1,parent['latest']+1))):return False,history
    def protocol(s):
        raw=bytes.fromhex(s)
        return not(raw[0]&1 or raw[2]&0x40 or raw[9]&0xc0) and int.from_bytes(raw,'little').bit_count()>=2
    merged={}
    for r in pinned+rows+history:
        if (r['version']!=1 or any(r[k]!=identity[k] for k in IDENTITY) or r['result']!=0 or r['failed']!=0 or
            r['approved'] not in (0,1) or r['settled'] not in (0,1) or not protocol(r['old']) or not protocol(r['new'])):return False,history
        prior=merged.get(r['revision'])
        if prior and any(r[k]!=prior[k] for k in ('effective','old','new','approved','settled')):return False,history
        merged[r['revision']]=r
    union=sorted(merged.values(),key=lambda r:r['revision'])
    if (not 0<len(union)==parent['latest']<=13 or [r['revision'] for r in union]!=list(range(1,parent['latest']+1)) or
        any(r['approved']!=1 or r['settled']!=1 for r in union[:-1]) or
        any(a['new']!=b['old'] or _delta(b['effective'],a['effective'])<=0 for a,b in zip(union,union[1:]))):return False,union
    for proof,event in zip(rows,changes):
        if (proof['revision']!=event['revision'] or proof['effective']!=event['effective'] or
            proof['approved']!=1 or proof['settled']!=1):return False,union
    for event in events:
        proof=merged.get(event['revision'])
        if not proof:return False,union
        start=_delta(event['remote'],proof['effective'])*125+event['remote_fine']
        next_proof=merged.get(proof['revision']+1)
        if (proof['effective']!=event['effective'] or proof['approved']!=1 or proof['settled']!=1 or start<0 or
            not _event_readback(expected,projected,pin,proof,event) or
            next_proof and start+event['span']>_delta(next_proof['effective'],proof['effective'])*125):return False,union
    return True,union


def clock_retry(data,expected,identity):
    rows,valid=_rows(data,'OPEN_CLOCK_RETRY',CLOCK_RETRY)
    version=expected.get('service_channel_clock_retry_version',0)
    if type(version) is not int or version not in (0,1):return False,rows
    if not version:return valid and not rows,rows
    if not valid or len(rows)!=1 or not identity:return False,rows
    q=rows[0]
    ok=(q['version']==1 and q['parent']==identity['parent'] and q['child']==identity['child'] and
        q['irq']==0 and 0<=q['count']<2**32-1)
    if not q['count']:
        ok &= all(q[k]==0 for k in 'first_us last_us deadline_us handle reference stage published native_status result'.split())
    else:
        ok &= (0<q['first_us']<=q['last_us']<q['deadline_us'] and
            q['deadline_us']-q['first_us']<=1500000 and 0<=q['handle']<256 and
            0<q['reference']<2**32 and q['stage']==3 and q['published']==0 and q['result']==-8 and
            -(1<<31)<=q['native_status']<(1<<31) and q['native_status']!=0)
    return bool(ok),rows


def arbitration(data,expected,identity,normal):
    rows,valid=_rows(data,'OPEN_MAP_ARBITER',ARBITER)
    revision=expected.get('service_channel_open_map_arbiter_version',0)
    if type(revision) is not int or revision not in (0,1,2):return False,rows
    if not revision:return not rows and valid,rows
    if expected.get('service_channel_map_binding_version')!=1:return False,rows
    if not valid or len(rows)!=1:return False,rows
    a=rows[0]
    ok=bool(identity and a['version']==1 and all(a[k]==identity[k] for k in IDENTITY) and
        a['result']==a['irq']==a['held']==0 and a['generation']==a['parent'])
    if a['role']==1:
        ok &= all(a[k]==0 for k in 'scope procedure serial ended deferred restores fault started_us deadline_us released_us'.split())
    else:
        ok &= (a['scope']==a['child'] and a['procedure']==1 and a['serial']>0 and a['started_us']>0 and
            a['started_us']<a['deadline_us']<=a['started_us']+2000000 and a['restores'] in (0,1))
        if normal:
            ok &= (a['ended']==1 and a['fault']==0 and a['started_us']<=a['released_us']<a['deadline_us'] and
                a['restores']==int(a['deferred']>0))
        else:ok &= a['ended'] in (1,2) and (a['ended']!=2 or a['restores']==a['released_us']==0)
    version=expected.get('service_channel_open_map_entry_version',0)
    es,evalid=_rows(data,'OPEN_MAP_ENTRY',ENTRY2 if version==2 else ENTRY)
    entry_ok=type(version) is int and version in (0,1,2) and evalid and (not version or version==revision)
    if version==0:entry_ok &= not es
    else:
        entry_ok &= len(es)==1
        if len(es)==1:
            e=es[0];a['entry']=e
            entry_ok &= (e['version']==version and all(e[k]==a[k] for k in IDENTITY+['generation','scope','serial']) and
                e['irq']==e['saturated']==0 and 0<=e['held_calls']<=e['calls']<2**32 and
                0<=e['irq_calls']+e['other_owner']<=e['calls'] and
                0<=e['existing']+e['unavailable']<=e['held_calls'] and
                0<=e['map_queued_held']<2**32 and 0<=e['reason']<=5 and 0<=e['first_reason']<=5 and
                (e['held_calls']>0 or e['first_reason']==e['first_held_tid']==0))
            a['entry_diagnosis']=('held request rejected by Host-owner predicate' if e['first_reason']==2 else
                'held request ran in IRQ; save was not attempted' if e['first_reason']==1 else
                'existing native MAP procedure preserved' if e['first_reason']==4 else
                'MAP queued during hold without a matching observed request entry' if e['map_queued_held'] and not e['held_calls'] else
                'entry evidence recorded; causal relation still UNKNOWN')
            if version==2 and e['first_reason']==5:
                bindings,bv=_rows(data,'FIRST_MAP_BIND',BIND,(('map',20),))
                frame=bool(bv and len(bindings)==1 and e['event']==0xb007f and
                    e['destination']==(0x1f0000|bindings[0]['acb']))
                entry_ok &= frame
                if frame and e['other_owner'] and a['deferred']:
                    a['entry_diagnosis']='verified native MAP callback admitted from a non-Host-owner task'
            if normal:entry_ok &= e['map_queued_held']==0
    a['entry_valid']=bool(entry_ok)
    ok &= entry_ok
    return bool(ok),rows


def acquisition_failure(data,identity):
    """First native acquisition decision, never supplies first-live/PCM proof."""
    fields='version parent child role handle installation observed reason result coarse fine instant scheduled_event completed_event window step have_schedule pending sed_valid irq'.split()
    rows,valid=_rows(data,'ACQUISITION_FAULT',fields)
    checks=dict(unique_record=valid and len(rows)==1,exact_owner=False,consistent_decision=False)
    labels=[]
    if checks['unique_record']:
        q=rows[0];checks['exact_owner']=bool(identity) and all(q[k]==identity[k] for k in IDENTITY) and q['version'] in (1,2) and q['irq']==0
        if q['observed']==0:
            checks['consistent_decision']=all(q[k]==0 for k in fields if k not in ['version',*IDENTITY,'irq'])
        elif q['observed']==1 and 0<=q['coarse']<=MASK and all(0<=q[k]<=65535 for k in ('fine','instant','scheduled_event','completed_event','window')) and 0<q['step']<=255 and all(q[k] in (0,1) for k in ('have_schedule','pending','sed_valid')):
            bad_fine=q['fine']>125 if q['version']==2 else q['fine']>=125
            bits=(0 if q['sed_valid'] else 1)|(0 if q['have_schedule'] else 2)|(4 if bad_fine else 0)|(8 if q['pending'] else 0)|(16 if (q['instant']-q['scheduled_event'])&65535!=2*q['step'] else 0)
            checks['consistent_decision']=(bits>0 and q['reason']==bits and q['result']==-11) or (bits==0 and q['reason']==32 and q['result']==-13)
            labels=[name for bit,name in ((1,'missing_sed'),(2,'missing_schedule'),(4,'fine_range'),(8,'pending_window'),(16,'instant_delta'),(32,'native_update_rejected')) if q['reason']&bit]
    return dict(checks=checks,rows=rows,decision_observed=bool(all(checks.values()) and rows[0]['observed']),reasons=labels,full_acceptance=False)


def acquisition_normalization(data,expected,identity,startup):
    fields='version parent child role handle installation result observed event coarse fine accepted fault irq'.split()
    rows,shape=_rows(data,'ACQUISITION_NORMALIZED',fields);version=expected.get('acquisition_normalization_version',0)
    result=dict(rows=rows,record_valid=False,normalized_request_observed=False,programmed_event_observed=False,full_acceptance=False)
    if type(version) is not int or version not in (0,2):return result
    if not version:result['record_valid']=shape and not rows;return result
    if not shape or len(rows)!=1 or not identity:return result
    q=rows[0];valid=(q['version']==2 and all(q[k]==identity[k] for k in IDENTITY) and
        q['result']==q['irq']==0 and q['observed'] in (0,1) and 0<=q['accepted']<2**32 and -(1<<31)<=q['fault']<(1<<31))
    if q['observed']:
        valid &= q['role']==1 and q['accepted']>0 and 0<=q['event']<=65535 and 0<=q['coarse']<=MASK and q['fine']==85
    else:valid &= q['event']==q['coarse']==q['fine']==0
    result['record_valid']=bool(valid);result['normalized_request_observed']=bool(valid and q['observed'])
    result['programmed_event_observed']=bool(result['normalized_request_observed'] and any(
        x['counter']==q['event'] and x['local']==q['coarse'] and x['local_fine']%125==q['fine'] and
        all(x[k]==q[k] for k in IDENTITY) and x['native']==0 and x['after']==x['lm_after']==1 for x in startup))
    return result


def map_reject_observation(data, fault, retired):
    """Join the first failed lookup to the original event and retired owner."""
    rows, exact = _rows(data, 'CHANNEL_MAP_REJECT', EVENT_MAP_REJECT)
    row = rows[0] if len(rows)==1 else None
    result = dict(record=row, valid=False, reason='unverified')
    names = ('input','parent','reference','projection','parent_map','timeline','conversion')
    if not (exact and row and fault and retired and row['version']==1 and fault['stage']==1
            and fault['phase_result']==0 and fault['phase_parent']==fault['parent'] and fault['valid']==1
            and retired['generation']==fault['parent'] and retired['epoch']==fault['child']
            and retired['native_retired']==1 and retired['parent_alive']==0 and retired['state']==fault['state']==6
            and retired['_at']<fault['_at']<row['_at'] and row['irq']==fault['irq']==retired['irq']==0
            and fault['retired']==1 and not fault['owned']
            and all(not retired[k] for k in 'native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done'.split())
            and all(row[k]==fault[k] for k in IDENTITY+['event','error'])
            and row['error']==retired['native_fault']<0 and 1<=row['step']<=len(names)
            and all(row[k] in (0,1) for k in ('reference_invalid','t_valid','remote_valid','truncated'))
            and 0<=row['event']<=65535 and 0<=row['history']<=4 and row['remote_valid']==int(row['step']>=5)
            and 0<=row['remote']<=MASK and 0<=row['remote_fine']<125 and 0<=row['oldest']<=MASK
            and all(0<=row[k]<2**64 for k in ('checked_us','reference_us','latest_us'))
            and all(0<=row[k]<2**32 for k in ('sequence','ref_interval','live_interval','latest'))):
        return result
    step=reason=names[row['step']-1]
    if step=='reference' and row['error']==-7:
        if row['reference_invalid']:reason='invalid_parent_reference'
        elif row['role']==1 and not row['t_valid']:reason='native_t_reference_cleared'
        elif row['ref_interval']!=row['live_interval']:reason='parent_interval_changed'
        elif not row['checked_us']:reason='reference_clock_unavailable'
        elif row['checked_us']<row['reference_us']:reason='reference_clock_reversed'
        elif row['checked_us']-row['reference_us']>100000:reason='parent_reference_expired'
    if step=='timeline' and row['error']==-7:
        if row['timeline_fault']==row['error']:reason='recorded_timeline_fault'
        elif row['checked_us']>=row['latest_us'] and row['truncated'] and row['history']==4 and _delta(row['remote'],row['oldest'])<0:
            reason='map_history_evicted'
        elif row['checked_us']<row['latest_us'] and not row['truncated']:reason='timeline_clock_reversed'
    return dict(result,valid=True,step=step,reason=reason)


def map_ack_path(data,rejection):
    rows,exact=_rows(data,'CHANNEL_MAP_ACK_PATH',MAP_ACK_PATH)
    version=1
    if not exact:
        rows,exact=_rows(data,'CHANNEL_MAP_ACK_PATH',MAP_ACK_PATH_2)
        version=2
    row=rows[0] if len(rows)==1 else None
    report=dict(record=row,valid=False,reason='unverified')
    rejected=rejection.get('record') if rejection.get('valid') else None
    if not (exact and row and rejected and row['version']==version and row['role']==row['irq']==0 and
            rejected['_at']<row['_at'] and rejected['remote_valid']==1 and rejected['step']==6 and
            all(row[k]==rejected[k] for k in IDENTITY+['event']) and
            row['revision']==rejected['latest']>0 and 0<=row['instant']<=MASK and
            row['tx_seen'] in (0,1) and row['action'] in (0,1,2) and row['approved'] in (0,1) and
            (version==1 or 0<=row['refresh_paths']<=3) and
            0<=row['unmatched']<=65535 and 0<=row['tx_ref']<=rejected['sequence'] and
            0<=row['action_ref']<=rejected['sequence'] and (row['tx_seen'] or not row['tx_ref']) and
            (row['action'] or not row['action_ref'])):
        return report
    result='recorded'
    if (rejected['error']==-3 and rejected['timeline_fault']==row['approved']==0 and
            _delta(rejected['remote'],row['instant'])>=0):
        if row['action']:result='action_entered_map_unapproved'
        elif row['tx_seen']:result='controller_confirm_seen_action_unobserved'
        elif row['unmatched']:result='native_confirm_could_not_be_associated'
        else:result='native_confirm_unobserved'
    if version==2:
        paths=row['refresh_paths']
        report.update(queue_refresh_observed=bool(paths&1),txpd_payload_refresh_observed=bool(paths&2))
    return dict(report,valid=True,reason=result)


def map_txpd_snapshot(data,ack):
    """Correlate a cold list read; raw status bits have no air verdict."""
    rows,exact=_rows(data,'CHANNEL_MAP_TXPD',MAP_TXPD)
    row=rows[0] if len(rows)==1 else None
    parent=ack.get('record') if ack.get('valid') else None
    report=dict(record=row,valid=False,observation='unverified')
    if not (exact and row and parent and not parent['approved'] and row['version']==1 and
            not row['irq'] and row['_at']>parent['_at'] and
            all(row[k]==parent[k] for k in IDENTITY+['event','revision','instant']) and
            row['state'] in (1,2,3) and 0<=row['matches']<=row['walked']<=16 and
            (row['state']!=3 or row['walked']==16) and
            all(0<=row[k]<=65535 for k in ('head_status10','payload','status8','status10'))):
        return report
    if row['walked']:
        if not 0<=row['head']<25:return report
    elif row['head'] or row['head_status10']:return report
    if row['matches']:
        if not (0<=row['index']<25 and 0<=row['position']<row['walked'] and
                (row['position']!=0 or (row['index']==row['head'] and row['status10']==row['head_status10']))):
            return report
    elif any(row[k] for k in ('position','index','payload','status8','status10')):return report
    observation={2:'invalid_snapshot',3:'scan_limit'}.get(row['state'])
    if observation is None:
        if not row['matches']:observation='no_match_in_programmed_list'
        elif row['matches']>1:observation='multiple_matches_in_programmed_list'
        elif row['status10'] & 0x80:observation='match_in_programmed_list_status10_bit7_set'
        else:observation='match_in_programmed_list_status10_bit7_clear'
    return dict(report,valid=True,observation=observation)


def map_tx_cursor(data,rejection,txpd):
    """SED pointers at two instants and same-parent accepted return progress."""
    rows,exact=_rows(data,'CHANNEL_MAP_TX_CURSOR',MAP_TX_CURSOR)
    row=rows[0] if len(rows)==1 else None
    pdu=txpd.get('record') if txpd.get('valid') else None
    fault=rejection.get('record') if rejection.get('valid') else None
    report=dict(record=row,valid=False,refresh_same_payload=None,pointer_at_refresh=None,
                pointer_at_reject=None,accepted_returns_after_refresh=None)
    if not (exact and row and pdu and fault and row['version']==1 and not row['irq'] and
            row['_at']>pdu['_at'] and all(row[k]==pdu[k] for k in IDENTITY+['event','revision','instant']) and
            all(0<=row[k]<=65535 for k in ('descriptor','refresh_payload','now_ptr','now_event','now_return',
                                          'refresh_ptr','refresh_event','refresh_return','now_payload',
                                          'now_status10','refresh_cursor_payload','refresh_status10')) and
            row['descriptor']%2==0 and (pdu['matches'] or not row['descriptor'])):
        return report
    for phase in ('now','refresh'):
        valid,pointer,event,ref,returned=(row[f'{phase}_{field}'] for field in ('valid','ptr','event','ref','return'))
        selected=row[f'{phase}_selected']
        payload=row['now_payload' if phase=='now' else 'refresh_cursor_payload']
        status=row[f'{phase}_status10']
        if not (valid in (0,1) and 0<=ref<=fault['sequence'] and (ref or not returned) and
                selected in (0,1) and (valid or not (pointer or event or ref or returned or selected)) and
                (not selected or (pointer and pointer%2==0)) and (selected or not (payload or status))):return report
    if ((row['now_ref'] and row['now_ref']!=fault['sequence']) or
        (not row['refresh_valid'] and row['refresh_payload'])):return report
    report['valid']=True
    if pdu['state']==1 and pdu['matches']==1 and row['descriptor']:
        if row['now_valid']:
            if row['now_ptr']!=row['descriptor']:report['pointer_at_reject']=False
            elif row['now_selected'] and row['now_payload']==pdu['payload']:report['pointer_at_reject']=True
        if row['refresh_valid']:
            report['refresh_same_payload']=row['refresh_payload']==pdu['payload']
            if report['refresh_same_payload']:
                if row['refresh_ptr']!=row['descriptor']:report['pointer_at_refresh']=False
                elif row['refresh_selected'] and row['refresh_cursor_payload']==pdu['payload']:
                    report['pointer_at_refresh']=True
    if row['now_ref'] and row['refresh_ref']:
        report['accepted_returns_after_refresh']=row['now_ref']-row['refresh_ref']
    return report


def fault_board(data,expected):
    """Quiet failure diagnostics only. Never supplies missing first-live proof."""
    fs,fok=_rows(data,'CHANNEL_MAP_FAULT',FAULT)
    rs,rok=_rows(data,'FIRST_MAP_REJECT',REJECT,(('selected',20),))
    present=bool(fs or rs or b'[AUDIOCTRL] CHANNEL_MAP_FAULT ' in data or b'[AUDIOCTRL] FIRST_MAP_REJECT ' in data)
    result=dict(present=present,checks={},fault_evidence_complete=False,safe_rejection_observed=False,
        first_map_change_proven=False,classification='no quiet fault evidence',full_acceptance=False)
    if not present:return result
    bs,bok=_rows(data,'FIRST_MAP_BIND',BIND,(('map',20),))
    ps,pok=_rows(data,'PLAN_MAP',PLAN,(('map',20),('wire',112)))
    hs,hok=_rows(data,'CHANNEL_MAP_SCOPE',HEADER)
    ph,phok=_rows(data,'CHANNEL_PARENT_MAP_SCOPE',PARENT_HEADER)
    pr,prok=_rows(data,'PARENT_MAP_TRANSITION',PARENT_ROW,(('old',20),('new',20)))
    retired,retok=_rows(data,'SERVICE_CHANNEL_FAULT_RETIRED',RETIRED_FAULT)
    checks=result['checks']
    checks['exact_shapes']=bool(fok and rok and bok and pok and hok and phok and prok and retok and
        len(fs)==len(rs)==len(bs)==len(ps)==len(hs)==len(ph)==len(retired)==1 and
        b'CHANNEL_MAP_FAULT_UNAVAILABLE ' not in data)
    result.update(fault=fs[0] if len(fs)==1 else None,rejected_selection=rs[0] if len(rs)==1 else None)
    if b'[AUDIOCTRL] CHANNEL_MAP_REJECT ' in data:
        result['event_map_rejection']=map_reject_observation(data,result['fault'],retired[0] if len(retired)==1 else None)
    if b'[AUDIOCTRL] CHANNEL_MAP_ACK_PATH ' in data:
        result['map_ack_path']=map_ack_path(data,result.get('event_map_rejection',{}))
    if b'[AUDIOCTRL] CHANNEL_MAP_TXPD ' in data:
        result['map_txpd_snapshot']=map_txpd_snapshot(data,result.get('map_ack_path',{}))
    if b'[AUDIOCTRL] CHANNEL_MAP_TX_CURSOR ' in data:
        result['map_tx_cursor']=map_tx_cursor(data,result.get('event_map_rejection',{}),result.get('map_txpd_snapshot',{}))
    if b'[AUDIOCTRL] ACQUISITION_FAULT ' in data:
        result['acquisition_failure']=acquisition_failure(data,result['fault'])
    if not checks['exact_shapes']:
        result['classification']='FAIL/UNKNOWN: incomplete quiet fault evidence';return result
    f,r,b,p,h,history,ret=fs[0],rs[0],bs[0],ps[0],hs[0],ph[0],retired[0]
    checks['publication_clock_retries'],result['clock_retries']=clock_retry(data,expected,f)
    checks['open_map_arbitration'],result['arbitration']=arbitration(data,expected,f,False)
    checks['declared_binding']=(type(expected.get('service_channel_map_binding_version')) is int and
        expected['service_channel_map_binding_version']==1 and expected.get('service_channel_audit') is True and
        expected.get('service_channel_live_map_version')==1)
    checks['same_owner']=(f['parent']>0 and f['child']>0 and f['installation']>0 and f['role'] in (0,1) and
        all(x['version']==1 and all(x[k]==f[k] for k in IDENTITY) for x in [r,b,p,h,history]+pr) and
        ret['generation']==f['parent']==b['bound_parent']==f['phase_parent'] and ret['epoch']==f['child'])
    checks['media_retired_task_only']=(ret['_at']<f['_at'] and ret['irq']==f['irq']==0 and
        ret['state']==f['state']==6 and ret['native_retired']==f['retired']==1 and
        ret['fault']==f['fault']<0 and ret['native_fault']==f['error']<0 and
        all(ret[k]==0 for k in 'native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive'.split()) and f['owned']==0)
    checks['bounded_records']=(h['result']==h['overflow']==h['invalid']==h['saturated']==0 and
        0<=h['startup']<=8 and 0<=h['kept']==h['changes']<=8 and f['phase_result']==0)
    checks['retained_parent_history']=(history['result']==history['truncated']==0 and
        0<history['count']==history['latest']==len(pr)<=4 and
        [e['revision'] for e in pr]==list(range(1,history['latest']+1)) and
        all(e['result']==e['failed']==0 and e['approved']==e['settled']==1 for e in pr) and
        all(a['new']==z['old'] and _delta(z['effective'],a['effective'])>0 for a,z in zip(pr,pr[1:])))
    policy=_vendor_child_policy(data,expected,h,p,b)
    if policy is not None:
        checks['vendor_child_map']=policy and any(e['revision']==b['revision'] and
            e['effective']==b['effective'] and _event_sed(e['new'],False)==b['map'] for e in pr)
    checks['original_binding_preserved']=(b['valid']==1 and 0<b['revision']<=b['head'] and
        checks.get('vendor_child_map',b['map']==p['map']) and
        b['span']==p['reservation']+250 and b['ref']>0 and 0<=b['age']<=100000)
    result['fault_evidence_complete']=all(checks.values())
    safe=bool(result['fault_evidence_complete'] and f['stage']==11 and f['error']==-7 and f['valid']==1 and
        f['scheduled']==f['starts']==f['cancels']==f['counter_fault']==h['events']==h['startup']==0 and
        h['fault']==-7 and not data.count(b'[AUDIOCTRL] FIRST_EVENT_MAP ') and r['observed']==r['selection_only']==1 and
        (f['local']-1)&MASK==b['begin']==f['expected'] and f['fine']%125==b['begin_fine'] and
        0<=r['remote']<=MASK and 0<=r['remote_fine']<125 and r['ref']>0 and 0<=r['age']<=100000)
    result['safe_rejection_observed']=safe
    result['first_map_change_proven']=bool(safe and r['revision']>b['head'] and r['selected']!=b['map'] and
        any(e['revision']==r['revision'] and e['effective']==r['effective'] for e in pr))
    result['classification']=('first-event selection changed after accepted binding; native program was not entered' if result['first_map_change_proven'] else
        'quiet fault recorded; root cause still UNKNOWN')
    return result


def board(data,expected):
    hs,hvalid=_rows(data,'CHANNEL_MAP_SCOPE',HEADER)
    plans,pvalid=_rows(data,'PLAN_MAP',PLAN,(('map',20),('wire',112)))
    groups={};parse_ok=hvalid and pvalid
    for tag in TAGS:
        groups[tag],valid=_rows(data,tag,EVENT,(('selected',20),('live',20)));parse_ok &= valid
    ph,phvalid=_rows(data,'CHANNEL_PARENT_MAP_SCOPE',PARENT_HEADER)
    pr,prvalid=_rows(data,'PARENT_MAP_TRANSITION',PARENT_ROW,(('old',20),('new',20)))
    pinned,pinvalid=_rows(data,'FIRST_PARENT_MAP',PARENT_ROW,(('old',20),('new',20)))
    selected,svalid=_rows(data,'SELECTED_PARENT_MAP',SELECTED_PARENT_ROW,(('old',20),('new',20)))
    parse_ok &= phvalid and prvalid
    bound,bvalid=_rows(data,'FIRST_MAP_BIND',BIND,(('map',20),))
    parse_ok &= bvalid
    binding=expected.get('service_channel_map_binding_version',0)
    first=groups['FIRST_EVENT_MAP'];startup=first+groups['STARTUP_EVENT_MAP'];current=groups['CURRENT_MAP']
    before=groups['BEFORE_TRANSITION_MAP'];changes=groups['TRANSITION_MAP']
    failure=fault_board(data,expected)
    checks={'no_fault_retirement':not failure['present'],
            'declared_observer':type(expected.get('service_channel_live_map_version')) is int and expected['service_channel_live_map_version']==1 and expected.get('service_channel_audit') is True,
            'exact_record_shapes':bool(parse_ok and len(hs)==len(plans)==len(first)==len(current)==len(ph)==1 and
                not data.count(b'CHANNEL_MAP_UNAVAILABLE ')),
            'bounded_complete_records':False,'same_installation':False,'native_readback':False,
            'event_order':False,'plan_matches_original_ready':False,'retired_task_output':False,
            'changes_accounted':False,'reservation_identity':False,'parent_history_complete_at_retirement':False,'first_map_binding':False}
    result={'checks':checks,'scope':'software-selected and actual event SED readback; not RF/PCM, calibrated time or full timeline proof',
            'fault_evidence':failure,'header':hs[0] if len(hs)==1 else None,'plan':plans[0] if len(plans)==1 else None,
            'first':first[0] if len(first)==1 else None,'startup':startup,'current':current[0] if len(current)==1 else None,
            'before_changes':before,'changes':changes,'binding':bound[0] if len(bound)==1 else None,'parent_history_scope':ph[0] if len(ph)==1 else None,'parent_transitions':pr,'map_transition_overlap':None,'observation_complete':False}
    if not checks['exact_record_shapes']:
        _,legacy,_,_=native_channel_rows(data)
        if not plans and len(legacy)==1:result['plan']=dict(map=legacy[0][5].decode(),wire=legacy[0][4].decode(),role=int(legacy[0][1]),legacy_ready_snapshot=True)
        return result
    h,p,f,c=hs[0],plans[0],first[0],current[0];all_rows=startup+current+before+changes
    version=expected.get('pcm_gfsk2m_version',0)
    diag=(type(version) is not int or version!=0 or b'PCM_GFSK2M_' in data)
    policy=(_pcm_gfsk2m_policy if diag else _vendor_child_policy)(data,expected,h,p,result['binding'])
    projected=policy is True
    if 'acquisition_normalization_version' in expected or b'ACQUISITION_NORMALIZED ' in data:
        result['acquisition_normalization']=acquisition_normalization(data,expected,h,startup)
        checks['acquisition_normalization_record']=result['acquisition_normalization']['record_valid']
    checks['publication_clock_retries'],result['clock_retries']=clock_retry(data,expected,h)
    if 'service_channel_initial_map_version' in expected or b'INITIAL_MAP_PREPARE ' in data:
        checks['initial_map_preparation'],result['initial_map_prepare']=initial_map_prepare(data,expected,h,pinned+pr)
    if 'pcm_retired_report_version' in expected or b'RETIRED_DETAIL_SCOPE ' in data:
        checks['retired_report_after_public_release'],result['retired_reports']=retired_report(data,expected,h)
    checks['open_map_arbitration'],result['arbitration']=arbitration(data,expected,h,True)
    checks['bounded_complete_records']=(h['version']==1 and h['result']==h['fault']==h['overflow']==h['invalid']==h['saturated']==h['irq']==0 and
        h['capacity']==h['change_capacity']==h['startup']==8 and h['events']>=8 and len(startup)==8 and
        0<=h['changes']==h['kept']==len(changes)==len(before)<=8)
    checks['same_installation']=(h['parent']>0 and h['child']>0 and h['installation']>0 and h['role'] in (0,1) and
        all(r['version']==1 and all(r[k]==h[k] for k in IDENTITY) for r in [p]+ph+pr+all_rows))
    def valid_map(s):return 0<int.from_bytes(bytes.fromhex(s),'little')<1<<76
    checks['native_readback']=all(r['before']==r['after']==r['lm_after']==1 and r['native']==0 and
        r['selected']==r['live'] and valid_map(r['live']) for r in all_rows)
    checks['event_order']=(all(r['sample']==i and r['ordinal']==i+1 for i,r in enumerate(startup)) and
        c['ordinal']==h['events'] and all(a['_at']<b['_at'] for a,b in zip(startup,startup[1:])) and
        all(a['sample']==b['sample']==i and a['ordinal']+1==b['ordinal'] for i,(a,b) in enumerate(zip(before,changes))) and
        all(a['ordinal']<b['ordinal'] for a,b in zip(changes,changes[1:])))
    def annotate(r):
        d=_delta(r['remote'],p['anchor'])*125+r['remote_fine'];period=p['group']*125
        index=(d+period//2)//period if period else -1;r['group_index']=index;r['group_offset_us']=d-index*period
        return (0<=r['local']<=MASK and r['local_fine']>=0 and r['begin']==(r['local']-1)&MASK and
            r['begin_fine']==r['local_fine']%125 and 0<=r['remote']<=MASK and 0<=r['remote_fine']<125 and
            0<=r['counter']<65536 and 0<r['revision']<2**32 and 0<=r['effective']<=MASK and
            0<r['ref']<2**32 and 0<=r['age']<=100000 and r['span']==p['reservation']+250 and
            _delta(r['remote'],r['effective'])*125+r['remote_fine']>=0 and
            index>=0 and abs(r['group_offset_us'])<=1000)
    encoded=bytes.fromhex(p['wire'])
    checks['reservation_identity']=bool(p['anchor']==int.from_bytes(encoded[2:6],'little') and p['group']==int.from_bytes(encoded[6:8],'little') and 0<=p['anchor']<=MASK and 0<p['group']<=65535 and p['reservation']>0 and
        all(annotate(r) for r in all_rows) and f.get('group_index')==0 and
        all(r.get('group_index')==i for i,r in enumerate(startup)) and
        all(a['counter']!=b['counter'] and 0<(b['counter']-a['counter'])%65536<32768 for a,b in zip(startup,startup[1:])))
    _,ready,retired,_=native_channel_rows(data)
    checks['plan_matches_original_ready']=(len(ready)==1 and ready[0][4].decode()==p['wire'] and ready[0][5].decode()==p['map'] and
        int(ready[0][1])==h['role'] and int(ready[0][2])==h['handle'])
    checks['retired_task_output']=(len(retired)==1 and retired[0].end()<=h['_at']<p['_at'] and
        all(p['_at']<r['_at'] for r in all_rows))
    accounted=int(p['map']!=f['selected'])+sum(a['selected']!=b['selected'] for a,b in zip(before,changes))
    checks['changes_accounted']=(h['switches']==accounted and all(
        (a['revision'],a['effective'],a['selected'])!=(b['revision'],b['effective'],b['selected']) and
        0<=(b['counter']-a['counter'])%65536<32768 and
        _delta(a['remote'],b['effective'])*125+a['remote_fine']+a['span']<=0
        for a,b in zip(before,changes)) and
        (c['revision'],c['effective'],c['live'])==((changes[-1]['revision'],changes[-1]['effective'],changes[-1]['live']) if changes else (f['revision'],f['effective'],f['live'])))
    parent=ph[0];by_revision={e['revision']:e for e in pr}
    checks['parent_history_complete_at_retirement']=(parent['result']==parent['truncated']==0 and
        0<parent['count']==parent['latest']==len(pr)<=4 and [e['revision'] for e in pr]==list(range(1,parent['latest']+1)) and
        all(e['result']==e['failed']==0 and e['approved'] in (0,1) and e['settled'] in (0,1) for e in pr) and
        all(e['approved']==e['settled']==1 for e in pr[:-1]) and
        all(a['new']==b['old'] and _delta(b['effective'],a['effective'])>0 for a,b in zip(pr,pr[1:])) and
        all(r['revision'] in by_revision and by_revision[r['revision']]['effective']==r['effective'] and
            by_revision[r['revision']]['approved']==by_revision[r['revision']]['settled']==1 for r in all_rows))
    evidence_transitions=pr
    if projected or 'service_channel_first_parent_version' in expected or pinned or not pinvalid:
        result['legacy_parent_history_complete_at_retirement']=checks['parent_history_complete_at_retirement']
        result['first_parent_witnesses']=pinned
        checks['first_parent_witness'],evidence_transitions=first_parent_evidence(
            expected,pinned,pinvalid,h,parent,pr,f,all_rows,projected=projected)
        if projected or (type(expected.get('service_channel_first_parent_version')) is int and expected['service_channel_first_parent_version']==1):
            checks['parent_history_complete_at_retirement']=checks['first_parent_witness']
            result['parent_history_semantics']='declared first-event witness plus unchanged working tail; complete contiguous union required'
            result['parent_transitions']=evidence_transitions
    if 'service_channel_selected_parent_version' in expected or selected or not svalid:
        ok,selected_union=selected_parent_evidence(expected,selected,svalid and pinvalid,h,parent,pr,pinned,changes,all_rows,
                                                  projected=projected)
        result['selected_parent_witnesses']=selected
        checks['selected_parent_witness']=ok
        if type(expected.get('service_channel_selected_parent_version')) is int and expected['service_channel_selected_parent_version'] in (1,2):
            result['first_parent_without_selected_witness']=checks.get('first_parent_witness',False)
            checks['first_parent_witness']=checks['parent_history_complete_at_retirement']=ok
            evidence_transitions=selected_union;result['parent_transitions']=selected_union
            result['parent_history_semantics']='declared actual selected-map witnesses plus first pin and working tail; complete contiguous union and full event spans required'
    checks['first_map_binding']=(type(binding) is int and binding in (0,1) and (not bound if binding==0 else len(bound)==1))
    if binding==1 and len(bound)==1:
        lease=bound[0]
        checks['first_map_binding'] &= (lease['version']==lease['valid']==1 and
            all(lease[k]==h[k] for k in IDENTITY) and lease['bound_parent']==h['parent'] and 0<=lease['acb']<256 and
            0<lease['revision']<=lease['head']<=parent['latest'] and lease['revision']==f['revision'] and
            lease['effective']==f['effective'] and (projected or lease['map']==p['map']) and p['map']==f['selected']==f['live'] and
            lease['begin']==f['begin'] and lease['begin_fine']==f['begin_fine'] and lease['span']==f['span'] and
            0<=lease['remote']<=MASK and 0<=lease['remote_fine']<125 and lease['ref']>0 and 0<=lease['age']<=100000)
        lease['observed_projection_shift_us']=_delta(f['remote'],lease['remote'])*125+f['remote_fine']-lease['remote_fine']
    if policy is not None:
        # Keep the full parent in FIRST_MAP_BIND even when two different
        # parent maps have the same child. A projected match alone is lossy.
        key='pcm_gfsk2m_map' if diag else 'vendor_child_map'
        checks[key]=bool(projected and checks['first_map_binding'] and
            checks['first_parent_witness'] and len(pinned)==1 and
            _event_sed(pinned[0]['new'],False)==bound[0]['map'] and
            checks['same_installation'] and checks['native_readback'] and checks['plan_matches_original_ready'])
        if diag:
            checks[key] &= (len(startup)==8 and
                all((b['counter']-a['counter'])%65536==1 for a,b in zip(startup,startup[1:])))
        elif 'vendor_b2_map_version' in expected:
            checks['vendor_b2_map']=checks[key]
        checks['first_map_binding'] &= checks[key]
    result['map_transition_overlap']=any(_inside(r,e['effective']) for r in all_rows for e in evidence_transitions)
    result['observation_complete']=all(checks.values()) and not result['map_transition_overlap']
    return result


def pair(a,b):
    complete=a['observation_complete'] and b['observation_complete'];p,q=a['plan'],b['plan'];f,g=a['first'],b['first']
    initial=None if not p or not q else p['map']==q['map'] and p['wire']==q['wire']
    identity=None if not f or not g or not p or not q else (p['wire']==q['wire'] and
        {p['role'],q['role']}=={0,1} and f.get('group_index')==g.get('group_index')==0 and f['counter']==g['counter'])
    live=None if not f or not g else f['live']==g['live'] and f['effective']==g['effective']
    same_first8=complete and all(x['counter']==y['counter'] and x['group_index']==y['group_index'] and
        x['live']==y['live'] and x['effective']==y['effective'] for x,y in zip(a['startup'],b['startup']))
    def key(r):return r['counter'],r['group_index'],r['effective'],r['live']
    transitions=complete and [key(r) for r in a['changes']]==[key(r) for r in b['changes']]
    overlap=None if a['map_transition_overlap'] is None or b['map_transition_overlap'] is None else a['map_transition_overlap'] or b['map_transition_overlap']
    passed=bool(complete and identity and live and same_first8 and transitions and overlap is False)
    extra={}
    if any('pcm_gfsk2m_map' in m.get('checks',{}) for m in (a,b)):
        def source(m):
            by_revision={e['revision']:e['new'] for e in m['parent_transitions']}
            return m['binding']['map'], [(r['counter'],r['effective'],by_revision[r['revision']])
                for r in m['startup']+m['changes']]
        # Different parents may project onto exactly the same two-MHz centres.
        extra['pcm_gfsk2m_parent_match']=bool(passed and initial and
            all(m['checks'].get('pcm_gfsk2m_map') for m in (a,b)) and source(a)==source(b))
        passed &= extra['pcm_gfsk2m_parent_match']
    return dict(**extra,initial_plan_map_match=initial,first_event_identity_match=identity,
        first_event_live_map_match=live,live_map_transition_handled=transitions if complete else None,
        map_transition_overlap=overlap,live_map_evidence_complete=bool(complete),first_eight_live_maps_match=bool(same_first8),
        observation_pass=passed,classification=('plan snapshot mismatch but transition converged before first observed IOB event' if passed and initial is False else
            'observed first/event map identities agree' if passed else 'FAIL/UNKNOWN: missing or contradictory live evidence'),full_acceptance=False)


def campaign(path):
    path=Path(path);m=json.loads((path/'campaign.json').read_text());boards={};inputs={}
    for serial,e in m['expected_boards'].items():
        raw=(path/(serial+'.uart.bin')).read_bytes();data=raw[m.get('reset_offsets',{}).get(serial,0):]
        if e.get('pcm_session_audit'):data,_=pcm_boot_epoch(data)
        else:
            start=data.find(b'[AUDIOCTRL] BOOT ');data=data[start:] if start>=0 else b''
        boards[serial]=board(data,e);inputs[serial]=dict(raw_sha256=hashlib.sha256(raw).hexdigest(),selected_sha256=hashlib.sha256(data).hexdigest(),build=e['build'])
    rows=list(boards.values());result=pair(*rows) if len(rows)==2 else dict(observation_pass=False,full_acceptance=False)
    original=json.loads((path/'control-result.json').read_text())
    return dict(scope='independent live map observation; original READY plan verdict retained, no PCM or M0-M5 acceptance',
        source=str(path.resolve()),original_control_pass=original['pass'],original_configured_channel_pair_matches=original.get('configured_channel_pair_matches'),
        inputs=inputs,boards=boards,pair=result,full_acceptance=False)


def observer_review(path,receipt,state,current):
    """Verify a narrow, explicit read-only correction; never replace a raw verdict."""
    import copy
    q=json.loads(Path(path).read_text())
    if (type(q.get('version')) is not int or q['version']!=1 or q.get('correction')!='initial-map-refresh-parent-revision-v1' or
            not isinstance(q.get('reason'),str) or not q['reason'].strip() or
            not re.fullmatch('[0-9a-f]{40}',q.get('tool_commit',''))):
        raise ValueError('unsupported observer correction or missing provenance')
    resolved={}
    for name in ('receipt','original_observer','corrected_observer'):
        record=q[name];p=Path(record['path']).resolve()
        if hashlib.sha256(p.read_bytes()).hexdigest()!=record['sha256']:
            raise ValueError('observer review SHA mismatch: '+name)
        resolved[name]=p
    if (resolved['receipt']!=receipt or type(state['independent']['exit']) is not int or
            state['independent']['exit']!=1 or resolved['original_observer']==resolved['corrected_observer'] or
            resolved['original_observer']!=Path(state['independent']['result']).resolve()):
        raise ValueError('observer review does not identify the original failed run')
    old=json.loads(resolved['original_observer'].read_text());new=json.loads(resolved['corrected_observer'].read_text())
    if old['pair']['observation_pass'] is not False or new!=current or new['pair']['observation_pass'] is not True:
        raise ValueError('observer review is not a preserved failure and reproducible correction')
    adjusted=copy.deepcopy(old);changed=0
    for sn,board in adjusted['boards'].items():
        before=board['checks'].get('initial_map_preparation');after=current['boards'][sn]['checks'].get('initial_map_preparation')
        if before is False and after is True:
            board['checks']['initial_map_preparation']=True
            board['observation_complete']=all(board['checks'].values());changed+=1
        elif before!=after:raise ValueError('observer correction exceeds initial preparation check')
    adjusted['pair']=pair(*adjusted['boards'].values())
    if changed!=1 or adjusted!=current:
        raise ValueError('observer correction changed unrelated evidence')
    return dict(path=str(Path(path).resolve()),sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        original_exit=1,original_pass=False,corrected_pass=True,tool_commit=q['tool_commit'],reason=q['reason'])


def matrix(receipts,per_role=10,observer_reviews=()):
    """Recheck raw runs and receipts; no writes, resets or result promotion."""
    import math
    from analyze_control import analyze,native_sed_map
    from pcm_profile import campaign_profile
    serials={'23121301','23121305'}
    rows=[];review_paths={};review_errors=[];used_reviews=set()
    for path in observer_reviews:
        try:
            q=json.loads(Path(path).read_text());key=str(Path(q['receipt']['path']).resolve())
            if key in review_paths:raise ValueError('duplicate observer review for one receipt')
            review_paths[key]=path
        except (OSError,ValueError,KeyError,TypeError) as e:review_errors.append(str(e))
    for receipt in receipts:
        rp=Path(receipt).resolve();row=dict(receipt=str(rp),checks={},pass_result=False)
        try:
            s=json.loads(rp.read_text());p=rp.parent/s['name'];m=json.loads((p/'campaign.json').read_text());campaign_profile(m['expected_boards'])
            x=campaign(p);replay=analyze(p,write_result=False);checks=row['checks']
            start,end=s['started_monotonic'],s['finished_monotonic']
            independent_ok=type(s['independent']['exit']) is int and s['independent']['exit']==0
            if str(rp) in review_paths:
                row['observer_review']=observer_review(review_paths[str(rp)],rp,s,x)
                independent_ok=True;used_reviews.add(str(rp))
            checks['terminal_receipt']=(all(type(v) in (int,float) and math.isfinite(v) for v in (start,end)) and
                0<start<end and type(s['capture']['exit']) is int and s['capture']['exit']==0 and independent_ok)
            checks['control_replay']=(x['original_control_pass'] is True and s['original_control_pass'] is True and replay['pass'] is True)
            checks['first_live_maps']=x['pair']['observation_pass'] is True
            boards=x['boards'];g=[sn for sn,v in boards.items() if v['header'] and v['header']['role']==0]
            t=[sn for sn,v in boards.items() if v['header'] and v['header']['role']==1]
            checks['physical_roles']=(set(boards)==serials and len(g)==len(t)==1 and g[0]==s['g'] and t[0]==s['t'])
            checks['empty_bound_iso']=(set(m['expected_boards'])==serials and all(e.get('pcm_session_audit') is False and
                e.get('service_channel_audit') is True and e.get('service_channel_live_map_version')==1 and
                e.get('service_channel_map_binding_version')==1 for e in m['expected_boards'].values()))
            images={};flash_ok=set(s['flash'])==serials;input_hashes={}
            for sn,e in m['expected_boards'].items():
                build=Path(e['build']);build=build if build.is_absolute() else Path.cwd()/build
                manifest=json.loads((build/'manifest.json').read_text());f=s['flash'][sn];meta=Path(f['metadata']);fm=json.loads(meta.read_text())
                digest=hashlib.sha256((build/'ws63-audio-sign.bin').read_bytes()).hexdigest()
                flash_ok &= (all(type(v) is int and v==0 for v in (f['exit'],fm['flash_exit'],fm['reset_exit'])) and fm.get('timed_out',False) is False and
                    fm['serial']==sn and fm['entry']=='ws63-audio' and digest==f['image']==fm['image_sha256']==manifest['files']['ws63-audio-sign.bin']['sha256'])
                flash_ok &= (type(e['node']) is int and type(manifest['control_node']) is int and e['node']==manifest['control_node'] and
                    all(type(e.get(k,0)) is type(manifest.get(k,0)) and e.get(k,0)==manifest.get(k,0) for k in ('pcm_session_audit','service_channel_audit','service_channel_live_map_version','service_channel_map_binding_version','service_channel_clock_retry_version','service_channel_open_map_arbiter_version','service_channel_open_map_entry_version','service_channel_open_admission_version','service_channel_first_parent_version','service_channel_selected_parent_version','service_channel_initial_map_version','pcm_retired_report_version','acquisition_normalization_version','native_rx_drain_version')))
                role=boards[sn]['header']['role'] if boards[sn]['header'] else None
                if role in (0,1):images[str(role)]=digest
                input_hashes[sn]=dict(uart=x['inputs'][sn]['raw_sha256'],selected=x['inputs'][sn]['selected_sha256'],
                    flash_metadata=hashlib.sha256(meta.read_bytes()).hexdigest(),manifest=hashlib.sha256((build/'manifest.json').read_bytes()).hexdigest())
            checks['exact_flashed_images']=bool(flash_ok)
            mapped=True;events={};clocks={}
            for sn,v in boards.items():
                entries={e['revision']:e for e in v['parent_transitions']}
                for e in entries.values():
                    for key in ('old','new'):
                        raw=bytes.fromhex(e[key]);mapped &= (not(raw[0]&1 or raw[2]&0x40 or raw[9]&0xc0) and int.from_bytes(raw,'little').bit_count()>=2)
                records=v['startup']+([v['current']] if v['current'] else [])+v['before_changes']+v['changes']
                mapped &= bool(records) and all(r['revision'] in entries and
                    native_sed_map(bytes.fromhex(entries[r['revision']]['new'])).hex()==r['live'] for r in records)
                events[sn]=v['header']['events'] if v['header'] else 0
                clocks[sn]=sum(q['count'] for q in v.get('clock_retries',[]))
            checks['protocol_map_to_live_sed']=bool(mapped)
            source=s['source_commit'] if 'source_commit' in s else s['candidate_source_commit']
            if not isinstance(source,str) or not source or ('source_commit' in s and 'candidate_source_commit' in s and s['source_commit']!=s['candidate_source_commit']):
                raise ValueError('missing or contradictory source identity')
            row.update(campaign=str(p),g=g[0] if len(g)==1 else None,t=t[0] if len(t)==1 else None,
                started=start,finished=end,source_commit=source,images_by_role=images,events=events,clock_retries=clocks,
                inputs=input_hashes,pair=x['pair'],receipt_sha256=hashlib.sha256(rp.read_bytes()).hexdigest(),
                campaign_sha256=hashlib.sha256((p/'campaign.json').read_bytes()).hexdigest(),
                original_control_sha256=hashlib.sha256((p/'control-result.json').read_bytes()).hexdigest(),
                fingerprint=hashlib.sha256(json.dumps({sn:v['selected'] for sn,v in input_hashes.items()},sort_keys=True).encode()).hexdigest())
            row['pass_result']=all(checks.values())
        except (OSError,ValueError,KeyError,TypeError,IndexError) as e:row['error']=str(e)
        rows.append(row)
    gs=[r.get('g') for r in rows];fingerprints=[r.get('fingerprint') for r in rows]
    checks=dict(observer_reviews_valid=not review_errors and used_reviews==set(review_paths),
        exact_requested_count=type(per_role) is int and per_role>0 and len(rows)==2*per_role,
        all_runs_rechecked=bool(rows) and all(r['pass_result'] for r in rows),
        unique_receipts=len({r['receipt'] for r in rows})==len(rows),
        independent_captures=bool(rows) and all(fingerprints) and len(set(fingerprints))==len(rows),
        each_role_count=all(gs.count(sn)==per_role for sn in serials) and set(gs)==serials,
        alternating_roles=bool(gs) and all(a!=b for a,b in zip(gs,gs[1:])),
        sequential_receipts=bool(rows) and all(a.get('finished',float('inf'))<b.get('started',-1) for a,b in zip(rows,rows[1:])),
        same_firmware_by_role=bool(rows) and all(all(str(role) in r.get('images_by_role',{}) for r in rows) and
            len({r['images_by_role'][str(role)] for r in rows})==1 for role in (0,1)))
    return dict(scope='alternating emptyISO first/live-map and normal control/resource observations only; no PCM, calibrated RF, safety or full M0-M5 acceptance',
        expected_per_role=per_role,checks=checks,rows=rows,observer_review_errors=review_errors,map_matrix_pass=all(checks.values()),
        clock_retry_records=sum(sum(r.get('clock_retries',{}).values()) for r in rows),full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path,nargs='+');p.add_argument('--matrix',action='store_true',help='arguments are completed campaign receipt JSONs, in execution order');p.add_argument('--per-role',type=int,default=10)
    p.add_argument('--observer-review',type=Path,action='append',default=[],help='explicit SHA-pinned initial-map observer correction; retains the failed original')
    a=p.parse_args()
    if not a.matrix and (len(a.campaign)!=1 or a.observer_review):p.error('one campaign and no observer reviews required without --matrix')
    if a.matrix:
        x=matrix(a.campaign,a.per_role,a.observer_review);print(json.dumps(x,indent=2));return 0 if x['map_matrix_pass'] else 1
    try:x=campaign(a.campaign[0])
    except (OSError,ValueError,KeyError,TypeError) as e:x=dict(error=str(e),pair=dict(observation_pass=False),full_acceptance=False)
    print(json.dumps(x,indent=2));return 0 if x['pair']['observation_pass'] else 1
if __name__=='__main__':raise SystemExit(main())
