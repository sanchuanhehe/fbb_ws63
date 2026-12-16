import copy
import unittest
from unittest.mock import patch

import tx_retire_track as x


class MemberQueue(unittest.TestCase):
    def test_cli_and_unsealed_window(self):
        self.assertEqual(x.selected_window([]), x.TX_RETIRE_TRIAL)
        self.assertEqual(x.selected_window(['--member-history']), x.MEMBER_HISTORY_TRIAL)
        self.assertEqual(x.selected_window(['--member-queue']), x.MEMBER_QUEUE_TRIAL)
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            x.selected_window(['--member-history', '--member-queue'])
        with patch.object(x, 'checked_edge_pc') as probe, patch.object(x.old, 'read_window') as read:
            for seal in (None, '', 'e'*63, x.media.TX_RETIRE_SEAL, x.media.MEMBER_HISTORY_SEAL):
                with patch.object(x.media, 'MEMBER_QUEUE_SEAL', seal):
                    self.assertFalse(x.report(x.MEMBER_QUEUE_TRIAL)['complete'])
            probe.assert_not_called()
            read.assert_not_called()

    def test_auth_is_exclusive_and_never_opens_an_unsealed_window(self):
        self.assertEqual(x.selected_window(['--member-auth']), x.MEMBER_AUTH_TRIAL)
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            x.selected_window(['--member-auth', '--member-queue'])
        with patch.object(x, 'checked_edge_pc') as site, patch.object(x.old, 'read_window') as read:
            for seal in (None, '', 'F'*64, 'e'*63, x.media.MEMBER_QUEUE_SEAL, x.media.TX_RETIRE_SEAL,
                         x.media.MEMBER_HISTORY_SEAL, x.media.MEMBER_CLOCK_SEAL):
                with patch.object(x.media, 'MEMBER_AUTH_SEAL', seal):
                    self.assertFalse(x.report(x.MEMBER_AUTH_TRIAL)['complete'])
            site.assert_not_called()
            read.assert_not_called()

    def test_auth_rechecks_plan_build_and_full_ap1_before_startup(self):
        plan = x.old.t.member_auth_plan()
        def run(candidate=plan, digest=x.RX_EDGE_READBACK, elf=x.RX_EDGE_ELF):
            def fixture(name, out, *, seal):
                self.assertEqual((name, seal), (x.MEMBER_AUTH_TRIAL, 'e'*64))
                out.update(t_ap1=digest, t_elf=elf)
                return b'RX_EDGE', candidate, None, None, None
            with patch.object(x.old, 'read_window', side_effect=fixture):
                self.assertFalse(x.report(x.MEMBER_AUTH_TRIAL)['complete'])
        with patch.object(x.media, 'MEMBER_AUTH_SEAL', 'e'*64), patch.object(
                x, 'checked_edge_pc', return_value=0x3498b2) as site, patch.object(
                x.media, 'tx_pd_startup', side_effect=ValueError('fixture ends at startup')) as startup:
            run(candidate=x.old.t.member_queue_plan())
            run(candidate=plan | dict(vendor_rxpd_window_version=True))
            run(digest=x.old.t.TX_RETIRE_READBACK)
            run(elf=x.old.t.TX_RETIRE_ELF)
            startup.assert_not_called()
            run()
            site.assert_called_with(x.old.BASE / x.RX_EDGE_BUILD)
            startup.assert_called_once_with(b'RX_EDGE')

    def test_wrong_queue_plan_does_not_admit_history(self):
        with patch.object(x.media, 'MEMBER_QUEUE_SEAL', 'e'*64), patch.object(
                x, 'checked_edge_pc', return_value=0x3498b2) as site, patch.object(
                x.old, 'read_window', return_value=(b'',x.old.t.member_history_plan(),None,None,None)) as read, \
             patch.object(x.media, 'tx_pd_startup') as startup:
            self.assertFalse(x.report(x.MEMBER_QUEUE_TRIAL)['complete'])
            site.assert_called_once_with(x.old.BASE / x.RX_EDGE_BUILD)
            self.assertEqual(read.call_args.args[0], x.MEMBER_QUEUE_TRIAL)
            startup.assert_not_called()

    def test_literal_callers_and_symbol_conflicts(self):
        symbols = (
            '00349850 0000007e T evt_task_gle_iob_flush_and_free_txnode\n'
            '0034a5f4 0000003c T evt_task_gle_iob_free_tx_prog_queue\n'
            '0028f9c4 00000164 T evt_task_gle_iob_tx_node_free\n'
            '00278b4e 0000001e T __wrap_dts_gle_read_cur_clock\n'
            '0028ec2a 000000a0 T ws63_native_tx_flush_clock\n')
        host = bytearray(0x278b68 - 0x238690)
        btc = bytearray(0x34a624 - 0x3372b8)
        host[-18:-10] = bytes.fromhex('9f0750983400b107')
        host[-4:] = bytes.fromhex('ef60610c')
        for va, code in ((0x349858,'eff062af'),(0x3498ae,'ef606491'),(0x34a620,'ef5044ba')):
            i = va - 0x3372b8
            btc[i:i+4] = bytes.fromhex(code)

        def pc(text=symbols):
            with patch('native_prepare_evidence.section_bytes', side_effect=[host,btc]):
                return x.edge_return_pc(b'',text)

        self.assertEqual(pc(), 0x3498b2)
        for wrong in (symbols*2, symbols.replace('0028f9c4','0028f658'),
                      symbols.replace('tx_node_free','tx_node_free_alias'),
                      symbols.replace('00349850','0034a5f4')):
            with self.assertRaisesRegex(ValueError,'FUNC identity'):
                pc(wrong)
        for section, offset in ((host,-16),(host,-1),(btc,-4),
                                (btc,0x349858-0x3372b8),(btc,0x3498b1-0x3372b8)):
            section[offset] ^= 1
            with self.assertRaises(ValueError):
                pc()
            section[offset] ^= 1

    @unittest.skipUnless((x.old.BASE / x.TX_RETIRE_TRIAL / x.old.UART).is_file(),
                         'sealed retirement UART required')
    def test_mixed_origins_and_wrong_retirement_return(self):
        raw = x.old.read_checked(x.old.BASE / x.TX_RETIRE_TRIAL / x.old.UART,
                                 'bc37da31a9454d92e2da0d3280b1863d221ef06b327bea68c125e22d48af6083')
        def span(data, pc):
            return x.old.program_span(data, x.media.tx_pd_startup(data), pc, {})
        self.assertEqual(span(raw, x.PC), (13, 110))
        queue, teardown = 0x3498b2, 0x34a624
        # In-memory relocation fixture only. Never relabel a sealed UART.
        before = f' pc={x.PC} '.encode()
        after = f' pc={queue} '.encode()
        self.assertEqual(raw.count(before), 5)
        relocated = raw.replace(before, after)
        self.assertEqual(span(relocated, queue), (13, 110))
        for data, pc in ((raw, queue), (relocated, x.PC), (relocated, teardown),
                         (raw.replace(before, after, 1), queue),
                         (relocated.replace(after, f' pc={teardown} '.encode(), 1), queue)):
            with self.assertRaises(ValueError):
                span(data, pc)

    @unittest.skipUnless((x.old.BASE / x.RX_EDGE_BUILD / 'manifest.json').is_file(),
                         'RX_EDGE build archive required')
    def test_real_build_before_window(self):
        self.assertEqual(x.checked_edge_pc(x.old.BASE / x.RX_EDGE_BUILD), 0x3498b2)
        with self.assertRaises(ValueError):
            x.checked_edge_pc(x.old.BASE / x.TX_RETIRE_BUILD)


class ProtectedAc1(unittest.TestCase):
    def test_contrast_is_bound_to_two_independent_seals(self):
        self.assertEqual(x.selected_window(['--iv-contrast']), 'iv-contrast')
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            x.selected_window(['--iv-contrast','--parent-iv'])
        with patch.object(x.media, 'review', side_effect=ValueError('wrong seal')):
            self.assertFalse(x.iv_contrast()['complete'])

    @unittest.skipUnless(all((x.old.BASE/name/'SHA256SUMS').is_file()
                             for name in (x.AC1_TRIAL,x.PARENT_IV_TRIAL)), 'both protected trials required')
    def test_first_submit_is_bracketed_not_an_event_assignment(self):
        previous = None
        for name,early,late,missing in ((x.AC1_TRIAL,25,3,20),(x.PARENT_IV_TRIAL,26,4,21)):
            p, t = x.media.review(x.old.BASE/name), x.report(name)
            result = x._contrast_window(name,p,t)
            m = result['g_masks']
            self.assertEqual(m['before_generation'],{'0x0010':early})
            self.assertEqual(m['straddling_submission'],{'0x0010':7})
            self.assertEqual(m['later'],{'0x0050':late})
            self.assertEqual(m['branch'],{'0x0010':early+7+late})
            self.assertEqual(m['original_unresolved'],missing)
            self.assertEqual(result['g_media']['callbacks'],0)
            self.assertEqual(result['t_media']['received'],0)
            self.assertEqual(sum(result['t_rx_before_index'].values()),37)
            if previous is not None:
                with self.assertRaisesRegex(ValueError,'crossed'):
                    x._contrast_window(name,p,previous)
            previous = t
            for obj,key,value in ((p,'manifest','0'*64),(t['peer'],'generation',2),
                                  (p['member_counters']['points'][2],'event',51),
                                  (p['group_install']['points'][2],'accepted',0),
                                  (p['fangge'],'first_generated',0),
                                  (p['member_history']['points'][5],'accepted',0),
                                  (t['scope'],'parent',2),(t,'complete',False)):
                with self.subTest(key=key), patch.dict(obj,{key:value}), self.assertRaises(ValueError):
                    x._contrast_window(name,p,t)

    def test_exclusive_and_separate_seal(self):
        self.assertEqual(x.selected_window(['--ac1']), x.AC1_TRIAL)
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            x.selected_window(['--member-auth', '--ac1'])
        with patch.object(x, 'checked_edge_pc') as probe, patch.object(x.old, 'read_window') as read:
            for seal in (None, '', 'F'*64, 'e'*63, x.media.MEMBER_AUTH_SEAL, x.media.MEMBER_QUEUE_SEAL,
                         x.media.TX_RETIRE_SEAL, x.media.MEMBER_HISTORY_SEAL, *x.old.SEALS.values()):
                with patch.object(x.media, 'AC1_SEAL', seal, create=True):
                    self.assertFalse(x.report(x.AC1_TRIAL)['complete'])
            probe.assert_not_called()
            read.assert_not_called()

    def test_requires_unchanged_g_fresh_t_and_selected_suite(self):
        self.protected_window(x.AC1_TRIAL)

    def test_parent_exclusive_seal_rejects_prior_measurements(self):
        self.assertEqual(x.selected_window(['--parent-iv']), x.PARENT_IV_TRIAL)
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            x.selected_window(['--parent-iv', '--ac1'])
        with patch.object(x, 'checked_edge_pc') as probe, patch.object(x.old, 'read_window') as read:
            for seal in (None, '', 'e'*63, x.media.AC1_SEAL, x.media.MEMBER_AUTH_SEAL, *x.old.SEALS.values()):
                with patch.object(x.media, 'PARENT_IV_SEAL', seal, create=True):
                    self.assertFalse(x.report(x.PARENT_IV_TRIAL)['complete'])
            probe.assert_not_called()
            read.assert_not_called()

    def test_ccm_dual_is_exclusive_and_does_not_inherit_a_seal(self):
        self.assertEqual(x.selected_window(['--ccm-dual']), x.CCM_DUAL_TRIAL)
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            x.selected_window(['--ccm-dual', '--parent-iv'])
        with patch.object(x, 'checked_edge_pc') as probe, patch.object(x.old, 'read_window') as read:
            for seal in (None, '', 'e'*63, x.media.AC1_SEAL, x.media.PARENT_IV_SEAL,
                         x.media.MEMBER_AUTH_SEAL, x.media.MEMBER_QUEUE_SEAL, *x.old.SEALS.values()):
                with patch.object(x.media, 'CCM_DUAL_SEAL', seal):
                    self.assertFalse(x.report(x.CCM_DUAL_TRIAL)['complete'])
            probe.assert_not_called()
            read.assert_not_called()

    def test_ccm_dual_uses_two_fresh_images_and_normal_child_initialization(self):
        self.protected_window(x.CCM_DUAL_TRIAL)

    def test_parent_uses_unchanged_g_fresh_t_and_selected_suite(self):
        self.protected_window(x.PARENT_IV_TRIAL)

    def protected_window(self, name):
        variant = name == x.PARENT_IV_TRIAL
        dual = name == x.CCM_DUAL_TRIAL
        if dual:
            plan, seal, pc = x.old.t.ccm_dual_plan(), 'CCM_DUAL_SEAL', 0x34a5ba
            build, image, xip = x.CCM_DUAL_BUILD, x.old.t.CCM_DUAL_ELF, x.old.t.CCM_DUAL_READBACK
        elif variant:
            plan, seal, pc = x.old.t.parent_iv_plan(), 'PARENT_IV_SEAL', 0x349dfa
            build, image, xip = x.PARENT_IV_BUILD, x.old.t.PARENT_IV_ELF, x.old.t.PARENT_IV_READBACK
        else:
            plan, seal, pc = x.old.t.ac1_plan(), 'AC1_SEAL', 0x349c7a
            build, image, xip = x.AC1_BUILD, x.AC1_ELF, x.AC1_READBACK
        raw = (b'[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=1 query=1c07 status=0 masks=01010302 readback=1 irq=0\r\n'
               b'[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=0 auth=1 enc=0 protection=0 initiator=0 irq=0\r\n'
               b'[AUDIOCTRL] QUERY_SUITE_SELECTED version=1 generation=1 conn=0 acb=0 cipher=1 kdf=1 integrity=0 protection=3840 irq=0\r\n'
               b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=1 conn=0 acb=0 auth_seen=1 pair_seen=1 protection=3840 sealed=1 irq=0\r\n'
               b'RX_EDGE')
        tag = b'[AUDIOCTRL] PARENT_IV_RETIRED version=1\r\n'
        if variant:
            raw += b'\r\n' + tag
        signed = x.old.t.CCM_SELECTOR_SIGNED if dual else x.old.t.MEMBER_AUTH_SIGNED
        def run(candidate=plan, data=raw, ap1=xip, elf=image, g=signed, after=x.old.t.CCM_SELECTOR_AFTER):
            def fixture(window, out, *, seal):
                self.assertEqual((window, seal), (name, 'e'*64))
                out.update(t_ap1=ap1, t_elf=elf, g_signed=g)
                if dual:
                    out.update(g_readback_sha256=after)
                return data, candidate, None, None, None
            with patch.object(x.old, 'read_window', side_effect=fixture):
                result = x.report(name)
                self.assertFalse(result['complete'])
                return result
        with patch.object(x.media, seal, 'e'*64, create=True), patch.object(
                x, 'checked_edge_pc', return_value=pc) as site, patch.object(
                x.media, 'tx_pd_startup', side_effect=ValueError('fixture ends at startup')) as startup:
            run(candidate=x.old.t.member_auth_plan())
            run(candidate=plan | dict(vendor_ac1_version=True))
            run(candidate=plan | dict(hi3372_trial=x.AC1_TRIAL))
            run(data=raw.replace(b'RX_EDGE', b''))
            run(data=raw.replace(b'cipher=1', b'cipher=2'))
            run(ap1=x.RX_EDGE_READBACK)
            run(elf=x.RX_EDGE_ELF)
            run(g=x.old.t.MEMBER_QUEUE_SIGNED)
            run(data=raw + tag)
            if dual:
                run(candidate=x.old.t.parent_iv_plan())
                run(candidate=x.old.t.ac1_plan())
                run(candidate=plan | dict(ccm_dual_version=True))
                run(candidate=plan | dict(hi3372_trial=x.MEMBER_AUTH_TRIAL))
                run(g=x.old.t.MEMBER_AUTH_SIGNED)
                run(after=x.old.t.MEMBER_AUTH_AFTER)
                run(elf=x.AC1_ELF)
                run(ap1=x.old.t.PARENT_IV_READBACK)
            if variant:
                run(candidate=x.old.t.ac1_plan())
                run(candidate=plan | dict(vendor_parent_iv_version=True))
                run(ap1=x.AC1_READBACK)
                run(elf=x.AC1_ELF)
                run(data=raw.replace(tag, b''))
            startup.assert_not_called()
            result = run()
            self.assertEqual(result['normal_retire_pc'], pc)
            self.assertTrue(result['t_cm_selection']['both_enabled'])
            site.assert_called_with(x.old.BASE / build)
            startup.assert_called_once_with(raw)

    @unittest.skipUnless((x.old.BASE / x.AC1_BUILD / 'manifest.json').is_file(), 'AC1 ELF archive required')
    def test_real_ac1_build_clock_callers_and_rx_before_rejection(self):
        self.linked_sites(x.AC1_BUILD, 0x349c7a, 0x6eae4, 0x337680, 0)

    @unittest.skipUnless((x.old.BASE / x.PARENT_IV_BUILD / 'manifest.json').is_file(), 'PARENT_IV ELF required')
    def test_real_parent_clock_callers_and_rx_before_rejection(self):
        self.linked_sites(x.PARENT_IV_BUILD, 0x349dfa, 0x6ec64, 0x337800, 0xb8)

    @unittest.skipUnless((x.old.BASE / x.CCM_DUAL_BUILD / 'manifest.json').is_file(), 'CDC1 ELF required')
    def test_real_dual_clock_callers_edge_and_selector_before_admission(self):
        self.linked_sites(x.CCM_DUAL_BUILD, 0x34a5ba, 0x6f424, 0x337fc0, None)

    def linked_sites(self, build, expected, size, base, shift):
        from native_prepare_evidence import section_bytes
        root = x.old.BASE / build
        self.assertEqual(x.checked_edge_pc(root), expected)
        elf = (root/'ws63-audio.elf').read_bytes()
        symbols = (root/'symbols.txt').read_text()
        with self.assertRaises(ValueError):
            x.edge_return_pc(elf, symbols)  # stale RX_EDGE layout
        with self.assertRaises(ValueError):
            x.edge_return_pc(elf, symbols, build=x.AC1_BUILD if shift else x.PARENT_IV_BUILD)
        host = bytearray(section_bytes(elf, dict(index=21, address=0x238690, size=size)))
        btc = bytearray(section_bytes(elf, dict(index=24, address=base, size=0x235ea)))
        def pc(text=symbols):
            with patch('native_prepare_evidence.section_bytes', side_effect=[host, btc]):
                return x.edge_return_pc(b'', text, build=build)
        self.assertEqual(pc(), expected)
        if build == x.CCM_DUAL_BUILD:
            edge, free = 0x27f702, 0x28fff0
            sites = (0x278f16, 0x278f20, 0x278f24, 0x34a560, 0x34a5b6, 0x34b328,
                     0x2805f0, 0x2805f4, 0x28062e, 0x28065c, 0x28067c, 0x2806b2, 0x2806d6,
                     0x2806da, 0x2806de, 0x2806e8, 0x27f72a, 0x27f776)
        else:
            edge, free = 0x27f4e6+shift, 0x28fd50+shift
            sites = tuple(site+(base-0x337680 if site >= 0x337680 else shift)
                          for site in (0x278cf6, 0x278d00, 0x278d04, 0x349c20, 0x349c76, 0x34a9e8,
                                       0x2803d6, 0x2803da, 0x280446, 0x280464, 0x27f50e, 0x27f55a))
        row = f'{edge:08x} 00000092 t rxpd_edge'
        for wrong in (symbols.replace(row, row.replace(' t ', ' T ')),
                      symbols.replace(f'{free:08x}', '0028f9c4'), symbols + row + '\n'):
            with self.assertRaisesRegex(ValueError, 'FUNC identity'):
                pc(wrong)
        for site in sites:
            data, i = (btc, site-base) if site >= base else (host, site-0x238690)
            data[i] ^= 1
            with self.subTest(site=hex(site)), self.assertRaises(ValueError):
                pc()
            data[i] ^= 1


class TicketEvidence(unittest.TestCase):
    def setUp(self):
        self.scope = dict(parent=3, source=2, epoch=42, handle=1)
        self.values = [
            [1, 10, 10, 8000, 8000, 1, 264, 255, 0, 1],
            [2, 11, 12, 8028, 8028, 129, 136, 255, 31, 31],
            [3, 12, 12, 8000, 8028, 129, 264, 255, x.HALF, 0],
            [4, 13, 13, 8028, 8028, 1, 264, 255, 0, x.MASK]]
        self.ledger = dict(raw00=2, raw80=1, raw08=0, raw88=1, returned=4, last8=1, last10=264)
        self.first = [dict(ticket=i, event=e, retire_delta=r-e, pd=p, head=h,
                      words=dict(retire_event=r,r8=a,r10=b)) for i,e,r,p,h,a,b,*_ in self.values]

    def raw(self):
        header = (b'[AUDIOPCM] TX_RETIRE_TRACK version=1 parent=3 source=2 epoch=42 handle=1 count=4 '
                  b'capacity=300 overflow=0 words=12 irq=0\r\n')
        data = [x.WORD.pack(*r).hex().encode() for r in self.values]
        return header + b''.join(b'[AUDIOPCM] TX_RETIRE_BLOCK offset=%d data='%i
                                 + b''.join(data[i:i+3]) + b'\r\n' for i in (0,3))

    def test_equal_half_range_wrap_and_late(self):
        rows = x.decode(self.raw(), self.scope, 4)
        self.assertEqual([r['delta'] for r in rows], [x.MASK, 0, x.HALF, 1])
        self.assertEqual([r['deadline_met'] for r in rows], [False,True,True,True])
        self.assertTrue(x.reconcile(rows,self.first,self.ledger,10,13))
        self.assertEqual(rows[2]['head_owner'], 'previous_candidate')

    def test_missing_coverage_is_not_a_deadline(self):
        self.values[0][7] ^= 8
        rows = x.decode(self.raw(), self.scope, 4)
        self.assertIsNone(rows[0]['deadline_met'])
        self.assertFalse(x.reconcile(rows,self.first,self.ledger,10,13))

    def test_cross_owner_offset_and_corruption(self):
        raw = self.raw()
        for bad in (raw[:-1], raw+raw, raw.replace(b'offset=3',b'offset=2'),
                    raw.replace(b'overflow=0', b'overflow=1'),raw.replace(b'epoch=42',b'epoch=41'),
                    raw.replace(b'data=',b'data=e'), raw.replace(b'irq=0',b'irq=1')):
            with self.assertRaises(ValueError):
                x.decode(bad,self.scope,4)
        self.values[1][0] = 1
        with self.assertRaises(ValueError):
            x.decode(self.raw(), self.scope, 4)

    def test_first_and_all_tickets_are_independent(self):
        rows = x.decode(self.raw(),self.scope,4)
        for index,field in ((0,'r10'),(1,'pd'),(2,'head'),(3,'event')):
            changed=copy.deepcopy(rows)
            changed[index][field]+=1
            with self.assertRaises(ValueError):
                x.reconcile(changed,self.first,self.ledger,10,13)
        with self.assertRaises(ValueError):
            x.reconcile(rows,self.first,dict(self.ledger,raw00=1,raw80=2),10,13)

    def test_prediction_disagreement_keeps_observations(self):
        rows = x.decode(self.raw(),self.scope,4)
        x.reconcile(rows,self.first,self.ledger,10,13)
        predictions=[dict(event=i, code='1', t_2mhz_rf=2) for i in range(14)]
        track=dict(first=0, codes='1'*14, legend={'1':dict(kind='clean_zero')})
        result=x.assess(rows, track, predictions, self.ledger)
        self.assertEqual(result['controls']['0']['mismatches'],[2,3])
        self.assertFalse(result['controls']['1']['supported'])
        self.assertEqual(result['distributions']['retire_index_match'],{'True':4})
        track['legend']['1']['kind']='clean_nonzero'
        self.assertFalse(x.assess(rows,track,predictions,self.ledger)['controls']['0']['supported'])

    def test_unsealed_experiment(self):
        with patch.object(x.media, 'TX_RETIRE_SEAL', None):
            self.assertEqual(x.report()['reason'], 'window not sealed')

    def test_history_needs_its_own_window_and_signature(self):
        with patch.object(x.media, 'MEMBER_HISTORY_SEAL', None):
            self.assertEqual(x.report(x.MEMBER_HISTORY_TRIAL)['reason'],'window not sealed')
        with patch.object(x.media, 'MEMBER_HISTORY_SEAL', x.media.TX_RETIRE_SEAL), patch.object(
                x, 'check_tx_retire_build'), patch.object(x.old,'read_window',
                return_value=(b'',x.old.t.tx_retire_plan(),None,None,None)) as read:
            result=x.report(x.MEMBER_HISTORY_TRIAL)
            self.assertEqual(result['reason'],'different member history observation window')
            self.assertEqual(read.call_args.args[0],x.MEMBER_HISTORY_TRIAL)
        self.assertEqual(x.report('../copied')['reason'],'unsupported paired window')

    @unittest.skipUnless((x.old.BASE / x.MEMBER_HISTORY_TRIAL / 'SHA256SUMS').is_file(),
                         'sealed second G archive required')
    def test_history_does_not_erase_unclassified_rx(self):
        report=x.report(x.MEMBER_HISTORY_TRIAL)
        self.assertTrue(report['complete'], report.get('reason'))
        self.assertEqual((report['loads'],report['ledger']['returned']), (98,98))
        for shift in ('-1','0','1'):
            control=report['controls'][shift]
            self.assertFalse(control['supported'])
            self.assertEqual((control['event'],control['item']['signature']), (59,0xa000))
        with patch.object(x.media,'MEMBER_HISTORY_SEAL',x.media.TX_RETIRE_SEAL):
            self.assertFalse(x.report(x.MEMBER_HISTORY_TRIAL)['complete'])

    def test_coarse_domain_wrap_and_exact_half(self):
        self.assertEqual(x.relative_tick(1, x.MASK), 2)
        self.assertEqual(x.relative_tick(x.MASK + (1 << 30), 1), -2)
        self.assertEqual(x.relative_tick(0, (1 << 30) + 2), -2)
        with self.assertRaises(ValueError):
            x.relative_tick(x.HALF, 0)

    def test_two_retirements_are_one_group_and_use_retirement_rx(self):
        r = x.decode(self.raw(), self.scope, 4)
        a = x.MASK-800
        for v in r:
            v['adjusted'] = (a + 80*v['retire_event'] + 26) & x.MASK
            v['deadline'] = (a + 80*v['event'] + 18) | (1 << 30)
        track = dict(first=0, codes='1'*11+'211', legend={
            '1': dict(kind='clean_zero'), '2': dict(kind='error', signature=0x8010, raw11=324)})
        c = x.clock_groups(r, track, a, 80)
        self.assertEqual(c['dual_returns'], 1)
        self.assertEqual(c['by_rx_class'], {'clean_zero': {26: 3}})
        self.assertEqual(c['deadline_from_program_group'], {18: 4})
        self.assertEqual(c['groups'][1]['tickets'], [2, 3])
        for period in (40, 160):
            with self.assertRaises(ValueError):
                x.clock_groups(r, track, a, period)
        r[1]['adjusted'] += 1
        with self.assertRaisesRegex(ValueError, 'split samples'):
            x.clock_groups(r, track, a, 80)

    def test_outlet_requires_parked_source_and_valid_time_order(self):
        line = (b'[AUDIOPCM] QUERY_FAULT_DETAIL version=1 parent=3 child=42 handle=1 begin_us=100 '
                b'end_us=150 tx_final=1 raw=1 ledger=1 radio=1 irq=0\r\n')
        source = dict(observation_pass=True, source_exercised=True,
                      record=dict(parent=3, generation=2, last_us=70, stop_observed_us=75,
                                  captured_us=90, emitted_us=170))
        with patch('secure_pcm_evidence.fault_source_observation', return_value=source):
            self.assertEqual(x.fault_outlet(line,self.scope)['output_wall_us'],50)
            for bad in (line+line, line.replace(b'end_us=150', b'end_us=98'),
                        line.replace(b'begin_us=100', b'begin_us=85'),line.replace(b'parent=3',b'parent=2'),
                        line.replace(b'raw=1',b'raw=0')):
                with self.assertRaises(ValueError):
                    x.fault_outlet(bad, self.scope)

    def test_judge_precedes_program_and_positive_bound_is_strict(self):
        budget=dict(role=1,valid=1,env_events=1,sed62=1,sed98=4353,sed100=26,sed156=13)
        r=x.decode(self.raw(),self.scope,4)
        r[1]['adjusted']=x.MASK-2
        r[2]['deadline']=11
        r[3]['retire_event']+=1
        self.assertEqual(x.after_program(r,budget),{'same_event':2,'unresolved':2})
        self.assertEqual(r[1]['coarse_lower_bound'],0)
        r[2]['deadline']-=1
        self.assertEqual(x.after_program(r,budget),{'same_event':2,'later_clock':1,'unresolved':1})
        self.assertEqual(r[1]['coarse_lower_bound'],1)
        with self.assertRaises(ValueError):
            x.after_program(r,dict(budget,sed62=2))
        r[2]['head']=r[2]['pd']
        self.assertEqual(x.after_program(r,budget)['unresolved'],2)

    @unittest.skipUnless((x.old.BASE / x.TX_RETIRE_TRIAL / 'SHA256SUMS').is_file(),
                         'sealed retirement archive required')
    def test_measured_ticket_counts_are_separate_from_media_success(self):
        report=x.report()
        self.assertTrue(report['complete'],report.get('reason'))
        self.assertEqual(report['loads'],98)
        self.assertEqual(report['after_program'],{'same_event':41,'later_clock':51,'unresolved':6})
        self.assertEqual([report['controls'][str(i)]['matches'] for i in x.old.SHIFTS],[65,98,66])
        self.assertEqual(len(report['group_clock']['groups']),85)
        self.assertEqual(report['group_clock']['dual_returns'],13)
        self.assertEqual(report['fault_output']['output_wall_us'],2172229)


if __name__=='__main__':
    unittest.main()
