#!/usr/bin/env python3
"""Read-only selected-peer handoff/AP-readback evidence; PCM quality and RF acceptance are separate."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from peer_discovery_evidence import records,one,endpoints
from secure_pcm_evidence import campaign_boot_epoch
from verify_evidence import verify


def tlvs(value):
    result={};at=0
    while at<len(value):
        if len(value)-at<2:raise ValueError('short TLV')
        kind,n=value[at:at+2];at+=2
        if not kind or kind in result or not n or n>len(value)-at:raise ValueError('invalid TLV')
        result[kind]=value[at:at+n];at+=n
    return result


def configuration(items,media):
    if set(items)!={1,2,3}:raise ValueError('incomplete/unsupported configuration')
    codec=items[1]
    if len(codec)<6 or codec[:5]!=bytes(5) or len(codec)!=6+codec[5]:raise ValueError('not complete PCM')
    parameters=tlvs(codec[6:])
    expected={1:b'\x02',2:b'\x01',3:b'\x01'+bytes(8),4:b'\x01',5:b'\x01',6:(320).to_bytes(2,'little'),7:b'\0'}
    if parameters!=expected:raise ValueError('accepted PCM differs from baseline')
    q=items[2]
    if len(q)!=15 or q[:5]!=bytes([0,2,1,1,0]) or int.from_bytes(q[5:8],'little')!=10000 or int.from_bytes(q[8:10],'little')!=320 or q[10]!=0 or int.from_bytes(q[11:13],'little')!=20 or int.from_bytes(q[13:15],'little')!=60:
        raise ValueError('accepted QoS differs from baseline')
    if tlvs(items[3])!={1:bytes([1,0,0,0]),2:b'\x01',3:bytes([1,media])}:
        raise ValueError('source-media metadata mismatch')


def ap_value(value,endpoint,media):
    if len(value)<4 or len(value)>128 or value[0]!=endpoint['group'] or value[1]!=endpoint['ap'] or int.from_bytes(value[2:4],'little')!=len(value)-4:
        raise ValueError('AP identity/length mismatch')
    configuration(tlvs(value[4:]),media)


def request(value,choices,peer_media,local_media):
    if value[:2]!=bytes([1,2]):raise ValueError('duplex CONFIGURE required')
    at=2
    for direction,media in ((2,peer_media),(1,local_media)):
        if len(value)-at<3 or value[at]!=choices[direction]['ap']:raise ValueError('request AP mismatch')
        n=int.from_bytes(value[at+1:at+3],'little');at+=3;part=value[at:at+n]
        if len(part)!=n:raise ValueError('request configuration truncated')
        items={};pos=0
        # This build emits metadata last; that is an output contract, not a
        # restriction on third-party table2 item/metadata order above.
        while pos<n:
            kind=part[pos]
            if kind==1 and n-pos>=7:length=7+part[pos+6]
            elif kind==2:length=16
            elif kind==3:length=n-pos
            else:raise ValueError('unsupported request item')
            if kind in items or length>n-pos:raise ValueError('request item length')
            items[kind]=part[pos+1:pos+length];pos+=length
        configuration(items,media);at+=n
    if at!=len(value):raise ValueError('request trailing bytes')


def preparation(data,node,version,q,props,ranges,choices,media,verification):
    if type(version) is not int or version not in (0,1):raise ValueError('typed preparation version required')
    tags=('PEER_PREPARE','PEER_PREPARE_MEDIA','PEER_PREPARE_PROPERTY')
    if not version:
        if any(records(data,t) for t in tags):raise ValueError('undeclared preparation evidence')
        return dict(version=0,scope='original handoff without pre-CONFIGURE revalidation',observation_pass=True)
    p=one(data,'PEER_PREPARE');values=records(data,'PEER_PREPARE_PROPERTY');m=records(data,'PEER_PREPARE_MEDIA')
    if p['version']!=1 or p['parent']!=q['generation'] or p['revision']!=q['revision'] or p['irq'] or p['scope']!='latest-request-revalidation-not-rediscovery':
        raise ValueError('preparation parent/revision/scope')
    if node==2:
        if values or m or any(p[k] for k in ('generation','token','jobs','properties','reads','bytes','done','begin_us','deadline_us','finished_us')):
            raise ValueError('server must not invent configuring-client revalidation')
    else:
        if p['jobs']!=1 or p['done']!=1 or p['generation']!=verification['generation'] or p['token']!=verification['token']:
            raise ValueError('exact configuring operation; only latest workspace is observed')
        selected,reads,used=endpoints(values,ranges,q['generation'])
        meta=lambda rows:sorted(tuple(r[k] for k in ('generation','service','uuid','handle','operations')) for r in rows)
        if selected!=choices or meta(values)!=meta(props) or len(values)!=p['properties'] or reads!=p['reads'] or used!=p['bytes']:
            raise ValueError('current capabilities/identity do not validate original binding')
        if not q['finished_us']<=p['begin_us']<p['finished_us']<p['deadline_us'] or p['deadline_us']-p['begin_us']!=1000000 or p['finished_us']>verification['begin_us']:
            raise ValueError('preparation local time budget/order')
        if len(m)!=1:raise ValueError('one actual source identity reread required')
        m=m[0]
        if m['version']!=1 or m['parent']!=p['parent'] or m['generation']!=p['generation'] or m['token']!=p['token'] or m['handle']!=media['handle'] or m['status'] or m['irq'] or (m['length'],m['sampled'])!=(1,1):
            raise ValueError('media revalidation identity/status')
        if m['length']!=1 or m['sampled']!=1 or bytes.fromhex(m['value'])!=bytes([media['media']]) or not p['begin_us']<=m['request_us']<=m['verified_us']<=p['finished_us']:
            raise ValueError('media revalidation original bytes/time')
    return dict(version=1,summary=p,media=m,properties=values,observation_pass=True,
        scope='request-scoped reread in original discovered metadata; not database rediscovery, authentication or atomic peer reservation')


def board(data,node,prepare_version=0):
    checks={k:False for k in ('declared_media_scope','actual_query','source_identity','selected_binding','configured_readback','normal_exit','clean_window','preconfigure_revalidation')}
    result=dict(checks=checks,handoff_observation_pass=False,full_acceptance=False)
    try:
        if node not in (1,2):raise ValueError('application node required')
        build=one(data,'PEER_SESSION_BUILD');q=one(data,'PEER_DISCOVERY');status=one(data,'PEER_QUERY_STATUS')
        fmt=one(data,'PEER_FORMAT');ranges=one(data,'PEER_RANGES');selected=one(data,'PEER_SELECTION')
        ready=one(data,'PEER_DISCOVERY_READY');binding=one(data,'PEER_SESSION_BIND');local=one(data,'PCM_CONFIG_BIND')
        media=one(data,'PEER_MEDIA');summary=one(data,'PEER_VERIFY');rows=records(data,'PEER_AP_VERIFY')
        retired=one(data,'PEER_CACHE_RETIRED');end=one(data,'END');bound=one(data,'BOUND');props=records(data,'PEER_PROPERTY')
        checks['declared_media_scope']=build==dict(version=1,scope='selected-peer-formal-PCM',irq=0) and not records(data,'PEER_DISCOVERY_BUILD')
        generation=q['generation'];revision=q['revision'];choices,reads,used=endpoints(props,ranges,generation)
        expected_fmt=dict(generation=generation,rate=16000,interval=10000,sdu=320,bits=16,channels=1,signed=1,little_endian=1,stream=1,irq=0)
        checks['actual_query']=(q['version']==q['retired']==1 and 0<generation<2**32 and 0<revision<2**32 and
            q['phase']==5 and q['directions']==3 and q['fault']==q['overflow']==q['stale']==q['irq']==0 and
            len(props)==q['properties']<=32 and reads==q['reads'] and used==q['bytes']<=1024 and fmt==expected_fmt and
            all(x.get('generation')==generation and x.get('irq')==0 for x in (status,fmt,ranges,selected,ready,binding,local,media,retired)) and
            selected['revision']==ready['revision']==binding['revision']==revision and
            status['pending_handle']==status['last_api']==status['read_status']==0 and
            status['discovery_status'] in (0,11,0x80006100,0x8000610b) and
            0<=q['begin_us']<=q['finished_us']<2**64 and q['finished_us']-q['begin_us']<5000000 and
            0<ranges['control_first']<ranges['control_last']<65536 and 0<ranges['capability_first']<ranges['capability_last']<65536 and
            (ranges['control_last']<ranges['capability_first'] or ranges['capability_last']<ranges['control_first']))
        raw=bytes.fromhex(media['value'])
        checks['source_identity']=(media['version']==1 and media['uuid']==0x106f and media['status']==0 and
            media['length']==media['sampled']==len(raw)==1 and 0<media['media']<256 and raw[0]==media['media']==local['peer_media'] and
            0<media['first']<media['handle']<=media['last']<65536 and
            all(media['last']<ranges[a] or media['first']>ranges[b] for a,b in (('control_first','control_last'),('capability_first','capability_last'))) and
            q['begin_us']<=media['request_us']<=media['verified_us']<=q['finished_us'])
        checks['selected_binding']=(binding['scope']=='binding-not-configuration' and local['local_media'] in range(1,256) and
            binding['peer_media']==media['media'] and binding['rate']==16000 and binding['period']==10000 and binding['sdu']==320 and
            all(selected[name+'_'+field]==value for name,direction in (('tx',1),('rx',2)) for field,value in choices[direction].items() if field!='group_handle') and
            all(binding[name+'_'+field]==choices[direction][field] for name,direction in (('tx',1),('rx',2)) for field in ('ap','group','handle')) and
            ready['tx_ap']==choices[1]['ap'] and ready['rx_ap']==choices[2]['ap'])
        calls=[x for x in records(data,'SERVICE_REMOTE_CALL') if x['opcode']==1]
        replies=[x for x in records(data,'SERVICE_REMOTE_REPLY') if x['opcode']==1]
        if node==1:
            if not (0<summary['generation']<2**32 and 0<summary['token']<2**32):raise ValueError('readback operation identity')
            if len(calls)!=1 or len(replies)!=1 or calls[0]['irq'] or replies[0]['irq'] or calls[0]['handle']!=replies[0]['handle'] or calls[0]['handle']!=local['peer_method']:
                raise ValueError('one actual client CONFIGURE/response required')
            request(bytes.fromhex(calls[0]['value']),choices,media['media'],local['local_media'])
            if bytes.fromhex(replies[0]['value'])!=bytes([1,2,choices[2]['ap'],0,choices[1]['ap'],0]):raise ValueError('response identity/result')
            if summary['used']!=2 or len(rows)!=2 or summary['done']!=1 or summary['step']!=2:raise ValueError('both actual AP reads required')
            for index,(r,direction,source) in enumerate(zip(rows,(2,1),(media['media'],local['local_media']))):
                if r['version']!=1 or r['parent']!=generation or r['index']!=index or r['direction']!=index or r['generation']!=summary['generation'] or r['token']!=summary['token'] or r['status'] or r['result'] or r['irq'] or r['handle']!=choices[direction]['handle']:
                    raise ValueError('AP readback owner/status')
                value=bytes.fromhex(r['value'])
                if len(value)!=r['length'] or not q['finished_us']<=summary['begin_us']<=r['request_us']<=r['verified_us']<summary['deadline_us'] or summary['deadline_us']-summary['begin_us']!=1000000:
                    raise ValueError('AP readback length/time')
                ap_value(value,choices[direction],source)
        elif calls or replies or rows or any(summary[k] for k in ('used','done','step','generation','token','begin_us','deadline_us')):
            raise ValueError('server role must not invent a remote configuring transaction')
        checks['configured_readback']=summary['version']==1 and summary['parent']==generation and summary['overflow']==summary['irq']==0
        prepared=preparation(data,node,prepare_version,q,props,ranges,choices,media,summary)
        result['preparation']=prepared;checks['preconfigure_revalidation']=prepared['observation_pass']
        connections=records(data,'CONNECTION')
        checks['normal_exit']=(len(connections)==2 and connections[0]['state']==1 and connections[1]['state']==2 and
            connections[0]['id']==connections[1]['id']==ranges['conn']==retired['conn'] and retired['lcid']==ranges['lcid'] and
            bound['lcid']==ranges['lcid'] and bound['generation']==generation and
            end['scope']=='pcm-control' and end['bound']==end['native_disconnect']==1 and end['detach_failed']==0 and
            data.find(b'PEER_SESSION_BIND ')<data.find(b'CONNECTION id='+str(ranges['conn']).encode()+b' state=2 ')<
            data.find(b'PEER_DISCOVERY version=1 ')<data.find(b'PEER_MEDIA ')<data.find(b'PEER_CACHE_RETIRED ')<data.find(b'[AUDIOCTRL] END ') and
            (not rows or data.rfind(b'[AUDIOCTRL] PEER_AP_VERIFY ')<data.find(b'PEER_CACHE_RETIRED ')))
        checks['clean_window']=not any(x in data for x in (b'[AUDIOCTRL] FAIL ',b'APP|exception:',b'SP error!',b'RETIRED_REPORT_UNAVAILABLE '))
        result.update(query=q,media=media,binding=binding,local=local,verification=summary,readbacks=rows,independently_selected=choices)
    except (ValueError,KeyError,TypeError,OverflowError) as error:result['error']=str(error)
    result['handoff_observation_pass']=all(checks.values());return result


def campaign(path):
    path=Path(path);meta=json.loads((path/'campaign.json').read_text());boards={};inputs={};proofs={}
    for sn,e in meta['expected_boards'].items():
        manifest=Path(e['build'])/'manifest.json';m=json.loads(manifest.read_text())
        if not all(type(x.get('peer_session_version')) is int and x['peer_session_version']==1 and
            x.get('pcm_session_audit') is True and x.get('service_channel_audit') is True and x.get('peer_discovery_only') is False for x in (e,m)):
            raise ValueError('typed formal selected-peer PCM build required')
        if not verify(manifest,'build')['pass'] or type(e.get('node')) is not int or e['node'] not in (1,2) or m.get('control_node')!=e['node'] or e.get('image_sha256')!=m['files']['ws63-audio-sign.bin']['sha256']:
            raise ValueError('verified build/node/image identity required')
        data,proof=campaign_boot_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1)
        if proof.pop('has_failure_or_exception'):raise ValueError('failure/exception in reset window')
        pv=e.get('peer_prepare_version',0)
        if type(pv) is not int or pv not in (0,1) or type(m.get('peer_prepare_version',0)) is not int or m.get('peer_prepare_version',0)!=pv:
            raise ValueError('matching typed preparation build/capture version required')
        boards[sn]=board(data,e['node'],pv);proofs[sn]=proof
        inputs[sn]=dict(raw_sha256=proof['uart_sha256'],selected_sha256=proof['selected_sha256'],manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
    if len({e.get('peer_prepare_version',0) for e in meta['expected_boards'].values()})!=1:
        raise ValueError('paired preparation versions required')
    by_node={e['node']:boards[sn] for sn,e in meta['expected_boards'].items()}
    paired=(set(by_node)=={1,2} and all(x['handoff_observation_pass'] for x in boards.values()) and
        by_node[1]['media']['media']==by_node[2]['local']['local_media'] and by_node[2]['media']['media']==by_node[1]['local']['local_media'])
    return dict(scope=__doc__,observer_version=1,boards=boards,inputs=inputs,selection=proofs,handoff_observation_pass=paired,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);a=p.parse_args()
    try:r=campaign(a.capture)
    except (OSError,ValueError,KeyError,TypeError) as error:r=dict(error=str(error),handoff_observation_pass=False,full_acceptance=False)
    print(json.dumps(r,indent=2));return 0 if r['handoff_observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
