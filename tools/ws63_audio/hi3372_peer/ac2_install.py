#!/usr/bin/env python3
"""One standalone AC2_ORDER T installation. identity, plan and check never access hardware."""
import argparse
import fcntl
from functools import cache
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

sys.dont_write_bytecode = True
SELF = Path(__file__).resolve()
PEER = SELF.parent
ROOT = PEER.parents[2]
ART = ROOT/'artifacts/ws63-audio'
SETUP = ART/'hi3372-ac2-order-setup-20261228'
TRIAL = ART/'hi3372-ac2-order-install-20261228'
BUILD = ART/'build-fangge-media-309-ac2-order-20261228'
SERIAL = '23121309'
SCOPE = [0x230000, 0x3c8000]
SPAN = SCOPE[1]-SCOPE[0]
CONTRACT = 'AC2/HA2 AC2_ORDER T with EO01 G'
PROFILE = 'ac2-order-309-only-v1'
SOURCE = '8109a50edf8340877a83be88b5e4502b8e8b5000'
FROZEN = 'dd2ad364304b573bcab05dec4daafa06a11aa3abf3ff962faed3225564821215'
OLD = ART/'hi3372-member-events-20261228'
BEFORE = '04ac8b4c196bc87b07326076fab0b32d1d19cc2db6cd9ec6f56e2ae560b80093'
ORIGINAL = 'a552eae51740ca02b8738cdabf9ac9bed881a5cf6de3788f09bd35877e9562ec'
REVIEW = 'a45e8c873b0fd3a82176d85115b0ea28b01bfa6b5a85ceb928be4db412e213cc'
ISOLATION = '9adf8cdccf39966c85d21108e12fa946c360a01e971794a9154f891b7a785278'
PRIOR_AP1 = 'ddd65d207773d5e37e0750714df620ec1fce45987a5b0ce855b156b737db05b7'
PRIOR_CFG = '412b6064e46f44dca3fbff38a03a5719762fb017fcddf867226dd57800541053'
PRIOR_FLASH = 'b059bd1e4e961e721fdeec2aa857bf401894671723b01bbcc2378409cf7b2750'
IMPORT = b'[AUDIOCTRL] RF_IMPORT_KAT version=1 public_ac2=1 irq=0'
SHORT = b'[AUDIOCTRL] RF_KAT version=1 status=3855 passed=1 scope=public-Annex-F-AES irq=0'
LONG = b'[AUDIOCTRL] RF_MEDIA_KAT version=1 status=0 body=1 tag=1 body_sha=1 frame_sha=1 cleared=1 passed=1 irq=0'
BOOT = b'[AUDIOCTRL] BOOT ws63-audio-control-node-2 '
PINS = {
    'deploy_309.py':'e3c629c5aa02ed34c9be0c9b4848b4c226b1ef5fcbbb57024a521764937cb076',
    'member_exit.py':'94914a8477872afda310120bbcd3c3f1ec5435ffd0f85eaa362f4e8781e1c46b',
    'observe_3372.py':'b6c9c25888fcc139b5108c1b949ad9328cf666012ecfc05543a139cda1388909',
    'rom_handshake.py':'df3066035ac4024c80d23c6762e73049823cf9fd35cf677a73ce0920d59cfe2f',
    'member_window.py':'940682f1df29ee10f9604b41c0b215479b8e9a7260d9ceafc37858f408072a54',
    'member_events.py':'8b1c516aa7c2c999c4593b359014e5e65272c97640eb2cd32e9b4d1639494fef',
    'early_owner.py':'e6d4fd12ae9c9ea98b0bb7ef2686e7bf1143a2a332494d5b5241230602899996',
    'media_stages_exit.py':'ddc5d34f3f5004f92031a1576bc7cbf6d2c5ac79a4cc83031129e297df7cb492',
    'media_ac2.py':'3a5fb9eb078ff55c4e09d934ad481957f17ab5dcf477a2add2ad1ae396f905e7',
    'media_observe.py':'9f79e6d5b36408274127c9dd432af0f4a7ce5ade901bea9e89ac003429f42d2c'}
HS_PINS = {
    'openocd':'ae5b8790166dee65b170d6e9eed78f062ed97532cfe6b6082ff66ac4494f7228',
    'jlink.cfg':'a3f2d75edf6acb0b2c0f36067b429294e3ea52fc9623f390a2160579b2ff42fd',
    'ws63.cfg':'b08f077260426dcad829dca1e9cb4d08955c7ccdf9a777453aa3060b9a8ff100'}


def pins():
    for name, digest in PINS.items():
        p = PEER/name
        if p.resolve()!=p or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
            raise ValueError('unreviewed dependency '+name)


@cache
def operator():
    # Never load the mutable live tool chain to verify a sealed media receipt.
    pins()
    sys.path.insert(0,str(PEER))
    import deploy_309 as d
    import member_exit as parked
    check(Path(d.__file__)==PEER/'deploy_309.py' and parked.SELF==PEER/'member_exit.py' and
          Path(d.t.__file__)==PEER/'observe_309.py' and Path(d.rf.__file__)==PEER.parent/'coupler_rf.py' and
          d.ROOT==ROOT and d.SERIAL==d.t.SERIAL==SERIAL and d.scope(d.RX_LABEL)==SCOPE and
          d.stock.RX_LABELLED.full==BEFORE and d.stock.ORIGINAL==ORIGINAL and
          parked.TRIAL==OLD and d.t.BOOT==BOOT, 'wrong predecessor')
    return d, parked


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, digest=None):
    check(path.resolve()==path and path.is_file() and path.stat().st_nlink==1, 'wrong file '+path.name)
    data = path.read_bytes()
    check(digest is None or sha(data)==digest, 'changed '+path.name)
    return data


def canonical(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n').encode()


def profile(m, driver):
    d, _ = operator()
    STOCK = d.stock.RX_LABELLED
    old = json.loads(read(STOCK.build/'manifest.json', STOCK.manifest))
    cmd = json.loads(read(STOCK.build/'driver-command.json', STOCK.driver))
    check(cmd['argv'][2]==STOCK.build.name and cmd['cwd']==str(ROOT), 'driver baseline')
    cmd['argv'][2] = BUILD.name
    check(canonical(cmd)==canonical(driver)==canonical(m['driver_command']), 'changed driver options')
    def settings(row):
        return {k:v for k,v in row.items() if k not in ('repository','files','driver_command')}
    expected = dict(settings(old), vendor_receipt_ac2_order_version=1)
    check(canonical(settings(m))==canonical(expected), 'changed protected profile')
    d.match(m, control_node=2, query_media=True, query_native_auth=True, pcm_secure_experiment=True,
          vendor_ac2_version=1, vendor_rx_label_version=1, vendor_receipt_long_version=1,
          vendor_receipt_ac2_order_version=1, pcm_sdu_bytes=320, pcm_period_us=10000)


def candidate():
    d, _ = operator()
    STOCK = d.stock.RX_LABELLED
    raw = read(BUILD/'manifest.json')
    m = json.loads(raw)
    def artifact(name):
        data = read(BUILD/name)
        d.match(m['files'][name], sha256=sha(data), size=len(data))
        return data
    driver = artifact('driver-command.json')
    profile(m, json.loads(driver))
    audit = artifact('query-responder-link-audit.json')
    report = json.loads(audit)
    check(report and all(v is True for v in report.values()), 'link audit')
    elf, signed, pkg = (artifact(k) for k in ('ws63-audio.elf', d.APP, d.PKG))
    check(all(b'[AUDIOCTRL] '+s+b' version=1 ' in elf for s in
              (b'RF_KAT',b'RF_IMPORT_KAT',b'RF_MEDIA_KAT')), 'missing public KAT')
    length = len(signed)
    check(d.rf.peer_announcer_interval(length)==tuple(SCOPE) and
          pkg[132:31940]==read(STOCK.build/d.PKG,STOCK.package)[132:31940] and
          pkg.count(signed)==1 and pkg.find(signed)==31940 and len(pkg)==length+31956,
          'unexpected application span or package')
    full = signed.ljust(SPAN, b'\xff')
    rev = m['repository']['base_commit']
    check(rev==SOURCE and
          sha(signed)!=STOCK.signed and sha(pkg)!=STOCK.package and sha(elf)!=STOCK.elf
          and sha(full)!=STOCK.full, 'wrong revision or predecessor reused')
    return dict(build=BUILD.name, base_commit=rev, manifest=sha(raw), driver=sha(driver), elf=sha(elf),
                signed=sha(signed), package=sha(pkg), link=sha(audit), length=length, full=sha(full),
                vendor_receipt_ac2_order_version=1, application_range=SCOPE, pad=SPAN-length), full


def prior():
    # Only the sealed fault receipt is admissible. It grants no reuse of the old G boot.
    d, parked = operator()
    STOCK = d.stock.RX_LABELLED
    d.match(parked.verify(REVIEW), isolation_manifest=ISOLATION, snapshot_verified=True, probe_exit=0,
          quarantine=True, normal_release=False, same_boot_reuse=False, media_pass=False,
          objects=48, code_witnesses=2, t_accounted=True, t_public_balanced=True,
          t_before_dispatch_cancelled=1, t_after_dispatch_cancelled=0, t_unconfirmed=98)
    d.verify_ap1(d.RX_LABEL, True)
    d.verify_flash(d.RX_LABEL)
    d.verify_boot(d.RX_LABEL)
    d.verify_ap1(d.RX_LABEL, False)
    read(d.RX_LABEL/'flash309/metadata.json', PRIOR_FLASH)
    ap = OLD/'readback309'
    d.match(json.loads(read(ap/'result.json', PRIOR_AP1)), serial=SERIAL, bytes_read=SPAN,
          scope=SCOPE, sha256_read=STOCK.full, signed_image_length=STOCK.length,
          cpu_running_before_and_after=True, whole_range_matches=True, original_309_deployment=d.RX_LABEL.name)
    data = read(ap/'application.bin', STOCK.full)
    check(data==read(STOCK.build/d.APP, STOCK.signed).ljust(SPAN,b'\xff'), 'prior image or pad')
    return data


def frozen():
    info, new = candidate()
    check(sha(canonical(info))==FROZEN, 'unreviewed candidate')
    return info, new


def plan(info):
    check(sha(canonical(info))==FROZEN, 'changed candidate')
    return dict(trial=TRIAL.name, serial=SERIAL, profile=PROFILE, candidate=info,
                candidate_sha256=FROZEN, operator_sha256=sha(read(SELF)), previous_trial=OLD.name,
                previous_t_readback=PRIOR_AP1, previous_g_isolation=ISOLATION, before=BEFORE,
                original_backup=ORIGINAL, scope=SCOPE, installs=1, retries=0, listen_seconds=30,
                fangge_actions=0, iq_captures=0, parent_requested=False, media_session=False,
                uart_commands=0, performance_eligible=False, public_vectors_only=True)


def binding(info):
    p = read(TRIAL/'plan.json')
    check(p==read(SETUP/'install-plan.json')==canonical(plan(info)), 'unbound standalone plan')
    check(not any(os.path.lexists(TRIAL/s) for s in ('observe','observed-3372','passive-transition',
              'passive-inventory','flash3372','hi3372-boot-records','g-isolate','media-abort.json',
              'mode-abort.json','abort.json')), 'not an isolated T installation')
    return sha(p)


def public_kats(raw):
    lines = raw.splitlines()
    check(all(raw.count(token)==lines.count(row)==1 for token,row in
              ((b' RF_KAT ',SHORT),(b' RF_IMPORT_KAT ',IMPORT),(b' RF_MEDIA_KAT ',LONG)))
          and raw.count(BOOT)==1 and raw.index(SHORT)<raw.index(IMPORT)<raw.index(LONG)<raw.index(BOOT)
          and b'RF_COMPARE' not in raw and b'PCMRF' not in raw,
          'missing, repeated, failed or misplaced import test')
    return dict(annex_f_passed=True, public_ac2=True, public_320_passed=True, cleared=True)


def cold_gate(raw):
    d, _ = operator()
    d.t.public_kats(raw)
    tests = public_kats(raw)
    status = d.boot_status(raw)
    started = b'[ACore] sle adv cbk in, event:3 status:0'
    stop = b'[ACore] sle stop announce in, adv_id:1'
    startup = b'[AUDIO] STARTUP '
    check(raw.count(d.t.ANNOUNCE)==raw.splitlines().count(started)==1 and
          (startup not in raw or (raw.count(startup)==1 and raw.index(startup)<raw.index(SHORT) and
                                  startup+b'pcm_startup=ready-gate result=0 ' in raw)) and
          raw.index(d.t.BOOT)<raw.index(d.t.ANNOUNCE)<raw.index(started)<raw.index(stop)
          and not any(s in raw for s in (b'RF_RECEIPTS', b'PARENT_AUTH_', b'PARENT_MATERIAL_',
              b'QUERY_VENDOR_CHILD ', b'SERVICE_CHANNEL_READY ', b'FAULT_TX_FINAL ')),
          'not a single, idle announcer boot')
    return status, tests


def quiet_boot(bound):
    d, _ = operator()
    out = TRIAL/'boot309'
    status, tests = cold_gate(read(out/f'{SERIAL}.uart.bin'))
    check(json.loads(read(out/'devices.json'))=={SERIAL:d.rf.mapping()[SERIAL]} and
          json.loads(read(out/'timeline.json'))==[] and
          canonical(json.loads(read(out/'result.json')))==canonical(dict(status,plan_sha256=bound)),
          'wrong passive boot or receipt')
    return dict(status, **tests)


def physical_gate(info, bound):
    d, parked = operator()
    check(SELF==ROOT/'tools/ws63_audio/hi3372_peer/ac2_install.py' and Path.cwd()==ROOT and
          BUILD==ART/'build-fangge-media-309-ac2-order-20261228' and
          TRIAL==ART/'hi3372-ac2-order-install-20261228' and
          SETUP==ART/'hi3372-ac2-order-setup-20261228', 'wrong installation window')
    pins()
    for path, digest in d.PINS.items():
        d.read(path, digest)
    for name, digest in HS_PINS.items():
        d.read(d.t.HS/name, digest)
    check(binding(info)==bound and frozen()[0]==info, 'changed installation')
    # Includes the pinned CDC1 owner guard with the correct J-Link, UART and G probe.
    parked._owners()


def apdir(pre):
    return TRIAL/('preimage309' if pre else 'readback309')


def marker(pre, bound, nonce):
    check(type(pre) is bool and re.fullmatch('[a-f0-9]{64}',bound) and
          re.fullmatch('[a-f0-9]{32}',nonce), 'bad AP1 lease')
    return 'AC2_ORDER_'+('PREIMAGE_' if pre else '')+'AP1='+bound+'-'+nonce


def ap1_command(pre, tag):
    d, _ = operator()
    out = apdir(pre)
    old = OLD/'readback309'
    cfg = read(old/'readback.cfg', PRIOR_CFG).decode()
    check(cfg.count(str(old/'application.bin'))==cfg.count(' 0x230000 0x198000')==1, 'wrong AP1 extent')
    cfg = cfg.replace(str(old/'application.bin'), str(out/'application.bin'))
    cfg, n = re.subn('echo MEMBER_EVENTS_AP1=[0-9a-f-]+','echo '+tag,cfg)
    check(n==1, 'wrong AP1 template')
    return [str(d.t.HS/'openocd'),'-s',str(d.t.HS),'-f',str(out/'readback.cfg')], cfg.encode()


def ap1_record(pre, info, bound, nonce, expected, data, log, rc):
    d, _ = operator()
    STOCK = d.stock.RX_LABELLED
    tag = marker(pre,bound,nonce)
    lines = log.decode(errors='replace').splitlines()
    events = [s for s in lines if s.startswith(('CODE_BEGIN=','CODE_END=','READBACK_FAILED='))
              or re.match(r'[A-Z0-9_]+_AP1=',s)]
    good = (type(rc) is int and rc==0 and events==['CODE_BEGIN=running',tag,'CODE_END=running']
            and lines.count('Dump image success!')==1 and b'READBACK_FAILED' not in log)
    length = STOCK.length if pre else info['length']
    check(len(expected)==SPAN and sha(expected)==(STOCK.full if pre else info['full']), 'wrong AP1 reference')
    return dict(serial=SERIAL, trial=TRIAL.name, plan_sha256=bound, scope=SCOPE, bytes_read=len(data),
                original_309_deployment=d.RX_LABEL.name if pre else TRIAL.name, nonce=nonce,
                openocd_exit=rc, log_sha256=sha(log), sha256_read=sha(data), signed_image_length=length,
                same_signed_image=data[:length]==expected[:length], erased_pad=data[length:]==b'\xff'*(SPAN-length),
                whole_range_matches=data==expected, original_match=pre and data==expected,
                cpu_running_before_and_after=good)


def verify_ap1(pre, info, bound, expected):
    d, _ = operator()
    out = apdir(pre)
    result = json.loads(read(out/'result.json'))
    cmd, cfg = ap1_command(pre, marker(pre,bound,result['nonce']))
    check(read(out/'readback.cfg')==cfg and json.loads(read(out/'command.json'))==cmd, 'changed AP1 command')
    proof = ap1_record(pre,info,bound,result['nonce'],expected,read(out/'application.bin'),
                       read(out/'openocd.log'),0)
    check(canonical(proof)==canonical(result), 'changed AP1 receipt')
    d.match(proof, whole_range_matches=True, cpu_running_before_and_after=True, bytes_read=SPAN,
          erased_pad=True, same_signed_image=True)
    return proof


def read_ap1(pre, info, bound, expected):
    d, _ = operator()
    out = apdir(pre)
    d.absent(out)
    if not pre:
        quiet_boot(bound)
        verify_flash(info,bound)
    physical_gate(info,bound)
    out.mkdir(mode=0o700)
    nonce = secrets.token_hex(16)
    tag = marker(pre,bound,nonce)
    cmd = d.t.ap1_read_command(SERIAL,{'application':(SCOPE[0],SPAN)},out,read_commands=('echo '+tag,))
    check((cmd,read(out/'readback.cfg'))==ap1_command(pre,tag), 'unexpected AP1 batch')
    d.t.receipt(out/'command.json',cmd)
    with (out/'openocd.log').open('xb') as log:
        rc = subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=210).returncode
    data = read(out/'application.bin') if (out/'application.bin').is_file() else b''
    d.t.receipt(out/'result.json',ap1_record(pre,info,bound,nonce,expected,data,read(out/'openocd.log'),rc))
    physical_gate(info,bound)
    return verify_ap1(pre,info,bound,expected)


def flash_identity(info, bound):
    d, _ = operator()
    return dict(serial=SERIAL, entry='ws63-audio', profile=PROFILE, plan_sha256=bound,
                application_begin=SCOPE[0], application_end=SCOPE[1], image_sha256=info['signed'],
                package_sha256=info['package'], flasher_sha256=d.FLASHER_SHA, preimage_sha256=BEFORE,
                expected_readback_sha256=info['full'], vendor_receipt_ac2_order_version=1,
                prior_preimage_receipt_sha256=sha(read(apdir(True)/'result.json')))


def flash_command(port):
    d, _ = operator()
    old = json.loads(read(d.RX_LABEL/'flash309/metadata.json', PRIOR_FLASH))
    cdc = json.loads(d.read(d.CDC/'flash309/metadata.json', d.PINS[d.CDC/'flash309/metadata.json']))
    reset, flash = old['reset'], old['flash']
    check(reset==cdc['reset'] and reset[0]==str(d.t.HS/'openocd') and flash[0]==str(d.FLASHER)
          and flash[:2]==cdc['flash'][:2] and flash[3:-1]==cdc['flash'][3:-1]
          and re.fullmatch(r'/dev/ttyUSB[0-9]+',port), 'unexpected reset, serial action or port')
    return reset, flash[:2]+[port]+flash[3:-1]+[str(BUILD/d.PKG)]


def verify_flash(info, bound):
    d, _ = operator()
    out = TRIAL/'flash309'
    meta = json.loads(read(out/'metadata.json'))
    d.match(meta, **flash_identity(info,bound), phase='finished', terminal=True, reset_exit=0, flash_exit=0)
    check((meta['reset'],meta['flash'])==flash_command(meta['flash'][2]) and
          json.loads(read(out/'devices.json'))==d.rf.mapping(), 'wrong serial command or mapping')
    check([s for s in read(out/'reset.log').splitlines() if s.startswith(b'RESET_')]==
          [b'RESET_ASSERTED',b'RESET_RELEASED'], 'wrong reset proof')
    log = read(out/'flash.log')
    app = f"ws63-audio-sign.bin @ 0x00230000 ({info['length']} bytes)".encode()
    evidence = (b'CRC verification passed',b'Found 2 partition(s)',app,b'Flashing completed successfully!')
    check(all(log.count(s)==1 for s in evidence) and
          [log.index(s) for s in evidence]==sorted(log.index(s) for s in evidence) and log.count(b' @ 0x')==2 and
          b'loaderboot.bin @ 0x00000000 (31808 bytes) (LoaderBoot)' in log, 'wrong flash evidence')


def install(info, bound, old):
    """Keep the original CDC1 transaction. No retries or flasher timeout."""
    d, _ = operator()
    out = TRIAL/'flash309'
    d.absent(out, TRIAL/'boot309', apdir(False))
    verify_ap1(True,info,bound,old)
    for exe in (d.FLASHER,d.t.HS/'openocd'):
        check(os.access(exe,os.X_OK), 'missing pinned executable')
    physical_gate(info,bound)
    out.mkdir(mode=0o700)
    port = Path(d.rf.mapping(out)[SERIAL]['uart']).resolve(strict=True)
    check(port.is_char_device(), 'unexpected T UART')
    reset, flash = flash_command(str(port))
    meta = dict(**flash_identity(info,bound),reset=reset,flash=flash,phase='prepared',terminal=False)
    def save():
        d.t.receipt(out/'metadata.json',meta)
    reset_log = out/'reset.log'
    with reset_log.open('xb') as log, (out/'flash.log').open('xb') as output:
        save()
        with subprocess.Popen(reset,stdout=log,stderr=subprocess.STDOUT) as pulse:
            meta.update(reset_pid=pulse.pid,phase='awaiting_reset_assertion')
            save()
            while b'RESET_ASSERTED' not in reset_log.read_bytes():
                if pulse.poll() is not None:
                    meta.update(reset_exit=pulse.returncode,phase='reset_assertion_missing',terminal=True)
                    save()
                    raise RuntimeError('reset assertion missing')
                time.sleep(0.02)
            check(pulse.poll() is None and b'RESET_RELEASED' not in reset_log.read_bytes(),'late flash launch')
            with subprocess.Popen(flash,stdout=output,stderr=subprocess.STDOUT) as process:
                meta.update(flash_pid=process.pid,phase='waiting_reset_and_flash')
                save()
                meta.update(reset_exit=pulse.wait(),phase='waiting_flash_terminal')
                save()
                meta.update(flash_exit=process.wait(),phase='finished',terminal=True)
                save()
    check(meta['reset_exit']==meta['flash_exit']==0,'failed reset or transfer')
    d.collect_boot(bound,TRIAL)


def inventory():
    """Fixed set of 19 original evidence files, excluding detached reports and seals."""
    names = ['plan.json']
    for folder in ('preimage309','readback309'):
        names += [folder+'/'+s for s in ('application.bin','command.json','openocd.log','readback.cfg','result.json')]
    names += ['flash309/'+s for s in ('devices.json','flash.log','metadata.json','reset.log')]
    names += ['boot309/'+s for s in (SERIAL+'.uart.bin','devices.json','result.json','timeline.json')]
    return {s:sha(read(TRIAL/s)) for s in names}


def finish(info, bound, old, new):
    before = verify_ap1(True,info,bound,old)
    verify_flash(info,bound)
    boot = quiet_boot(bound)
    after = verify_ap1(False,info,bound,new)
    check(before['nonce']!=after['nonce'] and binding(info)==bound, 'reused lease or changed plan')
    return dict(trial=TRIAL.name, serial=SERIAL, plan_sha256=bound, complete_readback=True,
                image=info['signed'], package_sha256=info['package'], readback_sha256=after['sha256_read'],
                verified_scope=SCOPE, candidate_and_package_contract=CONTRACT, public_vectors=boot,
                prior_g_quarantine=True, media_assessed=False, iq_captures=0, evidence=inventory())


def execute(step):
    check(step in ('identity','plan','preimage','install','check'), 'wrong action')
    if step=='identity':
        info,_ = candidate()
        return dict(identity=info,identity_sha256=sha(canonical(info)))
    info,new = frozen()
    if step=='plan':
        return plan(info)
    if step=='check':
        return finish(info,binding(info),prior(),new)
    d, _ = operator()
    with (PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        d.absent(TRIAL/'flash309', TRIAL/'boot309', apdir(False), SETUP/'install-check.json')
        bound, old = binding(info), prior()
        if step=='preimage':
            return read_ap1(True,info,bound,old)
        install(info,bound,old)
        read_ap1(False,info,bound,new)
        return finish(info,bound,old,new)


def media_receipt(expected_sha256=None):
    """Read-only T evidence. A later window can pin its detached check receipt independently."""
    raw = read(SETUP/'install-check.json',expected_sha256)
    result = json.loads(raw)
    info = json.loads(read(TRIAL/'plan.json'))['candidate']
    bound = binding(info)
    check(canonical(result)==raw and result['evidence']==inventory(), 'changed original installation evidence')
    check(result['trial']==TRIAL.name and result['serial']==SERIAL and result['plan_sha256']==bound
          and result['complete_readback'] is True and result['prior_g_quarantine'] is True
          and result['media_assessed'] is False and result['iq_captures']==0, 'unconfirmed installation')
    for name, key in (('manifest.json','manifest'),('ws63-audio.elf','elf'),('driver-command.json','driver'),
                      ('query-responder-link-audit.json','link'),('ws63-audio-app.fwpkg','package')):
        read(BUILD/name,info[key])
    image = read(BUILD/'ws63-audio-sign.bin',info['signed'])
    check(len(image)==info['length'] and read(apdir(False)/'application.bin',info['full'])==
          image.ljust(SPAN,b'\xff') and read(apdir(True)/'application.bin',BEFORE)==
          read(OLD/'readback309/application.bin',BEFORE), 'wrong application or pad')
    uart = read(TRIAL/'boot309'/f'{SERIAL}.uart.bin')
    boot = json.loads(read(TRIAL/'boot309/result.json'))
    check(boot.pop('plan_sha256')==bound and boot['uart_sha256']==sha(uart) and boot['confirmed'] is True
          and boot['parent_timeout_stage']==14 and boot['connection_seen'] is False
          and boot['stop_callback'] is boot['removal_callback'] is True and
          canonical(dict(boot,**public_kats(uart)))==canonical(result['public_vectors']), 'cold startup evidence')
    proof = dict(image=info['signed'],package_sha256=info['package'],readback_sha256=info['full'],
                 verified_scope=SCOPE,candidate_and_package_contract=CONTRACT)
    check(all(result[k]==v for k,v in proof.items()), 'wrong T identity')
    return proof


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('step', choices=('identity','plan','preimage','install','check'))
    args = cli.parse_args()
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(execute(args.step)))
