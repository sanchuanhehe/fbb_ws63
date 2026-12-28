"""A single separately approved IDLE G305/T301 capture. No install, recovery or retry.

plan, preflight and review are offline. Only run can use the devices.
The ceremony is intentionally separate from the archived DUE and PAIRS operators.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from types import ModuleType

SELF=Path(__file__).absolute()
PRIOR='2faf45179e8263a435f8785aa12e69bb6536f2c53153b22ed6d0fd879bfc6069'
LIVE='59f577797d61a8f9b92154bbfc20c11645deb56fb711481c42e6f9b15ba40f70'
RETAINED='46f7a508ad2c7dabbab96df0d8c58c896e6d0b4c77db302f56f83399f67ecf8e'
EXPECTED='ac8fac6ca09f9f429b65ed554ec37301333bbe79bbba6f38682b421905d81775'
RESET='6440619a865ffe96893ee2a0f22de68b3ce0ae1d2f4d4b2e69112f00be6701dd'
SITE='idle-only-305-301-exclusive-no-intervening-reset-or-radio-activity-ready-for-one-T-then-G-trial'
WALL=(0xa39f58,508)  # Both pinned IDLE ELF host_wall_report symbols.
TTL=3600*10**9


def _load():
    path=SELF.with_name('maintenance_t.py')
    raw=path.read_bytes()
    if path.resolve()!=path or hashlib.sha256(raw).hexdigest()!=PRIOR:
        raise ValueError('T operator identity')
    obj=ModuleType('idle_t')
    obj.__file__=str(path)
    exec(compile(raw,str(path),'exec'),vars(obj))
    return obj


t=_load()
r,g,m,q,w,G,T=t.r,t.g,t.m,t.q,t.w,t.G,t.T
need,read,load,sha,digest,save=q.need,q.read,q.load,q.sha,q.digest,m._save
PAIR=(G,T)
TOOLS=q.HERE.parent
PY=str(Path.home()/'.hs-fbb/venv/bin/python3')
N={s:q.A/f'build-host-relay-idle-node{i}-20261228' for i,s in enumerate(PAIR,1)}


def _compact(value):
    return sha(json.dumps(value,sort_keys=True,separators=(',',':')).encode('ascii'))


def _inventory(folder,expected):
    entries={p.name:sha(read(p)) for p in folder.glob('*.py') if not p.name.startswith('test_')}
    need(_compact(entries)==expected,'observer drift')
    return entries


def _argv():
    return [PY,'tools/ws63_audio/control_campaign.py',q.TRIAL.name,'--node1-build',str(N[G]),
            '--node2-build',str(N[T]),'--client-serial',G,'--periodic-body-capture','--seconds','60','--full-window']


def _inputs():
    read(q.ROOT/'tools/iso_probe/devices.json',w.d.UART_MAP)
    read(q.ROOT/'tools/iso_probe/devices.py','8f6d5e52142de31ca56edc669e0120a46f53a5406adfc74386698ccccbd3e397')
    return _inventory(TOOLS,LIVE)


def plan():
    """Immutable boards and checker delta. No operational window or device required."""
    current=_inputs()
    pins=q.solo.bindings(q.A,q.SDK)
    for sn in PAIR:
        build=N[sn]
        need(build.name==pins[sn]['build'],'wrong build')
        sdk=_inventory(build/'tools',RETAINED)
        files=load(build/'manifest.json')['files']
        for k,v in files.items():
            need((build/k).resolve().is_relative_to(build),'build path')
            read(build/k,v['sha256'])
    delta={k:[sdk.get(k),current.get(k)] for k in sorted(sdk.keys()|current.keys()) if sdk.get(k)!=current.get(k)}
    return dict(version=1,operator=sha(read(SELF)),prior=PRIOR,profile=m.PROFILE,boards=pins,
        sdk_tools=RETAINED,tools=LIVE,delta=delta,expected=EXPECTED,drivers=w.d.DRIVERS,
        mapping=w.d.UART_MAP,command=_argv(),wall=list(WALL),reset_order=[T,G],reset_commands=RESET,
        retries=0,observe_s=60,source_segments=2,nominal_frames_each=300,rf=0,site_required=True,**q.FAIL)


def _unused():
    need(all(not os.path.lexists(q.S/p) for p in ('paired-intent.json','admit','admit-history',
        'used','campaign.log','campaign-pid.json','campaign-process.json','terminal.json','exit','post','final.json','review.json'))
        and not os.path.lexists(q.TRIAL),'paired attempt consumed')


def _binding():
    bound={sn:{key:sha(read(q.S/f/sn/name)) for key,f,name in (
        ('snapshot','ready','snapshot.json'),('image','new','verify.json'),
        ('receipt','flash','metadata.json'),('history','new','history.bin'))} for sn in PAIR}
    bound['ready_files']=digest({p.name:sha(read(p)) for p in (
        t._marker('before'),t._marker('after'),r._intent(G),r._intent(T),r._mark(G,'return'),r._mark(T,'return'))})
    return bound


def preflight():
    """Do not infer consent from the two installation checks. Seal them before use."""
    _unused()
    p=plan()
    need(sha(read(q.M/'plan.json'))==m.PROFILE,'quarantine profile')
    ready=t.review_ready()
    origin=load(q.M/'preimages.json')['owner']['stamp']
    after=ready['t_ready']['end_ns']
    need(ready['t_ready']['new_t_resources_quiet'] is True and origin<after and
         not ready['due_safe'] and not ready['media_authorized'],'wrong predecessor')
    _unused()
    return dict(plan=p,ready=ready,binding=_binding(),origin=origin,after=after)


def _formal():
    t._formal()
    need(SELF.resolve()==SELF==q.HERE/'campaign.py','production campaign only')


def _live(deadline,after,stamp):
    need(type(stamp) is int and after<stamp<deadline,'stale preimages, clock or ready')


def _snapshot(sn,stage):
    folder=q.S/stage/sn
    p=load(folder/'snapshot.json')
    r._clean(p,sn)
    need(r._script(p,sn)==read(folder/'snapshot.tcl'),'snapshot command')
    save(folder/'quiet.json',dict(serial=sn,quiet=True,live_image=True,sha256=sha(read(folder/'snapshot.json'))))
    pin=q._candidate(load(q.M/'plan.json'),sn)
    h=q._quiet(sn,pin,folder,g._flash(sn)/'metadata.json')
    if stage=='admit':
        ready=load(q.S/'ready'/sn/'snapshot.json')
        need(all(p[k]==ready[k] for k in ('values','arrays','layout','expressions')),'post-ready state changed')
    return h


def _short(sn,stage,state):
    """PAIRS running AP1 batches, one 4-byte history plus post-only wall and repeat."""
    need(sn in PAIR and stage in ('admit-history','post'),'unsupported short read')
    need(SELF.resolve()==SELF==q.HERE/'campaign.py' and (q.S/'paired-intent.json').is_file(),
         'no paired operation')
    folder=q.S/stage/sn
    spans=dict(history=q.PRE['history'])
    if stage=='post':spans.update(first=WALL,repeat=WALL)
    before=state(sn)
    folder.mkdir(mode=0o700)
    argv=w.ap1()(sn,spans,folder)
    need((argv,read(folder/'readback.cfg'))==q._batch(sn,folder,spans),'AP1 command')
    with (folder/'openocd.log').open('xb') as log:
        start=time.monotonic_ns()
        code=subprocess.run(argv,cwd=w.d.HS,stdin=subprocess.DEVNULL,stdout=log,
            stderr=subprocess.STDOUT,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'}).returncode
    save(folder/'process.json',dict(argv=argv,start_ns=start,end_ns=time.monotonic_ns(),exit=code,serial=sn,before=before,after=state(sn)))
    text=read(folder/'openocd.log').decode('ascii')
    w.transport(text.splitlines())
    need(code==0 and text.endswith('shutdown command invoked\n') and not re.search(
        r'READBACK_FAILED|(?im:^Error\s*:|\bhalted\b|\bresetting\b)',text) and
        re.findall(r'(?m)^CODE_.*$',text)==['CODE_BEGIN=running','CODE_END=running'] and
        re.findall(r'(?m)^dumped (\d+) bytes ',text)==[str(n) for _,n in spans.values()] and
        text.count('Dump image success!')==len(spans),'AP1 incomplete')
    data={k:read(folder/(k+'.bin')) for k in spans}
    need(all(len(data[k])==n for k,(_,n) in spans.items()),'AP1 range')
    return data


def _terminal(folder):
    """Safe normal end only, independent of the performance result."""
    meta=folder/'campaign.json'
    h=load(meta)
    need(h['termination_reason']=='observation_deadline' and 'error' not in h and
         h['full_window_requested'] is True and h['requested_seconds_after_resets']==60 and
         h['observed_seconds_after_resets']>=60 and h['periodic_body_capture_version']==1 and
         h['periodic_body_fault_capture_version']==0 and 'fault_injection' not in h and
         h['reset_boundary_version']==1 and _compact(h['reset_commands'])==RESET and
         [e['serial'] for e in h['reset_events']]==[T,G] and
         _compact(h['expected_boards'])==EXPECTED and _compact(h['periodic_observer_tools'])==LIVE and
         load(folder/'devices.json')==load(q.ROOT/'tools/iso_probe/devices.json') and
         load(folder/'timeline.json')==[],'wrong campaign or incomplete collection')
    a,b=h['reset_events']
    need(0<=a['started_s']<a['finished_s']<=b['started_s']<b['finished_s'] and
         all(type(e['pid']) is int and e['pid']>1 for e in (a,b)),'reset chronology')
    r._policies()
    if str(TOOLS) not in sys.path:sys.path.insert(0,str(TOOLS))
    from secure_pcm_evidence import campaign_child_epoch
    from service_channel_evidence import native_channel_rows
    evidence={}
    sides=set()
    for role,sn in enumerate(PAIR):
        uart=folder/(sn+'.uart.bin')
        data,epoch=campaign_child_epoch(uart,meta,role)
        raw=read(uart)
        need(raw.endswith(b'\n') and b'[AUDIO' not in raw[:epoch['reset_offset']] and
             not any(k in raw for k in (b'Exception',b'PANIC',b'DISCOVERY_CLEANUP',b'FAIL_CLEANUP')),
             'old epoch, truncated stream or firmware fault')
        q.solo.pair_terminal(sn,data)
        pcm=f'[AUDIOPCM] END node={role+1} fault=0 '.encode()
        need(data.count(b'[AUDIOPCM] END ')==data.count(pcm)==1 and
             data.count(b'PREBIND_RETIRED ')==1 and data.count(b'LLCP_END ')==1,
             'PCM or prebind retirement')
        bind,ready,retired,closed=native_channel_rows(data)
        need(all(len(x)==data.count(tag)==1 for x,tag in zip((bind,ready,retired,closed),
           (b'SERVICE_CHANNEL_BIND ',b'SERVICE_CHANNEL_READY ',b'SERVICE_CHANNEL_RETIRED ',b'PCM_CONFIG_CLOSE '))),
           'missing native lifetime')
        need(int(bind[0][1])==int(ready[0][1])==role and tuple(map(int,retired[0].groups())) in
             ((1,1,0),(0,0,1)),'unconfirmed termination')
        sides.add(retired[0].groups())
        down=list(re.finditer(rb'(?m)^\[AUDIOCTRL\] CONNECTION id=(\d+) state=([12]) reason=\d+ irq=0\r?$',data))
        need(len(down)==data.count(b'[AUDIOCTRL] CONNECTION ')==2 and down[0][1]==down[1][1] and
             (down[0][2],down[1][2])==(b'1',b'2') and down[0].start()<bind[0].start()<ready[0].start()<
             retired[0].start()<closed[0].start()<down[1].start()<data.find(b'PREBIND_RETIRED generation=1 ')<
             data.index(pcm)<data.find(b'LLCP_END close=0 destroyed=1 queued=0 ')<
             data.index(b'[AUDIOCTRL] END '),'disconnect or close')
        evidence[sn]=epoch
    need(len(sides)==2,'inconsistent end roles')
    return evidence


def _window(request,state):
    """Inherited reset and UART handling. The child owns both ports until it exits."""
    _formal()
    intent=load(q.S/'paired-intent.json')
    need(intent['site']==SITE and digest(request)==intent['reviewed']==digest(intent['request'])
         and _binding()==request['binding'],'installed evidence changed')
    for sn in PAIR:
        h=read(q.S/'admit-history'/sn/'history.bin')
        need(len(h)==4 and sha(h)==request['binding'][sn]['history'],'changed history')
        need(load(q.S/'admit'/sn/'quiet.json')['sha256']==sha(read(q.S/'admit'/sn/'snapshot.json')),
             'missing admission')
    _inputs()
    m._drivers()
    argv=_argv()
    need(argv==request['plan']['command'],'campaign command changed')
    owner=state(T)
    _live(request['origin']+TTL,request['after'],owner['stamp'])
    save(q.S/'used',dict(plan=digest(request),owner=owner))
    with (q.S/'campaign.log').open('xb') as log:
        start=time.monotonic_ns()
        _live(request['origin']+TTL,owner['stamp'],start)
        prior=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGHUP,signal.SIGTERM,signal.SIGINT})
        try:
            env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),LC_ALL='C',PYTHONDONTWRITEBYTECODE='1',
                     PYTHONNOUSERSITE='1',GIT_OPTIONAL_LOCKS='0')
            proc=subprocess.Popen(argv,cwd=q.ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env=env)
            launched=dict(argv=argv,pid=proc.pid,start_ns=start)
            try:
                save(q.S/'campaign-pid.json',launched)
            finally:
                code=proc.wait()
                save(q.S/'campaign-process.json',dict(launched,exit=code,end_ns=time.monotonic_ns()))
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK,prior)
    need(code in (0,1),'abnormal campaign exit')
    state(T)
    return code


def _wall():
    return q.pinned(TOOLS/'host_wall.py','f9193c79d582d3a1fe5e35c7c047474245d6260a3ff24721edf10a701b0e3553')


def run(reviewed,site):
    """One explicit media approval, separate from all installation receipts."""
    _formal()
    with m._lock() as fd:
        request=preflight()
        need(reviewed==digest(request) and site==SITE,'independent paired approval required')
        m._drivers()
        state=m._state(fd)
        first=state(G)
        _live(request['origin']+TTL,request['after'],first['stamp'])
        save(q.S/'paired-intent.json',dict(reviewed=reviewed,request=request,site=site,owner=first))
        # From here even a failed preflight observation consumes this attempt.
        (q.S/'admit').mkdir(mode=0o700)
        (q.S/'admit-history').mkdir(mode=0o700)
        req=[dict(serial=sn,build=N[sn],flash_record=g._flash(sn)/'metadata.json') for sn in PAIR]
        for row in req:
            sn=row['serial']
            state(sn)
            q.snap.capture(**row,out=q.S/'admit'/sn,periodic=False,**r.FLAGS)
            state(sn)
            _snapshot(sn,'admit')
            before=_short(sn,'admit-history',state)
            need(sha(before['history'])==request['binding'][sn]['history'],'unexpected reset history')
        code=_window(request,state)
        # A normal raw terminal is independent of the legacy performance exit.
        # No further board access when missing, late, faulted or ambiguous.
        epochs=_terminal(q.TRIAL)
        save(q.S/'terminal.json',epochs)
        m._drivers()
        state(G)
        report=q.snap.capture_pair_resources(req,q.S/'exit',**r.FLAGS)
        state(T)
        need(report['completed'] and report['CPU_resumed'] and report['resources_quiet'],'unverified retirement')
        exits={sn:_snapshot(sn,'exit') for sn in PAIR}
        (q.S/'post').mkdir(mode=0o700)
        for sn in PAIR:
            data=_short(sn,'post',state)
            snap=load(q.S/'exit'/sn/'snapshot.json')
            v=snap['values']
            row=dict(uart_sha=epochs[sn]['uart_sha256'],snapshot=exits[sn],quiet=snap['quiet'],
                history=int.from_bytes(data['history'],'little'),range=list(WALL),elf=snap['ELF_sha256'],
                credits=v['frozen_credits'],retired_used=v['retired_used'],retired_dropped=v['retired_dropped'],
                workers_balanced=not v['worker_pending'] and not v['worker_faults'] and
                v['worker_allocated']==v['worker_freed']==v['worker_deleted']+v['worker_already_gone'],
                source_quiet=all(snap['source_'+k]['quiet'] for k in ('slot','account','relay','timer')))
            try:
                row['observation']=_wall().decode(data['first'],data['repeat'])
            except ValueError as error:
                row['read_issue']=str(error)
            save(q.S/'post'/sn/'result.json',row)
        result=q.TRIAL/'control-result.json'
        final=dict(reviewed=reviewed,exit=code,owners=state(T),complete=True,quiet=True,
                   result=sha(read(result)) if result.is_file() else None,
                   snapshots=exits,terminal=digest(epochs),full_acceptance=False)
        save(q.S/'final.json',final)
        return final


def review():
    """Return the unchanged PAIRS review in memory. Missing evidence is an error."""
    intent=load(q.S/'paired-intent.json')
    request=intent['request']
    final=load(q.S/'final.json')
    process=load(q.S/'campaign-process.json')
    _inventory(q.TRIAL,LIVE)
    need(load(q.S/'campaign-pid.json')=={k:process[k] for k in ('argv','start_ns','pid')} and
         intent['site']==SITE and digest(request)==intent['reviewed']==load(q.S/'used')['plan']==final['reviewed']
         and _binding()==request['binding'] and plan()==request['plan'] and process['argv']==_argv()
         and process['exit']==final['exit'] and final['complete'] and final['quiet'],'campaign identity')
    need(request['ready']['isolated_receipts']==digest(q.installed()['receipts']),'changed predecessor')
    need(final['result'] and final['result']==sha(read(q.TRIAL/'control-result.json')),'missing result')
    epochs=_terminal(q.TRIAL)
    need(epochs==load(q.S/'terminal.json') and digest(epochs)==final['terminal'],'changed terminal')
    for sn in PAIR:
        folder=q.S/'exit'/sn
        pin=request['plan']['boards'][sn]
        need(q._quiet(sn,pin,folder,g._flash(sn)/'metadata.json')==final['snapshots'][sn],'exit drift')
    return _projection()


def _projection():
    # No operator imports. Only the reviewed offline formatter reads the sealed results.
    from types import SimpleNamespace
    src=read(q.A/q.solo.OLD/'operator/review.py',q.solo.OLD_SCRIPTS['review.py'])
    need(src.count(b'from prepare import *')==1,'PAIRS review entry')
    result={}
    ns=dict(re=re,load=load,require=need,sha=lambda p:sha(read(p)),g=SimpleNamespace(digest=sha),
            trial=q.TRIAL,S=q.S,N=N,G=G,T=T,pair=PAIR,decode=_wall().decode,
            print=lambda *a:None,save=lambda path,row:result.update(row))
    exec(compile(src.replace(b'from prepare import *',b''),'pinned-pairs-review','exec'),ns)
    return result
