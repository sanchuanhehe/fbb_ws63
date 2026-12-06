#!/usr/bin/env python3
"""Post-retirement AP1 image/dispatch readback; no flash, reset, halt or calls.

Consolidates the prior PCM runtime-driver procedure. Requires matching successful
flash metadata and an already quiet native-resource snapshot. Sequential caller
owns the adapter; this tool never changes ownership or retries an observation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from periodic_native_snapshot import ROOT,HS,AUDIO_PAIR,COUPLER_PAIR
from kernel_context_evidence import image_layout
from native_prepare_evidence import verify_runtime,section_bytes
from irq_queue_evidence import linked,runtime_dispatch


def ap1_read_command(serial, ranges, out, *, read_commands=()):
    """Write the read-only AP1 batch and return the matching OpenOCD command."""
    commands=['source [find jlink.cfg]',f'adapter serial {serial}','adapter speed 2000',
        'gdb_port disabled','tcl_port disabled','telnet_port disabled','set WS63_FLASH 0',
        'source [find ws63.cfg]','init','poll','poll off','echo CODE_BEGIN=[WS63.cpu curstate]',
        'if {[catch {']
    for name,(address,size) in ranges.items():commands.append(f'ws63_ap1_dump {{{out/(name+".bin")}}} {address:#x} {size:#x}')
    commands.extend(read_commands)
    commands+=['} dump_error]} {','echo READBACK_FAILED=1','echo $dump_error','}',
        'targets WS63.cpu','poll','echo CODE_END=[WS63.cpu curstate]','shutdown']
    config=out/'readback.cfg';config.write_text('\n'.join(commands)+'\n')
    return [str(HS/'openocd'),'-s',str(HS),'-f',str(config)]


def capture(serial,build,out,flash_record,resource_snapshot,*,coupler_rf=False,application_only=False):
    build=Path(build).resolve();out=Path(out).resolve()
    allowed=COUPLER_PAIR if coupler_rf is True else AUDIO_PAIR
    if (type(coupler_rf) is not bool or type(application_only) is not bool or serial not in allowed or
        not out.is_relative_to(ROOT/'artifacts') or out.exists()):
        raise ValueError('authorized audio serial and new artifacts output required')
    if any(c in str(out) for c in '{}\\\r\n'):raise ValueError('unsafe Tcl output path')
    m=json.loads((build/'manifest.json').read_text());flash=json.loads(Path(flash_record).read_text())
    quiet=json.loads(Path(resource_snapshot).read_text())
    for name in ('ws63-audio.elf','ws63-audio-sign.bin'):
        if hashlib.sha256((build/name).read_bytes()).hexdigest()!=m['files'][name]['sha256']:
            raise ValueError('frozen build hash mismatch')
    if (flash.get('serial')!=serial or (coupler_rf and flash.get('coupler_rf') is not True) or
        flash.get('flash_exit')!=0 or flash.get('reset_exit')!=0 or
        flash.get('image_sha256')!=m['files']['ws63-audio-sign.bin']['sha256'] or
        quiet.get('serial')!=serial or quiet.get('quiet') is not True or quiet.get('resumed') is not True or
        quiet.get('ELF_sha256')!=m['files']['ws63-audio.elf']['sha256'] or
        quiet.get('flash_record')!=str(Path(flash_record).resolve())):
        raise ValueError('matching successful flash and quiet/resumed snapshot required')
    image=(build/'ws63-audio-sign.bin').read_bytes();span=(len(image)+4095)&~4095
    if not 0<span<=0x1d0000:raise ValueError('application readback outside retained4MiB layout')
    if application_only:
        if flash.get('application_begin')!=0x230000 or flash.get('application_end')!=0x230000+span:
            raise ValueError('matching application bounds required for application-only readback')
        ranges={'application':(0x230000,span)}
    else:
        ranges,expected_tcm,dispatch_audit=runtime_ranges(build,span)
    out.mkdir();shutil.copy2(__file__,out/'driver.py')
    command=ap1_read_command(serial, ranges, out)
    scope=('post-retirement application bytes and erased padding only; no reset/halt/write, not running code, RF or PCM acceptance'
        if application_only else 'post-retirement code/image/dispatch identity only; no reset/halt/write, not RF or PCM acceptance')
    report=dict(serial=serial,build=str(build),flash_record=str(Path(flash_record).resolve()),
        resource_snapshot=str(Path(resource_snapshot).resolve()),command=command,ranges=ranges,
        phase='capturing',pass_=False,full_acceptance=False,scope=scope)
    if application_only:report['application_only']=True
    if coupler_rf:report['coupler_rf']=True
    def save():(out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    with (out/'openocd.log').open('xb') as log:
        process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT);report['pid']=process.pid;save()
        report['exit']=process.wait()  # Continue this handle on observation timeout; no automatic retry.
    text=(out/'openocd.log').read_text(errors='replace')
    report['CPU_running']='CODE_BEGIN=running' in text and 'CODE_END=running' in text
    report['readback_failed']='READBACK_FAILED=1' in text.splitlines()
    observed={name:out/(name+'.bin') for name in ranges}
    report['range_bytes']={name:file.stat().st_size if file.is_file() else None for name,file in observed.items()}
    complete=all(report['range_bytes'][name]==size for name,(_,size) in ranges.items())
    try:
        data=(out/'application.bin').read_bytes()
        report['whole_application_matches']=data==image+b'\xff'*(span-len(image))
        report['application_sha256']=hashlib.sha256(data).hexdigest()
        report['pass_']=(report['exit']==0 and not report['readback_failed'] and complete and
                         report['CPU_running'] and report['whole_application_matches'])
        if not application_only:
            report['SRAM']=verify_runtime(build,out/'sram.bin')
            report['policy_unchanged']=(out/'policy.bin').read_bytes().hex()=='06140a0105ffffff'
            report['dispatch']=runtime_dispatch(build,(out/'dispatch.bin').read_bytes())
            report['GLE_registration_matches']=int.from_bytes((out/'registration.bin').read_bytes(),'little')==dispatch_audit['gle_dispatcher']
            report['TCM_matches']=(out/'finish-TCM.bin').read_bytes()==expected_tcm
            report['pass_'] &= report['SRAM']['pass'] and all(report[k] for k in (
                'policy_unchanged','GLE_registration_matches','TCM_matches'))
    except (OSError,KeyError,ValueError) as error:
        report['error']=repr(error)
        report['pass_']=False
    report['phase']='terminal';save();return report


def runtime_ranges(build,span):
    placement=json.loads((build/'native-prepare-placement.json').read_text());sram=placement['SRAM_code']
    if not 0xa00000<=sram['address']<sram['address']+sram['size']<=0xa85f00:
        raise ValueError('bounded actual SRAM code section required')
    layout=image_layout(build);finish=[f for f in layout['functions'] if f['name']=='evt_prog_finish_eeq_isr_ram']
    if len(finish)!=1:raise ValueError('one sized actual finish-TCM function required')
    finish=finish[0];sections=[s for s in layout['sections'] if s['address']<=finish['address']<finish['address']+finish['size']<=s['address']+s['size'] and 'X' in s['flags']]
    if len(sections)!=1:raise ValueError('exact executable TCM section required')
    section=sections[0];expected_tcm=section_bytes((build/'ws63-audio.elf').read_bytes(),section)
    expected_tcm=expected_tcm[finish['address']-section['address']:finish['address']-section['address']+finish['size']]
    dispatch_audit=linked(build)
    ranges={'sram':(sram['address'],sram['size']),'policy':(0x180348,8),
        'application':(0x230000,span),'dispatch':(dispatch_audit['table'],dispatch_audit['table_bytes']),
        'registration':(dispatch_audit['registration_slot'],4),
        'finish-TCM':(finish['address'],finish['size'])}
    return ranges,expected_tcm,dispatch_audit


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('serial');p.add_argument('build',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--flash-record',type=Path,required=True);p.add_argument('--resource-snapshot',type=Path,required=True)
    p.add_argument('--coupler-rf',action='store_true',help='select the 23121301/23121309 coupler pair')
    p.add_argument('--application-only',action='store_true',help='verify signed application and erased padding; no runtime dispatch or code verification')
    a=p.parse_args()
    result=capture(a.serial,a.build,a.output,a.flash_record,a.resource_snapshot,coupler_rf=a.coupler_rf,application_only=a.application_only)
    print(json.dumps(result,indent=2));return 0 if result['pass_'] else 1


if __name__=='__main__':raise SystemExit(main())
