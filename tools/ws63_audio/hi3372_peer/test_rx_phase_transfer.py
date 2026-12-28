import unittest
import rx_phase_transfer as m


class Transfer(unittest.TestCase):
    def test_windows(self):
        for lo,hi in m.BANDS:
            for x,ok in ((lo-1,False),(lo,True),(hi,True),(hi+1,False)):
                self.assertEqual(m.inside(0,(-x)%102400,102400),ok)
        self.assertTrue(m.inside(243,75200,102400,m.DELAY))
        self.assertEqual((243*10000+m.DELAY)%102400,76425)
        self.assertEqual([2402+m.RF[p] for p in (7,9,13)],[2410,2412,2416])

    def test_prefix_only(self):
        a=[m.inside(e,84800,102400) for e in range(384)]
        b=a[:41]+[not x for x in a[41:]]
        left,right=(m.transfer(axis,102400) for axis in (a,b))
        self.assertEqual(left['origin_us'],right['origin_us'])
        self.assertGreater(left['ties'],1)
        self.assertNotEqual(left['test'],right['test'])
        self.assertEqual(sum(left['test'].values()),343)
        self.assertEqual(m.lag(a,256)['hits'],sum(a[:128]))

    def test_reject_incomplete(self):
        for a in ([True]*41,[False]*41+[None],[False]*41+[0]):
            with self.assertRaises(ValueError):m.transfer(a,102400)
        with self.assertRaises(ValueError):m.fit([True]*42,102400)

    def test_event_not_retirement(self):
        rows=[dict(pd=14,head=40,r8=135,r10=136,flags=255,event=0,
                   retire_event=1,retire_delta=1,ticket=1)]
        d,=m.tally(rows,set(),[14,8],[],15200)
        self.assertTrue(d['retire_matches'])
        self.assertEqual(d['predicted_mhz'],2416)
        self.assertIsNone(d['local_8001'])
        for rr,s in ((rows+rows,set()),(rows,{1}),([dict(rows[0],flags=0)],set())):
            with self.assertRaises(ValueError):m.tally(rr,s,[14,8],[],15200)

    def test_registered_is_not_a_status_bit(self):
        row=dict(pd=11,head=11,r8=7,r10=264,flags=255,event=0,retire_event=0,retire_delta=0,ticket=1)
        for present in (True,False):
            d,=m.tally([row],{0} if present else set(),[8],[False],0)
            self.assertEqual(d['g_observed'],present)

if __name__=='__main__':
    unittest.main()
