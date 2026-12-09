"""Read-only maximum outer-IRQ head snapshots, not dispatch count/CPU/RF proof."""
import argparse,hashlib,json,re
from pathlib import Path
from empty_update_evidence import rows
from compiled_evidence import Functions,edge

FIELDS='version kind slot parent generation ticket result number handler begin_us end_us state head offset em_bytes capacity index_before index_after word0_before word1_before word0_after word1_after callback_before callback_after clocks scope irq'.split()
QUEUE='head offset em_bytes capacity index_before index_after word0_before word1_before word0_after word1_after callback_before callback_after'.split()
MAXIMUM='version slot parent generation ticket calls completed nested depth errors overflow number handler begin_us end_us irq'.split()
COST='version slot parent generation ticket result valid begin_us end_us total_us irq'.split()
ENTRY_CLOCK='version kind slot parent generation ticket sequence before_us after_us irq'.split()
IOB_SPAN='version kind slot parent generation ticket calls handle event begin_us delegate_us end_us result irq'.split()
OWNER=('kind','slot','parent','generation','ticket')

def memset28_path(insns,base):
    """Explicit28B libc path; the exported alias has no FUNC size."""
    wanted=[(base,'mv','t0,a0'),(base+2,'beqz',f'a2,{base+0x70:x} <memset+0x70>'),
        (base+4,'li','a3,32'),(base+8,'bltu',f'a2,a3,{base+0x62:x} <memset+0x62>'),
        (base+0x62,'add','a6,t0,a2'),(base+0x66,'sb','a1,0(t0)'),
        (base+0x6a,'addi','t0,t0,1'),(base+0x6c,'bltu',f't0,a6,{base+0x66:x} <memset+0x66>'),(base+0x70,'ret','')]
    actual={pc:(pc,op,arg) for pc,op,arg in insns}
    if any(actual.get(pc)!=(pc,op,arg) for pc,op,arg in wanted):raise ValueError('bounded libc28B path changed')
    return dict(entry=base,bytes=28,short_path_instructions=wanted,external_calls=0,scope='specific constant28B path,not whole-libc FUNC boundary')

def policy(m):
    v=m.get('pcm_irq_queue_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed IRQ queue revision0/1 required')
    if v and any(type(m.get(k)) is not int or m[k]!=1 for k in ('pcm_normal_stop_version','pcm_body_psk4m_version','pcm_tx_reject_cost_version','pcm_tx_irq_cost_version','pcm_tx_native_frontier_version')):
        raise ValueError('IRQ queue requires current normal STOP PSK4M and existing frontier/IRQ owner')
    return v

def entry_clock_policy(m):
    revision=m.get('pcm_irq_entry_clock_version',0)
    if type(revision) is not int or revision not in (0,1):raise ValueError('typed IRQ entry-clock revision required')
    if revision and (policy(m)!=1 or any(type(m.get(k)) is not int or m[k]!=1
        for k in ('native_event_source_version','native_period_irq_clock_version'))):
        raise ValueError('IRQ entry-clock split requires the existing queue and period clock provenance')
    return revision

def iob_span_policy(m):
    revision=m.get('pcm_irq_iob_span_version',0)
    if type(revision) is not int or revision not in (0,1) or revision and not policy(m):
        raise ValueError('IOB span revision requires the existing IRQ queue observer')
    return revision

def registration_slot(stub,symbols):
    """Resolve the same indexed TCM BSS load in each exact linked image."""
    objects=re.findall(r'^([0-9a-f]+)\s+([0-9a-f]+)\s+[bB]\s+isr_reg_list$',symbols,re.M)
    if len(objects)!=1:raise ValueError('one sized TCM registration list required')
    base,size=(int(v,16) for v in objects[0])
    if size!=20 or base%4 or not 0x183000<=base<base+size<=0x184000:
        raise ValueError('IRQ registration list extent or placement changed')
    shape=[('push','{ra},-16'),('l.li',f'a5,{base:#x}'),('lw','a5,4(a5)'),
           ('jalr','a5'),('li','a0,0'),('popret','{ra},16')]
    if [(op,arg) for _,op,arg in stub]!=shape:raise ValueError('IRQ handler registration ABI changed')
    return base+4

def linked(build):
    from prepare_overlay import LIB,PIN
    build=Path(build);m=json.loads((build/'manifest.json').read_text());assert policy(m)==1
    if hashlib.sha256(LIB.read_bytes()).hexdigest()!=PIN:raise ValueError('Controller identity changed')
    for n in ('ws63-audio.elf','symbols.txt','linked.asm'):
        if hashlib.sha256((build/n).read_bytes()).hexdigest()!=m['files'][n]['sha256']:raise ValueError('linked identity mismatch')
    assembly=(build/'linked.asm').read_text();symbols=(build/'symbols.txt').read_text();f=Functions(assembly,symbols)
    def address(name):
        found=re.findall(r'^([0-9a-f]+)(?:\s+[0-9a-f]+)?\s+[A-Za-z]\s+'+re.escape(name)+r'$',symbols,re.M)
        if len(found)!=1:raise ValueError('one actual symbol required: '+name)
        return int(found[0],16)
    functions={};initialization=[]
    for name in ('irq_queue_before','irq_queue_after','OsIntConsumeTimeEnter','OsIntConsumeTimeExit','service_irq_queue_report'):
        found=[s for s in f.symbols if s[2]==name or s[2].startswith(name+'.')]
        if len(found)!=1:raise ValueError('one sized queue/IRQ function required: '+name)
        addr,size,label=found[0];code=f.code(label);functions[name]=dict(address=addr,size=size)
        clocks=sum(op in ('jal','jal16','call','j','j16','tail') and 'uapi_tcxo_get_us>' in arg for _,op,arg in code)
        if clocks!=(1 if name in ('OsIntConsumeTimeEnter','OsIntConsumeTimeExit') else 0):raise ValueError('IRQ clock count changed')
        calls=[(i,op,arg) for i,(_,op,arg) in enumerate(code) if op in ('jal','jal16','call','jalr','j16','tail')]
        if name.startswith('irq_queue_') and calls:
            # GCC lowers the28B zero tail of the40B owned scratch initializer
            # into libc memset. Verify exact destination/extent,not arbitrary
            # helper work. No Controller or EM write is authorized here.
            objects=re.findall(r'^([0-9a-f]+)\s+([0-9a-f]+)\s+b\s+irq_window$',symbols,re.M)
            if name!='irq_queue_before' or len(calls)!=1 or len(objects)!=1:raise ValueError('unexpected work in queue peek')
            base,size=(int(v,16) for v in objects[0]);offset=size-28;i,op,arg=calls[0]
            if not(0xa00000<=base<base+size<=0xa85f00 and edge(code[i:i+1],'__wrap_memset') and
                [(o,a) for _,o,a in code[i-3:i]]==[('li','a2,28'),('li','a1,0'),('addi',f'a0,s4,{offset}')]):raise ValueError('unbounded scratch initialization')
            if not any(o=='l.li' and a==f's4,{hex(base)}' for _,o,a in code[:i]):raise ValueError('scratch owner identity changed')
            memory=memset28_path(f.insns,address('memset'))
            stub_start=address('__wrap_memset')
            stub=[x for x in f.insns if stub_start<=x[0]<stub_start+8]
            if len(stub)!=1 or stub[0][1] not in ('j','j16') or not edge(stub,'memset'):raise ValueError('memset ROM trampoline changed')
            initialization.append(dict(owner='irq_window',address=base+offset,bytes=28,value=0,libc_no_calls=True,path=memory))
    if not any(edge(f.code(n),t) for n in (s[2] for s in f.symbols if s[2]=='OsIntConsumeTimeEnter') for t in (s[2] for s in f.symbols if s[2].startswith('irq_queue_before'))):raise ValueError('queue entry hook missing')
    if not any(edge(f.code(n),t) for n in (s[2] for s in f.symbols if s[2]=='OsIntConsumeTimeExit') for t in (s[2] for s in f.symbols if s[2].startswith('irq_queue_after'))):raise ValueError('queue exit hook missing')
    gle=f.code('gle_isr')
    slot=registration_slot(f.code('dts_osal_gle_isr'),symbols)
    if not any(op=='andi' and arg=='s2,a2,63' for _,op,arg in gle) or not any(op=='lw' and arg=='a2,0(s0)' for _,op,arg in gle) or not any(op=='jalr' and arg=='a5' for _,op,arg in gle):raise ValueError('pinned native dispatcher contract changed')
    table=address('g_gle_isr_process_tbl')
    if not any(op=='l.li' and arg==f'a5,{hex(table)}' for _,op,arg in gle):raise ValueError('actual dispatcher/table identity mismatch')
    objects=re.findall(r'^([0-9a-f]+)\s+([0-9a-f]+)\s+D\s+g_gle_isr_process_tbl$',symbols,re.M)
    if len(objects)!=1 or int(objects[0][0],16)!=table or int(objects[0][1],16)!=100:raise ValueError('actual25-slot table extent required')
    # This ROM-initialized RAM export is NOBITS in this ELF. Never turn ELF
    # section padding into runtime callbacks; require actual100B readback.
    audit=dict(version=1,ELF_SHA256=m['files']['ws63-audio.elf']['sha256'],Controller_SHA256=PIN,handler=address('dts_osal_gle_isr'),gle_dispatcher=gle[0][0],registration_slot=slot,table=table,table_bytes=100,runtime_dispatch_required=True,functions=functions,owned_initialization=initialization,
        scope='actual bounded code/table and no-extra-clock witnesses,not complete CFG/native execution/dispatch count/WCET',full_acceptance=False)
    if entry_clock_policy(m):
        from controller_clock_evidence import NAMES,entry_clock_checks
        from kernel_context_evidence import image_layout,selected_functions
        from wake_budget_evidence import _sites
        layout=image_layout(build)
        span,=[item['name'] for item in layout['functions'] if re.fullmatch(
            r'irq_entry_span(?:\.constprop\.\d+)?',item['name'])]
        names=NAMES[:3]+(span,'ws63_native_llcp_irq_clock_read','OsIntConsumeTimeExit')
        selected=selected_functions(layout,assembly,names)
        checks,return_pc=entry_clock_checks(selected)
        clock_copy=selected[span]['instructions']
        getter=selected['ws63_native_llcp_irq_clock_read']['instructions']
        checks['one_existing_raw_copy']=len(_sites(clock_copy,'ws63_native_llcp_irq_clock_read'))==1
        checks['existing_exit_owns_copy']=len(_sites(selected['OsIntConsumeTimeExit']['instructions'],span))==1
        copy_calls=[arg.split()[-1] for _,op,arg in clock_copy if op in ('jal','jal16','call','tail','jalr')]
        getter_calls=[arg.split()[-1] for _,op,arg in getter if op in ('jal','jal16','call','tail','jalr')]
        checks['copy_and_context_only']=copy_calls==['<ws63_native_llcp_irq_clock_read>'] and getter_calls==['<osal_in_interrupt>','<__wrap_memcpy>']
        checks['fixed_getter_extent']=any(op=='li' and arg=='a2,32' for _,op,arg in getter)
        checks['task_output_present']=b'SERVICE_IRQ_ENTRY_CLOCK version=1 ' in (build/'ws63-audio.bin').read_bytes()
        if not all(checks.values()):raise ValueError('IRQ entry-clock linked ABI mismatch: '+repr(checks))
        audit['entry_clock']=dict(version=1,return_pc=return_pc,selected_copy=span,checks=checks,extra_clocks=0)
    if iob_span_policy(m):
        wrapper=f.code('evt_task_gle_iob_start_cbk')
        stages=('ws63_irq_iob_begin','ws63_irq_iob_delegate','ws63_irq_iob_end')
        checks={stage:edge(wrapper,stage) and edge(f.code(stage),'uapi_tcxo_get_us') for stage in stages}
        checks['native_delegate']=edge(wrapper,'native_evt_task_gle_iob_start_cbk')
        checks['cold_report']=b'SERVICE_IRQ_IOB_SPAN version=1 ' in (build/'ws63-audio.bin').read_bytes()
        if not all(checks.values()):raise ValueError('IOB START span linked ABI mismatch: '+repr(checks))
        audit['iob_span']=dict(version=1,checks=checks,clock_reads_per_sample=3)
    return audit

def runtime_dispatch(build,data):
    if len(data)!=100:raise ValueError('exact100B runtime dispatch table required')
    values=[int.from_bytes(data[i:i+4],'little') for i in range(0,100,4)]
    outside_rom=[v for v in values if v and not 0x100000<=v<0x14c000]
    executable=_executable_entries(build) if outside_rom else set()
    if not any(values) or any(v and (v%2 or not (0x100000<=v<0x14c000 or v in executable)) for v in values):raise ValueError('canonical ROM or exact ELF executable function entry required')
    names={}
    for line in (Path(build)/'symbols.txt').read_text().splitlines():
        p=line.split()
        if len(p)>=3 and p[-2] in ('T','t','A'):names.setdefault(int(p[0],16),[]).append(p[-1])
    return dict(dispatch=values,raw_SHA256=hashlib.sha256(data).hexdigest(),entries=[dict(index=i,address=v,aliases=names.get(v,[]),ELF_executable_entry=v in executable) for i,v in enumerate(values)],hardware_provenance=False,full_acceptance=False)

def _executable_entries(build):
    from kernel_context_evidence import image_layout
    return {f['address'] for f in image_layout(Path(build))['functions']}

def iob_spans(data,m,audit,outer):
    """Join one START bracket to the same observed outer IRQ and Host ticket."""
    records=rows(data,'SERVICE_IRQ_IOB_SPAN',IOB_SPAN,subsystem='PCM')
    if not iob_span_policy(m):
        if records:raise ValueError('undeclared IOB START span')
        return {}
    if audit.get('iob_span',{}).get('version')!=1:
        raise ValueError('linked IOB START observer required')
    expected={row['identity']:row for row in outer}
    result={}
    for r in records:
        key=tuple(r[k] for k in OWNER)
        host=expected.pop(key,None)
        if host is None or r['version']!=1 or r['irq']:
            raise ValueError('IOB START span owner mismatch')
        calls,handle,event=(r[k] for k in ('calls','handle','event'))
        begin,delegate,end=(r[k] for k in ('begin_us','delegate_us','end_us'))
        span=None
        if not calls:
            if any((handle,event,begin,delegate,end,r['result'])):
                raise ValueError('empty IOB START span contains values')
            status='NOT_OBSERVED'
        else:
            irq=host['record']
            if (not host['measured'] or not (0<calls<=255 and 0<=handle<65536 and 0<=event<65536) or
                    not irq['begin_us']<=begin<=irq['end_us'] or
                    delegate and not begin<=delegate<=irq['end_us'] or
                    end and not (delegate and delegate<=end<=irq['end_us']) or
                    not end and r['result']):
                raise ValueError('IOB START span outside its original maximum IRQ')
            status='MULTIPLE' if calls>1 else 'COMPLETE' if end else 'PARTIAL'
            if end:
                span=dict(pre_delegate_us=delegate-begin,delegate_and_post_us=end-delegate,
                          wrapper_us=end-begin)
        result[key]=dict(status=status,record=r,wall_us=span)
    if expected:raise ValueError('missing IOB START span rows')
    return result

def observation(data,m,audit):
    selected=policy(m)
    clock_selected=entry_clock_policy(m)
    marker=b'[AUDIOPCM] SERVICE_IRQ_ENTRY_CLOCK '
    if not selected:return dict(selected=False,observation_pass=b'[AUDIOPCM] SERVICE_IRQ_QUEUE ' not in data and
        b'[AUDIOPCM] SERVICE_IRQ_IOB_SPAN ' not in data and marker not in data,full_acceptance=False)
    errors=[];out=[]
    try:
        if audit['version']!=1 or len(audit['dispatch'])!=25:raise ValueError('matching linked queue contract required')
        captured=rows(data,'SERVICE_IRQ_QUEUE',FIELDS,('scope',),subsystem='PCM');expected={}
        for kind,prefix in ((0,'SERVICE_ACCEPT'),(1,'SERVICE_REJECT')):
            maxima=rows(data,prefix+'_IRQ_MAX',MAXIMUM,subsystem='PCM');costs=rows(data,prefix+'_IRQ',COST,subsystem='PCM')
            if len(maxima)!=len(costs) or len(maxima)>4:raise ValueError('bounded original IRQ prefixes required')
            for x,c in zip(maxima,costs):
                key=(kind,x['slot'],x['parent'],x['generation'],x['ticket'])
                if x['version']!=1 or x['irq'] or not 0<=x['slot']<4 or any(not 0<x[k]<2**32 for k in ('parent','generation','ticket')) or key in expected or any(x[k]!=c[k] for k in ('version','slot','parent','generation','ticket','irq')):raise ValueError('original IRQ identity mismatch')
                expected[key]=(x,c)
        if not expected or len(captured)!=len(expected):raise ValueError('complete queue/original IRQ intersection required')
        clock_rows={}
        if clock_selected:
            if audit.get('entry_clock',{}).get('version')!=1:raise ValueError('linked entry-clock evidence required')
            for record in rows(data,'SERVICE_IRQ_ENTRY_CLOCK',ENTRY_CLOCK,subsystem='PCM'):
                owner=tuple(record[k] for k in OWNER)
                if owner not in expected or owner in clock_rows:raise ValueError('IRQ entry-clock owner mismatch')
                clock_rows[owner]=record
            if clock_rows.keys()!=expected.keys():raise ValueError('incomplete IRQ entry-clock records')
        elif marker in data:raise ValueError('undeclared IRQ entry-clock records')
        for v in captured:
            key=tuple(v[k] for k in OWNER);x,c=expected.pop(key)
            if v['version']!=1 or v['irq'] or v['clocks'] or v['scope']!='outer-hook-head-not-dispatch-count' or v['result']!=c['result'] or any(v[k]!=x[k] for k in ('number','handler','begin_us','end_us')):raise ValueError('queue owner/maximum clock mismatch')
            if any(type(n) is not int or not 0<=n<2**32 for k,n in v.items() if k not in ('scope','result','begin_us','end_us')):raise ValueError('typed RV32 queue metadata required')
            gle=x['number']==47 and x['handler']==audit['handler']
            clock={}
            if clock_selected:
                read=clock_rows[key];seq=read['sequence'];first=read['before_us'];last=read['after_us']
                if read['version']!=1 or read['irq']!=0 or not 0<=seq<2**32:
                    raise ValueError('invalid IRQ entry-clock metadata')
                if seq:
                    if not (gle and 0<x['begin_us']<first<=last<=x['end_us']<2**64):
                        raise ValueError('clock pair outside its native outer IRQ')
                elif first or last:raise ValueError('partial IRQ entry-clock observation')
                timing=(dict(before_native_call_us=first-x['begin_us'],native_call_bracket_us=last-first,
                    after_native_call_us=x['end_us']-last) if seq and not x['nested'] else None)
                clock['entry_clock']=dict(record=read,wall_us=timing,
                    nested_window=bool(x['nested']),unique_inner_dispatch_proven=False)
            if not gle:
                if v['state'] or any(v[k] for k in QUEUE):raise ValueError('non-GLE maximum borrowed queue data')
                out.append(dict(identity=key,measured=False,classification='NO_GLE_OUTER_MAXIMUM',record=v,**clock));continue
            if v['state']!=1:raise ValueError('queue bounds/identity changed during IRQ')
            if c['result'] or c['valid']!=1 or x['calls']<1 or x['completed']!=x['calls'] or x['errors'] or x['overflow'] or not 1<=x['depth']<=4 or not 0<c['begin_us']<=x['begin_us']<x['end_us']<=c['end_us']<2**64:
                raise ValueError('original valid outer-IRQ clock interval required')
            cap=v['capacity'];idx=v['index_before']
            if not(0<cap<256 and 0<=idx<cap and 0<=v['index_after']<cap and v['offset']%4==0 and v['head']==0x49010000+v['offset'] and 0<v['em_bytes']<=65536 and v['offset']+cap*8<=v['em_bytes']):raise ValueError('legal EM queue extent required')
            ready=bool(v['word0_before']&0x80000000);typ=(v['word0_before']>>25)&63
            if ready and typ<25:
                if v['callback_before']!=audit['dispatch'][typ] or v['callback_after']!=audit['dispatch'][typ]:raise ValueError('queue dispatch-table identity mismatch')
            elif v['callback_before'] or v['callback_after']:raise ValueError('unready/out-of-table type claims a callback')
            delta=(v['index_after']-idx)%cap;stable=(v['word0_before']&0x7fffffff)==(v['word0_after']&0x7fffffff) and v['word1_before']==v['word1_after']
            category='READY_HEAD_ADVANCED_MODULO' if ready and delta and stable else 'NO_READY_HEAD_AT_ENTRY' if not ready else 'HEAD_OR_INDEX_AMBIGUOUS'
            out.append(dict(identity=key,measured=True,native_type=typ if ready else None,index_advance_modulo=delta,head_content_stable=stable,classification=category,record=v,sole_dispatch_proven=False,full_ring_wrap_excluded=False,whole_IRQ_wall_us=v['end_us']-v['begin_us'],**clock))
        if expected:raise ValueError('missing queue observations')
        spans=iob_spans(data,m,audit,out)
        if spans:
            for row in out:row['iob_start']=spans[row['identity']]
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e))
    return dict(version=1,selected=True,records=out,errors=errors,observation_pass=not errors,extra_clocks=0,
        scope='first bounded accepted/rejected maximum outer-IRQ head snapshots;not each callback cost or unique dispatch count',full_acceptance=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);p.add_argument('--uart',type=Path);p.add_argument('--dispatch-file',type=Path);a=p.parse_args()
    try:
        audit=linked(a.build)
        if a.uart:
            if not a.dispatch_file:raise ValueError('--uart requires matched actual --dispatch-file;ELF table is NOBITS')
            runtime=runtime_dispatch(a.build,a.dispatch_file.read_bytes());audit=dict(audit,dispatch=runtime['dispatch'])
            q=observation(a.uart.read_bytes(),json.loads((a.build/'manifest.json').read_text()),audit);q['runtime_table']=runtime
        else:q=audit
        print(json.dumps(q,indent=2));return 0 if q.get('observation_pass',True) else 1
    except (OSError,ValueError,KeyError,TypeError,AssertionError) as e:print(json.dumps(dict(error=str(e),full_acceptance=False)));return 1
if __name__=='__main__':raise SystemExit(main())
