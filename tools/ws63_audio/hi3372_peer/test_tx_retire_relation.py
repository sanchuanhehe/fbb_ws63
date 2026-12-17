import hashlib
import unittest

import tx_retire_relation as r


class Relation(unittest.TestCase):
    def setUp(self):
        # Local legend intentionally differs from the typical archived code order.
        self.track = dict(first=9, codes='431254', legend={
            '1': dict(kind='error', signature=0x8010, raw11=324),
            '2': dict(kind='error', signature=0x8008, raw11=324),
            '3': dict(kind='clean_zero'),
            '4': dict(kind='error', signature=0x8001, raw11=0),
            '5': dict(kind='clean_zero')})
        self.first = [dict(ticket=i+1, event=10+i, observed=b, retire_delta=int(b == 'raw88'))
                      for i, b in enumerate(['raw00', 'raw88', 'raw80', 'raw00'])]
        self.ledger = dict(raw00=2, raw80=1, raw08=0, raw88=1)

    def compare(self, shift=0):
        return r.compare(self.track, 10, 13, self.first, self.ledger, shift)

    def test_raw_status_bit_order(self):
        self.assertEqual([r.raw_bucket(a, b) for b in (8, 136) for a in (64, 192)], list(r.BINS))

    def test_start_has_no_programmed_predecessor(self):
        result = self.compare()
        self.assertTrue(result['ledger_match'])
        self.assertEqual(result['predicted_by_base'], ['raw00', 'raw88', 'raw80', 'raw00'])
        self.assertEqual([s['rx_class'] for s in result['first_four']],
                         ['clean_zero', '0x8010', '0x8008', 'clean_zero'])
        self.assertTrue(all(s['bucket_match'] and s['delta_match'] for s in result['first_four']))

    def test_controls_keep_tx_fixed_and_reset_rx_predecessor(self):
        for shift, values in [(-1, ['raw88', 'raw80', 'raw88', 'raw80']),
                              (1, ['raw88', 'raw80', 'raw00', 'raw88'])]:
            result = self.compare(shift)
            self.assertEqual(result['predicted_by_base'], values)
            self.assertFalse(result['ledger_match'])
            self.assertEqual([s['rx_event'] for s in result['first_four']], list(range(10+shift, 14+shift)))

    def test_preserve_ledger_and_individual_disagreement(self):
        self.ledger.update(raw00=1, raw08=1)
        self.first[0]['retire_delta'] = 1
        self.first[1]['observed'] = 'raw08'
        result = self.compare()
        self.assertTrue(result['supported'])
        self.assertFalse(result['ledger_match'])
        self.assertEqual(result['predicted_minus_observed'], dict(raw00=1, raw08=-1, raw80=0, raw88=0))
        self.assertFalse(result['first_four'][0]['delta_match'])
        self.assertFalse(result['first_four'][1]['bucket_match'])

    def test_same_histogram_is_not_individual_agreement(self):
        self.track['codes'] = '433124'
        result = self.compare()
        self.assertTrue(result['ledger_match'])
        self.assertFalse(result['first_four'][1]['bucket_match'])

    def test_unknown_and_clean_nonzero_are_never_binned(self):
        for item in [dict(kind='clean_nonzero'), dict(kind='error', signature=0xa000, raw11=0),
                     dict(kind='error', signature=0xa000, raw11=1137),
                     dict(kind='error', signature=0x8001, raw11=324),
                     dict(kind='error', signature=0x8010, raw11=0)]:
            with self.subTest(item=item):
                self.track['legend']['1'] = item
                result = self.compare()
                self.assertFalse(result['supported'])
                self.assertEqual(result['event'], 11)
                self.assertNotIn('predicted', result)

    def test_control_boundary_cannot_wrap_or_clip(self):
        self.track['first'] = 10
        self.track['codes'] = '3125'
        self.assertTrue(self.compare()['supported'])
        self.assertEqual(self.compare(-1)['reason'], 'missing RX index')
        self.assertEqual(self.compare(1)['reason'], 'missing RX index')


class ParentOutlet(unittest.TestCase):
    tx = dict(scope=dict(parent=1), handle=7, epoch=5)
    quiet = b'native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 rx_used=0 txpd=0 buffers=0 irq=0\n'

    def test_normal_one_exclusive_stop_with_both_owners_quiet(self):
        raw = (b'[AUDIOPCM] END node=2 fault=0 irq=0\n'
               b'[AUDIOPCM] TX_DRAIN_SCOPE version=1 generation=1 started=1 ended=1 collisions=0 held=0 irq=0\n'
               b'[AUDIOPCM] TX_LEDGER generation=1 valid=1 submitted=300 programmed=300 returned=300 '
               b'cancelled=0 expired=0 security=0 collected=300 free=2 queued=0 inflight=0 done=0 irq=0\n'
               b'[AUDIOPCM] RX_DRAIN_SCOPE version=1 generation=1 native_epoch=5 owner_epoch=5 handle=7 '
               b'kind=0 cookie=1 sequence=1 epoch=9 started=1 ended=1 held=0 initialized=0 periodic_used=0 irq=0\n'
               b'[AUDIOPCM] RX_DRAIN_NATIVE version=1 blocked_descriptors=0 discarded_copies=0 '
               b'scope=component-lifetime-not-air irq=0\n'
               b'[AUDIOPCM] RX_NATIVE released=100 stale=0 used=0 irq=0\n'
               b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 term_failed=0 ' + self.quiet)
        self.assertEqual(r.parent_drain(raw, self.tx), 'stop')
        for key in (b'ended=1', b'collisions=0', b'owner_epoch=5', b'handle=7', b'free=2',
                    b'collected=300', b'txpd=0', b'term_failed=0', b'periodic_used=0'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.parent_drain(raw.replace(key, key[:-1]+b'4', 1), self.tx)
        with self.assertRaises(ValueError):
            r.parent_drain(raw + b'[AUDIOPCM] QUERY_FAULT_DETAIL version=1\n', self.tx)

    def test_fault_must_not_be_relabelled_as_stop(self):
        raw = (b'[AUDIOPCM] END node=2 fault=-8 irq=0\n'
               b'[AUDIOPCM] FAULT_SOURCE_RUN version=1\n[AUDIOPCM] QUERY_FAULT_DETAIL version=1\n'
               b'[AUDIOCTRL] SERVICE_CHANNEL_FAULT_RETIRED generation=1 epoch=5 fault=-8 native_fault=-8 '
               b'owner_fault=-8 state=6 native_retired=1 tx_queued=0 tx_inflight=0 tx_done=0 parent_alive=0 '
               + self.quiet)
        self.assertEqual(r.parent_drain(raw, self.tx), 'fault')
        for key in (b'epoch=5', b'tx_done=0', b'native_retired=1', b'generation=1', b'FAULT_SOURCE_RUN '):
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.parent_drain(raw.replace(key, key[:-1]+b'3'), self.tx)
        with self.assertRaises(ValueError):
            r.parent_drain(raw.replace(b'node=2 fault=-8', b'node=2 fault=0'), self.tx)


class CaptureBoundary(unittest.TestCase):
    def setUp(self):
        self.active = r.t.BOOT + b'\n' + r.t.ANNOUNCE
        self.raw = self.active * 2
        self.receipt = dict(serial=r.t.SERIAL, query_media=True, start_seen=True, nominal_source_ms=3000,
                            window_seconds=30, boot_count=1, uart_sha256=hashlib.sha256(self.raw).hexdigest(),
                            reset_boundary=dict(version=1, offset=len(self.active), held_observed_s=.5,
                                                quiet_observed_s=.2, uart_offsets={r.t.SERIAL: len(self.active)}))
        self.marker = dict(serial=r.t.SERIAL, text=r.t.ANNOUNCE.decode(), uart_offset=self.raw.rindex(r.t.ANNOUNCE))

    def test_auth_seals_fresh_readback_witnesses_despite_same_image(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import media_evidence as media
        with tempfile.TemporaryDirectory() as tmp, patch.object(r, 'BASE', Path(tmp)):
            name = r.t.MEMBER_AUTH_TRIAL
            root = Path(tmp)/name
            plan = r.t.member_auth_plan()
            image = dict(image=plan['ws63_signed'], package_sha256=plan['ws63_package'],
                         verified_scope=plan['ws63_flash_range'], readback_sha256=r.t.RX_EDGE_READBACK)
            files = {'plan.json':plan, 'observe/result.json':self.receipt | image,
                     'observe/announce-request.json':self.marker, 'observe-exits.json':dict(ws63=0,fangge=0),
                     str(r.UART):self.raw, 'readback309/result.json':b'result',
                     'readback309/readback.cfg':b'cfg', 'readback309/openocd.log':b'log'}
            entries = [r.t.RX_EDGE_READBACK+'  ./readback309/application.bin']
            for key, value in files.items():
                path = root/key
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(value if isinstance(value,bytes) else json.dumps(value).encode())
                entries.append(hashlib.sha256(path.read_bytes()).hexdigest()+'  ./'+key)
            manifest = root/'SHA256SUMS'
            manifest.write_text('\n'.join(entries)+'\n')
            seal = hashlib.sha256(manifest.read_bytes()).hexdigest()
            with patch.object(media,'MEMBER_AUTH_SEAL',seal), patch.object(r.t,'verified_announcer',return_value=image):
                with self.assertRaises(ValueError):
                    r.read_window(name,{},seal=media.MEMBER_QUEUE_SEAL)
                summary = {}
                self.assertEqual(r.read_window(name,summary,seal=seal)[0], self.active)
                self.assertEqual(summary['t_ap1_receipt_sha256'], hashlib.sha256(b'result').hexdigest())
                for key in ('readback309/result.json', 'readback309/readback.cfg', 'readback309/openocd.log'):
                    (root/key).write_bytes(b'earlier')
                    with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'hash mismatch'):
                        r.read_window(name,{},seal=seal)
                    (root/key).write_bytes(files[key])

    def test_ac1_uses_only_this_boot_and_its_own_full_xip(self):
        self.full_readback('AC1', r.t.ac1_plan)

    def test_parent_uses_only_this_boot_and_its_own_full_xip(self):
        self.full_readback('PARENT_IV', r.t.parent_iv_plan)

    def test_ccm_dual_two_installations_and_no_prior_selector(self):
        self.full_readback('CCM_DUAL', r.t.ccm_dual_plan)

    def full_readback(self, tag, plan_fn):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import media_evidence as media
        name = getattr(r.t, tag + '_TRIAL')
        dual = tag == 'CCM_DUAL'
        end = r.t.CCM_DUAL_END if dual else 0x3c5000 if tag == 'AC1' else 0x3c6000
        self.assertEqual(r.t._readback_end(name), end)
        app = b'A'*(end-0x230000)
        digest = hashlib.sha256(app).hexdigest()
        with tempfile.TemporaryDirectory() as tmp, patch.object(r, 'BASE', Path(tmp)), \
                patch.object(r.t, tag + '_READBACK', digest):
            root = Path(tmp) / name
            plan = plan_fn()
            self.assertEqual((plan['hi3372_trial'], plan['ws63_trial']), (name if dual else r.t.MEMBER_AUTH_TRIAL, name))
            self.assertEqual(plan['ws63_flash_range'], [0x230000, end])
            image = dict(image=plan['ws63_signed'], package_sha256=plan['ws63_package'],
                         verified_scope=plan['ws63_flash_range'], readback_sha256=digest)
            files = {'plan.json':plan, 'observe/result.json':self.receipt | image,
                     'observe/announce-request.json':self.marker, 'observe-exits.json':dict(ws63=0,fangge=0),
                     str(r.UART):self.raw, 'readback309/result.json':b'result',
                     'readback309/readback.cfg':b'cfg', 'readback309/openocd.log':b'log',
                     'readback309/application.bin':app}
            if dual:
                files['observed-3372/result.json'] = dict(paired_ws63=image, hi3372_signed_sha256=plan['signed'])
                for key in ('before.bin', 'after.bin', 'before-extension.bin', 'events.jsonl'):
                    files['flash3372/'+key] = key.encode()
            def seal_files():
                entries = []
                for key, value in files.items():
                    path = root/key
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
                    entries.append(hashlib.sha256(path.read_bytes()).hexdigest()+'  ./'+key)
                manifest = root/'SHA256SUMS'
                manifest.write_text('\n'.join(entries)+'\n')
                return hashlib.sha256(manifest.read_bytes()).hexdigest()
            def read(seal):
                with patch.object(media, tag + '_SEAL', seal, create=True), patch.object(
                        r.t, 'verified_announcer', return_value=image):
                    if dual:
                        with patch.object(r.g, 'check_refresh_receipt') as check, patch.object(
                                r.g, 'service_install', return_value=r.g.CCM_SELECTOR_RELEASE) as install:
                            result = r.read_window(name, {}, seal=seal)
                            check.assert_called_once_with(root, files['observed-3372/result.json'])
                            install.assert_called_once_with(root/'flash3372',
                                Path(tmp)/'hi3372-ccm-select-20261216/checked/application.elf')
                            return result[0]
                    return r.read_window(name, {}, seal=seal)[0]
            seal = seal_files()
            self.assertEqual(read(seal), self.active)
            with self.assertRaises(ValueError):
                read(media.MEMBER_AUTH_SEAL)
            for key in ('readback309/result.json', 'readback309/readback.cfg',
                        'readback309/openocd.log', 'readback309/application.bin'):
                (root/key).write_bytes(b'stale')
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'hash mismatch'):
                    read(seal)
                (root/key).write_bytes(files[key])
            files['readback309/application.bin'] = app[:-1]
            with self.assertRaisesRegex(ValueError, 'short ' + tag):
                read(seal_files())
            files['readback309/application.bin'] = app
            files[str(r.UART)] = b'QUERY_SUITE_' + self.raw[len(b'QUERY_SUITE_'):]
            files['observe/result.json']['uart_sha256'] = hashlib.sha256(files[str(r.UART)]).hexdigest()
            with self.assertRaisesRegex(ValueError, 'AP1 or boot'):
                read(seal_files())

            if dual:
                files[str(r.UART)] = self.raw
                files['observe/result.json']['uart_sha256'] = hashlib.sha256(self.raw).hexdigest()
                seal = seal_files()
                for key in ('flash3372/after.bin', 'flash3372/before-extension.bin', 'observed-3372/result.json'):
                    (root/key).write_bytes(b'stale')
                    with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'hash mismatch'):
                        read(seal)
                    seal = seal_files()
                files['observed-3372/result.json']['hi3372_signed_sha256'] = r.t.MEMBER_AUTH_SIGNED
                with self.assertRaisesRegex(ValueError, 'crossed CCM_DUAL'):
                    read(seal_files())
                files['observed-3372/result.json']['hi3372_signed_sha256'] = plan['signed']
            if tag == 'PARENT_IV' or dual:
                stale = b'CCM_SELECTOR_RETIRED ' if dual else b'PARENT_IV_RETIRED '
                files[str(r.UART)] = stale + self.raw[len(stale):]
                files['observe/result.json']['uart_sha256'] = hashlib.sha256(files[str(r.UART)]).hexdigest()
                with self.assertRaisesRegex(ValueError, 'AP1 or boot'):
                    read(seal_files())

    def test_stale_prefix_is_outside_gate(self):
        self.assertEqual(r.active_uart(self.raw, self.receipt, self.marker), self.active)
        self.receipt['reset_boundary'].update(offset=0, uart_offsets={r.t.SERIAL: 0})
        with self.assertRaisesRegex(ValueError, 'boot or announcement'):
            r.active_uart(self.raw, self.receipt, self.marker)

    def test_missing_or_false_boundaries(self):
        for patch in [dict(offset=True), dict(offset=-1), dict(offset=0),
                      dict(uart_offsets={}), dict(quiet_observed_s=.19), dict(held_observed_s=.49)]:
            receipt = dict(self.receipt, reset_boundary={**self.receipt['reset_boundary'], **patch})
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                r.active_uart(self.raw, receipt, self.marker)
        with self.assertRaises(ValueError):
            r.active_uart(self.raw + b'!', self.receipt, self.marker)
        with self.assertRaises(ValueError):
            r.active_uart(self.raw, self.receipt, dict(self.marker, uart_offset=1))


@unittest.skipUnless((r.BASE / r.t.MEMBER_CLOCK_TRIAL / r.UART).is_file(), 'sealed lab evidence unavailable')
class SealedEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = r.report()
        cls.windows = {w['window']: w for w in cls.result['windows']}
        cls.raw = (r.BASE / r.t.MEMBER_CLOCK_TRIAL / r.UART).read_bytes()
        cls.pc = r.BUILDS[r.t.IV_LAST_ELF][-1]

    def test_real_coverage_and_failures(self):
        summary = self.result['summary']
        self.assertEqual(summary['eligible'], 12)
        self.assertEqual(summary['excluded'], [r.t.REJECT_TRIAL])
        self.assertEqual(summary['loads'], 1178)
        self.assertEqual(summary['observed'], dict(raw00=261, raw80=97, raw08=0, raw88=820))
        for shift, expected in [('-1', (3, 32, 36)), ('0', (12, 48, 48)), ('1', (3, 35, 38))]:
            c = summary['comparisons'][shift]
            self.assertEqual(c['first_four_compared'], 48)
            self.assertEqual((c['ledger_matches'], c['bucket_matches'], c['delta_matches']), expected)
            self.assertEqual(len(c['ledger_failures']), 12 - expected[0])
            self.assertFalse(c['unsupported'])

    def test_real_anchors_and_unknowns(self):
        w = self.windows[r.t.TX_WIRE_TRIAL]
        self.assertEqual((w['lo'], w['hi']), (14, 111))
        for name in (r.t.HOST_CANCEL_TRIAL, r.t.MEMBER_CLOCK_TRIAL):
            w = self.windows[name]
            self.assertEqual((w['lo'], w['hi'], w['longest_residency']['event']), (13, 111, 110))
        self.assertEqual([s['observed'] for s in w['first_four']], ['raw00', 'raw00', 'raw88', 'raw80'])
        self.assertTrue(w['first_four'][3]['preceding_owned_head'])
        self.assertEqual([(w['window'], v['event'], v['item']['signature'], v['item']['raw11'])
                          for w in self.windows.values() if w['eligible'] for v in w['unclassified']],
                         [(r.t.INSTALL_CHECK_TRIAL, 4, 0xa000, 1137), (r.t.LINK_CHECK_TRIAL, 5, 0xa000, 0)])

    def test_negative_control_keeps_cancellation_and_other_caller(self):
        w = self.windows[r.t.REJECT_TRIAL]
        self.assertFalse(w['eligible'])
        self.assertEqual(w['ledger']['cancelled'], 1)
        self.assertEqual(w['ledger']['raw08'], 1)
        self.assertEqual([s['event'] for s in w['excluded_startup']], [13, 14, 15, 16])
        self.assertEqual([(s['context'], s['samples']) for s in w['sources']], [(0, 9), (2, 1)])
        self.assertIn('cancelled', w['reason'])
        self.assertIn('mixed', w['reason'])
        self.assertNotIn('comparisons', w)

    def test_sparse_or_unbound_inputs(self):
        for old, new in [
                (b'descriptor_base=112 wire_base=111', b'descriptor_base=113 wire_base=112'),
                (b'armed=1 prog4=', b'armed=0 prog4='),
                (b'TX_STARTUP_SCOPE parent=1', b'TX_STARTUP_SCOPE parent=2'),
                (b'TX_COUNTER_SCOPE generation=1', b'TX_COUNTER_SCOPE generation=2'),
                (b'TX_RESIDENCY_ORIGIN generation=1 source_generation=1',
                 b'TX_RESIDENCY_ORIGIN generation=1 source_generation=2'),
                (b'TX_RAW_SCOPE generation=1', b'TX_RAW_SCOPE generation=2'),
                (b'TX_RAW_SOURCE slot=0', b'TX_RAW_SOURCE slot=1'),
                (b'new_packets=1 used=1', b'new_packets=2 used=1'),
                (b'cancelled=0 expired=0 security=0 collected=99', b'cancelled=1 expired=0 security=0 collected=99'),
                (b'TX_LEDGER generation=1', b'MISSING_LEDGER generation=1')]:
            with self.subTest(old=old):
                raw = self.raw.replace(old, new, 1)
                self.assertNotEqual(raw, self.raw)
                with self.assertRaises(ValueError):
                    r.program_span(raw, r.tx_pd_startup(raw), self.pc, {})

    def test_radio_readback_belongs_to_parent_not_child_epoch(self):
        w = self.windows[r.t.MEMBER_CLOCK_TRIAL]
        m = r.replay(self.raw, require_event_track=True, **w['profile'])
        tx = r.tx_pd_startup(self.raw)
        m['identity'] = dict(m['identity'], child=7)
        start = dict(w['start'], epoch=7)
        tx['epoch'] = 7
        raw = self.raw.replace(b'NATIVE_EVENT_FENCE version=1 parent=1 child=1 ',
                               b'NATIVE_EVENT_FENCE version=1 parent=1 child=7 ')
        self.assertNotEqual(raw, self.raw)
        r.event_binding(raw, m, w['peer'], start, tx)
        for wrong in (self.raw, raw.replace(b'RADIO_BUDGET result=0 generation=1 ',
                                            b'RADIO_BUDGET result=0 generation=7 ')):
            with self.assertRaisesRegex(ValueError, 'event fence or budget'):
                r.event_binding(wrong, m, w['peer'], start, tx)

    def test_reject_unbound_start_installation_or_skipped_event(self):
        w = self.windows[r.t.MEMBER_CLOCK_TRIAL]
        m = r.replay(self.raw, require_event_track=True, **w['profile'])
        tx = r.tx_pd_startup(self.raw)
        for peer, start, raw in [(dict(w['peer'], label=1), w['start'], self.raw),
                                 (w['peer'], dict(w['start'], epoch=2), self.raw),
                                 (w['peer'], dict(w['start'], instant=m['anchor']+80), self.raw),
                                 (w['peer'], w['start'], self.raw.replace(b'normal=135 late=0 skipped=0',
                                                                          b'normal=135 late=0 skipped=1'))]:
            with self.assertRaises(ValueError):
                r.event_binding(raw, m, peer, start, tx)


if __name__ == '__main__':
    unittest.main()
