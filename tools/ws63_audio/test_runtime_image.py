import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import runtime_image


class ApplicationReadbackTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        root_patch = patch.object(runtime_image, 'ROOT', root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.output = root / 'artifacts' / 'readback'
        self.output.parent.mkdir()
        self.build = root / 'candidate'
        self.build.mkdir()
        self.image = b'signed application'
        files = {}
        for name, data in (('ws63-audio.elf', b'elf'), ('ws63-audio-sign.bin', self.image)):
            (self.build / name).write_bytes(data)
            files[name] = {'sha256': hashlib.sha256(data).hexdigest()}
        (self.build / 'manifest.json').write_text(json.dumps({'files': files}))
        self.serial = '23121309'
        self.flash = self.build / 'flash.json'
        self.quiet = self.build / 'snapshot.json'
        self.flash_metadata = dict(serial=self.serial, flash_exit=0, reset_exit=0, coupler_rf=True,
            application_begin=0x230000, application_end=0x231000,
            image_sha256=files['ws63-audio-sign.bin']['sha256'])
        self.flash.write_text(json.dumps(self.flash_metadata))
        self.quiet.write_text(json.dumps(dict(serial=self.serial, quiet=True, resumed=True,
            ELF_sha256=files['ws63-audio.elf']['sha256'], flash_record=str(self.flash))))

    def capture(self, **options):
        return runtime_image.capture(self.serial, self.build, self.output, self.flash, self.quiet,
            application_only=True, **options)

    def test_coupler_mode_required_before_device_access(self):
        with patch.object(runtime_image.subprocess, 'Popen') as popen:
            for options in ({}, {'coupler_rf': 1}):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    self.capture(**options)
            self.assertFalse(self.output.exists())
            popen.assert_not_called()

    def test_application_range_and_flash_profile_must_match(self):
        with patch.object(runtime_image.subprocess, 'Popen') as popen:
            for wrong in (dict(application_begin=0x200000), dict(application_end=0x232000),
                          dict(coupler_rf=False)):
                self.flash.write_text(json.dumps(dict(self.flash_metadata, **wrong)))
                with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                    self.capture(coupler_rf=True)
            self.assertFalse(self.output.exists())
            popen.assert_not_called()

    def test_single_application_read_requires_exact_erased_padding(self):
        padded = self.image.ljust(4096, b'\xff')
        for observed, expected in ((padded, True), (padded[:-1] + b'\x00', False)):
            with self.subTest(expected=expected):
                self.output = self.output.parent / str(expected)

                def read_device(command, stdout, **unused):
                    config = Path(command[-1]).read_text()
                    self.assertEqual(config.count('ws63_ap1_dump '), 1)
                    self.assertIn('adapter serial 23121309\n', config)
                    self.assertIn('set WS63_FLASH 0\n', config)
                    self.assertIn('} 0x230000 0x1000\n', config)
                    (self.output / 'application.bin').write_bytes(observed)
                    stdout.write(b'CODE_BEGIN=running\nCODE_END=running\n')
                    return Mock(pid=1234, wait=Mock(return_value=0))

                with patch.object(runtime_image.subprocess, 'Popen', side_effect=read_device):
                    report = self.capture(coupler_rf=True)
                self.assertIs(report['pass_'], expected)
                self.assertIs(report['full_acceptance'], False)
                self.assertNotIn('dispatch', report)

    def test_read_failure_preserves_cpu_observation_and_rejects_incomplete_range(self):
        def read_device(command, stdout, **unused):
            config = Path(command[-1]).read_text()
            self.assertLess(config.index('if {[catch {'), config.index('ws63_ap1_dump '))
            self.assertLess(config.index('echo READBACK_FAILED=1'), config.index('echo CODE_END='))
            (self.output / 'application.bin').write_bytes(self.image)
            stdout.write(b'CODE_BEGIN=running\nREADBACK_FAILED=1\nCODE_END=running\n')
            return Mock(pid=1234, wait=Mock(return_value=0))

        with patch.object(runtime_image.subprocess, 'Popen', side_effect=read_device):
            report = self.capture(coupler_rf=True)
        self.assertTrue(report['CPU_running'])
        self.assertTrue(report['readback_failed'])
        self.assertEqual(report['range_bytes'], {'application': len(self.image)})
        self.assertFalse(report['whole_application_matches'])
        self.assertFalse(report['pass_'])

    def test_default_readback_still_requires_full_runtime_checks(self):
        serial = '23121301'
        self.flash.write_text(json.dumps(dict(self.flash_metadata, serial=serial, coupler_rf=False)))
        quiet = json.loads(self.quiet.read_text())
        self.quiet.write_text(json.dumps(dict(quiet, serial=serial)))
        dumps = {
            'application': self.image.ljust(4096, b'\xff'),
            'sram': b'executable', 'policy': bytes.fromhex('06140a0105ffffff'),
            'dispatch': b'irq table', 'registration': (0x180000).to_bytes(4, 'little'),
            'finish-TCM': b'bad finish code',
        }
        ranges = {name: (0x230000, len(data)) for name, data in dumps.items()}

        def read_device(command, stdout, **unused):
            self.assertEqual(Path(command[-1]).read_text().count('ws63_ap1_dump '), len(dumps))
            for name, data in dumps.items():
                (self.output / f'{name}.bin').write_bytes(data)
            stdout.write(b'CODE_BEGIN=running\nCODE_END=running\n')
            return Mock(pid=1234, wait=Mock(return_value=0))

        with (patch.object(runtime_image, 'runtime_ranges',
                return_value=(ranges, b'expected finish code', {'gle_dispatcher': 0x180000})),
              patch.object(runtime_image, 'verify_runtime', return_value={'pass': True}),
              patch.object(runtime_image, 'runtime_dispatch', return_value={'dispatch': []}),
              patch.object(runtime_image.subprocess, 'Popen', side_effect=read_device)):
            report = runtime_image.capture(serial, self.build, self.output, self.flash, self.quiet)
        self.assertTrue(report['whole_application_matches'])
        self.assertFalse(report['TCM_matches'])
        self.assertFalse(report['pass_'])
