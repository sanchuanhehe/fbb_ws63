#!/usr/bin/env python3
"""Actual scheduler C + pinned native constructor/API/ROM software composition.

No board, USB, RF, flashing or reset. Uses the existing local QEMU/RSP observer;
ES/list/priority/clock/IRQ remain fixtures; default duration is modeled, explicit ROM mode executes it.
This does NOT authorize a live/effective-event/AUTO geometry update.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from native_tx_contract import ROOT, TOOL, LIB, PIN, RUNTIME, sha, symbol_table, registers
from provenance import repository_state

ROM=ROOT/'artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin'
ROM_PIN='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db'
MEMBERS={'evt_task_gle_iob.c.obj':('evt_task_gle_iob_create_es_task',),
         'evt_task_fsm.c.obj':('evt_task_comm_task_start','evt_task_comm_task_update'),
         'evt_sched_ram.c.obj':('evt_sched_update_task',)}
SECTIONS={'rom_check':(0x139cec,16),'rom_update':(0x139dd4,80)}
FIXTURES=['ES insertion and task list','priority lookup/table','es_dur_compute (including injected failure/delay)',
          'TCXO, IRQ and caller event/resource guard','prepared native timing carrier, NOT full LM/create path']

def original_argument(role):
    expected=(0x2e0001).to_bytes(4,'little')+(1000).to_bytes(4,'little')+(160).to_bytes(4,'little')
    expected+=(12750).to_bytes(4,'little')+(12500).to_bytes(4,'little')+bytes(6)+(20).to_bytes(2,'little')
    expected+=bytes((0x83,role,2,5,0,0,0,0))
    return expected


def validate(row):
    """Independent bytes/coverage/outcome check; C success alone is insufficient."""
    try:return _validate(row)
    except (KeyError,TypeError,ValueError,IndexError,OverflowError):return False


def _validate(row,geometry=(80,6250,6500)):
    for key in ('kind','role','status','line','retained','inserted','duration_calls','guard_calls'):
        if type(row[key]) is not int:return False
    kind=row['kind'];role=row['role']
    if kind not in range(9) or role not in (0,1) or row['status']!=1 or row['line'] or row['inserted']!=1:return False
    expected=original_argument(role)
    captured=bytearray(expected)
    if kind==2:captured[31]=6  # declared captured-input corruption, not original ctor output
    entries=row['entries'];names=[x['name'] for x in entries]
    base=['evt_task_gle_iob_create_es_task','evt_task_comm_task_start']
    if names[:2]!=base or bytes.fromhex(entries[1]['argument'])!=expected or bytes.fromhex(row['captured_after'])!=captured:return False
    before=bytes.fromhex(row['before']);after=bytes.fromhex(row['after'])
    if len(before)!=72 or len(after)!=72:return False
    if kind in (2,3):
        return names==base and row['retained']==0 and not row['rom_writes'] and before==after and row['duration_calls']==0 and row['guard_calls']==(0 if kind==2 else 1)
    base+=['evt_task_comm_task_update','evt_sched_update_task']
    if kind!=4:base+=['es_check_param','es_update_elt_by_param']
    if names!=base or row['retained']!=1:return False
    native=bytes.fromhex(entries[2]['argument']);want=bytearray(expected)
    want[8:20]=b''.join(v.to_bytes(4,'little') for v in geometry)
    if native!=want:return False
    if kind==4:return before==after and not row['rom_writes'] and row['duration_calls']==0 and row['guard_calls']==1
    wanted=bytearray(before)
    wanted[4:16]=b''.join(v.to_bytes(4,'little') for v in (geometry[0],geometry[1]+(kind==6),geometry[2]))
    wanted[32]=wanted[35]=0x43
    if after!=wanted or row['duration_calls']!=1 or row['guard_calls']!=2:return False
    stores=row['rom_writes'];expected_stores={4:(4,geometry[0]),8:(4,geometry[1]),12:(4,geometry[2]),16:(4,0),24:(1,0),25:(1,0),30:(1,0x21),31:(1,0x32),32:(1,0x43)}
    if len(stores)!=len(expected_stores) or {x['offset'] for x in stores}!=set(expected_stores):return False
    return all(type(x['offset']) is int and type(x['width']) is int and type(x['value']) is int and
        expected_stores.get(x['offset'])==(x['width'],x['value']) and 0x139dd4<=int(x['pc'],16)<0x139e24 for x in stores)


# Native shared state values under declared model task fixtures. These are
# NOT microsecond guarantees or WS63 audio capability/profile declarations.
DURATION_EXPECTED=(
    (22500,1755,0,0),(22500,1755,0,1),(7500,1755,1,0),
    (1250,1130,0,0),(1250,1130,1,1),(12500,1755,1,0),
    (22500,1755,1,0),(1250,1250,1,0),(3750,1755,2,0),(7500,1755,0,0))


def duration_expected(scenario):
    v0,v6,n47,n82=DURATION_EXPECTED[scenario]
    state=v0.to_bytes(2,'little')+(2500).to_bytes(2,'little')+(3750).to_bytes(2,'little')+v6.to_bytes(2,'little')+n47.to_bytes(2,'little')+n82.to_bytes(2,'little')
    return state,[[15,n47,1],[25,n82,1]]  # third value is RAW a2, not a third-argument interpretation


# Exact observed instruction branch writes, independently specified from the
# native code; retain repeated clamps and counter increments, not only totals.
DURATION_WRITES=(
    (),((10,1,0x139ac8),),
    ((8,1,0x139aae),(0,7500,0x139b6e),(6,1755,0x139b7c)),
    ((0,1250,0x139b8c),(6,1130,0x139b9a)),
    ((8,1,0x139aae),(10,1,0x139ac8),(0,7500,0x139b6e),(6,1755,0x139b7c),(0,1250,0x139b8c),(6,1130,0x139b9a)),
    ((8,1,0x139aae),(0,12500,0x139b6e),(6,1755,0x139b7c)),
    ((8,1,0x139aae),),
    ((8,1,0x139aae),(0,1250,0x139b6e),(6,1250,0x139b7c)),
    ((8,1,0x139aae),(8,2,0x139aae),(0,3750,0x139b6e),(6,1755,0x139b7c)),
    ((0,7500,0x139b6e),(6,1755,0x139b7c)))


def duration_stores(writes,state,scenario):
    expected=[(0,4,0x09c457e4,0x139a66),(4,4,0x06db0ea6,0x139a6e),(8,4,0,0x139a70)]
    expected += [(offset,2,value,pc) for offset,value,pc in DURATION_WRITES[scenario]]
    if any(type(x[k]) is not int for x in writes for k in ('offset','width','value')):return False
    if [(x['offset'],x['width'],x['value'],int(x['pc'],16)) for x in writes]!=expected:return False
    replay=bytearray(12)
    for x in writes:replay[x['offset']:x['offset']+x['width']]=x['value'].to_bytes(x['width'],'little')
    return replay==state


def validate_rom_duration(row):
    try:
        if row.get('duration_mode')!='rom' or row.get('duration_counter_source')!='actual original ROM entry breakpoint':return False
        scenario=row['scenario'];kind=row['kind']
        if type(scenario) is not int or scenario not in range(10) or kind not in (0,2,3,4,5,8):return False
        entries=row['entries'];count=sum(e['name']=='es_dur_compute' for e in entries)
        if count!=(0 if kind in (2,3,4) else 1) or type(row['duration_prime_calls']) is not int or row['duration_prime_calls']!=1 or sum(e['name']=='es_dur_compute_init' for e in entries)!=1:return False
        view=dict(row);view['entries']=[e for e in entries if e['name'] not in ('es_dur_compute','es_dur_compute_init')]
        if entries[2]['name']!='es_dur_compute_init' or int(entries[2]['pc'],16)!=0x139afa:return False
        if count and (entries[-1]['name']!='es_dur_compute' or int(entries[-1]['pc'],16)!=0x139afa):return False
        geometry=(16,1250,1875) if scenario==9 else (80,6250,6500)
        if not _validate(view,geometry) or type(row['unexpected_duration_writes']) is not list or row['unexpected_duration_writes']:return False
        if len(bytes.fromhex(row['extra_before']))!=216 or row['extra_before']!=row['extra_after']:return False
        before,calls=duration_expected(0 if scenario==9 else scenario)
        expected_adapter=[(c[1]<<8)|0x10 if c[1] else 0 for c in calls]
        if row['adapter_before']!=expected_adapter or row['adapter_after']!=expected_adapter or type(row['adapter_sets']) is not int or row['adapter_sets']!=0:return False
        if any(type(v) is not int for key in ('adapter_before','adapter_after') for v in row[key]):return False
        if row['coex_native_prime_trace']!=[c[:2] for c in calls] or row['coex_native_trace']!=([c[:2] for c in calls] if count else []):return False
        if row['duration_before']!=before.hex() or row['coex_prime_trace']!=calls or not duration_stores(row['duration_prime_writes'],before,0 if scenario==9 else scenario):return False
        for key in ('coex_trace','coex_prime_trace'):
            if type(row[key]) is not list or any(type(c) is not list or len(c)!=3 or any(type(v) is not int for v in c) for c in row[key]):return False
        for key in ('coex_native_trace','coex_native_prime_trace'):
            if type(row[key]) is not list or any(type(c) is not list or len(c)!=2 or any(type(v) is not int for v in c) for c in row[key]):return False
        if type(row['coex_calls']) is not int or any(type(v) is not int for v in row['coex_capture']):return False
        if not count:
            return row['duration_state']==before.hex() and not row['duration_writes'] and not row['coex_trace'] and row['coex_calls']==0 and row['coex_capture']==[0]*6
        state,calls=duration_expected(scenario)
        return duration_stores(row['duration_writes'],state,scenario) and row['duration_state']==state.hex() and row['coex_trace']==calls and row['coex_calls']==2 and row['coex_capture']==sum(calls,[])
    except (KeyError,ValueError,TypeError,IndexError,OverflowError):return False


def validate_reference(row):
    try:
        if row.get('reference_matrix') is not True or row.get('actual_reference_query') is not True:return False
        queries=row['reference_queries'];predicates=row['reference_predicates']
        if not queries or not predicates:return False
        if any(q['pc']!='0x13492a' or q['predicate']!='0x139c36' or q['list_offset'] not in (32,44,56,68) or q['task_id']!=0x2e0001 for q in queries):return False
        if any(type(p[k]) is not int for p in predicates for k in ('task_id','node_task_id','result')):return False
        if not any(p['node']==row['root_node_address'] and p['result']==1 for p in predicates):return False
        if any(p['pc']!='0x139c36' or p['task_id']!=0x2e0001 or p['result']!=int(p['node_task_id']==p['task_id']) for p in predicates):return False
        for field in ('kind','role','status','line','result','retained','guard_calls','inserted','duration_calls','copy_count','copy_shared','active'):
            if type(row[field]) is not int:return False
        ref=row['kind']-9
        if ref not in range(11) or row['role'] not in (0,1) or row['status']!=1 or row['line'] or row['inserted']!=1:return False
        before=bytes.fromhex(row['before']);after=bytes.fromhex(row['after']);raw=original_argument(row['role'])
        entries=row['entries'];names=[e['name'] for e in entries];base=['evt_task_gle_iob_create_es_task','evt_task_comm_task_start']
        copied=ref in (2,3,4,5,7,9,10);pre=ref in (1,2,3,4,5,6,10)
        if row['retained']!=int(not pre) or row['duration_calls']!=int(not pre):return False
        if row['result']!=((-4 if pre else -3 if ref in (7,8) else 0)&0xffffffff):return False
        if row['guard_calls']!=(1 if ref in (5,6) else 0 if pre else 2):return False
        if row['active']!=int(ref in (1,6,8)) or row['copy_count']!=int(copied):return False
        if ref not in (1,) and not any(q['list_offset']==44 for q in queries):return False
        if ref in (0,4,5,6,7,8,9) and not all(any(q['list_offset']==o for q in queries) for o in (44,56,68)):return False
        if ref==9 and not any(p['node_task_id']==0x2e0002 and p['result']==0 for p in predicates):return False
        if copied and ref!=7:base+=['es_create_elt_and_cpy_without_hdr']
        if not pre:base+=['evt_task_comm_task_update','evt_sched_update_task','es_check_param','es_update_elt_by_param']
        if ref==7:base+=['es_create_elt_and_cpy_without_hdr']
        if names!=base or bytes.fromhex(entries[1]['argument'])!=raw or bytes.fromhex(row['captured_after'])!=raw:return False
        if len(before)!=72 or len(after)!=72:return False
        if pre:
            if before!=after or row['rom_writes']:return False
        else:
            # Validate all unchanged actual constructor/API/ROM bytes with the
            # existing full checker after removing only declared copy entries.
            basic=dict(row,kind=0,entries=[e for e in entries if e['name']!='es_create_elt_and_cpy_without_hdr'])
            if not _validate(basic):return False
        if copied and not any(p['node']==row['copy_node_address'] and p['result']==int(ref!=9) for p in predicates):return False
        if not copied:return row['copy_shared']==0 and row['copy_before']==bytes(72).hex() and row['copy_after']==bytes(72).hex()
        clone=next(e for e in entries if e['name']=='es_create_elt_and_cpy_without_hdr')
        source=bytes.fromhex(clone['source_node']);copy=bytes.fromhex(row['copy_node'])
        if len(source)!=32 or len(copy)!=32 or copy[:4]!=bytes(4) or copy[4:]!=source[4:]:return False
        if row['copy_shared']!=int(int.from_bytes(copy[8:12],'little')==int(row['primary_configuration'],16)):return False
        if row['copy_shared']!=int(ref not in (9,10)) or row['copy_before']!=row['copy_after']:return False
        expected_copy=bytes([0x63])*72 if ref in (9,10) else after if ref==7 else before
        return bytes.fromhex(row['copy_before'])==expected_copy
    except (KeyError,TypeError,ValueError,IndexError,StopIteration,OverflowError):return False


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name')
    p.add_argument('--qemu',type=Path,required=True);p.add_argument('--probe-dir',type=Path,required=True)
    p.add_argument('--reference-matrix',action='store_true',help='22 explicit active/queued/shared-copy reference cases; default duration fixture only')
    p.add_argument('--duration-mode',choices=('fixture','rom'),default='fixture',help='ROM additionally executes original duration/default/list arithmetic; coex consumer remains a recorder')
    a=p.parse_args();qemu=a.qemu.resolve()
    real_duration=a.duration_mode=='rom'
    references=a.reference_matrix
    if references and real_duration:p.error('reference matrix is a separate fixture-duration profile')
    sections=dict(SECTIONS)
    members=dict(MEMBERS)
    if references:
        members['evt_sched_util_ram.c.obj']=('es_create_elt_and_cpy_without_hdr',)
        sections.update(rom_list_locate=(0x13492a,26),rom_task_predicate=(0x139c36,16))
    if real_duration:members['coex_if.c.obj']=('coex_if_btstate_set','coex_if_btstate_get','coex_if_btstate_get_bletype','coex_if_btstate_get_gletype','coex_if_btstate_set_bletype','coex_if_btstate_set_gletype')
    if real_duration:sections.update(rom_duration=(0x139a5a,330),rom_list_first=(0x13471e,4))
    fixtures=[v for v in FIXTURES if not (real_duration and v.startswith('es_dur_compute'))]
    if references:
        fixtures=[v if v!='ES insertion and task list' else 'ES insertion/raw queue construction, allocation, memcpy_s and retirement remain fixtures; original clone/list lookup/task predicate execute' for v in fixtures]
    if real_duration:fixtures+=['coex_adapter_st_get/set are deterministic state-cache fixtures; actual original coex consumer executes; no shared hardware/notification timing proof']
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('new artifact directory name required')
    if sha(LIB)!=PIN or sha(ROM)!=ROM_PIN:p.error('pinned Controller/ROM identity changed')
    if not qemu.is_file() or b'WS63 strict ROM: illegal instruction' not in qemu.read_bytes():p.error('explicit strict-ROM QEMU required')
    deps=['ws63_sle_vendor_probe.py','ws63_iob_txpd_probe.py','ws63_iob_overlay.py']
    if not all((a.probe_dir/n).is_file() for n in deps):p.error('existing local probe support required')
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir(exist_ok=False,parents=True)
    shutil.copytree(ROOT/'src/application/ws63/ws63_audio',out/'source')
    for f in ('native_schedule_contract.py','native_tx_contract.py','provenance.py'):shutil.copy2(Path(__file__).with_name(f),out/f)
    shutil.copy2(ROOT/'tools/ws63_audio/configs/native_schedule_contract.ld',out/'link.ld')
    support=out/'probe-support';support.mkdir()
    for n in deps:shutil.copy2(a.probe_dir/n,support/n)
    sys.path.insert(0,str(support));from ws63_sle_vendor_probe import RSP
    from ws63_iob_txpd_probe import memory_access
    commands=[]
    def run(cmd):
        commands.append(list(map(str,cmd)));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        r=subprocess.run(cmd,text=True,capture_output=True)
        with (out/'build.log').open('a') as f:f.write(r.stdout+r.stderr)
        if r.returncode:raise RuntimeError('build failed: '+r.stderr[-1000:])
        return r.stdout
    objects=[];originals={}
    for i,(member,names) in enumerate(members.items()):
        data=subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',LIB,member]);obj=out/f'vendor{i}.o';obj.write_bytes(data);objects.append(obj)
        originals[member]={'sha256':hashlib.sha256(data).hexdigest(),'sections':{}}
        if member=='coex_if.c.obj':run([TOOL/'riscv32-linux-musl-objcopy','--add-symbol=native_coex_if_btstate_set=.text.coex_if_btstate_set:0,global,function','--weaken-symbol=coex_if_btstate_set',obj])
        if member=='evt_sched_util_ram.c.obj':run([TOOL/'riscv32-linux-musl-objcopy','--weaken-symbol=g_es_priority',obj])
        if member=='evt_sched_ram.c.obj':run([TOOL/'riscv32-linux-musl-objcopy','--weaken-symbol=evt_sched_delete_task',obj])
        for n in names:
            dest=out/(n+'.bin');run([TOOL/'riscv32-linux-musl-objcopy','-O','binary','-j','.text.'+n,obj,dest])
            if not dest.stat().st_size:raise ValueError('missing original section '+n)
            original=out/'original.o';original.write_bytes(data);check=out/(n+'-original.bin')
            run([TOOL/'riscv32-linux-musl-objcopy','-O','binary','-j','.text.'+n,original,check])
            if check.read_bytes()!=dest.read_bytes():raise ValueError('changed native instructions '+n)
            originals[member]['sections'][n]=sha(dest)
    rom=ROM.read_bytes()
    for n,(addr,length) in sections.items():
        binary=out/(n+'.bin');binary.write_bytes(rom[addr-0x100000:addr-0x100000+length])
        asm=out/(n+'.S');asm.write_text('.section .'+n+',"ax",@progbits\n.incbin "'+str(binary)+'"\n')
        obj=out/(n+'.o');run([TOOL/'riscv32-linux-musl-gcc','-march=rv32imafc','-mabi=ilp32f','-c',asm,'-o',obj]);objects.append(obj)
    flags=['-march=rv32imafc','-mabi=ilp32f','-msmall-data-limit=0','-Os','-g','-fno-common','-ffunction-sections','-fdata-sections',
        '-ffreestanding','-fno-builtin','-fno-pic','-fno-pie','-DWS63_AUDIO_NATIVE_TEST=1']
    if real_duration:flags+=['-DWS63_SCHEDULE_ROM_DURATION=1']
    if references:flags+=['-DWS63_SCHEDULE_REFERENCE_MATRIX=1']
    source=out/'source';flags+=['-I'+str(source/d) for d in ('include','core','platform','tests/native_stubs')]
    for src in ('platform/ws63_native_scheduler.c','tests/test_native_schedule_contract_rv32.c'):
        obj=out/(Path(src).stem+'.o');run([TOOL/'riscv32-linux-musl-gcc',*flags,'-c',source/src,'-o',obj]);objects.append(obj)
        if references and src.endswith('test_native_schedule_contract_rv32.c'):run([TOOL/'riscv32-linux-musl-objcopy','--weaken-symbol=list_locate','--weaken-symbol=es_elt_cmp_task_id',obj])
    runtime=out/'runtime.a';shutil.copy2(RUNTIME,runtime)
    elf=out/'contract.elf';rom_symbols=['-Wl,--defsym=es_dur_compute=0x139afa'] if real_duration else []
    if references:rom_symbols+=['-Wl,--defsym=list_locate=0x13492a,--defsym=es_elt_cmp_task_id=0x139c36']
    run([TOOL/'riscv32-linux-musl-gcc',*flags,'-nostdlib','-static','-no-pie',
        '-Wl,--gc-sections,--no-relax,-T,'+str(out/'link.ld')+',-Map,'+str(out/'contract.map'),*objects,runtime,*rom_symbols,'-o',elf])
    symbols=symbol_table(elf)
    for n in ('es_check_param','es_update_elt_by_param','es_get_es_type','es_get_priority','log_event_print2'):
        expected={'es_check_param':0x139cec,'es_update_elt_by_param':0x139dd4,'es_get_es_type':0x14cb70,'es_get_priority':0x14cb78,'log_event_print2':0x14ce18}[n]
        if symbols[n]!=expected:raise ValueError('fixed original ROM/patch address '+n)
    if references:
        if symbols['list_locate']!=0x13492a or symbols['es_elt_cmp_task_id']!=0x139c36:raise ValueError('original query/predicate address')
    if real_duration:
        for n,addr in {'es_dur_compute':0x139afa,'g_es_env':0x182748,'ws63_schedule_duration_state':0x1827cc,'coex_if_btstate_set':0x14ca60}.items():
            if symbols[n]!=addr:raise ValueError('pinned native shared/ROM address '+n)
    for names in members.values():
        for n in names:
            target='native_'+n if n=='coex_if_btstate_set' else n
            if not 0xa70000<=symbols[target]<0xa78000:raise ValueError('vendor bank '+n)
    (out/'linked.asm').write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-D',elf]))
    (out/'inputs.json').write_text(json.dumps(dict(repository=repository_state(),qemu=dict(path=str(qemu),sha256=sha(qemu)),
        controller=dict(path=str(LIB),sha256=PIN),rom=dict(path=str(ROM),sha256=ROM_PIN),runtime=dict(path=str(RUNTIME),sha256=sha(runtime)),
        original_archive_members=originals,duration_mode=a.duration_mode,reference_matrix=references,fixtures=fixtures,probe_dependencies={n:sha(support/n) for n in deps},
        source={str(f.relative_to(source)):sha(f) for f in source.rglob('*') if f.is_file()}),indent=2)+'\n')
    rows=[];names=[n for group in MEMBERS.values() for n in group]+['es_check_param','es_update_elt_by_param']
    if real_duration:names+=['es_dur_compute']
    if references:names+=['es_create_elt_and_cpy_without_hdr','list_locate','es_elt_cmp_task_id']
    roots={symbols[n]:n for n in names};roots[symbols['ws63_schedule_done']]='done'
    cases=[(k,r,c) for c in range(10) for k in (0,2,3,4,5,8) for r in (0,1)] if real_duration else [(k,r,0) for k in range(9) for r in (0,1)]
    if references:cases=[(k,r,0) for k in range(9,20) for r in (0,1)]
    for kind,role,scenario in cases:
        row=dict(kind=kind,role=role,entries=[],rom_writes=[])
        if references:row.update(reference_matrix=True,actual_reference_query=True,reference_queries=[],reference_predicates=[])
        if real_duration:row.update(duration_mode='rom',scenario=scenario,duration_writes=[],coex_trace=[],unexpected_duration_writes=[],duration_prime_writes=[],coex_prime_trace=[],coex_native_trace=[],coex_native_prime_trace=[])
        with tempfile.TemporaryDirectory(prefix='ws63-schedule-rv32-',dir='/tmp') as tmp:
            sock=Path(tmp)/'gdb';cmd=[str(qemu),'-M','ws63','-S','-display','none','-monitor','none','-serial','null','-kernel',str(elf),
                '-device','ws63-sle-research','-gdb',f'unix:{sock},server=on,wait=off','-icount','shift=2']
            row['command']=cmd
            label=f'{kind}-{role}-{scenario}' if real_duration else f'{kind}-{role}'
            with (out/f'case-{label}.stderr').open('w') as log:
                proc=subprocess.Popen(cmd,stdout=log,stderr=log,env=dict(os.environ,WS63_SLE_STRICT_ROM='1'));g=None
                try:
                    g=RSP(sock)
                    for n,(addr,length) in sections.items():
                        if g.read(addr,length).to_bytes(length,'little')!=(out/(n+'.bin')).read_bytes():raise ValueError('loaded original ROM bytes differ')
                    if references:
                        head=symbols['g_es_env']+32;value=symbols['node'].to_bytes(4,'little').hex()
                        if g.request(f'M{head:x},4:{value}')!='OK':raise ValueError('raw model root queue initialization')
                    raw=bytearray.fromhex(g.request('g'))
                    for reg,value in {1:0xa7ff00,2:0xa7f000,3:0,10:kind,11:role,12:scenario,32:symbols['ws63_schedule_run']}.items():raw[reg*4:reg*4+4]=value.to_bytes(4,'little')
                    if g.request('G'+raw.hex())!='OK':raise ValueError('register setup')
                    for pc in roots:
                        if g.request(f'Z0,{pc:x},2')!='OK':raise ValueError('breakpoint')
                    for _ in range(200):
                        g.request('c');regs=registers(g);pc=regs[32]
                        if roots.get(pc)=='done':break
                        if pc not in roots:raise ValueError('unexpected stop '+hex(pc))
                        n=roots[pc]
                        if references and n in ('list_locate','es_elt_cmp_task_id'):
                            if g.request(f'z0,{pc:x},2')!='OK':raise ValueError('query breakpoint removal')
                            if n=='list_locate':
                                row['reference_queries'].append(dict(pc=hex(pc),list_offset=regs[10]-symbols['g_es_env'],predicate=hex(regs[11]),task_id=g.read(regs[12])))
                                g.request('s')
                            else:
                                event=dict(pc=hex(pc),node=hex(regs[10]),environment=hex(g.read(regs[10]+4)),task_id=g.read(regs[11]))
                                event['node_task_id']=g.read(int(event['environment'],16));through=regs[1]
                                for _ in range(20):
                                    if registers(g)[32]==through:break
                                    g.request('s')
                                else:raise ValueError('task predicate instruction budget')
                                event['result']=registers(g)[10];row['reference_predicates'].append(event)
                            if g.request(f'Z0,{symbols[n]:x},2')!='OK':raise ValueError('query breakpoint rearm')
                            continue
                        priming=(n=='es_dur_compute' and not any(e['name']=='evt_task_comm_task_update' for e in row['entries']))
                        entry=dict(name='es_dur_compute_init' if priming else n,pc=hex(pc));row['entries'].append(entry)
                        if g.request(f'z0,{pc:x},2')!='OK':raise ValueError('breakpoint removal')
                        if n=='es_create_elt_and_cpy_without_hdr':entry['source_node']=g.read(regs[10],32).to_bytes(32,'little').hex()
                        if n in ('evt_task_comm_task_start','evt_task_comm_task_update'):
                            addr=regs[11] if n.endswith('start') else regs[10];entry['argument']=g.read(addr,36).to_bytes(36,'little').hex()
                        if n in ('es_update_elt_by_param','es_dur_compute'):
                            through=regs[1];cfg_addr=g.read(regs[10]+8) if n=='es_update_elt_by_param' else 0
                            for _ in range(5000):
                                regs=registers(g);pc=regs[32]
                                if pc==through:break
                                access=memory_access(g.read(pc),regs)
                                if n=='es_dur_compute' and pc==0x14ca60:row['coex_prime_trace' if priming else 'coex_trace'].append(regs[10:13])
                                if n=='es_dur_compute' and pc==symbols['native_coex_if_btstate_set']:
                                    row['coex_native_prime_trace' if priming else 'coex_native_trace'].append(regs[10:12])
                                if access and access[0]=='W':
                                    _,width,addr,reg=access;value=regs[reg]&((1<<(width*8))-1)
                                    if n=='es_update_elt_by_param' and cfg_addr<=addr<cfg_addr+72:
                                        row['rom_writes'].append(dict(pc=hex(pc),offset=addr-cfg_addr,width=width,value=value))
                                    elif n=='es_dur_compute':
                                        if 0x1827cc<=addr and addr+width<=0x1827d8:
                                            row['duration_prime_writes' if priming else 'duration_writes'].append(dict(pc=hex(pc),offset=addr-0x1827cc,width=width,value=value))
                                        elif not (0xa7c000<=addr and addr+width<=0xa7f000) and not any(
                                            symbols[f]<=addr and addr+width<=symbols[f]+size for f,size in (('ws63_schedule_coex_calls',4),('ws63_schedule_coex',24),('ws63_schedule_adapter_words',8),('ws63_schedule_adapter_sets',4))):
                                            row['unexpected_duration_writes'].append(dict(pc=hex(pc),address=addr,width=width,value=value))
                                g.request('s')
                            else:raise ValueError('original ROM instruction budget')
                            if n=='es_dur_compute' and priming:
                                if g.request(f'Z0,{symbols[n]:x},2')!='OK':raise ValueError('duration breakpoint rearm')
                    else:raise ValueError('fixture stop budget')
                    for field in ('status','line','retained','guard_calls','inserted','result')+(() if real_duration else ('duration_calls',)):
                        row[field]=g.read(symbols['ws63_schedule_'+field])
                    for field,size in (('captured',36),('before',72),('after',72)):
                        row['captured_after' if field=='captured' else field]=g.read(symbols['ws63_schedule_'+field],size).to_bytes(size,'little').hex()
                    if real_duration:
                        row['duration_calls']=sum(e['name']=='es_dur_compute' for e in row['entries'])
                        row['duration_prime_calls']=sum(e['name']=='es_dur_compute_init' for e in row['entries'])
                        row['duration_before']=g.read(symbols['ws63_schedule_duration_before'],12).to_bytes(12,'little').hex()
                        row['duration_counter_source']='actual original ROM entry breakpoint'
                        row['duration_state']=g.read(0x1827cc,12).to_bytes(12,'little').hex()
                        row['coex_calls']=g.read(symbols['ws63_schedule_coex_calls'])
                        row['adapter_sets']=g.read(symbols['ws63_schedule_adapter_sets'])
                        for suffix in ('before','after'):row['adapter_'+suffix]=[g.read(symbols['ws63_schedule_adapter_'+suffix]+4*i) for i in range(2)]
                        row['coex_capture']=[g.read(symbols['ws63_schedule_coex']+4*i) for i in range(6)]
                        for suffix in ('before','after'):row['extra_'+suffix]=g.read(symbols['ws63_schedule_extra_'+suffix],216).to_bytes(216,'little').hex()
                    if references:
                        for key in ('copy_count','copy_shared','active'):row[key]=g.read(symbols['ws63_schedule_'+key])
                        for suffix in ('before','after'):row['copy_'+suffix]=g.read(symbols['ws63_schedule_copy_'+suffix],72).to_bytes(72,'little').hex()
                        row['copy_node']=g.read(symbols['copy_node'],32).to_bytes(32,'little').hex()
                        row['copy_node_address']=hex(symbols['copy_node']);row['root_node_address']=hex(symbols['node']);row['primary_configuration']=hex(symbols['cfg'])
                    row['independent_pass']=validate_reference(row) if references else validate_rom_duration(row) if real_duration else validate(row);rows.append(row)
                    (out/f'case-{label}.json').write_text(json.dumps(row,indent=2)+'\n');print(kind,role,scenario,row['status'],row['line'],row['independent_pass'],flush=True)
                finally:
                    (out/f'case-{label}-trace.json').write_text(json.dumps(row,indent=2)+'\n')
                    if g:g.sock.close()
                    proc.terminate()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
    result=dict(passed=all(r['independent_pass'] for r in rows),cases=len(rows),hardware_validation=False,
        live_update_safe=False,actual_event_barrier_proven=False,auto_enabled=False,duration_mode=a.duration_mode,reference_matrix=references,actual_reference_query=references,fixtures=fixtures,
        scope='actual C/original constructor/API/ROM; explicit rom profile executes original duration arithmetic/coex consumer with cache adapters; no modem, RF, complete coex hardware, future event or PCM acceptance',rows=rows)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return 0 if result['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
