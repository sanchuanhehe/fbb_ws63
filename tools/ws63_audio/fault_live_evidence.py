#!/usr/bin/env python3
"""Offline task-fault SRAM snapshot review; no device or media acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
from secure_pcm_evidence import _row
from wake_budget_evidence import rows


SCOPE = 'fault-task-before-native-cleanup-after-public-RX-clear'


def observation(data):
    records = {}
    fields = {
        'SCOPE': 'version parent session node seen stream core event op state result channel rx host before_us after_us irq',
        'CHANNEL': 'parent stream native rx_epoch ready busy working receiving transmitting closed map_pending lost queued inflight streaming associated seen pushed failed stopped stale invalid irq',
        'RX': 'parent stream generation epoch cookie task handle acb fault active paused held stop stopping dead parent_dead polling head tail used high points irq',
        'RX_TOTAL': 'parent stream descriptors errors copied delivered full stale blocked retired cancelled borrowed saturated irq',
        'TX': 'parent stream submitted programmed returned collected cancelled expired free queued inflight done txpd buffers paused irq',
        'HOST': 'parent stream captured_us enq_begin_us enq_end_us enter_us previous_exit_us post previous_post running pending dirty stage stage_post stage_begin_us marks errors history_used history_errors irq',
    }
    for tag, required in fields.items():
        records[tag] = _row(data, 'FAULT_LIVE_' + tag, required, 'PCM')
    s, c, r, total, tx, host = (records[k] for k in fields)
    parse_error = None
    try:
        fifo = rows(data, 'FAULT_LIVE_FIFO', 'parent stream row slot generation epoch handle bytes event group raw_status metadata base enq_before_us enq_after_us deq_us irq')
        history = rows(data, 'FAULT_LIVE_HOST_POINT', 'parent stream row post at_us stage mark irq')
    except ValueError as error:
        fifo, history, parse_error = [], [], str(error)
    records.update(FIFO=fifo, HOST_POINT=history)
    all_rows = [v for v in records.values() if isinstance(v, dict)] + fifo + history
    checks = {'single_complete_rows': all(v is not None for v in (s, c, r, total, tx, host)) and parse_error is None}
    checks['explicit_fault_boundary'] = bool(s and s['version'] == s['seen'] == 1 and s['node'] in (1, 2) and
        s.get('scope') == SCOPE and s['event'] == 3 and s['state'] == 7 and s['result'] < 0 and s['channel'] == s['rx'] == s['host'] == 0 and
        0 < s['parent'] < 2**32 and 0 < s['stream'] < 2**32 and s['stream'] == s['core'] and
        0 < s['before_us'] <= s['after_us'] < 2**64)
    checks['one_owned_task_scope'] = bool(s and all(v['irq'] == 0 and v['parent'] == s['parent'] and
        (v is s or v['stream'] == s['stream']) for v in all_rows))
    checks['bounded_ring_shape'] = bool(r and 0 <= r['used'] <= r['high'] <= 12 and
        0 <= r['head'] < 12 and 0 <= r['tail'] < 12 and r['head'] == (r['tail'] + r['used']) % 12 and
        r['points'] == min(r['used'], 3) == len(fifo))
    slots = ([r['tail']] if r and r['used'] else [])
    if r and r['used'] > 1: slots.append((r['tail'] + 1) % 12)
    if r and r['used'] > 2: slots.append((r['tail'] + r['used'] - 1) % 12)
    checks['fifo_positions_and_metadata'] = bool(r and [p['slot'] for p in fifo] == slots and
        [p['row'] for p in fifo] == list(range(len(fifo))) and all(0 < p['generation'] < 2**32 and
        0 < p['epoch'] < 2**32 and 0 <= p['handle'] < 65535 and 0 < p['bytes'] <= 640 and
        p['metadata'] in (0, 1) and 0 <= p['raw_status'] < 65536 and
        0 < p['enq_before_us'] <= p['enq_after_us'] <= s['after_us'] and
        (p['deq_us'] == 0 or (r['held'] == 1 and p['slot'] == r['tail'] and
         p['enq_after_us'] <= p['deq_us'] <= s['after_us'])) for p in fifo) if s else False)
    checks['live_binding_scope'] = bool(s and c and r and r['generation'] == s['parent'] and
        0 < r['epoch'] == c['rx_epoch'] < 2**32 and 0 < c['native'] < 2**32)
    checks['host_history_bounded'] = bool(host and s and 0 < host['captured_us'] <= s['after_us'] and
        0 <= host['history_used'] <= 32 and len(history) == host['history_used'] and
        [p['row'] for p in history] == list(range(len(history))) and
        all(p['post'] == host['stage_post'] and 0 < p['at_us'] <= host['captured_us'] for p in history) and
        [p['at_us'] for p in history] == sorted(p['at_us'] for p in history))
    # Lifetime totals may include older streams. Do not subtract them as if per-generation.
    checks['no_counter_saturation'] = bool(total and total['saturated'] == 0)
    retired = _row(data, 'PARENT_AUTH_RETIRED', 'generation fault notification_error irq', 'CTRL')
    checks['retired_only_output_evidence'] = bool(s and retired and retired['generation'] == s['parent'] and
        retired['notification_error'] == retired['irq'] == 0 and
        0 <= data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ') < data.find(b'[AUDIOPCM] FAULT_LIVE_SCOPE '))
    return dict(version=1, scope=SCOPE, checks=checks, records=records, parse_error=parse_error,
        snapshot_complete=all(v for k, v in checks.items() if k != 'retired_only_output_evidence'),
        observation_pass=all(checks.values()), full_acceptance=False, root_cause_proven=False,
        air_delivery_proven=False, automatic_recovery_proven=False,
        capture_wall_us=s['after_us']-s['before_us'] if s and s['after_us'] >= s['before_us'] else None)


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('uart', type=Path); p.add_argument('output', type=Path)
    a = p.parse_args(); data = a.uart.read_bytes(); result = observation(data)
    result.update(input=str(a.uart.resolve()), sha256=hashlib.sha256(data).hexdigest())
    with a.output.open('x') as out: json.dump(result, out, indent=2); out.write('\n')
    return 0 if result['observation_pass'] else 1


if __name__ == '__main__': raise SystemExit(main())
