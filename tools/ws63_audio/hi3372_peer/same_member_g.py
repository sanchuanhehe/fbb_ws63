"""Read-only checks for the fixed SAME_MEMBER G installation. No instrument access."""
import io
import json
from pathlib import Path
import re
import sys

PEER = Path(__file__).resolve().parent
ROOT = PEER.parents[2]
ART = ROOT/'artifacts/ws63-audio'
sys.path.insert(0, str(PEER))
import loader_boot as boot
import loader_download as d
import loader_upload as up
import rom_handshake as handshake
import rom_loader as rom
from loader_download import required as need, sha

INSTALL = ART/'hi3372-same-member-g-install-20261228'
PACK = INSTALL/'verified-pack'
TRIAL = ART/'hi3372-same-member-20261228'
BEFORE = ART/'hi3372-member-events-20261228/flash3372/after.bin'
BASE = ART/'hi3372-member-events-sdk-20261228/controlled/application_signed.bin'
IMAGE = ART/'hi3372-same-member-g-sdk-20261228/linked/application_signed.bin'
STOCK = ART/'hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin'
LOADER = ROOT.parent/'hi3372/headset/interim_binary/socmn2/boot/loaderboot_signed.bin'
OWNERS = ART/'hi3372-ccm-dual-window-20261216/check-owners.sh'
PROBE = 'F35E19CFB4F465E2EED7E97A8CEE09F0'
SIZE = 296 * 4096
SIGNED = 'd7d52052003cd76bda8be7ca5b608747299da0049ed87fe74470060d3931e861'
FULL = 'c3cf4be3762582acaf6a1ab3a84827bd80d14b8230a093689c02040683c1760c'
PREVIOUS = '662cdc3b176142955022926f767a785470926c15ff1d1032ab64973fa514cd36'
MANIFEST = '6fd8a6293b16bfec7ef0a428b1b4d51194b8d3a4df8b0a11c27aa3eaf558f4b3'


def read(path, digest=None):
    need(path.is_file() and path == path.resolve(), 'missing or aliased ' + str(path))
    raw = path.read_bytes()
    need(digest is None or sha(raw) == digest, 'changed ' + str(path))
    return raw


def fields(record, **expected):
    for key, value in expected.items():
        need(type(record.get(key)) is type(value) and record[key] == value, 'wrong ' + key)


def absent(root, *names):
    for name in names:
        path = root/name
        need(not path.exists() and not path.is_symlink(), 'unexpected ' + str(path))


def artifacts():
    before = read(BEFORE, PREVIOUS)
    d.check_member_events_readback(BEFORE, before)
    original, after = d.release_spans(read(STOCK), read(IMAGE, SIGNED), read(BASE),
        from_controller_group=True, predecessor_window=before)
    need(original == before and len(after) == len(before) == SIZE and sha(after) == FULL, 'G application pair')
    need(read(PACK/'expected-predecessor.bin') == before and not read(PACK/'expected-extension.bin'),
         'unexpected expansion or wrong full predecessor')
    read(PACK/'sectors.json', '5e0ab9400806d09b9a6d9bdce877bcc4ca7546e65254e614dc8dd43ae8df26c8')
    manifest = json.loads(read(PACK/'manifest.json', MANIFEST))
    for action, image in (('install', after), ('restore', before)):
        package = read(PACK/(action+'.fwpkg'))
        d.verify_package_manifest(manifest, before, action, package, image, same_window_predecessor=d.MEMBER_EVENTS_RELEASE)
        d.package_image(package, image, SIZE)
    return dict(flash_sha256=FULL, previous_sha256=PREVIOUS, signed=SIGNED, manifest_sha256=MANIFEST)


def _binding():
    raw = read(TRIAL/'plan.json')
    fields(json.loads(raw), signed=SIGNED, fangge_after=FULL)
    return dict(**artifacts(), plan_sha256=sha(raw))


def preflight():
    need(Path.cwd() == ROOT and INSTALL.resolve() == INSTALL, 'repository root or G deployment directory')
    absent(INSTALL, 'g-action-used', 'ram-loader', 'first-boot', 'flash3372', 'installed', 'rom-loader.log',
           'flash3372.log', 'owners-3372.log', 'owners-before-g.log', 'owners-after-g.log', 'media-abort.json')
    absent(TRIAL, 'media-abort.json', 'flash3372', 'ram-loader', 'observe', 'observed-3372', 'observe-attempt',
           'passive-transition', 'hi3372-boot-records')
    read(OWNERS, '21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7')
    rom.check_image(read(LOADER))
    return _binding()


class _Replay:
    """Like loader_upload.verify_export. All send/take operations compare saved bytes in RAM."""
    ack = up.Line.ack

    def __init__(self, directory, prefix=''):
        self.out = io.BytesIO(read(directory/(prefix+'tx.uart')))
        self.inp = io.BytesIO(read(directory/(prefix+'rx.uart')))
        self.rx, self.pending = bytearray(), bytearray()

    def send(self, data):
        need(self.out.read(len(data)) == data, 'P2 TX mismatch')

    def take(self, count, seconds=3):
        # d2_ready probes for suffix text for 100 ms after C. In a byte stream the
        # following ACK belongs to the next TX, not a character after that C.
        if seconds == 0.1:
            raise TimeoutError
        raw = self.inp.read(max(0, count-len(self.pending)))
        self.rx.extend(raw)
        self.pending.extend(raw)
        need(len(self.pending) >= count, 'short P2 RX')
        block = bytes(self.pending[:count])
        del self.pending[:count]
        return block

    def finish(self):
        need(not self.out.read(1) and not self.pending, 'unexpected P2 TX or pending data')
        return self.inp.read()


def _ram(path):
    rc = int(read(path/'pmu.exit'))
    log = read(path/'pmu.log').decode(errors='replace')
    need(re.findall(r'CMSIS-DAPv2 interface with VID:PID=0x0d28:0x0204, serial=(\w+)', log) == [PROBE] and
         'clock speed 100 kHz' in log and log.count('request_sent 1') == log.count('request_sent ') == 1 and
         (rc == 0 or (rc == 1 and 'debug release failed: MCPU restore:' in log and '(chip reset:' in log)),
         'unconfirmed single HSLink request')
    hs = path/'handshake'
    raw = read(hs/'rx.uart')
    h = json.loads(read(hs/'result.json'))
    fields(h, hello=handshake.HELLO.hex(), port=str(handshake.P2), period_ns=handshake.PERIOD, uart='115200 8N1',
           window_s=33, at_reset_requested=False, partial_write_bytes=0, rx_bytes=len(raw), rx_sha256=sha(raw),
           armed_monotonic_ns=int(read(hs/'armed')))
    need('error' not in h and h['tx_requests'] > 0 and h['finished_monotonic_ns'] > h['armed_monotonic_ns'],
         'P2 handshake')
    result = json.loads(read(path/'result.json'))
    fields(result, loader_sha256=d.LOADER, complete=True, nor_write_commands=0, receiver_ready=True,
           final_result=[0x5a,0xa5], accepted_loader_bytes=rom.SIZE, flash_id='0x1760c8', handshake_sha256=sha(raw))
    need('error' not in result, 'RAM loader error')
    line = _Replay(path, 'loader-')
    rom.ready(line, h, raw)
    package = read(PACK/'install.fwpkg', d.SAME_MEMBER_ITEMS['install']['fwpkg'])
    _, offset, length, *_ = d.ITEM.unpack_from(package, 12)
    need(rom.signed_loader(line, package[offset:offset+length]) == (0x5a,0xa5), 'signed RAM loader')
    line.finish()
    return dict(pmu_exit=rc, ram_sha256=sha(read(path/'result.json')), ram_loader=d.LOADER)


def ram():
    need(read(INSTALL/'g-action-used').strip(), 'missing one-use marker')
    absent(INSTALL, 'flash3372', 'first-boot', 'installed')
    absent(TRIAL, 'media-abort.json')
    return _ram(INSTALL/'ram-loader')


def _transfer(proof, before, after):
    boot.receipt(proof, before, after, SIZE)
    events = [json.loads(r) for r in read(proof/'events.jsonl').splitlines()]
    last = read(proof/'before-extension.bin')
    fields(events[0], extension_offset=0x154000, extension_bytes=4096, extension_sha256=sha(last))
    line = _Replay(proof)
    need(up.upload(line, 0x154000, 4096) == last == before[-4096:], 'tail-sector B4')
    need(up.upload(line, d.START, SIZE) == before, 'initial whole B4')
    replay = []
    d.transmit(line, after, lambda stage, **data: replay.append(dict(stage=stage, **data)), window=SIZE)
    need(replay == events[1:-1] and up.upload(line, d.START, SIZE) == after, 'D2 or final whole B4')
    return line.finish()


def _boot(path, proof, after, pending):
    prior = read(path/'prior.uart')
    need(prior.startswith(pending) and all(b in (9,10,13) or 32 <= b < 127 for b in prior), 'unexpected P2 pre-boot')
    absent(path, 'live-before-boot.bin', 'preflight-rx.uart', 'preflight-tx.uart')
    rx = read(path/'rx.uart')
    record = json.loads(read(path/'result.json'))
    fields(record, command='SEBOOT_RESET', receipt=str(proof), expected_sha256=sha(after), offset=d.START,
           bytes=SIZE, same_session_install_readback=True, reset_issued=True, capture_full=False,
           rx_bytes=len(rx), rx_sha256=sha(rx), **boot.classify(rx))
    need('error' not in record and read(path/'tx.bin') == boot.RESET and record['reset_acknowledged'] and
         len(rx) < boot.LIMIT and rx.count(boot.RESET_NOTICE) == 1, 'unconfirmed single normal boot')
    offset, previous = 0, record['start_monotonic_ns']
    for when, begin, count in record['reads']:
        need(previous <= when and offset == begin and count > 0, 'noncontiguous boot UART')
        offset, previous = offset+count, when
    need(offset == len(rx), 'missing boot UART reads')
    return dict(boot_rx=sha(rx), boot_sha256=sha(read(path/'result.json')),
                events_sha256=sha(read(proof/'events.jsonl')))


def complete():
    out = _binding()
    need(read(INSTALL/'g-action-used').strip(), 'missing one-use marker')
    owners = [read(INSTALL/name) for name in ('owners-3372.log', 'owners-before-g.log', 'owners-after-g.log')]
    need(owners[0] == owners[1] == owners[2] and
         re.fullmatch(rb'HSLink=/dev/bus/usb/\d+/\d+, 309=/dev/bus/usb/\d+/\d+ P2=/dev/ttyUSB\d+ 309_uart=/dev/ttyUSB\d+\n',
                      owners[0]), 'G/T owners or mapping changed')
    out.update(_ram(INSTALL/'ram-loader'))
    proof = INSTALL/'flash3372'
    before, after = read(proof/'before.bin', PREVIOUS), read(proof/'after.bin', FULL)
    pending = _transfer(proof, before, after)
    out.update(_boot(INSTALL/'first-boot', proof, after, pending))
    return out


def receipt():
    need(read(INSTALL/'installed').strip(), 'no verified G installation')
    return complete()


if __name__ == '__main__':
    allowed = dict(artifacts=artifacts, preflight=preflight, ram=ram, complete=complete, receipt=receipt)
    if len(sys.argv) != 2 or sys.argv[1] not in allowed:
        raise SystemExit('expected exactly one offline G check')
    print(json.dumps(allowed[sys.argv[1]](), sort_keys=True))
