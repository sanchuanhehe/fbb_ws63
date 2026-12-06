#!/usr/bin/env python3
"""Read-only, hash-pinned native IOB dispatch audit. No device access."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from prepare_overlay import LIB, PIN, ROOT, TOOL, HOST_LIB, HOST_PIN
from provenance import repository_state


def gfsk2_legacy_contract(out):
    """Legacy LM bandwidth handoff and the stock IOB SED writers."""
    instructions = {
        'evt_task_gle_phy_convert': {
            0x02: r'beqi\s+a1,1,c .*', 0x0c: r'mv\s+a0,a1',
        },
        'lm_gle_iob_start': {
            0x68: r'lw\s+a5,32\(s0\)', 0x70: r'andi\s+a4,a5,3',
            0x74: r'srli\s+a5,a5,0x2', 0x76: r'andi\s+a5,a5,3',
            0x78: r'sb\s+a5,89\(sp\)', 0x7e: r'sb\s+a4,88\(sp\)',
            0xd6: r'addi\s+a2,sp,12',
        },
        'evt_task_gle_iob_init': {
            0x2a: r'lbu\s+a5,76\(a1\)', 0x2e: r'sb\s+a5,62\(a0\)',
            0x32: r'lbu\s+a5,77\(a1\)', 0x36: r'sb\s+a5,63\(a0\)',
        },
        'evt_task_gle_iob_update_sed': {
            0x1c: r'lbu\s+a5,62\(a0\)', 0x38: r'sh\s+a5,92\(s0\)',
            0x3c: r'lbu\s+a4,63\(a0\)', 0x4c: r'sh\s+a5,92\(s0\)',
            0xba: r'sh\s+a5,168\(s0\)', 0xce: r'sh\s+a3,154\(s0\)',
        },
        'evt_task_gle_iob_init_sed': {
            0x124: r'lbu\s+a4,119\(s1\)', 0x132: r'sh\s+a5,154\(s0\)',
            0x150: r'lbu\s+a5,123\(s1\)', 0x154: r'sb\s+a5,187\(s0\)',
        },
    }
    witnesses = {}
    for name, fields in instructions.items():
        assembly = (out/(name+'.asm')).read_text()
        witnesses[name] = {}
        for offset, pattern in fields.items():
            match = re.search(r'^\s*'+f'{offset:x}'+r':\s+[0-9a-f ]+\s+('+pattern+r')[ \t]*$',assembly,re.M)
            if not match:
                raise RuntimeError(f'Pinned GFSK2M ABI changed: {name}+{offset:#x}')
            witnesses[name][hex(offset)] = match.group(1)
    return {
        'instructions': witnesses,
        'legacy32_low_nibble': 5,
        'normalized_bandwidth_offsets': [76,77],
        'env_phy_offsets': [60,61,62,63],
        'expected_env_gfsk2m': [0,0,1,1],
        'sed92_bandwidth_mask': 0x0707,
        'expected_sed92_bandwidth': 0x0101,
        'scope': 'Static ABI only. CRC identity, live programming and RF require separate evidence.',
    }


def schedule_position_contract(create,initial,callback,start,cancel,task,insert):
    """Pinned actual function bodies, not a timestamp/counter equivalence."""
    def instruction(value,address,operation):
        return bool(re.search(r'^\s*'+address+r':\s+[0-9a-f ]+\s+'+operation+r'\s*$',value,re.M))
    checks={
        'native_step_one':instruction(create,'68',r'li\s+a2,1') and instruction(create,'6a',r'sb\s+a2,49\(s0\)'),
        'initial_callback_counter_zero':instruction(initial,'139d78',r'li\s+a3,0') and instruction(initial,'139d8c',r'sh\s+a3,24\(s2\)'),
        'callback_counter_source':instruction(callback,'139efa',r'lhu\s+a5,24\(a1\)') and instruction(callback,'139efc',r'sh\s+a5,8\(a0\)'),
        'callback_fine_is_separate':instruction(callback,'139ef2',r'lhu\s+a5,26\(a1\)') and instruction(callback,'139ef4',r'sh\s+a5,10\(a0\)'),
        'start_records_event':instruction(start,'10',r'lhu\s+a4,8\(s2\)') and instruction(start,'2c',r'sh\s+a4,150\(a0\)'),
        'cancel_records_event':instruction(cancel,'36',r'lhu\s+a5,8\(s0\)') and instruction(cancel,'3c',r'sh\s+a5,150\(s1\)'),
        'cancel_advances_native_counter':instruction(cancel,'54',r'lbu\s+a4,49\(s1\)') and instruction(cancel,'5c',r'sh\s+a5,164\(s1\)'),
        'actual_task_to_scheduler':bool(re.search(r'\bjal\s+ra,[0-9a-f]+ <evt_sched_insert_task>',task)),
        'actual_scheduler_to_rom_initializer':bool(re.search(r'\bjal16\s+139cfc <es_init_elt_by_param>',insert)),
    }
    if not all(checks.values()):raise ValueError('pinned schedule position source changed: '+repr(checks))
    return checks


def schedule_domain_contract(create,initial,ee,veneer,owned):
    """Current owned type0x83 only; ES type and EE clock type are distinct."""
    checks={
        'type_copied_from_env6':bool(re.search(r'\blbu\s+a5,6\(s0\)',create) and re.search(r'\bsb\s+a5,40\(sp\)',create)),
        'owned_type131_gate':bool(re.search(r'\blbu\s+a5,6\(s2\)\s*\n\s*[0-9a-f]+:\s+[0-9a-f]+\s+li\s+a4,131\s*\n\s*[0-9a-f]+:\s+[0-9a-f]+\s+bne\s+a5,a4,',owned)),
        'ee_type_shift6':bool(re.search(r'\bsrli\s+a0,a0,0x6\s*\n\s*[0-9a-f]+:\s+[0-9a-f]+\s+ret\s*$',ee,re.M)),
        'actual_ee_veneer':bool(re.search(r'^\s*14cb68:\s+[0-9a-f]+\s+j16\s+[0-9a-f]+ <es_get_ee_type>',veneer,re.M)),
        'rom_uses_ee_return':bool(re.search(r'^\s*139d44:\s+[0-9a-f]+\s+jal\s+ra,0x14cb68\s*$',initial,re.M) and
            re.search(r'^\s*139d6e:\s+[0-9a-f]+\s+bnei\s+a0,2,0x139dcc\s*$',initial,re.M)),
        'type2_mask30':bool(re.search(r'^\s*139d72:\s+[0-9a-f]+\s+li\s+a3,-1\s*\n\s*139d74:\s+[0-9a-f]+\s+srli\s+a3,a3,0x2\s*$',initial,re.M)),
        'owned_duration125us':bool(re.search(r'^\s*42:\s+[0-9a-f]+\s+li\s+a1,125\s*$',create,re.M)),
    }
    if not all(checks.values()):raise ValueError('owned schedule clock-source witness changed: '+repr(checks))
    return checks


def schedule_position_reference(args,out):
    rom=args.rom.read_bytes();rom_pin='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db'
    if len(rom)!=0x4c000 or hashlib.sha256(rom).hexdigest()!=rom_pin:
        raise ValueError('saved ROM changed; no schedule source output created')
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(tool,*argv):
        cmd=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,argv)];commands.append(cmd)
        return subprocess.check_output(cmd)
    symbols=run('nm','-n',args.layout_elf).decode()
    for name,address in (('es_init_elt_by_param','00139cfc'),('es_set_cbk_param','00139eee')):
        if not re.search(r'^'+address+r' A '+name+r'$',symbols,re.M):raise ValueError('actual ELF ROM symbol changed: '+name)
    (out/'symbols.txt').write_text(symbols)
    obj=out/'evt_task_gle_iob.c.obj';obj.write_bytes(run('ar','p',LIB,obj.name));values=[]
    for name in ('create_es_task','start_cbk','cancel_cbk'):
        value=run('objdump','-dr','--section=.text.evt_task_gle_iob_'+name,obj)
        (out/(name+'.asm')).write_bytes(value);values.append(value.decode())
    for name,begin,end in (('initial',0x139cfc,0x139dd4),('callback',0x139eee,0x139f00)):
        value=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            f'--start-address={begin}',f'--stop-address={end}',args.rom)
        (out/(name+'-rom.asm')).write_bytes(value);values.append(value.decode())
    for name in ('evt_task_comm_task_start','evt_sched_insert_task'):
        value=run('objdump','-d','--disassemble='+name,args.layout_elf)
        if ('<'+name+'>:').encode() not in value:raise ValueError('missing actual function: '+name)
        (out/(name+'.elf.asm')).write_bytes(value);values.append(value.decode())
    checks=schedule_position_contract(values[0],values[3],values[4],values[1],values[2],values[5],values[6])
    domain=[]
    for name in ('es_get_ee_type','__wrap_es_get_ee_type','matches','es_get_es_type'):
        value=run('objdump','-d','--disassemble='+name,args.layout_elf)
        if ('<'+name+'>:').encode() not in value:raise ValueError('missing domain function: '+name)
        (out/(name+'.elf.asm')).write_bytes(value);domain.append(value.decode())
    domain_checks=schedule_domain_contract(values[0],values[3],domain[0],domain[1],domain[2])
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    result=dict(scope='static original-schedule callback identity source; no live update/air/security/timing acceptance',
        repository=repository_state(),commands=commands,checks=checks,
        inputs={str(LIB):PIN,str(args.rom.resolve()):rom_pin,str(args.layout_elf.resolve()):hashlib.sha256(args.layout_elf.read_bytes()).hexdigest()},
        interpretation='scheduler node24 starts0, copied to callback8; every START/CANCEL must be observed consecutively; native step1 only',
        initial_clock=dict(checks=domain_checks,scheduler_type=131,ee_type=2,coarse_bits=30,tick_us=125,
            scope='owned0x83 initial scheduler path only; not all branches of update-with-instant, live readback or physical clock calibration'),
        unknown=['effective-event install','scheduler timestamp domain conversion','old references fence','nonce/identity continuity across installation','actual readback'],
        native_update_ready=False,full_acceptance=False,
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()})
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(out)


def schedule_future_contract(producer,consumer,insert,predicate,initial,query):
    """Actual native primary node and future tuple, never an applied-event proof."""
    def ins(s,pattern):
        return bool(re.search(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]{4,8}\s+)+'+pattern+r'\s*$',s,re.M))
    checks={
        'arguments_four_words':all(ins(producer,p) for p in (r'lw\s+s4,0\(a0\)',r'lhu\s+s5,14\(a0\)',
            r'lw\s+s2,4\(a0\)',r'lw\s+s1,8\(a0\)',r'lhu\s+s3,12\(a0\)')),
        'same_primary_task_list':ins(producer,r'addi\s+a0,a0,1896 # 182768 <g_es_env\+0x20>') and
            ins(producer,r'l\.li\s+a1,0x139c36') and ins(producer,r'jal\s+ra,13492a <list_locate>'),
        'future_vs_immediate_branch':all(ins(producer,p) for p in (r'lhu\s+a4,24\(s0\)',
            r'sub\s+a3,a4,s5',r'uxth\s+a3',r'bgeu\s+a2,a3,[0-9a-f]+ <evt_sched_update_acl_param_with_instant\+0x5a>',
            r'lw\s+a5,8\(s0\)',r'li\s+a4,1')),
        'pending_tuple_native_writers':all(ins(producer,p) for p in (r'sb\s+a4,70\(a5\)',r'sh\s+s5,56\(a5\)',
            r'sw\s+s2,60\(a5\)',r'sw\s+s1,64\(a5\)',r'sh\s+s3,68\(a5\)')),
        'environment_pointer_not_only_task_id':ins(insert,r'mv\s+s2,a0') and ins(insert,r'sw\s+s2,4\(a0\)') and
            all(ins(predicate,p) for p in (r'lw\s+a5,4\(a0\)',r'lw\s+a4,0\(a1\)',r'lw\s+a5,0\(a5\)',r'seqz\s+a0,a0')),
        'counter_advances_before_pending_selection':all(ins(consumer,p) for p in (r'lw\s+a5,8\(a0\)',r'lhu\s+a4,24\(a0\)',
            r'add\s+a4,a4,a3',r'sh\s+a4,24\(a0\)',r'lbu\s+a3,26\(a5\)',r'bnez\s+a3,[0-9a-f]+ <es_calc_next_sn_and_timestamp\+0x82>',
            r'lbu\s+a3,70\(a5\)',r'lhu\s+a3,56\(a5\)',r'beq\s+a3,a4,[0-9a-f]+ <es_calc_next_sn_and_timestamp\+0x48>')),
        'consumption_changes_primary_not_execution':all(ins(consumer,p) for p in (r'lw\s+a4,64\(a5\)',r'sb\s+zero,70\(a5\)',
            r'sw\s+a4,12\(a0\)',r'lhu\s+a4,68\(a5\)',r'sh\s+a4,26\(a0\)',r'lw\s+a4,60\(a5\)',r'sw\s+a4,4\(a5\)')),
        'native_initial_pointer_and_clear':all(ins(initial,p) for p in (r'lw\s+s0,8\(s2\)',r'sb\s+zero,70\(s0\)',
            r'sb\s+a5,25\(s0\)',r'sb\s+a0,26\(s0\)',r'sb\s+a0,27\(s0\)',r'sb\s+a5,29\(s0\)')),
        'misleading_query_is_not_pending':ins(query,r'lbu\s+a0,83\(a0\)') and ins(query,r'lbu\s+a0,103\(a0\)') and
            not ins(query,r'lbu\s+\w+,70\(\w+\)'),
    }
    if not all(checks.values()):raise ValueError('native future-schedule witness changed: '+repr(checks))
    return checks


def event_retirement_contract(start,end,late,skipped,cancel,program):
    """Pinned task-header references and real callback arguments, not RF ACK."""
    from stack_audit import instructions
    def ins(value,op,args):
        return any(operation==op and re.sub(r'\s+','',operands)==re.sub(r'\s+','',args)
                   for _,operation,operands in instructions(value))
    checks={'start_reads_task_active':ins(start,'lbu','a5,7(s0)'),
        'start_advances_task_active':ins(start,'add','a5,a5,a4') and ins(start,'sb','a5,7(s0)'),
        'cancel_does_not_change_task_active':not any(op=='sb' and re.search(r',7\(',args) for _,op,args in instructions(cancel)),
        'callback_argument_is_node_environment':ins(program,'lw','a1,4(s0)') and ins(program,'lw','a5,8(a1)') and ins(program,'jalr','a5')}
    for name,value in (('end',end),('late',late),('skipped',skipped)):
        source='s0' if name=='end' else 'a0'
        checks[name+'_decrements_task_active']=(ins(value,'lbu','a5,7('+source+')') and
            ins(value,'mv','s0,a0') and ins(value,'addi','a5,a5,-1') and ins(value,'sb','a5,7('+source+')'))
        checks[name+'_writes_actual_event']=ins(value,'sh','a5,148(a0)')
    if not all(checks.values()):raise ValueError('native EEQ receipt witness changed: '+repr(checks))
    return checks


def acquisition_timing_contract(connection,parser,end,rx):
    """Pinned native input representation only, not a live rejection cause."""
    from stack_audit import instructions
    def at(text,address,operation,operands):
        return any(a==address and op==operation and arg==operands for a,op,arg in instructions(text))
    def call(text,address,target):
        return (at(text,address,'auipc','ra,0x0') and at(text,address+4,'jalr','ra') and
            bool(re.search(r'^\s*'+format(address,'x')+r': R_RISCV_CALL\s+'+re.escape(target)+r'\s*$',text,re.M)))
    checks={
        'fine_is_125_minus_raw10bit':all(at(connection,a,op,arg) for a,op,arg in (
            (0x60,'lhu','a5,16(a1)'),(0x62,'li','a4,125'),(0x68,'andi','a5,a5,1023'),
            (0x6c,'sub','a4,a4,a5'),(0x6e,'slli','s1,a4,0x10'),(0x72,'srli','s1,s1,0x10'),
            (0x9c,'sh','s1,142(s0)'))),
        'instant_uses_completed_event_and_step':all(at(connection,a,op,arg) for a,op,arg in (
            (0x74,'lbu','s3,49(a0)'),(0x8a,'lhu','a3,148(s0)'),(0x94,'add','a5,a3,s3'),
            (0x98,'div','a5,a5,s3'),(0xa8,'addi','a5,a5,1'),(0xaa,'mul','a5,a5,s3'),(0xba,'sh','a5,140(s0)'))),
        'original_updates_before_return':call(connection,0xd6,'evt_sched_update_acl_param_with_instant'),
        'acquisition_precedes_full_rx_mask':at(parser,0x38,'lbu','a5,118(a0)') and
            call(parser,0x40,'evt_task_gle_iob_connection_established') and at(parser,0x5c,'l.li','a5,0x3b7f'),
        'end_records_event_before_rx_parser':at(end,0x18,'lhu','a5,8(s1)') and
            at(end,0x1c,'sh','a5,148(a0)') and call(end,0x64,'evt_task_gle_iob_recv_data_isr'),
        'rx_records_event_before_rx_parser':at(rx,0x2a,'lhu','a5,8(s1)') and
            at(rx,0x2e,'sh','a5,148(a0)') and call(rx,0x34,'evt_task_gle_iob_recv_data_isr'),
    }
    if not all(checks.values()):raise ValueError('native acquisition input witness changed: '+repr(checks))
    return checks


def schedule_copy_reference_contract(copy,insert,destroy,cancel):
    """Pinned shallow copy and actual task-id queue cleanup, not an event fence."""
    from stack_audit import instructions
    def at(text,address,op,arg):return (address,op,arg) in instructions(text)
    def reloc(text,address,name):
        return bool(re.search(r'^\s*'+format(address,'x')+r': R_RISCV_CALL\s+'+name+r'\s*$',text,re.M))
    checks={
        'node_only_allocation32':at(copy,4,'li','a0,32') and reloc(copy,8,'dts_malloc'),
        'copy28_preserves_config_pointer':all(at(copy,a,op,arg) for a,op,arg in (
            (0x14,'li','a3,28'),(0x16,'addi','a2,s1,4'),(0x1a,'mv','a1,a3'),(0x1c,'addi','a0,a0,4'),(0x26,'sw','zero,0(s0)'))) and reloc(copy,0x1e,'memcpy_s'),
        'copy_and_insert_before_primary_advance':reloc(insert,0x18,'es_create_elt_and_cpy_without_hdr') and
            reloc(insert,0x3a,'es_elt_insert') and reloc(insert,0x48,'es_calc_next_sn_and_timestamp'),
        'three_copy_lists_in_native_task_delete':all('R_RISCV_HI20\tg_es_env+'+x in destroy for x in ('0x2c','0x38','0x44')) and
            'es_elt_cmp_task_id' in destroy,
        'cancel_list_is_offset68':at(cancel,0x139f10,'addi','a0,a0,1932') and
            any(a==0x139f16 and op=='jal' and arg=='ra,0x13486a' for a,op,arg in instructions(cancel)),
    }
    if not all(checks.values()):raise ValueError('pinned shared-copy reference witness changed: '+repr(checks))
    return checks


def schedule_geometry_contract(task,update,check,wrapper):
    """Selected real native field/call witnesses, never a safe-use license."""
    from stack_audit import instructions
    def at(text,address,op,arg):return (address,op,arg) in instructions(text)
    def call(text,name):
        return any(op in ('jal','jal16') and re.fullmatch(r'(?:ra,)?[0-9a-f]+ <'+re.escape(name)+r'>',arg)
                   for _,op,arg in instructions(text))
    checks={
        'actual_native_lookup_and_validation':call(task,'list_locate') and call(task,'es_check_param'),
        'actual_full_update_and_duration_recompute':call(task,'es_update_elt_by_param') and call(task,'es_dur_compute'),
        'full_update_needs_nonzero_duration12_16':all(at(check,a,op,arg) for a,op,arg in (
            (0x139cec,'lw','a5,12(a0)'),(0x139cf0,'lw','a0,16(a0)'),(0x139cf2,'snez','a0,a0'))),
        'rom_parameter_to_primary_fields':all(at(update,a,op,arg) for a,op,arg in (
            (0x139de0,'lw','a3,8(s1)'),(0x139de2,'lw','a5,8(s0)'),(0x139dea,'sw','a5,4(a3)'),
            (0x139dec,'lw','a4,12(s0)'),(0x139dee,'sw','a4,8(a3)'),
            (0x139df0,'lw','a5,16(s0)'),(0x139df2,'sw','a5,12(a3)'),
            (0x139df4,'lw','a2,20(s0)'),(0x139df6,'sw','a2,16(a3)'))),
        'comm_wrapper_propagates_failure':call(wrapper,'evt_sched_update_task') and
            any(op=='li' and arg=='a0,-1' for _,op,arg in instructions(wrapper)),
    }
    if not all(checks.values()):raise ValueError('native full-geometry instruction witness changed: '+repr(checks))
    return checks


def schedule_future_reference(args,out):
    pin='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db'
    rom=args.rom.read_bytes()
    if len(rom)!=0x4c000 or hashlib.sha256(rom).hexdigest()!=pin:
        raise ValueError('saved ROM changed; no future-schedule output created')
    commands=[]
    def run(tool,*argv):
        c=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,argv)];commands.append(c);return subprocess.check_output(c)
    symbols=run('nm','-n',args.layout_elf).decode()
    for name,address in (('g_es_env','00182748'),('es_elt_cmp_task_id','00139c36'),('list_locate','0013492a')):
        if not re.search(r'^'+address+r' A '+name+r'$',symbols,re.M):raise ValueError('native scheduler symbol changed: '+name)
    out.mkdir(parents=True,exist_ok=False);(out/'symbols.txt').write_text(symbols);values=[]
    for name in ('evt_sched_update_acl_param_with_instant','es_calc_next_sn_and_timestamp','evt_sched_insert_task'):
        v=run('objdump','-d','--disassemble='+name,args.layout_elf)
        if ('<'+name+'>:').encode() not in v:raise ValueError('missing future-schedule function: '+name)
        (out/(name+'.asm')).write_bytes(v);values.append(v.decode())
    for name,begin,end in (('predicate',0x139c36,0x139c46),('initial',0x139cfc,0x139dd4)):
        v=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            f'--start-address={begin}',f'--stop-address={end}',args.rom)
        (out/(name+'-rom.asm')).write_bytes(v);values.append(v.decode())
    query=run('objdump','-d','--disassemble=evt_sched_is_update_flag',args.layout_elf)
    (out/'evt_sched_is_update_flag.asm').write_bytes(query);values.append(query.decode())
    checks=schedule_future_contract(*values)
    # Callback argument production and the primary-node preparation call are
    # retained separately; consumption is NOT reported as actual application.
    for name in ('es_task_insert','evt_prog_program_eeq'):
        (out/(name+'.asm')).write_bytes(run('objdump','-d','--disassemble='+name,args.layout_elf))
    obj=out/'evt_task_gle_iob.c.obj';obj.write_bytes(run('ar','p',LIB,obj.name));receipts=[]
    for name in ('start_cbk','evt_cbk','late_cbk','sket_cbk','cancel_cbk'):
        value=run('objdump','-dr','--section=.text.evt_task_gle_iob_'+name,obj)
        (out/(name+'.asm')).write_bytes(value);receipts.append(value.decode())
    event_checks=event_retirement_contract(*receipts,(out/'evt_prog_program_eeq.asm').read_text())
    acquisition=[]
    for name in ('connection_established','process_rx_desc_isr','evt_cbk','rx_cbk'):
        value=run('objdump','-dr','--section=.text.evt_task_gle_iob_'+name,obj)
        (out/('acquisition-'+name+'.asm')).write_bytes(value);acquisition.append(value.decode())
    acquisition_checks=acquisition_timing_contract(*acquisition)
    # Separate immediate full-parameter path; the established four-word
    # with-instant path alone carries no duration8/duration12 update.
    geometry=[]
    for name in ('evt_sched_update_task','evt_task_comm_task_update'):
        value=run('objdump','-d','--disassemble='+name,args.layout_elf)
        if ('<'+name+'>:').encode() not in value:raise ValueError('missing geometry function: '+name)
        (out/(name+'.asm')).write_bytes(value);geometry.append(value.decode())
    for name,begin,end in (('geometry-update',0x139dd4,0x139e24),('geometry-check',0x139cec,0x139cfc)):
        value=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            f'--start-address={begin}',f'--stop-address={end}',args.rom)
        (out/(name+'-rom.asm')).write_bytes(value);geometry.append(value.decode())
    (out/'geometry-create-original.asm').write_bytes(run('objdump','-dr',
        '--section=.text.evt_task_gle_iob_create_es_task',obj))
    geometry_checks=schedule_geometry_contract(geometry[0],geometry[2],geometry[3],geometry[1])
    copies=[]
    for member,name in (('evt_sched_util_ram.c.obj','es_create_elt_and_cpy_without_hdr'),
                        ('evt_sched_mgr_ram.c.obj','es_task_insert'),('evt_sched_ram.c.obj','evt_sched_delete_task')):
        native=out/member;native.write_bytes(run('ar','p',LIB,member))
        value=run('objdump','-dr','--section=.text.'+name,native)
        (out/(name+'-original.asm')).write_bytes(value);copies.append(value.decode())
    value=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
        '--start-address=0x139f00','--stop-address=0x139f4a',args.rom)
    (out/'move-to-cancel-rom.asm').write_bytes(value);copies.append(value.decode())
    copy_checks=schedule_copy_reference_contract(*copies)
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    result=dict(scope='native future tuple production/readback/early consumption only; no live ISO update or event application proof',
        repository=repository_state(),commands=commands,checks=checks,event_retirement_checks=event_checks,
        acquisition_timing_checks=acquisition_checks,
        shallow_copy_path=dict(checks=copy_checks,node_bytes=32,copied_offset=4,copied_bytes=28,shared_configuration_pointer_offset=8,copy_lists=[44,56,68],copied_event_precedes_primary_advance=True,live_reference_retirement_proven=False),
        geometry_path=dict(checks=geometry_checks,immediate_entry='evt_task_comm_task_update',
            primary_fields={'argument8':'configuration4 period','argument12':'configuration8 duration',
                            'argument16':'configuration12 duration','argument20':'configuration16 raw'},
            safe_at_effective_event_proven=False,
            unknown=['full argument initialization and priorities','duration recomputation/log cost',
                     'first-new START/old EEQ exclusion','live parent/map/resource guards',
                     'nonce/cursor continuity and installed radio fields']),
        acquisition_limits='raw fine0 yields native fine125 arithmetically; not endpoint tolerance, failure attribution, future execution or physical calibration',
        inputs={str(LIB):PIN,str(args.rom.resolve()):pin,str(args.layout_elf.resolve()):hashlib.sha256(args.layout_elf.read_bytes()).hexdigest()},
        unknown=['actual effective media event','full configuration installation','old references/nonce continuity','tracking arbitration','public service/AUTO'],
        native_update_ready=False,full_acceptance=False,
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()})
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(out)


def update_reference_contract(stub,table,relocations,init,update,start):
    """Pinned local instruction/data witnesses; not an install ABI or fence."""
    entries=[event for event,_ in struct.iter_unpack('<II',table)] if len(table)==24 else []
    checks={
        'set_param_only_returns_zero':stub==bytes.fromhex('01458280'),
        'preproc_events':entries==[0xe0000,0xe0001,0xb0003],
        'set_param_dispatch':bool(re.search(r'^0*14\s+R_RISCV_32\s+evt_task_gle_iob_set_param$',relocations,re.M)),
        'init_calls_update_sed':'R_RISCV_CALL\tevt_task_gle_iob_update_sed' in init,
        'update_uses_sed_stride196':bool(re.search(r'\bmuliadd\s+s0,a5,s0,196\b',update)),
        'update_zero_source':bool(re.search(r'^\s*2e:\s+[0-9a-f]+\s+li\s+a1,0\s*$',update,re.M)),
        'update_raw_sed26_clear':bool(re.search(r'^\s*74:\s+[0-9a-f]+\s+sh\s+a1,26\(s0\)\s*$',update,re.M)),
        'update_raw_sed36_clear':bool(re.search(r'^\s*96:\s+[0-9a-f]+\s+sh\s+a1,36\(s0\)\s*$',update,re.M)),
        'start_env150_write':bool(re.search(r'^\s*2c:\s+[0-9a-f]+\s+sh\s+a4,150\(a0\)\s*$',start,re.M)),
        'start_env164_write':bool(re.search(r'^\s*58:\s+[0-9a-f]+\s+sh\s+a5,164\(s1\)\s*$',start,re.M))}
    if not all(checks.values()):raise ValueError('pinned update reference changed: '+repr(checks))
    return checks


def update_reference(out):
    """Two archive members; no ROM/device access or repeated broad extraction."""
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(tool,*argv):
        command=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,argv)];commands.append(command)
        return subprocess.check_output(command)
    objects={}
    for name in ('evt_task_gle_iob.c.obj','evt_task_gle_iob_fsm_tbl.c.obj'):
        path=out/name;path.write_bytes(run('ar','p',LIB,name));objects[name]=path
    iob=objects['evt_task_gle_iob.c.obj'];fsm=objects['evt_task_gle_iob_fsm_tbl.c.obj']
    funcs={}
    for name in ('set_param','init_sed','update_sed','start_cbk'):
        symbol='evt_task_gle_iob_'+name;value=run('objdump','-dr','--section=.text.'+symbol,iob)
        (out/(symbol+'.asm')).write_bytes(value);funcs[name]=value.decode()
    raw=out/'set-param.bin';run('objcopy','-O','binary','--only-section=.text.evt_task_gle_iob_set_param',iob,raw)
    table=out/'preproc-table.bin';run('objcopy','-O','binary','--only-section=.rodata.g_evt_task_gle_iob_pre_proc_fsm_act_tbl',fsm,table)
    rel=run('objdump','-r','--section=.rodata.g_evt_task_gle_iob_pre_proc_fsm_act_tbl',fsm).decode();(out/'preproc-relocations.txt').write_text(rel)
    checks=update_reference_contract(raw.read_bytes(),table.read_bytes(),rel,funcs['init_sed'],funcs['update_sed'],funcs['start_cbk'])
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    result=dict(scope='pinned WS63 update stub and destructive initializer witnesses; not live update/ordinal/security proof',
        repository=repository_state(),commands=commands,inputs={str(LIB):PIN},checks=checks,
        interpretation=dict(set_param='four bytes return0, dispatched by native0xb0003; no install/completion',
            update_sed='called by init; raw SED26/36 cleared, full live safety not established',
            start_cbk='16bit env150 and env164 stores; not a proven expanded old-group ordinal'),
        unknown=['atomic effective-event barrier','real expanded schedule ordinal','old/new PDU and nonce continuity','old resource/callback retirement','post-install readback'],
        native_update_ready=False,full_acceptance=False,
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()})
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(out)


def tx_copy_witnesses(acb,rom,veneer,copy):
    """Version-specific instruction witnesses, not arbitrary ABI inference."""
    checks={
        'native_tx_allocator': 'R_RISCV_CALL\tem_alloc_gle_pri_tx_buff' in acb,
        'node_offset':bool(re.search(r'\blhu\s+a5,4\(a0\)',acb)),
        'payload_length':bool(re.search(r'\blhu\s+a3,22\(s0\)',acb)),
        'source_pointer':bool(re.search(r'\blw\s+a2,28\(s0\)',acb)),
        'em_destination':bool(re.search(r'\blui\s+a0,0x49010',acb) and re.search(r'\badd\s+a0,a0,a5',acb)),
        'capacity_equals_length':bool(re.search(r'\bmv\s+a1,a3',acb)),
        'checked_copy_and_error_free':all('R_RISCV_CALL\t'+s in acb for s in ('memcpy_s','em_free_gle_pri_tx_buff','dts_free')),
        'rom_capacity_check':bool(re.search(r'\bbltu\s+a1,a3,',rom)),
        'rom_callback_veneer':bool(re.search(r'\bjal\s+ra,(?:0x)?14ce68\b',rom)),
        'elf_veneer_to_memcpy':bool(re.search(r'\b(?:j|j16)\s+[0-9a-f]+ <memcpy>',veneer)),
        'word_and_tail_writes':all(re.search(r'\b'+op+r'\s',copy) for op in ('lw','sw','lbu','sb'))}
    if not all(checks.values()):raise RuntimeError('pinned TX-copy witnesses changed: '+repr(checks))
    return checks


def tx_copy_reference(args,out):
    """Retain one cached ACB member plus actual ROM->ELF copy chain."""
    rom=args.rom.read_bytes()
    if len(rom)!=0x4c000 or hashlib.sha256(rom).hexdigest()!='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db':
        raise RuntimeError('ROM size/hash changed; no TX-copy output created')
    obj=args.acb_object or ROOT/'artifacts/ws63-audio/abi-native-tx-r1/evt_task_gle_acb.c.obj'
    ar=TOOL/'riscv32-linux-musl-ar';dump=TOOL/'riscv32-linux-musl-objdump'
    member_command=[str(ar),'p',str(LIB),obj.name]
    if obj.name!='evt_task_gle_acb.c.obj' or obj.read_bytes()!=subprocess.check_output(member_command):
        raise RuntimeError('cached TX object differs from pinned archive; no output created')
    if not args.layout_elf.is_file():raise RuntimeError('actual linked ELF required')
    commands=[member_command]
    def decode(*argv):
        command=[str(dump),*map(str,argv)];commands.append(command)
        return subprocess.check_output(command,text=True)
    acb=decode('-dr','--section=.text.evt_task_gle_acb_prog_copy_data',obj)
    checked=decode('-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
        '--start-address=0x10aeb4','--stop-address=0x10aeec',args.rom)
    veneer=decode('-d','--disassemble=__wrap_memcpy',args.layout_elf)
    copy=decode('-d','--disassemble=memcpy',args.layout_elf)
    checks=tx_copy_witnesses(acb,checked,veneer,copy)
    out.mkdir(parents=True,exist_ok=False)
    for name,value in (('acb-tx-copy.asm',acb),('memcpy-s-rom.asm',checked),('memcpy-veneer-elf.asm',veneer),('memcpy-elf.asm',copy)):
        (out/name).write_text(value)
    (out/obj.name).write_bytes(obj.read_bytes())
    (out/'memcpy-s-rom.bin').write_bytes(rom[0xaeb4:0xaeec])
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    inputs=[LIB,obj,args.rom,args.layout_elf,ar,dump]
    result=dict(scope='pinned original TX EM-write ABI and ROM->linked RAM memcpy; not latency/hardware/airtime acceptance',
        repository=repository_state(),commands=commands,checks=checks,
        inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()},
        interpretation='ACB copies synchronously to EM_BASE+node+4 using capacity=count; handles error before publish/free source. IOB candidate retains IRQ ownership and independent capacity/EM bounds.',
        unknown='Not all securec/libc CFG paths, EM bus widths/ordering, worst latency or IRQ/RF interactions are proven. ROM dump ends0x14c000; veneer0x14ce68 is evidenced by THIS ELF, not dump.',full_acceptance=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(out)


def clock_readout_contract(assembly):
    """Pinned ROM instruction witnesses, not a hardware settling guarantee."""
    from stack_audit import instructions
    code={at:(op,arg) for at,op,arg in instructions(assembly)}
    required={0x13657e:('li',r'a4,-17'),0x136580:('andshf',r'a5,a5,a4,ror,5'),0x136596:('lw',r'a4,1280\(a4\)'),0x13659a:('bltz',r'a4,(?:0x)?13658e'),
        0x13659e:('lw',r'a5,0\(a5\)'),0x1365a2:('andshf',r'a0,a5,a0,ror,5')}
    checks={hex(at):at in code and code[at][0]==op and bool(re.fullmatch(pattern,code[at][1].split('#')[0].strip()))
        for at,(op,pattern) in required.items()}
    if not all(checks.values()):raise ValueError('pinned ROM post-ready read changed: '+repr(checks))
    return dict(poll_address=0x136596,poll_branch=0x13659a,post_ready_read=0x13659e,
        result_uses_final_read=0x1365a2,checks=checks,
        scope='Separate read after ready in pinned ROM; not a measured first/final data difference, settling rule or current-time bound',full_acceptance=False)


def clock_mask_reference(out):
    """Reproduce vendor fused-mask spelling from known C, not an ISA guess."""
    fixture=Path(__file__).parent/'fixtures/clock_request_masks.c'
    settings=Path(__file__).parent/'fixtures/clock_mask_flags.json'
    compiler=ROOT/'src/tools/bin/compiler/riscv/cc_riscv32_musl_105/cc_riscv32_musl_fp/bin/riscv32-linux-musl-gcc'
    flags=json.loads(settings.read_text())['flags']
    source=out/fixture.name;source.write_bytes(fixture.read_bytes())
    (out/settings.name).write_bytes(settings.read_bytes())
    assembly=out/'clock_request_masks.s'
    argv=[str(compiler),*flags,'-S',str(source),'-o',str(assembly)]
    subprocess.run(argv,check=True)
    text=assembly.read_text()
    def body(name):
        found=re.findall(r'^'+name+r':\n(.*?)^\s*\.size\s+'+name+r',',text,re.M|re.S)
        if len(found)!=1:raise ValueError('missing mask fixture function')
        return found[0]
    checks={n:bool(re.search(r'li\s+a5,'+str(mask)+r'\n\s*andshf\s+a0,a0,a5,ror,'+str(rotate),body(n)))
        for n,mask,rotate in [('clear31',-17,5),('clear30',-17,6),('low30',-25,5)]}
    if not all(checks.values()):raise ValueError('pinned compiler mask spelling changed; inspect output')
    return dict(command=argv,inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (fixture,settings,compiler)},checks=checks,
        limitation='C-mask equivalence for this compiler/flags only; not a general custom-ISA or hardware-readout proof')


def open_map_reference(out,rom):
    """Retain exact native deferral/restore ABI; no live objects or device I/O."""
    raw=rom.read_bytes()
    if len(raw)!=0x4c000 or hashlib.sha256(raw).hexdigest()!='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db':
        raise ValueError('pinned ROM changed')
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(tool,*args):
        c=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,args)];commands.append(c)
        return subprocess.check_output(c)
    paths={}
    for name in ('lm_gle_acb_srv_map.c.obj','lm_gle_acb.c.obj','lm_gle_acb_fsm_tbl.c.obj'):
        p=out/name;p.write_bytes(run('ar','p',LIB,name));paths[name]=p
        (out/(name+'.asm')).write_bytes(run('objdump','-dr',p))
    request=run('objdump','-dr','--section=.text.lm_gle_req_map_upd_act',paths['lm_gle_acb_srv_map.c.obj']).decode()
    complete=run('objdump','-dr','--section=.text.lm_gle_map_instant_cmp_act',paths['lm_gle_acb_srv_map.c.obj']).decode()
    table=run('objdump','-r',paths['lm_gle_acb_fsm_tbl.c.obj']).decode()
    (out/'parent-table-relocations.txt').write_text(table)
    pieces={}
    for label,lo,hi in (('list-size',0x134726,0x13472a),('restore',0x13f884,0x13f8cc),('save',0x13f96a,0x13f9c0)):
        s=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',f'--start-address={lo}',f'--stop-address={hi}',rom).decode()
        (out/(label+'-rom.asm')).write_text(s);(out/(label+'-rom.bin')).write_bytes(raw[lo-0x100000:hi-0x100000]);pieces[label]=s
    checks={
        'request_checks_native_service':'R_RISCV_CALL\tlm_gle_acb_check_exist_srv_fsm' in request,
        'request_saves_native_message':'R_RISCV_CALL\tfsm_msg_save_to_tail_ext' in request,
        'request_parent_queue24':bool(re.search(r'\baddi\s+a0,s6,24\b',request)),
        'request_saved_return1':bool(re.search(r'\bli\s+a5,1\b',request)),
        'completion_restores_native_queue':'R_RISCV_CALL\tfsm_msg_restore_to_head_ext' in complete,
        'completion_queue24':bool(re.search(r'\baddi\s+a0,s1,24\b',complete)),
        'table_uses_request_action':bool(re.search(r'R_RISCV_32\s+lm_gle_req_map_upd_act\b',table)),
        'list_size_word8':bool(re.search(r'\blw\s+a0,8\(a0\)',pieces['list-size'])),
        'save_capacity20':bool(re.search(r'\bbltui\s+a0,20,',pieces['save'])),
        'save_uses_original_insert':bool(re.search(r'\bjal\s+ra,(?:0x)?13474a\b',pieces['save'])),
        'restore_uses_original_concat':bool(re.search(r'\bjal\s+ra,(?:0x)?134846\b',pieces['restore']))}
    if not all(checks.values()):raise ValueError('OPEN/map arbitration ABI changed: '+repr(checks))
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    inputs=[LIB,rom,ROOT/'src/drivers/chips/ws63/rom_config/acore/acore.sym',TOOL/'riscv32-linux-musl-objdump']
    result=dict(scope='pinned native map queue/ROM ownership witnesses, not protocol/hardware acceptance',commands=commands,
        repository=repository_state(),checks=checks,inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
        interpretation='Existing native busy path saves the original message and returns1; restore moves saved queue to global dispatch. Arguments134/487 are original trace context, not an FSM state write. Guard count<20 to avoid native eviction. Header ownership/teardown still belongs to original dispatcher.',
        full_acceptance=False,outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()})
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(out)



def initial_map_contract(parts):
    """Exact pinned instruction witnesses, not an initial-map admission rule."""
    from stack_audit import instructions
    def body(key,symbol):
        text=parts[key]
        if text.count('Disassembly of section .text.'+symbol+':')!=1 or text.count('<'+symbol+'>:')!=1:
            raise ValueError('one isolated native function required: '+symbol)
        ins={a:(op,args) for a,op,args in instructions(text)}
        def at(a,op,args):return ins.get(a)==(op,args)
        def call(symbol):
            sites=[int(a,16) for a in re.findall(r'^\s*([0-9a-f]+): R_RISCV_CALL\s+'+re.escape(symbol)+r'\s*$',text,re.M)]
            if len(sites)!=1 or sites[0] not in ins or ins[sites[0]][0]!='auipc':return -1
            return sites[0]
        return at,call
    q,qcall=body('request','lm_gle_req_map_upd_act')
    c,ccall=body('create','lm_gle_create_map_srv_fsm')
    d,dcall=body('desc','lm_gle_acb_init_desc')
    t,tcall=body('parameters','lm_gle_acb_init_task_param')
    i,icall=body('initial','lm_gle_acb_start_init_map')
    a,acall=body('start','lm_gle_acb_start')
    h,hcall=body('classify','dm_gle_hci_set_chnl_cls_act')
    g,gcall=body('master','lm_gle_acb_start_master')
    n,ncall=body('slave','lm_gle_acb_start_slave')
    checks={
      'request_classifies_before_comparison':0<=qcall('dm_gle_get_host_chnl_cls_map')<qcall('lm_chnl_scan_get_gle_chnl_map')<qcall('memcmp')<qcall('lm_gle_create_map_srv_fsm'),
      'request_compares_ten_bytes_current_lm95':q(0x10a,'li','a2,10') and q(0x10c,'addi','a1,sp,4') and q(0x10e,'addi','a0,s6,95'),
      'unchanged_branch_skips_constructor':q(0x11a,'li','a5,0') and q(0x11c,'beqz','a0,4c <.L52>') and q(0x4c,'mv','a0,a5') and q(0x4e,'popret','{ra,s0-s6},48'),
      'native_request_rearms_normal_timer':q(0x134,'l.li','a0,0xb007f') and qcall('btc_timer_set')==0x13a,
      'constructor_allocates_24_and_forwards_original_message':c(4,'li','a0,24') and ccall('dts_malloc')==0xc and ccall('fsm_msg_forward')==0xa6 and c(0xa4,'mv','a1,s2'),
      'constructor_copy_new_map_to12_and_return2':c(0x84,'li','a2,10') and c(0x94,'addi','a0,s0,12') and ccall('memcpy')==0x98 and c(0xae,'li','a0,2'),
      'constructor_allocation_or_service_failure_returns0':ccall('dts_free')==0x78 and c(0x80,'li','a0,0') and c(0xb0,'popret','{ra,s0-s7},80'),
      'initial_lm_map_is_input50_not_a_later_register_snapshot':d(0x2e,'addi','a2,s1,50') and d(0x32,'addi','a0,s0,95') and dcall('memcpy_s')==0x36,
      'role_and_peer_are_constructor_inputs':d(2,'lbu','a5,60(a1)') and d(0xe,'sb','a5,52(a0)') and d(6,'addi','s2,a0,69') and d(0x14,'addi','a1,a1,63'),
      'native_parameters_copy60_and_use_local_stamp72_fine76':t(8,'li','a2,60') and tcall('memcpy')==0x12 and t(0x68,'lhu','a4,76(s0)') and t(0x72,'lw','a4,72(s0)'),
      'native_T_delta_reads_wire0_separately_from_local_begin':t(0xf0,'lw','a5,0(s0)') and t(0xf2,'sub','a5,a5,a4') and t(0xfa,'sw','a5,80(s1)'),
      'G_T_start_set_input_role_then_call_common_start':g(0,'sb','zero,60(a1)') and gcall('lm_gle_acb_start')==4 and n(0,'li','a5,1') and n(2,'sb','a5,60(a1)') and ncall('lm_gle_acb_start')==6,
      'native_initial_map_only_starts_assessment_and_timer':i(0xc,'lbu','a5,52(a0)') and i(0x10,'bnez','a5,56 <.L82>') and icall('lm_chnl_scan_add_map_assessment_module')==0x1a and icall('btc_timer_set')>=0,
      'assessment_starts_after_connection_complete':0<=acall('lm_gle_comm_send_con_cmp_evt')<acall('lm_gle_acb_start_init_map'),
      'unchanged_Host_classification_skips_broadcast':hcall('memcmp')==0x5c and h(0x66,'beqz','a0,94 <.L45>') and hcall('fsm_send_group_msg_match_fsm_type')==0x8c,
    }
    if not all(checks.values()):raise ValueError('initial map provenance ABI changed: '+repr(checks))
    return checks


def initial_map_reference(out,rom):
    raw=rom.read_bytes()
    if len(raw)!=0x4c000 or hashlib.sha256(raw).hexdigest()!='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db':raise ValueError('pinned ROM changed')
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(tool,*args):
        cmd=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,args)];commands.append(cmd);return subprocess.check_output(cmd)
    objects={}
    for name in ('lm_gle_acb_srv_map.c.obj','lm_gle_acb.c.obj','dm_gle.c.obj','lm_gle_initiate_act.c.obj','lm_gle_adv_act.c.obj'):
        p=out/name;p.write_bytes(run('ar','p',LIB,name));objects[name]=p
        (out/(name+'.symbols')).write_bytes(run('nm','-S',p))
        (out/(name+'.relocations')).write_bytes(run('objdump','-r',p))
    functions={'request':('lm_gle_acb_srv_map.c.obj','lm_gle_req_map_upd_act'),
      'create':('lm_gle_acb_srv_map.c.obj','lm_gle_create_map_srv_fsm'),
      'initial':('lm_gle_acb_srv_map.c.obj','lm_gle_acb_start_init_map'),
      'desc':('lm_gle_acb.c.obj','lm_gle_acb_init_desc'),'parameters':('lm_gle_acb.c.obj','lm_gle_acb_init_task_param'),
      'start':('lm_gle_acb.c.obj','lm_gle_acb_start'),'master':('lm_gle_acb.c.obj','lm_gle_acb_start_master'),
      'slave':('lm_gle_acb.c.obj','lm_gle_acb_start_slave'),'classify':('dm_gle.c.obj','dm_gle_hci_set_chnl_cls_act')}
    parts={}
    for key,(obj,fn) in functions.items():
        parts[key]=run('objdump','-dr','--section=.text.'+fn,objects[obj]).decode();(out/(fn+'.asm')).write_text(parts[key])
    checks=initial_map_contract(parts)
    for name,lo,hi in (('fsm_msg_alloc',0x13f5c4,0x13f5d6),('fsm_send_msg',0x13f7d8,0x13f7f6),('fsm_send_basic_msg',0x13f7f6,0x13f818)):
        (out/(name+'.rom.asm')).write_bytes(run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',f'--start-address={lo}',f'--stop-address={hi}',rom))
        (out/(name+'.rom.bin')).write_bytes(raw[lo-0x100000:hi-0x100000])
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    result=dict(scope='static pinned initial-map/no-op provenance; not initial timeline seeding, forced refresh approval or hardware acceptance',
      repository=repository_state(),commands=commands,checks=checks,
      inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in (LIB,rom,TOOL/'riscv32-linux-musl-objdump')},
      interpretations=['natural unchanged classification creates no MAP service/transition','same Host mask does not force an update','constructor input50..59 supplies initial LM95..104','raw wire0 and local stamp72/fine76 are distinct inputs; do not add offset to wire0 without a proven field contract'],
      unknown=['pre-bind accepted initial wire identity and lifetime','first shared G time/fine mapping','unchanged-map refresh request lifetime and native failure/forwarding semantics','T acceptance and actual first-event coherence'],
      initial_install_authorized=False,full_acceptance=False,
      outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()})
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(out)

def iob_tx_buffer_contract(fill, program, allocate, publish):
    """Positive witnesses in Controller017a; NOT an RF/header-owner decoder.

    Inputs are complete, separately extracted object sections. Offsets are
    section-relative, never addresses borrowed from a reference-chip image.
    A matching result does not authorize writing a header into EM headroom.
    """
    from stack_audit import instructions
    def at(text, address, operation, operands):
        return (address, operation, operands) in instructions(text)
    def call(text, address, target):
        return bool(re.search(r'^\s*'+format(address, 'x')+
            r': R_RISCV_CALL\s+'+re.escape(target)+r'\s*$', text, re.M))
    checks = {
        'node_reference_copied_without_rewind_or_shift': all(at(fill, *x) for x in (
            (0x36, 'lw', 'a5,24(s1)'), (0x38, 'lhu', 'a5,4(a5)'),
            (0x3a, 'sh', 'a5,4(s0)'))),
        'payload_length_from_aux4': at(fill, 0x3c, 'lhu', 's2,4(s1)'),
        'mic_query_then_add4': call(fill, 0x48, 'encrypt_is_tx_mic_en') and
            at(fill, 0x54, 'addi', 's2,s2,4'),
        'descriptor_length_is_11bit': at(fill, 0x60, 'andi', 's2,s2,2047') and
            at(fill, 0x74, 'sh', 's2,24(s0)'),
        'flush_low16_is_separate_from_payload': at(fill, 0x7c, 'lw', 'a5,8(s1)') and
            at(fill, 0x84, 'sh', 'a5,22(s0)'),
        'sed168_and_env264_select_pd18': at(fill, 0x86, 'lhu', 'a5,168(s4)') and
            at(fill, 0x94, 'lbu', 'a4,264(s3)') and at(fill, 0xa2, 'sb', 'a5,18(s0)'),
        'dataid_is_delegated': call(fill, 0xa8, 'evt_task_gle_iob_update_dataid'),
        'hci_length22_reaches_allocator': at(program, 0x5c, 'lhu', 'a2,22(s1)') and
            call(program, 0x62, 'evt_task_gle_iob_tx_node_alloc'),
        'allocator_length_arg_reaches_aux4': at(allocate, 8, 'mv', 's2,a2') and
            at(allocate, 0x2a, 'sh', 's2,4(a5)'),
        'hci_buffer28_reaches_aux24': at(program, 0x70, 'lw', 'a5,28(s1)') and
            at(program, 0x78, 'sw', 'a5,24(s0)'),
        'hci_flags_are_copied_separately': at(program, 0x7a, 'lw', 'a5,20(s1)') and
            at(program, 0x80, 'srli', 'a5,a5,0xb') and
            at(program, 0x86, 'andi', 'a5,a5,6') and at(program, 0x8a, 'sb', 'a5,3(s0)'),
        'hci_publish_then_wrapper_free': call(program, 0xc6, 'evt_task_gle_iob_prog_tx_node') and
            call(program, 0xd0, 'dts_free'),
        'native_publish_uses_same_constructor': call(publish, 0xa, 'evt_task_gle_iob_fill_txpd'),
    }
    # The exact store/call set narrows the claim to this function. Other
    # producers, callees, SED interpretation and silicon framing remain open.
    checks['fill_store_set_is_descriptor_and_stack_only'] = [
        (a, op, arg) for a, op, arg in instructions(fill) if op in ('sb', 'sh', 'sw')
    ] == [(0x34,'sh','a5,2(s0)'), (0x3a,'sh','a5,4(s0)'),
          (0x46,'sw','a1,12(sp)'), (0x66,'sh','a5,2(s0)'),
          (0x74,'sh','s2,24(s0)'), (0x7a,'sh','a5,26(s0)'),
          (0x84,'sh','a5,22(s0)'), (0xa2,'sb','a5,18(s0)')]
    checks['fill_call_set_is_mic_and_dataid_only'] = re.findall(
        r'R_RISCV_CALL\s+(\S+)', fill) == ['encrypt_is_tx_mic_en', 'evt_task_gle_iob_update_dataid']
    if not all(checks.values()):
        raise ValueError('IOB TX buffer witness changed: '+repr(checks))
    return dict(version=1, checks=checks, header_owner_proven=False,
        physical_fetch_mechanism_proven=False, hardware_validation=False,
        scope='Pinned software construction only; no standard header insertion, RF decode, or MIC/CRC hardware proof')



FRAMING_SECTIONS = {
    'fill': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_fill_txpd'),
    'program': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_prog_hci_data'),
    'allocate': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_tx_node_alloc'),
    'publish': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_prog_tx_node'),
    'rx_content': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_process_rx_content_isr'),
    'rx_iob': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_recv_iob_data'),
    'rx_length': (False, 'evt_task_gle_comm.c.obj', 'evt_task_gle_get_rx_length'),
    'iso_alloc': (False, 'hci_bt.c.obj', 'hci_iso_data_alloc'),
    'rx_forward': (False, 'pub_if.c.obj', 'hci_gle_rx_icb_data'),
    'host_sync': (True, 'gle_hci_ui.c.obj', 'gle_hci_sync_data_send'),
    'host_data': (True, 'gle_hci_data.c.obj', 'gle_hci_internal_data_send'),
    'host_packet': (True, 'gle_hci_send_data.c.obj', 'gle_hci_acl_data_send2tl'),
    'host_rx_dispatch': (True, 'gle_hci_core.c.obj', 'gle_hci_tl_recv_data_buff'),
    'host_icb_rx': (True, 'gle_hci_data.c.obj', 'hci_tl_gle_recv_icb_data_proc'),
    'icb_input': (False, 'hci_if.c.obj', 'hci_if_gle_rx_iob'),
    'icb_alloc': (False, 'hci_gle.c.obj', 'hci_icb_data_alloc'),
    'icb_consumer': (False, 'hci_gle.c.obj', 'hci_gle_icb_received'),
    'iob_create': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_create'),
    'iob_init': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_init'),
    'iob_init_sed': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_init_sed'),
    'iob_update_sed': (False, 'evt_task_gle_iob.c.obj', 'evt_task_gle_iob_update_sed'),
    'acb_rx_content': (False, 'evt_task_gle_acb_isr.c.obj', 'evt_task_gle_acb_process_rx_content_isr'),
}


def framing_cpu_contract(parts):
    """Selected software boundaries, never a silicon framing conclusion.

    In particular iso_alloc is a real allocator, not a null stub. The Host
    sync name delegates to the generic ACL path; names do not prove ISO.
    """
    from stack_audit import instructions
    if set(parts) != set(FRAMING_SECTIONS):
        raise ValueError('complete framing section set required')
    base = iob_tx_buffer_contract(*(parts[k] for k in ('fill','program','allocate','publish')))
    def at(key, address, operation, operands):
        return (address,operation,operands) in instructions(parts[key])
    def calls(key):
        return re.findall(r'R_RISCV_CALL\s+(\S+)', parts[key])
    def stores(key):
        return [(a,op,arg) for a,op,arg in instructions(parts[key]) if op in ('sb','sh','sw')]
    checks = dict(
        original_rx_content_only_releases_descriptor=(
            instructions(parts['rx_content']) == [(0,'andi','a0,a1,255'),(4,'auipc','t1,0x0'),(8,'jr','t1')]
            and calls('rx_content') == ['em_free_gle_rx_desc']),
        iob_rx265_nonzero_routes_to_mic_failure_terminate=(
            at('rx_iob',0x10,'lbu','a5,265(a0)') and at('rx_iob',0x14,'beqz','a5,2e <.L53>')
            and at('rx_iob',0x16,'lbu','a0,24(s0)') and at('rx_iob',0x32,'addi','a1,a1,4')
            and at('rx_iob',0x3e,'li','a0,2') and calls('rx_iob') == ['evt_task_comm_env_get',
                'em_free_gle_rx_desc','evt_task_gle_iob_send_mic_failure_terminate','hci_gle_rx_icb_data']),
        rx_length_is_pd26_shift5_then_optional_mic4=(
            at('rx_length',0x14,'lhu','s0,26(a1)') and at('rx_length',0x16,'srli','s0,s0,0x5')
            and at('rx_length',0x26,'addi','s0,s0,-4') and not stores('rx_length')
            and calls('rx_length') == ['encrypt_is_rx_mic_en']),
        iso_allocator_delegates_length_to_malloc=(
            instructions(parts['iso_alloc']) == [(0,'mv','a0,a1'),(2,'auipc','t1,0x0'),(6,'jr','t1')]
            and calls('iso_alloc') == ['dts_malloc']),
        host_sync_is_queued_a4_generic_data=(
            at('host_sync',0xa,'li','a4,164') and not stores('host_sync')
            and calls('host_sync') == ['fsm_event_func_internal']
            and 'R_RISCV_48_LLUI\tgle_hci_internal_data_send' in parts['host_sync']),
        selected_host_data_uses_acl_and_qos=(
            at('host_data',0x46,'li','a3,0')
            and calls('host_data') == ['btos_free','btos_free','gle_device_link_get_by_handle',
                'gle_hci_acl_data_send2tl','gle_qos_list_add'] and not stores('host_data')),
        selected_host_packet_uses_acb_credits_and_hci_copy=(
            at('host_packet',0xce,'sh','s6,2(a0)') and at('host_packet',0x104,'sh','a5,0(a0)')
            and at('host_packet',0x110,'sw','a0,4(s1)') and at('host_packet',0x116,'mv','a2,s4')
            and at('host_packet',0x11e,'jalr','ra') and at('host_packet',0x154,'li','a1,45')
            and calls('host_packet') == ['gle_tx_acb_data_len_get','fsm_msg_alloc','dts_malloc',
                'memcpy_s','dts_free','fsm_msg_buf_free','log_event_print0','api_h2c_write',
                'buff_res','log_event_print3','gle_tx_acb_num_sub',
                'gle_qos_link_hci_buffer_data_num_add','dts_thread_set_sem','gle_tx_acb_data_num_get']),
        original_rx_forward_is_callback_not_header_parser=(
            at('rx_forward',0xa,'lw','a1,4(a0)') and at('rx_forward',0xc,'addi','a2,a0,20')
            and at('rx_forward',0x10,'li','a0,164') and at('rx_forward',0x14,'jr','a5')
            and not stores('rx_forward') and calls('rx_forward') == []),
        host_type164_queues_selected_icb_consumer=(
            at('host_rx_dispatch',0x44,'li','a5,164') and at('host_rx_dispatch',0x48,'beq','s0,a5,100 <.L19>')
            and at('host_rx_dispatch',0x100,'jal','ra,112 <.L49>')
            and at('host_rx_dispatch',0x104,'bnei','a0,1,b6 <.L22>')
            and at('host_rx_dispatch',0x108,'jal','ra,11e <.L46>')
            and re.search(r'10a: R_RISCV_48_LLUI\s+hci_tl_gle_recv_icb_data_proc\b',parts['host_rx_dispatch']) is not None
            and at('host_rx_dispatch',0x110,'j','f4 <.L38>') and at('host_rx_dispatch',0xf4,'jal','ra,12c <.L52>')
            and re.search(r'f6: R_RISCV_CALL\s+fsm_event_func_external\b',parts['host_rx_dispatch']) is not None),
        selected_host_icb_rx_is_noop_not_sdu_parser=(
            instructions(parts['host_icb_rx']) == [(0,'ret','')] and not calls('host_icb_rx')),
        hci_icb_input_copies_then_calls_selected_stub=(
            at('icb_input',0xa,'lhu','a1,2(s0)') and at('icb_input',0x3c,'lhu','a3,2(s0)')
            and at('icb_input',0x40,'lw','a2,4(s0)') and at('icb_input',0x42,'mv','a1,a3')
            and at('icb_input',0x4c,'mv','a0,s0') and not stores('icb_input')
            and calls('icb_input') == ['hci_icb_data_alloc','log_event_print0','dts_free',
                'memcpy_s','hci_gle_icb_received']),
        hci_icb_allocator_is_malloc_not_em_node=(
            instructions(parts['icb_alloc']) == [(0,'mv','a0,a1'),(2,'auipc','t1,0x0'),(6,'jr','t1')]
            and calls('icb_alloc') == ['dts_malloc']),
        hci_icb_selected_consumer_is_noop=(
            instructions(parts['icb_consumer']) == [(0,'ret','')] and calls('icb_consumer') == []),
        iob_create_zeroes368_before_init_and_scheduler=(
            at('iob_create',0x48,'li','a0,368') and at('iob_create',0x5a,'li','a3,368')
            and at('iob_create',0x5e,'mv','a1,a3') and at('iob_create',0x60,'li','a2,0')
            and all(re.search(r'^\s*'+format(a,'x')+r': R_RISCV_CALL\s+'+n+r'\s*$',parts['iob_create'],re.M)
                for a,n in ((0x4c,'dts_malloc'),(0x62,'memset_s'),(0xb2,'evt_task_gle_iob_init'),
                    (0xdc,'evt_task_gle_iob_create_es_task')))),
        iob_init_copies_raw_phy_and_counter_inputs=(all(at('iob_init',*x) for x in (
            (0x16,'lbu','a4,60(a1)'),(0x1e,'sb','a4,42(a0)'),
            (0x3a,'lbu','a5,62(a1)'),(0x3e,'sb','a5,60(a0)'),
            (0x42,'lbu','a5,63(a1)'),(0x46,'sb','a5,61(a0)'),
            (0x86,'lbu','a5,66(s1)'),(0x90,'sb','a5,353(s0)'),
            (0x94,'lbu','a5,67(s1)'),(0x9e,'sb','a5,354(s0)')))
            and calls('iob_init') == ['memcpy','memcpy_s','pwr_ctrl_get_dft_tx_power_level',
                'evt_task_gle_iob_init_sed','evt_task_gle_iob_init_reg']),
        iob_init_sed_zeroes196_then_delegates=(
            at('iob_init_sed',0xe,'li','a3,196') and at('iob_init_sed',0x18,'li','a2,0')
            and at('iob_init_sed',0x1e,'mv','a1,a3')
            and calls('iob_init_sed') == ['memset_s','evt_task_gle_iob_config_enc',
                'evt_task_gle_iob_update_sed','evt_task_gle_iob_init_link_param']),
        iob_update_raw_e60_e61_reaches_sed168_and154=(all(at('iob_update_sed',*x) for x in (
            (0xa2,'lbu','a5,60(s1)'),(0xaa,'andi','a4,a5,3'),
            (0xae,'lhu','a5,168(s0)'),
            (0xb6,'orshf','a5,a5,a4,sll,10'),(0xba,'sh','a5,168(s0)'),
            (0xbe,'lbu','a4,61(s1)'),(0xc6,'andi','a4,a4,3'),
            (0xca,'orshf','a3,a3,a4,sll,13'),(0xce,'sh','a3,154(s0)')))
            and calls('iob_update_sed') == ['evt_task_gle_iob_check_trx_format','evt_task_gle_iob_config_map']),
        acb_rx_software_reads_segment_and_subtracts_two=(all(at('acb_rx_content',*x) for x in (
            (0x56,'bgeui','a0,2,72 <.L38>'),(0xa0,'addi','s5,s5,-2'),
            (0xb4,'lbu','a0,34(s3)'),(0xc2,'lbu','a5,0(a0)'),
            (0xca,'srli','a5,a5,0x1'),(0xce,'andi','a5,a5,3'),
            (0xd6,'sh','s5,2(s0)')))
            and all('R_RISCV_CALL\t'+n in parts['acb_rx_content'] for n in
                ('evt_task_gle_get_rx_length','em_get_rx_buff_offset','fsm_send_msg'))))
    if not all(checks.values()):
        raise ValueError('framing software boundary witness changed: '+repr(checks))
    return dict(version=3,checks=checks,tx=base,
        scope='selected pinned CPU functions only; omitted callees and indirect callbacks remain explicit',
        initialization_scope='positive producer/consumer instructions; not a transitive alias proof or hardware adaptation-mode identification',
        hci_input_scope='Controller receives Host HCI ICB input, NOT air RX; selected consumer is ret, so this is not a complete alternate ISO sender',
        host_rx_scope='Selected Host type164 branch queues hci_tl_gle_recv_icb_data_proc, whose entire body is ret; no SDU parsing/delivery here. Upstream registration and transport lifetime remain separate.',
        acb_comparison_scope='ACB explicitly reads its own RX header; do not infer IOB hardware behavior or transfer equal-offset fields',
        unresolved=['buffer/transport consumers outside the selected Host packet function',
            'upstream RX callback registration/transport buffer lifetime', 'SED/Controller hardware header insertion or stripping',
            'standard SDU ordinal location in actual RX boundary'],
        header_owner_proven=False,standard_sdu_identity_proven=False,full_acceptance=False)




def framing_callback_veneers(symbol_text, sect, assembly):
    """Only three fixed 4-byte linker veneers with zero-sized FUNC symbols.

    Never extend zero-sized functions to the next symbol or include ff fill.
    The ROM callback linker contract gives exactly one 32-bit jump here.
    """
    result={}
    for name,address in (('__wrap_hw_em_get_gle_tx_buff_free_list',0x14cce0),
                         ('__wrap_dts_disable_int',0x14caf0),('__wrap_dts_enable_int',0x14caf8)):
        rows=[p for line in symbol_text.splitlines() if len(p:=line.split())>=8 and p[7]==name]
        if len(rows)!=1:raise ValueError('one callback veneer symbol required: '+name)
        p=rows[0];ss=[v for v in sect if v['index']==p[6] and v['name']=='.rom_ram_cb_text' and 'AX' in v['flags']]
        if (p[3]!='FUNC' or int(p[2])!=0 or int(p[1],16)!=address or len(ss)!=1 or
            not ss[0]['address']<=address<=ss[0]['address']+ss[0]['size']-4):
            raise ValueError('fixed zero-sized callback veneer contract changed: '+name)
        matches=re.findall(r'^\s*'+format(address,'x')+r':\s+([0-9a-f]{8})\s+(j16|j)\s+([^\n]+)$',assembly,re.M)
        if len(matches)!=1:raise ValueError('one32bit callback jump required: '+name)
        _,op,arg=matches[0]
        result[name]=dict(address=address,size=4,declared_size=0,scope='fixed linker veneer, not inferred FUNC extent',
            instructions=[(address,op,arg.split(' #')[0].strip())])
    return result


def framing_allocator_contract(fs):
    """Resolve only this ELF's normal allocation callback boundary.

    IRQ panic branches and all other writers are outside this witness.
    Firmware veneers at14cxxx must not be read from the shorter ROM dump.
    """
    names=('hw_em_get_gle_tx_buff_free_list','dts_disable_int','dts_enable_int')
    checks={}
    for n in names:
        wrap='__wrap_'+n;code=fs[wrap]['instructions']
        checks[wrap]=(len(code)==1 and code[0][1] in ('j','j16') and
            code[0][2]==format(fs[n]['address'],'x')+' <'+n+'>')
    getter=fs[names[0]]['instructions'];checks['free_list_is_selected_ram_metadata']=(
        [(op,arg) for _,op,arg in getter]==[('l.li','a0,0xa45d4c'),('addi','a0,a0,76'),('ret','')])
    for n in names[1:]:
        code=fs[n]['instructions']
        writes=[(op,arg) for _,op,arg in code if op in ('sb','sh','sw')]
        checks[n+'_writes_only_selected_irq_state']=(writes==
            ([('sw','a5,0(a4)'),('sh','a5,0(a3)')] if n=='dts_disable_int' else [('sh','a5,0(a4)')]) and
            any(op=='l.li' and arg.endswith(',0x18391c') for _,op,arg in code) and
            any(op=='l.li' and arg.endswith(',0x183918') for _,op,arg in code))
    if not all(checks.values()):raise ValueError('linked allocator callback witness changed: '+repr(checks))
    return dict(checks=checks,metadata_list=0xa45d4c+76,
        scope='selected actual ELF callback and normal metadata/IRQ writes only; not all runtime pointer aliases or panic paths',
        header_owner_proven=False,full_acceptance=False)


def framing_cpu_reference(args, out):
    rom = args.rom.read_bytes()
    rom_pin = '22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db'
    if len(rom) != 0x4c000 or hashlib.sha256(rom).hexdigest() != rom_pin:
        raise ValueError('ROM identity changed; no framing output created')
    if hashlib.sha256(HOST_LIB.read_bytes()).hexdigest() != HOST_PIN:
        raise ValueError('Host identity changed; no framing output created')
    out.mkdir(exist_ok=False);commands=[];objects={};parts={}
    def run(tool,*argv):
        cmd=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,argv)];commands.append(cmd)
        return subprocess.check_output(cmd)
    for key,(host,name,fn) in FRAMING_SECTIONS.items():
        identity=(host,name)
        if identity not in objects:
            obj=out/(('host-' if host else 'controller-')+name)
            obj.write_bytes(run('ar','p',HOST_LIB if host else LIB,name));objects[identity]=obj
            (out/(obj.name+'.symbols')).write_bytes(run('nm','-S',obj))
        parts[key]=run('objdump','-dr','--section=.text.'+fn,objects[identity]).decode()
        (out/(fn+'.asm')).write_text(parts[key])
    proof=framing_cpu_contract(parts)
    # Retain ROM evidence; these are not silently promoted to checked silicon
    # or transitive allocator/list/IRQ proofs.
    for name,lo,hi in [('rx_buffer_offset',0x137f68,0x137f84),
                       ('tx_buffer_allocate',0x138308,0x138320)]:
        (out/(name+'.rom.asm')).write_bytes(run('objdump','-D','-b','binary','-m','riscv:rv32',
            '--adjust-vma=0x100000',f'--start-address={lo}',f'--stop-address={hi}',args.rom))
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    linked=None
    if args.layout_elf:
        from kernel_context_evidence import image_layout,selected_functions
        if args.layout_elf.name!='ws63-audio.elf':raise ValueError('actual ws63-audio.elf required')
        layout=image_layout(args.layout_elf.parent)
        assembly=run('objdump','-d',args.layout_elf).decode()
        names=('__wrap_hw_em_get_gle_tx_buff_free_list','hw_em_get_gle_tx_buff_free_list',
            '__wrap_dts_disable_int','dts_disable_int','__wrap_dts_enable_int','dts_enable_int')
        fs=selected_functions(layout,assembly,[n for n in names if not n.startswith('__wrap_')])
        fs.update(framing_callback_veneers(run('readelf','-sW',args.layout_elf).decode(),layout['sections'],assembly))
        linked=framing_allocator_contract(fs)
        linked['elf_sha256']=layout['elf_sha256'];linked['functions']=fs
        (out/'allocator-linked.json').write_text(json.dumps(linked,indent=2)+'\n')
        for fn in names:
            (out/(fn+'.elf.asm')).write_bytes(run('objdump','-d','--disassemble='+fn,args.layout_elf))
        # The callback veneers lie OUTSIDE the saved 0x4c000 ROM. Bind them
        # to this actual ELF, never disassemble empty space as instructions.
    result=dict(scope='software framing boundary audit; no device/QEMU/RF or formal PCM acceptance',
        repository=repository_state(),commands=commands,proof=proof,linked_allocator=linked,
        inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (LIB,HOST_LIB,args.rom,TOOL/'riscv32-linux-musl-objdump',*((args.layout_elf,) if args.layout_elf else ()))},
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()},
        full_acceptance=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(facts_match_pinned_baseline=True,header_owner_proven=False,
        standard_sdu_identity_proven=False,result=str(out/'result.json')),indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='new artifacts/ws63-audio subdirectory')
    parser.add_argument('--rom', type=Path, help='optional saved0x100000/0x4c000 ROM dump; read-only, hash pinned')
    parser.add_argument('--layout-elf', type=Path, help='optional candidate ELF: retain EM layout functions and SHA; static evidence, not live configuration')
    parser.add_argument('--high-rate', action='store_true', help='extract pinned MCS conversion table and IOB/IMB field writers; no device access or support claim')
    parser.add_argument('--clock-only', action='store_true', help='retain only pinned coarse/fine ROM clock functions and symbols; requires --rom, no device access')
    parser.add_argument('--tx-copy-only',action='store_true',help='one original ACB EM-write path and actual ROM/ELF memcpy chain; requires --rom and --layout-elf')
    parser.add_argument('--acb-object',type=Path,help='with --tx-copy-only: retained original ACB object, checked against one pinned archive member')
    parser.add_argument('--update-only',action='store_true',help='two pinned update/dispatch members and raw initializer/counter witnesses; no device or live install claim')
    parser.add_argument('--schedule-position-only',action='store_true',help='pinned scheduler callback-counter origin/consumers; requires --rom and --layout-elf, no device access')
    parser.add_argument('--schedule-future-only',action='store_true',help='actual scheduler future tuple producer/readback/early consumer; requires --rom/--layout-elf, no device access')
    parser.add_argument('--open-map-only',action='store_true',help='pinned map deferral and native saved-message ROM helpers; requires --rom, no device access')
    parser.add_argument('--initial-map-only',action='store_true',help='pinned no-op classifier and accepted-connection constructor witnesses; requires --rom, read-only')
    parser.add_argument('--framing-only',action='store_true',help='selected pinned Host/HCI/IOB framing boundaries and ROM buffer helpers; requires --rom, no device access')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('.', '..'):
        parser.error('new directory name required')
    if args.framing_only and (not args.rom or any((args.high_rate,args.clock_only,args.tx_copy_only,args.acb_object,args.update_only,args.schedule_position_only,args.schedule_future_only,args.open_map_only,args.initial_map_only))):
        parser.error('--framing-only requires --rom and excludes other extraction modes')
    if args.schedule_future_only and (not args.rom or not args.layout_elf or any((args.high_rate,args.clock_only,args.tx_copy_only,args.update_only,args.open_map_only,args.initial_map_only,args.schedule_position_only,args.acb_object))):
        parser.error('--schedule-future-only requires --rom/--layout-elf and excludes other modes')
    if args.schedule_position_only and (not args.rom or not args.layout_elf or any((args.high_rate,args.clock_only,args.tx_copy_only,args.update_only,args.open_map_only,args.initial_map_only,args.acb_object))):
        parser.error('--schedule-position-only requires --rom/--layout-elf and excludes other modes')
    if args.initial_map_only and (not args.rom or args.layout_elf or args.high_rate or args.clock_only or args.tx_copy_only or args.update_only or args.open_map_only or args.acb_object):
        parser.error('--initial-map-only requires --rom and excludes other modes')
    if args.acb_object and not args.tx_copy_only:parser.error('--acb-object requires --tx-copy-only')
    if args.open_map_only and (not args.rom or args.layout_elf or args.high_rate or args.clock_only or args.tx_copy_only or args.update_only or args.acb_object):
        parser.error('--open-map-only requires --rom and excludes other modes')
    if args.update_only and (args.rom or args.layout_elf or args.high_rate or args.clock_only or args.tx_copy_only or args.acb_object):
        parser.error('--update-only excludes other extraction modes')
    if args.tx_copy_only and (not args.rom or not args.layout_elf or args.clock_only or args.high_rate):
        parser.error('--tx-copy-only requires --rom/--layout-elf and excludes other modes')
    if args.clock_only:
        if not args.rom or args.layout_elf or args.high_rate:
            parser.error('--clock-only requires --rom and no other extraction mode')
        rom=args.rom.read_bytes()
        if len(rom)!=0x4c000 or hashlib.sha256(rom).hexdigest()!='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db':
            raise RuntimeError('ROM size/hash changed; no clock output created')
    if hashlib.sha256(LIB.read_bytes()).hexdigest() != PIN:
        raise RuntimeError('Controller changed; re-audit before interpreting tables')
    out = ROOT/'artifacts/ws63-audio'/args.name
    if args.framing_only:
        framing_cpu_reference(args,out);return
    if args.schedule_future_only:
        schedule_future_reference(args,out);return
    if args.schedule_position_only:
        schedule_position_reference(args,out);return
    if args.initial_map_only:
        initial_map_reference(out,args.rom);return
    if args.open_map_only:
        open_map_reference(out,args.rom);return
    if args.update_only:
        update_reference(out);return
    if args.tx_copy_only:
        tx_copy_reference(args,out);return
    out.mkdir(parents=True, exist_ok=False)

    def run(tool, *argv):
        return subprocess.check_output([TOOL/('riscv32-linux-musl-'+tool), *argv])

    if args.clock_only:
        symbols=ROOT/'src/drivers/chips/ws63/rom_config/acore/acore.sym'
        text=symbols.read_text()
        for name,address in (('dts_gle_read_cur_clock','136576'),('dts_gle_read_finecntclock','1365a8')):
            if not re.search(r'^'+name+r'\s*=\s*0x'+address+r';$',text,re.M):
                raise RuntimeError('Clock symbol ABI changed')
        (out/'acore.sym').write_bytes(symbols.read_bytes())
        commands=[]
        for label,start,end in [('coarse',0x136576,0x1365a8),('fine',0x1365a8,0x1365d6)]:
            argv=['-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
                  f'--start-address={start}',f'--stop-address={end}',str(args.rom)]
            commands.append([str(TOOL/'riscv32-linux-musl-objdump'),*argv])
            (out/(label+'-clock-rom.asm')).write_bytes(run('objdump',*argv))
            (out/(label+'-clock-rom.bin')).write_bytes(rom[start-0x100000:end-0x100000])
        readout=clock_readout_contract((out/'coarse-clock-rom.asm').read_text())
        mask=clock_mask_reference(out)
        (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
        result={'scope':'pinned ROM clock ABI only; no hardware timing, fine phase interpretation or calibration',
            'repository':repository_state(),'commands':commands,
            'inputs':{str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in
                [args.rom,symbols,TOOL/'riscv32-linux-musl-objdump']},
            'outputs':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()},
            'coarse':'0x49001500 request bit31; native unbounded wait THEN a separate final read; coarse low30bits,125us units from separately verified scheduler ABI',
            'post_ready_read':readout,'request_mask_reference':mask,
            'fine':'same new request then 0x49001504 &127; direction, sub-tick convention and coherent pairing NOT established',
            'choice':'reuse bounded coarse transaction; bracket it with actual TCXO reads on a validated live owner; never use the ISR observation timestamp as event time',
            'full_acceptance':False}
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(out);return

    def obj(name,library=LIB):
        path = out/name
        path.write_bytes(run('ar', 'p', library, name))
        (out/(name+'.asm')).write_bytes(run('objdump', '-dr', path))
        (out/(name+'.data')).write_bytes(run('objdump', '-sr', path))
        return path

    def section(path, name):
        dest = out/(path.name+name+'.bin')
        subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
            '-O', 'binary', '--only-section='+name, path, dest], check=True)
        return dest.read_bytes()

    table_obj = obj('evt_task_gle_acb_fsm_tbl.c.obj')
    table = section(table_obj, '.rodata.g_gle_llcp_desc_tbl')
    if len(table) != 46*6:
        raise RuntimeError('Unexpected LLCP table size')
    descriptors = [{'opcode': f'0x{op:04x}', 'native_total_bytes': length,
                    'destination_module': module, 'flags_raw': flags}
                   for op, length, module, flags in struct.iter_unpack('<HBBH', table)]
    lm_obj = obj('lm_gle_acb_fsm_tbl.c.obj')
    lm_table = section(lm_obj, '.rodata.g_lm_gle_acb_conn_tbl')
    relocs = run('objdump', '-r', '-j', '.rodata.g_lm_gle_acb_conn_tbl', lm_obj).decode()
    targets = {int(offset, 16): target for offset, target in
               re.findall(r'^([0-9a-f]+)\s+R_RISCV_32\s+(\S+)$', relocs, re.M)}
    actions = {event: targets.get(offset+4) for offset in range(0, len(lm_table), 8)
               for event, _ in [struct.unpack_from('<II', lm_table, offset)]}
    nm = run('nm', '-A', LIB).decode()
    (out/'controller-symbols.txt').write_text(nm)
    for name in ('lm_gle_iob.c.obj', 'lm_gle_iob_fsm.c.obj', 'evt_task_gle_iob.c.obj', 'evt_task_gle_acb.c.obj',
                 'evt_task_gle_acb_isr.c.obj', 'hci_gle.c.obj', 'lm_gle_acb_srv_imb.c.obj',
                 'evt_task_gle_comm.c.obj','evt_task_gle_adv_isr.c.obj','evt_task_gle_initiate_isr.c.obj',
                 'lm_gle_acb.c.obj','lm_gle_acb_srv_map.c.obj','lm_chnl_scan_gle.c.obj',
                 'lm_gle_iob_disc.c.obj','lm_gle_iob_fsm_tbl.c.obj','evt_task_gle_acb_instant.c.obj','dm_gle.c.obj','evt_sched_ram.c.obj'):
        obj(name)
    if hashlib.sha256(HOST_LIB.read_bytes()).hexdigest()!=HOST_PIN:
        raise RuntimeError('Host changed; re-audit before interpreting command ABI')
    for name in ('gle_hci_ui.c.obj','gle_hci_cmd.c.obj','gle_manager_ui.c.obj','gle_aa_manager_ui.c.obj','gle_hci_ev.c.obj','gle_manager.c.obj'):
        obj(name,HOST_LIB)
    iob_fsm=out/'lm_gle_iob_fsm_tbl.c.obj'
    state_bytes=section(iob_fsm,'.rodata.g_lm_gle_iob_sta_tbl')
    original_states=[(state,count) for state,count,_ in struct.iter_unpack('<HHI',state_bytes)]
    assert original_states==[(74,3),(77,3),(78,1)]
    original_events={}
    for label,expected in (
        ('conn',[0x6004c,0xb0049,0xb004a]),
        ('wait_disc_tx_ack',[0xb0044,0xb0048,0x6004c]),
        ('wait_sched_stop',[0xb004b])):
        raw=section(iob_fsm,'.rodata.g_lm_gle_iob_'+label+'_tbl')
        events=[event for event,_ in struct.iter_unpack('<II',raw)]
        assert events==expected
        original_events[label]=events
    setup = run('objdump', '-dr', '-j', '.text.lm_gle_img_tnode_setup_act',
                out/'lm_gle_acb_srv_imb.c.obj').decode()
    setup_calls = sorted(set(re.findall(r'R_RISCV_CALL\s+(\S+)', setup)))
    for target in ('lm_gle_tnode_img_setup', 'lm_gle_imb_send_connect_req_evt',
                   'lm_gle_acb_create_tnode_imb_srv'):
        assert target in setup_calls
    evidence = {}
    sizes = {0x1e: 4, 0x22: 56, 0x23: 52, 0x24: 52, 0x25: 3, 0x26: 9}
    for op, payload in sizes.items():
        d = next((d for d in descriptors if d['opcode'] == f'0x{op:04x}'), None)
        evidence[f'0x{op:04x}'] = {
            'standard_v2_2_payload_bytes': payload,
            'standard_plus_native_3byte_envelope': payload+3,
            'native_descriptor': d,
            'connected_acb_action': actions.get(0x60000 | op),
            'length_matches': d is not None and d['native_total_bytes'] == payload+3,
        }
    callers = {name: [line for line in nm.splitlines()
                     if re.search(r'\sU '+name+r'$', line)]
               for name in ('lm_gle_iob_start_master', 'lm_gle_iob_start_slave')}
    # Pin facts rather than treating absence as successful feature support.
    assert evidence['0x0022']['native_descriptor']['native_total_bytes'] == 60
    assert evidence['0x0022']['connected_acb_action'] == 'lm_gle_img_tnode_setup_act'
    assert not any(callers.values())
    assert all(evidence[f'0x{op:04x}']['native_descriptor'] is None
               for op in range(0x23, 0x27))
    # Preserve the exact consumer functions used to reconstruct the startup
    # ABI. These are manually interpreted, hash-pinned offsets, not inferred
    # C structs or proof that a negotiated configuration can be installed.
    startup_functions={
        'evt_sched_ram.c.obj':('evt_sched_update_acl_param_with_instant',),
        'lm_chnl_scan_gle.c.obj':('lm_chnl_scan_get_gle_chnl_map','lm_chnl_scan_compensate_gle_chnl_map'),
        'gle_aa_manager_ui.c.obj':('gle_aa_cmd_set_public_address','gle_aa_reg_cfm_cbk','gle_aa_get_cfm_cbk_proc'),
        'gle_hci_ev.c.obj':('gle_hci_cbk',),
        'gle_manager.c.obj':('gle_hci_cmd_send_proc_cbk',),
        'gle_hci_ui.c.obj':('gle_hci_command_send','pack_hci_gle_par'),
        'gle_hci_cmd.c.obj':('gle_hci_command_check_send','gle_hci_internal_command_send','gle_hci_command_remove','gle_hci_command_clear','gle_hci_get_event_code_by_opscode'),
        'hci_gle.c.obj':('hci_gle_acb_received',),
        'gle_manager_ui.c.obj':('gle_hci_cmd_send_proc',),
        'dm_gle.c.obj':('dm_gle_hci_set_chnl_cls_act','dm_gle_host_set_chnl_to_act','dm_gle_get_host_chnl_cls_map'),
        'lm_gle_iob_disc.c.obj':('lm_gle_iob_disc_without_terminate_act','lm_gle_iob_terminate_to_act',
            'lm_gle_iob_terminate_ack_act','lm_gle_iob_event_sched_stop_act'),
        'lm_gle_iob_fsm_tbl.c.obj':('lm_gle_iob_get_sta_tbl',),
        'evt_task_gle_acb_instant.c.obj':('evt_task_gle_acb_refresh_map_instant',
            'evt_task_gle_acb_refresh_prog_instant','evt_task_gle_acb_add_instant_prog',
            'evt_task_gle_acb_instant_prog','evt_task_gle_acb_get_first_instant',
            'evt_task_gle_acb_get_pre_instant_clk'),
        'lm_gle_iob.c.obj':('lm_gle_iob_create_desc','lm_gle_iob_init_desc','lm_gle_iob_start',
                           'lm_gle_iob_save_parameter','lm_gle_iob_sed_init'),
        'lm_gle_iob_fsm.c.obj':('lm_gle_iob_fsm_create','lm_gle_iob_fsm_delete'),
        'evt_task_gle_iob.c.obj':('evt_task_gle_iob_create','evt_task_gle_iob_init',
            'evt_task_gle_iob_create_es_task','evt_task_gle_iob_update_sed',
            'evt_task_gle_iob_init_sed','evt_task_gle_iob_init_link_param','evt_task_gle_iob_set_param',
            'evt_task_gle_iob_config_enc','evt_task_gle_iob_fill_txpd',
            'evt_task_gle_iob_connection_established','evt_task_gle_iob_event_start_config_sed',
            'evt_task_gle_iob_process_rx_desc_isr','evt_task_gle_iob_destory','evt_task_gle_iob_env_deinit',
            'evt_task_gle_iob_config_tx_flush_time','evt_task_gle_iob_update_dataid',
            'evt_task_gle_iob_get_base','evt_task_gle_iob_set_basecnt','evt_task_gle_iob_update_base_and_nesn',
            'evt_task_gle_iob_rx_cbk','evt_task_gle_iob_evt_cbk','evt_task_gle_iob_recv_data_isr',
            'evt_task_gle_iob_send_iob_data','evt_task_gle_iob_prog_hci_data','evt_task_gle_iob_prog_tx',
            'evt_task_gle_iob_prog_tx_node','evt_task_gle_iob_tx_node_alloc','evt_task_gle_iob_tx_node_free',
            'evt_task_gle_iob_tx_prog_update_sed','evt_task_gle_iob_reconfig_txdesc',
            'evt_task_gle_iob_flush_and_free_txnode','evt_task_gle_iob_free_tx_prog_queue',
            'evt_task_gle_iob_free_iob_tx_queue','evt_task_gle_iob_cal_basecnt','evt_task_gle_iob_init_txpd',
            'evt_task_gle_iob_event_process_start','evt_task_gle_iob_start_cbk','evt_task_gle_iob_cancel_cbk',
            'evt_task_gle_iob_judge_flush','evt_task_gle_iob_sw_cbk'),
        'evt_task_gle_acb_isr.c.obj':('evt_task_gle_acb_save_time_info','evt_task_gle_acb_start_cbk'),
        'evt_task_gle_acb.c.obj':('evt_task_gle_acb_predict_first_syncp_time','evt_task_gle_acb_init','evt_task_gle_acb_config_aa',
            'evt_task_gle_acb_packet_fragment','evt_task_gle_acb_prog_hci_data',
            'evt_task_gle_acb_fill_txpd','evt_task_gle_acb_fill_data_header',
            'evt_task_gle_acb_prog_copy_data','evt_task_gle_acb_send_acb_data',
            'evt_task_gle_acb_refresh_clkoff_according_ts',
            'evt_task_gle_acb_destory','evt_task_gle_acb_env_deinit','evt_task_gle_acb_free_list',
            'evt_task_gle_acb_create_es_task','evt_task_gle_acb_get_duration_slot'),
        'lm_gle_acb.c.obj':('lm_gle_acb_init_desc','lm_gle_acb_sed_init'),
        'lm_gle_acb_srv_map.c.obj':('lm_gle_acb_llcp_map_to_sed_map','lm_gle_hci_rd_chnl_map_act',
            'lm_gle_acb_set_map','lm_gle_acb_map_instant_prog_cbk','lm_gle_acb_map_add_instant_prog',
            'lm_gle_create_map_srv_fsm','lm_gle_llcp_chnl_map_ind_act','lm_gle_llcp_chnl_map_ind_srv_act',
            'lm_gle_map_ind_ack_act','lm_gle_map_ind_ack_to_act','lm_gle_map_instant_cmp_no_ack_act',
            'lm_gle_map_ind_ack_instant_past_act','lm_gle_map_instant_cmp_act'),
        'evt_task_gle_comm.c.obj':('evt_task_gle_get_time','evt_task_gle_frame_type_convert',
            'evt_task_gle_phy_convert','evt_task_gle_pilot_ratio_convert',
            'evt_task_gle_generate_access_addr','evt_task_gle_generate_access_addr_msb','evt_task_gle_gfdeconv'),
        'evt_task_gle_adv_isr.c.obj':('evt_task_gle_adv_get_aux_req_offset',),
        'evt_task_gle_initiate_isr.c.obj':('evt_task_gle_initiate_get_req_intv',),
    }
    if args.high_rate:
        obj('evt_task_gle_imb.c.obj')
        startup_functions['evt_task_gle_imb.c.obj']=('evt_task_gle_imb_config_mcs','evt_task_gle_imb_init_phy_sed')
        startup_functions['evt_task_gle_comm.c.obj'] += (
            'evt_task_gle_tx_rate_convert_by_mcs','evt_task_gle_tx_polar_r_convert_by_mcs',
            'evt_task_gle_get_mcs_by_polar_and_rate')
        startup_functions['evt_task_gle_iob.c.obj'] += ('evt_task_gle_iob_check_trx_format',)
    for name,functions in startup_functions.items():
        for fn in functions:
            assembly=run('objdump','-dr','-j','.text.'+fn,out/name).decode()
            if '<'+fn+'>:' not in assembly: raise RuntimeError('Missing startup consumer: '+fn)
            (out/(fn+'.asm')).write_text(assembly)
    result = {
        'scope': 'STATIC ABI ONLY; no radio, scheduling or normal ISO pass',
        'repository': repository_state(), 'library_sha256': PIN,'host_library_sha256':HOST_PIN,
        'standard': 'T/XS10002-2025 V2.2.0 sections7.3.2.32,37..41',
        'facts_match_pinned_baseline': True, 'normal_iso_ready': False,
        'descriptors': descriptors, 'required_operations': evidence,
        'archive_external_start_callers': callers,
        'native_0x22_action_calls': setup_calls,
        'startup_consumers':startup_functions,
        'tx_buffer_contract':iob_tx_buffer_contract(*(
            (out/(fn+'.asm')).read_text() for fn in (
                'evt_task_gle_iob_fill_txpd','evt_task_gle_iob_prog_hci_data',
                'evt_task_gle_iob_tx_node_alloc','evt_task_gle_iob_prog_tx_node'))),
        'native_iob_states':original_states,'native_iob_state_events':original_events,
        'tx_findings':{
            'scope':'manual pinned ABI interpretation, not peer delivery or standard Host ISO acceptance',
            'input':'32B node: handle12, length22, EM buffer pointer28; send_iob_data appends env240 and returns acceptance',
            'programmed':'env252 list; TXPD node index4, flags6, auxiliary pointer12; auxiliary32B type2/flags3/length4/flush8/counter16/EM buffer24',
            'allocation':'original prog_hci_data allocates TXPD auxiliary per input, frees input after programming; allocation failure requeues input',
            'return':'flush_and_free_txnode and teardown pop native programmed list before tx_node_free',
            'completion':'native completion event counts released EM buffers; does not establish peer application receipt',
            'status':'TXPD8 bit7 and TXPD10 bit7 are native release indications; peer-ACK semantics not established',
            'counter':'cal_basecnt consumes extended native event counter and negotiated flush/new parameters; update_dataid writes modulo32 difference',
        },
        'counter_carry_findings':{
            'scope':'manual pinned-object interpretation, not hardware root-cause proof or ROM-wide writer enumeration',
            'formula':'max(((u64(env236)<<32|env232)<<16)+u16(env164)+1-flush,0)*packets',
            'start':'start_cbk+0x44 configures current SED; +0x4c..0x58 increments env164 with SH; +0x5c judge_flush precedes +0x68 prog_tx',
            'cancel':'cancel_cbk+0x50..0x5c increments env164 with SH; no high carry in this function',
            'distinguish_addresses':'update_base_and_nesn and init_link_param also access offset164, but relative to EM SED, not event environment',
            'unknown':'generic ROM/indirect writers not exhaustively excluded; adapter validates high/low consistency and refuses ambiguous increments',
        },
        'opportunity_findings':{
            'scope':'manual interpretation of hash-pinned object sections; NOT a capacity, retry or multiple-SDU hardware proof',
            'group_step':'create_es_task+0x68..0x6a writes env49=1; this is not env346 event count',
            'event_count':'init_link_param+0x14..0x38 derives u8((env100-10)/SED100) and writes SED98/62/91 and env346; owned adapter replaces the count after original initialization',
            'event_start':'event_start_config_sed+0x30..0x34 copies env164 to SED76; +0x48..0x58 copies env346 to SED62 low13; +0x5a..0x70 copies env353 to SED154 bits8..12',
            'packet_base':'cal_basecnt computes max(extended_group_counter+1-flush,0)*new_packets; update_dataid+0x28..0x2a reduces auxiliary counter minus base modulo32',
            'native_input':'prog_hci_data traverses programmed descriptors, then pops env240 until empty/allocation failure; aux counter env224/228 increments for each new input at+0x98..0xbe',
            'descriptor_chain':'prog_tx_node+0x1c..0x3e links the previous TXPD to the new descriptor; tx_prog_update_sed+0x36..0x54 chooses first node without TXPD10 bit7 for SED22; bit meaning is not promoted to peer ACK',
            'flush_time':'config_tx_flush_time+0x2c..0x56 divides SED62 low13 by SED98 bits8..11, multiplies by third argument+1 and SED100; later adds group/latency/role terms. Do not identify this deadline calculation with an unproven WS63 TXPLD_FLUSH bit',
            'flush_caller':'prog_hci_data+0x7e sets a2=0 before the+0x90 CALL; its loop passes zero for every input. Third argument is NOT proven to mean the SDU ordinal; div at+0x44 is signed and+0x4e truncates to8 bits',
            'counter_width':'set_basecnt+0x36..0x4e and+0x60..0x7a write two16+16+7-bit SED bases; new_packets>1 needs per-PDU39-bit exhaustion checks, not only the current single-new-packet group bound',
            'adapter_boundary':'current ws63_native_tx injects at most one queued slot per group callback and assigns cal_basecnt directly; simply looping would reuse its base counter. Live source-origin admits only 10/20ms, group=period, event_count1',
            'unknown':['RF consumption order, feedback suppression and retry behavior for event_count>1',
                       'multiple new PDU counter assignment and cipher/MIC continuity in the owned adapter',
                       'per-SDU deadlines, two-direction service opportunities and parent phase under multiple SDUs/group'],
        },
        'startup_findings':{
            'interpretation':'manual disassembly interpretation; exact functions retained; not a compiler or RF proof',
            'lm_descriptor':'create_desc allocates128 and zeros it; init_desc is ret, not an uninitialized-heap claim',
            'scheduler_duration':'init writes75 to env104/108; create_es_task multiplies each by125us',
            'interval':'init extracts cfg9..10 into env100; create_es_task uses env100',
            'subevent':'init writes env74=20,env76=40; init_sed/init_link_param consume these fixed values',
            'acquisition_window':'role1 init env88/92=1000; update_sed encodes8*125us in SED20',
            'payload_limits':'full standard SDU/PDU/period negotiation is not applied by set_param (ret)',
            'T_reference':'init predicts pair104/108/112 and sets ready103=1; ready is not actual RX proof',
            'T_observation':'save_time_info actual SED sync timestamp uses124-(SED82&1023), not125',
            'crypto':'config_enc unconditionally copies static16+8byte material to session-key/IV setters; authenticated parent inheritance absent at this consumer',
            'MIC_length':'fill_txpd adds4bytes when encrypt_is_tx_mic_en and masks with0x7ff; caller must reject overflow',
            'airtime_helper':'get_time consumes10byte fields at0/1/2/3/4/6/8; floor division and16bit truncation, not a proven IOB upper bound',
            'syncword':'IOB update_sed writes fixed FSK/PSK words; ACB config_aa derives words from PID using generate_access_addr. IOB has no direct helper relocation.',
            'create_order':'create calls init (includes SED initialization), then create_es_task before returning; post-return configuration is too late',
            'IOB_readiness':'process_rx_desc_isr calls connection_established after only status bit0 check; full0x3b3f rejection follows. Original sets env118 and narrows T SED20 before that rejection; not valid-frame proof.',
            'ACB_retirement':'destory frees TX lists and environment, clears event pointer, then returns; marking a binding dead before this is not proof that pending child terminate TX is reclaimed',
            'format_translation':'frame_type_convert/phy_convert distinguish standard and native encodings; direct field copying is unsafe',
        },
        'map_update_findings':{
            'scope':'manual interpretation of the pinned archive; no live IOB map update proof',
            'service_data':'service+36 ->24B: ACK byte0,pre4,actual8,new protocol map12..21',
            'instant_node':'parent event+244 list;28B node:opcode4,pre8,actual12,fsm16,pre_pending20,callback24',
            'allocation':'add_instant_prog allocates28; allocation failure returns without a status',
            'preinstall':'callback phase1 calls set_map before effective instant; G unacked uses union(old,new), otherwise new',
            'completion':'phase0 queues0xb0080; task later commits new map to LM95..104, so LM can lag effective instant',
            'refresh':'TX refresh updates node8/12 and wire instant13..16; service data4/8 is not refreshed',
            'late_T':'accepted late IND can copy LM map and set_map without an instant program',
            'IOB_event':'start callback saves local event info then calls event_start_config_sed before prog_tx; event info0 coarse/8 counter/10 fine',
            'IOB_clock':'env84 is initialized offset; env156 increments one group per start/cancel callback, not a verified long-run G reference',
        },
        'limitations': ['No ROM-wide function-pointer reachability proof',
            'No HCI command-group audit or timing/admission proof',
            'No negotiated peer IDs or hardware termination ACK proof'],
    }
    if args.high_rate:
        raw=section(out/'evt_task_gle_comm.c.obj','.data.g_mcs_coef')
        if raw != bytes.fromhex('04 04 08 0c 00 06 0a 0e 02 07 0b 0f 03'):
            raise RuntimeError('MCS table changed; re-audit converter instructions and callers')
        header=ROOT/'src/include/middleware/services/bts/sle/sle_factory_manager.h'
        text_header=header.read_text()
        expected_enums={'SLE_RF_PHY_4M':4,'SLE_RF_TX_RATE_8PSK':3,
                        'SLE_RF_PILOT_RATIO_16_1':3,'SLE_RF_TX_POLAR_3_4':2}
        for name,value in expected_enums.items():
            match=re.search(r'\b'+name+r'\s*=\s*(0x[0-9a-fA-F]+|[0-9]+)',text_header)
            if not match or int(match.group(1),0)!=value:
                raise RuntimeError('Native RF enum changed: '+name)
        (out/header.name).write_bytes(header.read_bytes())
        result['high_rate']={
            'scope':'pinned static evidence; NOT executable high-rate IOB support',
            'raw_mcs_table_hex':raw.hex(),
            'entries':[{'index':i,'raw':v,'tx_rate_bits':v&3,'polar_r_bits':(v>>2)&3}
                       for i,v in enumerate(raw)],
            'interpretation':'fields from converter instruction masks; index is not a verified standard MCS mapping',
            'duplicate_entries':[[0,1]],
            'mcs10_intersection':{'table_byte':raw[10],
                'tx_rate_bits':raw[10]&3,'polar_r_bits':(raw[10]>>2)&3,
                'rf_header':str(header.relative_to(ROOT)),'rf_header_sha256':hashlib.sha256(header.read_bytes()).hexdigest(),
                'checked_enums':expected_enums,
                'scope':'8PSK/3/4 field interpretation agrees for index10; other indices are NOT thereby verified'},
            'iob_writers':{
                'update_sed+0x38':'env62 low3 -> SED92 bits10:8',
                'update_sed+0x4c':'env63 low3 -> SED92 bits2:0; clears SED92 bits14:13',
                'update_sed+0xba':'env60 low2 -> SED168 bits11:10',
                'update_sed+0xce':'env61 low2 -> SED154 bits14:13'},
            'imb_comparison':{'config_mcs+0x40':'rate converter -> SED92 bits14:13',
                              'config_mcs+0x5a':'polar converter -> SED126 bits3:2'},
            'open':['standard MCS index compatibility (entries0/1 alias)',
                    'IOB initial and per-event complete field ownership/readback',
                    'polar segmentation, pilots, feedback, MIC and full airtime',
                    'parent phase/guard admission and encrypted two-board capacity'],
            'hardware_verified':False,
        }
        result['high_rate']['gfsk2_legacy']=gfsk2_legacy_contract(out)
    if args.rom:
        rom=args.rom.read_bytes();rom_pin='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db'
        if len(rom)!=0x4c000 or hashlib.sha256(rom).hexdigest()!=rom_pin:
            raise RuntimeError('ROM size/hash changed; do not interpret pinned crypto addresses')
        evidence={}
        for label,start,end in [('crypto-dispatch',0x138e8a,0x139054),('crypto-flags',0x138584,0x138758),
                                ('crypto-task-queues',0x138758,0x138e8a)]:
            assembly=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
                         f'--start-address={start}',f'--stop-address={end}',args.rom)
            name=label+'-rom.asm';(out/name).write_bytes(assembly)
            evidence[name]={'start':hex(start),'end_exclusive':hex(end),'sha256':hashlib.sha256(assembly).hexdigest()}
        result['rom_crypto']={'source':str(args.rom.resolve()),'sha256':rom_pin,'consumers':evidence,
            'interpretation':'manual pinned-ROM decoding, not live function-table or encrypted-IOB proof',
            'enable_signature':'algorithm, protection_mode, SED, tx_enable, rx_enable; dispatcher drops algorithm',
            'mode':'0 cipher+MIC;1 MIC only;2 cipher only;3 neither',
            'SED4':'bit9 TX cipher,bit8 RX cipher,bit11 TX MIC,bit10 RX MIC',
            'legacy_IOB':'enable(1,0,id,0,0) disables both TX/RX; subsequent static key/IV writes do not enable encryption',
            'open':'verify live dispatch registration, authenticated ISO key/IV binding and fresh counters before M4'}
        clock=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            '--start-address=0x136576','--stop-address=0x1365a8',args.rom)
        (out/'coarse-clock-rom.asm').write_bytes(clock)
        result['rom_clock']={'source':str(args.rom.resolve()),'sha256':rom_pin,
            'function':'dts_gle_read_cur_clock@0x136576','evidence':'coarse-clock-rom.asm',
            'evidence_sha256':hashlib.sha256(clock).hexdigest(),
            'interpretation':'MMIO0x49001500 request bit31, unbounded native busy poll, result low30bits',
            'limitation':'read-only saved-ROM ABI; no live radio-clock or publication-latency acceptance'}
        tx_buffer=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            '--start-address=0x138182','--stop-address=0x13834a',args.rom)
        (out/'tx-buffer-allocation-rom.asm').write_bytes(tx_buffer)
        result['rom_tx_buffer']={'source':str(args.rom.resolve()),'sha256':rom_pin,
            'evidence':'tx-buffer-allocation-rom.asm','evidence_sha256':hashlib.sha256(tx_buffer).hexdigest(),
            'functions':['em_tx_buff_init@0x138182','em_alloc_gle_pri_tx_buff@0x138308',
                         'em_free_gle_pri_tx_buff@0x138320'],
            'limitation':'saved-ROM allocation/layout evidence only; no cipher DMA alignment proof'}
        tx=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            '--start-address=0x1384f8','--stop-address=0x138584',args.rom)
        (out/'txpd-allocation-rom.asm').write_bytes(tx)
        result['rom_txpd']={'source':str(args.rom.resolve()),'sha256':rom_pin,
            'evidence':'txpd-allocation-rom.asm','evidence_sha256':hashlib.sha256(tx).hexdigest(),
            'interpretation':'em_alloc_txpd0x138538 pops fixed node then heap-allocates auxiliary; em_free_txpd0x1384f8 returns node and frees auxiliary',
            'limitation':'saved-ROM ABI; no steady-state runtime allocation proof'}
        msg=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            '--start-address=0x13f5c4','--stop-address=0x13f5dc',args.rom)
        (out/'fsm-message-allocation-rom.asm').write_bytes(msg)
        result['rom_message_allocation']={'address':'0x13f5c4','header_bytes':20,
            'evidence':'fsm-message-allocation-rom.asm','sha256':hashlib.sha256(msg).hexdigest(),
            'scope':'manual pinned ROM interpretation; allocation returns base+20, free subtracts20'}
    if args.layout_elf:
        functions=('em_offset_calc','__wrap_em_offset_calc',
                   'em_dynamic_config_max_em_size_16k','em_dynamic_config_max_em_size_32k')
        outputs={}
        for fn in functions:
            assembly=run('objdump','-dr','--disassemble='+fn,args.layout_elf)
            if ('<'+fn+'>:').encode() not in assembly:
                raise RuntimeError('Missing ELF layout function: '+fn)
            name=fn+'.elf.asm';(out/name).write_bytes(assembly)
            outputs[name]=hashlib.sha256(assembly).hexdigest()
        result['em_layout_elf']={'source':str(args.layout_elf.resolve()),
            'sha256':hashlib.sha256(args.layout_elf.read_bytes()).hexdigest(),'outputs':outputs,
            'scope':'function extraction only; inspect stores/callers manually; no proof of active runtime layout or DMA semantics'}
    result['outputs']={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in sorted(out.iterdir()) if p.is_file()}
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({'facts_match_pinned_baseline': True, 'normal_iso_ready': False,
                      'result': str(out/'result.json')}, indent=2))


if __name__ == '__main__':
    main()
