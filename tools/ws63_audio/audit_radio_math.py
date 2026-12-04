#!/usr/bin/env python3
"""Compile pinned original/current radio math together; no device access."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
from provenance import repository_state
from stack_audit import instructions
from wake_budget_evidence import _reachable, _sites

ROOT=Path(__file__).resolve().parents[2]
REFERENCE='8fde50e69743be492b0372abf59bd31152638780'
COMPONENT='src/application/ws63/ws63_audio'
ABI_TYPES=('audio_radio_reference','audio_radio_instant','audio_radio_task_sample',
    'audio_radio_task_limits','audio_radio_task_window','audio_iob_wire',
    'audio_iob_periodic_budget','audio_iob_periodic_identity','audio_iob_collect_window')
ABI_FUNCTIONS=('radio_project','radio_unproject','radio_task_project','iob_collect_at',
    'iob_collect_select','iob_periodic_measure','iob_periodic_identify')
ABI_CONSTANTS=('AUDIO_RADIO_MASK','AUDIO_RADIO_TICK_US','AUDIO_RADIO_REFERENCE_MAX_AGE_US',
    'AUDIO_RADIO_PROJECTION_MAX_TICKS')
ABI_RESULTS=('AUDIO_OK','AUDIO_E_ARGUMENT','AUDIO_E_UNSUPPORTED','AUDIO_E_DATA',
    'AUDIO_E_STALE','AUDIO_E_BUSY','AUDIO_E_TIMEOUT','AUDIO_E_RESOURCE')


def selected_abi(original,current):
    """Exact selected declarations/constants, not the unrelated public context.

    Both source families compile with THEIR OWN complete header tree. This
    selected contract is checked before cross-calling reference/current objects;
    unrelated APIs are explicitly outside the equivalence claim. Unknown selected
    fields/types/prototypes/enumerators/macros or duplicate definitions fail.
    """
    def contract(headers):
        text='\n'.join(headers.values())
        text=re.sub(r'/\*.*?\*/|//[^\n]*',' ',text,flags=re.S)
        def one(pattern,name):
            matches=re.findall(pattern,text,re.S|re.M)
            if len(matches)!=1:raise ValueError('one selected ABI declaration required: '+name)
            return re.sub(r'\s+',' ',matches[0]).strip()
        r={}
        for name in ABI_TYPES:r[name]=one(r'typedef\s+struct(?:\s+\w+)?\s*\{([^{}]*)\}\s*'+name+r'\s*;',name)
        for short in ABI_FUNCTIONS:
            name='audio_'+short;r[name]=one(r'audio_result\s+'+name+r'\s*(\([^;{}]*\))\s*;',name)
        for name in ABI_CONSTANTS:r[name]=one(r'^#define[ \t]+'+name+r'[ \t]+([^\n]+)',name)
        for name in ABI_RESULTS:r[name]=one(r'\b'+name+r'\s*=\s*([^,}\n]+)',name)
        return r
    before,after=contract(original),contract(current)
    changed=[name for name in before if before[name]!=after[name]]
    if changed:raise ValueError('selected reference/current math ABI changed: '+repr(changed))
    return dict(scope='exact selected math type/prototype/result/macro declarations only; not whole public ABI',
        declarations=before,sha256=hashlib.sha256(json.dumps(before,sort_keys=True).encode()).hexdigest())


def abi_source(contract):
    """Compile actual size/alignment/member offsets against BOTH header trees.

    Selected declarations are simple scalar/nested-struct lists. Reject unknown
    grammar rather than silently omitting a future pointer/array/bit-field.
    The harness compares these arrays before making cross-family API calls.
    """
    values=[]
    for name in ABI_TYPES:
        values+=['sizeof('+name+')','_Alignof('+name+')']
        for declaration in contract['declarations'][name].split(';'):
            if not declaration.strip():continue
            match=re.fullmatch(r'\s*\w+\s+(\w+(?:\s*,\s*\w+)*)\s*',declaration)
            if not match:raise ValueError('unknown selected member declaration: '+name)
            for member in re.split(r'\s*,\s*',match[1]):
                values+=['offsetof('+name+','+member+')','sizeof((('+name+' *)0)->'+member+')']
    values+=['sizeof(audio_result)']
    return ('#include "audio_iob_collect.h"\n'
        '_Static_assert(sizeof(audio_result)==sizeof(int32_t),"math result ABI");\n'
        'const uint64_t *math_abi(size_t *n) { static const uint64_t v[]={'+','.join(values)+
        '};*n=sizeof(v)/sizeof(v[0]);return v;}\n')


def linked_math(assembly,radio_anchor=False,shared_projection=False,opening_reuse=False):
    """Actual selected RV32 divide/zero-branch witnesses, not a cycle bound."""
    def body(name):
        m=re.findall(r'^([0-9a-f]+) <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if len(m)!=1:raise ValueError('missing/ambiguous math function: '+name)
        return instructions(m[0][1])
    def divides(code):
        return [(i,a,arg) for i,(a,op,arg) in enumerate(code) if op in ('jal','jal16','j','j16','call','tail') and re.search(r'<[^>]*(?:div|mod)di3>',arg)]
    if type(radio_anchor) is not bool:raise ValueError('explicit radio anchor selection required')
    if type(shared_projection) is not bool:raise ValueError('explicit shared projection selection required')
    if type(opening_reuse) is not bool or opening_reuse and (shared_projection or not radio_anchor):
        raise ValueError('opening reuse requires the explicit anchor and single-point projection')
    unproject=body('audio_radio_unproject')
    collect=body('audio_iob_collect_project_origin' if opening_reuse else
                 'audio_iob_collect_at_origin' if radio_anchor else 'audio_iob_collect_at')
    task=body('task_project' if shared_projection else 'audio_radio_task_project')
    division=divides(task);zero=[];addresses={a:i for i,(a,_,_) in enumerate(task)}
    if len(division)==1:
        call_index,call_address,_=division[0]
        for i,(at,op,arg) in enumerate(task[:-1]):
            load=re.fullmatch(r'(\w+),4\((\w+)\)',arg)
            if op!='lw' or not load:continue
            branch_at,branch,operand=task[i+1]
            target=re.fullmatch(re.escape(load[1])+r',([0-9a-f]+) <[^>]+>',operand)
            if branch!='beqz' or not target or not i+1<call_index:continue
            index=addresses.get(int(target[1],16),len(task))
            if index+2>=len(task) or call_index+1>=len(task):continue
            z=task[index:index+3];jump=re.fullmatch(r'([0-9a-f]+) <[^>]+>',z[2][2])
            # RV32 returns uint64 division in a0/a1. Zero bypass jumps exactly
            # to its continuation; the nonzero branch is a straight basic block.
            if (z[0][1:]!=('li','a0,0') or z[1][1:]!=('li','a1,0') or z[2][1] not in ('j','j16') or
                not jump or int(jump[1],16)!=task[call_index+1][0] or
                any(p.startswith('b') or p in ('j','j16','jalr','ret','popret','jal','jal16','call') for _,p,_ in task[i+2:call_index])):continue
            alias=[a for a,p,x in task[:i] if p=='mv' and x==load[2]+',a6']
            if not alias:continue
            zero.append(dict(rate_load=at,limits_register=load[2],limits_alias=alias[-1],zero_branch=branch_at,
                zero_block=z[0][0],division=call_address,continuation=int(jump[1],16)))
    checks={'unproject_no_software64_divide':not divides(unproject),'collection_no_software64_divide':not divides(collect),
        'nonzero_rate64_divide_retained':len(division)==1,'explicit_zero_rate_bypass':len(zero)==1}
    if shared_projection:
        checks.update(single_uses_shared_worker=len(_sites(body('audio_radio_task_project'),'task_project'))==1,
            triple_uses_shared_worker=len(_sites(body('audio_radio_task_project3'),'task_project'))==1,
            worker_unprojects_one_sample=len(_sites(task,'audio_radio_unproject'))==1,
            collection_uses_triple=len(_sites(collect,'audio_radio_task_project3'))==1 and
                not _sites(collect,'audio_radio_task_project'))
    if opening_reuse:
        projector='audio_radio_task_project'
        # GCC can share argument reloads with a single in-function leaf thunk.
        # Count its callers, excluding the tail jump already counted below.
        positions={address:i for i,(address,_,_) in enumerate(collect)}
        sites=set(_sites(collect,projector))
        for address,opcode,operand in collect:
            target=re.fullmatch(r'ra,([0-9a-f]+) <audio_iob_collect_project_origin\+0x[0-9a-f]+>',operand)
            if opcode not in ('jal','jal16') or not target or int(target[1],16) not in positions:continue
            start=positions[int(target[1],16)]
            for tail,op,arg in collect[start:start+8]:
                if tail in sites and op in ('j','j16'):
                    sites.add(address)
                    break
                if not (op=='lw' and re.fullmatch(r'a[0-7],\d+\(sp\)',arg) or
                        op=='mv' and re.fullmatch(r'a[0-7],s(?:[0-9]|1[01])',arg)):
                    break
        jump_sites=set(_sites([r for r in collect if r[1] in ('j','j16')],projector))
        checks.update(origin_uses_same_worker=len(_sites(body('audio_iob_collect_at_origin'),'audio_iob_collect_project_origin'))==1,
            collection_uses_single_points=len(sites-jump_sites)==3)
    if not all(checks.values()):raise ValueError('radio math link witness failed: '+repr(checks))
    return dict(scope='selected actual RV32 call and zero-branch witnesses only; NOT all-path cycles, oscillator error, RF or M0-M5 acceptance',
        checks=checks,zero_rate_witness=zero[0],full_acceptance=False,
        **({'shared_projection':True} if shared_projection else {}))


def linked_periodic_math(assembly,build,radio_anchor=False):
    """Exact FUNC/BN1 branch witness, not a cycle/Host response bound."""
    from kernel_context_evidence import image_layout,selected_functions
    if type(radio_anchor) is not bool:raise ValueError('explicit radio anchor selection required')
    identity='audio_iob_periodic_identify_at' if radio_anchor else 'audio_iob_periodic_identify'
    layout=image_layout(build)
    receive=[f['name'] for f in layout['functions'] if re.fullmatch(r'receive_identity(?:\.(?:isra|constprop)\.\d+)*',f['name'])]
    if len(receive)!=1:raise ValueError('one actual named receive identity FUNC/clone required')
    selected=selected_functions(layout,assembly,(identity,receive[0]))
    if receive[0]!='receive_identity':selected['receive_identity']=selected.pop(receive[0])
    code=selected[identity]['instructions']
    if not code or len({a for a,_,_ in code})!=len(code):raise ValueError('unique actual identity instructions required')
    addresses={a:i for i,(a,_,_) in enumerate(code)};entry=code[0][0]
    wide=[a for a,op,arg in code if op in ('jal','jal16','j','j16','call','tail') and
        re.search(r'<(?:__wrap_)?__u(?:div|mod)di3>$',arg)]
    def unchanged(begin,end,register):
        return not any(arg.split(',')[0]==register and not op.startswith('b') and
            op not in ('sw','sh','sb') for a,op,arg in code if a not in (begin,end) and
            _reachable(code,begin,a,{end}) and _reachable(code,a,end,set()))
    measures=_sites(code,'audio_iob_periodic_measure');branches=[]
    for i,(at,op,arg) in enumerate(code[:-1]):
        match=re.fullmatch(r'(\w+),1,([0-9a-f]+) <[^>]+>',arg)
        if op!='beqi' or not match or len(measures)!=1:continue
        register,target=match[1],int(match[2],16);fall=code[i+1][0]
        # The audited budget is four u32s then three u8s: required_new_pdus+18.
        pointers=[(a,int(m[1])) for a,p,x in code if p=='addi' and
            (m:=re.fullmatch(r'a2,sp,(\d+)',x)) and a<measures[0]]
        if len(pointers)!=1 or _reachable(code,entry,measures[0],{pointers[0][0]}) or not unchanged(pointers[0][0],measures[0],'a2'):continue
        loads=[a for a,p,x in code if p=='lbu' and x==register+','+str(pointers[0][1]+18)+'(sp)' and
            measures[0]<a<at and _reachable(code,entry,a,set())]
        if len(loads)!=1 or target not in addresses or len(wide)!=2 or _reachable(code,entry,at,{loads[0]}) or not unchanged(loads[0],at,register):continue
        if any(_reachable(code,entry,a,{at}) or _reachable(code,target,a,set()) or
            not _reachable(code,fall,a,set()) or not unchanged(at,a,register) for a in wide):continue
        arguments=True
        for a in wide:
            prefix=code[max(0,addresses[a]-4):addresses[a]]
            moves=[j for j,(_,p,x) in enumerate(prefix) if (p,x)==('mv','a2,'+register)]
            zeros=[j for j,(_,p,x) in enumerate(prefix) if (p,x)==('li','a3,0')]
            if not moves and not zeros and prefix:
                # GCC can share the four argument moves in one intra-FUNC
                # leaf thunk. Verify its actual bounded body and exact target;
                # symbol presence or an arbitrary pre-call JAL is insufficient.
                _,op,arg=prefix[-1];m=re.fullmatch(r'(?:ra,)?([0-9a-f]+) <[^>]+>',arg)
                target=int(m[1],16) if m else -1;start=addresses.get(target)
                thunk=code[start:start+5] if start is not None else []
                arguments=arguments and bool(op in ('jal','jal16','call') and len(thunk)==5 and
                    thunk[0][1:]==('mv','a2,'+register) and thunk[1][1:]==('li','a3,0') and
                    thunk[2][1]=='mv' and re.fullmatch(r'a0,\w+',thunk[2][2]) and
                    thunk[3][1]=='mv' and re.fullmatch(r'a1,\w+',thunk[3][2]) and thunk[4][1]=='ret' and
                    register not in ('a0','a1','a2','a3'))
            elif len(moves)!=1 or len(zeros)!=1 or any(p not in ('mv','li') for _,p,_ in prefix[min(moves+zeros):]):arguments=False
            elif any(x.split(',')[0] in ('a2','a3') and j not in (moves[0],zeros[0]) for j,(_,_,x) in enumerate(prefix)):arguments=False
        if arguments:branches.append(dict(branch=at,register=register,budget_argument=pointers[0][0],
            required_pdus_load=loads[0],fast=target,wide_fallthrough=fall,wide_calls=wide))
    normalize=[]
    for load,p,arg in code:
        m=re.fullmatch(r'(\w+),125',arg)
        if p!='li' or not m:continue
        reg=m[1];div=[a for a,o,x in code if o=='divu' and x.split(',')[-1]==reg]
        rem=[a for a,o,x in code if o=='remu' and x.split(',')[-1]==reg]
        if len(div)==len(rem)==1 and all(not _reachable(code,entry,a,{load}) and unchanged(load,a,reg) for a in div+rem):
            normalize.append(dict(load=load,register=reg,divide=div[0],remainder=rem[0]))
    checks=dict(actual_receive_calls_identity=len(_sites(selected['receive_identity']['instructions'],identity))==1,
        bn1_bypasses_both_wide_calls=len(branches)==1,normalization_has_dominated_u32_divrem125=len(normalize)==1)
    if not all(checks.values()):raise ValueError('periodic identity selected math witness failed: '+repr(checks))
    return dict(scope='selected actual ELF FUNC/call/argument/branch instructions; sources and independent ABI/equivalence required; not full CFG, CPU/WCET or physical clock proof',
        checks=checks,bn1=branches[0],normalize=normalize[0],selected=selected,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name');a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('new artifact directory name required')
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir(parents=True,exist_ok=False)
    source=ROOT/COMPONENT;commands=[];outputs=[];headers={'reference':{},'current':{}}
    prefix=COMPONENT+'/'
    tracked=subprocess.check_output(['git','ls-tree','-r','--name-only',REFERENCE,'--',
        COMPONENT+'/include',COMPONENT+'/core'],cwd=ROOT,text=True).splitlines()
    for rel in tracked:
        if not rel.endswith('.h'):continue
        relative=rel[len(prefix):];blob=subprocess.check_output(['git','show',REFERENCE+':'+rel],cwd=ROOT)
        target=out/'reference'/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(blob)
        headers['reference'][relative]=blob.decode()
    for folder in ('include','core'):
        for header in (source/folder).glob('*.h'):
            relative=folder+'/'+header.name;target=out/'current'/relative
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(header,target)
            headers['current'][relative]=header.read_text()
    abi=selected_abi(headers['reference'],headers['current'])
    (out/'selected-abi.c').write_text(abi_source(abi))
    for name in ('audio_radio_time.c','audio_iob_collect.c','audio_iob_plan.c'):
        rel=COMPONENT+'/core/'+name;blob=subprocess.check_output(['git','show',REFERENCE+':'+rel],cwd=ROOT)
        (out/'reference/core'/name).write_bytes(blob);shutil.copy2(source/'core'/name,out/'current/core'/name)
    shutil.copy2(source/'tests/radio_math_equivalence.c',out/'harness.c')
    shutil.copy2(__file__,out/'audit_radio_math.py')
    base=['/usr/bin/clang','-std=c11','-O2','-g','-Wall','-Wextra','-Werror','-UNDEBUG',
          '-ffunction-sections','-fdata-sections','-fno-short-enums','-fsanitize=address,undefined','-fno-omit-frame-pointer']
    aliases=[f'-Daudio_{name}=reference_{name}' for name in (*ABI_FUNCTIONS,'iob_plan_build')]
    objects=[]
    for family in ('reference','current'):
        include=['-I'+str(out/family/'include'),'-I'+str(out/family/'core')]
        for name in ('audio_radio_time.c','audio_iob_collect.c','audio_iob_plan.c'):
            obj=out/(family+'-'+name+'.o');objects.append(str(obj))
            commands.append(base+include+(aliases if family=='reference' else [])+
                ['-c',str(out/family/'core'/name),'-o',str(obj)])
        obj=out/(family+'-selected-abi.o');objects.append(str(obj))
        commands.append(base+include+(['-Dmath_abi=reference_math_abi'] if family=='reference' else [])+
            ['-c',str(out/'selected-abi.c'),'-o',str(obj)])
    commands.append(base+['-I'+str(out/'current/include'),'-I'+str(out/'current/core'),
        str(out/'harness.c'),*objects,'-Wl,--gc-sections','-o',str(out/'equivalence')])
    commands.append([str(out/'equivalence')])
    env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0')
    passed=True
    for i,cmd in enumerate(commands):
        r=subprocess.run(cmd,capture_output=True,text=True,env=env,cwd=ROOT)
        (out/f'{i}.log').write_text(r.stdout+r.stderr);outputs.append({'command':cmd,'exit':r.returncode})
        if r.returncode:passed=False;break
    comparison=json.loads((out/f'{len(commands)-1}.log').read_text()) if passed else None
    result={'scope':'original/current Host math equivalence only; NOT timing bound/clock calibration/RF or M0-M5 acceptance',
        'reference_commit':REFERENCE,'repository':repository_state(),'pass':passed,'comparison':comparison,'commands':outputs,
        'selected_abi':abi,'compiled_headers':'separate complete ORIGINAL/CURRENT header trees; selected ABI checked before cross-calls',
        'files':{str(f.relative_to(out)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.rglob('*')) if f.is_file()}}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'pass':passed,'comparison':comparison,'output':str(out)}))
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
