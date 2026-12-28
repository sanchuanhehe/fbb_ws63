"""Single RS01 G installation. Invoked only from the locked, frozen paired operator. No CLI or retry."""
import json
from pathlib import Path
import re
import sys

import rs01_release as release
import rq01_g as prior
from rs01_release import g, up, need, fields, read, sha, W, PACK, CONTROLLER, SIZE

INSTALL = release.ROOT
READBACK_SIZE = SIZE
RELEASE_MANIFEST = '21120677e26ce024926d56a190f5483064d3a75742c46529d54de86b0d5ec3c8'
HS, TARGET, o = prior.HS, prior.TARGET, prior.o
owners, request = prior.owners, prior.request
GATE = 'b1fc82ffb699f7aca07a31b307a155f3191460a535f26d908c57f479b9abd770'

# The old global export selection, package windows and boot checks remain unchanged.
d = release._profile(g.d, release.DOWN_SRC, ('apply',),
                     package_image=release.d.package_image, transmit=release.d.transmit,
                     LIVE_EXTENSION_WINDOWS=(SIZE,), PARENT_WINDOWS={SIZE:release.PREFIX})
boot = release._profile(g.boot, release.BOOT_SRC, ('boot',), receipt=release.boot.receipt)


def fixed():
    """Package and fixture identity only. The pending tail is not a physical readback."""
    manifest=release._pin(RELEASE_MANIFEST)
    need(INSTALL.resolve()==INSTALL and W.resolve()==W and INSTALL.parent==W.parent==g.ART and
         W.name=='hi3372-restart-slots-20261228' and INSTALL.name=='hi3372-restart-slots-g-install-20261228'
         and PACK==INSTALL/'verified-pack' and g.PROBE==o.g.PROBE and
         o.g.HI3372_CONTROLLER_PIN==CONTROLLER, 'RS01 fixture')
    read(g.PEER/'rq01_g.py',GATE)
    read(g.OWNERS,'21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7')
    read(o.g.BMIC_CONTROLLER,CONTROLLER)
    for pin in (HS/'openocd', HS/'cmsis-dap.cfg', TARGET):
        read(pin,o.PINS[pin])
    g.rom.check_image(read(g.LOADER))
    files=release.check(PACK)['files']
    need(files['manifest.json']==manifest,'wrong RS01 manifest')
    return dict(signed=release.SIGNED,previous_sha256=release.BEFORE,flash_sha256=release.FULL,
                manifest_sha256=manifest,predecessor_readback_sha256=release.rq.FULL,extension_sha256=release.EXT)


def _plan(plan):
    doc=json.loads(read(W/'plan.json',release._pin(plan)))
    pins=fixed()
    fields(doc,trial=W.name,serial=g.PROBE,flash_range=[release.START,release.START+SIZE],
           controller_sha256=CONTROLLER,g_package=release.INSTALL,g_restore=release.RESTORE,**pins)
    return pins


def _context():
    need(Path.cwd()==g.ROOT and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize and
         Path(__file__).absolute()==Path(__file__).resolve()==g.PEER/'restart_slots_g.py' and
         Path(release.__file__)==g.PEER/'rs01_release.py','RS01 guarded operator context')


def _program(params):
    _context()
    marker=read(INSTALL/'g-action-used')
    need(re.fullmatch(rb'[0-9a-f]{64}\n',marker),'missing RS01 one-use action')
    _plan(marker[:-1].decode())
    g.absent(INSTALL,'flash3372','first-boot','installed')
    g.absent(W,'media-abort.json','mode-abort.json','observe-attempt','observe','observed-3372')
    need(params==release.arguments(PACK,'install'),'wrong RS01 operation')
    proof=INSTALL/'flash3372'
    with g.handshake.p2_port() as fd:
        line=g.up.Line(fd)
        after=d.apply(line,up.upload,out=proof,**params)
        need(after==params['installed'],'wrong RS01 final B4')
        release.transfer(proof,params['original'],after)  # replay files only, before issuing normal boot
        boot.boot(line,params['original'],after,proof,INSTALL/'first-boot',verified=after,window=SIZE)


def receipt(plan,*,completed=True):
    fixed_inputs=_plan(plan)
    marker=(plan+'\n').encode()
    need(read(INSTALL/'g-action-used')==marker,'wrong RS01 action')
    if completed:
        need(read(INSTALL/'installed')==marker,'no verified RS01 installation')
    logs=[read(INSTALL/n) for n in ('owners-3372.log','owners-before-g.log','owners-after-g.log')]
    need(logs[0]==logs[1]==logs[2] and
         re.fullmatch(rb'HSLink=/dev/bus/usb/\d+/\d+, 309=/dev/bus/usb/\d+/\d+ P2=/dev/ttyUSB\d+ 309_uart=/dev/ttyUSB\d+\n',
                      logs[0]),'G or T remapped')
    proof=INSTALL/'flash3372'
    kw=release.arguments(PACK,'install')
    pending=release.transfer(proof,kw['original'],kw['installed'])
    return (fixed_inputs | g._ram(INSTALL/'ram-loader') |
            release.boot_receipt(INSTALL/'first-boot',proof,kw['installed'],pending))


def install(plan,guard):
    """The caller owns the paired lock, T state, immutable inputs and freshness guard."""
    _context()
    _plan(plan)
    # Reuse exact reviewed RQ01 listener, PMU wait, owners, marker-before-reset,
    # triple guard and finally/receipt order. No second authorization path.
    lane=release._profile(prior,GATE,('_loader','install'), INSTALL=INSTALL,PACK=PACK,
                          release=release,fixed=fixed,owners=owners,request=request,
                          _program=_program,receipt=receipt)
    return lane.install(plan,guard)
