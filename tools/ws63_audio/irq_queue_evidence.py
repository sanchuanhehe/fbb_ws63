"""Read-only maximum outer-IRQ head snapshots, not dispatch count/CPU/RF proof."""
import argparse,hashlib,json,re
from pathlib import Path
from empty_update_evidence import rows
from compiled_evidence import Functions,edge

FIELDS='version kind slot parent generation ticket result number handler begin_us end_us state head offset em_bytes capacity index_before index_after word0_before word1_before word0_after word1_after callback_before callback_after clocks scope irq'.split()
QUEUE='head offset em_bytes capacity index_before index_after word0_before word1_before word0_after word1_after callback_before callback_after'.split()
MAXIMUM='version slot parent generation ticket calls completed nested depth errors overflow number handler begin_us end_us irq'.split()
COST='version slot parent generation ticket result valid begin_us end_us total_us irq'.split()

def policy(m):
    v=m.get('pcm_irq_queue_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed IRQ queue revision0/1 required')
    if v and any(type(m.get(k)) is not int or m[k]!=1 for k in ('pcm_normal_stop_version','pcm_body_psk4m_version','pcm_tx_reject_cost_version','pcm_tx_irq_cost_version','pcm_tx_native_frontier_version')):
        raise ValueError('IRQ queue requires current normal STOP PSK4M and existing frontier/IRQ owner')
    return v

def linked(build):
    from prepare_overlay import LIB,PIN
    from kernel_context_evidence import image_layout
    from native_prepare_evidence import section_bytes
    build=Path(build);m=json.loads((build/'manifest.json').read_text());assert policy(m)==1
    if hashlib.sha256(LIB.read_bytes()).hexdigest()!=PIN:raise ValueError('Controller identity changed')
    for n in ('ws63-audio.elf','symbols.txt','linked.asm'):
        if hashlib.sha256((build/n).read_bytes()).hexdigest()!=m['files'][n]['sha256']:raise ValueError('linked identity mismatch')
    assembly=(build/'linked.asm').read_text();symbols=(build/'symbols.txt').read_text();f=Functions(assembly,symbols)
    def address(name):
        found=re.findall(r'^([0-9a-f]+)(?:\s+[0-9a-f]+)?\s+[A-Za-z]\s+'+re.escape(name)+r'$',symbols,re.M)
        if len(found)!=1:raise ValueError('one actual symbol required: '+name)
        return int(found[0],16)
    functions={}
    for name in ('irq_queue_before','irq_queue_after','OsIntConsumeTimeEnter','OsIntConsumeTimeExit','service_irq_queue_report'):
        found=[s for s in f.symbols if s[2]==name or s[2].startswith(name+'.')]
        if len(found)!=1:raise ValueError('one sized queue/IRQ function required: '+name)
        addr,size,label=found[0];code=f.code(label);functions[name]=dict(address=addr,size=size)
        clocks=sum(op in ('jal','jal16','call','j','j16','tail') and 'uapi_tcxo_get_us>' in arg for _,op,arg in code)
        if clocks!=(1 if name in ('OsIntConsumeTimeEnter','OsIntConsumeTimeExit') else 0):raise ValueError('IRQ clock count changed')
        if name.startswith('irq_queue_') and any(op in ('jal','jal16','call','jalr','j16','tail') for _,op,_ in code):
            raise ValueError('unexpected external work in queue peek')
    if not any(edge(f.code(n),t) for n in (s[2] for s in f.symbols if s[2]=='OsIntConsumeTimeEnter') for t in (s[2] for s in f.symbols if s[2].startswith('irq_queue_before'))):raise ValueError('queue entry hook missing')
    if not any(edge(f.code(n),t) for n in (s[2] for s in f.symbols if s[2]=='OsIntConsumeTimeExit') for t in (s[2] for s in f.symbols if s[2].startswith('irq_queue_after'))):raise ValueError('queue exit hook missing')
    gle=f.code('gle_isr')
    if not any(op=='andi' and arg=='s2,a2,63' for _,op,arg in gle) or not any(op=='lw' and arg=='a2,0(s0)' for _,op,arg in gle) or not any(op=='jalr' and arg=='a5' for _,op,arg in gle):raise ValueError('pinned native dispatcher contract changed')
    table=address('g_gle_isr_process_tbl');layout=image_layout(build);sections=[s for s in layout['sections'] if s['address']<=table<table+100<=s['address']+s['size'] and 'A' in s['flags']]
    if len(sections)!=1:raise ValueError('bounded actual25-slot dispatcher table required')
    s=sections[0];data=section_bytes((build/'ws63-audio.elf').read_bytes(),s)[table-s['address']:table-s['address']+100]
    return dict(version=1,ELF_SHA256=m['files']['ws63-audio.elf']['sha256'],Controller_SHA256=PIN,handler=address('dts_osal_gle_isr'),table=table,dispatch=[int.from_bytes(data[i:i+4],'little') for i in range(0,100,4)],functions=functions,
        scope='actual bounded code/table and no-extra-clock witnesses,not complete CFG/native execution/dispatch count/WCET',full_acceptance=False)

def observation(data,m,audit):
    selected=policy(m)
    if not selected:return dict(selected=False,observation_pass=b'[AUDIOPCM] SERVICE_IRQ_QUEUE ' not in data,full_acceptance=False)
    errors=[];out=[]
    try:
        if audit['version']!=1 or len(audit['dispatch'])!=25:raise ValueError('matching linked queue contract required')
        captured=rows(data,'SERVICE_IRQ_QUEUE',FIELDS,('scope',),subsystem='PCM');expected={}
        for kind,prefix in ((0,'SERVICE_ACCEPT'),(1,'SERVICE_REJECT')):
            maxima=rows(data,prefix+'_IRQ_MAX',MAXIMUM,subsystem='PCM');costs=rows(data,prefix+'_IRQ',COST,subsystem='PCM')
            if len(maxima)!=len(costs) or len(maxima)>4:raise ValueError('bounded original IRQ prefixes required')
            for x,c in zip(maxima,costs):
                key=(kind,x['slot'],x['parent'],x['generation'],x['ticket'])
                if key in expected or any(x[k]!=c[k] for k in ('version','slot','parent','generation','ticket','irq')):raise ValueError('original IRQ identity mismatch')
                expected[key]=(x,c)
        if not expected or len(captured)!=len(expected):raise ValueError('complete queue/original IRQ intersection required')
        for v in captured:
            key=tuple(v[k] for k in ('kind','slot','parent','generation','ticket'));x,c=expected.pop(key)
            if v['version']!=1 or v['irq'] or v['clocks'] or v['scope']!='outer-hook-head-not-dispatch-count' or v['result']!=c['result'] or any(v[k]!=x[k] for k in ('number','handler','begin_us','end_us')):raise ValueError('queue owner/maximum clock mismatch')
            if any(type(n) is not int or not 0<=n<2**32 for k,n in v.items() if k not in ('scope','result','begin_us','end_us')):raise ValueError('typed RV32 queue metadata required')
            gle=x['number']==47 and x['handler']==audit['handler']
            if not gle:
                if v['state'] or any(v[k] for k in QUEUE):raise ValueError('non-GLE maximum borrowed queue data')
                out.append(dict(identity=key,measured=False,classification='NO_GLE_OUTER_MAXIMUM',record=v));continue
            if v['state']!=1:raise ValueError('queue bounds/identity changed during IRQ')
            cap=v['capacity'];idx=v['index_before']
            if not(0<cap<256 and 0<=idx<cap and 0<=v['index_after']<cap and v['offset']%4==0 and v['head']==0x49010000+v['offset'] and 0<v['em_bytes']<=65536 and v['offset']+cap*8<=v['em_bytes']):raise ValueError('legal EM queue extent required')
            ready=bool(v['word0_before']&0x80000000);typ=(v['word0_before']>>25)&63
            if ready and typ<25:
                if v['callback_before']!=audit['dispatch'][typ] or v['callback_after']!=audit['dispatch'][typ]:raise ValueError('queue dispatch-table identity mismatch')
            elif v['callback_before'] or v['callback_after']:raise ValueError('unready/out-of-table type claims a callback')
            delta=(v['index_after']-idx)%cap;stable=(v['word0_before']&0x7fffffff)==(v['word0_after']&0x7fffffff) and v['word1_before']==v['word1_after']
            category='READY_HEAD_ADVANCED_MODULO' if ready and delta and stable else 'NO_READY_HEAD_AT_ENTRY' if not ready else 'HEAD_OR_INDEX_AMBIGUOUS'
            out.append(dict(identity=key,measured=True,native_type=typ if ready else None,index_advance_modulo=delta,head_content_stable=stable,classification=category,record=v,sole_dispatch_proven=False,full_ring_wrap_excluded=False,whole_IRQ_wall_us=v['end_us']-v['begin_us']))
        if expected:raise ValueError('missing queue observations')
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e))
    return dict(version=1,selected=True,records=out,errors=errors,observation_pass=not errors,extra_clocks=0,
        scope='first bounded accepted/rejected maximum outer-IRQ head snapshots;not each callback cost or unique dispatch count',full_acceptance=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);p.add_argument('--uart',type=Path);a=p.parse_args()
    try:
        audit=linked(a.build);q=observation(a.uart.read_bytes(),json.loads((a.build/'manifest.json').read_text()),audit) if a.uart else audit
        print(json.dumps(q,indent=2));return 0 if q.get('observation_pass',True) else 1
    except (OSError,ValueError,KeyError,TypeError,AssertionError) as e:print(json.dumps(dict(error=str(e),full_acceptance=False)));return 1
if __name__=='__main__':raise SystemExit(main())
