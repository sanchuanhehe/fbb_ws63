"""TURN T only. Isolated read-before-write install with a one-page guard.
No automatic restore, second attempt, G action or follow-on media operation.
Only preimage and install can request a device, never from an unbound copy.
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
import turn_archive as hist
import restart_slots_t as rs
from rq01_install import ART, ROOT, SERIAL, STEPS, canonical, check, d, old, read, sha, shared, window
from boot_ab import once
from turn_archive import BEFORE, GUARD, SCOPE, READ_SCOPE, SPAN, READ_N as TOTAL

TRIAL = ART/'hi3372-turn-20261228'
BUILD = ART/'build-fangge-media-309-turn-20261228'
PROFILE = 'TURN_RETAIN'
# Reviewed build only. Never derive this allowlist at runtime.
SOURCE = 'fb394a635f089dbd3dbf2eca1b32b9f1fdb5f110'
MANIFEST = 'fbbf9af5b760ffa1262ba5da84bae0868dc4b4da5b33a93a2c19cbfac4932402'
ELF = '9b362010d67b06ad87e37f0adc359a5f45f3baa20b0568432552cd3fa8d84ec8'
IMAGE = '2cce4e8707a1b44b91ccf87239e4fee27c6a6e96b36df0eb7ec935f2f8b68961'
PACKAGE = '0682bbc46b5faf63501c34f977c6301dd8c306ab362d5c16d7c701fa1f349e5b'
LENGTH = 1677056
AFTER = 'b4b0707670dd9ffa6a77dbeb14e36555eebe3facb8c43cd7d5f26a55fb38d6f4'
WHOLE = '6be38e34cbadb0a47924524791ff1a7c773a88adb1b8b81d8a3215a70ce6be33'
APFILES = {'readback.cfg','command.json','openocd.log','application.bin','result.json'}
FILES = {**{name:APFILES for name in STEPS},
         'rollback309':{'application.bin','guard.bin','result.json'},
         'flash309':{'devices.json','reset.log','flash.log','metadata.json'},
         'boot309':{'devices.json','timeline.json','23121309.uart.bin','result.json'}}
INSTALL_FILES = frozenset(FILES)|{'t-plan.json','installed.json'}
TOOLS = {
    'restart_slots_t.py':'47a1486476e12554d453cc4c7b6180fdd4cc75107ddf57f8176617d7e23a4bcf',
    'rq01_install.py':'f04c692bd0dfa6adbbcccb7560102896f16ba086d0687d17048a6b348c5227ef',
    'boot_ab.py':'15dded5292f34c9afee39ffdc9edb30850b16e86db33b8779cfe1ebf83cc214f',
    'same_member_install.py':'ccd173a63e719efbc7f5b7a0b50f3af2417cd5e0dde3a70077fd33e6727f6076',
    'same_member_window.py':'962ad67d356a8cb2da22005a2274bdb9cde937488ae5b9c0ccfc4b4bf83fc0ca',
    'bmic_install.py':'fa1c1d6ef678267918aec7acd8f73cb3625eaeabfca4dec86a5891415baaeef1',
    'query_restart.py':'94f220a607beedf737eb9e3460b8b6a2b514189cfeb6aacd81ece4574196314b',
    'bmic_window.py':'dd7b09923ae5ec3c77837683bfb99d1c3b05ed3b0ac8548a008500fda5dd22c4',
}


def previous():
    before = hist.prediction(ART)
    w = rs.TRIAL
    p = rs.get(w/'t-plan.json')
    check(w==ART/hist.TRIAL and rs.binding(p)==hist.COLD and
          canonical(rs._verify(p,hist.COLD))==read(w/'installed.json'),'old T readback')
    raw = read(w/'observe/23121309.uart.bin')
    start = window.checked_boundaries(w/'observe',rs.get(w/'observe/result.json'),raw)
    check(start==0 and window.q.quiet_t(raw[start:]) is True,'old T retirement')
    return before


def _config(m, driver, audit):
    ref = json.loads(read(shared.BUILD/'manifest.json',shared.MANIFEST))
    args = ref['driver_command']['argv']
    check(args[2]==shared.BUILD.name and args[-1]=='--query-restart','reference build')
    expected = dict(ref['driver_command'],argv=args[:2]+[BUILD.name]+args[3:]+['--vendor-turn'])
    check(m['driver_command']==driver==expected,'changed TURN command')
    ignore = {'repository','driver_command','files'}
    def settings(obj):
        return {k:v for k,v in obj.items() if k not in ignore}
    check(canonical(settings(m))==canonical(dict(settings(ref),vendor_turn_version=1)),
          'configuration differs beyond TURN')
    old_audit = json.loads(read(shared.BUILD/'query-responder-link-audit.json',
                     ref['files']['query-responder-link-audit.json']['sha256']))
    check(len(old_audit)==47 and old_audit.keys()<=audit.keys() and all(v is True for v in audit.values()),
          'missing responder link checks')


def _candidate(before):
    """Compute review inputs. No device path may use computed values as approval."""
    data = read(BUILD/'manifest.json')
    m = json.loads(data)
    def artifact(name):
        item = m['files'][name]
        value = read(BUILD/name,item['sha256'])
        d.match(item,size=len(value))
        return value
    app = artifact(d.APP)
    hist.one_more_page(len(app),SCOPE,READ_SCOPE)
    check(d.rf.peer_announcer_interval(len(app))==tuple(SCOPE),'application range')
    _config(m,json.loads(artifact('driver-command.json')),json.loads(artifact('query-responder-link-audit.json')))
    rx=json.loads(artifact('rx-event-link-audit.json'))
    check(rx['vendor_turn_version']==1 and not rx['enabled'] and len(rx['edges'])==33 and
          rx['clock_returns']=={'evt_task_gle_iob_statistics':0x34dec0,
              'native_evt_task_gle_iob_flush_and_free_txnode':0x34e4ac} and
          rx['registration']==[0x34f204] and rx['dispatch_targets'][3:]==[0x34eb2a,0x34eb2a,0x34eb36],
          'missing verified TURN link')
    fw,loader,elf = map(artifact,(d.PKG,'loaderboot.bin','ws63-audio.elf'))
    hist.package_layout(fw,app,read(shared.BUILD/d.PKG,shared.PACKAGE)[116:31940])
    check(loader==fw[116:31924] and len(loader)==31808 and
          all(s in elf for s in (b'RX_TURN version=1 ',b'RX_TURN_BLOCK offset=',b'QUERY_RESTART version=1 ')),
          'missing loader or TURN linkage')
    after = hist.expected(app,before)
    facts = dict(source=m['repository']['base_commit'],manifest=sha(data),elf=sha(elf),
                 signed=sha(app),package=sha(fw),length=len(app),
                 application=sha(after[:SPAN]),expected_readback=sha(after))
    return facts,after


def profile():
    pins = dict(source=SOURCE,manifest=MANIFEST,elf=ELF,signed=IMAGE,package=PACKAGE,
                length=LENGTH,application=AFTER,expected_readback=WHOLE)
    check(re.fullmatch('[0-9a-f]{40}',SOURCE) and all(re.fullmatch('[0-9a-f]{64}',v)
          for k,v in pins.items() if k not in ('source','length')),'unbound TURN release')
    hist.one_more_page(LENGTH,SCOPE,READ_SCOPE)
    check(SERIAL==d.SERIAL==d.t.SERIAL==hist.SERIAL=='23121309' and
          TRIAL==ART/'hi3372-turn-20261228' and BUILD==ART/'build-fangge-media-309-turn-20261228'
          and TRIAL.resolve()==TRIAL and BUILD.resolve()==BUILD,'wrong TURN identity')
    for name,digest in TOOLS.items():
        read(d.HERE/name,digest)
    before = previous()
    observed,after = _candidate(before)
    check(pins==observed,'unreviewed TURN release')
    operators = dict(TOOLS)
    for path in (Path(hist.__file__),Path(window.o.__file__),d.TOOLS/'control_campaign.py'):
        operators[path.name]=sha(read(path))
    plan = dict(**pins,trial=TRIAL.name,build=BUILD.name,serial=SERIAL,profile=PROFILE,
                vendor_turn_version=1,operator=sha(read(SELF)),operators=operators,
                transfer=old.verify_timing_operators(),prior_trial=hist.TRIAL,prior_seals=hist.SEALS,
                prior_plan=hist.MEDIA,prior_t_plan=hist.COLD,prior_review=hist.REVIEW,prior=hist.LEDGER,
                prior_normal_release=True,prior_t_quiet='connected_then_disconnected',
                prior_ap1=sha(read(rs.TRIAL/'readback309/result.json')),prior_guard_sha256=hist.OLD_GUARD,
                application_scope=SCOPE,read_scope=READ_SCOPE,preimage=BEFORE,guard_sha256=GUARD,
                restore_prefix_sha256=hist.RS,automatic_restore=False,unchanged_tail=TOTAL-SPAN,resets=1,
                pad=SPAN-LENGTH,pre_reads=2,ap1_reads=3,installs=1,retries=0,listen_seconds=30,
                iq_captures=0,fangge_actions=0,media_session=False,fresh_boot_required=True,same_boot_reuse=False)
    return SimpleNamespace(TRIAL=TRIAL,BUILD=BUILD,plan=plan,before=before,after=after,
                           exclude=hist.previous_markers(ART))


def plan():
    return profile().plan


def binding(p=None):
    raw = canonical((p or profile()).plan)
    check(read(TRIAL/'t-plan.json')==raw,'changed T plan')
    return sha(raw)


def _files(name):
    out=TRIAL/name
    check(out.resolve()==out and {p.name for p in out.iterdir()}==FILES[name],'unexpected '+name+' files')
    return {out/f for f in FILES[name]}


def evidence_files():
    paths={TRIAL/'t-plan.json',TRIAL/'installed.json'}.union(*(_files(k) for k in FILES))
    check(all(f.resolve()==f and f.is_file() and f.stat().st_nlink==1 for f in paths),'redirected evidence')
    return paths


def _batch(index,bound,nonce):
    check(type(index) is int and index in range(3) and re.fullmatch('[0-9a-f]{64}',bound)
          and re.fullmatch('[0-9a-f]{32}',nonce),'bad AP1 binding')
    tag=f'TURN_{index}_AP1={bound}-{nonce}'
    ref=rs.TRIAL/'readback309'
    out=TRIAL/STEPS[index]
    template=read(ref/'readback.cfg','7090569580e7c2e6a6f369e70c50ba2a4749103031f71238b8ca2a9d75a9c28d').decode()
    cfg=template.replace(str(ref/'application.bin'),str(out/'application.bin')).replace(' 0x19a000',' 0x19b000')
    cfg,n=re.subn(r'echo RETAIN_2_AP1=[0-9a-f-]+','echo '+tag,cfg)
    check(n==1 and cfg.count(f'ws63_ap1_dump {{{out/"application.bin"}}} 0x230000 0x19b000')==1,
          'wrong AP1 extent')
    return tag,[str(d.t.HS/'openocd'),'-s',str(d.t.HS),'-f',str(out/'readback.cfg')],cfg.encode()


def _proof(p,index,bound,nonce,rc):
    out=TRIAL/STEPS[index]
    _,cmd,cfg=_batch(index,bound,nonce)
    check(json.loads(read(out/'command.json'))==cmd and read(out/'readback.cfg')==cfg,
          'changed AP1 command')
    data=read(out/'application.bin')
    ref=p.after if index==2 else p.before
    e=hist.evidence(index,bound,nonce,read(out/'openocd.log'),rc,data,ref)
    check(nonce not in p.exclude and sha(ref)==(WHOLE if index==2 else BEFORE),'replayed or unbound AP1')
    return dict(step=STEPS[index],serial=SERIAL,trial=TRIAL.name,nonce=nonce,plan_sha256=bound,
                scope=READ_SCOPE,bytes_read=len(data),openocd_exit=rc,log_sha256=e['log_sha256'],
                application_sha256=e['application_sha256'],sha256_read=e['whole_sha256'],
                guard_page=e['guard_sha256'],whole_range_matches=True,previous_verified_prefix=index!=2,
                observed_running=True,guard_page_matches=True)


def _receipt(p,index,bound):
    _files(STEPS[index])
    raw=read(TRIAL/STEPS[index]/'result.json')
    result=_proof(p,index,bound,json.loads(raw)['nonce'],0)
    check(canonical(result)==raw,'changed AP1 receipt')
    return result


def _pre(p,bound):
    a,b=(_receipt(p,i,bound) for i in (0,1))
    check(a['nonce']!=b['nonce'] and a['sha256_read']==b['sha256_read']==BEFORE,'wrong preimages')
    return a,b


def _rollback(p,bound,*,save=False):
    """Both fresh full reads must agree before preserving their exact original bytes."""
    pair=_pre(p,bound)
    out=TRIAL/'rollback309'
    before=read(TRIAL/STEPS[0]/'application.bin',BEFORE)
    check(before==p.before==read(TRIAL/STEPS[1]/'application.bin',BEFORE),'preimages moved')
    record=dict(trial=TRIAL.name,serial=SERIAL,plan_sha256=bound,application_scope=SCOPE,read_scope=READ_SCOPE,
                application_sha256=hist.RS,guard_sha256=GUARD,prior_guard_sha256=hist.OLD_GUARD,
                full_read_sha256=BEFORE,preimages=[sha(canonical(r)) for r in pair],
                raw_bytes_only=True,automatic_restore=False)
    if save:
        out.mkdir(mode=0o700)
        for name,data in [('application.bin',before[:SPAN]),('guard.bin',before[SPAN:])]:
            with (out/name).open('xb') as fp:
                fp.write(data)
                fp.flush()
                os.fsync(fp.fileno())
        once(out/'result.json',record)
    _files('rollback309')
    check(read(out/'application.bin',hist.RS)+read(out/'guard.bin',GUARD)==before and
          read(out/'result.json')==canonical(record),'damaged rollback evidence')
    if save:
        for path in (out/'result.json',out,TRIAL):
            fd=os.open(path,os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    return record


def transfer(p,bound,port):
    check(binding(p)==bound,'unbound transfer')
    recovery=_rollback(p,bound)
    reset,flash=old.command(port,p)
    check(p.BUILD==BUILD and p.TRIAL==TRIAL and port==flash[2] and flash[-1]==str(BUILD/d.PKG) and
          read(Path(flash[-1]),PACKAGE)[31940:-16]==read(BUILD/d.APP,IMAGE) and
          d.rf.peer_announcer_interval(LENGTH)==tuple(SCOPE) and sha(p.before)==BEFORE and
          sha(p.after)==WHOLE and sha(p.after[:SPAN])==AFTER and sha(p.after[SPAN:])==GUARD,
          'wrong TURN transfer')
    return dict(serial=SERIAL,profile=PROFILE,plan_sha256=bound,reset=reset,flash=flash,
                application_begin=SCOPE[0],application_end=SCOPE[1],read_scope=READ_SCOPE,
                preimage_sha256=BEFORE,image_sha256=IMAGE,package_sha256=PACKAGE,
                flasher_sha256=d.FLASHER_SHA,expected_readback_sha256=WHOLE,
                preimages=recovery['preimages'],rollback_sha256=sha(canonical(recovery)))


def isolated_boot(p,bound):
    _files('flash309')
    _files('boot309')
    shared.flash_evidence(TRIAL/'flash309',LENGTH,lambda port:transfer(p,bound,port))
    boot=old.verify_boot(bound,t=p)
    uart=read(TRIAL/'boot309'/f'{SERIAL}.uart.bin')
    window.marker(uart)
    check(b' RX_TURN' not in uart,'unexpected activity on isolated boot')
    return boot


def verified(p,bound):
    boot=isolated_boot(p,bound)
    a,b=_pre(p,bound)
    c=_receipt(p,2,bound)
    check(c['nonce'] not in (a['nonce'],b['nonce']) and c['application_sha256']==AFTER and
          c['sha256_read']==WHOLE and a['guard_page']==b['guard_page']==c['guard_page']==GUARD,
          'wrong TURN readback')
    files={str(path.relative_to(TRIAL)):sha(read(path)) for name in FILES for path in _files(name)}
    return dict(**p.plan,boot=boot,complete_readback=True,plan_sha256=bound,evidence_sha256=files,
                rollback_sha256=sha(read(TRIAL/'rollback309/result.json')),
                t_result_sha256=sha(read(TRIAL/'readback309/result.json')),
                t_signed_sha256=IMAGE,t_flash_sha256=WHOLE)


def verified_install():
    p=profile()
    evidence_files()
    result=verified(p,binding(p))
    check(canonical(result)==read(TRIAL/'installed.json'),'different TURN installation')
    return result


def _stage(names):
    check({f.name for f in TRIAL.iterdir()}=={'t-plan.json',*names} and
          all(not f.is_symlink() for f in TRIAL.iterdir()),'started or foreign T evidence')


def _context():
    check(sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and
          Path.cwd()==ROOT and SELF==d.HERE/'turn_install.py' and Path(__file__).absolute()==SELF and
          Path(hist.__file__).resolve()==d.HERE/'turn_archive.py' and
          TRIAL==ART/'hi3372-turn-20261228' and TRIAL.resolve()==TRIAL and
          BUILD==ART/'build-fangge-media-309-turn-20261228' and BUILD.resolve()==BUILD,
          'wrong TURN operator context')


def _ap1(p,index,bound,used):
    _context()
    check(index in (0,1,2) and binding(p)==bound and len(used)==index,'wrong AP1 stage')
    out=TRIAL/STEPS[index]
    nonce=secrets.token_hex(16)
    check(nonce not in used and nonce not in p.exclude,'duplicate AP1 marker')
    tag,cmd,cfg=_batch(index,bound,nonce)
    owner=rs._owners()
    out.mkdir(mode=0o700)
    actual=d.t.ap1_read_command(SERIAL,{'application':(SCOPE[0],TOTAL)},out,read_commands=('echo '+tag,))
    check((actual,read(out/'readback.cfg'))==(cmd,cfg),'unapproved AP1 command')
    once(out/'command.json',cmd)
    rc=None
    try:
        try:
            with (out/'openocd.log').open('xb') as log:
                rc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=240).returncode
        finally:
            check(rs._owners()==owner,'changed owners during AP1')
        once(out/'result.json',_proof(p,index,bound,nonce,rc))
    except Exception as exc:
        once(out/'failed.json',dict(step=STEPS[index],plan_sha256=bound,nonce=nonce,
                                   openocd_exit=rc,issue=type(exc).__name__,retry=False))
        raise
    check(binding()==bound,'changed plan during AP1')
    return _receipt(p,index,bound)


def execute(action):
    if action=='inspect':
        return _candidate(previous())[0]
    if action=='plan':
        return plan()
    if action=='check':
        return verified_install()
    if action=='recovery':
        p=profile()
        return _rollback(p,binding(p))
    check(action in ('freeze','preimage','install'),'unknown TURN stage')
    _context()
    with (d.HERE/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=profile()
        if action=='freeze':
            TRIAL.mkdir(mode=0o700)
            once(TRIAL/'t-plan.json',p.plan)
            return dict(plan_sha256=binding(p),plan=p.plan)
        bound=binding(p)
        if action=='preimage':
            used=set()
            for i in (0,1):
                _stage(STEPS[:i])
                used.add(_ap1(p,i,bound,used)['nonce'])
            _stage(STEPS[:2])
            return _rollback(p,bound,save=True)
        prepared={*STEPS[:2],'rollback309'}
        _stage(prepared)
        owner=rs._owners()
        meta=transfer(p,bound,old.serial_target())
        used={r['nonce'] for r in _pre(p,bound)}
        check(binding()==bound and rs._owners()==owner,'changed during preflight')
        _stage(prepared)
        out=TRIAL/'flash309'
        out.mkdir(mode=0o700)
        d.rf.mapping(out)
        check(transfer(p,bound,old.serial_target())==meta and rs._owners()==owner,
              'changed bytes or ownership before flash')
        d._serial_transfer(out,dict(meta,phase='prepared',terminal=False))
        d.collect_boot(bound,TRIAL)
        check(rs._owners()==owner and binding()==bound,'changed during install')
        isolated_boot(p,bound)
        _stage(prepared|{'flash309','boot309'})
        _ap1(p,2,bound,used)
        _stage(FILES)
        result=verified(p,bound)
        once(TRIAL/'installed.json',result)
        return verified_install()


if __name__=='__main__':
    check(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'use python3 -IB with one stage')
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(execute(sys.argv[1])))
