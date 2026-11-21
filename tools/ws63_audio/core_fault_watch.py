#!/usr/bin/env python3
"""One intrusive core-fault breakpoint and bounded pre-cleanup SRAM copy.

Reuse the periodic snapshot's DWARF/size whitelist and OpenOCD. No flash,
reset, firmware call or application-memory write. Arms only before streaming;
halt/sync/install-hardware-breakpoint/resume is explicit. A breakpoint pause
invalidates subsequent peer timing/quality, not the already triggered fault.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from periodic_native_snapshot import ROOT,GDB,HS,locations,observations
from prehost_failure_evidence import pc_value


def fields():
    d={}
    def add(prefix,base,names):
        for k in names.split():d[prefix+k]=base+k
    add('core_',"'ws63_platform.c'::instance.",'state generation token pending polling backend_fault last_rx_us streaming_since poll_time highest_sequence next_sequence have_highest have_playout')
    add('public_',"'ws63_platform.c'::instance.stats.",'submitted rx_accepted rx_delivered consumed zero_filled credits tx_used rx_used')
    add('endpoint_',"'audio_pcm_endpoint.c'::endpoint.",'phase session parent_generation submitted received consumed')
    add('source_',"'audio_pcm_endpoint.c'::endpoint.source_run.",'generation generated first_us last_us')
    add('channel_',"'audio_service_session.c'::channel.",'generation stream_generation rx_epoch ready busy working receiving transmitting local_receive_closed parent_update_pending radio_lost rx_seen rx_pushed rx_push_failed rx_stopped invalid_media_rx stale_media_rx prestart_rx rx_sync_dropped')
    add('owner_',"'audio_service_session.c'::owner.",'queued inflight streaming associated')
    add('native_',"'audio_service_session.c'::channel.native.",'epoch state stop_requested fault')
    add('timing_',"'audio_service_session.c'::channel.timing.",'source_generation tx_attempts tx_accepted tx_rejected rx_mapped clock_errors')
    add('rx_',"'ws63_native_iob.c'::stats.",'queued delivered overflow invalid released stale_rx used high_water rx_descriptors rx_error_frames rx_paused_descriptors rx_paused_copies')
    add('fifo_',"'ws63_native_iob.c'::",'head tail polling')
    add('custody_',"'ws63_native_iob.c'::custody.",'offered copied full copy_retired copy_cancelled borrowed binds unbinds')
    for i in range(2):
        add(f'link{i}_',f"'ws63_native_iob.c'::links[{i}].",'generation stream_epoch cookie active iob acb rx_task rx_paused rx_held rx_stop stop_requested fault')
        add(f'tx{i}_',f"'ws63_native_tx.c'::path.slots[{i}].",'state')
    add('tx_',"'ws63_native_tx.c'::path.stats.",'submitted programmed returned collected cancelled expired free queued inflight completed')
    add('work_',"'ws63_native_work.c'::work.",'pending dirty host_tid')
    add('work_',"'ws63_native_work.c'::work.stats.",'posted executed')
    add('host_',"'ws63_native_work.c'::source_jobs.",'entered_us previous_exit_us post previous_post running')
    add('stage_',"'ws63_native_work.c'::host_stage.",'begin_us stage post marks errors')
    add('enqueue_',"'ws63_native_work.c'::timing.",'enqueue_begin enqueue_end')
    for i in range(12):
        add(f'q{i}_',f"'ws63_native_iob.c'::queue[{i}].",'generation stream_epoch handle length native_base enqueue_before_us enqueue_after_us dequeued_us')
    if len(d)>320:raise ValueError('bounded scalar inventory exceeded')
    return d


def script(layout,address,code,wait_ms=18000):
    if type(address) is not int or address%2 or not 0x230000<=address<0x400000:
        raise ValueError('exact candidate flash PC required')
    if len(code)!=8 or type(wait_ms) is not int or not 1000<=wait_ms<=20000:
        raise ValueError('fixed code readback and bounded wait required')
    for v in layout.values():
        if v['size'] not in (1,2,4,8) or not 0xa00000<=v['address']<v['address']+v['size']<=0xa80000:
            raise ValueError('scalar SRAM only')
    def read(key):
        v=layout[key];return f'[read_memory {v["address"]} {v["size"]*8} 1]'
    lines=['init','poll off','set armed 0','set owned_halt 0','set unknown_halt 0','set hit 0',
        'set result_code [catch {',
        'if {[WS63.cpu curstate] ne "running"} {error "initial target not running"}',
        'halt 2000','set owned_halt 1','ws63_ap1_sync_dcache','targets WS63.ap1',
        f'echo WATCH_PRE_GENERATION={read("core_generation")}',f'echo WATCH_PRE_STATE={read("core_state")}',
        f'echo WATCH_PRE_GENERATED={read("source_generated")}',
        f'if {{{read("core_generation")} > 1 || {read("core_state")} >= 4 || {read("source_generated")} != 0}} {{error "arming after media is forbidden"}}',
        f'set code [read_memory {address} 8 8]','echo WATCH_CODE=$code',
        'if {[llength $code] != 8} {error "code identity length mismatch"}',
        f'foreach actual $code expected {{{" ".join(str(x) for x in code)}}} {{if {{$actual != $expected}} {{error "code identity mismatch"}}}}','targets WS63.cpu',f'bp {address:#x} 2 hw','set armed 1',
        'echo WATCH_ARMED=1','resume','set owned_halt 0','poll on',f'wait_halt {wait_ms}',
        'set pc_text [capture {reg pc}]','echo WATCH_PC=$pc_text',
        r'if {![regexp {pc\s+\([^)]*\)\s*:\s*(0x[[:xdigit:]]+)} $pc_text all actual_pc]} {set unknown_halt 1; error "PC response invalid"}',
        f'if {{$actual_pc != {address:#x}}} {{set unknown_halt 1; error "unexpected halt"}}',
        'set owned_halt 1','set hit 1','echo WATCH_HIT=1',
        'reg a0','reg a1','reg a2','reg a3','reg a4',
        'ws63_ap1_sync_dcache','targets WS63.ap1']
    for k,v in layout.items():lines.append(f'echo SNAPSHOT_{k}=[read_memory {v["address"]} 8 {v["size"]}]')
    lines+=['} result]','targets WS63.cpu',
        'if {$armed} {',
        ' if {[WS63.cpu curstate] ne "halted"} {halt 2000; set owned_halt 1}',
        f' rbp {address:#x}',' set armed 0',' echo WATCH_REMOVED=1','}',
        'if {$owned_halt && !$unknown_halt && [WS63.cpu curstate] eq "halted"} {resume}',
        'echo WATCH_RESUMED=[WS63.cpu curstate]','echo WATCH_RESULT=$result_code',
        'if {$result_code != 0} {echo WATCH_ERROR=$result}','shutdown']
    return '\n'.join(lines)+'\n'


def prepare(serial,build,output,flash_record):
    if serial not in ('23121301','23121305'):raise ValueError('authorized audio pair only')
    build=Path(build).resolve();output=Path(output).resolve();flash_record=Path(flash_record).resolve()
    if not output.is_relative_to(ROOT/'artifacts/ws63-audio'):raise ValueError('fresh audio artifact output required')
    m=json.loads((build/'manifest.json').read_text());f=json.loads(flash_record.read_text())
    for name in ('ws63-audio.elf','ws63-audio-sign.bin'):
        if hashlib.sha256((build/name).read_bytes()).hexdigest()!=m['files'][name]['sha256']:raise ValueError('candidate hash mismatch')
    if (f.get('serial')!=serial or f.get('image_sha256')!=m['files']['ws63-audio-sign.bin']['sha256'] or
        f.get('flash_exit')!=0 or f.get('reset_exit')!=0 or m.get('pcm_fault_stream_version')!=1 or
        m.get('pcm_body_host_history_version')!=1):raise ValueError('current flash binding and owned BODY history candidate required')
    from compiled_evidence import Functions,edge
    fs=Functions((build/'linked.asm').read_text(),(build/'symbols.txt').read_text())
    if not edge(fs.code('receive_watchdog'),'core_fault_record'):raise ValueError('original watchdog edge missing')
    hits=re.findall(r'^([0-9a-f]+) [0-9a-f]+ t core_fault_record$',(build/'symbols.txt').read_text(),re.M)
    if len(hits)!=1:raise ValueError('one exact fault record function required')
    address=int(hits[0],16);names=fields();output.mkdir(exist_ok=False)
    args=[str(GDB),'-batch','-ex','file '+json.dumps(str(build/'ws63-audio.elf'))]
    for expr in names.values():args+=['-ex','p/x &'+expr,'-ex','p sizeof('+expr+')']
    raw=subprocess.check_output(args,text=True);(output/'gdb-layout.txt').write_text(raw);layout=locations(raw,names)
    code_text=subprocess.check_output([str(GDB),'-batch','-ex','file '+json.dumps(str(build/'ws63-audio.elf')),'-ex',f'x/8bx {address}'],text=True)
    code=bytes(int(x,16) for x in re.findall(r'\t(0x[0-9a-f]{2})',code_text));(output/'gdb-code.txt').write_text(code_text)
    command_file=output/'watch.cfg';command_file.write_text(script(layout,address,code))
    cmd=[str(HS/'openocd'),'-s',str(HS),'-f','jlink.cfg','-c',f'adapter serial {serial}; adapter speed 4000; gdb_port disabled; tcl_port disabled; telnet_port disabled; set WS63_FLASH 0; reset_config srst_only srst_nogate','-f','ws63.cfg','-f',str(command_file)]
    record={'version':1,'serial':serial,'build':str(build),'flash_record':str(flash_record),'ELF_sha256':m['files']['ws63-audio.elf']['sha256'],'breakpoint':address,'code':code.hex(),'layout':layout,'expressions':names,'command':cmd,'cfg_sha256':hashlib.sha256(command_file.read_bytes()).hexdigest(),'terminal':False,'full_acceptance':False,'scope':__doc__}
    (output/'watch.json').write_text(json.dumps(record,indent=2)+'\n');return record


def run(output):
    output=Path(output);p=output/'watch.json';m=json.loads(p.read_text())
    if m['terminal'] or 'pid' in m:raise ValueError('watch already executed, never retry')
    if hashlib.sha256((output/'watch.cfg').read_bytes()).hexdigest()!=m['cfg_sha256']:raise ValueError('prepared command changed')
    with (output/'openocd.log').open('xb') as log:
        child=subprocess.Popen(m['command'],stdout=log,stderr=subprocess.STDOUT);m['pid']=child.pid;p.write_text(json.dumps(m,indent=2)+'\n');m['exit']=child.wait()
    text=(output/'openocd.log').read_text(errors='replace');m['terminal']=True
    m['hit']=text.count('WATCH_HIT=1')==1;m['removed']=text.count('WATCH_REMOVED=1')==1
    m['resumed']=text.count('WATCH_RESUMED=running')==1;m['Tcl_ok']='WATCH_RESULT=0' in text and 'WATCH_ERROR=' not in text
    try:
        if m['hit']:
            m['actual_pc']=pc_value(text);m['values'],m['arrays']=observations(text,m['layout'])
        m['observation_pass']=m['exit']==0 and all(m[k] for k in ('hit','removed','resumed','Tcl_ok')) and m.get('actual_pc')==m['breakpoint']
    except ValueError as e:m['error']=str(e);m['observation_pass']=False
    p.write_text(json.dumps(m,indent=2)+'\n');return m


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('output',type=Path);a=ap.parse_args()
    q=run(a.output);print(json.dumps({k:q.get(k) for k in ('hit','resumed','observation_pass','error')},indent=2))
    raise SystemExit(0 if q['observation_pass'] else 1)
