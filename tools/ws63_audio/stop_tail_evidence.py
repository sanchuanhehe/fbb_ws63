#!/usr/bin/env python3
"""Read-only local STOP-tail accounting; not RF/PCM/M5 acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
from pcm_session_evidence import pcm_boot_epoch
from secure_pcm_evidence import _row
from tx_drain_evidence import campaign as drain_campaign
from verify_evidence import verify

FIELDS=('version generation token policy phase eligible consumed cancel_before cancel_after expired result '
        'native_quiet associated clock_valid accepted_us deadline_us tx_retired_us tail_done_us consume_us '
        'consume_due_us tardiness_max_us completed_us restarted_us released_us irq')


def board(data):
    q=_row(data,'STOP_TAIL',FIELDS,'PCM')
    checks=dict(complete_versioned_record=False,tail_accounted=False,native_and_tail_finished=False,
                original_local_time_order=False,policy_result=False,release_observed=False)
    if q:
        checks['complete_versioned_record']=(set(q)==set(FIELDS.split())|{'scope'} and q['version']==1 and
            q['scope']=='core-last-stop-not-peer-or-air' and q['irq']==0 and q['clock_valid']==1 and
            all(type(q[k]) is int and 0<=q[k]<2**32 for k in
                'generation token eligible consumed cancel_before cancel_after expired'.split()) and
            all(0<=q[k]<2**64 for k in q if k.endswith('_us')) and
            0<q['generation']<2**32-2 and q['token']>0 and q['eligible']<=12)
        checks['tail_accounted']=(q['eligible']==q['consumed']+q['cancel_after']+q['expired'])
        checks['native_and_tail_finished']=(q['native_quiet']==1 and q['phase']==2 and
            q['completed_us']>=max(q['tail_done_us'],q['tx_retired_us'])>0)
        checks['original_local_time_order']=(0<q['accepted_us']<=q['tail_done_us']<=q['completed_us'] and
            q['accepted_us']<=q['tx_retired_us']<=q['completed_us'] and
            q['accepted_us']<q['deadline_us']<=q['accepted_us']+100000 and
            (not q['consumed'] or q['accepted_us']<=q['consume_us']<=q['tail_done_us']) and
            (not q['consumed'] or 0<q['consume_due_us']<=q['consume_us']) and
            (not q['consumed'] or q['tardiness_max_us']>=q['consume_us']-q['consume_due_us']))
        checks['policy_result']=((q['policy']==0 and q['result']==0 and q['consumed']==q['eligible'] and
            q['cancel_after']==q['expired']==0 and (not q['consumed'] or q['consume_us']<q['deadline_us'])) or
            (q['policy']==1 and q['result']==-9 and q['consumed']==q['expired']==0))
        checks['release_observed']=(q['associated']==0 and q['released_us']>=q['completed_us']>0 and
            (not q['restarted_us'] or q['completed_us']<=q['restarted_us']<=q['released_us']))
    return dict(version=1,checks=checks,record=q,observation_pass=all(checks.values()),full_acceptance=False)


def campaign(path):
    path=Path(path);native=drain_campaign(path,stop_once=True)
    meta=json.loads((path/'campaign.json').read_text());boards={}
    for serial,expected in meta['expected_boards'].items():
        build=Path(expected['build'])/'manifest.json'
        manifest=json.loads(build.read_text())
        if (not verify(build,'build')['pass'] or type(expected.get('pcm_stop_tail_version')) is not int or
            expected['pcm_stop_tail_version']!=1 or manifest.get('pcm_stop_tail_version')!=1):
            raise ValueError('verified explicit STOP tail version1 build/capture required')
        raw=(path/(serial+'.uart.bin')).read_bytes()
        data,_=pcm_boot_epoch(raw[meta.get('reset_offsets',{}).get(serial,0):])
        if (hashlib.sha256(raw).hexdigest()!=native['inputs'][serial]['raw_sha256'] or
            hashlib.sha256(data).hexdigest()!=native['inputs'][serial]['selected_sha256']):
            raise ValueError('UART changed between native and public tail reviews')
        boards[serial]=board(data)
    return dict(scope=__doc__,source=str(path.resolve()),native=native,boards=boards,
        original_control_pass=native['original_control_pass'],
        observation_pass=len(boards)==2 and native['observation_pass'] and all(q['observation_pass'] for q in boards.values()),
        full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:result=campaign(a.campaign)
    except (OSError,ValueError,KeyError,TypeError) as error:
        result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
