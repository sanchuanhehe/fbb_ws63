"""FT2/P0 same-span pair. Offline packaging and transcript review, no device operator."""
import json

import rs01_release as rs
from rs01_release import (ART, PAGE, SIZE, START, CONTROLLER, g, need, read, sha, fields,
                          _profile, _pin, boot, boot_receipt)

BUILD = ART/'hi3372-ft2-p0-sdk-20261228'
ROOT = ART/'hi3372-ft2-p0-g-install-20261228'
W = ART/'hi3372-ft2-p0-20261228'
PACK = ROOT/'verified-pack'
PRIOR = rs.ROOT
PRIOR_SEAL = 'eaa42d011c67353cac88e4d3361f57b8f3be5b0cd324386a6990d5f1d6e446ee'
PRIOR_PLAN = '05204e3380b35c55bec6fa02b964117234844c93c387a33bf115964d1c1eb721'
RS_SRC = '5017c0a6532a8cd27183bc79b428c9a94c0e9e271749ac67835b95816400021d'
SEAL = '2114e7250413fbb7e6acba0f698ef6ca76a1146b31e95e62ba8eaa18b72b4fae'
ELF = '2358ce4282a13a87ab39f3405db2780b16c43cb3cc10db2e145d72a86c43bd2f'
SIGNED = '46b43d2cc98ac6f709a7ff81ad6395d0cbd703a6bf8e51a1cbfe494481728c7e'
AUDIT = '0e5b4ecf4c42fdc80f9ac801dac5697ceee8f6289117ed18064a7b2c755b095d'
MANIFEST = '50a367af2b563e5188cead8de5a3784d8f6cfe915a79808d785878e5229cfaa0'
FULL = '1943f51e0128a3aca0a41e2428a3f29201c0de5a4baaff0ec46191423776409b'
PREFIX, BEFORE, RESTORE_TARGET, RESTORE = SIZE, rs.FULL, 'RS01', rs.INSTALL
INSTALL = 'fa647aaf651c8c70d563b4f448b5bfa45bd284fb3621cdb7816a0da51101b28c'

need(SIZE==297*4096 and START==0x2d000 and START+SIZE==0x156000 and
     SIZE not in g.d.MEDIA_EXPANSIONS and RESTORE!=rs.RESTORE, 'wrong FT2/P0 span')
read(g.PEER/'rs01_release.py',RS_SRC)
up = _profile(g.up,rs.UP_SRC,('command','upload'),REGIONS={'whole':(START,SIZE)})
d = _profile(g.d,rs.DOWN_SRC,('prepare','package_image','download_command','transmit'),
             APPLICATION_WINDOWS=(SIZE,),LIVE_EXTENSION_WINDOWS=(),PARENT_WINDOWS={SIZE:SIZE},
             RESTORE_RELEASES={SIZE:RESTORE_TARGET})


def baseline():
    """Recheck the old expansion only in the sealed RS01 transcript. Use its final whole B4."""
    for row in read(PRIOR/'SHA256SUMS',PRIOR_SEAL).decode('ascii').splitlines():
        digest,name=row.split('  ./')
        read(PRIOR/name,_pin(digest))
    doc=json.loads(read(rs.W/'plan.json',PRIOR_PLAN))
    fields(doc,trial=rs.W.name,serial=g.PROBE,controller_sha256=CONTROLLER,
           flash_range=[START,START+SIZE],g_package=rs.INSTALL,g_restore=rs.RESTORE,
           signed=rs.SIGNED,flash_sha256=BEFORE,previous_sha256=rs.BEFORE)
    need(read(PRIOR/'g-action-used')==read(PRIOR/'installed')==(PRIOR_PLAN+'\n').encode(),
         'unconfirmed RS01 install')
    proof=PRIOR/'flash3372'
    old=read(proof/'before.bin',rs.BEFORE)
    before=read(proof/'after.bin',BEFORE)
    rs._files(PRIOR/'verified-pack',old,before,pinned=True)
    pending=rs.transfer(proof,old,before)
    rs.boot_receipt(PRIOR/'first-boot',proof,before,pending)
    return before


def _sdk_read(path,digest=None):
    raw=read(path,digest)
    # FT2 seal rows omit RS01's "./". Validate the original bytes first.
    if path==BUILD/'SHA256SUMS':
        need(digest==SEAL and sha(raw)==SEAL,'wrong FT2/P0 SDK seal')
        return raw.replace(b'  ',b'  ./')
    return raw


def images():
    # The old images() checks 296 pages < signed length <= 297 pages. This is
    # solely a rounding bound. The current predecessor readback is 297 pages.
    pair=_profile(rs,RS_SRC,('images',),BUILD=BUILD,SEAL=SEAL,ELF=ELF,SIGNED=SIGNED,
                  AUDIT=AUDIT,baseline=baseline,read=_sdk_read)
    before,after=pair.images()
    m=json.loads(read(BUILD/'bounded/manifest.json',MANIFEST))
    fields(m['stock_peer_phy_control'],frame=1,bandwidth=1,mcs=6,pilot=0,scope='pre_installation')
    fields(m['ft2_events'],version=1,bytes=96,diagnostic_only=True,symbol='hi3372_ft2_events',dli=[97,98])
    fields(m['ft2_sed'],version=1,bytes=96,diagnostic_only=True,symbol='hi3372_ft2_sed',
           points=4,first_window_only=True)
    native=json.loads(read(BUILD/'second-audit.json',AUDIT))['native_layout']
    for name in ('hi3372_ft2_events','hi3372_ft2_sed'):
        fields(native[name],size=96)
    need(len(before)==len(after)==SIZE and sha(before)==BEFORE and sha(after)==_pin(FULL),
         'wrong FT2/P0 whole application')
    return before,after


def _files(pack,before,after,*,pinned):
    # The six-file packer always emits expected-extension.bin for an expanded
    # application. Here its length is zero and no extension command is permitted.
    restore=read(PRIOR/'verified-pack/install.fwpkg',RESTORE)
    install=read(pack/'install.fwpkg',_pin(INSTALL) if pinned else None)
    d.package_image(restore,before,SIZE)
    d.package_image(install,after,SIZE)
    offset=g.d.ITEM.unpack_from(restore,12+g.d.ITEM.size)[1]
    need(install[:offset]==restore[:offset] and install[offset+SIZE:]==restore[offset+SIZE:],
         'unexpected bytes outside the FT2/P0 FWPKG application')
    signed=read(BUILD/'bounded/application_signed.bin',SIGNED)
    need(sha(before)==BEFORE and sha(after)==FULL and after==signed+before[len(signed):],
         'wrong FT2/P0 application or suffix')
    items=dict(install=dict(fwpkg=sha(install),transferred=FULL),
               restore=dict(fwpkg=RESTORE,transferred=BEFORE))
    manifest=dict(start=START,end=START+SIZE,xip=g.d.XIP+START,tail=SIZE-len(signed),
                  loader_sha256=g.d.LOADER,signed_candidate_sha256=SIGNED,items=items,
                  signed_predecessor_sha256=rs.SIGNED,predecessor_readback_sha256=BEFORE,
                  restore_target=RESTORE_TARGET,offline_only=False,readback_bytes=SIZE)
    sectors=[dict(offset=START+i,before_sha256=sha(before[i:i+PAGE]),after_sha256=sha(after[i:i+PAGE]))
             for i in range(0,SIZE,PAGE)]
    files={'expected-predecessor.bin':before,'expected-extension.bin':b'',
           'install.fwpkg':install,'restore.fwpkg':restore,
           'manifest.json':rs.rq._canonical(manifest),'sectors.json':rs.rq._canonical(sectors)}
    need({p.name for p in pack.iterdir()}==set(files),'unexpected FT2/P0 pack entries')
    for name,raw in files.items():
        need(read(pack/name)==raw,'changed FT2/P0 '+name)
    return files


def _summary(files,after,pinned):
    return dict(signed=SIGNED,elf=ELF,audit=AUDIT,sdk_seal=SEAL,predecessor=BEFORE,
                original=BEFORE,installed=sha(after),files={n:sha(v) for n,v in files.items()},
                pinned=pinned,pending_live_extension=False,physical_receipt=False)


def audit(pack):
    """Independently verify both unpinned outputs. No enrollment or write authority."""
    before,after=images()
    return _summary(_files(pack,before,after,pinned=False),after,False)


# prepare passes rs.SIGNED and all SIZE bytes from the preceding receipt. The
# reviewed check/arguments paths require package pins and allow install only.
_pair=_profile(rs,RS_SRC,('prepare','check','arguments'),BUILD=BUILD,SIGNED=SIGNED,
               PREFIX=SIZE,rq=rs,d=d,images=images,_files=_files,_summary=_summary)
prepare,check,arguments=_pair.prepare,_pair.check,_pair.arguments


def transfer(proof,before,after):
    """Replay exactly whole B4, D2, whole B4 from retained bytes. No live access."""
    need(len(before)==len(after)==SIZE and sha(before)==BEFORE and sha(after)==_pin(FULL),
         'wrong FT2/P0 transfer')
    g.absent(proof,'before-extension.bin')
    need(read(proof/'before.bin')==before and read(proof/'after.bin')==after,
         'wrong FT2/P0 preimage or final readback')
    for name in ('events.jsonl','rx.uart','tx.uart'):
        read(proof/name)
    boot.receipt(proof,before,after,SIZE)
    line=g._Replay(proof)
    need(up.upload(line,START,SIZE)==before,'FT2/P0 initial whole B4')
    events=[dict(stage='preimage-confirmed',sha256=BEFORE)]
    d.transmit(line,after,lambda stage,**kw:events.append(dict(stage=stage,**kw)),window=SIZE)
    need(up.upload(line,START,SIZE)==after,'FT2/P0 final whole B4')
    events.append(dict(stage='readback-confirmed',sha256=FULL,bytes=SIZE))
    need(b''.join((json.dumps(row)+'\n').encode() for row in events)==read(proof/'events.jsonl'),
         'unexpected FT2/P0 event transcript')
    return line.finish()
