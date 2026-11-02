#!/usr/bin/env python3
"""Read-only, bounded resumed-session evidence; never replaces PCM/M0-M5 gates."""
from pcm_profile import dimensions,campaign_profile
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib



def _records(data,tag):
    prefix=rb'AUDIOPCM' if tag in ('BOOT','END','STATS','SESSION','EVENT') else rb'(?:AUDIOPCM|AUDIOCTRL)'
    return [(m.start(),{k.decode():int(v) for k,v in re.findall(rb'(\w+)=(-?\d+)(?= |\r?$)',m[1])})
            for m in re.finditer(rb'\['+prefix+rb'\] '+tag.encode()+rb' ([^\r\n]*)\r?\n',data)]


# Matches CT_* in audio_control.c. Times are local first observations, not
# hardware event timestamps or synchronized peer-availability measurements.
CONTROL_POINTS=('init_enter','init_return','first_poll','ready','parent','bound',
    'commission','rx','fault','media_quiet','control_quiet','rearmed','retry','normal_quiet')

def observe_control_timing(data):
    scopes=_records(data,'TIMING_SCOPE');rows=_records(data,'TIMING')
    checks={'one_scope':len(scopes)==data.count(b'[AUDIOCTRL] TIMING_SCOPE ')==1,
            'records_valid':bool(rows) and len(rows)==data.count(b'[AUDIOCTRL] TIMING '),
            'no_dropped_or_invalid':False,'after_pcm_end':False,'monotonic':True}
    groups={}
    for _,r in rows:
        g=r.get('generation',0);point=r.get('point',-1);t=r.get('capture_us',-1)
        good=g>0 and 0<=point<len(CONTROL_POINTS) and 0<=t<2**64 and r.get('irq')==0
        if not good:checks['records_valid']=False;continue
        times=groups.setdefault(g,{})
        if point in times:checks['records_valid']=False
        times[point]=t
    if checks['one_scope']:
        offset,scope=scopes[0]
        checks['no_dropped_or_invalid']=scope.get('dropped')==scope.get('invalid')==scope.get('irq')==0
        checks['records_valid'] &= scope.get('records')==len(groups) and 0<len(groups)<=2 and all(i>offset for i,_ in rows)
        ends=_records(data,'END')
        checks['after_pcm_end']=bool(ends) and max(i for i,_ in ends)<offset
    observations={}
    previous=None
    for g,times in groups.items():
        ordered=[t for _,t in sorted(times.items())]
        if ordered!=sorted(ordered) or previous is not None and min(ordered)<previous:checks['monotonic']=False
        previous=max(ordered)
        deltas={}
        for name,a,b in [('enable_call',0,1),('enable_to_ready',1,3),('ready_to_parent',3,4),
                         ('parent_to_bound',4,5),('bound_to_commission',5,6),('commission_to_rx',6,7),
                         ('fault_to_media_quiet',8,9),('media_to_control_quiet',9,10),
                         ('control_quiet_to_rearmed',10,11),('rearmed_to_retry',11,12)]:
            if a in times and b in times and times[b]>=times[a]:deltas[name]=times[b]-times[a]
        observations[str(g)]={'capture_us':{CONTROL_POINTS[k]:v for k,v in times.items()},'interval_us':deltas}
    return {'scope':'bounded local phase observations; not peer-ready, event latency or acceptance',
            'pass':all(checks.values()),'checks':checks,'generations':observations,'full_acceptance':False}


def _pcm_samples_valid(data,node,pattern_base,generation,period_us=10000):
    size=dimensions(period_us);count=size//2
    samples=re.findall(rb'\[AUDIOPCM\] SAMPLE seq=(\d+) frame=(\d+) bytes='+str(size).encode()+rb' crc=([0-9a-f]{8}) quality=\d+ capture_us=(\d+) generation=(\d+) irq=0\r?\n',data)
    good=len(samples)==data.count(b'[AUDIOPCM] SAMPLE ')==4 and node in (1,2)
    for seq,frame,crc,captured,g in samples:
        g=int(g);frame=int(frame)
        base=(0x8002 if node==1 else 0x1001)+(g-pattern_base)*4
        pcm=struct.pack(f'<{count}H',*((base+frame*count+i)&65535 for i in range(count)))
        good &= int(seq)<65536 and int(captured)>0 and g==generation and int(crc,16)==zlib.crc32(pcm)
    return bool(good and len({int(row[1]) for row in samples})==4)


def observe_retired_reports(data):
    """Check deferred fault metadata only; never merge it into live RX evidence."""
    captures=_records(data,'RETIRED_REPORT_CAPTURE')
    begins=_records(data,'RETIRED_REPORT_BEGIN');ends=_records(data,'RETIRED_REPORT_END')
    checks={'captures':bool(captures),'record_counts':True,'bounded_unique':True,
            'no_dropped':True,'paired':True,'after_normal_end':True,'snapshot_equal':True,
            'trace_complete':True,'namespace_contained':True}
    for tag,records in [('CAPTURE',captures),('BEGIN',begins),('END',ends)]:
        checks['record_counts'] &= len(records)==data.count(b'[AUDIOPCM] RETIRED_REPORT_'+tag.encode()+b' ')
    checks['record_counts'] &= not _records(data,'RETIRED_REPORT_UNAVAILABLE')
    keys=set();ranges=[];summaries=[]
    for pos,c in captures:
        key=(c.get('session',0),c.get('parent',0));stamp=c.get('captured_us',0)
        valid=all(0<v<2**32 for v in key) and 0<stamp<2**64 and c.get('irq')==0
        checks['bounded_unique'] &= valid and key not in keys and 1<=c.get('held',0)<=2
        keys.add(key)
        checks['no_dropped'] &= c.get('stored')==1 and c.get('dropped')==0
        bs=[(i,r) for i,r in begins if (r.get('session'),r.get('parent'))==key]
        es=[(i,r) for i,r in ends if (r.get('session'),r.get('parent'))==key]
        if len(bs)!=1 or len(es)!=1:
            checks['paired']=False;continue
        bi,b=bs[0];ei,e=es[0]
        checks['paired'] &= pos<bi<ei and b.get('captured_us')==stamp and b.get('irq')==e.get('irq')==0
        normal=[(i,r) for i,r in _records(data,'END') if pos<i<bi and r.get('fault')==0 and r.get('irq')==0]
        checks['after_normal_end'] &= bool(normal)
        block=data[bi:ei];ranges.append((bi,ei))
        checks['namespace_contained'] &= b'[AUDIOPCM] ' not in block.split(b'\n',1)[-1]
        converted=block.replace(b'[AUDIOPCM_RETIRED]',b'[AUDIOPCM]')
        for tag in ('SESSION','END','STATS'):
            old=[r for i,r in _records(data,tag) if i<pos]
            frozen=_records(converted,tag)
            checks['snapshot_equal'] &= bool(old) and len(frozen)==1 and old[-1]==frozen[0][1]
        identity=_records(converted,'SESSION');totals=_records(converted,'END');trace=_records(converted,'TRACE')
        checks['snapshot_equal'] &= (len(identity)==len(totals)==1 and
            (identity[0][1].get('id'),identity[0][1].get('parent'))==key and totals[0][1].get('fault',0)!=0)
        # Validate counts even when a failed session ended before four samples.
        samples=list(re.finditer(rb'\[AUDIOPCM_RETIRED\] SAMPLE [^\r\n]*\r?\n',block))
        sync=_records(converted,'SYNC_CAPTURE')
        checks['trace_complete'] &= (len(trace)==1 and trace[0][1].get('end_us',stamp+1)<=stamp and
            trace[0][1].get('samples')==len(samples)<=4 and trace[0][1].get('sync_records')==len(sync)<=8)
        for tag in ('RX_PUBLIC','SOURCE_STOP','TX_REJECT','TX_OUTCOME','TX_PUBLIC_DELAY',
                    'SOURCE_TIMING','SOURCE_ORIGIN','DEADLINE'):
            checks['trace_complete'] &= len(_records(converted,tag))==1
        summaries.append({'session':key[0],'parent':key[1],'captured_us':stamp,'sample_records':len(samples)})
    checks['paired'] &= len(begins)==len(ends)==len(captures)
    checks['bounded_unique'] &= len(keys)<=2
    checks['namespace_contained'] &= all(a2>=z1 for (a1,z1),(a2,z2) in zip(ranges,ranges[1:]))
    for m in re.finditer(rb'\[AUDIOPCM_RETIRED\]',data):
        checks['namespace_contained'] &= sum(a<m.start()<z for a,z in ranges)==1
    return {'scope':'deferred fault snapshot integrity only; not safe retirement, live delivery or hardware acceptance',
            'pass':all(checks.values()),'checks':checks,'snapshots':summaries,'full_acceptance':False}


def observe(data,node,period_us=10000):
    size=dimensions(period_us);boot_count=data.count(b'[AUDIOPCM] BOOT ')
    boot=data.rfind(b'[AUDIOPCM] BOOT ')
    data=data[boot:] if boot>=0 else data
    def rows(tag,raw=data):return _records(raw,tag)
    resume=rows('RESUME');begin=rows('RECOVERY_BEGIN');retired=rows('REARM_RETIRED')
    proof=rows('RECOVERY_PCM')
    checks={'one_resume':len(resume)==len(begin)==len(retired)==len(proof)==1,
            'retirement_before_resume':False,'new_identity':False,'old_pools_quiet':False,
            'new_start':False,'callback_counts':False,'sample_crc':False,'final_pools_quiet':False,
            'retirement_pool_identity':True}
    metrics={}
    if period_us==20000:
        boots=rows('BOOT')
        checks['explicit_boot_profile']=(boot_count==len(boots)==1 and
            all(boots[0][1].get(k)==v for k,v in
                (('node',node),('bytes',size),('period_us',period_us),('buffer_us',60000))))
    if checks['one_resume']:
        ri,r=resume[0];bi,b=begin[0];oi,o=retired[0];pi,p=proof[0]
        checks['retirement_before_resume']=oi<bi<ri<pi and all(v.get('irq')==0 for v in (r,b,o,p))
        checks['new_identity']=(r.get('session',0)==o.get('session',0)+1 and
            r.get('parent',0)==b.get('generation')==p.get('generation')==o.get('parent',0)+1 and
            r.get('core_generation')==o.get('core_generation') and r.get('core_generation',0)>0)
        snapshots=rows('FAULT_POOLS',data[:bi])
        # New firmware records fast cleanup before rearm as well as the older
        # timed snapshots. Require the retired parent's identity and task flag;
        # never substitute the later new-session final public-pool summary.
        finals=rows('REARM_POOLS')
        checks['retirement_pool_identity']=(not finals or len(finals)==1 and finals[0][0]<oi and
            finals[0][1].get('parent')==o.get('parent') and finals[0][1].get('irq')==0)
        snapshots+= [(i,s) for i,s in finals if i<oi and s.get('parent')==o.get('parent') and s.get('irq')==0]
        snapshots.sort(key=lambda row:row[0])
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
            checks['sample_crc']=_pcm_samples_valid(tail,node,ss.get('pattern_base',0),r.get('core_generation'),period_us)
        metrics['fault_to_local_rx_ms']=p.get('elapsed_ms')
    evidence=all(checks.values())
    result={'scope':'one attached-session fault followed by formal local PCM callbacks; NOT all recovery paths, 5s peer-ready bound, E2E latency or M0-M5 acceptance',
            'formal_rx_resumed':evidence,'checks':checks,'metrics':metrics,
            'zero_fill_free':evidence and metrics.get('zero')==0,
            'local_fault_to_rx_within_5s':evidence and 0<=metrics.get('fault_to_local_rx_ms',-1)<=5000,
            'peer_ready_to_rx_5s':'unverified; no independently established peer-ready timestamp',
            'full_acceptance':False}
    if b'[AUDIOCTRL] TIMING_SCOPE ' in data or b'[AUDIOCTRL] TIMING ' in data:
        result['control_timing']=observe_control_timing(data)
    if b'RETIRED_REPORT_' in data or b'[AUDIOPCM_RETIRED]' in data:
        result['retired_reports']=observe_retired_reports(data)
    return result



def observe_partial(data,node,step):
    """One acquired connected attempt retired before Host attach, then real PCM."""
    boot_count=data.count(b'[AUDIOPCM] BOOT ')
    boot=data.rfind(b'[AUDIOPCM] BOOT ');data=data[boot:] if boot>=0 else data
    def rows(tag,raw=data):return _records(raw,tag)
    probe=rows('PARTIAL_FAIL_PROBE');retire=rows('PARTIAL_CONTROL_RETIRED')
    schedule=rows('RECOVERY_RETIRED');begin=rows('RECOVERY_BEGIN');proof=rows('RECOVERY_PCM')
    checks={'one_boot':boot_count==1,'selected_once':len(probe)==len(retire)==len(schedule)==len(begin)==len(proof)==1,
            'real_parent_down':False,'native_callback_drain':False,'acquisition_identity':False,
            'ordered_retry':False,'no_early_pcm_or_extra_fault':False,'formal_new_start':False,'initial_parent_attach':False,
            'callback_counts':False,'sample_crc':False,'final_pools':False}
    metrics={}
    if checks['selected_once'] and node in (1,2) and step in range(7):
        pi,p=probe[0];ri,r=retire[0];si,s=schedule[0];bi,b=begin[0];fi,f=proof[0]
        mask=(0,1,3,7,15,31,63)[step]
        checks['acquisition_identity']=(p.get('node')==node and p.get('step')==step and
            p.get('generation')==r.get('generation')==s.get('generation')==1 and
            p.get('acquired')==r.get('acquired')==mask and r.get('pcm_attached')==0 and
            b.get('generation')==f.get('generation')==2 and p.get('tid',0)>0 and
            all(x.get('irq')==0 for x in (p,r,s,b,f)))
        checks['ordered_retry']=pi<ri<si<bi<fi and s.get('result')==0 and b.get('attempt')==1
        down=[x for i,x in rows('CONNECTION') if pi<i<ri and x.get('state')==2 and x.get('irq')==0]
        up=[x for i,x in rows('CONNECTION') if bi<i<fi and x.get('state')==1 and x.get('irq')==0]
        checks['real_parent_down']=len(down)==len(up)==1 and down[0].get('id')==r.get('conn')
        fences=[x for i,x in rows('CONNECTION_RETIRED') if pi<i<ri]
        checks['native_callback_drain']=(len(fences)==1 and fences[0].get('submitted')==fences[0].get('completed')==2 and
            all(fences[0].get(k)==0 for k in ('pending','rejected','faults','irq')))
        fails=rows('FAIL');events=rows('EVENT')
        checks['no_early_pcm_or_extra_fault']=(len(fails)==1 and pi<fails[0][0]<ri and
            b'where=partial_acquisition_probe ' in data[pi:ri] and not rows('RESUME') and not rows('REARM_RETIRED') and
            all(i>bi for i,_ in events))
        tail=data[bi:];end=rows('END',tail);session=rows('SESSION',tail);stats=rows('STATS',tail)
        starts=[(i,e) for i,e in events if bi<i<fi and e.get('type')==0 and e.get('op')==3 and
                e.get('result')==0 and e.get('state')==4 and e.get('irq')==0]
        checks['formal_new_start']=len(starts)==1
        attached=rows('ATTACH')
        checks['initial_parent_attach']=(len(attached)==len(starts)==1 and bi<attached[0][0]<starts[0][0] and
            attached[0][1].get('session')==1 and attached[0][1].get('parent')==2 and attached[0][1].get('irq')==0 and
            attached[0][1].get('core_generation')==starts[0][1].get('generation'))
        if len(end)==len(session)==len(stats)==len(starts)==1:
            e=end[0][1];ss=session[0][1];st=stats[0][1];g=starts[0][1].get('generation')
            checks['callback_counts']=(e.get('node')==node and ss.get('id')==1 and ss.get('parent')==2 and
                e.get('received',0)>=4 and 0<e.get('consumed',0)<=e.get('received',0) and
                e.get('bad')==e.get('duplicate')==e.get('fault')==e.get('irq')==0)
            checks['sample_crc']=_pcm_samples_valid(tail,node,ss.get('pattern_base',0),g)
            checks['final_pools']=st.get('tx_used')==st.get('rx_used')==0 and st.get('credits')==2
            metrics={k:e.get(k) for k in ('submitted','received','consumed','bad','duplicate','zero','tx_error')}
        metrics['fault_to_local_rx_ms']=f.get('elapsed_ms')
    passed=all(checks.values())
    return {'scope':'one diagnostic connected acquisition failure followed by formal PCM; NOT unconnected cancellation, all phases, 5s peer-ready/E2E or M0-M5',
            'formal_pcm_after_partial_retirement':passed,'checks':checks,'metrics':metrics,
            'zero_fill_free':passed and metrics.get('zero')==0,'full_acceptance':False}


def observe_media_loss(data,node):
    """Test-only Host loss despite continuing ingress, then a fresh formal stream.

    ARM time follows the last accepted ingress; its delta is an observation,
    not an exact measurement of the core's last_rx + 1s watchdog threshold.
    """
    arms=_records(data,'MEDIA_LOSS_ARM');faults=_records(data,'MEDIA_LOSS_FAULT')
    checks={'one_boot':data.count(b'[AUDIOPCM] BOOT ')==1,
            'one_fixture':len(arms)==len(faults)==1,'old_formal_start':False,
            'old_formal_receive':False,'identity':False,'timeout_fault':False,
            'continued_host_ingress':False,'safe_retirement_and_formal_resume':False}
    metrics={};recovery=observe(data,node)
    if checks['one_fixture']:
        ai,a=arms[0];fi,f=faults[0]
        starts=[e for i,e in _records(data,'EVENT') if i<ai and e.get('type')==0 and
                e.get('op')==3 and e.get('result')==0 and e.get('state')==4 and
                e.get('generation')==a.get('generation') and e.get('irq')==0]
        retired=_records(data,'REARM_RETIRED')
        checks['old_formal_start']=len(starts)==1
        checks['identity']=(ai<fi and a.get('parent',0)>0 and a.get('generation',0)>0 and
            a.get('parent')==f.get('parent') and a.get('generation')==f.get('generation') and
            a.get('accepted')==20 and a.get('irq')==f.get('irq')==0 and
            a.get('end_us',0)-a.get('start_us',0)==1500000)
        checks['old_formal_receive']=(len(retired)==1 and retired[0][0]>fi and
            retired[0][1].get('parent')==a.get('parent') and
            retired[0][1].get('core_generation')==a.get('generation',0)+1 and
            retired[0][1].get('received',0)>=4)
        # Core FAULT may precede the backend's fixture report on its next poll.
        events=[e for i,e in _records(data,'EVENT') if i>ai and e.get('type')==3 and
                e.get('generation')==a.get('generation') and e.get('state')==7 and
                e.get('result')==-8 and e.get('irq')==0]
        checks['timeout_fault']=(f.get('reason')==-8 and len(events)==1 and
            900000<=f.get('fault_us',0)-a.get('start_us',0)<1500000)
        checks['continued_host_ingress']=(f.get('dropped',0)>=75 and
            a.get('start_us',0)<=f.get('first_us',-1)<=f.get('last_us',-1)<=f.get('fault_us',-1)<a.get('end_us',0) and
            f.get('last_us',0)-f.get('first_us',0)>=900000 and
            0<f.get('max_gap_us',0)<=50000)
        metrics={k:f.get(k) for k in ('dropped','first_us','last_us','max_gap_us','fault_us')}
        metrics['arm_to_fault_us']=f.get('fault_us',0)-a.get('start_us',0)
    checks['safe_retirement_and_formal_resume']=recovery['formal_rx_resumed']
    return {'scope':'one diagnostic Host drop window; NOT RF loss, peer-ready timing or M0-M5 acceptance',
            'pass':all(checks.values()),'checks':checks,'metrics':metrics,'recovery':recovery,
            'full_acceptance':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('run',type=Path);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--partial-attempt',action='store_true',help='explicit one-shot acquisition fixture; no peer reset required')
    parser.add_argument('--media-loss',action='store_true',help='explicit one-shot Host media-loss fixture; no peer reset')
    args=parser.parse_args();campaign=json.loads((args.run/'campaign.json').read_text())
    if args.media_loss and args.partial_attempt:parser.error('select one observation fixture')
    fault=campaign.get('fault_injection',{});target=fault.get('serial');boards=campaign['expected_boards']
    try:profile=campaign_profile(boards,peer_reset=not args.partial_attempt and not args.media_loss)
    except ValueError as error:parser.error(str(error))
    if profile[2] and (args.partial_attempt or args.media_loss):parser.error('20ms recovery observation supports peer reset only')
    if args.media_loss:
        selected=(campaign.get('media_loss_probe') or {}).get('node')
        if type(selected) is not int or selected not in (1,2) or fault or len(boards)!=2 or any(
                type(b.get('pcm_media_loss_node')) is not int or b['pcm_media_loss_node']!=selected or
                b.get('pcm_fail_acquisition') or b.get('pcm_stop_test_node') or b.get('pcm_restart_experiment') for b in boards.values()):
            parser.error('matching unmixed media loss fixture required')
    if not args.partial_attempt and not args.media_loss and (not fault.get('executed') or fault.get('exit')!=0 or target not in boards):parser.error('completed authorized peer-reset campaign required')
    result={'scope':'independent recovery observation; original control-result is unchanged','source_hashes':{},'boards':{},'full_acceptance':False}
    for sn,b in boards.items():
        if args.media_loss:
            if b['node']!=selected:continue
        elif args.partial_attempt:
            probe=b.get('pcm_fail_acquisition')
            if not probe or probe.get('node')!=b['node']:continue
        elif sn==target:continue
        if not b.get('pcm_recovery_experiment') or b.get('hci_fragment_probe'):parser.error('probe-free recovery candidate manifest required')
        path=args.run/(sn+'.uart.bin');raw=path.read_bytes();result['source_hashes'][str(path)]=hashlib.sha256(raw).hexdigest()
        if profile[2]:
            offset=campaign.get('reset_offsets',{}).get(sn)
            if type(offset) is not int or not 0<=offset<len(raw):parser.error('20ms observation requires the captured initial-reset byte boundary')
            raw=raw[offset:]
        if args.media_loss:raw=raw[campaign.get('reset_offsets',{}).get(sn,0):]
        result['boards'][sn]=(observe_media_loss(raw,b['node']) if args.media_loss else
            observe_partial(raw,b['node'],probe.get('after')) if args.partial_attempt else observe(raw,b['node'],profile[0]))
    if len(result['boards'])!=1:parser.error('exactly one selected observation board required')
    with args.output.open('x') as f:f.write(json.dumps(result,indent=2)+'\n')
    key='pass' if args.media_loss else 'formal_pcm_after_partial_retirement' if args.partial_attempt else 'formal_rx_resumed'
    print(json.dumps(result,indent=2));return 0 if all(b[key] for b in result['boards'].values()) else 1


if __name__=='__main__':raise SystemExit(main())
