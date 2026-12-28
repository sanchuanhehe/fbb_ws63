"""Offline PHASE image, restore and transcript checks. P0 to PHASE, 297 pages only."""
import json
from types import SimpleNamespace

import ft2_p0_release as p0
import ft2_p0_g as previous
from ft2_p0_release import (rs, g, ART, START, PAGE, CONTROLLER, need, fields, read, sha, _pin, _profile)

BUILD=ART/'hi3372-ft2-phase-sdk-20261228'
ROOT=ART/'hi3372-ft2-phase-g-install-20261228'
W=ART/'hi3372-ft2-phase-20261228'
PACK=ROOT/'verified-pack'
PRIOR=p0.ROOT
PRIOR_INPUTS=ART/'hi3372-ft2-p0-result-20261228/input.sha256'
PRIOR_SEAL='7a30d9583acb1b9b258ca46c356d5f6b45b1ac8c51aeed219fa84fe7d6064dfe'
PRIOR_PLAN='10f283bb9df704aa2c2dbe788fa92265ee56d847eab1a360f3f3802e65ee8421'
P0_SRC='b86cf47efe1a690181b526907a7a228119e6752cb7f08b81cd4dee002cf3b171'
P0_G_SRC='e690e94b0986418bd5322ad482526efb20529c5006c33df7bbfb1b6d082ee6f2'
read(g.PEER/'ft2_p0_release.py',P0_SRC)
read(g.PEER/'ft2_p0_g.py',P0_G_SRC)

SEAL='22589c3190f6742733b9406e1bb4917fe025a2b33dc558a8b40c1b77b4b9fb8a'
ELF='c3394f3e22cd784457f973182fbe94282e3193c5bf4a916acf2c9f53b7e2d73f'
SIGNED='94ef3e19b3aa275c7958dd2619170121c3ca1862d0bd2a02a45b3df2b617cb0e'
AUDIT='1432c3ed5a9b5d2223764ce5c185c06772baf9f699d641c4a8b52f5513fbff08'
MANIFEST='48c20f1f65c4f013414bddd51d210b191c2fc74b8b6d90abd716e9ef3f832275'
FULL='f857d42e2fc136af04f2bb32d1b9f376f80afc1dad43cf797e62c038ae700f23'
INSTALL='03e8d966714f5e6229257936eb4f1b8a29caa99a710ba87ad8c90c56c11c2438'
PAGES,SIZE,BEFORE=297,p0.SIZE,p0.FULL
RESTORE_TARGET,RESTORE='FT2_P0',p0.INSTALL
need(START==0x2d000 and PAGE==4096 and SIZE==PAGES*PAGE and START+SIZE==0x156000 and
     SIZE not in g.d.MEDIA_EXPANSIONS and SIGNED!=p0.SIGNED and ELF!=p0.ELF and
     FULL!=BEFORE and RESTORE!=p0.RESTORE,'wrong PHASE span or identity')
up,boot,boot_receipt=p0.up,p0.boot,p0.boot_receipt
d=_profile(g.d,rs.DOWN_SRC,('prepare','package_image','download_command','transmit'),
           APPLICATION_WINDOWS=(SIZE,),LIVE_EXTENSION_WINDOWS=(),PARENT_WINDOWS={SIZE:SIZE},
           RESTORE_RELEASES={SIZE:RESTORE_TARGET})


def predecessor_files():
    """Verify the old 31-file G install and its plan, never enroll new files."""
    bound={}
    for row in read(PRIOR_INPUTS,PRIOR_SEAL).decode('ascii').splitlines():
        digest,name=row.split('  ',1)
        path=g.ROOT/name
        if path.is_relative_to(PRIOR) or path==p0.W/'plan.json':
            need(path not in bound,'duplicate G predecessor input')
            read(path,_pin(digest))
            bound[path]=digest
    need(len(bound)==32 and bound.get(p0.W/'plan.json')==PRIOR_PLAN and
         bound.get(PRIOR/'flash3372/after.bin')==p0.FULL and
         set(bound)=={p0.W/'plan.json'}|{p for p in PRIOR.rglob('*') if p.is_file() or p.is_symlink()},
         'incomplete or changed G predecessor')
    return {*bound,PRIOR_INPUTS}


def baseline():
    """Replay the entire previous P0 install and read exactly the retained application."""
    predecessor_files()
    fields(previous.receipt(PRIOR_PLAN),signed=p0.SIGNED,flash_sha256=p0.FULL,
           previous_sha256=p0.BEFORE,manifest_sha256=previous.RELEASE_MANIFEST)
    prior=read(PRIOR/'flash3372/after.bin',p0.FULL)
    need(len(prior)==SIZE,'wrong P0 readback')
    return prior


# Frozen RS01 checks round the signed length up to 297 sectors. Bind the
# whole previous readback independently. No extension upload is supported.
_sdk=_profile(p0,P0_SRC,('_sdk_read',),BUILD=BUILD,SEAL=SEAL)
_build=_profile(rs,p0.RS_SRC,('images',),BUILD=BUILD,SEAL=SEAL,ELF=ELF,SIGNED=SIGNED,
                AUDIT=AUDIT,baseline=baseline,read=_sdk._sdk_read)


def manifest():
    m=json.loads(read(BUILD/'bounded/manifest.json',MANIFEST))
    fields(m['output'],**{'application.elf':ELF,'application_signed.bin':SIGNED})
    fields(m['tx_dispatch'],link_sha256=AUDIT)
    fields(m['stock_peer_phy_control'],frame=1,bandwidth=1,mcs=6,pilot=0,scope='pre_installation')
    fields(m['ft2_events'],version=1,bytes=96,diagnostic_only=True,symbol='hi3372_ft2_events',dli=[97,98])
    fields(m['ft2_sed'],version=2,bytes=96,points=4,symbol='hi3372_ft2_sed',
           first_window_only=True,diagnostic_only=True)
    fields(m['first_phase'],version=1,bytes=536,symbol='hi3372_first_phase',
           first_window_only=True,points=[1,9,250,270,290],lead_us=400000)
    fields(m['restart_slots'],sectors=297,tail_bytes=400,signed_bytes=1216112)
    native=json.loads(read(BUILD/'second-audit.json',AUDIT))['native_layout']
    for sym,n in (('hi3372_ft2_events',96),('hi3372_ft2_sed',96),('hi3372_first_phase',536)):
        fields(native[sym],size=n)
    return m


def images():
    before,after=_build.images()
    manifest()
    need(len(before)==len(after)==SIZE and sha(before)==BEFORE and sha(after)==FULL and
         before[-400:]==after[-400:],'wrong PHASE whole image or tail')
    return before,after


# Preserve P0's strict six-file comparison and same-span transcript replay,
# substituting only the predecessor and the new release pins.
_pair=_profile(p0,P0_SRC,('_files','_summary','audit','transfer'),BUILD=BUILD,SIGNED=SIGNED,
    BEFORE=BEFORE,FULL=FULL,PRIOR=PRIOR,RESTORE_TARGET=RESTORE_TARGET,RESTORE=RESTORE,INSTALL=INSTALL,
    ELF=ELF,AUDIT=AUDIT,SEAL=SEAL,d=d,images=images,rs=SimpleNamespace(SIGNED=p0.SIGNED,rq=rs.rq))
_files,transfer,audit=_pair._files,_pair.transfer,_pair.audit
_api=_profile(rs,p0.RS_SRC,('prepare','check','arguments'),BUILD=BUILD,SIGNED=SIGNED,
              PREFIX=SIZE,rq=p0,d=d,images=images,_files=_files,_summary=_pair._summary)
prepare,check,arguments=_api.prepare,_api.check,_api.arguments
