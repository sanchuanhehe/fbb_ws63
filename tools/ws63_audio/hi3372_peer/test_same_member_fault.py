"""The failed second START only permits an independent idle snapshot."""
import unittest
import same_member_fault as f


class FaultQuarantine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=f.read(f.W/'observe/23121309.uart.bin')

    def test_receipt(self):
        self.assertFalse(f.q.quiet_t(self.raw))
        order=f.fault_exit(self.raw)
        self.assertEqual(len(order),26)
        self.assertLess(order['CTRL CONNECTION2'],order['CTRL FAULT_ENDPOINT_PARKED'])
        self.assertEqual(f.sha(f.W/'observe/23121309.uart.bin'),f.FILES[f.W/'observe/23121309.uart.bin'])

    def test_mandatory_records(self):
        lines=self.raw.splitlines(keepends=True)
        for tag,n in f.fault_exit(self.raw).items():
            with self.subTest(tag=tag):
                self.assertRaises(ValueError,f.fault_exit,b''.join(lines[:n-1]+lines[n:]))
                self.assertRaises(ValueError,f.fault_exit,b''.join(lines[:n]+lines[n-1:]))

    def test_not_safe(self):
        for old,new in ((b'queued=0 inflight=0 rx_used=0 txpd=0',b'queued=0 inflight=0 rx_used=0 txpd=1'),
                        (b'reconnect=not_started',b'reconnect=started'),(b'collected=398',b'collected=397'),
                        (b'borrowed=0',b'borrowed=1'),(b'cookie=1 sequence=1 epoch=1 started=1 ended=1 held=0',
                            b'cookie=1 sequence=1 epoch=1 started=1 ended=1 held=1')):
            with self.subTest(field=old):
                self.assertIn(old,self.raw)
                self.assertRaises(ValueError,f.fault_exit,self.raw.replace(old,new))
        self.assertRaises(ValueError,f.fault_exit,self.raw+f.q._BOOT)
        self.assertRaises(ValueError,f.fault_exit,f.read(f.w.PREVIOUS/'observe/23121309.uart.bin'))
