"""Read the already disconnected G once after the TURN T NMI. No reset or retry."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve()
sys.path.insert(0,str(HERE.parent))
import turn_window as window
import same_member_window as common
from turn_window import W, o, media, fields, sha, read, need, r, q, SERIAL

BASE = W/'observed-3372'
RAW = W/'observe'
PROOF = media.ART/'hi3372-turn-result-20261228'/'fault-before-retired.sha256'
BEFORE = '2d159dc1e913398d797ebd1f4eacb17fec49349d85cbc4b967c2ba651645da27'
ERROR = 'Board fault on 23121309; no host reset requested'


def before():
    need(sha(PROOF)==BEFORE,'wrong TURN pre-read inventory')
    for line in read(PROOF).decode().splitlines():
        digest,entry = line.split('  ./')
        path=W/entry
        need(path.resolve()==path and path.is_relative_to(W) and sha(path)==digest,'changed TURN input '+entry)


def epochs(raw):
    """Return only bytes actually observed on the first boot. Never manufacture an END record."""
    previous=None
    marks={}
    for token in (b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED ',b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=16 ',
                  b'[AUDIOPCM] TX_LEDGER ',b'[AUDIOPCM] END ',b'[AUDIOCTRL] LLCP_END ',
                  b'[AUDIOCTRL] QUERY_VENDOR_RADIO_CRC ',b'APP|exception:8000000c',b'APP|Oops:NMI',
                  b'task:schedule_loop',b'mepc:0x2a4980',b'ra:0x2402ec',b'APP|Reboot core:2 cause 0x2008boot.'):
        at=raw.find(token)
        need(raw.count(token)==1 and at>=0 and (previous is None or previous<at),'TURN fault order '+str(token))
        previous=at
        marks[token.decode()]=at
    cut=raw.index(b'\nName ',marks['[AUDIOCTRL] QUERY_VENDOR_RADIO_CRC '])+1
    need(raw[:cut].endswith(b'[AU\r\n') or raw[:cut].endswith(b'[AU\n'),'unexpected partial record')
    first=raw[:raw.rindex(b'[AU',0,cut)]
    second=raw[previous:]
    need(raw.count(common.t.BOOT)==raw.count(q._PCM)==2 and
         first.count(common.t.BOOT)==1 and second.count(common.t.BOOT)==1 and
         second.count(q._PCM)==1 and b'[AUDIOCTRL] CONNECTION id=0 state=1 ' not in second and
         not q.quiet_t(first) and not q.quiet_t(raw),'mixed boot, reconnection or invalid normal classification')
    q._one(first,'CTRL SERVICE_CHANNEL_RETIRED',generation=1,fault=0,owner_fault=0,native=0,tx=0,rx=0,
           associated=0,queued=0,inflight=0,term_ack=1,term_failed=0,rx_used=0,txpd=0,buffers=0)
    q._one(first,'TX_LEDGER',generation=1,valid=1,submitted=600,programmed=600,returned=600,collected=600,
           free=2,queued=0,inflight=0,done=0)
    q._one(first,'CTRL LLCP_END',close=0,destroyed=1,queued=0,submitted=0,received=0)
    return first,dict(offsets=marks,prefix_len=len(first),prefix_sha256=hashlib.sha256(first).hexdigest(),
                      t_full_sha256=hashlib.sha256(raw).hexdigest(),boots=2)


def check():
    window._only(window.OBSERVED)
    before()
    info=window.ready()
    fields(o.get(W/'observe-attempt/owner.json'),plan=sha(window.PLAN))
    errors=o.get(W/'observe-attempt/failures.json')
    need(len(errors)==1 and read(W/'owners-before.log')==read(W/'owners-after.log'),'mixed fault or changed owners')
    fields(errors[0],kind='RuntimeError',side='T',error=ERROR)
    fields(o.get(W/'observe-exits.json'),ws63=None,fangge=0)
    state=o.get(RAW/'result.json')
    fields(state,**window.base.expected_t(info),start_seen=True,failed=ERROR)
    boundary=state['reset_boundary']
    fields(boundary,version=1,offset=0,uart_offsets={SERIAL:0})
    raw=read(RAW/(SERIAL+'.uart.bin'))
    first,trace=epochs(raw)
    need(boundary['held_observed_s']>=.5 and boundary['quiet_observed_s']>=.2 and
         o.get(RAW/'fixture.json')==window.d.rf.mapping() and
         o.get(RAW/'devices.json')=={SERIAL:window.d.rf.mapping()[SERIAL]} and
         o.get(RAW/'reset-command.json')==common.t.reset_command(common.t.HS,SERIAL,capture_boundary=True,coupler_rf=True)
         and [s for s in read(RAW/'reset.log').splitlines() if s.startswith(b'CAPTURE_RESET_')]==
         [b'CAPTURE_RESET_ASSERTED',b'CAPTURE_RESET_RELEASED'],'unexpected reset or serial')
    marks=o.get(RAW/'label-status-boundaries.json')
    need(set(marks)=={'connected','configured','disconnected'} and
         {k:v['uart_offset'] for k,v in marks.items()}==common.t.label_status_boundaries(first,0) and
         o.get(RAW/'label-status-parent-retired.json')==marks['disconnected'],'T control boundaries')
    row=o.get(BASE/'window.json')
    start=o.get(BASE/'mode-g-start.json')
    marker=o.get(RAW/'announce-request.json')
    armed=o.get(BASE/'armed')
    pos=marker['uart_offset']
    common.marker(first[:pos])
    fields(row,**info,stage='boot',confirmed=True,boot_exit=0,marker=marker,
           vendor_install_boot_sha256=o.log_proof(BASE,'boot'),uart_sha256=sha(BASE/'uart.bin'))
    fields(start,trial=W.name,plan_sha256=info['plan_sha256'],preflight_sha256=sha(BASE/'tcl-preflight.json'),
           armed_sha256=o.arm_digest(W),announce_sha256=sha(RAW/'announce-request.json'),uart_offset=pos,
           announce_monotonic_ns=marker['receipt_monotonic_ns'],
           uart_prefix_sha256=hashlib.sha256(raw[:pos+len(common.t.ANNOUNCE)]).hexdigest())
    for n in (row['marker_seen_ns'],row['pmu_launch_ns']):
        window.g.accept_marker(marker,armed,n)
    need(first.startswith(common.t.ANNOUNCE,pos) and info['g_quiet_stop_ns']<armed and
         row['marker_seen_ns']<=row['pmu_launch_ns']==start['g_start_monotonic_ns']<=
         row['launch_return_monotonic_ns']<=row['window_end_monotonic_ns']-30_000_000_000 and
         start['g_start_unix_ns']==row['live_map_window_unix_ns'] and
         marks['disconnected']['host_unix_ns']>start['g_start_unix_ns'] and
         row['window_end_monotonic_ns']<errors[0]['monotonic_ns'],'unbound or active G')
    g_uart=read(BASE/'uart.bin')
    need(g_uart.count(b'[Connected]')==g_uart.count(b'[Disconnected]')==1 and
         g_uart.index(b'[Connected]')<g_uart.index(b'[Disconnected]') and
         g_uart.count(b'03:09, conn_id:01')==2,'G disconnection evidence absent')
    return info|dict(failed_window=True,normal_release=False,media_pass=False,reusable=False,
                     terminal_trace=trace,fault_reader=sha(HERE),before_sha256=BEFORE,
                     pmu_launch_ns=row['pmu_launch_ns'],g_window_sha256=sha(BASE/'window.json'),
                     uart_sha256=sha(BASE/'uart.bin'),t_window_sha256=sha(RAW/'result.json')),first


def eligible():
    info,_=check()
    o.absent(BASE,'retired-operation.json','result.json','records.log','records-console.log')
    o.absent(BASE,*(name+'.bin' for name in r.layout(W)))
    start=o.get(BASE/'mode-g-start.json')
    need(time.monotonic_ns()>=start['g_start_monotonic_ns']+window.T_SECS*10**9 and
         time.time_ns()>=start['g_start_unix_ns']+window.T_SECS*10**9,'early snapshot')
    return info


def snapshot():
    need(Path.cwd()==media.ROOT and HERE==media.PEER/'turn_fault.py' and Path(__file__).absolute()==HERE
         and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize,'operator context')
    with (media.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        info=eligible()
        window.d.owner_guard()
        return o.snapshot(W,'retired',info)


def records():
    info,first=check()
    receipt,data=r.extract(W,'retired',info)
    fields(receipt,confirmed=False,failed_window=True,snapshot_verified=True,snapshot_exit=0)
    return receipt,data,first


def review():
    row,data,_=records()
    return dict(failed_window=True,normal_release=False,media_pass=False,reusable=False,
                g_parent_down=row['g_parent_down'],receipt=sha(BASE/'result.json'),
                objects=len(data),trace=row['terminal_trace'])


if __name__=='__main__':
    os.umask(0o077)
    actions=dict(check=lambda:check()[0],eligible=eligible,snapshot=snapshot,review=review)
    need(len(sys.argv)==2 and sys.argv[1] in actions,'check | eligible | snapshot | review')
    print(json.dumps(actions[sys.argv[1]](),indent=2,sort_keys=True))
