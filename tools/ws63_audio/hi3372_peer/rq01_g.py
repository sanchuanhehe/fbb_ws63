"""One direct RQ01 installation via the existing signed P2 loader. No autonomous recovery."""
from pathlib import Path
import os
import re
import subprocess
import sys
import time

import rq01_release as release
from rq01_observe import W, INSTALL, RELEASE_MANIFEST, CONTROLLER, o
from rq01_release import g, d, sha, need, fields, read

PACK = INSTALL/'verified-pack'
HS = o.g.BIN
TARGET = o.g.SDK/'opensource/openocd/tcl/target/hi3372.cfg'
RESET = ('adapter speed 100; reset_config none; gdb_port disabled; tcl_port disabled; '
         'telnet_port disabled; init; echo [hi3372_chip_reset run]; shutdown')


def fixed():
    """Validate the shipped application, loader and restore pair, not current flash."""
    need(INSTALL.resolve()==INSTALL and INSTALL.parent==W.parent==g.ART and
         g.PROBE==o.g.PROBE and o.g.HI3372_CONTROLLER_PIN==CONTROLLER, 'G fixture')
    read(g.OWNERS,'21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7')
    read(o.g.BMIC_CONTROLLER,CONTROLLER)
    for pin in (HS/'openocd', HS/'cmsis-dap.cfg', TARGET):
        read(pin,o.PINS[pin])
    g.rom.check_image(read(g.LOADER))
    files=release.check(PACK)['files']
    need(files['manifest.json']==RELEASE_MANIFEST,'G manifest')
    return dict(signed=release.SIGNED,previous_sha256=release.prior.FULL,flash_sha256=release.FULL,
                manifest_sha256=RELEASE_MANIFEST)


def owners(root, name):
    with (root/name).open('xb') as f:
        subprocess.run(['bash',g.OWNERS],stdout=f,stderr=subprocess.STDOUT,check=True)
    return read(root/name)


def request():
    return [str(HS/'openocd'),'-f',str(HS/'cmsis-dap.cfg'),'-c',
            f'adapter serial {g.PROBE}; set HI3372_MCPU_DEBUG 1','-f',str(TARGET),'-c',RESET]


def _loader():
    ram = INSTALL/'ram-loader'
    armed = ram/'handshake/armed'
    env = dict(PATH=os.environ['PATH'],LANG='C',LC_ALL='C',PYTHONNOUSERSITE='1')
    with (INSTALL/'rom-loader.log').open('xb') as f:
        args = [sys.executable,'-B',str(g.PEER/'rom_loader.py'),str(g.LOADER),str(ram),'--seconds','33']
        with subprocess.Popen(args,env=env,stdout=f,stderr=subprocess.STDOUT) as listener:
            limit=time.monotonic()+5
            while not (armed.is_file() and armed.stat().st_size):
                need(listener.poll() is None and time.monotonic()<limit, 'no P2 listener')
                time.sleep(.03)
            need(listener.poll() is None and 0 <= time.monotonic_ns()-int(read(armed)) < 5_000_000_000,
                 'stale P2 listener')
            with (ram/'pmu.log').open('xb') as log:
                rc = subprocess.run(request(),stdout=log,stderr=subprocess.STDOUT).returncode
            with (ram/'pmu.exit').open('x') as code:
                print(rc,file=code)
            need(listener.wait()==0,'signed loader did not start')
    return g._ram(ram)


def _program(params):
    # D2 is reachable only through apply's independent extension and full readback gates.
    need(params['action']=='install' and params['window']==g.SIZE and params['partial'] is None and
         sha(params['original'])==release.prior.FULL and sha(params['installed'])==release.FULL and
         sha(params['pkg'])==release.INSTALL,'noncanonical P2 operation')
    target=INSTALL/'flash3372'
    with g.handshake.p2_port() as fd:
        line=g.up.Line(fd)
        after=d.apply(line,g.up.upload,out=target,**params)
        need(after==params['installed'],'unexpected P2 verify response')
        g.boot.boot(line,params['original'],after,target,INSTALL/'first-boot',verified=after,window=g.SIZE)


def receipt(plan,*,completed=True):
    """Replay initial page, whole B4/D2/B4, including every response and the original boot."""
    marker=(plan+'\n').encode()
    need(read(INSTALL/'g-action-used')==marker,'wrong G action')
    if completed:
        need(read(INSTALL/'installed')==marker,'no verified G install')
    ports=[read(INSTALL/n) for n in ('owners-3372.log','owners-before-g.log','owners-after-g.log')]
    need(ports[0]==ports[1]==ports[2] and
         re.fullmatch(rb'HSLink=/dev/bus/usb/\d+/\d+, 309=/dev/bus/usb/\d+/\d+ P2=/dev/ttyUSB\d+ 309_uart=/dev/ttyUSB\d+\n',
                      ports[0]),'G or 309 remapped')
    proof=INSTALL/'flash3372'
    kw=release.arguments(PACK,'install')
    before,after=kw['original'],kw['installed']
    need(read(proof/'before.bin')==before and read(proof/'after.bin')==after,'G whole image mismatch')
    pending=g._transfer(proof,before,after)
    return fixed() | g._ram(INSTALL/'ram-loader') | g._boot(INSTALL/'first-boot',proof,after,pending)


def install(plan, guard):
    """Called only under the paired device lock. Stop with all receipts intact on any fault."""
    need(Path.cwd()==g.ROOT and sys.flags.isolated and sys.flags.dont_write_bytecode and
         re.fullmatch('[0-9a-f]{64}',plan),'G installation context')
    need({p.name for p in INSTALL.iterdir()}=={'verified-pack'},'G operation already used')
    need(guard()['plan_sha256']==plan,'unbound trial')
    fixed()
    kw=release.arguments(PACK,'install')
    before=owners(INSTALL,'owners-3372.log')
    need(guard()['plan_sha256']==plan and owners(INSTALL,'owners-before-g.log')==before,'G ownership')
    with (INSTALL/'g-action-used').open('x') as f:
        print(plan,file=f)
    try:
        _loader()
        need(guard()['plan_sha256']==plan and kw==release.arguments(PACK,'install'),'changed G inputs')
        _program(kw)
    finally:
        owners(INSTALL,'owners-after-g.log')
    result=receipt(plan,completed=False)
    with (INSTALL/'installed').open('x') as f:
        print(plan,file=f)
    return result
