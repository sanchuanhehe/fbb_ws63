"""Install one fixed, authenticated BMIC_INPUT profile on the coupler 309.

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


def images():
    m = json.loads(read(BUILD/'manifest.json', MANIFEST))
    def artifact(name):
        raw = read(BUILD/name)
        d.match(m['files'][name], sha256=sha(raw), size=len(raw))
        return raw
    d.match(m, vendor_bmic_input_version=1, vendor_ac2_version=1,
            vendor_ccm_selector_version=2, vendor_rx_guard_version=1,
            pcm_body_controller_version=0, pcm_body_periodic_version=0)
    check(m['repository']['base_commit']==SOURCE, 'wrong source')
    argv = json.loads(artifact('driver-command.json'))['argv']
    check(argv[2]==BUILD.name and argv[-1]=='--vendor-bmic-input' and
          {'--pcm-secure','--query-media','--vendor-ac2','--query-native-auth'} <= set(argv)
          and not set(argv).intersection(('--vendor-receipt','--vendor-parent-iv')), 'wrong mode')
    audit = json.loads(artifact('query-responder-link-audit.json'))
    check(len(audit)==47 and all(x is True for x in audit.values()), 'link evidence')
    image, package, elf = map(artifact, (d.APP,d.PKG,'ws63-audio.elf'))
    check((sha(image),sha(package),sha(elf))==(IMAGE,PACKAGE,ELF)
          and len(image)==LENGTH and d.rf.peer_announcer_interval(LENGTH)==tuple(SCOPE)
          and package[132:31940]==read(prev.BUILD/d.PKG)[132:31940]
          and package.count(image)==1 and package.find(image)==31940
          and len(package)==LENGTH+31956, 'wrong image, loader or span')
    old = read(prev.TRIAL/'readback309/application.bin', BEFORE)
    new = image.ljust(SPAN, b'\xff') + old[SPAN:]
    check(len(old)==TOTAL and len(old[SPAN:])==4096 and sha(new[:SPAN])==AFTER
          and sha(new)==WHOLE, 'unexpected prior page or padding')
    return old,new


def plan():
    quarantine = json.loads(read(SETUP/'fault-quarantine.json', QUARANTINE))
    d.match(quarantine, isolation_manifest=ISOLATION, snapshot_verified=True, quarantine=True,
            normal_release=False, media_pass=False, same_boot_reuse=False, g_parent_down=True,
            t_selected_references_drained=True, t_watch_retired=True, t_final_credits=2)
    return dict(trial=TRIAL.name, serial=SERIAL, profile=PROFILE, base_commit=SOURCE, manifest=MANIFEST,
                build=BUILD.name, signed=IMAGE, package=PACKAGE, elf=ELF, length=LENGTH, pad=SPAN-LENGTH,
                application_scope=SCOPE, read_scope=READ_SCOPE, preimage=BEFORE, application=AFTER,
                expected_readback=WHOLE, unchanged_tail=TOTAL-SPAN, quarantine=QUARANTINE,
                operator=sha(read(SELF)), listen_seconds=30, installs=1, retries=0, iq_captures=0,
                fangge_actions=0, media_session=False)


def binding():
    raw = canonical(plan())
    check(raw==read(TRIAL/'plan.json')==read(SETUP/'install-plan.json'), 'unbound installation')
    return sha(raw)


def guard(bound):
    check(sys.flags.isolated and sys.dont_write_bytecode and ROOT==Path.cwd()
          and SELF==prev.PEER/'bmic_install.py' and Path(__file__).absolute()==SELF
          and TRIAL.resolve()==TRIAL and SETUP.resolve()==SETUP and BUILD.resolve()==BUILD
          and SERIAL==d.SERIAL==d.t.SERIAL=='23121309' and binding()==bound, 'wrong operator')
    read(prev.SELF,'befcdbfb564048231f3b7b440b8fc288c81004641ee2647aa0802e7c0baf1394')
    read(prev.PEER/'deploy_309.py','e2217070f5127733af33bb4c5b06597cfb0bc4da12bde0b916365b4bd2942a5e')
    for path,pin in d.PINS.items():
        d.read(path,pin)
    for name,pin in prev.HS_PINS.items():
        d.read(d.t.HS/name,pin)
    images()
    d.owner_guard()


def apdir(pre):
    return TRIAL/('preimage309' if pre else 'readback309')


def ap1_command(pre,bound,nonce):
    check(type(pre) is bool and re.fullmatch('[a-f0-9]{64}',bound)
          and re.fullmatch('[a-f0-9]{32}',nonce), 'bad operation id')
    out = apdir(pre)
    tag = 'BMIC_INPUT_'+('PREIMAGE_' if pre else '')+'AP1='+bound+'-'+nonce
    old = prev.TRIAL/'readback309'
    cfg = read(old/'readback.cfg','38b728e77f417422a481c8712683c8a16ded662db7013d0fa59aaa8cd0105d58').decode()
    check(cfg.count(str(old/'application.bin'))==cfg.count(' 0x230000 0x198000')==1,'extent')
    cfg,n = re.subn('echo AC2_ORDER_AP1=[0-9a-f-]+','echo '+tag,
                    cfg.replace(str(old/'application.bin'),str(out/'application.bin')))
    check(n==1,'wrong marker')
    cmd = [str(d.t.HS/'openocd'),'-s',str(d.t.HS),'-f',str(out/'readback.cfg')]
    return tag,cmd,cfg.encode()


def proof(pre,bound,nonce,expected,raw,log,rc):
    tag = ap1_command(pre,bound,nonce)[0]
    lines = log.decode(errors='replace').splitlines()
    events = [x for x in lines if x.startswith(('CODE_BEGIN=','CODE_END=','READBACK_FAILED='))
              or re.match('[A-Z0-9_]+_AP1=',x)]
    valid = (type(rc) is int and rc==0 and events==['CODE_BEGIN=running',tag,'CODE_END=running']
             and lines.count('Dump image success!')==1 and b'READBACK_FAILED' not in log)
    size = 1670208 if pre else LENGTH
    end = TOTAL if pre else SPAN
    check(len(expected)==TOTAL and sha(expected)==(BEFORE if pre else WHOLE), 'wrong witness')
    return dict(serial=SERIAL, trial=TRIAL.name, plan_sha256=bound, nonce=nonce, preimage=pre,
                scope=READ_SCOPE, application_scope=READ_SCOPE if pre else SCOPE,
                bytes_read=len(raw), signed_image_length=size, openocd_exit=rc, log_sha256=sha(log),
                sha256_read=sha(raw), application_sha256=sha(raw[:end]), cpu_running_before_and_after=valid,
                whole_range_matches=raw==expected, same_signed_image=raw[:size]==expected[:size],
                erased_pad=raw[size:end]==b'\xff'*(end-size),
                preserved_page=raw[SPAN:]==expected[SPAN:], page_sha256=sha(raw[SPAN:]))


def ap1(pre,bound,expected,live=False):
    out = apdir(pre)
    if live:
        d.absent(out)
        guard(bound)
        out.mkdir(mode=0o700)
        nonce = secrets.token_hex(16)
        tag,cmd,cfg = ap1_command(pre,bound,nonce)
        actual = d.t.ap1_read_command(SERIAL,{'application':(SCOPE[0],TOTAL)},out,read_commands=('echo '+tag,))
        check((cmd,cfg)==(actual,read(out/'readback.cfg')), 'unexpected AP1 command')
        d.t.receipt(out/'command.json',cmd)
        with (out/'openocd.log').open('xb') as log:
            rc = subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=210).returncode
        data = read(out/'application.bin') if (out/'application.bin').is_file() else b''
        d.t.receipt(out/'result.json',proof(pre,bound,nonce,expected,data,read(out/'openocd.log'),rc))
        d.owner_guard()
    result = json.loads(read(out/'result.json'))
    nonce = result['nonce']
    _,cmd,cfg = ap1_command(pre,bound,nonce)
    check((cfg,cmd)==(read(out/'readback.cfg'),json.loads(read(out/'command.json'))), 'altered batch')
    actual = proof(pre,bound,nonce,expected,read(out/'application.bin'),read(out/'openocd.log'),0)
    check(canonical(result)==canonical(actual), 'changed readback receipt')
    d.match(actual,whole_range_matches=True,bytes_read=TOTAL,same_signed_image=True,
            erased_pad=True,preserved_page=True,cpu_running_before_and_after=True)
    return actual


def command(port):
    old = json.loads(read(prev.TRIAL/'flash309/metadata.json',
                          '08e084322d8bc5bb0fd6e575c10b9d47f9da5f6bb2d8cd83602fcef248244782'))
    reset,flash = old['reset'],old['flash']
    check(port==flash[2] and reset[0]==str(d.t.HS/'openocd') and flash[0]==str(d.FLASHER)
          and flash[-1]==str(prev.BUILD/d.PKG) and 'adapter serial 23121309;' in reset[6],
          'unexpected serial path, previous package or probe')
    return reset,flash[:-1]+[str(BUILD/d.PKG)]


def flash_record(bound,port):
    reset,flash = command(port)
    return dict(serial=SERIAL, profile=PROFILE, plan_sha256=bound, reset=reset, flash=flash,
                application_begin=SCOPE[0], application_end=SCOPE[1], read_scope=READ_SCOPE,
                preimage_sha256=BEFORE, image_sha256=IMAGE, package_sha256=PACKAGE,
                flasher_sha256=d.FLASHER_SHA, expected_readback_sha256=WHOLE,
                preimage_receipt=sha(read(apdir(True)/'result.json')))


def verify_flash(bound):
    out = TRIAL/'flash309'
    meta = json.loads(read(out/'metadata.json'))
    d.match(meta,**flash_record(bound,meta['flash'][2]),phase='finished',terminal=True,reset_exit=0,flash_exit=0)
    check(json.loads(read(out/'devices.json'))==d.rf.mapping(), 'wrong mapping')
    check([x for x in read(out/'reset.log').splitlines() if x.startswith(b'RESET_')]==
          [b'RESET_ASSERTED',b'RESET_RELEASED'], 'wrong reset sequence')
    log = read(out/'flash.log')
    lines = (b'CRC verification passed',b'Found 2 partition(s)',
             b'loaderboot.bin @ 0x00000000 (31808 bytes) (LoaderBoot)',
             f'ws63-audio-sign.bin @ 0x00230000 ({LENGTH} bytes)'.encode(),
             b'Flashing completed successfully!')
    check(log.count(b' @ 0x')==2 and all(log.count(x)==1 for x in lines)
          and sorted(lines,key=log.index)==list(lines),'wrong package or transfer')


def verify_boot(bound):
    out = TRIAL/'boot309'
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


def finish(bound,old,new):
    before = ap1(True,bound,old)
    verify_flash(bound)
    boot = verify_boot(bound)
    after = ap1(False,bound,new)
    check(before['nonce']!=after['nonce'] and before['page_sha256']==after['page_sha256'] and
          binding()==bound, 'replayed lease or changed tail')
    evidence = {str(f.relative_to(TRIAL)):sha(read(f)) for f in TRIAL.rglob('*')
                if f.is_file() and f.name!='SHA256SUMS'}
    check(len(evidence)==19,'incomplete or foreign receipt')
    return dict(trial=TRIAL.name,serial=SERIAL,plan_sha256=bound,complete_readback=True,
                application_sha256=AFTER,readback_sha256=WHOLE,unchanged_page=after['page_sha256'],
                application_scope=SCOPE,verified_scope=READ_SCOPE,boot=boot,image=IMAGE,
                package_sha256=PACKAGE,iq_captures=0,media_assessed=False,evidence=evidence)


def execute(step):
    old,new = images()
    if step=='plan':
        return plan()
    bound = binding()
    if step=='check':
        return finish(bound,old,new)
    check(step in ('preimage','install'), 'unknown operation')
    with (SELF.parent/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        out = TRIAL/'flash309'
        d.absent(out,TRIAL/'boot309',apdir(False),SETUP/'install-check.json')
        if step=='preimage':
            return ap1(True,bound,old,live=True)
        ap1(True,bound,old)
        guard(bound)
        port = Path(d.rf.mapping()[SERIAL]['uart']).resolve(strict=True)
        check(port.is_char_device() and all(os.access(f,os.X_OK) for f in (d.FLASHER,d.t.HS/'openocd')),
              'wrong serial or unavailable tool')
        meta = dict(**flash_record(bound,str(port)),phase='prepared',terminal=False)
        out.mkdir(mode=0o700)
        d.rf.mapping(out)
        d._serial_transfer(out,meta)
        d.collect_boot(bound,TRIAL)
        verify_flash(bound)
        verify_boot(bound)
        ap1(False,bound,new,live=True)
        return finish(bound,old,new)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument('step',choices=('plan','preimage','install','check'))
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(execute(p.parse_args().step)))
