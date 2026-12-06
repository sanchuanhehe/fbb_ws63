"""Resolve and sample three Host-only timer metrics in a pinned WS63 ELF."""

import json
import re
import subprocess


FIELDS = ('signals', 'queued', 'active')


def counter_address(build):
    manifest = json.loads((build / 'manifest.json').read_text())
    if manifest.get('pcm_host_deadline_defer_version') != 1:
        raise ValueError('missing Host-only timer metric ABI')
    elf = build / 'ws63-audio.elf'
    # The caller already checks the manifest's ELF SHA-256. Resolve these
    # field addresses locally, without attaching GDB to a target.
    expressions = [arg for field in FIELDS for arg in
                   ('-ex', f"p/x &'ws63_native_work.c'::work.stats.host_timer_{field}")]
    typed = subprocess.check_output(['gdb', '-nx', '-nh', '-batch', '-iex', 'set auto-load off',
                                     '-iex', 'set debuginfod enabled off', *expressions, elf], text=True)
    addresses = [int(addr, 16) for addr in re.findall(r'^\$\d+ = (0x[0-9a-f]+)$', typed, re.M)]
    symbols = subprocess.check_output(['llvm-nm', '-S', elf], text=True)
    owners = re.findall(r'^([0-9a-f]+) ([0-9a-f]+) b work$', symbols, re.M)
    if len(addresses) != len(FIELDS) or len(owners) != 1:
        raise ValueError('ambiguous Host-only timer metrics')
    base, size = map(lambda value: int(value, 16), owners[0])
    address = addresses[0]
    if (address % 4 or addresses != list(range(address, address + 12, 4)) or
            not 0xa00000 <= base <= address < address + 12 <= base + size <= 0xa85f00):
        raise ValueError('Host-only timer metrics outside the verified Host work object')
    return address


def read_commands(address):
    return [
        'if {$i % 4 == 0} {',
        'if {[catch {',
        f'set host_metrics [read_memory {address:#x} 32 3]',
        f'set host_again [read_memory {address:#x} 32 3]',
        'if {$host_again ne $host_metrics} {error "Host timer counters changed"}',
        '} host_error]} {',
        'echo "HOST_TIMER_GAP $i|$host_error"',
        '} else {',
        'echo "HOST_TIMER_POINT $i|$host_metrics"',
        '}',
        '}',
    ]


def observations(raw, watchdog):
    anchors = {row['index'] for row in watchdog['samples'] if row['index'] % 4 == 0}
    resets = set(watchdog['history_wdt_rises']) | set(watchdog['rtc_backwards'])
    previous, seen, gaps, points = {}, set(), [], []
    for line in raw.splitlines():
        tag, _, fields = line.partition(' ')
        if tag not in ('HOST_TIMER_GAP', 'HOST_TIMER_POINT'):
            continue
        index, data = fields.split('|', maxsplit=1)
        index = int(index)
        if index not in anchors or index in seen:
            raise ValueError('duplicate or unanchored Host timer sample')
        seen.add(index)
        if tag == 'HOST_TIMER_GAP':
            gaps.append(dict(index=index, error=data))
            continue
        words = data.split()
        if len(words) != 3 or any(not re.fullmatch(r'0x[0-9a-fA-F]{1,8}', word) for word in words):
            raise ValueError('invalid Host timer sample')
        metrics = dict(zip(FIELDS, (int(word, 16) for word in words), strict=True))
        epoch = sum(reset <= index for reset in resets)
        if (metrics['queued'] + metrics['active'] > metrics['signals'] or
                any(metrics[k] < previous.get(epoch, {}).get(k, 0) for k in FIELDS)):
            gaps.append(dict(index=index, error='inconsistent Host timer accounting'))
            continue
        previous[epoch] = metrics
        points.append(dict(index=index, boot_epoch=epoch, **metrics))
    return dict(points=points, gaps=gaps, missing=sorted(anchors - seen),
                scope='Host-only timer signal attempts and immediate writes deferred on the same Host work lease')
