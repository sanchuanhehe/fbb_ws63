#!/usr/bin/env python3
"""Read-only exclusive TX drain accounting; never air/PCM/update acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from channel_map_evidence import campaign as map_campaign
from pcm_session_evidence import pcm_boot_epoch
from secure_pcm_evidence import _row
from stack_audit import instructions
from verify_evidence import verify


def board(data,parent):
    q=_row(data,'TX_DRAIN_SCOPE','version generation started ended collisions held irq','PCM')
    tx=_row(data,'TX_LEDGER','generation valid submitted programmed returned cancelled expired security collected free queued inflight done irq','PCM')
    checks=dict(unique_complete_records=bool(q and tx),exact_pool_owner=False,
                exclusive_drain_completed=False,all_owned_tx_collected=False)
    if q and tx:
        checks['exact_pool_owner']=type(parent) is int and 0<parent<2**32 and q['generation']==tx['generation']==parent
        checks['exclusive_drain_completed']=(q['version']==1 and q['irq']==q['held']==0 and
            0<q['started']==q['ended']<2**32 and 0<=q['collisions']<2**32)
        checks['all_owned_tx_collected']=(tx['valid']==1 and tx['irq']==tx['queued']==tx['inflight']==tx['done']==0 and
            tx['free']==2 and all(0<=tx[k]<2**32 for k in ('submitted','programmed','returned','cancelled','expired','security','collected')) and
            tx['submitted']==tx['collected']==tx['returned']+tx['cancelled']+tx['expired']+tx['security'] and
            tx['returned']<=tx['programmed']<=tx['submitted'])
    return dict(checks=checks,scope=q,ledger=tx,observation_pass=all(checks.values()),full_acceptance=False)


def linked(assembly):
    def calls(name):
        m=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if not m:raise ValueError('missing TX drain function: '+name)
        return [(a,t.group(1)) for a,op,args in instructions(m[1]) if op in ('j','j16','jal','jal16','jalr')
                for t in [re.search(r'<([^>]+)>$',args)] if t]
    work=calls('work_media');finish=calls('tx_drain_finish');retire=calls('retire')
    ordered=lambda rows,names:all(sum(t==n for _,t in rows)==1 for n in names) and [next(a for a,t in rows if t==n) for n in names]==sorted(next(a for a,t in rows if t==n) for n in names)
    checks=dict(stop_begin_before_finish=ordered(work,['ws63_native_tx_drain_begin','tx_drain_finish']),
                query_before_release=ordered(finish,['ws63_native_tx_drain_quiescent','ws63_native_tx_drain_end']),
                completion_before_query=ordered(finish,['tx_completions','ws63_native_tx_drain_quiescent']),
                retire_drains_before_close=ordered(retire,['tx_drain_finish','ws63_native_tx_close']))
    if not all(checks.values()):raise ValueError('TX drain instruction edges failed: '+repr(checks))
    return dict(scope='compiled STOP/cleanup routing only; not execution, safe native retirement or air result',checks=checks,full_acceptance=False)


def campaign(path):
    path=Path(path);maps=map_campaign(path);metadata=json.loads((path/'campaign.json').read_text());boards={}
    for serial,expected in metadata['expected_boards'].items():
        if not expected.get('pcm_session_audit'):raise ValueError('formal PCM session capture required')
        build=Path(expected['build'])/'manifest.json';checked=verify(build,'build');manifest=json.loads(build.read_text())
        if not checked['pass'] or type(expected.get('native_tx_drain_version')) is not int or expected['native_tx_drain_version']!=1 or manifest.get('native_tx_drain_version')!=1:
            raise ValueError('verified build and explicit drain version1 required')
        raw=(path/(serial+'.uart.bin')).read_bytes();data,_=pcm_boot_epoch(raw[metadata.get('reset_offsets',{}).get(serial,0):])
        if hashlib.sha256(raw).hexdigest()!=maps['inputs'][serial]['raw_sha256'] or hashlib.sha256(data).hexdigest()!=maps['inputs'][serial]['selected_sha256']:
            raise ValueError('UART changed between reviews')
        identity=maps['boards'][serial]['header'];boards[serial]=board(data,identity['parent'] if identity else None)
    return dict(scope=__doc__,source=str(path.resolve()),inputs=maps['inputs'],boards=boards,
                original_control_pass=maps['original_control_pass'],
                observation_pass=len(boards)==2 and maps['pair']['observation_pass'] and all(q['observation_pass'] for q in boards.values()),full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);args=p.parse_args()
    try:result=campaign(args.campaign)
    except (OSError,ValueError,KeyError,TypeError) as error:result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
