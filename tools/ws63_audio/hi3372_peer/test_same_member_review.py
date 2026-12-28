"""Offline checks only. The failure cannot authorize another launch."""
import copy
import json
import unittest

import same_member_review as v
import same_member_archive as a


class Position(unittest.TestCase):
    def test_displacement(self):
        r = v.classify([(n,'x' if n==52 else 'empty') for n in range(50,350)],{51})
        self.assertEqual(r['1']['observed'],{'x':1})
        for k in ('-1','0','2'):
            self.assertEqual(r[k]['observed'],{'empty':1})
        with self.assertRaises(ValueError):
            v.classify([(51,'empty')]*300,{51})

    def test_prefix_has_to_cover_interval(self):
        w = dict(map=dict(sequence_base=50,t_indices=[3]))
        x = dict(codes='1'*53+'2'+'1'*296,legend={'1':'clean_zero','2':'clean_nonzero'},
                 kept=350,clean_nonempty=1)
        self.assertTrue(v.first_axis(w,x,[[1,52]])['evidence'][3]['t_formal'])
        for bad in (dict(kept=349),dict(clean_nonempty=2),dict(codes='1'*350)):
            self.assertRaises(ValueError,v.first_axis,w,x|bad,[[1,52]])
        self.assertRaises(ValueError,v.first_axis,w,x,[[1,52],[2,52]])


@unittest.skipUnless((v.fault.BASE/'result.json').is_file(),'requires the local 20261228 fault receipt')
class Failure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Recompute the joint from the sealed UART and G records, never
        # rebind a closed trial to the current device operators.
        proof=a.replay()
        cls.j=json.loads(a.archive._file(a.R/'fault-joint.json',proof['fault_joint_sha256']))
        cls.raw=a.archive._file(a.W/'observe/23121309.uart.bin',cls.j['evidence']['uart_sha256'])

    def test_stale_operator_rejected(self):
        self.assertRaisesRegex(ValueError,'unbound or changed command',v.review)

    @staticmethod
    def load(name):
        return v.read(v.fault.BASE/(name+'.bin'))

    def test_no_release(self):
        self.assertFalse(self.j['observation']['normal_release'])
        self.assertFalse(self.j['lifecycle']['g_group_removed'])
        self.assertFalse(self.j['lifecycle']['t_normal_exit'])
        self.assertFalse(self.j['g']['resources']['member_credit'])
        self.assertFalse(self.j['local_setup']['complete'])
        self.assertFalse(self.j['fault_only']['media_pass'])
        self.assertIsNone(self.j['windows'][1]['g_to_t']['receiver'])
        self.assertIsNone(self.j['independent_mic'])

    def test_direction_and_time(self):
        d = self.j['fault_only']
        self.assertEqual(d['t']['no_rx_us'],1000358)
        self.assertEqual(d['t']['retire_track']['source_counts'],[300,98])
        self.assertTrue(d['late_host_return']['reconciled'])
        self.assertEqual(d['g_final_credit'],16)
        for e,counts in zip(d['segments'],((300,59,267),(90,0,86))):
            self.assertEqual((e['g_to_t']['a4'],e['g_to_t']['rx']['valid_consumed'],
                              e['t_to_g']['dli_event_equal']),counts)
        self.assertEqual(d['first_axis']['by_offset']['1']['observed'],
                         {'clean_zero':209,'0x8001/0':27})
        self.assertEqual(self.j['earlier_axes']['v9']['by_offset']['1']['observed']['clean_nonzero'],193)

    def test_fault_ledger_mutations(self):
        for route,new in ((('association','protected'),False),
                          (('association','g_group','removes'),1),
                          (('g','member','host_clear'),1),
                          (('g','windows',0,'checks','stop'),False),
                          (('g','windows',1,'checks','start_reply'),False),
                          (('g','windows',1,'fangge','rx_dli_by_ramp',0,1),371),
                          (('g','credit_tail','samples','after','pending'),1),
                          (('g','transport','media_completions','conflict'),0),
                          (('binding','g_control_last'),False),
                          (('windows',1,'g_to_t','source','host_hci_a4_match'),False)):
            with self.subTest(path=route):
                j = copy.deepcopy(self.j)
                p = j
                for k in route[:-1]:
                    p = p[k]
                self.assertNotEqual(p[route[-1]],new)
                p[route[-1]]=new
                self.assertRaises(ValueError,v.fault_ledgers,j,self.raw,self.load)

    def test_fault_uart(self):
        for field in (b'epoch=4 error=0 value=03010200',b'last_rx_us=12183446',b'streaming_since_us=12183446',
                      b'handle=22 value=03010200',b'eligible=4 consumed=4',b'stop_kind=4',
                      b'generated=98 first_index=0',b'fault=-8 rx=0',b'queued=59 delivered=59',
                      b'unconfirmed=98 failed=0',b'count=2 overflow=0'):
            self.assertIn(field,self.raw)
            with self.subTest(field=field):
                self.assertRaises(ValueError,v.t_windows,self.raw.replace(field,field+b'1'),
                                  self.j['association']['binding'])

    def test_tail_not_positioned(self):
        summary = self.j['native_rx']
        self.assertEqual((summary['descriptors'],summary['kept'],summary['not_positioned']),(493,384,109))
        for token in (b'overflow=109',b'discontinuities=0',b'codes=',
                      b'normal=493',b'offset=0 codes=',b'first_gt4=324'):
            self.assertIn(token,self.raw)
            with self.subTest(token=token):
                self.assertRaises(ValueError,v.rx_summary,self.raw.replace(token,token+b'1',1))


if __name__=='__main__':
    unittest.main()
