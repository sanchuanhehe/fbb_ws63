"""Fixed FT2/P0 G readout. The outer operator owns PMU, T quietness and the single attempt."""
import json
import re
import sys
from types import SimpleNamespace

import ft2_p0_g as deploy
import ft2_p0_release as release
import ft2_read as decoder
import restart_slots_observe as rs
from restart_slots_observe import g, CONTROLLER, RECORD, slots, fields, need, read, sha
from restart_slots_observe import o as media

W, INSTALL, BUILD = release.W, release.ROOT, release.BUILD/'bounded'
SOURCE = rs.W/'operator.tcl'
ORIGINAL = '13ab502b753cda98a71003f68f510d74a3df23448225daffc5fa13fa2ac57af5'
OPERATOR = 'e01dfbc591ce36a54356beffc4ff3dca683bcfac5e17f65033ec2913002e590c'
READER = 'd1d2dad2b96f5e4b1768df50a9288043bddf15ee236b61d5f995ae48deadec80'
MANIFEST = '50a367af2b563e5188cead8de5a3784d8f6cfe915a79808d785878e5229cfaa0'
PROFILE = '729d1895946372883272816b4c6f42f7d1c5de0c31fd845c2fed4268d9eecf25'
EVENTS, SED = 'ft2-events', 'ft2-sed'
EXTRA = {EVENTS:('hi3372_ft2_events',96), SED:('hi3372_ft2_sed',96)}
_profile = rs.release._profile
_pin = rs.release._pin


def _scope(trial):
    need(trial==W==release.W==media.ART/'hi3372-ft2-p0-20261228' and W.resolve()==W and
         INSTALL==media.ART/'hi3372-ft2-p0-g-install-20261228' and
         BUILD==media.ART/'hi3372-ft2-p0-sdk-20261228/bounded' and
         release.START==0x2d000 and release.SIZE==297*4096 and
         release.BEFORE==rs.release.FULL and _pin(release.FULL)!=release.BEFORE,
         'wrong FT2/P0 fixture or predecessor')


def spec():
    return SimpleNamespace(tcl=W/'operator.tcl',name='ft2-p0-2x300')


def _template():
    header,body=release.read(SOURCE,ORIGINAL).decode().split('set objects {\n')
    lines,suffix=body.split('\n}\n',1)
    allowed={k:(sym,int(size)) for k,sym,_,size in (s.split() for s in lines.splitlines())}
    need(len(allowed)==50 and not allowed.keys() & EXTRA.keys(),'wrong retained observer')
    return header,allowed|EXTRA,suffix


def _resolve(tab,link):
    fields(link,elf_sha256=_pin(release.ELF))
    native=link['native_layout']
    need({'hi3372_restart_queue','hi3372_restart_slots','hi3372_ft2_events','hi3372_ft2_sed'}<=set(native),
         'missing retained or FT2 layout')
    symbols=re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+(\S+)$',tab)
    rows={}
    for key,(sym,n) in _template()[1].items():
        matches=[(int(a,16),int(z)) for a,z,s in symbols if s==sym]
        need(len(matches)==1 and matches[0][1]==n and 0x60000000<=matches[0][0]<=0x60020000-n,
             'unbound FT2/P0 object '+key)
        addr=matches[0][0]
        if sym in native:
            fields(native[sym],address=hex(addr),size=n)
        rows[key]=(sym,addr,n)
    spans=sorted((a,a+n) for _,a,n in rows.values())
    need(len(rows)==52 and sum(z for _,_,z in rows.values())==13795 and
         all(a[1]<=b[0] for a,b in zip(spans,spans[1:])), 'wrong or overlapping FT2/P0 objects')
    return rows


def image():
    _scope(W)
    actual=release.read(INSTALL/'flash3372/after.bin',_pin(release.FULL))
    prior=release.read(rs.INSTALL/'flash3372/after.bin',rs.release.FULL)
    app=release.read(BUILD/'application_signed.bin',_pin(release.SIGNED))
    need(len(actual)==len(prior)==release.SIZE and actual==app+prior[len(app):],
         'wrong FT2/P0 flash prefix or preserved tail')
    return actual


def evidence(data):
    """Only G-local records from extract(). Do not infer T, RF, credit return or release."""
    c=g.native_controller_record(data['native-controller'])
    trace=g.native_member_hci_record(data['native-member-hci'])
    member=g.native_member_record(data['native-member'])
    pair,sed=data[EVENTS],data[SED]
    if any(pair) or any(sed):
        fields(g.decode_connection(data['connection']),generation=1,connected_generation=1,
               conn_id=1,address_sdk=media.T_ADDRESS)
        fields(c,initialized=True,generation=1,connection=1,role=0,role_rc=0,member_handle=162)
        fields(trace,initialized=True,generation=1,conn=1,set=8,handle=162)
        fields(member,initialized=True,generation=1,connection=1,set=8,label=0,handle=162)
        need(any(pair),'missing FT21 owner')
    local=decoder.read_pair(pair,c,trace,pilot=0,generation=1)
    if any(pair):
        need(local['checks']['identity'] and not local['invalid'] & ~local['seen'],'foreign FT21 identity')
    phy=decoder.read_sed(sed,data['install-check'],data['member-samples'],generation=1)
    need(not phy['observed'] or phy['owner'],'foreign F2P1 identity')
    return dict(dli=local,host=decoder.host_retirements(trace,member,generation=1),sed=phy,
                normal_release=None,media_pass=None,t_reception=None,rf=None)


def records(out,stage):
    _retained.records(out,stage)
    raw={k:read(out/(k+'.bin')) for k in EXTRA}
    if stage=='idle':
        need(all(b==bytes(96) for b in raw.values()),'stale FT2 evidence')
    else:
        for k in ('connection','native-controller','native-member-hci','native-member','install-check','member-samples'):
            raw[k]=read(out/(k+'.bin'))
        evidence(raw)


# Keep the exact guarded PMU, marker, read windows, clocks and probe release.
# Only private function globals are rebound. No global path table is edited.
o=_profile(media,OPERATOR,(
    'profile','g_signed','g_image','environment','preflight','layout','log_proof','idle_state',
    'raw_witness','snapshot','require_armed','arm_digest','marker_info','observe','window_witness'),
    RS01=W,_rs01=lambda:sys.modules[__name__])
for name in ('get','absent','outdir','once','no_abort','read','sha','SELF','ART','PEER','TOOLS','ROOT','PINS'):
    setattr(o,name,getattr(media,name))
_retained=_profile(rs,READER,('records',),W=W,o=o,_scope=_scope)
_reader=_profile(rs,READER,('objects','references','_program'),W=W,old=rs,release=release,
                 BUILD=BUILD,_template=_template,_resolve=_resolve)
objects,references,_program=_reader.objects,_reader.references,_reader._program


def program():
    _scope(W)
    m=json.loads(release.read(BUILD/'manifest.json',MANIFEST))
    fields(m['output'],**{'application.elf':release.ELF,'application_signed.bin':release.SIGNED})
    fields(m['tx_dispatch'],link_sha256=release.AUDIT)
    fields(m['stock_peer_phy_control'],frame=1,bandwidth=1,mcs=6,pilot=0,scope='pre_installation')
    fields(m['ft2_events'],version=1,bytes=96,symbol=EXTRA[EVENTS][0],diagnostic_only=True,dli=[97,98])
    fields(m['ft2_sed'],version=1,bytes=96,symbol=EXTRA[SED][0],diagnostic_only=True,first_window_only=True,points=4)
    result=_program(objects())
    need(rs.release.sha(result)==_pin(PROFILE),'unexpected FT2/P0 observer')
    return result


def layout(trial):
    _scope(trial)
    rows=objects()
    need(read(spec().tcl)==_program(rows) and sha(spec().tcl)==_pin(PROFILE),'different FT2/P0 observer')
    return rows


# Same-size predecessor. Use the base reader without RS01's obsolete extension page.
_checked=_profile(rs.old,rs.READER,('armed','raw_witness','extract'),W=W,_scope=_scope,
    _template=_template,references=references,o=o,spec=spec,RELEASE_MANIFEST=deploy.RELEASE_MANIFEST,
    release=SimpleNamespace(SIGNED=release.SIGNED,ELF=release.ELF,FULL=release.FULL,prior=rs.release,read=release.read))
armed,raw_witness=_checked.armed,_checked.raw_witness
# Apply the exact file-set and no-alias checks on the first read as well as replay.
o.snapshot=_profile(media,OPERATOR,('snapshot',),raw_witness=raw_witness,layout=o.layout,
                    profile=o.profile,environment=o.environment,g_image=o.g_image).snapshot


def extract(trial,stage,proof):
    _scope(trial)
    fields(proof,manifest_sha256=_pin(deploy.RELEASE_MANIFEST))
    return _checked.extract(trial,stage,proof)
