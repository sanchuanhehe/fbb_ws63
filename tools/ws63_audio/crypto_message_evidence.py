#!/usr/bin/env python3
"""Read-only native message retirement evidence; NOT future-source/recovery proof."""
import argparse
import json
from pathlib import Path
from empty_update_evidence import rows
from hci_event_evidence import campaign as hci_campaign
from secure_pcm_evidence import campaign_boot_epoch

FIELDS=('version generation enrolled redispatched handlers exceptions framework_free freed retained free_failed '
    'rejected faults pending high serial dispatch_calls dispatching freeing queue selected scans scan_incomplete '
    'last_free owner capacity irq').split()
SCOPE='boot-native-dispatch-and-kernel-free-not-future-fence'
CHECKS=('strong_source_entries native_controller_calls_owned_dispatch enroll_before_existing_queue_pop '
    'retains_native_irq_and_fifo source_selects_crypto_service native_lookup_and_free '
    'native_handler_and_exception_remain_indirect actual_kernel_free_precedes_ticket_retirement '
    'real_kernel_is_a_distinct_function osal_void_free_calls_result_aware_wrapper '
    'osal_forwards_raw_pointer_and_system_pool parent_checks_message_debt bounded_queue_gate_reads_shape '
    'no_new_media_pool_task_or_sync_print').split()


def compiled_valid(q):
    return (type(q.get('version')) is int and q['version']==1 and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(CHECKS) and all(v is True for v in q['checks'].values()) and
        q.get('hardware_execution') is False and q.get('secure_recovery_proved') is False and q.get('full_acceptance') is False)


def observe(data):
    found=rows(data,'SECURITY_CRYPTO_MESSAGES_RETIRED',FIELDS+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    q=found[0] if len(found)==1 else None;p=parents[0] if len(parents)==1 else None
    checks=dict(typed_complete=False,retirement_order=False,same_snapshot=False,balanced=False,
        handlers_accountable=False,bounded=False,task_context=False,latest_scan_complete=False,quiet=False)
    if q and p:
        checks['typed_complete']=(q['version']==1 and q['scope']==SCOPE and q['capacity']==20 and
            all(type(q[k]) is int and 0<=q[k]<2**32 for k in FIELDS if k!='owner'))
        checks['retirement_order']=data.find(b'[AUDIOCTRL] SECURITY_CRYPTO_MESSAGES_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')
        checks['same_snapshot']=0<q['generation']==p['generation']<2**32 and p['irq']==0 and p['scope']=='adapter-not-full-SM'
        checks['balanced']=q['enrolled']==q['serial']==q['freed'] and q['framework_free']<=q['freed'] and q['last_free']==0
        checks['handlers_accountable']=(q['handlers']<=q['enrolled']+q['redispatched'] and
            q['exceptions']<=q['enrolled']+q['redispatched'] and q['retained']<=q['handlers'])
        checks['bounded']=0<q['high']<=min(20,q['enrolled']) if q['enrolled'] else q['high']==0
        checks['task_context']=q['irq']==0 and 0<=q['owner']<2**31 and q['dispatch_calls']>0
        # scan_incomplete is cumulative BUSY episodes, not lost evidence after
        # a later complete scan. A queue of noncrypto messages is NOT fenced.
        checks['latest_scan_complete']=q['scans']>0 and q['queue']<=20 and q['selected']==0
        checks['quiet']=all(q[k]==0 for k in ('pending','dispatching','freeing','free_failed','rejected','faults'))
    snapshot=all(checks.values());exercised=bool(q and q['enrolled'])
    return dict(version=1,record=q,parent=p,checks=checks,retirement_snapshot_pass=snapshot,
        message_free_exercised=exercised,observation_pass=snapshot and exercised,
        status='OBSERVED' if snapshot and exercised else 'NOT_EXERCISED' if snapshot else 'FAIL_OR_MISSING',
        per_message_parent_identity_proved=False,controller_producer_fence_proved=False,
        secure_recovery_proved=False,full_acceptance=False)


def campaign(path):
    path=Path(path);base=hci_campaign(path,crypto_worker=True)
    meta=json.loads((path/'campaign.json').read_text());boards={}
    for sn,e in meta['expected_boards'].items():
        build=Path(e['build']);m=json.loads((build/'manifest.json').read_text())
        if any(type(q.get('crypto_message_custody_version')) is not int or q['crypto_message_custody_version']!=1 for q in (e,m)):
            raise ValueError('paired typed compiled Controller message1 required')
        if not compiled_valid(json.loads((build/'crypto-messages-link-audit.json').read_text())):
            raise ValueError('complete compiled Controller message1 witnesses required')
        data,selection=campaign_boot_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1)
        q=observe(data);q['selection']=selection;q['checks']['reset_window_clean']=not selection['has_failure_or_exception']
        q['retirement_snapshot_pass'] &= q['checks']['reset_window_clean']
        q['observation_pass'] &= q['checks']['reset_window_clean']
        if not q['checks']['reset_window_clean']:q['status']='FAIL_OR_MISSING'
        boards[sn]=q
    return dict(version=1,scope=__doc__,boards=boards,inputs=base['inputs'],hci_observation=base,
        observation_pass=base['observation_pass'] and all(q['observation_pass'] for q in boards.values()),
        controller_producer_fence_proved=False,secure_recovery_proved=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:q=campaign(a.campaign)
    except (ValueError,OSError,KeyError,TypeError) as e:q=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(q,indent=2));return 0 if q['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
