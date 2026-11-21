#!/usr/bin/env python3
"""Compose actual TX owner C with original RV32 TXPD instructions in QEMU.

No board, USB, network, flashing or reset. The explicit QEMU/probe inputs are
local research dependencies, frozen/hashed separately from audio source.
This executes construction, not a modem, cipher or complete Controller.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from prepare_overlay import LIB, PIN, ROOT, TOOL
from provenance import repository_state

VENDOR = ('evt_task_gle_iob_init_txpd', 'evt_task_gle_iob_prog_tx_node',
          'evt_task_gle_iob_fill_txpd', 'evt_task_gle_iob_update_dataid')
RX_LENGTH = ('evt_task_gle_get_rx_length',)
COUNTERS = ('evt_task_gle_iob_cal_basecnt','evt_task_gle_iob_get_base')
OVERRIDDEN = ('evt_task_gle_iob_prog_hci_data', 'evt_task_gle_iob_tx_node_free',
              'evt_task_gle_iob_cal_basecnt', 'evt_task_gle_iob_get_base',
              'evt_task_gle_iob_config_tx_flush_time')
CASES = [(n, 0) for n in (0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21)] + [(9, i) for i in range(1, 5)]
PREFIX_CASES = [(n,0) for n in range(32,42)]
PERIODIC_CASES = [(n, arg) for n in range(22,32) for arg in (0,1)]
PAIR_CASES = [(n,arg) for n in (*range(42,48),49) for arg in (0,1)]
PAIR_WINDOW_CASES = [(n,arg) for n in range(50,58) for arg in (0,1)]
DIRECT_CASES = [(n,arg) for n in range(58,66) for arg in (0,1)]
SINGLE_CASES = [(n,arg) for n in range(66,75) for arg in (0,1)]
FORMAL_CASES = [(n,arg) for n in (75,76) for arg in (0,1)]
TIMED_CASES = [(n,arg) for n in range(77,83) for arg in (0,1)]
PROFILES=('plain','secure','secure-aligned','plain-unaligned-probe','secure-unaligned-probe','plain-prefix-marker','secure-prefix-marker')
RUNTIME=TOOL.parents[1]/'cc_riscv32_musl_fp/lib/gcc/riscv32-linux-musl/7.3.0/libgcc.a'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def symbol_table(elf):
    return {p[2]: int(p[0], 16) for row in subprocess.check_output(
        [TOOL/'riscv32-linux-musl-nm', '--defined-only', elf], text=True).splitlines()
        if len(p := row.split()) == 3}


def layout_check(symbols,case_set='ownership',native_counters=False,formal_local_fifo=False,native_receive=False,native_rx_length=False,native_rx_body=False,tx_mcs=False):
    for name in VENDOR+(COUNTERS if native_counters else ()):
        if not 0xa70000 <= symbols['native_'+name if tx_mcs and name=='evt_task_gle_iob_fill_txpd' else name] < 0xa78000:
            raise ValueError('original constructor outside vendor bank: '+name)
    if native_rx_length and any(not 0xa70000<=symbols.get(n,0)<0xa78000 for n in RX_LENGTH):
        raise ValueError('original RX length outside vendor bank')
    if native_receive and any(not 0xa30000<=symbols.get(n,0)<0xa50000 for n in ('ws63_native_iob_bind','evt_task_gle_iob_process_rx_content_isr','ws63_native_iob_poll','ws63_native_iob_unbind')):
        raise ValueError('actual RX adapter outside isolated C bank')
    api=('ws63_service_timing_submit_periodic','ws63_service_timing_submit','ws63_native_tx_submit_input_window') if case_set=='timed-sdu' else ('ws63_service_tx_submit_periodic_fifo' if formal_local_fifo else 'ws63_service_tx_submit_periodic',) if case_set=='formal-sdu' else ('ws63_native_tx_submit_input_window','ws63_service_tx_submit_periodic') if case_set=='single-sdu' else ('ws63_native_tx_submit_pair_window','ws63_service_tx_submit_periodic') if case_set=='direct-sdu' else ('ws63_native_tx_submit',)
    for name in ('ws63_contract_run', 'ws63_native_tx_open', *api,'evt_task_gle_iob_prog_hci_data'):
        if not 0xa60000 <= symbols[name] < 0xa68000:
            raise ValueError('actual owner outside C bank: '+name)
    if symbols['ws63_test_em'] != 0x49010000:
        raise ValueError('owner/native EM bases differ')
    if case_set=='formal-sdu' and not 0xa50000<=symbols.get('formal_core',0)<0xa60000:
        raise ValueError('formal core outside isolated test workspace')
    if case_set=='formal-sdu' and any(not 0xa30000<=symbols.get(n,0)<0xa50000 for n in ('audio_submit','audio_poll','audio_backend_receive')):
        raise ValueError('public core outside isolated audio code bank')


def build(out, profile, commands,case_set='ownership',native_counters=False,formal_local_fifo=False,native_receive=False,native_rx_length=False,native_rx_body=False,block_start=False,tx_mcs=False):
    source = out/'source'
    base = out/profile; base.mkdir()
    def run(cmd):
        commands.append(list(map(str, cmd)))
        (out/'commands.json').write_text(json.dumps(commands, indent=2)+'\n')
        p = subprocess.run(cmd, capture_output=True, text=True)
        with (base/'build.log').open('a') as log:log.write(p.stdout+p.stderr)
        if p.returncode:raise RuntimeError(profile+' build failed; see build.log')
        return p.stdout
    member = subprocess.check_output([TOOL/'riscv32-linux-musl-ar', 'p', LIB, 'evt_task_gle_iob.c.obj'])
    vendor = base/'vendor.o';vendor.write_bytes(member)
    replacements=tuple(n for n in OVERRIDDEN if not native_counters or n not in COUNTERS)+(('evt_task_gle_iob_process_rx_content_isr',) if native_receive else ())
    run([TOOL/'riscv32-linux-musl-objcopy', *('--weaken-symbol='+n for n in replacements), vendor])
    if tx_mcs:
        run([TOOL/'riscv32-linux-musl-objcopy','--add-symbol=native_evt_task_gle_iob_fill_txpd=.text.evt_task_gle_iob_fill_txpd:0,global,function','--weaken-symbol=evt_task_gle_iob_fill_txpd',vendor])
    sections = {}
    for name in VENDOR+(COUNTERS if native_counters else ()):
        # Symbol weakening changes no constructor instructions. Relocations
        # remain for the normal linker to bind to declared fixture policies.
        original = base/'original.o';original.write_bytes(member)
        blobs = []
        for obj in (original, vendor):
            dest = base/(obj.stem+'-'+name+'.bin')
            run([TOOL/'riscv32-linux-musl-objcopy','-O','binary','-j','.text.'+name,obj,dest])
            blobs.append(dest.read_bytes())
        if not blobs[0] or blobs[0] != blobs[1]:raise ValueError('modified original section: '+name)
        sections[name] = hashlib.sha256(blobs[0]).hexdigest()
    rx_objects=[];rx_identity=None
    if native_rx_length:
        rx_member=subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',LIB,'evt_task_gle_comm.c.obj'])
        original_rx=base/'original_rx.o';original_rx.write_bytes(rx_member)
        vendor_rx=base/'vendor_rx.o'
        # Common-member globals (notably RX descriptor offset) must resolve to
        # the declared fixture. Weaken other definitions, retaining this one
        # function unchanged; gc-sections discards the unused common module.
        name=RX_LENGTH[0];vendor_rx.write_bytes(rx_member)
        rx_replacements=[v[2] for line in subprocess.check_output([TOOL/'riscv32-linux-musl-nm','-g','--defined-only',original_rx],text=True).splitlines()
            if len(v:=line.split())==3 and v[2]!=name]
        run([TOOL/'riscv32-linux-musl-objcopy',*('--weaken-symbol='+n for n in rx_replacements),vendor_rx])
        blobs=[]
        for obj in (original_rx,vendor_rx):
            dest=base/(obj.stem+'-'+name+'.bin')
            run([TOOL/'riscv32-linux-musl-objcopy','-O','binary','-j','.text.'+name,obj,dest]);blobs.append(dest.read_bytes())
        if not blobs[0] or blobs[0]!=blobs[1]:raise ValueError('modified original RX length instructions')
        rx_identity=dict(member='evt_task_gle_comm.c.obj',member_sha256=hashlib.sha256(rx_member).hexdigest(),
            function=name,fixture_replacements=rx_replacements,unmodified_section_sha256=hashlib.sha256(blobs[0]).hexdigest(),mic_query='explicit fixture; no cipher')
        rx_objects.append(vendor_rx)
    flags = ['-march=rv32imafc', '-mabi=ilp32f', '-msmall-data-limit=0', '-Os', '-g', '-fno-common',
             '-Werror=array-bounds','-Werror=aggressive-loop-optimizations',
             '-ffunction-sections', '-fdata-sections', '-ffreestanding', '-fno-builtin',
             '-fno-pic', '-fno-pie', '-DWS63_AUDIO_NATIVE_TEST=1',
             '-DWS63_AUDIO_PCM_1440_POOL=1']
    if tx_mcs:flags += ['-DWS63_AUDIO_PCM_TX_MCS_FROM_SED=1']
    if profile.endswith('-prefix-marker'):flags += ['-DWS63_AUDIO_PCM_TX_PREFIX_MARKER=1']
    if case_set=='direct-sdu':flags += ['-DWS63_TX_CONTRACT_DIRECT_SDU=1']
    if case_set=='single-sdu':flags += ['-DWS63_TX_CONTRACT_SINGLE_SDU=1']
    if case_set=='formal-sdu':flags += ['-DWS63_TX_CONTRACT_FORMAL_CORE=1']
    if case_set=='timed-sdu':flags += ['-DWS63_TX_CONTRACT_TIMED_SDU=1','-DWS63_AUDIO_PCM_SERVICE_TIMING=1',
        '-DWS63_AUDIO_PCM_BODY_PERIODIC=1','-DWS63_AUDIO_PCM_BODY_TRANSPORT=1',
        '-DWS63_AUDIO_PCM_SOURCE_BUDGET=1','-DWS63_AUDIO_PCM_RECEIVE_BUDGET=1']
    if formal_local_fifo:flags += ['-DWS63_TX_CONTRACT_FORMAL_LOCAL_FIFO=1']
    if native_rx_body:flags += ['-DWS63_AUDIO_PCM_BODY_TRANSPORT=1']
    if native_rx_length:flags += ['-DWS63_TX_CONTRACT_NATIVE_RX_LENGTH=1']
    if native_receive:flags += ['-DWS63_TX_CONTRACT_NATIVE_RX=1']
    if native_counters:flags += ['-DWS63_TX_CONTRACT_REAL_COUNTERS=1']
    if not profile.startswith('plain'):flags += ['-DWS63_AUDIO_PCM_SECURE=1']
    if block_start:flags += ['-DWS63_AUDIO_PCM_TX_BLOCK_START=1']
    if profile == 'secure-aligned':flags += ['-DWS63_AUDIO_PCM_TX_ALIGN4=1']
    if profile.endswith('-unaligned-probe'):flags += ['-DWS63_AUDIO_PCM_TX_UNALIGNED_PROBE=1']
    if profile=='secure-aligned' or profile.endswith('-unaligned-probe'):flags += ['-DWS63_AUDIO_PCM_LAYOUT_CAPTURE=1']
    flags += ['-I'+str(source/d) for d in ('include','core','platform','tests/native_stubs')]
    objects = []
    sources=('platform/ws63_native_tx.c','platform/ws63_service_tx.c','platform/ws63_service_sdu.c', 'core/audio_iob_frame.c','core/audio_periodic.c',
             'core/audio_iob_plan.c','core/audio_distribution.c','core/audio_receive_clock.c','tests/test_native_tx_contract_rv32.c')
    if case_set=='formal-sdu':sources+=tuple('core/'+name+'.c' for name in ('audio_core','audio_pcm','audio_playout_clock','audio_zero_trace'))
    if case_set=='timed-sdu':sources+=('platform/ws63_service_timing.c','platform/ws63_service_timed_sdu.c','core/audio_iob_collect.c','core/audio_radio_time.c')
    if native_receive:sources+=('platform/ws63_native_iob.c',)
    for src in sources:
        obj = base/(Path(src).stem+'.o');objects.append(obj)
        local_flags=['-Dws63_native_iob_tx_live=contract_unused_rx_tx_live','-Dws63_native_iob_fail=contract_unused_rx_fail'] if native_receive and src=='platform/ws63_native_iob.c' else []
        run([TOOL/'riscv32-linux-musl-gcc',*flags,*local_flags,'-c',source/src,'-o',obj])
    elf = base/'contract.elf'
    # The pinned Controller uses ilp32f. The non-fp compiler's default libgcc
    # is soft-float and cannot supply the newly reached64-bit integer helpers.
    # Keep strict linker ABI checks; use/freeze the matching installed archive.
    runtime=base/'runtime-libgcc.a';shutil.copy2(RUNTIME,runtime)
    run([TOOL/'riscv32-linux-musl-gcc',*flags,'-nostdlib','-static','-no-pie',
         *(['-Wl,--defsym,contract_native_rx_em=1'] if native_receive else []),
         '-Wl,--gc-sections,--no-relax,-T,'+str(out/'native_tx_contract.ld')+',-Map,'+str(base/'contract.map'),
         *objects,vendor,*rx_objects,runtime,'-o',elf])
    symbols = symbol_table(elf);layout_check(symbols,case_set,native_counters,formal_local_fifo,native_receive,native_rx_length,native_rx_body,tx_mcs)
    (base/'linked.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-d',elf]))
    (base/'identity.json').write_text(json.dumps(dict(elf_sha256=sha(elf),
        runtime_archive=dict(path=str(RUNTIME),sha256=sha(runtime),abi='ilp32f; strict linker checks retained'),
        original_member_sha256=hashlib.sha256(member).hexdigest(),
        unmodified_constructor_sections=sections, fixture_replacements=list(replacements),
        native_rx_body_version=int(native_rx_body),native_rx_length_version=int(native_rx_length),original_rx_length=rx_identity,
        native_receive_version=int(native_receive),counter_functions_version=int(native_counters),
        vendor_entries={n:hex(symbols['native_'+n if tx_mcs and n=='evt_task_gle_iob_fill_txpd' else n]) for n in VENDOR+(COUNTERS if native_counters else ())+(RX_LENGTH if native_rx_length else ())}),indent=2)+'\n')
    return elf, symbols


def registers(g):
    raw = bytes.fromhex(g.request('g'))
    return [int.from_bytes(raw[i:i+4], 'little') for i in range(0,132,4)]


def run_case(elf, symbols, qemu, kind, arg, out, RSP, memory_access,native_counters=False,formal_local_fifo=False,native_receive=False,native_rx_length=False,native_rx_body=False,tx_mcs=False):
    row = dict(kind=kind, arg=arg, passed=False, native_entries=[], em_accesses=[])
    by_pc = {symbols['native_'+n if tx_mcs and n=='evt_task_gle_iob_fill_txpd' else n]:n for n in VENDOR+(COUNTERS if native_counters else ())+(RX_LENGTH if native_rx_length else ())}
    if native_counters:row.update(counter_functions_version=1,counter_calls=[])
    if native_rx_length:row.update(native_rx_length_version=1,rx_length_calls=[])
    pending=[]
    with tempfile.TemporaryDirectory(prefix='ws63-tx-rv32-',dir='/tmp') as tmp:
        sock = Path(tmp)/'gdb'
        cmd = [str(qemu),'-M','ws63','-S','-display','none','-monitor','none','-serial','null',
               '-kernel',str(elf),'-device','ws63-sle-research',
               '-gdb',f'unix:{sock},server=on,wait=off','-icount','shift=2']
        row['command']=cmd
        with (out/f'case-{kind}-{arg}.stderr').open('w') as log:
            proc = subprocess.Popen(cmd,stdout=log,stderr=log,env=dict(os.environ,WS63_SLE_STRICT_ROM='1'))
            g = None
            try:
                g = RSP(sock)
                raw = bytearray.fromhex(g.request('g'))
                for i, value in {1:0xa7ff00,2:0xa7f000,3:0,10:kind,11:arg,32:symbols['ws63_contract_run']}.items():
                    raw[i*4:i*4+4] = value.to_bytes(4,'little')
                if g.request('G'+raw.hex())!='OK':raise ValueError('register setup rejected')
                roots = [symbols[n] for n in (VENDOR[0],VENDOR[1],'ws63_contract_done')+(COUNTERS if native_counters else ())+(RX_LENGTH if native_rx_length else ())]
                for pc in roots:
                    if g.request(f'Z0,{pc:x},2')!='OK':raise ValueError('breakpoint rejected')
                for _ in range(512 if (kind,arg) in FORMAL_CASES else 128 if native_counters else 20):
                    g.request('c');regs = registers(g);pc = regs[32]
                    if pc==symbols['ws63_contract_done']:break
                    if pc not in roots:raise ValueError('unexpected stop: '+hex(pc))
                    through=regs[1]
                    for _ in range(2000):
                        regs = registers(g);pc = regs[32]
                        if pending and pc==pending[-1][0]:
                            _,sample=pending.pop()
                            sample['result']=regs[10] if sample['name'] in RX_LENGTH else regs[10]|(regs[11]<<32)
                            if sample['name'] in RX_LENGTH:sample['mic_queries_after']=g.read(symbols['ws63_contract_rx_length_mic_queries'])
                        if pc==through:break
                        if pc in by_pc:
                            name=by_pc[pc];row['native_entries'].append(dict(name=name,pc=hex(pc)))
                            if native_counters and name in COUNTERS:
                                if name==COUNTERS[0]:
                                    if regs[12]!=symbols['env']:raise ValueError('unexpected counter environment')
                                    raw=b''.join(g.read(regs[12]+offset,size).to_bytes(size,'little') for offset,size in ((164,2),(232,4),(236,4)))
                                    args=regs[10:13]
                                else:
                                    if (regs[10],regs[11]) not in (((1,0),(1,1),(2,1)) if native_receive else ((1,0),(1,1))):raise ValueError('unexpected SED counter selector')
                                    raw=g.read(0x49010000+3420+196*regs[10]+64,11).to_bytes(11,'little');args=regs[10:12]
                                sample=dict(name=name,pc=hex(pc),args=args,input_hex=raw.hex())
                                row['counter_calls'].append(sample);pending.append((regs[1],sample))
                            elif native_rx_length and name in RX_LENGTH:
                                if regs[10:12]!=[2,0]:raise ValueError('unexpected original RX length input')
                                sample=dict(name=name,pc=hex(pc),args=regs[10:12],descriptor_address=0x49011000,
                                    length_field=g.read(0x4901101a,2),mic_queries_before=g.read(symbols['ws63_contract_rx_length_mic_queries']))
                                row['rx_length_calls'].append(sample);pending.append((regs[1],sample))
                        access = memory_access(g.read(pc),regs)
                        if native_counters and any(v[1]['name'] in COUNTERS for v in pending) and access and access[0]=='W':raise ValueError('original counter helper unexpectedly wrote memory')
                        event = None
                        if access and 0x49010000 <= access[2] < (0x49018000 if native_rx_length else 0x49011000):
                            op,width,address,reg = access
                            value = regs[reg]&((1<<(width*8))-1) if op=='W' else g.read(address,width)
                            event=dict(pc=hex(pc),op=op,width=width,address=address,value=value)
                            row['em_accesses'].append(event)
                        g.request('s')
                        if event and event['op']=='W' and g.read(event['address'],event['width'])!=event['value']:
                            raise ValueError('store readback differs')
                    else:raise ValueError('constructor instruction budget exceeded')
                else:raise ValueError('fixture stop budget exceeded')
                for name in ('status','line','offset','raw','length','captures','restores'):
                    row[name]=g.read(symbols['ws63_contract_'+name])
                row['native_input_contract_version']=g.read(symbols['ws63_contract_input_version'])
                if (kind,arg) in TIMED_CASES:
                    row['timed_sdu_version']=g.read(symbols['ws63_contract_timed_version'])
                    row['timed_values']=[g.read(symbols['ws63_contract_timed_values']+i*4) for i in range(12)]
                    row['timed_records']=[[g.read(symbols['ws63_contract_timed_records']+(n*12+i)*8,8) for i in range(12)] for n in range(2)]
                    row['timed_rejection']=[g.read(symbols['ws63_contract_timed_rejection']+i*8,8) for i in range(14)]
                    row['sed168']=g.read(0x49010000+3420+196+168,2)
                if (kind,arg) in FORMAL_CASES:
                    row['formal_core_version']=g.read(symbols['ws63_contract_formal_version'])
                    if native_rx_body:
                        row['native_rx_body_version']=g.read(symbols['ws63_contract_rx_body_version'])
                        row['rx_body_capacity']=[g.read(symbols['ws63_contract_rx_body_capacity']+i*4) for i in range(2)]
                    if native_rx_length:
                        row['native_rx_length_version']=g.read(symbols['ws63_contract_rx_length_version'])
                        row['rx_length_records']=[[g.read(symbols['ws63_contract_rx_length_records']+(n*6+i)*4) for i in range(6)] for n in range(14)]
                        row['rx_length_custody']=[g.read(symbols['ws63_contract_rx_length_custody']+i*4) for i in range(18)]
                        row['rx_mic_queries']=g.read(symbols['ws63_contract_rx_length_mic_queries'])
                    if native_receive:
                        row['native_receive_version']=g.read(symbols['ws63_contract_native_rx_version'])
                        row['native_rx_counts']=[g.read(symbols['ws63_contract_native_rx_counts']+i*4) for i in range(12)]
                        row['native_rx_custody']=[g.read(symbols['ws63_contract_native_rx_custody']+i*4) for i in range(18)]
                        row['native_rx_records']=[[[g.read(symbols['ws63_contract_native_rx_records']+((n*2+j)*12+i)*4) for i in range(12)] for j in range(2)] for n in range(8)]
                        row['native_rx_pds']=[[g.read(symbols['ws63_contract_native_rx_pds']+(n*2+j)*72,72).to_bytes(72,'little').hex() for j in range(2)] for n in range(8)]
                    # The disabled zero-only marker is GC'd from the legacy
                    # timed image. A selected FIFO/local image MUST expose its
                    # actual runtime marker; missing it never falls back.
                    if formal_local_fifo or 'ws63_contract_formal_mode' in symbols:
                        row['formal_local_fifo_version']=g.read(symbols['ws63_contract_formal_mode'])
                    row['formal_counts']=[g.read(symbols['ws63_contract_formal_counts']+i*4) for i in range(14)]
                    row['formal_records']=[[g.read(symbols['ws63_contract_formal_records']+(n*12+i)*4) for i in range(12)] for n in range(8)]
                    row['formal_bodies']=[[g.read(symbols['ws63_contract_formal_bodies']+(n*2+i)*323,323).to_bytes(323,'little').hex() for i in range(2)] for n in range(8)]
                    row['formal_pds']=[[g.read(symbols['ws63_contract_formal_pds']+(n*2+i)*28,28).to_bytes(28,'little').hex() for i in range(2)] for n in range(8)]
                    row['sed168']=g.read(0x49010000+3420+196+168,2)
                if native_counters:
                    if pending:raise ValueError('counter call has not returned')
                    row['counter_boundary_checks']=g.read(symbols['ws63_contract_counter_checks'])
                if (kind,arg) not in FORMAL_CASES:
                    row['pd_before']=g.read(symbols['ws63_contract_before'],28).to_bytes(28,'little').hex()
                row['pd_after']=g.read(symbols['ws63_contract_pd'],28).to_bytes(28,'little').hex()
                length=row['length']
                if length>1443:raise ValueError('invalid fixture capture extent')
                row['pcm']=g.read(symbols['ws63_contract_payload'],length).to_bytes(length,'little').hex() if length else ''
                if (kind,arg) in PERIODIC_CASES:
                    row['sed168']=g.read(0x49010000+3420+196+168,2)
                    for field in ('sdu_length','body_length','fragment','ordinal','decoded'):
                        row[field]=g.read(symbols['ws63_contract_'+field])
                    if not 3<=row['body_length']<=1443:raise ValueError('invalid periodic body extent')
                    row['encoded_body']=g.read(symbols['periodic_body'],row['body_length']).to_bytes(row['body_length'],'little').hex()
                if (kind,arg) in PAIR_CASES+PAIR_WINDOW_CASES+DIRECT_CASES+SINGLE_CASES:
                    row['retirement_join_version']=1
                    row['rx_identity_version']=1
                    row['rx_identity']=[g.read(symbols['ws63_contract_rx_identity']+i*8,8) for i in range(4)]
                    row['sdu_completed']=[g.read(symbols['ws63_contract_sdu_completed']+i*4) for i in range(3)]
                    row['sed168']=g.read(0x49010000+3420+196+168,2)
                    row['pair_values']=[g.read(symbols['ws63_contract_pair_values']+i*4) for i in range(8)]
                    if (kind,arg) not in SINGLE_CASES:
                        row['pair_body']=[g.read(symbols['ws63_contract_pair_body']+i*163,163).to_bytes(163,'little').hex() for i in range(2)]
                        row['pair_pd']=[g.read(symbols['ws63_contract_pair_pd']+i*28,28).to_bytes(28,'little').hex() for i in range(2)]
                    if (kind,arg) in PAIR_WINDOW_CASES+DIRECT_CASES+SINGLE_CASES:
                        row['pair_window']=[g.read(symbols['ws63_contract_pair_window']+i*8,8) for i in range(10)]
                    if (kind,arg) in DIRECT_CASES+SINGLE_CASES:
                        row['single_contract_version' if (kind,arg) in SINGLE_CASES else 'direct_contract_version']=1
                        row['framing_layout_version']=1
                        row['framing_layout']=[g.read(symbols['ws63_contract_layout']+i*2,2) for i in range(7)]
                        row['direct_values']=[g.read(symbols['ws63_contract_direct_values']+i*4) for i in range(2)]
                if (kind,arg) in PREFIX_CASES:
                    row['prefix']={n:g.read(symbols['ws63_contract_prefix_'+n]) for n in ('used','faults')}
                    for key,symbol,size in (('snapshot','ws63_contract_prefix_snapshot',32),
                        ('constructed','prefix_constructed',8),('initial','prefix_initial',8),('final','prefix_final',8)):
                        row['prefix'][key]=g.read(symbols[symbol],size).to_bytes(size,'little').hex()
                if kind in (11,18,19):
                    row['overlap_submit_result']=g.read(symbols['ws63_contract_submit_result'])
                    row['overlap_unchanged']=g.read(symbols['ws63_contract_unchanged'])
                    for phase in ('before','after'):
                        row['overlap_'+phase]=g.read(symbols['ws63_contract_overlap_'+phase],322).to_bytes(322,'little').hex()
                row['passed']=row['status']==1
            except Exception as error:row['error']=repr(error)
            finally:
                if g:g.sock.close()
                proc.terminate();proc.wait(timeout=5)
    (out/f'case-{kind}-{arg}.json').write_text(json.dumps(row,indent=2)+'\n')
    return row


def periodic_vector(kind):
    """Independent fixed standard heads and data slices, NOT C roundtrip."""
    if kind not in range(22,32):raise ValueError('unknown periodic composition case')
    length=1440 if kind==28 else 1 if kind==26 else 640 if kind in (23,24,25) else 320
    fragment={23:0,24:1,25:2,26:2}.get(kind,0)
    ordinal=31 if kind==26 else 7 if kind in (23,24,25) else 13
    head={23:'820707',24:'840707',25:'060507',26:'06001f',28:'002d0d'}.get(kind,'000a0d')
    start={24:240,25:480,26:480}.get(kind,0)
    amount=240 if kind in (23,24) else 160 if kind==25 else 0 if kind==26 else length
    seed=0x63fbb831;source=bytearray()
    for _ in range(length):seed=(seed*1664525+1013904223)&0xffffffff;source.append(seed>>24)
    return dict(sdu_length=length,fragment=fragment,ordinal=ordinal,
        body=bytes.fromhex(head)+source[start:start+amount])


def prefix_review(row):
    n=row['kind']-32;q=row.get('prefix',{})
    initial=bytes(range(0x10,0x18)).hex();marker='d36ca55a2c935aa5'
    used=int(n not in (2,7));snapshot=bytes.fromhex(initial+marker+marker+initial)
    if n==4:snapshot=snapshot[:16]+b'\x7e'+snapshot[17:]
    expected=dict(used=used,faults=int(n in (3,8,9)),initial=initial,final=initial,
        snapshot=snapshot.hex() if used else bytes(32).hex(),
        constructed=bytes(8).hex() if n in (1,2,7) else marker)
    restores=1 if n==2 else 4 if n==6 else 2
    return q==expected and row.get('restores')==restores


def pair_review(row,profile):
    """Independent two-fragment bytes/PDs, actual entry counts and retirement.

    Still an explicit BODY test input; no RF, cipher or hardware head owner.
    """
    kind=row.get('kind');arg=row.get('arg')
    if any(type(row.get(k)) is not int for k in ('kind','arg','status','line','captures','restores','sed168')):return False
    bound=(kind,arg) in PAIR_WINDOW_CASES
    if (kind,arg) not in PAIR_CASES+PAIR_WINDOW_CASES or profile not in ('plain','secure'):return False
    if row.get('native_input_contract_version') not in (2,3) or row.get('status')!=1 or row.get('line')!=0 or row.get('passed') is not True:return False
    programmed=4 if kind in (47,54) else 2 if kind in (42,45,50,55) else 0
    accepted=programmed or (2 if kind in (44,51) else 0)
    result={43:-1,46:-8,49:-2,52:-8,53:-8,56:-4,57:-8}.get(kind,0)&0xffffffff
    values=row.get('pair_values')
    if not isinstance(values,list) or any(type(v) is not int for v in values) or values!=[result,int(kind in (42,47,50,54)),accepted,programmed,accepted,2,0,0]:return False
    identity_version=row.get('rx_identity_version',0)
    if type(identity_version) is not int or identity_version not in (0,1):return False
    if identity_version:
        expected_identity=[100,88,6,6] if kind==50 else [98,88,5,5] if kind in (42,47,54) else [0,0,0,0]
        identity=row.get('rx_identity')
        if not isinstance(identity,list) or any(type(v) is not int for v in identity) or identity!=expected_identity:return False
    version=row.get('retirement_join_version',0)
    if type(version) is not int or version not in (0,1):return False
    if version:
        count=2 if kind in (47,54) else int(bool(accepted))
        outcome=-9 if kind in (44,45) else -8 if kind==51 else -14 if accepted else 0
        completed=row.get('sdu_completed')
        if not isinstance(completed,list) or any(type(v) is not int for v in completed) or completed!=[count,100 if count==2 else 99 if count else 0,outcome&0xffffffff]:return False
    if bound:
        initial=100 if kind==50 else (1<<39)-4 if kind==55 else 98
        final=100 if kind==54 else initial
        expected=[initial,900 if kind==56 else 500,1000 if kind==52 else 1002 if kind==53 else 2000,900,950,
            final if accepted else 0,final+1 if accepted else 0,
            final if programmed else 0,final+1 if programmed else 0,1000 if accepted else 0]
        window=row.get('pair_window')
        if not isinstance(window,list) or any(type(v) is not int for v in window) or window!=expected:return False
    if row.get('captures')!=programmed or row.get('restores')!=2 or row.get('sed168')!=(0x800 if arg else 0):return False
    entries=Counter(x['name'] for x in row.get('native_entries',[]))
    if programmed:
        if set(entries)!=set(VENDOR) or any(entries[n]!=programmed for n in VENDOR):return False
        if any(not 0xa70000<=int(x['pc'],16)<0xa78000 for x in row['native_entries']):return False
        if not all(any(x['op']=='W' and lo<=x['address']<lo+28 for x in row.get('em_accesses',[]))
            for lo in (0x49010040,0x4901005c)):return False
    elif entries:return False
    seed=0x63fbb831;source=bytearray()
    for _ in range(320):seed=(seed*1664525+1013904223)&0xffffffff;source.append(seed>>24)
    expected_bodies=[];expected_pds=[]
    for n in range(2):
        expected_bodies.append((bytes((2 if n==0 else 6,5,0))+source[n*160:(n+1)*160]).hex() if programmed else bytes(163).hex())
        pd=bytearray(b'\xa5'*28) if programmed else bytearray(28)
        if programmed:
            pd[0:2]=(92 if n==0 else 0).to_bytes(2,'little')
            pd[2:4]=((0xa5a5&0xc000)+n).to_bytes(2,'little');pd[4:6]=(516 if n==0 else 2048).to_bytes(2,'little')
            pd[8:12]=bytes(4);pd[18]=(pd[18]&0xc0)|(2 if arg else 0);pd[22:24]=bytes(2)
            pd[24:26]=(0xa000+163+(4 if profile=='secure' else 0)).to_bytes(2,'little')
            pd[26:28]=(0xa000).to_bytes(2,'little')
        expected_pds.append(pd.hex())
    if row.get('pair_body')!=expected_bodies or row.get('pair_pd')!=expected_pds:return False
    if programmed and (row.get('pcm')!=expected_bodies[1] or row.get('pd_after')!=expected_pds[1] or
        row.get('length')!=163 or row.get('offset')!=2048 or row.get('raw')!=163+(4 if profile=='secure' else 0)):return False
    if not programmed and (any(row.get(k)!=0 for k in ('length','offset','raw')) or
        row.get('pcm')!='' or row.get('pd_after')!=bytes(28).hex()):return False
    return not any(x['op']=='W' and not 0x49010040<=x['address']<0x49010078 for x in row.get('em_accesses',[]))


def direct_review(row,profile):
    kind=row.get('kind');arg=row.get('arg')
    if (kind,arg) not in DIRECT_CASES or row.get('native_input_contract_version')!=3:return False
    if type(row.get('direct_contract_version')) is not int or row['direct_contract_version']!=1:return False
    values=row.get('direct_values')
    if not isinstance(values,list) or any(type(v) is not int for v in values) or values!=[1,1]:return False
    if row.get('retirement_join_version')!=1:return False
    layout_version=row.get('framing_layout_version',0)
    if type(layout_version) is not int or layout_version not in (0,1):return False
    if layout_version:
        mic=4 if profile=='secure' else 0
        values=row.get('framing_layout')
        if not isinstance(values,list) or any(type(v) is not int for v in values) or values!=[167,163,167,163+mic,167+mic,160,2]:return False
    mapped={58:42,59:49,60:43,61:46,62:44,63:45,64:47,65:43}
    # Reuse the independent exact body/PD/vendor/retirement oracle. The direct
    # source is a COMPLETE business SDU, not the old prebuilt-body array.
    if not pair_review(dict(row,kind=mapped[kind]),profile):return False
    target=100 if kind==64 else 98;after=10500 if kind==64 else 500
    through=12000 if kind==64 else 1002 if kind==61 else 2000
    received=[10900,10950] if kind==64 else [900,950]
    accepted=kind in (58,62,63,64);programmed=kind in (58,63,64)
    expected=[target,after,through,*received,target if accepted else 0,target+1 if accepted else 0,
        target if programmed else 0,target+1 if programmed else 0,(11000 if kind==64 else 1000) if accepted else 0]
    window=row.get('pair_window')
    return isinstance(window,list) and all(type(v) is int for v in window) and window==expected


def single_review(row,profile):
    """Exact single-SDU prefix copy, original descriptor and retirement oracle.

    Actual allocator/clock/transport/return remain fixtures; no modem or cipher.
    """
    kind=row.get('kind');arg=row.get('arg')
    if (kind,arg) not in SINGLE_CASES or profile not in ('plain','secure'):return False
    if any(type(row.get(k)) is not int for k in ('kind','arg','status','line','captures','restores','sed168',
        'single_contract_version','native_input_contract_version','retirement_join_version','rx_identity_version','framing_layout_version')):return False
    if row.get('passed') is not True or row['status']!=1 or row['line'] or row['restores']!=2:return False
    if (row['single_contract_version'],row['native_input_contract_version'],row['retirement_join_version'],
        row['rx_identity_version'],row['framing_layout_version'])!=(1,3,1,1,1):return False
    for name,size in (('direct_values',2),('framing_layout',7),('pair_values',8),('rx_identity',4),
        ('sdu_completed',3),('pair_window',10)):
        value=row.get(name)
        if not isinstance(value,list) or len(value)!=size or any(type(v) is not int for v in value):return False
    if row.get('direct_values')!=[1,1] or row['sed168']!=(0x800 if arg else 0):return False
    mic=4 if profile=='secure' else 0
    if row.get('framing_layout')!=[327,323,327,323+mic,327+mic,320,1]:return False
    accepted=2 if kind==74 else int(kind not in (69,70,71))
    programmed=2 if kind==74 else int(kind in (66,67,68,73))
    received=int(kind in (66,67,68,74))
    result={69:-2,70:-1,71:-8}.get(kind,0)&0xffffffff
    if row.get('pair_values')!=[result,received,accepted,programmed,accepted,2,0,0]:return False
    expected_id=[99,94,5,5] if received else [0,0,0,0]
    if row.get('rx_identity')!=expected_id:return False
    completed=[accepted,100 if kind==74 else 99 if accepted else 0,
        (-9 if kind in (72,73) else -14 if accepted else 0)&0xffffffff]
    if row.get('sdu_completed')!=completed:return False
    target=100 if kind==74 else 99;after=10500 if kind==74 else 500
    through=12000 if kind==74 else 1001 if kind==71 else 2000
    receipt=[10900,10950] if kind==74 else [900,950]
    expected_window=[target,after,through,*receipt,target if accepted else 0,0,target if programmed else 0,0,
        (11000 if kind==74 else 1000) if accepted else 0]
    if row.get('pair_window')!=expected_window:return False
    if row['captures']!=programmed:return False
    entries=Counter(x['name'] for x in row.get('native_entries',[]))
    if not programmed:
        return not entries and not row.get('em_accesses') and all(row.get(k)==0 for k in ('length','offset','raw')) and row.get('pcm')=='' and row.get('pd_after')==bytes(28).hex()
    if set(entries)!=set(VENDOR) or any(entries[n]!=programmed for n in VENDOR):return False
    if any(not 0xa70000<=int(x['pc'],16)<0xa78000 for x in row['native_entries']):return False
    if not any(x['op']=='W' for x in row.get('em_accesses',[])) or any(
        x['op']=='W' and not 0x49010040<=x['address']<0x4901005c for x in row['em_accesses']):return False
    length=1 if kind==67 else 0 if kind==68 else 320;seed=0x63fbb831;data=bytearray()
    for _ in range(length):seed=(seed*1664525+1013904223)&0xffffffff;data.append(seed>>24)
    body=bytes(((length&31)<<3,length>>5,0))+data
    if row.get('pcm')!=body.hex() or row.get('length')!=len(body) or row.get('offset')!=516 or row.get('raw')!=len(body)+mic:return False
    try:
        before=bytes.fromhex(row['pd_before']);actual=bytes.fromhex(row['pd_after'])
    except (KeyError,ValueError,TypeError):return False
    if len(before)!=28 or len(actual)!=28:return False
    expected=bytearray(before);expected[0:2]=bytes(2)
    expected[2:4]=(int.from_bytes(before[2:4],'little')&0xc000).to_bytes(2,'little')
    expected[4:6]=(516).to_bytes(2,'little');expected[8:12]=bytes(4)
    expected[18]=(before[18]&0xc0)|(2 if arg else 0);expected[22:24]=bytes(2)
    expected[24:26]=((int.from_bytes(before[24:26],'little')&0xf800)|len(body)+mic).to_bytes(2,'little')
    expected[26:28]=(int.from_bytes(before[26:28],'little')&0xf000).to_bytes(2,'little')
    return actual==expected


def counter_functions_review(row):
    """Original helper arithmetic on declared env/SED fixtures, NOT scheduling.

    Distinct software group input and SED PDU base; no SDU-header inference.
    """
    if type(row.get('counter_functions_version')) is not int or row['counter_functions_version']!=1:return False
    if (row.get('kind'),row.get('arg')) not in SINGLE_CASES+DIRECT_CASES+FORMAL_CASES:return False
    formal=(row['kind'],row['arg']) in FORMAL_CASES
    boundary=16 if (row['kind'],row['arg']) in ((58,0),(66,0)) else 0
    if type(row.get('counter_boundary_checks')) is not int or row['counter_boundary_checks']!=boundary:return False
    calls=row.get('counter_calls');entries=row.get('native_entries')
    if not isinstance(calls,list) or not isinstance(entries,list):return False
    if type(row.get('captures')) is not int or not 0<=row['captures']<=(16 if formal else 4):return False
    if any(not isinstance(v,dict) for v in entries):return False
    queries=2*row['captures']
    counts=Counter(v.get('name') for v in calls if isinstance(v,dict))
    if counts!=Counter({COUNTERS[0]:boundary+queries,COUNTERS[1]:2*boundary+queries+(8 if formal else 0)}):return False
    if Counter(v.get('name') for v in entries if v.get('name') in COUNTERS)!=counts:return False
    return counter_call_values(calls,boundary)


def counter_call_values(calls,boundary=0):
    """Shared pinned arithmetic only; callers separately require exact call counts."""
    pcs={};values=[]
    for v in calls:
        if (not isinstance(v,dict) or set(v)!=set(('name','pc','args','input_hex','result')) or
            v['name'] not in COUNTERS or type(v['pc']) is not str or type(v['result']) is not int or
            not 0<=v['result']<2**64 or not isinstance(v['args'],list) or
            any(type(a) is not int or not 0<=a<2**32 for a in v['args'])):return False
        try:
            raw=bytes.fromhex(v['input_hex']);pc=int(v['pc'],16)
        except (ValueError,TypeError):return False
        if not 0xa70000<=pc<0xa78000 or pcs.setdefault(v['name'],pc)!=pc:return False
        if v['name']==COUNTERS[0]:
            if len(raw)!=10 or len(v['args'])!=3 or v['args'][:2] not in ([1,1],[1,2]) or not 0xa68000<=v['args'][2]<0xa70000:return False
            group=int.from_bytes(raw[:2],'little')|(int.from_bytes(raw[2:6],'little')<<16)|((int.from_bytes(raw[6:10],'little')&0xffff)<<48)
            expected=max(group+1-v['args'][0],0)*v['args'][1]
        else:
            if len(raw)!=11 or len(v['args'])!=2 or v['args'][0]!=1 or v['args'][1] not in (0,1):return False
            offset=6 if v['args'][1] else 0
            expected=int.from_bytes(raw[offset:offset+4],'little')|((raw[offset+4]&0x7f)<<32)
        if v['result']!=expected:return False
        values.append(expected)
    if boundary:
        wire=(0,2,65534,65536,0xfffffffe,0x100000000,(1<<39)-4,(1<<39)-2)
        expected=[]
        for count in (1,2):
            for value in wire:expected.extend((value,value^0x1555555555,value+count))
        if values[:48]!=expected:return False
    return True


def timed_review(row,profile,block_start=False):
    """Complete receipt + actual timing/native C + original constructors only.

    Fixed clock/producer inputs are declared, never a measured physical bound.
    Legacy formal and generic input oracles cannot silently accept this mode.
    """
    try:return _timed_review(row,profile,block_start)
    except (TypeError,KeyError,ValueError,IndexError,OverflowError):return False


def _timed_review(row,profile,block_start=False):
    kind=row['kind'];arg=row['arg']
    if (kind,arg) not in TIMED_CASES or profile not in ('plain','secure'):return False
    scalars=('kind','arg','status','line','captures','restores','sed168','timed_sdu_version',
        'native_input_contract_version','counter_functions_version','counter_boundary_checks','length','offset','raw')
    if any(type(row.get(k)) is not int for k in scalars):return False
    if row['passed'] is not True or row['status']!=1 or row['line'] or row['timed_sdu_version']!=1 or row['native_input_contract_version']!=3:return False
    if row['counter_functions_version']!=1 or row['counter_boundary_checks'] or row['restores']!=2 or row['sed168']!=(0x800 if arg else 0):return False
    accepted=2 if kind==82 else int(kind in (77,81));programmed=2 if kind==82 else int(kind==77)
    attempts=2 if kind==82 else int(kind!=79);rejected=int(kind in (78,80));assigned=accepted+int(kind==78)
    result={78:-8,79:-2,80:-7}.get(kind,0)&0xffffffff
    wanted=[result,attempts,accepted,rejected,assigned,int(kind==78),accepted,2,0,0,1,1]
    if not isinstance(row['timed_values'],list) or any(type(v) is not int for v in row['timed_values']) or row['timed_values']!=wanted:return False
    records=row['timed_records'];expected=[]
    for i in range(2):
        if i>= (2 if kind==82 else 1):expected.append([0]*12)
        elif not accepted:expected.append([21+i,99+i]+[0]*10)
        else:expected.append([21+i,99+i,1000000+10000*i,1000000+10000*i,99+i,99+i,
            997626+10000*i,1003874+10000*i,1000000+10000*i,99+i,0 if kind==81 else 99+i,
            (-9 if kind==81 else -14)&0xffffffff])
    if not isinstance(records,list) or len(records)!=2 or any(not isinstance(r,list) or any(type(v) is not int for v in r) for r in records) or records!=expected:return False
    rejected=([1000000,1000000,1005000,1005000,1005000,99,99,997626,1003874,2,3,1,(-8)&0xffffffff,(-8)&0xffffffff] if kind==78 else
        [1000000,1000000,1000000,1000000,1000000,99,0,0,0,2,3,0,(-7)&0xffffffff,(-7)&0xffffffff] if kind==80 else [0]*14)
    if not isinstance(row['timed_rejection'],list) or any(type(v) is not int for v in row['timed_rejection']) or row['timed_rejection']!=rejected:return False
    calls=row['counter_calls'];entries=row['native_entries']
    if not isinstance(calls,list) or not isinstance(entries,list) or any(not isinstance(v,dict) for v in calls+entries):return False
    counts=Counter({COUNTERS[0]:2*programmed,COUNTERS[1]:2*programmed+attempts})
    if Counter(v.get('name') for v in calls)!=counts or Counter(v.get('name') for v in entries if v.get('name') in COUNTERS)!=counts:return False
    if not counter_call_values(calls):return False
    expected_cal=[100+i for i in range(2 if kind==82 else 1) for _ in range(2)] if programmed else []
    expected_get=[99+i for i in range(2 if kind==82 else 1) for _ in range(3 if programmed else 1)] if attempts else []
    if [v['result'] for v in calls if v['name']==COUNTERS[0]]!=expected_cal or [v['result'] for v in calls if v['name']==COUNTERS[1]]!=expected_get:return False
    if Counter(v.get('name') for v in entries if v.get('name') not in COUNTERS)!=Counter({v:programmed for v in VENDOR}):return False
    if any(not 0xa70000<=int(v['pc'],16)<0xa78000 for v in entries):return False
    if row['captures']!=programmed:return False
    accesses=row['em_accesses']
    if not isinstance(accesses,list) or any(not isinstance(v,dict) for v in accesses):return False
    if not programmed:
        return not any(v['op']=='W' for v in accesses) and not row['length'] and not row['offset'] and not row['raw'] and row['pcm']=='' and row['pd_after']==bytes(28).hex()
    if not accesses or any(v['op']=='W' and not 0x49010040<=v['address']<0x4901005c for v in accesses):return False
    seed=0x63fbb831;data=bytearray()
    for _ in range(320):seed=(1664525*seed+1013904223)&0xffffffff;data.append(seed>>24)
    body=b'\0\x0a\0'+data;mic=4 if profile=='secure' else 0
    offset=512 if block_start else 516
    if row['length']!=323 or row['offset']!=offset or row['raw']!=323+mic or row['pcm']!=body.hex():return False
    if row['pd_before']!=bytes([0xa5]*28).hex():return False
    pd=bytearray(b'\xa5'*28);pd[0:2]=bytes(2);pd[2:4]=b'\0\x80';pd[4:6]=offset.to_bytes(2,'little')
    pd[8:12]=bytes(4);pd[18]=0x82 if arg else 0x80;pd[22:24]=bytes(2)
    pd[24:26]=(0xa000+323+mic).to_bytes(2,'little');pd[26:28]=b'\0\xa0'
    return row['pd_after']==pd.hex()


RX_BODY_FIELDS=('native_rx_body_version','rx_body_capacity')
RX_LENGTH_FIELDS=('native_rx_length_version','rx_length_calls','rx_length_records','rx_length_custody','rx_mic_queries')
RX_LENGTH_BOUNDARIES=(0,1,2,3,4,5,6,7,8,1440,1444,1445,1532,2047)


def native_rx_length_review(row,profile,body=False):
    """Original archive length ABI + actual raw RX/decoder boundaries only."""
    try:
        if type(body) is not bool:return False
        capacity=1440
        if body:
            if (type(row.get('native_rx_body_version')) is not int or row['native_rx_body_version']!=1 or
                row.get('rx_body_capacity')!=[1440,1443] or any(type(v) is not int for v in row['rx_body_capacity'])):return False
            capacity=1443
        elif any(k in row for k in RX_BODY_FIELDS):return False
        if type(row.get('native_rx_length_version')) is not int or row['native_rx_length_version']!=1:return False
        pdus=1 if row['kind']==75 else 2 if row['kind']==76 else 0
        if not pdus or profile not in ('plain','secure'):return False
        n=8*pdus;mic=4 if profile=='secure' else 0;size=320//pdus+3
        boundary=(*range(9),capacity+mic-1,capacity+mic,capacity+mic+1,1532,2047) if body else RX_LENGTH_BOUNDARIES
        calls=row['rx_length_calls'];raws=(size+mic,)*n+boundary
        if not isinstance(calls,list) or len(calls)!=len(raws):return False
        queries=0;pc=None
        for call,raw in zip(calls,raws):
            if (not isinstance(call,dict) or set(call)!=set(('name','pc','args','descriptor_address','length_field','mic_queries_before','mic_queries_after','result')) or
                call['name']!=RX_LENGTH[0] or type(call['pc']) is not str or not isinstance(call['args'],list) or
                call['args']!=[2,0] or any(type(v) is not int for v in call['args']) or
                any(type(call[k]) is not int for k in ('descriptor_address','length_field','mic_queries_before','mic_queries_after','result'))):return False
            if pc is None:pc=call['pc']
            if call['pc']!=pc or not 0xa70000<=int(pc,16)<0xa78000:return False
            if (call['descriptor_address']!=0x49011000 or call['length_field']!=raw<<5 or
                call['result']!=(0 if not raw else (raw-mic)&0xffff) or call['mic_queries_before']!=queries):return False
            queries+=int(raw!=0)
            if call['mic_queries_after']!=queries:return False
        reads=[v for v in row['em_accesses'] if v['address']==0x4901101a]
        if reads!=[dict(pc=hex(int(pc,16)+0x14),op='R',width=2,address=0x4901101a,value=raw<<5) for raw in raws]:return False
        if type(row['rx_mic_queries']) is not int or row['rx_mic_queries']!=queries:return False
        m=0;expected=[]
        for i,raw in enumerate(boundary):
            length=0 if not raw else (raw-mic)&0xffff;accepted=int(0<length<=capacity);m+=accepted
            decoder=((-11 if length<3 else -2)&0xffffffff) if accepted else 0
            expected.append([raw,length,accepted,decoder,i+1,m])
        records=row['rx_length_records'];custody=row['rx_length_custody']
        if records!=expected or any(type(v) is not int for r in records for v in r):return False
        if (custody!=[n+14,n+14,n+m,0,0,14-m,0,0,n+m,0,2,2,0,n+m,n+m,0,0,0] or
            any(type(v) is not int for v in custody)):return False
        rx_entries=[v for v in row['native_entries'] if v['name'] in RX_LENGTH]
        if rx_entries!=[{'name':RX_LENGTH[0],'pc':pc} for _ in raws]:return False
        base={k:v for k,v in row.items() if k not in RX_LENGTH_FIELDS+RX_BODY_FIELDS}
        base['native_entries']=[v for v in row['native_entries'] if v['name'] not in RX_LENGTH]
        return native_receive_review(base,profile)
    except (TypeError,KeyError,ValueError,IndexError,OverflowError):return False


NATIVE_RX_FIELDS=('native_receive_version','native_rx_counts','native_rx_custody','native_rx_records','native_rx_pds')


def native_receive_review(row,profile):
    """Actual RX C/counter execution on declared transport; never RF proof.

    Validate every extra byte and all custody/counter evidence BEFORE reusing
    the unchanged public PCM/TX oracle. Legacy modes reject these fields.
    """
    try:
        if any(k in row for k in RX_LENGTH_FIELDS+RX_BODY_FIELDS):return False
        if type(row.get('native_receive_version')) is not int or row['native_receive_version']!=1:return False
        pdus=1 if row['kind']==75 else 2 if row['kind']==76 else 0
        if not pdus or row.get('formal_local_fifo_version',0)!=0:return False
        n=8*pdus;size=320//pdus+3;mic=4 if profile=='secure' else 0
        counts=row['native_rx_counts'];custody=row['native_rx_custody']
        if (counts!=[1,n,n,n,2,1,0,0,0,n,0,1] or any(type(v) is not int for v in counts) or
            custody!=[n,n,n,0,0,0,0,0,n,0,1,1,0,n,n,0,0,0] or any(type(v) is not int for v in custody)):return False
        records=row['native_rx_records'];pds=row['native_rx_pds']
        if len(records)!=8 or len(pds)!=8:return False
        expected_rx_calls=[]
        for frame in range(8):
            base=100+frame*pdus-pdus
            if len(records[frame])!=2 or len(pds[frame])!=2:return False
            for part in range(2):
                wanted=([11,1,2,size,0x8000,base,0,5+frame,5+frame,part*8,1000+80*frame,25] if part<pdus else [0]*12)
                if records[frame][part]!=wanted or any(type(v) is not int for v in records[frame][part]):return False
                pd=bytearray(72)
                if part<pdus:
                    pd[2:4]=(0x8000).to_bytes(2,'little');pd[4:6]=(part*8).to_bytes(2,'little')
                    pd[16:18]=(100).to_bytes(2,'little');pd[18:20]=(1000+80*frame).to_bytes(2,'little')
                    pd[26:28]=((size+mic)<<5).to_bytes(2,'little')
                if bytes.fromhex(pds[frame][part])!=pd:return False
            expected_rx_calls.extend([(base,(bytes(6)+(base|(1<<39)).to_bytes(5,'little')).hex())]*pdus)
        rx=[];others=[];entries=[];calls=iter(row['counter_calls'])
        for entry in row['native_entries']:
            if entry['name'] not in COUNTERS:entries.append(entry);continue
            call=next(calls)
            if entry!={'name':call['name'],'pc':call['pc']}:return False
            if call['name']==COUNTERS[1] and call['args']==[2,1]:
                if (set(call)!={'name','pc','args','input_hex','result'} or type(call['result']) is not int or
                    any(type(v) is not int for v in call['args']) or type(call['pc']) is not str or
                    not 0xa70000<=int(call['pc'],16)<0xa78000):return False
                rx.append((call['result'],call['input_hex']))
            else:entries.append(entry);others.append(call)
        if next(calls,None) is not None or rx!=expected_rx_calls:return False
        # Keep the exact same original get_base code identity for both handles.
        if len({v['pc'] for v in row['counter_calls'] if v['name']==COUNTERS[1]})!=1:return False
        base={k:v for k,v in row.items() if k not in NATIVE_RX_FIELDS}
        base.update(counter_calls=others,native_entries=entries)
        return formal_review(base,profile)
    except (TypeError,KeyError,ValueError,IndexError,OverflowError,StopIteration):return False


def formal_review(row,profile,local_fifo=False):
    try:return _formal_review(row,profile,local_fifo)
    except (TypeError,KeyError,ValueError,IndexError,OverflowError):return False


def _formal_review(row,profile,local_fifo=False):
    """Actual RV32 public core + original construction, declared transport.

    Every byte of every BODY is independently reconstructed. Core counts are
    observations, never RF/security/lifecycle certification of a real device.
    """
    if any(k in row for k in NATIVE_RX_FIELDS+RX_LENGTH_FIELDS+RX_BODY_FIELDS):return False
    if type(local_fifo) is not bool:return False
    version=row.get('formal_local_fifo_version',0)
    if type(version) is not int or version!=int(local_fifo):return False
    if (row.get('kind'),row.get('arg')) not in FORMAL_CASES or profile not in ('plain','secure'):return False
    if any(type(row.get(k)) is not int for k in ('kind','arg','status','line','captures','restores','sed168','formal_core_version','native_input_contract_version')):return False
    if row['passed'] is not True or row['status']!=1 or row['line'] or row['formal_core_version']!=1 or row['native_input_contract_version']!=3:return False
    pdus=1 if row['kind']==75 else 2;body_size=320//pdus+3;mic=4 if profile=='secure' else 0
    if (not isinstance(row.get('formal_counts'),list) or any(type(v) is not int for v in row['formal_counts']) or
        row['formal_counts']!=[1,8,8,8,8,8*pdus,2,0,0,1,0,2,1,1] or row['captures']!=8*pdus or row['restores']!=2 or row['sed168']!=(0x800 if row['arg'] else 0)):return False
    if not counter_functions_review(row):return False
    entries=Counter(v['name'] for v in row['native_entries'] if v['name'] not in COUNTERS)
    if entries!=Counter({v:8*pdus for v in VENDOR}):return False
    if any(not 0xa70000<=int(v['pc'],16)<0xa78000 for v in row['native_entries']):return False
    def digest(raw):
        h=2166136261
        for value in raw:h=((h^value)*16777619)&0xffffffff
        return h
    try:
        records=row['formal_records'];bodies=row['formal_bodies'];pds=row['formal_pds']
        if any(not isinstance(v,list) or len(v)!=8 for v in (records,bodies,pds)):return False
        for frame in range(8):
            seed=0x63fbb831;data=bytearray()
            for _ in range(320):seed=(1664525*seed+1013904223)&0xffffffff;data.append((seed>>24)^(frame*17))
            hashes=[0,0]
            if len(bodies[frame])!=2 or len(pds[frame])!=2:return False
            for part in range(2):
                body=bytes.fromhex(bodies[frame][part]);pd=bytes.fromhex(pds[frame][part])
                if part>=pdus:
                    if body!=bytes(323) or pd!=bytes(28):return False
                    continue
                expected=(bytes((0,10,0))+data if pdus==1 else bytes((2 if part==0 else 6,5,0))+data[160*part:160*(part+1)])
                if body!=expected+bytes(323-body_size) or len(pd)!=28:return False
                hashes[part]=digest(expected)
                offset=516 if part==0 else 2048
                wanted=bytearray(b'\xa5'*28)
                wanted[0:2]=(92 if pdus==2 and part==0 else 0).to_bytes(2,'little')
                wanted[2:4]=(0x8000+part).to_bytes(2,'little');wanted[4:6]=offset.to_bytes(2,'little')
                wanted[8:12]=bytes(4);wanted[18]=0x82 if row['arg'] else 0x80;wanted[22:24]=bytes(2)
                wanted[24:26]=(0xa000+body_size+mic).to_bytes(2,'little');wanted[26:28]=(0xa000).to_bytes(2,'little')
                if pd!=wanted:return False
            expected=[frame+5,frame+1,digest(data),digest(data),digest(data),pdus,pdus,(-14)&0xffffffff,*hashes,1000+frame*10000,71000+frame*10000]
            if records[frame]!=expected or any(type(v) is not int for v in records[frame]):return False
    except (TypeError,KeyError,ValueError,IndexError):return False
    # Constructor stores are confined to the two owned descriptors. Payload,
    # transport, core and sink execution are validated by separate C assertions.
    return bool(row.get('em_accesses')) and not any(v['op']=='W' and not 0x49010040<=v['address']<0x49010078 for v in row['em_accesses'])


def independent_review(row,profile,*,rx_identity_required=False,layout_required=False,counter_functions_required=False,formal_core_required=False,formal_local_fifo_required=False,timed_sdu_required=False,native_receive_required=False,native_rx_length_required=False,native_rx_body_required=False,block_start_required=False,tx_mcs_required=False):
    if type(tx_mcs_required) is not bool or type(row.get('tx_mcs_version',0)) is not int or row.get('tx_mcs_version',0)!=int(tx_mcs_required):return False
    if tx_mcs_required and (row.get('kind'),row.get('arg')) not in [(n,1) for n in range(22,32)]:return False
    if type(block_start_required) is not bool:return False
    if block_start_required and (profile!='secure' or timed_sdu_required is not True or counter_functions_required is not True or
        any((rx_identity_required,layout_required,formal_core_required,formal_local_fifo_required,native_receive_required,native_rx_length_required,native_rx_body_required))):return False
    if type(row.get('block_start_version',0)) is not int or row.get('block_start_version',0)!=int(block_start_required):return False
    if type(native_rx_body_required) is not bool:return False
    if native_rx_body_required:
        return (native_rx_length_required is True and native_receive_required is True and counter_functions_required is True and
            formal_core_required is True and formal_local_fifo_required is False and timed_sdu_required is False and
            native_rx_length_review(row,profile,True))
    if any(k in row for k in RX_BODY_FIELDS):return False
    if type(native_rx_length_required) is not bool:return False
    if native_rx_length_required:
        return (native_receive_required is True and counter_functions_required is True and formal_core_required is True and
            formal_local_fifo_required is False and timed_sdu_required is False and native_rx_length_review(row,profile))
    if any(k in row for k in RX_LENGTH_FIELDS+RX_BODY_FIELDS):return False
    if type(native_receive_required) is not bool:return False
    if native_receive_required:
        return (formal_core_required is True and counter_functions_required is True and
            formal_local_fifo_required is False and timed_sdu_required is False and native_receive_review(row,profile))
    if any(k in row for k in NATIVE_RX_FIELDS):return False
    if any(type(v) is not bool for v in (timed_sdu_required,formal_core_required,formal_local_fifo_required)):return False
    if timed_sdu_required:return counter_functions_required is True and not formal_core_required and not formal_local_fifo_required and timed_review(row,profile,block_start_required)
    if any(k in row for k in ('timed_sdu_version','timed_values','timed_records','timed_rejection')):return False
    if type(formal_core_required) is not bool or type(formal_local_fifo_required) is not bool:return False
    if formal_local_fifo_required and not formal_core_required:return False
    if formal_core_required:return counter_functions_required is True and formal_review(row,profile,formal_local_fifo_required)
    if 'formal_core_version' in row or 'formal_local_fifo_version' in row:return False
    if type(counter_functions_required) is not bool:return False
    if counter_functions_required:
        if not counter_functions_review(row):return False
        # Reuse the unchanged body/descriptor/ownership oracle only AFTER the
        # additional original helpers and their return values were checked.
        base=dict(row,native_entries=[v for v in row['native_entries'] if v['name'] not in COUNTERS])
        for field in ('counter_functions_version','counter_boundary_checks','counter_calls'):base.pop(field)
        return independent_review(base,profile,rx_identity_required=rx_identity_required,layout_required=layout_required)
    if 'counter_functions_version' in row:
        # An unselected extended record must never silently become legacy.
        return False
    if rx_identity_required and ((row.get('kind'),row.get('arg')) not in PAIR_CASES+PAIR_WINDOW_CASES+DIRECT_CASES+SINGLE_CASES or
            type(row.get('rx_identity_version')) is not int or row['rx_identity_version']!=1):return False
    if layout_required and ((row.get('kind'),row.get('arg')) not in DIRECT_CASES+SINGLE_CASES or
            type(row.get('framing_layout_version')) is not int or row['framing_layout_version']!=1):return False
    if profile not in PROFILES:return False
    version=row.get('native_input_contract_version',1)
    if type(version)!=int or version not in (1,2,3):return False
    if (row.get('kind'),row.get('arg')) in SINGLE_CASES:return single_review(row,profile)
    if (row.get('kind'),row.get('arg')) in DIRECT_CASES:return direct_review(row,profile)
    if (row.get('kind'),row.get('arg')) in PAIR_CASES+PAIR_WINDOW_CASES:return pair_review(row,profile)
    prefix=(row.get('kind'),row.get('arg')) in PREFIX_CASES
    if prefix and (profile not in ('plain-prefix-marker','secure-prefix-marker') or not prefix_review(row)):return False
    if not prefix and profile.endswith('-prefix-marker'):return False
    periodic=(row.get('kind'),row.get('arg')) in PERIODIC_CASES
    if not prefix and not periodic and (row.get('kind'),row.get('arg',0)) not in CASES:return False
    if periodic and profile not in ('plain','secure'):return False
    if periodic and version==1 and row['arg']!=0:return False
    if not row['passed'] or row['status']!=1 or row['line']!=0:return False
    expected_captures=2 if row['kind'] in (6,13,21) else 1 if row['kind'] in (0,1,2,7,20) else 0
    if prefix:expected_captures=2 if row['kind']==32 else 0 if row['kind'] in (33,34,39) else 1
    if periodic:
        expected=periodic_vector(row['kind'])
        if any(row.get(k)!=expected[k] for k in ('sdu_length','fragment','ordinal')):return False
        if row.get('body_length')!=len(expected['body']) or row.get('encoded_body')!=expected['body'].hex():return False
        expected_captures=0 if row['kind']==29 or row['kind']==28 and version==1 or row['kind']==27 and profile=='secure' else 2 if row['kind']==31 else 1
        if row.get('decoded')!=int(bool(expected_captures)):return False
        # Secure330B block passes the initial stride check, then fails the
        # first owned block's align4 capacity check and restores THAT node.
        expected_restores=0 if row['kind']==28 and version==1 else 1 if row['kind']==27 and profile=='secure' else 2
        if row.get('restores')!=expected_restores:return False
        if version>=2 and row.get('sed168')!=(0x800 if row['arg'] else 0):return False
    if row['kind']==16:
        expected_captures=0 if not profile.startswith('plain') and not profile.endswith('-unaligned-probe') else 1
    if row['captures']!=expected_captures:return False
    if row['kind'] in (11,18,19) and (row['overlap_submit_result']!=0xffffffff or
       row['overlap_unchanged']!=1 or row['overlap_before']!=row['overlap_after']):return False
    counts=Counter(x['name'] for x in row['native_entries'])
    if row['captures']:
        if set(counts)!=set(VENDOR) or any(not 0xa70000<=int(x['pc'],16)<0xa78000 for x in row['native_entries']):return False
        if not all(counts[n]==row['captures'] for n in VENDOR):return False
        n=row['length'];pd=bytes.fromhex(row['pd_after'])
        expected_pd=bytearray.fromhex(row['pd_before'])
        expected_n={0:1,1:319,20:1440,21:1440}.get(row['kind'],320)
        if periodic:expected_n=len(expected['body'])
        original=2046 if row['kind'] in (21,32) else 844 if row['kind']==6 else 514  # fixed fixture blocks, last captured node
        expected_offset=original if profile.endswith('-unaligned-probe') else (original+3)&~3
        if len(pd)!=28 or len(expected_pd)!=28 or n!=expected_n or row['offset']!=expected_offset:return False
        expected_pd[0:2]=bytes(2);expected_pd[8:12]=bytes(4)
        expected_pd[2:4]=(int.from_bytes(expected_pd[2:4],'little')&0xc000).to_bytes(2,'little')
        expected_pd[4:6]=row['offset'].to_bytes(2,'little')
        raw_control=11 if tx_mcs_required else 0 if periodic and version>=2 and not row['arg'] else 2
        expected_pd[18]=(expected_pd[18]&0xc0)|raw_control
        expected_pd[22:24]=bytes(2)  # fixture flush callback leaves aux8 zero
        length=n+(0 if profile.startswith('plain') else 4)
        expected_pd[24:26]=((int.from_bytes(expected_pd[24:26],'little')&0xf800)|length).to_bytes(2,'little')
        expected_pd[26:28]=(int.from_bytes(expected_pd[26:28],'little')&0xf000).to_bytes(2,'little')
        if pd!=expected_pd or row['raw']!=length:return False
        if periodic:expected_input=expected['body']
        else:
            seed=0x63fbb831;expected_input=bytearray()
            for _ in range(n):seed=(seed*1664525+1013904223)&0xffffffff;expected_input.append(seed>>24)
        if bytes.fromhex(row['pcm'])!=expected_input:return False
        if not profile.endswith('-unaligned-probe') and row['offset']%4:return False
        # Original constructors may write descriptors and queue RAM only.
        # No CPU store in the actual constructor slice may fill an EM header.
        if any(x['op']=='W' and not 0x49010040<=x['address']<0x49010078 for x in row['em_accesses']):return False
        if row['kind'] in (6,21) and not any(x['op']=='W' and x['address']==0x49010040 and
            x['width']==2 and x['value']==92 for x in row['em_accesses']):return False
        if tx_mcs_required:
            selected=[x for x in row['em_accesses'] if x.get('op')=='W' and x.get('address')==0x49010040+18]
            if any(x.get('width')!=1 or type(x.get('value')) is not int for x in selected):return False
            writes=[x['value']&15 for x in selected]
            if writes!=[2,11]*row['captures']:return False
    elif counts:return False
    return True


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name');p.add_argument('--qemu',required=True,type=Path)
    p.add_argument('--probe-dir',required=True,type=Path)
    p.add_argument('--profiles',nargs='+',choices=PROFILES,default=['plain','secure','secure-unaligned-probe'])
    p.add_argument('--tx-mcs',action='store_true',help='periodic-body/arg1 only: actual owned C MCS hook before original native queue publication; no RF proof')
    p.add_argument('--block-start',action='store_true',help='explicit F=B storage for secure timed-sdu only; same BODY323/original constructors, no RF claim')
    p.add_argument('--native-rx-body',action='store_true',help='native-rx-length only: select actual periodic BODY raw capacity and check capacity-1/capacity/capacity+1 with MIC query')
    p.add_argument('--native-rx-length',action='store_true',help='native-receive only: original Controller RX length instructions and14 bounded RX/decoder rejection cases; MIC query remains a fixture')
    p.add_argument('--native-receive',action='store_true',help='formal-sdu only: actual raw RX ISR copy/free/FIFO/task adapter; declared transport/ROM length/control clocks remain fixtures')
    p.add_argument('--formal-local-fifo',action='store_true',help='formal-sdu only: actual FIFO BODY submission and untimed standard decoder; declared local arrival, not protocol r1 or RF owner proof')
    p.add_argument('--counter-functions',choices=('fixture','native'),default='fixture',help='single/direct/formal/timed-sdu: execute pinned original counter helpers on declared env/SED fixtures; not scheduler/RF identity proof')
    p.add_argument('--case-set',choices=('ownership','periodic-body','periodic-pair','pair-window','prefix-marker','direct-sdu','single-sdu','formal-sdu','timed-sdu'),default='ownership',
        help='periodic-body composes actual SDU codec/native C/original constructor; test input only, NOT a proven WS63 wire mode')
    a=p.parse_args()
    if a.block_start and (a.case_set!='timed-sdu' or a.profiles!=['secure']):p.error('block-start requires explicit secure timed-sdu only')
    if a.tx_mcs and (a.case_set!='periodic-body' or any(n not in ('plain','secure') for n in a.profiles)):p.error('tx-mcs requires explicit periodic-body plain/secure profiles')
    native_counters=a.counter_functions=='native'
    if a.native_rx_body and not a.native_rx_length:p.error('native-rx-body requires explicit native-rx-length')
    if a.native_rx_length and not a.native_receive:p.error('native-rx-length requires explicit native-receive')
    if a.native_receive and (a.case_set!='formal-sdu' or a.formal_local_fifo):p.error('native-receive requires timed formal-sdu, not local FIFO or other case sets')
    if a.formal_local_fifo and a.case_set!='formal-sdu':p.error('formal-local-fifo requires explicit formal-sdu')
    if a.case_set in ('formal-sdu','timed-sdu') and not native_counters:p.error('formal/timed-sdu requires explicit original --counter-functions native')
    if native_counters and (a.case_set not in ('single-sdu','direct-sdu','formal-sdu','timed-sdu') or any(n not in ('plain','secure') for n in a.profiles)):
        p.error('native counters require single/direct/formal/timed-sdu and explicit plain/secure profiles')
    if len(set(a.profiles))!=len(a.profiles):p.error('duplicate profiles')
    if (any(n.endswith('-prefix-marker') for n in a.profiles) and a.case_set!='prefix-marker') or (a.case_set=='prefix-marker' and not all(n.endswith('-prefix-marker') for n in a.profiles)):
        p.error('prefix-marker requires explicit plain-prefix-marker/secure-prefix-marker profiles only')
    if a.case_set in ('periodic-body','periodic-pair','pair-window','direct-sdu','single-sdu','formal-sdu','timed-sdu') and any(n not in ('plain','secure') for n in a.profiles):
        p.error('periodic body/pair requires explicit --profiles plain secure; no unaligned/capture variants')
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('new artifact directory name required')
    qemu=a.qemu.resolve()
    if not qemu.is_file() or b'WS63 strict ROM: illegal instruction' not in qemu.read_bytes():
        p.error('explicit local WS63 strict-ROM QEMU required')
    if sha(LIB)!=PIN:p.error('Controller archive identity changed')
    if not RUNTIME.is_file():p.error('matching installed ilp32f runtime archive required')
    deps=['ws63_sle_vendor_probe.py','ws63_iob_txpd_probe.py','ws63_iob_overlay.py']
    if not all((a.probe_dir/n).is_file() for n in deps):p.error('local RSP/instruction observer dependency missing')
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir(exist_ok=False,parents=True)
    source=ROOT/'src/application/ws63/ws63_audio';shutil.copytree(source,out/'source')
    shutil.copy2(__file__,out/'driver.py')
    shutil.copy2(ROOT/'tools/ws63_audio/configs/native_tx_contract.ld',out/'native_tx_contract.ld')
    support=out/'probe-support';support.mkdir()
    for name in deps:shutil.copy2(a.probe_dir/name,support/name)
    sys.path.insert(0,str(support))
    from ws63_sle_vendor_probe import RSP
    from ws63_iob_txpd_probe import memory_access
    cases=TIMED_CASES if a.case_set=='timed-sdu' else FORMAL_CASES if a.case_set=='formal-sdu' else PERIODIC_CASES if a.case_set=='periodic-body' else PAIR_CASES if a.case_set=='periodic-pair' else PAIR_WINDOW_CASES if a.case_set=='pair-window' else PREFIX_CASES if a.case_set=='prefix-marker' else DIRECT_CASES if a.case_set=='direct-sdu' else SINGLE_CASES if a.case_set=='single-sdu' else CASES
    if a.tx_mcs:cases=[(n,1) for n in range(22,32)]
    provenance=dict(tx_mcs_version=int(a.tx_mcs),repository=repository_state(),block_start_version=int(a.block_start),profile_contract_version=2,owned_storage_version=1,native_input_contract_version=3,
        case_set=a.case_set,native_receive_version=int(a.native_receive),native_rx_length_version=int(a.native_rx_length),native_rx_body_version=int(a.native_rx_body),timed_sdu_version=int(a.case_set=='timed-sdu'),formal_local_fifo_version=int(a.formal_local_fifo),counter_functions_version=int(native_counters),counter_input_scope='declared env post-START group and SED TX/RX fixtures, not ES/EEQ or real RF',prefix_marker_version=int(a.case_set=='prefix-marker'),
        pair_window_contract_version=int(a.case_set=='pair-window'),
        retirement_join_version=int(a.case_set in ('periodic-pair','pair-window','direct-sdu','single-sdu')),
        rx_identity_version=int(a.case_set in ('periodic-pair','pair-window','direct-sdu','single-sdu')),
        single_contract_version=int(a.case_set=='single-sdu'),
        direct_contract_version=int(a.case_set=='direct-sdu'),
        framing_layout_version=int(a.case_set in ('direct-sdu','single-sdu')),
        formal_core_version=int(a.case_set=='formal-sdu'),
        timed_sdu_scope='complete business SDU receipt -> actual collection assignment -> actual native copy -> original constructor/retirement; parent clock, allocator, MIC and retirement indications remain fixtures; no formal app/RF claim' if a.case_set=='timed-sdu' else None,
        native_rx_body_scope='explicit software periodic BODY raw capacity only, public PCM pool/opaque ABI unchanged; boundary packets are not formal valid PCM' if a.native_rx_body else None,
        native_rx_length_scope='original pinned Controller archive RX length function, actual adapter rejection/decoder ownership boundaries; MIC-enabled query remains a fixture; not hardware stripping proof' if a.native_rx_length else None,
        native_receive_scope='actual raw RX adapter copy-before-free, pinned borrowed FIFO, original RX counter, standard assembler, formal core/sink; task bridge/transport/MIC query/native parent retirement are fixtures; length query is a fixture unless native_rx_length_version1; no RF/MIC/negotiation proof' if a.native_receive else None,
        formal_core_scope='eight public320B/10ms submits, periodic callbacks, absolute local digital consumption, STOP drain/START state reuse; control/transport/clock/capabilities are fixtures; no PCM sent after restart' if a.case_set=='formal-sdu' else None,
        periodic_delivery_scope='actual receipt/collection selection with fixture parent clock; no RX/r1/physical guarantee' if a.case_set=='timed-sdu' else 'local untimed standard BODY, declared transport arrival; no protocol r1' if a.formal_local_fifo else 'existing timed fixture when formal-sdu',
        input_contract='complete business SDU -> actual immutable timing/receipt -> codec/native prefix copy; not a board mode' if a.case_set=='timed-sdu' else 'public PCM submit -> original construction -> declared transport -> periodic/core callback/digital sink; not a board mode' if a.case_set=='formal-sdu' else 'complete business SDU; codec views/native prefix copy; not a board mode' if a.case_set in ('direct-sdu','single-sdu') else 'explicit periodic adaptation BODY test input' if a.case_set in ('periodic-body','periodic-pair','pair-window') else 'opaque native input',
        profiles={n:dict(mic_bytes=0 if n.startswith('plain') else 4,alignment=1 if n.endswith('-unaligned-probe') else 4,
            capture='component-layout-hook' if n=='secure-aligned' or n.endswith('-unaligned-probe') else 'post-producer-return-fixture-no-component-hooks') for n in a.profiles},
        qemu=dict(path=str(qemu),sha256=sha(qemu)),
        runtime=dict(path=str(RUNTIME),sha256=sha(RUNTIME)),
        controller=dict(path=str(LIB),sha256=PIN),probe_dependencies={n:sha(support/n) for n in deps},
        sources={str(x.relative_to(out)):sha(x) for x in (out/'source').rglob('*') if x.is_file()})
    (out/'inputs.json').write_text(json.dumps(provenance,indent=2)+'\n')
    commands=[];rows=[]
    try:
        for profile in a.profiles:
            elf,symbols=build(out,profile,commands,a.case_set,native_counters,a.formal_local_fifo,a.native_receive,a.native_rx_length,a.native_rx_body,a.block_start,a.tx_mcs)
            for kind,arg in cases:
                row=run_case(elf,symbols,qemu,kind,arg,out/profile,RSP,memory_access,native_counters,a.formal_local_fifo,a.native_receive,a.native_rx_length,a.native_rx_body,a.tx_mcs)
                if a.tx_mcs:row['tx_mcs_version']=1
                if a.block_start:row['block_start_version']=1
                row.update(profile=profile,independent_pass=independent_review(row,profile,
                    rx_identity_required=a.case_set in ('periodic-pair','pair-window','direct-sdu','single-sdu'),
                    layout_required=a.case_set in ('direct-sdu','single-sdu'),counter_functions_required=native_counters,
                    formal_core_required=a.case_set=='formal-sdu',formal_local_fifo_required=a.formal_local_fifo,timed_sdu_required=a.case_set=='timed-sdu',native_receive_required=a.native_receive,native_rx_length_required=a.native_rx_length,native_rx_body_required=a.native_rx_body,block_start_required=a.block_start,tx_mcs_required=a.tx_mcs));rows.append(row)
                print(profile,kind,arg,row['passed'],row['independent_pass'],flush=True)
    except Exception as error:
        (out/'failure.json').write_text(json.dumps(dict(error=repr(error)),indent=2)+'\n');raise
    passed=bool(rows) and all(r['passed'] and r['independent_pass'] for r in rows)
    report=dict(passed=passed,hardware_validation=False,header_owner_proven=False,
        scope='Actual C owner and original RV32 constructors; allocator, clock, MIC query, lists and retirement fixtures; no cipher, scheduler, RF or board lifetime proof',
        case_set=a.case_set,tx_mcs_version=int(a.tx_mcs),block_start_version=int(a.block_start),native_receive_version=int(a.native_receive),native_rx_length_version=int(a.native_rx_length),native_rx_body_version=int(a.native_rx_body),timed_sdu_version=int(a.case_set=='timed-sdu'),formal_local_fifo_version=int(a.formal_local_fifo),counter_functions_version=int(native_counters),formal_core_version=int(a.case_set=='formal-sdu'),standard_sdu_identity_on_wire_proven=False,
        expected_cases=len(a.profiles)*len(cases),completed_cases=len(rows),cases=rows)
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
