"""Single paired capture for the fixed protected FangGe G / 309 T retained-member build."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

SELF = Path(__file__).resolve()
sys.path.insert(0,str(SELF.parent))
if __name__=='__main__':
    sys.modules['same_member_window']=sys.modules[__name__]
import same_member_install as tx
import same_member_g as fg
import media_observe as o
import query_restart as q
from media_observe import ART, PEER, ROOT, TOOLS, absent, fields, get, need, once, read, sha, t, g
from same_member_install import SETUP, SERIAL, canonical, d

W = ART/'hi3372-same-member-20261228'
PREVIOUS = tx.PRIOR
G_BUILD = fg.IMAGE.parent
G_ELF = 'd414dda1d7c71c09d34d2db346189a64a081fac99765003fb65f71065f7bb754'
G_MANIFEST = 'fd4d967b38c1a82532893e327596d0ea4e930bdbf335b25be6fad0c140c15c20'
G_LINK = 'b37746172c932ec6dc13771f6bd029df4df2c83d77939323b60b9e494f363b3e'
G_CONTROLLER = '79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36'
TCL = W/'operator.tcl'
ARMED = SETUP/'armed.sha256'
T_SECS = 42
G_SECS = 30
DROP = {'member-history','ccm-selector','member-events','early-owner'}
NEW = {'first-media':('hi3372_first_media_record',960),
       'first-media-methods':('hi3372_first_media_methods',144),
       'first-media-boundary':('hi3372_first_media_boundary',544),
       'first-rx-lead':('hi3372_first_rx_lead',64)}
MARKER = b'[AUDIOPCM] QUERY_RESTART version=1 node=2 windows=2 frames=300 step=4 parent_reuse=1 irq=0'


def spec():
    return SimpleNamespace(tcl=TCL,signed=tx.IMAGE,package=tx.PACKAGE,full=tx.WHOLE,
                           name='retained-start-2x300')


def image():
    return tx.read(fg.INSTALL/'flash3372/after.bin',fg.FULL)


def template():
    raw = tx.read(PREVIOUS/'operator.tcl','a927a88a0c1ab02d3c6f135b3cd3a3bf278bcff0021429077d84d773f9903efb')
    header, body = raw.decode().split('set objects {\n')
    rows, suffix = body.split('\n}\n',1)
    allowed = {}
    for row in rows.splitlines():
        key,sym,_,n = row.split()
        if key not in DROP:
            allowed[key] = (sym,{'tx-handoff':400,'tx-dispatch':336}.get(key,int(n)))
    allowed.update(NEW)
    names = {k for k,_ in g.records_for(g.MEMBER_CLOCK_LAYOUT)} | {'tx-first-order','member-remote-features'} | NEW.keys()
    need(set(allowed)==names and len(allowed)==48,'fixed snapshot allowlist')
    return header,allowed,suffix


def objects():
    """Resolve each fixed symbol once in the signed application's actual ELF."""
    need(sha(G_BUILD/'application.elf')==G_ELF,'G ELF')
    tab = subprocess.check_output(['readelf','-sW',G_BUILD/'application.elf'],text=True,timeout=15)
    symbols = re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+(\S+)$',tab)
    result = {}
    for key,(sym,n) in template()[1].items():
        matches = [(int(a,16),int(b)) for a,b,s in symbols if s==sym]
        need(len(matches)==1 and matches[0][1]==n and 0x60000000<=matches[0][0]<=0x60020000-n,
             'unbound G object '+key)
        result[key] = (sym,matches[0][0],n)
    spans = sorted((a,a+n) for _,a,n in result.values())
    need(all(x[1]<=y[0] for x,y in zip(spans,spans[1:])),'aliased G snapshots')
    return result


def program():
    header,_,suffix = template()
    for a,b in ((o.member.SIGNED,fg.SIGNED),(o.member.ELF[:8],G_ELF[:8]),(PREVIOUS.name,W.name)):
        need(header.count(a)==1,'historical Tcl binding')
        header = header.replace(a,b)
    lines = [f'    {k:23} {sym:34} 0x{addr:08x} {size}' for k,(sym,addr,size) in objects().items()]
    return (header+'set objects {\n'+'\n'.join(lines)+'\n}\n'+suffix).encode()


def layout():
    need(read(TCL)==program(),'wrong observer')
    return objects()


def records(out,stage):
    """Same CM and path readers. The two enlarged bitmaps have v2 decoders."""
    for name,decode in g.records_for(g.MEMBER_CLOCK_LAYOUT):
        data = read(out/(name+'.bin'))
        if name not in ('tx-handoff','tx-dispatch') and decode:
            decode(data)
    if stage=='idle':
        for name,(_,n) in NEW.items():
            need(read(out/(name+'.bin'))==bytes(n),'stale saved '+name)
        need(read(out/'member-remote-features.bin')==
             struct.pack('<6I',0x31464d43,1,64,0,0xffffffff,0xffffffff)+bytes(40),'stale G feature role')


def marker(uart):
    o.bmic.marker(uart)
    need(uart.splitlines().count(MARKER)==1 and uart.count(b' QUERY_RESTART ')==1 and
         uart.count(q._PCM)==uart.count(t.BOOT)==1 and
         uart.index(q._PCM)<uart.index(MARKER)<uart.index(t.BOOT),'wrong T window count or PCM boot')


def no_rf():
    absent(W,'passive-transition','passive-inventory','rf.exit','rf.log','live-map-go','media-abort.json',
           'mode-abort.json')
    need(W==o.RETAINED==fg.TRIAL and W.resolve()==W,'unregistered window')


def armed():
    no_rf()
    need((W/'observe-attempt').is_dir() and not (W/'observe-attempt').is_symlink(),'not armed')
    fields(get(W/'observe-attempt/owner.json'),plan=sha(W/'plan.json'),pid=os.getpid())
    absent(W,'observe-exits.json','observed-3372/window.json','observed-3372/result.json')


def static():
    need(g.PROBE==fg.PROBE and t.SERIAL==SERIAL=='23121309' and
         g.ROOT==ROOT==t.ROOT==Path.cwd() and SELF==PEER/'same_member_window.py','wrong operator')
    tx.images()
    tx.plan()
    fg.artifacts()
    for f,h in o.PINS.items():
        need(sha(f)==h,'changed device operator '+str(f))
    need(sha(g.BMIC_CONTROLLER)==G_CONTROLLER==g.HI3372_CONTROLLER_PIN,'G Controller')
    refs = g.local_feature_image_witnesses(read(fg.IMAGE),read(g.BMIC_CONTROLLER))
    meta = json.loads(tx.read(G_BUILD/'manifest.json',G_MANIFEST))
    fields(meta,target_309_address_sdk_order='026300000309',native_controller_group_309=True,
           native_open_control_309=True,host_sdu=True,native_controller_group_opcode='0x2811')
    fields(meta['native_host_paths'],owner='member',directions=[0,1])
    fields(meta['rx_lead'],lead_us=400000,source_frames=300)
    fields(meta['media_restart'],version=1,windows=2,retained_member=True,frames_per_window=300,
           tx_psn_base=[0,300],ramp_offset=[0,4],handoff_bytes=400)
    fields(meta['tx_dispatch'],version=2,bytes=336,link_sha256=G_LINK)
    fields(json.loads(tx.read(G_BUILD/'dispatch-link.json',G_LINK)),elf_sha256=G_ELF)
    return dict(code_info={k:len(v) for k,v in refs.items()},records=len(objects()))


def t_install():
    result = tx.execute('check')
    pin = SETUP/'t-verified.json'
    need(tx.read(pin)==canonical(result),'changed T receipt')
    fields(result['boot'],confirmed=True,stop_callback=True,removal_callback=True,connection_seen=False,
           authentication_events=0,primary_requests=0)
    marker(read(tx.TRIAL/'boot309'/f'{SERIAL}.uart.bin'))
    return dict(t_flash_sha256=result['readback_sha256'],t_result_sha256=sha(pin))


def contract():
    static()
    t_verified = t_install()
    return dict(trial=W.name,operator=sha(SELF),g_entry_sha256=sha(o.SELF),tcl_sha256=tx.sha(program()),
                serial=g.PROBE,role_order='FangGe G / WS63 23121309 T',signed=fg.SIGNED,elf=G_ELF,
                controller=G_CONTROLLER,manifest=G_MANIFEST,flash_range=[0x2d000,0x155000],
                fangge_before=fg.PREVIOUS,fangge_after=fg.FULL,g_pack_manifest=fg.MANIFEST,
                ws63_serial=SERIAL,ws63_address='026300000309',ws63_source=tx.SOURCE,
                ws63_signed=tx.IMAGE,ws63_package=tx.PACKAGE,ws63_elf=tx.ELF,**t_verified,
                ws63_flash_range=tx.SCOPE,ws63_read=tx.READ_SCOPE,prior=tx.PAIR,
                rounds=1,retry=0,iq_captures=0,opens=1,starts=2,stops=2,releases=1,
                pcm_bytes=320,nominal_frames=[300,300],source_ms=[3000,3000],interval_us=10000,
                ramp_offset=[0,4],receive_first_us=400000,pcm_receive_cache_ms=60,
                g_capture_seconds=G_SECS,t_capture_seconds=T_SECS,stock_bandwidth=1,
                method='vendor B0/B2',protection='required',delivery_min_per_mille=999,
                require=['one authenticated parent and member, one radio installation, two data paths',
                         'each START confirmed in both directions, ordered STOP drain before response',
                         'same member across STOP, independent callback content and consumption per window',
                         'one RELEASE, full retirement, G 16 and T 2 free credits and no remaining ownership'],
                coverage='Only first 384 T RX descriptors. No air, calibrated latency, or standard OPEN verdict.',
                diagnostic_only=True,performance_eligible=False)


def inputs():
    # Pin the application files, all programs with device access, transport
    # libraries, the prior boot proof and both normal and recovery packages.
    paths = {SELF,ARMED.parent/'t-verified.json',W/'plan.json',TCL,fg.STOCK,fg.BASE,fg.BEFORE,fg.IMAGE,
             fg.LOADER,fg.OWNERS,g.BMIC_CONTROLLER,tx.BUILD/d.APP,tx.BUILD/d.PKG,
             tx.BUILD/'manifest.json',tx.BUILD/'ws63-audio.elf',tx.TRIAL/'readback309/application.bin',
             G_BUILD/'manifest.json',G_BUILD/'application.elf',G_BUILD/'dispatch-link.json'}
    paths.update(o.PINS)
    paths.update(d.PINS)
    paths.update(t.HS/k for k in tx.old.prev.HS_PINS)
    paths.update(fg.PACK/k for k in ('install.fwpkg','restore.fwpkg','manifest.json','sectors.json',
                                     'expected-predecessor.bin','expected-extension.bin'))
    paths.update(PEER/k for k in (
        'same_member_install.py','same_member_g.py','same_member_g.sh','query_restart.py','media_restart_evidence.py',
        'tx_handoff_restart.py','bmic_install.py','bmic_window.py','deploy_309.py','media_observe.py',
        'loader_boot.py','loader_upload.py','loader_download.py','flash_span.py','fota.py','rom_handshake.py','rom_loader.py',
        'fangge-acpu-releases.json','media_ac2.py','ac2_install.py','member_window.py','ac2_window.py'))
    paths.update(TOOLS/k for k in ('control_campaign.py','periodic_native_snapshot.py','runtime_image.py',
                                   'hardware_session.py','passive_transition.py','coupler_rf.py'))
    # Hash hardware entry points and their direct in-tree transport dependencies.
    return sorted(paths)


def seal():
    return ''.join(f'{sha(p)}  {p}\n' for p in inputs()).encode()


def check():
    no_rf()
    need(read(ARMED)==seal(),'unbound or changed command')
    expected = contract()
    need(read(W/'plan.json')==canonical(expected),'trial contract')
    need(read(TCL)==program(),'changed G observer')
    return dict(trial=W.name,plan_sha256=sha(W/'plan.json'),g_entry_sha256=sha(o.SELF),
                tcl_sha256=sha(TCL),hi3372_signed_sha256=fg.SIGNED,hi3372_elf_sha256=G_ELF,
                controller_sha256=G_CONTROLLER,serial=fg.PROBE,armed_sha256=sha(ARMED))


def freeze():
    need(Path.cwd()==ROOT and SELF==PEER/'same_member_window.py','operator path')
    d.absent(W,ARMED)
    p = contract()
    W.mkdir(mode=0o700)
    with TCL.open('xb') as file:
        file.write(program())
    with (W/'plan.json').open('xb') as file:
        file.write(canonical(p))
    proof = [o.preflight(W,s) for s in ('idle','boot','retired')]
    fg.preflight()
    with ARMED.open('xb') as file:
        file.write(seal())
    return dict(**check(),preflight=proof)


def pre_media():
    no_rf()
    absent(W,'observed-3372','observe','observe-attempt','observe-exits.json','idle-failed.json')


def before_g():
    result = check()
    pre_media()
    absent(W,'hi3372-boot-records')
    return result|fg.preflight()


def after_g():
    result = check()
    verified = fg.receipt()
    fields(verified,plan_sha256=result['plan_sha256'])
    return result|verified|t_install()


def ready():
    proof = after_g()
    idle = o.outdir(W,'idle')/'result.json'
    fields(get(idle),stage='idle',confirmed=True,snapshot_verified=True,snapshot_exit=0,
           **proof,**o.raw_witness(W,'idle'))
    return proof|dict(idle_sha256=sha(idle))


def gate_t(info):
    armed()
    og = o.outdir(W,'boot')
    absent(og,'mode-g-start.json')
    gate = get(og/'tcl-preflight.json')
    stamp = get(og/'armed')
    fields(gate,window=W.name,stage='before-init',armed_ns=stamp,flags=spec().name,
           signed=fg.SIGNED,tcl_sha256=sha(TCL),plan_sha256=info['plan_sha256'])
    need(type(stamp) is int and 0<=time.monotonic_ns()-stamp<35_000_000_000,'stale G gate')


def listen(session,offset,out,state,*,seconds=None,validate=None):
    """Observe the live announce request, never a post-retirement journal."""
    started = time.monotonic()
    marks = {}
    duration=T_SECS if seconds is None else seconds
    check_marker=marker if validate is None else validate
    while time.monotonic()-started < duration:
        session.collect(.025)
        data = session.data[SERIAL]
        if not state['start_seen'] and not state.get('startup_profile_failed'):
            pos = data.find(t.ANNOUNCE,offset)
            if pos<0:
                continue
            try:
                check_marker(data[offset:pos])
            except ValueError:
                state['startup_profile_failed']=True
                continue
            session.logs[SERIAL].flush()
            state['start_seen']=True
            once(out/'announce-request.json',dict(serial=SERIAL,receipt_monotonic_ns=time.monotonic_ns(),
                 uart_offset=pos,text=t.ANNOUNCE.decode(),meaning='Live T request only. Responses are checked separately.'))
        if state['start_seen'] and 'disconnected' not in marks:
            for name,pos in t.label_status_boundaries(data,offset).items():
                if name not in marks:
                    marks[name]=dict(uart_offset=pos,host_unix_ns=time.time_ns())
                    t.receipt(out/'label-status-boundaries.json',marks)
                    if name=='disconnected':
                        once(out/'label-status-parent-retired.json',marks[name])
    data = session.data[SERIAL]
    state.update(elapsed_seconds=time.monotonic()-started,boot_count=data.count(t.BOOT,offset),
                 uart_sha256=hashlib.sha256(data).hexdigest())


def session_t(out):
    # Session writes the complete fixture inventory on construction. Preserve
    # it, then restrict the only serial port that __enter__ is allowed to open.
    absent(out,'devices.json','fixture.json')
    session = t.Session(out,coupler_rf=True)
    inventory = out/'devices.json'
    need(get(inventory)==session.mapping==d.rf.mapping(),'changed T fixture')
    inventory.rename(out/'fixture.json')
    session.mapping = {SERIAL:session.mapping[SERIAL]}
    once(inventory,session.mapping)
    return session


def capture_t(info):
    gate_t(info)
    out = W/'observe'
    out.mkdir(mode=0o700)
    state = dict(serial=SERIAL,image=tx.IMAGE,package_sha256=tx.PACKAGE,readback_sha256=tx.WHOLE,
                 installation_receipt=info['t_result_sha256'],installation=tx.TRIAL.name,
                 iq_captures=0,source_seconds=None,query_media=True,window_seconds=T_SECS,
                 nominal_source_ms=[3000,3000],start_seen=False,plan_sha256=info['plan_sha256'])
    return capture_session(out,state,lambda:gate_t(info),marker)


def capture_session(out,state,gate,check_marker):
    """Same single nRESET, fresh UART boundary and bounded G start marker."""
    try:
        session = session_t(out)
        with session, (out/'reset.log').open('xb') as log:
            gate()
            args = t.reset_command(t.HS,SERIAL,capture_boundary=True,coupler_rf=True)
            once(out/'reset-command.json',args)
            with subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT) as proc:
                boundary = t.held_reset_boundary(session,SERIAL,out/'reset.log')
                state['reset_boundary']=boundary
                need(proc.wait(timeout=10)==0 and b'CAPTURE_RESET_RELEASED' in read(out/'reset.log'),
                     'missing successful T reset')
            listen(session,boundary['offset'],out,state,seconds=state['window_seconds'],validate=check_marker)
        need(state['start_seen'] and state['boot_count']==1,'T failed startup')
    except BaseException as exc:
        state['failed']=str(exc)
        raise
    finally:
        once(out/'result.json',state)
    return state


def owners(name):
    with (W/name).open('xb') as log:
        subprocess.run(['bash',str(fg.OWNERS)],stdout=log,stderr=subprocess.STDOUT,check=True)


def window():
    info = ready()
    pre_media()
    owners('owners-before.log')
    start = W/'observe-attempt'
    start.mkdir(mode=0o700)
    once(start/'owner.json',dict(pid=os.getpid(),plan=info['plan_sha256']))
    exits = dict(ws63=None,fangge=None)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            observer = pool.submit(o.observe,W,info)
            try:
                deadline = time.monotonic()+20
                while not (o.outdir(W,'boot')/'armed').is_file():
                    if observer.done():
                        observer.result()
                        raise ValueError('G observer already ended')
                    need(time.monotonic()<deadline,'G failed to arm')
                    time.sleep(.03)
                capture_t(info)
                exits['ws63']=0
            finally:
                observer.result()
                exits['fangge']=0
    finally:
        once(W/'observe-exits.json',exits)
        owners('owners-after.log')
    return dict(**exits,plan=info['plan_sha256'],normal_release=None)


def traces(info):
    """Replay the paired capture independently before touching AP0 after media."""
    fields(get(W/'observe-exits.json'),ws63=0,fangge=0)
    need(read(W/'owners-before.log')==read(W/'owners-after.log'),'changed devices')
    out = W/'observe'
    state = get(out/'result.json')
    data = read(out/f'{SERIAL}.uart.bin')
    fields(state,serial=SERIAL,boot_count=1,start_seen=True,iq_captures=0,
           image=tx.IMAGE,package_sha256=tx.PACKAGE,readback_sha256=tx.WHOLE,query_media=True,
           installation=tx.TRIAL.name,installation_receipt=info['t_result_sha256'],
           plan_sha256=info['plan_sha256'],nominal_source_ms=[3000,3000],window_seconds=T_SECS,
           source_seconds=None,uart_sha256=hashlib.sha256(data).hexdigest())
    at=checked_boundaries(out,state,data)
    proof = o.window_witness(W,info,data,at)
    need(q.quiet_t(data[at:]) is True,'T normal retirement not verified, keep G untouched')
    return (info|proof|dict(t_quiet='connected_then_disconnected')),data[at:]


def checked_boundaries(out,state,data):
    """Bind the actual observer, serial reset and parent boundaries, before reading the peer."""
    need(get(out/'fixture.json')==d.rf.mapping() and
         get(out/'devices.json')=={SERIAL:d.rf.mapping()[SERIAL]} and
         get(out/'reset-command.json')==t.reset_command(t.HS,SERIAL,capture_boundary=True,coupler_rf=True) and
         [s for s in read(out/'reset.log').splitlines() if s.startswith(b'CAPTURE_RESET_')]==
         [b'CAPTURE_RESET_ASSERTED',b'CAPTURE_RESET_RELEASED'],'wrong T reset or identity')
    seconds=state['window_seconds']
    need('failed' not in state and seconds<=state['elapsed_seconds']<seconds+5,'T observer duration')
    boundary = state['reset_boundary']
    at = boundary['offset']
    fields(boundary,version=1,uart_offsets={SERIAL:at})
    need(type(at) is int and 0<=at<len(data) and boundary['held_observed_s']>=.5 and
         boundary['quiet_observed_s']>=.2 and data[at:].count(t.BOOT)==1,'unconfirmed fresh T boot')
    marks = get(out/'label-status-boundaries.json')
    need(set(marks)=={'connected','configured','disconnected'} and
         {k:v['uart_offset'] for k,v in marks.items()}==t.label_status_boundaries(data,at) and
         get(out/'label-status-parent-retired.json')==marks['disconnected'],'T control boundaries')
    return at


def final():
    info,data = traces(ready())
    out = o.outdir(W,'retired')
    fields(get(out/'result.json'),**info,**o.raw_witness(W,'retired'),stage='retired',
           confirmed=True,snapshot_exit=0,snapshot_verified=True)
    return out,data


def replay():
    out,data = final()
    return dict(stage='retired',physical_receipt=sha(out/'result.json'),
                uart=hashlib.sha256(data).hexdigest(),media_pass=None)


def run(step):
    need(Path.cwd()==ROOT and SELF==PEER/'same_member_window.py','run from the checked repository')
    if step=='static':
        return static()
    if step=='freeze':
        return freeze()
    if step=='check':
        return check()
    if step=='before-g':
        return before_g()
    if step=='review':
        return replay()
    need(step in ('idle','window','retired') and sys.flags.isolated and sys.dont_write_bytecode,
         'wrong stage or Python invocation')
    with (PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        d.owner_guard()
        if step=='idle':
            pre_media()
            absent(W,'hi3372-boot-records')
            return o.snapshot(W,step,after_g())
        if step=='window':
            return window()
        info,_ = traces(ready())
        started = get(o.outdir(W,'boot')/'mode-g-start.json')
        need(time.monotonic_ns()>=started['g_start_monotonic_ns']+G_SECS*10**9 and
             time.time_ns()>=started['g_start_unix_ns']+G_SECS*10**9,'early terminal read')
        return o.snapshot(W,step,info)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('step',choices=('static','freeze','check','before-g','idle','window','retired','review'))
    os.umask(0o077)
    print(json.dumps(run(parser.parse_args().step),indent=2))
