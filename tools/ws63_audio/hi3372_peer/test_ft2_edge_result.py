"""Sealed FT2 RS02, original snapshots and deliberately inconsistent copies."""
from copy import deepcopy
from unittest import TestCase
import ft2_edge_result as er


class EdgeResult(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=er.join(detail=True)
        _,_,frozen=er.inputs()
        cls.f=frozen['result']

    def test_axis_and_original(self):
        r=self.r
        self.assertTrue(r['normal_release'])
        self.assertIs(r['media_pass'],False)
        self.assertFalse(r['full_acceptance'])
        self.assertIsNone(r['latency'])
        self.assertIsNone(r['g_dli_watermark'])
        self.assertTrue(r['restart']['absolute_deadline_checked'])
        self.assertEqual(r['restart']['reasons'],[1])
        self.assertEqual(r['restart']['second_psn'],359)
        self.assertEqual([(x['first_t'],x['first_g'],x['common']) for x in r['overlap']],
                         [(14,52,262),(373,411,262)])
        self.assertEqual(sum(x['counts']['both'] for x in r['overlap']),373)
        self.assertEqual([w['g_to_t']['consumed'] for w in r['windows']],[212,209])
        self.assertEqual([w['t_to_g']['consumed'] for w in r['windows']],[254,256])
        self.assertEqual([x['totals'].get('clean_0',0) for x in r['census']],[0,0])
        self.assertIsNone(r['quality']['actual_channel_opportunities'])
        self.assertEqual(r['quality']['r8_index_agreement']['retire'],600)

    def test_no_drain_silence_substitution(self):
        for w,x in zip(self.f['t']['windows'],self.r['windows'],strict=True):
            t=x['t_sink']
            self.assertEqual(t['cursor'],295)
            self.assertIsNone(t['zero_timestamps'])
            self.assertEqual(t['drain_gaps']+t['zeros']+t['leading_gap'],x['g_to_t']['missing'])
            for field,k in [('tail','expired'),('rx','valid_consumed'),('core_rx','skipped')]:
                a=deepcopy(w)
                a[field][k]+=1
                with self.assertRaises(ValueError):er.sink_edges(a)

    def test_ticket_replacement(self):
        events=er.m.turn.decode(er.pinned(er.W/'observe/23121309.uart.bin',er.UART))['events']
        for w,group in zip(self.f['windows']['windows'],self.f['paired_events'],strict=True):
            for key in ('g_dli','ticket','retire_event'):
                rows=deepcopy(group['tickets'])
                n=next(i for i,t in enumerate(rows) if t['g_dli'] is not None)
                rows[n][key]+=2
                with self.assertRaises(ValueError):er.pair_tickets(rows,events,w['g_rx'])

    def test_no_cross_generation(self):
        rows=deepcopy(self.r['quality']['events'])
        rows[52]['t_program']['window']=2
        with self.assertRaises(ValueError):er.simultaneous(rows,1)
        with self.assertRaises(ValueError):er.simultaneous(rows,2)
