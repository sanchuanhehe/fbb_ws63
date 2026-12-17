"""CDC1 G-side boot, installation and AP0 boundaries. No probe, radio or serial access."""
from contextlib import ExitStack
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, call, patch

import observe_309 as t
import observe_3372 as g
import ccm_selector as ccm


def digest(data):
    return hashlib.sha256(data).hexdigest()


class CcmDriverLink(unittest.TestCase):
    def setUp(self):
        def definition(name, source, line, low, size, first):
            args = [first] + ('key key_len keyslot_handle iv iv_len aad aad_len '
                              'cipher_text plain_text data_len tag tag_len').split() if first else []
            return (f'0x10: DW_TAG_subprogram\n  DW_AT_name ("{name}")\n'
                    f'  DW_AT_decl_file ("/tmp/{source}")\n  DW_AT_decl_line ({line})\n'
                    f'  DW_AT_low_pc ({low:#x})\n  DW_AT_high_pc ({low+size:#x})\n' +
                    ''.join(f'0x12:   DW_TAG_formal_parameter\n    DW_AT_name ("{s}")\n' for s in args))
        self.control = definition(ccm._CONTROL, 'cipher_simple.c', 20, 0x7009ad46, 36, None)
        self.verify = definition(ccm._WRAPPER, 'cipher_simple.c', 271, 0, 46, 'alg')
        self.dump = (self.control + self.verify +
                     '0x20: DW_TAG_subprogram\n  DW_AT_declaration (true)\n' +
                     definition(ccm._DRIVER, 'drv_symc_ccm.c', 145, 0, 136, 'symc_alg'))
        self.sections = [dict(flags=6, size=36, address=0x7009ad46)]
        self.map = ('cipher_simple.c.obj):(.text.uapi_drv_cipher_symc_crypt)\n' +
                    ''.join(f'drv_symc_ccm.c.obj):(.debug_{i})\n' for i in range(6)))

    def check(self, dump=None):
        return ccm._ccm_retention(ccm._ccm_definitions(dump or self.dump),
                                  {ccm._CONTROL}, self.map, self.sections)

    def test_debug_only_with_real_control(self):
        result = self.check()
        self.assertIs(result['generic_verify_in_image'], False)
        self.assertEqual(result['definitions'][ccm._WRAPPER]['arguments'], 13)
        self.assertNotIn('plain_text', json.dumps(result))

    def test_no_inference_from_declaration_or_wrong_definition(self):
        for dump in (self.dump.replace(self.verify, ''), self.dump + self.verify,
                     self.dump.replace('(271)', '(360)'), self.dump.replace('plain_text', 'verdict'),
                     self.dump.replace('DW_AT_high_pc', 'DW_AT_low_pc')):
            with self.assertRaises(ValueError):
                self.check(dump)

    def test_executable_collision_and_missing_control(self):
        with self.assertRaises(ValueError):
            ccm._ccm_retention(ccm._ccm_definitions(self.dump), {ccm._CONTROL, ccm._DRIVER},
                               self.map, self.sections)
        for sections in ([], self.sections * 2, self.sections + [dict(flags=6, size=2, address=80)]):
            self.sections = sections
            with self.assertRaises(ValueError):
                self.check()

    def test_unexpected_link_input(self):
        self.map += 'drv_symc_ccm.c.obj):(.text.part.1)\n'
        with self.assertRaises(ValueError):
            self.check()


class CcmPublicInterfaces(unittest.TestCase):
    """Test public type selection and CDC1 linkage separately, without packet inputs."""

    def test_sdk_builtin_cipher_mapping(self):
        from audit_radio_reference import HI
        inc = HI / 'include/middleware/utils'
        lib = HI / 'open_source/mbedtls/mbedtls_v3.6.5'
        dispatch = lib / 'library/psa_crypto_cipher.c'
        if not dispatch.is_file() or not (inc/'psa/psa_crypto.h').is_file():
            self.skipTest('Hi3372 headset SDK not installed')
        source = Path(__file__).with_name('test_ccm_psa.c')
        with TemporaryDirectory() as tmp:
            obj, exe = Path(tmp)/'ids.o', Path(tmp)/'mapping'
            # Separate translation units prevent either set of headers defining the other API.
            subprocess.run(['cc', '-std=c11', '-O2', '-I', inc, '-DFANGGE_PSA_IDS',
                            '-c', source, '-o', obj], check=True)
            subprocess.run(['cc', '-std=c11', '-O2', '-ffunction-sections', '-fdata-sections',
                            '-I', lib/'include', '-I', lib/'library', source, dispatch, obj,
                            '-Wl,--gc-sections', '-o', exe], check=True)
            self.assertEqual(subprocess.check_output([exe], text=True), 'CCM4 mapping AES=0 SM4=-134\n')

    def test_cdc1_exported_psa_and_mbedtls_entry_points(self):
        from audit_radio_reference import HI3372_TOOLS
        from ft1_lengths import pinned
        nm = HI3372_TOOLS / 'llvm-nm'
        tx = g.ARTIFACTS / 'hi3372-ccm-select-20261216/checked/application.elf'
        rx = g.ARTIFACTS / t.CCM_DUAL_BUILD / 'ws63-audio.elf'
        if not all(p.is_file() for p in (nm, tx, rx, rx.with_suffix('.map'))):
            self.skipTest('CDC1 deployment or SDK toolchain missing')
        for path, sha, control in ((tx, t.CCM_SELECTOR_ELF, 'uapi_drv_cipher_symc_crypt'),
                                   (rx, t.CCM_DUAL_ELF, 'mbedtls_aes_init')):
            with self.subTest(image=path.name):
                pinned(path, sha)
                names = subprocess.check_output(
                    [nm, '--defined-only', '--format=just-symbols', path], text=True).splitlines()
                self.assertIn(control, names)
                self.assertFalse([n for n in names if n.startswith('psa_') or
                                  (n.startswith('mbedtls_') and
                                   any(s in n for s in ('sm4', 'ccm', 'aead', 'cipher_auth')))])
        link_map = pinned(rx.with_suffix('.map'),
                          'f742f35ff3e43b6af33c20efa8a60dafc2484b7fcc4bf9788989129176f04420')
        discarded, live = link_map.split(b'Discarded input sections', 1)[1].split(b'Memory Configuration', 1)
        for suffix in (b'setkey', b'auth_decrypt'):
            section = b'.text.mbedtls_ccm_' + suffix
            self.assertIn(section + b'\n', discarded)
            self.assertNotIn(section, live)


class CcmSelectorG(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        tree = Path(self.stack.enter_context(TemporaryDirectory())).resolve()
        self.art = tree / 'artifacts/ws63-audio'
        self.trial = self.art / t.CCM_DUAL_TRIAL
        self.trial.mkdir(parents=True)
        self.proof = self.trial / 'flash3372'
        self.prior = self.art / t.MEMBER_AUTH_TRIAL / 'flash3372'
        self.elf = self.art / 'hi3372-ccm-select-20261216/checked/application.elf'
        self.plan = t.ccm_dual_plan()
        (self.trial / 'plan.json').write_text(json.dumps(self.plan))
        self.identity = dict(image=t.FANGGE_VENDOR_CCM_PAIR[0], package_sha256=t.FANGGE_VENDOR_CCM_PAIR[1],
                             readback_sha256=t.CCM_DUAL_READBACK)
        tcl = tree / 'tools/ws63_audio/hi3372_peer/observe_3372.tcl'
        tcl.parent.mkdir(parents=True)
        shutil.copyfile(g.TCL, tcl)
        self.stack.enter_context(patch.multiple(g, ARTIFACTS=self.art, TCL=tcl))
        self.verified = self.stub('verified_announcer', self.identity)
        self.free = self.stub('require_free_retired_probe')
        self.read = self.stub('collect_identified_records')
        self.probe = self.stub('run_debug')
        self.port = self.stub('p2_port', MagicMock())
        self.armed = MagicMock()
        self.stack.enter_context(patch.dict(sys.modules, passive_transition=SimpleNamespace(require_armed=self.armed)))

    def stub(self, name, result=None):
        return self.stack.enter_context(patch.object(g, name, return_value=result))

    def test_pair_policy_and_layout(self):
        r = g.CCM_SELECTOR_RELEASE
        self.assertEqual((r.signed_size, r.span, r.span - r.signed_size), (1208976, 0x128000, 3440))
        self.assertEqual(g.MEDIA_PROFILES[r.signed], (r, t.CCM_SELECTOR_ELF, t.FANGGE_VENDOR_CCM_PAIR, t.CCM_DUAL_ELF))
        self.assertIn(t.FANGGE_VENDOR_CCM_PAIR, g.INSTALL_PAIRS)
        self.assertTrue(g.media_pair_matches(r.signed, t.FANGGE_VENDOR_CCM_PAIR))
        g.check_install_pair(r.signed, t.FANGGE_VENDOR_CCM_PAIR, self.plan)
        for signed, pair in ((t.MEMBER_AUTH_SIGNED, t.FANGGE_VENDOR_CCM_PAIR),
                             (r.signed, t.FANGGE_VENDOR_PARENT_IV_PAIR), (r.signed, t.FANGGE_VENDOR_AC1_PAIR)):
            self.assertFalse(g.media_pair_matches(signed, pair))
            with self.assertRaises(ValueError):
                g.check_install_pair(signed, pair, self.plan)
        for changed in (dict(ws63_trial='elsewhere'), dict(ccm_dual_version=0)):
            with self.assertRaises(ValueError):
                g.check_install_pair(r.signed, t.FANGGE_VENDOR_CCM_PAIR, self.plan | changed)
        old, new = g.records_for(g.MEMBER_AUTH_LAYOUT), g.records_for(r.layout)
        self.assertEqual([k for k, _ in new], [k for k, _ in old] + ['ccm-selector'])
        self.assertEqual(len(new), 45)
        self.assertFalse(new[-1][1](bytes(736))['initialized'])
        for size in (735, 737):
            with self.assertRaises(ValueError):
                new[-1][1](bytes(size))
        gate = g.check_live_tcl(self.trial/'observed-3372')
        self.assertEqual((gate['flags'], gate['signed'], gate['stage']), ('ccm-selector-1', r.signed, 'before-init'))

    def test_extension_and_readback(self):
        previous = bytes(g.MEMBER_AUTH_RELEASE.span)
        extra = b'X'*4096
        before = previous + extra
        signed = b'A'*g.CCM_SELECTOR_RELEASE.signed_size
        after = signed + before[len(signed):]
        release = replace(g.CCM_SELECTOR_RELEASE, full=digest(after), predecessor=digest(before), signed=digest(signed))
        self.stub('service_release', release)
        verify = self.stub('verify_loader_receipt')
        self.stack.enter_context(patch.multiple(g, HOST_TAIL_IMAGES=(release.signed,),
                MEMBER_AUTH_RELEASE=replace(g.MEMBER_AUTH_RELEASE, full=digest(previous))))
        self.proof.mkdir()
        row = dict(stage='preimage-confirmed', sha256=digest(before),
                   extension_offset=0x2d000+len(previous), extension_bytes=4096, extension_sha256=digest(extra))
        files = {'before.bin': before, 'after.bin': after, 'before-extension.bin': extra,
                 'events.jsonl': json.dumps(row).encode()+b'\n'}
        for key, data in files.items():
            (self.proof/key).write_bytes(data)
        self.assertEqual(g.service_install(self.proof, self.elf), release)
        verify.assert_called_once_with(self.proof, before, after, len(after))
        for key, data in files.items():
            (self.proof/key).write_bytes(data[:-1]+b'!' if key != 'events.jsonl' else b'{}\n')
            with self.assertRaises(ValueError):
                g.service_install(self.proof, self.elf)
            (self.proof/key).write_bytes(data)
        with patch.object(g, 'MEMBER_AUTH_RELEASE', replace(g.MEMBER_AUTH_RELEASE, full='0'*64)):
            with self.assertRaises(ValueError):
                g.service_install(self.proof, self.elf)
        self.assertEqual(verify.call_count, 1)

    def test_one_preflight_after_t_readback(self):
        prior = self.stub('_ccm_idle_reference', {'hash': 'prior'})
        self.stub('_ccm_idle')
        self.stub('_retired_probe_hash', 'trace')
        self.read.return_value = prior.return_value
        self.verified.return_value = self.identity | dict(readback_sha256='0'*64)
        with self.assertRaises(ValueError):
            g.capture_ccm_preflight(self.trial, self.prior)
        self.verified.return_value = self.identity
        for name in ('observe', 'observed-3372', 'observe-attempt', 'first-boot', 'flash3372', 'passive-transition'):
            (self.trial/name).touch()
            with self.assertRaises(ValueError):
                g.capture_ccm_preflight(self.trial, self.prior)
            (self.trial/name).unlink()
        prior.assert_not_called()
        self.free.assert_not_called()
        (self.trial/'observe-once.sh').touch()
        result = g.capture_ccm_preflight(self.trial, self.prior)
        self.assertEqual(g.check_ccm_predecessor(self.trial), result)
        with self.assertRaises(FileExistsError):
            g.capture_ccm_preflight(self.trial, self.prior)
        self.read.assert_called_once_with(self.trial/'preflight3372', g.MEMBER_AUTH_LAYOUT, self.prior)
        (self.trial/'preflight3372/result.json').write_text('{}')
        with self.assertRaises(ValueError):
            g.check_ccm_predecessor(self.trial)
        self.probe.assert_not_called()
        self.armed.assert_not_called()

    def test_failed_preflight_has_no_receipt(self):
        self.stub('_ccm_idle_reference', {'hash': 'prior'})
        self.read.return_value = {'hash': 'other'}
        with self.assertRaises(ValueError):
            g.capture_ccm_preflight(self.trial, self.prior)
        self.assertFalse((self.trial/'preflight3372/result.json').exists())
        self.probe.assert_not_called()

    def prepare_boot(self):
        self.stub('check_ccm_predecessor')
        self.stub('service_install', g.CCM_SELECTOR_RELEASE)
        self.stub('normal_boot', 'boot')
        self.stub('native_acb_offset_record', {'confirmed': True})
        self.stub('decode_discovery', dict.fromkeys(('completed', 'stack_enabled_callback',
                  'scan_started_callback', 'scan_stopped_callback'), True))
        self.stub('_ccm_idle')
        self.stub('_retired_probe_hash', 'retired')
        self.stub('read_objects', {})
        self.stub('wait_for_announcement')
        self.stub('collect')
        def records(out, layout, proof):
            for name in ('acb-offset', 'discovery'):
                (out/(name+'.bin')).write_bytes(b'')
            return {}
        self.read.side_effect = records
        # No /sys access. Match only the one known serial path.
        old = Path.read_text
        def read(path, *args, **kwargs):
            if str(path) == '/sys/bus/usb/devices/1-2.1.3.1/serial':
                return g.PROBE
            return old(path, *args, **kwargs)
        self.stack.enter_context(patch.object(Path, 'read_text', read))
        g.observe(self.trial, self.proof, self.elf, boot_check=True)
        self.armed.assert_not_called()
        self.probe.assert_not_called()
        self.read.assert_called_once_with(self.trial/'hi3372-boot-records', g.CCM_SELECTOR_LAYOUT, self.proof)

    def test_paired_boot_gates_and_retirement(self):
        self.prepare_boot()
        folder = self.trial/'observed-3372'
        def start(out, stage, layout, **kw):
            self.assertEqual((out, stage, layout), (folder, 'boot', g.CCM_SELECTOR_LAYOUT))
            self.assertFalse(any(kw.values()))
            (out/'normal-restart.log').write_text('PEER_STAGE_OK=boot\n')
            proc = MagicMock()
            proc.__enter__.return_value.wait.return_value = 0
            return proc
        self.probe.side_effect = start
        with patch.object(g.time, 'monotonic', side_effect=(0, 31)):
            g.observe(self.trial, self.proof, self.elf)
        self.assertEqual(self.armed.call_args_list, [call(self.trial), call(self.trial)])
        self.read.assert_called_with(folder, g.CCM_SELECTOR_LAYOUT, self.proof)
        result = json.loads((folder/'result.json').read_bytes())
        self.assertEqual(result['snapshot_log_sha256'], 'retired')
        self.assertIs(result['diagnostic_only'], True)
        self.assertIs(result['performance_eligible'], False)
        g.check_refresh_receipt(self.trial, result)
        with self.assertRaises(ValueError):
            g.check_refresh_receipt(self.trial, result | dict(plan_sha256='0'*64))

    def test_no_trace_or_boot_after_lost_arm(self):
        self.prepare_boot()
        for kw in (dict(vendor_schedule=True), dict(bcpu_status_window=True), dict(media_txpd=True),
                   dict(announcer_trial=self.prior.parent)):
            with self.assertRaises(ValueError):
                g.observe(self.trial, self.proof, self.elf, **kw)
        self.armed.assert_not_called()
        for i, effects in enumerate(([ValueError('missing')], [None, ValueError('lost')])):
            self.armed.side_effect = effects
            with self.assertRaises(ValueError):
                g.observe(self.trial, self.proof, self.elf)
            self.assertEqual((self.trial/'observed-3372').exists(), bool(i))
            self.assertFalse((self.trial/'observed-3372/armed').exists())
        self.probe.assert_not_called()
