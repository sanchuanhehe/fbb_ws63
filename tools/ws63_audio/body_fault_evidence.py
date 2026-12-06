#!/usr/bin/env python3
"""Read-only standard BODY peer-reset retirement; never PCM quality/recovery acceptance."""
import argparse
import hashlib
import json
import re
import struct
import zlib
from pathlib import Path

from pcm_profile import periodic_body_capture_profile,body_restart_policy
from secure_pcm_evidence import _row,campaign_boot_epoch,fault_source_observation


def capture_profile(expected, version=1):
    """Keep normal BODY admission; only the existing reset stimulus is added."""
    profile=periodic_body_capture_profile(expected)
    if type(version) is not int or version not in (1,2):
        raise ValueError('unknown periodic BODY fault capture revision')
    duration_version,duration_ms=(2,1000) if version==1 else (4,30000)
    for b in expected.values():
        if (body_restart_policy(b)!=1 or b.get('pcm_service_duration_version')!=duration_version or b.get('pcm_duration_ms')!=duration_ms or
            b.get('pcm_recovery_experiment') is not False or
            b.get('pcm_rx_identity_diag_version')!=2 or type(b.get('pcm_rx_identity_diag_version')) is not int or
            b.get('pcm_tx_checked_copy_experiment') is not True):
            raise ValueError('BODY fault capture requires diagnostic2 checked-copy retained profile; automatic recovery remains closed')
        v=b.get('pcm_body_fault_callbacks_version',0)
        if type(v) is not int or v not in (0,1) or (version==2 and v!=1):
            raise ValueError('fault callback revision required by the selected fault capture')
    if len({b.get('pcm_body_fault_callbacks_version',0) for b in expected.values()})!=1:
        raise ValueError('matching BODY fault callback revisions required')
    return profile


def callback_samples(data,source,node):
    """Independent320B ramp CRC from immutable formal callback metadata only."""
    q=_row(data,'FAULT_CALLBACK_SCOPE','version parent session node samples capacity captured_us irq','PCM')
    end=_row(data,'END','node received bad duplicate irq','PCM')
    rows=re.findall(rb'^\[AUDIOPCM\] FAULT_CALLBACK_SAMPLE version=1 parent=(\d+) session=(\d+) slot=(\d+) generation=(\d+) seq=(\d+) frame=(\d+) bytes=(\d+) crc=([0-9a-f]{8}) capture_us=(\d+) irq=0\r?$',data,re.M)
    s=source.get('record') or {};checks=dict(scope=False,records=False,CRC=False)
    checks['scope']=bool(q and q['version']==1 and q['node']==node and node in (1,2) and q['capacity']==q['samples']==4 and
        q['irq']==0 and end and end['node']==node and end['received']>=4 and end['bad']==end['duplicate']==end['irq']==0 and
        source.get('observation_pass') is True and q['parent']==s.get('parent') and
        q['session']==s.get('session') and q['captured_us']==s.get('captured_us'))
    checks['records']=len(rows)==data.count(b'[AUDIOPCM] FAULT_CALLBACK_SAMPLE ')==4
    values=[];good=checks['scope'] and checks['records']
    for row in rows:
        p,session,slot,g,seq,frame,n=(int(x) for x in row[:7]);crc=int(row[7],16);t=int(row[8])
        valid=bool(q and p==q['parent'] and session==q['session'] and slot==len(values) and g==s.get('generation') and
            0<g<2**32 and 0<=seq<65536 and 0<=frame<65536 and n==320 and 0<t<=q['captured_us'])
        base=(0x8002 if node==1 else 0x1001)+(g-1)*4
        pcm=struct.pack('<160H',*((base+frame*160+i)&65535 for i in range(160)))
        good &= valid and zlib.crc32(pcm)==crc
        values.append(dict(slot=slot,generation=g,seq=seq,frame=frame,bytes=n,crc=crc,captured_us=t))
    checks['records'] &= (len({v['frame'] for v in values})==len(values) and
        [v['captured_us'] for v in values]==sorted(v['captured_us'] for v in values))
    checks['CRC']=bool(good)
    return dict(checks=checks,observation_pass=all(checks.values()),scope=q,records=values,
        full_acceptance=False,RF_proven=False,calibrated_E2E_proven=False)


def retirement(data):
    """Exact survivor owner and safe resource retirement, not air outcomes."""
    names={
        'end':('END','node fault submitted received consumed bad duplicate irq','PCM'),
        'native':('SERVICE_CHANNEL_FAULT_RETIRED','generation epoch fault native_fault owner_fault state native_retired native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive irq','CTRL'),
        'control':('FAULT_CONTROL_RETIRED','generation irq','CTRL'),
        'pools':('REARM_POOLS','parent tx_used rx_used credits native_rx txpd buffers queued inflight completed irq','PCM'),
        'rearm':('REARM_RETIRED','parent session fault tx_used rx_used credits core_generation irq','PCM'),
        'tx':('TX_LEDGER','generation valid submitted programmed returned collected free queued inflight done irq','PCM'),
        'private':('PARENT_MATERIAL_RETIRED','generation fault cleared irq','CTRL'),
        'auth':('PARENT_AUTH_RETIRED','generation fault notification_error irq','CTRL')}
    r={name:_row(data,*args) for name,args in names.items()}
    source=fault_source_observation(data,10000)
    checks=dict(complete=all(q is not None for q in r.values()),same_owner=False,
        fault_preserved=False,native_retired=False,public_retired=False,credit_accounted=False,
        material_cleared=False,retirement_order=False,source_closed=source['observation_pass'],
        no_automatic_restart=b'[AUDIOCTRL] RECOVERY_BEGIN ' not in data,
        no_exception=not any(x in data for x in (b'APP|exception:',b'Load access fault')))
    if checks['complete']:
        n,c,p,a,t,m,h,e=(r[k] for k in ('native','control','pools','rearm','tx','private','auth','end'))
        g=n['generation'];checks['same_owner']=0<g<2**32 and all(q[k]==g for q,k in ((c,'generation'),(p,'parent'),(a,'parent'),(t,'generation'),(m,'generation'),(h,'generation')))
        checks['fault_preserved']=n['state']==6 and n['epoch']>0 and min(n[k] for k in ('fault','native_fault','owner_fault'))<0 and e['fault']==a['fault']<0 and e['irq']==0 and c.get('state')=='faulted'
        checks['native_retired']=n['native_retired']==1 and all(n[k]==0 for k in 'native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive irq'.split())
        checks['public_retired']=p['credits']==a['credits']==2 and all(p[k]==0 for k in 'tx_used rx_used native_rx txpd buffers queued inflight completed irq'.split()) and a['tx_used']==a['rx_used']==a['irq']==0 and a.get('state')=='parked'
        checks['credit_accounted']=t['valid']==1 and t['submitted']==t['collected'] and t['programmed']==t['returned'] and t['free']==2 and t['queued']==t['inflight']==t['done']==t['irq']==0
        checks['material_cleared']=m['cleared']==1 and m['fault']<0 and h['fault']<0 and m['irq']==h['irq']==h['notification_error']==c['irq']==0
        tags=(b'SERVICE_CHANNEL_FAULT_RETIRED ',b'FAULT_CONTROL_RETIRED ',b'REARM_POOLS ',b'REARM_RETIRED ',b'PARENT_AUTH_RETIRED ',b'FAULT_SOURCE_RUN ')
        positions=[data.find(x) for x in tags];checks['retirement_order']=all(p>=0 for p in positions) and positions==sorted(set(positions))
    return dict(checks=checks,observation_pass=all(checks.values()),records=r,source=source,
        full_acceptance=False,automatic_recovery_proven=False,whole_Controller_fence_proven=False)


def campaign(folder):
    from control_campaign import current_boot,both_streaming,both_native_ready
    folder=Path(folder);path=folder/'campaign.json';m=json.loads(path.read_text());expected=m['expected_boards']
    version=m.get('periodic_body_fault_capture_version')
    if (type(version) is not int or version not in (1,2) or
        type(m.get('periodic_body_capture_version')) is not int or m['periodic_body_capture_version']!=1):
        raise ValueError('explicit periodic BODY fault capture required')
    capture_profile(expected,version)
    f=m.get('fault_injection',{});target=f.get('serial');survivor=next((x for x in expected if x!=target),None)
    checks=dict(executed=f.get('executed') is True and type(f.get('exit')) is int and f['exit']==0,
        authorized_target=target in expected and f.get('target_node')==expected.get(target,{}).get('node'),
        bounded_delay=type(f.get('after_stream_ms')) is int and 50<=f['after_stream_ms']<=1000,
        fresh_trigger=False,build_identity=False,retirement=False)
    prefix={};inputs={};build_ok=True
    for sn,b in expected.items():
        raw=(folder/(sn+'.uart.bin')).read_bytes();inputs[sn]=hashlib.sha256(raw).hexdigest()
        build=Path(b['build']);blob=(build/'manifest.json').read_bytes();metadata=json.loads(blob)
        from pcm_profile import _same_policy
        from verify_evidence import verify
        copied={k:v for k,v in b.items() if k in metadata}
        build_ok &= verify(build/'manifest.json','build')['pass'] and _same_policy(copied,{k:metadata[k] for k in copied}) and hashlib.sha256(blob).hexdigest()==b.get('build_manifest_sha256') and metadata.get('control_node')==b['node'] and b['image_sha256']==metadata['files']['ws63-audio-sign.bin']['sha256'] and hashlib.sha256((build/'ws63-audio-sign.bin').read_bytes()).hexdigest()==b['image_sha256']
        offset=f.get('uart_offsets',{}).get(sn);initial=m.get('reset_offsets',{}).get(sn)
        if type(offset) is int and type(initial) is int and 0<=initial<offset<=len(raw):prefix[sn]=current_boot(raw[:offset],initial,True)
    ready_mode=f.get('trigger_version')==3 and type(f.get('trigger_version')) is int and f.get('trigger_mode')=='paired-native-ready'
    start_mode=f.get('trigger_version')==2 and type(f.get('trigger_version')) is int and 'trigger_mode' not in f
    if version==2 and not ready_mode:
        raise ValueError('sustained BODY fault capture requires paired native READY')
    checks['fresh_trigger']=len(prefix)==2 and (ready_mode and both_native_ready(prefix) or start_mode and both_streaming(prefix))
    checks['build_identity']=bool(build_ok)
    result=None;selection=None;samples=None;map_fault=None;epoch_error=None
    if survivor and survivor in expected:
        try:
            data,selection=campaign_boot_epoch(folder/(survivor+'.uart.bin'),path,expected[survivor]['node']-1)
        except ValueError as error:
            if version==1:raise
            epoch_error=str(error)
        else:
            result=retirement(data);checks['retirement']=result['observation_pass']
            checks['survivor_node']=bool(result['records']['end'] and result['records']['end']['node']==expected[survivor]['node'])
            samples=callback_samples(data,result['source'],expected[survivor]['node'])
            if version==2:
                from channel_map_evidence import fault_board
                map_fault=fault_board(data,expected[survivor]).get('event_map_rejection')
    media=bool(result and result['source']['source_exercised'] and result['records']['end'] and
        result['records']['end']['received']>0 and result['records']['end']['bad']==result['records']['end']['duplicate']==result['records']['end']['irq']==0)
    return dict(scope='explicit standard BODY peer-reset survivor retirement; not normal PCM/automatic secure recovery/RF/M0-M5 acceptance',
        checks=checks,fault_retirement_observed=all(checks.values()),survivor=survivor,target=target,
        media_fault_retirement_observed=all(checks.values()) and media and bool(samples and samples['observation_pass']),
        formal_callback_samples=samples,media_exercised_in_failed_session=media,
        trigger_mode='paired-native-ready' if ready_mode else 'public-start' if start_mode else 'UNKNOWN',
        source_selection=selection,retirement=result,UART_sha256=inputs,**{'pass':False},
        **({'version':version,'event_map_rejection':map_fault,'survivor_epoch_error':epoch_error} if version==2 else {}),
        automatic_recovery_proven=False,formal_PCM_quality_proven=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);a=p.parse_args()
    r=campaign(a.capture);print(json.dumps(r,indent=2));return 0 if r['fault_retirement_observed'] else 1


if __name__=='__main__':raise SystemExit(main())
