"""Build policy only. The invalid output name stops before creating an SDK directory."""
from pathlib import Path
import subprocess
import sys
import unittest


class PcmOwnerCalls(unittest.TestCase):
    edges = {'in': ('rx', 'receive_identity'), 'out': ('receive_identity', 'clock')}
    asm = ('00000100 <rx>:\n 100: 000000ef jal ra,200 <receive_identity.isra.1>\n'
           '00000200 <receive_identity.isra.1>:\n 200: 0000006f j 300 <clock>\n'
           '00000300 <clock>:\n 300: 8082 ret\n')
    nm = ('00000100 00000004 t rx\n00000200 00000004 t receive_identity.isra.1\n'
          '00000300 00000002 T clock\n')

    def witness(self, asm=None, nm=None):
        from build_audio import pcm_owner_calls
        need, seen = pcm_owner_calls(asm or self.asm, nm or self.nm, self.edges)
        self.assertEqual(need, self.edges)
        return seen

    def test_bound_caller_and_tail_to_the_same_owner(self):
        for suffix in ('', '.isra.1', '.constprop.13', '.isra.1.constprop.2'):
            with self.subTest(suffix=suffix):
                seen = self.witness(self.asm.replace('.isra.1', suffix), self.nm.replace('.isra.1', suffix))
                self.assertEqual((seen['in']['target'], seen['out']['site']), (512, 512))

    def test_missing_wrong_or_duplicate_symbol(self):
        for nm in (self.nm.replace('00000200', '00000400'), self.nm.replace(' t receive', ' b receive'),
                   self.nm + '00000400 00000002 t receive_identity.isra.2\n',
                   self.nm.replace('00000004 t receive', '00000000 t receive')):
            self.assertFalse(self.witness(nm=nm))
        self.assertFalse(self.witness(self.asm.replace('isra', 'suffix'), self.nm.replace('isra', 'suffix')))

    def test_only_real_calls_inside_the_sized_function(self):
        for bad in ('200: 0000006f beq a0,zero,300', '204: 0000006f j 300',
                    '200: 0000006f j 302', '200: 0000006f lw a1,300'):
            self.assertEqual(set(self.witness(self.asm.replace('200: 0000006f j 300', bad))), {'in'})
        self.assertNotIn('out', self.witness(self.asm.split('00000300 <clock>')[0]))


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
                self.assertIn('new directory name required',self.parse(node,extra=['--pcm-gfsk2m-ac1']))

    def test_paired_ac1_excludes_other_security_paths(self):
        for arg in ('--vendor-ac1','--vendor-parent-iv','--vendor-ccm-selector',
                    '--query-native-auth','--pcm-restart','--pcm-psk4m'):
            with self.subTest(arg=arg):
                self.assertIn('--pcm-gfsk2m requires',self.parse('2',extra=['--pcm-gfsk2m-ac1',arg]))
        result=subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('build_audio.py')),
                               '.','--pcm-gfsk2m-ac1'],text=True,capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertIn('--pcm-gfsk2m-ac1 requires --pcm-gfsk2m',result.stderr.splitlines()[-1])

    def test_stop_pair_is_only_available_to_the_ac1_responder(self):
        flag='--pcm-gfsk2m-stop-journal'
        args=['--pcm-gfsk2m-ac1', flag]
        self.assertIn('new directory name required',self.parse('2',extra=args))
        self.assertIn(flag+' requires',self.parse('1',extra=args))
        self.assertIn(flag+' requires',self.parse('2',extra=[flag]))
        self.assertIn('--pcm-gfsk2m requires',self.parse('2',extra=args+['--pcm-baseline-journal']))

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
