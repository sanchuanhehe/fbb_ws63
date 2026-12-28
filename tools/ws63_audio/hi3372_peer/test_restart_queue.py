"""Synthetic local G receipts. No hardware, firmware or captured payloads."""
from copy import deepcopy
import struct
import unittest

import restart_queue as q


def fixture():
    ident = dict(generation=7,conn=1,member=162)
    slot = dict(ident,set=8,slot=0)
    b = dict(instant=51000,g_generation=7,g_connection=1,g_local_group=0,g_handle=162,
             external_set=8,label=0,member_slot=0)
    hand,dispatch = [dict(slot,version=2,group_handle=0,windows=[]) for _ in range(2)]
    hand['checks'] = dict(bound=True,clean=True,entered_matches_sdk=True,all_returned_ok=True)
    dispatch['comparable'] = True
    g = dict(windows=[],transport=dict(tx_handoff=hand,tx_dispatch=dispatch),
             paths=dict(generation=7,connection=1,handle=162,group_handle=0,
                        set=8,label=0,initialized=True,ready=True,conflicts=0),
             local_ap=slot,media_clock=dict(generation=7,consistent=True),
             checks=dict(first_tx_handoff=True),
             first_tx_icb=dict(slot,psn=0,ramp_index=0,complete_vector=True,psn_matches_ramp=True,
                               ts=0,pb=0,returned=1,transport_return=0,observed_us=1003000))
    joint = dict(binding=dict(g_member_linked=True,g_paths_installed=True),g=g,
                 association=dict(binding=b,protected=True,labels=True,t_install=True,b2_queue=True),
                 windows=[],installation_points=dict(points=[{}, {}, dict(point=2,accepted=1,header=0,
                                                          valid=True,begin_us=1003100,end_us=1003600)]))
    raw = bytearray(struct.pack('<II',0x31305152,648))
    for i,n in enumerate((300,15)):  # preserve a second-window failure after both reads
        base,psn = 1000000+i*3580000,300*i
        end = base+10000*n
        ids = list(range(n))
        lead = dict(ident,begin=base-400000,due=base,observed=base+500,complete=True)
        f = dict(ident,tx_indices=ids,source_begin=base,source_end=end,accepted=n,generated=n,
                 first_generated=base+1100,last_generated=end-8900)
        cmd = dict(ident,begin_us=base-450000,end_us=base-410000,remote_stop=1-i,stopped=1-i)
        edge = dict(identity=slot,samples=dict(source_linked=dict(authorized=1,observed_us=base-401000),
                    peer_stop_exit=dict(observed_us=end+10000)))
        g['windows'].append(dict(number=i+1,prefix='' if i else 'first-',fangge=f,rx_lead=lead,
                            methods=cmd,boundary=edge,checks=dict(start_reply=True,same_owner=True,
                            stop=not i,boundary_state=not i)))
        hand['windows'].append(dict(psn_base=psn,sdk_indices=ids,entered_indices=ids,returned_ok_indices=ids,
                                    late_indices=[],returned_error_indices=[]))
        dispatch['windows'].append(dict(psn_base=psn,host_indices=ids,hci_indices=ids,returned_indices=ids))
        src = dict(psn_base=psn,sdk_indices=ids,returned_a4_indices=ids,host_hci_a4_match=True,
                   accepted=n,generated=n,origin_us=base,end_us=end,first_us=base+1100)
        joint['windows'].append(dict(g_to_t=dict(source=src)))
        for index in (0,8):
            event = 51+358*i+index
            due = base+(index+1)*10000
            raw += struct.pack('<QQQIIII',due-4500,due-4200,due,7,3*i,index+1,1)
            # BN=1, clean/bit0/other counts are cumulative within each statistics interval.
            done = event-400*i
            counts = struct.pack('<3I11H2B',event,51000+event*80,51012+32000*i,
                       1,2,0,4,done-6,done+1-i,done,0,0,0,320,0,0)
            queue = struct.pack('<H6B4I',index,0,3,1,1,1,1,54,2,0,52+psn+index)
            raw += (counts+queue)*2
    return raw,joint


class RestartTest(unittest.TestCase):
    def setUp(self):
        self.raw,self.joint = fixture()

    def decode(self):
        return q.decode_restart_queue(self.raw,self.joint)

    def setfield(self, point, offset, value, fmt='I', both=True):
        for i in range(2 if both else 1):
            struct.pack_into('<'+fmt,self.raw,8+point*160+offset+60*i,value)

    def test_past_before_possible_supply(self):
        original = deepcopy(self.joint)
        result = self.decode()
        a,b = result['windows']
        self.assertEqual(result['relation'],'same_projection')
        self.assertEqual(a['classification'],'no_past_target_observed')
        self.assertEqual(b['classification'],'past_before_earliest_supply')
        self.assertEqual(b['points'][1]['psn_candidate'],308)
        self.assertEqual(b['points'][1]['target_minus_event'],-57)
        self.assertEqual(self.joint, original)

    def test_new_anchor_or_changed_projection(self):
        for point in (2,3):
            self.setfield(point,84,411)
            self.setfield(point,92,300)
            self.setfield(point,96,409+(point-2)*8)
        report = self.decode()
        self.assertEqual(report['relation'],'new_psn_anchor')
        self.assertEqual(report['windows'][1]['classification'],'observed_after_start_only')
        for point in (2,3):
            self.setfield(point,84,111)
            self.setfield(point,92,0)
        self.assertEqual(self.decode()['relation'],'projection_changed')

    def test_after_reset_first_end_has_no_matching_start(self):
        for point in (2,3):
            self.setfield(point,84,411)
            self.setfield(point,92,300)
            self.setfield(point,96,409+(point-2)*8)
            self.setfield(point,62,8+(point-2)*8,'H')
        w = self.decode()['windows'][1]
        self.assertEqual(w['classification'],'no_past_target_observed')
        self.assertEqual([p['position'] for p in w['points']],['current','current'])
        p = w['points'][0]
        self.assertEqual((p['first_count']['event'],p['first_count']['code9'],p['paired_ends']),(409,9,8))
        for starts in (7,10):
            self.setfield(2,62,starts,'H')
            self.assertEqual(self.decode()['windows'][1]['classification'],'unknown')
        self.setfield(2,62,8,'H')
        self.setfield(2,70,1,'H')
        self.setfield(3,70,1,'H')
        self.assertEqual(self.decode()['windows'][1]['classification'],'unknown')

    def test_target_behind_later_read_alone_insufficient(self):
        # Candidate 1 was still possible after the first read. No supplier timestamp for it.
        self.setfield(1,96,53)
        self.assertEqual(self.decode()['windows'][0]['classification'],'observed_after_start_only')
        self.setfield(1,96,52)
        self.assertEqual(self.decode()['windows'][0]['classification'],'unknown')

    def test_strict_before_and_same_window(self):
        # Same target as the first observation's group is not a closed earlier group.
        for point in (2,3):
            self.setfield(point,84,103)
            self.setfield(point,96,401+(point-2)*8)
        self.assertEqual(self.decode()['windows'][1]['classification'],'observed_after_start_only')
        self.setfield(3,48,90000)
        w = self.decode()['windows'][1]
        self.assertEqual(w['classification'],'unknown')
        self.assertNotIn('nonempty_head_delta',w['points'][1])

    def test_both_readings_and_shapes_retained(self):
        self.setfield(3,78,1,'B',False)
        w = self.decode()['windows'][1]
        p = w['points'][1]
        self.assertEqual((p['first']['depth'],p['last']['depth']),(1,0))
        self.assertIsNone(p['psn_candidate'])
        self.assertEqual(w['classification'],'unknown')
        self.assertEqual(self.decode()['relation'],'unknown')

    def test_missing_clock_and_first_handoff(self):
        self.joint['g']['first_tx_icb']['observed_us']+=3000
        self.assertEqual(self.decode()['windows'][0]['classification'],'unknown')
        del self.joint['g']['media_clock']
        self.assertTrue(all(w['issue'] for w in self.decode()['windows']))

    def test_reset_and_phase_without_fixed_reset_groups(self):
        # A different origin and a phase on the last eligible tick.
        for point in (2,3):
            done = 8+8*(point-2)
            self.setfield(point,48,51000+401*80+79)
            self.setfield(point,60,done-6,'H')
            self.setfield(point,62,done,'H')
            self.setfield(point,64,done,'H')
        w = self.decode()['windows'][1]
        self.assertEqual(w['classification'],'past_before_earliest_supply')
        self.assertEqual([p['counter_origin'] for p in w['points']],[401,401])
        self.assertEqual(w['points'][0]['first_count']['event'],409)
        self.assertEqual(w['points'][0]['first_count']['code9'],8)
        self.setfield(2,48,51000+401*80+80)
        self.assertEqual(self.decode()['windows'][1]['classification'],'unknown')

    def test_no_rescue_of_invalid_or_unbound_reads(self):
        self.setfield(2,36,0,both=False)
        self.assertEqual(self.decode()['windows'][1]['classification'],'unknown')
        self.setfield(2,36,1,both=False)
        self.setfield(2,64,409,'H')
        self.setfield(2,62,410,'H')
        self.assertEqual(self.decode()['windows'][1]['classification'],'unknown')
        self.setfield(0,48,51000+80+14)
        self.setfield(0,62,51,'H')
        self.setfield(0,64,50,'H')
        self.assertEqual(self.decode()['windows'][0]['classification'],'unknown')

    def test_clock_wrap_only(self):
        anchor = (1<<30)-10000
        self.joint['association']['binding']['instant'] = anchor
        for k,event in enumerate((51,59,409,417)):
            self.setfield(k,44,(anchor+80*event)%(1<<30))
            self.setfield(k,48,(anchor+32000*(k//2)+12)%(1<<30))
        self.assertEqual(self.decode()['relation'],'same_projection')

    def test_extent_absence(self):
        for raw in [self.raw[:-1],self.raw+b'\0',b'BAD!'+self.raw[4:]]:
            with self.assertRaises(ValueError):
                q.decode_restart_queue(raw,self.joint)
        self.assertEqual(q.decode_restart_queue(bytes(648),self.joint)['relation'],'unknown')
        self.raw[8+160*3:]=bytes(160)
        self.assertEqual(self.decode()['windows'][1]['points'][1]['issue'],'not sampled')

    def test_reject_ambiguous_local_read(self):
        before = self.raw[:]
        for off,v,fmt,both in [(0,4588001,'Q',False),(8,4587500,'Q',False),(16,4590001,'Q',False),
                  (24,8,'I',False),(28,2,'I',False),(32,9,'I',False),(36,0,'I',False),
                  (40,410,'I',False),(44,1,'I',True),(48,40000,'I',True),(56,7,'H',True),
                  (62,415,'H',True),(66,1,'H',True),(76,10,'H',False),(78,1,'B',False),
                  (79,1,'B',True),(80,0,'B',True),(82,2,'B',True),(83,0,'B',True),
                  (84,1,'I',True),(88,3,'I',True),(92,299,'I',True),(96,351,'I',True)]:
            with self.subTest(offset=off):
                self.raw=before[:]
                self.setfield(2,off,v,fmt,both)
                self.assertEqual(self.decode()['windows'][1]['classification'],'unknown')

    def test_owner_psn_and_preceding_stop(self):
        original = self.joint
        for mutate in (lambda j:j['association']['binding'].update(g_handle=163),
                       lambda j:j['g']['windows'][0]['checks'].update(stop=False),
                       lambda j:j['g']['windows'][1]['rx_lead'].update(complete=False),
                       lambda j:j['g']['transport']['tx_dispatch']['windows'][1].update(psn_base=0),
                       lambda j:j['g']['transport']['tx_handoff']['windows'][1].update(late_indices=[0]),
                       lambda j:j['windows'][1]['g_to_t']['source'].update(returned_a4_indices=[0]),
                       lambda j:j['g']['windows'][1]['fangge']['tx_indices'].__setitem__(0,1)):
            self.joint=deepcopy(original)
            mutate(self.joint)
            self.assertEqual(self.decode()['windows'][1]['classification'],'unknown')


if __name__ == '__main__':
    unittest.main()
