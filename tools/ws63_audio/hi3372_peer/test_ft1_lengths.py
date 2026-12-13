"""Length-domain checks, independent of a live E310 or board session."""
import copy
import json
import unittest
from unittest.mock import patch
import ft1_lengths as f


class Ft1Checks(unittest.TestCase):
    def test_c_budgets_and_minimum_linked_extent(self):
        cases = f.budgets(324)
        self.assertEqual([r['a3_octets'] for r in cases], [320,324,325,329,327,331])
        self.assertEqual([r['gfsk_2mhz_us'] for r in cases], [1338,1354,1358,1374,1366,1382])
        self.assertEqual([r['available_for_one_sdu'] for r in cases], [324,320,319,315,317,313])
        self.assertFalse(any(r['fits_320_in_observed'] for r in cases if r['linked_periodic']))
        self.assertTrue(f.budgets(329)[3]['fits_320_in_observed'])
        with self.assertRaises(ValueError):
            f.budget_rows('0 4 2 323 325 329 1374',324)

    def test_non_public_inputs_are_rejected_before_using_cipher(self):
        with self.assertRaisesRegex(ValueError,'public SLE'):
            f.examples(b'not the reference')
        with self.assertRaisesRegex(ValueError,'unexpected input'):
            f.pinned(f.HERE, f.REPORT)

    @unittest.skipUnless((f.ARTIFACTS/f.RADIO/'ft1-review.json').exists(),'requires sealed TX_WIRE')
    def test_crc_population_and_raw_fields(self):
        report = json.loads(f.pinned(f.ARTIFACTS/f.RADIO/'ft1-review.json',f.REPORT))
        self.assertEqual(f.observed_a3(report)['ft1_a3_octets'],324)
        row = next(x for x in report['packets'] if x['status']=='crc24')
        h = row['header28']
        for i in range(29):
            with self.subTest(bit=i), patch.dict(row,header28=h^(1<<i)), self.assertRaises(ValueError):
                f.observed_a3(report)
        for val,flag in ((1,'kind'), (4,'empty'), (32768,'reserved')):
            with patch.dict(row,header28=h|val,**{flag:1}), self.assertRaises(ValueError):
                f.observed_a3(report)
        with patch.dict(row,crc24=dict(installed=False,b0=True)), self.assertRaises(ValueError):
            f.observed_a3(report)
        with patch.dict(report,rf_to_pcm_joins=1), self.assertRaises(ValueError):
            f.observed_a3(report)

    @unittest.skipUnless((f.ARTIFACTS/f.LEAD/'tx-selection.json').exists(),'requires sealed RX_LEAD')
    def test_independent_dli_descriptor_boundaries(self):
        folder = f.ARTIFACTS/f.LEAD
        raw = f.pinned(folder/'observed-3372/first-tx-icb.bin', f.HOST)
        media = json.loads(f.pinned(folder/'tx-selection.json', f.MEDIA))
        lead = json.loads(f.pinned(f.ARTIFACTS/'hi3372-rx-lead-analysis-20261213/lead.json',f.RECEIPT))
        result = f.endpoints(raw,media,lead)
        self.assertIsNone(result['g_host']['final_txpd'])
        self.assertIsNone(result['matched_radio_packet'])
        self.assertEqual(result['t_rx']['admitted'],0)
        for i in (68,69,71,73,75,77,396):
            altered = bytearray(raw)
            altered[i] ^= 1
            with self.subTest(i=i), self.assertRaises(ValueError):
                f.endpoints(altered,media,lead)
        for field in ('p0','prog4','prog24'):
            bad = copy.deepcopy(media)
            bad['tx_selection']['samples'][1]['descriptor'][field] += 4
            with self.subTest(field=field), self.assertRaises(ValueError):
                f.endpoints(raw,bad,lead)
        bad = copy.deepcopy(media)
        bad['ws63']['RXPD_ERROR'][1]['word'] ^= 32
        with self.assertRaises(ValueError):
            f.endpoints(raw,bad,lead)
        with patch.dict(media['ws63']['RX_NATIVE'][0],queued=1), self.assertRaises(ValueError):
            f.endpoints(raw,media,lead)
