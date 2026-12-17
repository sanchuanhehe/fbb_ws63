"""Offline tests for the two shorter, parent-only Hi3372 releases."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import loader_download as d


class ParentProtection(unittest.TestCase):
    def test_frozen_chain_has_no_media_successor_or_new_erase_window(self):
        profiles = json.loads(d.RELEASES.read_text())
        self.assertEqual((d.START, d.START + d.CCM_SELECTOR_SPAN), (0x2d000, 0x155000))
        self.assertEqual(d.PROTECTION_SUCCESSORS, {d.CCM_SELECTOR_RELEASE: d.PROTECTION_ONE,
                                                   d.PROTECTION_ONE: d.PROTECTION_ZERO})
        for name, parent in d.PROTECTION_PREDECESSORS.items():
            target = profiles[name]
            self.assertNotIn(name, d.MEDIA_SAME_WINDOW)
            self.assertNotIn(name, d.MEDIA_EXPANSIONS.values())
            self.assertEqual(target["predecessor"], parent)
            self.assertIs(target["preserve_predecessor_window"], True)
            self.assertNotIn("extra_sector", target)
            self.assertEqual(target["parent_protection_mode"], int(name == d.PROTECTION_ONE))
            self.assertEqual(d.CCM_SELECTOR_SPAN - target["signed_bytes"], 67040)
            self.assertEqual(target["predecessor_window_sha256"], d.PROTECTION_WINDOWS[parent])
            self.assertEqual(target["installed_window_sha256"], d.PROTECTION_WINDOWS[name])
            self.assertEqual(len(d.PROTECTION_PACKAGES[name]), 64)

    def test_predictions_cannot_stand_in_for_exports(self):
        with self.assertRaisesRegex(ValueError, "flash.bin"):
            d.check_protection_readback(Path("expected-predecessor.bin"), b"")

    def test_g1(self):
        self.check_pair(d.PROTECTION_ONE, d.CCM_SELECTOR_RELEASE, 1208976)

    def test_g0(self):
        self.check_pair(d.PROTECTION_ZERO, d.PROTECTION_ONE, 1145376)

    def check_pair(self, name, parent, parent_length):
        span = d.CCM_SELECTOR_SPAN
        stock = b"S" * span
        signed, candidate = b"B" * parent_length, b"C" * 1145376
        before = signed.ljust(span, b"T")
        after = candidate + before[len(candidate):]
        profiles = json.loads(d.RELEASES.read_text())
        profiles[parent].update(signed_sha256=d.sha(signed), installed_window_sha256=d.sha(before))
        profiles[name].update(signed_sha256=d.sha(candidate), predecessor_window_sha256=d.sha(before),
                              installed_window_sha256=d.sha(after), preserved_tail_sha256=d.sha(before[-67040:]))
        items = {kind: dict(fwpkg=d.sha(kind.encode()), transferred=d.sha(data))
                 for kind, data in (("install", after), ("restore", before))}
        with patch.object(d, "RELEASES") as registry, patch.object(d, "images") as images, \
                patch.dict(d.PROTECTION_WINDOWS, {parent: d.sha(before), name: d.sha(after)}), \
                patch.dict(d.PROTECTION_PACKAGES, {parent: d.sha(b"restore"), name: d.sha(b"install")}):
            registry.read_text.return_value = json.dumps(profiles)
            images.return_value = stock[:1146880], candidate + stock[len(candidate):1146880]

            def windows(previous=before, base=signed):
                return d.release_spans(stock, candidate, base, from_controller_group=True, predecessor_window=previous)

            self.assertEqual(windows(), (before, after))
            for wrong in (None, before[:1146880], before[:-1], before + b"!", before[:-1] + b"!", stock):
                with self.assertRaises(ValueError):
                    windows(wrong)
            with self.assertRaises(ValueError):
                windows(base=candidate)
            for change in (dict(parent_protection_mode=2), dict(preserved_tail_sha256=d.sha(stock[-67040:])),
                           dict(preserve_predecessor_window=False), dict(extra_sector=True),
                           dict(predecessor=d.MEMBER_AUTH_RELEASE), dict(installed_window_sha256=d.sha(before))):
                registry.read_text.return_value = json.dumps({**profiles, name: dict(profiles[name], **change)})
                with self.assertRaises(ValueError):
                    windows()
            registry.read_text.return_value = json.dumps(profiles)
            for observed, opts in ((None, {}), (before[:-1], {}), (before, dict(offline=True)),
                                   (before, dict(extension_readback=b""))):
                with self.assertRaises(ValueError):
                    d.prepare(None, None, before, after, candidate, signed, observed,
                              same_window_predecessor=parent, **opts)
            scope = dict(version=1, mode=int(name == d.PROTECTION_ONE), mic=True, ssap=False, media=False,
                         preserved_tail_sha256=d.sha(before[-67040:]))
            manifest = dict(start=d.START, end=d.START + span, xip=d.XIP + d.START, loader_sha256=d.LOADER,
                            offline_only=False, readback_bytes=span, predecessor_readback_sha256=d.sha(before),
                            signed_predecessor_sha256=d.sha(signed), signed_candidate_sha256=d.sha(candidate),
                            restore_target=parent, tail=67040, parent_protection=scope, items=items)
            for action, data in (("install", after), ("restore", before)):
                def verify(obj, prior=parent):
                    d.verify_package_manifest(obj, before, action, action.encode(), data, same_window_predecessor=prior)

                verify(manifest)
                with self.assertRaises(ValueError):
                    verify(manifest, None)
                for change in (dict(tail=1504), dict(readback_bytes=1146880), dict(offline_only=True),
                               dict(parent_protection=dict(scope, mode=not scope["mode"])),
                               dict(parent_protection=dict(scope, media=True)),
                               dict(parent_protection=dict(scope, mic=False)), dict(pending_extension={}),
                               dict(signed_candidate_sha256=d.sha(signed)), dict(start=d.START + d.SECTOR)):
                    with self.assertRaises(ValueError):
                        verify(dict(manifest, **change))
                for item in items:
                    for key in items[item]:
                        wrong = deepcopy(manifest)
                        wrong["items"][item][key] = "unverified"
                        with self.assertRaises(ValueError):
                            verify(wrong)


if __name__ == "__main__":
    unittest.main()
