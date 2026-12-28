"""EDGE. Read the PH01 allowlist plus one public second-START witness. No independent action."""
import re
import struct
import sys
from types import SimpleNamespace

import ft2_edge_g as deploy
import ft2_edge_release as release
import ft2_phase_observe as base
from ft2_phase_observe import (rs,g,media,CONTROLLER,RECORD,slots,EVENTS,SED,PHASE,first_phase,
                               fields,need,read,sha,_profile,_pin)

W,INSTALL,BUILD=release.W,release.ROOT,release.BUILD/'bounded'
SOURCE,ORIGINAL=base.W/'operator.tcl',base.PROFILE
PROFILE='11681b07b76c9bd40c01cbe8dd350118fd68b1776f40842fc9bb6805113304c0'
PROBE='restart-probe'
EXTRA=base.EXTRA|{PROBE:('hi3372_restart_probe',248)}
HEADER=struct.Struct('<IBBBB')


def _scope(trial):
    need(trial==W==release.W==media.ART/'hi3372-ft2-edge-20261228' and W.resolve()==W and
         INSTALL==media.ART/'hi3372-ft2-edge-g-install-20261228' and
         BUILD==media.ART/'hi3372-ft2-edge-sdk-20261228/bounded' and
         release.START==0x2d000 and release.SIZE==297*4096 and
         release.BEFORE==base.release.FULL and _pin(release.FULL)!=release.BEFORE,
         'wrong EDGE fixture or span')


def spec():
    return SimpleNamespace(tcl=W/'operator.tcl',name='ft2-edge-2x300')


def _template():
    header,body=release.read(SOURCE,ORIGINAL).decode().split('set objects {\n')
    lines,suffix=body.split('\n}\n',1)
    rows=[(k,(sym,int(n))) for k,sym,_,n in (row.split() for row in lines.splitlines())]
    _,prior,tail=base._template()
    need(len(rows)==53 and rows==list(prior.items()) and suffix==tail and PROBE not in prior,
         'changed PH01 objects or read sequence')
    return header,prior|{PROBE:EXTRA[PROBE]},suffix


def _resolve(tab,link):
    rows=_bound.retained._resolve(tab,link)
    sym,n=EXTRA[PROBE]
    matches=re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+'+sym+'$',tab)
    need(len(matches)==1 and int(matches[0][1])==n,'missing, duplicated or short restart probe')
    addr=int(matches[0][0],16)
    fields(link['native_layout'].get(sym,{}),address=hex(addr),size=n)
    need(0x60000000<=addr<=0x60020000-n and not addr%8 and
         all(a+z<=addr or addr+n<=a for _,a,z in rows.values()),'unbound or aliased restart probe')
    rows[PROBE]=(sym,addr,n)
    need(len(rows)==54 and sum(z for _,_,z in rows.values())==14579,'wrong EDGE extents')
    return rows


def image():
    _scope(W)
    actual=release.read(INSTALL/'flash3372/after.bin',_pin(release.FULL))
    before=release.read(INSTALL/'flash3372/before.bin',_pin(release.BEFORE))
    prior=release.read(base.INSTALL/'flash3372/after.bin',base.release.FULL)
    app=release.read(BUILD/'application_signed.bin',_pin(release.SIGNED))
    need(len(actual)==len(before)==release.SIZE and before==prior and
         len(app)==release.LENGTH and actual==app+before[len(app):],
         'wrong EDGE predecessor, signed prefix or preserved tail')
    return actual


def restart_probe(raw):
    """Identify the two bounded reads. Only a subsequent timing audit can verify the edge."""
    need(len(raw)==EXTRA[PROBE][1],'wrong RS02 extent')
    if not any(raw):
        return dict(observed=False,attempts=0,reasons=[])
    magic,count,a,b,reserved=HEADER.unpack_from(raw)
    need(magic==0x32305352 and reserved==0 and 1<=a<=7 and
         ((count==1 and a!=7 and not b and not any(raw[128:])) or (count==2 and a==7 and 1<=b<=6)),
         'invalid RS02 header, extra attempt or stale sample')
    return dict(observed=True,attempts=count,reasons=[a,b][:count])


def _local(data):
    report=restart_probe(data[PROBE])
    if report['observed']:
        row=slots(data[RECORD])
        need(row is not None and row['status']!=2 and any(data[EVENTS]) and any(data[PHASE]),
             'RS02 without second-START owner')
        fields(row,gen=1,member=162)
    return report


def evidence(data):
    return dict(_bound.retained.evidence(data),restart_probe=_local(data))


def records(out,stage):
    _bound.retained.records(out,stage)
    raw=read(out/(PROBE+'.bin'))
    if stage=='idle':
        need(raw==bytes(248),'stale RS02')
    else:
        _local({PROBE:raw,**{k:read(out/(k+'.bin')) for k in (RECORD,EVENTS,PHASE)}})


_bound=release.bind.observer(sys.modules[__name__])
o,armed,raw_witness=_bound.o,_bound.armed,_bound.raw_witness
objects,references,_program=_bound.objects,_bound.references,_bound._program
program,layout,extract=_bound.program,_bound.layout,_bound.extract
