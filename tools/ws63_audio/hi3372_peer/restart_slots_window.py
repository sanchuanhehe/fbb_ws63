"""RS01 only. One guarded G install and one paired restart window. No replay or automatic recovery."""
import fcntl
import json
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve()
sys.path.insert(0,str(HERE.parent))
import rq01_window as old
import restart_slots_t as target
import restart_slots_observe as r
from restart_slots_observe import W, INSTALL, deploy, o, g, release, fields, need, read, sha
from same_member_window import d, tx, t, q, SERIAL, T_SECS, G_SECS, canonical

SETUP=o.ART/'hi3372-restart-slots-setup-20261228'
ARM=SETUP/'armed.sha256'
TCL=W/'operator.tcl'
PLAN=W/'plan.json'
WINDOW='110ebfc446346c40593f9d5d0c0da92c88c574675d14afc7359f1f4ca05f90a8'
PROFILE='13ab502b753cda98a71003f68f510d74a3df23448225daffc5fa13fa2ac57af5'
BOUND='f42ff375f46190912e68cbde6cc932d3d45914b88362a86fa8c571522e403218'
BASE='first_unseen_start_plus_one_minus_anchor'


def draft():
    """Report the computed identities only. Never enroll them automatically."""
    r._scope(W)
    need(W==target.TRIAL==deploy.W and INSTALL==deploy.INSTALL and r.spec().tcl==TCL and
         SERIAL==t.SERIAL=='23121309' and release.START==0x2d000 and release.SIZE==297*4096 and
         release.START+release.SIZE==0x156000,'wrong restart-slots fixture')
    return dict(t_plan_sha256=target.binding(),tcl_sha256=tx.sha(r.program()))


def static():
    release._pin(BOUND)
    release._pin(PROFILE)
    fields(draft(),t_plan_sha256=BOUND,tcl_sha256=PROFILE)
    for file,h in o.PINS.items():
        need(sha(file)==h,'changed debug dependency '+str(file))
    release.arguments(deploy.PACK,'install')
    m=o.get(r.BUILD/'manifest.json')
    fields(m,connect_309=True,target_309_address_sdk_order='026300000309',native_controller_group_309=True,
           native_open_control_309=True,host_sdu=True,native_controller_group_opcode='0x2811')
    fields(m['native_host_paths'],owner='member',directions=[0,1],path_id=0)
    fields(m['tx_first_order'],version=1,bytes=76,a4_entries=2,member_returns=1)
    fields(m['rx_lead'],lead_us=400000,source_frames=300)
    fields(m['media_restart'],version=2,handoff_bytes=400,tx_psn_base=[0,None])
    fields(m['restart_queue'],version=1,bytes=648,accepted=[1,9],min_slack_us=2000)
    fields(m['restart_slots'],version=1,bytes=64,window=2,psn_base='runtime',sectors=297)
    fields(m['tx_dispatch'],version=2,bytes=336,link_sha256=release.AUDIT)
    refs=r.references()
    need(set(refs)=={'acpu','bt'} and all(len(x)==72 for x in refs.values()),'G code references')
    return deploy.fixed()


def contract():
    bound=static()
    verified=target.verified_install()
    fields(verified,trial=W.name,serial=SERIAL,elf=tx.ELF,plan_sha256=BOUND,t_flash_sha256=tx.WHOLE,
           t_signed_sha256=tx.IMAGE,t_result_sha256=sha(W/'readback309/result.json'),
           complete_readback=True,installs=0,ap1_reads=1,resets=0,fresh_boot_required=True,
           prior_t_quiet='fault_parked_not_reusable',prior_normal_release=False,same_boot_reuse=False)
    fields(verified['prior_boot'],confirmed=True,stop_callback=True,removal_callback=True,connection_seen=False,
           authentication_events=0,primary_requests=0)
    need(verified['prior_ap1']!=verified['t_result_sha256'],'historical T receipt')
    return dict(trial=W.name,operator=sha(HERE),g_entry_sha256=sha(o.SELF),tcl_sha256=PROFILE,
                serial=g.PROBE,role_order='FangGe G / WS63 23121309 T',**bound,
                hi3372_elf_sha256=release.ELF,hi3372_signed_sha256=release.SIGNED,
                controller_sha256=r.CONTROLLER,flash_range=[0x2d000,0x156000],g_package=release.INSTALL,
                g_restore=release.RESTORE,ws63_serial=SERIAL,ws63_address='026300000309',
                ws63_source=tx.SOURCE,ws63_package=tx.PACKAGE,ws63_elf=tx.ELF,t_plan_sha256=BOUND,
                t_signed_sha256=tx.IMAGE,t_flash_sha256=tx.WHOLE,t_result_sha256=verified['t_result_sha256'],
                prior_t_install=verified['prior_install'],prior_g_isolation=verified['prior_g_isolation'],
                t_installs=0,t_reset_required=True,t_read_scope=tx.READ_SCOPE,
                rounds=1,retry=0,iq_captures=0,opens=1,starts=2,stops=2,releases=1,
                pcm_bytes=320,nominal_frames=[300,300],source_ms=[3000,3000],interval_us=10000,
                tx_psn_base=[0,BASE],second_psn_base_range=[300,65235],ramp_offset=[0,4],
                receive_first_us=400000,pcm_receive_cache_ms=60,
                g_capture_seconds=G_SECS,t_capture_seconds=T_SECS,stock_bandwidth=1,
                method='vendor B0/B2',protection='required',delivery_min_per_mille=999,
                accepted_samples=[1,9],min_slack_us=2000,diagnostic_only=True,performance_eligible=False,
                require=['fresh boot, one authenticated member and dual paths, ordered stops and final release',
                         '300 source positions per window, second transport PSN B+i without rollover',
                         'independent directional callbacks, content, sink, gaps, cancel and all credits',
                         'no repeated run, no reuse without safe retirement, never infer TX from a credit'])


def seal():
    stock=release.g.STOCK
    files={HERE,PLAN,TCL,W/'t-plan.json',W/'installed.json',r.SOURCE,release.BUILD/'SHA256SUMS',
           release.BUILD/'second-audit.json',g.BMIC_CONTROLLER,release.g.LOADER,release.g.OWNERS,
           release.PRIOR/'SHA256SUMS',release.PRIOR/'flash3372/after.bin',stock,
           stock.with_name('preservation.json'),stock.with_name('acpu-120000.bin')}
    files.update(path/'SHA256SUMS' for path,_,_ in target.ARCHIVES)
    files.update(r.BUILD/k for k in ('application.bin','application.elf','application.map',
                                     'application_signed.bin','manifest.json','dispatch-link.json'))
    files.update((W/'readback309').iterdir())
    files.update(deploy.PACK.iterdir())
    files.update(o.PINS)
    files.update(d.PINS)
    files.update(t.HS/k for k in tx.old.prev.HS_PINS)
    files.update(o.PEER/name for name in (
        'restart_slots_t.py','restart_slots_observe.py','rs01_release.py','restart_slots_g.py',
        'restart_slots.py','restart_slots_result.py','retained_schedule.py','same_member_result.py',
        'member_queue.py','member_history.py','tx_handoff.py',
        'rq01_window.py','rq01_g.py','rq01_install.py','rq01_observe.py','rq01_release.py','rq01_result.py',
        'rq01_quiet.py','rq01_fault.py','rq01_g_terminal.py','retained_fault.py','member_exit.py',
        'media_stages_exit.py','fota.py','restart_queue.py','same_member_review.py','same_member_window.py',
        'same_member_g.py','same_member_install.py','query_restart.py','boot_ab.py','boot_ab_restore.py',
        'bmic_exit.py','media_observe.py','observe_309.py','observe_3372.py','member_window.py','bmic_window.py',
        'loader_boot.py','loader_upload.py','loader_download.py','flash_span.py','rom_handshake.py',
        'rom_loader.py','media_restart_evidence.py','tx_handoff_restart.py','deploy_309.py',
        'ac2_evidence.py','ac2_window.py','media_ac2.py','fangge-acpu-releases.json'))
    files.update(o.TOOLS/k for k in ('control_campaign.py','hardware_session.py','coupler_rf.py','runtime_image.py'))
    return ''.join(f'{sha(p)}  {p}\n' for p in sorted(files)).encode()


def check():
    need(read(ARM)==seal(),'changed RS01 participants')
    need(read(TCL)==r.program() and read(PLAN)==canonical(contract()),'changed RS01 contract')
    return dict(o.get(PLAN),plan_sha256=sha(PLAN),armed_sha256=sha(ARM))


# Keep the reviewed one-use coordinator intact. Only its frozen inputs, receiver,
# G deployment and verification functions change. Never select RQ01 review logic.
lane=release._profile(old,WINDOW,('fresh','before_g','freeze','installed','ready','gate_t',
                                 'expected_t','window','paired','retired'),
                      W=W,INSTALL=INSTALL,SETUP=SETUP,ARM=ARM,TCL=TCL,PLAN=PLAN,HERE=HERE,
                      r=r,deploy=deploy,target=target,release=release,PROFILE=PROFILE,BOUND=BOUND,
                      check=check,contract=contract,seal=seal)
before_g,ready,paired=lane.before_g,lane.ready,lane.paired


def review():
    """Bind the actual RS01 record before any second-window transport projection."""
    import restart_slots
    info,raw=paired()
    need(q.quiet_t(raw) is True,'no normal T retirement')
    row,data=r.extract(W,'retired',info|dict(t_quiet='connected_then_disconnected'))
    fields(row,confirmed=True,g_parent_down=True)
    return dict(trial=W.name,plan_sha256=info['plan_sha256'],t_slice_sha256=tx.sha(raw),
                objects=len(data),receipt_sha256=sha(o.outdir(W,'retired')/'result.json'),
                restart_slots=r.slots(data[r.RECORD]),result=restart_slots.observe(data.__getitem__,raw),
                normal_release=None,media_pass=None,same_boot_reuse=False)


def run(action):
    need(Path.cwd()==o.ROOT and HERE==o.PEER/'restart_slots_window.py' and Path(__file__).absolute()==HERE
         and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize,'operator context')
    offline={'draft':draft,'static':static,'check':check,'before-g':before_g,
             'installed':lane.installed,'ready':ready,'review':review}
    if action in offline:
        return offline[action]()
    need(action in ('freeze','install-g','idle','window','retired'),'unknown RS01 step')
    with (o.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if action=='freeze':
            need({p.name for p in W.iterdir()}=={'t-plan.json','installed.json','readback309'},
                 'wrong T witness or trial already attempted')
            return lane.freeze()
        d.owner_guard()
        if action=='install-g':
            return deploy.install(before_g()['plan_sha256'],before_g)
        if action=='idle':
            lane.fresh()
            o.absent(W,'hi3372-boot-records')
            return o.snapshot(W,'idle',lane.installed())
        return lane.window() if action=='window' else lane.retired()


if __name__=='__main__':
    need(len(sys.argv)==2,'choose one RS01 step')
    os.umask(0o077)
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
