"""Only sealed receipts and data mutations in memory. Never call the live gate."""
from pathlib import Path
from unittest.mock import patch
import unittest

import same_member_archive as a


class FaultArchive(unittest.TestCase):
    def test_pinned_replay_after_operator_change(self):
        read_bytes = Path.read_bytes

        def archive_only(p):
            if p.is_relative_to(a.w.ROOT/'tools'):
                raise AssertionError('current operator read '+p.name)
            return read_bytes(p)

        with patch.object(a.w, 'ready', side_effect=AssertionError), \
             patch.object(a.fault, 'verify', side_effect=AssertionError), \
             patch.object(Path, 'read_bytes', archive_only):
            result = a.replay()
        self.assertEqual(result['fault_joint_sha256'], '07807bfbd3a8adcccda5e6c1986f65c628c1c06c6f792bb5a3154a5b6a2e6435')
        self.assertEqual(result['git_tools'], 37)
        for k in ('group_removed', 'normal_release', 'media_pass', 'current_state_verified',
                  'g_owner_slots_verified', 'same_boot_reuse', 'reset_authorized', 'write_authorized'):
            self.assertIs(result[k], False)

    def test_original_tool_bytes_required(self):
        real = a.subprocess.check_output
        def changed(argv, **kwargs):
            if argv[-1].endswith('/loader_download.py'):
                return b'not the frozen blob'
            return real(argv, **kwargs)
        with patch.object(a.subprocess, 'check_output', changed):
            self.assertRaisesRegex(ValueError, 'loader_download.py', a.original_tools)

    def test_missing_record_or_wrong_stage(self):
        rows = a.w.layout()
        for stage in ('idle', 'retired'):
            folder = a.w.o.outdir(a.W, stage)
            with self.subTest(stage=stage):
                with patch.object(a, 'get', return_value={'stage': 'boot', 'confirmed': False}):
                    self.assertRaises(ValueError, a.records, stage, rows, {})
                broken = a.get(folder/'result.json') | {'owner-paths_sha256': '0'*64}
                operation = a.get(folder/(stage+'-operation.json'))
                with patch.object(a, 'get', side_effect=[operation, broken]):
                    self.assertRaisesRegex(ValueError, 'owner-paths', a.records, stage, rows, {})

    def test_no_other_parent_or_delete_call(self):
        data = {k: a.read(a.fault.BASE/(k+'.bin')) for k in
                ('native-group', 'native-controller', 'native-member', 'host-paths', 'native-open')}
        a.parked(data)
        # v5 Controller remove call/result/transport/ingress and group removes/host_gone.
        for name, offset in (('native-member', 12), ('native-controller', 36), ('native-controller', 192),
                             ('native-controller', 280), ('native-controller', 368),
                             ('native-group', 36), ('native-group', 48), ('native-open', 52)):
            bad = bytearray(data[name])
            bad[offset] ^= 1
            with self.subTest(name=name, offset=offset):
                self.assertRaises(ValueError, a.parked, data | {name: bytes(bad)})


if __name__ == '__main__':
    unittest.main()
