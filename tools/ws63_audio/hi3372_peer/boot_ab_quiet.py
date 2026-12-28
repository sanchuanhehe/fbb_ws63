"""Recheck the closed two-START fault before the 309 boot comparison.

Only the explicit read-parked operation halts the authenticated G core once
and releases it. No reset, writes, media operations or device reuse here.
"""
import fcntl
import hashlib
import os
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve()
sys.path.insert(0,str(HERE.parent))
import same_member_archive as previous
from same_member_archive import W, w, archive, fields, need, read, sha, get

o=w.o
OUT=o.ART/'hi3372-same-member-quarantine-20261228'
OLD=W/'observed-3372'
PROOF=o.ART/'hi3372-boot-ab-20261228/preflight/g-layout.txt'
STATUS='6d25567b0a74185d231af45cfb2b3986543a2bd1206ce22da5ac5b5a75486226'
DIGEST='96317c399e2a17ed48e8d929c330271a4f1a371503f35e157b3e92f679b8cd01'


def scalars():
    """Only public state, no PCM data, pointers, keys or unused slot bytes."""
    need(sha(PROOF)==STATUS,'wrong DWARF whitelist')
    values=[1,0,0,0,1,0xa2,0,0,1]+[0]*12+[16]
    result={}
    for line,v in zip(read(PROOF).decode().splitlines(),values,strict=True):
        label,addr,n=line.split()
        need(re.fullmatch('[a-z_0-9.]+',label) and label not in result and
             0x60000000<=int(addr,0)<0x60020000 and n in ('1','2','4'),'unsafe projection')
        result[label]=(int(addr,0),int(n),v)
    return result


def program():
    need(sha(W/'operator.tcl')==DIGEST and len(w.layout())==48,'wrong installed read set')
    legacy=archive.legacy
    base=legacy._program(legacy.ExitWindow(W,OUT,'','','',0))
    data=base.replace(o.SIGNED.encode(),w.fg.SIGNED.encode()).replace(
        archive._declarations(base),archive._declarations(read(W/'operator.tcl')))
    mark=b'    } detail]'
    need(data.count(mark)==1,'missing original release catch')
    extra=''.join(f'        dump_image [file join $out "check-{key}.bin"] {addr:#010x} {size}\n'
                  for key,(addr,size,_) in scalars().items())
    result=data.replace(mark,extra.encode()+mark)
    need(result.count(b'hi3372_debug_release')==result.count(w.fg.SIGNED.encode())==1 and
         not any(x in result for x in (b'chip_reset',b'mww ',b'mwb ',b'write_memory',b'PMU=')),
         'not independent read-only isolation')
    return result


def verify_status(fetch):
    measured={}
    for k,(_,n,v) in scalars().items():
        b=fetch('check-'+k+'.bin')
        need(b==v.to_bytes(n,'little'),'owner not idle or identity missing: '+k)
        measured[k]=v
    return measured


def inputs():
    base=previous.replay()
    fields(base,g_final_credit=16,t_final_credit=2,g_group_phase=7,
           parent_down=True,t_fault_parked=True,g_paths_cancelled=True,
           group_removed=False,normal_release=False,same_boot_reuse=False)
    for path,pin in o.PINS.items():
        if path in (o.g.BIN/'openocd',o.g.BIN/'cmsis-dap.cfg',o.g.SDK/'opensource/openocd/tcl/target/hi3372.cfg'):
            need(sha(path)==pin,'changed probe input')
    return dict(prior=base,program_sha256=hashlib.sha256(program()).hexdigest(),
                owner_layout=STATUS,entry=sha(HERE),signed=w.fg.SIGNED,elf=w.G_ELF)


def compare(proof):
    op=get(OUT/'operation.json')
    fields(op,**proof)
    need(read(OUT/'records.tcl')==program(),'observer changed')
    source=lambda name:read(OLD/name)
    fresh=lambda name:read(OUT/name)
    rows=w.layout()
    hashes=archive._compare_records(rows,fresh,source,get(OLD/'result.json'))
    # Keep the original trace checker strict. Verify the *additional*
    # 22 explicit sizes in order and identify them separately in the receipt.
    raw=read(OUT/'records.log')
    lines=raw.splitlines(keepends=True)
    start,=[i for i,line in enumerate(lines) if line.startswith(b'dumped ') and
            sum(x.startswith(b'dumped ') for x in lines[:i])==50]
    pos=start
    for name,(_,n,_) in scalars().items():
        need(re.fullmatch(rb'dumped '+str(n).encode()+rb' bytes in \d+(?:\.\d+)?s .*',lines[pos].strip())
             and lines[pos+1].strip()==b'Dump image success!','missing scalar transfer '+name)
        pos+=2
    need(raw.count(b'Dump image success!')==72 and b'Error:' not in raw,'incomplete isolation')
    archive._trace(b''.join(lines[:start]+lines[pos:]),op['nonce'],rows,
                   read(W/'hi3372-boot-records/records.log'),source('records.log'))
    state=verify_status(fresh)
    return dict(**proof,records=hashes,owner_state=state,log_sha256=sha(OUT/'records.log'),
                original_transfers=50,scalar_transfers=22,stable_terminal=True,cpu_returned=True,
                normal_release=False,group_removed=False,reuse=False,
                scope='Only the historical fault and one stable parked read. No native group deletion.')


def check():
    r=compare(inputs())
    need(get(OUT/'isolation.json')==r,'isolation receipt mismatch')
    return r


def capture():
    need(sys.flags.isolated and sys.dont_write_bytecode and Path.cwd()==o.ROOT and
         HERE==o.PEER/'boot_ab_quiet.py' and OUT.resolve()==OUT,'wrong read scope')
    with o.SELF.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        proof=inputs()
        archive._owners()
        OUT.mkdir(mode=0o700)
        nonce=os.urandom(16).hex()
        for core in ('acpu','bt'):
            name=core+'-expected-code-info.bin'
            with (OUT/name).open('xb') as f:
                f.write(read(OLD/name))
        script=OUT/'records.tcl'
        with script.open('xb') as f:
            f.write(program())
        o.once(OUT/'operation.json',dict(proof,nonce=nonce))
        env=dict(PATH=os.environ['PATH'],LANG='C',LC_ALL='C',PEER_STAGE='isolation',
                 READOUT=str(OUT),MEDIA_SIGNED=w.fg.SIGNED,STAGES_EXIT=nonce)
        with (OUT/'records-console.log').open('xb') as log:
            need(sha(script)==proof['program_sha256'],'wrong read program')
            archive._run_once(o.g.probe_command(OUT/'records.log',script),env,log)
        archive._owners()
        o.once(OUT/'isolation.json',compare(proof))


if __name__=='__main__':
    import json
    need(sys.argv[1:] in (['draft'],['check'],['read-parked']),'draft, read-parked or check')
    if sys.argv[1]=='read-parked':
        capture()
    print(json.dumps(inputs() if sys.argv[1]=='draft' else check(),sort_keys=True,indent=2))
