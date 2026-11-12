#!/usr/bin/env python3
"""Read-only bounded OPEN cause evidence, never a map/PCM acceptance verdict."""
import argparse
import hashlib
import json
from pathlib import Path
from channel_map_evidence import _rows

SCOPE='version parent epoch role acb deadline_us checks waits first terminal last_stage last_result last_us overflow saturated irq'.split()
STAGE='version parent epoch stage count irq'.split()
SAMPLE='version parent epoch slot stage result observed_us probe sent received acked held native token_parent scope procedure serial irq'.split()
MAP='version parent epoch slot captured_us generation acb role live dead closing binding_fault map_fault timeline_fault ready revision effective count truncated approved settled pending sed_valid queued acked late failed'.split()
REFERENCE='version parent epoch slot reference reference_us invalid check_valid check_us phase reference_result record_result tx_pending tx_acked lease ingress open_held irq'.split()
STAGES=('queued','parent_snapshot','proposal','translate','LLCP_submit','peer_ACK_or_RX',
        'control_release','native_construct','native_observe','parameters','ready')


def board(data):
    scope,sv=_rows(data,'OPEN_ADMISSION_SCOPE',SCOPE)
    stages,tv=_rows(data,'OPEN_ADMISSION_STAGE',STAGE)
    samples,pv=_rows(data,'OPEN_ADMISSION_SAMPLE',SAMPLE)
    maps,mv=_rows(data,'OPEN_ADMISSION_MAP',MAP,(('lm',20),('sed',20)))
    refs,rv=_rows(data,'OPEN_ADMISSION_REFERENCE',REFERENCE)
    checks={'strict_rows':sv and tv and pv and mv and rv,'one_scope':len(scope)==1,
            'identity':False,'bounded_complete':False,'stage_accounting':False,
            'snapshot_accounting':False,'snapshot_validity':False}
    if len(scope)==1:
        h=scope[0]
        checks['identity']=(h['version']==1 and h['parent']>0 and h['epoch']>0 and
            h['role'] in (0,1) and 0<=h['acb']<256 and h['irq']==0 and
            all(q['version']==1 and q['parent']==h['parent'] and q['epoch']==h['epoch'] and q.get('irq',0)==0
                for q in stages+samples+maps+refs))
        checks['bounded_complete']=(h['overflow']==h['saturated']==0 and h['terminal']==1 and
            h['first']==int(h['waits']>0) and 0<=h['waits']<=h['checks']<2**32 and h['deadline_us']>0)
        checks['stage_accounting']=(len(stages)==len(STAGES) and
            sorted(q['stage'] for q in stages)==list(range(len(STAGES))) and
            all(0<=q['count']<2**32 for q in stages) and sum(q['count'] for q in stages)==h['checks'] and
            0<=h['last_stage']<len(STAGES) and (h['last_us']>0 if h['checks'] else h['last_us']==0))
        slots=([0] if h['first'] else [])+[1]
        checks['snapshot_accounting']=(all(sorted(q['slot'] for q in rows)==slots for rows in (samples,maps,refs)) and
            len(samples)==len(maps)==len(refs)==len(slots))
        if checks['snapshot_accounting']:
            good=True
            for p in samples:
                m=next(q for q in maps if q['slot']==p['slot']);r=next(q for q in refs if q['slot']==p['slot'])
                good &= (0<=p['stage']<len(STAGES) and p['result']<=0 and p['probe']==0 and
                    0<p['observed_us']<=m['captured_us'] and m['generation']==h['parent'] and
                    m['acb']==h['acb'] and m['role']==h['role'] and
                    all(p[k] in (0,1) for k in ('sent','received','acked','held')) and 0<=p['native']<=6 and
                    all(m[k] in (0,1) for k in ('live','dead','closing','truncated','approved','settled','pending','sed_valid')) and
                    all(r[k] in (0,1) for k in ('invalid','check_valid','tx_pending','tx_acked','lease','open_held')) and
                    0<=r['ingress']<=4 and 0<=m['count']<=4 and 0<=m['effective']<2**30 and
                    (not m['dead'] or not m['live']) and (m['live'] or not m['sed_valid']))
                if p['slot']==0:good &= p['result'] in (-4,-5,-7) and p['observed_us']<=h['last_us']
                else:good &= p['observed_us']>=h['last_us']
                if p['held']:good &= p['token_parent']==h['parent'] and p['scope']==h['epoch'] and p['procedure']>0 and p['serial']>0
                if r['check_valid']:good &= 0<r['check_us']<=m['captured_us'] and 0<=r['phase']<=5
                else:good &= all(r[k]==0 for k in ('check_us','phase','reference_result','record_result'))
                if not r['reference']:good &= r['reference_us']==0
            if h['first']:good &= samples[0]['observed_us']<=samples[-1]['observed_us']
            checks['snapshot_validity']=bool(good)
    diagnoses=[]
    for m in maps:
        r=next((q for q in refs if q['slot']==m['slot']),{})
        if m['timeline_fault']:
            diagnoses.append(dict(slot=m['slot'],kind='recorded_timeline_fault',result=m['timeline_fault'],
                last_hook_reference_result=r.get('reference_result'),last_hook_record_result=r.get('record_result'),
                caution='last checked hook is not necessarily the first origin of the sticky fault'))
        elif not m['count'] or not m['revision']:
            diagnoses.append(dict(slot=m['slot'],kind='no_trusted_timeline_at_capture'))
        elif m['pending']:
            diagnoses.append(dict(slot=m['slot'],kind='native_map_procedure_present_at_capture'))
    return dict(scope='first wait and terminal OPEN checkpoints only; no RF/map/PCM acceptance',
        observation_complete=all(checks.values()),checks=checks,header=scope,stages=stages,
        samples=samples,maps=maps,references=refs,diagnoses=diagnoses,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('selected_uart',type=Path,help='one already selected/reset-sliced UART; full raw remains separately retained')
    p.add_argument('--manifest',type=Path,help='optional exact build manifest, must declare typed fault-only admission version1')
    a=p.parse_args();raw=a.selected_uart.read_bytes();result=board(raw)
    result['input']=dict(path=str(a.selected_uart),sha256=hashlib.sha256(raw).hexdigest())
    if a.manifest:
        m=json.loads(a.manifest.read_text());v=m.get('service_channel_open_admission_version')
        result['checks']['manifest']=(type(v) is int and v==1 and m.get('service_channel_audit') is True)
        result['observation_complete']=all(result['checks'].values())
        result['manifest']=dict(path=str(a.manifest),sha256=hashlib.sha256(a.manifest.read_bytes()).hexdigest())
    print(json.dumps(result,indent=2));return 0 if result['observation_complete'] else 1


if __name__=='__main__':raise SystemExit(main())
