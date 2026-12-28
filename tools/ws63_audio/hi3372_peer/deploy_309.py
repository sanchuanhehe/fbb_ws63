#!/usr/bin/env python3
"""Fixed 309 application installs, plus a read-only reuse for the second parent trial."""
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
    TOOLS/'hi3372_peer/observe_309.py': '90e2c35e42ca62bd011aff2a41f5f3fc521aceec3f5640a1a092f5a4dad9f99f',
    TOOLS/'runtime_image.py': 'b02b55608c511870132230b87292304ef132693f0b40c0da5439aa2343447de3',
    TOOLS/'coupler_rf.py': '9328acd872cfda9b73652765cb3c2fe191cb2a9b0aaf694f1ddcc670d4577b01',
    TOOLS/'hardware_session.py': 'c3cf4883e44fb15871c09723c230d5adf82d7812f1b2ef14e51e84d42b2fe607',
    TOOLS/'configs/devices-coupler-rf.json': 'db3e47d2e7bd318d20bfe777050b67c508d05923639d798992777adf490d10fc',
    ROOT/'tools/iso_probe/serial_flash.py': '5b814cd713ae097add71ec473cef9f0aa188e296e6cc5e8270ae91fad47727e9',
    IQ/'passive_transition.py': '401db108a2af3110e74c2cc5829cd4679d0e85b2ea4c90b000c8a2b046fb3ded',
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
import media_ac2 as stock


MEDIA = ART / 'hi3372-media-stages-20261217'
MEDIA_BUILD = ART / 'build-fangge-media-309-ccm-stages-20261217'
MEDIA_AFTER = '9178f01e40818103d23ffa92f97c601955f07752566386bcecda1eb3696d2748'
MEDIA_DESCRIPTION = 'FangGe protected 309 T AC1 with three CCM selector boundaries'


AC2=stock.TRIAL
GUARD=stock.GUARD
RECEIPT=stock.RECEIPT
RX_LABEL=stock.RX_LABEL
MEDIA_TRIALS=(MEDIA, AC2, GUARD, RECEIPT, RX_LABEL)


def scope(trial):
    return [SCOPE[0],stock.PROFILES[trial].end] if trial in stock.PROFILES else SCOPE


def span(trial):
    return scope(trial)[1]-SCOPE[0]


def identity(trial):
    if trial==RX_LABEL:
        return 'FangGe G and protected 309 T AC2/HA2 with public KAT pair and bounded RX labels'
    if trial==RECEIPT:
        return 'FangGe G and protected 309 T AC2/HA2 with one retired local TX comparison'
    if trial==GUARD:
        return 'FangGe G and protected 309 T AC2/HA2 with bounded RX guard evidence'
    return 'FangGe G and protected stock AC2/HA2 309 T with slot timing' if trial==AC2 else MEDIA_DESCRIPTION


def target(trial):
    if trial in stock.PROFILES:
        p=stock.PROFILES[trial]
        return p.build,p.signed,p.package,p.length,p.before,p.full
    if trial == MEDIA:
        import media_observe as g
        check(g.TRIAL == MEDIA and g.T == MEDIA_BUILD and g.T_FULL == MEDIA_AFTER, 'different media pair')
        return MEDIA_BUILD, g.T_SIGN, g.T_PKG, 1662464, AFTER, MEDIA_AFTER
    check(trial in G_FULL, 'unknown deployment')
    return BUILD, IMAGE, PACKAGE, LENGTH, BEFORE, AFTER


def images(trial=None):
    check(HERE == TOOLS/'hi3372_peer' and t.ROOT == ROOT and t.SERIAL == SERIAL,
          'wrong workspace or serial')
    check(iq.TRIALS == ART and Path(iq.__file__) == IQ/'passive_transition.py', 'wrong profile')
    check(t.CCM_DUAL_END == SCOPE[1] and t.CCM_DUAL_READBACK == BEFORE, 'CDC1 range changed')
    prior = t.verified_announcer(CDC)
    match(prior, verified_scope=SCOPE, readback_sha256=BEFORE)
    old = read(CDC/'readback309/application.bin', BEFORE)
    media = trial in MEDIA_TRIALS
    build, image, package, length, before, after = target(G1 if trial is None else trial)
    manifest = '8df28515ef1f9985b7dc27f600ac0d1b23a7d34771c7644a0ff913d59415991e' if media else MANIFEST
    if trial in stock.PROFILES:
        manifest=stock.PROFILES[trial].manifest
    m = json.loads(read(build/'manifest.json', manifest))
    match(m, entry='ws63-audio', control_node=2, device_server_version=2,
          device_server_peer_sdk_order='eeef339b8d5c', device_server_address_sdk_order='026300000309',
          query_native_auth=True,
          pcm_secure_experiment=True, query_responder_passive_mtu=True)
    if trial in stock.PROFILES:
        match(m,**stock.PROFILES[trial].setting,vendor_slot_trace_version=1)
        check(not any(k in m for k in ("vendor_ac1_version","vendor_parent_iv_version","parent_protection_probe_version")), "wrong protected profile")
    else:
        match(m,vendor_ac1_version=1)
    if media:
        import media_observe as g
        match(m, vendor_ccm_selector_version=2, pcm_receive_cache_ms=60, query_media=True,
              vendor_iv_last_version=1, vendor_rxpd_window_version=1, vendor_b2_map_version=1,
              vendor_tx_retire_version=1, pcm_body_transport_version=0)
        old = stock.predecessor(read,trial) if trial in stock.PROFILES else read(G0/'readback309/application.bin', before)
        driver = 'bfd1499dc094c12c9b1eaec500624ac49c0fc420bfb25c0c3b15bc928ccef726'
        if trial in stock.PROFILES:
            driver=stock.PROFILES[trial].driver
        elf, flag = g.profile(trial).elf, '--vendor-ccm-selector'
    else:
        match(m, parent_protection_probe_version=1)
        driver = '4d7acdcf613f0167178caa7efc1733e9b049e58def9ed1ed6d3dad0e225b67ed'
        elf, flag = ELF, '--parent-protection-probe'
    argv = json.loads(read(build/'driver-command.json', driver))['argv']
    if trial in (GUARD,RECEIPT,RX_LABEL):
        old_args=json.loads(read(stock.STOCK.build/'driver-command.json',stock.STOCK.driver))['argv']
        old_args[2]=build.name
        check(argv==old_args+['--vendor-rx-guard']+(['--vendor-receipt'] if trial in (RECEIPT,RX_LABEL) else []),'different control or wireless options')
    else:
        check(argv[-2:] == ['--vendor-ac2' if trial==AC2 else '--vendor-ac1', flag], 'wrong diagnostic entry')

    def artifact(name, digest):
        data = read(build/name, digest)
        check(m['files'][name] == dict(size=len(data), sha256=digest), f'manifest mismatch {name}')
        return data

    artifact('ws63-audio.elf', elf)
    audit = json.loads(artifact('query-responder-link-audit.json',
                                stock.PROFILES[trial].link if trial in stock.PROFILES else 'adb5f64998168d225f84ee94cc9fb25b0f848016cd9a336f4a342360ba7ab7fe'))
    check(audit and all(v is True for v in audit.values()), 'link audit failed')
    raw, package = artifact(APP, image), artifact(PKG, package)
    check(len(raw) == length and rf.peer_announcer_interval(len(raw)) == tuple(scope(trial))
          and package.count(raw) == 1 and package.find(raw) == 31940 and len(package) == length + 31956,
          'unexpected application package or sector range')
    new = raw.ljust(span(trial), b'\xff')
    check(sha(new)==after and len(old)==span(trial) and sha(old)==before, 'bad image or predecessor')
    if trial in (RECEIPT,RX_LABEL):
        check(0x197000<length<=0x198000 and len(new)==0x198000 and old==stock.predecessor(read,trial),
              'unexpected protected media extent')
        match(m['repository'],base_commit=stock.RX_LABEL_SOURCE if trial==RX_LABEL else stock.RECEIPT_SOURCE)
        if trial==RX_LABEL:
            baseline=json.loads(read(stock.PUBLIC_BUILD/'manifest.json',stock.PUBLIC_MANIFEST))
            skip={'driver_command','repository','files'}
            settings=lambda item: {key:v for key,v in item.items() if key not in skip}
            check(settings(m)==dict(settings(baseline),vendor_rx_label_version=1),
                  'unexpected difference from KAT profile')
    elif trial==GUARD:
        check(length==SPAN+896 and len(new)-length==3200 and old==stock.predecessor(read,GUARD),
              'unexpected guard sector or predecessor')
    elif trial==AC2:
        # The signed image reaches 256 B into the next already-backed sector.
        # Preserve its original bytes in the AP1 backup. Demand the full erased tail on readback.
        check(length==SPAN+256 and len(new)-length==3840 and old==stock.predecessor(read),
              'unbound extended sector')
    else:
        check(old[length:]==new[length:], 'bad predecessor pad')
    return old, new


def plan(trial):
    if trial in MEDIA_TRIALS:
        import media_observe as g
        record = document(trial/'plan.json')
        if trial==MEDIA:
            check(sha(read(trial/'plan.json'))==g.LEGACY_PLAN, 'different archived plan')
            code=g.LEGACY_CODE
        elif trial==AC2:
            check(sha(read(trial/'plan.json'))==stock.AC2_PLAN,'different archived AC2')
            code=stock.AC2_SETUP/'work'
        elif trial==GUARD:
            check(sha(read(trial/'plan.json'))==stock.GUARD_PLAN,'different archived GUARD')
            code=stock.GUARD_SETUP/'work'
        elif trial==RECEIPT:
            check(sha(read(trial/'plan.json'))==stock.RECEIPT_PLAN,'different archived RECEIPT')
            code=stock.RECEIPT_SETUP/'work'
        else:
            code=TOOLS
        match(record, media_t_deploy_sha256=sha(read(code/'hi3372_peer/deploy_309.py')),
              t_entry_sha256=sha(read(code/'hi3372_peer/observe_309.py')), g_entry_sha256=sha(read(g.g_entry(trial))),
              tcl_sha256=sha(read(g.profile(trial).tcl)), iq_entry_sha256=sha(read(code/'passive_transition.py')),
              ws63_preimage_sha256=target(trial)[4])
        iq._media_plan(record)
        return g.plan(trial)['plan_sha256']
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
    if trial in MEDIA_TRIALS:
        import media_observe as g
        check(trial==RX_LABEL,'closed hardware window')
        g.no_abort(trial)
        absent(*(trial/name for name in ('observe', 'observed-3372', 'passive-transition', 'media-retired')))
        prior = g.prior(trial)
        if idle:
            base = g.plan(trial) | prior | g.g_install(trial)
            match(document(trial/'hi3372-boot-records/result.json'), **base, stage='idle',
                  confirmed=True, snapshot_exit=0, snapshot_verified=True, **g.raw_witness(trial, 'idle'))
        return plan(trial)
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


def collect_boot(binding, trial):
    out = trial/'boot309'
    out.mkdir(mode=0o700)
    s = t.Session(out, coupler_rf=True)
    s.mapping = {SERIAL: s.mapping[SERIAL]}
    t.receipt(out/'devices.json', s.mapping)
    with s:
        s.collect(30.0)
    status = boot_status(read(out/f'{SERIAL}.uart.bin'))
    t.receipt(out/'result.json', dict(**status, plan_sha256=binding))


def verify_boot(trial):
    directory = trial/'boot309'
    if trial==RX_LABEL:
        uart=read(directory/f'{SERIAL}.uart.bin')
        t.public_kats(uart)
        check(b'RF_RECEIPTS' not in uart,'unexpected comparison receipt')
    if trial==RECEIPT:
        uart=read(directory/f'{SERIAL}.uart.bin')
        check(uart.splitlines().count(b'[AUDIOCTRL] RF_KAT version=1 status=3855 passed=1 scope=public-Annex-F-AES irq=0')==1
              and uart.count(b' RF_KAT ')==1 and b'RF_COMPARE' not in uart and b'RF_RECEIPTS' not in uart,
              'public example or single cold boot is missing')
    result = document(directory/'result.json')
    match(result, **boot_status(read(directory/f'{SERIAL}.uart.bin')), plan_sha256=plan(trial))
    check(document(directory/'timeline.json') == [], 'non-passive boot capture')
    check(document(directory/'devices.json') == {SERIAL: rf.mapping()[SERIAL]}, 'wrong boot UART')


def flash_identity(binding, trial):
    if trial in MEDIA_TRIALS:
        _, image, package, _, before, after = target(trial)
        return dict(serial=SERIAL, entry='ws63-audio', image_sha256=image, package_sha256=package,
                    peer_announcer=True, application_begin=SCOPE[0], application_end=scope(trial)[1],
                    candidate_and_package_contract=identity(trial), media_stages_version=stock.PROFILES[trial].version if trial in stock.PROFILES else 1,
                    vendor_ccm_selector_version=2, plan_sha256=binding, flasher_sha256=FLASHER_SHA,
                    preimage_sha256=before, expected_readback_sha256=after)
    return dict(serial=SERIAL, entry='ws63-audio', image_sha256=IMAGE, package_sha256=PACKAGE,
                peer_announcer=True, application_begin=SCOPE[0], application_end=SCOPE[1],
                candidate_and_package_contract='FangGe passive 309 T AC1 isolated parent protection probe v1',
                parent_protection_probe_version=1, plan_sha256=binding, flasher_sha256=FLASHER_SHA,
                preimage_sha256=BEFORE, expected_readback_sha256=AFTER)


def verify_flash(trial):
    check(trial in (G1, *MEDIA_TRIALS), 'no installation defined here')
    build, image, package, length, _, _ = target(trial)
    out = trial/'flash309'
    meta = document(out/'metadata.json')
    match(meta, **flash_identity(plan(trial), trial), reset_exit=0, flash_exit=0, phase='finished', terminal=True)
    old = document(CDC/'flash309/metadata.json')
    check(meta.get('reset') == old['reset'] and not meta.get('coupler_rf'), 'wrong reset or unrelated mode')
    check(document(out/'devices.json') == rf.mapping(), 'changed device mapping')
    flash = meta['flash']
    check(flash[:2] == old['flash'][:2] and re.fullmatch(r'/dev/ttyUSB[0-9]+', flash[2])
          and flash[3:] == old['flash'][3:-1] + [str(build/PKG)], 'wrong serial package command')
    reset = read(out/'reset.log').splitlines()
    check([s for s in reset if s.startswith(b'RESET_')] == [b'RESET_ASSERTED', b'RESET_RELEASED'], 'reset proof')
    log = read(out/'flash.log')
    check(b'CRC verification passed' in log and b'Found 2 partition(s)' in log
          and f'ws63-audio-sign.bin @ 0x00230000 ({length} bytes)'.encode() in log
          and b'Flashing completed successfully!' in log, 'missing successful application flash log')


def serial_install(binding, trial):
    """The fixed serial_flash.py reset/flash transaction, with only the new FWPKG pair admitted."""
    check(trial in (G1, *MEDIA_TRIALS), 'no installation defined here')
    build, image, package, length, _, _ = target(trial)
    out = trial/'flash309'
    absent(out, trial/'readback309', trial/'boot309')
    old = json.loads(read(CDC/'flash309/metadata.json', PINS[CDC/'flash309/metadata.json']))
    # The exact CDC1 reset command and first/last serial options are retained.
    reset = old['reset']
    check(reset[0] == str(t.HS/'openocd') and old['flash'][0] == str(FLASHER), 'unexpected tools')
    for exe in (FLASHER, t.HS/'openocd'):
        check(os.access(exe, os.X_OK), f'not executable: {exe}')
    read(FLASHER, FLASHER_SHA)
    read(build/APP, image)
    read(build/PKG, package)
    verify_ap1(trial, True)
    check(ready(trial) == binding, 'trial plan changed')
    owner_guard()
    out.mkdir(mode=0o700)
    port = Path(rf.mapping(out)[SERIAL]['uart']).resolve(strict=True)
    check(port.is_char_device() and re.fullmatch('/dev/ttyUSB[0-9]+', str(port)), 'unexpected T UART')
    flash = old['flash'][:2] + [str(port)] + old['flash'][3:-1] + [str(build/PKG)]
    meta = dict(**flash_identity(binding, trial), reset=reset, flash=flash, phase='prepared', terminal=False)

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
    collect_boot(binding, trial)
    verify_boot(trial)
    verify_flash(trial)


def ap1_receipt(trial, pre, nonce, binding, data, log, rc, expected):
    _, _, _, length, _, _ = target(trial)
    origin = (G0 if pre else MEDIA) if trial == MEDIA else (CDC if pre else G1)
    if trial==AC2:
        origin=MEDIA if pre else AC2
    elif trial==GUARD:
        origin=AC2 if pre else GUARD
    elif trial==RECEIPT:
        origin=GUARD if pre else RECEIPT
    elif trial==RX_LABEL:
        origin=stock.PUBLIC_LONG if pre else RX_LABEL
    lines = log.decode(errors='replace').splitlines()
    events = [line for line in lines if line.startswith(('CODE_BEGIN=', 'CODE_END=', 'READBACK_FAILED='))
              or re.match(r'[A-Z0-9_]+_AP1=', line)]
    good = (type(rc) is int and rc == 0 and events == ['CODE_BEGIN=running', marker(pre, binding, nonce, trial),
                                                     'CODE_END=running']
            and lines.count('Dump image success!') == 1 and 'READBACK_FAILED' not in '\n'.join(lines))
    return dict(serial=SERIAL, scope=scope(trial), bytes_read=len(data), signed_image_length=length,
                same_signed_image=data[:length] == expected[:length],
                erased_pad=data[length:] == b'\xff'*(span(trial)-length),
                whole_range_matches=data == expected, sha256_read=sha(data),
                cpu_running_before_and_after=good, original_309_deployment=origin.name,
                plan_sha256=binding, nonce=nonce, log_sha256=sha(log), trial=trial.name,
                original_match=data == expected if pre else False, openocd_exit=rc)


def marker(pre, binding, nonce, trial=None):
    check(re.fullmatch('[a-f0-9]{32}', nonce), 'bad nonce')
    if trial in stock.PROFILES:
        return f'{stock.PROFILES[trial].marker}_{"PREIMAGE_" if pre else ""}AP1={binding}-{nonce}'
    if trial == MEDIA:
        return f'MEDIA_STAGES_{"PREIMAGE_" if pre else ""}AP1={binding}-{nonce}'
    return f'PARENT_{"PREIMAGE" if pre else "PROBE"}_AP1={binding}-{nonce}'


def ap1_dir(trial, pre):
    check(trial in MEDIA_TRIALS or (trial in G_FULL and (not pre or trial == G1)), 'no T preimage for reuse')
    return trial/('preimage309' if pre else 'readback309')


def expected_cfg(out, tag):
    # Compare every line against the retained AP1-only batch. Only marker and output differ.
    cfg = read(CDC/'readback309/readback.cfg', PINS[CDC/'readback309/readback.cfg']).decode()
    cfg = cfg.replace(str(CDC/'readback309/application.bin'), str(out/'application.bin'))
    if out.parent in stock.PROFILES:
        check(cfg.count(' 0x230000 0x196000')==1,'unexpected source AP1 extent')
        length=span(out.parent)
        check(length in (0x197000,0x198000),'unreviewed application interval')
        cfg=cfg.replace(' 0x230000 0x196000',f' 0x230000 {length:#x}')
    return re.sub('echo CCM_DUAL_AP1=[a-f0-9-]+', 'echo '+tag, cfg).encode()


def verify_ap1(trial, pre):
    out = ap1_dir(trial, pre)
    binding = plan(trial)
    expected = images(trial)[int(not pre)]
    result = document(out/'result.json')
    tag = marker(pre, binding, result['nonce'], trial)
    check(read(out/'readback.cfg') == expected_cfg(out, tag), 'unexpected AP1 command file')
    check(document(out/'command.json') == [str(t.HS/'openocd'), '-s', str(t.HS), '-f', str(out/'readback.cfg')],
          'unexpected AP1 command')
    data = read(out/'application.bin', sha(expected))
    proof = ap1_receipt(trial, pre, result['nonce'], binding, data, read(out/'openocd.log'), 0, expected)
    match(result, **proof)
    check(proof['whole_range_matches'] and proof['cpu_running_before_and_after'], 'failed AP1 evidence')
    return result


def ap1(trial, pre, binding):
    out = ap1_dir(trial, pre)
    absent(out)
    expected = images(trial)[int(not pre)]
    check(ready(trial, idle=not pre) == binding, 'plan changed')
    owner_guard()
    out.mkdir(mode=0o700)
    nonce = secrets.token_hex(16)
    tag = marker(pre, binding, nonce, trial)
    command = t.ap1_read_command(SERIAL, {'application': (SCOPE[0], span(trial))}, out, read_commands=('echo '+tag,))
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


def media_receipt(trial):
    check(trial in MEDIA_TRIALS, 'unexpected media trial')
    import media_observe as g
    g.no_abort(trial)
    g.board_inputs(trial, g.plan(trial) | g.prior(trial) | g.g_install(trial))
    verify_ap1(trial, True)
    verify_flash(trial)
    verify_boot(trial)
    verify_ap1(trial, False)
    _, image, package, _, _, after = target(trial)
    return dict(image=image, package_sha256=package, candidate_and_package_contract=identity(trial),
                verified_scope=scope(trial), readback_sha256=after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=['verify', 'preimage', 'install', 'reuse', 'check-g1', 'check-g0',
                                           'media-check', 'ac2-check', 'guard-check', 'receipt-check',
                                           'rx-label-preimage', 'rx-label-install', 'rx-label-check'])
    step = parser.parse_args().step
    images()
    if step == 'verify':
        print(json.dumps(dict(parent_protection_probe_version=1, mode_t_deploy_sha256=sha(read(HERE/'deploy_309.py')),
                              ws63_signed=IMAGE, ws63_package=PACKAGE, ws63_elf=ELF, ws63_flash_range=SCOPE,
                              ws63_readback_sha256=AFTER, predecessor=BEFORE), indent=2))
        return
    if step in ('check-g1', 'check-g0'):
        verify_ap1(G1, True)
        verify_flash(G1)
        verify_boot(G1)
        verify_ap1(G1, False)
        if step == 'check-g0':
            verify_ap1(G0, False)
        print('Verified archived 309 deployment and readback for', step)
        return
    os.umask(0o077)
    with (HERE/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if step=='media-check':
            print(json.dumps(media_receipt(MEDIA), sort_keys=True))
            return
        if step=='ac2-check':
            print(json.dumps(media_receipt(AC2), sort_keys=True))
            return
        if step=='guard-check':
            print(json.dumps(media_receipt(GUARD), sort_keys=True))
            return
        if step in ('receipt-check','rx-label-check'):
            trial = RECEIPT if step == 'receipt-check' else RX_LABEL
            print(json.dumps(media_receipt(trial), sort_keys=True))
            return
        if step.startswith('rx-label-'):
            before = step == 'rx-label-preimage'
            binding = ready(RX_LABEL, idle=not before)
            absent(RX_LABEL/'readback309', RX_LABEL/'flash309', RX_LABEL/'boot309')
            if not before:
                serial_install(binding, RX_LABEL)
            ap1(RX_LABEL, before, binding)
            return
        trial = G0 if step == 'reuse' else G1
        binding = ready(trial, idle=step != 'preimage')
        absent(trial/'readback309')
        if step == 'preimage':
            absent(G1/'flash309', G1/'boot309')
            ap1(G1, True, binding)
            return
        verify_ap1(G1, True)
        if step == 'install':
            serial_install(binding, G1)
        else:
            verify_flash(G1)
            verify_boot(G1)
            verify_ap1(G1, False)
        ap1(trial, False, binding)


if __name__ == '__main__':
    main()
