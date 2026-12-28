"""EDGE under the single guarded G/T window only. No separate operator or retry."""
from pathlib import Path
import sys

import ft2_edge_release as release
from ft2_edge_release import bind, rs, g, need, read, W, PACK, SIZE, CONTROLLER, up, _pin, _profile
from ft2_phase_g import old, boot, HS, TARGET, o, owners, request

INSTALL=release.ROOT
READBACK_SIZE=SIZE
RELEASE_MANIFEST='d258f79e3541a0bc811a1c48275630ab482a387ee1eefbf0adc2a6eed37d4937'
d=_profile(g.d,rs.DOWN_SRC,('apply',),package_image=release.d.package_image,
           transmit=release.d.transmit,LIVE_EXTENSION_WINDOWS=(),PARENT_WINDOWS={SIZE:SIZE})


def fixed():
    need(W==release.W==g.ART/'hi3372-ft2-edge-20261228' and
         INSTALL==release.ROOT==g.ART/'hi3372-ft2-edge-g-install-20261228' and
         PACK==release.PACK==INSTALL/'verified-pack','wrong EDGE paths')
    return bind.fixed(release,_pin(RELEASE_MANIFEST))


def _context():
    need(Path.cwd()==g.ROOT and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize and
         Path(__file__).absolute()==Path(__file__).resolve()==g.PEER/'ft2_edge_g.py' and
         Path(release.__file__)==g.PEER/'ft2_edge_release.py' and
         Path(bind.__file__)==g.PEER/'ft2_media_bind.py' and
         Path(sys.argv[0]).absolute()==g.PEER/'ft2_edge_window.py' and sys.argv[1:]==['install-g'],
         'EDGE guarded operator context')


def receipt(plan,*,completed=True):
    return bind.receipt(sys.modules[__name__],plan,completed)


_lane=_profile(old,bind.ph.previous.G_SRC,('_plan','_program','install'),release=release,W=W,
               INSTALL=INSTALL,PACK=PACK,SIZE=SIZE,d=d,up=up,boot=boot,
               _context=_context,fixed=fixed,receipt=receipt)
install=_lane.install
