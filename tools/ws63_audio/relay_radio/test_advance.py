"""Synthetic D2b counters on the sealed D2a G305 pair. No ADVANCE capture."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ingress as rx
import queue_slack as q
import turn_counts as tc

# Every value below is a test fixture. Original rows and verdict stay intact.
def phase(i,j,n,late,all_late,adjacent):
    return (f'[AUDIOPCM] RX_FIFO_PHASE version=1 parent=1 slot={i} stream={i+1} epoch={i+1} '
            f'cross={j} n={n} late={late} all={all_late} adjacent={adjacent} irq=0\r\n').encode()


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r,_,builds,logs,_=tc.pair.load('control-relay-balance-g305-20261229-r1',
            '805e74d2d85de527d0eb026b2c88fc66c917a8d07b7f3eeaf23e7e638041fc7d','23121305',
            ('6ecdc002365a4e240ef5679d577e064efda0859ecc05b8526347c21d6c940acf',
             'eb7e4781163b72f1a7342ad1318edae8731403a7fae931e36546dab245ecf62b'))
        s='23121301'
        cls.board=r['boards'][s];cls.old=logs[s];cls.balance=builds[s]
        cls.report=rx.audit(cls.old,cls.board,cls.balance)
        cls.chain=cls.board['timing']['retained_rx_chain']['rows']
        cls.base=deepcopy(cls.balance)
        cls.base['repository']['base_commit']='d'*40
        changes={k:sha256(k.encode()).hexdigest() for k in q.ADVANCE if q.ADVANCE[k]!=q.BALANCE.get(k)}
        for k,h in changes.items():cls.base['files']['source/'+k]['sha256']=h
        cls.enterClassContext(patch.dict(q.ADVANCE,changes))
        cls.enterClassContext(patch.object(q,'ADVANCE_COMMIT','d'*40))
        cls.a=phase(0,0,'5,60,50,18,22,9','0,1,1,1,1,2','2,27,0','1,7,3')
        cls.b=phase(0,1,'0,20,11,2,15,11','0,2,0,1,0,0','2,27,0','1,7,3')
        cls.c=phase(1,0,'171,0,0,0,0,0','0,0,0,0,0,0','18,0,1','0,0,0')
        cls.d=phase(1,1,'0,0,0,0,0,12','0,0,0,0,0,0','18,0,1','0,0,0')
        w,z=[x for x in cls.old.splitlines(keepends=True) if b'RX_FIFO_WAIT' in x]
        cls.data=cls.old.replace(w,w+cls.a+cls.b).replace(z,z+cls.c+cls.d)

    def test_advance(self):
        out=rx.audit(self.data,self.board,self.base)
        a,b=out.pop('fifo_phase')['streams']
        self.assertEqual(out,self.report)
        self.assertFalse(out['full_acceptance'])
        self.assertEqual((a['all'],a['adjacent'],a['late_outside_active']),([2,27,0],[1,7,3],20))
        self.assertEqual((b['all'],b['late_outside_active']),([18,0,1],19))
        self.assertEqual([sum(t['n']) for t in a['routes']],[164,59])

    def test_family_and_order(self):
        for data,m in ((self.old,self.base),(self.data,self.balance),
                       (self.data.replace(self.b,b'').replace(self.c,self.b+self.c),self.base)):
            with self.assertRaises(ValueError):rx.audit(data,self.board,m)
        for path in q.ADVANCE:
            m=deepcopy(self.base)
            m['files']['source/'+path]['sha256']='0'*64
            with self.subTest(path=path),self.assertRaises(ValueError):rx.audit(self.data,self.board,m)
        with patch.object(q,'ADVANCE_COMMIT','UNBOUND'):
            with self.assertRaises(ValueError):rx.audit(self.data,self.board,self.base)
        with self.assertRaisesRegex(ValueError,'ADVANCE'):
            tc.supplement('control-relay-advance-g305-20261229-r1','','23121305','','','',source='a'*40)

    def test_reject_rows(self):
        data=self.a+self.b+self.c+self.d
        for k,v,n in ((self.a,b'',1),(self.a,self.a*2,1),(self.a,self.b,1),(b'version=1',b'version=2',1),
                (b'parent=1',b'parent=2',1),(b'slot=0',b'slot=1',1),(b'stream=1',b'stream=2',1),
                (b'epoch=1',b'epoch=2',1),(b'cross=1',b'cross=0',1),(b'irq=0',b'irq=1',1),
                (b'n=5',b'n=05',1),(b'n=5',b'n=65536',1),(b'n=5',b'n=6',1),
                (b'late=0,1',b'late=6,1',1),(b'late=0,1',b'late=0,30',1),
                (b'all=2,27',b'all=3,26',1),(b'all=2,27',b'all=2,28',2),
                (b'adjacent=1',b'adjacent=0',1),(b'adjacent=1',b'adjacent=4294967296',2),
                (b'adjacent=1',b'adjacent=2',2),(b'0,2,0,1,0,0',b'0,3,0,0,0,0',1),
                (b'all=2,27',b'all=1,28',2),(b'all=2,27',b'all=29,0',2)):
            self.assertGreaterEqual(data.count(k),n)
            with self.subTest(change=(v,n)),self.assertRaises(ValueError):
                rx.fifo_phase(data.replace(k,v,n),self.report,self.chain)

    def test_equal_target_and_capacity(self):
        data=self.a+self.b+self.c+self.d
        chain=deepcopy(self.chain)
        chain[0]['target_us']=chain[0]['record']['dequeued_us']
        with self.assertRaisesRegex(ValueError,'saved late'):rx.fifo_phase(data,self.report,chain)
        rx.fifo_phase(data.replace(b'all=2,27',b'all=3,26'),self.report,chain)
        changed=deepcopy(self.report)
        changed['streams'][0].update(queued_or_write=19,unknown=0)
        with self.assertRaisesRegex(ValueError,'population'):rx.fifo_phase(data,changed,self.chain)


if __name__=='__main__':unittest.main()
