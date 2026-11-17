#!/usr/bin/env python3
"""Readonly local two-credit residency observations. No RF/ACK or repair claims.

Snapshot brackets begin AFTER rejected submission; IRQ exclusion serializes
software owners only. Controller descriptor words may change during sampling.
Ticket joins apply only to the selected one-PDU/one-SDU BODY baseline.
"""
import argparse
import json
from pathlib import Path
import re
from secure_pcm_evidence import _row

FIELDS={
 'TX_PRESSURE_SCOPE':'version parent generation capacity seen used overflow invalid saturated retired irq',
 'TX_PRESSURE':'slot index parent generation before_us after_us core_result native_result credits used core_q core_i core_done handle native_parent native_generation paused free queued inflight done submitted programmed returned collected irq',
 'TX_PRESSURE_CORE':'slot row state ticket generated_us submitted_us deadline_us irq',
 'TX_PRESSURE_NATIVE':'slot row state ticket generation bytes index submitted_us programmed_us returned_us deadline_us wire pd_valid pd status8 status10 retired_valid retired_result retired_status_valid retired_status8 retired_status10 irq',
 'SOURCE_REJECT':'slot generation index period_us result generated_us attempted_us observed_us tx_used credits reference_result producer_us due_us irq'}


def _rows(data,tag):
    marker=b'[AUDIOPCM] '+tag.encode()+b' '
    lines=re.findall(rb'^'+re.escape(marker)+rb'[^\r\n]+\r?$',data,re.M)
    if len(lines)!=data.count(marker):raise ValueError('malformed '+tag)
    result=[]
    for line in lines:
        r=_row(line,tag,FIELDS[tag],'PCM')
        if not r or set(r)!=set(FIELDS[tag].split()) or any(type(v) is not int for v in r.values()):raise ValueError('invalid '+tag)
        if r['irq']!=0 or any(not -2**31<=v<2**64 for v in r.values()):raise ValueError('invalid integer/context '+tag)
        result.append(r)
    return result


def observation(data):
    checks=dict(single_scope=False,bounded_complete=False,rejection_accounting=False,local_brackets=False,
        ownership_and_slots=False,cold_resources=False,identity_context=False)
    samples=[];scope=None;error=None
    try:
        scopes=_rows(data,'TX_PRESSURE_SCOPE')
        if len(scopes)!=1:raise ValueError('one pressure scope required')
        scope=scopes[0];p=scope['parent'];g=scope['generation']
        checks['single_scope']=scope['version']==1 and 0<p<2**32 and 0<g<2**32 and scope['retired']==1
        headers=_rows(data,'TX_PRESSURE');core=_rows(data,'TX_PRESSURE_CORE');native=_rows(data,'TX_PRESSURE_NATIVE')
        rejects=_rows(data,'SOURCE_REJECT');credit=_row(data,'TX_REJECT','credit full state busy expired irq','PCM')
        stats=_row(data,'STATS','tx_used rx_used credits','PCM')
        ledger=_row(data,'TX_LEDGER','generation valid submitted collected free queued inflight done irq','PCM')
        ready=_row(data,'SERVICE_CHANNEL_READY','generation epoch role handle irq','CTRL')
        source=_row(data,'SOURCE_RUN','version parent generation generated irq','PCM')
        checks['identity_context']=bool(ready and source and ready['generation']==source['parent']==p and
            source['version']==1 and source['generation']==g and 0<source['generated']<2**32 and source['generated']>=scope['seen'] and
            0<ready['epoch']<2**32 and 0<=ready['handle']<65535 and ready['role'] in (0,1) and ready['irq']==source['irq']==0 and
            all(h['handle']==ready['handle'] for h in headers))
        checks['bounded_complete']=(scope['capacity']==4 and scope['seen']==scope['used']<=4 and
            scope['overflow']==scope['invalid']==scope['saturated']==0 and
            len(headers)==scope['used'] and len(core)==len(native)==2*scope['used'])
        checks['rejection_accounting']=bool(credit and credit['irq']==0 and credit['credit']==scope['seen'] and
            len([r for r in rejects if r['result']==-5])==scope['seen'])
        checks['cold_resources']=bool(stats and ledger and stats['tx_used']==stats['rx_used']==0 and stats['credits']==2 and
            ledger['generation']==p and ledger['valid']==1 and ledger['submitted']==ledger['collected'] and
            ledger['free']==2 and ledger['queued']==ledger['inflight']==ledger['done']==ledger['irq']==0)
        brackets=owned=True
        if [h['slot'] for h in headers]!=list(range(len(headers))):raise ValueError('duplicate/out-of-order snapshots')
        if len({h['index'] for h in headers})!=len(headers):raise ValueError('duplicate source index')
        for h in headers:
            at=h['slot'];cs=[r for r in core if r['slot']==at];ns=[r for r in native if r['slot']==at]
            if sorted(r['row'] for r in cs)!=[0,1] or sorted(r['row'] for r in ns)!=[0,1]:raise ValueError('two unique slot rows required')
            rs=[r for r in rejects if r['result']==-5 and r['index']==h['index']]
            bracket=(len(rs)==1 and rs[0]['generation']==g and rs[0]['period_us']==10000 and
                0<rs[0]['generated_us']<=rs[0]['attempted_us']<=h['before_us']<=h['after_us']<=rs[0]['observed_us'] and
                rs[0]['credits']==0 and rs[0]['tx_used']==2)
            brackets &= bracket
            ok=(h['parent']==h['native_parent']==p and h['generation']==h['native_generation']==g and
                h['core_result']==h['native_result']==0 and h['credits']==0 and h['used']==2 and
                0<=h['handle']<65535 and h['paused']==0 and
                h['core_q']+h['core_i']+h['core_done']==2 and
                h['free']+h['queued']+h['inflight']+h['done']==2)
            for states,counts in ((cs,(0,h['core_q'],h['core_i'],h['core_done'])),
                                  (ns,(h['free'],h['queued'],h['inflight'],h['done']))):
                ok &= all(sum(r['state']==i for r in states)==v for i,v in enumerate(counts))
                ok &= all(0<=r['state']<=3 for r in states)
                tickets=[r['ticket'] for r in states if r['state']]
                ok &= len(tickets)==len(set(tickets)) and all(0<t<2**32 for t in tickets)
            for r in ns:
                ok &= r['retired_valid']==int(r['state']==3) and r['pd_valid'] in (0,1) and r['retired_status_valid'] in (0,1)
                ok &= all(0<=r[k]<65536 for k in ('status8','status10','retired_status8','retired_status10','pd','index'))
                if not r['state']:
                    ok &= all(v==0 for k,v in r.items() if k not in ('slot','row'))
                    continue
                ok &= (r['generation']==g and r['bytes']==323 and 0<r['submitted_us']<=h['before_us'] and
                       r['submitted_us']<r['deadline_us'] and r['pd_valid']==int(r['programmed_us']>0))
                if r['programmed_us']:ok &= r['submitted_us']<=r['programmed_us']<=h['before_us']
                if r['state'] in (1,2):ok &= r['returned_us']==r['retired_result']==r['retired_status_valid']==0
                if r['state']==1:ok &= r['programmed_us']==0
                if r['state']==2:ok &= r['programmed_us']>0
                if r['state']==3:ok &= r['submitted_us']<=r['returned_us']<=h['before_us']
                if not r['pd_valid']:ok &= r['pd']==r['status8']==r['status10']==0
                if not r['retired_status_valid']:ok &= r['retired_status8']==r['retired_status10']==0
            active=[r for r in ns if r['state']];pd=[r for r in active if r['pd_valid']]
            ok &= len({r['index'] for r in active})==len(active)
            ok &= len({r['pd'] for r in pd})==len(pd) and len({r['pd']-28*r['index'] for r in pd})<=1
            ok &= all(0<=r['pd']-28*r['index'] and r['pd']+28<=65536 for r in pd)
            classes=[];joined=set()
            for r in cs:
                if not r['state']:continue
                ok &= 0<r['generated_us']<=r['submitted_us']<=h['before_us'] and r['submitted_us']<r['deadline_us']
                matches=[n for n in ns if n['state'] and n['ticket']==r['ticket']]
                n=matches[0] if len(matches)==1 else None
                label='UNKNOWN'
                if r['state']==1 and n is None:label='PUBLIC_QUEUED'
                elif r['state']==3 and n is None:label='PUBLIC_COMPLETION_PENDING'
                elif r['state']==2 and n:
                    label={1:'NATIVE_QUEUED',2:'NATIVE_INFLIGHT',3:'NATIVE_DONE_WAITING_HOST'}[n['state']]
                    joined.add(n['ticket'])
                ok &= label!='UNKNOWN';classes.append(dict(ticket=r['ticket'],resource_state=label))
            ok &= joined=={n['ticket'] for n in ns if n['state']}
            owned &= ok
            samples.append(dict(index=h['index'],bracket_valid=bracket,ownership_valid=ok,
                snapshot_duration_us=h['after_us']-h['before_us'],resources=classes,
                header=h,public=cs,native=ns))
        checks['local_brackets']=brackets;checks['ownership_and_slots']=owned
    except (ValueError,KeyError,TypeError) as e:error=str(e)
    return dict(scope='local readonly resource residency after NO_CREDIT; software-serialized, hardware PD words not atomic',
        observation_complete=all(checks.values()) and error is None,checks=checks,scope_record=scope,samples=samples,error=error,
        header_owner_proven=False,air_result_proven=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('uart',type=Path);a=p.parse_args()
    result=observation(a.uart.read_bytes());print(json.dumps(result,indent=2));return 0 if result['observation_complete'] else 1


if __name__=='__main__':raise SystemExit(main())
