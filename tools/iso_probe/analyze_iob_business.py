#!/usr/bin/env python3
"""Independently reconstruct full business frames from formal callback logs only."""
import argparse
import json
from pathlib import Path
import re
import statistics
import struct
import zlib

ROOT = next((parent for parent in Path(__file__).resolve().parents
             if (parent / "artifacts/ws63-iso").is_dir() and (parent / "tools/iso_probe").is_dir()),
            Path.cwd())
LENGTHS = [16,17,31,32,63,64,127,128,251,252,255,256,257,259,260,511,512,1023,1024,1527,1528,1531,1532]


def packet(seq, role, session, mode="length", fragment_chunk=480):
    sensor = mode not in ("length", "wide", "fragment")
    if mode == "fragment":
        fragment_count=(4096+fragment_chunk-1)//fragment_chunk
        record=(seq-1)//fragment_count+1;index=(seq-1)%fragment_count;offset=index*fragment_chunk
        content=bytes(((i*37)^(i>>3)^(record*19)^(role*0x55))&255 for i in range(4096))
        chunk=content[offset:offset+fragment_chunk];length=32+len(chunk)
        p=struct.pack("<2sBBHHI",b"IB",3,role,seq,length,session)
        p+=struct.pack("<HBBHHHHI",record,index,fragment_count,4096,offset,len(chunk),0,zlib.crc32(content))+chunk
        return p+struct.pack("<I",zlib.crc32(p))
    length = (92 if mode=="rtt" else 80) if sensor else LENGTHS[(seq-1) % len(LENGTHS)]
    p = bytearray(struct.pack('<2sBBHHI', b'IB', 4 if mode=='rtt' else 2 if sensor else 1, role, seq, length, session))
    state = 0x063b17a5 ^ seq ^ (role << 24)
    for index in range(length-16):
        state ^= (state << 13) & 0xffffffff
        state ^= state >> 17
        state ^= (state << 5) & 0xffffffff
        p.append(((index ^ seq ^ (role * 0x55)) if seq & 1 else (state >> 24)) & 255)
    if sensor:
        p = p[:12]
        for j in range(4):
            i = (seq-1)*4+j
            p.extend(struct.pack('<IHhhhhH', i*10000, i, 1950+i%101, i%201-100, (i*3)%201-100, 995+i%11, 4500+i%401))
    if mode=='rtt': p.extend(bytes(12))
    return bytes(p) + struct.pack('<I', zlib.crc32(p))


def fields(line):
    return {k: int(v) for k,v in re.findall(r'(\w+)=(-?\d+)',line)}


def distribution(values):
    values = sorted(values)
    return dict(count=len(values), min=values[0], median=statistics.median(values),
                p95=values[min(len(values)-1, int(len(values)*.95))], max=values[-1]) if values else None


def analyze(name, write=True):
    directory = ROOT / 'artifacts/ws63-iso' / name
    run = json.loads((directory/'result.json').read_text())
    output = {'source':name,'acceptance_source':'registered iob_rx_host application callback full bytes',
              'boards':{},'pass':False,'limitations':[
                  'Unencrypted local ABI IOB fixture; no standard IOB negotiation claim.',
                  'Delivery latency is local RX timestamp to application entry, with125us clock quantization; not one-way or round-trip latency.',
                  'Interarrival jitter uses successive RX timestamps on the same receiver; no clocks from different boards are subtracted.',
                  'Per-frame full UART logging limits offered load; not maximum radio throughput.',
                  'Application sequence gaps do not localize loss to RF: native TX expiry, radio loss and receiver backpressure must be distinguished from never-enqueued frames.',
                  'Canaries cover owned copied slots, unused tail and stack builder; they do not prove absence of every hardware memory fault.']}
    if 'master_anchor' not in run:
        output['error']=run.get('error','No session')
    else:
        for sn in ('23121301','23121305'):
            source=directory/f'{sn}.candidate.txt'
            if not source.exists():
                output['error']=f'Missing log {sn}'
                continue
            raw=source.read_text(errors='replace')
            config=re.search(r'APP_CONFIG [^\r\n]+',raw)
            fragment_config=re.search(r"BIZ_FRAG_CONFIG [^\r\n]+",raw)
            fragment_chunk=fields(fragment_config[0]).get("chunk",480) if fragment_config else 480
            if fragment_chunk not in (224,480): raise ValueError("Unexpected fragment capacity")
            fragment_count=(4096+fragment_chunk-1)//fragment_chunk
            intentional=[fragment_count+fragment_count//2+1,4*fragment_count-1,4*fragment_count] if run.get("business_mode")=="fragment" else []
            if fragment_config and fields(fragment_config[0]).get("stop_tail_only")==1:
                intentional=[fragment_count+fragment_count//2+1]+[seq for seq in range(3*fragment_count+1,4*fragment_count+1) if seq!=4*fragment_count-2]
            count=fields(config[0]).get('packets',0) if config else 0
            frames=[]; current=None
            for line in raw.splitlines():
                if '[ISO] BIZ_RX ' in line:
                    current=fields(line);current['bytes']=bytearray();current['chunks_valid']=True
                    frames.append(current)
                elif '[ISO] BIZ_DATA ' in line:
                    m=re.search(r'BIZ_DATA sequence=(\d+) offset=(\d+) hex=([0-9a-f]+)',line)
                    if current is None or not m:
                        continue
                    seq,offset=int(m[1]),int(m[2]);data=bytes.fromhex(m[3])
                    current['chunks_valid'] &= seq==current['sequence'] and offset==len(current['bytes'])
                    current['bytes'].extend(data)
            seen=set();last=0;duplicate=reorder=invalid=crc_errors=business=0
            verified_lengths=set();timestamps=[];delivery=[]
            for frame in frames:
                seq=frame.get('sequence',0);data=bytes(frame.pop('bytes'))
                expected=packet(seq,int(sn==run['master']),run['master_anchor'],run.get('business_mode','length'),fragment_chunk) if 1<=seq<=count else b''
                if run.get('business_mode')=='rtt' and expected and len(data)==92:
                    expected=expected[:76]+data[76:82]+b'\x00\x00'+data[84:88]
                    expected+=struct.pack('<I',zlib.crc32(expected))
                frame['wire_hex']=data.hex()
                frame['independent_crc_ok']=len(data)>=16 and zlib.crc32(data[:-4])==int.from_bytes(data[-4:],'little')
                crc_errors+=not frame['independent_crc_ok']
                frame['independent_valid']=bool(expected and data==expected and frame['chunks_valid'] and
                    frame['length']==len(data) and frame['valid']==frame['crc_ok']==1 and frame['irq']==0)
                if not frame['independent_valid']:
                    invalid+=1
                elif seq in seen:
                    duplicate+=1
                else:
                    reorder+=seq<last;last=max(last,seq);seen.add(seq)
                    business+=len(data)-16;verified_lengths.add(len(data))
                    timestamps.append(frame['coarse']*125+frame['fine'])
                    delivery.append(frame['delivery_us'])
            qmatch=re.search(r'APP_QUEUE [^\r\n]+',raw);q=fields(qmatch[0]) if qmatch else {}
            pmatch=re.search(r'IOB_POOL buffers_before=(\d+) after=(\d+) descriptors_before=(\d+) after=(\d+)',raw)
            pool=list(map(int,pmatch.groups())) if pmatch else []
            guards=re.search(r'APP_GUARDS errors=(\d+)',raw)
            rejects=[fields(line) for line in re.findall(r'BIZ_REJECT [^\r\n]+',raw)]
            capacity=re.search(r'BIZ_CAP [^\r\n]+',raw)
            sync=re.search(r'APP_SYNC [^\r\n]+',raw)
            end=re.search(r'APP_SHARED_END [^\r\n]+',raw);end=fields(end[0]) if end else {}
            lifecycle=bool(q and q.get('detach')==q.get('malformed')==q.get('irq')==q.get('used')==q.get('attached')==0 and
                q.get('queued')==q.get('delivered')==len(frames) and q.get('accepted')==q.get('queued')+q.get('overflow') and
                pool and pool[0]==pool[1] and pool[2]==pool[3] and 'END reset_required=0' in raw and
                'IOB_CANDIDATE released=1 kind=0' in raw)
            rejected=bool(len(rejects)==4 and all(r['result']==-5 and r['buffers_before']==r['after'] for r in rejects))
            guard_ok=bool(guards and int(guards[1])==0)
            gaps=[(b-a)%(2**30*125) for a,b in zip(timestamps,timestamps[1:])]
            jitter=[abs(b-a) for a,b in zip(gaps,gaps[1:])]
            duration=end.get('duration_ms',0)/1000
            pair_anchor=re.search(r'PAIR role=\d+ master_anchor=\d+ local_anchor=(\d+)',raw)
            actual_duration=((end['local_now']-int(pair_anchor[1]))%(2**30))/8000 if pair_anchor and 'local_now' in end else duration
            fragment_end=re.search(r'BIZ_FRAGMENT_END elapsed_ticks=(\d+)',raw)
            if fragment_end: duration=actual_duration=int(fragment_end[1])/8000
            reassembly=re.search(r'BIZ_REASSEMBLY [^\r\n]+',raw)
            reassembly=fields(reassembly[0]) if reassembly else {}
            releases=[fields(line) for line in re.findall(r'BIZ_FRAGMENT_RELEASE [^\r\n]+',raw)]
            record_callbacks=[]
            for m in re.finditer(r'BIZ_RECORD record=(\d+) length=(\d+) crc=([0-9a-f]+) valid=(\d+) irq=(\d+)',raw):
                record,length,crc,valid,irq=int(m[1]),int(m[2]),int(m[3],16),int(m[4]),int(m[5])
                chunks=[]
                for frame in frames:
                    data=bytes.fromhex(frame['wire_hex'])
                    if frame['independent_valid'] and len(data)>=32 and int.from_bytes(data[12:14],'little')==record:
                        chunks.append((data[14],data[28:-4]))
                chunks.sort()
                content=b''.join(chunk for _,chunk in chunks)
                expected=bytes(((i*37)^(i>>3)^(record*19)^(int(sn==run['master'])*0x55))&255 for i in range(4096))
                ok=bool([index for index,_ in chunks]==list(range(fragment_count)) and content==expected and length==4096 and
                        crc==zlib.crc32(content) and valid==1 and irq==0)
                record_callbacks.append(dict(record=record,length=length,crc=crc,independent_valid=ok))
            if run.get('business_mode')=='rtt': business-=12*len(seen)
            frame_content_bytes=business
            if run.get('business_mode')=='fragment':
                frame_content_bytes-=16*len(seen)
                business=sum(r['length'] for r in record_callbacks if r['independent_valid'])
            tx=[fields(line) for line in re.findall(r'IOB_STREAM_TX [^\r\n]+',raw)]
            tx_accepted=[item['sequence'] for item in tx if item.get('queued')==1]
            if 1 not in tx_accepted and re.search(r'IOB_TX queued=1 ',raw): tx_accepted.insert(0,1)
            tx_times=[item['clock'] for item in tx if item.get('queued')==1]
            tx_span=((tx_times[-1]-tx_times[0])%(2**30))/8000 if len(tx_times)>1 else 0
            tx_gaps=[((b-a)%(2**30))*125 for a,b in zip(tx_times,tx_times[1:])]
            injected=bool(re.search(r'APP_INJECT phase_us=1500 status=0 ',raw))
            output['boards'][sn]=dict(expected_packets=count,received=sorted(seen),missing=sorted(set(range(1,count+1))-seen),
                invalid=invalid,crc_errors=crc_errors,duplicates=duplicate,reorder=reorder,verified_total_lengths=sorted(verified_lengths),
                effective_business_bytes=business,valid_frame_content_bytes=frame_content_bytes,
                record_callbacks=record_callbacks,reassembly=reassembly,fragment_releases=releases,configured_event_duration_s=duration,
                actual_event_duration_s=actual_duration,
                business_bytes_per_second_over_event=business/actual_duration if actual_duration else None,
                delivery_latency_local_us=distribution(delivery),interarrival_us=distribution(gaps),interarrival_jitter_abs_delta_us=distribution(jitter),
                rtt_samples=[fields(line) for line in re.findall(r'BIZ_RTT [^\r\n]+',raw)],
                tx_stamps={int(seq):int(clock) for seq,clock in re.findall(r'BIZ_TX_STAMP sequence=(\d+) clock=(\d+) queued=1',raw)},
                one_way_latency_us=None,one_way_clock_calibration='Not performed; no one-way latency claimed',
                heap_snapshots=[fields(line) for line in re.findall(r"APP_HEAP [^\r\n]+",raw)],
                queue=q,pools=pool,lifecycle=lifecycle,guards_ok=guard_ok,rejections_ok=rejected,rejections=rejects,
                fragment_chunk=fragment_chunk,fragment_count=fragment_count,intentional_omissions=intentional,
                offered_packets=len(tx_accepted),tx_accepted_sequences=tx_accepted,tx_enqueue_failures=[item for item in tx if item.get('queued')!=1 and not (run.get('business_mode')=='fragment' and item['sequence'] in intentional and item.get('queued')==2)],
                measured_enqueue_rate_hz=(len(tx_times)-1)/tx_span if tx_span else None,
                measured_enqueue_span_s=tx_span,observed_payload_span_s=sum(gaps)/1000000 if gaps else 0,tx_interval_us=distribution(tx_gaps),
                loss_rate=(count-len(seen))/count if count else None,phase_injected=injected,
                event_counter_stats=[fields(line) for line in re.findall(r'APP_EVENT_COUNTER [^\r\n]+',raw)],
                wrap_fault=[fields(line) for line in re.findall(r'APP_WRAP_FAULT [^\r\n]+',raw)],
                stale_fault=[fields(line) for line in re.findall(r"APP_STALE [^\r\n]+",raw)],
                stale_armed=bool(re.search(r"APP_STALE_ARM delta_us=-160000 status=0 sequence=80 ",raw)),
                capacity=fields(capacity[0]) if capacity else {},sync=fields(sync[0]) if sync else {},frames=frames)
        if len(output['boards'])==2:
            for sn,b in output['boards'].items():
                peer=output['boards']['23121305' if sn=='23121301' else '23121301']
                accepted=set(peer['tx_accepted_sequences'])
                b['missing_after_peer_enqueue']=sorted(accepted-set(b['received']))
                b['never_enqueued_by_peer']=sorted(set(range(1,b['expected_packets']+1))-accepted)
                b['application_delivery_loss_rate']=len(b['missing_after_peer_enqueue'])/len(accepted) if accepted else None
                b['all_offered_frames_received']=not b['missing_after_peer_enqueue']
        for b in output['boards'].values():
            heap={h['stage']:h for h in b['heap_snapshots'] if h.get('status')==0}
            if 0 in heap and 3 in heap:
                b['heap_used_delta_after_2s']=heap[3]['used']-heap[0]['used']
                b['heap_used_nodes_delta_after_2s']=heap[3]['used_nodes']-heap[0]['used_nodes']
                b['heap_returned_to_baseline']=heap[3]['used']<=heap[0]['used']
        expected_count=4*fragment_count if run.get('business_mode')=='fragment' else 1000 if run.get('business_mode') in ('sustain','wrap') else (46 if run.get('business_mode') in ('length','wide') else 240)
        expected_lengths=LENGTHS if expected_count==46 else [32+4096-(fragment_count-1)*fragment_chunk,32+fragment_chunk] if run.get("business_mode")=="fragment" else [92] if run.get("business_mode")=="rtt" else [80]
        output['integrity_and_lifecycle_pass']=len(output['boards'])==2 and all(b['received'] and
            b['invalid']==b['crc_errors']==b['duplicates']==b['reorder']==0 and b['lifecycle'] and b['guards_ok'] and b['rejections_ok']
            and not b['tx_enqueue_failures'] for b in output['boards'].values())
        output['pass']=len(output['boards'])==2 and all(b['expected_packets']==expected_count and not b['missing'] and
            b['invalid']==b['crc_errors']==b['duplicates']==b['reorder']==b['queue'].get('overflow',-1)==0 and
            b['lifecycle'] and b['guards_ok'] and b['rejections_ok'] and b['verified_total_lengths']==expected_lengths
            for b in output['boards'].values())
    output['full_sequence_coverage_pass']=output['pass']
    if len(output['boards'])==2:
        receiver=output['boards'][run['slave']]
        sync=receiver['sync']
        output['tracking_stayed_locked']=bool(sync.get('state')==2 and sync.get('losses')==0 and sync.get('update_errors')==0)
        if run.get('business_mode') in ('recover','stale'):
            output['recovery_verified']=bool(output['integrity_and_lifecycle_pass'] and receiver['phase_injected'] and
                sync.get('losses',0)>=1 and sync.get('reacquired',0)>=1 and sync.get('state')==2 and sync.get('max_gap',0)>=32 and
                all(len([seq for seq in b['received'] if seq>160])>=64 for b in output['boards'].values()))
        if run.get('business_mode')=='wrap':
            for sn,b in output['boards'].items():
                wraps=[]
                valid=[f for f in b['frames'] if f['independent_valid']]
                have_counters=all('event_counter' in f and 0<=f['event_counter']<65536 for f in valid)
                if have_counters:
                    for i,(a,z) in enumerate(zip(valid,valid[1:])):
                        if a['event_counter']>65000 and z['event_counter']<500:
                            delta=(z['event_counter']-a['event_counter'])%65536
                            us=((z['coarse']-a['coarse'])%(2**30))*125+z['fine']-a['fine']
                            wraps.append(dict(before_sequence=a['sequence'],after_sequence=z['sequence'],
                                before_counter=a['event_counter'],after_counter=z['event_counter'],
                                counter_delta=delta,rx_delta_us=us,timing_consistent=abs(us-delta*10000)<2000,
                                valid_callbacks_before=i+1,valid_callbacks_after=len(valid)-i-1))
                b['formal_callback_counter_wraps']=wraps
                b['counter_wrap_continuity_verified']=bool(have_counters and len(wraps)==1 and
                    wraps[0]['timing_consistent'] and wraps[0]['valid_callbacks_before']>=800 and
                    wraps[0]['valid_callbacks_after']>=40 and b['observed_payload_span_s']>655.36 and
                    b['interarrival_us'] and b['interarrival_us']['max']<3000000)
            faults=receiver['wrap_fault'];stats=receiver['event_counter_stats']
            output['counter_wrap_verified']=bool(output['integrity_and_lifecycle_pass'] and
                all(b['counter_wrap_continuity_verified'] and b['expected_packets']==1000 and
                    b['queue'].get('overflow')==0 and len([seq for seq in b['received'] if seq>970])>=20
                    for b in output['boards'].values()) and
                len(stats)==1 and stats[0].get('scheduled',0)>65536 and stats[0].get('wraps')==1 and
                len(faults)==1 and faults[0].get('sequence')==960 and faults[0].get('wraps')==1 and faults[0].get('status')==0 and
                receiver['phase_injected'] and sync.get('losses')==sync.get('reacquired')==1 and
                sync.get('state')==2 and sync.get('window')==500 and sync.get('update_errors')==sync.get('invalid_time')==0)
        if run.get('business_mode')=='stale':
            faults=receiver['stale_fault']
            f=faults[0] if len(faults)==1 else {}
            output['stale_reference_verified']=bool(output.get('recovery_verified') and receiver['stale_armed'] and
                f.get('injected')==f.get('rejected')==f.get('preserved')==1 and sync.get('invalid_time')==1 and
                (f.get('actual',0)-f.get('fault',0))%(2**30)==1280 and
                f.get('before_coarse')==f.get('after_coarse') and f.get('before_counter')==f.get('after_counter') and
                all(len([seq for seq in b['received'] if 85<=seq<=115])>=24 and b['queue'].get('malformed')==0
                    for b in output['boards'].values()))
        if run.get('business_mode')=='rtt':
            for sn,b in output['boards'].items():
                peer=output['boards']['23121305' if sn=='23121301' else '23121301']
                peer_frames={f['sequence']:f for f in peer['frames'] if f['independent_valid']}
                own_frames={f['sequence']:f for f in b['frames'] if f['independent_valid']}
                metadata_valid=True
                for f in own_frames.values():
                    data=bytes.fromhex(f['wire_hex']);stamp=int.from_bytes(data[76:80],'little')
                    ack=int.from_bytes(data[80:82],'little');echo=int.from_bytes(data[84:88],'little')
                    metadata_valid &= stamp==peer['tx_stamps'].get(f['sequence']) and (echo==b['tx_stamps'].get(ack) if ack else echo==0)
                for r in b['rtt_samples']:
                    frame=own_frames.get(r['sequence']);peer_frame=peer_frames.get(r['ack'])
                    data=bytes.fromhex(frame['wire_hex']) if frame else b''
                    peer_data=bytes.fromhex(peer_frame['wire_hex']) if peer_frame else b''
                    r['independent_valid']=bool(r['valid']==1 and r['irq']==0 and r['sent_clock']==b['tx_stamps'].get(r['ack']) and
                        r['rtt_us']==((r['now']-r['sent_clock'])%(2**30))*125 and len(data)==92 and len(peer_data)==92 and
                        int.from_bytes(data[80:82],'little')==r['ack'] and int.from_bytes(data[84:88],'little')==r['sent_clock'] and
                        int.from_bytes(peer_data[76:80],'little')==r['sent_clock'])
                b['rtt_metadata_valid']=bool(metadata_valid)
                values=[r['rtt_us'] for r in b['rtt_samples'] if r['independent_valid']]
                b['round_trip_us']=distribution(values)
                b['round_trip_excluding_prequeued_first_us']=distribution([r['rtt_us'] for r in b['rtt_samples'] if r['independent_valid'] and r['ack']!=1])
                b['round_trip_jitter_us']=distribution([abs(b-a) for a,b in zip(values,values[1:])])
                b['rtt_method']='Own TX coarse timestamp echoed by peer in its next periodic packet, own callback entry minus saved own TX timestamp; includes peer turnaround and UART/task scheduling,125us resolution; no peer-clock subtraction.'
            output['rtt_verified']=bool(output['integrity_and_lifecycle_pass'] and all(b['rtt_metadata_valid'] and len(b['rtt_samples'])>=128 and
                all(r['independent_valid'] for r in b['rtt_samples']) for b in output['boards'].values()))
        if run.get('business_mode')=='fragment':
            output['fragmentation_verified']=bool(output['integrity_and_lifecycle_pass'] and all(
                b['missing']==b['intentional_omissions'] and [r['record'] for r in b['record_callbacks'] if r['independent_valid']]==[1,3] and
                b['reassembly'].get('allocated')==b['reassembly'].get('freed')==4 and b['reassembly'].get('active')==0 and
                b['reassembly'].get('invalid')==b['reassembly'].get('guards')==b['reassembly'].get('full')==0 and
                any(r['record']==2 and r['reason']==1 and r['irq']==0 for r in b['fragment_releases']) and
                any(r['record']==4 and r['reason']==2 and r['irq']==0 for r in b['fragment_releases'])
                for b in output['boards'].values()))
            output['fragmentation_safety_and_delivery_pass']=bool(output['integrity_and_lifecycle_pass'] and all(
                any(r['independent_valid'] and r['record'] in (1,3) for r in b['record_callbacks']) and
                b['reassembly'].get('allocated')==b['reassembly'].get('freed') and b['reassembly'].get('active')==0 and
                b['reassembly'].get('invalid')==b['reassembly'].get('guards')==0 and
                any(r['record']==2 and r['reason']==1 and r['irq']==0 for r in b['fragment_releases']) and
                any(r['record']==4 and r['reason']==2 and r['irq']==0 for r in b['fragment_releases'])
                for b in output['boards'].values()))
        if run.get('business_mode')=='overflow':
            output['overflow_reclamation_verified']=bool(output['integrity_and_lifecycle_pass'] and
                all(b['queue']['overflow']>0 and b['queue']['high']==16 for b in output['boards'].values()))
    output['scenario_pass']=output.get('counter_wrap_verified',False) if run.get('business_mode')=='wrap' else output.get('stale_reference_verified',False) if run.get('business_mode')=='stale' else output.get('rtt_verified',False) if run.get('business_mode')=='rtt' else output.get('fragmentation_safety_and_delivery_pass',False) if run.get('business_mode')=='fragment' else output.get('recovery_verified',False) if run.get('business_mode')=='recover' else output.get('overflow_reclamation_verified',False) if run.get('business_mode')=='overflow' else output['pass']
    if write:
        (directory/'business-observations.json').write_text(json.dumps(output,indent=2)+'\n')
        (directory/'business-analyzer.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({**output,'boards':{sn:{k:v for k,v in b.items() if k not in ('frames','received','rtt_samples','tx_stamps','tx_accepted_sequences')} for sn,b in output['boards'].items()}},indent=2))
    return output['scenario_pass']


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('names',nargs='+')
    parser.add_argument('--check-only',action='store_true',help='Do not rewrite saved evidence')
    parser.add_argument('--root',type=Path,help='Workspace/export root containing artifacts/ws63-iso')
    args=parser.parse_args()
    if args.root: ROOT=args.root.resolve()
    results=[analyze(name,write=not args.check_only) for name in args.names]
    raise SystemExit(0 if all(results) else 1)
