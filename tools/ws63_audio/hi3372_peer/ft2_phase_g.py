"""One PHASE G install under the reviewed, guarded paired window only. No CLI."""
from pathlib import Path
import re
import sys

import ft2_phase_release as release
import restart_slots_g as old
from ft2_phase_release import (rs,g,need,read,W,PACK,SIZE,CONTROLLER,up,_pin,_profile)

INSTALL=release.ROOT
READBACK_SIZE=SIZE
RELEASE_MANIFEST='f0fe74702ac20929f2507b848c0d5a9ba72fa37b786b40ba5e9b72c7a980f192'
HS,TARGET,o=old.HS,old.TARGET,old.o
owners,request=old.owners,old.request
d=_profile(g.d,rs.DOWN_SRC,('apply',),package_image=release.d.package_image,
           transmit=release.d.transmit,LIVE_EXTENSION_WINDOWS=(),
           PARENT_WINDOWS={SIZE:SIZE})
boot=old.boot


def fixed():
    manifest=_pin(RELEASE_MANIFEST)
    need(INSTALL.resolve()==INSTALL and W.resolve()==W and INSTALL.parent==W.parent==g.ART and
         W.name=='hi3372-ft2-phase-20261228' and INSTALL.name=='hi3372-ft2-phase-g-install-20261228'
         and PACK==INSTALL/'verified-pack' and g.PROBE==o.g.PROBE and
         o.g.HI3372_CONTROLLER_PIN==CONTROLLER,'PHASE fixture')
    read(g.PEER/'rq01_g.py',old.GATE)
    read(g.OWNERS,'21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7')
    read(o.g.BMIC_CONTROLLER,CONTROLLER)
    for pin in (HS/'openocd',HS/'cmsis-dap.cfg',TARGET):
        read(pin,o.PINS[pin])
    g.rom.check_image(read(g.LOADER))
    files=release.check(PACK)['files']
    need(files['manifest.json']==manifest,'wrong PHASE manifest')
    pins=dict(signed=release.SIGNED,previous_sha256=release.BEFORE,
              flash_sha256=release.FULL,manifest_sha256=manifest)
    return pins


def _context():
    need(Path.cwd()==g.ROOT and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize and
         Path(__file__).absolute()==Path(__file__).resolve()==g.PEER/'ft2_phase_g.py' and
         Path(release.__file__)==g.PEER/'ft2_phase_release.py','PHASE guarded operator context')


def receipt(plan,*,completed=True):
    fixed_inputs=_lane._plan(plan)
    marker=(plan+'\n').encode()
    need(read(INSTALL/'g-action-used')==marker,'wrong PHASE action')
    if completed:
        need(read(INSTALL/'installed')==marker,'no verified PHASE installation')
    logs=[read(INSTALL/n) for n in ('owners-3372.log','owners-before-g.log','owners-after-g.log')]
    need(logs[0]==logs[1]==logs[2] and
         re.fullmatch(rb'HSLink=/dev/bus/usb/\d+/\d+, 309=/dev/bus/usb/\d+/\d+ P2=/dev/ttyUSB\d+ 309_uart=/dev/ttyUSB\d+\n',
                      logs[0]),'G or T remapped')
    proof=INSTALL/'flash3372'
    kw=release.arguments(PACK,'install')
    pending=release.transfer(proof,kw['original'],kw['installed'])
    return (fixed_inputs | g._ram(INSTALL/'ram-loader') |
            release.boot_receipt(INSTALL/'first-boot',proof,kw['installed'],pending))


# One-use marker, owners, exact transcript replay before boot and postflight.
_lane=_profile(old,release.previous.G_SRC,('_plan','_program','install'),release=release,W=W,INSTALL=INSTALL,
               PACK=PACK,SIZE=SIZE,d=d,up=up,boot=boot,_context=_context,fixed=fixed,receipt=receipt)
install=_lane.install
