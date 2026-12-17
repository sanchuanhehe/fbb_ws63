"""Offline checks only. Never open a serial port or execute OpenOCD."""
import subprocess
import unittest

import deploy_309 as dep
import media_observe as o
import media_ac2 as stock


class MediaAc2(unittest.TestCase):
    def test_protected_receipt_predecessor_and_extent(self):
        trial=stock.RECEIPT
        before,after=dep.images(trial)
        self.assertEqual(before[:0x197000],dep.images(stock.GUARD)[1])
        self.assertEqual(len(before),0x198000)
        self.assertEqual(len(after),0x198000)
        self.assertEqual(after[stock.RECEIPTED.length:],b'\xff'*3136)
        for name in ('preimage309','readback309'):
            cfg=dep.expected_cfg(trial/name,'TEST_ONLY')
            self.assertEqual(cfg.count(b' 0x230000 0x198000'),1)
            self.assertIn(str(trial/name/'application.bin').encode(),cfg)
        launch=stock.observer(o,stock.GUARD_SETUP,stock.RECEIPT_SETUP)
        self.assertIn(b'deploy_309.py" receipt-check',launch)
        self.assertNotIn(stock.GUARD.name.encode(),launch)
        self.assertIn(stock.RECEIPT.name.encode(),launch)
        self.assertEqual(stock.prior(o,trial)['prior_ack'],stock.GUARD_PARKED)
        with self.assertRaises(ValueError):
            dep.ready(stock.GUARD,idle=False)

    def test_guard_only_over_installed_ac2(self):
        trial=stock.GUARD
        before,after=dep.images(trial)
        self.assertEqual(before,o.read(stock.TRIAL/'readback309/application.bin'))
        self.assertEqual(before,dep.images(stock.TRIAL)[1])
        self.assertEqual(len(after),0x197000)
        self.assertEqual(after[stock.GUARDED.length:], b'\xff'*3200)
        nonce='a'*32
        self.assertEqual(dep.marker(True,'PLAN',nonce,trial),'MEDIA_GUARD_PREIMAGE_AP1=PLAN-'+nonce)
        self.assertEqual(dep.marker(False,'PLAN',nonce,trial),'MEDIA_GUARD_AP1=PLAN-'+nonce)
        for name in ('preimage309','readback309'):
            cfg=dep.expected_cfg(trial/name,'TEST_ONLY')
            self.assertEqual(cfg.count(b' 0x230000 0x197000'),1)
            self.assertIn(str(trial/name/'application.bin').encode(),cfg)
        self.assertEqual(stock.prior(o,trial)['prior_ack'],stock.AC2_PARKED)
        self.assertEqual(stock.isolate_program(o,trial),stock.isolate_program(o))
        launcher=stock.observer(o,stock.AC2_SETUP,stock.GUARD_SETUP)
        self.assertEqual(launcher.count(b'guard-check'),1)
        self.assertNotIn(stock.TRIAL.name.encode(),launcher)
        subprocess.run(['bash','-n'],input=launcher,timeout=5,check=True)

    def test_no_rearm_after_ac2(self):
        self.assertEqual(dep.plan(stock.TRIAL),stock.AC2_PLAN)
        for trial in (stock.TRIAL,stock.OLD):
            with self.assertRaisesRegex(ValueError,'closed hardware window'):
                dep.ready(trial)
            with self.assertRaisesRegex(ValueError,'closed hardware window'):
                o.operation(trial,'isolate')

    def test_extended_preimage(self):
        before, after = dep.images(stock.TRIAL)
        self.assertEqual(len(before), len(after))
        self.assertEqual(len(before), stock.STOCK.end - 0x230000)
        self.assertEqual(after[stock.STOCK.length:], b'\xff' * 3840)
        for name in ('preimage309', 'readback309'):
            cmd = dep.expected_cfg(stock.TRIAL/name, 'TEST_ONLY')
            self.assertEqual(cmd.count(b' 0x230000 0x197000'), 1)
            self.assertIn(str(stock.TRIAL/name/'application.bin').encode(), cmd)
            self.assertNotIn(b'0x196000', cmd)
        self.assertIn(b'0x196000', dep.expected_cfg(stock.OLD/'preimage309','TEST_ONLY'))

    def test_only_reset_parked_g(self):
        code = stock.isolate_program(o)
        self.assertNotIn(b'dump_image', code)
        self.assertNotIn(b'flash ', code)
        self.assertEqual(code.count(b'hi3372_chip_reset run'), 1)
        sim = b"""proc init {} {}
proc echo {s} {puts $s}
proc hi3372_mcpu_status {} {return {DMSTATUS 0x123 authenticated 1 allrunning 1 allhalted 0}}
proc hi3372_chip_reset {mode} {return {request_sent 1}}
proc sleep {n} {}
proc shutdown {} {}
"""
        outcome = subprocess.run(['tclsh'], input=sim+code, capture_output=True, timeout=5, check=True)
        self.assertFalse(outcome.stderr)
        self.assertEqual([s.split(b'=')[0] for s in outcome.stdout.splitlines()],
                         [b'BEFORE',b'PMU',b'BOOT_SAMPLE_0',b'BOOT_SAMPLE_1',b'PEER_STAGE_OK'])

    def test_no_prior_trial_launch(self):
        command = stock.observer(o,stock.ART/'hi3372-media-stages-setup-20261217',
                                 stock.ART/'hi3372-media-ac2-setup-20261217')
        self.assertEqual(command.count(b'ac2-check'),1)
        self.assertNotIn(stock.OLD.name.encode(),command)
        self.assertNotIn(b'media-check',command)
        self.assertEqual(command.count(b'--operator-login'),1)
        self.assertIn(b'armed.json',command)
        subprocess.run(['bash','-n'],input=command,timeout=5,check=True)
