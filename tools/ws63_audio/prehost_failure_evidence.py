#!/usr/bin/env python3
"""Read-only parent-entry prefix / never-CONNECTED evidence; no PCM pass."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

from compiled_evidence import Functions,edge
from empty_update_evidence import rows
from pcm_session_evidence import pcm_boot_epoch
from verify_evidence import verify


def parent_entry_prefix(data):
    """Decode the first retired task prefix, independently of failure verdicts.

    capture_us is this board's task clock sampled before IRQ exclusion. Copy
    index is not a physical event order. Never compare clocks across boards or
    require a callback to occur after the synchronous API return.
    """
    scope='bounded same-board parent-entry task captures; not air time, CPU cost, clock calibration or a connection/PCM pass'
    try:
        headers=rows(data,'PARENT_ENTRY_SCOPE',
            'version generation capacity used omitted invalid zero_clock scope irq'.split(),('scope',))
        entries=rows(data,'PARENT_ENTRY',
            'version index generation kind stage conn connected a b capture_us tid irq'.split())
    except (ValueError,UnicodeError,TypeError) as error:
        return dict(version=1,scope=scope,complete=False,error=str(error),full_acceptance=False)
    h=headers[0] if len(headers)==1 else None
    checks=dict(one_header=bool(h),bounded_header=bool(h and h['version']==1 and
        0<h['generation']<2**32 and h['capacity']==8 and 0<=h['used']<=8 and
        all(0<=h[k]<2**32 for k in ('omitted','invalid','zero_clock')) and
        h['scope']=='first-retired-prefix' and h['irq']==0),
        exact_prefix=bool(h and len(entries)==h['used'] and
            [v['index'] for v in entries]==list(range(h['used']))),
        typed_entries=bool(h and all(v['version']==1 and v['generation']==h['generation'] and
            1<=v['kind']<=5 and 0<=v['stage']<256 and 0<=v['conn']<65536 and
            v['connected'] in (0,1) and all(0<=v[k]<2**32 for k in ('a','b')) and
            0<v['capture_us']<2**64 and 0<v['tid']<2**32 and v['irq']==0 for v in entries)),
        nonempty=bool(entries),no_overflow_or_invalid=bool(h and
            h['omitted']==h['invalid']==h['zero_clock']==0))
    complete=all(checks.values())
    requests=[v for v in entries if v['kind']==1]
    returns=[v for v in entries if v['kind']==2]
    connected=[v for v in entries if v['kind']==3 and v['a']==1]
    info=[v for v in entries if v['kind']==4]
    def delta(before,after,same_task=False):
        if not complete or len(before)!=1 or len(after)!=1:return None
        a,b=before[0],after[0]
        if a['generation']!=b['generation'] or b['capture_us']<a['capture_us'] or same_task and a['tid']!=b['tid']:return None
        return b['capture_us']-a['capture_us']
    return dict(version=1,scope=scope,checks=checks,header=h,entries=entries,complete=complete,
        local_API_request_observed=bool(requests),API_return_raw=returns[0]['a'] if len(returns)==1 else None,
        local_intervals_us=dict(request_to_return=delta(requests,returns,True),
            request_to_connected=delta(requests,connected),connected_to_info=delta(connected,info)),
        interval_semantics='task-entry samples including IRQ/preemption/probe; absent/ambiguous/reversed intervals remain null',
        full_acceptance=False)


def pc_value(text):
    found=re.findall(r'pc\s*\([^)]*\)\s*:\s*(0x[0-9a-fA-F]+)',text)
    if len(found)!=1 or not 0<int(found[0],16)<2**32:
        raise ValueError('one real RV32 PC response required')
    return int(found[0],16)


def trigger_proof(m):
    client,peer=m['client'],m['peer'];address=m['breakpoint_address'];ops=m['operations']
    if (client not in ('23121301','23121305') or peer not in ('23121301','23121305') or
        client==peer or type(address) is not int or address<=0 or address%2 or not 0<len(ops)<=512):return False
    if any(type(x.get('host_s')) not in (int,float) or not math.isfinite(x['host_s']) or x['host_s']<0 for x in ops):return False
    if set(m['servers'])!={client,peer} or any(not q for q in m['servers'].values()):return False
    def find(serial,command):
        return [i for i,x in enumerate(ops) if x['serial']==serial and x['command']==command]
    bp=find(client,f'bp {address:#x} 2 hw');fault=find(peer,'adapter assert srst; echo NEG_PEER_FAULT_ASSERTED')
    remove=find(client,f'rbp {address:#x}');release=find(peer,'adapter deassert srst; echo NEG_FINAL_RELEASED')
    if any(len(x)!=1 for x in (bp,fault,remove,release)):return False
    a,b,c,d=(x[0] for x in (bp,fault,remove,release))
    run=find(client,'resume');initial=[i for i in run if a<i<b];execute=[i for i in run if c<i<d]
    if len(initial)!=1 or len(execute)!=1 or not a<initial[0]<b<c<execute[0]<d:return False
    if any(x.get('reply_ok',True) is not True for x in ops):return False
    if any(ops[i]['host_s']>ops[i+1]['host_s'] for i in range(len(ops)-1)):return False
    def held(lo,hi):
        values=[pc_value(x['response']) for x in ops[lo:hi] if x['serial']==client and x['command']=='reg pc']
        return values==[address]
    if not held(initial[0]+1,b) or not held(b+1,c):return False
    if 'NEG_PEER_FAULT_ASSERTED' not in ops[b]['response'] or 'NEG_FINAL_RELEASED' not in ops[d]['response']:return False
    for i,x in enumerate(ops):
        if x['serial']==client and i>initial[0] and ('srst' in x['command'] or 'halt' in x['command']):return False
        if x['serial']==peer and b<i<d and 'deassert srst' in x['command']:return False
    trigger=m['trigger']
    return (type(m['version']) is int and m['version']==1 and m['terminal'] is True and not m.get('error') and
        trigger.get('observed') is True and trigger.get('pc')==address and
        trigger.get('resumed_after_peer_assertion') is True and
        m.get('observation_seconds_after_resume')==45 and ops[d]['host_s']-ops[execute[0]]['host_s']>=45 and
        m['cleanup']==['released_reset:'+peer] and
        all(type(q['exit']) is int and q['exit']==0 for group in m['servers'].values() for q in group))


def observe(data):
    def one(tag,fields,strings=()):
        q=rows(data,tag,fields.split(),strings)
        return q[0] if len(q)==1 else None
    part=one('PARTIAL_CONTROL_RETIRED','generation conn acquired pcm_attached irq')
    failures=re.findall(rb'^\[AUDIOCTRL\] FAIL where=prehost_parent_down code=(0x[0-9a-f]+) stage=(\d+)\r?$',data,re.M)
    conn=one('CONNECTION','id state reason irq')
    records={};quiet=True
    scopes={'CONNECTION_RETIRED':'connection-state-only','SERVICE_NOTIFICATIONS_RETIRED':'ssap-callbacks',
        'SECURITY_NOTIFICATIONS_RETIRED':'auth-encryption-callbacks','PARAMETER_NOTIFICATIONS_RETIRED':'parameter-callbacks'}
    for tag,scope in scopes.items():
        q=one(tag,'submitted completed rejected pending high faults producer consumer scope irq',('scope',));records[tag]=q
        quiet &= bool(q and q['submitted']==q['completed'] and q['pending']==q['faults']==q['rejected']==q['irq']==0 and
            q['scope']==scope and 0<=q['submitted']<2**32 and 0<=q['high']<=min(40,q['submitted']) and
            (0<q['consumer']<2**31 and (q['producer']==-1 or 0<q['producer']<2**31) and q['high']>0
                if q['submitted'] else q['producer']==q['consumer']==q['high']==0))
    pre=one('PREBIND_RETIRED','generation queued delivered discarded scope irq',('scope',))
    tm=one('TM_RETIRED','generation queued delivered discarded cancelled rejected scope irq',('scope',))
    hci=one('HCI_QUEUE_RETIRED','generation acb queued executed discarded cancelled rejected pending invalid context_errors producer consumer scope irq',('scope',))
    commands=one('HCI_COMMANDS_RETIRED','submitted retired removed cleared pending high faults owner scope irq',('scope',))
    timers=one('HCI_TIMERS_RETIRED','created create_failed queued executed cancelled deleted stale failures pending high owner scope irq',('scope',))
    checks=dict(actual_failure=bool(len(failures)==1 and data.count(b'[AUDIOCTRL] FAIL ')==1 and
            int(failures[0][0],16)==0xfffffffD and int(failures[0][1])==4),
        never_connected=bool(conn and conn['id']==65535 and conn['state']==2 and conn['irq']==0),
        partial_complete=bool(part and part['generation']>0 and part['conn']==65535 and
            part['acquired']==part['pcm_attached']==part['irq']==0),
        notification_quiet=bool(quiet and records['CONNECTION_RETIRED'] and records['CONNECTION_RETIRED']['submitted']>0),
        prewatch_quiet=bool(part and pre and pre['generation']==part['generation'] and pre['irq']==0 and
            pre['queued']==pre['delivered']+pre['discarded']),
        tm_quiet=bool(part and tm and tm['generation']==part['generation'] and tm['irq']==tm['rejected']==0 and
            tm['queued']==tm['delivered']+tm['discarded']+tm['cancelled']),
        hci_quiet=bool(part and hci and hci['generation']==part['generation'] and hci['acb']==65535 and
            all(hci[k]==0 for k in ('rejected','pending','invalid','context_errors','irq')) and
            hci['queued']==hci['executed']+hci['discarded']+hci['cancelled']),
        command_quiet=bool(commands and commands['submitted']==commands['retired'] and commands['pending']==commands['faults']==commands['irq']==0),
        timer_quiet=bool(timers and timers['pending']==timers['failures']==timers['stale']==timers['create_failed']==timers['irq']==0 and
            timers['created']==timers['deleted']+timers['executed']+timers['cancelled']),
        no_pcm_or_auth=not any(x in data for x in (b'[AUDIOPCM] BIND ',b'[AUDIOPCM] READY ',b'PCM_BIND ',b'PCM_READY ',b'[AUDIOPCM] SOURCE_RUN ',
            b'[AUDIOCTRL] PARENT_AUTH_',b'[AUDIOCTRL] PARENT_MATERIAL_READY ')),
        failure_preserved_before_retire=bool(failures and part and data.find(b'[AUDIOCTRL] FAIL ')<data.find(b'[AUDIOCTRL] PARTIAL_CONTROL_RETIRED ')),
        no_exception=not any(x in data for x in (b'APP|exception:',b'Load access fault')))
    return dict(scope='one real never-CONNECTED failed attempt local retirement only; not PCM, automatic/secure recovery or whole Controller fencing',
        checks=checks,partial=part,connection=conn,notifications=records,prewatch=pre,tm=tm,hci=hci,commands=commands,timers=timers,
        local_cleanup_observation_pass=all(checks.values()),full_acceptance=False)


def campaign(path):
    path=Path(path);m=json.loads((path/'campaign.json').read_text());inputs={};builds_ok=True
    for serial,q in m['expected_boards'].items():
        p=Path(q['build']);builds_ok &= verify(p/'manifest.json','build')['pass']
        manifest=json.loads((p/'manifest.json').read_text())
        builds_ok &= manifest['files']['ws63-audio-sign.bin']['sha256']==q['image_sha256']
        raw=(path/(serial+'.uart.bin')).read_bytes();digest=hashlib.sha256(raw).hexdigest()
        builds_ok &= digest==m['uart_sha256'][serial]
        inputs[serial]=dict(raw_sha256=digest,build=str(p))
    client=m['client'];raw=(path/(client+'.uart.bin')).read_bytes();offset=m['reset_offsets'][client]
    if type(offset) is not int or not 0<=offset<len(raw):raise ValueError('explicit reset UART offset required')
    window=raw[offset:];data,boot=pcm_boot_epoch(window);base=observe(data)
    q=m['expected_boards'][client];p=Path(q['build']);f=Functions((p/'linked.asm').read_text(),(p/'symbols.txt').read_text())
    link=edge(f.code('audio_service_properties_retire_unbound'),'retire_never_connected') and edge(f.code('retire_never_connected'),'ws63_native_ssap_watch_quiescent')
    trigger=m['trigger'];stop=trigger.get('client_uart_offset',0);before=raw[offset:stop]
    checks=dict(inputs_verified=bool(builds_ok),compiled_branch=link,physical_trigger=trigger_proof(m),
        one_reset_boot=bool(boot is not None and window.count(b'[AUDIOPCM] BOOT ')==1 and window.count(b'[AUDIOCTRL] BOOT ')==1),
        correct_client_boot=re.findall(rb'^\[AUDIOPCM\] BOOT [^\r\n]*node=(\d+) bytes=(\d+) period_us=(\d+)',data,re.M)==[(b'1',b'320',b'10000')],
        bounded_reset=bool(m['reset_proof'][client]['assertion_observed'] is True and m['reset_proof'][client]['held_drain_s']>=.5),
        before_submit_identity=bool(offset<stop<=len(raw) and hashlib.sha256(before).hexdigest()==trigger.get('before_sha256') and
            b'[AUDIOCTRL] CONNECTION ' not in before and b'[AUDIOPCM] SOURCE_RUN' not in before),
        reset_window_no_exception=not any(x in window for x in (b'APP|exception:',b'Load access fault')),
        local_retirement=base['local_cleanup_observation_pass'])
    return dict(version=1,scope=base['scope'],checks=checks,client=client,source_commit=m['source_commit'],inputs=inputs,local=base,
        controlled_cleanup_pass=all(checks.values()),original_failure_preserved=base['checks']['actual_failure'],
        pcm_pass=False,automatic_recovery_pass=False,secure_recovery_pass=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path)
    p.add_argument('--parent-prefix',action='store_true',help='decode one selected UART file only; no connection/PCM/failure acceptance')
    a=p.parse_args()
    if a.parent_prefix:
        try:r=parent_entry_prefix(a.capture.read_bytes())
        except OSError as e:r=dict(error=str(e),complete=False,full_acceptance=False)
        print(json.dumps(r,indent=2));return 0 if r['complete'] else 1
    try:r=campaign(a.capture)
    except (OSError,ValueError,KeyError,TypeError) as e:r=dict(error=str(e),controlled_cleanup_pass=False,full_acceptance=False)
    print(json.dumps(r,indent=2));return 0 if r['controlled_cleanup_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
