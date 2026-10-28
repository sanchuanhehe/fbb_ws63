#!/usr/bin/env python3
"""Retain reproducible host test evidence, explicitly separate from RF results."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from provenance import repository_state

ROOT=Path(__file__).resolve().parents[2]


def main():
    p=argparse.ArgumentParser();p.add_argument('name');p.add_argument('--sanitize',action='store_true');a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('new directory name required')
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir(parents=True,exist_ok=False)
    provenance=repository_state()
    source=ROOT/'src/application/ws63/ws63_audio';shutil.copytree(source,out/'source')
    shutil.copy2(__file__,out/'driver.py')
    shutil.copy2(Path(__file__).with_name('provenance.py'),out/'provenance.py')
    env=dict(os.environ,CCACHE_DISABLE='1')
    if a.sanitize:env['ASAN_OPTIONS']='detect_leaks=0'
    commands=[['cmake','-S',str(out/'source'),'-B',str(out/'build'),
               '-DCMAKE_BUILD_TYPE=Debug','-DCMAKE_C_COMPILER=/usr/bin/'+('clang' if a.sanitize else 'gcc'),
               '-DAUDIO_SANITIZERS='+('ON' if a.sanitize else 'OFF')],
              ['cmake','--build',str(out/'build'),'-j4'],
              ['ctest','--test-dir',str(out/'build'),'--output-on-failure','--output-junit',str(out/'tests.xml')]]
    results=[]
    for i,cmd in enumerate(commands):
        proc=subprocess.run(cmd,env=env,capture_output=True,text=True)
        (out/f'{i}.log').write_text(proc.stdout+proc.stderr)
        results.append({'command':cmd,'exit':proc.returncode})
        print(proc.stdout+proc.stderr,end='')
        if proc.returncode:break
    (out/'result.json').write_text(json.dumps({'scope':'HOST MODELS ONLY; no radio/normal negotiation/GT-TE execution',
        'repository':provenance,'pass':all(x['exit']==0 for x in results) and len(results)==3,
        'sanitizers':'ASan+UBSan; LeakSanitizer disabled because runtime ptrace restriction' if a.sanitize else 'none',
        'results':results,'sources':{str(f.relative_to(source)):hashlib.sha256(f.read_bytes()).hexdigest()
                                   for f in source.rglob('*') if f.is_file()}},indent=2)+'\n')
    return results[-1]['exit']


if __name__=='__main__':raise SystemExit(main())
