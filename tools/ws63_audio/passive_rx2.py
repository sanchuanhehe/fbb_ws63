#!/usr/bin/env python3
"""Receiver-only adapter for the existing, pinned OEM E310 RX2 collector.

No WS63 port, AT command, image loading, reset, packet verdict or role control.
The caller owns normal IOB orchestration and supplies an already booted OEM
receiver. Keep the qualified reference tree read-only.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
import uuid

REFERENCE_SHA256 = '6d6775b41831f87517355501b086acd446b242be4026bc7f36db58f309188d7f'
KERNEL = '5.15.0-175882-ge14e351533f9-dirty'
ATTRS = ('in_voltage_sampling_frequency', 'in_voltage_rf_bandwidth',
         'out_altvoltage0_RX_LO_frequency', 'in_voltage1_gain_control_mode',
         'in_voltage1_hardwaregain', 'out_altvoltage1_TX_LO_powerdown', 'ensm_mode')


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def capture_parameters(label, samples):
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,40}', label):
        raise ValueError('one bounded capture label required')
    if type(samples) is not int or samples not in (1048576, 8388608):
        raise ValueError('use frozen control/media sample counts')


def reference_module(path):
    path = Path(path)
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != REFERENCE_SHA256:
        raise ValueError('unreviewed receiver reference; refuse to import')
    spec = importlib.util.spec_from_file_location('ws63_rx2_reference', path)
    module = importlib.util.module_from_spec(spec)
    # Execute precisely the bytes just hashed; no second read or __pycache__
    # writes in the other session's read-only reference tree. Not __main__.
    exec(compile(source, str(path), 'exec'), module.__dict__)
    module._ws63_pinned_source = source
    return module


class Remote:
    """Reuse reference SSH arguments; retain a live command instead of killing it.

    Synchronous commands have no invented observation timeout/retry. A host tool
    can yield and poll this same process. If interrupted, pending-process.json
    remains nonterminal; caller must not retune, restore or start another capture.
    """
    def __init__(self, reference, args, output, socket):
        self.out = Path(output)
        self.base = reference.Remote(args, self.out, socket).base
        self.pending = False

    def run(self, command, *, check=True, stdout=None):
        if self.pending:
            raise RuntimeError('previous SSH process not terminal; no new command')
        process = subprocess.Popen(self.base + [command], stdout=stdout or subprocess.PIPE,
                                   stderr=subprocess.PIPE)
        self.pending = True
        record = dict(pid=process.pid, command=command, begin_unix_ns=time.time_ns(),
                      terminal=False, stdout_file=stdout.name if stdout else None)
        dump(self.out/'pending-process.json', record)
        # communicate() without a timeout never kills an unobserved remote job.
        data, error = process.communicate()
        self.pending = False
        record.update(terminal=True, status=process.returncode, end_unix_ns=time.time_ns(),
                      stdout=data.decode(errors='replace') if data is not None else None,
                      stderr=error.decode(errors='replace'))
        dump(self.out/'pending-process.json', record)
        with (self.out/'ssh.jsonl').open('a') as stream:
            stream.write(json.dumps(record) + '\n')
        result = subprocess.CompletedProcess(self.base + [command], process.returncode, data, error)
        if check and result.returncode:
            raise RuntimeError(f'receiver SSH command failed: {process.returncode}')
        return result

    def text(self, command):
        return self.run(command).stdout.decode().strip()


class Receiver:
    def __init__(self, remote, reference, output, boot_id, *, prearmed_train=False):
        if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', boot_id):
            raise ValueError('fresh, explicit OEM boot ID required')
        if type(prearmed_train) is not bool:
            raise ValueError('typed prearmed receiver-only mode required')
        self.remote, self.reference, self.out, self.boot_id = remote, reference, Path(output), boot_id
        self.state = dict(version=1, boot_id=boot_id, configured=False, mutated=False,
                          restored=False, captures=[], RF_packets_decoded=0,
                          exact_TX_RF_RX_joins=0, scope='passive RX2 only; no normal IOB verdict')
        if prearmed_train:self.state.update(prearmed_train_version=1,capture_capacity=18)
        self.saved = None
        self.phy = self.adc = self.dds = self.debug = None
        self.namespace = uuid.uuid4().hex

    def save(self):
        dump(self.out/'receiver.json', self.state)

    def fence(self):
        if self.remote.pending:
            raise RuntimeError('live/unobserved SSH job; do not change receiver')
        if self.remote.text('cat /proc/sys/kernel/random/boot_id') != self.boot_id:
            raise RuntimeError('receiver rebooted; do not restore stale configuration')
        self.remote.run('test ! -e /sys/bus/platform/devices/400a0000.radio/packet')

    def quiet(self):
        self.fence()
        if (self.remote.text(f'cat {self.debug}/loopback') != '0' or
                self.remote.text(f'cat {self.debug}/adi,2rx-2tx-mode-enable') != '1'):
            raise RuntimeError('external RF/RX2 mode changed; do not touch another owner')
        for path in (self.adc, self.dds):
            self.remote.run(f'test "$(cat {path}/buffer/enable)" = 0')
        values = self.remote.text(f'cat {self.dds}/out_altvoltage*_scale').split()
        if not values or any(float(value) for value in values):
            raise RuntimeError('DDS active or unknown; refuse receiver handoff')

    def read_attrs(self):
        return {key: self.remote.text(f'cat {self.phy}/{key}') for key in ATTRS}

    def idle_guard(self):
        # Bind each mutation to this boot and idle DMA, not just the earlier
        # inventory. This is a fail-closed shell guard, not an atomic kernel
        # owner lock; external exclusive ownership is still a prerequisite.
        return (f'test "$(cat /proc/sys/kernel/random/boot_id)" = {shlex.quote(self.boot_id)} && '
                'test ! -e /sys/bus/platform/devices/400a0000.radio/packet && '
                f'test "$(cat {self.adc}/buffer/enable)" = 0 && '
                f'test "$(cat {self.dds}/buffer/enable)" = 0 && ')

    def write_attr(self, key, value):
        assert key in ATTRS
        self.remote.run(self.idle_guard() + f'printf %s {shlex.quote(str(value))} > {self.phy}/{key}')

    def prepare(self, iq):
        if self.saved is not None:
            raise RuntimeError('receiver already prepared; no implicit reconfiguration')
        # This adapter implements only the pre-registered first RF experiment.
        expected = dict(center_hz=2441000000, sample_hz=16000000,
                        analog_bandwidth_hz=10000000, manual_gain_db=0)
        if any(type(iq.get(k)) is not int or iq[k] != v for k, v in expected.items()):
            raise ValueError('receiver configuration differs from frozen coupler plan')
        self.fence()
        if self.remote.text('uname -r') != KERNEL:
            raise RuntimeError('qualified OEM RX2 kernel required; no image switching here')
        listing = self.remote.text('for d in /sys/bus/iio/devices/iio:device*; do '
                                   'printf "%s " "$d"; cat "$d/name"; done')
        devices = {}
        for line in listing.splitlines():
            path, name = line.split()
            if not re.fullmatch(r'/sys/bus/iio/devices/iio:device\d+', path) or name in devices:
                raise RuntimeError('ambiguous IIO inventory')
            devices[name] = path
        self.phy, self.adc, self.dds = (devices[k] for k in
            ('ad9361-phy', 'cf-ad9361-lpc', 'cf-ad9361-dds-core-lpc'))
        self.debug = '/sys/kernel/debug/iio/' + Path(self.phy).name
        clocks = self.remote.text('cat /sys/kernel/debug/clk/clk_summary')
        (self.out/'clocks-before.txt').write_text(clocks + '\n')
        reference = re.search(r'spi0\.0-rx_refclk\s+\d+\s+\d+\s+\d+\s+(\d+)', clocks)
        if not reference or int(reference[1]) != 80000000:
            raise RuntimeError('unqualified RFPLL reference')
        self.quiet()
        for channel in (2, 3):
            if self.remote.text(f'cat {self.adc}/scan_elements/in_voltage{channel}_type') != 'le:S12/16>>0':
                raise RuntimeError('RX2 ADC format mismatch')
        self.saved = self.read_attrs()
        self.state.update(before=self.saved, inventory=devices, configuration=expected, mutated=True)
        self.save()  # Persist recovery data BEFORE the first write.
        for key, value in (('out_altvoltage1_TX_LO_powerdown', 1),
                           ('in_voltage_sampling_frequency', iq['sample_hz']),
                           ('in_voltage_rf_bandwidth', iq['analog_bandwidth_hz']),
                           ('in_voltage1_gain_control_mode', 'manual'),
                           ('in_voltage1_hardwaregain', iq['manual_gain_db']),
                           ('out_altvoltage0_RX_LO_frequency', iq['center_hz']), ('ensm_mode', 'fdd')):
            self.write_attr(key, value)
        self.state['actual'] = self.read_attrs()
        self.require_configuration()
        self.state['configured'] = True
        self.save()

    def require_configuration(self):
        actual, iq = self.state['actual'], self.state['configuration']
        if not (abs(int(actual['out_altvoltage0_RX_LO_frequency'])-iq['center_hz']) <= 4 and
                int(actual['in_voltage_sampling_frequency']) == iq['sample_hz'] and
                int(actual['in_voltage_rf_bandwidth']) == iq['analog_bandwidth_hz'] and
                actual['in_voltage1_gain_control_mode'] == 'manual' and
                float(actual['in_voltage1_hardwaregain'].split()[0]) == 0 and
                actual['out_altvoltage1_TX_LO_powerdown'] == '1' and actual['ensm_mode'] == 'fdd'):
            raise RuntimeError('actual receiver configuration mismatch')

    def capture(self, label, samples):
        capture_parameters(label, samples)
        if not self.state['configured'] or self.state['restored']:
            raise RuntimeError('receiver not configured')
        if len(self.state['captures']) >= self.state.get('capture_capacity',4) or any(c['label'] == label for c in self.state['captures']):
            raise ValueError('capture count/unique-label bound; never retry a failed label')
        self.quiet()
        self.state['actual'] = self.read_attrs()
        self.require_configuration()
        path = f'/tmp/ws63-pcm-rx2-{self.namespace}-{label}.iq16'
        local = self.out/(label + '.iq16')
        if local.exists():
            raise FileExistsError(local)
        record = dict(label=label, samples_requested=samples, remote_path=path,
                      local_path=str(local), remote_deleted=False, complete=False)
        self.state['captures'].append(record)
        self.save()
        # Adapt reference Remote.capture: same RX2 DMA primitive, but retain the
        # remote original until full download AND native ADC format validation.
        record['launch_host_monotonic_ns']=time.monotonic_ns()
        self.save()
        # A live HOST launch notification, never a source-generation/ADC-start
        # assertion. The SSH startup and inter-capture gaps remain measurable.
        if label=='prearm-00' and self.state.get('prearmed_train_version')==1:
            print(f'RX2_TRAIN_LAUNCH host_monotonic_ns={record["launch_host_monotonic_ns"]}',flush=True)
        result = self.remote.run(self.idle_guard() + f'test ! -e {shlex.quote(path)} && iio_readdev -T 5000 '
            f'-b 65536 -s {samples} cf-ad9361-lpc voltage2 voltage3 > {shlex.quote(path)}', check=False)
        record['return_host_monotonic_ns']=time.monotonic_ns()
        record['capture_exit'] = result.returncode
        self.save()
        with local.open('xb') as stream:
            download = self.remote.run('cat '+shlex.quote(path), check=False, stdout=stream)
        record.update(download_exit=download.returncode, local_bytes=local.stat().st_size)
        self.save()
        if result.returncode or download.returncode or local.stat().st_size != samples*4:
            raise RuntimeError('incomplete RX2 capture: local partial and remote original retained')
        record['summary'] = self.reference.summarize(local, self.state['configuration']['sample_hz'])
        record['complete'] = True
        self.save()
        self.remote.run('rm -- '+shlex.quote(path))
        record['remote_deleted'] = True
        self.save()
        return local

    def capture_train(self):
        """Fixed16 qualified-size chunks, before normal-IOB reset/capture.

        Same single32MiB remote file at a time; bounded512MiB host evidence.
        Download/guards/SSH create gaps. Not continuous capture, source activity,
        a shared clock or all-hop coverage. Failure stops, never repeats a chunk.
        Only this thread/process may own the receiver until it returns.
        """
        if (self.state.get('prearmed_train_version')!=1 or
            self.state.get('train_started') or
            [c['label'] for c in self.state['captures']]!=['pre'] or
            not self.state['captures'][0]['complete']):
            raise ValueError('explicit fresh precontrol and unused prearmed mode required')
        self.state.update(train_started=True,train_chunks=16,train_samples_per_chunk=8388608,
            train_begin_host_monotonic_ns=time.monotonic_ns(),continuous_capture=False,
            source_active_proven=False)
        self.save()
        try:
            for i in range(16):self.capture(f'prearm-{i:02d}',8388608)
        except BaseException as error:
            self.state['train_error']=repr(error)
            raise
        finally:
            self.state['train_end_host_monotonic_ns']=time.monotonic_ns()
            self.save()

    def restore(self):
        if not self.state['mutated'] or self.state['restored']:
            return
        self.quiet()  # A stale boot or still-active DMA must NOT be overwritten.
        for key in ATTRS:
            if key == 'in_voltage1_hardwaregain' and self.saved['in_voltage1_gain_control_mode'] != 'manual':
                continue
            value = self.saved[key].split()[0] if key.endswith('hardwaregain') else self.saved[key]
            self.write_attr(key, value)
        self.state['after'] = self.read_attrs()
        keys = [k for k in ATTRS if k != 'in_voltage1_hardwaregain' or
                self.saved['in_voltage1_gain_control_mode'] == 'manual']
        self.state['restored'] = all(self.state['after'][k] == self.saved[k] for k in keys)
        self.save()
        if not self.state['restored']:
            raise RuntimeError('receiver restoration mismatch')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-tool', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--identity', type=Path, required=True)
    parser.add_argument('--known-hosts', type=Path, required=True)
    parser.add_argument('--host', default='192.168.5.210')
    parser.add_argument('--boot-id', required=True, help='fresh OEM receiver boot, not historical production boot')
    parser.add_argument('--label')
    parser.add_argument('--samples', type=int, choices=(1048576, 8388608))
    parser.add_argument('--prearmed-train',action='store_true',help='fixed precontrol,16x0.524288s chunks,postcontrol; launch before normal IOB campaign, no UART/source control')
    args = parser.parse_args()
    if args.prearmed_train:
        if args.label is not None or args.samples is not None:parser.error('train and single capture are separate modes')
    elif args.label is None or args.samples is None:parser.error('single capture requires label and samples')
    else:capture_parameters(args.label, args.samples)
    reference = reference_module(args.reference_tool)
    plan_source = args.plan.read_bytes()
    plan = json.loads(plan_source)
    if args.prearmed_train and plan.get('prearmed_train')!=dict(version=1,chunks=16,samples_per_chunk=8388608,start_before_campaign=True):
        raise ValueError('frozen prearmed receiver plan required')
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'reference.executed.py').write_bytes(reference._ws63_pinned_source)
    (args.output/'adapter.executed.py').write_bytes(Path(__file__).read_bytes())
    (args.output/'plan.json').write_bytes(plan_source)
    # SSH control socket uses a short private /tmp name, never a long artifact path.
    socket = '/tmp/ws63-rx2-' + uuid.uuid4().hex
    receiver = Receiver(Remote(reference, args, args.output, socket), reference, args.output, args.boot_id,prearmed_train=args.prearmed_train)
    try:
        receiver.prepare(plan['iq'])
        if args.prearmed_train:
            receiver.capture('pre',1048576)
            receiver.capture_train()
            receiver.capture('post',1048576)
        else:receiver.capture(args.label, args.samples)
    except BaseException as error:
        receiver.state['error'] = repr(error)
        raise
    finally:
        try:
            receiver.restore()
        except BaseException as error:
            receiver.state['restore_error'] = repr(error)
            receiver.save()
            raise
        receiver.save()


if __name__ == '__main__':
    main()
