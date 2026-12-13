"""No probe access. The positive replay uses the original local capture if present."""
import unittest

from audit_iob_install import audit, beqz_a0, code_windows, compressed_jump, PROBE, WINDOWS
from audit_radio_reference import ROOT


class ControllerInstall(unittest.TestCase):
    def test_schedule_branches_require_a0_and_equality(self):
        self.assertEqual(beqz_a0(0x54c42, bytes.fromhex("1dc1")), 0x54c68)
        self.assertEqual(beqz_a0(0x54c4e, bytes.fromhex("09cd")), 0x54c68)
        self.assertEqual(beqz_a0(0x54c92, bytes.fromhex("11cd")), 0x54cae)
        for wrong in ('1de1', '9dc1', '1cc1'):
            with self.assertRaisesRegex(ValueError, 'beqz'):
                beqz_a0(0x54c42, bytes.fromhex(wrong))

    def test_tx_pd_pair_is_not_interchangeable_with_clock(self):
        root = ROOT/'artifacts/ws63-audio'
        paths = [root/'hi3372-iob-setter-20261213/session.log',
                 root/'hi3372-tx-handoff-20261213/sdk/application.elf',
                 root/'build-fangge-media-309-tx-pd-20261213/ws63-audio.elf']
        if not all(p.is_file() for p in paths):
            self.skipTest('local paired evidence unavailable')
        log, g, t = paths[0].read_text(), paths[1].read_bytes(), paths[2].read_bytes()
        route = audit(log, t, sender=g)['unicast']
        self.assertEqual(route['request_type'], 0)
        self.assertEqual(route['explicit_enable_call_requires_type'], 1)
        self.assertEqual(route['before_enqueue'], [0x54ac4, 0x3ebc4])
        self.assertIsNone(route['actual_execution'])
        self.assertIsNone(route['later_reconfiguration'])
        self.assertIsNone(route['effective_air_inputs'])
        for tx, host in ((t, None), (t, g[:-1]), (t[:-1], g), (g, t)):
            with self.assertRaises(ValueError):
                audit(log, tx, sender=host)

    def test_forward_and_backward_jump(self):
        self.assertEqual(compressed_jump(0x96f32, bytes.fromhex('f5aa')), 0x9712e)
        self.assertEqual(compressed_jump(0x96fda, bytes.fromhex('91aa')), 0x9712e)
        self.assertEqual(compressed_jump(0x54c6c, bytes.fromhex('a13d'), True), 0x54ac4)
        with self.assertRaises(ValueError):
            compressed_jump(0x54c6c, bytes.fromhex('a13d'))

    def test_missing_closure(self):
        with self.assertRaisesRegex(ValueError, 'probe'):
            code_windows('ENVELOPE_ROM_OK')
        with self.assertRaisesRegex(ValueError, 'running cores'):
            code_windows(f'Using CMSIS-DAPv2 interface with serial={PROBE}\nENVELOPE_RESET=confirmed')

    def test_pinned_board_evidence(self):
        root = ROOT/'artifacts/ws63-audio'
        log = root/'hi3372-iob-setter-20261213/session.log'
        elf = root/'build-fangge-media-309-rxpd-20261213/ws63-audio.elf'
        if not log.exists() or not elf.exists():
            self.skipTest('local board evidence unavailable')
        text, raw = log.read_text(), elf.read_bytes()
        result = audit(text, raw)
        self.assertEqual(result['dispatch']['halfword_offsets'], [54, 56, 58, 60])
        self.assertIsNone(result['mic'])
        self.assertIsNone(result['runtime_execution'])
        self.assertEqual(sum(len(d) for d in code_windows(text).values()), 272)
        for pc in WINDOWS:
            tag = f'base={pc:#010x} bytes='
            with self.assertRaises(ValueError):
                code_windows(text.replace(tag, tag+'ff'))
        for remove in (PROBE, 'OFFSET_TRACE cleanup=running', 'ENVELOPE_ROM_OK'):
            with self.assertRaises(ValueError):
                code_windows(text.replace(remove, ''))
        with self.assertRaises(ValueError):
            audit(text, raw[:-1])
