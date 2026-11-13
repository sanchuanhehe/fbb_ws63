#!/usr/bin/env python3
"""Read-only native EEQ receipt accounting, not TX/RX/ISO/media acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
from channel_map_evidence import _rows,IDENTITY,campaign as map_campaign
from pcm_session_evidence import pcm_boot_epoch

FIELDS='version parent child role handle installation result next settled normal late skipped cancelled active fault pending completed irq'.split()


def board(data,identity):
    rows,wellformed=_rows(data,'NATIVE_EVENT_FENCE',FIELDS)
    checks=dict(one_complete_record=wellformed and len(rows)==1,exact_owner=False,valid_receipts=False,
                all_native_references_retired=False,receipt_equation=False)
    if checks['one_complete_record']:
        q=rows[0]
        checks['exact_owner']=bool(identity) and all(q[k]==identity[k] for k in IDENTITY)
        checks['valid_receipts']=(q['version']==1 and q['result']==q['fault']==q['irq']==0 and
            0<q['next']<2**64 and 0<=q['settled']<=q['next'] and
            all(0<=q[k]<2**32 for k in ('normal','late','skipped','cancelled','pending','completed')) and 0<=q['active']<=32)
        checks['all_native_references_retired']=q['next']==q['settled'] and q['pending']==q['completed']==q['active']==0
        checks['receipt_equation']=q['next']==sum(q[k] for k in ('normal','late','skipped','cancelled'))
    return dict(checks=checks,rows=rows,observation_pass=all(checks.values()),full_acceptance=False)


def campaign(path):
    path=Path(path);metadata=json.loads((path/'campaign.json').read_text());maps=map_campaign(path);boards={}
    for serial,expected in metadata['expected_boards'].items():
        raw=(path/(serial+'.uart.bin')).read_bytes();data=raw[metadata.get('reset_offsets',{}).get(serial,0):]
        if expected.get('pcm_session_audit'):data,_=pcm_boot_epoch(data)
        else:
            start=data.find(b'[AUDIOCTRL] BOOT ');data=data[start:] if start>=0 else b''
        if (hashlib.sha256(raw).hexdigest()!=maps['inputs'][serial]['raw_sha256'] or
            hashlib.sha256(data).hexdigest()!=maps['inputs'][serial]['selected_sha256']):
            raise ValueError('UART changed between map and native event review')
        boards[serial]=board(data,maps['boards'][serial]['header'])
    return dict(scope=__doc__,source=str(path.resolve()),inputs=maps['inputs'],boards=boards,
        original_control_pass=maps['original_control_pass'],pair_live_map=maps['pair'],
        observation_pass=len(boards)==2 and maps['pair']['observation_pass'] and all(q['observation_pass'] for q in boards.values()),
        full_acceptance=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('campaign',type=Path);args=parser.parse_args()
    try:result=campaign(args.campaign)
    except (OSError,ValueError,KeyError,TypeError) as error:result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
