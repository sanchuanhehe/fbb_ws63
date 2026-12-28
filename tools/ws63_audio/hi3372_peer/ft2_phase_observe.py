"""AP0 observation for PHASE. No PMU or snapshot authorization is granted here."""
import re
import struct
import sys
from types import SimpleNamespace

import ft2_phase_g as deploy
import ft2_phase_release as release
import ft2_p0_observe as base
import ft2_sync64
from ft2_p0_observe import (rs,g,media,CONTROLLER,RECORD,slots,EVENTS,SED,fields,need,read,sha,
                            _profile,_pin,READER,OPERATOR)

W, INSTALL, BUILD = release.W,release.ROOT,release.BUILD/'bounded'
SOURCE, ORIGINAL = base.W/'operator.tcl',base.PROFILE
P0_READER='86a57be3516138e6c86ea4f22ce04276391da01f524f9fb3a80409bab3968cfe'
PROFILE='9eb7a3ac7a900847605859ea97c1353a6badb8b11d47b680d928e04c98e83cc4'
PHASE='first-phase'
EXTRA=base.EXTRA|{PHASE:('hi3372_first_phase',536)}
HEADER=struct.Struct('<4IQ4H')


def _scope(trial):
    need(trial==W==release.W==media.ART/'hi3372-ft2-phase-20261228' and W.resolve()==W and
         INSTALL==media.ART/'hi3372-ft2-phase-g-install-20261228' and
         BUILD==media.ART/'hi3372-ft2-phase-sdk-20261228/bounded' and
         release.START==0x2d000 and release.SIZE==297*4096 and
         release.BEFORE==base.release.FULL and _pin(release.FULL)!=release.BEFORE,
         'wrong PHASE fixture or span')


def spec():
    return SimpleNamespace(tcl=W/'operator.tcl',name='ft2-phase-2x300')


def _template():
    header,body=release.read(SOURCE,ORIGINAL).decode().split('set objects {\n')
    lines,suffix=body.split('\n}\n',1)
    rows=[(k,(s,int(z))) for k,s,_,z in (line.split() for line in lines.splitlines())]
    _,prior,tail=base._template()
    need(len(rows)==52 and rows==list(prior.items()) and suffix==tail and PHASE not in prior,
         'different P0 objects or read sequence')
    return header,prior|{PHASE:EXTRA[PHASE]},suffix


def _resolve(tab,link):
    # Resolve all retained extents against the NEW ELF, never the previous addresses.
    rows=_p0._resolve(tab,link)
    sym,n=EXTRA[PHASE]
    matches=re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+'+sym+'$',tab)
    need(len(matches)==1 and int(matches[0][1])==n,'missing, duplicated or short PH01')
    addr=int(matches[0][0],16)
    fields(link['native_layout'].get(sym,{}),address=hex(addr),size=n)
    need(0x60000000<=addr<=0x60020000-n and not addr%8 and
         all(a+z<=addr or addr+n<=a for _,a,z in rows.values()),'unbound or aliased PH01')
    rows[PHASE]=(sym,addr,n)
    need(len(rows)==53 and sum(z for _,_,z in rows.values())==14331,'wrong PHASE extents')
    return rows


def image():
    _scope(W)
    actual=release.read(INSTALL/'flash3372/after.bin',_pin(release.FULL))
    before=release.read(INSTALL/'flash3372/before.bin',_pin(release.BEFORE))
    prior=release.read(base.INSTALL/'flash3372/after.bin',base.release.FULL)
    app=release.read(BUILD/'application_signed.bin',_pin(release.SIGNED))
    need(len(actual)==len(before)==release.SIZE and before==prior and
         len(app)==release.SIZE-400 and actual==app+before[len(app):],
         'wrong PHASE predecessor, signed prefix or preserved tail')
    return actual


def first_phase(raw):
    """Only the PH01 header. A reported edge does not verify timing or data delivery."""
    need(len(raw)==EXTRA[PHASE][1],'wrong PH01 extent')
    if not any(raw):return dict(observed=False,captured=None)
    magic,gen,status,attempts,entered,conn,member,skips,pad=HEADER.unpack_from(raw)
    need((magic,gen,conn,member,pad)==(0x31304850,1,1,162,0) and 1<=status<=6 and
         skips<=attempts<=16 and (status!=5 or (entered and attempts-skips>=2)),
         'invalid PH01 identity or header')
    return dict(observed=True,captured=status==5,status=status,attempts=attempts,entered=entered,skips=skips)


def evidence(data):
    stage=first_phase(data[PHASE])
    need(not stage['observed'] or any(data[EVENTS]),'PH01 without FT21 owner')
    return dict(_p0.evidence(data),first_phase=stage)


def records(out,stage):
    _p0.records(out,stage)
    header=first_phase(read(out/(PHASE+'.bin')))
    need(not header['observed'] or (stage=='retired' and any(read(out/(EVENTS+'.bin')))),
         'stale PH01 or missing FT21 owner')


# Reuse the frozen PMU, running-state, process, lease and snapshot paths privately.
o=_profile(media,OPERATOR,(
    'profile','g_signed','g_image','environment','preflight','layout','log_proof','idle_state',
    'raw_witness','snapshot','require_armed','arm_digest','marker_info','observe','window_witness'),
    RS01=W,_rs01=lambda:sys.modules[__name__])
for name in ('get','absent','outdir','once','no_abort','read','sha','SELF','ART','PEER','TOOLS','ROOT','PINS'):
    setattr(o,name,getattr(media,name))
_retained=_profile(rs,READER,('records',),W=W,o=o,_scope=_scope)
_p0=_profile(base,P0_READER,('_resolve','evidence','records'),release=release,_retained=_retained,
    decoder=SimpleNamespace(read_pair=base.decoder.read_pair,host_retirements=base.decoder.host_retirements,
                            read_sed=ft2_sync64.read_sed))
_reader=_profile(rs,READER,('objects','references','_program'),W=W,old=base,release=release,
                 BUILD=BUILD,_template=_template,_resolve=_resolve)
objects,references,_program=_reader.objects,_reader.references,_reader._program


def program():
    _scope(W)
    release.manifest()
    result=_program(objects())
    need(release.sha(result)==_pin(PROFILE),'unexpected PHASE observer')
    return result


def layout(trial):
    _scope(trial)
    rows=objects()
    need(read(spec().tcl)==_program(rows) and sha(spec().tcl)==_pin(PROFILE),'different PHASE observer')
    return rows


_checked=_profile(rs.old,rs.READER,('armed','raw_witness','extract'),W=W,_scope=_scope,
    _template=_template,references=references,o=o,spec=spec,RELEASE_MANIFEST=deploy.RELEASE_MANIFEST,
    release=SimpleNamespace(SIGNED=release.SIGNED,ELF=release.ELF,FULL=release.FULL,prior=base.release,read=release.read))
armed,raw_witness=_checked.armed,_checked.raw_witness
o.snapshot=_profile(media,OPERATOR,('snapshot',),raw_witness=raw_witness,layout=o.layout,
                    profile=o.profile,environment=o.environment,g_image=o.g_image).snapshot


def extract(trial,stage,proof):
    _scope(trial)
    fields(proof,manifest_sha256=_pin(deploy.RELEASE_MANIFEST))
    return _checked.extract(trial,stage,proof)
