#!/usr/bin/env python3
"""Normal RAM/AES actual kernel-free + outer loan snapshots; not recovery proof."""
import argparse
import json
from pathlib import Path
from audit_task_heap import CHECKS
from crypto_epoch_evidence import campaign as epoch_campaign
from empty_update_evidence import rows
from secure_pcm_evidence import campaign_boot_epoch,_row
FIELDS=('version generation ram_calls ram_freed ram_failed ram_blocked ram_irq ram_last '
    'aes_calls aes_freed aes_failed aes_blocked aes_irq aes_last pending faults irq').split()
SCOPE='boot-task-kernel-return-and-native-loans-not-future-fence'


def compiled_valid(q):
    return (type(q.get('version')) is int and q['version']==1 and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(CHECKS) and all(v is True for v in q['checks'].values()) and
        q.get('hardware_execution') is False and q.get('secure_recovery_proved') is False and q.get('full_acceptance') is False)


def observe(data):
    found=rows(data,'SECURITY_CRYPTO_TASK_HEAP_RETIRED',FIELDS+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    q=found[0] if len(found)==1 else None;p=parents[0] if len(parents)==1 else None
    ram=_row(data,'SECURITY_CRYPTO_TASKS_RETIRED','generation allocated freed pending producing faults irq','CTRL')
    aes=_row(data,'SECURITY_AES_TASKS_RETIRED','generation allocated freed pending producing faults irq','CTRL')
    checks=dict(typed_complete=False,same_parent=False,retirement_order=False,actual_kernel_success=False,
        outer_loans_retired=False,known_errors_absent=False,irq_counts_bounded=False)
    if q and p and ram and aes:
        checks['typed_complete']=q['version']==1 and q['scope']==SCOPE and all(type(q[k]) is int and 0<=q[k]<2**32 for k in FIELDS)
        checks['same_parent']=0<q['generation']==p['generation']==ram['generation']==aes['generation']<2**32
        checks['retirement_order']=data.find(b'[AUDIOCTRL] SECURITY_CRYPTO_TASK_HEAP_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')
        checks['actual_kernel_success']=(q['ram_calls']==q['ram_freed']==ram['freed'] and
            q['aes_calls']==q['aes_freed']==aes['freed'] and q['ram_last']==q['aes_last']==0)
        checks['outer_loans_retired']=all(t[k]==0 for t in (ram,aes) for k in ('pending','producing','faults','irq')) and ram['allocated']==ram['freed'] and aes['allocated']==aes['freed']
        checks['known_errors_absent']=all(q[k]==0 for k in ('ram_failed','ram_blocked','aes_failed','aes_blocked','pending','faults','irq')) and p['irq']==0
        checks['irq_counts_bounded']=q['ram_irq']<=q['ram_calls'] and q['aes_irq']<=q['aes_calls']
    snapshot=all(checks.values());both=bool(q and q['ram_freed'] and q['aes_freed'])
    return dict(version=1,record=q,parent=p,ram=ram,aes=aes,checks=checks,retirement_snapshot_pass=snapshot,
        both_task_kinds_exercised=both,observation_pass=snapshot and both,
        status='OBSERVED' if snapshot and both else 'NOT_EXERCISED' if snapshot else 'FAIL_OR_MISSING',
        kernel_failure_hardware_proved=False,per_task_parent_identity_proved=False,
        controller_producer_fence_proved=False,secure_recovery_proved=False,full_acceptance=False)


def campaign(path):
    path=Path(path);base=epoch_campaign(path);meta=json.loads((path/'campaign.json').read_text());boards={}
    for sn,e in meta['expected_boards'].items():
        build=Path(e['build']);m=json.loads((build/'manifest.json').read_text())
        if any(type(v.get('crypto_task_heap_custody_version')) is not int or v['crypto_task_heap_custody_version']!=1 for v in (e,m)):
            raise ValueError('paired typed actual RAM/AES kernel-free custody1 required')
        if not compiled_valid(json.loads((build/'crypto-task-heap-link-audit.json').read_text())):
            raise ValueError('complete compiled RAM/AES actual-kernel witnesses required')
        data,selection=campaign_boot_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1)
        q=observe(data);q['selection']=selection;q['checks']['reset_window_clean']=not selection['has_failure_or_exception']
        q['observation_pass'] &= q['checks']['reset_window_clean'];q['retirement_snapshot_pass'] &= q['checks']['reset_window_clean']
        if not q['checks']['reset_window_clean']:q['status']='FAIL_OR_MISSING'
        boards[sn]=q
    return dict(version=1,scope=__doc__,boards=boards,inputs=base['inputs'],epoch_observation=base,
        observation_pass=base['observation_pass'] and all(q['observation_pass'] for q in boards.values()),
        secure_recovery_proved=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:q=campaign(a.campaign)
    except (ValueError,OSError,TypeError,KeyError) as e:q=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(q,indent=2));return 0 if q['observation_pass'] else 1


if __name__=='__main__':main()
