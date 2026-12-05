import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import observe_3372 as o


class NativeConnectionWindow(unittest.TestCase):
    def test_reuse_installed_service_candidate_for_a_new_radio_window(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'ARTIFACTS', Path(tmp)):
            old = Path(tmp)/'installed'
            trial = Path(tmp)/'new-server-window'
            trial.mkdir()
            proof = old/'flash3372'
            self.assertEqual(o.service_deployment(old, proof, True), old)
            plan = dict(hi3372_trial=old.name, signed=o.SERVICE_SIGNED)
            (trial/'plan.json').write_text(json.dumps(plan))
            self.assertEqual(o.service_deployment(trial, proof, False), old)
            for path, check, change in [(proof, True, {}), (old/'first-boot', False, {}),
                                         (proof, False, dict(hi3372_trial=trial.name)),
                                         (proof, False, dict(signed='other'))]:
                (trial/'plan.json').write_text(json.dumps(dict(plan, **change)))
                with self.assertRaises(ValueError):
                    o.service_deployment(trial, path, check)

    def test_normal_reset_bound_to_b4_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            tx = o.RESET
            rx = b'\r\nReset device...\r\n' + bytes.fromhex('efbeadde0c00e11e5aa5dac7')
            proof = path / 'flash3372'
            record = dict(o.classify(rx), command='SEBOOT_RESET', reset_issued=True,
                          expected_sha256=o.SERVICE_FULL, offset=0x2d000, bytes=0x118000,
                          rx_sha256=hashlib.sha256(rx).hexdigest(), receipt=str(proof))
            (path/'result.json').write_text(json.dumps(record))
            (path/'tx.bin').write_bytes(tx)
            (path/'rx.uart').write_bytes(rx)
            self.assertEqual(o.normal_boot(path, proof), record['rx_sha256'])
            with self.assertRaises(ValueError):
                o.normal_boot(path, path/'another')
            (path/'rx.uart').write_bytes(rx[:-1])
            with self.assertRaises(ValueError):
                o.normal_boot(path, proof)

    def test_service_release_needs_matching_elf_and_completed_loader_readback(self):
        sha = lambda data: hashlib.sha256(data).hexdigest()
        before = bytes(0x118000)
        signed = bytes([0x11])*1146608
        after = signed + before[len(signed):]
        events = [dict(stage='loader-completed', result=0x5a),
                  dict(stage='readback-confirmed', bytes=len(after), sha256=sha(after))]
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(o, SERVICE_ELF=sha(b'elf'), FULL=sha(before),
                                                                 SERVICE_FULL=sha(after), SERVICE_SIGNED=sha(signed)):
            directory = Path(tmp)
            elf = directory/'application.elf'
            elf.write_bytes(b'elf')
            (directory/'before.bin').write_bytes(before)
            (directory/'after.bin').write_bytes(after)
            receipt = directory/'events.jsonl'
            receipt.write_text(''.join(json.dumps(e)+'\n' for e in events))
            o.service_install(directory, elf)
            for invalid in (events[:1], [dict(events[0], result=0xa5), events[1]],
                            [events[0], dict(events[1], bytes=len(after)-1)]):
                receipt.write_text(''.join(json.dumps(e)+'\n' for e in invalid))
                with self.assertRaises(ValueError):
                    o.service_install(directory, elf)
            receipt.write_text(''.join(json.dumps(e)+'\n' for e in events))
            (directory/'after.bin').write_bytes(after[:-1]+b'x')
            with self.assertRaises(ValueError):
                o.service_install(directory, elf)
            elf.write_bytes(b'other')
            with self.assertRaises(ValueError):
                o.service_install(directory, elf)

    def test_marker_identity_and_monotonic_bound(self):
        marker = dict(serial='23121309', text='[ACore] sle start announce in, adv_id:1', receipt_monotonic_ns=10)
        o.accept_marker(marker, 8, 15)
        for changed, armed, seen in [(marker, 11, 15), (marker, 8, 9), (marker, 8, 500000011),
                                     (dict(marker, serial='23121301'), 8, 15),
                                     (dict(marker, text='finished'), 8, 15)]:
            with self.assertRaises(ValueError):
                o.accept_marker(changed, armed, seen)

    def test_preflight_checks_stored_readback_bytes(self):
        data = bytes(1142976) + bytes([255]) * 3904
        full = hashlib.sha256(data).hexdigest()
        signed = hashlib.sha256(data[:1142976]).hexdigest()
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'FULL', full), patch.object(o, 'SIGNED', signed):
            path = Path(tmp)
            record = dict(sha256=full, length=len(data), matches_expected=True,
                          signed_acpu_body_and_header_match=True, sector_tail_matches_original=True,
                          loop_resumed_after_each_read=True)
            (path/'result.json').write_text(json.dumps(record))
            for offset in range(0, len(data), 65536):
                (path/f'acpu-{offset:06x}.bin').write_bytes(data[offset:offset+65536])
            o.installed(path)
            (path/'acpu-110000.bin').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                o.installed(path)
