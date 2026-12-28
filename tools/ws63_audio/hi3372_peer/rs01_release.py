"""Offline RS01 candidate pair and post-install transcript review. No operator or CLI."""
import json
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace

import flash_span as span
import rq01_release as rq
from rq01_release import ART, g, need, read, sha, fields

BUILD = ART/'hi3372-restart-slots-sdk-20261228'
ROOT = ART/'hi3372-restart-slots-g-install-20261228'
W = ART/'hi3372-restart-slots-20261228'
PACK = ROOT/'verified-pack'
PRIOR = ART/'hi3372-restart-queue-g-install-20261228'
PRIOR_SEAL = 'f5bfbe96c569e7383e68deb8f1d518523e8c61e38cd072e3d95225667515eb1c'
PRIOR_PLAN = '4b209b6cf44c30fe89e6d09ad65841ec7e1d92d6090df29cbfab0f3edc28d1c6'
EXT = 'f47a8ec3e9aff2318d896942282ad4fe37d6391c82914f54a5da8a37de1300c6'
BEFORE = '8160b92a50da9d60e3ad114c5c301319feba3791f9f8513c859f35dda0b9ef44'
CONTROLLER = '79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36'
PREFIX, PAGE, START = g.SIZE, span.SECTOR, span.START
SIZE, EXTRA = PREFIX+PAGE, START+PREFIX
RESTORE_TARGET = 'RQ01'
# Freeze from the independently audited new build. No automatic enrollment.
SEAL = '160e5c96d5d5a92b4ddfe1d2a74946c9d794a74d8da8abf67cdcccdc1a41a7f9'
ELF = '0f128ba7ba2a338ba1acceeb2faaab27bf7442e9ad9e45442d31f0dab777d68a'
SIGNED = 'e6b8628bece7354f187d7c35e3d4c50fbd99ef662bbf770cdc1c5b50bfe4d2c2'
AUDIT = '1c67f999999a3dfb72a49a352ed003bb1bd821b8beea8f2a60be8e2cafe23666'
# Freeze only after separately reviewing prepare() and the actual SDK FWPKG pair.
FULL = '48b5280e09eb6950c9ba92459bb2f023dde723e620d4aaa8337805f50d169754'
INSTALL = '99e7e89ebfc7794f2ce7656a9bb3a00509c863fa7906f662992fb35ef3ea70b6'
RESTORE = '6dc53750353c72955a48936c1534f9488c27dd2349d43a3893987339bb8431af'


def _profile(module, digest, names, **bounds):
    """Reuse reviewed functions with private globals. No monkey-patches or edits to the old profiles."""
    src = g.PEER/(module.__name__+'.py')
    need(Path(module.__file__)==src, 'unexpected loader source')
    read(src, digest)
    env = vars(module) | bounds
    for name in names:
        fn = getattr(module,name)
        need(fn.__globals__ is vars(module) and fn.__code__.co_filename==str(src) and
             not fn.__closure__ and not fn.__kwdefaults__, 'unexpected loader function '+name)
        env[name] = FunctionType(fn.__code__, env, name, fn.__defaults__)
    return SimpleNamespace(**{name:env[name] for name in names})


need(PREFIX==296*4096 and PAGE==4096 and SIZE==297*4096 and EXTRA==0x155000 and
     START+SIZE==0x156000 and SIZE<=span.PARTITION_SIZE and SIZE not in g.up.APPLICATION_WINDOWS,
     'unexpected FangGe window')
UP_SRC = 'fd2f45c787c93e87ae9075d7fcc8adc1024d6f8157e0acad613ca1b26783d53e'
DOWN_SRC = 'a98ec55c6ab7eeae97254ea0a669809153a718adc2d7018d675ecaa18cdd4927'
BOOT_SRC = '2653918a6718eb7a46fa8204ff92cc9c2caebfdbe82f56b66c9e51bb467da064'
G_SRC = '1bd470c4f570b13fc1b46933fc172f922052c243cd502513a144ff5944ece699'
up = _profile(g.up,UP_SRC,('command','upload'), REGIONS={'extra':(EXTRA,PAGE),'whole':(START,SIZE)})
d = _profile(g.d,DOWN_SRC,('prepare','package_image','download_command','transmit'),
             APPLICATION_WINDOWS=(SIZE,), LIVE_EXTENSION_WINDOWS=(SIZE,), PARENT_WINDOWS={SIZE:PREFIX},
             RESTORE_RELEASES={SIZE:RESTORE_TARGET})
boot = _profile(g.boot,BOOT_SRC,('receipt',),APPLICATION_WINDOWS=(SIZE,))
boot_receipt = _profile(g,G_SRC,('_boot',),SIZE=SIZE)._boot


def _pin(s):
    need(type(s) is str and re.fullmatch('[0-9a-f]{64}',s), 'unfrozen RS01 input')
    return s


def baseline():
    """A sealed 296-page read plus one *predicted* page from its original board backup."""
    seal=read(PRIOR/'SHA256SUMS',PRIOR_SEAL)
    for row in seal.decode('ascii').splitlines():
        digest,name=row.split('  ./')
        read(PRIOR/name,_pin(digest))
    plan=read(ART/'hi3372-restart-queue-20261228/plan.json',PRIOR_PLAN)
    need(read(PRIOR/'g-action-used')==read(PRIOR/'installed')==(sha(plan)+'\n').encode(),'RQ01 install marker')
    fields(rq.check(PRIOR/'verified-pack'),installed=rq.FULL,signed=rq.SIGNED)
    previous,rq01=rq.images()
    proof=PRIOR/'flash3372'
    pending=g._transfer(proof,previous,rq01)
    g._boot(PRIOR/'first-boot',proof,rq01,pending)
    need(read(proof/'after.bin',rq.FULL)==rq01 and len(rq01)==PREFIX,'RQ01 readback')
    saved=read(g.STOCK,span.STOCK)
    need(len(saved)==span.PARTITION_SIZE,'wrong original ACPU extent')
    note=json.loads(read(g.STOCK.with_name('preservation.json'),
                         'be1cfbc84329c9bd79a07fa11b2385cc300ad09986f3bd5019631c70e534f490'))
    fields(note,flash_start=START,full_size=len(saved),full_sha256=span.STOCK,sector_size=PAGE)
    group=read(g.STOCK.with_name('acpu-120000.bin'),note['groups'][18]['sha256'])
    fields(note['groups'][18],flash_offset=START+0x120000,length=65536,mcpu_running_after=True)
    extension=saved[PREFIX:SIZE]
    need(len(extension)==PAGE and extension==group[0x8000:0x9000] and sha(extension)==EXT and
         sha(rq01+extension)==BEFORE,'wrong predicted 297th page or previous full image')
    return rq01+extension


def images():
    """The archived build seal and a second link audit must be pinned before packing."""
    seal=read(BUILD/'SHA256SUMS',_pin(SEAL)).splitlines()
    def checked(name):
        raw=read(BUILD/name)
        need(seal.count(f'{sha(raw)}  ./{name}'.encode())==1,'unsealed RS01 '+name)
        return raw
    m=json.loads(checked('bounded/manifest.json'))
    fields(m,target='demo_bmic_rx',host_sdu=True,target_309_address_sdk_order='026300000309',
           native_controller_group_opcode='0x2811')
    fields(m['media_restart'],version=2,windows=2,frames_per_window=300,retained_member=True,
           tx_psn_base=[0,None],ramp_offset=[0,4],diagnostic_only=True)
    fields(m['restart_queue'],version=1,bytes=648,windows=2,accepted=[1,9],min_slack_us=2000)
    need(m['sdk']['interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin']==CONTROLLER,
         'wrong signed bmic dependency')
    link=checked('bounded/dispatch-link.json')
    need(link==checked('second-audit.json') and sha(link)==_pin(AUDIT)==m['tx_dispatch']['link_sha256'],
         'wrong RS01 audit')
    report=json.loads(link)
    for name,n in [('restart_slots',64),('restart_queue',648),('tx_handoff',400),('tx_dispatch',336)]:
        fields(report['native_layout']['hi3372_'+name],size=n)
    for name in ('application.elf','application.bin','application_signed.bin','application.map'):
        need(sha(checked('bounded/'+name))==m['output'][name],'changed RS01 '+name)
    need(_pin(ELF)==report['elf_sha256']==m['output']['application.elf'],'RS01 ELF')
    signed=checked('bounded/application_signed.bin')
    image=checked('bounded/application.bin')
    need(sha(signed)==_pin(SIGNED)==m['output']['application_signed.bin'] and
         PREFIX<len(signed)<=SIZE and signed[768:]==image+bytes((-len(image))%16),
         'RS01 must require exactly one extra page with only OEM alignment padding')
    fields(m['restart_slots'],version=1,bytes=64,window=2,psn_base='runtime',diagnostic_only=True,
           partition_start=START,partition_bytes=span.PARTITION_SIZE,signed_bytes=len(signed),
           sector_bytes=PAGE,sectors=297,tail_bytes=SIZE-len(signed))
    stock,current=span.images(read(g.STOCK),signed,SIGNED)
    before=baseline()
    need(len(stock)==SIZE and current==signed+before[len(signed):],'noncanonical RS01 tail')
    return before,current


def _files(pack, before, after, *, pinned):
    """Reconstruct every expected package field. A staged pair is never an installation receipt."""
    items={}
    files={'expected-predecessor.bin':before, 'expected-extension.bin':before[PREFIX:]}
    for action,img,pin in [('install',after,INSTALL),('restore',before,RESTORE)]:
        key=action+'.fwpkg'
        pkg=read(pack/key,_pin(pin) if pinned else None)
        d.package_image(pkg,img,SIZE)
        files[key]=pkg
        items[action]=dict(fwpkg=sha(pkg),transferred=sha(img))
    signed=read(BUILD/'bounded/application_signed.bin',_pin(SIGNED))
    need(len(before)==len(after)==SIZE and sha(before)==BEFORE and PREFIX<len(signed)<=SIZE and
         after==signed+before[len(signed):] and (not pinned or sha(after)==_pin(FULL)),'RS01 pair identity')
    manifest=dict(start=START,end=START+SIZE,xip=g.d.XIP+START,tail=SIZE-len(signed),
                  loader_sha256=g.d.LOADER,signed_candidate_sha256=SIGNED,items=items,
                  signed_predecessor_sha256=rq.SIGNED,predecessor_readback_sha256=rq.FULL,
                  restore_target=RESTORE_TARGET,offline_only=False,readback_bytes=PREFIX,
                  pending_extension=dict(offset=EXTRA,size=PAGE,expected_sha256=EXT))
    sectors=[dict(offset=START+i,before_sha256=sha(before[i:i+PAGE]),after_sha256=sha(after[i:i+PAGE]))
             for i in range(0,SIZE,PAGE)]
    files['manifest.json']=rq._canonical(manifest)
    files['sectors.json']=rq._canonical(sectors)
    need({p.name for p in pack.iterdir()}==set(files),'unexpected pack entries')
    for name,payload in files.items():
        need(read(pack/name)==payload,'changed RS01 '+name)
    return files


def _summary(files,after,pinned):
    return dict(signed=SIGNED,elf=ELF,audit=AUDIT,sdk_seal=SEAL,predecessor=rq.FULL,
                original=BEFORE,installed=sha(after),files={n:sha(v) for n,v in files.items()},
                pinned=pinned,pending_live_extension=True,physical_receipt=False)


def prepare(sdk,out):
    """Parent-only offline packing with the pinned OEM packer. Output still lacks reviewed package pins."""
    before,after=images()
    need(out==out.resolve() and not out.exists(),'new, absolute, unaliased output required')
    signed=read(BUILD/'bounded/application_signed.bin',SIGNED)
    previous=read(rq.BUILD/'bounded/application_signed.bin',rq.SIGNED)
    d.prepare(sdk,out,before,after,signed,previous,before[:PREFIX])
    return _summary(_files(out,before,after,pinned=False),after,False)


def check(pack):
    before,after=images()
    return _summary(_files(pack,before,after,pinned=True),after,True)


def arguments(pack,action):
    need(action=='install','only the reviewed single install is eligible')
    before,after=images()
    files=_files(pack,before,after,pinned=True)
    return dict(action=action,original=before,installed=after,pkg=files['install.fwpkg'],
                partial=None,window=SIZE)


def transfer(proof,before,after):
    """Verify one complete retained transaction by comparing TX bytes and consuming its recorded RX only."""
    need(len(before)==len(after)==SIZE and sha(before)==BEFORE and sha(after)==_pin(FULL),'RS01 receipt identity')
    literal=read(proof/'before-extension.bin',EXT)
    need(literal==before[PREFIX:] and read(proof/'before.bin')==before and
         read(proof/'after.bin')==after,'RS01 preimage or final readback')
    for name in ('events.jsonl','rx.uart','tx.uart'):
        read(proof/name)
    boot.receipt(proof,before,after,SIZE)
    line=g._Replay(proof)
    need(up.upload(line,EXTRA,PAGE)==literal,'RS01 separate extension B4')
    need(up.upload(line,START,SIZE)==before,'RS01 whole initial B4')
    events=[dict(stage='preimage-confirmed',sha256=BEFORE,extension_offset=EXTRA,
                 extension_bytes=PAGE,extension_sha256=EXT)]
    d.transmit(line,after,lambda stage,**kw:events.append(dict(stage=stage,**kw)),window=SIZE)
    need(up.upload(line,START,SIZE)==after,'RS01 whole final B4')
    events.append(dict(stage='readback-confirmed',sha256=FULL,bytes=SIZE))
    need(b''.join((json.dumps(row)+'\n').encode() for row in events)==read(proof/'events.jsonl'),
         'unexpected RS01 event transcript')
    return line.finish()
