"""Pinned offline field tests. No transport decision, no edit of the UART or of frozen predicates."""
from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path.cwd()/'tools/ws63_audio/hi3372_peer'),
              str(Path.cwd()/'tools/ws63_audio')]
import ft2_p0_rxpd as f

TRACE=Path.cwd()/'artifacts/ws63-audio/hi3372-ft2-p0-20261228/observe/23121309.uart.bin'
RAW=TRACE.read_bytes() if TRACE.exists() else None


def fixture():
    """Mock an already authenticated decoded dictionary for field tests only.

    This does not assert that non-TURN lines are acceptable. Actual transport
    authentication and decoding are performed by the caller's join.
    """
    rows=[]
    for line in RAW.splitlines(keepends=True):
        m=f.turn.BLOCK.fullmatch(line)
        if m:
            for words in f.turn.ROW.iter_unpack(bytes.fromhex(m[2].decode())):
                rows.append(f.turn._row(len(rows),words))
    return dict(version=1,parent=1,handle=1,installation=1,count=len(rows),events=rows,
                uart_sha256=sha256(RAW).hexdigest())


@unittest.skipIf(RAW is None, 'requires original P0 UART')
class P0RX(unittest.TestCase):
    def test_accounting(self):
        data=fixture()
        rx=f.supplement(RAW,data)
        self.assertFalse(f.media.ws63(RAW)['rxpd_accounted'])
        self.assertFalse(rx['histogram_verified'])
        self.assertFalse(rx['rxpd_accounted'])
        self.assertTrue(rx['turn_census_verified'])
        self.assertEqual([rx[x] for x in ('descriptors','clean_empty','clean_nonempty','kept')],[726,286,291,384])
        self.assertEqual(rx['status_bins'],[dict(i=i,signature=k,count=n,irq=0)
            for i,(k,n) in enumerate(((0x8001,111),(0x8008,30),(0xa000,8)))])
        self.assertEqual(rx['overflow_rows'],[dict(event=e,n=e+1,status=0xa080,signature=0xa000,
                          raw11=n,index=None,word=None) for e,n in ((525,327),(646,304))])
        self.assertEqual(len(rx['errors']),10)
        prefix,_,census=f.turn.retire._coverage(RAW,rx)
        self.assertEqual([r['category'] for r in data['events'][:384]],prefix)
        self.assertEqual(sum(census['total'].values()),726)

    def test_original_pin(self):
        with self.assertRaisesRegex(ValueError,'sealed P0'):
            f.supplement(RAW+b'\n',fixture())

    def test_decoded_mutations(self):
        for k,bad in (('uart_sha256','0'*64),('version',2),('installation',0),('handle',2),
                      ('parent',0),('count',725),('events',fixture()['events'][:-1])):
            with self.subTest(k=k),self.assertRaises(ValueError):
                f.supplement(RAW,dict(fixture(),**{k:bad}))
        for k,bad in (('status',0x8081),('event',526),('category','clean_zero'),('signature',0x8008),
                      ('raw11',328),('words',[0]*6)):
            x=fixture()
            x['events'][525][k]=bad
            with self.subTest(k=k),self.assertRaises(ValueError):
                f.supplement(RAW,x)

    def test_swapped_omitted_lengths(self):
        # Mutate the two post-prefix records consistently. Marginal counts and
        # status projection alone cannot discriminate the order of the pair.
        x=fixture()
        for e,n in ((525,304),(646,327)):
            r=x['events'][e]
            r['words'][1]=(r['words'][1]&~2047)|n
            r.update(raw11=n,category=f'0xa000/{n}')
        with self.assertRaisesRegex(ValueError,'original block'):
            f.supplement(RAW,x)

    def test_reject_even_after_removing_outer_digest_guard(self):
        # Exercise internal accounting checks, not merely the immutable digest.
        for a,b in (
            (b'bins=8 overflow=2 irq=0',b'bins=8 overflow=1 irq=0'),
            (b'bins=8 overflow=2 irq=0',b'bins=8 overflow=0 irq=0'),
            (b'n=465 event=464 index=2 status=41088 word=43664 count=1',b'n=465 event=464 index=2 status=41088 word=43664 count=3'),
            (b'n=2 event=1 index=0 status=32897 word=16 count=111',b'n=2 event=1 index=1 status=32897 word=16 count=111'),
            (b'RXPD_HEAD n=5 event=4',b'RXPD_HEAD n=5 event=5'),
            (b'RX_EVENT_BLOCK offset=0 codes=1313',b'RX_EVENT_BLOCK offset=0 codes=1113'),
            (b'discontinuities=0 overflow=342',b'discontinuities=0 overflow=343'),
            (b'RX_STATUS_BIN i=2 signature=40960 count=8',b'RX_STATUS_BIN i=2 signature=40960 count=6'),
            (b'RX_ERROR_ROW i=3 n=16 event=15',b'RX_ERROR_ROW i=3 n=16 event=14'),
            (b'RX_STAMP_ROW i=13 n=647 event=646 scheduled=646 status=41088',b'RX_STAMP_ROW i=13 n=647 event=646 scheduled=646 status=41089'),
            (b'RX_NATIVE descriptors=726 errors=149',b'RX_NATIVE descriptors=726 errors=147'),
            (b'RX_PHASE_ROW i=15 n=384 event=383 scheduled=383',b'RX_PHASE_ROW i=15 n=384 event=383 scheduled=381'),
            (b'RX_TURN_BLOCK offset=720 data=',b'RX_TURN_BLOCK offset=714 data='),
            (b'minus_four=291 other=0',b'minus_four=290 other=1'),
            (b'next=726 settled=726 normal=726',b'next=726 settled=726 normal=725')):
            self.assertEqual(RAW.count(a),1)
            raw=RAW.replace(a,b)
            with self.subTest(a=a),self.assertRaises(ValueError):
                f._fold(raw,dict(fixture(),uart_sha256=sha256(raw).hexdigest()))

if __name__=='__main__':
    unittest.main()
