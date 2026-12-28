"""One TURN 309 post-fault public AP1 inspection, never a recovery, reset or acceptance.
plan and check are offline. capture is disabled outside the reviewed operator tree.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import time

SELF=Path(__file__).resolve()
PEER=Path.cwd()/'tools/ws63_audio/hi3372_peer'
TOOLS={
    SELF.with_name('turn_idle_fields.py'):'90efb8f422c9b6cbf10a80342f5d662393dd2211c3c493d167c1ca6ebe6ade76',
    PEER.parent/'watchdog_window/watch.py':'f8fa1a0e1c86988506e11a1a5d9a4b0e3ac90d1f4ddba33c77a82ba296766f5f',
    PEER/'boot_ab_roster.py':'746545faabbbdcd43513185d63310abeb3d2716c2e917fae4a5d18890433b5a1',
    PEER/'deploy_309.py':'895291af8591d495eec6a949b2894aa83ebdefd34b98565f8a4ce26a93b1bb6e',
    PEER.parent/'periodic_native_snapshot.py':'59e2a34e50995c8b8ce76862b1b4454c5b1f2f66d48ef61422fb997b0b467f76',
    PEER.parent/'runtime_image.py':'b02b55608c511870132230b87292304ef132693f0b40c0da5439aa2343447de3',
}
for path,h in TOOLS.items():
    if path.resolve()!=path or hashlib.sha256(path.read_bytes()).hexdigest()!=h:raise ValueError('observer inputs')
sys.path[:0]=[str(PEER),str(SELF.parent)]
import turn_idle_fields as f
import boot_ab_roster as r
import runtime_image as rt
from watchdog_window import watch
from boot_ab_roster import _need as need,_sha as sha,_json as js,_read as read,_put as put

PRIOR=r.ART/'hi3372-turn-idle-309-20261228'
OUT=r.ART/'hi3372-turn-init-309-20261228'
LAYOUT='96a178ff957c315cd1ea8e2cce7ac12a3c8f5aa6704968f5ad54b5dfde8066bb'
INITIAL='audio_pcm_endpoint.endpoint.session'
ORDER='3a579fac7636548aaa9b8363201482d1f699fc31b1cca4ffb74ebdd2025fd29e'
SETUP='e01f0b852fe7afb6d9e48ced1b2b40c98edd65c57a0826c1c7bbfd60fffd7caf'
OWN='55d92f5f6afa8eca74f643d21825f088a4f92b3fd150a5b50ee8b907be688bf8'
SERIAL='23121309'
FLAGS=dict(trial_failed=True,normal_release=False,same_boot_reuse=False,timeout_reason_recorded=False,
           coherent_sram=False,radio_quiet_proven=False,may_restart=False,may_flash=False)
WATCH=('audio_control.pcm_watch','audio_control.fault_control_retired','ws63_native_ssap.bindings[0].watching')
D='ws63_device_discovery.discovery.owner.'
W='ws63_native_work.work.'
DYNAMIC=(D+'last_us',W+'stats.posted',W+'stats.executed',W+'publication')


def inputs():
    need(Path(watch.__file__)==PEER.parent/'watchdog_window/watch.py' and Path.cwd()==r.ROOT==f.ROOT and r.SERIAL==SERIAL and f.art==r.ART and
         Path(f.__file__)==SELF.with_name('turn_idle_fields.py') and Path(r.__file__)==PEER/'boot_ab_roster.py'
         and Path(rt.__file__)==PEER.parent/'runtime_image.py','wrong root or helper')
    for path,h in {**TOOLS,**r.PINS}.items():read(path,h)
    setup=r.ART/'hi3372-turn-setup-20261228'
    for line in read(setup/'SHA256SUMS',SETUP).decode().splitlines():
        h,k=line.split('  ./')
        need(Path(k).name==k,'setup name')
        read(setup/k,h)
    failed=json.loads(read(f.run/'observe-attempt/failures.json','980172b8d8401d4089c2c5f10c6b4e172148c4b8d7984a8bbde9d4bfb725f43f'))
    g=json.loads(read(f.run/'observed-3372/result.json','bd65424bec8f68d5a6a1e3849f279228926415a467ad904a3f390747f3cfe1af'))
    need(len(failed)==1 and failed[0]['side']=='T' and g['snapshot_verified'] is True and g['snapshot_exit']==0 and
         g['g_parent_down'] is True and g['g_phase']=='disconnected' and g['plan_sha256']==sha(read(f.run/'plan.json')),'prior exit')
    for log in ('owners-before.log','owners-after.log'):r._owners_valid(read(f.run/log,OWN))
    facts,q=f.public()
    # The first projection was based on BSS. This firmware calls init_format
    # before advertising, even when it never accepts a parent. Preserve the
    # guard failure, and prove the new comparison from this exact binary.
    prior=json.loads(read(PRIOR/'result.json','eed90a706849140fa5940bcc4d500406cfc98d943eabced0d4f72b208bde37ae'))
    read(PRIOR/'openocd.log',prior['receipt']['log_sha256'])
    need(prior['observations']==1 and prior['points'][0][INITIAL] is False and
         prior['disposition']=='needs_review','unexpected first inspection')
    code=read(f.b/'linked.asm','12e3498ef2cee099f47ac46c1b15152ab07bcbadc22c2cca3f1c6a865bda44b1')
    need(all(re.search(pattern,code,re.M) for pattern in (
         rb'^002654dc <audio_pcm_endpoint_init_format>:$',
         rb'^ +26550e:.*l\.li\s+s1,0xa15ce0$',
         rb'^ +265544:.*li\s+a5,1$',
         rb'^ +265554:.*sw\s+a5,36\(s1\)$')) and
         q[INITIAL]['address']==0xa15ce0+36 and q[INITIAL]['condition']==0,'init session store')
    q[INITIAL]['condition']=1
    need(sha(js(q))==LAYOUT and sha(js(list(q)))==ORDER and len(q)==260,'changed field set')
    m=json.loads(read(f.run/'installed.json'))
    app=read(f.b/'ws63-audio-sign.bin',m['signed'])
    full=read(f.run/'readback309/application.bin',m['expected_readback'])
    need(len(full)==0x19b000 and full[:0x19a000]==app.ljust(0x19a000,b'\xff') and
         sha(full[-4096:])==m['guard_sha256'],'installed prefix and guard')
    spec=dict(**FLAGS,version=2,serial=SERIAL,root=str(OUT),original_plan=g['plan_sha256'],setup=SETUP,
              previous_guard=prior['plan_sha256'],init_session=1,
              uart_sha256=sha(read(f.run/'observe'/f'{SERIAL}.uart.bin')),signed=m['signed'],elf=m['elf'],
              whole=m['expected_readback'],static=facts,points=2,interval_ms=1000,commands=1,retries=0,
              observer=sha(read(SELF)),field_source=TOOLS[SELF.with_name('turn_idle_fields.py')],
              fields=LAYOUT,order=ORDER,pre_template=sha(js(program(q,app,'0'*64))))
    return spec,q,app


def emit(q):
    """Literal addresses only. List heads, owner pointers and array contents never leave Tcl."""
    need(sha(js(q))==LAYOUT and sha(js(list(q)))==ORDER,'projection')
    lines=['set line ""','set ok 1']
    # Earlier posted/executed/publication were three separate AP requests.
    # Read only the four adjacent public counters in one request. Keep exact
    # equality checks; even this short transfer is not an atomic snapshot.
    progress={W+k:i for i,k in enumerate(('publication','stats.posted','stats.executed','stats.cancelled'))}
    for index,(name,v) in enumerate(q.items()):
        a,n,w,c=v['address'],v['size'],v['width_bits'],v['condition']
        count=8*n//w
        need(w in (8,16,32) and 0<count<=32 and n==w*count//8 and 0xa00000<=a<a+n<=0xa60000,'bounded')
        if n==8:lines.append(f'set high [lindex [ti_read {a+4:#x} 32 1] 0]')
        if name in progress:
            need(w==32 and n==4 and a==0xa33c24+4*progress[name],'counter layout')
            if name==W+'stats.posted':
                lines.append('set counters [ti_read 0xa33c24 32 4]')
            lines.append(f'set v [lindex $counters {progress[name]}]')
        else:
            lines.append(f'set v [ti_read {a:#x} {w} {count}]')
        if n==8:lines.append('if {$high != [lindex $v 1]} {error "TI_TORN"}')
        if c in ('ordered','progress','watch_class'):
            if c=='watch_class':lines.append('if {[lindex $v 0] > 1} {error "TI_NONBIT"}')
            lines.append('append line "|[expr {[lindex $v 0]+0}]"')
            if n==8:lines.append('append line ",[expr {$high+0}]"')
            continue
        if type(c) is int:
            expr=f'[lindex $v 0] == {c & 0xffffffff}'
            if n==8:expr+=f' && $high == {c>>32}'
            lines.append('set good [expr {'+expr+'}]')
        else:
            expr={'all_zero8':'$x != 0','all_zero32':'$x != 0','no_exhaustion32':'$x == 4294967295',
                  'worker_or_zero':'$x != 0 && $x != 15'}[c]
            lines+=['set good 1','foreach x $v {if {'+expr+'} {set good 0}}']
        lines+=['append line "|$good"','if {!$good} {set ok 0}']
        if v['group']=='boot':
            lines.append('if {!$good} {error "TI_BOOT"}')
    lines+=['echo "TURN_POINT $i$line"','if {!$ok} {echo "TURN_GUARD $i"; break}']
    return lines


def program(q,app,mark):
    need(re.fullmatch('[0-9a-f]{64}',mark),'mark')
    witness=r.native.image_witnesses(app)
    need(list(witness)==[0x230128,0x230280] and all(len(v)==32 for v in witness.values()),'XIP bounds')
    checks=[]
    for addr,v in witness.items():
        checks += [f'set v [ti_read {addr:#x} 8 32]','foreach x $v expected {'+' '.join(map(str,v))+
                   '} {if {$x != $expected} {error "TI_IMAGE"}}']
    return [
        'if {[WS63.cpu curstate] ne "running"} {error "TI_CPU"}',
        'targets WS63.ap1','proc ti_read {a w n} {',
        'set v [read_memory $a $w $n]',
        'if {[llength $v] != $n} {error "TI_WIDTH"}',
        'foreach x $v {if {$x < 0 || $x > (0xffffffff >> (32-$w))} {error "TI_RANGE"}}',
        'return $v','}',*checks,'echo TURN_BEGIN='+mark,'sleep 500',
        'foreach i {0 1} {','if {$i == 1} {sleep 1000}',*emit(q),'}',
        *checks,'echo TURN_END='+mark,
    ]


def batch(q,app,mark):
    lines=['source [find jlink.cfg]','adapter serial 23121309','adapter speed 2000',
           'gdb_port disabled','tcl_port disabled','telnet_port disabled','set WS63_FLASH 0',
           'source [find ws63.cfg]','init','poll','poll off','echo CODE_BEGIN=[WS63.cpu curstate]',
           'if {[catch {',*program(q,app,mark),'} dump_error]} {','echo READBACK_FAILED=1','echo $dump_error','}',
           'targets WS63.cpu','poll','echo CODE_END=[WS63.cpu curstate]','shutdown']
    body=('\n'.join(lines)+'\n').encode()
    need(not re.search(rb'(?i)\b(?:reset|halt|resume|mww|mwb|mwh|dump_image|write_memory|program|load_image|exec|ws63_ap1_sync_dcache)\b',body)
         and body.count(b'read_memory ')==1 and body.count(b'targets WS63.ap1')==1,'forbidden operation')
    return body


def point(q,line,i):
    prefix,*raw=line.split('|')
    need(prefix=='TURN_POINT '+str(i) and len(raw)==len(q),'point index/width')
    vals={}
    for (name,rule),val in zip(q.items(),raw):
        if rule['condition'] in ('ordered','progress','watch_class'):
            words=val.split(',')
            need(len(words)==max(1,rule['size']//4) and all(re.fullmatch('0|[1-9][0-9]{0,9}',x) and
                 int(x)<2**32 for x in words),'bad public word')
            v=sum(int(x)<<(32*j) for j,x in enumerate(words))
            need(name not in WATCH or v in (0,1),'watch bit')
            vals[name]=v
        else:
            need(val in ('0','1') and (rule['group']!='boot' or val=='1'),'bad equality or boot')
            vals[name]=val=='1'
    return vals


def assess(q,points):
    issues=[]
    shapes=[]
    for i,p in enumerate(points):
        eq=[k for k,v in p.items() if v is False]
        issues.extend(f'point {i}: {k}' for k in eq)
        shape=tuple(p[k] for k in WATCH)
        shapes.append(list(shape))
        if shape!=(1,0,1):issues.append('unexpected watch tuple for this build')
        if p['audio_service_properties.properties.generation'] is False:
            issues.append('initial properties generation unconfirmed')
        began,active,stop,stopped,removed,done,last=(p[D+k+'_us'] for k in 'began active stop stopped removed done last'.split())
        deadline=1000*p['audio_control.deadline']
        if not (1199316<=began<=active and active+15000000<=stop<=stopped<=removed==done<deadline<last and
                began//1000+18000<=deadline//1000<=active//1000+18000 and active-began<2000000 and
                stopped-stop<2000000 and removed-stopped<2000000):
            issues.append('discovery/deadline chronology')
        if not (0<p[W+'stats.executed']==p[W+'stats.posted']==p[W+'publication']<0xffffffff and
                p[W+'stats.cancelled']==0):issues.append('Host publication/retirement')
    if len(points)==2:
        a,b=points
        if any(v!=b[k] for k,v in a.items() if k not in DYNAMIC):issues.append('changed history')
        if any(b[k]<=a[k] for k in DYNAMIC):issues.append('missing Host progress')
    else:issues.append('incomplete interval')
    retained=all(x==[1,0,1] for x in shapes)
    groups={group:all(p[k] is not False for p in points for k,v in q.items() if v['group']==group)
            for group in sorted({v['group'] for v in q.values()})}
    return dict(**FLAGS,groups_equality_only=groups,watch_held_observed=retained,watch_bits=shapes,
                watch_retired=False,controller_tables_empty=all(p[k] for p in points for k in
                ('sdk.g_evt_task_env_null','sdk.g_lm_gle_adv_desc_null','sdk.adv_count','sdk.adv_head_null','sdk.adv_tail_null')),
                observations=len(points),points=points,unresolved=issues,
                disposition='retained_prebind_fault' if not issues and retained else 'needs_review',
                scope='Two scheduled non-coherent AP1 observations at most. The timeout reason was not retained. '
                      'No pointer traversal or indirect FSM ring observation. A prebind can admit later ingress.')


def decode(q,mark,raw):
    need(re.fullmatch('[a-f0-9]{64}',mark) and sha(js(q))==LAYOUT and sha(js(list(q)))==ORDER,'plan')
    lines=raw.decode('ascii').splitlines()
    need(not re.search(rb'(?i)Error\s*:|READBACK_FAILED|TI_|timeout|halted|resetting|invalid command|unknown command',raw)
         and lines.count('Info : SWD DPIDR 0x5ba02477')==1 and lines.count('Info : clock speed 2000 kHz')==1 and
         lines.count('Info : Examined RISC-V core; found 1 harts')==1 and lines.count('shutdown command invoked')==1 and
         lines[-1]=='shutdown command invoked','probe failure')
    trace=[v for v in lines if v.startswith(('TURN_','CODE_','shutdown command'))]
    need(trace[:2]==['CODE_BEGIN=running','TURN_BEGIN='+mark] and
         trace[-3:]==['TURN_END='+mark,'CODE_END=running','shutdown command invoked'],'wrong running/XIP bracket')
    body=trace[2:-3]
    need(len(body)>=2,'missing samples')
    points=[]
    for i in range(2):
        p=point(q,body.pop(0),i)
        points.append(p)
        if any(x is False for x in p.values()):
            need(body==['TURN_GUARD '+str(i)],'guard was not respected')
            body.clear()
            break
    need(not body,'extra sample or guard')
    return assess(q,points)


def operation(spec,q,image,nonce):
    need(type(nonce) is str and re.fullmatch('[a-f0-9]{32}',nonce),'nonce')
    bound=sha(js(spec))
    mark=sha(js(dict(bound=bound,nonce=nonce)))
    body=batch(q,image,mark)
    argv=[str(r.HS/'openocd'),'-s',str(r.HS),'-f',str(OUT/'readback.cfg')]
    return dict(plan_sha256=bound,nonce=nonce,mark=mark,config=sha(body),argv=argv),body


def _verify(record=False):
    spec,q,app=inputs()
    need(OUT.resolve()==OUT and OUT.is_dir(),'output identity')
    names={'plan.json','layout.json','operation.json','readback.cfg','owners-before.log',
           'owners-after.log','during.json','exit.json','openocd.log'}
    if not record:names.add('result.json')
    need({x.name for x in OUT.iterdir()}==names,'incomplete or extra evidence')
    raw=read(OUT/'operation.json')
    op,cfg=operation(spec,q,app,json.loads(raw)['nonce'])
    need(read(OUT/'plan.json')==js(spec) and read(OUT/'layout.json')==js(q) and
         raw==js(op) and read(OUT/'readback.cfg')==cfg,'changed operation')
    owner=read(OUT/'owners-before.log',OWN)
    r._owners_valid(owner)
    need(read(OUT/'owners-after.log')==owner,'owner change')
    log=read(OUT/'openocd.log')
    live=read(OUT/'during.json')
    pid=json.loads(live)['pid']
    need(type(pid) is int and pid>1 and live==owner_receipt(owner,pid,json.loads(live)['fuser'].encode('ascii')),
         'missing live observer')
    receipt=dict(exit=0,pid=pid,operation_sha256=sha(raw),during_sha256=sha(live),owners_sha256=OWN,log_sha256=sha(log))
    need(read(OUT/'exit.json')==js(receipt),'outcome')
    result=dict(**decode(q,op['mark'],log),serial=SERIAL,receipt=receipt,plan_sha256=op['plan_sha256'])
    if record:put(OUT/'result.json',js(result))
    need(read(OUT/'result.json')==js(result),'altered review')
    return result


def check():
    return _verify()


def _owners():
    data=subprocess.check_output(['/usr/bin/bash',str(r.OWNERS)],cwd=r.ROOT,stdin=subprocess.DEVNULL,
                                 env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    r._owners_valid(data)
    need(sha(data)==OWN,'identity or mapping changed')
    return data


def nodes(owner):
    r._owners_valid(owner)
    paths=re.findall(r'/dev/[a-zA-Z0-9/]+',owner.decode('ascii'))
    need(len(paths)==len(set(paths))==4 and sha(owner)==OWN,'ownership scope')
    return paths


def owner_receipt(owner,pid,combined):
    paths=nodes(owner)
    seen=watch.device_owners(paths,0,combined)
    need(seen=={path:([pid] if i==1 else []) for i,path in enumerate(paths)},'unverified observer')
    return js(dict(pid=pid,serial=SERIAL,sole=True,owner_sha256=sha(owner),fuser=combined.decode('ascii')))


def _during(owner,pid):
    paths=nodes(owner)
    need(all(stat.S_ISCHR(os.stat(path).st_mode) for path in paths),'missing device')
    x=subprocess.run(['/usr/bin/fuser',*paths],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                     stdin=subprocess.DEVNULL,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(x.returncode==0,'missing live observer')
    return owner_receipt(owner,pid,x.stdout)


def capture(bound):
    need(SELF==PEER/'turn_idle.py' and SELF==Path(__file__).absolute() and Path.cwd()==r.ROOT and
         sys.flags.isolated and sys.dont_write_bytecode and __debug__ and
         not any(k in os.environ for k in ('WS63_DEVICES','OPENOCD_SCRIPTS','LD_PRELOAD','LD_LIBRARY_PATH','BASH_ENV','ENV')),
         'reviewed installation and environment required')
    with (PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spec,q,app=inputs()
        need(bound==sha(js(spec)) and OUT.resolve()==OUT and not OUT.exists() and not OUT.is_symlink(),
             'changed plan or prior attempt')
        op,cfg=operation(spec,q,app,secrets.token_hex(16))
        _owners()
        OUT.mkdir(mode=0o700)
        put(OUT/'plan.json',js(spec))
        put(OUT/'operation.json',js(op))
        put(OUT/'layout.json',js(q))
        cmd=rt.ap1_read_command(SERIAL,{},OUT,read_commands=program(q,app,op['mark']))
        need(cmd==op['argv'] and read(OUT/'readback.cfg')==cfg and sha(js(inputs()[0]))==bound,'changed AP1 template')
        owner=_owners()
        put(OUT/'owners-before.log',owner)
        log=OUT/'openocd.log'
        need(read(OUT/'readback.cfg')==cfg,'different AP1 script')
        with log.open('xb') as sink:
            proc=subprocess.Popen(cmd,cwd=r.HS,stdin=subprocess.DEVNULL,stdout=sink,stderr=subprocess.STDOUT,
                                  start_new_session=True,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':'/nonexistent'})
            try:
                for _ in range(800):
                    if proc.poll() is not None:break
                    if ('TURN_BEGIN='+op['mark']).encode() in read(log):
                        snap=_during(owner,proc.pid)
                        need(proc.poll() is None,'lost observer')
                        put(OUT/'during.json',snap)
                        break
                    time.sleep(.01)
            finally:
                rc=proc.wait()
                put(OUT/'owners-after.log',_owners())
                put(OUT/'exit.json',js(dict(exit=rc,pid=proc.pid,operation_sha256=sha(js(op)),
                    during_sha256=sha(read(OUT/'during.json')) if (OUT/'during.json').is_file() else None,
                    owners_sha256=OWN,log_sha256=sha(read(log)))))
        return _verify(record=True)


if __name__=='__main__':
    if sys.argv[1:]==['plan']:
        info,_,_=inputs()
        print(js(dict(plan=info,sha256=sha(js(info)))).decode(),end='')
    elif sys.argv[1:]==['check']:
        print(js(check()).decode(),end='')
    elif len(sys.argv)==3 and sys.argv[1]=='capture':
        print(js(capture(sys.argv[2])).decode(),end='')
    else:raise SystemExit('plan | check | capture <approved plan SHA256>')
