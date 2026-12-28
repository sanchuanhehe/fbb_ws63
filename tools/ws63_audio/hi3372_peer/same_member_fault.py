"""One G retired-record read for the pinned second-START fault. No restart or installation."""
import fcntl
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import same_member_window as w
from same_member_window import W, o, q, need, read, fields, sha, get, absent, d

BASE = W/'observed-3372'
GATE = 'T normal retirement not verified, keep G untouched'
FILES = {
    w.ARMED:'6da8bcbaf69d2b299aec9d485923d03c90951b869e722b7b2341b6c1aa027ed9',
    W/'plan.json':'988a9d14c04e5eeaf37911c36697d14a869b463de59f560566409d7bca1929e7',
    W/'observe/23121309.uart.bin':'c2792bc5edbf86a5a9a8888e29364e80d7e810c7f5f333423909f4eda6eb6aa2',
    W/'observe/result.json':'0daa1185232f189d8135bb02213db71eae9d0394cb96be2bb60c04584ef9f384',
    W/'observe-exits.json':'310a9c17c0553ce082c5aa80c9653175729c2b508cae5094a07cced846d0a22a',
    W/'hi3372-boot-records/result.json':'52b3db1c4dd939e631eb756ae2368df6e0dd51b7e42db1852a68985361591b36',
    BASE/'window.json':'9cc1b5ec84053254ce6a65adbb8ac0c790d7edbc783d8add0aeb3c8bdbbd40e9',
    BASE/'mode-g-start.json':'ac505ae94affdb84d4aa191894473378d4002e3b0ef47f0c151bfc6d330ace8b',
    w.SETUP/'paired-gate.log':'a6abf4cb2b94b23bdbaa48a6534a5211366219663dcb6c7f4616825b51605a26',
}


def fault_exit(raw):
    """Require the parked T outcome explicitly. It never authorizes reuse."""
    need(not q.quiet_t(raw) and raw.count(q._PCM)==raw.count(q._BOOT)==1 and
         not any(x in raw for x in (b'APP|exception:',b'Load access fault',b' SERVICE_CHANNEL_RETIRED ')),
         'not the single failed T session')
    order = {}
    def seen(tag, **facts):
        prefix = ('[AUDIO'+tag.replace(' ','] ',1)+' ').encode()
        rows = [(i,s) for i,s in enumerate(raw.splitlines(),1) if s.startswith(prefix)]
        if tag=='CTRL CONNECTION':
            need(len(rows)==raw.count(prefix)==2,'connection transitions')
            line,s = rows[0 if facts['state']==1 else 1]
            tag += str(facts['state'])
        else:
            need(len(rows)==raw.count(prefix)==1,'record count '+tag)
            (line,s), = rows
        items = s[len(prefix):].split()
        for k,v in facts.items():
            need([s for s in items if s.startswith(k.encode()+b'=')]==[f'{k}={v}'.encode()],
                 'unexpected '+tag+' '+k)
        need(not order or max(order.values())<line,'out of order '+tag)
        order[tag]=line
    seen('CTRL CONNECTION',id=0,state=1,reason=0,irq=0)
    seen('CTRL QUERY_NATIVE_AUTH_READY',generation=1,conn=0,acb=0,auth_seen=1,pair_seen=1,sealed=1,
         protection=3840,irq=0)
    seen('PCM END',node=2,fault=-8,submitted=398,received=59,irq=0)
    seen('CTRL FAIL',where='pcm_endpoint',code='0xfffffff8',stage=8)
    seen('CTRL CONNECTION',id=0,state=2,reason=17,irq=0)
    seen('CTRL QUERY_RESPONDER_END',generation=1,state=99,conn=0,down=1,reason=17,auth_status=0,pair_status=0,irq=0)
    seen('CTRL SERVICE_CHANNEL_FAULT_RETIRED',generation=1,epoch=1,state=6,fault=-3,native_fault=-9,
         native_retired=1,parent_alive=0,native=0,owner_fault=0,tx=0,rx=0,associated=0,queued=0,
         inflight=0,rx_used=0,txpd=0,buffers=0,tx_queued=0,tx_inflight=0,tx_done=0,irq=0)
    for tag,n in (('CONNECTION',2),('SERVICE_NOTIFICATIONS',24),('SECURITY_NOTIFICATIONS',2)):
        seen('CTRL '+tag+'_RETIRED',submitted=n,completed=n,rejected=0,faults=0,pending=0,irq=0)
    seen('CTRL HCI_QUEUE_RETIRED',generation=1,queued=43,executed=43,rejected=0,pending=0,invalid=0,irq=0)
    seen('CTRL FAULT_CONTROL_RETIRED',generation=1,conn=0,local_db='retained',state='faulted',irq=0)
    seen('PCM REARM_POOLS',parent=1,tx_used=0,rx_used=0,credits=2,native_rx=0,txpd=0,buffers=0,queued=0,
         inflight=0,completed=0,irq=0)
    seen('PCM REARM_RETIRED',parent=1,session=1,fault=-8,tx_used=0,rx_used=0,credits=2,state='parked',irq=0)
    seen('CTRL FAULT_ENDPOINT_PARKED',generation=1,reconnect='not_started',irq=0)
    seen('CTRL BMIC_INPUT_RETIRED',generation=1,epoch=1,acb=0,iob=1,installed=1,checked=1,matched=1,retired=1,irq=0)
    seen('CTRL PARENT_MATERIAL_RETIRED',generation=1,fault=-9,cleared=1,irq=0)
    seen('CTRL PARENT_AUTH_RETIRED',generation=1,fault=-9,notification_error=0,irq=0)
    seen('PCM TX_LEDGER',generation=1,submitted=398,programmed=398,returned=398,collected=398,valid=1,free=2,
         expired=0,cancelled=0,queued=0,inflight=0,done=0,irq=0)
    seen('PCM TX_DRAIN_SCOPE',generation=1,started=1,ended=1,held=0,collisions=0,irq=0)
    seen('PCM RX_NATIVE',queued=59,delivered=59,released=59,used=0,irq=0)
    seen('PCM RX_DRAIN_SCOPE',generation=1,started=1,ended=1,held=0,initialized=0,periodic_used=0,irq=0)
    seen('PCM RX_CUSTODY',parent=1,offered=59,freed=59,copy_retired=59,quarantined=0,used=0,borrowed=0,
         binds=1,unbinds=1,active_bindings=0,irq=0)
    seen('PCM RX_PERIODIC_TOTAL',epochs=2,active=0,used=0,irq=0)
    seen('PCM QUERY_TX_FINAL',parent=1,generation=2,valid=1,submitted=98,dispatch=98,unconfirmed=98,
         tx_used=0,rx_used=0,credits=2,irq=0)
    seen('CTRL DEVICE_SERVER_HANDOFF',generation=1,parent=0,known_peer_only=1,radio_removed=1,irq=0)
    return order


def check():
    need(all(sha(p)==h for p,h in FILES.items()),'unbound trial')
    proof = w.ready()
    try:
        w.traces(proof)
    except ValueError as exc:
        if str(exc)!=GATE:
            raise
    else:
        raise ValueError('unexpected normal receipt')
    raw = read(W/'observe/23121309.uart.bin')
    fields(get(W/'observe/result.json')['reset_boundary'],offset=0)
    paired = o.window_witness(W,proof,raw,0)
    return proof|paired|dict(t_quiet='fault_parked_not_reusable',failed_window=True,window_error=GATE,
                             fault_lines=fault_exit(raw),fault_reader=sha(Path(__file__).resolve()))


def snapshot():
    need(sys.flags.isolated and sys.dont_write_bytecode and Path.cwd()==o.ROOT and
         W.resolve()==W==o.ART/'hi3372-same-member-20261228','unexpected fault reader')
    with (o.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        proof = check()
        absent(BASE,'retired-operation.json','result.json','records.log','records-console.log')
        absent(BASE,*(name+'.bin' for name in w.layout()))
        start = get(BASE/'mode-g-start.json')
        need(time.monotonic_ns()>=get(BASE/'window.json')['window_end_monotonic_ns'] and
             time.time_ns()>=start['g_start_unix_ns']+w.T_SECS*10**9,'active observation')
        d.owner_guard()
        return o.snapshot(W,'retired',proof)


def verify():
    proof = check()
    r = get(BASE/'result.json')
    fields(r,**proof,stage='retired',confirmed=False,snapshot_verified=True,snapshot_exit=0,
           **o.raw_witness(W,'retired'))
    return dict(failed_window=True,normal_release=False,media_pass=False,receipt=sha(BASE/'result.json'),
                g_parent_down=r['g_parent_down'],decode_error=r.get('record_decode_error'))


if __name__=='__main__':
    os.umask(0o077)
    actions = dict(check=check,snapshot=snapshot,verify=verify)
    if len(sys.argv)!=2 or sys.argv[1] not in actions:
        raise SystemExit('check | snapshot | verify')
    print(json.dumps(actions[sys.argv[1]](),indent=2))
