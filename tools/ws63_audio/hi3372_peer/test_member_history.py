"""Synthetic status list and guard fixtures. No RF or payload inputs."""
import struct
import unittest

import member_history as h
from syncword_reference import encode


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.b = dict(g_generation=1,g_connection=1,g_local_group=0,g_handle=0xa2,external_set=8,
                      label=0,member_slot=0,pid='55b024',instant=(1<<30)-1000)
        self.g = dict(points=[dict(point=0,valid=True,begin_us=200,end_us=300,accepted=0,
                                   child_sync=encode(int(self.b['pid'],16),0))])
        self.lead = dict(generation=1,conn=1,member=0xa2,begin=150,due=400150)
        self.fg = dict(generation=1,conn=1,member=0xa2,accepted=88,source_end=1282150)

    def read(self, event, cursor=0, other=0, clean=10, nonempty=0, bit5=0, slots=(), **kw):
        d = dict.fromkeys(h.NAMES,0)
        d.update(event=event,cursor=cursor,other=other,clean=clean,bit0=event-other-clean,
                 bit5=bit5,clean_nonempty=nonempty,starts=event,code9=event,last_nonzero=320 if nonempty else 0,
                 scheduled=(self.b['instant']+event*80)&h.MASK,window=3)
        d.update(kw)
        return h.READ.pack(*d.values(),*slots,*([0]*(16-len(slots))))

    def raw(self, *readings):
        out=bytearray(h.HEADER.pack(1,len(readings)))
        for i,pair in enumerate(readings):
            a,b=(pair,pair) if isinstance(pair,bytes) else pair
            out.extend(h.POINT.pack(1000+80000*i,1200+80000*i,0,1)+a+b)
        return out.ljust(7400,b'\0')

    def replay(self,raw):
        return h.member_history(raw,self.b,self.g,self.lead,self.fg)

    def test_append_phases_do_not_upgrade_a_start_gap(self):
        left = self.read(27, cursor=10, other=10, clean=13, slots=[16]*10, starts=28)
        right = self.read(36, cursor=3, other=19, clean=13, slots=[16]*13+[8,16,16])
        report = self.replay(self.raw(left, right))
        a, b = report['points']
        before = repr(report)
        choices = h.possible_appends(a, b)
        self.assertEqual([v['in_flight'] for v in choices], [[0,0], [1,1]])
        self.assertEqual([v['branch'].index(8)+1 for v in choices], [4,5])
        self.assertEqual([v['branch'].count(16) for v in choices], [8,8])
        self.assertFalse(report['interval_coverage'])
        self.assertEqual(b['mask_issue'], 'event accounting gap')
        self.assertEqual(before, repr(report))
        for bad in (dict(b, point=2), dict(b, statistics_valid=False), dict(b, delta_issue='gap'),
                    dict(b, delta=dict(b['delta'], other=8))):
            with self.assertRaises(ValueError):
                h.possible_appends(a, bad)

    def test_changes_outside_possible_slots_or_across_reset(self):
        left = self.read(27, cursor=10, other=10, clean=13, slots=[16]*10, starts=28)
        for right in (self.read(36, cursor=3, other=19, clean=13, slots=[16]*6+[8]+[16]*9),
                      self.read(36, cursor=2, other=18, clean=14, slots=[16]*16),
                      self.read(36, cursor=3, other=19, clean=13, slots=[16]*13+[1,16,16])):
            with self.assertRaises(ValueError):
                h.possible_appends(*self.replay(self.raw(left, right))['points'])

    def test_crossing_schedule_and_clean_subsets(self):
        a=self.read(10)
        b=self.read(18,clean=16,nonempty=4)
        r=self.replay(self.raw(a,b))
        self.assertIsNone(r['points'][0]['delta'])
        self.assertEqual(r['points'][1]['counts_delta'],dict(clean_nonempty=4,clean_empty=2,
            rejected_bit0=2,rejected_other=0,rejected_other_bit5=0))
        self.assertTrue(r['interval_coverage'])

    def test_mask_preserved(self):
        a=self.read(10)
        b=self.read(18,5,4,bit5=1,slots=[0x10,0x48,0x20,0x18])
        r=self.replay(self.raw(a,b))
        self.assertEqual(r['stored_histogram'],{'0x0010':1,'0x0048':1,'0x0020':1,'0x0018':1})
        self.assertEqual(r['branch_histogram']['0x0008'],1)
        self.assertTrue(r['interval_coverage'])

    def test_full_store_is_not_an_observation_of_the_tail(self):
        points = [self.read(10+8*i, clean=10+8*i) for i in range(h.LIMIT)]
        self.lead['due'] = 4000150
        r = self.replay(self.raw(*points))
        self.assertEqual(r['usable_intervals'], h.LIMIT-1)
        self.assertTrue(r['capacity_reached'])
        self.assertFalse(r['interval_coverage'])

    def test_mixed_reset_and_unpublished_tail(self):
        a=self.read(10)
        b=self.read(18,4,4,clean=12,slots=[0x10,0x08,0x10,0])
        r=self.replay(self.raw(a,b))
        self.assertEqual(r['stored_histogram'],{'0x0010':2,'0x0008':1})
        self.assertEqual(r['unresolved_other'],1)
        self.assertFalse(r['interval_coverage'])

    def test_ring_and_ambiguous_unchanged(self):
        a=self.read(24,14,14,slots=[16]*14)
        b=self.read(32,6,22,slots=[8]*6+[16]*8+[8]*2)
        c=self.read(40,14,30,slots=[8]*6+[16]*8+[8]*2)
        r=self.replay(self.raw(a,b,c))
        self.assertEqual(r['points'][1]['unresolved_other'],1)
        self.assertEqual(r['points'][2]['unresolved_other'],1)
        self.assertEqual(r['branch_histogram'],{'0x0008':7,'0x0010':7})

    def test_conditional_run_wrap_and_start_in_progress(self):
        self.lead['due'] = 600000
        samples = [self.read(10)]
        for i,n in enumerate((6,14,18,18,19),1):
            e = 10+8*i
            samples.append(self.read(e,n%16,n,clean=11,starts=e+i%2,
                                     slots=[16]*min(16,n) if n<=18 else [16,16,80]+[16]*13))
        r = self.replay(self.raw(*samples))
        self.assertFalse(r['interval_coverage'])
        self.assertEqual(h.anchored_run(r),dict(anchor_points=[3,4],last_point=5,stored=[16]*18+[80]))
        self.assertFalse(r['interval_coverage'])
        for bad in (self.read(50,3,19,clean=11,slots=[16]*16,bit5=1),
                    self.read(50,3,19,clean=11,slots=[8]+[16]*15),
                    self.read(50,3,19,clean=11,slots=[16,16,1]+[16]*13),
                    self.read(50,4,19,clean=11,slots=[16]*16),
                    self.read(50,3,19,clean=11,slots=[16]*16,code9=49),
                    self.read(50,3,19,clean=12,slots=[16]*16)):
            with self.assertRaises(ValueError):
                h.anchored_run(self.replay(self.raw(*samples[:-1],bad)))

    def test_cursor_modulo_without_anchor_does_not_resolve_the_run(self):
        # One append before the last clear plus an unfinished append at
        # each read is consistent with the apparent modulo agreement.
        points = [self.read(10)]
        for i in range(1,4):
            points.append(self.read(10+8*i,i,i,clean=11,slots=[16]+[80]*(i-1)))
        with self.assertRaisesRegex(ValueError,'no bit0-only'):
            h.anchored_run(self.replay(self.raw(*points)))
        points.append(self.read(42,3,3,clean=11,slots=[16,80,80]))
        points[1] = (points[1],self.read(18,1,1,clean=11,slots=[8]))
        with self.assertRaisesRegex(ValueError,'incomplete'):
            h.anchored_run(self.replay(self.raw(*points)))

    def test_unknowns_never_become_zero_counts(self):
        a=self.read(10)
        b=self.read(18,3,3,slots=[16]*3)
        for bad in (self.read(18,3,3,slots=[8]*3),self.read(18,window=4),self.read(18,scheduled=4)):
            r=self.replay(self.raw(a,(b,bad),self.read(26)))
            self.assertEqual(r['usable_intervals'],0)
            self.assertFalse(r['interval_coverage'])
            self.assertIsNone(r['points'][1]['counts'])
            self.assertIsNone(r['points'][2]['counts_delta'])
        self.assertIsNone(self.replay(self.raw(a,self.read(18,window=4)))['points'][1]['delta'])

    def test_conflicting_mask_or_gap_retains_counters(self):
        for b in (self.read(18,3,3,slots=[8]*3,bit5=2),self.read(18,3,3,slots=[1]*3),
                  self.read(18,3,3,slots=[0x40]*3),self.read(18,3,3,slots=[8]*3,starts=17),
                  self.read(18,16,3,slots=[8]*3),self.read(18,3,3,slots=[0x8010]*3)):
            r=self.replay(self.raw(self.read(10),b))
            self.assertEqual((r['unresolved_other'],r['rejected_other']),(3,3))
            self.assertFalse(r['branch_histogram'])
            self.assertFalse(r['interval_coverage'])

    def test_extent_owner_and_tail(self):
        raw=self.raw(self.read(10))
        for damaged in (raw[:-1],raw[:-1]+b'x',struct.pack('<I',2)+raw[4:],
                        struct.pack('<II',1,45)+raw[8:]):
            with self.assertRaises(ValueError):
                self.replay(damaged)
        self.g['points'][0]['valid']=False
        self.assertFalse(self.replay(raw)['points'][0]['statistics_valid'])
        self.b['external_set']=7
        with self.assertRaises(ValueError):
            self.replay(raw)

    def test_no_false_slots_across_publication_states(self):
        # Exhaust all possible cursor positions, incomplete appends at either
        # edge and all short runs with or without a single clean reset.
        for start in range(16):
            for n in range(15):
                for ahead in (0,1):
                    for pending in (0,1):
                        for clean_at in [None]+list(range(n+1)):
                            x=dict(cursor=(start+pending)%16,slots=[8]*16)
                            writes=set()
                            pos=start
                            for i in range(n+1):
                                if i==clean_at:
                                    pos=0
                                if i<n:
                                    writes.add(pos)
                                    pos=(pos+1)%16
                            y=dict(cursor=(pos+ahead)%16,slots=[8]*16)
                            d=dict(clean=int(clean_at is not None),other=n,bit5=0)
                            chosen,_=h._committed(x,y,d)
                            self.assertTrue({r['slot'] for r in chosen} <= writes)


if __name__=='__main__':
    unittest.main()
