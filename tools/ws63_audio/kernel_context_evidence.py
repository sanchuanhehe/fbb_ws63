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
from wake_budget_evidence import rows, _body, _sites, _reachable, r1_failure_observation
from secure_pcm_evidence import _row

KERNEL_FUNCTIONS=('OsTaskEntry','LOS_CurTaskIDGet','LOS_TaskPriGet','OsSwtmrTask',
                  'OsSwtmrIdVerify','LOS_SwtmrCreate')
IRQ_COST_CHECKS=frozenset(('actual_provider_empty_weak same_kernel_input_mapped linked_cost_hooks_strong '
    'original_handler_bracket dispatcher_preserves_hook_arguments hooks_read_actual_tcxo '
    'no_hook_indirect_alloc_log_queue_or_priority_calls timed_owner_arms_and_ends task_slot_object4 '
    'kernel_switch_reads_slot task_registration_writes_same_slot cost_begin_end_use_registry task_hook_reads_actual_clock').split())
REJECTED_COST_CHECKS=frozenset(('task_reader_objects actual_task_stride108 actual_task_entry_stride '
    'actual_task_entry_offset actual_task_id_offset actual_task_info_stride actual_task_state_priority '
    'switch_reads_task_identity bounded_task_reader_no_indirect_alloc_log_queue_or_priority_calls '
    'task_reader_literal_g_osTaskCBArray task_info_literal_g_osTaskCBArray '
    'task_reader_literal_g_taskMaxNum task_info_literal_g_taskMaxNum').split())


def irq_cost_compiled_valid(proof,rejected_version=0):
    """Exact selected check set; extra checks require explicit paired metadata."""
    if type(rejected_version) is not int or rejected_version not in (0,1) or not isinstance(proof,dict):return False
    revision=proof.get('rejected_cost_version',0)
    expected=IRQ_COST_CHECKS|(REJECTED_COST_CHECKS if rejected_version else frozenset())
    return (type(proof.get('version')) is int and proof['version']==1 and type(revision) is int and revision==rejected_version and
        type(proof.get('checks')) is dict and set(proof['checks'])==expected and all(v is True for v in proof['checks'].values()))


def literal_loads(code,memory_ops=('lw',)):
    """Selected straight-line LUI/ADDI loads only, not general dataflow proof."""
    values={};loads=set();constants=set()
    for _,op,arg in code:
        parts=arg.split(',');target=parts[0] if parts else ''
        if op=='lui' and len(parts)==2:
            values[target]=int(parts[1],0)<<12;constants.add(values[target]);continue
        if op=='addi' and len(parts)==3 and parts[1] in values:
            values[target]=(values[parts[1]]+int(parts[2],0))&0xffffffff;constants.add(values[target]);continue
        match=re.fullmatch(r'\w+,(-?\d+)\((\w+)\)',arg)
        if op in memory_ops and match and match[2] in values:loads.add((values[match[2]]+int(match[1]))&0xffffffff)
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
                'g_percpu','g_osSwtmrCBArray','g_swtmrCBArray','g_taskCBArray','g_pfnUsrTskSwitchHook'):
            if p[7] in symbols:raise ValueError('ambiguous kernel object')
            symbols[p[7]]=dict(address=int(p[1],16),size=int(p[2]))
    return dict(functions=func,sections=sec,symbols=symbols,elf_sha256=hashlib.sha256(elf.read_bytes()).hexdigest())


def selected_functions(layout,assembly,names):
    code=instructions(assembly)
    addresses=[v[0] for v in code];selected={}
    for name in names:
        matches=[v for v in layout['functions'] if v['name']==name]
        if len(matches)!=1:raise ValueError('one actual ELF FUNC required: '+name)
        f=matches[0];body=code[bisect.bisect_left(addresses,f['address']):bisect.bisect_left(addresses,f['address']+f['size'])]
        selected[name]=dict(**f,instructions=body)
    return selected


def irq_provider_empty(symbols,assembly):
    """Exact pinned weak defaults, not a generic empty-function recognizer."""
    expected=[('addi','sp,sp,-16'),('sw','s0,12(sp)'),('addi','s0,sp,16'),
              ('lw','s0,12(sp)'),('addi','sp,sp,16'),('ret','')]
    proof={}
    for name in ('OsIntConsumeTimeEnter','OsIntConsumeTimeExit'):
        rows=[line.split() for line in symbols.splitlines() if line.split() and line.split()[-1]==name]
        if len(rows)!=1 or rows[0][3:5]!=['FUNC','WEAK'] or int(rows[0][2])!=12:
            raise ValueError('pinned empty weak IRQ provider required: '+name)
        code=_body(assembly,name)
        if [(op,arg.strip()) for _,op,arg in code]!=expected:raise ValueError('nonempty/unrecognized IRQ default: '+name)
        proof[name]=code
    return proof


def audit_irq_cost(build,*,rejected=False):
    """Copied actual kernel input plus selected linked dispatch/cost call edges."""
    if type(rejected) is not bool:raise ValueError('typed rejected-cost selection required')
    out=build/'irq-hook-input';out.mkdir(exist_ok=True)
    member=out/'los_hwi.c.obj';record=out/'provider.json'
    if not member.exists():
        root=Path(__file__).resolve().parents[2]
        archive=root/'src/output/ws63/acore/ws63-liteos-app/liteos/libs/libbase.a'
        member.write_bytes(subprocess.check_output([str(READELF.with_name('riscv32-linux-musl-ar')),'p',str(archive),'los_hwi.c.obj']))
        record.write_text(json.dumps(dict(archive=str(archive.relative_to(root)),archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
            member_sha256=hashlib.sha256(member.read_bytes()).hexdigest()),indent=2)+'\n')
    metadata=json.loads(record.read_text())
    if hashlib.sha256(member.read_bytes()).hexdigest()!=metadata['member_sha256']:raise ValueError('changed copied IRQ provider')
    syms=subprocess.check_output([str(READELF),'-sW',str(member)],text=True)
    asm=subprocess.check_output([str(READELF.with_name('riscv32-linux-musl-objdump')),'-drwC',str(member)],text=True)
    (out/'symbols.txt').write_text(syms);(out/'disassembly.txt').write_text(asm)
    original=irq_provider_empty(syms,asm)
    layout=image_layout(build);assembly=(build/'linked.asm').read_text()
    names=('OsIntHandle','OsIntConsumeTimeEnter','OsIntConsumeTimeExit',
        'ws63_irq_cost_begin','ws63_irq_cost_end','ws63_service_timing_submit','irq_cost_switched','OsTaskSwitchCheck','LOS_TaskSwitchHookReg')
    finalizers=tuple(x['name'] for x in layout['functions'] if
        re.fullmatch(r'finish_cost(?:\.(?:constprop|isra)\.\d+)?',x['name']))
    selected=selected_functions(layout,assembly,names+finalizers+(
        ('ws63_kernel_task_read','OsTaskEntry','LOS_CurTaskIDGet','LOS_TaskInfoGet') if rejected else ()))
    def sites(code,name):
        return [a for a,op,arg in code if op in ('jal','jal16','j','j16','call','tail','jalr') and
                re.search(r'<'+re.escape(name)+r'>$',arg)]
    body=lambda n:selected[n]['instructions']
    registry='LOS_TaskSwitchHookReg'
    end=body('ws63_irq_cost_end')
    linked_close=bool(sites(end,registry)) or any(
        len(sites(end,n))==1 and bool(sites(body(n),registry)) for n in finalizers)
    dispatch=body('OsIntHandle');before=sites(dispatch,'OsIntConsumeTimeEnter');after=sites(dispatch,'OsIntConsumeTimeExit')
    handlers=[a for a,op,arg in dispatch if op=='jalr' and '<' not in arg and len(before)==len(after)==1 and
        _reachable(dispatch,before[0],a,set(after)) and _reachable(dispatch,a,after[0],set(before))]
    names=('OsIntConsumeTimeEnter','OsIntConsumeTimeExit')
    nm=(build/'symbols.txt').read_text()
    checks=dict(actual_provider_empty_weak=bool(original),
        same_kernel_input_mapped='liteos/libs/libbase.a(los_hwi.c.obj)' in (build/'ws63-audio.map').read_text(),
        linked_cost_hooks_strong=all(len(re.findall(r'^\s*[0-9a-f]+\s+[0-9a-f]+ T '+n+r'$',nm,re.M))==1 for n in names),
        original_handler_bracket=len(before)==len(after)==1 and len(handlers)==2,
        dispatcher_preserves_hook_arguments=all(any(op=='lw' and arg=='a1,0(s2)' for _,op,arg in dispatch[max(0,next(i for i,v in enumerate(dispatch) if v[0]==a)-4):next(i for i,v in enumerate(dispatch) if v[0]==a)]) for a in before+after),
        hooks_read_actual_tcxo=all(sites(body(n),'uapi_tcxo_get_us') for n in names),
        no_hook_indirect_alloc_log_queue_or_priority_calls=all(not any((op=='jalr' and '<' not in arg) or re.search(r'<[^>]*(?:printk|alloc|fsm_event|EventWrite|TaskPriSet|timer_(?:start|stop|create))[^>]*>',arg) for _,op,arg in body(n)) for n in names),
        task_slot_object4=layout['symbols'].get('g_pfnUsrTskSwitchHook',{}).get('size')==4,
        kernel_switch_reads_slot=layout['symbols'].get('g_pfnUsrTskSwitchHook',{}).get('address') in literal_loads(body('OsTaskSwitchCheck'))[0],
        task_registration_writes_same_slot=layout['symbols'].get('g_pfnUsrTskSwitchHook',{}).get('address') in literal_loads(body('LOS_TaskSwitchHookReg'),('sw',))[0],
        cost_begin_end_use_registry=bool(sites(body('ws63_irq_cost_begin'),registry)) and linked_close,
        task_hook_reads_actual_clock=bool(sites(body('irq_cost_switched'),'uapi_tcxo_get_us')),
        timed_owner_arms_and_ends=bool(sites(body('ws63_service_timing_submit'),'ws63_irq_cost_begin')) and bool(sites(body('ws63_service_timing_submit'),'ws63_irq_cost_end')))
    if rejected:
        symbols=layout['symbols']
        contains=lambda name,op,args:any(o==op and re.fullmatch(args,a) for _,o,a in body(name))
        checks.update(
            task_reader_objects=all(symbols.get(k,{}).get('size')==4 for k in ('g_osTaskCBArray','g_taskMaxNum')),
            actual_task_stride108=symbols.get('g_taskCBArray',{}).get('size',0)>0 and symbols['g_taskCBArray']['size']%108==0,
            actual_task_entry_stride=contains('OsTaskEntry','li',r'\w+,108'),
            actual_task_entry_offset=contains('OsTaskEntry','lw',r'\w+,24\(s1\)'),
            actual_task_id_offset=contains('LOS_CurTaskIDGet','lw',r'\w+,20\(a5\)'),
            actual_task_info_stride=contains('LOS_TaskInfoGet','li',r'\w+,108'),
            actual_task_state_priority=contains('LOS_TaskInfoGet','lhu',r'\w+,4\(s2\)') and contains('LOS_TaskInfoGet','lhu',r'\w+,6\(s2\)'),
            switch_reads_task_identity=bool(sites(body('irq_cost_switched'),'ws63_kernel_task_read')),
            bounded_task_reader_no_indirect_alloc_log_queue_or_priority_calls=not any((op=='jalr' and '<' not in arg) or re.search(
                r'<[^>]*(?:printk|alloc|fsm_event|EventWrite|TaskPriSet|timer_(?:start|stop|create))[^>]*>',arg)
                for _,op,arg in body('ws63_kernel_task_read')))
        for symbol in ('g_osTaskCBArray','g_taskMaxNum'):
            checks['task_reader_literal_'+symbol]=symbols[symbol]['address'] in literal_loads(body('ws63_kernel_task_read'))[0]
            checks['task_info_literal_'+symbol]=symbols[symbol]['address'] in literal_loads(body('LOS_TaskInfoGet'))[0]
    if not irq_cost_compiled_valid(dict(version=1,rejected_cost_version=int(rejected),checks=checks),int(rejected)):
        raise ValueError('actual IRQ cost hook contract failed: '+repr(checks))
    return dict(version=1,scope=audit_irq_cost.__doc__,checks=checks,provider=metadata,original=original,selected=selected,
        handler_sites=handlers,rejected_cost_version=int(rejected),full_acceptance=False,CPU_bound=False)


def linked_kernel_context(build):
    layout=image_layout(build);assembly=(build/'linked.asm').read_text()
    selected=selected_functions(layout,assembly,KERNEL_FUNCTIONS)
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


def linked_schedule_trace(build):
    layout=image_layout(build);assembly=(build/'linked.asm').read_text()
    selected=selected_functions(layout,assembly,('OsTaskSwitchCheck','LOS_TaskSwitchHookReg',
        'ws63_schedule_switched','ws63_schedule_trace_begin','ws63_schedule_trace_end','ws63_schedule_trace_freeze',
        'ws63_schedule_trace_frozen','ws63_kernel_task_read','schedule_report'))
    body=lambda n:selected[n]['instructions']
    hook=layout['symbols'].get('g_pfnUsrTskSwitchHook',{})
    edge=lambda n,t:bool(_sites(body(n),t))
    checks=dict(hook_object4=hook.get('size')==4,
        actual_hook_global_load=hook.get('address') in literal_loads(body('OsTaskSwitchCheck'))[0],
        actual_hook_registration_store=hook.get('address') in literal_loads(body('LOS_TaskSwitchHookReg'),('sw',))[0],
        two_task_identity_reads=len(_sites(body('ws63_schedule_switched'),'ws63_kernel_task_read'))==2,
        two_hook_clock_reads=len(_sites(body('ws63_schedule_switched'),'uapi_tcxo_get_us'))==2,
        begin_and_end_use_kernel_registration=edge('ws63_schedule_trace_begin','LOS_TaskSwitchHookReg') and edge('ws63_schedule_trace_end','LOS_TaskSwitchHookReg'),
        native_configure_installs=bool(_sites(_body(assembly,'ws63_native_work_configure'),'ws63_schedule_trace_begin')),
        native_stop_unregisters=bool(_sites(_body(assembly,'ws63_native_work_stop'),'ws63_schedule_trace_end')),
        actual_failure_freezes=bool(_sites(_body(assembly,'receive_failures'),'ws63_schedule_trace_freeze')),
        quiet_report_reads_frozen=edge('schedule_report','ws63_schedule_trace_frozen') and edge('schedule_report','ws63_schedule_trace_end'),
        no_hook_alloc_queue_app_or_priority_calls=not any(op in ('jalr','jr') and arg not in ('ra','zero,0(ra)') or re.search(
            r'<[^>]*(?:printk|alloc|fsm_event|EventWrite|TaskPriSet|timer_(?:start|stop|create))[^>]*>',arg)
            for _,op,arg in body('ws63_schedule_switched')))
    ids=body('OsTaskSwitchCheck')
    checks['two_u32_task_ids_at_hook']=all(any(op==o and arg==a for _,op,arg in ids) for o,a in
        [('mv','s2,a0'),('mv','s1,a1'),('lw','a0,20(s2)'),('lw','a1,20(s1)'),('jr','t1')])
    if not all(checks.values()):raise ValueError('schedule ABI/call witness failed: '+repr(checks))
    return dict(scope='selected exact ELF kernel-hook/observer call sites; model validates slot ownership, not whole CFG or timing',
        checks=checks,selected=selected,elf_sha256=layout['elf_sha256'],full_acceptance=False)


def symbolize(layout,address):
    matches=[dict(name=f['name'],offset=address-f['address']) for f in layout['functions'] if f['address']<=address<f['address']+f['size']]
    executable=any('X' in s['flags'] and s['address']<=address<s['address']+s['size'] for s in layout['sections'])
    return dict(address=address,executable_in_exact_elf=executable,symbols=matches,
        scope='address/symbol only; no runtime duration or cause inferred')


def kernel_context_observation(data,layout,late_complete=False):
    result=[];errors=[];checks={}
    try:
        if type(late_complete) is not bool:raise ValueError('explicit late policy mode required')
        fields='version slot generation fire_token flags tid priority entry state head tail free cb handler interval expiry in_process timer_id begin_us end_us irq'
        records=rows(data,'R1_KERNEL_CONTEXT',fields)
        scope=_row(data,'R1_FAILURE_SCOPE','version parent generation samples capacity saturated invalid irq','PCM')
        timers=rows(data,'R1_FAILURE_TIMER','slot result generation token active armed fault due_us armed_us fire_generation fire_token fire_due_us fire_us irq')
        relay=rows(data,'R1_RELAY_TIMER','slot generation token fire_token fire_tid fire_priority fire_irq notify_begin_us notify_return_us irq')
        checks['exact_frozen_record_set']=bool(scope and scope['version']==(2 if late_complete else 1) and scope['capacity']==4 and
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


def schedule_observation(data,layout):
    """Time BETWEEN pre-switch stamps includes IRQ/context overhead, not CPU time."""
    checks={};errors=[];samples=[];scope=None
    try:
        scope=_row(data,'SCHEDULE_SCOPE','version result end installed active calls seen invalid clock_errors reentered saturated installations removals lost snapshots omitted begin_result end_result max_hook_us max_capture_us capacity irq','PCM')
        failure=_row(data,'R1_FAILURE_SCOPE','version parent generation samples capacity irq','PCM')
        relay=_row(data,'RELAY_SCOPE','host_tid relay_tid host_priority relay_priority irq','PCM')
        checks['empty_slot_observer_retired']=bool(scope and scope['version']==1 and scope['capacity']==16 and
            scope['result']==scope['end']==scope['installed']==scope['active']==scope['invalid']==scope['clock_errors']==
            scope['reentered']==scope['saturated']==scope['lost']==scope['omitted']==scope['begin_result']==scope['end_result']==scope['irq']==0 and
            scope['calls']==scope['seen']>0 and scope['installations']==scope['removals']==1 and
            all(0<=v<(2**64 if k in ('max_hook_us','max_capture_us') else 2**32) for k,v in scope.items() if type(v) is int))
        if not failure or not relay:raise ValueError('owned failure/relay scope required')
        legacy=r1_failure_observation(data,failure['parent'],failure['generation'])
        checks['legacy_failure_owner_and_accounting']=legacy['observation_pass']
        raw=rows(data,'R1_FAILURE_SAMPLE','slot parent generation epoch ordinal kind group due_us deadline_us observed_us length status irq')
        refs=rows(data,'R1_SCHEDULE','slot result handle parent generation epoch ordinal irq')
        frozen=rows(data,'SCHEDULE_FROZEN','handle parent generation epoch ordinal installation seen count active due_us observed_us begin_us end_us irq')
        events=rows(data,'SCHEDULE_SWITCH','handle index sequence observed_us old new old_priority new_priority old_entry new_entry flags irq')
        checks['unique_frozen_set']=bool(scope and scope['snapshots']==len(refs)==len(frozen)==len(raw)==failure['samples'] and
            [v['slot'] for v in refs]==list(range(len(raw))) and
            [v['handle'] for v in frozen]==[v['handle'] for v in refs]==list(range(1,len(refs)+1)) and
            len(events)==sum(v['count'] for v in frozen))
        if not checks['unique_frozen_set']:raise ValueError('missing/duplicate/unordered frozen trace')
        maximum=0
        for ref,f,r in zip(refs,frozen,raw):
            if (ref['result'] or ref['irq'] or f['irq'] or f['active']!=1 or f['installation']!=1 or
                any(ref[k]!=f[k] or ref[k]!=r[k] for k in ('parent','generation','epoch','ordinal')) or
                f['parent']!=failure['parent'] or f['generation']!=failure['generation'] or
                not 0<f['due_us']==r['due_us']<=f['observed_us']==r['observed_us']<=f['begin_us']<=f['end_us']<2**64 or
                not 0<f['seen']<=scope['seen'] or f['count']!=min(16,f['seen'])):
                raise ValueError('wrong trace lifetime/target/capture')
            maximum=max(maximum,f['end_us']-f['begin_us'])
            selected=[v for v in events if v['handle']==ref['handle']]
            if ([v['index'] for v in selected]!=list(range(f['count'])) or
                [v['sequence'] for v in selected]!=list(range(f['seen']-f['count']+1,f['seen']+1))):
                raise ValueError('lost/duplicate/reordered switch sequence')
            for index,e in enumerate(selected):
                if (e['irq'] or e['flags'] not in (1,2,3) or not 0<=e['old']<128 or not 0<=e['new']<128 or
                    e['old']==e['new'] or not 0<e['observed_us']<=f['begin_us']):
                    raise ValueError('invalid task/switch stamp')
                for name,bit in [('old',1),('new',2)]:
                    if e['flags']&bit:
                        if not 0<=e[name+'_priority']<=31 or not 0<=e[name+'_entry']<2**32:raise ValueError('invalid task identity')
                    elif e[name+'_priority']!=255 or e[name+'_entry']:
                        raise ValueError('unknown identity fabricated')
                if index and (selected[index-1]['new']!=e['old'] or selected[index-1]['observed_us']>e['observed_us']):
                    raise ValueError('noncontiguous selected task chain/clock')
            due=r['due_us'];observed=r['observed_us'];intervals=[]
            for i,e in enumerate(selected):
                next_stamp=selected[i+1]['observed_us'] if i+1<len(selected) else f['begin_us']
                start=max(due,e['observed_us']);end=min(observed,next_stamp)
                if end>start:
                    intervals.append(dict(start_us=start,end_us=end,between_stamps_us=end-start,
                        selected_tid=e['new'],selected_priority=e['new_priority'],
                        selected_entry=symbolize(layout,e['new_entry']) if e['flags']&2 else None,
                        host=e['new']==relay['host_tid'],relay=e['new']==relay['relay_tid']))
            covered=bool(selected and selected[0]['observed_us']<=due)
            total=sum(v['between_stamps_us'] for v in intervals)
            if covered and total!=observed-due:raise ValueError('incomplete claimed target partition')
            samples.append(dict(slot=r['slot'],handle=ref['handle'],group=r['group'],kind=r['kind'],
                capture_us=f['end_us']-f['begin_us'],window_covered=covered,unobserved_prefix_us=max(0,selected[0]['observed_us']-due),
                intervals=intervals,records=selected))
        checks['capture_cost_accounting']=bool(scope and scope['max_capture_us']==maximum)
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='selected task intervals between pre-switch hook stamps INCLUDE IRQ/context overhead; not task CPU/callback/causality or response bound',
        observation_pass=all(checks.values()) and bool(checks) and not errors,checks=checks,record=scope,samples=samples,
        errors=errors,failure_exercised=bool(samples),physical_bound_verified=False,full_acceptance=False)


def _selected_phase(events,until,begin,end,layout):
    """Only validated pre-switch records; no extrapolation before the ring."""
    if not 0<begin<=end<=until:return dict(association='UNKNOWN',reason='unordered/unavailable local bracket',intervals=[])
    intervals=[]
    for i,event in enumerate(events):
        next_stamp=events[i+1]['observed_us'] if i+1<len(events) else until
        lo=max(begin,event['observed_us']);hi=min(end,next_stamp)
        if hi>lo:
            intervals.append(dict(begin_us=lo,end_us=hi,between_stamps_us=hi-lo,
                selected_tid=event['new'],selected_priority=event['new_priority'],
                selected_entry=symbolize(layout,event['new_entry']) if event['flags']&2 else None))
    measured=sum(v['between_stamps_us'] for v in intervals)
    if measured>end-begin:raise ValueError('overlapping selected intervals')
    missing=end-begin-measured
    return dict(association='FULL' if not missing else 'PARTIAL' if measured else 'UNKNOWN',
        reason='pre-switch selection includes IRQ/context/observer cost; never pure CPU or wake cause',
        begin_us=begin,end_us=end,elapsed_us=end-begin,covered_us=measured,unobserved_us=missing,intervals=intervals)


def relay_schedule_observation(data,layout,schedule):
    """Join validated local phase brackets to the SAME frozen failure ring.

    Named windows overlap; do not sum them into a latency budget. A wait-return
    stamp is inside wait() before IRQ restore, not its actual caller return.
    """
    from relay_budget_evidence import relay_budget_observation
    scope=_row(data,'R1_FAILURE_SCOPE','version parent generation samples irq','PCM')
    checks=dict(schedule=schedule.get('observation_pass') is True,owners=False,records=False)
    samples=[];errors=[]
    try:
        if not scope:raise ValueError('owned R1 scope required')
        failure=r1_failure_observation(data,scope['parent'],scope['generation'])
        relay=relay_budget_observation(data,scope['parent'],scope['generation'])
        checks['owners']=failure['observation_pass'] and relay['observation_pass']
        if not checks['owners'] or not checks['schedule']:raise ValueError('unverified R1/relay/schedule input')
        fs=failure['records']['failures'];hs=failure['records']['hosts'];ts=failure['records']['timers']
        rh=relay['records']['hosts'];rt=relay['records']['timers'];ss=schedule['samples']
        frozen=rows(data,'SCHEDULE_FROZEN','handle parent generation epoch ordinal installation seen count active due_us observed_us begin_us end_us irq')
        if not len(fs)==len(hs)==len(ts)==len(rh)==len(rt)==len(ss)==len(frozen)==scope['samples']:
            raise ValueError('phase/ring set mismatch')
        for f,h,t,w,n,sw,fr in zip(fs,hs,ts,rh,rt,ss,frozen):
            if not (f['slot']==h['slot']==t['slot']==w['slot']==n['slot']==sw['slot'] and
                sw['group']==f['group'] and fr['handle']==sw['handle'] and
                all(fr[k]==f[k] for k in ('parent','generation','epoch','ordinal')) and
                h['post']==w['post'] and fr['due_us']==f['due_us'] and fr['observed_us']==f['observed_us']):
                raise ValueError('wrong phase/ring owner or post')
            exact=bool(t['result']==0 and t['generation']==t['fire_generation']==f['generation']==n['generation'] and
                t['token']==t['fire_token']==n['token']==n['fire_token'] and t['token']>0 and
                t['due_us']==t['fire_due_us']==f['due_us'] and t['fire_us']>=f['due_us'])
            running=h['result']==0 and h['running']==1 and h['post']>0
            def partition(begin,end,qualified):
                return _selected_phase(sw['records'],fr['begin_us'],begin,end,layout) if qualified else dict(
                    association='UNKNOWN',reason='no exact timer/current post or ordered wait bracket; no nearest-time substitution',intervals=[])
            queued=running and 0<h['enqueue_begin_us']<=h['host_enter_us']<=f['observed_us']
            waited=queued and w['wait_sequence']>0 and 0<w['wait_begin_us']<=w['wait_return_us']<=h['enqueue_begin_us']
            notify=exact and 0<t['fire_us']<=n['notify_begin_us']<=n['notify_return_us']<=f['observed_us']
            same_wait=waited and notify and w['wait_begin_us']<=t['fire_us']<=n['notify_return_us']<=w['wait_return_us']
            windows=dict(
                target_to_fire=partition(f['due_us'],t['fire_us'],exact),
                fire_to_enqueue=partition(t['fire_us'],h['enqueue_begin_us'],exact and queued),
                fire_to_notify_return=partition(t['fire_us'],n['notify_return_us'],notify),
                notify_return_to_wait_sample=partition(n['notify_return_us'],w['wait_return_us'],same_wait),
                wait_sample_to_enqueue=partition(w['wait_return_us'],h['enqueue_begin_us'],waited),
                enqueue_to_host=partition(h['enqueue_begin_us'],h['host_enter_us'],queued),
                host_to_failure=partition(h['host_enter_us'],f['observed_us'],running))
            samples.append(dict(slot=f['slot'],group=f['group'],post=h['post'],exact_due_firing=exact,
                wait_result=w['wait_result'],wait_sequence=w['wait_sequence'],phases=windows,
                overlapping_windows_not_additive=True,wake_causality_proven=False,pure_cpu=False))
        checks['records']=True
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(version=1,scope='same frozen ring/local TCXO phase intersections, including IRQ/context/observer cost; wait stamp precedes actual API return',
        checks=checks,samples=samples,errors=errors,observation_pass=all(checks.values()) and not errors,
        failure_exercised=bool(samples),physical_bound_verified=False,full_acceptance=False)


def _constant_call_argument(code,callee,register,value):
    """Selected actual FUNC CFG: a dominating LI and no intervening clobber.

    Deliberately reject outlines, unknown dataflow and calls between load/use.
    This witness is not a general RISC-V symbolic interpreter or timing proof.
    """
    calls=_sites(code,callee)
    if len(calls)!=1 or not code or len({a for a,_,_ in code})!=len(code):return False
    call=calls[0];entry=code[0][0]
    for load,op,arg in code:
        if op!='li' or arg!=register+','+str(value):continue
        if not _reachable(code,entry,load,set()) or not _reachable(code,load,call,set()) or _reachable(code,entry,call,{load}):continue
        path=[(a,o,v) for a,o,v in code if a not in (load,call) and
            _reachable(code,load,a,{call}) and _reachable(code,a,call,set())]
        if not any(o in ('jal','jal16','jalr','call') or
            v.split(',')[0]==register and o not in ('sw','sh','sb') and not o.startswith('b')
            for _,o,v in path):return True
    return False


def linked_response_priority(assembly,build,selected=False,*,relay_ready=False):
    if type(selected) is not bool or type(relay_ready) is not bool or selected and relay_ready:
        raise ValueError('one typed creation-time priority selection required')
    layout=image_layout(build)
    names=('audio_entry','__wrap_create_thread','ws63_native_work_configure','execute')
    funcs=selected_functions(layout,assembly,names);code={n:v['instructions'] for n,v in funcs.items()}
    h,r=(11,10) if relay_ready else (2,3) if selected else (11,25)
    checks=dict(host_creation_argument=_constant_call_argument(code['__wrap_create_thread'],'sys_bt_thread_new','a4',h),
        relay_creation_argument=_constant_call_argument(code['audio_entry'],'osal_kthread_set_priority','a1',r),
        other_threads_use_original=len(_sites(code['__wrap_create_thread'],'create_thread'))==1,
        work_does_not_change_priority=not any(re.search(r'<[^>]*(?:TaskPriSet|set_priority)[^>]*>',arg)
            for n in ('execute','ws63_native_work_configure') for _,_,arg in code[n]))
    if selected or relay_ready:
        # Old RESPONSE includes a second relay-budget statistics getter. The
        # isolated normal-STOP candidate does not enable that observer: its
        # one getter must feed the actual immediate mismatch branch.
        checks['runtime_priority_guard_read_sites']=all(len(_sites(code[n],'LOS_TaskPriGet'))==(1 if relay_ready else 2)
            for n in ('execute','ws63_native_work_configure'))
        if relay_ready:
            for n,value in (('execute',h),('ws63_native_work_configure',r)):
                reads=_sites(code[n],'LOS_TaskPriGet');q=code[n]
                checks[n+'_priority_branch']=bool(len(reads)==1 and any(a==reads[0] and i+1<len(q) and
                    q[i+1][1] in ('beqi','bnei') and re.match(r'a0,'+str(value)+r',[0-9a-f]+ <',q[i+1][2])
                    for i,(a,_,_) in enumerate(q)))
    if not all(checks.values()):raise ValueError('response priority selected FUNC witness failed: '+repr(checks))
    return dict(version=2 if relay_ready else 1 if selected else 0,host_priority=h,relay_priority=r,checks=checks,selected=funcs,
        scope='actual ELF FUNC bounds/selected argument CFG only; model tests mismatch rejection; no whole-kernel policy, WCET or PCM acceptance',full_acceptance=False)


def late_sink_schedule_observation(data,relay):
    """Join bounded late sink stamps to the SAME owner/target/SDU, never nearest.

    relay is the already validated same-input frozen-ring observation. Missing
    first-four coverage stays UNKNOWN; a matching invalid record is an error.
    """
    from service_timing_evidence import receive_budget_observation
    scope=_row(data,'R1_FAILURE_SCOPE','parent generation irq','PCM')
    samples=[];errors=[];receive={}
    try:
        if not scope or scope['irq'] or relay.get('observation_pass') is not True:
            raise ValueError('validated owned relay/R1 input required')
        receive=receive_budget_observation(data,scope['parent'],scope['generation'],late_complete=True)
        if not receive['observation_pass']:raise ValueError('validated formal-to-sink timing input required')
        failures=rows(data,'R1_FAILURE_SAMPLE','slot parent generation epoch ordinal kind group due_us deadline_us observed_us length status irq')
        for frame in receive['records']:
            if frame['metadata']!=3:continue
            matches=[r for r in failures if r['parent']==frame['parent'] and r['generation']==frame['generation'] and
                r['group']&65535==frame['seq'] and r['due_us']==frame['target_us']]
            item=dict(frame=frame,association='NO_UNIQUE_FROZEN_SAMPLE')
            if len(matches)==1:
                failure=matches[0]
                # Pinned public C enum AUDIO_RX_VALID=0; no reference-chip ABI.
                if (failure['kind']!=2 or failure['status']!=0 or failure['length']<=0 or failure['irq'] or
                    not failure['observed_us']<=frame['dispatch_us']):
                    raise ValueError('matched failure is not a valid retained late frame')
                windows=[v for v in relay['samples'] if v['slot']==failure['slot'] and v['group']==failure['group']]
                if len(windows)==1:
                    item.update(association='EXACT_TARGET_OWNER_AND_SEQUENCE',failure=failure,local_phase_windows=windows[0],
                        first_failure_to_final_dispatch_us=frame['dispatch_us']-failure['observed_us'],
                        formal_deviation_us=frame['callback_us']-frame['target_us'],
                        actual_consume_tardiness_us=frame['consume_enter_us']-frame['due_us'] if frame['consumed'] else None)
            samples.append(item)
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    return dict(scope='Bounded exact owner/target/SDU local join; overlapping windows are not CPU/wake causality, WCET or physical E2E',
        observation_pass=bool(receive.get('observation_pass')) and not errors,samples=samples,errors=errors,
        captured=len(samples),joined=sum(s['association']=='EXACT_TARGET_OWNER_AND_SEQUENCE' for s in samples),
        physical_bound_verified=False,full_acceptance=False)


def response_priority_observation(data,version):
    if type(version) is not int or version not in (0,1):raise ValueError('typed response priority revision required')
    policy=_row(data,'RESPONSE_PRIORITY','version host relay irq','CTRL')
    runtime=_row(data,'RELAY_SCOPE','result version relay_tid host_tid relay_initial_priority host_initial_priority relay_priority host_priority irq','PCM')
    checks={'declared_policy':bool(policy and policy['version']==1 and policy['host']==2 and policy['relay']==3 and
        policy['scope']=='creation-candidate' and policy['irq']==0) if version else b'RESPONSE_PRIORITY ' not in data}
    if version:
        checks['actual_priorities']=bool(runtime and runtime['result']==runtime['irq']==0 and runtime['version']==1 and
            runtime['relay_tid']!=runtime['host_tid'] and runtime['relay_tid']>0 and runtime['host_tid']>0 and
            runtime['relay_initial_priority']==runtime['relay_priority']==3 and runtime['host_initial_priority']==runtime['host_priority']==2)
    return dict(version=version,policy=policy,runtime=runtime if version else None,checks=checks,
        observation_pass=all(checks.values()),scope='creation experiment plus actual initial/final owner priorities; not continuous priorities, scheduler causality or response bound',full_acceptance=False)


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
            boards[serial]=dict(kernel_context_observation(data,layout,b.get('pcm_late_complete_version',0)==1),provenance=provenance,elf_sha256=layout['elf_sha256'])
            response=response_priority_observation(data,b.get('pcm_response_priority_version',0))
            if not response['observation_pass']:raise ValueError('response priority declaration/runtime mismatch')
            if b.get('pcm_response_priority_version',0):
                linked_response_priority((build/'linked.asm').read_text(),build,True)
                boards[serial]['response_priority']=response
                boards[serial]['observation_pass'] &= response['observation_pass']
            if b.get('pcm_schedule_trace_version')==1:
                linked_schedule_trace(build)
                schedule=schedule_observation(data,layout)
                boards[serial]['schedule']=schedule
                boards[serial]['observation_pass'] &= schedule['observation_pass']
                phases=relay_schedule_observation(data,layout,schedule)
                boards[serial]['relay_schedule']=phases
                boards[serial]['observation_pass'] &= phases['observation_pass']
                if b.get('pcm_late_retirement_version',0)==1:
                    joined=late_sink_schedule_observation(data,phases)
                    boards[serial]['late_sink_schedule']=joined
                    boards[serial]['observation_pass'] &= joined['observation_pass']
        result=dict(boards=boards,campaign_sha256=hashlib.sha256(campaign.read_bytes()).hexdigest(),
            tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            observation_pass=all(v['observation_pass'] for v in boards.values()),full_acceptance=False)
    except (OSError,ValueError,KeyError,TypeError) as error:result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
