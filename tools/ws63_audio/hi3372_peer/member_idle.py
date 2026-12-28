"""Admit only the frozen MEMBER idle snapshot after T AP1 and G install (in that order)."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess

import media_observe as o
import member_window as w

PLAN = '92baad4d023ffed6ba9fb1d9395eb26d45269b0be4f05055458a5339f491e4e4'
ARMED = '8829cf91fd7fdf10b5fb43beaf5fc5ebfc772a49a76c606d4f31ddd0095ce1f3'
FAILED = '6305ba04767e314a7612371053ac0f0c472e6a6baf86db1bf31a90efce3d0620'


def check_order(root):
    # A timestamp inversion vetoes the receipt; timestamps alone never authorize a read.
    paths = ['readback309/result.json', 'g-action-used', 'flash3372/before.bin',
             'flash3372/after.bin', 'installed']
    stamps = []
    for name in paths:
        path = root/name
        o.need(path.resolve() == path and path.is_file() and path.stat().st_nlink == 1, name)
        stamps.append(path.stat().st_mtime_ns)
    o.need(all(a < b for a, b in zip(stamps, stamps[1:])), 'T AP1 must precede G installation')


def before():
    root = w.WINDOW
    armed = w.SETUP/'armed.sha256'
    o.need(Path.cwd() == o.ROOT and root == o.MEMBER == root.resolve() and
           o.sha(root/'plan.json') == PLAN and o.sha(armed) == ARMED and
           o.sha(w.SETUP/'idle.log') == FAILED, 'unrecognized installation')
    subprocess.run(['sha256sum', '--quiet', '-c', str(armed)], check=True)
    o.static_check(root)
    o.no_abort(root)
    o.absent(root, 'hi3372-boot-records', 'observe-attempt', 'observe',
             'observed-3372', 'passive-transition', 'flash309')
    check_order(root)
    return o.plan(root) | o.prior(root) | o.t_install(root) | o.g_install(root)


def run(capture):
    base = before()
    if not capture:
        return dict(checked=base, probe_used=False)
    root = w.WINDOW
    folder = o.outdir(root, 'idle')
    try:
        o.snapshot(root, 'idle', base)
        # Use the actual receipt. The legacy summary echoes an older FULL constant.
        ready = w.t_receipt(o)
        o.fields(o.get(folder/'result.json'), **base, confirmed=True)
        return dict(ready=ready, flash_sha256=base['flash_sha256'],
                    receipt_sha256=o.sha(folder/'result.json'), probe_used=True)
    except BaseException as exc:
        if (folder/'idle-operation.json').is_file() and not (root/'media-abort.json').exists():
            o.abort(root, 'idle', exc)
        raise


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--snapshot', action='store_true', help='read fixed G records and resume the CPU')
    args = cli.parse_args()
    os.umask(0o077)
    with o.SELF.open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(args.snapshot), indent=2))
