#!/usr/bin/env python3
"""Fail-closed provenance checks using temporary copies, never real SDK edits."""
from pathlib import Path
import json
import struct
import tempfile
import unittest
from unittest.mock import patch

import audit_radio_reference as audit


class RadioReferenceTests(unittest.TestCase):
    def test_schedule_image_table_mapping_and_zero_segment(self):
        data=audit.HI3372_CONTROLLER.read_bytes()
        segments=audit.image_segments(data)
        self.assertEqual(len(segments),11)
        self.assertEqual(segments[7],dict(index=7,type=3,start=0x24000,end=0x7da10,
            load=0x90214540,file_offset=0x7540))
        self.assertEqual(segments[8]['start'],segments[8]['end'])
        for offset,value in ((0x300,12),(0x304,1),(0x308+7*20+8,0x23ffe),
                             (0x308+7*20+12,0),(0x308+7*20+16,0)):
            changed=bytearray(data);struct.pack_into('<I',changed,offset,value)
            with self.assertRaises(ValueError):audit.image_segments(changed)
        with self.assertRaises(ValueError):audit.image_segments(data[:0x300])

    def test_schedule_elf_preserves_runtime_vma_and_bytes(self):
        data=b'\x40\x9a\x13\x05\xd5\x07'
        elf=audit.text_elf(data,0x52602)
        self.assertEqual(elf[:7],b'\x7fELF\x01\x01\x01')
        self.assertEqual(struct.unpack_from('<H',elf,18)[0],243)
        table=struct.unpack_from('<I',elf,32)[0]
        self.assertEqual(struct.unpack_from('<III',elf,table+40+12),(0x52602,52,len(data)))
        self.assertEqual(elf[52:52+len(data)],data)

    def test_schedule_section_rejects_gaps_duplicate_and_nonhex(self):
        valid='Contents of section .data.test:\n 0000 204e0000 50000505  XXXXXXXX\n'
        self.assertEqual(audit.section_bytes(valid,'.data.test'),bytes.fromhex('204e000050000505'))
        for bad in (valid+valid,valid.replace('0000','0004'),valid.replace('204e','ZZZZ')):
            with self.assertRaises(ValueError):audit.section_bytes(bad,'.data.test')

    def test_schedule_reproduction_and_independent_table_vectors(self):
        with tempfile.TemporaryDirectory(prefix='ws63-schedule-test-') as tmp:
            out=Path(tmp)/'out';report=audit.schedule_reference(out)
            self.assertTrue(report['passed'],report['errors'])
            self.assertFalse(report['sync_envelope_reference']['h2_h5_mode_mapping_proven'])
            self.assertEqual(report['sync_envelope_reference']['hi3372']['configured_h_byte'],0x10c01)
            for label,address in (('hi3322','0x217d8'),('hi3372','0x3bc3a')):
                self.assertIn(address,report['instruction_anchors'][label])
            tables=json.loads((out/'static-tables.json').read_text())
            self.assertEqual([v['group_us'] for v in tables['groups'].values()],
                             [20000,20000,10000,5000,10000])
            self.assertEqual(tables['groups']['hi3372-1v8']['sdu_interval_us'],[5000,5000])
            self.assertEqual(tables['members']['hi3322-L4']['max_pdu'],[1445,0])
            self.assertEqual(tables['members']['hi3372-4']['mcs_raw'],[8,8])
            self.assertEqual(tables['members']['hi3372-1v8']['max_sdu'],[0,80])
            original=(out/'result.json').read_bytes()
            with self.assertRaises(FileExistsError):audit.schedule_reference(out)
            self.assertEqual((out/'result.json').read_bytes(),original)

    def test_schedule_changed_controller_rejected(self):
        with tempfile.TemporaryDirectory(prefix='ws63-schedule-test-') as tmp:
            root=Path(tmp);image=root/'changed.bin';image.write_bytes(b'changed')
            with patch.object(audit,'HI3372_CONTROLLER',image):
                report=audit.schedule_reference(root/'out')
            self.assertFalse(report['passed'])
            self.assertIn('image version mismatch',report['errors'][0])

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
