#!/usr/bin/env python3
"""One encrypted FangGe G media observation. T, deployment and IQ have separate owners."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from types import SimpleNamespace

sys.dont_write_bytecode = True
SELF = Path(__file__).resolve()
TCL = SELF.with_suffix('.tcl')
ROOT = next(x for x in SELF.parents if (x/'tools/ws63_audio/hi3372_peer').is_dir())
TOOLS = ROOT/'tools/ws63_audio'
PEER = TOOLS/'hi3372_peer'
ART = ROOT/'artifacts/ws63-audio'
TRIAL = ART/'hi3372-media-stages-20261217'
G0 = ART/'hi3372-protection-combined-20261217'
G = ART/'hi3372-media-boundary-sdk-20261217/locked'
T = ART/'build-fangge-media-309-ccm-stages-20261217'
sys.path[:0] = [str(PEER), str(TOOLS)]
import media_ac2 as stock
import member_window as member
import ac2_window as order
import bmic_window as bmic
import observe_3372 as g
import observe_309 as t
import passive_transition as iq

SIGNED = '1b87eb542972af1442f8dfcee6f2d5314c694f2dc0e2e56a84e5cd1f876388d5'
ELF = '383e86e0851fdbe967670f9f3842c5d11caf406666e03f010b7e914932327813'
PREVIOUS = 'c650dbd465d7bb4dd248262785285fe6b402fc2a2ea43b0b266e6a06082cb697'
FULL = 'e8a1f8d328e67d1dc038305fa0c87f6cd23251585a06ee684c47aa4f6dd20a72'
T_SIGN = '25dc6e42ae64286481e8bd114bd595e4980e9de276f37111535ea1d9f2bc841c'
T_ELF = 'ab56748efc027f9adcd739f9503cfd9f30e08210caf472182b8b87cfcdd58135'
T_PKG = 'd596eb5a1645359a332da91b03a5501c20bc29e736198b0ce2b3c1b999ae37e5'
T_FULL = '9178f01e40818103d23ffa92f97c601955f07752566386bcecda1eb3696d2748'
G_SIZE, T_SIZE = 0x128000, 0x3c6000 - 0x230000
T_ADDRESS = '026300000309'
U = 0xffffffff
PINS = {
    TCL: 'd5df008657da3995911af1ddd32ece5543fbd84b21d1637772f40c0dfb715594',
    G/'manifest.json': 'ebd8ae9308b906a61a6764739758a42c28236f73dd9462f2bf2eb6eaf22d2280',
    G/'dispatch-link.json': 'f4cf046bbc9af06b433b49ea91befd7e9d55a595500f22b98b9973d89b1299a2',
    G/'application_signed.bin': SIGNED, G/'application.elf': ELF,
    T/'manifest.json': '8df28515ef1f9985b7dc27f600ac0d1b23a7d34771c7644a0ff913d59415991e',
    T/'ws63-audio.elf': T_ELF, T/'ws63-audio-sign.bin': T_SIGN, T/'ws63-audio-app.fwpkg': T_PKG,
    g.BIN/'openocd': 'c5c3d4dc478e5bc75d2d00bf27df719bfd8cfc9df0ce67408a2a0fce8c54c728',
    g.BIN/'cmsis-dap.cfg': '5ed9c067fe55b6c0ea04a8d9c1dd078a6afd4b8cafafcde39da211bcc175c657',
    g.SDK/'opensource/openocd/tcl/target/hi3372.cfg': 'b477ca67e6ac261b7ade967d6a665500dd7e8e7db5012037f3090ca7a2ba8ebf',
    PEER/'observe_3372.py': 'b6c9c25888fcc139b5108c1b949ad9328cf666012ecfc05543a139cda1388909',
    PEER/'loader_boot.py': '2653918a6718eb7a46fa8204ff92cc9c2caebfdbe82f56b66c9e51bb467da064',
    PEER/'rom_handshake.py': 'df3066035ac4024c80d23c6762e73049823cf9fd35cf677a73ce0920d59cfe2f',
    PEER/'tx_handoff.py': 'ca10f410e9025e55577dfd612de81895b1ae5269ff71d9eb019778673e0adb7f',
    PEER/'media_evidence.py': 'fb808ff207907db5348d0036cf974381dc80d69082b7461ad4390b31d396e85b',
    PEER/'ccm_selector.py': '2e0f209348ac407b663e62c10f2541f20b452e6a18a51d73423b5ac9df9043eb',
}
sha, once = iq._sha, iq._once
AC2=stock.TRIAL
GUARD=stock.GUARD
RECEIPT=stock.RECEIPT
RX_LABEL=stock.RX_LABEL
MEMBER=member.WINDOW
ORDER=order.WINDOW
BMIC=bmic.WINDOW
INPUT=bmic.INPUT
RETAINED=ART/'hi3372-same-member-20261228'
RQ01=ART/'hi3372-restart-queue-20261228'
RS01=ART/'hi3372-restart-slots-20261228'
BOOT_PAIR=(ART/'hi3372-boot-a-20261228', ART/'hi3372-boot-b-20261228')
LEGACY_PLAN='2f3b9be085eb035aad603f2d00f39c1e7314492d58f0347317e4905621551a29'
LEGACY_CODE=ART/'hi3372-media-stages-setup-20261217/work'
LEGACY=SimpleNamespace(build=T,signed=T_SIGN,elf=T_ELF,package=T_PKG,
                       manifest=PINS[T/'manifest.json'],full=T_FULL,tcl=TCL,
                       length=1662464,end=0x3c6000,version=1,name='media-stages-1',
                       marker='MEDIA_STAGES',setting={'vendor_ac1_version':1})


def _member_layouts():
    return (MEMBER,ORDER,BMIC,INPUT,*BOOT_PAIR)


def _retained():
    # The two-START entry owns its own immutable plan and deployment checks.
    # Share the P2 reset, marker and AP0 snapshot code, never the v9 receipt.
    import same_member_window
    return same_member_window


def _rq01():
    import rq01_observe
    return rq01_observe


def _rs01():
    import restart_slots_observe
    return restart_slots_observe


def profile(trial):
    if trial==RS01:
        return _rs01().spec()
    if trial==RQ01:
        return _rq01().spec()
    if trial in BOOT_PAIR:
        from boot_ab_media import spec
        return spec(trial)
    if trial==RETAINED:
        return _retained().spec()
    if trial==BMIC:
        return bmic.spec()
    if trial==INPUT:
        return bmic.input_spec()
    if trial==ORDER:
        return order.spec()
    if trial==MEMBER:
        return member.spec()
    if trial==RX_LABEL:
        stock.label_bound()
    if trial in stock.PROFILES:
        return stock.PROFILES[trial]
    need(trial.name==TRIAL.name,'wrong media profile')
    return LEGACY


def g_entry(trial):
    """An archived record names its actual operator, never the newer replay tool."""
    if trial==ART/'hi3372-bmic-timing-20261228':
        return bmic.timing_operator('media_observe.py')
    if trial==INPUT:
        return bmic.INPUT_CODE/'media_observe.py'
    if trial==bmic.OLD:
        return bmic.RELEASE/'media_observe.py'
    if trial==TRIAL and sha(trial/'plan.json')==LEGACY_PLAN:
        return LEGACY_CODE/'hi3372_peer/media_observe.py'
    if trial==AC2:
        need(sha(trial/'plan.json')==stock.AC2_PLAN,'unexpected archived AC2 plan')
        return stock.AC2_SETUP/'work/hi3372_peer/media_observe.py'
    if trial==GUARD:
        need(sha(trial/'plan.json')==stock.GUARD_PLAN,'unexpected archived GUARD plan')
        return stock.GUARD_SETUP/'work/hi3372_peer/media_observe.py'
    if trial==RECEIPT:
        need(sha(trial/'plan.json')==stock.RECEIPT_PLAN,'unexpected archived RECEIPT plan')
        return stock.RECEIPT_SETUP/'work/hi3372_peer/media_observe.py'
    if trial==RX_LABEL:
        return stock.RX_LABEL_SETUP/'work/hi3372_peer/media_observe.py'
    return SELF


def g_signed(trial):
    if trial==RS01:
        return _rs01().release.SIGNED
    if trial==RQ01:
        return _rq01().release.SIGNED
    if trial==RETAINED:
        return _retained().fg.SIGNED
    return member.SIGNED if trial in _member_layouts() else SIGNED


def g_image(trial):
    if trial==RS01:
        return _rs01().image()
    if trial==RQ01:
        return _rq01().image()
    if trial in BOOT_PAIR:
        import boot_ab_restore as restore
        return restore.read(restore.INSTALL/'flash3372/after.bin',restore.FULL)
    if trial==RETAINED:
        return _retained().image()
    if trial in (ORDER,BMIC,INPUT):
        return g_image(MEMBER)
    return read((TRIAL if trial in stock.PROFILES else trial)/'flash3372/after.bin')


def need(ok, detail):
    if not ok:
        raise ValueError(detail)


def read(path):
    return iq._file(path).read_bytes()


def get(path):
    return json.loads(read(path))


def fields(row, **expected):
    wrong = [k for k,v in expected.items() if k not in row or
             json.dumps(row[k],sort_keys=True) != json.dumps(v,sort_keys=True)]
    need(not wrong,'unexpected fields '+', '.join(wrong))


def absent(root,*names):
    for name in names:
        need(not (root/name).exists() and not (root/name).is_symlink(),'existing '+name)


def outdir(trial,stage):
    return trial/('hi3372-boot-records' if stage=='idle' else 'observed-3372')


def environment(trial,stage):
    return dict(PATH=os.environ['PATH'],LANG='C',LC_ALL='C',READOUT=str(outdir(trial,stage)),
                PEER_STAGE=stage,MEDIA_SIGNED=g_signed(trial))


def preflight(trial,stage):
    result = subprocess.run(['tclsh',str(profile(trial).tcl)],env=dict(environment(trial,stage),MEDIA_PREFLIGHT='1'),
                            text=True,capture_output=True,timeout=5)
    need(result.returncode==0 and not result.stderr and
         result.stdout.strip()==f'MEDIA_VALID {stage} {4*len(layout(trial))}','pre-init Tcl rejected')
    return result.stdout.strip()


def layout(trial=None):
    if trial==RS01:
        return _rs01().layout(trial)
    if trial==RQ01:
        return _rq01().layout(trial)
    if trial==RETAINED:
        return _retained().layout()
    source=profile(trial).tcl if trial in _member_layouts() else TCL
    rows = re.findall(r'(?m)^ +([\w-]+) +(\w+) +(0x[0-9a-f]{8}) (\d+)$',read(source).decode())
    names = {name for name,_ in g.records_for(g.CCM_SELECTOR_LAYOUT)} | {'tx-first-order'}
    if trial in _member_layouts():
        names.update(member.EXTRA)
    need(len(rows)==len(names) and {r[0] for r in rows}==names and len({r[1] for r in rows})==len(names),
         'unexpected record set')
    return {name:(symbol,int(addr,16),int(size)) for name,symbol,addr,size in rows}


def static_check(trial):
    need(trial in (TRIAL,AC2,GUARD,RECEIPT,RX_LABEL,*_member_layouts()) and trial.resolve()==trial and g.ROOT==t.ROOT==iq.ROOT==ROOT and
         Path(iq.__file__).resolve()==TOOLS/'passive_transition.py','unexpected observer tree')
    spec=profile(trial)
    if trial in stock.PROFILES:
        need(read(spec.tcl)==stock.program(sys.modules[__name__],trial),'wrong AC2 observer')
    need(g.PROBE=='F35E19CFB4F465E2EED7E97A8CEE09F0' and t.SERIAL=='23121309','wrong board identities')
    for path,digest in PINS.items():
        need(hashlib.sha256(path.read_bytes()).hexdigest()==digest,'changed input '+str(path))
    candidate=trial in _member_layouts()
    build=member.BUILD if candidate else G
    elf=member.ELF if candidate else ELF
    if candidate:
        member.verify_build(sys.modules[__name__])
        if trial in BOOT_PAIR:
            from boot_ab_media import program
            need(read(spec.tcl)==program(trial),'unexpected paired boot program')
        if trial==INPUT:
            need(read(spec.tcl)==bmic.program(sys.modules[__name__],historical=True),'unexpected v8 operator')
        if trial==BMIC:
            need(read(spec.tcl)==bmic.program(sys.modules[__name__]),'unexpected BMIC operator')
        if trial==ORDER:
            need(read(spec.tcl)==order.program(sys.modules[__name__]),'unexpected ORDER operator')
    m = get(build/'manifest.json')
    fields(m,connect_309=True,target_309_address_sdk_order=T_ADDRESS,native_controller_group_309=True,
           host_sdu=True,native_open_control_309=True,native_controller_group_opcode='0x2811')
    fields(m['rx_lead'],lead_us=400000,source_frames=300)
    fields(m['tx_first_order'],version=1,bytes=76,a4_entries=2,member_returns=1)
    fields(m['native_host_paths'],owner='member',directions=[0,1])
    fields(m['tx_dispatch'],link_sha256=sha(build/'dispatch-link.json'))
    fields(get(build/'dispatch-link.json'),elf_sha256=elf)
    for item,digest in (('manifest.json',spec.manifest),('ws63-audio.elf',spec.elf),
                        ('ws63-audio-sign.bin',spec.signed),('ws63-audio-app.fwpkg',spec.package)):
        need(sha(spec.build/item)==digest,'wrong T build '+item)
    m=get(spec.build/'manifest.json')
    fields(m,query_media=True,vendor_ccm_selector_version=2,**spec.setting)
    if trial in stock.PROFILES or candidate:
        fields(m,vendor_slot_trace_version=1)
        need('vendor_ac1_version' not in m and 'vendor_parent_iv_version' not in m,'mixed T suite')
    need((build/'application_signed.bin').stat().st_size==(member.SIZE if candidate else 1210736) and
         (spec.build/'ws63-audio-sign.bin').stat().st_size==spec.length,'wrong image sizes')
    refs=g.local_feature_image_witnesses(read(build/'application_signed.bin'),g.BMIC_CONTROLLER.read_bytes())
    symbols=subprocess.check_output(['readelf','-sW',str(build/'application.elf')],text=True,timeout=15,
                                    env=environment(trial,'idle'))
    entries=re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+(\S+)$',symbols)
    objects=layout(trial)
    for record,(sym,address,size) in objects.items():
        need([(int(a,16),int(b)) for a,b,s in entries if s==sym]==[(address,size)],
             'G ELF mismatch '+record)
    intervals=sorted((a,a+size) for _,a,size in objects.values())
    need(all(a[1]<=b[0] for a,b in zip(intervals,intervals[1:])), 'overlapping records')
    return dict(trial=trial.name,signed=g_signed(trial),elf=elf,controller=g.HI3372_CONTROLLER_PIN,
                ws63_signed=spec.signed,ws63_elf=spec.elf,ws63_package=spec.package,objects=objects,
                g_entry_sha256=sha(SELF),tcl_sha256=sha(spec.tcl),code_info={k:len(v) for k,v in refs.items()},
                tcl=[preflight(trial,s) for s in ('idle','boot','retired')])


def plan(trial):
    if trial==BMIC:
        return bmic.verify_plan(sys.modules[__name__])
    if trial==INPUT:
        return bmic.input_plan(sys.modules[__name__])
    if trial==bmic.OLD:
        return bmic.archived_plan(sys.modules[__name__])
    if trial==ORDER:
        return order.verify_plan(sys.modules[__name__])
    if trial==MEMBER:
        if trial!=ART/'hi3372-member-events-20261228':
            return member.verify_plan(sys.modules[__name__])
        # The archived operator hashes are part of the original plan.
        prev=get(MEMBER/'plan.json')
        need(sha(MEMBER/'plan.json')==order.PRIOR_PLAN and sha(profile(MEMBER).tcl)==prev['tcl_sha256']
             and sha(member.SETUP/'work/hi3372_peer/media_observe.py')==prev['g_entry_sha256'],
             'changed closed member event plan')
        return dict(trial=MEMBER.name,plan_sha256=order.PRIOR_PLAN,g_entry_sha256=prev['g_entry_sha256'],
                    tcl_sha256=prev['tcl_sha256'],hi3372_signed_sha256=member.SIGNED,hi3372_elf_sha256=member.ELF,
                    controller_sha256=g.HI3372_CONTROLLER_PIN,serial=g.PROBE)
    row = get(trial/'plan.json')
    spec=profile(trial)
    if trial in stock.PROFILES:
        fields(row,vendor_slot_trace_version=1,hi3372_original_deployment=TRIAL.name,
               g_entry_sha256=sha(g_entry(trial)),tcl_sha256=sha(spec.tcl),ws63_preimage_sha256=spec.before,
               same_boot_reuse=False)
        if trial==RX_LABEL:
            fields(row,ac2_entry_sha256=sha(stock.RX_LABEL_SETUP/'work/hi3372_peer/media_ac2.py'),prior_window=RECEIPT.name,
                   ws63_source_revision=stock.RX_LABEL_SOURCE,prior_ack=stock.RECEIPT_PARKED,
                   prior_t_window=stock.PUBLIC_LONG.name,prior_t_verified=stock.PUBLIC_VERIFIED,
                   ws63_extension_backup=stock.ORIGINAL,operator=sha(stock.RX_LABEL_SETUP/'receiver-once.py'),
                   observer_sha256=sha(stock.RX_LABEL_SETUP/'observe.sh'),guard_decoder_sha256=sha(PEER/'rx_edge.py'),
                   rf_gate='Single passive dual observation. No comparison command or inferred MIC.',
                   t_entry_sha256=sha(stock.RX_LABEL_SETUP/'work/hi3372_peer/observe_309.py'),
                   media_t_deploy_sha256=sha(stock.RX_LABEL_SETUP/'work/hi3372_peer/deploy_309.py'),
                   iq_entry_sha256=sha(stock.RX_LABEL_SETUP/'work/passive_transition.py'))
            need('rf_selection_sha256' not in row,'expired comparison profile')
            iq.check_auxiliary(row,required=True)
        elif trial==RECEIPT:
            archived=stock.RECEIPT_SETUP/'work/hi3372_peer/media_ac2.py'
            need(sha(archived)==stock.RECEIPT_SETUP_ENTRY,'wrong RECEIPT operator archive')
            fields(row,ac2_entry_sha256=sha(archived),prior_window=GUARD.name,
                   ws63_source_revision=stock.RECEIPT_SOURCE,prior_ack=stock.GUARD_PARKED,
                   ws63_extension_backup=stock.ORIGINAL,operator=sha(stock.RECEIPT_SETUP/'receiver-once.py'),
                   observer_sha256=sha(stock.RECEIPT_SETUP/'observe.sh'),
                   guard_decoder_sha256=sha(spec.build/'tools/hi3372_peer/rx_edge.py'),
                   rf_selection_sha256=sha(spec.build/'tools/coupler_ft1_receipt.py'))
        elif trial==GUARD:
            fields(row,ac2_entry_sha256=stock.GUARD_SETUP_ENTRY,prior_window=AC2.name,
                   ws63_source_revision=stock.GUARD_SOURCE,prior_ack=stock.AC2_PARKED,
                   operator=sha(stock.GUARD_SETUP/'receiver-once.py'),observer_sha256=sha(stock.GUARD_SETUP/'observe.sh'),
                   guard_decoder_sha256=sha(spec.build/'tools/hi3372_peer/rx_edge.py'))
        else:
            fields(row,ac2_entry_sha256=stock.AC2_ENTRY,prior_ack=stock.PARKED)
        need('vendor_ac1_version' not in row and 'vendor_parent_iv_version' not in row and
             read(spec.tcl)==stock.program(sys.modules[__name__],trial),'mixed AC2 observer')
    else:
        need('vendor_ac2_version' not in row,'mixed AC1 observer')
    need(trial==RX_LABEL or not any(k in row for k in ('vendor_receipt_long_version','vendor_rx_label_version')),
         'unexpected RX label or public KAT')
    need(trial in (RECEIPT,RX_LABEL) or 'vendor_receipt_version' not in row,'unexpected receipt')
    need(trial in (GUARD,RECEIPT,RX_LABEL) or 'vendor_rx_guard_version' not in row,'unexpected guard')
    fields(row,ws63_trial=trial.name,ws63_deployment=trial.name,hi3372_trial=trial.name,
           role_order='FangGe G / WS63 23121309 T',media_stages_version=spec.version,tx_first_order=1,
           vendor_ccm_selector_version=2,ws63_signed=spec.signed,ws63_package=spec.package,ws63_elf=spec.elf,
           readback_309_expected=spec.full,signed=SIGNED,elf=ELF,controller=g.HI3372_CONTROLLER_PIN,
           rounds=1,retry=0,capture_seconds=30,source_seconds=None,nominal_frames=300,pcm_bytes=320,
           interval_us=10000,receive_first_us=400000,diagnostic_only=True,performance_eligible=False,
           ws63_reused=False,hi3372_reused=trial in stock.PROFILES,bcpu_status_window=False,media_txpd_trace=False,
           vendor_install=True,stock_bandwidth=1,host_cancel_version=1,host_path_version=2,
           vendor_install_check_version=1,tx_dispatch_version=1,fangge_after=FULL,
           flash_range=[0x2d000,0x155000],ws63_flash_range=[0x230000,spec.end],**spec.setting,
           member_auth_version=1,member_queue_version=1)
    fields(row['passive_iq_auxiliary'],required_before_boot=True,attempts=1,repeat=0,trigger_delay_ns=450000000)
    need(not any(k in row for k in ('ccm_dual_version','parent_protection_version','integr_chk_ind',
         'tx_wire_version','live_map_version','fault_group','parked_ingress')),'mixed profiles')
    return dict(trial=trial.name,plan_sha256=sha(trial/'plan.json'),g_entry_sha256=sha(g_entry(trial)),
                tcl_sha256=sha(spec.tcl),hi3372_signed_sha256=SIGNED,hi3372_elf_sha256=ELF,
                controller_sha256=g.HI3372_CONTROLLER_PIN,serial=g.PROBE)


def prior(trial=TRIAL):
    if trial==BMIC:
        return bmic.prior(sys.modules[__name__])
    if trial==INPUT:
        return bmic.input_prior(sys.modules[__name__])
    if trial==ORDER:
        return order.prior(sys.modules[__name__])
    if trial==MEMBER:
        return member.prior(sys.modules[__name__])
    if trial in stock.PROFILES:
        return stock.prior(sys.modules[__name__],trial)
    absent(G0,'mode-abort.json')
    proof=dict(trial=G0.name,plan_sha256=sha(G0/'plan.json'))
    fields(get(G0/'mode-retired/result.json'),**proof,confirmed=True,stage='retired',mode=0,flash_sha256=PREVIOUS)
    fields(get(G0/'mode-retired.json'),**proof,result_sha256=sha(G0/'passive-transition/result.json'))
    fields(get(G0/'passive-transition/result.json'),complete=True,restored=True)
    need(sha(G0/'flash3372/after.bin')==PREVIOUS,'G0 preimage changed')
    return dict(prior_g_receipt=sha(G0/'mode-retired/result.json'),prior_ack=sha(G0/'mode-retired.json'))


def g_install(trial):
    if trial in (ORDER,BMIC,INPUT):
        return stock.reused(sys.modules[__name__],trial)
    if trial in stock.PROFILES:
        return stock.reused(sys.modules[__name__],trial)
    proof,boot=trial/'flash3372',trial/'first-boot'
    before,after=read(proof/'before.bin'),read(proof/'after.bin')
    for p in (proof/'events.jsonl',proof/'rx.uart',proof/'tx.uart',boot/'tx.bin',boot/'rx.uart',boot/'result.json'):
        iq._file(p)
    image=read((member.BUILD if trial==MEMBER else G)/'application_signed.bin')
    previous,full=(FULL,member.FULL) if trial==MEMBER else (PREVIOUS,FULL)
    need(len(after)==len(before)==G_SIZE and after==image+before[len(image):] and
         sha(proof/'before.bin')==previous and sha(proof/'after.bin')==full,'G flash identity or tail mismatch')
    g.verify_loader_receipt(proof,before,after,G_SIZE)
    boot_rx=g.normal_boot(boot,proof,SimpleNamespace(full=full,span=G_SIZE,layout=g.CCM_SELECTOR_LAYOUT))
    fields(get(boot/'result.json'),same_session_install_readback=True,reset_issued=True,reset_acknowledged=True,
           capture_full=False)
    return dict(flash_sha256=full,previous_sha256=previous,signed=g_signed(trial),boot_rx=boot_rx,
                boot_sha256=sha(boot/'result.json'),events_sha256=sha(proof/'events.jsonl'))


def t_install(trial):
    if trial==BMIC:
        return bmic.t_install(sys.modules[__name__])
    if trial==INPUT:
        return bmic.t_install(sys.modules[__name__],historical=True)
    if trial==ORDER:
        return order.t_install(sys.modules[__name__])
    out=trial/'readback309'
    spec=profile(trial)
    size=spec.end-0x230000
    image=read(spec.build/'ws63-audio-sign.bin')
    need(sha(spec.build/'ws63-audio-sign.bin')==spec.signed and
         read(out/'application.bin')==image.ljust(size,b'\xff') and
         sha(out/'application.bin')==spec.full,'T application identity or erased pad mismatch')
    r=get(out/'result.json')
    fields(r,trial=trial.name,openocd_exit=0,serial=t.SERIAL,scope=[0x230000,spec.end],bytes_read=size,
           signed_image_length=len(image),same_signed_image=True,erased_pad=True,whole_range_matches=True,
           sha256_read=spec.full,cpu_running_before_and_after=True,plan_sha256=sha(trial/'plan.json'),
           log_sha256=sha(out/'openocd.log'))
    token=spec.marker+'_AP1='+r['plan_sha256']+'-'+r['nonce']
    log=read(out/'openocd.log').decode(errors='replace').splitlines()
    events=[line for line in log if line.startswith(('CODE_BEGIN=','CODE_END=','READBACK_FAILED='))
            or re.match(r'[A-Z0-9_]+_AP1=',line)]
    need(re.fullmatch('[a-f0-9]{32}',r['nonce']) and events==['CODE_BEGIN=running',token,'CODE_END=running']
         and log.count('Dump image success!')==1,'unbound T AP1 receipt')
    return dict(t_result_sha256=sha(out/'result.json'),t_flash_sha256=spec.full,t_signed_sha256=spec.signed)


def log_proof(folder,stage):
    path=folder/('normal-restart.log' if stage=='boot' else 'records.log')
    text=read(path).decode(errors='replace')
    good=r'=\S+ \S+ authenticated 1 allrunning 1 allhalted 0(?: |$)'
    need(text.splitlines().count('PEER_STAGE_OK='+stage)==1 and
         re.findall(r'(?m)serial=(\S+)',text)==[g.PROBE] and
         len(re.findall('(?m)^BEFORE'+good,text))==1,'G wrong probe or state')
    if stage=='boot':
        need(len(re.findall(r'(?m)^PMU=.*request_sent 1$',text))==text.count('PMU=')==1 and
             len(re.findall('(?m)^BOOT_SAMPLE_[0-9]'+good,text))==2 and 'dumped ' not in text,
             'G PMU or post-boot confirmation missing')
    else:
        need('PMU=' not in text and len(re.findall('(?m)^AFTER'+good,text))==1,
             'G post-read return to running unconfirmed')
        sizes=[72,72]+[z for _,_,z in layout(folder.parent).values()]
        dumps=re.findall(r'(?m)^dumped (\d+) bytes in (\d+(?:\.\d+)?)s ',text)
        need([int(r[0]) for r in dumps]==sizes and text.splitlines().count('Dump image success!')==len(sizes),
             'unverified G code or object extents')
        if stage=='retired':
            early=read(outdir(folder.parent,'idle')/'records.log').decode()
            need(re.findall(r'(?m)^dumped (\d+) bytes in (\d+(?:\.\d+)?)s ',early)!=dumps,
                 'reused idle probe trace')
    return sha(path)


def idle_state(out):
    g.check_idle_records(out,g.MEMBER_CLOCK_LAYOUT if out.parent in (RETAINED,RQ01,RS01) else g.CCM_SELECTOR_LAYOUT)
    need(read(out/'tx-first-order.bin')==bytes(76),'stale first TX order')
    cm=g.decode_connection(read(out/'connection.bin'))
    scan=g.decode_discovery(read(out/'discovery.bin'))
    fields(cm,phase_name='no_match',generation=0,connected=0,disconnected=0,connect_rc=U,register_rc=0,
           unmatched_callbacks=0,connect_timeout=0,cleanup_timeout=0,conn_id=U,disconnect_id=U)
    fields(scan,completed=True,callbacks_accounted=True,stack_enabled_callback=True,
           scan_started_callback=True,scan_stopped_callback=True,scan_requests_accepted=True)
    need(not any(r['address_sdk']==T_ADDRESS for r in scan['reports']),'T found before trial')


def raw_witness(trial,stage):
    out=outdir(trial,stage)
    hashes=dict(snapshot_log_sha256=log_proof(out,stage))
    expected=g.local_feature_image_witnesses(g_image(trial),g.BMIC_CONTROLLER.read_bytes())
    for core,data in expected.items():
        live=out/(core+'-live-code-info.bin')
        need(read(live)==read(out/(core+'-expected-code-info.bin'))==data,'live G code mismatch '+core)
        hashes[core+'_live_code_info_sha256']=sha(live)
    for name,(_,_,z) in layout(trial).items():
        item=out/(name+'.bin')
        need(iq._file(item).stat().st_size==z and item.stat().st_nlink==1,'missing or shared G record '+name)
        hashes[name+'_sha256']=sha(item)
    def validate_records():
        if trial==RS01:
            _rs01().records(out,stage)
        elif trial==RQ01:
            _rq01().records(out,stage)
        elif trial==RETAINED:
            _retained().records(out,stage)
        else:
            g.read_objects(out,g.CCM_SELECTOR_LAYOUT)
    if stage=='idle':
        validate_records()
        idle_state(out)
        if trial in _member_layouts():
            for name,(_,size) in member.EXTRA.items():
                need(read(out/(name+'.bin'))==bytes(size),'stale '+name)
    else:
        # A verified dump can document a failed teardown. Require a positive parent
        # witness separately, and leave path, member and credit retirement to the decoder.
        hashes.update(same_boot_reuse=False,normal_release=None,media_pass=None,g_parent_down=False)
        try:
            c=g.decode_connection(read(out/'connection.bin'))
            hashes.update(g_phase=c['phase_name'],g_disconnect_reason=c['disconnect_reason'])
            hashes['g_parent_down']=bool(c['phase_name']=='disconnected' and
                c['connected']==c['disconnected']==c['generation']==c['connected_generation']==1 and
                c['address_sdk']==T_ADDRESS and c['conn_id']==c['disconnect_id'] and
                not c['unmatched_callbacks'] and not c['cleanup_timeout'])
            validate_records()
        except ValueError as exc:
            hashes['record_decode_error']=str(exc)
    return hashes


def snapshot(trial,stage,info):
    need(stage in ('idle','retired'),'unknown snapshot')
    out=outdir(trial,stage)
    if stage=='idle':
        out.mkdir(mode=0o700)
    else:
        absent(out,'retired-operation.json','result.json','records.log')
    result=dict(info,stage=stage,confirmed=False,record_capture_ns=time.monotonic_ns())
    try:
        g.require_free_retired_probe()
        once(out/(stage+'-operation.json'),result)
        for name,data in g.local_feature_image_witnesses(g_image(trial),
                                                         g.BMIC_CONTROLLER.read_bytes()).items():
            with (out/(name+'-expected-code-info.bin')).open('xb') as f:
                f.write(data)
        for name in layout(trial):
            absent(out,name+'.bin')
        args=g.probe_command(out/'records.log',profile(trial).tcl)
        with (out/'records-console.log').open('xb') as log:
            # The stock release sequence must complete, even on read errors.
            with subprocess.Popen(args,env=environment(trial,stage),stdout=log,stderr=subprocess.STDOUT) as proc:
                result['snapshot_exit']=proc.wait(timeout=45)
        need(result['snapshot_exit']==0,'G readout failed, check release')
        result.update(raw_witness(trial,stage))
        g.require_free_retired_probe()
        result['snapshot_verified']=True
        result['confirmed']=not result.get('failed_window') and (stage=='idle' or
            (result['g_parent_down'] and 'record_decode_error' not in result))
    except BaseException as exc:
        result['failure']=str(exc)
        raise
    finally:
        once(out/'result.json',result)
    if not result['confirmed'] and not result.get('failed_window'):
        error=ValueError('G parent or record state unconfirmed, snapshot retained')
        abort(trial,stage,error)
        raise error
    return dict(stage=stage,confirmed=result['confirmed'],snapshot_verified=True,flash_sha256=info['flash_sha256'],
                receipt_sha256=sha(out/'result.json'),media_pass=None)


def board_inputs(trial,base):
    idle=outdir(trial,'idle')/'result.json'
    fields(get(idle),stage='idle',confirmed=True,snapshot_exit=0,snapshot_verified=True,
           **base,**raw_witness(trial,'idle'))
    return base|t_install(trial)|dict(idle_sha256=sha(idle))


def no_abort(trial):
    absent(trial,'media-abort.json','mode-abort.json','live-map-go')
    end=trial/'passive-transition/result.json'
    if end.exists():
        r=get(end)
        need(r.get('complete') is True and r.get('restored') is True and
             'failure' not in r and 'restore_failure' not in r,'IQ endpoint fault')


def abort(trial,stage,exc):
    try:
        once(trial/'media-abort.json',dict(trial=trial.name,stage=stage,error=str(exc),
                                           monotonic_ns=time.monotonic_ns()))
    except FileExistsError:
        pass


def require_armed(trial):
    if trial==RS01:
        _rs01().armed(trial)
    elif trial==RQ01:
        _rq01().armed(trial)
    elif trial in BOOT_PAIR:
        from boot_ab_iq import require_armed as paired
        paired(trial)
    elif trial==RETAINED:
        _retained().armed()
    elif trial==BMIC:
        bmic.armed(sys.modules[__name__])
    else:
        iq.require_armed(trial)


def arm_digest(trial):
    if trial in (BMIC,INPUT,RETAINED,RQ01,RS01):
        return sha(outdir(trial,'boot')/'armed')
    return sha(trial/'passive-transition/armed.json')


def marker_info(trial,armed,gate):
    out=outdir(trial,'boot')
    absent(trial,'media-abort.json','observe/result.json','observe/label-status-boundaries.json',
           'observe/label-status-parent-retired.json','observed-3372/window.json','observed-3372/result.json')
    require_armed(trial)
    ann=trial/'observe/announce-request.json'
    mark=get(ann)
    seen=time.monotonic_ns()
    g.accept_marker(mark,armed,seen)
    uart=read(trial/'observe/23121309.uart.bin')
    pos=mark['uart_offset']
    if trial in (RETAINED,RQ01,RS01):
        _retained().marker(uart[:pos])
    elif trial in (BMIC,*BOOT_PAIR):
        bmic.marker(uart)
    elif trial==ORDER:
        order.install.public_kats(uart)
    elif trial in (RX_LABEL,MEMBER):
        t.public_kats(uart)
    import ac2_evidence
    expected=(ac2_evidence.READY if trial in stock.PROFILES or trial in (*_member_layouts(),RETAINED,RQ01,RS01) else
              b'[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=1 query=1c07 status=0 masks=01010302 readback=1 irq=0')
    need(type(pos) is int and 0<=pos<len(uart)<=65536 and uart.startswith(t.ANNOUNCE,pos)
         and uart.count(t.BOOT)==uart.count(t.ANNOUNCE)==1 and uart.index(t.BOOT)<pos
         and uart[:pos].count(expected)==1 and b'[AUDIOPCM] BOOT ws63-audio-pcm-session-1 node=2 bytes=320 period_us=10000 ' in uart[:pos]
         and b'[AUDIOCTRL] FAIL ' not in uart and b'[AUDIOCTRL] CONNECTION id=' not in uart,
         'T announcement lacks matching fresh media boot, suite readback or UART flush')
    need(gate==get(out/'tcl-preflight.json') and gate['plan_sha256']==sha(trial/'plan.json')
         and gate['tcl_sha256']==sha(profile(trial).tcl),'changed inputs before launch')
    binding=dict(trial=trial.name,armed_sha256=arm_digest(trial),
                 plan_sha256=gate['plan_sha256'],preflight_sha256=sha(out/'tcl-preflight.json'),
                 announce_sha256=sha(ann),uart_offset=pos,announce_monotonic_ns=mark['receipt_monotonic_ns'],
                 uart_prefix_sha256=hashlib.sha256(uart[:pos+len(t.ANNOUNCE)]).hexdigest())
    began=time.monotonic_ns()
    g.accept_marker(mark,armed,began)
    start=once(out/'mode-g-start.json',dict(**binding,g_start_monotonic_ns=began,g_start_unix_ns=time.time_ns()))
    return dict(marker=mark,marker_seen_ns=seen,pmu_launch_ns=began,live_map_window_unix_ns=start['g_start_unix_ns'])


def observe(trial,info):
    og=outdir(trial,'boot')
    require_armed(trial)
    g.require_free_retired_probe()
    og.mkdir(mode=0o700)
    before,raw=bytearray(),bytearray()
    state=dict(info,stage='boot',confirmed=False,diagnostic_only=True,performance_eligible=False)
    try:
        args=g.probe_command(og/'normal-restart.log',profile(trial).tcl)
        env=environment(trial,'boot')
        with g.p2_port() as fd,(og/'boot-console.log').open('xb') as log:
            g.collect(fd,before,0)
            require_armed(trial)
            armed=time.monotonic_ns()
            gate=dict(window=trial.name,flags=profile(trial).name,tcl_sha256=sha(profile(trial).tcl),signed=g_signed(trial),
                      stage='before-init',armed_ns=armed,plan_sha256=info['plan_sha256'])
            once(og/'boot-operation.json',state|gate)
            once(og/'tcl-preflight.json',gate)
            once(og/'armed',armed)
            while not (trial/'observe/announce-request.json').is_file():
                no_abort(trial)
                absent(trial,'observe/result.json','passive-transition/result.json')
                need(time.monotonic_ns()-armed<40_000_000_000,'T announcement timeout')
                g.collect(fd,before,.004)
            state.update(marker_info(trial,armed,gate))
            with subprocess.Popen(args,env=env,stdout=log,stderr=subprocess.STDOUT) as proc:
                state.update(launch_return_monotonic_ns=time.monotonic_ns(),launch_return_unix_ns=time.time_ns())
                failure=None
                end=state['launch_return_monotonic_ns']+30_000_000_000
                while time.monotonic_ns()<end:
                    g.collect(fd,raw,.02)
                    if failure is None:
                        try:
                            no_abort(trial)
                            need(proc.poll() in (None,0),'G boot command failed')
                            if proc.returncode==0 and 'vendor_install_boot_sha256' not in state:
                                state['vendor_install_boot_sha256']=log_proof(og,'boot')
                        except Exception as exc:
                            abort(trial,'window',exc)
                            failure=exc
                state['boot_exit']=proc.wait(timeout=5)
                state['window_end_monotonic_ns']=time.monotonic_ns()
                if failure is not None:
                    raise failure
            need(state['boot_exit']==0,'G boot not confirmed')
            state['vendor_install_boot_sha256']=log_proof(og,'boot')
        no_abort(trial)
        g.require_free_retired_probe()
        state['confirmed']=True
    except BaseException as exc:
        abort(trial,'window',exc)
        state['failure']=str(exc)
        raise
    finally:
        for path,data in ((og/'pre-event.uart',before),(og/'uart.bin',raw)):
            with path.open('xb') as f:
                f.write(data)
        state['uart_sha256']=sha(og/'uart.bin')
        once(og/'window.json',state)
    return dict(stage='window',g_boot=True,retired_pending=True,window_sha256=sha(og/'window.json'))


def quiet_t(data):
    """Safety boundary only. A failed or missing connection is never a clean media verdict."""
    rows=re.findall(rb'(?m)^\[AUDIOCTRL\] CONNECTION id=(\d+) state=(\d+) reason=(\d+) irq=0\r?$',data)
    end=re.findall(rb'(?m)^\[AUDIOCTRL\] QUERY_RESPONDER_END version=2 generation=1 conn=(\d+) state=\d+ down=(\d+) ',data)
    if not rows and b'[AUDIOCTRL] CONNECTION ' not in data:
        from deploy_309 import boot_status
        boot_status(data)
        return 'no_connection_stop_and_removal'
    need(len(rows)==data.count(b'[AUDIOCTRL] CONNECTION id=') and len(end)==1 and end[0][1]==b'1'
         and data.count(b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 ')==1
         and data.count(b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=1 ')==1
         and b' cleared=1 scope=private-copy-only irq=0' in data and
         data.rindex(b'[AUDIOCTRL] CONNECTION id=')<data.index(b'[AUDIOCTRL] QUERY_RESPONDER_END ')<
         data.index(b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 '),'T parent retirement unproven')
    need(all(r[0]==end[0][0] for r in rows) and len(rows) in (1,2),'crossed T parent')
    if len(rows)==2:
        need((rows[0][1:],rows[1][1])==((b'1',b'0'),b'2'),'unexpected T transitions')
        return 'connected_then_disconnected'
    return 'incomplete_connection_rows_retired_parent'


def t_window(trial):
    ot=trial/'observe'
    r=get(ot/'result.json')
    uart=read(ot/'23121309.uart.bin')
    spec=profile(trial)
    fields(r,serial=t.SERIAL,image=spec.signed,package_sha256=spec.package,readback_sha256=spec.full,
           window_seconds=30,query_media=True,nominal_source_ms=3000,uart_sha256=sha(ot/'23121309.uart.bin'))
    offset=r['reset_boundary']['offset']
    need(type(offset) is int and 0<=offset<len(uart) and uart[offset:].count(t.BOOT)==1,'invalid T boot count')
    return uart,offset,t_quiet_for_trial(trial,uart[offset:])


def t_quiet_for_trial(trial,data):
    # The v8 rejection is left intact. In the timing run a normal release
    # requires the independent ordered ledger, including both retirements.
    if trial in (BMIC,*BOOT_PAIR) and any(line.startswith(b'[AUDIOCTRL] QUERY_RESPONDER_END ') and
                           b'state=98' in line.split() for line in data.splitlines()):
        from bmic_exit import normal_t
        normal_t(data)
        return 'connected_then_disconnected'
    return quiet_t(data)


def window_witness(trial,info,uart,offset):
    og=outdir(trial,'boot')
    ot=trial/'observe'
    gate=get(og/'tcl-preflight.json')
    armed=get(og/'armed')
    fields(gate,armed_ns=armed,stage='before-init',flags=profile(trial).name,signed=g_signed(trial),
           window=trial.name,tcl_sha256=sha(profile(trial).tcl),plan_sha256=info['plan_sha256'])
    row=get(og/'window.json')
    marker=get(ot/'announce-request.json')
    if trial in (RETAINED,RQ01,RS01):
        _retained().marker(uart[offset:marker['uart_offset']])
    elif trial in (BMIC,INPUT,*BOOT_PAIR):
        bmic.marker(uart[offset:])
    elif trial==ORDER:
        order.install.public_kats(uart[offset:])
    elif trial in (RX_LABEL,MEMBER):
        t.public_kats(uart[offset:])
    fields(row,**info,stage='boot',confirmed=True,boot_exit=0,marker=marker,
           vendor_install_boot_sha256=log_proof(og,'boot'),uart_sha256=sha(og/'uart.bin'))
    begin=get(og/'mode-g-start.json')
    pos=marker['uart_offset']
    fields(begin,trial=trial.name,plan_sha256=info['plan_sha256'],preflight_sha256=sha(og/'tcl-preflight.json'),
           armed_sha256=arm_digest(trial),announce_sha256=sha(ot/'announce-request.json'),
           uart_offset=pos,announce_monotonic_ns=marker['receipt_monotonic_ns'],
           uart_prefix_sha256=hashlib.sha256(uart[:pos+len(t.ANNOUNCE)]).hexdigest())
    g.accept_marker(marker,armed,row['marker_seen_ns'])
    g.accept_marker(marker,armed,row['pmu_launch_ns'])
    need(offset<=pos and uart.startswith(t.ANNOUNCE,pos) and row['marker_seen_ns']<=row['pmu_launch_ns']==
         begin['g_start_monotonic_ns']<=row['launch_return_monotonic_ns']<=row['window_end_monotonic_ns']-30_000_000_000
         and begin['g_start_unix_ns']==row['live_map_window_unix_ns'],'unbound G start or short window')
    fields(get(ot/'result.json'),boot_count=1,start_seen=True)
    return dict(marker=marker,marker_seen_ns=row['marker_seen_ns'],pmu_launch_ns=row['pmu_launch_ns'],
                live_map_window_unix_ns=row['live_map_window_unix_ns'],vendor_install_boot_sha256=row['vendor_install_boot_sha256'],
                boot_exit=0,uart_sha256=row['uart_sha256'],g_window_sha256=sha(og/'window.json'),
                t_window_sha256=sha(ot/'result.json'),start_sha256=sha(og/'mode-g-start.json'))


def retire(trial,info):
    og=outdir(trial,'boot')
    absent(og,'retired-operation.json','result.json','records.log')
    begin=get(og/'mode-g-start.json')
    fields(begin,trial=trial.name,plan_sha256=info['plan_sha256'])
    fields(get(og/'window.json'),**info)
    need(time.monotonic_ns()>=begin['g_start_monotonic_ns']+30_000_000_000 and
         time.time_ns()>=begin['g_start_unix_ns']+30_000_000_000,'G retirement boundary not reached')
    if trial==BMIC:
        bmic.retired(sys.modules[__name__])
    else:
        fields(get(trial/'passive-transition/result.json'),plan_sha256=info['plan_sha256'])
    uart,offset,quiet=t_window(trial)
    original=info
    info=dict(info,t_quiet=quiet)
    try:
        no_abort(trial)
        info.update(window_witness(trial,original,uart,offset))
        need(quiet=='connected_then_disconnected','T connection incomplete')
    except Exception as exc:
        abort(trial,'retired',exc)
        result=snapshot(trial,'retired',info|dict(failed_window=True,window_error=str(exc)))
        raise RuntimeError('failed window, G evidence retained '+result['receipt_sha256']) from exc
    return snapshot(trial,'retired',info)


def local_media(fetch):
    """These counters survive even when admission or a later paired gate fails."""
    import media_evidence as m
    import tx_handoff as h
    cmd=m.methods(fetch('media-methods'))
    rev=m.request(fetch('media-control'))
    opening=g.native_open_record(fetch('native-open'))
    paths=g.host_path_record(fetch('host-paths'),guarded=True)
    ap=m.local_audio(fetch('local-audio'))
    fg,extra=m.endpoint_result(fetch('media'),cmd,ap,opening,paths)
    first=m.icb(fetch('first-icb'))
    tx=m.first_tx_icb(fetch('first-tx-icb'),paths)
    trace=m.boundary(fetch('media-boundary'),ap,fg) if fg and any(fetch('media-boundary')) else None
    ledger=m.icb_accounting(trace,fg,first)
    # The parser uses the bounded prefix for the disposition check. Do not publish body bytes.
    if first:
        first={k:v for k,v in first.items() if k!='prefix'}
    seen=bool(trace and m.tx_handoff(tx,trace['identity'],fg))
    result=dict(**extra,first_icb=first,first_tx_icb=tx,boundary=trace,icb_accounting=ledger,
                first_tx_handoff=seen,fangge=fg,methods=cmd,reverse=rev,opening=opening,paths=paths,local_ap=ap)
    if not fg:
        return result
    completion=m.media_completions(fetch('media-completions'),paths,fg)
    handoff=h.decode_handoff(fetch('tx-handoff'),paths,fg,completion)
    dispatch=h.decode_dispatch(fetch('tx-dispatch'),handoff)
    result.update(media_completions=completion,tx_handoff=handoff,tx_dispatch=dispatch)
    try:
        order=h.decode_first_order(fetch('tx-first-order'),handoff,dispatch,completion)
        if order:
            need(seen and tx['psn']==order['calls'][0]['psn'],'first TX and order disagree')
        result.update(tx_first_order=order,order_observed=bool(order))
    except ValueError as exc:
        result.update(tx_first_order=None,order_observed=False,order_error=str(exc))
    return result


def t_stages(uart,owner):
    import ccm_selector as c
    points=c.follower_points(uart,*owner,version=2)
    packets=c.follower_packets(uart,version=2)
    need(points.get('mask') and packets['tx'] is not None and packets['rx'] is not None and
         tuple(packets[k] for k in ('generation','epoch','acb','iob'))==owner,'missing or crossed T v2 samples')
    return points,packets


def join_media(fetch,uart,local,*,ac2=False):
    """Use the public CM choice and the same authenticated B0/B2 transaction for every join."""
    import auth_choice as auth
    import ccm_evidence as ce
    import ccm_selector as c
    import media_evidence as m
    from iob_control_evidence import link_setup_observation
    report,ctrl,tx,plan,sync=m.paired_media(fetch,uart)
    need(ctrl['protected'],'unverified encrypted parent')
    fg=local['fangge']
    b=report['binding']
    gates=report['fangge']
    need(fg and fg==gates['endpoint'] and gates['paths']==local['paths'] and
         gates['handoff']==local['tx_handoff'] and gates['dispatch']==local['tx_dispatch'] and
         gates['completed']==local['media_completions'],'local and paired endpoint disagree')
    cmd,rev,ap=local['methods'],local['reverse'],local['local_ap']
    paths,opening=local['paths'],local['opening']
    attributable='before_start' not in fg or (m.unique_start_slot(rev) and m.reverse_after_issue(cmd,rev))
    same=bool(attributable and rev and cmd and fg['member']==paths.get('handle') and
         fg['conn']==cmd['conn']==rev['conn']==rev['request_conn']==paths.get('connection')==
         opening.get('connection')==ap.get('conn') and fg['generation']>0 and
         fg['generation']==cmd['generation']==rev['generation']==rev['request_generation']==paths.get('generation')==
         opening.get('generation')==ap.get('generation') and
         (ap.get('set'),ap.get('slot'),ap.get('member'),ap.get('method'))==
         (paths.get('set'),paths.get('label'),fg['member'],rev['method']) and ap.get('associated')==3 and
         not ap.get('failed') and rev['token'] and rev['last_id']==rev['request_id'])
    lead=m.rx_lead(fetch('rx-lead'),fg)
    group=m.group_install_points(fetch('install-check'),b,lead,fg,sync)
    link=link_setup_observation(uart,b,plan,sync,group)
    clock=m.media_clock(fetch('media-clock'),rev,local['boundary'])
    rate=m.member_rate(fetch('member-rate'),b,clock)
    counters=m.member_counter_samples(fetch('member-samples'),group,b,rate['selected_hz'])
    prefix,suffix=auth.split_history(fetch('member-history'),1)
    history,queue=m.member_queue(prefix,b,group,lead,fg,local['first_tx_icb'],local['tx_handoff'],
                                 local['tx_dispatch'],version=1)
    proof=auth.member_auth(suffix,m.decode_services(fetch('services')),b,group,counters,queue,local['first_tx_icb'])
    if ac2:
        import ac2_evidence
        choice=ac2_evidence.require_ac2_selected(uart)
    else:
        choice=auth.require_ac1_selected(uart)
    o=link['record']
    owner=tuple(o[k] for k in ('generation','epoch','acb','iob'))
    leader=c.member_points(fetch('ccm-selector'),b,proof,group)
    follower,packets=t_stages(uart,owner)
    checks=dict(suite_binding=choice['generation']==o['generation'] and choice['acb']==o['acb']==b['t_acb'],
                suite_both_ac1=proof['indication']==auth.choice(1,0))
    pair=dict(suite_t=choice,member_auth=proof,fangge_checks=checks,owner=owner)
    if ac2:
        checks['suite_both_ac2']=proof['indication']==auth.choice(2,0)
        suite=ac2_evidence.compare_suite(pair,leader,follower,packets)
    else:
        suite=ce.compare_suite(pair,leader,follower)
    checks.update(open_member=bool(opening.get('opened') and opening.get('member_up') and
                                   not opening.get('invalid') and not opening.get('pending')),
                  dual_path=bool(paths.get('ready') and not paths.get('conflicts')),
                  same_member=same,start_reply=m.start_reply(cmd,paths),
                  reverse_start=bool(attributable and rev and rev['request']=='030102' and rev['posted_ok']==1 and
                                     rev['actions']==1 and not rev['failed'] and not rev['expired']),
                  source_order=bool(lead['complete']),installation_observed=group['complete'],
                  paired_observation=link['t_matches_at_samples'],first_order=local.get('order_observed') is True,
                  first_accepted_queue=proof['first_accepted_queue'] is not None,
                  source=bool(cmd and cmd['ran'] and fg['streaming']==3 and fg['generated']==fg['accepted']==300
                              and fg['balanced'] and fg['source_elapsed_us'] and fg['source_elapsed_us']>=3000000
                              and not (fg['no_credit'] or fg['sdk_reject'] or fg['expired'])),
                  callbacks=bool(fg['balanced'] and fg['icb']['delivered']==fg['valid']==300 and
                                 not any(fg[k] for k in ('invalid','repeat','full','late','cancelled'))),
                  consumption=m.complete_sink(fg),
                  stop=bool(cmd and cmd['stopped'] and cmd['remote_stop'] and cmd['closed'] and
                            cmd['stop']==dict(rc=0,responses=1,value='040201000200')),
                  retired=bool(fg['retired'] and ap.get('retired') and paths.get('confirmed')
                               and paths.get('retired') and opening.get('released') and
                               opening.get('member_retired') and not fg['fault']),
                  credit_snapshot=bool(all(fg['available'][k] for k in
                                       ('initial_credit','stop_credit','final_credit')) and
                                       fg['initial_credit']==fg['stop_credit']==fg['final_credit']>0),
                  member_credit=bool(gates['completed'] and gates['completed']['balanced']))
    return dict(binding={k:v for k,v in b.items() if k not in ('peer','b2')},owner=owner,
                normal_release=report['normal_release'],terminal_loss=m.terminal_loss(gates,ctrl['controller']),
                fault_owners=gates['owners'],credit_tail=gates['tail'],loss_tail=gates['loss'],
                ws63_pools=report['ws63_pools'],fangge_checks=checks,suite=suite,g_points=leader,t_points=follower,
                t_packets=packets,group_install=group,link_setup=link,member_auth=proof,
                member_queue=queue,member_history=history,rx_lead=lead,member_counters=counters,
                member_rate=rate,media_clock=clock,tx_selection=tx)


def analyse(fetch,active,*,ac2=False):
    import media_evidence as m
    out=dict(diagnostic_only=True,performance_eligible=False,media_pass=None,rf_assessed=False,
             independent_mic=None,same_boot_reuse=False,errors={})
    try:
        ws=m.ws63(active)
        out.update(ws63=ws,ws63_checks=m.follower_checks(ws,require_rxpd=True))
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        out['errors']['T']=str(exc)
    try:
        out.update(local_media(fetch))
        if out.get('order_error'):
            out['errors']['order']=out['order_error']
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        out['errors']['G']=str(exc)
    if 'G' not in out['errors']:
        try:
            out.update(join_media(fetch,active,out,ac2=ac2))
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            out['errors']['joint']=str(exc)
    return out


def bind_labels(uart, offset, plan, tx):
    """Read only labels owned by the same T boot and installed member."""
    import rx_edge
    need(type(offset) is int and 0 <= offset < len(uart) and
         not any(token in uart[:offset] for token in (b'RX_EDGE',b'RX_LABEL',b'RX_GUARD')),
         'RX observations before selected boot')
    mapped=rx_edge.replay_window(uart[offset:],plan)
    owner=mapped['identity']
    need(tx and (owner['parent'],owner['child'],owner['handle'])==
         (tx['scope']['parent'],tx['epoch'],tx['handle']),'different RX and TX installation')
    return mapped['rx_labels']


def decode(trial,info):
    og=outdir(trial,'retired')
    uart,offset,quiet=t_window(trial)
    receipt=get(og/'result.json')
    fields(receipt,**info,stage='retired',snapshot_exit=0,snapshot_verified=True,t_quiet=quiet,
           **raw_witness(trial,'retired'))
    verified=False
    if receipt['confirmed']:
        if trial==BMIC:
            bmic.retired(sys.modules[__name__])
        fields(receipt,g_parent_down=True,same_boot_reuse=False)
        no_abort(trial)
        fields(receipt,**window_witness(trial,info,uart,offset))
        need(quiet=='connected_then_disconnected','incomplete T parent')
        verified=True
    need(not any(token in uart[:offset] for token in
             (b'CCM_SELECTOR_RETIRED',b'CCM_PD ',b'CCM_BLOCK ',b'QUERY_SUITE_')),'T metadata before reset')
    def fetch(name):
        return read(og/(name+'.bin'))
    result=analyse(fetch,uart[offset:],ac2=trial in stock.PROFILES or trial in (MEMBER,ORDER,BMIC,INPUT))
    if trial in (MEMBER,ORDER,BMIC,INPUT):
        from early_owner import observe_peer
        result.update(observe_peer(fetch,uart[offset:],result,result))
        result['errors'].update(result['peer_errors'])
    if trial in (RX_LABEL,MEMBER,ORDER,BMIC,INPUT) and verified:
        try:
            need('record_decode_error' not in receipt,'incomplete retired G snapshot')
            result['rx_labels']=bind_labels(uart,offset,get(trial/'plan.json'),result.get('tx_selection'))
            need(result['rx_labels']['complete'],'incomplete RX label samples')
        except (ValueError,KeyError,IndexError,TypeError) as exc:
            result['errors']['rx_labels']=str(exc)
    result.update(trial=trial.name,window_verified=verified,plan_sha256=info['plan_sha256'],
                  g_receipt_sha256=sha(og/'result.json'),t_receipt_sha256=sha(trial/'observe/result.json'))
    if not verified:
        result['errors']['window']=receipt.get('window_error','failed window')
    return result


def operation(trial,stage):
    need(trial==BMIC or stage in ('check','decode'),'closed hardware window')
    proof=static_check(trial)
    if stage=='check':
        if (trial/'plan.json').exists():
            proof.update(plan(trial))
        return proof
    if stage=='isolate':
        return stock.isolation_boot(sys.modules[__name__],trial)
    base=plan(trial)|prior(trial)|g_install(trial)
    if stage=='idle':
        no_abort(trial)
        absent(trial,'hi3372-boot-records','observe','observed-3372','passive-transition','readback309','flash309')
        return snapshot(trial,'idle',base)
    info=board_inputs(trial,base)
    if stage=='window':
        no_abort(trial)
        absent(trial,'observe','observed-3372')
        return observe(trial,info)
    if stage=='retired':
        return retire(trial,info)
    need(stage=='decode','unsupported stage')
    return decode(trial,info)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('check','isolate','idle','window','retired','decode'))
    cli.add_argument('trial',type=Path)
    args=cli.parse_args()
    trial=args.trial.absolute()
    need(trial in (TRIAL,AC2,GUARD,RECEIPT,RX_LABEL,MEMBER,ORDER,BMIC,INPUT) and trial.resolve()==trial,'wrong media trial')
    need(trial==BMIC or args.stage in ('check','decode'),'archived windows are read only')
    if args.stage in ('check','decode'):
        result=operation(trial,args.stage)
    else:
        need(Path.cwd()==ROOT,'run from repository root')
        os.umask(0o077)
        with SELF.open('rb') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:
                result=operation(trial,args.stage)
            except BaseException as exc:
                out=outdir(trial,args.stage)
                if (args.stage=='idle' and (out/'idle-operation.json').is_file() and
                    not (out/'result.json').is_file()) or (args.stage=='retired' and
                    (out/'window.json').is_file() and not (out/'result.json').is_file()):
                    abort(trial,args.stage,exc)
                raise
    print(json.dumps(result,indent=2))
    if args.stage=='decode' and result['errors']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
