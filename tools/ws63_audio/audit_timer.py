#!/usr/bin/env python3
"""Read-only pinned ROM and packed timer patch evidence. No device access."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
from prepare_overlay import ROOT, TOOL, COMMON_LIB, COMMON_PIN, HOST_LIB, HOST_PIN
from stack_audit import instructions
from provenance import repository_state

ROM_PIN='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db'
ROM=ROOT/'artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin'
CFG=ROOT/'src/build/config/target_config/ws63/patch_config/ws63-liteos-app.cfg'


def patch_check(data, target):
    # Fixed SDK packing:194 eight-byte remap entries, three-word CMP header;
    # two data entries precede code entries. Index8 is timer_update in cfg.
    pos=0x400+16+8*8;cmp=0x400+194*8
    if len(data)<cmp+12+9*4:raise ValueError('truncated patch image')
    a,b=struct.unpack_from('<II',data,pos)
    entry=struct.unpack_from('<I',data,cmp+12+8*4)[0]
    base=struct.unpack_from('<I',data,cmp+4)[0]
    hi=a&0xfffff000;hi=hi-(1<<32) if hi&(1<<31) else hi
    lo=b>>20;lo=lo-4096 if lo&2048 else lo
    decoded=(0x10a2e4+hi+lo)&0xffffffff
    if entry!=0x10a2e5 or base!=0x14c000 or (a&0xfff)!=0x317 or (b&0xfffff)!=0x30067 or decoded!=target:
        raise ValueError('timer packed remap/CMP mismatch')
    return {'file_offset':hex(pos),'cmp_file_offset':hex(cmp+12+8*4),'rom_entry':hex(entry&~1),'target':hex(decoded)}



def host_lifetime_edges(assembly, symbols):
    """Selected text-bound edges only; no claim of cancellation/ABA safety."""
    expected={
        'gle_hci_command_check_send':('timer_add_lite','__wrap_fsm_event_func_external'),
        'gle_hci_command_rtx':('gle_hci_command_remove',),
        'timer_expire_lite':('fsm_event_func_external',),
        'timer_expire_in_sch_lite':('btos_free','osTimerDelete'),
        'timer_del_lite':('btos_free','osTimerDelete'),
        'osTimerDelete':('LOS_SwtmrDelete',),
        'LOS_SwtmrDelete':(),
        'OsSwtmrTask':(),
    }
    parsed=instructions(assembly);functions={}
    for name,targets in expected.items():
        matches=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [tT] '+re.escape(name)+r'$',symbols,re.M)
        if len(matches)!=1:raise ValueError('missing/ambiguous Host timer function '+name)
        start,size=(int(v,16) for v in matches[0])
        rows=[(a,op,args) for a,op,args in parsed if start<=a<start+size]
        if not size or not rows:raise ValueError('missing Host timer body '+name)
        edges={target:[hex(a) for a,op,args in rows if op in ('jal','jal16','j','j16','call','tail')
                       and '<'+target+'>' in args] for target in targets}
        if not all(edges.values()):raise ValueError('Host timer edge changed: '+name)
        functions[name]={'address':hex(start),'size':size,'edges':edges,'instructions':rows}
    return {'scope':'pinned selected native timer edges, not lifetime safety or parameter activation',
        'functions':functions,'normal_expiry_uses_unwrapped_queue':True,
        'allocation_failure_uses_wrapped_queue':True,'full_acceptance':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);p.add_argument('name');p.add_argument('--rom',type=Path,default=ROM);p.add_argument('--host-lifetime',action='store_true',help='also extract pinned common FSM and selected HCI timer edges, not a safety proof');a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('new artifact name required')
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir(exist_ok=False)
    report={'scope':'static ROM/packed patch evidence, NOT timing/coexistence/hardware acceptance','repository':repository_state(),'commands':[],'inputs':{},'outputs':{}}
    def run(name,cmd,binary=False):
        report['commands'].append(list(map(str,cmd)));v=subprocess.check_output(cmd);(out/name).write_bytes(v);report['outputs'][name]=hashlib.sha256(v).hexdigest();return v if binary else v.decode()
    try:
        elf=a.build/'ws63-audio.elf';binary=a.build/'ws63-audio.bin';objdump=TOOL/'riscv32-linux-musl-objdump'
        for f in (a.rom,elf,binary,CFG,objdump,TOOL/'riscv32-linux-musl-nm',Path(__file__)):
            report['inputs'][str(f.resolve())]=hashlib.sha256(f.read_bytes()).hexdigest()
        if len(a.rom.read_bytes())!=0x4c000 or report['inputs'][str(a.rom.resolve())]!=ROM_PIN:raise ValueError('ROM version mismatch')
        pairs=[l.split() for l in CFG.read_text().split('[Function]',1)[1].splitlines() if l.strip() and not l.lstrip().startswith('#')]
        if pairs[8]!=['timer_update_timers_time','timer_update_timers_time_patch']:raise ValueError('patch layout changed')
        symbols=run('symbols.txt',[TOOL/'riscv32-linux-musl-nm','-S',elf]);syms={m[2]:int(m[0],16) for m in re.findall(r'^([0-9a-f]+)\s+(?:[0-9a-f]+\s+)?([A-Za-z])\s+(\S+)$',symbols,re.M)}
        for name,addr in {'uapi_timer_create':0x10a76c,'uapi_timer_start':0x10a816,'uapi_timer_stop':0x10a8da,'timer_process_timers':0x10a344,
                          'btc_timer_set':0x134516,'btc_timer_cancel':0x1345ba,
                          'dts_read_clock_in_10ms':0x1364ce}.items():
            if syms.get(name)!=addr:raise ValueError('timer entry changed: '+name)
        report['packed_patch']=patch_check(binary.read_bytes(),syms['timer_update_timers_time_patch'])
        run('timer-rom.asm',[objdump,'-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000','--start-address=0x10a2e4','--stop-address=0x10abc0',a.rom])
        # Controller termination uses its own ROM timer, not the public PCM
        # deadline lease. Preserve its actual conversion for timeout audits.
        run('btc-timer-rom.asm',[objdump,'-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000','--start-address=0x134410','--stop-address=0x1346e6',a.rom])
        run('btc-clock-rom.asm',[objdump,'-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000','--start-address=0x13648e','--stop-address=0x1364d6',a.rom])
        for name in ['timer_patch_init','hal_timer_v150_get_current_value_ram','timer_update_timers_time_patch']:
            run(name+'.asm',[objdump,'-d','--disassemble='+name,elf])
        if a.host_lifetime:
            for lib,pin in ((COMMON_LIB,COMMON_PIN),(HOST_LIB,HOST_PIN)):
                report['inputs'][str(lib)]=hashlib.sha256(lib.read_bytes()).hexdigest()
                if report['inputs'][str(lib)]!=pin:raise ValueError('Host timer library version changed')
            run('fsm.c.obj',[TOOL/'riscv32-linux-musl-ar','p',COMMON_LIB,'fsm.c.obj'],binary=True)
            run('fsm-relocations.asm',[objdump,'-dr',out/'fsm.c.obj'])
            selected=[]
            for name in ('gle_hci_command_check_send','gle_hci_command_rtx','timer_expire_lite',
                         'timer_expire_in_sch_lite','timer_del_lite','osTimerDelete','LOS_SwtmrDelete','OsSwtmrTask'):
                selected.append(run(name+'.asm',[objdump,'-d','--disassemble='+name,elf]))
            kernel=ROOT/'src/kernel/liteos/liteos_v208.5.0/Huawei_LiteOS'
            for rel in ('compat/cmsis/cmsis_liteos2.c','kernel/base/los_swtmr.c','kernel/base/include/los_swtmr_pri.h'):
                source=kernel/rel;data=source.read_bytes();(out/source.name).write_bytes(data)
                report['inputs'][str(source)]=hashlib.sha256(data).hexdigest()
                report['outputs'][source.name]=hashlib.sha256(data).hexdigest()
            report['host_lifetime']=host_lifetime_edges('\n'.join(selected),symbols)
        report['pass']=True
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as e:report['pass']=False;report['error']=str(e)
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'pass':report['pass'],'result':str(out/'result.json'),'error':report.get('error')}))
    return 0 if report['pass'] else 1


if __name__=='__main__':raise SystemExit(main())
