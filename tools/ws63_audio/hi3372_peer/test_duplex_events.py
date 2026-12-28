"""Synthetic boundary cases for the offline duplex event join. No devices or artifacts needed."""
import unittest

import duplex_events as d


class EventAxis(unittest.TestCase):
    def setUp(self):
        self.axis = [{'event':14+i, 'ticket':i+1} for i in range(300)]
        self.first = dict(handle=162, status=0, ts=0, pb=0, length=320, sequence=14)
        self.g = dict(member=162, tx_indices=list(range(300)), rx_indices=[0,299],
                      sink_indices=[0,299], rx_dli_by_ramp=[[0,14],[299,313]], callbacks=2,
                      valid=2, consumed=2, zeros=298, invalid=0, late=0, repeat=0, full=0,
                      cancelled=0, icb=dict(status0=2, delivered=2, refused=0))
        self.track = dict(first=0, cookie=1, codes='1234', legend={
            '1':dict(kind='clean_zero'), '2':dict(kind='clean_nonzero'),
            '3':dict(kind='error', signature=0x8010, raw11=324),
            '4':dict(kind='error', signature=0x8001, raw11=0)})
        self.packets = [dict(valid=True,event=i+1,length=324,signature=s,
                             rx_rejected=i==1) for i,s in enumerate([0x8000,0x8010])]

    def test_preserve_error_length_not_valid_pcm(self):
        self.assertEqual(d.descriptor_axis(self.track,self.packets),[
            ('clean_zero',0),('clean_nonzero',324),('0x8010',324),('0x8001',0)])

    def test_require_raw_match(self):
        for raw in (self.packets[1:], self.packets*2,
                    [self.packets[0],dict(self.packets[1],event=5)],
                    [self.packets[0],dict(self.packets[1],signature=0x8008)],
                    [dict(self.packets[0],length=320),self.packets[1]],
                    [dict(self.packets[0],rx_rejected=True),self.packets[1]]):
            with self.assertRaises(ValueError):
                d.descriptor_axis(self.track,raw)

    def test_reject_false_identity(self):
        for change in (dict(sink_indices=[0]), dict(rx_indices=[0,0,299]),
                       dict(callbacks=1), dict(rx_dli_by_ramp=[[0,0],[299,299]]),
                       dict(rx_dli_by_ramp=[[0,14],[299,312]]), dict(member=0)):
            with self.assertRaises(ValueError):
                d.peer_axis(self.g|change,self.first,self.axis)
        self.axis[58]['ticket'] += 1
        with self.assertRaises(ValueError):
            d.peer_axis(self.g,self.first,self.axis)

    def test_received_but_late_is_not_a_played_frame(self):
        late = self.g|dict(sink_indices=[0],consumed=1,late=1,zeros=299,peak_late_us=10000)
        self.assertRaises(ValueError,d.peer_axis,late,self.first,self.axis)
        self.assertEqual(d.peer_axis(late,self.first,self.axis,timing=True),{0:14,299:313})
        for patch in (dict(consumed=2),dict(late=0),dict(zeros=298),dict(peak_late_us=9999),
                      dict(sink_indices=[100]),dict(sink_indices=[0,0]),dict(cancelled=1)):
            self.assertRaises(ValueError,d.peer_axis,late|patch,self.first,self.axis,timing=True)

    def test_full_track_lags_with_no_wrap_or_missing_rows(self):
        rows = [dict(t_event=i,t_rx_class=x) for i,x in enumerate('aabaa')]
        self.assertEqual(d.lag_counts(rows,'a')[1],
                         dict(pairs=2,preceding=3,following=3,opportunities=4))
        self.assertEqual(d.lag_counts(rows,'a')[4]['pairs'],1)
        self.assertNotIn(5,d.lag_counts(rows,'a'))
        self.assertRaises(ValueError,d.lag_counts,rows[:2]+rows[3:],'a')

    def test_member_interval_excludes_torn_counter_and_checks_time_wrap(self):
        start = dict(event=0,scheduled=(1<<30)-80)
        end = dict(event=2,scheduled=80)
        prev = dict(statistics_valid=True,last=start)
        new = dict(point=1,statistics_valid=True,first=end,last=end,delta_issue=None,mask_issue=None,
                   delta=dict(starts=2,code9=2,code67=0,code8=0,removed=0,insert_failed=0,
                              clean=1,bit0=1,other=0,clean_nonempty=1))
        invalid = dict(point=2,delta_issue='unusable endpoint')
        rows = [dict(t_rx_class='0x8001',g_psn=None),dict(t_rx_class='0x8008',g_psn=1)]
        r = d.history_intervals([prev,new,invalid],rows,start['scheduled'],80)
        self.assertEqual(r['covered'],2)
        self.assertEqual(r['skipped'],[dict(point=2,reason='unusable endpoint')])
        self.assertTrue(r['compared'][0]['counts_agree'])
        for patch in (dict(first=end|dict(scheduled=0)),dict(statistics_valid=False),
                      dict(delta=new['delta']|dict(starts=1))):
            self.assertRaises(ValueError,d.history_intervals,[prev,new|patch],rows,start['scheduled'],80)
        rows[0]['g_psn']=0
        r = d.history_intervals([prev,new],rows,start['scheduled'],80)
        self.assertFalse(r['compared'][0]['counts_agree'])

    def test_no_ticket_or_inference_claims(self):
        seen = d.peer_axis(self.g,self.first,self.axis)
        classes = [('clean_zero',0)]*53 + [('clean_nonzero',324)]*300
        rows = d.events(classes, self.axis, seen, {53:0})
        self.assertEqual(rows[53]['t_observed_ramp'],0)
        self.assertIsNone(rows[54]['t_observed_ramp'])
        self.assertEqual(rows[54]['g_index_if_fixed_offset'],1)
        self.assertEqual(rows[14]['g_psn'],14)
        self.assertIsNone(rows[15]['g_psn'])
        self.assertEqual(rows[313]['g_psn'],313)
        self.assertIsNone(rows[314]['t_program_index'])
        self.assertEqual(d.cross_tab(rows,'t_rx_class')['clean_zero'],
                         dict(g_received=1,g_missing=38))
        with self.assertRaises(ValueError):
            d.events(classes[:-1], self.axis, seen, {53:0})

    def test_strict_record(self):
        raw = b'[AUDIOPCM] SAMPLE generation=1 seq=0 irq=0'
        self.assertEqual(len(list(d.records(raw,'SAMPLE','seq'))),1)
        for bad in (raw+b' seq=0', raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'generation=1',b'generation=0')):
            with self.assertRaises(ValueError):
                list(d.records(bad,'SAMPLE','seq'))


if __name__ == '__main__':
    unittest.main()
