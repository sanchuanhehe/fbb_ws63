#!/usr/bin/env python3
"""Explicit BODY-over-opaque witnesses; never standard-RF/M0-M5 acceptance.

Read-only. Reuses bounded native captures, reset provenance and actual formal
callback records. Does not repair bytes, select a nicer packet, or reset a board.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

from pcm_profile import _campaign_profile_common
from pcm_session_evidence import (native_layout_observation, native_tx_envelope_observation,
    native_rx_envelope_observation, tx_credit_checks,playout_wake_observation)
from secure_pcm_evidence import _row, campaign_boot_epoch, child_install_observation
from service_channel_evidence import native_channel_rows


def capture_profile(expected, *, pressure=False):
    """Exact selected secure baseline, before ANY device/capture access.

    The shared helper checks ordinary control/resource/security consistency;
    it does not turn this input into an ordinary transport or waive its gates.
    """
    if not isinstance(expected,dict) or len(expected)!=2:raise ValueError('two BODY capture builds required')
    ints={'pcm_body_transport_version':1,'pcm_body_observation_version':1,
        'pcm_tx_envelope_version':1,'pcm_rx_envelope_version':1,'pcm_period_us':10000,
        'pcm_sdu_bytes':320,'pcm_duration_ms':1000,'pcm_pool_capacity_bytes':640,
        'pcm_receive_cache_ms':60,'parent_timeout_ms':5000,'iob_open_lead_events':20}
    yes=('pcm_session_audit','service_channel_audit','service_db_audit','service_properties_audit',
         'service_config_audit','pcm_secure_experiment','parent_fresh_pair_experiment','pcm_layout_capture_experiment')
    no=('pcm_service_timing_experiment','pcm_1440_session_experiment','pcm_psk4m_experiment',
        'pcm_restart_experiment','pcm_reconfigure_experiment','pcm_recovery_experiment','hci_fragment_probe')
    for b in expected.values():
        v=b.get('pcm_tx_pressure_version',0) if isinstance(b,dict) else None
        if type(v) is not int or v!=int(pressure):raise ValueError('explicit matching TX pressure capture required')
        if (not isinstance(b,dict) or b.get('pcm_startup')!='ready-gate' or
            any(type(b.get(k)) is not int or b[k]!=v for k,v in ints.items()) or
            any(b.get(k) is not True for k in yes) or any(b.get(k,False) is not False for k in no)):
            raise ValueError('explicit version1 secure320/10ms/1000ms paired BODY/envelope capture required')
    if any(type(b.get('node')) is not int for b in expected.values()) or sorted(b['node'] for b in expected.values())!=[1,2]:
        raise ValueError('distinct typed node1/2 required')
    return _campaign_profile_common(expected)


def _pattern(node,frame):
    base=0x1001 if node==1 else 0x8002
    return struct.pack('<160H',*((base+160*frame+i)&65535 for i in range(160)))


def decode_body(raw,source_node):
    """Independent selected one-PDU periodic BODY, not a native auto-detector.

    N excludes adaptation fields/MIC/CRC. One SDU/group means ordinal0.
    Header mode, segment, reserved bits and all320 business bytes are checked.
    """
    if type(source_node) is not int or source_node not in (1,2) or len(raw)!=323:raise ValueError('selected BODY extent required')
    n=(raw[0]>>3)|((raw[1]&63)<<5)
    if raw[0]&7 or raw[1]&192 or raw[2]!=0 or n!=320:raise ValueError('invalid complete periodic segment/N/ordinal')
    base=0x1001 if source_node==1 else 0x8002
    difference=(int.from_bytes(raw[3:5],'little')-base)&65535
    if difference%32:raise ValueError('business PCM origin is invalid')
    frame=(difference//32*1229)%2048  # inverse5 modulo2048, not an SDU number
    if raw[3:]!=_pattern(source_node,frame):raise ValueError('business PCM content mismatch')
    return dict(frame=frame,ordinal=0,segment=0,data_bytes=n,body_bytes=323,
        business_crc32=f'{zlib.crc32(raw[3:]):08x}',body_sha256=hashlib.sha256(raw).hexdigest())


def formal_observation(data,node):
    """Formal app counters + independent sampled content, separate from RF/TX."""
    end=_row(data,'END','node fault submitted skipped rejected received bad duplicate sent tx_error consumed zero irq','PCM')
    stats=_row(data,'STATS','rx_bytes tx_used rx_used credits verified unverified','PCM')
    run=_row(data,'SOURCE_RUN','version parent generation generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors irq','PCM')
    periodic=_row(data,'RX_PERIODIC_TOTAL','epochs active accepted delivered duplicates stale invalid expired overflow cancelled high used irq','PCM')
    pattern=rb'^\[AUDIOPCM\] SAMPLE seq=(\d+) frame=(\d+) bytes=320 crc=([0-9a-f]{8}) quality=0 capture_us=(\d+) generation=(\d+) irq=0\r?$'
    samples=[dict(sequence=int(m[1]),frame=int(m[2]),crc32=m[3].decode(),capture_us=int(m[4]),generation=int(m[5])) for m in re.finditer(pattern,data,re.M)]
    events=[tuple(map(int,r)) for r in re.findall(rb'^\[AUDIOPCM\] EVENT type=(\d+) op=(\d+) result=(-?\d+) state=(\d+) sync=(\d+) generation=(\d+) irq=0\r?$',data,re.M)]
    checks=dict(single_records=all(v is not None for v in (end,stats,run,periodic)),
        formal_counters=False,independent_callback_crc=False,public_pools_clear=False,
        periodic_delivery_accounting=False,source_actual_times=False)
    checks['normal_public_lifecycle']=(len(events)==data.count(b'[AUDIOPCM] EVENT ') and
        all(e[0] in (0,2) and e[2]==0 for e in events) and
        [(e[1],e[3],e[5]) for e in events if e[0]==0]==[(0,1,1),(1,2,1),(2,3,1),(3,4,1),(4,3,2),(5,0,3)])
    if all(v is not None for v in (end,stats,run,periodic)):
        checks['formal_counters']=(all(0<=end[k]<2**32 for k in 'node submitted skipped rejected received bad duplicate sent tx_error consumed zero irq'.split()) and
            end['node']==node and end['fault']==end['bad']==end['duplicate']==end['irq']==0 and
            0<end['received']<=2**32-1 and 0<end['consumed']<=end['received'] and
            end['sent']+end['tx_error']==end['submitted'] and stats['rx_bytes']==320*end['received'])
        checks['public_pools_clear']=(stats['tx_used']==stats['rx_used']==0 and stats['credits']==2 and
            stats['verified']==0 and stats['unverified']==end['consumed'])
        checks['periodic_delivery_accounting']=(all(0<=v<2**64 for v in periodic.values() if type(v) is int) and
            periodic['delivered']==end['received'] and periodic['used']==periodic['active']==periodic['irq']==0)
        checks['source_actual_times']=(run['version']==1 and run['parent']>0 and run['generation']==1 and run['generated']>0 and
            0<=run['first_index']<=run['last_index']<2048 and 0<run['first_us']<=run['last_us']<=run['stop_observed_us']<2**64 and
            run['stop_kind']>0 and run['clock_errors']==run['irq']==0)
    checks['independent_callback_crc']=(len(samples)==data.count(b'[AUDIOPCM] SAMPLE ')==4 and
        len({s['sequence'] for s in samples})==len({s['frame'] for s in samples})==4 and all(
            s['sequence']<65536 and s['frame']<2048 and s['generation']==1 and s['capture_us']>0 and
            s['crc32']==f'{zlib.crc32(_pattern(3-node,s["frame"])):08x}' for s in samples))
    return dict(checks=checks,observation_pass=all(checks.values()),counts=end,stats=stats,samples=samples,periodic=periodic,
        source_run=run,source_actual_completion_span_us=(run['last_us']-run['first_us'] if checks['source_actual_times'] else None),
        legacy_pcm_tx_success_gate=bool(end and end['tx_error']==0),full_acceptance=False,
        scope='formal callback/content and local sink counts only; source first-to-last completion is not the observation window or calibrated E2E')


def board_observation(data,node):
    matches=list(re.finditer(rb'^\[AUDIOCTRL\] BODY_TRANSPORT version=1 parent=(\d+) epoch=(\d+) role=([01]) business=320 body=323 mic=4 native=opaque source=software-body-only RF_unique_head=unknown timing=local irq=0\r?$',data,re.M))
    scope=dict(zip(('parent','epoch','role'),map(int,matches[0].groups()))) if len(matches)==1 else None
    layout=native_layout_observation(data,node)
    tx=native_tx_envelope_observation(data,node,1);rx=native_rx_envelope_observation(data,node,1)
    formal=formal_observation(data,node);credit=tx_credit_checks(data)
    child=child_install_observation(data,scope['role']) if scope else None
    _,ready,retired,closed=native_channel_rows(data)
    checks=dict(explicit_scope=bool(scope and len(matches)==data.count(b'[AUDIOCTRL] BODY_TRANSPORT ')==1),
        exact_layout=layout['complete'] and {r['kind'] for r in layout['records']}=={0,1} and
            all(r['length']==323 and r['raw']==327 for r in layout['records']),
        final_tx_and_sed=tx['observation_pass'],first_rx_before_free=rx['observation_pass'],
        owner_identity=False,declared_wire_geometry=False,standard_body_fields_and_content=False,same_rx_formal_sample=False,
        formal_delivery=formal['observation_pass'],native_retirement=credit['pass'],
        normal_child=bool(child and child['observation_pass']),
        normal_channel_retirement=len(retired)==len(closed)==1,
        no_fault=not any(v in data for v in (b'[AUDIOCTRL] FAIL ',b'APP|exception:',b'SP error!',b'[AUDIOPCM] TRACE_FAULT ')))
    decoded={};errors={}
    for row in layout['records']:
        try:
            raw=bytes.fromhex(row['bytes_hex'])[:row['length']]
            decoded[str(row['kind'])]=dict(decode_body(raw,node if row['kind']==0 else 3-node),
                counter=row['counter'],generation=row['generation'],epoch=row['epoch'],ticket=row['ticket'])
        except ValueError as e:errors[str(row['kind'])]=str(e)
    checks['standard_body_fields_and_content']=set(decoded)=={'0','1'} and not errors
    if scope and tx.get('owner') and rx.get('owner') and len(ready)==1:
        a,b=tx['owner'],rx['owner']
        checks['owner_identity']=(scope['parent']==a['generation']==b['generation']==1 and
            scope['epoch']==b['epoch']==1 and scope['role']==a['role']==b['role']==int(ready[0][1]) and
            a['source_generation']==1 and child and child['records']['child'] and
            child['records']['child']['generation']==scope['parent'] and child['records']['child']['epoch']==scope['epoch'] and
            child['records']['child']['iob']==a['handle']==b['handle'] and
            a['length']==b['length']==323 and b['raw']==327 and tx.get('memory',{}).get('offset',1)%4==0)
        wire=bytes.fromhex(ready[0][4].decode());bits=int.from_bytes(wire,'little')
        field=lambda offset,width:(bits>>offset)&((1<<width)-1)
        checks['declared_wire_geometry']=(bool(child and child['records']['child']) and
            field(176,24)==field(200,24)==child['records']['child']['id'] and
            wire[:2]==b'\x01\x01' and field(48,16)==80 and
            field(173,1)==1 and field(174,2)==0 and all(field(o,w)==v for o,w,v in
            ((240,12,320),(252,12,320),(264,20,10000),(284,20,10000),(304,11,327),(315,11,327),
             (344,4,1),(348,4,1),(416,8,1),(424,8,1),(120,24,0),(144,24,0))))
    if '1' in decoded:
        r=decoded['1'];checks['same_rx_formal_sample']=any(s['frame']==r['frame'] and s['sequence']==r['counter']%65536 and
            s['crc32']==r['business_crc32'] for s in formal['samples'])
    return dict(checks=checks,observation_pass=all(checks.values()),scope_record=scope,decoded=decoded,decode_errors=errors,
        formal=formal,credit=credit,tx_envelope=tx,rx_envelope=rx,child=child,
        wire=ready[0][4].decode() if len(ready)==1 else None,
        header_owner_proven=False,standard_RF_proven=False,full_acceptance=False)


def analyze_capture(folder):
    folder=Path(folder);manifest=json.loads((folder/'campaign.json').read_text());expected=manifest['expected_boards']
    version=manifest.get('body_transport_capture_version')
    if type(version) is not int or version!=1:raise ValueError('explicit BODY capture version1 required')
    pressure=manifest.get('tx_pressure_capture_version',0)
    if type(pressure) is not int or pressure not in (0,1):raise ValueError('typed pressure capture version required')
    capture_profile(expected,pressure=bool(pressure))
    boards={}
    for serial,b in expected.items():
        try:
            data,provenance=campaign_boot_epoch(folder/(serial+'.uart.bin'),folder/'campaign.json',b['node']-1)
            if not pressure and b'[AUDIOPCM] TX_PRESSURE' in data:
                raise ValueError('unexpected TX pressure records in ordinary BODY capture')
            boards[serial]=dict(board_observation(data,b['node']),node=b['node'],provenance=provenance)
            wake=playout_wake_observation(data,b.get('pcm_playout_wake_version',0))
            boards[serial]['playout_wake']=wake
            boards[serial]['checks']['playout_wake_contract']=wake['observation_pass']
            boards[serial]['observation_pass'] &= wake['observation_pass']
            if pressure:
                from tx_pressure_evidence import observation
                boards[serial]['tx_pressure']=observation(data)
        except (ValueError,KeyError,OSError) as error:
            boards[serial]=dict(node=b['node'],observation_pass=False,error=str(error),full_acceptance=False)
    by_node={b['node']:b for b in boards.values()};pairs=[]
    for source,target in ((1,2),(2,1)):
        a,b=by_node[source],by_node[target];tx=a.get('decoded',{}).get('0');rx=b.get('decoded',{}).get('1')
        # Immutable first captures only. A missing first packet never selects a
        # later prettier witness. No subtraction of these boards' clocks.
        match=bool(tx and rx and tx['counter']==rx['counter'] and tx['frame']==rx['frame'] and
            tx['body_sha256']==rx['body_sha256'] and a.get('wire') and a['wire']==b.get('wire'))
        src=a.get('formal',{});dst=b.get('formal',{});run=src.get('source_run');counts=src.get('counts');received=dst.get('counts')
        accounting=bool(run and counts and received and 0<received['received']<=counts['submitted'] and rx and
            run['first_index']<=rx['frame']<=run['last_index'])
        pairs.append(dict(source_node=source,target_node=target,same_first_packet_witness=match,
            peer_source_accounting=accounting,
            source_first=tx,target_first=rx))
    return dict(scope='version1 standard BODY carried over native opaque input; bounded first-packet/formal-callback witnesses, not unique RF encapsulation or full PCM qualification',
        pass_scope='legacy aggregate remains unqualified; dedicated observations do not waive TX/status/timing/M0-M5 gates',
        transport_content_observed=all(b['observation_pass'] for b in boards.values()) and all(p['same_first_packet_witness'] and p['peer_source_accounting'] for p in pairs),
        tx_pressure_observed=all(b.get('tx_pressure',{}).get('observation_complete',False) for b in boards.values()) if pressure else None,
        boards=boards,directions=pairs,header_owner_proven=False,standard_RF_proven=False,full_acceptance=False,**{'pass':False})


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);a=p.parse_args()
    result=analyze_capture(a.run);print(json.dumps(result,indent=2))
    return 0 if result['transport_content_observed'] and result['tx_pressure_observed'] is not False else 1


if __name__=='__main__':raise SystemExit(main())
