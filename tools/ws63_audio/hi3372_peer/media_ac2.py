"""Frozen AC2 profiles. One protected successor, the two previous boot windows are read only."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import subprocess
import time

ROOT = next(x for x in Path(__file__).resolve().parents if (x/'tools/ws63_audio/hi3372_peer').is_dir())
ART = ROOT/'artifacts/ws63-audio'
TRIAL = ART/'hi3372-media-ac2-20261217'
ISOLATION = ART/'hi3372-media-stages-isolation-20261217'
OLD = ART/'hi3372-media-stages-20261217'
STOCK = SimpleNamespace(
    build=ART/'build-fangge-media-309-ccm-ac2-20261217',
    signed='63b039d57ae4ded66dbb47356a4d5d02c0cde0b8d8e35013803fdd5e826d524d',
    elf='fb852bf1a9303c208b39b36e8359c6cc866f73c54c5572bfb185ee4b28331746',
    package='e8bdd6a6b89fcac88186a717a92542449204f010f573bae01703e2c6095807f9',
    manifest='e574d3b58d418d37b1cf9a9a0bf4fd5e80d6a4ca9d3ccb854400d330ebb4df59',
    driver='d8abbb35fc728720627dec6acb41207a0048cd5ef76a5213d8155e6f4f664aaa',
    link='18d55a99b7fc3a273db399b2e08141f52a356c1015958b13099f06997a106619',
    before='ad19238f1896aeb0efe8ab34b5b20206d7d466b7aa68f68eb2ee65e50a98c003',
    full='a14602d6c38f048b86a6b2880ae9cf82a25469ae74da24487f1fd1cb52155417',
    tcl=TRIAL/'operator.tcl',length=1663232,end=0x3c7000,version=2,
    name='media-ac2-2',marker='MEDIA_AC2',setting={'vendor_ac2_version':1})
ORIGINAL = 'a552eae51740ca02b8738cdabf9ac9bed881a5cf6de3788f09bd35877e9562ec'
PARKED = '17eba5bebe2ec8e5fd1bf392043beb0b81bea14d33422929e02c5e428b84aa70'
LAUNCHER = 'ecb6639cf2cb187c1d86f85a6f4540d7319ea0455e38ea708190bf634f0750a0'


GUARD = ART/'hi3372-media-guard-20261217'
GUARD_SETUP = ART/'hi3372-media-guard-setup-20261217'
GUARD_SOURCE = 'cbf7ca7fe43fa7d44abf5f1362b1ca809530b912'
AC2_SETUP = ART/'hi3372-media-ac2-setup-20261217'
AC2_EXIT = ART/'hi3372-media-ac2-isolation-20261217'
AC2_PLAN = 'eac71d4044737c9c85914f5dfe5cc3de71bb13e58af251e04dd113ddcf45b8be'
AC2_ENTRY = '0eafcf4878d858d57e2be4512507119c18a6fd81f3aefcc84c23b35fd615d2f5'
AC2_PARKED = '800211dba2a9ebc83301a8890ff7fe97b9a809235f56d365ef459420cf11c9fc'
GUARDED = SimpleNamespace(
    build=ART/'build-fangge-media-309-guard-20261217',
    signed='d08c23b153b7f79d4fd0a29ec661cb7c929f9e7f746748340c9403a04092865a',
    elf='02fcab92ad058c0150349cee67164eb20aa230b874f2076547f3d4cd16e1d8bf',
    package='18ea694242ae0a9db514ecc86159b392bbe6d19d13c3da76bf77f1826349e634',
    manifest='41bbfd80e57caaf5a2abf90a1c8a5012c44f937cbfdb488a4aa709af351fdd56',
    driver='44e9fad9418958efa05344b1c23a351136c9698abb0c2d66b594aea42cbca16c',
    link=STOCK.link,before=STOCK.full,
    full='7f548acc0dd0f083c2683c2bd5cedf753b336fae2991fc7848d8de505d43d1d5',
    tcl=GUARD/'operator.tcl',length=1663872,end=STOCK.end,version=3,
    name='media-guard-3',marker='MEDIA_GUARD',setting={'vendor_ac2_version':1,'vendor_rx_guard_version':1})
PROFILES = {TRIAL:STOCK, GUARD:GUARDED}


def predecessor(read_checked, trial=TRIAL):
    """Before any erase, require the extra sector to match both full previous backups."""
    if trial==GUARD:
        return read_checked(TRIAL/'readback309/application.bin', STOCK.full)
    if trial!=TRIAL:
        raise ValueError('unknown predecessor')
    head = read_checked(OLD/'readback309/application.bin',
        '9178f01e40818103d23ffa92f97c601955f07752566386bcecda1eb3696d2748')
    a,b = (read_checked(ART/f'hi3372-peer-309-readback-20261205-r{i}/application.bin',
                        ORIGINAL) for i in (1,2))
    data = head + a[0x196000:0x197000]
    if (a!=b or len(a)!=0x1a8000 or len(head)!=0x196000 or
            hashlib.sha256(data).hexdigest()!=STOCK.before):
        raise ValueError('unconfirmed 309 sector extension')
    return data


def observer(o,old_setup,setup):
    script=old_setup/'observe.sh'
    guard=setup==GUARD_SETUP and old_setup==AC2_SETUP
    o.need(guard or (setup==AC2_SETUP and old_setup==ART/'hi3372-media-stages-setup-20261217'),
           'wrong launcher binding')
    expected='78312547611739094232d362b6220e5ac197173c25d4b081b95286ac819dc9e6' if guard else LAUNCHER
    o.need(o.sha(script)==expected,'different paired launcher')
    data=o.read(script)
    substitutions=((TRIAL.name,GUARD.name),('deploy_309.py" ac2-check','deploy_309.py" guard-check')) if guard else (
        (OLD.name,TRIAL.name),('deploy_309.py" media-check','deploy_309.py" ac2-check'))
    for src,dst in ((old_setup.name,setup.name),*substitutions):
        o.need(data.count(src.encode())==1,'different paired launch scope')
        data=data.replace(src.encode(),dst.encode())
    return data


def freeze(o):
    """Freeze exactly one new T candidate against the independently parked AC2 member."""
    import deploy_309 as dep
    import media_stages_exit as closed
    before,after=dep.images(GUARD)
    o.need(len(before)==len(after)==0x197000 and closed.verify(closed.AC2)['snapshot_verified'],
           'unverified predecessor')
    o.need(o.sha(TRIAL/'plan.json')==AC2_PLAN and GUARD.resolve()==GUARD,'wrong predecessor')
    prior(o,GUARD)
    setup=GUARD_SETUP
    receiver=AC2_SETUP/'receiver-once.py'
    o.need(o.sha(receiver)=='9abb8a40e4d9d103be77dfbf2602bcab9bddd33147fda69a2e2c17a3ba5287f9' and
           setup.resolve()==setup,'different receiver launcher')
    data=o.read(receiver)
    for src,dst in ((AC2_SETUP.name,setup.name),(TRIAL.name,GUARD.name)):
        o.need(data.count(src.encode())==1,'different receiver binding')
        data=data.replace(src.encode(),dst.encode())
    launch=observer(o,AC2_SETUP,setup)
    o.absent(ART,GUARD.name)
    setup.mkdir(mode=0o700,exist_ok=True)
    o.absent(setup,'receiver-once.py','observe.sh')
    with (setup/'receiver-once.py').open('xb') as f:
        f.write(data)
    with (setup/'observe.sh').open('xb') as f:
        f.write(launch)
    GUARD.mkdir(mode=0o700)
    with GUARDED.tcl.open('xb') as f:
        f.write(program(o,GUARD))
    row=o.get(TRIAL/'plan.json')
    del row['ws63_extension_backup']
    row.update(ws63_trial=GUARD.name,hi3372_trial=GUARD.name,ws63_deployment=GUARD.name,
               ws63_source_revision=GUARD_SOURCE,prior_window=TRIAL.name,prior_ack=AC2_PARKED,
               ws63_preimage_sha256=GUARDED.before,ws63_flash_range=dep.scope(GUARD),
               ws63_signed=GUARDED.signed,ws63_package=GUARDED.package,ws63_elf=GUARDED.elf,
               readback_309_expected=GUARDED.full,media_stages_version=GUARDED.version,
               vendor_rx_guard_version=1,media_t_deploy_sha256=o.sha(o.PEER/'deploy_309.py'),
               g_entry_sha256=o.sha(o.SELF),tcl_sha256=o.sha(GUARDED.tcl),
               t_entry_sha256=o.sha(o.PEER/'observe_309.py'),iq_entry_sha256=o.sha(o.TOOLS/'passive_transition.py'),
               operator=o.sha(setup/'receiver-once.py'),observer_sha256=o.sha(setup/'observe.sh'),
               ac2_entry_sha256=o.sha(Path(__file__)),guard_decoder_sha256=o.sha(o.PEER/'rx_edge.py'),
               guard_gate='Bracket retained nonempty RXPDs on the same owner. No MIC verdict from status alone.')
    with (GUARD/'plan.json').open('x') as f:
        json.dump(row,f,indent=2)
        f.write(chr(10))
    o.static_check(GUARD)
    return dict(plan=dep.plan(GUARD),previous=prior(o,GUARD),start=hex(dep.SCOPE[0]),end=hex(GUARDED.end))


def prior(o,trial=TRIAL):
    o.need(trial in PROFILES,'wrong prior')
    isolation,parked,previous,digest=(
        (AC2_EXIT,AC2_PARKED,TRIAL,'e9cb2ebad82fd83adf3aa1323d5dd8a88e19367df0541a660cb0b9cc443538d8')
        if trial==GUARD else
        (ISOLATION,PARKED,OLD,'09e32a814df800f11fd0acaf0b2f9c2de2c860b0f2a96dfee44997e450254e5a'))
    o.need(o.sha(isolation/'isolation.json')==parked and
           o.sha(previous/'observed-3372/result.json')==digest,'unbound parked G')
    o.fields(o.get(isolation/'isolation.json'),quarantine=True,normal_release=False,
             same_boot_reuse=False,snapshot_verified=True,probe_exit=0,media_pass=False,
             serial=o.g.PROBE,prior_receipt_sha256=digest)
    return dict(prior_g_receipt=digest,prior_ack=parked)


def program(o,trial=TRIAL):
    """Same signed G, same symbols and exact same read and restart instructions."""
    o.need(trial in PROFILES,"unexpected program")
    source=o.read(o.TCL)
    o.need(o.sha(o.TCL)==o.PINS[o.TCL] and source.count(OLD.name.encode())==1,
           'wrong base Tcl')
    return source.replace(OLD.name.encode(),trial.name.encode())


def isolate_program(o,trial=TRIAL):
    # Only the fixed G reset and two state reads. No loader, dump or SWD writes to Flash.
    text=program(o,trial).decode()
    header=text[text.index('init\nset before'):text.index('if {$stage eq "boot"} {\n    if {[file exists')]
    restart=text[text.index('    set result [hi3372_chip_reset run]'):text.index('} else {\n    set rd')]
    o.need(restart.count('hi3372_chip_reset run')==1 and 'dump_image' not in header+restart,
           'invalid restart operation')
    return (header+restart+'echo "PEER_STAGE_OK=boot"\nshutdown\n').encode()


def isolation_boot(o):
    """Separate reset of the quarantined G; T has not been flashed or announced yet."""
    import media_stages_exit as old_exit
    import deploy_309 as dep
    o.no_abort(GUARD)
    o.absent(GUARD,'g-isolate','observe','observed-3372','flash3372','flash309',
             'boot309','readback309','hi3372-boot-records','passive-transition')
    o.static_check(GUARD)
    prior(o,GUARD)
    o.need(old_exit.verify(old_exit.AC2)['snapshot_verified'],'unverified original isolation')
    dep.verify_ap1(GUARD,True)
    o.g_install(OLD)
    binding=dep.plan(GUARD)
    o.fields(o.get(GUARD/'passive-inventory/inventory.json'),
             boot=o.iq.BOOT,serial=o.iq.DEVICE,idle=True)
    d=GUARD/'g-isolate'
    script=isolate_program(o,GUARD)
    dep.owner_guard()
    o.g.require_free_retired_probe()
    d.mkdir(mode=0o700)
    with (d/'restart.tcl').open('xb') as f:
        f.write(script)
    start=time.monotonic_ns()
    o.once(d/'operation.json',dict(plan_sha256=binding,previous=AC2_PARKED,
                                   start_ns=start,script_sha256=o.sha(d/'restart.tcl')))
    o.need(o.read(d/'restart.tcl')==script and dep.plan(GUARD)==binding,'changed reset')
    with o.g.p2_port() as fd,(d/'console.log').open('xb') as log:
        raw=bytearray()
        o.g.collect(fd,raw,.3)
        o.need(not raw,'G no longer quiet')
        args=o.g.probe_command(d/'normal-restart.log',d/'restart.tcl')
        with subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,
                              env=o.environment(GUARD,'boot')) as proc:
            start_rx=time.monotonic_ns()
            while time.monotonic_ns()-start_rx < 30_000_000_000:
                o.g.collect(fd,raw,.05)
            code=proc.wait(timeout=5)
        with (d/'uart.bin').open('xb') as f:
            f.write(raw)
    o.g.require_free_retired_probe()
    o.need(code==0,'G reset unconfirmed')
    o.once(d/'result.json',dict(plan_sha256=binding,exit=code,operation=o.sha(d/'operation.json'),
           start_rx=start_rx,stop_rx=time.monotonic_ns(),uart=o.sha(d/'uart.bin'),
           log=o.log_proof(d,'boot')))
    return reused(o,GUARD)


def reused(o,trial=TRIAL):
    """G install identity is historical; fresh code markers and the idle BSS are separate."""
    o.absent(trial,'flash3372','first-boot')
    old=o.g_install(OLD)
    d=trial/'g-isolate'
    binding=o.sha(trial/'plan.json')
    op=o.get(d/'operation.json')
    o.need(o.read(d/'restart.tcl')==isolate_program(o,trial),'unexpected G restart')
    o.fields(op,plan_sha256=binding,previous=prior(o,trial)["prior_ack"],script_sha256=o.sha(d/'restart.tcl'))
    receipt=o.get(d/'result.json')
    o.fields(receipt,plan_sha256=binding,exit=0,operation=o.sha(d/'operation.json'),
             uart=o.sha(d/'uart.bin'),log=o.log_proof(d,'boot'))
    o.need(0<op['start_ns']<=receipt['start_rx']<=receipt['stop_rx']-30_000_000_000,
           'short G isolation')
    return dict(reused_from=OLD.name,flash_sha256=old['flash_sha256'],signed=old['signed'],
                prior_install_sha256=old['events_sha256'],g_reset_sha256=o.sha(d/'result.json'))
