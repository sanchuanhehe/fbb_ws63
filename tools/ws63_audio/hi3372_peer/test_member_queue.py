"""Synthetic G metadata. This fixture has no payload, RF or device access."""
import unittest

import member_history as h
import member_queue as q
import test_member_history as fixture


class QueueTest(unittest.TestCase):
    def setUp(self):
        f = fixture.HistoryTest()
        f.setUp()
        self.b,self.g,self.lead,self.fg = f.b,f.g,f.lead,f.fg
        self.lead.update(complete=True)
        self.g['points'].append(dict(valid=True,accepted=1,header=0,begin_us=400480))
        seq = list(range(17))
        self.fg.update(accepted=17,tx_indices=seq,source_begin=self.lead['due'])
        owner = dict(generation=1,conn=1,set=8,member=0xa2,slot=0)
        self.first = dict(owner,observed_us=400450,complete_vector=True,psn_matches_ramp=True,
            psn=0,ramp_index=0,pb=0,ts=0,length=329,dli_extent=324,sdu_field=320,returned=1,
            truncated=False,transport_return=0,irq=0,unowned=0,foreign=0,short_id=0)
        self.a4 = dict(owner,group_handle=0,checks=dict(bound=True,clean=True,sdk_nonempty=True,
            entered_matches_sdk=True,all_returned_ok=True,event9_consistent=False),seen=17,
            entered_count=17,returned_count=17,entered=seq,returned_ok=seq,late=[],returned_error=[],
            not_returned=[],first_error_rc=0,complete=False)
        self.d = dict(owner,group_handle=0,comparable=True,host_calls=17,hci_calls=17,missed=0,
            returned_without_a4=[],irq=0,overflow=0,conflict=0,malformed=0,foreign=0,duplicates=0,
            host=seq,hci=seq,returned=seq,first_psn=123)
        self.old = f.raw(*(f.read(10+i*8) for i in range(q.LIMIT)))
        self.pairs = []
        for i in range(q.LIMIT):
            count = max(0,1+(i-5)*8)
            h.POINT.pack_into(self.old,8+i*h.STRIDE,1000+80000*i,1200+80000*i,count,1)
            a = dict.fromkeys(q.NAMES,0)
            a.update(stage=1)
            if count:
                a.update(heads=count-1,depth=int(i==5),stage=3,group_seen=1,member_seen=1,bn=1,
                         within=1,base=54,offset=2,psn=0,target=52+count-1)
            self.pairs.append([a,a.copy()])

    def raw(self):
        return self.old+q.HEADER.pack(b'MQ01',1)+b''.join(
            q.READ.pack(*(d[k] for k in q.NAMES)) for pair in self.pairs for d in pair)

    def change(self,i,**kw):
        for r in self.pairs[i]:
            r.update(kw)

    def replay(self,raw=None,version=1):
        return q.member_queue(self.raw() if raw is None else raw,self.b,self.g,self.lead,self.fg,
                              self.first,self.a4,self.d,version=version)

    def test_head_limit_without_crossed_queue_point(self):
        self.pairs[5][0]['heads']=1  # neither side of this invalid read can be used
        selectors=[]
        for i in (0,1):
            sample=dict(event=50+i,heads=i)
            selectors.append(dict(slot=5+i,valid=True,begin_us=401000+10000*i,end_us=401300+10000*i,
                                  first=sample,last=sample.copy(),accepted=1+i))
        hist,mq=self.replay()
        self.assertTrue(mq['points'][5]['issue'])
        bound=q.first_head_limit(hist,mq,selectors)
        self.assertTrue(bound['interval_issue'])
        self.assertEqual((bound['first_if_serial'],bound['remaining_starts']),(50,7))
        self.assertIsNone(bound['actual_txpd'])
        self.assertIsNone(bound['actual_transmission'])
        for altered in (dict(selectors[1],valid=False),dict(selectors[1],last=dict(event=51,heads=2)),
                        dict(selectors[1],end_us=482000)):
            with self.assertRaises(ValueError):
                q.first_head_limit(hist,mq,[selectors[0],altered])
        self.change(6,heads=7)
        self.assertIsNone(q.first_head_limit(*self.replay(),selectors)['first_if_serial'])
        self.change(6,heads=9)
        with self.assertRaises(ValueError):
            q.first_head_limit(*self.replay(),selectors)

    def test_head_counter_assumption_is_necessary(self):
        # Both explain a read before the traversal in event 52, a read with one
        # increment in 53, and nine by the end of 60. The second needs two in 54.
        for events in (list(range(52,61)),[53,54,54,*range(55,61)]):
            self.assertEqual(sum(t<52 for t in events),0)
            # A task read in 53 can be either before or after the increment.
            self.assertLessEqual(sum(t<53 for t in events),1)
            self.assertGreaterEqual(sum(t<=53 for t in events),1)
            self.assertEqual(sum(t<61 for t in events),9)
            self.assertEqual(len(set(events))==len(events),events[0]==52)

    def test_legacy_separate_and_strict(self):
        old,absent = self.replay(self.old,0)
        self.assertIsNone(absent)
        self.assertEqual(self.replay()[0],old)
        self.assertEqual(len(self.raw()),7792)
        with self.assertRaises(ValueError):
            h.member_history(self.raw(),self.b,self.g,self.lead,self.fg)
        for raw,ver in ((self.old,1),(self.raw(),0),(self.raw(),True),(self.raw(),2),
                        (self.raw()+b'x',1),(self.raw()[:-1],1)):
            with self.assertRaises(ValueError):
                self.replay(raw,ver)
        for off in (0,q.PREFIX,q.PREFIX+4):
            raw = self.raw()
            raw[off] ^= 3
            with self.assertRaises(ValueError):
                self.replay(raw)
        self.old = self.old[:8+7*h.STRIDE].ljust(q.PREFIX,b'\0')
        self.old[4] = 7
        with self.assertRaises(ValueError):
            self.replay()

    def test_observed_head_is_not_selection(self):
        history,out = self.replay()
        self.assertFalse(self.a4['complete'])
        self.assertTrue(out['host_prefix'])
        self.assertEqual(out['first_target_candidate'],52)
        self.assertIsNone(out['txpd_sn'])
        self.assertIsNone(out['txpd_deadline'])
        pts = out['points']
        self.assertIsNone(pts[0]['nonempty_head_delta'])
        self.assertEqual(pts[5]['nonempty_head_delta'],0)
        self.assertEqual(pts[5]['first']['depth'],1)
        self.assertEqual(pts[6]['nonempty_head_delta'],8)
        self.assertEqual(pts[6]['first']['depth'],0)
        self.assertEqual(history['used'],8)

    def test_never_bridge_failure(self):
        for why in ('split','owner','event','duration','wrap','excess','window'):
            with self.subTest(why=why):
                self.setUp()
                off = h.HEADER.size+5*h.STRIDE
                if why=='split':
                    self.pairs[5][1]['depth'] += 1
                elif why=='owner':
                    self.old[off+20]=0
                elif why=='event':
                    self.old[off+h.POINT.size+h.READ.size] ^= 1
                elif why=='duration':
                    h.POINT.pack_into(self.old,off,401000,403000,1,1)
                elif why=='wrap':
                    self.change(4,heads=1)
                elif why=='excess':
                    self.change(5,heads=9)
                else:
                    for pos in (0,1):
                        self.old[off+h.POINT.size+pos*h.READ.size+12] ^= 1
                _,o=self.replay()
                self.assertIsNone(o['first_target_candidate'])
                self.assertIsNone(o['points'][5]['nonempty_head_delta'])
                if why not in ('wrap','excess'):
                    self.assertIsNone(o['points'][6]['nonempty_head_delta'])

    def test_no_unverified_target(self):
        for kw in (dict(base=1),dict(offset=1),dict(psn=1),dict(target=53),dict(stage=1),
                   dict(group_seen=2),dict(member_seen=0),dict(bn=2),dict(within=0)):
            with self.subTest(kw=kw):
                self.setUp()
                self.change(5,**kw)
                self.assertIsNone(self.replay()[1]['first_target_candidate'])
        self.setUp()
        self.change(5,bn=2,stage=2,base=0,offset=0,target=0)
        self.assertIsNone(self.replay()[1]['first_target_candidate'])
        self.assertEqual(self.replay()[1]['points'][5]['nonempty_head_delta'],0)
        self.setUp()
        self.change(6,target=52)
        self.assertIsNone(self.replay()[1]['first_target_candidate'])

    def test_no_unbound_host(self):
        for which,kw in (('d',dict(hci=[])),('d',dict(generation=2)),('a4',dict(member=0xa3)),
                         ('first',dict(psn=1)),('first',dict(pb=2)),('first',dict(transport_return=1))):
            with self.subTest(which=which,kw=kw):
                self.setUp()
                getattr(self,which).update(kw)
                _,o=self.replay()
                self.assertFalse(o['host_prefix'])
                self.assertIsNone(o['first_target_candidate'])
                self.assertEqual(o['points'][6]['nonempty_head_delta'],8)
        self.b['member_slot']=1
        with self.assertRaises(ValueError):
            self.replay()
