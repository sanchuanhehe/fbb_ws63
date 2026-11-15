#!/usr/bin/env python3
"""Read-only normal parent KDF epoch snapshot, not native reuse/recovery proof."""
import argparse
import json
from pathlib import Path
from audit_crypto_epoch import CHECKS
from crypto_message_evidence import campaign as message_campaign
from empty_update_evidence import rows
from secure_pcm_evidence import campaign_boot_epoch,_row
FIELDS='version generation acb phase binds closed retired admitted unscoped foreign denied callbacks callback_blocked faults owner irq'.split()
SCOPE='parent-KDF-admission-not-full-native-generation-fence'


def compiled_valid(q):
    return (type(q.get('version')) is int and q['version']==1 and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(CHECKS) and all(v is True for v in q['checks'].values()) and
        q.get('hardware_execution') is False and q.get('secure_recovery_proved') is False and q.get('full_acceptance') is False)


def observe(data):
    found=rows(data,'SECURITY_CRYPTO_EPOCH_RETIRED',FIELDS+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    q=found[0] if len(found)==1 else None;p=parents[0] if len(parents)==1 else None
    material=_row(data,'PARENT_MATERIAL_READY','generation acb algorithm key_seen iv_seen sealed irq','CTRL')
    checks=dict(typed_complete=False,same_parent=False,closed_once=False,normal_scoped_path=False,
        callback_count_bounded=False,owner_task=False,retirement_order=False)
    if q and p and material:
        checks['typed_complete']=q['version']==1 and q['scope']==SCOPE and all(type(q[k]) is int and 0<=q[k]<2**32 for k in FIELDS if k!='owner')
        checks['same_parent']=0<q['generation']==p['generation']==material['generation']<2**32 and 0<=q['acb']==material['acb']<65535
        checks['closed_once']=q['phase']==3 and q['binds']==q['closed']==q['retired']==1
        checks['normal_scoped_path']=all(q[k]==0 for k in ('unscoped','foreign','denied','callback_blocked','faults'))
        checks['callback_count_bounded']=q['callbacks']<=q['admitted']
        checks['owner_task']=q['irq']==p['irq']==material['irq']==0 and 0<=q['owner']<2**31
        checks['retirement_order']=data.find(b'[AUDIOCTRL] SECURITY_CRYPTO_EPOCH_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')
    snapshot=all(checks.values());exercised=bool(q and q['admitted'] and q['callbacks'])
    return dict(version=1,record=q,parent=p,material=material,checks=checks,retirement_snapshot_pass=snapshot,
        scoped_callback_exercised=exercised,observation_pass=snapshot and exercised,
        status='OBSERVED' if snapshot and exercised else 'NOT_EXERCISED' if snapshot else 'FAIL_OR_MISSING',
        close_rejection_hardware_proved=False,native_reuse_barrier_proved=False,
        controller_producer_fence_proved=False,secure_recovery_proved=False,full_acceptance=False)


def campaign(path):
    path=Path(path);base=message_campaign(path);meta=json.loads((path/'campaign.json').read_text());boards={}
    for sn,e in meta['expected_boards'].items():
        build=Path(e['build']);m=json.loads((build/'manifest.json').read_text())
        if any(type(q.get('crypto_parent_epoch_version')) is not int or q['crypto_parent_epoch_version']!=1 for q in (e,m)):
            raise ValueError('paired typed parent KDF epoch1 required')
        if not compiled_valid(json.loads((build/'crypto-parent-epoch-link-audit.json').read_text())):
            raise ValueError('complete compiled parent KDF epoch1 witnesses required')
        data,selection=campaign_boot_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1)
        q=observe(data);q['selection']=selection;q['checks']['reset_window_clean']=not selection['has_failure_or_exception']
        q['observation_pass'] &= q['checks']['reset_window_clean'];q['retirement_snapshot_pass'] &= q['checks']['reset_window_clean']
        if not q['checks']['reset_window_clean']:q['status']='FAIL_OR_MISSING'
        boards[sn]=q
    return dict(version=1,scope=__doc__,boards=boards,inputs=base['inputs'],message_observation=base,
        observation_pass=base['observation_pass'] and all(q['observation_pass'] for q in boards.values()),
        native_reuse_barrier_proved=False,secure_recovery_proved=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:q=campaign(a.campaign)
    except (ValueError,OSError,TypeError,KeyError) as e:q=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(q,indent=2));return 0 if q['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
