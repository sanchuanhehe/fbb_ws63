"""Fixed MEMBER_EVENTS -> bounded RQ01 package. No device, port, reset or flashing API.

prepare() only copies already verified FWPKGs into a new direct pair.
arguments() requires the separate completed A/B G restoration. The later
authorized operator still owes the quiescence and single-use gates, live
extension and entire preimage reads, whole readback, boot and sealed replay.
"""
import json
from pathlib import Path

import boot_ab_restore as prior
import same_member_g as g
from same_member_g import ART, SIZE, d, fields, need, read, sha

BUILD = ART/'hi3372-restart-queue-sdk-20261228'
SEAL = '447b1683913cab79e575e1d776024141c69306cf55292294defbed4faf0c3ff1'
SIGNED = 'f0982e6bb30392d8ee506b364e1e6f8477dc73ffdd4ce7e7176d326d690a4fab'
ELF = '84bdf3a3e268abe991bf6a8b88300fae09de9d0fe91ca4145abc577f013ea9ec'
AUDIT = '6010c367ab1488d283925f7555ce7f3e1ba8ed39850955d7f11ae7fd358c2c98'
TAIL = 'c49fd3b652e068233b78f7300696e2201ddf3932072b8b303de297e7d0354827'
FULL = '02dec14f45d62d9e3cb606bfa06aff99f5c05e579e0450b9d5f96653399f80be'
INSTALL = '50d2a605969530a360466e5ed71e8116e38a72dee2cd72cb8040572b5b4351be'
ITEMS = dict(install=dict(fwpkg=INSTALL,transferred=FULL),
             restore=dict(fwpkg=prior.RESTORE,transferred=prior.FULL))


def _canonical(obj):
    return (json.dumps(obj,indent=2)+'\n').encode()


def images():
    """Use bounded only. The original sealed readback, never a shorter signed prefix, owns the tail."""
    fields(prior.artifacts(),flash_sha256=prior.FULL,signed=prior.SIGNED,restore_sha256=prior.RESTORE)
    need(d.START == 0x2d000 and SIZE == d.CCM_SELECTOR_SPAN == 296*d.SECTOR and
         d.START+SIZE == 0x155000 and d.PARENT_WINDOWS[SIZE] == SIZE-d.SECTOR and
         SIZE in d.LIVE_EXTENSION_WINDOWS and ITEMS['restore'] == d.MEMBER_EVENTS_ITEMS['install'],
         'not the direct 296-sector profile')
    seal=read(BUILD/'SHA256SUMS',SEAL).splitlines()
    def checked(name):
        data=read(BUILD/'bounded'/name)
        need(seal.count(f'{sha(data)}  ./bounded/{name}'.encode())==1,'unsealed bounded '+name)
        return data
    m=json.loads(checked('manifest.json'))
    fields(m,target='demo_bmic_rx')
    fields(m['media_restart'],windows=2,frames_per_window=300,retained_member=True,
           tx_psn_base=[0,300],ramp_offset=[0,4],diagnostic_only=True)
    fields(m['restart_queue'],version=1,bytes=648,windows=2,accepted=[1,9],
           min_slack_us=2000,diagnostic_only=True)
    link=checked('dispatch-link.json')
    fields(json.loads(link),elf_sha256=ELF)
    need(sha(link)==AUDIT==m['tx_dispatch']['link_sha256'] and read(BUILD/'second-audit.json',AUDIT)==link
         and sha(checked('application.elf'))==ELF==m['output']['application.elf'],'RQ01 link identity')
    signed=checked('application_signed.bin')
    need(len(signed)==1212128 and sha(signed)==SIGNED==m['output']['application_signed.bin']
         and signed[768:]==checked('application.bin'),'RQ01 signed payload')
    stock,_=d.images(read(g.STOCK),signed,SIGNED)
    before=read(g.BEFORE,prior.FULL)
    base=read(g.BASE,prior.SIGNED)
    need(len(stock)==len(before)==SIZE and len(base)==1211968 and before.startswith(base) and
         len(before)-len(signed)==288 and sha(before[len(signed):])==TAIL,'wrong MEMBER_EVENTS preimage')
    after=signed+before[len(signed):]
    need(sha(after)==FULL,'wrong RQ01 full image')
    return before,after


def _contents(install):
    before,after=images()
    need(sha(install)==INSTALL,'wrong bounded RQ01 FWPKG')
    restore=read(g.PACK/'restore.fwpkg',prior.RESTORE)
    d.package_image(install,after,SIZE)
    d.package_image(restore,before,SIZE)
    manifest=dict(start=d.START,end=d.START+SIZE,xip=d.XIP+d.START,tail=288,
                  loader_sha256=d.LOADER,signed_candidate_sha256=SIGNED,items=ITEMS,
                  signed_predecessor_sha256=prior.SIGNED,predecessor_readback_sha256=prior.FULL,
                  restore_target=d.MEMBER_EVENTS_RELEASE,offline_only=False,readback_bytes=SIZE)
    pages=[dict(offset=d.START+i,before_sha256=sha(before[i:i+d.SECTOR]),
                after_sha256=sha(after[i:i+d.SECTOR])) for i in range(0,SIZE,d.SECTOR)]
    return {'install.fwpkg':install,'restore.fwpkg':restore,
            'expected-predecessor.bin':before,'expected-extension.bin':b'',
            'manifest.json':_canonical(manifest),'sectors.json':_canonical(pages)},after


def prepare(install: Path, out: Path):
    """The pinned old RQ01 install file is reusable. Its manifest and restore package are not."""
    files,_=_contents(read(install,INSTALL))
    need(out.resolve()==out,'absolute unaliased new pack required')
    out.mkdir(mode=0o700)
    for name,data in files.items():
        with (out/name).open('xb') as f:
            f.write(data)
    return check(out)


def _verified(pack):
    files,after=_contents(read(pack/'install.fwpkg',INSTALL))
    need({p.name for p in pack.iterdir()}==set(files),'unexpected direct pair files')
    for name,raw in files.items():
        need(read(pack/name)==raw,'changed direct pair '+name)
    return files,after


def check(pack: Path):
    files,_=_verified(pack)
    return dict(signed=SIGNED,elf=ELF,audit=AUDIT,predecessor=prior.FULL,installed=FULL,
                sdk_seal=SEAL,files={name:sha(raw) for name,raw in files.items()},
                scope='Verified package only. No proof of current flash, boot or release.')


def arguments(pack: Path, action: str):
    """Inputs for existing loader_download.apply(..., **kwargs). No partial or expansion argument."""
    need(action in ('install','restore'),'unknown direct operation')
    files,after=_verified(pack)
    before=files['expected-predecessor.bin']
    fields(prior.receipt(),flash_sha256=prior.FULL,signed=prior.SIGNED,
           previous_sha256=g.FULL,restore_sha256=prior.RESTORE)
    need(read(prior.INSTALL/'flash3372/after.bin',prior.FULL)==before,'different A/B restore readback')
    return dict(action=action,original=before,installed=after,pkg=files[action+'.fwpkg'],
                partial=None,window=SIZE)
