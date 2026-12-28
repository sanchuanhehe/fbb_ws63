"""One post-stop 309 TaskCB projection for the frozen single-START A/B pair.

Only capture() uses the probe. The caller establishes terminal state and sole
ownership first. No CLI, reset, retry, flash, firmware call or pointer walk.
The local check() recomputes the result from the original frozen observations.
"""
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys

SELF = Path(__file__).resolve()
sys.path.insert(0, str(SELF.parents[1]))
import boot_task_309 as bt
import periodic_native_snapshot as native

ROOT, HS = native.ROOT, native.HS
ART = ROOT/'artifacts/ws63-audio'
SERIAL = '23121309'
BOOT = b'[AUDIOCTRL] BOOT ws63-audio-control-node-2 '
SPAN, TOTAL = 0x197000, 0x19a000
TAIL = '919fd91f6b8e97fa19fc6a0d736ee10d6846b849bef8e4bfa296056832625bce'
# Pin the two exact manifests before reading any ELF or generating addresses.
FIXED = {
    ART/'hi3372-boot-a-20261228': ('a', 0,
        '1f07b00d245da3fe726f1a3fee3b11686cdd9050537a5f6273ce2fbf62fff6c3',
        '1f9325be56173cb9d98f750a14f1950306b08692f344689f5029d00380feb163'),
    ART/'hi3372-boot-b-20261228': ('b', 2,
        'c8cab2bb19694bd65ba3d8897a2b932db7c7e588198d077d6933310c9377de60',
        '0248004429ba391509585204ff052eae86bafb72958d80115683794b9195607a'),
}
OWNERS = ART/'hi3372-ccm-dual-window-20261216/check-owners.sh'
PINS = {
    OWNERS: '21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7',
    ROOT/'tools/ws63_audio/configs/devices-coupler-rf.json':
        'db3e47d2e7bd318d20bfe777050b67c508d05923639d798992777adf490d10fc',
    HS/'openocd': 'ae5b8790166dee65b170d6e9eed78f062ed97532cfe6b6082ff66ac4494f7228',
    HS/'jlink.cfg': 'a3f2d75edf6acb0b2c0f36067b429294e3ea52fc9623f390a2160579b2ff42fd',
    HS/'ws63.cfg': 'b08f077260426dcad829dca1e9cb4d08955c7ccdf9a777453aa3060b9a8ff100',
}


def _need(ok, reason):
    if not ok:
        raise ValueError(reason)


def _sha(raw):
    return sha256(raw).hexdigest()


def _json(row):
    return (json.dumps(row, sort_keys=True, allow_nan=False, indent=2)+'\n').encode()


def _read(path, digest=None):
    _need(path.resolve() == path and path.is_file(), 'missing or redirected '+str(path))
    data = path.read_bytes()
    _need(digest is None or _sha(data) == digest, 'changed '+str(path))
    return data


def _put(path, raw):
    with path.open('xb') as fp:
        fp.write(raw)


def _linked(trial):
    _need(trial in FIXED and trial.resolve() == trial, 'fixed A/B trial required')
    name, version, pin, _ = FIXED[trial]
    build = ART/f'build-fangge-media-309-paired-boot-{name}-20261228'
    _read(build/'manifest.json', pin)
    profile = bt.linked(build)
    p = profile.evidence
    _need(p['manifest_sha256'] == pin and p['boot_version'] == version, 'boot profile mismatch')
    image = _read(build/'ws63-audio-sign.bin', p['signed_sha256'])
    _need(SPAN-4096 < len(image) <= SPAN, 'application span')
    return profile, image


def _inputs(trial):
    profile, image = _linked(trial)
    p = profile.evidence
    whole = FIXED[trial][3]
    data = _read(trial/'readback309/application.bin', whole)
    _need(len(data) == TOTAL and data[:SPAN] == image.ljust(SPAN,b'\xff') and
          _sha(data[SPAN:]) == TAIL, 'wrong installed prefix or preserved tail')
    receipt = _read(trial/'observe/result.json')
    obs = json.loads(receipt)
    uart = _read(trial/'observe'/f'{SERIAL}.uart.bin', obs['uart_sha256'])
    offset = obs['reset_boundary']['offset']
    _need(obs['serial'] == SERIAL and obs['image'] == p['signed_sha256'] and
          obs['readback_sha256'] == whole and obs['query_media'] is True and
          type(obs['boot_count']) is int and obs['boot_count'] == 1 and
          type(offset) is int and 0 <= offset < len(uart) and
          uart[offset:].count(BOOT) == 1, 'unbound T boot')
    inputs = dict(serial=SERIAL, trial=trial.name, readback_sha256=whole, manifest=p['manifest_sha256'],
                  signed=p['signed_sha256'], elf=p['elf_sha256'], version=p['boot_version'],
                  observer_sha256=_sha(receipt), uart_sha256=_sha(uart), offset=offset,
                  driver_sha256=_sha(_read(SELF)))
    return profile, image, uart[offset:], inputs


def _projection(profile):
    a = bt.layout(profile)['addresses']
    slot = profile.evidence['irq']['slot']
    header = [0xa5349c,0xa534a8]
    fixed = [0xa3ae2c + 108*i + off for i in range(28) for off in (4,20,24)]
    _need(slot == 0x183924 and profile.evidence['base'] == 0xa3ae2c and
          a == header + fixed + header, 'unapproved TaskCB or IRQ layout')
    return [slot, *a, slot]


def _program(profile, image, mark):
    """Public XIP witnesses before halt and after resume. Just 90 words while halted."""
    _need(re.fullmatch('[a-f0-9]{64}', mark), 'invalid operation binding')
    a = _projection(profile)
    witness = native.image_witness_commands(native.image_witnesses(image))
    again = witness[witness.index('targets WS63.cpu'):]
    lines = ['init', 'set snapshot_halt_requested 0', 'set status [catch {',
             'echo ROSTER_BEGIN='+mark, *witness, 'set snapshot_halt_requested 1',
             'halt 2000', 'ws63_ap1_sync_dcache', 'targets WS63.ap1',
             f'set irq [read_memory {a[0]:#x} 32 1]',
             f'set base [read_memory {a[1]:#x} 32 1]',
             f'set count [read_memory {a[2]:#x} 32 1]',
             'if {$base != 0xa3ae2c || $count != 28} {error "TaskCB storage mismatch"}',
             'set samples [list $irq $base $count]']
    for i in range(3,87,3):
        lines += [f'lappend samples [read_memory {a[i]:#x} 32 1]',
                  f'foreach word [read_memory {a[i+1]:#x} 32 2] {{lappend samples $word}}']
    lines += [f'lappend samples [read_memory {addr:#x} 32 1]' for addr in a[-3:]]
    # Same owned-halt cleanup contract as periodic_native_snapshot.capture.
    # Do not print the samples or perform second flash reads until after resume.
    lines += ['} result]', 'targets WS63.cpu',
              'if {$snapshot_halt_requested && [WS63.cpu curstate] eq "halted"} {resume}',
              'poll', 'echo HALT_REQUESTED=$snapshot_halt_requested',
              'echo SNAPSHOT_RESUMED=[WS63.cpu curstate]',
              'if {$status != 0} {', 'echo "SNAPSHOT_ERROR $result"',
              '} elseif {[WS63.cpu curstate] eq "running"} {',
              'set n 0', 'foreach word $samples {', 'echo ROSTER_WORD_$n=$word', 'incr n', '}',
              *again, 'echo ROSTER_END='+mark, '}', 'shutdown']
    return ('\n'.join(lines)+'\n').encode()


def _spec(trial, profile, image, inputs, nonce):
    _need(type(nonce) is str and re.fullmatch('[0-9a-f]{32}',nonce), 'invalid nonce')
    mark = _sha(_json(dict(inputs=inputs,nonce=nonce)))
    script = _program(profile,image,mark)
    command = [str(HS/'openocd'),'-s',str(HS),'-f',str(HS/'jlink.cfg'),'-c',
               f'adapter serial {SERIAL}; adapter speed 2000; gdb_port disabled; '
               'tcl_port disabled; telnet_port disabled; set WS63_FLASH 0',
               '-f',str(HS/'ws63.cfg'),'-f',str(trial/'roster309/snapshot.tcl')]
    return dict(inputs=inputs, nonce=nonce, mark=mark, command=command, script_sha256=_sha(script)),script


def _decode(profile, image, uart, mark, blob):
    text = blob.decode(errors='replace')
    lines = text.splitlines()
    _need(not any(v in text for v in ('Error:', 'Error :', 'SNAPSHOT_ERROR', 'READBACK_FAILED')) and
          lines.count('Info : SWD DPIDR 0x5ba02477') == 1 and
          lines.count('shutdown command invoked') == 1 and
          lines[-1] == 'shutdown command invoked', 'AP1 transfer incomplete or errored')
    events = [s for s in lines if s.startswith(('ROSTER_', 'IMAGE_WITNESS_', 'HALT_REQUESTED=', 'SNAPSHOT_'))]
    _need(len(events)==98 and events[0]=='ROSTER_BEGIN='+mark and events[-1]=='ROSTER_END='+mark
          and events[3:5]==['HALT_REQUESTED=1','SNAPSHOT_RESUMED=running'], 'unverified halt or release')
    witnesses = native.image_witnesses(image)
    for part in (events[1:3],events[-3:-1]):
        _need([s.split('=')[0] for s in part]==[f'IMAGE_WITNESS_{k:#x}' for k in witnesses] and
              native.image_witness_result('\n'.join(part),witnesses)['matches'], 'XIP identity changed')
    words=[]
    for i,line in enumerate(events[5:-3]):
        match=re.fullmatch(rf'ROSTER_WORD_{i}=(0x[0-9a-fA-F]{{1,8}}|[0-9]{{1,10}})',line)
        _need(match and 0<=int(match[1],0)<2**32, 'unordered or invalid AP1 word')
        words.append(int(match[1],0))
    info=bt.review(profile,uart,words[1:-1])
    irq=profile.evidence['irq']
    same=words[0]==words[-1]==irq['dispatcher']
    info['roster_scope'] = info.pop('scope')
    return dict(**info, resumed=True, irq_matches=same, irq_before=words[0], irq_after=words[-1],
                scope='One halted post-stop TaskCB point and paired IRQ pointer reads, with XIP witnesses. '
                      'No evidence of continuous absence, IRQ execution, same-boot continuity, PCM or RF success.',
                point_verified=same and info['snapshot_matches'],
                projection_sha256=_sha(_json(_projection(profile))))


def _owners_valid(blob):
    _need(re.fullmatch(rb'HSLink=/dev/bus/usb/\d+/\d+, 309=/dev/bus/usb/\d+/\d+ '
                       rb'P2=/dev/ttyUSB\d+ 309_uart=/dev/ttyUSB\d+\n',blob),'unknown probe mapping')


def check(trial: Path):
    """Offline only. Preserve negative roster evidence separately from transport validity."""
    profile,image,uart,inputs = _inputs(trial)
    out=trial/'roster309'
    raw=_read(out/'operation.json')
    op,script=_spec(trial,profile,image,inputs,json.loads(raw)['nonce'])
    _need(_json(op)==raw and _read(out/'snapshot.tcl')==script,'changed read set or identity')
    before=_read(out/'owners-before.log')
    _owners_valid(before)
    _need(before==_read(out/'owners-after.log'),'owner mapping changed')
    blob=_read(out/'openocd.log')
    receipt=dict(exit=0,operation_sha256=_sha(raw),log_sha256=_sha(blob),owners_sha256=_sha(before))
    _need(_read(out/'exit.json')==_json(receipt),'failed operation or modified evidence')
    report=_decode(profile,image,uart,op['mark'],blob)
    return dict(**report,inputs=inputs,receipt=receipt)


def capture(trial: Path):
    """Caller owns the post-retirement gate. One fresh folder, one run, no timeout kill."""
    _need(SELF==ROOT/'tools/ws63_audio/hi3372_peer/boot_ab_roster.py' and Path.cwd()==ROOT and
          sys.flags.isolated and sys.dont_write_bytecode, 'expected isolated installed driver at repository root')
    with SELF.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        profile,image,_,inputs=_inputs(trial)
        for path,pin in PINS.items():
            _read(path,pin)
        op,script=_spec(trial,profile,image,inputs,secrets.token_hex(16))
        out=trial/'roster309'
        out.mkdir(mode=0o700)
        _put(out/'operation.json',_json(op))
        _put(out/'snapshot.tcl',script)
        before=subprocess.check_output(['bash',str(OWNERS)])
        _put(out/'owners-before.log',before)
        _owners_valid(before)
        with (out/'openocd.log').open('xb') as log:
            proc=subprocess.Popen(op['command'],stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                rc=proc.wait()
            except KeyboardInterrupt:
                proc.wait()
                raise
        _put(out/'exit.json',_json(dict(exit=rc, operation_sha256=_sha(_json(op)),
            log_sha256=_sha(_read(out/'openocd.log')),owners_sha256=_sha(before))))
        _put(out/'owners-after.log',subprocess.check_output(['bash',str(OWNERS)]))
        return check(trial)
