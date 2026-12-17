"""Offline synthetic FT1 intervals. No frozen data, credentials or radio required."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import coupler_ft1_interval as it
from test_coupler_ft1 import frame, waveform


ft = it.ft


class Interval(unittest.TestCase):
    def setUp(self):
        self.ident = dict(pid=0x599fd9,sync=ft.encode(0x599fd9,0),anchor=0,
                          crc_inputs=dict(installed=0x123456,b0=0x654321))
        self.table = [dict(event=e,g_tick=80*e,seed=64+16*e,revision=1,t_rf=42,
                           g_rf={'hold':42},descriptor={'kind':'model'}) for e in range(4)]
        self.meta = dict(samples=ft.SCANS,sample_loss='unknown')
        self.enterContext(patch.object(ft,'first_pd',return_value=[]))

    def fixture(self, *, distance=1, skew=0, paired=(1,)):
        sync, crc = self.ident['sync'], self.ident['crc_inputs']
        iq = {ch:np.zeros((600000,2),dtype='<i2') for ch in (1,2)}
        for e in range(4):
            payload = bytes((i*17+e)&255 for i in range(324))
            bits = frame(sync,64+16*e,payload,crc['installed'])
            start = 160000*e+26000*(e%2)+(skew if e==1 else 0)
            for ch in ((1,2) if e in paired else (1,)):
                iq[ch][start:start+30000] = waveform(sync,bits,1024+(ch-1)*distance,0,tone=3.01)
        rows = [dict(v,channel=ch) for ch,x in iq.items() for v in ft.scan_channel(x,2444,sync,crc)]
        self.assertEqual([v['status'] for v in rows],['crc24']*(4+len(paired)))
        return it.c.summarize(rows,self.table,None), iq

    def compare(self,main,iq):
        return it.compare(main,self.table,None,self.ident,self.meta,iq)

    def test_four_exact_demodulations_and_immutable_original(self):
        main,iq = self.fixture()
        before = copy.deepcopy(main)
        result = self.compare(main,iq)
        self.assertEqual(main,before)
        self.assertEqual(len(result['original_scans']),5)
        self.assertEqual((result['original']['packets'],result['original']['direct'],result['original']['folded']),
                         (5,0,0))
        self.assertTrue(result['agreement'])
        self.assertEqual(len(result['groups']),4)
        row = result['groups'][1]
        self.assertEqual(row['source_packets'],[1,2])
        self.assertEqual([v['start'] for v in row['views']],[row['scan_lo'],row['scan_hi']])
        self.assertEqual(row['scan_hi']-row['scan_lo'],1)
        self.assertEqual((row['symbols'],row['full_word_checks']),(2708,4))
        self.assertEqual((row['span_us'],row['common_scans']),(0.0625,21663))
        self.assertIs(row['full_words_equal'],True)
        self.assertEqual(sorted(v['observation'] for g in result['groups'] for v in g['views']),list(range(5)))
        for side in ('earliest','latest'):
            self.assertEqual((row[side]['event'],row[side]['role']),(1,'T'))
            self.assertTrue(row[side]['held_out_match'])
            self.assertEqual(len(row['ordered_folded']),2)
        self.assertEqual(row['latest']['previous_delta_us']-row['earliest']['previous_delta_us'],0.0625)
        self.assertIsNone(row['actual_sender'])
        self.assertFalse(row['hardware_join'])
        self.assertEqual(result['sample_loss'],'unknown')
        self.assertNotIn(main['packets'][1]['opaque_sha256'],json.dumps(result))

    def test_same_scan_or_two_scan_offsets_do_not_enter(self):
        for d in (0,2):
            with self.assertRaisesRegex(ValueError,'one-scan pair'):
                self.compare(*self.fixture(distance=d))

    def test_adjacent_but_different_data_header_or_channel(self):
        main,iq = self.fixture()
        for altered in (dict(header28=123),dict(opaque_sha256='0'*64),dict(channel=1),
                        dict(seed=65),dict(crc24={'installed':False,'b0':True})):
            rows = copy.deepcopy(main['observations'])
            next(v for v in rows if v['channel']==2).update(altered)
            with self.assertRaises(ValueError):
                self.compare(it.c.summarize(rows,self.table,None),iq)

    def test_ambiguous_third_record_cannot_be_dropped(self):
        main,iq = self.fixture()
        extra = main['packets'][2]
        main['observations'].append(dict(channel=1,start=extra['start']+1,centre_mhz=2444,status='bad_control'))
        with self.assertRaisesRegex(ValueError,'conflicting'):
            self.compare(main,iq)

    def test_primary_digest_alone_does_not_validate_raw_adc(self):
        for index in (0,2):  # A separate packet, then the disputed pair.
            main,iq = self.fixture()
            p = main['packets'][index]
            iq[p['channel']][p['start']+2000:p['start']+2600]=0
            with self.assertRaisesRegex(ValueError,'does not reproduce'):
                self.compare(main,iq)

    def test_cross_phase_conflict_even_when_both_native_views_decode(self):
        main,iq = self.fixture()
        def mismatch(channel,row,first,identity):
            bits = original(channel,row,first,identity)
            if row['start']!=first:
                bits[-1] ^= True
            return bits
        original = it.fixed_word
        with patch.object(it,'fixed_word',side_effect=mismatch), self.assertRaisesRegex(ValueError,'full codewords'):
            self.compare(main,iq)

    def test_endpoints_at_125us_and_one_scan_later_cannot_agree(self):
        result = self.compare(*self.fixture(skew=2000))
        self.assertEqual(result['earliest']['direct'],['hold'])
        self.assertEqual(result['latest']['direct'],[])
        self.assertFalse(result['agreement'])
        self.assertEqual(result['groups'][1]['earliest']['residual_us'],125)
        self.assertIsNone(result['groups'][1]['latest']['event'])

    def test_alias_alternative_vetoes_a_unique_direct_fit(self):
        for e in self.table:
            e['g_rf']['alias'] = 26
        result = self.compare(*self.fixture())
        self.assertFalse(result['agreement'])
        for side in ('earliest','latest'):
            self.assertEqual(result[side]['direct'],['hold'])
            self.assertEqual(result[side]['folded'],['hold','alias'])
        self.assertIn((0,'G',2428),result['groups'][0]['ordered_folded'])

    def test_different_primary_report_rejected_before_accessing_window(self):
        with tempfile.TemporaryDirectory() as d:
            air = Path(d)/'air.json'
            air.write_text('{}')
            with patch.object(it.c,'evidence') as evidence, self.assertRaisesRegex(ValueError,'wrong primary'):
                it.review(Path(d),air,diagnose_agc=True)
            evidence.assert_not_called()


if __name__=='__main__':
    unittest.main()
