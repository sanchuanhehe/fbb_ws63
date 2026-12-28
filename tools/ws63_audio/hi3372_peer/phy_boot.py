"""One isolated boot of the retired RS01 G to read its public PHY helpers. No T operation."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

HERE=Path(__file__).resolve()
sys.path.insert(0,str(HERE.parent))
import phy_time
import turn_idle
from turn_window import W, g, r, o, d, media, read, need, sha, fields

OUT=media.ART/'hi3372-ft2-phy-code-20261228'
OLD=W/'observed-3372'
IDLE=W/'hi3372-boot-records'
TCL=HERE.with_suffix('.tcl')
GATE='d083032837ac9aa249f8d7a06fdb7941a744dc61f243226dbd3979999b78db27'
PRIOR='f0f67f49d24edeb8f84725c221d9fb3aadfd312f3e846b623786de5c6cb246df'


def inputs():
    need(sha(TCL)==GATE and sha(HERE.with_name('stock_acb_offset_trace.tcl'))==
         'e0e6842fe893e9b474fa7284941426529c7c5bd1472222087ec8609053aa47f0','AP2 inputs')
    phy_time.check()
    need(sha(phy_time.LOG)=='d97aae2b44c63486f4f7a4b70e6278d5530306af478f7c3b5397e6a071fb033d'
         and json.loads(read(phy_time.BASE/'exit.json'))['status']==1 and
         b'Error: BT hart not running' in read(phy_time.LOG),'post-retirement observation')
    t=turn_idle.check()
    need(sha(turn_idle.OUT/'result.json')==PRIOR and t['observations']==2 and
         all(t['groups_equality_only'].values()) and t['controller_tables_empty'] and
         t['unresolved']==['Host publication/retirement'] and t['watch_held_observed'] and
         not t['same_boot_reuse'] and not t['may_restart'],'unexpected T fault')
    # No T reset or use. Only the absence of an advertised peer matters for
    # an independent public-code boot. Preserve the T watch and first sample.
    rows=r.layout(W)
    need(len(rows)==50 and r.references().keys()=={'acpu','bt'},'record layout')
    script=read(W/'operator.tcl').decode()
    objects=script.split('set objects {\n')[1].split('\n}\n')[0]
    need({k:(s,int(a,0),int(z)) for k,s,a,z in
          (line.split() for line in objects.splitlines())}==rows,'object list')
    return script,rows


def snapshot_script(script,name):
    need(name in ('before','after'),'stage')
    # Reuse only the exact MCPU sample branch, not the media/reset branch.
    code=('set stage '+name+'\nset out $::env(READOUT)\nset objects {'+
          script.split('set objects {',1)[1].split('\n}\n',1)[0]+'\n}\nproc verify_code_info '+
          script.split('proc verify_code_info ',1)[1].split('if {$stage eq "boot"}',1)[0]+
          'if {1} {\n    set rd [catch {'+script.split('    set rd [catch {',1)[1])
    need(code.count('hi3372_debug_release')==1 and 'chip_reset' not in code and
         code.count('init\n')==1 and code.count('dump_image')==2,'not a snapshot')
    return code.encode()


def plan():
    script,rows=inputs()
    return dict(observer=sha(HERE),procedure=GATE,record_layout=sha(W/'operator.tcl'),count=len(rows),
                source_receipt=sha(OLD/'result.json'),controller=r.CONTROLLER,
                signed=r.release._pin(r.release.SIGNED),code_windows=[[0xaed4e,108],[0xaede0,132]],
                serial=g.PROBE,ws63_observation=PRIOR,ws63_operations=0,pmu=1,flash=0,rf=0,media=0,
                boot_observe_s=30,retries=0)


def probe(directory,tcl,log):
    g.require_free_retired_probe()
    cmd=g.probe_command(directory/log,tcl)
    for i,h in phy_time.PINS.items():
        need(sha(Path(cmd[i]))==h,'probe identity')
    o.once(directory/'command.json',dict(argv=cmd,script=sha(tcl),begin_ns=time.monotonic_ns()))
    return cmd


def verify_snapshot(directory,rows):
    name=directory.name
    raw=read(directory/'records.log').decode()
    need(raw.splitlines().count('PEER_STAGE_OK='+name)==1 and
         re.findall(r'(?m)serial=(\S+)',raw)==[g.PROBE] and 'Error:' not in raw and
         len(re.findall(r'(?m)^(?:BEFORE|AFTER)=DMSTATUS \S+ authenticated 1 allrunning 1 allhalted 0',raw))==2
         and 'PMU=' not in raw and raw.splitlines().count('Dump image success!')==52 and
         [int(k) for k in re.findall(r'(?m)^dumped (\d+) bytes in ',raw)]==[72,72]+[x[2] for x in rows.values()],
         'incomplete G snapshot')
    for core,expected in r.references().items():
        need(read(directory/(core+'-live-code-info.bin'))==expected,'firmware mismatch')
    for k,(_,_,size) in rows.items():
        filename=k+'.bin'
        data=read(directory/filename)
        need(len(data)==size,'record size')
        if name=='before':
            need(data==read(OLD/filename),'G changed before boot '+k)
        elif k not in ('connection','discovery','acb-offset','services'):
            need(data==read(IDLE/filename),'unexpected post-boot state '+k)
    if name=='after':
        g.check_idle_records(directory,g.MEMBER_CLOCK_LAYOUT)
        fields(g.decode_connection(read(directory/'connection.bin')),phase_name='no_match',generation=0,
               connected=0,disconnected=0,connect_rc=media.U,register_rc=0,unmatched_callbacks=0,
               connect_timeout=0,cleanup_timeout=0,conn_id=media.U,disconnect_id=media.U)
        scan=g.decode_discovery(read(directory/'discovery.bin'))
        fields(scan,completed=True,callbacks_accounted=True,stack_enabled_callback=True,
               scan_started_callback=True,scan_stopped_callback=True,scan_requests_accepted=True)
        need(not any(x['address_sdk']==media.T_ADDRESS for x in scan['reports']),'T advertised during boot')
    return dict(count=len(rows),stage=name,verified=True,log=sha(directory/'records.log'))


def snapshot(name):
    script=read(W/'operator.tcl').decode()
    directory=OUT/name
    directory.mkdir()
    tcl=directory/'snapshot.tcl'
    tcl.write_bytes(snapshot_script(script,name))
    for core,expected in r.references().items():
        (directory/(core+'-expected-code-info.bin')).write_bytes(expected)
    cmd=probe(directory,tcl,'records.log')
    with (directory/'console.log').open('xb') as log:
        rc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,
                          env={'READOUT':str(directory),'PATH':'/usr/bin:/bin'}).returncode
    o.once(directory/'exit.json',dict(exit=rc))
    g.require_free_retired_probe()
    need(rc==0,'G observation incomplete')
    return verify_snapshot(directory,r.layout(W))


def decode(raw):
    lines=raw.splitlines()
    need(all(lines.count(k)==1 for k in ('PHY_RESET=confirmed','OFFSET_TRACE cleanup=running',
                                        'PHY_CODE_OK','shutdown command invoked')) and 'Error:' not in raw and
         len(re.findall(r'(?m)^PHY_(?:BEFORE|AFTER)=DMSTATUS \S+ authenticated 1 allrunning 1 allhalted 0',raw))==2,
         'G PMU or restoration')
    items=re.findall(r'(?m)^PHY_CODE=(0x[0-9a-f]+),([0-9a-f]+)$',raw)
    need([(a,len(b)) for a,b in items]==[('0xaed4e',216),('0xaede0',264)],'ROM extents')
    return {a:bytes.fromhex(b) for a,b in items}


def review():
    need(plan()==o.get(OUT/'plan.json'),'plan mismatch')
    rows=r.layout(W)
    reports=[verify_snapshot(OUT/name,rows) for name in ('before','after')]
    need(all(o.get(p/'exit.json')['exit']==0 for p in (OUT,OUT/'before',OUT/'after')),'probe failure')
    log=read(OUT/'boot.log').decode()
    need(re.findall(r'(?m)serial=(\S+)',log)==[g.PROBE],'wrong probe')
    result=dict(log=sha(OUT/'boot.log'),uart=sha(OUT/'uart.bin'),snapshots=reports,code={},no_peer=True)
    for k,data in decode(log).items():
        need(read(OUT/(k+'.bin'))==data,'code mismatch')
        result['code'][k]=sha(OUT/(k+'.bin'))
    return result


def capture():
    need(HERE==media.PEER/'phy_boot.py' and sys.flags.isolated and sys.flags.dont_write_bytecode
         and not sys.flags.optimize,'operator context')
    with (media.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=plan()
        d.owner_guard()
        OUT.mkdir()
        o.once(OUT/'plan.json',p)
        snapshot('before')
        cmd=probe(OUT,TCL,'boot.log')
        with g.p2_port() as fd,(OUT/'console.log').open('xb') as log:
            raw=bytearray()
            g.collect(fd,raw,.3)
            need(not raw and sha(TCL)==GATE,'G active before boot')
            with subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT) as proc:
                start=time.monotonic()
                while time.monotonic()-start<p['boot_observe_s']:
                    g.collect(fd,raw,.05)
                rc=proc.wait()
            (OUT/'uart.bin').write_bytes(raw)
        o.once(OUT/'exit.json',dict(exit=rc))
        g.require_free_retired_probe()
        logs=read(OUT/'boot.log').decode()
        need('OFFSET_TRACE cleanup=running' in logs and 'PHY_AFTER=DMSTATUS' in logs,
             'core restoration not confirmed, no further accesses')
        snapshot('after')
        d.owner_guard()
        need(rc==0,'boot ROM check failed')
        for k,code in decode(logs).items():
            (OUT/(k+'.bin')).write_bytes(code)
        result=review()
        o.once(OUT/'result.json',result)
        return result


if __name__=='__main__':
    os.umask(0o077)
    need(len(sys.argv)==2 and sys.argv[1] in ('check','capture','review'),'check | capture | review')
    print(json.dumps(dict(check=plan,capture=capture,review=review)[sys.argv[1]](),indent=2))
