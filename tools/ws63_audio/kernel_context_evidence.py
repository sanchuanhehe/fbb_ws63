#!/usr/bin/env python3
"""Pinned kernel layout and exact deadline-context observations; no devices."""
import argparse
import bisect
import hashlib
import json
from pathlib import Path
import re
import subprocess
from stack_audit import functions, sections, instructions, READELF
from wake_budget_evidence import rows, _body, _sites, r1_failure_observation
from secure_pcm_evidence import _row

KERNEL_FUNCTIONS=('OsTaskEntry','LOS_CurTaskIDGet','LOS_TaskPriGet','OsSwtmrTask',
                  'OsSwtmrIdVerify','LOS_SwtmrCreate')


def literal_loads(code):
    """Selected straight-line LUI/ADDI loads only, not general dataflow proof."""
    values={};loads=set();constants=set()
    for _,op,arg in code:
        parts=arg.split(',');target=parts[0] if parts else ''
        if op=='lui' and len(parts)==2:
            values[target]=int(parts[1],0)<<12;constants.add(values[target]);continue
        if op=='addi' and len(parts)==3 and parts[1] in values:
            values[target]=(values[parts[1]]+int(parts[2],0))&0xffffffff;constants.add(values[target]);continue
        match=re.fullmatch(r'\w+,(-?\d+)\((\w+)\)',arg)
        if op=='lw' and match and match[2] in values:loads.add((values[match[2]]+int(match[1]))&0xffffffff)
        if op in ('jal','jal16','jalr','call'):
            values={k:v for k,v in values.items() if k.startswith('s')};continue
        if not op.startswith('b') and op not in ('sw','sh','sb','j','j16','ret','popret'):
            values.pop(target,None)
    return loads,constants


def image_layout(build):
    elf=build/'ws63-audio.elf'
    symbol_text=subprocess.check_output([str(READELF),'-sW',str(elf)],text=True)
    section_text=subprocess.check_output([str(READELF),'-SW',str(elf)],text=True)
    sec=sections(section_text);func=functions(symbol_text,sec)
    symbols={}
    for line in symbol_text.splitlines():
        p=line.split()
        if len(p)>=8 and p[3]=='OBJECT' and p[7] in ('g_osTaskCBArray','g_newTask','g_taskMaxNum',
                'g_percpu','g_osSwtmrCBArray','g_swtmrCBArray','g_taskCBArray'):
            if p[7] in symbols:raise ValueError('ambiguous kernel object')
            symbols[p[7]]=dict(address=int(p[1],16),size=int(p[2]))
    return dict(functions=func,sections=sec,symbols=symbols,elf_sha256=hashlib.sha256(elf.read_bytes()).hexdigest())


def linked_kernel_context(build):
    layout=image_layout(build);assembly=(build/'linked.asm').read_text();code=instructions(assembly)
    addresses=[v[0] for v in code];selected={}
    for name in KERNEL_FUNCTIONS:
        matches=[v for v in layout['functions'] if v['name']==name]
        if len(matches)!=1:raise ValueError('one actual ELF FUNC required: '+name)
        f=matches[0];body=code[bisect.bisect_left(addresses,f['address']):bisect.bisect_left(addresses,f['address']+f['size'])]
        selected[name]=dict(**f,instructions=body)
    contains=lambda name,op,args:any(o==op and re.fullmatch(args,a) for _,o,a in selected[name]['instructions'])
    symbols=layout['symbols'];expected={'g_osTaskCBArray':4,'g_newTask':4,'g_taskMaxNum':4,
        'g_percpu':48,'g_osSwtmrCBArray':4,'g_swtmrCBArray':576}
    checks={
        'actual_kernel_object_sizes':all(symbols.get(k,{}).get('size')==v for k,v in expected.items()),
        'task_backing_array_stride':symbols.get('g_taskCBArray',{}).get('size',0)>0 and symbols['g_taskCBArray']['size']%108==0,
        'task_entry_stride108':contains('OsTaskEntry','li',r'\w+,108'),
        'task_entry_offset24':contains('OsTaskEntry','lw',r'\w+,24\(s1\)'),
        'task_id_offset20':contains('LOS_CurTaskIDGet','lw',r'\w+,20\(a5\)'),
        'task_state_priority':contains('LOS_TaskPriGet','lhu',r'\w+,4\(s1\)') and contains('LOS_TaskPriGet','lhu',r'\w+,6\(s1\)'),
        'timer_ring_head_buffer':contains('OsSwtmrTask','lhu',r'\w+,16\(s1\)') and contains('OsSwtmrTask','lw',r'\w+,24\(s1\)'),
        'timer_cb_handler_argument':contains('OsSwtmrTask','lw',r'\w+,32\(s2\)') and contains('OsSwtmrTask','lw',r'\w+,28\(s2\)'),
        'timer_cb_inprocess':contains('OsSwtmrTask','lbu',r'\w+,15\(s2\)'),
        'timer_id_slot_stride36':contains('OsSwtmrIdVerify','andi',r'\w+,\w+,15') and contains('OsSwtmrIdVerify','li',r'\w+,36')}
    for function,symbol in [('OsTaskEntry','g_osTaskCBArray'),('LOS_CurTaskIDGet','g_newTask'),
            ('LOS_TaskPriGet','g_taskMaxNum')]:
        checks['literal_'+function+'_'+symbol]=symbols[symbol]['address'] in literal_loads(selected[function]['instructions'])[0]
    checks['literal_timer_percpu_base']=symbols['g_percpu']['address'] in literal_loads(selected['OsSwtmrTask']['instructions'])[1]
    timer=selected['OsSwtmrTask']['instructions']
    call=[a for a,o,v in timer if o=='jalr' and v=='a5'];head=[a for a,o,v in timer if o=='sh' and v=='a5,16(s1)']
    checks['head_advances_after_indirect_handler']=len(call)==len(head)==1 and call[0]<head[0]
    capture=_body(assembly,'ws63_kernel_context_read');expired=_body(assembly,'expired')
    checks['actual_timer_calls_reader']=len(_sites(expired,'ws63_kernel_context_read'))==1
    checks['reader_no_indirect_alloc_queue_log_or_timer_write']=not any(o=='jalr' or re.search(
        r'<[^>]*(?:alloc|printk|EventWrite|fsm_event|Swtmr(Start|Stop|Delete)|TaskPriSet)[^>]*>',v) for _,o,v in capture)
    if not all(checks.values()):raise ValueError('pinned kernel ABI witness failed: '+repr(checks))
    return dict(scope='exact selected ELF FUNC instructions/object sizes only; not portable ABI, callback duration or full CFG proof',
        version=1,checks=checks,selected=selected,symbols=symbols,elf_sha256=layout['elf_sha256'],full_acceptance=False)


def symbolize(layout,address):
    matches=[dict(name=f['name'],offset=address-f['address']) for f in layout['functions'] if f['address']<=address<f['address']+f['size']]
    executable=any('X' in s['flags'] and s['address']<=address<s['address']+s['size'] for s in layout['sections'])
    return dict(address=address,executable_in_exact_elf=executable,symbols=matches,
        scope='address/symbol only; no runtime duration or cause inferred')


def kernel_context_observation(data,layout):
    result=[];errors=[];checks={}
    try:
        fields='version slot generation fire_token flags tid priority entry state head tail free cb handler interval expiry in_process timer_id begin_us end_us irq'
        records=rows(data,'R1_KERNEL_CONTEXT',fields)
        scope=_row(data,'R1_FAILURE_SCOPE','version parent generation samples capacity saturated invalid irq','PCM')
        timers=rows(data,'R1_FAILURE_TIMER','slot result generation token active armed fault due_us armed_us fire_generation fire_token fire_due_us fire_us irq')
        relay=rows(data,'R1_RELAY_TIMER','slot generation token fire_token fire_tid fire_priority fire_irq notify_begin_us notify_return_us irq')
        checks['exact_frozen_record_set']=bool(scope and scope['version']==1 and scope['capacity']==4 and
            scope['saturated']==scope['invalid']==scope['irq']==0 and 0<=scope['samples']<=4 and
            len(records)==len(timers)==len(relay)==scope['samples'] and [v['slot'] for v in records]==list(range(len(records))))
        if not checks['exact_frozen_record_set']:raise ValueError('missing/duplicate context or timer records')
        legacy=r1_failure_observation(data,scope['parent'],scope['generation'])
        checks['legacy_failure_owner_and_accounting']=legacy['observation_pass']
        swt=[f for f in layout['functions'] if f['name']=='OsSwtmrTask']
        if len(swt)!=1:raise ValueError('exact SWT entry required')
        for k,t,n in zip(records,timers,relay):
            if (k['version']!=1 or k['irq'] or k['slot']!=t['slot'] or k['slot']!=n['slot'] or
                k['generation']!=t['fire_generation'] or k['fire_token']!=t['fire_token'] or
                k['tid']!=n['fire_tid'] or k['priority']!=n['fire_priority'] or
                k['flags'] not in (0,1,3,7,15,31) or
                any(not 0<=k[f]<2**32 for f in fields.split() if not f.endswith('_us'))):
                raise ValueError('wrong firing owner/flags/bounds')
            if t['fire_token']:
                if not t['fire_us']<=k['begin_us']<=k['end_us']<=n['notify_begin_us']<=n['notify_return_us']:
                    raise ValueError('capture not bracketed by actual fire/notify')
            elif any(k[f] for f in fields.split() if f not in ('version','slot','irq')):
                raise ValueError('context without accepted firing')
            flags=k['flags'];sample=dict(record=k,capture_us=k['end_us']-k['begin_us'],
                task=symbolize(layout,k['entry']) if flags&1 else None,handler=None,
                matches_rx_due=next((v['exact_due_firing_observed'] for v in legacy.get('samples',[]) if v['slot']==k['slot']),None))
            if flags&2 and k['entry']!=swt[0]['address']:raise ValueError('false software timer task')
            if flags&4 and (k['head']>=16 or k['tail']>=16 or k['free']>=16):raise ValueError('invalid nonempty timer ring')
            if flags&8:
                pool=layout['symbols']['g_swtmrCBArray']['address'];delta=k['cb']-pool
                if not 0<=delta<576 or delta%36 or k['in_process']==0 or k['timer_id']&15!=delta//36:
                    raise ValueError('wrong static CB pool/index/ID')
            if flags&16:
                if not k['handler'] or k['handler']&1:raise ValueError('invalid handler address')
                sample['handler']=symbolize(layout,k['handler'])
                # An address outside known executable ELF is kept unresolved,
                # including ROM callbacks; never manufacture a symbol or proof.
            result.append(sample)
        checks['actual_firing_identity_and_capture']=True
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='exact-firing task and optional timer-head metadata; head can be before/after callback, no duration/causality proof',
        observation_pass=all(checks.values()) and bool(checks) and not errors,checks=checks,samples=result,errors=errors,
        failure_exercised=bool(result),handler_observed=any(v['handler'] is not None for v in result),full_acceptance=False)


def main():
    from secure_pcm_evidence import campaign_child_epoch
    from pcm_profile import campaign_profile
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);a=p.parse_args()
    try:
        campaign=a.run/'campaign.json';d=json.loads(campaign.read_text());campaign_profile(d['expected_boards']);boards={}
        for serial,b in d['expected_boards'].items():
            if b.get('pcm_kernel_context_version')!=1:raise ValueError('explicit pinned kernel builds required')
            build=Path(b['build'])
            if hashlib.sha256((build/'ws63-audio-sign.bin').read_bytes()).hexdigest()!=b['image_sha256']:
                raise ValueError('firmware identity mismatch')
            layout=image_layout(build);linked_kernel_context(build)
            data,provenance=campaign_child_epoch(a.run/(serial+'.uart.bin'),campaign,b['node']-1)
            boards[serial]=dict(kernel_context_observation(data,layout),provenance=provenance,elf_sha256=layout['elf_sha256'])
        result=dict(boards=boards,campaign_sha256=hashlib.sha256(campaign.read_bytes()).hexdigest(),
            tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            observation_pass=all(v['observation_pass'] for v in boards.values()),full_acceptance=False)
    except (OSError,ValueError,KeyError,TypeError) as error:result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
