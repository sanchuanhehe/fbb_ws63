#!/usr/bin/env python3
"""Accept only formal IOB task callbacks, independently checking wire CRC/sequence.
Diagnostic RX snapshots never contribute to these results.
"""
import argparse
import json
from pathlib import Path
import re
import zlib

ROOT = Path(__file__).resolve().parents[2]


def analyze(name):
    directory = ROOT / 'artifacts/ws63-iso' / name
    run = json.loads((directory / 'result.json').read_text())
    result = {'source': name, 'path': 'iob_rx_host task -> registered application callback',
              'acceptance_scope': 'application sequence/CRC delivery and lifecycle only; sync recovery requires separate evidence',
              'wide_control_only': not run.get('application_tracking', False), 'boards': {}, 'pass': False}
    if 'master_anchor' not in run:
        result['error'] = run.get('error', 'No shared session')
    else:
        for sn in ('23121301', '23121305'):
            candidate = directory / f'{sn}.candidate.txt'
            if not candidate.exists():
                result['error'] = run.get('error', f'Missing candidate log for {sn}')
                break
            raw = candidate.read_bytes()
            config = re.search(rb'APP_CONFIG packets=(\d+) delay_ms=(\d+) mode=(\d+)',raw)
            packets = int(config[1]) if config else 64
            if not 1 <= packets <= 255:
                raise ValueError('Invalid configured sequence count')
            role = int(sn == run['master'])  # peer role
            seen = set()
            bad, duplicates, reorder, last = 0, 0, 0, 0
            frames = []
            pattern = (rb'APP_RX generation=(\d+) length=(\d+) sequence=(\d+) valid=(\d+) irq=(\d+) '
                       rb'coarse=(\d+) fine=(\d+) crc=([0-9a-f]+) session=(\d+) role=(\d+)')
            for fields in re.findall(pattern, raw):
                generation, length, seq, valid, irq, coarse, fine = map(int, fields[:7])
                crc, session, peer_role = int(fields[7], 16), int(fields[8]), int(fields[9])
                packet = b'IOBA' + bytes([role, seq, 1, 0]) + run['master_anchor'].to_bytes(4, 'little')
                passed = (valid == 1 and irq == 0 and length == 16 and 1 <= seq <= packets and
                          session == run['master_anchor'] and peer_role == role and
                          crc == zlib.crc32(packet))
                if not passed:
                    bad += 1
                elif seq in seen:
                    duplicates += 1
                else:
                    reorder += int(seq < last)
                    last = max(seq, last)
                    seen.add(seq)
                frames.append(dict(sequence=seq, coarse=coarse, fine=fine, generation=generation,
                                   crc=f'{crc:08x}', valid=passed))
            queue = re.search(rb'APP_QUEUE detach=(-?\d+) accepted=(\d+) empty=(\d+) errors=(\d+) malformed=(\d+) overflow=(\d+) queued=(\d+) delivered=(\d+) irq=(\d+) used=(\d+) high=(\d+) attached=(\d+)', raw)
            q = dict(zip(('detach','accepted','empty','errors','malformed','overflow','queued','delivered','irq','used','high','attached'), map(int,queue.groups()))) if queue else {}
            released = bool(q and all(q[k] == 0 for k in ('detach','malformed','irq','used','attached')) and q['queued'] == q['delivered'] == len(frames) and q['accepted'] == q['queued'] + q['overflow'])
            pool = re.search(rb'IOB_POOL buffers_before=(\d+) after=(\d+) descriptors_before=(\d+) after=(\d+)', raw)
            pools = list(map(int, pool.groups())) if pool else []
            lifecycle = bool(b'IOB_CANDIDATE released=1 kind=0 ' in raw and b'END reset_required=0' in raw and released and pools and pools[0] == pools[1] and pools[2] == pools[3])
            sync = re.findall(rb'APP_SYNC [^\r\n]+', raw)
            sync_values = {}
            if sync:
                sync_values = {k.decode(): int(v) for k,v in re.findall(rb'(\w+)=(-?\d+)',sync[-1])}
            offset = re.search(rb'APP_CLKOFF adjustments=(\d+) coarse_shift=(-?\d+)',raw)
            clock_offset = {'adjustments':int(offset[1]),'coarse_shift':int(offset[2])} if offset else {}

            samples = [{k.decode():int(v) for k,v in re.findall(rb'(\w+)=(-?\d+)',line)}
                       for line in re.findall(rb'APP_SYNC_SAMPLE [^\r\n]+',raw)]
            inject = re.search(rb'APP_INJECT phase_us=1500 status=0 sequence=(\d+) clock=(\d+)',raw)
            result['boards'][sn] = dict(expected_packets=packets, sync_samples=samples,
                injected_sequence=int(inject[1]) if inject else None, sync=[line.decode() for line in sync], sync_values=sync_values, clock_offset=clock_offset, received=sorted(seen), missing=sorted(set(range(1,packets+1))-seen),
                duplicates=duplicates, reorder=reorder, invalid=bad, frames=frames, queue=q,
                pools=pools, lifecycle=lifecycle, diagnostics_disabled=b'APP_ATTACH status=0 diagnostics_payload_disabled=1' in raw,
                diagnostic_payloads_absent=b'IOB_RX_GOOD index=' not in raw)
        result['pass'] = len(result['boards']) == 2 and all(not b['missing'] and not b['duplicates'] and not b['reorder'] and not b['invalid'] and
                             b['lifecycle'] and b['queue']['overflow'] == 0 and b['diagnostics_disabled'] and b['diagnostic_payloads_absent']
                             for b in result['boards'].values())
    if run.get('application_tracking') and result['boards']:
        receiver = result['boards'].get(run['slave'], {})
        sync = receiver.get('sync_values', {})
        result['tracking_stayed_locked'] = bool(sync.get('state') == 2 and sync.get('updates',0) > 1 and
            sync.get('update_errors') == 0 and sync.get('losses') == 0)
        result['coarse_offset_correction_exercised'] = receiver.get('clock_offset',{}).get('adjustments',0) > 0
        result['recovery_verified'] = False
        if run.get('application_recovery') and len(result['boards']) == 2:
            # The fault moves the real RX window. Recovery must observe silence,
            # widen/recenter and receive new peer frames; no fabricated RX input.
            result['recovery_verified'] = bool(receiver.get('injected_sequence') == 80 and
                sync.get('losses',0) >= 1 and sync.get('reacquired',0) >= 1 and
                sync.get('max_gap',0) >= 32 and sync.get('state') == 2 and sync.get('window') == 500 and
                sync.get('update_errors') == 0 and any(s.get('reacquired',0) >= 1 and s.get('state') == 2 for s in receiver.get('sync_samples',[])) and
                all(b['lifecycle'] and b['diagnostics_disabled'] and b['diagnostic_payloads_absent'] and
                    b['invalid'] == b['duplicates'] == b['reorder'] == 0 and
                    len([seq for seq in b['received'] if seq > 160]) >= 64 for b in result['boards'].values()))
        if run.get('application_overflow') and len(result['boards']) == 2:
            result['overflow_reclamation_verified'] = all(b['lifecycle'] and b['queue']['overflow'] > 0 and
                b['queue']['high'] == 16 and b['invalid'] == b['duplicates'] == b['reorder'] == 0 and
                b['diagnostics_disabled'] and b['diagnostic_payloads_absent'] for b in result['boards'].values())
    result['full_sequence_coverage_pass'] = result['pass']
    result['scenario_pass'] = (result.get('recovery_verified',False) if run.get('application_recovery') else
                               result.get('overflow_reclamation_verified',False) if run.get('application_overflow') else result['pass'])
    (directory / 'application-observations.json').write_text(json.dumps(result, indent=2)+'\n')
    (directory / 'application-analyzer.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({k:v for k,v in result.items() if k != 'boards'},indent=2))
    for sn,b in result['boards'].items():
        print(sn, {k:v for k,v in b.items() if k not in ('frames','received','sync_samples')})
    if run.get('application_recovery'):
        return result.get('recovery_verified', False)
    if run.get('application_overflow'):
        return result.get('overflow_reclamation_verified', False)
    return result['pass']


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('names', nargs='+')
    args = parser.parse_args()
    outcomes = [analyze(name) for name in args.names]
    raise SystemExit(0 if all(outcomes) else 1)
