#!/usr/bin/env python3
"""Offline r44/r45 constructor, local timing and RX evidence; no flashing/reset/device access."""
import argparse
import json
import hashlib
import statistics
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


def local_phase(raw,generation,group_ticks):
    """One G receiver clock vs its OWN coarse scheduling anchor. No E2E delay."""
    rows=re.findall(rb'\[ISO\] APP_RX generation=(\d+) length=16 sequence=(\d+) valid=(\d+) irq=(\d+) coarse=(\d+) fine=(\d+)',raw)
    if not rows or not 1<=group_ticks<=65535: return None
    phases=[]
    for row in rows:
        gen,seq,valid,irq,coarse,fine=map(int,row)
        if gen!=generation or valid!=1 or irq!=0 or coarse>0x3fffffff or fine>=125: return None
        phases.append((((coarse-generation)&0x3fffffff)%group_ticks)*125+fine)
    return {'samples':len(phases),'min_us':min(phases),'max_us':max(phases),
            'median_us':statistics.median(phases)}


def timing_check(path,run,baseline):
    profiles={sn:re.findall(rb'\[NATIVE\] TIMING group_ticks=(\d+) event_ticks=(\d+) first_offset_ticks=(\d+) reservation_ticks=(\d+)',
                           (path/f'{sn}.candidate.txt').read_bytes()) for sn in ('23121301','23121305')}
    profile_ok=all(len(v)==1 and tuple(map(int,v[0]))==(80,46,23,46) and
                   (path/f'{sn}.candidate.txt').read_bytes().count(b'[NATIVE] TIMING ')==1
                   for sn,v in profiles.items())
    g=run['master'];raw=(path/f'{g}.candidate.txt').read_bytes()
    phase=local_phase(raw,run['master_anchor'],80)
    zero_fine=run['preparation'][g]['fine']==0
    result={'scope':'local G RX timestamp phase only, not calibrated air-start or one-way delay',
            'profile_pass':profile_ok,'G':g,'zero_anchor_fine':zero_fine,'phase':phase,
            'expected_offset_us':2875,'phase_bias_not_calibrated':True,'pass':False}
    if baseline is None:
        result['reason']='paired r44 baseline required for differential timing verdict';return result
    if Path(baseline).name!=baseline or baseline in ('.','..'): raise ValueError('one baseline directory name required')
    base=ROOT/'artifacts/ws63-iso'/baseline;meta=json.loads((base/'result.json').read_text())
    if meta.get('expected_firmware')!='r44config' or meta['master']!=g or meta['preparation'][g]['fine']!=0:
        result['reason']='require same G receiver and r44 zero-fine baseline';return result
    before=(base/f'{g}.candidate.txt').read_bytes()
    original=local_phase(before,meta['master_anchor'],80)
    valid_base=constructor_check(before,meta['master_anchor'])['pass']
    result.update(baseline=baseline,baseline_raw_sha256=hashlib.sha256(before).hexdigest(),baseline_phase=original)
    if phase and original:
        delta=phase['median_us']-original['median_us'];result['observed_delta_us']=delta
        result['expected_delta_us']=375
        # Two-us differential tolerance and20us absolute timestamp-bias guard
        # are diagnostic checks, not a radio timestamp calibration bound.
        result['pass']=bool(profile_ok and zero_fine and valid_base and abs(delta-375)<=2 and
            2855<=phase['min_us']<=phase['max_us']<=2895)
    return result


def analyze(name,baseline=None):
    if Path(name).name!=name or name in ('.','..'): raise ValueError('one evidence directory name required')
    path=ROOT/'artifacts/ws63-iso'/name
    # Recompute from raw app/queue logs, never accept diagnostic snapshot payloads.
    rx_pass=analyze_rx(name)
    rx=json.loads((path/'native-rx-observations.json').read_text())
    run=json.loads((path/'result.json').read_text())
    boards={sn:constructor_check((path/f'{sn}.candidate.txt').read_bytes(),run['master_anchor'])
            for sn in ('23121301','23121305')}
    construction=(run.get('expected_firmware') in ('r44config','r45timing') and run.get('lifecycle_pass') is True and
                  all(row['pass'] for row in boards.values()))
    result={'scope':'explicit native-field diagnostic ONLY; NOT normal ISO, PCM or M1 acceptance',
            'firmware_identity_scope':'runtime marker; use release/flash manifests for binary SHA256',
            'constructor_and_cleanup_pass':construction,'boards':boards,
            'callback_ownership_pass':all(row['callback_ownership_pass'] for row in rx['boards'].values()),
            'full_sequence_rx_pass':rx_pass,'normal_negotiation':False,
            'normal_peer_termination':False,'pass':construction and rx_pass}
    if run.get('expected_firmware')=='r45timing':
        result['timing']=timing_check(path,run,baseline)
        result['pass']=result['pass'] and result['timing']['pass']
    (path/'native-config-observations.json').write_text(json.dumps(result,indent=2)+'\n')
    (path/'native-config-analyzer.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(result,indent=2))
    return result['pass']


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('name');parser.add_argument('--baseline',help='r44 pair run with the same G receiver for r45 timing comparison');args=parser.parse_args()
    raise SystemExit(0 if analyze(args.name,args.baseline) else 1)
