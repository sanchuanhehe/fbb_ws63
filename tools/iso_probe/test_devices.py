"""Configuration-only checks; never open UARTs or reset a board."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from devices import load_devices


class DeviceMappingTests(unittest.TestCase):
    def test_validate_and_snapshot_override(self):
        good = {'23121301': {'uart': '/dev/serial/by-path/test-a'},
                '23121305': {'uart': '/dev/serial/by-path/test-b'}}
        invalid = [{}, {**good, '23121302': {'uart': '/dev/c'}},
                   {**good, '23121305': good['23121301']},
                   {**good, '23121305': {'uart': 'relative'}},
                   {**good, '23121305': {'uart': None}}]
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory); source = out / 'input.json'
            with patch.dict(os.environ, WS63_DEVICES=str(source)):
                for data in invalid:
                    with self.subTest(data=data):
                        source.write_text(json.dumps(data))
                        with self.assertRaises(ValueError): load_devices(out)
                        self.assertFalse((out / 'devices.json').exists())
                source.write_text(json.dumps(good))
                self.assertEqual(load_devices(out), good)
                self.assertEqual(json.loads((out / 'devices.json').read_text()), good)


if __name__ == '__main__': unittest.main()
