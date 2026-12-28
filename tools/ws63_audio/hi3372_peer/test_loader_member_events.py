"""Offline MEMBER_EVENTS loader tests. Real archived bytes, simulated P2 only."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import loader_download as d
from test_loader_download import Loader
from test_loader_media_stages import ART, MG, STOCK, SIZE, flipped

SIGNED = ART/'hi3372-member-events-sdk-20261228/controlled/application_signed.bin'
PRIOR = ART/'hi3372-media-stages-20261217'
READBACK = PRIOR/'flash3372/after.bin'
PARENT = d.MEDIA_STAGES_RELEASE
RELEASE = d.MEMBER_EVENTS_RELEASE


class MemberEventsLoader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = json.loads(d.RELEASES.read_text())
        cls.stock, cls.base, cls.child = STOCK.read_bytes(), MG.read_bytes(), SIGNED.read_bytes()
        cls.before = READBACK.read_bytes()
        cls.after = cls.child + cls.before[len(cls.child):]
        # Independent expected bytes from the previous, same-length vendor package.
        old = (PRIOR/'verified-pack/install.fwpkg').read_bytes()
        d.package_image(old,cls.before,SIZE)
        _,offset,length,*_ = d.ITEM.unpack_from(old,12+d.ITEM.size)
        cls.pack = dict(restore=old,install=old[:offset]+cls.after+old[offset+length:])
        cls.manifest = dict(start=d.START,end=0x155000,xip=d.XIP+d.START,tail=448,
            loader_sha256=d.LOADER,signed_candidate_sha256=d.sha(cls.child),
            signed_predecessor_sha256=d.sha(cls.base),restore_target=PARENT,
            predecessor_readback_sha256=d.sha(cls.before),offline_only=False,readback_bytes=SIZE,
            items={op:dict(fwpkg=d.sha(cls.pack[op]),transferred=d.sha(blob))
                   for op,blob in (('install',cls.after),('restore',cls.before))})

    def spans(self, before, base=None, child=None):
        return d.release_spans(self.stock,self.child if child is None else child,
            self.base if base is None else base,from_controller_group=True,predecessor_window=before)

    def test_single_registered_pair_and_full_receipt(self):
        d.check_media_stages_readback(READBACK,self.before)
        self.assertEqual(d.controller_followup(self.profiles,self.child,self.base),RELEASE)
        self.assertEqual(d.MEDIA_RESTORE_SPANS[PARENT],SIZE)
        self.assertEqual(d.MEDIA_SAME_WINDOW[RELEASE],PARENT)
        self.assertEqual(d.MEDIA_SAME_WINDOW[PARENT],d.PROTECTION_ZERO)
        self.assertEqual(d.MEMBER_EVENTS_ITEMS,self.manifest['items'])
        self.assertEqual(d.MEMBER_EVENTS_ITEMS['restore'],d.MEDIA_STAGES_ITEMS['install'])
        self.assertEqual(self.spans(self.before),(self.before,self.after))
        self.assertEqual((d.START,d.START+SIZE,len(self.child)),(0x2d000,0x155000,1211968))
        self.assertEqual(self.before[-448:],self.after[-448:])
        for pos in (0,SIZE-d.SECTOR):
            self.assertNotEqual(self.before[pos:pos+d.SECTOR],self.after[pos:pos+d.SECTOR])
        with self.assertRaisesRegex(ValueError,'ambiguous member events'):
            d.controller_followup(dict(self.profiles,alias=self.profiles[RELEASE]),self.child,self.base)

    def test_preimage_span_signed_and_profile_changes(self):
        for wrong in (None,self.base,self.before[:-1],self.before+bytes(d.SECTOR),self.after,
                      flipped(self.before,0),flipped(self.before,len(self.child)),flipped(self.before,-1)):
            with self.assertRaises(ValueError):
                self.spans(wrong)
        for pos in (0,-1):
            with self.assertRaises(ValueError):
                self.spans(self.before,base=flipped(self.base,pos))
            with self.assertRaises(ValueError):
                self.spans(self.before,child=flipped(self.child,pos))
        for change in (dict(extra_sector=True),dict(preserve_predecessor_window=True),
                       dict(parent_protection_mode=0),dict(predecessor=d.PROTECTION_ZERO),
                       dict(installed_window_sha256='bad'),dict(preserved_tail_sha256='bad'),
                       dict(predecessor_window_sha256='bad'),dict(signed_bytes=len(self.child)-1)):
            profiles = deepcopy(self.profiles)
            profiles[RELEASE].update(change)
            with patch.object(d,'RELEASES') as registry:
                registry.read_text.return_value = json.dumps(profiles)
                with self.assertRaises(ValueError):
                    self.spans(self.before)
        for change in (dict(offline=True),dict(extension_readback=b'')):
            with self.assertRaises(ValueError):
                d.prepare(None,None,self.before,self.after,self.child,self.base,self.before,
                          same_window_predecessor=PARENT,**change)

    def test_copied_receipts_never_reach_packer_or_port(self):
        with tempfile.TemporaryDirectory() as stage:
            root = Path(stage)
            for name in ('flash.bin','after.bin','expected-predecessor.bin'):
                copy = root/name
                copy.write_bytes(self.before)
                args = ['loader_download.py',str(STOCK),str(SIGNED),'--from-controller-group',str(MG)]
                for op in (['prepare',stage,stage],['apply','install',stage,stage],
                           ['apply','restore',stage,stage],['boot','install',stage,stage]):
                    with patch.object(sys,'argv',args+op+['--predecessor-readback',str(copy)]), \
                         patch('rom_handshake.p2_port',side_effect=AssertionError('unexpected UART')), \
                         patch('subprocess.run',side_effect=AssertionError('unexpected packer')):
                        with self.assertRaisesRegex(ValueError,'original media stages'):
                            d.main()
            alias = root/'alias'
            alias.symlink_to(READBACK)
            with self.assertRaises(ValueError):
                d.check_media_stages_readback(alias,self.before)

    def test_receipt_seal_and_full_uart_required(self):
        with tempfile.TemporaryDirectory() as stage:
            root = Path(stage)
            flash = root/'flash3372'
            flash.mkdir()
            with patch.object(d,'MEDIA_STAGES_ARCHIVE',root):
                (root/'SHA256SUMS').write_bytes(b'')
                with self.assertRaisesRegex(ValueError,'archive'):
                    d.check_media_stages_readback(flash/'after.bin',self.before)
                (root/'SHA256SUMS').write_bytes((PRIOR/'SHA256SUMS').read_bytes())
                for name in ('before.bin','before-extension.bin','after.bin','events.jsonl','rx.uart','tx.uart'):
                    p = flash/name
                    p.write_bytes((READBACK.parent/name).read_bytes())
                d.check_media_stages_readback(flash/'after.bin',self.before)
                (flash/'tx.uart').write_bytes(flipped((flash/'tx.uart').read_bytes(),-1))
                with self.assertRaisesRegex(ValueError,'unsealed'):
                    d.check_media_stages_readback(flash/'after.bin',self.before)

    def test_pair_is_pinned_in_both_directions(self):
        for op,data in (('install',self.after),('restore',self.before)):
            def verify(record, prior=PARENT):
                d.verify_package_manifest(record,self.before,op,self.pack[op],data,same_window_predecessor=prior)
            verify(self.manifest)
            for wrong in (None,d.PROTECTION_ZERO,d.CCM_SELECTOR_RELEASE,RELEASE):
                with self.assertRaises(ValueError):
                    verify(self.manifest,wrong)
            for change in (dict(start=0),dict(end=0x156000),dict(tail=1680),dict(offline_only=True),
                           dict(readback_bytes=SIZE-4096),dict(parent_protection={}),dict(pending_extension={}),
                           dict(restore_target=d.PROTECTION_ZERO),dict(signed_candidate_sha256='bad'),
                           dict(signed_predecessor_sha256='bad'),dict(predecessor_readback_sha256='bad')):
                with self.assertRaises(ValueError):
                    verify(self.manifest|change)
            for name in self.pack:
                for field in ('fwpkg','transferred'):
                    record = deepcopy(self.manifest)
                    record['items'][name][field] = 'bad'
                    with self.assertRaises(ValueError):
                        verify(record)

    def test_ram_only_full_read_before_and_after(self):
        for op,prior,target in (('install',self.before,self.after),('restore',self.after,self.before)):
            guard = [(0x154000,4096)] if op=='install' else []
            reads = guard+[(d.START,SIZE)]*2
            for problem in [None]+[(i,pos) for i in range(len(reads)) for pos in (0,-1)]:
                line = Loader(target)
                seen = []
                def read(cpu,addr,n):
                    index = len(seen)
                    seen.append((addr,n))
                    data = target if cpu.completed else prior
                    data = data[addr-d.START:addr-d.START+n]
                    return flipped(data,problem[1]) if problem and problem[0]==index else data
                with self.subTest(action=op,fault=problem), tempfile.TemporaryDirectory() as stage:
                    out = Path(stage)/'receipt'
                    args = (line,read,op,self.before,self.after,self.pack[op],out)
                    if problem:
                        with self.assertRaisesRegex(ValueError,'differing NOR offset'):
                            d.apply(*args,window=SIZE)
                        self.assertEqual(line.completed,problem[0]==len(reads)-1)
                        self.assertEqual(seen,reads[:problem[0]+1])
                        self.assertNotIn('readback-confirmed',(out/'events.jsonl').read_text())
                    else:
                        self.assertEqual(d.apply(*args,window=SIZE),target)
                        self.assertEqual(seen,reads)
                        self.assertEqual((out/'before.bin').read_bytes(),prior)
                        self.assertEqual((out/'after.bin').read_bytes(),target)


if __name__=='__main__':
    unittest.main()
