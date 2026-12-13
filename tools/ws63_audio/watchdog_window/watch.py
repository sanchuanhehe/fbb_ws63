"""One authenticated T301/G305 pre-WDT window. No command entry point. Caller owns campaign and physical lease.
This module has no reset, flash, UART, USB-open, process launcher or kill API.
prepare() BEFORE a new campaign; supervise() AFTER the caller starts it.
"""
from pathlib import Path
import hashlib, json, re, sys, tempfile, time

BASE = Path('artifacts/ws63-audio')
OLD = BASE/'control-periodic-rx-wake-field-20261214'
TOOL = Path('tools/ws63_audio')
BUILD = BASE/'build-periodic-rx-wake-t301-20261214'
T,G='23121301','23121305'
DIGEST = '2ff0934d7507d2486adfb72a96e96a476471b53856fb94b8bfbde4b66bde5e4b'
SEAL = '7180947b3c186a129f3c09d8c39c56ac1d32948b12b585bb7d8faff980f11ee9'
LABELS=('init', *map(str,range(104)), 'close')
load=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def need(ok,why):
    if not ok: raise ValueError(why)
def record(path,payload):
    with path.open('x') as out: json.dump(payload,out,indent=2,sort_keys=True)
def baseline():
    index=BASE/'periodic-rx-wake-result-20261214/paired.sha256'
    need(sha(index)==SEAL,'archival index')
    known={Path(path):digest for digest,path in (x.split('  ',1) for x in index.read_text().splitlines())}
    plan=BASE/'periodic-rx-wake-field-20261214/plan.json'
    for src in [plan,OLD/'campaign.json',OLD/'devices.json']:
        need(sha(src)==known[src],'archival reference')
    for name in ['watchdog_progress','runtime_image','control_campaign','hardware_session','periodic_native_snapshot',
                 'parent_map_rx_evidence','host_deadline_evidence','cpup_progress']:
        need(sha(TOOL/(name+'.py'))==known[OLD/(name+'.py')],'tool drift '+name)
    return load(plan),load(OLD/'campaign.json')
def module():
    sys.path.insert(0,str(TOOL.resolve()))
    import watchdog_progress as w
    need(Path(w.__file__).resolve()==(TOOL/'watchdog_progress.py').resolve(),'observer path')
    return w
def render(out):
    """The real library creates only a temporary local shell of the AP1 config.
    Its unguarded version is neither retained nor handed to any launcher."""
    w=module()
    digest,syms,body=w.capture_plan(BUILD.resolve(),104,250,irq_totals=True,parent_map_rx=True,
                                    parent_rx_batches=True,host_deadline=True)
    need(digest==DIGEST and len(syms)==9,'pinned ELF and ABI')
    with tempfile.TemporaryDirectory(dir=out) as td:
        argv=w.ap1_read_command(T,{},Path(td))
        header=(Path(td)/'readback.cfg').read_text().splitlines()
    need(header[:8]==['source [find jlink.cfg]','adapter serial '+T,'adapter speed 2000','gdb_port disabled',
                      'tcl_port disabled','telnet_port disabled','set WS63_FLASH 0','source [find ws63.cfg]'],
         'adapter profile')
    need(body[:2]==['targets WS63.ap1','for {set i 0} {$i<104} {incr i} {']
         and body[-2:]==['sleep 250','}'],'observer shape')
    lines=['noinit',*header[:8],'set gate_dir {' + str(out)+'}',
           Path(__file__).with_name('lease.tcl').read_text(),'if {[catch {',
           'wrh_allow init 0','wrh_before','init','poll off','wrh_allow 0 0','wrh_before','poll',
           'set begin [WS63.cpu curstate]','echo "CODE_BEGIN=$begin"',
           'if {$begin ne "running"} {wrh_stop cpu_begin}',*body[:2],
           'if {$i > 0} {wrh_allow $i 250}']
    reads=gaps=0
    for line in body[2:-2]:
        match=re.fullmatch(r'set (\w+) \[read_memory (0x[0-9a-f]+) 32 (\d+)\]',line)
        need(match or 'read_memory' not in line,'unhandled AP1 read')
        if match:
            key,addr,count=match.groups()
            lines.append(f'set {key} [wrh_read {key} {addr} {count}]')
            reads+=1
        else:
            lines.append(line)
            if '_GAP ' in line:
                lines.append('wrh_gap '+re.search(r'(\$\w+_error)"$',line)[1])
                gaps+=1
    need((reads,gaps)==(29,7),'read or gap layout')
    lines.extend(['}', 'wrh_allow close 250','wrh_before','targets WS63.cpu','wrh_before','poll',
                  'set last_cpu [WS63.cpu curstate]','echo "CODE_END=$last_cpu"',
                  'if {$last_cpu ne "running"} {wrh_stop cpu_end}',
                  '} failed]} {','echo "WRH_STOP $gate_phase|$gate_stop|$failed"',
                  '} else {','echo "WRH_FINISHED 104"','}','shutdown'])
    cfg=out/'observe.cfg'
    with cfg.open('x') as f:f.write('\n'.join(lines)+'\n')
    return dict(argv=argv[:-1]+[str(cfg)],cfg_sha=sha(cfg),symbols=syms,elf=digest)

def device_owners(nodes,rc,combined):
    """Single plain fuser with stderr merged at launch. Keep the per-device
    PID binding. Reject even one unrecognised line, duplicate or diagnostic."""
    owners={node:[] for node in nodes}
    need(len(owners)==len(nodes),'repeated device')
    if rc==1 and not combined:
        return owners
    need(rc==0 and combined and combined.endswith(b'\n'),'ambiguous owner status')
    for line in combined.decode('ascii').splitlines():
        m=re.fullmatch(r'([^: ]+):((?: +[1-9]\d*)+)',line)
        need(m and m[1] in owners and not owners[m[1]],'ambiguous owner evidence')
        owners[m[1]]=sorted(map(int,m[2].split()))
    return owners

def snapshot_from(inventory,lease,probe):
    """Caller supplies freshly enumerated bindings, exclusive reservation and
    combined fuser reader. No defaults and no open serial endpoints here."""
    need(lease() is True,'no exclusive pair scheduler lease')
    nodes=inventory()
    bindings(nodes)
    paths=[nodes[sn][port] for sn in (T,G) for port in ('uart','usb')]
    owners=device_owners(paths,*probe(paths))
    need(lease() is True and nodes==inventory(),'lease or enumeration changed during check')
    return dict(nodes=nodes,exclusive=True,owners=owners)

def bindings(inventory):
    need(set(inventory)=={T,G},'authorized board identities')
    mapping=load(OLD/'devices.json')
    nodes=[]
    for sn in (T,G):
        p=inventory[sn]
        need(p['by_path']==mapping[sn]['uart'] and p['product']=='0105'
             and p['topology']=={T:'7-1.3',G:'7-1.4'}[sn]
             and re.fullmatch('/dev/ttyUSB[0-9]+',p['uart'])
             and re.fullmatch('/dev/bus/usb/[0-9]{3}/[0-9]{3}',p['usb']),'physical binding')
        nodes.extend([p['uart'],p['usb']])
    need(len(set(nodes))==4,'aliased devices')
def require_owner(proof,pinned,media_pid=None,observer_pid=None):
    # Proof supplier must independently verify exact USB serial mapping and ongoing exclusive scheduler lease.
    need(proof['exclusive'] is True and proof['nodes']==pinned,'lease lost or reenumerated')
    expected={}
    for sn in (T,G):
        expected[pinned[sn]['uart']]=[media_pid] if media_pid else []
        expected[pinned[sn]['usb']]=[observer_pid] if sn==T and observer_pid else []
    need(proof['owners']==expected,'foreign, missing or ambiguous device owner')
def prepare(out,campaign,proof,verified):
    """No process starts here. Fail closed before either initial reset is requested."""
    old,meta=baseline()
    need(not out.exists() and not out.is_symlink() and not campaign.exists() and not campaign.is_symlink(),
         'reuse')
    need(out==out.resolve() and campaign==campaign.resolve() and re.fullmatch(r'/[A-Za-z0-9_./-]+',str(out))
         and re.fullmatch(r'control-[a-z0-9-]{3,84}',campaign.name),'unbound path')
    pins=json.loads(json.dumps(proof['nodes']))
    bindings(pins)
    require_owner(proof,pins)
    builds=old['inputs']['inventory']['builds']
    for key,sn in [('G305',G),('T301_wake',T)]:
        b=builds[key]
        need(verified['full_sha256'][sn]==b['full_sha256'] and verified['span'][sn]==b['span'],'full readback')
        need(sha(Path(meta['expected_boards'][sn]['build'])/'manifest.json')==b['manifest_sha256'],'manifest')
    need(all(verified[k] is True for k in ('scope_granted','fresh_preflight','quiet','CPU_resumed','zero_writes')),
         'external preflight or authorization')
    out.mkdir(mode=0o700)
    spec=render(out)
    command=old['capture'][:]
    command[2]=campaign.name
    spec.update(capture=command,pins=pins,prior=meta,campaign=str(campaign),output=str(out))
    record(out/'binding.json',{k:v for k,v in spec.items() if k!='prior'})
    return spec


def checked_reset(folder,meta,prior):
    need(meta['termination_reason']=='observation_active' and 'fault_injection' not in meta and
        all(meta[k]==prior[k] for k in ['expected_boards','requested_seconds_after_resets',
            'periodic_body_capture_version','periodic_body_fault_capture_version','initial_parent_interval_us',
            'iob_open_lead_events','parent_timeout_ms','acquisition_failure_probe','media_loss_probe',
            'full_window_requested','reset_boundary_version']),'campaign profile')
    events=meta['reset_events']
    n=len(events)
    need(n<=2 and [x['serial'] for x in events]==[T,G][:n] and
         meta['reset_commands']==prior['reset_commands'][:n] and
         set(meta['reset_boundaries'])==set(meta['reset_offsets'])==set([T,G][:n]),'reset identity')
    for e in events:
        s=e['serial']
        b=meta['reset_boundaries'][s]
        need(e.get('exit')==0 and e['pid']>0 and 0<=e['started_s']<e['finished_s']
             and b['version']==1 and b['held_observed_s']>=b['quiet_observed_s']>=0.2
             and b['offset']==meta['reset_offsets'][s]==b['uart_offsets'][s]
             and all(e['uart_before'][j]<=b['uart_offsets'][j]<=e['uart_after'][j] for j in (T,G)),
             'reset not complete')
        raw=(folder/(s+'.reset.log')).read_bytes().splitlines()
        need(raw.count(b'CAPTURE_RESET_ASSERTED')==raw.count(b'CAPTURE_RESET_RELEASED')==1
             and raw.index(b'CAPTURE_RESET_ASSERTED')<raw.index(b'CAPTURE_RESET_RELEASED')
             and b'shutdown command invoked' in raw,'reset lifecycle')
    if n==2:
        need(events[0]['finished_s']<=events[1]['started_s'] and events[0]['pid']!=events[1]['pid']
             and all(events[0]['uart_after'][s]<=events[1]['uart_before'][s] for s in (T,G))
             and load(folder/'devices.json')==load(OLD/'devices.json'),'reset overlap or UART remap')
    return n

def epoch(folder,meta,prev):
    for sn,node in [(T,2),(G,1)]:
        full=(folder/(sn+'.uart.bin')).read_bytes()
        need(len(full)>=meta['reset_events'][-1]['uart_after'][sn] and full.startswith(prev.get(sn,b'')),
             'UART truncation or replacement')
        prev[sn]=full
        active=full[meta['reset_offsets'][sn]:]
        need(active.startswith(b'boot.\r\n') and active.count(b'boot.')==1,'missing boot or re-boot')
        need(not any(x in active for x in [b'Load access fault',b'APP|exception:',b'[AUDIOCTRL] FAIL',
             b'[AUDIOCTRL] END ',b'SERVICE_CHANNEL_FAULT_RETIRED ',b'AUDIO_NMI_HW ',b'AUDIO_NMI_PROGRESS ']),
             'fault or retirement')
        expected=[(b'[AUDIOPCM] BOOT ',f'ws63-audio-pcm-session-1 node={node} bytes=320 period_us=10000 buffer_us=60000 duration_us=30000000 security=required-experimental'.encode()),
                  (b'[AUDIOCTRL] BOOT ',f'ws63-audio-control-node-{node} '.encode())]
        for prefix,value in expected:
            need(active.count(prefix)<=1,'duplicate generation')
            at=active.find(prefix)
            if at>=0:
                line=active[at:].split(b'\n',1)[0]
                need(line.startswith(prefix+value) or (sn==G and (prefix+value).startswith(line) and
                     b'\n' not in active[at:]),'wrong boot identity')
        pcm,ctrl=[active.find(k) for k,_ in expected]
        need(ctrl<0 or 0<=pcm<ctrl,'bad boot order')
        if sn==T:
            need(0<=pcm<ctrl and active.find(b'[AUDIOCTRL] READY node=2 ',ctrl)>ctrl,'T not on first READY')

def await_pair(campaign,media,prior):
    start=time.monotonic()
    last,one=None,None
    while time.monotonic()-start<12:
        need(media.poll() is None,'campaign exited before grant')
        p=campaign/'campaign.json'
        checked=time.monotonic()
        if p.is_file():
            m=load(p)
            n=checked_reset(campaign,m,prior)
            if n==1:
                if one is None:one=m['reset_events'][0]
                need(one==m['reset_events'][0],'changed T receipt')
                last=checked
            if n==2:
                need(one==m['reset_events'][0] and last is not None and time.monotonic()-last<0.5,
                     'missed reset handoff')
                return m,last
        time.sleep(.025)
    raise ValueError('reset handoff expired')

def revoke(out):
    (out/'STOP').touch(exist_ok=True)

def supervise(out,campaign,spec,media,snapshot,launch):
    """Call once after starting the original campaign; no retry loop for the observer.
    snapshot() returns a NEW exclusive owner proof. launch(argv,log) returns
    the single *direct* child on the T probe with both streams in log.
    The caller keeps responsibility for campaign.wait() under its own finally.
    """
    need(str(campaign)==spec['campaign'] and str(out)==spec['output'],'changed output')
    (out/'attempt').touch(exist_ok=False)
    obs=None
    note=dict(launched=False,observation_accepted=False,postflight_authorized=False)
    try:
        need(load(out/'binding.json')==json.loads(json.dumps({k:v for k,v in spec.items() if k!='prior'})),'changed spec')
        need(media.args==spec['capture'] and campaign.name==media.args[2] and media.pid>0,'unexpected campaign')
        need(sha(out/'observe.cfg')==spec['cfg_sha'] and not (out/'STOP').exists()
             and not list(out.glob('grant.*')),'stale observer')
        m,last=await_pair(campaign,media,spec['prior'])
        previous={}
        active=(campaign/'campaign.json').read_bytes()
        need(json.loads(active)==m,'campaign changed')
        def verify():
            need(media.poll() is None and (campaign/'campaign.json').read_bytes()==active,'campaign ended or changed')
            epoch(campaign,m,previous)
            need(not (out/'STOP').exists(),'revoked')
        verify()
        require_owner(snapshot(),spec['pins'],media.pid)
        verify()
        need(time.monotonic()-last<.5,'late observer')
        # No auto-kill timeout. A missing/ambiguous child receipt blocks postflight.
        with (out/'openocd.log').open('xb') as log:
            note.update(launch_ns=time.monotonic_ns(),child_unverified=True)
            need(sha(out/'observe.cfg')==spec['cfg_sha'],'cfg changed')
            obs=launch(list(spec['argv']),log)
            note.update(launched=True,pid=obs.pid)
            need(obs.pid>0 and obs.pid!=media.pid and obs.args==spec['argv'],'child identity')
        record(out/'observer-pid.json',note)
        sent=0
        start=time.monotonic()
        with (out/'grants.jsonl').open('x') as audit:
            while obs.poll() is None:
                verify()
                need(time.monotonic()-start<34,'observer ceiling')
                data=(out/'openocd.log').read_bytes()
                if b'WRH_STOP ' in data or b'WRH_FIRST_NONZERO ' in data:
                    revoke(out)
                    break
                asked=[item.decode() for item in re.findall(rb'^WRH_ASK ([a-z0-9]+)\|[0-9]+\r?\n',data,re.M)]
                need(tuple(asked)==LABELS[:len(asked)] and sent<=len(asked)<=sent+1,'request order')
                if len(asked)>sent:
                    label=asked[sent]
                    req=time.monotonic()
                    if sent<2:need(req-last<.5,'late initial handshake')
                    # For subsequent grants the 250 ms original sleep is already running.
                    if sent>=2:
                        while time.monotonic()-req<.095:
                            verify()
                            time.sleep(.008)
                    before=time.monotonic_ns()
                    proof=snapshot()
                    require_owner(proof,spec['pins'],media.pid,None if label=='init' else obs.pid)
                    verify()
                    need(obs.poll() is None and time.monotonic()-req<.224 and
                         (sent>=2 or time.monotonic()-last<.5),'late or dead observer')
                    audit.write(json.dumps(dict(stage=label,start_ns=before,verified_ns=time.monotonic_ns(),
                                     owner=proof['owners'],uart_bytes={sn:len(v) for sn,v in previous.items()}))+'\n')
                    audit.flush()
                    (out/('grant.'+label)).touch(exist_ok=False)
                    sent+=1
                time.sleep(.006)
        note.update(granted=sent)
    except Exception as exc:
        note['error']=str(exc)
    finally:
        revoke(out)
        if obs is not None:
            try:
                note['observer_exit']=obs.wait(timeout=4)
                note['child_unverified']=False
            except Exception as exc:
                note['wait_error']=str(exc)
        note['finished_ns']=time.monotonic_ns()
        record(out/'observer-exit.json',note)
    return note

def decode(out):
    """Retain only actual complete samples and the distinct incomplete terminal raw pair."""
    raw=(out/'openocd.log').read_text(errors='replace')
    w=module()
    r=w.read_observation(raw)
    r['guard']=[line for line in raw.splitlines() if line.startswith(('WRH_STOP ','WRH_FIRST_NONZERO ',
            'WRH_RTC_STOP ','WRH_HISTORY_STOP ','WRH_READ_ERROR ','WRH_FINISHED '))]
    tokens=[s for s in r['guard'] if s.startswith('WRH_FIRST_NONZERO ')]
    need(len(tokens)<=1,'duplicate terminal sample')
    r['first_nonzero_partial']=None
    if tokens:
        # Recover the original list string after raw/masked, including its internal space.
        line=tokens[0]
        idx,wall,before,load_value,control,pair=line.split(' ',1)[1].split('|')
        bits=[int(x,16) for x in pair.split()]
        need(len(bits)==2 and any(bits) and len(r['samples'])==int(idx),'invalid terminal partial')
        r['first_nonzero_partial']=dict(index=int(idx),utc_ms=int(wall),before=int(before,16),
               load=int(load_value,16),control=int(control,16),raw_masked=bits,after=None,complete=False)
    r['irq_totals']=w.irq_total_observations(raw,r['samples'])
    r['parent_map_rx']=w.parent_map_rx_evidence.observations(raw,r)
    r['parent_rx_batches']=w.parent_map_rx_evidence.batch_observations(raw,r)
    r['host_deadline']=w.host_deadline_evidence.observations(raw,r)
    r['all_samples_observed']=len(r['samples'])==104 and r['guard']==['WRH_FINISHED 104'] and r['cpu_running']
    return r

