#!/usr/bin/env python3
"""One CDC1 -> parent-only T install. G0 has no T write or reset operation."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ART = ROOT / 'artifacts/ws63-audio'
TOOLS = ROOT / 'tools/ws63_audio'
BUILD = ART / 'build-fangge-parent-probe-309-20261217'
CDC = ART / 'hi3372-ccm-dual-window-20261216'
G1 = ART / 'hi3372-protection-integrity-20261217'
G0 = ART / 'hi3372-protection-combined-20261217'
G_FULL = {G1: '983ca6fef96a8729cceed6af7ffa5105ca473043c6f2815c94d12f6c26a2e0a3',
          G0: 'c650dbd465d7bb4dd248262785285fe6b402fc2a2ea43b0b266e6a06082cb697'}
IQ = TOOLS
FLASHER = ART / 'host-tools-20261120-r1/hisiflash'
APP = 'ws63-audio-sign.bin'
PKG = 'ws63-audio-app.fwpkg'
SERIAL = '23121309'
SCOPE = [0x230000, 0x3c6000]
LENGTH = 1661184
SPAN = SCOPE[1] - SCOPE[0]
BEFORE = 'c21ecab3b3ff53b0bb7ecb13a0f0e8d57dbde5f69c397e2359b1c246c84aa4dc'
AFTER = '7664177da92c3995245b170b08864a4210ed39e530f7e00414d730d8d3662456'
IMAGE = 'c644cf11af5ce0e0b8d8466a225290b059fff99d41b316e9db7626333b9595ee'
PACKAGE = 'f96364b8109dda45f50bfaa4ccbda649bc7691321cbea0503f138908264547ed'
ELF = 'b837986bfa5ea649a6439216ce615e868e5dae2cfc0199bf03be166ea51448b5'
MANIFEST = 'e6fdf6853ad50b00fee178ffdb883d6c2f0dab42cb3e19b1c097533ed13382d1'
FLASHER_SHA = '27d051eeefca072824837f659b84486fae336161c4ed003efc0c3f1e24c906be'
PINS = {
    TOOLS/'hi3372_peer/observe_309.py': 'ed73e58f1952e99e2da7b673b99837d55cdac91ca6707c2c066a5569fae1e3bb',
    TOOLS/'runtime_image.py': 'b02b55608c511870132230b87292304ef132693f0b40c0da5439aa2343447de3',
    TOOLS/'coupler_rf.py': '9328acd872cfda9b73652765cb3c2fe191cb2a9b0aaf694f1ddcc670d4577b01',
    TOOLS/'hardware_session.py': 'c3cf4883e44fb15871c09723c230d5adf82d7812f1b2ef14e51e84d42b2fe607',
    TOOLS/'configs/devices-coupler-rf.json': 'db3e47d2e7bd318d20bfe777050b67c508d05923639d798992777adf490d10fc',
    ROOT/'tools/iso_probe/serial_flash.py': '5b814cd713ae097add71ec473cef9f0aa188e296e6cc5e8270ae91fad47727e9',
    IQ/'passive_transition.py': 'fc659e467bf85b535ba63009d2fbaaa66e0b80c59b74c548e27485ef659b12d9',
    CDC/'check-owners.sh': '21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7',
    CDC/'flash309/metadata.json': '9d3c792814f0886a4d6c00013a57bf8e40b9082055f0afde1375dbea633a3e2d',
    CDC/'readback309/result.json': '39e1963c2124fa2bcc1a8d84e7df45d9d2fe7b5da3ecf1e2e9f11f1c4386ad99',
    CDC/'readback309/readback.cfg': 'a6430ec238248b39075cb50c953888c90652ea310a32aff087bc71ee38e247c9',
    FLASHER: FLASHER_SHA,
}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, digest=None):
    check(path.resolve() == path.absolute() and path.is_file(), f'missing or redirected {path}')
    data = path.read_bytes()
    check(digest is None or sha(data) == digest, f'changed {path}')
    return data


def document(path):
    return json.loads(read(path))


def match(actual, **expected):
    for k, v in expected.items():
        check(type(actual.get(k)) is type(v) and actual[k] == v, f'wrong or missing {k}')


def absent(*paths):
    for path in paths:
        check(not os.path.lexists(path), f'unexpected existing {path}')


for _path, _pin in PINS.items():
    read(_path, _pin)
sys.path[:0] = [str(TOOLS), str(HERE)]
import passive_transition as iq
import observe_309 as t
import coupler_rf as rf


def images():
    check(HERE == TOOLS/'hi3372_peer' and t.ROOT == ROOT and t.SERIAL == SERIAL,
          'wrong workspace or serial')
    check(iq.TRIALS == ART and Path(iq.__file__) == IQ/'passive_transition.py', 'wrong profile')
    check(t.CCM_DUAL_END == SCOPE[1] and t.CCM_DUAL_READBACK == BEFORE, 'CDC1 range changed')
    prior = t.verified_announcer(CDC)
    match(prior, verified_scope=SCOPE, readback_sha256=BEFORE)
    old = read(CDC/'readback309/application.bin', BEFORE)
    m = json.loads(read(BUILD/'manifest.json', MANIFEST))
    match(m, entry='ws63-audio', control_node=2, device_server_version=2,
          device_server_peer_sdk_order='eeef339b8d5c', device_server_address_sdk_order='026300000309',
          parent_protection_probe_version=1, vendor_ac1_version=1, query_native_auth=True,
          pcm_secure_experiment=True, query_responder_passive_mtu=True)
    argv = json.loads(read(BUILD/'driver-command.json',
                           '4d7acdcf613f0167178caa7efc1733e9b049e58def9ed1ed6d3dad0e225b67ed'))['argv']
    check(argv[-2:] == ['--vendor-ac1', '--parent-protection-probe'], 'not the parent probe')

    def artifact(name, digest):
        data = read(BUILD/name, digest)
        check(m['files'][name] == dict(size=len(data), sha256=digest), f'manifest mismatch {name}')
        return data

    artifact('ws63-audio.elf', ELF)
    audit = json.loads(artifact('query-responder-link-audit.json',
                                'adb5f64998168d225f84ee94cc9fb25b0f848016cd9a336f4a342360ba7ab7fe'))
    check(audit and all(v is True for v in audit.values()), 'link audit failed')
    raw, package = artifact(APP, IMAGE), artifact(PKG, PACKAGE)
    check(len(raw) == LENGTH and rf.peer_announcer_interval(len(raw)) == tuple(SCOPE)
          and package.count(raw) == 1 and package.find(raw) == 31940 and len(package) == 1693140,
          'unexpected application package or sector range')
    new = raw.ljust(SPAN, b'\xff')
    check(sha(new) == AFTER and len(old) == SPAN and old[LENGTH:] == new[LENGTH:], 'bad pad or predecessor')
    return old, new


def plan(trial):
    check(trial in G_FULL and trial.resolve() == trial, 'unexpected trial')
    data = read(trial/'plan.json')
    if trial == G1 and iq.closed_integrity_trial(trial):
        # Archived AP1 proof only. unstarted() never permits this G1 to launch again.
        return iq.G1_PLAN
    value = json.loads(data)
    iq._mode_plan(value)
    match(value, ws63_trial=trial.name, integr_chk_ind=int(trial == G1), parent_protection_probe_version=1,
          ws63_readback_sha256=AFTER, mode_t_deploy_sha256=sha(read(HERE/'deploy_309.py')))
    for key, expect in dict(ws63_signed=IMAGE, ws63_package=PACKAGE, ws63_elf=ELF,
                            ws63_flash_range=SCOPE, readback_309_expected=AFTER,
                            ws63_reused=(trial == G0), original_309_deployment=G1.name).items():
        if key in value:
            match(value, **{key: expect})
    return sha(data)


def g_proof(trial, stage):
    if not (trial == G1 and stage == 'retired' and iq.closed_integrity_trial(trial)):
        absent(trial/'mode-abort.json')
    match(document(trial/f'mode-{stage}/result.json'), trial=trial.name, stage=stage, confirmed=True,
          mode=int(trial == G1), plan_sha256=plan(trial), flash_sha256=G_FULL[trial])
    read(trial/'flash3372/after.bin', G_FULL[trial])


def unstarted(trial):
    absent(*(trial/name for name in ('mode-abort.json', 'observe', 'observed-3372', 'passive-transition',
                                     'mode-retired', 'mode-retired.json')))
    if trial == G0:
        absent(G0/'flash309', G0/'preimage309', G0/'boot309')
    else:
        absent(G0/'mode-abort.json', G0/'observe', G0/'observed-3372', G0/'flash309', G0/'readback309')


def ready(trial, idle=True):
    unstarted(trial)
    if idle:
        g_proof(trial, 'idle')
    if trial == G0:
        g_proof(G1, 'retired')
        if (G1/'mode-abort.json').exists():
            from mode_observe import failed_integrity_exit
            check(failed_integrity_exit()['exit_verified'], 'G1 exit missing')
        else:
            check(document(G1/'mode-retired.json') == iq._retired_receipt(G1), 'G1 retirement missing')
    return plan(trial)


def owner_guard():
    check(Path.cwd() == ROOT, 'run from repository root')
    read(CDC/'check-owners.sh', PINS[CDC/'check-owners.sh'])
    subprocess.run(['bash', str(CDC/'check-owners.sh')], check=True)


def boot_status(data):
    """The empty G window is expected to end with parent timeout, never a media retirement."""
    events = (b'[ACore] sle stop announce in, adv_id:1', b'[ACore] sle adv cbk in, event:4 status:0',
              b'[ACore] sle remove announce in, adv_id:1', b'[ACore] sle adv cbk in, event:5 status:0',
              b'[AUDIOCTRL] FAIL where=device_server_parent_timeout code=0xfffffff8 stage=14')
    lines = data.splitlines()
    check(all(lines.count(e) == 1 for e in events)
          and [lines.index(e) for e in events] == sorted(lines.index(e) for e in events), 'stop/remove/timeout')
    check(data.count(b'[AUDIOCTRL] FAIL ') == 1 and data.count(t.ANNOUNCE) <= 1 and data.count(t.BOOT) <= 1,
          'multiple boots or failures')
    for token in (b'[AUDIOCTRL] CONNECTION ', b'DEVICE_SERVER_HANDOFF ', b'DEVICE_SERVER_REJECT ',
                  b'QUERY_NATIVE_AUTH_', b'PARENT_MODE ', b'QUERY_SUITE_SELECTED ', b'APP|exception:',
                  b'Load access fault', b'FAIL_CLEANUP ', b'[AUDIOPCM] OPEN ', b'[AUDIOPCM] START '):
        check(token not in data, f'unexpected boot activity {token!r}')
    labels = (b'[AUDIOCTRL] QUERY_MTU_END ', b'[AUDIOCTRL] QUERY_RESPONDER_END ')
    expected = (dict(events=0, present=0, foreign=0, conflict=0),
                dict(generation=1, conn=0, state=99, down=0, pair_events=0, auth_events=0,
                     foreign=0, primary_requests=0, invalid=0))
    pos = lines.index(events[-1])
    for key, fields in zip(labels, expected):
        hits = [idx for idx, line in enumerate(lines) if line.startswith(key)]
        check(len(hits) == 1 and hits[0] > pos, 'missing or duplicate T endpoint result')
        pos = hits[0]
        words = lines[pos].split()
        for name, value in fields.items():
            check([x for x in words if x.startswith(f'{name}='.encode())] == [f'{name}={value}'.encode()],
                  f'not idle: {name}')
    return dict(serial=SERIAL, stop_callback=True, removal_callback=True, parent_timeout_stage=14,
                connection_seen=False, pairing_events=0, authentication_events=0,
                primary_requests=0, uart_sha256=sha(data), confirmed=True)


def collect_boot(binding):
    out = G1/'boot309'
    out.mkdir(mode=0o700)
    s = t.Session(out, coupler_rf=True)
    s.mapping = {SERIAL: s.mapping[SERIAL]}
    t.receipt(out/'devices.json', s.mapping)
    with s:
        s.collect(30.0)
    status = boot_status(read(out/f'{SERIAL}.uart.bin'))
    t.receipt(out/'result.json', dict(**status, plan_sha256=binding))


def verify_boot():
    directory = G1/'boot309'
    result = document(directory/'result.json')
    match(result, **boot_status(read(directory/f'{SERIAL}.uart.bin')), plan_sha256=plan(G1))
    check(document(directory/'timeline.json') == [], 'non-passive boot capture')
    check(document(directory/'devices.json') == {SERIAL: rf.mapping()[SERIAL]}, 'wrong boot UART')


def flash_identity(binding):
    return dict(serial=SERIAL, entry='ws63-audio', image_sha256=IMAGE, package_sha256=PACKAGE,
                peer_announcer=True, application_begin=SCOPE[0], application_end=SCOPE[1],
                candidate_and_package_contract='FangGe passive 309 T AC1 isolated parent protection probe v1',
                parent_protection_probe_version=1, plan_sha256=binding, flasher_sha256=FLASHER_SHA,
                preimage_sha256=BEFORE, expected_readback_sha256=AFTER)


def verify_flash():
    out = G1/'flash309'
    meta = document(out/'metadata.json')
    match(meta, **flash_identity(plan(G1)), reset_exit=0, flash_exit=0, phase='finished', terminal=True)
    old = document(CDC/'flash309/metadata.json')
    check(meta.get('reset') == old['reset'] and not meta.get('coupler_rf'), 'wrong reset or unrelated mode')
    check(document(out/'devices.json') == rf.mapping(), 'changed device mapping')
    flash = meta['flash']
    check(flash[:2] == old['flash'][:2] and re.fullmatch(r'/dev/ttyUSB[0-9]+', flash[2])
          and flash[3:] == old['flash'][3:-1] + [str(BUILD/PKG)], 'wrong serial package command')
    reset = read(out/'reset.log').splitlines()
    check([s for s in reset if s.startswith(b'RESET_')] == [b'RESET_ASSERTED', b'RESET_RELEASED'], 'reset proof')
    log = read(out/'flash.log')
    check(b'CRC verification passed' in log and b'Found 2 partition(s)' in log
          and b'ws63-audio-sign.bin @ 0x00230000 (1661184 bytes)' in log
          and b'Flashing completed successfully!' in log, 'missing successful application flash log')


def serial_install(binding):
    """The fixed serial_flash.py reset/flash transaction, with only the new FWPKG pair admitted."""
    out = G1/'flash309'
    absent(out, G1/'readback309', G1/'boot309')
    old = json.loads(read(CDC/'flash309/metadata.json', PINS[CDC/'flash309/metadata.json']))
    # The exact CDC1 reset command and first/last serial options are retained.
    reset = old['reset']
    check(reset[0] == str(t.HS/'openocd') and old['flash'][0] == str(FLASHER), 'unexpected tools')
    for exe in (FLASHER, t.HS/'openocd'):
        check(os.access(exe, os.X_OK), f'not executable: {exe}')
    read(FLASHER, FLASHER_SHA)
    read(BUILD/APP, IMAGE)
    read(BUILD/PKG, PACKAGE)
    verify_ap1(G1, True)
    check(ready(G1) == binding, 'G1 plan changed')
    owner_guard()
    out.mkdir(mode=0o700)
    port = Path(rf.mapping(out)[SERIAL]['uart']).resolve(strict=True)
    check(port.is_char_device() and re.fullmatch('/dev/ttyUSB[0-9]+', str(port)), 'unexpected T UART')
    flash = old['flash'][:2] + [str(port)] + old['flash'][3:-1] + [str(BUILD/PKG)]
    meta = dict(**flash_identity(binding), reset=reset, flash=flash, phase='prepared', terminal=False)

    def save():
        t.receipt(out/'metadata.json', meta)

    reset_log = out/'reset.log'
    with reset_log.open('xb') as log, (out/'flash.log').open('xb') as output:
        save()
        # Never terminate an in-flight flasher or retry an attempted install.
        with subprocess.Popen(reset, stdout=log, stderr=subprocess.STDOUT) as pulse:
            meta.update(reset_pid=pulse.pid, phase='awaiting_reset_assertion')
            save()
            while b'RESET_ASSERTED' not in reset_log.read_bytes():
                if pulse.poll() is not None:
                    meta.update(reset_exit=pulse.returncode, phase='reset_assertion_missing', terminal=True)
                    save()
                    raise RuntimeError('missing reset assertion; flasher not started')
                time.sleep(0.02)
            check(pulse.poll() is None and b'RESET_RELEASED' not in reset_log.read_bytes(), 'late flash launch')
            with subprocess.Popen(flash, stdout=output, stderr=subprocess.STDOUT) as process:
                meta.update(flash_pid=process.pid, phase='waiting_reset_and_flash')
                save()
                meta.update(reset_exit=pulse.wait(), phase='waiting_flash_terminal')
                save()
                meta.update(flash_exit=process.wait(), phase='finished', terminal=True)
                save()
    check(meta['reset_exit'] == meta['flash_exit'] == 0, 'failed reset or transfer, stop here')
    print('309 transfer ended, listening passively to the first boot for 30 seconds', flush=True)
    collect_boot(binding)
    verify_boot()
    verify_flash()


def ap1_receipt(trial, pre, nonce, binding, data, log, rc, expected):
    lines = log.decode(errors='replace').splitlines()
    events = [line for line in lines if line.startswith(('CODE_BEGIN=', 'CODE_END=', 'READBACK_FAILED='))
              or re.match(r'[A-Z0-9_]+_AP1=', line)]
    good = (type(rc) is int and rc == 0 and events == ['CODE_BEGIN=running', marker(pre, binding, nonce),
                                                     'CODE_END=running']
            and lines.count('Dump image success!') == 1 and 'READBACK_FAILED' not in '\n'.join(lines))
    return dict(serial=SERIAL, scope=SCOPE, bytes_read=len(data), signed_image_length=LENGTH,
                same_signed_image=data[:LENGTH] == expected[:LENGTH],
                erased_pad=data[LENGTH:] == b'\xff'*(SPAN-LENGTH),
                whole_range_matches=data == expected, sha256_read=sha(data),
                cpu_running_before_and_after=good, original_309_deployment=(CDC if pre else G1).name,
                plan_sha256=binding, nonce=nonce, log_sha256=sha(log), trial=trial.name,
                original_match=data == expected if pre else False, openocd_exit=rc)


def marker(pre, binding, nonce):
    check(re.fullmatch('[a-f0-9]{32}', nonce), 'bad nonce')
    return f'PARENT_{"PREIMAGE" if pre else "PROBE"}_AP1={binding}-{nonce}'


def ap1_dir(trial, pre):
    check(trial in G_FULL and (not pre or trial == G1), 'only G1 has a T preimage')
    return trial/('preimage309' if pre else 'readback309')


def expected_cfg(out, tag):
    # Compare every line against the retained AP1-only batch. Only marker and output differ.
    cfg = read(CDC/'readback309/readback.cfg', PINS[CDC/'readback309/readback.cfg']).decode()
    cfg = cfg.replace(str(CDC/'readback309/application.bin'), str(out/'application.bin'))
    return re.sub('echo CCM_DUAL_AP1=[a-f0-9-]+', 'echo '+tag, cfg).encode()


def verify_ap1(trial, pre):
    out = ap1_dir(trial, pre)
    binding = plan(trial)
    expected = images()[int(not pre)]
    result = document(out/'result.json')
    tag = marker(pre, binding, result['nonce'])
    check(read(out/'readback.cfg') == expected_cfg(out, tag), 'unexpected AP1 command file')
    check(document(out/'command.json') == [str(t.HS/'openocd'), '-s', str(t.HS), '-f', str(out/'readback.cfg')],
          'unexpected AP1 command')
    data = read(out/'application.bin', BEFORE if pre else AFTER)
    proof = ap1_receipt(trial, pre, result['nonce'], binding, data, read(out/'openocd.log'), 0, expected)
    match(result, **proof)
    check(proof['whole_range_matches'] and proof['cpu_running_before_and_after'], 'failed AP1 evidence')
    return result


def ap1(trial, pre, binding):
    out = ap1_dir(trial, pre)
    absent(out)
    expected = images()[int(not pre)]
    check(ready(trial, idle=not pre) == binding, 'plan changed')
    owner_guard()
    out.mkdir(mode=0o700)
    nonce = secrets.token_hex(16)
    tag = marker(pre, binding, nonce)
    command = t.ap1_read_command(SERIAL, {'application': (SCOPE[0], SPAN)}, out, read_commands=('echo '+tag,))
    check(read(out/'readback.cfg') == expected_cfg(out, tag), 'unexpected AP1 command file')
    t.receipt(out/'command.json', command)
    print('Reading 309 in running state', out, flush=True)
    with (out/'openocd.log').open('xb') as log:
        rc = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=210).returncode
    data = read(out/'application.bin') if (out/'application.bin').is_file() else b''
    result = ap1_receipt(trial, pre, nonce, binding, data, read(out/'openocd.log'), rc, expected)
    t.receipt(out/'result.json', result)
    check(ready(trial, idle=not pre) == binding, 'plan or gate changed during AP1')
    verified = verify_ap1(trial, pre)
    owner_guard()
    print(json.dumps(verified, sort_keys=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=['verify', 'preimage', 'install', 'reuse', 'check-g1', 'check-g0'])
    step = parser.parse_args().step
    images()
    if step == 'verify':
        print(json.dumps(dict(parent_protection_probe_version=1, mode_t_deploy_sha256=sha(read(HERE/'deploy_309.py')),
                              ws63_signed=IMAGE, ws63_package=PACKAGE, ws63_elf=ELF, ws63_flash_range=SCOPE,
                              ws63_readback_sha256=AFTER, predecessor=BEFORE), indent=2))
        return
    if step in ('check-g1', 'check-g0'):
        verify_ap1(G1, True)
        verify_flash()
        verify_boot()
        verify_ap1(G1, False)
        if step == 'check-g0':
            verify_ap1(G0, False)
        print('Verified archived 309 deployment and readback for', step)
        return
    os.umask(0o077)
    with (HERE/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        trial = G0 if step == 'reuse' else G1
        binding = ready(trial, idle=step != 'preimage')
        absent(trial/'readback309')
        if step == 'preimage':
            absent(G1/'flash309', G1/'boot309')
            ap1(G1, True, binding)
            return
        verify_ap1(G1, True)
        if step == 'install':
            serial_install(binding)
        else:
            verify_flash()
            verify_boot()
            verify_ap1(G1, False)
        ap1(trial, False, binding)


if __name__ == '__main__':
    main()
