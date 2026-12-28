"""Host-only projections from two synthetic RQ01 segments."""
from copy import deepcopy
import unittest
from test_restart_queue import fixture
import restart_queue as q
from retained_schedule import projection


def inputs(*, before=False):
    raw,joint=fixture()
    # Initial fixture counts include one unpaired RX on the second statistics epoch.
    for point in (2,3):
        for ordinal in (0,1):
            offset=q.HEADER.size+point*q.STRIDE+q.POINT.size+ordinal*(q.COUNTERS.size+q.mq.READ.size)
            counts=list(q.COUNTERS.unpack_from(raw,offset))
            counts[q.NAMES.index('clean')]-=1
            if before and point==2:
                counts[q.NAMES.index('starts')]-=1
            q.COUNTERS.pack_into(raw,offset,*counts)
    joint['restart_queue']=q.decode_restart_queue(raw,joint)
    return joint


class Project(unittest.TestCase):
    def test_same_edge(self):
        j=inputs()
        r=projection(j)
        self.assertEqual(r['original_relation'],'same_projection')
        a,b=r['windows']
        self.assertFalse(a['target9_past_by_first_read'])
        self.assertTrue(b['target9_past_by_first_read'])
        self.assertEqual((b['delta_starts'],b['delta_ends'],b['edge_delta']),(8,8,0))

    def test_edge_change_preserves_original_gap(self):
        j=inputs(before=True)
        before=deepcopy(j)
        r=projection(j)
        self.assertEqual(j,before)
        self.assertEqual(r['original_relation'],'unknown')
        b=r['windows'][1]
        self.assertEqual(b['original_issue'],'event accounting gap')
        self.assertEqual((b['delta_starts'],b['delta_ends'],b['edge_delta']),(9,8,1))
        self.assertTrue(b['target9_past_by_first_read'])
        self.assertIsNone(b['next_index0_projection'])
        self.assertIsNone(r['unseen_start_delta'])

    def test_fail_closed(self):
        j=inputs(before=True)
        for key,val in [('anchor',9),('valid',0),('counter_origin',0),('paired_ends',77),
                        ('generation',17),('accepted',2),('psn_candidate',99),('stop_epoch',0),
                        ('issue','late'),('due_us',2)]:
            bad=deepcopy(j)
            bad['restart_queue']['windows'][1]['points'][0][key]=val
            with self.subTest(key=key),self.assertRaises(ValueError):
                projection(bad)
        for key in ('starts','code9','insert_failed','clean','scheduled','window','route'):
            bad=deepcopy(j)
            p=bad['restart_queue']['windows'][1]['points'][0]
            for read in ('first_count','last_count'):
                p[read][key]+=2
            with self.subTest(key=key),self.assertRaises(ValueError):
                projection(bad)

    def test_no_reinterpretation_of_other_interval_errors(self):
        j=inputs()
        j['restart_queue']['windows'][1]['issue']='ambiguous edge, wrap or reset'
        with self.assertRaises(ValueError):
            projection(j)
