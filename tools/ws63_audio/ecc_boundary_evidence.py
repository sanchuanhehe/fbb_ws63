#!/usr/bin/env python3
"""Strict native ECC loan/queue/scratch evidence; not kernel/algorithm/recovery proof."""
import argparse
import json
from pathlib import Path
from audit_ecc_boundary import CHECKS
from task_heap_evidence import campaign as heap_campaign
from empty_update_evidence import rows
from secure_pcm_evidence import campaign_boot_epoch

FIELDS=('version generation init_calls binds submissions submit_returns done_calls done_returns '
    'producing completing checks quiet busy context_errors faults max_queued queue state scratch bound table_bound owner irq').split()
SCOPE='native-ECC-loans-and-snapshot-not-kernel-or-future-fence'


def compiled_valid(q):
    return (type(q.get('version')) is int and q['version']==1 and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(CHECKS) and all(v is True for v in q['checks'].values()) and
        q.get('hardware_execution') is False and q.get('secure_recovery_proved') is False and q.get('full_acceptance') is False)


def observe(data):
    found=rows(data,'SECURITY_ECC_BOUNDARY_RETIRED',FIELDS+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    q=found[0] if len(found)==1 else None;p=parents[0] if len(parents)==1 else None
    checks=dict(typed_complete=False,same_parent=False,after_loans_before_parent=False,
        native_bound=False,snapshot_quiet=False,known_faults_absent=False,loan_counts_closed=False)
    if q and p:
        checks['typed_complete']=q['version']==1 and q['scope']==SCOPE and all(type(q[k]) is int and 0<=q[k]<2**32 for k in FIELDS)
        checks['same_parent']=0<q['generation']==p['generation']<2**32
        checks['after_loans_before_parent']=data.find(b'[AUDIOCTRL] SECURITY_ECC_BOUNDARY_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')
        checks['native_bound']=q['init_calls']==q['binds']>0 and q['bound']==q['table_bound']==1 and q['owner']<128
        checks['snapshot_quiet']=q['checks']>=q['quiet']>0 and all(q[k]==0 for k in ('producing','completing','queue','state','scratch'))
        checks['known_faults_absent']=all(q[k]==0 for k in ('context_errors','faults','irq'))
        checks['loan_counts_closed']=q['submissions']==q['submit_returns'] and q['done_calls']==q['done_returns']
    passed=all(checks.values())
    return dict(record=q,checks=checks,observation_pass=passed,
        activity_scope=('SUBMISSION_LOANS_OBSERVED' if q and q['submissions'] else 'NOT_EXERCISED'),
        actual_kernel_free_proved=False,algorithm_or_known_answer_proved=False,future_source_fence_proved=False,
        secure_recovery_proved=False,full_acceptance=False)


def campaign(directory):
    d=Path(directory);meta=json.loads((d/'campaign.json').read_text());prior=heap_campaign(d);out={}
    for sn,e in meta['expected_boards'].items():
        m=json.loads((Path(e['build'])/'manifest.json').read_text())
        if any(type(v.get('crypto_ecc_boundary_version')) is not int or v['crypto_ecc_boundary_version']!=1 for v in (e,m)):
            raise ValueError('ECC boundary version1 required in both build and campaign')
        proof=json.loads((Path(e['build'])/'crypto-ecc-boundary-link-audit.json').read_text())
        if not compiled_valid(proof):raise ValueError('compiled ECC boundary proof incomplete')
        data,selection=campaign_boot_epoch(d/(sn+'.uart.bin'),d/'campaign.json',e['node']-1)
        q=observe(data);q['selection']=selection;q['checks']['reset_window_failure_absent']=not selection['has_failure_or_exception']
        q['checks']['underlying_heap_observation_pass']=prior['boards'][sn]['observation_pass']
        q['observation_pass']=all(q['checks'].values());out[sn]=q
    return dict(scope='actual native table binding, loan counters and quiescent snapshots only; not native ECC allocations, kernel-free, known answers, future fence or recovery',
        inputs=prior['inputs'],boards=out,observation_pass=prior['observation_pass'] and all(q['observation_pass'] for q in out.values()),
        secure_recovery_proved=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);a=p.parse_args()
    try:q=campaign(a.capture)
    except (ValueError,OSError,TypeError,KeyError) as e:q=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(q,indent=2));return 0 if q['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
