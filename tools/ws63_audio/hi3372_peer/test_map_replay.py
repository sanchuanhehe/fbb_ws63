"""Synthetic records and pinned arithmetic, without device or artifact access."""
import unittest

import map_replay as m
from test_channel_map_evidence import evidence, WIRE, MAP


def synthetic():
    # Reuse the service/first-eight trace. Add one installed GFSK member,
    # no transition, one bit0 sample and eight literal clean descriptors.
    wire = bytearray.fromhex(WIRE)
    wire[29] = 0xf5
    raw = evidence(2, revision=1).replace(WIRE.encode(), wire.hex().encode())
    raw = raw.replace(b'new=0c000000000000000000', b'new=feffbfffffffffffff3f')
    first = next(x for x in raw.splitlines() if b'PARENT_MAP_TRANSITION' in x)
    raw += first.replace(b'PARENT_MAP_TRANSITION', b'FIRST_PARENT_MAP') + b'\n'
    raw += (f'[AUDIOCTRL] FIRST_MAP_BIND version=1 parent=1 child=1 role=1 handle=3 installation=9 '
            f'valid=1 bound_parent=1 acb=0 head=1 revision=1 effective=48000 begin=48820 begin_fine=20 '
            f'remote=48820 remote_fine=20 span=6000 ref=2 age=100 map={MAP} irq=0\n').encode()
    sync = m.encode(0x123456, 0)
    owner = 'version=1 result=0 generation=1 handle=3 cookie=5'
    rows = [
        f'PHY_OBSERVE result=0 generation=1 profile=2 checks=20 mismatches=0 format_tx=0 format_rx=0 '
        f'bw_tx=1 bw_rx=1 sed92=257 sync0={sync & 65535} sync1={sync >> 16} sync2=0 sync3=0 handle=3 irq=0',
        'NATIVE_COUNTER result=0 generation=1 starts=9 cancels=0 wraps=0 high=0 low=9 fault=0 irq=0',
        f'RX_BOUNDARY {owner} valid=8 zero=8 lt4=0 four=0 gt4=0 first_gt4=0 event=0 forwarded=0 '
        'unowned=0 no_content=8 ambiguous=0 irq=0',
        f'RX_LENGTH {owner} queried=8 returned_zero=8 unchanged=8 minus_four=0 other=0 first_raw=0 '
        'first_returned=0 event=0 nonzero=0 nonzero_event=0 irq=0',
        f'RXPD_SCOPE {owner} descriptors=9 missing=0 head=9 omitted=0 bins=1 overflow=0 irq=0',
        *(f'RXPD_HEAD n={e+1} event={e} index={e} status={32896 + (e == 2)} word=2' for e in range(9)),
        'RXPD_ERROR n=3 event=2 index=2 status=32897 word=2 count=1',
        'RX_NATIVE descriptors=9 errors=1 valid=8 missing_done=0 masked=1 irq=0',
        'RX_CUSTODY binds=1 offered=0 saturated=0',
        'RX_PHASE result=0 generation=1 group_ticks=80 event_step=1 descriptors=9 errors=1 bit0=1 '
        'missing_done=0 samples=4 saturated=0 first=3 last=3 first_event=2 last_event=2 irq=0',
        *(f'RX_PHASE_ROW i={e} n={e+1} event={e} scheduled={e} status={32896 + (e == 2)} '
          f'local=1 fine=0 remote={48820+e*80} remote_fine=20 window=80 ref=1 age_us=80 rx=0 rx_fine=0 irq=0'
          for e in range(4)),
        'RX_ERROR result=0 generation=1 seen=1 samples=1 omitted=0 irq=0',
        'RX_ERROR_ROW i=0 n=3 event=2 scheduled=2 status=32897 local=1 fine=0 remote=48980 remote_fine=20 '
        'window=80 ref=1 age_us=80 rx=0 rx_fine=0 irq=0',
        'RX_STATUS version=1 result=0 handle=3 generation=1 descriptors=9 errors=1 missing_done=0 '
        'bins=1 overflow=0 saturated=0 mask=15167 done=32768 irq=0',
        'RX_STATUS_BIN i=0 signature=32769 count=1 irq=0']
    return b'[AUDIOCTRL] BOOT\n' + raw + ''.join('[AUDIOPCM] '+r+'\n' for r in rows).encode()


def example_edges():
    edges = []
    for event, bits in ((0,'ffffff07801f0000c00f'), (12,'f99fe704003f0000c00f')):
        candidates = m.projections(int.from_bytes(bytes.fromhex(bits), 'little'))
        edges.append(dict(event=event, revision=1+len(edges), t_live=bits,
                          g_candidates={k:m.as_hex(v) for k,v in candidates.items()}))
    return edges


class MapReplay(unittest.TestCase):
    def test_table45_and_sed(self):
        self.assertEqual((m.RF[0], m.RF[20], m.RF[21], m.RF[75]), (1,21,23,77))
        self.assertEqual(m.as_hex(m.TWO_MHZ), 'aaaa4a55555555555505')
        self.assertEqual(m.TWO_MHZ.bit_count(), 37)
        self.assertEqual(m.native_sed_map(bytes.fromhex('54551555555555555515')).hex(),
                         m.as_hex(m.TWO_MHZ))

    def test_slot_prn_and_conditional_remap(self):
        self.assertEqual([m.prn(51560 + i*80, 36828) for i in (0,3,17)], [36572,5825,10993])
        self.assertEqual(m.prn(51560 + (1 << 16), 36828), 36572)
        full = int.from_bytes(bytes.fromhex('ffffff07801f0000c00f'), 'little')
        self.assertEqual(m.physical(36572, full), 16)
        self.assertEqual(m.physical(5825, full), 3)  # first physical 49 is unavailable
        self.assertEqual(m.physical(65535, 1 | 1 << 75), 75)
        with self.assertRaises(ValueError):
            m.physical(100, 0)

    def test_adjacent_including_halfword_crossings(self):
        self.assertEqual(example_edges()[1]['g_candidates'],
                         {'and':'a88a4204001500004005', 'merge':'aaaa4a05005500004005'})
        for i,j in ((20,19), (31,32), (47,48), (63,64), (75,74)):
            self.assertEqual(m.projections(1 << i), {'and':0, 'merge':1 << j})

    def test_follow_vs_hold_keeps_same_bit0_and_sparse_unknowns(self):
        samples = {e:dict(event=e, status=0x8081) for e in (6,12,13,95,127)}
        reports, direct = m.compare(51560, 36828, 139, example_edges(), samples, 104)
        self.assertEqual([r['event'] for r in direct], list(samples))
        self.assertEqual(reports['follow_and']['same_total'], 65)
        self.assertEqual(reports['hold_and']['same_total'], 36)
        self.assertEqual(reports['follow_merge']['same_total'], 43)
        self.assertEqual(reports['follow_and']['same_bit0'], list(samples))
        self.assertEqual(reports['hold_and']['same_bit0'], [6])
        self.assertEqual(reports['follow_and']['same_bit0_count_bounds'], [30,65])
        self.assertEqual(reports['hold_and']['same_bit0_count_bounds'], [1,36])
        self.assertEqual(reports['follow_merge']['same_clear'], [])
        self.assertEqual(direct[1]['revision'], 2)

    def test_tick_wrap(self):
        _, rows = m.compare(m.MASK - 19, 1, 2, example_edges(), {1:dict(status=0x8080)}, 0)
        self.assertEqual(rows[0]['g_tick'], 60)

    def test_consistent_trace_merges_literal_samples_once(self):
        out = m.replay(synthetic())
        self.assertEqual((out['events'], out['sampled'], out['unsampled'], out['bit0']), (9,9,0,1))
        self.assertEqual(len(out['event_samples'][2]['sources']), 4)
        self.assertEqual(out['event_samples'][2]['raw11'], 0)

    def test_rejects_truncated_conflicting_or_stale_trace(self):
        raw = synthetic()
        for old,new in [(b'overflow=0', b'overflow=1'), (b'truncated=0', b'truncated=1'),
                        (b'ordinal=7', b'ordinal=8'), (b'FIRST_PARENT_MAP', b'MISSING_PARENT_MAP'),
                        (b'revision=1 effective=48000 queued=', b'revision=1 effective=49500 queued='),
                        (b'bw_rx=1', b'bw_rx=0'), (b'sync0=', b'lost='),
                        (b'high=0 low=9', b'high=0 low=8'), (b'counter=5', b'counter=4'),
                        (b'event=1 scheduled=1 status=32896', b'event=1 scheduled=1 status=32912'),
                        (b'RXPD_HEAD n=1 event=0', b'RXPD_HEAD n=1 event=1'),
                        (b'RXPD_SCOPE version=1 result=0 generation=1', b'RXPD_SCOPE version=1 result=0 generation=2')]:
            self.assertIn(old, raw)
            with self.subTest(old=old), self.assertRaises(ValueError):
                m.replay(raw.replace(old,new,1))


if __name__ == '__main__':
    unittest.main()
