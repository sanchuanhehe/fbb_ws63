"""Old DUE 23121305 only. Offline plan / verify / pair. A separately reviewed
send-once digest authorizes exactly one UART action. Never invokes AP1.
Linux x86_64, python3 -I -B from repository root.
"""
import argparse
import copy
import fcntl
import hashlib
import os
from pathlib import Path
import re
import select
import signal
import stat
import struct
import subprocess
import sys
import termios
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve()
SRC = Path.cwd() / 'tools/ws63_audio/relay_idle/discovery.py'
SHA = 'b59378aaca7fde10da20c48da3fb7775d3b78071d8db8f1bd33e9a159af73646'
BEFORE = 'b66a4fe30093d2c89fb352559f33fa66344e06e407d3a930349980ffa1349801'
G = '23121305'
TX = b'AT+SLESTOPSCAN\r'
QUIET, REPLY, GUARD = 1_000_000_000, 3_000_000_000, 500_000_000
LIMIT = 65536
# Linux uapi asm-generic/ioctls.h and termbits.h. Snapshot *all* flags,
# speeds and cc bytes. TCSETS2 acts immediately without flushing.
TIOCGEXCL, TCGETS2, TCSETS2 = 0x80045440, 0x802c542a, 0x402c542b
TERM = struct.Struct('<4IB19sII')
now = time.monotonic_ns
STOP_SIGNALS = {signal.SIGINT, signal.SIGHUP, signal.SIGTERM}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def module():
    data = SRC.read_bytes()
    need(SRC.resolve() == SRC and sha(data) == SHA, 'review discovery.py')
    scope = dict(__file__=str(SRC), __name__='pinned_discovery')
    exec(compile(data, str(SRC), 'exec'), scope)
    return SimpleNamespace(**scope)


d = module()
OUT = d.A / 'relay-due-g305-stopscan-20261228'
QUALIFIED = d.A / 'relay-due-g305-stopscan-qualified-20261228'
PASSIVE_NS = 8_000_000_000
PHASED = d.A / 'relay-due-g305-sysinfo-20261228'
COMMAND = d.A / 'relay-due-g305-command-20261228'
HEARTBEAT = b'APP|[SYS INFO] mem: used:65692, free:107816; log: drop/all[0/0], at_recv 0.\r\n'
STATUS = re.compile(rb'APP\|\[SYS INFO\] mem: used:([1-9][0-9]{4}), free:([1-9][0-9]{5}); '
                    rb'log: drop/all\[0/0\], at_recv 0\.\r\n')
OPEN_DIGEST = '860f0add8491a84a2d4fef13d662ab7e52c4263b53a3ec29b5fb6deee2571e9c'


def plan():
    prior = d.verify('before')
    need(sha(d.json_bytes(prior)) == BEFORE and prior['serial'] == G and
         prior['phase'] == 'before' and prior['observation_checks'] == [], 'wrong AP1 before')
    owner, _, _ = d.helpers()
    return dict(version=1, source=sha(d.read(HERE)), discovery=SHA, prior=BEFORE,
                prior_ns=prior['owner_sample_ns'][-1], output=str(OUT),
                G=G, paths=owner.expected, bridges=owner.extra, topology=owner.bridge,
                uart=owner.expected['nodes'][G]['uart'], raw_8n1=115200,
                quiet_ns=QUIET, receive_ns=REPLY, maximum_slip_ns=GUARD, max_rx=LIMIT,
                calls=1, request_hex=TX.hex(), request_bytes=len(TX), **d.NO_AUTH)


def checked_point(spec, point, pid=None):
    need(type(point['stamp']) is int and point['stamp'] > spec['prior_ns'], 'stale sample')
    expected = copy.deepcopy(spec['paths'])
    if pid is not None:
        need(type(pid) is int and pid > 1, 'missing UART owner')
        expected['owners'][spec['uart']] = [pid]
    need(d.json_bytes(point) == d.json_bytes(dict(stamp=point['stamp'], live=expected,
         topology=spec['topology'], bridge=spec['bridges'])), 'mapping or owner changed')


def raw_profile(saved):
    _, _, cf, _, line, cc, rx, tx = TERM.unpack(saved)
    need(line == 0 and rx and tx and not cf & termios.CRTSCTS and cf & termios.CBAUD,
         'nonstandard discipline, disconnected or hardware flow')
    control = termios.CS8 | termios.CLOCAL | termios.CREAD | (cf & termios.HUPCL) | 0x1002
    chars = bytearray(cc)
    chars[termios.VTIME] = 0
    chars[termios.VMIN] = 1
    return TERM.pack(0, 0, control, 0, 0, bytes(chars), 115200, 115200)


def filled(fd, code):
    return struct.unpack('i', fcntl.ioctl(fd, code, bytes(4)))[0]


class Port:
    def __init__(self, lockfd, spec):
        self.lockfd, self.spec = lockfd, spec
        self.owner, _, self.watch = d.helpers()
        self.fd = self.saved = None
        self.exclusive = self.changed = False

    def lease(self):
        need(os.path.samestat(os.fstat(self.lockfd), d.A.stat()), 'changed scheduler directory')
        fcntl.flock(self.lockfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True

    def witness(self):
        def who(paths):
            need(all(stat.S_ISCHR(os.stat(p).st_mode) for p in paths), 'not character device')
            p = subprocess.run(['/usr/bin/fuser', *paths], stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=2, env={'PATH':'/usr/bin:/bin', 'LC_ALL':'C'})
            return p.returncode, p.stdout
        paths = list(self.owner.extra)
        bridge = self.watch.device_owners(paths, *who(paths))
        base = Path('/sys/bus/usb/devices')
        topology = ''.join(f'{port} {key} ' + (base / port / key).read_text()
                           for port in ('7-1.1', '7-1.2')
                           for key in ('busnum', 'devnum', 'idVendor', 'idProduct'))
        live = self.watch.snapshot_from(lambda: d.inventory(self.owner), self.lease, who)
        if self.fd is not None:
            self.require_exclusive()
        return dict(stamp=now(), live=live, topology=topology, bridge=bridge)

    def require_exclusive(self):
        fd = self.fd
        need(os.path.samestat(os.fstat(fd), os.stat(self.spec['uart'], follow_symlinks=False))
             and stat.S_ISCHR(os.fstat(fd).st_mode), 'G tty changed')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        need(filled(fd, TIOCGEXCL) == 1, 'no kernel tty exclusion')

    def open(self):
        self.fd = os.open(self.spec['uart'], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK |
                          os.O_NOFOLLOW | os.O_CLOEXEC)
        fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        need(filled(self.fd, TIOCGEXCL) == 0, 'already exclusive')
        fcntl.ioctl(self.fd, termios.TIOCEXCL)
        self.exclusive = True
        self.require_exclusive()

    def settings(self):
        need(filled(self.fd, termios.TIOCGETD) == 0, 'unexpected line discipline')
        return fcntl.ioctl(self.fd, TCGETS2, bytes(TERM.size))

    def configure(self, record):
        self.saved = self.settings()
        record['original'] = self.saved.hex()
        candidate = raw_profile(self.saved)
        need(filled(self.fd, termios.TIOCOUTQ) == 0, 'previous TX queued')
        if self.saved != candidate:
            self.changed = True
            fcntl.ioctl(self.fd, TCSETS2, candidate)
        active = self.settings()
        record['active'] = active.hex()
        need(active == candidate, 'wrong 115200 8N1 readback')

    def queues(self):
        return [filled(self.fd, op) for op in (termios.TIOCINQ, termios.TIOCOUTQ)]

    def read(self, wait_ns, capacity):
        poll = select.poll()
        poll.register(self.fd, select.POLLIN)
        events = poll.poll((wait_ns + 999999) // 1000000)
        if not events:
            return b''
        need(events == [(self.fd, select.POLLIN)], 'tty error / hangup')
        raw = os.read(self.fd, min(4096, capacity))
        need(raw, 'closed UART')
        return raw

    def gate(self):
        self.lease()
        self.require_exclusive()
        need(self.settings() == raw_profile(self.saved), 'profile drift')
        rx, tx = self.queues()
        need((rx, tx) == (0, 0), 'unexpected UART backlog')
        return dict(stamp=now(), exclusive=True, profile=True, rx_pending=rx, tx_pending=tx)

    def write_once(self):
        return os.write(self.fd, TX)

    def close(self, record):
        if self.fd is None:
            return
        try:
            if self.saved is not None:
                if self.changed:
                    fcntl.ioctl(self.fd, TCSETS2, self.saved)
                record['restored'] = self.settings().hex()
                need(record['restored'] == self.saved.hex(), 'UART restoration failed')
        finally:
            try:
                if self.exclusive:
                    fcntl.ioctl(self.fd, termios.TIOCNXCL)
                    need(filled(self.fd, TIOCGEXCL) == 0, 'tty still exclusive')
                    record['unlocked'] = True
            finally:
                os.close(self.fd)
                self.fd = None
                record['closed'] = True


def durable(out, name, data):
    with (out / name).open('xb') as f:
        need(f.write(data) == len(data), 'short evidence write')
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(out, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def interval(port, record, key, raw, duration):
    row = record[key] = dict(start=now(), reads=[])
    end = row['start'] + duration
    while True:
        begin = now()
        if begin >= end:
            break
        packet = port.read(end - begin, LIMIT - len(raw))
        if packet:
            raw.extend(packet)
            row['reads'].append([begin, now(), len(packet)])
            need(len(raw) < LIMIT, 'UART byte limit')
    row['end'] = now()
    need(end <= row['end'] <= end + GUARD, 'UART interval exceeded')


def check_heartbeats(row, buf):
    # Validate whole bursts including the prefix, without discarding bytes.
    size = len(HEARTBEAT)
    start = len(buf)-2*size
    need(start in (0,64) and (not start or sha(buf[:start])==OPEN_DIGEST), 'unexpected UART source')
    for pos in (start,start+size):
        match = STATUS.fullmatch(buf[pos:pos+size])
        need(match and sum(map(int,match.groups()))==173508,'unexpected UART activity or pool')
    check_interval(row,row['end']-row['start'],len(buf))
    at, ends, beginnings = 0, [], []
    for _, right, n in row['reads']:
        if at in (start,start+size):
            beginnings.append(right)
        at += n
        if at in (start+size,start+size*2):
            ends.append(right)
    need(len(beginnings)==len(ends)==2 and
         0 < row['end']-row['start'] <= 22_000_000_000 and
         9_500_000_000 <= beginnings[1]-ends[0] <= 10_500_000_000 and
         all(0 <= end-begin <= 100_000_000 for begin,end in zip(beginnings,ends)),
         'unverified SYS INFO interval')


def listen_phase(port, row, buf):
    row.update(start=now(),reads=[])
    while buf.count(b'\r\n')<2:
        begin = now()
        left = row['start']+22_000_000_000-begin
        need(left>0, 'missing SYS INFO')
        data = port.read(left,4096)
        if data:
            buf.extend(data)
            row['reads'].append([begin,now(),len(data)])
            need(len(buf)<=64+2*len(HEARTBEAT), 'foreign UART activity')
    row['end']=now()
    check_heartbeats(row,buf)


def run(port, spec, out):
    pid = os.getpid()
    r = dict(pid=pid, plan=sha(d.json_bytes(spec)), calls=0)
    pre, raw, phase = bytearray(), bytearray(), bytearray()

    def point(name, own=True):
        r[name] = port.witness()
        checked_point(spec, r[name], pid if own else None)

    try:
        point('before', False)
        try:
            port.open()
            point('opened')
            port.configure(r)
            if spec.get('version')==3:
                r['heartbeat']={}
                listen_phase(port,r['heartbeat'],phase)
                durable(out,'sysinfo.uart',phase)
            interval(port, r, 'quiet', pre, spec['quiet_ns'])
            need(not pre, 'activity during quiet guard')
            # Persist a one-shot tombstone before any write. Even an interrupted
            # invocation or short write cannot reuse this directory.
            durable(out, 'attempt.json', d.json_bytes(dict(r, request=TX.hex())))
            point('prewrite')
            pending = port.read(0, LIMIT)
            if pending:
                pre.extend(pending)
                raise ValueError('late UART input')
            r['pre_gate'] = port.gate()
            r['write_start'] = now()
            need(spec['prior_ns'] < r['before']['stamp'] < r['opened']['stamp'] <=
                 r['quiet']['start'] <= r['quiet']['end'] <= r['prewrite']['stamp']
                 <= r['write_start'] <= r['quiet']['end'] + GUARD, 'owner or guard timing')
            need(not STOP_SIGNALS.intersection(signal.sigpending()), 'cancelled before write')
            r['calls'] = 1
            try:
                r['written'] = port.write_once()
            except OSError as exc:
                r['write_errno'] = exc.errno
            r['write_end'] = now()
            interval(port, r, 'receive', raw, REPLY)
            point('received')
            # Preserve any bytes accumulated during owner checks. An unexpected
            # continuing stream cannot convert this window into a success.
            r['tail_start'] = now()
            pending = port.read(0, LIMIT - len(raw))
            if pending:
                raw.extend(pending)
            r['tail'] = len(pending)
            r['tail_end'] = now()
            need(len(raw) < LIMIT, 'reply overflow')
            r['post_gate'] = port.gate()
            need(r.get('written') == len(TX), 'write incomplete or failed')
        finally:
            try:
                port.close(r)
            finally:
                point('after', False)
    except BaseException as exc:
        r.update(failure=type(exc).__name__ + ' ' + str(exc))
        raise
    finally:
        if 'heartbeat' in r and not (out/'sysinfo.uart').exists():
            durable(out,'sysinfo.uart',phase)
        for name, data in [('quiet.uart', pre), ('response.uart', raw)]:
            r[name] = dict(bytes=len(data), sha256=sha(data))
            durable(out, name, data)
        durable(out, 'record.json', d.json_bytes(r))


def response(raw):
    # Echo is optional and the real UART may contain diagnostic output.
    # Preserve everything. No substring match as an acceptance signal.
    tokens = [x for x in re.split(rb'[\r\n]+', raw) if x]
    echo = bool(tokens and tokens[0] == TX[:-1])
    replies = tokens[int(echo):]
    strict = replies == [b'OK'] and raw.endswith(b'OK\r\n')
    return dict(echo=echo, ok_lines=tokens.count(b'OK'), error_lines=tokens.count(b'ERROR'),
                isolated_ok=strict, response_bytes=len(raw), extra_lines=len(replies)-int(strict))


def check_interval(row, duration, length):
    start, end = row['start'], row['end']
    need(0 < start and start + duration <= end <= start + duration + GUARD, 'duration')
    previous = start
    total = 0
    for left, right, n in row['reads']:
        need(previous <= left <= right <= end and left < start + duration and
             type(n) is int and 0 < n <= 4096, 'reading chronology')
        total += n
        previous = right
    need(total == length < LIMIT, 'UART extent')


def zero_writes(spec, row, pre):
    """A host read during the first guard is not a command attempt or an acknowledgement."""
    need(row['failure']=='ValueError activity during quiet guard' and row['calls']==0 and
         not set(row).intersection({'prewrite','write_start','write_end','written','write_errno'}),
         'old command may have been issued')
    need(row['closed'] and row['unlocked'] and row['original']==row['restored'] and
         row['active']==raw_profile(bytes.fromhex(row['original'])).hex(), 'old UART not restored')
    for name in ('before','opened','after'):
        checked_point(spec,row[name],row['pid'] if name=='opened' else None)
    check_interval(row['quiet'],spec['quiet_ns'],len(pre))
    need(row['before']['stamp']<row['opened']['stamp']<=row['quiet']['start']<
         row['quiet']['end']<=row['after']['stamp'] and sha(pre)==row['quiet.uart']['sha256']
         and ((len(row['quiet']['reads'])==1 and len(pre)==64) if spec['version']==1 else
              (len(pre)==64+len(HEARTBEAT) and pre[64:]==HEARTBEAT and
               sha(pre[:64])==OPEN_DIGEST)), 'different first read')


def qualified_plan():
    """Only after the sealed no-write abort. Never consume, flush or ignore an active byte."""
    spec = plan()
    prior = '40edbbeb3ec96a14348d6956101aa647c1cd5d70c136cedc9b73240332d479f0'
    old_source = 'b7b67621559577fd20a3cb0863c7974eee6647c54e7967ed5e0cb8ce913e580c'
    digest = '066ae534096011b6c75f2f9f05d906bb7137b8e34b575379604bea14c9465bfe'
    need(d.read(OUT/'plan.json',prior)==d.json_bytes(dict(spec,source=old_source))
         and not os.path.lexists(OUT/'attempt.json') and d.read(OUT/'response.uart')==b'',
         'different original window')
    d.read(OUT/'stopscan.py',old_source)
    row = d.load(OUT/'record.json')
    need(sha(d.json_bytes(row))==digest and row['plan']==prior, 'different preflight')
    zero_writes(spec,row,d.read(OUT/'quiet.uart'))
    return dict(spec,version=2,output=str(QUALIFIED),prior_ns=row['after']['stamp'],
                prior_guard=digest,quiet_ns=PASSIVE_NS)


def phased_plan():
    prior_spec = qualified_plan()
    prior = '5231a5063caa5bbdf54cbac01f8303917ffbb98be59c343e9d3c7c1c77233bde'
    source = 'e48c36ed2590b61c8290c939678946777c40ef3fe4914c2749bcf866d15e2318'
    digest = 'fcf45cf765fcfcdedd3988b7024ec302819acbd49b72a4a9ddce38751cdb877e'
    need(d.read(QUALIFIED/'plan.json',prior)==d.json_bytes(dict(prior_spec,source=source))
         and not os.path.lexists(QUALIFIED/'attempt.json') and d.read(QUALIFIED/'response.uart')==b'',
         'unexpected previous command')
    d.read(QUALIFIED/'stopscan.py',source)
    row = d.load(QUALIFIED/'record.json')
    need(sha(d.json_bytes(row))==digest and row['plan']==prior, 'different passive preflight')
    zero_writes(prior_spec,row,d.read(QUALIFIED/'quiet.uart'))
    return dict(prior_spec,version=3,output=str(PHASED),prior_ns=row['after']['stamp'],
                second_guard=digest,heartbeat_sha=sha(HEARTBEAT),quiet_ns=QUIET)


def command_plan():
    spec = phased_plan()
    prior = 'ce91fad38b4ed82de4658478c7846e92f83b773dbb8580f87027cdffb3483a9f'
    source = '4c7b164fd613395965f5a923617418ccfc54d16727d348735e21824a36722a94'
    digest = '1fb85829010b7b1fc400ca815e10189ef5f734b1ef2104405143aa42464b37fe'
    need(d.read(PHASED/'plan.json',prior)==d.json_bytes(dict(spec,source=source))
         and not os.path.lexists(PHASED/'attempt.json') and not d.read(PHASED/'response.uart'),
         'different status observation')
    d.read(PHASED/'stopscan.py',source)
    row = d.load(PHASED/'record.json')
    need(sha(d.json_bytes(row))==digest and row['plan']==prior and row['calls']==0 and
         'prewrite' not in row and row['failure']=='ValueError missing SYS INFO' and
         row['closed'] and row['unlocked'] and row['original']==row['restored'], 'previous UART use')
    for name in ('before','opened','after'):
        checked_point(spec,row[name],row['pid'] if name=='opened' else None)
    buf=d.read(PHASED/'sysinfo.uart','07f1b543c39834434dc5e62a061a7ac962fa078675289a02482178d69d311783')
    capture=row['heartbeat']
    check_heartbeats(dict(capture,end=capture['reads'][-1][1]),buf)
    return dict(spec,output=str(COMMAND),prior_ns=row['after']['stamp'],status_observation=digest,
                status_profile=sha(STATUS.pattern),pool_total=173508)


def replay(spec, out):
    need(d.read(out / 'plan.json') == d.json_bytes(spec), 'plan changed')
    d.read(out / 'stopscan.py', spec['source'])
    r = d.load(out / 'record.json')
    need(not r.get('failure') and r['plan'] == sha(d.json_bytes(spec)), 'failed attempt or plan')
    if spec['version']==3:
        check_heartbeats(r['heartbeat'],d.read(out/'sysinfo.uart'))
        need(r['opened']['stamp']<=r['heartbeat']['start']<r['heartbeat']['end']<=
             r['quiet']['start']<=r['heartbeat']['end']+GUARD, 'heartbeat chronology')
    first = {k:r[k] for k in ('pid','plan','before','opened','original','active','quiet')}
    if spec['version']==3:
        first['heartbeat']=r['heartbeat']
    need(d.read(out / 'attempt.json') == d.json_bytes(dict(first, calls=0, request=TX.hex())), 'attempt')
    for name in ('before', 'opened', 'prewrite', 'received', 'after'):
        checked_point(spec, r[name], r['pid'] if name not in ('before','after') else None)
    need(r['closed'] is True and r['unlocked'] is True and r['original'] == r['restored']
         and r['active'] == raw_profile(bytes.fromhex(r['original'])).hex(), 'terminal mode')
    need(type(r['calls']) is int and type(r['written']) is int and r['calls'] == 1 and
         r['written'] == 15 == len(TX) and 'write_errno' not in r, 'write')
    pre, raw = [d.read(out / key, r[key]['sha256']) for key in ('quiet.uart','response.uart')]
    need(not pre and r['quiet.uart']['bytes'] == 0 and
         r['response.uart']['bytes'] == len(raw) < LIMIT and 0 <= r['tail'] <= 4096, 'capture')
    for k, start, end in [('pre_gate',r['prewrite']['stamp'],r['write_start']),
                          ('post_gate',r['tail_end'],r['after']['stamp'])]:
        at = r[k]['stamp']
        need(type(at) is int and start <= at <= end and d.json_bytes(r[k]) == d.json_bytes(
            dict(stamp=at, exclusive=True, profile=True, rx_pending=0, tx_pending=0)), 'tty guard')
    check_interval(r['quiet'], spec['quiet_ns'], 0)
    check_interval(r['receive'], REPLY, len(raw) - r['tail'])
    need(spec['prior_ns'] < r['before']['stamp'] < r['opened']['stamp'] <= r['quiet']['start']
         < r['quiet']['end'] <= r['prewrite']['stamp'] <= r['write_start'] <= r['quiet']['end'] + GUARD
         and r['write_start'] <= r['write_end'] <= r['receive']['start'] <= r['write_start'] + GUARD
         and r['receive']['end'] <= r['received']['stamp'] <= r['tail_start'] <= r['tail_end']
         <= r['after']['stamp'] and r['tail_end'] <= r['receive']['end'] + GUARD, 'chronology')
    return dict(serial=G, before_sha256=BEFORE, record=sha(d.read(out / 'record.json')),
                response_sha256=sha(raw), started=r['before']['stamp'], closed=r['after']['stamp'],
                single_host_write=True, uart=response(raw), ap1_after_verified=False,
                command_receipt_verified=False, **d.NO_AUTH)


def pair(report):
    # Offline only. discovery.verify('after') independently verifies history,
    # RTC bracket, byte counter, dispatch row, manager and callback.
    end = d.verify('after')
    need(end['observation_checks'] == [] and report['closed'] < end['owner_sample_ns'][0],
         'post-AP1 failed or outside this window')
    return dict(report, ap1_after_verified=True, after_sha256=sha(d.json_bytes(end)),
                joint_observation=report['uart']['isolated_ok'], watch_retirement_proven=False)


def send_once(spec, digest):
    need(spec == command_plan() and sha(d.json_bytes(spec)) == digest, 'plan needs review')
    need(sys.platform == 'linux' and os.uname().machine == 'x86_64' and
         not any(k in os.environ for k in ('WS63_DEVICES','LD_PRELOAD','OPENOCD_SCRIPTS')),
         'reviewed host environment required')
    out = COMMAND
    need(out.resolve() == out and not os.path.lexists(out) and not os.path.lexists(d.folder('after')),
         'existing attempt or post-sample')
    lockfd = os.open(d.A, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        port = Port(lockfd, spec)
        port.lease()
        need(not os.path.lexists(d.folder('after')), 'post-sample exists')
        out.mkdir(mode=0o700)
        os.fsync(lockfd)
        durable(out, 'plan.json', d.json_bytes(spec))
        durable(out, 'stopscan.py', d.read(HERE, spec['source']))
        old = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
        try:
            run(port, spec, out)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, old)
        result = replay(spec, out)
        durable(out, 'report.json', d.json_bytes(result))
        return result
    finally:
        os.close(lockfd)


def main():
    need(sys.flags.isolated and sys.dont_write_bytecode and __debug__, 'python3 -I -B required')
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action', choices=['plan', 'verify', 'pair', 'send-once'])
    ap.add_argument('digest', nargs='?')
    args = ap.parse_args()
    spec = command_plan()
    if args.action == 'send-once':
        result = send_once(spec, args.digest)
    else:
        need(args.digest is None, 'unexpected digest')
        if args.action == 'plan':
            result = dict(plan=spec, digest=sha(d.json_bytes(spec)))
        else:
            result = replay(spec, COMMAND)
            need(d.read(COMMAND / 'report.json') == d.json_bytes(result), 'receipt changed')
            if args.action == 'pair':
                result = pair(result)
    print(d.json_bytes(result).decode(), end='')
    if args.action != 'plan' and not result['uart']['isolated_ok']:
        raise SystemExit(3)


if __name__ == '__main__':
    main()
