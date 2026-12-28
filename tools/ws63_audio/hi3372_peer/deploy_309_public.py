#!/usr/bin/env python3
"""Read-only verification of the closed 309 public startup. Live operator archived in 920bd1237."""
import argparse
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
SELF=Path(__file__).resolve()
ROOT=next(p for p in SELF.parents if (p/'tools/ws63_audio/hi3372_peer/deploy_309.py').is_file())
PEER=ROOT/'tools/ws63_audio/hi3372_peer'
ART=ROOT/'artifacts/ws63-audio'
TRIAL=ART/'hi3372-public-long-309-20261228'
SEALED=TRIAL
SEALED_OPERATOR='2b184034c497dd3f2e4bf1fc178930df941289156ba50e51fcb4e4416c54d772'
BUILD=ART/'build-fangge-media-309-public-long-20261228'
SERIAL='23121309'
SCOPE=[0x230000,0x3c8000]
SPAN=0x198000
BEFORE='a74177ccdeede17cd26a1f2d8c2a7ef12377fa8446662b6dd6623357c0a9d24e'
PRIOR_EXIT='9c0cd0af34b14d495fed2be4a6b8f41812239c143a1573bd2c3d19eb8f0731ed'
PRIOR_AP1='6d43993aa301889441d07757fbd31e0e9c6f84531be47a03458a6dc9ca4451ea'
PRIOR_CFG='6e1a13143726e73fc779def30c7ee086f0a869d3645a49abe7edb9563c2d2841'
PRIOR_FLASH='106f5bd62ed42dec10b9cf6be11948618439dee167aefa67def29515c93ad0b2'
FROZEN='c941153b599bf41d7b171bb912708b570ca029c974c8cc825e05fc156ae1361d'
KAT=b'[AUDIOCTRL] RF_KAT version=1 status=3855 passed=1 scope=public-Annex-F-AES irq=0'
LONG=b'[AUDIOCTRL] RF_MEDIA_KAT version=1 status=0 body=1 tag=1 body_sha=1 frame_sha=1 cleared=1 passed=1 irq=0'
PINS={
    'deploy_309.py':'c274f48e0334b1a7a194dbd7b49da7f1e36e482f69c6fed2789fbcd8ea41ea83',
    'media_ac2.py':'3a5fb9eb078ff55c4e09d934ad481957f17ab5dcf477a2add2ad1ae396f905e7',
    'media_observe.py':'db71c90ef87c39a33423d9ee157720b572a31cc263c346bcde149f385ed2ac06',
    'media_stages_exit.py':'ddc5d34f3f5004f92031a1576bc7cbf6d2c5ac79a4cc83031129e297df7cb492'}
HS_PINS={
    'openocd':'ae5b8790166dee65b170d6e9eed78f062ed97532cfe6b6082ff66ac4494f7228',
    'jlink.cfg':'a3f2d75edf6acb0b2c0f36067b429294e3ea52fc9623f390a2160579b2ff42fd',
    'ws63.cfg':'b08f077260426dcad829dca1e9cb4d08955c7ccdf9a777453aa3060b9a8ff100'}


def pin_tools():
    for name,digest in PINS.items():
        p=PEER/name
        if not (p.resolve()==p and p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==digest):
            raise ValueError('changed pinned dependency '+name)


pin_tools()
sys.path.insert(0,str(PEER))
import deploy_309 as d
import media_stages_exit as parked

check,match,sha=d.check,d.match,d.sha
OLD=d.RECEIPT
STOCK=d.stock.RECEIPTED
check(d.ROOT==ROOT and d.SERIAL==SERIAL and d.scope(OLD)==SCOPE and STOCK.full==BEFORE,'different baseline')


def read(path,digest=None):
    data=d.read(path,digest)
    check(path.stat().st_nlink==1,'shared file '+path.name)
    return data


def canonical(value):
    return (json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n').encode()


def equal(a,b,why):
    check(canonical(a)==canonical(b),why)


def profile(manifest,driver,old,command):
    # Require all pre-existing settings, including the protected AC2/HA2, GUARD and RECEIPT gates.
    check(command['argv'][2]==STOCK.build.name and command['cwd']==str(ROOT),'wrong driver baseline')
    expected=json.loads(json.dumps(command))
    expected['argv'][2]=BUILD.name
    equal(driver,expected,'wrong command or options')
    equal(manifest['driver_command'],driver,'driver receipt mismatch')
    drop={'repository','files','driver_command'}
    settings={k:v for k,v in old.items() if k not in drop}
    check('vendor_receipt_long_version' not in settings,'already a public-long baseline')
    settings['vendor_receipt_long_version']=1
    equal({k:v for k,v in manifest.items() if k not in drop},settings,'changed candidate profile')
    match(manifest,entry='ws63-audio',control_node=2,query_native_auth=True,pcm_secure_experiment=True,
          vendor_receipt_version=1,vendor_ac2_version=1,vendor_rx_guard_version=1,
          vendor_ccm_selector_version=2,pcm_sdu_bytes=320,pcm_period_us=10000,parent_timeout_ms=5000)
    check(not any(k in manifest for k in ('vendor_parent_iv_version','vendor_ac1_version',
          'parent_protection_probe_version')),'crossed protection modes')


def candidate():
    old=json.loads(d.read(STOCK.build/'manifest.json',STOCK.manifest))
    command=json.loads(d.read(STOCK.build/'driver-command.json',STOCK.driver))
    raw=read(BUILD/'manifest.json')
    m=json.loads(raw)
    def artifact(name):
        b=read(BUILD/name)
        equal(m['files'][name],dict(sha256=sha(b),size=len(b)),'manifest mismatch '+name)
        return b
    driver=artifact('driver-command.json')
    profile(m,json.loads(driver),old,command)
    elf=artifact('ws63-audio.elf')
    audit=artifact('query-responder-link-audit.json')
    report=json.loads(audit)
    check(report and all(v is True for v in report.values()),'link audit')
    signed,pkg=artifact(d.APP),artifact(d.PKG)
    length=len(signed)
    check(0x197000<length<=SPAN and d.rf.peer_announcer_interval(length)==tuple(SCOPE)
          and pkg.count(signed)==1 and pkg.find(signed)==31940 and len(pkg)==length+31956
          and b'[AUDIOCTRL] RF_MEDIA_KAT version=1 ' in elf and b'[AUDIOCTRL] RF_KAT version=1 ' in elf,
          'wrong package, application span or public test')
    full=signed.ljust(SPAN,b'\xff')
    check(sha(signed)!=STOCK.signed and sha(pkg)!=STOCK.package and sha(elf)!=STOCK.elf and sha(full)!=BEFORE,
          'prior identity cannot be used as a new deployment')
    revision=m['repository']['base_commit']
    check(re.fullmatch('[0-9a-f]{40}',revision),'wrong source revision')
    identity=dict(build=BUILD.name,base_commit=revision,manifest=sha(raw),driver=sha(driver),elf=sha(elf),
                  signed=sha(signed),package=sha(pkg),link=sha(audit),length=length,full=sha(full),
                  vendor_receipt_long_version=1,application_range=SCOPE,pad=SPAN-length)
    return identity,full


def prior():
    """Historical evidence only. No restart, prediction of G idleness or new IQ operation."""
    w=parked.RECEIPT
    check(w.trial==OLD,'wrong predecessor')
    read(w.out/'isolation.json',PRIOR_EXIT)
    match(parked.verify(w),snapshot_verified=True,probe_exit=0,objects=46,code_witnesses=2,
          quarantine=True,normal_release=False,media_pass=False,same_boot_reuse=False,
          t_public_balanced=False,t_accounted=False,t_after_dispatch_cancelled=1,t_cancelled_ticket=97)
    read(OLD/'readback309/result.json',PRIOR_AP1)
    read(OLD/'flash309/metadata.json',PRIOR_FLASH)
    # Old preimage included the added sector checked against two independent full backups.
    d.verify_ap1(OLD,True)
    d.verify_flash(OLD)
    d.verify_boot(OLD)
    d.verify_ap1(OLD,False)
    old=read(OLD/'readback309/application.bin',BEFORE)
    check(len(old)==SPAN and old==d.read(STOCK.build/d.APP,STOCK.signed).ljust(SPAN,b'\xff'),
          'bad prior image or pad')
    return old


def frozen():
    check(isinstance(FROZEN,str) and re.fullmatch('[0-9a-f]{64}',FROZEN),'candidate not frozen')
    info,full=candidate()
    check(sha(canonical(info))==FROZEN,'candidate changed')
    return info,full


def plan(info):
    check(isinstance(FROZEN,str) and sha(canonical(info))==FROZEN,'unreviewed identity')
    return dict(trial=TRIAL.name,serial=SERIAL,profile='public-long-309-only-v1',candidate=info,
                candidate_sha256=FROZEN,operator_sha256=SEALED_OPERATOR if TRIAL==SEALED else sha(read(SELF)),
                previous_trial=OLD.name,
                previous_t_readback=PRIOR_AP1,previous_g_isolation=PRIOR_EXIT,before=BEFORE,
                original_backup=d.stock.ORIGINAL,scope=SCOPE,installs=1,retries=0,listen_seconds=30,
                fangge_actions=0,iq_captures=0,parent_requested=False,media_session=False,
                uart_commands=0,performance_eligible=False,public_vectors_only=True)


def binding(info):
    check(TRIAL.resolve()==TRIAL and TRIAL.is_dir(),'wrong trial')
    b=read(TRIAL/'plan.json')
    check(b==canonical(plan(info)),'unbound standalone plan')
    d.absent(*(TRIAL/x for x in ('observe','observed-3372','passive-transition','passive-inventory',
                                 'flash3372','g-isolate','hi3372-boot-records','media-abort.json',
                                 'mode-abort.json','abort.json')))
    return sha(b)


def physical_gate(info,bound):
    check(SELF==PEER/'deploy_309_public.py' and Path.cwd()==ROOT,'reviewed installation only')
    check(TRIAL!=SEALED,'closed public hardware window')
    pin_tools()
    for path,pin in d.PINS.items():
        d.read(path,pin)
    for name,pin in HS_PINS.items():
        d.read(d.t.HS/name,pin)
    check(binding(info)==bound and frozen()[0]==info,'changed installation')
    d.owner_guard()


def boot_record(raw):
    # When the full-size test stops audio_task before control registration,
    # a clean, explicit negative verdict can still authorize a readback.
    # It can never satisfy kat(). Silence or a reset is not such a verdict.
    if d.t.BOOT in raw:
        return d.boot_status(raw)
    rows=raw.splitlines()
    start=b'[AUDIO] STARTUP pcm_startup=ready-gate result=0 '
    flags=re.findall(rb'(?m)^\[AUDIOCTRL\] RF_MEDIA_KAT version=1 status=(\d{1,10}) body=([01]) tag=([01]) body_sha=([01]) frame_sha=([01]) cleared=1 passed=0 irq=0\r?$',raw)
    check(len(flags)==1 and raw.count(b' RF_KAT ')==raw.count(b' RF_MEDIA_KAT ')==rows.count(KAT)==1
          and raw.count(b'[AUDIO] STARTUP ')==1 and start in raw
          and raw.index(start)<raw.index(KAT)<raw.index(b' RF_MEDIA_KAT ')
          and raw.count(b'[AUDIOCTRL]')==2 and not any(x in raw for x in
             (b'[ACore]',b'host_work_configure=',b'APP|exception:',b'Load access fault',b'PCMRF')),
          'no proof of idle startup after public test failure')
    status,*checks=map(int,flags[0])
    check((status==0 and not all(checks)) or (0<status<2**32 and not any(checks)),
          'inconsistent negative public verdict')
    return dict(serial=SERIAL,uart_sha256=sha(raw),stopped_before_control=True,public_320_passed=False)


def quiet_boot():
    out=TRIAL/'boot309'
    raw=read(out/f'{SERIAL}.uart.bin')
    status=boot_record(raw)
    equal(json.loads(read(out/'devices.json')),{SERIAL:d.rf.mapping()[SERIAL]},'wrong passive UART')
    equal(json.loads(read(out/'timeline.json')),[],'non-passive timeline')
    equal(json.loads(read(out/'result.json')),dict(**status,plan_sha256=sha(read(TRIAL/'plan.json'))),
          'unbound cold boot')
    return raw


def cold_gate(data):
    if boot_record(data).get('stopped_before_control'):
        return
    check(data.count(d.t.BOOT)==data.count(d.t.ANNOUNCE)==1 and
          not any(v in data for v in (b'RF_COMPARE',b'RF_RECEIPTS',b'PCMRF',b'PARENT_AUTH_',
              b'PARENT_MATERIAL_',b'QUERY_VENDOR_CHILD ',b'SERVICE_CHANNEL_READY ',b'FAULT_TX_FINAL ')),
          'not a single no-parent startup')
    rows=data.splitlines()
    started=b'[ACore] sle adv cbk in, event:3 status:0'
    stop=b'[ACore] sle stop announce in, adv_id:1'
    check(rows.count(started)==1 and data.index(d.t.BOOT)<data.index(d.t.ANNOUNCE)
          <data.index(started)<data.index(stop),'missing ordered announcer')


def kat(data):
    cold_gate(data)
    check(d.t.BOOT in data,'public test stopped before control')
    lines=data.splitlines()
    check(data.count(b' RF_KAT ')==data.count(b' RF_MEDIA_KAT ')==lines.count(KAT)==lines.count(LONG)==1
          and data.index(KAT)<data.index(LONG)<data.index(d.t.BOOT),'wrong public vector or ordering')
    return dict(annex_f_passed=True,public_320_passed=True,cleared=True,parent_seen=False,
                stop_and_removal=True,stage14_timeout=True,uart_sha256=sha(data))


def apdir(pre):
    return TRIAL/('preimage309' if pre else 'readback309')


def marker(pre,bound,nonce):
    check(type(pre) is bool and re.fullmatch('[0-9a-f]{32}',nonce) and re.fullmatch('[0-9a-f]{64}',bound),
          'bad AP1 lease')
    return 'PUBLIC_LONG_'+('PREIMAGE_' if pre else '')+'AP1='+bound+'-'+nonce


def cfg(pre,tag):
    source=OLD/'readback309'
    raw=read(source/'readback.cfg',PRIOR_CFG).decode()
    check(raw.count(str(source/'application.bin'))==1 and raw.count(' 0x230000 0x198000')==1,
          'wrong prior AP1 range')
    raw=raw.replace(str(source/'application.bin'),str(apdir(pre)/'application.bin'))
    raw,count=re.subn(r'echo MEDIA_RECEIPT_AP1=[0-9a-f-]+','echo '+tag,raw)
    check(count==1,'wrong AP1 template')
    return raw.encode()


def command(pre):
    return [str(d.t.HS/'openocd'),'-s',str(d.t.HS),'-f',str(apdir(pre)/'readback.cfg')]


def ap1_record(pre,bound,nonce,expected,data,log,rc,info):
    tag=marker(pre,bound,nonce)
    lines=log.decode(errors='replace').splitlines()
    events=[s for s in lines if s.startswith(('CODE_BEGIN=','CODE_END=','READBACK_FAILED=')) or
            re.match(r'[A-Z0-9_]+_AP1=',s)]
    good=(type(rc) is int and rc==0 and events==['CODE_BEGIN=running',tag,'CODE_END=running']
          and lines.count('Dump image success!')==1 and b'READBACK_FAILED' not in log)
    size=STOCK.length if pre else info['length']
    check(len(expected)==SPAN and sha(expected)==(BEFORE if pre else info['full']),'wrong AP1 expectation')
    return dict(serial=SERIAL,trial=TRIAL.name,plan_sha256=bound,scope=SCOPE,bytes_read=len(data),
                original_309_deployment=OLD.name if pre else TRIAL.name,nonce=nonce,openocd_exit=rc,
                log_sha256=sha(log),sha256_read=sha(data),signed_image_length=size,
                same_signed_image=data[:size]==expected[:size],erased_pad=data[size:]==b'\xff'*(SPAN-size),
                whole_range_matches=data==expected,original_match=pre and data==expected,
                cpu_running_before_and_after=good)


def verify_ap1(pre,info,bound,expected):
    out=apdir(pre)
    r=json.loads(read(out/'result.json'))
    tag=marker(pre,bound,r['nonce'])
    check(read(out/'readback.cfg')==cfg(pre,tag) and json.loads(read(out/'command.json'))==command(pre),
          'unreviewed AP1 command')
    actual=ap1_record(pre,bound,r['nonce'],expected,read(out/'application.bin'),
                      read(out/'openocd.log'),0,info)
    equal(r,actual,'AP1 receipt changed')
    match(actual,whole_range_matches=True,cpu_running_before_and_after=True,bytes_read=SPAN,
          erased_pad=True,same_signed_image=True)
    return actual


def read_ap1(pre,info,bound,expected):
    out=apdir(pre)
    d.absent(out)
    physical_gate(info,bound)
    if not pre:
        cold_gate(quiet_boot())
        verify_flash(info,bound)
    out.mkdir(mode=0o700)
    nonce=secrets.token_hex(16)
    tag=marker(pre,bound,nonce)
    cmd=d.t.ap1_read_command(SERIAL,{'application':(SCOPE[0],SPAN)},out,read_commands=('echo '+tag,))
    check(cmd==command(pre) and read(out/'readback.cfg')==cfg(pre,tag),'unexpected AP1 batch')
    d.t.receipt(out/'command.json',cmd)
    with (out/'openocd.log').open('xb') as log:
        rc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=210).returncode
    data=read(out/'application.bin') if (out/'application.bin').is_file() else b''
    actual=ap1_record(pre,bound,nonce,expected,data,read(out/'openocd.log'),rc,info)
    d.t.receipt(out/'result.json',actual)
    physical_gate(info,bound)
    return verify_ap1(pre,info,bound,expected)


def flash_identity(info,bound):
    return dict(serial=SERIAL,entry='ws63-audio',plan_sha256=bound,profile='public-long-309-only-v1',
                application_begin=SCOPE[0],application_end=SCOPE[1],image_sha256=info['signed'],
                package_sha256=info['package'],flasher_sha256=d.FLASHER_SHA,preimage_sha256=BEFORE,
                expected_readback_sha256=info['full'],vendor_receipt_long_version=1,
                prior_preimage_receipt_sha256=sha(read(apdir(True)/'result.json')))


def verify_flash(info,bound):
    out=TRIAL/'flash309'
    meta=json.loads(read(out/'metadata.json'))
    match(meta,**flash_identity(info,bound),phase='finished',terminal=True,reset_exit=0,flash_exit=0)
    old=json.loads(read(OLD/'flash309/metadata.json',PRIOR_FLASH))
    reset,flash=meta['reset'],meta['flash']
    check(reset==old['reset'] and flash[:2]==old['flash'][:2] and re.fullmatch(r'/dev/ttyUSB[0-9]+',flash[2])
          and flash[3:]==old['flash'][3:-1]+[str(BUILD/d.PKG)],'wrong package or serial action')
    equal(json.loads(read(out/'devices.json')),d.rf.mapping(),'unexpected serial mapping')
    check([s for s in read(out/'reset.log').splitlines() if s.startswith(b'RESET_')]==
          [b'RESET_ASSERTED',b'RESET_RELEASED'],'wrong reset proof')
    log=read(out/'flash.log')
    stamps=(b'CRC verification passed',b'Found 2 partition(s)',
            f"ws63-audio-sign.bin @ 0x00230000 ({info['length']} bytes)".encode(),
            b'Flashing completed successfully!')
    check(all(s in log for s in stamps) and log.count(stamps[-1])==1,'wrong flash log')


def install(info,bound,old_image):
    """Single fixed CDC1 reset and FWPKG procedure, with a different standalone identity."""
    out=TRIAL/'flash309'
    d.absent(out,TRIAL/'boot309',apdir(False))
    baseline=json.loads(read(OLD/'flash309/metadata.json',PRIOR_FLASH))
    cdc=json.loads(d.read(d.CDC/'flash309/metadata.json',d.PINS[d.CDC/'flash309/metadata.json']))
    reset=baseline['reset']
    check(reset==cdc['reset'] and reset[0]==str(d.t.HS/'openocd') and
          baseline['flash'][:2]==cdc['flash'][:2] and baseline['flash'][3:-1]==cdc['flash'][3:-1]
          and baseline['flash'][0]==str(d.FLASHER),'wrong CDC1 reset or serial options')
    for exe in (d.FLASHER,d.t.HS/'openocd'):
        check(os.access(exe,os.X_OK),'missing pinned executable')
    verify_ap1(True,info,bound,old_image)
    physical_gate(info,bound)
    out.mkdir(mode=0o700)
    port=Path(d.rf.mapping(out)[SERIAL]['uart']).resolve(strict=True)
    check(port.is_char_device() and re.fullmatch(r'/dev/ttyUSB[0-9]+',str(port)),'unexpected T UART')
    flash=baseline['flash'][:2]+[str(port)]+baseline['flash'][3:-1]+[str(BUILD/d.PKG)]
    meta=dict(**flash_identity(info,bound),reset=reset,flash=flash,phase='prepared',terminal=False)
    def save():
        d.t.receipt(out/'metadata.json',meta)
    reset_log=out/'reset.log'
    with reset_log.open('xb') as log,(out/'flash.log').open('xb') as output:
        save()
        # Retain the original flasher ownership through completion. Never retry or kill it.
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
    try:
        d.collect_boot(bound,TRIAL)
    except ValueError:
        # The original collector requires a radio timeout. Preserve that
        # exact path except for a proven pre-radio self-test failure.
        boot=TRIAL/'boot309'
        status=boot_record(read(boot/f'{SERIAL}.uart.bin'))
        if not status.get('stopped_before_control') or (boot/'result.json').exists():
            raise
        d.t.receipt(boot/'result.json',dict(**status,plan_sha256=bound))
    cold_gate(quiet_boot())
    verify_flash(info,bound)


def finish(info,bound,old,new):
    verify_ap1(True,info,bound,old)
    verify_flash(info,bound)
    boot=quiet_boot()
    post=verify_ap1(False,info,bound,new)
    check(binding(info)==bound,'different plan')
    return dict(trial=TRIAL.name,serial=SERIAL,plan_sha256=bound,stage='single-board-public-startup',
                complete_readback=post['whole_range_matches'],readback_sha256=post['sha256_read'],
                public_vectors=kat(boot),prior_g_quarantine=True,media_assessed=False,iq_captures=0)


def execute(step):
    check(step in ('identity','plan','preimage','install','check'),'wrong action')
    if step=='identity':
        info,_=candidate()
        return dict(identity=info,identity_sha256=sha(canonical(info)))
    info,new=frozen()
    if step=='plan':
        return plan(info)
    if step in ('preimage','install'):
        check(TRIAL!=SEALED,'closed public hardware window')
        check(SELF==PEER/'deploy_309_public.py' and Path.cwd()==ROOT,'no draft hardware access')
        d.absent(TRIAL/'flash309',TRIAL/'boot309',apdir(False))
    bound=binding(info)
    old=prior()
    if step=='preimage':
        return read_ap1(True,info,bound,old)
    if step=='install':
        install(info,bound,old)
        read_ap1(False,info,bound,new)
    return finish(info,bound,old,new)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('step',choices=('identity','plan','check'))
    step=cli.parse_args().step
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(execute(step)))


if __name__=='__main__':
    main()
