#!/usr/bin/env python3
"""Read-only controlled STOP consumer timeout; never normal DRAIN/RF/M5 PASS."""
import argparse
import hashlib
import json
from pathlib import Path
from empty_update_evidence import rows
from pcm_session_evidence import pcm_boot_epoch
from secure_pcm_evidence import _row
from stop_tail_evidence import campaign as original_campaign, board, stop_failure, FIELDS, FAILURE_FIELDS
from verify_evidence import verify

TRACE='version index result generation token records eligible consumed cancelled expired fault clock_valid scope irq'.split()
ROW='version index generation token slot seq outcome reason due_valid due_us decision_us irq'.split()
DELAY='version index injected generation token seq due_us entry_us return_us configured_us target scope irq'.split()
SCOPE='version node target configured_us streams trace scope irq'.split()


def observe(data,node,target,delay_us):
    if (type(node) is not int or type(target) is not int or node not in (1,2) or target not in (1,2) or
        type(delay_us) is not int or not 100000<delay_us<=500000 or delay_us%1000):
        raise ValueError('typed finite controlled STOP profile required')
    traces=rows(data,'CYCLE_STOP_TRACE',TRACE,('scope',),subsystem='PCM')
    decisions=rows(data,'CYCLE_STOP_TRACE_ROW',ROW,subsystem='PCM')
    delays=rows(data,'CYCLE_STOP_SLOW',DELAY,('scope',),subsystem='PCM')
    scopes=rows(data,'STOP_SLOW_SCOPE',SCOPE,('scope',),subsystem='PCM')
    tails=rows(data,'CYCLE_STOP_TAIL',FIELDS.split()+['scope'],('scope',),subsystem='PCM')
    failures=rows(data,'CYCLE_STOP_FAILURE',FAILURE_FIELDS.split()+['scope'],('scope',),subsystem='PCM')
    def packed(tag,q):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in q.items())+'\n').encode()
    checks=dict(explicit_scope=len(scopes)==1 and scopes[0]==dict(version=1,node=node,target=target,
        configured_us=delay_us,streams=2,trace=1,scope='controlled-task-consumer',irq=0),
        two_owned_traces=len(traces)==len(delays)==len(tails)==len(failures)==2,
        complete_dispositions=False,no_orphan_rows=False)
    cycles=[];used=0
    if checks['two_owned_traces']:
        checks['two_owned_traces']=([q['index'] for q in traces]==[0,1] and [q['index'] for q in delays]==[0,1] and
            0<tails[0]['generation']<tails[1]['generation'] and 0<tails[0]['token']<tails[1]['token'])
        for i,(h,d,t,f) in enumerate(zip(traces,delays,tails,failures)):
            group=[q for q in decisions if q['index']==i];used+=len(group)
            old=board(packed('STOP_TAIL',t),retained=i==0)
            first=stop_failure(packed('STOP_TAIL',t)+packed('STOP_FAILURE',f))
            common={k:v for k,v in old['checks'].items() if k!='policy_result'}
            key=(t['generation'],t['token'])
            c=dict(original_common_stop_checks=all(common.values()),trace_identity=(h['version']==1 and h['result']==0 and
                h['scope']=='core-slot-outcomes-before-START' and (h['generation'],h['token'])==key and
                h['fault']==h['irq']==0 and h['clock_valid']==1 and h['eligible']==t['eligible'] and
                0<=h['records']==h['eligible']<=12 and len(group)==h['records']),
                complete_unique_rows=([q['slot'] for q in group]==list(range(len(group))) and
                    len({q['seq'] for q in group})==len(group)),
                row_identity_and_original_axis=True,exact_outcome_counts=False,controlled_result=False,
                first_failure_preserved=False)
            for q in group:
                c['row_identity_and_original_axis'] &= (q['version']==1 and q['index']==i and
                    (q['generation'],q['token'])==key and q['irq']==0 and 0<=q['seq']<65536 and
                    q['due_valid']==1 and 0<q['due_us']<2**64 and
                    t['accepted_us']<=q['decision_us']<=t['tail_done_us']<=t['completed_us']<2**64 and
                    q['outcome'] in (1,2,3) and 0<=q['reason']<=7)
            anchors=[q for q in group if q['outcome']==1 and
                (q['due_us'],q['decision_us'])==(t['consume_due_us'],t['consume_us'])]
            c['row_identity_and_original_axis'] &= len(anchors)==(1 if group else 0)
            if len(anchors)==1:
                anchor=anchors[0]
                for q in group:
                    delta=(q['seq']-anchor['seq'])&65535
                    if delta>=32768:delta-=65536
                    c['row_identity_and_original_axis'] &= delta!=-32768 and q['due_us']==anchor['due_us']+delta*10000
            counts={k:sum(q['outcome']==v for q in group) for k,v in [('consumed',1),('cancelled',2),('expired',3)]}
            c['exact_outcome_counts']=(all(counts[k]==h[k] for k in counts) and h['consumed']==t['consumed'] and
                h['cancelled']==t['cancel_after'] and h['expired']==t['expired'] and sum(counts.values())==t['eligible'])
            delay_common=(d['version']==1 and d['index']==i and d['target']==target and
                d['configured_us']==delay_us and d['scope']=='controlled-task-delay' and d['irq']==0)
            if node==target:
                consumed=[q for q in group if q['outcome']==1]
                c['controlled_result']=(delay_common and d['injected']==1 and (d['generation'],d['token'])==key and
                    t['eligible']>1 and t['policy']==0 and t['result']==-8 and t['expired']==0 and t['consumed']==1 and
                    t['cancel_after']==t['eligible']-1 and len(consumed)==1 and
                    t['accepted_us']<=d['entry_us']<t['deadline_us']<=d['return_us']<=t['tail_done_us'] and
                    d['entry_us']>=d['due_us']>0 and d['return_us']-d['entry_us']>=delay_us and
                    all(q['reason']==(4 if q['outcome']==1 else 3) and q['decision_us']>=d['return_us'] and
                        (q['outcome']!=1 or (q['seq'],q['due_us'])==(d['seq'],d['due_us'])) for q in group))
                c['first_failure_preserved']=(first['first_decision_proved'] and f['seen']==t['eligible'] and
                    f['overflow']==t['eligible']-1 and f['reason']==4 and len(consumed)==1 and
                    (f['seq'],f['frame_due_us'],f['decision_us'])==
                    (consumed[0]['seq'],consumed[0]['due_us'],consumed[0]['decision_us']))
            else:
                c['controlled_result']=(delay_common and d['injected']==0 and
                    all(d[k]==0 for k in ('generation','token','seq','due_us','entry_us','return_us')) and
                    old['checks']['policy_result'] and t['policy']==0 and
                    all(q['outcome']==1 and q['reason']==0 and q['due_us']<=q['decision_us']<t['deadline_us'] for q in group))
                c['first_failure_preserved']=first['evidence_complete'] and f['seen']==f['overflow']==0
            cycles.append(dict(checks=c,trace=h,rows=group,delay=d,tail=t,original_first_failure=first,
                controlled_trial_pass=all(c.values())))
        checks['complete_dispositions']=all(q['controlled_trial_pass'] for q in cycles)
        checks['no_orphan_rows']=used==len(decisions)
    return dict(version=2,checks=checks,cycles=cycles,controlled_trial_pass=all(checks.values()),
        nonempty_control_tail_exercised=node!=target and any(c['trace']['eligible'] for c in cycles),
        normal_drain_pass=node!=target and all(checks.values()),
        scope='local controlled consumer deadline and resource test; original timeout/overflow retained',full_acceptance=False)


def campaign(path):
    path=Path(path);meta=json.loads((path/'campaign.json').read_text());original=original_campaign(path)
    boards={};profiles=[]
    for serial,e in meta['expected_boards'].items():
        m=json.loads((Path(e['build'])/'manifest.json').read_text())
        keys=('pcm_stop_slow_version','pcm_stop_slow_node','pcm_stop_slow_us')
        p=tuple(e.get(k) for k in keys)
        if any(type(v) is not int for v in p) or p!=tuple(m.get(k) for k in keys) or p[0]!=1:
            raise ValueError('typed matching explicit slow STOP build/capture required')
        if not verify(Path(e['build'])/'manifest.json','build')['pass']:raise ValueError('unverified build')
        profiles.append(p)
        raw=(path/(serial+'.uart.bin')).read_bytes();data,_=pcm_boot_epoch(raw[meta.get('reset_offsets',{}).get(serial,0):])
        if hashlib.sha256(raw).hexdigest()!=original['native']['inputs'][serial]['raw_sha256']:
            raise ValueError('raw UART changed during review')
        proof=observe(data,e['node'],p[1],p[2]);old=original['boards'][serial]
        required={k:v for k,v in old['checks'].items() if k not in ('policy_result','actual_stop_failure_evidence')}
        restart={k:v for k,v in old['restart']['checks'].items() if k!='both_stop_tails'}
        proof['common_protocol_resources_pass']=all(required.values()) and all(restart.values())
        proof['controlled_trial_pass'] &= proof['common_protocol_resources_pass']
        proof['normal_drain_pass'] &= old['observation_pass']
        boards[serial]=proof
    return dict(version=2,scope=__doc__,boards=boards,original=original,
        original_control_pass=original['original_control_pass'],normal_drain_pass=original['observation_pass'],
        controlled_trial_pass=len(boards)==2 and len(set(profiles))==1 and original['native']['observation_pass'] and
            all(q['controlled_trial_pass'] for q in boards.values()),full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:result=campaign(a.campaign)
    except (OSError,ValueError,KeyError,TypeError) as error:result=dict(controlled_trial_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['controlled_trial_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
