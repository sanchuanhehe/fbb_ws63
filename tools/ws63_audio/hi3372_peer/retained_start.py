#!/usr/bin/env python3
"""Read-only replay of the PARKED 309 START failure. Never executes the dump plan."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from observe_309 import verified_announcer
from observe_3372 import native_open_record
from media_evidence import methods
from retained_install import retained
from secure_pcm_evidence import _row

# One frozen round. These addresses and signed one-byte enums are ELF-specific.
ELF = 'd6b66e81def449dbb4ce4e95ee0f1a13ea1a61765ba2209dd8a4b768c2254b81'
WINDOW_MANIFEST = '069cc86aee6092ecbef033acce3b62d4c8228ad81b44c246bc3e66f8d7419d55'
OPERANDS = '611db4894d6296067c2fdb591fa8088c05f72179cd5007626106c45d975af1ef'
RECEIPTS = {
    'command.json': 'c548b0f6e755f2f758e405113a4040c5aeea5e523a76deb4109dc9726d2beae1',
    'openocd.log': '4f97f3b8e57578cc806bc7d26c19845c6527ee4023847591d1eec3d917d41878',
    '0x72484.txt': '0fc91dcd2e3219a85667f9c69c1bf359c041817b2ce682511e85f57f708d2fb6',
    '0x7233b.txt': 'cde39e34679defe1623ca24207caf7224b60bcb419248d31b29b4cd2954134b6',
    '0x3f5de.txt': '04f3a9998e5c1d611179dddbf8bbb70fa14f1bf10b403eea56b4fa527bd8f20c',
    '0x3f108.txt': '6b737f5fc969694f022827f0b150d32672983453a222a9ae60bb3665729563a5',
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def ranges():
    # session begins at a33300. The read deliberately omits the context pointer.
    result = dict(image=(0x230000, 64), session=(0xa33304, 228), stats=(0xa2e974, 24))
    for i in range(2):
        base = 0xa28ce0 + i*0x2e48
        for name, offset, size in [('time',0x20,40), ('serial',0x2944,16),
                                   ('queue',0x297c,8), ('watch',0x2db0,4)]:
            result[f'b{i}-{name}'] = (base+offset, size)
        for j in range(4):
            result[f'b{i}-in{j}'] = (base+0x2984+j*0x108, 16)
    return result


def matching_reads(copies, image):
    expected = ranges()
    check(set(copies) == {f'{n}-{k}' for n in (1,2) for k in expected}, 'unexpected AP1 regions')
    one = {}
    for name, (_, size) in expected.items():
        data = copies['1-'+name]
        check(len(data) == size and data == copies['2-'+name], 'AP1 extent/copy mismatch: '+name)
        one[name] = data
    check(one['image'] == image[:64], 'AP1 prefix differs from frozen full readback')
    return one


def read_capture(directory, image):
    for name, expected in RECEIPTS.items():
        check(sha((directory/name).read_bytes()) == expected, 'changed AP1 receipt: '+name)
    command = json.loads((directory/'command.json').read_bytes())
    batch = {f'{n}-{k}':v for n in (1,2) for k,v in ranges().items()}
    check(command['ranges'] == {k:list(v) for k,v in batch.items()} and
          command['sha256'] == sha((directory/'readback.cfg').read_bytes()), 'changed AP1 plan')
    log = (directory/'openocd.log').read_text()
    sizes = [int(x) for x in re.findall(r'^dumped (\d+) bytes ', log, re.M)]
    check(sizes == [n for _,n in batch.values()] and log.count('Dump image success!') == len(batch)
          and log.index('CODE_BEGIN=running') < log.index('dumped ') < log.index('CODE_END=running'),
          'missing AP1 read results')
    one = matching_reads(retained(directory, batch), image)
    check(sha(b''.join(one[k] for k in sorted(one))) == OPERANDS, 'changed retained bytes')
    return one


def frozen(trial, build):
    manifest = (trial/'SHA256SUMS').read_bytes()
    check(sha(manifest) == WINDOW_MANIFEST, 'wrong original window')
    hashes = {line[66:]:line[:64] for line in manifest.decode().splitlines()}

    def read(name):
        data = (trial/name).read_bytes()
        check(sha(data) == hashes['./'+name], 'frozen input changed: '+name)
        return data

    plan = json.loads(read('plan.json'))
    read('flash309/metadata.json')
    read('readback309/result.json')
    image = read('readback309/application.bin')
    identity = verified_announcer(trial)
    meta = json.loads(read('observe/result.json'))
    uart = read('observe/23121309.uart.bin')
    check(sha((build/'ws63-audio.elf').read_bytes()) == plan['ws63_elf'] == ELF and
          sha((build/'ws63-audio-sign.bin').read_bytes()) == plan['ws63_signed'] == identity['image'] and
          sha((build/'ws63-audio-app.fwpkg').read_bytes()) == plan['ws63_package'] == identity['package_sha256']
          and plan['ws63_flash_range'] == identity['verified_scope'] == [0x230000,0x3c2000],
          'PARKED image mismatch')
    check(all(meta[k] == v for k,v in identity.items()) and meta['serial'] == '23121309' and
          meta['uart_sha256'] == sha(uart) and meta['boot_count'] == uart.count(b'[AUDIOCTRL] BOOT ') == 1
          and meta['reset_boundary']['offset'] == 0, '309 UART identity')
    g = native_open_record(read('observed-3372/native-open.bin'))
    method = methods(read('observed-3372/media-methods.bin'))
    check(g['generation'] == method['generation'] == 1 and g['connection'] == method['conn'] == 1
          and g['method'] == 17 and g['sink'] == 2 and g['opened'] == g['member_up'] == 1
          and g['open'] == dict(call_rc=0, responses=1, value='020201000200') and method['armed'] == 1
          and not method['started'] and method['start'] == dict(rc=0, responses=0, value=''),
          'G OPEN/START receipts')
    return image, uart, dict(identity, elf=ELF, uart_sha256=sha(uart), g_start=method['start'],
                             g_open_invalid=g['invalid'])


def uart_times(raw):
    def one(tag, **required):
        v = _row(raw, tag, '')
        check(v and v.get('irq') == 0 and all(v.get(k) == x for k,x in required.items()), 'UART '+tag)
        return v

    one('QUERY_NATIVE_AUTH_READY', generation=1, conn=0, acb=0, auth_seen=1, pair_seen=1, sealed=1)
    one('PEER_CONTROL_BOUND', generation=1, lcid=0, method=22)
    one('SERVICE_CHANNEL_READY', generation=1, epoch=1, role=1, handle=1, associated=3, tx=1, rx=1)
    one('SERVICE_MEDIA_REPLY', epoch=0, error=0)
    check(b'SERVICE_MEDIA_REPLY epoch=0 error=0 value=01010200 irq=0' in raw, 'AP2 reply')
    check(b'SERVICE_MEDIA_REQUEST ' not in raw and b'SERVICE_REMOTE_CALL ' not in raw and
          b'handle=17 error=0 ap1=7 ap2=7 request=02020102 response=020201000200 ' in raw,
          'unexpected method history')
    events = re.findall(rb'\[AUDIOPCM\] EVENT type=(\d+) op=([23]) result=(-?\d+) state=(\d+) '
                        rb'sync=\d+ generation=1 irq=0\r?\n', raw)
    check(events == [(b'0',b'2',b'0',b'3'), (b'3',b'3',b'-8',b'7')], 'ENABLE / START outcome')
    timing = one('OPEN_TIMING', generation=1, epoch=1, role=1, seen=29)
    admission = one('OPEN_ADMISSION_SCOPE', parent=1, epoch=1, role=1, terminal=1,
                    last_stage=10, last_result=0, overflow=0, saturated=0)
    one('CHANNEL_FIRST_FAILURE', parent=1, stream=1, child=1, seen=1, result=-8,
        backend_at_first=586, backend_abort=586, ready=1, receiving=0, transmitting=0)
    fault = one('CORE_FAULT', parent=1, session=1, generation=1, token=4, origin=2, result=-8,
                state=3, operation=3, seen=1, clock_valid=0)
    one('CORE_FAULT_RX', parent=1, generation=1, pending=1, dispatched=1, completed=0)
    parked = one('REARM_RETIRED', session=1, parent=1, fault=-8, submitted=0, received=0, core_generation=2)
    check(parked['state'] == 'parked', 'endpoint not parked')
    one('FAULT_ENDPOINT_PARKED', generation=1, reconnect='not_started')
    first = one('FIRST_FAILURE', parent=1, session=1, phase=3, result=-8)
    return dict(queued=timing['queued_us'], constructed=timing['constructed_us'], ready=timing['ready_us'],
                admission=admission['last_us'], core_poll=fault['poll_time_us'],
                deadline=fault['operation_deadline_us'], notice=first['observed_us'])


def decode(one, t):
    # The other binding must be unused. Only the first ten payload bytes of
    # each ingress packet were captured. Never interpret data beyond length.
    check(not any(any(v) for k,v in one.items() if k.startswith('b1-')), 'second binding')
    check(one['b0-watch'] == struct.pack('<I',1) and one['b0-queue'] == bytes(8), 'watch/LCID/head/count')
    stats = struct.unpack('<6I', one['stats'])
    check(stats == (23,12,0,0,12,0), 'native SSAP counters')
    # head=0 and count=0 after 12 received: slots 0..3 are the last four, in order.
    ingress = []
    for i,(size, prefix) in enumerate([(11,'05031700'), (76,'13031100010102'),
                                       (8,'1303110002020102'), (7,'13031100030102')]):
        data = one[f'b0-in{i}']
        gen, n = struct.unpack_from('<IH', data)
        observed = data[6:6+n]
        check(gen == 1 and n == size and observed.startswith(bytes.fromhex(prefix)), 'ingress slot '+str(i))
        ingress.append(dict(slot=i, generation=gen, length=n, prefix=observed.hex(), complete=n == len(observed)))
    serial, deferred, handle = struct.unpack_from('<IIH', one['b0-serial'])
    check((serial, deferred, handle) == (1,0,17), 'not the single CONFIGURE deferral')
    generation, now, outbound, peer = struct.unpack_from('<I4xQQQ',one['b0-time'])
    check(generation == 1 and 30000 < outbound < peer and now < peer, 'SSAP generation/deadlines')
    # audio_ssap.c dispatch/error_reply assign peer_deadline_ms even for a
    # refusal. now_ms() truncates TCXO microseconds at SSAP poll entry.
    first = (peer - 30000)*1000
    last = first + 999
    s = one['session']
    check(struct.unpack_from('<III',s) == (1,1,4) and s[20] == 3 and
          struct.unpack_from('<8Bb3xI',s,52) == (1,0,1,0,0,1,0,0,-8,586), 'session/token/abort')
    values = struct.unpack_from('<14Q9I3B',s,76)
    request, poll, final = values[:3]
    check(values[14:] == (1,1,4,100,0,0,0,0,0,1,0,0) and values[13] == final and
          not any(values[3:10]) and not any(values[11:13]), 'backend step or clock evidence')
    check(0 < t['queued'] < t['constructed'] < first <= last < t['ready'] and
          t['ready'] <= t['admission'] < t['deadline']-1000000 <= request <= poll <= t['core_poll'] <
          t['deadline'] <= final <= t['notice'] < (now+1)*1000, 'inconsistent OPEN / START timeline')
    # work_open stamps ready before opening TX and initialising RX. Its
    # stage-10 progress follows association and precedes channel.ready = 1.
    return dict(ingress=ingress, received=stats[1], response_serial=serial, deferred_serial=deferred,
                second_defer_seen=False, invoking_handle=handle, peer_deadline_ms=peer,
                ssap_poll_start_us_inclusive=[first,last], open_ready_us=t['ready'],
                poll_lead_us_inclusive=[t['ready']-last,t['ready']-first],
                open_admission_stage10_us=t['admission'],
                poll_lead_to_stage10_us_inclusive=[t['admission']-last,t['admission']-first],
                backend=dict(request_us=request, first_poll_us=poll, last_poll_us=final,
                             step_polls=list(values[17:20]), attempts=values[20], clock_errors=values[22],
                             core_poll_us=t['core_poll'], deadline_us=t['deadline'], late_us=final-t['deadline']))


def verify(directory, trial, build):
    image, uart, identity = frozen(trial, build)
    result = decode(read_capture(directory, image), uart_times(uart))
    return dict(evidence_consistent=True, original_start='FAIL', full_acceptance=False, identity=identity,
                ap1=dict(reads=2, regions_per_read=len(ranges()), sha256_sorted_regions=OPERANDS,
                         current_image_prefix_bytes=64, old_full_image_verified=True),
                **result, scope='Same 309 boot inferred from pinned receipts and retained state. '
                'Local SSAP poll start, not exact dispatch, on-air timing, error code or reply receipt. '
                'OPEN_TIMING.ready precedes path setup. Admission stage 10 follows association. '
                'A running CPU read at two endpoints is not an atomic trace or a second full flash read.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--trial', type=Path)
    parser.add_argument('--build', type=Path)
    a = parser.parse_args()
    try:
        result = verify(a.directory, a.trial or a.directory.parent/'hi3372-retire-window-20261213',
                        a.build or a.directory.parent/'build-fangge-media-309-parked-20261213')
    except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error) as exc:
        print(json.dumps(dict(evidence_consistent=False, reason=str(exc))))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
