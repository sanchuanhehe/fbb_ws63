"""Synthetic fixed G v1 metadata. The RX_LABEL journal supplied only the two prefixes."""
import unittest

import member_events as events


class MemberEventsTest(unittest.TestCase):
    def setUp(self):
        # Unequal synthetic latency fields expose direction swaps. No media or RF bytes.
        self.raw = bytearray.fromhex(
            '01000000 0100 a200 08 02 02 00 07 00 0000 '
            '61002400 000100a20008002800 102700 112700 0101 0101 01 00 0101 0000 0000 40014001 47014701 01 '
            '62002300 00000100a200 b20c00 b20c00 102700 112700 0101 0000 0303 01 0101 0101 47014701 2800 00')
        wire = '080010270010270001012800000100010001400140014701470100000101000003030101'
        b = bytearray(60)
        b[:8] = bytes.fromhex('b000380008005000')
        b[15:23] = (10000 | (10000<<20)).to_bytes(5,'little') + bytes([17,1,1])
        b[33] = b[41] = 1
        b[42:50] = bytes.fromhex('b20c00b20c0000f5')
        b[50:] = (320 | 320<<13 | 327<<26 | 327<<39 | 13<<52 | 13<<64).to_bytes(10,'little')
        b2 = 'b20021080000c8cd0000'+'00'*26
        self.binding = dict(g_generation=1,g_connection=1,g_handle=162,g_local_group=0,external_set=8,
                            member_slot=0,label=0,t_acb=0,instant=52680,pid='112233',b2=b2)
        self.trace = dict(generation=1,conn=1,handle=162,set=8,complete=True,overflow=0,entries=[
            dict(stage='retire',opcode=0xa80f,length=36,detail=0,prefix='000100a200080028'),
            dict(stage='retire',opcode=0xa812,length=35,detail=0,prefix='00000100a200b20c')])
        self.paths = dict(generation=1,connection=1,handle=162,set=8,group_handle=0,label=0,
            ready=True,conflicts=0,same_member=True,operations=[
                dict(name=('set_tx','set_rx')[i],confirmed=True,opcode=0x280d,direction=i,
                     callback=dict(direction=i,connection=1,set=8,label=0,status=0),
                     command='a2000'+str(i)+'00'*10,completion='0d280100a200') for i in range(2)])
        owner = dict(generation='9',acb='0')  # T and G have independent generation counters.
        self.b0 = dict(owner,opcode='00b0',pdu=b.hex(),protection='3840')
        self.radio = dict(owner,pid='112233',period_g='10000',period_t='10000',frame='0',
            bw='1',pilot='3',pdu_g='327',pdu_t='327',slot_g='13',slot_t='13',stage='6',result='0')
        self.ctrl = dict(protected=True,
            controller=dict(configured=True,transport_verified=True,set_opcode=0x2811,
                record=dict(set_wire=wire,sent_wire=wire,generation=1,connection=1,group_handle=0,member_handle=162),
                raw_set=dict(status=0,returned_set=8,returned_member_count=1,returned_member_handle=162)),
            open=dict(label_before_create=True,member_hci=self.trace,host_paths=self.paths,
                vendor_install=dict(confirmed=True),vendor_radio=dict(confirmed=True,profile=[self.radio],
                    maps=[dict(phase_us='5000')]),
                vendor_context=dict(confirmed=True,records=[dict(owner,group='8',label='0',member='0',
                    ticks='80',sdu_g='320',sdu_t='320',instant='52680')]),
                vendor_ingress=dict(complete=True,records=[self.b0,dict(owner,opcode='00b2',pdu=b2,protection='3840')])))
        self.auth = dict(generation=1,conn=1,state=17,indication=dict(crypto_algo=2,integr_chk_ind=0))
        self.choice = dict(generation=9,acb=0,crypto_algo=2,integr_chk_ind=0,key_deriv_algo=2,protection=3840)
        self.tx = dict(generation=1,conn=1,set=8,slot=0,member=162,complete_vector=True,pb=0,ts=0,
                       returned=1,transport_return=0,psn_matches_ramp=True,
                       psn=0,length=329,dli_extent=324,sdu_field=320,prefix='a4a200440100004001')

    def replay(self, raw=..., version=1):
        return events.member_events(self.raw if raw is ... else raw,self.binding,self.ctrl,
                                    self.auth,self.choice,self.tx,version=version)

    def test_layout_and_limits(self):
        result = self.replay()
        self.assertEqual(events.SIZE,96)
        self.assertTrue(result['complete'],result['issues'])
        self.assertEqual(result['raw_hex'],self.raw.hex())
        self.assertEqual(result['reference']['b0_slot_ticks'],[13,13])
        self.assertEqual(result['reference']['t_parent_relative_phase_us'],5000)
        self.assertEqual(result['observed']['label']['fields']['max_sdu'],[320,320])
        e = result['observed']['established']['fields']
        self.assertEqual((e['max_pdu'],e['interval'],e['pilot']),([327,327],40,[3,3]))
        self.assertEqual(e['latency_us'],[10000,10001])
        self.assertIsNone(result['status_8010_is_mic'])
        self.assertIsNone(result['engine_execution'])
        for version in (0,2,True):
            with self.assertRaises(ValueError):
                self.replay(version=version)
        for raw in (None, self.raw[:-1], self.raw+b'\0'):
            with self.assertRaises(ValueError):
                self.replay(raw)

    def test_each_record_byte_is_checked(self):
        for i in range(96*8):
            raw = self.raw.copy()
            raw[i//8] ^= 1<<(i%8)
            with self.subTest(bit=i):
                self.assertFalse(self.replay(raw)['complete'])

    def test_missing_or_other_body_is_never_inferred(self):
        self.raw[12] = 3
        self.raw[56:] = bytes(40)
        partial = self.replay()
        self.assertEqual(partial['raw_hex'],self.raw.hex())
        self.assertIn('established_prefix',partial['unknown'])
        self.assertIsNone(partial['observed']['established']['fields'])
        for size in (34,35):
            self.raw[12] = 7
            self.raw[56:] = events.ROW.pack(0x39,size,b'x'*size)
            bad = self.replay()
            self.assertIn('established_layout',bad['issues'])
            self.assertIsNone(bad['raw_hex'])
            self.assertIsNone(bad['observed']['established']['fields'])

    def test_prefixes_and_duplicates(self):
        self.trace['entries'][0]['prefix'] = '000100a200080029'
        self.assertIn('label_prefix',self.replay()['issues'])
        self.trace['entries'].reverse()
        self.assertIn('retirement_order',self.replay()['issues'])
        self.trace['entries'].append(self.trace['entries'][0])
        self.assertIn('established_prefix',self.replay()['issues'])

    def test_public_selectors(self):
        for kdf in (0,1,2,3):
            self.raw[10] = self.choice['key_deriv_algo'] = kdf
            self.assertEqual(self.replay()['complete'],kdf in (1,2))
        self.auth['indication'] = None
        self.assertIn('parent_cm',self.replay()['unknown'])

    def test_group_and_member_times_are_distinct(self):
        b = bytearray.fromhex(self.b0['pdu'])
        b[42] += 1
        self.b0['pdu'] = b.hex()
        self.assertIn('sync_fields',self.replay()['issues'])
        self.raw[60+9] += 1
        self.assertTrue(self.replay()['complete'])

    def test_no_fallback_for_missing_or_short_records(self):
        self.tx = dict(length=0)
        self.assertIn('first_a4',self.replay()['unknown'])
        self.b0['pdu'] = self.b0['pdu'][:-2]
        self.assertIn('profile_extent',self.replay()['issues'])
        self.assertIsNone(self.replay()['reference'])
        self.assertFalse(self.replay(bytes(96))['complete'])

    def test_crossed_or_incomplete_sources(self):
        for obj,key,value,reason in (
            (self.binding,'g_generation',2,'owner'),(self.ctrl,'protected',False,'owner'),
            (self.choice,'generation',1,'transaction'),(self.binding,'instant',0,'transaction'),
            (self.ctrl['controller'],'set_opcode',0x2802,'group'),(self.b0,'protection','0','transaction'),
            (self.paths['operations'][1]['callback'],'direction',0,'paths'),(self.tx,'member',7,'first_a4'),
            (self.paths['operations'][0]['callback'],'connection',2,'paths'),
            (self.tx,'transport_return',1,'first_a4'),(self.tx,'psn_matches_ramp',False,'first_a4'),
            (self.radio,'pdu_t','324','pdu'),(self.radio,'slot_g','14','slot_ticks'),
            (self.radio,'period_t','9999','interval'),(self.radio,'pilot','0','pilot')):
            old,obj[key] = obj[key],value
            with self.subTest(field=key):
                self.assertIn(reason,self.replay()['issues'])
            obj[key] = old


if __name__ == '__main__':
    unittest.main()
