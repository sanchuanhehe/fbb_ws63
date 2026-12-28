"""Synthetic local ordering and public ADC alignment only. No device or capture required."""
from copy import deepcopy
import json
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import coupler_ft1_labels as lab
import coupler_ft1_order as order
from test_coupler_ft1_first import fixture


class Labels(unittest.TestCase):
    def test_public_counts_keep_adjacent_slots_and_channel_duplicates(self):
        def row(ch,s,f=2440):
            return dict(channel=ch,start=s,centre_mhz=f,status='crc24',reserved=False,
                        empty=False,length=324,crc24=dict(installed=True),rail_words=ch==1)
        views=[row(2,9),row(1,10),row(1,15),row(2,15),row(1,16,2442),
               dict(row(1,17),status='empty_control',empty=True)]
        with patch.object(order.receipt,'selected_rows') as selection:
            result=order.grid_counts(views)
            selection.assert_not_called()
        self.assertEqual(result['exact_positions'],4)
        self.assertEqual(result['dual_positions'],1)
        self.assertEqual(result['adjacent'],[(9,10,2440)])
        self.assertEqual(result['rx1']['rail_views'],3)
        self.assertEqual(result['rx2']['crc_views'],2)
        self.assertNotIn('observation_ok',result)

    def test_protected_window_only(self):
        p = dict(ws63_deployment=lab.NAME, media_stages_version=5, vendor_rx_label_version=1,
                 vendor_receipt_version=1, vendor_receipt_long_version=1,
                 rf_gate='Single passive dual observation. No comparison command or inferred MIC.')
        lab.check_plan(p)
        for change in (dict(media_stages_version=4),dict(ws63_deployment='other'),
                       dict(rf_selection_sha256=None),dict(vendor_rx_label_version=True)):
            with self.assertRaises(ValueError):
                lab.check_plan(p | change)
        with self.assertRaises(ValueError):
            lab.review(phy=False,edges=True)

    def test_prefix_explains_but_cannot_replace_failed_exit(self):
        ids = [1,1,8,0,162,0]
        raw = struct.pack('<9I10H5I',0x314f3441,1,76,*ids,0,1,2,1,4,5,3,1,1,0,0,7,6,0,16)
        identity = dict(zip(lab.tx_handoff.IDENTITY,ids,strict=True))
        c = dict(identity,member_handle=162,first=dict(flags=7,before_pending=1,before_credit=15,
                 after_pending=0,after_credit=16,applied=1),checks=dict(same_member=True,counts=True,
                 first_event=True,clean=False,deltas=False))
        h = dict(identity,checks=dict(all_returned_ok=True),returned_ok=[0,1],entered_count=2)
        d = dict(identity,hci=[0,1],returned=[0,1],comparable=True,hci_without_return=[])
        pair = dict(tx_handoff=h,tx_dispatch=d,media_completions=c,order_observed=False,
                    first_tx_icb=dict(psn=0),order_error='keep me')
        before = deepcopy(pair)
        result = lab.local_edges(raw,pair)
        self.assertIsNone(result['completion_psn'])
        self.assertFalse(result['strict_first_order'])
        self.assertEqual(result['strict_error'],'keep me')
        self.assertEqual(pair,before)
        with self.assertRaisesRegex(ValueError,'incomplete first two'):
            lab.tx_handoff.decode_first_order(raw,h,d,c)
        for index in (0,12,36,42,48,60,68):
            corrupt = bytearray(raw)
            corrupt[index] ^= 1
            with self.assertRaises(ValueError):
                lab.local_edges(corrupt,pair)
        c['member_handle'] += 1
        with self.assertRaises(ValueError):
            lab.local_edges(raw,pair)

    def test_ticket_gaps_are_not_missing_events(self):
        t = [dict(event=n,index=5,descriptor=dict(kind='clean_zero')) for n in range(7)]
        t[3]['descriptor'] = dict(kind='error',signature=0x8010,raw11=324)
        t[5]['descriptor'] = dict(kind='error',signature=0x8008,raw11=324)
        rows, start = [], []
        for k,e in enumerate((1,3,4,5),1):
            offset = int(e==3)
            r8, r10 = 5+int(e in (3,4))*128, offset*128
            rows.append(dict(ticket=k,event=e,retire_event=e+offset,r8=r8,r10=r10,pd=k,head=k,
                             flags=255,observed=lab.retire.old.raw_bucket(r8,r10)))
            start.append(dict(ticket=k,programmed=e,returned=e+offset,pd=k,head_match=True,length=324))
        counts = dict(submitted=4,returned=4,collected=4,programmed=4,raw00=2,raw88=1,
                      raw08=0,raw80=1,last8=5,last10=0)
        by_event = lab.match_retirements(rows,start,counts,t)
        stats = lab.local_statistics(by_event,t)
        self.assertEqual(stats['skipped_groups'],[2])
        self.assertEqual(stats['conditional_rule_shifts']['0']['delay_and_bucket'],4)
        self.assertEqual(stats['unconfirmed'],4)
        for change in (dict(event=1),dict(flags=251),dict(retire_event=7),dict(pd=9)):
            bad = deepcopy(rows)
            bad[1].update(change)
            with self.assertRaises(ValueError):
                lab.match_retirements(bad,start,counts,t)
        with self.assertRaises(ValueError):
            lab.match_retirements(rows,start,dict(counts,raw88=0),t)

    def test_all_phase_combinations_and_ambiguity(self):
        def packet(e, shift):
            return dict(start=100+e*160000+shift,seed=64+e,centre_mhz=2442,length=324)
        groups = [[packet(n,0),packet(n,1)] for n in range(6)]
        t = [dict(event=n,seed=64+n,g_rf=dict(plan=40),t_rf=42) for n in range(6)]
        stats, fit = lab.continuous(groups,[],t,folded=False)
        self.assertEqual(stats['fits'],{1:64})
        self.assertEqual([v[0][0] for v in fit[1]],list(range(6)))
        for e in t:
            e['t_rf'] = 40
        stats, fit = lab.continuous(groups,[],t,folded=False)
        self.assertEqual(stats['fits'],{2:64})
        self.assertIsNone(fit)
        with self.assertRaises(ValueError):
            list(lab.views_for_model(groups+[groups[0]],[]))
        with self.assertRaises(ValueError):
            list(lab.views_for_model(groups,[groups[0][0]]))

    def test_edge_alias_does_not_supply_direct_fit(self):
        g = [[dict(start=100,seed=79,centre_mhz=2434,length=324)]]
        t = [dict(event=0,seed=79,g_rf=dict(plan=48),t_rf=40)]
        self.assertIsNone(lab.continuous(g,[],t,folded=False)[1])
        self.assertEqual(lab.continuous(g,[],t,folded=True)[1][1][0][0],(0,'G',2450))


class MemberEvents(unittest.TestCase):
    def test_closed_before_any_trial_access(self):
        for invalid in (None, '', lab.SEAL, lab.MEMBER_PLAN, lab.PLAN, 'x'*64):
            with patch.object(lab,'MEMBER_SEAL',invalid), patch.object(lab.receipt,'regular') as opened:
                with self.assertRaisesRegex(ValueError,'MEMBER_EVENTS not sealed'):
                    lab.review(phy=True,member_events=True)
                opened.assert_not_called()

    def test_fresh_g_same_t_only(self):
        t = lab.stage.stock.RX_LABELLED
        p = dict(ws63_deployment=lab.NAME,ws63_trial=lab.MEMBER_NAME,hi3372_trial=lab.MEMBER_NAME,
                 prior_window=lab.NAME,prior_t_window=lab.NAME,ws63_reused=True,hi3372_reused=False,
                 hi3372_original_deployment=lab.MEMBER_NAME,member_events_version=1,early_owner_version=1,
                 role_order='FangGe G / WS63 23121309 T',controller=lab.receipt.SIGNATURE,
                 signed=lab.MEMBER_SIGNED,elf=lab.stage.member.ELF,fangge_after=lab.stage.member.FULL,
                 ws63_signed=t.signed,ws63_package=t.package,ws63_elf=t.elf,readback_309_expected=t.full,
                 ws63_preimage_sha256=t.full,vendor_ac2_version=1,vendor_ccm_selector_version=2,
                 vendor_install=True,vendor_rxpd_window_version=1,vendor_rx_guard_version=1,
                 vendor_slot_trace_version=1,vendor_tx_retire_version=1,vendor_receipt_version=1,
                 vendor_receipt_long_version=1,vendor_rx_label_version=1,media_stages_version=6,
                 pcm_bytes=320,interval_us=10000,receive_first_us=400000,stock_bandwidth=1,rounds=1,
                 retry=0,diagnostic_only=True,performance_eligible=False,
                 rf_gate='Single passive dual observation. No comparison command or inferred MIC.')
        lab.check_plan(p,member_events=True)
        with self.assertRaises(ValueError):
            lab.check_plan(p)
        for change in (dict(media_stages_version=5),dict(signed=lab.stage.SIGNED),
                       dict(fangge_after=lab.stage.FULL),dict(hi3372_reused=True),
                       dict(ws63_reused=False),dict(ws63_deployment=lab.MEMBER_NAME),
                       dict(ws63_signed='0'*64),dict(receive_first_us=0),dict(member_events_version=True),
                       dict(early_owner_version=0),dict(rf_selection_sha256=None),dict(vendor_ac1_version=1)):
            with self.assertRaises(ValueError):
                lab.check_plan(p|change,member_events=True)

    def test_no_subset_of_adjacent_positions(self):
        def population(n):
            return dict(observations=[dict(start=10*i+j,centre_mhz=2440,length=324,status='crc24',
                crc24=dict(installed=True),reserved=False,empty=False) for i in range(n) for j in (0,1)])
        with patch.object(lab.media,'ac2_groups',return_value=[]) as single, \
                patch.object(lab.interval,'bound_groups',return_value=[]) as paired:
            lab.member_groups(population(0),None,None)
            single.assert_called_once()
            for n in (1,3,6):
                lab.member_groups(population(n),None,None)
                self.assertEqual(paired.call_args.kwargs,dict(pair_count=n))
            with self.assertRaisesRegex(ValueError,'more than six'):
                lab.member_groups(population(7),None,None)
            self.assertEqual(paired.call_count,3)

    def test_span_uses_earliest_alias_and_keeps_all_in_range(self):
        t = [dict(event=e,seed=k,g_rf=dict(first=f,second=f),t_rf=f)
             for e,(f,k) in enumerate([(20,76),(36,76),(44,80)])]
        first = dict(start=5000,channel=1,centre_mhz=2438,seed=76,length=0,status='empty_control')
        data = dict(first,start=5000+26000,length=324,status='crc24')
        last = dict(data,start=5000+160000,centre_mhz=2446,seed=80)
        bound = first['start']+(20000+1625+125)*16
        tail = dict(last,start=bound+1)
        r = lab.recorded_span([[data,dict(data,start=data['start']+1,channel=2)],[last],[tail]],[first],t)
        self.assertEqual((r['earliest_us'],r['max_scan'],r['outside'][0]['excess_scans']),(0,bound,1))
        self.assertEqual(len(r['points']),3)
        self.assertEqual(r['models']['direct']['continuous'],{2:2})
        self.assertEqual(r['points'][1]['continuous'],[(1,'T',2438)])
        self.assertIn((0,'T',2422),r['points'][1]['with_holes'])
        self.assertNotIn('common',r['points'][1])  # earliest alias remains possible
        self.assertNotIn('common',r['points'][2])  # a hole could move the final G to T
        self.assertNotIn('common',r['outside'][0])
        for bad in (dict(last,seed=77),dict(last,start=bound)):
            r = lab.recorded_span([[data],[bad],[tail]],[first],t)
            self.assertEqual(len(r['points']),3)
            self.assertIn('unavailable',r)
            self.assertFalse(any('common' in p for p in r['points']))
        with self.assertRaisesRegex(ValueError,'phase-dependent'):
            lab.recorded_span([[data],[dict(tail,start=bound),tail]],[first],t)
        with self.assertRaisesRegex(ValueError,'leading RX1'):
            lab.recorded_span([[data],[tail]],[],t)
        t[0]['seed'] = 74  # now the alias is excluded by the control
        r = lab.recorded_span([[data],[last],[tail]],[first],t)
        self.assertEqual(r['points'][1]['common'],(1,'T',2438))
        self.assertNotIn('common',r['points'][2])
        for v in t:
            v['descriptor'] = dict(kind='clean_zero')
        with patch.object(lab.media,'following_window',return_value=dict(hits=[])) as window:
            lab.span_context(r,t,{0:dict(ticket=8),1:dict(ticket=9),2:dict(ticket=10)},
                             dict(intervals=[]),{2:None},1234)
            window.assert_called_once_with(None,5000,1,2438,1234)
        self.assertEqual(r['points'][1]['t_tx'],dict(ticket=9))
        self.assertNotIn('t_tx',r['points'][2])
        self.assertEqual([(row['event'],row['common_t_length']) for row in r['nominal_t_opportunities']],
                         [(1,324),(2,None)])
        self.assertEqual(r['conditional_pairs'],[dict(event=1,mhz=2438,g_length=0,t_length=324,
                                                       offsets_us=[1625.0],g_rx_enabled=None)])

    def test_closed_g_interval_and_exact_t_event_only(self):
        row = dict(point=1,delta_issue=None,event_if_serial=2,classification='rejected_other',
                   nonempty_head_delta=1,unresolved_other=1)
        peer = dict(member_events=dict(complete=False,issues=['pilot'],unknown=[]),peer_errors={},
                    early_owner=dict(bound=True,attempted=7,invalid=0,missing=248,stable_points=3,
                        points=[row,dict(row,point=2,delta_issue='crossed')]))
        owner = lab.public_owner(peer)
        self.assertFalse(owner['member_fields_match'])
        self.assertEqual(len(owner['intervals']),1)
        slots = [dict(event=i,role=r,length=n,rx1_gap_agrees=ok) for i,r,n,ok in
                 [(1,'G',0,True),(1,'T',324,True),(2,'G',324,True),(2,'T',324,False)]]
        table = [dict(t_rf=34),dict(t_rf=38),dict(t_rf=52)]
        out = lab.opportunity_counts(dict(slots=slots),table,{0:{},2:{}},owner)
        self.assertEqual((out['t_programmed_primary_bin'],out['gap_ambiguous']),(1,1))
        self.assertEqual(out['by_conditional_role']['G']['payload_324_same_event_t_program'],1)
        self.assertEqual(out['by_conditional_role']['T']['payload_324_same_event_t_program'],0)
        self.assertFalse(slots[1]['g_if_serial'])
        self.assertEqual(slots[2]['g_if_serial'],owner['intervals'])
        self.assertNotIn('g_if_serial',slots[3])
        self.assertIsNone(lab.opportunity_counts(dict(slots=[]),table,{},owner)['by_conditional_role'])
        peer['early_owner']['bound'] = False
        self.assertEqual(lab.public_owner(peer)['intervals'],[])


class Ac2Order(unittest.TestCase):
    def test_independent_pins_before_access(self):
        for p,s in ((None,None),('a'*64,None),(None,'b'*64),('a'*64,'a'*64),
                    ('a'*64,lab.MEMBER_SEAL),(lab.PLAN,'b'*64),('a'*64,'x'*64)):
            with patch.object(order,'ORDER_PLAN',p),patch.object(order,'ORDER_SEAL',s), \
                    patch.object(order.receipt,'regular') as opened,patch.object(lab.stage,'operation') as operation:
                self.assertEqual(order.review(),dict(observation_ok=False,reason='seal'))
                opened.assert_not_called()
                operation.assert_not_called()

    def test_plan_and_standalone_installation(self):
        t = SimpleNamespace(signed='d1ebba3f'+'a'*56,version=7,full='b'*64,package='c'*64,elf='d'*64)
        pin = 'e'*64
        p = dict(fixture()['plan'],media_stages_version=7,ws63_deployment=order.INSTALL,
                 hi3372_original_deployment=lab.MEMBER_NAME,prior_window=lab.MEMBER_NAME,
                 ws63_signed=t.signed,ws63_elf=t.elf,ws63_package=t.package,readback_309_expected=t.full,
                 prior_t_verified=pin,rf_selection_sha256=lab.ft.sha(lab.receipt.regular(order.first.__file__)))
        order._plan(p,t)
        for change in (dict(media_stages_version=6),dict(vendor_receipt_ac2_order_version=True),
                       dict(prior_window=lab.NAME),dict(ws63_deployment=order.first.TRIAL),
                       dict(ws63_signed='d'*64),dict(rf_selection_sha256='e'*64)):
            with self.assertRaises(ValueError):
                order._plan(p|change,t)
        a = SimpleNamespace(root=lab.stage.TRIAL.parent/order.first.TRIAL)
        actual = dict(trial=order.INSTALL,original_309_deployment=order.INSTALL,serial='23121309',
                      scope=[0x230000,0x3c8000],bytes_read=0x198000,sha256_read=t.full,whole_range_matches=True,
                      same_signed_image=True,erased_pad=True,cpu_running_before_and_after=True,openocd_exit=0)
        installed = dict(t_result_sha256=pin,t_signed_sha256=t.signed,t_flash_sha256=t.full)
        obs = dict(image=t.signed,package_sha256=t.package,readback_sha256=t.full)
        with patch.object(lab.stage,'t_install',return_value=installed) as verify, \
                patch.object(lab.receipt,'regular') as file,patch.object(lab.ft,'sha',return_value=pin):
            file.return_value.stat.return_value.st_nlink = 1
            file.return_value.read_bytes.return_value = json.dumps(actual).encode()
            order._installed(a,p,obs)
            verify.assert_called_once_with(a.root)
            file.assert_called_once_with(lab.stage.TRIAL.parent/order.INSTALL/'readback309/result.json')
            for change in (dict(trial=order.first.TRIAL),dict(whole_range_matches=False),dict(bytes_read=1)):
                file.return_value.read_bytes.return_value = json.dumps(actual|change).encode()
                with self.assertRaises(ValueError):
                    order._installed(a,p,obs)

    def test_all_three_public_checks(self):
        short = b'[AUDIOCTRL] RF_KAT version=1 status=3855 passed=1 scope=public-Annex-F-AES irq=0'
        long = b'[AUDIOCTRL] RF_MEDIA_KAT version=1 status=0 body=1 tag=1 body_sha=1 frame_sha=1 cleared=1 passed=1 irq=0'
        def raw(*rows):
            return b'\r\n'.join((*rows,lab.stage.t.BOOT))
        order._kats(raw(short,order.IMPORT,long))
        for data in (raw(short,long),raw(short,order.IMPORT,order.IMPORT,long),
                     raw(short,long,order.IMPORT),raw(short,order.IMPORT.replace(b'ac2=1',b'ac2=0'),long)):
            with self.assertRaises(ValueError):
                order._kats(data)

    def test_single_physical_check_and_no_export(self):
        for failure in ('','timing','dual','schedule'):
            context = fixture()
            groups,controls = context.pop('rows'),context.pop('empty')
            ref = context['proof']
            context['proof'] = {k:ref[k] for k in ('trial','plan_sha256','sealed','public_kats','retired',
                'authenticated','receiver_verified','restored','scans','rate_hz','check_time')}
            groups[0]['views'][0]['opaque_sha256'] = 'deliberately excluded'
            if failure=='timing':
                context['proof']['check_time'] = []
            if failure=='schedule':
                controls.pop(4)
            def check_view(iq,v,ident,*,control):
                if not control:
                    self.assertEqual(v['start'],13035831)
                    return [int(failure=='dual' and iq==2)],None
            def verify(**data):
                self.assertNotIn('opaque_sha256',str(data['rows']))
                return select(**data)
            select = order.first.select
            with patch.object(lab.ft,'dual_scan',return_value=controls) as scan, \
                    patch.object(lab.receipt,'selected_rows',return_value=groups) as positions, \
                    patch.object(lab.receipt,'check_view',side_effect=check_view) as checked, \
                    patch.object(lab.media,'following_window',return_value=ref['rx1']) as following, \
                    patch.object(order.first,'select',side_effect=verify), \
                    patch.object(lab.receipt,'_hashes',side_effect=AssertionError):
                result = order._primary({1:1,2:2},dict(sync=0),context)
                scan.assert_called_once_with({1:1,2:2},dict(sync=0),2)
                positions.assert_called_once()
                count = 0 if failure=='schedule' else 2
                self.assertEqual(following.call_count,count)
                self.assertEqual(checked.call_count,len(controls)+count)
            if failure:
                self.assertEqual(result,dict(observation_ok=False,reason=failure))
            else:
                self.assertEqual(result,dict(observation_ok=True,conditional_event=17,ticket=4,
                                 digital_mhz=2436,empty_control_scan=13009935,scan=13035831))
