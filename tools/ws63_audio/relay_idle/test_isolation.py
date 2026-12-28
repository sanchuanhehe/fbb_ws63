"""Archived DUE records and synthetic Tcl reads. Never connects to hardware."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tkinter
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation as z
from isolation import G, T


class ArchivedOwners(unittest.TestCase):
    def review(self,*args):
        tool=Path(__file__).with_name('review_isolation.py')
        return subprocess.check_output([sys.executable,'-I','-B',str(tool),*args])

    def test_original_projection(self):
        legacy=self.review()
        self.assertEqual(hashlib.sha256(legacy).hexdigest(),
                         'dad26c99eeacda3ec1216c6f910323e57b0311f76810518a6dee965e6e974dcd')

    def test_unconnected_watch_can_still_claim_ingress(self):
        old=json.loads(self.review('--owner-paths'))
        new=json.loads(self.review('--watch-routing'))
        self.assertFalse(new['approval'])
        self.assertEqual(new['T301'],old['T301'])
        g=new['G305']
        self.assertEqual(g['owner']['cached_down'],0)
        self.assertEqual(g['projected']['ssap_bindings_0_watching'],1)
        self.assertEqual(g['projected']['ssap_bindings_0_link'],0)
        old_fw=old['G305']['firmware']
        fw=g['firmware']
        self.assertEqual(fw['byte_count']-old_fw['byte_count'],2092)
        self.assertEqual(fw['instruction_count']-old_fw['instruction_count'],740)
        self.assertEqual(len(fw['matched']),25)

    def test_owner_paths_preserve_unresolved_work(self):
        report=json.loads(self.review('--owner-paths'))
        for key in ('approval','wireless_idle_proven','task_progress_proven'):
            self.assertIs(report[key],False)
        for board,pc,watch in [('G305','0x2a10f6',1),('T301','0x2a1176',0)]:
            row=report[board]
            self.assertEqual(row['owner']['cached_pcm_watch'],watch)
            self.assertEqual(row['violations']['task_work_pending'],1)
            functions=row['firmware']['matched']
            self.assertEqual(len(functions),19)
            self.assertEqual(functions['ws63_native_ssap_watch_retire']['address'],pc)
            self.assertTrue({'retire_pcm_watch','cancel','execute','ws63_native_work_stop',
                             'ws63_audio_nmi_host_enter','ws63_audio_nmi_host_exit'}<=functions.keys())


class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner, cls.review, _ = z.d.helpers()
        cls.profiles = {}
        for sn in (G, T):
            old, details, allowed = z.shape(sn)
            anchor = old['history']['rows'][0]['fields'].copy()
            if sn == G:
                anchor.update(es_primary=0, es_primary_count=0)
            cls.profiles[sn] = (z.checked_config(sn, old, anchor, allowed),
                                old, details, allowed, anchor)

    def simulate(self, sn=G, edit=None, ordinal=0, cpu='running', anchor_update=None):
        cfg, old, details, allowed, anchor = self.profiles[sn]
        if anchor_update:
            anchor = dict(anchor, **anchor_update)
            cfg = z.checked_config(sn, old, anchor, allowed)
        code = cfg.decode().split('if {[catch {\n', 1)[1].split('\n} dump_error]} {', 1)[0]
        t = tkinter.Tcl()
        t.eval('proc WS63.cpu {name} {return ' + cpu + '}')
        t.eval('proc targets {name} {if {$name ne "WS63.ap1"} {error "wrong target"}}')
        self.delays = []
        t.createcommand('sleep', lambda ms: self.delays.append(int(ms)))
        self.lines = ['CODE_BEGIN=' + cpu]
        t.createcommand('echo', self.lines.append)
        self.reads = []
        source = self.review.plans[sn]['reads']
        worker = 314159265
        seq = []
        for i in range(details['maximum_points']):
            changes = edit if edit and i == ordinal else {}
            def pick(k, fallback):
                x = changes.get(k, fallback)
                return x if isinstance(x, list) else [x]

            def base(row):
                k = row['name']
                if k in ('begin', 'end'):
                    v = 100000 + 20000 * i + (5400 if k == 'end' else 0)
                elif row['kind'] == 'exact':
                    v = row['expect']
                elif row['kind'] in ('mask', 'list'):
                    v = [(anchor[k] >> j) & 1 for j in range(row['n'])]
                else:
                    v = anchor[k]
                seq.append(pick(k, v))

            for row in source[:-2]:
                base(row)
            for r in z.RUNS:
                vector = []
                for k in r['names']:
                    spec = z.F[k]
                    mode = spec['check']
                    if mode in z.EXACT:
                        val = z.EXACT[mode]
                    elif mode == 'host':
                        val = worker
                    elif mode == 'worker_or_zero':
                        val = 0 if k == 'ssap_bindings_1_task' or (k == 'svc_channel_task' and sn == G) else worker
                    elif mode in z.MASKS:
                        val = ([worker] if mode == 'nonempty_pair' else [0]) * r['count']
                    else:
                        truth = {'ssap_bindings_0_watch_generation': 1, 'boot_hz': 32100 if sn == G else 31749}
                        if sn == G:
                            truth.update(app_mailbox_seek_stopped=1, ssap_bindings_0_watching=1)
                        else:
                            truth.update(app_bound=1, app_attempt_acquired=63, app_completed_cycles=2,
                                         ssap_bindings_0_watch_lcid_known=1, ssap_bindings_0_watch_closing=1,
                                         ssap_bindings_0_detach_requested=1, props_properties_generation=1,
                                         props_properties_bound=1, svc_owner_generation=1, svc_channel_generation=1,
                                         svc_channel_native_build_retained=1, svc_channel_native_native_retired=1)
                        val = truth.get(k, 0)
                    vector.extend(pick(k, val))
                seq.append(vector)
            for row in source[-2:]:
                base(row)

        def read(addr, width, count):
            actual = (int(addr, 0), int(width), int(count))
            expected = allowed[len(self.reads) % len(allowed)]
            self.assertEqual(actual, expected)
            self.reads.append(actual)
            return ' '.join(hex(x) for x in seq.pop(0))

        t.createcommand('read_memory', read)
        t.eval(code)
        self.assertEqual(seq, [])
        self.assertEqual(self.delays, [1200] if sn == G else [317, 419, 1200])
        raw = ('\n'.join(self.lines + ['CODE_END=running', 'shutdown command invoked']) + '\n').encode()
        self.assertNotIn(str(worker).encode(), raw)
        self.assertNotIn(hex(worker).encode(), raw)
        return raw, anchor

    def inspect(self, sn=G, **kwargs):
        raw, anchor = self.simulate(sn, **kwargs)
        return z.assess(sn, raw, self.review, anchor)

    def test_template_identity(self):
        self.assertEqual((len(z.F), len(z.RUNS)), (181, 135))
        self.assertEqual(set(z.F), set(z.ORDER))
        for sn, (cfg, old, details, allowed, _) in self.profiles.items():
            self.assertEqual(len(allowed), 179)
            self.assertEqual(details['bytes'], 1005)
            self.assertEqual(sum(w * n // 8 for _, w, n in allowed), 1005)
            self.assertIn(('adapter serial ' + sn).encode(), cfg)
            self.assertNotIn(('adapter serial ' + (T if sn == G else G)).encode(), cfg)
            self.assertEqual(cfg.count(b'set WS63_FLASH 0\n'), 1)
            self.assertNotRegex(cfg, rb'(?im)\b(?:halt|resume|reset|write_memory|program|exec|load_image)\b')
            self.assertNotIn(b'DISC_META', cfg)
            self.assertNotIn(b'G_UART', cfg)
            extra = set()
            for addr, width, count in allowed[42:-2]:
                data = set(range(addr, addr + count * width // 8))
                self.assertFalse(extra & data)
                extra |= data
            self.assertEqual(extra, {p for v in z.F.values()
                                     for p in range(v['address'], v['address'] + v['size'])})
            forbidden = {a for addr, width, cmp in z.d.FIELDS.values() if addr >= 0xa00000 and addr < 0xb00000
                         for a in range(addr, addr + width // 8 * (len(cmp) if cmp else 1))}
            self.assertFalse(extra & forbidden)
            self.assertTrue(all(v['expr'].endswith('.used') for k, v in z.F.items() if k.startswith('rx_packets_')))
            self.assertEqual(sum(name.startswith('rx_packets_') for name in z.F), 20)
            self.assertFalse(any('parent_crypto' in v['expr'] for v in z.F.values()))
            self.assertEqual({k for k in z.F if 'crypto' in k},
                             {'iob_slots_0_crypto_owned', 'iob_slots_1_crypto_owned'})

    def test_fault_is_still_failure_without_reauthorization(self):
        for lm in (0, 1):
            for event in (0, 1):
                r = self.inspect(anchor_update={'cached_lm_scan': lm, 'cached_event_scan': event})
                self.assertEqual(len(self.reads), 179)
                self.assertEqual(r['unresolved'], [])
                self.assertEqual(r['original_result'], 'needs_review')
                self.assertTrue(r['original_stop'])
                self.assertEqual(r['samples'][0]['fields']['cached_pcm_watch'], 1)
                self.assertEqual(r['samples'][0]['projected']['ssap_bindings_0_watching'], 1)
                self.assertEqual(r['samples'][0]['indicators']['retained_watch_count'], 1)
                self.assertTrue(r['samples'][0]['indicators']['tl_header_null'])
                self.assertTrue(r['samples'][0]['indicators']['no_tx_reservations_observed'])
                self.assertFalse(any(r[k] for k in z.NO))

    def test_t_retains_history_but_no_live_watch(self):
        r = self.inspect(T)
        self.assertEqual(len(self.reads), 537)
        self.assertEqual(r['unresolved'], [])
        self.assertEqual(r['original_result'], 'no_indication_within_samples')
        self.assertFalse(r['original_stop'])
        self.assertEqual(r['samples'][-1]['projected']['ssap_bindings_0_detach_requested'], 1)
        self.assertFalse(any(r[k] for k in z.NO))

    def test_nested_and_late_ownership(self):
        owner = 314159265
        checks = {
            'ssap_bindings_0_watching': 0, 'ssap_bindings_1_watching': 1,
            'ssap_bindings_0_task': 0, 'ssap_bindings_1_task': owner,
            'ssap_bindings_0_watch_generation': 2, 'ssap_bindings_0_link': owner,
            'ssap_bindings_0_watch_closing': 1, 'ssap_bindings_0_ingress_error': 255,
            'ssap_bindings_0_native_pending': 1, 'ssap_bindings_1_core_active': 1,
            'ssap_bindings_0_used': 1, 'ssap_tm_context_fault': 1, 'app_attempt_acquired': 4,
            'app_bound': 1, 'app_mailbox_found': 1, 'scan_active': 1, 'sle_enabled': 0,
            'boot_hz': 1234, 'boot_ready': 0, 'boot_count': 2,
            'app_mailbox_seek_stopped': 2, 'scan_callback': 0, 'result_callback': owner,
            'conn_registered': 6, 'conn_stats_producer_tid': 9, 'conn_service_stats_faults': 1,
            'task_work_have_tid': 0, 'task_work_host_tid': 0, 'task_work_pending': 1,
            'task_work_producing': 1, 'task_work_callback_active': 1,
            'tm_timer_stats_pending': 2, 'tm_timer_stats_owner_tid': 2, 'hci_stats_faults': 1,
            'rx_parameter_queue_stats_consumer_tid': 99, 'rx_packets_0_used': 1, 'rx_packets_19_used': 1,
            'rx_epochs': [0] * 31 + [z.U32], 'rx_closing': [1] + [0] * 31,
            'tx_path_slots_0_buffer': owner, 'tx_path_slots_1_node': owner, 'tx_path_slots_1_state': 3,
            'svc_channel_tx_sdus_entry_1_state': 2, 'svc_channel_rx_drain_held': 1,
            'svc_owner_inflight': 1, 'svc_channel_native_build_retained': 1,
            'source_timer_active': 1, 'source_relay_lease': 1, 'iob_slots_1_installed': 1,
            'iob_schedule_leases_0_held': 1, 'iob_slots_0_crypto_owned': 1,
            'tl_empty': [0, owner], 'conn_empty': [owner, 0], 'cs_registered': [owner, 0],
        }
        for key, value in checks.items():
            with self.subTest(field=key):
                self.assertIn(key, z.F)
                r = self.inspect(edit={key: value})
                self.assertIn(key, r['unresolved'])
                self.assertFalse(any(r[k] for k in z.NO))
                self.assertEqual(len(self.reads), 179)

    def test_t_first_inconsistency_ends_early(self):
        for key, value, when in (('tx_path_slots_1_state', 1, 0),
                                 ('ssap_bindings_0_detach_requested', 0, 1),
                                 ('svc_channel_native_native_retired', 0, 0),
                                 ('app_attempt_acquired', 17, 0),
                                 ('tl_empty', [9, 0], 2)):
            with self.subTest(field=key), self.assertRaisesRegex(tkinter.TclError, 'ISO_PUBLIC_MISMATCH'):
                self.simulate(T, {key: value}, ordinal=when)
            self.assertEqual(len(self.reads), (when + 1) * 179)
            self.assertEqual(self.delays, [317, 419][:when])

    def test_brackets_and_scope(self):
        with self.assertRaisesRegex(tkinter.TclError, 'OWNER_CPU'):
            self.simulate(cpu='unknown')
        self.assertEqual(self.reads, [])
        for key, value, why in (('image_230128', [0] * 32, 'OWNER_ID_image'),
                                ('pmp', [0] * 8, 'OWNER_ID_pmp'),
                                ('limit', 10, 'OWNER_ID_limit'),
                                ('history', 27, 'OWNER_ID_history'),
                                ('end_history', 27, 'OWNER_ID_end_history'),
                                ('tl_empty', [0], 'ISO_SIZE'),
                                ('rx_closing', [0] * 31 + [256], 'ISO_RANGE'),
                                ('cached_stage', 98, 'ISO_SCOPE'),
                                ('cached_acb', [1, 1, 1], 'ISO_SCOPE'),
                                ('cached_connected', 1, 'ISO_SCOPE'),
                                ('pending', 1, 'ISO_SCOPE')):
            with self.subTest(field=key), self.assertRaisesRegex(tkinter.TclError, why):
                self.simulate(G, {key: value})
            if why == 'ISO_SCOPE':
                self.assertEqual(len(self.reads), 42)
        for end in (100000, 108192):
            self.assertIn('rtc', self.inspect(edit={'end': end})['unresolved'])
        for bad in ({'cached_adv': 1}, {'cached_stage': 98}, {'cached_pcm_watch': 0}):
            with self.assertRaises(ValueError):
                self.simulate(G, anchor_update=bad)
        with self.assertRaises(ValueError):
            self.simulate(T, anchor_update={'cached_stage': 99})

    def test_transcript(self):
        raw, prior = self.simulate()
        point = next(x for x in raw.splitlines() if x.startswith(b'ISO_POINT'))
        prefix, vector = point.split(b'|', 1)
        other = raw.replace(point, b'')
        for changed in (other, raw + point + b'\n', raw[:-1], raw.split(b'shutdown')[0],
                        raw.replace(point, point + b'|0'), raw.replace(point, point[:-3]),
                        raw.replace(point, point + b'\n' + point), raw.replace(b'running', b'halted'),
                        raw.replace(prefix, prefix + b'1'), raw.replace(point, prefix + b'|2|' + vector.split(b'|', 1)[1]),
                        raw.replace(b'CODE_END', b'READBACK_FAILED=1\nCODE_END'),
                        raw.replace(b'CODE_END', b'Error: unexpected\nCODE_END'),
                        raw.replace(b'CODE_END', b'G_UART unexpected\nCODE_END')):
            with self.assertRaises(ValueError):
                z.assess(G, changed, self.review, prior)
        with self.assertRaises(ValueError):
            z.assess(G, raw, self.review, dict(prior, cached_adv=1))

    def test_pinned_sources_and_ownership(self):
        for sn in (G, T):
            before, during, after = (z.d.load(z.d.OLD / sn / (x + '.json')) for x in ('before', 'during', 'after'))
            self.assertEqual(len(z.ownership(sn, self.owner, before, during, after)), 3)
            for item in ('wrong board', 'late reader', 'pid', 'chronology', 'bridge', 'no exclusive', 'exit'):
                now, end = copy.deepcopy(during), copy.deepcopy(after)
                if item == 'late reader':
                    path = now['live']['nodes'][sn]['uart']
                    now['live']['owners'][path] = [1234]
                if item == 'pid':
                    end['pid'] += 1
                if item == 'chronology':
                    end['state']['stamp'] = now['stamp']
                if item == 'bridge':
                    now['bridge'][next(iter(now['bridge']))] = [1234]
                if item == 'no exclusive':
                    now['live']['exclusive'] = False
                if item == 'exit':
                    end['status'] = 1
                different = (T if sn == G else G) if item == 'wrong board' else sn
                with self.subTest(reason=item), self.assertRaises(ValueError):
                    z.ownership(different, self.owner, before, now, end)
            cfg, old, _, allowed, anchor = self.profiles[sn]
            with self.assertRaises(ValueError):
                z.checked_config(sn, old, anchor, allowed[:-1])
            with self.assertRaises(ValueError):
                z.pin(z.HERE / 'fields.py', '0' * 64)

    def test_archived_failure_is_not_waived(self):
        g, rates = z.qualified_stop()
        self.assertEqual(g['observation_checks'], [z.NOMINAL_FAILURE])
        self.assertEqual(g['original_result'], 'needs_review')
        self.assertEqual(len(rates), 2)
        for row in rates:
            self.assertEqual([(r['hz'], r['matches']) for r in row],
                             [(32768, False), (32099, True), (32103, True)])
        with patch.object(z, 'AFTER_SHA', '0' * 64), self.assertRaisesRegex(ValueError, 'unexpected archived'):
            z.qualified_stop()

    def test_gate_and_clock(self):
        cfg, old, details, requests, anchor = self.profiles[G]
        after = dict(observation_checks=[z.NOMINAL_FAILURE], original_result='needs_review',
                     rows=[dict(metadata=dict(active=0, stop=1), fields=anchor, end=100)],
                     owner_sample_ns=[1000000000, 1000000120, 1000000150])
        fake = (old, details, requests)
        with patch.object(z, 'shape', return_value=fake), patch.object(z, 'qualified_stop', return_value=(after, [])):
            specs, body = z.plan(G)
            self.assertEqual(body, cfg)
            self.assertFalse(any(specs[k] for k in z.NO))
            for ticks, expected in ((32100, False), (32768, True), (0, True), (999999, True)):
                observation = dict(unresolved=[], samples=[dict(begin=100 + ticks, projected=dict(boot_hz=32100))])
                z.clock_check(observation, specs, [2000000000, 2000000100, 2000000200])
                self.assertEqual(bool(observation['unresolved']), expected)
                self.assertEqual(observation['nominal']['matches'], ticks == 32768)

    def test_ambiguous_wrap_and_stale_or_other_clock(self):
        for span, rate, ok in ((10**9, 31749, True), (10**9, 32100, False),
                               (0, 31749, False), (135300 * 10**9, 31749, False)):
            sample = z.bracket(2**32 - 100, [0, 1, 2], (31749 * (span // 10**9) - 100) & z.U32,
                               [span, span + 1, span + 2], rate)
            self.assertEqual(sample['matches'], ok)


if __name__ == '__main__':
    unittest.main(verbosity=2)
