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


def source_irq_binding(build):
    """Actual main/ROM timer1 identity; not IRQ assertion or latency proof."""
    from compiled_evidence import Functions
    from firmware_equivalence import allocated_bytes
    rom=ROM.read_bytes()
    if len(rom)!=0x4c000 or hashlib.sha256(rom).hexdigest()!=ROM_PIN:raise ValueError('pinned timer ROM required')
    symbols=(build/'symbols.txt').read_text();selected=Functions((build/'linked.asm').read_text(),symbols).code('main')
    def sym(name):
        r=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? [A-Za-z] '+re.escape(name)+r'$',symbols,re.M)
        if len(r)!=1:raise ValueError('one timer binding symbol required: '+name)
        return int(r[0],16)
    expected={'timer1_irq_handler':0x10aabc,'timer_int_callback':0x10a504,'uapi_timer_adapter':0x10a61c,
        'timer_process_timers':0x10a344,'timer_port_register_irq':0x10ab14,
        'g_timers_manager':0x180510,'g_timerlist_1':0x180448,'g_hal_timer_callback':0x18055c}
    if any(sym(n)!=a for n,a in expected.items()):raise ValueError('timer1 ROM/layout identity changed')
    sites=[i for i,(_,op,arg) in enumerate(selected) if op in ('jal','jal16') and arg.endswith('<uapi_timer_adapter>')]
    if len(sites)!=1:raise ValueError('one actual main timer adapter call required')
    i=sites[0]
    if ([(o,a) for _,o,a in selected[i-3:i]]!=[('lbu','a2,27(a5)'),('li','a1,27'),('li','a0,1')] or
        selected[i-4][1:]!=('l.li','a5,0x'+format(sym('m_auc_int_pri'),'x'))):
        raise ValueError('actual timer adapter index/IRQ/priority arguments changed')
    priority=allocated_bytes((build/'ws63-audio.elf').read_bytes(),sym('m_auc_int_pri')+27,1)[0]
    handlers=struct.unpack_from('<3I',rom,0xab98)
    if handlers!=(0x10aaa8,0x10aabc,0x10aad0):raise ValueError('ROM timer dispatch table changed')
    return dict(ROM_sha256=ROM_PIN,ELF_sha256=hashlib.sha256((build/'ws63-audio.elf').read_bytes()).hexdigest(),
        index=1,irq=27,handler=handlers[1],priority_argument=priority,main_callsite=selected[i][0],
        symbols=expected,slot_count=6,slot_stride=20,manager_stride=16,
        ROM_evidence=[dict(begin=hex(a),end=hex(b),sha256=hashlib.sha256(rom[a-0x100000:b-0x100000]).hexdigest())
            for a,b in ((0x10a344,0x10a3bc),(0x10a504,0x10a546),(0x10aabc,0x10aad0),(0x10ab14,0x10ab4a))],
        scope=source_irq_binding.__doc__,root_cause_proven=False,full_acceptance=False)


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




def absolute_deadline_edges(assembly, symbols):
    """Selected real FUNC call sites, not all-path control/data flow or WCET.

    Host models verify state/ownership; these sites reject an old one-sample
    image and calls found only in adjacent data or another function.
    """
    name='ws63_native_deadline_at'
    matches=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [tT] '+name+r'$',symbols,re.M)
    if len(matches)!=1:raise ValueError('missing/ambiguous absolute deadline FUNC')
    start,size=(int(x,16) for x in matches[0])
    code=[i for i in instructions(assembly) if start<=i[0]<start+size]
    def sites(target):
        return [a for a,op,arg in code if op in ('jal','jal16','j','j16','call','tail') and
                re.search(r'<'+re.escape(target)+r'>$',arg)]
    clock=sites('uapi_tcxo_get_us');stop=sites('uapi_timer_stop');install=sites('uapi_timer_start')
    checks=dict(real_nonempty_func=bool(size and code),two_task_clock_sites=len(clock)==2,
        stop_then_refresh_then_start=bool(len(clock)==2 and len(stop)==len(install)==1 and
            clock[0]<stop[0]<clock[1]<install[0]))
    if not all(checks.values()):raise ValueError('absolute rearm selected calls changed: '+repr(checks))
    return dict(scope='Exact FUNC bounded call-site order only; no all-path CFG/dataflow, install/IRQ/CPU/physical bound or hardware acceptance',
        address=hex(start),size=size,checks=checks,clock_sites=clock,stop_sites=stop,start_sites=install,
        instructions=code,full_acceptance=False)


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


# Selected, version-controlled link boundaries. This is not a general call graph
# or proof of races/indirect execution. Alias sizes come from actual input text
# sections in the link map, never the next disassembly label/data region.
OWNED_EDGES = {
    'gle_hci_command_check_send': ('__wrap_timer_add_lite', '__wrap_fsm_event_func_external'),
    'gle_hci_ev_command_status_restart_ertx': ('__wrap_timer_restart_lite', '__wrap_fsm_event_func_external'),
    'native_gle_hci_command_remove': ('__wrap_timer_del_lite',),
    'native_gle_hci_command_clear': ('__wrap_timer_del_lite',),
    '__wrap_timer_add_lite': ('timer_add_lite', 'ws63_native_hci_owner_timer_claim', 'timer_add_owned'),
    '__wrap_timer_del_lite': ('timer_del_lite', 'delete_kernel'),
    '__wrap_timer_del_free_lite': ('timer_del_free_lite', '__wrap_timer_del_lite', 'btos_free'),
    'gle_sm_encrypt_change_cbk': ('__wrap_timer_del_free_lite',),
    'gle_sm_timer_repeated_attempts': ('__wrap_timer_del_free_lite',),
    'gle_dm_secu_link_remove_node': ('__wrap_timer_del_free_lite',),
    'timer_del_free_lite': ('timer_del_lite', 'btos_free'),
    '__wrap_timer_restart_lite': ('timer_restart_lite', '__wrap_timer_del_lite',
                                  'ws63_native_hci_owner_timer_current', 'timer_add_owned'),
    'timer_add_owned': ('osTimerNew', 'osTimerStart', 'LOS_MS2Tick'),
    'timer_expired': ('timer_enqueue',),
    'timer_enqueue': ('fsm_event_func_external',),
    'timer_finish': ('ws63_native_hci_owner_timer_current', 'gle_hci_command_error_new',
                     'gle_hci_command_remove', 'delete_kernel'),
    'timer_execute': ('timer_finish',),
    'timer_cancel': ('timer_finish',),
    'ws63_native_hci_timer_fallback': ('timer_enqueue',),
    '__wrap_fsm_event_func_external': ('ws63_native_hci_timer_fallback', 'fsm_event_func_external'),
    'ws63_native_hci_owner_quiescent': ('ws63_native_hci_timer_quiescent',),
    'delete_kernel': ('osTimerDelete',),
    'osTimerDelete': ('LOS_SwtmrDelete',),
}


def _owned_timer_edges(assembly, symbols, link_map, expected, callback_specs):
    parsed = instructions(assembly)
    bounds = {}
    for name in expected:
        if name.startswith('native_gle_hci_command_'):
            matches = re.findall(r'^([0-9a-f]+) T '+re.escape(name)+r'$', symbols, re.M)
            if len(matches) != 1: raise ValueError('missing/ambiguous native alias '+name)
            start = int(matches[0], 16)
            section = name.removeprefix('native_')
            rows = re.findall(r'^ \.text\.'+re.escape(section)+
                r'\n\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+) [^\n]*libbth_gle\.a\(gle_hci_cmd\.c\.obj\)$', link_map, re.M)
            rows = [(int(a,16),int(z,16)) for a,z in rows if int(a,16)==start]
            if len(rows) != 1: raise ValueError('missing/ambiguous native section '+name)
            size = rows[0][1]; actual = name
        else:
            suffix = r'(?:\.isra\.[0-9]+)?' if name in ('timer_finish','sm_finish') else ''
            if name == 'ws63_native_sm_timer_add.part': suffix = r'\.[0-9]+'
            matches = re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [tT] ('+re.escape(name)+suffix+r')$', symbols, re.M)
            if len(matches) != 1: raise ValueError('missing/ambiguous owned timer function '+name)
            a,z,actual = matches[0]; start,size = int(a,16),int(z,16)
        rows = [(a,op,args) for a,op,args in parsed if start<=a<start+size]
        if not size or not rows: raise ValueError('missing owned timer text '+name)
        bounds[name] = {'address':hex(start),'size':size,'symbol':actual,'instructions':rows}
    call_ops = ('jal','jal16','j','j16','call','tail')
    for name,targets in expected.items():
        rows = bounds[name]['instructions']; edges = {}
        for target in targets:
            actual = bounds.get(target,{}).get('symbol',target)
            edges[target] = [hex(a) for a,op,args in rows if op in call_ops and '<'+actual+'>' in args]
            if not edges[target]: raise ValueError('owned timer edge changed: '+name+' -> '+target)
        bounds[name]['edges'] = edges
        bounds[name]['indirect_calls'] = [hex(a) for a,op,args in rows if op in ('jalr','jr')]
    callbacks = {}
    for owner,register,target in callback_specs:
        address = int(bounds[target]['address'],16)
        locations = [hex(a) for a,op,args in bounds[owner]['instructions']
                     if op=='l.li' and args==register+',0x'+format(address,'x')]
        if not locations: raise ValueError('owned timer callback binding changed: '+target)
        callbacks[target] = locations
    return {'scope':'selected final ELF timer call and callback bindings only; NOT lifetime, 20ms activation or hardware acceptance',
            'functions':bounds,'callbacks':callbacks,'full_acceptance':False}


SM_EDGES = {
    'gle_sm_timer_link_restart': ('__wrap_timer_restart_lite','__wrap_fsm_event_func_external'),
    'gle_sm_timer_repeated_attempts': ('__wrap_timer_restart_lite','__wrap_timer_del_free_lite'),
    'gle_sm_timer_rtx': ('gle_sm_timer_repeated_attempts','__wrap_timer_del_lite'),
    'gle_sm_encrypt_change_cbk': ('__wrap_timer_del_free_lite','__wrap_gle_sm_timer_repeated_attempts'),
    'gle_sm_cmd_fail_pdu_proc': ('__wrap_gle_sm_timer_repeated_attempts',),
    'gle_dm_secu_link_remove_node': ('__wrap_timer_del_free_lite',),
    'gle_disconnect_create_cfm': ('__wrap_gle_sm_link_release',),
    'gle_sm_link_release': ('__wrap_timer_del_lite',),
    'gle_sm_cleanup': ('__wrap_timer_del_lite','gle_dm_secu_link_remove_all'),
    '__wrap_gle_sm_timer_link_restart': ('gle_sm_timer_link_restart','sm_leave'),
    '__wrap_gle_sm_timer_repeated_attempts': ('gle_sm_timer_repeated_attempts','sm_leave'),
    '__wrap_gle_sm_link_release': ('ws63_native_sm_timer_delete','gle_sm_link_release','sm_leave'),
    '__wrap_timer_add_lite': ('ws63_native_sm_timer_add',),
    '__wrap_timer_restart_lite': ('ws63_native_sm_timer_restart',),
    '__wrap_timer_del_lite': ('ws63_native_sm_timer_delete',),
    '__wrap_timer_del_free_lite': ('ws63_native_sm_timer_dispose',),
    '__wrap_fsm_event_func_external': ('ws63_native_sm_timer_fallback',),
    'ws63_native_sm_timer_add': ('ws63_native_sm_timer_add.part',),
    'ws63_native_sm_timer_add.part': ('osTimerNew','osTimerStart','LOS_MS2Tick'),
    'ws63_native_sm_timer_restart': ('ws63_native_sm_timer_delete','ws63_native_sm_timer_add.part'),
    'ws63_native_sm_timer_delete': ('sm_delete_kernel',),
    'ws63_native_sm_timer_dispose': ('ws63_native_sm_timer_delete',),
    'ws63_native_sm_timer_fallback': ('sm_enqueue',),
    'sm_leave': ('sm_enqueue',),
    'sm_expired': ('sm_enqueue',),
    'sm_enqueue': ('fsm_event_func_external',),
    'sm_execute': ('sm_finish',),
    'sm_cancel': ('sm_finish',),
    'sm_finish': ('gle_dm_secu_link_find_by_handle','gle_sm_timer_rtx','sm_delete_kernel'),
    'sm_delete_kernel': ('osTimerDelete',),
    'parent_auth_queues': ('ws63_native_sm_timer_quiescent',),
    'parent_auth_retired': ('ws63_native_sm_timer_get_stats',),
}
for _caller in ('gle_sm_pairing_req','gle_sm_pairing_start_core','gle_sm_pairing_rsp',
                'gle_sm_pairing_cfm','gle_sm_dhkey_check','gle_sm_authentication_sdu_send','gle_sm_dhkey_check_recv'):
    SM_EDGES[_caller] = ('__wrap_gle_sm_timer_link_restart',)


def _free_gate_edges(expected,free_gate):
    if type(free_gate) is not bool:raise ValueError('typed native free gate required')
    if not free_gate:return expected
    result={name:tuple('__wrap_btos_free' if target=='btos_free' else target for target in targets)
            for name,targets in expected.items()}
    result['__wrap_btos_free']=('btos_free',)
    return result


def owned_timer_edges(assembly, symbols, link_map,free_gate=False):
    return _owned_timer_edges(assembly,symbols,link_map,_free_gate_edges(OWNED_EDGES,free_gate),
        (('timer_add_owned','a0','timer_expired'),('timer_enqueue','a1','timer_execute'),('timer_enqueue','a2','timer_cancel')))


def sm_timer_edges(assembly, symbols, link_map,free_gate=False):
    return _owned_timer_edges(assembly,symbols,link_map,_free_gate_edges(SM_EDGES,free_gate),
        (('ws63_native_sm_timer_add.part','a0','sm_expired'),('sm_enqueue','a1','sm_execute'),('sm_enqueue','a2','sm_cancel')))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);p.add_argument('name');p.add_argument('--rom',type=Path,default=ROM);p.add_argument('--host-lifetime',action='store_true',help='also extract pinned common FSM and selected HCI timer edges, not a safety proof');p.add_argument('--owned-hci',action='store_true',help='audit selected owned HCI timer final link bindings');p.add_argument('--absolute-rearm',action='store_true',help='check selected final FUNC stop/refresh/start sites; models own semantics, no timing bound');a=p.parse_args()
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
        if a.absolute_rearm:
            selected=run('deadline-at.asm',[objdump,'-d','--disassemble=ws63_native_deadline_at',elf])
            report['absolute_rearm']=absolute_deadline_edges(selected,symbols)
        if a.host_lifetime or a.owned_hci:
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
            if a.host_lifetime:report['host_lifetime']=host_lifetime_edges('\n'.join(selected),symbols)
            if a.owned_hci:
                link_map=a.build/'ws63-audio.map'
                report['inputs'][str(link_map.resolve())]=hashlib.sha256(link_map.read_bytes()).hexdigest()
                full=run('owned-linked.asm',[objdump,'-d',elf])
                report['owned_hci']=owned_timer_edges(full,symbols,link_map.read_text())
        report['pass']=True
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as e:report['pass']=False;report['error']=str(e)
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'pass':report['pass'],'result':str(out/'result.json'),'error':report.get('error')}))
    return 0 if report['pass'] else 1


if __name__=='__main__':raise SystemExit(main())
