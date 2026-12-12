"""Receiver-only command/ownership fixtures; no SSH, UART or live IIO access."""
import hashlib
import json
from pathlib import Path
import shlex
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import passive_rx2 as p

BOOT = '11111111-2222-3333-4444-555555555555'
IQ = dict(center_hz=2441000000, sample_hz=16000000,
          analog_bandwidth_hz=10000000, manual_gain_db=0)
PHY = '/sys/bus/iio/devices/iio:device1'
ADC = '/sys/bus/iio/devices/iio:device4'
DDS = '/sys/bus/iio/devices/iio:device3'


class Device:
    def __init__(self):
        self.pending = False
        self.boot = BOOT
        self.owner = False
        self.kernel = p.KERNEL
        self.loop, self.two, self.clock = '0', '1', 80000000
        self.buffer, self.scale, self.scan = '0', '0 0 0 0', 'le:S12/16>>0'
        self.attrs = dict(zip(p.ATTRS, ('8000000', '3000000', '2450000000',
                                     'manual', '5', '0', 'alert')))
        self.calls, self.writes = [], []
        self.capture_exit = self.download_exit = 0
        self.bytes = 1048576*4
        self.fail_write = None
        self.change_boot_on_write = False

    def text(self, cmd):
        self.calls.append(cmd)
        if cmd == 'cat /proc/sys/kernel/random/boot_id':return self.boot
        if cmd == 'uname -r':return self.kernel
        if cmd.startswith('for d in '):
            return '\n'.join(f'{a} {b}' for a, b in ((PHY, 'ad9361-phy'),
                (ADC, 'cf-ad9361-lpc'), (DDS, 'cf-ad9361-dds-core-lpc')))
        if cmd.endswith('/loopback'):return self.loop
        if cmd.endswith('/adi,2rx-2tx-mode-enable'):return self.two
        if cmd == 'cat /sys/kernel/debug/clk/clk_summary':return f'spi0.0-rx_refclk 1 1 1 {self.clock}'
        if cmd.endswith('/out_altvoltage*_scale'):return self.scale
        if '/scan_elements/' in cmd:return self.scan
        if cmd.startswith('cat '+PHY+'/'):return self.attrs[cmd.rsplit('/', 1)[1]]
        raise AssertionError(cmd)

    def run(self, cmd, *, check=True, stdout=None):
        self.calls.append(cmd)
        status = 0
        if ' && printf %s ' in cmd:
            if self.change_boot_on_write:self.boot = 'new-boot'
            if self.boot != BOOT or self.owner or self.buffer != '0':
                if check:raise RuntimeError('write boot/owner/DMA guard refused')
                return subprocess.CompletedProcess([], 1, b'', b'')
            _, _, value, _, path = shlex.split(cmd.rsplit(' && ', 1)[1])
            key = path.rsplit('/', 1)[1]
            self.writes.append((key, value))
            if len(self.writes) == self.fail_write:
                self.fail_write = None
                raise RuntimeError('injected attribute failure')
            self.attrs[key] = value
        elif cmd.startswith('test ! -e /sys/'):
            status = int(self.owner)
        elif 'iio_readdev ' in cmd:
            status = self.capture_exit
        elif cmd.startswith('test "$(cat '):
            status = int(self.buffer != '0')
        elif cmd.startswith('cat /tmp/'):
            stdout.write(b'\0'*self.bytes)
            status = self.download_exit
        elif not cmd.startswith('rm -- /tmp/'):
            raise AssertionError(cmd)
        if check and status:raise RuntimeError('injected guard/command refusal')
        return subprocess.CompletedProcess([], status, b'', b'')


class ReceiverTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.device = Device()
        def summary(path, rate):
            return dict(sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                        sample_hz=rate, sample_loss='unknown', packet_decode='not performed')
        self.ref = SimpleNamespace(summarize=summary)
        self.r = p.Receiver(self.device, self.ref, self.out, BOOT)

    def tearDown(self):self.tmp.cleanup()

    def test_prearmed_train_is_fixed_and_requires_explicit_mode(self):
        with self.assertRaises(ValueError):self.r.capture_train()
        r=p.Receiver(self.device,self.ref,self.out,BOOT,prearmed_train=True)
        r.state['captures']=[dict(label='pre',complete=True)]
        with patch.object(r,'capture') as capture:
            r.capture_train()
            self.assertEqual(capture.call_args_list,[unittest.mock.call(f'prearm-{i:02d}',8388608) for i in range(16)])
            with self.assertRaises(ValueError):r.capture_train()
        self.assertFalse(r.state['source_active_proven'])
        self.assertFalse(r.state['continuous_capture'])
        self.assertEqual(r.state['capture_capacity'],18)
        with self.assertRaises(ValueError):p.Receiver(self.device,self.ref,self.out,BOOT,prearmed_train=1)

    def test_prearmed_failure_stops_no_retry_or_further_chunks(self):
        r=p.Receiver(self.device,self.ref,self.out,BOOT,prearmed_train=True)
        r.state['captures']=[dict(label='pre',complete=True)]
        with patch.object(r,'capture',side_effect=RuntimeError('DMA failure')) as capture:
            with self.assertRaises(RuntimeError):r.capture_train()
            self.assertEqual(capture.call_count,1)
            self.assertIn('DMA failure',r.state['train_error'])
            with self.assertRaises(ValueError):r.capture_train()

    def test_production_owner_kernel_boot_and_unapproved_config_refuse_before_writes(self):
        for change in ({'owner':True}, {'kernel':'6.12.77'}, {'boot':'stale'}):
            self.device = Device()
            self.device.__dict__.update(change)
            r = p.Receiver(self.device, self.ref, self.out, BOOT)
            with self.assertRaises(RuntimeError):r.prepare(IQ)
            self.assertFalse(self.device.writes)
        for change in ({'manual_gain_db':15}, {'sample_hz':8000000}, {'manual_gain_db':False}):
            with self.assertRaises(ValueError):self.r.prepare(dict(IQ, **change))
            self.assertFalse(self.device.writes)

    def test_external_rx2_clock_format_and_quiet_guards_are_prewrite(self):
        for change in ({'loop':'1'}, {'two':'0'}, {'clock':40000000},
                       {'buffer':'1'}, {'scale':'0 1 0'}, {'scale':''}, {'scan':'le:S16/16>>0'}):
            d = Device();d.__dict__.update(change)
            with self.assertRaises(RuntimeError):p.Receiver(d, self.ref, self.out, BOOT).prepare(IQ)
            self.assertFalse(d.writes)

    def test_round_trip_uses_zero_gain_and_restores_original_configuration(self):
        before = dict(self.device.attrs)
        self.r.prepare(IQ)
        self.assertEqual(self.device.attrs['in_voltage1_hardwaregain'], '0')
        self.assertEqual(self.device.attrs['out_altvoltage1_TX_LO_powerdown'], '1')
        self.assertEqual(json.loads((self.out/'receiver.json').read_text())['before'], before)
        self.r.restore()
        self.assertEqual(self.device.attrs, before)
        self.assertTrue(self.r.state['restored'])
        self.assertFalse(any('AT+' in cmd or '/dev/tty' in cmd for cmd in self.device.calls))
        with self.assertRaises(RuntimeError):self.r.capture('after-restore', 1048576)

    def test_mid_configuration_failure_keeps_recovery_and_restores_partial_writes(self):
        before = dict(self.device.attrs);self.device.fail_write = 3
        with self.assertRaises(RuntimeError):self.r.prepare(IQ)
        self.assertEqual(json.loads((self.out/'receiver.json').read_text())['before'], before)
        self.r.restore()
        self.assertEqual(self.device.attrs, before)

    def test_reboot_between_inspection_and_write_does_not_modify_new_owner(self):
        before = dict(self.device.attrs)
        self.device.change_boot_on_write = True
        with self.assertRaises(RuntimeError):self.r.prepare(IQ)
        self.assertEqual(self.device.attrs, before)
        self.assertFalse(self.device.writes)
        with self.assertRaises(RuntimeError):self.r.restore()
        self.assertFalse(self.device.writes)

    def test_stale_boot_busy_buffer_and_live_command_block_restore(self):
        for field, value in (('boot','new-boot'), ('buffer','1'), ('pending',True),
                             ('owner',True), ('loop','1'), ('two','0')):
            d = Device();r = p.Receiver(d, self.ref, self.out, BOOT);r.prepare(IQ)
            count = len(d.writes);setattr(d, field, value)
            with self.assertRaises(RuntimeError):r.restore()
            self.assertEqual(len(d.writes), count)
            self.assertFalse(r.state['restored'])

    def test_capture_verifies_download_before_deleting_remote_original(self):
        self.r.prepare(IQ)
        raw = self.r.capture('first-media', 1048576)
        self.assertEqual(raw.stat().st_size, 4194304)
        capture = self.r.state['captures'][0]
        self.assertTrue(capture['complete'] and capture['remote_deleted'])
        self.assertEqual(capture['summary']['sample_loss'], 'unknown')
        self.assertEqual(self.r.state['RF_packets_decoded'], 0)
        self.assertEqual(self.r.state['exact_TX_RF_RX_joins'], 0)
        order = self.device.calls
        self.assertLess(next(i for i,c in enumerate(order) if 'iio_readdev ' in c),
                        next(i for i,c in enumerate(order) if c.startswith('cat /tmp/')))
        self.assertTrue(order[-1].startswith('rm -- /tmp/'))

    def test_capture_fail_download_fail_wrong_length_and_bad_adc_keep_remote_and_local(self):
        for change in ({'capture_exit':1}, {'download_exit':1}, {'bytes':12}):
            d = Device();d.__dict__.update(change)
            r = p.Receiver(d, self.ref, self.out, BOOT);r.prepare(IQ)
            name = next(iter(change)).replace('_','-')
            with self.assertRaises(RuntimeError):r.capture(name, 1048576)
            self.assertTrue((self.out/(name+'.iq16')).exists())
            self.assertFalse(any(c.startswith('rm --') for c in d.calls))
            self.assertFalse(r.state['captures'][0]['complete'])
        self.r.prepare(IQ)
        self.ref.summarize = lambda *_: (_ for _ in ()).throw(ValueError('bad native ADC'))
        with self.assertRaises(ValueError):self.r.capture('bad-adc', 1048576)
        self.assertFalse(any(c.startswith('rm --') for c in self.device.calls))

    def test_invalid_repeated_and_excess_capture_do_not_reconfigure_or_retry(self):
        self.r.prepare(IQ);before = len(self.device.calls)
        for label, samples in (('../escape',1048576), ('good',True), ('good',1)):
            with self.assertRaises(ValueError):self.r.capture(label, samples)
            self.assertEqual(len(self.device.calls), before)
        self.device.bytes = 12
        with self.assertRaises(RuntimeError):self.r.capture('one-failed',1048576)
        before = len(self.device.calls)
        with self.assertRaises(ValueError):self.r.capture('one-failed',1048576)
        self.assertEqual(len(self.device.calls), before)
        self.r.state['captures'] *= 4
        with self.assertRaises(ValueError):self.r.capture('fifth',1048576)
        self.assertEqual(len(self.device.calls), before)

    def test_runtime_readback_mismatch_refuses_capture(self):
        self.r.prepare(IQ)
        self.device.attrs['in_voltage1_hardwaregain'] = '15'
        with self.assertRaises(RuntimeError):self.r.capture('wrong-gain',1048576)
        self.assertFalse(self.r.state['captures'])
        self.assertFalse(any('iio_readdev ' in c for c in self.device.calls))

    def test_agc_runtime_gain_is_not_written_during_restore(self):
        self.device.attrs['in_voltage1_gain_control_mode'] = 'slow_attack'
        self.r.prepare(IQ);before = len(self.device.writes);self.r.restore()
        self.assertTrue(self.r.state['restored'])
        self.assertFalse(any(k == 'in_voltage1_hardwaregain' for k,v in self.device.writes[before:]))


class DualDevice(Device):
    def __init__(self):
        super().__init__()
        self.columns = (2,0,3,1)
        self.mask = ['0','0','1','1']
        self.port = 'B_BALANCED'
        self.rx1_mode = 'slow_attack'
        self.space = 500000
        self.raw = struct.pack('<4h',-2048,2047,37,-25)*65537
        self.digest = hashlib.sha256(self.raw).hexdigest()
        self.times = b'begin=1.11 seen=1.13\n1\n1\n1\n1\n1\nend=1.24\n'
        self.length = '1024'
        self.adc_rate = 16000000
        self.drift = False
        self.warning = b''

    def info(self):
        data = ['\thw_model: Analog Devices ANTSDR Rev.C (Z7020-AD9361)',
                '\tiio:device1: ad9361-phy']
        for i in range(2):
            data.append(f'\t\t\tvoltage{i}:  (input)')
            values = dict(rf_port_select=self.port, gain_control_mode=self.rx1_mode if not i else
                          self.attrs['in_voltage1_gain_control_mode'],
                          hardwaregain='21.000000 dB' if not i else self.attrs['in_voltage1_hardwaregain']+' dB',
                          sampling_frequency=self.attrs['in_voltage_sampling_frequency'],
                          rf_bandwidth=self.attrs['in_voltage_rf_bandwidth'])
            data.extend(f'\t\t\t\tattr  {j}: {k} value: {v}' for j,(k,v) in enumerate(values.items()))
        data += ['\tiio:device4: cf-ad9361-lpc (buffer capable)','\t\t4 channels found:']
        for i,n in enumerate(self.columns):
            data.append(f'\t\t\tvoltage{i}:  (input, index: {n}, format: le:S12/16>>0)')
            data.append(f'\t\t\t\tattr  5: sampling_frequency value: {self.adc_rate}')
        data.append('\t\t\t\tattr  0: sync_start_enable value: disarm')
        data.append('\t\t\t\tattr  1: length_align_bytes value: 8')
        return '\n'.join(data)

    def text(self, cmd):
        if cmd=='iio_info':return self.info()
        if cmd.endswith('/buffer/length'):return self.length
        if cmd.endswith('in_voltage[0-3]_en'):return '\n'.join(self.mask)
        if cmd.startswith('df -Pk '):
            return f'tmpfs 514048 0 {self.space} 0% /tmp\nMemAvailable: 950000 kB\ntmpfs /tmp tmpfs rw 0 0'
        if cmd.startswith('sha256sum '):return self.digest+'  file'
        return super().text(cmd)

    def run(self, cmd, *, check=True, stdout=None):
        if 'iio_readdev ' in cmd:
            self.calls.append(cmd)
            self.mask = ['1']*4
            self.length = '65536'
            if self.drift:self.adc_rate=2000000
            return subprocess.CompletedProcess([],self.capture_exit,self.times,self.warning)
        if ' && printf %s ' in cmd and cmd.endswith('/buffer/length'):
            self.calls.append(cmd)
            self.length=cmd.rsplit('printf %s ',1)[1].split()[0]
            return subprocess.CompletedProcess([],0,b'',b'')
        if ' && printf %s ' in cmd and cmd.endswith('_en'):
            self.calls.append(cmd)
            self.mask[int(cmd[-4])]=cmd.rsplit('printf %s ',1)[1][0]
        elif cmd.startswith('cat /tmp/'):
            self.calls.append(cmd)
            stdout.write(self.raw)
            return subprocess.CompletedProcess([],self.download_exit,b'',b'')
        else:
            return super().run(cmd,check=check,stdout=stdout)
        return subprocess.CompletedProcess([],0,b'',b'')


class DualTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out=Path(tmp.name)
        self.device=DualDevice()
        self.r=p.Receiver(self.device,None,self.out,BOOT,dual=True)

    def test_profile_and_inventory_are_receiver_only(self):
        plan=json.loads((Path(p.__file__).parent/'configs/hi3372-dual-iq.json').read_text())
        self.assertEqual(plan['dual_iq'],p.DUAL_PROFILE)
        self.assertEqual(plan['iq'],IQ)
        self.r.inspect(IQ)
        self.r.restore()
        self.assertFalse(self.device.writes)
        self.assertFalse(self.r.state['mutated'])
        self.assertEqual(self.r.state['inventory_dual']['columns'],[2,0,3,1])
        with self.assertRaises(ValueError):
            p.Receiver(self.device,None,self.out,BOOT,dual=True,prearmed_train=True)
        with self.assertRaises(ValueError):
            self.r.capture('pre',1048576)

    def test_active_mask_and_incomplete_duration_are_not_timing_proof(self):
        receipt=self.device.times
        self.assertAlmostEqual(p.dual_timing(receipt,0.1)['first_output_delay_s'],0.02)
        self.assertIsNone(p.dual_timing(receipt,2.097152))
        for bad in (receipt.replace(b'\n1\n',b'\n0\n',1),receipt.replace(b'1.13',b'1.09'),
                    receipt.replace(b'1.13',b'1.29'),receipt+b'1\n',b''):
            self.assertIsNone(p.dual_timing(bad,0.1))

    def test_local_shell_waits_for_one_reader_and_propagates_failure(self):
        (self.out/'buffer').mkdir()
        (self.out/'scan_elements').mkdir()
        (self.out/'buffer/enable').write_text('1\n')
        for n in range(4):
            (self.out/f'scan_elements/in_voltage{n}_en').write_text('1\n')
        for status in (0,7):
            raw=self.out/f'fake{status}'
            read=f"(printf a; sleep 0.08; printf b; exit {status}) > {shlex.quote(str(raw))}"
            command=p.timed_dual_read(read,raw,self.out)
            reply=subprocess.run(['sh','-c','true && '+command],capture_output=True)
            self.assertEqual(reply.returncode,status,reply.stderr)
            self.assertEqual(raw.read_bytes(),b'ab')
            self.assertTrue(p.dual_timing(reply.stdout,0.06),reply.stdout)

    def test_unsupported_map_port_clock_gain_and_capacity_rejected_before_write(self):
        for key,value in [('columns',(0,0,2,3)),('columns',(0,1,2,4)),('port','A_BALANCED'),
                          ('rx1_mode','manual'),('clock',40000000),('space',10000)]:
            d=DualDevice()
            setattr(d,key,value)
            with self.assertRaises((RuntimeError,ValueError)):
                p.Receiver(d,None,self.out,BOOT,dual=True).prepare(IQ)
            self.assertFalse(d.writes)
        info=self.device.info()
        for bad in (info.replace('S12','U12',1),info.replace('bytes value: 8','bytes value: 16'),
                    info.replace('voltage1:  (input)','voltage0:  (input)'),info.replace('Rev.C','Rev.X')):
            with self.assertRaises(ValueError):p.dual_inventory(bad,PHY,ADC)

    @patch.object(p,'DUAL_SAMPLES',65537)
    def test_joint_dma_reorders_native_words_and_restores_scan(self):
        original=dict(self.device.attrs)
        self.r.prepare(IQ)
        raw=self.r.capture('transition',65537)
        with self.assertRaises(ValueError):self.r.capture('transition',65537)
        self.r.restore()
        self.assertEqual(original,self.device.attrs)
        self.assertEqual(self.device.mask,['0','0','1','1'])
        self.assertEqual(self.device.length,'1024')
        self.assertTrue(self.r.state['restored'])
        self.assertEqual(raw.read_bytes(),self.device.raw)
        calls=[s for s in self.device.calls if 'iio_readdev ' in s]
        self.assertEqual(len(calls),1)
        self.assertIn('cf-ad9361-lpc voltage0 voltage1 voltage2 voltage3',calls[0])
        subprocess.run(['sh','-n','-c',calls[0]],check=True)
        row=self.r.state['captures'][0]
        self.assertTrue(row['complete'] and row['remote_deleted'])
        self.assertFalse(row['source_active_proven'] or row['continuous_capture'])
        self.assertEqual(row['sample_loss'],'unknown')
        for ch,pair in zip(row['summary']['channels'],[(37,-2048),(-25,2047)]):
            buf=(self.out/ch['path']).read_bytes()
            self.assertEqual(buf,struct.pack('<2h',*pair)*65537)
            self.assertEqual(ch['clipped_words'],65537)
            self.assertEqual(ch['sha256'],hashlib.sha256(buf).hexdigest())

    def test_refuse_layout_drift_or_late_claim(self):
        self.r.prepare(IQ)
        self.device.columns=(0,1,2,3)
        with self.assertRaises(RuntimeError):self.r.capture('transition',p.DUAL_SAMPLES)
        self.device.columns=(2,0,3,1)
        self.device.mask[0]='1'
        with self.assertRaises(RuntimeError):self.r.capture('transition',p.DUAL_SAMPLES)
        self.assertFalse(any('iio_readdev ' in c for c in self.device.calls))
        self.r.restore()
        self.assertEqual(self.device.mask[0],'1')

    @patch.object(p,'DUAL_SAMPLES',65537)
    def test_partial_bad_adc_no_receipt_drop_or_digest_failure_keep_raw(self):
        for key,val in [('raw',b'\0'*4),('raw',b'\xff\x7f'*4*65537),('times',b''),('drift',True),
                        ('warning',b'overflow'),('capture_exit',1),('digest','0'*64)]:
            with self.subTest(key=key),tempfile.TemporaryDirectory() as tmp:
                d=DualDevice()
                setattr(d,key,val)
                r=p.Receiver(d,None,tmp,BOOT,dual=True)
                r.prepare(IQ)
                with self.assertRaises((ValueError,RuntimeError)):r.capture('transition',65537)
                r.restore()
                self.assertEqual((Path(tmp)/'transition.iq16').read_bytes(),d.raw)
                self.assertFalse(any(c.startswith('rm --') for c in d.calls))
                self.assertFalse(r.state['captures'][0]['complete'])
                self.assertTrue(r.state['restored'])


class RemoteTest(unittest.TestCase):
    def test_interrupted_job_remains_nonterminal_and_blocks_new_commands(self):
        with tempfile.TemporaryDirectory() as t:
            module = SimpleNamespace(Remote=lambda *_:SimpleNamespace(base=['ssh','host']))
            remote = p.Remote(module, None, Path(t), 'socket')
            process = SimpleNamespace(pid=123, communicate=lambda:(_ for _ in ()).throw(KeyboardInterrupt()))
            with patch.object(p.subprocess,'Popen',return_value=process) as spawn:
                with self.assertRaises(KeyboardInterrupt):remote.run('read-only')
                self.assertTrue(remote.pending)
                self.assertFalse(json.loads((Path(t)/'pending-process.json').read_text())['terminal'])
                with self.assertRaises(RuntimeError):remote.run('again')
                self.assertEqual(spawn.call_count,1)

    def test_unpinned_reference_is_never_imported(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t)/'unreviewed.py';path.write_text('raise RuntimeError("must not execute")')
            with patch.object(p.importlib.util,'spec_from_file_location') as load:
                with self.assertRaises(ValueError):p.reference_module(path)
                load.assert_not_called()


if __name__ == '__main__':unittest.main()
