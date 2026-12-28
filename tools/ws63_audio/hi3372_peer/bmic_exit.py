"""Recover only the never-started G readout of one finished BMIC_INPUT window.
'check' and 'verify' are offline. 'snapshot' cannot launch a peer or repeat a read.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import media_observe as o
import bmic_window as w
import deploy_309 as d

T = w.INPUT
G = T/'observed-3372'
ABORT = 'c5c8f0d6482db8d897ce28316698e0ce06fa941d7677326947001c4bf2e16fd8'
PLAN = '7e00b0781cf07096694ca4dab2cf44731ed0414cef3264577558f33c4003aeed'
ARMED = 'c66397d2d1fa7349e9ddd209c68155c5f0b9dd69d2df00f4513f97802f28e774'
ERROR = 'T parent retirement unproven'


def normal_t(data):
    """Check state 98 on the actual control flow, without reordering any records."""
    o.need(data.count(o.t.BOOT)==1 and not any(x in data for x in (
        b'[AUDIOCTRL] FAIL ', b'FAULT_TX_FINAL ', b'SERVICE_CHANNEL_FAULT_RETIRED ',
        b'APP|exception:', b'Load access fault')), 'not a single normal T exit')
    lines = data.splitlines()
    def records(tag, count=1, owner='AUDIOCTRL'):
        prefix = f'[{owner}] {tag} '.encode()
        matches = [(i,line.split()[2:]) for i,line in enumerate(lines,1) if line.startswith(prefix)]
        o.need(len(matches)==count==data.count(prefix), 'missing or duplicate '+tag)
        return matches
    def at(record, **facts):
        n,tokens = record
        for k,v in facts.items():
            o.need([s for s in tokens if s.startswith(k.encode()+b'=')]==[f'{k}={v}'.encode()],
                   'wrong '+k)
        return n
    enter,leave = records('CONNECTION',2)
    positions = dict(
        up=at(enter,id=0,state=1,reason=0,irq=0),
        auth=at(*records('QUERY_NATIVE_AUTH_READY'),generation=1,conn=0,acb=0,auth_seen=1,pair_seen=1,
                protection=3840,sealed=1,irq=0),
        channel=at(*records('SERVICE_CHANNEL_RETIRED'),generation=1,fault=0,owner_fault=0,native=0,
                   tx=0,rx=0,associated=0,queued=0,inflight=0,term_queued=1,term_ack=1,term_failed=0,
                   rx_used=0,txpd=0,buffers=0,irq=0),
        down=at(leave,id=0,state=2,reason=16,irq=0),
        ledger=at(*records('TX_LEDGER',owner='AUDIOPCM'),generation=1,valid=1,submitted=300,
                  programmed=300,returned=300,collected=300,cancelled=0,expired=0,security=0,
                  free=2,queued=0,inflight=0,done=0,irq=0),
        installer=at(*records('BMIC_INPUT_RETIRED'),generation=1,epoch=1,acb=0,iob=1,
                     installed=1,checked=1,matched=1,retired=1,irq=0),
        cleared=at(*records('PARENT_MATERIAL_RETIRED'),generation=1,fault=0,cleared=1,
                   scope='private-copy-only',irq=0),
        retired=at(*records('PARENT_AUTH_RETIRED'),generation=1,fault=0,notification_error=0,irq=0),
        close=at(*records('LLCP_END'),close=0,destroyed=1,queued=0,submitted=0,received=0),
        end=at(*records('END'),bound=1,native_disconnect=1,detach_failed=0,scope='pcm-control'),
        query=at(*records('QUERY_RESPONDER_END'),version=2,generation=1,conn=0,state=98,down=1,
                 reason=16,pair_events=1,pair_status=0,auth_events=1,auth_status=0,auth_info=1,
                 foreign=0,invalid=0,irq=0))
    o.need(list(positions.values())==sorted(positions.values()),'wrong normal T report order')
    return positions


def check():
    o.need(o.sha(T/'plan.json')==PLAN and o.sha(w.INPUT_SETUP/'armed.sha256')==ARMED and
           o.sha(T/'media-abort.json')==ABORT and
           o.sha(w.INPUT_SETUP/'retired.log')=='29fe48ad0e2e69e1beb850c737daa84847874c8aea8c5c24b388576ee252bd53',
           'different original gate')
    o.fields(o.get(T/'media-abort.json'),trial=T.name,stage='retired',error=ERROR)
    o.absent(T,'mode-abort.json','live-map-go','passive-transition','passive-inventory','rf.exit','rf.log')
    o.fields(o.get(T/'observe-exits.json'),ws63=0,fangge=0)
    o.need(o.sha(T/'observe/result.json')=='15863566f3df7dee9797e670c485bc67eb5844297aafe9ab7a06a61030b1cb4b'
           and o.sha(G/'window.json')=='56c42075ebc6a0fb1c238131b33394f20a7f96bcb4c1526e9e96c48d40e317c5',
           'wrong G or T window')
    o.static_check(T)
    info = o.board_inputs(T,o.plan(T)|o.prior(T)|o.g_install(T))
    raw = o.read(T/'observe/23121309.uart.bin')
    r = o.get(T/'observe/result.json')
    o.fields(r,serial='23121309',image=w.input_spec().signed,package_sha256=w.input_spec().package,
             readback_sha256=w.input_spec().full,uart_sha256='7c62e8169612924f90c041999c2e09aa0349487d2dc6af54ae9860bbb403c5c2',
             window_seconds=30,query_media=True,nominal_source_ms=3000,boot_count=1,start_seen=True,
             iq_captures=0,installation_receipt=w.INPUT_CHECK)
    off = r['reset_boundary']['offset']
    o.need(type(off) is int and 0<=off<len(raw) and o.sha(T/'observe/23121309.uart.bin')==r['uart_sha256']
           and 30<=r['elapsed_seconds']<60 and o.t.BOOT not in raw[:off],'changed T epoch')
    order = normal_t(raw[off:])
    attested = o.window_witness(T,info,raw,off)
    o.need(o.get(T/'media-abort.json')['monotonic_ns']>=o.get(G/'window.json')['window_end_monotonic_ns'],
           'observer stopped before window end')
    return dict(info,**attested,t_quiet='state98_after_auth_retirement',terminal_lines=order,
                failed_window=True,window_error=ERROR,original_abort_sha256=ABORT)


def verify():
    info = check()
    row = o.get(G/'result.json')
    o.fields(row,**info,stage='retired',snapshot_exit=0,snapshot_verified=True,confirmed=False,
             **o.raw_witness(T,'retired'))
    return dict(stage='retired',original_window_gate=False,snapshot_verified=True,
                g_parent_down=row.get('g_parent_down'),decode_error=row.get('record_decode_error'),
                t_normal_order=info['terminal_lines'],receipt=o.sha(G/'result.json'))


def snapshot():
    o.need(sys.flags.isolated and sys.dont_write_bytecode and Path.cwd()==o.ROOT and
           T==o.ART/'hi3372-bmic-input-20261228' and T.resolve()==T,'wrong location')
    with o.SELF.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        info = check()
        subprocess.run(['sha256sum','--quiet','-c',str(w.INPUT_SETUP/'armed.sha256')],check=True)
        o.absent(G,'retired-operation.json','result.json','records.log','records-console.log')
        o.absent(G,*(name+'.bin' for name in o.layout(T)))
        o.need(time.monotonic_ns()>=o.get(T/'media-abort.json')['monotonic_ns'] and
               time.time_ns()>=info['live_map_window_unix_ns']+30_000_000_000,'not an idle window')
        d.owner_guard()
        o.snapshot(T,'retired',info)
        d.owner_guard()
        return verify()


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    ap.add_argument('action',choices=('check','verify','snapshot'),default='check',nargs='?')
    os.umask(0o077)
    print(json.dumps(dict(check=check,verify=verify,snapshot=snapshot)[ap.parse_args().action](),indent=2))
