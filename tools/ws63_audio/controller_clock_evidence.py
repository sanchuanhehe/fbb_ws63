#!/usr/bin/env python3
"""Pinned native clock copies, metadata only. Never operate devices or infer RF success."""
import argparse
import json
from pathlib import Path
import re
from kernel_context_evidence import image_layout,selected_functions
from secure_pcm_evidence import _row

ROM_CLOCK=0x136576
RETURN_OFFSET=24
MASK=(1<<30)-1
NAMES=('gle_isr','__wrap_dts_gle_read_cur_clock','ws63_native_llcp_clock_observed',
       'ws63_native_llcp_controller_clock','controller_observe','ws63_service_timing_submit',
       'ws63_service_timing_project','ws63_service_timing_origin')


def audit_selected(selected):
    def body(n):return selected[n]['instructions']
    def sites(n,target):
        return [a for a,o,v in body(n) if o in ('jal','jal16','call','j','j16','tail') and
            re.search(r'<'+re.escape(target)+r'>$',v)]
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
        producer_checks_isr=bool(sites('ws63_native_llcp_clock_observed','osal_in_interrupt')),
        task_observer_uses_copy=bool(sites('controller_observe','ws63_native_llcp_controller_clock')),
        tx_observes_copy=bool(sites('ws63_service_timing_submit','controller_observe')),
        rx_observes_copy=bool(sites('ws63_service_timing_project','controller_observe')),
        tx_still_uses_old_clock=bool(sites('ws63_service_timing_submit','ws63_native_llcp_task_clock_observed')),
        rx_still_uses_old_clock=bool(sites('ws63_service_timing_project','ws63_native_llcp_task_clock')),
        origin_still_uses_old_clock=bool(sites('ws63_service_timing_origin','ws63_native_llcp_task_clock')))
    for name in ('ws63_native_llcp_clock_observed','ws63_native_llcp_controller_clock'):
        checks[name+'_no_direct_radio_alloc_callback_log']=not any(o=='jalr' or re.search(
            r'<[^>]*(?:dts_gle_read|clock_latch|printk|alloc|notify|callback)[^>]*>',v) for _,o,v in body(name))
    if not all(checks.values()):raise ValueError('native clock copy ABI witness failed: '+repr(checks))
    return dict(version=1,scope='selected exact ELF FUNC call sites and literal only; not complete CFG/ROM/IRQ WCET proof',
        expected_return_pc=expected,rom_clock=ROM_CLOCK,checks=checks,execute=False,full_acceptance=False)


def linked_controller_clock(build):
    layout=image_layout(build)
    selected=selected_functions(layout,(build/'linked.asm').read_text(),NAMES)
    result=audit_selected(selected)
    return dict(**result,elf_sha256=layout['elf_sha256'],selected=selected)


SCOPE=('version kind parent generation calls usable empty reference age pair project admission samples capacity '
       'max_age_us max_span_us age_limit_us span_limit_us execute bound_verified irq')
POINT=('version kind slot parent generation ticket result reason valid now_us before_us after_us sequence reference '
       'current_reference local seen stored invalid irq')
REFERENCE=('version kind slot parent generation ticket remote fine reference_generation sequence event local remote_tick '
           'local_fine interval observed_us role irq')


def _records(data,label,fields):
    raw=re.findall(rb'^\[AUDIOPCM\] '+label.encode()+rb' [^\r\n]*\r?$',data,re.M)
    parsed=[_row(v,label,fields,'PCM') for v in raw]
    if len(raw)!=data.count(b'[AUDIOPCM] '+label.encode()+b' ') or any(v is None for v in parsed):
        raise ValueError('malformed/partial '+label)
    return parsed


def observation(data):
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
            if (not ranges(s) or s['version']!=1 or not s['parent'] or s['irq'] or s['execute'] or s['bound_verified'] or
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
    return dict(version=1,scope='bounded paired metadata and aggregate Host copy availability; not used for PCM/r1 decisions',
        scopes=scopes,points=points,references=references,errors=errors,observation_pass=not errors,
        execute=False,physical_bound_verified=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--build',action='store_true')
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('new output path required')
    if a.build:result=linked_controller_clock(a.input)
    elif a.input.is_dir():result={q.name:observation(q.read_bytes()) for q in sorted(a.input.glob('*.uart.bin'))}
    else:result=observation(a.input.read_bytes())
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    if a.build:passed=True
    elif a.input.is_dir():passed=bool(result) and all(v['observation_pass'] for v in result.values())
    else:passed=result['observation_pass']
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
