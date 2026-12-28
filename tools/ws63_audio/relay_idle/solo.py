"""Offline G305 / T301 checks for the 6201f4445 single-boot discovery deadline."""
import argparse
import difflib
import hashlib
import json
import re
from pathlib import Path

PAIR = ('23121305', '23121301')
BASE = 'bcf8671ef3fb3748bf35696ccd4c6f244b5dfd19'
DRIVER = '55a89ec329cbe5745ad44f6926499a4ce33628f2e47e842b1cc574a52dee3e7d'
SIGNED = {
    '23121305': 'a5a0ce6c9c13181de4a19e26955d107b80561bd31302cb4245d59ccad22c1c96',
    '23121301': 'ad0a6df5ed6af4456169dcfcaf6932ecdd390b2a07f824178f7bf247fb6a7975',
}
SOURCE = '2b644083464aefa5a10e4fffc43680db77296e3fd4e9254fa7e20e311d34ee37'
SDK = 'relay-idle-sdk-20261228'
WINDOW = 'relay-idle-window-20261228'
OLD = 'relay-pairs-window-20261228'
OLD_SCRIPTS = {
    'install.py': 'bf94f5a405373ee9b1a76a6d003ea27315bd0e75f7d4c724c317602abb7438c7',
    'run.py': '9e2c8be9b6066d3feed6bcd72bfbc2209873edcb30209718815fca062f6b8bde',
    'review.py': '4a63146e1419ebb5574ab3052714f0cccff456cbb14d57ee2c12d942dbf0a1b4',
}
WINDOW_NS = 84_000_000_000
BEGIN, END = 0x230000, 0x3e6000
MARK = b'[AUDIOCTRL] DISCOVERY_CLEANUP node=%u generation=%u phase=%u status=0x%x watch=%u irq=0'


def need(value, reason):
    if not value:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def decode(raw):
    def unique(items):
        result = dict(items)
        need(len(result) == len(items), 'duplicate evidence field')
        return result
    return json.loads(raw, object_pairs_hook=unique)


def read(path, digest=None):
    need(path.is_absolute() and path.resolve() == path and path.is_file(), str(path))
    raw = path.read_bytes()
    need(digest is None or sha(raw) == digest, 'digest ' + str(path))
    return raw


def record(serial, data, pin, start_ns, reads):
    """Bind a raw transcript to one read window. Do this before parsing any terminal."""
    return dict(version=1, serial=serial, candidate=pin, uart_sha256=sha(data),
                start_ns=start_ns, reads=reads)


def inspect(serial, data):
    """Check the entire byte stream, including all bytes after DONE. No prefix verdict."""
    node = PAIR.index(serial) + 1
    stage = 2 * node
    need(data.endswith(b'\n'), 'truncated final line')
    raw = data.split(b'\n')[:-1]
    lines = [line.removesuffix(b'\r').decode('ascii', 'replace') for line in raw]
    need(not any(tag in data for tag in (b'LLCP_BOUND ', b'[AUDIOPCM] EVENT ', b'[AUDIOCTRL] CONNECTION ',
        b'[AUDIOCTRL] CONNECTION_CONTEXT ', b'[AUDIOCTRL] PARENT_ENTRY ', b'[AUDIOCTRL] END ',
        b'[AUDIOPCM] END ', b'Exception', b'PANIC', b'FAIL_CLEANUP')), 'unexpected activity')
    order = {}

    def one(tag, pattern, key=None):
        # Search also off the line boundary to catch joined, damaged and duplicate markers.
        hits = [i for i, line in enumerate(lines) if tag in line]
        need(len(hits) == 1, 'missing or repeated ' + tag)
        i = hits[0]
        match = re.fullmatch(re.escape(tag) + pattern, lines[i])
        need(match is not None, 'malformed ' + tag)
        order[key or tag.split()[1]] = i + 1
        return match

    one('[AUDIOPCM] BOOT ', f'ws63-audio-pcm-session-1 node={node} bytes=320 period_us=10000 '
        r'buffer_us=60000 duration_us=3000000 security=required-experimental [ -~]+', 'pcm_boot')
    one('[AUDIOCTRL] BOOT ', f'ws63-audio-control-node-{node} scope=control-candidate-not-full-PCM-service')
    one('[AUDIOCTRL] PAIR_REMOVE_CONFIRMED ', 'api=0 callback=0 seen=1 native_absent=1 queues_quiet=1 foreign=0 irq=0')
    tid = one('[AUDIOCTRL] READY ', rf'node={node} client=\d+ server=\d+ host_tid=([1-9]\d*)')[1]
    one('[AUDIOCTRL] PREBIND_WATCH ', 'generation=1 irq=0')
    frame = one('[AUDIOPCM] HOST_STACK_PHASE ', rf'phase=7 point=0 tid={tid} size=(\d+) peak=(\d+) current=(\d+) overflow=0 irq=0')
    size, peak, current = map(int, frame.groups())
    need(0 < current <= peak <= size, 'Host checkpoint')
    one('[AUDIOCTRL] FAIL ', f'where=deadline code=0x{stage} stage={stage}')
    phases = [4, 12] if node == 1 else [4, 6, 12]
    need(data.count(b'DISCOVERY_CLEANUP') == len(phases), 'missing, blocked or repeated cleanup')
    for phase in phases[:-1]:
        one(f'[AUDIOCTRL] DISCOVERY_CLEANUP node={node} generation=1 phase={phase} ',
            'status=0x0 watch=1 irq=0', f'phase{phase}')
    one('[AUDIOCTRL] PREBIND_RETIRED ', 'generation=1 queued=0 delivered=0 discarded=0 scope=lifetime irq=0')
    one('[AUDIOCTRL] TM_RETIRED ', 'generation=1 queued=0 delivered=0 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0')
    one('[AUDIOCTRL] CONNECTION_RETIRED ', r'submitted=0 completed=0 rejected=0 pending=0 high=0 faults=0 '
        r'producer=-?\d+ consumer=-?\d+ scope=connection-state-only irq=0')
    one('[AUDIOCTRL] HCI_QUEUE_RETIRED ', r'generation=1 acb=65535 queued=\d+ executed=\d+ discarded=\d+ cancelled=\d+ rejected=0 '
        r'pending=0 invalid=0 context_errors=0 producer=-?\d+ consumer=-?\d+ scope=global-queues irq=0')
    one('[AUDIOCTRL] SECURITY_HCI_RETIRED ', r'version=2 generation=1 classes=\d+ command_pending=0 timer_pending=0 '
        r'command_faults=0 timer_faults=0 scope=boot-security-classes-not-controller-fence irq=0')
    one('[AUDIOCTRL] PARENT_ENTRY_SCOPE ', 'version=1 generation=1 capacity=8 used=0 omitted=0 invalid=0 '
        'zero_clock=0 scope=first-retired-prefix irq=0')
    one('[AUDIOCTRL] PARTIAL_CONTROL_RETIRED ', 'generation=1 conn=65535 acquired=0 pcm_attached=0 irq=0')
    one(f'[AUDIOCTRL] DISCOVERY_CLEANUP node={node} generation=1 phase=12 ', 'status=0x0 watch=0 irq=0', 'done')
    need(list(order.values()) == sorted(set(order.values())), 'wrong transaction order')
    tail = b'\n'.join(raw[order['done']:]).lower()
    need(not any(k in tail for k in (b'[audio', b'[acore] sle ', b'boot.', b'panic', b'exception')), 'activity after DONE')
    end = sum(len(x) + 1 for x in raw[:order['done']])
    return dict(lines=order, end=end, phases=phases, deadline_failure=True, host_tid=int(tid),
                stack_checkpoint=dict(size=size, peak=peak, current=current))


def verify(serial, data, pin, window):
    """A second read must follow DONE. Check every read, not only a selected interval."""
    need(type(window['version']) is int and window == record(serial, data, pin, window['start_ns'], window['reads']),
         'capture identity')
    need(type(window['start_ns']) is int and window['start_ns'] > 0, 'capture origin')
    result = inspect(serial, data)
    prior = count = gap = longest = 0
    done = None
    for i, (start, end, n) in enumerate(window['reads']):
        need(all(type(x) is int for x in (start, end, n)) and prior <= start < WINDOW_NS
             and start <= end and 0 <= n <= 4096, 'read order or length')
        gap, longest = max(gap, start - prior), max(longest, end - start)
        prior = end
        count += n
        if done is None and count >= result['end']:
            need(end < WINDOW_NS, 'late completion')
            done = i
    need(count == len(data) and done is not None and done + 1 < len(window['reads'])
         and prior >= WINDOW_NS, 'truncated capture or missing tail read')
    return dict(result, observed_ns=prior, completion_read=done, completion_by_ns=window['reads'][done][1],
                max_read_ns=longest, max_gap_ns=gap, tail_reads=len(window['reads'])-done-1, tail_bytes=count-result['end'],
                uart_sha256=sha(data), serial=serial, candidate=pin)


def pair_terminal(serial, data):
    """Keep normal END separate. A failed discovery alone cannot establish an idle CPU."""
    if b'[AUDIOCTRL] FAIL ' in data or b'DISCOVERY_CLEANUP' in data:
        inspect(serial, data)
        return
    node = PAIR.index(serial) + 1
    need(data.count(b'[AUDIOPCM] BOOT ') == data.count(b'[AUDIOCTRL] BOOT ') == 1
         and f'ws63-audio-pcm-session-1 node={node} '.encode() in data, 'paired boot')
    tag = b'[AUDIOCTRL] END '
    need(data.count(tag) == 1 and re.search(rb'(?m)^\[AUDIOCTRL\] END bound=1 native_disconnect=1 '
         rb'detach_failed=0 rx=\d+ tx=\d+ scope=pcm-control\r?\n', data), 'missing connected terminal')
    need(not any(t in data.split(tag)[1] for t in (b'[AUDIOCTRL] CONNECTION ', b'LLCP_BOUND ', b'[AUDIOPCM] EVENT ',
         b'PANIC', b'Exception', b'boot.')), 'late activity after END')


def bindings(a, sdk_sha):
    """Only bind an externally reviewed seal. This does not grant deployment."""
    need(re.fullmatch('[0-9a-f]{64}', sdk_sha), 'SDK seal')
    sdk = a / SDK
    entries = {}
    for line in read(sdk / 'SHA256SUMS', sdk_sha).decode().splitlines():
        digest, name = line.split('  ', 1)
        p = sdk / name
        need(p.is_relative_to(sdk) and p not in entries, 'duplicate or external SDK input')
        entries[p] = sha(read(p, digest))
    c, st = sdk / 'check.json', sdk / 'stack.json'
    rows = decode(read(c, entries[c]))
    stack = decode(read(st, entries[st]))
    need(len(rows) == 2 and stack['check_sha256'] == entries[c]
         and all(stack[k] is False for k in ('approval', 'prior_only', 'peak_proven')), 'SDK scope')
    result = {}
    for node, (serial, role) in enumerate(zip(PAIR, ('G305', 'T301')), 1):
        row, side = rows[node - 1], stack[role]
        need(side['board'] == int(serial) and not side['manual_review'] and not row['manual_review']
             and row['deployed'] is False, 'unresolved review')
        rec = row['candidate']
        build = a / f'build-host-relay-idle-node{node}-20261228'
        need(rec['build'] == build.name and rec['base'] == BASE and rec['sector_end'] == hex(END), 'build identity')
        files = rec['digests']
        manifest = decode(read(build / 'manifest.json', files['manifest.json']))
        need(manifest['control_node'] == node and manifest['repository']['base_commit'] == BASE, 'wrong node')
        for src, digest in (('source/app/audio_control.c', SOURCE), ('tools/build_audio.py', DRIVER)):
            need(manifest['files'][src]['sha256'] == sha(read(build / src, digest)), 'wrong source ' + src)
        for name in ('ws63-audio-sign.bin', 'ws63-audio.elf', 'ws63-audio-app.fwpkg'):
            need(files[name] == manifest['files'][name]['sha256'] == sha(read(build / name)), name)
        app = read(build / 'ws63-audio-sign.bin', SIGNED[serial])
        need(len(app) == rec['app_bytes'] and app.count(MARK) == 1
             and 0 <= END - BEGIN - len(app) == row['expected_ff_tail'] < 4096
             and sha(app.ljust(END - BEGIN, b'\xff')) == row['expected_full'], 'application interval')
        result[serial] = dict(sdk=sdk_sha, build=build.name, files=files, full=row['expected_full'])
    need(result[PAIR[0]]['full'] != result[PAIR[1]]['full'], 'duplicate application')
    return result


def derive(name, original, pins, module_sha):
    """Compute the narrow text delta in memory. Never load an operator or a device module."""
    need(sha(original) == OLD_SCRIPTS[name], 'PAIRS text drift')
    text = original.decode()

    def change(before, after):
        nonlocal text
        need(text.count(before) == 1, 'ambiguous operator site')
        text = text.replace(before, after)

    if name == 'install.py':
        change('import serial\n', f"""import serial
solo_path=root/'tools/ws63_audio/relay_idle/solo.py'
solo_code=solo_path.read_bytes()
require(solo_path.resolve()==solo_path and g.digest(solo_code)=={module_sha!r},'solo review identity')
solo_spec=importlib.util.spec_from_file_location('relay_idle_solo',solo_path)
solo=importlib.util.module_from_spec(solo_spec)
exec(compile(solo_code,str(solo_path),'exec'),vars(solo))
solo_pins=solo.bindings(A,{pins[PAIR[0]]['sdk']!r})
require(solo_pins=={pins!r} and all(N[s]==A/solo_pins[s]['build'] for s in pair),'solo SDK identity')
""")
        change('def verified(s):', """    solo.verify(s,data,solo_pins[s],solo.decode(solo.read(S/'new'/s/'solo-window.json')))
def verified(s):""")
        change("boot_sha=sha(out/'solo.uart.bin'))", "boot_sha=sha(out/'solo.uart.bin'),window_sha=sha(out/'solo-window.json'))")
        change('    deadline=time.monotonic()+84', '    start=time.monotonic_ns();reads=[]')
        change('        while time.monotonic()<deadline:\n            x=dev.read(4096)',
               '        while (begin:=time.monotonic_ns()-start)<solo.WINDOW_NS:\n'
               '            x=dev.read(4096)\n            reads.append([begin,time.monotonic_ns()-start,len(x)])')
        change("            if b'[AUDIOCTRL] FAIL where=deadline code=' in raw and b' stage=' in raw[raw.index(b'[AUDIOCTRL] FAIL where=deadline code='):]:break",
               "    save(d/'solo-window.json',solo.record(s,raw,solo_pins[s],start,reads))")
    elif name == 'run.py':
        change("'missing terminal, no halt')", "'missing terminal, no halt')\n        solo.pair_terminal(s,x)")
    compile(text, name, 'exec')
    return text.encode()


def review(a, sdk_sha, preview):
    pins = bindings(a, sdk_sha)
    module = a.parents[1] / 'tools/ws63_audio/relay_idle/solo.py'
    need(Path(__file__).resolve() == module, 'review from repository')
    digests = {}
    for name in OLD_SCRIPTS:
        old = read(a / OLD / 'operator' / name)
        new = derive(name, old, pins, sha(read(module)))
        if preview:
            print(''.join(difflib.unified_diff(old.decode().splitlines(True), new.decode().splitlines(True),
                                               'PAIRS/' + name, 'IDLE/' + name, n=1)), end='')
        else:
            need(read(a / WINDOW / 'operator' / name) == new, 'unreviewed changes ' + name)
        digests[name] = sha(new)
    return dict(operators=digests, pins=pins, module=sha(read(module)))


def evidence(a, serial, pin):
    folder = a / WINDOW / 'board'
    d = folder / 'new' / serial
    data = read(d / 'solo.uart.bin')
    timing = read(d / 'solo-window.json')
    window = decode(timing)
    report = verify(serial, data, pin, window)
    flash, dump = (decode(read(d / n)) for n in ('flash-process.json', 'process.json'))
    need(flash['exit'] == dump['exit'] == 0 and flash['end_ns'] <= window['start_ns']
         and window['start_ns'] + report['observed_ns'] <= dump['start_ns'], 'capture chronology')
    v = decode(read(d / 'verify.json'))
    receipt = decode(read(folder / 'flash' / serial / 'metadata.json', v['receipt']))
    app = read(a / pin['build'] / 'ws63-audio-sign.bin', pin['files']['ws63-audio-sign.bin'])
    need(v['boot_sha'] == sha(data) and v['window_sha'] == sha(timing) and v['range'] == [BEGIN, END]
         and v['length'] == END - BEGIN and v['signed_length'] == len(app)
         and all(v[k] is True for k in ('signed', 'tail', 'all_bytes'))
         and v['actual'] == v['expected'] == pin['full']
         and read(d / 'application.bin', pin['full']) == app.ljust(END - BEGIN, b'\xff'), 'full readback')
    need(receipt['serial'] == serial and receipt['entry'] == 'ws63-audio' and receipt['terminal'] is True
         and receipt['phase'] == 'finished' and receipt['reset_exit'] == receipt['flash_exit'] == 0
         and receipt['image_sha256'] == v['app'] == sha(app)
         and receipt['package_sha256'] == pin['files']['ws63-audio-app.fwpkg'], 'receipt identity')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('preview', 'review', 'evidence'))
    parser.add_argument('--sdk-sha', required=True, help='independently reviewed SHA256 of SDK/SHA256SUMS')
    args = parser.parse_args()
    a = Path.cwd() / 'artifacts/ws63-audio'
    report = review(a, args.sdk_sha, args.mode == 'preview')
    if args.mode == 'preview':
        return
    if args.mode == 'evidence':
        report['solo'] = {s: evidence(a, s, report['pins'][s]) for s in PAIR}
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
