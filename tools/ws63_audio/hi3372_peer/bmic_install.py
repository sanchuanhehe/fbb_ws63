"""Replay the previous BMIC_INPUT and install only the pinned timing follower on 309.

Only preimage and install touch hardware. No reset of G, IQ collection,
pairing, recovery, writes outside the application or automatic retry.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from dataclasses import dataclass

SELF = Path(__file__).resolve()
sys.path.insert(0, str(SELF.parent))
import ac2_install as prev
import deploy_309 as d
from ac2_install import ART, ROOT, SERIAL, canonical, check, read, sha

SETUP = ART/'hi3372-bmic-input-setup-20261228'
TRIAL = ART/'hi3372-bmic-input-install-20261228'
BUILD = ART/'build-fangge-media-309-bmic-input-20261228'
SOURCE = '12601387d1ac3788cf61f73b689a65b99ad90816'
MANIFEST = 'f44c3b05812fa0aac0246f9cbcfe82c83aeb2e1bf164c950e4d0c30451b23ce1'
IMAGE = 'd801496824131d93961e75bb824e7a50ad63ef517b007179cd9b1b93ea91defc'
PACKAGE = 'eb2bd3d26e625eb6a801ebca9947fce9ffea9a2247d4285c120d3584c1f4312a'
ELF = '5a89e8871cbfa3043ec8f557b95d4732081c3fdc189e86a0c0f1d3febd3f631e'
BEFORE = '8452e6c9cd112e0b4db530233ee75766baa103bdc4ffc71187f6db0c3aae7321'
AFTER = 'e2c6d253badeaec33aa02706b49a22a4b267d7195744e0b0b6a4cc7612948549'
WHOLE = 'd4a94f38850c724581cd7ff0956355533bfaaccbf64d61d45c3c71efd5385aa0'
QUARANTINE = '74aff9cc6cc3f2c36f3600c11bc746cdd110b8b4138444674beb414af9d24e61'
ISOLATION = '45c9ff99dd727a164f4f6edb41bd315e04026d64c54ddcbbc832ca704208f61e'
SCOPE = [0x230000, 0x3c7000]
SPAN = SCOPE[1]-SCOPE[0]
READ_SCOPE = [SCOPE[0], 0x3c8000]
TOTAL = READ_SCOPE[1]-READ_SCOPE[0]
LENGTH = 1665536
PROFILE = 'bmic-input-309-only-v1'



@dataclass(frozen=True)
class Timing:
    SETUP: Path = ART/'hi3372-bmic-timing-bound-setup-20261228'
    TRIAL: Path = ART/'hi3372-bmic-timing-bound-install-20261228'
    BUILD: Path = ART/'build-fangge-media-309-bmic-timing-20261228'
    SOURCE: str = 'd9c4fd5afa5a19df778b27c8d021366facc75155'
    MANIFEST: str = '42b197be2304f8f71f10c74b304013a01f19d2a5a96cc943220400968e87c5ee'
    IMAGE: str = '961a2921a18d3dfa89ec3c67152f1747430909e7f8b3d5f7b0456a84668c3d73'
    PACKAGE: str = 'c755813f0caccbc42b498f5f7ad9285057c9f8debd021f74c567b7032763631a'
    ELF: str = '7cdff76585cc21cda67ac705c469d70b5a56bea88ffbef0c130d16cab74a8fb9'
    BEFORE: str = WHOLE
    AFTER: str = '6483acf65d95870acfc7070308297c271fed9982c939366f09fdbe606568a37f'
    WHOLE: str = 'bb48703504e181651f37799e670c6f76d129a0503a3b8feb67a3954d2387d7ab'
    LENGTH: int = 1666816
    PROFILE: str = 'bmic-timing-bound-309'


TIMING = Timing()
ARCHIVED = sys.modules[__name__]
V8_OPERATOR = SETUP/'install-release/tools/ws63_audio/hi3372_peer/bmic_install.py'
V8_SHA = '280536ea6bcb7c30f273ac28e1451102d852bf316a80fd564e5d2b9a9a432135'
PREVIOUS_RESULT = ART/'hi3372-bmic-input-result-20261228'
PAIRED = '641bf8cbf81d446c607fcd66659767e45998ff9f66f9cb5119751add3b4e276b'
TERMINAL = '2d145f3713471655e3da1d6c1698d857f8567cf6f9fa5579ac82de94f0d95b6f'
FAILED = ART/'hi3372-bmic-timing-install-20261228'
FAILURE_SEAL = '15d9d5fac747e8390760fd7b43f430c89f9eaaf6a3a78da48e067c693afdbbcb'


def prior_release():
    # Never infer release from the original process return code or a media total.
    paired = json.loads(read(PREVIOUS_RESULT/'paired.json', PAIRED))
    final = json.loads(read(PREVIOUS_RESULT/'terminal-verified.json', TERMINAL))
    d.match(paired,trial='hi3372-bmic-input-20261228',release_verified=True,
            original_gate=False,overall='FAIL')
    d.match(paired['credit'],t_free=2,t_collected=300,g_free=16,g_returned=300)
    d.match(final,stage='retired',snapshot_verified=True,g_parent_down=True,
            original_window_gate=False,decode_error=None)
    read(ART/paired['trial']/'observed-3372/result.json',final['receipt'])
    # A previous command selected the old package despite carrying the new plan id.
    # Check the failed transaction, but never use it as a successful installation.
    for line in read(FAILED/'SHA256SUMS',FAILURE_SEAL).decode().splitlines():
        digest, name = line.split('  ',1)
        read(FAILED/name,digest)
    failed = json.loads(read(FAILED/'flash309/metadata.json'))
    d.match(failed, serial=SERIAL,phase='finished',terminal=True,reset_exit=0,flash_exit=0,
            profile=PROFILE, image_sha256=IMAGE, package_sha256=PACKAGE,
            plan_sha256=sha(read(FAILED/'plan.json')))
    check(failed['flash'][-1]==str(BUILD/d.PKG) and not (FAILED/'readback309').exists(),
          'unexpected previous command')
    d.match(json.loads(read(FAILED/'boot309/result.json')),confirmed=True,connection_seen=False,
            stop_callback=True,removal_callback=True,primary_requests=0,authentication_events=0,
            uart_sha256=sha(read(FAILED/'boot309'/f'{SERIAL}.uart.bin')))
    return dict(prior_duplex=PAIRED,prior_terminal=TERMINAL,prior_wrong_package=FAILURE_SEAL)


def images(t=ARCHIVED):
    check(t is ARCHIVED or t is TIMING, "unregistered deployment")
    m = json.loads(read(t.BUILD/'manifest.json', t.MANIFEST))
    def artifact(name):
        raw = read(t.BUILD/name)
        d.match(m['files'][name], sha256=sha(raw), size=len(raw))
        return raw
    d.match(m, vendor_bmic_input_version=1, vendor_ac2_version=1,
            vendor_ccm_selector_version=2, vendor_rx_guard_version=1,
            pcm_body_controller_version=0, pcm_body_periodic_version=0)
    check(m['repository']['base_commit']==t.SOURCE, 'wrong source')
    argv = json.loads(artifact('driver-command.json'))['argv']
    if t is TIMING:
        d.match(m,vendor_flush_first_version=1,vendor_query_rx_map_version=1)
        ref = json.loads(read(BUILD/'manifest.json', MANIFEST))
        args = json.loads(read(BUILD/'driver-command.json',ref['files']['driver-command.json']['sha256']))['argv']
        check(args[2]==BUILD.name and argv==args[:2]+[t.BUILD.name]+args[3:]+['--vendor-flush-first'],
              'timing build changed more than the observation switch')
    check(argv[2]==t.BUILD.name and '--vendor-bmic-input' in argv and
          {'--pcm-secure','--query-media','--vendor-ac2','--query-native-auth'} <= set(argv)
          and not set(argv).intersection(('--vendor-receipt','--vendor-parent-iv')), 'wrong mode')
    audit = json.loads(artifact('query-responder-link-audit.json'))
    check(len(audit)==47 and all(x is True for x in audit.values()), 'link evidence')
    image, package, elf = map(artifact, (d.APP,d.PKG,'ws63-audio.elf'))
    check((sha(image),sha(package),sha(elf))==(t.IMAGE,t.PACKAGE,t.ELF)
          and len(image)==t.LENGTH and d.rf.peer_announcer_interval(t.LENGTH)==tuple(SCOPE)
          and package[132:31940]==read(prev.BUILD/d.PKG)[132:31940]
          and package.count(image)==1 and package.find(image)==31940
          and len(package)==t.LENGTH+31956, 'wrong image, loader or span')
    previous = TRIAL if t is TIMING else prev.TRIAL
    old = read(previous/'readback309/application.bin', t.BEFORE)
    new = image.ljust(SPAN, b'\xff') + old[SPAN:]
    check(len(old)==TOTAL and len(old[SPAN:])==4096 and sha(new[:SPAN])==t.AFTER
          and sha(new)==t.WHOLE, 'unexpected prior page or padding')
    return old,new


def verify_timing_operators():
    """Run at freeze and immediately before hardware use. No device opens here."""
    read(prev.SELF,'befcdbfb564048231f3b7b440b8fc288c81004641ee2647aa0802e7c0baf1394')
    op = read(prev.PEER/'deploy_309.py','895291af8591d495eec6a949b2894aa83ebdefd34b98565f8a4ce26a93b1bb6e')
    for path,pin in d.PINS.items():
        d.read(path,pin)
    for name,pin in prev.HS_PINS.items():
        d.read(d.t.HS/name,pin)
    return sha(op)


def plan(t=ARCHIVED):
    if t is TIMING:
        evidence = dict(prior_release(),transfer_operator=verify_timing_operators())
        operator = sha(read(SELF))
    else:
        check(t is ARCHIVED,'unregistered plan')
        operator = sha(read(V8_OPERATOR,V8_SHA))
        evidence = dict(quarantine=QUARANTINE)
        quarantine = json.loads(read(t.SETUP/'fault-quarantine.json', QUARANTINE))
        d.match(quarantine, isolation_manifest=ISOLATION, snapshot_verified=True, quarantine=True,
                normal_release=False, media_pass=False, same_boot_reuse=False, g_parent_down=True,
                t_selected_references_drained=True, t_watch_retired=True, t_final_credits=2)
    return dict(trial=t.TRIAL.name, serial=SERIAL, profile=t.PROFILE, base_commit=t.SOURCE, manifest=t.MANIFEST,
                build=t.BUILD.name, signed=t.IMAGE, package=t.PACKAGE, elf=t.ELF, length=t.LENGTH, pad=SPAN-t.LENGTH,
                application_scope=SCOPE, read_scope=READ_SCOPE, preimage=t.BEFORE, application=t.AFTER,
                expected_readback=t.WHOLE, unchanged_tail=TOTAL-SPAN, **evidence,
                operator=operator, listen_seconds=30, installs=1, retries=0, iq_captures=0,
                fangge_actions=0, media_session=False)


def binding(t=ARCHIVED):
    raw = canonical(plan(t))
    check(raw==read(t.TRIAL/'plan.json')==read(t.SETUP/'install-plan.json'), 'unbound installation')
    return sha(raw)


def guard(bound,t=ARCHIVED):
    check(t is TIMING,"archived deployment is read only")
    check(sys.flags.isolated and sys.dont_write_bytecode and ROOT==Path.cwd()
          and SELF==prev.PEER/'bmic_install.py' and Path(__file__).absolute()==SELF
          and t.TRIAL.resolve()==t.TRIAL and t.SETUP.resolve()==t.SETUP and t.BUILD.resolve()==t.BUILD
          and SERIAL==d.SERIAL==d.t.SERIAL=='23121309' and binding(t)==bound, 'wrong operator')
    # binding(t) above has revalidated the complete operator set.
    images(t)
    d.owner_guard()


def apdir(pre,t=ARCHIVED):
    return t.TRIAL/('preimage309' if pre else 'readback309')


def ap1_command(pre,bound,nonce,t=ARCHIVED):
    check(type(pre) is bool and re.fullmatch('[a-f0-9]{64}',bound)
          and re.fullmatch('[a-f0-9]{32}',nonce), 'bad operation id')
    out = apdir(pre,t)
    tag = ('BMIC_TIMING_' if t is TIMING else 'BMIC_INPUT_')+('PREIMAGE_' if pre else '')+'AP1='+bound+'-'+nonce
    old = prev.TRIAL/'readback309'
    cfg = read(old/'readback.cfg','38b728e77f417422a481c8712683c8a16ded662db7013d0fa59aaa8cd0105d58').decode()
    check(cfg.count(str(old/'application.bin'))==cfg.count(' 0x230000 0x198000')==1,'extent')
    cfg,n = re.subn('echo AC2_ORDER_AP1=[0-9a-f-]+','echo '+tag,
                    cfg.replace(str(old/'application.bin'),str(out/'application.bin')))
    check(n==1,'wrong marker')
    cmd = [str(d.t.HS/'openocd'),'-s',str(d.t.HS),'-f',str(out/'readback.cfg')]
    return tag,cmd,cfg.encode()


def proof(pre,bound,nonce,expected,raw,log,rc,t=ARCHIVED):
    tag = ap1_command(pre,bound,nonce,t)[0]
    lines = log.decode(errors='replace').splitlines()
    events = [x for x in lines if x.startswith(('CODE_BEGIN=','CODE_END=','READBACK_FAILED='))
              or re.match('[A-Z0-9_]+_AP1=',x)]
    valid = (type(rc) is int and rc==0 and events==['CODE_BEGIN=running',tag,'CODE_END=running']
             and lines.count('Dump image success!')==1 and b'READBACK_FAILED' not in log)
    size = (LENGTH if t is TIMING else 1670208) if pre else t.LENGTH
    end = TOTAL if pre and t is ARCHIVED else SPAN
    check(len(expected)==TOTAL and sha(expected)==(t.BEFORE if pre else t.WHOLE), 'wrong witness')
    return dict(serial=SERIAL, trial=t.TRIAL.name, plan_sha256=bound, nonce=nonce, preimage=pre,
                scope=READ_SCOPE, application_scope=READ_SCOPE if end==TOTAL else SCOPE,
                bytes_read=len(raw), signed_image_length=size, openocd_exit=rc, log_sha256=sha(log),
                sha256_read=sha(raw), application_sha256=sha(raw[:end]), cpu_running_before_and_after=valid,
                whole_range_matches=raw==expected, same_signed_image=raw[:size]==expected[:size],
                erased_pad=raw[size:end]==b'\xff'*(end-size),
                preserved_page=raw[SPAN:]==expected[SPAN:], page_sha256=sha(raw[SPAN:]))


def ap1(pre,bound,expected,live=False,*,t=ARCHIVED):
    out = apdir(pre,t)
    if live:
        d.absent(out)
        guard(bound,t)
        out.mkdir(mode=0o700)
        nonce = secrets.token_hex(16)
        tag,cmd,cfg = ap1_command(pre,bound,nonce,t)
        actual = d.t.ap1_read_command(SERIAL,{'application':(SCOPE[0],TOTAL)},out,read_commands=('echo '+tag,))
        check((cmd,cfg)==(actual,read(out/'readback.cfg')), 'unexpected AP1 command')
        d.t.receipt(out/'command.json',cmd)
        with (out/'openocd.log').open('xb') as log:
            rc = subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=210).returncode
        data = read(out/'application.bin') if (out/'application.bin').is_file() else b''
        d.t.receipt(out/'result.json',proof(pre,bound,nonce,expected,data,read(out/'openocd.log'),rc,t))
        d.owner_guard()
    result = json.loads(read(out/'result.json'))
    nonce = result['nonce']
    _,cmd,cfg = ap1_command(pre,bound,nonce,t)
    check((cfg,cmd)==(read(out/'readback.cfg'),json.loads(read(out/'command.json'))), 'altered batch')
    actual = proof(pre,bound,nonce,expected,read(out/'application.bin'),read(out/'openocd.log'),0,t)
    check(canonical(result)==canonical(actual), 'changed readback receipt')
    d.match(actual,whole_range_matches=True,bytes_read=TOTAL,same_signed_image=True,
            erased_pad=True,preserved_page=True,cpu_running_before_and_after=True)
    return actual


def command(port,t):
    old = json.loads(read(prev.TRIAL/'flash309/metadata.json',
                          '08e084322d8bc5bb0fd6e575c10b9d47f9da5f6bb2d8cd83602fcef248244782'))
    reset,flash = old['reset'],old['flash']
    check(port==flash[2] and reset[0]==str(d.t.HS/'openocd') and flash[0]==str(d.FLASHER)
          and flash[-1]==str(prev.BUILD/d.PKG) and 'adapter serial 23121309;' in reset[6],
          'unexpected serial path, previous package or probe')
    return reset,flash[:-1]+[str(t.BUILD/d.PKG)]


def flash_record(bound,port,t):
    reset,flash = command(port,t)
    return dict(serial=SERIAL, profile=t.PROFILE, plan_sha256=bound, reset=reset, flash=flash,
                application_begin=SCOPE[0], application_end=SCOPE[1], read_scope=READ_SCOPE,
                preimage_sha256=t.BEFORE, image_sha256=t.IMAGE, package_sha256=t.PACKAGE,
                flasher_sha256=d.FLASHER_SHA, expected_readback_sha256=t.WHOLE,
                preimage_receipt=sha(read(apdir(True,t)/'result.json')))


def prepare_flash(bound, port, t):
    """Last barrier before creating flash309 or starting either subprocess."""
    check(t is TIMING and binding(t)==bound,'unbound or archived transfer')
    p = json.loads(read(t.TRIAL/'plan.json',bound))
    pre = apdir(True,t)
    receipt = json.loads(read(pre/'result.json'))
    d.match(receipt,serial=SERIAL,trial=p['trial'],plan_sha256=bound,preimage=True,
            sha256_read=p['preimage'],bytes_read=TOTAL,whole_range_matches=True,
            same_signed_image=True,cpu_running_before_and_after=True,scope=READ_SCOPE)
    read(pre/'application.bin',p['preimage'])
    meta = flash_record(bound,port,t)
    d.match(meta,serial=SERIAL,profile=p['profile'],plan_sha256=bound,
            image_sha256=p['signed'],package_sha256=p['package'],preimage_sha256=p['preimage'],
            expected_readback_sha256=p['expected_readback'],read_scope=p['read_scope'],
            application_begin=p['application_scope'][0],application_end=p['application_scope'][1],
            preimage_receipt=sha(read(pre/'result.json')),flasher_sha256=d.FLASHER_SHA)
    reset, flash = command(port,t)
    artifact = ART/p['build']
    check(meta['reset']==reset and meta['flash']==flash and flash[2]==port and
          flash[-1]==str(artifact/d.PKG) and artifact==t.BUILD and p['serial']==SERIAL,
          'transfer arguments disagree with frozen target')
    payload = read(artifact/d.APP,p['signed'])
    package = read(Path(meta['flash'][-1]),p['package'])
    check(len(payload)==p['length'] and package[31940:-16]==payload and
          len(payload)+p['pad']==SPAN, 'wrong transfer payload')
    return dict(**meta,phase='prepared',terminal=False)


def verify_flash(bound,t=ARCHIVED):
    out = t.TRIAL/'flash309'
    meta = json.loads(read(out/'metadata.json'))
    d.match(meta,**flash_record(bound,meta['flash'][2],t),phase='finished',terminal=True,reset_exit=0,flash_exit=0)
    check(json.loads(read(out/'devices.json'))==d.rf.mapping(), 'wrong mapping')
    check([x for x in read(out/'reset.log').splitlines() if x.startswith(b'RESET_')]==
          [b'RESET_ASSERTED',b'RESET_RELEASED'], 'wrong reset sequence')
    log = read(out/'flash.log')
    lines = (b'CRC verification passed',b'Found 2 partition(s)',
             b'loaderboot.bin @ 0x00000000 (31808 bytes) (LoaderBoot)',
             f'ws63-audio-sign.bin @ 0x00230000 ({t.LENGTH} bytes)'.encode(),
             b'Flashing completed successfully!')
    check(log.count(b' @ 0x')==2 and all(log.count(x)==1 for x in lines)
          and sorted(lines,key=log.index)==list(lines),'wrong package or transfer')


def verify_boot(bound,t=ARCHIVED):
    out = t.TRIAL/'boot309'
    raw = read(out/f'{SERIAL}.uart.bin')
    status = d.boot_status(raw)
    check(json.loads(read(out/'timeline.json'))==[] and
          json.loads(read(out/'devices.json'))=={SERIAL:d.rf.mapping()[SERIAL]} and
          canonical(json.loads(read(out/'result.json')))==canonical(dict(status,plan_sha256=bound)),
          'wrong passive boot')
    check(raw.count(d.t.BOOT)==raw.count(d.t.ANNOUNCE)==1 and
          raw.index(d.t.BOOT)<raw.index(d.t.ANNOUNCE)<raw.index(b'sle stop announce in') and
          b'[AUDIO] STARTUP pcm_startup=ready-gate result=0 ' in raw and
          not any(x in raw for x in (b' RF_KAT ',b' RF_IMPORT_KAT ',b' RF_MEDIA_KAT ',
                                      b' RF_RECEIPTS ',b'PARENT_AUTH_',b'SERVICE_CHANNEL_READY ')),
          'unexpected boot or activity')
    return status


def finish(bound,old,new,t=ARCHIVED):
    before = ap1(True,bound,old,t=t)
    verify_flash(bound,t)
    boot = verify_boot(bound,t)
    after = ap1(False,bound,new,t=t)
    check(before['nonce']!=after['nonce'] and before['page_sha256']==after['page_sha256'] and
          binding(t)==bound, 'replayed lease or changed tail')
    evidence = {str(f.relative_to(t.TRIAL)):sha(read(f)) for f in t.TRIAL.rglob('*')
                if f.is_file() and f.name!='SHA256SUMS'}
    check(len(evidence)==19,'incomplete or foreign receipt')
    return dict(trial=t.TRIAL.name,serial=SERIAL,plan_sha256=bound,complete_readback=True,
                application_sha256=t.AFTER,readback_sha256=t.WHOLE,unchanged_page=after['page_sha256'],
                application_scope=SCOPE,verified_scope=READ_SCOPE,boot=boot,image=t.IMAGE,
                package_sha256=t.PACKAGE,iq_captures=0,media_assessed=False,evidence=evidence)


def serial_target():
    port = Path(d.rf.mapping()[SERIAL]['uart']).resolve(strict=True)
    check(port.is_char_device() and all(os.access(f,os.X_OK) for f in (d.FLASHER,d.t.HS/'openocd')),
          'wrong serial or unavailable tool')
    return str(port)


def execute(step,t=ARCHIVED):
    old,new = images(t)
    if step=='plan':
        return plan(t)
    bound = binding(t)
    if step=='check':
        return finish(bound,old,new,t)
    check(t is TIMING and step in ('preimage','install'), 'unknown or archived operation')
    with (SELF.parent/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        out = t.TRIAL/'flash309'
        d.absent(out,t.TRIAL/'boot309',apdir(False,t),t.SETUP/'install-check.json')
        if step=='preimage':
            return ap1(True,bound,old,live=True,t=t)
        ap1(True,bound,old,t=t)
        guard(bound,t)
        meta = prepare_flash(bound,serial_target(),t)
        out.mkdir(mode=0o700)
        d.rf.mapping(out)
        d._serial_transfer(out,meta)
        d.collect_boot(bound,t.TRIAL)
        verify_flash(bound,t)
        verify_boot(bound,t)
        ap1(False,bound,new,live=True,t=t)
        return finish(bound,old,new,t)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument('step',choices=('plan','preimage','install','check'))
    p.add_argument("--timing-bound",action="store_true",help="only profile admitting fresh device operations")
    args = p.parse_args()
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(execute(args.step,TIMING if args.timing_bound else ARCHIVED)))
