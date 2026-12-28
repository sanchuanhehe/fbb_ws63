#!/usr/bin/env python3
"""Retain reproducible host test evidence, explicitly separate from RF results."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from provenance import repository_state

ROOT=Path(__file__).resolve().parents[2]


def main():
    p=argparse.ArgumentParser();p.add_argument('name');p.add_argument('--sanitize',action='store_true')
    p.add_argument('--day-model',action='store_true',help='also simulate every PCM frame of24h per node; no devices or wall-clock24h claim')
    p.add_argument('--pool-1440',action='store_true',help='compile every host model with the1440B fixed storage ABI; no extra codec/radio capability')
    p.add_argument('--temporary-build',action='store_true',help='task-owned /tmp build, removed only after success; retain source/logs/JUnit in artifacts and failed builds for diagnosis')
    a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('new directory name required')
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir(parents=True,exist_ok=False)
    provenance=repository_state()
    source=out/'source'
    shutil.copytree(ROOT/'src/application/ws63/ws63_audio',source)
    sdk=out/'sdk-headers';sdk.mkdir()
    inputs=[ROOT/'src/include/errcode.h']+[ROOT/'src/include/middleware/services/bts/sle'/n for n in
        ('sle_common.h','sle_ssap_stru.h','sle_ssap_client.h','sle_ssap_server.h','sle_errcode.h',
         'sle_connection_manager.h','sle_device_discovery.h','sle_low_latency.h')]
    inputs += [ROOT/'src'/name for name in (
        'drivers/drivers/driver/security_unified/kapi/include/kapi_km.h',
        'drivers/drivers/hal/security_unified/hal_cipher/include/common_include/crypto_km_struct.h',
        'middleware/utils/common_headers/native/td_type.h',
        'include/driver/security_unified/cipher.h',
        'include/driver/security_unified/km.h',
        'include/driver/security_unified/security_sha256.h')]
    for header in inputs:shutil.copy2(header,sdk/header.name)
    # Record exactly what CMake will consume. A parallel edit of the working
    # tree during compilation must not change the attribution of the result.
    source_hashes={str(f.relative_to(source)):hashlib.sha256(f.read_bytes()).hexdigest()
                   for f in source.rglob('*') if f.is_file()}
    sdk_hashes={str(f.relative_to(ROOT)):hashlib.sha256((sdk/f.name).read_bytes()).hexdigest()
                for f in inputs}
    shutil.copy2(__file__,out/'driver.py')
    shutil.copy2(Path(__file__).with_name('provenance.py'),out/'provenance.py')
    env=dict(os.environ,CCACHE_DISABLE='1')
    if a.sanitize:env['ASAN_OPTIONS']='detect_leaks=0'
    build=Path(tempfile.mkdtemp(prefix='ws63-audio-host-',dir='/tmp')) if a.temporary_build else out/'build'
    commands=[['cmake','-S',str(out/'source'),'-B',str(build),
               '-DCMAKE_BUILD_TYPE=Debug','-DCMAKE_C_COMPILER=/usr/bin/'+('clang' if a.sanitize else 'gcc'),
               '-DAUDIO_SANITIZERS='+('ON' if a.sanitize else 'OFF'),'-DAUDIO_SDK_HEADERS='+str(sdk),
               '-DAUDIO_DAY_MODEL='+('ON' if a.day_model else 'OFF'),
               '-DAUDIO_POOL_1440='+('ON' if a.pool_1440 else 'OFF')],
              ['cmake','--build',str(build),'-j4'],
              ['ctest','--test-dir',str(build),'--output-on-failure','--test-output-size-passed','16384',
               '--output-junit',str(out/'tests.xml')]]
    results=[]
    for i,cmd in enumerate(commands):
        proc=subprocess.run(cmd,env=env,capture_output=True,text=True)
        (out/f'{i}.log').write_text(proc.stdout+proc.stderr)
        results.append({'command':cmd,'exit':proc.returncode})
        print(proc.stdout+proc.stderr,end='')
        if proc.returncode:break
    passed=all(x['exit']==0 for x in results) and len(results)==3
    temporary=dict(temporary_build=True,build_directory=str(build),build_retained=not passed) if a.temporary_build else {}
    report={'scope':'HOST MODELS ONLY; no radio/normal negotiation/GT-TE execution',
        'repository':provenance,'pass':all(x['exit']==0 for x in results) and len(results)==3,
        'day_model':a.day_model,
        'pool_capacity_bytes':1440 if a.pool_1440 else 640,
        'sanitizers':'ASan+UBSan; LeakSanitizer disabled because runtime ptrace restriction' if a.sanitize else 'none',
        'sdk_headers':sdk_hashes,'results':results,'sources':source_hashes,**temporary}
    # Persist the reproducible result before removing this task's object files.
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    if a.temporary_build and passed:
        try:shutil.rmtree(build)
        except OSError as error:
            report.update(build_retained=True,cleanup_error=str(error))
            (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
            return 1
    return results[-1]['exit']


if __name__=='__main__':raise SystemExit(main())
