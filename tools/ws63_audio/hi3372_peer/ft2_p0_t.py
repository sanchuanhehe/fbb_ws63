"""Single isolated maintenance install for 23121309. No G action, retry, media or automatic restore.

Only explicit preimage/install CLI stages may request devices in the reviewed
repository operator. The default and all evidence functions are offline.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from types import SimpleNamespace

SELF=Path(__file__).resolve()
ROOT=Path.cwd()
F=ROOT/'tools/ws63_audio/hi3372_peer'
ART=ROOT/'artifacts/ws63-audio'
TRIAL=ART/'hi3372-ft2-p0-309-install-20261228'
MEDIA=ART/'hi3372-ft2-p0-20261228'
BUILD_NAME='build-fangge-media-309-ft2-p0-20261228-r5'
BUILD=ART/BUILD_NAME
PROFILE='FT2_P0_309_ISOLATED'
GROOT=ART/'hi3372-ft2-phy-code-20261228'
G_PLAN='851c971a9fda4d7f3e8095b0018ef7d5ff313abb0802aa6d61bd28afd8f529e7'
G_RESULT='1ce1222a78caa0f1e61646db53c562b80584d2b12fa444e429353424330024c9'
PRIOR='f0f67f49d24edeb8f84725c221d9fb3aadfd312f3e846b623786de5c6cb246df'
BASE=0x230000
PAGE=4096
# No device stage accepts computed identities as approval. Bind the entire
# inspect() record only after the real image, arguments and range are reviewed.
RELEASE=dict(
    source='359c2b1faa21cd3661e2ca5b705321f69837328e',
    manifest='8efc6b27c79045db8a50ba79573313bb7fb65075b7b6ace8639be2b22f5f49ba',
    elf='3b75fe521704843dc7984cb9eae8aae05b8fbdd22bfd600c9ee61878ce1924e5',
    signed='89ece8b75fb5165127fcd7d5846abda3a5cb63543e5ee53014e49a3a0b812ff4',
    package='9715bc9610ac10bb8bbec8fa9b30444d4e4639df00a2e82e802c1e8a9d6335e2',
    length=1681536,application_scope=[0x230000,0x3cb000],read_scope=[0x230000,0x3cc000],
    preimage='29b1e8cbbab2f35bc65a6b10a99723442e5aab81fb1cc52c20b6129055a4e1aa',
    restore_prefix_sha256='6be38e34cbadb0a47924524791ff1a7c773a88adb1b8b81d8a3215a70ce6be33',
    application='9ae8b7118361d930b99f20f1f91931d6ec162a0e1b8ca28b3267c13f4d9e31f4',
    expected_readback='9f5277e4f955e1d93affa4c4672e42817fa9589e8da0bf2a2283acf353020390',
    guard_sha256='1eb7e3ed606a05e77972aa25fc417f5c07200893bc38e621ddd834c14ff6ec8c',
    unchanged_tail_sha256='1eb7e3ed606a05e77972aa25fc417f5c07200893bc38e621ddd834c14ff6ec8c',
    unchanged_tail=4096,expansion=[0x3cb000,0x3cc000,
        '58e9dce6acdcabb759fc66b079306c60a89388c53f163f690e313331a0f2b328',
        '1eb7e3ed606a05e77972aa25fc417f5c07200893bc38e621ddd834c14ff6ec8c'],
    rx_link='862734ddc1b35120444b286bca259f33d0089044b23e794ef45a604bf5672b08',
    dispatch_table=0x34fcc8,dispatch_targets=[0x34fcb0,0x34fcbc,0x34fcb8,0x34fcb4,0x34fcb4,0x34fcc0],
    clock_returns={'evt_task_gle_iob_statistics':0x34f048,
                   'native_evt_task_gle_iob_flush_and_free_txnode':0x34f636},
    registration=[0x350390],tx_mcs_version=1,unused_watch_links=True)
# If the image crosses TURN's last application sector, require independently
# reviewed [write_end, read_end, overwritten_extension_sha256, new_guard_sha256].
EXPANSION=[0x3cb000,0x3cc000,
    '58e9dce6acdcabb759fc66b079306c60a89388c53f163f690e313331a0f2b328',
    '1eb7e3ed606a05e77972aa25fc417f5c07200893bc38e621ddd834c14ff6ec8c']
OPS={
    'turn_install.py':'4c600a1727d3418f03acb51629ca17e977a5e54ada894c2ee9ca1c5b2c54084e',
    'turn_archive.py':'8fd292280b5fbe310c34c5bfa340109d81cb9c5952170b381028c8ed17c4ea10',
    'phy_boot.py':'d6b2f999ee0c8ba4a24278f7ef0c5a417eded05a4289bfd9955808ff6faa1e9e',
    'phy_time.py':'1c4416baeb1e2a30ee3139e37da142bb715ab55ac953edb66b3be9ad2f1b9dd9',
    'turn_window.py':'d470aaf1b335c4025de04a0abbb7a28bbe7fdb316286a612a64076379ecde46d',
    'turn_quarantine.py':'8c1533fb25c67bec07674ebe828144b375d554a22501d76173e26565776a219f',
}
for name,pin in OPS.items():
    path=(SELF.parent if name=='turn_quarantine.py' else F)/name
    if path.resolve()!=path or hashlib.sha256(path.read_bytes()).hexdigest()!=pin:raise ValueError('wrong '+name)
sys.path[:0]=[str(SELF.parent),str(F)]
import turn_quarantine as q
import phy_boot as g
import turn_install as turn
from turn_install import SERIAL, STEPS, FILES, canonical, check, d, hist, old, once, read, rs, sha, shared, window
check(turn.SELF==F/'turn_install.py' and g.HERE==F/'phy_boot.py' and q.PEER==F and
      Path(q.__file__)==SELF.with_name('turn_quarantine.py') and turn.ROOT==ROOT and
      turn.ART==ART and SERIAL==d.t.SERIAL=='23121309','operator identity')

def _g_history():
    """Historical files only. Two G MCPU halt/read/resume snapshots bracket one separate PMU boot."""
    script=read(g.W/'operator.tcl').decode()
    previous=0
    for step,digest in (
        ('before','851862de72d0df182070db895a5123666470cb85d8c2913d0e5942501b2e032d'),
        ('','d93dccf3eb5b6957f7e23990bb3db353bf08a74d961f342e4738e6f63c3ca566'),
        ('after','0c4b72a0f0686768b262fa5450b3614885f5a1e89bd42123cb9c28cbc4eb80e2')):
        folder=GROOT/step
        record=json.loads(read(folder/'command.json',digest))
        tcl=folder/'snapshot.tcl' if step else g.TCL
        data=read(tcl,record['script'])
        check(record['begin_ns']>previous and record['argv'][-2:]==['-f',str(tcl)] and
              record['argv'][-3].endswith('reset_config none'),'G review chronology')
        if step:check(data==g.snapshot_script(script,step),'G snapshot differs')
        else:check(record['script']==g.GATE,'G historical PHY boot differs')
        previous=record['begin_ns']
    for name in ('services.bin','acb-offset.bin'):
        check(read(GROOT/'after'/name)==read(g.IDLE/name),'non-idle G '+name)

def predecessor():
    """Replay both frozen reviews. Neither decides current ownership or permits reuse."""
    raw=read(q.INIT/'result.json',PRIOR)
    r=q.review()
    d.match(r,original_disposition='needs_review',original_unresolved=['Host publication/retirement'],
            watch_registered=True,watch_retired=False,normal_release=False,trial_failed=True,
            same_boot_reuse=False,may_restart=False,may_flash=False)
    d.match(r['progress'],p0_publication_crossed_at_p1=True)
    gi=json.loads(read(GROOT/'plan.json',G_PLAN))
    d.match(gi,ws63_observation=PRIOR,ws63_operations=0,media=0,flash=0,retries=0,rf=0,pmu=1,count=50)
    _g_history()
    gr=g.review()
    check(g.OUT==GROOT and gr==json.loads(read(GROOT/'result.json',G_RESULT)) and gr['no_peer'] is True and
          all(s['verified'] is True and s['count']==50 for s in gr['snapshots']),'isolated G')
    prior=turn.verified_install()
    d.match(prior,serial=SERIAL,trial=turn.TRIAL.name,expected_readback=q.FLASH,complete_readback=True)
    return dict(t_observation=sha(raw),quarantine_review=sha(canonical(r)),prior_t_receipt=prior['t_result_sha256'],
                prior_watch_retired=False,prior_normal_release=False,prior_failed=True,
                prior_g_plan=G_PLAN,prior_g_result=G_RESULT,prior_g_no_peer=True,
                prior_disposition=r['original_disposition'],original_unresolved=r['original_unresolved'])

def projection(length):
    """Whole prior witness retained even for a shorter install. Extra bytes are a prediction."""
    check(type(length) is int and length>0,'wrong length')
    base,end=d.rf.peer_announcer_interval(length)
    total=max(turn.TOTAL,end+PAGE-BASE)
    old_full=read(turn.TRIAL/'readback309/application.bin',q.FLASH)
    past=hist.old_history(ART)
    check(base==BASE and len(old_full)==turn.TOTAL==0x19b000 and total<=len(past)
          and old_full[turn.SPAN:]==past[turn.SPAN:turn.TOTAL],'uncovered or changed page history')
    before=old_full+past[turn.TOTAL:total]
    n=end-BASE
    ext=None if n<=turn.SPAN else [end,BASE+total,sha(before[turn.SPAN:n]),sha(before[n:n+PAGE])]
    return before,dict(application_scope=[base,end],read_scope=[base,base+total],
            preimage=sha(before),restore_prefix_sha256=sha(before[:n]),guard_sha256=sha(before[n:n+PAGE]),
            unchanged_tail_sha256=sha(before[n:]),unchanged_tail=total-n,expansion=ext)

# Exact manifest difference from the real TURN profile, not a wildcard.
P0=dict(version=1,frame=1,bandwidth=1,pilot=0,mcs=6,pdu=327,mic=4,flush=1,
        bn=1,slots=[11,11],residual_us=223)
DELTA=dict(pcm_retired_output_pacing_version=1,vendor_ft2_p0=True,pcm_tx_mcs_version=1,
           vendor_ft2_profile=P0,radio_review_catalog_version=3)
RADIO=b'ws63-pcm-ft2-2m-mcs6-p0-v1-secure-experimental'

def _config(m,driver,audit,rx):
    ref=json.loads(read(turn.BUILD/'manifest.json',turn.MANIFEST))
    args=ref['driver_command']['argv']
    check(args[2]==turn.BUILD.name and args[-1]=='--vendor-turn','reference')
    expected=dict(ref['driver_command'],argv=args[:2]+[BUILD.name]+args[3:]+['--pcm-retired-output-pacing','--vendor-ft2-p0'])
    check(driver==expected==m['driver_command'],'unexpected 309 driver')
    def config(x):return {k:v for k,v in x.items() if k not in ('repository','driver_command','files')}
    check(canonical(config(m))==canonical(dict(config(ref),**DELTA)),'unreviewed FT2 profile changes')
    prev='query-responder-link-audit.json'
    prior=json.loads(read(turn.BUILD/prev,ref['files'][prev]['sha256']))
    check(len(prior)==47 and prior.keys()<=audit.keys() and all(v is True for v in audit.values()),'responder links')
    prefix='evt_task_gle_iob_'
    pc,size=rx['functions']['native_'+prefix+'isr_cbk']
    stat,free=prefix+'statistics','native_'+prefix+'flush_and_free_txnode'
    check(type(rx['vendor_turn_version']) is int and rx['vendor_turn_version']==1 and
          rx['enabled'] is rx['full_acceptance'] is False and len(rx['edges'])==33 and
          rx['clock_returns']=={stat:rx['functions'][stat][0]+8,free:rx['functions'][free][0]+12} and
          rx['registration']==[rx['functions'][prefix+'create'][0]+0x92] and size==0x34 and pc%2==0 and
          rx['dispatch_table']==(pc+size+3)&~3 and
          rx['dispatch_targets']==[pc+x for x in (0x1e,0x2a,0x26,0x22,0x22,0x2e)],
          'missing TURN links')

def _linked(artifact,elf):
    """Recompute the same edges at the new locations. No historical PC reuses."""
    for name in ('rx_event_evidence','stack_audit','firmware_equivalence'):
        code=name+'.py'
        path=d.TOOLS/code
        check(read(path)==artifact('tools/'+code),'changed link reader '+name)
    import rx_event_evidence as rx
    for name in ('rx_event_evidence','stack_audit','firmware_equivalence'):
        check(Path(sys.modules[name].__file__)==d.TOOLS/(name+'.py'),'foreign '+name)
    asm,symbols,link=(artifact(n).decode() for n in ('linked.asm','symbols.txt','ws63-audio.map'))
    audit=rx.linked_rx_events(asm,symbols,link,False,turn_elf=elf)
    data=artifact('rx-event-link-audit.json')
    check((json.dumps(audit,indent=2)+'\n').encode()==data,'changed ELF link audit')
    overlay=json.loads(artifact('controller-overlay/manifest.json'))
    d.match(overlay,standard_llcp=True,native_config=True,rx_event_observation=False,tx_mcs_version=1,
          vendor_turn_aliases=['evt_task_gle_iob_'+s for s in ('isr_cbk','flush_and_free_txnode','status')])
    required={
        'evt_task_gle_iob_fill_txpd':('native_evt_task_gle_iob_fill_txpd','ft2_tx_control'),
        'ws63_audio_control_poll':('device_server_unused_watch_ready','retire_prehost_control_mode'),
        'device_server_unused_watch_ready':('ws63_device_discovery_server_radio_retired','ws63_device_discovery_server_stopped'),
        'retire_prehost_control_mode':('ws63_native_connection_quiescent','retire_pcm_watch'),
        'retire_pcm_watch':('device_server_unused_watch_ready','ws63_native_ssap_watch_retire'),
    }
    for caller,names in required.items():
        head=' <'+caller+'>:\n'
        check(asm.count(head)==1,'missing '+caller)
        body=asm.split(head,1)[1].split('\n\n',1)[0]
        targets=re.findall(r'\b(?:jal|j)\s+[^<\n]*<([^\n+>]+)>',body)
        check(all(n in targets for n in names),'missing calls from '+caller)
    return dict(rx_link=sha(data),dispatch_table=audit['dispatch_table'],clock_returns=audit['clock_returns'],
                dispatch_targets=list(audit['dispatch_targets']),registration=audit['registration'],
                tx_mcs_version=1,unused_watch_links=True)

def _candidate():
    raw=read(BUILD/'manifest.json')
    m=json.loads(raw)
    def artifact(name):
        row=m['files'][name]
        data=read(BUILD/name,row['sha256'])
        d.match(row,size=len(data))
        return data
    def doc(name):return json.loads(artifact(name+'.json'))
    _config(m,doc('driver-command'),doc('query-responder-link-audit'),doc('rx-event-link-audit'))
    image,package,loader,elf=map(artifact,(d.APP,d.PKG,'loaderboot.bin','ws63-audio.elf'))
    hist.package_layout(package,image,read(turn.BUILD/d.PKG,turn.PACKAGE)[116:31940])
    check(package[116:31924]==loader and all(s in elf for s in (
        b'RX_TURN version=1 ',b'RX_TURN_BLOCK offset=',b'QUERY_RESTART version=1 ',
        b'PREBIND_RETIRED generation=',b'PARTIAL_CONTROL_RETIRED generation=')),'loader or retiring profile')
    check(re.findall(rb'radio_profile=([^ ]+) iob_open_lead_events=',elf)==[RADIO],
          'wrong linked FT2 P0 selection')
    before,facts=projection(len(image))
    n=facts['application_scope'][1]-BASE
    after=image.ljust(n,b'\xff')+before[n:]
    check(before!=after and len(before)==len(after),'empty update')
    facts.update(_linked(artifact,elf))
    facts.update(source=m['repository']['base_commit'],manifest=sha(raw),elf=sha(elf),signed=sha(image),
                 package=sha(package),length=len(image),application=sha(after[:n]),expected_readback=sha(after))
    return facts,before,after

def inspect():return _candidate()[0]

def _bound(facts):
    check(type(RELEASE) is dict and canonical(facts)==canonical(RELEASE),'unbound FT2 P0 release')
    check(re.fullmatch('[0-9a-f]{40}',facts['source']) and canonical(facts['expansion'])==canonical(EXPANSION),
          'unreviewed source or extra page')

def profile():
    check(RELEASE is not None,'FT2 P0 has no approved image')
    facts,before,after=_candidate()
    _bound(facts)
    prior=predecessor()
    for name,h in turn.TOOLS.items():read(F/name,h)
    exclude=set(hist.previous_markers(ART))
    for s in STEPS:exclude.add(json.loads(read(turn.TRIAL/s/'result.json'))['nonce'])
    check(len(exclude)==7,'previous markers')
    operators={**turn.TOOLS,**OPS}
    for path in (Path(window.o.__file__),d.TOOLS/'control_campaign.py',d.TOOLS/'rx_event_evidence.py',
                 d.TOOLS/'stack_audit.py',d.TOOLS/'firmware_equivalence.py'):
        operators[path.name]=sha(read(path))
    transfer=old.verify_timing_operators()
    plan=dict(**facts,**prior,**DELTA,profile=PROFILE,trial=TRIAL.name,serial=SERIAL,build=BUILD.name,
          vendor_turn_version=1,pad=facts['application_scope'][1]-BASE-facts['length'],
          operators=operators,operator=sha(read(SELF)),transfer=transfer,original_whole=q.FLASH,
          prior_guard_sha256=q.GUARD,pre_reads=2,ap1_reads=3,installs=1,resets=1,retries=0,
          raw_restore_only=True,automatic_restore=False,listen_seconds=30,iq_captures=0,fangge_actions=0,
          media_session=False,same_boot_reuse=False,hardware_authorization_granted_by_review=False)
    return SimpleNamespace(TRIAL=TRIAL,BUILD=BUILD,plan=plan,before=before,after=after,
                           span=facts['application_scope'][1]-BASE,exclude=exclude)

def plan():return profile().plan
def binding(p=None):
    data=canonical((p or profile()).plan)
    check(read(TRIAL/'t-plan.json')==data,'changed FT2 plan')
    return sha(data)

def _files(name):
    out=TRIAL/name
    names=FILES[name]
    check(out.resolve()==out and {p.name for p in out.iterdir()}==names,'unexpected '+name+' files')
    paths={out/x for x in names}
    check(all(f.resolve()==f and f.is_file() and f.stat().st_nlink==1 for f in paths),'redirected evidence')
    return paths

def _stage(names):
    check(TRIAL.resolve()==TRIAL and {x.name for x in TRIAL.iterdir()}=={'t-plan.json',*names} and
          all(not x.is_symlink() and (x.is_dir() or x.is_file() and x.stat().st_nlink==1)
              for x in TRIAL.iterdir()),'stage changed or attempted already')

def evidence_files():
    _stage({*FILES,'preimage-review.json','install-review.json','installed.json'})
    return {TRIAL/n for n in ('t-plan.json','preimage-review.json','install-review.json',
            'installed.json')}.union(*(_files(k) for k in FILES))

def _batch(p,index,bound,nonce):
    check(type(index) is int and index in range(3) and re.fullmatch('[0-9a-f]{64}',bound) and
          re.fullmatch('[0-9a-f]{32}',nonce) and nonce not in p.exclude,'AP1 identity')
    out=TRIAL/STEPS[index]
    tag=f'FT2_P0_{index}_AP1={bound}-{nonce}'
    ref=turn.TRIAL/'readback309'
    cfg=read(ref/'readback.cfg','0c24725f44c0e6888b1c152aa1822dd40dc7775063ae4768afb4e4393abefb50').decode()
    command=f'ws63_ap1_dump {{{out/"application.bin"}}} 0x230000 {len(p.before):#x}'
    cfg=cfg.replace(f'ws63_ap1_dump {{{ref/"application.bin"}}} 0x230000 0x19b000',command)
    cfg,n=re.subn('echo TURN_2_AP1=[0-9a-f-]+','echo '+tag,cfg)
    check(n==1 and cfg.count(command)==1 and p.plan['read_scope']==[BASE,BASE+len(p.before)],'AP1 extent')
    return tag,[str(d.t.HS/'openocd'),'-s',str(d.t.HS),'-f',str(out/'readback.cfg')],cfg.encode()

def _proof(p,index,bound,nonce,rc):
    tag,cmd,cfg=_batch(p,index,bound,nonce)
    out=TRIAL/STEPS[index]
    check(json.loads(read(out/'command.json'))==cmd and read(out/'readback.cfg')==cfg,'AP1 command')
    data=read(out/'application.bin')
    log=read(out/'openocd.log')
    reference=p.after if index==2 else p.before
    tail=data[p.span:]
    check(type(rc) is int and rc==0 and data==reference and len(data)==len(p.before) and
          sha(data)==p.plan['expected_readback' if index==2 else 'preimage'] and
          sha(tail)==p.plan['unchanged_tail_sha256'] and sha(tail[:PAGE])==p.plan['guard_sha256'] and
          (sha(data[:turn.TOTAL])==q.FLASH)==(index!=2),'wrong read or guard')
    trace=[s for s in log.decode(errors='replace').splitlines() if
           s.startswith(('CODE_','dumped ','Dump image','Error:','Error :','shutdown command'))
           or '_AP1=' in s or 'READBACK_FAILED' in s]
    check(len(trace)==6 and re.fullmatch(fr'dumped {len(data)} bytes in \d+(?:\.\d+)?s .*',trace[1]) and
          trace==['CODE_BEGIN=running',trace[1],'Dump image success!',tag,'CODE_END=running',
                  'shutdown command invoked'],'AP1 trace')
    return dict(step=STEPS[index],serial=SERIAL,trial=TRIAL.name,nonce=nonce,plan_sha256=bound,
                scope=p.plan['read_scope'],bytes_read=len(data),openocd_exit=rc,log_sha256=sha(log),
                application_sha256=sha(data[:p.span]),sha256_read=sha(data),guard_page=sha(tail[:PAGE]),
                unchanged_tail_sha256=sha(tail),whole_range_matches=True,previous_verified_prefix=index!=2,
                observed_running=True,guard_page_matches=True)

def _receipt(p,index,bound):
    _files(STEPS[index])
    raw=read(TRIAL/STEPS[index]/'result.json')
    result=_proof(p,index,bound,json.loads(raw)['nonce'],0)
    check(canonical(result)==raw,'changed AP1 receipt')
    return result

def _rollback(p,bound,*,save=False):
    pair=[_receipt(p,i,bound) for i in range(2)]
    before=read(TRIAL/STEPS[0]/'application.bin',p.plan['preimage'])
    check(pair[0]['nonce']!=pair[1]['nonce'] and before==p.before==read(TRIAL/STEPS[1]/'application.bin'),
          'preimages differ or repeated')
    out=TRIAL/'rollback309'
    record=dict(trial=TRIAL.name,serial=SERIAL,plan_sha256=bound,application_scope=p.plan['application_scope'],
                read_scope=p.plan['read_scope'],application_sha256=sha(before[:p.span]),
                guard_sha256=sha(before[p.span:p.span+PAGE]),unchanged_tail_sha256=sha(before[p.span:]),
                full_read_sha256=sha(before),preimages=[sha(canonical(r)) for r in pair],
                prior_full_sha256=q.FLASH,raw_bytes_only=True,automatic_restore=False)
    if save:
        out.mkdir(mode=0o700)
        # guard.bin contains every unchanged byte from write end through read end.
        for file,data in [('application.bin',before[:p.span]),('guard.bin',before[p.span:]),
                          ('result.json',canonical(record))]:
            with (out/file).open('xb') as fp:
                fp.write(data);fp.flush();os.fsync(fp.fileno())
        for path in (out,TRIAL):
            fd=os.open(path,os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
    _files('rollback309')
    check(read(out/'application.bin',p.plan['restore_prefix_sha256'])+
          read(out/'guard.bin',p.plan['unchanged_tail_sha256'])==before and
          read(out/'result.json')==canonical(record),'invalid restore bytes or receipt')
    return record

def rollback():
    p=profile()
    return _rollback(p,binding(p))

def transfer(p,bound,port):
    check(binding(p)==bound,'unbound transfer')
    saved=_rollback(p,bound)
    reset,flash=old.command(port,p)
    pin=p.plan
    check(p.BUILD==BUILD and p.TRIAL==TRIAL and port==flash[2] and flash[-1]==str(BUILD/d.PKG) and
          read(Path(flash[-1]),pin['package'])[31940:-16]==read(BUILD/d.APP,pin['signed']) and
          d.rf.peer_announcer_interval(pin['length'])==tuple(pin['application_scope']) and
          sha(p.before)==pin['preimage'] and sha(p.after)==pin['expected_readback'] and
          sha(p.after[:p.span])==pin['application'] and p.after[p.span:]==p.before[p.span:],
          'wrong FT2 transfer')
    return dict(serial=SERIAL,profile=PROFILE,plan_sha256=bound,reset=reset,flash=flash,
                application_begin=BASE,application_end=BASE+p.span,read_scope=pin['read_scope'],
                preimage_sha256=pin['preimage'],image_sha256=pin['signed'],package_sha256=pin['package'],
                flasher_sha256=d.FLASHER_SHA,expected_readback_sha256=pin['expected_readback'],
                preimages=saved['preimages'],rollback_sha256=sha(canonical(saved)))

def boot_guard(raw):
    """A real no-parent timeout must still retire the prebind. Keep the original FAIL."""
    prior=d.boot_status(raw)
    window.marker(raw)
    check(not any(x in raw for x in (b' RX_TURN',b'PARENT_ENTRY ',b'PARENT_AUTH_',b'SERVICE_CHANNEL_READY ',
          b'QUERY_NATIVE_AUTH_',b'APP|exception',b'Reboot core:',b'[AUDIOPCM] OPEN ',b'[AUDIOPCM] START ')),
          'post-boot service activity')
    check(re.findall(rb'(?m)^\[ACore\] sle adv cbk in, event:(\d+) status:(\d+)\r?$',raw)==
          [(str(i).encode(),b'0') for i in range(6)] and raw.count(b'sle adv cbk in')==6 and
          all(raw.count(k)==1 for k in (b'sle start announce in',b'sle stop announce in',b'sle remove announce in')),
          'announce lifecycle')
    cursor=-1
    def one(name,pattern):
        nonlocal cursor
        key=b'[AUDIOCTRL] '+name.encode()+b' '
        lines=[line for line in raw.splitlines() if line.startswith(key)]
        check(len(lines)==1 and raw.count(key)==1 and raw.index(key)>cursor and
              re.fullmatch(pattern.encode(),lines[0][len(key):]),'missing or unsafe '+name)
        cursor=raw.index(key)
    one('PREBIND_WATCH','generation=1 irq=0')
    check(cursor<raw.index(b'sle start announce in')<raw.index(b'sle adv cbk in, event:0') and
          raw.index(b'sle adv cbk in, event:3')<raw.index(b'sle stop announce in'),'watch chronology')
    one('FAIL','where=device_server_parent_timeout code=0xfffffff8 stage=14')
    one('PREBIND_RETIRED','generation=1 queued=0 delivered=0 discarded=0 scope=lifetime irq=0')
    one('TM_RETIRED','generation=1 queued=0 delivered=0 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0')
    one('TM_HANDOFF_RETIRED','version=2 generation=1 performed=0 rejected=0 high_per_binding=0 '
        'indication_full=0 tm_full=0 core_full=0 scope=same-slot-two-stage-not-media irq=0')
    for tag,scope in [('CONNECTION','connection-state-only'),('SERVICE_NOTIFICATIONS','ssap-callbacks'),
                      ('SECURITY_NOTIFICATIONS','auth-encryption-callbacks'),('PARAMETER_NOTIFICATIONS','parameter-callbacks')]:
        counts=r'submitted=(\d+) completed=\1' if tag=='SERVICE_NOTIFICATIONS' else 'submitted=0 completed=0'
        one(tag+'_RETIRED',counts+r' rejected=0 pending=0 high=\d+ faults=0 producer=-?\d+ consumer=-?\d+ scope='+scope+' irq=0')
    one('HCI_QUEUE_RETIRED',r'generation=1 acb=65535 queued=(\d+) executed=\1 discarded=0 cancelled=0 rejected=0 '
        r'pending=0 invalid=0 context_errors=0 producer=-?\d+ consumer=-?\d+ scope=global-queues irq=0')
    one('HCI_FRAGMENT_RETIRED',r'removes=0 nonempty=0 cleared=0 faults=0 tid=-?\d+ scope=single-link-removal irq=0')
    one('PARAMETER_QUEUE_RETIRED','queued=0 executed=0 discarded=0 cancelled=0 rejected=0 pending=0 high=0 '
        'invalid=0 context_errors=0 scope=host-request-only irq=0')
    one('HCI_COMMANDS_RETIRED',r'submitted=(\d+) retired=\1 removed=\1 cleared=0 pending=0 high=\d+ faults=0 '
        r'owner=-?\d+ scope=selected-command-nodes-v3 irq=0')
    one('HCI_TIMERS_RETIRED',r'created=(\d+) create_failed=0 queued=0 executed=0 cancelled=0 deleted=\1 stale=0 '
        r'failures=0 pending=0 high=\d+ owner=-?\d+ scope=selected-command-timers irq=0')
    one('SECURITY_HCI_RETIRED','version=2 generation=1 classes=4 command_pending=0 timer_pending=0 '
        'command_faults=0 timer_faults=0 scope=boot-security-classes-not-controller-fence irq=0')
    # The SDK emits exactly four command-class balance rows even with no parent.
    classes=re.findall(rb'(?m)^\[AUDIOCTRL\] SECURITY_HCI_CLASS (.*)\r?$',raw)
    check(len(classes)==raw.count(b' SECURITY_HCI_CLASS ')==4,'class count')
    for i,(line,number) in enumerate(zip(classes,(1154051,7173,7174,7175))):
        pattern=(f'version=2 generation=1 class={i} raw={number} opcode={number&0x7fff} '+
                 r'submitted=(\d+) retired=\1 started=\1 create_failed=0 finished=\1 timeout=0 irq=0')
        check(re.fullmatch(pattern.encode(),line.removesuffix(b'\r')),'class resource mismatch')
    one('QUERY_OPEN_RX_SCOPE','version=1 generation=1 acb=65535 count=0 overflow=0 scope=controller-llcp-entry irq=0')
    one('QUERY_VENDOR_OPEN_RX_SCOPE','version=2 generation=1 acb=65535 count=0 ignored=0 overflow=0 '
        'scope=protected-parent-controller-entry irq=0')
    one('QUERY_FEATURE_RX_SCOPE','version=1 generation=1 acb=65535 count=0 overflow=0 irq=0')
    one('PARENT_ENTRY_SCOPE','version=1 generation=1 capacity=8 used=0 omitted=0 invalid=0 zero_clock=0 '
        'scope=first-retired-prefix irq=0')
    one('PARTIAL_CONTROL_RETIRED','generation=1 conn=65535 acquired=0 pcm_attached=0 irq=0')
    # Unlike the connected server, this case has one explicit STOP and no terminate.
    # device_server_report() can only emit the journal after fault_control_retired.
    disc=[v for v in raw.splitlines() if v.startswith(b'[AUDIODISC] ')]
    check(len(disc)==raw.count(b'[AUDIODISC] ')==4 and raw.index(disc[0])>cursor and
          re.fullmatch(rb'\[AUDIODISC\] SCOPE version=3 generation=1 mode=1 phase=5 fault=0 starts=1 enabled=1 '
             rb'stops=1 disabled=1 terminated=0 removes=1 removed=1 reports=0 partial=0 invalid=0 capacity=0 '
             rb'stale=0 updates=0 saturated=0 queued=0 report_drops=0 control_drops=0 ingress_invalid=0 '
             rb'irq_callbacks=\d+ connections=0 last_api=0 configure_api=0 native_status=0 no_connect=0 irq=0',disc[0])
          and disc[2].startswith(b'[AUDIODISC] LOCAL type=0 address=026300000309 ') and
          disc[3]==b'[AUDIODISC] END eligible=0 scope=radio-discovery-only-not-PCM-capability-or-connection irq=0',
          'discovery journal')
    times=re.fullmatch(rb'\[AUDIODISC\] TIME begin=(\d+) active=(\d+) stop=(\d+) stopped=(\d+) removed=(\d+) '
        rb'done=(\d+) callback_first=(\d+) callback_last=(\d+) scope=local-processing-and-ingress-not-RF irq=0',disc[1])
    check(times,'discovery timing missing')
    a,b,c,e,f,h,lo,hi=map(int,times.groups())
    check(0<a<=b<=c<=e<=f<=h<2**64 and 0<lo<=hi<=h,'discovery timing')
    return dict(boot=prior,discovery_retired=True,prebind_retired=True,partial_control_retired=True,stage=99,timeout_preserved=True,
                parent_seen=False,normal_release=False,media_pass=None,same_boot_reuse=False)

def isolated_boot(p,bound):
    _files('flash309');_files('boot309')
    shared.flash_evidence(TRIAL/'flash309',p.plan['length'],lambda port:transfer(p,bound,port))
    boot=old.verify_boot(bound,t=p)
    result=boot_guard(read(TRIAL/'boot309'/f'{SERIAL}.uart.bin'))
    check(result['boot']==boot,'passive UART receipt')
    return result

SITE='g-isolated-t-unchanged-exclusive'
PRE={'preimage-review.json',*STEPS[:2],'rollback309'}
def _review(p,bound,action,approval,site):
    check(site==SITE and action in ('preimage','install'),'independent site review required')
    ref=bound if action=='preimage' else sha(canonical(_rollback(p,bound)))
    check(approval==ref and binding(p)==bound,'unreviewed stage')
    return dict(serial=SERIAL,trial=TRIAL.name,action=action,reviewed=ref,
                plan_sha256=bound,site_attestation=site,owners_sha256=q.old.OWN,
                original_turn_failed=True,watch_retired_in_turn=False,normal_release_in_turn=False,
                allowed_resets=int(action=='install'),allowed_installs=int(action=='install'),retries=0)

def _reviewed(p,bound,action):
    raw=read(TRIAL/(action+'-review.json'))
    item=json.loads(raw)
    check(raw==canonical(_review(p,bound,action,item['reviewed'],item['site_attestation'])),'changed '+action+' review')
    return sha(raw)

def _preflight(p,bound,action):
    check(action in ('preimage','install') and not os.path.lexists(MEDIA),'wrong stage or media already started')
    _stage(set() if action=='preimage' else PRE)
    if action=='preimage':return bound
    _reviewed(p,bound,'preimage')
    return sha(canonical(_rollback(p,bound)))

def preflight(action):
    p=profile()
    bound=binding(p)
    return dict(action=action,plan_sha256=bound,review_sha256=_preflight(p,bound,action),
                hardware_authorization_granted_by_review=False,site_check_required=True)

def verified(p,bound):
    _stage({*FILES,'preimage-review.json','install-review.json'}|
           ({'installed.json'} if (TRIAL/'installed.json').exists() else set()))
    audit={k:_reviewed(p,bound,k) for k in ('preimage','install')}
    checked=isolated_boot(p,bound)
    first,second,last=(_receipt(p,i,bound) for i in range(3))
    check(len({r['nonce'] for r in (first,second,last)})==3 and
          last['application_sha256']==p.plan['application'] and last['sha256_read']==p.plan['expected_readback'] and
          first['guard_page']==second['guard_page']==last['guard_page']==p.plan['guard_sha256'],'post-read')
    files={str(path.relative_to(TRIAL)):sha(read(path)) for name in FILES for path in _files(name)}
    check(p.plan['same_boot_reuse'] is checked['same_boot_reuse'] is False,'unexpected boot reuse')
    return dict({**p.plan,**checked},complete_readback=True,plan_sha256=bound,evidence_sha256=files,
             stage_reviews=audit,rollback_sha256=sha(read(TRIAL/'rollback309/result.json')),
             t_result_sha256=sha(read(TRIAL/'readback309/result.json')),
             t_signed_sha256=p.plan['signed'],t_flash_sha256=p.plan['expected_readback'])

def verified_install():
    p=profile()
    evidence_files()
    result=verified(p,binding(p))
    check(canonical(result)==read(TRIAL/'installed.json'),'altered FT2 receipt')
    return result

def _context():
    check(sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and __name__=='__main__'
          and Path.cwd()==ROOT==d.ROOT and SELF==F/'ft2_p0_t.py'==Path(sys.argv[0]).absolute()
          and Path(__file__).absolute()==SELF and Path(q.__file__).resolve()==F/'turn_quarantine.py'
          and TRIAL.resolve()==TRIAL==ART/'hi3372-ft2-p0-309-install-20261228'
          and BUILD.resolve()==BUILD==ART/BUILD_NAME
          and not os.path.lexists(MEDIA),'unreviewed context or started media')

def _owners():
    check(sha(rs._owners())==q.old.OWN,'new or occupied devices')

def _ap1(p,index,bound,used):
    _context()
    check(len(used)==index and binding(p)==bound,'unexpected AP1 step')
    out=TRIAL/STEPS[index]
    nonce=secrets.token_hex(16)
    check(nonce not in used,'repeated nonce')
    tag,cmd,cfg=_batch(p,index,bound,nonce)
    _owners()
    out.mkdir(mode=0o700)
    actual=d.t.ap1_read_command(SERIAL,{'application':(BASE,len(p.before))},out,read_commands=('echo '+tag,))
    check((actual,read(out/'readback.cfg'))==(cmd,cfg),'unexpected AP1 command')
    once(out/'command.json',cmd)
    rc=None
    try:
        try:
            with (out/'openocd.log').open('xb') as log:
                rc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=240).returncode
        finally:_owners()
        once(out/'result.json',_proof(p,index,bound,nonce,rc))
    except Exception as exc:
        once(out/'failed.json',dict(step=STEPS[index],plan_sha256=bound,nonce=nonce,
                                  openocd_exit=rc,issue=type(exc).__name__,retry=False))
        raise
    check(binding()==bound,'plan changed during AP1')
    return _receipt(p,index,bound)

def execute(action,approval=None,site=None):
    offline=dict(prior=predecessor,inspect=inspect,plan=plan,
         before_reads=lambda:preflight('preimage'),before_install=lambda:preflight('install'),
         recovery=rollback,check=verified_install)
    if action in offline:
        check(approval is site is None,'unexpected argument')
        return offline[action]()
    check(action in ('freeze','preimage','install') and type(approval) is str and
          re.fullmatch('[0-9a-f]{64}',approval),'explicit review digest required')
    _context()
    with (F/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=profile()
        if action=='freeze':
            check(site is None and sha(canonical(p.plan))==approval,'wrong plan digest')
            TRIAL.mkdir(mode=0o700)
            once(TRIAL/'t-plan.json',p.plan)
            return dict(plan_sha256=binding(p))
        bound=binding(p)
        check(_preflight(p,bound,action)==approval,'wrong review digest')
        review=_review(p,bound,action,approval,site)
        _owners()
        once(TRIAL/(action+'-review.json'),review)  # consume before first irreversible action
        if action=='preimage':
            used=set()
            for i in (0,1):
                _stage({'preimage-review.json',*STEPS[:i]})
                used.add(_ap1(p,i,bound,used)['nonce'])
            _stage({'preimage-review.json',*STEPS[:2]})
            return _rollback(p,bound,save=True)
        _stage(PRE|{'install-review.json'})
        used={_receipt(p,i,bound)['nonce'] for i in (0,1)}
        meta=transfer(p,bound,old.serial_target())
        out=TRIAL/'flash309'
        out.mkdir(mode=0o700)
        d.rf.mapping(out)
        _stage(PRE|{'install-review.json','flash309'})
        check(_reviewed(p,bound,'install')==sha(canonical(review)) and
              transfer(p,bound,old.serial_target())==meta and binding()==bound,'changed before install')
        _owners()
        d._serial_transfer(out,dict(meta,phase='prepared',terminal=False))
        d.collect_boot(bound,TRIAL)
        _owners()
        check(binding()==bound,'changed during transfer')
        isolated_boot(p,bound)
        _stage(PRE|{'install-review.json','flash309','boot309'})
        _ap1(p,2,bound,used)
        _stage({*FILES,'preimage-review.json','install-review.json'})
        once(TRIAL/'installed.json',verified(p,bound))
        return verified_install()

if __name__=='__main__':
    check(2<=len(sys.argv)<=4 and sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize,
          'use python3 -IB with a stage and explicit review where required')
    os.umask(0o077)
    sys.stdout.buffer.write(canonical(execute(*sys.argv[1:])))
