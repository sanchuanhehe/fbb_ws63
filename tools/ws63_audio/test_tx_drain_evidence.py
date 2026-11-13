import unittest
from tx_drain_evidence import board,linked,rx_board,rx_linked,rx_once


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


class RxDrainEvidence(unittest.TestCase):
    raw=b"""[AUDIOPCM] RX_DRAIN_SCOPE version=1 generation=7 native_epoch=3 owner_epoch=3 handle=1 kind=0 cookie=11 sequence=2 epoch=4 started=2 ended=2 held=0 initialized=0 periodic_used=0 irq=0
[AUDIOPCM] RX_DRAIN_NATIVE version=1 blocked_descriptors=5 discarded_copies=1 scope=component-lifetime-not-air irq=0
[AUDIOPCM] RX_NATIVE released=9 stale=1 used=0 irq=0
"""
    def test_scoped_retirement_and_admission_cancellation_are_not_air_loss(self):
        r=rx_board(self.raw,7,3,1);self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['cancellations']['blocked_descriptors'],5)

    def test_missing_duplicate_stale_owner_or_nonquiet_never_pass(self):
        for data in (b'',self.raw+self.raw):self.assertFalse(rx_board(data,7,3,1)['observation_pass'])
        for a,b in ((b'owner_epoch=3',b'owner_epoch=2'),(b'handle=1',b'handle=2'),(b'kind=0',b'kind=1'),(b'cookie=11',b'cookie=0'),(b'sequence=2',b'sequence=0'),
            (b'ended=2',b'ended=1'),(b'held=0',b'held=1'),(b'initialized=0',b'initialized=1'),
            (b'periodic_used=0',b'periodic_used=1'),(b'used=0 irq',b'used=1 irq'),(b'irq=0',b'irq=1'),
            (b'started=2',b'started=4294967296'),(b'blocked_descriptors=5',b'blocked_descriptors=10'),
            (b'discarded_copies=1',b'discarded_copies=2'),(b'version=1',b'version=2'),
            (b'component-lifetime-not-air',b'air-success')):
            with self.subTest(a=a,b=b):self.assertFalse(rx_board(self.raw.replace(a,b),7,3,1)['observation_pass'])
        for parent,epoch in ((None,3),(8,3),(7,2),(True,3),(7,True)):
            self.assertFalse(rx_board(self.raw,parent,epoch,1)['observation_pass'])

    def test_actual_rx_stop_start_retire_link_required(self):
        rows=[];address=0x1000
        for name,targets in [('work_media',['ws63_native_iob_rx_resume','ws63_native_iob_rx_pause','ws63_native_iob_rx_drain_begin','rx_drain_finish']),
                ('rx_drain_finish',['ws63_native_iob_rx_drain_quiescent','ws63_native_iob_rx_drain_end']),('retire',['rx_drain_finish'])]:
            rows.append(f'{address:08x} <{name}>:')
            for target in targets:
                rows.append(f' {address:x}: 000000ef jal ra,2000 <{target}>');address+=4
            address+=4
        raw='\n'.join(rows)+'\n'
        self.assertTrue(all(rx_linked(raw)['checks'].values()))
        for target in ('ws63_native_iob_rx_pause','ws63_native_iob_rx_drain_begin','ws63_native_iob_rx_resume',
                       'ws63_native_iob_rx_drain_quiescent','ws63_native_iob_rx_drain_end','rx_drain_finish'):
            with self.subTest(target=target),self.assertRaises(ValueError):rx_linked(raw.replace(target,'missing'))
        with self.assertRaises(ValueError):rx_linked(raw.replace('000000ef jal','00000000 .word'))


class RxStopOnce(unittest.TestCase):
    local=b'[AUDIOCTRL] SERVICE_LOCAL opcode=4 error=0 request=04020102 response=040201000200 irq=0\n'
    peer=b'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=17 epoch=3 error=0 value=04020102 irq=0\n[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=3 error=0 value=040201000200 irq=0\n'
    owner=dict(started=1,ended=1,held=0)
    def test_local_peer_and_new_normal_stop_are_counted(self):
        for raw in (self.local,self.peer):self.assertTrue(rx_once(raw,self.owner)['observation_pass'])
        raw=self.peer+self.peer.replace(b'epoch=3',b'epoch=4')
        self.assertTrue(rx_once(raw,dict(started=2,ended=2,held=0))['observation_pass'])
        self.assertFalse(rx_once(self.peer,dict(started=3,ended=3,held=0))['observation_pass'])
    def test_invalid_missing_repeated_or_uncompleted_transaction_fails(self):
        for raw in (b'',self.peer+self.peer,self.peer.splitlines(keepends=True)[0],
            self.local.replace(b'irq=0',b'irq=1'),self.local.replace(b'request=04020102',b'request=040201'),
            self.local.replace(b'response=040201000200',b'response=040201000201'),
            self.peer.replace(b'epoch=3',b'epoch=0'),self.peer.replace(b'error=0',b'error=1')):
            self.assertFalse(rx_once(raw,self.owner)['observation_pass'],raw)
        self.assertFalse(rx_once(self.local,None)['observation_pass'])
    def test_tx_only_stop_does_not_count_as_rx_drain(self):
        raw=self.local+b'[AUDIOCTRL] SERVICE_LOCAL opcode=4 error=0 request=040101 response=04010100 irq=0\n'
        self.assertTrue(rx_once(raw,self.owner)['observation_pass'])
        self.assertFalse(rx_once(raw,dict(started=2,ended=2,held=0))['observation_pass'])
    def test_scope2_does_not_assign_rejected_start_epoch_to_stop(self):
        retry=b'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=17 epoch=0 error=0 value=030102 irq=0\n[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=0 error=0 value=0301020c irq=0\n'
        raw=self.local+retry+retry
        self.assertFalse(rx_once(raw,self.owner)['observation_pass'])
        q=rx_once(raw,self.owner,2);self.assertTrue(q['observation_pass']);self.assertEqual(q['version'],2)
        self.assertEqual(len(q['rx_stop_transactions']),1)
    def test_scope2_still_rejects_invalid_stop_identity_missing_reply_and_ownership(self):
        for raw in (self.peer.replace(b'epoch=3',b'epoch=0'),self.peer+self.peer,
                    self.peer.splitlines(keepends=True)[0],self.peer.replace(b'040201000200',b'04020100020c'),
                    self.peer+self.peer.splitlines(keepends=True)[1].replace(b'epoch=3',b'epoch=4')):
            self.assertFalse(rx_once(raw,self.owner,2)['observation_pass'])
        self.assertFalse(rx_once(self.peer,dict(started=2,ended=2,held=0),2)['observation_pass'])
        for v in (0,3,True):
            with self.assertRaises(ValueError):rx_once(self.peer,self.owner,v)


if __name__=='__main__':unittest.main()
