"""One read after the pinned RQ01 terminal fault. Never reset, retry or authorize reuse."""
import fcntl
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import rq01_window as w
import retained_fault as parked
from rq01_window import W, need, fields, sha, o

BASE = W/'observed-3372'
PINS = {
    w.ARM: '4735ba518ecb8c8fe39040cb04b0d831fd72ebd9294393da6e1b1ef3199b95ce',
    w.PLAN: '4b209b6cf44c30fe89e6d09ad65841ec7e1d92d6090df29cbfab0f3edc28d1c6',
    W/'hi3372-boot-records/result.json': '7358685b8e4ff0952bda7005c0088803338616503b5697761d269ddd33e9128a',
    W/'observe/23121309.uart.bin': '9dd14a2ef3a2be1e65ffe26f017d6f51a3c5ba9b6775fe1128f4e697817c9263',
    W/'observe/result.json': 'af65ced9d82ac9c65a88791ea8932d28f8932944b847dffc25c62dc689367770',
    W/'observe-exits.json': '310a9c17c0553ce082c5aa80c9653175729c2b508cae5094a07cced846d0a22a',
    W/'owners-after.log': '55d92f5f6afa8eca74f643d21825f088a4f92b3fd150a5b50ee8b907be688bf8',
    BASE/'window.json': '025c65c5f71b3c8f9ceea1e8686d7afa6798bb657a1cfc750174ab0a1379ba79',
    BASE/'mode-g-start.json': '86916ad045b9999e2a27f9cbd568a0be367a638faee038c5b546b4a036ab0ba0',
    BASE/'uart.bin': '2f85324ca9bba5d4466499000ae7b971b18f0a1e9bb4713abc2b4f115a398bd3',
    Path(parked.__file__).resolve(): 'ff0b47335677ea83446ea210031f4cc02674b68e1455ca1ffa862cdbe2374a32',
}


def check():
    need(all(sha(p)==h for p,h in PINS.items()),'wrong trial or incomplete RQ01 observation')
    info, raw = w.paired()  # validates the reset witness before removing the old 27 B UART tail
    fields(o.get(W/'observe/result.json')['reset_boundary'],offset=27)
    terminal = parked.review_fault_parked(raw)
    fields(terminal,failed_window=True,reusable=False,media_pass=False,normal_release=False,
           uart_slice_sha256='23be0acd4272935c30538378123d3beb41b6bd15804d90f730aa2d93a715b20b')
    need(w.q.quiet_t(raw) is False,'unexpected normal outcome')
    return info|dict(failed_window=True,t_quiet=terminal['t_quiet'],fault_reader=sha(HERE),
                     t_parked=terminal), raw


def eligible():
    info, _ = check()
    o.absent(BASE,'retired-operation.json','result.json','records.log','records-console.log')
    o.absent(BASE,*(name+'.bin' for name in w.r.layout(W)))
    start = o.get(BASE/'mode-g-start.json')
    need(time.monotonic_ns()>=o.get(BASE/'window.json')['window_end_monotonic_ns'] and
         time.time_ns()>=start['g_start_unix_ns']+w.T_SECS*10**9,'active observation')
    return info


def snapshot():
    need(Path.cwd()==o.ROOT and HERE==o.PEER/'rq01_fault.py' and Path(__file__).absolute()==HERE and
         sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize,'operator context')
    with (o.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        info=eligible()
        w.d.owner_guard()
        return o.snapshot(W,'retired',info)


def review():
    info,raw=check()
    row,data=w.r.extract(W,'retired',info)
    fields(row,confirmed=False,failed_window=True,snapshot_verified=True,snapshot_exit=0)
    return dict(failed_window=True,normal_release=False,media_pass=False,reusable=False,
                g_parent_down=row['g_parent_down'],receipt=sha(BASE/'result.json'),
                fault=info['t_parked'],records=w.result.compare(data.__getitem__,raw))


if __name__=='__main__':
    os.umask(0o077)
    actions=dict(check=lambda:check()[0],eligible=eligible,snapshot=snapshot,review=review)
    if len(sys.argv)!=2 or sys.argv[1] not in actions:
        raise SystemExit('check | eligible | snapshot | review')
    print(json.dumps(actions[sys.argv[1]](),indent=2,sort_keys=True))
