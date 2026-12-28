"""Pinned P0 companion shape and synthetic PH01 only. P0 has no PH01."""
import copy
import json
import struct
import unittest

import ft2_p0_join as old
import ft2_phase_origin as p


@unittest.skipUnless((old.RESULT/'input.sha256').exists(), 'sealed P0 not installed')
class PhaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fetch, uart, _ = old.capture()
        a = old.association(fetch, uart, old.m.group.lifetime(fetch))
        j, media = old.m._windows(fetch, uart, a)
        cls.j, cls.binding, cls.projection = j, a['binding'], media['projection']
        g, projection = j['g'], cls.projection
        w = g['windows'][0]
        f, lead = w['fangge'], w['rx_lead']
        hz = g['media_clock']['hz']
        cls.hz = hz
        tick = p.systick_origin(lead['begin'],hz)
        def t(delta):
            return (tick+delta)*1000000//hz
        def ceil(us):
            return t((us*hz+999999)//1000000-tick)
        # Deliberately synthesize a single new START in the last two reads.
        instant, anchor = projection['instant'], projection['anchor']
        data = bytearray(struct.pack('<4IQ4H',0x31304850,1,5,3,t(-110),1,162,1,0))
        for begin,end,n in ((-70,-59,10),(-10,0,11)):
            data += struct.pack('<QQIIIHH',t(begin),t(end),10,instant+800,instant+12,n,10)
        for n in (1,9,250,270,290):
            base = f['source_begin']+(n-1)*10000
            gen = f['first_generated'] if n==1 else ceil(base+1100)
            last = min(f['last_consume'],ceil(base-8000))
            data += struct.pack('<QQQQQII',gen,ceil(gen+250),ceil(gen+2500),ceil(gen+2800),last,n,1)
            event = anchor+n-1
            # The two increments are intentionally separate.
            data += struct.pack('<IIIHHHBB',event,event-1,event-1 if n>1 else 0xffffffff,event,event,n-1,1,1)
            data += struct.pack('<IIIHHHBB',event,event,event,event+1,event,n,0,1)
        assert len(data)==536
        cls.fixture = bytes(data)

    def read(self, data=None, *, j=None, binding=None, **kw):
        kw.setdefault('projection',self.projection)
        return p.read_origin(self.fixture if data is None else data,
                             self.j if j is None else j,
                             binding=self.binding if binding is None else binding,**kw)

    def change(self, off, fmt, value):
        data = bytearray(self.fixture)
        struct.pack_into('<'+fmt,data,off,value)
        return data

    def test_phase(self):
        r = self.read()
        json.dumps(r, allow_nan=False)
        self.assertEqual(r['issues'],[])
        self.assertIsNone(r['rf'])
        e = r['edge']
        self.assertEqual((e['first_event'],e['nominal_due_event'],e['anchor_minus_nominal']),(10,50,0))
        self.assertEqual(e['bracket_bound_us'],e['edge_span_us']+60)
        self.assertEqual(e['due_us']-e['lead_begin_us'],400000)
        self.assertEqual([z['n'] for z in r['points']],[1,9,250,270,290])
        for z in r['points']:
            self.assertEqual(z['pre']['group_minus_event'],-1)
            self.assertEqual(z['post']['target_minus_unseen'],-1)
            self.assertEqual((z['delta']['group'],z['delta']['event']),(1,0))
            self.assertTrue(z['post']['matches_latest'])
        self.assertIsNone(r['points'][0]['pre']['target_minus_unseen'])
        self.assertEqual(r['points'][0]['pre']['raw_target'],0xffffffff)
        self.assertEqual((r['second']['gap_us'],r['second']['residual_us']),(3572755,-7245))

    def test_absent(self):
        r = self.read(bytes(536))
        self.assertFalse(r['observed'])
        self.assertIsNone(r['edge'])
        self.assertEqual(r['second']['psn'],359)
        r = self.read(projection=None)
        self.assertIsNone(r['second']['anchor'])
        self.assertIsNone(r['edge']['anchor_minus_nominal'])
        self.assertIsNone(r['points'][1]['pre']['matches_latest'])
        data = bytearray(self.fixture)
        data[96:184]=bytes(88)
        a,b,*_ = self.read(data)['points']
        self.assertFalse(a['observed'])
        self.assertTrue(b['post']['valid'])
        data[96:]=bytes(440)
        data[8]=4
        self.assertIsNone(self.read(data)['edge'])

    def test_bad_shape_identity_and_clock(self):
        for data in (self.fixture[1:],self.fixture+b' ',None,'a'*536):
            with self.assertRaises(ValueError):
                p.read_origin(data,self.j,binding=self.binding)
        for off,fmt,v in [(0,'I',0),(4,'I',2),(8,'I',4),(12,'I',17),(24,'H',2),(26,'H',163),
                          (28,'H',2),(30,'H',1),(16,'Q',1),(72,'Q',7167887),
                          (92,'H',10),(92,'H',12),(94,'H',9),(84,'I',54041),(88,'I',53253),
                          (96,'Q',7569750),(104,'Q',1),(120,'Q',0),(128,'Q',0),(136,'I',9),
                          (140,'I',0),(163,'B',2),(183,'B',2)]:
            with self.subTest(offset=off,value=v), self.assertRaises(ValueError):
                self.read(self.change(off,fmt,v))

    def test_windows_and_binding(self):
        for key in ('anchor','instant','epoch','first_unseen_start','source_delta_us','second_psn',
                    'index0_target','residual_us','start_seen','paired_ends'):
            with self.subTest(field=key), self.assertRaises(ValueError):
                self.read(projection=self.projection|{key:self.projection[key]+1})
        with self.assertRaises(ValueError):
            self.read(binding=self.binding|dict(g_handle=161))
        for key in ('clock','early_a4','short_lead','second_owner','gap','sdk'):
            j=copy.deepcopy(self.j)
            g=j['g']
            if key=='clock':g['media_clock']['consistent']=False
            if key=='early_a4':g['first_tx_icb']['observed_us']=g['windows'][0]['fangge']['first_generated']
            if key=='short_lead':g['windows'][0]['rx_lead']['due']-=1
            if key=='second_owner':g['windows'][1]['fangge']['member']=0xa1
            if key=='gap':j['windows'][1]['g_to_t']['source']['psn_base']+=2
            if key=='sdk':j['windows'][0]['g_to_t']['source']['returned_a4_indices']=[0]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.read(j=j,projection=None)

    def test_boundaries(self):
        tick=p.systick_origin(7167886,self.hz)
        def before(ticks):
            return (tick-ticks)*1000000//self.hz
        for start,finish in ((135,130),(80,11)):
            x=bytearray(self.fixture)
            struct.pack_into('<Q',x,16,before(150))
            struct.pack_into('<QQ',x,32,before(start),before(finish))
            with self.assertRaises(ValueError):
                self.read(x)

    def test_async_and_non_atomic(self):
        # Simulated post-return A4, no claim that the real P0 had this order.
        later=copy.deepcopy(self.j)
        later['g']['first_tx_icb']['observed_us']=7574897
        ad=self.read(j=later)['points'][0]
        self.assertGreater(ad['a4_minus_return_us'],0)
        self.assertIsNone(ad['pre']['latest_target'])
        # A new observed event with a START clock origin reset must not be
        # repaired by equating the group counter or subtracting an epoch.
        changed=self.change(164,'I',451)
        post=self.read(changed)['points'][0]['post']
        self.assertIsNone(post['target_minus_unseen'])
        self.assertEqual((post['event'],post['group']),(451,50))
        # The upper half sentinel is not an actual target, even after SDK return.
        post=self.read(self.change(172,'I',0xffffffff))['points'][0]['post']
        self.assertIsNone(post['target_minus_unseen'])
        self.assertIsNone(post['matches_latest'])

    def test_no_repairs(self):
        for offset,fmt,value in ((183,'B',0),(178,'H',49),(176,'H',52),(180,'H',52)):
            r=self.read(self.change(offset,fmt,value))
            self.assertIsNone(r['points'][0]['post']['first_unseen_start'])
            self.assertIsNone(r['points'][0]['delta'])
            self.assertTrue(r['issues'])
            self.assertEqual(r['points'][-1]['post']['target_minus_unseen'],-1)
        r=self.read(self.change(172,'I',49))
        self.assertFalse(r['points'][0]['post']['matches_latest'])
        self.assertEqual(r['points'][0]['post']['raw_target'],49)


if __name__=='__main__':
    unittest.main()
