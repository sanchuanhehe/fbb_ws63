"""Decode retained LiteOS CPUP intervals using audited WS63 ELFs."""

import re


# The exact installed images have a 28 x 64-byte CPUP allocation, an
# 11-entry history ring, and a 16-byte per-core record without IRQ accounting.
AUDITED_SCHEDULER_ELFS = frozenset((
    '6e472efa06becd1ec4a4579d2204e2af917bd46a02bb3079541ad6b8bed7d97c',
    '97684037639876c272b0fa4bea2c3d126fc3bbaf10705ced505116746eb5eee5',
    'fe655cfc86cebee70be65986d8c3901bacc744af64a3a9e14782fa3d3efc1934',
    '3cf1f85618b5568bd7db09818f60d256cf26559fe2745a5c45f8869d75245059',
    'd0a8ace8543f3fc88850add275417b636f34ae4e882330e374a9fed173f7669c',
    'bd9cdc2b4fcc80b3a17d37abd5bee752df4c5397d88a5eb3e4c6dd443e3d9159',
    '1eccc8a24977db29d35d69adf81f3f242d29481345a2b0355d58bb71954eb70a',
    'c7f5e55a371e47de4d715dbd8d31b73fbe23d448a13385a819f54f54faff41cc',
))
AUDITED_ELFS = AUDITED_SCHEDULER_ELFS | frozenset((
    'd1c8739e912d57790b415e5d3fd0707b15c40f5233ae19d5e1d28461b6e83a24',
    '0597b053c8c96a6a80dc3d6f4c3ae41d5faab6c47ecfc469ae775ea80cbd1e5d',
    '247fc49e47aa82b4af8b356c019ec097726d0d7a7cd15ea632cabf3263464c97',
    '0afd5deb6643871139b7bccd573e5fb853a523db368edd8b3eb788e71f24877a',
    '047d3add7bc5597548e188d5e311458f755d181525ec60b6b94b01b015c162c1',
    '97b34c42b3db07e44fd28f167a4e944ff167d1fbaac54636086fd76b7208afc5',
))
SYMBOL_SIZES = dict(g_cpup=4, g_hisPos=2, g_cpuHistoryTime=88, g_coreCpup=16,
                    g_percpu=48, g_intCount=4, g_wdt_kick_callback=4)
SCHEDULER_SYMBOL_SIZES = dict(g_taskCBArray=29 * 108, g_osTaskCBArray=4,
                              g_priQueueBitmap=4, g_newTask=4, g_taskMaxNum=4)
TASKS = 28
RING = 11
# Recheck these task IDs against the same run's UART before attributing them.
RELAY_TASK = 11
HOST_TASK = 12
TASK_FLAGS = {1: 'unused', 2: 'suspended', 4: 'ready', 8: 'pending',
              16: 'running', 32: 'delayed', 64: 'timeout', 128: 'timed_pending'}


def scheduler_commands(symbols):
    """Observe selected TCB and ready priorities, with no target-side code."""
    def read(name, offset=0):
        return f'[read_memory {symbols[name][0]+offset:#x} 32 1]'

    array, selected, irq = read('g_osTaskCBArray'), read('g_newTask'), read('g_intCount')
    ready, idle = read('g_priQueueBitmap'), read('g_percpu', 28)
    return [
        'if {$i % 4 == 0} {',
        'if {[catch {',
        'set begin [read_memory 0x4000501c 32 1]',
        f'set array {array}',
        f'set max_tasks {read("g_taskMaxNum")}',
        f'set selected {selected}',
        f'set ready {ready}',
        f'set irq {irq}',
        f'set idle {idle}',
        f'if {{$array != {symbols["g_taskCBArray"][0]:#x} || $max_tasks != {TASKS}}} {{error "task table not initialized"}}',
        'set displacement [expr {$selected - $array}]',
        'if {$displacement < 0 || $displacement % 108 || $displacement / 108 >= $max_tasks} {error "selected TCB outside live task table"}',
        f'if {{$idle >= $max_tasks || $idle == {RELAY_TASK} || $idle == {HOST_TASK}}} {{error "invalid Idle task ID"}}',
        'set selected_id [expr {$displacement / 108}]',
        'if {[read_memory [expr {$selected + 20}] 32 1] != $selected_id} {error "selected task ID mismatch"}',
        'set states {}',
        f'foreach task [list $idle {RELAY_TASK} {HOST_TASK} $selected_id] {{',
        'lappend states [read_memory [expr {$array + 108*$task + 4}] 32 1]',
        '}',
        f'if {{{selected} != $selected || {ready} != $ready || {irq} != $irq || {idle} != $idle || {array} != $array}} {{error "scheduler state changed"}}',
        'set end [read_memory 0x4000501c 32 1]',
        '} scheduler_error]} {',
        'echo "SCHED_GAP $i|$scheduler_error"',
        '} else {',
        'echo "SCHED_POINT $i|$begin|$end|$idle|$selected_id|$ready|$irq|$states"',
        '}',
        '}',
    ]


def scheduler_observations(raw, watchdog_samples):
    """Keep selection, ready bitmap and IRQ nesting as bounded observations."""
    watchdog = {sample['index']: sample for sample in watchdog_samples}
    points, gaps, seen = [], [], set()
    for line in raw.splitlines():
        if not line.startswith(('SCHED_POINT ', 'SCHED_GAP ')):
            continue
        tag, fields = line.split(' ', maxsplit=1)
        index, fields = fields.split('|', maxsplit=1)
        index = int(index)
        if index not in watchdog or index in seen or index % 4:
            raise ValueError('scheduler sample missing, duplicate or out of scope')
        seen.add(index)
        if tag == 'SCHED_GAP':
            gaps.append(dict(index=index, error=fields))
            continue
        begin, end, idle, selected, ready, irq, states = fields.split('|')
        begin, end, idle, selected, ready, irq = (
            int(field, 0) for field in (begin, end, idle, selected, ready, irq))
        states = states.split()
        if (len(states) != 4 or any(not re.fullmatch(r'0x[0-9a-fA-F]{1,8}', word) for word in states)
                or not 0 <= selected < TASKS or not 0 <= idle < TASKS or idle in (RELAY_TASK, HOST_TASK)
                or any(not 0 <= value < 2**32 for value in (begin, end, ready, irq))):
            raise ValueError('invalid scheduler sample structure')
        words = [int(word, 16) for word in states]
        read_ticks = (end - begin) & 0xffffffff
        offset = (begin - watchdog[index]['after']) & 0xffffffff
        same_task_rows = [word for task, word in zip((idle, RELAY_TASK, HOST_TASK), words[:3], strict=True)
                          if task == selected]
        valid = (read_ticks < 8192 and offset + read_ticks < 8192
                 and all(word >> 16 < 32 for word in words)
                 and all(word == words[-1] for word in same_task_rows))
        decoded = [dict(status=word & 0xffff, priority=word >> 16,
                        flags=[name for bit, name in TASK_FLAGS.items() if word & bit]) for word in words]
        points.append(dict(index=index, read_ticks=read_ticks, watchdog_offset_ticks=offset,
                           selected_task=selected, idle_task=idle, irq_nesting=irq, ready_bitmap=ready,
                           highest_ready_priority=32-ready.bit_length() if ready else None,
                           states=dict(zip(('idle', 'relay', 'host', 'selected'), decoded, strict=True)), valid=valid))
    return dict(points=points, gaps=gaps,
                scope='sequential and bracketed task selection, ready priorities and nesting; no independent IRQ time')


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
