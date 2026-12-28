"""Synthetic EO01 fixtures, plus sealed RX_LABEL with explicitly synthetic extras."""
import copy
import hashlib
import struct
import unittest

import early_owner as eo
import member_history as h
from syncword_reference import encode


class EarlyOwnerTest(unittest.TestCase):
    def setUp(self):
        self.b = dict(g_generation=9, g_connection=1, g_local_group=0, g_handle=0xa2,
                      external_set=8, label=0, member_slot=0, pid='55b024', instant=(1 << 30)-1000)
        self.lead = dict(generation=9, conn=1, member=0xa2, begin=1000000, due=1400000, complete=True)
        self.fg = dict(generation=9, conn=1, member=0xa2, source_begin=1400000, source_end=1440000,
                       generated=4, accepted=4, tx_indices=[0, 1, 2, 3], first_generated=1400100)
        group = dict(points=[dict(point=0, valid=True, accepted=0, begin_us=1000100,
                                  end_us=1000200, child_sync=encode(int(self.b['pid'], 16), 0))])
        anchor = self.read(10)
        history = (h.HEADER.pack(9, 1) + h.POINT.pack(1001000, 1001020, 0, 1) + anchor*2)
        self.history = h.member_history(history.ljust(7400, b'\0'), self.b, group, self.lead, self.fg)
        self.raw = bytearray(eo.SIZE)
        eo.HEADER.pack_into(self.raw, 0, 0x31304f45, 1, eo.SIZE, 9, 1, 0xa2, 255, 0)
        for i in range(8):
            self.set_point(i)

    def read(self, event, slots=(), **kw):
        d = dict.fromkeys(h.NAMES, 0)
        d.update(event=event, starts=event, code9=event, clean=event, window=3,
                 scheduled=(self.b['instant']+80*event) & h.MASK)
        d.update(kw)
        return h.READ.pack(*d.values(), *slots, *([0]*(16-len(slots))))

    def set_point(self, i, *, event=None, begin=None, end=None, accepted=None, valid=1,
                  first=None, last=None, queue=None, queue_last=None, **kw):
        if event is None:
            event = 12+i if i < 6 else 46+i
        if begin is None:
            begin = (1021000+i*10000) if i < 6 else (1420100+(i-6)*10000)
        if end is None:
            end = begin+50
        if accepted is None:
            accepted = 0 if i < 6 else i-3
        a = first or self.read(event, **kw)
        q = queue or (max(i-5, 0), int(i == 6), 0)
        off = 32+176*i
        self.raw[off:off+176] = (h.POINT.pack(begin, end, accepted, valid) + a + (last or a)
                                 + eo.QUEUE.pack(*q) + eo.QUEUE.pack(*(queue_last or q)))

    def replay(self):
        return eo.early_owner(self.raw, self.b, self.history, self.lead, self.fg)

    def test_fixed_layout_and_two_separate_phases(self):
        self.assertEqual((eo.HEADER.size, eo.STRIDE, eo.SIZE), (32, 176, 1440))
        original = copy.deepcopy((self.raw, self.history, self.fg, self.lead))
        r = self.replay()
        self.assertEqual(original, (self.raw, self.history, self.fg, self.lead))
        self.assertTrue(r['bound'] and r['interval_coverage'])
        self.assertEqual((r['stable_points'], r['usable_intervals']), (8, 6))
        self.assertEqual([p['event_if_serial'] for p in r['points']], [None,12,13,14,15,16,None,52])
        self.assertIsNone(r['points'][6]['observed_delta'])
        self.assertEqual(r['points'][7]['nonempty_head_delta'], 1)
        self.assertEqual(r['points'][7]['deadline_us'], 1440000)
        self.assertEqual(r['points'][1]['classification'], 'clean_no_nonempty_increment')
        self.assertFalse(r['clean_nonempty_observed'])

    def test_no_attempt_and_structural_errors(self):
        empty = eo.early_owner(bytes(1440), None, None, None, None)
        self.assertFalse(empty['bound'] or empty['initialized'] or empty['interval_coverage'])
        self.assertIsNone(empty['clean_nonempty_observed'])
        self.assertIsNone(empty['unresolved_other'])
        self.assertEqual(empty['missing'], 255)
        for raw in (self.raw[1:], self.raw+b'\0'):
            with self.assertRaises(ValueError):
                eo.early_owner(raw, self.b, self.history, self.lead, self.fg)
        for off, value in ((0, 0), (4, 2), (8, 1439), (12, 10), (16, 2), (20, 0xa3),
                           (24, 0), (24, 256), (24, 254), (28, 256), (28, 1), (52, 0), (52, 2)):
            with self.subTest(off=off, value=value), self.assertRaises(ValueError):
                raw = self.raw.copy()
                struct.pack_into('<I', raw, off, value)
                eo.early_owner(raw, self.b, self.history, self.lead, self.fg)
        for off in (32+171, 32+175):
            with self.assertRaises(ValueError):
                raw = self.raw.copy()
                raw[off] = 1
                eo.early_owner(raw, self.b, self.history, self.lead, self.fg)

    def test_unbound_history_and_changed_identity(self):
        self.history['bound'] = False
        r = self.replay()
        self.assertFalse(r['bound'] or r['stable_points'] or r['usable_intervals'])
        self.history['bound'] = True
        for obj, key in ((self.b, 'member_slot'), (self.b, 'external_set'), (self.fg, 'generation'),
                         (self.lead, 'conn'), (self.history, 'generation')):
            old = obj[key]
            obj[key] += 1
            with self.assertRaises(ValueError):
                self.replay()
            obj[key] = old
        self.b['instant'] += 1
        self.assertFalse(self.replay()['bound'])

    def test_missing_invalid_and_different_reads_are_never_bridged(self):
        self.raw[24] &= ~(1 << 1)
        self.raw[208:384] = bytes(176)
        self.raw[28] |= 1 << 3
        self.set_point(3, valid=0)
        self.set_point(5, last=self.read(18))
        self.set_point(6, queue_last=(1,0,0))
        r = self.replay()
        self.assertEqual((r['missing'], r['invalid']), (2, 8))
        self.assertEqual(r['usable_intervals'], 0)
        self.assertFalse(r['interval_coverage'])
        self.assertEqual(r['points'][1]['statistics_issue'], 'not sampled')
        self.assertEqual(r['points'][3]['statistics_issue'], 'owner or guard invalid')
        self.assertEqual(r['points'][5]['last']['event'], 18)
        self.assertNotEqual(r['points'][6]['queue_first'], r['points'][6]['queue_last'])
        self.assertTrue(all(p['counts_delta'] is None for p in r['points']))

    def test_later_history_rejects_conflict_without_filling_gaps(self):
        right = h._read(self.read(18), 0)
        marker = dict(self.history['points'][0], point=1, begin_us=1081000, end_us=1081020,
                      first=right, last=right)
        self.history['points'].append(marker)
        self.history['used'] = 2
        self.assertEqual(self.replay()['usable_intervals'], 6)
        self.set_point(2, clean_nonempty=1, last_nonzero=320)
        self.set_point(3, event=19)
        r = self.replay()
        self.assertEqual(r['points'][2]['statistics_issue'], 'legacy history conflict')
        self.assertEqual(r['points'][3]['statistics_issue'], 'legacy history conflict')
        self.assertFalse(r['clean_nonempty_observed'])
        self.assertEqual(r['usable_intervals'], 3)
        self.assertIsNone(r['points'][4]['counts_delta'])

    def test_cursor_wrap_or_unchanged_storage_cannot_name_last_slot(self):
        slots = [0x10]*16
        self.set_point(6, clean=20, other=32, cursor=15, slots=slots)
        self.set_point(7, clean=20, other=33, cursor=0, slots=slots)
        p = self.replay()['points'][7]
        self.assertEqual(p['classification'], 'rejected_other')
        self.assertEqual(p['committed'], [])
        self.assertEqual(p['unresolved_other'], 1)
        self.set_point(1, clean=12, other=1, cursor=3, slots=[0x10]*3)
        self.assertFalse(self.replay()['points'][1]['statistics_valid'])

    def test_elapsed_window_and_guard_margins(self):
        self.set_point(0, begin=1020999)
        self.set_point(1, begin=1036000)
        self.set_point(2, begin=1045900, end=1046000)
        self.set_point(3, begin=1055998, end=1055999)
        self.set_point(4, accepted=1)
        self.set_point(5, begin=1071000, end=1071000)
        self.set_point(6, begin=1425000, end=1428000)
        self.set_point(7, begin=1435001)
        points = self.replay()['points']
        self.assertEqual([i for i, p in enumerate(points) if p['statistics_valid']], [3, 6])
        self.set_point(6, end=1428001)
        self.assertFalse(self.replay()['points'][6]['statistics_valid'])

    def test_source_skips_change_deadlines_and_can_break_pair(self):
        self.fg.update(tx_indices=[0, 1, 3, 4], source_end=1460000)
        self.assertFalse(self.replay()['points'][6]['statistics_valid'])
        self.set_point(6, begin=1431000)
        self.set_point(7, begin=1441000)
        p = self.replay()['points'][7]
        self.assertEqual((p['source_index'], p['deadline_us'], p['delta_issue']), (4, 1450000, None))
        self.fg.update(tx_indices=[0, 1, 3, 5])
        self.set_point(7, begin=1451000)
        p = self.replay()['points'][7]
        self.assertTrue(p['statistics_valid'])
        self.assertIsNone(p['event_if_serial'])
        for bad in (dict(tx_indices=[0,1,1,5]), dict(accepted=5), dict(generated=3),
                    dict(first_generated=1410010), dict(source_end=1430999)):
            with self.subTest(bad=bad):
                fg = dict(self.fg, **bad)
                r = eo.early_owner(self.raw, self.b, self.history, self.lead, fg)
                self.assertFalse(r['points'][6]['statistics_valid'])

    def test_clean_nonempty_and_bit0_are_distinct(self):
        self.set_point(1, clean_nonempty=1, last_nonzero=320)
        self.set_point(2, clean=13, bit0=1, clean_nonempty=1, last_nonzero=320)
        self.set_point(3, clean=14, bit0=1, clean_nonempty=1, last_nonzero=321)
        r = self.replay()
        self.assertTrue(r['clean_nonempty_observed'])
        a, b, c = r['points'][1:4]
        self.assertEqual(a['classification'], 'clean_nonempty')
        self.assertEqual(b['classification'], 'rejected_bit0')
        self.assertEqual(b['committed'], [])
        self.assertIsNone(c['classification'])
        self.assertIsNone(c['counts_delta'])

    def test_open_start_preserves_cumulative_evidence_without_naming_event(self):
        self.set_point(1, starts=14, clean_nonempty=1, last_nonzero=320)
        r = self.replay()
        self.assertTrue(r['clean_nonempty_observed'])
        self.assertEqual(r['points'][1]['observed_delta']['clean_nonempty'], 1)
        self.assertIsNone(r['points'][1]['event_if_serial'])
        self.set_point(1, clean=14, clean_nonempty=14, last_nonzero=320)
        self.assertFalse(self.replay()['clean_nonempty_observed'])

    def test_single_other_does_not_publish_newest_slot(self):
        self.set_point(1, clean=12, other=1, cursor=1, slots=[0x10])
        r = self.replay()
        p = r['points'][1]
        self.assertEqual(p['classification'], 'rejected_other')
        self.assertEqual(p['unresolved_other'], 1)
        self.assertFalse(p['committed'] or r['interval_coverage'])
        self.set_point(1, clean=12, other=1, cursor=2, slots=[0x50, 8])
        p = self.replay()['points'][1]
        self.assertEqual(p['committed'], [dict(slot=0, stored=0x50, branch=0x10)])
        self.assertIsNone(p['mask_issue'])
        self.assertEqual(p['unresolved_other'], 0)

    def test_unpublished_invalid_bit5_and_non_native_masks(self):
        for value, bit5 in ((0,0), (1,0), (0x40,0), (0x8010,0), (32,0), (16,1)):
            with self.subTest(value=value):
                self.set_point(1, clean=12, other=1, bit5=bit5, cursor=2, slots=[value, 8])
                p = self.replay()['points'][1]
                self.assertFalse(p['committed'])
                self.assertTrue(p['mask_issue'])
        self.set_point(1, clean=12, other=1, bit5=1, cursor=2, slots=[32])
        p = self.replay()['points'][1]
        self.assertEqual(p['counts_delta']['rejected_other'], 1)
        self.assertEqual(p['counts_delta']['rejected_other_bit5'], 1)
        self.assertEqual(p['committed'][0]['branch'], 32)

    def test_open_edges_gaps_or_counter_inconsistency(self):
        for change in (dict(event=14), dict(starts=14), dict(clean=12), dict(code9=12),
                       dict(code67=1), dict(removed=1), dict(code8=1), dict(insert_failed=1),
                       dict(queue=(2,0,0)), dict(last_nonzero=320), dict(clean_nonempty=1),
                       dict(window=4), dict(route=1), dict(cursor=16), dict(scheduled=0),
                       dict(bit5=1), dict(clean=11, bit0=2)):
            with self.subTest(change=change):
                self.set_point(1, **change)
                p = self.replay()['points'][1]
                self.assertIsNone(p['classification'])
                self.assertIsNone(p['event_if_serial'])
                self.assertIsNone(p['nonempty_head_delta'])
                self.assertTrue(p['delta_issue'])
        self.set_point(6, queue=(2,0,0))
        self.set_point(7, queue=(1,0,0))
        p = self.replay()['points'][7]
        self.assertEqual(p['observed_heads_delta'], -1)
        self.assertIsNone(p['nonempty_head_delta'])


class PeerJoinTest(unittest.TestCase):
    """The 46 original objects and UART are real. Neither extra object was captured."""

    @classmethod
    def setUpClass(cls):
        import media_observe as o
        import test_member_events
        root = o.ART/'hi3372-rx-label-20261228'
        if not root.is_dir():
            raise unittest.SkipTest('sealed RX_LABEL fixture unavailable')
        manifest = (root/'SHA256SUMS').read_bytes()
        if hashlib.sha256(manifest).hexdigest() != '288dd184f701f55f8b258196d9e3b9f7a610534cd872253140e78b431734c2d4':
            raise ValueError('different RX_LABEL manifest')
        hashes = dict(reversed(line.split('  ', 1)) for line in manifest.decode().splitlines())

        def sealed(name):
            data = (root/name).read_bytes()
            if hashlib.sha256(data).hexdigest() != hashes['./'+name]:
                raise ValueError('changed fixture '+name)
            return data

        layout = o.layout()
        cls.objects = {k: sealed('observed-3372/'+k+'.bin') for k in layout}
        if len(layout) != 46 or any(len(v) != layout[k][2] for k, v in cls.objects.items()):
            raise ValueError('unexpected legacy object set')
        sealed('observe/result.json')
        uart, offset, _ = o.t_window(root)
        if uart != sealed('observe/23121309.uart.bin'):
            raise ValueError('different UART')
        cls.active = uart[offset:]
        cls.local = o.local_media(cls.objects.__getitem__)
        cls.joined = o.join_media(cls.objects.__getitem__, cls.active, cls.local, ac2=True)
        fixture = test_member_events.MemberEventsTest()
        fixture.setUp()
        cls.synthetic_events = bytes(fixture.raw)
        cls.synthetic_early = cls._synthetic_pair()

    @classmethod
    def _synthetic_pair(cls):
        # Two invented clean samples. Never derive RF or trial results from them.
        b = cls.joined['binding']
        anchor = cls.joined['member_history']['points'][0]
        data = bytearray(eo.SIZE)
        eo.HEADER.pack_into(data, 0, 0x31304f45, 1, eo.SIZE, b['g_generation'], 1, 0xa2, 3, 0)
        for i in (0, 1):
            at = anchor['begin_us'] + (i+2)*10000
            event = 12+i
            x = dict(anchor['first'], event=event, starts=event, code9=event, clean=event-1,
                     scheduled=(b['instant']+80*event) & h.MASK)
            r = h.READ.pack(*(x[k] for k in h.NAMES), *x['slots'])
            off = eo.HEADER.size+i*eo.STRIDE
            data[off:off+h.STRIDE] = h.POINT.pack(at, at+50, 0, 1)+2*r
        return bytes(data)

    def setUp(self):
        self.inputs = dict(self.objects, **{'member-events': self.synthetic_events,
                                           'early-owner': self.synthetic_early})

    def join(self, *, local=None, joined=None, uart=None):
        return eo.observe_peer(self.inputs.__getitem__, self.active if uart is None else uart,
                               self.local if local is None else local,
                               self.joined if joined is None else joined)

    def test_synthetic_extras_preserve_actual_failures(self):
        saved = copy.deepcopy((self.local, self.joined))
        self.assertEqual(sum(map(len, self.objects.values())), 19435)
        self.assertEqual(len(self.active), 82870)
        self.assertEqual(self.local['fangge']['accepted'], 88)
        self.assertFalse(any(self.joined['fangge_checks'][k] for k in ('source','stop','retired')))
        out = self.join()
        self.assertEqual((self.local, self.joined), saved)
        self.assertFalse(out['peer_errors'])
        self.assertTrue(out['member_events']['complete'])
        self.assertEqual(out['early_owner']['usable_intervals'], 1)
        self.assertEqual(out['early_owner']['missing'], 252)
        self.assertFalse(out['early_owner']['interval_coverage'])
        self.assertEqual(set(out), {'member_events','early_owner','peer_records','peer_errors'})
        self.assertFalse(set(out).intersection(self.joined))
        self.assertFalse(set(out).intersection(self.local))
        combined = dict(self.local, **self.joined)
        self.assertEqual(self.join(local=combined, joined=combined), out)
        partial = dict(self.joined)
        partial.pop('fangge_checks')
        self.assertEqual(self.join(joined=partial), out)

    def test_combined_analysis_keeps_original_error_and_verdict(self):
        import media_observe as o
        result = o.analyse(self.inputs.__getitem__, self.active, ac2=True)
        self.assertIn('order', result['errors'])
        old = copy.deepcopy(result)
        result.update(eo.observe_peer(self.inputs.__getitem__, self.active, result, result))
        result['errors'].update(result['peer_errors'])
        self.assertFalse(result['peer_errors'])
        self.assertEqual({k: result[k] for k in old}, old)
        self.assertIsNone(result['media_pass'])
        self.assertFalse(result['performance_eligible'])
        self.assertTrue(result['member_events']['complete'])
        self.assertEqual(result['early_owner']['usable_intervals'], 1)

    def test_zero_and_missing_synthetic_records(self):
        for name in ('member-events', 'early-owner'):
            self.inputs[name] = bytes(len(self.inputs[name]))
        out = self.join()
        self.assertFalse(out['peer_errors'])
        self.assertTrue(all(r['all_zero'] for r in out['peer_records'].values()))
        self.assertFalse(out['member_events']['complete'])
        self.assertIsNone(out['member_events']['observed']['label']['fields'])
        self.assertFalse(out['early_owner']['initialized'])
        self.assertIsNone(out['early_owner']['clean_nonempty_observed'])
        self.inputs.pop('member-events')
        self.inputs.pop('early-owner')
        out = self.join()
        self.assertEqual(set(out['peer_errors']), {'member_events','early_owner'})
        self.assertIsNone(out['member_events'])
        self.assertIsNone(out['early_owner'])

    def test_single_missing_short_or_malformed_synthetic_record(self):
        for name, other in (('member-events','early_owner'), ('early-owner','member_events')):
            original = self.inputs.pop(name)
            for malformed in (None, original[:-1]):
                if malformed is not None:
                    self.inputs[name] = malformed
                out = self.join()
                self.assertIn(name.replace('-', '_'), out['peer_errors'])
                self.assertIsNotNone(out[other])
            self.inputs[name] = original
        self.inputs['early-owner'] = b'x'+self.synthetic_early[1:]
        out = self.join()
        self.assertIn('early_owner', out['peer_errors'])
        self.assertTrue(out['member_events']['complete'])
        self.inputs['early-owner'] = self.synthetic_early
        self.inputs['member-events'] = self.synthetic_events[:12]+b'\x03'+self.synthetic_events[13:56]+bytes(40)
        out = self.join()
        self.assertFalse(out['member_events']['complete'])
        self.assertIn('established_prefix', out['member_events']['unknown'])
        self.assertEqual(out['early_owner']['usable_intervals'], 1)

    def test_crossed_legacy_context_and_independent_evidence(self):
        for bad in (dict(binding=dict(self.joined['binding'], instant=1)), dict(owner=(1, 7, 0, 1))):
            out = self.join(joined=dict(self.joined, **bad))
            self.assertIn('binding', out['peer_errors'])
            self.assertIsNone(out['member_events'])
            self.assertIsNone(out['early_owner'])
        out = self.join(uart=b'')
        self.assertIn('binding', out['peer_errors'])
        self.assertEqual(len(out['peer_records']), 2)
        out = self.join(joined=dict(self.joined, member_history={}))
        self.assertIn('early_owner', out['peer_errors'])
        self.assertTrue(out['member_events']['complete'])
        out = self.join(joined=dict(self.joined, member_auth={}))
        self.assertIn('member_events', out['peer_errors'])
        self.assertEqual(out['early_owner']['usable_intervals'], 1)

    def test_missing_pair_preserves_extent_and_zero_capture(self):
        self.inputs['early-owner'] = bytes(eo.SIZE)
        out = self.join(joined={})
        self.assertIn('binding', out['peer_errors'])
        self.assertEqual(out['peer_records']['member_events']['size'], 96)
        self.assertIsNone(out['member_events'])
        self.assertFalse(out['early_owner']['initialized'])


if __name__ == '__main__':
    unittest.main()
