import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from verify_evidence import verify


class EvidenceIntegrity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.payload = self.root / 'payload.bin'
        self.payload.write_bytes(b'original PCM evidence')
        self.hash = hashlib.sha256(self.payload.read_bytes()).hexdigest()
        self.index = self.root / 'result.json'

    def write(self, files):
        self.index.write_text(json.dumps({'files': files}))

    def test_index_relative_and_absolute_are_read_only(self):
        self.write({'payload.bin': self.hash, str(self.payload): self.hash})
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        result = verify(self.index, 'index', self.root)
        self.assertTrue(result['pass'])
        self.assertFalse(result['full_acceptance'])
        self.assertEqual(result['matched'], 2)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_build_records(self):
        self.write({'payload.bin': {'sha256': self.hash, 'size': 21}})
        self.assertTrue(verify(self.index, 'build')['pass'])
        self.assertFalse(verify(self.index, 'index', self.root)['pass'])
        self.write({'payload.bin': self.hash})
        self.assertFalse(verify(self.index, 'build')['pass'])

    def test_corrupt_missing_and_bad_hash_all_reported(self):
        self.write({'payload.bin': '0' * 64, 'missing': self.hash, 'invalid': 'x'})
        result = verify(self.index, 'index', self.root)
        self.assertFalse(result['pass'])
        self.assertEqual(len(result['failures']), 3)
        self.assertEqual(result['matched'], 0)

    def test_empty_or_duplicate_manifest_rejected(self):
        for raw in ('{"files": {}}', '{"files":{"a":"x","a":"y"}}', '[]', '{}'):
            self.index.write_text(raw)
            with self.assertRaises(ValueError):
                verify(self.index, 'index', self.root)

    def test_build_escape_and_symlink_rejected(self):
        build = self.root / 'build'
        build.mkdir()
        manifest = build / 'manifest.json'
        (build / 'link').symlink_to(self.payload)
        for name in ('../payload.bin', str(self.payload), 'link'):
            manifest.write_text(json.dumps({'files': {name: {'sha256': self.hash}}}))
            result = verify(manifest, 'build')
            self.assertFalse(result['pass'], name)
            self.assertIn('escapes', result['failures'][0]['error'])


if __name__ == '__main__':
    unittest.main()
