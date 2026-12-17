"""Offline checks only. Never open a serial port or execute OpenOCD."""
import subprocess
import unittest

import deploy_309 as dep
import media_observe as o
import media_ac2 as stock


class MediaAc2(unittest.TestCase):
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
