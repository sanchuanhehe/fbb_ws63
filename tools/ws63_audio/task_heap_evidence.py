#!/usr/bin/env python3
"""Normal RAM/AES actual kernel-free + outer loan snapshots; not recovery proof."""
import argparse
import json
from pathlib import Path
from audit_task_heap import CHECKS
from crypto_epoch_evidence import campaign as epoch_campaign
from empty_update_evidence import rows
from secure_pcm_evidence import campaign_boot_epoch,_row
from audit_service_abi import HOST_MP_CUSTODY_CHECKS,PAIR_CONTEXT_CHECKS,SM_CONTEXT_CHECKS
FIELDS=('version generation ram_calls ram_freed ram_failed ram_blocked ram_irq ram_last '
    'aes_calls aes_freed aes_failed aes_blocked aes_irq aes_last pending faults irq').split()
SCOPE='boot-task-kernel-return-and-native-loans-not-future-fence'
MP_SCOPE='boot-Host-MP-kernel-return-not-ROM-or-future-fence'
MP_FIELDS=('version generation init_calls init_returns free_calls free_returns allocated retired kernel_calls kernel_freed '
    'kernel_failed last_kernel pending checks busy faults serial phase prefix cache_state owner irq').split()
PAIR_FIELDS='version generation captured checked cancelled release_entries release_returns release_pending irq'.split()
PAIR_SCOPE='pair-start-native-context-not-all-SMP'
HANDLE_FIELDS='handle_captured handle_checked handle_cancelled secret_cleared'.split()
SM_SCOPE='SM-native-context-subset-not-all-SMP'


def pair_context_declared(expected,manifest):
    versions=[q.get('crypto_pair_context_version',0) for q in (expected,manifest)]
    if any(type(v) is not int or v not in (0,1,2) for v in versions) or versions[0]!=versions[1]:
        raise ValueError('paired typed pairing context version required')
    return versions[0]


def pair_context_compiled_valid(q,version=1):
    return (type(version) is int and version in (1,2) and type(q.get('version')) is int and q['version']==version and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(SM_CONTEXT_CHECKS if version==2 else PAIR_CONTEXT_CHECKS) and all(v is True for v in q['checks'].values()) and
        q.get('hardware_execution') is False and q.get('secure_recovery_proved') is False and q.get('full_acceptance') is False)


def observe_pair_context(data,version=1):
    if type(version) is not int or version not in (1,2):raise ValueError('known typed SM context version required')
    fields=PAIR_FIELDS+(HANDLE_FIELDS if version==2 else [])
    found=rows(data,'SECURITY_PAIR_CONTEXT_RETIRED',fields+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    commands=rows(data,'SECURITY_COMMAND_QUEUE_RETIRED','generation submitted executed cancelled rejected pending high failures stale producer consumer scope irq'.split(),('scope',))
    q=found[0] if len(found)==1 else None;p=parents[0] if len(parents)==1 else None
    command=commands[0] if len(commands)==1 else None
    checks=dict(typed_complete=False,same_report_generation=False,retirement_order=False,queue_checks_bounded=False,
        release_interval_closed=False,known_errors_absent=False)
    if q and p and command:
        checks['typed_complete']=(q['version']==version and q['scope']==(SM_SCOPE if version==2 else PAIR_SCOPE) and all(type(q[k]) is int and 0<=q[k]<2**32 for k in fields) and
            all(type(command[k]) is int and 0<=command[k]<2**32 for k in 'generation submitted executed cancelled rejected pending high failures stale irq'.split()) and
            all(type(command[k]) is int and -1<=command[k]<128 for k in ('producer','consumer')))
        checks['same_report_generation']=0<q['generation']==p['generation']==command['generation']<2**32
        checks['retirement_order']=b'[AUDIOCTRL] SECURITY_COMMAND_QUEUE_RETIRED ' in data and data.find(b'[AUDIOCTRL] SECURITY_COMMAND_QUEUE_RETIRED ')<data.find(b'[AUDIOCTRL] SECURITY_PAIR_CONTEXT_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')
        checks['queue_checks_bounded']=(q['cancelled']<=q['checked']<=q['captured']<=command['submitted'] and
            q['cancelled']<=command['cancelled'] and command['submitted']==command['executed']+command['cancelled'] and
            command['pending']==command['failures']==command['stale']==command['irq']==command['rejected']==0 and
            command['high']<=20 and (not command['submitted'] or command['high']>0) and
            command['scope']=='selected-external-SM-not-timers')
        if version==2:
            checks['queue_checks_bounded'] &= (q['handle_cancelled']<=q['handle_checked']<=q['handle_captured'] and
                q['captured']+q['handle_captured']<=command['submitted'] and
                q['cancelled']+q['handle_cancelled']<=command['cancelled'] and
                q['secret_cleared']<=command['cancelled']+command['rejected'])
        checks['release_interval_closed']=q['release_entries']==q['release_returns'] and q['release_pending']==0
        checks['known_errors_absent']=q['irq']==p['irq']==p['fault']==p['notification_error']==0
    closed=all(checks.values());active=bool(q and (q['checked']+(q['handle_checked'] if version==2 else 0)) and q['release_entries'])
    return dict(record=q,checks=checks,retirement_snapshot_pass=closed,observation_pass=closed and active,
        status='OBSERVED' if closed and active else 'NOT_EXERCISED' if closed else 'FAIL_OR_MISSING',
        stale_context_drop_observed=closed and bool(q['cancelled']+(q['handle_cancelled'] if version==2 else 0)),per_request_parent_generation_proved=False,
        all_SMP_sources_fenced=False,secure_recovery_proved=False,full_acceptance=False)


def host_mp_compiled_valid(q):
    return (type(q.get('version')) is int and q['version']==1 and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(HOST_MP_CUSTODY_CHECKS) and all(v is True for v in q['checks'].values()) and
        q.get('hardware_execution') is False and q.get('secure_recovery_proved') is False and q.get('full_acceptance') is False)


def observe_host_mp(data):
    found=rows(data,'SECURITY_HOST_MP_RETIRED',MP_FIELDS+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    q=found[0] if len(found)==1 else None;p=parents[0] if len(parents)==1 else None
    checks=dict(typed_complete=False,same_parent=False,retirement_order=False,workspace_loans_closed=False,
        actual_kernel_counts_closed=False,quiet_metadata=False,known_errors_absent=False)
    if q and p:
        checks['typed_complete']=q['version']==1 and q['scope']==MP_SCOPE and all(type(q[k]) is int and 0<=q[k]<2**32 for k in MP_FIELDS if k!='owner') and type(q['owner']) is int and -1<=q['owner']<128
        checks['same_parent']=0<q['generation']==p['generation']<2**32
        checks['retirement_order']=data.find(b'[AUDIOCTRL] SECURITY_CRYPTO_TASK_HEAP_RETIRED ')<data.find(b'[AUDIOCTRL] SECURITY_HOST_MP_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ') and b'[AUDIOCTRL] SECURITY_CRYPTO_TASK_HEAP_RETIRED ' in data
        checks['workspace_loans_closed']=q['init_calls']==q['init_returns']==q['allocated']==q['free_calls']==q['free_returns']==q['retired']==q['serial']
        checks['actual_kernel_counts_closed']=q['kernel_calls']==q['kernel_freed']==q['retired'] and not q['last_kernel']
        checks['quiet_metadata']=q['checks']>0 and q['busy']<=q['checks'] and q['phase']==q['pending']==0 and q['prefix'] in (0,4) and q['cache_state'] in (0,2) and (q['owner']>=0 if q['allocated'] else q['owner']==-1)
        checks['known_errors_absent']=q['kernel_failed']==q['faults']==q['irq']==p['irq']==0
    balanced=all(checks.values());active=bool(q and q['allocated']>0)
    return dict(record=q,checks=checks,retirement_snapshot_pass=balanced,observation_pass=balanced and active,
        status='OBSERVED' if balanced and active else 'NOT_EXERCISED' if balanced else 'FAIL_OR_MISSING',
        actual_kernel_success_observed=balanced and active,per_calculation_parent_identity_proved=False,
        ROM_internal_callers_fenced=False,algorithm_or_known_answer_proved=False,secure_recovery_proved=False,full_acceptance=False)


def host_mp_declared(expected,manifest):
    versions=[q.get('crypto_host_mp_version',0) for q in (expected,manifest)]
    if any(type(v) is not int or v not in (0,1) for v in versions) or versions[0]!=versions[1]:
        raise ValueError('paired typed Host MP custody version required')
    return versions[0]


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
        pair_version=pair_context_declared(e,m)
        if pair_version:
            if not pair_context_compiled_valid(json.loads((build/'security-pair-context-link-audit.json').read_text()),pair_version):
                raise ValueError('compiled pairing context guard proof missing or changed')
            pair=observe_pair_context(data,pair_version);q['pair_context']=pair
            pair['checks']['reset_window_clean']=q['checks']['reset_window_clean']
            pair['retirement_snapshot_pass'] &= q['checks']['reset_window_clean']
            pair['observation_pass'] &= q['checks']['reset_window_clean']
            if not q['checks']['reset_window_clean']:pair['status']='FAIL_OR_MISSING'
            # Passive pairing need not issue a local pairing-start command.
            # Keep NOT_EXERCISED explicit; only the closed snapshot gates this
            # separate kernel receipt, never promote it to guard execution.
            q['observation_pass'] &= pair['retirement_snapshot_pass'];q['retirement_snapshot_pass'] &= pair['retirement_snapshot_pass']
            if not pair['retirement_snapshot_pass']:q['status']='FAIL_OR_MISSING'
        elif b'[AUDIOCTRL] SECURITY_PAIR_CONTEXT_RETIRED ' in data:
            raise ValueError('pairing context row without paired version declaration')
        if host_mp_declared(e,m):
            if not host_mp_compiled_valid(json.loads((build/'host-mp-link-audit.json').read_text())):
                raise ValueError('complete compiled Host MP custody witnesses required')
            mp=observe_host_mp(data);q['host_mp']=mp
            mp['checks']['reset_window_clean']=q['checks']['reset_window_clean']
            mp['observation_pass'] &= q['checks']['reset_window_clean'];mp['retirement_snapshot_pass'] &= q['checks']['reset_window_clean']
            mp['actual_kernel_success_observed'] &= q['checks']['reset_window_clean']
            if not q['checks']['reset_window_clean']:mp['status']='FAIL_OR_MISSING'
            q['observation_pass'] &= mp['observation_pass'];q['retirement_snapshot_pass'] &= mp['retirement_snapshot_pass']
            if not mp['retirement_snapshot_pass']:q['status']='FAIL_OR_MISSING'
            elif not mp['observation_pass']:q['status']='NOT_EXERCISED'
        elif b'[AUDIOCTRL] SECURITY_HOST_MP_RETIRED ' in data:
            raise ValueError('Host MP row without paired version declaration')
        boards[sn]=q
    return dict(version=1,scope=__doc__,boards=boards,inputs=base['inputs'],epoch_observation=base,
        observation_pass=base['observation_pass'] and all(q['observation_pass'] for q in boards.values()),
        secure_recovery_proved=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:q=campaign(a.campaign)
    except (ValueError,OSError,TypeError,KeyError) as e:q=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(q,indent=2));return 0 if q['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
