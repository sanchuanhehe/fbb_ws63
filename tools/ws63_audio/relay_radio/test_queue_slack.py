"""Synthetic boundary cases plus direct sample replay from the retired IDLE boot."""
from hashlib import sha256
from itertools import product
from pathlib import Path
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import queue_slack as q


def cold(slot,stream,valid,lo,hi,bins):
    return (f'[AUDIOPCM] QUEUE_SLACK version=1 parent=7 slot={slot} stream={stream} valid={valid} '
            f'invalid=0 min_us={lo} max_us={hi} bins={bins} overflow=0 irq=0\r\n').encode()


class QueueSlack(unittest.TestCase):
    def setUp(self):
        self.first = cold(0,4,6,0,2000,'2,1,1,1,1')
        self.last = cold(1,9,4,499,2000,'0,1,1,1,1')
        self.data = self.first+self.last
        stops = [dict(parent=7,index=i,generation=g,accepted=n)
                 for i,(g,n) in enumerate(((4,6),(9,4)))]
        tx = [dict(index=s['index'],generation=s['generation'],tx_accepted=s['accepted']) for s in stops]
        self.formal = dict(stopped_tx_reject_archive=dict(observation_pass=True,records=stops),
                           native=dict(observation_pass=True,records=dict(CYCLE_TRANSPORT=tx)))
        self.native = dict(generation=7,submitted=10,programmed=10,returned=10,collected=10)
        acc,received = [],[]
        for i,slack in enumerate((499,999,1999,2000)):
            k,at = 51+2*i,3000-slack
            common = dict(slot=i,generation=7,source_generation=9,ticket=k,valid=1,irq=0)
            n = dict(common,copied_us=at-1,published_us=at)
            a = dict(common,before_us=at-1,after_us=at,bytes=323)
            r = dict(slot=i,parent=7,stream=9,ticket=k,kind=0,assigned=1,result=0,irq=0,
                     target=61+i,opening_us=5,cutoff_us=3000)
            acc.append(dict(native=n,receipt=r,copy=a,ticket=k))
            received.append(dict(common,targeted=1,target=61+i,wire=61+i,after_us=5,through_us=3000))
        self.t = dict(accepted_tx_prefix=dict(observation_pass=True,records=acc),
                      source_phase_budget=dict(observation_pass=True), records=dict(TX_COLLECT=received),
                      checks=dict(exact_collection_windows=True,target_bound_publication=True,
                                  source_phase_objective=True))

    def read(self,data,version=3):
        return q.audit(data,dict(pcm_source_slack_version=version),self.formal,self.t,self.native)

    def test_producer_tuple(self):
        names = ('platform/ws63_service_channel.c','app/audio_service_session.c','core/audio_iob_collect.c')
        rows = ((b'a',b'b',b'c'),(b'd',b'e',b'f'))
        pins = tuple(tuple(sha256(b).hexdigest() for b in r) for r in rows)
        def read(row):
            return q.timing_digest(dict(pcm_source_slack_version=3),dict(zip(names,row)).__getitem__)
        with patch.object(q,'PRODUCERS',pins):
            for row in product(*zip(*rows)):
                with self.subTest(row=row):
                    if row in rows:
                        self.assertEqual(read(row),'6322c1a17a2972d80020ffb036dbeb75c9eb19acecb07cd1047f9e9f3ba57a30')
                    else:
                        with self.assertRaisesRegex(ValueError,'unreviewed producer'):read(row)
            with self.assertRaisesRegex(ValueError,'unreviewed producer'):read((b'a',b'b',b'?'))
            with patch.object(q,'TIMED_PRODUCERS',{(pins[0][0],pins[1][1],pins[0][2]):'c'*64}):
                self.assertEqual(read((b'a',b'e',b'c')),'c'*64)
                self.assertNotEqual(read(rows[0]),'c'*64)
                with self.assertRaisesRegex(ValueError,'unreviewed producer'):read((b'd',b'b',b'f'))

    def test_boundaries_and_independent_counts(self):
        r = self.read(self.data)
        self.assertEqual(r['bins'],[2,2,2,2,2])
        self.assertEqual([x['valid'] for x in r['streams']],[6,4])
        self.assertEqual([x['slack_us'] for x in r['streams'][1]['witnesses']],[499,999,1999,2000])
        q.distribution(9,0,2000,[2,2,2,2,1],[dict(slack_us=n) for n in
                                           (0,249,250,499,500,999,1000,1999,2000)])
        self.assertIsNone(self.read(b'',2))
        with self.assertRaises(ValueError):self.read(self.data,2)
        with self.assertRaises(ValueError):self.read(self.data,4)

    def test_missing_duplicate_corrupt_or_foreign(self):
        for bad in (b'',self.first,self.last+self.first,self.first+self.first,self.data+self.first,
                    self.data[:-1],self.data.replace(b'min_us=0',b'min_us=00'),
                    self.data.replace(b'parent=7',b'parent=0'),self.data.replace(b'stream=9',b'stream=4'),
                    self.data.replace(b'valid=4 ',b'valid=10 '),self.data.replace(b'invalid=0',b'invalid=1'),
                    self.data.replace(b'overflow=0',b'overflow=1'),self.data.replace(b'irq=0',b'irq=1'),
                    self.data.replace(b'0,1,1,1,1',b'0,1,1,1,0')):
            with self.subTest(row=bad),self.assertRaises(ValueError):self.read(bad)
        self.native['returned'] -= 1
        with self.assertRaises(ValueError):self.read(self.data)

    def test_extrema_and_witness_capacity(self):
        for bad in (self.data.replace(b'min_us=499',b'min_us=500'),
                    self.data.replace(b'max_us=2000',b'max_us=4294967296'),
                    self.data.replace(b'min_us=499',b'min_us=250'),
                    self.data.replace(b'0,1,1,1,1',b'0,1,2,0,1')):
            with self.assertRaises(ValueError):self.read(bad)
        with self.assertRaises(ValueError):q.distribution(1,1,2,[1,0,0,0,0],[])

    def test_stale_or_contradictory_prefix(self):
        r = self.t['records']['TX_COLLECT'][0]
        for k in ('ticket','source_generation','target','through_us','after_us','irq'):
            with self.subTest(key=k):
                r[k] += 1
                with self.assertRaises(ValueError):self.read(self.data)
                r[k] -= 1
        self.t['accepted_tx_prefix']['records'][0]['native']['published_us'] -= 1
        with self.assertRaises(ValueError):self.read(self.data)

    def test_previous_boot_samples_are_only_a_prefix(self):
        import pair_delivery as v3
        r,_,m,logs,_ = v3.load(v3.IDLE,v3.IDLE_SUMS,'23121305',v3.BUILD['idle'])
        for s,want in (('23121305',[969,988,960,1116]),('23121301',[141,150,64,186])):
            b = r['boards'][s]
            self.assertIsNone(q.audit(logs[s],m[s],b['formal'],b['timing'],None))
            self.assertEqual([p['slack_us'] for p in q.prefix(b['timing'],1,2)],want)


if __name__ == '__main__':
    unittest.main()
