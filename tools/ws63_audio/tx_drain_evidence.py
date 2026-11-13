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


def rx_board(data,parent,native_epoch,handle):
    fields='version generation native_epoch owner_epoch handle kind cookie sequence epoch started ended held initialized periodic_used irq'
    q=_row(data,'RX_DRAIN_SCOPE',fields,'PCM')
    n=_row(data,'RX_DRAIN_NATIVE','version blocked_descriptors discarded_copies irq','PCM')
    raw=_row(data,'RX_NATIVE','released stale used irq','PCM')
    checks=dict(unique_complete_records=bool(q and n and raw),exact_owner=False,
                component_and_periodic_quiet=False,admission_cancellations=False)
    if q and n and raw:
        checks['exact_owner']=(set(q)==set(fields.split()) and type(parent) is int and 0<parent<2**32 and
            type(native_epoch) is int and type(handle) is int and 0<=handle<65535 and q['handle']==handle and q['kind']==0 and q['version']==n['version']==1 and q['generation']==parent and
            0<q['native_epoch']==q['owner_epoch']==native_epoch<2**32 and
            all(0<q[k]<2**32 for k in ('cookie','sequence')) and 0<=q['epoch']<2**32)
        checks['component_and_periodic_quiet']=(q['irq']==q['held']==q['initialized']==q['periodic_used']==0 and
            0<q['started']==q['ended']<2**32 and raw['used']==0)
        checks['admission_cancellations']=(set(n)==set('version blocked_descriptors discarded_copies scope irq'.split()) and
            n['scope']=='component-lifetime-not-air' and n['irq']==raw['irq']==0 and
            0<=n['blocked_descriptors']<=raw['released']<2**32 and
            0<=n['discarded_copies']<=raw['stale']<2**32)
    return dict(checks=checks,owner=q,cancellations=n,observation_pass=all(checks.values()),
                scope='component FIFO/callback and periodic STOP only; not native RXPD/EEQ/public PCM/update or RF proof',full_acceptance=False)


def rx_once(data,owner,scope_version=1):
    """Default two-AP service normal STOP transactions, never RF outcomes.

    Local completion and peer request/reply are distinct per-device paths.
    AP2 is this component's sink; a TX-only AP1 STOP needs no RX drain.
    """
    if type(scope_version) is not int or scope_version not in (1,2):raise ValueError('STOP scope version1 or2 required')
    specs={
        'local':rb'^\[AUDIOCTRL\] SERVICE_LOCAL opcode=(\d+) error=(-?\d+) request=([0-9a-f]*) response=([0-9a-f]*) irq=(\d+)\r?$',
        'request':rb'^\[AUDIOCTRL\] SERVICE_MEDIA_REQUEST handle=(\d+) epoch=(\d+) error=(-?\d+) value=([0-9a-f]*) irq=(\d+)\r?$',
        'reply':rb'^\[AUDIOCTRL\] SERVICE_MEDIA_REPLY epoch=(\d+) error=(-?\d+) value=([0-9a-f]*) irq=(\d+)\r?$'}
    labels=dict(local=b'SERVICE_LOCAL ',request=b'SERVICE_MEDIA_REQUEST ',reply=b'SERVICE_MEDIA_REPLY ')
    rows={k:list(re.finditer(p,data,re.M)) for k,p in specs.items()}
    checks=dict(complete_records=all(len(rows[k])==data.count(labels[k]) for k in rows),
                normal_transactions=True,once_per_stop=False)
    stops=[]
    def stop(request,response):
        req=bytes.fromhex(request.decode());rsp=bytes.fromhex(response.decode())
        if len(req)<3 or req[0]!=4 or req[1] not in (1,2) or len(req)!=req[1]+2 or len(set(req[2:]))!=req[1] or any(x not in (1,2) for x in req[2:]):raise ValueError('invalid STOP request')
        expected=bytes((4,req[1]))+b''.join(bytes((x,0)) for x in req[2:])
        if rsp!=expected:raise ValueError('missing normal STOP completion')
        return 2 in req[2:]
    try:
        for m in rows['local']:
            op,error,request,response,irq=m.groups()
            if int(op)!=4:continue
            if int(error) or int(irq):raise ValueError('failed local STOP')
            if stop(request,response):stops.append(dict(source='local',offset=m.start()))
        replies={}
        for m in rows['reply']:
            epoch,error,value,irq=m.groups();epoch=int(epoch)
            if scope_version==2 and not value.startswith(b'04'):continue
            if epoch in replies or not 0<epoch<2**32:raise ValueError('duplicate/stale media reply')
            replies[epoch]=(int(error),value,int(irq),m.start())
        seen=set()
        for m in rows['request']:
            handle,epoch,error,value,irq=m.groups();epoch=int(epoch)
            if scope_version==2 and not value.startswith(b'04'):continue
            if epoch in seen or not 0<epoch<2**32 or not 0<=int(handle)<65535:raise ValueError('duplicate/stale media request')
            seen.add(epoch)
            if not value.startswith(b'04'):continue
            reply=replies.get(epoch)
            if int(error) or int(irq) or not reply or reply[0] or reply[2] or reply[3]<=m.start():raise ValueError('uncompleted peer STOP')
            if stop(value,reply[1]):stops.append(dict(source='peer',epoch=epoch,offset=m.start()))
        if scope_version==2 and set(replies)!=seen:raise ValueError('unmatched STOP response')
    except (ValueError,TypeError):checks['normal_transactions']=False
    checks['once_per_stop']=bool(owner and checks['complete_records'] and checks['normal_transactions'] and
        0<len(stops)==owner['started']==owner['ended'] and owner['held']==0)
    scope='one RX drain per normal local/peer AP2 STOP in this two-AP component; not full PCM/update or RF acceptance'
    if scope_version==2:scope+='; version2 validates STOP opcode identities only, other opcodes are independently checked'
    return dict(version=scope_version,checks=checks,rx_stop_transactions=stops,observation_pass=all(checks.values()),
        scope=scope,full_acceptance=False)


def _calls(assembly,name):
    m=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
    if not m:raise ValueError('missing drain function: '+name)
    return [(a,t.group(1)) for a,op,args in instructions(m[1]) if op in ('j','j16','jal','jal16','jalr')
            for t in [re.search(r'<([^>]+)>$',args)] if t]


def rx_linked(assembly):
    work=_calls(assembly,'work_media');finish=_calls(assembly,'rx_drain_finish');retire=_calls(assembly,'retire')
    ordered=lambda rows,names:all(sum(t==n for _,t in rows)==1 for n in names) and [next(a for a,t in rows if t==n) for n in names]==sorted(next(a for a,t in rows if t==n) for n in names)
    checks=dict(stop_pause_before_begin=ordered(work,['ws63_native_iob_rx_pause','ws63_native_iob_rx_drain_begin']),
        begin_before_finish=ordered(work,['ws63_native_iob_rx_drain_begin','rx_drain_finish']),
        query_before_end=ordered(finish,['ws63_native_iob_rx_drain_quiescent','ws63_native_iob_rx_drain_end']),
        start_has_explicit_resume=sum(t=='ws63_native_iob_rx_resume' for _,t in work)==1,
        retire_finishes_held_drain=sum(t=='rx_drain_finish' for _,t in retire)==1)
    if not all(checks.values()):raise ValueError('RX drain instruction edges failed: '+repr(checks))
    return dict(checks=checks,scope='compiled component/periodic STOP routing only; not execution/native RXPD/EEQ/public PCM/update or RF proof',full_acceptance=False)


def linked(assembly):
    calls=lambda name:_calls(assembly,name)
    work=calls('work_media');finish=calls('tx_drain_finish');retire=calls('retire')
    ordered=lambda rows,names:all(sum(t==n for _,t in rows)==1 for n in names) and [next(a for a,t in rows if t==n) for n in names]==sorted(next(a for a,t in rows if t==n) for n in names)
    checks=dict(stop_begin_before_finish=ordered(work,['ws63_native_tx_drain_begin','tx_drain_finish']),
                query_before_release=ordered(finish,['ws63_native_tx_drain_quiescent','ws63_native_tx_drain_end']),
                completion_before_query=ordered(finish,['tx_completions','ws63_native_tx_drain_quiescent']),
                retire_drains_before_close=ordered(retire,['tx_drain_finish','ws63_native_tx_close']))
    if not all(checks.values()):raise ValueError('TX drain instruction edges failed: '+repr(checks))
    return dict(scope='compiled STOP/cleanup routing only; not execution, safe native retirement or air result',checks=checks,full_acceptance=False)


def campaign(path,stop_once=False,stop_scope_version=1):
    if type(stop_scope_version) is not int or stop_scope_version not in (1,2) or stop_scope_version==2 and not stop_once:
        raise ValueError('version2 requires explicit STOP-once review')
    path=Path(path);maps=map_campaign(path);metadata=json.loads((path/'campaign.json').read_text());boards={}
    for serial,expected in metadata['expected_boards'].items():
        if not expected.get('pcm_session_audit'):raise ValueError('formal PCM session capture required')
        build=Path(expected['build'])/'manifest.json';checked=verify(build,'build');manifest=json.loads(build.read_text())
        if stop_scope_version==2 and not (expected.get('pcm_restart_experiment') is True and
            manifest.get('pcm_restart_experiment') is True and expected.get('pcm_cycle_time_version')==manifest.get('pcm_cycle_time_version')==2):
            raise ValueError('STOP scope2 requires declared two-cycle restart build/capture')
        if not checked['pass'] or type(expected.get('native_tx_drain_version')) is not int or expected['native_tx_drain_version']!=1 or manifest.get('native_tx_drain_version')!=1:
            raise ValueError('verified build and explicit drain version1 required')
        raw=(path/(serial+'.uart.bin')).read_bytes();data,_=pcm_boot_epoch(raw[metadata.get('reset_offsets',{}).get(serial,0):])
        if hashlib.sha256(raw).hexdigest()!=maps['inputs'][serial]['raw_sha256'] or hashlib.sha256(data).hexdigest()!=maps['inputs'][serial]['selected_sha256']:
            raise ValueError('UART changed between reviews')
        identity=maps['boards'][serial]['header'];boards[serial]=board(data,identity['parent'] if identity else None)
        version=expected.get('native_rx_drain_version',0)
        if version or b'RX_DRAIN_SCOPE ' in data:
            if type(version) is not int or version!=1 or manifest.get('native_rx_drain_version')!=1:
                raise ValueError('RX drain requires paired declared version1')
            boards[serial]['rx']=rx_board(data,identity['parent'] if identity else None,identity['child'] if identity else None,identity['handle'] if identity else None)
            boards[serial]['rx']['linked']=rx_linked((build.parent/'linked.asm').read_text())
            boards[serial]['observation_pass'] &= boards[serial]['rx']['observation_pass']
        if stop_once:
            if 'rx' not in boards[serial]:raise ValueError('STOP-once review requires declared RX drain evidence')
            boards[serial]['rx_once']=rx_once(data,boards[serial]['rx']['owner'],stop_scope_version)
            boards[serial]['observation_pass'] &= boards[serial]['rx_once']['observation_pass']


    return dict(scope=__doc__,source=str(path.resolve()),inputs=maps['inputs'],boards=boards,
                original_control_pass=maps['original_control_pass'],
                observation_pass=len(boards)==2 and maps['pair']['observation_pass'] and all(q['observation_pass'] for q in boards.values()),full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);p.add_argument('--stop-once',action='store_true',help='add per-normal-AP2-STOP count check; retain legacy default result');p.add_argument('--stop-scope-v2',action='store_true',help='explicit two-cycle STOP opcode scope; other-op epoch0 is not a STOP identity');args=p.parse_args()
    try:result=campaign(args.campaign,stop_once=args.stop_once,stop_scope_version=2 if args.stop_scope_v2 else 1)
    except (OSError,ValueError,KeyError,TypeError) as error:result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
