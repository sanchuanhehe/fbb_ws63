#!/usr/bin/env python3
"""Receiver-only adapter for the pinned OEM E310 RX2 or shared RX1/RX2 ADC.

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
import shutil
import subprocess
import time
import uuid

REFERENCE_SHA256 = '6d6775b41831f87517355501b086acd446b242be4026bc7f36db58f309188d7f'
KERNEL = '5.15.0-175882-ge14e351533f9-dirty'
DUAL_SAMPLES = 33554432
DUAL_BYTES = 8 * DUAL_SAMPLES
DUAL_PROFILE = dict(version=1, mode='dual-transition', samples=DUAL_SAMPLES,
                    antenna='RX1', coupler='RX2', rx1_gain_mode='slow_attack',
                    rx2_gain_mode='manual', port='B_BALANCED')
ATTRS = ('in_voltage_sampling_frequency', 'in_voltage_rf_bandwidth',
         'out_altvoltage0_RX_LO_frequency', 'in_voltage1_gain_control_mode',
         'in_voltage1_hardwaregain', 'out_altvoltage1_TX_LO_powerdown', 'ensm_mode')


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def dual_inventory(text, phy, adc):
    """Parse the current local iio_info, not an assumed channel argument order."""
    def one(pattern, data):
        matches = re.findall(pattern, data, re.M)
        if len(matches) != 1:
            raise ValueError('missing or ambiguous dual IIO field: '+pattern)
        return matches[0]

    def device(path, name):
        line = '\t'+Path(path).name+': '+name
        one('^'+re.escape(line)+r'(?: \(buffer capable\))?$', text)
        return re.split(r'^\t[^\t ]', text.split(line, 1)[1], maxsplit=1, flags=re.M)[0]

    def attr(block, key):
        return one(r'^\s*attr +\d+: '+key+r' value: (.+)$', block)

    if one(r'^\s*hw_model: (.+)$', text) != 'Analog Devices ANTSDR Rev.C (Z7020-AD9361)':
        raise ValueError('unqualified receiver model')
    source = device(phy, 'ad9361-phy')
    inputs = []
    for i in range(2):
        channel = one(r'^\t{3}voltage'+str(i)+r': +\(input\)$', source)
        block = re.split(r'^\t{3}[\w-]+: +\(|^\t{2}\S', source.split(channel, 1)[1], maxsplit=1, flags=re.M)[0]
        gain = attr(block,'hardwaregain')
        if attr(block,'rf_port_select') != 'B_BALANCED' or not re.fullmatch(r'-?\d+(?:\.\d+)? dB',gain):
            raise ValueError('dual RF port or gain readback')
        inputs.append(dict(port='B_BALANCED', mode=attr(block,'gain_control_mode'), gain_db=float(gain.split()[0]),
                           hz=int(attr(block,'sampling_frequency')), bandwidth=int(attr(block,'rf_bandwidth'))))
    if inputs[0]['mode'] != DUAL_PROFILE['rx1_gain_mode']:
        raise ValueError('unexpected RX1 gain control; do not change it automatically')
    capture = device(adc, 'cf-ad9361-lpc')
    scans = re.findall(r'^\s*voltage(\d+): +\(input, index: (\d+), format: ([^)]+)\)$', capture, re.M)
    adc_rates = [int(attr(part, 'sampling_frequency')) for part in
                 re.split(r'^\t{3}voltage\d+: +\(input,', capture, flags=re.M)[1:]]
    if (one(r'^\s*(\d+) channels found:$', capture) != '4' or
            len(adc_rates)!=4 or attr(capture,'sync_start_enable')!='disarm' or
            attr(capture,'length_align_bytes') != '8' or len(scans)!=4 or
            sorted(c for c,_,_ in scans) != list('0123') or sorted(i for _,i,_ in scans) != list('0123') or
            any(fmt!='le:S12/16>>0' for _,_,fmt in scans)):
        raise ValueError('unexpected ADC layout or padding')
    # The pinned board's voltage0/1 and voltage2/3 are the two I/Q pairs.
    # _index gives each component's position in the shared four-word scan.
    positions = {int(c):int(i) for c,i,_ in scans}
    return dict(inputs=inputs, columns=[positions[i] for i in range(4)], bytes_per_scan=8, adc_rates=adc_rates,
                format='le:S12/16>>0', components=['rx1_i','rx1_q','rx2_i','rx2_q'])


def split_dual(path, columns, samples, rate):
    """Retain interleaved native words. Split in bounded chunks, never rescale."""
    import numpy as np
    path = Path(path)
    if (not 0 < samples <= DUAL_SAMPLES or path.stat().st_size != samples*8 or
            sorted(columns) != [0,1,2,3] or any(type(i) is not int for i in columns)):
        raise ValueError('dual scan extent or component indices')
    raw_hash = hashlib.sha256()
    hashes = [hashlib.sha256(),hashlib.sha256()]
    paths = [path.with_suffix(f'.rx{i}.iq16') for i in (1,2)]
    clipped, peak = [0,0], [0,0]
    with path.open('rb') as src, paths[0].open('xb') as left, paths[1].open('xb') as right:
        for start in range(0,samples,65536):
            size = min(65536,samples-start)*8
            data = src.read(size)
            if len(data)!=size:
                raise ValueError('short dual read')
            raw_hash.update(data)
            scans = np.frombuffer(data,'<i2').reshape(-1,4)
            if scans.min() < -2048 or scans.max() > 2047:
                raise ValueError('invalid sign extension in ADC data')
            for i,stream in enumerate((left,right)):
                iq = scans[:,columns[2*i:2*i+2]]
                clipped[i] += int(np.count_nonzero((iq==-2048)|(iq==2047)))
                peak[i] = max(peak[i],int(abs(iq).max()))
                block = iq.tobytes()
                hashes[i].update(block)
                stream.write(block)
        if src.read(1):
            raise ValueError('dual stream changed during split')
    if any(f.stat().st_size != samples*4 for f in paths):
        raise ValueError('split extent mismatch')
    return dict(sha256=raw_hash.hexdigest(), scans=samples, rate_hz=rate, nominal_seconds=samples/rate,
                sample_loss='unknown: no per-scan sequence counter', source_overlap='unverified',
                channels=[dict(path=f.name, sha256=hashes[i].hexdigest(), peak_code=peak[i],
                               clipped_words=clipped[i], clipping_fraction=clipped[i]/(samples*2))
                          for i,f in enumerate(paths)])


def timed_dual_read(read, path, adc):
    """One capture, no second SSH transfer in the active window. Keep the
    foreground shell until the original reader exits, even on missing evidence."""
    path = str(path)
    adc = shlex.quote(str(adc))
    return f'''{{
        read begin idle </proc/uptime &&
        {{
            {read} &
            reader=$!
            tries=0
            while test "$tries" -lt 50 && ! test -s {shlex.quote(path)}; do
                sleep 0.02 || break
                tries=$((tries+1))
            done
            if test -s {shlex.quote(path)} && read seen idle </proc/uptime; then
                printf 'begin=%s seen=%s\\n' "$begin" "$seen"
                cat {adc}/buffer/enable {adc}/scan_elements/in_voltage[0-3]_en
            fi
            wait "$reader"
            rc=$?
            read end idle </proc/uptime && printf 'end=%s\\n' "$end"
            exit "$rc"
        }}
    }}'''


def dual_timing(receipt, duration):
    # A positive file size gives an upper observation time for first output,
    # not an ADC timestamp. Require live DMA and exactly four enabled scans.
    m = re.fullmatch(rb'begin=(\d+\.\d+) seen=(\d+\.\d+)\n(?:1\n){5}end=(\d+\.\d+)\n',receipt)
    if not m:
        return None
    begin,seen,end = map(float,m.groups())
    if not begin<=seen<=end or end-begin+0.02 < duration:
        return None
    return dict(receiver_begin_s=begin, first_output_seen_s=seen, receiver_end_s=end,
                first_output_delay_s=seen-begin, command_elapsed_s=end-begin,
                live_buffer_enabled=True, live_mask=[1,1,1,1])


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
    def __init__(self, remote, reference, output, boot_id, *, prearmed_train=False, dual=False):
        if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', boot_id):
            raise ValueError('fresh, explicit OEM boot ID required')
        if type(prearmed_train) is not bool or type(dual) is not bool or (dual and prearmed_train):
            raise ValueError('choose one receiver mode')
        self.dual = dual
        self.remote, self.reference, self.out, self.boot_id = remote, reference, Path(output), boot_id
        self.state = dict(version=1, boot_id=boot_id, configured=False, mutated=False,
                          restored=False, captures=[], RF_packets_decoded=0,
                          exact_TX_RF_RX_joins=0, scope='passive RX2 only; no normal IOB verdict')
        if prearmed_train:self.state.update(prearmed_train_version=1,capture_capacity=18)
        if dual:
            self.state.update(version=2, capture_capacity=1, dual_profile=DUAL_PROFILE,
                              scope='one joint ADC window, no direction or packet verdict')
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

    def scan_mask(self):
        mask = self.remote.text(f'cat {self.adc}/scan_elements/in_voltage[0-3]_en').split()
        if len(mask)!=4 or any(v not in ('0','1') for v in mask):
            raise RuntimeError('unreadable dual scan mask')
        return mask

    def buffer_length(self):
        value = self.remote.text(f'cat {self.adc}/buffer/length')
        if not re.fullmatch(r'[1-9]\d{0,9}',value):
            raise RuntimeError('invalid ADC buffer length')
        return value

    def read_dual(self, stage):
        info = self.remote.text('iio_info')
        (self.out/f'iio-{stage}.txt').write_text(info+'\n')
        layout = dual_inventory(info, self.phy, self.adc)
        self.state[stage] = layout
        self.save()
        if stage!='inventory_dual':
            iq = self.state['configuration']
            left,right = layout['inputs']
            if (layout['columns']!=self.state['inventory_dual']['columns'] or
                    layout['adc_rates']!=[iq['sample_hz']]*4 or
                    any(v['hz']!=iq['sample_hz'] or v['bandwidth']!=iq['analog_bandwidth_hz']
                        for v in (left,right)) or right['mode']!='manual' or right['gain_db']!=0):
                raise RuntimeError('dual readback changed or unexpected')
        return layout

    def capacity(self):
        # One 256 MiB temporary file. Keep 64 MiB of tmpfs and 128 MiB of
        # RAM free in the estimate. No guest cleanup to create space.
        data = self.remote.text(
            'df -Pk /tmp && grep "^MemAvailable:" /proc/meminfo && grep " /tmp tmpfs " /proc/mounts')
        (self.out/'capacity.txt').write_text(data+'\n')
        fs = re.findall(r'^\S+\s+\d+\s+\d+\s+(\d+)\s+\d+%\s+/tmp$',data,re.M)
        ram = re.findall(r'^MemAvailable:\s+(\d+) kB$',data,re.M)
        if (len(fs)!=1 or len(ram)!=1 or ' /tmp tmpfs ' not in data or
                int(fs[0])*1024 < DUAL_BYTES+(64<<20) or int(ram[0])*1024 < DUAL_BYTES+(128<<20) or
                shutil.disk_usage(self.out).free < 2*DUAL_BYTES+(64<<20)):
            raise RuntimeError('insufficient or unverified dual capture capacity')

    def inspect(self, iq):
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
        for channel in range(4) if self.dual else (2, 3):
            if self.remote.text(f'cat {self.adc}/scan_elements/in_voltage{channel}_type') != 'le:S12/16>>0':
                raise RuntimeError('RX2 ADC format mismatch')
        self.state.update(inventory=devices, configuration=expected, before=self.read_attrs())
        if self.dual:
            self.state['scan_before'] = self.scan_mask()
            self.state['buffer_length_before'] = self.buffer_length()
            self.read_dual('inventory_dual')
            self.capacity()
        self.save()

    def prepare(self, iq):
        self.inspect(iq)
        self.saved = self.state['before']
        self.state['mutated'] = True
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
        if self.dual:
            self.read_dual('configured_dual')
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
        if self.dual:
            if label!='transition' or type(samples) is not int or samples!=DUAL_SAMPLES:
                raise ValueError('single dual transition window required')
        else:
            capture_parameters(label, samples)
        if not self.state['configured'] or self.state['restored']:
            raise RuntimeError('receiver not configured')
        if len(self.state['captures']) >= self.state.get('capture_capacity',4) or any(c['label'] == label for c in self.state['captures']):
            raise ValueError('capture count/unique-label bound; never retry a failed label')
        self.quiet()
        self.state['actual'] = self.read_attrs()
        self.require_configuration()
        if self.dual:
            layout = self.read_dual('armed_dual')
            if (self.scan_mask()!=self.state['scan_before'] or
                    self.buffer_length()!=self.state['buffer_length_before']):
                raise RuntimeError('ADC scan owner changed')
            self.capacity()
        path = f'/tmp/ws63-pcm-rx2-{self.namespace}-{label}.iq16'
        local = self.out/(label + '.iq16')
        if local.exists():
            raise FileExistsError(local)
        record = dict(label=label, samples_requested=samples, remote_path=path,
                      local_path=str(local), remote_deleted=False, complete=False)
        if self.dual:
            record.update(shared_scan=True, bytes_per_scan=8, columns=layout['columns'],
                          sample_loss='unknown', source_active_proven=False, continuous_capture=False)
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
        channels = 'voltage0 voltage1 voltage2 voltage3' if self.dual else 'voltage2 voltage3'
        read = f'iio_readdev -T 5000 -b 65536 -s {samples} cf-ad9361-lpc {channels} > {shlex.quote(path)}'
        if self.dual:
            # One remote invocation. Record coarse receiver uptime around
            # iio_readdev, before any download or hashing. These are command
            # bounds, not DMA timestamps or the WS63 media clock.
            read = timed_dual_read(read,path,self.adc)
            print(f'DUAL_HOST_LAUNCH host_monotonic_ns={record["launch_host_monotonic_ns"]}',flush=True)
        result = self.remote.run(self.idle_guard() + f'test ! -e {shlex.quote(path)} && '+read, check=False)
        record['return_host_monotonic_ns']=time.monotonic_ns()
        record['capture_exit'] = result.returncode
        if self.dual:
            timing = dual_timing(result.stdout or b'',samples/self.state['configuration']['sample_hz'])
            record['capture_stderr'] = result.stderr.decode(errors='replace')
            record['host_elapsed_s']=(record['return_host_monotonic_ns']-record['launch_host_monotonic_ns'])/1e9
            if timing:
                record.update(timing)
        self.save()
        if self.dual:
            self.quiet()
            try:
                self.read_dual('after_dual')
                self.state['actual'] = self.read_attrs()
                self.require_configuration()
            except (RuntimeError,ValueError) as error:
                record['invalid_after'] = str(error)
                self.save()
                self.quiet()  # Still our boot and idle before copying failed evidence.
        with local.open('xb') as stream:
            download = self.remote.run('cat '+shlex.quote(path), check=False, stdout=stream)
        record.update(download_exit=download.returncode, local_bytes=local.stat().st_size)
        self.save()
        if result.returncode or download.returncode or local.stat().st_size != samples*record.get('bytes_per_scan',4):
            raise RuntimeError('incomplete capture: local partial and remote original retained')
        if 'invalid_after' in record:
            raise RuntimeError('receiver readback changed; unparsed dual originals retained')
        rate = self.state['configuration']['sample_hz']
        if self.dual:
            record['summary'] = split_dual(local, layout['columns'], samples, rate)
            self.save()
            if (not timing or result.stderr or
                    self.remote.text('sha256sum '+shlex.quote(path)).split()[:1]!=[record['summary']['sha256']]):
                raise RuntimeError('dual timing, diagnostic or transfer failure; retain both originals')
        else:
            record['summary'] = self.reference.summarize(local, rate)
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
        if self.dual and self.state['captures']:
            original = self.state['scan_before']
            length = self.state['buffer_length_before']
            if self.buffer_length()!=length:
                self.remote.run(self.idle_guard() + f'printf %s {length} > {self.adc}/buffer/length')
            self.state['buffer_length_after'] = self.buffer_length()
            for i,value in enumerate(self.scan_mask()):
                if value!=original[i]:
                    self.remote.run(self.idle_guard() + f'printf %s {original[i]} > '
                                    f'{self.adc}/scan_elements/in_voltage{i}_en')
            self.state['scan_after'] = self.scan_mask()
        for key in ATTRS:
            if key == 'in_voltage1_hardwaregain' and self.saved['in_voltage1_gain_control_mode'] != 'manual':
                continue
            value = self.saved[key].split()[0] if key.endswith('hardwaregain') else self.saved[key]
            self.write_attr(key, value)
        self.state['after'] = self.read_attrs()
        keys = [k for k in ATTRS if k != 'in_voltage1_hardwaregain' or
                self.saved['in_voltage1_gain_control_mode'] == 'manual']
        self.state['restored'] = all(self.state['after'][k] == self.saved[k] for k in keys)
        if self.dual and self.state['captures']:
            self.state['restored'] &= self.state['scan_after']==self.state['scan_before']
            self.state['restored'] &= self.state['buffer_length_after']==self.state['buffer_length_before']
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--prearmed-train',action='store_true',help='fixed precontrol,16x0.524288s chunks,postcontrol; launch before normal IOB campaign, no UART/source control')
    mode.add_argument('--dual-inventory',action='store_true',help='read-only OEM dual receiver checks; no tuning or sampling')
    mode.add_argument('--dual-window',action='store_true',help='one joint RX1/RX2 transition window, before OPEN; no board control')
    args = parser.parse_args()
    dual=args.dual_inventory or args.dual_window
    if args.prearmed_train or dual:
        if args.label is not None or args.samples is not None:parser.error('fixed profile and single capture are separate modes')
    elif args.label is None or args.samples is None:parser.error('single capture requires label and samples')
    else:capture_parameters(args.label, args.samples)
    reference = reference_module(args.reference_tool)
    plan_source = args.plan.read_bytes()
    plan = json.loads(plan_source)
    if dual != ('dual_iq' in plan) or (dual and (plan['dual_iq']!=DUAL_PROFILE or
            type(plan['dual_iq']['version']) is not int or type(plan['dual_iq']['samples']) is not int)):
        raise ValueError('explicit matching dual ADC plan and mode required')
    if args.prearmed_train and plan.get('prearmed_train')!=dict(version=1,chunks=16,samples_per_chunk=8388608,start_before_campaign=True):
        raise ValueError('frozen prearmed receiver plan required')
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'reference.executed.py').write_bytes(reference._ws63_pinned_source)
    (args.output/'adapter.executed.py').write_bytes(Path(__file__).read_bytes())
    (args.output/'plan.json').write_bytes(plan_source)
    # SSH control socket uses a short private /tmp name, never a long artifact path.
    socket = '/tmp/ws63-rx2-' + uuid.uuid4().hex
    receiver = Receiver(Remote(reference, args, args.output, socket), reference, args.output, args.boot_id,
                        prearmed_train=args.prearmed_train, dual=dual)
    try:
        if args.dual_inventory:
            receiver.inspect(plan['iq'])
            return
        receiver.prepare(plan['iq'])
        if args.dual_window:
            receiver.capture('transition',DUAL_SAMPLES)
        elif args.prearmed_train:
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
