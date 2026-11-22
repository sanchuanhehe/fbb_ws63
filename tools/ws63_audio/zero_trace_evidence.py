#!/usr/bin/env python3
"""Read-only per-zero identities/custody. Counts alone never prove per-frame RF cause."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from collections import Counter
from secure_pcm_evidence import _row
from pcm_profile import zero_trace_policy
from pcm_restart_evidence import timed_restart_observation
from host_failure_evidence import review
from business_review_evidence import decode_wire


def rows(data,tag,fields):
    marker=b'[AUDIOPCM] '+tag.encode()+b' '
    lines=[x for x in data.splitlines() if x.startswith(marker)]
    if len(lines)!=data.count(marker):raise ValueError('unframed '+tag)
    parsed=[_row(x+b'\n',tag,fields,'PCM') for x in lines]
    if any(x is None for x in parsed):raise ValueError('malformed '+tag)
    return parsed


def classify(z,e,failures):
    """Exact local witnesses only; a missing history entry remains unknown."""
    r=dict(reason='UNKNOWN_NO_MATCHING_RX_WITNESS',proven_local_mechanism=False,
        air_loss_proven=False,content_validated=bool(e['formal_seen']),later_disposition=[],unknown=[])
    clock=(0<z['planned_us']<=z['decision_before_us']<=z['decision_after_us']<=z['enter_us']<=z['return_us'])
    if not clock or not z['clock_valid']:
        r['reason']='UNKNOWN_ZERO_CLOCK';return r
    if z['radio_lost'] or z['rebuffering']:
        r.update(reason='LOCAL_RADIO_FENCE_OR_REBUFFER',proven_local_mechanism=True)
    elif z['match_state']==3:
        r.update(reason='MATCHING_PUBLIC_COPY_EXPIRED_AT_CONSUMPTION',proven_local_mechanism=True)
    elif z['match_state']==1:
        r.update(reason='MATCHING_PUBLIC_CALLBACK_PENDING',proven_local_mechanism=True)
    elif e['push_seen'] and e['native_valid']:
        if e['enqueue_after_us']<=z['decision_before_us']<e['dequeued_us']:
            r.update(reason='NATIVE_QUEUED_HOST_TAKEN_AFTER_ZERO',proven_local_mechanism=True)
        elif e['host_us']<=z['decision_before_us'] and e['push_result']==-8 and any(
                f['kind']==1 and f['parent']==z['parent'] and f['generation']==z['generation'] and f['epoch']==e['rx_epoch'] and
                f['group']==e['counter'] and f['due_us']==e['target_us'] and
                f['observed_us']<=e['host_us'] for f in failures):
            r.update(reason='HOST_TIMED_ADMISSION_REJECTED',proven_local_mechanism=True)
        else:r['reason']='UNKNOWN_NATIVE_PRESENT_PUBLIC_COPY_UNAVAILABLE'
    if e['late_seen']:
        r['later_disposition'].append(dict(kind='PUBLIC_OLD_SEQUENCE_REJECTED',at_us=e['late_us'],
            after_zero=e['late_us']>=z['decision_before_us']))
    if e['formal_seen']:
        r['later_disposition'].append(dict(kind='VALIDATED_FORMAL_APPLICATION_CALLBACK',at_us=e['formal_us'],
            after_zero=e['formal_us']>=z['decision_before_us']))
    if not r['proven_local_mechanism']:r['unknown'].append('No unique pre-zero local mechanism witness; no RX witness is not proof of RF loss.')
    return r


def read_trace(data,parent,archive,counts,failures,result,cycle=None):
    """Shared raw schema/ownership checks; caller supplies real lifetime evidence."""
    h=_row(data,'ZERO_SCOPE','version parent seen records overflow invalid saturated history_overwrites capacity history_capacity match_window_us retired irq','PCM')
    txh=_row(data,'ZERO_TX_SCOPE','version parent seen records overflow capacity retired irq','PCM')
    if not h or not txh or any(x['version']!=1 or x['parent']!=parent or x['capacity']!=32 or x['retired']!=1 or x['irq'] for x in (h,txh)):
        raise ValueError('unique retired zero/tx scope required')
    if any(not 0<=x[k]<2**32 for x in (h,txh) for k in ('seen','records','overflow')) or any(
            not 0<=h[k]<2**32 for k in ('invalid','history_overwrites')) or h['saturated'] not in (0,1):
        raise ValueError('bounded unsigned scope counters required')
    if h['history_capacity']!=16 or h['match_window_us']!=1000000 or h['seen']!=sum(counts.values()) or h['records']>32 or h['seen']!=h['records']+h['overflow']:
        raise ValueError('zero capacity/count/lifetime mismatch')
    zs=rows(data,'ZERO_ROW','version parent slot generation seq planned_us decision_before_us decision_after_us enter_us return_us callback clock_valid match_state used_before used_after radio_lost rebuffering skipped irq')
    es=rows(data,'ZERO_CHAIN','version parent slot generation seq native_valid push_seen counter native_epoch rx_epoch enqueue_before_us enqueue_after_us dequeued_us target_us host_us push_result formal_seen formal_us late_seen late_us irq')
    tx=rows(data,'ZERO_TX','version parent slot generation ticket source_index result scheduled_us generated_us deadline_us completed_us window_valid counter stage native_called native_accepted irq')
    if len(zs)!=len(es) or len(zs)!=h['records'] or len(tx)!=txh['records'] or txh['seen']!=len(tx)+txh['overflow'] or len(tx)>32:
        raise ValueError('complete bounded rows required')
    seen=Counter()
    for i,(z,e) in enumerate(zip(zs,es)):
        if any(q['version']!=1 or q['slot']!=i or q['parent']!=parent or q['irq'] for q in (z,e)) or any(e[k]!=z[k] for k in ('generation','seq')):
            raise ValueError('zero row/chain slot/owner mismatch')
        gen=z['generation']
        if gen not in archive or not 0<=z['seq']<65536 or not 0<=z['used_after']<=z['used_before']<=12 or z['match_state'] not in (0,1,2,3):
            raise ValueError('zero generation/cache state mismatch')
        if any(z[k] not in (0,1) for k in ('callback','clock_valid','radio_lost','rebuffering')) or z['callback']!=1:
            raise ValueError('actual sink callback and boolean metadata required')
        times=[z[k] for k in ('planned_us','decision_before_us','decision_after_us','enter_us','return_us')]
        if any(not 0<=v<2**64 for v in times) or not 0<=z['skipped']<2**64 or z['clock_valid']!=int(times[0]>0 and times==sorted(times)):
            raise ValueError('zero clock-valid flag differs from raw timestamps')
        if any(e[k] not in (0,1) for k in ('native_valid','push_seen','formal_seen','late_seen')):raise ValueError('chain flags')
        if any(not 0<=e[k]<2**64 for k in ('counter','enqueue_before_us','enqueue_after_us','dequeued_us','target_us','host_us','formal_us','late_us')):
            raise ValueError('bounded unsigned chain metadata required')
        if e['native_valid'] and not e['push_seen']:raise ValueError('native validity without a matching stage')
        if e['push_seen']:
            a=archive[gen]
            if e['native_epoch']!=a['native_epoch'] or e['rx_epoch']!=a['rx_epoch'] or e['counter']&65535!=z['seq']:
                raise ValueError('native/RX epoch mapping or exact counter mismatch')
            if e['native_valid'] and not 0<e['enqueue_before_us']<=e['enqueue_after_us']<=e['dequeued_us']<=e['host_us']:
                raise ValueError('native queue clock chronology')
        if e['formal_seen'] and (not e['formal_us'] or e['push_seen'] and e['formal_us']<e['host_us']):raise ValueError('formal chronology ambiguous')
        if e['late_seen'] and not e['late_us']:raise ValueError('late disposition clock absent')
        local=classify(z,e,failures);seen[gen]+=1
        result['zeros'].append(dict(record=z,chain=e,attribution=local))
    if not h['overflow'] and dict(seen)!={g:n for g,n in counts.items() if n}:raise ValueError('per-stream zero coverage mismatch')
    if h['invalid']<sum(not z['record']['clock_valid'] for z in result['zeros']):raise ValueError('clock errors missing from scope')
    for i,t in enumerate(tx):
        if t['version']!=1 or t['parent']!=parent or t['slot']!=i or t['generation'] not in archive or not 0<t['ticket']<2**32 or not 0<=t['source_index']<2**32 or t['irq']:
            raise ValueError('TX source owner/slot mismatch')
        if t['result'] in (0,-14) or not 0<t['scheduled_us']<=t['generated_us']<=t['completed_us'] or t['deadline_us']<=t['scheduled_us']:
            raise ValueError('TX failure identity/time/outcome mismatch')
        if any(t[k] not in (0,1) for k in ('window_valid','native_called','native_accepted')) or t['stage'] not in range(4):raise ValueError('TX window flags')
        if not 0<=t['counter']<2**64:raise ValueError('TX counter range')
        if not t['window_valid'] and t['counter'] or t['native_called'] and (not t['window_valid'] or t['stage']!=3):raise ValueError('TX target availability mismatch')
    outcome=_row(data,'TX_OUTCOME','completed unconfirmed expired cancelled failed irq','PCM')
    if not outcome or txh['seen']!=outcome['expired']+outcome['cancelled']+outcome['failed']:raise ValueError('TX public outcomes do not close')
    result.update(parent=parent,scope_record=h,tx_scope=txh,tx_failures=tx,
        observation_pass=not(h['overflow'] or h['invalid'] or h['saturated'] or txh['overflow']),
        per_zero_mechanisms=Counter(z['attribution']['reason'] for z in result['zeros']))
    if not result['observation_pass']:result['error']='bounded observation overflow/invalid/saturation; per-zero closure incomplete'
    if cycle is not None:result["cycle"]=cycle


def board(data,m):
    result=dict(observation_pass=False,full_acceptance=False,zeros=[],tx_failures=[],scope=__doc__)
    try:
        if zero_trace_policy(m)!=1:raise ValueError('explicit zero trace version1 required; historical counts are not per-zero evidence')
        if data.count(b'[AUDIOCTRL] BOOT ')!=1 or data.count(b'[AUDIOPCM] BOOT ')!=1:raise ValueError('one selected boot required')
        cycle=timed_restart_observation(data,m['control_node'],m['pcm_format'],
            start_budget_version=m['pcm_start_budget_version'],cold_control_version=m['pcm_cold_control_version'],
            pending_start_version=m['pcm_pending_start_rx_version'],native_custody_version=m.get('native_rx_custody_version',0),cycle_reject_version=m.get('pcm_cycle_tx_reject_version',0))
        if not cycle['observation_pass'] or not cycle['child_install']['observation_pass']:raise ValueError('complete normal lifecycle/child evidence required')
        parents={r['parent'] for r in cycle['timing']['records']['CYCLE_TIME']}
        if len(parents)!=1:raise ValueError('one parent required')
        parent=parents.pop();archive={r['generation']:r for r in cycle['records']['CYCLE_NATIVE']}
        child=cycle['child_install']['records']['child']
        if child['generation']!=parent or any(a['parent']!=parent or a['native_epoch']!=child['epoch'] for a in archive.values()):
            raise ValueError('local native epoch/child installation mismatch')
        counts={r['generation']:r['zero'] for r in cycle['timing']['records']['CYCLE_RX']}
        failure=review(data,m,parent)
        if not failure['observation_pass']:raise ValueError('owned R1 review required')
        read_trace(data,parent,archive,counts,failure['failure']['records']['failures'],result,cycle)
    except (KeyError,ValueError,TypeError) as error:result['error']=str(error)
    return result


def pair(g,t,gm,tm):
    result=dict(scope=__doc__,full_acceptance=False,per_zero_complete_causation=False)
    result['boards']={'g':board(g,gm),'t':board(t,tm)}
    result['observation_pass']=all(x['observation_pass'] for x in result['boards'].values())
    try:
        if gm.get('control_node')!=1 or tm.get('control_node')!=2:raise ValueError('explicit G/node1 T/node2 required')
        wires=[]
        for data in (g,t):
            w=re.findall(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_READY [^\r\n]* wire=([0-9a-f]{112}) map=([0-9a-f]{20})\r?$',data,re.M)
            if len(w)!=1:raise ValueError('one normal wire/map required')
            wires.append(w[0])
        if wires[0]!=wires[1]:raise ValueError('same accepted ISO group required')
        result['wire_identity']=decode_wire(wires[0][0].decode())
        for side,peer in (('g','t'),('t','g')):
            own=result['boards'][side];other=result['boards'][peer]
            if not own['observation_pass'] or not other['observation_pass']:continue
            cs=own['cycle']['timing']['records']['CYCLE_TIME'];ps=other['cycle']['timing']['records']['CYCLE_TIME']
            mapping={a['generation']:b['generation'] for a,b in zip(cs,ps)}
            if len(cs)!=len(ps) or len(mapping)!=len(cs):raise ValueError('normal cycle index mapping required')
            for z in own['zeros']:
                r=z['record'];e=z['chain'];peergen=mapping[r['generation']]
                # With no exact observed extended counter, retain low16 matches
                # only as candidates. Never guess wrap era from adjacent pulses.
                candidates=[x for x in other['tx_failures'] if x['generation']==peergen and x['window_valid'] and
                    x['counter']&65535==r['seq'] and (not e['push_seen'] or x['counter']==e['counter'])]
                z['peer_tx_candidates']=candidates
                z['peer_counter_match_kind']='EXACT_OBSERVED_COUNTER' if e['push_seen'] and e['native_valid'] else 'LOW16_CANDIDATE_ONLY'
                if candidates:z['attribution']['unknown'].append('Peer intended-window failure is not proof of exclusive cause or RF transmission; no cross-board timestamp subtraction.')
    except (KeyError,ValueError,TypeError) as error:result.update(observation_pass=False,error=str(error))
    return result


def default_board(data,expected,dim,mapped):
    """Default profile uses real single-lifetime evidence, never fabricated cycles."""
    result=dict(observation_pass=False,full_acceptance=False,zeros=[],tx_failures=[],scope=__doc__)
    try:
        if zero_trace_policy(expected)!=2:raise ValueError('explicit default zero trace version2 required')
        if not (mapped['observation_complete'] and dim['report_contract']['observation_consistent'] and
            dim['source_contract']['observation_consistent'] and dim['application_delivery']['observed'] and dim['safe_retirement']['pass']):
            raise ValueError('complete formal lifetime/map/source/retirement context required')
        scope=_row(data,'ZERO_DEFAULT_SCOPE','version parent session generation retired irq','PCM')
        capture=_row(data,'REPORT_CAPTURE','version parent session captured_us stored capacity dropped irq','PCM')
        epoch=_row(data,'PERIODIC_PUSH_CAUSES','version parent stream epoch archived irq','PCM')
        identity=mapped['header'];run=dim['source_contract']['runtime']['source']
        parent,generation=identity['parent'],run['generation']
        if (not all((scope,capture,epoch)) or scope['version']!=1 or scope['retired']!=1 or scope['irq']!=0 or
            scope['protocol_target']!='NONE' or scope['tx_window']!='UNOBSERVED' or
            scope['parent']!=parent or scope['generation']!=generation or scope['session']!=capture['session'] or
            not 0<scope['session']<2**32 or epoch['version']!=1 or epoch['parent']!=parent or
            epoch['stream']!=generation or epoch['archived']!=1 or epoch['irq']!=0 or not 0<epoch['epoch']<2**32):
            raise ValueError('default scope/report/stream/RX epoch mismatch or invented target')
        ownership=dim['report_contract']['legacy_ownership']['rows']
        if (ownership['RX_PERIODIC_TOTAL']['epochs']!=1 or ownership['RX_PERIODIC_TOTAL']['active']!=0 or
            ownership['RX_RADIO_DELIVERY']['lost'] or ownership['RX_RADIO_DELIVERY']['resyncs']):
            raise ValueError('default v2 cannot infer old RX epochs across loss/recovery')
        # Native installation epoch and RX admission epoch are distinct IDs.
        archive={generation:dict(native_epoch=identity['child'],rx_epoch=epoch['epoch'])}
        result.update(default_scope=scope,epoch_binding=archive,counts=dim['digital_consumption'])
        read_trace(data,parent,archive,{generation:dim['digital_consumption']['zero']},[],result)
        if any(z['chain']['target_us'] for z in result['zeros']) or any(
            t['window_valid'] or t['counter'] or t['native_called'] or t['native_accepted'] or t['stage'] for t in result['tx_failures']):
            raise ValueError('default metadata cannot supply a protocol target or TX window')
        begin=data.find(b'[AUDIOPCM] REPORT_EMIT_BEGIN ')
        retired=dim['report_contract']['retired_scope']
        positions=[data.find(b'[AUDIOPCM] '+tag+b' ') for tag in (b'ZERO_DEFAULT_SCOPE',b'ZERO_SCOPE',b'ZERO_TX_SCOPE')]
        all_rows=[m.start() for m in re.finditer(rb'^\[AUDIOPCM\] ZERO_(?:ROW|CHAIN|TX) ',data,re.M)]
        if not (len(retired)==1 and data.find(b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE ')==retired[0]['_at'] and
            0<=retired[0]['_at']<positions[0]<positions[1]<positions[2]<begin and all(positions[1]<p<begin for p in all_rows)):
            raise ValueError('default zero export is outside its retired report boundary')
    except (KeyError,ValueError,TypeError) as error:result.update(observation_pass=False,error=str(error))
    return result


def default_campaign(path):
    from pcm_review import review as pcm_review
    from channel_map_evidence import campaign as map_campaign
    from pcm_session_evidence import pcm_boot_epoch
    path=Path(path).resolve();m=json.loads((path/'campaign.json').read_text())
    if any(zero_trace_policy(e)!=2 for e in m['expected_boards'].values()):
        raise ValueError('campaign requires explicit matching default zero trace2 builds')
    dim=pcm_review(path);maps=map_campaign(path);boards={}
    for sn,e in m['expected_boards'].items():
        raw=(path/(sn+'.uart.bin')).read_bytes();data,offset=pcm_boot_epoch(raw[m.get('reset_offsets',{}).get(sn,0):])
        if offset is None or hashlib.sha256(data).hexdigest()!=dim['inputs'][sn]['selected_sha256']:
            raise ValueError('default zero reset epoch changed or ambiguous')
        boards[sn]=default_board(data,e,dim['boards'][sn],maps['boards'][sn])
    return dict(scope='default320B single-lifetime per-zero raw evidence only; no RF or M0-M5 acceptance',
        source=str(path),boards=boards,inputs=dim['inputs'],legacy_total_pass=dim['legacy_total_pass'],
        legacy_control_sha256=dim['legacy_control_sha256'],pair_live_map=maps['pair'],
        observation_pass=bool(maps['pair']['observation_pass'] and all(b['observation_pass'] for b in boards.values())),
        per_zero_complete_causation=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('g_selected',type=Path,nargs='?');p.add_argument('t_selected',type=Path,nargs='?')
    p.add_argument('--g-build',type=Path);p.add_argument('--t-build',type=Path);p.add_argument('--campaign',type=Path);a=p.parse_args()
    if a.campaign:
        if any(v is not None for v in (a.g_selected,a.t_selected,a.g_build,a.t_build)):p.error('--campaign cannot be combined with timed-v1 raw/build arguments')
        try:x=default_campaign(a.campaign)
        except (OSError,ValueError,KeyError,TypeError) as error:x=dict(observation_pass=False,error=str(error),full_acceptance=False)
        print(json.dumps(x,indent=2));return 0 if x['observation_pass'] else 1
    if any(v is None for v in (a.g_selected,a.t_selected,a.g_build,a.t_build)):p.error('timed-v1 requires two selected UARTs and both builds; default-v2 requires --campaign')
    g=a.g_selected.read_bytes();t=a.t_selected.read_bytes();gm=json.loads((a.g_build/'manifest.json').read_text());tm=json.loads((a.t_build/'manifest.json').read_text())
    x=pair(g,t,gm,tm);x['inputs']={str(a.g_selected):hashlib.sha256(g).hexdigest(),str(a.t_selected):hashlib.sha256(t).hexdigest()}
    print(json.dumps(x,indent=2));return 0 if x['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
