"""Synthetic receiver, UART and clocks only. No login, instrument, radio or board."""
import fcntl
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import passive_transition as t
from test_passive_rx2 import DualDevice, IQ


class ParentTrial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.enterContext(patch.object(t, 'ROOT', self.directory))
        profile = self.directory/'iq.json'
        profile.write_bytes(t.PROFILE.read_bytes())
        self.enterContext(patch.object(t, 'PROFILE', profile))
        self.enterContext(patch.object(t, 'TRIALS', self.directory))
        self.enterContext(patch('test_passive_rx2.BOOT', t.BOOT))
        self.enterContext(patch.object(t.rf, 'DUAL_SAMPLES', 65537))
        self.enterContext(patch.object(t.subprocess, 'Popen', side_effect=AssertionError('no subprocess')))
        self.g, self.follower = self.directory/'g.bin', self.directory/'t.bin'
        self.g.write_bytes(b'unit G')
        self.follower.write_bytes(b'unit T')
        self.clock = 100000000000
        self.time_step = 0
        self.enterContext(patch.object(t.time,'monotonic_ns',side_effect=lambda:self.clock))
        self.enterContext(patch.object(t.time,'time_ns',side_effect=lambda:self.clock+10**17+self.time_step))
        self.enterContext(patch.object(t.time,'sleep',side_effect=self.tick))
        self.on_publish = self.on_request = self.on_launch = self.on_read = None
        self.begin(1)

    def begin(self, mode):
        self.trial = self.directory / next(k for k,v in t.MODE_TRIALS.items() if v == mode)
        self.out = self.trial/'passive-transition'
        self.obs = self.trial/'observe'
        self.lead = self.trial/'observed-3372'
        self.trial.mkdir()
        self.plan = dict(ws63_trial=self.trial.name,parent_protection_version=1,integr_chk_ind=mode,
                         rounds=1,retry=0,source_seconds=0,role_order='FangGe G / WS63 23121309 T',
                         passive_iq_auxiliary=t.mode_auxiliary(), mode_g_entry_sha256=t._sha(self.g),
                         mode_t_entry_sha256=t._sha(self.follower))
        t.atomic(self.trial/'plan.json',self.plan)
        self.sha = t._sha(self.trial/'plan.json')
        t.register_mode_preflight(self.trial,self.g,self.follower)
        self.out.mkdir()
        self.device = device = DualDevice()
        device.boot = t.BOOT
        device.columns = (0,1,2,3)
        device.mask, device.length = ['0']*4,'4096'
        device.attrs.update(dict(zip(t.rf.ATTRS,('30720000','18000000','2400000000',
                                                    'slow_attack','71','0','fdd'))))
        info = device.info
        def inventory():
            device.adc_rate = int(device.attrs['in_voltage_sampling_frequency'])
            return f'\thw_serial: {t.DEVICE}\n' + info()
        device.info = inventory
        original = device.run
        def run(cmd, **opts):
            if 'iio_readdev ' in cmd:
                self.clock += 2_200_000_000
                if self.on_read:self.on_read()
            return original(cmd, **opts)
        device.run = run
        capacity = device.text
        def text(cmd):
            if cmd.startswith('df -Pk ') and (self.out/'trigger.json').exists():
                self.clock += 530_000_000
                if self.on_launch:self.on_launch()
            return capacity(cmd)
        device.text = text
        self.rx = t.ModeReceiver(device, None, self.out, t.BOOT, dual=True)

    def broadcast(self):
        self.obs.mkdir()
        self.lead.mkdir()
        head = t.MODE_BOOT+b'fixture\r\n'
        (self.obs/'23121309.uart.bin').write_bytes(head+t.ANNOUNCE+b'\r\n')
        t.atomic(self.obs/'announce-request.json',dict(serial='23121309',receipt_monotonic_ns=self.clock,
                                                       uart_offset=len(head),text=t.ANNOUNCE.decode()))

    def tick(self,_):
        if not self.obs.exists():
            self.clock += 6_000_000_000
            self.broadcast()
            if self.on_publish:self.on_publish()
            self.marker = t.register_mode_g_start(self.trial)
        else:
            self.clock += t.MODE_DELAY_NS
            if self.on_request:self.on_request()

    def run_window(self):
        with t.PROFILE.open('rb') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            t.run_window(self.trial, self.rx, IQ, frozen_sha=self.sha)

    def result(self):
        return json.loads((self.out/'result.json').read_bytes())

    def reads(self):
        return sum('iio_readdev ' in x for x in self.device.calls)

    def no_read(self):
        with self.assertRaises((ValueError,RuntimeError,FileNotFoundError)):
            self.run_window()
        self.assertEqual(self.reads(),0)
        self.assertFalse(self.result()['complete'])
        if self.rx.state['mutated']:self.assertTrue(self.result()['restored'])

    def test_both_independent_explicit_windows(self):
        for mode in (1,0):
            if mode == 0:self.begin(mode)
            self.run_window()
            result = self.result()
            self.assertTrue(result['complete'] and result['restored'])
            self.assertEqual(result['integr_chk_ind'],mode)
            self.assertEqual(result['trigger']['age_ns'],4_000_000_000)
            self.assertEqual(result['prepare_ns'],530_000_000)
            self.assertEqual(result['handshake_overlap'],'unverified')
            self.assertEqual(result['crc_packets_decoded'],0)
            self.assertEqual(result['sample_loss'],'unknown')
            self.assertEqual([v['clipped_words'] for v in result['summary']['channels']],[2*65537,0])
            self.assertEqual(result['summary']['sha256'],self.device.digest)
            self.assertEqual(self.device.mask,['0']*4)
            self.assertEqual(self.device.length,'4096')
            self.assertEqual(result['idle_dual']['adc_rates'], [30720000]*4)
            self.assertEqual([v for k,v in self.device.writes if k=='in_voltage1_hardwaregain'],['0'])
            with self.assertRaises(ValueError):self.run_window()
            self.assertEqual(self.reads(),1)
            t.register_mode_retired(self.trial)
            with self.assertRaises(FileExistsError):t.register_mode_retired(self.trial)

    def test_no_second_window_without_retirement(self):
        self.run_window()
        self.begin(0)
        self.no_read()
        self.assertFalse(self.device.writes)

    def test_mode_plan_cannot_mix_profiles_or_relax_timing(self):
        for updates in ({'retry':False},{'integr_chk_ind':0},{'source_seconds':3},{'rounds':2},
                        {'ccm_dual_version':1},{'tx_wire_version':1},{'ws63_trial':t.CDC1_TRIAL},
                        {'passive_iq_auxiliary':dict(t.mode_auxiliary(),trigger_delay_ns=t.DELAY_NS)}):
            with self.subTest(changes=updates), self.assertRaises(ValueError):
                t.requires_receiver(self.trial,dict(self.plan,**updates))

    def test_old_pin_or_entry(self):
        self.g.write_bytes(b'wrong entry')
        self.no_read()
        self.assertFalse(self.device.writes)

    def test_wrong_receiver_before_mutation(self):
        self.device.boot='different'
        self.no_read()
        self.assertFalse(self.device.writes)

    def test_stale_announcement(self):
        self.on_publish=lambda:setattr(self,'clock',self.clock+500_000_001)
        self.no_read()

    def test_wrong_announcement_serial(self):
        def change():
            p=self.obs/'announce-request.json'
            m=json.loads(p.read_bytes())
            t.atomic(p,dict(m,serial='23121305'))
        self.on_publish=change
        self.no_read()

    def test_duplicate_registration_fails_closed(self):
        self.on_publish=lambda:t.register_mode_g_start(self.trial)
        with self.assertRaises(FileExistsError):self.run_window()
        self.assertEqual(self.reads(),0)
        self.assertTrue(self.result()['restored'])

    def test_replaced_g_marker(self):
        self.on_request=lambda:t.atomic(self.lead/'mode-g-start.json',dict(self.marker,uart_offset=999))
        self.no_read()

    def test_plan_tampering(self):
        self.on_request=lambda:t.atomic(self.trial/'plan.json',dict(self.plan,retry=1))
        self.no_read()

    def test_trigger_deadline_inclusive(self):
        self.on_request=lambda:setattr(self,'clock',self.clock+150_000_000)
        self.run_window()
        self.assertEqual(self.result()['trigger']['age_ns'],4_150_000_000)

    def test_trigger_too_late(self):
        self.on_request=lambda:setattr(self,'clock',self.clock+150_000_001)
        self.no_read()

    def test_clock_rollback(self):
        self.on_request=lambda:setattr(self,'time_step',-5_000_000_000)
        self.no_read()

    def early(self):
        with (self.obs/'23121309.uart.bin').open('ab') as f:
            f.write(b'[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\r\n')

    def test_connected_before_request(self):
        self.on_request=self.early
        self.no_read()

    def test_connected_during_receiver_setup(self):
        self.on_launch=self.early
        self.no_read()

    def test_abort_before_launch(self):
        self.on_launch=lambda:(self.trial/'mode-abort.json').touch()
        self.no_read()

    def test_board_observer_terminates(self):
        self.on_request=lambda:(self.lead/'result.json').touch()
        self.no_read()

    def test_incomplete_reader_does_not_repeat(self):
        self.device.times=b'begin=1.00 seen=1.10\n1\n1\n1\n0\n1\nend=3.22\n'
        with self.assertRaises(RuntimeError):self.run_window()
        self.assertEqual(self.reads(),1)
        self.assertTrue(self.result()['restored'])
        self.assertFalse(self.result()['complete'])
        self.assertFalse(self.rx.state['captures'][0]['remote_deleted'])
        with self.assertRaises(ValueError):t.register_mode_retired(self.trial)

    def test_fault_during_read_preserves_only_capture(self):
        self.on_read=lambda:(self.trial/'mode-abort.json').touch()
        with self.assertRaises(RuntimeError):self.run_window()
        self.assertEqual(self.reads(),1)
        self.assertTrue(self.result()['restored'])
        self.assertFalse(self.result()['complete'])

    def test_no_g_launch_timeout(self):
        with patch.object(t.time,'sleep',side_effect=lambda _:setattr(self,'clock',self.clock+45_000_000_000)):
            with self.assertRaises(TimeoutError):self.run_window()
        self.assertEqual(self.reads(),0)
        self.assertTrue(self.result()['restored'])

    def test_no_observer_lease(self):
        with self.assertRaisesRegex(ValueError,'lease'):
            t.run_window(self.trial,self.rx,IQ,frozen_sha=self.sha)
        self.assertEqual(self.reads(),0)
        self.assertFalse(self.device.writes)

    def test_incomplete_inventory_blocks_capture(self):
        (self.trial/'passive-inventory').mkdir()
        self.no_read()
        self.assertFalse(self.device.writes)

    def test_cli_requires_mode_no_hardware(self):
        argv=['passive_transition.py', str(self.trial), '--identity',str(self.g)]
        with patch.object(t.sys,'argv',argv), patch.object(t.argparse.ArgumentParser,'error',
                    side_effect=ValueError('profile')), self.assertRaisesRegex(ValueError,'profile'):
            t.main()

    def test_cli_inventory_and_capture(self):
        self.out.rmdir()  # empty fixture directory, CLI creates its own one-shot output
        argv=['passive_transition.py',str(self.trial),'--parent-protection','--identity',str(self.g)]
        self.device.base=[]
        ref=SimpleNamespace(_ws63_pinned_source=b'unit-only')
        pinned=t.pinned
        with (patch.object(t.rf,'Remote',return_value=self.device),
              patch.object(t.rf,'reference_module',return_value=ref),
              patch.object(tempfile,'tempdir',str(self.directory)),
              patch.object(t,'pinned',side_effect=lambda p,s: b'unit-only' if s==t.HOSTS_SHA else pinned(p,s))):
            with patch.object(t.sys,'argv',argv+['--inventory-only']):
                t.main()
            self.assertFalse(self.device.writes)
            with patch.object(t.sys,'argv',argv):
                t.main()
            self.assertTrue(self.result()['complete'] and self.result()['restored'])
            self.assertEqual(self.reads(),1)

    def test_redirected_entry(self):
        alias = self.directory/'alias'
        alias.symlink_to(self.g)
        with self.assertRaises(ValueError):t._mode_inputs(self.trial,alias,self.follower)

    def test_postflight_detects_rx1_drift(self):
        restore=self.rx.restore
        def drift():
            restore()
            self.device.rx1_mode='manual'
        with patch.object(self.rx,'restore',side_effect=drift), self.assertRaisesRegex(ValueError,'RX1 gain'):
            self.run_window()
        self.assertEqual(self.reads(),1)
        self.assertIn('restore_failure',self.result())
        self.assertFalse(self.result()['restored'])
        with self.assertRaises(ValueError):t.register_mode_retired(self.trial)

    def test_changed_capture_blocks_retirement(self):
        self.run_window()
        (self.out/'receiver.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):t.register_mode_retired(self.trial)

    def test_stale_t_boot(self):
        def append():
            with (self.obs/'23121309.uart.bin').open('ab') as f:f.write(t.MODE_BOOT)
        self.on_request=append
        self.no_read()

    def test_legacy_trigger_still_uses_connection(self):
        self.broadcast()
        uart=self.obs/'23121309.uart.bin'
        offset=uart.stat().st_size
        self.early()
        mark=dict(uart_offset=offset,host_unix_ns=self.clock+10**17)
        t.atomic(self.obs/'label-status-boundaries.json',dict(connected=mark))
        self.clock+=450_000_000
        self.assertEqual(t.trigger(self.obs, self.clock-500_000_000)['age_ns'],450_000_000)

    def test_restore_failed_not_eligible(self):
        self.on_read=lambda:setattr(self.device,'fail_write',8)
        with self.assertRaises(RuntimeError):self.run_window()
        self.assertEqual(self.reads(),1)
        self.assertFalse(self.result()['restored'])
        self.assertIn('restore_failure',self.result())
        with self.assertRaises(ValueError):t.register_mode_retired(self.trial)


if __name__ == '__main__':
    unittest.main()
