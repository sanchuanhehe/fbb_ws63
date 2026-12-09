#!/usr/bin/env python3
"""Pinned native clock copies, metadata only. Never operate devices or infer RF success."""
import argparse
import json
from pathlib import Path
import re
from kernel_context_evidence import image_layout,selected_functions
from secure_pcm_evidence import _row
from wake_budget_evidence import _sites

ROM_CLOCK=0x136576
RETURN_OFFSET=24
MASK=(1<<30)-1
NAMES=('gle_isr','__wrap_dts_gle_read_cur_clock','ws63_native_llcp_clock_observed',
       'ws63_native_llcp_controller_clock','controller_observe','ws63_service_timing_submit',
       'ws63_service_timing_project','ws63_service_timing_origin')


def entry_clock_checks(selected):
    def body(n):return selected[n]['instructions']
    def sites(n,target):return _sites(body(n),target)
    code=body('gle_isr');calls=sites('gle_isr','__wrap_dts_gle_read_cur_clock')
    successors=[code[i+1][0] for i,v in enumerate(code[:-1]) if v[0] in calls]
    native=[(a,v) for a,o,v in body('__wrap_dts_gle_read_cur_clock') if
        o in ('jal','jal16','call') and re.search(r'<dts_gle_read_cur_clock>$',v)]
    expected=selected['gle_isr']['address']+RETURN_OFFSET
    wrapper=body('__wrap_dts_gle_read_cur_clock')
    # The pinned compiler emits base literal, +24, compare with incoming ra.
    # Verify the consecutive dataflow, not an unused constant elsewhere. A
    # changed instruction width/relaxation/prologue fails closed. jal16 is not
    # assumed to be2B. See the saved final ELF, not source-only arithmetic.
    gates=[]
    for i in range(2,len(wrapper)):
        _,op,arg=wrapper[i]
        match=re.fullmatch(r'(\w+),ra,[^,]+',arg)
        if op not in ('beq','bne') or not match:continue
        register=match[1];a,b=wrapper[i-2:i]
        if (a[1] in ('l.li','li') and a[2]==register+','+hex(selected['gle_isr']['address']) and
            b[1]=='addi' and b[2]==f'{register},{register},{RETURN_OFFSET}' and
            len(native)==1 and wrapper[i][0]<native[0][0]):gates.append(wrapper[i][0])
    checks=dict(one_original_native_call=len(native)==1 and
        int(native[0][1].split()[0],16)==ROM_CLOCK,
        exact_native_isr_return_pc=len(calls)==1 and successors==[expected],
        wrapper_matches_same_return_pc=len(gates)==1,
        wrapper_checks_isr=bool(sites('__wrap_dts_gle_read_cur_clock','osal_in_interrupt')),
        wrapper_pairs_native_sample=len(sites('__wrap_dts_gle_read_cur_clock','ws63_native_llcp_clock_observed'))==1,
        wrapper_uses_two_tcxo_sites=len(sites('__wrap_dts_gle_read_cur_clock','uapi_tcxo_get_us'))==2,
        producer_checks_isr=bool(sites('ws63_native_llcp_clock_observed','osal_in_interrupt')))
    return checks,expected


def audit_selected(selected,provider=False,*,rx_only=False,split=False):
    if type(rx_only) is not bool or rx_only and provider:raise ValueError("explicit separate RX-only source required")
    if type(provider) is not bool:raise ValueError('explicit provider selection required')
    checks,expected=entry_clock_checks(selected)
    def body(n):return selected[n]['instructions']
    def sites(n,target):return _sites(body(n),target)
    getter='ws63_native_llcp_rx_controller_clock' if split else 'ws63_native_llcp_controller_clock'
    if rx_only:
        checks.update(rx_uses_copy=bool(sites('project_rx_owned',getter)),
            tx_retains_Host_clock=bool(sites('ws63_service_timing_submit','ws63_native_llcp_task_clock')),
            origin_still_uses_old_clock=bool(sites('ws63_service_timing_origin','ws63_native_llcp_task_clock')),
            RX_no_direct_host_latch_or_fallback=not any(o=='jalr' or re.search(r'<[^>]*(?:task_clock|clock_latch|clock_continue|dts_gle_read)[^>]*>',v) for _,o,v in body('project_rx_owned')))
    else:
        checks.update(
            task_observer_uses_copy=bool(sites('controller_observe','ws63_native_llcp_controller_clock')),
            tx_observes_copy=bool(sites('ws63_service_timing_submit','controller_observe')),
            rx_observes_copy=bool(sites('ws63_service_timing_project','controller_observe')),
            tx_still_uses_old_clock=bool(sites('ws63_service_timing_submit','ws63_native_llcp_task_clock_observed')),
            rx_still_uses_old_clock=bool(sites('ws63_service_timing_project','ws63_native_llcp_task_clock')),
            origin_still_uses_old_clock=bool(sites('ws63_service_timing_origin','ws63_native_llcp_task_clock')))
    if provider:
        del checks['tx_still_uses_old_clock'];del checks['rx_still_uses_old_clock']
        for n in ('ws63_service_timing_submit','ws63_service_timing_project','controller_observe'):
            checks[n+'_no_direct_host_latch_or_fallback']=not any(o=='jalr' or re.search(
                r'<[^>]*(?:task_clock|clock_latch|clock_continue|dts_gle_read)[^>]*>',v) for _,o,v in body(n))
    for name in ('ws63_native_llcp_clock_observed',getter):
        checks[name+'_no_direct_radio_alloc_callback_log']=not any(o=='jalr' or re.search(
            r'<[^>]*(?:dts_gle_read|clock_latch|printk|alloc|notify|callback)[^>]*>',v) for _,o,v in body(name))
    if not all(checks.values()):raise ValueError('native clock copy ABI witness failed: '+repr(checks))
    return dict(**({"rx_only_version":1} if rx_only else {}),version=2 if provider else 1,scope='selected exact ELF FUNC call sites and literal only; not complete CFG/ROM/IRQ WCET proof',
        expected_return_pc=expected,rom_clock=ROM_CLOCK,checks=checks,execute=provider or rx_only,full_acceptance=False)


def linked_controller_clock(build,provider=False,*,rx_only=False,split=False):
    layout=image_layout(build)
    names=(NAMES[:4]+('project_rx_owned','ws63_service_timing_submit','ws63_service_timing_origin')) if rx_only else NAMES
    if split:
        if not rx_only:raise ValueError('split clock entry is RX-only')
        names=tuple('ws63_native_llcp_rx_controller_clock' if n==NAMES[3] else n for n in names)
    selected=selected_functions(layout,(build/'linked.asm').read_text(),names)
    result=audit_selected(selected,provider,rx_only=rx_only,split=split)
    return dict(**result,elf_sha256=layout['elf_sha256'],selected=selected)


def linked_last_good(build,*,split=False,strict_tx=False):
    """Sized actual ELF functions, not a claim of runtime eligibility/WCET."""
    layout=image_layout(build)
    strict='ws63_native_llcp_controller_clock'
    rx='ws63_native_llcp_rx_controller_clock' if split else strict
    getter='controller_clock_read' if split else strict
    names=('retained_pair_consistent',getter,
        'ws63_native_llcp_clock_observed','project_rx_owned','rx_retention_report','service_timing_report')
    if split:names+=(rx,)
    if strict_tx:
        if not split:raise ValueError('strict TX audit requires separate clock entries')
        names+=(strict,'tx_timeout_clock')
    actual={}
    for name in names:
        found=[f['name'] for f in layout['functions'] if re.fullmatch(re.escape(name)+r'(?:\.constprop\.\d+)?',f['name'])]
        if len(found)!=1:raise ValueError('one sized last-good FUNC/constprop required: '+name)
        actual[name]=found[0]
    functions=selected_functions(layout,(build/'linked.asm').read_text(),tuple(actual.values()))
    selected={name:functions[target] for name,target in actual.items()}
    canonical={target:name for name,target in actual.items()}
    def edges(name):
        return {canonical.get(m[1],m[1]) for _,op,args in selected[name]['instructions'] if op in ('jal','jal16','call','j','j16','tail')
            for m in [re.search(r'<([^>]+)>$',args)] if m}
    helper=edges('retained_pair_consistent')
    forbidden=re.compile(r'(?i)(?:clock|tcxo|osal|print|alloc|free|native|radio|hci|submit)')
    checks=dict(task_getter_calls_continuity='retained_pair_consistent' in edges(getter),
        producer_never_calls_continuity='retained_pair_consistent' not in edges('ws63_native_llcp_clock_observed'),
        helper_has_no_external_work=not any(forbidden.search(n) for n in helper) and
            not any(op=='jalr' for _,op,_ in selected['retained_pair_consistent']['instructions']),
        cold_report_uses_print='osal_printk' in edges('rx_retention_report') and
            'rx_retention_report' in edges('service_timing_report'),
        hot_paths_never_print=all(not any('print' in n for n in edges(name)) for name in
            (getter,'ws63_native_llcp_clock_observed','project_rx_owned')))
    if split:
        def mode(name,value):
            code=selected[name]['instructions']
            sites=_sites(code,actual[getter])
            values={('li',f'a4,{value}'),('l.li',f'a4,{value}'),
                    ('addi',f'a4,zero,{value}'),('li',f'a4,{value:#x}'),('l.li',f'a4,{value:#x}')}
            if not value:values.add(('mv','a4,zero'))
            return len(sites)==1 and len(code)>=2 and code[1][0]==sites[0] and code[0][1:] in values
        checks.update(rx_uses_retention_entry=rx in edges('project_rx_owned') and strict not in edges('project_rx_owned'),
                      rx_entry_selects_retained=mode(rx,1))
        if strict_tx:
            checks.update(tx_uses_strict_entry=strict in edges('tx_timeout_clock') and rx not in edges('tx_timeout_clock'),
                          tx_entry_disallows_retained=mode(strict,0))
    if not all(checks.values()):raise ValueError('last-good actual instruction routes: '+repr(checks))
    return dict(checks=checks,selected=selected,elf_sha256=layout['elf_sha256'],
        scope='Actual instruction routes only. No calibrated error, eligibility, PCM, ISR WCET or RF proof.',full_acceptance=False)


SCOPE=('version kind parent generation calls usable empty reference age pair project admission samples capacity '
       'max_age_us max_span_us age_limit_us span_limit_us execute bound_verified irq')
POINT=('version kind slot parent generation ticket result reason valid now_us before_us after_us sequence reference '
       'current_reference local seen stored invalid irq')
REFERENCE=('version kind slot parent generation ticket remote fine reference_generation sequence event local remote_tick '
           'local_fine interval observed_us role irq')
STAMP=POINT.replace('ticket','token')


def _records(data,label,fields):
    raw=re.findall(rb'^\[AUDIOPCM\] '+label.encode()+rb' [^\r\n]*\r?$',data,re.M)
    parsed=[_row(v,label,fields,'PCM') for v in raw]
    if len(raw)!=data.count(b'[AUDIOPCM] '+label.encode()+b' ') or any(v is None for v in parsed):
        raise ValueError('malformed/partial '+label)
    return parsed


def stamp_match(s,c,r,parent,stream,token,kind):
    """Explicit provider-v1 witness; c/r retain the actual copied pair/reference.
    Async pair may predate PCM or Host arrival; NOW must still be fresh and
    exact-current-reference. This is not a physical clock error proof.
    """
    try:
        return bool(s and all(type(s.get(k)) is int for k in STAMP.split()) and
            s['version']==1 and s['kind']==kind and s['parent']==parent and s['generation']==stream and
            s['token']==token and s['result']==s['reason']==s['irq']==0 and s['valid']==1 and
            0<s['sequence']<=s['stored'] and s['seen']==s['stored']+s['invalid'] and
            s['reference']==s['current_reference']==r['sequence'] and r['owner']==parent and
            s['before_us']==c['before_us'] and s['after_us']==c['after_us'] and s['local']==c['local_tick'] and
            0<s['before_us']<=s['after_us']<=s['now_us']<2**64 and s['after_us']-s['before_us']<=1000 and
            s['now_us']-s['after_us']<=15000 and 0<r['observed_us']<=s['before_us'] and
            s['now_us']-r['observed_us']<=100000 and s['local']<=MASK and
            all(0<=s[k]<2**32 for k in STAMP.split() if k not in ('result','now_us','before_us','after_us')))
    except (KeyError,TypeError):return False


def observation(data,revision=1):
    if type(revision) is not int or revision not in (1,2):raise ValueError('explicit Controller capture revision1/2 required')
    errors=[];scopes=[];points=[];references=[]
    try:
        scopes=_records(data,'CONTROLLER_CLOCK_SCOPE',SCOPE)
        points=_records(data,'CONTROLLER_CLOCK_POINT',POINT)
        references=_records(data,'CONTROLLER_CLOCK_REFERENCE',REFERENCE)
        if len(scopes)!=2 or [v['kind'] for v in scopes]!=[0,1]:raise ValueError('exact TX/RX scopes required')
        if scopes[0]['parent']!=scopes[1]['parent'] or scopes[0]['generation']!=scopes[1]['generation']:
            raise ValueError('scope generations differ')
        def ranges(v):
            return all(type(x) is int and (-(1<<31)<=x<(1<<31) if k=='result' else
                0<=x<(1<<64) if k.endswith('_us') else 0<=x<(1<<32)) for k,x in v.items())
        for s in scopes:
            if (not ranges(s) or s['version']!=revision or not s['parent'] or s['irq'] or s['execute']!=int(revision==2) or s['bound_verified'] or
                s['capacity']!=4 or s['samples']!=min(4,s['calls']) or
                s['calls']!=sum(s[k] for k in ('usable','empty','reference','age','pair','project','admission')) or
                s['age_limit_us']!=15000 or s['span_limit_us']!=1000 or
                s['max_age_us']>15000 or s['max_span_us']>1000 or
                (not s['usable'] and (s['max_age_us'] or s['max_span_us']))):
                raise ValueError('invalid scope counters/limits')
            if [p['slot'] for p in points if p['kind']==s['kind']]!=list(range(s['samples'])):
                raise ValueError('missing/duplicate bounded first observations')
        if any(p['kind'] not in (0,1,2) for p in points):raise ValueError('unknown observation kind')
        identities=set();valid_ids=set()
        for p in points:
            key=(p['kind'],p['slot'])
            if key in identities:raise ValueError('duplicate point')
            identities.add(key)
            if (not ranges(p) or p['version']!=1 or p['slot']>=4 or p['irq'] or p['parent']!=scopes[0]['parent'] or
                p['reason'] not in range(7) or p['valid'] not in (0,1) or
                bool(p['valid'])!=(p['reason']==0) or bool(p['valid'])!=(p['result']==0) or
                p['stored']+p['invalid']!=p['seen'] or p['sequence']>p['stored']):
                raise ValueError('invalid point identity/result/counters')
            if p['valid']:
                if (not 0<p['before_us']<=p['after_us']<=p['now_us'] or p['after_us']-p['before_us']>1000 or
                    p['now_us']-p['after_us']>15000 or not p['sequence'] or not p['reference'] or
                    p['reference']!=p['current_reference'] or p['local']>MASK):
                    raise ValueError('invalid copied pair/reference/age')
                if revision==2:
                    scope=scopes[1 if p['kind']==1 else 0]
                    if (not scope['usable'] or p['now_us']-p['after_us']>scope['max_age_us'] or
                        p['after_us']-p['before_us']>scope['max_span_us']):
                        raise ValueError('point exceeds provider aggregate observation')
                valid_ids.add(key)
        ref_ids=[]
        for r in references:
            key=(r['kind'],r['slot']);ref_ids.append(key)
            p=next((p for p in points if (p['kind'],p['slot'])==key),None)
            if (not p or key not in valid_ids or not ranges(r) or r['version']!=1 or r['irq'] or
                any(r[k]!=p[k] for k in ('parent','generation','ticket')) or
                r['reference_generation']!=r['parent'] or r['sequence']!=p['reference'] or
                r['role'] not in (0,1) or r['event']>65535 or not 0<r['interval']<=65535 or
                any(r[k]>MASK for k in ('local','remote_tick','remote')) or r['local_fine']>=125 or r['fine']>=125 or
                not 0<r['observed_us']<=p['before_us'] or p['now_us']-r['observed_us']>100000):
                raise ValueError('invalid reference snapshot')
            delta=(p['local']-r['local'])&MASK
            if delta>=(1<<29):delta-=1<<30
            projected=(r['remote_tick']*125+delta*125-r['local_fine'])%((1<<30)*125)
            if divmod(projected,125)!=(r['remote'],r['fine']):raise ValueError('offset projection mismatch')
        if len(ref_ids)!=len(set(ref_ids)) or set(ref_ids)!=valid_ids:raise ValueError('missing/extra copied reference')
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e))
    return dict(version=revision,scope=('bounded paired metadata and aggregate Host copy availability; not used for PCM/r1 decisions' if revision==1 else
        'bounded metadata and aggregate Host copy availability; explicit revision2 uses it for TX/RX projection, not physical calibration'),
        scopes=scopes,points=points,references=references,errors=errors,observation_pass=not errors,
        execute=revision==2,physical_bound_verified=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--build',action='store_true')
    p.add_argument('--provider',action='store_true',help='explicit capture2/provider1 execution, excludes legacy observation interpretation')
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('new output path required')
    if a.build:result=linked_controller_clock(a.input,a.provider)
    elif a.input.is_dir():result={q.name:observation(q.read_bytes(),2 if a.provider else 1) for q in sorted(a.input.glob('*.uart.bin'))}
    else:result=observation(a.input.read_bytes(),2 if a.provider else 1)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    if a.build:passed=True
    elif a.input.is_dir():passed=bool(result) and all(v['observation_pass'] for v in result.values())
    else:passed=result['observation_pass']
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
