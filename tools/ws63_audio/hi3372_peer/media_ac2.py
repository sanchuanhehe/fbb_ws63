"""Frozen AC2 profiles. One protected successor, the two previous boot windows are read only."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import re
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
GUARD_PLAN = 'e63a232eb7dd9ebfa5e1813fd5b903e84bf026211b695422be63ea95e98ed4fe'
GUARD_SETUP_ENTRY = 'fd5ca4ffd7f2c01bd707c88aaac1d8d572d6e5b6d9f725b711719bb2fbc8cc9d'
GUARD_PARKED = 'f640b25af881b62bfb3e132e9751745c740c2bb916b1980ec6ffd9c110ccb230'
GUARD_G_EVENT = '4e5cca233f621b507314ab9898f64cd8c5c16c10881d89bc919bcecfc445e62c'
GUARD_EXIT = ART/'hi3372-media-guard-isolation-20261217'
RECEIPT = ART/'hi3372-media-receipt-20261217'
RECEIPT_SETUP = ART/'hi3372-media-receipt-setup-20261217'
RECEIPT_SOURCE = 'b1cd410583adbf9dd28bfea1384f2de16401f7f6'
RECEIPTED = SimpleNamespace(
    build=ART/'build-fangge-media-309-receipt-case-20261217',
    signed='e0179d2815d7bc74bae86ba7fa5b44f155050fe0cbe146003218168d68349be2',
    elf='99cb0652091b821a1cdf30744818f5c937b7e743c27a2af6af2afbbb377da6a2',
    package='55a7022498f9cf0d7331bebc6a19b49c7e450e427fdc39573944ce0dcade1cfe',
    manifest='3b5a66d02aae42681a12cfd50496d2c77339ec2cdcbdbd5f2894b7bf1ab2e110',
    driver='d7ae0a68ba5355db40b1daf10e68af05a15edc80b5d4fddf6b3c73fd3cdfc1e5',
    link='18d55a99b7fc3a273db399b2e08141f52a356c1015958b13099f06997a106619',
    before='156bafc890e7f10693eb3510a4c19d9e242f0c5ed05f42b71f2249e3e21e9a48',
    full='a74177ccdeede17cd26a1f2d8c2a7ef12377fa8446662b6dd6623357c0a9d24e',
    tcl=RECEIPT/'operator.tcl',length=1668032,end=0x3c8000,version=4,
    name='media-receipt-4',marker='MEDIA_RECEIPT',
    setting={'vendor_ac2_version':1,'vendor_rx_guard_version':1,'vendor_receipt_version':1})
RECEIPT_PLAN='e980801043e8b650675c870ae0d3cd36c3d18c0357e2cc43ea1b57ccba6f6e1e'
RECEIPT_SETUP_ENTRY='4c1d8f17105b8defd342f81a659fff35312ca0241a99b66cf99811c6727e86ad'
RECEIPT_PARKED='9c0cd0af34b14d495fed2be4a6b8f41812239c143a1573bd2c3d19eb8f0731ed'
RECEIPT_G_EVENT='b87254275e7aaf745c86495fcb8d88b2777b7422093f824c1939cce89ebc4308'
RECEIPT_EXIT=ART/'hi3372-media-receipt-isolation-20261217'
PUBLIC_BUILD=ART/'build-fangge-media-309-public-long-20261228'
PUBLIC_MANIFEST='a0ad0ac7ba2a42854fe94c0cff9e55bc3915938cf7e5683b3032d395e3153bde'
PUBLIC_LONG=ART/'hi3372-public-long-309-20261228'
PUBLIC_SEAL='867c301aca61bb0306d4a28f3a8469059faa35124afc81b6f84e4a375e832868'
PUBLIC_FULL='8e3e851db190735275bf62b52317ec7c99928d812fe4ede9ff1f4525d2fafa20'
PUBLIC_VERIFIED='fc1c2677d3d2ac71b396d1f9bcb14928ec033cb688df4eeb4b6b21db948b4347'
RX_LABEL=ART/'hi3372-rx-label-20261228'
RX_LABEL_SETUP=ART/'hi3372-rx-label-setup-20261228'
RX_LABEL_SOURCE='14a585d89b5ffaaab9abea95d70f79676d5ea52b'
RX_LABELLED=SimpleNamespace(
    build=ART/'build-fangge-media-309-rx-label-20261228',
    signed='c2709b641a6308ddd8675052962ec984d4c2c76feb264a17a2f59f1dfc16ba36',
    full='04ac8b4c196bc87b07326076fab0b32d1d19cc2db6cd9ec6f56e2ae560b80093',
    length=1669760,
    elf='66d34fe53776de848cc81dcf458175a6cd71e731800ecd4bc55cc52bcc954517',
    package='3df94c052f455ae806a58e3f96e8f3b05d681f5819e755c36da8abf77b29945a',
    manifest='426b182732360f1a3e6dfbb7748717d8c57720c7967700471d9f3675a9e2f88f',
    driver='8b65272884e4c13e4da355a9af657013873fcc59c578d5f1ed1b03803522b8a5',
    link='18d55a99b7fc3a273db399b2e08141f52a356c1015958b13099f06997a106619',
    before=PUBLIC_FULL,tcl=RX_LABEL/'operator.tcl',end=0x3c8000,version=5,
    name='media-rx-label-5',marker='MEDIA_RX_LABEL',
    setting=dict(RECEIPTED.setting,vendor_receipt_long_version=1,vendor_rx_label_version=1))
PROFILES = {TRIAL:STOCK, GUARD:GUARDED, RECEIPT:RECEIPTED, RX_LABEL:RX_LABELLED}


def label_bound():
    p=RX_LABELLED
    if not (isinstance(RX_LABEL_SOURCE,str) and re.fullmatch('[0-9a-f]{40}',RX_LABEL_SOURCE)
            and all(isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x)
                    for x in (p.signed,p.elf,p.package,p.manifest,p.driver,p.link,p.full))
            and type(p.length) is int and 0x197000<p.length<=0x198000 and p.end==0x3c8000
            and p.before==PUBLIC_FULL and p.full not in (p.before,RECEIPTED.full)
            and p.signed!=RECEIPTED.signed and p.elf!=RECEIPTED.elf and p.package!=RECEIPTED.package):
        raise ValueError('RX label identity or extent not frozen')


def public_predecessor(read_checked):
    """Pin the completed single-board deployment without importing its original live operator."""
    seal=read_checked(PUBLIC_LONG/'SHA256SUMS',PUBLIC_SEAL)
    items={PUBLIC_LONG/n.removeprefix('./'):h for h,n in
           (line.split('  ',1) for line in seal.decode().splitlines())}
    if (len(items)!=23 or len(seal.splitlines())!=23 or PUBLIC_LONG.resolve()!=PUBLIC_LONG or
            set(items)!={p for p in PUBLIC_LONG.rglob('*') if p!=PUBLIC_LONG/'SHA256SUMS' and
                         (p.is_symlink() or not p.is_dir())}):
        raise ValueError('changed public KAT archive')
    for path,h in items.items():
        if path.stat().st_nlink!=1 or path.resolve()!=path:
            raise ValueError('shared or redirected public KAT record')
        read_checked(path,h)
    verified=json.loads(read_checked(PUBLIC_LONG/'verified.json',PUBLIC_VERIFIED))
    if (verified['trial']!=PUBLIC_LONG.name or verified['serial']!='23121309' or
            verified['complete_readback'] is not True or verified['readback_sha256']!=PUBLIC_FULL or
            verified['prior_g_quarantine'] is not True or verified['media_assessed'] is not False or
            not all(verified['public_vectors'][k] is True for k in
                    ('annex_f_passed','public_320_passed','cleared','stop_and_removal'))):
        raise ValueError('unconfirmed public KAT result')
    return read_checked(PUBLIC_LONG/'readback309/application.bin',PUBLIC_FULL)


def predecessor(read_checked, trial=TRIAL):
    """Before any erase, require the extra sector to match both full previous backups."""
    if trial==RX_LABEL:
        label_bound()
        return public_predecessor(read_checked)
    if trial==RECEIPT:
        head=read_checked(GUARD/'readback309/application.bin',GUARDED.full)
        a,b=(read_checked(ART/f'hi3372-peer-309-readback-20261205-r{i}/application.bin',ORIGINAL) for i in (1,2))
        data=head+a[0x197000:0x198000]
        if (a!=b or len(a)!=0x1a8000 or len(head)!=0x197000 or
                hashlib.sha256(data).hexdigest()!=RECEIPTED.before):
            raise ValueError('unconfirmed original sector after GUARD')
        return data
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


def _bind(script, digest, substitutions, o):
    o.need(o.sha(script)==digest,'changed operator')
    data=o.read(script)
    for src,dst in substitutions:
        o.need(data.count(src.encode())==1,'different launch scope')
        data=data.replace(src.encode(),dst.encode())
    return data


def observer(o,old_setup,setup):
    """Reconstruct only the approved adjacent launchers, including archived pairs."""
    pair=(old_setup,setup)
    transitions={
        (ART/'hi3372-media-stages-setup-20261217',AC2_SETUP):
            (LAUNCHER,OLD,TRIAL,'media','ac2'),
        (AC2_SETUP,GUARD_SETUP):
            ('78312547611739094232d362b6220e5ac197173c25d4b081b95286ac819dc9e6',TRIAL,GUARD,'ac2','guard'),
        (GUARD_SETUP,RECEIPT_SETUP):
            ('096d288c0eba9a27264fa357fa7830686767d29cf5f555be3e593e6e4eeed5bc',GUARD,RECEIPT,'guard','receipt'),
        (RECEIPT_SETUP,RX_LABEL_SETUP):
            ('0b45c1e74f7e0940005f7490161a0fb82da7de23cf6b45ab8c6e29abbde77c0e',RECEIPT,RX_LABEL,'receipt','rx-label')}
    o.need(pair in transitions,'wrong launcher binding')
    digest,source,target,old,new=transitions[pair]
    return _bind(old_setup/'observe.sh',digest,((old_setup.name,setup.name),(source.name,target.name),
                 (f'deploy_309.py" {old}-check', f'deploy_309.py" {new}-check')),o)


def freeze(o):
    """Seal one new receive-only IQ window. The prior RECEIPT is replay-only."""
    import deploy_309 as dep
    import media_stages_exit as closed
    label_bound()
    before,after=dep.images(RX_LABEL)
    o.need(len(before)==len(after)==0x198000 and closed.verify(closed.RECEIPT)['snapshot_verified'],
           'unverified predecessor')
    o.need(o.sha(RECEIPT/'plan.json')==RECEIPT_PLAN and RX_LABEL.resolve()==RX_LABEL,'wrong predecessor')
    prior(o,RX_LABEL)
    setup=RX_LABEL_SETUP
    o.need(setup.resolve()==setup,'different setup')
    scope=((RECEIPT_SETUP.name,setup.name),(RECEIPT.name,RX_LABEL.name))
    data=_bind(RECEIPT_SETUP/'receiver-once.py',
               'c4d255c673ce4b2b8b8148e77ff17f87e2b632406b935a4f6ca5723687e4d9f1',scope,o)
    launch=observer(o,RECEIPT_SETUP,setup)
    o.absent(ART,RX_LABEL.name)
    setup.mkdir(mode=0o700,exist_ok=True)
    o.absent(setup,'receiver-once.py','observe.sh')
    with (setup/'receiver-once.py').open('xb') as f:
        f.write(data)
    with (setup/'observe.sh').open('xb') as f:
        f.write(launch)
    RX_LABEL.mkdir(mode=0o700)
    with RX_LABELLED.tcl.open('xb') as f:
        f.write(program(o,RX_LABEL))
    row=o.get(RECEIPT/'plan.json')
    # Historical one-shot comparison is closed. No new command or RF-selection grant.
    del row['rf_selection_sha256']
    row['passive_iq_auxiliary'].update(boot=o.iq.BOOT,serial=o.iq.DEVICE)
    o.iq.check_auxiliary(row,required=True)
    row.update(ws63_trial=RX_LABEL.name,hi3372_trial=RX_LABEL.name,ws63_deployment=RX_LABEL.name,
               ws63_source_revision=RX_LABEL_SOURCE,prior_window=RECEIPT.name,prior_ack=RECEIPT_PARKED,
               ws63_preimage_sha256=RX_LABELLED.before,ws63_flash_range=dep.scope(RX_LABEL),
               ws63_extension_backup=ORIGINAL,ws63_signed=RX_LABELLED.signed,
               ws63_package=RX_LABELLED.package,ws63_elf=RX_LABELLED.elf,
               readback_309_expected=RX_LABELLED.full,media_stages_version=RX_LABELLED.version,
               prior_t_window=PUBLIC_LONG.name,prior_t_verified=PUBLIC_VERIFIED,
               vendor_receipt_long_version=1,vendor_rx_label_version=1,media_t_deploy_sha256=o.sha(o.PEER/'deploy_309.py'),
               g_entry_sha256=o.sha(o.SELF),tcl_sha256=o.sha(RX_LABELLED.tcl),
               t_entry_sha256=o.sha(o.PEER/'observe_309.py'),iq_entry_sha256=o.sha(o.TOOLS/'passive_transition.py'),
               operator=o.sha(setup/'receiver-once.py'),observer_sha256=o.sha(setup/'observe.sh'),
               ac2_entry_sha256=o.sha(Path(__file__)),guard_decoder_sha256=o.sha(o.PEER/'rx_edge.py'),
               rf_gate='Single passive dual observation. No comparison command or inferred MIC.')
    with (RX_LABEL/'plan.json').open('x') as f:
        json.dump(row,f,indent=2)
        f.write(chr(10))
    o.static_check(RX_LABEL)
    return dict(plan=dep.plan(RX_LABEL),previous=prior(o,RX_LABEL),start=hex(dep.SCOPE[0]),end=hex(RX_LABELLED.end))


def prior(o,trial=TRIAL):
    o.need(trial in PROFILES,'wrong prior')
    if trial==RX_LABEL:
        label_bound()
    isolation,parked,previous,digest=(
        (RECEIPT_EXIT,RECEIPT_PARKED,RECEIPT,RECEIPT_G_EVENT) if trial==RX_LABEL else
        (GUARD_EXIT,GUARD_PARKED,GUARD,GUARD_G_EVENT) if trial==RECEIPT else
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
    text=(o.bmic.program(o,historical=True) if trial==o.INPUT else
          o.bmic.program(o) if trial==o.BMIC else
          o.order.program(o) if trial==o.ORDER else program(o,trial)).decode()
    header=text[text.index('init\nset before'):text.index('if {$stage eq "boot"} {\n    if {[file exists')]
    restart=text[text.index('    set result [hi3372_chip_reset run]'):text.index('} else {\n    set rd')]
    o.need(restart.count('hi3372_chip_reset run')==1 and 'dump_image' not in header+restart,
           'invalid restart operation')
    return (header+restart+'echo "PEER_STAGE_OK=boot"\nshutdown\n').encode()


def isolation_boot(o,trial):
    """One normal G restart after quarantine. T already stopped after standalone readback."""
    import deploy_309 as dep
    o.need(trial==o.BMIC,'only the fresh approved observation may restart')
    o.no_abort(trial)
    o.absent(trial,'g-isolate','observe','observed-3372','flash3372','flash309',
             'boot309','readback309','hi3372-boot-records','passive-transition')
    o.static_check(trial)
    previous=o.prior(trial)['prior_ack']
    o.t_install(trial)
    o.g_install(o.MEMBER)
    binding=o.plan(trial)['plan_sha256']
    o.bmic.no_rf(o)
    script=isolate_program(o,trial)
    restart_idle_g(o,trial,script,binding,previous)
    return reused(o,trial)


def restart_idle_g(o,trial,script,binding,previous):
    """One PMU request with the pinned observer. No writes or application loader."""
    import deploy_309 as dep
    o.need(trial in (o.BMIC,o.BOOT_PAIR[1]) and script==isolate_program(o,o.BMIC),
           'unexpected isolated boot target')
    d=trial/'g-isolate'
    dep.owner_guard()
    o.g.require_free_retired_probe()
    d.mkdir(mode=0o700)
    with (d/'restart.tcl').open('xb') as f:
        f.write(script)
    start=time.monotonic_ns()
    o.once(d/'operation.json',dict(plan_sha256=binding,previous=previous,
                                   start_ns=start,script_sha256=o.sha(d/'restart.tcl')))
    o.need(o.read(d/'restart.tcl')==script and o.sha(trial/'plan.json')==binding,'changed reset')
    with o.g.p2_port() as fd,(d/'console.log').open('xb') as log:
        raw=bytearray()
        o.g.collect(fd,raw,.3)
        o.need(not raw,'G no longer quiet')
        args=o.g.probe_command(d/'normal-restart.log',d/'restart.tcl')
        with subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,
                              env=o.environment(trial,'boot')) as proc:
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


def reused(o,trial=TRIAL):
    """G install identity is historical; fresh code markers and the idle BSS are separate."""
    o.absent(trial,'flash3372','first-boot')
    source=o.MEMBER if trial in (o.ORDER,o.BMIC,o.INPUT) else OLD
    old=o.g_install(source)
    d=trial/'g-isolate'
    binding=o.sha(trial/'plan.json')
    op=o.get(d/'operation.json')
    o.need(o.read(d/'restart.tcl')==isolate_program(o,trial),'unexpected G restart')
    o.fields(op,plan_sha256=binding,previous=o.prior(trial)["prior_ack"],script_sha256=o.sha(d/'restart.tcl'))
    receipt=o.get(d/'result.json')
    o.fields(receipt,plan_sha256=binding,exit=0,operation=o.sha(d/'operation.json'),
             uart=o.sha(d/'uart.bin'),log=o.log_proof(d,'boot'))
    o.need(0<op['start_ns']<=receipt['start_rx']<=receipt['stop_rx']-30_000_000_000,
           'short G isolation')
    return dict(reused_from=source.name,flash_sha256=old['flash_sha256'],signed=old['signed'],
                prior_install_sha256=old['events_sha256'],g_reset_sha256=o.sha(d/'result.json'))
