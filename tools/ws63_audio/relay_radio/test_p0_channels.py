"""Offline P0 and negative record mutations only. No generic live-file arguments."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import p0_channels as x


class P0(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c,cls.d=x.source()
        cls.s=x.summarize(cls.c,cls.d,detail=True)

    def test_three_populations(self):
        p=self.s['population']
        self.assertEqual(p['events'],726)
        self.assertEqual(p['g_to_t_native'],dict(clean_0=286,clean_324=291,other_done=8,
                         **{'0x8001':111,'0x8008':30}))
        self.assertEqual(p['t_to_g_program'],dict(tickets=600,cross=104,g_callback=492))
        self.assertEqual(p['t_returns'],dict(tickets=600,multiple=78,one=444,no_return=204))
        b=self.s['by_t_rx']
        self.assertEqual(b['0x8001']['t_returns']['no_return'],88)
        self.assertEqual(b['other_done']['t_returns']['no_return'],6)
        self.assertEqual(b['0x8008']['t_to_g_program'],dict(tickets=21,cross=0,g_callback=20))
        self.assertEqual(self.s['by_t_program']['0']['events'],126)
        self.assertEqual([self.s['by_g_axis'][k]['t_to_g_program']['tickets'] for k in ('1','2')],[263,262])

    def test_projection_not_radio(self):
        s=self.s
        self.assertEqual(len(s['projected_mhz']),33)
        self.assertEqual(sum(b['events'] for b in s['projected_mhz'].values()),726)
        self.assertEqual(s['r8_index_agreement'],dict(rows=600,retire=600,program=497,cross=104,
                         cross_same_centre=1,cross_retire_match=104,same_retire_match=496))
        self.assertEqual(s['bands']['2408..2414']['in'],dict(t_rx=73,t_rejected=11,
                         t_same_return=50,g_missing=4,g_missing_events=[165,194,373,607]))
        self.assertEqual(s['bands']['2408..2414']['out']['t_same_return'],446)
        self.assertEqual(s['bands']['2408..2414']['out']['g_missing'],0)
        self.assertEqual((s['unknown_actual_channel'],s['measured_channel_rows']),(726,0))
        for k in ('rf','actual_retries','air_duplicates','actual_air_attempts','g_rx_event_identity',
                  'tx_acknowledged','rssi_valid','original_media'):
            self.assertIsNone(s[k])
        self.assertFalse(s['full_acceptance'])
        self.assertEqual(s['per_channel'],{})
        self.assertIsNone(s['actual_channel_opportunities'])

    def test_index_is_only_compared(self):
        c=copy.deepcopy(self.c)
        for t in (c['paired'][0]['tickets'][0],c['turn']['tickets'][0]):t['r8']^=1
        s=x.summarize(c,self.d)
        self.assertEqual(s['r8_index_agreement']['retire'],599)
        self.assertEqual(s['projected_mhz'],self.s['projected_mhz'])
        self.assertEqual(s['measured_channel_rows'],0)

    def test_refuse_wrong_map_or_identity(self):
        for k,path,value in (('assoc',['association','maps','switches'],1),
             ('owner',['association','maps','plan','handle'],2),
             ('wrong generation',['association','binding','g_generation'],2),
             ('mask',['association','maps','child_sed'],'00'*10),
             ('sync high',['association','phy','sync3'],0),
             ('ticket',['turn','tickets',3,'ticket'],1),
             ('G ordinal',['paired',0,'tickets',0,'g_dli'],999),
             ('credit',['media','t_ledger','outcomes','unconfirmed'],599),
             ('axis',['turn','axes',1,'first'],50)):
            with self.subTest(k=k):
                c=copy.deepcopy(self.c)
                row=c
                for a in path[:-1]:row=row[a]
                row[path[-1]]=value
                self.assertRaises(ValueError,x.rows,c,self.d)
        for k in ('status','event','raw11'):
            d=copy.deepcopy(self.d)
            d['events'][1][k]^=1
            self.assertRaises(ValueError,x.rows,self.c,d)
        self.assertRaises(ValueError,x.rows,self.c,self.d|dict(events=self.d['events'][:-1]))


if __name__=='__main__':unittest.main()
