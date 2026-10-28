#!/usr/bin/env python3
"""Separate discovery and ACB lifecycle resource observations, without IOB."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import time
from hardware_session import Session, ROOT
from provenance import repository_state
from make_repair_probe import RESOURCE_FIRMWARE, CONFIG_FIRMWARE

FIELDS = {'clock_us', 'connected', 'buffers', 'txpd', 'seds', 'events', 'heap_status',
          'heap_used', 'heap_free', 'heap_nodes', 'rx_used', 'rx_queued', 'rx_delivered', 'rx_released'}


def parse_snapshot(raw):
    lines = re.findall(rb'\[AUDIT\] RESOURCE ([^\r\n]+)', raw)
    if len(lines) != 1: raise ValueError('exactly one fresh resource snapshot required')
    values = {key.decode(): int(value) for key, value in re.findall(rb'(\w+)=(\d+)', lines[0])}
    if set(values) != FIELDS or values['heap_status'] != 0: raise ValueError('invalid snapshot/heap status')
    return values


def main():
    p = argparse.ArgumentParser()
    p.add_argument('name'); p.add_argument('--rounds', type=int, default=10)
    p.add_argument('--firmware', choices=(RESOURCE_FIRMWARE,CONFIG_FIRMWARE),default=RESOURCE_FIRMWARE,
                   help='expected resource-enabled diagnostic variant; does not flash')
    p.add_argument('--settle', type=float, default=3.0, help='seconds after each ACB closure')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--release-announcement-only', action='store_true',
                   help='delete retained announce handle 1 via SDK AT, without discovery or connections')
    mode.add_argument('--observe-only', action='store_true', help='two idle observations, no radio state changes')
    a = p.parse_args()
    if Path(a.name).name != a.name or a.name in ('.', '..'): p.error('new directory name required')
    if not 1 <= a.rounds <= 100 or not 0 <= a.settle <= 30: p.error('rounds1..100, settle0..30')
    out = ROOT / 'artifacts/ws63-audio' / a.name; out.mkdir(parents=True, exist_ok=False)
    for name in ('resource_campaign.py', 'hardware_session.py', 'provenance.py', 'make_repair_probe.py'):
        shutil.copy2(Path(__file__).with_name(name), out / name)
    result = {'scope': 'ordinary SLE discovery and ACB only; no IOB/PCM acceptance',
              'repository': repository_state(), 'expected_firmware': a.firmware, 'requested_rounds': a.rounds, 'settle_s': a.settle,
              'mode': 'observe' if a.observe_only else ('release-announcement' if a.release_announcement_only else 'acb'),
              'snapshots': [], 'connections': [], 'completed': False}
    try:
        with Session(out) as session:
            serials = sorted(session.mapping)

            def snapshot(stage):
                sample = {'stage': stage, 'seconds': time.monotonic() - session.started, 'boards': {}}
                for sn in serials:
                    raw = session.command(sn, 'ISOSTAT', 1)
                    if f'fedora-{a.firmware}-'.encode() not in raw or b'ready=1 enable_status=0x0' not in raw:
                        raise RuntimeError(f'{sn}: require ready {a.firmware} firmware')
                    sample['boards'][sn] = parse_snapshot(raw)
                result['snapshots'].append(sample)
                print(stage, {sn: {k: b[k] for k in ('txpd', 'buffers', 'seds', 'events', 'heap_used')}
                              for sn, b in sample['boards'].items()}, flush=True)
                return sample['boards']

            snapshot('initial')
            if a.observe_only:
                result['requested_rounds'] = 0
                session.collect(10); snapshot('final-idle-10s')
                result['completed'] = True
                return 0
            if a.release_announcement_only:
                if any(b['connected'] for b in result['snapshots'][-1]['boards'].values()):
                    raise RuntimeError('announcement release requires both ACBs already closed')
                result['requested_rounds'] = 0
                for sn in serials:
                    session.at_command(sn, 'SLERMVADV=1')
                    snapshot('remove-accepted-' + sn)
                session.collect(a.settle); snapshot('remove-settled')
                session.collect(10); snapshot('final-idle-10s')
                result['completed'] = True
                return 0
            for i, sn in enumerate(serials, 1):
                if b'set_addr=0x0' not in session.command(sn, f'ISONODE{i}', 8+i):
                    raise RuntimeError(f'{sn}: node address failed')
            snapshot('addresses')
            for scanner, advertiser in (serials, serials[::-1]):
                offset = session.send(scanner, 'ISOSCAN'); session.collect(0.5)
                advert = session.command(advertiser, 'ISOBASE', 2)
                scan = session.done(scanner, 6, offset)
                if b'match=1' not in scan or b'BASELINE stop_request=0x0' not in advert:
                    raise RuntimeError('ordinary discovery failed')
                snapshot('discovery-' + scanner)
            for index in range(a.rounds):
                before = snapshot(f'acb-{index}-before')
                if any(b['txpd'] < 4 or b['connected'] for b in before.values()):
                    session.collect(10); snapshot(f'acb-{index}-guard-idle-10s')
                    raise RuntimeError('insufficient free TXPD or still connected; preserving state')
                client, server = serials if index % 2 == 0 else serials[::-1]
                offset = session.send(server, 'ISOLISTEN'); session.collect(0.5)
                cr = session.command(client, 'ISOCONNECT', 8)
                sr = session.done(server, 7, offset)
                for sn, raw in ((client, cr), (server, sr)):
                    links = re.findall(rb'LINK connected=(\d+) id=\d+ up=(\d+) down=(\d+) reason=(0x[0-9a-f]+)', raw)
                    if not any(v[0] == b'1' for v in links) or not links or links[-1][0] != b'0':
                        raise RuntimeError(f'{sn}: no established-and-closed ACB in round {index}')
                result['connections'].append({'round': index, 'client': client, 'server': server})
                snapshot(f'acb-{index}-closed')
                session.collect(a.settle); snapshot(f'acb-{index}-settled')
            session.collect(10); snapshot('final-idle-10s')
            result['completed'] = True
    except Exception as error:
        result['error'] = repr(error); print(result['error'], flush=True)
    finally:
        result['raw_sha256'] = {q.name: hashlib.sha256(q.read_bytes()).hexdigest() for q in out.glob('*.uart.bin')}
        (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    # Completion only means requested operations finished, not leak freedom.
    return 0 if result['completed'] else 1


if __name__ == '__main__': raise SystemExit(main())
