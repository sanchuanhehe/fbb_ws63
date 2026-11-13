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

def board(data,node):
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
    checks['native_async_retirement']=(set(q)==set(SCOPE) and q['version']==1 and 0<q['generation']<2**32 and
        q['mode']==int(adv) and q['phase']==5 and q['fault']==q['terminated']==q['last_api']==q['configure_api']==q['native_status']==q['irq']==0 and
        q['starts']==q['enabled']==q['stops']==q['disabled']==1 and q['removes']==q['removed']==int(adv))
    checks['complete_bounded_observation']=(all(0<=q[k]<2**32 for k in SCOPE if k!='fault') and
        all(q[k]==0 for k in ('saturated','queued','report_drops','control_drops','ingress_invalid','capacity')) and
        (q['reports']>0 if not adv else q['reports']==0))
    checks['no_connection_or_PCM']=(q['no_connect']==1 and q['connections']==0 and
        not any(s in data for s in (b'[AUDIODISC] FAULT ',b'[AUDIODISC] LATE_FAULT ',b'[AUDIOCTRL] FAIL ',
            b'[AUDIOCTRL] BOUND ',b'[AUDIOPCM] SOURCE_ORIGIN ',b'[AUDIOPCM] END ')))
    checks['clock_order']=(set(t)==set(TIMES+['scope','irq']) and t['scope']=='local-processing-and-ingress-not-RF' and t['irq']==0 and
        0<t['begin']<=t['active']<=t['stop']<=t['stopped']<=t['done']<2**64 and
        t['stop']-t['active']>=(6000000 if adv else 3000000) and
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
    return dict(checks=checks,scope=q,time=t,local=local,local_decoded=decoded,candidates=candidates,
        observation_pass=all(checks.values()),full_acceptance=False)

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

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);a=p.parse_args()
    try:r=campaign(a.capture)
    except (OSError,ValueError,KeyError,TypeError) as e:r=dict(error=str(e),observation_pass=False,full_acceptance=False)
    print(json.dumps(r,indent=2));return 0 if r['observation_pass'] else 1
if __name__=='__main__':raise SystemExit(main())
