"""FT1 attribution. Public synthetic vectors only, no instruments or production captures."""
import unittest
from unittest.mock import patch

import coupler_ft1_cdc as c
from coupler_ft1_identity import packet_matrix
from test_coupler_ft1 import frame


class Attribution(unittest.TestCase):
    def setUp(self):
        self.ident = dict(pid=0x599fd9, sync=c.ft.encode(0x599fd9,0), anchor=(1<<30)-80,
                          crc_inputs={'installed':0x123456,'b0':0x345678})
        self.meta = dict(samples=c.ft.SCANS, sample_loss='unknown')
        self.table = []
        for i in range(4):
            tick = (self.ident['anchor'] + i*80) % (1<<30)
            self.table.append(dict(event=i, g_tick=tick, seed=64 | (tick & 63), t_rf=42,
                                   revision=1, g_rf={'a':42}, descriptor={'kind':'test'}))

    def make(self,i,*,t=False,ch=1,rails=0,initial='installed',body=bytes(324),skew=0):
        crc = self.ident['crc_inputs']
        bits = frame(self.ident['sync'],self.table[i]['seed'],body,crc[initial])
        r = c.ft.decode(bits,self.ident['sync'],crc)
        return dict(r, start=1024+160000*i+26000*int(t)+skew, centre_mhz=2444,
                    channel=ch, rail_words=rails, sync_errors=0, preamble_errors=0,
                    inspected_scans=r.get('frame_scans',736))

    def summary(self, rows):
        with patch.object(c.ft,'first_pd',return_value=[dict(programmed=1,ticket=16)]):
            return c.summarize(rows,self.table,None)

    def matrix(self, rows):
        return packet_matrix(self.summary(rows), self.table, self.ident, self.meta)

    def test_both_views_one_packet_no_hardware_join(self):
        obj = self.matrix([self.make(0),self.make(1,t=True,rails=19200),
                           self.make(1,t=True,ch=2),self.make(2),self.make(3,t=True)])
        self.assertEqual((obj['fitted_packets'],obj['held_out_matches']),(4,4))
        row = obj['packets'][1]
        self.assertEqual([x['rail_words'] for x in row['views']],[19200,0])
        self.assertEqual(row['ordered_direct'],[(1,'G',2444),(1,'T',2444)])
        self.assertEqual((row['a3']['tx'],row['a3']['rx']),(27,9))
        self.assertEqual(row['conditional']['model_role'],'T')
        self.assertEqual(row['conditional']['t_programmed_tickets_same_event'],[16])
        self.assertIsNone(row['conditional']['t_receive_class_same_event'])
        self.assertFalse(row['mic_verified'])
        for key in ('actual_sender','actual_group','actual_mhz','did','media_identity','pd_identity'):
            self.assertIsNone(row[key])
        self.assertEqual(obj['unique_hardware_joins'],0)

    def test_empty_and_alternate_crc_do_not_anchor(self):
        obj = self.matrix([self.make(0,body=b''),self.make(1,initial='b0'),self.make(2)])
        self.assertEqual(obj['view_status'],dict(empty_control=1,crc24=2))
        p, = obj['packets']
        self.assertIsNone(p['conditional'])
        self.assertIsNone(p['held_out_match'])
        self.assertEqual(len(p['ordered_direct']),2)

    def test_folded_ambiguity_vetoes_unique_direct(self):
        for e in self.table:
            e['g_rf']['alias'] = 26
        rows = [self.make(0),self.make(1,t=True),self.make(2)]
        s = self.summary(rows)
        self.assertEqual((len(s['direct_fits']),len(s['modulo16_fits'])),(1,2))
        p = self.matrix(rows)['packets'][0]
        self.assertIn((0,'G',2428),p['ordered_folded'])
        self.assertNotIn((0,'G',2428),p['ordered_direct'])
        self.assertIsNone(p['conditional'])

    def test_holdout_does_not_promote_a_fit_that_needs_its_target(self):
        for e in self.table:
            e['g_rf']['other'] = 40 if e['event']==0 else 42
        obj = self.matrix([self.make(0),self.make(1,t=True),self.make(2),self.make(3,t=True)])
        self.assertEqual(obj['fitted_packets'],4)
        self.assertIs(obj['packets'][0]['held_out_match'],False)
        self.assertEqual(obj['held_out_matches'],3)

    def test_two_remaining_same_role_packets_can_shift_a_whole_slot(self):
        obj = self.matrix([self.make(0),self.make(1,t=True),self.make(2)])
        self.assertEqual(obj['fitted_packets'],3)
        self.assertEqual([r['held_out_match'] for r in obj['packets']],[True,False,True])

    def test_empty_controls_only_project_and_never_vote(self):
        rows = [self.make(0),self.make(1,t=True),self.make(2)]
        before = self.matrix(rows)
        obj = self.matrix(rows+[self.make(1,body=b''), self.make(3,body=b'',skew=2500)])
        self.assertEqual(obj['packets'], before['packets'])
        good, bad = obj['control_only']
        self.assertEqual(good['model_only'], (1,'G',2444))
        self.assertEqual(good['conditional_opposite']['t_minus_g_us'],1625)
        self.assertIsNone(good['conditional_opposite']['g_rx_enabled'])
        self.assertIsNone(bad['model_only'])

    def test_timing_gate_remains_125_us_and_no_partial_recovery(self):
        rows = [self.make(0),self.make(1,t=True),self.make(2,skew=2001)]
        obj = self.matrix(rows)
        self.assertEqual((obj['held_out_matches'],obj['fitted_packets']),(0,0))
        self.assertTrue(all(p['conditional'] is None for p in obj['packets']))

    def test_identity_and_scan_disagreement_rejected(self):
        s = self.summary([self.make(0),self.make(1,t=True),self.make(2)])
        for change in (dict(sync=1),dict(anchor=80)):
            with self.assertRaises(ValueError):
                packet_matrix(s,self.table,dict(self.ident,**change),self.meta)
        s['observations'][0]['opaque_sha256'] = 'f'*64
        with self.assertRaises(ValueError):
            packet_matrix(s,self.table,self.ident,self.meta)

    def test_default_review_and_seal(self):
        with patch.object(c,'evidence',side_effect=ValueError('not frozen')), self.assertRaises(ValueError):
            c.review(None,1,packet_evidence=True)
        with patch.object(c,'evidence',return_value=(self.meta,self.ident,{},None,None)), \
                patch.object(c.ft,'dual_scan',return_value=[]), patch.object(c.ft,'predict',return_value=self.table), \
                patch.object(c.ft,'first_pd',return_value=[]):
            expected = c.review(None,1)
            extra = c.review(None,1,packet_evidence=True)
            self.assertEqual(extra.pop('packet_matrix')['packets'],[])
            self.assertEqual(expected,extra)


if __name__=='__main__':
    unittest.main()
