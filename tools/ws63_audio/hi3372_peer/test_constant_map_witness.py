"""No UART or radio. All candidate and holdout predicates stay in the frozen selector."""
import copy
import unittest
import constant_map_witness as w


class ScheduleIdentity(unittest.TestCase):
    def setUp(self):
        self.timeline=[{'event':0,'revision':1}]
        self.table=[dict(event=e,revision=1,t_rf=e,seed=80,
                         g_rf={'follow_and':e,'hold_and':e,'follow_merge':e+2,'hold_merge':e+2})
                    for e in range(6)]
        self.solutions=[dict(policy=p+'_and',assignment=[dict(event=i,role='T',mhz=2402+i,scan=i*160000)])
                        for p in w.POLICIES for i in [2]]

    def test_catalogs(self):
        a,b=w.projections(self.table,self.timeline)
        self.assertEqual(len(a),len(self.table))
        for i in range(len(a)):
            self.assertEqual(a[i]['t_rf'],b[i]['t_rf'])
            self.assertEqual(list(a[i]['g_rf']),['follow_and','follow_merge'])
            self.assertEqual(list(b[i]['g_rf']),['hold_and','hold_merge'])
        self.assertEqual(w.same_slot(self.solutions),self.solutions[0]['assignment'])

    def test_uncaptured_difference(self):
        for shape in w.SHAPES:
            table=copy.deepcopy(self.table)
            table[-1]['g_rf']['hold_'+shape]+=1
            with self.assertRaises(ValueError):
                w.projections(table,self.timeline)

    def test_no_merge_across_revisions(self):
        with self.assertRaises(ValueError):
            w.projections(self.table,self.timeline+[{'event':4,'revision':2}])
        self.table[2]['revision']=2
        with self.assertRaises(ValueError):
            w.projections(self.table,self.timeline)

    def test_reject_missing_event_or_new_alternative(self):
        with self.assertRaises(ValueError):
            w.projections(self.table[1:],self.timeline)
        self.table[-1]['g_rf']['different']=2
        with self.assertRaises(ValueError):
            w.projections(self.table,self.timeline)

    def test_no_label_vote_or_partial_assignment(self):
        for solutions in [self.solutions[0:1],self.solutions+self.solutions[:1],self.solutions[:1]*2]:
            with self.assertRaises(ValueError):
                w.same_slot(solutions)
        for k,v in [('event',4),('mhz',2406),('role','G'),('scan',320001)]:
            solutions=copy.deepcopy(self.solutions)
            solutions[-1]['assignment'][0][k]=v
            with self.assertRaises(ValueError):
                w.same_slot(solutions)

    def test_cross_shape_is_never_a_pair(self):
        self.solutions[-1]['policy']='hold_merge'
        with self.assertRaises(ValueError):
            w.same_slot(self.solutions)
