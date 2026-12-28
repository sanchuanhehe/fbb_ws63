"""Historical V9 is independent of the two experimental arms."""
from copy import deepcopy
import unittest
from unittest.mock import patch
import boot_ab_report as report


class Ledger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arm=report.events.v9()

    def test_v9_distinguishes_callback_without_consumption(self):
        joint=report.join(self.arm)['all_events']
        self.assertEqual((joint['programmed'],joint['source_positions']),(300,300))
        entries=joint['t_programmed']
        self.assertEqual(sum(x['count'] for x in entries if x['g_result']=='callback_only'),1)
        self.assertEqual(sum(x['count'] for x in entries if x['g_result']=='missing'),34)
        self.assertEqual(sum(x['count'] for x in entries if x['first_vs_deadline']=='before'
                             and x['retire_groups']==1 and x['rxpd_mask']=='0x8001'),34)

    def test_wrong_t_ramp_fails_even_with_equal_missing_total(self):
        arm=deepcopy(self.arm)
        miss=arm['t_to_g']['missing']
        miss[0]=next(i for i in range(300) if i not in miss)
        with self.assertRaises(ValueError):
            report.join(arm)

    def test_test_axis_and_frontier(self):
        rows=list(report.augmented(self.arm))
        self.assertEqual([r['test'] for r in rows[40:42]],[0,1])
        target=next(r for r in rows if r['t_retire_delta']==1)
        self.assertEqual(target['t_retire_event'],target['t_event']+1)
        self.assertIsNone(rows[0]['t_index'])
        for direction in ('g','t'):
            self.assertEqual(sum(r[direction+'_inside'] for r in rows if r['test']),
                             self.arm['score']['test_only'][direction+'_inside']['events'])

    def test_missing_or_empty_data_is_not_a_clean_frame(self):
        self.assertEqual(report.tabulate([],start=41)['programmed'],0)
        row=dict(t_event=53,t_ticket=1,t_rx_class=None,t_rxpd_raw_length=None,
                 t_callback_ramp=None,g_index_if_fixed_offset=0,first_minus_deadline_ticks=None,
                 t_retire_delta=0,g_consumed=None,g_psn=None,pd10_mask=128)
        part=report.tabulate([row],start=41)
        self.assertEqual(part['t_programmed'][0]['first_vs_deadline'],'unknown')
        self.assertEqual(part['t_programmed'][0]['g_result'],'unknown')
        self.assertEqual(part['g_missing_if_fixed_offset'][0]['tag'],'unobserved')

    def test_decline_existing_output_before_replay(self):
        with patch.object(report.events,'single') as replay, self.assertRaises(ValueError):
            report.main(['--a','a','p','--b','b','q','--out',str(report.events.phase.ROOT/report.events.V9)])
        replay.assert_not_called()
