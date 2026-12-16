"""Synthetic AP1 receipts. No probe, UART or OpenOCD access."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import observe_309 as observer


class ParentInputReadback(unittest.TestCase):
    def test_expanded_sector_both_sides_of_install(self):
        self.check_expanded(observer.PARENT_IV_TRIAL, 'PARENT_IV_AP1')

    def test_second_release_requires_fresh_ccm_receipt(self):
        self.check_expanded(observer.CCM_DUAL_TRIAL, 'CCM_DUAL_AP1')

    def test_ccm_frozen_control(self):
        plan = observer.ccm_dual_plan()
        self.assertNotIn('vendor_parent_iv_version', plan)
        self.assertEqual(plan['prior_window'], observer.PARENT_IV_TRIAL)
        self.assertEqual(plan['restore_309'], observer.PARENT_IV_READBACK)
        for name, value in (('retry', 1), ('rounds', True), ('source_seconds', 30), ('receive_first_us', 0),
                            ('vendor_parent_iv_version', 1), ('ws63_signed', observer.FANGGE_VENDOR_PARENT_IV_PAIR[0]),
                            ('signed', observer.MEMBER_AUTH_SIGNED), ('ws63_flash_range', [0x230000,0x3d8000])):
            with self.subTest(name=name), self.assertRaises(ValueError):
                observer.check_ccm_dual_plan(plan | {name:value})
        with self.assertRaises(ValueError):
            observer._check_member_build(None, rx_edge=True, ac1=True, parent_iv=True, ccm=True)

    def check_expanded(self, window, tag):
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, 'ROOT', Path(tmp)):
            trial = observer.ROOT/'artifacts/ws63-audio'/window
            self.assertEqual(observer._readback_binding(trial)[2],tag)
            self.assertIsNone(observer._reuse(trial))
            self.assertEqual(observer._readback_end(trial.name), 0x3c6000)
            self.assertEqual(observer._readback_end(observer.AC1_TRIAL), 0x3c5000)
            for folder in ('preimage309','readback309'):
                out = trial/folder
                out.mkdir(parents=True)
                mark = tag+'=plan-fresh' if folder=='readback309' else None
                log = 'CODE_BEGIN=running\n' + (mark+'\n' if mark else '') + 'CODE_END=running\n'
                (out/'openocd.log').write_text(log)
                cmd = ('adapter serial 23121309\nset WS63_FLASH 0\n' + (f'echo {mark}\n' if mark else '')
                       + f"ws63_ap1_dump {{{out/'application.bin'}}} 0x230000 0x196000\n")
                digest = hashlib.sha256(log.encode()).hexdigest()
                (out/'readback.cfg').write_text(cmd)
                observer._verify_ap1_log(out,mark,digest)
                for value in ('0x193000','0x195000','0x197000'):
                    (out/'readback.cfg').write_text(cmd.replace('0x196000',value))
                    with self.assertRaises(ValueError):
                        observer._verify_ap1_log(out,mark,digest)


class SedReadback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        base = root / "artifacts/ws63-audio"
        self.origin = base / observer.WAKE_DEPLOYMENT
        self.trial = base / observer.SED_TRIAL
        self.output = self.trial / "readback309"
        self.trial.mkdir(parents=True)
        (self.origin / "flash309").mkdir(parents=True)
        self.image = b"i" * 0x192340
        self.xip = self.image.ljust(0x193000, b"\xff")
        (root / "ws63-audio-sign.bin").write_bytes(self.image)
        (root / "ws63-audio-app.fwpkg").write_bytes(b"fixture")
        pair = (hashlib.sha256(self.image).hexdigest(), hashlib.sha256(b"fixture").hexdigest())
        self.meta = dict(peer_announcer=True, image_sha256=pair[0], package_sha256=pair[1],
                         application_begin=0x230000, application_end=0x3c3000,
                         candidate_and_package_contract="fixture")
        flash = dict(self.meta, serial="23121309", entry="ws63-audio", terminal=True,
                     phase="finished", reset_exit=0, flash_exit=0)
        self.metadata = self.origin / "flash309/metadata.json"
        self.metadata.write_text(json.dumps(flash))
        self.plan = self.trial / "plan.json"
        xip = hashlib.sha256(self.xip).hexdigest()
        self.plan.write_text(json.dumps(dict(original_309_deployment=self.origin.name,
            ws63_trial=self.trial.name, ws63_deployment=self.trial.name, sed_map_trace_version=3,
            diagnostic_only=True, performance_eligible=False, media_txpd_trace=True, rounds=1, retry=0,
            ws63_signed=pair[0], ws63_package=pair[1], readback_309_expected=xip)))
        for mock in (patch.multiple(observer, ROOT=root, WAKE_XIP=xip,
                     WAKE_FLASH=hashlib.sha256(self.metadata.read_bytes()).hexdigest(),
                     FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR=pair),
                     patch.object(observer, "peer_announcer_identity", return_value="fixture"),
                     patch.object(observer, "peer_announcer_metadata", return_value=self.meta)):
            mock.start()
            self.addCleanup(mock.stop)
        runner = patch.object(observer.subprocess, "run", side_effect=self.fake_ap1)
        self.proc = runner.start()
        self.addCleanup(runner.stop)
        self.original = observer.readback_announcer(self.origin, root, self.origin / "readback309")
        self.proc.reset_mock()

    def fake_ap1(self, command, *, stdout, **kwargs):
        cfg = Path(command[-1])
        script = cfg.read_text().splitlines()
        self.assertIn("set WS63_FLASH 0", script)
        self.assertIn("adapter serial 23121309", script)
        stdout.write(b"CODE_BEGIN=running\n")
        (cfg.parent / "application.bin").write_bytes(self.xip)
        for line in script:
            if line.startswith(("echo SED_AP1=", "echo HANDOFF_AP1=", "echo RX_STAMP_AP1=",
                                "echo SED_STAMP_AP1=", "echo CHILD_MAP_AP1=", "echo RX_BASE_AP1=",
                                "echo LIVE_MAP_AP1=", "echo MAP_INGRESS_AP1=", "echo MEMBER_RX_AP1=",
                                "echo TX_PD_AP1=", "echo TX_WIRE_AP1=", "echo B2_MAP_AP1=", "echo RX_LEAD_AP1=",
                                "echo TX_DISPATCH_AP1=", "echo RX_HISTORY_AP1=")):
                stdout.write((line[5:] + "\n").encode())
        stdout.write(b"CODE_END=running\n")
        return observer.subprocess.CompletedProcess(command, 0)

    def readback(self):
        return observer.readback_announcer(self.trial, observer.ROOT, self.output)

    def setup_rx_stamp(self, *, window=observer.RX_STAMP_TRIAL):
        self.trial = self.trial.with_name(window)
        self.output = self.trial / "readback309"
        pre = self.trial / "preimage309"
        pre.mkdir(parents=True)
        (self.trial / "flash309").mkdir()
        (self.trial / "flash309/metadata.json").write_bytes(self.metadata.read_bytes())
        old = b"Q" * 0x193000
        digest = hashlib.sha256(old).hexdigest()
        original = dict(serial=observer.SERIAL, original_match=True, scope=[0x230000,0x3c3000],
                        cpu_running_before_and_after=True, sha256_read=digest)
        (pre / "application.bin").write_bytes(old)
        observer.ap1_read_command(observer.SERIAL, {"application": (0x230000, len(old))}, pre)
        (pre / "openocd.log").write_text("CODE_BEGIN=running\nCODE_END=running\n")
        self.plan = self.trial / "plan.json"
        plan = dict(ws63_trial=self.trial.name, ws63_deployment=self.trial.name, ws63_reused=False,
                    hi3372_trial=observer.HANDOFF_TRIAL, prior_window=observer.HANDOFF_TRIAL,
                    prior_fangge_phase=8, query_start_version=1, tx_handoff_version=1,
                    rx_stamp_version=1, ws63_flash_range=original["scope"], restore_309=digest,
                    ws63_signed=self.meta["image_sha256"], ws63_package=self.meta["package_sha256"],
                    readback_309_expected=observer.WAKE_XIP, rounds=1, retry=0, bcpu_status_window=False,
                    role_order="FangGe G / WS63 23121309 T", capture_seconds=30, rf_samples=0,
                    passive_iq_auxiliary={"enabled_if_ready":False}, media_txpd_trace=False)
        if window == observer.RX_BASE_TRIAL:
            plan.update(prior_window=observer.CHILD_MAP_TRIAL, vendor_child_map_version=1, vendor_rx_base_version=1,
                        host_path_version=2, start_methods_version=2, rx_event_track_version=1, b2_ingress_version=1)
            fixtures = patch.multiple(observer, CHILD_MAP_READBACK=digest, RX_BASE_READBACK=observer.WAKE_XIP,
                                      FANGGE_VENDOR_MEDIA_RX_BASE_PAIR=observer.FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR)
        elif window == observer.CHILD_MAP_TRIAL:
            plan.update(prior_window=observer.SED_STAMP_TRIAL, prior_fangge_phase=7, vendor_child_map_version=1)
            fixtures = patch.multiple(observer, RX_STAMP_READBACK=digest, CHILD_MAP_READBACK=observer.WAKE_XIP,
                                      FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR=observer.FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR)
        else:
            fixtures = patch.multiple(observer, QUERY_START_READBACK=digest, RX_STAMP_READBACK=observer.WAKE_XIP,
                                      RX_STAMP_FLASH=observer.WAKE_FLASH,
                                      FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR=observer.FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR)
        self.plan.write_text(json.dumps(plan))
        (pre / "result.json").write_text(json.dumps(original))
        return fixtures, plan, pre, original, old

    def test_rx_base_requires_child_map_preimage_and_new_ap1(self):
        self.check_replacement(observer.RX_BASE_TRIAL, observer.FANGGE_VENDOR_MEDIA_RX_BASE_PAIR,
            "RX_BASE_AP1=", "CHILD_MAP_AP1=", observer.check_rx_base_plan, (
                dict(vendor_rx_base_version=True), dict(vendor_rx_base_version=None),
                dict(live_map_version=1), dict(live_map_delay_ms=850),
                dict(vendor_map_ingress_version=1), dict(live_map_ap0_only=True),
                dict(prior_fangge_phase=7), dict(prior_window=observer.SED_STAMP_TRIAL),
                dict(ws63_signed=observer.FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR[0]),
                dict(ws63_package=observer.FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR[1]),
                dict(restore_309=observer.RX_STAMP_READBACK),
                dict(readback_309_expected=observer.CHILD_MAP_READBACK),
                dict(ws63_deployment=observer.CHILD_MAP_TRIAL), dict(ws63_flash_range=[0x230000, 0x3c2000])))

    def test_rx_base_and_older_deployments_cannot_share_receipts(self):
        pair = observer.FANGGE_VENDOR_MEDIA_RX_BASE_PAIR
        cases = [(observer.CHILD_MAP_TRIAL, pair), (observer.RX_STAMP_TRIAL, pair)]
        for image, package in observer.FANGGE_VENDOR_MEDIA_PAIRS:
            if (image, package) != pair:
                cases.extend((observer.RX_BASE_TRIAL, wrong) for wrong in (
                    (image, package), (pair[0], package), (image, pair[1])))
        for window, wrong in cases:
            trial = self.trial.with_name(window)
            directory = trial / "flash309"
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "metadata.json").write_text(json.dumps(dict(
                image_sha256=wrong[0], package_sha256=wrong[1])))
            with self.subTest(window=window, wrong=wrong), self.assertRaisesRegex(ValueError, "wrong RX stamp"):
                observer._deployment(trial)
        self.proc.assert_not_called()

    def test_child_map_requires_rx_stamp_preimage_and_new_ap1(self):
        self.check_replacement(observer.CHILD_MAP_TRIAL, observer.FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR,
            "CHILD_MAP_AP1=", "RX_STAMP_AP1=", observer.check_child_map_plan, (
                dict(prior_fangge_phase=8), dict(vendor_rx_base_version=1)))

    def check_replacement(self, window, pair, tag, prior_tag, validate, invalid):
        self.assertIn(pair, observer.FANGGE_VENDOR_MEDIA_PAIRS)
        self.assertEqual(observer.capture_policy(pair)["nominal_source_ms"], 3000)
        fixtures, plan, pre, original, old = self.setup_rx_stamp(window=window)
        with fixtures:
            validate(plan)
            for bad in (*invalid, dict(vendor_child_map_version=True), dict(vendor_child_map_version=None),
                        dict(prior_window=observer.RX_STAMP_TRIAL),
                        dict(ws63_reused=True), dict(ws63_trial=observer.RX_STAMP_TRIAL),
                        dict(ws63_package=observer.FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR[1]),
                        dict(restore_309=observer.QUERY_START_READBACK),
                        dict(readback_309_expected=observer.RX_STAMP_READBACK),
                        dict(original_309_deployment=observer.RX_STAMP_TRIAL),
                        dict(media_txpd_trace=True), dict(sed_map_trace_version=3),
                        dict(txpd_pc=0x3c4fa), dict(hits=1), dict(bcpu_status_window=True),
                        dict(passive_iq_auxiliary={"enabled_if_ready": True}), dict(retry=1)):
                with self.subTest(change=bad), self.assertRaises(ValueError):
                    self.plan.write_text(json.dumps(plan | bad))
                    self.readback()
            self.plan.write_text(json.dumps(plan))
            (pre / "application.bin").write_bytes(old[:-1] + b"!")
            with self.assertRaisesRegex(ValueError, "prior 309"):
                self.readback()
            (pre / "application.bin").write_bytes(old)
            (pre / "result.json").write_text(json.dumps(original | dict(sha256_read=observer.QUERY_START_READBACK)))
            with self.assertRaisesRegex(ValueError, "prior 309"):
                self.readback()
            (pre / "result.json").write_text(json.dumps(original))
            self.proc.assert_not_called()
            self.assertEqual(self.readback(), self.original)
            self.proc.assert_called_once()
            result = json.loads((self.output / "result.json").read_text())
            self.assertEqual(result["original_309_deployment"], window)
            marker = tag + hashlib.sha256(self.plan.read_bytes()).hexdigest() + "-" + result["nonce"]
            self.assertIn(marker, (self.output / "openocd.log").read_text().splitlines())
            self.assertEqual(observer.verified_announcer(Path(os.path.relpath(self.trial))), self.original)
            (self.output / "application.bin").write_bytes(self.xip[:-1] + b"!")
            with self.assertRaises(ValueError):
                observer.verified_announcer(self.trial)
            (self.output / "application.bin").write_bytes(self.xip)
            for name in ("readback.cfg", "openocd.log"):
                path = self.output / name
                path.write_text(path.read_text().replace(tag, prior_tag))
            result["log_sha256"] = hashlib.sha256((self.output / "openocd.log").read_bytes()).hexdigest()
            (self.output / "result.json").write_text(json.dumps(result))
            with self.assertRaisesRegex(ValueError, "AP1"):
                observer.verified_announcer(self.trial)

    def test_rx_stamp_requires_new_write_preimage_and_bound_ap1(self):
        fixtures, plan, pre, original, old = self.setup_rx_stamp()
        with fixtures:
            with self.assertRaises(ValueError):
                observer.check_stamp_plan(plan | dict(vendor_child_map_version=1))
            for change in (dict(original_match=1), dict(scope=[0x230000,0x3c2000]),
                           dict(cpu_running_before_and_after=False), dict(serial="23121305")):
                (pre / "result.json").write_text(json.dumps(original | change))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    self.readback()
            (pre / "result.json").write_text(json.dumps(original))
            (pre / "openocd.log").write_text("CODE_BEGIN=running\nREADBACK_FAILED=1\nCODE_END=running\n")
            with self.assertRaises(ValueError):
                self.readback()
            (pre / "openocd.log").write_text("CODE_BEGIN=running\nCODE_END=running\n")
            self.proc.assert_not_called()
            self.assertEqual(self.readback(), self.original)
            self.assertIn("echo RX_STAMP_AP1=", (self.output/"readback.cfg").read_text())
            relative = Path(os.path.relpath(self.trial))
            self.assertEqual(observer.verified_announcer(relative), self.original)
            command = (pre / "readback.cfg").read_text()
            self.assertIn(str(pre / "application.bin"), command)
            (pre / "readback.cfg").write_text(command.replace(str(pre), str(self.output)))
            with self.assertRaisesRegex(ValueError, "AP1 observation"):
                observer.verified_announcer(relative)
            (pre / "readback.cfg").write_text(command)
            self.plan.write_text(json.dumps(plan, indent=2))
            with self.assertRaises(ValueError):
                observer.verified_announcer(self.trial)
            self.plan.write_text(json.dumps(plan))
            (pre / "application.bin").write_bytes(old[:-1] + b"!")
            with self.assertRaises(ValueError):
                observer.verified_announcer(self.trial)
            self.proc.assert_called_once()

    def test_sed_stamp_pins_prior_and_binds_its_own_readback(self):
        self.check_stamp_reuse(observer.RX_STAMP_TRIAL, observer.SED_STAMP_TRIAL,
            observer.check_stamp_plan, observer.check_sed_stamp_plan, "SED_STAMP_AP1=",
            dict(sed_map_trace_version=3, media_txpd_trace=True, txpd_pc=0x3c4fa, hits=1),
            (dict(txpd_pc=0x3c4f2), dict(hits=True), dict(hits=2), dict(vendor_child_map_version=1),
             dict(live_map_version=1), dict(live_map_delay_ms=850)))

    def test_live_map_reuses_only_rx_base_with_separate_ap1(self):
        self.check_stamp_reuse(observer.RX_BASE_TRIAL, observer.LIVE_MAP_TRIAL,
            observer.check_rx_base_plan, observer.check_live_map_plan, "LIVE_MAP_AP1=",
            dict(live_map_version=1, live_map_delay_ms=850),
            (dict(sed_map_trace_version=3), dict(hits=1), dict(txpd_pc=0x3c4fa), dict(media_txpd_trace=True),
             dict(vendor_map_ingress_version=1), dict(live_map_ap0_only=True), dict(member_rx_version=1),
             dict(live_map_version=True), dict(live_map_delay_ms=850.0), dict(live_map_delay_ms=849),
             dict(vendor_rx_base_version=True), dict(vendor_child_map_version=2), dict(start_methods_version=1),
             dict(original_309_deployment=observer.CHILD_MAP_TRIAL), dict(diagnostic_only=False),
             dict(ws63_package=observer.FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR[1]),
             dict(ws63_signed=observer.FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR[0]),
             dict(readback_309_expected=observer.CHILD_MAP_READBACK), dict(retry=1)))

    def setup_map_ingress(self):
        def digest(data):
            return hashlib.sha256(data).hexdigest()

        def change_window(name, plan):
            self.trial = self.trial.with_name(name)
            self.trial.mkdir()
            self.output = self.trial / "readback309"
            self.plan = self.trial / "plan.json"
            self.plan.write_text(json.dumps(plan))

        fixtures, base, _, _, _ = self.setup_rx_stamp(window=observer.RX_BASE_TRIAL)
        fixtures.start()
        self.addCleanup(fixtures.stop)
        self.readback()
        sealed = patch.multiple(observer, RX_BASE_FLASH=observer.WAKE_FLASH,
                                RX_BASE_AP1_RECEIPT=digest((self.output/"result.json").read_bytes()))
        sealed.start()
        self.addCleanup(sealed.stop)
        live = dict(base, ws63_trial=observer.LIVE_MAP_TRIAL, ws63_deployment=observer.LIVE_MAP_TRIAL,
                    ws63_reused=True, prior_window=observer.RX_BASE_TRIAL, restore_309=observer.RX_BASE_READBACK,
                    original_309_deployment=observer.RX_BASE_TRIAL, diagnostic_only=True,
                    performance_eligible=False, live_map_version=1, live_map_delay_ms=850)
        change_window(observer.LIVE_MAP_TRIAL, live)
        self.readback()
        self.proc.reset_mock()
        previous = self.output
        sector = self.trial.parent / "hi3372-map-ingress-309-20261213/sector/first.bin"
        sector.parent.mkdir(parents=True)
        sector.write_bytes(b"e"*4096)
        prior = self.xip + sector.read_bytes()
        self.image = b"n"*1651904
        self.xip = self.image.ljust(0x194000,b"\xff")
        elf = observer.ROOT / "ws63-audio.elf"
        elf.write_bytes(b"new ELF")
        (observer.ROOT/"ws63-audio-sign.bin").write_bytes(self.image)
        (observer.ROOT/"ws63-audio-app.fwpkg").write_bytes(b"new package")
        pair = (digest(self.image),digest(b"new package"))
        self.meta.update(image_sha256=pair[0],package_sha256=pair[1],application_end=0x3c4000)
        plan = dict(live, ws63_trial=observer.MAP_INGRESS_TRIAL,ws63_deployment=observer.MAP_INGRESS_TRIAL,
                    ws63_source_revision=observer.MAP_INGRESS_REVISION,ws63_elf=digest(elf.read_bytes()),
                    ws63_signed=pair[0],ws63_package=pair[1],ws63_reused=False,prior_window=observer.LIVE_MAP_TRIAL,
                    restore_309=digest(prior),readback_309_expected=digest(self.xip),ws63_flash_range=[0x230000,0x3c4000],
                    vendor_map_ingress_version=1,live_map_ap0_only=True)
        del plan["original_309_deployment"]
        change_window(observer.MAP_INGRESS_TRIAL, plan)
        pre = self.trial/"preimage309"
        pre.mkdir()
        observer.ap1_read_command(observer.SERIAL, {"application":(0x230000,len(prior))}, pre)
        (pre/"application.bin").write_bytes(prior)
        (pre/"openocd.log").write_text("CODE_BEGIN=running\nCODE_END=running\n")
        (pre/"result.json").write_text(json.dumps(dict(serial=observer.SERIAL,original_match=True,
            cpu_running_before_and_after=True,scope=plan["ws63_flash_range"],sha256_read=digest(prior))))
        fixtures = patch.multiple(observer, MAP_INGRESS_PREIMAGE=digest(prior), MAP_INGRESS_READBACK=digest(self.xip),
                                  LIVE_MAP_AP1_RECEIPT=digest((previous/"result.json").read_bytes()),
                                  MAP_INGRESS_SECTOR=digest(sector.read_bytes()), MAP_INGRESS_ELF=digest(elf.read_bytes()),
                                  FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR=pair)
        return fixtures, plan, live, previous, sector, pre, elf

    def install_map_fixture(self):
        (self.trial/"flash309").mkdir()
        flash = json.loads(self.metadata.read_bytes()) | self.meta
        (self.trial/"flash309/metadata.json").write_text(json.dumps(flash))

    def test_map_ingress_requires_new_whole_read_and_sealed_predecessors(self):
        fixtures, plan, live, previous, sector, pre, elf = self.setup_map_ingress()
        with fixtures:
            self.assertEqual(observer.check_map_ingress_preimage(self.trial),
                             hashlib.sha256(self.plan.read_bytes()).hexdigest())
            for path, active in ((self.trial/"observe",False), (self.trial/"another",True)):
                with self.assertRaisesRegex(ValueError, "live parent boundary"):
                    observer.capture(self.trial, path, active)
            for bad in (dict(prior_window=observer.RX_BASE_TRIAL),dict(prior_fangge_phase=7),
                        dict(ws63_flash_range=[0x230000,0x3c3000]),dict(restore_309=observer.RX_BASE_READBACK),
                        dict(ws63_elf="other"),dict(ws63_source_revision="other"),dict(live_map_ap0_only=1),
                        dict(ws63_reused=True),dict(original_309_deployment=observer.LIVE_MAP_TRIAL),
                        dict(vendor_map_ingress_version=True),dict(vendor_rx_base_version=None),
                        dict(ws63_package=live["ws63_package"]),dict(ws63_signed=live["ws63_signed"]),
                        dict(media_txpd_trace=True),dict(live_map_delay_ms=849),dict(retry=1),dict(member_rx_version=1)):
                with self.subTest(change=bad), self.assertRaises(ValueError):
                    observer.check_map_ingress_plan(plan | bad)
            self.install_map_fixture()
            for path in (previous/"application.bin", previous/"result.json", sector, pre/"application.bin",
                         pre/"readback.cfg", elf):
                data = path.read_bytes()
                with self.subTest(damaged=path), self.assertRaises(ValueError):
                    path.write_bytes(data.replace(b"0x194000",b"0x193000") if path.suffix==".cfg" else data[:-1])
                    self.readback()
                path.write_bytes(data)
            self.proc.assert_not_called()
            identity = self.readback()
            self.proc.assert_called_once()
            self.assertEqual(identity["verified_scope"], [0x230000,0x3c4000])
            self.assertEqual(identity["readback_sha256"], hashlib.sha256(self.xip).hexdigest())
            self.assertIn("echo MAP_INGRESS_AP1=", (self.output/"readback.cfg").read_text())
            (self.output/"application.bin").write_bytes(self.xip[:-4096])
            with self.assertRaises(ValueError):
                observer.verified_announcer(self.trial)

    def setup_member_rx(self):
        fixtures, prior, _, _, _, pre, elf = self.setup_map_ingress()
        fixtures.start()
        self.addCleanup(fixtures.stop)
        self.install_map_fixture()
        identity = self.readback()
        self.proc.reset_mock()
        origin = self.trial
        installed = origin / "flash309/metadata.json"
        result = self.output / "result.json"
        self.trial = origin.with_name(observer.MEMBER_RX_TRIAL)
        self.trial.mkdir()
        self.output = self.trial / "readback309"
        self.plan = self.trial / "plan.json"
        plan = dict(prior, ws63_trial=self.trial.name, ws63_deployment=self.trial.name,
                    prior_window=origin.name, original_309_deployment=origin.name, ws63_reused=True,
                    restore_309=observer.MAP_INGRESS_READBACK, member_rx_version=1)
        self.plan.write_text(json.dumps(plan))
        seal = patch.multiple(observer, MAP_INGRESS_FLASH=hashlib.sha256(installed.read_bytes()).hexdigest(),
                              MAP_INGRESS_AP1_RECEIPT=hashlib.sha256(result.read_bytes()).hexdigest())
        return seal, plan, prior, identity, origin, installed, result, pre, elf

    def test_member_rx_reuses_sealed_map_ingress_and_requires_own_whole_read(self):
        seal, plan, prior, identity, origin, installed, result, pre, elf = self.setup_member_rx()
        with seal:
            for bad in (dict(ws63_reused=False), dict(original_309_deployment=observer.LIVE_MAP_TRIAL),
                        dict(vendor_tx_pd_version=1), dict(live_map_delay_ms=400),
                        dict(member_rx_version=True), dict(member_rx_version=2), dict(vendor_map_ingress_version=0),
                        dict(live_map_ap0_only=False), dict(live_map_delay_ms=849), dict(media_txpd_trace=True),
                        dict(txpd_pc=0x3c4fa), dict(sed_map_trace_version=3), dict(hits=1), dict(retry=1),
                        dict(prior_window=observer.LIVE_MAP_TRIAL), dict(prior_fangge_phase=7),
                        dict(ws63_flash_range=[0x230000, 0x3c3000]), dict(restore_309=prior["restore_309"]),
                        dict(readback_309_expected=observer.RX_BASE_READBACK), dict(ws63_elf="other")):
                with self.subTest(change=bad), self.assertRaises(ValueError):
                    observer.check_member_rx_plan(plan | bad)
            with self.assertRaises(ValueError):
                observer.check_member_rx_plan({k:v for k,v in plan.items() if k != "member_rx_version"})
            with self.subTest(stage="bound readback"):
                with self.assertRaisesRegex(ValueError, "live parent boundary"):
                    observer.capture(self.trial, self.trial / "observe")
                (self.trial / "flash309").mkdir()
                with self.assertRaisesRegex(ValueError, "original installation"):
                    self.readback()
                (self.trial / "flash309").rmdir()
                for path in (installed, result, pre/"application.bin", origin/"readback309/application.bin", elf):
                    data = path.read_bytes()
                    path.write_bytes(data + b"\n")
                    with self.subTest(damaged=path), self.assertRaises(ValueError):
                        self.readback()
                    path.write_bytes(data)
                self.proc.assert_not_called()
                self.assertEqual(self.readback(), identity)
                log = (self.output / "openocd.log").read_text()
                self.assertIn("MEMBER_RX_AP1=" + hashlib.sha256(self.plan.read_bytes()).hexdigest() + "-", log)
                self.assertIn("0x230000 0x194000", (self.output / "readback.cfg").read_text())
                for name in ("readback.cfg", "openocd.log", "result.json"):
                    path = self.output / name
                    data = path.read_bytes()
                    path.write_bytes((origin / "readback309" / name).read_bytes())
                    with self.subTest(swapped=name), self.assertRaises(ValueError):
                        observer.verified_announcer(self.trial)
                    path.write_bytes(data)
                (self.output/"application.bin").write_bytes(self.xip[:-4096])
                with self.assertRaises(ValueError):
                    observer.verified_announcer(self.trial)
                self.proc.assert_called_once()

    def test_tx_pd_needs_retired_member_rx_fresh_preimage_and_new_full_read(self):
        def digest(data):
            return hashlib.sha256(data).hexdigest()

        seal, prior, *_, elf = self.setup_member_rx()
        seal.start()
        self.addCleanup(seal.stop)
        self.readback()
        self.proc.reset_mock()
        observed = self.trial / "observe"
        observed.mkdir()
        uart = observed / "23121309.uart.bin"
        lines = (b"[AUDIOCTRL] CONNECTION id=0 state=1 reason=0\n"
                 b"[AUDIOCTRL] CONNECTION id=0 state=2 reason=17\n"
                 b"[AUDIOCTRL] SERVICE_CHANNEL_FAULT_RETIRED generation=1 epoch=1 native_retired=1 "
                 b"native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 rx_used=0 txpd=0 buffers=0 "
                 b"tx_queued=0 tx_inflight=0 tx_done=0 parent_alive=0\n"
                 b"[AUDIOPCM] TX_LEDGER generation=1 valid=1 submitted=99 programmed=99 returned=99 "
                 b"collected=99 free=2 queued=0 inflight=0 done=0\n")
        retired = observed / "label-status-parent-retired.json"
        retired.write_text(json.dumps({"uart_offset": lines.index(b"\n") + 1}))
        result = observed / "result.json"

        def observe(raw):
            uart.write_bytes(raw)
            result.write_text(json.dumps(dict(serial=observer.SERIAL, boot_count=1, uart_sha256=digest(raw),
                reset_boundary={"offset": 0}, readback_sha256=observer.MAP_INGRESS_READBACK)))
            return digest(result.read_bytes())

        previous = self.output
        self.trial = self.trial.with_name(observer.TX_PD_TRIAL)
        self.output = self.trial / "readback309"
        self.plan = self.trial / "plan.json"
        pre = self.trial / "preimage309"
        pre.mkdir(parents=True)
        (pre / "application.bin").write_bytes(self.xip)
        observer.ap1_read_command(observer.SERIAL, {"application": (0x230000, len(self.xip))}, pre)
        (pre / "openocd.log").write_text("CODE_BEGIN=running\nCODE_END=running\n")
        (pre / "result.json").write_text(json.dumps(dict(serial=observer.SERIAL, original_match=True,
            cpu_running_before_and_after=True, scope=prior["ws63_flash_range"], sha256_read=digest(self.xip))))
        self.image = b"T" * (len(self.xip) - 512)
        self.xip = self.image.ljust(len(self.xip), b"\xff")
        elf.write_bytes(b"TX_PD ELF")
        (observer.ROOT / "ws63-audio-sign.bin").write_bytes(self.image)
        (observer.ROOT / "ws63-audio-app.fwpkg").write_bytes(b"TX_PD package")
        pair = (digest(self.image), digest(b"TX_PD package"))
        self.meta.update(image_sha256=pair[0], package_sha256=pair[1])
        plan = dict(prior, ws63_trial=self.trial.name, ws63_deployment=self.trial.name, ws63_reused=False,
                    prior_window=observer.MEMBER_RX_TRIAL, ws63_source_revision=observer.TX_PD_REVISION,
                    ws63_elf=digest(elf.read_bytes()), ws63_signed=pair[0], ws63_package=pair[1],
                    readback_309_expected=digest(self.xip), vendor_tx_pd_version=1, live_map_delay_ms=400)
        del plan["original_309_deployment"]
        self.plan.write_text(json.dumps(plan))
        with patch.multiple(observer, TX_PD_ELF=plan["ws63_elf"], TX_PD_READBACK=digest(self.xip),
                            FANGGE_VENDOR_MEDIA_TX_PD_PAIR=pair, TX_PD_PREIMAGE=prior["restore_309"],
                            MEMBER_RX_AP1_RECEIPT=digest((previous / "result.json").read_bytes()),
                            MEMBER_RX_309_RECEIPT=observe(lines)):
            self.assertEqual(observer.check_tx_pd_preimage(self.trial), digest(self.plan.read_bytes()))
            for bad in (dict(original_309_deployment=observer.MAP_INGRESS_TRIAL), dict(ws63_reused=True),
                        dict(prior_window=observer.MAP_INGRESS_TRIAL), dict(prior_fangge_phase=7),
                        dict(live_map_delay_ms=850), dict(live_map_ap0_only=False), dict(vendor_tx_pd_version=True),
                        dict(member_rx_version=None), dict(vendor_map_ingress_version=0), dict(txpd_pc=0x3c4fa),
                        dict(ws63_elf=prior["ws63_elf"]), dict(ws63_package=prior["ws63_package"]),
                        dict(ws63_signed=prior["ws63_signed"]), dict(readback_309_expected=prior["restore_309"]),
                        dict(restore_309=observer.RX_BASE_READBACK), dict(retry=1)):
                with self.subTest(change=bad), self.assertRaises(ValueError):
                    observer.check_tx_pd_plan(plan | bad)
            for good, bad in ((b"free=2", b"free=1"), (b"txpd=0", b"txpd=1"), (b"returned=99", b"returned=98")):
                with patch.object(observer, "MEMBER_RX_309_RECEIPT", observe(lines.replace(good, bad))):
                    with self.subTest(not_retired=bad), self.assertRaisesRegex(ValueError, "retirement"):
                        observer.check_tx_pd_preimage(self.trial)
            observe(lines)
            self.install_map_fixture()
            for path in (uart, result, previous/"result.json", previous/"application.bin", pre/"application.bin", elf):
                data = path.read_bytes()
                path.write_bytes(data + b"\n")
                with self.subTest(damaged=path), self.assertRaises(ValueError):
                    self.readback()
                path.write_bytes(data)
            self.proc.assert_not_called()
            self.assertEqual(self.readback()["readback_sha256"], digest(self.xip))
            self.assertIn("echo TX_PD_AP1=", (self.output/"readback.cfg").read_text())
            (self.output/"result.json").write_bytes((previous/"result.json").read_bytes())
            with self.assertRaises(ValueError):
                observer.verified_announcer(self.trial)
            self.proc.assert_called_once()

    def check_stamp_reuse(self, origin, window, validate_prior, validate, tag, options, invalid):
        fixtures, stamp, pre, _, _ = self.setup_rx_stamp(window=origin)
        with fixtures:
            self.assertEqual(self.readback(), self.original)
            self.proc.reset_mock()
            prior = self.trial
            if origin == observer.RX_BASE_TRIAL:
                prior_result = self.output / "result.json"
                seal = patch.multiple(observer, RX_BASE_FLASH=observer.WAKE_FLASH,
                                      RX_BASE_AP1_RECEIPT=hashlib.sha256(prior_result.read_bytes()).hexdigest())
                seal.start()
                self.addCleanup(seal.stop)
            self.trial = prior.with_name(window)
            self.trial.mkdir()
            self.output = self.trial / "readback309"
            self.plan = self.trial / "plan.json"
            plan = dict(stamp, ws63_trial=self.trial.name, ws63_deployment=self.trial.name,
                        original_309_deployment=prior.name, prior_window=prior.name, ws63_reused=True,
                        restore_309=stamp["readback_309_expected"], diagnostic_only=True,
                        performance_eligible=False, **options)
            validate(plan)
            with self.assertRaises(ValueError):
                validate_prior(plan)
            with self.assertRaises(ValueError):
                validate(stamp)
            for key in plan:
                with self.subTest(missing=key), self.assertRaises(ValueError):
                    self.plan.write_text(json.dumps({k:v for k,v in plan.items() if k != key}))
                    self.readback()
            for bad in (*invalid, dict(rx_stamp_version=True),
                        dict(ws63_reused=1), dict(ws63_flash_range=[0x230000, 0x3c2000]),
                        dict(restore_309=observer.QUERY_START_READBACK), dict(prior_fangge_phase=7),
                        dict(prior_window=observer.HANDOFF_TRIAL), dict(performance_eligible=True),
                        dict(passive_iq_auxiliary={"enabled_if_ready": True})):
                with self.subTest(change=bad), self.assertRaises(ValueError):
                    self.plan.write_text(json.dumps(plan | bad))
                    self.readback()
            self.plan.write_text(json.dumps(plan))
            if origin == observer.RX_BASE_TRIAL:
                # Equivalent JSON cannot substitute for the sealed original receipt.
                for path in (prior_result, prior / "flash309/metadata.json"):
                    saved = path.read_bytes()
                    path.write_bytes(saved + b"\n")
                    with self.subTest(changed=path), self.assertRaisesRegex(ValueError, "changed .*receipt"):
                        self.readback()
                    path.write_bytes(saved)
                (self.trial / "flash309").mkdir()
                with self.assertRaisesRegex(ValueError, "read-only"):
                    self.readback()
                (self.trial / "flash309").rmdir()
            self.proc.assert_not_called()
            self.assertEqual(self.readback(), self.original)
            self.proc.assert_called_once()
            result = json.loads((self.output / "result.json").read_text())
            marker = tag + hashlib.sha256(self.plan.read_bytes()).hexdigest() + "-" + result["nonce"]
            self.assertEqual(result["original_309_deployment"], prior.name)
            self.assertIn("echo " + marker, (self.output / "readback.cfg").read_text().splitlines())
            self.assertIn(marker, (self.output / "openocd.log").read_text().splitlines())
            relative = Path(os.path.relpath(self.trial))
            self.assertEqual(observer.verified_announcer(relative), self.original)
            for path in (pre / "application.bin", prior / "flash309/metadata.json",
                         prior / "readback309/application.bin", prior / "readback309/openocd.log",
                         self.output / "application.bin"):
                data = path.read_bytes()
                with self.subTest(damaged=path), self.assertRaises(ValueError):
                    path.write_bytes(data[:-1] + b"!")
                    observer.verified_announcer(relative)
                path.write_bytes(data)
            for name in ("openocd.log", "readback.cfg", "result.json"):
                path = self.output / name
                data = path.read_bytes()
                with self.subTest(swapped=name), self.assertRaises(ValueError):
                    path.write_bytes((prior / "readback309" / name).read_bytes())
                    observer.verified_announcer(relative)
                path.write_bytes(data)
            self.plan.write_text(json.dumps(plan, indent=2))
            with self.assertRaises(ValueError):
                observer.verified_announcer(relative)
            self.proc.assert_called_once()

    def test_handoff_reuses_exact_query_image_with_own_ap1_marker(self):
        self.trial=self.trial.with_name(observer.HANDOFF_TRIAL)
        self.trial.mkdir()
        self.output=self.trial/"readback309"
        origin=self.origin.rename(self.origin.with_name(observer.QUERY_START_TRIAL))
        plan=dict(original_309_deployment=origin.name,hi3372_trial=self.trial.name,
                  ws63_trial=self.trial.name,ws63_deployment=self.trial.name,
                  media_txpd_trace=False,bcpu_status_window=False,rounds=1,retry=0,
                  ws63_reused=True,query_start_version=1,tx_handoff_version=1,
                  ws63_signed=self.original["image"],ws63_package=self.original["package_sha256"],
                  readback_309_expected=observer.WAKE_XIP)
        path=self.trial/"plan.json"
        with patch.multiple(observer,QUERY_START_FLASH=observer.WAKE_FLASH,
                            QUERY_START_READBACK=observer.WAKE_XIP,
                            FANGGE_VENDOR_MEDIA_QUERY_START_PAIR=observer.FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR):
            for changed in (dict(tx_handoff_version=True),dict(sed_map_trace_version=3),
                            dict(original_309_deployment=observer.WAKE_DEPLOYMENT)):
                path.write_text(json.dumps(plan|changed))
                with self.assertRaises(ValueError):
                    self.readback()
            self.proc.assert_not_called()
            path.write_text(json.dumps(plan))
            self.assertEqual(self.readback(),self.original)
            self.assertIn("echo HANDOFF_AP1=",(self.output/"readback.cfg").read_text())
            self.assertEqual(self.proc.call_count,1)
            path.write_text(json.dumps(plan|dict(extra=1)))
            with self.assertRaises(ValueError):
                observer.verified_announcer(self.trial)

    def test_read_only_reuse_preserves_identity_but_binds_new_window(self):
        self.assertEqual(self.readback(), self.original)
        self.assertEqual(observer.verified_announcer(self.trial), self.original)
        self.assertNotIn("nonce", json.loads((self.origin / "readback309/result.json").read_text()))
        with self.assertRaises(FileExistsError):
            self.readback()
        self.proc.assert_called_once()

    def test_prior_log_and_receipt_cannot_replace_new_read(self):
        self.readback()
        for name in ("openocd.log", "readback.cfg", "result.json"):
            with self.subTest(name=name):
                path = self.output / name
                current = path.read_bytes()
                path.write_bytes((self.origin / "readback309" / name).read_bytes())
                with self.assertRaises(ValueError):
                    observer.verified_announcer(self.trial)
                path.write_bytes(current)
        self.plan.write_text(self.plan.read_text() + "\n")
        with self.assertRaises(ValueError):
            observer.verified_announcer(self.trial)

    def test_original_and_current_full_readback_both_required(self):
        self.readback()
        for path in (self.output / "application.bin", self.origin / "readback309/application.bin",
                     self.metadata):
            with self.subTest(path=path):
                data = path.read_bytes()
                path.write_bytes(data[:-1] + b"\0")
                with self.assertRaises(ValueError):
                    observer.verified_announcer(self.trial)
                path.write_bytes(data)

    def test_wrong_modes_rejected_before_read(self):
        plan = json.loads(self.plan.read_text())
        for field, value in (("media_txpd_trace", 1), ("diagnostic_only", False),
                ("performance_eligible", True), ("sed_map_trace_version", 2),
                ("original_309_deployment", self.trial.name), ("ws63_trial", self.origin.name),
                ("ws63_package", "other"), ("rounds", 2), ("retry", 1)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.plan.write_text(json.dumps(dict(plan, **{field: value})))
                self.readback()
        self.plan.write_text(json.dumps(plan))
        (self.trial / "flash309").mkdir()
        with self.assertRaises(ValueError):
            self.readback()
        self.proc.assert_not_called()


class MemberAuth(unittest.TestCase):
    def test_only_g_replaced_and_exact_rx_edge_reuse(self):
        plan, prior = observer.member_auth_plan(), observer.member_queue_plan()
        trial = Path(observer.MEMBER_AUTH_TRIAL)
        window = observer.MEMBER_WINDOWS[trial.name]
        window.verify(plan)
        self.assertEqual((window.signed, window.pair, window.flags),
                         (observer.MEMBER_AUTH_SIGNED, observer.FANGGE_VENDOR_RX_EDGE_PAIR, "member-auth-1"))
        self.assertNotIn(trial.name, observer._stamp_builds())
        self.assertEqual(observer._readback_binding(trial),
                         (observer.MEMBER_QUEUE_TRIAL, observer.RX_EDGE_READBACK, "MEMBER_AUTH_AP1"))
        self.assertEqual({k for k in plan.keys() | prior.keys() if plan.get(k) != prior.get(k)}, {
            "ws63_trial", "ws63_deployment", "hi3372_trial", "prior_window", "original_309_deployment",
            "ws63_reused", "restore_309", "signed", "elf", "g_source_revision", "fangge_after",
            "fangge_flash", "flash_backup_sha", "member_auth_version"})
        self.assertEqual((plan["ws63_trial"], plan["ws63_deployment"], plan["hi3372_trial"]), (trial.name,)*3)
        self.assertEqual((plan["prior_window"], plan["original_309_deployment"]), (observer.MEMBER_QUEUE_TRIAL,)*2)
        self.assertEqual(plan["flash_backup_sha"], prior["fangge_after"])
        self.assertIs(plan["ws63_reused"], True)
        self.assertNotIn("restore_309", plan)
        with self.assertRaises(ValueError):
            observer.check_member_queue_plan(prior | {"member_auth_version":1})
        for k,v in (("member_auth_version",True), ("member_queue_version",True), ("vendor_rxpd_window_version",0),
                    ("ws63_reused",1), ("original_309_deployment",observer.TX_RETIRE_TRIAL), ("retry",1),
                    ("rf_samples",1), ("ws63_flash_range",[0x230000,0x3c4000]), ("restore_309",observer.RX_EDGE_PREIMAGE),
                    ("signed",prior["signed"]), ("fangge_flash",prior["fangge_flash"]), ("member_auth_version",2)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                window.verify(plan | {k:v})
        for attr,value in (("MEMBER_AUTH_SIGNED",None), ("MEMBER_AUTH_ELF",observer.MEMBER_QUEUE_ELF),
                           ("MEMBER_AUTH_AFTER",observer.MEMBER_AUTH_SIGNED),
                           ("MEMBER_AUTH_REVISION",observer.MEMBER_QUEUE_REVISION)):
            with self.subTest(attr=attr), patch.object(observer,attr,value), self.assertRaises(ValueError):
                observer.member_auth_plan()

    def test_no_new_t_install_sidecar_or_redirect(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, "ROOT", Path(tmp)), \
                patch.object(observer, "_verified_installation") as installed:
            trial = Path(tmp)/"artifacts/ws63-audio"/observer.MEMBER_AUTH_TRIAL
            trial.mkdir(parents=True)
            (trial/"plan.json").write_text(json.dumps(observer.member_auth_plan()))
            for name in ("flash309", "preimage309", "passive-transition", "live-map-go", "readback309"):
                path = trial/name
                path.symlink_to(trial/"unused")
                with self.subTest(name=name), self.assertRaises(ValueError):
                    observer._deployment(trial)
                path.unlink()
            installed.assert_not_called()
            observer._deployment(trial)
            installed.assert_called_once_with(trial.parent/observer.MEMBER_QUEUE_TRIAL,
                observer.MEMBER_QUEUE_FLASH, observer.FANGGE_VENDOR_RX_EDGE_PAIR, observer.RX_EDGE_READBACK)

    @unittest.skipUnless((observer.ROOT/"artifacts/ws63-audio"/observer.MEMBER_QUEUE_TRIAL/"SHA256SUMS").is_file(),
                         "frozen MEMBER_QUEUE installation required")
    def test_sealed_t_receipts_and_new_read_only_after_isolation(self):
        root = observer.ROOT/"artifacts/ws63-audio"
        build = root/observer.RX_EDGE_BUILD
        observer.check_rx_edge_build(build)
        args = (root/observer.MEMBER_QUEUE_TRIAL, observer.MEMBER_QUEUE_FLASH,
                observer.FANGGE_VENDOR_RX_EDGE_PAIR, observer.RX_EDGE_READBACK)
        flash = observer._verified_installation(*args)
        for field in ("MEMBER_QUEUE_AP1_RECEIPT", "MEMBER_QUEUE_309_RECEIPT"):
            with patch.object(observer,field,"0"*64), self.assertRaisesRegex(ValueError, "retirement"):
                observer._verified_installation(*args)
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, "ROOT", Path(tmp)), \
                patch.object(observer, "_verified_installation", return_value=flash), \
                patch.object(observer, "check_rx_edge_build") as checked, \
                patch("observe_3372.check_member_auth_predecessor", create=True, side_effect=ValueError("isolation")), \
                patch.object(observer.subprocess, "run", side_effect=AssertionError("device access")) as runner:
            trial = Path(tmp)/"artifacts/ws63-audio"/observer.MEMBER_AUTH_TRIAL
            trial.mkdir(parents=True)
            (trial/"plan.json").write_text(json.dumps(observer.member_auth_plan()))
            with self.assertRaisesRegex(ValueError, "isolation"):
                observer.readback_announcer(trial, build, trial/"readback309")
            self.assertFalse((trial/"readback309").exists())
            checked.assert_called_once_with(build)
            runner.assert_not_called()


class MemberQueue(unittest.TestCase):
    def test_dual_install_replaces_only_the_pinned_releases(self):
        old = observer.member_history_plan()
        plan = observer.member_queue_plan()
        trial = Path(observer.MEMBER_QUEUE_TRIAL)
        window = observer.MEMBER_WINDOWS[trial.name]
        window.verify(plan)
        self.assertEqual((window.signed, window.pair, window.flags),
                         (observer.MEMBER_QUEUE_SIGNED, observer.FANGGE_VENDOR_RX_EDGE_PAIR, "member-queue-1"))
        self.assertEqual(observer._stamp_builds()[trial.name], (window.pair, window.verify))
        self.assertIsNone(observer._reuse(trial))
        self.assertEqual(observer._readback_binding(trial), (trial.name, observer.RX_EDGE_READBACK, "MEMBER_QUEUE_AP1"))
        self.assertEqual({k for k in plan.keys() | old.keys() if plan.get(k) != old.get(k)}, {
            "ws63_trial", "ws63_deployment", "hi3372_trial", "prior_window", "original_309_deployment",
            "ws63_reused", "ws63_signed", "ws63_package", "ws63_elf", "ws63_source_revision",
            "readback_309_expected", "restore_309", "signed", "elf", "g_source_revision", "fangge_after",
            "fangge_flash", "flash_backup_sha", "member_queue_version", "vendor_rxpd_window_version"})
        self.assertEqual((plan["restore_309"], plan["flash_backup_sha"]),
                         (old["readback_309_expected"], old["fangge_after"]))
        self.assertEqual((plan["ws63_flash_range"], plan["flash_range"]),
                         ([0x230000, 0x3c5000], [0x2d000, 0x154000]))
        self.assertEqual((plan["ws63_trial"], plan["ws63_deployment"], plan["hi3372_trial"]), (trial.name,)*3)
        self.assertIs(plan["ws63_reused"], False)
        self.assertNotIn("original_309_deployment", plan)
        self.assertEqual(plan["prior_window"], old["ws63_trial"])
        for key in old:
            if old[key] != plan.get(key):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    window.verify(plan | {key:old[key]})
        for key, value in (("restore_309", observer.IV_LAST_READBACK), ("member_queue_version", True),
                ("vendor_rxpd_window_version", True), ("vendor_tx_retire_version", False),
                ("ws63_reused", 0), ("hi3372_reused", False), ("retry", 1), ("rounds", True),
                ("receive_first_us", 0), ("rf_samples", 1), ("performance_eligible", True),
                ("flash_range", [0x2d000,0x155000]), ("ws63_flash_range", [0x230000,0x3c4000])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                window.verify(plan | {key:value})
        for name, record in observer.MEMBER_WINDOWS.items():
            if name != trial.name:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    record.verify(plan)
        for attr, value in (("RX_EDGE_MANIFEST", None), ("RX_EDGE_END", 0x3c4000),
                ("RX_EDGE_PREIMAGE", observer.IV_LAST_READBACK), ("RX_EDGE_ELF", observer.TX_RETIRE_ELF),
                ("MEMBER_QUEUE_SIGNED", observer.MEMBER_HISTORY_SIGNED),
                ("FANGGE_VENDOR_RX_EDGE_PAIR", observer.FANGGE_VENDOR_IV_LAST_PAIR)):
            with self.subTest(attr=attr), patch.object(observer, attr, value), self.assertRaises(ValueError):
                observer.member_queue_plan()

    def test_only_same_window_peer_gate_can_arm(self):
        self._check_peer_gate(observer.MEMBER_QUEUE_TRIAL, observer.member_queue_plan, observer.MEMBER_HISTORY_TRIAL)
        self._check_peer_gate(observer.MEMBER_AUTH_TRIAL, observer.member_auth_plan, observer.MEMBER_QUEUE_TRIAL)

    def _check_peer_gate(self, window, plan, prior):
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, "ROOT", Path(tmp)):
            trial = Path(tmp)/"artifacts/ws63-audio"/window
            out = trial/"observed-3372"
            out.mkdir(parents=True)
            current, old = observer.MEMBER_WINDOWS[window], observer.MEMBER_WINDOWS[prior]
            raw = json.dumps(plan()).encode()
            (trial/"plan.json").write_bytes(raw)
            armed = observer.time.monotonic_ns()
            (out/"armed").write_text(str(armed))
            gate = dict(window=trial.name, armed_ns=armed, flags=current.flags, stage="before-init",
                        signed=current.signed, plan_sha256=hashlib.sha256(raw).hexdigest(),
                        tcl_sha256=hashlib.sha256(Path(observer.__file__).with_name("observe_3372.tcl").read_bytes()).hexdigest())
            proof = out/"tcl-preflight.json"
            proof.write_text(json.dumps(gate))
            observer.require_peer_gate(trial)
            with patch.object(observer, "Session", side_effect=AssertionError("device access")) as owner:
                with self.assertRaisesRegex(ValueError, "live parent boundary"):
                    observer.capture(trial, trial/"observe", False)
                for change in (dict(flags=old.flags), dict(signed=old.signed),
                               dict(window=prior), dict(plan_sha256=None), dict(tcl_sha256=None)):
                    proof.write_text(json.dumps(gate | change))
                    with self.subTest(change=change), self.assertRaisesRegex(ValueError, "pre-init"):
                        observer.capture(trial, trial/"observe", True)
                owner.assert_not_called()

    @unittest.skipUnless((observer.ROOT/"artifacts/ws63-audio"/observer.RX_EDGE_BUILD/"manifest.json").is_file(),
                         "frozen RX_EDGE build required")
    def test_frozen_rx_edge_rejects_crossed_build_backup_flash_and_readback(self):
        base = observer.ROOT/"artifacts/ws63-audio"
        build = base/observer.RX_EDGE_BUILD
        meta = observer.check_rx_edge_build(build)
        self.assertEqual((meta["image_sha256"], meta["package_sha256"]), observer.FANGGE_VENDOR_RX_EDGE_PAIR)
        for verify, wrong in ((observer.check_rx_edge_build, base/observer.TX_RETIRE_BUILD),
                              (observer.check_tx_retire_build, build)):
            with self.assertRaises(ValueError):
                verify(wrong)
        old = observer.rx_edge_predecessor()
        self.assertEqual(hashlib.sha256(old).hexdigest(), observer.RX_EDGE_PREIMAGE)
        image = (build/"ws63-audio-sign.bin").read_bytes()
        full = image.ljust(len(old), b"\xff")
        self.assertEqual((len(old), len(image)), (0x195000, 1657536))

        # Only the previous window is archived. All new receipts below
        # live in a temporary directory. No actual deployment or AP1 read.
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, "ROOT", Path(tmp)), \
                patch.object(observer, "rx_edge_predecessor", return_value=old):
            root = Path(tmp)/"artifacts/ws63-audio"
            trial = root/observer.MEMBER_QUEUE_TRIAL
            pre = trial/"preimage309"
            pre.mkdir(parents=True)
            plan = json.dumps(observer.member_queue_plan()).encode()
            (trial/"plan.json").write_bytes(plan)
            observer.ap1_read_command(observer.SERIAL, {"application":(0x230000,len(old))}, pre)
            (pre/"openocd.log").write_bytes(b"CODE_BEGIN=running\nCODE_END=running\n")
            before = dict(serial=observer.SERIAL, scope=[0x230000,observer.RX_EDGE_END], original_match=True,
                          sha256_read=observer.RX_EDGE_PREIMAGE, cpu_running_before_and_after=True)
            (pre/"result.json").write_text(json.dumps(before))
            for bad in (old[:-4096], full):
                (pre/"application.bin").write_bytes(bad)
                with self.assertRaises(ValueError):
                    observer.check_rx_edge_preimage(trial)
            (pre/"application.bin").write_bytes(old)
            self.assertEqual(observer.check_rx_edge_preimage(trial), hashlib.sha256(plan).hexdigest())

            output = trial/"readback309"
            (trial/"flash309").mkdir()
            receipt = trial/"flash309/metadata.json"
            command = ["flash", str(root/observer.RX_EDGE_BUILD/"ws63-audio-app.fwpkg")]
            flash = dict(meta, serial=observer.SERIAL, entry="ws63-audio", phase="finished",
                         terminal=True, reset_exit=0, flash_exit=0, flash=command)
            for wrong in (dict(image_sha256=observer.FANGGE_VENDOR_TX_RETIRE_PAIR[0]),
                          dict(package_sha256=observer.FANGGE_VENDOR_TX_RETIRE_PAIR[1]),
                          dict(flash=["flash",str(root/observer.TX_RETIRE_BUILD/"ws63-audio-app.fwpkg")]),
                          dict(flash_exit=1), dict(reset_exit=False)):
                receipt.write_text(json.dumps(flash | wrong))
                with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                    observer._deployment(trial)
            receipt.write_text(json.dumps(flash))
            marker = "MEMBER_QUEUE_AP1=" + hashlib.sha256(plan).hexdigest() + "-" + "a"*32
            output.mkdir()
            observer.ap1_read_command(observer.SERIAL, {"application":(0x230000,len(old))}, output,
                                      read_commands=("echo " + marker,))
            log = f"CODE_BEGIN=running\n{marker}\nCODE_END=running\n".encode()
            (output/"openocd.log").write_bytes(log)
            after = dict(serial=observer.SERIAL, scope=before["scope"], bytes_read=len(old), signed_image_length=len(image),
                         same_signed_image=True, erased_pad=True, whole_range_matches=True, cpu_running_before_and_after=True,
                         sha256_read=observer.RX_EDGE_READBACK, original_309_deployment=trial.name, nonce="a"*32,
                         plan_sha256=hashlib.sha256(plan).hexdigest(), log_sha256=hashlib.sha256(log).hexdigest())
            (output/"result.json").write_text(json.dumps(after))
            for bad in (old, full[:-1]+b"\0"):
                (output/"application.bin").write_bytes(bad)
                with self.assertRaises(ValueError):
                    observer.verified_announcer(trial)
            (output/"application.bin").write_bytes(full)
            self.assertEqual(observer.verified_announcer(trial)["readback_sha256"], observer.RX_EDGE_READBACK)
            for wrong in (dict(original_309_deployment=observer.TX_RETIRE_TRIAL),
                          dict(plan_sha256="0"*64), dict(nonce="b"*32)):
                (output/"result.json").write_text(json.dumps(after | wrong))
                with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                    observer.verified_announcer(trial)


class MemberHistory(unittest.TestCase):
    def test_first_history_gate_rejects_past_window_and_flag(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, "ROOT", Path(tmp)):
            trial = Path(tmp)/"artifacts/ws63-audio"/observer.MEMBER_HISTORY_TRIAL
            out = trial/"observed-3372"
            out.mkdir(parents=True)
            raw = json.dumps(observer.member_history_plan()).encode()
            (trial/"plan.json").write_bytes(raw)
            armed = observer.time.monotonic_ns()
            (out/"armed").write_text(str(armed))
            gate = dict(window=trial.name, armed_ns=armed, flags="member-history-1", stage="before-init",
                        signed=observer.MEMBER_HISTORY_SIGNED, plan_sha256=hashlib.sha256(raw).hexdigest(),
                        tcl_sha256=hashlib.sha256(Path(observer.__file__).with_name("observe_3372.tcl").read_bytes()).hexdigest())
            proof = out/"tcl-preflight.json"
            proof.write_text(json.dumps(gate))
            observer.require_peer_gate(trial)
            for change in ({"flags":"member-clock-1"}, {"signed":observer.MEMBER_CLOCK_SIGNED},
                           {"window":observer.TX_RETIRE_TRIAL},{"tcl_sha256":"0"*64}):
                proof.write_text(json.dumps(gate | change))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    observer.require_peer_gate(trial)

    def test_only_g_changes_and_fresh_t_proof_required(self):
        plan = observer.member_history_plan()
        old = observer.tx_retire_plan()
        observer.check_member_history_plan(plan)
        for k in ("ws63_elf", "ws63_signed", "ws63_package", "ws63_source_revision",
                  "receive_first_us", "pcm_bytes", "retry", "rf_samples", "ws63_flash_range"):
            self.assertEqual(plan[k], old[k])
        self.assertEqual(plan["flash_backup_sha"],old["fangge_after"])
        self.assertNotIn(observer.MEMBER_HISTORY_TRIAL, observer._stamp_builds())
        self.assertEqual(observer._readback_binding(Path(observer.MEMBER_HISTORY_TRIAL)),
                         (observer.TX_RETIRE_TRIAL, observer.TX_RETIRE_READBACK, "MEMBER_HISTORY_AP1"))
        for k,v in (("member_history_version",True),("member_remote_features_version",True),
                    ("member_gap_us",0),("member_history_points",43),("ws63_reused",1),
                    ("retry",1),("rf_samples",1),("signed",old["signed"]),("elf",old["elf"]),
                    ("prior_window",observer.MEMBER_CLOCK_TRIAL),("hi3372_reused",False)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                observer.check_member_history_plan(plan | {k:v})


class TxRetire(unittest.TestCase):
    def test_plan_keeps_member_clock_and_rejects_missing_or_mixed_identity(self):
        with patch.object(observer, "TX_RETIRE_MANIFEST", None), self.assertRaisesRegex(ValueError, "release identity"):
            observer.tx_retire_plan()
        plan = observer.tx_retire_plan()
        old = observer.member_clock_plan()
        observer.check_tx_retire_plan(plan)
        self.assertEqual({k for k in plan.keys() | old.keys() if plan.get(k) != old.get(k)},
            {"ws63_trial","ws63_deployment","ws63_signed","ws63_package","ws63_elf","ws63_source_revision",
             "readback_309_expected","restore_309","prior_window","original_309_deployment","flash_range",
             "fangge_flash","flash_backup_sha","vendor_tx_retire_version","hi3372_reused","ws63_reused"})
        self.assertEqual((plan["prior_window"], plan["hi3372_trial"]), (observer.MEMBER_CLOCK_TRIAL,)*2)
        self.assertTrue(plan["hi3372_reused"])
        self.assertFalse(plan["ws63_reused"])
        self.assertIsNone(observer._reuse(Path(observer.TX_RETIRE_TRIAL)))
        self.assertNotIn(observer.TX_RETIRE_TRIAL, observer.LINK_WINDOWS)
        self.assertEqual(observer._readback_binding(Path(observer.TX_RETIRE_TRIAL)),
                         (observer.TX_RETIRE_TRIAL, observer.TX_RETIRE_READBACK, "TX_RETIRE_AP1"))
        self.assertEqual(observer._readback_end(observer.TX_RETIRE_TRIAL), plan["ws63_flash_range"][1])
        for k, v in (("vendor_tx_retire_version", True), ("ws63_elf", old["ws63_elf"]),
                     ("vendor_iv_last_version", 0), ("retry", 1), ("rf_samples", 1), ("ws63_reused", True),
                     ("pcm_bytes", 323), ("receive_first_us", 0), ("prior_window", observer.IV_LAST_TRIAL),
                     ("hi3372_trial", observer.GROUP_INSTALL_TRIAL), ("bcpu_status_window", True)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                observer.check_tx_retire_plan(plan | {k:v})

    def test_new_gate_rejects_foreign_flags_and_copied_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)/observer.TX_RETIRE_TRIAL
            out = trial/"observed-3372"
            out.mkdir(parents=True)
            raw = json.dumps(observer.tx_retire_plan()).encode()
            (trial/"plan.json").write_bytes(raw)
            armed = observer.time.monotonic_ns()
            (out/"armed").write_text(str(armed))
            gate = dict(window=trial.name, armed_ns=armed, flags="member-clock-1", stage="before-init",
                        signed=observer.MEMBER_CLOCK_SIGNED, plan_sha256=hashlib.sha256(raw).hexdigest(),
                        tcl_sha256=hashlib.sha256(Path(observer.__file__).with_name("observe_3372.tcl").read_bytes()).hexdigest())
            for change in ({}, {"flags":"group-install-1"}, {"signed":observer.GROUP_INSTALL_SIGNED},
                           {"window":observer.MEMBER_CLOCK_TRIAL}, {"plan_sha256":"0"*64}):
                (out/"tcl-preflight.json").write_text(json.dumps(gate | change))
                if change:
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        observer.require_peer_gate(trial)
                else:
                    observer.require_peer_gate(trial)

    @unittest.skipUnless((observer.ROOT/"artifacts/ws63-audio"/observer.TX_RETIRE_BUILD/"manifest.json").is_file(),
                         "frozen TX_RETIRE build required")
    def test_frozen_build_and_retired_t(self):
        base = observer.ROOT/"artifacts/ws63-audio"
        build = base/observer.TX_RETIRE_BUILD
        self.assertEqual(observer.check_tx_retire_build(build)["image_sha256"], observer.FANGGE_VENDOR_TX_RETIRE_PAIR[0])
        with self.assertRaises(ValueError):
            observer.check_tx_retire_build(base/"build-fangge-media-309-iv-last-20261214")
        pre = observer.tx_retire_predecessor()
        self.assertEqual(len(pre), observer.TX_RETIRE_END-0x230000)
        self.assertEqual(hashlib.sha256(pre).hexdigest(), observer.TX_RETIRE_PREIMAGE)
        self.assertEqual(pre[:observer.LINK_CHECK_END-0x230000],
                         (base/observer.MEMBER_CLOCK_TRIAL/"readback309/application.bin").read_bytes())


class MemberClock(unittest.TestCase):
    # The real release is pinned. Use the same signature as the other member windows.
    def test_unpinned_or_previous_g_cannot_arm(self):
        current = observer.member_clock_plan()
        old = observer.group_install_plan()
        for field, prior in (("MEMBER_CLOCK_SIGNED", old["signed"]), ("MEMBER_CLOCK_ELF", old["elf"]),
                             ("MEMBER_CLOCK_REVISION", old["g_source_revision"]),
                             ("MEMBER_CLOCK_AFTER", old["fangge_after"])):
            for bad in (None, "", "z"*len(prior), prior):
                with self.subTest(field=field, bad=bad), patch.object(observer, field, bad):
                    with self.assertRaisesRegex(ValueError, "release identity"):
                        observer.check_member_clock_plan(current)

    def test_exact_one_shot_plan_inherits_iv_last_media_and_group_install_range(self):
        plan = observer.member_clock_plan()
        prior = observer.iv_last_plan()
        observer.check_member_clock_plan(plan)
        observer.check_iv_last_plan(prior)
        self.assertNotIn(observer.MEMBER_CLOCK_TRIAL, observer.LINK_WINDOWS)
        self.assertNotIn(observer.MEMBER_CLOCK_TRIAL, observer._stamp_builds())
        self.assertEqual(plan["flash_backup_sha"], prior["fangge_after"])
        self.assertEqual(plan["flash_range"], [0x2d000, 0x154000])
        self.assertEqual(plan["ws63_flash_range"], [0x230000, 0x3c5000])
        self.assertEqual(plan["original_309_deployment"], observer.IV_LAST_TRIAL)
        self.assertEqual(plan["media_rate_source"], "sdk-shared-at-arm")
        self.assertNotIn("restore_309", plan)
        for key in ("ws63_signed", "ws63_package", "ws63_elf", "ws63_source_revision", "controller",
                    "vendor_link_check_version", "vendor_iv_last_version", "readback_309_expected",
                    "receive_first_us", "pcm_bytes", "interval_us", "nominal_frames", "sample_gate", "pcm_gate"):
            self.assertEqual(plan[key], prior[key])
        for key, bad in (("ws63_reused", 1), ("hi3372_reused", True), ("original_309_deployment", observer.LINK_CHECK_TRIAL),
                         ("prior_window", observer.GROUP_INSTALL_TRIAL), ("readback_309_expected", observer.LINK_CHECK_READBACK),
                         ("ws63_elf", observer.LINK_CHECK_ELF), ("restore_309", observer.IV_LAST_READBACK),
                         ("ws63_flash_range", [0x230000,0x3c4000]), ("flash_range", [0x2d000,0x155000]),
                         ("flash_backup_sha", plan["fangge_after"]), ("signed", prior["signed"]),
                         ("rounds", True), ("retry", 1), ("receive_first_us", 0), ("pcm_bytes", 323),
                         ("vendor_iv_last_version", False), ("member_clock_version", True),
                         ("media_rate_source", "33565"), ("rf_samples", 1), ("media_txpd_trace", True),
                         ("bcpu_status_window", True), ("passive_iq_auxiliary", {})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                observer.check_member_clock_plan(plan | {key: bad})
        for validator in (observer.check_iv_last_plan, observer.check_group_install_plan):
            with self.assertRaises(ValueError):
                validator(plan)

    def test_no_second_install_sidecar_or_wrong_elf(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, "ROOT", Path(tmp)):
            trial = Path(tmp)/"artifacts/ws63-audio"/observer.MEMBER_CLOCK_TRIAL
            trial.mkdir(parents=True)
            (trial/"plan.json").write_text(json.dumps(observer.member_clock_plan()))
            for name in ("flash309", "preimage309", "passive-transition", "live-map-go"):
                (trial/name).mkdir()
                with self.subTest(name=name), self.assertRaises(ValueError):
                    observer._deployment(trial)
                (trial/name).rmdir()
            for name in ("ws63-audio-sign.bin", "ws63-audio-app.fwpkg", "ws63-audio.elf"):
                (Path(tmp)/name).write_bytes(b"wrong")
            with patch.object(observer.subprocess, "run") as runner, self.assertRaisesRegex(ValueError, "pinned"):
                observer.readback_announcer(trial, Path(tmp), trial/"readback309")
            runner.assert_not_called()

    def test_current_g_preflight_and_live_parent_required(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, "ROOT", Path(tmp)):
            trial = Path(tmp)/"artifacts/ws63-audio"/observer.MEMBER_CLOCK_TRIAL
            g = trial/"observed-3372"
            g.mkdir(parents=True)
            raw = json.dumps(observer.member_clock_plan()).encode()
            (trial/"plan.json").write_bytes(raw)
            armed = observer.time.monotonic_ns()
            (g/"armed").write_text(str(armed))
            gate = dict(window=trial.name, armed_ns=armed, flags="member-clock-1", stage="before-init",
                        signed=observer.MEMBER_CLOCK_SIGNED, plan_sha256=hashlib.sha256(raw).hexdigest(),
                        tcl_sha256=hashlib.sha256(Path(observer.__file__).with_name("observe_3372.tcl").read_bytes()).hexdigest())
            proof = g/"tcl-preflight.json"
            proof.write_text(json.dumps(gate))
            observer.require_peer_gate(trial)
            with patch.object(observer.time, "monotonic_ns", return_value=armed + 40_000_000_000):
                with self.assertRaisesRegex(ValueError, "pre-init"):
                    observer.require_peer_gate(trial)
            with patch.object(observer, "Session", side_effect=AssertionError("unexpected device access")) as session:
                for name, enabled in (("observe", False), ("foreign", True)):
                    with self.assertRaisesRegex(ValueError, "live parent boundary"):
                        observer.capture(trial, trial/name, enabled)
                for change in (dict(flags="group-install-1"), dict(signed=observer.GROUP_INSTALL_SIGNED),
                               dict(window=observer.IV_LAST_TRIAL), dict(plan_sha256=None), dict(tcl_sha256=None)):
                    proof.write_text(json.dumps(gate | change))
                    with self.subTest(change=change), self.assertRaisesRegex(ValueError, "pre-init"):
                        observer.capture(trial, trial/"observe", True)
                session.assert_not_called()

    @unittest.skipUnless((observer.ROOT/"artifacts/ws63-audio"/observer.IV_LAST_TRIAL/"SHA256SUMS").is_file(),
                         "requires archived IV_LAST deployment")
    def test_iv_last_original_application_and_fault_retirement(self):
        root = observer.ROOT/"artifacts/ws63-audio"
        name, receipt, pair, image, tag = observer._reuse(root/observer.MEMBER_CLOCK_TRIAL)
        self.assertEqual((name, pair, image, tag), (observer.IV_LAST_TRIAL, observer.FANGGE_VENDOR_IV_LAST_PAIR,
                                                   observer.IV_LAST_READBACK, "MEMBER_CLOCK_AP1"))
        flash = observer._verified_installation(root/name, receipt, pair, image)
        self.assertEqual([flash["application_begin"], flash["application_end"]], [0x230000,0x3c5000])
        with self.assertRaisesRegex(ValueError, "installation receipt"):
            observer._verified_installation(root/name, observer.INSTALL_CHECK_FLASH, pair, image)


class AP1Observation(unittest.TestCase):
    def test_b2_map_requires_exact_new_echo_in_order(self):
        for window, expected in ((observer.B2_MAP_TRIAL, "B2_MAP_AP1"), (observer.RX_LEAD_TRIAL, "RX_LEAD_AP1"),
                                 (observer.TX_DISPATCH_TRIAL, "TX_DISPATCH_AP1"),
                                 (observer.INSTALL_CHECK_TRIAL, "INSTALL_CHECK_AP1"),
                                 (observer.REJECT_TRIAL, "RX_REJECT_AP1"),
                                 (observer.HOST_CANCEL_TRIAL, "HOST_CANCEL_AP1"),
                                 (observer.GROUP_INSTALL_TRIAL, "GROUP_INSTALL_AP1"),
                                 (observer.RX_HISTORY_TRIAL, "RX_HISTORY_AP1")):
            with self.subTest(window=window):
                self._check_map_echo(window, expected)

    def test_tx_retire_full_scope_and_fresh_echo(self):
        self._check_map_echo(observer.TX_RETIRE_TRIAL, "TX_RETIRE_AP1", hex(observer.TX_RETIRE_END-0x230000))
        self._check_map_echo(observer.MEMBER_HISTORY_TRIAL, "MEMBER_HISTORY_AP1", hex(observer.TX_RETIRE_END-0x230000))
        self._check_map_echo(observer.MEMBER_QUEUE_TRIAL, "MEMBER_QUEUE_AP1", hex(observer.RX_EDGE_END-0x230000))
        self._check_map_echo(observer.MEMBER_AUTH_TRIAL, "MEMBER_AUTH_AP1", hex(observer.RX_EDGE_END-0x230000))

    def test_member_clock_uses_the_full_iv_last_range_with_its_own_marker(self):
        self._check_map_echo(observer.IV_LAST_TRIAL, "IV_LAST_AP1", "0x195000")
        self._check_map_echo(observer.MEMBER_CLOCK_TRIAL, "MEMBER_CLOCK_AP1", "0x195000")

    def _check_map_echo(self, window, expected, size="0x194000"):
        with tempfile.TemporaryDirectory() as tmp, patch.object(observer, "ROOT", Path(tmp)):
            trial = Path(tmp)/"artifacts/ws63-audio"/window
            d = trial/"readback309"
            d.mkdir(parents=True)
            tag = observer._readback_binding(trial)[2]
            mark = tag + "=" + "c"*64 + "-" + "a"*32
            cmd = ("adapter serial 23121309\nset WS63_FLASH 0\n"
                   f"ws63_ap1_dump {{{d/'application.bin'}}} 0x230000 {size}\necho {mark}\n")
            lines = ["CODE_BEGIN=running", mark, "CODE_END=running"]

            def check(script, rows):
                (d/"readback.cfg").write_text(script)
                log = ("\n".join(rows)+"\n").encode()
                (d/"openocd.log").write_bytes(log)
                observer._verify_ap1_log(d, mark, hashlib.sha256(log).hexdigest())

            self.assertEqual(tag, expected)
            check(cmd, lines)
            if window in observer.MEMBER_WINDOWS:
                old = mark.replace(tag, {observer.MEMBER_CLOCK_TRIAL:"IV_LAST_AP1",
                                         observer.TX_RETIRE_TRIAL:"MEMBER_CLOCK_AP1",
                                         observer.MEMBER_HISTORY_TRIAL:"TX_RETIRE_AP1",
                                         observer.MEMBER_QUEUE_TRIAL:"MEMBER_HISTORY_AP1",
                                         observer.MEMBER_AUTH_TRIAL:"MEMBER_QUEUE_AP1"}[window])
                with self.assertRaisesRegex(ValueError, "AP1"):
                    check(cmd.replace(mark, old), [lines[0], old, lines[-1]])
            for bad in (lines[:1]+lines[2:], lines + [mark], lines[::-1], lines + ["READBACK_FAILED=1"],
                        lines+["OTHER_AP1=wrong"], [lines[0],mark.replace(tag, "TX_PD_AP1"),lines[-1]]):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    check(cmd, bad)
            for bad in (cmd.replace(mark, "TX_PD_AP1=wrong"), cmd+"echo OTHER_AP1=bad\n",
                        cmd.replace(size, hex(int(size, 16)-4096)), cmd.replace("23121309", "23121305")):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    check(bad, lines)
