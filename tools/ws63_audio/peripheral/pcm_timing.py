#!/usr/bin/env python3
"""Read-only GPIO08 PCM trace identity/nominal timing; not calibrated M5 acceptance."""
import argparse
import json
from pathlib import Path
import re
import sys
from inspect_capture import inspect


def capture_enclosure(metadata, log, campaign, capture_directory):
    """Prove this completed acquisition encloses the selected reset campaign."""
    starts=re.findall(r'^event=103 monotonic_us=(\d+)$',log,re.M)
    ends=re.findall(r'^event=102 monotonic_us=(\d+)$',log,re.M)
    command=metadata.get('campaign_command',[])
    capture_command=metadata.get('capture_command',[])
    lo,hi=metadata.get('campaign_start_monotonic'),metadata.get('campaign_end_monotonic')
    valid=(metadata.get('capture_rc')==0 and metadata.get('campaign_rc') in (0,1)
        and len(command)>=3 and command[2]==Path(campaign).name
        and len(capture_command)==5 and capture_command[2:4]==['DSLogic U3Pro32','60']
        and Path(capture_command[-1]).resolve()==(Path(capture_directory)/'capture.raw').resolve()
        and len(starts)==len(ends)==1 and isinstance(lo,(int,float)) and isinstance(hi,(int,float))
        and int(starts[0])<=lo*1_000_000<hi*1_000_000<=int(ends[0]))
    if not valid:raise ValueError('capture does not enclose selected campaign')
    return True


def records(data, name, fields):
    tag = b'[AUDIOPCM] '+name.encode()+b' '
    keys = fields.split()
    pattern = re.escape(tag)+b' '.join(k.encode()+rb'=(-?\d+)' for k in keys)+rb' irq=0\r?\n'
    found = re.findall(pattern, data)
    if len(found) != data.count(tag):
        raise ValueError('malformed '+name)
    return [dict(zip(keys,map(int,row))) for row in found]


def board(data, channel, node, rate=1_000_000):
    header = records(data,'GPIO_TRACE','version node session parent stream epoch id instant count edges fault restored')
    edge = records(data,'GPIO_EDGE','ordinal kind frame level before after')
    tx = records(data,'GPIO_TX','frame generated submitted ticket result mapped raw counter enter done before after edge')
    rx = records(data,'GPIO_RX','frame seen consumed sequence received enter done edge')
    if len(header)!=1:raise ValueError('one trace required')
    h=header[0]
    if not (h['version']==h['session']==h['restored']==1 and h['node']==node and
            all(0<h[k]<2**32 for k in ('parent','stream','epoch','id')) and
            0<=h['instant']<2**30 and h['fault']==0 and h['count']==8):
        raise ValueError('invalid/faulted trace identity')
    samples=channel['first_edge_samples']
    if not (channel['initial']==0 and 2<=len(edge)==h['edges']==channel['edge_count']==len(samples)<=20):
        raise ValueError('missing/extra capture edge')
    if len(tx)!=8 or len(rx)!=8 or [r['frame'] for r in tx]!=list(range(32,257,32)) or [r['frame'] for r in rx]!=list(range(32,257,32)):
        raise ValueError('complete ordered frame slots required')
    for i,e in enumerate(edge):
        if not (e['ordinal']==i+1 and e['level']==(i+1)%2 and 0<e['before']<=e['after']):
            raise ValueError('invalid edge ledger')
        if i and (e['before']<=edge[i-1]['after']+4 or samples[i]<=samples[i-1]):
            raise ValueError('unordered/too-close edges')
    if edge[0]['kind']!=0 or edge[0]['frame'] or edge[-1]['level']:
        raise ValueError('missing start/low termination')
    referenced={1}
    def claim(index,kind,frame,earliest):
        if index in referenced or not 1<=index<=len(edge):raise ValueError('duplicate/invalid marker ordinal')
        e=edge[index-1]
        if (e['kind'],e['frame'])!=(kind,frame) or e['before']<earliest:raise ValueError('marker identity/time mismatch')
        referenced.add(index)
    for t in tx:
        if not 0<=t['counter']<2**64 or not 0<=t['ticket']<2**32:raise ValueError('TX identity range')
        if any(t[k] not in (0,1) for k in ('generated','submitted','mapped','raw')):raise ValueError('TX flags')
        if not t['generated']:
            if any(t[k] for k in t if k!='frame'):raise ValueError('unproduced TX metadata')
            continue
        if not (0<t['enter']<=t['done']<=t['before']<=t['after'] and t['submitted']):raise ValueError('TX timestamps/submission')
        claim(t['edge'],1,t['frame'],t['done'])
        if t['before']<edge[t['edge']-1]['after']:raise ValueError('submit precedes generation marker')
        if (t['result']==0)!=(t['ticket']>0):raise ValueError('accepted TX ticket')
        if t['mapped'] and t['result']!=0:raise ValueError('rejected TX mapped')
        if t['raw'] and not t['mapped']:raise ValueError('raw without retirement')
    tickets=[t['ticket'] for t in tx if t['submitted'] and t['result']==0]
    counters=[t['counter'] for t in tx if t['mapped'] and t['raw']]
    if len(tickets)!=len(set(tickets)) or len(counters)!=len(set(counters)):
        raise ValueError('reused TX identity')
    for r in rx:
        if r['seen'] not in (0,1) or r['consumed'] not in (0,1):raise ValueError('RX flags')
        if not r['seen']:
            if any(r[k] for k in r if k!='frame'):raise ValueError('unreceived RX metadata')
            continue
        if not (r['received']>0 and 0<=r['sequence']<=65535):raise ValueError('RX metadata')
        if r['consumed']:
            if not r['received']<=r['enter']<=r['done']:raise ValueError('consume precedes formal RX')
            claim(r['edge'],2,r['frame'],r['done'])
        elif r['edge'] or r['enter'] or r['done']:raise ValueError('unconsumed marker')
    if edge[-1]['kind']==3:
        if edge[-1]['frame']:raise ValueError('invalid close marker')
        referenced.add(len(edge))
    if referenced!=set(range(1,len(edge)+1)):raise ValueError('orphan edge')
    # Joint feasibility of a single affine local-clock mapping over this short
    # capture. Each edge lies inside its before/after bracket; local timestamp
    # rounding gets1us, LA acquisition gets one sample. Not a timebase calibration.
    q=1_000_000/rate; times=[s*q for s in samples];low,high=0.0,float('inf')
    for i,a in enumerate(edge):
        for j in range(i+1,len(edge)):
            b=edge[j];delta=times[j]-times[i]
            local_lo=b['before']-a['after']-2;local_hi=b['after']-a['before']+2
            if local_lo<=0:raise ValueError('ambiguous clock interval')
            low=max(low,(delta-2*q)/local_hi);high=min(high,(delta+2*q)/local_lo)
    if not 0<low<=high<float('inf'):raise ValueError('no consistent edge/clock mapping')
    scale=(low+high)/2
    offset_lo=max(t-q-scale*(e['after']+1) for t,e in zip(times,edge))
    offset_hi=min(t+q-scale*(e['before']-1) for t,e in zip(times,edge))
    if offset_lo>offset_hi:raise ValueError('inconsistent affine offsets')
    return dict(header=h,edges=edge,tx=tx,rx=rx,sample_edges=samples,
                clock=dict(scale_low=low,scale_high=high,ppm_low=(low-1)*1e6,ppm_high=(high-1)*1e6,
                           offset_low_us=offset_lo,offset_high_us=offset_hi,
                           scope='short-interval affine feasibility, not calibrated timebase or arbitrary drift bound'))


def pair(boards, rate=1_000_000):
    if set(boards)!={1,2}:raise ValueError('both nodes required')
    a,b=(boards[n]['header'] for n in (1,2))
    if any(a[k]!=b[k] for k in ('session','id','instant')):raise ValueError('different accepted channel sessions')
    result={}
    for node,peer in ((1,2),(2,1)):
        source,sink=boards[node],boards[peer];rows=[];excluded=[]
        for t,r in zip(source['tx'],sink['rx']):
            if not (t['generated'] and t['submitted'] and t['result']==0 and t['mapped'] and t['raw'] and r['seen'] and r['consumed']):
                excluded.append({'frame':t['frame'],'reason':'no complete accepted/retired/formal-RX/valid-consume chain'});continue
            if t['frame']!=r['frame'] or t['counter']&65535!=r['sequence']:
                raise ValueError('same-frame actual SDU counter mismatch')
            te=source['edges'][t['edge']-1];re_=sink['edges'][r['edge']-1]
            nominal=(sink['sample_edges'][r['edge']-1]-source['sample_edges'][t['edge']-1])*1_000_000/rate
            # Marker delay is bounded by task-local operation and MMIO brackets,
            # converted using each board's independently fitted nominal scale.
            gen_low=max(0,te['before']-t['done']-2)*source['clock']['scale_low']
            gen_high=(te['after']-t['enter']+2)*source['clock']['scale_high']
            consume_low=max(0,re_['before']-r['done']-2)*sink['clock']['scale_low']
            consume_high=(re_['after']-r['enter']+2)*sink['clock']['scale_high']
            q=2_000_000/rate
            rows.append(dict(frame=t['frame'],source_generation=source['header']['stream'],
                sink_generation=sink['header']['stream'],counter=t['counter'],sequence=r['sequence'],
                ticket=t['ticket'],generation_edge=t['edge'],consume_edge=r['edge'],
                nominal_gpio_interval_us=nominal,
                nominal_operation_interval_us=[nominal-q-consume_high+gen_low,nominal+q-consume_low+gen_high],
                generation_marker_delay_us=[gen_low,gen_high],consume_marker_delay_us=[consume_low,consume_high],
                source_generate_bracket_us=[t['enter'],t['done']],submit_bracket_us=[t['before'],t['after']],
                sink_formal_rx_us=r['received'],sink_consume_bracket_us=[r['enter'],r['done']]))
        result[f'{node}->{peer}']=dict(samples=rows,excluded=excluded)
    return {'scope':'sparse same-session SDU-joined digital sink timing, nominal analyzer clock only',
            'directions':result,'clock_models':{n:b['clock'] for n,b in boards.items()},
            'absolute_timebase_calibrated':False,'pad_delay_characterized':False,
            'full_acceptance':False,'latency_100ms_acceptance':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('campaign',type=Path);p.add_argument('capture_directory',type=Path)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():p.error('new output path required')
    control_output=a.output.with_name(a.output.stem+'-control-reanalysis.json')
    if control_output.exists():p.error('new control reanalysis output required')
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from pcm_profile import campaign_profile
    from pcm_session_evidence import pcm_boot_epoch
    from analyze_control import analyze
    manifest=json.loads((a.campaign/'campaign.json').read_text());campaign_profile(manifest['expected_boards'])
    capture=inspect(a.capture_directory/'capture.raw');log=(a.capture_directory/'capture.log').read_text()
    capture_enclosure(json.loads((a.capture_directory/'run.json').read_text()),log,a.campaign,a.capture_directory)
    if 'read_config=30000 value=uint64 1000000\n' not in log or 'read_config=30008 value=false\n' not in log or not re.search(r'^bytes='+str(capture['raw_bytes'])+r' ended=1 failed=0$',log,re.M):
        raise ValueError('capture configuration/completion not verified')
    # Re-evaluate actual standard session/callback evidence, not a stale report
    # or marker alone. Overall secure/TX/latency failures remain unchanged.
    control=analyze(a.campaign,result_path=control_output)
    if not control['public_pcm_pair_matches']:raise ValueError('channel transaction pair mismatch')
    required=('pcm_public_lifecycle','pcm_method_wire','pcm_service_wire','pcm_termination',
              'pcm_cleanup','pcm_rx_ownership','pcm_callback_counts','pcm_callback_digests',
              'public_pcm_boot','pcm_boot_epoch')
    boards={}
    for serial,expected in manifest['expected_boards'].items():
        if expected.get('pcm_gpio_trace_experiment') is not True:raise ValueError('not a selected trace build')
        if not all(control['boards'][serial]['checks'].get(k) is True for k in required):
            raise ValueError('formal session/callback evidence incomplete')
        channel={'23121305':24,'23121301':25}[serial]
        raw=(a.campaign/(serial+'.uart.bin')).read_bytes()[manifest.get('reset_offsets',{}).get(serial,0):]
        data,offset=pcm_boot_epoch(raw)
        if offset is None or b'APP|exception:' in raw:raise ValueError('missing/multiple boot or exception')
        boards[expected['node']]=board(data,capture['channels'][channel],expected['node'])
    result=pair(boards);result['boards']=boards
    result['formal_session_identity_verified']=True
    result['capture_encloses_selected_campaign']=True
    result['control_reanalysis_pass']=control['pass']
    result['original_control_pass']=json.loads((a.campaign/'control-result.json').read_text())['pass']
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:len(v['samples']) for k,v in result['directions'].items()}))


if __name__=='__main__':main()
