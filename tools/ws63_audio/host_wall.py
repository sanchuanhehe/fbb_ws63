"""Offline checks for the first sealed Host residency record in a BODY run."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

WORDS = 127
NAMES = ('unmarked entry ssap llcp properties root_rx cleanup auth channel public '
         'control before_source source flush due_tail after_source admission '
         'check_before native_channel check_after tx_completion radio periodic '
         'control_llcp control_auth').split()
HEADER = ('version last_stage parent generation first_post last_post posts marked '
          'wall_us irq_us dirty source_pending rx_pending host_pending host_only errors '
          'first_lo first_hi last_lo last_hi signals with_timer multiple peak_signals '
          'marked_wall marked_irq').split()


def record_range(build):
    from watchdog_progress import pinned_symbols
    if json.loads((build/'manifest.json').read_text()).get('pcm_host_wall_version') != 1:
        raise ValueError('not a v1 Host wall build')
    digest, symbols = pinned_symbols(build, extra_sizes={'host_wall_report': WORDS*4})
    address, words = symbols['host_wall_report']
    return digest, (address, words*4)


def decode(data, repeat):
    if data != repeat or len(data) != 4*WORDS:
        raise ValueError('short or changing read')
    values = struct.unpack('<127I', data)
    h = dict(zip(HEADER, values))
    n, marks = h['posts'], h['marked']
    if (values[-1] != 1 or h['version'] != 1 or h['last_stage'] not in (22, 24)
            or h['errors'] or not h['parent'] or not h['generation'] or n != 192
            or not h['first_post'] or h['last_post'] - h['first_post'] != n-1):
        raise ValueError('invalid, incomplete or discontinuous window')
    first = h['first_lo'] | (h['first_hi'] << 32)
    last = h['last_lo'] | (h['last_hi'] << 32)
    wall, irq = h['wall_us'], h['irq_us']
    if (not first or not 0 < wall <= last-first or marks > n or irq > wall
            or (not marks and h['marked_wall']) or (marks == n and h['marked_wall'] != wall)
            or h['marked_irq'] > min(irq, h['marked_wall'])
            or irq-h['marked_irq'] > wall-h['marked_wall']):
        raise ValueError('invalid time or source totals')
    if (not h['multiple'] <= h['with_timer'] <= h['host_pending'] <= h['dirty'] <= n
            or h['host_only'] > h['host_pending']
            or max(h['source_pending'], h['rx_pending']) > h['dirty']-h['host_only']
            or (h['peak_signals'] > 1) != bool(h['multiple'])
            or bool(h['peak_signals']) != bool(h['with_timer'])
            or h['peak_signals'] > h['signals']
            or (h['multiple'] and h['signals'] < h['with_timer'] + h['multiple'] + h['peak_signals'] - 2)
            or not h['with_timer'] + h['multiple'] <= h['signals'] <=
            h['with_timer'] + h['multiple']*(h['peak_signals']-1)):
        raise ValueError('inconsistent wake counters')
    stages = {}
    for index, name in enumerate(NAMES):
        pos = len(HEADER) + index*4
        count, elapsed, handlers, peak = values[pos:pos+4]
        if (handlers > elapsed or not peak <= elapsed <= peak*count
                or (index > h['last_stage'] and count)
                or (index in (0, 1) and count != n)):
            raise ValueError('inconsistent stage '+name)
        if count:
            stages[name] = dict(intervals=count, wall_us=elapsed, irq_us=handlers,
                                residual_us=elapsed-handlers, peak_us=peak)
    if any(sum(s[key] for s in stages.values()) != h[key] for key in ('wall_us', 'irq_us')):
        raise ValueError('stage partition does not close')
    return dict(record_sha256=hashlib.sha256(data).hexdigest(), counters=h,
                elapsed_us=last-first, outside_posts_us=last-first-wall,
                residual_us=wall-irq, stages=stages,
                limits='Last marker until next boundary. Residual includes preemption, not CPU time.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    parser.add_argument('first', type=Path)
    parser.add_argument('repeat', type=Path)
    args = parser.parse_args()
    if args.first.samefile(args.repeat):
        parser.error('supply distinct AP1 reads')
    elf, (address, size) = record_range(args.build)
    result = decode(args.first.read_bytes(), args.repeat.read_bytes())
    print(json.dumps(dict(elf_sha256=elf, address=hex(address), size=size, **result), indent=2))


if __name__ == '__main__':
    main()
