"""Offline FT1/A3 checks. Synthetic vectors and isolated event tables, no probes."""
import copy
import hashlib
import unittest
from unittest.mock import patch

import numpy as np

import coupler_ft1 as f


def bits(value, n):
    return [(value >> i) & 1 for i in range(n)]


def with_crc(data, width, poly, seed):
    """Independent long division, unlike the bit register under test."""
    v = (int(''.join(map(str, data)) or '0',2) << width) ^ (seed << len(data))
    while v.bit_length() > width:
        v ^= ((1 << width) | poly) << (v.bit_length()-width-1)
    return data+bits(v, width)[::-1]


def frame(sync, slot, body, crc):
    h = bits(0 if body else 4, 3)+bits(27,5)+bits(9,5)+[0]*4+bits(len(body),11)
    d = [b for x in body for b in bits(x,8)]
    h = with_crc(h,12,0x80f,sync&4095)
    if body:
        h += with_crc(d,24,0x65b,crc)
    r = bits(slot,7)
    for j in range(len(h)):
        h[j] ^= r[6]
        r = [r[6],*r[:3],r[3]^r[6],*r[4:6]]
    return np.array(h,dtype=np.uint8)


def waveform(sync, data, offset, block, tone=3.042):
    train = np.r_[f.prefix(sync), data.astype(float)*2-1]
    time = np.linspace(-2,2,33)
    pulse = np.exp(-0.5*np.pi**2*time*time/np.log(2))
    filtered = np.convolve(np.repeat(train,8),pulse/pulse.sum())
    y = np.exp(2j*np.pi/16*np.cumsum(tone+filtered*.5))
    rng = np.random.default_rng(41)
    z = (rng.standard_normal((block+30000,2))*4)
    z[offset:offset+len(y),:] += 650*np.stack((y.real,y.imag),axis=1)
    return np.round(z).astype('<i2')


class Frame(unittest.TestCase):
    sync = 0x1517339b
    crc = {'installed':0x89734b,'b0':0x123456}
    data = bytes((i*41)&255 for i in range(324))

    def test_all_slot_seeds_and_one_continuous_scrambler(self):
        for slot in range(64,128):
            row = f.decode(frame(self.sync,slot,b'abc',self.crc['b0']),self.sync,self.crc)
            self.assertEqual(row['seed'],slot)
            self.assertEqual((row['length'],row['tx'],row['rx']),(3,27,9))
            self.assertEqual(row['opaque_sha256'],hashlib.sha256(b'abc').hexdigest())
            self.assertEqual(row['crc24'],dict(installed=False,b0=True))
        with self.assertRaises(ValueError):
            f.stream(63)

    def test_crc_not_used_for_acquisition(self):
        data = frame(self.sync,82,self.data,self.crc['installed'])
        block = f.MAX_FRAME
        for offset in (block-250,block-15,block+50):
            iq = waveform(self.sync,data,offset,block)
            valid, = f.scan_channel(iq,2444,self.sync,self.crc,block)
            wrong, = f.scan_channel(iq,2444,self.sync,{'wrong':0},block)
            self.assertLessEqual(abs(valid['start']-(offset+15)),1)
            self.assertEqual((valid['status'],wrong['status']),('crc24','bad_data'))
            self.assertEqual(valid['frame_scans'],21664)
            for k in ('start','header28','length','sync_corr','seed','opaque_sha256'):
                self.assertEqual(valid[k],wrong[k])
            self.assertEqual(f.scan_channel(iq,2444,self.sync^0x5a5a5a5a,self.crc,block),[])

    def test_short_empty_bad_and_ambiguous(self):
        bit = frame(self.sync,71,self.data,self.crc['installed'])
        for end, status in ((0,'short_control'),(39,'short_control'),(40,'short_data'),(-1,'short_data')):
            self.assertEqual(f.decode(bit[:end],self.sync,self.crc)['status'],status)
        bit[-50] ^= 1
        self.assertEqual(f.decode(bit,self.sync,self.crc)['status'],'bad_data')
        bit[3] ^= 1
        self.assertEqual(f.decode(bit,self.sync,self.crc)['status'],'bad_control')
        with patch.object(f,'scalar_crc_matches',return_value=True):
            self.assertEqual(f.decode(bit,self.sync,self.crc)['status'],'ambiguous_control')
        empty = f.decode(frame(self.sync,71,b'',0),self.sync,self.crc)
        self.assertEqual(empty['status'],'empty_control')
        self.assertNotIn('crc24',empty)

    def test_no_detection_in_silence(self):
        iq = np.zeros((20000,2),dtype='<i2')
        self.assertEqual(f.scan_channel(iq,2442,self.sync,self.crc),[])
        with self.assertRaises(ValueError):
            f.scan_channel(iq,2452,self.sync,self.crc)

    def test_prefix_fit_uses_neighbours_and_has_no_crc_input(self):
        p = f.prefix(self.sync)
        bits0 = np.random.default_rng(7).integers(0,2,500)
        train = np.r_[p,2*bits0-1]
        # A symbol's mean alone is not a reliable decision for this channel.
        taps = np.array([[.5,.5,.5,.4,.3,.2,.1,.0],
                         [.2,.3,.4,.4,.4,.4,.3,.2],
                         [.0,.1,.2,.3,.4,.5,.5,.5]])
        for end in (-1,1):
            y = np.lib.stride_tricks.sliding_window_view(np.r_[1,train,end],3) @ taps + .04
            self.assertTrue(np.any((y[len(p):].mean(axis=1)>0)!=bits0))
            np.testing.assert_array_equal(f.symbol_sequence(y,p),bits0)
        with self.assertRaises(ValueError):
            f.symbol_sequence(y,np.ones_like(p))
        with self.assertRaises(ValueError):
            f.symbol_sequence(y[:len(p)+f.CONTROL-1],p)
        y[-1,-1] = np.nan
        with self.assertRaises(ValueError):
            f.symbol_sequence(y,p)

    def test_frozen_view_keeps_failures_and_rejects_edited_receipts(self):
        for body, damage in ((self.data,False),(self.data,True),(b'',False)):
            data = frame(self.sync,82,body,self.crc['installed'])
            if damage:
                data[-1] ^= 1
            iq = waveform(self.sync,data,300,4096)
            row, = f.scan_channel(iq,2444,self.sync,self.crc)
            row['channel'] = 1
            view = f.fixed_view(iq,row,self.sync,self.crc)
            expected = 'bad_data' if damage else 'crc24' if body else 'empty_control'
            self.assertEqual(view['original']['status'],expected)
            self.assertEqual(view['alternative'],view['original'])
            self.assertEqual(view['differences_from_a3'],[])
            self.assertEqual(sum(b['scans'] for b in view['bins']),row['inspected_scans'])
            self.assertEqual(sum(b['rail_words'] for b in view['bins']),row['rail_words'])
            for change in (dict(start=63),dict(seed=71),dict(rail_words=1),
                           dict(inspected_scans=row['inspected_scans']-8)):
                with self.assertRaises(ValueError):
                    f.fixed_view(iq,row|change,self.sync,self.crc)

    def test_outer_bins_are_explicit_and_have_no_unique_rf_inverse(self):
        data = frame(self.sync,72,self.data,self.crc['installed'])
        for carrier,bin_mhz in ((7.02,2448),(-6.98,2434),(9.02,2434)):
            iq = waveform(self.sync,data,100,1024,tone=carrier)
            with self.assertRaises(ValueError):
                f.scan_channel(iq,bin_mhz,self.sync,self.crc)
            row, = f.scan_channel(iq,bin_mhz,self.sync,self.crc,edge_review=True)
            self.assertEqual((row['status'],row['edge'],row['seed']),('crc24',True,72))
            self.assertEqual(row['opaque_sha256'],hashlib.sha256(self.data).hexdigest())
        with self.assertRaises(ValueError):
            f.scan_channel(iq,2446,self.sync,self.crc,edge_review=True)

    def test_dual_dedup_requires_scan_fields_and_data(self):
        a = dict(start=8,channel=1,centre_mhz=2444,seed=80,status='crc24',crc24={'installed':True},
                 header28=15,length=1,opaque_sha256='a')
        b = dict(a,channel=2)
        self.assertEqual(f.combine([a,b])[0]['views'],[1,2])
        for change in (dict(seed=64),dict(centre_mhz=2446),dict(start=9),dict(header28=16),
                       dict(status='bad_data'),dict(channel=1),dict(opaque_sha256='b')):
            self.assertEqual(len(f.combine([a,b|change])),2)


class Envelope(unittest.TestCase):
    def setUp(self):
        self.iq = np.full((480000,2), [1100,-400],dtype='<i2')
        self.g = [dict(event=i,start=159999*i,role='G') for i in range(3)]

    def test_fractional_grid_no_overlap_and_dc_rejection(self):
        # The G fit covers [0,479997). DC and samples after that range cannot vote.
        self.iq[479997:] = 2047
        self.iq[159999:159999+800:2,0] += 24
        result = f.rx2_activity(self.iq,self.g,3)
        self.assertEqual(result['period_scans'],159999)
        rows = result['events']
        self.assertEqual([r['start'] for r in rows], [0,159999,319998])
        self.assertEqual([r['end'] for r in rows], [159999,319998,479997])
        self.assertEqual([r['peak_first_3250us'] for r in rows],[0,12,0])
        self.assertEqual([r['peak_rest'] for r in rows],[0,0,0])
        self.assertEqual(rows[1]['bins_over'],{'6':[0],'10':[0],'20':[]})

    def test_partial_bin_does_not_vote_for_the_second_slot(self):
        grid = [dict(event=i,start=160000*i,role='G') for i in range(3)]
        for slot,delta in ((31,80),(32,24),(33,12),(64,16),(65,100)):
            self.iq[slot*800:(slot+1)*800:2,0] += delta
        row = f.rx2_activity(self.iq,grid,3,slot_peaks=True)['events'][0]
        self.assertEqual((row['boundary_rms'],row['t_peak_rms']), (12,8))
        self.assertNotIn('t_peak_rms',f.rx2_activity(self.iq,grid,3)['events'][0])

    def test_t_cannot_anchor_grid_or_vote_from_one_view(self):
        t = dict(event=1,start=186000,role='T',views=[1],length=324)
        self.assertEqual(f.rx2_activity(self.iq,self.g+[t],3),f.rx2_activity(self.iq,self.g,3))
        for anchors in (self.g[:2]+[t], self.g+[self.g[1]], self.g[:2]+[dict(self.g[2],start=280000)]):
            with self.assertRaises(ValueError):
                f.rx2_activity(self.iq,anchors,3)
        with self.assertRaises(ValueError):
            f.rx2_activity(self.iq[:-10],self.g,3)

    def test_pulse_edges_only_on_intact_unclipped_burst(self):
        t = dict(event=1,start=186000,role='T',views=[2,1],length=324)
        self.iq[:] = 0
        self.iq[186000:186000+1354*16,0] = 50
        result = f.rx2_activity(self.iq,self.g+[t],3)
        pulse, = result['dual_t_pulses']
        self.assertEqual([(c['begin_us'],c['exclusive_end_us']) for c in pulse['crossings']],
                         [(0,1354)]*3)
        self.iq[186000,0] = -2048
        self.assertEqual(f.pulse_edges(self.iq,186000,324)['crossings'],[])
        self.iq[186000,0] = 50
        self.iq[187600:187616] = 0
        self.assertEqual(f.pulse_edges(self.iq,186000,324)['crossings'],[])
        with self.assertRaises(ValueError):
            f.pulse_edges(self.iq,100,324)


class ProgramCoverage(unittest.TestCase):
    def test_grid_does_not_extend_over_previous_or_following_events(self):
        span = dict(first_wire_base=1,last_wire_base=3,programmed=3)
        slots = [dict(event=i,predicted_t_mhz=2444 if i!=2 else 2448,
                      region='edge' if i==2 else 'primary',primary_t_crc_scan=None) for i in range(5)]
        slots[3]['primary_t_crc_scan'] = 500000
        cover = dict(by_event=slots)
        activity = dict(nominal_bin_us=50,events=[dict(event=i,boundary_rms=0,t_peak_rms=3) for i in range(5)])
        result = f.program_opportunities(span,cover,activity)
        self.assertEqual(result['same_centre'],[1,3])
        self.assertEqual(result['regions'],dict(primary=2,edge=1,outside=0))
        self.assertEqual([x['projected_program_ordinal'] for x in result['by_event']],[1,2,3])
        self.assertTrue(all('ticket' not in x for x in result['by_event']))
        with self.assertRaises(ValueError):
            f.program_opportunities(dict(span,programmed=2),cover,activity)
        with self.assertRaises(ValueError):
            f.program_opportunities(span,cover,dict(activity,events=activity['events'][1:]))
        slots[0]['primary_t_crc_scan'] = 20000
        with self.assertRaises(ValueError):
            f.program_opportunities(span,cover,activity)
        slots[3]['primary_t_crc_scan'] = None
        with self.assertRaises(ValueError):
            f.program_opportunities(span,cover,activity)

    uart = f.HERE.parents[1]/'artifacts/ws63-audio/hi3372-tx-wire-gated-window-20261213/observe/23121309.uart.bin'

    @unittest.skipUnless(uart.exists(),'archived TX_WIRE serial receipt')
    def test_one_program_per_group_is_required(self):
        data = self.uart.read_bytes()
        startup = f.tx_pd_startup(data)
        span = f.program_span(data,startup)
        self.assertEqual((span['first_wire_base'],span['last_wire_base'],span['programmed']),(14,111,98))
        self.assertEqual(span['retained_txpd_events'],[14,15,16,17])
        for before,after in [(b'groups=98 quota_waits=0',b'groups=99 quota_waits=0'),
                             (b'descriptor_base=112 wire_base=111',b'descriptor_base=113 wire_base=112'),
                             (b'ticket=98 bytes=320 event=111',b'ticket=98 bytes=320 event=110'),
                             (b'faults=0 new_packets=1',b'faults=1 new_packets=1'),
                             (b'source_generation=1 ticket=98',b'source_generation=2 ticket=98'),
                             (b'armed=1 prog4=26352',b'armed=0 prog4=26352')]:
            with self.subTest(before=before):
                self.assertIn(before,data)
                bad = data.replace(before,after,1)
                with self.assertRaises(ValueError):
                    f.program_span(bad,f.tx_pd_startup(bad))


class Events(unittest.TestCase):
    def setUp(self):
        self.table = [dict(event=i,seed=64+16*i,t_rf=44,g_rf={'stay':44,'follow':42})
                      for i in range(3)]
        self.rows = [dict(centre_mhz=2446,seed=64+16*i,start=8000+160000*i) for i in range(3)]
        self.rows.append(dict(self.rows[-1],start=self.rows[-1]['start']+26000))

    def test_schedule_without_absolute_board_time(self):
        fit, = f.align(self.rows,self.table)
        self.assertEqual(fit['policy'],'stay')
        self.assertEqual([s['role'] for s in fit['assignment']],list('GGGT'))
        for row in self.rows:
            row['start'] += 78119
        other, = f.align(self.rows,self.table)
        self.assertEqual([s['delta_us'] for s in other['assignment']],[0]*4)

    def test_ambiguous_and_gapped_capture(self):
        self.assertGreater(len(f.align(self.rows[:1],self.table)),1)
        both = copy.deepcopy(self.table)
        for row in both:
            row['g_rf']['follow'] = 44
        self.assertEqual(len(f.align(self.rows,both)),2)
        self.assertFalse(f.align(self.rows+[self.rows[-1]],self.table))
        self.rows[-1]['start'] += 160000
        self.assertFalse(f.align(self.rows,self.table))
        self.assertFalse(f.align([],self.table))

    def test_counting_a_seed_or_carrier_alone_is_insufficient(self):
        for key in ('centre_mhz','seed'):
            wrong = copy.deepcopy(self.rows)
            wrong[1][key] -= 2
            self.assertEqual(f.align(wrong,self.table),[])

    def test_reject_duplicate_observations_and_partial_track(self):
        with self.assertRaises(ValueError):
            f.one(b'[AUDIOCTRL] X y=1 y=2','X')
        with self.assertRaises(ValueError):
            f.one(b'[AUDIOCTRL] X y=1\n[AUDIOCTRL] X y=2','X')
        with self.assertRaises(ValueError):
            f.predict(dict(event_track=dict(first=0,codes='1'),events=2))
        with self.assertRaises(ValueError):
            f.first_pd(dict(complete=False),self.table)

    def test_alias_review_cannot_use_controls_to_change_the_primary_assignment(self):
        for event in self.table:
            event['descriptor'] = {'kind':'fixture'}
        primary = [dict(p,status='crc24',length=324,cfo_khz=0,views=[1]) for p in self.rows]
        added = dict(primary[0],start=488000,seed=112,status='empty_control',length=0,centre_mhz=2434)
        self.table.append(dict(event=3,seed=112,t_rf=48,g_rf={'stay':48,'follow':14},descriptor={}))
        extra = [added,dict(added,start=added['start']+25904)]
        result = f.alias_review(primary,extra,self.table)
        self.assertEqual(result['grid_models']['headers_exact']['125'],[])
        self.assertEqual(result['grid_models']['headers_modulo']['125'],['stay'])
        self.assertEqual([p['us'] for p in result['pairs']],[1625,1619])
        self.assertFalse(result['unique_physical_centres'])
        self.assertEqual((result['slots'][-1]['bin_mhz'],result['slots'][-1]['model_mhz']),(2434,2450))
        self.assertEqual(f.alias_review(primary,[dict(added,seed=64)],self.table)['slots'],[])
        # An extra centre 16 MHz from the primary makes the identity ambiguous.
        for event in self.table:
            event['g_rf']['alias']=event['g_rf']['stay']-16
        self.assertEqual(f.alias_review(primary,extra,self.table)['slots'],[])

    def test_earliest_descriptors_and_retirement_coverage_are_distinct(self):
        for event in self.table:
            event['descriptor'] = {'kind':'fixture'}
        fit = f.align(self.rows,self.table)
        self.table[0]['t_rf']=46
        self.table[1]['t_rf']=58
        c=f.coverage(self.table,[dict(ticket=1,programmed=0,returned=1)],fit)
        self.assertEqual([e['region'] for e in c['by_event']],['edge','outside','primary'])
        self.assertEqual(c['first_pd'][0]['retirement']['predicted_t_mhz'],2460)
        self.assertIsNone(c['first_pd'][0]['program']['primary_t_crc_scan'])
        self.assertEqual(c['by_event'][2]['primary_t_crc_scan'],self.rows[-1]['start'])
        with self.assertRaises(ValueError):
            f.coverage(self.table,[],fit*2)
        self.table[2]['t_rf']=46
        with self.assertRaises(ValueError):
            f.coverage(self.table,[],fit)
