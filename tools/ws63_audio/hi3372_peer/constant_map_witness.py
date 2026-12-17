#!/usr/bin/env python3
"""Supplement to the sealed selector for a single unchanged map only.

Retain the original multiple-policy failure. Prove two independent complete
projections using the unchanged selector. Do not infer a map-update policy.
There is one shared physical comparison ledger, including failed attempts.
"""
import argparse
from itertools import product
import hashlib
import json
import os
from pathlib import Path
import resource
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import retired_compare as device
import media_evidence as events

s = device.selector
check = device.require
SEAL = 'f1d0bf3a31c397d8239209ea9d64eca1f213eb94360739fa6698867ea82c56bc'
FREEZE = 'ed6b744bc1029b034c042c4b94916b356ed679f600b8707472fe725b1e997b97'
SHAPES = ('and','merge')
POLICIES = ('follow','hold')


def projections(table, timeline):
    """Require a single constant map with equal predictions even in uncaptured slots."""
    check(len(timeline)==1 and timeline[0]['event']==0 and timeline[0]['revision']>0, 'transition')
    check(table and [row['event'] for row in table]==list(range(len(table))) and all(
        row['revision']==timeline[0]['revision'] for row in table), 'incomplete map')
    check(all(set(r['g_rf'])=={f'{p}_{d}' for p in POLICIES for d in SHAPES} for r in table),
          'unknown alternatives')
    frequencies={}
    for d in SHAPES:
        a,b=(list(s.ft.locations(table,p+'_'+d)) for p in POLICIES)
        check(a==b and len(a)==2*len(table),'nonidentical slots')
        frequencies[d]=a
    check(frequencies['and']!=frequencies['merge'],'indistinct shape hypotheses')
    # Both complete catalogs go through all of the original holdout and gap checks.
    return [[dict(row,g_rf={p+'_'+d:row['g_rf'][p+'_'+d] for d in SHAPES})
             for row in table] for p in POLICIES]


def same_slot(solutions):
    """All unmodified classifier results must be accounted for at every position."""
    check(len(solutions)==2,'not a pair of projections')
    a,b=solutions
    check(a['assignment']==b['assignment'] and a['assignment'] and
          any({a['policy'],b['policy']}=={'follow_'+d,'hold_'+d} for d in SHAPES),
          'distinct physical assignments')
    return a['assignment']


def constant_direction(rows,empty,table,timeline,start):
    catalogs=projections(table,timeline)
    try:
        s.direction(rows,empty,table,start)
    except ValueError as exc:
        check(str(exc)=='no unique complete primary schedule','different initial failure')
    else:
        raise ValueError('original selector did not report duplicate policies')
    cases=0
    timings=[[g['views'][0],g['views'][-1]] if len(g['scans'])>1 else [g['views'][0]] for g in rows]
    for choice in product(*timings):
        for series in (list(choice),sorted([*choice,*empty],key=lambda v:v['start'])):
            for folded in (False,True):
                original=same_slot(s.ft.align(series,table,folded=folded))
                for catalog in catalogs:
                    fit=s.ft.align(series,catalog,folded=folded)
                    check(len(fit)==1 and fit[0]['assignment']==original,'lost slot')
                cases+=1
    follow,hold=[s.direction(rows,empty,t,start) for t in catalogs]
    check(follow==hold,'different holdout or gap constraints')
    return follow,cases


def local_tx(raw,tx,stats,ledger,event):
    check(tx['rows'],'no T timing reference')
    first=tx['rows'][0]
    check(first['ordinal']==1 and first['valid'] and first['length']==s.SIZE and
          first['event']==first['base']==first['sed76'],'unknown first packet')
    start=events.tx_pd_startup(raw)
    check(start['complete'] and start['handle']==1 and start['epoch']==1,'T startup')
    candidates=[x for x in start['samples'] if x['event']==event]
    check(len(candidates)==1 and sum(x['event']==event for x in ledger)==1,'not a single startup TX')
    sample=candidates[0]
    check(all(sample['checks'][k] for k in ('address','length','selected','slot_budget')),'incomplete TX')
    ticket=sample['ticket']
    check(1<=ticket<=4,'outside recorded startup')
    mask=1<<(ticket-1)
    check(stats['used'] & stats['selected'] & stats['unchanged'] & mask,'unmeasured TX')
    row=ledger[ticket-1]
    descriptor=sample['descriptor']
    address=descriptor['f']
    s.fields(row,ticket=ticket,event=event,pd=descriptor['pd'],head=descriptor['pd'],flags=255)
    s.fields(descriptor,parent=1,source=1,handle=1,armed=1,prog24=s.SIZE,prog4=address,p0=address-2)
    s.fields(sample['words'],w4=address,w24=s.SIZE,ctx=0,retire_event=row['retire_event'])
    s.fields(sample['installed'],cb=event,event=event,head=row['pd'],end=row['pd'],sed100=26,sed156=13)
    s.fields(sample['native'],wire=event,packet=event+1,event=event,result=-14,ticket=ticket,bytes=320)
    s.fields(tx['rows'][ticket-1],ordinal=ticket,event=event,offset=row['pd'],base=event,sed76=event,
             valid=True,length=s.SIZE,child='AES',tx_sn=0)
    return dict(event=event,ticket=ticket,pd=row['pd'],offset=address,p0=address-2,
                unconfirmed=True,wire=event,packet=event+1,retire_event=row['retire_event'])


def check_original_files():
    pins=device.RESULT/'frozen-before-start.sha256'
    check(hashlib.sha256(s.regular(pins).read_bytes()).hexdigest()==FREEZE,'changed freeze')
    for line in pins.read_text().splitlines():
        digest,relative=line.split('  ',1)
        check(hashlib.sha256(s.regular(device.coupler_rf.ROOT/relative).read_bytes()).hexdigest()==digest,
              'changed source or evidence')


def evidence():
    check_original_files()
    spec=device.capture_inputs(SEAL)
    a=s.Sealed(spec)
    plan=s.plan_gate(a)
    s.fields(plan,vendor_receipt_version=1,rf_selection_sha256=hashlib.sha256(s.regular(s.__file__).read_bytes()).hexdigest())
    ident,table,tx,h0=s.member(a,plan)
    raw=device.active_uart(a.file(s.T+'23121309.uart.bin').read_bytes(),a.row(s.T+'result.json'),
                           a.row(s.T+'announce-request.json'))
    stats,ledger=device.terminal(raw)
    mapped=s.media.cdc.rx_edge.replay_window(raw,plan)
    check(mapped['events']==len(table)==113 and s.ft.predict(mapped)==table,'missing events')
    iq=s.receiver(a,plan,spec)
    views=s.ft.dual_scan(iq,ident,2)
    rows=s.selected_rows(views,iq,ident)
    selected,n=s.choose(rows)
    start,mhz=selected['scans'][0],selected['bin_mhz']
    empty=[v for v in views if v['channel']==1 and v['status']=='empty_control']
    for v in empty:
        s.check_view(iq[1],v,ident,control=True)
    (event,lead,models),checks=constant_direction(rows,empty,table,mapped['timeline'],start)
    check(0<=(event-tx['rows'][0]['event'])*plan['interval_us']<plan['receive_first_us'],'late T window')
    found={}
    for v in selected['views']:
        ch=v['channel']
        hits=s.media.following_window(iq[ch],lead,event,mhz,ident['sync'])['hits']
        check(len(hits)==1 and hits[0]['scan']==start,'ambiguous following-slot check')
        found[ch]=s.check_view(iq[ch],v,ident,control=False)
    check(s.np.array_equal(found[1][0],found[2][0]),'different raw words across channels')
    local=local_tx(raw,tx,stats,ledger,event)
    receipts=s._hashes(found[2][0],selected['seed'])
    check(receipts[1].hex()==found[1][1]==found[2][1],'independent unpack failed')
    public=dict(original_selector='FAIL: duplicate complete policy models', map_policy=None,
                captured_scope='one unchanged map',trial=a.root.name, map_revision=mapped['timeline'][0]['revision'],
                confirmed_schedule_tests=checks,catalog_size=len(table)*2,conditional_role='T',
                conditional_event=event,empty_control_scan=lead,scan=start,digital_mhz=mhz,local=local,
                positions=len(rows),eligible_exact_pairs=n,primary=s.media.histogram(views),
                delta_us=(start-lead)/s.RATE,rail_words={v['channel']:v['rail_words'] for v in selected['views']},
                identical_words=True,scope_octets=[320,324],controls=len(empty),h0_samples=h0,models=models,
                mic_verified=None,receiver_expected=None,performance_eligible=False)
    return public,receipts,stats,ledger


def main():
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--compare-once',action='store_true',help='consume sole 309 comparison, after both owners retired')
    args=cli.parse_args()
    phase='evidence'
    try:
        public,receipts,stats,rows=evidence()
        record=dict(public=public,owner=stats,seal=SEAL,plan=device.PLAN,serial=device.BOARD)
        if args.compare_once:
            phase='submission'
            check(device.RESULT.resolve()==device.RESULT and not (device.RESULT/'comparison.json').exists(),
                  'unexpected output')
            check_original_files()
            verdict=device.compare_device(public,receipts,stats,rows,record)
            expected=public['local']
            identity=all(verdict.get(k)==expected[k] for k in ('ticket','event','pd','offset','p0'))
            verdict.update(same_startup_record=identity,
                           startup_and_full_match=bool(identity and verdict['conditional_tx_match']))
            device.once(device.RESULT/'comparison.json',verdict)
            record=verdict
    except Exception as failure:
        print('No comparison result', phase, type(failure).__name__, file=sys.stderr)
        return 2
    print(json.dumps(record,sort_keys=True,indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
