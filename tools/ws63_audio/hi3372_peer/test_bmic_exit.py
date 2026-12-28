"""Offline only. The archived observer failure remains reproducible."""
from unittest import TestCase, main
from unittest.mock import patch

import bmic_exit as x


class Exit(TestCase):
    @classmethod
    def setUpClass(cls):
        offset = x.o.get(x.T/'observe/result.json')['reset_boundary']['offset']
        cls.raw = x.o.read(x.T/'observe/23121309.uart.bin')[offset:]

    def test_original_failure_and_real_order(self):
        with self.assertRaisesRegex(ValueError,x.ERROR):
            x.o.quiet_t(self.raw)
        pos = x.normal_t(self.raw)
        self.assertEqual(len(pos),11)
        self.assertLess(pos['retired'],pos['query'])

    def test_missing_duplicate_and_reversed_records(self):
        lines = self.raw.splitlines(keepends=True)
        for i in x.normal_t(self.raw).values():
            self.assertRaises(ValueError,x.normal_t,b''.join(lines[:i-1]+lines[i:]))
            self.assertRaises(ValueError,x.normal_t,self.raw+lines[i-1])
        a,b = x.normal_t(self.raw)['retired']-1,x.normal_t(self.raw)['query']-1
        lines[a],lines[b]=lines[b],lines[a]
        self.assertRaises(ValueError,x.normal_t,b''.join(lines))

    def test_wrong_owner_or_unretired(self):
        for needle,other in [(b'state=98 down=1',b'state=99 down=1'),
                             (b'conn=0 state=98',b'conn=1 state=98'),
                             (b'collected=300 free=2',b'collected=299 free=1'),
                             (b'installed=1 checked=1 matched=1 retired=1',b'installed=1 checked=1 matched=0 retired=1'),
                             (b'term_ack=1',b'term_ack=0'),(b'notification_error=0',b'notification_error=1')]:
            self.assertIn(needle,self.raw)
            self.assertRaises(ValueError,x.normal_t,self.raw.replace(needle,other))
        self.assertRaises(ValueError,x.normal_t,self.raw+b'[AUDIOCTRL] FAIL fake\n')

    def test_snapshot_preserves_gate(self):
        with patch.object(x.o,'snapshot',side_effect=AssertionError('no device')):
            r = x.verify()
        self.assertTrue(r['snapshot_verified'] and r['g_parent_down'])
        self.assertFalse(r['original_window_gate'])
        self.assertIsNone(r['decode_error'])


if __name__=='__main__':
    main()
