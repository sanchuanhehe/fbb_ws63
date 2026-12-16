"""Run the fixed-span ACPU transfer against a RAM model of the documented loader protocol."""
import binascii
import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from loader_download import (
    START, SPAN, CAP_SPAN, CONFIG_SPAN, SOURCE_SPAN, CONTROLLER_SPAN, MEMBER_TRACE_SPAN, XIP, FOTA, SAMPLE, ERASED,
    HOST_PATH_SPAN, MEDIA_SPAN, HOST_TAIL_SPAN, HOST_TAIL_RELEASE, HOST_TAIL_PARENT, HOST_FAULT_RELEASE,
    HOST_START_RELEASE, HOST_HANDOFF_RELEASE, HOST_LEAD_RELEASE, HOST_DISPATCH_RELEASE, HOST_CANCEL_RELEASE, HOST_START_SPAN,
    GROUP_INSTALL_RELEASE, GROUP_INSTALL_SPAN, MEMBER_CLOCK_RELEASE, MEMBER_HISTORY_RELEASE, MEMBER_QUEUE_RELEASE,
    MEMBER_AUTH_RELEASE, CCM_SELECTOR_RELEASE, CCM_SELECTOR_SPAN,
    LOADER, apply, controller_followup, d2_ready, download_command,
    prepare, release_spans, scratch_test, transmit, verify_package_manifest,
)
from loader_upload import command as export_command


class Loader:
    def __init__(self, image, refuse=False, drop_seq=None, scratch=False):
        self.image = image
        self.refuse = refuse
        self.drop_seq = drop_seq
        self.seq = 0
        self.offset = 0
        self.pending = bytearray()
        self.ended = False
        self.completed = False
        self.scratch = scratch
        self.rx = bytearray()
        self.tx = bytearray()

    def send(self, data):
        if data[:4] == bytes.fromhex("efbeadde"):
            assert not self.seq and not self.pending
            assert struct.unpack("<IHBBIIIBBH", data)[:-1] == (0xdeadbeef, 24, 0xd2, 0x2d,
                    XIP + (FOTA if self.scratch else START), len(self.image), len(self.image), 0, 255)
            assert int.from_bytes(data[-2:], 'little') == binascii.crc_hqx(data[:-2], 0)
            ack = bytes.fromhex('efbeadde0c00e11e') + (b'\xa5\x01' if self.refuse else b'\x5a\xa5')
            self.pending += ack + struct.pack('<H', binascii.crc_hqx(ack,0))
            if not self.refuse:
                self.pending += b'C'
        elif data == b'\x04':
            assert self.offset == len(self.image)
            self.ended = True
            self.pending += b'\x06\x06C'
        else:
            flag, seq, inverse = data[:3]
            payload = data[3:-2]
            assert seq + inverse == 255 and binascii.crc_hqx(payload,0) == int.from_bytes(data[-2:],'big')
            if flag == 1:
                assert seq == 0 and len(payload) == 128
                if self.seq == 0:
                    name = b'scratch.bin' if self.scratch else b'application_signed.bin'
                    assert payload == (name + b'\0' + hex(len(self.image)).encode()).ljust(128, b'\0')
                    self.seq = 1
                    self.pending += b'\x06C'
                else:
                    assert self.ended and not any(payload)
                    self.completed = True
                    self.pending += b'\x06'
            else:
                assert flag == 2 and seq == self.seq % 256 and len(payload)==1024
                assert payload == self.image[self.offset:self.offset+1024]
                self.offset += 1024
                self.pending += b'\x15' if self.seq == self.drop_seq else b'\x06'
                self.seq += 1

    def take(self, count, seconds):
        if len(self.pending) < count:
            raise TimeoutError("fixture drained")
        out = bytes(self.pending[:count])
        del self.pending[:count]
        return out

    def ack(self, seconds):
        assert self.completed and not self.pending
        return 0x5a, 0xa5


class Downloads(unittest.TestCase):
    image = bytes([i%251 for i in range(1024)]) * (SPAN//1024)

    def test_short_predecessor_preserves_previously_inherited_bytes(self):
        parent, child = b'prior', b'sequel'
        inherited = (parent + b'old').ljust(CONTROLLER_SPAN, b'\xff')
        record = dict(predecessor='prior', signed_bytes=len(child), signed_sha256=hashlib.sha256(child).hexdigest(),
                      predecessor_window_sha256=hashlib.sha256(inherited).hexdigest())
        profiles = {'prior': dict(signed_bytes=len(parent), signed_sha256=hashlib.sha256(parent).hexdigest())}
        names = [f'native-controller-group-309-r{x}' for x in range(2, 7)]
        profiles.update({name: dict(signed_sha256='historical') for name in names})
        profiles['native-open-309-r1'] = record
        blank = b'\xff' * CONTROLLER_SPAN
        with patch('loader_download.RELEASES') as releases, patch('loader_download.images') as images:
            releases.read_text.return_value = json.dumps(profiles)
            images.side_effect = lambda original, signed, _: (original, signed + original[len(signed):])
            for bad in (None, parent + blank[len(parent):], inherited[:-1]):
                with self.assertRaisesRegex(ValueError, 'full pinned predecessor readback required'):
                    release_spans(blank, child, parent, from_controller_group=True, predecessor_window=bad)
            before, after = release_spans(blank, child, parent, from_controller_group=True, predecessor_window=inherited)
        self.assertEqual(before, inherited)
        self.assertEqual(after, child + inherited[len(child):])

    def test_shorter_followup_keeps_the_full_pinned_window(self):
        parent = b'p' * (CONTROLLER_SPAN - 128)
        child = b'c' * (CONTROLLER_SPAN - 1024)
        inherited = b'other bytes'.ljust(MEMBER_TRACE_SPAN - len(parent), b'\xff')
        prior = parent + inherited
        blank = b'\xff' * MEMBER_TRACE_SPAN
        profiles = {
            'prior': dict(signed_bytes=len(parent), signed_sha256=hashlib.sha256(parent).hexdigest()),
            'native-incoming-open-309-r1': dict(predecessor='prior', signed_bytes=len(child),
                signed_sha256=hashlib.sha256(child).hexdigest(), preserve_predecessor_window=True,
                predecessor_window_sha256=hashlib.sha256(prior).hexdigest()),
        }

        def image_window(original, signed, digest):
            self.assertEqual(hashlib.sha256(signed).hexdigest(), digest)
            span = (len(signed) + 4095) & ~4095
            return original[:span], signed + original[len(signed):span]

        with patch('loader_download.RELEASES') as releases, patch('loader_download.images', side_effect=image_window):
            releases.read_text.return_value = json.dumps(profiles)
            for bad in (None, prior[:CONTROLLER_SPAN], parent + bytes(len(inherited))):
                with self.assertRaisesRegex(ValueError, 'full pinned predecessor readback required'):
                    release_spans(blank, child, parent, from_controller_group=True, predecessor_window=bad)
            before, after = release_spans(blank, child, parent, from_controller_group=True, predecessor_window=prior)
        self.assertEqual(before, prior)
        self.assertEqual(len(after), MEMBER_TRACE_SPAN)
        self.assertEqual(after, child + prior[len(child):])

    def test_profile_requires_frozen_pair_and_full_matching_readback(self):
        parent, child = bytes(1142976), bytes(1146608)
        for image, previous in ((parent, parent), (child, None)):
            with self.assertRaisesRegex(ValueError, "signed release length"):
                release_spans(b"", image, previous)
        with self.assertRaisesRegex(ValueError, "wrong original partition"):
            release_spans(bytes(SPAN), child, parent)
        for seen, err in ((None, "readback of installed predecessor required"),
                          (self.image[:-1], "bytes, expected"), (bytes(SPAN), "first differing NOR")):
            with self.assertRaisesRegex(ValueError, err):
                prepare(None, None, self.image, b"", child, parent, seen)

    def test_application_transfer(self):
        m = Loader(self.image)
        transmit(m, self.image, lambda *a, **kw: None)
        self.assertEqual(m.offset, 1146880)
        self.assertTrue(m.completed)

    def test_capability_release_has_a_distinct_fixed_window(self):
        extended = self.image + b"y" * 8192
        m = Loader(extended)
        with self.assertRaisesRegex(ValueError, "wrong application span"):
            transmit(m, extended, lambda *args: None)
        self.assertFalse(m.tx)
        transmit(m, extended, lambda *args, **kwargs: None, window=CAP_SPAN)
        self.assertTrue(m.completed)
        self.assertEqual(m.offset, CAP_SPAN)
        command = download_command(False, CAP_SPAN + 4096)
        self.assertEqual(struct.unpack_from("<II",command,12),(CAP_SPAN+4096,)*2)
        for window, scratch in ((HOST_PATH_SPAN + 4096, False), (SPAN + 4096, False), (CAP_SPAN, True)):
            with self.assertRaisesRegex(ValueError, "unknown download window"):
                download_command(scratch, window)

    def test_host_path_release_preserves_real_previous_tail_and_stock_extension(self):
        parent = b'P' * (MEMBER_TRACE_SPAN - 1488)
        prior = parent.ljust(MEMBER_TRACE_SPAN, b'I')
        child = b'H' * (HOST_PATH_SPAN - 2544)
        stock = b'S' * HOST_PATH_SPAN
        profiles = {
            'prior': dict(signed_bytes=len(parent), signed_sha256=hashlib.sha256(parent).hexdigest()),
            'stock-host-path-309': dict(predecessor='prior', extra_sector=True, signed_bytes=len(child),
                signed_sha256=hashlib.sha256(child).hexdigest(),
                predecessor_window_sha256=hashlib.sha256(prior).hexdigest()),
        }
        with patch('loader_download.RELEASES') as releases, patch('loader_download.images') as images:
            releases.read_text.return_value = json.dumps(profiles)
            images.return_value = (stock, child + stock[len(child):])
            for bad in (None, parent, prior[:-1]+b'X', prior+stock[-4096:]):
                with self.assertRaisesRegex(ValueError,'full pinned predecessor'):
                    release_spans(stock,child,parent,from_controller_group=True,predecessor_window=bad)
            before,after = release_spans(stock,child,parent,from_controller_group=True,predecessor_window=prior)
        self.assertEqual(before, prior+stock[-4096:])
        self.assertEqual(after, child+stock[-2544:])
        self.assertEqual(struct.unpack_from('<II',export_command(0x14b000,4096),8),(4096,0x7014b000))
        self.assertEqual(struct.unpack_from('<II',export_command(START,HOST_PATH_SPAN),8),
                         (HOST_PATH_SPAN,0x7002d000))
        with self.assertRaises(ValueError):
            export_command(0x14c000,4096)

    def test_host_path_deferred_extension_evidence_is_exact_and_release_specific(self):
        previous = self.image.ljust(MEMBER_TRACE_SPAN,b'p')
        before = previous + b't'*4096
        sha = lambda data: hashlib.sha256(data).hexdigest()
        ext = dict(offset=0x14b000, size=4096, expected_sha256=sha(before[-4096:]))
        manifest = dict(offline_only=False, readback_bytes=MEMBER_TRACE_SPAN, pending_extension=ext,
                        predecessor_readback_sha256=sha(previous),
                        items=dict(install=dict(fwpkg=sha(b'pkg'), transferred=sha(b'payload'))))
        verify_package_manifest(manifest,before,'install',b'pkg',b'payload')
        for bad in (dict(offline_only=True),dict(readback_bytes=HOST_PATH_SPAN),
                    dict(pending_extension=dict(ext,offset=0x14a000)),dict(pending_extension=None),
                    dict(pending_extension=dict(ext,expected_sha256=sha(bytes(4096))))):
            with self.assertRaises(ValueError):
                verify_package_manifest(dict(manifest,**bad),before,'install',b'pkg',b'payload')
        with self.assertRaises(ValueError):
            verify_package_manifest(manifest,previous,'install',b'pkg',b'payload')

    def test_path_guard_needs_all_287_sectors_and_preserves_tail(self):
        parent = b'P' * (HOST_PATH_SPAN - 2544)
        prior = parent.ljust(HOST_PATH_SPAN, b'T')
        child = b'C' * (HOST_PATH_SPAN - 2192)
        sha = lambda data: hashlib.sha256(data).hexdigest()
        profiles = {
            'prior': dict(signed_bytes=len(parent), signed_sha256=sha(parent)),
            'stock-host-path-guard-309': dict(predecessor='prior', signed_bytes=len(child),
                signed_sha256=sha(child), predecessor_window_sha256=sha(prior))
        }
        stock = b'S' * HOST_PATH_SPAN
        with patch('loader_download.RELEASES') as fixtures, patch('loader_download.images') as images:
            fixtures.read_text.return_value = json.dumps(profiles)
            images.return_value = (stock,child+stock[len(child):])
            for bad in (None,prior[:MEMBER_TRACE_SPAN],parent,prior[:-1]+b'!'):
                with self.assertRaisesRegex(ValueError,'full pinned predecessor'):
                    release_spans(stock,child,parent,from_controller_group=True,predecessor_window=bad)
            before,after = release_spans(stock,child,parent,from_controller_group=True,predecessor_window=prior)
        self.assertEqual(before,prior)
        self.assertEqual(after,child+b'T'*2192)
        for extension in (prior[-4096:],b''):
            with self.assertRaisesRegex(ValueError,'same whole application window'):
                prepare(None,None,before,after,child,parent,prior,extension,same_window_predecessor='prior')
        with self.assertRaisesRegex(ValueError,'incomplete predecessor'):
            prepare(None,None,before,after,child,parent,prior[:MEMBER_TRACE_SPAN],same_window_predecessor='prior')
        manifest = dict(offline_only=False,readback_bytes=HOST_PATH_SPAN,restore_target='prior',
                        predecessor_readback_sha256=sha(prior),
                        items=dict(restore=dict(fwpkg=sha(b'pkg'), transferred=sha(before))))
        verify_package_manifest(manifest,before,'restore',b'pkg',before,same_window_predecessor='prior')
        pending = dict(offset=0x14b000,size=4096,expected_sha256=sha(prior[-4096:]))
        for bad in (dict(restore_target='other'),dict(readback_bytes=MEMBER_TRACE_SPAN),
                    dict(predecessor_readback_sha256=sha(parent)),
                    dict(readback_bytes=MEMBER_TRACE_SPAN,pending_extension=pending,
                         predecessor_readback_sha256=sha(prior[:MEMBER_TRACE_SPAN]))):
            with self.assertRaises(ValueError):
                verify_package_manifest(dict(manifest,**bad),before,'restore',b'pkg',before,
                                        same_window_predecessor='prior')

    def test_media_icb_same_span_keeps_tail_and_rejects_other_predecessors(self):
        parent=b'P'*(MEDIA_SPAN-2720)
        prior=parent.ljust(MEDIA_SPAN,b'T')
        child=b'M'*(MEDIA_SPAN-1952)
        sha=lambda b: hashlib.sha256(b).hexdigest()
        name='stock-native-media-309'
        profiles={name:dict(signed_bytes=len(parent),signed_sha256=sha(parent)),
            'stock-native-media-icb-309':dict(predecessor=name,predecessor_window_sha256=sha(prior),
                signed_bytes=len(child),signed_sha256=sha(child))}
        with patch('loader_download.RELEASES') as fixture, patch('loader_download.images') as images:
            fixture.read_text.return_value=json.dumps(profiles)
            images.return_value=(bytes(MEDIA_SPAN),child.ljust(MEDIA_SPAN,b'S'))
            for bad in (None,prior[:-1],prior[:-1]+b'X'):
                with self.assertRaises(ValueError):
                    release_spans(b'',child,parent,from_controller_group=True,predecessor_window=bad)
            before,after=release_spans(b'',child,parent,from_controller_group=True,predecessor_window=prior)
        self.assertEqual((before,after),(prior,child+prior[-1952:]))
        manifest=dict(offline_only=False,start=START,end=START+MEDIA_SPAN,xip=XIP+START,loader_sha256=LOADER,
            restore_target=name,readback_bytes=MEDIA_SPAN,predecessor_readback_sha256=sha(prior),
            items=dict(install=dict(fwpkg=sha(b'pkg'),transferred=sha(after))))
        verify_package_manifest(manifest,before,'install',b'pkg',after,same_window_predecessor=name)
        for bad in (dict(pending_extension={}),dict(restore_target='stock-host-path-guard-309'),
                    dict(readback_bytes=HOST_PATH_SPAN),dict(predecessor_readback_sha256=sha(parent))):
            with self.assertRaises(ValueError):
                verify_package_manifest(dict(manifest,**bad),before,'install',b'pkg',after,same_window_predecessor=name)

    def test_media_down_pins_same_span_and_both_transfer_directions(self):
        self.check_pinned_media_pair('stock-native-media-icb-309', 'stock-native-media-down-309', 1952, 1648)

    def test_media_flow_pins_down_readback_and_both_transfer_directions(self):
        self.check_pinned_media_pair('stock-native-media-down-309', 'stock-native-media-flow-309', 1648, 256)

    def test_media_clock_pins_flow_readback_and_both_transfer_directions(self):
        self.check_pinned_media_pair('stock-native-media-flow-309', 'stock-native-media-clock-309', 256, 32)

    def test_tail_pins_clock_full_previous_and_extension_for_both_transfers(self):
        self.assertEqual((MEDIA_SPAN, HOST_TAIL_SPAN), (1196032, 1200128))
        self.check_pinned_expansion(HOST_TAIL_PARENT, HOST_TAIL_RELEASE, MEDIA_SPAN, HOST_TAIL_SPAN, 32, 3280)

    def test_start_pins_fault_full_previous_and_extension_for_both_transfers(self):
        self.assertEqual((HOST_TAIL_SPAN, HOST_START_SPAN), (1200128, 1204224))
        self.check_pinned_expansion(HOST_FAULT_RELEASE, HOST_START_RELEASE, HOST_TAIL_SPAN, HOST_START_SPAN, 304, 2896)

    def test_group_install_requires_host_cancel_tail_and_one_stock_sector(self):
        self.assertEqual(GROUP_INSTALL_SPAN, 1208320)
        self.check_pinned_expansion(HOST_CANCEL_RELEASE, GROUP_INSTALL_RELEASE,
                                    HOST_START_SPAN, GROUP_INSTALL_SPAN, 16, 2928)

    def test_ccm_selector_pins_member_auth_and_one_exact_new_sector(self):
        self.assertEqual((START+GROUP_INSTALL_SPAN, START+CCM_SELECTOR_SPAN), (0x154000, 0x155000))
        self.check_pinned_expansion(MEMBER_AUTH_RELEASE, CCM_SELECTOR_RELEASE,
                                    GROUP_INSTALL_SPAN, CCM_SELECTOR_SPAN, 576, 3440)
        releases = json.loads(Path(__file__).with_name("fangge-acpu-releases.json").read_text())
        p, c = releases[MEMBER_AUTH_RELEASE], releases[CCM_SELECTOR_RELEASE]
        self.assertEqual(c["predecessor"], MEMBER_AUTH_RELEASE)
        self.assertEqual(c["predecessor_window_sha256"], p["installed_window_sha256"])
        self.assertEqual(c["predecessor_window_sha256"], "0bcf52bc01b5b6276d4ea36e7b0f7142b3a354ae50861eac46332fa1ea1695c6")
        self.assertIs(c["extra_sector"], True)
        self.assertEqual(c["extension_sha256"], hashlib.sha256(ERASED).hexdigest())
        self.assertEqual((c["signed_bytes"], c["signed_sha256"]),
                         (1208976, "4378c921e132919ea62de275d322652fd6d07c2248ea083c4f98a5b24dcb47e3"))
        self.assertEqual(c["installed_window_sha256"], "376e14e3008e50409f497296c87a342bf64b8ff8ba5b7c6f402c4b05303c1b39")
        self.assertEqual(c["restore_window_sha256"], "0efa77010fef2a08b88998f4da37dbcb833352cbd45ef92288c0b0655e0948bb")
        candidate = b"selector"
        entry = dict(signed_sha256=hashlib.sha256(candidate).hexdigest())
        with self.assertRaisesRegex(ValueError, "ambiguous CCM selector"):
            controller_followup({"other":entry, CCM_SELECTOR_RELEASE:entry}, candidate)

    def check_pinned_expansion(self, source, target, previous, window, prior_tail, tail):
        sha = lambda data: hashlib.sha256(data).hexdigest()
        parent = b'C' * (previous - prior_tail)
        prior = parent + b'X' * prior_tail
        extension = b'E' * 4096
        before = prior + extension
        candidate = b'N' * (window - tail)
        after = candidate + extension[-tail:]
        profiles = {
            source: dict(signed_bytes=len(parent), signed_sha256=sha(parent),
                                   installed_window_sha256=sha(prior)),
            target: dict(predecessor=source, extra_sector=True, signed_bytes=len(candidate),
                                    signed_sha256=sha(candidate), extension_sha256=sha(extension),
                                    predecessor_window_sha256=sha(prior), restore_window_sha256=sha(before),
                                    installed_window_sha256=sha(after)),
        }
        ext = dict(offset=START+previous, size=4096, expected_sha256=sha(extension))
        manifest = dict(offline_only=False, start=START, end=START+window, xip=XIP+START, loader_sha256=LOADER,
                        tail=tail, restore_target=source, signed_candidate_sha256=sha(candidate),
                        signed_predecessor_sha256=sha(parent), readback_bytes=previous,
                        predecessor_readback_sha256=sha(prior), pending_extension=ext,
                        items={a:dict(fwpkg=sha(a.encode()), transferred=sha(data))
                               for a,data in (('install',after),('restore',before))})
        with patch('loader_download.RELEASES') as fixture, patch('loader_download.images') as images:
            fixture.read_text.return_value = json.dumps(profiles)
            images.return_value = (bytes(previous) + extension, after)
            def spans(p=prior, app=parent):
                return release_spans(b'',candidate,app,from_controller_group=True,predecessor_window=p)
            self.assertEqual(spans(), (before,after))
            for bad in (None, parent, prior[:-1]+b'!', before):
                with self.assertRaises(ValueError):
                    spans(bad)
            with self.assertRaises(ValueError):
                spans(app=parent[:-1]+b'!')
            for change in (dict(predecessor='stock-native-media-flow-309'), dict(extra_sector=False),
                           dict(preserve_predecessor_window=True), dict(restore_window_sha256=sha(prior)),
                           dict(extension_sha256=sha(prior[-4096:])), dict(installed_window_sha256=sha(before))):
                fixture.read_text.return_value = json.dumps({**profiles, target:
                                                              dict(profiles[target],**change)})
                with self.assertRaises(ValueError):
                    spans()
            fixture.read_text.return_value = json.dumps(profiles)
            if target in (HOST_START_RELEASE, GROUP_INSTALL_RELEASE, CCM_SELECTOR_RELEASE):
                for bad in (None, parent, before, prior[:-1]+b'!'):
                    with self.assertRaises(ValueError):
                        prepare(None,None,before,after,candidate,parent,bad,offline=True)
                with self.assertRaises(ValueError):
                    prepare(None,None,before,after[:-1]+b'!',candidate,parent,prior)
            for wrong in (extension[:-1]+b'!', extension[:-1]):
                with self.assertRaises(ValueError):
                    prepare(None,None,before,after,candidate,parent,prior,wrong)
            for action, payload in (('install',after),('restore',before)):
                def verify(m, old=before):
                    verify_package_manifest(m,old,action,action.encode(),payload)
                verify(manifest)
                for old in (prior,prior[:-4096],before[:-1]+b'!'):
                    with self.assertRaises(ValueError):
                        verify(manifest,old)
                for change in (dict(restore_target='stock-native-media-flow-309'), dict(tail=prior_tail), dict(end=START+previous),
                               dict(readback_bytes=window), dict(offline_only=True),
                               dict(pending_extension=dict(ext,offset=0x150000)),
                               dict(pending_extension=dict(ext,expected_sha256=sha(prior))),
                               dict(signed_candidate_sha256=sha(parent)), dict(signed_predecessor_sha256=sha(candidate))):
                    with self.assertRaises(ValueError):
                        verify(dict(manifest,**change))
                for side in ('install','restore'):
                    items = dict(manifest['items'])
                    items[side] = dict(items[side],transferred=sha(prior))
                    with self.assertRaises(ValueError):
                        verify(dict(manifest,items=items))

    def test_fault_requires_same_full_tail_window_for_both_transfers(self):
        self.check_pinned_media_pair(HOST_TAIL_RELEASE, HOST_FAULT_RELEASE, 3280, 304, HOST_TAIL_SPAN)

    def test_handoff_requires_same_full_start_window_for_both_transfers(self):
        self.check_pinned_media_pair(HOST_START_RELEASE, HOST_HANDOFF_RELEASE, 2896, 2192, HOST_START_SPAN)

    def test_rx_lead_requires_same_full_handoff_window_for_both_transfers(self):
        self.check_pinned_media_pair(HOST_HANDOFF_RELEASE, HOST_LEAD_RELEASE, 2192, 1296, HOST_START_SPAN)

    def test_dispatch_requires_full_lead_window_and_preserves_tail(self):
        self.check_pinned_media_pair(HOST_LEAD_RELEASE, HOST_DISPATCH_RELEASE, 1296, 432, HOST_START_SPAN)

    def test_host_cancel_preserves_the_last_sixteen_bytes_and_restores_dispatch(self):
        self.check_pinned_media_pair(HOST_DISPATCH_RELEASE, HOST_CANCEL_RELEASE, 432, 16, HOST_START_SPAN)

    def test_member_clock_restores_the_entire_group_install_readback(self):
        self.check_pinned_media_pair(GROUP_INSTALL_RELEASE, MEMBER_CLOCK_RELEASE, 2928, 2128, GROUP_INSTALL_SPAN)

    def test_member_history_restores_the_entire_member_clock_readback(self):
        self.check_pinned_media_pair(MEMBER_CLOCK_RELEASE, MEMBER_HISTORY_RELEASE, 2128, 1056, GROUP_INSTALL_SPAN)

    def test_member_auth_restores_the_entire_member_queue_readback(self):
        self.check_pinned_media_pair(MEMBER_QUEUE_RELEASE, MEMBER_AUTH_RELEASE, 848, 576, GROUP_INSTALL_SPAN)

    def test_member_queue_restores_the_entire_member_history_readback(self):
        self.check_pinned_media_pair(MEMBER_HISTORY_RELEASE, MEMBER_QUEUE_RELEASE, 1056, 848, GROUP_INSTALL_SPAN)

    def test_member_queue_rejects_aliases(self):
        candidate = b"member queue"
        entry = dict(signed_sha256=hashlib.sha256(candidate).hexdigest())
        for other in (MEMBER_HISTORY_RELEASE, MEMBER_CLOCK_RELEASE, GROUP_INSTALL_RELEASE, "unregistered"):
            with self.subTest(other=other), self.assertRaisesRegex(ValueError, "ambiguous member"):
                controller_followup({other: entry, MEMBER_QUEUE_RELEASE: entry}, candidate)

    def test_member_queue_pins_history_and_original_295_sectors(self):
        releases = json.loads(Path(__file__).with_name("fangge-acpu-releases.json").read_text())
        parent = releases[MEMBER_HISTORY_RELEASE]
        target = releases[MEMBER_QUEUE_RELEASE]
        self.assertEqual((START, START + GROUP_INSTALL_SPAN, GROUP_INSTALL_SPAN // 4096), (0x2d000, 0x154000, 295))
        self.assertEqual((parent["signed_bytes"], parent["signed_sha256"]),
                         (1207264, "0b820faa68dc9484b9eedc5b709dc93e6b5585e669589f0caa2548cf21c36067"))
        self.assertEqual(target, {
            "predecessor": MEMBER_HISTORY_RELEASE,
            "predecessor_window_sha256": "790cdf3d90dd1c883c5fbeaca23168998951189ab524b7386271f37f528c2038",
            "signed_bytes": 1207472,
            "signed_sha256": "efcff50695504ad04287dff323dc37882e7bc5334f4bce668d094e2031bf266a",
            "installed_window_sha256": "7fcae5c50771574cb3e04945cae27fdd5d61500678894289aa4bf9c09c8cc655",
        })
        self.assertEqual(parent["installed_window_sha256"], target["predecessor_window_sha256"])
        self.assertEqual(GROUP_INSTALL_SPAN - target["signed_bytes"], 848)

    def test_member_history_rejects_aliases(self):
        candidate = b"member history"
        entry = dict(signed_sha256=hashlib.sha256(candidate).hexdigest())
        for other in (MEMBER_CLOCK_RELEASE, GROUP_INSTALL_RELEASE, "unregistered"):
            with self.subTest(other=other), self.assertRaisesRegex(ValueError, "ambiguous member"):
                controller_followup({other: entry, MEMBER_HISTORY_RELEASE: entry}, candidate)

    def test_member_clock_cannot_alias_an_older_signed_release(self):
        candidate = b"member clock"
        entry = dict(signed_sha256=hashlib.sha256(candidate).hexdigest())
        for other in (GROUP_INSTALL_RELEASE, HOST_CANCEL_RELEASE, "stock-native-media-clock-309"):
            with self.subTest(other=other), self.assertRaisesRegex(ValueError, "ambiguous member clock"):
                controller_followup({other: entry, MEMBER_CLOCK_RELEASE: entry}, candidate)

    def check_pinned_media_pair(self, name, child, prior_tail, tail, window=MEDIA_SPAN):
        parent = b'I' * (window - prior_tail)
        before = parent.ljust(window, b'T')
        candidate = b'D' * (window - tail)
        after = candidate + before[-tail:]
        sha = lambda b: hashlib.sha256(b).hexdigest()
        profiles = {
            name: dict(signed_bytes=len(parent), signed_sha256=sha(parent)),
            child: dict(predecessor=name, predecessor_window_sha256=sha(before),
                        signed_bytes=len(candidate), signed_sha256=sha(candidate),
                        installed_window_sha256=sha(after)),
        }
        if name != 'stock-native-media-icb-309':
            profiles[name]['installed_window_sha256'] = sha(before)
        manifest = dict(offline_only=False, start=START, end=START+window, xip=XIP+START,
                        loader_sha256=LOADER, tail=tail, restore_target=name,
                        readback_bytes=window, predecessor_readback_sha256=sha(before),
                        signed_predecessor_sha256=sha(parent), signed_candidate_sha256=sha(candidate),
                        items={a: dict(fwpkg=sha(a.encode()), transferred=sha(b))
                               for a,b in (('install',after),('restore',before))})
        with patch('loader_download.RELEASES') as fixture, patch('loader_download.images') as images:
            fixture.read_text.return_value = json.dumps(profiles)
            images.return_value = (bytes(window), candidate.ljust(window,b'S'))
            def spans(prior=before, signed=parent):
                return release_spans(b'',candidate,signed,from_controller_group=True,predecessor_window=prior)
            self.assertEqual(spans(), (before,after))
            for invalid in (None, parent, before[:HOST_PATH_SPAN], before[:-4096], before[:-1]+b'!'):
                with self.assertRaises(ValueError):
                    spans(invalid)
            with self.assertRaises(ValueError):
                spans(signed=parent[:-1]+b'!')
            for change in (dict(predecessor='stock-native-media-309'),dict(extra_sector=True),
                           dict(preserve_predecessor_window=True),dict(installed_window_sha256=sha(before))):
                fixture.read_text.return_value = json.dumps({name:profiles[name],child:dict(profiles[child],**change)})
                with self.assertRaises(ValueError):
                    spans()
            if 'installed_window_sha256' in profiles[name]:
                for bad in (None, sha(after)):
                    fixture.read_text.return_value = json.dumps({
                        name:dict(profiles[name],installed_window_sha256=bad),child:profiles[child]})
                    with self.assertRaises(ValueError):
                        spans()
            fixture.read_text.return_value = json.dumps(profiles)
            for bad, opts in ((after,dict(offline=True)), (after,dict(extension_readback=b'')),
                              (after[:-1]+b'!',{})):
                with self.assertRaises(ValueError):
                    prepare(None,None,before,bad,candidate,parent,before,same_window_predecessor=name,**opts)
            for action, data in (('install',after),('restore',before)):
                def verify(m):
                    verify_package_manifest(m,before,action,action.encode(),data,same_window_predecessor=name)
                verify(manifest)
                if name in (HOST_TAIL_RELEASE, HOST_START_RELEASE, HOST_HANDOFF_RELEASE, HOST_LEAD_RELEASE,
                            GROUP_INSTALL_RELEASE, MEMBER_CLOCK_RELEASE, MEMBER_HISTORY_RELEASE):
                    for prior in (before, before[:MEDIA_SPAN], before[:-1]):
                        with self.assertRaises(ValueError):
                            verify_package_manifest(manifest,prior,action,action.encode(),data)
                    with self.assertRaises(ValueError):
                        verify_package_manifest(manifest,before[:MEDIA_SPAN],action,action.encode(),data,
                                                same_window_predecessor=name)
                for change in (dict(restore_target='stock-native-media-309'),dict(restore_target=child),
                               dict(offline_only=True),dict(start=START+4096),dict(end=START+HOST_PATH_SPAN),
                               dict(readback_bytes=HOST_PATH_SPAN),dict(pending_extension={}),
                               dict(signed_candidate_sha256=sha(parent)),dict(signed_predecessor_sha256=sha(candidate)),
                               dict(predecessor_readback_sha256=sha(after)),dict(tail=prior_tail)):
                    with self.assertRaises(ValueError):
                        verify(dict(manifest,**change))
                with self.assertRaises(ValueError):
                    verify_package_manifest(manifest,before,action,action.encode(),data[:-1]+b'!',
                                            same_window_predecessor=name)
                for side in ('install','restore'):
                    items = dict(manifest['items'])
                    items[side] = dict(items[side],transferred=sha(parent))
                    with self.assertRaises(ValueError):
                        verify(dict(manifest,items=items))

    def test_media_uses_verified_guard_and_pinned_extension_only(self):
        parent = b'P' * (HOST_PATH_SPAN - 2192)
        prior = parent.ljust(HOST_PATH_SPAN, b'T')
        child = b'M' * (MEDIA_SPAN - 2768)
        extension = b''.join(bytes([n])*4096 for n in range(5))
        stock = b'S' * HOST_PATH_SPAN + extension
        sha = lambda data: hashlib.sha256(data).hexdigest()
        profiles = {
            'stock-host-path-guard-309': dict(signed_bytes=len(parent), signed_sha256=sha(parent)),
            'stock-native-media-309': dict(predecessor='stock-host-path-guard-309', extra_sector=True,
                signed_bytes=len(child), signed_sha256=sha(child), predecessor_window_sha256=sha(prior)),
        }
        with patch('loader_download.RELEASES') as fixtures, patch('loader_download.images') as images:
            fixtures.read_text.return_value = json.dumps(profiles)
            images.return_value = (stock, child + stock[len(child):])
            for bad in (None, parent, prior[:-1]+b'!', prior + extension):
                with self.assertRaisesRegex(ValueError, 'full pinned predecessor'):
                    release_spans(stock, child, parent, from_controller_group=True, predecessor_window=bad)
            before, after = release_spans(stock, child, parent, from_controller_group=True, predecessor_window=prior)
            profiles['stock-native-media-309']['extra_sector'] = False
            fixtures.read_text.return_value = json.dumps(profiles)
            with self.assertRaisesRegex(ValueError, 'Host guard predecessor'):
                release_spans(stock, child, parent, from_controller_group=True, predecessor_window=prior)
        self.assertEqual(before, prior + extension)
        self.assertEqual(after, child + extension[-2768:])
        for bad in (extension[:4096], extension[:-1]+b'X'):
            with self.assertRaisesRegex(ValueError, 'extension'):
                prepare(None, None, before, after, child, parent, prior, bad)
        ext = dict(offset=0x14c000, size=len(extension), expected_sha256=sha(extension))
        manifest = dict(offline_only=False, start=START, end=0x151000, xip=XIP + START, loader_sha256=LOADER,
                        restore_target='stock-host-path-guard-309', readback_bytes=HOST_PATH_SPAN,
                        pending_extension=ext, predecessor_readback_sha256=sha(prior),
                        items=dict(install=dict(fwpkg=sha(b'pkg'), transferred=sha(after))))
        verify_package_manifest(manifest, before, 'install', b'pkg', after)
        for bad in (dict(end=0x14c000), dict(readback_bytes=MEDIA_SPAN), dict(restore_target='other'),
                    dict(offline_only=True), dict(pending_extension=dict(ext, offset=0x14b000)),
                    dict(pending_extension=dict(ext, size=4096)),
                    dict(pending_extension=dict(ext, expected_sha256=sha(extension[-4096:])))):
            with self.assertRaises(ValueError):
                verify_package_manifest(dict(manifest, **bad), before, 'install', b'pkg', after)

    def test_host_path_both_exports_precede_write_and_restore_is_reversible(self):
        self.check_extension_transfer(HOST_PATH_SPAN, MEMBER_TRACE_SPAN)

    def test_media_both_exports_precede_write_and_restore_is_reversible(self):
        self.check_extension_transfer(MEDIA_SPAN, HOST_PATH_SPAN)

    def test_host_tail_extension_and_full_clock_readback_precede_install(self):
        self.check_extension_transfer(HOST_TAIL_SPAN, MEDIA_SPAN)

    def test_host_start_extension_and_full_fault_readback_precede_install(self):
        self.check_extension_transfer(HOST_START_SPAN, HOST_TAIL_SPAN)

    def test_member_clock_rechecks_last_installed_sector_then_all_295_sectors(self):
        self.check_extension_transfer(GROUP_INSTALL_SPAN, HOST_START_SPAN)

    def test_ccm_selector_requires_live_sector_then_full_read_then_verified_transfer(self):
        self.check_extension_transfer(CCM_SELECTOR_SPAN, GROUP_INSTALL_SPAN)

    def test_ccm_selector_recovery_requires_a_matching_whole_partial_read(self):
        window = CCM_SELECTOR_SPAN
        before = b'P' * GROUP_INSTALL_SPAN + ERASED
        after = b'N' * (window-3440) + ERASED[-3440:]
        interrupted = after[:4096]+before[4096:]
        for action,partial,ok in (('install',interrupted,False),('restore',interrupted[:-1],False),
                                  ('restore',after,False),('restore',interrupted,True)):
            with self.subTest(action=action, size=len(partial), ok=ok), tempfile.TemporaryDirectory() as tmp, \
                    patch('loader_download.package_image'):
                line = Loader(before)
                def upload(_,address,size):
                    self.assertEqual((address,size), (START,window))
                    return before if line.completed else interrupted
                def recover():
                    return apply(line,upload,action,before,after,b'pkg',Path(tmp)/'flash',partial,window)
                if ok:
                    self.assertEqual(recover(),before)
                    self.assertTrue(line.completed)
                else:
                    with self.assertRaises(ValueError):
                        recover()
                    self.assertFalse(line.seq or line.completed)

    def check_extension_transfer(self, window, parent):
        before = self.image.ljust(window,b'X')
        after = b'Y' * (window-2544) + before[-2544:]
        extension = before[parent:]
        for action,broken in (('install','extra'),('install','before'),('install','after'),
                              ('install',None),('restore',None)):
            old,new = (before,after) if action=='install' else (after,before)
            reads = []
            def upload(line,addr,size):
                reads.append((addr,size))
                if addr != START:
                    self.assertEqual((addr, size), (START + parent, len(extension)))
                    self.assertFalse(line.seq)
                    return extension[:-1]+b'!' if broken=='extra' else extension
                if line.completed:
                    return new[:-1]+b'!' if broken=='after' else new
                return old[:-1]+b'!' if broken=='before' else old
            with self.subTest(action=action,broken=broken), tempfile.TemporaryDirectory() as tmp, \
                    patch('loader_download.package_image'):
                out = Path(tmp)/'flash'
                m = Loader(new)
                if broken:
                    with self.assertRaisesRegex(ValueError,'differing NOR offset'):
                        apply(m,upload,action,before,after,b'pkg',out,window=window)
                    self.assertEqual(len(reads),{'extra':1, 'before':2, 'after':3}[broken])
                    if broken == 'after':
                        self.assertTrue(m.completed)
                        self.assertEqual((out/'after.bin').read_bytes(), new[:-1]+b'!')
                        self.assertNotIn('readback-confirmed', (out/'events.jsonl').read_text())
                    else:
                        self.assertFalse(m.seq or m.completed)
                else:
                    self.assertEqual(apply(m,upload,action,before,after,b'pkg',out,window=window),new)
                    self.assertEqual((out/'before.bin').read_bytes(),old)
                    self.assertTrue(m.completed)
                    self.assertEqual(reads,([(START+parent,len(extension))] if action=='install' else [])+
                                     [(START,window)]*2)
                if action=='install':
                    self.assertEqual((out/'before-extension.bin').read_bytes(),
                                     extension[:-1]+b'!' if broken=='extra' else extension)

    def test_source_release_requires_its_exact_additional_sector(self):
        previous = self.image.ljust(CONFIG_SPAN, b'x')
        extended = previous.ljust(SOURCE_SPAN, b'y')
        self.assertEqual(struct.unpack_from('<II', download_command(False, SOURCE_SPAN), 12), (SOURCE_SPAN,)*2)
        with self.assertRaisesRegex(ValueError, 'current B4 export'):
            prepare(None, None, extended, extended, b'', b'', previous)
        with self.assertRaisesRegex(ValueError, 'differing NOR offset 0x148000'):
            prepare(None, None, extended, extended, b'', b'', previous, b'x'*4096)

    def test_controller_release_requires_its_exact_additional_sector(self):
        previous = self.image.ljust(SOURCE_SPAN, b'x')
        extended = previous.ljust(CONTROLLER_SPAN, b'y')
        self.assertEqual(struct.unpack_from('<II', download_command(False, CONTROLLER_SPAN), 12),
                         (CONTROLLER_SPAN, CONTROLLER_SPAN))
        with self.assertRaisesRegex(ValueError, 'current B4 export'):
            prepare(None, None, extended, extended, b'', b'', previous)
        with self.assertRaisesRegex(ValueError, 'differing NOR offset 0x149000'):
            prepare(None, None, extended, extended, b'', b'', previous, b'x'*4096)

    def test_capability_extra_must_be_present_and_identical(self):
        extended = self.image + b"x" * 8192
        with self.assertRaisesRegex(ValueError, "current B4 export"):
            prepare(None, None, extended, extended, b"", b"", self.image)
        with self.assertRaisesRegex(ValueError, "differing NOR offset 0x145000"):
            prepare(None, None, extended, extended, b"", b"", self.image, b"y" * 8192)
        with self.assertRaisesRegex(ValueError, "incomplete predecessor"):
            prepare(None, None, extended, extended, b"", b"", self.image[:4096])

    def test_refusal_and_block_failure(self):
        for m in (Loader(self.image, refuse=True), Loader(self.image, drop_seq=258)):
            with self.assertRaises(ValueError):
                transmit(m, self.image, lambda *a, **kw: None)
            self.assertFalse(m.completed)

    def test_reject_wrong_size_before_command(self):
        m = Loader(self.image)
        with self.assertRaises(ValueError):
            transmit(m, self.image[:-1], lambda *a, **kw: None)
        self.assertFalse(m.pending)
        self.assertEqual(len(download_command()), 24)

    def test_real_b4_tail_plus_d2_diagnostics(self):
        ack = bytes.fromhex('efbeadde0c00e11e5aa5dac7')
        line = Loader(self.image)
        line.pending += (b'Execution Successful\r\nStarting sector CRC check\r\n'
                         b'Flash erase begin!\r\nFlash0 erase ok!\r\nReady for download' +
                         ack + b'CRC status\r\nCC in a diagnostic\r\nC')
        notes = []
        d2_ready(line, lambda stage, **fields: notes.append((stage, fields)))
        self.assertIn(('loader-diagnostic', {'text': 'CRC status'}), notes)
        self.assertIn(('loader-diagnostic', {'text': 'CC in a diagnostic'}), notes)
        self.assertIn(('command-response', {'result': 0x5a, 'detail': 0xa5}), notes)

    def test_words_containing_c_do_not_trigger_or_supersede_refusal(self):
        ack = bytes.fromhex('efbeadde0c00e11e5aa5dac7')
        failure = ack[:8] + bytes([0xa5, 0x00])
        failure += struct.pack('<H', binascii.crc_hqx(failure, 0))
        for raw, error in ((b'Execution Successful', TimeoutError),
                           (b'C', TimeoutError), (ack+b'CRC check\r\n', TimeoutError),
                           (b'Start CRC\r\n'+failure+b'C', ValueError),
                           (b'Execution Successful'+ack[:-1]+b'\x00C', ValueError)):
            line = Loader(self.image)
            line.pending += raw
            with self.assertRaises(error):
                d2_ready(line, lambda *a, **kw: None)

    def test_fixed_sector_restore_and_preserve_first_failure(self):
        for mismatch in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                m = Loader(SAMPLE, scratch=True)
                reads = []
                def upload(line, addr, size):
                    self.assertEqual((addr, size), (FOTA, 4096))
                    reads.append(len(reads))
                    if len(reads) == 1:
                        return ERASED
                    self.assertTrue(line.completed)
                    if len(reads) == 2:
                        line.__init__(ERASED, scratch=True)
                        return bytes(4096) if mismatch else SAMPLE
                    return ERASED
                out = Path(tmp) / 'results'
                if mismatch:
                    with self.assertRaisesRegex(ValueError, 'data mismatch'):
                        scratch_test(m, upload, out)
                else:
                    scratch_test(m, upload, out)
                self.assertEqual((out/'restored.bin').read_bytes(), ERASED)

    def test_sector_refuses_nonempty_preimage(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = Loader(SAMPLE, scratch=True)
            with self.assertRaisesRegex(ValueError, 'not erased'):
                scratch_test(m, lambda *args: bytes(4096), Path(tmp) / 'results')
            self.assertEqual(m.seq, 0)


if __name__ == '__main__':
    unittest.main()
