"""DUE G305 discovery evidence. No serial I/O, reset, halt, write or permission to deploy.

Run from the repository with python3 -I -B. history and plan are offline.
capture-before and capture-after are distinct one-shot AP1 reads, each pinned
to its reviewed plan. verify-before and verify-after replay saved observations.
The faulted stage and the application watch always remain separate findings.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

G = '23121305'
ROOT = Path.cwd()
A = ROOT / 'artifacts/ws63-audio'
OLD = A / 'relay-due-discovery-ap1-20261228'
DUE = A / 'build-host-relay-due-node1-20261217'
OWNER = A / 'relay-due-owner-review-20261228'
WATCH = A / 't301-watch-before-20261214'
SELF = Path(__file__).resolve()
HISTORY = 'a9a8834f81ad045df7adb5cf0e50d6145dec0fb46e07df54f3009ccbe5c47005'
PREVIOUS = '45614bd9de89e6abf32765b7bac4ad8fb510e8d32bfb0e6e52142e45fb08c800'
HS = ROOT.parent / 'hs-openocd/output/openocd-linux-x64'
DRIVERS = {
    'openocd': 'ae5b8790166dee65b170d6e9eed78f062ed97532cfe6b6082ff66ac4494f7228',
    'jlink.cfg': 'a3f2d75edf6acb0b2c0f36067b429294e3ea52fc9623f390a2160579b2ff42fd',
    'ws63.cfg': 'b08f077260426dcad829dca1e9cb4d08955c7ccdf9a777453aa3060b9a8ff100',
}
UART_MAP = 'c3c4a9016e256b4cdd82ee47d5371a22e6642ec24c0ddcfe608b77a794c09d20'
NO_AUTH = dict(can_start=False, can_reset=False, can_send=False, radio_quiet_proven=False,
               watch_retirement_proven=False, normal_exit_proven=False)
DD = (0x3a49e5, 11, 0, 0x3a478c, 0, 0, 0)
DISC = ('active', 'stop', 'stop_owner', 'result_owner', 'at_reg', 'enabled', 'at_init', 'bus')
# Fixed scalars only. Never export an observed pointer, follow a list or read a command buffer.
# Each expected tuple emits only one equality bit. None emits the documented scalar value.
FIELDS = {
    'uart0_on': (0xa1429c, 8, (1,)), 'awake': (0xa142f4, 8, (0,)),
    'uart0_115200_8n1': (0xa14250, 32, (115200, 3)),
    'rx_saved': (0xa14280, 32, (0x2c15f0,)), 'rx_live': (0xa142a0, 32, (0x2c15f0,)),
    'rx_buffer': (0xa142ac, 32, (0xa428b4,)), 'rx_size': (0xa142b0, 16, (16,)),
    'rx_threshold': (0xa142b2, 16, None),
    'rx_empty': (0xa142b4, 16, (0,)), 'rx_condition': (0xa142b6, 8, (7,)),
    'channel_free': (0xa14404, 8, (1,)), 'tx_owner': (0xa14408, 32, (0x2c15c0,)),
    'channel_empty': (0xa1440c, 32, (0, 0)), 'diag_state': (0xa14414, 8, None),
    'diag_empty': (0xa1441c, 32, (0, 0)), 'list_null': (0xa14424, 32, (0,)),
    'no_pending': (0xa14430, 32, (0,)), 'no_args': (0xa14440, 32, (0,)),
    'table': (0xa12cfc, 32, DD), 'uart_input': (0xa14434, 16, (0,)),
    'entry_empty': (0xa14438, 32, (0,)), 'stop_entry': (0xa14438, 32, (0xa12cfc,)),
    'noarg_format': (0xa1443c, 16, (0,)), 'received': (0xa428b0, 32, None),
    'same_history': (0x400000a0, 32, (26,)),
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(p, digest=None):
    need(p.resolve() == p and p.is_file(), str(p))
    raw = p.read_bytes()
    need(digest is None or sha(raw) == digest, 'identity ' + str(p))
    return raw


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def load(p):
    def unique(items):
        obj = dict(items)
        need(len(items) == len(obj), 'duplicate JSON key')
        return obj
    return json.loads(read(p), object_pairs_hook=unique)


def helpers():
    def pin(p, h):
        context = dict(__file__=str(p), __name__='pinned_' + p.stem)
        exec(compile(read(p, h), str(p), 'exec'), context)
        return SimpleNamespace(**context)
    owner = pin(OWNER / 'owner.py', '31efb71c0a4807297308ca78c615d78224d860fac977a9bae2be9c09d2e32110')
    review = pin(OWNER / 'review.py', '1f7c88a8517d97022c423f02067e7ac7863dca998d2154160480ecef674f29db')
    watch = pin(WATCH / 'watch.py', '9b1246ef0889121f7a9346610bd99e5828d855563a34cc37a1bce62fada2263c')
    read(ROOT / 'tools/iso_probe/devices.json', UART_MAP)
    read(ROOT / watch.OLD / 'devices.json', UART_MAP)
    return owner, review, watch


def signed_evidence():
    report = A / 'relay-due-failed-scan-review-20261228/scan.json'
    board = json.loads(read(report, 'c5a6dfbec8b1baf6e00c05d4f4a43e8271b720aed51ac044c0587b145e906437'))['boards'][G]
    manifest = json.loads(read(DUE / 'manifest.json', board['manifest']))
    need(manifest['control_node'] == 1, 'not G')
    def archived(name):
        return read(DUE / name, manifest['files'][name]['sha256'])
    elf, image = archived('ws63-audio.elf'), archived('ws63-audio-sign.bin')
    app = read(A / 'relay-pairs-post-guard-ap1-20261228' / G / 'application.bin', board['ap1'])
    need(sha(elf) == board['ELF'] and sha(image) == board['signed'] and
         image.ljust(0x1b6000, b'\xff') == app, 'G application')
    cfg = archived('mconfig.h').decode()
    need(all('#define CONFIG_' + k + '\n' in cfg for k in (
        'AT_UART 0', 'AT_UART_BAUDRATE 115200', 'DYNAMIC_UART_ID_BINDDING 1', 'AT_GLE 1')), 'UART profile')
    symbols, asm = archived('symbols.txt').decode(), archived('linked.asm').decode()
    ph = struct.unpack_from('<I', elf, 28)[0]
    stride, count = struct.unpack_from('<HH', elf, 42)
    segs = [struct.unpack_from('<8I', elf, ph + j * stride) for j in range(count)]

    def body(pc, size):
        segment, = [s for s in segs if s[0] == 1 and s[2] <= pc and pc + size <= s[2] + s[4]]
        start = segment[1] + pc - segment[2]
        off = segment[3] + pc - segment[2] - 0x230000
        raw = elf[start:start + size]
        need(off >= 0 and len(raw) == size and raw == image[off:off + size], 'signed section')
        return raw
    need(struct.unpack('<7I', body(0xa12cfc, 28)) == DD and body(DD[0], 12) == b'SLESTOPSCAN\0', 'DD row 11')
    need(body(0x242f40, 5) == b'OK\r\n\0' and body(0x243800, 8) == b'ERROR\r\n\0', 'responses')
    anchors = {
        'g_uart_attr': (0xa14250, 24), 'g_uart_callback': (0xa14280, 12),
        'g_uart_inited': (0xa1429c, 3), 'g_uart_rx_state_array': (0xa142a0, 72),
        'g_uart_suspend_flag': (0xa142f4, 3), 'g_channel_entry': (0xa14404, 32),
        'g_at_cmd_list': (0xa14424, 4), 'g_at_remain_list': (0xa14430, 4),
        'g_at_control_block': (0xa14434, 16), 'g_at_uart_recv_cnt': (0xa428b0, 4),
        'g_at_uart_rx_buffer': (0xa428b4, 16), 'at_bt_cmd_dd_table': (0xa12be4, 364)}
    for name, (pc, size) in anchors.items():
        need(re.search(rf'^{pc:08x} {size:08x} [BbDd] {name}$', symbols, re.M), name)
    checks = {
        'at_uart_init': ('0x1c200', '<uapi_nv_read>', '0xa428af', '0x2c15f0', '0x2c15c0'),
        'uapi_uart_init': ('0xa14250', '0xa1429c', '0xa142a0', '0xa142f4'),
        'uapi_uart_register_rx_callback': ('0xa14280', '0xa142a0', 'sw a5,0(s0)', 'sh a5,18(s0)', 'sb a5,22(s0)'),
        'uart_rx_buffer_report': ('0xa142a0', 'lhu a1,20(a5)', 'jalr a4', 'sh zero,20(s0)'),
        'at_uart_rx_callback': ('0xa428b0', 'li a0,0', '<uapi_at_channel_data_recv>'),
        'at_channel_is_data_integrated': ('bnei a4,13', 'beqi a4,10'),
        'at_channel_data_reset': ('0xa14404', 'sw zero,8(a0)', 'sb a5,0(a0)'),
        'at_write_func': ('0xa428af', '<uapi_uart_write>'),
        'at_msg_process': ('<at_proc_cmd_handle>',),
        'at_parse_get_next_remain_cmd': ('0xa14430',),
        'uapi_at_cmd_table_register': ('0xa14424', 'li a0,12', '<at_malloc>'),
        'at_cmd_find_entry': ('0xa14424', 'muliadd s4,zero,s5,28', '<strncmp>', 'lw s0,8(s0)'),
        'at_proc_cmd_handle': ('0xa14434', '<at_cmd_find_entry>', 'sw a0,4(s0)', 'sb a0,9(s0)',
                               'lw a5,12(a5)', 'jalr a5', '0x242f40', '0x243800'),
        'at_proc_para_arguments_finish': ('0xa14434', 'sw zero,12(s0)'),
        'sle_at_stop_scan': ('<sle_stop_seek>', 'snez a0,a0'),
    }
    functions = {}
    for name, expected in checks.items():
        addr, length = re.findall(rf'^([0-9a-f]+) ([0-9a-f]+) [tT] {name}$', symbols, re.M)[0]
        pc, size = int(addr, 16), int(length, 16)
        raw = body(pc, size)
        block = asm.split(addr + ' <' + name + '>:\n', 1)[1].split('\n\n', 1)[0]
        offset, ins = 0, []
        for p, op, text in re.findall(r'^\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.*)', block, re.M):
            if offset == size:
                break
            data = bytes.fromhex(op)[::-1]
            need(pc + offset == int(p, 16) and raw[offset:offset + len(data)] == data, name)
            ins.append(' '.join(text.split()))
            offset += len(data)
        need(offset == size and all(any(x in t for t in ins) for x in expected), name)
        functions[name] = dict(pc=hex(pc), bytes=size, sha256=sha(raw))
    return dict(manifest=board['manifest'], signed=board['signed'], elf=board['ELF'], full=board['ap1'],
                original_deadline=board['prior_solo_deadline_stage'], commands=board['commands']['SLESTOPSCAN'],
                static_uart='NV 0x3002 or default UART0, 115200 8N1', functions=functions,
                live_table_list_membership_proven=False)


def config(original):
    # The sealed G plan already checks the image, RTC, 26 on both history reads,
    # PMP, LM, ACB, ES and workers. It stops on the first non-normal sample.
    need(sha(original) == PREVIOUS, 'different G command input')
    lines = ['set checks ""']
    for key, (address, width, expected) in FIELDS.items():
        n = len(expected) if expected else 1
        lines += [f'set values [read_memory {address:#x} {width} {n}]',
                  f'if {{[llength $values] != {n}}} {{error "G_SIZE_{key}"}}',
                  'foreach value $values {if {$value < 0 || $value > ' + str((1 << width) - 1) +
                  '} {error "G_RANGE_' + key + '"}}']
        expr = ' && '.join(f'([lindex $values {k}] == {v})' for k, v in enumerate(expected or ()))
        lines.append('append checks "|' + key + '=[expr {' + (expr or '[lindex $values 0] + 0') + '}]"')
    lines += [f'echo "G_UART {G} $i$checks"']
    current = original.decode()
    site = f'echo "DISC_META {G} $i$state"\n'
    need(current.count(site) == 1 and current.count('read_memory ') == 52, 'old command layout')
    out = current.replace(site, site + '\n'.join(lines) + '\n')
    need(out.count('read_memory ') == 52 + len(FIELDS) and out.count('adapter serial ') == 1 and
         'adapter serial ' + G + '\n' in out and 'set WS63_FLASH 0\n' in out and
         not re.search(r'(?i)\b(reset|halt|resume|mww|mwh|mwb|program|load_image|write_memory|exec|open|eval|reg)\b', out),
         'non-read command')
    return out.encode()


def ownership(owner, before, during, after):
    pid = after['pid']
    need(type(pid) is int and pid > 1 and type(after['status']) is int and after['status'] == 0, 'exit')
    times = []
    for point, transient in ((before['state'], False), (during, True), (after['state'], False)):
        owner.compare(point['live'], point['topology'], point['bridge'],
                      serial=G if transient else None, observer_pid=pid if transient else None)
        need(type(point['stamp']) is int and point['stamp'] > 0, 'host time')
        times.append(point['stamp'])
    need(times[0] < times[1] < times[2], 'host chronology')
    return times


def parse(log, review, historical=False):
    text = log.decode('ascii', 'strict')
    need(text.endswith('\n') and 'shutdown command invoked' in text, 'incomplete log')
    old = review.inspect(G, text, 0)
    tags = [s for s in text.splitlines() if s.startswith(('CODE_', 'DISC_', 'G_UART', 'OWNER_'))]
    need(tags.pop(0) == 'CODE_BEGIN=running' and tags.pop() == 'CODE_END=running', 'CPU brackets')
    rows = []
    for i, row in enumerate(old['rows']):
        meta = {}
        for tag, expected in [('DISC_META', DISC)] + ([] if historical else [('G_UART', FIELDS)]):
            need(bool(tags), 'missing ' + tag)
            prefix, *values = tags.pop(0).split('|')
            need(prefix == f'{tag} {G} {i}' and len(values) == len(expected), tag)
            for raw, name in zip(values, expected, strict=True):
                k, v = raw.split('=')
                need(k == name and re.fullmatch('0|[1-9][0-9]{0,9}', v), 'bad field ' + raw)
                if k in FIELDS:
                    _, width, cmp = FIELDS[k]
                    bound = (1 << width) if cmp is None else 2
                else:
                    bound = 1 << (32 if k == 'stop' else 8)
                need(int(v) < bound, 'range ' + k)
                meta[k] = int(v)
        need(tags and tags.pop(0).startswith(f'OWNER_POINT {G} {i}|'), 'missing point')
        rows.append(dict(**row, metadata=meta))
    need(tags == ([f'OWNER_STOP {G} {len(rows)-1}'] if old['stopped'] else []), 'stop order')
    return dict(serial=G, rows=rows, original_result=old['result'], stopped=old['stopped'], **NO_AUTH)


def assess(observation, phase, previous=None):
    need(phase in ('before', 'after'), 'phase')
    need(observation['serial'] == G and bool(observation['rows']), 'G only')
    before = phase == 'before'
    if not before:
        need(previous is not None and previous['phase'] == 'before' and previous['observation_checks'] == [],
             'first observation missing or inconsistent')
    failures = []
    def require(test, label):
        if not test:
            failures.append(label)
    require(len(observation['rows']) == 1 and observation['stopped'], 'unexpected sample count/stop')
    row = observation['rows'][0]
    require('rtc' not in row['review'] and 0 < row['elapsed'] < 8192, 'counter range')
    f, m = row['fields'], row['metadata']
    need(set(m) == set(DISC) | set(FIELDS), 'missing AT dispatch evidence')
    # A non-null LM/event scan descriptor alone does not establish activity.
    # Only the phase-specific manager bit, stop callback and scheduler are assessed.
    expected = dict(cached_stage=99, cached_pcm_watch=1, handle_past_only=65535)
    for name, value in f.items():
        if name in ('cached_lm_scan', 'cached_event_scan'):
            require(value in (0, 1) and (not before or value == 1), name)
        elif before and name.removesuffix('_count') in ('es_primary', 'es_normal', 'es_ready0'):
            count = f[name.removesuffix('_count') + '_count']
            require(count in ((1,) if name.startswith('es_primary') else (0, 1)), name + ' count')
            require(value == (count if name.endswith('_count') else 7 * count), name)
        else:
            require(value == expected.get(name, 0), name)
    wanted = dict(active=int(before), stop=int(not before), stop_owner=1, result_owner=1,
                  at_reg=1, enabled=2, at_init=1, bus=0)
    for k, v in wanted.items():
        require(m[k] == v, k)
    bits = dict(entry_empty=int(before), stop_entry=int(not before), list_null=0)
    for k, (_, _, expected) in FIELDS.items():
        if expected is not None:
            require(m[k] == bits.get(k, 1), k)
    require(m['diag_state'] in (0, 1), 'another AT channel busy')
    require(0 < m['rx_threshold'] <= 16, 'rx_threshold')
    if before:
        require(m['received'] == 0, 'prior UART bytes require ownership review')
    else:
        prior = previous['rows'][0]
        require(m['received'] - prior['metadata']['received'] == 15, 'UART byte count')
        require(prior['metadata']['rx_threshold'] == m['rx_threshold'], 'UART changed')
    return dict(**observation, phase=phase, observation_checks=failures, cached_nonatomic=True,
                command_receipt_verified=False, actual_uart_wiring_proven=False,
                meaning='A faulted application with a retained watch. Compare the separate command transcript and owner records.')


def history():
    for line in read(OLD / 'SHA256SUMS', HISTORY).decode().splitlines():
        h, name = line.split('  ', 1)
        if name.startswith('./' + G + '/'):
            read(OLD / name, h)
    owner, review, _ = helpers()
    d = OLD / G
    before, during, after = (load(d / n) for n in ('before.json', 'during.json', 'after.json'))
    need(before['config'] == PREVIOUS == sha(read(d / 'readback.cfg')), 'old config')
    times = ownership(owner, before, during, after)
    observed = parse(read(d / 'probe.log'), review, historical=True)
    return dict(historical_only=True, owner_sample_ns=times, observation=observed, build=signed_evidence(),
                lacks=['live AT channel, callback and DD row', 'this command and a matching completion',
                       'watch retirement', 'present-day ownership and quiescence'], **NO_AUTH)


def folder(phase):
    need(phase in ('before', 'after'), 'invalid phase')
    return A / f'relay-due-g305-discovery-{phase}-20261228'


def plan(phase):
    h = history()
    body = config(read(OLD / G / 'readback.cfg'))
    specs = dict(serial=G, phase=phase, build=h['build'], output=str(folder(phase)), prior=HISTORY,
                 script=sha(read(SELF)), config=sha(body), drivers=DRIVERS, fixed_scalars=FIELDS,
                 max_reads_per_point=52 + len(FIELDS), starts_device=False, **NO_AUTH)
    if phase == 'after':
        initial = verify('before')
        need(not initial['observation_checks'], 'before sample inconsistent')
        specs['before'] = sha(json_bytes(initial))
    return specs, body


def inventory(owner):
    sysfs = Path('/sys/bus/usb/devices')
    result = {}
    # Fixed topology and both aliases. No serial ports are opened.
    for sn, binding in owner.expected['nodes'].items():
        node = sysfs / binding['topology']
        need((node / 'idVendor').read_text().strip() == '1366' and
             (node / 'serial').read_text().strip().lstrip('0') == sn, 'probe identity')
        device = int((node / 'devnum').read_text())
        bus = int((node / 'busnum').read_text())
        alias = Path(binding['by_path'])
        need(alias.is_symlink(), 'serial alias')
        uart = alias.resolve(strict=True)
        tty = Path('/sys/class/tty') / uart.name / 'device'
        result[sn] = dict(topology=node.name, product=(node / 'idProduct').read_text().strip(),
                          usb=f'/dev/bus/usb/{bus:03}/{device:03}', by_path=str(alias), uart=str(uart),
                          uart_sysfs=str(tty.resolve(strict=True)))
    need(result == owner.expected['nodes'], 'changed physical mapping')
    return result


def state(fd, owner, watch, pid=None):
    def exclusive():
        need(os.path.samestat(os.fstat(fd), A.stat()), 'directory identity')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True

    def who(paths):
        need(all(stat.S_ISCHR(os.stat(p).st_mode) for p in paths), 'character devices')
        result = subprocess.run(['/usr/bin/fuser', *paths], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout

    proof = watch.snapshot_from(lambda: inventory(owner), exclusive, who)
    topology = ''.join(f'{port} {name} ' + (Path('/sys/bus/usb/devices') / port / name).read_text()
                       for port in ('7-1.1', '7-1.2') for name in ('busnum', 'devnum', 'idVendor', 'idProduct'))
    bridges = list(owner.extra)
    holders = watch.device_owners(bridges, *who(bridges))
    owner.compare(proof, topology, holders, serial=G if pid is not None else None, observer_pid=pid)
    return dict(stamp=time.monotonic_ns(), live=proof, topology=topology, bridge=holders)


def command(out):
    need(out in (folder('before'), folder('after')), 'unexpected output')
    return [str(HS / 'openocd'), '-s', str(HS), '-f', str(out / 'readback.cfg')]


def save(p, payload):
    with p.open('xb') as f:
        f.write(payload if isinstance(payload, bytes) else json_bytes(payload))


def verify(phase, recording=False):
    out = folder(phase)
    specs, cfg = plan(phase)
    need(read(out / 'plan.json') == json_bytes(specs) and read(out / 'readback.cfg') == cfg and
         read(out / 'discovery.py', specs['script']), 'different read plan')
    owner, review, _ = helpers()
    start, during, end = (load(out / n) for n in ('before.json', 'during.json', 'after.json'))
    need(start['argv'] == command(out) and start['config'] == specs['config'], 'different command')
    stamps = ownership(owner, start, during, end)
    previous = verify('before') if phase == 'after' else None
    raw = read(out / 'probe.log')
    result = assess(parse(raw, review), phase, previous)
    result.update(owner_sample_ns=stamps, observer_pid=end['pid'], raw_sha256=sha(raw),
                  evidence={name: sha(read(out / name)) for name in
                            ('plan.json', 'discovery.py', 'readback.cfg', 'before.json', 'during.json', 'after.json')})
    if previous:
        ticks = (result['rows'][0]['begin'] - previous['rows'][0]['end']) & 0xffffffff
        low = (stamps[0] - previous['owner_sample_ns'][-1]) * 32768 // 10**9
        high = (stamps[-1] - previous['owner_sample_ns'][0]) * 32768 // 10**9
        result['clock_check'] = dict(ticks=ticks, host_low=low, host_high=high)
        if not 0 < low <= ticks <= high + 1 < 2**32:
            result['observation_checks'].append('RTC/host brackets inconsistent or ambiguous')
    if recording:
        save(out / 'report.json', result)
    need(read(out / 'report.json') == json_bytes(result), 'changed observation')
    return result


def capture(phase, token):
    need(sys.flags.isolated and sys.dont_write_bytecode and __debug__ and
         not any(name in os.environ for name in ('WS63_DEVICES', 'OPENOCD_SCRIPTS', 'LD_PRELOAD')),
         'isolated reviewed environment required')
    specs, cfg = plan(phase)
    need(sha(json_bytes(specs)) == token, 'wrong plan digest')
    for name, digest in DRIVERS.items():
        read(HS / name, digest)
    owner, _, watch = helpers()
    out = folder(phase)
    need(out.resolve() == out and not out.exists() and not out.is_symlink(), 'already attempted')
    fd = os.open(A, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        state(fd, owner, watch)
        out.mkdir(mode=0o700)
        save(out / 'plan.json', specs)
        save(out / 'discovery.py', read(SELF, specs['script']))
        save(out / 'readback.cfg', cfg)
        argv = command(out)
        save(out / 'before.json', dict(state=state(fd, owner, watch), argv=argv,
                                       config=sha(read(out / 'readback.cfg', specs['config']))))
        log = out / 'probe.log'
        with log.open('xb') as f:
            proc = subprocess.Popen(argv, cwd=HS, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    if proc.poll() is not None:
                        break
                    if b'CODE_BEGIN=running' in log.read_bytes():
                        observed = state(fd, owner, watch, proc.pid)
                        need(proc.poll() is None, 'lost observer')
                        save(out / 'during.json', observed)
                        break
                    time.sleep(.01)
            finally:
                # Hold the lease for this one process through normal exit. No kill or second launch.
                status = proc.wait()
                save(out / 'after.json', dict(status=status, pid=proc.pid, state=state(fd, owner, watch)))
            need((out / 'during.json').is_file(), 'missing live PID evidence')
        return verify(phase, recording=True)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('history', 'plan', 'plan-after', 'capture-before',
                                         'capture-after', 'verify-before', 'verify-after'))
    parser.add_argument('digest', nargs='?')
    args = parser.parse_args()
    need(sys.flags.isolated and __debug__ and sys.dont_write_bytecode and
         SELF == ROOT / 'tools/ws63_audio/relay_idle/discovery.py', 'run python3 -I -B from repository')
    phase = 'after' if args.mode.endswith('-after') else 'before'
    if args.mode.startswith('capture-'):
        need(args.digest and re.fullmatch('[a-f0-9]{64}', args.digest), 'require reviewed digest')
        report = capture(phase, args.digest)
    else:
        need(args.digest is None, 'unexpected argument')
        if args.mode.startswith('plan'):
            specs, _ = plan(phase)
            report = dict(digest=sha(json_bytes(specs)), plan=specs)
        elif args.mode == 'history':
            report = history()
        else:
            report = verify(phase)
    print(json_bytes(report).decode(), end='')
    if report.get('observation_checks'):
        raise SystemExit(3)


if __name__ == '__main__':
    main()
