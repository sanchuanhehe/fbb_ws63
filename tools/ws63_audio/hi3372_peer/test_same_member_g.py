"""Offline inputs, failure gates and replay of the original MEMBER_EVENTS public P2 receipts."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import same_member_g as g


OLD = g.BEFORE.parents[1]


def change(path, **values):
    data = json.loads(path.read_bytes())
    path.write_text(json.dumps(data | values))


def flip(path, index=-1):
    data = bytearray(path.read_bytes())
    data[index] ^= 1
    path.write_bytes(data)


class InstallChecks(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory()
        self.addCleanup(stage.cleanup)
        self.temp = Path(stage.name).resolve()
        # Guard against accidental port access during all replays.
        port = patch.object(g.handshake, 'p2_port', side_effect=AssertionError('unexpected port'))
        port.start()
        self.addCleanup(port.stop)

    def test_fixed_pair_and_changed_restore_rejected(self):
        identity = g.artifacts()
        self.assertEqual(identity['flash_sha256'], g.FULL)
        self.assertEqual(identity['signed'], g.SIGNED)
        pack = shutil.copytree(g.PACK, self.temp/'verified-pack')
        with patch.object(g, 'PACK', pack):
            for name in ('restore.fwpkg','install.fwpkg','expected-predecessor.bin','manifest.json','sectors.json'):
                path = pack/name
                flip(path)
                with self.assertRaises(ValueError):
                    g.artifacts()
                flip(path)
            (pack/'expected-extension.bin').write_bytes(b'x')
            with self.assertRaises(ValueError):
                g.artifacts()

    def test_preflight_root_plan_and_used_gates(self):
        trial, install = self.temp/'trial', self.temp/'install'
        trial.mkdir()
        install.mkdir()
        plan = trial/'plan.json'
        plan.write_text(json.dumps(dict(signed=g.SIGNED, fangge_after=g.FULL)))
        with patch.object(g, 'TRIAL', trial), patch.object(g, 'INSTALL', install), \
             patch.object(Path, 'cwd', return_value=g.ROOT):
            self.assertEqual(g.preflight()['plan_sha256'], g.sha(plan.read_bytes()))
            with patch.object(Path, 'cwd', return_value=self.temp), self.assertRaises(ValueError):
                g.preflight()
            for marker in (install/'g-action-used', install/'installed', install/'ram-loader',
                           install/'flash3372', install/'first-boot', trial/'media-abort.json', trial/'observe'):
                marker.touch()
                with self.assertRaises(ValueError):
                    g.preflight()
                marker.unlink()
            (install/'g-action-used').symlink_to(self.temp/'missing')
            with self.assertRaises(ValueError):
                g.preflight()
            (install/'g-action-used').unlink()
            change(plan, signed='bad')
            with self.assertRaises(ValueError):
                g.preflight()
            with self.assertRaises(ValueError):
                g.receipt()

    def test_one_request_and_signed_ram_replay(self):
        ram = shutil.copytree(OLD/'ram-loader', self.temp/'ram-loader')
        self.assertEqual(g._ram(ram)['pmu_exit'], 1)
        for path in (ram/'loader-tx.uart', ram/'handshake/rx.uart'):
            flip(path)
            with self.assertRaises(ValueError):
                g._ram(ram)
            flip(path)
        pmu = ram/'pmu.log'
        saved = pmu.read_bytes()
        pmu.write_bytes(saved+b'\nrequest_sent 1\n')
        with self.assertRaises(ValueError):
            g._ram(ram)
        pmu.write_bytes(saved)
        change(ram/'result.json', accepted_loader_bytes=0)
        with self.assertRaises(ValueError):
            g._ram(ram)

    def test_replay_all_flash_bytes_and_events(self):
        proof = shutil.copytree(OLD/'flash3372', self.temp/'flash3372')
        before, after = (proof/'before.bin').read_bytes(), g.BEFORE.read_bytes()
        pending = g._transfer(proof, before, after)
        self.assertTrue((OLD/'first-boot/prior.uart').read_bytes().startswith(pending))
        for name, index in (('before-extension.bin', -1), ('tx.uart', 0), ('rx.uart', 1024),
                            ('before.bin', -1), ('after.bin', 0), ('tx.uart', -1)):
            flip(proof/name, index)
            with self.assertRaises(ValueError):
                g._transfer(proof, before, after)
            flip(proof/name, index)
        log = proof/'events.jsonl'
        log.write_text(log.read_text().replace('131072','131073'))
        with self.assertRaises(ValueError):
            g._transfer(proof, before, after)

    def test_original_normal_boot_and_wrong_session(self):
        path = shutil.copytree(OLD/'first-boot', self.temp/'first-boot')
        proof = OLD/'flash3372'
        # The archived absolute proof path can differ in a relocated test checkout.
        result = path/'result.json'
        change(result, receipt=str(proof))
        after = g.BEFORE.read_bytes()
        pending = (path/'prior.uart').read_bytes()[:20]
        self.assertEqual(g._boot(path, proof, after, pending)['boot_rx'], g.sha((path/'rx.uart').read_bytes()))
        good = result.read_bytes()
        for wrong in (dict(same_session_install_readback=False), dict(receipt='other'), dict(capture_full=True),
                      dict(reset_issued=False), dict(expected_sha256=g.FULL), dict(reads=[])):
            change(result, **wrong)
            with self.assertRaises(ValueError):
                g._boot(path, proof, after, pending)
            result.write_bytes(good)
        for name in ('tx.bin','rx.uart','prior.uart'):
            flip(path/name, 0)
            with self.assertRaises(ValueError):
                g._boot(path, proof, after, pending)
            flip(path/name, 0)

    def test_single_shell_path_statically(self):
        text = (g.PEER/'same_member_g.sh').read_text()
        steps = ('flock -n 7', 'sha256sum --quiet --strict', 'same_member_window.py" before-g',
                 'same_member_g.py" preflight', 'date -Ins >"$t/g-action-used"', 'rom_loader.py"',
                 'hi3372_chip_reset run', 'same_member_g.py" ram', 'apply install', '--boot-out',
                 'same_member_g.py" complete', 'date -Ins >"$t/installed"')
        offsets = [text.index(step) for step in steps]
        self.assertEqual(offsets, sorted(offsets))
        for step in ('rom_loader.py"', 'hi3372_chip_reset run', 'apply install', '--boot-out'):
            self.assertEqual(text.count(step), 1)
        for step in ('--verified-partial', 'apply restore', '--at-reset', 'scratch', 'boot install'):
            self.assertNotIn(step, text)


if __name__ == '__main__':
    unittest.main()
