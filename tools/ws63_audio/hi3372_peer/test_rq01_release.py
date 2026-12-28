"""Sealed G inputs, an in-memory P2 model and explicitly fake A/B receipts."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import rq01_release as q
import test_loader_member_events as legacy
from test_loader_media_stages import flipped


class DirectRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before,cls.after=q.images()
        # Independent same-size fixture, as in test_loader_member_events. Exact
        # SHA is that of the earlier vendor-prepared RQ01 install file.
        back=q.read(q.g.PACK/'restore.fwpkg')
        _,off,length,*_=q.d.ITEM.unpack_from(back,12+q.d.ITEM.size)
        cls.pack=dict(install=back[:off]+cls.after+back[off+length:], restore=back)
        if q.sha(cls.pack['install'])!=q.INSTALL:
            raise ValueError('fixture differs from the previously prepared package')

    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name).resolve()
        self.file=self.root/'source.fwpkg'
        self.file.write_bytes(self.pack['install'])
        self.out=self.root/'new'

    def test_exact_pair_no_new_loader_or_expansion(self):
        result=q.prepare(self.file,self.out)
        self.assertEqual(q.check(self.out),result)
        self.assertEqual(q.sha(self.before),q.prior.FULL)
        self.assertEqual(q.sha(self.after),q.FULL)
        self.assertEqual(len(self.after),296*4096)
        self.assertEqual(self.before[-288:],self.after[-288:])
        self.assertEqual((self.out/'restore.fwpkg').read_bytes(),self.pack['restore'])
        self.assertNotEqual(self.pack['restore'],q.read(q.g.PACK/'install.fwpkg'))
        self.assertEqual(q.read(self.out/'expected-extension.bin'),b'')
        manifest=json.loads(q.read(self.out/'manifest.json'))
        self.assertEqual(manifest['items'],q.ITEMS)
        self.assertEqual((manifest['start'],manifest['end'],manifest['tail'],
                          manifest['restore_target']), (0x2d000,0x155000,288,q.d.MEMBER_EVENTS_RELEASE))
        self.assertEqual([row['offset'] for row in json.loads(q.read(self.out/'sectors.json'))],
                         list(range(0x2d000,0x155000,4096)))
        with self.assertRaises(FileExistsError):
            q.prepare(self.file,self.out)

    def test_refuse_wrong_packages_and_old_metadata(self):
        for wrong in (self.pack['restore'],q.read(q.g.PACK/'install.fwpkg'),flipped(self.pack['install'],-1)):
            self.file.write_bytes(wrong)
            with self.assertRaises(ValueError):
                q.prepare(self.file,self.out)
            self.assertFalse(self.out.exists())
        self.file.write_bytes(self.pack['install'])
        q.prepare(self.file,self.out)
        for path in self.out.iterdir():
            raw=path.read_bytes()
            path.write_bytes(flipped(raw,-1) if raw else b'X')
            with self.assertRaises(ValueError):
                q.check(self.out)
            path.write_bytes(raw)
        (self.out/'manifest.json').write_bytes(q.read(q.g.PACK/'manifest.json'))
        with self.assertRaises(ValueError):
            q.check(self.out)

    def test_prior_restoration_required_and_partial_not_offered(self):
        q.prepare(self.file,self.out)
        marker=self.root/'flash3372'
        marker.mkdir()
        latest=marker/'after.bin'
        latest.write_bytes(self.before)
        stub=q.prior.artifacts()
        with patch.object(q.prior,'INSTALL',self.root),patch.object(q.prior,'receipt') as receipt:
            receipt.side_effect=ValueError('unverified restore')
            with self.assertRaisesRegex(ValueError,'unverified restore'):
                q.arguments(self.out,'install')
            receipt.side_effect=None
            for action in ('install','restore'):
                receipt.return_value=stub|dict(flash_sha256=q.g.FULL)
                with self.assertRaises(ValueError):
                    q.arguments(self.out,action)
                receipt.return_value=stub
                for wrong in (self.before[:-1],self.after,flipped(self.before,-1),
                              q.read(q.g.INSTALL/'flash3372/after.bin')):
                    latest.write_bytes(wrong)
                    with self.assertRaises(ValueError):
                        q.arguments(self.out,action)
                latest.write_bytes(self.before)
                self.assertEqual(q.arguments(self.out,action),dict(
                    action=action,original=self.before,installed=self.after,pkg=self.pack[action],
                    window=296*4096,partial=None))
            with self.assertRaises(ValueError):
                q.arguments(self.out,'partial')

    def test_reject_wrong_sdk_archive_or_digest(self):
        with patch.object(q,'SEAL','a'*64):
            with self.assertRaises(ValueError):
                q.images()
        for key in ('TAIL','ELF','AUDIT','SIGNED','FULL'):
            with patch.object(q,key,'b'*64):
                with self.assertRaises(ValueError):
                    q.images()

    def test_reuse_both_directions_and_all_head_tail_failures(self):
        # SRAM-only 0x154000 guard (install), full B4, D2, full B4, and
        # every head/tail fault at either side. Uses no live adapter.
        legacy.MemberEventsLoader.test_ram_only_full_read_before_and_after(self)


if __name__=='__main__':
    unittest.main()
