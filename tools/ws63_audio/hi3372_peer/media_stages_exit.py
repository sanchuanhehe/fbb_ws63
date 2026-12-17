#!/usr/bin/env python3
"""Frozen MEDIA_STAGES fault exit. Only 'reread' opens a probe, once, after installation."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode=True
SELF=Path(__file__).resolve()
ROOT=next(p for p in SELF.parents if (p/'tools/ws63_audio/hi3372_peer').is_dir())
PEER=ROOT/'tools/ws63_audio/hi3372_peer'
sys.path.insert(0,str(PEER))
import media_observe as o
from verify_evidence import digest

TRIAL=ROOT/'artifacts/ws63-audio/hi3372-media-stages-20261217'
OUT=TRIAL.parent/'hi3372-media-stages-isolation-20261217'
OLD=TRIAL/'observed-3372'
SEAL='bc94ad766bde16f1fb6d68893230617222e77c999a35300886301e2fa4b46fba'
PLAN='2f3b9be085eb035aad603f2d00f39c1e7314492d58f0347317e4905621551a29'
ENTRY='ccc4491b61e6bbf367878538b5c851f22fbe60945bc829166ca4df490a1fe5c8'
need,fields=o.need,o.fields


def _sealed():
    manifest=TRIAL/'SHA256SUMS'
    need(TRIAL==o.TRIAL and TRIAL.resolve()==TRIAL and o.sha(manifest)==SEAL and
         manifest.stat().st_nlink==1 and o.sha(TRIAL/'plan.json')==PLAN and o.sha(o.g_entry(TRIAL))==ENTRY and
         o.sha(o.TCL)==o.PINS[o.TCL],'wrong archive, plan or G observer')
    lines=manifest.read_text().splitlines()
    files={TRIAL/name.removeprefix('./'):sha for sha,name in (line.split('  ',1) for line in lines)}
    need(len(files)==len(lines)==229 and set(files)==set(p for p in TRIAL.rglob('*')
         if p!=manifest and (p.is_symlink() or not p.is_dir())),'changed sealed inventory')
    for p,sha in files.items():
        need(p.is_file() and p.resolve()==p and p.stat().st_nlink==1 and digest(p)==sha,
             'unsealed or shared evidence '+p.name)


def _fault(r):
    # Preserve the strict first-order rejection, including the post-DOWN unit.
    fields(r,normal_release=False,same_boot_reuse=False,media_pass=None,performance_eligible=False,
           errors={'order':'incomplete first two A4 calls or member return'})
    fields(r['fangge_checks'],same_member=True,open_member=True,dual_path=True,start_reply=True,
           reverse_start=True,suite_binding=True,suite_both_ac1=True,first_order=False,retired=False,
           member_credit=False,credit_snapshot=False,stop=False)
    fields(r['terminal_loss'],fault_remove=True,quarantine=True,a4_reconciled=True,disposition='not_exercised')
    fields(r['media_completions'],seen=93,foreign=2,accepted=91,member_events=91,returns=91,raw_total=91,
           paired=90,applied=90,conflict=1,balanced=False)
    fields(r['loss_tail'],checked=1,returned=1,first_bad=0,reconciled=True)
    tail=r['credit_tail']
    fields(tail,consistent=True,order='down_before_event',delta_observed=True,down_reason=16)
    for key,index,pending in (('down',181,1),('before',182,1),('after',183,0)):
        fields(tail['samples'][key],order=index,flags=171,pending=pending,credit=16-pending,row_conn=65535,row_state=0)
    fields(r['boundary'],complete=True,identity=dict(generation=1,conn=1,member=162,set=8,slot=0))
    for key in ('local_stop_exit','peer_stop_exit'):
        fields(r['boundary']['samples'][key],generation=1,member=162,stopping=1,stopped=0,
               global_credit=16,in_flight=0,authorized=0)
    fields(r['opening'],released=0,member_retired=0,pending=0)
    fields(r['paths'],ready=True,retired=False,pending=0,conflicts=0)
    fields(r['fault_owners'],same_member=True,both_cancelled=True,group_counts=[0,0],list_empty=True,
           flags=dict(stop=True,cancel=True,invalid=False))
    fields(r['reverse'],generation=1,conn=1,phase=5)
    tail_t=r['ws63']['fault_tx_final']
    fields(tail_t,accounted=True,native_retired=True,public_balanced=True,same_source=True,cancelled_before_dispatch=0)
    fields(tail_t['record'],submitted=98,dispatch=98,unconfirmed=98,cancelled=0)
    ledger,=r['ws63']['TX_LEDGER']
    fields(ledger,generation=1,valid=1,submitted=98,programmed=98,returned=98,collected=98,
           free=2,queued=0,inflight=0,done=0,irq=0)
    need(r['ws63_pools']==dict(parent=1,tx_used=0,rx_used=0,credits=2,native_rx=0,txpd=0,
         buffers=0,queued=0,inflight=0,completed=0,irq=0),'unsettled T pools')


def check():
    """Only sealed files. No probe inventory, SDK operation, build or new trial."""
    _sealed()
    o.no_abort(TRIAL)
    info=o.plan(TRIAL)
    fields(o.get(TRIAL/'observe-exits.json'),fangge=0,ws63=0)
    need(o.read(TRIAL/'rf.exit').strip()==b'0','missing RF exit')
    fields(o.get(TRIAL/'passive-transition/result.json'),plan_sha256=PLAN,complete=True,restored=True)
    t=TRIAL/'observe'
    o.t._check_fault_exit(t,o.read(t/'result.json'),o.T_FULL)
    uart,offset,quiet=o.t_window(TRIAL)
    need(quiet=='connected_then_disconnected','missing T disconnect')
    receipt=o.get(OLD/'result.json')
    fields(receipt,**info,**o.window_witness(TRIAL,info,uart,offset),stage='retired',confirmed=True,
           flash_sha256=o.FULL,t_flash_sha256=o.T_FULL,snapshot_verified=True,snapshot_exit=0,
           g_parent_down=True,g_disconnect_reason=16,t_quiet=quiet,same_boot_reuse=False,
           snapshot_log_sha256=o.log_proof(OLD,'retired'))
    o.g.check_rx_base_retirement(OLD)
    def fetch(key):
        return o.read(OLD/(key+'.bin'))
    fields(o.g.decode_connection(fetch('connection')),phase_name='disconnected',connected=1,disconnected=1,
           generation=1,connected_generation=1,conn_id=1,disconnect_id=1,address_sdk=o.T_ADDRESS,
           unmatched_callbacks=0,cleanup_timeout=0,disconnect_reason=16)
    for key,decode in [('services',o.g.decode_services),('configuration',o.g.decode_configuration),
                       ('source-identity',o.g.source_record)]:
        row=decode(fetch(key))
        fields(row,generation=1,active=0)
        need(row.get('connection',row.get('conn'))==1,'crossed service owner')
    _fault(o.analyse(fetch,uart[offset:]))
    return dict(trial=TRIAL.name,manifest=SEAL,plan_sha256=PLAN,prior_receipt_sha256=o.sha(OLD/'result.json'),
                serial=o.g.PROBE,objects=46,code_witnesses=2,quarantine=True,normal_release=False,
                same_boot_reuse=False,media_pass=False,snapshot_verified=False)


def _program():
    """Use only pinned declarations, guard and read/release body. No boot dispatcher."""
    text=o.read(o.TCL).decode()
    need(hashlib.sha256(text.encode()).hexdigest()==o.PINS[o.TCL],'changed G Tcl')
    declarations=text[text.index('set objects {'):text.index('if {[info exists ::env(MEDIA_PREFLIGHT)]}')]
    start=text.index('proc verify_code_info')
    guard=text[start:text.index('if {$stage eq "boot"}',start)]
    body=text[text.index('    set rd [catch {'):text.index('\n}\necho "PEER_STAGE_OK')]
    # A private, fresh folder. Stop on the first change, still in the stock release catch.
    prefix='''set stage isolation
set out $::env(READOUT)
set original [file join [file dirname $out] hi3372-media-stages-20261217 observed-3372]
if {$out ne {@OUT@} || [file tail $out] ne "hi3372-media-stages-isolation-20261217" ||
    [string length $::env(STAGES_EXIT)] != 32 || [info exists ::env(MEDIA_PREFLIGHT)] ||
    [file tail [file dirname $out]] ne "ws63-audio" ||
    $::env(PEER_STAGE) ne $stage || $::env(MEDIA_SIGNED) ne "@SIGNED@" ||
    ![file isfile [file join $out operation.json]] ||
    ![file isfile [file join $original result.json]] ||
    [file exists [file join $out result.json]] ||
    [info exists ::env(PEER_LIVE_MAP)] || [info exists ::env(PEER_LAYOUT)] ||
    [info exists ::env(PEER_BCPU_STATUS_WINDOW)]} {error "invalid exit lease"}
proc retained_bytes {path} {
    set f [open $path rb]
    set data [read $f]
    close $f
    return $data
}
'''
    precheck='''foreach {name symbol address size} $objects {
    if {[file exists [file join $out "$name.bin"]] ||
        ![file isfile [file join $original "$name.bin"]]} {error "unexpected object $name"}
}
foreach core {acpu bt} {
    set expected [file join $out "$core-expected-code-info.bin"]
    if {[file exists [file join $out "$core-live-code-info.bin"]] ||
        [retained_bytes $expected] ne [retained_bytes [file join $original "$core-live-code-info.bin"]]} {
        error "wrong code witness"
    }
}
'''
    dump='dump_image [file join $out "$name.bin"] $address $size'
    need(body.count(dump)==1,'missing fixed dump')
    body=body.replace(dump,dump+'''
            if {[retained_bytes [file join $out "$name.bin"]] ne [retained_bytes [file join $original "$name.bin"]]} {
                error "changed retired object $name"
            }''')
    need(re.fullmatch(r'[/a-zA-Z0-9._-]+',str(OUT)),'invalid Tcl path')
    prefix=prefix.replace('@SIGNED@',o.SIGNED).replace('@OUT@',str(OUT))
    guard+='if {[dict get $before allhalted]} {error "unexpected prior halt"}\n'
    program=prefix+declarations+precheck+guard+'echo "STAGES_EXIT=$::env(STAGES_EXIT)"\n'+body+'\necho "PEER_STAGE_OK=$stage"\nshutdown\n'
    need(not any(s in guard+body for s in ('reset','PMU','boot','mww','mwb','write_memory')) and
         program.count('hi3372_debug_release')==1,'unsafe exit Tcl')
    return program.encode()


def _compare(prior):
    """The only admissible reread is the exact earlier state with a new probe trace."""
    need(OUT.resolve()==OUT and OUT.is_dir(),'missing isolation folder')
    operation=o.get(OUT/'operation.json')
    entry=o.sha(SELF)
    if OUT==o.ART/'hi3372-media-stages-isolation-20261217':
        need(o.sha(OUT/'operation.json')=='12f18732301d0d2fee7211a1b64068bb20373fccd1949f71c16273478aef6d29',
             'not the archived read operation')
        entry='e13ae75877c03b2c704907a7dbbba8143d4639ea60eb7430988bddc8c1462bde'
    fields(operation,**prior,entry_sha256=entry,program_sha256=o.sha(OUT/'records.tcl'))
    nonce=operation['nonce']
    need(re.fullmatch('[0-9a-f]{32}',nonce) and o.read(OUT/'records.tcl')==_program(),'invalid read lease')
    log=o.log_proof(OUT,'isolation')
    lines=o.read(OUT/'records.log').decode().splitlines()
    events=[s.split('=')[0] for s in lines if s.startswith(('BEFORE=','STAGES_EXIT=','AFTER=','PEER_STAGE_OK='))]
    need(events==['BEFORE','STAGES_EXIT','AFTER','PEER_STAGE_OK'] and 'STAGES_EXIT='+nonce in lines,
         'wrong probe operation')
    def times(d):
        return [s.split()[4] for s in (d/'records.log').read_text().splitlines() if s.startswith('dumped ')]
    stamps=times(OUT)
    need(len(stamps)==48 and stamps not in (times(OLD),times(o.outdir(TRIAL,'idle'))),'copied read trace')
    receipt=o.get(OLD/'result.json')
    hashes={}
    def same(filename,size):
        p=OUT/filename
        raw=o.read(p)
        need(p.stat().st_nlink==1 and len(raw)==size and raw==o.read(OLD/filename),'changed '+filename)
        return hashlib.sha256(raw).hexdigest()
    for name,(_,_,size) in o.layout().items():
        hashes[name+'_sha256']=same(name+'.bin',size)
    for core in ('acpu','bt'):
        live=same(core+'-live-code-info.bin',72)
        need(live==same(core+'-expected-code-info.bin',72),'crossed code')
        hashes[core+'_live_code_info_sha256']=live
    fields(receipt,**hashes)
    need(len(hashes)==48,'missing reread')
    return hashes,dict(prior,snapshot_verified=True,snapshot_log_sha256=log,
                       operation_sha256=o.sha(OUT/'operation.json'),probe_exit=0)


def _inventory(final):
    names={name+'.bin' for name in o.layout()}|{f'{c}-{s}-code-info.bin'
          for c in ('acpu','bt') for s in ('expected','live')}
    names.update(('operation.json','records.tcl','records.log','records-console.log'))
    if final:
        names.update(('result.json','isolation.json'))
        if (OUT/'SHA256SUMS').exists():
            names.add('SHA256SUMS')
    need(OUT.resolve()==OUT and OUT.is_dir() and {p.name for p in OUT.iterdir()}==names and
         all(o.iq._file(p).stat().st_nlink==1 for p in OUT.iterdir()),'extra or shared output')


def verify():
    """Offline recheck of the isolated snapshot and its own receipts."""
    _inventory(True)
    hashes,proof=_compare(check())
    fields(dict(result=o.get(OUT/'result.json'),isolation=o.get(OUT/'isolation.json')),result=hashes,isolation=proof)
    return proof


def _installed():
    need(Path.cwd()==ROOT and OUT.resolve()==OUT and
         OUT==o.ART/'hi3372-media-stages-isolation-20261217','wrong installed exit path')
    o.absent(OUT.parent,OUT.name)
    # Pinned binary, configuration, symbols, readback and loader receipts. All offline.
    o.static_check(TRIAL)
    info=o.board_inputs(TRIAL,o.plan(TRIAL)|o.prior()|o.g_install(TRIAL))
    fields(o.get(OLD/'result.json'),**info,**o.raw_witness(TRIAL,'retired'))


def reread():
    """Explicit one-shot only. A failed attempt keeps its folder and cannot be retried."""
    need(SELF==PEER/'media_stages_exit.py','install reviewed module first')
    need(OUT!=o.ART/'hi3372-media-stages-isolation-20261217','reread completed and sealed')
    with o.SELF.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prior=check()
        _installed()
        program=_program()
        nonce=os.urandom(16).hex()
        env=dict(PATH=os.environ['PATH'],LANG='C',LC_ALL='C',PEER_STAGE='isolation',
                 READOUT=str(OUT),MEDIA_SIGNED=o.SIGNED,STAGES_EXIT=nonce)
        o.g.require_free_retired_probe()
        OUT.mkdir(mode=0o700)
        for core in ('acpu','bt'):
            name=core+'-expected-code-info.bin'
            with (OUT/name).open('xb') as f:
                f.write(o.read(OLD/name))
        script=OUT/'records.tcl'
        with script.open('xb') as f:
            f.write(program)
        o.once(OUT/'operation.json',dict(prior,nonce=nonce,entry_sha256=o.sha(SELF),
                                        program_sha256=hashlib.sha256(program).hexdigest()))
        args=o.g.probe_command(OUT/'records.log',script)
        with (OUT/'records-console.log').open('xb') as log:
            need(o.read(script)==program and script.stat().st_nlink==1,'changed Tcl')
            o.g.require_free_retired_probe()
            try:
                with subprocess.Popen(args,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True) as proc:
                    need(proc.wait(timeout=45)==0,'probe failed, confirm return to running')
            finally:
                o.g.require_free_retired_probe()
        _inventory(False)
        need(check()==prior,'changed seal or parent')
        hashes,proof=_compare(prior)
        o.once(OUT/'result.json',hashes)
        o.once(OUT/'isolation.json',proof)
        return verify()


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    actions=dict(check=check,verify=verify,reread=reread)
    cli.add_argument('action',choices=actions)
    print(json.dumps(actions[cli.parse_args().action](),indent=2))
