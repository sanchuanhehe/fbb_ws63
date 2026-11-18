#!/usr/bin/env python3
"""Coherent, bounded snapshots of the authorized periodic PCM candidate.

Briefly halts/resumes one CPU; never resets, frees, writes application memory,
calls firmware or follows a pointer. Flash metadata is a layout binding, not an
independent proof of the currently installed image. No radio/latency verdict.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]
GDB=ROOT/'src/tools/bin/compiler/riscv/cc_riscv32_musl_105/cc_riscv32_musl/bin/riscv32-linux-musl-gdb'
HS=ROOT.parent/'hs-openocd/output/openocd-linux-x64'
QUIET={
    'tx_active':"'ws63_native_tx.c'::path.active",
    'tx_preparing':"'ws63_native_tx.c'::path.preparing",
    'tx_reserved_pd':"'ws63_native_tx.c'::path.stats.reserved_txpd",
    'tx_reserved_buf':"'ws63_native_tx.c'::path.stats.reserved_buffers",
    'rx_link0':"'ws63_native_iob.c'::links[0].active",
    'rx_link1':"'ws63_native_iob.c'::links[1].active",
    'rx_used':"'ws63_native_iob.c'::custody.used",
    'rx_borrowed':"'ws63_native_iob.c'::custody.borrowed",
    'channel_ready':"'audio_service_session.c'::channel.ready",
    'channel_closing':"'audio_service_session.c'::channel.closing",
    'channel_working':"'audio_service_session.c'::channel.working",
    'channel_tx_open':"'audio_service_session.c'::channel.tx_open",
    'periodic_initialized':"'audio_service_session.c'::channel.rx.initialized",
}


def fields(periodic,early=False):
    result=dict(QUIET)
    if not periodic:return result
    channel="'audio_service_session.c'::channel."
    if early:
        for k in ('checks','runs','gated','errors','saturated'):
            result['rx_entry_'+k]=channel+'rx_entry.'+k
    endpoint="'audio_pcm_endpoint.c'::retired_reports.slots[0].endpoint."
    for k in ('rx_seen','rx_pushed','rx_push_failed','invalid_media_rx','stale_media_rx','prestart_rx','rx_sync_dropped'):
        result[k]=channel+k
    for k in ('accepted','delivered','expired','cancelled','invalid','overflow'):
        result['rx_total_'+k]=channel+'rx_totals.'+k
    for k in ('push_attempts','push_accepted','push_late','push_invalid','push_other','dispatches','dispatch_valid','dispatch_late','dispatch_invalid','dispatch_incomplete'):
        result['rx_cause_'+k]=channel+'rx_totals.causes.'+k
    result['retired_used']="'audio_pcm_endpoint.c'::retired_reports.used"
    result['retired_dropped']="'audio_pcm_endpoint.c'::retired_reports.dropped"
    for k in ('submitted','received','consumed','fault','bad','duplicates','zero','bad_rx','bad_consume','origin'):
        result['endpoint_'+k]=endpoint+k
    for k in ('first_us','last_us','stop_observed_us','generated','stop_kind'):
        result['source_'+k]=endpoint+'source_run.'+k
    for i in range(4):
        for k in ('group','delivery','deadline','observed','kind','status'):
            result[f'failure{i}_{k}']=channel+f'rx.timing.failure[{i}].'+k
        for k in ('captured','generation','frame','crc','sequence','length'):
            result[f'callback{i}_{k}']=endpoint+f'samples[{i}].'+k
    for i in range(2):
        prefix=f"'ws63_pcm_layout.c'::samples[{i}]."
        for k in ('counter','generation','ticket','epoch','handle','index','buffer_offset','pd_buffer_offset','raw_length','length','status','control','event'):
            result[f'body{i}_{k}']=prefix+'meta.'+k
        for k in ('captured','extent','data'):result[f'body{i}_{k}']=prefix+k
    for k in ('used','valid','installed','reason','pd','sed'):
        result['envelope_'+k]="'ws63_pcm_layout.c'::envelope."+('pd[1]' if k=='pd' else k)
    for k in ('counter','generation','source_generation','ticket','block','stride','original','offset','capacity','pd','sed','length','role'):
        result['envelope_meta_'+k]="'ws63_pcm_layout.c'::envelope.meta."+k
    return result


def locations(text,names):
    numbers=[int(x,0) for x in re.findall(r'^\$\d+ = (0x[0-9a-f]+|\d+)$',text,re.M)]
    if len(numbers)!=2*len(names):raise ValueError('exact DWARF address/size pairs required')
    result={k:{'address':numbers[2*i],'size':numbers[2*i+1]} for i,k in enumerate(names)}
    for row in result.values():
        a,n=row['address'],row['size']
        if n not in (1,2,4,8,28,196,648) or not any(lo<=a and a+n<=hi for lo,hi in ((0x180000,0x200000),(0xa00000,0xa80000))):
            raise ValueError('field outside the fixed SRAM/size whitelist')
    return result


def observations(text,layout):
    values={};arrays={}
    for key,raw in re.findall(r'^SNAPSHOT_(\w+)=(.*)$',text,re.M):
        if key=='RESUMED':continue
        if key not in layout or key in values or key in arrays:raise ValueError('unknown/duplicate snapshot field')
        blob=bytes(int(x,0) for x in raw.split())
        if len(blob)!=layout[key]['size']:raise ValueError('truncated field')
        if len(blob)>8:arrays[key]=blob.hex()
        else:values[key]=int.from_bytes(blob,'little',signed=key=='endpoint_fault')
    if set(values)|set(arrays)!=set(layout):raise ValueError('missing field')
    return values,arrays


def quiet(values):
    return all(k in values and values[k]==0 for k in QUIET)


def frozen_report_available(values):
    # Normal cold output clears the snapshot slot. Those zero bytes are NOT
    # evidence of zero application delivery; use the emitted UART report.
    return values.get('retired_used')==1 and values.get('retired_dropped')==0


def capture(serial,build,out,flash_record,periodic):
    build=build.resolve();out=out.resolve();flash=json.loads(flash_record.read_text());m=json.loads((build/'manifest.json').read_text())
    if serial not in ('23121301','23121305') or not out.is_relative_to(ROOT/'artifacts'):
        raise ValueError('authorized serial and new artifact output required')
    for name in ('ws63-audio.elf','ws63-audio-sign.bin'):
        if hashlib.sha256((build/name).read_bytes()).hexdigest()!=m['files'][name]['sha256']:raise ValueError('build hash mismatch')
    if flash.get('serial')!=serial or flash.get('flash_exit')!=0 or flash.get('reset_exit')!=0 or flash.get('image_sha256')!=m['files']['ws63-audio-sign.bin']['sha256']:
        raise ValueError('matching successful flash metadata required')
    if m.get('pcm_body_transport_version')!=2 or m.get('pcm_restart_experiment') or m.get('pcm_recovery_experiment'):
        raise ValueError('single-session periodic BODY candidate only')
    out.mkdir(exist_ok=False);shutil.copy2(__file__,out/'driver.py')
    args=[str(GDB),'-batch','-ex','file '+json.dumps(str(build/'ws63-audio.elf'))]
    entry=m.get('pcm_rx_entry_version',0)
    if type(entry) is not int or entry not in (0,2):raise ValueError('typed periodic RX entry selection required')
    names=fields(periodic,entry==2)
    for expr in names.values():args+=['-ex','p/x &'+expr,'-ex','p sizeof('+expr+')']
    raw=subprocess.check_output(args,text=True);(out/'gdb-layout.txt').write_text(raw);layout=locations(raw,names)
    commands=['init','poll off','set status [catch {','halt 2000','ws63_ap1_sync_dcache','targets WS63.ap1']
    for k,v in layout.items():commands.append(f'echo SNAPSHOT_{k}=[read_memory {v["address"]} 8 {v["size"]}]')
    commands+=['} result]','targets WS63.cpu','if {[WS63.cpu curstate] eq "halted"} {resume}',
        'echo SNAPSHOT_RESUMED=[WS63.cpu curstate]','if {$status != 0} {echo "SNAPSHOT_ERROR $result"}','shutdown']
    script=out/'snapshot.tcl';script.write_text('\n'.join(commands)+'\n')
    cmd=[str(HS/'openocd'),'-s',str(HS),'-f','jlink.cfg','-c',f'adapter serial {serial}; adapter speed 4000; gdb_port disabled; tcl_port disabled; telnet_port disabled; set WS63_FLASH 0; reset_config srst_only srst_nogate','-f','ws63.cfg','-f',str(script)]
    report=dict(version=1,serial=serial,build=str(build),ELF_sha256=m['files']['ws63-audio.elf']['sha256'],
        flash_record=str(flash_record.resolve()),layout=layout,expressions=names,command=cmd,
        scope='coherent bounded SRAM copies; halt/resume only, no reset/free/application calls; not RF or image readback',quiet=False,full_acceptance=False)
    (out/'snapshot.json').write_text(json.dumps(report,indent=2)+'\n')
    with (out/'openocd.log').open('wb') as log:
        proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT);report['pid']=proc.pid
        (out/'snapshot.json').write_text(json.dumps(report,indent=2)+'\n')
        report['exit']=proc.wait() # A live tool is never killed/restarted by an observation timeout.
    text=(out/'openocd.log').read_text(errors='replace')
    try:
        report['values'],report['arrays']=observations(text,layout)
        report['frozen_endpoint_report_available']=frozen_report_available(report['values']) if periodic else False
        report['resumed']='SNAPSHOT_RESUMED=running' in text
        report['quiet']=report['exit']==0 and 'SNAPSHOT_ERROR' not in text and report['resumed'] and quiet(report['values'])
    except ValueError as error:report['error']=str(error)
    finally:(out/'snapshot.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('serial',choices=('23121301','23121305'))
    p.add_argument('build',type=Path);p.add_argument('output',type=Path);p.add_argument('--flash-record',required=True,type=Path)
    p.add_argument('--periodic',action='store_true',help='also copy existing frozen report/header/descriptor observations; no live media result inferred')
    a=p.parse_args();r=capture(a.serial,a.build,a.output,a.flash_record,a.periodic)
    print(json.dumps({'quiet':r['quiet'],'resumed':r.get('resumed',False),'scope':r['scope']}));return 0 if r['quiet'] else 1


if __name__=='__main__':raise SystemExit(main())
