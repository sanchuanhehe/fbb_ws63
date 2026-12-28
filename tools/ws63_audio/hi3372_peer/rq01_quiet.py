"""One RQ01 G isolation read. Draft/check are offline. No retry, reset, boot, group call or reuse."""
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import sys

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import member_exit as archive
import rq01_fault as fault
import rq01_g_terminal as terminal
from rq01_fault import W, BASE, w, o, need, fields, sha

OUT = o.ART/'hi3372-restart-queue-quarantine-20261228'
RESULT = o.ART/'hi3372-restart-queue-result-20261228'
RECEIPT = '7a41b78020ad5dc947a24603615c54e2086b19856ed186b804744c6fdb6e6518'
JOINT = '3fadcbed3e2c09ffe4fd722d8167daba4e2b4de65284be15e296015c7eedef65'
PROGRAM = '53d1473c946918cbc9f9a51a0c667e954561af51f02c6b95455bd598765e5910'
QUEUE = 'restart-queue'
BYTES = 648
FROZEN = {
    'member_exit.py': 'd18e24220d8410757bfe6ee674825897f786de509dd801ffded39e4513d19d3f',
    'media_stages_exit.py': 'ddc5d34f3f5004f92031a1576bc7cbf6d2c5ac79a4cc83031129e297df7cb492',
    'rq01_fault.py': '79b9bc21dd286426165ef48d161c80f2c31f2c4c1505238e1f3e9b488458acef',
    'rq01_g_terminal.py': 'f2d33fadef06bbcf679d1c6e79e183e2591bdb8ef369781a280a3164f77b61a7',
}


def program():
    """Legacy read and release catch with the authenticated RQ01 declarations only."""
    legacy = archive.legacy
    base = legacy._program(legacy.ExitWindow(W, OUT, '', '', '', 0))
    spec = archive._file(W/'operator.tcl', w.PROFILE)
    raw = base.replace(o.SIGNED.encode(), w.release.SIGNED.encode()).replace(
        archive._declarations(base), archive._declarations(spec))
    need(archive._sha(raw) == PROGRAM and raw.count(b'\n        halt\n') ==
         raw.count(b'hi3372_debug_release') == 1, 'changed RQ01 release program')
    return raw


def inputs():
    need(W == o.ART/'hi3372-restart-queue-20261228' and W.resolve() == W and
         OUT.resolve() == OUT and OUT == o.ART/'hi3372-restart-queue-quarantine-20261228',
         'wrong RQ01 scope')
    for name, digest in FROZEN.items():
        archive._file(o.PEER/name, digest)
    info, raw = fault.check()  # Full armed inputs, old T install, reset boundary and fault guard.
    row, data = w.r.extract(W, 'retired', info)
    fields(row, failed_window=True, confirmed=False, snapshot_verified=True, snapshot_exit=0,
           same_boot_reuse=False, g_parent_down=True, t_quiet='fault_parked_not_reusable')
    archive._file(BASE/'result.json', RECEIPT)
    joint = w.result.compare(data.__getitem__, raw)
    old = json.loads(archive._file(RESULT/'joint.json', JOINT))
    fields(old, failed_window=True, reusable=False, normal_release=False, media_pass=False,
           receipt=RECEIPT, g_parent_down=True, fault=info['t_parked'])
    need(json.loads(json.dumps(joint)) == old['records'], 'different original joint')
    review = terminal.review_g(joint, raw, data.__getitem__)
    fields(review, failed_window=True, reusable=False, normal_release=False,
           parent_down=True, paths_retired=False, member_host_clear=False)
    fields(review['removal'], phase=8, fault_remove_receipts=True, host_gone=True)
    credit = review['credit']
    fields(credit['samples'][-1], credit=16, pending=0, returns=credit['accepted'])
    rows = w.r.layout(W)
    need(len(rows) == 49 and list(rows)[-1] == QUEUE and rows[QUEUE][-1] == BYTES
         and len(data) == len(rows), 'wrong RQ01 read set')
    return dict(trial=W.name, serial=o.g.PROBE, entry_sha256=sha(HERE), plan_sha256=info['plan_sha256'],
                prior_receipt_sha256=RECEIPT, joint_sha256=JOINT, signed=w.release.SIGNED, elf=w.release.ELF,
                program_sha256=archive._sha(program()), t_slice=old['fault']['uart_slice_sha256'],
                t_quiet=info['t_quiet'], g_group_phase=review['removal']['phase'], host_gone=True,
                member_credit_at_tail=credit['samples'][-1]['credit'], g_parent_down=True,
                normal_release=False, same_boot_reuse=False, media_pass=False,
                objects=len(rows), object_bytes=sum(z for _, _, z in rows.values()), code_witnesses=2)


def _original_transfers(raw):
    """Validate the 51st transfer before passing the original 50 to the legacy validator."""
    lines = raw.splitlines(keepends=True)
    dumps = [i for i, line in enumerate(lines) if line.startswith(b'dumped ')]
    need(len(dumps) == raw.count(b'Dump image success!') == 51 and
         dumps[-1] == dumps[-2]+2 and dumps[-1]+2 < len(lines), 'incomplete RQ01 transfer')
    i = dumps[-1]
    need(re.fullmatch(rb'dumped 648 bytes in \d+(?:\.\d+)?s .*', lines[i].strip()) and
         lines[i+1].strip() == b'Dump image success!' and
         lines[i+2].strip() == b'adapter speed: 100 kHz', 'wrong RQ01 trace suffix')
    return b''.join(lines[:i]+lines[i+2:])


def compare(rows, fresh, previous, receipt, nonce, idle_log):
    """Only the queue record was added to the sequential 48+2 layout."""
    need(len(rows) == 49 and list(rows)[-1] == QUEUE and rows[QUEUE][-1] == BYTES, 'wrong queue')
    head = {k: v for k, v in rows.items() if k != QUEUE}
    hashes = archive._compare_records(head, fresh, previous, receipt)
    name = QUEUE+'.bin'
    q = fresh(name)
    need(q == previous(name) and len(q) == BYTES, 'changed RQ01 queue')
    hashes[QUEUE+'_sha256'] = archive._sha(q)
    fields(receipt, **hashes)
    log = fresh('records.log')
    archive._trace(_original_transfers(log), nonce, head, _original_transfers(idle_log),
                   _original_transfers(previous('records.log')))
    return hashes, archive._sha(log)


def _check(proof, final):
    rows = w.r.layout(W)
    names = archive._isolation_names(rows, final=final)
    actual = {p.name for p in OUT.iterdir()}
    if final and 'SHA256SUMS' in actual:
        archive._inventory(OUT, sha(OUT/'SHA256SUMS'), len(names))
        actual.remove('SHA256SUMS')
    need(actual == names, 'unexpected quarantine contents')
    fresh = lambda name: archive._file(OUT/name)
    previous = lambda name: archive._file(BASE/name)
    op = json.loads(fresh('operation.json'))
    need(op == dict(proof, nonce=op['nonce']) and fresh('records.tcl') == program(), 'operation changed')
    fresh('records-console.log')
    hashes, log_sha = compare(rows, fresh, previous, o.get(BASE/'result.json'), op['nonce'],
                              archive._file(W/'hi3372-boot-records/records.log'))
    result = dict(proof, log_sha256=log_sha, nonce=op['nonce'], records=hashes, stable_terminal=True,
                  cpu_returned=True, probe_exit=0, quarantine=True,
                  scope='Stable phase-8 terminal records only. No current owner/slot scalar read, reset or reuse.')
    if final:
        need(json.loads(fresh('result.json')) == hashes and
             json.loads(fresh('isolation.json')) == result, 'changed quarantine result')
    return result


def _observe(args, env, log):
    """Do not interrupt the one release catch. An interrupted attempt never publishes success."""
    interrupts = []
    def defer(number, frame):
        interrupts.append(number)
    handlers = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            handlers[sig] = signal.signal(sig, defer)
        try:
            need(not interrupts, 'interrupted before observation')
            archive._run_once(args, env, log)
        finally:
            archive._owners()
    finally:
        for sig, original in handlers.items():
            signal.signal(sig, original)
    need(not interrupts, 'interrupted observation, preserve evidence and verify running state')


def capture():
    need(sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and
         Path.cwd() == o.ROOT and HERE == o.PEER/'rq01_quiet.py' and Path(__file__).absolute() == HERE,
         'operator context')
    with (o.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        o.absent(OUT.parent, OUT.name)
        proof = inputs()
        archive._owners()
        OUT.mkdir(mode=0o700)
        nonce = os.urandom(16).hex()
        for core in ('acpu','bt'):
            name = core+'-expected-code-info.bin'
            with (OUT/name).open('xb') as stream:
                stream.write(archive._file(BASE/name))
        script = OUT/'records.tcl'
        with script.open('xb') as stream:
            stream.write(program())
        operation = o.once(OUT/'operation.json', dict(proof, nonce=nonce))
        args = o.g.probe_command(OUT/'records.log', script)
        env = dict(PATH=os.environ['PATH'], LANG='C', LC_ALL='C', PEER_STAGE='isolation',
                   READOUT=str(OUT), MEDIA_SIGNED=w.release.SIGNED, STAGES_EXIT=nonce)
        with (OUT/'records-console.log').open('xb') as log:
            need(OUT.resolve() == OUT and o.get(OUT/'operation.json') == operation, 'wrong operation')
            archive._file(script, PROGRAM)
            o.absent(OUT, 'records.log')
            archive._owners()
            _observe(args, env, log)
        need(inputs() == proof, 'prior inputs changed during observation')
        result = _check(proof, False)
        o.once(OUT/'result.json', result['records'])
        return o.once(OUT/'isolation.json', result)


if __name__ == '__main__':
    os.umask(0o077)
    actions = {'draft': inputs, 'check': lambda: _check(inputs(), True), 'read-parked': capture}
    need(sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and
         len(sys.argv)==2 and sys.argv[1] in actions, 'draft | read-parked | check')
    print(json.dumps(actions[sys.argv[1]](), sort_keys=True, indent=2))
