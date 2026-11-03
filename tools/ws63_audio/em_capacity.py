#!/usr/bin/env python3
"""Read EM dimensions on an explicitly idle authorized WS63; briefly halt/resume, no reset/flash."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

from prepare_overlay import ROOT, LIB, PIN
from provenance import repository_state
from verify_evidence import verify
from secure_pcm_evidence import campaign_child_epoch
from pcm_observation_evidence import layered_pcm_observation

WIDTHS={'g_em_size':4,'g_em_gle_tx_buff_data_count':1,'g_em_gle_tx_buff_data_offset':2,
        'g_em_gle_tx_buff_data_size':2,'g_em_comm_rx_buff_count':1,
        'g_em_comm_rx_buff_offset':2,'g_em_comm_rx_buff_size':2,
        'g_em_comm_txpd_desc_count_extra':1,'g_em_comm_txpd_desc_offset':2}


def symbol_layout(text):
    result={}
    for address,size,kind,name in re.findall(r'^([0-9a-f]{8})\s+([0-9a-f]+)\s+(\w)\s+(\w+)$',text,re.M):
        if name not in WIDTHS:continue
        address=int(address,16);size=int(size,16)
        if name in result or kind!='D' or size!=WIDTHS[name] or address%size or not 0x180000<=address<0x184000-size+1:
            raise ValueError('unexpected or duplicate dimension symbol: '+name)
        if any(address<a+s and a<address+size for a,s in result.values()):raise ValueError('overlapping globals')
        result[name]=(address,size)
    if set(result)!=set(WIDTHS):raise ValueError('missing EM dimension symbols')
    return result


def capture_script(layout):
    reads='\n'.join(f'    set value [expr {{[lindex [read_memory 0x{address:x} {width*8} 1] 0]+0}}]\n'
        f'    echo "EMGLOBAL name={name} address={address} width={width*8} value=$value"'
        for name,(address,width) in layout.items())
    return '''init
poll off
poll
set prior [WS63.cpu curstate]
if {$prior ne "running"} {error "requires a running idle CPU; existing halt is preserved"}
set before [clock milliseconds]
set status [catch {
    halt 1000
    if {[WS63.cpu curstate] ne "halted"} {error "halt did not complete"}
'''+reads+'''
} detail]
set resumed [catch {resume} resume_detail]
if {$resumed == 0} {
    set resumed [catch {
        poll
        if {[WS63.cpu curstate] ne "running"} {error "CPU not running after resume"}
    } resume_detail]
}
set elapsed [expr {[clock milliseconds]-$before}]
echo "EMCAPTURE prior=$prior status=$status resumed=$resumed elapsed_ms=$elapsed"
if {$status != 0} {echo "EMERROR $detail"}
if {$resumed != 0} {echo "EMERROR resume $resume_detail"}
if {$status != 0 || $resumed != 0} {shutdown error} else {shutdown}
'''


def observation(raw,layout):
    rows=re.findall(rb'^EMGLOBAL name=(\w+) address=(\d+) width=(\d+) value=(\d+)\r?$',raw,re.M)
    states=re.findall(rb'^EMCAPTURE prior=running status=0 resumed=0 elapsed_ms=(\d+)\r?$',raw,re.M)
    if len(rows)!=len(layout) or raw.count(b'EMGLOBAL ')!=len(rows) or len(states)!=raw.count(b'EMCAPTURE ') or len(states)!=1 or b'EMERROR' in raw:
        raise ValueError('incomplete/duplicate/failed EM capture or resume')
    values={}
    for name,address,width,value in rows:
        name=name.decode();address,width,value=map(int,(address,width,value))
        if name in values or name not in layout or (address,width//8)!=layout[name] or width!=8*WIDTHS[name] or value>=1<<width:
            raise ValueError('invalid dimension record')
        values[name]=value
    size=values['g_em_size'];tx=values['g_em_gle_tx_buff_data_offset'];stride=values['g_em_gle_tx_buff_data_size']
    count=values['g_em_gle_tx_buff_data_count'];rx=values['g_em_comm_rx_buff_offset']
    rx_stride=values['g_em_comm_rx_buff_size'];rx_count=values['g_em_comm_rx_buff_count']
    if not 0<size<=65536 or not count or not rx_count or stride<8 or not rx_stride or tx%4 or stride%4 or tx+count*stride>size or rx+rx_count*rx_stride>size:
        raise ValueError('invalid EM block dimensions/alignment/ranges')
    if tx<rx+rx_count*rx_stride and rx<tx+count*stride:raise ValueError('overlapping RX/TX blocks')
    if values['g_em_comm_txpd_desc_offset']+28>size:raise ValueError('TXPD offset outside EM')
    # Pinned ROM supplies block+2; the owned aligned experiment moves it to
    # block+4. Capacity is a block bound, not negotiated/implemented support.
    capacity=stride-4
    return {'scope':'live configured EM dimensions only; counts are NOT free objects; no PCM/radio/pool/deadline/security support proof',
            'values':values,'halt_read_resume_wall_ms':int(states[0]),
            'native_tx_prefix_bytes':2,'aligned_tx_prefix_bytes':4,
            'aligned_tx_storage_bytes':capacity,'aligned_tx_payload_with_mic4_bytes':capacity-4,
            'tx_block_fit_1440_with_mic4':1440+4<=capacity,
            'tx_block_fit_conservative_1447_with_mic4':1447+4<=capacity,
            'rx_raw_block_at_least_1444':rx_stride>=1444,
            'full_acceptance':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name')
    p.add_argument('--serial',required=True,choices=('23121301','23121305'))
    p.add_argument('--build',required=True,type=Path);p.add_argument('--idle-campaign',required=True,type=Path)
    p.add_argument('--last-flash',required=True,type=Path)
    p.add_argument('--halt-idle',action='store_true',required=True,help='operator confirms no active radio/PCM experiment; prior capture is historical, not a live idle attestation')
    a=p.parse_args()
    if Path(a.name).name!=a.name or a.name in ('.','..'):p.error('new artifact directory name required')
    build=a.build.resolve();campaign=a.idle_campaign.resolve();manifest=campaign/'campaign.json'
    expected=json.loads(manifest.read_text())['expected_boards'][a.serial];role=expected['node']-1
    data,provenance=campaign_child_epoch(campaign/(a.serial+'.uart.bin'),manifest,role)
    if not layered_pcm_observation(data,role)['accounting_consistent']:raise ValueError('recorded idle lifetime is not reconciled')
    if not verify(build/'manifest.json','build')['pass']:raise ValueError('build hashes failed')
    image=hashlib.sha256((build/'ws63-audio-sign.bin').read_bytes()).hexdigest()
    flash=json.loads((a.last_flash/'metadata.json').read_text())
    if expected['image_sha256']!=image or flash['image_sha256']!=image or flash['serial']!=a.serial or flash['flash_exit']!=0 or flash['reset_exit']!=0:
        raise ValueError('recorded installed image provenance mismatch')
    if hashlib.sha256(LIB.read_bytes()).hexdigest()!=PIN:raise ValueError('Controller hash changed')
    layout=symbol_layout((build/'symbols.txt').read_text());out=ROOT/'artifacts/ws63-audio'/a.name
    out.mkdir(exist_ok=False);script=out/'capture.tcl';script.write_text(capture_script(layout))
    shutil.copy2(__file__,out/'em_capacity.py')
    openocd=ROOT.parent/'hs-openocd/output/openocd-linux-x64'
    command=[str(openocd/'openocd'),'-s',str(openocd),'-f','jlink.cfg','-c',
        f'adapter serial {a.serial}; adapter speed 4000; gdb_port disabled; tcl_port disabled; telnet_port disabled; set WS63_FLASH 0',
        '-f','ws63.cfg','-f',str(script)]
    record={'serial':a.serial,'command':command,'repository':repository_state(),'library_sha256':PIN,
            'image_sha256':image,'layout':layout,'recorded_idle_provenance':provenance,
            'identity_boundary':'prior flash/capture metadata, not live image attestation; operator must ensure idle/current image',
            'no_reset_or_flash':True,'full_acceptance':False}
    (out/'request.json').write_text(json.dumps(record,indent=2)+'\n')
    with (out/'openocd.log').open('wb') as log:
        result=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT)
    record['exit']=result.returncode
    try:
        if result.returncode:raise ValueError('OpenOCD failed; inspect capture/resume log before any retry')
        record['observation']=observation((out/'openocd.log').read_bytes(),layout)
        record['read_complete']=True
    except ValueError as error:record.update(error=str(error),read_complete=False)
    record['log_sha256']=hashlib.sha256((out/'openocd.log').read_bytes()).hexdigest()
    (out/'result.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record.get('observation',record),indent=2))
    return 0 if record['read_complete'] else 1


if __name__=='__main__':raise SystemExit(main())
