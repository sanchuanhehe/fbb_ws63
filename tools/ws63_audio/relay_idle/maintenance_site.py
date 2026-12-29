"""One running AP1 site projection per DUE board, after recovery and before any G action.

No UART, halt, reset, target writes, retry or permission. The archived worker
diagnoses are prerequisites, never re-run. Public list words are masked in Tcl.
"""
import hashlib
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
from types import ModuleType

SELF = Path(__file__).absolute()
MAINT = 'c0cbc271de8c488522ae395e47f594de5ef432619a9a74072241ccbd38c7fb8e'


def _load():
    p = SELF.with_name('maintenance.py')
    raw = p.read_bytes()
    if p.resolve()!=p or hashlib.sha256(raw).hexdigest()!=MAINT:
        raise ValueError('maintenance identity')
    obj = ModuleType('idle_maintenance')
    obj.__file__ = str(p)
    exec(compile(raw,str(p),'exec'),vars(obj))
    return obj


m = _load()
q = m.q
w = q.w
G,T = m.G,m.T
need, digest, sha, js = q.need,q.digest,q.sha,q.js
ORDER = (T,G)
NO = dict(q.FAIL, radio_quiet_proven=False, boot_continuity_proven=False,
          cache_coherence_proven=False, watch_released=False, physical_exclusivity_proven=False)
MANAGER = 0xa58380
EXTRA = [(MANAGER,8,1),(MANAGER+4,32,2)]  # discovery count, head/tail only


def _root():
    return q.S/'site-before-g'


def _reads(sn):
    """Use the same scalar list as the two sealed releases. Only EXTRA is new."""
    need(sn in ORDER,'fixed serial')
    src = w.z.a
    d = q.decode(q.read(src.OWNER/'derived.json','d7964848ae3afbe16dd7f78f3c7638116beb386bc31246d938e9410e5ee1dc0b'))
    ref = d['pinned'][sn]
    _,_,get,_,_ = src.signature(sn)
    symbols = get('symbols.txt').decode()
    need(re.search(r'^00a58380 00000024 b g_btsrv_sle_discovery_scan_manager$',symbols,re.M)
         and d['sized']['g_evt_task_env']==[0xa57674,64]
         and d['sized']['g_lm_gle_adv_desc']==[0xa5770c,32],'wrong discovery layout')
    old = q.decode(src.sealed(q.A/'relay-due-worker-receipts-20261228',q.WORK,'capture-'+sn+'.json'))
    boot = old['samples'][-1]['boot']
    details = []
    def emit(k,a,bits,n,mode='mask',expected=0):
        need(1<=n<=32 and bits in (8,16,32) and a%(bits//8)==0,'AP1 alignment')
        details.append((k,a,bits,n,mode,expected))
    def eq(k,a,values,bits=32):
        emit(k,a,bits,len(values),'equal',values)
    for a,values in ref['witnesses'].items():
        eq('image_'+a[2:],int(a,16),values,8)
    eq('pmp',0x182c9c,sum(ref['initial_pmp'][:2],[]))
    eq('em',0x1802ac,[32768])
    eq('limit',0x1802b0,[9],8)  # capacity 16, only indices below this runtime bound
    eq('history',0x400000a0,[w.HISTORY[sn]])
    ts = [v for k in w.BOOT for v in (boot[k]&w.U32,boot[k]>>32)]
    eq('startup',0xa2b140,ts+[0,w.HZ[sn],1,1,0,1,1])
    if sn==G:
        eq('at_bytes',0xa428b0,[15])
        eq('stop_handler',0xa14438,[0xa12cfc])
    emit('begin',0x4000501c,32,1,'time')
    # G's normal STOPSCAN leaves both descriptors allocated in earlier observations.
    # Matching occupancy is NOT a claim of freeing either or proof of RF idle.
    emit('stage',0xa16988,32,1,'value',99 if sn==G else 98)
    for name in ('found','seek_stopped','connected','down','pcm_watch'):
        addr,size = d['layout'][('mailbox.' if name!='pcm_watch' else '')+name]
        emit(name,int(addr,16),size*8,1,'value',int(sn==G) if name in ('seek_stopped','pcm_watch') else int(sn==T and name=='down'))
    for name in ('ssap_bindings_0_watching','ssap_bindings_0_link','svc_channel_native_owned',
                 'iob_slots_0_used','source_relay_lease','scan_active'):
        f = w.z.F[name]
        emit(name,f['address'],8*f['size'],1,'mask' if f['size']==4 else 'value',int(name.endswith('_watching') and sn==G))
    eq('scan_handlers',0xa58374,[0x2549e2,0x255366])
    eq('stack_enabled',0xa583b1,[2],8)
    emit('discovery_count',*EXTRA[0],'value')
    emit('discovery_list',*EXTRA[1])
    for k,addr,count in (('adv',0xa5770c,8),('event_initiate',0xa576d8,1),
                         ('lm_initiate',0xa5776c,1),('event_scan',0xa576dc,1),('lm_scan',0xa57770,1),
                         ('acb',0xa576b4,3),('event_links',0xa57674,9),('lm',0x182834,9),
                         ('host_conn',0xa58350,2),('host_link',0xa58254,2),('tl',0xa58300,2),
                         ('cmd',0xa58264,2),('pend_cmd',0xa5826c,1),('ssap_response',0xa582f0,2)):
        emit(k,addr,32,count,'mask',int(sn==G and k in ('event_scan','lm_scan')))
    for k,offset in d['lists'].items():
        emit('es_'+k,d['fixed']['g_es_env']+offset,32,3)
    emit('es_deferred',d['sized']['g_es_env_ram'][0],32,3)
    emit('end',0x4000501c,32,1,'time')
    eq('history_end',0x400000a0,[w.HISTORY[sn]])
    # Byte-for-byte subranges of archived public reads plus the two new manager accesses.
    known = set()
    for a,b,n in w.read_list(q.read(w.outdir(sn)/'readback.cfg',old['evidence']['readback.cfg']))+EXTRA:
        known.update((a+i*b//8,b) for i in range(n))
    seen = set()
    for k,a,b,n,mode,want in details:
        new = {(a+i*b//8,b) for i in range(n)}
        need(new<=known and (k in ('end','history_end') or not seen & new),'read scope '+k)
        seen.update(new)
    return details


def _render(sn, rows, tag):
    need(sn in ORDER and re.fullmatch('[0-9a-f]{64}',tag),'site tag')
    code = ['if {[WS63.cpu curstate] ne "running"} {error "SITE_CPU"}','targets WS63.ap1',
            'echo SITE_BEGIN='+tag,'sleep 400','set line ""']
    for k,addr,b,n,mode,want in rows:
        code += [f'set v [read_memory {addr:#x} {b} {n}]',
                 'if {[llength $v] != %d} {error "SITE_SIZE_%s"}'%(n,k),
                 'foreach x $v {if {$x < 0 || $x > %d} {error "SITE_RANGE_%s"}}'%((1<<b)-1,k)]
        if mode=='equal':
            need(len(want)==n,'identity length')
            code += ['set j 0','foreach e {'+' '.join(map(str,want))+'} {',
                     'if {[lindex $v $j] != $e} {error "SITE_ID_'+k+'"}','incr j','}']
        elif mode=='mask':
            code += ['set m 0','set j 0','foreach x $v {',
                     'if {$x != 0} {set m [expr {$m | (1 << $j)}]}','incr j','}',
                     'append line "|'+k+'=$m"']
        else:
            need(n==1 and mode in ('value','time'),'public scalar')
            code += ['append line "|'+k+'=[expr {[lindex $v 0] + 0}]"']
    code += ['echo "SITE_POINT '+sn+'$line"','echo SITE_END='+tag,'sleep 1200']
    raw = '\n'.join(code).encode('ascii')
    need(not re.search(rb'(?i)\b(reset|halt|resume|exec|eval|reg|poll|source|program|load_image|write_memory|mww|mwh|mwb|ws63_ap1_dump)\b',raw)
         and w.read_list(raw)==[(a,b,n) for _,a,b,n,_,_ in rows],'read list')
    # Same pinned command envelope as runtime_image.ap1_read_command, in memory.
    argv, cfg = q._batch(sn,_root()/sn,{})
    need(cfg.count(b'if {[catch {\n')==1,'AP1 envelope')
    return argv,cfg.replace(b'if {[catch {\n',b'if {[catch {\n'+raw+b'\n')


def template():
    """No live access. Only the static 20261228 DUE pair."""
    boards = {}
    for sn in ORDER:
        rows = _reads(sn)
        argv,cfg = _render(sn,rows,'0'*64)
        boards[sn] = dict(argv=argv,template=sha(cfg),reads=digest(rows),operations=len(rows),
                          bytes=sum(n*b//8 for _,_,b,n,_,_ in rows))
    return dict(version=1,operator=sha(q.read(SELF)),maintenance=MAINT,profile=m.PROFILE,
                worker=q.WORK,order=list(ORDER),boards=boards,points=1,retries=0,**NO)


def _request():
    bound = m._bound()
    prior = q._context(q.load(q.M/'plan.json'),G)
    return dict(scope=template(),plan=digest(bound),rollback=digest(prior),
                origin=prior['start_ns'],after=prior['end_ns'],site=q.SITE)


def preflight():
    q._unused(G)
    out = _request()
    q._unused(G)
    need(not os.path.lexists(_root()),'site consumed')
    return out


def _config(sn,request,nonce):
    need(re.fullmatch('[0-9a-f]{32}',nonce),'nonce')
    rows = _reads(sn)
    tag = digest([sn,digest(request),nonce])
    argv,raw = _render(sn,rows,tag)
    expected = request['scope']['boards'][sn]
    need(expected['argv']==argv and digest(rows)==expected['reads'] and
         sha(raw.replace(tag.encode(),b'0'*64))==expected['template'],'unreviewed site read')
    return rows,tag,argv,raw


def _decode(sn,rows,tag,raw):
    text = raw.decode('ascii')
    w.transport(text.splitlines())
    need(text.endswith('shutdown command invoked\n') and text.count('shutdown command invoked')==1
         and not re.search(r'READBACK_FAILED|(?im:^Error\s*:|\bhalted\b|\bresetting\b)',text),'transport')
    lines = [x for x in text.splitlines() if x.startswith(('CODE_','SITE_','ISO_','OWNER_','WK_'))]
    need(len(lines)==5 and lines[:2]==['CODE_BEGIN=running','SITE_BEGIN='+tag]
         and lines[3:]==['SITE_END='+tag,'CODE_END=running'],'site frame')
    head,*fields = lines[2].split('|')
    expected = [(k,(1<<n)-1 if mode=='mask' else (1<<b)-1,mode,value)
                for k,_,b,n,mode,value in rows if mode!='equal']
    need(head=='SITE_POINT '+sn and len(fields)==len(expected),'site point')
    result = {}
    for line,(name,hi,mode,want) in zip(fields,expected):
        k,sep,v = line.partition('=')
        need(k==name and sep=='=' and k not in result,'site order')
        result[k], = w.vector([v],[hi])
        need(mode=='time' or result[k]==want,'site changed '+name)
    need(0<(result['end']-result['begin']) & w.U32<8192,'RTC slice')
    return result


def _row(sn,request,nonce,previous):
    out = _root()/sn
    rows,tag,argv,cfg = _config(sn,request,nonce)
    need(out.resolve()==out and {p.name for p in out.iterdir()}==
         {'readback.cfg','before.json','during.json','after.json','process.json','probe.log'}
         and q.read(out/'readback.cfg')==cfg,'observation scope')
    a,b,c,p = [q.load(out/(k+'.json')) for k in ('before','during','after','process')]
    stamps = w.z.ownership(sn,w.d.helpers()[0],a,b,c)
    need(a['argv']==argv and a['config']==sha(cfg) and p['pid']==c['pid'] and p['serial']==sn
         and type(p['start_ns']) is type(p['end_ns']) is int and
         previous<stamps[0]<=p['start_ns']<stamps[1]<p['end_ns']<=stamps[2]
         and stamps[2]-request['origin']<3600*10**9,'site ordering')
    values = _decode(sn,rows,tag,q.read(out/'probe.log'))
    return dict(serial=sn,tag=tag,stamps=stamps,fields=values,live_observer=c['pid'],
                digest=digest({p.name:sha(q.read(p)) for p in out.iterdir()}))


def _review(request):
    root = _root()
    need(root.resolve()==root and {p.name for p in root.iterdir()}=={T,G,'operation.json'},'site record set')
    op = q.load(root/'operation.json')
    need(op==dict(nonce=op['nonce'],reviewed=digest(request),site=q.SITE),'site binding')
    rows = {}
    previous = request['after']
    for sn in ORDER:
        rows[sn] = _row(sn,request,op['nonce'],previous)
        previous = rows[sn]['stamps'][-1]
    return dict(operation=digest(op),scope=digest(request),rows=rows,end_ns=previous,
                public_projection_matches=True,**NO)


def review():
    """Offline replay. Never use these samples as a grant or as present-time ownership."""
    return _review(_request())


def _formal():
    m._context()
    need(SELF.resolve()==SELF==q.HERE/'maintenance_site.py','reviewed installation only')


def _observe(sn,request,nonce,previous,state):
    _formal()
    m._drivers()
    rows,tag,argv,cfg = _config(sn,request,nonce)
    out = _root()/sn
    need(out.resolve()==out and not os.path.lexists(out),'prior observation')
    state(sn)
    out.mkdir(mode=0o700)
    cmd = w.ap1()(sn,{},out,read_commands=cfg.decode('ascii').splitlines()[13:-8])
    first = state(sn)
    need(first['stamp']>previous and first['stamp']-request['origin']<3600*10**9,'stale window')
    m._save(out/'before.json',dict(state=first,argv=cmd,config=sha(cfg)))
    path = out/'probe.log'
    need(cmd==argv and q.read(out/'readback.cfg')==cfg,'site command')
    with path.open('xb') as sink:
        start = time.monotonic_ns()
        proc = subprocess.Popen(cmd,cwd=w.d.HS,stdin=subprocess.DEVNULL,stdout=sink,stderr=subprocess.STDOUT,
                                env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        try:
            while proc.poll() is None:
                if b'CODE_BEGIN=running' in q.read(path):
                    live = state(sn,proc.pid)
                    need(proc.poll() is None,'lost observer')
                    m._save(out/'during.json',live)
                    break
                time.sleep(.01)
        finally:
            status = proc.wait()
            m._save(out/'process.json',dict(serial=sn,pid=proc.pid,start_ns=start,end_ns=time.monotonic_ns()))
            m._save(out/'after.json',dict(pid=proc.pid,status=status,state=state(sn)))
    return _row(sn,request,nonce,previous)


def _capture(reviewed,site,state):
    _formal()
    request = preflight()
    need(digest(request)==reviewed and site==q.SITE,'site review required')
    nonce = secrets.token_hex(16)
    need(_root()==_root().resolve(),'site path')
    previous = request['after']
    now = state(T)['stamp']
    need(previous<now and now-request['origin']<3600*10**9,'expired preimages')
    _root().mkdir(mode=0o700)
    m._save(_root()/'operation.json',dict(nonce=nonce,reviewed=reviewed,site=site))
    for sn in ORDER:
        previous = _observe(sn,request,nonce,previous,state)['stamps'][-1]
    q._unused(G)
    state(G)
    return review()


def capture(reviewed,site):
    """Operator-only, one attempt. Does not invoke reset or installation."""
    _formal()
    with m._lock() as fd:
        m._drivers()
        return _capture(reviewed,site,m._state(fd))
