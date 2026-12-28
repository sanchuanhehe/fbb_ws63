from pathlib import Path
import sys,unittest,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import relay_quality as q
from opportunity_fold import fold,key


class Archived(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names=list(q.PINS)
        cls.results=[q.archived(n) for n in cls.names]
        cls.duplex=cls.results[-1]['directions']
        p=q.A/cls.names[0]
        cls.m=json.loads((p/'campaign.json').read_bytes())['expected_boards']['23121305']
        cls.d,_=q.pcm.pcm_boot_epoch((p/'23121305.uart.bin').read_bytes())

    def test_six_real_directions(self):
        expect=[('23121301',638,5,1,0,569),('23121305',638,5,4,0,491),
                ('23121305',636,0,2,1,561),('23121301',636,2,3,0,518),
                ('23121305',643,0,0,0,524),('23121301',643,0,0,0,398)]
        rows=[]
        for pair in self.results:
            self.assertFalse(pair['original_control_pass'])
            for d in pair['directions']:
                h=d['rx_descriptors']
                self.assertEqual(h['missing_done'],0)
                rows.append((d['tx_serial'],h['descriptors'],h['0x8001'],h['0x8008'],h['other_done'],d['callback_valid']))
                self.assertEqual(d['tx_owned_phy']['applied'],d['rx_pipeline']['peer_native_programmed'])
                self.assertEqual(d['tx_owned_phy']['scope'],'owned-construction-not-RF')
                self.assertEqual(sum(r['return_over_target'] for r in d['rx_windows']),d['consume_return']['over_target'])
                self.assertFalse(d['full_acceptance'])
        self.assertEqual(rows,expect)
        self.assertEqual(self.results[1]['directions'][0]['rx_descriptors']['other_signatures'],{'0xa000':1})

    def test_origins_are_independent(self):
        g,t=self.duplex
        for d,expected in [(g,(599,535,64,0,535,524,75,524)),(t,(600,401,197,2,401,398,195,396))]:
            a=d['tx_outcomes'];p=d['rx_pipeline']
            self.assertEqual((d['tx_generated'],a['unconfirmed'],a['expired'],a['cancelled'],
                              p['native_RX_offered'],d['consumed'],d['zero'],d['consume_return']['over_target']),expected)
        self.assertEqual([(s['callback'],s['host_push_late']) for s in g['rx_windows']],[(249,3),(275,8)])
        self.assertEqual([s['callback'] for s in t['rx_windows']],[193,205])
        self.assertEqual([t['rx_pipeline']['native_RX_blocked'],t['service_stopped'],t['rx_pipeline']['Host_dispatch_late']],[1,1,1])

    def test_overlap_and_omissions(self):
        r=self.results[0]['directions'][0]['rx_descriptors']
        self.assertEqual([r[k] for k in ('phase_or_error_rows','overlapping_observer_rows','error_rows_omitted')],[19,1,2])
        self.assertEqual(r['without_phase_or_error_row'],619)

    def test_no_fake_frequency(self):
        for d in self.duplex:
            self.assertEqual(d['per_channel'],{})
            for k in ('actual_channel_opportunities','events_without_rxpd','rssi_valid','actual_air_attempts','air_duplicates','actual_retries'):
                self.assertIsNone(d[k])
            self.assertIsNone(d['first_owned_nonempty_only']['rssi_dbm'])
        maps=self.results[-1]['shared_live_map_samples']
        self.assertEqual([r['counter'] for r in maps],[0,55,155,255,355,455,555])
        self.assertEqual([r['controller_map_bits'] for r in maps],[34,23,21,19,22,18,12])
        self.assertEqual([len(r['table45_intersection_mhz']) for r in maps],[7,7,5,5,6,6,3])
        self.assertEqual(maps[-1]['table45_intersection_mhz'],[2405,2409,2421])
        self.assertEqual(len(q.FOUR),18)
        self.assertNotIn(2425,q.FOUR.values())
        self.assertEqual([q.FOUR[k] for k in (2,25,73)],[2405,2429,2477])

    def test_masks(self):
        for raw,expect in [(0x8081,'0x8001'),(0x80c8,'0x8008'),(0x80c0,'clean'),(0xa000,'other_done'),
                           (0x8009,'other_done'),(8,'missing_done'),(0xffff,'other_done')]:
            self.assertEqual(q.signature(raw),expect)
        for raw in (True,65536,-1,0.0):
            with self.assertRaises(ValueError):q.signature(raw)
        for m in ('ff'*10,'00'*10,'01'):
            with self.assertRaises(ValueError):q.map_snapshot({'selected':m,'live':m})

    def test_unchanged_archives_and_identity(self):
        with self.assertRaises(ValueError):q.pinned(q.A/self.names[0]/'campaign.json','0'*64)
        x=q.local(self.d,self.m,'23121305')
        with self.assertRaises(ValueError):q.direction(x,x)
        with self.assertRaises(ValueError):q.local(self.d,dict(self.m,pcm_body_psk4m_version=0),'23121305')

    def test_native_tables(self):
        import link_review as links
        for build in links.BUILDS:
            image=links.linked(build)
            self.assertEqual(image['default_acb_minimum_image'],5)
            self.assertEqual(image['checked_sites'],62)
            self.assertIsNone(image['applicable_to_iob'])
            table=image['selected_control']
            self.assertEqual([table[k]['stock_total_bytes'] for k in
                 ('0x10','0x11','0x12','0x13','0x14','0x209')],[None,None,None,17,5,None])

    def test_malformed_records(self):
        changes=[(b'RX_PHASE result=0 generation=1',b'RX_PHASE result=0 generation=2'),
                 (b'RX_ERROR_ROW i=0 n=1 event=0 scheduled=0 status=32897',b'RX_ERROR_ROW i=0 n=1 event=0 scheduled=0 status=32904'),
                 (b'i=0 signature=32769 count=5',b'i=0 signature=32769 count=4'),
                 (b'RX_STATUS_BIN i=1 signature=32776',b'RX_STATUS_BIN i=1 signature=32769'),
                 (b'settled=638 normal=638',b'settled=637 normal=637'),
                 (b'TX_PHY version=1 generation=1',b'TX_PHY version=1 generation=2'),
                 (b'CYCLE_RX version=2 index=0 generation=1',b'CYCLE_RX version=2 index=0 generation=2'),
                 (b'over_target=569 tardiness_max_us=',b'over_target=568 tardiness_max_us=')]
        for pre,post in changes:
            with self.subTest(field=pre):
                self.assertIn(pre,self.d)
                with self.assertRaises(ValueError):q.local(self.d.replace(pre,post,1),self.m,'23121305')


class SyntheticOnly(unittest.TestCase):
    def setUp(self):
        self.d=dict(tx_serial='A',rx_serial='B',direction='G->T',tx_owner={'role':0},
             rx_owner=dict(parent=8,role=1,child=17,installation=2,handle=4),
             rx_native_events=dict(normal=4,settled=4,late=0,skipped=0,cancelled=0),
             rx_descriptors={'clean':2,'0x8001':1,'0x8008':0,'other_done':0,'missing_done':1,'descriptors':4},
             events_per_group=1,new_packets=1,flush_groups=1,callback_valid=2,
             rx_windows=[dict(generation=12,callback=1),dict(generation=14,callback=1)])
        self.s=key('fixture',self.d)
        self.x=(1,0x8081,None,None,None,None)
        self.y=(2,0x8080,True,False,True,(12,1))
        self.z=(3,0x0000,False,None,None,None)
        self.last=(4,0x8000,True,False,False,(14,1))
        self.rows=[(self.s,0,2405,[]),(self.s,1,2405,[self.x,self.y]),(self.s,2,2409,[self.z]),(self.s,3,None,[self.last])]
        self.receipts={(12,1),(14,1)}

    def check(self,rows):
        return fold('fixture',self.d,rows,self.receipts)

    def test_multiple_and_none_despite_equal_totals(self):
        result=self.check(self.rows)
        self.assertEqual(result['channel_unknown'],1)
        self.assertEqual(result['reviewed_links'],2)
        b=result['conditional']['2405']
        self.assertEqual([b[k] for k in ('settled','descriptors','zero_rxpd','multiple_rxpd','retry_yes','retry_unknown','linked_formal')],[2,2,1,1,1,1,1])
        self.assertEqual(result['conditional']['2409']['missing_done'],1)
        self.assertIsNone(result['rf_attempts'])

    def test_coverage(self):
        result=self.check([(self.s,0,2409,None)])
        self.assertEqual(result['conditional']['2409'],dict(settled=1,rxpd_coverage_unknown=1))
        self.assertEqual(result['conditional']['unknown']['rxpd_coverage_unknown'],3)
        self.assertEqual(sum(result['unlocated_descriptors'].values()),4)
        self.assertEqual(result['formal_without_join'],2)

    def test_reject_guesses_reuse_and_mixed_roles(self):
        cases=[self.rows+self.rows[:1],[(self.s,0,2425,None)],[(self.s,4,None,None)],
               [(self.s,0,2405,[self.x,self.x])],[(self.s,0,2405,[self.y,(4,*self.y[1:])])],
               [(self.s,0,2405,[(2,0x8000,3,None,None,None)])],[(self.s,0,2405,[(1,0x8001,None,None,None,(12,1))])],
               [(self.s,0,2405,[(1,0x8000,None,True,None,(12,1))])],
               [(self.s,0,2405,[(1,0x8000,None,False,None,(13,1))])],
               [(self.s[:-1]+(3,),0,None,None)],[(self.s[:1]+('B','A')+self.s[3:],0,None,None)],
               [(self.s,i,2405,[]) for i in range(4)]]
        for i,rows in enumerate(cases):
            with self.subTest(index=i),self.assertRaises(ValueError):self.check(rows)
        self.d['rx_native_events']['late']=1
        with self.assertRaises(ValueError):self.check([])


if __name__=='__main__':unittest.main(verbosity=2)
