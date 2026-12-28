"""One read of the installed 309 image. Only readback opens the AP1 probe.

No flash, reset, UART, G action or old member reuse. The paired collector
must still hold its own lease and establish a new reset and UART boundary.
"""
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from types import SimpleNamespace

SELF = Path(__file__).resolve()
sys.path.insert(0,str(SELF.parent))
import rq01_install as old
import rq01_quiet as q
from rq01_install import ART, ROOT, SERIAL, BUILD, STEPS, canonical, check, d, read, sha, shared
from boot_ab import once

TRIAL = ART/'hi3372-restart-slots-20261228'
PRIOR = ART/'hi3372-restart-queue-20261228'
REPLAY = ART/'hi3372-restart-queue-retirement-20261228'
READ = 'readback309'
ARCHIVES = (
    (PRIOR,'3f9269805f81f6fe27c78da0b04ddcd82f419549a24272df21e2b894a902b6e4',164),
    (q.OUT,'1ba2d26573b80ccffd3c688ebd86830bcd268aa0a0579e0e573c2e61ab28af7d',59),
    (REPLAY,'f7b9c1490f90186bc3e4ddb5106baace078e20004ff70cd4a8ddffa4c35c0267',7),
    (q.RESULT,'bc94ab360ebf6e42c991a733ab2f7291bdff43280a1b462c57eb7163a037fcbd',11),
    (q.w.SETUP,'cbf6d3407fbb7fa3139c43fa2eb19d3e3d1a1f70cbcfc2c88e28930063f223c5',27),
)


def get(path):
    return json.loads(read(path))


def _prior_install():
    # Use the sealed historical T plan. Do not rebuild it with the next G coordinator.
    meta = get(PRIOR/'t-plan.json')
    read(old.SELF,meta['operator'])
    for name in ('same_member_install.py','same_member_window.py','query_restart.py','boot_ab.py'):
        read(d.HERE/name,meta['operators'][name])
    check(shared.old.verify_timing_operators()==meta['transfer'],'different 309 tools')
    armed = dict(line.split('  ',1)[::-1] for line in read(q.w.ARM,q.fault.PINS[q.w.ARM]).decode().splitlines())
    read(d.TOOLS/'control_campaign.py',armed[str(d.TOOLS/'control_campaign.py')])
    _,image = shared.images()
    ap = shared.Readback(PRIOR,'RETAIN',shared.SPAN,old.BEFORE,shared.WHOLE,shared.TOTAL,old.BEFORE)
    p = SimpleNamespace(TRIAL=PRIOR,BUILD=BUILD,plan=meta,ap=ap,after=image,
                        before=read(PRIOR/'preimage309/application.bin',old.BEFORE))
    prior = old.verified(p,old.binding(p))
    check(canonical(prior)==read(PRIOR/'installed.json') and image==read(PRIOR/READ/'application.bin'),
          'different retained install')
    d.match(prior,serial=SERIAL,complete_readback=True,t_flash_sha256=shared.WHOLE,
            guard_sha256=old.GUARD,t_signed_sha256=shared.IMAGE,elf=shared.ELF,package=shared.PACKAGE)
    return prior


def _prior_exit(prior):
    proof = get(REPLAY/'draft.json')
    read(q.HERE,proof['entry_sha256'])
    for name,digest in q.FROZEN.items():
        read(d.HERE/name,digest)
    read(Path(q.fault.parked.__file__),q.fault.PINS[Path(q.fault.parked.__file__)])
    state = q._check(proof,True)
    check(state==get(REPLAY/'check.json')==get(REPLAY/'read.json'),'different parked G read')
    d.match(state,trial=PRIOR.name,plan_sha256=sha(read(PRIOR/'plan.json')),objects=49,code_witnesses=2,
            g_parent_down=True,g_group_phase=8,host_gone=True,member_credit_at_tail=16,stable_terminal=True,
            cpu_returned=True,probe_exit=0,quarantine=True,normal_release=False,same_boot_reuse=False)
    out = PRIOR/'observe'
    capture = read(out/(SERIAL+'.uart.bin'))
    t = get(out/'result.json')
    d.match(t,serial=SERIAL,installation=PRIOR.name,installation_receipt=prior['t_result_sha256'],
            plan_sha256=state['plan_sha256'],image=shared.IMAGE,package_sha256=shared.PACKAGE,
            readback_sha256=shared.WHOLE,boot_count=1,start_seen=True,window_seconds=42,uart_sha256=sha(capture))
    raw = capture[old.window.checked_boundaries(out,t,capture):]
    old.window.marker(raw[:raw.index(d.t.ANNOUNCE)])
    d.match(get(PRIOR/'observe-exits.json'),ws63=0,fangge=0)
    check(read(PRIOR/'owners-before.log')==read(PRIOR/'owners-after.log') and
          sha(raw)==state['t_slice'],'different old UART boundary or owners')
    parked = q.fault.parked.review_fault_parked(raw)
    joint = json.loads(read(q.RESULT/'joint.json',state['joint_sha256']))
    d.match(joint,receipt=state['prior_receipt_sha256'],fault=parked,failed_window=True,
            normal_release=False,reusable=False,media_pass=False)
    d.match(parked,t_quiet='fault_parked_not_reusable',reusable=False,normal_release=False)
    g = q.terminal.review_g(joint['records'],raw,lambda key:read(q.BASE/(key+'.bin')))
    d.match(g['removal'],phase=8,host_gone=True,fault_remove_receipts=True)
    d.match(g['credit']['samples'][-1],pending=0,credit=16,returns=g['credit']['accepted'])
    return state


def plan():
    check(PRIOR==old.TRIAL==q.W and TRIAL.name=='hi3372-restart-slots-20261228' and
          TRIAL.resolve()==TRIAL and SERIAL==d.SERIAL==d.t.SERIAL=='23121309'
          and shared.READ_SCOPE==[0x230000,0x3ca000] and shared.SPAN==0x199000 and shared.TOTAL==0x19a000,
          'wrong retained 309 target')
    for root,digest,count in ARCHIVES:
        q.archive._inventory(root,digest,count)
    prior = _prior_install()
    state = _prior_exit(prior)
    return dict(trial=TRIAL.name,profile='RESTART_SLOTS_READ_ONLY',serial=SERIAL,operator=sha(read(SELF)),
                prior_trial=PRIOR.name,prior_seals={p.name:h for p,h,_ in ARCHIVES},
                prior_plan=state['plan_sha256'],prior_install=sha(read(PRIOR/'installed.json')),
                prior_ap1=prior['t_result_sha256'],prior_boot=prior['boot'],prior_t_slice=state['t_slice'],
                prior_t_quiet=state['t_quiet'],prior_g_isolation=sha(read(q.OUT/'isolation.json')),
                prior_normal_release=False,same_boot_reuse=False,fresh_boot_required=True,
                build=BUILD.name,manifest=shared.MANIFEST,source=shared.SOURCE,elf=shared.ELF,
                signed=shared.IMAGE,package=shared.PACKAGE,read_scope=shared.READ_SCOPE,
                application_scope=shared.SCOPE,application=shared.AFTER,expected_readback=shared.WHOLE,
                length=shared.LENGTH,pad=shared.SPAN-shared.LENGTH,guard_sha256=old.GUARD,
                unchanged_tail=4096,ap1_reads=1,installs=0,resets=0,retries=0,media_session=False)


def binding(p=None):
    data = canonical(p if p is not None else plan())
    check(data==read(TRIAL/'t-plan.json'),'changed T plan')
    return sha(data)


def _target():
    # The entire previous readback must match, including the final untouched page.
    return shared.Readback(TRIAL,'RETAIN',shared.SPAN,shared.WHOLE,shared.WHOLE,shared.TOTAL,shared.WHOLE)


def _batch(bound,nonce):
    check(all(nonce!=get(PRIOR/step/'result.json')['nonce'] for step in STEPS),'replayed marker')
    return shared.ap1_spec(READ,bound,nonce,target=_target())


def _verify(p,bound):
    out = TRIAL/READ
    check({x.name for x in out.iterdir()}=={'readback.cfg','command.json','application.bin',
                                            'openocd.log','result.json'},'unexpected AP1 files')
    row = get(out/'result.json')
    nonce = row['nonce']
    tag,cmd,cfg = _batch(bound,nonce)
    check(cmd==get(out/'command.json') and cfg==read(out/'readback.cfg'),'wrong AP1 command')
    data = read(out/'application.bin')
    log = read(out/'openocd.log')
    expected = read(PRIOR/READ/'application.bin',shared.WHOLE)
    result = shared.proof(READ,bound,nonce,expected,data,log,0,target=_target())
    check(canonical(result)==canonical(row),'changed AP1 receipt')
    # command_check(readback309) is for replacements and expects a DIFFERENT previous prefix.
    d.match(result,serial=SERIAL,scope=shared.READ_SCOPE,bytes_read=shared.TOTAL,observed_running=True,
            previous_verified_prefix=True,whole_range_matches=True,guard_page_matches=True,
            guard_page=old.GUARD,sha256_read=shared.WHOLE,application_sha256=shared.AFTER)
    trace = [s for s in log.decode(errors='replace').splitlines() if
             s.startswith(('CODE_','dumped ','Dump image','RETAIN_','Error:','Error :','shutdown command'))]
    check(len(trace)==6 and re.fullmatch(r'dumped 1679360 bytes in \d+(?:\.\d+)?s .*',trace[1]) and
          trace==['CODE_BEGIN=running',trace[1],'Dump image success!',tag,'CODE_END=running',
                  'shutdown command invoked'],'wrong AP1 order, count or status')
    return dict(**p,complete_readback=True,plan_sha256=bound,t_result_sha256=sha(read(out/'result.json')),
                t_signed_sha256=shared.IMAGE,t_flash_sha256=shared.WHOLE)


def verified_install():
    p = plan()
    d.absent(*(TRIAL/name for name in ('flash309','boot309','preimage309','confirm309')))
    result = _verify(p,binding(p))
    check(read(TRIAL/'installed.json')==canonical(result),'different installation witness')
    return result


def _preflight():
    check({p.name for p in TRIAL.iterdir()}=={'t-plan.json'},'T step attempted or foreign files')


def _owners():
    guard = d.CDC/'check-owners.sh'
    read(guard,d.PINS[guard])
    line = subprocess.check_output(['bash',str(guard)])
    sys.stderr.buffer.write(line)
    return line


def _read_once(p,bound):
    _preflight()
    out = TRIAL/READ
    nonce = secrets.token_hex(16)
    tag,cmd,cfg = _batch(bound,nonce)
    owner = _owners()
    out.mkdir(mode=0o700)
    actual = d.t.ap1_read_command(SERIAL,{'application':(0x230000,0x19a000)},out,read_commands=('echo '+tag,))
    check((cmd,cfg)==(actual,read(out/'readback.cfg')),'unapproved AP1 batch')
    once(out/'command.json',cmd)
    try:
        with (out/'openocd.log').open('xb') as log:
            rc = subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=240).returncode
    finally:
        check(_owners()==owner,'changed owners during AP1')
    raw = read(out/'application.bin') if (out/'application.bin').is_file() else b''
    once(out/'result.json',shared.proof(READ,bound,nonce,read(PRIOR/READ/'application.bin',shared.WHOLE),
                                       raw,read(out/'openocd.log'),rc,target=_target()))
    check(rc==0 and binding()==bound and {f.name for f in TRIAL.iterdir()}=={'t-plan.json',READ},
          'failed AP1 or changed T plan')
    result = _verify(p,bound)
    once(TRIAL/'installed.json',result)
    return result


def run(action):
    if action=='plan':
        return plan()
    if action=='check':
        return verified_install()
    check(action in ('freeze','readback') and sys.flags.isolated and sys.dont_write_bytecode and
          not sys.flags.optimize and Path.cwd()==ROOT and SELF==d.HERE/'restart_slots_t.py' and
          Path(__file__).absolute()==SELF and TRIAL==ART/'hi3372-restart-slots-20261228' and
          TRIAL.resolve()==TRIAL,'wrong restart-slots T context')
    with (d.HERE/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p = plan()
        if action=='freeze':
            TRIAL.mkdir(mode=0o700)
            once(TRIAL/'t-plan.json',p)
            return dict(plan_sha256=binding(p),plan=p)
        return _read_once(p,binding(p))


if __name__=='__main__':
    check(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'use -IB with one action')
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(run(sys.argv[1])))
