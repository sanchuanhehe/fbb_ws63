"""RQ01 T only. One fixed 309 install. A plan or receipt never starts a device.

The prior B retirement and the fresh dual AP1 preimage are separate barriers.
The two added pages are in the retained application. Keep its final guard intact.
"""
import fcntl
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

SELF = Path(__file__).resolve()
sys.path.insert(0,str(SELF.parent))
import boot_ab as ab
from boot_ab import ART, ROOT, SERIAL, STEPS, canonical, check, d, old, read, sha, shared
import bmic_exit
import same_member_window as window

TRIAL = ART/'hi3372-restart-queue-20261228'
BUILD = shared.BUILD
PROFILE = 'RQ01_RETAIN'
B_SEAL = '2bcc391c6babeeca4c21b780f40c33d2366506679d1d568b6663835cff4a2ed0'
B_PLAN = '1a44290ebff5806c2aee297b5042c13e0e94fc51e5808300207b14007a322529'
B_ARMED = '8c738ac89e49da6b33de5bb579b90086468d666eaa3ccd12ab25799da0aa6783'
BEFORE = '0248004429ba391509585204ff052eae86bafb72958d80115683794b9195607a'
GUARD = '05717ac0f1a3cbeff312a0079d5577a4333182abbb909ec6d31588f125588ee6'


def previous():
    """Replay B's selected receipts. No use of historical G operators as a live lease."""
    rows = read(ab.B/'SHA256SUMS',B_SEAL).decode().splitlines()
    pins = dict(line.split('  ./',1)[::-1] for line in rows)
    check(len(pins)==len(rows) and pins['plan.json']==B_PLAN,'B seal')
    def get(name):
        return json.loads(read(ab.B/name,pins[name]))
    read(ab.ARMED,B_ARMED)
    read(ab.FROZEN,'c65441fa742287abe88e71cc355ab29c55bb7c7e18024008bef8ff333e269db6')
    read(ab.HERE,'15dded5292f34c9afee39ffdc9edb30850b16e86db33b8779cfe1ebf83cc214f')
    read(shared.SELF,'ccd173a63e719efbc7f5b7a0b50f3af2417cd5e0dde3a70077fd33e6727f6076')
    prior = ab.verified_install(ab.B,B_ARMED)
    check(prior==get('installed.json') and prior['expected_readback']==BEFORE and
          prior['t_result_sha256']==pins['readback309/result.json'],'B install')
    d.match(get('plan.json'),ws63_trial=ab.B.name,hi3372_trial=ab.B.name,boot_arm='b',
            sle_only_boot_version=2,pair_sha256=B_ARMED,readback_309_expected=BEFORE,
            ws63_signed=prior['signed'],ws63_package=prior['package'])
    check(read(ab.B/'owners-before.log',pins['owners-before.log'])==
          read(ab.B/'owners-after.log',pins['owners-after.log']),'B mapping changed')
    t = get('observe/result.json')
    raw = read(ab.B/'observe/23121309.uart.bin',pins['observe/23121309.uart.bin'])
    d.match(t,serial=SERIAL,installation=ab.B.name,installation_receipt=prior['t_result_sha256'],
            plan_sha256=B_PLAN,image=prior['signed'],package_sha256=prior['package'],
            readback_sha256=BEFORE,boot_count=1,window_seconds=30,uart_sha256=sha(raw))
    at = window.checked_boundaries(ab.B/'observe',t,raw)
    retired = bmic_exit.normal_t(raw[at:])
    d.match(get('observe-exits.json'),ws63=0,fangge=0,rf=0)
    d.match(get('observed-3372/result.json'),trial=ab.B.name,plan_sha256=B_PLAN,pair_sha256=B_ARMED,
            stage='retired',snapshot_verified=True,snapshot_exit=0,g_parent_down=True,confirmed=True,
            same_boot_reuse=False,t_flash_sha256=BEFORE,t_result_sha256=prior['t_result_sha256'],
            t_window_sha256=pins['observe/result.json'],t_normal=retired)
    d.match(get('retirement.json'),trial=ab.B.name,plan_sha256=B_PLAN,release=True,
            t_credit=2,g_credit=16,e310_restored=True,t_normal=retired,t_result=pins['observe/result.json'],
            g_result=pins['observed-3372/result.json'])
    return read(ab.B/'readback309/application.bin',BEFORE),prior,pins['retirement.json']


def profile():
    before,b,retired = previous()
    # images() checks the archived package, ELF, build switches and the old recovery image.
    # Its historical first input must never be used as this experiment's preimage.
    _,after = shared.images()
    app = read(BUILD/d.APP,shared.IMAGE)
    check(SERIAL==d.SERIAL==d.t.SERIAL=='23121309' and
          shared.SCOPE==[0x230000,0x3c9000] and shared.READ_SCOPE==[0x230000,0x3ca000] and
          len(before)==len(after)==shared.TOTAL==0x19a000 and
          sha(before)==BEFORE and sha(before[ab.SPAN:])==ab.GUARD and
          before[ab.SPAN:]==after[ab.SPAN:] and sha(before[shared.SPAN:])==GUARD and
          after==app.ljust(shared.SPAN,b'\xff')+before[shared.SPAN:] and
          after==read(ab.BEFORE,shared.WHOLE),'wrong B prefix, extension or retained image')
    p = shared.plan()
    p.update(trial=TRIAL.name,profile=PROFILE,prior=retired,preimage=BEFORE,guard_sha256=GUARD,
             prior_trial=ab.B.name,prior_seal=B_SEAL,prior_signed=b['signed'],prior_package=b['package'],
             prior_ap1=b['t_result_sha256'],prior_guard_sha256=ab.GUARD,automatic_restore=False,
             operator=sha(read(SELF)),operators={f.name:sha(read(f)) for f in
               (ab.HERE,shared.SELF,window.SELF,Path(bmic_exit.__file__),Path(window.q.__file__),
                Path(window.o.bmic.__file__),Path(window.o.__file__))})
    # Existing RETAIN AP1 template, with this trial's path, plan digest and fresh per-stage nonce.
    target = shared.Readback(TRIAL,'RETAIN',shared.SPAN,BEFORE,shared.WHOLE,shared.TOTAL,BEFORE)
    return SimpleNamespace(TRIAL=TRIAL,BUILD=BUILD,ap=target,plan=p,before=before,after=after)


def plan():
    return profile().plan


def binding(p=None):
    raw = canonical((p or profile()).plan)
    check(read(TRIAL/'t-plan.json')==raw,'changed T plan')
    return sha(raw)


def transfer(p,bound,port):
    check(binding(p)==bound,'wrong T plan')
    a,b = ab.preimages(p,bound)
    reset,flash = old.command(port,p)
    check(p.BUILD==BUILD==shared.BUILD and p.TRIAL==TRIAL and p.ap.trial==TRIAL and
          port==flash[2] and flash[-1]==str(BUILD/d.PKG) and
          read(Path(flash[-1]),shared.PACKAGE)[31940:-16]==read(BUILD/d.APP,shared.IMAGE) and
          d.rf.peer_announcer_interval(shared.LENGTH)==tuple(shared.SCOPE) and
          sha(p.before)==p.ap.before==BEFORE and sha(p.after)==p.ap.after==shared.WHOLE and
          sha(p.after[:shared.SPAN])==shared.AFTER and sha(p.after[shared.SPAN:])==GUARD,
          'wrong RQ01 transfer')
    return dict(serial=SERIAL,profile=PROFILE,plan_sha256=bound,reset=reset,flash=flash,
                application_begin=shared.SCOPE[0],application_end=shared.SCOPE[1],read_scope=shared.READ_SCOPE,
                preimage_sha256=BEFORE,image_sha256=shared.IMAGE,package_sha256=shared.PACKAGE,
                flasher_sha256=d.FLASHER_SHA,expected_readback_sha256=shared.WHOLE,
                preimages=[sha(canonical(r)) for r in (a,b)])


def isolated_boot(p,bound):
    shared.flash_evidence(TRIAL/'flash309',shared.LENGTH,lambda port:transfer(p,bound,port))
    boot = old.verify_boot(bound,t=p)
    window.marker(read(TRIAL/'boot309'/f'{SERIAL}.uart.bin'))
    return boot


def verified(p,bound):
    boot = isolated_boot(p,bound)
    a,b = ab.preimages(p,bound)
    c = shared.command_check(STEPS[-1],bound,p.after,target=p.ap)
    check(c['nonce'] not in (a['nonce'],b['nonce']) and a['guard_page']==b['guard_page']==c['guard_page']==GUARD
          and c['application_sha256']==shared.AFTER and c['sha256_read']==shared.WHOLE,'RQ01 readback')
    return dict(**p.plan,boot=boot,complete_readback=True,plan_sha256=bound,
                t_result_sha256=sha(read(TRIAL/STEPS[-1]/'result.json')),
                t_signed_sha256=shared.IMAGE,t_flash_sha256=shared.WHOLE)


def verified_install():
    p = profile()
    result = verified(p,binding(p))
    check(canonical(result)==read(TRIAL/'installed.json'),'changed RQ01 installation')
    return result


def preflight(action):
    check(action in ('install','preimage'),'wrong T step')
    d.absent(ab.BASE/'media-abort.json')
    expected = {'t-plan.json'} | (set(STEPS[:2]) if action=='install' else set())
    check({x.name for x in TRIAL.iterdir()}==expected and all(not x.is_symlink() for x in TRIAL.iterdir()),
          'T step already attempted, media started or foreign files')


def execute(action):
    if action=='plan':
        return plan()
    if action=='check':
        return verified_install()
    check(action in ('freeze','preimage','install') and sys.flags.isolated and sys.dont_write_bytecode and
          Path.cwd()==ROOT and SELF==ab.PEER/'rq01_install.py' and Path(__file__).absolute()==SELF and
          TRIAL==ART/'hi3372-restart-queue-20261228' and TRIAL.resolve()==TRIAL and BUILD.resolve()==BUILD,
          'wrong RQ01 context')
    with (ab.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p = profile()
        if action=='freeze':
            d.absent(TRIAL,ab.BASE/'media-abort.json')
            TRIAL.mkdir(mode=0o700)
            ab.once(TRIAL/'t-plan.json',p.plan)
            return dict(plan_sha256=binding(p),plan=p.plan)
        preflight(action)
        bound = binding(p)
        if action=='preimage':
            return ab.preimages(p,bound,live=True)
        d.owner_guard()
        meta = transfer(p,bound,old.serial_target())
        check(binding()==bound,'changed during preflight')
        preflight(action)
        out = TRIAL/'flash309'
        out.mkdir(mode=0o700)
        d.rf.mapping(out)
        d._serial_transfer(out,dict(meta,phase='prepared',terminal=False))
        d.collect_boot(bound,TRIAL)
        isolated_boot(p,bound)
        shared.command_check(STEPS[-1],bound,p.after,live=True,target=p.ap)
        result = verified(p,bound)
        ab.once(TRIAL/'installed.json',result)
        return result


if __name__=='__main__':
    check(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'use python3 -IB with one action')
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(execute(sys.argv[1])))
