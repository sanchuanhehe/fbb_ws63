"""Replay pinned records only. Mutations never edit the stored experiment."""
import unittest

import ft2_p0_join as j


@unittest.skipUnless((j.RESULT/'input.sha256').exists(), 'sealed P0 not installed')
class TestJoin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.raw, _ = j.capture()

    def test_original_stays_failed(self):
        r = j.join()
        self.assertEqual(sorted(r['original_errors']), ['association','rx','turn_decode'])
        self.assertFalse(r['t_rx']['histogram_verified'])
        self.assertFalse(r['association']['original_association_pass'])
        self.assertIsNone(r['original_release'])
        self.assertTrue(r['independent_lifecycle_complete'])
        self.assertFalse(r['full_acceptance'] or r['media_pass'] or r['reusable'] or r['g_sed_verified'])
        self.assertIsNone(r['rf'])
        self.assertEqual([e['event'] for e in r['t_rx']['overflow_rows']], [525,646])
        self.assertEqual([e['totals'].get('clean_0',0) for e in r['census']], [178,0])
        self.assertEqual([e['totals']['clean_324'] for e in r['census']], [56,235])
        self.assertEqual([e['target_minus_event'] if e['valid'] else None
                          for e in r['local_queue_after_accept']], [0,0,None,2])
        self.assertEqual(r['media']['t_credit']['free'],2)
        self.assertEqual([x['t_to_g']['valid'] for x in r['media']['windows']], [241,251])
        self.assertFalse(any(x['sink_bitmap'] for x in r['census']))

    def test_framing(self):
        lines = self.raw.splitlines(True)
        d = j.turn_records(self.raw)
        self.assertEqual(d['uart_sha256'], j.rxpd.UART)
        self.assertEqual(d['framing']['interleaved'], lines[526].hex())
        for x in [lines[525], b'', j.XO[1:], j.XO[:-1], j.XO*2, b'other\r\n', lines[527]]:
            with self.subTest(value=x), self.assertRaises(ValueError):
                j.turn_records(b''.join(lines[:526]+[x]+lines[527:]))
        with self.assertRaises(ValueError):
            j.turn_records(self.raw.replace(b'offset=366 ',b'offset=372 '))

    def test_stale_is_not_generic_permission(self):
        j.prior_transition(self.raw)
        for a,b in [(b'prior_result=-7',b'prior_result=-8'),
                    (b'prior_result=-7',b'prior_result=0'),
                    (b'seq=235 interval',b'seq=236 interval'),
                    (b'old=feff9f',b'old=feff8f'),
                    (b'approved=1 settled=1 old=feff9f',b'approved=1 settled=0 old=feff9f'),
                    (b'revalidated=1 prior_result=-7',b'revalidated=0 prior_result=-7'),
                    (b'effective=56240 queued=',b'effective=51520 queued='),
                    (b'map_pending=0 revalidated=1 prior_result=-7',
                     b'map_pending=1 revalidated=1 prior_result=-7')]:
            self.assertIn(a,self.raw)
            with self.subTest(value=b), self.assertRaises(ValueError):
                j.prior_transition(self.raw.replace(a,b,1))

    def test_equal_counts_do_not_close_a_frame(self):
        events=j.turn_records(self.raw)['events']
        w=dict(t_rx=dict(seq_base=50,seq_changes=0,reordered=0,duplicates=0,invalid=0,valid=56,
                         valid_consumed=56,consume_indices=None,bad_consume=0))
        w['t_rx']['unique_indices']=[i for i,e in enumerate(events[50:350]) if e['category']=='clean_nonzero']
        axis=dict(first=50,end_exclusive=350)
        j.split_events(events,axis,w)
        w['t_rx']['unique_indices'][0]=1
        with self.assertRaises(ValueError):
            j.split_events(events,axis,w)


if __name__ == '__main__':
    unittest.main()
