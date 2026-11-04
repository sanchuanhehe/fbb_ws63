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

ROOT=Path(__file__).resolve().parents[2]
REFERENCE='8fde50e69743be492b0372abf59bd31152638780'
COMPONENT='src/application/ws63/ws63_audio'
ADDITIVE_HEADERS={
    'audio_iob_budget.h':'fb50188b23729b865dce3638dd797077aef27af2b92d7c424a7920efccbbd0e3',
    'audio_iob_collect.h':'994c6e0d4aa80b143bfc38733315ff8405067e3a3043e925a94e2fd53a5d580b'}
ADDITIVE_GUARDS={'audio_ws63_profile.h':b'#if defined(WS63_AUDIO_PCM_SOURCE_BUDGET) && !defined(WS63_AUDIO_PCM_SERVICE_TIMING)\n#error "Source budget placement requires the isolated conditional service timing path"\n#endif\n'}


def header_extension(name,original,current):
    """Permit only pinned additions/new-mode guard; existing ABI stays exact.

    Compile both instances with ORIGINAL headers. The two reviewed additions
    contain new independent types/prototypes and an exact guard for the new
    isolated mode, no replacement definitions or macros affecting an old
    type/API. Unknown suffix/prefix changes fail.
    """
    if current==original:return None
    guard=ADDITIVE_GUARDS.get(name)
    if guard and current.count(guard)==1 and current.replace(guard,b'',1)==original:
        return hashlib.sha256(guard).hexdigest()
    end=b'#endif\n'
    if not original.endswith(end) or not current.endswith(end):raise ValueError('header guard changed: '+name)
    prefix=original[:-len(end)]
    if not current.startswith(prefix):raise ValueError('reference/current header ABI changed: '+name)
    suffix=current[len(prefix):-len(end)];sha=hashlib.sha256(suffix).hexdigest()
    if ADDITIVE_HEADERS.get(name)!=sha:raise ValueError('unreviewed header addition: '+name)
    return sha


def linked_math(assembly):
    """Actual selected RV32 divide/zero-branch witnesses, not a cycle bound."""
    def body(name):
        m=re.findall(r'^([0-9a-f]+) <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if len(m)!=1:raise ValueError('missing/ambiguous math function: '+name)
        return instructions(m[0][1])
    def divides(code):
        return [(i,a,arg) for i,(a,op,arg) in enumerate(code) if op in ('jal','jal16','j','j16','call','tail') and re.search(r'<[^>]*(?:div|mod)di3>',arg)]
    unproject=body('audio_radio_unproject');collect=body('audio_iob_collect_at');task=body('audio_radio_task_project')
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
    if not all(checks.values()):raise ValueError('radio math link witness failed: '+repr(checks))
    return dict(scope='selected actual RV32 call and zero-branch witnesses only; NOT all-path cycles, oscillator error, RF or M0-M5 acceptance',
        checks=checks,zero_rate_witness=zero[0],full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name');a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('new artifact directory name required')
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir(parents=True,exist_ok=False)
    source=ROOT/COMPONENT;commands=[];outputs=[];extensions={}
    for folder in ('include','core'):
        for header in (source/folder).glob('*.h'):
            target=out/folder/header.name;target.parent.mkdir(exist_ok=True)
            blob=subprocess.check_output(['git','show',REFERENCE+':'+str(header.relative_to(ROOT))],cwd=ROOT)
            extension=header_extension(header.name,blob,header.read_bytes())
            if extension:
                extensions[str(header.relative_to(source))]=extension
                current=out/'additive-headers'/folder/header.name;current.parent.mkdir(parents=True,exist_ok=True)
                current.write_bytes(header.read_bytes())
            target.write_bytes(blob)
    for name in ('audio_radio_time.c','audio_iob_collect.c','audio_iob_plan.c'):
        rel=COMPONENT+'/core/'+name;blob=subprocess.check_output(['git','show',REFERENCE+':'+rel],cwd=ROOT)
        old=out/'reference'/name;old.parent.mkdir(exist_ok=True);old.write_bytes(blob)
        shutil.copy2(source/'core'/name,out/'core'/name)
    if (out/'core/audio_iob_plan.c').read_bytes()!=(out/'reference/audio_iob_plan.c').read_bytes():
        raise ValueError('shared periodic parser changed; reference must be compiled separately')
    shutil.copy2(source/'tests/radio_math_equivalence.c',out/'harness.c')
    shutil.copy2(__file__,out/'audit_radio_math.py')
    base=['/usr/bin/clang','-std=c11','-O2','-g','-Wall','-Wextra','-Werror','-UNDEBUG',
          '-ffunction-sections','-fdata-sections','-fsanitize=address,undefined','-fno-omit-frame-pointer',
          '-I'+str(out/'include'),'-I'+str(out/'core')]
    aliases=[f'-Daudio_{name}=reference_{name}' for name in ('radio_project','radio_unproject','radio_task_project','iob_collect_at','iob_collect_select')]
    objects=[]
    for folder,names in [('reference',('audio_radio_time.c','audio_iob_collect.c')),('core',('audio_radio_time.c','audio_iob_collect.c','audio_iob_plan.c'))]:
        for name in names:
            obj=out/(folder+'-'+name+'.o');objects.append(str(obj))
            commands.append(base+(aliases if folder=='reference' else [])+['-c',str(out/folder/name),'-o',str(obj)])
    commands.append(base+[str(out/'harness.c'),*objects,'-Wl,--gc-sections','-o',str(out/'equivalence')])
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
        'reviewed_additive_headers':extensions,'compiled_headers':'unchanged ORIGINAL headers for both instances',
        'files':{str(f.relative_to(out)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.rglob('*')) if f.is_file()}}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'pass':passed,'comparison':comparison,'output':str(out)}))
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
