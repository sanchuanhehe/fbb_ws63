#!/usr/bin/env python3
"""Read-only internal HCI envelope custody; NOT Controller/future-producer fence."""
import argparse
import hashlib
import json
from pathlib import Path
from compiled_evidence import Functions,edge,literal
from empty_update_evidence import rows
from parent_auth_evidence import observe_security_queue
from secure_pcm_evidence import campaign_boot_epoch
from verify_evidence import verify

CHECKS=('native_producer_to_gate gate_preserves_native_internal native_queue_no_reentry event_shared_claim sm_shared_claim '
    'installs_run installs_cancel run_checks_token cancel_checks_token cancel_disposes_nested overflow_disposes_nested '
    'native_dispose null_instance original_event_free retirement_checks_shared_queue retirement_reports_events').split()


def compiled_valid(a):
    return (type(a.get('version')) is int and a['version']==1 and isinstance(a.get('checks'),dict) and
        set(a['checks'])==set(CHECKS) and all(v is True for v in a['checks'].values()))


FIELDS='version generation submitted executed cancelled rejected pending high failures stale producer consumer capacity irq'


def linked(assembly,symbols):
    f=Functions(assembly,symbols);code=f.code;gate=code('__wrap_fsm_event_func_internal')
    dispose=code('hci_event_dispose');finish=code('security_finish')
    checks=dict(native_producer_to_gate=edge(code('gle_hci_tl_recv_data_buff'),'__wrap_fsm_event_func_internal'),
        gate_preserves_native_internal=edge(gate,'fsm_event_func_internal'),
        native_queue_no_reentry=not edge(code('fsm_event_func_internal'),'__wrap_fsm_event_func_internal'),
        event_shared_claim=edge(gate,'security_claim'),sm_shared_claim=edge(code('ws63_native_security_queue_post'),'security_claim'),
        installs_run=f.pointer(gate,'hci_event_execute','a1'),installs_cancel=f.pointer(gate,'hci_event_cancel','a2'),
        run_checks_token=edge(code('hci_event_execute'),'security_finish'),
        cancel_checks_token=edge(code('hci_event_cancel'),'security_finish'),
        cancel_disposes_nested=edge(finish,'hci_event_dispose'),overflow_disposes_nested=edge(gate,'hci_event_dispose'),
        native_dispose=edge(dispose,'hci_tl_gle_recv_event_proc'),null_instance=literal(dispose,0,'a0'),
        original_event_free=edge(code('hci_tl_gle_recv_event_proc'),'btos_free'),
        retirement_checks_shared_queue=edge(code('parent_auth_queues'),'ws63_native_security_queue_quiescent'),
        retirement_reports_events=edge(code('parent_auth_retired'),'ws63_native_hci_event_get_stats'))
    if set(checks)!=set(CHECKS) or not all(checks.values()):raise ValueError('internal HCI custody link audit failed '+repr(checks))
    return dict(version=1,scope='selected exact compiled call/pointer sites; not whole CFG, Controller fence or execution',checks=checks,full_acceptance=False)


def observe(data):
    found=rows(data,'SECURITY_HCI_EVENT_RETIRED',FIELDS.split()+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    q=found[0] if len(found)==1 else None;p=parents[0] if len(parents)==1 else None
    sm=observe_security_queue(data)
    checks=dict(typed_complete=False,same_snapshot=False,balanced=False,bounded=False,task_context=False,
        shared_owners_quiet=sm['pass'],shared_consumer=False)
    if q and p:
        checks['typed_complete']=(q['version']==1 and q['irq']==0 and
            q['scope']=='boot-internal-event-custody-not-producer-fence' and q['capacity']==20 and
            all(type(q[k]) is int and 0<=q[k]<2**32 for k in FIELDS.split() if k not in ('producer','consumer')))
        checks['retirement_order']=(data.find(b'[AUDIOCTRL] SECURITY_HCI_EVENT_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED '))
        checks['same_snapshot']=(0<q['generation']==p['generation']<2**32 and p['irq']==0 and p['scope']=='adapter-not-full-SM')
        checks['shared_consumer']=(not q['executed'] or len(sm['snapshots'])==1 and sm['snapshots'][0]['consumer']==q['consumer'])
        checks['balanced']=(q['submitted']==q['executed']+q['cancelled'] and
            q['pending']==q['rejected']==q['failures']==q['stale']==0)
        checks['bounded']=(0<q['high']<=min(20,q['submitted']) if q['submitted'] else q['high']==0)
        checks['task_context']=(q['producer'] in (-1,) or 0<q['producer']<2**31) if q['submitted'] else q['producer']==0
        checks['task_context'] &= (0<q['consumer']<2**31 if q['executed'] else q['consumer']==0)
    snapshot=all(checks.values());executed=bool(q and q['executed']>0)
    return dict(version=1,record=q,parent=p,sm=sm,checks=checks,retirement_snapshot_pass=snapshot,
        run_exercised=executed,cancel_exercised=bool(q and q['cancelled']>0),
        observation_pass=snapshot and executed,status='OBSERVED' if snapshot and executed else
            'NOT_EXERCISED' if snapshot else 'FAIL_OR_MISSING',
        per_event_parent_identity_proved=False,controller_producer_fence_proved=False,
        secure_recovery_proved=False,full_acceptance=False)


def campaign(path):
    path=Path(path);meta=json.loads((path/'campaign.json').read_text());boards={};inputs={}
    if len(meta['expected_boards'])!=2:raise ValueError('two actual boards required')
    nodes=[]
    for sn,e in meta['expected_boards'].items():
        build=Path(e['build']);m=json.loads((build/'manifest.json').read_text())
        for src in (e,m):
            if (type(src.get('security_hci_event_version')) is not int or src['security_hci_event_version']!=1 or
                type(src.get('security_hci_owner_version')) is not int or src['security_hci_owner_version']!=2):
                raise ValueError('matched typed internal HCI event1 and four-class owner2 required')
        if not verify(build/'manifest.json','build')['pass']:raise ValueError('unverified build inputs')
        a=json.loads((build/'hci-event-link-audit.json').read_text())
        if not compiled_valid(a):raise ValueError('missing compiled internal-event audit1')
        if type(e.get('node')) is not int or e['node'] not in (1,2) or m['control_node']!=e['node']:raise ValueError('typed actual PCM node required')
        nodes.append(e['node']);raw=(path/(sn+'.uart.bin')).read_bytes()
        data,selection=campaign_boot_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1)
        q=observe(data);q['checks']['reset_window_clean']=not selection['has_failure_or_exception']
        q['observation_pass'] &= q['checks']['reset_window_clean']
        if not q['checks']['reset_window_clean']:q['status']='FAIL_OR_MISSING'
        q['selection']=selection;boards[sn]=q
        inputs[sn]=dict(raw_sha256=hashlib.sha256(raw).hexdigest(),selected_sha256=hashlib.sha256(data).hexdigest())
    if sorted(nodes)!=[1,2]:raise ValueError('distinct G0/T1 node identities required')
    return dict(version=1,scope=__doc__,boards=boards,inputs=inputs,observation_pass=all(q['observation_pass'] for q in boards.values()),full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:q=campaign(a.campaign)
    except (ValueError,OSError,KeyError,TypeError) as e:q=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(q,indent=2));return 0 if q['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
