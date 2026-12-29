"""Synthetic counters, no board archives or controls."""
import unittest
import ingress
import turn_gap


def line(tag, **fields):
    return ('[AUDIOPCM] '+tag+' version=1 '+' '.join(f'{k}={v}' for k,v in fields.items())+
            ' irq=0\r\n').encode()


def fixture(role=0, *, gap=None, old=None, considered=12, valid=4):
    data=b''
    streams=[]
    posts=[]
    for i in range(2):
        key=dict(parent=5,slot=i,stream=i+3)
        result=dict(bound=4,published=2,expired=1,other=1)
        empty={k:0 for k in result}
        f=dict(fit=0 if role else 6,**(empty if role else result))
        u=dict(waiting=7 if role else 1,eligible=6 if role else 0,due=5 if role else 0,**(result if role else empty))
        if not i:
            f.update(gap or {})
            u.update(old or {})
        data+=line('GAP_BARRIER',**key,blocked='0,0,0,0,0,0,0,0')
        data+=line('TURN_GAP',**key,**f,pending=0,overflow=0)
        data+=line('UPDATE_TURN',**key,**u)
        z='0,0,0'
        data+=line('RX_FIRST_BARRIER',**key,epoch=i+1,n=z+','+z,late=z+','+z,edge=z,edge_late=z,
                   early=0,past=0,rest=0,unknown=0,pending=0,span='0,0,0,0')
        streams.append(dict(key,n=10,epoch=i+1,push_late=0))
        edge=dict(key,edge=2,checks=9,owner=2,fifo=1,credit=1,race=1,early=0,late=0,**result)
        posts.append(dict(index=i,generation=i+3,after=edge))
    trace=dict(parent_totals=dict(parent=5,pending=0,considered=considered),
               edges=dict(by_START=posts,totals=dict(bound=8,credit=2,race=2,early=0,late=0,owner=4)))
    report=dict(parent=5,streams=streams,lifetime=dict(records=[dict(held=0,play=0)]*6))
    report['old_turn']=ingress.old_turn(data,report,posts)
    return data,report,trace,role,[dict(dispatch_valid=valid)]*2



class Rejoin(unittest.TestCase):
    def sample(self, role=0, **overrides):
        d,r,t,_,v=fixture(role)
        gap=turn_gap.audit(d,r,t,role,v)
        for i in range(2):
            k=dict(parent=5,slot=i,stream=i+3,fit=0,bound=0,published=0,expired=0,other=0)
            if not i and not role:
                k.update(fit=2,bound=2,published=1,expired=1)
                k.update(overrides)
            key=f'[AUDIOPCM] GAP_BARRIER version=1 parent=5 slot={i}'.encode()
            d=d.replace(key,line('TURN_REJOIN',**k)+key)
        return d,gap

    def test_subset(self):
        self.assertEqual(turn_gap.rejoin(*self.sample())['streams'][0]['published'],1)
        self.assertFalse(turn_gap.rejoin(*self.sample(1))['full_acceptance'])

    def test_ownership_and_outcomes(self):
        for invalid in (dict(parent=9),dict(stream=0),dict(slot=1),dict(fit=5),dict(fit=1),
                        dict(fit=3,bound=3,published=3,expired=0),dict(other=1)):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                turn_gap.rejoin(*self.sample(**invalid))

    def test_adjacency_and_reset(self):
        d,g=self.sample()
        for raw in (d.replace(b'TURN_REJOIN',b'SKIP',1),d+d,
                    d.replace(b'GAP_BARRIER',b'\n[AUDIOPCM] GAP_BARRIER',1),
                    d.replace(b'stream=4 fit=0',b'stream=4 fit=1',1)):
            with self.assertRaises(ValueError):turn_gap.rejoin(raw,g)
        g['role']=1
        with self.assertRaises(ValueError):turn_gap.rejoin(d,g)


class TurnGap(unittest.TestCase):
    def test_original_early_is_not_fit(self):
        g=turn_gap.audit(*fixture())
        self.assertFalse(g['full_acceptance'])
        self.assertEqual(g['considered_bounds'],[12,14])
        self.assertEqual(g['streams'][0]['fit'],6)  # repeated checks, 4 dispatches
        t=turn_gap.audit(*fixture(1))
        self.assertTrue(all(not row['fit'] for row in t['streams']))
        self.assertEqual(turn_gap.audit(*fixture(gap=dict(fit=7),considered=13))['considered_bounds'],[13,14])

    def test_guard_attribution(self):
        for role in (0,1):
            d,r,t,_,v=fixture(role)
            bad=d.replace(b'blocked=0',b'blocked=1',1)
            with self.assertRaises(ValueError):
                turn_gap.audit(bad,r,t,role,v)
            t['edges']['by_START'][0]['after']['early']=2
            t['edges']['totals']['early']=2
            if role:
                with self.assertRaises(ValueError):
                    turn_gap.audit(bad,r,t,role,v)
            else:
                self.assertEqual(turn_gap.audit(bad,r,t,role,v)['streams'][0]['before_lineage'],1)

    def test_no_opportunities(self):
        d,r,t,_,v=fixture(1,valid=0)
        # Role T has no gap opportunities irrespective of its ordinary claims.
        self.assertEqual(turn_gap.audit(d,r,t,1,v)['streams'][0]['bound'],0)

    def test_counts_and_owner(self):
        for kwargs in (dict(gap=dict(fit=3)),dict(gap=dict(fit=8)),dict(gap=dict(fit=7)),
                       dict(considered=15),dict(valid=3),dict(gap=dict(other=0)),
                       dict(gap=dict(published=3,expired=0)),dict(old=dict(eligible=1)),
                       dict(old=dict(waiting=2),gap=dict(fit=7),considered=13)):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                turn_gap.audit(*fixture(**kwargs))
        with self.assertRaises(ValueError):turn_gap.audit(*fixture(1,gap=dict(fit=1)))
        with self.assertRaises(ValueError):turn_gap.audit(*fixture(1,old=dict(due=6,eligible=5)))

    def test_wire_and_identity(self):
        d,r,t,g,v=fixture()
        a,b,*rest=d.splitlines(keepends=True)
        for raw in (d+d,a+d,b+a+b''.join(rest),d.replace(a,b''),d+b'TURN_GAP',
                    *(d.replace(x,y,1) for x,y in (
                        (b'version=1',b'version=2'),(b'parent=5',b'parent=7'),(b'slot=0',b'slot=1'),
                        (b'stream=3',b'stream=7'),(b'fit=6',b'fit=06'),(b'fit=6',b'fit=65536'),
                        (b'pending=0',b'pending=3'),(b'overflow=0',b'overflow=1'),(b'irq=0',b'irq=1'),
                        (b'waiting=1',b'waiting=0')))):
            with self.assertRaises(ValueError):turn_gap.audit(raw,r,t,g,v)
        for role in (1,2,False):
            with self.assertRaises(ValueError):turn_gap.audit(d,r,t,role,v)
        t['parent_totals']['pending']=67
        with self.assertRaises(ValueError):turn_gap.audit(d,r,t,g,v)


if __name__=='__main__':
    unittest.main()
