#!/usr/bin/env python3
"""Offline r44 constructor + RX evidence; no flashing/reset/device access."""
import argparse
import json
from pathlib import Path
import re
from analyze_native_rx import analyze as analyze_rx
from syncword_reference import encode, valid

ROOT=Path(__file__).resolve().parents[2]
PATTERN=rb'\[NATIVE\] CONFIG status=(-?\d+) native=(-?\d+) id=(\d+) generation=(\d+) installed=(\d+) scheduler=(\d+) retained=(\d+) syncword=([0-9a-f]{8}) diagnostic=1 normal_negotiation=0'


def constructor_check(raw, generation):
    records=re.findall(PATTERN,raw)
    expected=encode(0x123456,0)
    assert valid(expected,0)
    if len(records)!=1 or raw.count(b'[NATIVE] CONFIG ')!=1:
        return {'pass':False,'records':len(records),'reason':'require exactly one constructor result'}
    row=records[0]
    values=dict(zip(('status','native','id','generation','installed','scheduler','retained'),map(int,row[:7])))
    values['syncword']=int(row[7],16)
    checks={'successful_construction':values['status']==values['native']==0,
            'valid_local_handle':values['id']<64,
            'generation':values['generation']==generation,
            'installed_before_scheduler':values['installed']==values['scheduler']==1,
            'no_retained_fault':values['retained']==0,
            'independent_standard_syncword':values['syncword']==expected}
    return {'pass':all(checks.values()),'checks':checks,'reported':values}


def analyze(name):
    if Path(name).name!=name or name in ('.','..'): raise ValueError('one evidence directory name required')
    path=ROOT/'artifacts/ws63-iso'/name
    # Recompute from raw app/queue logs, never accept diagnostic snapshot payloads.
    rx_pass=analyze_rx(name)
    rx=json.loads((path/'native-rx-observations.json').read_text())
    run=json.loads((path/'result.json').read_text())
    boards={sn:constructor_check((path/f'{sn}.candidate.txt').read_bytes(),run['master_anchor'])
            for sn in ('23121301','23121305')}
    construction=(run.get('expected_firmware')=='r44config' and run.get('lifecycle_pass') is True and
                  all(row['pass'] for row in boards.values()))
    result={'scope':'r44 explicit native-field diagnostic ONLY; NOT normal ISO, PCM or M1 acceptance',
            'firmware_identity_scope':'r44 runtime marker; use release/flash manifests for binary SHA256',
            'constructor_and_cleanup_pass':construction,'boards':boards,
            'callback_ownership_pass':all(row['callback_ownership_pass'] for row in rx['boards'].values()),
            'full_sequence_rx_pass':rx_pass,'normal_negotiation':False,
            'normal_peer_termination':False,'pass':construction and rx_pass}
    (path/'native-config-observations.json').write_text(json.dumps(result,indent=2)+'\n')
    (path/'native-config-analyzer.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(result,indent=2))
    return result['pass']


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('name');args=parser.parse_args()
    raise SystemExit(0 if analyze(args.name) else 1)
