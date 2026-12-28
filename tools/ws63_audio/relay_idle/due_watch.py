"""DUE worker diagnostic. Import only. plan and check replay files, capture is operator-only.

No nRESET, UART, writes to target, halt, pointer walks, permission to reuse,
or second attempt. Run from the repository root with python3 -I -B.
"""
import ast
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from types import SimpleNamespace

SELF = Path(__file__).resolve()
HERE = Path.cwd()/'tools/ws63_audio/relay_idle'
ORIGINAL = '838df460d66a934d5740c45af9eaff1124ec4a65bcedac6ebca07710f3bd288f'
RUNTIME = 'b02b55608c511870132230b87292304ef132693f0b40c0da5439aa2343447de3'
OLD_REVIEW = 'e17ca7e9979d0ea5deb908a1137d9ea4a70f62ed591520b304de8e40a8478207'
G,T = '23121305','23121301'
SEALS = {G:'43935dba5f388cc657b1268be7efd71e74a4d7c46048e667e8f97d4a6bff5a38',
         T:'c2b557dcb2d5cdccee5ed04d8fee35bbdef61c0b3fddc7f3ea48916d48519e86'}
HZ = {G:32100,T:31749}
HISTORY = {G:26,T:24}
UART = {G:'ad7bcf6983a534d8292142c3058a3d82d7f8d0a4f9de6eef8dafacc027d5b20e',
        T:'328562c5374d2db4253891bde8a9dfb9bc7e499e44c4d1ffa1bd8d9a265165f6'}
U32 = 2**32-1


def need(ok,why):
    if not ok:
        raise ValueError(why)


def pinned():
    p = HERE/'isolation.py'
    raw = p.read_bytes()
    need(p == p.resolve() and hashlib.sha256(raw).hexdigest() == ORIGINAL, 'isolation.py')
    ns = dict(__file__=str(p),__name__='pinned_isolation')
    exec(compile(raw,str(p),'exec'),ns)
    return SimpleNamespace(**ns)


z = pinned()
d = z.d
sha,js,read = d.sha,d.json_bytes,d.read
FLAGS = dict(z.NO,strict_observation_only=True,normal_release=False,boot_continuity_proven=False,
             no_traffic_proven=False,coherent_cache=False,approved=False,
             media_credit_proven=False,all_resources_retired=False)
# Only public 32-bit scalars, in declared order. No padding or indirect reads.
# The four adjacent counters are deliberately ONE AP1 request per edge.
GROUPS = (
    (0xa3bc9c,('host','producer','enabled','pending','have_tid')),
    (0xa3bd4c,('preparing',)), (0xa3bd30,('producing',)),
    (0xa3bcd8,('context_errors',)), (0xa3bcec,('signal_errors',)),
    (0xa2b124,('nmi_entry',)), (0xa2b13c,('idle_feed',)),
    (0xa2b12c,('host_enter',)), (0xa2b134,('host_exit',)),
    (0xa3bcc0,('callback_active',)),
    (0xa3bcc4,('publication','posted','executed','cancelled')))
WORK = tuple(k for _,ks in GROUPS for k in ks)
COUNTERS = ('publication','posted','executed','cancelled','host_enter','host_exit','idle_feed')
HEADS = ((0xa58264,2,'cmd_mask'),(0xa5826c,1,'pend_cmd_nonzero'),
         (0xa582f0,2,'ssap_response_mask'),(0xa58258,1,'gle_link_tail_nonzero'))
CACHE = ('cached_event_scan','cached_lm_scan')
BOOT = ('armed_us','power_us','clock_us','ready_us')
SEEN = ('task_work_pending','task_work_callback_active')
OBJECTS = dict(work=(0xa3bc90,216),gate=(0xa2b140,64),host_enter=(0xa2b128,8),
               host_exit=(0xa2b130,8),idle_feed=(0xa2b138,8),evidence=(0xa2b100,40),
               g_gle_cmd_list=(0xa58264,8),g_gle_hci_pend_cmd=(0xa5826c,4),
               g_ssap_pending_list=(0xa582f0,8),gle_link_managet_list=(0xa58254,8))


def outdir(sn):
    need(sn in SEALS,'DUE serial')
    return d.A/('relay-due-worker-'+sn+'-20261228')


def ap1():
    # Only compile the pinned renderer. No unrelated operator/decode imports.
    p = HERE.parent/'runtime_image.py'
    program = ast.parse(read(p,RUNTIME),str(p))
    fn, = [x for x in program.body if isinstance(x,ast.FunctionDef) and x.name=='ap1_read_command']
    ns = dict(HS=d.HS)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(p),'exec'),ns)
    return ns[fn.name]


def transport(lines):
    # Verify the successful DUE transport fingerprint. The USB VID:PID inventory
    # in the startup log is not evidence of which probe acquired the session.
    expected=['J-Link OB-RA4M2-Full compiled Dec 10 2025 15:52:42','Hardware version: 1.00',
              'clock speed 2000 kHz','SWD DPIDR 0x5ba02477','Examined RISC-V core; found 1 harts',
              ' hart 0: XLEN=32, misa=0x40901124','gdb port disabled','gdb port disabled']
    keys=('J-Link ','Hardware version: ','clock speed ','SWD DPIDR ','Examined RISC-V ',
          ' hart ','gdb port ')
    need([x[7:] for x in lines if x.startswith('Info : ') and x[7:].startswith(keys)]==expected,
         'changed or incomplete probe/target record')


def history(sn):
    need(sn in SEALS,'DUE serial')
    archived = z.destination(sn)
    def old(name):
        return z.a.sealed(archived,SEALS[sn],name)
    ref = json.loads(read(d.A/'relay-due-watch-routing-20261228/review.json',OLD_REVIEW))[
        'G305' if sn==G else 'T301']
    original,cfg = z.plan(sn)  # includes calibrated stop history and preceding raw files
    need(cfg==old('readback.cfg') and js(original)==old('plan.json'),'DUE predecessor')
    for name,h in ref['files'].items():
        need(sha(old(name))==h,name)
    owner,_,_ = d.helpers()
    start,during,end = [json.loads(old(k+'.json')) for k in ('before','during','after')]
    stamps = z.ownership(sn,owner,start,during,end)
    source,_,get,_,_ = z.a.signature(sn)
    symbols = get('symbols.txt').decode()
    objects = dict(OBJECTS)
    if sn==G:
        objects.update(g_at_control_block=(0xa14434,16),g_at_uart_recv_cnt=(0xa428b0,4))
    for name,(addr,size) in objects.items():
        need(re.search(rf'^{addr:08x} {size:08x} [BbDd] {name}$',symbols,re.M),name)
    for name,digest in {
        'ws63_boot_gate.h':'c8034bae1fadb859a14ceda8b4f7caa0a5a30baa6b4c98cc1a2043e1d0bfa219',
        'ws63_native_work.c':'875fa9f7f6eb339237cc615acb31ed5af4045d832da56416237480130439bd2c',
        'ws63_native_work.h':'2c3ea7c9472ceb1f1d52ca0baac12a60bfd1c3fad94fdc6571cf07f38d92bc69',
        'ws63_audio_nmi.c':'e43b3d05c49be274c897bb5555e174a669c0580ba91d5678f937dcb539eb9816',
    }.items():
        read(source/'source/platform'/name,digest)
    uart = read(d.A/'control-relay-due-g305-20261217-r1'/(sn+'.uart.bin'),UART[sn])
    start_line, = [s for s in uart.splitlines() if s.startswith(b'[AUDIO] STARTUP ')]
    times = [int(re.search(rb'\b'+k.encode()+rb'=(\d+)\b',start_line)[1]) for k in BOOT]
    rate = int(re.search(rb'\bclock_hz=(\d+)\b',start_line)[1])
    need((rate==HZ[sn])==(sn==T) and b'result=0 ' in start_line,'original startup')
    raw = old('probe.log').decode('ascii').splitlines()
    transport(raw)
    own, = [s for s in raw if s.startswith('OWNER_POINT ')]
    iso, = [s for s in raw if s.startswith('ISO_POINT ')]
    label,b,e,*pairs = own.split('|')
    anchor = {k:int(v) for k,v in (s.split('=') for s in pairs)}
    numbers = dict(zip(z.ORDER,map(int,iso.split('|')[1:]),strict=True))
    need(len(anchor)==len(pairs)==45 and anchor==ref['owner']==original['required_prior'] and
         label==f'OWNER_POINT {sn} 0' and numbers['boot_hz']==HZ[sn] and int(e)==ref['clock']['end'] and
         raw.index(own)==raw.index(iso)+1 and all(numbers[k]==v for k,v in ref['projected'].items()),
         'old owner')
    need((sn==G and raw[raw.index(own)+1]=='OWNER_STOP '+sn+' 0') or
         (sn==T and raw[raw.index(own)+1:raw.index(own)+3]==['READBACK_FAILED=1','ISO_PUBLIC_MISMATCH']),
         'original refusal')
    return dict(anchor=anchor,iso=numbers,prior_end=int(e),prior_ns=stamps,
                history=HISTORY[sn],hz=HZ[sn],prior_faults=ref['violations'],
                paired_startup_us=times,paired_hz=rate,paired_uart=UART[sn],
                prior_seal=SEALS[sn],prior_watch_review=OLD_REVIEW,
                images=original['observations'],old_discovery=original['discovery_after'],
                old_command=original['stop_command'],old_clock_refusal=original['nominal_failure']),cfg


def rd(addr,n):
    return [f'set xw [read_memory {addr:#x} 32 {n}]',
            f'if {{[llength $xw] != {n}}} {{error "WK_SIZE"}}',
            'foreach wx $xw {if {$wx < 0 || $wx > 4294967295} {error "WK_RANGE"}}']


def boot(sn,edge,spec):
    # Every gate word through ready, excluding the 4-byte struct tail.
    code = rd(0xa2b140,15)
    code += ['set wb ""','foreach wx $xw {append wb "|[expr {$wx + 0}]"}']
    if sn==G:
        code += rd(0xa428b0,1)+['append wb "|[expr {[lindex $xw 0] + 0}]"']
        code += rd(0xa14438,1)+['append wb "|[expr {[lindex $xw 0] == 0xa12cfc}]"']
    code += [f'echo "WK_BOOT {sn} $i {edge}$wb"',
             'if {$i == 0 && '+str(edge)+' == 0} {set firstboot $wb}',
             'if {$firstboot ne $wb} {error "WK_BOOT_CHANGED"}']
    suffix = [0,HZ[sn],1,1,0,1,1] + ([15,1] if sn==G else [])
    if sn==T:
        suffix = [word for x in spec['paired_startup_us'] for word in (x&U32,x>>32)] + suffix
    pattern = '|'.join(map(str,suffix))
    code += ['if {![string match "*|'+pattern+'" $wb]} {error "WK_BOOT_ID"}']
    return code


def worker(sn,edge):
    code = []
    for addr,names in (GROUPS if edge==0 else reversed(GROUPS)):
        code += rd(addr,len(names))
        for i,k in enumerate(names):
            code += ['set w'+k+' [expr {[lindex $xw '+str(i)+'] + 0}]']
    # Save identity comparisons only, never output IDs. The old ISO task is also checked.
    code += ['if {$i == 0 && '+str(edge)+' == 0} {set firsthost $whost; set firstprod $wproducer}',
             'set whost [expr {$whost > 0 && $whost <= 2147483647 && $whost == $firsthost && $whost == $task}]',
             'set wproducer [expr {$wproducer > 0 && $wproducer <= 2147483647 && $wproducer == $firstprod && $wproducer != $task}]',
             'echo "WK_WORK '+sn+' $i '+str(edge)+''.join('|$w'+k for k in WORK)+'"',
             'if {!$whost || !$wproducer || $wnmi_entry || $wcontext_errors || $wsignal_errors} {set extra 1}']
    return code


def heads(sn,edge):
    code = ['set wh ""']
    for a,n,_ in HEADS:
        code += rd(a,n)+['set wm 0','set bit 0',
                         'foreach wx $xw {if {$wx != 0} {set wm [expr {$wm | (1 << $bit)}]}; incr bit}',
                         'append wh "|$wm"','if {$wm != 0} {set extra 1}']
    return code+[f'echo "WK_HEAD {sn} $i {edge}$wh"']


def unique(lines,token,new):
    need(lines.count(token)==1,'template '+token[:45])
    j = lines.index(token)
    lines[j:j+1] = new


def permitted_projection(sn,k):
    return k in SEEN or (sn==T and k=='iob_slots_0_installed')


def program(sn,spec,cfg,tag):
    need(sn in SEALS and re.fullmatch('[0-9a-f]{64}',tag),'operation')
    c = cfg.decode('ascii').splitlines()
    need(c[1]=='adapter serial '+sn and c[12]=='if {[catch {' and c[-8]=='} dump_error]} {','runtime shell')
    unique(c,'for {set i 0} {$i < 3} {incr i} {',
           [f'echo WK_BEGIN={tag}','sleep 400','for {set i 0} {$i < 2} {incr i} {','set extra 0'])
    # Preserve the original 45-field reference. G's two unresolved cache bits may
    # clear independently. Record any difference, never count it as clearance.
    scope, = [x for x in c if 'error "ISO_SCOPE"' in x]
    ref = spec['anchor']
    options = []
    for mask in range(4 if sn==G else 1):
        row = dict(ref)
        if sn==G:
            row.update({k:(mask>>j)&1 for j,k in enumerate(CACHE)})
        options.append('$line ne "'+''.join('|'+k+'='+str(v) for k,v in row.items())+'"')
    need(options[-1] in scope,'pinned owner order')
    unique(c,scope,['if {'+' && '.join(options)+'} {echo "ISO_CHANGED '+sn+' $i$line"; error "ISO_SCOPE"}'])
    def insert(addr,lines):
        marker, = [s for s in c if s.startswith(f'set v [read_memory {addr:#x} ')]
        unique(c,marker,lines+[marker])
    insert(0xa3bca8,worker(sn,0))
    insert(0xa3cbb4,worker(sn,1))
    insert(0xa58154,heads(sn,0))
    insert(0xa583b1,heads(sn,1))
    marker = 'set v [read_memory 0x4000501c 32 1]'
    pos = c.index(marker)
    c[pos:pos] = boot(sn,0,spec)
    # Preserve the old stop bits verbatim while observing both points of THIS
    # separately scoped diagnostic. No new owner, path, queue or generation may appear.
    bad = [f'$f{i} != {spec["iso"][k]}' for i,k in enumerate(z.ORDER) if not permitted_projection(sn,k)]
    stop = 'if {$busy != 0} {echo "OWNER_STOP '+sn+' $i"; break}'
    unique(c,stop,boot(sn,1,spec)+[
        'if {'+' || '.join(bad)+'} {set extra 1}',
        'if {$elapsed < 1 || $elapsed >= 8192} {set extra 1}',
        'if {$i > 0 && ($gap < 8192 || $gap > 32768)} {set extra 1}',
        'echo "WK_FLAGS '+sn+' $i|$busy|$problem|$extra"',
        'if {$extra} {echo "WK_LIMIT '+sn+' $i"; break}'])
    unique(c,'if {$problem} {error "ISO_PUBLIC_MISMATCH"}',[])
    unique(c,'if {$i == 1} {sleep 419}',[])
    unique(c,'sleep 1200',[f'echo WK_END={tag}','sleep 1200'])
    raw = ('\n'.join(c)+'\n').encode('ascii')
    need(not re.search(rb'(?i)\b(?:halt|resume|reset|program|load_image|write_memory|mww|mwh|mwb|exec|ws63_ap1_sync_dcache|ws63_ap1_dump|dump_image)\b',raw)
         and raw.count(b'targets WS63.ap1')==1,'read only')
    return raw


def read_list(raw):
    reads = [(int(a,16),int(w),int(n)) for a,w,n in re.findall(
        rb'\[read_memory (0x[0-9a-f]+) (8|16|32) ([0-9]+)\]',raw)]
    need(len(reads)==raw.count(b'read_memory'),'dynamic read')
    return reads


def check_reads(sn,old,body):
    allowed = read_list(old)
    need(len(allowed)==179,'old read plan')
    work = [(a,32,len(ks)) for a,ks in GROUPS]
    heads0 = [(a,32,n) for a,n,_ in HEADS]
    identity = [(0xa2b140,32,15)] + ([(0xa428b0,32,1),(0xa14438,32,1)] if sn==G else [])
    order = []
    for i,op in enumerate(allowed):
        if i==6:
            need(op==(0x4000501c,32,1),'clock bracket')
            order.extend(identity)
        if op[0]==0xa3bca8:order.extend(work)
        if op[0]==0xa3cbb4:order.extend(reversed(work))
        if op[0] in (0xa58154,0xa583b1):order.extend(heads0)
        order.append(op)
    order.extend(identity)
    need(order==read_list(body) and order.count((0xa3bcc4,32,4))==2 and
         len(order)==(215 if sn==G else 211),'whitelist')
    return dict(count=len(order),bytes=sum(w*n//8 for _,w,n in order),ordered_sha=sha(js(order)))


def plan(sn):
    """No live inventory, no files created. Freeze sha(js(plan(sn)[0]))."""
    spec,old = history(sn)
    body = program(sn,spec,old,'0'*64)
    api = ap1()
    need(api.__name__=='ap1_read_command','renderer')
    spec.update(serial=sn,script=sha(read(SELF)),isolation=ORIGINAL,runtime=RUNTIME,drivers=d.DRIVERS,
                template=sha(body),reads_per_point=check_reads(sn,old,body),points=2,
                delay_ms=317,observers=1,retries=0,output=str(outdir(sn)),**FLAGS)
    return spec,old


def operation(sn,spec,old,nonce):
    need(spec['serial']==sn and re.fullmatch('[0-9a-f]{32}',nonce),'serial/nonce')
    bound = sha(js(spec))
    mark = sha((sn+' '+bound+' '+nonce).encode('ascii'))
    raw = program(sn,spec,old,mark)
    need(sha(raw.replace(mark.encode(),b'0'*64))==spec['template'] and
         check_reads(sn,old,raw)==spec['reads_per_point'],'unexpected command template')
    argv = [str(d.HS/'openocd'),'-s',str(d.HS),'-f',str(outdir(sn)/'readback.cfg')]
    return dict(serial=sn,nonce=nonce,plan_sha256=bound,tag=mark,config=sha(raw),argv=argv),raw


def vector(items,widths):
    need(len(items)==len(widths),'field count')
    for item,hi in zip(items,widths):
        need(re.fullmatch('0|[1-9][0-9]{0,9}',item) and int(item)<=hi,'unsigned field')
    return list(map(int,items))


def mask_width(k):
    f = z.F[k]
    if f['check']=='worker_or_zero':return 2
    if f['check'] in (*z.EXACT,*z.MASKS,'host'):return 1
    return (1 << (8*min(f['size'],4)))-1


def startup(sn,b,spec):
    times = [b[j]+(b[j+1]<<32) for j in range(0,8,2)]
    need(b[8:]==[0,HZ[sn],1,1,0,1,1]+([15,1] if sn==G else []),'boot, AT count or stop entry')
    a,p,c,r = times
    need(0<a<=min(p,c)<=max(p,c)<=r and r-a<5000000,'boot chronology')
    if sn==T:need(times==spec['paired_startup_us'],'T startup mismatch')
    return dict(zip(BOOT,times),hz=b[9],paired_startup_matches=(times==spec['paired_startup_us']
                and b[9]==spec['paired_hz']),history=HISTORY[sn],
                received=15 if sn==G else None,stop_entry_matches=True if sn==G else None)


def comparisons(w):
    """Local arithmetic. The equality within one block does not imply global retirement."""
    return dict(posted_equals_executed=w['posted']==w['executed'],
                strict_group=0<w['publication']==w['posted']==w['executed']<U32 and w['cancelled']==0,
                settled_equation=0<w['posted']==w['executed']+w['cancelled']<U32,
                host_aligned=0<w['executed']==w['host_enter']==w['host_exit']<U32)


def stable_work(edges,iso):
    a,b = edges
    causes = []
    if any(a[k]!=b[k] for k in WORK if k!='idle_feed'):
        causes.append('work_edges_changed')
    if any(not all(w[k]==1 for k in ('host','producer','enabled','have_tid')) for w in edges):
        causes.append('work_identity')
    if any(w[k] for w in edges for k in ('nmi_entry','context_errors','signal_errors')):
        causes.append('work_error')
    if a['idle_feed']>b['idle_feed'] or any(w[k]==U32 for w in edges for k in COUNTERS):
        causes.append('counter_wrap_or_limit')
    if any(w[k] for w in edges for k in ('pending','producing','preparing','callback_active')):
        causes.append('work_held')
    if any(iso['task_work_'+k]!=w[k] for k in ('pending','producing','callback_active') for w in edges):
        causes.append('iso_work_conflict')
    checks=[comparisons(w) for w in edges]
    if any(not q['settled_equation'] for q in checks):
        causes.append('work_ledger')
    # Preserve the stricter equality separately. A reserved publication may never be posted.
    if any(not (q['strict_group'] and q['host_aligned']) for q in checks):
        causes.append('strict_equality')
    return causes


def progress(rows):
    """Keep cumulative counts distinct from ticket attribution, even during active polling."""
    facts = dict(host_counts_advanced=None,prior_post_covered=None,idle_advanced=None,
                 old_sample_ticket_attributed=False)
    if len(rows)!=2:return facts
    streams = [w for row in rows for w in row['worker']]
    if any(w['host']!=1 or w['producer']!=1 or w['enabled']!=1 or w['have_tid']!=1 or
           w['nmi_entry'] or w['signal_errors'] or w['context_errors'] or
           any(w[k]==U32 for k in COUNTERS) for w in streams):return facts
    if any(x[k]>y[k] for x,y in zip(streams,streams[1:]) for k in COUNTERS):return facts
    if any(w['publication']<w['posted'] or w['posted']-w['executed']-w['cancelled'] not in (0,1)
           for w in streams):return facts
    a,b = streams[1:3]
    facts['idle_advanced'] = a['idle_feed']<b['idle_feed']
    facts['host_counts_advanced'] = all(a[k]<b[k] for k in
                                       ('publication','posted','executed','host_enter','host_exit'))
    if (all(streams[0][k]==a[k] for k in WORK if k!='idle_feed')
            and a['posted']==a['executed']+a['cancelled']+1 and a['pending']==1
            and not a['producing'] and not a['preparing'] and
            rows[0]['iso']['task_work_pending']==1 and not rows[0]['iso']['task_work_producing']
            and rows[0]['iso']['task_work_callback_active']==a['callback_active']):
        facts['prior_post_covered'] = b['executed']+b['cancelled']>=a['posted']
    return facts


def decode(spec,raw,tag,stamps):
    """Complete transcript or a declared diagnostic limit only. No recovery decision."""
    sn = spec['serial']
    need(sn in SEALS and re.fullmatch('[0-9a-f]{64}',tag),'observation identity')
    text = raw.decode('ascii')
    need(text.endswith('shutdown command invoked\n') and text.count('shutdown command invoked')==1
         and not re.search(r'READBACK_FAILED|(?im:^Error\s*:|\bhalted\b|\bresetting\b)',text),
         'transport or guarded read failed')
    transport(text.splitlines())
    lines = [l for l in text.splitlines() if l.startswith(('WK_','OWNER_','ISO_','CODE_'))]
    def take(label):
        need(lines,'incomplete '+label)
        name,*vals = lines.pop(0).split('|')
        need(name==label,'expected '+label)
        return vals
    def exact(label):
        need(not take(label),'unexpected fields')
    exact('CODE_BEGIN=running')
    exact('WK_BEGIN='+tag)
    rows,issues=[],[]
    baseline=None
    for i in range(2):
        def edge(kind,n,widths):
            return vector(take(f'WK_{kind} {sn} {i} {n}'),widths)
        boot0=edge('BOOT',0,[U32]*(17 if sn==G else 15))
        if baseline is None:baseline=boot0
        boot_facts=startup(sn,boot0,spec)
        counters=(*COUNTERS,'context_errors','signal_errors','nmi_entry')
        workers=[dict(zip(WORK,edge('WORK',n,[U32 if k in counters else 1 for k in WORK])))
                 for n in (0,1)]
        queues=[dict(zip([k for _,_,k in HEADS],edge('HEAD',n,[(1<<size)-1 for _,size,_ in HEADS])))
                for n in (0,1)]
        iso=dict(zip(z.ORDER,vector(take(f'ISO_POINT {sn} {i}'),[mask_width(k) for k in z.ORDER])))
        begin,end,*pairs=take(f'OWNER_POINT {sn} {i}')
        begin,end=vector([begin,end],[U32,U32])
        need(len(pairs)==len(spec['anchor'])==45,'owner width')
        owner={}
        for k,p in zip(spec['anchor'],pairs):
            label,value=p.split('=')
            need(label==k,'owner order')
            owner[k]=vector([value],[1 if k in CACHE else U32])[0]
        need(all(v==spec['anchor'][k] for k,v in owner.items() if sn!=G or k not in CACHE),
             'changed direct owner')
        need(boot0==baseline==edge('BOOT',1,[U32]*len(boot0)),'boot changed')
        elapsed=(end-begin)&U32
        gap=(begin-rows[-1]['end'])&U32 if rows else None
        rtc=not 0<elapsed<8192 or (gap is not None and not 8192<=gap<=32768)
        owner_changed=bool(rows and rows[-1]['owner']!=owner)
        iso_changed=bool(rows and rows[-1]['iso']!=iso)
        violations=[k for k,v in iso.items() if not z.limits(sn,k)[0]<=v<=z.limits(sn,k)[1]]+z.special(sn,iso)
        worker_issues=stable_work(workers,iso)
        queue_issues=sorted({k for q in queues for k,v in q.items() if v})
        changed=[k for k in iso if iso[k]!=spec['iso'][k] and not permitted_projection(sn,k)]
        extra=bool(changed or queue_issues or rtc or any(
            w['host']!=1 or w['producer']!=1 or w['nmi_entry'] or w['context_errors'] or w['signal_errors']
            for w in workers))
        expected=[int(sn==G or owner_changed or rtc),int(bool(violations or iso_changed)),int(extra)]
        need(expected==vector(take(f'WK_FLAGS {sn} {i}'),[1]*3),'target/host guard mismatch')
        blocked=violations+worker_issues+queue_issues
        if changed:blocked.append('changed_iso_history')
        if sn==T and iso['iob_slots_0_installed']!=spec['iso']['iob_slots_0_installed']:
            blocked.append('retained_installation_history_changed')
        if owner_changed or iso_changed:blocked.append('changed_projection')
        if rtc:blocked.append('rtc')
        if any(owner[k]!=spec['anchor'][k] for k in CACHE):blocked.append('changed_scan_cache')
        if any(owner[k] for k in CACHE):blocked.append('post_stop_scan_cache_unresolved')
        if owner['cached_pcm_watch']:blocked.append('prebind_watch_held')
        if extra:blocked.append('diagnostic_limit')
        issues.extend(f'{i}.{k}' for k in blocked)
        rows.append(dict(index=i,begin=begin,end=end,elapsed=elapsed,gap=gap,boot=boot_facts,worker=workers,
                         group_checks=[comparisons(w) for w in workers],
                         heads=queues,owner=owner,iso=iso,scope_changed=changed,legacy_owner_stop=bool(expected[0]),
                         legacy_iso_failure=bool(expected[1]),blocked=blocked))
        if extra:
            exact(f'WK_LIMIT {sn} {i}')
            break
    exact('WK_END='+tag)
    exact('CODE_END=running')
    need(not lines,'trailing records')
    clock=lambda hz:z.bracket(spec['prior_end'],spec['prior_ns'],rows[0]['begin'],stamps,hz)
    checked=clock(HZ[sn])
    if not checked['matches']:issues.append('calibrated_clock_unknown')
    if len(rows)<2:issues.append('two_points_missing')
    if sn==G:issues.append('no_305_current_boot_uart_reference')
    counts=progress(rows)
    if counts['host_counts_advanced'] is not True:issues.append('host_progress_unconfirmed')
    return dict(**FLAGS,serial=sn,samples=rows,count=len(rows),unresolved=issues,
                strict_two_point_worker=(len(rows)==2 and counts['host_counts_advanced'] is True and
                    all(not stable_work(r['worker'],r['iso']) for r in rows)),
                calibrated=checked,nominal=clock(32768),counts=counts,
                history_faults=spec['prior_faults'],prior_stop_nominal_failure=spec['old_clock_refusal'],
                current_full_image=False,needs_independent_review=True)


def audit(sn,spec,old,nonce,start,during,end,raw):
    op,_ = operation(sn,spec,old,nonce)
    need(start['argv']==op['argv'] and start['config']==op['config'],'command')
    owner,_,_=d.helpers()
    stamps=z.ownership(sn,owner,start,during,end)
    need(stamps[0]>spec['prior_ns'][-1],'old operation')
    result=decode(spec,raw,op['tag'],stamps)
    return dict(result,observer=end['pid'],host_ns=stamps,operation_sha256=sha(js(op)),
                plan_sha256=op['plan_sha256'],log_sha256=sha(raw))


def _verify(sn,record):
    out=outdir(sn)
    spec,old=plan(sn)
    files={'plan.json','due_watch.py','operation.json','readback.cfg','before.json','during.json',
           'after.json','probe.log','exit.json'}
    need(out.resolve()==out and {p.name for p in out.iterdir()}==
         (files if record else files|{'result.json'}),'missing or unexpected records')
    raw=read(out/'operation.json')
    nonce=d.load(out/'operation.json')['nonce']
    op,cfg=operation(sn,spec,old,nonce)
    need(read(out/'plan.json')==js(spec) and read(out/'due_watch.py')==read(SELF) and
         read(out/'readback.cfg')==cfg and js(op)==raw,'changed plan/commands')
    evidence={k:sha(read(out/k)) for k in sorted(files-{'exit.json'})}
    need(js(evidence)==read(out/'exit.json'),'changed records')
    start,during,end=[d.load(out/(k+'.json')) for k in ('before','during','after')]
    result=audit(sn,spec,old,nonce,start,during,end,read(out/'probe.log'))
    result['evidence']=evidence
    if record:d.save(out/'result.json',result)
    need(read(out/'result.json')==js(result),'different report')
    return result


def check(sn):
    """Replay the sealed operation only. Never inspect live devices."""
    return _verify(sn,False)


def fresh(sn):
    out=outdir(sn)
    need(out.resolve()==out and not os.path.lexists(out),'already attempted or unsafe output')
    return out


def capture(sn,reviewed_sha256):
    """Sole operator entry. Not available from /tmp. No retry or implicit second board."""
    need(SELF==HERE/'due_watch.py' and SELF==Path(__file__).absolute() and __debug__
         and sys.flags.isolated and sys.dont_write_bytecode
         and not any(k in os.environ for k in ('WS63_DEVICES','OPENOCD_SCRIPTS','LD_PRELOAD',
                                               'LD_LIBRARY_PATH','BASH_ENV','ENV')),
         'reviewed installation and clean isolated environment required')
    out=fresh(sn)
    spec,old=plan(sn)
    need(reviewed_sha256==sha(js(spec)),'plan not reviewed')
    op,cfg=operation(sn,spec,old,secrets.token_hex(16))
    for name,digest in d.DRIVERS.items():read(d.HS/name,digest)
    owner,_,watch=d.helpers()
    fd=os.open(d.A,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:
        # Keep the old nonblocking directory lock, fixed serial, exact tty and
        # both bridges. No path is opened as a UART.
        z.state(fd,owner,watch,sn)
        fresh(sn).mkdir(mode=0o700)
        d.save(out/'due_watch.py',read(SELF,spec['script']))
        d.save(out/'plan.json',spec)
        d.save(out/'operation.json',op)
        cmd=ap1()(sn,{},out,read_commands=cfg.decode('ascii').splitlines()[13:-8])
        need(cmd==op['argv'] and read(out/'readback.cfg')==cfg,'runtime_image renderer mismatch')
        first=z.state(fd,owner,watch,sn)
        d.save(out/'before.json',dict(state=first,argv=cmd,config=op['config']))
        need(spec['prior_ns'][-1]<first['stamp'] and
             0<first['stamp']-spec['prior_ns'][0]<U32*10**9//35000,'ambiguous previous epoch')
        log=out/'probe.log'
        need(read(out/'readback.cfg')==cfg,'changed command')
        with log.open('xb') as sink:
            proc=subprocess.Popen(cmd,cwd=d.HS,stdin=subprocess.DEVNULL,
                                  stdout=sink,stderr=subprocess.STDOUT,
                                  env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
            try:
                for _ in range(160):
                    if proc.poll() is not None:break
                    if b'CODE_BEGIN=running' in log.read_bytes():
                        live=z.state(fd,owner,watch,sn,proc.pid)
                        need(proc.poll() is None,'lost observer')
                        d.save(out/'during.json',live)
                        break
                    time.sleep(.01)
            finally:
                status=proc.wait() # follow this handle only, never launch a replacement
                d.save(out/'after.json',dict(status=status,pid=proc.pid,state=z.state(fd,owner,watch,sn)))
        need((out/'during.json').is_file(),'missing observed owner')
        d.save(out/'exit.json',{p.name:sha(read(p)) for p in out.iterdir()})
        return _verify(sn,True)
    finally:
        os.close(fd)
