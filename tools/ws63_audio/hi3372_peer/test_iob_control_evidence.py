"""Checks for the offline paired control-word observations. No board access."""
import copy
import json
import struct
import unittest
from unittest.mock import patch
import live_map
from media_evidence import review as media_review

from iob_control_evidence import (ARTIFACTS, CAPTURE, CONTROL_INDEXES, DISPATCH_MANIFESTS, FOLLOWER_ELF, LEAD_MANIFEST,
                                  SDK, START_MANIFESTS, UART, WINDOWS, checked_read, failure_order, getter_bit,
                                  base_order, dispatch_receipt, history_program, lead_report, read_code_windows, rejection_endpoint, rejection_paths,
                                  child_setup_observation, link_setup_observation, error_length_boundaries, SETUP_MANIFEST,
                                  iv_comparison, iv_receive_counts, outbound_label_record, unicast_labels,
                                  cadence_intervals, cadence_review, member_cadence,
                                  source_ticks, member_segments, member_clock_comparison,
                                  member_history, rejection_review, review, review_history, RX_CLASS,
                                  rx_class_program, RX_LENGTH, rx_length_field, rx_length_program, schedule_position,
                                  route_fields, timing_controls, unpack_control)


class Selector(unittest.TestCase):
    def setUp(self):
        from ccm_selector import member_points
        self.blob = bytearray(736)
        self.auth = dict(generation=1, conn=1, indication=dict(crypto_algo=1, both_enabled=True))
        owner = dict(g_generation=1, g_connection=1, g_handle=162, external_set=8, member_slot=0)
        self.group = dict(complete=True, points=[])
        self.read = lambda: member_points(self.blob, owner, self.auth, self.group)
        struct.pack_into('<8I', self.blob, 0, 0x314d4343, 1, 736, 1, 1, 162, 255, 0)
        for i, accepted in enumerate((0, 0, 1, 32, 1, 1, 2, 32)):
            event = (10, 30, 50, 81, 50, 51, 52, 82)[i]
            begin, end = event*100 + i*3, event*100 + i*3+1
            if i < 4:
                self.group['points'].append(dict(begin_us=begin, end_us=end, accepted=accepted, valid=True,
                                                 event=event, tx_base=event, rx_base=event))
            pos = 32+i*88
            struct.pack_into('<2QIHH', self.blob, pos, begin, end, accepted, 1, 0)
            for side in (24, 56):
                struct.pack_into('<I12HB3x', self.blob, pos+side, event, 0x1400, 0x1400, 0xf00, 0xf00,
                                 1, int(event>50), event, 0, 0, event, 0, 0, 0)

    def test_stable_head_is_not_air_evidence(self):
        r = self.read()
        self.assertTrue(r['complete'])
        self.assertEqual(r['first_observed_head'], 5)
        self.assertIsNone(r['first_actual_tx'])
        self.assertIsNone(r['independent_mic'])
        self.auth['indication'] = None
        self.assertFalse(self.read()['complete'])
        self.assertIsNone(self.read()['points'][1]['agrees_with_cm'])

    def test_wrong_owner_truncation_stale_and_mixed_brackets(self):
        for at in (0, 12, 20, 24, 28, 32, 32+24, 32+56+6, 32+56+29):
            self.blob[at] ^= 1
            with self.assertRaises(ValueError, msg=at):
                self.read()
            self.blob[at] ^= 1
        self.blob.pop()
        with self.assertRaises(ValueError):
            self.read()

    def test_disagreement_stays_visible(self):
        for offset in (24, 56):
            struct.pack_into('<H', self.blob, 32+offset+6, 0)
        self.assertEqual(self.read()['different'], [0])
        struct.pack_into('<H', self.blob, 32+56+6, 0x1400)
        struct.pack_into('<HH', self.blob, 32+20, 0, 7)
        self.blob[28] = 1
        result = self.read()
        self.assertFalse(result['complete'])
        self.assertIsNone(result['points'][0]['agrees_with_cm'])
        self.assertEqual(result['points'][0]['reason'], 7)

    def test_mask_is_not_a_protection_enable(self):
        import ccm_selector as s
        for raw in range(0x10000):
            self.assertEqual(s.selected(raw & s.MASK),
                             {0: 'AES', 5: 'SM4'}.get((raw >> 10) & 15, 'UNKNOWN'))
        for value in (0x2800, 0x3c00):
            self.assertEqual(s.selected(value), 'UNKNOWN')
        for value in (True, None, 0xf00, -1, 0x10000):
            with self.assertRaises(ValueError):
                s.selected(value)

    def test_both_code_paths_and_no_live_verdict(self):
        import ccm_selector as s
        if not (ARTIFACTS/s.BOOT/'session.log').exists():
            self.skipTest('private boot evidence absent')
        data = s.audit(ARTIFACTS, SDK)
        self.assertEqual([data[x]['stride'] for x in 'gt'], [228, 196])
        for x in 'gt':
            self.assertEqual([(r['row'], r['control'], r['algorithm']) for r in data[x]['rows']],
                             [(0, 0x1400, 'SM4'), (1, 0, 'AES')])
        self.assertIsNone(data['active_algorithm'])
        self.assertIsNone(data['independent_mic'])
        log = (ARTIFACTS/s.BOOT/'session.log').read_text()
        for edit in ('cleanup=running', 'bytes=05660326', 'SELECT_ROM_OK'):
            with self.assertRaises(ValueError):
                read_code_windows(log.replace(edit, 'changed', 1), 'SELECT', s.SELECT)


class QueuePhase(unittest.TestCase):
    def test_auth_needs_an_independent_seal_and_the_same_reviewed_edge(self):
        import observe_309 as t
        self.checked_protected_edge(t.member_auth_plan, t.MEMBER_AUTH_TRIAL, 'MEMBER_AUTH_SEAL')

    def test_ccm_dual_stop_requires_positive_clean_endpoint_exit(self):
        from iob_control_evidence import _cdc_no_fault
        end = b'[AUDIOPCM] END node=2 fault=0 irq=0\r\n'
        first = b'[AUDIOPCM] FIRST_FAILURE version=1 parent=7 result=0 irq=0\r\n'
        source = b'[AUDIOPCM] SOURCE_RUN version=1 parent=7 irq=0\r\n'
        raw = end + first + source
        _cdc_no_fault(raw, 7)
        for rejected in (first+source, end+source, end+first, raw+source, raw+first, raw+end,
                         raw.replace(b'parent=7',b'parent=8',1),raw.replace(b'result=0',b'result=-8'),
                         raw.replace(b'fault=0',b'fault=-8'), raw+b'[AUDIOPCM] CORE_FAULT_RX',
                         raw+b'[AUDIOPCM] CORE_FAULT ', raw+b'[AUDIOPCM] FAULT_SOURCE_RUN '):
            with self.assertRaisesRegex(ValueError, 'normal endpoint'):
                _cdc_no_fault(rejected, 7)

    def test_ccm_dual_rejects_unsealed_or_crossed_review(self):
        import observe_309 as t
        self.checked_protected_edge(t.ccm_dual_plan, t.CCM_DUAL_TRIAL, 'CCM_DUAL_SEAL')

    def checked_protected_edge(self, generate, trial, seal_key):
        import tempfile
        from pathlib import Path
        import iob_control_evidence as phase
        import media_evidence as media
        import observe_309 as t
        from rx_edge import replay_window
        from test_rx_edge import insert, sample
        with tempfile.TemporaryDirectory() as tmp, patch.object(phase, 'ARTIFACTS', Path(tmp)):
            root = Path(tmp)/trial
            with patch.object(media, seal_key, None), patch.object(phase, 'media_review') as review:
                with self.assertRaises(ValueError):
                    phase.iv_window(root)
                review.assert_not_called()
            raw = insert(*sample())
            plan, seal = generate(), 'e'*64
            edge = replay_window(raw,plan)['rx_edge']
            report = dict(window=root.name, manifest=seal, rx_edge=edge)
            with patch.object(media, seal_key, seal), patch('tx_retire_relation.read_window') as read:
                for changed in (dict(window=t.MEMBER_QUEUE_TRIAL), dict(manifest=media.MEMBER_QUEUE_SEAL)):
                    with self.assertRaises(ValueError):
                        phase._protected_track(root, report | changed)
                read.assert_not_called()
                read.return_value = raw, plan, None, None, lambda key: raw
                self.assertEqual(phase._protected_track(root, report)[2]['rx_edge'], edge)
                read.assert_called_once_with(root.name, {}, seal=seal)
                with self.assertRaises(ValueError):
                    phase._protected_track(root, report | dict(rx_edge=dict(edge,cookie=0)))
                read.return_value = raw, t.member_queue_plan(), None, None, lambda key: raw
                with self.assertRaises(ValueError):
                    phase._protected_track(root, report)

    def test_no_unsealed_or_crossed_queue(self):
        from iob_control_evidence import _protected_track
        import media_evidence as media
        from observe_309 import MEMBER_QUEUE_TRIAL
        root = ARTIFACTS/MEMBER_QUEUE_TRIAL
        seal = 'e'*64
        with patch('tx_retire_relation.read_window') as read:
            for declared, folder, name, tag in (
                    (None,root,root.name,None), ('a'*63,root,root.name,'a'*63),
                    (media.MEMBER_HISTORY_SEAL,root,root.name,media.MEMBER_HISTORY_SEAL),
                    (seal,root.parent/'other'/root.name,root.name,seal),
                    (seal,root,'different',seal), (seal,root,root.name,'d'*64)):
                with patch.object(media,'MEMBER_QUEUE_SEAL',declared), self.assertRaises(ValueError):
                    _protected_track(folder,dict(window=name,manifest=tag))
            read.assert_not_called()

    def test_queue_reuses_checked_edge_and_plan(self):
        from iob_control_evidence import _protected_track
        import observe_309 as t
        from rx_edge import replay_window
        from test_rx_edge import insert, sample
        root = ARTIFACTS/t.MEMBER_QUEUE_TRIAL
        raw = insert(*sample())
        plan = t.member_queue_plan()
        seal = 'e'*64
        edge = replay_window(raw,plan)['rx_edge']
        review = dict(window=root.name,manifest=seal,rx_edge=edge)
        def run(p=plan,data=raw,prefix=b'boot',record=review):
            reply = (data,p,None,None,lambda k: prefix+data)
            with patch('media_evidence.MEMBER_QUEUE_SEAL',seal), patch(
                    'tx_retire_relation.read_window',return_value=reply) as read:
                result = _protected_track(root,record)
                read.assert_called_once_with(root.name,{},seal=seal)
                return result
        full,active,mapped = run()
        self.assertEqual((full,active,mapped['rx_edge']),(b'boot'+raw,raw,edge))
        for kwargs in (dict(p=t.member_history_plan()), dict(prefix=b'RX_EDGE'),
                       dict(record=dict(review,rx_edge=dict(edge,cookie=7))),
                       dict(data=raw.replace(b'RX_EDGE_ROW',b'RX_EDGE_X',1))):
            with self.assertRaises(ValueError):
                run(**kwargs)


class SourceClockAccounting(unittest.TestCase):
    def test_ticks_belong_to_samples_not_deadlines_or_differences(self):
        hz=33563
        floor=lambda n:n*1000000//hz
        origin=floor(251195)+400000
        raw=dict(generation=1,generated=94,source_begin=origin,source_end=floor(294217),
                 first_generated=floor(264710),last_generated=floor(294036))
        raw.update(generation_span_us=raw['last_generated']-raw['first_generated'],
                   source_elapsed_us=raw['source_end']-origin)
        clock=dict(generation=1,consistent=True,hz=hz)
        result=source_ticks(raw,clock)
        self.assertEqual(result['generated_ticks'],294036-264710)
        self.assertEqual(result['reported_generation_span_us'],raw['generation_span_us'])
        self.assertIsNone(result['physical_span_us'])
        self.assertNotEqual(origin,floor((origin*hz+999999)//1000000))
        for key in ('first_generated','last_generated','source_end','generation_span_us',
                    'source_elapsed_us','generation'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                source_ticks(dict(raw,**{key:raw[key]+1}),clock)
        with self.assertRaises(ValueError):
            source_ticks(raw,{**clock,'consistent':False})


    def test_nominal_segments_never_bridge_a_missing_group(self):
        track=dict(first=0,codes='120312',
                   legend={'1':dict(kind='clean_zero'),'2':dict(kind='clean_nonzero'),
                           '0':dict(kind='error',signature=0x8001,raw11=0),
                           '3':dict(kind='error',signature=0x8010,raw11=324)})
        counters=dict(points=[dict(bound=True,event=n,delta={'clean':2},scheduled_ticks=160,
                                   event_advance=2) for n in (0,2,4,6)])
        seg=member_segments(track,counters)
        self.assertEqual(seg[0]['t'],{'clean_zero':1,'clean_nonzero':1})
        self.assertEqual(seg[1]['t'],{'error_8001_length_0':1,'error_8010_length_324':1})
        for key,value in (('delta',None),('bound',False),('scheduled_ticks',80),('event_advance',1)):
            absent=copy.deepcopy(counters)
            absent['points'][2][key]=value
            self.assertIsNone(member_segments(track,absent)[1]['t'])
        self.assertIsNone(member_segments({**track,'codes':'12031'},counters)[2]['t'])
        with self.assertRaises(ValueError):
            member_segments({**track,'first':1},counters)

    @unittest.skipUnless((ARTIFACTS/'hi3372-member-clock-window-20261214'/'SHA256SUMS').is_file(),
                         'requires sealed FangGe member clock attempt')
    def test_selected_scale_consistent_without_media_acceptance(self):
        r=member_clock_comparison()
        a,b=r['original'],r['candidate']
        self.assertFalse(a['cadence']['nominal_consistent'])
        self.assertTrue(b['cadence']['nominal_consistent'])
        self.assertEqual((b['source_clock']['hz'],b['source_clock']['generated_ticks']),(33567,29212))
        self.assertEqual([p['event'] for p in b['g_native']['points']],[10,30,50,81])
        self.assertEqual([row['g']['clean_nonempty'] for row in b['segments']],[0,0,0])
        self.assertEqual([row['g']['rejected'] for row in b['segments']],[17,20,31])
        self.assertEqual(b['segments'][-1]['t']['error_8010_length_324'],28)
        self.assertEqual(b['t_native']['signature_8010_nonzero_length_field'],68)
        self.assertEqual((b['g_media']['callbacks'],b['t_media']['received']),(0,0))
        self.assertFalse(b['normal_release'] or r['full_acceptance'])
        self.assertIsNone(b['g_native']['nonempty_total'])


class RejectionEvidence(unittest.TestCase):
    def test_member_clock_bounds_include_phase_tick_and_event_wrap(self):
        def point(event,t):
            return dict(begin_us=t,end_us=t,valid=True,event=event)
        a=point(0xfffffffe,10000)
        b=point(1,50001)
        delta=cadence_intervals([a,b],1000000,10000)
        self.assertTrue(delta['nominal_consistent'])
        self.assertEqual(delta['pairs'][0]['groups'],3)
        self.assertEqual(delta['pairs'][0]['ticks_min'],40000)
        late=cadence_intervals([a,point(1,50002)],1000000,10000)
        self.assertFalse(late['nominal_consistent'])
        self.assertEqual(late['pairs'][0]['excess_min_us'],1)
        early=cadence_intervals([a,point(1,29998)],1000000,10000)
        self.assertEqual(early['pairs'][0]['shortfall_min_us'],1)
        for other in (point(0xfffffffd,50000),point(0xffffffff,50000),point(1,10001),
                      point(1,9000),dict(point(1,40000),valid=False)):
            with self.assertRaises(ValueError):
                cadence_intervals([a,other],32000,10000)

    @unittest.skipUnless((ARTIFACTS/'hi3372-iv-last-window-20261214'/'SHA256SUMS').is_file(),
                         'local member windows and SDK')
    def test_three_clock_windows_do_not_calibrate_from_local_pairs(self):
        result=cadence_review()['windows']
        self.assertEqual([r['pairs'][2]['excess_min_us'] for r in result],[24500,24687.5,25375])
        for r in result:
            self.assertEqual(len(r['pairs']),6)
            self.assertFalse(r['nominal_consistent'])
            self.assertIsNone(r['physical_hz'])
            self.assertIsNone(r['actual_event_times'])
            self.assertGreater(r['necessary_integer_hz'][0],32768)
        self.assertEqual(result[-1]['request']['systick_delta'],5864)
        self.assertEqual(result[-1]['request']['tcxo_delta_us'],174719)
        report=media_review(ARTIFACTS/result[-1]['window'])
        report['media_clock']['request_tcxo_us']=0
        self.assertIsNone(member_cadence(report)['request']['conditional_hz'])
        for block,key,value in (('binding','g_generation',2),('controller','transport_verified',False),
                                ('media_clock','consistent',False),('group_install','complete',False)):
            with self.assertRaises(ValueError):
                member_cadence(dict(report,**{block:{**report[block],key:value}}))
        record=report['controller']['record']
        wire=bytearray.fromhex(record['set_wire'])
        wire[10]=80
        record['set_wire']=record['sent_wire']=wire.hex()
        with self.assertRaises(ValueError):
            member_cadence(report)

    @unittest.skipUnless((ARTIFACTS/'hi3372-iv-last-window-20261214'/'SHA256SUMS').is_file(),
                         'local unicast windows and SDK')
    def test_label_route_requires_matching_producer_member_commands_and_completions(self):
        result = unicast_labels()
        route = result['static']
        self.assertEqual((route['request_type'],route['host_label'],route['other_type_label']),(0,0xa80f,0xa813))
        self.assertEqual(len(route['objects']),5)
        self.assertEqual(len(result['windows']),2)
        for name,row in result['windows'].items():
            observed, binding = row['observed'], row['binding']
            self.assertEqual((observed['label'],observed['create']),('0801a2000100','080001a2000100'))
            self.assertEqual(observed['explicit_configuration_rows'],0)
            self.assertIsNone(observed['other_hci_commands'])
            raw = (ARTIFACTS/name/'observed-3372/native-member-hci.bin').read_bytes()
            for field in ('g_generation','g_connection','external_set','g_handle','label','member_slot'):
                with self.assertRaises(ValueError):
                    outbound_label_record(raw,dict(binding,**{field:binding[field]+1}),0xa80f)
            # Queue body, send body, send return, status and final callback.
            for idx,off in ((0,12),(1,13),(2,0),(3,2),(7,15),(9,13),(12,0)):
                changed = bytearray(raw)
                changed[36+20*idx+off] ^= 1
                with self.assertRaises(ValueError):
                    outbound_label_record(bytes(changed),binding,0xa80f)
            with self.assertRaises(ValueError):
                outbound_label_record(raw,binding,0xa813)

    @unittest.skipUnless((ARTIFACTS/'hi3372-iv-last-window-20261214'/'SHA256SUMS').is_file(),
                         'local sealed IV comparison')
    def test_iv_order_uses_original_failure_and_late_retirement_separately(self):
        report=iv_comparison()
        self.assertFalse(report['full_acceptance'])
        self.assertIsNone(report['mic'])
        for key,expected in [('link_check',(115,43,12,52,8)),('iv_last',(134,42,15,71,6))]:
            result=report[key]
            rx=result['t_native']
            self.assertEqual((rx['events'],rx['clean_empty'],rx['rejected_zero_length_field'],
                              rx['signature_8010_nonzero_length_field'],rx['other_nonzero_length_field']),expected)
            self.assertEqual((rx['clean_nonempty'],rx['queued'],result['t_periodic']['delivered']),(0,0,0))
            self.assertIsNone(result['g_native']['nonempty'])
            self.assertTrue(result['g_host']['valid_snapshot'])
            self.assertEqual(result['g_host']['entries'],0)
            self.assertTrue(result['link']['public_words_match'])
            self.assertIsNone(result['link']['engine_inputs'])
            self.assertFalse(result['normal_release'])
            self.assertTrue(result['t_tx']['public_balanced'])
            self.assertEqual((result['g_after_return']['credit'],result['t_pools']['credits']),(16,2))
        b=report['iv_last']
        self.assertEqual(b['error_fields']['descriptor_size'],dict(count=77,first=48,status=0x80d0))
        self.assertEqual((b['t_stats']['tx_used'],b['t_pools']['tx_used']),(1,0))
        self.assertFalse(b['formal_checks']['t']['pools'])
        self.assertEqual((b['g_at_down']['pending'],b['g_after_return']['pending']),(1,0))

    def test_iv_comparison_separates_empty_rejected_and_nonempty(self):
        track=dict(first=0,codes='1345',legend={
            '1':dict(kind='clean_zero'),'2':dict(kind='clean_nonzero'),
            '3':dict(kind='error',raw11=324,signature=0x8010),
            '4':dict(kind='error',raw11=0,signature=0x8010),
            '5':dict(kind='error',raw11=324,signature=0x8008)})
        native=dict(descriptors=4,valid=1,errors=3,queued=0)
        delivery=dict(valid=1,zero=1)
        result=iv_receive_counts(track,native,delivery)
        self.assertEqual((result['signature_8010_nonzero_length_field'],
                          result['other_nonzero_length_field'],result['rejected_zero_length_field']),(1,1,1))
        self.assertIsNone(result['accepted_nonempty_observed'])
        self.assertIsNone(result['rf_opportunities'])
        for short in (dict(track,first=1), dict(track,codes='134'),dict(track,codes='1347')):
            with self.assertRaises(ValueError):
                iv_receive_counts(short,native,delivery)
        with self.assertRaises(ValueError):
            iv_receive_counts(track,native,dict(delivery,zero=0))
        clean=iv_receive_counts(dict(track,codes='1111'),dict(native,valid=4,errors=0),dict(valid=4,zero=4))
        self.assertFalse(clean['accepted_nonempty_observed'])
        self.assertEqual(clean['signature_8010_nonzero_length_field'],0)
        raw=iv_receive_counts(dict(track,codes='1121'),dict(native,valid=4,errors=0),dict(valid=4,zero=3))
        self.assertIsNone(raw['accepted_nonempty_observed'])
        self.assertEqual((raw['clean_nonempty'],raw['queued']),(1,0))

    def test_protected_content_requires_queried_length_and_owner(self):
        track=dict(first=0,codes='2',legend={'2':dict(kind='clean_nonzero')})
        native=dict(descriptors=1,valid=1,errors=0,queued=0,delivered=0)
        # A protected four-byte descriptor can yield zero bytes at the parser.
        b=dict(valid=1,zero=0,four=1,no_content=1,forwarded=0,unowned=0)
        r=dict(queried=1,returned_zero=1)
        def replay(boundary=b,length=r,queued=0):
            return iv_receive_counts(track,dict(native,queued=queued),boundary,length,detail=True)
        self.assertFalse(replay()['accepted_nonempty_observed'])
        self.assertEqual(replay()['content']['returned_zero'],1)
        self.assertEqual(replay(b,dict(queried=0,returned_zero=0))['content']['unqueried'],1)
        content=dict(queried=1,returned_zero=0)
        unbound=dict(b,four=0,gt4=1,no_content=0,unowned=1)
        self.assertFalse(replay(unbound,content)['accepted_nonempty_observed'])
        offered=dict(unbound,unowned=0,forwarded=1)
        self.assertTrue(replay(offered,content)['accepted_nonempty_observed'])
        self.assertEqual(replay(offered,content)['content']['queued'],0)
        self.assertEqual(replay(offered,content,1)['content']['native_delivered'],0)
        for entry in ((b,None,0),(b,r,1),(b,content,0),(offered,r,0),(unbound,content,1),
                      (b,dict(queried=0,returned_zero=1),0)):
            with self.assertRaises(ValueError):
                replay(*entry)

    @unittest.skipUnless((ARTIFACTS/'hi3372-group-install-window-20261213'/UART).is_file(), 'local UART')
    def test_synthetic_link_receipt_needs_owned_checks_and_same_public_sync(self):
        # Synthetic new row attached in memory only. Not a hardware observation.
        raw=(ARTIFACTS/'hi3372-group-install-window-20261213'/UART).read_bytes()
        row=(b'[AUDIOCTRL] LINK_SETUP_RETIRED version=1 generation=1 epoch=1 acb=0 iob=1 checks=107 '
             b'unreadable=0 changed=0 selected=107 parent=107 child=107 parent_sync=101 child_sync=102 '
             b'parent_ctrl=3840 child_ctrl=3840 p168=0 p154=0 c168=0 c154=0 scope=local-task-only irq=0\r\n')
        def decode(frame, *, parent_input=False):
            g=dict(complete=True,common_relation='same_installed_input',
                   points=[dict(parent_sync=101,child_sync=102)]*4)
            return link_setup_observation(raw+b'\r\n'+frame,dict(t_acb=0),dict(parent=1,child=1,handle=1),102,g,
                                          parent_input=parent_input)
        parsed=decode(row)
        receipt=(b'[AUDIOCTRL] PARENT_IV_RETIRED version=1 generation=1 epoch=1 acb=0 iob=1 '
                 b'installed=1 retired=1 source=parent-sed scope=synthetic-single-member irq=0\r\n')
        variant=decode(row+receipt,parent_input=True)
        self.assertTrue(variant['observed_same_relation'])
        self.assertFalse(variant['observed_different_relation'])
        self.assertIsNone(variant['nonce_separation'])
        self.assertIsNone(variant['mic_result'])
        marker=(b'[AUDIOCTRL] BMIC_INPUT_RETIRED version=1 generation=1 epoch=1 acb=0 iob=1 '
                b'installed=1 checked=1 matched=1 retired=1 irq=0\r\n')
        compatible=decode(row+marker)
        self.assertTrue(compatible['observed_same_relation'])
        self.assertFalse(compatible['observed_different_relation'])
        self.assertIsNone(compatible['engine_inputs'])
        for invalid in (marker+receipt,marker+marker,marker.replace(b'checked=1',b'checked=0'),
                        marker.replace(b'iob=1',b'iob=3'),marker.replace(b'generation=1',b'generation=2'),
                        marker.replace(b'retired=1',b'retired=0')):
            with self.assertRaises(ValueError):
                decode(row+invalid)
        with self.assertRaises(ValueError):
            decode(row+marker,parent_input=True)
        with self.assertRaises(ValueError):
            decode(row+receipt)
        for other in (b'',receipt+receipt,receipt.replace(b'iob=1',b'iob=2'),
                      receipt.replace(b'retired=1',b'retired=0'),receipt.replace(b'epoch=1',b'epoch=2'),
                      receipt.replace(b'parent-sed',b'child')):
            with self.assertRaises(ValueError):
                decode(row+other,parent_input=True)
        self.assertTrue(parsed['observed_different_relation'])
        self.assertEqual(parsed['t_parent_offset'],6)
        for key in ('engine_inputs','mic_result','delivery','air_packet'):
            self.assertIsNone(parsed[key])
        for before,after in ((b'p168=0',b'p168=2'),(b'p154=0',b'p154=2')):
            other=decode(row.replace(before,after))
            self.assertFalse(other['observed_different_relation'])
            self.assertEqual(other['t_parent_offset'],182)
        for before,after in ((b'parent=107',b'parent=106'),(b'changed=0',b'changed=1'),
                             (b'selected=107',b'selected=0'),(b'child_sync=102',b'child_sync=103')):
            self.assertFalse(decode(row.replace(before,after))['t_matches_at_samples'])
        for before,after in ((b'p168=0',b'p168=4'),(b'epoch=1',b'epoch=2'),(b'irq=0',b'irq=1'),
                             (b'child=107',b'child=106'),(b'checks=107',b'checks=106'),
                             (b'acb=0',b'acb=1'),(b'parent=107',b'parent=108'),(row,b''),(row,row+row)):
            with self.subTest(before=before),self.assertRaises(ValueError):
                decode(row.replace(before,after))

    def test_g_length_is_clean_branch_only(self):
        for word,mic,value in ((0,True,0),(4,True,0),(324,False,324),(324,True,320),
                               (0xe144,True,320),(327,True,323),(0xffff,True,8187)):
            with self.subTest(word=word,mic=mic):
                row = rx_length_field(word,clean=True,rx_mic=mic)
                self.assertEqual(row['getter_result'],value)
                self.assertIsNone(row['mic_valid'])
                self.assertFalse(row['underflow'])
                row = rx_length_field(word,clean=False,rx_mic=mic)
                self.assertEqual(row['raw13'],word & 0x1fff)
                self.assertIsNone(row['getter_result'])
                self.assertIsNone(row['effective_payload'])
        for word in (1,2,3):
            row = rx_length_field(word,clean=True,rx_mic=True)
            self.assertTrue(row['underflow'])
            self.assertIsNone(row['effective_payload'])
        for word in (-1,0x10000,True,None):
            with self.assertRaises(ValueError):
                rx_length_field(word,clean=True,rx_mic=False)

    @unittest.skipUnless(SDK.exists() and (ARTIFACTS/RX_LENGTH/'session.log').is_file(),
                         'local signed image and idle length code recording unavailable')
    def test_idle_g_rx_length_getter_and_conditional_call(self):
        data = (ARTIFACTS/RX_LENGTH/'session.log').read_text()
        r = rx_length_program(data)
        self.assertEqual(r['rxpd'],dict(em=0x59810000,pool_offset_word=0x95c,stride=72,status_offset=2,
                                        length_offset=26,length_mask=8191))
        self.assertEqual(r['clean']['call'],0x3d22c)
        self.assertEqual(r['error']['before_append'],0x3d1b0)
        self.assertIsNone(r['error']['actual_length'])
        self.assertFalse(r['error']['length_evaluated'])
        for old,new in [('ae2d2be4055a','ae2d2be4054a'),('711420','001420'),
                        ('cleanup=running','cleanup=failed'),('RXLENGTH_ROM_OK','RXLENGTH_ROM_FAIL')]:
            self.assertIn(old,data)
            with self.subTest(old=old), self.assertRaises(ValueError):
                rx_length_program(data.replace(old,new))

    def test_raw_length_is_not_a_payload(self):
        track = dict(first=0, codes='abcde', legend={
            'a': dict(kind='clean_zero'),
            **{k:dict(kind='error', raw11=n, signature=0x8010)
               for k,n in zip('bcde',[0,1137,324,327])}})
        sample = dict(event=3, sources=['RXPD_ERROR'], status=0x80d0, raw11=324)
        report = error_length_boundaries(track,[sample],327,324)
        for key,index in [('zero',1),('above_quota',2),('descriptor_size',3),('other',4)]:
            self.assertEqual(report[key]['first'],index)
            self.assertEqual(report[key]['count'],1)
        self.assertIsNone(report['above_quota']['status'])
        self.assertIsNone(report['actual_pdu_length'])
        for diff in (dict(event=2),dict(status=0x80c8),dict(raw11=323)):
            with self.subTest(diff=diff), self.assertRaises(ValueError):
                error_length_boundaries(track,[dict(sample,**diff)],327,324)
        with self.assertRaises(ValueError):
            error_length_boundaries(track,[sample,sample],327,324)
        track['legend']['c']['raw11']=2048
        with self.assertRaises(ValueError):
            error_length_boundaries(track,[sample],327,324)

    @unittest.skipUnless((ARTIFACTS/live_map.INSTALL_CHECK_TRIAL/UART).is_file(), 'local setup observation')
    def test_setup_samples_are_local_bounded_and_owned(self):
        raw = (ARTIFACTS/live_map.INSTALL_CHECK_TRIAL/UART).read_bytes()
        row = next(line for line in raw.splitlines() if b'CHILD_SETUP_RETIRED ' in line)
        for old,new in [(b'epoch=1',b'epoch=2'),(b'samples=106',b'samples=107'),
                        (b'samples=106',b'samples=0'),(b'mismatch=0',b'mismatch=-1'),
                        (b'mismatch=0',b'mismatch=1'),(b'saturated=0',b'saturated=1'),
                        (b'irq=0',b'irq=1'),(b'version=1',b'version=2'),
                        (b'first_us=8302631',b'first_us=9450000')]:
            self.assertIn(old,row)
            with self.subTest(old=old,new=new), self.assertRaises(ValueError):
                child_setup_observation(raw.replace(row,row.replace(old,new)))
        with self.assertRaises(ValueError):
            child_setup_observation(raw + b'\n' + row + b'\n')
        late = raw.replace(row,row.replace(b'first_us=8302631',b'first_us=8502631'))
        self.assertEqual(child_setup_observation(late)['state'],'incomplete')
        changed = raw.replace(row,row.replace(b'mismatch=0',b'mismatch=1'))
        changed = changed.replace(b'final_origin=1 ',b'final_origin=40 ')
        self.assertEqual(child_setup_observation(changed)['state'],'changed_after_setup')

    @unittest.skipUnless(SDK.exists() and (ARTIFACTS/live_map.INSTALL_CHECK_TRIAL/'SHA256SUMS').exists(),
                         'local INSTALL_CHECK recording unavailable')
    def test_install_check_orders_both_faults_and_keeps_failure(self):
        o = review_history(installation=True)['observation']
        self.assertEqual(o['manifest'],SETUP_MANIFEST)
        s = o['setup']
        self.assertEqual(s['state'],'matched_at_samples')
        self.assertEqual((s['record']['samples'],s['record']['mismatch']),(106,0))
        self.assertEqual((s['first_tx']['event'],s['first_tx']['pre_us'],s['first_tx']['post_us']),
                         (13,148387,967000))
        for key in ['continuous_match','engine_inputs','mic_valid','delivery']:
            self.assertIsNone(s[key])
        order = o['t_failure_order']
        self.assertEqual((order['endpoint_minus_last_task_us'],order['live_minus_endpoint_us']),(16374,225951))
        self.assertEqual(o['length_fields']['above_quota'],dict(first=4,count=1,status=0xa080))
        self.assertEqual(o['length_fields']['descriptor_size'],dict(first=49,count=74,status=0x80d0))
        self.assertNotIn('load precedes',o['endpoints']['scope'])
        self.assertEqual(o['g_expired'],1)
        self.assertEqual([r['h'] for r in o['observed']],[0,0])
        self.assertEqual([r['committed'] for r in o['history']['g']],[4,9])
        self.assertEqual(o['endpoints']['g']['callbacks'],0)
        self.assertEqual(o['endpoints']['t']['received'],0)
        self.assertEqual(o['endpoints']['t']['parked_credits'],2)
        self.assertIsNone(o['packet_binding'])
        self.assertIsNone(o['mic_valid'])
        self.assertFalse(o['dispatch']['normal_paths_retired'])

    @unittest.skipUnless(SDK.exists() and (ARTIFACTS/RX_CLASS/'session.log').exists(),
                         'local G RX ROM recording unavailable')
    def test_rom_status_is_conditional_and_acb_only(self):
        log = (ARTIFACTS/RX_CLASS/'session.log').read_text()
        result = rx_class_program(log)
        self.assertEqual(sum(item['size'] for item in result['rom']),608)
        self.assertEqual(result['shared'],dict(pool_offset_word=0x95c,status_offset=2,
                                               branch_mask=0x3b3f,free=0x31e8))
        self.assertEqual(result['acb']['conditional_reason'],27)
        self.assertTrue(result['acb']['requires_rx_mic'])
        self.assertIsNone(result['acb']['actual_termination'])
        self.assertEqual(result['iob']['history_mask'],0x3b7f)
        for key in ('dedicated_reason','frame_length','integrity_result'):
            self.assertIsNone(result['iob'][key])
        for old,new in (('ae21abe54542','ae21abe55542'), ('2304941a','2304941b'), ('6d47','6947'),
                        ('cleanup=running','cleanup=failed'),('RXCLASS_ROM_OK','RXCLASS_ROM_FAIL')):
            self.assertIn(old,log)
            with self.subTest(old=old), self.assertRaises(ValueError):
                rx_class_program(log.replace(old,new))

    def test_unknown_elf_is_not_a_bit_definition(self):
        with self.assertRaisesRegex(ValueError, 'follower ELF'):
            rejection_paths(b'')

    @unittest.skipUnless(all((ARTIFACTS/n/UART).exists() for n in LEAD_MANIFEST), 'local follower UART')
    def test_separate_owners_and_bad_counts(self):
        data = (ARTIFACTS/next(iter(LEAD_MANIFEST))/UART).read_bytes()
        with self.assertRaisesRegex(ValueError, 'identity'):
            rejection_endpoint(data, 0)
        # Exercise distinct installation and parent numbers. Both installation
        # owners agree, while observed_generation and RX_STATUS stay parental.
        split = data.replace(b'SERVICE_CHANNEL_READY generation=1 epoch=1',
                             b'SERVICE_CHANNEL_READY generation=1 epoch=9')
        with self.assertRaisesRegex(ValueError, 'identity'):
            rejection_endpoint(split, 1)
        split = split.replace(b'CHILD_CRYPTO_RETIRED result=0 generation=1 epoch=1',
                              b'CHILD_CRYPTO_RETIRED result=0 generation=1 epoch=9')
        row = rejection_endpoint(split, 1)
        self.assertEqual((row['parent'], row['epoch']), (1,9))
        for old,new in [(b'raw88=61',b'raw88=60'), (b'first_event=2 ',b'first_event=1 '),
                        (b'RX_STATUS_BIN i=1 ',b'OMITTED i=1 '), (b'bit0=14 ',b'bit0=13 '),
                        (b'RX_STATUS version=1 result=0 handle=1',b'RX_STATUS version=1 result=0 handle=7'),
                        (b'TX_STARTUP slot=0 parent=1',b'TX_STARTUP slot=0 parent=2'),
                        (b'status=32897 local=69254',b'status=32900 local=69254'),
                        (b'status=32897 local=69254',b'status=32961 local=69254'),
                        (b'wire=13 event=13',b'wire=13 event=12')]:
            with self.subTest(old=old):
                self.assertIn(old, data)
                with self.assertRaises(ValueError):
                    rejection_endpoint(data.replace(old,new,1), 1)
        with self.assertRaises(ValueError):
            rejection_endpoint(data+data, 1)

    @unittest.skipUnless(SDK.is_dir() and (ARTIFACTS/FOLLOWER_ELF).exists() and
                         (ARTIFACTS/CAPTURE/'session.log').exists() and
                         all((ARTIFACTS/n/'SHA256SUMS').exists() for n in LEAD_MANIFEST) and
                         all((ARTIFACTS/f'security-{n}-hardware-20261115-r1/index.json').exists()
                             for n in CONTROL_INDEXES), 'local SDK, RX_LEAD and six archived controls')
    def test_role_controls_preserve_all_failures(self):
        report = rejection_review()
        self.assertIsNone(report['paths']['iob_bit4_dedicated_reason'])
        self.assertIsNone(report['same_packet'])
        self.assertIsNone(report['mic_valid'])
        self.assertFalse(report['full_acceptance'])
        self.assertEqual(len(report['controls']), 6)
        for c in report['controls']:
            self.assertIs(c['original_pass'], False)
            g,t = c['endpoints']['G'], c['endpoints']['T']
            self.assertEqual(g['wire_sha256'], t['wire_sha256'])
            self.assertNotEqual(g['provenance']['serial'], t['provenance']['serial'])
            if c['target'] == 'G':
                first = t['first_programmed_events'][0]
                self.assertEqual(g['first_programmed_events'][0], first+3)
                self.assertEqual([r['event'] for r in g['first_errors']], list(range(first,first+4)))
                self.assertEqual([r['raw'] for r in g['first_errors']], [0x8090]*3 + [0x8081])
            if c['target'] == 'T':
                self.assertEqual(g['first_programmed_events'][0], t['first_programmed_events'][0])
                self.assertNotIn('0x8010', g['signatures'])
            if c['target']:
                self.assertEqual([r['raw'] for r in t['first_errors']], [0x80d0]*4)
                self.assertEqual(t['first_errors'][0]['event'], g['first_programmed_events'][0])
        totals = report['totals']
        self.assertEqual(totals['fault']['G']['signatures'], {'0x8001':400,'0x8010':6})
        self.assertEqual(totals['fault']['T']['signatures'], {'0x8001':5,'0x8010':393})
        for role,n in zip('GT',(2,1)):
            self.assertEqual(totals['hci-peer'][role]['signatures'], {'0x8001':n})
        lead = report['rx_lead']['follower']
        self.assertEqual((lead['clean'],lead['queries_returning_zero'],lead['other']), (43,43,78))
        self.assertEqual([(b['first_event'],b['first_raw'],b['raw11'],b['count']) for b in lead['rxpd_bins']],
                         [(2,0x8081,0,14),(48,0x80d0,324,73),(49,0x80c8,324,5)])


class ControlWords(unittest.TestCase):
    @unittest.skipUnless((ARTIFACTS/'hi3372-icb-lifecycle-20261213/sdk/application.elf').exists() and
                         all((ARTIFACTS/n/'SHA256SUMS').exists() for n in DISPATCH_MANIFESTS),
                         'local TX_DISPATCH build and receipt')
    def test_dispatch_local_expiry_keeps_failure_and_old_tail_pin(self):
        elf = ARTIFACTS/'hi3372-icb-lifecycle-20261213/sdk/application.elf'
        trial = ARTIFACTS/next(n for n in DISPATCH_MANIFESTS if n not in LEAD_MANIFEST)
        v = media_review(trial,source_slots_elf=elf)
        self.assertEqual(v['source_slots']['expired_after_generation'],[94])
        self.assertEqual(v['source_slots']['deadline_delta_us'],8563)
        self.assertFalse(v['source_slots']['last_reached_submit'])
        self.assertFalse(v['fangge_checks']['source'] or v['fangge_checks']['member_credit'])
        with self.assertRaisesRegex(ValueError,'source tail'):
            media_review(trial,source_tail_elf=elf)
        with self.assertRaisesRegex(ValueError,'source slots'):
            media_review(trial,source_slots_elf=trial/'plan.json')

    def test_counter_after_the_last_bracket_is_not_a_member_event(self):
        reads = [dict(event=21,tx=24,rx=26),dict(event=25,tx=27,rx=27)]
        ap = dict(reads=reads,rx_brackets=[dict(events=[22,23,23]),dict(events=[27,27,27])])
        first,last = base_order(ap)
        self.assertEqual(first['inside_nominal_range'],dict(tx=True,rx=False))
        self.assertEqual(last['inside_nominal_range'],dict(tx=None,rx=None))
        self.assertIsNone(first['engine_match'])
        self.assertIsNone(last['engine_match'])
        reads[1]['event'] = 22
        with self.assertRaisesRegex(ValueError,'order'):
            base_order(ap)

    def test_history_brackets_do_not_extend_to_the_next_event_or_assign_a_packet(self):
        samples = [dict(events=[21,22,23], cursor=[3,3], committed_prefix=[16,80],
                        branch_masks=[16,16], outcome='masked_prefix'),
                   dict(events=[27,29,29], cursor=[0,0], committed_prefix=[], branch_masks=[],
                        outcome='unproven', reason='no prefix')]
        ap = dict(reads=[dict(event=19,tx=22,rx=24),dict(event=25,tx=30,rx=30)],
                  rx_brackets=[dict(events=[21]*3), dict(events=[27]*3)],error_history=samples)
        a,b = base_order(ap)
        self.assertEqual((a['event_before'],a['inside_nominal_range']), (23,dict(tx=False,rx=True)))
        self.assertEqual((b['event_before'],b['event_after']),(29,None))
        track = dict(codes='123',legend={'1':dict(kind='clean_zero'),
                     '2':dict(kind='error',signature=0x8010,raw11=324),
                     '3':dict(kind='error',signature=0x8010,raw11=0)})
        ledger = dict(ws63=dict(RX_STATUS_BIN=[dict(signature=0x8010,count=2)]))
        report = member_history(ap,track,ledger)
        self.assertEqual(report['g'][0]['masks'],{'0x0010':1,'0x0050':1})
        self.assertEqual(report['g'][0]['predicates'],{'0x0010':2})
        self.assertEqual(report['g'][1]['outcome'],'unproven')
        self.assertIsNone(report['g_unique_total'])
        self.assertEqual([r['raw11'] for r in report['t']],[0,324])
        ledger['ws63']['RX_STATUS_BIN'][0]['count'] = 1
        with self.assertRaisesRegex(ValueError,'ledger differs'):
            member_history(ap,track,ledger)
        samples[0]['events'][-1] = 26
        with self.assertRaisesRegex(ValueError,'event order'):
            base_order(ap)

    @unittest.skipUnless(SDK.exists() and (ARTIFACTS/live_map.RX_HISTORY_TRIAL/'SHA256SUMS').exists(),
                         'local RX_HISTORY recording unavailable')
    def test_history_window_keeps_zero_delivery_and_fault_accounting(self):
        r = review_history()['observation']
        self.assertFalse(r['atomic'])
        self.assertIsNone(r['packet_binding'])
        self.assertIsNone(r['mic_valid'])
        self.assertEqual([s['masks'] for s in r['history']['g']],[{'0x0010':7},{'0x0010':12}])
        self.assertEqual([(s['raw11'],s['count']) for s in r['history']['t']],[(0,18),(324,4),(324,71)])
        self.assertEqual(r['endpoints']['g']['callbacks'],0)
        self.assertEqual(r['endpoints']['t']['received'],0)
        self.assertTrue(r['dispatch']['group_removed_after_loss'])
        self.assertFalse(r['dispatch']['live_ledger_balanced'] or r['dispatch']['normal_paths_retired'])

    @unittest.skipUnless(SDK.exists() and (ARTIFACTS/CAPTURE/'session.log').exists() and
                         all((ARTIFACTS/n/'SHA256SUMS').exists() for n in DISPATCH_MANIFESTS),
                         'local RX_LEAD and TX_DISPATCH windows')
    def test_dispatch_psns_are_distinct_from_late_credits(self):
        old,new = review(dispatch=True)['observations']
        self.assertEqual(old['endpoints']['g']['a4_missing'],[95])
        self.assertNotIn('dispatch',old)
        self.assertEqual((new['start']['t_first_nonzero_error'],new['start']['first_raw']),(54,0x80d0))
        self.assertEqual(new['base_order'][0]['tx'],24)
        d = new['dispatch']
        self.assertTrue(d['same_psns_through_a4'] and d['group_removed_after_loss'])
        self.assertFalse(d['normal_paths_retired'] or d['live_ledger_balanced'])
        self.assertEqual([d['raw'],d['applied_live'],d['late']['returned']],[94,93,1])
        self.assertIsNone(d['tx_air_result'])
        original = ARTIFACTS/new['trial']
        media = json.loads((original/'tx-selection.json').read_text())
        native = json.loads((original/'independent.json').read_text())
        for field,key,value in [('controller','fault_remove_receipts',False),('controller','retired',True),
                                ('controller','host_node_removed',False)]:
            different = copy.deepcopy(native)
            different[field][key] = value
            self.assertFalse(dispatch_receipt(media,different)['group_removed_after_loss'])
        media['tx_dispatch']['returned'].pop()
        self.assertFalse(dispatch_receipt(media,native)['same_psns_through_a4'])
        native['group']['host_record']['connection'] += 1
        with self.assertRaisesRegex(ValueError,'unbound dispatch'):
            dispatch_receipt(media,native)

    @unittest.skipUnless(SDK.is_dir() and (ARTIFACTS/CAPTURE/'session.log').exists() and
                         all((ARTIFACTS/n/'SHA256SUMS').exists() for n in LEAD_MANIFEST),
                         'local RX_LEAD receipt and signed SDK')
    def test_rx_lead_first_error_outside_head_and_missing_handoff(self):
        row, = review(lead=True)['observations']
        start = row['start']
        self.assertEqual(start['t_load_events'], [13,14,15,16])
        self.assertTrue(start['all_heads_selected'])
        self.assertEqual((start['t_first_nonzero_error'], start['first_raw'],
                          start['first_base_read']['stable_raw']), (48,0x80d0,48))
        self.assertEqual(start['first_load_length'], 0)
        self.assertEqual(start['g_last_clean_if_continuous'], dict(event=11, phase_ticks=12))
        self.assertFalse(start['same_last_clean_ordinal_if_continuous'])
        self.assertIsNone(row['packet_binding'])
        self.assertIsNone(row['mic_valid'])
        g = row['endpoints']['g']
        self.assertEqual((g['accepted'],g['a4_ok'],g['a4_missing'],g['event9_packets']), (96,95,[95],95))
        self.assertFalse(g['credit_live'] or g['retired'] or g['group_list_empty'])
        self.assertEqual(row['endpoints']['t']['unconfirmed'],98)
        self.assertEqual(row['t_failure_order']['live_minus_stop_us'],202951)
        uart = (ARTIFACTS/row['trial']/'observe/23121309.uart.bin').read_bytes()
        with self.assertRaises(ValueError):
            failure_order(uart, row['t'] | dict(child=9))
        with self.assertRaises(ValueError):
            failure_order(uart+uart, row['t'])
        recorded = json.loads((ARTIFACTS/row['trial']/'tx-selection.json').read_bytes())
        for key, attr, value in [('rx_lead','observed',recorded['fangge']['first_generated']+1),
                                 ('tx_selection','epoch',2), ('tx_handoff','sdk_missing',[]),
                                 ('credit_tail','consistent',False), ('fault_owners','same_member',False)]:
            bad = copy.deepcopy(recorded)
            bad[key][attr] = value
            with self.subTest(attr=attr), self.assertRaises(ValueError):
                lead_report(bad, row['g'], row['t'], start)

    def test_getter(self):
        self.assertEqual(getter_bit(bytes.fromhex('4831135535488280')), 11)
        self.assertEqual(getter_bit(bytes.fromhex('4831135525488280')), 10)
        for code in ('0831135535488280', '4831135585488280', '4831135535480080'):
            with self.assertRaises(ValueError):
                getter_bit(bytes.fromhex(code))

    @staticmethod
    def example(ctrl):
        owner = dict(env='0x12000', group='0x13000', event=7)
        member = dict(event=7, event_end=9, reference=53, reference_end=53, h=0)
        timing = dict(sed180_low9=13, sed26=26, sed100=26, sync_word=0x12345678)
        words = [3, 0x3778, 0x12000, 0x13000, 65536, 2, 2048, 0x12000] + [0]*40
        words[40:] = words[:8]
        words[8:10] = [7, 53]
        words[22:29] = [13, 26 << 16, 26, 0x56780000 | ctrl, 0xcafe1234, 53, 9]
        return words, owner, member, timing

    def test_no_assumed_mic(self):
        for ctrl, tx, rx in ((0x2342, False, False), (0x2b42, True, False),
                             (0x2742, False, True), (0x2f42, True, True)):
            row = unpack_control(*self.example(ctrl))
            self.assertEqual((row['tx_mic_enabled'], row['rx_mic_enabled']), (tx, rx))
            self.assertEqual(row['crc_low16'], 0xcafe)
            self.assertEqual(row['event_bracket'], [7, 9])

    def test_distinguish_member_lanes_and_sed_role(self):
        words, _, _, timing = self.example(0x2f42)
        timing.update(member48=13, group36=26, group38=27)
        words[20:23] = [0x1234000d, 27 << 16 | 26, 0xdead040d]
        for tx, rx in ((0, 0), (1, 0), (0, 2), (3, 3), (255, 1)):
            words[14] = 0xde0000ad | tx << 8 | rx << 16
            r = route_fields(words, 175, timing)
            self.assertEqual((r['member_tx421'], r['member_rx422']), (tx, rx))
            self.assertEqual(r['both_dli'], tx == rx == 0)
            self.assertEqual((r['route_line'], r['sed_line']), (234, 266))
            self.assertEqual((r['sed180'], r['role_bit10'], r['offset_ticks']), (1037, 1, 13))
        words[22] = 13
        self.assertEqual(route_fields(words, 175, timing)['role_bit10'], 0)
        for k in ('member48', 'group36', 'group38'):
            with self.subTest(k=k), self.assertRaises(ValueError):
                route_fields(words, 175, dict(timing, **{k: timing[k] ^ 1}))

    def test_truncation_wrong_owner_or_offset(self):
        words, *fields = self.example(0x2f42)
        with self.assertRaises(ValueError):
            unpack_control(words[:-1], *fields)
        for index in (1, 2, 8, 9, 22, 24, 26, 27, 28, 42, 47):
            changed = words.copy()
            changed[index] ^= 1
            with self.subTest(index=index), self.assertRaises(ValueError):
                unpack_control(changed, *fields)
        words[25], words[26] = words[26], words[25]
        with self.assertRaises(ValueError):
            unpack_control(words, *fields)

    def test_group_position_only_inside_session(self):
        self.assertEqual(schedule_position(48840, 49572, 80, 135), dict(event=9, phase_ticks=12))
        self.assertEqual(schedule_position((1 << 30)-10, 71, 80, 2), dict(event=1, phase_ticks=1))
        for values in ((10, 9, 80, 100), (10, 90, 80, 1), (10, 10, 80, 0),
                       (0, 1 << 30, 10, 1), (1 << 30, 0, 10, 1), (0, 1, 0, 1),
                       (0, 1, 1, 1 << 29)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                schedule_position(*values)

    def test_short_fields_preserve_brackets_and_raw_checks(self):
        words, owner, member, timing = self.example(0x2f42)
        owner.update(parent_raw='00'*10, child_raw='00'*10, tx=(1<<38)+9, rx=(1<<17)+12)
        member.update(nonempty=0, bit0=0, bit5=0, other=0, clean=1, last_length=0, route=0)
        timing.update(schedule124=640, last_clean136=12)
        words[12], words[18], words[19] = 1, 640, 12
        bracket = dict(events=[9, 9, 10], control=0x2f42, nonempty=0, bit0=3, clean=1,
                       control_single_counter=True, schedule_single_counter=False,
                       schedule124=720, last_clean136=12, last_length=0)
        words[29:29] = [0x2f42, 3 << 16, 1, 9, 720, 12, 0, 10]
        words[45:48] = [9, (12<<16)|0xff40, (0xfe00<<16)|2]
        self.assertEqual(checked_read(words, owner, member, timing, bracket)['short'], bracket)
        for i in (10, 12, 13, 18, 19, *range(29, 37), 37, 41, 45, 46, 47, 48, 55):
            bad = words.copy()
            bad[i] ^= 1
            with self.subTest(i=i), self.assertRaises(ValueError):
                checked_read(bad, owner, member, timing, bracket)
        with self.assertRaises(ValueError):
            checked_read(words, owner, member, timing)
        values=[10,member['reference'],4<<16,1,0x00500004,0x00080010]+[0]*6
        values+=[0x00500004,4<<16,1,member['reference'],10]+[0]*6+[11]
        words[37:37]=values
        history=live_map.error_history(struct.pack('<24I', *values),member,bracket)
        self.assertEqual(checked_read(words,owner,member,timing,bracket,history)['history']['branch_masks'],[16,16,8])
        for i in range(37,61):
            bad=words.copy()
            bad[i]^=1
            with self.subTest(i=i),self.assertRaises(ValueError):
                checked_read(bad,owner,member,timing,bracket,history)

    @unittest.skipUnless(SDK.is_dir(),'local bmic SDK required')
    def test_signed_history_call_and_masks(self):
        v=history_program()
        self.assertEqual(v['history_mask']^v['branch_mask'],64)
        self.assertEqual(v['member_read'],[232,264])
        self.assertLess(v['count_before_halfword'][0],v['count_before_halfword'][1])

    @unittest.skipUnless(SDK.is_dir() and (ARTIFACTS/CAPTURE/'session.log').exists() and
                         all((ARTIFACTS/n/'SHA256SUMS').exists() for n in START_MANIFESTS),
                         'local signed SDK and three sealed observations')
    def test_start_edges_from_three_independent_installations(self):
        result = review(edges=True)
        self.assertEqual(result['version'], 2)
        x = [o['start'] for o in result['observations']]
        self.assertEqual([r['t_first_nonzero_error'] for r in x], [10, 11, 10])
        self.assertEqual([r['t_first_bit6_in_head'] for r in x], [13, 14, 13])
        self.assertEqual([r['t_first_programmed'] for r in x], [13, 14, 13])
        self.assertEqual([r['g_last_clean_if_continuous']['event'] for r in x], [9, 10, 9])
        self.assertTrue(all(r['same_last_clean_ordinal_if_continuous'] and
                            r['g_last_clean_if_continuous']['phase_ticks'] == 12 and
                            r['rf_match'] is None for r in x))
        self.assertEqual([r['short_schedule_same_counter'] for r in x[-1]['g_rows']], [True, False])
        self.assertEqual([v['live_minus_stop_us'] for v in timing_controls().values()],
                         [195894, 196957, 203093])

    @unittest.skipUnless((ARTIFACTS/CAPTURE/'session.log').exists(), 'local G code record not installed')
    def test_requires_exact_code_and_running_cores(self):
        log = (ARTIFACTS/CAPTURE/'session.log').read_text()
        read_code_windows(log, 'CTRL', WINDOWS)
        for tag in ('40993284', 'OFFSET_TRACE cleanup=running', 'CTRL_MCPU_AFTER', 'CTRL_ROM_OK'):
            with self.assertRaises(ValueError):
                read_code_windows(log.replace(tag, ''), 'CTRL', WINDOWS)

    @unittest.skipUnless((ARTIFACTS/CAPTURE/'session.log').exists() and SDK.is_dir(), 'local SDK and trials')
    def test_local_samples_still_not_packets(self):
        samples = review()['observations']
        self.assertEqual(len(samples), 2)
        for row in samples:
            self.assertTrue(row['both_enabled_all_reads'])
            self.assertTrue(row['errors'])
            self.assertFalse(row['atomic'])
            self.assertIsNone(row['packet_binding'])
            self.assertIsNone(row['mic_valid'])
            self.assertEqual([r['sed4'] for r in row['observed']], [0x2f42, 0x2f42])
            self.assertTrue(all(r['matches_t_crc_low16'] for r in row['observed']))
