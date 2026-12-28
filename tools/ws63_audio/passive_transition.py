#!/usr/bin/env python3
"""One E310 shared RX1/RX2 window. A named parent-only test uses a G launch receipt.

Start before both observers.  Only the existing observers own the two boards.
Host receipts schedule sampling; they cannot establish RF packet or source identity.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

import passive_rx2 as rf

# The review copy can live outside the tool tree. Share the original lock.
HERE = Path(rf.__file__).resolve().parent
ROOT = HERE.parents[1]
TRIALS = ROOT / 'artifacts/ws63-audio'
POWERED = TRIALS / 'hi3372-dual-iq-powered-20261213'
PROFILE = HERE / 'configs/hi3372-dual-iq.json'
REFERENCE = ROOT.parents[1] / 'opensparklink/sparklink-hw/scripts/hardware/ws63_rx2_capture.py'
HOST = '192.168.5.210'
BOOT = 'f3263f9b-f1ef-4a10-9380-fee1724fdb1a'
DEVICE = 'db6454314f3a2e2e'
HOSTS_SHA = '82194fc84e53ff426408bfe39a0288d03e8d3115e6ba557112f21192527645e5'
PROFILE_SHA = '85b684cabc85f0f9937de1900a2009bb31331da0559aefe0cc73b8db1dad8667'
CDC1_TRIAL = 'hi3372-ccm-dual-window-20261216'
DELAY_NS = 450_000_000
MAX_LATE_NS = 150_000_000
ANNOUNCE = b'[ACore] sle start announce in, adv_id:1'
MODE_TRIALS = {'hi3372-protection-integrity-20261217': 1,
               'hi3372-protection-combined-20261217': 0}
# The first, closed G1 trial connected after 3.269 s. G0 only arms before connection.
MODE_DELAY_NS = 2_400_000_000
G1_PLAN = 'a68a4c605235c38c22c3ea1a4965445d9a37b6d07d32bc64613f3dd6bad07d69'
G1_ARCHIVE = '45526065c1e4663b2865f47e2f233d5cf4200d44a7164de9a871730588a76ac8'
MODE_BOOT = b'[AUDIOCTRL] BOOT ws63-audio-control-node-2 '
ADAPTER_SHA = '15e9206c6816222e3b13fc569e98bfafa47c9694aff022bc67963c9590acbd07'


def pinned(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('receiver pin changed: ' + path.name)
    return data


def atomic(path, record):
    tmp = path.with_suffix('.tmp')
    rf.dump(tmp, record)
    tmp.replace(path)


def _once(path, value):
    """Publish a complete receipt without replacing an earlier attempt."""
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        json.dump(value, stream, indent=2)
        stream.write('\n')
    try:
        os.link(tmp, path)
    finally:
        tmp.unlink()
    return value


def _file(path):
    path = Path(path).absolute()
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError('redirected or missing protection evidence')
    return path


def _sha(path):
    return hashlib.sha256(_file(path).read_bytes()).hexdigest()


def mode_auxiliary():
    """Exact receive-only profile for the two named, no-audio parent tests."""
    return dict(required_before_boot=True, scans=rf.DUAL_SAMPLES, attempts=1, repeat=0,
                channels=['RX1 antenna', 'RX2 309 coupler'], center_hz=2441000000,
                rate=16000000, bandwidth_hz=10000000, boot=BOOT, serial=DEVICE,
                trigger='mode-g-start', trigger_delay_ns=MODE_DELAY_NS, max_late_ns=MAX_LATE_NS,
                profile_sha256=PROFILE_SHA, adapter_sha256=ADAPTER_SHA,
                trigger_sha256=_sha(__file__), reference_sha256=rf.REFERENCE_SHA256,
                host_pin_sha256=HOSTS_SHA)


def _mode_plan(plan):
    name = plan.get('ws63_trial')
    if name not in MODE_TRIALS or any(k in plan for k in
            ('ccm_dual_version', 'tx_wire_version', 'parked_ingress', 'fault_group')):
        raise ValueError('mixed protection profile')
    fields = dict(parent_protection_version=1, integr_chk_ind=MODE_TRIALS[name],
                  rounds=1, retry=0, source_seconds=0, role_order='FangGe G / WS63 23121309 T',
                  passive_iq_auxiliary=mode_auxiliary())
    # JSON equality here must distinguish integers from true/false and floats.
    if (json.dumps({k: plan.get(k) for k in fields}, sort_keys=True) != json.dumps(fields, sort_keys=True)
            or any(not re.fullmatch('[0-9a-f]{64}', plan.get(k, ''))
                   for k in ('mode_g_entry_sha256', 'mode_t_entry_sha256'))):
        raise ValueError('unapproved protection plan or entry digest')


def _mode_inputs(trial, g_entry, t_entry):
    raw = _file(trial/'plan.json').read_bytes()
    plan = json.loads(raw)
    if trial != TRIALS / plan['ws63_trial'] or trial.name not in MODE_TRIALS:
        raise ValueError('foreign protection window')
    _mode_plan(plan)
    if _sha(rf.__file__) != ADAPTER_SHA or _sha(PROFILE) != PROFILE_SHA:
        raise ValueError('changed receiver adapter or profile')
    proof = dict(trial=trial.name, plan_sha256=hashlib.sha256(raw).hexdigest(),
                 integr_chk_ind=MODE_TRIALS[trial.name], g_serial='F35E19CFB4F465E2EED7E97A8CEE09F0',
                 t_serial='23121309', g_address_sdk='eeef339b8d5c', t_address_sdk='026300000309')
    for role, path in (('g', g_entry), ('t', t_entry)):
        entry = _file(ROOT / path)
        relative = entry.relative_to(ROOT)
        digest = _sha(entry)
        if digest != plan['mode_' + role + '_entry_sha256']:
            raise ValueError('board entry changed since plan freeze')
        proof[role + '_entry'] = str(relative)
        proof[role + '_entry_sha256'] = digest
    return proof


def register_mode_preflight(trial, g_entry, t_entry):
    """Called by the board owner after its separate entry and firmware checks."""
    trial = Path(trial).absolute()
    if any((trial/p).exists() for p in ('observe', 'observed-3372', 'passive-transition')):
        raise ValueError('protection observation already started')
    return _once(trial/'mode-preflight.json', _mode_inputs(trial, g_entry, t_entry))


def _mode_preflight(trial):
    proof = json.loads(_file(trial/'mode-preflight.json').read_bytes())
    if proof != _mode_inputs(trial, proof['g_entry'], proof['t_entry']):
        raise ValueError('unbound protection preflight')
    return proof


def _retired_receipt(trial):
    result = trial/'passive-transition/result.json'
    data = json.loads(_file(result).read_bytes())
    proof = _mode_preflight(trial)
    if ((trial/'mode-abort.json').exists() or data.get('complete') is not True or data.get('restored') is not True
            or 'failure' in data or 'restore_failure' in data
            or data.get('plan_sha256') != proof['plan_sha256']
            or data.get('preflight_sha256') != _sha(trial/'mode-preflight.json')
            or data['trigger'] != json.loads(_file(result.parent/'trigger.json').read_bytes())
            or data['trigger']['armed_sha256'] != _sha(result.parent/'armed.json')
            or data['trigger']['g_start_sha256'] != _sha(trial/'observed-3372/mode-g-start.json')
            or data['receiver_sha256'] != _sha(result.parent/'receiver.json')):
        raise ValueError('previous parent window not complete and restored')
    return dict(trial=trial.name, plan_sha256=proof['plan_sha256'], result_sha256=_sha(result))


def register_mode_retired(trial):
    """Explicit board-owner acknowledgement after BOTH boards and the receiver exit cleanly."""
    trial = Path(trial).absolute()
    with PROFILE.open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _once(trial/'mode-retired.json', _retired_receipt(trial))


def closed_integrity_trial(trial):
    """A single *failed*, never-triggered predecessor. Never create an RF success receipt."""
    if trial != TRIALS/'hi3372-protection-integrity-20261217' or not (trial/'mode-abort.json').exists():
        return False
    index = _file(trial/'SHA256SUMS')
    if _sha(index) != G1_ARCHIVE or _sha(trial/'plan.json') != G1_PLAN:
        raise ValueError('unrecognised aborted parent window')
    files = {}
    for line in index.read_text().splitlines():
        digest, path = line.split('  ./', 1)
        files[trial/path] = digest
    if (len(files) != 143 or {p for p in trial.rglob('*') if p.is_file()} != set(files) | {index}
            or any(_sha(_file(p)) != digest for p, digest in files.items())):
        raise ValueError('changed G1 terminal archive')
    out = trial/'passive-transition'
    result = json.loads(_file(out/'result.json').read_bytes())
    receiver = json.loads(_file(out/'receiver.json').read_bytes())
    if (result['complete'] is not False or result['restored'] is not True
            or result['receiver_sha256'] != _sha(out/'receiver.json')
            or result['failure'] != 'RuntimeError' or 'trigger' in result
            or receiver['boot_id'] != BOOT or receiver['captures'] != []
            or receiver['before'] != receiver['after'] or receiver['restored'] is not True):
        raise ValueError('G1 receiver exit not established')
    return True


def _prior_mode(trial):
    other, = (TRIALS / name for name in MODE_TRIALS if name != trial.name)
    closed = MODE_TRIALS[trial.name] == 0 and closed_integrity_trial(other)
    for item in (trial, other):
        inv = item/'passive-inventory'
        if (item.is_symlink() or (item/'passive-transition').is_symlink() or
                inv.is_symlink() or ((item/'mode-abort.json').exists() and not (closed and item == other))):
            raise ValueError('redirected or aborted protection trial')
        if inv.exists():
            ready = json.loads(_file(inv/'inventory.json').read_bytes())
            if ready.get('boot') != BOOT or ready.get('serial') != DEVICE or ready.get('idle') is not True:
                raise ValueError('prior inventory did not confirm this receiver')
    if not closed and (other/'passive-transition').exists():
        ack = json.loads(_file(other/'mode-retired.json').read_bytes())
        if ack != _retired_receipt(other):
            raise ValueError('previous parent window has no confirmed retirement')


class TransitionReceiver(rf.Receiver):
    """Bind the existing inventory and idle DMA guards to the powered preflight."""

    def read_dual(self, stage):
        layout = super().read_dual(stage)
        info = (self.out / f'iio-{stage}.txt').read_text()
        if (re.findall(r'^\s*hw_serial: (\S+)$', info, re.M) != [DEVICE]
                or layout['columns'] != [0, 1, 2, 3]):
            raise RuntimeError('unexpected receiver identity or scan order')
        return layout

    def inspect(self, iq):
        super().inspect(iq)
        # The gain read back during automatic gain control can vary.
        expected = dict(zip(rf.ATTRS, ('30720000', '18000000', '2400000000',
                                      'slow_attack', None, '0', 'fdd')))
        if (self.state['scan_before'] != ['0'] * 4 or self.state['buffer_length_before'] != '4096'
                or any(self.state['before'][k] != v for k, v in expected.items() if v is not None)
                or self.state['inventory_dual']['adc_rates'] != [30720000] * 4):
            raise RuntimeError('receiver differs from restored idle profile')


class ModeReceiver(TransitionReceiver):
    """The pinned adapter's final capacity check immediately precedes the single read."""
    before_read = None

    @staticmethod
    def check_idle_layout(layout):
        if (layout['adc_rates'] != [30720000]*4 or any(
                ch['hz'] != 30720000 or ch['bandwidth'] != 18000000 or ch['mode'] != 'slow_attack'
                for ch in layout['inputs'])):
            raise RuntimeError('idle RF paths or gain modes differ')

    def inspect(self, iq):
        super().inspect(iq)
        self.check_idle_layout(self.state['inventory_dual'])

    def capacity(self):
        super().capacity()
        if self.before_read is not None:
            self.before_read()

    def check_idle(self):
        # Read both RF paths again, including the RX1 settings that were never written.
        self.quiet()
        directory = self.out/'postflight'
        directory.mkdir(mode=0o700)
        post = TransitionReceiver(self.remote, self.reference, directory, self.boot_id, dual=True)
        post.phy, post.adc = self.phy, self.adc
        layout = post.read_dual('inventory_dual')
        self.check_idle_layout(layout)
        if self.scan_mask() != ['0']*4 or self.buffer_length() != '4096':
            raise RuntimeError('receiver scan state not restored')
        self.quiet()
        return layout


def _before_connection(trial):
    obs = trial/'observe'
    for path in (obs/'result.json', trial/'observed-3372/result.json', trial/'mode-abort.json',
                 obs/'label-status-boundaries.json', obs/'label-status-parent-retired.json'):
        if path.exists() or path.is_symlink():
            raise RuntimeError('observer already connected, failed or retired')
    announce = _file(obs/'announce-request.json').read_bytes()
    mark = json.loads(announce)
    start = mark['uart_offset']
    with _file(obs/'23121309.uart.bin').open('rb') as stream:
        data = stream.read(65537)
    if (mark.get('serial') != '23121309' or mark.get('text') != ANNOUNCE.decode()
            or type(mark.get('receipt_monotonic_ns')) is not int or type(start) is not int
            or not 0 <= start < len(data) <= 65536 or data.count(MODE_BOOT) != 1
            or data.find(MODE_BOOT) >= start or data.count(ANNOUNCE) != 1
            or not data.startswith(ANNOUNCE, start) or b'[AUDIOCTRL] FAIL ' in data
            or b'[AUDIOCTRL] CONNECTION id=' in data):
        raise RuntimeError('unbound 309 announcement, reset, failure or early connection')
    return dict(announce_sha256=hashlib.sha256(announce).hexdigest(),
                uart_prefix_sha256=hashlib.sha256(data[:start+len(ANNOUNCE)]).hexdigest(),
                announce_monotonic_ns=mark['receipt_monotonic_ns'], uart_offset=start)


def _mode_binding(trial):
    armed = trial/'passive-transition/armed.json'
    receipt = json.loads(_file(armed).read_bytes())
    proof = _mode_preflight(trial)
    if (receipt.get('preflight_sha256') != _sha(trial/'mode-preflight.json')
            or receipt.get('plan_sha256') != proof['plan_sha256']
            or receipt.get('integr_chk_ind') != proof['integr_chk_ind']
            or receipt.get('delay_ns') != MODE_DELAY_NS or receipt.get('boot') != BOOT
            or receipt.get('serial') != DEVICE or receipt.get('complete') is not False
            or receipt.get('restored') is not False):
        raise RuntimeError('unbound parent lease')
    return dict(trial=trial.name, armed_sha256=_sha(armed), plan_sha256=proof['plan_sha256'],
                preflight_sha256=receipt['preflight_sha256'], **_before_connection(trial))


def register_mode_g_start(trial):
    """G owner calls once, just before its normal launch, after the T UART flush."""
    trial = Path(trial).absolute()
    if trial.name not in MODE_TRIALS:
        raise ValueError('not a parent-only trial')
    require_armed(trial)
    target = trial/'observed-3372'
    if target.resolve(strict=True) != target:
        raise ValueError('redirected G observer')
    binding = _mode_binding(trial)
    lease = json.loads((trial/'passive-transition/armed.json').read_bytes())
    began = time.monotonic_ns()
    if not lease['armed_monotonic_ns'] <= binding['announce_monotonic_ns'] <= began or (
            began - binding['announce_monotonic_ns'] > 500_000_000):
        raise RuntimeError('stale announcement at G start')
    return _once(target/'mode-g-start.json', dict(**binding, g_start_monotonic_ns=began,
                                                  g_start_unix_ns=time.time_ns()))


def _mode_trigger(trial, lease):
    start = trial/'observed-3372/mode-g-start.json'
    raw = None
    while time.monotonic_ns() - lease['armed_monotonic_ns'] < 45_000_000_000:
        if any((trial/p).exists() for p in ('mode-abort.json','observe/result.json','observed-3372/result.json')):
            raise RuntimeError('parent observer failed or retired before trigger')
        if start.exists():
            current = _file(start).read_bytes()
            if raw is None:
                raw = current
                marker = json.loads(raw)
                began = marker.pop('g_start_monotonic_ns')
                unix = marker.pop('g_start_unix_ns')
                if (type(began) is not int or type(unix) is not int or marker != _mode_binding(trial)
                        or not lease['armed_monotonic_ns'] <= marker['announce_monotonic_ns'] <= began
                        or began-marker['announce_monotonic_ns'] > 500_000_000
                        or unix < lease['armed_unix_ns']):
                    raise RuntimeError('stale or foreign G launch')
            elif raw != current:
                raise RuntimeError('G launch receipt changed')
            age = time.monotonic_ns() - began
            if not 0 <= age <= MODE_DELAY_NS + MAX_LATE_NS:
                raise RuntimeError('missed G launch window')
            if age >= MODE_DELAY_NS:
                require_armed(trial)
                if marker != _mode_binding(trial):
                    raise RuntimeError('G launch inputs changed')
                now = time.monotonic_ns()
                elapsed = time.time_ns()-unix
                if (not MODE_DELAY_NS <= now-began <= MODE_DELAY_NS + MAX_LATE_NS
                        or not 0 <= elapsed <= MODE_DELAY_NS + MAX_LATE_NS
                        or abs(elapsed-(now-began)) > MAX_LATE_NS):
                    raise RuntimeError('late G launch or clock discontinuity')
                return dict(**marker, g_start_monotonic_ns=began, g_start_unix_ns=unix,
                            g_start_sha256=hashlib.sha256(raw).hexdigest(),
                            request_monotonic_ns=now, age_ns=now-began)
        elif raw is not None:
            raise RuntimeError('G launch receipt disappeared')
        time.sleep(0.01)
    raise TimeoutError('no fresh G launch within the parent window')


def trigger(observe, armed_ns):
    """Check each receipt against flushed bytes. Do not open the UART or wait for START."""
    path = observe / 'label-status-boundaries.json'
    first = None
    while time.monotonic_ns() - armed_ns < 45_000_000_000:
        if (observe / 'result.json').exists():
            raise RuntimeError('309 observer already exited')
        if path.is_file():
            marks = json.loads(path.read_bytes())
            connected = marks['connected']
            announce = json.loads((observe / 'announce-request.json').read_bytes())
            now = time.monotonic_ns()
            age = time.time_ns() - connected['host_unix_ns']
            begin, offset = announce['uart_offset'], connected['uart_offset']
            if ('disconnected' in marks or (first is not None and first != connected)
                    or announce['serial'] != '23121309' or announce['text'] != ANNOUNCE.decode()
                    or not armed_ns <= announce['receipt_monotonic_ns'] <= now
                    or not 0 <= begin < offset < 65536 or not 0 <= age <= DELAY_NS + MAX_LATE_NS):
                raise RuntimeError('stale, disconnected or foreign 309 parent')
            first = connected
            if age >= DELAY_NS:
                with (observe / '23121309.uart.bin').open('rb') as stream:
                    data = stream.read(65536)
                if (not data.startswith(ANNOUNCE, begin)
                        or not re.match(rb'\[AUDIOCTRL\] CONNECTION id=\d+ state=1 reason=0 irq=0\r?\n',
                                        data[offset:])
                        or b'[AUDIOCTRL] CONNECTION id=' in data[offset + 1:]
                        or b'[AUDIOCTRL] FAIL ' in data[offset:]):
                    raise RuntimeError('missing or retired parent in live UART')
                return dict(connected=connected, announcement=announce,
                            age_ns=age, request_monotonic_ns=time.monotonic_ns())
        time.sleep(0.01)
    raise TimeoutError('no fresh 309 connected receipt within 45 s')


def run_window(trial, receiver, iq, *, frozen_sha=None):
    if trial.name in MODE_TRIALS:
        return _mode_window(trial, receiver, iq, frozen_sha)
    observe = trial / 'observe'
    out = receiver.out
    result = dict(scope='one passive ADC window only', boot=BOOT, serial=DEVICE, delay_ns=DELAY_NS,
                  complete=False, restored=False, source_overlap='unverified', sample_loss='unknown',
                  crc_packets_decoded=0, unique_packet_joins=0)
    try:
        plan = trial / 'plan.json'
        if plan.exists():
            result['plan_sha256'] = hashlib.sha256(plan.read_bytes()).hexdigest()
        if trial.name in (CDC1_TRIAL, *MEDIA_TRIALS) and (not frozen_sha or frozen_sha != result.get('plan_sha256')):
            raise RuntimeError('media plan changed after preflight')
        receiver.prepare(iq)
        if observe.exists() or (trial / 'observed-3372').exists():
            raise RuntimeError('board observation preceded receiver readiness')
        result['armed_monotonic_ns'] = time.monotonic_ns()
        result['armed_unix_ns'] = time.time_ns()
        atomic(out / 'armed.json', result)
        result['trigger'] = trigger(observe, result['armed_monotonic_ns'])
        atomic(out / 'trigger.json', result['trigger'])
        if trial.name in (CDC1_TRIAL, *MEDIA_TRIALS) and hashlib.sha256(plan.read_bytes()).hexdigest() != frozen_sha:
            raise RuntimeError('media plan changed after arming')
        if trial.name in MEDIA_TRIALS and (trial/'media-abort.json').exists():
            raise RuntimeError('media observation stopped')
        receiver.capture('transition', rf.DUAL_SAMPLES)
        row, = receiver.state['captures']
        if (not row['complete'] or not row['live_buffer_enabled'] or row['live_mask'] != [1] * 4
                or row['local_bytes'] != 8 * rf.DUAL_SAMPLES or row['summary']['scans'] != rf.DUAL_SAMPLES):
            raise RuntimeError('incomplete shared capture')
        result.update(complete=True, summary=row['summary'],
                      prepare_ns=row['launch_host_monotonic_ns'] - result['trigger']['request_monotonic_ns'])
    except BaseException as exc:
        result['failure'] = type(exc).__name__
        raise
    finally:
        try:
            receiver.restore()
            result['restored'] = receiver.state['restored']
        except BaseException as exc:
            result['restore_failure'] = type(exc).__name__
            raise
        finally:
            receiver.save()
            atomic(out / 'result.json', result)


def _mode_window(trial, receiver, iq, frozen_sha):
    out = trial/'passive-transition'
    if (not isinstance(receiver, ModeReceiver) or receiver.out != out or out.resolve(strict=True) != out
            or receiver.boot_id != BOOT or not receiver.dual or receiver.state['captures']
            or any((out/name).exists() for name in ('armed.json','trigger.json','result.json'))):
        raise ValueError('require a fresh one-shot protection receiver')
    result = dict(scope='one parent-only ADC attempt, no audio, no packet or mode verdict',
                  plan_sha256=frozen_sha, integr_chk_ind=MODE_TRIALS[trial.name],
                  boot=BOOT, serial=DEVICE, delay_ns=MODE_DELAY_NS, complete=False, restored=False,
                  handshake_overlap='unverified', sample_loss='unknown', crc_packets_decoded=0,
                  unique_packet_joins=0)
    try:
        _require_lease()
        _prior_mode(trial)
        if _mode_preflight(trial)['plan_sha256'] != frozen_sha:
            raise RuntimeError('protection inputs changed after preflight')
        result['preflight_sha256'] = _sha(trial/'mode-preflight.json')
        receiver.prepare(iq)
        if (any((trial/p).exists() for p in ('observe','observed-3372','mode-abort.json'))
                or _sha(trial/'plan.json') != frozen_sha):
            raise RuntimeError('prior board activity or changed plan')
        result.update(armed_monotonic_ns=time.monotonic_ns(), armed_unix_ns=time.time_ns())
        _once(out/'armed.json', result)
        armed_sha = _sha(out/'armed.json')
        request = _mode_trigger(trial, result)
        if request['plan_sha256'] != frozen_sha or request['armed_sha256'] != armed_sha:
            raise RuntimeError('armed receiver or plan replaced')
        result['trigger'] = _once(out/'trigger.json', request)

        def before_read():
            # Last local check after the adapter's SSH/idle/DMA prechecks, before iio_readdev.
            if ('prelaunch_monotonic_ns' in result or _sha(trial/'observed-3372/mode-g-start.json')
                    != request['g_start_sha256'] or json.loads(_file(out/'trigger.json').read_bytes()) != request
                    or any(request[k] != v for k, v in _mode_binding(trial).items())):
                raise RuntimeError('parent observations changed before ADC launch')
            result.update(prelaunch_monotonic_ns=time.monotonic_ns(), prelaunch_unix_ns=time.time_ns())

        receiver.before_read = before_read
        receiver.capture('transition', rf.DUAL_SAMPLES)
        row, = receiver.state['captures']
        if (not row['complete'] or not row['live_buffer_enabled'] or row['live_mask'] != [1]*4
                or row['local_bytes'] != 8*rf.DUAL_SAMPLES or row['summary']['scans'] != rf.DUAL_SAMPLES
                or not request['request_monotonic_ns'] <= result['prelaunch_monotonic_ns']
                <= row['launch_host_monotonic_ns'] <= row['return_host_monotonic_ns']
                or _mode_preflight(trial)['plan_sha256'] != frozen_sha
                or _sha(trial/'observed-3372/mode-g-start.json') != request['g_start_sha256']
                or _sha(out/'armed.json') != armed_sha or (trial/'mode-abort.json').exists()):
            raise RuntimeError('incomplete or unbound parent capture')
        result.update(complete=True, summary=row['summary'],
                      prepare_ns=row['launch_host_monotonic_ns']-request['request_monotonic_ns'],
                      timing={k: row[k] for k in ('launch_host_monotonic_ns','return_host_monotonic_ns',
                              'receiver_begin_s','first_output_seen_s','receiver_end_s','first_output_delay_s')})
    except BaseException as exc:
        result['failure'] = type(exc).__name__
        raise
    finally:
        receiver.before_read = None
        try:
            receiver.restore()
            if receiver.state['mutated']:
                if not receiver.state['restored']:
                    raise RuntimeError('receiver did not restore')
                result['idle_dual'] = receiver.check_idle()
                result['restored'] = True
        except BaseException as exc:
            result['restore_failure'] = type(exc).__name__
            raise
        finally:
            receiver.save()
            result['receiver_sha256'] = _sha(out/'receiver.json')
            _once(out/'result.json', result)


MEDIA_TRIAL = 'hi3372-media-stages-20261217'
MEDIA_TRIALS = (MEDIA_TRIAL, 'hi3372-media-ac2-20261217', 'hi3372-media-guard-20261217',
                'hi3372-media-receipt-20261217', 'hi3372-rx-label-20261228',
                'hi3372-member-events-20261228','hi3372-ac2-order-20261228')


def _media_plan(plan):
    from hi3372_peer import media_observe as media
    trial = next((t for t in (media.TRIAL, media.AC2, media.GUARD, media.RECEIPT, media.RX_LABEL,media.MEMBER,media.ORDER)
                  if t.name == plan.get('ws63_trial')), None)
    if trial is None:
        raise ValueError('unknown protected media profile')
    if (plan.get('ws63_trial') != trial.name or plan != json.loads((trial/'plan.json').read_bytes())):
        raise ValueError('unexpected encrypted media plan')
    if trial == media.RX_LABEL and (type(plan.get('media_stages_version')) is not int or
                                    plan['media_stages_version'] != 5 or 'rf_selection_sha256' in plan):
        raise ValueError('RX label requires stage 5 without a comparison selection')
    media.plan(trial)
    check_auxiliary(plan, required=True)


def check_window(plan):
    """Keep the endpoint replay separate from one optional external measurement."""
    if 'media_stages_version' in plan or plan.get('ws63_trial') in MEDIA_TRIALS:
        _media_plan(plan)
        return
    if 'parent_protection_version' in plan or plan.get('ws63_trial') in MODE_TRIALS:
        _mode_plan(plan)
        return
    from coupler_rf import FANGGE_VENDOR_MEDIA_PARKED_PAIR
    if 'ccm_dual_version' in plan or plan.get('ws63_trial') == CDC1_TRIAL:
        if (type(plan.get('ccm_dual_version')) is not int or plan['ccm_dual_version'] != 1
                or plan.get('ws63_trial') != CDC1_TRIAL or 'tx_wire_version' in plan
                or 'parked_ingress' in plan):
            raise ValueError('mixed or unknown CDC1 profile')
        from hi3372_peer.observe_309 import check_ccm_dual_plan
        check_ccm_dual_plan(plan)
        check_auxiliary(plan, required=True)
        return
    if 'tx_wire_version' in plan:
        from hi3372_peer.observe_309 import check_tx_wire_plan
        check_tx_wire_plan(plan)
        return
    if ((plan.get('ws63_signed'), plan.get('ws63_package')) != FANGGE_VENDOR_MEDIA_PARKED_PAIR or
            plan.get('role_order') != 'FangGe G / WS63 23121309 T' or
            plan.get('rounds') != 1 or plan.get('retry') != 0 or
            plan.get('fault_group') is not True or plan.get('parked_ingress') is not True):
        raise ValueError('not the single FAULT / PARKED trial')
    check_auxiliary(plan)


def check_auxiliary(plan, *, required=False):
    aux = plan.get('passive_iq_auxiliary')
    fields = dict(enabled_if_ready=True, scans=rf.DUAL_SAMPLES, attempts=1, repeat=0,
                  channels=['RX1 antenna','RX2 309 coupler'], center_hz=2441000000,
                  rate=16000000, bandwidth_hz=10000000)
    if required:
        fields.update(required_before_boot=True, trigger_delay_ns=DELAY_NS, boot=BOOT, serial=DEVICE)
    if not isinstance(aux, dict) or any(type(aux.get(k)) is not type(v) or aux[k] != v for k, v in fields.items()):
        raise ValueError('unapproved ADC window')


def requires_receiver(trial, plan):
    """Bind the CDC1 directory in both directions; FAULT/PARKED remains optional."""
    check_window(plan)
    if trial.name in MODE_TRIALS or 'parent_protection_version' in plan:
        if (trial.name not in MODE_TRIALS or trial != TRIALS/trial.name or trial.resolve() != trial
                or plan.get('ws63_trial') != trial.name or (trial/'plan.json').is_symlink()):
            raise ValueError('wrong protection observation directory')
        return True
    if trial.name in MEDIA_TRIALS or 'media_stages_version' in plan:
        if (trial.name not in MEDIA_TRIALS or trial != TRIALS/trial.name or trial.resolve() != trial or
                plan.get('ws63_trial') != trial.name or (trial/'plan.json').is_symlink()
                or (trial/'media-abort.json').exists()):
            raise ValueError('wrong or retired media observation')
        return True
    if trial.name == CDC1_TRIAL or 'ccm_dual_version' in plan:
        if (trial != TRIALS / CDC1_TRIAL or trial.resolve() != trial or
                plan.get('ws63_trial') != CDC1_TRIAL or (trial/'plan.json').is_symlink()):
            raise ValueError('wrong CDC1 observation directory')
        return True
    return 'tx_wire_version' in plan


def require_armed(trial):
    """Check immediately before each observer starts. A stale receipt alone cannot arm a board."""
    trial = Path(trial).absolute()
    out = trial / 'passive-transition'
    raw = (trial / 'plan.json').read_bytes()
    plan = json.loads(raw)
    required = requires_receiver(trial, plan)
    if trial.name in MEDIA_TRIALS[:-1]:
        raise ValueError('retired receiver window')
    if trial.name in (CDC1_TRIAL, *MEDIA_TRIALS) and (out.is_symlink() or (out/'armed.json').is_symlink()):
        raise ValueError('redirected CDC1 receiver lease')
    row = json.loads((out / 'armed.json').read_bytes())
    if trial.name in MODE_TRIALS:
        _file(out/'armed.json')
        _mode_preflight(trial)
        if (row.get('delay_ns') != MODE_DELAY_NS or row.get('integr_chk_ind') != MODE_TRIALS[trial.name]
                or row.get('preflight_sha256') != _sha(trial/'mode-preflight.json')
                or (trial/'mode-abort.json').exists()):
            raise ValueError('foreign or cancelled protection lease')
    now = time.monotonic_ns()
    if (plan.get('ws63_trial') != trial.name or not required or
            (trial.name in (CDC1_TRIAL, *MEDIA_TRIALS) and row.get('delay_ns') != DELAY_NS) or
            not 0 <= now - row['armed_monotonic_ns'] < 40_000_000_000 or
            not 0 <= time.time_ns() - row['armed_unix_ns'] < 40_000_000_000 or
            row.get('plan_sha256') != hashlib.sha256(raw).hexdigest() or
            row.get('boot') != BOOT or row.get('serial') != DEVICE or
            row.get('complete') is not False or row.get('restored') is not False or
            (out/'trigger.json').exists() or (out/'result.json').exists()):
        raise ValueError('expired or foreign dual receiver receipt')
    _require_lease()


def _require_lease():
    with PROFILE.open('rb') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        raise ValueError('dual receiver no longer holds the measurement lease')


def operator_login(known, socket):
    """Let OpenSSH obtain operator authentication directly. Never read credentials here."""
    subprocess.run(['ssh', '-F', '/dev/null', '-T', '-M', '-fN', '-S', socket,
                    '-o', 'ClearAllForwardings=yes', '-o', 'ControlPersist=300',
                    '-o', 'ConnectTimeout=12', '-o', 'ConnectionAttempts=1',
                    '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
                    '-o', 'UserKnownHostsFile=' + str(known), '-o', 'GlobalKnownHostsFile=/dev/null',
                    '-o', 'NumberOfPasswordPrompts=1', '-o', 'PreferredAuthentications=password',
                    'root@' + HOST], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('--reference-tool', type=Path, default=REFERENCE)
    auth = parser.add_mutually_exclusive_group(required=True)
    auth.add_argument('--identity', type=Path)
    auth.add_argument('--operator-login', action='store_true', help='one interactive OEM SSH login, no access changes')
    parser.add_argument('--inventory-only', action='store_true', help='read-only preflight before arming either board')
    parser.add_argument('--parent-protection', action='store_true', help='explicit single no-audio parent trial')
    args = parser.parse_args()
    trial = args.trial.resolve(strict=True)
    if args.parent_protection != (trial.name in MODE_TRIALS) or (
            args.parent_protection and args.trial.absolute() != trial):
        parser.error('parent profile requires the explicit option and original directory')
    if (trial.parent != TRIALS or not trial.is_dir() or (trial / 'observe').exists()
            or (trial / 'observed-3372').exists()):
        parser.error('require a new audio trial before starting the observers')
    frozen = (trial / 'plan.json').read_bytes()
    freeze = json.loads(frozen)
    required = requires_receiver(trial, freeze)
    if required and freeze.get('ws63_trial') != trial.name:
        parser.error('wrong observation directory')
    gate = None
    if args.parent_protection:
        _prior_mode(trial)
        if not args.inventory_only:
            gate = _mode_preflight(trial)
    elif trial.name in MEDIA_TRIALS:
        from hi3372_peer import media_observe as media
        if trial != media.ORDER:
            raise ValueError('sealed media run is replay only')
        media.prior(trial)
        media.no_abort(trial)
        if not args.inventory_only:
            media.order.t_receipt(media)
            gate = media.static_check(trial)
            media.board_inputs(trial, media.plan(trial) | media.prior(trial) | media.g_install(trial))
    elif required and not args.inventory_only:
        # Check the real FangGe command file before opening the receiver session.
        sys.path.insert(0, str(HERE / 'hi3372_peer'))
        from observe_3372 import check_live_tcl
        gate = check_live_tcl(trial / 'observed-3372')
    out = trial / ('passive-inventory' if args.inventory_only else 'passive-transition')
    out.mkdir(mode=0o700, exist_ok=False)
    if gate is not None:
        atomic(out/('mode-preflight.json' if args.parent_protection else 'tcl-preflight.json'), gate)
    with PROFILE.open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.parent_protection and not args.inventory_only:
            _prior_mode(trial)
        source = pinned(PROFILE, PROFILE_SHA)
        plan = json.loads(source)
        if plan['dual_iq'] != rf.DUAL_PROFILE:
            raise ValueError('dual profile mismatch')
        ref = rf.reference_module(args.reference_tool)
        (out / 'plan.json').write_bytes(source)
        (out / 'reference.executed.py').write_bytes(ref._ws63_pinned_source)
        (out / 'adapter.executed.py').write_bytes(Path(rf.__file__).read_bytes())
        (out / 'trigger.executed.py').write_bytes(Path(__file__).read_bytes())
        known = out / 'known_hosts'
        known.write_bytes(pinned(POWERED / 'known_hosts-current', HOSTS_SHA))
        opts = SimpleNamespace(host=HOST, known_hosts=known,
                               identity=args.identity.resolve(strict=True) if args.identity else Path('/dev/null'))
        with tempfile.TemporaryDirectory(prefix='ws63-e310-') as tmp:
            socket = tmp + '/ctl'
            remote = rf.Remote(ref, opts, out, socket)
            remote.base[1:1] = ['-o', 'GlobalKnownHostsFile=/dev/null', '-o', 'UpdateHostKeys=no',
                                '-o', 'PreferredAuthentications=publickey', '-o', 'ConnectionAttempts=1']
            try:
                if args.operator_login:
                    operator_login(known, socket)
                    # Only this fresh master may carry requests. If lost, fail closed.
                    remote.base[1:1] = ['-o', 'ControlMaster=no', '-o', 'ProxyCommand=false']
                receiver_class = ModeReceiver if args.parent_protection else TransitionReceiver
                receiver = receiver_class(remote, ref, out, BOOT, dual=True)
                if args.inventory_only:
                    receiver.inspect(plan['iq'])
                    atomic(out/'inventory.json', dict(boot=BOOT, serial=DEVICE, idle=True,
                            inspected_unix_ns=time.time_ns(), layout=receiver.state['inventory_dual']))
                else:
                    run_window(trial, receiver, plan['iq'], frozen_sha=hashlib.sha256(frozen).hexdigest())
            finally:
                if not remote.pending and Path(socket).exists():
                    subprocess.run(['ssh', '-F', '/dev/null', '-S', socket, '-O', 'exit', 'root@' + HOST],
                                   check=True)


if __name__ == '__main__':
    main()
