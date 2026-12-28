"""RS01 G observation only. Rebind 50 static extents in the actual signed build."""
import json
import re
import struct
import subprocess
from types import SimpleNamespace

import media_observe as o
import rq01_observe as old
import rs01_release as release
import restart_slots_g as deploy
from media_observe import g, fields, need, read, sha

W = o.RS01
INSTALL = release.ROOT
BUILD = release.BUILD/'bounded'
CONTROLLER = old.CONTROLLER
SOURCE = old.W/'operator.tcl'
TEMPLATE = 'd101802f855f605c489e7db2fc11bd5cc14c13ccab167ce30a08a9eb12fdd9ac'
READER = 'd4ce10c7714ea5ba63cb2fdfde541d946358c664b4977711e67f0003f6b42b38'
RECORD = 'restart-slots'
SLOTS = struct.Struct('<IHHQQ9IHH')
MAGIC = 0x31305352
NAMES = ('magic','status','newbase','begin_us','end_us','gen','member','event','scheduled',
         'window','base','offset','psn','target','starts','ends')


def _scope(trial):
    need(trial==W==o.RS01==release.W and W.resolve()==W and W.name=='hi3372-restart-slots-20261228'
         and W.parent.name=='ws63-audio','wrong RS01 scope')


def spec():
    return SimpleNamespace(tcl=W/'operator.tcl',name='restart-slots-2x300')


def image():
    data=release.read(INSTALL/'flash3372/after.bin',release._pin(release.FULL))
    need(len(data)==release.SIZE==297*4096,'wrong RS01 readback length')
    return data


def references():
    app=release.read(BUILD/'application_signed.bin',release._pin(release.SIGNED))
    return g.local_feature_image_witnesses(app,release.read(g.BMIC_CONTROLLER,CONTROLLER))


def _template():
    header,body=release.read(SOURCE,TEMPLATE).decode().split('set objects {\n')
    text,suffix=body.split('\n}\n',1)
    allowed={}
    for line in text.splitlines():
        key,symbol,_,n=line.split()
        allowed[key]=(symbol,int(n))
    need(allowed==old._template()[1] and len(allowed)==49 and RECORD not in allowed and SLOTS.size==64,
         'wrong RQ01 allowlist')
    allowed[RECORD]=('hi3372_restart_slots',SLOTS.size)
    return header,allowed,suffix


def _resolve(tab,link):
    fields(link,elf_sha256=release._pin(release.ELF))
    native=link['native_layout']
    need({'hi3372_restart_queue','hi3372_restart_slots'}<=set(native),'missing native layout')
    symbols=re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+(\S+)$',tab)
    rows={}
    for key,(sym,n) in _template()[1].items():
        matches=[(int(a,16),int(z)) for a,z,s in symbols if s==sym]
        need(len(matches)==1 and matches[0][1]==n and 0x60000000<=matches[0][0]<=0x60020000-n,
             'unbound RS01 object '+key)
        addr=matches[0][0]
        if sym in native:
            fields(native[sym],address=hex(addr),size=n)
        rows[key]=(sym,addr,n)
    spans=sorted((a,a+n) for _,a,n in rows.values())
    need(len(rows)==50 and sum(z for _,_,z in rows.values())==13603 and
         all(a[1]<=b[0] for a,b in zip(spans,spans[1:])),'wrong or overlapping RS01 objects')
    return rows


def objects():
    elf=BUILD/'application.elf'
    need(sha(elf)==release._pin(release.ELF) and release.ELF!=old.release.ELF,'wrong RS01 ELF')
    link=json.loads(release.read(BUILD/'dispatch-link.json',release._pin(release.AUDIT)))
    return _resolve(subprocess.check_output(['readelf','-sW',elf],text=True,timeout=15),link)


def _program(rows):
    header,_,suffix=_template()
    for a,b in ((old.release.SIGNED,release._pin(release.SIGNED)),
                (old.release.ELF[:8],release._pin(release.ELF)[:8]),(old.W.name,W.name)):
        need(header.count(a)==1,'wrong RQ01 header')
        header=header.replace(a,b)
    lines=[f'    {k:23} {sym:34} 0x{addr:08x} {n}' for k,(sym,addr,n) in rows.items()]
    return (header+'set objects {\n'+'\n'.join(lines)+'\n}\n'+suffix).encode()


def program():
    _scope(W)
    return _program(objects())


def layout(trial):
    _scope(trial)
    rows=objects()
    need(read(spec().tcl)==_program(rows),'different RS01 observer')
    return rows


def slots(data):
    """A missing or failed local reservation is evidence, never a release or delivery decision."""
    need(len(data)==SLOTS.size,'wrong RS01 extent')
    if not any(data):
        return None
    row=dict(zip(NAMES,SLOTS.unpack(data),strict=True))
    need(row['magic']==MAGIC and 1<=row['status']<=6,'unknown RS01 header')
    return row


def records(out,stage):
    _scope(out.parent)
    need(stage in ('idle','retired') and out==o.outdir(W,stage),'wrong RS01 stage')
    old.review.window.records(out,stage)
    raw=read(out/(old.RECORD+'.bin'))
    need(len(raw)==old.queue.SIZE and (not any(raw) or
         (stage=='retired' and old.queue.HEADER.unpack_from(raw)==(old.queue.MAGIC,old.queue.SIZE))),
         'stale or invalid RQ01 queue')
    row=slots(read(out/(RECORD+'.bin')))
    need(stage=='retired' or row is None,'stale RS01 reservation')


# Same process, nonce, fixture and binary-file identity checks as the prior reader.
_checked=release._profile(old,READER,('armed','raw_witness'),_scope=_scope,_template=_template,
                          references=references,W=W)
armed,raw_witness=_checked.armed,_checked.raw_witness


def extract(trial,stage,proof):
    """Verify complete snapshots including the extension page, even for an independently retired fault."""
    _scope(trial)
    need(stage in ('idle','retired'),'wrong RS01 readout stage')
    out=o.outdir(trial,stage)
    op=o.get(out/(stage+'-operation.json'))
    row=o.get(out/'result.json')
    fixed=dict(trial=trial.name,serial=g.PROBE,plan_sha256=sha(trial/'plan.json'),
               tcl_sha256=sha(spec().tcl),hi3372_signed_sha256=release._pin(release.SIGNED),
               hi3372_elf_sha256=release._pin(release.ELF),controller_sha256=CONTROLLER,
               signed=release.SIGNED,previous_sha256=release.BEFORE,flash_sha256=release._pin(release.FULL),
               predecessor_readback_sha256=release.rq.FULL,extension_sha256=release.EXT,
               manifest_sha256=release._pin(deploy.RELEASE_MANIFEST))
    fields(proof,**fixed)
    fields(op,**proof)
    fields(op,stage=stage,confirmed=False)
    need(type(op['record_capture_ns']) is int and op['record_capture_ns']>0,'G read timestamp')
    if stage=='retired':
        idle=o.outdir(trial,'idle')/'result.json'
        fields(op,idle_sha256=sha(idle),uart_sha256=sha(out/'uart.bin'),
               g_window_sha256=sha(out/'window.json'))
        base,_=extract(trial,'idle',fixed)
        fields(base,confirmed=True)
        window=o.get(out/'window.json')
        fields(window,**fixed,stage='boot',confirmed=True,boot_exit=0,
               pmu_launch_ns=op['pmu_launch_ns'],uart_sha256=op['uart_sha256'])
        times=(base['record_capture_ns'],op['pmu_launch_ns'],window['window_end_monotonic_ns'],op['record_capture_ns'])
        need(all(type(n) is int and n>0 for n in times) and all(x<y for x,y in zip(times,times[1:])),
             'stale RS01 read')
    hashes=raw_witness(trial,stage)
    confirmed=not op.get('failed_window') and (stage=='idle' or (
        hashes['g_parent_down'] and 'record_decode_error' not in hashes))
    fields(row,**(op|hashes|dict(snapshot_exit=0,snapshot_verified=True,confirmed=confirmed)))
    need('failure' not in row and 'record_decode_error' not in row,'incomplete RS01 capture')
    return row,{k:release.read(out/(k+'.bin'),hashes[k+'_sha256']) for k in _template()[1]}
