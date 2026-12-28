"""Read sealed PH01, no mock media or device operations."""
from copy import deepcopy
from unittest import TestCase, skipUnless
import ft2_phase_result as r


@skipUnless((r.RESULT/'input.sha256').exists(), 'requires closed PH01')
class PhaseResult(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result=r.review()
        fetch,raw,_=r.source()
        cls.samples=fetch('member-samples')
        cls.install=fetch('install-check')
        cls.raw=raw

    def test_original_failure_and_scope(self):
        x=self.result
        self.assertIsNone(x['original_media'])
        self.assertFalse(x['media_pass'])
        self.assertFalse(x['lifecycle']['t_tx_retire_track'])
        self.assertTrue(x['g_group']['controller']['retired'])
        self.assertEqual(x['g_credit']['applied'],300)
        self.assertEqual(x['t_credit']['returned'],342)
        self.assertTrue(x['g_sed']['sync64_matches_pid'])
        self.assertEqual(x['census']['totals'],{'clean_324':221,'0x8001':47,'0x8008':28,'0xa000':4})
        self.assertEqual(x['phase']['anchor_minus_nominal'],1)
        self.assertEqual(x['phase']['heads_delta'],8)
        self.assertTrue(x['phase']['points'][2]['post']['issue'])

    def test_no_invented_second_psn_or_air_denominator(self):
        x=self.result
        a,b=x['windows']
        self.assertEqual(a['t_to_g']['valid'],249)
        self.assertEqual(a['g_to_t']['zero'],78)
        self.assertEqual((b['t_to_g']['submitted'],b['t_to_g']['valid']),(42,24))
        self.assertIsNone(b['g_to_t']['missing'])
        self.assertIsNone(x['blocked']['second_psn'])
        self.assertIsNone(x['blocked']['confirmed_reason'])
        self.assertEqual(x['blocked']['record']['status'],3)

    def test_visibility_requires_stable_bracket_and_order(self):
        p=deepcopy(self.result['phase'])
        b=self.result['association']['binding']
        self.assertEqual(p['visibility']['lower_to_visible_start_us'],dict(submit=4017,a4=2350,sdk_return=89))
        for off in (160,176,208,221):
            s=bytearray(self.samples)
            s[off]^=1
            with self.assertRaises(ValueError):
                r.visibility(self.install,s,p,7371630,b['instant'])
        with self.assertRaises(ValueError):
            r.visibility(self.install,self.samples,p,p['points'][0]['submit_us'],b['instant'])

    def test_projection_is_bound_to_actual_transitions(self):
        self.assertEqual(len(r.transitions(self.raw)['changes']),3)
        for a,b in [(b'prior_result=-7',b'prior_result=0'),
                    (b'effective=52880',b'effective=49440'),
                    (b'revision=3 effective=',b'revision=2 effective=')]:
            self.assertIn(a,self.raw)
            with self.assertRaises(ValueError):
                r.transitions(self.raw.replace(a,b))
