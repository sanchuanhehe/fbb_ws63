"""Fixed G / 309 trial, retained ISO member. No live IQ, second OPEN or retries."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve()
sys.path.insert(0,str(HERE.parent))
import rq01_g as deploy
import rq01_install as target
import rq01_observe as r
import rq01_result as result
from rq01_observe import W, INSTALL, o, g, release, fields, need, read, sha
from same_member_window import d, tx, t, q, SERIAL, T_SECS, G_SECS, canonical
import same_member_window as common

SETUP = o.ART/'hi3372-restart-queue-setup-20261228'
ARM = SETUP/'armed.sha256'
TCL = W/'operator.tcl'
PLAN = W/'plan.json'
PROFILE = 'd101802f855f605c489e7db2fc11bd5cc14c13ccab167ce30a08a9eb12fdd9ac'
BOUND = 'aff153afb16942d86d0e5ffb15bd30211d078d17b02ba1f2a4847b6ebe05f3fc'


def static():
    r._scope(W)
    need(W==target.TRIAL and target.binding()==BOUND and SERIAL==t.SERIAL=='23121309'
         and r.spec().tcl==TCL and tx.sha(r.program())==PROFILE,'wrong retained target')
    for file,h in o.PINS.items():
        need(sha(file)==h,'changed debug dependency '+str(file))
    release.arguments(deploy.PACK,'install')
    m=o.get(r.BUILD/'manifest.json')
    fields(m,connect_309=True,target_309_address_sdk_order='026300000309',native_controller_group_309=True,
           native_open_control_309=True,host_sdu=True,native_controller_group_opcode='0x2811')
    fields(m['native_host_paths'],owner='member',directions=[0,1],path_id=0)
    fields(m['tx_first_order'],version=1,bytes=76,a4_entries=2,member_returns=1)
    fields(m['rx_lead'],lead_us=400000,source_frames=300)
    fields(m['media_restart'],version=1,handoff_bytes=400)
    fields(m['tx_dispatch'],version=2,bytes=336,link_sha256=release.AUDIT)
    refs=r.references()
    need(len(refs)==2 and all(len(data)==72 for data in refs.values()),'live code witnesses')
    return deploy.fixed()


def contract():
    bound=static()
    verified=target.verified_install()
    fields(verified,plan_sha256=BOUND,t_flash_sha256=tx.WHOLE,t_signed_sha256=tx.IMAGE)
    fields(verified['boot'],confirmed=True,stop_callback=True,removal_callback=True,connection_seen=False,
           authentication_events=0,primary_requests=0)
    common.marker(read(W/'boot309'/f'{SERIAL}.uart.bin'))
    return dict(trial=W.name,operator=sha(HERE),g_entry_sha256=sha(o.SELF),tcl_sha256=PROFILE,
                serial=g.PROBE,role_order='FangGe G / WS63 23121309 T',**bound,
                hi3372_elf_sha256=release.ELF,hi3372_signed_sha256=release.SIGNED,
                controller_sha256=r.CONTROLLER,flash_range=[0x2d000,0x155000],g_package=release.INSTALL,
                g_restore=release.prior.RESTORE,ws63_serial=SERIAL,ws63_address='026300000309',
                ws63_source=tx.SOURCE,ws63_package=tx.PACKAGE,ws63_elf=tx.ELF,t_plan_sha256=BOUND,
                t_signed_sha256=tx.IMAGE,t_flash_sha256=tx.WHOLE,t_result_sha256=verified['t_result_sha256'],
                rounds=1,retry=0,iq_captures=0,opens=1,starts=2,stops=2,releases=1,
                pcm_bytes=320,nominal_frames=[300,300],source_ms=[3000,3000],interval_us=10000,
                tx_psn_base=[0,300],ramp_offset=[0,4],receive_first_us=400000,pcm_receive_cache_ms=60,
                g_capture_seconds=G_SECS,t_capture_seconds=T_SECS,stock_bandwidth=1,
                method='vendor B0/B2',protection='required',delivery_min_per_mille=999,
                accepted_samples=[1,9],min_slack_us=2000,diagnostic_only=True,performance_eligible=False,
                require=['same authenticated member and dual paths, ordered stops and final release',
                         'independent directional callbacks, content, sink, gaps, cancel and all credits',
                         'no repeated run, no reuse without safe retirement, never infer TX from a credit'])


def seal():
    files={HERE, PLAN, TCL, W/'t-plan.json',W/'installed.json',r.SOURCE,release.BUILD/'SHA256SUMS',
           r.BUILD/'application.elf',r.BUILD/'application_signed.bin',r.BUILD/'manifest.json',
           r.BUILD/'dispatch-link.json',g.BMIC_CONTROLLER,deploy.g.LOADER,deploy.g.OWNERS,
           release.prior.INSTALL/'flash3372/after.bin',target.ab.B/'SHA256SUMS'}
    files.update(deploy.PACK.iterdir())
    files.update(o.PINS)
    files.update(d.PINS)
    files.update(t.HS/k for k in tx.old.prev.HS_PINS)
    files.update(o.PEER/name for name in (
        'rq01_g.py','rq01_install.py','rq01_observe.py','rq01_release.py','rq01_result.py',
        'restart_queue.py','same_member_review.py','same_member_window.py','same_member_g.py',
        'same_member_install.py','query_restart.py','boot_ab.py','boot_ab_restore.py','bmic_exit.py',
        'media_observe.py','observe_309.py','observe_3372.py','member_window.py','bmic_window.py',
        'loader_boot.py','loader_upload.py','loader_download.py','flash_span.py','rom_handshake.py',
        'rom_loader.py','media_restart_evidence.py','tx_handoff_restart.py','deploy_309.py',
        'ac2_evidence.py','ac2_window.py','media_ac2.py','fangge-acpu-releases.json'))
    files.update(o.TOOLS/k for k in ('control_campaign.py','hardware_session.py','coupler_rf.py','runtime_image.py'))
    return ''.join(f'{sha(p)}  {p}\n' for p in sorted(files)).encode()


def check():
    need(read(ARM)==seal(),'changed RQ01 participants')
    need(read(TCL)==r.program() and read(PLAN)==canonical(contract()),'changed RQ01 contract')
    return dict(o.get(PLAN),plan_sha256=sha(PLAN),armed_sha256=sha(ARM))


def fresh():
    o.absent(W,'media-abort.json','mode-abort.json','passive-transition','live-map-go',
             'observe','observed-3372','observe-attempt','observe-exits.json','owners-before.log')


def before_g():
    fresh()
    o.absent(W,'hi3372-boot-records')
    return check()


def freeze():
    fresh()
    d.absent(ARM,PLAN,TCL,W/'hi3372-boot-records',INSTALL/'g-action-used')
    expected=contract()
    with TCL.open('xb') as out:
        out.write(r.program())
    with PLAN.open('xb') as out:
        out.write(canonical(expected))
    proof=[o.preflight(W,s) for s in ('idle','boot','retired')]
    with ARM.open('xb') as out:
        out.write(seal())
    return dict(**before_g(),preflight=proof)


def installed():
    info=check()
    receipt=deploy.receipt(info['plan_sha256'])
    fields(info,**deploy.fixed())
    return info|receipt


def ready():
    info=installed()
    idle,_=r.extract(W,'idle',info)
    fields(idle,confirmed=True)
    return info|dict(idle_sha256=sha(o.outdir(W,'idle')/'result.json'))


def gate_t(info):
    r.armed(W)
    og=o.outdir(W,'boot')
    o.absent(og,'mode-g-start.json')
    stamp=o.get(og/'armed')
    fields(o.get(og/'tcl-preflight.json'),window=W.name,stage='before-init',armed_ns=stamp,
           flags=r.spec().name,signed=release.SIGNED,tcl_sha256=PROFILE,plan_sha256=info['plan_sha256'])
    need(type(stamp) is int and 0<=time.monotonic_ns()-stamp<35_000_000_000,'stale G listener')


def expected_t(info):
    return dict(serial=SERIAL,image=tx.IMAGE,package_sha256=tx.PACKAGE,readback_sha256=tx.WHOLE,
                installation_receipt=info['t_result_sha256'],installation=W.name,iq_captures=0,
                source_seconds=None,query_media=True,window_seconds=T_SECS,
                nominal_source_ms=[3000,3000],plan_sha256=info['plan_sha256'])


def window():
    info=ready()
    fresh()
    deploy.owners(W,'owners-before.log')
    start=W/'observe-attempt'
    start.mkdir(mode=0o700)
    o.once(start/'owner.json',dict(pid=os.getpid(),plan=info['plan_sha256']))
    exits=dict(ws63=None,fangge=None)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker=pool.submit(o.observe,W,info)
            try:
                deadline=time.monotonic()+20
                while not (o.outdir(W,'boot')/'armed').is_file():
                    if worker.done():
                        worker.result()
                        raise ValueError('G observer already ended')
                    need(time.monotonic()<deadline,'G listener not ready')
                    time.sleep(.03)
                gate_t(info)
                out=W/'observe'
                out.mkdir(mode=0o700)
                common.capture_session(out,expected_t(info)|dict(start_seen=False),lambda:gate_t(info),common.marker)
                exits['ws63']=0
            finally:
                worker.result()
                exits['fangge']=0
    finally:
        o.once(W/'observe-exits.json',exits)
        deploy.owners(W,'owners-after.log')
    return dict(**exits,plan=info['plan_sha256'],normal_release=None)


def paired():
    """Check paired evidence before the final AP0 sample. Failure is not permission to reboot."""
    info=ready()
    fields(o.get(W/'observe-exits.json'),ws63=0,fangge=0)
    need(read(W/'owners-before.log')==read(W/'owners-after.log'),'G or T changed')
    ot=W/'observe'
    state=o.get(ot/'result.json')
    data=read(ot/f'{SERIAL}.uart.bin')
    fields(state,**expected_t(info),boot_count=1,start_seen=True,uart_sha256=tx.sha(data))
    offset=common.checked_boundaries(ot,state,data)
    proof=o.window_witness(W,info,data,offset)
    start=o.get(o.outdir(W,'boot')/'mode-g-start.json')
    need(time.monotonic_ns()>=start['g_start_monotonic_ns']+G_SECS*10**9 and
         time.time_ns()>=start['g_start_unix_ns']+G_SECS*10**9,'early terminal read')
    return info|proof,data[offset:]


def retired():
    info,raw=paired()
    need(q.quiet_t(raw) is True,'T did not retire normally, require separate fault evidence')
    return o.snapshot(W,'retired',info|dict(t_quiet='connected_then_disconnected'))


def review():
    info,raw=paired()
    need(q.quiet_t(raw) is True,'normal T receipt missing')
    row,data=r.extract(W,'retired',info|dict(t_quiet='connected_then_disconnected'))
    fields(row,confirmed=True,g_parent_down=True)
    return result.compare(data.__getitem__,raw)


def run(action):
    need(Path.cwd()==o.ROOT and HERE==o.PEER/'rq01_window.py' and Path(__file__).absolute()==HERE and
         sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize,'operator context')
    if action in ('static','check','ready','review'):
        return dict(static=static,check=check,ready=ready,review=review)[action]()
    need(action in ('freeze','install-g','idle','window','retired'),'unknown RQ01 step')
    with (o.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if action=='freeze':
            return freeze()
        d.owner_guard()
        if action=='install-g':
            return deploy.install(before_g()['plan_sha256'],before_g)
        if action=='idle':
            fresh()
            o.absent(W,'hi3372-boot-records')
            return o.snapshot(W,'idle',installed())
        return window() if action=='window' else retired()


if __name__=='__main__':
    need(len(sys.argv)==2,'choose one RQ01 step')
    os.umask(0o077)
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
