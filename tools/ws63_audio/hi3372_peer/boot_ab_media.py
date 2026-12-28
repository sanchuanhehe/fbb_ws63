"""Two named, independent normal 300-frame sessions, one of each startup type.

The install and the original fault are verified first. A B-side reboot cannot
be requested until A's actual media owners and instrument have retired.
"""
from concurrent.futures import ThreadPoolExecutor
import fcntl
from functools import lru_cache
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

SELF=Path(__file__).resolve()
sys.path[:0]=[str(SELF.parent),str(SELF.parents[1])]
if __name__=='__main__':
    sys.modules['boot_ab_media']=sys.modules[__name__]
import boot_ab as pair
from boot_ab import (A,B,TRIALS,BASE,PEER,SERIAL,ROOT,ART,arm,d,check,read,canonical,
                     once,get,recovery)
import media_observe as o
from media_observe import sha,fields,absent
import boot_ab_iq as iq
import same_member_window as common
import bmic_exit
import boot_ab_identity as identity

MEDIA=BASE/'observer.sha256'
EXEC_A=BASE/'media-a.executed.py'
EXEC_B=BASE/'observer-b.sha256'
SUPPLEMENT=BASE/'a-task-supplement.json'
A_OPERATOR='db86bd195f7ea48a18654511d1fcdecdf19336a0ebc8e6645b22c83288a12871'
A_MANIFEST='67cc7f920c9d279bebaf1938aba363d3e3b3b5f9638d4ac008efc28c0dd13744'
B_ORIGINAL='2760636d785223d9aa531f2513d79bddf9f7b4520263a52a993ee67b2e6347a8'
V9='d2475fca06f3e795b6a6a958bd35274f6230780ff5db1d235d3644d192fc2b2e'
TERMINAL='retirement.json'


def result_dir(t):
    return ART/f'hi3372-boot-{arm(t)}-result-20261228'


@lru_cache(maxsize=2)
def spec(t):
    # Do not spend the 500 ms announcement budget reading ELF files.
    p=pair.profile(t)
    return SimpleNamespace(build=p.BUILD,version=9,marker=p.ap.tag,name='boot-'+arm(t)+'-single-start',
        before=p.ap.before,full=p.ap.after,signed=p.plan['signed'],package=p.plan['package'],
        manifest=p.plan['manifest'],elf=p.plan['elf'],length=p.plan['length'],end=pair.SCOPE[1],
        tcl=t/'operator.tcl',setting=o.bmic.spec().setting)


def program(t):
    # Retain the signed member image's complete object list AND the active RF gate.
    base=read(o.bmic.OLD/'operator.tcl',o.bmic.TCL)
    check(t in TRIALS and base.count(o.bmic.OLD.name.encode())==1,'wrong G template')
    return base.replace(o.bmic.OLD.name.encode(),t.name.encode())


def template(t):
    # Inherit only semantics, never another generation's receipts or observer hashes.
    prev=json.loads(read(o.BMIC/'plan.json',V9))
    fields(prev,controller=o.g.HI3372_CONTROLLER_PIN,role_order='FangGe G / WS63 23121309 T',
           signed=recovery.SIGNED,elf=o.member.ELF,fangge_after=recovery.FULL,
           nominal_frames=300,interval_us=10000,pcm_bytes=320,pcm_receive_cache_ms=60,
           receive_first_us=400000,stock_bandwidth=1,rounds=1,retry=0,same_boot_reuse=False)
    p={k:v for k,v in prev.items() if not k.startswith(('ws63_','hi3372_','prior_'))
       and not k.endswith('_sha256')}
    c=pair.profile(t).plan
    plan=iq.profile()
    p.update(boot_arm=arm(t),sle_only_boot_version=c['sle_only_boot_version'],
        pair_sha256=sha(pair.ARMED),comparison_sha256=sha(pair.FROZEN),inherited_settings_sha256=V9,
        ws63_trial=t.name,ws63_deployment=t.name,ws63_source_revision=c['source'],ws63_reused=False,
        ws63_signed=c['signed'],ws63_package=c['package'],ws63_elf=c['elf'],ws63_preimage_sha256=c['preimage'],
        ws63_flash_range=c['application_scope'],ws63_verified_range=c['read_scope'],
        ws63_application_sha256=c['application'],readback_309_expected=c['expected_readback'],
        ws63_extension_backup=c['guard_sha256'],hi3372_trial=t.name,hi3372_reused=t==B,
        hi3372_original_deployment=str(recovery.INSTALL.relative_to(ART)),
        g_restore_sha256=recovery.RESTORE,g_entry_sha256=sha(o.SELF),
        t_entry_sha256=sha(common.SELF),observer_sha256=sha(EXEC_A if t==A else SELF),tcl_sha256=pair.sha(program(t)),
        media_t_deploy_sha256=sha(pair.HERE),normal_retirement_reader=sha(Path(bmic_exit.__file__)),
        member_profile_sha256=sha(Path(o.member.__file__)),iq_entry_sha256=sha(iq.HERE),
        iq_captures=1,rf_samples=iq.rf.DUAL_SAMPLES,iq=plan['iq'],dual_iq=plan['dual_iq'],
        passive_iq_auxiliary=iq.auxiliary(),dispatch_gate_us=2000,
        rf_gate='Same-buffer manual/manual, records and restoration mandatory. Limited bandwidth. No inferred send.',
        link_gate='Fresh protected member and both paths, no retry, separate retirement evidence.')
    return p


def observer_seal(*,original=False):
    extra=('boot_ab_media.py','boot_ab_iq.py','boot_ab_roster.py','media_observe.py','media_ac2.py',
           'same_member_window.py','bmic_exit.py','bmic_window.py','member_window.py','ac2_evidence.py',
           'boot_ab_events.py','duplex_events.py','rx_phase_transfer.py','tx_retire_track.py',
           'query_rx_map.py','tx_flush_first.py')
    paths={SELF,pair.ARMED,pair.FROZEN,o.BMIC/'plan.json',o.bmic.OLD/'operator.tcl',iq.pt.PROFILE,
           iq.pt.POWERED/'known_hosts-current',o.g.BMIC_CONTROLLER,Path(iq.fx.__file__),
           PEER.parent/'boot_task_309.py',PEER.parent/'coupler_fixed_levels.py'}
    paths.update(PEER/name for name in extra)
    paths.update(set(o.member.PINS)|set(o.PINS))
    if original:
        read(EXEC_A,A_OPERATOR)
    else:
        paths.update((identity.SELF,identity.ACORE,SUPPLEMENT,EXEC_A,MEDIA,BASE/'plan-b.json'))
    return ''.join(f'{sha(EXEC_A if original and path==SELF else path)}  {path}\n'
                   for path in sorted(paths)).encode()


def blueprint(t):
    return BASE/('plan-a.json' if t==A else 'plan-b-execution.json')


def operators(t):
    check(read(MEDIA,A_MANIFEST)==observer_seal(original=True),'changed original media participants')
    if t==B:
        check(read(EXEC_B)==observer_seal(),'changed B operator or task supplement')
        return EXEC_B
    return MEDIA


def verify(t):
    manifest=operators(t)
    check(read(t/'plan.json')==read(blueprint(t))==canonical(template(t)) and
          read(t/'operator.tcl')==program(t),'different media plan or G layout')
    iq.require_plan(t,sha(t/'plan.json'))
    o.static_check(t)
    check(len(o.layout(t))==48,'wrong object count')
    receipt=pair.verified_install(t,pair.binding())
    g=recovery.receipt()
    fields(g,flash_sha256=recovery.FULL,signed=recovery.SIGNED)
    return dict(trial=t.name,plan_sha256=sha(t/'plan.json'),g_entry_sha256=sha(o.SELF),
                tcl_sha256=sha(t/'operator.tcl'),hi3372_signed_sha256=g['signed'],
                hi3372_elf_sha256=o.member.ELF,controller_sha256=o.g.HI3372_CONTROLLER_PIN,
                serial=o.g.PROBE,flash_sha256=g['flash_sha256'],signed=g['signed'],
                prior_install_sha256=g['events_sha256'],armed_sha256=sha(manifest),pair_sha256=sha(pair.ARMED),
                **{k:receipt[k] for k in ('t_result_sha256','t_signed_sha256','t_flash_sha256')})


def prepare(t):
    absent(t,'operator.tcl','plan.json','hi3372-boot-records','g-isolate','observe','passive-transition')
    check(t==B,'A already closed')
    allow_b()
    check(read(blueprint(t))==canonical(template(t)),'wrong draft')
    with (t/'operator.tcl').open('xb') as f:
        f.write(program(t))
    once(t/'plan.json',template(t))
    return verify(t)


def before(t):
    o.no_abort(t)
    absent(t,'observe-attempt','observe','observed-3372','observe-exits.json','passive-transition')
    if t==A:
        d.absent(B)
    else:
        allow_b()


def idle(t):
    before(t)
    absent(t,'hi3372-boot-records','g-isolate')
    info=verify(t)
    d.owner_guard()
    if t==B:
        o.stock.restart_idle_g(o,t,o.stock.isolate_program(o,o.BMIC),info['plan_sha256'],sha(A/'SHA256SUMS'))
    else:
        # G already rebooted into the single-START image via the verified P2 loader.
        boot=get(recovery.INSTALL/'first-boot/result.json')
        check(time.monotonic_ns()>=boot['start_monotonic_ns']+30_000_000_000,'G discovery not complete')
    return o.snapshot(t,'idle',info)


def ready(t):
    info=verify(t)
    if t==B:
        folder=B/'g-isolate'
        check(read(folder/'restart.tcl')==o.stock.isolate_program(o,o.BMIC),'changed G reset script')
        op=get(folder/'operation.json')
        fields(op,plan_sha256=info['plan_sha256'],previous=sha(A/'SHA256SUMS'),script_sha256=sha(folder/'restart.tcl'))
        row=get(folder/'result.json')
        fields(row,plan_sha256=info['plan_sha256'],exit=0,operation=sha(folder/'operation.json'),
               uart=sha(folder/'uart.bin'),log=o.log_proof(folder,'boot'))
        check(0<op['start_ns']<=row['start_rx']<=row['stop_rx']-30_000_000_000,'unexpected restart time')
        info['g_reset_sha256']=sha(folder/'result.json')
    path=o.outdir(t,'idle')/'result.json'
    fields(get(path),stage='idle',confirmed=True,snapshot_exit=0,snapshot_verified=True,
           **{k:v for k,v in info.items() if k!='g_reset_sha256'},**o.raw_witness(t,'idle'))
    return info|dict(idle_sha256=sha(path))


def gate_t(t,info):
    o.no_abort(t)
    iq.require_armed(t)
    out=o.outdir(t,'boot')
    absent(out,'mode-g-start.json','window.json','result.json')
    mark=get(out/'armed')
    fields(get(out/'tcl-preflight.json'),window=t.name,stage='before-init',armed_ns=mark,
           flags=spec(t).name,signed=recovery.SIGNED,tcl_sha256=sha(spec(t).tcl),
           plan_sha256=info['plan_sha256'])
    check(type(mark) is int and 0<=time.monotonic_ns()-mark<35_000_000_000,'stale armed G')


def launch_t(t,info):
    gate_t(t,info)
    out=t/'observe'
    out.mkdir(mode=0o700)
    c=spec(t)
    state=dict(serial=SERIAL,image=c.signed,package_sha256=c.package,readback_sha256=c.full,
               installation_receipt=info['t_result_sha256'],installation=t.name,
               iq_captures=1,source_seconds=None,query_media=True,window_seconds=30,
               nominal_source_ms=3000,start_seen=False,plan_sha256=info['plan_sha256'])
    return common.capture_session(out,state,lambda:gate_t(t,info),o.bmic.marker)


def owners(t,name):
    with (t/name).open('xb') as f:
        subprocess.run(['bash',str(pair.G.OWNERS)],stdout=f,stderr=subprocess.STDOUT,check=True)


def await_file(path,worker,seconds):
    limit=time.monotonic()+seconds
    while not path.is_file():
        if worker.done():
            worker.result()
            raise ValueError('observer ended before arming')
        check(time.monotonic()<limit,'observer did not arm')
        time.sleep(.02)
    check(not worker.done(),'observer exited')


def window(t):
    before(t)
    info=ready(t)
    owners(t,'owners-before.log')
    attempt=t/'observe-attempt'
    attempt.mkdir(mode=0o700)
    once(attempt/'owner.json',dict(pid=os.getpid(),**info))
    exits=dict(ws63=None,fangge=None,rf=None)
    try:
        # One receiver starts first. It waits for the real live UART, never a journal.
        with ThreadPoolExecutor(max_workers=2) as pool:
            radio=pool.submit(iq.run,t,info['plan_sha256'],info)
            try:
                await_file(t/'passive-transition/armed.json',radio,120)
                iq.require_armed(t)
                obs=pool.submit(o.observe,t,info)
                try:
                    await_file(o.outdir(t,'boot')/'armed',obs,20)
                    launch_t(t,info)
                    exits['ws63']=0
                finally:
                    obs.result()
                    exits['fangge']=0
            finally:
                radio.result()
                exits['rf']=0
    finally:
        once(t/'observe-exits.json',exits)
        owners(t,'owners-after.log')
    return dict(**exits,plan_sha256=info['plan_sha256'],normal_release=None)


def traces(t):
    info=ready(t)
    o.no_abort(t)
    fields(get(t/'observe-exits.json'),ws63=0,fangge=0,rf=0)
    check(read(t/'owners-before.log')==read(t/'owners-after.log'),'device change')
    rf=iq.recorded(t)
    out=t/'observe'
    state=get(out/'result.json')
    c=spec(t)
    path=out/f'{SERIAL}.uart.bin'
    data=read(path)
    fields(state,serial=SERIAL,boot_count=1,start_seen=True,iq_captures=1,
           image=c.signed,package_sha256=c.package,readback_sha256=c.full,query_media=True,
           installation=t.name,installation_receipt=info['t_result_sha256'],plan_sha256=info['plan_sha256'],
           nominal_source_ms=3000,window_seconds=30,source_seconds=None,uart_sha256=sha(path))
    off=common.checked_boundaries(out,state,data)
    report=bmic_exit.normal_t(data[off:])
    proof=o.window_witness(t,info,data,off)
    trigger=get(t/'passive-transition/trigger.json')
    fields(trigger,connected=get(out/'label-status-boundaries.json')['connected'],
           announcement=get(out/'announce-request.json'))
    return info|proof|dict(t_quiet='connected_then_disconnected',t_normal=report,
                           rx_receipt=rf['result_sha256']),data[off:]


def retired(t):
    info,_=traces(t)
    d.owner_guard()
    return o.snapshot(t,'retired',info)


def terminal(t):
    """Owner and lifecycle gate only. Misses are failures, not leaks or reasons to reset."""
    import early_owner
    info,uart=traces(t)
    out=t/'observed-3372'
    proof=get(out/'result.json')
    fields(proof,**info,stage='retired',snapshot_verified=True,snapshot_exit=0,confirmed=True,
           **o.raw_witness(t,'retired'))
    check(proof['g_parent_down'],'G not disconnected')
    def fetch(name):
        return read(out/(name+'.bin'),proof[name+'_sha256'])
    layers=o.analyse(fetch,uart,ac2=True)
    layers.update(early_owner.observe_peer(fetch,uart,layers,layers))
    layers.update(trial=t.name,plan_sha256=info['plan_sha256'],window_verified=True,
                  t_receipt_sha256=info['t_window_sha256'],g_receipt_sha256=sha(out/'result.json'))
    fields(layers,normal_release=True,errors={})
    fields(layers['ws63_checks'],pools=True,generated=True,accepted=True)
    fields(layers['fangge_checks'],open_member=True,dual_path=True,same_member=True,
           suite_binding=True,suite_both_ac2=True,start_reply=True,reverse_start=True,
           stop=True,retired=True,credit_snapshot=True,member_credit=True)
    fields(layers['fangge'],balanced=True,retired=1,fault=0,initial_credit=16,stop_credit=16,final_credit=16)
    fields(layers['media_completions'],raw_total=300,paired=300,applied=300,clamped=0,delta_error=0)
    summary=dict(trial=t.name,plan_sha256=info['plan_sha256'],e310_restored=True,
                 t_result=info['t_window_sha256'],g_result=sha(out/'result.json'),
                 g_credit=16,t_credit=2,release=True,t_normal=info['t_normal'],
                 operator_sha256=sha(EXEC_B if t==B else MEDIA),media_pass=None)
    return summary,layers


def tasks(t,*,live):
    import boot_ab_roster as roster
    summary,layers=terminal(t)
    if live:
        absent(t,TERMINAL,'roster309','tasks.json')
        once(t/TERMINAL,summary)
        proof=roster.capture(t)
        once(t/'tasks.json',proof)
    check(read(t/TERMINAL)==canonical(summary) and read(t/'tasks.json')==canonical(roster.check(t)),
          'changed owner proof or task readback')
    r=get(t/'tasks.json')
    return summary|{k:r[k] for k in ('resumed','irq_matches','snapshot_matches','point_verified','checks','by_entry')}


def ledger(t):
    names=sorted(p for p in t.rglob('*') if p!=t/'SHA256SUMS' and p.is_file())
    check(names and all(p.resolve()==p and p.stat().st_nlink==1 for p in names),'shared evidence file')
    return ''.join(f'{sha(p)}  ./{p.relative_to(t)}\n' for p in names).encode()


def seal(t):
    r=tasks(t,live=False)
    check(r['resumed'],'probe not released')
    d.owner_guard()
    with (t/'SHA256SUMS').open('xb') as f:
        f.write(ledger(t))
    return r|dict(seal=sha(t/'SHA256SUMS'))


def retired_a():
    # Rebuild the original verdict, including its two specific failed checks.
    check(read(A/'SHA256SUMS')==ledger(A),'changed or incomplete A')
    report=tasks(A,live=False)
    fields(report,release=True,e310_restored=True,resumed=True,irq_matches=True,point_verified=False)
    extra=identity.review()
    fields(extra,post_stop_identity_verified=True)
    return report,extra


def amend():
    d.absent(B,EXEC_B,SUPPLEMENT,blueprint(B),BASE/'media-abort.json')
    _,extra=retired_a()
    plan=template(B)
    # Only the executable coordinator changes. Keep the pre-A B plan intact.
    check(read(BASE/'plan-b.json',B_ORIGINAL)==canonical(plan|dict(observer_sha256=A_OPERATOR)),
          'changed comparison settings')
    once(SUPPLEMENT,extra)
    once(blueprint(B),plan)
    with EXEC_B.open('xb') as out:
        out.write(observer_seal())
    return dict(plan=sha(blueprint(B)),supplement=sha(SUPPLEMENT),operator=sha(EXEC_B))


def allow_b():
    report,extra=retired_a()
    operators(B)
    check(read(SUPPLEMENT)==canonical(extra) and read(blueprint(B))==canonical(template(B)),
          'unbound A task identity or B plan')
    return report|dict(supplement=extra)


def run(action):
    check(sys.flags.isolated and sys.dont_write_bytecode and Path.cwd()==ROOT and
          SELF==PEER/'boot_ab_media.py','use python3 -IB at the repository root')
    if action=='amend':
        return amend()
    phase,name=action.split('-')
    check(name in ('a','b'),'unknown arm')
    t=TRIALS['ab'.index(name)]
    if t==A:
        check(phase in ('review','terminal'),'sealed A is read-only')
    return dict(prepare=prepare,idle=idle,ready=ready,window=window,retired=retired,
                terminal=lambda x:terminal(x)[0],roster=lambda x:tasks(x,live=True),
                review=lambda x:tasks(x,live=False),seal=seal)[phase](t)


if __name__=='__main__':
    os.umask(0o077)
    check(len(sys.argv)==2,'one stage required')
    with o.SELF.open('rb') as gate:
        fcntl.flock(gate,fcntl.LOCK_EX|fcntl.LOCK_NB)
        sys.stdout.buffer.write(canonical(run(sys.argv[1])))
