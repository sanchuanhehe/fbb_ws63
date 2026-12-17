"""Local evidence boundaries. No hardware or security inputs."""
import unittest

from ccm_evidence import (bind_rx, bind_tx, compare_suite, packet_coverage,
                          retirement_frequencies, bin_conflicts, member_intervals,
                          return_coverage, published_head, completion_scope,
                          local_candidate, descriptor_aliases, route_coverage, directional_coverage,
                          packet_row, packet_paths, local_gap_witness)


class PublicationTest(unittest.TestCase):
    def test_skip_and_retain_are_different_from_empty(self):
        self.assertEqual(published_head(8, []), (0, 0))
        self.assertEqual(published_head(8, [(9, True), (11, False), (12, False)]), (11, 1))
        self.assertEqual(published_head(8, [(9, True), (10, True)]), (8, 1))
        self.assertEqual(published_head(8, [(8, False)]), published_head(8, [(9, True)]))
        self.assertEqual(published_head(0, [(9, True)]), (0, 1))

    def test_cdc1_first_return_is_not_a_psn(self):
        from copy import deepcopy
        from ccm_evidence import (BASE, CCM_DUAL_TRIAL, ccm, media, check_publication,
                                  leader_timing, first_return_bound)
        from audit_iob_install import SDK
        root = BASE / CCM_DUAL_TRIAL
        if not (root/'SHA256SUMS').exists() or not SDK.is_dir():
            self.skipTest('CDC1 archive and matching SDK not installed')
        pair = media.review(root)
        raw = (root/'observed-3372/ccm-selector.bin').read_bytes()
        points = ccm.member_points(raw, pair['binding'], pair['member_auth'], pair['group_install'])['points']
        pub = check_publication(pair, points, leader_timing(points, pair))
        v = first_return_bound(pair, points, pub)
        self.assertEqual(v['third_remaining_us'], 2217)
        self.assertEqual(v['possible_if_current_source'], [0,1])
        self.assertEqual(v['if_sole_writer'], dict(initial_pending=0, debits_before_first_handler=2))
        for k in ('observed_initial_pending','selected_psn','first_completion_psn','actual_txpd',
                  'air_packet','independent_mic'):
            self.assertIsNone(v[k])
        for path, value in (
            ('media_completions.first_wire','09000300a30001'),
            ('media_completions.first_count',2),
            ('media_completions.first.before_pending',1),
            ('media_completions.last.after_credit',15),
            ('media_completions.balanced',True),
            ('tx_handoff.entered_count',69),
            ('tx_dispatch.returned_without_a4',[]),
            ('credit_tail.samples.after.pending',1),
            ('credit_tail.samples.after.row_state',0),
            ('credit_tail.samples.down.order',136),
            ('fangge.source_begin',0),
            ('fangge.tx_indices',[0,2])):
            row = changed = deepcopy(pair)
            *keys, last = path.split('.')
            for k in keys:
                row = row[k]
            row[last] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                first_return_bound(changed, points, pub)
        for update in (dict(end_us=v['third_due_us']),dict(valid=False),dict(accepted=3)):
            readings = [{**p,**update} if p['slot']==6 else p for p in points]
            with self.subTest(update=update), self.assertRaises(ValueError):
                first_return_bound(pair, readings, pub)

    def test_member_counts_require_both_ownership_and_positive_unit_sum(self):
        b=dict(g_generation=1,g_connection=1,external_set=8,member_slot=0,g_handle=162,g_local_group=0)
        c=dict(generation=1,conn=1,set=8,slot=0,member_handle=162,group_handle=0,
               zero=0,group_only=0,saturated=0,malformed=0,clamped=0,delta_error=0,
               irq=0,conflict=0,missing=0,seen=4,foreign=2,member_events=2,paired=2,
               raw_total=2,applied=2,returns=2)
        self.assertEqual(completion_scope(b,c),2)
        for field in c:
            with self.subTest(field=field), self.assertRaises(ValueError):
                completion_scope(b,{**c,field:c[field]+1})


def tx(event, pd, seq):
    return dict(event=event,offset=pd,ordinal=seq,base=event,valid=True,child='SM4',
                tx_sn=0,status=0,control=0x7234,length=324,length_word=324,sed76=event)


def retired(event, pd, ticket):
    return dict(event=event,pd=pd,ticket=ticket,retire_event=event+1,head=0,head_owner='other')


def radio_track():
    return dict(codes='11452',first=65534,
                legend={'1':dict(kind='clean_zero'), '2':dict(kind='clean_nonzero'),
                        '4':dict(kind='error',raw11=324,signature=0x8010),
                        '5':dict(kind='error',raw11=324,signature=0x8008)})


def rx(ev, word):
    return dict(event=ev,offset=720,length=324,ordinal=1,status=word,base=ev,
                child='SM4',sed76=ev,valid=True)


class PacketPaths(unittest.TestCase):
    def test_local_gap_bounds_do_not_select_a_path(self):
        starts=[25944090,26398187,26718185,26878183]
        rows=[dict(scan_bounds=[dict(start=s)],if_fit_holds=[dict(event=e,sender=r) for r in roles])
              for s,e,roles in zip(starts,[110,113,115,116],['T','GT','GT','GT'],strict=True)]
        joint=dict(gate_scans=2000,scans_per_us=16,actual_lost_scans=None,selected_path=None,
                   alternatives=[dict(choice_indices=[0,*p],fits=[dict(min_scans=24125 if any(p) else 0)])
                                 for p in [[0,0,0],[0,0,1],[0,1,1],[1,1,1]]])
        report=local_gap_witness(rows,joint)
        self.assertEqual(report['first_position'],0)
        self.assertIsNone(report['selected_path'])
        self.assertIsNone(report['actual_lost_scans'])
        a=report['alternatives']
        self.assertEqual([z['roles'] for z in a],['TGGG','TGGT','TGTT','TTTT'])
        self.assertEqual([z['endpoints']['required_at_least'] for z in a],[0,23907,23907,23907])
        self.assertEqual([z['strongest']['required_at_least'] for z in a],[0,24004,24004,23907])
        for k,v in [('gate_scans',1999),('scans_per_us',15),('selected_path',0),('actual_lost_scans',0)]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                local_gap_witness(rows,{**joint,k:v})
        for broken in ([], [dict(choice_indices=[0]*4,fits=[])],
                       [dict(choice_indices=[0,1,1,-1],fits=[dict(min_scans=24125)])]):
            with self.subTest(broken=broken),self.assertRaises(ValueError):
                local_gap_witness(rows,{**joint,'alternatives':broken})
        joint['alternatives'][-1]['fits'][0]['min_scans']=23906
        with self.assertRaises(ValueError):
            local_gap_witness(rows,joint)

    def setUp(self):
        self.rows = [dict(position=i, if_fit_holds=[
            dict(event=e, sender='G', mhz=2440, t_rx=dict(ordinal=55+i)),
            dict(event=e, sender='T', mhz=2440, t_loads=[] if i else [dict(ticket=98)])])
            for i,e in enumerate([113,115])]
        self.joint = dict(gate_scans=2000, scans_per_us=16, unique_pairs=0,
                          actual_lost_scans=None, selected_path=None, routes=[])
        for phase in ('earliest','latest'):
            for roles in ('GG','GT','TT'):
                self.joint['routes'].append(dict(
                    phase=phase, mode='folded', policy='hold_and', min_scans=0, control_extensions=[dict(min_scans=0,paths=1)],
                    events=[113,115], roles=roles, mhz=[2440,2440],
                    t_tx=[dict(position=i,event=e,tickets=[] if i else [98])
                          for i,e in enumerate([113,115]) if roles[i]=='T'],
                    t_rx=[dict(position=i,event=e,ordinals=[55+i])
                          for i,e in enumerate([113,115]) if roles[i]=='G']))

    def test_cross_product_is_not_a_route(self):
        result=packet_paths(self.rows,self.joint)
        alternatives=result['alternatives']
        self.assertEqual([a['choice_indices'] for a in alternatives],[[0,0],[0,1],[1,1]])
        for a in alternatives:
            self.assertEqual([f['phase'] for f in a['fits']],['earliest','latest'])
        self.assertIsNone(result['selected_path'])
        self.assertIsNone(result['actual_lost_scans'])

    def test_reject_inconsistent_owner_or_paths(self):
        for k,v in [('selected_path',0),('unique_pairs',1),('actual_lost_scans',0),
                    ('routes',[]),('routes',self.joint['routes'][:2])]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                packet_paths(self.rows,{**self.joint,k:v})
        first,*rest=self.joint['routes']
        for k,v in [('roles','G'),('events',[113,116]),('mhz',[2442,2440]),('t_rx',[]),
                    ('t_tx',[dict(position=0,event=113,tickets=[98])])]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                packet_paths(self.rows,dict(self.joint,routes=[{**first,k:v},*rest]))
        self.rows[0]['if_fit_holds'][1]['t_loads'][0]['ticket']=97
        with self.assertRaises(ValueError):
            packet_paths(self.rows,self.joint)


class DirectionalDescriptors(unittest.TestCase):
    def setUp(self):
        self.track = radio_track()
        self.track.update(first=0,codes='1'*110+'5'+'114')
        self.packets = dict(tx=dict(rows=[tx(16,7984,2),tx(110,8012,96)]),
                            rx=dict(rows=[dict(rx(110,0x80c8),ordinal=52),dict(rx(113,0x80d0),ordinal=55)]))
        self.routes = [dict(events=[16,110,113],roles=r,mhz=[2434,2438,2440]) for r in ('TTG','TTT')]
        self.positions = []
        for event,start,mhz,roles,tickets in ((16,10904185,2434,'T',[2]),(110,25944090,2438,'T',[95,96]),
                                              (113,26398187,2440,'GT',[98])):
            opts=[]
            for role in roles:
                label=self.track['legend'][self.track['codes'][event]]
                c=local_candidate(dict(start=start,seed=66,role=role,event=event),
                                  dict(start=start,seed=66,length=324,tx=0,rx=0),self.packets)
                opts.append(dict(with_holes_and_rx1_empty=True,mhz_if_model=mhz,comparison=c,
                                 t_descriptor_class=dict(label),t_held=[dict(ticket=n) for n in tickets] if role=='T' else []))
            self.positions.append(dict(observations=[[1,start,mhz]],options=opts))

    def replay(self):
        return directional_coverage(self.positions,self.routes,self.track,self.packets)

    def packet(self, index):
        p=self.positions[index]
        start=p['observations'][0][1]
        p.update(header28=324<<17, sender_mic=None, receiver_mic=None, actual_count=None,
                 actual_direction=None, unique_tx_rf_rx=False, opaque_sha256='0'*64, rails=[0],
                 adc_ranges=[dict(opaque_octets=324,phy_crc_scans=[start+21472,start+21664],
                     if_mic4=dict(protected_octets=320,protected_scans=[start+736,start+21216],
                                  tag_scans=[start+21216,start+21472]))])
        for o in p['options']:
            for h in o['t_held']:
                event=h['ticket']+14
                h.update(programmed=event,retired=o['comparison']['event_if_fit_holds'],
                         base_at_load=event,txpd=8012 if event==110 else 7984,
                         child_at_load='SM4',length_at_load=324,tx_sn_at_load=0)
        return p,self.replay()['rows'][index]

    def test_packet_index_keeps_two_loads_and_drops_opposite_status(self):
        p,row=self.packet(1)
        o=packet_row(1,p,row)
        fit,=o['if_fit_holds']
        self.assertNotIn('t_rx',fit)
        self.assertEqual([h['count_if_load_applies'] for h in fit['t_loads']],[109,110])
        self.assertEqual([h['ticket'] for h in fit['t_loads']],[95,96])
        self.assertNotIn('actual_count',fit)
        self.assertNotIn('0x8008',str(o))

    def test_packet_index_distinguishes_first_and_last_tag_scan_and_unresolved_direction(self):
        p,row=self.packet(2)
        a,b=packet_row(2,p,row)['if_fit_holds']
        self.assertEqual((a['sender'],a['t_rx']['rxpd'],a['t_rx']['signature']),('G',720,'0x8010'))
        self.assertEqual((b['sender'],b['t_loads'][0]['base']),('T',112))
        self.assertNotIn('t_rx',b)
        for i in range(2):
            bounds=p['adc_ranges'][0]['if_mic4']['tag_scans']
            bounds[i]+=1
            with self.assertRaises(ValueError):
                packet_row(2,p,row)
            bounds[i]-=1

    def test_packet_index_rejects_unobserved_binding_or_stale_ticket(self):
        p,row=self.packet(0)
        for k,v in [('sender_mic',False),('receiver_mic',True),('actual_direction',0),
                    ('actual_count',16),('unique_tx_rf_rx',True)]:
            with self.subTest(field=k),self.assertRaises(ValueError):
                packet_row(0,{**p,k:v},row)
        p['options'][0]['t_held'][0]['retired']=15
        with self.assertRaises(ValueError):
            packet_row(0,p,row)

    def test_index_compares_the_local_status_word_signature_and_event_class(self):
        p,row=self.packet(2)
        rx=row['choices'][0]['t_rx_if_g']
        pd=rx['rxpd']
        rec=p['options'][0]['comparison']['t_rows'][0]
        for word in ('0x80d0','0x8090','0x8010'):
            rec['status']=word
            fit,other=packet_row(2,p,row)['if_fit_holds']
            self.assertEqual((fit['t_rx']['status'],fit['t_rx']['signature']),(word,'0x8010'))
            self.assertNotIn('t_rx',other)
        rec['status']='0x80d0'
        for source,key,bad in ((pd,'signature',0x8008), (rec,'status','0x80c8'),
                               (rec,'status','0x180d0'), (rec,'status','-0x7f30'),
                               (rec,'status',None), (pd,'peer_tx_sn',0),
                               (rx,'classification',dict(kind='clean_nonzero'))):
            before=source[key]
            with self.subTest(key=key,bad=bad):
                source[key]=bad
                with self.assertRaises(ValueError):
                    packet_row(2,p,row)
                source[key]=before
        # Agreement of the two PD copies cannot override the event class.
        pd['signature']=0x8008
        rec['status']='0x80c8'
        with self.assertRaises(ValueError):
            packet_row(2,p,row)

    def test_packet_index_preserves_both_starts_once_and_uses_only_load_sn(self):
        p,row=self.packet(0)
        _,start,mhz=p['observations'][0]
        p['observations'].append([2,start+1,mhz])
        p['rails'].append(1)
        p['adc_ranges'].append(dict(opaque_octets=324,phy_crc_scans=[start+21473,start+21665],
            if_mic4=dict(protected_octets=320,protected_scans=[start+737,start+21217],
                         tag_scans=[start+21217,start+21473])))
        p['options'][0]['t_held'][0].update(base_at_load=(1<<39)-1,tx_sn_at_load=1)
        result=packet_row(0,p,row)
        self.assertEqual([b['start'] for b in result['scan_bounds']],[start,start+1])
        self.assertEqual(len(result['if_fit_holds']),1)
        self.assertEqual(result['tx_sn'],0)
        self.assertEqual(result['if_fit_holds'][0]['t_loads'][0]['count_if_load_applies'],0)
        p['adc_ranges'].pop()
        with self.assertRaises(ValueError):
            packet_row(0,p,row)

    def test_outbound_has_no_rx_result_and_mixed_group_stays_ambiguous(self):
        result=self.replay()
        self.assertEqual(result['position_counts'],{'T':2,'GT':1})
        a,b,c=[r['choices'] for r in result['rows']]
        self.assertIsNone(a[0]['t_rx_if_g'])
        self.assertIsNone(a[0]['t_opposite_rx_if_t']['rxpd'])
        self.assertEqual(a[0]['t_opposite_rx_if_t']['classification']['kind'],'clean_zero')
        self.assertIsNone(b[0]['t_rx_if_g'])
        self.assertEqual(b[0]['t_opposite_rx_if_t']['rxpd']['signature'],0x8008)
        self.assertEqual([p['ticket'] for p in b[0]['t_tx_if_t']],[95,96])
        self.assertEqual(c[0]['t_rx_if_g'],c[1]['t_opposite_rx_if_t'])
        self.assertIsNone(c[0]['t_tx_if_t'])
        self.assertIsNone(c[1]['t_rx_if_g'])
        self.assertEqual(result['unique_pairs'],0)
        for key in ('actual_direction','sender_mic','receiver_mic','status_8010_is_mic'):
            self.assertIsNone(result[key])

    def test_receiving_class_must_agree_with_event_and_local_pd(self):
        for pd in (dict(length=323),dict(status=0x8090),dict(event=109),dict(valid=False)):
            with self.subTest(pd=pd), self.assertRaises(ValueError):
                self.packets['rx']['rows'][0]=dict(rx(110,0x80c8),**pd)
                self.replay()

    def test_direction_cannot_be_replaced_by_same_group_local_status(self):
        option=self.positions[1]['options'][0]
        for k,v in [('t_side','rx'),('direction_if_fit_holds',1),('unique_pair',True),('actual_count',110)]:
            prior=option['comparison'][k]
            option['comparison'][k]=v
            with self.subTest(field=k),self.assertRaises(ValueError):
                self.replay()
            option['comparison'][k]=prior
        option['t_descriptor_class']['signature']=0x8010
        with self.assertRaises(ValueError):
            self.replay()

    def test_mixed_or_partial_owner_records_are_rejected(self):
        self.routes[0]['events'][1]=109
        with self.assertRaises(ValueError):
            self.replay()
        self.routes[0]['events'].pop()
        with self.assertRaises(ValueError):
            self.replay()


class DescriptorAliases(unittest.TestCase):
    def setUp(self):
        self.packets = dict(tx=dict(rows=[]), rx=dict(rows=[]))
        self.positions, self.holds = [], {}
        self.ref = dict(rows=[], dual=[])
        for event in (52, 103, 106):
            start = event * 160000
            pd = dict(rx(event, 0x80d0), length_word=0x2890, bit6=0, control=0)
            self.packets['rx']['rows'].append(pd)
            packet = dict(start=start, seed=120, tx=0, rx=0, length=324)
            slot = dict(start=start, seed=120, role='G', event=event)
            option = dict(comparison=local_candidate(slot, packet, self.packets),
                          with_holes=True, with_holes_and_rx1_empty=True)
            span = dict(opaque_octets=324, if_mic4=dict(protected_scans=[start+736]))
            self.positions.append(dict(header28=324 << 17, observations=[[1,start,2434]],
                                       actual_direction=None, actual_count=None, unique_tx_rf_rx=False,
                                       opaque_sha256=f'{event:064x}', rails=[0], bin_mhz=2434, seed=120,
                                       adc_ranges=[span], options=[option]))
            self.ref['rows'].append(dict(scan=start, channel=1, status='crc24', header_ok=True,
                                         data_crc=dict(installed=True)))

    def replay(self):
        return descriptor_aliases(self.positions, self.packets, self.holds, self.ref)

    def test_joint_holds_never_choose_a_path_or_promote_an_rx_status(self):
        events=(52,103,106)
        for p in self.positions:
            p['options'][0]['mhz_if_model']=2434
        event=106
        p=self.positions[-1]
        start=p['observations'][0][1]
        slot=dict(start=start,seed=120,role='T',event=event)
        pkt=dict(start=start,seed=120,length=324,tx=0,rx=0)
        t=dict(comparison=local_candidate(slot,pkt,self.packets),with_holes_and_rx1_empty=True,
               mhz_if_model=2434,t_held=[])
        p['options'].append(t)
        paths={('m',tuple((e*160000,e,r,2434) for e,r in zip(events,roles))):{n:1}
               for roles,n in (('GGG',0),('GGT',24000))}
        fits={phase:dict(direct=paths) for phase in ('earliest','latest')}
        def replay():
            return route_coverage(fits,self.positions,self.packets,self.holds)
        result=replay()
        self.assertIsNone(result['selected_path'])
        self.assertEqual(result['unique_pairs'],0)
        self.assertEqual([(r['roles'],r['missing_t_hold']) for r in result['routes']],
                         [('GGG',[]),('GGT',[106])]*2)
        self.holds[event]=[dict(ticket=11),dict(ticket=12)]
        with self.assertRaises(ValueError):
            replay()
        t['t_held']=self.holds[event]
        self.assertEqual(replay()['routes'][1]['t_tx'][0]['tickets'],[11,12])
        self.packets['rx']['rows'][-1]['base']+=1
        with self.assertRaises(ValueError):
            replay()

    def test_fields_repeat_but_opaque_extents_differ(self):
        result = self.replay()
        collision, = result['collisions']
        self.assertEqual(collision['distinct_extents'], 3)
        self.assertEqual(result['unique_pairs'], 0)
        for field in ('sender_mic','receiver_mic','status_8010_is_mic'):
            self.assertIsNone(result[field])
        for p in self.positions:
            p['opaque_sha256'] = '0'*64
        result = self.replay()
        self.assertEqual((result['distinct_extents'], result['collisions'], result['unique_pairs']), (1, [], 0))

    def test_both_receivers_share_one_scan_or_differ_by_one(self):
        p = self.positions[0]
        start = p['observations'][0][1]
        p['observations'].append([2,start,2434])
        p['rails'].append(4)
        self.ref['rows'].append(dict(self.ref['rows'][0], channel=2))
        self.ref['dual'].append(dict(scans=p['observations'], protected_region_equal=True, last_four_equal=True))
        self.assertEqual(self.replay()['views'], 4)
        p['observations'][1][1] += 1
        self.ref['rows'][-1]['scan'] += 1
        with self.assertRaises(ValueError): self.replay()
        p['adc_ranges'].append(dict(opaque_octets=324, if_mic4=dict(protected_scans=[start+737])))
        self.assertEqual(self.replay()['positions'], 3)
        self.ref['dual'][0]['last_four_equal'] = False
        with self.assertRaises(ValueError): self.replay()

    def test_no_join_on_crossed_pd_or_incomplete_population(self):
        self.packets['rx']['rows'][1]['offset'] += 1
        with self.assertRaises(ValueError): self.replay()
        self.packets['rx']['rows'][1]['offset'] -= 1
        self.ref['rows'].pop()
        with self.assertRaises(ValueError): self.replay()

    def test_multiple_directions_and_multiple_holds_do_not_select_a_pd(self):
        p = self.positions[1]
        p['options'].append(dict(with_holes=True, with_holes_and_rx1_empty=True,
                                 comparison=dict(sender_if_fit_holds='T')))
        self.assertEqual(self.replay()['conditional_directions']['unresolved'], 1)
        event = 106
        p = self.positions[2]
        start = p['observations'][0][1]
        self.packets['tx']['rows'].append(dict(rx(event,0),tx_sn=0,length_word=324,bit6=1,control=32))
        pkt = dict(start=start, seed=120, tx=0, rx=0, length=324)
        slot = dict(start=start, seed=120, role='T', event=event)
        self.holds[event] = [dict(ticket=1),dict(ticket=2)]
        p['options'][0].update(comparison=local_candidate(slot,pkt,self.packets),t_held=self.holds[event])
        self.assertFalse(self.replay()['collisions'])
        p['options'][0]['t_held'] = []
        with self.assertRaises(ValueError): self.replay()


class ReturnCoverage(unittest.TestCase):
    def setUp(self):
        instant=(1<<30)-3600
        def snapshot(event):
            return dict(event=event, scheduled=(instant+event*80) % (1<<30), route=0, window=1,
                        starts=event, code9=event, code67=0, code8=0, removed=0, insert_failed=0,
                        clean=13, clean_nonempty=0, other=event-19, bit0=6, bit5=0, last_nonzero=0)
        history=[dict(point=i, begin_us=e*10000, end_us=e*10000+10, accepted=0, statistics_valid=True,
                      first=snapshot(e), last=snapshot(e)) for i,e in enumerate((36,44,52,61))]
        install=dict(point=0,begin_us=510000,end_us=510200,accepted=0,event=51,valid=True)
        companion=dict(point=0,bound=True,statistics_valid=True,schedule_match=True,event=51,
                       first=snapshot(51),last=snapshot(51))
        self.pair=dict(binding=dict(instant=instant,g_generation=2),
                       member_history=dict(bound=True,generation=2,capacity_reached=False,used=4,points=history),
                       member_counters=dict(complete=True,points=[companion]),
                       group_install=dict(complete=True,points=[install]))
        self.history=history
        self.t=dict(with_holes=True,with_holes_and_rx1_empty=True,t_held=[],
                    comparison=dict(sender_if_fit_holds='T',direction_if_fit_holds=0,
                                    event_if_fit_holds=46,tx_sn=0))
        self.g=dict(self.t,comparison=dict(self.t['comparison'],sender_if_fit_holds='G',
                                           direction_if_fit_holds=1))
        self.pos=dict(options=[self.g,self.t],observations=[[1,7000,2434]],adc_ranges=[],header28=0)

    def rows(self, held):
        return return_coverage([self.pos],held,member_intervals(self.pair))['rows']

    def test_distinct_clocks_and_two_possible_loads(self):
        self.g['with_holes_and_rx1_empty']=False
        self.t['t_held']=[dict(ticket=27,base_at_load=(1<<39)-1,tx_sn_at_load=1),
                          dict(ticket=28,base_at_load=46,tx_sn_at_load=0)]
        self.pos['header28']=1<<3
        self.t['comparison']['tx_sn']=1
        row,=self.rows({46:self.t['t_held']})
        self.assertEqual(row['g_interval']['points'],['history1','install0'])
        self.assertEqual(row['g_interval']['delta']['other'],7)
        self.assertEqual(row['senders_data_only'],['G','T'])
        self.assertEqual(row['senders_with_rx1_empty'],['T'])
        self.assertEqual([h['count_if_load_base_applies'] for h in row['t_held']],[0,47])
        self.assertEqual([h['same_sn_at_load'] for h in row['t_held']],[True,False])
        self.assertNotIn('count_if_load_base_applies',self.t['t_held'][0])
        for name in ('actual_txpd','actual_rxpd','actual_payload_count','actual_direction',
                     'sender_mic','receiver_mic'):
            self.assertIsNone(row[name])

    def test_boundary_and_gap_do_not_create_a_receiver(self):
        self.history[2]['statistics_valid']=False
        for opt in self.pos['options']:
            opt['comparison']['event_if_fit_holds']=51
        row,=self.rows({})
        self.assertIsNone(row['g_interval'])
        self.assertEqual(row['senders_with_rx1_empty'],['G','T'])
        self.assertEqual(row['t_held'],[])
        self.history[2]['statistics_valid']=True
        self.assertEqual(self.rows({})[0]['g_interval']['points'],['install0','history2'])

    def test_equal_reads_with_classification_ahead_split_both_intervals(self):
        for side in ('first','last'):
            self.history[1][side]['other']+=1
        intervals=member_intervals(self.pair)
        self.assertEqual(intervals['barriers']['history1']['classified'],45)
        self.assertEqual([r['begin'] for r in intervals['ranges']],[51,52])
        self.assertIsNone(self.rows({})[0]['g_interval'])

    def test_changed_owner_schedule_order_and_endpoints(self):
        for obj,key in ((self.pair['binding'],'g_generation'),(self.pair['binding'],'instant'),
                        (self.history[0],'end_us'),(self.history[1]['last'],'other'),
                        (self.pair['member_counters']['points'][0],'event')):
            old=obj[key]
            with self.subTest(key=key),self.assertRaises(ValueError):
                obj[key]=999999
                member_intervals(self.pair)
            obj[key]=old

    def test_crossed_role_or_load(self):
        with self.assertRaises(ValueError):
            self.rows({46:[dict(ticket=3)]})
        for key in ('event_if_fit_holds','direction_if_fit_holds','tx_sn'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.t['comparison'][key]+=1
                self.rows({})
            self.t['comparison'][key]-=1
        self.g['with_holes']=False
        with self.assertRaises(ValueError):
            self.rows({})


class CcmRetirementChannels(unittest.TestCase):
    def setUp(self):
        self.load = dict(ticket=60, event=74, retire_event=75, pd=7984)
        self.retire = dict(self.load, r8=0xa4, retire_index_match=True)
        self.row = dict(event_if_fit_holds=75, mhz=2440, opaque_sha256='digest',
                        senders_data_only=['G'], senders_with_rx1_empty=['G'],
                        t_local_tx_brackets=[dict(ticket=60, retired=75),dict(ticket=61, retired=76)],
                        source_packets=[0])
        self.packet = dict(status='crc24', centre_mhz=2440, opaque_sha256='digest', header28=1)

    def frequencies(self):
        return retirement_frequencies(dict(complete=True,programmed=[self.load]),
                                      dict(complete=True,rows=[self.retire]))

    def check(self):
        return bin_conflicts(dict(rows=[self.row]), dict(packets=[self.packet]), self.frequencies())

    def test_unique_bin_can_select_the_opposite_direction(self):
        self.assertEqual(self.frequencies(), {60:2440})
        result = self.check()
        self.assertEqual(result['counterexamples'], 1)
        self.assertEqual(result['rows'][0]['tickets_ending_here'], [60])
        self.assertEqual(len(self.row['t_local_tx_brackets']), 2)
        self.assertFalse(result['unique_packet_by_frequency'])
        self.assertIsNone(result['sender_mic'])
        self.assertIsNone(result['receiver_mic'])
        self.row['senders_data_only'] = ['G','T']
        self.assertEqual(self.check()['counterexamples'], 0)

    def test_repeated_view_does_not_become_a_singleton(self):
        radio = dict(packets=[self.packet, self.packet.copy()])
        with self.assertRaises(ValueError):
            bin_conflicts(dict(rows=[self.row]), radio, self.frequencies())
        self.row['source_packets'] = [0,1]
        result = bin_conflicts(dict(rows=[self.row]), radio, self.frequencies())
        self.assertFalse(result['rows'][0]['singleton'])
        self.assertEqual(result['counterexamples'], 0)

    def test_unbound_retirement_or_changed_direction_fails_closed(self):
        for k,v in [('r8',127),('retire_index_match',None),('ticket',61),('event',73),('pd',7100)]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                retirement_frequencies(dict(complete=True,programmed=[self.load]),
                                       dict(complete=True,rows=[dict(self.retire,**{k:v})]))
        for k,v in [('mhz',2444),('opaque_sha256','other'),('senders_with_rx1_empty',['T'])]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                bin_conflicts(dict(rows=[dict(self.row,**{k:v})]),dict(packets=[self.packet]), self.frequencies())


class CcmJoins(unittest.TestCase):
    def setUp(self):
        pair = dict(crypto_algo=1,integr_chk_ind=0,both_enabled=True)
        self.link = dict(suite_t=pair.copy(),member_auth=dict(indication=pair.copy()),
                         fangge_checks=dict(suite_both_ac1=True,suite_binding=True))
        self.points = dict(complete=True,expected='SM4',
                           points=[dict(valid=True,slot=1,first=dict(parent='SM4',child='SM4'))])
        self.ledger = dict(rows=[retired(3,70,5),retired(4,70,6)], first_four=[])
        self.tx = [tx(3,70,1),tx(4,70,2)]

    def test_no_execution_inference(self):
        suite = compare_suite(self.link,self.points,self.points)
        self.assertTrue(suite['checks']['T']['all_expected'])
        self.assertIsNone(suite['sender_mic'])
        self.assertIsNone(suite['receiver_mic'])
        self.assertIsNone(suite['engine_execution'])
        self.assertIsNone(suite['status_8010_is_mic'])

    def test_partial_and_mismatch(self):
        bad = dict(self.points,complete=False)
        self.assertIsNone(compare_suite(self.link,bad,self.points)['checks']['G']['all_expected'])
        self.points['points'][0]['first']['child']='AES'
        self.assertEqual(compare_suite(self.link,bad,self.points)['checks']['T']['mismatched_slots'],[1])
        self.link['suite_t']['crypto_algo']=2
        with self.assertRaises(ValueError):
            compare_suite(self.link,bad,self.points)

    def test_tx_pd_reuse_and_unique_instance(self):
        self.tx[0].update(base=(1<<39)-1,tx_sn=1)
        result = bind_tx(self.tx,self.ledger)
        self.assertEqual([p['ticket'] for p in result],[5,6])
        self.assertEqual(result[0]['count_if_sn_and_sampled_base_apply'],0)
        self.ledger['rows'].append(retired(3,70,7))
        with self.assertRaises(ValueError):
            bind_tx(self.tx,self.ledger)

    def test_tx_first_four_require_control_and_length(self):
        first = dict(ticket=5,event=3,pd=70,length=324,words={'w4':0x7234,'w24':324})
        self.ledger['first_four'] = [first]
        self.assertTrue(bind_tx(self.tx,self.ledger)[0]['local_pd_cross_check'])
        first['words']['w4'] -= 2
        with self.assertRaises(ValueError):
            bind_tx(self.tx,self.ledger)

    def test_brackets_include_old_and_new_programs(self):
        from ccm_evidence import tx_holds
        self.tx[1]['offset'] = self.ledger['rows'][1]['pd'] = 72
        listing = dict(complete=True,programmed=bind_tx(self.tx,self.ledger))
        held = tx_holds(listing,self.tx)
        self.assertEqual([r['txpd'] for r in held[4]],[70,72])
        self.assertEqual([r['ticket'] for r in held[5]],[6])
        self.assertNotIn(6,held)
        for wrong in (dict(listing,complete=False),dict(listing,programmed=[]),
                      dict(listing,programmed=listing['programmed'][::-1])):
            with self.assertRaises(ValueError):
                tx_holds(wrong,self.tx)
        for end in (2,117):
            listing['programmed'][0]['retire_event'] = end
            with self.assertRaises(ValueError):
                tx_holds(listing,self.tx)

    def test_rx_retains_rejection_and_no_count(self):
        result, missing = bind_rx([rx(0,0x80d0), rx(1,0x8088)], radio_track())
        self.assertEqual(missing,[2])
        self.assertEqual([r['signature'] for r in result],[0x8010,0x8008])
        self.assertIsNone(result[0]['actual_count'])
        self.assertIsNone(result[0]['peer_tx_sn'])

    def test_rx_cannot_overwrite_event(self):
        for rows in ([rx(1,0x8090)], [rx(0,0x8090)]*2, [rx(65535,0x8000)]):
            with self.assertRaises(ValueError):
                bind_rx(rows,radio_track())

    def test_partial_error_coverage(self):
        tracks = dict(complete=True,tx=dict(rows=self.tx,overflow=0),
                      rx=dict(rows=[rx(0,0x80d0)],overflow=0))
        result = packet_coverage(dict(algorithm='SM4'),tracks,dict(self.ledger,loads=2,track=radio_track()))
        self.assertFalse(result['complete'])
        self.assertEqual(result['rx_signatures'],{'0x8010':1})
        self.assertEqual(result['unobserved_rx'],[1,2])
        self.assertIsNone(result['rx_to_rf'])


class LocalTxGuard(unittest.TestCase):
    def setUp(self):
        self.coverage = dict(complete=True, unobserved_rx=[],
            programmed=[dict(event=4, ticket=89), dict(event=6, ticket=94)],
            rx_events=[dict(event=n, pd=12308, signature=0x8010, length=324) for n in (4, 5, 7)])

    def test_group_is_not_a_ticket_and_last_group_can_be_uncovered(self):
        from ccm_evidence import tx_guard_events
        self.coverage['rx_events'][1]['signature'] = 0x8008
        rows = tx_guard_events(self.coverage)
        self.assertEqual([(r['same_group_ticket'], r['next_group_ticket']) for r in rows],
                         [(89, None), (None, 94), (None, None)])
        self.assertEqual([r['signature'] for r in rows], [0x8010, 0x8008, 0x8010])

    def test_guard_needs_ordered_tracks_and_unique_tickets(self):
        from copy import deepcopy
        from ccm_evidence import tx_guard_events
        for change in (dict(complete=False), dict(unobserved_rx=[12]), dict(programmed=[])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                tx_guard_events(dict(self.coverage, **change))
        for stream, field, value in (('programmed','ticket',89), ('programmed','event',4),
                                     ('rx_events','event',0), ('rx_events','event',65536),
                                     ('rx_events','signature',0x8000), ('rx_events','length',0)):
            case = deepcopy(self.coverage)
            case[stream][1][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                tx_guard_events(case)

    def test_guard_cut_in_real_linked_control_flow(self):
        import subprocess
        from ccm_evidence import BASE, _check_tx_guard
        from observe_309 import CCM_DUAL_BUILD
        from prepare_overlay import TOOL
        from wake_budget_evidence import _body
        image = BASE/CCM_DUAL_BUILD/'ws63-audio.elf'
        objdump = TOOL/'riscv32-linux-musl-objdump'
        if not image.is_file() or not objdump.is_file():
            self.skipTest('CDC1 archive or target disassembler not installed')
        asm = subprocess.check_output([objdump, '-d', '--start-address=0x28eb50',
                                       '--stop-address=0x28fff0', image], text=True)
        gate = _body(asm, 'security_ok')
        flow = _body(asm, 'evt_task_gle_iob_prog_hci_data')
        _check_tx_guard(gate, flow)
        with self.assertRaises(ValueError):
            _check_tx_guard([i for i in gate if i[0] != 0x28eb5e], flow)
        # Mutate decoded test rows only, never an ELF or a live path.
        for source, destination in ((0x28ffce, 0x28fe7c), (0x28fc1e, 0x28fe7c),
                                    (0x28ffce, 0x28ffca)):
            bad = [(pc,'j',f'{destination:x} <fixture>') if pc == source else (pc,op,arg)
                   for pc,op,arg in flow]
            with self.subTest(source=source, destination=destination), self.assertRaises(ValueError):
                _check_tx_guard(gate, bad)

    def test_transmit_and_receive_have_separate_getters_for_both_algorithms(self):
        from ccm_evidence import BASE, CCM_DUAL_TRIAL, ccm
        rom = BASE/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin'
        app = BASE/CCM_DUAL_TRIAL/'readback309/application.bin'
        if not rom.is_file() or not app.is_file():
            self.skipTest('309 ROM and application readback required')
        body = rom.read_bytes()
        table = app.read_bytes()[0x19f8:0x19f8+48]
        controls = ccm.ws63_mic_controls(body, table)
        for direction, bit in (('tx', 11), ('rx', 10)):
            self.assertEqual({k: v['bit'] for k,v in controls[direction]['getters'].items()},
                             dict(AES=bit, SM4=bit))
        with self.assertRaises(ValueError):
            ccm.ws63_mic_controls(body, table[24:] + table[:24])
        with self.assertRaises(ValueError):
            ccm.ws63_mic_controls(body[:-1], table)


class Rejection(unittest.TestCase):
    def test_down_and_retirement_never_assign_per_packet_causes(self):
        from ccm_evidence import non_packet_status
        owner = (21, 13, 0, 7)
        binding = dict(g_generation=6,g_connection=1,external_set=8,member_slot=0,
                       label=0,g_handle=162,g_local_group=0,t_acb=0)
        tail = dict(generation=6,conn=1,set=8,slot=0,member_handle=162,group_handle=0,
                    consistent=True,checks=dict(native_down=True),down_count=1,down_reason=16)
        raw = (b'[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\n'
               b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=17 irq=0\n'
               b'[AUDIOCTRL] QUERY_RESPONDER_END version=2 generation=21 conn=0 down=1 reason=17 '
               b'auth_events=1 auth_status=0 foreign=0 irq=0\n'
               b'[AUDIOCTRL] CHILD_CRYPTO_RETIRED result=0 generation=21 epoch=13 acb=0 iob=7 role=1 '
               b'retired=1 live_failures=1 first_live_failure=-9 saturated=0 irq=0\n'
               b'[AUDIOCTRL] CHILD_CRYPTO_FAILURE version=1 result=0 generation=21 epoch=13 failures=1 '
               b'first=-9 reason=20 origin_at_first=1 final_origin=1 first_us=1 first_irq=1 '
               b'scope=first-local-rejection-not-MIC-or-air irq=0\n')
        def check(data=raw, **updates):
            return non_packet_status(dict(binding=binding,credit_tail=dict(tail,**updates)),data,owner)
        status = check()
        self.assertEqual(status['g_member_down']['reason'],16)
        self.assertTrue(status['t_parent_down']['local'])
        self.assertTrue(status['t_local_check']['first_reason_is_live_parent'])
        # Even a connection reason of 0x1b has no per-descriptor identity.
        other = check(raw.replace(b'reason=17',b'reason=27'),down_reason=27)
        self.assertIsNone(other['t_parent_down']['local'])
        for r in (status,other):
            for k in ('independent_sender_mic','independent_receiver_match','exclusive_rxpd_reason'):
                self.assertIsNone(r[k])
        for data in (raw+raw,raw.replace(b'id=0 state=2',b'id=1 state=2'),
                     raw.replace(b'reason=17',b'reason=27',1),raw.replace(b'iob=7',b'iob=6'),
                     raw.replace(b'epoch=13',b'epoch=1'),raw.replace(b'auth_status=0',b'auth_status=1')):
            with self.assertRaises(ValueError):
                check(data)
        for update in (dict(member_handle=161),dict(generation=21),dict(checks={'native_down':False})):
            with self.assertRaises(ValueError):
                check(**update)

    def test_cdc1_counters_leave_distinct_histories(self):
        from ccm_evidence import BASE, CCM_DUAL_TRIAL, counter_limits, media
        from audit_iob_install import SDK
        if not (BASE/CCM_DUAL_TRIAL/'SHA256SUMS').exists() or not SDK.is_dir():
            self.skipTest('CDC1 archive and matching SDK not installed')
        pair = media.review(BASE/CCM_DUAL_TRIAL)
        rows = [tx(i, 7100, n) for n, i in enumerate((15, 26, 33, 51, 110), 1)]
        packets = dict(tx=dict(complete=True, rows=rows))
        proof = counter_limits(pair, packets)
        self.assertEqual([v['records_at_33'] for v in proof['counterexamples']], [1,0])
        self.assertEqual([v.get('points') for v in proof['neighbors']], [[0,1],[1,2],[2,3],None,None])
        self.assertTrue(all(v['inferred_class'] is None for v in proof['neighbors']))
        self.assertIsNone(proof['mic_verdict'])
        self.assertEqual(proof['actual_pd_links'], 0)
        middle = pair['member_counters']['points'][1]
        middle['first']['other'] -= 1
        with self.assertRaises(ValueError):
            counter_limits(pair, packets)

    def test_rejects_preserve_mask_ambiguity(self):
        from ccm_evidence import shared_errors
        def sample(event, status, signature):
            return dict(event=event, valid=True, rx_rejected=True, status=status,
                        signature=signature, length=324)
        rows = [sample(52, 0x8090, 0x8010), sample(53, 0x80d0, 0x8010),
                sample(73, 0x80c8, 0x8008)]
        site = dict(shared_mask=0x3b3f)
        self.assertEqual(shared_errors(dict(rows=rows), site), {'0x8010':[52,53], '0x8008':[73]})
        for invalid in (dict(status=0x8011, signature=0x8011), dict(status=0x80),
                        dict(status=16), dict(signature=0x8008), dict(length=0)):
            with self.assertRaises(ValueError):
                shared_errors(dict(rows=[dict(rows[0], **invalid)]), site)

    def test_unpinned_image_and_missing_library_are_not_evidence(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ccm_evidence import status_libraries, status_sites
        with self.assertRaises(ValueError):
            status_sites(bytes(512))
        with TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                status_libraries(Path(root))

    def test_first_status_reread_projection_and_reject_signature_are_separate(self):
        from ccm_evidence import rx_word_review
        from ccm_selector import follower_packets
        from test_ccm_selector_packets import packet, sample
        desc = [packet(0, i) for i in (1, 2, 3)]
        desc[1][6], desc[2][6] = 0x80d0, 0x80c8
        rx = follower_packets(sample([packet(1, 1)], desc))['rx']
        sites = dict(shared_mask=0x3b3f)
        rows = rx_word_review(rx, sites)
        self.assertEqual([(r['raw_status'], r['reject_bits'], r['record_if_unchanged'],
                           r['observed_signature'], r['events']) for r in rows],
                         [(0x8090, 16, 16, 0x8010, [10]), (0x80c8, 8, 72, 0x8008, [12]),
                          (0x80d0, 16, 80, 0x8010, [11])])
        for changed in (dict(complete=False), dict(count=2), dict(repeated_events=1),
                        dict(overflow=1), dict(rows=rx['rows'][::-1])):
            with self.assertRaises(ValueError):
                rx_word_review(dict(rx, **changed), sites)
        # Same DONE and error signature, different raw word.
        rx['rows'][1]['words'][6] = 0x8090
        with self.assertRaises(ValueError):
            rx_word_review(rx, sites)

    def test_local_linked_rejection(self):
        from ccm_evidence import BASE, status_sites, rx_path_review
        from observe_309 import CCM_DUAL_BUILD
        from ccm_selector import follower_packets
        from test_ccm_selector_packets import packet, sample
        from unittest.mock import patch
        image = BASE/CCM_DUAL_BUILD/'ws63-audio.elf'
        if not image.exists():
            self.skipTest('CDC1 archive not installed')
        report = status_sites(image.read_bytes())
        self.assertEqual(report['shared_mask'], 0x3b3f)
        self.assertNotEqual(report['bit0_counter_offset'], report['shared_counter_offset'])
        self.assertIsNone(report['dedicated_bit4_reason'])
        inputs = dict(rx_control=dict(sites=report),
                      packets=follower_packets(sample([packet(1, 1)], [packet(0, 1)])))
        proof = rx_path_review(inputs)
        self.assertIsNone(proof['mic_verdict'])
        self.assertFalse(proof['firmware_reread_observed'])
        self.assertFalse(proof['iob_bit4_to_env_proven'])
        with patch('stack_audit.instructions', return_value=[]), self.assertRaises(ValueError):
            rx_path_review(inputs)


class Availability(unittest.TestCase):
    def test_dispatch_must_be_unique_and_at_the_readback_offset(self):
        from unittest.mock import patch
        import ccm_selector as selector
        table = bytes(range(48))
        flash = bytes(0x19f8)+table
        with patch.object(selector, 'allocated_bytes', return_value=table) as read:
            self.assertEqual(selector.current_table(b'elf', flash), table)
            read.assert_called_once_with(b'elf', 0x1802b8, 48)
            for bad in (flash+table, flash[:-1], flash[1:], bytes(0x19f8)+table[::-1]):
                with self.assertRaises(ValueError):
                    selector.current_table(b'elf', bad)

    def test_current_receiver_suffix_and_conditional_branches(self):
        from ccm_evidence import BASE
        import ccm_selector as selector
        archive = BASE/'hi3372-ccm-select-20261216/checked/application.elf'
        previous = BASE/'hi3372-member-auth-20261214/checked/application.elf'
        if not archive.exists() or not previous.exists():
            self.skipTest('application pair not installed')
        current, old = archive.read_bytes(), previous.read_bytes()
        proof = selector._current_host(current, old)
        self.assertEqual(proof['calls'], {'0x7012de08':'0x7011fb7c','0x7012de24':'0x7012dcca'})
        self.assertTrue(proof['status_and_callback_suffix_equal'])
        self.assertTrue(proof['changed_offsets'])
        with self.assertRaises(ValueError):
            selector._current_host(old, current)


class Air(unittest.TestCase):
    def setUp(self):
        self.p = dict(status='crc24',crc24={'installed':True},kind=0,empty=0,tx=0,rx=0,
                      flow=0,async_flag=0,reserved=0,length=324,header28=324 << 17,
                      seed=90,start=1000,span=dict(opaque_start=1736,crc24_start=22472,end=22664))
        self.s = dict(role='G',event=19,seed=90,start=1000)

    def test_no_local_program_does_not_discard_a_t_hypothesis(self):
        from ccm_evidence import a3_ranges, packet_windows
        self.p['opaque_sha256']='opaque'
        rows = dict(tx=dict(rows=[tx(16,70,1)]),rx=dict(rows=[dict(rx(19,0x80d0),signature=0x8010)]))
        coverage = dict(complete=True,programmed=bind_tx(rows['tx']['rows'],dict(
            first_four=[],rows=[retired(16,70,1)])))
        options = [[(19,'G',2446),(19,'T',2446)]]
        model = dict(supported=options, rx1=dict(supported=options))
        gaps = dict(trial='test',seal='original',iq_sha256='iq',air_sha256='air',model=model,
                    both_phases_direct_and_folded_agree=True)
        radio = dict(instrument=dict(sha256='iq'),packets=[self.p])
        sample = dict(conditional=dict(event_if_fit_holds=19),model_mhz=2446,source_packets=[0],
                      spans=[a3_ranges(self.p)],scans=[1000,1000],g_task_same_event=[])
        result = dict(window='test',seal='original',intervals=dict(agreed=True,rows=[sample]),
                      member={},owner=[],selectors={},packets=rows,coverage=coverage)
        r, = packet_windows(result,radio,gaps)['rows']
        self.assertEqual(r['t_local_tx_brackets'],[])
        self.assertEqual(r['senders_with_rx1_empty'],['G','T'])
        self.assertEqual(r['t_rxpd_at_label'],[dict(rxpd=720,base=19,raw_length=324,child='SM4',
                                                      status='0x80d0',signature='0x8010')])
        self.assertFalse(r['unique_pair'])
        for k in ('sender_mic','receiver_mic','actual_direction','actual_payload_count','actual_g_pd'):
            self.assertIsNone(r[k])
        for changed in (dict(gaps,seal='different'),dict(gaps,iq_sha256='other'),
                        dict(gaps,model=dict(model,rx1=dict(supported=[[(20,'G',2446)]])))):
            with self.assertRaises(ValueError):
                packet_windows(result,radio,changed)
        sample['scans'][1] += 1
        with self.assertRaises(ValueError):
            packet_windows(result,radio,gaps)

    def test_ft1_bounds(self):
        from ccm_evidence import a3_ranges
        self.assertEqual(a3_ranges(self.p)['if_mic4']['tag_scans'],[22216,22472])
        self.p['span']['end'] -= 8
        with self.assertRaises(ValueError):
            a3_ranges(self.p)
        self.p['length'] -= 1
        with self.assertRaises(ValueError):
            a3_ranges(self.p)

    def test_t_rx_never_explains_t_tx(self):
        from ccm_evidence import local_candidate
        rows = dict(tx=dict(rows=[tx(19,1700,1)]),rx=dict(rows=[rx(19,0x8090)]))
        r = local_candidate(self.s,self.p,rows)
        self.assertEqual(r['direction_if_fit_holds'],1)
        self.assertEqual(r['t_rows'][0]['status'],'0x8090')
        self.assertIsNone(r['t_rows'][0]['tx_sn_matches'])
        r = local_candidate(dict(self.s,role='T'),self.p,rows)
        self.assertEqual(r['direction_if_fit_holds'],0)
        self.assertTrue(r['t_rows'][0]['tx_sn_matches'])
        self.assertIsNone(r['g_pd'])
        self.assertFalse(r['unique_pair'])
        self.assertIsNone(r['actual_count'])

    def test_schedule_is_conditional(self):
        from ccm_evidence import compare_air
        result = dict(window='test',seal='seal',plan='plan',uart='uart',
                      packets=dict(tx=dict(rows=[]),rx=dict(rows=[rx(19,0x8090)])))
        self.p['centre_mhz']=2442
        match = dict(scan=1000,end=22664,bin_mhz=2442,crc24=self.p['crc24'],
                     held_out_match=True,ordered_folded=[[19,'G',2442],[19,'T',2442]],
                     conditional=dict(event=19,model_role='G'),a3=dict(tx=0,rx=0,length=324))
        rf = dict(trial='test',seal='seal',plan_sha256='plan',instrument=dict(raw_uart_sha256='uart'),
                  packets=[self.p],conditional_slots=[self.s],packet_matrix=dict(packets=[match]))
        evidence = compare_air(rf,result)
        self.assertEqual(evidence['matched_tx_rf_rx'],0)
        self.assertEqual(evidence['rows'][0]['ordered_candidates'],2)
        self.assertIsNone(evidence['sender_mic'])
        rf['conditional_slots']=[]
        self.assertIsNone(compare_air(rf,result)['rows'][0]['conditional'])
        rf['seal']='changed'
        with self.assertRaises(ValueError):
            compare_air(rf,result)

    def test_interval_is_still_conditional_and_bound_to_its_trial(self):
        from ccm_evidence import compare_endpoints
        self.p['centre_mhz']=2442
        point = dict(event=19,role='G',seed=90,scan=1000,mhz=2442,held_out_match=True)
        sample = dict(source_packets=[0],earliest=point,latest=point.copy(),full_word_checks=1,
                      observation_only=True,actual_sender=None,hardware_join=False,ordered_folded=[1,2])
        spans = dict(trial='test',seal='seal',plan_sha256='plan',sync=123,iq_sha256='iq',
                     agreement=True,groups=[sample])
        rf = dict(instrument=dict(sha256='iq'),identity=dict(sync=123),packets=[self.p])
        result = dict(window='test',seal='seal',plan='plan',packets=dict(rx=dict(rows=[rx(19,0x80d0)])),
                      g=dict(points=[]))
        row, = compare_endpoints(rf,spans,result)['rows']
        self.assertEqual(row['spans'][0]['if_mic4']['protected_octets'],320)
        self.assertFalse(row['conditional']['unique_pair'])
        self.assertEqual(row['conditional']['t_rows'][0]['status'],'0x80d0')
        self.assertIsNone(row['conditional']['actual_count'])
        for altered in (dict(spans,sync=1),dict(spans,groups=[]),dict(spans,iq_sha256='other'),
                        dict(spans,groups=[dict(sample,latest=dict(point,event=20))]),
                        dict(spans,groups=[dict(sample,hardware_join=True)])):
            with self.assertRaises(ValueError):
                compare_endpoints(rf,altered,result)
        self.assertEqual(compare_endpoints(rf,dict(spans,agreement=False),result)['rows'],[])

    def test_full_39_bit_base_survives_event_aliases(self):
        self.tx = [dict(tx(3,70,1),base=65539)]
        streams = dict(complete=False,tx=dict(rows=self.tx,overflow=0),rx=dict(rows=[],overflow=0))
        t = dict(loads=1,rows=[retired(3,70,5)],first_four=[],track=radio_track())
        h = packet_coverage(dict(algorithm='SM4'),streams,t)
        self.assertEqual(h['histogram']['tx']['base_delta'],{65536:1})
        self.assertFalse(h['complete'])
