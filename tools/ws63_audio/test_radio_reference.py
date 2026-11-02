#!/usr/bin/env python3
"""Fail-closed provenance checks using temporary copies, never real SDK edits."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit_radio_reference as audit


class RadioReferenceTests(unittest.TestCase):
    def test_changed_archive_rejected(self):
        with tempfile.TemporaryDirectory(prefix='ws63-radio-test-') as tmp:
            root = Path(tmp)
            archive = root / 'changed.a'
            archive.write_bytes(b'not the pinned archive')
            with patch.object(audit, 'ARCHIVES', (('test', archive, '0' * 64, ()),)):
                report = audit.collect(root / 'out')
            self.assertFalse(report['passed'])
            self.assertIn('SHA-256 changed', report['errors'][0])

    def test_retained_object_corruption_rejected(self):
        with tempfile.TemporaryDirectory(prefix='ws63-radio-test-') as tmp:
            root = Path(tmp)
            label, archive, digest, members = audit.ARCHIVES[0]
            retained = root / 'libsle_service/objects' / members[0]
            retained.parent.mkdir(parents=True)
            retained.write_bytes(b'changed object')
            with patch.object(audit, 'DEFAULT_REFERENCE', root), patch.object(
                    audit, 'ARCHIVES', ((label, archive, digest, members[:1]),)):
                report = audit.collect(root / 'out')
            self.assertFalse(report['passed'])
            self.assertIn('retained member mismatch', report['errors'][0])

    def test_missing_source_rejected(self):
        with tempfile.TemporaryDirectory(prefix='ws63-radio-test-') as tmp:
            root = Path(tmp)
            with patch.object(audit, 'ARCHIVES', ()), patch.object(
                    audit, 'SOURCES', {'missing': root / 'missing'}):
                report = audit.collect(root / 'out')
            self.assertFalse(report['passed'])
            self.assertTrue(report['errors'])

    def test_existing_evidence_never_overwritten(self):
        with tempfile.TemporaryDirectory(prefix='ws63-radio-test-') as tmp:
            root = Path(tmp)
            retained = root / 'result.json'
            retained.write_bytes(b'original evidence')
            with self.assertRaises(FileExistsError):
                audit.collect(root)
            self.assertEqual(retained.read_bytes(), b'original evidence')


if __name__ == '__main__':
    unittest.main()
