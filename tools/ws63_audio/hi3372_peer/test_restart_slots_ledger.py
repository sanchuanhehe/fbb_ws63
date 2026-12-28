"""Small input boundaries for retained-member post-processing, independent of real flash."""
from copy import deepcopy
import unittest

import restart_slots_ledger as l
from test_retained_schedule import inputs


def window(i, base):
    return dict(rx=dict(received=2), map=dict(
        sequence_base=base, t_indices=[0,8], t_seq_by_ramp=[(0,base),(8,base+8)],
        row=dict(generation=i+1,rx=2,changes=0,outside=0,dup=0,reorder=0,fault=0)))


def receive(windows, prefix=('clean_nonzero',)):
    return l.receive_axis(prefix, dict(descriptors=690,total=dict(clean_nonzero=4)),
                          lambda lo,hi:dict(first=lo,end_exclusive=hi), windows)


class Ledger(unittest.TestCase):
    def test_missing_suffix_is_not_observed(self):
        windows = [window(0,0),window(1,360)]
        self.assertEqual([x['first'] for x in receive(windows)], [0,360])
        a = [False]*41 + [True] + [None]*40 + [True,None]
        self.assertEqual(l.boot._lag(a,41,41),dict(pairs=1,eligible=1,hits=1,hit_rate=1.0))
        self.assertEqual(l.boot._lag(a[:82],41,41)['pairs'],0)
        with self.assertRaises(ValueError):
            receive(windows, ['clean_zero'])

    def test_crossed_index_and_generation(self):
        for base in (-1,299,391):
            with self.assertRaises(ValueError):
                receive([window(0,0),window(1,base)])
        for key in ('changes','outside','dup','reorder','fault','generation','rx'):
            w = window(1,360)
            w['map']['row'][key] = 1
            with self.assertRaises(ValueError):
                receive([window(0,0),w])
        for pts in ([(0,0),(8,8)],[(0,360),(8,367)],[(0,360),(0,360)]):
            w = window(1,360)
            w['map']['t_seq_by_ramp'] = pts
            with self.assertRaises(ValueError):
                receive([window(0,0),w])

    def test_same_and_cross_are_orthogonal_to_delivery(self):
        r = dict(event=8,retire_delta=0,g_dli=None,g_consumed=False,head='self',t_rx_prefix=None)
        out = l.classify([r,r|dict(event=9,g_dli=9,g_consumed=True,retire_delta=1)])
        self.assertEqual(out['same']['absent'],[8])
        self.assertEqual(out['cross']['received'],1)
        self.assertEqual(out['cross']['unknown_rx'],1)
        for change in (dict(retire_delta=-1),dict(g_dli=9),dict(g_consumed=True)):
            with self.assertRaises(ValueError):
                l.classify([r|change])

    def test_bad_first_queue_point_preserved(self):
        j = inputs()
        q,b = j['restart_queue'],j['association']['binding']
        q['windows'][0]['issue'] = 'invalid first interval'
        old = deepcopy(q)
        a,c = l.queue_windows(q,b)
        self.assertEqual(old,q)
        self.assertEqual(a['original'],'invalid first interval')
        self.assertIsNone(a['projection'])
        self.assertTrue(c['projection']['target9_past_by_first_read'])
        with self.assertRaises(ValueError):
            l.queue_windows(q,b|dict(g_generation=b['g_generation']+1))
        q['windows'][0]['source_end'] = q['windows'][1]['source_begin']
        with self.assertRaises(ValueError):
            l.queue_windows(q,b)

    def test_credit_is_not_delivery(self):
        src = dict(accepted=300,generated=300,rejected=0,source_elapsed_us=3000001,actual_source_span_us=2990500)
        dst = dict(received=297,bad_rx=0,valid_consumed=295,zero=2,bad_consume=0,cancel_after=2)
        out = l.direction(src,dst,fangge_tx=True)
        self.assertEqual((out['missing'],out['consumed'],out['cancel'],out['zero']),(3,295,2,2))
        with self.assertRaises(ValueError):
            l.direction(src|dict(accepted=299),dst,fangge_tx=True)


if __name__ == '__main__':
    unittest.main()
