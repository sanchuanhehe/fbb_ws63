"""One 309 retained-START installation. Only preimage and install access devices.

Uses the existing AP1, nRESET, UART and package transports. Read the previous
span plus two pages twice. Write one further page and check the guard page.
"""
import argparse
from dataclasses import dataclass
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
import bmic_install as old
from bmic_install import ART, ROOT, SERIAL, canonical, check, d, read, sha

SETUP = ART/'hi3372-same-member-setup-20261228'
TRIAL = ART/'hi3372-same-member-309-install-20261228'
BUILD = ART/'build-fangge-media-309-retained-start-20261228'
PROFILE = 'retained-start-309'
SOURCE = '22d2df89bf46e6a83fbcd6b7e2c534bd2a7d8f31'
MANIFEST = 'e28bab71ec5af7e1c73731adda1f600a25d78d99b93f7d0da661382301b27f01'
IMAGE = 'c60655f914cfa92ef9bf83575c8cc3c5d8ffced686a7c913c7da6ef33a57af05'
PACKAGE = 'ebd2bc2fe417d0f1d89f266be1604e1a9cade67bb22fe46add2ddfffd99a0725'
ELF = '5f2e172f3a6a9aa6373bdf2cd85802dcd75289d37c66e52aa4bfc4bbe48e2167'
BEFORE = '61348f843ee0bdb17387a443bfbc5df22ccf5869bd5961f8c33998708e61f75d'
AFTER = 'c1deb9dde8ae3bb5632390fd65c4e30ce4deba912b13fbe32f7278973f39d653'
WHOLE = '156b3fd00b530b574e5add3c54d2a817535c4ec338d19a769629315535340693'
PRIOR = ART/'hi3372-bmic-timing-20261228'
PAIR = '6fe8cc0946bf3434c0573d5ed6250a62b883692d5efcf4554599b5c0888ed31a'
LENGTH = 1674816
SCOPE = [0x230000,0x3c9000]
READ_SCOPE = [SCOPE[0],SCOPE[1]+4096]
SPAN = SCOPE[1]-SCOPE[0]
TOTAL = READ_SCOPE[1]-READ_SCOPE[0]
STEPS = ('preimage309','confirm309','readback309')
PROFILE_MODULE = sys.modules[__name__]


def previous():
    """The last verified prefix plus a historical suffix is a prediction only."""
    pair = json.loads(read(ART/'hi3372-bmic-timing-result-20261228/paired.json',PAIR))
    d.match(pair,trial=PRIOR.name,release_verified=True,overall='FAIL',
            inputs_sha256=sha(read(PRIOR/'SHA256SUMS')))
    d.match(pair['credit'],t_free=2,t_collected=300,g_free=16,g_returned=300)
    g = json.loads(read(PRIOR/'observed-3372/result.json',
                        'a1d580986cc775d8f7117e1d572f032eba30a27923190ca8848db2fd90d3e7fa'))
    d.match(g,g_parent_down=True,snapshot_verified=True,stage='retired',snapshot_exit=0)
    t = json.loads(read(PRIOR/'observe/result.json',
                        'd5393876f6fca845f1609b3dd2d786eefe6fb80325994e3e51a258a728dcda95'))
    d.match(t,serial=SERIAL,readback_sha256=old.TIMING.WHOLE,image=old.TIMING.IMAGE,
            uart_sha256=sha(read(PRIOR/'observe'/f'{SERIAL}.uart.bin')))
    prefix = read(old.TIMING.TRIAL/'readback309/application.bin',old.TIMING.WHOLE)
    past = read(ART/'coupler-309-readback-20261125-r1/application.bin',
                'f30d59a6c9daa031b687b56e1f0547042a5fac8bcff49edaf677302ebd0a8ab3')
    expected = prefix + past[len(prefix):TOTAL]
    check(len(expected)==TOTAL and len(prefix)==SPAN-4096 and sha(expected)==BEFORE,
          'different predecessor or page history')
    return expected


def images():
    m = json.loads(read(BUILD/'manifest.json',MANIFEST))
    d.match(m,query_restart_version=1,query_restart_frames=[300,300],query_restart_ramp_offsets=[0,4],
            vendor_bmic_input_version=1,query_retire_track_version=2,vendor_rx_guard_version=1,
            pcm_body_controller_version=0,pcm_body_periodic_version=0)
    check(m['repository']['base_commit']==SOURCE,'source mismatch')
    def artifact(name):
        raw = read(BUILD/name)
        d.match(m['files'][name],size=len(raw),sha256=sha(raw))
        return raw
    v9 = old.TIMING
    ref = json.loads(read(v9.BUILD/'manifest.json',v9.MANIFEST))
    argv = json.loads(read(v9.BUILD/'driver-command.json',
                           ref['files']['driver-command.json']['sha256']))['argv']
    check(argv.pop()=='--vendor-flush-first' and argv[2]==v9.BUILD.name,'wrong reference')
    argv[2] = BUILD.name
    check(json.loads(artifact('driver-command.json'))['argv']==argv+['--query-restart'],'changed build mode')
    audits = json.loads(artifact('query-responder-link-audit.json'))
    check(len(audits)==47 and all(x is True for x in audits.values()),'incomplete query linkage')
    image,package,loader,elf = map(artifact,(d.APP,d.PKG,'loaderboot.bin','ws63-audio.elf'))
    check((sha(image),sha(package),sha(elf))==(IMAGE,PACKAGE,ELF) and
          len(image)==LENGTH and d.rf.peer_announcer_interval(LENGTH)==tuple(SCOPE),'wrong application')
    check(package.count(loader)==1 and len(loader)==31808 and package[116:31924]==loader and
          package[116:31940]==read(v9.BUILD/d.PKG,v9.PACKAGE)[116:31940] and
          package.count(image)==1 and package[31940:-16]==image,'loader or signed image disagrees')
    before = previous()
    after = image.ljust(SPAN,b'\xff') + before[SPAN:]
    check(sha(after[:SPAN])==AFTER and sha(after)==WHOLE,'readback contract')
    return before,after


def plan():
    read(old.SELF,'fa1c1d6ef678267918aec7acd8f73cb3625eaeabfca4dec86a5891415baaeef1')
    return dict(trial=TRIAL.name,serial=SERIAL,profile=PROFILE,manifest=MANIFEST,build=BUILD.name,
                source=SOURCE,signed=IMAGE,elf=ELF,package=PACKAGE,prior=PAIR,preimage=BEFORE,
                application=AFTER,expected_readback=WHOLE,length=LENGTH,pad=SPAN-LENGTH,
                application_scope=SCOPE,read_scope=READ_SCOPE,unchanged_tail=TOTAL-SPAN,
                operator=sha(read(SELF)),transfer=old.verify_timing_operators(),pre_reads=2,installs=1,
                listen_seconds=30,retries=0,iq_captures=0,fangge_actions=0,media_session=False)


def binding():
    data = canonical(plan())
    check(data==read(TRIAL/'plan.json')==read(SETUP/'t-plan.json'),'changed 309 plan')
    return sha(data)


@dataclass(frozen=True)
class Readback:
    """One bounded 309 AP1 projection, including all trailing guard sectors."""
    trial: Path
    tag: str
    span: int
    before: str
    after: str
    previous_length: int
    previous_sha: str


def _target():
    return Readback(TRIAL,'RETAIN',SPAN,BEFORE,WHOLE,old.TOTAL,old.TIMING.WHOLE)


def ap1_spec(step,bound,nonce,*,target=None):
    target = target or _target()
    check(target.tag in ('RETAIN','BOOT_A','BOOT_B') and
          target.span in (SPAN,old.SPAN),'unexpected AP1 target')
    check(step in STEPS and re.fullmatch('[a-f0-9]{64}',bound)
          and re.fullmatch('[a-f0-9]{32}',nonce),'invalid stage')
    out = target.trial/step
    tag = f'{target.tag}_{STEPS.index(step)}_AP1={bound}-{nonce}'
    ref = old.TIMING.TRIAL/'readback309'
    cfg = read(ref/'readback.cfg','da94749ca9d33beeb8255ca7702e030124bef86867c67f75f607f339caf8ce0b').decode()
    cfg = cfg.replace(str(ref/'application.bin'),str(out/'application.bin')).replace(' 0x198000',' 0x19a000')
    cfg,n = re.subn('echo BMIC_TIMING_AP1=[0-9a-f-]+','echo '+tag,cfg)
    check(n==1 and cfg.count(f'ws63_ap1_dump {{{out/"application.bin"}}} 0x230000 0x19a000')==1,
          'unexpected read command')
    return tag,[str(d.t.HS/'openocd'),'-s',str(d.t.HS),'-f',str(out/'readback.cfg')],cfg.encode()


def proof(step,bound,nonce,expected,data,log,rc,*,target=None):
    target = target or _target()
    tag = ap1_spec(step,bound,nonce,target=target)[0]
    lines = log.decode(errors='replace').splitlines()
    events = [l for l in lines if l.startswith(('CODE_BEGIN=','CODE_END=','READBACK_FAILED='))
              or re.match('[A-Z0-9_]+_AP1=',l)]
    before = step!=STEPS[-1]
    check(len(expected)==TOTAL and sha(expected)==(target.before if before else target.after),'unbound witness')
    return dict(step=step,serial=SERIAL,trial=target.trial.name,nonce=nonce,plan_sha256=bound,
                scope=READ_SCOPE,bytes_read=len(data),openocd_exit=rc,log_sha256=sha(log),
                application_sha256=sha(data[:target.span]),sha256_read=sha(data),whole_range_matches=data==expected,
                previous_verified_prefix=sha(data[:target.previous_length])==target.previous_sha,
                guard_page_matches=data[target.span:]==expected[target.span:],guard_page=sha(data[target.span:]),
                observed_running=type(rc) is int and rc==0 and
                events==['CODE_BEGIN=running',tag,'CODE_END=running'] and
                lines.count('Dump image success!')==1 and b'READBACK_FAILED' not in log)


def command_check(step,bound,expected,*,live=False,target=None):
    target = target or _target()
    out = target.trial/step
    check(step in STEPS and len(expected)==TOTAL and
          sha(expected)==(target.after if step==STEPS[-1] else target.before),'wrong readback reference')
    if live:
        d.owner_guard()
        out.mkdir(mode=0o700)
        nonce = secrets.token_hex(16)
        tag,cmd,cfg = ap1_spec(step,bound,nonce,target=target)
        actual = d.t.ap1_read_command(SERIAL,{'application':(SCOPE[0],TOTAL)},out,read_commands=('echo '+tag,))
        check((cmd,cfg)==(actual,read(out/'readback.cfg')),'unapproved AP1 batch')
        d.t.receipt(out/'command.json',cmd)
        with (out/'openocd.log').open('xb') as log:
            rc = subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=240).returncode
        raw = read(out/'application.bin') if (out/'application.bin').is_file() else b''
        d.t.receipt(out/'result.json',proof(step,bound,nonce,expected,raw,read(out/'openocd.log'),rc,target=target))
        d.owner_guard()
    result = json.loads(read(out/'result.json'))
    _,cmd,cfg = ap1_spec(step,bound,result['nonce'],target=target)
    check(cfg==read(out/'readback.cfg') and cmd==json.loads(read(out/'command.json')),'stale AP1 command')
    actual = proof(step,bound,result['nonce'],expected,read(out/'application.bin'),read(out/'openocd.log'),0,target=target)
    check(canonical(result)==canonical(actual),'changed AP1 receipt')
    d.match(actual,bytes_read=TOTAL,whole_range_matches=True,guard_page_matches=True,
            observed_running=True,previous_verified_prefix=step!=STEPS[-1])
    return actual


def preimage(bound,expected,*,live=False):
    a,b = (command_check(step,bound,expected,live=live) for step in STEPS[:2])
    check(a['nonce']!=b['nonce'] and a['sha256_read']==b['sha256_read']==BEFORE,'different preimages')
    return [a,b]


def transfer(bound,port):
    """Pin the exact argv, package and flash range together at process launch."""
    check(binding()==bound,'unbound transfer')
    p = json.loads(read(TRIAL/'plan.json',bound))
    before,after = images()
    pre = preimage(bound,before)
    reset,flash = old.command(port,PROFILE_MODULE)
    target = ART/p['build']
    check(port==flash[2] and flash[-1]==str(target/d.PKG) and target==BUILD and
          p['serial']==SERIAL==d.SERIAL==d.t.SERIAL=='23121309' and
          read(Path(flash[-1]),p['package'])[31940:-16]==read(target/d.APP,p['signed']) and
          sha(after)==p['expected_readback'] and sha(after[:SPAN])==p['application'] and
          d.rf.peer_announcer_interval(p['length'])==tuple(p['application_scope']),'wrong transport')
    return dict(serial=SERIAL,profile=PROFILE,plan_sha256=bound,reset=reset,flash=flash,
                application_begin=SCOPE[0],application_end=SCOPE[1],read_scope=READ_SCOPE,
                preimage_sha256=sha(before),image_sha256=p['signed'],package_sha256=p['package'],
                flasher_sha256=d.FLASHER_SHA,expected_readback_sha256=sha(after),
                preimages=[sha(canonical(r)) for r in pre])


def check_flash(bound):
    out = TRIAL/'flash309'
    flash_evidence(out,LENGTH,lambda port:transfer(bound,port))
    boot = old.verify_boot(bound,t=PROFILE_MODULE)
    check(read(TRIAL/'boot309'/f'{SERIAL}.uart.bin').count(
        b'[AUDIOPCM] QUERY_RESTART version=1 node=2 windows=2 frames=300 step=4 parent_reuse=1 ')==1,
        'wrong startup profile')
    return boot


def flash_evidence(out,length,expected):
    meta = json.loads(read(out/'metadata.json'))
    d.match(meta,**expected(meta['flash'][2]),phase='finished',terminal=True,reset_exit=0,flash_exit=0)
    check(json.loads(read(out/'devices.json'))==d.rf.mapping(),'mapping')
    check([s for s in read(out/'reset.log').splitlines() if s.startswith(b'RESET_')]==
          [b'RESET_ASSERTED',b'RESET_RELEASED'],'wrong reset sequence')
    log = read(out/'flash.log')
    markers = (b'CRC verification passed',b'Found 2 partition(s)',
               b'loaderboot.bin @ 0x00000000 (31808 bytes) (LoaderBoot)',
               f'ws63-audio-sign.bin @ 0x00230000 ({length} bytes)'.encode(),
               b'Flashing completed successfully!')
    check(log.count(b' @ 0x')==2 and all(log.count(m)==1 for m in markers) and
          sorted(markers,key=log.index)==list(markers),'flash receipt')


def finish(bound,before,after):
    boot = check_flash(bound)
    a,b = preimage(bound,before)
    c = command_check(STEPS[-1],bound,after)
    check(c['nonce'] not in (a['nonce'],b['nonce']) and a['guard_page']==b['guard_page']==c['guard_page'] and
          c['application_sha256']==AFTER and c['sha256_read']==WHOLE,'readback identity')
    files = {str(f.relative_to(TRIAL)):sha(read(f)) for f in TRIAL.rglob('*')
             if f.is_file() and f.name!='SHA256SUMS'}
    check(len(files)==24,'extra or missing installation evidence')
    return dict(trial=TRIAL.name,serial=SERIAL,plan_sha256=bound,complete_readback=True,boot=boot,
                verified_scope=READ_SCOPE,application_scope=SCOPE,preimage_sha256=BEFORE,guard_page=c['guard_page'],
                application_sha256=AFTER,readback_sha256=WHOLE,image=IMAGE,package_sha256=PACKAGE,
                evidence=files,media_assessed=False,iq_captures=0)


def execute(step):
    before,after = images()
    if step=='plan':
        return plan()
    bound = binding()
    if step=='check':
        return finish(bound,before,after)
    check(step in ('preimage','install') and sys.flags.isolated and sys.dont_write_bytecode and
          SELF==old.prev.PEER/'same_member_install.py' and Path(__file__).absolute()==SELF and
          all(x.resolve()==x for x in (SETUP,TRIAL,BUILD)) and Path.cwd()==ROOT,'wrong execution context')
    with (SELF.parent/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        out = TRIAL/'flash309'
        d.absent(out,TRIAL/'boot309',TRIAL/STEPS[-1],SETUP/'t-verified.json',
                 ART/'hi3372-same-member-20261228/observe',ART/'hi3372-same-member-g-install-20261228/g-action-used')
        if step=='preimage':
            d.absent(TRIAL/STEPS[0],TRIAL/STEPS[1])
            return preimage(bound,before,live=True)
        d.owner_guard()
        meta = transfer(bound,old.serial_target())
        out.mkdir(mode=0o700)
        d.rf.mapping(out)
        d._serial_transfer(out,dict(meta,phase='prepared',terminal=False))
        d.collect_boot(bound,TRIAL)
        check_flash(bound)
        command_check(STEPS[-1],bound,after,live=True)
        return finish(bound,before,after)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('step',choices=('plan','preimage','install','check'))
    args = parser.parse_args()
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(execute(args.step)))
