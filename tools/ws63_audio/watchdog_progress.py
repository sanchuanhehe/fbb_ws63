"""Bounded AP1 observations of the WS63 watchdog and firmware progress."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

import cpup_progress
import host_deadline_evidence
import parent_map_rx_evidence
from runtime_image import ap1_read_command
from periodic_native_snapshot import AUDIO_PAIR, ROOT


RTC = 0x4000501c
TICKS_PER_SECOND = 32768
MASK = (1 << 32) - 1
REGISTERS = dict(load=(0x40006004, 1), control=(0x40006010, 1),
                 raw_masked=(0x40006018, 2), history=(0x400000a0, 1))
PROGRESS = dict(host_enter=8, host_exit=8, idle_feed=8, host_stage=24, evidence=40)
WORDS = dict(before=1, **{key: words for key, (_, words) in REGISTERS.items()},
             **{key: size // 4 for key, size in PROGRESS.items()}, after=1)
PREFIX = 'WDT_SAMPLE '
GAP = 'WDT_GAP '
IRQ_TOTALS = ('sequence', 'enabled', 'completed', 'errors', 'total_us', 'gle_us', 'timer1_us', 'other_us')
IRQ_TOTALS_FIELDS = {1: IRQ_TOTALS, 2: (*IRQ_TOTALS, 'publish_rtc')}


def irq_total_commands(address, words):
    """Read one coherent cumulative record every four ordinary samples."""
    return [
        'if {$i % 4 == 0} {',
        'if {[catch {',
        f'set first [read_memory {address:#x} 32 1]',
        f'set totals [read_memory {address:#x} 32 {words}]',
        f'set last [read_memory {address:#x} 32 1]',
        'set irq_end [read_memory 0x4000501c 32 1]',
        'if {$first & 1 || $last != $first || [lindex $totals 0] != $first} {error "IRQ totals changed"}',
        'if {[lindex $totals 1] != 1} {error "IRQ totals not enabled"}',
        '} irq_error]} {',
        'echo "IRQ_TOTAL_GAP $i|$irq_error"',
        '} else {',
        'echo "IRQ_TOTAL_POINT $i|$after|$irq_end|$totals"',
        '}',
        '}',
    ]


def irq_total_observations(raw, watchdog_samples):
    """Keep bounded cumulative observations, including unavailable samples."""
    anchors = {row['index']: row for row in watchdog_samples if row['index'] % 4 == 0}
    seen, points, gaps = set(), [], []
    for line in raw.splitlines():
        if not line.startswith(('IRQ_TOTAL_POINT ', 'IRQ_TOTAL_GAP ')):
            continue
        tag, values = line.split(' ', maxsplit=1)
        index, fields = values.split('|', maxsplit=1)
        index = int(index)
        if index not in anchors or index in seen:
            raise ValueError('cumulative IRQ sample duplicate or outside its watchdog batch')
        seen.add(index)
        if tag == 'IRQ_TOTAL_GAP':
            gaps.append(dict(index=index, error=fields))
            continue
        begin, end, values = fields.split('|')
        begin, end = int(begin, 0), int(end, 0)
        words = values.split()
        names = IRQ_TOTALS_FIELDS[2] if len(words) == len(IRQ_TOTALS_FIELDS[2]) else IRQ_TOTALS
        if (len(words) != len(names) or not 0 <= begin <= MASK or not 0 <= end <= MASK or
                any(not re.fullmatch(r'0x[0-9a-fA-F]{1,8}', word) for word in words)):
            raise ValueError('invalid cumulative IRQ sample fields')
        counts = dict(zip(names, (int(word, 16) for word in words), strict=True))
        tick_span = elapsed(end, begin)
        if 'publish_rtc' in counts:
            age = elapsed(end, counts['publish_rtc'])
            identity_valid = bool(counts['sequence']) and (counts['sequence'] & 1) == 0 and age is not None
            counts['publish_age_ticks'] = age
        else:
            identity_valid = counts['sequence'] == (2 * (counts['completed'] + counts['errors']) & MASK)
        valid = (begin == anchors[index]['after'] and tick_span is not None and tick_span < 8192 and
                 counts['enabled'] == 1 and identity_valid and
                 counts['total_us'] == ((counts['gle_us'] + counts['timer1_us'] + counts['other_us']) & MASK))
        points.append(dict(index=index, read_end=end, read_ticks=tick_span, valid=valid, **counts))
    return dict(points=points, gaps=gaps, missing=sorted(anchors.keys()-seen),
                scope='registered kernel handler brackets, nested handlers charged once to the outer IRQ; excludes out-of-hook IRQ work')


def pinned_symbols(build, *, extra_sizes=None):
    elf = build / 'ws63-audio.elf'
    digest = hashlib.sha256(elf.read_bytes()).hexdigest()
    expected = json.loads((build / 'manifest.json').read_text())['files'][elf.name]['sha256']
    if digest != expected:
        raise ValueError('frozen ELF hash mismatch')
    sizes = PROGRESS if extra_sizes is None else {**PROGRESS, **extra_sizes}
    symbols = {}
    for line in subprocess.check_output(['llvm-nm', '-S', elf], text=True).splitlines():
        fields = line.split()
        if len(fields) != 4 or fields[3] not in sizes:
            continue
        address, size = (int(item, 16) for item in fields[:2])
        name = fields[3]
        if (name in symbols or size != sizes[name] or fields[2] not in ('b', 'B')
                or address % min(size, 4) or not 0xa00000 <= address < address + size <= 0xa85f00):
            raise ValueError(f'unverified watchdog diagnostic symbol {name}')
        symbols[name] = (address, size // 4)
    if symbols.keys() != sizes.keys():
        raise ValueError('missing watchdog diagnostic symbols')
    return digest, symbols


def sample_commands(symbols, samples, interval_ms, *, cpup_commands=()):
    if not 1 <= samples <= 400 or not 200 <= interval_ms <= 1000 or samples * interval_ms > 100000:
        raise ValueError('sample count, interval or total sleep outside the observation budget')
    names = dict(before=(RTC, 1), **REGISTERS, **{name: symbols[name] for name in PROGRESS}, after=(RTC, 1))
    commands = ['targets WS63.ap1', f'for {{set i 0}} {{$i<{samples}}} {{incr i}} {{', 'if {[catch {']
    for name, (address, words) in names.items():
        commands.append(f'set {name} [read_memory {address:#x} 32 {words}]')
    values = '|'.join(f'${name}' for name in names)
    commands.extend(('} sample_error]} {',
                     f'echo "{GAP}$i|[clock milliseconds]|$sample_error"',
                     '} else {',
                     f'echo "{PREFIX}$i|[clock milliseconds]|{values}"', *cpup_commands,
                     '}', f'sleep {interval_ms}', '}'))
    return commands


def elapsed(later, earlier):
    ticks = (later - earlier) & MASK
    return ticks if ticks < 1 << 31 else None


def read_observation(raw):
    samples, gaps = [], []
    indices = []
    for line in raw.splitlines():
        if line.startswith(GAP):
            index, utc, error = line[len(GAP):].split('|', maxsplit=2)
            indices.append(int(index))
            gaps.append(dict(index=int(index), utc_ms=int(utc), error=error))
        elif line.startswith(PREFIX):
            index, utc, *fields = line[len(PREFIX):].split('|')
            indices.append(int(index))
            if len(fields) != len(WORDS):
                raise ValueError('invalid watchdog sample fields')
            row = dict(index=int(index), utc_ms=int(utc))
            for (name, count), field in zip(WORDS.items(), fields, strict=True):
                words = field.split()
                if len(words) != count or any(not re.fullmatch(r'0x[0-9a-fA-F]{1,8}', word) for word in words):
                    raise ValueError(f'invalid {name} sample')
                values = [int(word, 16) for word in words]
                row[name] = values[0] if count == 1 else values
            row['read_window_ticks'] = elapsed(row['after'], row['before'])
            for name in ('idle_feed', 'host_enter', 'host_exit'):
                at, count = row[name]
                row[name + '_age_ticks'] = elapsed(row['after'], at) if count else None
            samples.append(row)
    if indices != list(range(len(indices))):
        raise ValueError('watchdog sample indices missing, duplicate or reversed')
    lines = raw.splitlines()
    rtc_backwards = [right['index'] for left, right in zip(samples, samples[1:])
                     if elapsed(right['before'], left['after']) is None]
    controls = sorted(set(row['control'] for row in samples))
    history_set = [right['index'] for left, right in zip(samples, samples[1:])
                   if not left['history'] & 1 and right['history'] & 1]
    return dict(samples=samples, gaps=gaps, controls=controls,
                rtc_backwards=rtc_backwards, history_wdt_rises=history_set,
                raw_nonzero=[row['index'] for row in samples if any(row['raw_masked'])],
                nmi_entries=[row['index'] for row in samples if row['evidence'][9]],
                cpu_running='CODE_BEGIN=running' in lines and 'CODE_END=running' in lines,
                readback_failed='READBACK_FAILED=1' in lines, full_acceptance=False)


def capture_plan(build, samples, interval_ms, *, cpup=False, scheduler=False, irq_totals=False, parent_map_rx=False,
                 parent_rx_batches=False, host_deadline=False):
    """Resolve the same ELF, symbols and batch used by a live observation."""
    cpup_reads = ()
    if scheduler and not cpup:
        raise ValueError('scheduler sampling requires CPUP and watchdog anchors')
    sizes = dict(cpup_progress.SYMBOL_SIZES) if cpup else {}
    if scheduler:
        sizes.update(cpup_progress.SCHEDULER_SYMBOL_SIZES)
    if irq_totals:
        version = json.loads((build/'manifest.json').read_text()).get('pcm_runtime_irq_totals_version')
        if type(version) is not int or version not in IRQ_TOTALS_FIELDS:
            raise ValueError('expected the built-in cumulative IRQ totals record')
        sizes['irq_runtime_progress'] = len(IRQ_TOTALS_FIELDS[version])*4
    if parent_map_rx:
        sizes[parent_map_rx_evidence.SYMBOL] = parent_map_rx_evidence.SLOTS * parent_map_rx_evidence.SLOT_BYTES
    if parent_rx_batches:
        sizes[parent_map_rx_evidence.BATCH_SYMBOL] = parent_map_rx_evidence.SLOTS * parent_map_rx_evidence.BATCH_BYTES
    digest, symbols = pinned_symbols(build, extra_sizes=sizes or None)
    if irq_totals:
        cpup_reads = irq_total_commands(*symbols['irq_runtime_progress'])
    if cpup:
        if digest not in cpup_progress.AUDITED_ELFS:
            raise ValueError('CPUP layout has not been audited for this ELF')
        if scheduler:
            if digest not in cpup_progress.AUDITED_SCHEDULER_ELFS:
                raise ValueError('scheduler layout has not been audited for this ELF')
            cpup_reads = [*cpup_reads, *cpup_progress.scheduler_commands(symbols)]
        cpup_reads = [*cpup_reads, *cpup_progress.read_commands(symbols)]
    if parent_map_rx:
        cpup_reads = [*cpup_reads, *parent_map_rx_evidence.read_commands(*symbols[parent_map_rx_evidence.SYMBOL])]
    if parent_rx_batches:
        cpup_reads = [*cpup_reads, *parent_map_rx_evidence.batch_read_commands(*symbols[parent_map_rx_evidence.BATCH_SYMBOL])]
    if host_deadline:
        address = host_deadline_evidence.counter_address(build)
        symbols['host_deadline_progress'] = (address, 3)
        cpup_reads = [*cpup_reads, *host_deadline_evidence.read_commands(address)]
    return digest, symbols, sample_commands(symbols, samples, interval_ms, cpup_commands=cpup_reads)


def capture(serial, build, out, samples, interval_ms, *, cpup=False, scheduler=False, irq_totals=False, parent_map_rx=False,
            parent_rx_batches=False, host_deadline=False):
    if serial not in AUDIO_PAIR or not out.is_relative_to(ROOT / 'artifacts'):
        raise ValueError('expected an authorized audio board and artifacts output')
    digest, symbols, reads = capture_plan(build, samples, interval_ms, cpup=cpup, scheduler=scheduler,
                                         irq_totals=irq_totals, parent_map_rx=parent_map_rx,
                                         parent_rx_batches=parent_rx_batches, host_deadline=host_deadline)
    out.mkdir()
    command = ap1_read_command(serial, {}, out, read_commands=reads)
    with (out / 'openocd.log').open('wb') as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=150)
    raw = (out / 'openocd.log').read_bytes()
    report = read_observation(raw.decode(errors='replace'))
    if cpup:
        report['cpup'] = cpup_progress.observations(raw.decode(errors='replace'), report['samples'])
    if scheduler:
        report['scheduler'] = cpup_progress.scheduler_observations(raw.decode(errors='replace'), report['samples'])
    if irq_totals:
        report['irq_totals'] = irq_total_observations(raw.decode(errors='replace'), report['samples'])
    if parent_map_rx:
        report['parent_map_rx'] = parent_map_rx_evidence.observations(raw.decode(errors='replace'), report)
    if parent_rx_batches:
        report['parent_rx_batches'] = parent_map_rx_evidence.batch_observations(raw.decode(errors='replace'), report)
    if host_deadline:
        report['host_deadline'] = host_deadline_evidence.observations(raw.decode(errors='replace'), report)
    count = len(report['samples']) + len(report['gaps'])
    report.update(serial=serial, elf_sha256=digest, symbols=symbols, command=command, exit=result.returncode,
                  raw_sha256=hashlib.sha256(raw).hexdigest(), scheduled_samples=samples, interval_ms=interval_ms,
                  complete=(count == samples and not result.returncode and not report['readback_failed']
                            and report['cpu_running']),
                  scope='read-only AP1; sequential MMIO/SRAM reads with local RTC brackets, not atomic or cross-board calibrated')
    (out / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial', choices=AUDIO_PAIR)
    parser.add_argument('build', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--samples', type=int, default=8)
    parser.add_argument('--interval-ms', type=int, default=250)
    parser.add_argument('--cpup', action='store_true', help='read completed LiteOS task intervals on an audited long-flow build')
    parser.add_argument('--scheduler', action='store_true', help='also sample ready priorities and task states with --cpup')
    parser.add_argument('--irq-totals', action='store_true', help='sample cumulative handler residency on a build with that record')
    parser.add_argument('--parent-map-rx', action='store_true', help='also read the pinned parent map RX journal when it changes')
    parser.add_argument('--parent-rx-batches', action='store_true', help='also read native ACB descriptor-batch totals when they change')
    parser.add_argument('--host-deadline', action='store_true', help='also read Host-only deadline deferral counters on an audited image')
    parser.add_argument('--check-build', action='store_true', help='verify the requested observation offline before hardware deployment')
    args = parser.parse_args()
    if args.check_build:
        try:
            digest, symbols, _ = capture_plan(args.build.resolve(), args.samples, args.interval_ms,
                                              cpup=args.cpup, scheduler=args.scheduler, irq_totals=args.irq_totals,
                                              parent_map_rx=args.parent_map_rx, parent_rx_batches=args.parent_rx_batches,
                                              host_deadline=args.host_deadline)
        except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as error:
            parser.exit(1, f'{error}\n')
        print(json.dumps(dict(elf_sha256=digest, symbols=symbols, cpup=args.cpup, scheduler=args.scheduler, irq_totals=args.irq_totals,
                              parent_map_rx=args.parent_map_rx, parent_rx_batches=args.parent_rx_batches,
                              host_deadline=args.host_deadline, hardware_access=False)))
        return 0
    report = capture(args.serial, args.build.resolve(), args.out.resolve(), args.samples, args.interval_ms,
                     cpup=args.cpup, scheduler=args.scheduler, irq_totals=args.irq_totals,
                     parent_map_rx=args.parent_map_rx, parent_rx_batches=args.parent_rx_batches,
                     host_deadline=args.host_deadline)
    return 0 if report['complete'] and not report['gaps'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
