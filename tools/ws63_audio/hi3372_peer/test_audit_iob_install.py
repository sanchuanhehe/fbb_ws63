"""No probe access. The positive replay uses the original local capture if present."""
import unittest

from audit_iob_install import audit, code_windows, compressed_jump, PROBE, WINDOWS
from audit_radio_reference import ROOT


class ControllerInstall(unittest.TestCase):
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
