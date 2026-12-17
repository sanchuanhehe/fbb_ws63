"""Offline, synthetic values. Never use a UART, radio or member secret."""
import unittest
from unittest import mock

import retired_compare as r


class RetiredComparison(unittest.TestCase):
    def setUp(self):
        block=[r.tx_retire_track.WORD.pack(i,i+9,i+9,8000,8000,1,264,255,0,1).hex().encode()
               for i in range(1,5)]
        self.raw=b'\r\n'.join([r.KAT,
            b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=1 fault=-9 cleared=1 scope=private-copy-only irq=0',
            b'[AUDIOCTRL] RF_RECEIPTS version=1 used=3 eligible=2 checked=3 selected=1 unchanged=3 over2ms=0 error=0 ready=1 irq=0',
            b'[AUDIOPCM] TX_RETIRE_TRACK version=1 parent=1 source=1 epoch=1 handle=1 count=4 capacity=300 overflow=0 words=12 irq=0',
            b'[AUDIOPCM] TX_RETIRE_BLOCK offset=0 data='+b''.join(block[:3]),
            b'[AUDIOPCM] TX_RETIRE_BLOCK offset=3 data='+block[3],b''])
        self.stats,self.rows=r.terminal(self.raw)
        self.public=dict(conditional_event=10,conditional_role='T')
        self.reply=(b'echo\r[AUDIOCTRL] RF_COMPARE version=1 parsed=1 unique=1 full=1 ticket=1 '
                    b'event=10 pd=8000 f=29728 unchanged=1 selected=1 scope=local-T-only irq=0\r\nOK\r\n')

    def test_at_syntax(self):
        command=r.request((bytes([0xab])*32,bytes([0xcd])*32))
        self.assertEqual(len(command),138)
        self.assertEqual(command,b'AT+PCMRF='+b'ab'*32+b'cd'*32+b'\r')
        with self.assertRaises(ValueError):
            r.request((b'a',b'b'))

    def test_reject_incomplete_coverage(self):
        for before,after in [(b'passed=1',b'passed=0'),(b'cleared=1',b'cleared=0'),
                             (b'ready=1',b'ready=0'),(b'checked=3',b'checked=2'),
                             (b'unchanged=3',b'unchanged=4'),(b'used=3',b'used=1'),
                             (b'overflow=0',b'overflow=1'),(b'count=4',b'count=5')]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                r.terminal(self.raw.replace(before,after))
        with self.assertRaises(ValueError):
            r.terminal(self.raw+self.raw)

    def test_conditional_not_receiver(self):
        result=r.reconcile(self.reply,self.public,self.stats,self.rows)
        self.assertTrue(result['conditional_tx_match'])
        self.assertEqual(result['p0'],29726)
        for name in ('receiver_expected','status_8010','pcm_delivery'):
            self.assertIsNone(result[name])
        self.assertNotIn('echo',str(result))
        self.public['conditional_event']=11
        self.assertFalse(r.reconcile(self.reply,self.public,self.stats,self.rows)['conditional_tx_match'])

    def test_mismatch_and_absence_differ(self):
        diff=self.reply.replace(b'full=1',b'full=0')
        partial=r.reconcile(diff,self.public,self.stats,self.rows)
        self.assertTrue(partial['unique_body'])
        self.assertFalse(partial['full_equal'])
        absent=(b'[AUDIOCTRL] RF_COMPARE version=1 parsed=1 unique=0 full=0 ticket=0 '
                b'event=0 pd=0 f=0 unchanged=0 selected=0 scope=local-T-only irq=0\r\nOK\r\n')
        self.assertIsNone(r.reconcile(absent,self.public,self.stats,self.rows)['full_equal'])

    def test_reject_echo_only_or_conflict(self):
        for before,after in [(b'parsed=1',b'parsed=0'),(b'event=10',b'event=11'),(b'pd=8000',b'pd=8028'),
                             (b'f=29728',b'f=29726'),(b'OK',b'ERROR'),(b'OK',b''),(b'unique=1',b'unique=0'),
                             (b'unchanged=1',b'unchanged=0'),(b'selected=1',b'selected=0')]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                r.reconcile(self.reply.replace(before,after),self.public,self.stats,self.rows)
        for bad in (b'OK\r\n',self.reply+self.reply):
            with self.assertRaises(ValueError):
                r.reconcile(bad,self.public,self.stats,self.rows)

    def test_no_side_effect_on_bad_pin(self):
        with mock.patch.object(r,'compare_device') as call, self.assertRaises(ValueError):
            r.run('not-a-seal',True)
        call.assert_not_called()
