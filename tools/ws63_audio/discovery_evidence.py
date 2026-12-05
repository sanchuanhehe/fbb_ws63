#!/usr/bin/env python3
"""Read-only standard radio discovery evidence. No connection/PCM/interop verdict."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from secure_pcm_evidence import campaign_child_epoch
from verify_evidence import verify

SCOPE='version generation mode phase fault starts enabled stops disabled terminated removes removed reports partial invalid capacity stale updates saturated queued report_drops control_drops ingress_invalid irq_callbacks connections last_api configure_api native_status no_connect irq'.split()
TIMES='begin active stop stopped removed done callback_first callback_last'.split()

def public_information(parts):
    """Independent type/length/value decode; never treats table89 as codec bits."""
    result={};partial=set();complete=None;short=None;name=None
    for data in parts:
        pos=0
        while pos<len(data):
            if len(data)-pos<2:raise ValueError('truncated TLV')
            kind,n=data[pos:pos+2];pos+=2
            if n>len(data)-pos:raise ValueError('truncated content')
            value=data[pos:pos+n];pos+=n
            if kind in (5,7):
                if not n or n%2:raise ValueError('bad service list')
                services={int.from_bytes(value[i:i+2],'little') for i in range(0,n,2)}
                if kind==5:
                    if complete is not None and complete!=services:raise ValueError('conflicting complete services')
                    complete=services
                partial |= services
            elif kind in (10,11):
                if not 1<=n<=128 or b'\0' in value:raise ValueError('bad name')
                value.decode('utf-8')
                previous=name if kind==11 else short
                if previous is not None and previous!=value:raise ValueError('conflicting name')
                if kind==11:name=value
                else:short=value
            elif kind in (1,2):
                if n!=1 or (kind==1 and value[0]>4) or (kind==2 and value[0]&~3):raise ValueError('bad discovery flags')
                key='level' if kind==1 else 'access'
                if key in result and result[key]!=value[0]:raise ValueError('conflicting discovery flags')
                result[key]=value[0]
            elif kind==3:
                if n<2:raise ValueError('short service data')
                if value[:2]!=b'\x06\x06':continue
                if n!=14:raise ValueError('bad table89')
                streams=tuple(int.from_bytes(value[i:i+4],'little') for i in (2,6,10))
                if streams[0]&~4095 or (streams[1]|streams[2])&~streams[0]:raise ValueError('invalid stream uses')
                if 'streams' in result and result['streams']!=streams:raise ValueError('conflicting streams')
                result['streams']=streams
    if complete is not None and not partial<=complete:raise ValueError('inconsistent service lists')
    if short is not None and name is not None and (not name.startswith(short) or len(short)>=len(name)):
        raise ValueError('conflicting short/full name')
    result.update(services=sorted(partial),services_complete=complete is not None,name=(name or short or b'').hex())
    return result

def board(data,node,*,bridge=False,server=False):
    if type(server) is not bool or (server and (node!=2 or bridge)):raise ValueError("explicit known-peer server scope required")
    if type(bridge) is not bool or (bridge and node!=1):raise ValueError("explicit single client discovery-bridge scope required")
    # DISC is a separate namespace; do not weaken the shared PCM/CTRL parser.
    def row(tag,fields):
        lines=re.findall(rb'^\[AUDIODISC\] '+tag.encode()+rb' ([^\r\n]+)\r?$',data,re.M)
        if len(lines)!=1 or data.count(b'[AUDIODISC] '+tag.encode()+b' ')!=1:return None
        pairs=re.findall(rb'(\w+)=([^\s]+)',lines[0]);r={}
        for key,value in pairs:
            k=key.decode()
            if k in r:return None
            r[k]=int(value) if (k in fields or k=='irq') and re.fullmatch(rb'-?\d+',value) else value.decode()
        return r if all(type(r.get(k)) is int for k in fields) else None
    q=row('SCOPE',SCOPE);t=row('TIME',TIMES);end=row('END',['eligible','irq']);local=row('LOCAL',['type','irq'])
    checks=dict(complete_scope=bool(q and t and end and local),native_async_retirement=False,
        no_connection_or_PCM=False,clock_order=False,complete_bounded_observation=False,canonical_payloads=False)
    candidates=[]
    if not checks['complete_scope']:return dict(checks=checks,observation_pass=False,full_acceptance=False)
    adv=node==2
    checks['native_async_retirement']=(set(q)==set(SCOPE) and q['version']==(3 if server else 2 if bridge else 1) and 0<q['generation']<2**32 and
        q['mode']==int(adv) and q['phase']==5 and q['fault']==q['last_api']==q['configure_api']==q['native_status']==q['irq']==0 and
        q['starts']==q['enabled']==1 and q['removes']==q['removed']==int(adv) and
        ((q['terminated']==1 and q['disabled']==0 and q['stops'] in (0,1)) if server else
         q['terminated']==0 and q['stops']==q['disabled']==1))
    checks['complete_bounded_observation']=(all(0<=q[k]<2**32 for k in SCOPE if k!='fault') and
        all(q[k]==0 for k in ('saturated','queued','report_drops','control_drops','ingress_invalid','capacity')) and
        (q['reports']>0 if not adv else q['reports']==0))
    forbidden=(b'[AUDIODISC] FAULT ',b'[AUDIODISC] LATE_FAULT ',b'[AUDIOCTRL] FAIL ',
        b'[AUDIOPCM] SOURCE_ORIGIN ',b'[AUDIOPCM] END ')+( () if (bridge or server) else (b'[AUDIOCTRL] BOUND ',))
    checks['no_connection_or_PCM']=(q['no_connect']==int(not (bridge or server)) and q['connections']==0 and
        not any(s in data for s in forbidden))
    checks['clock_order']=(set(t)==set(TIMES+['scope','irq']) and t['scope']=='local-processing-and-ingress-not-RF' and t['irq']==0 and
        0<t['begin']<=t['active']<=t['stopped']<=t['done']<2**64 and
        ((t['stop']==0 if q['stops']==0 else t['active']<=t['stop']<=t['stopped']) if server else
         t['active']<=t['stop']<=t['stopped'] and t['stop']-t['active']>=(6000000 if adv else 3000000)) and
        0<t['callback_first']<=t['callback_last']<=t['done'] and
        (t['stopped']<=t['removed']<=t['done'] if adv else t['removed']==0))
    try:
        if set(local)!=set(('type','address','announce','response','irq')) or local['irq'] or local['type']!=0 or len(bytes.fromhex(local['address']))!=6:raise ValueError('local fields')
        raw_a=bytes.fromhex(local['announce']);raw_r=bytes.fromhex(local['response']);decoded=public_information((raw_a,raw_r))
        if decoded!={'streams':(1,1,1),'services':[0x605,0x606],'services_complete':False,'level':1,'access':2,'name':b'WS63AUDIO'.hex()}:
            raise ValueError('baseline public information')
        lines=re.findall(rb'^\[AUDIODISC\] CANDIDATE ([^\r\n]+)\r?$',data,re.M)
        if len(lines)!=data.count(b'[AUDIODISC] CANDIDATE ') or len(lines)>4:raise ValueError('candidate coverage')
        for line in lines:
            pairs=re.findall(rb'(\w+)=([^\s]*)',line);r={k.decode():v.decode() for k,v in pairs}
            numeric='index generation revision type rssi event services streams transmit receive eligible irq'.split()
            if len(r)!=len(pairs) or set(r)!=set(numeric+['address','announce','response','name']):raise ValueError('candidate fields')
            for k in numeric:r[k]=int(r[k])
            a=bytes.fromhex(r['announce']);s=bytes.fromhex(r['response']);v=public_information((a,s))
            if not (0<=r['index']<4 and r['generation']==q['generation'] and 0<r['revision']<2**32 and
                len(bytes.fromhex(r['address']))==6 and 0<=r['type']<=255 and -128<=r['rssi']<=127 and
                0<=r['event']<=31 and not r['event']&8 and r['irq']==0 and r['name']==v['name']):raise ValueError('candidate identity')
            services=int(0x605 in v['services'])+2*int(0x606 in v['services']);streams=v.get('streams',(0,0,0))
            eligible=bool(a and r['event']&1 and services==3 and ((streams[1]|streams[2])&1))
            if (r['services'],r['streams'],r['transmit'],r['receive'],r['eligible'])!=(services,*streams,int(eligible)):
                raise ValueError('candidate decode/eligibility mismatch')
            r['decoded']=v;candidates.append(r)
        if len({r['index'] for r in candidates})!=len(candidates) or end['irq'] or end['eligible']!=sum(r['eligible'] for r in candidates):
            raise ValueError('candidate totals')
        checks['canonical_payloads']=True
    except (ValueError,TypeError,KeyError,UnicodeError):decoded=None
    if server:checks['no_unowned_connection_or_PCM']=checks.pop('no_connection_or_PCM')
    return dict(checks=checks,scope=q,time=t,local=local,local_decoded=decoded,candidates=candidates,
        observation_pass=all(checks.values()),full_acceptance=False)


def control_one(data,tag,fields,strings,optional_strings=()):
    marker=b'[AUDIOCTRL] '+tag.encode()+b' '
    lines=re.findall(rb'^'+re.escape(marker)+rb'([^\r\n]+)\r?$',data,re.M)
    if len(lines)!=1 or data.count(marker)!=1:raise ValueError('one complete '+tag+' required')
    row={}
    for token in lines[0].split():
        match=re.fullmatch(rb'(\w+)=([^\s=]+)',token)
        if not match:raise ValueError('invalid field '+tag)
        key,value=match[1].decode(),match[2].decode()
        if key in row:raise ValueError('duplicate field '+tag)
        if key in fields:
            if not re.fullmatch(r'0|[1-9]\d*',value):raise ValueError('unsigned integer '+tag)
            row[key]=int(value)
            if row[key]>=2**(64 if key.endswith('_us') else 32):raise ValueError('integer range '+tag)
        else:row[key]=value
    required=set(fields)|set(strings)
    if not required<=set(row)<=required|set(optional_strings):raise ValueError('exact fields '+tag)
    if 'address' in row and not re.fullmatch(r'[0-9a-f]{12}',row['address']):raise ValueError('address '+tag)
    return row


def scanner_uart(data, peer_address=None):
    """Observe one discovery-only WS63 scanner. Address lookup is public (type 0)."""
    if peer_address is not None and not re.fullmatch(r'[0-9A-Fa-f]{12}',peer_address):
        raise ValueError('peer address must be six hex bytes in SDK display order')
    result=board(data,1)
    boot=b'[AUDIOCTRL] BOOT '
    checks=result['checks']
    checks['single_scanner_boot']=(data.count(boot)==1 and
        data.count(boot+b'ws63-audio-control-node-1 ')==1 and
        data.index(boot)<data.find(b'[AUDIODISC] SCOPE '))
    checks['no_stack_exception']=not any(tag in data for tag in (b'SP error!',b'APP|exception:'))
    candidates=result.get('candidates',[])
    identities={(c['type'],bytes.fromhex(c['address'])) for c in candidates}
    checks['distinct_peer_addresses']=len(identities)==len(candidates)
    for candidate in candidates:
        decoded=candidate['decoded']
        candidate['advertises_audio_services']=all(u in decoded['services'] for u in (0x605,0x606))
        candidate['table89_present']='streams' in decoded
        candidate['display_name']=bytes.fromhex(decoded['name']).decode('utf-8')
    result['observation_pass']=all(checks.values())
    if peer_address is not None:
        result['public_address_lookup']={
            'address':peer_address.lower(),
            'matched_indices':[c['index'] for c in candidates if c['type']==0 and
                               c['address'].lower()==peer_address.lower()]}
    result.update(input_sha256=hashlib.sha256(data).hexdigest(),
                  scope_description='retained SDK scan reports from one supplied UART window',
                  reset_provenance='requires separate capture receipt',
                  peer_hardware_identity_proven=False,PCM_capability_confirmed=False,
                  PCM_delivery_proven=False)
    return result

def connection_board(data):
    """Single supplied log; candidate -> real parent -> real capability reads.

    No pairing/PCM/interop or reset/campaign provenance inferred from text.
    """
    from peer_discovery_evidence import board as peer_board
    def one(*args,**kwargs):return control_one(data,*args,**kwargs)
    radio=board(data,1,bridge=True);capability=peer_board(data)
    checks=dict(radio_retired=radio['observation_pass'],explicit_single_attempt=False,
        exact_candidate=False,matching_actual_parent=False,normal_peer_capabilities=capability['observation_pass'],
        no_media_configuration=not any(v in data for v in (b'PCM_CONFIG_BIND ',b'PCM_COMMISSION ',b'APP|exception:',b'SP error!')))
    result=dict(scope='single client candidate/parent/capability observations; no pairing, PCM, interoperability or reset provenance',
        observer_version=2,checks=checks,radio=radio,capability=capability,full_acceptance=False,pairing_proven=False,PCM_delivery_proven=False,
        candidate_time_source='UNKNOWN',callback_ingress_age_observed=False)
    try:
        build=one('DEVICE_CONNECT_BUILD','version one_campaign client_only irq'.split(),['scope'],['time_source'])
        request=one('DEVICE_CONNECT_REQUEST',
            'version generation revision index type selected_us announce_us response_us requested_us parameters status accepted irq'.split(),['address','scope'])
        parent=one('DEVICE_CONNECT_PARENT','version generation revision id type callback_us observed_us irq'.split(),['address','scope'])
        version=build['version'];expected=dict(version=version,one_campaign=1,client_only=1,
            scope='discovery-parent-capabilities-not-PCM-or-safe-reopen',irq=0)
        if version==2:expected['time_source']='callback-ingress'
        checks['explicit_single_attempt']=(version in (1,2) and build==expected and request['version']==version and
            request['parameters']==request['status']==request['irq']==0 and request['accepted']==1 and
            request['scope']=='candidate-not-authentication-or-PCM' and request['type']==0 and
            0<request['announce_us']<=request['selected_us']<=request['requested_us']<2**64 and
            request['requested_us']-request['announce_us']<2000000 and
            (request['response_us']==0 or (0<request['response_us']<=request['selected_us'] and
             request['requested_us']-request['response_us']<2000000)))
        if version==2:
            checks['explicit_single_attempt'] &= all(radio.get('time',{}).get('callback_first',2**64)<=value<=
                radio.get('time',{}).get('callback_last',0) for value in (request['announce_us'],request['response_us']) if value)
        result['candidate_time_source']='callback-ingress' if version==2 else 'owner-processing' if version==1 else 'UNKNOWN'
        result['callback_ingress_age_observed']=version==2 and checks['explicit_single_attempt']
        candidates=[c for c in radio.get('candidates',[]) if c['eligible'] and c['type']==0 and
            c['address']!=radio.get('local',{}).get('address')]
        ordered=sorted(candidates,key=lambda c:(-c['rssi'],bytes.fromhex(c['address'])))
        selected=ordered[0] if ordered else None
        checks['exact_candidate']=(selected is not None and request['generation']==radio['scope']['generation']==selected['generation'] and
            request['revision']==selected['revision'] and request['index']==selected['index'] and request['address']==selected['address'] and
            bool(request['response_us'])==bool(selected['response']) and
            radio['time']['done']<=request['selected_us'] and
            data.find(b'[AUDIODISC] SCOPE ')<data.find(b'DEVICE_CONNECT_REQUEST '))
        checks['matching_actual_parent']=(parent['version']==1 and parent['irq']==0 and
            parent['scope']=='actual-connection-callback-not-pairing' and
            all(parent[k]==request[k] for k in ('generation','revision','type','address')) and
            request['requested_us']<=parent['callback_us']<=parent['observed_us']<=capability.get('query',{}).get('begin_us',0) and
            parent['id']<65536 and
            parent['generation']==capability.get('query',{}).get('generation') and
            parent['id']==capability.get('ranges',{}).get('conn') and
            data.find(b'DEVICE_CONNECT_REQUEST ')<data.find(b'DEVICE_CONNECT_PARENT ')<data.find(b'PEER_DISCOVERY_READY '))
        result.update(request=request,parent=parent,selected=selected)
    except (ValueError,KeyError,TypeError,OverflowError) as error:result['error']=str(error)
    result['observation_pass']=all(checks.values());return result


def server_board(data, peer_address=None):
    """Known-peer standard advertiser -> real parent/query; no PCM/pairing proof."""
    from peer_discovery_evidence import board as peer_board
    expected_peer='026300000001' if peer_address is None else peer_address.lower()
    if not re.fullmatch('[0-9a-f]{12}',expected_peer) or expected_peer in ('000000000000','ffffffffffff','026300000002'):
        raise ValueError('expected a remote public peer address in SDK order')
    radio=board(data,2,server=True);capability=peer_board(data)
    checks=dict(radio_retired=radio['observation_pass'],known_peer_request=False,
        matching_actual_parent=False,normal_peer_capabilities=capability['observation_pass'])
    result=dict(scope=server_board.__doc__,checks=checks,radio=radio,capability=capability,expected_peer=expected_peer,
        observation_pass=False,full_acceptance=False,pairing_proven=False,PCM_delivery_proven=False)
    try:
        build=control_one(data,'DEVICE_SERVER_BUILD','version one_campaign known_peer_only irq'.split(),['scope'],['output'])
        version=build['version'];deferred=version==2
        fields='version generation parent type callback_us handoff_us known_peer_only radio_removed irq'.split()
        if deferred:fields+=['report_us','deferred']
        parent=control_one(data,'DEVICE_SERVER_HANDOFF',fields,['address','scope'])
        watch=control_one(data,'PREBIND_WATCH',['generation','irq'],[])
        expected=dict(version=version,one_campaign=1,known_peer_only=1,scope='standard-advertisement-parent-query-not-PCM',irq=0)
        if deferred:expected['output']='after-parent-retired'
        order=(data.find(b'PREBIND_WATCH ')<data.find(b'[AUDIODISC] SCOPE ')<data.find(b'DEVICE_SERVER_HANDOFF ')<data.find(b'PEER_DISCOVERY_READY '))
        if deferred:
            order=(data.find(b'PREBIND_WATCH ')<data.find(b'PEER_DISCOVERY_READY ')<data.find(b'[AUDIOCTRL] END ')<
                data.find(b'[AUDIODISC] SCOPE ')<data.find(b'DEVICE_SERVER_HANDOFF '))
        checks['known_peer_request']=(version in (1,2) and build==expected and
            watch==dict(generation=parent['generation'],irq=0) and order)
        checks['matching_actual_parent']=(parent['version']==version and parent['irq']==parent['type']==0 and
            parent['known_peer_only']==parent['radio_removed']==1 and parent['address']==expected_peer and
            parent['scope']==('owned-parent-snapshot-not-live' if deferred else 'actual-parent-not-authentication-or-PCM') and
            parent['generation']==radio.get('scope',{}).get('generation')==capability.get('query',{}).get('generation') and
            parent['parent']==capability.get('ranges',{}).get('conn') and
            0<radio.get('time',{}).get('begin',0)<=parent['callback_us']<=parent['handoff_us']<=capability.get('query',{}).get('begin_us',0) and
            radio.get('time',{}).get('done',2**64)<=parent['handoff_us'])
        if deferred:
            checks['matching_actual_parent'] &= (parent['deferred']==1 and
                0<capability.get('query',{}).get('finished_us',0)<=parent['report_us'] and parent['handoff_us']<=parent['report_us'])
        result.update(parent=parent,build=build)
    except (ValueError,KeyError,TypeError,OverflowError) as error:result['error']=str(error)
    result['observation_pass']=all(checks.values());return result


def campaign(path):
    path=Path(path).resolve();meta=json.loads((path/'campaign.json').read_text());boards={};inputs={}
    if type(meta.get('reset_boundary_version')) is not int or meta['reset_boundary_version']!=1:
        raise ValueError('explicit verified held-reset boundary1 required')
    selections={}
    for sn,e in meta['expected_boards'].items():
        m=json.loads((Path(e['build'])/'manifest.json').read_text())
        if any(type(v.get('device_discovery_radio_version')) is not int or v['device_discovery_radio_version']!=1 or
               v.get('device_discovery_only') is not True for v in (e,m)) or not verify(Path(e['build'])/'manifest.json','build')['pass']:
            raise ValueError('verified matching typed discovery-only build/capture required')
        # The shared helper's role argument selects BOOT node1/2 here, not a
        # native G/T role: this campaign never creates an asynchronous link.
        raw=(path/(sn+'.uart.bin')).read_bytes()
        data,selected=campaign_child_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1)
        selections[sn]=selected
        boards[sn]=board(data,e['node']);inputs[sn]=dict(raw_sha256=hashlib.sha256(raw).hexdigest(),selected_sha256=hashlib.sha256(data).hexdigest())
    scans=[b for b in boards.values() if b.get('scope',{}).get('mode')==0];advs=[b for b in boards.values() if b.get('scope',{}).get('mode')==1]
    paired=(len(scans)==len(advs)==1 and any(r['eligible'] and r['announce']==advs[0]['local']['announce'] and
        r['response']==advs[0]['local']['response'] and r['type']==advs[0]['local']['type'] and
        r['address']==advs[0]['local']['address'] for r in scans[0]['candidates']))
    return dict(scope=__doc__,observer_version=2,inputs=inputs,selection=selections,boards=boards,actual_advertisement_response_recognized=paired,
        observation_pass=len(boards)==2 and paired and all(b['observation_pass'] for b in boards.values()),full_acceptance=False)


def handoff_retirement(data,version):
    """Local native custody only; never proves PCM/peer delivery or airtime."""
    if type(version) is not int or version not in (0,1,2):raise ValueError('typed handoff observation0/1/2 required')
    if not version:return dict(required=False,observation_pass=True,validated=False,full_acceptance=False)
    result=dict(required=True,observation_pass=False,validated=False,full_acceptance=False)
    try:
        extra=['indication_full','tm_full','core_full'] if version==2 else []
        r=control_one(data,'TM_HANDOFF_RETIRED','version generation performed rejected high_per_binding irq'.split()+extra,['scope'])
        t=control_one(data,'TM_RETIRED','generation queued delivered discarded cancelled rejected irq'.split(),['scope'])
        p=control_one(data,'PREBIND_RETIRED','generation queued delivered discarded irq'.split(),['scope'])
        valid=(r['version']==version and all(r[k]==0 for k in extra) and r['scope']=='same-slot-two-stage-not-media' and
            0<r['generation']==t['generation']==p['generation'] and r['performed']>0 and
            r['rejected']==r['irq']==t['discarded']==t['cancelled']==t['rejected']==t['irq']==p['discarded']==p['irq']==0 and
            0<r['performed']<=t['delivered']==t['queued'] and p['queued']==p['delivered'] and
            1<=r['high_per_binding']<=8 and t['scope']==p['scope']=='lifetime')
        result.update(observation_pass=valid,validated=valid,record=r,TM=t,prebind=p)
    except (ValueError,KeyError,TypeError) as error:result['error']=str(error)
    return result


def query_campaign(path):
    """Verified reset-scoped query pair only; no media or third-party verdict."""
    from pcm_profile import discovery_query_capture_profile
    from secure_pcm_evidence import campaign_boot_epoch
    path=Path(path).resolve();meta=json.loads((path/'campaign.json').read_text())
    if type(meta.get('discovery_query_capture_version')) is not int or meta['discovery_query_capture_version']!=1 or 'error' in meta:
        raise ValueError('explicit complete discovery-query capture required')
    discovery_query_capture_profile(meta['expected_boards'])
    boards={};inputs={};selections={}
    for sn,e in meta['expected_boards'].items():
        b=Path(e['build']);m=json.loads((b/'manifest.json').read_text())
        if m.get('control_node')!=e['node'] or m['files']['ws63-audio-sign.bin']['sha256']!=e.get('image_sha256') or not verify(b/'manifest.json','build')['pass']:
            raise ValueError('verified query build/image required')
        for k in ('peer_discovery_only','peer_discovery_version','pcm_session_audit','service_channel_audit',
            'device_discovery_only','device_discovery_radio_version','device_connect_version','device_server_version'):
            if m.get(k)!=e.get(k) or type(m.get(k)) is not type(e.get(k)):raise ValueError('matching typed query declaration '+k)
        v=e.get('native_ssap_handoff_version',0)
        if type(m.get('native_ssap_handoff_version',0)) is not type(v) or m.get('native_ssap_handoff_version',0)!=v:
            raise ValueError('matching native SSAP handoff build/capture required')
        raw=(path/(sn+'.uart.bin')).read_bytes()
        data,selection=campaign_boot_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1,entry='peer-discovery')
        if selection.pop('has_failure_or_exception'):raise ValueError('failure/exception in reset window')
        boards[sn]=(connection_board if e['node']==1 else server_board)(data);selections[sn]=selection
        if e['node']==2 and boards[sn].get('build',{}).get('version')!=e['device_server_version']:
            boards[sn]['observation_pass']=False
        handoff=handoff_retirement(data,v);boards[sn]['native_handoff']=handoff
        boards[sn]['observation_pass'] &= handoff['observation_pass']
        inputs[sn]=dict(raw_sha256=hashlib.sha256(raw).hexdigest(),selected_sha256=hashlib.sha256(data).hexdigest())
    client=next((boards[s] for s,e in meta['expected_boards'].items() if e['node']==1),{})
    server=next((boards[s] for s,e in meta['expected_boards'].items() if e['node']==2),{})
    chosen=client.get('selected',{});local=server.get('radio',{}).get('local',{})
    recognized=bool(chosen and local and all(chosen.get(k)==local.get(k) for k in ('address','type','announce','response')) and
        server.get('parent',{}).get('address')==client.get('radio',{}).get('local',{}).get('address'))
    return dict(scope=query_campaign.__doc__,observer_version=1,boards=boards,inputs=inputs,selection=selections,
        actual_standard_advertiser_selected=recognized,observation_pass=recognized and all(b['observation_pass'] for b in boards.values()),
        full_acceptance=False,pairing_proven=False,PCM_delivery_proven=False,RF_packets=0)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--query-campaign',action='store_true',help='verify typed query builds/reset boundaries and independent paired observations')
    mode.add_argument('--server-uart',action='store_true',help='known-peer advertiser supplied UART, not generic pairing or PCM')
    mode.add_argument('--connection-uart',action='store_true',help='read one supplied client UART; no reset/campaign/hardware provenance inferred')
    mode.add_argument('--scanner-uart',action='store_true',help='decode retained candidates, including service-list-only peers, from one discovery-only scanner boot')
    p.add_argument('--peer-address',help='public address to find in scanner reports or require on the query server (12 hex digits in SDK order)')
    a=p.parse_args(argv)
    if a.peer_address is not None and not (a.scanner_uart or a.server_uart):p.error('--peer-address requires --scanner-uart or --server-uart')
    try:
        if a.scanner_uart:r=scanner_uart(a.capture.read_bytes(),a.peer_address)
        elif a.connection_uart or a.server_uart:
            raw=a.capture.read_bytes()
            r=server_board(raw,a.peer_address) if a.server_uart else connection_board(raw)
            r.update(input=str(a.capture.resolve()),input_sha256=hashlib.sha256(raw).hexdigest(),provenance='supplied-file-no-reset-selection-proof')
        elif a.query_campaign:r=query_campaign(a.capture)
        else:r=campaign(a.capture)
    except (OSError,ValueError,KeyError,TypeError) as e:r=dict(error=str(e),observation_pass=False,full_acceptance=False)
    print(json.dumps(r,indent=2));return 0 if r['observation_pass'] else 1
if __name__=='__main__':raise SystemExit(main())
