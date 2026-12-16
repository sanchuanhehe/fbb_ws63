#!/usr/bin/env python3
"""One E310 shared RX1/RX2 window triggered by observe_309's live parent receipt.

Start before both observers.  Only the existing observers own the two boards.
Host receipts schedule sampling; they cannot establish RF packet or source identity.
"""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

import passive_rx2 as rf

HERE = Path(__file__).resolve().parent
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


def pinned(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('receiver pin changed: ' + path.name)
    return data


def atomic(path, record):
    tmp = path.with_suffix('.tmp')
    rf.dump(tmp, record)
    tmp.replace(path)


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
    observe = trial / 'observe'
    out = receiver.out
    result = dict(scope='one passive ADC window only', boot=BOOT, serial=DEVICE, delay_ns=DELAY_NS,
                  complete=False, restored=False, source_overlap='unverified', sample_loss='unknown',
                  crc_packets_decoded=0, unique_packet_joins=0)
    try:
        plan = trial / 'plan.json'
        if plan.exists():
            result['plan_sha256'] = hashlib.sha256(plan.read_bytes()).hexdigest()
        if trial.name == CDC1_TRIAL and (not frozen_sha or frozen_sha != result.get('plan_sha256')):
            raise RuntimeError('CDC1 changed after preflight')
        receiver.prepare(iq)
        if observe.exists() or (trial / 'observed-3372').exists():
            raise RuntimeError('board observation preceded receiver readiness')
        result['armed_monotonic_ns'] = time.monotonic_ns()
        result['armed_unix_ns'] = time.time_ns()
        atomic(out / 'armed.json', result)
        result['trigger'] = trigger(observe, result['armed_monotonic_ns'])
        atomic(out / 'trigger.json', result['trigger'])
        if trial.name == CDC1_TRIAL and hashlib.sha256(plan.read_bytes()).hexdigest() != frozen_sha:
            raise RuntimeError('CDC1 changed after arming')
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


def check_window(plan):
    """Keep the endpoint replay separate from one optional external measurement."""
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
    if trial.name == CDC1_TRIAL or 'ccm_dual_version' in plan:
        if (trial != TRIALS / CDC1_TRIAL or trial.resolve() != trial or
                plan.get('ws63_trial') != CDC1_TRIAL or (trial/'plan.json').is_symlink()):
            raise ValueError('wrong CDC1 observation directory')
        return True
    return 'tx_wire_version' in plan


def require_armed(trial):
    """Check immediately before each observer starts. A stale receipt alone cannot arm a board."""
    out = trial / 'passive-transition'
    raw = (trial / 'plan.json').read_bytes()
    plan = json.loads(raw)
    required = requires_receiver(trial, plan)
    if trial.name == CDC1_TRIAL and (out.is_symlink() or (out/'armed.json').is_symlink()):
        raise ValueError('redirected CDC1 receiver lease')
    row = json.loads((out / 'armed.json').read_bytes())
    now = time.monotonic_ns()
    if (plan.get('ws63_trial') != trial.name or not required or
            (trial.name == CDC1_TRIAL and row.get('delay_ns') != DELAY_NS) or
            not 0 <= now - row['armed_monotonic_ns'] < 40_000_000_000 or
            not 0 <= time.time_ns() - row['armed_unix_ns'] < 40_000_000_000 or
            row.get('plan_sha256') != hashlib.sha256(raw).hexdigest() or
            row.get('boot') != BOOT or row.get('serial') != DEVICE or
            row.get('complete') is not False or row.get('restored') is not False or
            (out/'trigger.json').exists() or (out/'result.json').exists()):
        raise ValueError('expired or foreign dual receiver receipt')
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
    args = parser.parse_args()
    trial = args.trial.resolve(strict=True)
    if (trial.parent != TRIALS or not trial.is_dir() or (trial / 'observe').exists()
            or (trial / 'observed-3372').exists()):
        parser.error('require a new audio trial before starting the observers')
    frozen = (trial / 'plan.json').read_bytes()
    freeze = json.loads(frozen)
    required = requires_receiver(trial, freeze)
    if required and freeze.get('ws63_trial') != trial.name:
        parser.error('wrong observation directory')
    gate = None
    if required and not args.inventory_only:
        # Check the real FangGe command file before opening the receiver session.
        sys.path.insert(0, str(HERE / 'hi3372_peer'))
        from observe_3372 import check_live_tcl
        gate = check_live_tcl(trial / 'observed-3372')
    out = trial / ('passive-inventory' if args.inventory_only else 'passive-transition')
    out.mkdir(mode=0o700, exist_ok=False)
    if gate is not None:
        atomic(out/'tcl-preflight.json', gate)
    with PROFILE.open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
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
                receiver = TransitionReceiver(remote, ref, out, BOOT, dual=True)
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
