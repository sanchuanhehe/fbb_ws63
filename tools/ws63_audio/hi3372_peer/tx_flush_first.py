"""Offline --vendor-flush-first v1 join. A clock sample never proves a native queue visit."""
import re

import tx_retire_track as retire
from map_replay import require

MARK = b'TX_FLUSH_FIRST_'
BLOCK = re.compile(rb'\[AUDIOPCM\] TX_FLUSH_FIRST_BLOCK offset=(0|[1-9][0-9]{0,2}) '
                   rb'data=([0-9a-f]{4,128})\r?\n')
UNKNOWN = ('unobserved', 'invalid', 'event_out_of_range', 'ticks_out_of_range')


def decode_first(raw, tx):
    """Join the same sealed UART and already reconciled {scope, rows} without changing either."""
    require(isinstance(raw, bytes) and isinstance(tx, dict), 'first flush inputs')
    scope, rows = tx.get('scope'), tx.get('rows')
    require(isinstance(scope, dict) and set(scope) == {'parent', 'source', 'epoch', 'handle'}
            and all(type(v) is int and (0 <= v < 2**16 if k == 'handle' else 0 < v < 2**32)
                    for k, v in scope.items()) and isinstance(rows, list), 'first flush identity')
    n = len(rows)
    original = retire.decode(raw, scope, n)
    for i, (r, x) in enumerate(zip(original, rows, strict=True)):
        require(isinstance(x, dict) and r['flags'] == 255 and r['event'] == original[0]['event'] + i
                and all(type(x.get(k)) is type(v) and x[k] == v for k, v in r.items()),
                'first flush retirement mismatch')

    # The retirement outlet emits this separate stream after all original 12-word blocks.
    meta = dict(version=1, parent=scope['parent'], source=scope['source'], epoch=scope['epoch'],
                handle=scope['handle'], count=n, capacity=300, overflow=0, words=1,
                head_hit='unknown', irq=0)
    header = b'[AUDIOPCM] TX_FLUSH_FIRST_SCOPE ' + ' '.join(f'{k}={v}' for k,v in meta.items()).encode()
    lines = [line for line in raw.splitlines(keepends=True) if MARK in line]
    require(len(lines) == raw.count(MARK) == 1 + (n+31)//32
            and raw.find(MARK) > raw.rfind(retire.MARK)
            and lines[0] in (header+b'\n', header+b'\r\n'), 'first flush scope or order')
    words = []
    for line in lines[1:]:
        block = BLOCK.fullmatch(line)
        require(block and int(block[1]) == len(words)
                and len(block[2]) == 4*min(32, n-len(words)), 'first flush block or extent')
        words.extend(int(block[2][i:i+4], 16) for i in range(0, len(block[2]), 4))

    counts = dict.fromkeys((*UNKNOWN, 'observed'), 0)
    by_ticket = {}
    previous = None
    for r, w in zip(original, words, strict=True):
        # Code 4 requires incomplete original flags, which already fail reconciliation.
        require(w < len(UNKNOWN) or w & 0x8000, 'first flush reserved or incompatible word')
        status = 'observed' if w & 0x8000 else UNKNOWN[w]
        age = event = tick = delta = elapsed = None
        if status == 'observed':
            age = (w >> 14) & 1
            event = r['event'] + age
            delta = (w & 0x3fff) - 8192
            tick = (r['deadline'] + delta) & retire.MASK
            elapsed = retire.relative_tick(r['adjusted'], tick)
            require(event <= r['retire_event'] and elapsed >= 0, 'first flush after retirement')
            require(previous is None or retire.relative_tick(tick, previous) >= 0,
                    'first flush ticket clock order')
            previous = tick
        counts[status] += 1
        by_ticket[r['ticket']] = dict(ticket=r['ticket'], event=r['event'], retire_event=r['retire_event'],
            word=w, status=status, first_event=event, first_event_delta=age, first_adjusted=tick,
            first_minus_deadline_ticks=delta, first_to_retire_ticks=elapsed)
    return dict(status='observed' if counts['observed'] == n else 'partial',
                scope=meta, counts=counts, by_ticket=by_ticket)
