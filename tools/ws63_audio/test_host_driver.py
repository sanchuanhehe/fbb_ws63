"""Driver ownership/cleanup tests with mocked CMake, not model passes."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_host


class TemporaryBuild(unittest.TestCase):
    def test_default_and_success_cleanup_only_the_owned_build_failure_retains_it(self):
        for temporary, failed, cleanup_failed in ((False, False, False), (True, False, False), (True, True, False), (True, False, True)):
            with self.subTest(temporary=temporary, failed=failed, cleanup_failed=cleanup_failed), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                component = root/'src/application/ws63/ws63_audio'
                component.mkdir(parents=True)
                (component/'CMakeLists.txt').write_text('modeled input')
                sle = root/'src/include/middleware/services/bts/sle'
                sle.mkdir(parents=True)
                for name in ('sle_common.h', 'sle_ssap_stru.h', 'sle_ssap_client.h', 'sle_ssap_server.h', 'sle_errcode.h',
                             'sle_connection_manager.h', 'sle_device_discovery.h', 'sle_low_latency.h'):
                    (sle/name).write_text(name)
                (root/'src/include/errcode.h').write_text('fixture')
                (root/'unrelated').mkdir()
                (root/'unrelated/evidence').write_text('keep')
                owned = root/'owned-build'
                owned.mkdir()
                (owned/'built-object').write_text('mock object')
                commands = []
                def run(command, **kwargs):
                    commands.append(command)
                    code = int(failed and command[0] == 'ctest')
                    if command[0] == 'ctest':
                        Path(command[-1]).write_text('<testsuite mocked="true"/>')
                    return subprocess.CompletedProcess(command, code, 'MOCK ONLY\n', '')
                args = ['test_host.py', 'trial'] + (['--temporary-build'] if temporary else [])
                remove = test_host.shutil.rmtree
                def cleanup(target):
                    self.assertTrue((root/'artifacts/ws63-audio/trial/result.json').exists())
                    if cleanup_failed:raise OSError('modeled cleanup failure')
                    remove(target)
                with patch.object(test_host, 'ROOT', root), patch.object(test_host, 'repository_state', return_value={}), \
                        patch.object(test_host.tempfile, 'mkdtemp', return_value=str(owned)) as allocate, \
                        patch.object(test_host.subprocess, 'run', side_effect=run), patch.object(sys, 'argv', args), \
                        patch.object(test_host.shutil, 'rmtree', side_effect=cleanup):
                    self.assertEqual(test_host.main(), int(failed or cleanup_failed))
                out = root/'artifacts/ws63-audio/trial'
                result = json.loads((out/'result.json').read_text())
                self.assertEqual(result['pass'], not failed)
                self.assertTrue((out/'source/CMakeLists.txt').exists())
                self.assertTrue((out/'tests.xml').exists())
                self.assertEqual((root/'unrelated/evidence').read_text(), 'keep')
                if temporary:
                    allocate.assert_called_once_with(prefix='ws63-audio-host-', dir='/tmp')
                    self.assertEqual(result['build_retained'], failed or cleanup_failed)
                    self.assertEqual(owned.exists(), failed or cleanup_failed)
                    self.assertEqual('cleanup_error' in result, cleanup_failed)
                    self.assertEqual(commands[0][4], str(owned))
                else:
                    allocate.assert_not_called()
                    self.assertNotIn('temporary_build', result)
                    self.assertTrue(owned.exists())
                    self.assertEqual(commands[0][4], str(out/'build'))


if __name__ == '__main__':
    unittest.main()
