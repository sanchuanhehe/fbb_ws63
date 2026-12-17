"""Synthetic media replay checks. No archived observations or device required."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import coupler_ft1_media as media
import test_coupler_ft1_interval as fixtures


class Media(unittest.TestCase):
    def test_guard_no_alias_or_unfrozen_inputs(self):
        with patch.object(media, 'GUARD_SEAL', None), patch.object(media.ft, 'sha') as read:
            with self.assertRaisesRegex(ValueError, 'not frozen'):
                media.replay(2, guard=True, rf_only=True)
            with self.assertRaisesRegex(ValueError, 'select one'):
                media.replay(2, guard=True, ac2=True)
            read.assert_not_called()
        parent = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = parent/media.GUARD_NAME
        root.mkdir()
        self.enterContext(patch.object(media.stage, 'TRIAL', parent/'prior'))
        self.enterContext(patch.object(media.stage, 'AC2', parent/'hi3372-media-ac2-20261217'))
        self.enterContext(patch.object(media.stage, 'GUARD', root, create=True))
        (root/'plan.json').write_text('{}')
        digest = media.ft.sha(root/'plan.json')
        (root/'SHA256SUMS').write_text(digest+'  plan.json\n')
        self.enterContext(patch.object(media, 'GUARD_SEAL', media.ft.sha(root/'SHA256SUMS')))
        for wrong in (media.AC2_PLAN, media.SEAL, media.GUARD_SEAL):
            with patch.object(media, 'GUARD_PLAN', wrong), self.assertRaisesRegex(ValueError, 'not frozen'):
                media.Archive(guard=True)
        with patch.object(media, 'GUARD_PLAN', digest):
            archive = media.Archive(guard=True)
            self.assertTrue(archive.guard and archive.ac2)
            self.assertEqual(archive.row('plan.json'), {})
            with patch.object(media.stage,'GUARD',media.stage.AC2), self.assertRaisesRegex(ValueError,'wrong GUARD'):
                media.Archive(guard=True)

    def test_guard_profile_and_trial_identity(self):
        root = media.stage.TRIAL.parent
        archive = Mock(root=root/media.GUARD_NAME)
        profile = Mock(build=root/'build-fangge-media-309-guard-20261217', version=3,
                       signed='a'*64, full='b'*64, package='c'*64, elf='d'*64)
        previous = Mock(signed='e'*64, full='f'*64)
        plan = dict(ws63_trial=media.GUARD_NAME, hi3372_trial=media.GUARD_NAME, ws63_deployment=media.GUARD_NAME,
                    ws63_signed=profile.signed, ws63_package=profile.package, ws63_elf=profile.elf,
                    readback_309_expected=profile.full, media_stages_version=3, vendor_rx_guard_version=1,
                    vendor_ac2_version=1, vendor_rxpd_window_version=1, vendor_tx_retire_version=1,
                    vendor_ccm_selector_version=2, vendor_slot_trace_version=1,
                    hi3372_original_deployment=media.stage.TRIAL.name, hi3372_reused=True,
                    prior_window=media.stage.AC2.name, prior_ack=media.AC2_PARKED)
        with patch.object(media.stage, 'profile', side_effect={archive.root:profile, media.stage.AC2:previous}.__getitem__):
            media.guard_plan(archive, plan)
            for key, value in (('vendor_rx_guard_version',True), ('media_stages_version',2),
                               ('vendor_ac2_version',0), ('vendor_ac1_version',1),
                               ('vendor_parent_iv_version',1), ('prior_window',media.stage.TRIAL.name),
                               ('prior_ack',media.AC2_PLAN), ('ws63_signed',previous.signed)):
                with self.subTest(field=key), self.assertRaises(ValueError):
                    media.guard_plan(archive, dict(plan, **{key:value}))
            profile.full = previous.full
            with self.assertRaisesRegex(ValueError, 'wrong GUARD T'):
                media.guard_plan(archive, dict(plan, readback_309_expected=previous.full))

    def test_guard_isolation_and_install_are_different_receipts(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(media.stage, 'TRIAL', root/'original'))
        ac2 = Mock(index={media.G+'result.json':'a'*64})
        original = Mock(index={media.G+'result.json':'b'*64, 'flash3372/events.jsonl':'c'*64})
        ac2.row.return_value = dict(trial=media.stage.AC2.name, plan_sha256=media.AC2_PLAN,
            confirmed=True, stage='retired', reused_from='original', prior_install_sha256='c'*64,
            flash_sha256=media.stage.FULL, prior_g_receipt='b'*64)
        receipt = dict(trial=media.stage.AC2.name, plan_sha256=media.AC2_PLAN, manifest=media.AC2_SEAL,
            prior_receipt_sha256='a'*64, serial=media.stage.g.PROBE, quarantine=True, normal_release=False,
            media_pass=False, same_boot_reuse=False, snapshot_verified=True, probe_exit=0)
        iso = root/'hi3372-media-ac2-isolation-20261217/isolation.json'
        iso.parent.mkdir()
        iso.write_text(json.dumps(receipt))
        self.enterContext(patch.object(media, 'Archive', return_value=ac2))
        with patch.object(media, 'AC2_PARKED', media.ft.sha(iso)):
            self.assertEqual(media.guard_prior(original),
                dict(prior_ack=media.AC2_PARKED, prior_g_receipt='a'*64, prior_install_sha256='c'*64))
            iso.write_text(json.dumps(dict(receipt, prior_receipt_sha256='b'*64)))
            with self.assertRaisesRegex(ValueError, 'wrong AC2 isolation'):
                media.guard_prior(original)
        with patch.object(media, 'AC2_PARKED', media.ft.sha(iso)), self.assertRaisesRegex(ValueError,'prior_receipt'):
            media.guard_prior(original)

    def test_guard_fields_are_local_and_cannot_attribute_rf(self):
        scope = dict(generation=1, handle=1, cookie=1, descriptors=135, first_n=53)
        summary = dict(coverage={'invalid':1}, no_opportunity=False, scope='retained only')
        with patch.object(media.cdc.rx_edge, 'guard_fields', return_value=dict(scope, **summary, rows=[{}])):
            self.assertEqual(media.guard_coverage(b'fixture', scope), dict(summary, associated=False))
            for k in scope:
                with self.assertRaisesRegex(ValueError, k):
                    media.guard_coverage(b'fixture', dict(scope, **{k:0}))

    def test_guard_does_not_change_ac2_position_or_repair_an_rxpd_gap(self):
        main, channels, ident, table = self.fixture(paired=(1,3))
        archive = Mock(root=Path('synthetic'), plan_sha='plan', seal='seal')
        self.enterContext(patch.object(media,'Archive',return_value=archive))
        verify = self.enterContext(patch.object(media,'guard_plan'))
        self.enterContext(patch.object(media,'receiver',return_value=(channels, {})))
        self.enterContext(patch.object(media.ft,'predict',return_value=table))
        local = dict(coverage={'invalid':1}, no_opportunity=False, associated=False)
        missing = dict(missing_events=[134], complete=False, associated=False)
        member = (ident, dict(guard_coverage=local), None, missing)
        with patch.object(media, 'member', return_value=member), \
             patch.object(media.ft,'dual_scan',side_effect=[main['observations'], []]*2), \
             patch.object(media,'compare_first') as first:
            old = media.replay(1, ac2=True, rf_only=True, two_pairs=True)
            now = media.replay(1, guard=True, rf_only=True, two_pairs=True)
            first.assert_not_called()
        verify.assert_called_once()
        self.assertEqual(now.pop('rx_guard'), local)
        self.assertEqual(now, old)
        self.assertEqual(now['rxpd_coverage'], missing)
        self.assertEqual(len(now['supplement']['two_pairs']['primary']['pairs']), 2)
        self.assertEqual((now['hardware_joins'], now['pcm_joins'], now['mic_verified']), (0,0,None))

    def test_rf_only_keeps_missing_event_and_rejects_crossed_counts(self):
        rx = dict(rows=[dict(ordinal=1),dict(ordinal=2)],count=2,valid=1,
                  invalid=[2],overflow=0,complete=False)
        with patch.object(media.ccm_evidence,'bind_rx',return_value=([{'event':13}],[14])):
            result=media.rx_coverage(rx,dict(event_track={}))
            self.assertEqual(result['missing_events'],[14])
            self.assertFalse(result['complete'])
            self.assertFalse(result['associated'])
            with self.assertRaisesRegex(ValueError,'crossed RXPD'):
                media.rx_coverage(dict(rx,valid=2),dict(event_track={}))
        with self.assertRaisesRegex(ValueError,'RF-only mode'):
            media.replay(1,rf_only=True)

    def test_missing_descriptor_cannot_give_a_paired_pass(self):
        points=dict(points=[dict(stage='first_rx',event=13)])
        packets=dict(rx=dict(rows=[{},{}],valid=1))
        rx=dict(ordinal=1,event=13)
        mapped=dict(event_track={},rx_edge=dict(rows=[]))
        with patch.object(media.ccm_evidence,'bind_rx',return_value=([rx],[14])), \
             patch.object(media.cdc.rx_edge,'reuse'):
            with self.assertRaisesRegex(ValueError,'partial or foreign'):
                media.local_rx(points,packets,mapped,ac2=True)

    def test_explicit_ac2_requires_its_own_pins(self):
        with patch.object(media, 'AC2_SEAL', None), patch.object(media.ft, 'sha') as read:
            with self.assertRaisesRegex(ValueError, 'not frozen'):
                media.replay(1, ac2=True)
            read.assert_not_called()
        parent = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = parent/'hi3372-media-ac2-20261217'
        root.mkdir()
        self.enterContext(patch.object(media.stage, 'TRIAL', parent/'prior'))
        self.enterContext(patch.object(media.stage, 'AC2', root, create=True))
        (root/'plan.json').write_text('{"suite":2}')
        digest = media.ft.sha(root/'plan.json')
        (root/'SHA256SUMS').write_text(digest+'  plan.json\n')
        self.enterContext(patch.object(media, 'AC2_SEAL', media.ft.sha(root/'SHA256SUMS')))
        with patch.object(media, 'AC2_PLAN', media.PLAN), self.assertRaisesRegex(ValueError, 'not frozen'):
            media.Archive(ac2=True)
        with patch.object(media, 'AC2_PLAN', digest):
            self.assertEqual(media.Archive(ac2=True).row('plan.json'), dict(suite=2))
            with patch.object(media.stage, 'AC2', parent/'prior'), self.assertRaisesRegex(ValueError, 'wrong AC2'):
                media.Archive(ac2=True)

    def test_reused_firmware_requires_both_live_codes_and_new_idle(self):
        prior = Mock(index={media.G+'result.json':'6'*64})
        current = Mock(guard=False, index={media.IDLE+'result.json':'0'*64, 'g-isolate/result.json':'5'*64},
                       root=Path('synthetic'), plan_sha='a'*64)
        prior.file.return_value.stat.return_value.st_size = 72
        proof = dict(reused_from=media.stage.TRIAL.name, prior_g_receipt='6'*64, g_reset_sha256='5'*64)
        idle = dict(proof, trial='fresh', stage='idle', confirmed=True, snapshot_exit=0, snapshot_verified=True,
                    flash_sha256=media.stage.FULL, signed=media.stage.SIGNED)
        retired = dict(proof, idle_sha256='0'*64)
        reset = dict(plan_sha256=current.plan_sha, log='7'*64, exit=0)
        current.row.side_effect = {media.IDLE+'result.json':idle, 'g-isolate/result.json':reset}.__getitem__
        self.enterContext(patch.object(media.stage, 'log_proof', return_value=reset['log']))
        for n, core in enumerate(('acpu', 'bt'), 1):
            prior.index[media.G+core+'-live-code-info.bin'] = str(n)*64
            idle[core+'_live_code_info_sha256'] = retired[core+'_live_code_info_sha256'] = str(n)*64
        for name, _ in media.stage.g.records_for(media.stage.g.CCM_SELECTOR_LAYOUT):
            idle[name+'_sha256'] = '3'*64
        idle['tx-first-order_sha256'] = '4'*64
        with patch.object(media, 'Archive', return_value=prior), patch.object(media.stage, 'idle_state') as check:
            media.reused_g(current, dict(trial='fresh'), retired)
            prior.file.assert_any_call('flash3372/after.bin', media.stage.FULL)
            current.row.assert_any_call(media.IDLE+'result.json')
            check.assert_called_once_with(current.root/media.IDLE)
            with patch.dict(reset, exit=1), self.assertRaisesRegex(ValueError, 'exit'):
                media.reused_g(current, dict(trial='fresh'), retired)
            for obj in (retired, idle):
                for key in ('acpu_live_code_info_sha256', 'bt_live_code_info_sha256'):
                    with patch.dict(obj, {key:'f'*64}), self.assertRaisesRegex(ValueError, key):
                        media.reused_g(current, dict(trial='fresh'), retired)
            with self.assertRaisesRegex(ValueError, 'trial'):
                media.reused_g(current, dict(trial='prior'), retired)

    def test_seal_and_selected_file(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(media.stage, 'TRIAL', root))
        original, seal = root/'plan.json', root/'SHA256SUMS'
        original.write_text('{}')
        digest = media.ft.sha(original)
        self.enterContext(patch.object(media, 'PLAN', digest))
        seal.write_text(digest+'  ./plan.json\n')
        with self.assertRaisesRegex(ValueError, 'unsealed'):
            media.Archive()
        self.enterContext(patch.object(media, 'SEAL', media.ft.sha(seal)))
        self.assertEqual(media.Archive().row('plan.json'), {})
        original.write_text('[]')
        with self.assertRaisesRegex(ValueError, 'changed file'):
            media.Archive().row('plan.json')
        renamed = original.rename(root/'copy')
        original.symlink_to(renamed)
        with self.assertRaisesRegex(ValueError, 'unbound file'):
            media.Archive().file('plan.json')
        seal.write_text(seal.read_text()+digest+'  plan.json\n')
        with patch.object(media, 'SEAL', media.ft.sha(seal)), self.assertRaisesRegex(ValueError, 'duplicate'):
            media.Archive()

    def fixture(self, **kwargs):
        f = fixtures.Interval()
        self.addCleanup(f.doCleanups)
        f.setUp()
        main, channels = f.fixture(**kwargs)
        return main, channels, f.ident, f.table

    def test_whole_failure_retained_after_time_bound(self):
        main, channels, ident, table = self.fixture()
        # Deliberately shorten the event table. Never extend it to include the last view.
        report = media.analyze(main, channels, ident, table[:3])
        self.assertEqual((report['positions'], report['prefix_count']), (4, 3))
        self.assertEqual(report['outside_scans'], [main['packets'][-1]['start']])
        for result in report['models'].values():
            self.assertFalse(result['whole_fits'] or result['whole_gap_fit'])
            self.assertEqual(result['prefix_policies'], ['hold'])
        self.assertEqual([r['event'] for r in report['conditional_slots']], [0, 1, 2])
        self.assertNotIn(main['packets'][0]['opaque_sha256'], json.dumps(report))

    def test_alias_or_endpoint_disagreement_blocks_assignment(self):
        for skew in (0, 2000):
            main, channels, ident, table = self.fixture(skew=skew)
            if not skew:
                for e in table:
                    e['g_rf']['alias'] = 26
            report = media.analyze(main, channels, ident, table)
            self.assertEqual(report['models']['early_direct']['prefix_policies'], ['hold'])
            self.assertEqual(report['conditional_slots'], [])
            self.assertEqual(media.analyze(main, channels, ident, table, ac2=True)['conditional_slots'], [])

    def test_ac2_same_scan_and_adjacent_evidence(self):
        for distance in (0, 1):
            main, channels, ident, table = self.fixture(distance=distance)
            report = media.analyze(main, channels, ident, table, ac2=True)
            self.assertEqual(main['installed_candidates'], 4+distance)
            self.assertEqual([s['event'] for s in report['conditional_slots']], [0,1,2,3])
            if distance:
                self.assertEqual(report, media.analyze(main, channels, ident, table))
                main['observations'].append(dict(start=main['packets'][2]['start']+1, centre_mhz=2444,
                                                 status='bad_control', channel=1))
                partial = media.analyze(main, channels, ident, table, ac2=True)
                self.assertIsNone(partial['bound'])
                self.assertEqual(partial['strict_positions'], 5)
                self.assertFalse(partial['conditional_slots'])

    def test_two_intervals_require_every_independent_assignment(self):
        main, channels, ident, table = self.fixture(paired=(1, 3))
        old = media.analyze(main, channels, ident, table, ac2=True)
        self.assertIn('one isolated', old['unavailable'])
        result = media.paired_intervals(main, channels, ident, table)
        self.assertEqual((result['strict_positions'], result['positions']), (6, 4))
        self.assertEqual(len(result['pairs']), 2)
        self.assertEqual(set(result['models']),
                         {f'{ends}_{mode}' for ends in ('00', '01', '10', '11') for mode in ('direct', 'folded')})
        self.assertEqual([r['event'] for r in result['conditional_slots']], list(range(4)))
        self.assertEqual(old, media.analyze(main, channels, ident, table, ac2=True))
        self.assertEqual(result['hardware_joins'], 0)
        self.assertIsNone(result['mic_verified'])
        self.assertNotIn('opaque', json.dumps(result))
        groups = [[{'start': n}, {'start': n+1}] for n in (100, 300)]
        self.assertEqual([[v['start'] for v in s] for _, s in media.assignments(groups, True)],
                         [[100, 300], [100, 301], [101, 300], [101, 301]])

    def test_each_interval_needs_both_original_words(self):
        for pair in (0, 1):
            main, channels, ident, table = self.fixture(paired=(1, 3))
            view = [r for r in main['observations'] if r['channel']==2][pair]
            channels[2][view['start']:view['start']+256] = 0
            result = media.paired_intervals(main, channels, ident, table)
            self.assertIn('unavailable', result)
            self.assertEqual((result['strict_positions'], result['pairs'], result['conditional_slots']), (6, [], []))
        with self.assertRaisesRegex(ValueError, 'two pairs'):
            media.replay(1, ac2=True, two_pairs=True)

    def test_following_window_requires_coverage_and_uses_only_preamble(self):
        sync = 0x1517339b
        iq = fixtures.waveform(sync, fixtures.frame(sync, 64, b'', 0x89734b), 27024, 0, tone=3.01)
        hit = media.following_window(iq,1024,1,2444,sync)
        self.assertEqual(hit['nominal_scan'],27024)
        self.assertEqual(len(hit['hits']),1)
        self.assertLess(abs(hit['hits'][0]['offset_us']-1625),4)
        with self.assertRaisesRegex(ValueError,'missing following-slot support'):
            media.following_window(iq[:29000],1024,1,2444,sync)
        self.assertEqual(media.following_window(iq*0,1024,1,2444,sync)['hits'],[])

    def test_no_control_evidence_does_not_remove_data_positions(self):
        main, channels, ident, table = self.fixture(paired=(1,3))
        result = media.paired_intervals(main, channels, ident, table, following=True)
        self.assertEqual(result['positions'],4)
        self.assertIn('unavailable', result['following'])
        self.assertNotIn('windows',result['following'])

    def test_ac2_no_crc_unmatched_first_or_insufficient_timing(self):
        main, channels, ident, table = self.fixture(distance=0)
        first = main['observations'][0]
        for observations in ([], [dict(first, status='bad_data')],
                             [dict(first, crc24=dict(installed=False,b0=True))]):
            data = media.cdc.summarize(observations,table,None)
            report = media.analyze(data, channels, ident, table, ac2=True)
            self.assertEqual(report['positions'], 0)
            self.assertIsNone(report['bound'])
            self.assertIsNone(report['outside_scans'])
        data = media.cdc.summarize([first],table,None)
        single = media.analyze(data, channels, ident, table, ac2=True)
        self.assertEqual(single['positions'], 1)
        self.assertFalse(single['conditional_slots'])
        missing = media.analyze(data, channels, ident, table[1:], ac2=True)
        self.assertEqual(missing['positions'], 1)
        self.assertIsNone(missing['bound'])

    def test_ac2_unknown_or_different_supplement_never_changes_primary(self):
        _, _, ident, table = self.fixture(distance=0)
        table = table[:2]
        table[0].update(t_rf=46, g_rf={'hold':46})
        sync, crc = ident['sync'], ident['crc_inputs']
        channels, views = {}, {}
        for ch, seed, centre, offset in ((1,80,2444,161024), (2,64,2448,2048)):
            bits = fixtures.frame(sync, seed, b'test', crc['installed'])
            channels[ch] = fixtures.waveform(sync, bits, offset, 170000, tone=centre-2441+0.01)
            views[ch] = [dict(v,channel=ch) for v in media.ft.scan_channel(
                channels[ch], centre, sync, crc, edge_review=ch==2)]
            self.assertEqual([v['status'] for v in views[ch]], ['crc24'])
        archive = Mock(root=Path('synthetic'), plan_sha='plan', seal='seal')
        self.enterContext(patch.object(media, 'Archive', return_value=archive))
        self.enterContext(patch.object(media, 'member', return_value=(ident, {}, None, [])))
        self.enterContext(patch.object(media, 'receiver', return_value=(channels, {})))
        self.enterContext(patch.object(media.ft, 'predict', return_value=table))
        for primary, expected in (([],None), (views[1],False)):
            with patch.object(media.ft, 'dual_scan', side_effect=[primary,views[2]]):
                report = media.replay(1, ac2=True)
            self.assertEqual(report['primary']['strict_positions'], len(primary))
            self.assertEqual(report['supplement']['with_edges']['positions'], len(primary)+1)
            self.assertIs(report['supplement']['same_bound'], expected)
            self.assertIsNone(report['supplement']['first_t_nonempty'])
            self.assertIsNone(report['mic_verified'])
            self.assertFalse(report['hardware_joins'] or report['pcm_joins'])
        coverage = dict(missing_events=[14], complete=False, associated=False)
        with patch.object(media,'member',return_value=(ident,{},None,coverage)), \
             patch.object(media.ft,'dual_scan',side_effect=[views[1],views[2]]), \
             patch.object(media,'compare_first') as first:
            only=media.replay(1,ac2=True,rf_only=True)
            first.assert_not_called()
        self.assertEqual(only['rxpd_coverage'],coverage)
        self.assertIsNone(only['supplement']['t_rx_signatures'])
        self.assertEqual(only['hardware_joins'],0)
        self.assertIsNone(only['mic_verified'])

    def test_incomplete_adc_is_not_a_zero_result(self):
        archive = Mock(root=Path('synthetic'), plan_sha='plan', seal='seal', ac2=True)
        archive.row.return_value = dict(boot=media.iq.BOOT, serial=media.iq.DEVICE, plan_sha256='plan',
                                        delay_ns=media.iq.DELAY_NS, complete=False, restored=True)
        with patch.object(media, 'Archive', return_value=archive), patch.object(media.iq,'check_auxiliary'), \
             patch.object(media.ft, 'dual_scan') as scan:
            report = media.replay(1, ac2=True)
        scan.assert_not_called()
        self.assertIsNone(report['instrument']['scans'])
        self.assertIsNone(report['primary'])
        self.assertIsNone(report['supplement'])

    def test_ac2_empty_rx_history_cannot_cover_a_local_event(self):
        points = dict(points=[])
        packets = dict(rx=dict(rows=[], valid=0, overflow=0))
        mapped = dict(rx_edge=dict(first_n=0), event_track=dict(codes='1',first=0,
                      legend={'1':dict(kind='empty'),'2':dict(kind='clean_nonzero')}))
        self.assertEqual(media.local_rx(points, packets, mapped, ac2=True), [])
        mapped['event_track']['codes'] = '2'
        with self.assertRaisesRegex(ValueError, 'unbound empty'):
            media.local_rx(points, packets, mapped, ac2=True)

    def test_latest_first_phase_and_inclusive_boundary(self):
        model = {'a': [dict(seed=64, mhz=2428, nominal_us=0), dict(seed=64, mhz=2444, nominal_us=10000)]}
        first = [dict(start=s, seed=64, centre_mhz=2444) for s in (100, 101)]
        upper = 101+160000+2000
        self.assertEqual(media.limit([first, [dict(start=upper)]], model)['upper_scan_inclusive'], upper)
        with self.assertRaisesRegex(ValueError, 'straddles'):
            media.limit([first, [dict(start=upper), dict(start=upper+1)]], model)

    def test_first_local_rx_never_selects_role_or_validates_mic(self):
        slot = dict(event=3, role='G', gap_slot=True, held_out=True, scans=[123], bin_mhz=2444)
        view = dict(start=123, channel=1, centre_mhz=2444, rail_words=0, header28=0, length=324,
                    crc24=dict(installed=True, b0=False), status='crc24', reserved=0, empty=0)
        first = dict(event=3, length=324, signature=0x8010)
        mapped = dict(rx_edge=dict(rows=[dict(event=3, status=0x80d0, control=0)]),
                      rx_stamps=dict(rows=[dict(event=3, rx_timestamp_valid=False)]))
        for wrong in (dict(role='T'), dict(gap_slot=False), dict(held_out=False), dict(event=4)):
            self.assertIsNone(media.compare_first([slot | wrong], [view], first, mapped))
        row = media.compare_first([slot], [view], first, mapped)
        self.assertTrue(row['low_control_agrees'] and row['length_agrees'])
        self.assertFalse(row['hardware_join'] or row['t_timestamp_valid'])
        self.assertIsNone(row['mic_verified'])
        changed = media.compare_first([slot], [view | dict(length=325, header28=1)], first, mapped)
        self.assertFalse(changed['length_agrees'] or changed['low_control_agrees'])
        for rows in ([], [view, view], [view | dict(channel=2)]):
            self.assertIsNone(media.compare_first([slot], rows, first, mapped))
        self.assertIsNone(media.compare_first([slot], [view], None, mapped))
        mapped['rx_stamps']['rows'] = []
        self.assertIsNone(media.compare_first([slot], [view], first, mapped)['t_timestamp_valid'])

    def test_b0_only_never_qualifies(self):
        other = dict(status='crc24', crc24=dict(installed=False, b0=True))
        report = media.histogram([other])
        self.assertEqual(report['b0_crc_passes'], 1)
        self.assertFalse(report['installed_lengths'])


if __name__ == '__main__':
    unittest.main()
