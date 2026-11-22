"""Per-STOP source phase populations from existing local stamps, not CPU/RF causes."""
import re
from secure_pcm_evidence import _row
PHASES=('due_to_generation_entry','generation','generated_to_Host','Host_to_flush','flush','flush_to_Host_exit')
BINS=((0,0),(1,249),(250,499),(500,999),(1000,1999),(2000,3999),(4000,7999),(8000,2**64-1))


def policy(build):
    v=build.get('pcm_source_distribution_version',0)
    if type(v) is not int or v not in (0,1):raise ValueError('typed source distribution version0/1 required')
    if v and any(type(build.get(k)) is not int or build[k]!=n for k,n in (
        ('pcm_body_restart_version',1),('pcm_relay_source_version',1),('pcm_post_phase_version',1),('pcm_source_job_version',2))):
        raise ValueError('source distribution requires existing retained relay/post-phase owner')
    return v


def observation(data,windows,transport,version):
    if type(version) is not int or version not in (0,1):raise ValueError('typed source distribution version0/1 required')
    tags=('CYCLE_SOURCE_BUDGET','CYCLE_SOURCE_PHASE')
    if not version:return dict(selected=False,observation_pass=not any(data.count(b'[AUDIOPCM] '+t.encode()+b' ') for t in tags),full_acceptance=False)
    def rows(tag,fields):
        lines=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\r\n]+\r?\n',data,re.M)
        if len(lines)!=data.count(b'[AUDIOPCM] '+tag.encode()+b' '):raise ValueError('malformed '+tag)
        out=[_row(x,tag,fields,'PCM') for x in lines]
        if any(not v or set(v)!=set(fields.split())|{'scope'} for v in out):raise ValueError('unexpected fields '+tag)
        return out
    errors=[];records=[]
    try:
        budgets=rows(tags[0],'version index parent generation result jobs complete partial invalid saturated total_us irq')
        phases=rows(tags[1],'version index parent generation phase count sum_us min_us max_us b0 b1 b2 b3 b4 b5 b6 b7 irq')
        sources=rows('CYCLE_SOURCE','version index generation generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors irq')
        if len(windows)!=2 or len(transport)!=2 or len(budgets)!=2 or len(phases)!=12 or len(sources)!=2:raise ValueError('two STOP populations/six phases required')
        for i,(b,w,t,s) in enumerate(zip(budgets,windows,transport,sources)):
            expected=dict(version=1,index=i,parent=w['parent'],generation=w['generation'],result=0,invalid=0,saturated=0,irq=0)
            if any(b[k]!=v for k,v in expected.items()) or b['scope']!='due-to-Host-exit-existing-stamps':raise ValueError('source owner/result mismatch')
            if s['version']!=2 or s['scope']!='actual-generation-completion-local' or s['index']!=i or s['generation']!=b['generation'] or s['irq'] or s['clock_errors'] or b['jobs']!=s['generated']:raise ValueError('source generation population mismatch')
            if b['jobs']!=b['complete']+b['partial']+b['invalid'] or b['jobs']<t['tx_attempts']:raise ValueError('job partition mismatch')
            for k,v in b.items():
                if k not in ('scope',) and (type(v) is not int or not 0<=v<(2**64 if k=='total_us' else 2**32)):raise ValueError('typed source range')
            selected=phases[i*6:i*6+6]
            for phase,p in enumerate(selected):
                if any(p[k]!=v for k,v in dict(version=1,index=i,parent=b['parent'],generation=b['generation'],phase=phase,count=b['complete'],irq=0).items()) or p['scope']!='local-wall-not-CPU-or-IRQ-cause':raise ValueError('phase owner/order mismatch')
                for k,v in p.items():
                    if k!='scope' and (type(v) is not int or not 0<=v<(2**64 if k in ('sum_us','min_us','max_us') else 2**32)):raise ValueError('typed phase range')
                bins=[p['b'+str(n)] for n in range(8)]
                if sum(bins)!=p['count']:raise ValueError('phase histogram count')
                if p['count']:
                    occupied=[n for n,v in enumerate(bins) if v]
                    slot=lambda n:next(j for j,(lo,hi) in enumerate(BINS) if lo<=n<=hi)
                    if not p['min_us']<=p['max_us'] or slot(p['min_us'])!=occupied[0] or slot(p['max_us'])!=occupied[-1]:raise ValueError('phase extrema/bin mismatch')
                    if not p['min_us']*p['count']<=p['sum_us']<=p['max_us']*p['count']:raise ValueError('phase mean bounds')
                    if not sum(n*BINS[j][0] for j,n in enumerate(bins))<=p['sum_us']<=sum(n*BINS[j][1] for j,n in enumerate(bins)):raise ValueError('phase weighted bins')
                elif any(p[k] for k in ('sum_us','min_us','max_us')):raise ValueError('invented empty phase')
            if sum(p['sum_us'] for p in selected)!=b['total_us']:raise ValueError('exhaustive phase sum mismatch')
            records.append(dict(budget=b,phases=selected))
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e))
    return dict(version=1,selected=True,records=records,errors=errors,observation_pass=not errors,
        complete_population=not errors and all(x['budget']['jobs']==x['budget']['complete'] for x in records),
        phase_names=PHASES,bins_us=BINS,scope='all recorded source jobs per STOP; local wall including IRQ/preemption,not per-SDU refusal/RF cause or latency bound',full_acceptance=False)


def linked(build):
    """Actual sized ELF call witnesses, not complete CFG/IRQ/WCET proof."""
    from pathlib import Path
    from kernel_context_evidence import image_layout,selected_functions
    build=Path(build);layout=image_layout(build);asm=(build/'linked.asm').read_text()
    wanted=('source_distribution_finish','source_host_leave','ws63_native_work_source_distribution_read')
    names=[]
    for name in wanted:
        found=[v['name'] for v in layout['functions'] if re.fullmatch(re.escape(name)+r'(?:\.(?:isra|constprop|part)\.\d+)?',v['name'])]
        if len(found)!=1:raise ValueError('one actual source distribution FUNC required: '+name)
        names.append(found[0])
    bodies=selected_functions(layout,asm,tuple(names));record=bodies[names[0]];leave=bodies[names[1]];read=bodies[names[2]]
    def calls(body):return [(a,args) for a,op,args in body['instructions'] if op in ('jal','jal16','call','tail','j','j16') and re.search(r'<[^>]+>$',args)]
    allowed=[]
    for at,arg in calls(record):
        m=re.search(r'<([^>]+)>$',arg);name=m[1]
        if name.startswith(names[0]+'+') or name=='source_distribution_bin':allowed.append(dict(address=at,target=name))
        else:raise ValueError('unexpected source record call: '+arg)
    checks=dict(actual_return_records=any(re.search('<'+re.escape(names[0])+'>$',arg) for _,arg in calls(leave)),
        record_no_indirect=not any(op in ('jalr','jr') and args!='ra' for _,op,args in record['instructions']),
        record_no_clock_alloc_output=not any(re.search(r'(tcxo|printk|alloc|Event|native_tx)',arg) for _,arg in calls(record)),
        read_no_clock_alloc_output=not any(re.search(r'(tcxo|printk|alloc|Event|native_tx)',arg) for _,arg in calls(read)))
    if not all(checks.values()):raise ValueError('source distribution call witness failed: '+repr(checks))
    return dict(scope='selected actual ELF record/getter/return witnesses only; source timestamps precede added bookkeeping,not full CFG/latency bound',checks=checks,
        functions={n:{k:bodies[n][k] for k in ('address','size')} for n in names},allowed_record_edges=allowed,full_acceptance=False)
