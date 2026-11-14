"""Read-only retained-stream Host failure review; never quality acceptance.

Input is one already selected UART boot and its paired build manifest. The
original owner-v1 reports are retained alongside explicit owner-v2 analysis.
No flashing, reset, device access, clock conversion or verdict relaxation.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
from pathlib import Path
from secure_pcm_evidence import _row
from wake_budget_evidence import r1_failure_observation, host_stage_observation, host_history_observation
from pcm_restart_evidence import timed_restart_observation
from pcm_session_evidence import rx_error_observation, rx_status_observation
from business_review_evidence import decode_wire


def _budget_parts(failure,history):
    """Partition observed intervals; unknown prefix/tail never becomes a callee."""
    if not failure['observation_pass'] or not history['observation_pass']:return []
    parts=[]
    for f,h,s in zip(failure['records']['failures'],failure['records']['hosts'],history['samples']):
        known=h['result']==0 and h['running']==1
        due=f['due_us'];cutoff=f['deadline_us'];end=f['observed_us']
        spans=[];cursor=h['host_enter_us'] if known else None
        def add(begin,finish,stage,name):
            before=max(0,min(finish,due)-begin)
            within=max(0,min(finish,cutoff)-max(begin,due))
            after=max(0,finish-max(begin,cutoff))
            assert before+within+after==finish-begin
            spans.append(dict(stage=stage,name=name,begin_us=begin,end_us=finish,
                before_target_us=before,target_to_cutoff_us=within,after_cutoff_us=after))
        if known:
            for interval in s['intervals']:
                if cursor<interval['begin_us']:add(cursor,interval['begin_us'],None,'UNKNOWN')
                add(interval['begin_us'],interval['end_us'],interval['stage'],interval['name'])
                cursor=interval['end_us']
            if cursor<end:add(cursor,end,None,'UNKNOWN')
        parts.append(dict(parent=f['parent'],generation=f['generation'],epoch=f['epoch'],ordinal=f['ordinal'],
            slot=f['slot'],post=h['post'],group=f['group'],target_us=due,cutoff_us=cutoff,decision_us=end,
            host_enter_minus_target_us=h['host_enter_us']-due if known else None,
            topology=('UNKNOWN' if not known else 'ENTERED_AFTER_LOCAL_CUTOFF' if h['host_enter_us']>=cutoff else
                'ENTERED_AFTER_LOCAL_TARGET' if h['host_enter_us']>=due else 'CROSSED_TARGET_IN_HOST'),
            intervals=spans,root_cause_proven=False,pure_cpu=False))
    return parts


def review(data,manifest,parent):
    if type(parent) is not int or not 0<parent<2**32:raise ValueError('explicit parent required')
    required={'pcm_timed_restart_version':1,'pcm_cycle_time_version':2,
              'pcm_receive_budget_version':1,'pcm_host_history_version':1}
    if any(type(manifest.get(k)) is not int or manifest[k]!=v for k,v in required.items()) or manifest.get('pcm_r1_failures_audit') is not True:
        raise ValueError('retained review requires explicit timed restart1/cycle2/receive1/history1/R1 paired build contract')
    current=_row(data,'RX_R1_SCOPE','generation source_generation epoch late incomplete rejected_late irq','PCM')
    if not current or current['generation']!=parent or current['irq'] or not 0<current['source_generation']<2**32:
        raise ValueError('unique current R1 owner required')
    stream=current['source_generation'];options=dict(owner_revision=2,expected_cycles=2)
    old=dict(failure=r1_failure_observation(data,parent,stream),
             history=host_history_observation(data,parent,stream))
    failure=r1_failure_observation(data,parent,stream,**options)
    stages=host_stage_observation(data,parent,stream,**options)
    history=host_history_observation(data,parent,stream,**options)
    return dict(owner_semantics_version=2,parent=parent,current_stream=stream,legacy_owner_v1=old,
        failure=failure,stages=stages,history=history,
        local_budget_parts=_budget_parts(failure,history),
        observation_pass=all(x['observation_pass'] for x in (failure,stages,history)),
        scope='exact local parent/stream/epoch/post and completed STOP receipts; call-site wall spans, not CPU/causation/RF or whole quality acceptance',
        full_acceptance=False,physical_bound_verified=False)


def native_error_pair_review(g_data,g_manifest,t_data,t_manifest):
    """Validate local owners before finding bounded event-counter candidates.

    CYCLE_NATIVE pins ISO epoch; RX epoch and the peer's local epoch may differ.
    No equality of local epochs, raw RX timestamps, or adjacent SDUs is assumed.
    """
    result=dict(observation_pass=False,full_acceptance=False,physical_simultaneity_proven=False,
        per_sdu_correspondence_proven=False,actual_error_channel=None,
        scope='bounded native error pair metadata; event equality is a candidate, not RF cause, simultaneous failure or SDU loss')
    try:
        boards={};wires={};samples={}
        for side,data,m,node in (('g',g_data,g_manifest,1),('t',t_data,t_manifest,2)):
            if (type(m.get('control_node')) is not int or m['control_node']!=node or
                    type(m.get('pcm_rx_status_version')) is not int or m['pcm_rx_status_version']!=1):
                raise ValueError('explicit G/node1 T/node2 and RX status version1 required')
            if data.count(b'[AUDIOCTRL] BOOT ')!=1 or data.count(b'[AUDIOPCM] BOOT ')!=1:
                raise ValueError('one selected PCM/control boot required')
            cycle=timed_restart_observation(data,node,m['pcm_format'],
                start_budget_version=m.get('pcm_start_budget_version',0),
                cold_control_version=m.get('pcm_cold_control_version',0),
                pending_start_version=m.get('pcm_pending_start_rx_version',0),native_custody_version=m.get('native_rx_custody_version',0))
            if not cycle['observation_pass'] or not cycle['child_install']['observation_pass']:
                raise ValueError('complete timed lifecycle and child installation required')
            child=cycle['child_install']['records']['child'];archives=cycle['records']['CYCLE_NATIVE']
            if (not archives or any(n['parent']!=child['generation'] or n['native_epoch']!=child['epoch']
                    for n in archives)):
                raise ValueError('local parent and native ISO epoch archive mismatch')
            epoch=child['epoch'];handle=child['iob']
            status=rx_status_observation(data,1,epoch,handle);errors=rx_error_observation(data)
            if (not status['distribution_complete'] or not errors['pass'] or
                    errors['headers'][0]['generation']!=epoch or
                    errors['headers'][0]['seen']!=status['header']['errors']):
                raise ValueError('complete owned status/error metadata required')
            wire=re.findall(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_READY [^\r\n]* wire=([0-9a-f]{112}) map=([0-9a-f]{20})\r?$',data,re.M)
            if len(wire)!=data.count(b'[AUDIOCTRL] SERVICE_CHANNEL_READY ') or len(wire)!=1:
                raise ValueError('unique complete normal READY wire/map required')
            wires[side]=wire[0];counts=Counter(r['status']&0xbb3f for r in errors['rows'])
            bins={r['signature']:r['count'] for r in status['bins']}
            if any(count>bins.get(signature,0) for signature,count in counts.items()):
                raise ValueError('bounded raw samples exceed full signature distribution')
            samples[side]=errors['rows'];boards[side]=dict(parent=child['generation'],native_epoch=epoch,
                handle=handle,local_rx_epochs=[n['rx_epoch'] for n in archives],
                input_sha256=hashlib.sha256(data).hexdigest(),status=status,error_samples=errors)
        if wires['g']!=wires['t']:raise ValueError('same accepted normal wire and channel map required')
        identity=decode_wire(wires['g'][0].decode());groups={}
        for side in ('g','t'):
            groups[side]=defaultdict(list)
            for row in samples[side]:groups[side][row['event']].append(row)
        candidates=[dict(event=event,g_rows=groups['g'][event],t_rows=groups['t'][event],
                        actual_error_channel=None,physical_simultaneity_proven=False,
                        event_wrap_ambiguity_excluded=False)
                    for event in sorted(groups['g'].keys()&groups['t'].keys())]
        result.update(observation_pass=True,boards=boards,event_candidates=candidates,
            normal_wire_identity={k:identity[k] for k in ('set_id','group_id','instant','group_interval','event_interval','events')},
            ready_channel_map=wires['g'][1].decode(),
            bounded_sample_count=sum(map(len,samples.values())),
            total_error_descriptors=sum(b['status']['header']['errors'] for b in boards.values()))
    except (ValueError,KeyError,TypeError) as error:result['error']=str(error)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('uart',type=Path);p.add_argument('--build',type=Path,required=True);p.add_argument('--parent',type=int,required=True)
    p.add_argument('--peer-uart',type=Path,help='optional selected T UART for bounded native error candidates; primary must be G')
    p.add_argument('--peer-build',type=Path,help='paired T build, requires --peer-uart')
    a=p.parse_args()
    if bool(a.peer_uart)!=bool(a.peer_build):p.error('--peer-uart and --peer-build must be paired')
    try:
        data=a.uart.read_bytes()
        if data.count(b'[AUDIOPCM] BOOT ')!=1 or data.count(b'[AUDIOCTRL] BOOT ')!=1:
            raise ValueError('input must contain exactly one already selected endpoint boot')
        result=review(data,json.loads((a.build/'manifest.json').read_text()),a.parent)
        if a.peer_uart:
            pair=native_error_pair_review(data,json.loads((a.build/'manifest.json').read_text()),
                a.peer_uart.read_bytes(),json.loads((a.peer_build/'manifest.json').read_text()))
            result['native_error_pair']=pair;result['observation_pass'] &= pair['observation_pass']
    except (OSError,ValueError,TypeError,KeyError) as e:
        result=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
