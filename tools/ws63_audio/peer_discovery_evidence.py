#!/usr/bin/env python3
"""Read-only actual peer property discovery/selection evidence, not PCM/interop acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from secure_pcm_evidence import campaign_boot_epoch
from verify_evidence import verify

REQUIRED={0x1015,0x1016,0x1019,0x101a,0x101f,0x1020,0x1077,0x1078}

def records(data,tag):
    marker=b'[AUDIOCTRL] '+tag.encode()+b' '
    lines=re.findall(rb'^'+re.escape(marker)+rb'([^\r\n]+)\r?$',data,re.M)
    if len(lines)!=data.count(marker):raise ValueError('broken '+tag+' line')
    result=[]
    for line in lines:
        pairs=re.findall(rb'(\w+)=([^\s]*)',line);row={}
        for key,value in pairs:
            key=key.decode();text=value.decode()
            if key in row:raise ValueError('duplicate field '+tag)
            if key in ('service','uuid'):row[key]=int(text,16)
            elif key!='value' and re.fullmatch(r'-?\d+',text):row[key]=int(text)
            else:row[key]=text
        result.append(row)
    return result

def one(data,tag):
    rows=records(data,tag)
    if len(rows)!=1:raise ValueError('one '+tag+' required')
    return rows[0]

def pcm_compatible(value):
    """Independent table28 + PCM tables62..67 for this entry's16k/16mono320.
    Extra peer codecs/parameters are sets, never published as local support."""
    if not value or not value[0]:raise ValueError('empty codec list')
    offset=1;pcm=None
    for _ in range(value[0]):
        if len(value)-offset<6:raise ValueError('short codec entry')
        codec=value[offset:offset+5];n=value[offset+5];offset+=6
        if n>len(value)-offset:raise ValueError('truncated codec capability')
        if codec[0]==0:
            if any(codec[1:]) or pcm is not None:raise ValueError('invalid/duplicate PCM')
            pcm={};end=offset+n;at=offset
            while at<end:
                if end-at<2:raise ValueError('short PCM TLV')
                kind,length=value[at:at+2];at+=2
                if kind not in range(1,7) or kind in pcm or not length or length>end-at:raise ValueError('bad PCM TLV')
                pcm[kind]=value[at:at+length];at+=length
            if set(pcm)!=set(range(1,7)) or any(len(pcm[k])!=(2 if k in (1,6) else 1) for k in pcm):raise ValueError('missing PCM capability')
        offset+=n
    if len(value)-offset!=5:raise ValueError('bad capability trailer')
    modes=value[offset];streams=int.from_bytes(value[offset+1:],'little')
    if modes&~3 or streams&~4095:raise ValueError('reserved capability bits')
    return bool(pcm is not None and modes&1 and streams&1 and int.from_bytes(pcm[1],'little')&4 and
        pcm[2][0]&2 and pcm[3][0]>=1 and pcm[4][0]&2 and pcm[5][0] in (1,2) and
        int.from_bytes(pcm[6],'little')>=320)

def endpoints(rows,ranges,generation,require_duplex=True,uart_context=True):
    properties={};groups={};aps=[];read_count=0;used=0
    fields=set('generation service uuid handle operations length value'.split())
    if uart_context:fields.add('irq')
    for p in rows:
        if set(p)!=fields:raise ValueError('property fields')
        if p['generation']!=generation or (uart_context and p['irq']!=0) or p['service'] not in (0x605,0x606):raise ValueError('property owner')
        if not 0<=p['operations']<2**32 or not 0<=p['uuid']<65536:raise ValueError('property integer bounds')
        first,last=(ranges['control_first'],ranges['control_last']) if p['service']==0x605 else (ranges['capability_first'],ranges['capability_last'])
        if not first<p['handle']<=last or p['handle'] in properties:raise ValueError('property handle/range')
        value=bytes.fromhex(p['value'])
        if len(value)!=p['length'] or len(value)>128:raise ValueError('property length')
        if p['uuid'] in REQUIRED:
            if not p['operations']&1 or not value:raise ValueError('required property not read')
            read_count+=1
        elif value:raise ValueError('unexpected optional value')
        used+=len(value);p={**p,'bytes':value};properties[p['handle']]=p
        if p['uuid'] in (0x1019,0x101f):
            if p['service']!=0x606 or len(value)<2 or value[1]&~63 or value[1]&0x21!=0x21:raise ValueError('group header')
            key=(p['uuid'],value[0]);handles={};at=2
            if key in groups:raise ValueError('duplicate group')
            for bit in range(6):
                if value[1]&(1<<bit):
                    if len(value)-at<2:raise ValueError('group handles')
                    handle=int.from_bytes(value[at:at+2],'little');at+=2
                    if not handle or handle in handles.values():raise ValueError('duplicate group handle')
                    handles[bit]=handle
            if at!=len(value):raise ValueError('group size')
            groups[key]=(p['handle'],handles)
        if p['uuid'] in (0x1015,0x1016):
            if p['service']!=0x605 or len(value)!=4 or not value[0] or not value[1] or value[2:]!=b'\0\0':raise ValueError('AP unavailable/malformed')
            if any(a['bytes'][1]==value[1] for a in aps):raise ValueError('duplicate AP identity')
            aps.append(p)
    for (uuid,_),(_,handles) in groups.items():
        for bit,handle in handles.items():
            expected=(0x1077 if uuid==0x1019 else 0x1078) if bit==5 else (0x101a if uuid==0x1019 else 0x1020)+bit
            p=properties.get(handle)
            if not p or p['service']!=0x606 or p['uuid']!=expected:raise ValueError('group reference direction/UUID')
    choices={1:[],2:[]}
    for a in aps:
        group=a['bytes'][0];source=a['uuid']==0x1015
        try:group_handle,handles=groups[(0x1019 if source else 0x101f,group)]
        except KeyError as error:raise ValueError('AP group missing') from error
        cap=properties[handles[0]];types=properties[handles[5]]['bytes']
        if len(types)!=4 or int.from_bytes(types,'little')&~4095:raise ValueError('stream availability')
        compatible=pcm_compatible(cap['bytes'])
        if compatible and int.from_bytes(types,'little')&1:
            choices[2 if source else 1].append(dict(ap=a['bytes'][1],group=group,handle=a['handle'],
                capability=cap['handle'],types=handles[5],group_handle=group_handle))
    if require_duplex and not all(choices.values()):raise ValueError('no duplex PCM intersection')
    return {k:min(v,key=lambda p:p['ap']) for k,v in choices.items() if v},read_count,used

def board(data):
    checks=dict(complete_records=False,declared_scope=False,complete_query=False,independent_intersection=False,
        normal_retirement=False,no_media=False,time_budget=False)
    result=dict(checks=checks,observation_pass=False,full_acceptance=False)
    try:
        build=one(data,'PEER_DISCOVERY_BUILD');ready=one(data,'PEER_DISCOVERY_READY');q=one(data,'PEER_DISCOVERY')
        fmt=one(data,'PEER_FORMAT');ranges=one(data,'PEER_RANGES');selected=one(data,'PEER_SELECTION');end=one(data,'END')
        status=one(data,'PEER_QUERY_STATUS')
        props=records(data,'PEER_PROPERTY');retired=one(data,'PEER_CACHE_RETIRED');bound=one(data,'BOUND')
        checks['complete_records']=True
        checks['declared_scope']=(build==dict(version=1,only=1,scope='real-read-not-configuration',irq=0) and
            ready.get('scope')=='compatibility-not-configuration' and end.get('scope')=='peer-discovery-not-PCM')
        generation=q['generation'];revision=q['revision']
        checks['complete_query']=(q['version']==1 and 0<generation<2**32 and 0<revision<2**32 and q['directions']==3 and
            q['phase']==5 and q['fault']==q['overflow']==q['irq']==q['stale']==0 and q['retired']==1 and
            0<len(props)==q['properties']<=32 and 0<q['bytes']<=1024 and all(p.get('generation')==generation for p in (ready,fmt,ranges,selected,retired,bound,status)) and
            ready['revision']==selected['revision']==revision and ready['directions']==3 and
            all(p.get('irq')==0 for p in (ready,fmt,ranges,selected,retired,status)) and
            status['pending_handle']==status['last_api']==status['read_status']==0 and
            status['discovery_status'] in (0,11,0x80006100,0x8000610b))
        expected_format=dict(generation=generation,rate=16000,interval=10000,sdu=320,bits=16,channels=1,signed=1,little_endian=1,stream=1,irq=0)
        if fmt!=expected_format:raise ValueError('nonbaseline local request')
        if not (0<ranges['control_first']<ranges['control_last']<65536 and 0<ranges['capability_first']<ranges['capability_last']<65536 and
            (ranges['control_last']<ranges['capability_first'] or ranges['capability_last']<ranges['control_first'])):raise ValueError('service range overlap')
        choices,reads,used=endpoints(props,ranges,generation)
        checks['independent_intersection']=(reads==q['reads'] and used==q['bytes'] and all(selected[k+'_'+field]==value
            for k,direction in (('tx',1),('rx',2)) for field,value in choices[direction].items() if field!='group_handle') and
            ready['tx_ap']==choices[1]['ap'] and ready['rx_ap']==choices[2]['ap'])
        connections=records(data,'CONNECTION');downs=[i for i,c in enumerate(connections) if c.get('state')==2]
        checks['normal_retirement']=(len(connections)==2 and connections[0].get('state')==1 and downs==[1] and
            connections[0]['id']==connections[1]['id']==ranges['conn']==retired['conn'] and bound['lcid']==ranges['lcid']==retired['lcid'] and
            end['bound']==end['native_disconnect']==1 and end['detach_failed']==0 and
            ('irq' not in end or end['irq']==0) and
            data.find(b'PEER_DISCOVERY_READY ')<data.find(b'CONNECTION id='+str(ranges['conn']).encode()+b' state=2 ')<
            data.find(b'PEER_DISCOVERY version=1 ')<data.find(b'PEER_CACHE_RETIRED ')<data.find(b'[AUDIOCTRL] END '))
        checks['no_media']=not any(tag in data for tag in (b'[AUDIOCTRL] FAIL ',b'APP|exception:',b'SP error!',b'[AUDIOPCM] ATTACH ',
            b'[AUDIOPCM] END ',b'[AUDIOPCM] SOURCE_ORIGIN ',b'[AUDIOCTRL] PCM_COMMISSION ',b'[AUDIOCTRL] SERVICE_CHANNEL_BIND ',
            b'[AUDIOCTRL] PCM_CONFIG_BIND ',b'[AUDIOCTRL] METHOD_SUBMIT ',b'[AUDIOCTRL] RETIRED_REPORT_UNAVAILABLE '))
        checks['time_budget']=(0<=q['begin_us']<=q['finished_us']<2**64 and q['finished_us']-q['begin_us']<5000000)
        result.update(query=q,status=status,ready=ready,format=fmt,ranges=ranges,selection=selected,properties=props,
            independently_selected=choices,local_query_span_us=q['finished_us']-q['begin_us'])
    except (ValueError,KeyError,TypeError,OverflowError) as error:result['error']=str(error)
    result['observation_pass']=all(checks.values());return result

def campaign(path):
    path=Path(path);meta=json.loads((path/'campaign.json').read_text());boards={};inputs={};selections={}
    for sn,e in meta['expected_boards'].items():
        manifest=Path(e['build'])/'manifest.json';m=json.loads(manifest.read_text())
        if any(v.get('peer_discovery_only') is not True or type(v.get('peer_discovery_version')) is not int or v['peer_discovery_version']!=1 or
            v.get('pcm_session_audit') is not False for v in (e,m)) or not verify(manifest,'build')['pass']:
            raise ValueError('verified typed peer-only build required')
        if type(e.get('node')) is not int or e['node'] not in (1,2) or m.get('control_node')!=e['node'] or e.get('image_sha256')!=m['files']['ws63-audio-sign.bin']['sha256']:
            raise ValueError('capture/build node or signed image mismatch')
        data,proof=campaign_boot_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1,entry='peer-discovery')
        if proof.pop('has_failure_or_exception'):raise ValueError('failure/exception in reset window')
        boards[sn]=board(data);selections[sn]=proof
        inputs[sn]=dict(raw_sha256=proof['uart_sha256'],selected_sha256=proof['selected_sha256'],manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
    return dict(scope=__doc__,observer_version=1,boards=boards,inputs=inputs,selection=selections,
        observation_pass=len(boards)==2 and sorted(e['node'] for e in meta['expected_boards'].values())==[1,2] and
            all(b['observation_pass'] for b in boards.values()),full_acceptance=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);a=p.parse_args()
    try:r=campaign(a.capture)
    except (OSError,ValueError,KeyError,TypeError) as error:r=dict(error=str(error),observation_pass=False,full_acceptance=False)
    print(json.dumps(r,indent=2));return 0 if r['observation_pass'] else 1

if __name__=='__main__':raise SystemExit(main())
