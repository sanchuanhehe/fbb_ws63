"""Decode retained LiteOS CPUP intervals using audited WS63 ELFs."""

import re


# The exact installed images have a 28 x 64-byte CPUP allocation, an
# 11-entry history ring, and a 16-byte per-core record without IRQ accounting.
AUDITED_ELFS = frozenset((
    'd1c8739e912d57790b415e5d3fd0707b15c40f5233ae19d5e1d28461b6e83a24',
    '0597b053c8c96a6a80dc3d6f4c3ae41d5faab6c47ecfc469ae775ea80cbd1e5d',
    '247fc49e47aa82b4af8b356c019ec097726d0d7a7cd15ea632cabf3263464c97',
    '0afd5deb6643871139b7bccd573e5fb853a523db368edd8b3eb788e71f24877a',
    '047d3add7bc5597548e188d5e311458f755d181525ec60b6b94b01b015c162c1',
    '97b34c42b3db07e44fd28f167a4e944ff167d1fbaac54636086fd76b7208afc5',
))
SYMBOL_SIZES = dict(g_cpup=4, g_hisPos=2, g_cpuHistoryTime=88, g_coreCpup=16,
                    g_percpu=48, g_intCount=4, g_wdt_kick_callback=4)
TASKS = 28
RING = 11
# Recheck these task IDs against the same run's UART before attributing them.
RELAY_TASK = 11
HOST_TASK = 12


def read_commands(symbols):
    """Read three owner rows per four samples, bracketed by pointer and ring checks."""
    def address(name, offset=0):
        return f'{symbols[name][0]+offset:#x}'

    pointer, ring = address('g_cpup'), address('g_hisPos')
    return [
        'if {$i % 4 == 0} {',
        'if {[catch {',
        f'set ptr [read_memory {pointer} 32 1]',
        f'set pos [read_memory {ring} 16 1]',
        'if {$ptr < 0xa00000 || $ptr + 1792 > 0xa85f00 || $ptr % 4 || $pos >= 11} {error "CPUP not ready ptr=$ptr pos=$pos"}',
        # The producer advances g_hisPos before writing its newest slot, so
        # leave that slot alone and select two older completed snapshots.
        'set left [expr {($pos + 8) % 11}]',
        'set right [expr {($pos + 9) % 11}]',
        f'set left_cycles [read_memory [expr {{{address("g_cpuHistoryTime")} + 8*$left}}] 32 2]',
        f'set right_cycles [read_memory [expr {{{address("g_cpuHistoryTime")} + 8*$right}}] 32 2]',
        f'set current [read_memory {address("g_coreCpup")} 32 1]',
        f'set idle [read_memory {address("g_percpu",28)} 32 1]',
        f'set irq [read_memory {address("g_intCount")} 32 1]',
        f'set override [read_memory {address("g_wdt_kick_callback")} 32 1]',
        f'if {{$idle >= 28 || $idle == {RELAY_TASK} || $idle == {HOST_TASK}}} {{error "invalid Idle task ID"}}',
        'set first [expr {[lindex $left_cycles 0] | ([lindex $left_cycles 1] << 32)}]',
        'set last [expr {[lindex $right_cycles 0] | ([lindex $right_cycles 1] << 32)}]',
        'set points {}',
        f'foreach task [list $idle {RELAY_TASK} {HOST_TASK}] {{',
        'set hist [expr {$ptr + 64*$task + 16}]',
        'lappend points [read_memory [expr {$hist + 4*$left}] 32 1] [read_memory [expr {$hist + 4*$right}] 32 1]',
        '}',
        f'if {{[read_memory {ring} 16 1] != $pos || [read_memory {pointer} 32 1] != $ptr}} {{error "CPUP snapshot changed"}}',
        'set cpup_end [read_memory 0x4000501c 32 1]',
        '} cpup_error]} {',
        'echo "CPUP_GAP $i|$cpup_error"',
        '} else {',
        'echo "CPUP_POINT $i|$after|$cpup_end|$pos|$first|$last|$current|$idle|$irq|$override|$points"',
        '}',
        '}',
    ]


def observations(raw, watchdog_samples):
    """Keep mixed or unfilled intervals as observations with no CPU attribution."""
    samples = {row['index']: row for row in watchdog_samples}
    used = set()
    intervals, gaps = [], []
    for line in raw.splitlines():
        if line.startswith('CPUP_GAP '):
            index, error = line.removeprefix('CPUP_GAP ').split('|', maxsplit=1)
            gaps.append(dict(index=int(index), error=error))
        if not line.startswith('CPUP_POINT '):
            continue
        index, start, end, slot, first, last, current, idle, irq, override, words = line.removeprefix('CPUP_POINT ').split('|')
        index, start, end, slot, first, last, current, idle, irq, override = (
            int(field, 0) for field in (index, start, end, slot, first, last, current, idle, irq, override))
        fields = words.split()
        if (index in used or index not in samples or index % 4 or not 0 <= slot < RING or
                len(fields) != 6 or any(not re.fullmatch(r'0x[0-9a-fA-F]{1,8}', word) for word in fields)):
            raise ValueError('invalid CPUP sample structure')
        used.add(index)
        row = samples[index]
        deltas = [((int(b, 16) - int(a, 16)) & 0xffffffff) for a, b in zip(fields[::2], fields[1::2])]
        span = last - first
        read_ticks = (end - start) & 0xffffffff
        valid = (start == row['after'] and read_ticks < 8192 and 0 < first < last < (1 << 63) and
                 0 < span < 2**32 and 0 <= idle < TASKS and idle not in (RELAY_TASK, HOST_TASK) and
                 max(deltas) <= span)
        task_cycles = dict(zip((idle, RELAY_TASK, HOST_TASK), deltas, strict=True)) if valid else None
        intervals.append(dict(index=index, cycle_start=first, cycle_end=last, read_ticks=read_ticks,
                              current_task=current, idle_task=idle, irq_nesting=irq, idle_override=override,
                              history=row['history'], idle_age_ticks=row['idle_feed_age_ticks'],
                              watchdog_pending=bool(row['raw_masked'][0] & 1),
                              task_cycles=task_cycles, valid=valid))
    return dict(intervals=intervals, gaps=gaps,
                scope='completed LiteOS CPUP intervals; IRQ time belongs to the current task, not independent CPU attribution')
