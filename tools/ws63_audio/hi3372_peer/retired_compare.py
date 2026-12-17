#!/usr/bin/env python3
"""One retired, synthetic T comparison. Default mode never opens a UART.

Use only after the fixed dual observation, its retirement and its seal.
The SDK echoes argument data. Never use the ordinary UART logger here.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import coupler_ft1_receipt as selector
import coupler_rf
import tx_retire_track
from tx_retire_relation import active_uart

BASE = coupler_rf.ROOT/'artifacts/ws63-audio'
TRIAL = BASE/'hi3372-media-receipt-20261217'
RESULT = BASE/'hi3372-media-receipt-result-20261217'
PLAN = 'e980801043e8b650675c870ae0d3cd36c3d18c0357e2cc43ea1b57ccba6f6e1e'
MAPPING = 'db3e47d2e7bd318d20bfe777050b67c508d05923639d798992777adf490d10fc'
PORTS = coupler_rf.ROOT/'tools/ws63_audio/configs/devices-coupler-rf.json'
BOARD = '23121309'
KAT = b'[AUDIOCTRL] RF_KAT version=1 status=3855 passed=1 scope=public-Annex-F-AES irq=0'
STATS = re.compile(rb'\[AUDIOCTRL\] RF_RECEIPTS version=1 used=(\d{1,10}) eligible=(\d{1,2}) '
                   rb'checked=(\d{1,10}) selected=(\d{1,10}) unchanged=(\d{1,10}) over2ms=(\d{1,2}) '
                   rb'error=0 ready=1 irq=0')
REPLY = re.compile(rb'\[AUDIOCTRL\] RF_COMPARE version=1 parsed=1 unique=([01]) full=([01]) ticket=(\d{1,2}) '
                   rb'event=(\d{1,5}) pd=(\d{1,5}) f=(\d{1,5}) unchanged=([01]) selected=([01]) '
                   rb'scope=local-T-only irq=0')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def terminal(raw):
    lines = raw.splitlines()
    captured = [s for s in lines if b' RF_RECEIPTS ' in s]
    cleared = [s for s in lines if s.startswith(b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=1 ')
               and s.endswith(b' cleared=1 scope=private-copy-only irq=0')]
    require(len(captured) == len(cleared) == lines.count(KAT) == 1 and b'RF_COMPARE' not in raw and
            lines.index(KAT) < lines.index(cleared[0]) < lines.index(captured[0]), 'T ownership')
    m = STATS.fullmatch(captured[0])
    require(m, 'no ready comparison')
    used, n, checked, selected, stable, slow = map(int, m.groups())
    require(0 < used <= checked < 2**32 and 0 < n == used.bit_count() and
            not (used & ~checked or (stable | selected) & ~used) and slow <= n, 'T witness bitmap')
    count = re.findall(rb'(?m)^\[AUDIOPCM\] TX_RETIRE_TRACK version=1 parent=1 source=1 epoch=1 handle=1 '
                       rb'count=(\d{1,3}) ', raw)
    require(len(count) == 1, 'T transmit ledger')
    rows = tx_retire_track.decode(raw, dict(parent=1, source=1, epoch=1, handle=1), int(count[0]))
    require(checked.bit_length() <= len(rows), 'witness without retirement')
    # Generation, accepted/retired identity, header alignment, on-air
    # counter convention and PD length. Clock expiry is a separate test.
    for row in rows[:32]:
        bit = 1 << (row['ticket']-1)
        if used & bit:
            require(row['flags'] & 0x73 == 0x73, 'missing native witness')
        if selected & bit:
            require(row['flags'] & 4 and row['head'] == row['pd'], 'unstable selection')
    return dict(used=used, eligible=n, checked=checked, selected=selected, unchanged=stable, over2ms=slow), rows


def reconcile(reply, public, stats, rows):
    # No command, echo or UART data in either failure text or output.
    lines = [x for x in reply.splitlines() if x]
    events = [x for x in lines if b'RF_COMPARE' in x]
    require(len(events) == 1 and lines[-1:] == [b'OK'] and lines.count(b'OK') == 1 and
            b'ERROR' not in reply, 'incomplete reply')
    m = REPLY.fullmatch(events[0])
    require(m, 'reply schema')
    unique, full, ticket, event, pd, offset, unchanged, selected = map(int, m.groups())
    out = dict(device_replied=True, unique_body=bool(unique), full_equal=None, conditional_tx_match=False,
               receiver_expected=None, status_8010=None, pcm_delivery=None)
    if not unique:
        require(not any((full,ticket,event,pd,offset,unchanged,selected)), 'unexpected identity')
        return out
    require(1 <= ticket <= min(32,len(rows)), 'unknown ticket')
    row, bit = rows[ticket-1], 1 << (ticket-1)
    require((ticket,event,pd) == (row['ticket'],row['event'],row['pd']) and
            offset and offset <= 0xffff and offset % 4 == 0 and stats['used'] & bit and
            bool(stats['selected'] & bit) == bool(selected) and bool(stats['unchanged'] & bit) == bool(unchanged)
            and (not selected or row['pd']==row['head']), 'retirement conflict')
    agrees = public['conditional_role'] == 'T' and public['conditional_event'] == event
    out.update(full_equal=bool(full), ticket=ticket, event=event, pd=pd, offset=offset, p0=offset-2,
               unchanged=bool(unchanged), selected=bool(selected), timing_model_agrees=agrees,
               conditional_tx_match=bool(agrees and full and selected and unchanged))
    return out


def request(digests):
    require(len(digests)==2 and all(type(value) is bytes and len(value)==32 for value in digests),
            'wrong input size')
    # The text parser preserves case and does not strip quotation marks.
    return b'AT+PCMRF=' + b''.join(value.hex().encode('ascii') for value in digests) + b'\r'


def once(path, record):
    with path.open('x',encoding='utf8') as fp:
        json.dump(record,fp,sort_keys=True,indent=2,allow_nan=False)
        fp.write('\n')
        fp.flush()
        os.fsync(fp.fileno())


def compare_device(public, digests, stats, rows, evidence):
    import serial
    require(selector.regular(PORTS) and hashlib.sha256(PORTS.read_bytes()).hexdigest()==MAPPING, 'UART map')
    node = coupler_rf.mapping()[BOARD]['uart']
    require(Path(node).is_char_device() and Path(node).resolve().name.startswith('ttyUSB'), 'UART missing')
    require(subprocess.run(['fuser', '-s', node], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=3).returncode == 1, 'UART busy')
    require(0 < time.time()-(TRIAL/'observe/result.json').stat().st_mtime < 1500,'stale boot')
    once(RESULT/'comparison-armed.json',evidence)
    port = serial.Serial(port=None, baudrate=115200, exclusive=True, timeout=.08, write_timeout=1)
    port.dtr = port.rts = False
    port.port = node
    with port:
        require(not port.read(256),'unquiet UART')
        cmd = request(digests)
        require(port.write(cmd) == len(cmd), 'incomplete submission')
        end = time.monotonic()+4
        reply = bytearray()
        while time.monotonic()<end and len(reply)<2048:
            reply += port.read(min(256,2048-len(reply)))
            if reply.endswith(b'OK\r\n') or b'ERROR\r\n' in reply:
                break
        return reconcile(bytes(reply),public,stats,rows)


def capture_inputs(seal):
    root = TRIAL/'passive-transition'
    return selector.Input(TRIAL,seal,PLAN,None,None,
                          root/'transition.rx1.iq16',root/'transition.rx2.iq16')


def run(seal,compare):
    source = capture_inputs(seal)
    archive = selector.Sealed(source)
    plan = selector.plan_gate(archive)
    require(plan.get('vendor_receipt_version')==1 and
            hashlib.sha256(selector.regular(selector.__file__).read_bytes()).hexdigest()==plan.get('rf_selection_sha256'),
            'different selector')
    raw = active_uart(archive.file('observe/23121309.uart.bin').read_bytes(),
                      archive.row('observe/result.json'),archive.row('observe/announce-request.json'))
    stats, rows = terminal(raw)
    public, digests = selector.review_and_hashes(source)
    evidence = dict(public=public,owner=stats,seal=seal,plan=PLAN,serial=BOARD)
    if not compare:
        return evidence
    require(RESULT.is_dir() and RESULT.resolve()==RESULT and not (RESULT/'comparison.json').exists(),'wrong result path')
    verdict = compare_device(public,digests,stats,rows,evidence)
    once(RESULT/'comparison.json',verdict)
    return verdict


def main():
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('seal', help='operator SHA256 pin for the closed observation manifest')
    parser.add_argument('--compare-once',action='store_true',help='consume the retired witness on 309, no reset')
    args=parser.parse_args()
    try:
        result=run(args.seal,args.compare_once)
    except Exception as failure:
        # Exceptions can contain raw bytes (including a command echo).
        print('No closed comparison. Do not resend.', type(failure).__name__, file=sys.stderr)
        return 2
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
