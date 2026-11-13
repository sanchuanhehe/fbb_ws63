import unittest
from tx_drain_evidence import board,linked


def fixture(**changes):
    row=dict(version=1,generation=7,started=1,ended=1,collisions=0,held=0,irq=0);row.update(changes)
    return (('[AUDIOPCM] TX_DRAIN_SCOPE '+' '.join(f'{k}={v}' for k,v in row.items())+'\n')+
        '[AUDIOPCM] TX_LEDGER generation=7 valid=1 submitted=3 programmed=2 returned=2 cancelled=1 expired=0 security=0 collected=3 free=2 queued=0 inflight=0 done=0 irq=0\n').encode()


def assembly():
    out=[];address=0x1000
    for name,targets in [('work_media',['ws63_native_tx_drain_begin','tx_drain_finish']),
                         ('tx_drain_finish',['tx_completions','ws63_native_tx_drain_quiescent','ws63_native_tx_drain_end']),
                         ('retire',['tx_drain_finish','ws63_native_tx_close'])]:
        out.append(f'{address:08x} <{name}>:')
        for t in targets:
            out.append(f' {address:x}: 000000ef jal ra,2000 <{t}>');address+=4
        address+=4
    return '\n'.join(out)+'\n'


class DrainEvidence(unittest.TestCase):
    def test_collected_errors_are_not_air_success(self):
        q=board(fixture(),7);self.assertTrue(q['observation_pass']);self.assertFalse(q['full_acceptance'])
        self.assertTrue(board(fixture(collisions=2),7)['observation_pass'])

    def test_legacy_missing_duplicate_or_malformed_never_passes(self):
        for raw in (b'',fixture()+fixture(),fixture().replace(b'started=1',b'started=bad'),
                    fixture().replace(b'held=0',b'held=0 held=0')):
            with self.subTest(raw=raw):self.assertFalse(board(raw,7)['observation_pass'])

    def test_owner_retained_lease_or_incomplete_drain_fails(self):
        for change in (dict(generation=8),dict(version=2),dict(irq=1),dict(held=1),dict(started=0,ended=0),
                       dict(started=2),dict(ended=2),dict(collisions=-1),dict(started=2**32,ended=2**32)):
            with self.subTest(change=change):self.assertFalse(board(fixture(**change),7)['observation_pass'])
        self.assertFalse(board(fixture(),None)['observation_pass'])

    def test_uncollected_or_inconsistent_credit_fails(self):
        for a,b in ((b'done=0',b'done=1'),(b'collected=3',b'collected=2'),(b'free=2',b'free=1'),
                    (b'returned=2',b'returned=3'),(b'valid=1',b'valid=0'),(b'expired=0',b'expired=-1')):
            with self.subTest(a=a):self.assertFalse(board(fixture().replace(a,b),7)['observation_pass'])

    def test_link_requires_called_edges_in_correct_function_and_order(self):
        self.assertTrue(all(linked(assembly())['checks'].values()))
        for bad in (assembly().replace('<ws63_native_tx_drain_begin>','<unused>'),
                    assembly().replace('000000ef jal','00000000 .word'),
                    assembly().replace('<ws63_native_tx_drain_end>','<ws63_native_tx_drain_quiescent>'),
                    assembly().replace('<tx_drain_finish>:', '<unused_finish>:'),
                    assembly().replace('ws63_native_tx_drain_quiescent','SWAP').replace('ws63_native_tx_drain_end','ws63_native_tx_drain_quiescent').replace('SWAP','ws63_native_tx_drain_end')):
            with self.subTest(bad=bad),self.assertRaises(ValueError):linked(bad)


if __name__=='__main__':unittest.main()
