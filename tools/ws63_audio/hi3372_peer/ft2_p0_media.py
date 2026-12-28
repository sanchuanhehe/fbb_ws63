"""Offline FT2/P0 retained pair. Caller authenticates both images, boot and all terminal objects first."""
from collections import Counter
from functools import cache
from hashlib import sha256
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace

import ft2_p0_group as group
import ft2_read
import turn_media as tm
from turn_media import q, slots, turn, v, need, fields
import channel_map_evidence as cm
from business_review_evidence import decode_wire
import syncword_reference as sync

cp=group.cp
INVALID=slots.INVALID+(AssertionError,OSError,StopIteration)
BOARD='6a3ff09ef769cbab103cbcc46a9d64ec5ba110d4e5658b08cb66f7f9b41f8b0f'
SLOTS='de349fd805573dd39ff15b5c39cbf7c83711851de61d0e4e77472c360239ec6d'
PROFILE=dict(service_channel_map_binding_version=1,vendor_child_map_version=1,
    service_channel_first_parent_version=1,vendor_b2_map_version=1,service_channel_live_map_version=1,
    service_channel_audit=True,pcm_session_audit=True,acquisition_normalization_version=2,
    service_channel_clock_retry_version=1,service_channel_initial_map_version=1,
    pcm_retired_report_version=2,service_channel_open_map_arbiter_version=2,service_channel_open_map_entry_version=2)


def _reader(module,pin,name,**private):
    # Same records and original predicates. Replace only the profile-specific
    # policy in a private namespace, never mutate records or library globals.
    fn=getattr(module,name)
    src=Path(module.__file__)
    need(fn.__globals__ is vars(module) and fn.__code__.co_filename==str(src) and
         src==src.resolve() and sha256(src.read_bytes()).hexdigest()==pin and
         not fn.__kwdefaults__ and not fn.__closure__,'changed offline reader '+name)
    return FunctionType(fn.__code__,vars(module)|private,name,fn.__defaults__)


def _rows(raw,tag,n=1):
    """Original 309 retained text, including hex fields that are not decimal q._rows values."""
    prefix=b'[AUDIOCTRL] '+tag.encode()+b' '
    rows=cp.ws63_events(raw,tag)
    lines=re.findall(rb'^'+re.escape(prefix)+rb'([^\r\n]+)\r?\n',raw,re.M)
    need(len(lines)==len(rows)==raw.count(prefix)==n and all(
        line==' '.join(f'{k}={v}' for k,v in row.items()).encode() and row.get('irq')=='0'
        for line,row in zip(lines,rows)),tag+' missing, duplicate, truncated or mixed')
    return rows


def _budget(b0,b2,wire,instant,pid,crc):
    z=ft2_read.budget(b0,pilot=0)
    fields(z,phy_fields_match=True,slots=[11,11],residual_us=[223,223],
           capacity_time_us=[1152,1152],group_us=2750,member_us=2750,member_interval_us=2750)
    need(b0[8]==0x24 and b0[9:12]==b0[12:15]==pid.to_bytes(3,'little') and pid and
         b0[15:23]==bytes.fromhex('1027007102110101') and b0[23:27]==b0[27:31] and
         b0[31:35]==bytes.fromhex('00000100') and b0[48:]==bytes.fromhex('11054001281c85a3b0000b00') and
         len(b2)==36 and b2[:6]==bytes.fromhex('b20021080000') and b2[6:10]==instant.to_bytes(4,'little') and
         not b2[10] and not any(b2[21:]) and instant<=cm.MASK and crc<1<<24,'FT2 B0/B2 shape, owner or instant')
    w=decode_wire(wire)
    fields(w,set_id=8,group_id=0,instant=instant,group_interval=80,event_interval=22,
           intra_us=125,inter_us=125,events=1,anchor_delay_us=0,reference_delay_us=0,
           receiver_order=1,slot=4,first_feedback=26,second_feedback=7)
    side=dict(id=pid,adaptation=0,frame=1,bw=1,pilot=0,sdu=320,period_us=10000,
              pdu=327,max_time=11,new_packets=1,crc=crc,flush=1,crc_type=0)
    for k in ('first_','second_'):
        fields(w,**{k+key:value for key,value in side.items()})
    return z


def _map(raw,b2,wire,instant,radio):
    """FT2 only. Require the full original child-map, parent-history and contiguous B2 fence proof."""
    peer=b2[11:21].hex()
    parent,child=(cm._event_sed(peer,project) for project in (False,True))
    need(parent and child,'invalid B2 map')
    def policy(data,expected,h,p,lease):
        fields(h,version=1,parent=1,child=1,role=1,handle=1,installation=1,switches=0)
        fields(p,version=1,parent=1,child=1,role=1,handle=1,installation=1,map=child,
               wire=wire,group=80,anchor=instant,reservation=3250)
        fields(lease,version=1,parent=1,child=1,role=1,handle=1,installation=1,
               map=parent,acb=0,span=3500)
        q._one(data,'CTRL VENDOR_CHILD_MAP',version=1,parent=1,child=1,role=1,handle=1,
               installation=1,policy=2)
        fields(radio,version='1',generation='1',acb='0',reservation='26',phase_us='5000',
               peer=peer,parent_sed=parent,revision=str(lease['revision']),effective=str(lease['effective']))
        need(expected==PROFILE and data==raw and int(radio['ref'])>0 and
             0<=int(radio['local_begin'])<=cm.MASK and
             cm._b2_event_fence(data,h,p,lease,bytes.fromhex(wire)),'B2 event fence or owner')
        return True
    read=_reader(cm,BOARD,'board',_vendor_child_policy=policy)
    m=read(raw,PROFILE)
    fields(m['checks'],vendor_child_map=True,vendor_b2_map=True,first_map_binding=True,
           first_parent_witness=True,same_installation=True,native_readback=True)
    need(m['observation_complete'] and m['map_transition_overlap'] is False,
         'FT2 map incomplete '+str([k for k,v in m['checks'].items() if not v]))
    return dict(parent_sed=parent,child_sed=child,checks=m['checks'],events=m['header']['events'],
                plan=m['plan'],lease=m['binding'],switches=0)


def _phy(raw,pid,count):
    row=q._one(raw,'PHY_OBSERVE',generation=1,result=0,handle=1,mismatches=0,profile=3,
               format_tx=2,format_rx=2,bw_tx=1,bw_rx=1)
    word=sync.encode(pid,1)
    need(sync.valid(word,1) and row['checks']>=count>0 and
         all(0<=row['sed'+str(k)]<65536 and row['sed'+str(k)]&mask==value
             for k,mask,value in ((92,0x6707,0x4101),(126,0x3f,0x2a),(154,0xe000,0x4000),(168,0x0c00,0x0800))) and
         [row['sync'+str(i)] for i in range(4)]==[word>>(16*i)&65535 for i in range(4)],
         'not the T FT2/P0 SED and full sync')
    return row


def _publication(raw,phy,maps,radio_map,plan):
    # Reuse the original full row shapes only. Their FT1 timing test does
    # not apply to these native FT2 fields.
    from gfsk2m_evidence import readback_rows
    observed,budget=readback_rows(raw)
    need(observed==phy and budget and phy['checks']<2**32-1,'missing complete native rows')
    fields(budget,result=0,generation=1,handle=1,checks=phy['checks'],role=1,valid=1,env_group=80,
           env_event=22,env_first=11,env104=26,env108=26,env_events=1,sed100=22,sed98=0x1101,irq=0)
    need(0<=budget['sed156']<65536 and budget['sed156']&511==11 and 0<=budget['sed62']<65536
         and budget['sed62']&8191==1 and 0<=budget['sed91']<256,'FT2 budget readback')
    pre=q._one(raw,'OPEN_PREFLIGHT',generation=1,epoch=1,result=0)
    guard=q._one(raw,'PUBLICATION_GUARD',generation=1,epoch=1,result=0,checks=2,stage=6,published=1,
                 expected_ref=pre['reference'])
    q._ordered(pre,phy,guard)
    lease=maps['lease']
    need(pre['checks']>0 and int(radio_map['ref'])<=pre['reference']<=guard['current_ref']<2**32 and
         0<pre['entered_us']<=pre['sampled_us'] and 0<=guard['clock']<=cm.MASK and
         9<=guard['lead']<=8000 and guard['lead']==(guard['anchor']-guard['clock'])&cm.MASK and
         guard['anchor']==(lease['begin']+1)&cm.MASK and
         guard['projected_coarse']==guard['expected_coarse']==(guard['anchor']+4)&cm.MASK and
         guard['projected_fine']==guard['expected_fine']==lease['begin_fine']<125,
         'FT2 first map and publication reference')
    start,attempt,refresh=(cp.ws63_events(raw,'QUERY_VENDOR_'+name)
                           for name in ('FIRST_START','FIRST_GUARD','REPROJECT'))
    if start or attempt or refresh:
        need(len(start)==len(attempt)==1 and start[0]['instant']==plan['instant'] and
             start[0]['attempt']==attempt[0]['attempt'] and int(start[0]['attempt'])>0 and
             all((r['version'],r['generation'],r['epoch'],r['irq'])==('1','1','1','0')
                 for r in (start[0],attempt[0])) and
             (not refresh or cp._refresh_matches(refresh,start,attempt,{k:str(v) for k,v in pre.items()})),
             'unbound publication retry')
    else:
        fields(plan,first_checks='3')
        need(guard['anchor']==int(radio_map['local_begin']),'different initial local anchor')
    return dict(preflight=pre,guard=guard,budget=budget,attempts=start,first_guard=attempt,reproject=refresh)


def _air(fetch,raw,life):
    """Require actual G and T per-boot identities before comparing raw B0/B2 and T registration."""
    fields(life['controller'],configured=True)
    checks=life['checks']
    fields(checks,dli=True,host=True,order=True)
    link=v.services.forward(v.services.decode_services(fetch('services')),v.services.decode(fetch('connection')),
                            expected_address=v.services.FANGGE_ADDRESS_ISOLATED_309)
    station=v.services.reverse(raw)
    fields(station,generation=1,link_connected=1,handoff_address='eeef339b8d5c')
    labels=v.source.control_identity(fetch('control'),fetch('ap-read'),v.g.source_record(fetch('source-identity')))
    fields(labels,confirmed=True)
    ch=cp.native_open_record(fetch('native-open'))
    m=cp.native_member_record(fetch('native-member'))
    opened=cp.inspect_open(raw,link,ch,m,(8,0,162),query_media=True)
    fields(opened,ssap_open=True,hi3372_member_up=True,ws63_ready=True)
    q._one(raw,'CTRL QUERY_NATIVE_AUTH_READY',generation=1,conn=0,acb=0,auth_seen=1,
           pair_seen=1,protection=3840,sealed=1)
    ingress=cp.inspect_vendor_open_ingress(raw,station,opened,expected_version='2')
    fields(ingress,complete=True)
    ctx=cp.inspect_vendor_context(raw,ingress)
    fields(ctx,confirmed=True)
    fields(cp.inspect_b2_queue(raw,ingress,ctx),confirmed=True)
    first,last=_rows(raw,'QUERY_VENDOR_OPEN_RX',2)
    need([first,last]==ingress['records'] and 0<int(first['reference'])<=int(last['reference'])<1<<32,
         'protected B0/B2 order')
    fields(first,index='0',peer_type='0',opcode='00b0',length='60')
    fields(last,index='1',peer_type='0',opcode='00b2',length='36')
    b0,b2=bytes.fromhex(first['pdu']),bytes.fromhex(last['pdu'])
    instant=int.from_bytes(b2[6:10],'little')
    child=q._one(raw,'CTRL QUERY_VENDOR_CHILD',version=1,generation=1,epoch=1,handle=1,
                 phy_result=0,installed=1,scheduled=1)
    ready=q._one(raw,'CTRL SERVICE_CHANNEL_READY',generation=1,epoch=1,role=1,handle=1,
                 associated=3,tx=1,rx=1,observed_generation=1)
    pid,crc=child['pid'],child['sed_crc']
    need(re.fullmatch('[0-9a-f]{6}',pid) and re.fullmatch('[0-9a-f]{6}',crc) and
         child['expected_crc']==crc,'T shared identity')
    z=_budget(b0,b2,ready['wire'],instant,int(pid,16),int(crc,16))
    plan,=_rows(raw,'QUERY_VENDOR_PLAN')
    fields(plan,version='1',generation='1',acb='0',epoch='1',pid=pid,instant=str(instant),
           parent_crc=crc,last_check='0')
    need(3<=int(plan['first_checks'])<2**32-1,'first-map ownership')
    radio=q._one(raw,'CTRL QUERY_VENDOR_RADIO',version=3,generation=1,acb=0,pid=pid,period_g=10000,
           period_t=10000,pdu_g=327,pdu_t=327,slot_g=11,slot_t=11,frame=1,bw=1,pilot=0,stage=6,result=0)
    seed,=_rows(raw,'QUERY_VENDOR_RADIO_CRC')
    fields(seed,version='1',generation='1',acb='0',type='0',raw_g=b0[23:27][::-1].hex(),
           raw_t=b0[27:31][::-1].hex(),initial=b0[23:26][::-1].hex())
    radio_map,=_rows(raw,'QUERY_VENDOR_RADIO_MAP')
    maps=_map(raw,b2,ready['wire'],instant,radio_map)
    fields(ready,map=maps['child_sed'])
    phy=_phy(raw,int(pid,16),maps['events'])
    publication=_publication(raw,phy,maps,radio_map,plan)
    actual,=_rows(raw,'QUERY_VENDOR_CRC')
    fields(actual,version='1',generation='1',epoch='1',handle='1',result='0',valid='3',
           before_event='0',after_event='0',before=crc,after=crc,latest=crc,diff='0',saturated='0')
    need(int(actual['checks'])>=maps['events'] and int(phy['checks'])>=maps['events'],'T CRC/PHY scope')
    for i,row in enumerate(_rows(raw,'PARENT',2)):
        fields(row,sample=str(i+1),acb='0',generation='1',role='1',peer=last['peer'],protection='3840',
               interval='80',map_pending='0',revalidated='1',prior_result='0')
    b=dict(g_generation=1,g_connection=1,g_handle=162,g_local_group=0,external_set=8,
           member_slot=0,label=0,t_acb=0,pid=pid,instant=instant,peer=last['peer'],b2=last['pdu'])
    return dict(binding=b,b0=first['pdu'],b2=last['pdu'],budget=z,radio=radio,phy=phy,maps=maps,publication=publication,
                protected=True,labels=True,t_install=True,b2_queue=True,g_group_removed=life['controller']['retired'],
                ssap_release=opened['ssap_release'],g_open_and_release=opened['confirmed'])


def _tx(raw,t):
    """Aggregate guarded constructor and four second-source installed descriptor snapshots."""
    tx=t['ledger']['tx']
    track=t['retire_track']
    fields(track,complete=True)
    count=tx['programmed']
    phy=q._one(raw,'TX_PHY',version=1,generation=1,applied=count,faults=0,scope='owned-construction-not-RF')
    scope=q._one(raw,'TX_RAW_SCOPE',generation=1,returned=count,overflow=0)
    startup=q._one(raw,'TX_STARTUP_SCOPE',parent=1,generation=2,count=4)
    q._ordered(phy,scope,tx,startup)
    need(0<count==tx['returned']<=phy['checked']<1<<32 and phy['before']<256 and
         phy['before']&63==2 and phy['after']==(phy['before']&0xf0)|10,'TX_PHY constructor or owner')
    # TX_ORIGIN and TX_ACCEPT expose parent generation and source_generation
    # separately. TX_STARTUP.generation is the latter after the second START.
    spec=v.media.TX_PD_FIELDS
    marks=[b'[AUDIOPCM] '+name.encode()+b' ' for name in spec]
    lines=[s for s in raw.splitlines(keepends=True) if s.startswith(tuple(marks))]
    tags=list(spec)
    need(len(lines)==25 and all(raw.count(m)==(1 if i==0 else 4) for i,m in enumerate(marks))
         and lines[0].startswith(marks[0]),'TXPD startup framing')
    parsed=[]
    for name,line in zip(tags[1:]*4,lines[1:],strict=True):
        keys=spec[name].split()
        prefix=b'[AUDIOPCM] '+name.encode()+b' '
        match=re.fullmatch(re.escape(prefix)+b' '.join(k.encode()+rb'=(-?(?:0|[1-9][0-9]{0,19}))'
                                                       for k in keys)+rb'\r?\n',line)
        need(match,'malformed or reordered '+name)
        row=dict(zip(keys,map(int,match.groups())))
        for k,x in row.items():
            width=64 if k.endswith('_us') or k in ('packet','wire') else (
                32 if k in ('parent','source','generation','source_generation','ticket','pc') else 16)
            need((-2**31<=x<2**31 if k=='result' else 0<=x<1<<width),'range '+name+'.'+k)
        parsed.append(row)
    witnesses=[]
    bindings={}
    released={}
    base=None
    source=[r for r in track['rows'] if r['generation']==2]
    need(len(source)>=4 and len(source)==track['source_counts'][1],'insufficient second-source tickets')
    for i,r in enumerate(source[:4]):
        rows=parsed[6*i:6*i+6]
        for row in rows:fields(row,slot=i,ticket=r['ticket'],irq=0)
        p,h,w,s,o,a=rows
        fields(p,parent=1,source=2,armed=1,handle=1,pd=r['pd'])
        fields(h,observed=1,result=0,event=r['event'],cb=r['event'],head=r['head'],end=r['head'],sed100=22)
        fields(w,w4=p['prog4'],r8=r['r8'],r10=r['r10'],retire_event=r['retire_event'],ctx=0)
        fields(s,parent=1,generation=2,bytes=320,raw=1,event=r['event'],packet=r['event']+1,wire=r['event'],result=-14)
        for row in (o,a):fields(row,generation=1,source_generation=2,valid=1)
        fields(a,bytes=320,deadline_us=o['deadline_us'])
        need(0<o['generated_us']<=a['copy_begin_us']<=a['before_us']==s['submitted_us']==o['submitted_us']
             <=a['after_us']<=s['programmed_us']==o['programmed_us']<=s['returned_us']<=s['collected_us'] and
             (not i or s['programmed_us']>witnesses[-1]['native']['programmed_us']) and
             released.get(p['index'],0)<=a['copy_begin_us'],'TXPD ownership or timing')
        released[p['index']]=s['collected_us']
        address=p['pd']-28*p['index']
        if base is None:base=address
        buf=(p['p0'],p['f'])
        need(base==address>=0 and p['pd']+28<=65536 and bindings.setdefault(p['index'],buf)==buf and
             len(bindings)<=2 and len(set(bindings.values()))==len(bindings) and
             p['p0']+2==p['f']==p['prog4']==w['w4'] and p['f']%4==0 and p['f']+324<=65536
             and p['prog24']&2047==w['w24']&2047==324 and h['sed156']&511==11 and
             w['pc'] and w['w18']&63==10,'TXPD 324-byte owner, geometry or MCS')
        witnesses.append(dict(descriptor=p,installed=h,words=w,native=s,origin=o,accepted=a,
                              observed_head_self=p['pd']==h['head']))
    return dict(phy=phy,startup=startup,witnesses=witnesses,returned=count,
                scope='Constructor counts and last byte plus four second-source post-START snapshots only. '
                      'The head can still point at a previous descriptor. No RF inference.')


def _windows(fetch,raw,assoc):
    s=slots.decode(fetch(slots.RECORD))
    # Repeat the original RS01 two-window source and actual second-PSN checks.
    # Only the radio binding changes. No fallback PSN and no synthetic timing.
    def bound(get,data):
        need(get is fetch and data is raw,'different capture')
        return assoc
    bind=_reader(slots,SLOTS,'_bind',review=SimpleNamespace(radio=bound))
    p=bind(fetch,raw,s)
    j=v.pair.joint(fetch,raw,second_psn=p['second_psn'])
    j['association']=assoc
    need(slots.result.prior._normal_identity(j) and j['t_data_validated'] and j['t']['complete'],
         'crossed two-START owner or incomplete T cycles')
    g,t=j['g'],j['t']
    out=[]
    for i,base in enumerate((0,p['second_psn'])):
        w=j['windows'][i]
        fields(w['control'],paired=True,g_start=True,g_stop=True,g_stopped_edge=True,t_generation=i+1)
        proof=slots.result._window(j,i,base)
        fields(proof,transport_match=True,installation_psns=True,receiver_subset=True)
        fwd,back=w['g_to_t'],w['t_to_g']
        fields(back['comparison'],compatible_counts_and_range=True)
        out.append(dict(number=i+1,psn_base=base,control=w['control'],psn_evidence=proof,
                   g_to_t=turn.ledger.direction(fwd['source'],t['windows'][i]['rx'],fangge_tx=True),
                   t_to_g=turn.ledger.direction(back['source'],back['receiver'],fangge_tx=False),
                   g_rx=back['receiver'],t_rx=fwd['receiver']))
    return j,dict(projection=p,windows=out,control=j['binding'],g_resources=g['resources'],
                  g_checks=g['checks'],g_credit=g['transport']['media_completions'],
                  t_credit=t['ledger']['tx'],t_ledger=t['ledger'],t_windows=t['windows'])


def _turn(raw,t,decoded,rx):
    events=decoded['events']
    axes=turn._native(raw,events,rx,t)
    rows=t['retire_track']['rows']
    pd10=turn._pd10(raw,rows)
    tickets=turn._tickets(events,rows)
    return dict(count=len(events),axes=axes,classes=dict(Counter(r['category'] for r in events)),
                pd10=pd10,tickets=tickets)


def _paired_events(raw,j,rx,decoded,observed):
    t=j['t']
    rows=t['retire_track']['rows']
    prefix,span,_=turn.retire._coverage(raw,rx)
    out=[]
    for i,(gw,tw) in enumerate(zip(j['g']['windows'],t['windows'],strict=True)):
        active=[r for r in rows if r['generation']==i+1]
        receiver=j['windows'][i]['t_to_g']['receiver']
        w=turn.retire._window(i,gw,tw,receiver,active,prefix,span,j['association']['binding'])
        data=w['tickets']
        need(len(data)==300,'partial T source or retirement')
        interval=observed['axes'][i]
        events=decoded['events'][interval['first']:interval['end_exclusive']]
        out.append(dict(number=i+1,rx_classes=dict(Counter(e['category'] for e in events)),
                        t_retirement=turn.ledger.classify(data),tickets=data))
    for ticket,row in zip(observed['tickets'],[r for w in out for r in w['tickets']],strict=True):
        fields(row,ticket=ticket['ticket'],event=ticket['event'],retire_event=ticket['retire_event'])
    return out


def review(fetch,raw):
    """Same frozen 52-object G getter and exact UART bytes. Does not authorize any action."""
    need(type(raw) is bytes,'unmodified T UART bytes required')

    @cache
    def get(name):
        return bytes(slots.ge._bytes(fetch,name))

    errors={}
    def read(key,fn,*args):
        try:
            return fn(*args)
        except INVALID as exc:
            errors[key]=str(exc) or type(exc).__name__
            return None

    t=q.read_t(raw)
    life=read('g_group',group.lifetime,get)
    rx=read('rx',v.rx_summary,raw)
    events=read('turn_decode',turn.decode,raw)
    out=dict(t_sha256=sha256(raw).hexdigest(),t=t,g_group=life,rx=rx,
             rx_turn_counts=dict(Counter(e['category'] for e in events['events'])) if events else None,
             tx=None,association=None,turn=None,windows=None,paired_events=None,
             normal_release=None,media_pass=None,rf=None,full_acceptance=False,errors=errors,
             scope='Offline only. Caller binds both flashed images and fresh snapshots. Order, SED, '
                   'TXPD, retirement and application counts are separate. No RF, timing or reuse permission.')
    if life is not None:
        if life['phase'] in (7,8):
            out['normal_release']=False
        out['association']=read('association',_air,get,raw,life)
    if not t['quiet']:
        errors['t_exit']=t['exit_error']
        return out
    if not t['complete']:
        errors['t_details']=t['errors']+[t['track_error']]
    if t['retire_track']:
        out['tx']=read('tx',_tx,raw,t)
    if t['complete'] and events and rx:
        out['turn']=read('turn',_turn,raw,t,events,rx)
    assoc=out['association']
    if not assoc or not t['complete']:
        return out
    if rx and assoc['maps']['events']!=rx['descriptors']:
        errors['event_identity']='map and native RX counts differ'
        return out
    result=read('windows',_windows,get,raw,assoc)
    if not result:
        return out
    j,media=result
    out['windows']=media
    out['normal_release']=bool(life['local_release'] and assoc['ssap_release'] and assoc['g_open_and_release']
        and all(media['g_resources'].values()) and media['g_checks']['transport_complete']
        and media['g_credit']['balanced'] and media['g_credit']['global_credit_restored']
        and j['lifecycle']['t_credit_restored'])
    if out['turn']:
        out['paired_events']=read('paired_events',_paired_events,raw,j,rx,events,out['turn'])
    if any(x['valid']!=300 or x['consumed']!=300 or any(x[k] for k in
            ('bad','zero','bad_consume','cancel')) for w in media['windows'] for x in (w['g_to_t'],w['t_to_g'])):
        out['media_pass']=False
    return out
