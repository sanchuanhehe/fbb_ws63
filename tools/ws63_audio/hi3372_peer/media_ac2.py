"""The one stock AC2 trial. T changes application, the parked G changes boot only."""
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


def predecessor(read_checked):
    """Before any erase, require the extra sector to match both full previous backups."""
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
    o.need(o.sha(script)==LAUNCHER,'different paired launcher')
    data=o.read(script)
    for src,dst in ((old_setup.name,setup.name),(OLD.name,TRIAL.name),
                    ('deploy_309.py" media-check','deploy_309.py" ac2-check')):
        o.need(data.count(src.encode())==1,'different paired launch scope')
        data=data.replace(src.encode(),dst.encode())
    return data


def freeze(o):
    """Offline only. Bind the single AC2 comparison to the archived A4 and receiver controls."""
    import deploy_309 as dep
    import media_stages_exit as closed
    before,after=dep.images(TRIAL)
    o.need(len(before)==len(after)==0x197000 and closed.verify()['snapshot_verified'],
           'unverified predecessor')
    o.need(o.sha(OLD/'plan.json')==o.LEGACY_PLAN and TRIAL.resolve()==TRIAL,'wrong predecessor')
    setup=ART/'hi3372-media-ac2-setup-20261217'
    old_setup=ART/'hi3372-media-stages-setup-20261217'
    receiver=old_setup/'receiver-once.py'
    o.need(o.sha(receiver)=='8c947192af26720d19d886f9abedc45e68ea1a5a24b9eb15e14869d8bc288f6d' and
           setup.resolve()==setup,'different receiver launcher')
    # Only scope the same approved one-use local login wrapper to this trial.
    data=o.read(receiver).replace(old_setup.name.encode(),setup.name.encode())
    o.need(data.count(b't.name == capture.MEDIA_TRIAL ')==1,'different receiver binding')
    data=data.replace(b't.name == capture.MEDIA_TRIAL ',b't.name == '+repr(TRIAL.name).encode()+b' ')
    launch=observer(o,old_setup,setup)
    o.absent(ART,TRIAL.name)
    setup.mkdir(mode=0o700,exist_ok=True)
    o.absent(setup,'receiver-once.py','observe.sh')
    with (setup/'receiver-once.py').open('xb') as f:
        f.write(data)
    with (setup/'observe.sh').open('xb') as f:
        f.write(launch)
    TRIAL.mkdir(mode=0o700)
    with STOCK.tcl.open('xb') as f:
        f.write(program(o))
    # No same-boot reuse and no fabricated flash receipt for G.
    row=o.get(OLD/'plan.json')
    for k in ('previous_G0','vendor_ac1_version','fangge_flash','flash_backup_sha','restore_309'):
        del row[k]
    row.update(ws63_trial=TRIAL.name,hi3372_trial=TRIAL.name,ws63_deployment=TRIAL.name,
               ws63_source_revision='bf32b3569a9abe35500e9b57ebb0139414285274',
               prior_window=OLD.name,hi3372_original_deployment=OLD.name,hi3372_reused=True,
               prior_ack=PARKED,same_boot_reuse=False,ws63_preimage_sha256=STOCK.before,
               ws63_extension_backup=ORIGINAL,ws63_flash_range=dep.scope(TRIAL),
               ws63_signed=STOCK.signed,ws63_package=STOCK.package,ws63_elf=STOCK.elf,
               readback_309_expected=STOCK.full,vendor_ac2_version=1,media_stages_version=2,
               vendor_slot_trace_version=1,media_t_deploy_sha256=o.sha(o.PEER/'deploy_309.py'),
               g_entry_sha256=o.sha(o.SELF),tcl_sha256=o.sha(STOCK.tcl),
               t_entry_sha256=o.sha(o.PEER/'observe_309.py'),iq_entry_sha256=o.sha(o.TOOLS/'passive_transition.py'),
               operator=o.sha(setup/'receiver-once.py'),observer_sha256=o.sha(setup/'observe.sh'),
               ac2_entry_sha256=o.sha(Path(__file__)),
               gate='Single protected stock suite observation, nominal 300 per end, 30 s observation, no retry.',
               suite_gate='Native CM AC2/HA2 and full protection. Check live owned parent, child and PD observations.',
               link_gate='Identical G image and normal fresh boot, independent child, one paired dual IQ window.')
    with (TRIAL/'plan.json').open('x') as f:
        json.dump(row,f,indent=2)
        f.write('\n')
    o.static_check(TRIAL)
    return dict(plan=dep.plan(TRIAL),previous=prior(o),start=hex(dep.SCOPE[0]),end=hex(STOCK.end))


def prior(o):
    o.need(o.sha(ISOLATION/'isolation.json')==PARKED and
           o.sha(OLD/'observed-3372/result.json')==
           '09e32a814df800f11fd0acaf0b2f9c2de2c860b0f2a96dfee44997e450254e5a',
           'unbound parked G')
    o.fields(o.get(ISOLATION/'isolation.json'),quarantine=True,normal_release=False,
             same_boot_reuse=False,snapshot_verified=True,probe_exit=0,media_pass=False,
             serial=o.g.PROBE,prior_receipt_sha256=o.sha(OLD/'observed-3372/result.json'))
    return dict(prior_g_receipt=o.sha(OLD/'observed-3372/result.json'),prior_ack=PARKED)


def program(o):
    """Same signed G, same symbols and exact same read and restart instructions."""
    source=o.read(o.TCL)
    o.need(o.sha(o.TCL)==o.PINS[o.TCL] and source.count(OLD.name.encode())==1,
           'wrong base Tcl')
    return source.replace(OLD.name.encode(),TRIAL.name.encode())


def isolate_program(o):
    # Only the fixed G reset and two state reads. No loader, dump or SWD writes to Flash.
    text=program(o).decode()
    header=text[text.index('init\nset before'):text.index('if {$stage eq "boot"} {\n    if {[file exists')]
    restart=text[text.index('    set result [hi3372_chip_reset run]'):text.index('} else {\n    set rd')]
    o.need(restart.count('hi3372_chip_reset run')==1 and 'dump_image' not in header+restart,
           'invalid restart operation')
    return (header+restart+'echo "PEER_STAGE_OK=boot"\nshutdown\n').encode()


def isolation_boot(o):
    """Separate reset of the quarantined G; T has not been flashed or announced yet."""
    import media_stages_exit as old_exit
    import deploy_309 as dep
    o.no_abort(TRIAL)
    o.absent(TRIAL,'g-isolate','observe','observed-3372','flash3372','flash309',
             'boot309','readback309','hi3372-boot-records','passive-transition')
    o.static_check(TRIAL)
    prior(o)
    o.need(old_exit.verify()['snapshot_verified'],'unverified original isolation')
    dep.verify_ap1(TRIAL,True)
    o.g_install(OLD)
    binding=dep.plan(TRIAL)
    o.fields(o.get(TRIAL/'passive-inventory/inventory.json'),
             boot=o.iq.BOOT,serial=o.iq.DEVICE,idle=True)
    d=TRIAL/'g-isolate'
    script=isolate_program(o)
    dep.owner_guard()
    o.g.require_free_retired_probe()
    d.mkdir(mode=0o700)
    with (d/'restart.tcl').open('xb') as f:
        f.write(script)
    start=time.monotonic_ns()
    o.once(d/'operation.json',dict(plan_sha256=binding,previous=PARKED,
                                   start_ns=start,script_sha256=o.sha(d/'restart.tcl')))
    o.need(o.read(d/'restart.tcl')==script and dep.plan(TRIAL)==binding,'changed reset')
    with o.g.p2_port() as fd,(d/'console.log').open('xb') as log:
        raw=bytearray()
        o.g.collect(fd,raw,.3)
        o.need(not raw,'G no longer quiet')
        args=o.g.probe_command(d/'normal-restart.log',d/'restart.tcl')
        with subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,
                              env=o.environment(TRIAL,'boot')) as proc:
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
    return reused(o)


def reused(o):
    """G install identity is historical; fresh code markers and the idle BSS are separate."""
    o.absent(TRIAL,'flash3372','first-boot')
    old=o.g_install(OLD)
    d=TRIAL/'g-isolate'
    binding=o.sha(TRIAL/'plan.json')
    op=o.get(d/'operation.json')
    o.need(o.read(d/'restart.tcl')==isolate_program(o),'unexpected G restart')
    o.fields(op,plan_sha256=binding,previous=PARKED,script_sha256=o.sha(d/'restart.tcl'))
    receipt=o.get(d/'result.json')
    o.fields(receipt,plan_sha256=binding,exit=0,operation=o.sha(d/'operation.json'),
             uart=o.sha(d/'uart.bin'),log=o.log_proof(d,'boot'))
    o.need(0<op['start_ns']<=receipt['start_rx']<=receipt['stop_rx']-30_000_000_000,
           'short G isolation')
    return dict(reused_from=OLD.name,flash_sha256=old['flash_sha256'],signed=old['signed'],
                prior_install_sha256=old['events_sha256'],g_reset_sha256=o.sha(d/'result.json'))
