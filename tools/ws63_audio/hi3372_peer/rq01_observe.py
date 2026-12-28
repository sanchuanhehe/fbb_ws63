"""Bounded RQ01 G layout and offline evidence. No operator or probe entry point.

The external operator owns installation, idle/retired ordering, the T reset
boundary and the complete paired trial seal. Never infer release from a read.
"""
import json
import os
import re
import subprocess
from types import SimpleNamespace

import media_observe as o
import rq01_release as release
import restart_queue as queue
import same_member_review as review
from media_observe import g, fields, need, read, sha

W = o.RQ01
INSTALL = release.ART/'hi3372-restart-queue-g-install-20261228'
BUILD = release.BUILD/'bounded'
SOURCE = release.ART/'hi3372-same-member-20261228/operator.tcl'
TEMPLATE = '96317c399e2a17ed48e8d929c330271a4f1a371503f35e157b3e92f679b8cd01'
CONTROLLER = '79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36'
RECORD = 'restart-queue'
RELEASE_MANIFEST = 'cc4ebad847161ae59ea2d401d601ef029f2980569e75b38b50b118fcbf0702da'


def _scope(trial):
    need(trial==W==o.RQ01 and W.resolve()==W and W.name=='hi3372-restart-queue-20261228'
         and W.parent.name=='ws63-audio','wrong RQ01 window')


def spec():
    # Only the AP0 readout contract. No T policy, reset or additional stages.
    return SimpleNamespace(tcl=W/'operator.tcl',name='restart-queue-2x300')


def armed(trial):
    """The same dedicated observer owns the two STARTs. No RF task or replay."""
    _scope(trial)
    o.absent(trial, 'passive-transition','passive-inventory','rf.exit','rf.log','live-map-go',
             'media-abort.json','mode-abort.json','observe-exits.json',
             'observed-3372/window.json','observed-3372/result.json')
    arm = trial/'observe-attempt'
    need(arm.is_dir() and not arm.is_symlink(), 'RQ01 not armed')
    fields(o.get(arm/'owner.json'), plan=sha(trial/'plan.json'), pid=os.getpid())


def image():
    return release.read(INSTALL/'flash3372/after.bin',release.FULL)


def references():
    app=release.read(BUILD/'application_signed.bin',release.SIGNED)
    bt=release.read(g.BMIC_CONTROLLER,CONTROLLER)
    return g.local_feature_image_witnesses(app,bt)


def _template():
    raw=release.read(SOURCE,TEMPLATE).decode()
    header,body=raw.split('set objects {\n')
    rows,suffix=body.split('\n}\n',1)
    allowed={}
    for row in rows.splitlines():
        key,symbol,_,length=row.split()
        allowed[key]=(symbol,int(length))
    need(len(allowed)==48 and RECORD not in allowed and queue.SIZE==648,'wrong retained template')
    allowed[RECORD]=('hi3372_restart_queue',queue.SIZE)
    return header,allowed,suffix


def objects():
    """Resolve all 49 independent extents in the bounded ELF, ignoring all old addresses."""
    elf=BUILD/'application.elf'
    need(sha(elf)==release.ELF,'RQ01 ELF')
    tab=subprocess.check_output(['readelf','-sW',elf],text=True,timeout=15)
    symbols=re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+(\S+)$',tab)
    link=json.loads(release.read(BUILD/'dispatch-link.json',release.AUDIT))
    fields(link,elf_sha256=release.ELF)
    rows={}
    for key,(sym,n) in _template()[1].items():
        matches=[(int(a,16),int(b)) for a,b,s in symbols if s==sym]
        need(len(matches)==1 and matches[0][1]==n and 0x60000000<=matches[0][0]<=0x60020000-n,
             'unbound RQ01 object '+key)
        addr=matches[0][0]
        if sym in link['native_layout']:
            fields(link['native_layout'][sym],address=hex(addr),size=n)
        rows[key]=(sym,addr,n)
    spans=sorted((a,a+n) for _,a,n in rows.values())
    need(rows[RECORD]==('hi3372_restart_queue',0x6000f7c0,648) and
         all(x[1]<=y[0] for x,y in zip(spans,spans[1:])),'wrong or overlapping RQ01 extents')
    return rows


def _program(rows):
    header,_,suffix=_template()
    for a,b in ((release.g.SIGNED,release.SIGNED),(review.window.G_ELF[:8],release.ELF[:8]),
                (SOURCE.parent.name,W.name)):
        need(header.count(a)==1,'wrong retained header')
        header=header.replace(a,b)
    lines=[f'    {k:23} {sym:34} 0x{addr:08x} {n}' for k,(sym,addr,n) in rows.items()]
    return (header+'set objects {\n'+'\n'.join(lines)+'\n}\n'+suffix).encode()


def program():
    _scope(W)
    return _program(objects())


def layout(trial):
    _scope(trial)
    rows=objects()
    need(read(spec().tcl)==_program(rows),'wrong RQ01 observer')
    return rows


def records(out,stage):
    """Keep the retained v2 TX, native record and idle-owner contracts intact."""
    _scope(out.parent)
    need(stage in ('idle','retired') and out==o.outdir(W,stage),'RQ01 stage')
    review.window.records(out,stage)
    raw=read(out/(RECORD+'.bin'))
    need(len(raw)==queue.SIZE and (not any(raw) or
         (stage=='retired' and queue.HEADER.unpack_from(raw)==(queue.MAGIC,queue.SIZE))),
         'stale or invalid RQ01 header')


def raw_witness(trial,stage):
    _scope(trial)
    need(stage in ('idle','retired'),'RQ01 readout stage')
    out=o.outdir(trial,stage)
    names={k+'.bin' for k in _template()[1]}
    for core in ('acpu','bt'):
        names.update(core+'-'+kind+'-code-info.bin' for kind in ('live','expected'))
    if stage=='retired':
        names.add('uart.bin')
    need({p.name for p in out.glob('*.bin')}==names and
         all(not (out/f).is_symlink() and (out/f).is_file() and (out/f).stat().st_nlink==1 for f in names),
         'extra, shared or absent RQ01 object')
    for core,data in references().items():
        need(read(out/(core+'-expected-code-info.bin'))==data,'wrong RQ01 reference '+core)
    return o.raw_witness(trial,stage)


def extract(trial,stage,proof):
    """Require outer proof fields and the original complete capture. Preserve failed teardown."""
    _scope(trial)
    need(stage in ('idle','retired'),'RQ01 readout stage')
    out=o.outdir(trial,stage)
    op=o.get(out/(stage+'-operation.json'))
    row=o.get(out/'result.json')
    fixed=dict(trial=trial.name,serial=g.PROBE,plan_sha256=sha(trial/'plan.json'),
               tcl_sha256=sha(spec().tcl),hi3372_signed_sha256=release.SIGNED,
               hi3372_elf_sha256=release.ELF,controller_sha256=CONTROLLER,signed=release.SIGNED,
               previous_sha256=release.prior.FULL,flash_sha256=release.FULL,manifest_sha256=RELEASE_MANIFEST)
    fields(proof,**fixed)
    fields(op,**proof)
    fields(op,stage=stage,confirmed=False)
    need(type(op['record_capture_ns']) is int and op['record_capture_ns']>0,'G read timestamp')
    if stage=='retired':
        idle=o.outdir(trial,'idle')/'result.json'
        fields(op,idle_sha256=sha(idle),uart_sha256=sha(out/'uart.bin'),
               g_window_sha256=sha(out/'window.json'))
        base,_=extract(trial,'idle',fixed)
        window=o.get(out/'window.json')
        fields(base,confirmed=True)
        fields(window,**fixed,stage='boot',confirmed=True,boot_exit=0,
               pmu_launch_ns=op['pmu_launch_ns'],uart_sha256=op['uart_sha256'])
        times=(base['record_capture_ns'],op['pmu_launch_ns'],window['window_end_monotonic_ns'],op['record_capture_ns'])
        need(all(type(n) is int and n>0 for n in times) and all(x<y for x,y in zip(times,times[1:])),
             'stale G read')
    hashes=raw_witness(trial,stage)
    confirmed=not op.get('failed_window') and (stage=='idle' or (
        hashes['g_parent_down'] and 'record_decode_error' not in hashes))
    fields(row,**(op|hashes|dict(snapshot_exit=0,snapshot_verified=True,confirmed=confirmed)))
    need('failure' not in row and 'record_decode_error' not in row,'incomplete RQ01 capture')
    data={k:release.read(out/(k+'.bin'),hashes[k+'_sha256']) for k in _template()[1]}
    return row,data


def combined(fetch,raw):
    """Retain all paired, native and credit verdicts, adding only a local queue projection."""
    data=fetch(RECORD)
    joint=review.combined(fetch,raw)
    return dict(joint,restart_queue=queue.decode_restart_queue(data,joint))
