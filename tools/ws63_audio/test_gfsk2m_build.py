"""Build policy only. The invalid output name stops before creating an SDK directory."""
from pathlib import Path
import subprocess
import sys
import unittest


class SecureGfsk2mBuild(unittest.TestCase):
    def parse(self, node='1', remove=(), extra=()):
        args = ['--service-db', '--service-properties', '--service-config', '--service-channel',
                '--pcm-session', '--pcm-secure', '--parent-fresh-pair', '--pcm-layout-capture',
                '--pcm-tx-envelope', '--pcm-rx-envelope', '--startup-policy', 'ready-gate',
                '--iob-open-lead-events', '20', '--parent-timeout-ms', '5000', '--pcm-duration-ms', '1000']
        if node:
            args += ['--control-node', node]
        args = [x for x in args if x not in remove]
        result = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('build_audio.py')),
                                 '.', '--pcm-gfsk2m', *args, *extra], text=True, capture_output=True)
        self.assertEqual(result.returncode, 2, result.stderr[-400:])
        return result.stderr.splitlines()[-1]

    def test_only_the_two_frozen_nodes_reach_the_output_name_guard(self):
        for node in ('1', '2'):
            with self.subTest(node=node):
                self.assertIn('new directory name required', self.parse(node))

    def test_reject_missing_observations_or_security(self):
        for arg in ('--pcm-secure', '--parent-fresh-pair', '--pcm-session', '--pcm-layout-capture',
                    '--pcm-tx-envelope', '--pcm-rx-envelope', '--service-channel'):
            with self.subTest(arg=arg):
                self.assertIn('--pcm-gfsk2m requires', self.parse(remove=(arg,)))
        self.assertIn('--pcm-gfsk2m requires', self.parse(node=None))

    def test_reject_other_owners_and_non_matching_timing(self):
        for arg in ('--pcm-psk4m', '--pcm-1440-pool', '--pcm-tx-unaligned-probe', '--pcm-tx-prefix-marker',
                    '--pcm-restart', '--pcm-body-transport', '--query-vendor-context', '--repair-probe',
                    '--pcm-duration-ms 3000', '--iob-open-lead-events 40', '--parent-timeout-ms 2000',
                    '--startup-policy legacy-delay'):
            with self.subTest(arg=arg):
                self.assertIn('--pcm-gfsk2m requires', self.parse(extra=arg.split()))


if __name__ == '__main__':
    unittest.main()
