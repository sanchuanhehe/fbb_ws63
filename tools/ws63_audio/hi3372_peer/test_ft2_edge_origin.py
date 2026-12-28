"""Synthetic RS02 fixtures from test_peer_install_check.c. No live window or device."""
import json
import struct
import unittest

from ft2_edge_origin import decode, on_axis

# Independent packed representation of restart_read. The START field is at +22.
KEYS = ('event scheduled window clean_nonempty bit0 bit5 other clean starts ends '
        'code67 removed code8 last_nonzero route insert_failed heads depth stage '
        'group_seen member_seen bn within base offset psn target').split()
FIELDS = 'event scheduled window base offset psn target starts ends'.split()
A = dict(event=410,scheduled=83240,window=82546,starts=8,ends=9,bit0=3,clean=5,
         clean_nonempty=5,stage=3,group_seen=1,member_seen=1,bn=1,within=1,
         base=54,offset=3,target=350)
B = A|dict(starts=9)
GAP = 3597215
BEGIN = 1000000+GAP


def wire(row):
    return struct.pack('<3I11H2BH6B4I',*(row.get(k,0) for k in KEYS))


def probe(x=A,y=A,why=1,z=None,t=None,last=0):
    return (struct.pack('<IBBBB',0x32305352,1+int(last!=0),why,last,0)
            + b''.join(wire(r) if r is not None else bytes(60) for r in (x,y,z,t)))


def slots(row=A,status=1,psn=360,span=1500,begin=BEGIN,gen=1,member=162):
    end = begin+span if status in (1,5,6) else 0
    return struct.pack('<IHHQQ9IHH',0x31305352,status,psn,begin,end,gen,member,
                       *(row.get(k,0) for k in FIELDS))


class Origin(unittest.TestCase):
    def test_absolute_axis(self):
        clocks=dict(instant=83240-410*80,generation=1,first_begin=1000000,second_begin=BEGIN,
                    observed=BEGIN,generated=BEGIN+1500)
        for p,s,psn in ((probe(),slots(),360),(probe(A,B,7,B,B,1),slots(B,psn=361),361)):
            v=on_axis(p,s,**clocks)
            self.assertTrue(v['absolute_deadline_checked'])
            self.assertEqual(v['projection']['index0_target'],51+psn)
            for bad in (dict(instant=clocks['instant']+1),dict(generation=2),dict(observed=BEGIN+1),
                        dict(generated=BEGIN+1499),dict(generated=0),dict(generated=BEGIN+10000),
                        dict(first_begin=1100000)):
                with self.subTest(bad=bad),self.assertRaises(ValueError):
                    on_axis(p,s,**(clocks|bad))

    def reject(self,p,s,gap=GAP):
        self.assertRaises(ValueError,decode,p,s,gap)

    def test_stable_and_crossing(self):
        for p,s,expected,at in ((probe(),slots(),360,'a0'),
                              (probe(A,B,7,B,B,1),slots(B,psn=361),361,'a1')):
            row=decode(p,s,GAP)
            self.assertEqual(row['summary_from'],at)
            self.assertTrue(row['verified'] and row['within_2ms'])
            self.assertEqual(row['second_psn'],expected)
            self.assertEqual(row['elapsed_us'],1500)
            self.assertEqual(row,json.loads(json.dumps(row)))
            unknown=decode(p,s,None)
            self.assertTrue(unknown['reported_bound'])
            self.assertFalse(unknown['verified'])
            self.assertIsNone(unknown['second_psn'])
            self.reject(p,slots(A if at=='a0' else B,psn=expected+1),None)
        self.assertTrue(row['cross_pair_equal'])
        self.assertEqual(row['pairs'][0]['changed'],['starts'])
        self.assertIsNone(unknown['pairs'][0]['edge_eligible'])

    def test_no_attempt_and_owner_rejections(self):
        for s,state in ((bytes(64),'absent'),(slots({},2,0),'owner')):
            row=decode(bytes(248),s,None)
            self.assertEqual(row['issue'],state)
            self.assertFalse(row['verified'] or row['observed'])
            self.assertIsNone(row['second_psn'])
        self.reject(bytes(248),slots())
        self.reject(probe(),slots({},2,0))
        for why,a,b in ((2,None,None),(3,B,None),(4,B,B),(5,B,B),(6,B,A)):
            from_a=why>=4
            s=slots(B if from_a else {},3,0)
            row=decode(probe(a,b,why),s,GAP)
            self.assertEqual(row['summary_from'],'a0' if from_a else None)
            self.assertFalse(row['verified'])
            self.assertIsNone(row['second_psn'])
            p=probe(A,B,7,a,b,why)
            row=decode(p,slots(B if from_a else A,3,0),GAP)
            self.assertEqual(row['summary_from'],'a1' if from_a else 'a0')
            self.reject(p,slots(A if from_a else B,3,0))
        for p in (probe(A,None,2),probe(None,None,3),probe(A,B,3),probe(A,None,4)):
            self.reject(p,slots({},3,0))

    def test_discontinuous_restart(self):
        c=B|dict(last_nonzero=1)
        p=probe(A,B,7,c,c,1)
        out=decode(p,slots(c,3,0),GAP)
        self.assertEqual(out['issue'],'between_pairs')
        self.assertFalse(out['cross_pair_equal'])
        self.reject(p,slots(c,1,361))
        self.reject(probe(A,B,7,B,B,1),slots(B,3,0))
        self.reject(probe(A,B,6),slots(A,3,0))
        self.reject(probe(A,B,7,B,A,1),slots(B,3,0))
        self.reject(probe(A,A,6),slots(A,3,0))
        self.reject(probe(A,B,7,B,B,6),slots(B,3,0))
        self.reject(probe(A,B,7,B,B,1),slots(B,1,361),3570001)
        for changed in (dict(heads=1),dict(starts=10),dict(clean_nonempty=4),dict(depth=1)):
            c=B|changed
            self.reject(probe(A,c,7,c,c,1),slots(c,1,361))
            row=decode(probe(A,c,6),slots(A,3,0),GAP)
            self.assertFalse(row['pairs'][0]['edge_eligible'])

    def test_time_and_selection_failures(self):
        for gap in (3570001,3609999):
            self.assertTrue(decode(probe(),slots(),gap)['verified'])
        for gap in (3570000,3610000):
            self.reject(probe(),slots(),gap)
            self.assertEqual(decode(probe(),slots(A,4,0),gap)['selection_issue'],'source_gap')
        for gap in (False,-1,0,3.59e6,1<<64):
            self.reject(probe(),slots(),gap)
        for span in (0,-1,2000,2001):
            self.reject(probe(),slots(span=span))
            row=decode(probe(),slots(A,5,0,span),GAP)
            self.assertFalse(row['within_2ms'])
            self.assertIsNone(row['second_psn'])
        for status in (5,6):
            row=decode(probe(),slots(A,status,0,1999),GAP)
            self.assertTrue(row['within_2ms'])
            self.assertFalse(row['verified'])
            self.assertIsNone(row['second_psn'])
            self.reject(probe(),slots(A,status,360))
        self.reject(probe(),slots(A,4,0))
        self.reject(probe(),slots(begin=(1<<64)-1501))
        self.reject(probe(),slots(begin=GAP))
        self.reject(probe(),slots(begin=0),None)
        self.reject(probe(),slots(A,5,0,1000,GAP+1))
        self.reject(probe(),slots(A,6,0,2000))
        self.assertTrue(decode(probe(),slots(span=1999),GAP)['verified'])

    def test_counter_bounds_and_wrap(self):
        for k,v in [('psn',1),('offset',55),('route',1),('insert_failed',1),('heads',9),
                    ('code67',1),('removed',1),('code8',1),('event',1<<30),('starts',7),
                    ('starts',10),('ends',0),('ends',411),('scheduled',1<<30),('window',82600),
                    ('window',1<<30),('base',1<<30),('target',351),('bit0',4),('clean',4)]:
            with self.subTest(k=k,v=v):
                a=A|{k:v}
                row=decode(probe(a,a),slots(a,4,0),GAP)
                self.assertTrue(row['selection_issue'])
                self.reject(probe(a,a),slots(a))
        for elapsed in (298,299,65234,65235):
            a=A|dict(event=51+elapsed)
            gap=elapsed*10000
            if elapsed in (299,65234):
                s=slots(a,psn=elapsed+1,begin=gap+1000000)
                self.assertEqual(decode(probe(a,a),s,gap)['second_psn'],elapsed+1)
            else:
                self.reject(probe(a,a),slots(a,psn=elapsed+1,begin=gap+1000000),gap)
        direct=A|dict(ends=410,starts=410,clean=407,window=83240-410*80+79)
        self.assertTrue(decode(probe(direct,direct),slots(direct),GAP)['verified'])
        wrap=A|dict(scheduled=240,window=(82546-83000)&0x3fffffff)
        self.assertEqual(decode(probe(wrap,wrap),slots(wrap),GAP)['second_psn'],360)

    def test_stages_and_mutation(self):
        for r in (A|dict(group_seen=0,stage=1,bn=0,within=0),A|dict(stage=2,bn=0)):
            self.reject(probe(r,r),slots(r,4,0))
            r.update(base=0,offset=0,target=0)
            self.assertFalse(decode(probe(r,r),slots(r,4,0),GAP)['verified'])
        for p in (probe()[:-1],probe()+b'x',probe()[:-1]+b'x',probe(A,B,7),
                  probe(A,B,7,B,B,7),probe(A,B,1,B,B,1),probe(A,None,1),
                  probe()[:7]+b'x'+probe()[8:]):
            self.reject(p,slots())
        for s in (slots()[:-1],slots()+b'x',slots(gen=2),slots(member=161),slots(status=7)):
            self.reject(probe(),s)
        for k in FIELDS:
            self.reject(probe(),slots(A|{k:A.get(k,0)+1}))


if __name__=='__main__':unittest.main()
