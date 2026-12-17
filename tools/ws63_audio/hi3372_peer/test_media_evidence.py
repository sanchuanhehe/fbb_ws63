import copy
import json
import struct
import unittest

import media_evidence as m
from observe_3372 import ARTIFACTS, HOST_CANCEL_TRIAL, GROUP_INSTALL_TRIAL, LINK_CHECK_TRIAL


class TxRetireEvidence(unittest.TestCase):
    def test_ccm_dual_only_uses_its_own_installation_and_45_records(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import observe_309 as t
        import observe_3372 as g
        from iob_control_evidence import sha
        plan = t.ccm_dual_plan()
        release = g.CCM_SELECTOR_RELEASE
        self.assertEqual(len(g.records_for(release.layout)), 45)
        self.assertIn('ccm-selector', dict(g.records_for(release.layout)))
        self.assertIn(plan['signed'], g.HOST_FIXED_IMAGES)
        self.assertIn(plan['signed'], g.HOST_OWNER_IMAGES)
        with tempfile.TemporaryDirectory() as tmp, patch.object(g, 'ARTIFACTS', Path(tmp)):
            root = Path(tmp)/t.CCM_DUAL_TRIAL
            out, start = root/'observed-3372', root/'hi3372-boot-records'
            for folder in (out, start, root/'observe', root/'flash309', root/'passive-transition'):
                folder.mkdir(parents=True)
            plan_bytes = json.dumps(plan).encode()
            boot = b'PEER_STAGE_OK=boot\nserial=' + g.PROBE.encode()+b'\n'
            marker = dict(serial=t.SERIAL, text=t.ANNOUNCE.decode(), uart_offset=0, receipt_monotonic_ns=2)
            gate = dict(window=root.name, stage='before-init', signed=release.signed, flags='ccm-selector-1',
                        plan_sha256=sha(plan_bytes), armed_ns=1)
            receipt = dict(signed=release.signed, boot_rx='cold')
            proof = root/'flash3372'
            info = dict(serial=g.PROBE, marker_seen_ns=3, pmu_launch_ns=4, record_capture_ns=5,
                        marker=marker, boot_exit=0, snapshot_exit=0, vendor_install_boot_sha256=sha(boot))
            other = dict(serial=t.SERIAL, reset_boundary=dict(offset=0))
            for path, value in ((root/'plan.json', plan_bytes), (out/'normal-restart.log', boot),
                                (out/'armed', b'1'), (root/'observe/announce-request.json', marker),
                                (root/'observe-exits.json', dict(ws63=0,fangge=0)), (start/'result.json', receipt)):
                path.write_bytes(value if isinstance(value,bytes) else json.dumps(value).encode())
            def inspect(preflight):
                (out/'tcl-preflight.json').write_text(json.dumps(preflight))
                sums = ''.join(hashlib.sha256(path.read_bytes()).hexdigest()+'  ./'+str(path.relative_to(root))+'\n'
                               for path in root.rglob('*') if path.is_file() and path.name!='SHA256SUMS')
                (root/'SHA256SUMS').write_text(sums)
                with patch.object(m, 'CCM_DUAL_SEAL', sha(sums.encode())):
                    m.cancel_inputs(root, info, other, t.ANNOUNCE, None)
            with patch.object(g, 'service_install', return_value=release) as install, patch.object(
                    g, 'normal_boot', return_value='cold'), patch.object(g, '_ccm_idle') as idle, patch.object(
                    g, '_handoff_witnesses') as records, patch.object(m, 'paired_media',
                    side_effect=ValueError('fixture ends before media')):
                with self.assertRaisesRegex(ValueError, 'unbound ordinary'):
                    inspect(gate | dict(flags='member-auth-1'))
                install.assert_not_called()
                with self.assertRaisesRegex(ValueError, 'fixture ends before media'):
                    inspect(gate)
                install.assert_called_once_with(proof, Path(tmp)/'hi3372-ccm-select-20261216/checked/application.elf')
                idle.assert_called_once_with(start, proof, release.layout, receipt)
                records.assert_called_once_with(out, proof, info, release.layout, 45)

    def test_new_receipt_cannot_borrow_member_clock_seal(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import observe_3372 as peer
        with tempfile.TemporaryDirectory() as tmp, patch.object(peer, 'ARTIFACTS', Path(tmp)):
            for name in (peer.TX_RETIRE_TRIAL, peer.MEMBER_HISTORY_TRIAL):
                trial = peer.ARTIFACTS/name
                trial.mkdir()
                (trial/'SHA256SUMS').write_text("unsealed")
                with self.assertRaisesRegex(ValueError, "unsealed paired trial"):
                    m.cancel_inputs(trial, None, None, None, None)
        self.assertNotIn(m.TX_RETIRE_SEAL,(m.LINK_CHECK_SEAL,m.IV_LAST_SEAL,m.MEMBER_CLOCK_SEAL))

    @unittest.skipUnless((ARTIFACTS/'hi3372-member-clock-result-20261214/paired.json').is_file(),
                         'sealed media archives required')
    def test_original_reports_and_business_exit_unchanged(self):
        import observe_3372 as peer
        trials = [(LINK_CHECK_TRIAL,'hi3372-link-check-audit-20261213'),
                              (peer.IV_LAST_TRIAL,'hi3372-iv-last-result-20261214'),
                              (peer.MEMBER_CLOCK_TRIAL,'hi3372-member-clock-result-20261214')]
        tx = 'hi3372-tx-retire-result-20261214'
        if (ARTIFACTS/tx/'paired.json').is_file():
            trials.append((peer.TX_RETIRE_TRIAL,tx))
        for trial, result in trials:
            report=m.review(ARTIFACTS/trial)
            self.assertEqual((json.dumps(report,indent=2)+'\n').encode(),(ARTIFACTS/result/'paired.json').read_bytes())
            self.assertTrue(report['diagnostic_only'])
            self.assertEqual((ARTIFACTS/result/'paired.exit').read_text().strip(),'1')


class HistoryPair(unittest.TestCase):
    @unittest.skipUnless((ARTIFACTS/'hi3372-member-history-window-20261214/SHA256SUMS').is_file(),
                         'sealed MEMBER_HISTORY archive required')
    def test_real_history_reports_incomplete_coverage(self):
        import observe_3372 as peer
        r=m.review(ARTIFACTS/peer.MEMBER_HISTORY_TRIAL)
        cm, h = r['member_remote_features'], r['member_history']
        self.assertTrue(r['start'] and r['diagnostic_only'] and cm['standard_present'] and h['bound'])
        self.assertFalse(cm['private_valid'] or h['interval_coverage'] or r['normal_release'])
        self.assertIsNone(cm['private_3_20'])
        self.assertEqual((h['used'], h['rejected_other'], h['unresolved_other']), (13,36,13))
        self.assertEqual(h['stored_histogram'], {'0x0010':23})
        self.assertEqual(sum(p['mask_issue']=='event accounting gap' for p in h['points']),5)
        self.assertFalse(r['member_counters']['points'][2]['double_read_equal'])
        self.assertEqual((r['fangge']['callbacks'],r['first_unproven']), (0,'source'))


class MemberRemoteFeatures(unittest.TestCase):
    def decode(self, **changes):
        data = dict(magic=0x31464d43, version=1, size=64, generation=1, conn=0, status=0,
                    standard_us=1 << 34, private_us=(1 << 34) + 1, seen=2, unbound=0,
                    standard=1, private=2, sd=0, pd=0, company=108, subversion=163,
                    cached=1, present=1, valid=1, g=0, t=0, bit=1, nonzero=1, overflow=0)
        data.update(changes)
        raw = struct.pack('<6I2Q8H8B', *data.values())
        return m.member_remote_features(raw, dict(g_generation=1, g_connection=0))

    def test_connection_zero_and_both_orders(self):
        for args in ({}, dict(standard=2, private=1, standard_us=(1 << 34) + 2)):
            r = self.decode(**args)
            self.assertTrue(r['complete'] and r['private_3_20'])
            self.assertIs(r['unicast_t'], False)
            self.assertGreater(r['standard_us'], 1 << 32)

    def test_missing_reports_differ_from_clear_bits(self):
        self.assertFalse(m.member_remote_features(bytes(64), {})['complete'])
        r = self.decode(standard=0, private=0, seen=0, generation=0, conn=0xffffffff,
                        status=0xffffffff, standard_us=0, private_us=0, cached=0, nonzero=0,
                        company=0, subversion=0, present=0, valid=0, bit=0)
        self.assertFalse(r['complete'])
        self.assertIsNone(r['unicast_t'])
        self.assertIsNone(r['private_3_20'])
        self.assertIsNone(self.decode(valid=0, status=9, bit=0)['private_3_20'])
        self.assertIs(self.decode(bit=0)['private_3_20'], False)

    def test_incomplete_keeps_first_observation(self):
        for args in (dict(seen=3, pd=1), dict(seen=3, unbound=1), dict(standard_us=0),
                     dict(cached=0, nonzero=0), dict(seen=65535, overflow=1, pd=65533)):
            r = self.decode(**args)
            self.assertFalse(r['complete'])
            self.assertTrue(r['private_3_20'])

    def test_reject_foreign_or_contradictory_snapshot(self):
        for args in (dict(generation=2), dict(conn=1), dict(present=0), dict(nonzero=0),
                     dict(valid=0), dict(status=9), dict(overflow=1), dict(bit=2),
                     dict(private=1), dict(sd=1), dict(seen=3, pd=1, private=3),
                     dict(seen=4, sd=2, standard=2, private=3), dict(version=2)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.decode(**args)
        with self.assertRaises(ValueError):
            m.member_remote_features(bytes(63), {})


class MemberRate(unittest.TestCase):
    def decode(self, *, reason=0, picked=None, hz=33563, tick=224479, check=224483,
               field=None, value=0, gen=1, clock_gen=1, clock_hz=33563, arm_tick=224479):
        rate=[0xdeaddead,hz,1]
        v=[0x314b434d,1,72,gen,1,32000,hz if picked is None else picked,reason,
           *rate,*rate,tick,check]
        if field is not None:
            v[field]=value
        clock=dict(generation=clock_gen,consistent=True,hz=clock_hz,
                   armed_us=arm_tick*1000000//clock_hz)
        return m.member_rate(struct.pack('<14I2Q',*v),dict(g_generation=1,g_connection=1),clock)

    def test_rate_owner_and_tick_binding(self):
        r=self.decode()
        self.assertTrue(r['complete'])
        self.assertEqual(r['bracket_ticks'],4)
        self.assertFalse(self.decode(clock_gen=2)['complete'])
        self.assertFalse(self.decode(clock_hz=32000)['complete'])
        self.assertFalse(self.decode(arm_tick=224480)['complete'])
        for args in (dict(field=0),dict(field=2),dict(field=4),dict(gen=2),dict(picked=32000)):
            with self.subTest(args=args),self.assertRaises(ValueError):
                self.decode(**args)
        self.assertFalse(m.member_rate(bytes(72),{},None)['complete'])
        with self.assertRaises(ValueError):
            m.member_rate(bytes(71),{},None)

    def test_rejected_arm_cannot_publish_a_rate(self):
        for reason,args in enumerate((dict(field=8),dict(field=13,value=2),
                                      dict(field=12,value=33566),dict(hz=32000),
                                      dict(check=1),dict(check=1<<63)),1):
            with self.subTest(args=args):
                self.assertFalse(self.decode(reason=min(5,reason),picked=0,**args)['complete'])
                with self.assertRaises(ValueError):
                    self.decode(**args)


class GroupInstall(unittest.TestCase):
    def setUp(self):
        self.raw=bytearray(struct.pack('<8I',0x31435349,1,256,1,1,162,4,0))
        for t,n,e in ((11,0,3),(200012,0,23),(400900,1,43),(710900,32,74)):
            self.raw.extend(struct.pack('<2Q5I8H4B',t,t+120,n,e,e,101,102,
                                        e,0,0,e,0,0,0x2f41,0x2f42,0,1,1,0))
        self.binding=dict(g_generation=1,g_connection=1,g_handle=162,external_set=8,member_slot=0)
        self.lead=dict(generation=1,conn=1,member=162,complete=True,begin=10,observed=400211)
        self.fg=dict(generation=1,conn=1,member=162,accepted=77,first_generated=400421,source_end=900070)

    def decode(self):
        return m.group_install_points(bytes(self.raw),self.binding,self.lead,self.fg,102)

    def test_only_installed_relationship_and_local_times(self):
        self.assertEqual(self.decode()['common_relation'],'same_installed_input')
        self.raw[32+53]=2
        self.assertTrue(self.decode()['complete'])
        self.assertIsNone(self.decode()['common_relation'])
        self.lead['observed']=400950
        self.assertFalse(self.decode()['complete'])

    def test_crossed_owner_event_count_and_length(self):
        for offset in (0,4,8,12,16,20,24,28,32+16,32+20,32+24,32+32,32+53,32+54,32+55):
            self.raw[offset]^=1
            with self.subTest(offset=offset),self.assertRaises(ValueError):
                self.decode()
            self.raw[offset]^=1
        self.raw.pop()
        with self.assertRaises(ValueError):
            self.decode()

    def test_no_samples_or_unstable_counter_never_a_match(self):
        self.raw[28]=1
        self.raw[32+53:32+56]=bytes([0,0,9])
        decoded=self.decode()
        self.assertFalse(decoded['complete'])
        self.assertIsNone(decoded['common_relation'])
        self.raw[:]=bytes(256)
        self.assertFalse(self.decode()['complete'])

    @unittest.skipUnless((ARTIFACTS/GROUP_INSTALL_TRIAL/'SHA256SUMS').is_file(), 'requires paired records')
    def test_real_samples_do_not_substitute_for_delivery(self):
        r=m.review(ARTIFACTS/GROUP_INSTALL_TRIAL)
        self.assertEqual(r['group_install']['common_relation'],'same_installed_input')
        self.assertEqual([(p['event'],p['tx_base'],p['rx_base'],p['header'])
                          for p in r['group_install']['points']],[(i,i,i,0) for i in (10,29,48,78)])
        self.assertTrue(r['fangge_checks']['installation_observed'])
        self.assertFalse(r['normal_release'])
        self.assertEqual((r['fangge']['callbacks'],r['ws63']['END'][0]['received']),(0,0))

    @unittest.skipUnless((ARTIFACTS/LINK_CHECK_TRIAL/'SHA256SUMS').is_file(), 'requires paired T link records')
    def test_real_paired_selection_fault_has_no_media_or_normal_release(self):
        from iob_control_evidence import error_length_boundaries, failure_order
        from map_replay import replay
        root=ARTIFACTS/LINK_CHECK_TRIAL
        r=m.review(root)
        link=r['link_setup']
        self.assertTrue(link['complete'] and link['public_words_match'] and link['t_matches_at_samples'])
        self.assertTrue(link['observed_different_relation'])
        self.assertEqual(link['t_parent_offset'],6)
        self.assertEqual([link['record'][k] for k in ('checks','selected','parent','child')],[107]*4)
        for key in ('engine_inputs','mic_result','air_packet','delivery'):
            self.assertIsNone(link[key])
        t=root/'observe'
        offset=json.loads((t/'result.json').read_bytes())['reset_boundary']['offset']
        uart=(t/'23121309.uart.bin').read_bytes()[offset:]
        trace=replay(uart,require_event_track=True,require_rx_stamps=True,vendor_child_map_version=1,
                     vendor_rx_base_version=1,vendor_b2_map_version=1,vendor_tx_pd_version=1)
        self.assertEqual((trace['events'],trace['sync_word']),(115,link['record']['child_sync']))
        self.assertEqual(trace['event_track']['codes'].count('1'),43)
        self.assertNotIn('2',trace['event_track']['codes'])
        lengths=error_length_boundaries(trace['event_track'],trace['event_samples'],327,324)
        self.assertEqual(lengths['descriptor_size'],dict(count=60,first=49,status=0x80c8))
        self.assertEqual(lengths['zero']['count'],12)
        self.assertIsNone(lengths['actual_pdu_length'])
        order=failure_order(uart,trace['identity'])
        self.assertEqual((order['endpoint_fault'],order['live_minus_endpoint_us']),(-8,34217))
        self.assertTrue(r['start'] and r['terminal_loss']['fault_remove'] and r['terminal_loss']['quarantine'])
        self.assertFalse(r['normal_release'])
        self.assertEqual((r['fangge']['callbacks'],r['ws63']['END'][0]['received']),(0,0))
        self.assertEqual(r['ws63']['fault_tx_final']['cancelled_before_dispatch'],1)
        self.assertEqual((r['ws63_pools']['credits'],r['credit_tail']['samples']['after']['credit']),(2,16))


class MemberCounterSamples(unittest.TestCase):
    def setUp(self):
        # Four synthetic AS-task brackets. The second reservation wraps to zero.
        instant = (1 << 30)-2400
        self.binding = dict(g_generation=7, g_connection=1, g_local_group=0, g_handle=162,
                            external_set=8, label=0, member_slot=0, instant=instant, pid='04dd92')
        fg = dict(generation=7, conn=1, member=162, accepted=40, first_generated=400420, source_end=820000)
        lead = dict(generation=7, conn=1, member=162, begin=10, observed=400211, complete=True)
        sync = 0x31c753d6
        install = bytearray(struct.pack('<8I',0x31435349,1,256,7,1,162,4,0))
        self.raw = bytearray()
        for t,accepted,event,rx,events,failed in (
                (11,0,10,       (0,1,0,1,8),     (10,10,0,0,0),0),
                (200012,0,30,   (0,16,1,3,11),   (30,30,0,0,0),0),
                (400900,1,50,   (9,21,3,8,21),   (47,44,2,1,1),2),
                (710900,32,81,  (16,36,4,13,32), (78,75,2,1,1),2)):
            install.extend(struct.pack('<2Q5I8H4B',t,t+120,accepted,event,event,101,sync,
                                       event,0,0,event,0,0,0x2f41,0x2f42,0,1,1,0))
            self.raw.extend(struct.pack('<4I',event,0xdeaddead,33565,1))
            self.raw.extend(2*struct.pack('<2I11H2B',(instant + event*80) % (1 << 30),instant+14,
                                         *rx,*events,320 if rx[0] else 0,0,failed))
        self.group = m.group_install_points(install,self.binding,lead,fg,sync)

    def decode(self, hz=33565):
        return m.member_counter_samples(self.raw,self.group,self.binding,hz)

    def change(self, i, offset, value, fmt='H'):
        for start in (16,48):
            struct.pack_into('<'+fmt,self.raw,80*i+start+offset,value)

    def test_zero_reservation_and_first_observation_are_not_missing_or_a_delta(self):
        result = self.decode()
        self.assertTrue(result['complete'] and result['publication_stable'] and
                        result['publication_matches_selected'])
        a,b,c,d = result['points']
        self.assertIsNone(a['delta'])
        self.assertEqual(a['counts'], dict(clean_nonempty=0, clean_empty=8, rejected=2, classified=10))
        self.assertEqual((b['first']['scheduled'],b['event_advance'],b['scheduled_ticks']),(0,20,1600))
        self.assertEqual((b['delta']['clean_empty'],b['delta']['clean_nonempty']),(3,0))
        self.assertEqual(c['delta'],dict(clean_nonempty=9,clean_empty=1,clean=10,bit0=5,bit5=2,other=5,
                                        rejected=10,classified=20,starts=17,code9=14,code67=2,removed=1,
                                        code8=1,insert_failed=2,advance_residual=0))
        self.assertEqual((d['delta']['clean_nonempty'],d['first']['last_nonzero']),(7,320))
        self.change(3,22,3)  # +200 is counted before its state guard.
        self.assertEqual(self.decode()['points'][3]['delta']['advance_residual'],-1)

    def test_structural_errors_and_foreign_binding(self):
        for raw in (self.raw[:-1],self.raw+b'x'):
            with self.assertRaises(ValueError):
                m.member_counter_samples(raw,self.group,self.binding,33565)
        for k,v in (('g_generation',0),('g_connection',True),('g_local_group',1),('g_handle',161),
                    ('external_set',9),('label',1),('member_slot',1),('instant',1<<30),('pid','xyz')):
            with self.subTest(key=k), self.assertRaises(ValueError):
                m.member_counter_samples(self.raw,self.group,dict(self.binding,**{k:v}),33565)
        self.binding['pid'] = '04dd93'
        self.assertFalse(any(p['bound'] for p in self.decode()['points']))

    def test_bad_bracket_does_not_bridge_or_erase_other_points(self):
        for change in (dict(valid=False),dict(event=31),dict(point=0),dict(accepted=1)):
            old = self.group['points'][1]
            self.group['points'][1] = dict(old,**change)
            r = self.decode()
            self.assertFalse(r['complete'])
            a,b,c,d = r['points']
            self.assertFalse(b['bound'])
            self.assertIsNone(b['counts'])
            self.assertIsNone(b['delta'])
            self.assertIsNone(c['delta'])
            self.assertEqual(d['delta']['clean_nonempty'],7)
            self.group['points'][1] = old
        self.group = dict(complete=False,points=self.group['points'][:2])
        self.raw[160:] = bytes(160)
        r = self.decode()
        self.assertIsNone(r['publication_stable'])
        self.assertTrue(r['points'][1]['delta'])
        self.assertFalse(r['points'][2]['statistics_valid'])
        self.group['points'].clear()
        self.raw[:] = bytes(320)
        self.assertTrue(all(p['counts'] is None for p in self.decode()['points']))

    def test_double_read_disagreements_keep_both_copies_and_independent_clock(self):
        for offset in range(32):
            self.raw[80+48+offset] ^= 1
            r = self.decode()
            with self.subTest(offset=offset):
                self.assertTrue(r['publication_matches_selected'])
                self.assertFalse(r['complete'])
                a,b,c,d = r['points']
                self.assertNotEqual(b['first'],b['last'])
                self.assertFalse(b['statistics_valid'])
                self.assertIsNone(b['delta'])
                self.assertIsNone(c['delta'])
                self.assertTrue(d['delta'])
            self.raw[80+48+offset] ^= 1

    def test_event_wrap_and_unordered_or_reconfigured_intervals(self):
        p = self.group['points'][0]
        p['event'] = 0xfffffffe
        struct.pack_into('<I',self.raw,0,p['event'])
        self.change(0,0,(self.binding['instant']-160) % (1<<30),'I')
        b = self.decode()['points'][1]
        self.assertEqual((b['event_advance'],b['scheduled_ticks']),(32,2560))
        self.assertEqual(b['delta']['advance_residual'],12)
        for change in (dict(parent_sync=103),dict(end_us=200013),dict(header=2)):
            saved = p.copy()
            p.update(change)
            a,b,c,d = self.decode()['points']
            self.assertTrue(b['statistics_valid'])
            self.assertIsNone(b['delta'])
            self.assertTrue(c['delta'])
            p.update(saved)
        self.binding['instant'] += 1
        self.assertTrue(all(p['counts'] is None for p in self.decode()['points']))

    def test_clear_restarts_only_the_affected_interval(self):
        for i in (2,3):
            self.change(i,4,1455,'I')
        a,b,c,d = self.decode()['points']
        self.assertTrue(b['delta'])
        self.assertIsNone(c['delta'])
        self.assertEqual(c['delta_issue'],'changed statistics window')
        self.assertEqual(c['counts']['clean_nonempty'],9)
        self.assertEqual(d['delta']['clean_nonempty'],7)

    def test_schedule_window_and_counter_discontinuities(self):
        original = self.raw[:]
        for off,value,fmt in ((0,1,'I'),(0,1<<30,'I'),(4,0,'I'),(4,1<<30,'I'),(4,1234,'I'),
                              (8,22,'H'),(12,9,'H'),(28,0,'H'),(28,65535,'H'),(30,1,'B'),
                              (10,15,'H'),(12,0,'H'),(14,4,'H'),(16,19,'H'),(18,29,'H')):
            with self.subTest(offset=off,value=value):
                self.raw[:] = original
                self.change(2,off,value,fmt)
                r = self.decode()
                self.assertFalse(r['complete'])
                self.assertIsNone(r['points'][2]['delta'])
                self.assertEqual(r['points'][2]['event_advance'],20)
                self.assertEqual(r['points'][2]['schedule_match'],off!=0)
                self.assertTrue(r['points'][1]['delta'])
        self.raw[:] = original
        self.change(3,31,1,'B')  # Do not unwrap an ambiguous +426 decrease.
        self.assertIsNone(self.decode()['points'][3]['delta'])
        self.raw[:] = original
        self.change(3,8,9)
        self.change(3,28,300)
        self.assertIsNone(self.decode()['points'][3]['delta'])

    def test_clock_change_missing_publication_and_unknown_selection_do_not_erase_rx(self):
        for offset,value,stable,match in ((4,0,None,None),(12,2,None,None),(8,0,None,None),
                                          (8,33566,False,False)):
            saved = self.raw[:]
            struct.pack_into('<I',self.raw,80+offset,value)
            r = self.decode()
            self.assertFalse(r['complete'])
            self.assertIs(r['publication_stable'],stable)
            self.assertIs(r['publication_matches_selected'],match)
            self.assertEqual(r['points'][2]['delta']['clean_nonempty'],9)
            self.raw[:] = saved
        self.assertFalse(self.decode(33566)['publication_matches_selected'])
        for hz in (None,0,True,33184,34162):
            self.assertIsNone(self.decode(hz)['publication_matches_selected'])
        struct.pack_into('<I',self.raw,88,33566)
        self.raw[240:] = bytes(80)
        partial = self.decode()
        self.assertIs(partial['publication_matches_selected'],False)
        self.assertIs(partial['publication_stable'],False)
        self.assertIsNone(partial['points'][3]['double_read_equal'])


@unittest.skipUnless((ARTIFACTS/'hi3372-rx-reject-window-20261213/SHA256SUMS').is_file(),
                     'requires the original rejection receipts')
class TerminalLoss(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from rx_reject import review
        cls.reject = review()['fangge']

    def test_single_local_return_cannot_repair_the_prior_failure(self):
        fg = copy.deepcopy(self.reject)
        result = m.terminal_loss(fg, {})
        self.assertEqual(result['disposition'], 'post_down_local_cancel')
        self.assertEqual(result['local_psn'], 30)
        self.assertTrue(result['a4_reconciled'])
        self.assertFalse(result['fault_remove'])
        self.assertFalse(fg['loss']['reconciled'])
        self.assertFalse(fg['completed']['balanced'])
        self.assertEqual(fg,self.reject)

    def test_reject_incomplete_cancel_and_wrong_credit(self):
        for section,key,value in [('dispatch','first_flags',3),('dispatch','down_at_return',0),
                                  ('dispatch','first_psn',29),('dispatch','first_pending',1),
                                  ('dispatch','host_calls',11),('handoff','late',[0])]:
            fg = copy.deepcopy(self.reject)
            fg[section][key] = value
            with self.subTest(key=key):
                self.assertEqual(m.terminal_loss(fg,{})['disposition'],'unknown')
        for section,key,value in [('completed','raw_total',12),('loss','returned',8),('loss','first_bad',1)]:
            fg = copy.deepcopy(self.reject)
            fg[section][key] = value
            with self.subTest(key=key):
                self.assertFalse(m.terminal_loss(fg,{})['a4_reconciled'])

    @unittest.skipUnless((ARTIFACTS/HOST_CANCEL_TRIAL/'SHA256SUMS').is_file(), 'needs paired ordinary boot')
    def test_complete_a4_fault_does_not_exercise_terminal_drop(self):
        v = m.review(ARTIFACTS/HOST_CANCEL_TRIAL)
        q = v['terminal_loss']
        self.assertEqual(q['disposition'],'not_exercised')
        self.assertIsNone(q['local_psn'])
        self.assertTrue(q['fault_remove'] and q['a4_reconciled'] and q['quarantine'])
        self.assertTrue(v['controller']['fault_remove_receipts'])
        self.assertFalse(v['normal_release'] or v['fangge_checks']['callbacks'] or v['ws63_checks']['callbacks'])
        self.assertEqual(v['media_completions']['raw_total'],94)
        self.assertEqual(v['ws63']['TX_LEDGER'][0]['returned'],99)
        self.assertFalse(v['ws63_checks']['pools'])
        self.assertEqual(v['ws63_pools']['credits'],2)


class TxPdSelection(unittest.TestCase):
    def setUp(self):
        lines = ['[AUDIOCTRL] SERVICE_CHANNEL_READY generation=8 epoch=5 role=1 handle=1 tx=1 rx=1 irq=0',
                 '[AUDIOPCM] QUERY_START_SCOPE parent=8 stream=3 open=5 overflow=0 irq=0',
                 '[AUDIOPCM] TX_STARTUP_SCOPE parent=8 generation=3 count=4 irq=0']
        for i in range(4):
            index = i % 2
            pd, f = 512 + index * 28, 1028 + index * 1532
            event = (65534+i) % 65536
            t = i * 10
            common = f'slot={i} ticket={11+i}'
            source = f'slot={i} generation=3 source_generation=3 ticket={11+i} valid=1'
            rows = [
                f'TX_PD slot={i} parent=8 source=3 ticket={11+i} handle=1 index={index} pd={pd} p0={f-2} f={f} armed=1 prog4={f} prog8=128 prog24=324',
                f'TX_HEAD {common} observed=1 cb={event} event={event} result=0 head={pd} end={pd} sed26=0 sed100=26 sed156=13',
                f'TX_WORDS {common} w4={f} w8=128 w10=0 w18=0 w22=0 w24=324 retire_event={(event+1)%65536} r8=128 r10=128 pc=1234 ctx=0',
                f'TX_STARTUP slot={i} parent=8 generation=3 ticket={11+i} bytes=320 raw=1 packet={event+1} wire={event} event={event} submitted_us={t+11} programmed_us={t+13} returned_us={t+24} collected_us={t+25} result=-14',
                f'TX_ORIGIN {source} generated_us={t+9} deadline_us=200 submitted_us={t+11} programmed_us={t+13}',
                f'TX_ACCEPT {source} copy_begin_us={t+10} before_us={t+11} after_us={t+12} deadline_us=200 bytes=320']
            lines.extend('[AUDIOPCM] ' + row + ' irq=0' for row in rows)
        self.raw = ('\r\n'.join(lines)+'\r\n').encode()

    def test_bound_selection_is_never_an_ack(self):
        r = m.tx_pd_startup(self.raw)
        self.assertTrue(r['complete'] and r['selected'])
        self.assertEqual([x['retire_delta'] for x in r['samples']], [1]*4)
        self.assertFalse(r['rf_confirmed'])

    def test_previous_owned_head_needs_both_reads_and_local_overlap(self):
        raw = self.raw.replace(b'head=540 end=540', b'head=512 end=512', 1)
        def previous(data):
            return m.tx_pd_startup(data)['samples'][1]['preceding_owned_head']
        self.assertTrue(previous(raw))
        self.assertFalse(previous(raw.replace(b'returned_us=24', b'returned_us=23', 1)))
        self.assertFalse(previous(self.raw.replace(b'head=540', b'head=512', 1)))

    def test_reject_incomplete_or_crossed_owners(self):
        for old, new in [(b'epoch=5', b'epoch=9'), (b'source=3', b'source=7'),
                         (b'cb=65534', b'cb=1'), (b'irq=0', b'irq=1'),
                         (b'index=0', b'index=3'), (b'ticket=11', b'ticket=22'),
                         (b'observed=1', b'observed=2'), (b'w10=0', b'w10=65536')]:
            with self.subTest(old=old):
                self.assertFalse(m.tx_pd_startup(self.raw.replace(old, new, 1))['complete'])
        for raw in [self.raw[:-1], self.raw*2]:
            self.assertFalse(m.tx_pd_startup(raw)['complete'])

    def test_no_reuse_before_collection_or_repeating_event(self):
        overlap = self.raw.replace(b'collected_us=25', b'collected_us=31', 1)
        repeated = self.raw.replace(b'cb=65535', b'cb=65534').replace(b' event=65535', b' event=65534')
        self.assertIn('ownership', m.tx_pd_startup(overlap)['error'])
        self.assertIn('event order', m.tx_pd_startup(repeated)['error'])

    def test_distinguish_readback_difference_from_missing_data(self):
        for old, new in [(b'end=512', b'end=0'), (b'w4=1028', b'w4=1026'),
                         (b'w24=324', b'w24=320'), (b'sed156=13', b'sed156=12')]:
            with self.subTest(old=old):
                r = m.tx_pd_startup(self.raw.replace(old, new, 1))
                self.assertTrue(r['complete'])
                self.assertFalse(r['selected'])


class HandoffSourceSlots(unittest.TestCase):
    def setUp(self):
        raw = bytearray(960)
        struct.pack_into('<6I4Q',raw,0,0x4d414350,1,960,1,1,162,6991218,6992562,8351687,8351812)
        struct.pack_into('<7I',raw,72,1,1,1,3,135,134,1)
        raw[172] = 1
        raw[176:216] = ((1 << 134)-1).to_bytes(40,'little')
        self.fg = m.media(raw)
        data = bytearray(240)
        struct.pack_into('<20I',data,0,0x544c4350,1,240,1,1,8,0,162,0,134,0,0,0,0,0,0,134,134,0,0)
        data[80:120] = data[120:160] = raw[176:216]
        paths = dict(initialized=True, ready=True, conflicts=0, generation=1, connection=1,
                     set=8, label=0, handle=162, group_handle=0)
        self.handoff = m.decode_handoff(data, paths, self.fg)
        identity = dict(generation=1,conn=1,member=162,set=8,slot=0)
        self.trace = dict(identity=identity,complete=True,
                          samples=dict(duplex_exit=dict(generation=1,member=162,observed_us=8351906)))
        self.clock = dict(generation=1,consistent=True)
        self.checks = dict(same_member=True,open_member=True,dual_path=True,start_reply=True,
                           reverse_start=True,first_tx_handoff=True)

    def slots(self, **fg):
        return m.source_slots(self.fg | fg,self.handoff,self.trace,self.clock,self.checks)

    def test_expired_slot_is_not_the_timestamp_quotient(self):
        s = self.slots()
        self.assertEqual(s['evidence'],'inferred')
        self.assertEqual(s['expired_after_generation'],[134])
        self.assertEqual(s['last_source_index'],134)
        self.assertEqual(s['skipped_before_generation'],[])
        self.assertEqual(s['slot_deadline_us'],8341218)
        self.assertEqual(s['deadline_delta_us'],10469)
        self.assertFalse(s['last_reached_submit'])
        self.assertFalse(self.handoff['checks']['event9_consistent'])
        self.assertEqual(self.slots(last_generated=8341218)['deadline_delta_us'],0)
        self.assertIsNone(self.slots(last_generated=8341217))

    def test_skipped_slots_have_no_generator_entry(self):
        self.handoff.update(entered=[0,3,4],returned_ok=[0,3,4])
        fg = dict(tx_indices=[0,3,4],generated=3,accepted=3,expired=2,last_generated=7031320)
        s = self.slots(**fg)
        self.assertEqual(s['skipped_before_generation'],[1,2])
        self.assertEqual(s['expired_after_generation'],[])
        self.assertTrue(s['last_reached_submit'])
        for change in (dict(expired=1),dict(generated=4),dict(last_generated=7041218)):
            self.assertIsNone(self.slots(**(fg | change)))

    def test_dispatch_slots_require_an_independent_task_receipt_and_source_order(self):
        flow = dict(self.trace['identity'], group_handle=0, comparable=True,
                    host=self.fg['tx_indices'], hci=self.fg['tx_indices'], returned=self.fg['tx_indices'])
        def slots(receipt, **checks):
            return m.source_slots(self.fg, self.handoff, self.trace, self.clock,
                                  self.checks | checks, image=m.HOST_DISPATCH_ELF, dispatch=receipt)
        self.assertIsNone(slots(flow))
        self.assertEqual(slots(flow,source_order=True)['elf_sha256'],m.HOST_DISPATCH_ELF)
        self.assertIsNone(slots(None,source_order=True))
        for key, bad in [('generation',3),('member',0),('group_handle',1),('host',[]),
                         ('hci',[]),('returned',[]),('comparable',False)]:
            with self.subTest(key=key):
                self.assertIsNone(slots(flow | {key:bad},source_order=True))
        self.assertIsNone(m.source_slots(self.fg,self.handoff,self.trace,self.clock,self.checks,image='other'))

    def test_missing_crossed_or_ambiguous_evidence_is_not_assigned(self):
        for change in (dict(tx_indices=list(range(1,135))), dict(accepted=133), dict(generated=136),
                       dict(expired=2), dict(no_credit=1), dict(sdk_reject=1,last_sdk=0xfffffff6),
                       dict(fault=0), dict(retired=1), dict(source_end=8351650), dict(first_generated=7001218)):
            with self.subTest(change=change):
                self.assertIsNone(self.slots(**change))
        for target,key,wrong in ((self.clock,'generation',2),(self.clock,'consistent',False),
                                 (self.trace,'complete',False),(self.trace['identity'],'slot',1),
                                 (self.handoff,'entered',[]),(self.handoff,'returned_ok',[]),
                                 (self.handoff['checks'],'clean',False),(self.checks,'same_member',False)):
            old = target[key]
            target[key] = wrong
            self.assertIsNone(self.slots(), key)
            target[key] = old


class NativeMedia(unittest.TestCase):
    def test_full_sink_requires_current_last_slot_and_a_known_origin(self):
        fg=dict(balanced=True,consumed=300,zeros=0,before_start=0,first_callback=19,
                last_consume=19+3050000,peak_late_us=0,repeat=0,icb=dict(refused=0))
        self.assertTrue(m.complete_sink(fg))
        self.assertTrue(m.complete_sink(dict(fg,last_consume=19+3059999,peak_late_us=9999)))
        for change in [dict(last_consume=19+3049999),dict(last_consume=19+3050001),
                       dict(last_consume=19+3060000,peak_late_us=10000),dict(peak_late_us=10000),
                       dict(first_callback=0),dict(repeat=1),dict(icb=dict(refused=1)),
                       dict(balanced=False),dict(consumed=299),dict(zeros=1)]:
            with self.subTest(change=change):
                self.assertFalse(m.complete_sink(dict(fg,**change)))
        self.assertTrue(m.complete_sink(dict(balanced=True,consumed=300,zeros=0)))
        self.assertFalse(m.complete_sink(None))

    def test_rx_first_boundary_is_not_a_source_span_or_peer_clock(self):
        fg = dict(generation=9, conn=12, member=162, streaming=3, source_begin=410000,
                  first_generated=420010, callbacks=42, valid=41, consumed=35, generated=1, accepted=1)
        def sample(*, observed=419999, callbacks=40, valid=40, consumed=34, opened=1):
            return struct.pack('<6I3Q4I', 0x444c5852, 1, 64, 9, 12, 162,
                               10000, 410000, observed, callbacks, valid, consumed, opened)
        gate = m.rx_lead(sample(), fg)
        self.assertTrue(gate['complete'])
        self.assertEqual((gate['slip_us'], gate['first_generation_after_gate_us']), (9999, 11))
        for field, value in dict(generation=8, conn=10, member=163, streaming=1, source_begin=419999,
                                 first_generated=419998, valid=39, consumed=33).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                m.rx_lead(sample(), fg | {field:value})
        for bad in (sample(observed=409999), sample(observed=420000), sample(opened=0), sample(opened=2),
                    sample(valid=41), sample(callbacks=42), sample(consumed=41), sample()[:-1]):
            with self.assertRaises(ValueError):
                m.rx_lead(bad, fg)
        closed = sample(observed=0, callbacks=0, valid=0, consumed=0, opened=0)
        with self.assertRaises(ValueError):
            m.rx_lead(closed, fg)
        aborted = fg | dict(source_begin=0, first_generated=0, generated=0, accepted=0)
        self.assertFalse(m.rx_lead(closed, aborted)['complete'])
        self.assertFalse(m.rx_lead(bytes(64), None)['initialized'])

    def test_loss_tail_reconciliation_keeps_original_live_conflict(self):
        from test_credit_tail import fixture
        raw, done = fixture('before')
        member = dict(initialized=True, last_state=2, generation=7, connection=1,
                      set=8, label=0, handle=0xa2, last_reason=0x13, up=1, down=1,
                      host_linked=1, foreign=0, failed=0, create_rc=0)
        fg = dict(initial_credit=16, accepted=3)
        tail = m.member_tail(raw, done, member)
        good = struct.pack('<3I', 1, 1, 0)
        self.assertTrue(m.loss_tail(good, done, tail, fg)['reconciled'])
        for bad in ((2,1,0), (1,2,0), (1,1,2), (0,0,0)):
            self.assertFalse(m.loss_tail(struct.pack('<3I', *bad), done, tail, fg)['reconciled'])
        for changed in (fg | dict(initial_credit=15), fg | dict(accepted=2)):
            self.assertFalse(m.loss_tail(good, done, tail, changed)['reconciled'])
        self.assertFalse(m.loss_tail(good, done, m.member_tail(raw, done, {}), fg)['reconciled'])
        self.assertFalse(done['balanced'])
        self.assertEqual(done['conflict'], 1)
        with self.assertRaises(ValueError):
            m.loss_tail(good[:-1], done, tail, fg)

    @staticmethod
    def retired_tx():
        # Parent, stream and public session are deliberately different.
        return (b'[AUDIOPCM] TX_LEDGER generation=7 valid=1 submitted=2 programmed=2 returned=2 cancelled=0 expired=0 security=0 collected=2 free=2 queued=0 inflight=0 done=0 irq=0\n'
                b'[AUDIOPCM] TX_RESIDENCY_ORIGIN generation=7 source_generation=3 ticket=2 valid=1 irq=0\n'
                b'[AUDIOPCM] END node=2 fault=-8 submitted=3 sent=0 tx_error=3 irq=0\n'
                b'[AUDIOPCM] RETIRED_REPORT_CAPTURE session=1 parent=7 captured_us=50001 stored=1 held=1 dropped=0 irq=0\n'
                b'[AUDIOPCM] REARM_RETIRED session=1 parent=7 fault=-8 tx_used=0 rx_used=0 credits=2 core_generation=4 state=parked irq=0\n'
                b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=7 fault=-9 notification_error=0 irq=0\n'
                b'[AUDIOPCM] FAULT_SOURCE_RUN version=1 parent=7 session=1 generation=3 period_us=10000 fault=-8 generated=3 first_index=0 last_index=2 first_us=10000 last_us=30000 stop_observed_us=50000 stop_kind=4 clock_errors=0 captured_us=50001 emitted_us=51000 slot=0 capacity=2 dropped=0 scope=frozen-local-generation-completion-not-observation-window irq=0\n'
                b'[AUDIOPCM] FAULT_TX_FINAL version=1 parent=7 session=1 generation=3 slot=0 captured_us=50001 initial_used=0 submitted=3 dispatch=2 invalid=0 completed=0 unconfirmed=2 expired=0 cancelled=1 failed=0 irq=0\r\n')

    def test_parked_tx_is_not_a_normal_media_or_delivery_verdict(self):
        raw = self.retired_tx()
        old = m.ws63(raw[:raw.index(b'[AUDIOPCM] FAULT_TX_FINAL')])
        self.assertNotIn('fault_tx_final', old)
        now = m.ws63(raw)
        summary = now.pop('fault_tx_final')
        self.assertEqual(now, old)
        self.assertTrue(summary['accounted'])
        self.assertEqual(summary['cancelled_before_dispatch'], 1)
        self.assertEqual(summary['record']['unconfirmed'], 2)
        self.assertFalse(m.follower_checks(now)['error_free'])
        self.assertFalse(m.follower_checks(now)['callbacks'])
        delayed = raw.replace(b'initial_used=0', b'initial_used=1').replace(b'tx_error=3', b'tx_error=2')
        self.assertTrue(m.fault_tx_final(delayed)['accounted'])

    def test_parked_tx_does_not_attribute_a_gap_with_missing_or_crossed_evidence(self):
        raw = self.retired_tx()
        mark = raw.index(b'[AUDIOPCM] FAULT_TX_FINAL')
        for old, new in ((b'generation=3 slot', b'generation=2 slot'),
                         (b'source_generation=3', b'source_generation=7'),
                         (b'slot=0 captured_us=50001', b'slot=1 captured_us=50001'),
                         (b'captured_us=50001 initial', b'captured_us=50002 initial'),
                         (b'session=1', b'session=2'),
                         (b'held=1 dropped=0', b'held=1 dropped=1'),
                         (b'tx_error=3', b'tx_error=2'), (b'collected=2', b'collected=1'),
                         (b'free=2', b'free=1'), (b'dispatch=2', b'dispatch=3'),
                         (b'invalid=0', b'invalid=1'), (b'unconfirmed=2', b'unconfirmed=1'),
                         (b'failed=0', b'failed=0 failed=0'), (b'cancelled=1', b'cancelled=-1')):
            with self.subTest(old=old):
                changed = raw.replace(old, new)
                self.assertNotEqual(changed, raw)
                self.assertFalse(m.fault_tx_final(changed)['accounted'])
        for broken in (raw[:-2], raw+raw[mark:], raw[mark:]+raw[:mark]):
            self.assertIsNone(m.fault_tx_final(broken)['cancelled_before_dispatch'])

    def test_follower_start_decisions_are_local_and_bound_to_real_replies(self):
        raw=(b'[AUDIOPCM] QUERY_START_SCOPE version=1 parent=2 stream=9 open=1 instant=81 associated_us=250 count=2 overflow=0 irq=0\r\n'
             b'[AUDIOPCM] QUERY_START_DECISION parent=2 index=0 operation=1 prepared_us=230 associated=0 ready=0 queued=0 result=12 irq=0\n'
             b'[AUDIOPCM] QUERY_START_DECISION parent=2 index=1 operation=2 prepared_us=270 associated=3 ready=1 queued=1 result=0 irq=0\n'
             b'[AUDIOPCM] OPEN_TIMING generation=2 epoch=1 role=1 seen=29 ready_us=240 reference=0 instant=81 irq=0\n'
             b'[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=17 epoch=2 error=0 value=030102 irq=0\n'
             b'[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=2 error=0 value=03010200 irq=0\n')
        paths=dict(handle=162,generation=1,connection=1)
        refusal=dict(rc=0,responses=1,value='0301020c')
        cmd=dict(generation=1,conn=1,member=162,armed=1,rechecked=1,start=refusal,
                 fresh=dict(rc=0,responses=1,value='03010200'))
        result=m.start_decisions(raw,cmd,paths)
        self.assertTrue(result['complete'])
        self.assertEqual([r['relative_to_association_us'] for r in result['decisions']],[-20,20])
        for old,new in [(b'overflow=0',b'overflow=1'),(b'parent=2 index=1',b'parent=1 index=1'),
                        (b'index=1',b'index=0'),(b'270',b'240'),(b'REPLY',b'MISSING'),
                        (b'epoch=1',b'epoch=2'),(b'instant=81 associated',b'instant=82 associated')]:
            self.assertFalse(m.start_decisions(raw.replace(old,new),cmd,paths)['complete'])
        for bad in [raw+raw,raw[:-1],b'']:
            self.assertFalse(m.start_decisions(bad,cmd,paths)['complete'])
        self.assertFalse(m.start_decisions(raw,cmd,dict(paths,handle=163))['complete'])
        self.assertFalse(m.start_decisions(raw,dict(cmd,fresh=refusal),paths)['complete'])
        both=raw.replace(b'operation=2 prepared_us=270 associated=3 ready=1 queued=1 result=0',
                         b'operation=1 prepared_us=235 associated=0 ready=0 queued=0 result=12')
        self.assertTrue(m.start_decisions(both.split(b'[AUDIOCTRL]')[0],dict(cmd,fresh=refusal),paths)['complete'])

    def test_two_start_transactions_keep_distinct_receipts_and_one_deadline(self):
        raw = bytearray(144)
        paths = dict(generation=1, connection=4, handle=162)
        struct.pack_into('<7I', raw, 0, 0x534d4350, 2, 144, 1, 4, 1, 1)
        struct.pack_into('<3I4B', raw, 44, 0, 1, 4, 3, 1, 2, 12)
        struct.pack_into('<3I4B', raw, 84, 0, 1, 4, 3, 1, 2, 0)
        struct.pack_into('<2I4Q', raw, 104, 162, 1, 100, 110, 112, 2000099)
        def passes(data):
            return m.start_reply(m.methods(data), paths)
        self.assertTrue(passes(raw))
        for off, v in ((12, 2), (16, 3), (44, 1), (48, 2), (84, 1), (88, 0),
                       (104, 163), (108, 0), (108, 2), (120, 99), (128, 109), (136, 2000100)):
            bad = raw.copy()
            struct.pack_into('<I', bad, off, v)
            self.assertFalse(passes(bad), (off, v))
        for off, v in ((58, 1), (59, 0), (59, 4), (98, 3), (99, 12)):
            bad = raw.copy()
            bad[off] = v
            self.assertFalse(passes(bad), (off, v))
        raw[59] = 0
        struct.pack_into('<5I2I4Q', raw, 84, 0xffffffff, 0, 0, 0, 0, 162, 0, 100, 110, 0, 110)
        self.assertTrue(passes(raw))
        with self.assertRaises(ValueError):
            m.methods(raw[:84])
        raw[4] = 1
        with self.assertRaises(ValueError):
            m.methods(raw)

    def test_prestart_credit_only_is_not_a_media_record(self):
        raw = bytearray(960)
        raw[160] = 2
        cmd = dict(generation=1, conn=4, armed=1, member=162, started=0, ran=0, stopped=0,
                   remote_stop=0, fresh=dict(rc=0, responses=1, value='0301020c'))
        ap = dict(generation=1, conn=4, member=162, retired=1)
        opening = dict(generation=1, connection=4, released=1, member_retired=1)
        paths = dict(generation=1, connection=4, handle=162, retired=True, conflicts=0)
        self.assertEqual(m.endpoint_result(raw,cmd,ap,opening,paths), (None, {'prestart_global_credit':2}))
        self.assertFalse(m.start_reply(cmd,paths))
        self.assertEqual(m.endpoint_result(bytes(960),cmd,ap,opening,paths), (None, {}))
        for obj, key in ((cmd,'started'), (cmd,'ran'), (cmd,'generation'), (ap,'retired'), (ap,'member'),
                         (opening,'released'), (opening,'member_retired'), (paths,'retired'), (paths,'conflicts')):
            obj[key] ^= 1
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.endpoint_result(raw,cmd,ap,opening,paths)
            obj[key] ^= 1
        for offset in (0,159,161,959):
            raw[offset] = 1
            with self.assertRaises(ValueError):
                m.endpoint_result(raw,cmd,ap,opening,paths)
            raw[offset] = 0
        del cmd['fresh']
        with self.assertRaises(ValueError):
            m.endpoint_result(raw,cmd,ap,opening,paths)

    def test_fault_owner_cancellation_is_not_released(self):
        def pair(direction, generation=1, state=2, cancelled=1):
            return struct.pack('<IHBxBBHH2xIIB3x', generation, 1, 0, 0, 8, 0, 162, direction, state, cancelled)
        data = {'owner-paths':pair(0)+pair(1), 'owner-groups':bytes(4), 'owner-list':bytes(8),
                'owner-stop':bytes([1]), 'owner-cancel':bytes([1]), 'owner-invalid':bytes(1)}
        member = dict(initialized=True, generation=1, connection=1, label=0, set=8, handle=162)
        def parse():
            return m.fault_owners(data.__getitem__, dict(member,group_handle=0), member)
        self.assertTrue(parse()['both_cancelled'])
        self.assertTrue(parse()['list_empty'])
        data['owner-list'] = struct.pack('<II',1,1)
        self.assertFalse(parse()['list_empty'])
        for wrong in [pair(0), pair(1,2), pair(1,state=4), pair(1,cancelled=0)]:
            data['owner-paths'] = pair(0)+wrong
            self.assertFalse(parse()['both_cancelled'])
        data['owner-paths'] = pair(0)
        with self.assertRaises(ValueError):
            parse()

    def test_native_down_is_independently_required(self):
        from test_credit_tail import fixture
        raw, done = fixture('before')
        receipt = dict(initialized=True, last_state=2, generation=7, connection=1,
                       set=8, label=0, handle=0xa2, last_reason=0x13, up=1, down=1,
                       host_linked=1, foreign=0, failed=0, create_rc=0)
        self.assertTrue(m.member_tail(raw, done, receipt)['delta_observed'])
        for field in receipt:
            bad = m.member_tail(raw, done, dict(receipt, **{field: 0 if receipt[field] else 1}))
            self.assertFalse(bad['consistent'], field)
            self.assertEqual(bad['order'], 'unknown')
            self.assertIsNone(bad['delta_observed'])
        self.assertFalse(done['balanced'])

    def clock_fixture(self):
        # SysTick wraps past bit 31; TCXO independently regresses as on FLOW.
        t = (1<<32)*1000000//32768
        raw = bytearray(struct.pack('<IIQQQII',9,32768,33848,8487,t+100006,1,0))
        rev = dict(generation=9,conn=12,seen=1,armed_us=t,received_us=t+100006,
                   request_generation=9,request_conn=12,offered=1,token=1,timeout_ms=2000)
        trace = dict(identity=dict(generation=9,conn=12),samples=dict(source_linked=dict(observed_us=t+125000)))
        return raw,rev,trace

    def test_clock_request_either_side_of_link_and_stop_overwrites_slot(self):
        raw,rev,trace = self.clock_fixture()
        v = m.media_clock(raw,rev,trace)
        self.assertTrue(v['consistent'] and v['tcxo_backward'])
        trace['samples']['source_linked']['observed_us'] = rev['armed_us']+62500
        self.assertTrue(m.media_clock(raw,rev,trace)['consistent'])
        rev['received_us'] += 3000000
        self.assertFalse(m.media_clock(raw,rev,trace)['consistent'])
        rev.update(offered=2,token=2,request='04020102')
        v = m.media_clock(raw,rev,trace)
        self.assertTrue(v['consistent'])
        self.assertEqual(v['latest_received_us']-v['request_us'],3000000)
        rev['received_us'] = rev['armed_us']
        self.assertFalse(m.media_clock(raw,rev,trace)['consistent'])

    def test_clock_requires_bound_ordered_and_representable_systick(self):
        raw,rev,trace = self.clock_fixture()
        for pos,value in ((0,8),(4,0),(4,32000),(32,0),(36,1)):
            bad = raw.copy()
            struct.pack_into('<I',bad,pos,value)
            self.assertFalse(m.media_clock(bad,rev,trace)['consistent'],pos)
        for change in (dict(armed_us=0),dict(armed_us=rev['received_us']+125000),
                       dict(conn=13),dict(timeout_ms=0),dict(offered=0),dict(request_generation=8)):
            self.assertFalse(m.media_clock(raw,dict(rev,**change),trace)['consistent'],change)
        trace['samples']['source_linked']['observed_us'] = rev['armed_us']-125000
        self.assertFalse(m.media_clock(raw,rev,trace)['checks']['source_linked'])
        self.assertFalse(m.media_clock(raw,None,None)['consistent'])
        self.assertIsNone(m.media_clock(bytes(40),rev,trace))
        for bad in (raw[:-1],raw+b'0'):
            with self.assertRaises(ValueError):
                m.media_clock(bad,rev,trace)

    def completions_fixture(self):
        # Same two batched events as exercise_completions in the C fixture.
        paths = dict(initialized=True,generation=7,connection=1,set=8,label=0,handle=0x105,group_handle=0x99)
        fg = dict(generation=7,conn=1,member=0x105,accepted=3,linked=1,retired=1,
                  initial_credit=8,final_credit=8,callbacks=0)
        raw = bytearray(160)
        struct.pack_into('<9I',raw,0,0x39434350,1,160,7,1,8,0,0x105,0x99)
        struct.pack_into('<I',raw,36,2)
        struct.pack_into('<4I',raw,64,2,3,2,3)
        struct.pack_into('<3HB',raw,96,9,3,0x105,2)
        struct.pack_into('<6I',raw,104,7,3,5,1,7,2)
        struct.pack_into('<8I',raw,128,7,1,7,0,8,1,1,2)
        return raw,paths,fg

    def test_completions_batch_count_is_not_delivery(self):
        raw,paths,fg = self.completions_fixture()
        v = m.media_completions(raw,paths,fg)
        self.assertTrue(v['balanced'])
        self.assertEqual(v['first_wire'],'09000300050102')
        self.assertEqual((v['returns'],v['raw_total'],v['applied'],fg['callbacks']),(2,3,3,0))
        self.assertEqual(v['accepted_minus_applied'],0)
        # An unrelated event and a group-only event do not earn credits.
        struct.pack_into('<3I',raw,36,4,1,1)
        v = m.media_completions(raw,paths,dict(fg,accepted=5))
        self.assertTrue(v['checks']['counts'])
        self.assertTrue(v['global_credit_restored'])
        self.assertFalse(v['balanced'])
        self.assertEqual((v['applied'],v['accepted_minus_applied']),(3,2))
        self.assertIsNone(m.media_completions(raw,paths,dict(fg,retired=0))['global_credit_restored'])

    def test_completions_reject_crossed_paths_and_inconsistent_counts(self):
        raw,paths,fg = self.completions_fixture()
        for k in paths:
            v = m.media_completions(raw,dict(paths,**{k:0 if paths[k] else 1}),fg)
            self.assertFalse(v['balanced'], k)
            self.assertIsNone(v['accepted_minus_applied'])
        for k in ('generation','conn','member','linked'):
            self.assertFalse(m.media_completions(raw,paths,dict(fg,**{k:0}))['balanced'], k)
        for off in (*range(36,96,4),96,98,101,102,103,*range(104,160,4)):
            bad = raw.copy()
            bad[off] ^= 1
            self.assertFalse(m.media_completions(bad,paths,fg)['balanced'], off)
        # Never mask a group event or a non-member handle into a match.
        for handle in (0x99,0x1105):
            struct.pack_into('<H',raw,100,handle)
            self.assertFalse(m.media_completions(raw,paths,fg)['checks']['first_event'])
        self.assertIsNone(m.media_completions(bytes(160),paths,fg))
        for bad in (raw[:-1], raw+b'0', b'X'+raw[1:]):
            with self.assertRaises(ValueError):
                m.media_completions(bad,paths,fg)

    def test_completions_empty_single_and_clamped(self):
        raw,paths,fg = self.completions_fixture()
        raw[36:] = bytes(124)
        v = m.media_completions(raw,paths,fg)
        self.assertIsNone(v['first_wire'])
        self.assertFalse(v['balanced'])
        self.assertEqual(v['accepted_minus_applied'],3)
        struct.pack_into('<I',raw,36,1)
        struct.pack_into('<4I',raw,64,1,3,1,3)
        struct.pack_into('<3HB',raw,96,9,3,0x105,3)
        for off in (104,128):
            struct.pack_into('<6I',raw,off,7,3,5,0,8,3)
        struct.pack_into('<2I',raw,152,3,1)
        self.assertTrue(m.media_completions(raw,paths,fg)['balanced'])
        raw[102]=raw[152]=raw[68]=4
        raw[104]=raw[128]=15
        raw[80]=1
        v = m.media_completions(raw,paths,fg)
        self.assertEqual((v['applied'],v['clamped'],v['raw_total']),(3,1,4))
        self.assertFalse(v['balanced'])

    def tx_fixture(self):
        raw=bytearray(400)
        path=dict(initialized=True,generation=7,connection=1,set=8,label=0,handle=0xa2)
        struct.pack_into('<8IQ7I',raw,0,0x54494350,1,400,7,1,8,0,0xa2,12000,329,1,19,0,0,0,0)
        struct.pack_into('<B4H160H',raw,68,0xa4,0xa2,324,299,320,*range(0x1001,0x10a1))
        return raw,path

    def test_tx_separate_psn_ramp_transport_and_extent(self):
        raw,path=self.tx_fixture()
        v=m.first_tx_icb(raw,path)
        self.assertTrue(v['complete_vector'])
        self.assertEqual((v['ramp_index'],v['psn'],v['transport_return']),(0,299,19))
        self.assertFalse(v['psn_matches_ramp'])
        raw[44]=0
        self.assertIsNone(m.first_tx_icb(raw,path)['transport_return'])
        for pos in (70,71,75,396):
            bad=raw.copy()
            bad[pos]^=0x40
            self.assertFalse(m.first_tx_icb(bad,path)['complete_vector'])
        for size in (3,8,328,330):
            struct.pack_into('<I',raw,40,size)
            v=m.first_tx_icb(raw,path)
            self.assertFalse(v['complete_vector'])
            self.assertEqual(v['truncated'],size>329)

    def test_tx_unknown_or_wrong_member(self):
        raw,path=self.tx_fixture()
        self.assertIsNone(m.first_tx_icb(bytes(400),path))
        for key in path:
            with self.assertRaises(ValueError):
                m.first_tx_icb(raw,dict(path,**{key:0 if path[key] else 1}))
        for pos in (68,69):
            bad=raw.copy()
            bad[pos]^=1
            with self.assertRaises(ValueError):
                m.first_tx_icb(bad,path)

    def test_handoff_requires_acceptance_matching_vector_and_transport_return(self):
        raw,path=self.tx_fixture()
        struct.pack_into('<H',raw,73,0)
        tx=m.first_tx_icb(raw,path)
        ident=dict(generation=7,conn=1,set=8,slot=0,member=162)
        fg=dict(source_begin=11000,tx_indices=[0])
        self.assertFalse(m.tx_handoff(tx,ident,fg))
        self.assertFalse(m.tx_handoff(None,ident,fg))
        tx['transport_return']=0
        self.assertTrue(m.tx_handoff(tx,ident,fg))
        for change in (dict(transport_return=None),dict(irq=1),dict(observed_us=10000),
                       dict(psn_matches_ramp=False),dict(complete_vector=False)):
            self.assertFalse(m.tx_handoff(dict(tx,**change),ident,fg))
        self.assertFalse(m.tx_handoff(tx,ident,dict(fg,tx_indices=[])))
        with self.assertRaises(ValueError):
            m.tx_handoff(tx,dict(ident,slot=1),fg)

    def exit_fixture(self):
        raw=bytearray(544)
        ap=dict(generation=9,conn=12,member=162,set=8,slot=0)
        struct.pack_into('<8I',raw,0,0x424d4350,1,len(raw),9,12,162,8,0)
        for phase in range(1,5):
            struct.pack_into('<Q5I',raw,32+128*(phase-1),100*phase,phase,phase<3,0,1,0)
        return raw,ap

    def test_boundary_observed_zero_is_not_omitted_or_retired(self):
        raw,ap=self.exit_fixture()
        result=m.boundary(raw,ap,ap)
        self.assertTrue(result['complete'])
        self.assertEqual(result['samples']['local_stop_exit']['global_credit'],0)
        self.assertIsNone(result['samples']['duplex_exit']['counts'])
        raw[-128:]=bytes(128)
        result=m.boundary(raw,ap,ap)
        self.assertFalse(result['complete'])
        self.assertIsNone(result['samples']['peer_stop_exit'])

    def test_boundary_rejects_partial_inconsistent_and_stale(self):
        raw,ap=self.exit_fixture()
        for key in ap:
            with self.assertRaises(ValueError):
                m.boundary(raw,dict(ap,**{key:99}),ap)
        for data in (raw[:-1],bytes(544)):
            with self.assertRaises(ValueError):
                m.boundary(data,ap,ap)
        for offset,value in ((8,2),(12,2),(16,256),(28,1),(48,1),(52,8),(60,1),(68,1)):
            bad=raw.copy()
            struct.pack_into('<I',bad,32+offset,value)
            with self.assertRaises(ValueError):
                m.boundary(bad,ap,ap)
        struct.pack_into('<Q',raw,160,99)
        with self.assertRaises(ValueError):
            m.boundary(raw,ap,ap)

    def test_icb_ledger_separates_zero_entry_from_quiet(self):
        raw,ap=self.exit_fixture()
        fg=dict(ap,bound=1,available={'icb':False})
        for i in (1,2,3):
            struct.pack_into('<II',raw,32+128*i+52,ap['generation'],ap['member'])
        trace=m.boundary(raw,ap,fg)
        summary=m.icb_accounting(trace,fg,None)
        self.assertTrue(summary['consistent'])
        self.assertIsNone(summary['terminal_settled'])
        self.assertEqual(summary['last_matched'],0)
        self.assertFalse(summary['first_match'])
        # When first match occurs after the last sample, it is still
        # correlated with this binding, not a counted application delivery.
        first=m.icb(struct.pack('<IIH14x',9,2,162))
        fg.update(available={'icb':True},icb=dict.fromkeys(m.ICB_FIELDS.split(),0))
        self.assertFalse(m.icb_accounting(trace,fg,first)['consistent'])
        fg['icb']['stopping']=1
        self.assertTrue(m.icb_accounting(trace,fg,first)['consistent'])
        self.assertFalse(m.icb_accounting(trace,fg,None)['consistent'])
        for change in ({'generation':8},{'prefix':'a100'},{'bytes':1}):
            self.assertFalse(m.icb_accounting(trace,fg,dict(first,**change))['consistent'])

    def first_icb_fixture(self, counts, *, size=328, flags=0, dli=324, sdu=320, n=1):
        raw,ap=self.exit_fixture()
        fg=dict(ap,bound=1,before_start=0,streaming=3,available={'icb':True},
                icb=dict.fromkeys(m.ICB_FIELDS.split(),0))
        fg['icb'].update(counts)
        for i in (1,2,3):
            struct.pack_into('<II',raw,32+128*i+52,9,162)
        trace=m.boundary(raw,ap,fg)
        for row in tuple(trace['samples'].values())[1:]:
            row.update(entries=n,matched=n)
            row['counts'].update(counts)
        first=m.icb(struct.pack('<IIHHHH8x',9,size,162|flags,dli,65535,sdu))
        return trace,fg,first

    def test_v2_first_icb_must_fit_locked_decision_order(self):
        delivered=dict(status0=1,delivered=1)
        invalid=dict(invalid_length=1)
        parsed_invalid=dict(status0=1,invalid_length=1)
        for header,allowed,wrong in (
                (dict(size=2),dict(short_header=1),delivered),
                (dict(size=7,flags=0x7000),dict(short_header=1),dict(timestamped=1)),
                (dict(flags=0x7000),dict(timestamped=1),dict(unsupported_fragment=1)),
                (dict(flags=0x1000,dli=0),dict(unsupported_fragment=1),invalid),
                (dict(dli=324|0x4000),invalid,parsed_invalid),
                (dict(dli=323),invalid,delivered),
                (dict(sdu=319),parsed_invalid,invalid),
                (dict(size=327,dli=323),parsed_invalid,delivered),
                (dict(sdu=1<<14),dict(status1=1),parsed_invalid),
                (dict(sdu=2<<14),dict(status2=1),dict(status1=1)),
                (dict(sdu=3<<14),dict(status3=1),delivered),
                (dict(flags=0x8000),delivered,dict(status0=1,duplicate=1)),
                ({},dict(status0=1,refused=1),dict(status0=1,stale=1)),
                ({},delivered,dict(status0=1,busy=1))):
            with self.subTest(header=header,wrong=wrong):
                self.assertTrue(m.icb_accounting(*self.first_icb_fixture(allowed,**header))['consistent'])
                verdict=m.icb_accounting(*self.first_icb_fixture(wrong,**header))
                self.assertEqual(verdict,dict(consistent=False,issue='first_disposition',phase='duplex_exit'))

    def test_v2_first_icb_scope_and_unresolved_offer(self):
        trace,fg,first=self.first_icb_fixture(dict(status0=1,refused=1))
        row=trace['samples']['duplex_exit']
        row.update(in_flight=1)
        row['counts']['refused']=0
        self.assertTrue(m.icb_accounting(trace,fg,first)['consistent'])
        self.assertEqual(m.icb_accounting(trace,fg,dict(first,prefix='a200')).get('issue'),'first_identity')
        # The pending first offer cannot later settle as "busy".
        fg['icb'].update(refused=0,busy=1)
        for later in tuple(trace['samples'].values())[2:]:
            later['counts'].update(refused=0,busy=1)
        self.assertEqual(m.icb_accounting(trace,fg,first).get('phase'),'local_stop_exit')
        fg['icb'].update(refused=1,busy=0)
        short=m.icb(struct.pack('<IIH14x',9,2,162))
        # A later rejection cannot explain a prefix already sampled during an offer.
        for later in tuple(trace['samples'].values())[2:]:
            later.update(entries=2,matched=2)
            later['counts'].update(refused=1,busy=0,short_header=1)
        fg['icb']['short_header']=1
        self.assertEqual(m.icb_accounting(trace,fg,short).get('phase'),'duplex_exit')
        # v1 has no START gate evidence.
        del fg['before_start']
        self.assertTrue(m.icb_accounting(trace,fg,short)['consistent'])

    def test_v2_full_delivery_cannot_include_a_short_first_header(self):
        trace,fg,first=self.first_icb_fixture(dict(status0=300,delivered=300),n=300)
        self.assertTrue(m.icb_accounting(trace,fg,first)['consistent'])
        short=m.icb(struct.pack('<IIH14x',9,2,162))
        self.assertEqual(m.icb_accounting(trace,fg,short),
                         dict(consistent=False,issue='first_disposition',phase='duplex_exit'))
        partial=dict(first,prefix=first['prefix'][:4])
        self.assertEqual(m.icb_accounting(trace,fg,partial)['issue'],'first_identity')

    def test_v2_first_icb_late_and_unobserved_dispositions(self):
        trace,fg,first=self.first_icb_fixture({},size=2,n=0)
        fg['available']['icb']=False
        self.assertTrue(m.icb_accounting(trace,fg,first)['consistent'])
        fg['available']['icb']=True
        fg['icb'].update(status0=1,delivered=1)
        self.assertEqual(m.icb_accounting(trace,fg,first).get('phase'),'terminal')
        fg['icb']['wrong_context']=1
        self.assertTrue(m.icb_accounting(trace,fg,first)['consistent'])
        fg['icb'].update(status0=0,delivered=0,wrong_context=0,stopping=1)
        self.assertTrue(m.icb_accounting(trace,fg,first)['consistent'])
        fg['icb'].update(status0=1,delivered=1)
        self.assertEqual(m.icb_accounting(trace,fg,first).get('phase'),'terminal')

    def test_matching_icb_before_start_is_a_separate_disposition(self):
        raw,ap=self.exit_fixture()
        fg=dict(ap,bound=1,before_start=1,streaming=0,available={'icb':True},icb=dict.fromkeys(m.ICB_FIELDS.split(),0))
        for i in (1,2,3):
            struct.pack_into('<7I',raw,32+128*i+28,1,0,0,0,1,0,9)
            struct.pack_into('<I',raw,32+128*i+56,162)
        first=m.icb(struct.pack('<IIH14x',9,328,162))
        trace=m.boundary(raw,ap,fg)
        verdict=m.icb_accounting(trace,fg,first)
        self.assertTrue(verdict['consistent'])
        self.assertEqual(verdict['terminal_settled'],1)
        self.assertFalse(m.icb_accounting(trace,fg,None)['consistent'])
        for count in (0,2):
            self.assertFalse(m.icb_accounting(trace,dict(fg,before_start=count),first)['consistent'])
        fg['icb']['status0']=1
        self.assertFalse(m.icb_accounting(trace,fg,first)['consistent'])
        fg['icb']['status0']=0
        trace['samples']['duplex_exit']['counts']['status0']=1
        self.assertFalse(m.icb_accounting(trace,fg,first)['consistent'])

    def test_v2_stopping_never_counts_as_parsed_or_offering(self):
        raw,ap=self.exit_fixture()
        fg=dict(ap,bound=1,before_start=1,streaming=0,available={'icb':True},icb=dict.fromkeys(m.ICB_FIELDS.split(),0))
        for i in (1,2,3):
            struct.pack_into('<7I',raw,32+128*i+28,2,0,0,0,2,0,9)
            struct.pack_into('<I',raw,32+128*i+56,162)
        first=m.icb(struct.pack('<IIH14x',9,328,162))
        trace=m.boundary(raw,ap,fg)
        row=trace['samples']['duplex_exit']
        for item in tuple(trace['samples'].values())[1:]:
            item['counts']['stopping']=1
        fg['icb']['stopping']=1
        def passes():
            return m.icb_accounting(trace,fg,first)['consistent']
        self.assertTrue(passes())
        for started in (0,3):
            fg['streaming']=started
            for counts in (row['counts'],fg['icb']):
                counts['status0']=1
                self.assertFalse(passes())
                counts['status0']=0
        # An unresolved offer has a status but no final disposition yet.
        row.update(in_flight=1)
        row['counts'].update(stopping=0,status0=1)
        for counts in (trace['samples']['local_stop_exit']['counts'],
                       trace['samples']['peer_stop_exit']['counts'],fg['icb']):
            counts.update(stopping=0,status0=1,delivered=1)
        self.assertTrue(passes())
        row['counts']['status0']=0
        self.assertFalse(passes())

    def test_v2_successful_local_stop_freezes_offers_not_late_discards(self):
        raw,ap=self.exit_fixture()
        fg=dict(ap,bound=1,before_start=0,streaming=3,stopped=1,available={'icb':True},
                icb=dict.fromkeys(m.ICB_FIELDS.split(),0))
        for i in (1,2,3):
            struct.pack_into('<II',raw,32+128*i+52,9,162)
        first=m.icb(struct.pack('<IIH14x',9,328,162))
        trace=m.boundary(raw,ap,fg)
        for phase in ('local_stop_exit','peer_stop_exit'):
            trace['samples'][phase].update(stopped=1,stopping=1)
        peer=trace['samples']['peer_stop_exit']
        def passes():
            return m.icb_accounting(trace,fg,first)['consistent']
        fg['icb'].update(status0=1,delivered=1)
        self.assertFalse(passes())
        peer.update(entries=1,matched=1)
        peer['counts'].update(status0=1,delivered=1)
        self.assertFalse(passes())
        peer['counts'].update(status0=0,delivered=0,stopping=1)
        fg['icb'].update(status0=0,delivered=0,stopping=2)
        self.assertTrue(passes())
        peer.update(stopping=0)
        self.assertFalse(passes())

    def test_v2_reply_cannot_be_borrowed_by_a_replaced_ssap_slot(self):
        rev=dict(seen=1,token=1,offered=1,taken=1,actions=1,action_ok=1,posted=1,posted_ok=1,
                 last_id=0,request_id=0,request='030102',ambiguous=0,failed=0,expired=0,
                 cancelled=0,stale=0,reply_rc=0)
        self.assertTrue(m.unique_start_slot(rev))
        for changes in (dict(token=2,offered=2,posted=2,cancelled=1,last_id=1,request_id=1),
                        dict(posted=2),dict(last_id=1),dict(request='040102'),
                        dict(taken=0),dict(action_ok=0),dict(ambiguous=1),dict(reply_rc=42)):
            self.assertFalse(m.unique_start_slot(dict(rev,**changes)))

    def test_reverse_slot_cannot_precede_the_corresponding_forward_issue(self):
        cmd = dict(rechecked=0, begin_us=6585909, first_end_us=6655946, fresh_us=0)
        rev = dict(armed_us=6400000, received_us=6655231)
        self.assertTrue(m.reverse_after_issue(cmd, rev))  # before the caller returned
        self.assertTrue(m.reverse_after_issue(cmd, dict(rev, received_us=cmd['begin_us'])))
        self.assertFalse(m.reverse_after_issue(cmd, dict(rev, received_us=cmd['begin_us']-1)))
        self.assertFalse(m.reverse_after_issue(cmd, dict(rev, armed_us=cmd['begin_us']+1)))
        self.assertFalse(m.reverse_after_issue(None, rev))
        self.assertFalse(m.reverse_after_issue({}, rev))
        self.assertFalse(m.reverse_after_issue(cmd, None))
        fresh = dict(cmd, rechecked=1, fresh_us=6656000)
        self.assertFalse(m.reverse_after_issue(fresh, rev))
        self.assertTrue(m.reverse_after_issue(fresh, dict(rev, received_us=6656000)))

    def test_start_publication_uses_v2_tail_only(self):
        raw=bytearray(960)
        struct.pack_into('<6I',raw,0,0x4d414350,1,960,9,12,162)
        self.assertNotIn('before_start',m.media(raw))
        raw[4]=3
        with self.assertRaises(ValueError):
            m.media(raw)
        raw[4]=2
        raw[956]=1
        with self.assertRaises(ValueError):
            m.media(raw)
        raw[72]=raw[76]=1
        self.assertEqual(m.media(raw)['before_start'],1)
        for off in (56,84,112,116,136,216,256,896,900):
            raw[off]=1 if off!=84 else 3
            with self.assertRaises(ValueError):
                m.media(raw)
            raw[off]=0
        raw[80]=1
        self.assertFalse(m.media(raw)['streaming'])  # STOP overtook response
        raw[944]=1  # stopping
        for offset in (904,916,920,924):
            raw[offset]=1
            with self.assertRaises(ValueError):
                m.media(raw)
            raw[offset]=0
        raw[84]=3
        self.assertEqual(m.media(raw)['streaming'],3)
        raw[920]=1
        with self.assertRaises(ValueError):
            m.media(raw)
        raw[916]=1
        self.assertEqual(m.media(raw)['icb']['invalid_length'],1)
        raw[920]=0
        self.assertEqual(m.media(raw)['icb']['invalid_length'],1)

    def test_icb_ledger_rejects_disappearing_binding_and_counts(self):
        raw,ap=self.exit_fixture()
        fg=dict(ap,bound=1,available={'icb':False})
        for i in (1,2):
            struct.pack_into('<II',raw,32+128*i+52,9,162)
        self.assertFalse(m.icb_accounting(m.boundary(raw,ap,fg),fg,None)['consistent'])
        struct.pack_into('<II',raw,32+128*3+52,9,162)
        trace=m.boundary(raw,ap,fg)
        row=trace['samples']['peer_stop_exit']
        row.update(entries=1,matched=1)
        first=m.icb(struct.pack('<IIH14x',9,2,162))
        self.assertFalse(m.icb_accounting(trace,fg,first)['consistent'])
        row['in_flight']=1
        self.assertTrue(m.icb_accounting(trace,fg,first)['consistent'])
        row['in_flight']=0
        row['counts']['short_header']=1
        self.assertTrue(m.icb_accounting(trace,fg,first)['consistent'])
        self.assertFalse(m.icb_accounting(trace,fg,None)['consistent'])
        row['counts']['delivered']=1
        self.assertFalse(m.icb_accounting(trace,fg,first)['consistent'])

    def test_absent_is_not_zero(self):
        for decode,n in ((m.methods,84),(m.request,128),(m.media,960),(m.icb,24)):
            self.assertIsNone(decode(bytes(n)))
            with self.assertRaises(ValueError):
                decode(bytes(n-1))

    def test_actual_reply_length(self):
        raw=bytearray(84)
        struct.pack_into('<3I',raw,0,0x534d4350,1,84)
        struct.pack_into('<III6s',raw,44,0,1,4,bytes.fromhex('03010200ffff'))
        struct.pack_into('<III6s',raw,64,0,1,6,bytes.fromhex('040201000200'))
        self.assertEqual(m.methods(raw)['start']['value'],'03010200')
        self.assertEqual(m.methods(raw)['stop']['value'],'040201000200')
        raw[52]=7
        with self.assertRaises(ValueError):
            m.methods(raw)

    def test_original_request_id_and_received_bytes(self):
        raw=bytearray(128)
        struct.pack_into('<2Q3I',raw,0,13,50,0x434d4350,1,128)
        struct.pack_into('<2I3HB3s',raw,104,19,8,3,10,0,3,b'\x03\x01\x02')
        r=m.request(raw)
        self.assertEqual((r['request_id'],r['request'],r['request_generation'],r['method']),(0,'030102',19,10))
        raw[118]=5
        with self.assertRaises(ValueError):
            m.request(raw)

    def test_icb_never_relabels_ts_or_fragment_as_pcm(self):
        raw=bytearray(24)
        struct.pack_into('<II4H',raw,0,1,328,0xa2,324,65535,320)
        self.assertEqual(m.icb(raw)['sequence'],65535)
        for flag in (16,32,48,64):
            raw[9]=flag
            self.assertNotIn('sequence',m.icb(raw))

    def test_content_index_does_not_supply_dli_id(self):
        raw=bytearray(960)
        struct.pack_into('<6I6Q',raw,0,0x4d414350,1,960,3,1,0xa2,100,101,102,3000100,808,821)
        # Index 299, independent native PSN zero. Bitmaps are separate.
        raw[176+37]=raw[216+37]=raw[256+37]=8
        raw[72]=raw[76]=raw[164]=raw[168]=1  # linked, bound, stopped, retired
        for off in (92,112,116,136,896):
            raw[off]=1
        r=m.media(raw)
        self.assertTrue(r['balanced'])
        self.assertEqual(r['source_elapsed_us'],3000000)
        self.assertEqual(r['generation_span_us'],1)
        self.assertEqual(r['rx_dli_by_ramp'],[[299,0]])
        raw[256+37]=4
        self.assertFalse(m.media(raw)['balanced'])
        raw[216+37]=16
        with self.assertRaises(ValueError):
            m.media(raw)

    def test_fault_does_not_validate_unobserved_credit_icb_or_stop(self):
        raw=bytearray(960)
        struct.pack_into('<6I',raw,0,0x4d414350,1,960,3,1,0xa2)
        raw[72]=raw[76]=1
        r=m.media(raw)
        self.assertEqual(r['available'],dict(initial_credit=True,stop_credit=False,final_credit=False,icb=False))
        self.assertFalse(r['balanced'])
        raw[164]=1
        self.assertTrue(m.media(raw)['available']['stop_credit'])
        self.assertFalse(m.media(raw)['available']['icb'])
        methods=bytearray(84)
        struct.pack_into('<3I',methods,0,0x534d4350,1,84)
        self.assertFalse(m.methods(methods)['stop_submit_confirmed'])
        methods[68]=1
        self.assertTrue(m.methods(methods)['stop_submit_confirmed'])

    def test_fault_has_its_own_source_and_watchdog_clock(self):
        sample=(b'[AUDIOPCM] FAULT_SOURCE_RUN first_us=100 last_us=300 stop_observed_us=401 clock_errors=0\n'
                b'[AUDIOPCM] CORE_FAULT seen=1 origin=1 result=-8 clock_valid=1 last_rx_us=10 observed_us=1000020\n')
        rows=m.ws63(sample)
        self.assertEqual(rows['generation_span_us'],200)
        self.assertEqual(rows['rx_watchdog_us'],1000010)
        self.assertFalse(m.follower_checks(rows)['generated'])
        self.assertNotIn('generation_span_us',m.ws63(sample+sample.replace(b'FAULT_SOURCE_RUN',b'SOURCE_RUN')))

    def test_suffix_requires_all_clean_descriptors_and_no_overflow(self):
        summary=dict(result=0,generation=1,descriptors=136,errors=130,missing_done=0,saturated=0)
        rows=dict(RX_PHASE=[dict(summary,event_step=1,first=2,last=136,last_event=135)],
                  RX_NATIVE=[dict(summary,valid=6,masked=130)],RX_STATUS=[dict(summary,bins=1,overflow=0)],
                  RX_ERROR=[dict(result=0,generation=1,samples=4,seen=130,omitted=126)],
                  RX_STATUS_BIN=[dict(count=130)],RX_ERROR_ROW=[
                      dict(i=i,n=n,event=n-1,scheduled=n-1,status=0x8081) for i,n in enumerate([2,4,6,10])])
        self.assertEqual(m.descriptor_suffix(rows)['consecutive_descriptors'],127)
        for key,field,value in [('RX_PHASE','saturated',1),('RX_STATUS','overflow',1),('RX_NATIVE','valid',5),
                                ('RX_ERROR','generation',2),('RX_STATUS_BIN','count',120)]:
            bad=dict(rows)
            bad[key]=[dict(rows[key][0],**{field:value})]
            self.assertIsNone(m.descriptor_suffix(bad))
        rows['RX_ERROR_ROW'][-1].update(n=9,event=8,scheduled=8)
        self.assertIsNone(m.descriptor_suffix(rows))

    def test_parser_accounting_requires_both_conservation_equations(self):
        sample=(b'[AUDIOPCM] RX_PHASE result=0 generation=1 saturated=0\n'
                b'[AUDIOPCM] RX_NATIVE valid=6\n'
                b'[AUDIOPCM] RX_CUSTODY binds=1 offered=0 saturated=0\n'
                b'[AUDIOPCM] RX_BOUNDARY version=1 result=0 generation=1 handle=1 cookie=2 valid=6 '
                b'zero=3 lt4=0 four=2 gt4=1 first_gt4=324 event=0 forwarded=0 unowned=1 no_content=5 ambiguous=0 irq=0\n')
        rows=m.ws63(sample)
        self.assertTrue(rows['boundary_accounted'])
        self.assertFalse(m.follower_checks(rows)['callbacks'])
        for k in (b'cookie=2',b'four=2',b'no_content=5',b'unowned=1',b'first_gt4=324',b'ambiguous=0'):
            self.assertFalse(m.ws63(sample.replace(k,k.split(b'=')[0]+b'=0' if k!=b'ambiguous=0'
                                                 else b'ambiguous=1'))['boundary_accounted'])
        self.assertFalse(m.ws63(sample+sample)['boundary_accounted'])
        self.assertNotIn('boundary_accounted',m.ws63(sample[:-1]))
        value=(b'[AUDIOPCM] RX_LENGTH version=1 result=0 generation=1 handle=1 cookie=2 queried=4 '
               b'returned_zero=3 unchanged=1 minus_four=3 other=0 first_raw=4 first_returned=0 '
               b'event=65535 nonzero=320 nonzero_event=0 irq=0\n')
        self.assertTrue(m.ws63(sample+value)['length_accounted'])
        self.assertNotIn('length_accounted',rows)
        for old,new in ((b'cookie=2',b'cookie=3'),(b'nonzero=320',b'nonzero=0'),
                        (b'returned_zero=3',b'returned_zero=2'),(b'minus_four=3',b'minus_four=4')):
            self.assertFalse(m.ws63(sample+value.replace(old,new))['length_accounted'])

    def test_credit_cannot_supply_a_missing_callback(self):
        rows=m.ws63(b'[AUDIOPCM] STATS tx_used=0 rx_used=0 credits=2\n')
        self.assertTrue(m.follower_checks(rows)['pools'])
        self.assertFalse(m.follower_checks(rows)['callbacks'])
        rows['STATS']*=2
        self.assertFalse(m.follower_checks(rows)['pools'])

    def rxpd_fixture(self):
        # One accepted empty descriptor. The 0x8010 rejection repeats with
        # different ignored status and low word bits. No valid 324-byte RX.
        rows = [
            'RX_BOUNDARY version=1 result=0 generation=2 handle=1 cookie=9 valid=1 zero=1 '
            'lt4=0 four=0 gt4=0 first_gt4=0 event=0 forwarded=0 unowned=0 no_content=1 ambiguous=0 irq=0',
            'RX_LENGTH version=1 result=0 generation=2 handle=1 cookie=9 queried=1 returned_zero=1 '
            'unchanged=1 minus_four=0 other=0 first_raw=0 first_returned=0 event=65535 nonzero=0 nonzero_event=0 irq=0',
            'RXPD_SCOPE version=1 result=0 generation=2 handle=1 cookie=9 descriptors=19 missing=0 '
            'head=16 omitted=3 bins=3 overflow=0 irq=0',
            'RXPD_HEAD n=1 event=65535 index=0 status=32896 word=2',
            'RXPD_HEAD n=2 event=0 index=1 status=32976 word=10397',
            *(f'RXPD_HEAD n={i} event={i-2} index={i-1} status=32784 word=10368' for i in range(3,17)),
            'RXPD_ERROR n=2 event=0 index=1 status=32976 word=10397 count=15',
            'RXPD_ERROR n=17 event=15 index=0 status=32897 word=0 count=2',
            'RXPD_ERROR n=19 event=17 index=2 status=32976 word=10464 count=1',
            'RX_NATIVE descriptors=19 errors=18 valid=1 missing_done=0 masked=18 irq=0',
            'RX_CUSTODY binds=1 offered=0 saturated=0',
            'RX_PHASE result=0 generation=2 descriptors=19 errors=18 missing_done=0 saturated=0 irq=0',
            'RX_ERROR result=0 generation=2 seen=18',
            'RX_STATUS version=1 result=0 handle=1 generation=2 descriptors=19 errors=18 '
            'missing_done=0 bins=2 overflow=0 saturated=0 mask=15167 done=32768 irq=0',
            'RX_STATUS_BIN i=0 signature=32784 count=16 irq=0',
            'RX_STATUS_BIN i=1 signature=32769 count=2 irq=0']
        return ''.join('[AUDIOPCM] '+row+'\r\n' for row in rows).encode()

    def test_rxpd_metadata_and_native_validity_are_separate(self):
        rows = m.ws63(self.rxpd_fixture())
        self.assertTrue(rows['rxpd_accounted'])
        error = rows['RXPD_ERROR'][0]
        self.assertEqual((error['status'], error['signature'], error['word'], error['low5'], error['raw11']),
                         (0x80d0, 0x8010, 10397, 29, 324))
        self.assertTrue(error['done'] and error['rejected'])
        self.assertFalse(rows['RXPD_HEAD'][0]['rejected'])
        self.assertEqual((rows['RX_BOUNDARY'][0]['gt4'], rows['RX_LENGTH'][0]['queried']), (0,1))
        self.assertFalse(m.follower_checks(rows)['callbacks'])

    def test_rxpd_missing_done_is_not_a_length(self):
        for word in (0,10368):
            rows = m.ws63(self.rxpd_fixture().replace(b'status=32896 word=2', f'status=128 word={word}'.encode()))
            r = rows['RXPD_HEAD'][0]
            self.assertFalse(r['done'])
            self.assertTrue(r['rejected'])
            self.assertIsNone(r['raw11'])
            self.assertFalse(rows['rxpd_accounted'])

    def test_rxpd_scope_and_bucket_integrity(self):
        base = self.rxpd_fixture()
        for key, value in (
                (b'cookie=9 descriptors',b'cookie=8 descriptors'), (b'generation=2 handle=1 cookie=9 descriptors',
                  b'generation=3 handle=1 cookie=9 descriptors'), (b'handle=1 cookie=9 descriptors',b'handle=2 cookie=9 descriptors'),
                (b'cookie=9 descriptors',b'cookie=9 cookie=9 descriptors'),
                (b'missing=0',b'missing=1'), (b'overflow=0',b'overflow=1'),
                (b'omitted=3',b'omitted=2'), (b'head=16',b'head=15'), (b'bins=3',b'bins=9'),
                (b'HEAD n=5',b'HEAD n=4'), (b'event=65535 index',b'event=65536 index'),
                (b'index=1 ',b'index=256 '), (b'word=2\r',b'word=10368\r'),
                (b'word=10397 count',b'word=10398 count'), (b'word=10464',b'word=10368'),
                (b'word=10397 count',b'word=65536 count'), (b'count=15',b'count=14'),
                (b'ERROR n=17',b'ERROR n=16'), (b'ERROR n=17',b'ERROR n=18'),
                (b'count=16',b'count=17'), (b'signature=32769',b'signature=32776'),
                (b'status=32897',b'status=32896'), (b'errors=18',b'errors=17')):
            with self.subTest(key=key, value=value):
                self.assertIn(key,base)
                self.assertFalse(m.ws63(base.replace(key,value,1))['rxpd_accounted'])

    def test_rxpd_order_and_legacy_absence(self):
        lines = self.rxpd_fixture().splitlines(keepends=True)
        before = b''.join(line for line in lines if b'RXPD_' not in line)
        self.assertNotIn('rxpd_accounted', m.ws63(before))
        self.assertNotIn('rxpd',m.follower_checks(m.ws63(before)))
        self.assertFalse(m.follower_checks(m.ws63(before),require_rxpd=True)['rxpd'])
        self.assertTrue(m.follower_checks(m.ws63(self.rxpd_fixture()),require_rxpd=True)['rxpd'])
        for i in (2,3,18,19,20,21):
            with self.subTest(i=i):
                self.assertFalse(m.ws63(b''.join(lines[:i]+lines[i+1:]))['rxpd_accounted'])
                self.assertFalse(m.ws63(b''.join(lines[:i+1]+lines[i:]))['rxpd_accounted'])
                self.assertFalse(m.ws63(b''.join(lines[:i]+[lines[i+1],lines[i]]+lines[i+2:]))['rxpd_accounted'])
        self.assertFalse(m.ws63(before+lines[2].rstrip())['rxpd_accounted'])

    def test_rxpd_short_window_empty_and_full_dictionaries(self):
        for size in (0,8,9):
            # One clean empty record, then one rejection per distinct word
            # length. Each rejected status has the same native signature.
            total = size+1
            rows = self.rxpd_fixture().splitlines(keepends=True)[:2]
            def emit(tag):
                rows.append(('[AUDIOPCM] '+tag+'\n').encode())
            emit(f'RXPD_SCOPE version=1 result=0 generation=2 handle=1 cookie=9 descriptors={total} '
                 f'missing=0 head={total} omitted=0 bins={size} overflow=0 irq=0')
            emit('RXPD_HEAD n=1 event=65535 index=0 status=32896 word=0')
            errors = [f'n={i+2} event={i} index={i} status=32897 word={i*32}' for i in range(size)]
            for e in errors:
                emit('RXPD_HEAD '+e)
            for e in errors:
                emit('RXPD_ERROR '+e+' count=1')
            counts = f'descriptors={total} errors={size} missing_done=0'
            emit(f'RX_NATIVE {counts} valid=1 masked={size} irq=0')
            emit('RX_CUSTODY binds=1 offered=0 saturated=0')
            emit(f'RX_PHASE result=0 generation=2 {counts} saturated=0 irq=0')
            emit(f'RX_ERROR result=0 generation=2 seen={size}')
            emit(f'RX_STATUS version=1 result=0 handle=1 generation=2 {counts} bins={int(bool(size))} '
                 'overflow=0 saturated=0 mask=15167 done=32768 irq=0')
            if size:
                emit(f'RX_STATUS_BIN i=0 signature=32769 count={size} irq=0')
            sample = b''.join(rows)
            self.assertEqual(m.ws63(sample)['rxpd_accounted'], size <= 8)
            self.assertFalse(m.ws63(sample.replace(b'first_raw=0', b'first_raw=324'))['rxpd_accounted'])

    def test_source_is_measured_and_missing_log_is_not_inferred(self):
        packet=b'[AUDIOPCM] SOURCE_RUN first_us=128 last_us=130 stop_observed_us=180 clock_errors=0\r\n'
        self.assertEqual(m.ws63(packet)['generation_span_us'],2)
        self.assertEqual(m.ws63(packet)['first_to_stop_us'],52)
        for row in (packet+packet,packet[:-1],packet.replace(b'errors=0',b'errors=1')):
            self.assertNotIn('generation_span_us',m.ws63(row))
