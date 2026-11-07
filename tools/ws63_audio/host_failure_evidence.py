"""Read-only retained-stream Host failure review; never quality acceptance.

Input is one already selected UART boot and its paired build manifest. The
original owner-v1 reports are retained alongside explicit owner-v2 analysis.
No flashing, reset, device access, clock conversion or verdict relaxation.
"""
import argparse
import json
from pathlib import Path
from secure_pcm_evidence import _row
from wake_budget_evidence import r1_failure_observation, host_stage_observation, host_history_observation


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


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('uart',type=Path);p.add_argument('--build',type=Path,required=True);p.add_argument('--parent',type=int,required=True)
    a=p.parse_args()
    try:
        data=a.uart.read_bytes()
        if data.count(b'[AUDIOPCM] BOOT ')!=1 or data.count(b'[AUDIOCTRL] BOOT ')!=1:
            raise ValueError('input must contain exactly one already selected endpoint boot')
        result=review(data,json.loads((a.build/'manifest.json').read_text()),a.parent)
    except (OSError,ValueError,TypeError,KeyError) as e:
        result=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
