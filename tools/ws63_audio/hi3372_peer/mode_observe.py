#!/usr/bin/env python3
"""One parent-only G/T observation for each exact signed pair. No flash, IQ login or service commands."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

SELF = Path(__file__).resolve()
TCL = SELF.with_suffix('.tcl')
ROOT = next(x for x in SELF.parents if (x/'tools/ws63_audio/hi3372_peer').is_dir())
TOOLS = ROOT/'tools/ws63_audio'
ART = ROOT/'artifacts/ws63-audio'
SETUP = ART/'hi3372-protection-setup-20261217'
T_BUILD = ART/'build-fangge-parent-probe-309-20261217'
PIN_IQ = '081161f1c99465fc31358cc7d6c61dc3fd89c87365f7aeddbcf1059df709f5d4'
IQ_DIR = TOOLS if SELF.parent == TOOLS/'hi3372_peer' else ART/'hi3372-mode-iq-20261217/source'
if hashlib.sha256((IQ_DIR/'passive_transition.py').read_bytes()).hexdigest() != PIN_IQ:
    raise ValueError('parent-only receiver revision required')
sys.path[:0] = [str(IQ_DIR), str(TOOLS), str(TOOLS/'hi3372_peer')]
import passive_transition as iq
import observe_3372 as g
import observe_309 as t
from rom_handshake import P2
from coupler_rf import mapping

TRIALS = iq.MODE_TRIALS
FIRST = ART/'hi3372-protection-integrity-20261217'
SIGNED = ('a0589223995baca5ea662ff30645768a8f5a6f85c54abce0e63d2af025de7f56',
          'b0e9f44a782c5c1d503e923a8a9eefe96930fa0cafd97069d2b17ab279f19343')
ELF = ('7354e1af17744082f8feb282aaeb99a3d49d37e98941eed7cf880b86af57c3e1',
       'fb046198bda132abeed12e204948e961eaf57444b59d704587da4724702e0a8b')
T_SIGN = 'c644cf11af5ce0e0b8d8466a225290b059fff99d41b316e9db7626333b9595ee'
T_ELF = 'b837986bfa5ea649a6439216ce615e868e5dae2cfc0199bf03be166ea51448b5'
T_FLASH = '7664177da92c3995245b170b08864a4210ed39e530f7e00414d730d8d3662456'
T_SIZE = 0x3c6000 - 0x230000
G_SIZE = 296 * 4096
FULL = ('c650dbd465d7bb4dd248262785285fe6b402fc2a2ea43b0b266e6a06082cb697',
        '983ca6fef96a8729cceed6af7ffa5105ca473043c6f2815c94d12f6c26a2e0a3',
        '376e14e3008e50409f497296c87a342bf64b8ff8ba5b7c6f402c4b05303c1b39')
G_ADDRESS, T_ADDRESS = 'eeef339b8d5c', '026300000309'
U = 0xffffffff
OBJECTS = dict(discovery=(0x6000e698,2252), connection=(0x60006bcc,96),
               **{'native-parent':(0x6000790c,44), 'parent-protection':(0x60006b2c,160),
                  'protection':(0x600046cc,48)})
PINS = {
    g.BIN/'openocd':'c5c3d4dc478e5bc75d2d00bf27df719bfd8cfc9df0ce67408a2a0fce8c54c728',
    g.BIN/'cmsis-dap.cfg':'5ed9c067fe55b6c0ea04a8d9c1dd078a6afd4b8cafafcde39da211bcc175c657',
    g.SDK/'opensource/openocd/tcl/target/hi3372.cfg':'b477ca67e6ac261b7ade967d6a665500dd7e8e7db5012037f3090ca7a2ba8ebf',
    t.HS/'openocd':'ae5b8790166dee65b170d6e9eed78f062ed97532cfe6b6082ff66ac4494f7228',
    t.HS/'ws63.cfg':'b08f077260426dcad829dca1e9cb4d08955c7ccdf9a777453aa3060b9a8ff100',
    t.HS/'jlink.cfg':'a3f2d75edf6acb0b2c0f36067b429294e3ea52fc9623f390a2160579b2ff42fd',
    TOOLS/'configs/devices-coupler-rf.json':'db3e47d2e7bd318d20bfe777050b67c508d05923639d798992777adf490d10fc',
    TOOLS/'hi3372_peer/observe_309.py':'c8888282700d5cc110df5ee0e969ef1f1b08d3d03afee61f4afed01e39c0657e',
    TOOLS/'hi3372_peer/observe_3372.py':'b6c9c25888fcc139b5108c1b949ad9328cf666012ecfc05543a139cda1388909',
    TOOLS/'hi3372_peer/loader_boot.py':'2653918a6718eb7a46fa8204ff92cc9c2caebfdbe82f56b66c9e51bb467da064',
    TOOLS/'hi3372_peer/rom_handshake.py':'df3066035ac4024c80d23c6762e73049823cf9fd35cf677a73ce0920d59cfe2f',
    TOOLS/'hardware_session.py':'c3cf4883e44fb15871c09723c230d5adf82d7812f1b2ef14e51e84d42b2fe607',
    TOOLS/'control_campaign.py':'3c67919f4465a52f471b30f6ba16466009bc7977364d506ca749a931633cb612',
}
sha, once = iq._sha, iq._once


def need(ok, detail):
    if not ok:
        raise ValueError(detail)


def read(path):
    return iq._file(path).read_bytes()


def get(path):
    return json.loads(read(path))


def same(values, **expected):
    return all(type(values.get(k)) is type(v) and values[k] == v for k,v in expected.items())


def check_fields(values, **expected):
    bad = [k for k,v in expected.items() if not same(values, **{k:v})]
    need(not bad, 'unexpected fields ' + ', '.join(bad))


def clean_env(**extra):
    return dict(PATH=os.environ['PATH'], LANG='C', LC_ALL='C', **extra)


def destination(trial, stage):
    return trial/('observed-3372' if stage == 'boot' else 'mode-'+stage)


def environment(trial, stage):
    mode = TRIALS[trial.name]
    return clean_env(READOUT=str(destination(trial,stage)), MODE_ID=str(mode),
                     PEER_STAGE=stage, MODE_SIGNED=SIGNED[mode])


def preflight_tcl(trial, stage):
    result = subprocess.run(['tclsh',str(TCL)], env=dict(environment(trial,stage),MODE_PREFLIGHT='1'),
                            text=True, capture_output=True, timeout=5)
    need(result.returncode == 0 and not result.stderr and
         result.stdout.strip() == f'MODE_VALID {stage} {TRIALS[trial.name]} 15', 'pre-init Tcl rejected')
    return result.stdout.strip()


def static_check(trial):
    mode = TRIALS[trial.name]
    need(trial == ART/trial.name and Path(iq.__file__).resolve() == IQ_DIR/'passive_transition.py'
         and sha(iq.__file__) == PIN_IQ and iq.ROOT == g.ROOT == t.ROOT == ROOT, 'unexpected observer tree')
    for path,digest in PINS.items():
        need(hashlib.sha256(path.read_bytes()).hexdigest()==digest, 'changed input '+str(path))
    need(g.PROBE == 'F35E19CFB4F465E2EED7E97A8CEE09F0' and t.SERIAL=='23121309', 'wrong board identity')
    release = SETUP/f'g{mode}-initial'
    elf, signed = release/'application.elf', release/'application_signed.bin'
    need(sha(elf)==ELF[mode] and sha(signed)==SIGNED[mode] and signed.stat().st_size==1145376,
         'wrong G release')
    manifest = get(release/'manifest.json')
    check_fields(manifest, target_309_address_sdk_order=T_ADDRESS, parent_protection=dict(
        version=1, mode=mode, mic=True, parent_interval_ticks=80, ssap=False, media=False))
    symbols = subprocess.check_output(['readelf','-sW',str(elf)],env=clean_env(),text=True,timeout=15)
    script = read(TCL).decode()
    for obj,(address,size) in OBJECTS.items():
        part = '' if obj=='discovery' else obj.replace('-','_')+'_'
        rows = re.findall(r'(?m)^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+\S+\s+\d+\s+hi3372_pcm_'
                          +part+r'record$',symbols)
        need(rows==[(f'{address:08x}',str(size))] and script.count(f'{obj} {address:#x} {size}\n')==1,
             'G record address mismatch '+obj)
    del symbols
    refs=g.local_feature_image_witnesses(read(signed),g.BMIC_CONTROLLER.read_bytes())
    return dict(trial=trial.name,mode=mode,signed_sha256=SIGNED[mode],elf_sha256=ELF[mode],
                controller_sha256=g.HI3372_CONTROLLER_PIN,mode_g_entry_sha256=sha(TCL),
                mode_t_entry_sha256=sha(SELF),objects=OBJECTS,code_info={k:len(v) for k,v in refs.items()},
                tcl=[preflight_tcl(trial,s) for s in ('idle','boot','retired')])


def plan(trial):
    proof = iq._mode_inputs(trial,TCL,SELF)
    return dict(trial=trial.name,mode=TRIALS[trial.name],plan_sha256=proof['plan_sha256'],
                mode_g_entry_sha256=proof['g_entry_sha256'],mode_t_entry_sha256=proof['t_entry_sha256'])


def g_install(trial):
    mode = TRIALS[trial.name]
    proof,boot = trial/'flash3372',trial/'first-boot'
    before,after = read(proof/'before.bin'),read(proof/'after.bin')
    for p in (proof/'events.jsonl',proof/'rx.uart',proof/'tx.uart',boot/'tx.bin',boot/'rx.uart',boot/'result.json'):
        iq._file(p)
    candidate=read(SETUP/f'g{mode}-initial/application_signed.bin')
    need(len(after)==len(before)==G_SIZE and after==candidate+before[len(candidate):] and
         hashlib.sha256(candidate).hexdigest()==SIGNED[mode], 'G full image or preserved tail mismatch')
    g.verify_loader_receipt(proof,before,after,G_SIZE)
    digest=sha(proof/'after.bin')
    need(digest==FULL[mode] and sha(proof/'before.bin')==FULL[mode+1], 'wrong G predecessor or full readback')
    release=SimpleNamespace(full=digest,span=G_SIZE,layout='parent-mode')
    boot_rx=g.normal_boot(boot,proof,release)
    check_fields(get(boot/'result.json'),same_session_install_readback=True,reset_issued=True,
                 reset_acknowledged=True,capture_full=False)
    return dict(flash_sha256=digest,previous_sha256=sha(proof/'before.bin'),signed_sha256=SIGNED[mode],
                boot_rx_sha256=boot_rx,boot_sha256=sha(boot/'result.json'),events_sha256=sha(proof/'events.jsonl'))


def t_install(trial):
    out=trial/'readback309'
    image=read(T_BUILD/'ws63-audio-sign.bin')
    need(sha(T_BUILD/'ws63-audio.elf')==T_ELF and sha(T_BUILD/'ws63-audio-sign.bin')==T_SIGN and
         len(image)==1661184 and read(out/'application.bin')==image.ljust(T_SIZE,b'\xff') and
         sha(out/'application.bin')==T_FLASH,'T application identity or erased pad mismatch')
    result=get(out/'result.json')
    check_fields(result,trial=trial.name,original_309_deployment=FIRST.name,openocd_exit=0,
        serial=t.SERIAL,scope=[0x230000,0x3c6000],bytes_read=T_SIZE,
        signed_image_length=len(image),same_signed_image=True,erased_pad=True,whole_range_matches=True,
        sha256_read=T_FLASH,cpu_running_before_and_after=True,plan_sha256=sha(trial/'plan.json'),
        log_sha256=sha(out/'openocd.log'))
    token='PARENT_PROBE_AP1='+result['plan_sha256']+'-'+result['nonce']
    need(re.fullmatch('[a-f0-9]{32}',result['nonce']) and
         read(out/'openocd.log').splitlines().count(token.encode())==1,'unbound T AP1 receipt')
    return dict(t_result_sha256=sha(out/'result.json'),t_flash_sha256=T_FLASH,t_signed_sha256=T_SIGN)


def decode_g(out):
    raw={k:read(out/(k+'.bin')) for k in OBJECTS}
    need(all(len(raw[k])==size for k,(_,size) in OBJECTS.items()),'incomplete G evidence')
    scan=g.decode_discovery(raw['discovery'])
    # Retain the full raw files, but publish no unrelated discovery bodies in the summary.
    scan['reports']=[r for r in scan['reports'] if r['address_sdk']==T_ADDRESS]
    request=dict(zip(('magic version size generation handle mode armed calls selected returned invalid revoked').split(),
                     struct.unpack('<12I',raw['protection']),strict=True))
    parent=struct.unpack('<40I',raw['parent-protection'])
    diag=dict(zip(('magic version size generation handle mode phase active initial_pair role_rc role pair_rc '
                   'paired pair_status authenticated auth_status crypto kdf auth_mode stale wait_ms hold_ms '
                   'down retired issue').split(),parent[:25],strict=True))
    diag['points']=[dict(zip('state protect_first protect_last selector_first selector_last'.split(),
                             parent[i:i+5],strict=True)) for i in range(25,40,5)]
    return dict(scan=scan,connection=g.decode_connection(raw['connection']),
                native=g.native_parent_record(raw['native-parent']),request=request,parent=diag)


def check_g(data,mode,stage):
    scan,c,n,q,p=(data[k] for k in ('scan','connection','native','request','parent'))
    check_fields(scan,completed=True,callbacks_accounted=True,stack_enabled_callback=True,
                 scan_requests_accepted=True,scan_started_callback=True,scan_stopped_callback=True)
    check_fields(scan['header'],version=2,device_cb_rc=0,discovery_cb_rc=0,param_rc=0,enable_rc=0,
                 states=1,disable_events=1,overflow=0,invalid=0)
    check_fields(c,register_rc=0,cancel_rc=U,pair_reject_rc=U,pair_requests_rejected=0,connect_timeout=0,
                 cleanup_timeout=0,unmatched_callbacks=0,address_type=0)
    check_fields(q,magic=0x50525131,version=1,size=48,armed=0,invalid=0)
    check_fields(p,magic=0x50525031,version=1,size=160,mode=mode,active=0,issue=0,stale=0)
    if stage=='idle':
        need(not scan['reports'] and n=={'initialized':False},'G detected target before planned window')
        check_fields(c,phase_name='no_match',slot=U,connect_rc=U,disconnect_rc=U,generation=0,
                     connected=0,disconnected=0,conn_id=U,connected_generation=0,pair_state_at_connect=U,
                     disconnect_id=U,disconnect_reason=0,address_sdk='000000000000')
        check_fields(q,generation=0,handle=0,mode=0,calls=0,selected=0,returned=0,revoked=0)
        check_fields(p,phase=0,generation=0,handle=U,initial_pair=U,role_rc=U,role=U,pair_rc=U,
                     paired=0,pair_status=U,authenticated=0,auth_status=U,crypto=U,kdf=U,auth_mode=U,
                     wait_ms=0,hold_ms=0,down=0,retired=0)
        need(not any(any(row.values()) for row in p['points']),'unexpected early protection sample')
        return
    need(stage=='retired','unsupported G sample phase')
    check_fields(c,phase_name='disconnected',generation=1,connect_rc=0,disconnect_rc=0,connected=1,
                 disconnected=1,conn_id=1,connected_generation=1,pair_state_at_connect=1,
                 disconnect_id=1,address_sdk=T_ADDRESS)
    need(any(same(r,slot=c['slot'],address_type=0,data_status=0,address_sdk=T_ADDRESS)
             for r in scan['reports']),'G selected no matching 309 slot')
    check_fields(n,initialized=True,generation=1,set_rc=0,role_rc=0,connection=1,role=0,
                 min_interval=80,max_interval=80,supervision=508,scan_interval=32,scan_window=32,
                 gt_negotiate=1,initiate_phys=1)
    check_fields(q,generation=1,handle=1,mode=mode,calls=1,selected=1,returned=1,revoked=1)
    check_fields(p,generation=1,handle=1,phase=4,initial_pair=1,role_rc=0,role=0,pair_rc=0,paired=1,
                 pair_status=0,authenticated=1,auth_status=0,crypto=1,kdf=1,auth_mode=0,
                 hold_ms=500,down=1,retired=1)
    need(p['wait_ms']<=10000 and p['wait_ms']%10==0,'invalid G wait budget')
    for i,row in enumerate(p['points']):
        protect=(0xc00 if mode else 0xf00) if i else 0
        check_fields(row,state=1,protect_first=protect,protect_last=protect,
                     selector_first=row['selector_last'] if not i else 0x1400)
        need(row['selector_first']==row['selector_last'],'unstable G selector')


def g_log(out,stage):
    path=out/'openocd.log'
    text=read(path).decode(errors='replace')
    good='authenticated 1 allrunning 1'
    need(text.splitlines().count('PEER_STAGE_OK='+stage)==1 and
         len(re.findall('(?m)^BEFORE=.*'+good,text))==1,'G not authenticated/running at entry or completion absent')
    if stage=='boot':
        need(len(re.findall('(?m)^PMU=.*request_sent 1$',text))==1 and
             len(re.findall('(?m)^BOOT_SAMPLE_[0-9]=.*'+good,text))==2,'G PMU or post-boot confirmation missing')
    else:
        need('PMU=' not in text and len(re.findall('(?m)^AFTER=.*'+good,text))==1,
             'G post-read return to running unconfirmed')
    return sha(path)


def raw_witness(trial,stage):
    out=destination(trial,stage)
    expected=g.local_feature_image_witnesses(read(trial/'flash3372/after.bin'),g.BMIC_CONTROLLER.read_bytes())
    for key,data in expected.items():
        need(read(out/(key+'-live-code-info.bin'))==read(out/(key+'-expected-code-info.bin'))==data,
             'G live code-info mismatch '+key)
    # Scan report tuples persist as JSON arrays. Compare in the persisted representation.
    return dict(records=json.loads(json.dumps(decode_g(out))),openocd_sha256=g_log(out,stage),
                raw_sha256={k:sha(out/(k+'.bin')) for k in (*OBJECTS,'acpu-live-code-info','bt-live-code-info')})


def stopped(trial,stage,info):
    out=destination(trial,stage)
    row=get(out/'result.json')
    check_fields(row,stage=stage,confirmed=True,**info,**raw_witness(trial,stage))
    check_g(row['records'],info['mode'],stage)
    return sha(out/'result.json')


def probe_args(trial,stage):
    out=destination(trial,stage)
    return g.probe_command(out/'openocd.log',TCL),environment(trial,stage)


def snapshot(trial,stage,info):
    out=destination(trial,stage)
    out.mkdir(mode=0o700)
    result=dict(**info,stage=stage,confirmed=False)
    try:
        g.require_free_retired_probe()
        for name,data in g.local_feature_image_witnesses(read(trial/'flash3372/after.bin'),
                                                         g.BMIC_CONTROLLER.read_bytes()).items():
            with (out/(name+'-expected-code-info.bin')).open('xb') as f:
                f.write(data)
        args,env=probe_args(trial,stage)
        once(out/'operation.json',dict(**result,monotonic_ns=time.monotonic_ns()))
        with (out/'console.log').open('xb') as log:
            # Let the stock release/restore sequence finish, even after a read failure.
            with subprocess.Popen(args,env=env,stdout=log,stderr=subprocess.STDOUT) as proc:
                result['returncode']=proc.wait(timeout=30)
        need(result['returncode']==0,'G readout command failed, inspect log for release')
        result.update(raw_witness(trial,stage))
        check_g(result['records'],info['mode'],stage)
        g.require_free_retired_probe()
        result['confirmed']=True
    except BaseException as exc:
        result['failure']=str(exc)
        raise
    finally:
        once(out/'result.json',result)
    return dict(stage=stage,confirmed=True,flash_sha256=info['flash_sha256'],receipt_sha256=sha(out/'result.json'))


ADV_OK=b'[ACore] sle adv cbk in, event:3 status:0'
REMOVED=b'[ACore] sle adv cbk in, event:5 status:0'
NO_SERVICE=(b'FAIL ',b'DEVICE_SERVER_REJECT ',b'BOUND ',b'QUERY_SOURCE_BOUND ',b'QUERY_SUITE_SELECTED ',
            b'QUERY_NATIVE_AUTH_READY ',b'QUERY_NATIVE_OPEN_ARMED ',b'INFO ',b'SERVICE_DB_WIRE ',
            b'METHOD_COMPLETE ',b'FAULT_CONTROL_RETIRED ',b'PCM_CONFIG_SERVE ')


def t_guard(data):
    need(len(data)<=65536 and data.count(iq.MODE_BOOT)<=1 and data.count(iq.ANNOUNCE)<=1 and
         data.count(ADV_OK)<=1 and data.count(b'[AUDIOCTRL] CONNECTION id=')<=2,
         'T capture overflow, repeated reset, announcement or connection')
    need(not any(b'[AUDIOCTRL] '+tag in data for tag in NO_SERVICE)
         and not any(x in data for x in (b'[AUDIOPCM] START ',b'[AUDIOPCM] OPEN ',b'APP|exception:',b'Load access fault')),
         'T fault, foreign peer, SSAP service or media activity')


def t_ready(data,offset):
    t_guard(data)
    need(b'[AUDIOCTRL] CONNECTION id=' not in data and REMOVED not in data,'early T connection or removal')
    boot=data.find(iq.MODE_BOOT,offset)
    request=data.find(iq.ANNOUNCE,offset)
    if request<0 or ADV_OK not in data[offset:]:
        return None
    need(offset<=boot<request<data.index(ADV_OK) and
         b'[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=1 query=1c07 status=0 masks=01010302 readback=1 irq=0'
         in data[boot:request] and b'[AUDIOCTRL] READY node=2 ' in data[boot:request] and
         b'[AUDIOCTRL] PREBIND_WATCH generation=1 irq=0' in data[boot:request],
         'T not ready on single fresh protected boot')
    return request


def t_records(data,offset):
    t_guard(data)
    positions={}
    def fields(name,count=1):
        tag=b'[AUDIOCTRL] '+name.encode()+b' '
        rows=re.findall(rb'(?m)^'+re.escape(tag)+rb'([^\r\n]+)\r?\n',data[offset:])
        need(len(rows)==count==data.count(tag),f'expected {count} complete {name} rows')
        positions[name]=data.index(tag,offset)
        result=[]
        for row in rows:
            items=row.decode('ascii').split()
            values={}
            for item in items:
                k,sep,v=item.partition('=')
                need(sep and k not in values and v, 'duplicate or truncated '+name)
                values[k]=int(v) if re.fullmatch(r'-?[0-9]+',v) and k!='address' else v
            result.append(values)
        return result if count!=1 else result[0]
    conn=fields('CONNECTION',2)
    named=('LLCP_BOUND QUERY_NATIVE_AUTH_ARMED PREBIND_RETIRED TM_RETIRED CONNECTION_RETIRED '
           'HCI_QUEUE_RETIRED SECURITY_HCI_RETIRED PARTIAL_CONTROL_RETIRED SECURITY_CRYPTO_EPOCH_RETIRED '
           'PARENT_MATERIAL_RETIRED PARENT_AUTH_RETIRED PARENT_MODE PARENT_MODE_END '
           'DEVICE_SERVER_HANDOFF QUERY_MTU_END QUERY_RESPONDER_END').split()
    out={key:fields(key) for key in named}
    cuts=t.label_status_boundaries(data,offset)
    need('connected' in cuts and 'disconnected' in cuts,'no matched T connection lifecycle')
    request=t_ready(data[:cuts['connected']],offset)
    need(request is not None and data.count(REMOVED)==1 and
         cuts['connected']<data.index(REMOVED)<positions['LLCP_BOUND']<positions['QUERY_NATIVE_AUTH_ARMED']
         <cuts['disconnected']<positions['PREBIND_RETIRED']<positions['PARTIAL_CONTROL_RETIRED']
         <positions['PARENT_AUTH_RETIRED']<positions['PARENT_MODE']<positions['PARENT_MODE_END']
         <positions['DEVICE_SERVER_HANDOFF']<positions['QUERY_RESPONDER_END'], 'T event order differs')
    return dict(rows=out,connections=conn,boundaries=cuts,announcement=request)


def check_t(rows,mode):
    c,d=rows['connections']
    check_fields(c,state=1,reason=0,irq=0)
    cid=c['id']
    check_fields(d,state=2,id=cid,irq=0)
    r=rows['rows']
    acb=r['LLCP_BOUND']['acb']
    check_fields(r['LLCP_BOUND'],role=1,generation=1)
    check_fields(r['QUERY_NATIVE_AUTH_ARMED'],generation=1,conn=cid,acb=acb,enc=0,
                 protection=0,initiator=0,irq=0)
    check_fields(r['PREBIND_RETIRED'],generation=1,queued=0,delivered=0,discarded=0,irq=0)
    # ws63_native_ssap.c accounts native TM work while the connection is merely watched.
    # The two counters are cumulative; a nonzero difference is never an idle queue.
    tm=r['TM_RETIRED']
    need(type(tm.get('queued')) is int and 0<=tm['queued']<2**32, 'invalid TM lifetime count')
    check_fields(tm,generation=1,delivered=tm['queued'],discarded=0,cancelled=0,rejected=0,irq=0)
    check_fields(r['CONNECTION_RETIRED'],submitted=2,completed=2,rejected=0,pending=0,faults=0,irq=0)
    check_fields(r['HCI_QUEUE_RETIRED'],generation=1,acb=acb,pending=0,invalid=0,context_errors=0,irq=0)
    hci=r['HCI_QUEUE_RETIRED']
    if 'queued' in hci:
        check_fields(hci,executed=hci['queued'],discarded=0,cancelled=0,rejected=0)
    check_fields(r['SECURITY_HCI_RETIRED'],generation=1,command_pending=0,timer_pending=0,
                 command_faults=0,timer_faults=0,irq=0)
    check_fields(r['PARTIAL_CONTROL_RETIRED'],generation=1,conn=cid,acquired=8,pcm_attached=0,irq=0)
    check_fields(r['SECURITY_CRYPTO_EPOCH_RETIRED'],generation=1,acb=acb,binds=1,closed=1,retired=1,
                 foreign=0,denied=0,faults=0,irq=0)
    # This build cancels the never-authorized gate only on an actual parent disconnect.
    check_fields(r['PARENT_MATERIAL_RETIRED'],generation=1,fault=-9,cleared=1,irq=0)
    check_fields(r['PARENT_AUTH_RETIRED'],generation=1,fault=-9,notification_error=0,irq=0)
    check_fields(r['DEVICE_SERVER_HANDOFF'],version=2,generation=1,parent=cid,type=0,address=G_ADDRESS,
                 deferred=1,known_peer_only=1,radio_removed=1,irq=0)
    check_fields(r['QUERY_MTU_END'],version=1,events=0,present=0,foreign=0,conflict=0,irq=0)
    check_fields(r['QUERY_RESPONDER_END'],version=2,generation=1,conn=cid,state=98,down=1,
                 reason=d['reason'],pair_events=1,pair_status=0,auth_events=1,auth_status=0,auth_info=1,
                 foreign=0,primary_requests=0,invalid=0,first_control=0,irq=0)
    end=r['PARENT_MODE_END']
    check_fields(end,gen=1,pair=1,auth=1,cipher=1,kdf=1,invalid=0,foreign=0,retired=1,cleared=1,
                 gate=-9,attached=0,irq=0)
    p=r['PARENT_MODE']
    mask=0xc00 if mode else 0xf00
    check_fields(p,version=1,gen=1,conn=cid,acb=acb,first=mask,last=mask,selector=0x1400,end=0x1400,
                 changes=0,auth=1,irq=0)
    need(p['n']>=2 and p['span_ms']>0 and p['busy']>=0 and p['enc'] in (0,1) and
         end['indicated'] in (0,1),'missing or ambiguous T parent sample')
    # CM metadata and SM flags are independent observations. Never substitute them for SED or RF.


def abort(trial,stage,exc):
    try:
        once(trial/'mode-abort.json',dict(trial=trial.name,stage=stage,reason=type(exc).__name__,
             host_monotonic_ns=time.monotonic_ns()))
    except FileExistsError:
        pass


def free_boards():
    need(Path.cwd()==ROOT,'run from repository root')
    g.require_free_retired_probe()
    guard=ART/'hi3372-ccm-dual-window-20261216/check-owners.sh'
    need(sha(guard)=='21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7',
         'owner check changed')
    subprocess.run(['bash',str(guard)],check=True,env=clean_env(),timeout=10)


def no_abort(trial):
    need(not (trial/'mode-abort.json').exists() and not (trial/'mode-abort.json').is_symlink(),
         'protection observation cancelled')
    end=trial/'passive-transition/result.json'
    if end.exists():
        r=get(end)
        need(r.get('complete') is True and r.get('restored') is True and
             'failure' not in r and 'restore_failure' not in r,'IQ endpoint fault')


def reset_t(trial,session):
    out=trial/'observe'
    args=t.reset_command(t.HS,t.SERIAL,capture_boundary=True,coupler_rf=True)
    iq.require_armed(trial)
    with (out/'reset.log').open('xb') as log:
        with subprocess.Popen(args,env=clean_env(),stdout=log,stderr=subprocess.STDOUT) as proc:
            edge=t.held_reset_boundary(session,t.SERIAL,out/'reset.log')
            status=proc.wait(timeout=10)
    text=read(out/'reset.log')
    need(status==0 and text.count(b'CAPTURE_RESET_ASSERTED')==text.count(b'CAPTURE_RESET_RELEASED')==1,
         'T nRESET sequence not confirmed')
    return edge


def mark_events(out,data,offset,marks):
    for k,position in t.label_status_boundaries(data,offset).items():
        if k in marks:
            continue
        marks[k]=dict(uart_offset=position,host_unix_ns=time.time_ns(),host_monotonic_ns=time.monotonic_ns())
        iq.atomic(out/'label-status-boundaries.json',marks)
        if k=='disconnected':
            once(out/'label-status-parent-retired.json',marks[k])


def observe(trial,info):
    ot,og=trial/'observe',trial/'observed-3372'
    og.mkdir(mode=0o700)
    ot.mkdir(mode=0o700)
    st=dict(**info,serial=t.SERIAL,confirmed=False)
    sg=dict(**info,serial=g.PROBE,confirmed=False)
    before,raw,marks=bytearray(),bytearray(),{}
    try:
        args,env=probe_args(trial,'boot')
        gate=dict(**info,stage='before-init',tcl=preflight_tcl(trial,'boot'))
        once(og/'tcl-preflight.json',gate)
        once(og/'operation.json',dict(**gate,monotonic_ns=time.monotonic_ns()))
        session=t.Session(ot,coupler_rf=True)
        session.mapping={t.SERIAL:session.mapping[t.SERIAL]}
        need(session.mapping=={t.SERIAL:mapping()[t.SERIAL]},'foreign T UART mapping')
        (ot/'devices.json').write_text(json.dumps(session.mapping,indent=2)+'\n')
        free_boards()
        with g.p2_port() as fd, session, (og/'console.log').open('xb') as log:
            g.collect(fd,before,0)
            once(og/'armed.json',dict(**gate,armed_monotonic_ns=time.monotonic_ns(),uart=str(P2)))
            st['reset_boundary']=reset_t(trial,session)
            offset=st['reset_boundary']['offset']
            data=session.data[t.SERIAL]
            until=time.monotonic()+9
            while time.monotonic()<until:
                session.collect(.02)
                g.collect(fd,before,0)
                no_abort(trial)
                request=t_ready(data,offset)
                if request is not None:
                    break
            else:
                raise TimeoutError('T announce not ready for G')
            session.logs[t.SERIAL].flush()
            mark=once(ot/'announce-request.json',dict(serial=t.SERIAL,receipt_monotonic_ns=time.monotonic_ns(),
                      uart_offset=request,text=iq.ANNOUNCE.decode(),success_offset=data.index(ADV_OK,offset)))
            sg['marker']=mark
            start=iq.register_mode_g_start(trial)
            with subprocess.Popen(args,env=env,stdout=log,stderr=subprocess.STDOUT) as proc:
                sg.update(launch_return_monotonic_ns=time.monotonic_ns(),launch_return_unix_ns=time.time_ns(),
                          live_map_window_unix_ns=start['g_start_unix_ns'])
                # Passive drain remains active after a fault. No more commands or resets.
                failure=None
                until=start['g_start_monotonic_ns']+30_000_000_000
                while time.monotonic_ns()<until:
                    session.collect(.02)
                    g.collect(fd,raw,0)
                    mark_events(ot,data,offset,marks)
                    if failure is None:
                        try:
                            no_abort(trial)
                            t_guard(data)
                            need(proc.poll() in (None,0),'G boot command failed')
                            if proc.returncode==0 and 'openocd_sha256' not in sg:
                                sg['openocd_sha256']=g_log(og,'boot')
                        except Exception as exc:
                            abort(trial,'window',exc)
                            failure=exc
                sg['boot_returncode']=proc.wait(timeout=5)
                sg['window_end_monotonic_ns']=time.monotonic_ns()
                if failure is not None:
                    raise failure
            need(sg['boot_returncode']==0,'G boot not confirmed')
            sg['openocd_sha256']=g_log(og,'boot')
            st['records']=t_records(bytes(data),offset)
            check_t(st['records'],info['mode'])
            need(st['records']['announcement']==request and
                 st['records']['boundaries']=={k:v['uart_offset'] for k,v in marks.items()},
                 'late UART boundary mismatch')
        free_boards()
        no_abort(trial)
        st['confirmed']=sg['confirmed']=True
    except BaseException as exc:
        abort(trial,'window',exc)
        st['failure']=sg['failure']=str(exc)
        raise
    finally:
        for path,contents in ((og/'pre-event.uart',before),(og/'uart.bin',raw)):
            with path.open('xb') as f:
                f.write(contents)
        for path,row in ((ot/'23121309.uart.bin',st),(og/'uart.bin',sg)):
            if path.exists():
                row['uart_sha256']=sha(path)
            once(path.parent/'result.json',row)
    return dict(trial=trial.name,stage='window',t_samples=st['records']['rows']['PARENT_MODE'],
                t_end=st['records']['rows']['PARENT_MODE_END'],g_boot=True,g_retirement_pending=True)


def verify_window(trial,info):
    ot,og=trial/'observe',trial/'observed-3372'
    st,sg=get(ot/'result.json'),get(og/'result.json')
    check_fields(st,**info,serial=t.SERIAL,confirmed=True,uart_sha256=sha(ot/'23121309.uart.bin'))
    check_fields(sg,**info,serial=g.PROBE,confirmed=True,boot_returncode=0,
                 marker=get(ot/'announce-request.json'),openocd_sha256=g_log(og,'boot'),uart_sha256=sha(og/'uart.bin'))
    rows=t_records(read(ot/'23121309.uart.bin'),st['reset_boundary']['offset'])
    check_t(rows,info['mode'])
    need(st['records']==rows and rows['announcement']==sg['marker']['uart_offset'],'T records changed')
    start=get(og/'mode-g-start.json')
    need(sg['window_end_monotonic_ns']>=start['g_start_monotonic_ns']+30_000_000_000 and
         start['announce_sha256']==sha(ot/'announce-request.json') and start['plan_sha256']==info['plan_sha256'],
         'G timing or marker changed')
    return dict(g_window_sha256=sha(og/'result.json'),t_window_sha256=sha(ot/'result.json'))


def absent(trial,*names):
    for name in names:
        need(not (trial/name).exists() and not (trial/name).is_symlink(),'unexpected existing '+name)


def board_inputs(trial):
    initial=plan(trial)|g_install(trial)
    return initial|t_install(trial)|dict(idle_sha256=stopped(trial,'idle',initial))


def failed_integrity_exit():
    """Offline read of one sealed, failed window. Does not issue a normal window ACK."""
    need(iq.closed_integrity_trial(FIRST),'not the sealed failed window')
    frozen=get(FIRST/'plan.json')
    base=dict(trial=FIRST.name,mode=1,plan_sha256=iq.G1_PLAN,
              mode_g_entry_sha256=frozen['mode_g_entry_sha256'],
              mode_t_entry_sha256=frozen['mode_t_entry_sha256']) | g_install(FIRST)
    info=base|t_install(FIRST)|dict(idle_sha256=stopped(FIRST,'idle',base))
    ot,og=FIRST/'observe',FIRST/'observed-3372'
    st,sg=get(ot/'result.json'),get(og/'result.json')
    for row,folder,name,serial in ((st,ot,'23121309.uart.bin',t.SERIAL),(sg,og,'uart.bin',g.PROBE)):
        check_fields(row,**info,confirmed=False,failure='IQ endpoint fault',serial=serial,
                     uart_sha256=sha(folder/name))
    start=get(og/'mode-g-start.json')
    check_fields(sg,marker=get(ot/'announce-request.json'),boot_returncode=0,openocd_sha256=g_log(og,'boot'))
    check_fields(start,plan_sha256=iq.G1_PLAN,announce_sha256=sha(ot/'announce-request.json'))
    begin=start['g_start_monotonic_ns']
    need(sg['window_end_monotonic_ns']>=begin+30_000_000_000,'incomplete G observation')
    r=t_records(read(ot/'23121309.uart.bin'),st['reset_boundary']['offset'])
    check_t(r,1)
    marks=get(ot/'label-status-boundaries.json')
    need(r['boundaries']=={k:v['uart_offset'] for k,v in marks.items()}
         and r['announcement']==sg['marker']['uart_offset']
         and marks['disconnected']==get(ot/'label-status-parent-retired.json'),'T lifecycle mismatch')
    times={k:v['host_monotonic_ns']-begin for k,v in marks.items()}
    need(0<times['connected']<4_000_000_000<times['disconnected'],'unexpected connection boundary')
    digest=stopped(FIRST,'retired',info|dict(failed_window=True))
    records=get(FIRST/'mode-retired/result.json')['records']
    check_fields(records['parent'],active=0,stale=0,issue=0)
    check_fields(records['request'],invalid=0,armed=0)
    return dict(trial=FIRST.name,original_window='FAIL',rf_complete=False,rf_restored=True,
                captures=0,pcm_frames=0,exit_verified=True,archive=iq.G1_ARCHIVE,
                g_retired_sha256=digest,g=records['parent'],t=r['rows'],host_relative_ns=times)


def prior(trial):
    iq._prior_mode(trial)
    if trial==FIRST:
        other,=(ART/x for x in TRIALS if x!=FIRST.name)
        absent(other,'mode-idle','mode-abort.json','mode-preflight.json','observed-3372','observe',
               'mode-retired','mode-retired.json','passive-transition')
    elif (FIRST/'mode-abort.json').exists():
        failed_integrity_exit()
    else:
        need(get(FIRST/'mode-retired.json')==iq._retired_receipt(FIRST),'G1 receiver not acknowledged')
        previous=board_inputs(FIRST)
        previous.update(verify_window(FIRST,previous))
        stopped(FIRST,'retired',previous)


def operation(trial,stage):
    report=static_check(trial)
    if stage=='check':
        if (trial/'plan.json').exists():
            report.update(plan(trial))
        return report
    need(Path.cwd()==ROOT,'run from repository root')
    initial=plan(trial)|g_install(trial)
    # A failed live attempt may still need its single detached read after autonomous shutdown.
    # This exception cannot authorize another launch, a successful ack or the other trial.
    if stage=='retired':
        absent(trial,'mode-retired','mode-retired.json')
        info=board_inputs(trial)
        check_fields(get(trial/'observed-3372/result.json'),**info)
        check_fields(get(trial/'observe/result.json'),**info)
        began=get(trial/'observed-3372/mode-g-start.json')
        need(began['plan_sha256']==info['plan_sha256'] and
             time.monotonic_ns()>=began['g_start_monotonic_ns']+30_000_000_000 and
             time.time_ns()>=began['g_start_unix_ns']+30_000_000_000, 'G retirement boundary not reached')
        try:
            prior(trial)
            no_abort(trial)
            info.update(verify_window(trial,info))
        except Exception as exc:
            abort(trial,'retired',exc)
            result=snapshot(trial,'retired',info|dict(failed_window=True))
            raise RuntimeError('failed window retained, G read separately '+result['receipt_sha256']) from exc
        return snapshot(trial,'retired',info)
    prior(trial)
    no_abort(trial)
    if stage in ('idle','prepare'):
        absent(trial,'observe','observed-3372','mode-preflight.json','passive-transition','mode-retired',
               'mode-retired.json')
        if stage=='idle':
            absent(trial,'mode-idle','readback309','flash309','boot309')
            return snapshot(trial,'idle',initial)
        info=board_inputs(trial)
        free_boards()
        return dict(inputs=info,receiver_gate=iq.register_mode_preflight(trial,TCL,SELF))
    info=board_inputs(trial)
    need(iq._mode_preflight(trial)==iq._mode_inputs(trial,TCL,SELF),'observer path changed since preflight')
    if stage=='window':
        absent(trial,'observe','observed-3372','mode-retired','mode-retired.json')
        iq.require_armed(trial)
        return observe(trial,info)
    need(stage=='ack','unapproved stage')
    absent(trial,'mode-retired.json')
    info.update(verify_window(trial,info))
    stopped(trial,'retired',info)
    free_boards()
    return iq.register_mode_retired(trial)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('check','idle','prepare','window','retired','ack'))
    cli.add_argument('trial',type=Path,help='exact trial under artifacts/ws63-audio')
    args=cli.parse_args()
    trial=args.trial.absolute()
    need(trial.name in TRIALS and trial==ART/trial.name and trial.resolve()==trial,'unexpected trial')
    if args.stage=='check':
        result=operation(trial,'check')
    else:
        os.umask(0o077)
        # A second process cannot create a second stage or interrupt the active owner.
        with SELF.open('rb') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:
                result=operation(trial,args.stage)
            except BaseException as exc:
                started={'idle':'mode-idle','window':'observed-3372','retired':'mode-retired'}
                folder=started.get(args.stage)
                if folder and (trial/folder).is_dir() and not (trial/folder/'result.json').exists():
                    abort(trial,args.stage,exc)
                elif folder and (trial/folder/'result.json').is_file() and get(trial/folder/'result.json').get('confirmed') is False:
                    abort(trial,args.stage,exc)
                raise
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()
