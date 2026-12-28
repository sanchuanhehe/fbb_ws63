"""TURN only. Installed G and T, one quiet G boot and one paired acquisition. No retry or flash."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import turn_install as target
import turn_archive
import turn_observe as r
from turn_observe import W, o, media, deploy, release, g, PROFILE, fields, need, read, sha
import restart_slots_window as prev
from same_member_window import d, q, SERIAL, G_SECS, canonical
from member_exit import _inventory

SETUP = media.ART/'hi3372-turn-setup-20261228'
ARM = SETUP/'armed.sha256'
TCL, PLAN = r.spec().tcl, W/'plan.json'
# Separate, reviewed installation plan. No command-line override.
BOUND = '7527730a2528eb69600f9d7cb112c5fa9d40826c325bcd5f99de0523f7a9d22e'
T_SECS = 52  # RS01 42 s plus drain margin. 23 KiB at 115200 8N1 takes >=2.044 s.
OLD_PLAN = '05204e3380b35c55bec6fa02b964117234844c93c387a33bf115964d1c1eb721'
OLD_ARM = '471cb425060946407f9f1da3fd54566035a6a54b5ab802ad16bc133642f09fac'
OLD_SEAL = 'e3883d0b7e0d9a4946ae98da5d738e14e1aacbecf59e9426d63da81350bab7fb'
ARCHIVES = (
    (prev.W, OLD_SEAL, 148),
    (prev.SETUP, 'a0563d1aa883bce2c118c69cfa3dd5ea488df5e2e912571d7cd63b33d5904446', 34),
    (prev.INSTALL, 'eaa42d011c67353cac88e4d3361f57b8f3be5b0cd324386a6990d5f1d6e446ee', 32),
    (media.ART/'hi3372-restart-slots-result-20261228',
     '0e674bdda5319380d2892f0fe690fa82cd8095143d7da21bbe09a1ff235e2939', 13))
INSTALLED = {'t-plan.json','preimage309','confirm309','rollback309','flash309','boot309',
             'readback309','installed.json'}
FROZEN = INSTALLED | {'plan.json','operator.tcl'}


def _retired(review, ledger):
    """Retirement is a precondition for a new boot, never a pass for the earlier PCM."""
    fields(review, trial=prev.W.name, plan_sha256=OLD_PLAN, objects=50, same_boot_reuse=False,
           receipt_sha256=sha(prev.W/'observed-3372/result.json'))
    j = review['result']['joint']
    fields(ledger, lifecycle=j['lifecycle'], g_credit=j['g']['transport']['media_completions'],
           t_credit=j['t']['ledger']['tx'])
    turn_archive.lifecycle(ledger)
    fields(j['g']['checks'], ordered=True, resources_complete=True, transport_complete=True)
    fields(j['g']['credit_tail'], consistent=True, conflict=0, down_count=1)
    fields(j['g']['credit_tail']['samples']['after'], pending=0, credit=16, returns=600)
    fields(ledger['g_credit'], conflict=0, accepted_minus_applied=0)
    fields(j['t'], complete=True, quiet=True, exit_error=None)
    fields(j['t']['ledger']['custody'], active_bindings=0, borrowed=0, used=0, quarantined=0)
    fields(j['t']['ledger']['public'], used=0)
    for direction in ('rx_drain','tx_drain'):
        fields(j['t']['ledger'][direction], held=0, started=2, ended=2)
    for n,win in enumerate(j['g']['windows'], 1):
        fields(win, number=n)
        fields(win['checks'], balanced=True, stop=True, phases=True, same_owner=True)
    need(len(j['g']['windows']) == 2, 'missing original STOP')


def prior():
    for path,digest,n in ARCHIVES:
        _inventory(path,digest,n)
    review = o.get(prev.SETUP/'rs-review.json')
    _retired(review, o.get(ARCHIVES[-1][0]/'receipt.json'))
    receipt = deploy.receipt(OLD_PLAN)
    fields(o.get(prev.W/'observed-3372/result.json'),**receipt, plan_sha256=OLD_PLAN,
           snapshot_verified=True, confirmed=True, snapshot_exit=0, g_parent_down=True,
           g_phase='disconnected', same_boot_reuse=False, t_quiet='connected_then_disconnected')
    return dict(prior_trial=prev.W.name, prior_sha256=OLD_SEAL, prior_plan=OLD_PLAN,
                prior_g_receipt=review['receipt_sha256'], prior_install_sha256=receipt['events_sha256'],
                prior_normal_release=True, prior_g_pending=0, prior_t_inflight=0)


def draft():
    r._scope(W)
    need(W == target.TRIAL and SERIAL == target.SERIAL == '23121309' and target.INSTALL_FILES == INSTALLED and
         target.BUILD == media.ART/'build-fangge-media-309-turn-20261228' and
         target.READ_SCOPE == [0x230000,0x3cb000] and target.SCOPE == [0x230000,0x3ca000] and
         SETUP.resolve() == SETUP and G_SECS == 30 and T_SECS == 52, 'wrong TURN fixture')
    return dict(t_plan_sha256=target.binding(), tcl_sha256=release.sha(r.program()),
                isolate_sha256=release.sha(r.isolation()))


def static():
    release._pin(BOUND)
    fields(draft(), t_plan_sha256=BOUND, tcl_sha256=PROFILE, isolate_sha256=r.ISOLATE)
    for path,h in media.PINS.items():
        need(sha(path)==h,'changed debug dependency '+str(path))
    m = json.loads(release.read(target.BUILD/'manifest.json', target.MANIFEST))
    fields(m, query_media=True, query_native_auth=True, query_native_open=True, vendor_turn_version=1,
           vendor_rxpd_window_version=1, vendor_rx_guard_version=1, vendor_tx_retire_version=2,
           query_retire_track_version=2, query_restart_version=1, query_restart_frames=[300,300],
           query_restart_ramp_offsets=[0,4])
    return prior()


def _installation(row):
    fields(row, trial=W.name, serial=SERIAL, plan_sha256=BOUND, elf=target.ELF, package=target.PACKAGE,
           prior_plan=OLD_PLAN, prior_normal_release=True, prior_t_quiet='connected_then_disconnected',
           fresh_boot_required=True, same_boot_reuse=False, retries=0, iq_captures=0, media_session=False,
           vendor_turn_version=1, pre_reads=2, ap1_reads=3, fangge_actions=0,
           build=target.BUILD.name, source=target.SOURCE, signed=target.IMAGE, manifest=target.MANIFEST,
           expected_readback=target.WHOLE, length=target.LENGTH, application=target.AFTER,
           t_signed_sha256=target.IMAGE, t_flash_sha256=target.WHOLE, read_scope=target.READ_SCOPE,
           application_scope=target.SCOPE, complete_readback=True, installs=1,
           t_result_sha256=sha(W/'readback309/result.json'))
    fields(row['boot'], serial=SERIAL, confirmed=True, stop_callback=True, removal_callback=True,
           connection_seen=False, parent_timeout_stage=14, pairing_events=0, authentication_events=0,
           primary_requests=0, uart_sha256=sha(W/'boot309'/f'{SERIAL}.uart.bin'))


def contract():
    proof = static()
    installed = target.verified_install()
    _installation(installed)
    p = json.loads(release.read(prev.PLAN,OLD_PLAN))
    fields(p, trial=prev.W.name, serial=g.PROBE, rounds=1, retry=0, iq_captures=0, opens=1, starts=2,
           stops=2, releases=1, pcm_bytes=320, nominal_frames=[300,300], source_ms=[3000,3000],
           interval_us=10000, receive_first_us=400000, protection='required', diagnostic_only=True,
           performance_eligible=False, t_capture_seconds=42, g_capture_seconds=G_SECS, **deploy.fixed())
    del p['prior_t_install'],p['prior_g_isolation']
    p.update(trial=W.name, operator=sha(HERE), tcl_sha256=PROFILE, **proof, g_installs=0,
             turn_observer_sha256=sha(Path(r.__file__)),
             g_idle_restarts=1, g_marker_restarts=1, isolate_sha256=r.ISOLATE, same_boot_reuse=False,
             vendor_turn_version=1, t_plan_sha256=BOUND, t_installs=1, t_read_scope=target.READ_SCOPE,
             ws63_source=target.SOURCE, ws63_package=target.PACKAGE, ws63_elf=target.ELF,
             t_signed_sha256=target.IMAGE, t_result_sha256=installed['t_result_sha256'],
             t_flash_sha256=target.WHOLE, t_install_sha256=sha(W/'installed.json'),
             t_capture_seconds=T_SECS, t_drain_extra_seconds=10, captures_include_iq=False)
    return p


def seal():
    # Preserve *every* RS01 participant with its actual archived hash, including the SDK/debug tools.
    files = set()
    for line in release.read(prev.ARM, OLD_ARM).decode().splitlines():
        digest,name = line.split('  ',1)
        path = Path(name)
        need(sha(path) == digest, 'changed prior participant '+name)
        files.add(path)
    files.update((HERE, Path(r.__file__), Path(target.__file__), Path(turn_archive.__file__),
                  PLAN, TCL, prev.ARM, prev.INSTALL/'flash3372/after.bin'))
    files.update(target.evidence_files())
    files.update(media.PEER/name for name in target.TOOLS)
    files.update(media.PEER/name for name in ('query_rx_map.py','rq01_retirement.py',
                                            'restart_turn.py','restart_slots_ledger.py'))
    files.update(media.TOOLS/name for name in ('pcm_restart_evidence.py','pcm_session_evidence.py',
                 'tx_drain_evidence.py','rx_custody_evidence.py','stop_tail_evidence.py'))
    files.update(p/'SHA256SUMS' for p,_,_ in ARCHIVES)
    files.update(media.ART/k/'SHA256SUMS' for k in turn_archive.SEALS)
    files.update(target.BUILD/k for k in ('manifest.json','driver-command.json','query-responder-link-audit.json',
                 'rx-event-link-audit.json',
                 'ws63-audio.elf','ws63-audio-sign.bin','ws63-audio-app.fwpkg','loaderboot.bin'))
    return ''.join(f'{sha(p)}  {p}\n' for p in sorted(files)).encode()


def check():
    need(read(ARM)==seal(), 'changed TURN participants')
    need(read(TCL)==r.program() and read(PLAN)==canonical(contract()), 'changed TURN contract')
    return dict(o.get(PLAN), plan_sha256=sha(PLAN), armed_sha256=sha(ARM))


def _only(names):
    r._scope(W)
    need({p.name for p in W.iterdir()}==names and all(not p.is_symlink() for p in W.iterdir()),
         'unexpected TURN stage or previous attempt')


def freeze():
    _only(INSTALLED)
    need(SETUP.is_dir() and SETUP.resolve()==SETUP, 'missing or aliased TURN setup')
    o.absent(SETUP,'armed.sha256')
    plan = contract()
    with TCL.open('xb') as out:
        out.write(r.program())
    with PLAN.open('xb') as out:
        out.write(canonical(plan))
    proofs = [o.preflight(W,s) for s in ('idle','boot','retired')]
    with ARM.open('xb') as out:
        out.write(seal())
    return dict(**check(),preflight=proofs)


def _isolation(info):
    root = W/'g-isolate'
    need(root.resolve()==root and read(root/'restart.tcl')==r.isolation(), 'wrong quiet G restart')
    op = o.get(root/'operation.json')
    fields(op, plan_sha256=info['plan_sha256'], previous=OLD_SEAL, script_sha256=r.ISOLATE)
    row = o.get(root/'result.json')
    fields(row, plan_sha256=info['plan_sha256'], exit=0, operation=sha(root/'operation.json'),
           uart=sha(root/'uart.bin'), log=o.log_proof(root,'boot'))
    times = op['start_ns'], row['start_rx'], row['stop_rx']
    need(all(type(n) is int and n>0 for n in times) and
         times[0]<=times[1]<=times[2]-30_000_000_000, 'short isolated G boot')
    return dict(g_reset_sha256=sha(root/'result.json'), g_quiet_stop_ns=times[2])


def idle():
    """Same precondition and PMU sequence as stock.restart_idle_g, explicitly restricted to TURN."""
    _only(FROZEN)
    info = check()
    binding, script, root = info['plan_sha256'],r.isolation(),W/'g-isolate'
    d.owner_guard()
    g.require_free_retired_probe()
    root.mkdir(mode=0o700)
    with (root/'restart.tcl').open('xb') as f:
        f.write(script)
    o.once(root/'operation.json', dict(plan_sha256=binding, previous=OLD_SEAL,
           start_ns=time.monotonic_ns(), script_sha256=sha(root/'restart.tcl')))
    need(read(root/'restart.tcl')==script and sha(PLAN)==binding,'changed reset')
    with g.p2_port() as fd,(root/'console.log').open('xb') as log:
        raw = bytearray()
        g.collect(fd,raw,.3)
        need(not raw,'G no longer quiet')
        args = g.probe_command(root/'normal-restart.log',root/'restart.tcl')
        with subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,
                              env=o.environment(W,'boot')) as proc:
            start_rx=time.monotonic_ns()
            while time.monotonic_ns()-start_rx<30_000_000_000:
                g.collect(fd,raw,.05)
            code=proc.wait(timeout=5)
        with (root/'uart.bin').open('xb') as f:
            f.write(raw)
    g.require_free_retired_probe()
    need(code==0,'G reset unconfirmed')
    o.once(root/'result.json', dict(plan_sha256=binding, exit=code, operation=sha(root/'operation.json'),
           start_rx=start_rx, stop_rx=time.monotonic_ns(), uart=sha(root/'uart.bin'),
           log=o.log_proof(root,'boot')))
    return o.snapshot(W,'idle',info|_isolation(info))


def ready():
    info=check()
    info.update(_isolation(info))
    row,_ = r.extract(W,'idle',info)
    fields(row,confirmed=True)
    need(row['record_capture_ns']>info['g_quiet_stop_ns'], 'stale G idle')
    return info|dict(idle_sha256=sha(o.outdir(W,'idle')/'result.json'))


# Keep the original observer, one nRESET, announce lease, UART boundary checks, owners
# and both termination gates. Only the T collector clock gets the longer drain margin.
base = release._profile(prev.old, prev.WINDOW, ('fresh','gate_t','expected_t','paired'),
    W=W, o=o, r=r, release=release, PROFILE=PROFILE, tx=target, T_SECS=T_SECS, ready=ready)
READY = FROZEN | {'g-isolate','hi3372-boot-records'}
OBSERVED = READY | {'observe-attempt','owners-before.log','owners-after.log',
                    'observe','observed-3372','observe-exits.json'}


def paired():
    _only(OBSERVED)
    o.absent(W/'observe-attempt','failures.json')
    fields(o.get(W/'observe-attempt/owner.json'), plan=sha(PLAN))
    info,raw = base.paired()
    need(o.get(o.outdir(W,'boot')/'armed') > o.get(o.outdir(W,'idle')/'result.json')['record_capture_ns'],
         'wrong G boot order')
    return info,raw


def _paired_window():
    """Keep each observer's error even if the peer fails again during worker.result() or cleanup."""
    _only(READY)
    faults = []
    def watch(side, fn):
        def call(*args, **kw):
            try:
                return fn(*args, **kw)
            except BaseException as exc:
                if all(exc is not f[2] for f in faults):
                    faults.append((time.monotonic_ns(),side,exc))
                raise
        return call
    listen = SimpleNamespace(outdir=o.outdir, once=o.once, observe=watch('G',o.observe))
    common = prev.old.common
    capture = SimpleNamespace(marker=common.marker, capture_session=watch('T',common.capture_session))
    lane = release._profile(prev.old,prev.WINDOW,('window',), W=W, o=listen, deploy=deploy,
          common=capture, fresh=base.fresh, ready=ready, expected_t=base.expected_t,
          gate_t=watch('T gate',base.gate_t))
    try:
        return lane.window()
    except BaseException as last:
        if not faults:
            raise
        if all(last is not x[2] for x in faults):
            faults.append((time.monotonic_ns(),'coordinator',last))
        faults.sort(key=lambda x:x[0])
        o.once(W/'observe-attempt/failures.json',
               [dict(monotonic_ns=n,side=s,error=str(e),kind=type(e).__name__) for n,s,e in faults])
        first = faults[0][2]
        if first is last:
            raise
        raise first from last


retired = release._profile(prev.old,prev.WINDOW,('retired',), W=W, o=o, paired=paired).retired
review = release._profile(prev,'cbb9c4243c9b8df1da7000823c5e8cdb8357efd25b2c690f32c85799fa2b83a7',
                          ('review',), W=W, o=o, r=r, tx=target, paired=paired).review


def run(action):
    need(Path.cwd()==media.ROOT and HERE==media.PEER/'turn_window.py' and Path(__file__).absolute()==HERE
         and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize,'operator context')
    for mod in (r,target,turn_archive):
        need(Path(mod.__file__)==media.PEER/(mod.__name__+'.py'), 'unexpected TURN dependency')
    offline={'draft':draft,'static':static,'check':check,'ready':ready,'review':review}
    if action in offline:
        return offline[action]()
    need(action in ('freeze','idle','window','retired'),'unknown TURN step')
    with (media.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if action=='freeze':
            return freeze()
        d.owner_guard()
        return {'idle':idle,'window':_paired_window,'retired':retired}[action]()


if __name__=='__main__':
    need(len(sys.argv)==2,'choose one TURN step')
    os.umask(0o077)
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
