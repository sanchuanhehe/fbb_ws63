"""Synthetic SINK_SPLIT on copies of archived D1 rows. No BALANCE hardware claim."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ingress as rx
import queue_slack as q
import turn_counts as tc

SPLIT=(b'[AUDIOPCM] SINK_SPLIT version=1 parent=1 slot=%d stream=%d turn_due=%s held_due=%s '
       b'rx_due=%s no_hint=%s early_play=2 dispatch=1 delivered=1 late=1 irq=0\r\n')
A=SPLIT % (0,1,b'148,2',b'3,18',b'7,4,2',b'7,5,1')
B=SPLIT % (1,2,b'138,0',b'0,26',b'0,0,0',b'0,0,0')


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s='23121305'
        r,_,builds,raw,_=tc.pair.load('control-relay-duplex-g305-20261229-r1',
            'e7f86269d98f439a2794c308fe043f6fcd058dde4de4ac6d3b5e4016c6c6538e',s,
            ('306cb9fc5dcd9b9c4e86f554991e111e50a0e479f5c424cf0e5507b80951db47',
             'b6400152e967b23553e8931d0098315c71e506f5609c0bf7160cfaeec33b2b40'))
        cls.b=r['boards'][s];cls.old=raw[s];cls.d1=builds[s]
        cls.m=deepcopy(cls.d1)
        for name,h in q.BALANCE.items():cls.m['files']['source/'+name]['sha256']=h
        marker=b'[AUDIOPCM] QUEUE_SLACK '
        x,y,z=raw[s].split(marker)
        cls.data=x+A+marker+y+B+marker+z

    def test_denominators(self):
        old=rx.audit(self.old,self.b,self.d1)
        out=rx.audit(self.data,self.b,self.m)
        a,b=out.pop('sink_split')['streams']
        self.assertEqual(out,old)
        self.assertEqual(a['turn_sink'],[150,2])
        self.assertEqual(a['turn_held'],[3,19])
        self.assertEqual(a['rx_play'],[14,22,28])
        self.assertEqual((b['pre_checks'],b['post_checks'],b['consumed']),(336,332,211))
        # One call can dispatch a valid and a late slot.
        self.assertEqual((a['dispatch'],a['delivered'],a['late']),(1,1,1))
        self.assertFalse(out['full_acceptance'])

    def test_wrong_source_or_missing(self):
        for data,m in ((self.old,self.m),(self.data,self.d1)):
            with self.assertRaises(ValueError):rx.audit(data,self.b,m)
        for name in ('core/audio_core.c','app/audio_service_session.c','platform/ws63_service_timing.c'):
            m=deepcopy(self.m)
            m['files']['source/'+name]=self.d1['files']['source/'+name]
            with self.subTest(name=name),self.assertRaises(ValueError):rx.audit(self.data,self.b,m)
        with patch.object(tc,'sealed',side_effect=ValueError('seal')):
            with self.assertRaisesRegex(ValueError,'seal'):
                tc.supplement('control-relay-balance-g305-20261229-r1','','23121305','','','')

    def test_reject(self):
        for a,b in ((A,b''),(A,A+A),(A,B),(b'turn_due=148',b'turn_due=151'),(b'held_due=3',b'held_due=4'),
                    (b'rx_due=7',b'rx_due=8'),(b'no_hint=7',b'no_hint=8'),(b'early_play=2',b'early_play=115'),
                    (b'dispatch=1 delivered=1 late=1',b'dispatch=372 delivered=1 late=1'),
                    (b'dispatch=1 delivered=1 late=1',b'dispatch=1 delivered=2 late=1'),
                    (b'dispatch=1 delivered=1 late=1',b'dispatch=9 delivered=1 late=9'),
                    (b'early_play=2',b'early_play=4294967296'),(b'TURN_EDGE version=1',b'TURN_EDGE version=0'),
                    (A,A.replace(b'irq=0',b'irq=1')),(A,A.replace(b'version=1',b'version=2')),
                    (A,A.replace(b'stream=1',b'stream=2')),(A,A.replace(b'parent=1',b'parent=2'))):
            self.assertIn(a,self.data)
            with self.subTest(case=b),self.assertRaises(ValueError):rx.audit(self.data.replace(a,b,1),self.b,self.m)
        shifted=self.data.replace(A,b'').replace(B,A+B)
        with self.assertRaises(ValueError):rx.audit(shifted,self.b,self.m)


if __name__=='__main__':unittest.main()
