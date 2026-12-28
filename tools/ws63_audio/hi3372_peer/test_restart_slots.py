"""Synthetic RS01 receipts including rollover, 80-tick grid and first-window RQ01 fences."""
import struct
import unittest

import restart_slots as s
import test_restart_queue as queue


def fixture(base=359, *, epoch=400, edge=1, residual=0, instant=51000):
    first,anchor = 1000000,52
    second = first+(base-1)*10000+residual
    event = anchor+base-1-edge
    ends = event-epoch
    starts = ends-int(epoch!=0)+edge
    raw = struct.pack('<IHHQQ9IHH',0x31305352,1,base,second+110,second+310,7,162,event,
                      (instant+80*event)&0x3fffffff,(instant+80*epoch+12)&0x3fffffff,
                      54,2,0,351,starts,ends)
    return s.decode(raw),dict(instant=instant,generation=7,first_begin=first,
                              second_begin=second,observed=second+100,generated=second+1100)


class Binding(unittest.TestCase):
    def test_empty_or_failed_never_opens_joint(self):
        for status in (0,2,3,4,5,6):
            data = bytearray(64)
            if status:
                struct.pack_into('<IH',data,0,s.MAGIC,status)
            def fetch(key):
                self.assertEqual(key,'restart-slots')
                return data
            out = s.observe(fetch,b'')
            self.assertEqual(out['slots']['status'],status)
            self.assertFalse(out['verified'])
            self.assertIsNone(out['projection'])
            self.assertIsNone(out['joint'])
        for bad in (bytes(63),bytes(65),bytes(63)+b'x',struct.pack('<IH58x',s.MAGIC,7)):
            with self.assertRaises(ValueError):
                s.decode(bad)

    def test_reset_and_unfinished_start_counted_once(self):
        for epoch in (0,400):
            for edge in (0,1):
                rec,ctx = fixture(epoch=epoch,edge=edge,instant=(1<<30)-600)
                p = s.project(rec,**ctx)
                self.assertEqual((p['epoch'],p['start_seen'],p['paired_ends']),(epoch,edge,rec['ends']-int(epoch!=0)))
                self.assertEqual((p['anchor'],p['first_unseen_start'],p['index0_target'],p['second_psn']),
                                 (52,410,411,359))

    def test_stale_or_shifted_witness(self):
        rec,ctx = fixture()
        for key,value in (('status',6),('gen',8),('member',163),('scheduled',rec['scheduled']+1),
                          ('event',rec['event']-1),('window',rec['window']+80),('psn',1),('ends',0),
                          ('base',1),('target',350),('starts',rec['starts']+1),('starts',0),('newbase',358),
                          ('begin_us',ctx['observed']-1),('end_us',rec['begin_us']),('end_us',ctx['generated']+1)):
            with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                s.project(rec|{key:value},**ctx)
        with self.assertRaises(ValueError):
            s.project(rec,**(ctx|dict(instant=ctx['instant']+1)))

    def test_strict_clock_and_sequence_boundaries(self):
        for base,residual in ((300,-19999),(65235,19999),(359,-20000),(359,20000),(299,0),(65236,0)):
            rec,ctx = fixture(base=base,epoch=0,residual=residual)
            if base in (300,65235):
                self.assertEqual(s.project(rec,**ctx)['second_psn'],base)
            else:
                with self.assertRaises(ValueError):
                    s.project(rec,**ctx)
        rec,ctx = fixture()
        ctx['generated'] = ctx['second_begin']+12000
        for begin,duration,allowed in ((8000,1999,True),(7999,2000,False),(8001,1999,False)):
            start = ctx['second_begin']+begin
            row = rec|dict(begin_us=start,end_us=start+duration)
            if allowed:
                self.assertEqual(s.project(row,**ctx)['second_psn'],359)
            else:
                with self.assertRaises(ValueError):
                    s.project(row,**ctx)

    def test_rq01_is_a_separate_crosscheck(self):
        rec,ctx = fixture()
        projection = s.project(rec,**ctx)
        buf,joint = queue.fixture()
        tr = joint['g']['transport']
        for item in (tr['tx_handoff']['windows'][1],tr['tx_dispatch']['windows'][1],
                     joint['windows'][1]['g_to_t']['source']):
            item['psn_base']=359
        def check():
            joint['restart_queue']=s.q.decode_restart_queue(buf,joint,second_psn=359)
            return s._queue(joint,rec,projection)
        with self.assertRaises(ValueError):
            check()
        for n in (0,1):
            for offset in (0,60):
                pos = 8+(2+n)*160+offset
                # This synthetic segment's first END belongs to the old START.
                struct.pack_into('<H',buf,pos+60,2+8*n)
                struct.pack_into('<I',buf,pos+96,411+8*n)
        r = check()
        self.assertTrue(r['target_matches_projection'] and r['same_sampled_anchor'])
        self.assertEqual((r['second_first_psn'],r['second_target'],r['first_target_minus_unseen']),(0,411,1))
        rec['window']+=1
        with self.assertRaises(ValueError):
            check()
