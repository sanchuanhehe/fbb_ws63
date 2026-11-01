#!/usr/bin/env python3
"""Read-only, bounded resumed-session evidence; never replaces PCM/M0-M5 gates."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib


def observe(data,node):
    boot=data.rfind(b'[AUDIOPCM] BOOT ')
    data=data[boot:] if boot>=0 else data
    def rows(tag,raw=data):
        prefix=rb'AUDIOPCM' if tag in ('END','STATS','SESSION','EVENT') else rb'(?:AUDIOPCM|AUDIOCTRL)'
        return [(m.start(),{k.decode():int(v) for k,v in re.findall(rb'(\w+)=(-?\d+)(?= |\r?$)',m[1])})
                for m in re.finditer(rb'\['+prefix+rb'\] '+tag.encode()+rb' ([^\r\n]*)\r?\n',raw)]
    resume=rows('RESUME');begin=rows('RECOVERY_BEGIN');retired=rows('REARM_RETIRED')
    proof=rows('RECOVERY_PCM')
    checks={'one_resume':len(resume)==len(begin)==len(retired)==len(proof)==1,
            'retirement_before_resume':False,'new_identity':False,'old_pools_quiet':False,
            'new_start':False,'callback_counts':False,'sample_crc':False,'final_pools_quiet':False}
    metrics={}
    if checks['one_resume']:
        ri,r=resume[0];bi,b=begin[0];oi,o=retired[0];pi,p=proof[0]
        checks['retirement_before_resume']=oi<bi<ri<pi and all(v.get('irq')==0 for v in (r,b,o,p))
        checks['new_identity']=(r.get('session',0)==o.get('session',0)+1 and
            r.get('parent',0)==b.get('generation')==p.get('generation')==o.get('parent',0)+1 and
            r.get('core_generation')==o.get('core_generation') and r.get('core_generation',0)>0)
        snapshots=rows('FAULT_POOLS',data[:bi])
        checks['old_pools_quiet']=bool(snapshots) and all(snapshots[-1][1].get(k)==0 for k in
            ('tx_used','rx_used','native_rx','txpd','buffers','queued','inflight','completed')) and snapshots[-1][1].get('credits')==2
        tail=data[ri:];events=rows('EVENT',data[ri:pi]);end=rows('END',tail);session=rows('SESSION',tail);stats=rows('STATS',tail)
        checks['new_start']=any(e.get('type')==0 and e.get('op')==3 and e.get('result')==0 and
            e.get('state')==4 and e.get('generation')==r.get('core_generation') and e.get('irq')==0 for _,e in events)
        if len(end)==len(session)==len(stats)==1:
            e=end[0][1];ss=session[0][1];st=stats[0][1]
            checks['callback_counts']=(e.get('node')==node and ss.get('id')==r.get('session') and ss.get('parent')==r.get('parent') and
                e.get('received',0)>=4 and 0<e.get('consumed',0)<=e.get('received',0) and
                e.get('bad')==e.get('duplicate')==e.get('fault')==e.get('irq')==0)
            checks['final_pools_quiet']=st.get('tx_used')==st.get('rx_used')==0 and st.get('credits')==2
            metrics={k:e.get(k) for k in ('submitted','received','consumed','bad','duplicate','zero','tx_error')}
            samples=re.findall(rb'\[AUDIOPCM\] SAMPLE seq=(\d+) frame=(\d+) bytes=320 crc=([0-9a-f]{8}) quality=\d+ capture_us=(\d+) generation=(\d+) irq=0\r?\n',tail)
            good=len(samples)==tail.count(b'[AUDIOPCM] SAMPLE ')==4 and node in (1,2)
            for seq,frame,crc,captured,g in samples:
                g=int(g);frame=int(frame)
                base=(0x8002 if node==1 else 0x1001)+(g-ss.get('pattern_base',0))*4
                pcm=struct.pack('<160H',*((base+frame*160+i)&65535 for i in range(160)))
                good &= int(seq)<65536 and int(captured)>0 and g==r.get('core_generation') and int(crc,16)==zlib.crc32(pcm)
            good &= len({int(s[1]) for s in samples})==4
            checks['sample_crc']=bool(good)
        metrics['fault_to_local_rx_ms']=p.get('elapsed_ms')
    evidence=all(checks.values())
    return {'scope':'one attached-session fault followed by formal local PCM callbacks; NOT all recovery paths, 5s peer-ready bound, E2E latency or M0-M5 acceptance',
            'formal_rx_resumed':evidence,'checks':checks,'metrics':metrics,
            'zero_fill_free':evidence and metrics.get('zero')==0,
            'local_fault_to_rx_within_5s':evidence and 0<=metrics.get('fault_to_local_rx_ms',-1)<=5000,
            'peer_ready_to_rx_5s':'unverified; no independently established peer-ready timestamp',
            'full_acceptance':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('run',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();campaign=json.loads((args.run/'campaign.json').read_text())
    fault=campaign.get('fault_injection',{});target=fault.get('serial');boards=campaign['expected_boards']
    if not fault.get('executed') or fault.get('exit')!=0 or target not in boards:parser.error('completed authorized peer-reset campaign required')
    result={'scope':'independent recovery observation; original control-result is unchanged','source_hashes':{},'boards':{},'full_acceptance':False}
    for sn,b in boards.items():
        if sn==target:continue
        if not b.get('pcm_recovery_experiment') or b.get('hci_fragment_probe'):parser.error('probe-free recovery candidate manifest required')
        path=args.run/(sn+'.uart.bin');raw=path.read_bytes();result['source_hashes'][str(path)]=hashlib.sha256(raw).hexdigest()
        result['boards'][sn]=observe(raw,b['node'])
    with args.output.open('x') as f:f.write(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2));return 0 if all(b['formal_rx_resumed'] for b in result['boards'].values()) else 1


if __name__=='__main__':raise SystemExit(main())
