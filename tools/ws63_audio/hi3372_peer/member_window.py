"""One encrypted member-events observation. Only the G application changes."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import os
import re
import secrets
import subprocess
import media_ac2 as stock

A = stock.ART
WINDOW = A/'hi3372-member-events-20261228'
SETUP = A/'hi3372-member-events-setup-20261228'
BUILD = A/'hi3372-member-events-sdk-20261228/controlled'
PACK = A/'hi3372-member-loader-check-20261228/verified-pack'
ISOLATED = A/'hi3372-rx-label-isolation-20261228'
SOURCE = 'b61edcd5023fad1c962b4af354c2a611e6b8f609'
BASE = 'cfcb22153ade1b67e92abbd4ae4aa975db946c0d'
SIGNED = '37b3b44bf042a2d1f2be18b699c4a9a87e7664054220054d5a63a8a6c57ed623'
ELF = 'ca7f32a8456458f6d06ec00d68d58e1ed00645a2975c9cf5c96c5291ad2c16cd'
FULL = '662cdc3b176142955022926f767a785470926c15ff1d1032ab64973fa514cd36'
SIZE = 1211968
OLD_PLAN = '50894e2578d2462258303362d403d864f0df989121b4fec7e805f48e8945a5ae'
EXTRA = {'member-events': ('hi3372_pcm_event_record',96), 'early-owner': ('hi3372_early_owner',1440)}
PINS = {
    BUILD/'manifest.json': '9022e93737f0406948040c5bcc29507ecf2f7d3c99d1511cd44a13c9286eb4e0',
    BUILD/'dispatch-link.json': '86344b30acec9ffd828aba6146258b73c6906f5bdc77e3daed0c13e16c40bd65',
    BUILD/'application_signed.bin': SIGNED, BUILD/'application.elf': ELF,
    PACK/'manifest.json': '997eca1cbbb20e40c5a24480bda29a51ff18bee725a5e6cd1db57fec3421dd8a',
    PACK/'install.fwpkg': 'ace54bea1718cb33d4fbd8300bbedfdb405a95f0f8af6920e123b334dac62b36',
    PACK/'restore.fwpkg': '880965d994a5b27cbfcf05cd51c330dda995b3583d6292a5d1ecc848d56ac29d',
}


def spec():
    stock.label_bound()
    return SimpleNamespace(**(vars(stock.RX_LABELLED) | dict(
        name='media-member-events-6',version=6,marker='MEMBER_EVENTS',before=stock.RX_LABELLED.full,
        tcl=WINDOW/'operator.tcl')))


def prior(o):
    last=stock.RX_LABEL
    ack=ISOLATED/'isolation.json'
    o.need(o.sha(ack)=='76d527af8419c4b9eb84a2d8540cbf83e275b65e6d1f06bf06bf701d590483d1' and
           o.sha(ISOLATED/'SHA256SUMS')=='55ea75e3a2d076c36217507bae1fb13776a071e3f99928c5685013e093b2246a'
           and o.sha(last/'plan.json')==OLD_PLAN,'RX_LABEL isolation identity')
    o.fields(o.get(ack),trial=last.name,manifest=o.sha(last/'SHA256SUMS'),plan_sha256=OLD_PLAN,
             prior_receipt_sha256=o.sha(last/'observed-3372/result.json'),serial=o.g.PROBE,
             t_receipt_sha256=o.sha(last/'observe/result.json'),objects=46,code_witnesses=2,
             snapshot_verified=True,normal_release=False,quarantine=True,media_pass=False,same_boot_reuse=False)
    o.fields(o.get(last/'observed-3372/result.json'),confirmed=True,g_parent_down=True,snapshot_verified=True)
    o.need(o.sha(last/'passive-transition/result.json')=='dbaa2e880ef44833eb852c1eeea952c4704a01c245645be2cc6b53f92ffc4c5d',
           'prior receiver identity')
    o.fields(o.get(last/'passive-transition/result.json'),complete=True,restored=True)
    o.t_install(last)
    return dict(prior_ack=o.sha(ack),prior_g_receipt=o.sha(last/'observed-3372/result.json'))


def program(o):
    """Only the object allowlist and bindings change. Never follow a live pointer."""
    o.need(o.sha(o.TCL)==o.PINS[o.TCL] and o.sha(BUILD/'application.elf')==ELF,'readout sources')
    table=subprocess.check_output(['readelf','-sW',BUILD/'application.elf'],text=True,timeout=15)
    rows=re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+(\S+)$',table)
    allowed={n:(s,z) for n,(s,_,z) in o.layout().items()} | EXTRA
    text=o.read(o.TCL).decode()
    header,body=text.split('set objects {\n')
    _,suffix=body.split('\n}\n',1)
    lines=[]
    for n,(s,z) in allowed.items():
        addresses=[int(a,16) for a,b,sym in rows if s==sym and int(b)==z]
        o.need(len(addresses)==1 and 0x60000000<=addresses[0]<=0x60020000-z,'unbound G object '+n)
        lines.append(f'    {n:23} {s:34} 0x{addresses[0]:08x} {z}')
    header=header.replace(o.SIGNED,SIGNED).replace(o.ELF[:8],ELF[:8]).replace(o.TRIAL.name,WINDOW.name)
    return (header+'set objects {\n'+'\n'.join(lines)+'\n}\n'+suffix).encode()


def verify_build(o):
    for p,digest in PINS.items():
        o.need(o.sha(p)==digest,'wrong pinned G file '+str(p))
    o.need(o.read(spec().tcl)==program(o),'wrong G readout')
    meta=o.get(BUILD/'manifest.json')
    old=o.get(o.G/'manifest.json')
    o.fields(meta,core_inputs=old['core_inputs'],sdk=old['sdk'],
             member_events=dict(version=1,bytes=96,early_bytes=1440,points=8,reads=2,diagnostic_only=True))
    o.need({k for k,v in meta['overlay'].items() if old['overlay'].get(k)!=v}==
           {'build.py','peer_member_events.h','peer_install_check.h','peer_services.c','peer_iso_group.c'},
           'unexpected G overlay')
    base=o.read(o.TRIAL/'flash3372/after.bin')
    o.need(len(base)==o.G_SIZE and hashlib.sha256(base).hexdigest()==o.FULL and
           o.G_SIZE-SIZE==448 and hashlib.sha256(o.read(BUILD/'application_signed.bin')+base[SIZE:]).hexdigest()==FULL,
           'wrong ACPU predecessor or preserved bytes')


def expected(o):
    last=stock.RX_LABEL
    o.need(o.sha(last/'plan.json')==OLD_PLAN,'unexpected reference plan')
    r=o.get(last/'plan.json')
    r.update(ws63_trial=WINDOW.name,hi3372_trial=WINDOW.name,ws63_reused=True,hi3372_reused=False,
             ws63_deployment=last.name,hi3372_original_deployment=WINDOW.name,
             g_source_revision=SOURCE,g_sdk_base=BASE,signed=SIGNED,elf=ELF,fangge_after=FULL,
             prior_window=last.name,prior_t_window=last.name,**prior(o),
             prior_t_verified=o.sha(last/'readback309/result.json'),ws63_preimage_sha256=spec().full,
             media_stages_version=6,member_events_version=1,early_owner_version=1,
             g_entry_sha256=o.sha(o.SELF),member_profile_sha256=o.sha(Path(__file__)),
             t_entry_sha256=o.sha(o.PEER/'observe_309.py'),media_t_deploy_sha256=o.sha(o.PEER/'deploy_309.py'),
             g_loader_sha256=o.sha(o.PEER/'loader_download.py'),g_package_sha256=o.sha(PACK/'install.fwpkg'),
             g_restore_sha256=o.sha(PACK/'restore.fwpkg'),ac2_entry_sha256=o.sha(o.PEER/'media_ac2.py'),
             iq_entry_sha256=o.sha(o.TOOLS/'passive_transition.py'),tcl_sha256=o.sha(spec().tcl),
             operator=o.sha(SETUP/'receiver-once.py'),observer_sha256=o.sha(SETUP/'observe.sh'),
             link_gate='Controlled G member events, original T with current AP1 readback, both fresh boots.',
             event_gate='Bound G 0x61 and 0x62. Check the early queue and RX history independently of callbacks.')
    return r


def verify_plan(o):
    path=WINDOW/'plan.json'
    row=o.get(path)
    o.need(json.dumps(row,sort_keys=True)==json.dumps(expected(o),sort_keys=True),'member plan or tool drift')
    o.fields(row,diagnostic_only=True,performance_eligible=False,rounds=1,retry=0,capture_seconds=30,
             nominal_frames=300,interval_us=10000,pcm_bytes=320,receive_first_us=400000,
             ws63_signed=spec().signed,ws63_elf=spec().elf,ws63_package=spec().package,
             role_order='FangGe G / WS63 23121309 T',controller=o.g.HI3372_CONTROLLER_PIN,
             flash_range=[0x2d000,0x155000],ws63_flash_range=[0x230000,spec().end],**spec().setting)
    o.iq.check_auxiliary(row,required=True)
    return dict(trial=WINDOW.name,plan_sha256=o.sha(path),g_entry_sha256=o.sha(o.SELF),
                tcl_sha256=o.sha(spec().tcl),hi3372_signed_sha256=SIGNED,hi3372_elf_sha256=ELF,
                controller_sha256=o.g.HI3372_CONTROLLER_PIN,serial=o.g.PROBE)


def t_receipt(o):
    o.no_abort(WINDOW)
    o.board_inputs(WINDOW,verify_plan(o)|prior(o)|o.g_install(WINDOW))
    t=spec()
    return dict(image=t.signed,package_sha256=t.package,readback_sha256=t.full,
                verified_scope=[0x230000,t.end],candidate_and_package_contract='AC2/HA2 RX_LABEL T with EO01 G')


def ap1(o):
    """One fresh, running-state T read before any G write. No flash or reset here."""
    import deploy_309 as d
    t=spec()
    out=WINDOW/'readback309'
    o.absent(WINDOW,'readback309','flash309','flash3372','ram-loader','observe','observed-3372')
    info=verify_plan(o)
    o.static_check(WINDOW)
    d.owner_guard()
    out.mkdir(mode=0o700)
    nonce=secrets.token_hex(16)
    binding=info['plan_sha256']
    tag=t.marker+'_AP1='+binding+'-'+nonce
    size=t.end-0x230000
    cmd=o.t.ap1_read_command(o.t.SERIAL,{'application':(0x230000,size)},out,read_commands=('echo '+tag,))
    base=stock.RX_LABEL/'readback309/readback.cfg'
    o.need(o.sha(base)=='2c173f903f4858e57647a40d062e76f4ea377a4031739b92a226805fb68152e0','AP1 template')
    reference=o.read(base).decode().replace(str(base.parent),str(out))
    o.need(o.read(out/'readback.cfg').decode()==re.sub('echo MEDIA_RX_LABEL_AP1=[0-9a-f-]+','echo '+tag,reference),
           'changed AP1 scope')
    o.once(out/'command.json',cmd)
    with (out/'openocd.log').open('xb') as log:
        rc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=210).returncode
    d.owner_guard()
    o.need(rc==0 and o.sha(out/'application.bin')==t.full and
           o.read(out/'application.bin')==o.read(t.build/'ws63-audio-sign.bin').ljust(size,b'\xff') and
           verify_plan(o)==info,'T image, plan or exit mismatch')
    log=o.read(out/'openocd.log').decode(errors='replace')
    o.need(log.count('CODE_BEGIN=running')==log.count('CODE_END=running')==log.count(tag)==1,'AP1 CPU or token')
    o.once(out/'result.json',dict(trial=WINDOW.name,openocd_exit=rc,serial=o.t.SERIAL,scope=[0x230000,t.end],
            bytes_read=size,signed_image_length=t.length,same_signed_image=True,erased_pad=True,
            whole_range_matches=True,sha256_read=t.full,cpu_running_before_and_after=True,
            plan_sha256=binding,log_sha256=o.sha(out/'openocd.log'),nonce=nonce,original_309_deployment=stock.RX_LABEL.name))
    return o.t_install(WINDOW)

def operators(o):
    """Retain the audited stock P2 sequence and single passive capture trigger."""
    template=A/'hi3372-media-stages-setup-20261217/g-install.sh'
    observe=stock.RX_LABEL_SETUP/'observe.sh'
    rx=stock.RX_LABEL_SETUP/'receiver-once.py'
    for path,digest in (
        (template,'07d2c2cf43d02b772c2681a425c073772314720e80a400110efcb1b2d33d276c'),
        (observe,'0b52d3f82c08d4a7ab3e0cfaa6de1aecaa4da15d41d79e8b9d96f4983a0d7475'),
        (rx,'07440671667cffa9149e8ec8a2907d69a5c8f59dfbeb00b6b3775bdc42609b64')):
        o.need(o.sha(path)==digest,'changed window template')
    seq=o.read(template).decode()
    first,rest=seq.split('base=$a/hi3372-protection-setup-20261217\n')
    _,last=rest.split('before=$g0/flash3372/after.bin\n')
    pre=first+f'''cdc=$a/hi3372-ccm-dual-window-20261216
serial={o.g.PROBE}
backup=$a/hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin
previous_fangge=$a/{o.G.relative_to(A)}
candidate=$a/{BUILD.relative_to(A)}
base=$a/{SETUP.name}
t=$a/{WINDOW.name}
before=$a/{o.TRIAL.name}/flash3372/after.bin
pack=$a/{PACK.relative_to(A)}
'''
    start,end=last.index('m.prior()'),last.index('d.match(m.get(')
    last=last[:start]+'''assert t==m.MEMBER
m.prior(t)
m.no_abort(t)
m.t_install(t)
assert m.sha(Path(sys.argv[2]))==m.FULL
m.absent(t,'hi3372-boot-records','observed-3372','passive-transition','flash309')
'''+last[end:]
    last=last.replace('$t/verified-pack/', '$pack/').replace('.tail==1680','.tail==448')
    last=last.replace('stock-parent-protection-0-309','stock-native-media-stages-309')
    for action in ('install','restore'):
        last,count=re.subn(r'(\.items\.'+action+r'\.fwpkg==")[a-f0-9]{64}"',
                            lambda x:x[1]+PINS[PACK/(action+'.fwpkg')]+'"',last)
        o.need(count==1,'missing package identity')
    def shift(p):
        return o.read(p).decode().replace(stock.RX_LABEL_SETUP.name,SETUP.name).replace(stock.RX_LABEL.name,WINDOW.name)
    launch=shift(observe)
    old='python3 -B "$p/deploy_309.py" rx-label-check'
    o.need(launch.count(old)==1,'unexpected deployment check')
    launch=launch.replace(old,'python3 -B "$p/member_window.py" ready')
    return {'observe.sh':launch.encode(),'receiver-once.py':shift(rx).encode(),'g-install.sh':(pre+last).encode()}


def checklist(o,inputs):
    # The validated HSLink toolchain is a sibling checkout. Keep the same pins
    # for its binary and target files, and compute the entire list before writing.
    return ''.join(f'{o.sha(path)}  {os.path.relpath(path,o.ROOT)}\n' for path in sorted(inputs))


def freeze(o):
    o.need(Path.cwd()==o.ROOT and not WINDOW.is_symlink(),'unexpected working directory')
    WINDOW.mkdir(mode=0o700)
    SETUP.mkdir(mode=0o700,exist_ok=True)
    for name,body in operators(o).items():
        with (SETUP/name).open('xb') as f:
            f.write(body)
        if name.endswith('.sh'):
            subprocess.run(['bash','-n',str(SETUP/name)],check=True)
    with spec().tcl.open('xb') as f:
        f.write(program(o))
    info=o.static_check(WINDOW)
    row=expected(o)
    o.once(WINDOW/'plan.json',row)
    o.iq.requires_receiver(WINDOW,row)
    proof=verify_plan(o)
    inputs=set(o.PINS)|set(PINS)|{WINDOW/'plan.json',spec().tcl,ISOLATED/'isolation.json',
        o.TRIAL/'flash3372/after.bin',A/'hi3372-ccm-dual-window-20261216/check-owners.sh',
        stock.RX_LABEL/'plan.json',stock.RX_LABEL/'readback309/application.bin',
        stock.RX_LABEL/'passive-transition/result.json',PACK/'expected-predecessor.bin'}
    inputs.update(SETUP/k for k in operators(o))
    inputs.update(spec().build/k for k in ('manifest.json','ws63-audio-sign.bin','ws63-audio.elf','ws63-audio-app.fwpkg'))
    inputs.update(o.PEER/k for k in ('member_window.py','media_observe.py','observe_309.py',
        'early_owner.py','member_events.py','rx_edge.py','media_ac2.py','loader_download.py',
        'fangge-acpu-releases.json','deploy_309.py','rom_loader.py','member_history.py',
        'member_queue.py','ac2_evidence.py','auth_choice.py','media_txpd.py','ccm_evidence.py'))
    inputs.update(o.TOOLS/k for k in ('passive_transition.py','passive_rx2.py','hardware_session.py',
                                       'runtime_image.py','coupler_rf.py'))
    text=checklist(o,inputs)
    with (SETUP/'armed.sha256').open('x') as f:
        f.write(text)
    return dict(**proof,objects=info['objects'],preflight=info['tcl'],armed=o.sha(SETUP/'armed.sha256'))


if __name__=='__main__':
    import argparse
    import media_observe as o
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['freeze','readback','ready'])
    action=p.parse_args().action
    os.umask(0o077)
    if action=='freeze':
        result=freeze(o)
    else:
        subprocess.run(['sha256sum','--quiet','-c',str(SETUP/'armed.sha256')],check=True)
        result=ap1(o) if action=='readback' else t_receipt(o)
    print(json.dumps(result,indent=2))
