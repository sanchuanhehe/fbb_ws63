#!/usr/bin/env python3
"""Offline replay of three protected exits. All physical reads are sealed."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
from typing import NamedTuple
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

need,fields=o.need,o.fields


class ExitWindow(NamedTuple):
    trial: Path
    out: Path
    seal: str
    plan: str
    entry: str
    files: int

    @property
    def prior(self):
        return self.trial/'observed-3372'


# Neither the archive, read set nor the destination is operator-selectable.
STAGES=ExitWindow(o.TRIAL,o.ART/'hi3372-media-stages-isolation-20261217',
    'bc94ad766bde16f1fb6d68893230617222e77c999a35300886301e2fa4b46fba',
    '2f3b9be085eb035aad603f2d00f39c1e7314492d58f0347317e4905621551a29',
    'ccc4491b61e6bbf367878538b5c851f22fbe60945bc829166ca4df490a1fe5c8',229)
AC2=ExitWindow(o.AC2,o.ART/'hi3372-media-ac2-isolation-20261217',
    'bf18bb6956d0107d30a44d5b23cbc3155f6b39f176550c78d7bc887e77df727e',
    'eac71d4044737c9c85914f5dfe5cc3de71bb13e58af251e04dd113ddcf45b8be',
    '6486b5877521662d4f792bd4a9ccb82476ee81f9c25ad286b3977676bf8eb3a7',202)
GUARD=ExitWindow(o.GUARD,o.ART/'hi3372-media-guard-isolation-20261217',
    '26ef7daeffcb8bc2fc7a125bf8210f71663820994965673c736bd63c67a83cce',
    'e63a232eb7dd9ebfa5e1813fd5b903e84bf026211b695422be63ea95e98ed4fe',
    '091c1d9f26d668bfb68c73004b20df169da5a8b86fa5007503864df54d0e0d8e',199)


def _sealed(window=STAGES):
    manifest=window.trial/'SHA256SUMS'
    need(window in (STAGES,AC2,GUARD) and window.trial.resolve()==window.trial and o.sha(manifest)==window.seal and
         manifest.stat().st_nlink==1 and o.sha(window.trial/'plan.json')==window.plan and o.sha(o.g_entry(window.trial))==window.entry and
         o.sha(o.TCL)==o.PINS[o.TCL],'wrong archive, plan or G observer')
    lines=manifest.read_text().splitlines()
    files={window.trial/name.removeprefix('./'):sha for sha,name in (line.split('  ',1) for line in lines)}
    need(len(files)==len(lines)==window.files and set(files)==set(p for p in window.trial.rglob('*')
         if p!=manifest and (p.is_symlink() or not p.is_dir())),'changed sealed inventory')
    for p,sha in files.items():
        need(p.is_file() and p.resolve()==p and p.stat().st_nlink==1 and digest(p)==sha,
             'unsealed or shared evidence '+p.name)


def _fault(r, *, ac2=False, guard=False):
    # Preserve the strict first-order rejection, including the post-DOWN unit.
    fields(r,normal_release=False,same_boot_reuse=False,media_pass=None,performance_eligible=False,
           errors={'order':'incomplete first two A4 calls or member return'})
    suite='suite_both_ac2' if ac2 else 'suite_both_ac1'
    fields(r['fangge_checks'],same_member=True,open_member=True,dual_path=True,start_reply=True,
           reverse_start=True,suite_binding=True,first_order=False,retired=False,
           member_credit=False,credit_snapshot=False,stop=False,**{suite:True})
    fields(r['terminal_loss'],fault_remove=True,quarantine=True,a4_reconciled=True,disposition='not_exercised')
    need(not guard or ac2,'guard requires the protected AC2 suite')
    n=90 if guard else 88 if ac2 else 91
    fields(r['media_completions'],seen=n+2,foreign=2,accepted=n,member_events=n,returns=n,raw_total=n,
           paired=n-1,applied=n-1,conflict=1,balanced=False)
    fields(r['loss_tail'],checked=1,returned=1,first_bad=0,reconciled=True)
    tail=r['credit_tail']
    fields(tail,consistent=True,order='down_before_event',delta_observed=True,down_reason=16)
    for key,index,pending in (('down',2*n-1,1),('before',2*n,1),('after',2*n+1,0)):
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


def check(window=STAGES):
    """Only sealed files. No probe inventory, SDK operation, build or new trial."""
    _sealed(window)
    o.no_abort(window.trial)
    info=o.plan(window.trial)
    fields(o.get(window.trial/'observe-exits.json'),fangge=0,ws63=0)
    need(o.read(window.trial/'rf.exit').strip()==b'0','missing RF exit')
    fields(o.get(window.trial/'passive-transition/result.json'),plan_sha256=window.plan,complete=True,restored=True)
    t=window.trial/'observe'
    o.t._check_fault_exit(t,o.read(t/'result.json'),o.profile(window.trial).full)
    uart,offset,quiet=o.t_window(window.trial)
    need(quiet=='connected_then_disconnected','missing T disconnect')
    receipt=o.get(window.prior/'result.json')
    fields(receipt,**info,**o.window_witness(window.trial,info,uart,offset),stage='retired',confirmed=True,
           flash_sha256=o.FULL,t_flash_sha256=o.profile(window.trial).full,snapshot_verified=True,snapshot_exit=0,
           g_parent_down=True,g_disconnect_reason=16,t_quiet=quiet,same_boot_reuse=False,
           snapshot_log_sha256=o.log_proof(window.prior,'retired'))
    o.g.check_rx_base_retirement(window.prior)
    def fetch(key):
        return o.read(window.prior/(key+'.bin'))
    fields(o.g.decode_connection(fetch('connection')),phase_name='disconnected',connected=1,disconnected=1,
           generation=1,connected_generation=1,conn_id=1,disconnect_id=1,address_sdk=o.T_ADDRESS,
           unmatched_callbacks=0,cleanup_timeout=0,disconnect_reason=16)
    for key,decode in [('services',o.g.decode_services),('configuration',o.g.decode_configuration),
                       ('source-identity',o.g.source_record)]:
        row=decode(fetch(key))
        fields(row,generation=1,active=0)
        need(row.get('connection',row.get('conn'))==1,'crossed service owner')
    protected=window in (AC2,GUARD)
    evidence=o.analyse(fetch,uart[offset:],ac2=protected)
    _fault(evidence,ac2=protected,guard=window==GUARD)
    if window==GUARD:
        import rx_edge
        scope=rx_edge.guard_fields(uart[offset:])
        fields(scope,generation=1,cookie=1,handle=1,descriptors=134,first_n=53,ambiguous=0,irq=0)
        fields(scope['coverage'],retained=11,both_valid=11,same_event_8010=4,changed=0)
        fields(evidence['fangge'],generated=90,accepted=90,callbacks=0,consumed=0)
    return dict(trial=window.trial.name,manifest=window.seal,plan_sha256=window.plan,prior_receipt_sha256=o.sha(window.prior/'result.json'),
                serial=o.g.PROBE,objects=46,code_witnesses=2,quarantine=True,normal_release=False,
                same_boot_reuse=False,media_pass=False,snapshot_verified=False)


def _program(window=STAGES):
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
set original [file join [file dirname $out] @PRIOR@ observed-3372]
if {$out ne {@OUT@} || [file tail $out] ne "@FOLDER@" ||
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
    need(re.fullmatch(r'[/a-zA-Z0-9._-]+',str(window.out)),'invalid Tcl path')
    prefix=prefix.replace('@PRIOR@',window.trial.name).replace('@FOLDER@',window.out.name)
    prefix=prefix.replace('@SIGNED@',o.SIGNED).replace('@OUT@',str(window.out))
    guard+='if {[dict get $before allhalted]} {error "unexpected prior halt"}\n'
    program=prefix+declarations+precheck+guard+'echo "STAGES_EXIT=$::env(STAGES_EXIT)"\n'+body+'\necho "PEER_STAGE_OK=$stage"\nshutdown\n'
    need(not any(s in guard+body for s in ('reset','PMU','boot','mww','mwb','write_memory')) and
         program.count('hi3372_debug_release')==1,'unsafe exit Tcl')
    return program.encode()


def _compare(prior,window=STAGES):
    """The only admissible reread is the exact earlier state with a new probe trace."""
    need(window.out.resolve()==window.out and window.out.is_dir(),'missing isolation folder')
    operation=o.get(window.out/'operation.json')
    entry=o.sha(SELF)
    if window.out==o.ART/'hi3372-media-stages-isolation-20261217':
        need(o.sha(window.out/'operation.json')=='12f18732301d0d2fee7211a1b64068bb20373fccd1949f71c16273478aef6d29',
             'not the archived read operation')
        entry='e13ae75877c03b2c704907a7dbbba8143d4639ea60eb7430988bddc8c1462bde'
    elif window.out in (o.ART/'hi3372-media-ac2-isolation-20261217',
                        o.ART/'hi3372-media-guard-isolation-20261217'):
        manifest=window.out/'SHA256SUMS'
        archive,seal,entry=(
            (AC2,'7e1ef1195e77e276568af7f974c6c430d21293a64e5ac69fb6c50c1873b62a9d',
             '8a65ab2c6597479c5cdb292b63546edb0960a669aaf5b97d5d543d9181aa0e33')
            if window.out==o.ART/'hi3372-media-ac2-isolation-20261217' else
            (GUARD,'7e01bce97884b39866f9605058706d4c36b65c69c6b4782da85a0e054a899e50',
             'de2f114dc2cbaad77d364a60cfa31053f3d5c84fb0ef44d3a78d318a1e292b09'))
        need(window==archive and o.sha(manifest)==seal,'missing or changed AC2 exit seal')
        lines=manifest.read_text().splitlines()
        need(len(lines)==56 and all(o.sha(window.out/name)==want
             for want,name in (row.split('  ',1) for row in lines)),'changed AC2 exit evidence')
    fields(operation,**prior,entry_sha256=entry,program_sha256=o.sha(window.out/'records.tcl'))
    nonce=operation['nonce']
    need(re.fullmatch('[0-9a-f]{32}',nonce) and o.read(window.out/'records.tcl')==_program(window),'invalid read lease')
    log=o.log_proof(window.out,'isolation')
    lines=o.read(window.out/'records.log').decode().splitlines()
    events=[s.split('=')[0] for s in lines if s.startswith(('BEFORE=','STAGES_EXIT=','AFTER=','PEER_STAGE_OK='))]
    need(events==['BEFORE','STAGES_EXIT','AFTER','PEER_STAGE_OK'] and 'STAGES_EXIT='+nonce in lines,
         'wrong probe operation')
    def times(d):
        return [s.split()[4] for s in (d/'records.log').read_text().splitlines() if s.startswith('dumped ')]
    stamps=times(window.out)
    need(len(stamps)==48 and stamps not in (times(window.prior),times(o.outdir(window.trial,'idle'))),'copied read trace')
    receipt=o.get(window.prior/'result.json')
    hashes={}
    def same(filename,size):
        p=window.out/filename
        raw=o.read(p)
        need(p.stat().st_nlink==1 and len(raw)==size and raw==o.read(window.prior/filename),'changed '+filename)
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
                       operation_sha256=o.sha(window.out/'operation.json'),probe_exit=0)


def _inventory(final,window=STAGES):
    names={name+'.bin' for name in o.layout()}|{f'{c}-{s}-code-info.bin'
          for c in ('acpu','bt') for s in ('expected','live')}
    names.update(('operation.json','records.tcl','records.log','records-console.log'))
    if final:
        names.update(('result.json','isolation.json'))
        if (window.out/'SHA256SUMS').exists():
            names.add('SHA256SUMS')
    need(window.out.resolve()==window.out and window.out.is_dir() and {p.name for p in window.out.iterdir()}==names and
         all(o.iq._file(p).stat().st_nlink==1 for p in window.out.iterdir()),'extra or shared output')


def verify(window=STAGES):
    """Offline recheck of the isolated snapshot and its own receipts."""
    _inventory(True,window)
    hashes,proof=_compare(check(window),window)
    fields(dict(result=o.get(window.out/'result.json'),isolation=o.get(window.out/'isolation.json')),result=hashes,isolation=proof)
    return proof


def _installed(window=STAGES):
    need(Path.cwd()==ROOT and window.out.resolve()==window.out and
         window==GUARD and window.out==o.ART/'hi3372-media-guard-isolation-20261217','wrong installed exit path')
    o.absent(window.out.parent,window.out.name)
    need(hashlib.sha256(_program(window)).hexdigest()=='e09d672e618454663e9e9b2143ab926358f6dcf5ded91ad436f21fb3f9e2c2e1',
         'unreviewed GUARD exit script')
    # Pinned binary, configuration, symbols, readback and loader receipts. All offline.
    o.static_check(window.trial)
    info=o.board_inputs(window.trial,o.plan(window.trial)|o.prior(window.trial)|o.g_install(window.trial))
    fields(o.get(window.prior/'result.json'),**info,**o.raw_witness(window.trial,'retired'))


def reread(window=STAGES):
    """Explicit one-shot only. A failed attempt keeps its folder and cannot be retried."""
    need(SELF==PEER/'media_stages_exit.py','install reviewed module first')
    need(window is GUARD and window.out!=o.ART/'hi3372-media-guard-isolation-20261217',
         'archived read is sealed')
    with o.SELF.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prior=check(window)
        _installed(window)
        program=_program(window)
        nonce=os.urandom(16).hex()
        env=dict(PATH=os.environ['PATH'],LANG='C',LC_ALL='C',PEER_STAGE='isolation',
                 READOUT=str(window.out),MEDIA_SIGNED=o.SIGNED,STAGES_EXIT=nonce)
        o.g.require_free_retired_probe()
        window.out.mkdir(mode=0o700)
        for core in ('acpu','bt'):
            name=core+'-expected-code-info.bin'
            with (window.out/name).open('xb') as f:
                f.write(o.read(window.prior/name))
        script=window.out/'records.tcl'
        with script.open('xb') as f:
            f.write(program)
        o.once(window.out/'operation.json',dict(prior,nonce=nonce,entry_sha256=o.sha(SELF),
                                        program_sha256=hashlib.sha256(program).hexdigest()))
        args=o.g.probe_command(window.out/'records.log',script)
        with (window.out/'records-console.log').open('xb') as log:
            need(o.read(script)==program and script.stat().st_nlink==1,'changed Tcl')
            o.g.require_free_retired_probe()
            try:
                with subprocess.Popen(args,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True) as proc:
                    need(proc.wait(timeout=45)==0,'probe failed, confirm return to running')
            finally:
                o.g.require_free_retired_probe()
        _inventory(False,window)
        need(check(window)==prior,'changed seal or parent')
        hashes,proof=_compare(prior,window)
        o.once(window.out/'result.json',hashes)
        o.once(window.out/'isolation.json',proof)
        return verify(window)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    actions=dict(check=check,verify=verify)
    cli.add_argument('action',choices=actions)
    source=cli.add_mutually_exclusive_group()
    source.add_argument('--ac2',action='store_true',help='select the frozen AC2 window')
    source.add_argument('--guard',action='store_true',help='select the frozen GUARD window')
    args=cli.parse_args()
    print(json.dumps(actions[args.action](GUARD if args.guard else AC2 if args.ac2 else STAGES),indent=2))
