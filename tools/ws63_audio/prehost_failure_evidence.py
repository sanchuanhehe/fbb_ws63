#!/usr/bin/env python3
"""Read-only parent-entry prefix / never-CONNECTED evidence; no PCM pass."""
import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path
import re

from compiled_evidence import Functions,edge
from empty_update_evidence import rows
from pcm_session_evidence import pcm_boot_epoch
from verify_evidence import verify


def initial_timeout_linked(build,*,passive=False):
    """Pinned instruction contract, not the dynamic cause of an old failure."""
    from kernel_context_evidence import image_layout
    from native_prepare_evidence import section_bytes
    from prepare_overlay import LIB,PIN
    build=Path(build).resolve();manifest=json.loads((build/'manifest.json').read_text())
    selected=manifest.get('native_acb_timeout_version',0)
    if type(selected) is not int or selected not in (0,1) or bool(selected)!=passive:
        raise ValueError('explicit original-entry or passive-entry contract required')
    if hashlib.sha256(LIB.read_bytes()).hexdigest()!=PIN:raise ValueError('Controller identity changed')
    for n in ('ws63-audio.elf','linked.asm','symbols.txt'):
        if hashlib.sha256((build/n).read_bytes()).hexdigest()!=manifest['files'][n]['sha256']:
            raise ValueError('compiled input identity mismatch: '+n)
    f=Functions((build/'linked.asm').read_text(),(build/'symbols.txt').read_text())
    check=f.code('evt_task_gle_acb_check_timeout');disc=f.code('evt_task_gle_acb_disc_without_terminate')
    exact=lambda op,arg:any(o==op and a==arg for _,o,a in check)
    require=[('lbu','a5,96(s0)'),('lw','a5,84(s0)'),('lw','a5,120(s0)'),
        ('li','a2,6'),('li','a1,28'),('mul','a2,a5,a2'),('sub','a4,a5,a0'),
        ('and','a4,a4,a3'),('sub','a0,a0,a5'),('and','a0,a0,a3'),
        ('li','a3,-1'),('srli','a3,a3,0x2'),('lui','a6,0x20000')]
    if not all(exact(*x) for x in require) or not edge(check,'__wrap_dts_gle_read_cur_clock') or not edge(check,'evt_task_gle_acb_disc_without_terminate'):
        raise ValueError('original initial-timeout predicate changed')
    tails=[i for i,(_,op,arg) in enumerate(check) if op in ('j','j16','tail') and '<evt_task_gle_acb_disc_without_terminate>' in arg]
    if len(tails)!=1 or check[tails[0]-2][1:]!=('mv','a0,s0') or check[tails[0]-1][1]!='pop':
        raise ValueError('original predicate-to-entry register contract changed')
    if not any(o=='bgeu' and a.startswith('a6,a4,') for _,o,a in check) or not any(o=='bgeu' and a.startswith('a2,a0,') for _,o,a in check):
        raise ValueError('original strict timeout guards missing')
    callers=[]
    for i,(pc,op,arg) in enumerate(f.insns):
        if op not in ('jal','jal16','call') or '<evt_task_gle_acb_check_timeout>' not in arg:continue
        owner=[r for r in f.symbols if r[0]<=pc<r[0]+r[1]]
        if len(owner)!=1 or i+1==len(f.insns):raise ValueError('ambiguous timeout caller')
        callers.append(dict(function=owner[0][2],call=pc,return_pc=f.insns[i+1][0]))
    if {x['function'] for x in callers}!={'evt_task_gle_acb_idle_event_int','evt_task_gle_acb_idle_event_abnormal','evt_task_gle_acb_cancel_cbk'} or len(callers)!=3:
        raise ValueError('original timeout caller set changed')
    layout=image_layout(build);raw=(build/'ws63-audio.elf').read_bytes();code={}
    for n in ('evt_task_gle_acb_check_timeout','evt_task_gle_acb_disc_without_terminate','evt_task_gle_initiate_parse_con_ind'):
        found=[r for r in f.symbols if r[2]==n]
        if len(found)!=1:raise ValueError('one sized native function required')
        addr,size,_=found[0];sections=[s for s in layout['sections'] if s['address']<=addr<addr+size<=s['address']+s['size'] and 'A' in s['flags'] and 'X' in s['flags']]
        if len(sections)!=1 or not 0x230000<=addr<addr+size<=0x470000:raise ValueError('native code outside Flash')
        s=sections[0];blob=section_bytes(raw,s)[addr-s['address']:addr-s['address']+size]
        code[n]=dict(address=addr,size=size,hex=blob.hex(),sha256=hashlib.sha256(blob).hexdigest())
    return dict(version=1,build=str(build),Controller_sha256=PIN,ELF_sha256=layout['elf_sha256'],
        code=code,callers=callers,disc_entry=disc[0][0],mask=0x3fffffff,half=0x20000000,
        memory_fields={'handle44':(44,2),'timeout70':(70,2),'interval84':(84,4),'flag96':(96,1),'last120':(120,4)},
        scope='exact original predicate/tail-entry register layout; no old dynamic cause, MIC/CRC, public-handle mapping or timing guarantee',full_acceptance=False)


def initial_timeout_operands(record,contract):
    """Validate observed operands; hardware trigger/provenance is separate."""
    try:
        r=record['registers'];memory=record['memory']
        if contract['version']!=1 or set(memory)!=set(contract['memory_fields']):raise ValueError('native contract/field inventory')
        names=('pc','ra','a0','a1','a2','a3','a4','a5','a6','mstatus')
        if not all(type(r.get(k)) is int and 0<=r[k]<2**32 for k in names):raise ValueError('typed RV32 registers required')
        env=r['a0']
        if env%4 or not 0xa00000<=env<=0xa85f00-124:raise ValueError('original native pointer outside bounded SRAM')
        values={}
        for name,(offset,size) in contract['memory_fields'].items():
            v=memory[name];data=v['bytes']
            if v['address']!=env+offset or v['size']!=size or not isinstance(data,list) or len(data)!=size or any(type(x) is not int or not 0<=x<=255 for x in data):raise ValueError('raw field bytes/address mismatch')
            values[name]=int.from_bytes(bytes(data),'little')
        mask,half=contract['mask'],contract['half'];delta=(-r['a4'])&mask
        checks=dict(original_entry=r['pc']==contract['disc_entry'],original_caller=r['ra'] in [x['return_pc'] for x in contract['callers']],
            reason28=r['a1']==28,initial_flag=values['flag96']==0,
            mask=r['a3']==mask,half=r['a6']==half,unchanged_last=r['a5']==values['last120'],
            original_threshold=r['a2']==(values['interval84']*6)&0xffffffff,
            strict_forward_guard=half<r['a4']<=mask and 0<delta<half,
            strict_timeout=delta>r['a2'],IRQ_disabled=not (r['mstatus']&8))
        return dict(version=1,checks=checks,initial_timeout_predicate_matches=all(checks.values()),native=values,
            original_forward_delta_ticks=delta,decision_clock_mod30_derived=(r['a5']-r['a4'])&mask,
            scope='consistency of original comparison operands at entry; requires independent hardware breakpoint/code/record provenance; not RF cause, authenticated RX, PCM or calibrated time',
            hardware_trigger_proven=False,full_acceptance=False)
    except (KeyError,TypeError,ValueError) as e:
        return dict(version=1,error=str(e),initial_timeout_predicate_matches=False,hardware_trigger_proven=False,full_acceptance=False)


def passive_entry_contract(body):
    """Exact linked integer trampoline, not an execution or stack peak proof."""
    expected=[('addi','sp,sp,-80')]
    registers=('ra','a0','a1','a2','a3','a4','a5','a6','a7','t0','t1','t2','t3','t4','t5','t6')
    expected += [('sw',f'{r},{i*4}(sp)') for i,r in enumerate(registers)]
    expected += [('csrr','t0,mstatus'),('sw','t0,64(sp)'),('addi','t0,sp,80'),
        ('sw','t0,68(sp)'),('sw','zero,72(sp)'),('sw','zero,76(sp)'),('mv','a0,sp')]
    prefix=[(op,arg) for _,op,arg in body[:len(expected)]]
    if prefix!=expected:raise ValueError('pre-observer register frame changed')
    rest=body[len(expected):]
    if not rest or rest[0][1] not in ('jal','jal16','call') or not edge(rest[:1],'ws63_acb_timeout_capture'):
        raise ValueError('one bounded capture call required')
    restore=[('lw',f'{r},{i*4}(sp)') for i,r in enumerate(registers)]+[('addi','sp,sp,80')]
    if [(op,arg) for _,op,arg in rest[1:1+len(restore)]]!=restore or len(rest)!=len(restore)+2:
        raise ValueError('original argument/ra/sp restoration changed')
    if rest[-1][1] not in ('j','j16','tail') or not edge(rest[-1:],'native_evt_task_gle_acb_disc_without_terminate'):
        raise ValueError('unconditional native cleanup tail required')
    return dict(frame_bytes=80,saved_integer_registers=list(registers),mstatus_read_only=True,
        capture_calls=1,unconditional_native_tail=True,not_execution_proof=True)


def passive_timeout_observation(data,contract):
    """Retired passive prefix plus original predicate consistency, not RF cause."""
    h=rows(data,'ACB_TIMEOUT_SCOPE','version generation armed capacity used omitted invalid scope irq'.split(),('scope',))
    regs=rows(data,'ACB_TIMEOUT_REG','version index generation ra a0 a1 a2 a3 a4 a5 a6 a7 mstatus sp irq'.split())
    envs=rows(data,'ACB_TIMEOUT_ENV','version index generation handle44 timeout70 interval84 flag96 last120 irq'.split())
    if len(h)!=1:raise ValueError('one retired passive timeout scope required')
    h=h[0];used=h['used']
    if (h['version']!=1 or h['armed']!=1 or h['capacity']!=4 or not 0<=used<=4 or
        not 0<h['generation']<2**32 or h['scope']!='first-retired-native-reason28' or
        h['irq'] or h['omitted'] or h['invalid'] or len(regs)!=used or len(envs)!=used):
        raise ValueError('complete bounded passive timeout prefix required')
    results=[]
    for i,(r,e) in enumerate(zip(regs,envs)):
        if any(x['version']!=1 or x['index']!=i or x['generation']!=h['generation'] or x['irq'] for x in (r,e)):
            raise ValueError('one ordered owner per passive record required')
        if any(type(v) is not int or not 0<=v<2**32 for x in (r,e) for v in x.values()):
            raise ValueError('raw RV32 fields required')
        memory={}
        for name,(off,size) in contract['memory_fields'].items():
            if e[name]>=1<<(size*8):raise ValueError('native field width exceeded')
            memory[name]=dict(address=r['a0']+off,size=size,bytes=list(e[name].to_bytes(size,'little')))
        # pc is the proven linked entry, NOT a separately sampled instruction PC.
        record=dict(registers=dict({k:r[k] for k in ('ra','a0','a1','a2','a3','a4','a5','a6','a7','mstatus')},pc=contract['disc_entry']),memory=memory)
        result=initial_timeout_operands(record,contract)
        result.update(index=i,generation=h['generation'],entry_PC_source='linked-trampoline-not-sampled',
            entry_sp=r['sp'],entry_stack_valid=0xa00000<=r['sp']<=0xa85f00 and r['sp']%16==0)
        results.append(result)
    return dict(version=1,complete=True,exercised=bool(used),scope=h,records=results,
        original_initial_predicate_matches=bool(used) and all(x['initial_timeout_predicate_matches'] and x['entry_stack_valid'] for x in results),
        natural_failure_proven=False,scope_note='requires matched image/readback and non-intrusive campaign provenance; no RF/PCM/recovery acceptance',full_acceptance=False)


def passive_timeout_linked(build):
    """Final ELF entry saves/restores plus exact pinned native section custody."""
    import tempfile
    from prepare_overlay import LIB,TOOL
    from kernel_context_evidence import image_layout
    from native_prepare_evidence import section_bytes
    build=Path(build).resolve();contract=initial_timeout_linked(build,passive=True)
    f=Functions((build/'linked.asm').read_text(),(build/'symbols.txt').read_text())
    entry=passive_entry_contract(f.code('evt_task_gle_acb_disc_without_terminate'))
    section='.text.evt_task_gle_acb_disc_without_terminate';member='evt_task_gle_acb.c.obj'
    blobs=[]
    with tempfile.TemporaryDirectory(prefix='ws63-acb-section-') as d:
        for i,archive in enumerate((LIB,build/'controller-overlay/libbgtp.a')):
            obj=Path(d)/f'{i}.o';out=Path(d)/f'{i}.bin'
            obj.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar','p',archive,member]))
            subprocess.run([TOOL/'riscv32-linux-musl-objcopy','-O','binary','--only-section='+section,obj,out],check=True)
            blobs.append(out.read_bytes())
    if not blobs[0] or blobs[0]!=blobs[1]:raise ValueError('original native cleanup code changed in overlay')
    layout=image_layout(build);address=layout['symbols'].get('native_evt_task_gle_acb_disc_without_terminate')
    if isinstance(address,dict):address=address.get('address')
    # image_layout symbols are authoritative nm rows; aliases may have size0.
    if not isinstance(address,int):
        matches=re.findall(r'^([0-9a-f]+)(?:\s+[0-9a-f]+)?\s+T\s+native_evt_task_gle_acb_disc_without_terminate$',(build/'symbols.txt').read_text(),re.M)
        if len(matches)!=1:raise ValueError('one native cleanup alias required')
        address=int(matches[0],16)
    size=len(blobs[0]);native=[x for x in f.insns if address<=x[0]<address+size]
    if not native or not 0x230000<=address<address+size<=0x470000:raise ValueError('bounded native Flash delegate required')
    parts=[s for s in layout['sections'] if s['address']<=address<address+size<=s['address']+s['size'] and 'X' in s['flags']]
    if len(parts)!=1:raise ValueError('one executable native cleanup section required')
    s=parts[0];blob=section_bytes((build/'ws63-audio.elf').read_bytes(),s)[address-s['address']:address-s['address']+size]
    contract['code']['native_evt_task_gle_acb_disc_without_terminate']=dict(address=address,size=size,hex=blob.hex(),sha256=hashlib.sha256(blob).hexdigest())
    # No clock/allocation/output calls in capture; the sole allowed external
    # calls serialize its copy. Internal increments may be inlined or direct.
    capture=f.code('ws63_acb_timeout_capture')
    calls=[a.split('<')[-1].split('>')[0] for _,op,a in capture if op in ('jal','jal16','call','j','j16','tail') and '<' in a and not 'ws63_acb_timeout_capture+' in a]
    allowed=('osal_irq_lock','osal_irq_restore','__wrap_osal_irq_lock','__wrap_osal_irq_restore','increment')
    if not all(n in allowed or n.startswith('increment.') for n in calls):
        raise ValueError('unexpected work in pre-cleanup observer: '+repr(calls))
    irq_edges={}
    def fixed_sequence(name,width):
        # ROM-export aliases lack FUNC st_size. Use the explicit instruction
        # byte extent of this audited stub, never the next disassembly label.
        found=re.findall(r'^([0-9a-f]+)(?:\s+[0-9a-f]+)?\s+T\s+'+re.escape(name)+r'$',(build/'symbols.txt').read_text(),re.M)
        if len(found)!=1:raise ValueError('one IRQ alias required')
        begin=int(found[0],16)
        return [x for x in f.insns if begin<=x[0]<begin+width]
    for name,arch in (('osal_irq_lock','ArchIntLock'),('osal_irq_restore','ArchIntRestore')):
        if '__wrap_'+name in calls:
            stub=fixed_sequence('__wrap_'+name,8)
            meaningful=[x for x in stub if not x[1].startswith('.')]
            if len(meaningful)!=1 or meaningful[0][1] not in ('j','j16') or not edge(meaningful,name):
                raise ValueError('native ROM IRQ trampoline changed')
        body=f.code(name)
        if len(body)!=4 or body[0][1:]!=('push','{ra},-16') or not edge(body[1:2],arch) or body[2][1:]!=('fence','') or body[3][1:]!=('popret','{ra},16'):
            raise ValueError('native IRQ delegate changed')
        actual=[(op,arg) for _,op,arg in fixed_sequence(arch,12 if arch=='ArchIntLock' else 6)]
        expected=[('csrr','a0,mstatus'),('li','t0,8'),('csrc','mstatus,t0'),('ret','')] if arch=='ArchIntLock' else [('csrw','mstatus,a0'),('ret','')]
        if actual!=expected:raise ValueError('native IRQ state contract changed')
        irq_edges[name]=dict(arch=arch,instructions=actual,delegate_stack=16)
    return dict(version=1,contract=contract,entry=entry,native_section_bytes=size,
        native_section_SHA256=hashlib.sha256(blobs[0]).hexdigest(),capture_external_edges=calls,IRQ_delegates=irq_edges,
        scope='bounded actual linked code/custody and ABI audit,not execution/WCET/natural failure proof',full_acceptance=False)


def initial_timeout_capture(path):
    """Read-only provenance of this fixed intrusive diagnostic, never PCM."""
    from prepare_overlay import ROOT
    path=Path(path).resolve();m=json.loads((path/'campaign.json').read_text());ops=m['operations']
    q=m['binding'];T,G=q['T'],q['G'];sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    if (m['mode']!='initial-acb-timeout' or (T,G)!=('23121301','23121305') or
        q['attempts']!=1 or q['retries']!=0 or not 0<len(ops)<=512):raise ValueError('fixed diagnostic scope required')
    contract=initial_timeout_linked(ROOT/q['boards'][G]['build'])
    if json.loads(json.dumps(contract))!=m['contracts'][G]:raise ValueError('exact linked native contract required')
    source=m['source_commit']
    if not re.fullmatch('[0-9a-f]{40}',source):raise ValueError('exact captured tool source commit required')
    compiled_tool=subprocess.check_output(['git','show',source+':tools/ws63_audio/prehost_failure_campaign.py'],cwd=ROOT)
    compiled_config=subprocess.check_output(['git','show',source+':tools/ws63_audio/configs/pcm-parent-timeout.json'],cwd=ROOT)
    checks=dict(tool_source=sha(path/'driver.py')==hashlib.sha256(compiled_tool).hexdigest(),
        frozen_binding=m['binding_sha256']==hashlib.sha256(compiled_config).hexdigest() and q==json.loads(compiled_config),
        terminal=m['terminal'] is True and not m.get('error'),
        bounded_operations=all(x.get('reply_ok') is True and x.get('serial') in (T,G) and
            type(x.get('host_s')) in (int,float) and math.isfinite(x['host_s']) and x['host_s']>=0 for x in ops) and
            all(a['host_s']<=b['host_s'] for a,b in zip(ops,ops[1:])),
        no_flash=m.get('no_flash') is True,
        processes_terminal=set(m['servers'])=={T,G} and all(v and all(x.get('exit')==0 for x in v) for v in m['servers'].values()),
        controlled_original_operands=False,trace_exact=False,actual_code=False,fresh_UART=False)
    def indices(sn,cmd):return [i for i,x in enumerate(ops) if x['serial']==sn and x['command']==cmd]
    def one(sn,cmd):
        v=indices(sn,cmd)
        if len(v)!=1:raise ValueError('one actual operation required: '+cmd)
        return v[0]
    def register(i,name):
        if ops[i]['serial']!=G or ops[i]['command']!='reg '+name:raise ValueError('ordered original register response missing')
        v=re.findall(r'\b'+re.escape(name)+r'\s*\([^)]*\)\s*:\s*(0x[0-9a-fA-F]+)',ops[i]['response'])
        if len(v)!=1:raise ValueError('raw original register response missing')
        return int(v[0],16)
    sync=one(G,'ws63_ap1_sync_dcache');names=('pc','ra','a0','a1','a2','a3','a4','a5','a6','mstatus')
    before={n:register(sync-10+i,n) for i,n in enumerate(names)}
    if ops[sync+1]['command']!='targets WS63.ap1' or ops[sync+1]['serial']!=G:raise ValueError('coherent AP1 selection missing')
    memory={}
    for i,(k,(offset,size)) in enumerate(contract['memory_fields'].items()):
        op=ops[sync+2+i];addr=before['a0']+offset
        if op['serial']!=G or op['command']!=f'echo FIELD=[read_memory {addr:#x} 8 {size}]':raise ValueError('bounded exact raw read missing')
        v=re.findall(r'^FIELD=([^\r\n]*)$',op['response'],re.M)
        if len(v)!=1:raise ValueError('one raw field response required')
        memory[k]=dict(address=addr,size=size,bytes=[int(x,0) for x in v[0].split()])
    nfields=len(memory);back=sync+2+nfields
    if ops[back]['command']!='targets WS63.cpu' or ops[back]['serial']!=G:raise ValueError('CPU target restoration missing')
    after={n:register(back+1+i,n) for i,n in enumerate(names)}
    raw=dict(registers=before,memory=memory);review=initial_timeout_operands(raw,contract)
    checks['controlled_original_operands']=bool(review['initial_timeout_predicate_matches'] and
        before==after==m['native_trigger']['after_cache_sync'] and raw['registers']==m['native_trigger']['registers'] and
        raw['memory']==m['native_trigger']['memory'])
    tc=initial_timeout_linked(ROOT/q['boards'][T]['build']);ta=tc['code']['evt_task_gle_initiate_parse_con_ind']['address'];ga=contract['disc_entry']
    tb,gb=one(T,f'bp {ta:#x} 2 hw'),one(G,f'bp {ga:#x} 2 hw')
    tr,gr=one(T,f'rbp {ta:#x}'),one(G,f'rbp {ga:#x}')
    runs={sn:indices(sn,'resume') for sn in (T,G)}
    hpcs=[i for i,x in enumerate(ops) if x['serial']==T and x['command']=='reg pc' and pc_value(x['response'])==ta and gb<i<sync]
    exact_reset=[(x['serial'],x['command']) for x in ops if 'srst' in x['command']]
    expected_reset=[(T,'adapter assert srst; echo INITIAL_RESET_ASSERTED'),(G,'adapter assert srst; echo INITIAL_RESET_ASSERTED'),
        (T,'adapter deassert srst; echo INITIAL_T_RELEASED'),(G,'adapter deassert srst; echo INITIAL_G_RELEASED')]
    commands={'poll on; halt; wait_halt 2000','poll; echo STATE=[WS63.cpu curstate]','bp','resume','ws63_ap1_sync_dcache','targets WS63.ap1','targets WS63.cpu'}
    commands|={'reg '+n for n in names};commands|={v for _,v in expected_reset}
    commands|={f'bp {a:#x} 2 hw' for a in (ta,ga)}|{f'rbp {a:#x}' for a in (ta,ga)}
    commands|={f'echo FIELD=[read_memory {v["address"]:#x} 8 {v["size"]}]' for v in memory.values()}
    actual_code=True
    for sn,c,keys in ((T,tc,('evt_task_gle_initiate_parse_con_ind',)),(G,contract,('evt_task_gle_acb_check_timeout','evt_task_gle_acb_disc_without_terminate'))):
        for name in keys:
            v=c['code'][name];p=path/(sn+'-'+name+'.bin');cmd=f'ws63_ap1_dump {p} {v["address"]:#x} {v["size"]}'
            commands.add(cmd);i=one(sn,cmd)
            actual_code &= p.read_bytes().hex()==v['hex'] and i<(tb if sn==T else gb)
    checks['actual_code']=bool(actual_code)
    checks['trace_exact']=bool(exact_reset==expected_reset and all(x['command'] in commands for x in ops) and
        len(runs[T])==len(runs[G])==2 and tb<runs[T][0]<gb<runs[G][0]<sync<tr<gr<runs[G][1]<runs[T][1] and
        len(hpcs)==1 and m['held_trigger']['pc']==ta and ops[hpcs[0]]['host_s']<=m['held_trigger']['host_s']<m['native_trigger']['host_s'] and
        m['retirement_observation_s']==q['retire_observe_s']==20 and
        m['finished_host_s']-ops[runs[T][1]]['host_s']>=20 and
        m['cleanup']==['removed_owned_breakpoint:'+T,'removed_owned_breakpoint:'+G,'resumed_owned_halt:'+G,'resumed_owned_halt:'+T])
    prefixes={};good=True
    for sn in (T,G):
        p=path/(sn+'.uart.bin');raw=p.read_bytes();off=m['reset_offsets'][sn]
        good &= sha(p)==m['uart_sha256'][sn] and type(off) is int and 0<=off<len(raw)
        data=raw[off:];prefixes[sn]=parent_entry_prefix(data)
        good &= data.count(b'[AUDIOPCM] BOOT ')==data.count(b'[AUDIOCTRL] BOOT ')==1 and prefixes[sn]['complete'] and not any(v in data for v in
            (b'[AUDIOPCM] SOURCE_RUN ',b'[AUDIOCTRL] PCM_READY ',b'[AUDIOCTRL] PCM_BIND ',b'APP|exception:',b'Load access fault'))
    checks['fresh_UART']=bool(good)
    return dict(version=1,checks=checks,controlled_original_branch_observed=all(checks.values()),
        operands=review,parent_prefixes=prefixes,source_commit=source,
        scope='one fixed hardware-breakpoint-controlled native initial timeout; not original spontaneous failure, whole Controller fencing, RF cause, PCM, latency or recovery acceptance',
        natural_failure_reproduced=False,RF_packets=0,unique_TX_RF_RX_joins=0,full_acceptance=False)


def parent_observe_capture(path):
    """One debugger-attached normal attempt, not a quality/latency verdict."""
    from prepare_overlay import ROOT
    from prehost_failure_campaign import initial_binding
    from secure_pcm_evidence import campaign_boot_epoch
    path=Path(path).resolve();m=json.loads((path/'campaign.json').read_text());q=m['binding'];T,G=q['T'],q['G']
    if m['mode']!=q['mode'] or q['mode']!='observe-acb-timeout':raise ValueError('normal parent observation required')
    source=m['source_commit']
    if not re.fullmatch('[0-9a-f]{40}',source):raise ValueError('exact captured source commit required')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    tool=subprocess.check_output(['git','show',source+':tools/ws63_audio/prehost_failure_campaign.py'],cwd=ROOT)
    config=subprocess.check_output(['git','show',source+':tools/ws63_audio/configs/pcm-parent-observe.json'],cwd=ROOT)
    bound,contracts=initial_binding(ROOT/'tools/ws63_audio/configs/pcm-parent-observe.json')
    ops=m['operations'];contract=contracts[G];address=contract['disc_entry']
    checks=dict(frozen_inputs=q==json.loads(config)==bound and m['binding_sha256']==hashlib.sha256(config).hexdigest() and sha(path/'driver.py')==hashlib.sha256(tool).hexdigest(),
        one_attempt_no_peer_hold=q['attempts']==1 and q['retries']==0 and m['forced_peer_hold'] is False and m['held_trigger']=={},
        terminal=m['terminal'] is True and not m.get('error'),processes_terminal=set(m['servers'])=={T,G} and all(v and all(p.get('exit')==0 for p in v) for v in m['servers'].values()),
        typed_operations=0<len(ops)<=512 and all(x.get('serial') in (T,G) and x.get('reply_ok') is True and
            type(x.get('host_s')) in (int,float) and math.isfinite(x['host_s']) and x['host_s']>=0 for x in ops) and
            all(a['host_s']<=b['host_s'] for a,b in zip(ops,ops[1:])),
        no_flash=m['no_flash'] is True,actual_original_code=False,only_owned_operations=False,
        armed_before_peer=False,held_reset_UART=False,cleanup=False,original_quality_preserved=False)
    def one(sn,cmd):
        v=[i for i,x in enumerate(ops) if x['serial']==sn and x['command']==cmd]
        if len(v)!=1:raise ValueError('one actual operation required: '+cmd)
        return v[0]
    assertions=[(T,'adapter assert srst; echo CAPTURE_RESET_ASSERTED'),(G,'adapter assert srst; echo CAPTURE_RESET_ASSERTED')]
    releases=[(G,'adapter deassert srst; echo CAPTURE_RESET_RELEASED'),(T,'adapter deassert srst; echo CAPTURE_RESET_RELEASED')]
    reset=[(x['serial'],x['command']) for x in ops if 'srst' in x['command']]
    a=one(G,f'bp {address:#x} 2 hw');b=one(T,releases[-1][1]);remove=one(G,f'rbp {address:#x}');initial_halt=one(G,'poll on; halt; wait_halt 2000')
    runs=[i for i,x in enumerate(ops) if x['serial']==G and x['command']=='resume']
    checks['armed_before_peer']=bool(reset==assertions+releases and len(runs)==2 and initial_halt<a<runs[0]<b<remove<runs[1] and
        not any(x['serial']==T and x['command'] not in [v for _,v in (assertions[0],releases[-1])] for x in ops))
    allowed={v for _,v in assertions+releases}|{'poll on; halt; wait_halt 2000','halt; wait_halt 2000','reg pc','bp','resume','poll; echo STATE=[WS63.cpu curstate]',f'bp {address:#x} 2 hw',f'rbp {address:#x}'}
    codes=True
    for n in ('evt_task_gle_acb_check_timeout','evt_task_gle_acb_disc_without_terminate'):
        v=contract['code'][n];p=path/(G+'-'+n+'.bin');cmd=f'ws63_ap1_dump {p} {v["address"]:#x} {v["size"]}'
        allowed.add(cmd);i=one(G,cmd);codes &= p.read_bytes().hex()==v['hex'] and i<a
    checks['actual_original_code']=bool(codes)
    hit=m['native_trigger'];native=None;no_hit=False
    if hit:
        native=initial_timeout_operands(hit,contract)
        sync=one(G,'ws63_ap1_sync_dcache');names=('pc','ra','a0','a1','a2','a3','a4','a5','a6','mstatus')
        def register(i,n):
            op=ops[i]
            if op['serial']!=G or op['command']!='reg '+n:raise ValueError('raw original register order mismatch')
            v=re.findall(r'\b'+re.escape(n)+r'\s*\([^)]*\)\s*:\s*(0x[0-9a-fA-F]+)',op['response'])
            if len(v)!=1:raise ValueError('actual register response missing')
            return int(v[0],16)
        before={n:register(sync-10+i,n) for i,n in enumerate(names)}
        after={n:register(sync+8+i,n) for i,n in enumerate(names)}
        for i,(k,v) in enumerate(hit['memory'].items()):
            op=ops[sync+2+i];cmd=f'echo FIELD=[read_memory {v["address"]:#x} 8 {v["size"]}]';allowed.add(cmd)
            raw=re.findall(r'^FIELD=([^\r\n]*)$',op['response'],re.M)
            if op['serial']!=G or op['command']!=cmd or len(raw)!=1 or [int(x,0) for x in raw[0].split()]!=v['bytes']:raise ValueError('actual raw field response mismatch')
        allowed|={'reg '+n for n in names}|{'ws63_ap1_sync_dcache','targets WS63.ap1','targets WS63.cpu'}
        if any('halt' in x['command'] for x in ops[b+1:sync]):raise ValueError('active peer window was explicitly halted before decision')
        native['raw_record_matches']=before==after==hit['registers']==hit['after_cache_sync']
        native['hardware_trigger_proven']=False # promoted only after full provenance below
    else:
        h=one(G,'halt; wait_halt 2000');end=m['observation_end_host_s'];begin=m['observation_begin_host_s']
        polls=[x for x in ops[b+1:h] if x['command']=='poll; echo STATE=[WS63.cpu curstate]']
        end_pc=[pc_value(x['response']) for x in ops[h+1:remove] if x['serial']==G and x['command']=='reg pc']
        resume_pc=[pc_value(x['response']) for x in ops[remove+1:runs[-1]] if x['serial']==G and x['command']=='reg pc']
        no_hit=bool(end_pc==resume_pc==[m['end_observation_halt_pc']] and not any('halt' in x['command'] for x in ops[b+1:h]) and m.get('native_disconnect_not_observed') is True and end-begin>=q['trigger_wait_s']==40 and
            ops[h]['host_s']>=end and len(polls)>1 and all(re.search(r'^STATE=running$',x['response'],re.M) for x in polls))
    checks['only_owned_operations']=all(x['command'] in allowed for x in ops)
    checks['bounded_decision_observation']=bool(native and native['initial_timeout_predicate_matches'] and native['raw_record_matches']) if hit else no_hit
    checks['cleanup']=bool(m['cleanup']==['removed_owned_breakpoint:'+G,'resumed_owned_halt:'+G] and m['retirement_observation_s']==q['retire_observe_s']==20 and m['finished_host_s']-ops[runs[-1]]['host_s']>=20)
    selections={};good=True
    for sn,n in ((T,1),(G,2)):
        p=path/(sn+'.uart.bin');data,selection=campaign_boot_epoch(p,path/'campaign.json',n-1)
        good &= sha(p)==m['uart_sha256'][sn]
        selections[sn]=dict(selection=selection,parent_prefix=parent_entry_prefix(data))
        for _,cmd in [x for x in assertions+releases if x[0]==sn]:
            i=one(sn,cmd)
            if ops[i]['response'].strip() not in (path/(sn+'.reset.log')).read_text():good=False
    checks['held_reset_UART']=bool(good)
    result=json.loads((path/'control-result.json').read_text())
    from service_timing_evidence import periodic_body_capture
    checks['original_quality_preserved']=result.get('full_acceptance') is False and type(result.get('pass')) is bool and result==json.loads(json.dumps(periodic_body_capture(path)))
    if native:native['hardware_trigger_proven']=all(checks.values()) and native['initial_timeout_predicate_matches']
    return dict(version=1,checks=checks,normal_parent_observation_complete=all(checks.values()),
        native_disconnect_observed=bool(hit),original_reason28_operands=native,selections=selections,
        original_periodic_result_pass=result.get('pass'),original_periodic_result_sha256=sha(path/'control-result.json'),
        source_commit=source,scope='one normal debugger-attached parent/PCM attempt; initial G arming while peer reset, failure BP perturbs later teardown, no untouched latency/RF/recovery or historical root-cause proof',
        historical_failure_closed=False,full_acceptance=False)


def parent_entry_prefix(data):
    """Decode the first retired task prefix, independently of failure verdicts.

    capture_us is this board's task clock sampled before IRQ exclusion. Copy
    index is not a physical event order. Never compare clocks across boards or
    require a callback to occur after the synchronous API return.
    """
    scope='bounded same-board parent-entry task captures; not air time, CPU cost, clock calibration or a connection/PCM pass'
    try:
        headers=rows(data,'PARENT_ENTRY_SCOPE',
            'version generation capacity used omitted invalid zero_clock scope irq'.split(),('scope',))
        entries=rows(data,'PARENT_ENTRY',
            'version index generation kind stage conn connected a b capture_us tid irq'.split())
    except (ValueError,UnicodeError,TypeError) as error:
        return dict(version=1,scope=scope,complete=False,error=str(error),full_acceptance=False)
    h=headers[0] if len(headers)==1 else None
    checks=dict(one_header=bool(h),bounded_header=bool(h and h['version']==1 and
        0<h['generation']<2**32 and h['capacity']==8 and 0<=h['used']<=8 and
        all(0<=h[k]<2**32 for k in ('omitted','invalid','zero_clock')) and
        h['scope']=='first-retired-prefix' and h['irq']==0),
        exact_prefix=bool(h and len(entries)==h['used'] and
            [v['index'] for v in entries]==list(range(h['used']))),
        typed_entries=bool(h and all(v['version']==1 and v['generation']==h['generation'] and
            1<=v['kind']<=5 and 0<=v['stage']<256 and 0<=v['conn']<65536 and
            v['connected'] in (0,1) and all(0<=v[k]<2**32 for k in ('a','b')) and
            0<v['capture_us']<2**64 and 0<v['tid']<2**32 and v['irq']==0 for v in entries)),
        nonempty=bool(entries),no_overflow_or_invalid=bool(h and
            h['omitted']==h['invalid']==h['zero_clock']==0))
    complete=all(checks.values())
    requests=[v for v in entries if v['kind']==1]
    returns=[v for v in entries if v['kind']==2]
    connected=[v for v in entries if v['kind']==3 and v['a']==1]
    info=[v for v in entries if v['kind']==4]
    def delta(before,after,same_task=False):
        if not complete or len(before)!=1 or len(after)!=1:return None
        a,b=before[0],after[0]
        if a['generation']!=b['generation'] or b['capture_us']<a['capture_us'] or same_task and a['tid']!=b['tid']:return None
        return b['capture_us']-a['capture_us']
    return dict(version=1,scope=scope,checks=checks,header=h,entries=entries,complete=complete,
        local_API_request_observed=bool(requests),API_return_raw=returns[0]['a'] if len(returns)==1 else None,
        local_intervals_us=dict(request_to_return=delta(requests,returns,True),
            request_to_connected=delta(requests,connected),connected_to_info=delta(connected,info)),
        interval_semantics='task-entry samples including IRQ/preemption/probe; absent/ambiguous/reversed intervals remain null',
        full_acceptance=False)


def pc_value(text):
    found=re.findall(r'pc\s*\([^)]*\)\s*:\s*(0x[0-9a-fA-F]+)',text)
    if len(found)!=1 or not 0<int(found[0],16)<2**32:
        raise ValueError('one real RV32 PC response required')
    return int(found[0],16)


def trigger_proof(m):
    client,peer=m['client'],m['peer'];address=m['breakpoint_address'];ops=m['operations']
    if (client not in ('23121301','23121305') or peer not in ('23121301','23121305') or
        client==peer or type(address) is not int or address<=0 or address%2 or not 0<len(ops)<=512):return False
    if any(type(x.get('host_s')) not in (int,float) or not math.isfinite(x['host_s']) or x['host_s']<0 for x in ops):return False
    if set(m['servers'])!={client,peer} or any(not q for q in m['servers'].values()):return False
    def find(serial,command):
        return [i for i,x in enumerate(ops) if x['serial']==serial and x['command']==command]
    bp=find(client,f'bp {address:#x} 2 hw');fault=find(peer,'adapter assert srst; echo NEG_PEER_FAULT_ASSERTED')
    remove=find(client,f'rbp {address:#x}');release=find(peer,'adapter deassert srst; echo NEG_FINAL_RELEASED')
    if any(len(x)!=1 for x in (bp,fault,remove,release)):return False
    a,b,c,d=(x[0] for x in (bp,fault,remove,release))
    run=find(client,'resume');initial=[i for i in run if a<i<b];execute=[i for i in run if c<i<d]
    if len(initial)!=1 or len(execute)!=1 or not a<initial[0]<b<c<execute[0]<d:return False
    if any(x.get('reply_ok',True) is not True for x in ops):return False
    if any(ops[i]['host_s']>ops[i+1]['host_s'] for i in range(len(ops)-1)):return False
    def held(lo,hi):
        values=[pc_value(x['response']) for x in ops[lo:hi] if x['serial']==client and x['command']=='reg pc']
        return values==[address]
    if not held(initial[0]+1,b) or not held(b+1,c):return False
    if 'NEG_PEER_FAULT_ASSERTED' not in ops[b]['response'] or 'NEG_FINAL_RELEASED' not in ops[d]['response']:return False
    for i,x in enumerate(ops):
        if x['serial']==client and i>initial[0] and ('srst' in x['command'] or 'halt' in x['command']):return False
        if x['serial']==peer and b<i<d and 'deassert srst' in x['command']:return False
    trigger=m['trigger']
    return (type(m['version']) is int and m['version']==1 and m['terminal'] is True and not m.get('error') and
        trigger.get('observed') is True and trigger.get('pc')==address and
        trigger.get('resumed_after_peer_assertion') is True and
        m.get('observation_seconds_after_resume')==45 and ops[d]['host_s']-ops[execute[0]]['host_s']>=45 and
        m['cleanup']==['released_reset:'+peer] and
        all(type(q['exit']) is int and q['exit']==0 for group in m['servers'].values() for q in group))


def observe(data):
    def one(tag,fields,strings=()):
        q=rows(data,tag,fields.split(),strings)
        return q[0] if len(q)==1 else None
    part=one('PARTIAL_CONTROL_RETIRED','generation conn acquired pcm_attached irq')
    failures=re.findall(rb'^\[AUDIOCTRL\] FAIL where=prehost_parent_down code=(0x[0-9a-f]+) stage=(\d+)\r?$',data,re.M)
    conn=one('CONNECTION','id state reason irq')
    records={};quiet=True
    scopes={'CONNECTION_RETIRED':'connection-state-only','SERVICE_NOTIFICATIONS_RETIRED':'ssap-callbacks',
        'SECURITY_NOTIFICATIONS_RETIRED':'auth-encryption-callbacks','PARAMETER_NOTIFICATIONS_RETIRED':'parameter-callbacks'}
    for tag,scope in scopes.items():
        q=one(tag,'submitted completed rejected pending high faults producer consumer scope irq',('scope',));records[tag]=q
        quiet &= bool(q and q['submitted']==q['completed'] and q['pending']==q['faults']==q['rejected']==q['irq']==0 and
            q['scope']==scope and 0<=q['submitted']<2**32 and 0<=q['high']<=min(40,q['submitted']) and
            (0<q['consumer']<2**31 and (q['producer']==-1 or 0<q['producer']<2**31) and q['high']>0
                if q['submitted'] else q['producer']==q['consumer']==q['high']==0))
    pre=one('PREBIND_RETIRED','generation queued delivered discarded scope irq',('scope',))
    tm=one('TM_RETIRED','generation queued delivered discarded cancelled rejected scope irq',('scope',))
    hci=one('HCI_QUEUE_RETIRED','generation acb queued executed discarded cancelled rejected pending invalid context_errors producer consumer scope irq',('scope',))
    commands=one('HCI_COMMANDS_RETIRED','submitted retired removed cleared pending high faults owner scope irq',('scope',))
    timers=one('HCI_TIMERS_RETIRED','created create_failed queued executed cancelled deleted stale failures pending high owner scope irq',('scope',))
    checks=dict(actual_failure=bool(len(failures)==1 and data.count(b'[AUDIOCTRL] FAIL ')==1 and
            int(failures[0][0],16)==0xfffffffD and int(failures[0][1])==4),
        never_connected=bool(conn and conn['id']==65535 and conn['state']==2 and conn['irq']==0),
        partial_complete=bool(part and part['generation']>0 and part['conn']==65535 and
            part['acquired']==part['pcm_attached']==part['irq']==0),
        notification_quiet=bool(quiet and records['CONNECTION_RETIRED'] and records['CONNECTION_RETIRED']['submitted']>0),
        prewatch_quiet=bool(part and pre and pre['generation']==part['generation'] and pre['irq']==0 and
            pre['queued']==pre['delivered']+pre['discarded']),
        tm_quiet=bool(part and tm and tm['generation']==part['generation'] and tm['irq']==tm['rejected']==0 and
            tm['queued']==tm['delivered']+tm['discarded']+tm['cancelled']),
        hci_quiet=bool(part and hci and hci['generation']==part['generation'] and hci['acb']==65535 and
            all(hci[k]==0 for k in ('rejected','pending','invalid','context_errors','irq')) and
            hci['queued']==hci['executed']+hci['discarded']+hci['cancelled']),
        command_quiet=bool(commands and commands['submitted']==commands['retired'] and commands['pending']==commands['faults']==commands['irq']==0),
        timer_quiet=bool(timers and timers['pending']==timers['failures']==timers['stale']==timers['create_failed']==timers['irq']==0 and
            timers['created']==timers['deleted']+timers['executed']+timers['cancelled']),
        no_pcm_or_auth=not any(x in data for x in (b'[AUDIOPCM] BIND ',b'[AUDIOPCM] READY ',b'PCM_BIND ',b'PCM_READY ',b'[AUDIOPCM] SOURCE_RUN ',
            b'[AUDIOCTRL] PARENT_AUTH_',b'[AUDIOCTRL] PARENT_MATERIAL_READY ')),
        failure_preserved_before_retire=bool(failures and part and data.find(b'[AUDIOCTRL] FAIL ')<data.find(b'[AUDIOCTRL] PARTIAL_CONTROL_RETIRED ')),
        no_exception=not any(x in data for x in (b'APP|exception:',b'Load access fault')))
    return dict(scope='one real never-CONNECTED failed attempt local retirement only; not PCM, automatic/secure recovery or whole Controller fencing',
        checks=checks,partial=part,connection=conn,notifications=records,prewatch=pre,tm=tm,hci=hci,commands=commands,timers=timers,
        local_cleanup_observation_pass=all(checks.values()),full_acceptance=False)


def campaign(path):
    path=Path(path);m=json.loads((path/'campaign.json').read_text());inputs={};builds_ok=True
    for serial,q in m['expected_boards'].items():
        p=Path(q['build']);builds_ok &= verify(p/'manifest.json','build')['pass']
        manifest=json.loads((p/'manifest.json').read_text())
        builds_ok &= manifest['files']['ws63-audio-sign.bin']['sha256']==q['image_sha256']
        raw=(path/(serial+'.uart.bin')).read_bytes();digest=hashlib.sha256(raw).hexdigest()
        builds_ok &= digest==m['uart_sha256'][serial]
        inputs[serial]=dict(raw_sha256=digest,build=str(p))
    client=m['client'];raw=(path/(client+'.uart.bin')).read_bytes();offset=m['reset_offsets'][client]
    if type(offset) is not int or not 0<=offset<len(raw):raise ValueError('explicit reset UART offset required')
    window=raw[offset:];data,boot=pcm_boot_epoch(window);base=observe(data)
    q=m['expected_boards'][client];p=Path(q['build']);f=Functions((p/'linked.asm').read_text(),(p/'symbols.txt').read_text())
    link=edge(f.code('audio_service_properties_retire_unbound'),'retire_never_connected') and edge(f.code('retire_never_connected'),'ws63_native_ssap_watch_quiescent')
    trigger=m['trigger'];stop=trigger.get('client_uart_offset',0);before=raw[offset:stop]
    checks=dict(inputs_verified=bool(builds_ok),compiled_branch=link,physical_trigger=trigger_proof(m),
        one_reset_boot=bool(boot is not None and window.count(b'[AUDIOPCM] BOOT ')==1 and window.count(b'[AUDIOCTRL] BOOT ')==1),
        correct_client_boot=re.findall(rb'^\[AUDIOPCM\] BOOT [^\r\n]*node=(\d+) bytes=(\d+) period_us=(\d+)',data,re.M)==[(b'1',b'320',b'10000')],
        bounded_reset=bool(m['reset_proof'][client]['assertion_observed'] is True and m['reset_proof'][client]['held_drain_s']>=.5),
        before_submit_identity=bool(offset<stop<=len(raw) and hashlib.sha256(before).hexdigest()==trigger.get('before_sha256') and
            b'[AUDIOCTRL] CONNECTION ' not in before and b'[AUDIOPCM] SOURCE_RUN' not in before),
        reset_window_no_exception=not any(x in window for x in (b'APP|exception:',b'Load access fault')),
        local_retirement=base['local_cleanup_observation_pass'])
    return dict(version=1,scope=base['scope'],checks=checks,client=client,source_commit=m['source_commit'],inputs=inputs,local=base,
        controlled_cleanup_pass=all(checks.values()),original_failure_preserved=base['checks']['actual_failure'],
        pcm_pass=False,automatic_recovery_pass=False,secure_recovery_pass=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--parent-observe-capture',action='store_true',help='read-only normal parent/PCM diagnostic provenance; preserves original quality result')
    modes.add_argument('--parent-prefix',action='store_true',help='decode one selected UART file only; no connection/PCM/failure acceptance')
    modes.add_argument('--initial-timeout-link',action='store_true',help='capture path is an actual build; read-only pinned instruction/register contract')
    modes.add_argument('--initial-timeout-capture',action='store_true',help='read-only fixed controlled capture provenance; not spontaneous failure or PCM')
    modes.add_argument('--initial-timeout-operands',action='store_true',help='capture JSON has record/contract; consistency only, never hardware provenance')
    modes.add_argument('--passive-timeout-link',action='store_true',help='read-only actual build trampoline/native section audit')
    modes.add_argument('--passive-timeout-uart',action='store_true',help='read-only selected retired UART prefix; requires --build,not natural cause proof')
    p.add_argument('--build',type=Path)
    a=p.parse_args()
    if a.passive_timeout_link or a.passive_timeout_uart:
        try:
            linked=passive_timeout_linked(a.build if a.passive_timeout_uart else a.capture)
            r=passive_timeout_observation(a.capture.read_bytes(),linked['contract']) if a.passive_timeout_uart else linked
        except (OSError,ValueError,KeyError,TypeError) as e:r=dict(error=str(e),complete=False,full_acceptance=False)
        print(json.dumps(r,indent=2));return 1 if 'error' in r else 0
    if a.initial_timeout_link or a.initial_timeout_operands or a.initial_timeout_capture or a.parent_observe_capture:
        try:
            if a.parent_observe_capture:r=parent_observe_capture(a.capture);ok=r['normal_parent_observation_complete']
            elif a.initial_timeout_capture:r=initial_timeout_capture(a.capture);ok=r['controlled_original_branch_observed']
            elif a.initial_timeout_link:r=initial_timeout_linked(a.capture);ok=True
            else:
                data=json.loads(a.capture.read_text());r=initial_timeout_operands(data['record'],data['contract']);ok=r['initial_timeout_predicate_matches']
        except (OSError,ValueError,KeyError,TypeError) as e:r=dict(error=str(e),full_acceptance=False);ok=False
        print(json.dumps(r,indent=2));return 0 if ok else 1
    if a.parent_prefix:
        try:r=parent_entry_prefix(a.capture.read_bytes())
        except OSError as e:r=dict(error=str(e),complete=False,full_acceptance=False)
        print(json.dumps(r,indent=2));return 0 if r['complete'] else 1
    try:r=campaign(a.capture)
    except (OSError,ValueError,KeyError,TypeError) as e:r=dict(error=str(e),controlled_cleanup_pass=False,full_acceptance=False)
    print(json.dumps(r,indent=2));return 0 if r['controlled_cleanup_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
