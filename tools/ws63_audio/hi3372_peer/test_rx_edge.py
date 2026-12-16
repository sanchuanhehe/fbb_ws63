"""Synthetic UART, no deployment dependencies."""
import unittest

import rx_edge as edge
from test_map_replay import base_fixture, with_stamps
from test_channel_map_evidence import vendor_evidence, b2_evidence


PLAN = dict(vendor_tx_retire_version=1, vendor_rxpd_window_version=1)
NATIVE = b'[AUDIOPCM] RX_NATIVE '


def sample(first=3):
    raw, _, pairs = base_fixture()
    raw = with_stamps(raw, b''.join(pairs)).replace(vendor_evidence(), b2_evidence())
    if first:
        e = first-1
        field = f'event={e} index={e} status={32896+(e==2)} word='.encode()
        raw = raw.replace(field+b'2', field+b'10384')
    if first == 1:
        raw = raw.replace(b'zero=8 lt4=0 four=0 gt4=0 first_gt4=0',
                          b'zero=7 lt4=0 four=0 gt4=1 first_gt4=324')
        raw = raw.replace(b'first_raw=0',b'first_raw=324').replace(b'codes=113111111',b'codes=213111111')
    # C slot order, including head/trigger overlap and the no-trigger ring.
    order = {0:[1,2,9,6,7,8], 1:[1,2,3,4,5], 3:[1,2,3,4,5,6,7]}[first]
    lines = [f'RX_EDGE_SCOPE version=1 generation=1 handle=3 cookie=5 descriptors=9 first_n={first} ambiguous=0 irq=0']
    for n in order:
        e = n-1
        coarse, fine = (48821+e*80,65) if e < 5 else ((1<<30)-1 if n == 6 else 0, 1023 if n == 6 else 0)
        lines.append(f'RX_EDGE_ROW n={n} event={e} index={e} status={32896+(e==2)} control=65535 '
                     f'word={10384 if n==first else 2} coarse={coarse} fine_raw={fine}')
    return raw, b''.join(b'[AUDIOPCM] '+line.encode()+b'\r\n' for line in lines)


def insert(raw, block):
    return raw.replace(NATIVE, block+NATIVE)


class RXEdge(unittest.TestCase):
    def test_old_map_equal_and_error_raw_only(self):
        raw, block = sample()
        old = edge.replay_window(raw, dict(vendor_tx_retire_version=1))
        out = edge.replay_window(insert(raw,block), PLAN)
        report = out.pop('rx_edge')
        self.assertEqual(out, old)
        self.assertEqual(report['first_n'], 3)
        r = report['rows'][2]
        self.assertEqual((r['event'],r['status'],r['control'],r['word']), (2,32897,65535,10384))
        self.assertEqual((r['track_code'],r['raw11'],r['bits_3_7'],r['low5']), ('3',324,31,16))
        self.assertEqual([r['coarse'] for r in report['rows'][-2:]], [(1<<30)-1,0])
        self.assertEqual(report['rows'][-2]['fine_raw'], 1023)

    def test_only_clean_rows_have_stock_sequence_fields(self):
        raw, block = sample()
        controls = [0, 0x100, 0xffff, 0x4008, 0x9ff8, 0xc000, 0x2007]
        for n, w in enumerate(controls, 1):
            prefix = f'index={n-1} status={32896+(n==3)} control='.encode()
            block = block.replace(prefix+b'65535 ', prefix+str(w).encode()+b' ')
        rows = edge.replay_window(insert(raw, block), PLAN)['rx_edge']['rows']
        for r, w in zip(rows, controls, strict=True):
            self.assertEqual(r['control'],w)
        self.assertEqual([r['stock_fields'] for r in rows], [
            None if x is None else dict(rxsn=x[0],nesn=x[1],rxbit_low2=x[2],rxbit=None)
            for x in ((0,0,0), (0,1,0), None, (1,0,1), (31,31,2), (0,0,3), (0,0,0))])
        self.assertEqual([rows[2][k] for k in ('bits_3_7','bits_8_12','bits_14_15')],[31,31,3])

    def test_no_trigger_and_early_clean_trigger(self):
        for first, order in [(0,[1,2,6,7,8,9]), (1,[1,2,3,4,5])]:
            report = edge.replay_window(insert(*sample(first)), PLAN)['rx_edge']
            self.assertEqual(report['first_n'], first)
            self.assertEqual([r['n'] for r in report['rows']], order)

    def test_scope_and_profile(self):
        raw, block = sample()
        data = insert(raw, block)
        for k in PLAN:
            with self.assertRaises(ValueError):
                edge.replay_window(data, {key:v for key,v in PLAN.items() if key!=k})
            for v in (None, True, 0, 2, '1', 1.0):
                with self.assertRaises(ValueError):
                    edge.replay_window(data, dict(PLAN, **{k:v}))
        for k in edge._PROFILE:
            with self.assertRaises(ValueError):
                edge.replay_window(data, dict(PLAN, **{k:False}))
        for malformed in (raw, data+block, block+raw, data+b'forged RX_EDGE_TRAILER',
                          data.replace(b'capacity=384',b'capacity=383'),
                          data.replace(b'first=17 second=18',b'first=17 second=18x')):
            with self.assertRaises(ValueError):
                edge.replay_window(malformed, PLAN)

    def test_shape_identity_slot_and_cross_checks(self):
        raw, block = sample()
        lines = block.splitlines(keepends=True)
        for bad in (block[:-1], block+lines[1], block.replace(lines[1], b''),
                    lines[0]+lines[2]+lines[1]+b''.join(lines[3:]),
                    block.replace(b'\r\n',b'\n'), block.replace(lines[2], b'junk\r\n'+lines[2])):
            with self.assertRaises(ValueError):
                edge.replay_window(insert(raw,bad), PLAN)
        mutations = [(b'version=1',b'version=2'),(b'generation=1',b'generation=2'),
            (b'handle=3',b'handle=4'),(b'cookie=5',b'cookie=6'),(b'descriptors=9',b'descriptors=10'),
            (b'ambiguous=0',b'ambiguous=1'),(b'irq=0',b'irq=1'),(b'first_n=3',b'first_n=8'),
            (b'n=1 ',b'n=01 '),(b'event=0',b'event=1'),(b'index=0',b'index=1'),
            (b'index=0',b'index=255'),(b'status=32897',b'status=32769'),
            (b'status=32897',b'status=32896'),(b'word=10384',b'word=10385'),
            (b'word=10384',b'word=65536'),(b'control=65535',b'control=65536'),
            (b'control=65535',b'control=0 control=1'),(b'coarse=48821',b'coarse=48820'),
            (b'coarse=1073741823',b'coarse=1073741824'),(b'fine_raw=65',b'fine_raw=64'),
            (b'fine_raw=1023',b'fine_raw=1024')]
        for before, after in mutations:
            self.assertIn(before, block)
            with self.subTest(after=after), self.assertRaises(ValueError):
                edge.replay_window(insert(raw,block.replace(before,after,1)), PLAN)

    def test_missing_done_never_claimed(self):
        raw, block = sample()
        row = b'status=32896 control=65535 word=2'
        bad = block.replace(row,b'status=128 control=0 word=0',1)
        data = insert(raw,bad)
        sample0 = edge.split_block(data)[2][0]
        self.assertFalse(sample0['done'])
        self.assertIsNone(sample0['raw11'])
        self.assertIsNone(sample0['bits_3_7'])
        with self.assertRaises(ValueError):
            edge.replay_window(data, PLAN)
        for residue in (b'control=1 word=0',b'control=0 word=1'):
            with self.assertRaises(ValueError):
                edge.split_block(data.replace(b'control=0 word=0',residue))


class RXTransition(unittest.TestCase):
    """Synthetic values. The clock comparison must never select a missing sender."""
    def setUp(self):
        self.rows = [
            dict(n=e+1, event=e, index=1, done=True, status=0x80d0 if e else 0x80c0,
                 word=10384 if e else 16, raw11=324 if e else 0, control=0 if e else 4,
                 coarse=((1<<30)-80+e*80) % (1<<30), fine_raw=14)
            for e in range(3)]
        self.first = dict(event=1, index=1, stage='first_rx', status=0x80d0, length=324, control=0,
                          offset=792, ordinal=1, valid=True)
        self.pd = [dict(event=e, offset=792, status=0x80d0, control=0, length_word=10384, valid=True)
                   for e in (1,2)]
        self.stamps = dict(base_reads=dict(rows=[]), rows=[])
        self.primary = dict(instrument=dict(layout=dict(adc_rates=[16000000]*4)),
                            observations=[dict(channel=1, start=10, status='empty_control', header28=4)])
        fit = dict(missing_scans=dict(folded=dict(rx1=dict(scans=[10], candidates=[[[0,'G']]]))))
        self.rf = dict(earliest=fit, latest=fit, edge_observations=[],
                       positions=[dict(holdout_match=True, observations=[[1,e*160000+10,0]],
                                       header28=324<<17, options=[dict(with_holes=True,continuous=True,
                                        comparison=dict(sender_if_fit_holds='G',event_if_fit_holds=e))])
                                  for e in (1,2)])

    def test_slot_reuse_is_not_per_field_freshness(self):
        out = edge.reuse(self.rows,self.first,self.pd)
        self.assertEqual(out['origin'],720)
        a,b = out['changes']
        self.assertEqual(a['changed'],['status','control','word','coarse'])
        self.assertEqual(b['changed'],['coarse'])
        self.assertIsNone(b['actual_sender'])
        self.assertIsNone(b['field_freshness'])
        self.assertIsNone(edge.reuse(self.rows[1:],self.first,self.pd)['changes'][0]['changed'])
        sparse = [self.rows[0],dict(self.rows[1],n=3,event=2)]
        row, = edge.reuse(sparse,dict(self.first,event=2),self.pd)['changes']
        self.assertFalse(row['consecutive_coverage'])

    def test_no_cross_slot_or_partial_match(self):
        for field,value in [('valid',False),('control',2),('offset',720),('length_word',10385),('status',0x8090)]:
            with self.assertRaises(ValueError):
                edge.reuse(self.rows,self.first,[dict(self.pd[0],**{field:value}),self.pd[1]])
        for rows,f,pd in [(self.rows*2,self.first,self.pd), (self.rows,self.first,self.pd*2),
                          (self.rows,dict(self.first,control=1),self.pd),
                          (self.rows,dict(self.first,index=11),self.pd),
                          (self.rows,dict(self.first,offset=65535),self.pd)]:
            with self.assertRaises(ValueError):
                edge.reuse(rows,f,pd)

    def test_separate_clocks_at_wrap(self):
        out = edge.clock_intervals(self.rows,self.stamps,self.rf,self.primary,1)
        _,a,b = out['positions']
        self.assertEqual((a['adc_delta_scans'],a['t_raw_interval_us'],a['status_xor']),(160000,10000,'0x10'))
        self.assertTrue(a['rejected'] and a['same_low_control'])
        self.assertEqual(b['status_xor'],'0x0')
        self.assertIsNone(out['delay_us'])

    def test_no_inference_from_stamps_or_equal_length(self):
        a,b = self.rf['positions']
        for entry in (dict(a,options=a['options']*2), dict(a,holdout_match=False),
                      dict(a,observations=[[2,20,0]]),dict(a,observations=[[1,9,0]])):
            with self.assertRaises(ValueError):
                edge.clock_intervals(self.rows,self.stamps,dict(self.rf,positions=[entry,b]),self.primary,1)
        with self.assertRaises(ValueError):
            edge.clock_intervals(self.rows,self.stamps,self.rf,dict(self.primary,observations=[]),1)
        self.primary['instrument']['layout']['adc_rates'][3] //= 2
        with self.assertRaises(ValueError):
            edge.clock_intervals(self.rows,self.stamps,self.rf,self.primary,1)

    def test_queue_evidence_is_bounded_prefix(self):
        from ccm_evidence import leader_queue
        hist = [dict(point=i,accepted=i,first=dict(event=i),last=dict(event=i+(i==2))) for i in range(10)]
        queued = [dict(point=i,event=i,accepted=i,first={},last={},issue=None) for i in range(8)]
        pair = dict(member_history=dict(bound=True,used=10,generation=1,points=hist),
                    member_queue=dict(version=1,generation=1,host_prefix=False,points=queued))
        result = dict(g=dict(points=[]),leader=dict(first_queue_bound=False))
        out = leader_queue(pair,result,2)
        self.assertEqual((out['queue_prefix'],out['history_count']),(8,10))
        self.assertIsNone(out['queue_reads'][1]['stable_event'])
        self.assertIsNone(out['matched_psn'])
        for points in (queued[1:],queued[::-1],queued[:-1]+[dict(queued[-1],accepted=8)]):
            with self.assertRaises(ValueError):
                leader_queue(dict(pair,member_queue=dict(pair['member_queue'],points=points)),result,2)


if __name__ == '__main__':
    unittest.main()
