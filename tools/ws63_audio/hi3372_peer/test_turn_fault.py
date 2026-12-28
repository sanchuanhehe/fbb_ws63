"""Fault reader confines the failed boot and must never create a normal receipt."""
import unittest
from unittest.mock import patch
import turn_fault as f

CHANNEL=(b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 '
         b'queued=0 inflight=0 term_queued=1 term_ack=1 term_rx=0 term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0\r\n')
LEDGER=(b'[AUDIOPCM] TX_LEDGER generation=1 valid=1 submitted=600 programmed=600 returned=600 '
        b'collected=600 free=2 queued=0 inflight=0 done=0 irq=0\r\n')
FIRST=(f.q._PCM+b'\n'+f.common.t.BOOT+b'\n'+CHANNEL+b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=16 irq=0\n'
       +LEDGER+b'[AUDIOPCM] END node=2 irq=0\n'
       b'[AUDIOCTRL] LLCP_END close=0 destroyed=1 queued=0 submitted=0 received=0\r\n'
       b'[AUDIOCTRL] QUERY_VENDOR_RADIO_CRC version=1 irq=0\r\n')
NEXT=(b'[AU\r\nName ...\nAPP|exception:8000000c\nAPP|Oops:NMI\ntask:schedule_loop\nmepc:0x2a4980\nra:0x2402ec\n'
      b'APP|Reboot core:2 cause 0x2008boot.\n'+f.q._PCM+b'\n'+f.common.t.BOOT+b'\n')


class TestFault(unittest.TestCase):
    def test_two_epochs(self):
        first,trace=f.epochs(FIRST+NEXT)
        self.assertEqual(first,FIRST)
        self.assertEqual(trace['prefix_len'],len(FIRST))
        self.assertFalse(f.q.quiet_t(first))

    def test_partial_or_ambiguous(self):
        for data in (FIRST,FIRST+NEXT+NEXT,FIRST+NEXT+b'[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 ',
                     FIRST.replace(b'txpd=0',b'txpd=1')+NEXT,FIRST.replace(b'returned=600',b'returned=599')+NEXT,
                     FIRST+NEXT.replace(b'[AU',b'[X'),FIRST+NEXT.replace(b'0x2a4980',b'0x2a4982'),
                     FIRST+FIRST+NEXT):
            with self.assertRaises((ValueError,AssertionError)):
                f.epochs(data)

    def test_never_normal(self):
        with patch.object(f.q,'quiet_t',return_value=True),self.assertRaises(ValueError):
            f.epochs(FIRST+NEXT)
