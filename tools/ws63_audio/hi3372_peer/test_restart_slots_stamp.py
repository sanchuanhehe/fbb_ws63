"""Synthetic fixtures only. No dependence on a live board or a local capture archive."""
from collections import defaultdict
from itertools import combinations
import unittest

import restart_slots_stamp as s


def fixture():
    # Synthetic prefix. Four clean, two sync, 53 target, one other, clean to 384.
    rx = dict(codes='111133'+'4'*53+'5'+'1'*324,clean_empty=623,clean_nonempty=0,
              legend={'1':'clean_zero','3':'0x8001/0','4':s.TARGET,'5':'0xa000/327'},
              errors={'0x8001/0':2,s.TARGET:104,'0xa000/327':1})
    census = dict(descriptors=730,kept=384,tail={s.TARGET:51,'clean_zero':295})
    lines = ['[AUDIOPCM] RX_ERROR_ROW i=3 irq=0',
             '[AUDIOPCM] RX_STAMP_SCOPE version=1 result=0 generation=1 handle=1 descriptors=730 '
             'clean=623 sync=2 other=105 missing=0 sampled=23 overflow=0 irq=0']
    events = list(range(10))+[13,21,29,37,45,53]+[419,458,511,550,621,669,699]
    for i,e in enumerate(events):
        status = 32896 if e<4 else 32897 if e<6 else 32968
        fields = f'i={i} n={e+1} event={e}'
        lines.extend([f'[AUDIOPCM] RX_STAMP_ROW {fields} scheduled={e} status={status} local=1 fine=1 '
                      'remote=2 remote_fine=1 window=80 ref=1 age_us=1 rx=3 rx_fine=1 irq=0',
                      f'[AUDIOPCM] RX_STAMP_BASE version=1 generation=1 handle=1 {fields} '
                      f'first={e} second={e} irq=0'])
    lines.append('[AUDIOPCM] RX_STATUS version=1 result=0 irq=0')
    return ('\r\n'.join(lines)+'\r\n').encode(),rx,census


class StampTests(unittest.TestCase):
    def test_two_edges_unresolved(self):
        prior,total,anchors=s._anchors(*fixture())
        self.assertEqual((prior,total),(54,105))
        self.assertEqual(anchors,list(zip(range(56,105,8),[419,458,511,550,621,669,699])))
        for lo,hi,expected in ((413,713,[49,51]), (419,700,[49,49]), (419,713,[49,50]),
                               (413,700,[49,50]), (420,699,[47,47]), (384,730,[51,51])):
            with self.subTest(lo=lo,hi=hi):
                self.assertEqual(s._bounds(384,730,prior,total,anchors,lo,hi,set()),expected)

    def test_prefix_or_stamp_disagreement(self):
        raw,rx,census=fixture()
        for old,new in [(b'other=105',b'other=104'),(b'overflow=0',b'overflow=1'),
                        (b'first=419',b'first=418'),(b'second=419',b'second=418'),
                        (b'first=419 second=419',b'first=420 second=420'),
                        (b'event=419 scheduled=419',b'event=419 scheduled=418'),
                        (b'event=419 first=419',b'event=420 first=419'),
                        (b'n=420 event=419',b'n=419 event=419'),
                        (b'scheduled=419 status=32968',b'scheduled=419 status=32969'),
                        (b'scheduled=53 status=32968',b'scheduled=53 status=41088'),
                        (b'RX_STAMP_ROW i=17',b'RX_STAMP_ROW i=16'),
                        (b'RX_STAMP_BASE version=1 generation=1',b'RX_STAMP_BASE version=1 generation=2'),
                        (b'second=419 irq=0\r\n',b'second=419 irq=0\r\nextra\r\n')]:
            with self.subTest(old=old):
                self.assertIn(old,raw)
                with self.assertRaises(ValueError):
                    s._anchors(raw.replace(old,new,1),rx,census)
        lines=raw.splitlines(True)
        for truncated in (b''.join(lines[:33]+lines[35:]),raw+lines[-2],b''.join(lines[:-2])):
            with self.assertRaises(ValueError):
                s._anchors(truncated,rx,census)

    def test_hidden_class_or_wrong_prefix(self):
        raw,rx,census=fixture()
        for tail in ({s.TARGET:50,'0xa000/327':1},{s.TARGET:50,'0x8008/0':1},{s.TARGET:50}):
            with self.assertRaises(ValueError):
                s._anchors(raw,rx,census|dict(tail=tail))
        for codes in [rx['codes'][:-1],rx['codes'].replace('4','1',1)]:
            with self.assertRaises(ValueError):
                s._anchors(raw,rx|dict(codes=codes),census)
        with self.assertRaises(ValueError):
            s.supplement(raw,{})

    def test_rank_order_capacity_and_mapped_collision(self):
        for anchors,mapped in [([(56,419)],{419}), ([(56,419),(64,426)],set()),
                               ([(56,419),(64,427)],{423}), ([(56,384)],set()),
                               ([(56,419),(56,458)],set()), ([(104,729)],set()), ([],set())]:
            with self.assertRaises(ValueError):
                s._bounds(384,730,54,105,anchors,413,713,mapped)

    def test_exact_capacity_against_small_exhaustive_lattice(self):
        # All synthetic four-element subsets avoiding two known clean positions.
        mapped={4,8}
        grouped=defaultdict(list)
        for events in combinations(sorted(set(range(3,11))-mapped),4):
            grouped[events[1],events[3]].append(events)
        for (a,b),cases in grouped.items():
            for lo,hi in combinations(range(3,12),2):
                counts=[sum(lo<=e<hi for e in events) for events in cases]
                self.assertEqual(s._bounds(3,11,1,5,[(3,a),(5,b)],lo,hi,mapped),
                                 [min(counts),max(counts)])


if __name__ == '__main__':
    unittest.main()
