#!/usr/bin/env python3
"""Check retained C periodic-service records against a discrete-event model.

Default: declared synthetic32B/350us timing. --business: compact PCM demand,
independent standard PSK2 airtime, slots/parent/per-SDU composition. Neither is
ABI/service calibration, USB, flashing, reset or actual business-AUTO admission.
"""
import argparse
import gzip
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import subprocess

from audit_airtime import ROOT, STANDARD_SHA256
from provenance import repository_state


def expected(identity):
    period, reference, anchor, flush, phase, jitter, sink, style = identity
    count = 10000 // period
    # A generator advances a source cursor from its collection threshold.
    # Build explicit PDU finish and receiver delivery events, not a quotient
    # of bitrate or an aggregate group-time/bytes comparison.
    ready = [-(10000-period)-reference+phase+n*period for n in range(count)]
    events = list(range(4-count,4)) if style else list(range(count))
    if phase-jitter <= 0 or phase+jitter > period:
        return (-2,4,0,0)
    if ready[-1]+jitter+500 > -500:
        return (-8,7,0,count-1)
    all_directions=[]
    for direction in range(2):
        records=[]
        for sdu,(source,event) in enumerate(zip(ready,events)):
            radio_end=event*1000+direction*500+350
            delivery=anchor+(flush-1)*10000+sdu*period
            consume=delivery+sink
            if radio_end+1000+100>delivery:
                return (-8,8,direction,sdu)
            bound=consume-(source-jitter)+100
            if consume<source-jitter or bound>30000:
                return (-8,9,direction,sdu)
            records.append((source-jitter,source+jitter,radio_end,delivery,consume,bound,event,event))
        all_directions.extend((max(r[5] for r in records),count,1,count))
        for record in records:all_directions.extend(record)
    return (0,0,0,0,*all_directions)


def identities():
    for p,r,a,f,phase_kind,j,s,style in product((2500,5000,10000),(0,1000,2500,5000),
            (0,2000,5000,8000,20000),(1,2),range(3),(0,100),(0,10000),range(2)):
        yield (p,r,a,f,(1,p//2,p)[phase_kind],j,s,style)


def business_identities():
    yield from product((2500,5000,10000),(40,80,160),(1,2),range(5),
                       (2250,2500,3000),(0,2500),(0,8000))


def business_expected(identity):
    from audit_airtime import expected as airtime
    period,group_ticks,channels,extra,phase,reference,anchor=identity
    group=group_ticks*125;sdu=48000*period//1000000*channels*3
    if group%period:return (-2,3,0,0,0)
    count=group//period;fragments=(sdu+1446)//1447;new=count*fragments
    if new>2:return (-2,3,0,0,0) # encoded/adapter cap, not temporary availability
    frame=airtime((1451,0,10,2,2))[-1]
    base=(frame+125+124)//125;first=base+extra;second=base;event=first+second
    occupied=new*event*125
    if occupied>group:return (-11,5,0,0,0)
    if group_ticks%80:return (-2,6,0,0,0)
    if phase<2500 or phase+occupied+500>10000:return (-13,6,0,0,0)
    directions=[]
    for d in range(2):
        ready=[-(count-1)*period-reference+1000+i*period for i in range(count)]
        if ready[-1]+100+500>-500:return (-8,7,d,7,count-1)
        bounds=[]
        for i,t in enumerate(ready):
            end=((i+1)*fragments-1)*event*125+d*first*125+frame
            delivery=anchor+i*period
            if end+1000+100>delivery:return (-8,7,d,8,i)
            bound=delivery+1000-(t-100)+100
            if bound>30000:return (-8,7,d,9,i)
            bounds.append(bound)
        directions.extend((max(bounds),count,fragments,count*sdu))
    return (0,0,0,0,0,sdu,period,first,second,event,new,new,occupied,
            occupied//125+4,10000-phase-occupied-500,*directions)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name',help='new artifacts/ws63-audio directory')
    parser.add_argument('--host-build',required=True,type=Path)
    parser.add_argument('--business',action='store_true',help='audit composed business/slot/parent/service model, no hardware admission')
    args=parser.parse_args()
    if Path(args.name).name!=args.name or args.name in ('.','..'):parser.error('fresh directory name required')
    host=args.host_build.resolve();binary=host/('build/test_iob_business' if args.business else 'build/test_iob_service')
    if not json.loads((host/'result.json').read_text()).get('pass') or not binary.is_file():
        parser.error('completed passing host build with service test required')
    standards=list((ROOT.parent.parent/'opensparklink/sparklink-standards/10_接入层').glob('T-XS-10002-2025_V2.2.0_*.pdf'))
    if len(standards)!=1 or hashlib.sha256(standards[0].read_bytes()).hexdigest()!=STANDARD_SHA256:
        parser.error('unique pinned standard required')
    out=ROOT/'artifacts/ws63-audio'/args.name;out.mkdir(parents=True,exist_ok=False)
    sequence=iter(business_identities() if args.business else identities())
    oracle=business_expected if args.business else expected;identity_length=7 if args.business else 8
    count=0;mismatches=[];results={};command=[str(binary),'--dump']
    env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0')
    with (out/'stderr.log').open('wb') as stderr,gzip.open(out/'c-records.csv.gz','wt') as capture:
        process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=stderr,text=True,env=env)
        try:
            for line in process.stdout:
                capture.write(line);row=tuple(map(int,line.strip().split(',')));count+=1
                identity=next(sequence,None)
                if identity is None or row[:identity_length]!=identity or row[identity_length:]!=oracle(identity):
                    if len(mismatches)<20:mismatches.append({'line':count,'actual':row,'expected_identity':identity})
                if len(row)>identity_length+1:
                    reason=str(row[identity_length+1]);results[reason]=results.get(reason,0)+1
            code=process.wait()
        finally:
            if process.poll() is None:process.terminate();process.wait()
    complete=count==(1080 if args.business else 2880) and next(sequence,None) is None
    sources={}
    names=['result.json','source/core/audio_iob_service.c','source/core/audio_iob_service.h',
           'source/core/audio_iob_budget.c','source/core/audio_iob_plan.c','source/tests/test_iob_service.c']
    if args.business:names+=['source/core/audio_iob_business.c','source/core/audio_iob_business.h',
        'source/core/audio_business.c','source/core/audio_iob_airtime.c','source/tests/test_iob_business.c']
    for name in names:
        path=host/name;sources[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    (out/'audit_service.py').write_bytes(Path(__file__).read_bytes())
    if args.business:
        (out/'audit_airtime.py').write_bytes(Path(__file__).with_name('audit_airtime.py').read_bytes())
    report={'scope':__doc__,'business_model':args.business,'repository':repository_state(),'command':command,
        'ASAN_OPTIONS':env['ASAN_OPTIONS'],'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),
        'standard':{'path':str(standards[0]),'sha256':STANDARD_SHA256,'section':'6.5.3.2.2'},
        'inputs':sources,'records':count,'complete':complete,'reason_counts':results,
        'mismatches':mismatches,'exit':code,'pass':code==0 and complete and not mismatches,
        'hardware_execution':False}
    report['outputs']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('pass','records','reason_counts','mismatches')},indent=2))
    return 0 if report['pass'] else 1


if __name__=='__main__':raise SystemExit(main())
