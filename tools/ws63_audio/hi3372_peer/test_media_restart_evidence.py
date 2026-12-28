"""Synthetic binary receipts. No board, session material or private capture."""
import json
import struct
import unittest

import media_restart_evidence as ev
import test_tx_handoff_restart as transport

ID = (7, 1, 0x105)
AP = dict(generation=7, conn=1, member=0x105, set=8, slot=0)
COUNT = ev.ICB


def put(raw, pos, *vals):
    struct.pack_into('<%dI' % len(vals), raw, pos, *vals)


def decisions(n, stale=0, stopping=0):
    counts = dict(delivered=n, status0=n+stale, stale=stale, stopping=stopping)
    return [counts.get(k, 0) for k in COUNT]


def window(j):
    base = 4000000*j
    begin, lead, source, end = [base+t for t in (10000, 13000, 413000, 3413000)]
    callback = lead+1000
    f = bytearray(960)
    put(f, 0, 0x4d414350, 2, len(f), *ID)
    struct.pack_into('<6Q', f, 24, source, source, source+2990000, end, callback, callback+3050000)
    put(f, 72, 1, 1, 1, 3, 300, 300, 0, 0, 0, 0, 300, 300, 0, 0, 0, 0, 300, 0, 0, 0,
        16, 16, 16*j, 1, j, 0)
    for off in (176, 216, 256):
        transport.marks(f, off, range(300))
    struct.pack_into('<300H', f, 296, *((i+65534+300*j) & 65535 for i in range(300)))
    put(f, 896, *decisions(300*(j+1)), j)

    methods = bytearray(144)
    put(methods, 0, 0x534d4350, 2, 144, 7, 1, 1, 1, 1, 1, j, 1)
    for off, reply in ((44, '03010200'), (64, '040201000200')):
        struct.pack_into('<3I6s', methods, off, 0, 1, len(reply)//2, bytes.fromhex(reply))
    put(methods, 84, 0xffffffff)
    put(methods, 104, 0x105)
    struct.pack_into('<4Q', methods, 112, begin, begin+1000, 0, begin+1000)
    gate = struct.pack('<6I3Q4I', 0x444c5852, 1, 64, *ID, lead, source, source, 40, 40, 34, 1)
    boundary = bytearray(544)
    put(boundary, 0, 0x424d4350, 1, 544, *ID, 8, 0)
    for i, us in enumerate((begin+1000, end, end+1000, end+2000)):
        n = 300*(j+int(i > 0))
        matched = n+int(j and i > 0)
        stop = int(i >= 2)
        binding = (7, 0x105) if n else (0, 0)
        struct.pack_into('<Q30I', boundary, 32+128*i, us, i+1, 1, 16, 1, stop, matched,
                         0, 0, 0, matched, 0, *binding, 0, int(stop or j and i == 0), *decisions(n))
    return dict(zip(('media', 'media-methods', 'rx-lead', 'media-boundary'), (f, methods, gate, boundary)))


def fixture():
    records, _ = transport.fixture(range(300), range(300))
    records.update(window(1))
    records.update({'first-'+k: v for k, v in window(0).items()})
    order = transport.order()
    struct.pack_into('<H', order, 42, 1)
    records['tx-first-order'] = order
    paths = bytearray(260)
    put(paths, 0, 0x50444350, 2, 260, *transport.IDENTITY, 0, 1, 1, 0)
    for i in range(4):
        off = 52*(i+1)
        struct.pack_into('<4I2H', paths, off, 1, 3, 0, 1, 13 if i < 2 else 3, 6)
        struct.pack_into('<HB', paths, off+20, 0x105, i % 2)
        struct.pack_into('<HBBH', paths, off+33, 0x280d if i < 2 else 0x280e, 1, 0, 0x105)
        struct.pack_into('<7BH2B', paths, off+41, 8, 0, i % 2, 0, 1, 0, int(i >= 2), 1, 1, 0)
    records['host-paths'] = paths
    records['native-member'] = struct.pack('<17I', 0x4d4f4350, 1, 68, 7, 1, 8, 0, 0x105,
                                           0, 2, 1, 1, 0, 22, 0, 1, 1)
    records['native-open'] = struct.pack('<15I3I6s2x3I6s2x', 0x414f4350, 1, 100, 7, 1, 1, 17, 1, 2,
                                         0, 0, 1, 1, 1, 1, 0, 1, 6, bytes.fromhex('020201000200'),
                                         0, 1, 6, bytes.fromhex('050201000200'))
    records['local-audio'] = struct.pack('<10I4H4B', 0x4c414350, 1, 52, 7, 1, 3, 0, 3, 1, 0, 22, 20,
                                         21, 0x105, 29, 1, 8, 0)
    rev = bytearray(128)
    struct.pack_into('<QQ', rev, 0, 5000, 4012000)
    put(rev, 16, 0x434d4350, 1, 128, 5, 7, 1, 2000, 2, 2, 2, 2, 2, 2)
    struct.pack_into('<2H2I3HB3s', rev, 100, 1, 0, 7, 2, 1, 22, 0, 3, bytes.fromhex('030102'))
    records['media-control'] = rev
    records['media-clock'] = struct.pack('<2I3Q2I', 7, 34000, 8, 7, 12000, 1, 0)
    records['first-icb'] = struct.pack('<II4H8x', 7, 328, 0x105, 324, 65534, 320)
    first = bytearray(400)
    put(first, 0, 0x54494350, 1, 400, 7, 1, 8, 0, 0x105)
    struct.pack_into('<Q2I', first, 32, 414000, 329, 1)
    struct.pack_into('<B4H160H', first, 68, 0xa4, 0x105, 324, 0, 320, *range(0x1001, 0x1001+160))
    records['first-tx-icb'] = first
    tail = bytearray(172)
    put(tail, 0, 0x54434350, 1, 172, *transport.IDENTITY, 600, 600, 1, 1, 22, 0, 0)
    put(tail, 64, 1199, 103, 600, 599, 600, 6, 1, 1, 15)
    put(tail, 100, 1200, 103, 600, 600, 600, 6, 1, 0, 16)
    put(tail, 136, 1201, 187, 600, 600, 600, 0, 65535, 0, 16)
    records['media-credit-tail'] = tail
    return {k: bytearray(v) for k, v in records.items()}


def observe(r):
    return ev.observe_restart(r.__getitem__)


def update_row(r, which, i, n, early, stale=0, stopping=0, inflight=0):
    raw, pos = r[which+'media-boundary'], 32+128*i
    matched = n+early+stale+stopping
    put(raw, pos+28, matched)
    put(raw, pos+44, matched)
    put(raw, pos+60, inflight)
    put(raw, pos+68, *decisions(n, stale, stopping))


class RestartEvidence(unittest.TestCase):
    def test_complete_local_only(self):
        r = fixture()
        originals = {k: bytes(v) for k, v in r.items()}
        out = observe(r)
        self.assertTrue(out['local_evidence_complete'], (out['checks'], out['resources'], out['errors']))
        self.assertEqual(r, originals)
        self.assertIsNone(out['media_pass'])
        a, b = out['windows']
        self.assertTrue(out['ordered'] and out['assigned'])
        self.assertEqual([w['fangge']['balanced'] for w in (a, b)], [False, False])
        self.assertEqual([w['fangge']['retired'] for w in (a, b)], [0, 1])
        self.assertEqual([w['fangge']['final_credit'] for w in (a, b)], [0, 16])
        self.assertEqual([w['icb_interval']['counts']['delivered'] for w in (a, b)], [300, 300])
        self.assertEqual([w['icb_interval']['before_start'] for w in (a, b)], [0, 1])
        self.assertEqual([w['g_to_t']['ramp_origin'] for w in (a, b)], [0x1001, 0x1005])
        self.assertEqual([w['t_to_g']['ramp_origin'] for w in (a, b)], [0x8002, 0x8006])
        self.assertEqual(b['fangge']['icb']['delivered'], 600)
        self.assertEqual(a['fangge']['rx_dli_by_ramp'][:3], [[0, 65534], [1, 65535], [2, 0]])
        self.assertEqual(out['transport']['media_completions']['accepted'], 600)
        self.assertTrue(out['media_clock']['tcxo_backward'])
        self.assertIsNone(out['first_reverse_id'])
        self.assertNotIn('prefix', out['first_icb'])
        self.assertNotIn('prefix', out['first_tx_icb'])
        json.dumps(out)

    def test_absent_first_is_not_second_and_all_missing_fields_fail_closed(self):
        r = fixture()
        for name in r:
            for bad in (None, b'', bytes(len(r[name])), r[name][:-1]):
                with self.subTest(name=name, length=None if bad is None else len(bad)):
                    data = r.copy()
                    if bad is None:
                        del data[name]
                    else:
                        data[name] = bad
                    out = observe(data)
                    self.assertFalse(out['local_evidence_complete'])
                    self.assertIsNone(out['media_pass'])
        r['first-media'] = bytes(960)
        out = observe(r)
        b = out['windows'][1]
        self.assertIsNone(b['number'])
        self.assertIsNone(b['g_to_t']['psn_base'])
        self.assertIsNone(b['icb_interval'])
        self.assertIsNone(out['transport']['media_completions']['accepted'])
        self.assertEqual(b['fangge']['callbacks'], 300)

    def test_start_retry_only_before_restart(self):
        r = fixture()
        def fresh(p):
            cmd = r[p+'media-methods']
            cmd[84:104] = cmd[44:64]
            cmd[59] = 12
            put(cmd, 108, 1)
            t, = struct.unpack_from('<Q', cmd, 112)
            struct.pack_into('<2Q', cmd, 120, t, t+1000)
        fresh('first-')
        self.assertTrue(observe(r)['local_evidence_complete'])
        fresh('')
        out = observe(r)
        self.assertFalse(out['windows'][1]['checks']['start_reply'] or out['local_evidence_complete'])

    def test_bad_response_owner_gate_and_missing_closure(self):
        for name, off, val in [('first-media-methods', 36, 1), ('media-methods', 36, 0),
                               ('first-media-methods', 40, 0), ('media-methods', 76, 5),
                               ('first-media-methods', 78, 3), ('media-methods', 104, 0x104),
                               ('first-media', 168, 1), ('media', 168, 0), ('media', 172, 1),
                               ('first-media', 160, 16), ('first-media', 164, 0),
                               ('media', 20, 0x106), ('first-media-boundary', 12, 8),
                               ('media-boundary', 32+128+12, 0), ('media-boundary', 32+64, 0),
                               ('media', 4, 1), ('first-media-methods', 4, 1),
                               ('host-paths', 156+47, 3), ('native-open', 28, 3),
                               ('local-audio', 32, 0), ('native-member', 64, 0),
                               ('media-control', 28, 1), ('media-control', 44, 1),
                               ('media-control', 112, 2), ('media-control', 116, 1),
                               ('media-control', 119, 4), ('media-clock', 36, 1)]:
            with self.subTest(name=name, off=off):
                r = fixture()
                if name in ('media', 'first-media') or name.endswith('boundary') or off == 104:
                    put(r[name], off, val)
                else:
                    r[name][off] = val
                self.assertFalse(observe(r)['local_evidence_complete'])

    def test_early_or_crossed_reverse_and_boundary_clock(self):
        for name, off, value in [('media-control', 8, 12000), ('media-clock', 24, 9000),
                                 ('media-clock', 24, 14000), ('media-control', 8, 4014000),
                                 ('first-media-boundary', 416, 4011000),
                                 ('media-boundary', 32, 4009000), ('first-rx-lead', 32, 414000),
                                 ('media', 32, 4423000), ('media', 40, 7402999),
                                 ('media', 48, 7412999), ('media', 56, 9000),
                                 ('first-tx-icb', 32, 4000000)]:
            with self.subTest(name=name, off=off):
                r = fixture()
                struct.pack_into('<Q', r[name], off, value)
                self.assertFalse(observe(r)['local_evidence_complete'])

    def test_stale_after_restart_not_delivered(self):
        r = fixture()
        put(r['media'], 896, *decisions(600, stale=1))
        for i in (1, 2, 3):
            update_row(r, '', i, 600, 1, stale=1)
        out = observe(r)
        b = out['windows'][1]
        d = b['icb_interval']['counts']
        self.assertEqual((d['stale'], d['status0'], d['delivered']), (1, 301, 300))
        self.assertTrue(b['checks']['callbacks'])
        self.assertFalse(out['checks']['status0_matches_callbacks'])
        self.assertFalse(out['local_evidence_complete'])
        put(r['media'], 112, 301)
        self.assertFalse(observe(r)['windows'][1]['checks']['callbacks'])

    def test_before_start_is_cumulative_not_an_extra_delivery(self):
        r = fixture()
        put(r['first-media'], 956, 2)
        put(r['media'], 956, 3)
        update_row(r, '', 0, 300, 2)
        for i in (1, 2, 3):
            update_row(r, 'first-', i, 300, 2)
            update_row(r, '', i, 600, 3)
        out = observe(r)
        self.assertTrue(out['local_evidence_complete'])
        self.assertEqual(out['windows'][1]['icb_interval']['before_start'], 1)
        put(r['media'], 956, 1)
        self.assertFalse(observe(r)['local_evidence_complete'])

    def test_only_decided_stopping_packets_may_be_freeing_at_a_fence(self):
        r = fixture()
        update_row(r, 'first-', 3, 300, 0, stopping=1, inflight=1)
        put(r['first-media'], 896, *decisions(300, stopping=2))
        update_row(r, '', 0, 300, 0, stopping=3, inflight=1)
        for i in (1, 2, 3):
            update_row(r, '', i, 600, 1, stopping=3)
        put(r['media'], 896, *decisions(600, stopping=4))
        out = observe(r)
        self.assertTrue(out['local_evidence_complete'], out['errors'])
        self.assertEqual([w['icb_interval']['counts']['stopping'] for w in out['windows']], [2, 2])
        update_row(r, 'first-', 3, 301, 0, inflight=1)
        self.assertFalse(observe(r)['local_evidence_complete'])

    def test_one_pending_offer_can_complete_by_stop_only(self):
        r = fixture()
        row = r['media-boundary']
        off = 32+128
        put(row, off+60, 1)
        put(row, off+68, 599)
        out = observe(r)
        self.assertTrue(out['local_evidence_complete'])
        self.assertEqual(out['windows'][1]['icb_interval']['pending']['duplex_exit'], 1)
        put(row, off+60, 0)
        self.assertFalse(observe(r)['local_evidence_complete'])
        put(row, off+60, 1)
        put(row, off+128+60, 1)
        put(row, off+128+68, 599)
        self.assertFalse(observe(r)['local_evidence_complete'])

    def test_cumulative_reset_and_false_prefix(self):
        r = fixture()
        put(r['media'], 896, *decisions(300))
        for i in (1, 2, 3):
            update_row(r, '', i, 300, 1)
        out = observe(r)
        self.assertTrue(out['windows'][0]['checks']['callbacks'])
        self.assertFalse(out['windows'][1]['checks']['callbacks'] or out['local_evidence_complete'])
        r = fixture()
        r['first-icb'][9] |= 0x10
        out = observe(r)
        self.assertEqual(out['first_disposition']['issue'], 'first_disposition')
        self.assertFalse(out['local_evidence_complete'])
        self.assertTrue(out['windows'][1]['checks']['callbacks'])

    def test_tail_omitted_and_deadline_missed(self):
        for p in ('first-', ''):
            r = fixture()
            f = r[p+'media']
            put(f, 136, 299)
            f[256+37] &= ~8
            out = observe(r)
            w = out['windows'][0 if p else 1]
            self.assertTrue(w['checks']['callbacks'] and w['checks']['balanced'])
            self.assertFalse(w['checks']['consumption'] or out['local_evidence_complete'])
            r = fixture()
            f = r[p+'media']
            last, = struct.unpack_from('<Q', f, 64)
            for lag in (-1, 1, 10000):
                struct.pack_into('<Q', f, 64, last+lag)
                self.assertFalse(observe(r)['local_evidence_complete'])
            put(f, 148, 10000)
            self.assertFalse(observe(r)['local_evidence_complete'])

    def test_dli_wrap_gap_and_stale_watermark(self):
        for step in (0, 1, 1000, 32767, 32768, 65535):
            r = fixture()
            # First source crossed 65535 at index 2 and ended at 297.
            struct.pack_into('<300H', r['media'], 296, *((297+step+i) & 65535 for i in range(300)))
            out = observe(r)
            self.assertEqual(out['rx_dli_step'], step)
            self.assertEqual(out['local_evidence_complete'], 0 < step < 32768)
        r['media'][296+25*2] ^= 1
        out = observe(r)
        self.assertIsNone(out['rx_dli_watermark'])
        self.assertFalse(out['local_evidence_complete'])
        self.assertEqual(len(out['windows'][1]['t_to_g']['dli_offsets_mod16']), 2)

    def test_transport_and_post_down_cannot_replace_delivery(self):
        r = fixture()
        r['media-completions'] = transport.credit(300, 300, 1, 1)
        out = observe(r)
        self.assertTrue(out['checks']['windows_complete'])
        self.assertFalse(out['local_evidence_complete'] or out['resources']['member_credit'])
        r = fixture()
        put(r['native-member'], 52, 16)
        put(r['media-credit-tail'], 52, 16)
        out = observe(r)
        self.assertTrue(out['credit_tail']['consistent'])
        self.assertFalse(out['local_evidence_complete'] or out['resources']['down_matches_baseline'])
        for name, off in [('media-credit-tail', 136), ('media', 160), ('tx-first-order', 36),
                          ('first-tx-icb', 77), ('tx-handoff', 80), ('tx-dispatch', 96)]:
            r = fixture()
            r[name][off] ^= 1
            with self.subTest(name=name):
                out = observe(r)
                self.assertFalse(out['local_evidence_complete'])
                self.assertTrue(out['windows'][1]['checks']['consumption'])


if __name__ == '__main__':
    unittest.main()
