#!/usr/bin/env python3
"""Compare actual old/new syncword C; no device access or timing acceptance."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import re
from compiled_evidence import Functions,edge,literal
from provenance import repository_state

ROOT=Path(__file__).resolve().parents[2]
COMPONENT=ROOT/'src/application/ws63/ws63_audio'
CHECKS=('caller_uses_frame0 helper_has_pn_constant helper_no_calls helper_no_runtime_state').split()


def linked(assembly,symbols):
    f=Functions(assembly,symbols);body=f.code('encode_frame0');caller=f.code('audio_iob_syncword_encode')
    start,size,_=next(q for q in f.symbols if q[2]=='encode_frame0')
    def local_jump(op,arg):
        if op!='j' and not op.startswith('b'):return True
        try:return start<=int(arg.split(' <',1)[0].rsplit(',',1)[-1],16)<start+size
        except ValueError:return False
    checks=dict(caller_uses_frame0=edge(caller,'encode_frame0'),
        helper_has_pn_constant=literal(body,0x0dd4259f),
        helper_no_calls=not any(op in ('jal','jal16','call','tail','j16','jalr') or
            op=='jr' and arg!='ra' or not local_jump(op,arg) for _,op,arg in body),
        helper_no_runtime_state=not any(op in ('lw','lh','lhu','lb','lbu','sw','sh','sb') and '(sp)' not in arg for _,op,arg in body))
    if not all(checks.values()):raise ValueError('frame0 RV32 math boundary changed '+repr(checks))
    return dict(version=1,checks=checks,helper_instructions=len(body),
        scope='selected frame0 helper direct instructions only; caller validation and byte semantics require C tests; not whole CFG, RV32 execution or WCET',hardware_execution=False,full_acceptance=False)


def linked_validation(assembly,symbols):
    """Exact pure helper's instruction graph; no cycle,call or runtime state.

    This does not establish the complete caller/ISR CFG, microarchitecture cost
    or a physical clock bound. Actual-C equivalence is independently required.
    """
    f=Functions(assembly,symbols);body=f.code('validate_frame0_word',part=True)
    labels=[q for q in f.symbols if q[2]=='validate_frame0_word' or q[2].startswith('validate_frame0_word.')]
    start,size,label=labels[0];caller=f.code('validate_words',part=True)
    nodes={at:i for i,(at,_,_) in enumerate(body)};graph={at:[] for at in nodes}
    valid=True
    for i,(at,op,arg) in enumerate(body):
        if op in ('ret','popret') or op=='jr' and arg=='ra':continue
        if op in ('jal','jal16','jalr','call','tail','jr','ecall','ebreak'):valid=False;continue
        branch=op.startswith('b') and '<' in arg
        if branch or op in ('j','j16'):
            try:target=int(arg.split(' <',1)[0].rsplit(',',1)[-1],16)
            except ValueError:valid=False;continue
            if target not in nodes:valid=False
            else:graph[at].append(target)
            if not branch:continue
        if i+1<len(body):graph[at].append(body[i+1][0])
        else:valid=False
    visited=set();active=set()
    def visit(at):
        if at in active:return False
        if at in visited:return True
        active.add(at)
        if not all(visit(n) for n in graph[at]):return False
        active.remove(at);visited.add(at);return True
    # Inspect every sized instruction,including unreachable fragments,so an
    # unrecognized embedded loop cannot be excused by one entry-path witness.
    acyclic=valid and all(visit(at) for at in nodes)
    checks=dict(validation_calls_pure_word_helper=edge(caller,label),helper_no_calls_or_cycles=acyclic,
        helper_no_runtime_state=not any(op in ('lw','lh','lhu','lb','lbu','sw','sh','sb','ld','sd') and '(sp)' not in arg for _,op,arg in body))
    if not all(checks.values()):raise ValueError('parallel word validation boundary changed '+repr(checks))
    return dict(version=1,checks=checks,helper=dict(address=start,size=size,name=label,instructions=len(body)),
        scope='exact sized pure word-helper direct instruction graph only; independent host C needed for semantics; not full caller/IRQ, RV32 execution,performance or WCET',
        hardware_execution=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('before',type=Path);p.add_argument('name')
    a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('fresh artifact directory required')
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir(exist_ok=False)
    for src,name in ((a.before,'before.c'),(COMPONENT/'core/audio_iob_syncword.c','after.c'),
        (COMPONENT/'core/audio_iob_syncword.h','audio_iob_syncword.h'),(COMPONENT/'include/ws63_audio.h','ws63_audio.h'),
        (COMPONENT/'tests/test_iob_syncword_equivalence.c','equivalence.c'),(COMPONENT/'tests/test_iob_syncword.c','vectors.c')):
        shutil.copy2(src,out/name)
    shutil.copy2(__file__,out/'driver.py')
    flags=['/usr/bin/clang','-std=c11','-O2','-Wall','-Wextra','-Werror','-Wconversion','-Wshadow',
        '-UNDEBUG','-fsanitize=address,undefined','-fno-omit-frame-pointer','-I',str(out)]
    commands=[[*flags,'-Daudio_iob_syncword_encode=old_encode','-Daudio_iob_syncword_validate=old_validate',
        '-Daudio_iob_syncword_encode_validated=old_checked','-c',str(out/'before.c'),'-o',str(out/'before.o')],
        [*flags,'-c',str(out/'after.c'),'-o',str(out/'after.o')],
        [*flags,str(out/'equivalence.c'),str(out/'before.o'),str(out/'after.o'),'-o',str(out/'equivalence')],
        [*flags,str(out/'vectors.c'),str(out/'after.o'),'-o',str(out/'vectors')],
        [str(out/'vectors')],[str(out/'equivalence')]]
    env=dict(os.environ);env.pop('ASAN_OPTIONS',None);env.pop('LSAN_OPTIONS',None)
    results=[];state=repository_state()
    for i,cmd in enumerate(commands):
        with (out/f'{i}.log').open('wb') as f:r=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,env=env)
        results.append(dict(command=cmd,exit=r.returncode))
        report=dict(repository=state,results=results,
            source_hashes={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.iterdir() if f.suffix in ('.c','.h')},
            sanitizers='ASan/UBSan/default LSan',scope='actual host C differential plus512 independent-derived vectors; no device, RV32 execution, performance or RF proof',full_acceptance=False)
        report['pass']=len(results)==len(commands) and all(q['exit']==0 for q in results)
        (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
        print(i,r.returncode,flush=True)
        if r.returncode:return 1
    return 0


if __name__=='__main__':raise SystemExit(main())
