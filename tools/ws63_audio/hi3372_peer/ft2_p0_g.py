"""One FT2/P0 G install under the frozen paired operator only. No CLI, retry or restore."""
from pathlib import Path
import re
import sys

import ft2_p0_release as release
import restart_slots_g as old
from ft2_p0_release import (rs, g, need, read, W, PACK, SIZE, CONTROLLER,
                            up, _pin, _profile)

INSTALL = release.ROOT
READBACK_SIZE = SIZE
RELEASE_MANIFEST = '54115a9ef0386e61f06a34ba2c564dd5e6e14227528aafeb0fa4466580f87e24'
G_SRC = '7f170b4b771c6934db13fab5176328e5a770602ddf845c17c0d3b3403df675b5'
HS, TARGET, o = old.HS, old.TARGET, old.o
owners, request = old.owners, old.request

# No pending sector. Reuse the RS01 same-session boot and the common loader
# with a private whole-span profile for both the command and the package.
d=_profile(g.d,rs.DOWN_SRC,('apply',),package_image=release.d.package_image,
           transmit=release.d.transmit,LIVE_EXTENSION_WINDOWS=(),PARENT_WINDOWS={SIZE:SIZE})
boot=old.boot


def fixed():
    manifest=_pin(RELEASE_MANIFEST)
    need(INSTALL.resolve()==INSTALL and W.resolve()==W and INSTALL.parent==W.parent==g.ART and
         W.name=='hi3372-ft2-p0-20261228' and INSTALL.name=='hi3372-ft2-p0-g-install-20261228'
         and PACK==INSTALL/'verified-pack' and g.PROBE==o.g.PROBE and
         o.g.HI3372_CONTROLLER_PIN==CONTROLLER, 'FT2/P0 fixture')
    read(g.PEER/'rq01_g.py',old.GATE)
    read(g.OWNERS,'21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7')
    read(o.g.BMIC_CONTROLLER,CONTROLLER)
    for pin in (HS/'openocd',HS/'cmsis-dap.cfg',TARGET):
        read(pin,o.PINS[pin])
    g.rom.check_image(read(g.LOADER))
    files=release.check(PACK)['files']
    need(files['manifest.json']==manifest,'wrong FT2/P0 manifest')
    return dict(signed=release.SIGNED,previous_sha256=release.BEFORE,
                flash_sha256=release.FULL,manifest_sha256=manifest)


def _context():
    need(Path.cwd()==g.ROOT and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize and
         Path(__file__).absolute()==Path(__file__).resolve()==g.PEER/'ft2_p0_g.py' and
         Path(release.__file__)==g.PEER/'ft2_p0_release.py','FT2/P0 guarded operator context')


def receipt(plan,*,completed=True):
    fixed_inputs=_lane._plan(plan)
    marker=(plan+'\n').encode()
    need(read(INSTALL/'g-action-used')==marker,'wrong FT2/P0 action')
    if completed:
        need(read(INSTALL/'installed')==marker,'no verified FT2/P0 installation')
    logs=[read(INSTALL/n) for n in ('owners-3372.log','owners-before-g.log','owners-after-g.log')]
    need(logs[0]==logs[1]==logs[2] and
         re.fullmatch(rb'HSLink=/dev/bus/usb/\d+/\d+, 309=/dev/bus/usb/\d+/\d+ P2=/dev/ttyUSB\d+ 309_uart=/dev/ttyUSB\d+\n',
                      logs[0]),'G or T remapped')
    proof=INSTALL/'flash3372'
    kw=release.arguments(PACK,'install')
    pending=release.transfer(proof,kw['original'],kw['installed'])
    return (fixed_inputs | g._ram(INSTALL/'ram-loader') |
            release.boot_receipt(INSTALL/'first-boot',proof,kw['installed'],pending))


# The inherited _program enforces single use, initial/terminal guards, retained
# replay before boot, and passes the verified final bytes without another B4.
_lane=_profile(old,G_SRC,('_plan','_program','install'),release=release,W=W,INSTALL=INSTALL,
               PACK=PACK,d=d,up=up,boot=boot,_context=_context,fixed=fixed,receipt=receipt)
install=_lane.install
