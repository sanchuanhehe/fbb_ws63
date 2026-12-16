"""Offline fixtures for the powered E310 transition window. No SSH or device access."""
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import passive_transition as t
from test_passive_rx2 import DualDevice, IQ


class TransitionTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('test_passive_rx2.BOOT', t.BOOT))
        tmp = tempfile.TemporaryDirectory(dir=t.HERE)
        self.addCleanup(tmp.cleanup)
        self.trial = Path(tmp.name)
        self.obs = self.trial / 'observe'
        self.out = self.trial / 'passive-transition'
        self.out.mkdir()
        self.device = DualDevice()
        device = self.device
        device.boot = t.BOOT
        device.columns = (0, 1, 2, 3)
        device.mask, device.length = ['0'] * 4, '4096'
        device.attrs.update(dict(zip(t.rf.ATTRS, ('30720000', '18000000', '2400000000',
                                                 'slow_attack', '71', '0', 'fdd'))))
        self.serial = t.DEVICE
        info = device.info

        def inventory():
            device.adc_rate = int(device.attrs['in_voltage_sampling_frequency'])
            return f'\thw_serial: {self.serial}\n' + info()
        device.info = inventory
        self.receiver = t.TransitionReceiver(device, None, self.out, t.BOOT, dual=True)
        self.lease = {'host_unix_ns': 900_000_000, 'uart_offset': len(t.ANNOUNCE) + 2}
        self.announce = dict(serial='23121309', text=t.ANNOUNCE.decode(), receipt_monotonic_ns=300, uart_offset=0)
        self.uart = t.ANNOUNCE + b'\r\n[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\r\n'

    def write_trigger(self, **kwargs):
        self.obs.mkdir(exist_ok=True)
        t.atomic(self.obs / 'announce-request.json', self.announce)
        t.atomic(self.obs / 'label-status-boundaries.json', dict(connected=self.lease, **kwargs))
        (self.obs / '23121309.uart.bin').write_bytes(self.uart)

    def test_one_shared_read_restores_and_cannot_claim_media(self):
        original = dict(self.device.attrs)
        with (patch.object(t.rf, 'DUAL_SAMPLES', 65537),
              patch.object(t, 'trigger', return_value={'request_monotonic_ns': 1})):
            t.run_window(self.trial, self.receiver, IQ)
        self.assertEqual(sum('iio_readdev ' in cmd for cmd in self.device.calls), 1)
        # Do not force the old instantaneous AGC reading during restoration.
        self.assertEqual([v for k, v in self.device.writes if k == 'in_voltage1_hardwaregain'], ['0'])
        for key, value in original.items():
            if key != 'in_voltage1_hardwaregain':
                self.assertEqual(self.device.attrs[key], value)
        self.assertEqual((self.device.mask, self.device.length), (['0'] * 4, '4096'))
        self.assertTrue((self.out / 'armed.json').is_file())
        result = json.loads((self.out / 'result.json').read_bytes())
        self.assertTrue(result['complete'] and result['restored'])
        self.assertEqual(result['source_overlap'], 'unverified')
        self.assertEqual(result['summary']['sha256'], self.device.digest)
        self.assertEqual(result['unique_packet_joins'], 0)

    def test_fresh_marker_launches_after_bounded_delay(self):
        self.write_trigger()
        with (patch.object(t.time, 'monotonic_ns', return_value=500),
              patch.object(t.time, 'time_ns', side_effect=[990_000_000, 1_350_000_000]),
              patch.object(t.time, 'sleep') as sleep):
            result = t.trigger(self.obs, 100)
        self.assertEqual(result['connected'], self.lease)
        self.assertEqual(result['age_ns'], 450_000_000)
        sleep.assert_called_once()

    def test_wrong_or_expired_observer_cannot_fire(self):
        with (patch.object(t.time, 'monotonic_ns', return_value=500),
              patch.object(t.time, 'time_ns', return_value=1_350_000_000)):
            self.write_trigger(disconnected={})
            with self.assertRaises(RuntimeError):
                t.trigger(self.obs, 100)
            self.write_trigger()
            with self.assertRaises(RuntimeError):
                t.trigger(self.obs, 301)
            self.lease.update(host_unix_ns=1)
            self.write_trigger()
            with self.assertRaises(RuntimeError):
                t.trigger(self.obs, 100)
            self.lease.update(host_unix_ns=900_000_000)
            self.uart += b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=0 irq=0\n'
            self.write_trigger()
            with self.assertRaises(RuntimeError):
                t.trigger(self.obs, 100)

    def test_unarmed_or_timed_out_restores_without_reading(self):
        with (patch.object(t, 'trigger', side_effect=TimeoutError),
              self.assertRaises(TimeoutError)):
            t.run_window(self.trial, self.receiver, IQ)
        self.assertTrue(self.receiver.state['restored'])
        self.assertFalse(self.receiver.state['captures'])

    def test_uncertain_read_retained_once_even_on_failure(self):
        self.device.capture_exit = 2
        with (patch.object(t.rf, 'DUAL_SAMPLES', 65537),
              patch.object(t, 'trigger', return_value={}), self.assertRaises(RuntimeError)):
            t.run_window(self.trial, self.receiver, IQ)
        self.assertEqual(sum('iio_readdev ' in cmd for cmd in self.device.calls), 1)
        self.assertTrue(self.receiver.state['restored'])
        self.assertFalse(self.receiver.state['captures'][0]['remote_deleted'])
        self.assertFalse(json.loads((self.out / 'result.json').read_bytes())['complete'])

    def test_bad_identity_scan_owner_or_idle_state_refuse_before_mutation(self):
        for field, value in [('boot', 'other'), ('buffer', '1'), ('mask', ['1'] * 4),
                             ('length', '65536'), ('columns', (1, 0, 2, 3))]:
            old = getattr(self.device, field)
            setattr(self.device, field, value)
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                t.run_window(self.trial, self.receiver, IQ)
            setattr(self.device, field, old)
        self.serial = 'another-radio'
        with self.assertRaises(RuntimeError):
            t.run_window(self.trial, self.receiver, IQ)
        self.assertFalse(self.device.writes)
        self.assertFalse((self.out / 'armed.json').exists())

    def test_single_trial(self):
        from coupler_rf import FANGGE_VENDOR_MEDIA_PARKED_PAIR as pair
        aux = dict(enabled_if_ready=True, scans=33554432, attempts=1, repeat=0,
                   channels=['RX1 antenna','RX2 309 coupler'], center_hz=2441000000,
                   rate=16000000, bandwidth_hz=10000000)
        plan = dict(ws63_signed=pair[0], ws63_package=pair[1], parked_ingress=True,
                    role_order='FangGe G / WS63 23121309 T', fault_group=True,
                    rounds=1, retry=0, passive_iq_auxiliary=aux)
        t.check_window(plan)
        for change in (dict(retry=1),dict(rounds=2),dict(parked_ingress=False),
                       dict(ws63_package='unknown'),dict(passive_iq_auxiliary=aux | dict(scans=4096))):
            with self.assertRaises(ValueError):
                t.check_window(plan | change)

    def cdc1(self):
        self.enterContext(patch.object(t, 'TRIALS', self.trial))
        trial = self.trial/t.CDC1_TRIAL
        trial.mkdir()
        aux = dict(enabled_if_ready=True, scans=t.rf.DUAL_SAMPLES, attempts=1, repeat=0,
                   channels=['RX1 antenna','RX2 309 coupler'], center_hz=2441000000,
                   rate=16000000, bandwidth_hz=10000000, required_before_boot=True,
                   trigger_delay_ns=t.DELAY_NS, boot=t.BOOT, serial=t.DEVICE)
        plan = dict(ws63_trial=t.CDC1_TRIAL, ccm_dual_version=1, passive_iq_auxiliary=aux)
        (trial/'plan.json').write_text(json.dumps(plan))
        return trial, plan

    def test_cdc1_separate_approval_and_fixed_directory(self):
        trial, plan = self.cdc1()
        with patch('hi3372_peer.observe_309.check_ccm_dual_plan', create=True) as approve:
            self.assertTrue(t.requires_receiver(trial, plan))
            approve.assert_called_once_with(plan)
            for bad in (dict(tx_wire_version=1), dict(parked_ingress=True), dict(ccm_dual_version=True),
                        dict(ccm_dual_version=2), dict(ws63_trial=self.trial.name)):
                with self.assertRaises(ValueError):
                    t.check_window(plan | bad)
            for bad in (dict(boot='old'), dict(serial='wrong'), dict(trigger_delay_ns=t.DELAY_NS+1),
                        dict(required_before_boot=False), dict(attempts=2), dict(repeat=1)):
                with self.assertRaises(ValueError):
                    t.check_window(plan | dict(passive_iq_auxiliary=plan['passive_iq_auxiliary'] | bad))
            with self.assertRaises(ValueError):
                t.requires_receiver(self.trial, plan)
            approve.side_effect = ValueError('unfrozen')
            with self.assertRaisesRegex(ValueError,'unfrozen'):
                t.requires_receiver(trial, plan)

    def test_cdc1_requires_live_lock_and_unchanged_plan(self):
        trial, plan = self.cdc1()
        folder = trial/'passive-transition'
        folder.mkdir()
        arm = folder/'armed.json'
        profile = trial/'profile'
        profile.touch()
        base = dict(armed_monotonic_ns=t.time.monotonic_ns(),armed_unix_ns=t.time.time_ns(),
                    plan_sha256=hashlib.sha256((trial/'plan.json').read_bytes()).hexdigest(),
                    boot=t.BOOT, serial=t.DEVICE, complete=False, restored=False, delay_ns=t.DELAY_NS)
        with (patch.object(t,'PROFILE',profile), profile.open('rb') as lock,
              patch('hi3372_peer.observe_309.check_ccm_dual_plan',create=True)):
            t.atomic(arm,base)
            with self.assertRaisesRegex(ValueError, 'lease'):
                t.require_armed(trial)
            t.fcntl.flock(lock,t.fcntl.LOCK_EX)
            t.require_armed(trial)
            for bad in (dict(delay_ns=1), dict(restored=True), dict(complete=True), dict(plan_sha256=''),
                        dict(armed_monotonic_ns=0), dict(armed_unix_ns=0), dict(serial='x'), dict(boot='x')):
                t.atomic(arm,base|bad)
                with self.assertRaises(ValueError):
                    t.require_armed(trial)
            t.atomic(arm,base)
            (folder/'trigger.json').touch()
            with self.assertRaises(ValueError):
                t.require_armed(trial)

    def test_cdc1_changed_plan_restores_before_capture(self):
        trial, _ = self.cdc1()
        path = trial/'plan.json'
        expected = hashlib.sha256(path.read_bytes()).hexdigest()
        def changed(*args):
            path.write_text('{}')
            return dict(request_monotonic_ns=1)
        with (patch.object(t, 'trigger', side_effect=changed),
              self.assertRaisesRegex(RuntimeError,'changed after arming')):
            t.run_window(trial, self.receiver, IQ, frozen_sha=expected)
        self.assertTrue(self.receiver.state['restored'])
        self.assertFalse(self.receiver.state['captures'])

    def test_cdc1_once_and_no_automatic_retry(self):
        trial, _ = self.cdc1()
        expected = hashlib.sha256((trial/'plan.json').read_bytes()).hexdigest()
        with (patch.object(t.rf, 'DUAL_SAMPLES', 65537),
              patch.object(t, 'trigger', return_value={'request_monotonic_ns':1})):
            t.run_window(trial, self.receiver, IQ, frozen_sha=expected)
        self.assertEqual(sum('iio_readdev ' in cmd for cmd in self.device.calls),1)
        self.assertTrue(self.receiver.state['restored'])
        self.assertEqual(json.loads((self.out/'result.json').read_bytes())['plan_sha256'],expected)

    def test_profile_pin_rejects_substitution(self):
        self.assertEqual(json.loads(t.pinned(t.PROFILE, t.PROFILE_SHA))['dual_iq'], t.rf.DUAL_PROFILE)
        with self.assertRaises(ValueError):
            t.pinned(t.PROFILE, t.HOSTS_SHA)

    def test_required_receiver_lease_expires_and_tracks_trial(self):
        plan = json.dumps(dict(ws63_trial=self.trial.name, tx_wire_version=1)).encode()
        (self.trial/'plan.json').write_bytes(plan)
        base = dict(plan_sha256=hashlib.sha256(plan).hexdigest(), armed_monotonic_ns=t.time.monotonic_ns(),
                    armed_unix_ns=t.time.time_ns(), boot=t.BOOT, serial=t.DEVICE, complete=False, restored=False)
        marker = self.out/'armed.json'
        profile = self.trial/'profile'
        profile.touch()
        with patch.object(t, 'PROFILE', profile), patch.object(t, 'check_window'), profile.open('rb') as lock:
            t.atomic(marker, base)
            with self.assertRaisesRegex(ValueError, 'lease'):
                t.require_armed(self.trial)
            t.fcntl.flock(lock, t.fcntl.LOCK_EX)
            t.require_armed(self.trial)
            for bad in (dict(serial='foreign'), dict(boot='prior'), dict(restored=True), dict(complete=True),
                        dict(plan_sha256=''), dict(armed_monotonic_ns=0), dict(armed_unix_ns=0)):
                t.atomic(marker, base | bad)
                with self.assertRaises(ValueError):
                    t.require_armed(self.trial)
            t.atomic(marker, base)
            for name in ('trigger.json', 'result.json'):
                (self.out/name).touch()
                with self.assertRaises(ValueError):
                    t.require_armed(self.trial)
                (self.out/name).unlink()

    def test_operator_authentication_uses_one_pinned_openssh_request(self):
        with patch.object(t.subprocess, 'run') as run:
            t.operator_login('pinned', 'fresh')
        run.assert_called_once()
        cmd, = run.call_args.args
        self.assertTrue(run.call_args.kwargs['check'])
        self.assertEqual(cmd[-1], 'root@' + t.HOST)
        for option in ('NumberOfPasswordPrompts=1', 'StrictHostKeyChecking=yes', 'UserKnownHostsFile=pinned',
                       'ConnectionAttempts=1', 'UpdateHostKeys=no', 'ClearAllForwardings=yes'):
            self.assertIn(option, cmd)
        self.assertNotIn('input', run.call_args.kwargs)


if __name__ == '__main__':
    unittest.main()
