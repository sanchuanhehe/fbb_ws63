"""SAME_MEMBER is a same-span successor of one sealed MEMBER_EVENTS receipt. RAM P2 only."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import loader_download as d
import test_loader_member_events as prior
from test_loader_media_stages import ART, SIZE, STOCK, flipped

SIGNED = ART/'hi3372-same-member-g-sdk-20261228/linked/application_signed.bin'
READBACK = ART/'hi3372-member-events-20261228/flash3372/after.bin'
PARENT = d.MEMBER_EVENTS_RELEASE
RELEASE = d.SAME_MEMBER_RELEASE


class SameMemberLoader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = json.loads(d.RELEASES.read_text())
        cls.stock, cls.base, cls.child = STOCK.read_bytes(), prior.SIGNED.read_bytes(), SIGNED.read_bytes()
        cls.before = READBACK.read_bytes()
        cls.after = cls.child + cls.before[len(cls.child):]
        # Independently reproduce both expected packages from the previous original SDK wrapper.
        old = (ART/'hi3372-member-loader-check-20261228/verified-pack/install.fwpkg').read_bytes()
        d.package_image(old, cls.before, SIZE)
        _, offset, length, *_ = d.ITEM.unpack_from(old, 12 + d.ITEM.size)
        cls.pack = dict(restore=old, install=old[:offset] + cls.after + old[offset+length:])
        cls.manifest = dict(start=d.START, end=0x155000, xip=d.XIP+d.START, tail=1104,
            loader_sha256=d.LOADER, signed_candidate_sha256=d.sha(cls.child),
            signed_predecessor_sha256=d.sha(cls.base), restore_target=PARENT,
            predecessor_readback_sha256=d.sha(cls.before), offline_only=False, readback_bytes=SIZE,
            items={op:dict(fwpkg=d.sha(cls.pack[op]), transferred=d.sha(blob))
                   for op, blob in (('install', cls.after), ('restore', cls.before))})

    def spans(self, before, base=None, child=None):
        return d.release_spans(self.stock, self.child if child is None else child,
            self.base if base is None else base, from_controller_group=True, predecessor_window=before)

    def test_same_296_sectors_and_inherited_tail(self):
        d.check_member_events_readback(READBACK, self.before)
        self.assertEqual(d.controller_followup(self.profiles, self.child, self.base), RELEASE)
        self.assertEqual((d.MEDIA_SAME_WINDOW[RELEASE], d.MEDIA_RESTORE_SPANS[PARENT]), (PARENT, SIZE))
        self.assertEqual(d.SAME_MEMBER_ITEMS, self.manifest['items'])
        self.assertEqual(d.SAME_MEMBER_ITEMS['restore'], d.MEMBER_EVENTS_ITEMS['install'])
        self.assertEqual(self.spans(self.before), (self.before, self.after))
        self.assertEqual((d.START, d.START+SIZE, len(self.child)), (0x2d000, 0x155000, 1211312))
        self.assertEqual(self.after[-1104:], self.base[-656:] + self.before[-448:])
        pages = [i//d.SECTOR for i in range(0, SIZE, d.SECTOR)
                 if self.before[i:i+d.SECTOR] != self.after[i:i+d.SECTOR]]
        self.assertEqual((pages[0], pages[-1], len(pages)), (0, 295, 282))
        with self.assertRaisesRegex(ValueError, 'ambiguous same member'):
            d.controller_followup(dict(self.profiles, alias=self.profiles[RELEASE]), self.child, self.base)

    def test_wrong_signed_pair_tail_or_registry(self):
        for wrong in (None, self.base, self.before[:-1], self.before+bytes(d.SECTOR), self.after,
                      flipped(self.before, 0), flipped(self.before, -1104), flipped(self.before, -1)):
            with self.assertRaises(ValueError):
                self.spans(wrong)
        for pos in (0, -1):
            with self.assertRaises(ValueError):
                self.spans(self.before, base=flipped(self.base, pos))
            with self.assertRaises(ValueError):
                self.spans(self.before, child=flipped(self.child, pos))
        for change in (dict(extra_sector=True), dict(preserve_predecessor_window=True),
                       dict(parent_protection_mode=0), dict(predecessor=d.MEDIA_STAGES_RELEASE),
                       dict(installed_window_sha256='bad'), dict(preserved_tail_sha256='bad'),
                       dict(predecessor_window_sha256='bad'), dict(signed_bytes=len(self.child)-1)):
            profiles = deepcopy(self.profiles)
            profiles[RELEASE].update(change)
            with patch.object(d, 'RELEASES') as registry:
                registry.read_text.return_value = json.dumps(profiles)
                with self.assertRaises(ValueError):
                    self.spans(self.before)
        for change in (dict(offline=True), dict(extension_readback=b'')):
            with self.assertRaises(ValueError):
                d.prepare(None, None, self.before, self.after, self.child, self.base, self.before,
                          same_window_predecessor=PARENT, **change)

    def test_cli_rejects_noncanonical_receipts_before_port_or_packer(self):
        with tempfile.TemporaryDirectory() as stage, \
             patch('rom_handshake.p2_port', side_effect=AssertionError('unexpected UART')), \
             patch('subprocess.run', side_effect=AssertionError('unexpected packer')):
            args = ['loader_download.py', str(STOCK), str(SIGNED), '--from-controller-group', str(prior.SIGNED)]
            copy = Path(stage)/'after.bin'
            copy.write_bytes(self.before)
            alias = Path(stage)/'alias'
            alias.symlink_to(READBACK)
            for op in (['prepare',stage,stage], ['apply','install',stage,stage],
                       ['apply','restore',stage,stage], ['boot','install',stage,stage]):
                for path in (copy, alias):
                    with patch.object(sys, 'argv', args+op+['--predecessor-readback', str(path)]):
                        with self.assertRaisesRegex(ValueError, 'original member events'):
                            d.main()
            for op in ('install', 'restore'):
                opts = ['apply', op, stage, stage, '--predecessor-readback', str(READBACK),
                        '--verified-partial', str(copy)]
                with patch.object(sys, 'argv', args+opts):
                    with self.assertRaisesRegex(ValueError, 'partial'):
                        d.main()

    def test_sealed_flash_transcript_required(self):
        with tempfile.TemporaryDirectory() as stage:
            root = Path(stage)
            flash = root/'flash3372'
            flash.mkdir()
            with patch.object(d, 'MEMBER_EVENTS_ARCHIVE', root):
                (root/'SHA256SUMS').write_bytes((prior.PRIOR/'SHA256SUMS').read_bytes())
                with self.assertRaisesRegex(ValueError, 'archive'):
                    d.check_member_events_readback(flash/'after.bin', self.before)
                (root/'SHA256SUMS').write_bytes((READBACK.parents[1]/'SHA256SUMS').read_bytes())
                for name in ('before.bin','before-extension.bin','after.bin','events.jsonl','rx.uart','tx.uart'):
                    (flash/name).write_bytes((READBACK.parent/name).read_bytes())
                d.check_member_events_readback(flash/'after.bin', self.before)
                for path in flash.iterdir():
                    data = path.read_bytes()
                    path.write_bytes(flipped(data, -1))
                    with self.assertRaisesRegex(ValueError, 'unsealed'):
                        d.check_member_events_readback(flash/'after.bin', self.before)
                    path.write_bytes(data)

    def test_both_packages_pinned(self):
        for op, data in (('install',self.after), ('restore',self.before)):
            def verify(record, parent=PARENT):
                d.verify_package_manifest(record, self.before, op, self.pack[op], data, same_window_predecessor=parent)
            verify(self.manifest)
            for wrong in (None, d.MEDIA_STAGES_RELEASE, d.PROTECTION_ZERO, RELEASE):
                with self.assertRaises(ValueError):
                    verify(self.manifest, wrong)
            for change in (dict(start=0), dict(end=0x156000), dict(tail=448), dict(offline_only=True),
                           dict(readback_bytes=SIZE-4096), dict(parent_protection={}), dict(pending_extension={}),
                           dict(restore_target=d.MEDIA_STAGES_RELEASE), dict(signed_candidate_sha256='bad'),
                           dict(signed_predecessor_sha256='bad'), dict(predecessor_readback_sha256='bad')):
                with self.assertRaises(ValueError):
                    verify(self.manifest | change)
            for name in self.pack:
                for field in ('fwpkg','transferred'):
                    record = deepcopy(self.manifest)
                    record['items'][name][field] = 'bad'
                    with self.assertRaises(ValueError):
                        verify(record)

    def test_simulated_p2_and_head_tail_failures(self):
        # Reuse both directions and every first/last-byte failure of the same hardware range.
        prior.MemberEventsLoader.test_ram_only_full_read_before_and_after(self)


if __name__ == '__main__':
    unittest.main()
