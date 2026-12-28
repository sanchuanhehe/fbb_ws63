"""Public G305 entry and shared one-board DUE to IDLE implementation.

T301 has a separate prerequisite and separate reviewed entry in maintenance_t.
Standalone evaluation of the *new* resources is a different, later decision.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time
from types import ModuleType,SimpleNamespace

SELF = Path(__file__).absolute()
SITE_DRIVER = 'bf93e264de048c6a5bc2c044185ec387d40dd3208f0afa7a8318bd04d256fe17'


def _load():
    p=SELF.with_name('maintenance_site.py')
    raw=p.read_bytes()
    if p.resolve()!=p or hashlib.sha256(raw).hexdigest()!=SITE_DRIVER:
        raise ValueError('operator identity')
    obj=ModuleType('idle_site')
    obj.__file__=str(p)
    exec(compile(raw,str(p),'exec'),vars(obj))
    return obj


s=_load()
q,m,w,G,T=s.q,s.m,s.w,s.G,s.T
need,js,sha,digest=q.need,q.js,q.sha,q.digest


def _role(sn):
    need(type(sn) is str and sn in (G,T),'unknown board')
    return sn


def _out(sn=G):
    return q.S/'new'/_role(sn)


def _flash(sn=G):
    return q.S/'flash'/_role(sn)


def _formal():
    s._formal()
    need(SELF.resolve()==SELF==q.HERE/'maintenance_g.py','reviewed G operator only')


def _plan(p,sn=G):
    sn=_role(sn)
    pin=q._candidate(p,sn)
    build=q.A/pin['build']
    argv=q.decode(q.due('new/'+sn+'/flash-process.json'))['argv']
    argv[3:5]=[str(build),str(_flash(sn))]
    prior=q.decode(q.due('flash/'+sn+'/metadata.json'))
    flash=prior['flash'][:-1]+[str(build/'ws63-audio-app.fwpkg')]
    owner=w.d.helpers()[0]
    need(argv[1:3]==['tools/iso_probe/serial_flash.py',sn] and argv[5:]==[
        '--entry','ws63-audio','--baud','230400','--flasher',flash[0]]
        and flash[2]==owner.expected['nodes'][sn]['uart'],'fixed board route')
    readback,cfg=q._batch(sn,_out(sn)/'read',q.POST)
    need(cfg.count(b'ws63_ap1_dump')==2 and list(q.POST)==['history','application'],'application only')
    return dict(version=1,operator=sha(q.read(SELF)),site_driver=SITE_DRIVER,profile=m.PROFILE,
                serial=sn,candidate=pin,range=[q.BASE,q.END],argv=argv,reset=prior['reset'],
                flash=flash,flasher=prior['flasher_sha256'],mapping=w.d.UART_MAP,uart=flash[2],
                baud=115200,readback=readback,cfg=sha(cfg),window_ns=q.solo.WINDOW_NS,
                standalone_reset=0,attempts=1,ready_separate=True,**s.NO)


def plan():
    p=q.plan()
    need(digest(p)==m.PROFILE,'wrong profile')
    return _plan(p)


def _request():
    site=s._request()
    result=s._review(site)
    return dict(plan=_plan(q.load(q.M/'plan.json')),site_result=digest(result),
                action=G,profile=m.PROFILE,preceding=site['rollback'],site_review_required=True,
                origin=site['origin'],after=result['end_ns'],**s.NO)


def preflight():
    need(s._root().is_dir(),'site record missing')
    q._unused(G)
    request=_request()
    q._unused(G)
    return request


def _tty_check(owner,proof,topology,bridges,pid,sn=G):
    # Exactly one owned UART. The two probes, the other UART and both bridges must be free.
    need(type(pid) is int and pid>1,'invalid UART owner')
    expected=owner.expected
    tty=expected['nodes'][_role(sn)]['uart']
    need(js(proof)==js(dict(expected,owners={**expected['owners'],tty:[pid]}))
         and topology==owner.bridge and bridges==owner.extra,'serial exclusivity')


def _tty_state(fd,sn=G):
    owner,_,watch=w.d.helpers()
    def sample(pid):
        def compare(proof,topology,bridges,*,serial=None,observer_pid=None):
            need(serial is observer_pid is None,'unexpected observer')
            _tty_check(owner,proof,topology,bridges,pid,sn)
        proxy=SimpleNamespace(expected=owner.expected,extra=owner.extra,compare=compare)
        return w.z.state(fd,proxy,watch,sn)
    return sample


def _receipt(p):
    sn=_role(p['serial'])
    folder=_flash(sn)
    x=q.load(folder/'metadata.json')
    need(q.load(folder/'devices.json')==q.decode(q.read(q.ROOT/'tools/iso_probe/devices.json',p['mapping'])),
         'UART mapping')
    expected=dict(serial=sn,entry='ws63-audio',image_sha256=q.solo.SIGNED[sn],reset=p['reset'],flash=p['flash'],
                  flasher_sha256=p['flasher'],package_sha256=p['candidate']['files']['ws63-audio-app.fwpkg'],
                  phase='finished',terminal=True,reset_exit=0,flash_exit=0,
                  reset_pid=x['reset_pid'],flash_pid=x['flash_pid'])
    need(js(x)==js(expected) and type(x['reset_pid']) is type(x['flash_pid']) is int
         and min(x['reset_pid'],x['flash_pid'])>1 and x['reset_pid']!=x['flash_pid'],'loader receipt')
    reset=q.read(folder/'reset.log')
    need(reset.count(b'RESET_ASSERTED')==reset.count(b'RESET_RELEASED')==1
         and reset.index(b'RESET_ASSERTED')<reset.index(b'RESET_RELEASED')
         and reset.endswith(b'shutdown command invoked\n') and not re.search(rb'(?m)^Error\s*:',reset)
         and q.read(folder/'flash.log').count(b'Flashing completed successfully!')==1,'loader completion')
    return x


def _send(request,check,tty):
    """Exact archived wrapper, no timeout or replacement process. One live tty check."""
    _formal()
    sn=_role(request['action'])
    p=request['plan']
    need(p==_plan(q.load(q.M/'plan.json'),sn) and not os.path.lexists(_flash(sn)),'previous attempt')
    parent=_out(sn)
    m._save(parent/'preflight.json',request)
    with (parent/'serial.log').open('xb') as log:
        check()
        start=time.monotonic_ns()
        need(request['after']<start<request['origin']+3600*10**9,'expired site')
        # Never signal an in-flight transfer. Wait for the launched wrapper even on a failed witness.
        prior=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGHUP,signal.SIGTERM,signal.SIGINT})
        try:
            proc=subprocess.Popen(p['argv'],cwd=q.ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                env={'PATH':'/usr/bin:/bin','LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1'})
            try:
                m._save(parent/'loader.json',dict(pid=proc.pid,start_ns=start,argv=p['argv']))
                path=_flash(sn)/'metadata.json'
                while proc.poll() is None:
                    time.sleep(.1)
                    if not path.exists():continue
                    try:info=q.load(path)
                    except json.JSONDecodeError:continue  # original tool overwrites partial metadata
                    if info['phase']=='waiting_flash_terminal':
                        need(info['serial']==sn and info['flash']==p['flash'] and info['reset']==p['reset']
                             and info['reset_exit']==0 and info['terminal'] is False,'in-flight scope')
                        point=tty(info['flash_pid'])
                        need(proc.poll() is None,'lost flash process')
                        m._save(parent/'flash-owner.json',point)
                        break
            finally:
                status=proc.wait()
                m._save(parent/'flash-process.json',dict(start_ns=start,end_ns=time.monotonic_ns(),
                                                         exit=status,argv=p['argv']))
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK,prior)
    need(status==0 and (parent/'flash-owner.json').is_file(),'failed or missing flash process evidence')
    _receipt(p)


# Present in both archived connected streams. A single stale connected row
# before the new isolated BOOT cannot be assigned to this transaction.
PAIRED_ONLY=(b'[AUDIOCTRL] BOUND ',b'[AUDIOCTRL] IOB_PARAMETER_PACKET ',
             b'[AUDIOPCM] CYCLE ',b'[AUDIOPCM] SESSION ',b'[AUDIOPCM] SOURCE_RUN ')


def _isolated(sn,raw,pin,window):
    result=q.solo.verify(sn,raw,pin,window)
    need(not any(tag in raw for tag in PAIRED_ONLY),'connected stream residue')
    return result


def _listen(p,serial,tty):
    _formal()
    sn=_role(p['serial'])
    out=_out(sn)
    raw=bytearray()
    reads=[]
    origin=time.monotonic_ns()
    with serial.Serial(p['uart'],115200,timeout=.25,exclusive=True) as dev, (out/'solo.uart.bin').open('xb') as f:
        while (begin:=time.monotonic_ns()-origin)<q.solo.WINDOW_NS:
            x=dev.read(4096)
            reads.append([begin,time.monotonic_ns()-origin,len(x)])
            if x:
                raw.extend(x)
                f.write(x)
                f.flush()
            if len(reads)==1:
                m._save(out/'uart-owner.json',dict(pid=os.getpid(),state=tty(os.getpid())))
    window=q.solo.record(sn,raw,p['candidate'],origin,reads)
    m._save(out/'solo-window.json',window)
    return _isolated(sn,bytes(raw),p['candidate'],window)


def _transfer(request):
    sn=_role(request['action'])
    out=_out(sn)
    p=request['plan']
    meta=_receipt(p)
    loader,flash,window,live,uart,earlier,later=[q.load(out/(name+'.json')) for name in (
        'loader','flash-process','solo-window','flash-owner','uart-owner','before','after')]
    need(q.read(out/'preflight.json')==js(request) and type(loader['pid']) is int and loader['pid']>1
         and len({loader['pid'],meta['flash_pid'],meta['reset_pid'],uart['pid']})==4
         and loader['argv']==flash['argv']==p['argv'] and type(flash['exit']) is int and flash['exit']==0
         and loader['start_ns']==flash['start_ns'],'flash execution')
    signature=_isolated(sn,q.read(out/'solo.uart.bin'),p['candidate'],window)
    owner=w.d.helpers()[0]
    for point in (earlier,later):
        owner.compare(point['live'],point['topology'],point['bridge'])
    for point,pid in ((live,meta['flash_pid']),(uart['state'],uart['pid'])):
        _tty_check(owner,point['live'],point['topology'],point['bridge'],pid,sn)
    pre=q.load(q.M/(sn+'.json'))
    owner.compare(pre['owner']['live'],pre['owner']['topology'],pre['owner']['bridge'])
    need(js(pre)==js(dict(action=sn,owner=pre['owner'],profile=m.PROFILE,site=q.SITE,
                           preceding=request['preceding'])),'wrong predecessor')
    end=window['start_ns']+signature['observed_ns']
    order=[request['after'],pre['owner']['stamp'],earlier['stamp'],flash['start_ns'],live['stamp'],
           flash['end_ns'],window['start_ns'],uart['state']['stamp'],end,later['stamp']]
    need(all(type(k) is int for k in order) and order==sorted(set(order))
         and flash['start_ns']-request['origin']<3600*10**9,'board chronology')
    return signature,later['stamp']


def _post(p,after,state):
    """Read only the two POST ranges once. The old preimage operator remains unchanged."""
    _formal()
    sn=_role(p['serial'])
    m._drivers()
    folder=_out(sn)/'read'
    need(folder.resolve()==folder and not os.path.lexists(folder),'post read consumed')
    state(sn)
    folder.mkdir(mode=0o700)
    argv=w.ap1()(sn,q.POST,folder)
    cfg=q.read(folder/'readback.cfg',p['cfg'])
    need(argv==p['readback'] and (argv,cfg)==q._batch(sn,folder,q.POST),'post read command')
    before=state(sn)
    need(before['stamp']>after,'post order')
    m._save(folder/'before.json',dict(argv=argv,config=sha(cfg),state=before))
    path=folder/'openocd.log'
    need(q.read(folder/'readback.cfg')==cfg,'changed command')
    with path.open('xb') as log:
        start=time.monotonic_ns()
        proc=subprocess.Popen(argv,cwd=w.d.HS,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        try:
            while proc.poll() is None:
                if b'CODE_BEGIN=running' in q.read(path):
                    current=state(sn,proc.pid)
                    need(proc.poll() is None,'lost post observer')
                    m._save(folder/'during.json',current)
                    break
                time.sleep(.05)
        finally:
            status=proc.wait()
            m._save(folder/'process.json',dict(argv=argv,exit=status,start_ns=start,end_ns=time.monotonic_ns(),serial=sn))
            m._save(folder/'after.json',dict(pid=proc.pid,status=status,state=state(sn)))
    q._ap1(sn,folder,after,True)
    for name in ('process.json','application.bin','history.bin'):
        os.link(folder/name,_out(sn)/name)


def _verify(pin,sn=G):
    out=_out(sn)
    actual=q.read(out/'application.bin')
    image=q.read(q.A/pin['build']/'ws63-audio-sign.bin',q.solo.SIGNED[sn])
    expected=image.ljust(q.SIZE,b'\xff')
    return dict(signed=actual[:len(image)]==image,tail=actual[len(image):]==expected[len(image):],
        all_bytes=actual==expected,actual=sha(actual),expected=sha(expected),length=len(actual),
        range=[q.BASE,q.END],app=sha(image),signed_length=len(image),receipt=sha(q.read(_flash(sn)/'metadata.json')),
        history=int.from_bytes(q.read(out/'history.bin'),'little'),boot_sha=sha(q.read(out/'solo.uart.bin')),
        window_sha=sha(q.read(out/'solo-window.json')))


def _review(request):
    """Full readback, timing and transport only. No quiet or device conclusion."""
    sn=_role(request['action'])
    signature,last=_transfer(request)
    pin=request['plan']['candidate']
    out=_out(sn)
    proof=q._ap1(sn,out/'read',last,True)
    for key in ('history.bin','application.bin','process.json'):
        need(q.read(out/key)==q.read(out/'read'/key),'wrong readback')
    need(js(_verify(pin,sn))==q.read(out/'verify.json') and q.solo.evidence(q.A,sn,pin)==signature,'board readback')
    records={p.name:sha(q.read(p)) for p in out.iterdir() if p.name!='read'}
    records.update({'flash/'+p.name:sha(q.read(p)) for p in _flash(sn).iterdir()})
    return dict(scope=digest(request),serial=sn,solo=signature,ap1=proof,records=digest(records),
                end_ns=proof['end_ns'],quarantine=digest(q.load(q.M/(sn+'.json'))),resources_separate=True,**s.NO)


def review():
    return _review(_request())


def _single(request,site,state,tty,serial,*,peer=None):
    """Exactly one board after its own verified preflight. No fall-through to the next board."""
    _formal()
    sn=_role(request['action'])
    need((sn==G and peer is None) or (sn==T and callable(peer)),'wrong peer guard')
    p=request['plan']
    need(p==_plan(q.load(q.M/'plan.json'),sn) and site==q.SITE,'wrong installation')
    need(state(sn)['stamp']>request['after'],'stale site observation')
    stamp=m._consume(sn,request,site,state)
    need(stamp>request['after'],'predecessor chronology')
    out=_out(sn)
    if sn==G:out.parent.mkdir(mode=0o700)
    out.mkdir(mode=0o700)
    def check():
        if peer is not None:peer()
        m._drivers()
        point=state(sn)
        need(point['stamp']>stamp,'owner chronology')
        m._save(out/'before.json',point)
    _send(request,check,tty)
    _listen(p,serial,tty)
    m._save(out/'after.json',state(sn))
    _,last=_transfer(request)
    _post(p,last,state)
    m._save(out/'verify.json',_verify(p['candidate'],sn))


def _install(reviewed,site,state,tty,serial):
    _formal()
    request=preflight()
    need(reviewed==digest(request) and site==q.SITE,'independent G review required')
    _single(request,site,state,tty,serial)
    return review()


def install(reviewed,site):
    """G only. Requires externally confirmed operator scope and continuous peer exclusion."""
    _formal()
    with m._lock() as fd:
        import serial
        need(callable(serial.Serial),'serial support')
        m._drivers()
        m._backups()
        return _install(reviewed,site,m._state(fd),_tty_state(fd),serial)
