"""Synthetic T clocks only, including overlap, wrap and damaged post-close output."""
from copy import deepcopy
import unittest

import tx_retire_track as retire
from tx_flush_first import decode_first


def fixture(words, *, late=(), flags=255, elapsed=7, gap=False):
    scope = dict(parent=3, source=5, epoch=8, handle=2)
    n = len(words)
    common = (b'version=1 parent=3 source=5 epoch=8 handle=2 count=%d capacity=300 overflow=0 ' % n)
    base = b'[AUDIOPCM] TX_RETIRE_TRACK '+common+b'words=12 irq=0\r\n'
    data = []
    for i in range(n):
        e, pd = 31+i+(gap and i >= 2), 7984+28*(i % 2)
        due = (retire.MASK-2+80*i) & retire.MASK
        end = (due+elapsed+80*(i in late)) & retire.MASK
        head = 7984 if i == 1 else pd
        data.append(retire.WORD.pack(i+1, e, e+(i in late), pd, head, 1, 264, flags, end, due).hex().encode())
    base += b''.join(b'[AUDIOPCM] TX_RETIRE_BLOCK offset=%d data='%i+b''.join(data[i:i+3])+b'\r\n'
                     for i in range(0,n,3))
    raw = base+b'[AUDIOPCM] TX_FLUSH_FIRST_SCOPE '+common+b'words=1 head_hit=unknown irq=0\r\n'
    for i in range(0,n,32):
        raw += (b'[AUDIOPCM] TX_FLUSH_FIRST_BLOCK offset=%d data='%i+
                b''.join(b'%04x'%w for w in words[i:i+32])+b'\r\n')
    return raw, dict(scope=scope, rows=retire.decode(raw,scope,n))


class FirstFlush(unittest.TestCase):
    def test_shared_observation_and_rollover(self):
        raw, tx = fixture([0x9ffd,0xe04d,0x9ffd,0xa007],late=(1,))
        tx['rows'][1]['head_owner'] = 'previous_candidate'
        saved = deepcopy(tx)
        result = decode_first(raw,tx)
        self.assertEqual(saved,tx)
        self.assertEqual(result['status'],'observed')
        self.assertEqual(result['scope']['head_hit'],'unknown')
        rows = result['by_ticket']
        self.assertEqual(rows[1]['first_adjusted'],retire.MASK-5)
        self.assertEqual(rows[1]['first_to_retire_ticks'],10)
        self.assertEqual(rows[2]['first_event_delta'],1)
        self.assertEqual(rows[2]['first_event'],rows[3]['first_event'])
        self.assertEqual(rows[2]['first_adjusted'],rows[3]['first_adjusted'])
        self.assertEqual(rows[2]['first_minus_deadline_ticks'],77)
        self.assertEqual(rows[4]['first_to_retire_ticks'],0)

    def test_unknowns_and_encoding_limits(self):
        result = decode_first(*fixture([0x8000,0,1,2,3,0xbfff],elapsed=8200))
        self.assertEqual(result['status'],'partial')
        self.assertEqual(result['counts'],dict(observed=2,unobserved=1,invalid=1,
                         event_out_of_range=1,ticks_out_of_range=1))
        rows = result['by_ticket']
        self.assertEqual(rows[1]['first_minus_deadline_ticks'],-8192)
        self.assertEqual(rows[6]['first_minus_deadline_ticks'],8191)
        for i in range(2,6):
            self.assertTrue(all(v is None for k,v in rows[i].items() if k.startswith('first_')))

    def test_exact_coverage_and_order(self):
        for n in (4,32,33,64,300):
            raw, tx = fixture([0x9ffd]*n)
            self.assertEqual(list(decode_first(raw,tx)['by_ticket']),list(range(1,n+1)))
        raw, tx = fixture([0x9ffd]*35)
        lines = raw.splitlines(keepends=True)
        old, (scope,a,b) = b''.join(lines[:-3]), lines[-3:]
        for tail in (b'',scope,scope+a,scope+a+a,scope+b+a,scope+a+b+b,scope+scope+a+b,
                     scope+a+b[:-1],scope+a+b[:-6]+b'\r\n',scope+a+b'9ffd'+b,
                     scope+a+b.replace(b'=32 ',b'=31 '),scope+a+b.replace(b'=32 ',b'=032 '),
                     scope+a+b.replace(b'9ffd',b'9FFD'),scope+b'noise'+a+b):
            with self.assertRaises(ValueError): decode_first(old+tail,tx)
        with self.assertRaises(ValueError): decode_first(scope+a+b+old,tx)
        for field in (b'parent=3',b'source=5',b'epoch=8',b'handle=2',b'count=35',b'words=1',b'irq=0',
                      b'head_hit=unknown',b'overflow=0',b'capacity=300',b'version=1'):
            with self.assertRaises(ValueError): decode_first(old+scope.replace(field,field+b'0')+a+b,tx)

    def test_reject_unbound_original(self):
        raw, tx = fixture([0x9ffd]*4)
        for key in tx['rows'][0]:
            other = deepcopy(tx)
            other['rows'][0][key] = None
            with self.assertRaises(ValueError): decode_first(raw,other)
        for value in (True,0,2**32):
            bad = dict(tx,scope=dict(tx['scope'],epoch=value))
            with self.assertRaises(ValueError): decode_first(raw,bad)
        for bad in (raw.replace(b'offset=3 ',b'offset=2 '),raw.replace(b'data=0001',b'data=0002')):
            with self.assertRaises(ValueError): decode_first(bad,tx)
        for args in (dict(flags=254),dict(gap=True)):
            with self.assertRaises(ValueError): decode_first(*fixture([0x9ffd]*4,**args))

    def test_reject_undefined_or_reversed(self):
        for w in (4,5,0x7fff,0xdffd,0xa008):
            with self.assertRaises(ValueError): decode_first(*fixture([w,0x9ffd,0x9ffd,0x9ffd]))
        with self.assertRaises(ValueError): decode_first(*fixture([0xa000]*4,elapsed=retire.HALF))
        with self.assertRaises(ValueError): decode_first(*fixture([0xa000,0x9faf,0xa000,0xa000]))


if __name__ == '__main__':
    unittest.main()
