"""Reconcile the frozen stock BMIC scan window with 309's UART and retired AP1 state."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from read_record import public_information

BUILD = 'build-server-retired-output-node2-20261123-r1'
AIR = 'hi3372-peer-air-20261205-r1'
STOCK = 'hi3372-peer-profile-20261205'
COMMIT = 'f4cd0eaeccb016180056ef7ecea5e29dcb7172ce'
ELF = '0f034e47b735edc12bdee5472b025790121b16b88ad25ccedcec2eba9fe56d4b'
SIGNED = '91626ed16d9e0d8164df6d583a0399f0c1fbdcb981c78c5dc87ec3f9bd0afb75'
STOCK_BACKUP = 'aab3cb4e403647cfce854482d110534a2c6dfea3a47728d8bb31c66c60fa37a6'
DWARF = '417abf62b4593c9f2623d800e4384c0b3ee307e4949be441174eeb010c63949d'
READ_COMMANDS = 'cab9085e82b5db792b0bd79c27dc558fa1ce517497587594d87e389da3b85784'
SNAPSHOTS = 'e074b4fd14638ca30aa990d40367d1cb9bea01d706b00851fd14d726fe1674f3'
RECEIPT = 'dd6425a5560c45fb60e1383a020bca61c4306cdfbe4e59d07b2557c1c06209ee'
PLAN = '5e54d66d624acb2042047c06fadaf8a7f1788907f9f2db4a322e6df028810f36'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def retired(owner1, owner2, local1, local2):
    require(len(owner1) == len(owner2) == 128 and len(local1) == len(local2) == 168, 'AP1 sizes')
    changes = [i for i in range(128) if owner1[i] != owner2[i]]
    require(all(24 <= i < 32 for i in changes) and local1 == local2, 'unstable retired evidence')
    generation, revision = struct.unpack_from('<II', owner1)
    mode, phase, handle = owner1[8:11]
    require((generation, mode, phase, handle) == (1, 1, 5, 1) and not any(owner1[11:17]),
            'expected one QUIET announcement owner without pending work or fault')
    began, active, stop, stopped, removed, done = struct.unpack_from('<6Q', owner1, 32)
    require(0 < began <= active < stop <= stopped <= removed == done, 'owner event order')
    counters = dict(zip(('starts', 'stops', 'removes', 'enabled', 'disabled', 'terminated', 'removed',
                         'native_status'), struct.unpack_from('<8I', owner1, 96)))
    require(list(counters.values()) == [1, 1, 1, 1, 1, 0, 1, 0], 'announcement callback counters')
    ann, rsp = struct.unpack_from('<II', local1, 160)
    require(0 < ann <= 28 and 0 < rsp <= 130, 'publication lengths outside DWARF arrays')
    announce, response = local1[:ann], local1[28:28 + rsp]
    return dict(generation=generation, revision=revision, handle=handle, callback_counts=counters,
                active_to_stopped_local_us=stopped-active, changed_owner_offsets=changes,
                announcement=announce.hex(), response=response.hex(),
                public_information=public_information([announce, response]))


def audit(root):
    trial = root / AIR
    window = trial / 'stock-scan-window-r1'
    ap1 = window / 'retired-broadcast'
    rx = root / STOCK / 'stock/air-r1'
    plan_bytes = (trial / 'stock-scan-plan.json').read_bytes()
    require(digest(plan_bytes) == PLAN, 'frozen run plan')
    plan = json.loads(plan_bytes)
    identity = json.loads((ap1 / 'identity.json').read_bytes())
    build = root / BUILD
    build_commit = json.loads((build / 'manifest.json').read_bytes())['repository']['base_commit']
    require(build_commit == COMMIT and digest((build / 'ws63-audio.elf').read_bytes()) == ELF == identity['elf_sha256'],
            '309 build and ELF identity')
    signed = (build / 'ws63-audio-sign.bin').read_bytes()
    readback = (trial / 'readback309/application.bin').read_bytes()
    require(digest(signed) == SIGNED == identity['signed_sha256'] == plan['ws63_signed'] and
            readback == signed + b'\xff' * 256, '309 installed image')
    require(digest((ap1 / 'layout.txt').read_bytes()) == DWARF and
            identity['fields'] == dict(zip(('owner.generation', 'announce', 'response', 'announce_length',
                                             'response_length'), (0xa1f678, 0xa20be0, 0xa20bfc, 0xa20c80, 0xa20c84))),
            'AP1 address or DWARF layout mismatch')
    require(digest((ap1 / 'read.cfg').read_bytes()) == READ_COMMANDS and
            b'BOTH_RUNNING_AND_READ' in (ap1 / 'openocd.log').read_bytes(), 'incomplete or different AP1 read')
    snapshots = [(ap1 / name).read_bytes() for name in ('owner-1.bin', 'owner-2.bin', 'local-1.bin', 'local-2.bin')]
    require(digest(b''.join(snapshots)) == SNAPSHOTS, 'AP1 snapshot identity')
    advertisement = retired(*snapshots)
    require(advertisement['announcement'] == plan['expected_announce'] and
            advertisement['response'] == plan['expected_response'], 'published bytes differ from frozen plan')

    capture = json.loads((window / 'result.json').read_bytes())
    uart = (window / '23121309.uart.bin').read_bytes()
    marker = json.loads((window / 'announce-request.json').read_bytes())
    require(capture['serial'] == marker['serial'] == '23121309' and capture['image'] == SIGNED and
            capture['boot_count'] == 1 and uart[marker['uart_offset']:].startswith(b'[ACore] sle start announce in, adv_id:1'),
            '309 reset and live start marker')
    receipt_bytes = (rx / 'verdict.json').read_bytes()
    require(digest(receipt_bytes) == RECEIPT, 'stock trial receipt identity')
    receipt = json.loads(receipt_bytes)
    require(digest(uart) == capture['uart_sha256'] == receipt['ws63_309']['uart_sha256'], '309 UART identity')
    boot_uart = uart[capture['reset_boundary']['offset']:]
    events = re.findall(rb'^\[ACore\] sle adv cbk in, event:(\d+) status:(\d+)\r?$', boot_uart, re.M)
    require(events == [(str(i).encode(), b'0') for i in range(6)], '309 SDK announcement callbacks')
    for name, wanted in receipt['artifacts_sha256'].items():
        require(digest((rx / name).read_bytes()) == wanted, f'stock input mismatch: {name}')
    original = (root / STOCK / 'original-acpu/acpu-partition.bin').read_bytes()
    callback_code = (rx / 'callback-code.bin').read_bytes()
    require(digest(original) == STOCK_BACKUP and len(callback_code) == 92 and
            original[0x101baa:0x101baa+92] == callback_code, 'installed stock scan report handler')
    require(b'CALLS=0 MATCHED=0 STATUS=0 WHY= CLEANUP=0' in (rx / 'observe.log').read_bytes() and
            not list(rx.glob('public-*.bin')), 'inconsistent stock callback receipt')
    require(not (rx / 'scan-start.uart').read_bytes() and (rx / 'scan-stop.uart').read_bytes() == b'OK\r\n',
            'stock UART window')
    whitelist = (rx / 'before-whitelist.uart').read_bytes()
    peers = (rx / 'before-pair.uart').read_bytes()
    require(whitelist == (rx / 'after-whitelist.uart').read_bytes() == b'\r\n^Whitelist Addr List:\r\n\r\nOK\r\n' and
            peers == (rx / 'after-pair.uart').read_bytes() and b'No remote device found.' in peers,
            'stock pre/post peer or whitelist state')
    times = {e['name']: e['host_ns'] for e in json.loads((rx / 'events.json').read_bytes()) if e['kind'] == 'uart-request'}
    require(marker['receipt_monotonic_ns'] <= times['scan-start'] < times['scan-stop'], 'host marker order')
    return dict(build_commit=COMMIT, signed_sha256=SIGNED, stock_partition_sha256=STOCK_BACKUP,
                ws63_retired=advertisement, uart_sdk_events=[int(tag) for tag, _ in events],
                stock_scan_start_reply_bytes=0, stock_stop_window='one OK with unconfirmed attribution',
                stock_scan_enabled='unconfirmed', stock_callbacks=0, target_reports=0,
                stock_empty_whitelist_before_and_after=True, stock_connected_peer_before_and_after=False,
                host_request_window_us=(times['scan-stop']-times['scan-start']) / 1000,
                host_marker_to_request_us=(times['scan-start']-marker['receipt_monotonic_ns']) / 1000,
                rf_captures=0, pcm_source_seconds=0, cross_board_discovery='unconfirmed')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('artifacts', type=Path, help='WS63 audio artifacts directory containing the frozen trial')
    args = cli.parse_args()
    try:
        print(json.dumps(audit(args.artifacts), indent=2))
    except (OSError, KeyError, ValueError) as exc:
        cli.exit(2, f'invalid stock scan evidence: {exc}\n')
