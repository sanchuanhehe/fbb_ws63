#!/usr/bin/env python3
"""Offline wrong-key observation. Never changes control-result or certifies M4."""
import argparse
import json
from pathlib import Path
import re


def wrong_key_observation(data,role,target_role):
    if any(type(v) is not int or v not in (0,1) for v in (role,target_role)):
        raise ValueError('roles must be G0/T1')
    def row(tag,fields):
        marker=tag.encode()+b' '
        lines=re.findall(rb'^\[AUDIO(?:PCM|CTRL)\] '+re.escape(marker)+rb'([^\r\n]+)\r?$',data,re.M)
        if len(lines)!=1 or len(re.findall(rb'\[AUDIO(?:PCM|CTRL)\] '+re.escape(marker),data))!=1:return None
        pairs=re.findall(rb'(\w+)=([^\s]+)',lines[0]);r={}
        for k,v in pairs:
            key=k.decode()
            if key in r:return None
            r[key]=int(v) if re.fullmatch(rb'-?\d+',v) else v.decode('ascii','replace')
        return r if all(type(r.get(k)) is int for k in fields.split()) else None
    fault=row('PCM_KEY_FAULT_SCOPE','target_role installs child_only experiment irq')
    auth=row('PARENT_AUTH_CONFIRMED','auth encrypted protection')
    end=row('END','node submitted received bad duplicate consumed zero irq')
    tx=row('TX_LEDGER','valid submitted programmed returned cancelled expired collected free queued inflight done irq')
    rx=row('RX_NATIVE','descriptors errors queued delivered released used overflow invalid stale error_or')
    retired=row('SERVICE_CHANNEL_RETIRED','native tx rx associated queued inflight rx_used txpd buffers term_failed term_ack term_rx irq')
    private=row('PARENT_MATERIAL_RETIRED','cleared fault irq')
    checks={
        'explicit_role_injection':bool(fault and fault['target_role']==target_role and fault['installs']==int(role==target_role) and fault['child_only']==fault['experiment']==1 and fault['irq']==0),
        'authenticated_parent':bool(auth and auth['auth']==auth['encrypted']==1 and auth['protection']==0xf00),
        'actual_tx_attempts':bool(tx and tx['valid']==1 and tx['programmed']>0),
        'native_rx_errors_observed':bool(rx and rx['descriptors']>0 and rx['errors']>0 and rx['error_or']>0),
        'no_formal_payload_delivery':bool(end and end['received']==end['bad']==end['duplicate']==end['consumed']==0 and end['irq']==0),
        'no_native_payload_delivery':bool(rx and rx['queued']==rx['delivered']==rx['released']==rx['used']==rx['overflow']==rx['invalid']==rx['stale']==0),
        'credits_reconciled':bool(tx and tx['submitted']==tx['collected'] and tx['returned']==tx['programmed'] and tx['free']==2 and tx['queued']==tx['inflight']==tx['done']==0 and tx['irq']==0),
        'native_resources_retired':bool(retired and all(retired[k]==0 for k in 'native tx rx associated queued inflight rx_used txpd buffers term_failed irq'.split()) and retired['term_ack']+retired['term_rx']>0),
        'private_material_retired':bool(private and private['cleared']==1 and private['fault']==private['irq']==0),
    }
    return {'scope':'wrong-child-key rejection observation only; not MIC-bit attribution, isolated MIC corruption, full security, recovery or M0-M5 acceptance',
            'role':role,'target_role':target_role,'checks':checks,'observation_pass':all(checks.values()),
            'records':{'fault':fault,'auth':auth,'end':end,'tx':tx,'rx':rx,'retired':retired,'private':private},
            'full_acceptance':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('uart',type=Path)
    p.add_argument('--role',type=int,choices=(0,1),required=True)
    p.add_argument('--target-role',type=int,choices=(0,1),required=True);a=p.parse_args()
    result=wrong_key_observation(a.uart.read_bytes(),a.role,a.target_role)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
