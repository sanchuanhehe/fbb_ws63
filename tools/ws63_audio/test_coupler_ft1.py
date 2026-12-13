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


def waveform(sync, data, offset, block):
    tone = 3.042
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

    def test_dual_dedup_requires_scan_fields_and_data(self):
        a = dict(start=8,channel=1,centre_mhz=2444,seed=80,status='crc24',crc24={'installed':True},
                 header28=15,length=1,opaque_sha256='a')
        b = dict(a,channel=2)
        self.assertEqual(f.combine([a,b])[0]['views'],[1,2])
        for change in (dict(seed=64),dict(centre_mhz=2446),dict(start=9),dict(header28=16),
                       dict(status='bad_data'),dict(channel=1),dict(opaque_sha256='b')):
            self.assertEqual(len(f.combine([a,b|change])),2)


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
