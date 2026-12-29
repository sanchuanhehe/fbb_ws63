"""G305/T301 DUE fault isolation: exact AP1 preimages and local rollback packages only.

No reset, UART, deployment or media entry. One separately reviewed attempt, no retry.
All site-dependent actions require the real repository path and operator attestation.
"""
import ast
import binascii
from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
from types import ModuleType

SELF = Path(__file__).absolute()
GUARD = 'df0ee973a727ef04f5132d040c7210fe45f33dc61aadbf809b6ecf2fe46eb4d5'
PROFILE = 'd77ba23b21d608c9dcb7f5d95197bed89386f5f522e250207eede4e40fd93e6c'
BACKUPS = 'c0c664094f63b8b580af3ab009b7fe22281428fe8734d927a7cef1278f3eda77'


def _load():
    p = SELF.with_name('quarantine.py')
    raw = p.read_bytes()
    if p.resolve()!=p or hashlib.sha256(raw).hexdigest()!=GUARD:
        raise ValueError('quarantine identity')
    m = ModuleType('idle_quarantine')
    m.__file__ = str(p)
    exec(compile(raw,str(p),'exec'),vars(m))
    return m


q = _load()
need, read, sha, js, digest = q.need, q.read, q.sha, q.js, q.digest
G, T = q.solo.PAIR
PHASES = (('old',G),('old',T))


def _write(path, raw):
    need(path.resolve()==path and path.is_relative_to(q.R), 'unsafe destination')
    with path.open('xb') as f:
        need(f.write(raw)==len(raw),'short evidence write')
        f.flush()
        os.fsync(f.fileno())


def _save(p,x):
    _write(p,js(x))


def _pack(path, loader, image):
    """Original two-entry PAIRS package reader, without its operator imports."""
    src = q.w.z.a.sealed(q.A/q.solo.OLD,q.PAIRS,'operator/precheck.py')
    need(sha(src)=='d9003fe9fb148b38a772cd1da86eab8c57fcd8bce67c8c501d6cf038413a375c','reader')
    fn, = [n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=='fwpackage']
    ns = dict(B=q.BASE,target=q.END,binascii=binascii,struct=struct,require=need,sha=lambda p:sha(read(p)))
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'archived-package-reader','exec'),ns)
    return ns['fwpackage'](path,loader,image)


def _partition(block):
    need(len(block)==256, 'partition length')
    magic,_,_,offset,count = struct.unpack_from('<IIIHB',block)
    need(magic==0x4b87a54b and count==16 and count+15<=offset<=256-8*count,'partition header')
    entries={block[i+15]:struct.unpack_from('<II',block,offset+8*i) for i in range(count)}
    need(len(entries)==count and entries[32]==(0x30000,0x240000)
         and 0x230000==q.BASE<q.END==0x3e6000<=0x470000 and
         all(not size or k==32 or start+size<=0x30000 or start>=0x270000
             for k,(start,size) in entries.items()),'partition bounds')


def _backups():
    """Verify the retained backup as a file; only the public partition block is interpreted."""
    index = q.decode(read(q.ROOT/'tools/ws63_audio/configs/pcm-source-preclaim-trace.json',BACKUPS))
    for sn in (G,T):
        ref = index['original_backups'][sn]
        p = q.ROOT/ref['path']
        need(p.resolve()==p and p.is_relative_to(q.ROOT) and p.stat().st_size==0x400000,'backup coverage')
        with p.open('rb') as stream:
            h = hashlib.sha256()
            for block in iter(lambda:stream.read(65536),b''):
                h.update(block)
            stream.seek(0x380)
            need(h.hexdigest()==ref['sha256'] and stream.read(256)==q.history(sn,'partition.bin'),
                 'archive or partition mismatch')


def plan():
    profile = q.plan()
    need(digest(profile)==PROFILE,'wrong quarantine plan')
    batches=[]
    for kind,sn in PHASES:
        folder = q.S/kind/sn
        argv,cfg = q._batch(sn,folder,q.PRE)
        need(cfg.count(b'ws63_ap1_dump')==5 and b'set WS63_FLASH 0\n' in cfg and not re.search(
             rb'(?i)\b(reset|halt|resume|mww|mwh|mwb|program|load_image|write_memory)\b',cfg), 'non-read batch')
        batches.append(dict(phase=kind,serial=sn,argv=argv,config=sha(cfg)))
    for sn in (G,T):
        _partition(q.history(sn,'partition.bin'))
        pin = profile['installations'][sn]
        build = q.A/pin['build']
        fw = _pack(build/'ws63-audio-app.fwpkg',build/'loaderboot.bin',build/'ws63-audio-sign.bin')
        need(fw['package_sha']==pin['files']['ws63-audio-app.fwpkg'] and fw['loader_sha']==q.LOADER
             and fw['payload_sha']==q.solo.SIGNED[sn],'candidate package')
    return dict(version=2,operator=sha(read(SELF)),guard=GUARD,quarantine=PROFILE,backup_index=BACKUPS,
                window=q.R.name,drivers=q.w.d.DRIVERS,batches=batches,preimages=1,boards=[G,T],
                archived=profile['prior']['expired'],
                resets=0,halts=0,uart=0,device_writes=0,retries=0,**q.FAIL)


def _context():
    need(SELF.resolve()==SELF==q.HERE/'maintenance.py' and q.ROOT==Path.cwd() and q.ROOT.name=='fbb_ws63'
         and sys.flags.isolated and sys.dont_write_bytecode and __debug__ and
         not any(k in os.environ for k in ('WS63_DEVICES','OPENOCD_SCRIPTS','LD_PRELOAD',
                                         'LD_LIBRARY_PATH','BASH_ENV','ENV')), 'reviewed repository only')
    need(not os.path.lexists(q.TRIAL) and q.A.resolve()==q.A and q.R.resolve()==q.R
         and shutil.disk_usage(q.A).free>1024**3, 'workspace, alias or media window')


def _drivers():
    for name,h in q.w.d.DRIVERS.items():
        read(q.w.d.HS/name,h)


@contextmanager
def _lock():
    _context()
    fd = os.open(q.A,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield fd
    finally:
        os.close(fd)


def freeze(reviewed):
    """Freeze only the reviewed files. No device access."""
    with _lock():
        p = plan()
        need(reviewed==digest(p) and not os.path.lexists(q.R),'plan mismatch or window exists')
        q.R.mkdir(mode=0o700)
        q.S.mkdir(mode=0o700)
        q.M.mkdir(mode=0o700)
        _save(q.R/'maintenance.json',p)
        profile=q.plan()
        need(digest(profile)==PROFILE,'changed candidate')
        _save(q.M/'plan.json',profile)
        return dict(plan=reviewed,profile=PROFILE,**q.FAIL)


def _bound():
    p = plan()
    need(read(q.R/'maintenance.json')==js(p) and sha(read(q.M/'plan.json'))==PROFILE,'operator drift')
    return p


def preflight():
    return dict(maintenance=digest(_bound()),check=q.preflight('preimages'),**q.FAIL)


def _observe(sn, folder, ranges, previous, expected, state):
    """Single checked running AP1 read. Wait for this subprocess only, including on errors."""
    _context()
    _drivers()
    need(sn in (G,T) and list(ranges.items())==list(q.PRE.items()) and
         folder==q.S/'old'/sn, 'outside preimage scope')
    need(folder.resolve()==folder and not os.path.lexists(folder),'previous or aliased AP1 attempt')
    state(sn)
    folder.mkdir(mode=0o700)
    cmd = q.w.ap1()(sn,ranges,folder)
    cfg = read(folder/'readback.cfg')
    need(cmd==expected['argv'] and sha(cfg)==expected['config'] and sn==expected['serial']
         and q._batch(sn,folder,ranges)==(cmd,cfg),'wrong readback batch')
    first=state(sn)
    need(first['stamp']>previous,'out of order observer')
    _save(folder/'before.json',dict(argv=cmd,config=sha(cfg),state=first))
    path=folder/'openocd.log'
    need(read(folder/'readback.cfg')==cfg, 'changed command')
    with path.open('xb') as log:
        start=time.monotonic_ns()
        proc=subprocess.Popen(cmd,cwd=q.w.d.HS,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        try:
            while proc.poll() is None:
                if b'CODE_BEGIN=running' in read(path):
                    active = state(sn,proc.pid)
                    need(proc.poll() is None,'observer finished before ownership witness')
                    _save(folder/'during.json',active)
                    break
                time.sleep(.05)
        finally:
            status=proc.wait()
            end=time.monotonic_ns()
            _save(folder/'process.json',dict(argv=cmd,exit=status,start_ns=start,end_ns=end,serial=sn))
            _save(folder/'after.json',dict(status=status,pid=proc.pid,state=state(sn)))
    need(status==0 and (folder/'during.json').is_file(),'incomplete observer')


def _state(fd):
    owner,_,watch = q.w.d.helpers()
    return lambda sn,pid=None:q.w.z.state(fd,owner,watch,sn,pid)


def _consume(step, reviewed, site, state):
    record = {k:reviewed[k] for k in ('action','profile','preceding')}
    record.update(owner=state(T if step==T else G),site=site)
    q.before_install(step,record)
    state(T if step==T else G)
    _save(q.M/(step+'.json'),record)
    return record['owner']['stamp']


def _capture(p, check, site, state):
    _context()
    previous = _consume('preimages',check,site,state)
    for i,(phase,sn) in enumerate(PHASES):
        expected = p['batches'][i]
        need(expected['phase']==phase and expected['serial']==sn,'unexpected role')
        if sn==G:
            (q.S/phase).mkdir(mode=0o700)
        folder=q.S/phase/sn
        _observe(sn,folder,q.PRE,previous,expected,state)
        previous=q._ap1(sn,folder,previous)['end_ns']
    state(T)
    need(_bound()==p, 'operator changed during preimages')
    return q.preimages()


def capture(reviewed,site):
    """Revalidate both previous passes and take a new G,T pair. No flash or UART."""
    with _lock() as fd:
        expected=preflight()
        need(digest(expected)==reviewed and site==q.SITE,'independent preimage review required')
        _drivers()
        _backups()
        p=_bound()
        need(expected['maintenance']==digest(p),'different operator')
        return _capture(p,expected['check'],site,_state(fd))


def before_package():
    q._unused(G)
    need(not any(os.path.lexists(q.S/name) for name in ('restore','recovery.json')), 'already attempted')
    return dict(maintenance=digest(_bound()),preimages=digest(q.preimages()),**q.FAIL)


def _restore(sn,pin):
    folder=q.S/'restore'/sn
    folder.mkdir(mode=0o700)
    image=q.S/'old'/sn/'application.bin'
    loader=q.A/pin['build']/'loaderboot.bin'
    # Reuse only the same two-entry layout, header and verified loader bytes.
    template=q.due('restore/'+sn+'/restore.fwpkg')
    prior=read(image,pin['rollback']['payload_sha'])
    data=template[:-q.SIZE-16]+prior+bytes(16)
    need(len(prior)==q.SIZE and all(prior==read(q.PREVIOUS/'board'/stage/sn/'application.bin')
                                  for stage in ('old','confirm'))
         and sha(data)==pin['rollback']['package_sha'] and sha(read(loader))==q.LOADER,'rollback identity')
    path=folder/'restore.fwpkg'
    _write(path,data)
    actual=_pack(path,loader,image)
    need(js(actual)==js(pin['rollback']),'recovery package mismatch')
    return actual


def package(reviewed):
    """Local packages only. Reject stale, missing or repeated preimages."""
    with _lock():
        expected=before_package()
        need(digest(expected)==reviewed,'independent recovery review required')
        _backups()
        p=q._profile()
        need(digest(p)==PROFILE and digest(q.preimages())==expected['preimages'],'changed readback')
        (q.S/'restore').mkdir(mode=0o700)
        rows={sn:_restore(sn,p['installations'][sn]) for sn in (G,T)}
        _save(q.S/'recovery.json',rows)
        return review()


def review():
    return dict(maintenance=digest(_bound()),recovery=digest(q.recovery()),**q.FAIL)
