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


def dump(codes):
    n = len(codes)
    head = (f'[AUDIOPCM] RX_EVENT_TRACK version=1 generation=1 handle=3 cookie=5 first=0 '
            f'descriptors={n} kept={n} capacity=384 discontinuities=0 overflow=0 irq=0\r\n')
    return (head + ''.join(f'[AUDIOPCM] RX_EVENT_BLOCK offset={i} codes={codes[i:i+64]}\r\n'
                           for i in range(0, n, 64))).encode()


def with_dump(raw, block):
    suffix = b'[AUDIOPCM] RX_NATIVE '
    return raw.replace(suffix, block + suffix)


def stamp_fixture():
    raw = with_dump(synthetic(), dump('113111111'))
    lines = ['RX_STAMP_SCOPE version=1 result=0 generation=1 handle=3 descriptors=9 clean=8 '
             'sync=1 other=0 missing=0 sampled=5 overflow=0 irq=0']
    for e in range(5):
        tick = 48820 + e*80
        clocks = (f'local={tick+1} fine=20 remote={tick} remote_fine=20 window=80 '
                  f'ref={e+2} age_us=100 rx={tick+1} rx_fine=65')
        old = f'local=1 fine=0 remote={tick} remote_fine=20 window=80 ref=1 age_us=80 rx=0 rx_fine=0'
        raw = raw.replace(old.encode(), clocks.encode())
        lines.append(f'RX_STAMP_ROW i={e} n={e+1} event={e} scheduled={e} status={32896+(e==2)} '
                     f'{clocks} irq=0')
    block = ''.join('[AUDIOPCM] '+line+'\r\n' for line in lines).encode()
    return raw, block


def with_stamps(raw, block):
    tag = b'[AUDIOPCM] RX_STATUS '
    return raw.replace(tag, block+tag)


def vendor_trace(original):
    from test_channel_map_evidence import vendor_evidence
    pcm = original[original.index(b'[AUDIOPCM]'):]
    old, new = m.encode(0x123456, 0), m.encode(0x22b1c5, 0)
    pcm = pcm.replace(f'sync0={old & 65535} sync1={old >> 16}'.encode(),
                      f'sync0={new & 65535} sync1={new >> 16}'.encode())
    return b'[AUDIOCTRL] BOOT\n' + vendor_evidence() + pcm


BASE_PLAN = dict(vendor_child_map_version=1, vendor_rx_base_version=1)


def base_fixture():
    raw, stamps = stamp_fixture()
    header, *rows = stamps.splitlines(keepends=True)
    values = [(0,0), (17,18), (2,2), (3,3), (2**39-1,2**39-1)]
    pairs = [header]
    for e, (first, second) in enumerate(values):
        pairs.append(rows[e])
        pairs.append((f'[AUDIOPCM] RX_STAMP_BASE version=1 generation=1 handle=3 i={e} n={e+1} '
                      f'event={e} first={first} second={second} irq=0\r\n').encode())
    return vendor_trace(raw), stamps, pairs


class MapReplay(unittest.TestCase):
    def test_b2_centres_follow_the_group_lease_only_on_a_declared_candidate(self):
        from test_channel_map_evidence import b2_evidence, vendor_evidence
        raw, _, pairs = base_fixture()
        data = with_stamps(raw, b''.join(pairs)).replace(vendor_evidence(), b2_evidence())
        plan = dict(BASE_PLAN, vendor_b2_map_version=1, vendor_tx_pd_version=1)
        result = m.replay(data, **plan)
        initial, changed = result['timeline']
        self.assertNotEqual(initial['parent_sed'], changed['parent_sed'])
        self.assertEqual(initial['t_live'], changed['t_live'])
        self.assertIn('b2_centres', changed['t_consistent_with'])
        self.assertNotIn('and', changed['t_consistent_with'])
        self.assertEqual(result['models']['hold_and']['same_total'], 9)
        for key in plan:
            without = plan.copy()
            del without[key]
            with self.assertRaises(ValueError):
                m.replay(data, **without)
            for value in (None, True, 2, '1', 1.0):
                with self.assertRaises(ValueError):
                    m.replay(data, **dict(plan, **{key:value}))
        with self.assertRaises(ValueError):
            m.replay(data.replace(b'updates=0', b'updates=4'), **plan)

    def test_child_projection_requires_plan_and_uart(self):
        from test_channel_map_evidence import POLICY, CENTRES, FULL
        import tempfile
        from pathlib import Path
        import json
        original = synthetic()
        raw = vendor_trace(original)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory/m.UART).parent.mkdir()
            (directory/m.UART).write_bytes(raw)
            self.assertFalse(m.window(directory)['replayable'])
            for version in (True, 2, None, '1', 1):
                (directory/'plan.json').write_text(json.dumps(dict(vendor_child_map_version=version)))
                result = m.window(directory)
                if type(version) is not int or version != 1:
                    self.assertFalse(result['replayable'])
            self.assertTrue(result['replayable'], result)
            self.assertEqual(result['timeline'][0]['t_consistent_with'], ['and'])
            for bad in (raw.replace(POLICY,b''), raw.replace(CENTRES.encode(),FULL.encode()), original):
                (directory/m.UART).write_bytes(bad)
                self.assertFalse(m.window(directory)['replayable'])

    def test_base_double_reads_only_report_raw_agreement(self):
        raw, stamps, pairs = base_fixture()
        old = m.replay(with_stamps(raw, stamps), vendor_child_map_version=1, require_rx_stamps=True)
        new = m.replay(with_stamps(raw, b''.join(pairs)), **BASE_PLAN)
        report = new['rx_stamps'].pop('base_reads')
        self.assertEqual(new, old)
        self.assertEqual((report['version'], report['generation'], report['handle']), (1,1,3))
        self.assertEqual((report['sampled'], report['mismatches']), (5,1))
        self.assertEqual([r['stable_raw'] for r in report['rows']], [0,None,2,3,2**39-1])
        self.assertEqual(report['rows'][1], dict(i=1,n=2,event=1,first=17,second=18,stable_raw=None))

    def test_base_requires_declared_child_and_all_selected_stamps(self):
        import tempfile
        from pathlib import Path
        import json
        raw, stamps, pairs = base_fixture()
        data = with_stamps(raw, b''.join(pairs))
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory/m.UART).parent.mkdir()
            (directory/m.UART).write_bytes(data)
            for plan in ({}, dict(vendor_rx_base_version=1), dict(vendor_child_map_version=1),
                         *(dict(BASE_PLAN, vendor_rx_base_version=v) for v in (True,0,None,2,'1',1.0))):
                (directory/'plan.json').write_text(json.dumps(plan))
                self.assertFalse(m.window(directory)['replayable'], plan)
            (directory/'plan.json').write_text(json.dumps(BASE_PLAN))
            report = m.window(directory)
            self.assertTrue(report['replayable'], report)
            self.assertEqual(report['rx_stamps']['base_reads']['mismatches'], 1)
        for bad in (raw, with_stamps(raw, stamps), with_stamps(raw, b''.join(pairs[2::2]))):
            with self.assertRaises(ValueError):
                m.replay(bad, **BASE_PLAN)
        legacy, block = stamp_fixture()
        with self.assertRaisesRegex(ValueError, 'declaration mismatch'):
            m.replay(with_stamps(legacy, block+pairs[2]))

    def test_base_order_identity_shape_and_39bit_extent(self):
        raw, _, pairs = base_fixture()
        block = b''.join(pairs)
        first = pairs[2]
        for bad in (block+first, block[:-1], block.replace(first,b''), block.replace(first,first*2),
                    block.replace(first,pairs[4]), block.replace(pairs[1]+first,first+pairs[1]),
                    block.replace(first,b'other\r\n'+first)):
            with self.assertRaises(ValueError):
                m.replay(with_stamps(raw,bad), **BASE_PLAN)
        for old,new in ((b'version=1',b'version=2'),(b'generation=1',b'generation=2'),(b'handle=3',b'handle=2'),
                        (b'i=0',b'i=1'),(b'n=1 event',b'n=2 event'),(b'event=0',b'event=1'),
                        (b'first=0',b'first=549755813888'),(b'second=0',b'second=549755813888'),
                        (b'first=0',b'first=-1'),(b'second=0',b'second=00'),(b'irq=0',b'irq=1'),
                        (b'irq=0',b'irq=0 irq=0'),(b'\r\n',b'\n')):
            self.assertIn(old, first)
            with self.subTest(new=new), self.assertRaises(ValueError):
                m.replay(with_stamps(raw, block.replace(first,first.replace(old,new))), **BASE_PLAN)

    def test_opt_in_stamps_and_separate_sparse_phase(self):
        raw, block = stamp_fixture()
        old = m.replay(raw)
        self.assertNotIn('rx_stamps', old)
        self.assertEqual(m.replay(with_stamps(raw, block)), old)
        sparse = m.replay(raw, rx_stamps=True)
        ref = sparse.pop('rx_stamps')
        self.assertEqual(sparse, old)
        self.assertEqual((ref['mode'], len(ref['rows']), ref['complete_selection']), ('sparse_phase', 4, False))
        with self.assertRaisesRegex(ValueError, 'missing RX stamp'):
            m.replay(raw, require_rx_stamps=True)
        with self.assertRaisesRegex(ValueError, 'missing RX event track'):
            m.replay(synthetic(), rx_stamps=True)
        report = m.replay(with_stamps(raw, block), require_rx_stamps=True)
        stamps = report.pop('rx_stamps')
        self.assertEqual(report, old)
        self.assertEqual((stamps['mode'], stamps['complete_selection']), ('class_sampled', True))
        self.assertEqual(stamps['by_class']['clean']['usable'], 4)
        self.assertEqual(stamps['by_class']['sync']['usable'], 0)
        self.assertIsNone(stamps['rows'][2]['offset_us'])
        self.assertEqual(stamps['rows'][0]['offset_us'], 40)

    def test_stamp_scope_and_same_event_clocks_fail_closed(self):
        raw, block = stamp_fixture()
        lines = block.splitlines(keepends=True)
        for bad in (block+block, block[:-1], block.replace(b'\r\n', b'\n'), b''.join(lines[1:]),
                    b''.join(lines[:-1]), lines[0]+b'other\r\n'+b''.join(lines[1:])):
            with self.assertRaises(ValueError):
                m.replay(with_stamps(raw, bad), rx_stamps=True)
        for old,new in ((b'handle=3',b'handle=4'), (b'generation=1', b'generation=2'),
                        (b'clean=8',b'clean=7'), (b'overflow=0',b'overflow=1'), (b'missing=0',b'missing=1'),
                        (b'i=1 n=2',b'i=1 n=3'), (b'event=1 scheduled=1',b'event=1 scheduled=2'),
                        (b'status=32896',b'status=32768'), (b'rx_fine=65',b'rx_fine=64'),
                        (b'local=49141',b'local=49142'), (b'ref=6',b'ref=0'), (b'irq=0',b'irq=1')):
            self.assertIn(old,block)
            with self.subTest(new=new), self.assertRaises(ValueError):
                m.replay(with_stamps(raw,block.replace(old,new,1)), rx_stamps=True)

    def test_stamp_class_cadence_priority_and_nonwrapping_overflow(self):
        track = dict(codes='1'*5+'3'*3+'4'*160, legend={'1':{}, '3':dict(signature=0x8011),
                                                     '4':dict(signature=0x8010, raw11=324)})
        classes, counts, selected, overflow = m.stamp_selection(track)
        self.assertEqual(counts, dict(clean=5, sync=3, other=160))
        self.assertEqual((len(classes), len(selected), overflow), (168,24,6))
        self.assertEqual(selected, [0,1,2,3,5,6,8,9,10,11]+list(range(15,120,8)))

    def test_other_stamp_rows_with_proven_overflow_keep_only_prefix(self):
        track = dict(codes='4'*168, legend={'4':dict(signature=0x8010, raw11=324)})
        events = [0,1,2,3]+list(range(7,160,8))
        fields = ['RX_ERROR_ROW i=3', 'RX_STAMP_SCOPE version=1 result=0 generation=1 handle=3 descriptors=168 '
                  'clean=0 sync=0 other=168 missing=0 sampled=24 overflow=1 irq=0']
        for i,e in enumerate(events):
            tick = 50000+80*e
            fields.append(f'RX_STAMP_ROW i={i} n={e+1} event={e} scheduled={e} status=32976 '
                          f'local={tick} fine=91 remote={tick-2} remote_fine=105 window=80 '
                          f'ref={e+2} age_us=100 rx={tick} rx_fine=16 irq=0')
        raw = ''.join('[AUDIOPCM] '+s+'\r\n' for s in fields+['RX_STATUS version=1']).encode()
        maps = dict(plan=dict(anchor=50000, reservation=3750), startup=[], before_changes=[],
                    changes=[], current=dict(counter=167))
        def read(data, required=False):
            return m.rx_stamp_report(data,track,dict(generation=1,handle=3),maps,[],[dict(event=167)],{},required)
        out = read(raw)
        self.assertFalse(out['complete_selection'])
        self.assertEqual(out['overflow'], 1)
        self.assertEqual([r['event'] for r in out['rows']], events)
        other = out['by_class']['other']
        self.assertEqual(other['timing_use'], {'conditional':24})
        self.assertEqual((other['rx_timestamp_valid'],other['residual_min_us'],other['offset_span_us']), (0,-2,0))
        self.assertTrue(all(r['bin_raw11']==324 for r in out['rows']))
        with self.assertRaisesRegex(ValueError, 'overflow'):
            read(raw, True)
        with self.assertRaisesRegex(ValueError, 'class conflict'):
            read(raw.replace(b'status=32976',b'status=32897',1))

    def test_error_clock_is_conditional_only_and_fine_rolls_over(self):
        row = dict(event=95, local=77180, fine=91, remote=57558, remote_fine=105, rx=77180, rx_fine=16)
        result = m.stamp_time(row, 'other', 49960, 3750)
        self.assertEqual((result['offset_us'], result['expected_us'], result['residual_us']), (18,20,-2))
        self.assertEqual(result['timing_use'], 'conditional')
        self.assertFalse(result['rx_timestamp_valid'])
        for change in (dict(rx=0,rx_fine=0),dict(rx_fine=126),dict(rx=77179),dict(rx=77250)):
            bad = m.stamp_time(dict(row,**change), 'other', 49960, 3750)
            self.assertEqual(bad['timing_use'], 'unusable')
            self.assertIsNone(bad['residual_us'])
        wrap = dict(event=1, local=m.MASK, fine=85, remote=m.MASK-1, remote_fine=85,
                    rx=m.MASK, rx_fine=0)
        result = m.stamp_time(wrap, 'clean', m.MASK-79, 3750)
        self.assertEqual((result['offset_us'], result['expected_us'], result['residual_us']), (40,40,0))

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

    def test_explanations_need_complete_classes_and_preserve_direct_samples(self):
        with self.assertRaisesRegex(ValueError, 'missing RX event track'):
            m.replay(synthetic(), explain_events=True)
        raw = with_dump(synthetic(), dump('113111111'))
        new = m.replay(raw, explain_events=True)
        extra = new.pop('channel_diagnostics')
        self.assertEqual(new, m.replay(raw))
        self.assertEqual([r['code'] for r in extra['predictions']], list('113111111'))
        for sample, row in zip(new['event_samples'], extra['predictions']):
            self.assertTrue(row['literal_sample'])
            self.assertEqual(row['g_rf'], sample['g_rf'])
            self.assertEqual(row['t_rf'], sample['t_rf'])
            self.assertNotIn('status', row)
            self.assertNotIn('raw11', row)

    def test_remap_uses_eligible_list_and_tracks_each_change(self):
        edges = example_edges()
        # Neither code index nor an odd centre by itself denotes an error type.
        track = dict(codes='4'+'3'*12, legend={'3':dict(signature=0x8010), '4':dict(signature=0x8001)})
        predictions = []
        m.compare(51560, 36828, 13, edges, {}, 1, track, predictions=predictions)
        self.assertEqual((predictions[0]['initial_rf'], predictions[0]['t_rf'],
                          predictions[0]['t_2mhz_rf']), (17,17,24))
        self.assertFalse(predictions[0]['literal_sample'])
        self.assertEqual((predictions[11]['revision'], predictions[12]['revision']), (1,2))
        self.assertEqual((predictions[12]['g_rf']['follow_and'], predictions[12]['g_rf']['hold_and']),
                         (42,28))
        for r in predictions:
            live = int.from_bytes(bytes.fromhex(edges[r['revision']-1]['t_live']), 'little')
            available = [rf for i,rf in enumerate(m.RF) if rf%2 == 0 and (live >> i) & 1]
            expected = (r['initial_rf'] if r['initial_rf'] in available
                        else available[r['prn'] * len(available) // 65536])
            self.assertEqual(r['t_2mhz_rf'], expected)
        extra = m.explain(predictions, track['legend'])
        self.assertEqual(extra['sed_only_ineligible']['bit0'], 1)
        self.assertEqual(extra['t_2mhz_models']['follow_and']['same']['total'], 13)
        self.assertEqual(extra['four_distinct_g'], [])

    def test_revision_split_keeps_first_map_and_counts_full_track(self):
        edges = example_edges()[:2]
        for i, edge in enumerate(edges):
            edge['effective'] = 65535+i
        legend = {'1': dict(kind='clean_zero'), '3': dict(signature=0x8010),
                  '4': dict(signature=0x8001)}
        track = dict(codes='13'+'4'*11, legend=legend)
        predictions = []
        m.compare(51560, 36828, 13, edges, {}, 11, track, predictions=predictions)
        a, b = m.revision_counts(predictions, legend, edges)
        self.assertEqual((a['first'], a['last'], b['first'], b['last']), (0, 11, 12, 12))
        self.assertEqual(a['observed'], dict(total=12, counts={'1':1, '3':1, '4':10}, bit0=10))
        self.assertEqual(b['t_2mhz_models']['hold_and']['different']['bit0'], 1)
        self.assertEqual(b['t_2mhz_models']['follow_and']['same']['bit0'], 1)
        self.assertEqual(b['t_2mhz_models']['hold_and']['same']['total'], 0)
        for bad in (edges[::-1], edges + edges[-1:], edges[:1], [edges[0], dict(edges[1], event=13)]):
            with self.assertRaises(ValueError):
                m.revision_counts(predictions, legend, bad)

    def test_revision_window_requires_track_and_preserves_default(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory/m.UART).parent.mkdir()
            (directory/m.UART).write_bytes(synthetic())
            self.assertFalse(m.window(directory, by_revision=True)['replayable'])
            (directory/m.UART).write_bytes(with_dump(synthetic(), dump('113111111')))
            report = m.window(directory, by_revision=True)
            self.assertTrue(report['replayable'], report)
            part, = report['channel_diagnostics'].pop('by_revision')
            self.assertEqual(part['observed']['total'], 9)
            self.assertEqual(part['t_2mhz_models'], report['channel_diagnostics']['t_2mhz_models'])
            self.assertEqual(report, m.window(directory, explain_events=True))

    def test_even_remapped_centre_can_change_when_table_shrinks(self):
        # Initial RF17 unavailable. PRN 36572 selects index 2 of four, or 1 of two.
        edges = example_edges()[:1]
        edges[0]['t_live'] = m.as_hex(sum(1 << i for i in (0,2,3,5)))
        predictions = []
        m.compare(51560, 36828, 1, edges, {}, 0, dict(codes='1', legend={'1':{}}),
                  predictions=predictions)
        self.assertEqual((predictions[0]['t_rf'], predictions[0]['t_2mhz_rf']), (4,6))
        self.assertTrue(predictions[0]['t_sed_only_eligible'])

    def test_consistent_trace_merges_literal_samples_once(self):
        out = m.replay(synthetic())
        self.assertEqual((out['events'], out['sampled'], out['unsampled'], out['bit0']), (9,9,0,1))
        self.assertEqual(len(out['event_samples'][2]['sources']), 4)
        self.assertEqual(out['event_samples'][2]['raw11'], 0)

    def test_track_is_optional_only_for_historical_images(self):
        raw = synthetic()
        old = m.replay(raw)
        self.assertNotIn('event_track', old)
        with self.assertRaisesRegex(ValueError, 'missing RX event track'):
            m.replay(raw, require_event_track=True)
        checked = m.replay(with_dump(raw, dump('113111111')), require_event_track=True)
        self.assertEqual(checked.pop('event_track')['codes'], '113111111')
        for model in checked['models'].values():
            bins = model.pop('by_event_class')
            self.assertEqual(sum(bins['same']['counts'].values()), model['same_total'])
            self.assertEqual(sum(r['bit0'] for r in bins.values()), 1)
            self.assertEqual(sum(r['signature_8010'] for r in bins.values()), 0)
        self.assertEqual(checked, old)

    def test_header_identity_and_block_integrity_do_not_fall_back_to_old_format(self):
        raw = synthetic()
        block = dump('113111111')
        head, row = block.splitlines(keepends=True)
        for bad in (row, head, row+head, block+row, head+block, head+b'other\n'+row,
                    block[:-3]+b'\n', block[:-2]+b'1\n'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                m.replay(with_dump(raw, bad))
        for old, new in ((b'version=1', b'version=2'), (b'generation=1', b'generation=2'),
                         (b'handle=3', b'handle=4'), (b'cookie=5', b'cookie=0'), (b'first=0', b'first=1'),
                         (b'descriptors=9', b'descriptors=8'), (b'kept=9', b'kept=8'),
                         (b'capacity=384', b'capacity=128'), (b'discontinuities=0', b'discontinuities=1'),
                         (b'overflow=0', b'overflow=1'), (b'irq=0', b'irq=1'), (b'irq=0', b'irq=0 irq=0'),
                         (b'offset=0', b'offset=1'), (b'codes=113', b'codes=131'),
                         (b'codes=113', b'codes=013'), (b'codes=113', b'codes=213'),
                         (b'codes=113', b'codes=A13'), (b'codes=113', b'codes=413')):
            self.assertIn(old, block)
            with self.subTest(new=new), self.assertRaises(ValueError):
                m.replay(with_dump(raw, block.replace(old, new, 1)))

    def test_block_boundaries(self):
        raw = synthetic()
        for n in (64, 65, 128, 135, 384, 385):
            scope = dict(generation=1, handle=3, cookie=5, descriptors=n)
            data = dump('1'*n)
            if n <= 384:
                self.assertEqual(m.track_codes(with_dump(raw, data), scope, True), '1'*n)
            else:
                with self.assertRaises(ValueError):
                    m.track_codes(with_dump(raw, data), scope, True)
        scope['descriptors'] = 135
        a, b, c, d = dump('1'*135).splitlines(keepends=True)
        for bad in (a+b+d, a+c+b+d, a+b+b+d, a+b+c+d+d, a+b+c+d.replace(b'128', b'127')):
            with self.assertRaises(ValueError):
                m.track_codes(with_dump(raw, bad), scope, False)

    def test_classes_and_histogram_agree_without_manufacturing_raw_words(self):
        # Directly exercise the join after sparse validation. Events 6 and
        # 8 are known phase/error samples with no retained length word.
        codes = '12345153454'
        rows = dict(RX_BOUNDARY=[dict(cookie=5, zero=2, valid=3, gt4=1, event=1)],
                    RX_PHASE=[dict(first=3, first_event=2, last=11, last_event=10)],
                    RX_LENGTH=[dict(queried=3, event=0, first_raw=0, nonzero=320, nonzero_event=1)],
                    RXPD_ERROR=[dict(event=2, signature=0x8001, raw11=0, count=2),
                                dict(event=3, signature=0x8010, raw11=324, count=3),
                                dict(event=4, signature=0x8010, raw11=0, count=3)],
                    RX_ERROR_ROW=[dict(event=e) for e in (2,3,4,6)])
        samples = {0:dict(status=0x8080, raw11=0), 1:dict(status=0x8080, raw11=324),
                   6:dict(status=0x80d0), 8:dict(status=0x80d0)}
        track = m.event_track(codes, rows, samples)
        self.assertEqual(track['legend']['4']['raw11'], 324)
        self.assertEqual(track['legend']['5']['raw11'], 0)
        models, direct = m.compare(51560, 36828, len(codes), example_edges(), samples, 2, track)
        self.assertEqual(len(direct), 4)
        self.assertNotIn('raw11', direct[-1])
        for report in models.values():
            bins = report['by_event_class']
            self.assertEqual(sum(r['bit0'] for r in bins.values()), 2)
            self.assertEqual(sum(r['signature_8010'] for r in bins.values()), 6)
            self.assertEqual(sum(bins['different']['counts'].values()), len(codes)-report['same_total'])
        for i, j in ((0,1), (5,6), (5,10), (6,7), (3,4)):
            swapped = list(codes)
            swapped[i], swapped[j] = swapped[j], swapped[i]
            with self.subTest(swap=(i,j)), self.assertRaises(ValueError):
                m.event_track(''.join(swapped), rows, samples)
        for event, raw11 in ((1,0), (6,324)):
            with self.assertRaises(ValueError):
                m.event_track(codes, rows, {**samples, event:dict(samples[event],raw11=raw11)})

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
