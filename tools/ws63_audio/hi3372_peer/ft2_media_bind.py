"""Private reuse of the frozen PH01 readers for 297-page FT2 media builds. No CLI."""
import re
from types import SimpleNamespace

import ft2_phase_release as ph
import ft2_phase_g as prev
import ft2_phase_observe as obs
from ft2_phase_release import _profile, _pin, g, rs, read, need, fields, sha, SIZE, START, PAGE

RELEASE='9cbf7952c5505cc29dbb1cd3371ae9a589648357a51a8a2815906eadd1cb2c5f'
DEPLOY='b8b70b443cb828c3dd7493a57be7aeaf051193e1164f82eb8a561b23217f4b58'
OBSERVER='ff33ebd74b118d743f87bc0555e161b32e863e0feca6c635e69a817450269412'
for mod,pin in ((ph,RELEASE),(prev,DEPLOY),(obs,OBSERVER)):
    read(g.PEER/(mod.__name__+'.py'),pin)
need((START,PAGE,SIZE,START+SIZE)==(0x2d000,4096,297*4096,0x156000)
     and SIZE not in g.d.MEDIA_EXPANSIONS,'wrong FT2 application span')


def packaging(r,prior):
    """Reuse the preceding full B4, six-file pair, normal loader and boot transcript."""
    need(r.PRIOR==prior.ROOT and r.PRIOR!=r.ROOT and r.W!=prior.W and
         r.BEFORE==prior.FULL and r.RESTORE==prior.INSTALL!=prior.RESTORE,'wrong FT2 predecessor')
    replay=_profile(ph,RELEASE,('predecessor_files','baseline'),p0=prior,previous=r.previous,
                    PRIOR=r.PRIOR,PRIOR_INPUTS=r.PRIOR_INPUTS,PRIOR_PLAN=r.PRIOR_PLAN,PRIOR_SEAL=r.PRIOR_SEAL)
    d=_profile(g.d,rs.DOWN_SRC,('prepare','package_image','download_command','transmit'),
               APPLICATION_WINDOWS=(SIZE,),LIVE_EXTENSION_WINDOWS=(),PARENT_WINDOWS={SIZE:SIZE},
               RESTORE_RELEASES={SIZE:r.RESTORE_TARGET})
    sdk=_profile(ph.p0,ph.P0_SRC,('_sdk_read',),BUILD=r.BUILD,SEAL=r.SEAL)
    build=_profile(rs,ph.p0.RS_SRC,('images',),BUILD=r.BUILD,SEAL=r.SEAL,ELF=r.ELF,SIGNED=r.SIGNED,
                   AUDIT=r.AUDIT,baseline=replay.baseline,read=sdk._sdk_read)
    def images():
        before,after=build.images()
        r.manifest()
        need(len(before)==len(after)==SIZE and sha(before)==r.BEFORE and sha(after)==_pin(r.FULL)
             and r.FULL!=r.BEFORE and r.SIGNED!=prior.SIGNED and r.ELF!=prior.ELF
             and after[r.LENGTH:]==before[r.LENGTH:],'wrong FT2 image or suffix')
        return before,after
    pair=_profile(ph.p0,ph.P0_SRC,('_files','_summary','audit','transfer'),d=d,images=images,
        rs=SimpleNamespace(SIGNED=prior.SIGNED,rq=rs.rq),
        **{k:getattr(r,k) for k in ('BUILD','SIGNED','BEFORE','FULL','PRIOR','RESTORE_TARGET',
                                     'RESTORE','INSTALL','ELF','AUDIT','SEAL')})
    api=_profile(rs,ph.p0.RS_SRC,('prepare','check','arguments'),BUILD=r.BUILD,SIGNED=r.SIGNED,
                 PREFIX=SIZE,rq=prior,d=d,images=images,_files=pair._files,_summary=pair._summary)
    return SimpleNamespace(d=d,images=images,**vars(replay),**vars(api),**vars(pair))


def observer(m):
    """Bind a private observer to the reviewed window without touching any global operator."""
    r=m.release
    media=obs.media
    reader=obs.rs
    o=_profile(media,obs.OPERATOR,(
        'profile','g_signed','g_image','environment','preflight','layout','log_proof','idle_state',
        'raw_witness','snapshot','require_armed','arm_digest','marker_info','observe','window_witness'),
        RS01=r.W,_rs01=lambda:m)
    for name in ('get','absent','outdir','once','no_abort','read','sha','SELF','ART','PEER','TOOLS','ROOT','PINS'):
        setattr(o,name,getattr(media,name))
    old=_profile(reader,obs.READER,('records',),W=r.W,o=o,_scope=m._scope)
    decoder=SimpleNamespace(read_pair=obs.base.decoder.read_pair,read_sed=obs.ft2_sync64.read_sed,
                            host_retirements=obs.base.decoder.host_retirements)
    p0=_profile(obs.base,obs.P0_READER,('_resolve','evidence','records'),release=r,_retained=old,decoder=decoder)
    retained=_profile(obs,OBSERVER,('_resolve','records','evidence'),_p0=p0)
    rows=_profile(reader,obs.READER,('objects','references','_program'),W=r.W,old=m.base,
                  release=r,BUILD=m.BUILD,_template=m._template,_resolve=m._resolve)
    check=_profile(reader.old,reader.READER,('armed','raw_witness','extract'),W=r.W,
        _scope=m._scope,_template=m._template,references=rows.references,o=o,spec=m.spec,
        RELEASE_MANIFEST=m.deploy.RELEASE_MANIFEST,
        release=SimpleNamespace(SIGNED=r.SIGNED,ELF=r.ELF,FULL=r.FULL,prior=m.base.release,read=r.read))
    o.snapshot=_profile(media,obs.OPERATOR,('snapshot',),raw_witness=check.raw_witness,layout=o.layout,
                        profile=o.profile,environment=o.environment,g_image=o.g_image).snapshot
    api=_profile(obs,OBSERVER,('program','layout','extract'),release=r,deploy=m.deploy,W=r.W,
                 PROFILE=m.PROFILE,_scope=m._scope,spec=m.spec,objects=lambda:m.objects(),
                 _program=rows._program,_checked=check)
    return SimpleNamespace(o=o,retained=retained,armed=check.armed,raw_witness=check.raw_witness,
                           **vars(rows),**vars(api))


def fixed(r,manifest):
    """No action. Recheck the archived fixture, loader, software and all six pack files."""
    need(r.ROOT.resolve()==r.ROOT and r.W.resolve()==r.W and r.ROOT.parent==r.W.parent==g.ART and
         r.PACK==r.ROOT/'verified-pack' and g.PROBE==prev.o.g.PROBE and
         prev.o.g.HI3372_CONTROLLER_PIN==ph.CONTROLLER,'FT2 fixture')
    read(g.PEER/'rq01_g.py',prev.old.GATE)
    read(g.OWNERS,'21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7')
    read(prev.o.g.BMIC_CONTROLLER,ph.CONTROLLER)
    for path in (prev.HS/'openocd',prev.HS/'cmsis-dap.cfg',prev.TARGET):
        read(path,prev.o.PINS[path])
    g.rom.check_image(read(g.LOADER))
    need(r.check(r.PACK)['files']['manifest.json']==_pin(manifest),'wrong package manifest')
    return dict(signed=r.SIGNED,previous_sha256=r.BEFORE,flash_sha256=r.FULL,manifest_sha256=manifest)


def receipt(m,plan,completed):
    """Offline replay of the matching one-shot, three ownership checks, B4/D2/B4 and boot."""
    pins=m._lane._plan(plan)
    root=m.INSTALL
    marker=(plan+'\n').encode()
    need(read(root/'g-action-used')==marker,'wrong FT2 action')
    if completed:
        need(read(root/'installed')==marker,'no verified FT2 installation')
    logs=[read(root/n) for n in ('owners-3372.log','owners-before-g.log','owners-after-g.log')]
    need(logs[0]==logs[1]==logs[2] and
         re.fullmatch(rb'HSLink=/dev/bus/usb/\d+/\d+, 309=/dev/bus/usb/\d+/\d+ P2=/dev/ttyUSB\d+ 309_uart=/dev/ttyUSB\d+\n',
                      logs[0]),'G or T remapped')
    proof=root/'flash3372'
    kw=m.release.arguments(m.PACK,'install')
    pending=m.release.transfer(proof,kw['original'],kw['installed'])
    return (pins | g._ram(root/'ram-loader') |
            m.release.boot_receipt(root/'first-boot',proof,kw['installed'],pending))
