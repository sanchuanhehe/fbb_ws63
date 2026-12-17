import struct
import unittest
from unittest.mock import patch

from compare_native_parent import (configuration_receipt, controller_ingress, fixed_group_opcode, inspect_auth, inspect_controller,
                                   inspect_fangge_b0_trace, inspect_incoming_label,
                                   inspect_first_iob_event, inspect_fresh_pair, inspect_group, inspect_incoming_open,
                                   inspect_label_origin_trace, inspect_label_response, inspect_label_status_trace,
                                   inspect_member_readiness, inspect_local_label_update, inspect_vendor_install, install_boot_evidence,
                                   inspect_member_ready_trace, inspect_open,
                                   inspect_open_ingress, inspect_parent, inspect_peer_features, inspect_reverse_vendor_b0,
                                   inspect_reverse_vendor_b2, inspect_vendor_context, inspect_b2_queue,
                                   inspect_vendor_crc_init, inspect_vendor_instant, inspect_vendor_open_ingress, inspect_vendor_phase_selector,
                                   inspect_vendor_phase_store, inspect_vendor_phase_writer,
                                   inspect_vendor_radio, inspect_vendor_search,
                                   labels_before_create, main,
                                   native_command_result,
                                   standard_create_status)
from observe_3372 import (STANDARD_ADDRESS_ISOLATED_SIGNED, VENDOR_ADDRESS_ISOLATED_SIGNED,
                         native_incoming_label_record, native_member_hci_record, native_member_record, native_open_record)
from observe_309 import label_status_boundaries
from service_config_evidence import codec, metadata, qos


class TestInstall(unittest.TestCase):
    def test_media_witness_is_specific_to_application_and_core(self):
        from compare_native_parent import guarded_code_info_matches as matches
        from observe_3372 import HOST_ICB_SIGNED, HOST_MEDIA_SIGNED, HOST_GUARD_SIGNED
        current = '322b7035eefce1c9fae12ca54b911df77702acc2cbf7ab9ad8f64f4a0b3ec7a8'
        bt = '6b4fec7cecd0a5ff132414ea29d521d9792956614b0bd6ef520afd0dce17bc5e'
        self.assertTrue(matches(HOST_ICB_SIGNED, 'acpu', current))
        for image in (HOST_GUARD_SIGNED, HOST_MEDIA_SIGNED):
            self.assertFalse(matches(image, 'acpu', current))
        for image in (HOST_GUARD_SIGNED, HOST_MEDIA_SIGNED, HOST_ICB_SIGNED):
            self.assertTrue(matches(image, 'bt', bt))
            self.assertFalse(matches(image, 'bt', current))
            self.assertFalse(matches(image, 'acpu', bt))
        self.assertFalse(matches('unknown', 'bt', bt))


    def test_normal_boot_does_not_claim_peer_phase(self):
        sample = b'BOOT_SAMPLE_%d=DMSTATUS 0x000c0c82 authenticated 1 allrunning 1 allhalted 0 M_CLKEN2 0x7\n'
        stage = b'PEER_STAGE_OK=boot\n'
        trace = sample%2 + sample%4 + stage
        self.assertFalse(install_boot_evidence(trace,0)['verified'])
        for bad in (sample%2+stage, sample%2+sample%2+stage, trace.replace(b'boot',b'offset-boot-trace'),
                    trace.replace(b'allrunning 1',b'allrunning 0')):
            with self.assertRaises(ValueError):
                install_boot_evidence(bad,0)

    def test_conditional_match_needs_bound_child_and_live_readback(self):
        opened = dict(vendor_context=dict(records=[dict(generation='3',acb='0',instant='127')]),
                      vendor_radio=dict(confirmed=True,stage=6,profile=[dict(pid='030201',slot_g='13',slot_t='13')]))
        raw = (b'[AUDIOCTRL] QUERY_VENDOR_PLAN version=1 generation=3 acb=0 epoch=7 pid=030201 instant=127 parent_crc=001122 first_checks=2 last_check=0 irq=0\n'
               b'[AUDIOCTRL] QUERY_VENDOR_CHILD version=1 generation=3 epoch=7 handle=1 phy_result=0 pid=030201 expected_crc=001122 sed_crc=001122 installed=1 scheduled=1 irq=0\n'
               b'[AUDIOPCM] OPEN_PREFLIGHT generation=3 epoch=7 checks=1 result=0 irq=0\n'
               b'[AUDIOPCM] PUBLICATION_GUARD generation=3 epoch=7 result=0 checks=1 published=1 irq=0\n'
               b'[AUDIOPCM] PHY_OBSERVE result=0 generation=3 profile=2 checks=2 mismatches=0 format_tx=0 format_rx=0 bw_tx=1 bw_rx=1 handle=1 irq=0\n'
               b'[AUDIOPCM] RADIO_BUDGET result=0 generation=3 handle=1 checks=2 role=1 valid=1 env_group=80 env_event=26 env_first=13 env104=30 env108=30 env_events=1 sed100=26 sed156=32781 irq=0\n')
        self.assertTrue(inspect_vendor_install(raw,opened)['confirmed'])
        for field in (b'instant=127',b'epoch=7',b'first_checks=2',b'published=1',b'sed_crc=001122',
                      b'scheduled=1',b'mismatches=0',b'valid=1',b'irq=0',b'sed156=32781'):
            self.assertFalse(inspect_vendor_install(raw.replace(field,b'missing',1),opened)['confirmed'],field)
        self.assertFalse(inspect_vendor_install(raw+raw,opened)['confirmed'])
        crc = (b'[AUDIOCTRL] QUERY_VENDOR_CRC version=1 generation=3 epoch=7 handle=1 result=0 valid=3 '
               b'before_event=0 after_event=0 before=001122 after=001122 latest=001122 checks=4 diff=0 saturated=0 irq=0\n')
        guard = lambda lines: inspect_vendor_install(raw+lines, opened, guarded=True)
        self.assertTrue(guard(crc)['confirmed'])
        def media(lines):
            return inspect_vendor_install(lines+crc, opened, guarded=True, require_raw_sed=True)
        self.assertEqual(media(raw)['outcome'], 'child_raw_sed_unverified')
        full = raw.replace(b'bw_rx=1 ',b'bw_rx=1 sed92=257 sed126=0 sed154=256 sed168=0 '
                           b'sync0=1 sync1=2 sync2=0 sync3=0 ').replace(
                               b'sed156=32781 ',b'sed156=32781 sed98=4353 sed62=8193 sed91=0 ')
        self.assertTrue(media(full)['confirmed'])
        for field, value in ((b'sed92=257',b'1'), (b'sed126=0',b'65536'), (b'sed154=256',b'8448'),
                             (b'sed168=0',b'1024'), (b'sed98=4353',b'4352'), (b'sed62=8193',b'2'),
                             (b'sed91=0',b'256')):
            invalid = field.split(b'=')[0]+b'='+value
            for replacement in (invalid,b'',invalid+b' '+field):
                with self.subTest(field=field, replacement=replacement):
                    self.assertEqual(media(full.replace(field,replacement))['outcome'], 'child_raw_sed_unverified')
        for bad in (b'', crc+crc, crc.replace(b'valid=3',b'valid=1'), crc.replace(b'diff=0',b'diff=1'),
                    crc.replace(b'epoch=7',b'epoch=8'), crc.replace(b'after_event=0',b'after_event=1'),
                    crc.replace(b'before=001122',b'before=ffffff'), crc.replace(b'saturated=0',b'saturated=1')):
            self.assertEqual(guard(bad)['outcome'], 'first_native_callback_crc_unverified')
        start = b'[AUDIOCTRL] QUERY_VENDOR_FIRST_START version=1 generation=3 epoch=7 attempt=1 instant=127 irq=0\n'
        attempt = b'[AUDIOCTRL] QUERY_VENDOR_FIRST_GUARD version=1 generation=3 epoch=7 attempt=1 irq=0\n'
        self.assertTrue(guard(crc+start+attempt)['confirmed'])
        newer=raw.replace(b'checks=1 result=0',b'checks=2 reference=167 sampled_us=110 result=0')
        first=start.replace(b'instant=127',b'instant=127 sampled_us=100 ref=166 result=-7 prechecked=1 pre_reason=0')
        first+=attempt.replace(b'irq=0',b'checks=1 stage=2 reason=4 current_ref=167 published=0 admission=-7 '
                               b'installed=1 scheduled=0 retained=0 crypto_consumed=0 irq=0')
        rr=(b'[AUDIOCTRL] QUERY_VENDOR_REPROJECT version=1 generation=3 epoch=7 entered_us=102 '
            b'expected_coarse=1073741823 expected_fine=124 projected_coarse=0 projected_fine=0 '
            b'new_ref=167 poll=-4 irq=0\n')
        def check(data):
            return inspect_vendor_install(newer+crc+data,opened,guarded=True)
        self.assertTrue(check(first+rr)['confirmed'])
        self.assertTrue(check(first+rr.replace(b'new_ref=167',b'new_ref=0'))['confirmed'])
        for bad in (rr,first+rr+rr,first+rr.replace(b'epoch=7',b'epoch=8'),
                    first+rr.replace(b'new_ref=167',b'new_ref=166'),
                    first+rr.replace(b'entered_us=102',b'entered_us=99'),
                    first+rr.replace(b'projected_fine=0',b'projected_fine=125'),
                    first+rr.replace(b'expected_coarse=1073741823 expected_fine=124',
                                     b'expected_coarse=0 expected_fine=0'),
                    first.replace(b'crypto_consumed=0',b'crypto_consumed=1')+rr):
            self.assertFalse(check(bad)['confirmed'])
        for bad in (start, attempt, start+attempt+attempt, start+attempt.replace(b'attempt=1',b'attempt=2')):
            self.assertEqual(guard(crc+bad)['outcome'], 'first_attempt_identity_unverified')


class TestLocalUpdate(unittest.TestCase):
    def setUp(self):
        self.trace = (b'B4_TX_TRACE armed=0x6aa92\n'
                      b'B4_TX_HANDOFF version=1 pc=0x6aa92 parent=1 member=2 sender=0x007f0001 receiver=0x00450001 '
                      b'packet=0x00012340 pdu=b4000008000078563412 halt_read_ms=7\n'
                      b'OFFSET_TRACE cleanup=running\nB2_SCHEDULE mcpu_after=authenticated 1 allrunning 1\n'
                      b'PEER_STAGE_OK=b4-tx-boot-trace\n')
        self.ctrl = dict(configured=True,set_opcode=0x2811,
                         set_dli_ingress=dict(returned_set=8,returned_member_handle=162,matches_host_retirement=True))
        self.rows = []
        for op,body in ((0x280f,'0801a2000100'),(0x2812,'080001a2000100'),(0x2810,'080001a200')):
            for stage,code in (('queue',op|0x8000),('send',op),('send_return',op)):
                self.rows.append(dict(stage=stage,opcode=code,length=len(body)//2,prefix=body,detail=0))
            if op==0x280f:
                self.rows.append(dict(stage='label_report',opcode=0,parameters_present=True,status=0))
            if op==0x2812:
                self.rows.append(dict(stage='member_callback',opcode=0,detail=1))
        self.rows.extend([dict(stage='ingress',opcode=0x2810,prefix='10280100',event_type=1,status=0,length=4),
                          dict(stage='update_return',opcode=0,detail=0),
                          dict(stage='retire',opcode=0xa810,detail=0)])
        self.peer = dict(opcode='00b4',index='2',pdu='b4000708000078563412')
        ingress = dict(complete=True,preceding_b0_identity_matches=[dict(b0_indexes=[0],b2_index=1)],
                       records=[dict(opcode='00b0'),dict(opcode='00b2',index='1',pdu='b20021080000'+'01'*30),self.peer])
        self.opening = dict(member=dict(generation=4,connection=1,handle=162,set=8,label=0,foreign=0),
                            ssap_open=True,hi3372_member_up=True,label_before_create=True,vendor_ingress=ingress,
                            member_hci=dict(generation=4,conn=1,handle=162,set=8,entries=self.rows,complete=True))

    def review(self, trace=None):
        return inspect_local_label_update(self.trace if trace is None else trace,self.opening,self.ctrl)

    def test_join_separate_instants_and_late_api_return(self):
        for length in (b'00',b'07'):
            result = self.review(self.trace.replace(b'b40000',b'b400'+length))
            self.assertTrue(result['confirmed'])
            self.assertNotEqual(result['b2_instant'],result['b4_instant'])
            self.assertFalse(result['rf_proven'] or result['ack_proven'])

    def test_handoff_and_scope_required(self):
        for source,target in ((b'member=2',b'member=1'),(b'parent=1',b'parent=0'),
                              (b'0x00012340',b'0x0001ffff'),(b'78563412',b'79563412'),
                              (b'b40000',b'b40006'),(b'cleanup=running',b'cleanup=unknown'),
                              (b'B4_TX_HANDOFF',b'NO_HIT')):
            self.assertFalse(self.review(self.trace.replace(source,target))['confirmed'])
        self.assertFalse(self.review(self.trace+self.trace)['confirmed'])
        self.opening['vendor_ingress']['complete'] = False
        self.assertFalse(self.review()['confirmed'])

    def test_peer_identity_and_order(self):
        for raw in ('b4000709000078563412','b4000708000178563412','b4000708000078563413','b4000008000078563412'):
            self.peer['pdu'] = raw
            self.assertFalse(self.review()['confirmed'])
        self.peer.update(index='0',pdu='b4000708000078563412')
        self.assertFalse(self.review()['confirmed'])

    def test_controller_and_retirement_are_distinct(self):
        self.rows.pop()
        self.assertEqual(self.review()['outcome'],'host_retirement_unverified')
        self.rows[-2].update(prefix='1028010b',status=11)
        self.assertEqual(self.review()['outcome'],'controller_rejected')
        self.rows[-2].update(status=0)
        self.assertEqual(self.review()['outcome'],'controller_status_unverified')

    def test_stale_or_different_host_command(self):
        self.opening['member_hci']['generation'] = 3
        self.assertFalse(self.review()['confirmed'])
        self.opening['member_hci']['generation'] = 4
        self.rows[-5]['prefix'] = '080001a300'
        self.assertFalse(self.review()['confirmed'])


class TestNativeParent(unittest.TestCase):
    def test_label_origin_requires_group_and_acknowledged_request(self):
        response = dict(command_submitted=True,controller_events=[dict(event_type=1,status=11)],
                        journal=dict(entries=[dict(stage='send',opcode=0x2810,prefix='010001a200')]))
        trace = (b'LABEL_ORIGIN pc=0x51c86 raw_request=01000100a200 entry=0100010001 compare=3 read_ms=136\n'
                 b'OFFSET_TRACE cleanup=running\nPEER_STAGE_OK=label-origin-window-boot-trace\n')
        self.assertTrue(inspect_label_origin_trace(trace,response)['confirmed'])
        for old,new in ((b'0100010001',b'0200010001'),(b'compare=3',b'compare=2'),
                        (b'01000100a200',b'01000100a300'),(b'cleanup=running',b'cleanup=unknown')):
            self.assertFalse(inspect_label_origin_trace(trace.replace(old,new),response)['confirmed'])

    def test_label_status_uses_same_request_and_real_armed_window(self):
        response = dict(command_submitted=True,controller_events=[dict(event_type=1,status=11)],
                        journal=dict(entries=[dict(stage='send',opcode=0x2810,prefix='010001a200')]))
        status = (b'OFFSET_TRACE alternate=0x52066 index=1\nLABEL_STATUS armed=0x51f86\n'
                  b'LABEL_STATUS pc=0x52066 status=11 raw_request=01000100a200 read_ms=12\n'
                  b'OFFSET_TRACE cleanup=running\nPEER_STAGE_OK=label-status-boot-trace\n')
        proof = inspect_label_status_trace(status,response)
        self.assertTrue(proof['confirmed'])
        self.assertEqual(proof['outcome'],'fallback')
        self.assertFalse(inspect_label_status_trace(status.replace(b'00a200',b'00a300'),response)['confirmed'])
        with self.assertRaises(ValueError):
            inspect_label_status_trace(status.replace(b'alternate=0x52066 index=1',b'alternate=unavailable'),response)
        self.assertFalse(inspect_label_status_trace(
            status.replace(b'cleanup=running',b'cleanup=unknown'),response)['confirmed'])
        window = (b'OFFSET_TRACE alternate=0x52066 index=1\nLABEL_STATUS armed=0x51f86 host_unix_ms=1000\n'
                  b'LABEL_STATUS ended host_unix_ms=5010 retire=1\n'
                  b'OFFSET_TRACE cleanup=running\nPEER_STAGE_OK=label-status-window-boot-trace\n')
        stamps = {'configured':dict(host_unix_ns=1100*10**6),'disconnected':dict(host_unix_ns=5009*10**6)}
        outcome = inspect_label_status_trace(window,response,stamps)
        self.assertTrue(outcome['covered_configure_to_retired_host_markers'])
        self.assertFalse(outcome['confirmed'])

    def test_label_status_stream_boundaries_bind_one_parent(self):
        link = b'[AUDIOCTRL] CONNECTION id=0 state=1 reason=0\r\n'
        configure = b'[AUDIOCTRL] PCM_CONFIG_SERVE handle=17 error=0 ap1=7 ap2=7 request=00\r\n'
        other = b'[AUDIOCTRL] CONNECTION id=1 state=2 reason=0\r\n'
        retired = link.replace(b'state=1',b'state=2')
        prefix = b'prior-data\n'
        uart = prefix+link+configure+other+retired
        self.assertEqual(label_status_boundaries(uart,len(prefix)),
                         dict(connected=len(prefix),configured=len(prefix+link),
                              disconnected=len(prefix+link+configure+other)))
        self.assertNotIn('disconnected',label_status_boundaries(uart[:-1],len(prefix)))

    def test_label_response_keeps_309_ingress_separate_from_fangge_transmit(self):
        b2 = dict(confirmed=True, peer_member_handle=0xa2,
                  publication=[dict(pdu='b20021010100'+'00'*30)])
        incoming = dict(generation=2, conn=1, set=1)
        work = dict(initialized=True, generation=2, conn=1, handle=0xa2,
                    submitted=1, worker=1, resolved=1, queue_rc=0)
        journal = dict(complete=True, generation=2, conn=1, set=1, handle=0xa2, entries=[
            dict(stage='queue',opcode=0xa810,prefix='010001a200'),
            dict(stage='send',opcode=0x2810,prefix='010001a200'),
            dict(stage='send_return',opcode=0x2810,detail=0),
            dict(stage='ingress',opcode=0x2810,event_type=1,length=4,status=0),
        ])
        b4 = dict(complete=True,b4_entry_fields=[dict(group=1,label=1,slot=0)])
        with patch('compare_native_parent.inspect_vendor_open_ingress',return_value=b4):
            result=inspect_label_response(b'',{},b2,incoming,work,journal)
            self.assertTrue(result['controller_and_ingress_confirmed'])
            self.assertFalse(result['confirmed'])
            self.assertEqual(result['outcome'],'fangge_b4_transmit_unverified')
            self.assertEqual(result['fangge_b4_tx'],'not_sampled')
            journal['entries'][-1]['status']=11
            result=inspect_label_response(b'',{},b2,incoming,work,journal)
            self.assertTrue(result['command_submitted'] and result['matching_b4'])
            self.assertFalse(result['controller_accepted'] or result['controller_and_ingress_confirmed'] or
                             result['confirmed'])
            self.assertEqual((result['outcome'],result['controller_status']),
                             ('responder_controller_rejected',11))
            no_completion = dict(journal,entries=journal['entries'][:-1])
            result=inspect_label_response(b'',{},b2,incoming,work,no_completion)
            self.assertEqual(result['outcome'],'responder_controller_status_unverified')
            self.assertEqual(result['controller_report'],'not_observed')
            conflicting = dict(journal,entries=[*journal['entries'],dict(journal['entries'][-1],status=0)])
            result=inspect_label_response(b'',{},b2,incoming,work,conflicting)
            self.assertEqual(result['controller_report'],'conflicting')
            self.assertFalse(result['confirmed'])
            journal['entries'][-1]['status']=0
            b4['b4_entry_fields'][0]['slot']=1
            result=inspect_label_response(b'',{},b2,incoming,work,journal)
            self.assertFalse(result['controller_and_ingress_confirmed'] or result['confirmed'])
            self.assertEqual(result['outcome'],'matching_b4_unobserved_at_309')

    def test_member_ready_trace_requires_the_same_live_native_member(self):
        terminal = (b'OFFSET_TRACE cleanup=running\nMEMBER_READY_TRACE mcpu_after=authenticated 1 allrunning 1\n'
                    b'PEER_STAGE_OK=member-ready-boot-trace\n')
        armed = b'B0_T_TRACE armed=member_ready\n'
        row = (b'MEMBER_READY pc=0x54d68 state=5201 identity=000100010000000001000200b2000000 '
               b'group=0100010001 slot_label=00 slot_flags=01 halt_ms=60\n')
        b2 = dict(confirmed=True, publication=[dict(pdu='b20021010100'+'00'*30)])
        incoming = dict(conn=1, set=1, label=1)
        readiness = dict(response_accepted=True, matching_host_member=True, handle=0xa2)
        self.assertTrue(inspect_member_ready_trace(armed+row+terminal,b2,incoming,readiness)['ready'])
        for old, new in ((b'5201', b'5101'), (b'group=0100010001', b'group=0100000001'),
                         (b'slot_flags=01', b'slot_flags=00'), (b'slot_label=00', b'slot_label=01')):
            self.assertFalse(inspect_member_ready_trace(armed+row.replace(old,new)+terminal,b2,incoming,readiness)['ready'])
        self.assertFalse(inspect_member_ready_trace(armed+row+terminal,b2,dict(incoming,conn=2),readiness)['matched'])
        timeout = inspect_member_ready_trace(armed+b'B0_T_TRACE timed_out=member_ready\n'+terminal,b2,incoming,readiness)
        self.assertEqual(timeout['outcome'],'post_state_set_stop_unobserved')

    def test_member_readiness_keeps_host_and_controller_evidence_separate(self):
        b2 = dict(peer_member_handle=0xa2)
        incoming = dict(standard_handle=0xa2, generation=1, conn=3, set=1, label=2,
                        response_issued=1, response_rc=0, linked=1)
        member = dict(initialized=True, handle=0xa2, generation=1, connection=3, set=1, label=2, up=1)
        report = inspect_member_readiness(b2, incoming, member)
        self.assertTrue(report['response_accepted'] and report['host_linked'])
        self.assertFalse(report['controller_state_0x152_observed'] or report['update_label_issued'])
        self.assertFalse(inspect_member_readiness(b2, incoming, dict(member, generation=2))['host_linked'])
        self.assertFalse(inspect_member_readiness(b2, dict(incoming, response_rc=1), member)['response_accepted'])
        self.assertFalse(inspect_member_readiness({}, incoming, member)['response_issued'])

    def test_reverse_b2_requires_its_own_ack_and_real_stock_request(self):
        pdu='b2002108000088d1000000feffbfbfffffffbfff3f000000000000000000000000000000'
        tx=(f'[AUDIOCTRL] QUERY_VENDOR_B2_TX version=1 generation=1 acb=0 precursor=1 serial=2 reference=103 '
            f'map_revision=1 end_tick=53668 native_ack=1 lease_released=1 map_released=1 result=0 pdu={pdu} irq=0\n').encode()
        ack=b'[AUDIOCTRL] LLCP_EVENT generation=1 event=1 opcode=178 result=0 irq=0\n'
        b0=dict(lease_released=True, publication=[dict(generation='1',acb='0',irq='0',serial='1',group='8',label='0')],
                host_label=dict(host_delivery=True,generation=1,conn=1))
        incoming=dict(initialized=True,generation=1,conn=1,set=8,label=0,role_rc=0,role=1,
                      register_rc=0,native=0,requests=1,standard_handle=162,foreign=0,standard=1)
        report=inspect_reverse_vendor_b2(tx+ack,b0,incoming)
        self.assertTrue(report['confirmed'])
        self.assertTrue(report['peer_member_request'])
        self.assertFalse(inspect_reverse_vendor_b2(tx,b0,incoming)['native_ack'])
        self.assertFalse(inspect_reverse_vendor_b2(tx+ack,b0,dict(incoming,conn=2))['peer_member_request'])
        self.assertFalse(inspect_reverse_vendor_b2(tx+ack,b0,dict(incoming,requests=0))['peer_member_request'])
        self.assertFalse(inspect_reverse_vendor_b2(tx+ack,b0,dict(incoming,standard=0,native=1))['peer_member_request'])
        self.assertEqual(inspect_reverse_vendor_b2(tx.replace(b'precursor=1',b'precursor=3')+ack,b0,incoming)
                         ['outcome'],'b2_publication_identity_unverified')
        self.assertEqual(inspect_reverse_vendor_b2(tx.replace(b'end_tick=53668',b'end_tick=53669')+ack,b0,incoming)
                         ['outcome'],'b2_packet_unverified')
        cancelled=tx.replace(b'map_released=1 result=0',b'map_released=0 result=-4')
        retirement=(b'[AUDIOCTRL] LLCP_END close=0 destroyed=1 queued=0 submitted=2 received=0\n'
                    b'[AUDIOCTRL] QUERY_RESPONDER_END generation=1 down=1 state=98\n'
                    b'[AUDIOCTRL] END bound=1 native_disconnect=1 detach_failed=0\n')
        self.assertFalse(inspect_reverse_vendor_b2(cancelled+ack,b0,incoming)['confirmed'])
        report=inspect_reverse_vendor_b2(cancelled+ack+retirement,b0,incoming)
        self.assertTrue(report['confirmed'] and report['map_cancelled_by_parent'])
        self.assertFalse(report['map_released'])
        self.assertFalse(inspect_reverse_vendor_b2(cancelled+ack+retirement.replace(b'destroyed=1',b'destroyed=0'),
                                                  b0,incoming)['confirmed'])

    def test_incoming_label_is_independent_of_b1(self):
        head = (0x4c494f50, 1, 84, 4, 1, 0, 1, 0)
        callback = (1, 36, 1, 1, 0, 1, 1, 1, 1, 0)
        prefix = bytes.fromhex('000100ff000101280050')
        record = native_incoming_label_record(struct.pack('<18I10s2x', *head, *callback, prefix))
        b0 = dict(lease_released=True, confirmed=False, publication=[dict(group='1', label='1')])
        parent = dict(generation=4, connection=1)
        self.assertEqual(record['ingress_prefix'], prefix.hex())
        proof = inspect_incoming_label(record, parent, b0, True)
        self.assertTrue(proof['matching_ingress'] and proof['matching_callback'] and proof['host_delivery'])
        foreign = inspect_incoming_label(dict(record, ingress_prefix='000200ff000101280050'), parent, b0, True)
        self.assertTrue(foreign['matching_callback'])
        self.assertFalse(foreign['host_delivery'])
        for change in (dict(reports=2), dict(status=1), dict(report_conn=2), dict(generation=3)):
            self.assertFalse(inspect_incoming_label(dict(record, **change), parent, b0, True)['matching_callback'])
        self.assertFalse(inspect_incoming_label(record, parent, b0, False)['matching_callback'])
        self.assertFalse(inspect_incoming_label(record, parent, dict(b0, lease_released=False),
                                                True)['matching_callback'])
        self.assertFalse(inspect_incoming_label(native_incoming_label_record(bytes(84)), parent, b0,
                                                True)['matching_callback'])
        with self.assertRaises(ValueError):
            native_incoming_label_record(struct.pack('<18I10s2x', *head, 1, 0, *callback[2:], prefix))

    def test_fangge_b0_trace_requires_same_packet_parent_and_cleanup(self):
        pdu=bytearray(60)
        pdu[:6]=bytes.fromhex('b00038000801')
        pdu[9:15]=bytes.fromhex('452301')*2
        pdu[23:31]=bytes.fromhex('21436587')*2
        pdu[33]=1
        b0=dict(publication=[dict(group='8',label='1',pid='012345',crc_seed='87654321')],native_ack=True)
        cleanup=b'OFFSET_TRACE cleanup=running\nPEER_STAGE_OK=vendor-b0-t-boot-trace\n'
        arm=b'B0_T_TRACE armed=entry\n'
        stops=(f'B0_T_ENTRY pc=0x58f68 object=0x00010004 parent_le=0200 pdu={pdu.hex()} halt_ms=94\n'
               f'B0_T_TRACE armed=cache\nB0_T_CACHE pc=0x58ff6 env=0x00014000 buffer=0x00016000 '
               f'pdu={pdu.hex()} halt_ms=83\nB0_T_TRACE armed=followup\nB0_T_FOLLOWUP pc=0x58d54 '
               f'destination=0x007e0002 event=0x00030061 body_length=40 body_prefix=00000200ff0008010000 halt_ms=38\n').encode()
        proven=inspect_fangge_b0_trace(arm+stops+cleanup,b0)
        self.assertTrue(proven['dispatch'] and proven['cache'] and proven['followup'])
        self.assertFalse(proven['rf_proven'])
        for field in (b'0x007e0002',b'cleanup=running',b'armed=cache'):
            with self.subTest(field=field):
                self.assertFalse(inspect_fangge_b0_trace((arm+stops+cleanup).replace(field,b'changed'),b0)['followup'])
        timed=arm+b'B0_T_TRACE timed_out=entry\n'+cleanup
        self.assertEqual(inspect_fangge_b0_trace(timed,b0)['outcome'],'b0_dispatch_unobserved_after_native_ack')
        self.assertEqual(inspect_fangge_b0_trace(timed,dict(b0,native_ack=False))['outcome'],
                         'b0_trace_not_exercised_no_native_ack')

    def test_reverse_vendor_b0_separates_native_ack_from_protected_b1(self):
        peer='eeef339b8d5c'
        pdu=(bytes((0xb1,0,70,0,8,1))+bytes(68)).hex()
        raw=(f'[AUDIOCTRL] LLCP_EVENT generation=1 event=1 opcode=176 result=0 irq=0\n'
             f'[AUDIOCTRL] QUERY_VENDOR_B0_TX version=1 generation=1 acb=0 serial=1 group=8 label=1 '
             f'pid=012345 crc_seed=87654321 native_ack=1 lease_released=1 irq=0\n'
             f'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX_SCOPE generation=1 acb=0 count=1 ignored=0 overflow=0 irq=0\n'
             f'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX version=2 generation=1 acb=0 opcode=00b1 related=00b1 length=74 '
             f'role=0 protection=3840 peer={peer} pdu={pdu} irq=0\n').encode()
        parent=dict(generation=1,acb=0)
        result=inspect_reverse_vendor_b0(raw,parent,peer,True)
        self.assertTrue(result['confirmed'])
        self.assertFalse(result['rf_proven'] or result['iso_ready_proven'])
        for before, after in ((b'protection=3840',b'protection=0'), (b'group=8',b'group=7'),
                              (b'overflow=0',b'overflow=1'), (b'length=74',b'length=73')):
            with self.subTest(field=before):
                result=inspect_reverse_vendor_b0(raw.replace(before,after),parent,peer,True)
                self.assertFalse(result['confirmed'])
                self.assertTrue(result['native_ack'])
        result=inspect_reverse_vendor_b0(raw.replace(b'event=1',b'event=2'),parent,peer,True)
        self.assertFalse(result['confirmed'] or result['native_ack'])
        self.assertEqual(len(result['b1']),1)

    def test_first_iob_event_requires_protected_identity_and_distinguishes_seed_sources(self):
        b0, b2 = bytearray(60), bytearray(36)
        b0[4:6] = b2[3:5] = b'\x08\0'
        b0[23:31] = bytes.fromhex('ce716339ce716339')
        opening = dict(label_before_create=True, member=dict(initialized=True, handle=0xa2,
                                                              connection=1, set=8, label=0),
                       vendor_context=dict(confirmed=True),
                       vendor_ingress=dict(preceding_b0_identity_matches=[dict(b2_index=1, b0_indexes=[0])],
                                           records=[dict(pdu=b0.hex()), dict(pdu=b2.hex())]))
        trace = (b'IOB_EVENT_ENTRY version=2 pc=0x3cd18 child=000001000200 callback=0200 count=0000 '
                 b'phase=4cc80000 sed_base=78370000 parent_sed=0x5981385c child_sed=0x59813940 '
                 b'parent_crc=abcdef child_crc=abcdef child_select=0001 '
                 b'halt_read_ms=235\nOFFSET_TRACE cleanup=running\nPEER_STAGE_OK=first-iob-event-boot-trace\n')
        result = inspect_first_iob_event(trace, opening)
        self.assertTrue(result['confirmed'])
        self.assertFalse(result['rf_verified'])
        self.assertTrue(result['child_matches_parent'])
        self.assertFalse(result['child_matches_b0'])
        self.assertEqual(result['outcome'], 'event_entry_crc_matches_parent_not_b0')
        same = inspect_first_iob_event(trace.replace(b'abcdef', b'ce7163'), opening)
        self.assertEqual(same['outcome'], 'event_entry_parent_and_b0_crc_equal')
        different = inspect_first_iob_event(trace.replace(b'child_crc=abcdef', b'child_crc=ce7163'), opening)
        self.assertEqual(different['outcome'], 'event_entry_crc_differs_from_parent')
        for before, after in ((b'callback=0200', b'callback=0300'), (b'count=0000', b'count=0100'),
                              (b'sed_base=78370000', b'sed_base=fcff0000'),
                              (b'child_sed=0x59813940', b'child_sed=0x5981393c'), (b'version=2', b'version=1'),
                              (b'child_select=0001', b'child_select=0081'),
                              (b'cleanup=running', b'cleanup=halted')):
            with self.subTest(field=before):
                self.assertFalse(inspect_first_iob_event(trace.replace(before, after), opening)['confirmed'])
        opening['member']['handle'] = 0xa3
        self.assertEqual(inspect_first_iob_event(trace, opening)['outcome'], 'first_iob_event_identity_unverified')

    def test_crc_initializer_requires_restored_hart_and_same_protected_b0(self):
        b0 = bytearray(60)
        b0[23:31] = bytes.fromhex('ce716339ce716339')
        def opening(precursor):
            return dict(label_before_create=True,
                        member=dict(initialized=True, handle=0xa2, connection=1, set=8, label=0),
                        vendor_context=dict(confirmed=True),
                        vendor_ingress=dict(preceding_b0_identity_matches=[dict(b2_index=1,b0_indexes=[0])],
                                            records=[dict(pdu=precursor.hex())]))
        trace = (b'B0_CRC_INIT version=1 pc=0x3e410 sed=0x59813940 child=000001000200 '
                 b'group=00080000 params=0000ce716339 seed=ce7163 select=0001 high=00 halt_read_ms=235\n'
                 b'OFFSET_TRACE cleanup=running\nPEER_STAGE_OK=crc-init-boot-trace\n')
        result = inspect_vendor_crc_init(trace,opening(b0))
        self.assertTrue(result['confirmed'])
        self.assertFalse(result['rf_verified'])
        self.assertEqual(result['seed_install'], 0x6371ce)
        for old,new in ((b'cleanup=running', b'cleanup=halted'), (b'pc=0x3e410', b'pc=0x3e40c'),
                        (b'01' + b'000200 group=', b'02' + b'000200 group='),
                        (b'select=0001', b'select=0081'), (b'seed=ce7163',b'seed=ce7162')):
            self.assertFalse(inspect_vendor_crc_init(trace.replace(old,new),opening(b0))['confirmed'])
        b0[30] ^= 1
        self.assertEqual(inspect_vendor_crc_init(trace,opening(b0))['outcome'],
                         'vendor_crc_init_protected_b0_mismatch')

    def test_instant_callback_keeps_halt_evidence_separate_from_open(self):
        opening = dict(confirmed=False, label_before_create=True,
                       member=dict(initialized=True, handle=0xa2, connection=1, set=8, label=0),
                       vendor_context=dict(confirmed=True, records=[dict(group='8', label='0', member='0', instant='29924')]))
        probe = (b'BCPU_VENDOR_INSTANT version=1 pc=0x54dac member=2 operand=29904 env=0x12000 '
                 b'state_word=00005101 group_word=00000000 identity_word=01000200\n'
                 b'BCPU_TRACE cleanup=running\nBCPU_TRACE result=0 detail={}\n')
        self.assertEqual(inspect_vendor_instant(probe, opening)['outcome'], 'nonzero_schedule_operand')
        self.assertEqual(inspect_vendor_instant(probe.replace(b'29904', b'0'), opening)['outcome'], 'zero_operand_to_0x152')
        self.assertFalse(opening['confirmed'])
        malformed = (probe + probe, probe.replace(b'cleanup=running', b'cleanup=failed'),
                     probe.replace(b'01000200', b'02000200'), probe.replace(b'00005101', b'00005301'),
                     probe.replace(b'0x12000', b'0x1ff00'), probe.replace(b'29904', b'1073741824'))
        for data in malformed:
            with self.subTest(data=data):
                self.assertFalse(inspect_vendor_instant(data, opening)['confirmed'])
        changed = dict(opening, vendor_context=dict(confirmed=False))
        self.assertFalse(inspect_vendor_instant(probe, changed)['confirmed'])

    def test_vendor_phase_writer_requires_stock_arithmetic_wire_identity_and_cleanup(self):
        opening = dict(confirmed=False, label_before_create=True,
                       member=dict(initialized=True, handle=0xa2, connection=1, set=8, label=0),
                       vendor_context=dict(confirmed=True, records=[dict(group='8', label='0', member='0', instant='2')]),
                       vendor_radio=dict(confirmed=True, stage=4, result=-13, maps=[dict(phase_us='500')]))
        probe = (b'BCPU_VENDOR_PHASE version=1 pc=0x54f64 slot=0 base=1073741822 instant=2 group_base=1 '
                 b'slot92=01000000 slot100=04000000 group_word=00000000 identity_word=01000200\n'
                 b'BCPU_TRACE cleanup=running\nBCPU_TRACE hit_to_running_host_ms=24\nBCPU_TRACE result=0 detail={}\n')
        result = inspect_vendor_phase_writer(probe, opening)
        self.assertTrue(result['confirmed'])
        self.assertEqual(result['writer_phase_ticks'], 4)
        self.assertEqual(result['ws63_parent_relative_phase_us'], 500)
        self.assertFalse(opening['confirmed'])
        for changed in (probe+probe, probe.replace(b'cleanup=running', b'cleanup=failed'),
                        probe.replace(b'identity_word=01000200', b'identity_word=01000300'),
                        probe.replace(b'slot100=0400', b'slot100=0500'),
                        probe.replace(b'group_base=1', b'group_base=2'),
                        probe.replace(b'base=1073741822', b'base=1073741824')):
            self.assertFalse(inspect_vendor_phase_writer(changed, opening)['confirmed'])
        other = dict(opening, vendor_context=dict(confirmed=True, records=[
            dict(group='8', label='0', member='0', instant='3')]))
        self.assertEqual(inspect_vendor_phase_writer(probe, other)['outcome'],
                         'vendor_phase_proposal_identity_unverified')

    def test_vendor_phase_selector_joins_lookup_to_the_same_retired_proposal(self):
        opening = dict(confirmed=False, label_before_create=True,
                       member=dict(initialized=True, handle=0xa2, connection=1, set=8, label=0),
                       vendor_context=dict(confirmed=True, records=[dict(group='8', label='0', member='0', instant='30004')]))
        probe = (b'BCPU_VENDOR_SELECTOR version=1 pc=0x5312a entry=0xffac parent=1 request=08000000 '
                 b'group_phase=0000ff00 group_period=50000000 flags=00010101 pre_refresh=0f000000\n'
                 b'BCPU_TRACE cleanup=running\nBCPU_TRACE hit_to_running_host_ms=23\n'
                 b'BCPU_TRACE result=0 detail={}\n')
        result = inspect_vendor_phase_selector(probe, opening)
        self.assertEqual(result['outcome'], 'existing_schedule_lookup')
        self.assertEqual(result['selected_increment_raw'], 40)
        self.assertEqual(result['pre_refresh_phase_raw'], 15)
        self.assertEqual(result['proposal_instant'], 30004)
        new = probe.replace(b'0xffac', b'0x0').replace(b'00010101', b'00000000').replace(b'0f000000', b'00000000')
        self.assertEqual(inspect_vendor_phase_selector(new, opening)['outcome'], 'new_schedule_lookup')
        self.assertFalse(opening['confirmed'])
        for changed in (probe+probe, probe.replace(b'cleanup=running', b'cleanup=failed'),
                        probe.replace(b'request=0800', b'request=0900'), probe.replace(b'parent=1', b'parent=2'),
                        probe.replace(b'ff00', b'0000'), probe.replace(b'0xffac', b'0xffb0'),
                        probe.replace(b'0xffac', b'0x0'), probe.replace(b'0x5312a', b'0x54f64')):
            self.assertFalse(inspect_vendor_phase_selector(changed, opening)['confirmed'])

    def test_vendor_phase_store_preserves_raw_value_and_checks_readback(self):
        opening = dict(confirmed=False, label_before_create=True,
                       member=dict(initialized=True, handle=0xa2, connection=1, set=8, label=0),
                       vendor_context=dict(confirmed=True, records=[
                           dict(group='8', label='0', member='0', instant='30004', ticks='80')]),
                       vendor_radio=dict(confirmed=True, stage=4, result=-13, maps=[dict(phase_us='500')]))
        probe = (b'BCPU_VENDOR_PHASE_STORE version=2 pc=0x53104 link=0x530f6 chosen=4 saved_link=52340500 group=08000000 '
                 b'stored=00000400 group_period=50000000 output=54000000\n'
                 b'BCPU_TRACE cleanup=running\nBCPU_TRACE hit_to_running_host_ms=23\n'
                 b'BCPU_TRACE result=0 detail={}\n')
        result = inspect_vendor_phase_store(probe, opening)
        self.assertTrue(result['confirmed'])
        self.assertEqual(result['scheduler_output_raw'], 84)
        self.assertEqual(result['stored_group_phase'], 4)
        self.assertTrue(result['modulus_changed_result'])
        self.assertEqual(result['ws63_parent_relative_phase_us'], 500)
        self.assertFalse(inspect_vendor_phase_store(probe.replace(b'output=5400', b'output=0400'),
                                                   opening)['modulus_changed_result'])
        self.assertFalse(opening['confirmed'])
        for changed in (probe+probe, probe.replace(b'cleanup=running', b'cleanup=failed'),
                        probe.replace(b'group=08', b'group=09'), probe.replace(b'group_period=50', b'group_period=40'),
                        probe.replace(b'chosen=4', b'chosen=5'), probe.replace(b'output=54', b'output=55'),
                        probe.replace(b'link=0x530f6', b'link=0x530f2'),
                        probe.replace(b'saved_link=52340500', b'saved_link=f6300500')):
            self.assertFalse(inspect_vendor_phase_store(changed, opening)['confirmed'])

    def test_vendor_search_distinguishes_primary_and_fallback_before_status_translation(self):
        opening = dict(confirmed=False, label_before_create=True,
                       member=dict(initialized=True, handle=0xa2, connection=1, set=8, label=0),
                       vendor_context=dict(confirmed=True, records=[dict(group='8', label='0', member='0', instant='30004')]))
        probe = (b'BCPU_VENDOR_SEARCH_BEGIN version=1 pc=0x530f2 request=0x17d00 group=08000000 '
                 b'interval=50000000 length=02000000\n'
                 b'BCPU_VENDOR_SEARCH_RESULT version=1 pc=0x46c26 request=0x17d00 saved_link=f6300500 '
                 b'status=0 primary=4 first_stop_ms=90 second_observe_ms=50\n'
                 b'BCPU_TRACE cleanup=running\nBCPU_TRACE result=0 detail={}\n')
        result = inspect_vendor_search(probe, opening)
        self.assertEqual(result['outcome'], 'primary_search')
        self.assertEqual(result['requested_length_raw'], 2)
        self.assertEqual(result['primary_output_raw'], 4)
        self.assertEqual(result['proposal_instant'], 30004)
        fallback = probe.replace(b'status=0 primary=4', b'status=5 primary=0')
        self.assertEqual(inspect_vendor_search(fallback, opening)['outcome'], 'fallback_branch')
        self.assertFalse(opening['confirmed'])
        for changed in (probe+probe, probe.replace(b'cleanup=running', b'cleanup=failed'),
                        probe.replace(b'request=0x17d00 saved_link', b'request=0x17d40 saved_link'),
                        probe.replace(b'group=08', b'group=09'), probe.replace(b'length=02', b'length=00'),
                        probe.replace(b'saved_link=f6300500', b'saved_link=00000000')):
            self.assertFalse(inspect_vendor_search(changed, opening)['confirmed'])

    def test_command_line_open_gate_requires_a_confirmed_standard_group(self):
        for opcode, confirmed, standard, expected in (
            ('0x2811', True, False, 1),
            ('0x2811', True, True, 1),
            ('0x2802', False, False, 1),
            ('0x2802', True, False, 1),
            ('0x2802', True, True, 0),
        ):
            result = dict(confirmed=confirmed, fixed_group_opcode=opcode, standard_fixed_group_confirmed=standard)
            with self.subTest(result=result), patch('compare_native_parent.review', return_value=result), patch('builtins.print'):
                self.assertEqual(main(['trial']), 0 if confirmed else 1)
                self.assertEqual(main(['trial', '--require-standard-fixed-group']), expected)
        with patch('compare_native_parent.review', side_effect=ValueError('missing snapshot')), patch('builtins.print'):
            self.assertEqual(main(['trial', '--require-standard-fixed-group']), 2)

    def test_fixed_group_opcodes_cannot_substitute_for_each_other(self):
        standard = dict(signed=STANDARD_ADDRESS_ISOLATED_SIGNED, opcode='0x2802')
        vendor = dict(signed=VENDOR_ADDRESS_ISOLATED_SIGNED, opcode='0x2811')
        for plan, version, opcode in ((standard, 6, 0x2802), (vendor, 5, 0x2811)):
            with self.subTest(opcode=opcode):
                record = dict(initialized=True, version=version)
                self.assertEqual(fixed_group_opcode(plan, record), opcode)
                self.assertEqual(fixed_group_opcode(plan, {'initialized': False}), opcode)
                with self.assertRaisesRegex(ValueError, 'pinned opcode'):
                    fixed_group_opcode(plan, dict(record, version=11 - version))
                with self.assertRaisesRegex(ValueError, 'pinned opcode'):
                    wrong = vendor if plan is standard else standard
                    fixed_group_opcode(dict(plan, opcode=wrong['opcode']), record)

    def test_features_distinguish_role_bits_parent_generations_and_loss(self):
        station = dict(generation=4,handoff_address='eeef339b8d5c')
        scope = (b'[AUDIOCTRL] LLCP_BOUND acb=2 role=0 generation=4 host_tid=15\n'
                 b'[AUDIOCTRL] QUERY_FEATURE_RX_SCOPE version=1 generation=4 acb=2 count=1 overflow=0 irq=0\n')
        row = (b'[AUDIOCTRL] QUERY_FEATURE_RX version=1 generation=4 acb=2 role=0 opcode=000b '
               b'peer_type=0 peer=eeef339b8d5c features=01000000000000008000 irq=0\n')
        result = inspect_peer_features(scope+row,station)
        self.assertEqual(result['outcome'],'bound_peer_feature_seen')
        self.assertFalse(result['synchronous_unicast_g'])
        self.assertTrue(result['synchronous_unicast_t'])
        before_bind = inspect_peer_features(scope+row.replace(b'generation=4',b'generation=0'),station)
        self.assertEqual(before_bind['outcome'],'configured_peer_seen_before_bind')
        self.assertNotIn('synchronous_unicast_t',before_bind)
        wrong = inspect_peer_features(scope+row.replace(b'acb=2',b'acb=3'),station)
        self.assertEqual(wrong['outcome'],'bound_peer_feature_unobserved')
        self.assertFalse(inspect_peer_features(scope.replace(b'overflow=0',b'overflow=1')+row,station)['complete'])
        conflict = scope.replace(b'count=1',b'count=2')+row+row.replace(b'8000',b'4000')
        self.assertEqual(inspect_peer_features(conflict,station)['outcome'],'conflicting_bound_peer_features')

    def test_fresh_pair_requires_native_absence_before_role_and_auth(self):
        request = b'[AUDIOCTRL] PAIR_REMOVE_REQUEST initial_record=1 accepted=1 scope=only-test-peer irq=0\n'
        removed = (b'[AUDIOCTRL] PAIR_REMOVE_CONFIRMED api=0 callback=0 seen=1 native_absent=1 queues_quiet=1 '
                   b'foreign=0 irq=0\n')
        role = b'[AUDIOCTRL] APPLICATION_RADIO_ROLE expected=0 actual=0 generation=1 acb=2 irq=0\n'
        arm = b'[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=1 acb=2 auth=0 enc=0 protection=0 initiator=1 irq=0\n'
        transcript = request + removed + role + arm
        self.assertTrue(inspect_fresh_pair(transcript)['confirmed'])
        for bad in (request + role + removed + arm, transcript.replace(b'native_absent=1', b'native_absent=0'),
                    transcript.replace(b'auth=0', b'auth=1'), transcript.replace(b'foreign=0', b'foreign=1'),
                    transcript + removed):
            self.assertFalse(inspect_fresh_pair(bad)['confirmed'])

    def test_standard_create_checks_actual_command_and_preserves_missing_status(self):
        member = dict(initialized=True, set=8, handle=0xa2, connection=1)
        wire = '0801a2000100'
        events = [dict(stage='queue', opcode=0xa803, prefix=wire), dict(stage='send', opcode=0x2803, prefix=wire),
                  dict(stage='send_return', opcode=0x2803, detail=0)]
        status = dict(stage='ingress', opcode=0x2803, event_type=1, length=4, prefix='0328010b', status=11)
        timeout = dict(stage='retire', opcode=0xa803, detail=0x102, prefix='0d0003280000')
        def review(rows):
            return standard_create_status(dict(complete=True,entries=rows), member)
        self.assertEqual(review(events+[status])['raw_status'],11)
        self.assertEqual(review(events+[timeout])['outcome'],'host_command_timeout')
        self.assertEqual(review(events)['outcome'],'no_observed_controller_status')
        self.assertEqual(review(events+[dict(status,status=0)])['outcome'],'unexpected_controller_event')
        self.assertFalse(review(events+[dict(stage='send',opcode=0x2812)])['transport_verified'])
        self.assertFalse(review([events[0],dict(events[1],prefix='0800a2000100'),events[2]])['transport_verified'])

    def test_ingress_distinguishes_empty_rejection_and_dropped_observations(self):
        scope = (b'[AUDIOCTRL] QUERY_OPEN_RX_SCOPE version=1 generation=1 acb=0 count=0 overflow=0 '
                 b'scope=controller-llcp-entry irq=0\n')
        valid = inspect_open_ingress(scope)
        self.assertTrue(valid['complete'])
        self.assertEqual(valid['outcome'], 'establish_not_observed_at_entry')
        row = (b'[AUDIOCTRL] QUERY_OPEN_RX_HEADER version=1 generation=1 acb=0 '
               b'opcode=0022 length=60 declared=57 expected=59 decision=3 irq=0\n')
        full = scope.replace(b'count=0', b'count=1')
        rejection = inspect_open_ingress(full+row)
        self.assertEqual(rejection['outcome'], 'establish_observed_at_entry')
        self.assertEqual(rejection['establish'][0]['decision_name'], 'invalid_envelope')
        foreign = inspect_open_ingress(full+row.replace(b'generation=1', b'generation=0'))
        self.assertFalse(foreign['establish'])
        self.assertFalse(foreign['other'][0]['owned'])
        for invalid in (b'',full,full.replace(b'overflow=0', b'overflow=1')+row):
            self.assertFalse(inspect_open_ingress(invalid)['complete'])

    def test_vendor_ingress_keeps_full_packet_distinct_from_open(self):
        start = (b'[AUDIOCTRL] LLCP_BOUND acb=0 role=1 generation=7 host_tid=15\n'
                 b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=7 conn=0 acb=0 pair_seen=1 sealed=1 protection=3840 irq=0\n'
                 b'[AUDIOCTRL] QUERY_NATIVE_OPEN_ARMED generation=7 acb=0 role=1 irq=0\n')
        scope = (b'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX_SCOPE version=1 generation=7 acb=0 count=1 '
                 b'ignored=0 overflow=0 scope=protected-parent-controller-entry irq=0\n')
        proposal = (b'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX version=1 index=0 generation=7 acb=0 role=1 peer_type=0 '
                    b'peer=eeef339b8d5c reference=42 protection=3840 opcode=00b2 related=00b2 length=36 pdu='
                    b'b20021' + bytes(range(33)).hex().encode() + b' irq=0\n')
        station = dict(generation=7, handoff_address='eeef339b8d5c')
        valid = start + scope + proposal
        def review(raw, ssap=True):
            return inspect_vendor_open_ingress(raw, station, dict(ssap_open=ssap))
        result = review(valid)
        self.assertTrue(result['complete'])
        self.assertEqual((result['long_proposals'], result['b4_received_at_309']), (1, 0))
        self.assertFalse(result['native_acceptance_proven'] or result['rf_proven'])
        for old, new in ((b'acb=0 role=1', b'acb=1 role=1'),(b'pair_seen=1',b'pair_seen=0'),
                         (b'overflow=0',b'overflow=1'), (b'ignored=0',b'ignored=1'),
                         (b'length=36',b'length=33'), (b'b20021',b'b20020'),
                         (b'peer=eeef',b'peer=feef'),(b'related=00b2',b'related=00b4')):
            self.assertFalse(review(valid.replace(old,new,1))['complete'], old)
        self.assertFalse(review(valid, ssap=False)['complete'])
        self.assertFalse(review(start+scope)['complete'])
        self.assertEqual(review(start+scope.replace(b'count=1', b'count=0'))['long_proposals'], 0)

    def test_vendor_b4_entry_requires_normalized_fixed_shape_and_actual_receiver_role(self):
        prefix = (b'[AUDIOCTRL] LLCP_BOUND acb=0 role=0 generation=7\n'
                  b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=7 conn=0 acb=0 pair_seen=1 sealed=1 protection=3840 irq=0\n'
                  b'[AUDIOCTRL] QUERY_NATIVE_OPEN_ARMED generation=7 acb=0 role=0 irq=0\n'
                  b'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX_SCOPE version=2 generation=7 acb=0 count=1 '
                  b'ignored=0 overflow=0 scope=protected-parent-controller-entry irq=0\n')

        def review(pdu, role=0):
            wire = bytes.fromhex(pdu)
            row = (f'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX version=2 index=0 generation=7 acb=0 role=0 peer_type=0 '
                   f'peer=eeef339b8d5c reference=42 protection=3840 opcode=00b4 related=00b4 '
                   f'length={len(wire)} pdu={wire.hex()} irq=0\n').encode()
            return inspect_vendor_open_ingress(prefix+row, dict(generation=7, handoff_address='eeef339b8d5c'),
                                               dict(ssap_open=True), expected_version='2', receiver_role=role)

        normal = 'b4000708010220000000'
        report = review(normal)
        self.assertEqual(report['b4_entry_fields'], [dict(index=0, group=8, label=1, slot=2, instant=32)])
        self.assertEqual(report['b4_received_at_309'], 1)
        self.assertFalse(report['native_acceptance_proven'] or report['rf_proven'])
        self.assertFalse(review(normal, role=1)['complete'])
        self.assertFalse(review('b4000008010220000000')['complete'])
        self.assertEqual(review('b40006080102200000')['outcome'], 'vendor_b4_envelope_unverified')
        self.assertEqual(review('b4000708010220000040')['outcome'], 'vendor_b4_envelope_unverified')

    def test_vendor_v2_extended_envelope_and_prior_identity(self):
        start = (b'[AUDIOCTRL] LLCP_BOUND acb=0 role=1 generation=7\n'
                 b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=7 acb=0 pair_seen=1 sealed=1 protection=3840 irq=0\n'
                 b'[AUDIOCTRL] QUERY_NATIVE_OPEN_ARMED generation=7 acb=0 role=1 irq=0\n')
        scope = (b'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX_SCOPE version=2 generation=7 acb=0 count=3 '
                 b'ignored=0 overflow=0 scope=protected-parent-controller-entry irq=0\n')

        def row(index, pdu):
            op = pdu[:2][::-1].hex()
            return (f'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX version=2 index={index} generation=7 acb=0 role=1 '
                    f'peer_type=0 peer=eeef339b8d5c reference=42 protection=3840 opcode={op} related={op} '
                    f'length={len(pdu)} pdu={pdu.hex()} irq=0\n').encode()

        precursor = bytes.fromhex('b00038000801') + bytes(27) + b'\x01' + bytes(26)
        confirmation = bytes.fromhex('b10002000801')
        proposal = bytes.fromhex('b20021080100') + bytes(30)

        def review(first, middle, last, scope_line=scope, expected_version='2'):
            uart = start + scope_line + row(0, first) + row(1, middle) + row(2, last)
            return inspect_vendor_open_ingress(uart, dict(generation=7, handoff_address='eeef339b8d5c'),
                                               dict(ssap_open=True), expected_version=expected_version)

        result = review(precursor, confirmation, proposal)
        self.assertTrue(result['complete'])
        self.assertEqual((result['precursors_at_entry'], result['b1_at_entry']), (1, 1))
        self.assertEqual(result['preceding_b0_identity_matches'], [dict(b2_index=2, b0_indexes=[0])])
        self.assertFalse(result['native_acceptance_proven'] or result['rf_proven'])
        self.assertEqual(review(proposal, confirmation, precursor)['preceding_b0_identity_matches'],
                         [dict(b2_index=0, b0_indexes=[])])
        for amended in (precursor[:5] + b'\x02' + precursor[6:], precursor[:33] + b'\x02' + precursor[34:]):
            self.assertEqual(review(amended, confirmation, proposal)['preceding_b0_identity_matches'],
                             [dict(b2_index=2, b0_indexes=[])])
        for invalid in (precursor[:3], precursor[:3] + b'\x01' + precursor[4:],
                        b'\xb0\x00\x3d\x00' + bytes(61)):
            self.assertFalse(review(invalid, confirmation, proposal)['complete'])
        self.assertFalse(review(precursor, confirmation, proposal, scope.replace(b'version=2', b'version=1'))['complete'])
        self.assertFalse(review(precursor, confirmation, proposal, expected_version='1')['complete'])

    def test_label_completion_is_required_before_the_actual_create(self):
        send = dict(stage='send',opcode=0x280f)
        complete = dict(stage='label_report',status=0,parameters_present=True)
        create = dict(stage='queue',opcode=0xa812)
        self.assertTrue(labels_before_create(dict(entries=[send,complete,create])))
        for order in ([send,create,complete], [send,create], [complete,create], [send,dict(complete,status=11),create]):
            self.assertFalse(labels_before_create(dict(entries=order)))

    def test_vendor_context_needs_matching_ingress_and_retirement(self):
        b0=bytearray(bytes.fromhex('b000380008005000') + bytes(52))
        b0[33]=1
        b0[50:57]=(320 | (320 << 13) | (327 << 26) | (327 << 39)).to_bytes(7,'little')
        b2=bytes.fromhex('b20021080000b4720000') + bytes(26)
        summary=dict(complete=True, preceding_b0_identity_matches=[dict(b2_index=1,b0_indexes=[0])],
                     records=[dict(pdu=b0.hex()),dict(pdu=b2.hex(),generation='7',acb='0')])
        uart=(b'[AUDIOCTRL] QUERY_VENDOR_CONTEXT version=1 generation=7 acb=0 group=8 label=0 '
              b'precursor=1 proposal=1 member=0 instant=29364 ticks=80 sdu_g=320 sdu_t=320 '
              b'rejected=0 duplicates=0 error=0 retired=1 irq=0\n')
        self.assertTrue(inspect_vendor_context(uart,summary)['confirmed'])
        for incomplete in (b0[:53],b0[:-1],b0+b'\0'):
            ingress=dict(summary,records=[dict(pdu=incomplete.hex()),summary['records'][1]])
            self.assertFalse(inspect_vendor_context(uart,ingress)['confirmed'])
        for high in (1, 2, 3):
            with self.subTest(peer_sdu=320 + (high << 11)):
                other=bytearray(b0)
                other[53]|=high
                ingress=dict(summary,records=[dict(pdu=other.hex()),summary['records'][1]])
                report=inspect_vendor_context(uart,ingress)
                self.assertFalse(report['confirmed'])
                self.assertEqual(report['outcome'],'vendor_context_profile_mismatch')
        for wrong in (uart+uart, uart.replace(b'generation=7',b'generation=8'),uart.replace(b'retired=1',b'retired=0'),
                      uart.replace(b'instant=29364',b'instant=29365'),uart.replace(b'rejected=0',b'rejected=1')):
            self.assertFalse(inspect_vendor_context(wrong,summary)['confirmed'])
        ambiguous=dict(summary,preceding_b0_identity_matches=[dict(b2_index=1,b0_indexes=[0,0])])
        self.assertFalse(inspect_vendor_context(uart,ambiguous)['confirmed'])
        self.assertFalse(inspect_vendor_context(uart,dict(summary,complete=False))['confirmed'])

    def test_b2_queue_binds_one_retired_proposal_without_using_reference_as_time(self):
        context=dict(confirmed=True, records=[dict(generation='1',acb='0',group='8',label='0',
                                                 member='0',instant='50840')])
        ingress=dict(preceding_b0_identity_matches=[dict(b2_index=1)],records=[{},dict(reference='162')])
        raw=(b'[AUDIOCTRL] QUERY_VENDOR_INGRESS version=1 generation=1 acb=0 group=8 label=0 slot=0 '
             b'instant=50840 queued_us=100 taken_us=311 queued_ref=162 taken_ref=163 valid=1 irq=0\r\n')
        self.assertEqual(inspect_b2_queue(raw,ingress,context)['queue_us'],211)
        self.assertEqual(inspect_b2_queue(raw.replace(b'taken_ref=163',b'taken_ref=162'),
                                          ingress,context)['queue_us'],211)
        self.assertFalse(inspect_b2_queue(raw,ingress,dict(context,confirmed=False))['confirmed'])
        for bad in (b'',raw+raw,raw.replace(b'valid=1', b'valid=0 valid=1')):
            self.assertFalse(inspect_b2_queue(bad,ingress,context)['confirmed'])
        for key,value in ((b'generation=1',b'generation=2'),(b'group=8',b'group=7'),
                          (b'slot=0',b'slot=1'),(b'instant=50840',b'instant=50841'),
                          (b'queued_ref=162',b'queued_ref=160'),(b'taken_ref=163',b'taken_ref=161'),
                          (b'queued_us=100',b'queued_us=0'),(b'taken_us=311',b'taken_us=99'),
                          (b'taken_us=311',b'taken_us=18446744073709551616'),
                          (b'valid=1',b'valid=0'),(b'irq=0',b'irq=1')):
            with self.subTest(key=key,value=value):
                self.assertFalse(inspect_b2_queue(raw.replace(key,value),ingress,context)['confirmed'])

    def test_vendor_radio_checks_raw_profile_and_keeps_block_distinct(self):
        b0 = 'b0003800080050002455ae7d55ae7d1027007102110101737e8a7f737e8a7f000001007017f600f6000170170070170000f04001281c85a380011800'
        b2 = 'b20021080000b472000000febe8f010080f3bfff3f' + '00'*15
        ingress = dict(preceding_b0_identity_matches=[dict(b2_index=1,b0_indexes=[0])],
                       records=[dict(pdu=b0),dict(pdu=b2)])
        context = dict(confirmed=True, records=[dict(generation='7',acb='0')])
        base = (b'[AUDIOCTRL] QUERY_VENDOR_RADIO version=1 generation=7 acb=0 pid=7dae55 '
                b'period_g=10000 period_t=10000 pdu_g=327 pdu_t=327 slot_g=24 slot_t=24 '
                b'stage=5 result=-4 irq=0\n')
        maps = (b'[AUDIOCTRL] QUERY_VENDOR_RADIO_MAP version=1 generation=7 acb=0 local_begin=600 '
                b'phase_us=3000 ref=1 reservation=52 revision=0 effective=0 '
                b'peer=febe8f010080f3bfff3f parent_sed=00000000000000000000 irq=0\n')
        blocked = inspect_vendor_radio(base+maps,ingress,context)
        self.assertEqual((blocked['confirmed'],blocked['outcome'],blocked['installed']),
                         (True,'conditional_block',False))
        passed = base.replace(b'stage=5 result=-4',b'stage=6 result=0')
        self.assertFalse(inspect_vendor_radio(passed+maps,ingress,context)['confirmed'])
        witness = maps.replace(b'revision=0',b'revision=1').replace(b'parent_sed=00',b'parent_sed=01')
        self.assertEqual(inspect_vendor_radio(passed+witness,ingress,context)['outcome'],'conditional_match')
        for damaged in (base+base+maps, base+maps.replace(b'peer=fe',b'peer=ff'),
                        base.replace(b'slot_t=24',b'slot_t=23')+maps,
                        base+maps.replace(b'generation=7',b'generation=8')):
            self.assertFalse(inspect_vendor_radio(damaged,ingress,context)['confirmed'])

    def test_vendor_radio_v2_matches_phy_and_preserves_exact_slots(self):
        b0 = bytearray.fromhex('b0003800080050002455ae7d55ae7d1027007102110101737e8a7f737e8a7f000001'
                               '007017f600f6000170170070170000f04001281c85a380011800')
        b0[49], b0[56], b0[57], b0[58] = 0xf5, 0xd0, 0, 13
        b2 = 'b20021080000b472000000febe8f010080f3bfff3f' + '00'*15
        context = dict(confirmed=True, records=[dict(generation='7', acb='0')])
        uart = (b'[AUDIOCTRL] QUERY_VENDOR_RADIO version=2 generation=7 acb=0 pid=7dae55 '
                b'period_g=10000 period_t=10000 pdu_g=327 pdu_t=327 slot_g=13 slot_t=13 '
                b'frame=0 bw=1 pilot=3 stage=6 result=0 irq=0\n'
                b'[AUDIOCTRL] QUERY_VENDOR_RADIO_MAP version=1 generation=7 acb=0 local_begin=600 '
                b'phase_us=5000 ref=1 reservation=30 revision=1 effective=4 '
                b'peer=febe8f010080f3bfff3f parent_sed=01000000000000000000 irq=0\n')
        def parse(sample, precursor, require_crc=False):
            ingress = dict(preceding_b0_identity_matches=[dict(b2_index=1, b0_indexes=[0])],
                           records=[dict(pdu=precursor.hex()), dict(pdu=b2)])
            return inspect_vendor_radio(sample, ingress, context, require_crc=require_crc)
        self.assertEqual(parse(uart, b0)['outcome'], 'conditional_match')
        self.assertFalse(parse(uart.replace(b'bw=1', b'bw=0'), b0)['confirmed'])
        self.assertFalse(parse(uart.replace(b'reservation=30', b'reservation=29'), b0)['confirmed'])
        radio_v3 = uart.replace(b'QUERY_VENDOR_RADIO version=2', b'QUERY_VENDOR_RADIO version=3')
        crc = (b'[AUDIOCTRL] QUERY_VENDOR_RADIO_CRC version=1 generation=7 acb=0 '
               b'type=0 raw_g=7f8a7e73 raw_t=7f8a7e73 initial=8a7e73 irq=0\n')
        self.assertEqual(parse(uart, b0, True)['outcome'], 'vendor_radio_crc_profile_missing')
        self.assertEqual(parse(radio_v3+crc, b0, True)['crc'],
                         dict(type=0, raw=[0x7f8a7e73,0x7f8a7e73], initial=0x8a7e73, installed=False))
        for wrong in (b'', crc+crc, crc.replace(b'initial=8a7e73', b'initial=7f8a7e'),
                      crc.replace(b'type=0', b'type=1'), crc.replace(b'generation=7', b'generation=8')):
            self.assertEqual(parse(radio_v3+wrong, b0)['outcome'], 'vendor_radio_crc_report_mismatch')
        for offset, mask in ((31,1), (31,2), (26,1), (30,1)):
            changed = bytearray(b0)
            changed[offset] ^= mask
            self.assertEqual(parse(radio_v3+crc, changed)['outcome'], 'vendor_radio_crc_profile_mismatch')
        short = bytearray(b0)
        short[58] = 12
        self.assertFalse(parse(uart.replace(b'slot_t=13', b'slot_t=12'), short)['confirmed'])
        b0[49] = 0xf1
        self.assertEqual(parse(uart, b0)['outcome'], 'vendor_radio_phy_mismatch')

    def test_member_hci_trace_keeps_security_metadata_but_rejects_bytes(self):
        def journal(rows, overflow=0):
            header = struct.pack('<9I', 0x484d4350, 1, 516, 1, 7, 8, 0xa2, len(rows), overflow)
            return (header + b''.join(struct.pack('<IHHBB8s2x', *row) for row in rows)).ljust(516, b'\0')
        rows = [(161, 0x1c28, 27, 2, 0, b''), (0x0b0001, 0x1c28, 4, 4, 0, b''),
                (161, 0x2812, 7, 2, 7, bytes.fromhex('080001a2000100'))]
        trace = native_member_hci_record(journal(rows))
        self.assertTrue(trace['complete'])
        self.assertEqual([entry['prefix'] for entry in trace['entries']], ['', '', '080001a2000100'])
        self.assertEqual(trace['entries'][1]['detail'], 0x0b0001)
        self.assertEqual((trace['entries'][1]['event_type'], trace['entries'][1]['status']), (1, 0x0b))
        with self.assertRaises(ValueError):
            native_member_hci_record(journal([(161, 0x1c28, 27, 2, 1, b'x')]))
        self.assertFalse(native_member_hci_record(journal([rows[0]]*24, overflow=1))['complete'])

    def test_open_reply_cannot_substitute_for_member_or_retirement(self):
        record = struct.pack('<15I3I6s2x3I6s2x', 0x414f4350, 1, 100, 1, 0, 7, 42, 1, 2, 0, 0, 1, 1, 1, 1,
                             0, 1, 6, bytes.fromhex('020201000200'), 0, 1, 6, bytes.fromhex('050201000200'))
        member = struct.pack('<17I', 0x4d4f4350, 1, 68, 1, 7, 8, 0, 0xa2, 0, 2, 1, 1, 0, 22, 0, 1, 1)
        channel, member = native_open_record(record), native_member_record(member)
        link = dict(generation=1, local_conn=7, client_id=0)
        allocation = (8, 0, 0xa2)
        transcript = (
            b'[AUDIOCTRL] SERVICE_CHANNEL_BIND generation=1 role=1 irq=0\n'
            b'[AUDIOCTRL] RELEASE_RESPONSE_CONTRACT generation=1 deferred=1 irq=0\n'
            b'[AUDIOCTRL] PCM_CONFIG_SERVE handle=42 error=0 ap1=7 ap2=7 request=02020102 response=020201000200 irq=0\n'
            b'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=1 epoch=1 role=1 handle=0 associated=3 tx=1 rx=1 '
            b'observed_generation=1 status=32768 irq=0 wire=' + b'02'*56 + b' map=' + b'ff'*10 + b'\n'
            b'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=42 epoch=2 error=0 value=050201010201 irq=0\n'
            b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 '
            b'inflight=0 term_queued=1 term_ack=1 term_rx=0 term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0\n'
            b'[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=2 error=0 value=050201000200 irq=0\n'
            b'[AUDIOCTRL] PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0\n')
        self.assertTrue(inspect_open(transcript, link, channel, member, allocation)['confirmed'])
        media = transcript.replace(b'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=42 epoch=2',
            b'[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=0 error=0 value=01010200 irq=0\n'
            b'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=42 epoch=10 error=0 value=030102 irq=0\n'
            b'[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=10 error=0 value=03010200 irq=0\n'
            b'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=42 epoch=11 error=0 value=04020102 irq=0\n'
            b'[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=11 error=0 value=040201000200 irq=0\n'
            b'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=42 epoch=2')
        self.assertFalse(inspect_open(media, link, channel, member, allocation)['confirmed'])
        checked = inspect_open(media, link, channel, member, allocation, query_media=True)
        self.assertTrue(checked['confirmed'])
        self.assertEqual(len(checked['ws63_rows']['SERVICE_MEDIA_REPLY']),4)
        for bad in (media.replace(b'050201000200', b'040201000200'),
                    media.replace(b'REPLY epoch=2', b'REPLY epoch=11'),
                    media+b'[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=2 error=0 value=050201000200 irq=0\n'):
            self.assertFalse(inspect_open(bad, link, channel, member, allocation, query_media=True)['confirmed'])
        for changed in (dict(member, handle=0xa3), dict(member, up=0), dict(member, host_clear=0)):
            verdict = inspect_open(transcript, link, channel, changed, allocation)
            self.assertFalse(verdict['confirmed'])
            self.assertTrue(verdict['ssap_open'])
        bad_ws63 = transcript.replace(b'term_ack=1', b'term_ack=0')
        self.assertFalse(inspect_open(bad_ws63, link, channel, member, allocation)['confirmed'])
        self.assertFalse(native_open_record(bytes(100))['initialized'])
        with self.assertRaises(ValueError):
            native_open_record(record[:-1])

    def test_reverse_ack_without_matching_stock_request_does_not_open(self):
        link = dict(generation=1, local_conn=7, client_id=0)
        receipt = dict(initialized=True, generation=1, conn=7, role_rc=0, role=1, register_rc=0, set=1, label=1,
                       native=0, requests=0, foreign=0, early_state=0, native_handle=0xffffffff, standard=1,
                       standard_handle=0xa2, response_issued=0, response_rc=0xffffffff, linked=0, cleared=0)
        no_channel = dict(initialized=False)
        ack = b'[AUDIOCTRL] LLCP_EVENT generation=1 event=1 opcode=34 result=0 irq=0\n'
        result = inspect_incoming_open(ack, link, no_channel, no_channel, receipt)
        self.assertTrue(result['ws63_establish_ack'])
        self.assertTrue(result['fangge_armed'])
        self.assertFalse(result['incoming_identity_confirmed'])
        self.assertFalse(result['confirmed'])
        self.assertEqual(result['outcome'], 'no_matching_controller_member_request')
        linked = dict(receipt, native=1, requests=1, native_handle=0xa2, response_issued=1, response_rc=0, linked=1, cleared=1)
        self.assertTrue(inspect_incoming_open(ack, link, no_channel, no_channel, linked)['incoming_identity_confirmed'])
        for rejected in (dict(linked, native=2), dict(linked, foreign=1), dict(linked, standard_handle=0xa3)):
            self.assertFalse(inspect_incoming_open(ack, link, no_channel, no_channel, rejected)['incoming_identity_confirmed'])

    def test_controller_retirement_distinguishes_raw_status_paths(self):
        completion = dict(events=1, reason=0, length=6, prefix='0128010f0800')
        self.assertEqual(native_command_result(completion, 0x2801),
                         dict(outcome='command_complete', status=15, controller_credit=1,
                              returned_set=8, returned_member_count=0))
        self.assertEqual(native_command_result(completion, 0x2804)['outcome'], 'unclassified_retirement')
        early = dict(events=1, reason=15, length=6, prefix='0f00ee000000')
        self.assertEqual(native_command_result(early, 0x2801), dict(outcome='command_status_error', status=15))
        timeout = dict(events=1, reason=0x102, length=6, prefix='0d0001280000')
        self.assertEqual(native_command_result(timeout, 0x2801),
                         dict(outcome='host_command_timeout', reason=258, local_error=13))
        self.assertEqual(native_command_result(timeout, 0x2804)['outcome'], 'unclassified_retirement')
        for altered, outcome in ((dict(completion, events=2), 'ambiguous'),
                                 (dict(completion, events=0), 'unobserved'),
                                 (dict(completion, prefix=None), 'unclassified_retirement'),
                                 (dict(early, reason=6), 'unclassified_retirement')):
            self.assertEqual(native_command_result(altered, 0x2801)['outcome'], outcome)

    def setUp(self):
        self.link = dict(local_conn=0, generation=1)
        self.sample = (b'[AUDIOCTRL] QUERY_NATIVE_PARENT version=1 generation=1 conn=0 acb=3 role=1 interval=100 '
                       b'sequence=86 duration88=8 duration92=8 timeout=508 protection=3840 map_pending=0 '
                       b'pcm_us=10000 pcm_bytes=320 irq=0\n')
        self.opened = (b'[AUDIOCTRL] CONNECTION id=0 state=1\n'
                       b'[AUDIOCTRL] LLCP_BOUND generation=1 acb=3 role=1\n'
                       b'[AUDIOCTRL] PCM_CONFIG_SERVE ap=1\n[AUDIOCTRL] PCM_CONFIG_SERVE ap=2\n')
        self.closed = b'[AUDIOCTRL] CONNECTION id=0 state=2\n'

    def test_actual_parent_can_differ_from_pcm_period(self):
        result = inspect_parent(self.opened+self.sample+self.closed,self.link)
        self.assertTrue(result['confirmed'])
        self.assertTrue(result['protected'])
        self.assertFalse(result['ten_ms_parent_match'])

    def test_native_provenance_is_required(self):
        self.assertEqual(inspect_parent(self.opened+self.closed,self.link)['outcome'],'native_snapshot_unobserved')
        old = self.sample.replace(b'generation=1', b'generation=2')
        self.assertFalse(inspect_parent(self.opened+old+self.closed,self.link)['confirmed'])
        self.assertFalse(inspect_parent(self.opened+self.sample+self.sample+self.closed,self.link)['confirmed'])

    def test_sealed_material_requires_real_pair_and_retirement_receipt(self):
        rows = (b'[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=3 auth=0 enc=0 protection=0 irq=0\n'
                b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=1 conn=0 acb=3 auth_seen=1 pair_seen=1 protection=3840 sealed=1 irq=0\n') + self.sample + (
                b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=1 fault=0 cleared=1 irq=0\n'
                b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 fault=0 notification_error=0 irq=0\n')
        parent = dict(generation=1, conn=0, acb=3)
        self.assertTrue(inspect_auth(rows,parent)['confirmed'])
        for good,bad in ((b'cleared=1',b'cleared=0'),(b'pair_seen=1',b'pair_seen=0'),(b'auth_seen=1',b'auth_seen=0')):
            self.assertFalse(inspect_auth(rows.replace(good,bad),parent)['confirmed'])

    def test_group_configuration_requires_both_ids_and_real_retirement(self):
        link = dict(generation=1, local_conn=7)
        host = dict(initialized=True, generation=1, connection=7, phase=4, init_rc=0, deinit_rc=0,
                    creates=1, removes=1, wrong=0, host_new=1, host_gone=1, set=8, group=0,
                    host_set=8, host_member=0)

        def served(ap, set_id=8, group=0):
            fields = b'\x01' + codec() + b'\x02' + qos()[:2] + bytes((set_id, group)) + qos()[4:]
            fields += b'\x03' + metadata(29)
            wire = bytes((1, 1, ap)) + len(fields).to_bytes(2, 'little') + fields
            return f'[AUDIOCTRL] PCM_CONFIG_SERVE request={wire.hex()} response=0101{ap:02x}00 irq=0\n'.encode()

        uart = served(1) + served(2)
        self.assertTrue(inspect_group(uart, link, host)['confirmed'])
        verdict = inspect_group(served(1) + served(2, 8, 1), link, host)
        self.assertEqual(verdict['outcome'], 'configured_group_does_not_match_native_allocation')
        verdict = inspect_group(uart, link, dict(host, host_gone=0))
        self.assertEqual(verdict['outcome'], 'native_host_group_retirement_unverified')
        self.assertFalse(inspect_group(uart, link, dict(host, host_set=9))['confirmed'])
        self.assertFalse(inspect_group(uart, link, dict(host, generation=2))['confirmed'])
        self.assertTrue(inspect_group(uart, link, dict(host, deinit_rc=0xffffffff), controller=True)['confirmed'])
        self.assertFalse(inspect_group(uart, link, host, controller=True)['confirmed'])

    def test_controller_requires_native_body_completion_and_retirement(self):
        link = dict(generation=1, local_conn=7)
        group = dict(set=8, group=0, phase=4, deinit_rc=0xffffffff, removes=1, host_gone=1)
        record = dict(initialized=True, generation=1, connection=7, role_rc=0, role=0, register_rc=0,
                      set_rc=0, set_done=1, set_status=0, count=1, member=0, group_handle=0x50, member_handle=0x101,
                      remove_rc=0, remove_done=1, remove_status=0, remove_len=1, remove_set=8, conflict=0, set_len=23,
                      set_wire='0810270010270000000014001400010100400140010000')
        self.assertTrue(inspect_controller(link, group, record)['confirmed'])
        for change in (dict(generation=2), dict(set_wire='00'*23), dict(set_done=0), dict(set_status=1),
                       dict(member_handle=0xffff), dict(conflict=1)):
            self.assertFalse(inspect_controller(link, group, dict(record, **change))['configured'])
        for change in (dict(remove_done=0), dict(remove_status=1), dict(remove_set=9)):
            verdict = inspect_controller(link, group, dict(record, **change))
            self.assertTrue(verdict['configured'])
            self.assertFalse(verdict['retired'])
        self.assertFalse(inspect_controller(link, dict(group, host_gone=0), record)['retired'])
        fixed = dict(record, version=2, sent_len=22, sent_wire=record['set_wire'][:28]+record['set_wire'][30:])
        self.assertTrue(inspect_controller(link, group, fixed)['confirmed'])
        self.assertFalse(inspect_controller(link, group, dict(fixed, sent_len=23))['configured'])
        cross = {key: fixed[key][:16] + '01' + fixed[key][18:] for key in ('set_wire', 'sent_wire')}
        self.assertTrue(inspect_controller(link, group, dict(fixed, **cross), allocation=1)['confirmed'])
        self.assertFalse(inspect_controller(link, group, fixed, allocation=1)['configured'])
        cross = dict(fixed, **cross, version=3)
        set_result = dict(events=1, reason=0, length=8, prefix='0128010008010101')
        remove_result = dict(events=1, reason=0, length=5, prefix='0428010008')
        cross.update(set_result=set_result, remove_result=remove_result)
        self.assertTrue(inspect_controller(link, group, cross, allocation=1)['confirmed'])
        invalid_handle = dict(cross, set_result=dict(set_result, prefix='0128010008010001'))
        self.assertEqual(inspect_controller(link, group, invalid_handle, allocation=1)['outcome'],
                         'controller_group_raw_completion_unverified')
        invalid_remove = dict(cross, remove_result=dict(remove_result, prefix='042801000a'))
        self.assertEqual(inspect_controller(link, group, invalid_remove, allocation=1)['outcome'],
                         'controller_group_raw_removal_unverified')
        tx = dict(calls=1, length=27, returns=1, status=0, wire='a101281600'+cross['sent_wire'])
        cross.update(version=4, set_transport=tx, set_ingress=dict(set_result, reason=2),
                     remove_ingress=dict(remove_result, reason=2),
                     remove_transport=dict(calls=1, length=6, returns=1, status=0, wire='a10428010008'))
        self.assertTrue(inspect_controller(link, group, cross, allocation=1)['confirmed'])
        self.assertFalse(inspect_controller(link, group, dict(cross, set_transport=dict(tx, returns=0)),
                                            allocation=1)['confirmed'])

    def test_controller_ingress_does_not_promote_status_or_late_completion(self):
        complete = dict(events=1, length=8, reason=2, prefix='012801000801a200')
        retired = dict(complete, reason=0)
        self.assertTrue(controller_ingress(complete, retired, 0x2801)['matches_host_retirement'])
        self.assertEqual(controller_ingress(dict(complete, reason=1), retired, 0x2801)['outcome'],
                         'not_command_complete')
        self.assertEqual(controller_ingress(dict(complete, events=2), retired, 0x2801)['outcome'], 'ambiguous')
        self.assertEqual(controller_ingress(dict(complete, events=0), retired, 0x2801)['outcome'], 'unobserved')
        self.assertEqual(controller_ingress(complete, retired, 0x2811)['outcome'], 'invalid_command_complete')
        timeout = dict(events=1, length=6, reason=0x102, prefix='0d0001280000')
        self.assertFalse(controller_ingress(complete, timeout, 0x2801)['matches_host_retirement'])

    def test_configuration_replies_survive_unverified_control_retirement(self):
        receipt = configuration_receipt(dict(confirmed=False, outcome='duplex_configuration_confirmed',
                                             retirement=dict(confirmed=False)))
        self.assertTrue(receipt['duplex_configure_replies_verified'])
        self.assertFalse(receipt['duplex_control_retired'])
        self.assertFalse(receipt['duplex_configuration'])

    def test_fixed_controller_requires_stock_wire_and_native_member(self):
        link = dict(local_conn=7, generation=1)
        group = dict(set=8, group=0, phase=4, deinit_rc=0xffffffff, removes=1, host_gone=1)
        body = '080010270010270001012800000100010001400140014701470100000000000003030101'
        record = dict(initialized=True, version=5, generation=1, connection=7, role_rc=0, role=0, register_rc=0,
                      set_rc=0, set_done=1, set_status=0, count=1, member=0, group_handle=0, member_handle=0x101,
                      remove_rc=0, remove_done=1, remove_status=0, remove_len=1, remove_set=8, conflict=0,
                      set_len=36, set_wire=body, sent_len=36, sent_wire=body,
                      set_transport=dict(calls=1, length=41, returns=1, status=0, wire='a111282400'+body),
                      set_result=dict(events=1, length=8, reason=0, prefix='1128010008010101'),
                      remove_transport=dict(calls=1, length=6, returns=1, status=0, wire='a10428010008'),
                      remove_result=dict(events=1, length=5, reason=0, prefix='0428010008'))
        record.update(set_ingress=dict(record['set_result'], reason=2),
                      remove_ingress=dict(record['remove_result'], reason=2))
        self.assertTrue(inspect_controller(link, group, record)['confirmed'])
        fault = dict(group, phase=8, generation=1, connection=7, wrong=0, creates=1,
                     host_new=1, host_set=8, host_member=0)
        observed = inspect_controller(link, fault, record)
        self.assertTrue(observed['fault_remove_receipts'])
        self.assertFalse(observed['confirmed'] or observed['retired'])
        for key, change in (('remove_transport', {'returns':0}), ('remove_result', {'events':0}),
                            ('remove_ingress', {'reason':1}), ('remove_result', {'prefix':'0428000008'})):
            bad = dict(record, **{key:dict(record[key], **change)})
            self.assertFalse(inspect_controller(link, fault, bad).get('fault_remove_receipts'))
        for key in ('generation','connection','host_set','host_new','host_gone','phase'):
            self.assertFalse(inspect_controller(link, dict(fault, **{key:0}), record).get('fault_remove_receipts'))
        bad = dict(record, set_result=dict(record['set_result'], prefix='0128010008010101'))
        self.assertFalse(inspect_controller(link, group, bad)['confirmed'])
        bad = dict(record, set_transport=dict(record['set_transport'], status=1))
        self.assertFalse(inspect_controller(link, group, bad)['confirmed'])
        bad = dict(record, set_ingress=dict(record['set_ingress'], events=0))
        self.assertEqual(inspect_controller(link, group, bad)['outcome'], 'controller_group_dli_completion_unverified')
        bad = dict(record, remove_ingress=dict(record['remove_ingress'], prefix='0428010009'))
        verdict = inspect_controller(link, group, bad)
        self.assertTrue(verdict['configured'])
        self.assertFalse(verdict['retired'])
        self.assertEqual(verdict['outcome'], 'controller_group_dli_removal_unverified')
        standard_body = body[:2] + body[4:]
        complete = dict(events=1, length=8, reason=0, prefix='0228010008010101')
        standard = dict(record, version=6, set_len=35, set_wire=standard_body, sent_len=35,
                        sent_wire=standard_body, set_result=complete, set_ingress=dict(complete, reason=2),
                        set_transport=dict(calls=1, length=40, returns=1, status=0, wire='a102282300'+standard_body))
        self.assertTrue(inspect_controller(link, group, standard)['confirmed'])
        self.assertFalse(inspect_controller(link, group, dict(standard, set_wire=body))['configured'])
        timeout = dict(events=1, length=6, reason=0x102, prefix='0d0002280000')
        unconfirmed = dict(standard, set_done=0, set_result=timeout, set_ingress=dict(events=0))
        verdict = inspect_controller(link, group, unconfirmed)
        self.assertFalse(verdict['confirmed'])
        self.assertTrue(verdict['transport_verified'])
        self.assertEqual(verdict['raw_set']['outcome'], 'host_command_timeout')
        self.assertEqual(verdict['set_dli_ingress']['outcome'], 'unobserved')


class TestVendorMapCoverage(unittest.TestCase):
    context = dict(confirmed=True, records=[dict(generation='7', acb='0', group='8', label='0')])
    raw = (b'[AUDIOCTRL] QUERY_VENDOR_MAP_SCOPE version=1 generation=7 acb=0 group=8 label=0 entries=5 '
           b'stale=0 short=0 outside=0 unprotected=0 protected=5 delegated=3 armed=5 after_b2=3 overflow=0 irq=0\r\n'
           b'[AUDIOCTRL] QUERY_VENDOR_MAP_RX version=1 generation=7 acb=0 op13=1 ref13=3 bad13=0 '
           b'op209=1 ref209=4 len209=35 not35=0 decl209=32 not32=0 r03_13=0 r0c_13=0 r03_209=0 '
           b'r0c_209=0 r03_203=1 r0c_203=0 bad_reply=0 irq=0\r\n')

    def inspect(self, data):
        from compare_native_parent import inspect_vendor_map_coverage
        return inspect_vendor_map_coverage(data, self.context)

    def test_delegation_does_not_imply_acceptance(self):
        r = self.inspect(self.raw)
        self.assertTrue(r['complete'])
        self.assertEqual(r['outcome'], 'observed_0209')
        self.assertEqual(r['observations']['r03_209'], 0)
        self.assertEqual(r['observations']['r03_203'], 1)
        odd = self.raw.replace(b'len209=35 not35=0', b'len209=34 not35=1')
        self.assertTrue(self.inspect(odd)['complete'])
        empty = self.raw.replace(b'op209=1 ref209=4 len209=35', b'op209=0 ref209=0 len209=0')
        empty = empty.replace(b'decl209=32', b'decl209=0')
        self.assertEqual(self.inspect(empty)['outcome'], 'no_0209_in_covered_entries')

    def test_no_verdict_on_truncation_inconsistent_or_old_evidence(self):
        self.assertFalse(self.inspect(self.raw * 2)['complete'])
        self.assertFalse(self.inspect(self.raw[:-3])['complete'])
        for old,new in [(b'irq=0', b'irq=1'), (b'acb=0', b'acb=1'), (b'group=8', b'group=2'),
                        (b'generation=7', b'generation=8'), (b'overflow=0', b'overflow=1'),
                        (b'op209=1', b'op209=0'), (b'not32=0', b'not32=1'),
                        (b'not35=0', b'not35=2'), (b'delegated=3', b'delegated=4'),
                        (b'entries=5', b'entries=6 stale=0'), (b'entries=5', b'entries=6'),
                        (b'entries=5 stale=0', b'entries=6 stale=1'),
                        (b'ref13=3', b'ref13=4294967296'), (b'bad_reply=0', b'bad_reply=1')]:
            with self.subTest(new=new):
                self.assertFalse(self.inspect(self.raw.replace(old,new))['complete'])
