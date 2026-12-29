"""Only the demo values are campaign specific. Mutations are in memory."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pair_counts as pc

TAG = 'control-relay-reserve-g305-20261229-r1'
SEAL = 'deea9827f148662fee2a90df3bfe6ab9e3015cad710d6320ef35521b183f2c83'
PINS = ('067f5288e864712f52c5a66179cbf7400b14ace91694c157517d61e2a5abf8ad',
        'a51a9720b850582c96a9a1d793cee4016f7f5d7ad7b4bf0297a688730c67d3fb')
T,G = pc.SERIAL


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = pc.pair.A/TAG
        cls.result = pc.counts(TAG,SEAL,G,*PINS)
        cls.meta = json.loads((root/'campaign.json').read_bytes())
        cls.raw = {s+'.uart.bin':(root/(s+'.uart.bin')).read_bytes() for s in (T,G)}
        cls.f = json.loads((root/'control-result.json').read_bytes())['boards'][G]['formal']

    def test_lifetime(self):
        r = self.result
        self.assertEqual(r['strict_reader_rejection'],'not the pinned single boot')
        self.assertFalse(r['original']['pass'] or r['full_acceptance'])
        self.assertEqual(r['boards'][G]['strict_board_rejection'],'RX assembler archive cancelled')
        a,b = r['directions'][G+'-to-'+T],r['directions'][T+'-to-'+G]
        self.assertEqual([w['formal'] for w in a['windows']],[236,259])
        self.assertEqual([w['consumed'] for w in b['windows']],[208,235])
        self.assertEqual([w['periodic_cancel_before_dispatch'] for w in b['windows']],[1,0])
        self.assertEqual(b['lifetime']['periodic_cancel_before_dispatch'],1)
        self.assertEqual(b['totals']['cancel_after'],0)

    def test_literal_and_boundary(self):
        key = G+'.uart.bin'
        line = pc.pair.MEMORY_LINE
        tail = self.raw[key][len(line):]
        for prefix in (line[:-1],line+line,line.replace(b'65592',b'65593'),line.replace(b'0/0',b'1/1'),
                       b'X'*75+b'\r\n',b'APP|exception:',b'[AUDIOCTRL] BOOT '):
            with self.assertRaises(ValueError):pc.pair.held_prefix(self.meta,{**self.raw,key:prefix+tail})
        with self.assertRaises(ValueError):
            pc.pair.held_prefix(self.meta,{**self.raw,key:self.raw[key]+b'[AUDIOPCM] BOOT '})
        m = deepcopy(self.meta)
        m['reset_events'][1]['uart_before'][G] = 0
        with self.assertRaises(ValueError):pc.pair.held_prefix(m,self.raw)

    def test_cancel_corroboration(self):
        for i in range(2):
            for k in ('rx_cancelled','rx_mapped_total','clock_errors_total'):
                f = deepcopy(self.f)
                f['native']['records']['CYCLE_TRANSPORT'][i][k] += 1
                with self.assertRaises(ValueError):pc.cancellations(f)
            f = deepcopy(self.f)
            f['native']['deltas'][i]['dispatches'] -= 1
            with self.assertRaises(ValueError):pc.cancellations(f)
        for key in ('RX_PERIODIC_TOTAL','RX_PERIODIC'):
            f = deepcopy(self.f)
            f['legacy']['rx_ownership']['rows'][key]['cancelled'] += 1
            with self.assertRaises(ValueError):pc.cancellations(f)

    def test_wrong_role_or_pin(self):
        with self.assertRaises(ValueError):pc.counts(TAG,SEAL,T,*PINS)
        with self.assertRaises(ValueError):pc.counts(TAG,'0'*64,G,*PINS)
        with self.assertRaises(ValueError):pc.counts(TAG,SEAL,G,*reversed(PINS))


if __name__ == '__main__':
    unittest.main()
