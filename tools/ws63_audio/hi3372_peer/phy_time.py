"""One AP0 read of public Hi3372 timing code after TURN. No reset, no scan, no RF."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import turn_fault
from turn_window import W, media, g, d, fields, sha, need, read

BASE = media.ART/'hi3372-ft2-rom-20261228'
SOURCE = HERE.with_suffix('.tcl')
PINS = {
    0: 'c5c3d4dc478e5bc75d2d00bf27df719bfd8cfc9df0ce67408a2a0fce8c54c728',
    4: '5ed9c067fe55b6c0ea04a8d9c1dd078a6afd4b8cafafcde39da211bcc175c657',
    8: 'b477ca67e6ac261b7ade967d6a665500dd7e8e7db5012037f3090ca7a2ba8ebf',
}
LOG = BASE/'read.log'
TCL = BASE/'read.tcl'
INVOKE = b'''
init
set status [phy_rom_ap0_once]
echo "PHY_BEFORE=[dict get $status before]"
foreach pass [dict get $status reads] {
    foreach {base bytes} $pass {echo "PHY_CODE=$base,$bytes"}
}
echo "PHY_AFTER=[dict get $status after]"
shutdown
'''


def check():
    fields(turn_fault.review(), g_parent_down=True, objects=50, failed_window=True, reusable=False,
           receipt='bd65424bec8f68d5a6a1e3849f279228926415a467ad904a3f390747f3cfe1af')
    f = media.ART/'hi3372-turn-result-20261228/bound/ledger.json'
    need(sha(f)=='17424ac571a12c8e656466cba69f0bb3ba8da8dc5ab4bf14809ef8297d71c0de','retirement record changed')
    ledger=json.loads(read(f))
    need(all(ledger['g_resources'].values()) and ledger['g_credit']['balanced'] and
         ledger['t_channel_retired'], 'active previous transaction')
    need(HERE == media.PEER/'phy_time.py' and Path.cwd()==media.ROOT and
         sha(SOURCE)=='b3989c3878d0c7e2869ad0dcf18cfd3f90ae993e89f2f4b22a83d914f4542800','observer inputs')
    cmd = g.probe_command(LOG,TCL)
    for i,expected in PINS.items():
        need(sha(Path(cmd[i]))==expected,'probe image or configuration changed')
    return cmd


def decode(raw):
    need(raw.count(b'PHY_BEFORE=')==raw.count(b'PHY_AFTER=')==1 and
         raw.count(b'PHY_CODE=')==4 and b'Error:' not in raw, 'incomplete or rejected observation')
    rows = re.findall(rb'PHY_CODE=(0x[a-f0-9]+),([0-9a-f]+)\r?$',raw,re.M)
    need(len(rows)==4 and rows[:2]==rows[2:] and
         [(int(a,0),len(d)) for a,d in rows[:2]]==[(0xaed4e,216),(0xaede0,264)],'unexpected code window')
    return {a.decode():bytes.fromhex(d.decode()) for a,d in rows[:2]}


def capture():
    need(sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize,
         'use isolated Python')
    os.umask(0o077)
    with (media.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        cmd=check()
        d.owner_guard()
        g.require_free_retired_probe()
        BASE.mkdir()
        with TCL.open('xb') as f:
            f.write(read(SOURCE)+INVOKE)
        data=dict(argv=cmd,operator=sha(HERE),script=sha(TCL),probe_files=PINS,reset=False,
                  reply_bytes=240,passes=2,retry=False,media=False)
        with (BASE/'request.json').open('x') as f:
            json.dump(data,f,indent=2)
        with (BASE/'console.log').open('xb') as f:
            status=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
        with (BASE/'exit.json').open('x') as f:
            json.dump(dict(status=status,log=sha(LOG)),f)
        need(status==0,'public ROM observer failed')
        for name,code in decode(read(LOG)).items():
            with (BASE/(name+'.bin')).open('xb') as f:
                f.write(code)
        return {'verified':True, 'log':sha(LOG)}


if __name__=='__main__':
    need(len(sys.argv)==2 and sys.argv[1] in ('check','capture','decode'),'check | capture | decode')
    print({'check':lambda: bool(check()),'capture':capture,
           'decode':lambda:{k:len(v) for k,v in decode(read(LOG)).items()}}[sys.argv[1]]())
