"""Freeze the two single-START arms. Install only on the coupled 309.

The historical fault and the cold G recovery are separate from both new
sessions. No device retries; check and before-restore only replay records.
"""
import fcntl
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

HERE=Path(__file__).resolve()
PEER=HERE.parent
sys.path[:0]=[str(PEER),str(PEER.parent)]
import same_member_install as shared
from same_member_install import old, d, ART, SERIAL, ROOT, check, canonical, sha, read, STEPS
import boot_ab_restore as recovery
import boot_task_309 as tasks

BASE=recovery.BASE
ARMED=BASE/'armed.sha256'
FROZEN=BASE/'pair.json'
A,B=(ART/f'hi3372-boot-{k}-20261228' for k in 'ab')
TRIALS=(A,B)
SOURCE='bfb0a6b8444950409d0af03375136db0a8437dd4'
MANIFESTS={
    A:'1f07b00d245da3fe726f1a3fee3b11686cdd9050537a5f6273ce2fbf62fff6c3',
    B:'c8cab2bb19694bd65ba3d8897a2b932db7c7e588198d077d6933310c9377de60'}
BEFORE=shared.TRIAL/'readback309/application.bin'
ISOLATED=ART/'hi3372-same-member-quarantine-20261228'
PHASE=ART/'hi3372-32-plus-4-20261228/scope.json'
G=recovery.g
SCOPE=old.SCOPE
SPAN=old.SPAN
TOTAL=shared.TOTAL
DRIVER_SHA='e49ada2cdc1c7da857d95d28c7e6ce23ab19202b083abf32f42828c0862f2519'
GUARD='919fd91f6b8e97fa19fc6a0d736ee10d6846b849bef8e4bfa296056832625bce'


def get(p):
    return json.loads(read(p))


def once(path,record):
    with path.open('xb') as f:
        f.write(canonical(record))


def arm(trial):
    return 'ab'[TRIALS.index(trial)]


def build(trial):
    return ART/f'build-fangge-media-309-paired-boot-{arm(trial)}-20261228'


def image(trial):
    """The manifest pins the package, signed prefix, boot table and each ELF."""
    directory=build(trial)
    m=json.loads(read(directory/'manifest.json',MANIFESTS[trial]))
    def data(name):
        item=m['files'][name]
        raw=read(directory/name,item['sha256'])
        check(len(raw)==item['size'],'bad file size '+name)
        return raw
    d.match(m,control_node=2,query_media=True,query_native_auth=True,
            vendor_bmic_input_version=1,vendor_ac2_version=1,vendor_rx_guard_version=1,
            vendor_rx_label_version=1,vendor_flush_first_version=1,vendor_query_rx_map_version=1,
            pcm_body_controller_version=0,pcm_body_periodic_version=0)
    check(m['repository']['base_commit']==SOURCE and
          m.get('sle_only_boot_version',0)==(2 if trial==B else 0) and
          not m.get('query_restart_version'),'non-paired firmware')
    args=json.loads(read(old.TIMING.BUILD/'driver-command.json',DRIVER_SHA))['argv']
    args[2]=directory.name
    if trial==B:
        args.append('--sle-only-boot')
    check(m['driver_command']['argv']==json.loads(data('driver-command.json'))['argv']==args,
          'unexpected build options')
    linked=json.loads(data('query-responder-link-audit.json'))
    check(len(linked)==47 and all(x is True for x in linked.values()),'query link coverage')
    check(json.loads(data('boot-tasks-link-audit.json'))['sle_only'] is (trial==B),'startup mismatch')
    data('ws63-audio.elf')
    app,pkg,loader=map(data,(d.APP,d.PKG,'loaderboot.bin'))
    check(len(app)==(1667072 if trial==A else 1667008) and
          d.rf.peer_announcer_interval(len(app))==tuple(SCOPE)==(0x230000,0x3c7000) and
          pkg[31940:-16]==app and len(loader)==31808 and pkg[116:31924]==loader and
          pkg[116:31940]==read(old.TIMING.BUILD/d.PKG,old.TIMING.PACKAGE)[116:31940] and
          pkg.count(loader)==pkg.count(app)==1,'not the authorised application')
    return app,m


def profile(trial):
    x=read(BEFORE,shared.WHOLE)
    check(len(x)==TOTAL==0x19a000 and sha(x[SPAN:])==GUARD,'previous 309 span')
    if trial==B:
        x=image(A)[0]+x[SPAN:]
    app,m=image(trial)
    y=app.ljust(SPAN,b'\xff')+x[SPAN:]
    rec=shared.Readback(trial,'BOOT_'+arm(trial).upper(),SPAN,sha(x),sha(y),TOTAL,sha(x))
    c=dict(boot_arm=arm(trial),sle_only_boot_version=m.get('sle_only_boot_version',0),
           plan_scope='single START, normal G, no second session within a boot',trial=trial.name,
           build=build(trial).name,serial=SERIAL,manifest=MANIFESTS[trial],source=SOURCE,
           preimage=sha(x),application=sha(y[:SPAN]),signed=sha(app),length=len(app),
           package=m['files'][d.PKG]['sha256'],elf=m['files']['ws63-audio.elf']['sha256'],
           application_scope=SCOPE,read_scope=shared.READ_SCOPE,guard_sha256=GUARD,
           expected_readback=sha(y))
    return SimpleNamespace(TRIAL=trial,BUILD=build(trial),before=x,after=y,ap=rec,plan=c)


def fault_gate():
    from boot_ab_quiet import check as parked
    rows=read(ISOLATED/'SHA256SUMS','3a5065e30f04f7389ce974c06fda0896975a1369b4f28b7ef5664a704a84f981')
    check(len(rows.splitlines())==79,'lost parking record')
    for row in rows.decode().splitlines():
        h,rel=row.split('  ./')
        read(ISOLATED/rel,h)
    p=parked()
    check(p['stable_terminal'] and p['cpu_returned'] and not p['reuse'] and
          not p['normal_release'] and p['owner_state']['icb.credit']==16,'G not parked')


def contract():
    p,q=(profile(trial) for trial in TRIALS)
    check(p.after==q.before and p.TRIAL!=q.TRIAL and p.BUILD!=q.BUILD,'wrong sequencing')
    cards=read(PHASE,'2431277bd048d479fa9663a8830ac6dd779ae62a0830d6fdb448bc8d04ccbc0c')
    return dict(order=[p.plan,q.plan],arm_rounds=1,retry=0,source_frames=300,nominal_source_us=3000000,
                observation_s=30,rx_lead_us=400000,period_us=10000,bytes_pcm=320,format='16k s16le mono',
                protected=True,rx_cache_us=60000,dispatch_gate_us=2000,unchanged='r1, credit, PHY, slots, security, PCM checks',
                g_signed=recovery.SIGNED,g_restore=recovery.RESTORE,g_readback=recovery.FULL,
                controller='79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36',
                roles='FangGe G / WS63 23121309 T',success='independent application, content, consumption, release and RF verdicts',
                stop='one attempt per arm; inhibit B on unsafe retirement, missing identity or failed instrument restoration',
                prior_release=False,reuse=False,phase_scoring=sha(cards),full_acceptance=False,
                dual_iq=dict(manual_db=[40,0],arm_captures=1,center_hz=2441000000,rate=16000000,
                             bandwidth_hz=10000000,scans=33554432,trigger_delay_ns=450000000))


def seal():
    # Bind transport files independently of the later observer code freeze.
    paths=set(d.PINS)|{d.t.HS/f for f in old.prev.HS_PINS}
    paths.update((BEFORE,FROZEN,PHASE,HERE,ISOLATED/'SHA256SUMS',G.LOADER,G.STOCK,
                  G.PACK/'restore.fwpkg',G.IMAGE,G.BASE,G.BEFORE,G.OWNERS,
                  G.INSTALL/'flash3372/after.bin',old.TIMING.BUILD/'driver-command.json'))
    paths.update(PEER/f for f in ('same_member_install.py','bmic_install.py','deploy_309.py','ac2_install.py',
        'boot_ab_quiet.py','boot_ab_restore.py','boot_ab_restore.sh','same_member_g.py','rom_handshake.py',
        'rom_loader.py','loader_boot.py','loader_download.py','loader_upload.py'))
    import media_observe as o
    paths.update(f for f in o.PINS if f.name in ('openocd','cmsis-dap.cfg','hi3372.cfg'))
    for trial in TRIALS:
        paths.update(build(trial)/n for n in ('manifest.json',d.APP,d.PKG,'ws63-audio.elf',
            'query-responder-link-audit.json','boot-tasks-link-audit.json','driver-command.json'))
    return ''.join(f'{d.sha(d.read(f))}  {f}\n' for f in sorted(paths)).encode()


def freeze():
    d.absent(ARMED,FROZEN,A,B,recovery.INSTALL,BASE/'media-abort.json')
    fault_gate()
    old.verify_timing_operators()
    recovery.artifacts()
    tables=tasks.pair_table(*(tasks.linked(build(t)) for t in TRIALS))
    check(tables['table_matches'],'boot pair mismatch')
    pair=contract()
    once(FROZEN,pair)
    with ARMED.open('xb') as out:
        out.write(seal())
    return dict(bound=binding(),plan=pair)


def binding():
    old.verify_timing_operators()
    check(read(ARMED)==seal() and canonical(contract())==read(FROZEN),'changed A/B transport')
    return sha(read(ARMED))


def preimages(p,bound,*,live=False):
    pair=[shared.command_check(step,bound,p.before,live=live,target=p.ap) for step in STEPS[:2]]
    check(pair[0]['nonce']!=pair[1]['nonce'] and pair[0]['sha256_read']==pair[1]['sha256_read']==p.ap.before,
          '309 preimages differ')
    return pair


def transfer(p,bound,port):
    """The called flasher must consume exactly this arm, never a previous default."""
    c=p.plan
    pre=preimages(p,bound)
    reset,flash=old.command(port,p)
    check(port==flash[2] and p.BUILD==build(p.TRIAL) and flash[-1]==str(p.BUILD/d.PKG) and
          read(Path(flash[-1]),c['package'])[31940:-16]==read(p.BUILD/d.APP,c['signed']) and
          c['serial']==SERIAL==d.SERIAL==d.t.SERIAL=='23121309' and
          sha(p.after)==p.ap.after==c['expected_readback'] and
          sha(p.after[:SPAN])==c['application'] and sha(p.after[SPAN:])==GUARD,'wrong 309 transfer')
    return dict(serial=SERIAL,profile=p.ap.tag,plan_sha256=bound,reset=reset,flash=flash,
                application_begin=SCOPE[0],application_end=SCOPE[1],read_scope=shared.READ_SCOPE,
                preimage_sha256=p.ap.before,image_sha256=c['signed'],package_sha256=c['package'],
                flasher_sha256=d.FLASHER_SHA,expected_readback_sha256=p.ap.after,
                preimages=[sha(canonical(r)) for r in pre])


def check_flash(p,bound):
    shared.flash_evidence(p.TRIAL/'flash309',p.plan['length'],lambda port:transfer(p,bound,port))
    boot=old.verify_boot(bound,t=p)
    uart=read(p.TRIAL/'boot309'/f'{SERIAL}.uart.bin')
    check(b'QUERY_RESTART ' not in uart and
          b'[AUDIOPCM] BOOT ws63-audio-pcm-session-1 node=2 bytes=320 period_us=10000 buffer_us=60000 duration_us=3000000 security=required' in uart,
          'wrong single-session boot')
    return boot


def verified(trial,bound):
    p=profile(trial)
    boot=check_flash(p,bound)
    a,b=preimages(p,bound)
    c=shared.command_check(STEPS[-1],bound,p.after,target=p.ap)
    check(c['nonce'] not in (a['nonce'],b['nonce']) and a['guard_page']==b['guard_page']==c['guard_page']==GUARD
          and c['application_sha256']==p.plan['application'],'309 readback')
    return dict(**p.plan,boot=boot,complete_readback=True,plan_sha256=bound,
                t_result_sha256=sha(read(trial/STEPS[-1]/'result.json')),
                t_signed_sha256=p.plan['signed'],t_flash_sha256=p.ap.after)


def verified_install(trial,bound):
    expected=verified(trial,bound)
    check(canonical(expected)==read(trial/'installed.json'),'309 installation receipt')
    return expected


def launch(trial,step,bound):
    check(Path.cwd()==ROOT and sys.flags.isolated and sys.dont_write_bytecode and
          HERE==ROOT/'tools/ws63_audio/hi3372_peer/boot_ab.py' and trial.resolve()==trial and
          step in ('preimage','install'),'wrong deploy context')
    d.absent(BASE/'media-abort.json',trial/'observed-3372',trial/'observe',trial/'flash309',
             trial/'boot309',trial/STEPS[-1],trial/'installed.json')
    if trial==A:
        d.absent(B,recovery.INSTALL)
        fault_gate()
    else:
        from boot_ab_media import allow_b
        allow_b()
    p=profile(trial)
    if step=='preimage':
        trial.mkdir(mode=0o700)
        return preimages(p,bound,live=True)
    d.owner_guard()
    meta=transfer(p,bound,old.serial_target())
    check(binding()==bound,'changed during preflight')
    out=trial/'flash309'
    out.mkdir(mode=0o700)
    d.rf.mapping(out)
    d._serial_transfer(out,dict(meta,phase='prepared',terminal=False))
    d.collect_boot(bound,trial)
    check_flash(p,bound)
    shared.command_check(STEPS[-1],bound,p.after,live=True,target=p.ap)
    result=verified(trial,bound)
    once(trial/'installed.json',result)
    return result


def execute(action):
    if action=='freeze':
        return freeze()
    if action=='plan':
        return contract()
    bound=binding()
    if action=='before-restore':
        d.absent(recovery.INSTALL,BASE/'media-abort.json',A/'hi3372-boot-records',A/'observe',B)
        fault_gate()
        return verified_install(A,bound)
    op,letter=action.split('-')
    check(letter in ('a','b'),'no such arm')
    trial=TRIALS['ab'.index(letter)]
    return verified_install(trial,bound) if op=='check' else launch(trial,op,bound)


if __name__=='__main__':
    check(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'use python3 -IB with one action')
    os.umask(0o077)
    with (PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        sys.stdout.buffer.write(canonical(execute(sys.argv[1])))
