"""Offline-only AP1 templates and proof checks. No device helper is launched."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import tkinter
import unittest
from unittest.mock import patch

import discovery as d


class Discovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner, cls.review, _ = d.helpers()
        cls.cfg = d.config(d.read(d.OLD / d.G / 'readback.cfg'))
        cls.original = [d.load(d.OLD / d.G / name) for name in ('before.json', 'during.json', 'after.json')]

    def mock(self, after=False, edits=None, cpu='running'):
        # Only the guarded in-memory Tcl fragment. There is no source, init, probe or driver.
        code = self.cfg.decode().split('if {[catch {\n', 1)[1].split('\n} dump_error]} {', 1)[0]
        t = tkinter.Tcl()
        t.eval('proc WS63.cpu {name} {return ' + cpu + '}')
        t.eval('proc targets {name} {if {$name ne "WS63.ap1"} {error "target"}}')
        t.eval('proc sleep {ms} {if {$ms != 1200} {error "second sample"}}')
        rows = ['CODE_BEGIN=' + cpu]
        t.createcommand('echo', rows.append)
        seq = []
        original = self.review.plans[d.G]['reads']
        values = dict(begin=100000 + 32768 * int(after), end=100200 + 32768 * int(after),
                      handle_past_only=65535, cached_stage=99, cached_pcm_watch=1,
                      cached_lm_scan=1, cached_event_scan=1, es_primary=[0, 0, 0] if after else [1, 1, 1])
        if edits:
            values.update(edits)

        def push(name, addr, width, data):
            v = values.get(name, data)
            seq.append((addr, width, len(data), v if isinstance(v, (list, tuple)) else [v]))

        for row in original[:-1]:
            push(row['name'], int(row['at'], 16), row['width'], row['expect'] or [0] * row['n'])
        for name, addr, width, val in zip(d.DISC, [0xa583a0, 0xa16128, 0xa58374, 0xa58378,
                                                   0xa583b0, 0xa583b1, 0xa14400, 0xa428af],
                                           [8, 32, 32, 32, 8, 8, 8, 8],
                                           [int(not after), int(after), 0x2549e2, 0x255366, 1, 2, 1, 0], strict=True):
            push(name, addr, width, [val])
        for name, (addr, width, expected) in d.FIELDS.items():
            default = dict(rx_threshold=[16], diag_state=[1], received=[15 if after else 0],
                           list_null=[1234], entry_empty=[0xa12cfc if after else 0], stop_entry=[0xa12cfc if after else 0])
            push(name, addr, width, default.get(name, expected))
        push('end', 0x4000501c, 32, [0])

        def memory(addr, width, count):
            a, w, n, v = seq.pop(0)
            self.assertEqual((int(addr, 0), int(width), int(count)), (a, w, n))
            return ' '.join(hex(x) for x in v)
        t.createcommand('read_memory', memory)
        t.eval(code)
        self.assertEqual(seq, [])
        return ('\n'.join(rows + ['CODE_END=running', 'shutdown command invoked']) + '\n').encode()

    def observe(self, after=False, edits=None):
        previous = self.observe() if after else None
        return d.assess(d.parse(self.mock(after, edits), self.review), 'after' if after else 'before', previous)

    def test_real_history(self):
        report = d.history()
        self.assertEqual(report['build']['commands']['address'], '0xa12cfc')
        observed = report['observation']
        self.assertTrue(observed['stopped'])
        self.assertEqual(observed['rows'][0]['metadata']['active'], 1)
        self.assertFalse(observed['can_send'])
        with self.assertRaises(ValueError):
            d.assess(observed, 'before')

    def test_template_single_g(self):
        self.assertEqual(self.cfg.count(b'read_memory '), 77)
        self.assertIn(b'adapter serial 23121305\n', self.cfg)
        self.assertNotIn(b'23121301', self.cfg)
        self.assertIn(b'set WS63_FLASH 0\n', self.cfg)
        self.assertNotIn(b'write_memory', self.cfg)
        self.assertEqual(d.sha(self.cfg), '4f3480829028f1ebec717e38195b2d959f0f17bec85304d85d9c3b067734ba00')
        with self.assertRaises(ValueError):
            d.config(self.cfg + b'x')
        with self.assertRaises(tkinter.TclError):
            self.mock(cpu='halted')
        for edits in ({'em': 1024}, {'end_history': 25}, {'table': [1, 2]}, {'rx_empty': 65536}):
            with self.subTest(edits=edits), self.assertRaises(tkinter.TclError):
                self.mock(edits=edits)

    def test_stop_distinct_from_host_retirement(self):
        for after in (False, True):
            r = self.observe(after)
            self.assertEqual(r['observation_checks'], [])
            self.assertEqual(r['original_result'], 'needs_review')
            self.assertFalse(any(r[k] for k in d.NO_AUTH))
            self.assertFalse(r['command_receipt_verified'])
            self.assertEqual(r['rows'][0]['fields']['cached_pcm_watch'], 1)
        self.assertFalse(self.observe(True, {'cached_lm_scan': 0, 'cached_event_scan': 0})['observation_checks'])

    def test_at_readiness_failures(self):
        for name, val in dict(bus=1, at_init=0, stop_owner=0, result_owner=0, enabled=0, list_null=0, at_reg=0,
                              uart0_115200_8n1=[230400, 3], rx_live=0, tx_owner=0, rx_threshold=0,
                              rx_empty=2, received=1, diag_state=2, channel_empty=[1, 1],
                              table=[0, 11, 0, 0, 0, 0, 0], entry_empty=0xa12cfc, same_history=27).items():
            with self.subTest(name=name):
                self.assertTrue(self.observe(edits={name: val})['observation_checks'])

    def test_partial_stop_ambiguous_or_foreign_activity(self):
        for name, val in dict(received=16, stop=2, active=1, cached_pcm_watch=0, cached_down=1,
                              cached_connected=1, stop_entry=0, uart_input=1, noarg_format=256, worker_flags=[0, 1],
                              es_primary=[1, 1, 1], es_ready0=[1, 1, 1], lm=[0] * 8 + [1], cached_lm_initiate=1,
                              cached_adv=[0] * 7 + [1], cached_acb=[1, 1, 1], cached_evt=[1] * 9).items():
            with self.subTest(name=name):
                self.assertTrue(self.observe(True, {name: val})['observation_checks'])

    def test_probe_log_is_complete(self):
        sample = self.mock()
        for raw in (sample[:-2], sample + sample, sample.replace(b'G_UART ', b'G_ '),
                    sample.replace(b'|stop=0', b'|stop=0|stop=0'), sample.replace(b'|active=1', b'|active=01'),
                    sample.replace(b'23121305', b'23121301'), sample.replace(b'CODE_END=running', b'CODE_END=halted'),
                    b'READBACK_FAILED=1\n' + sample):
            with self.assertRaises(ValueError):
                d.parse(raw, self.review)

    def test_owner_and_timing(self):
        d.ownership(self.owner, *self.original)
        for field in ('pid', 'bridge', 'late', 'uart', 'status'):
            before, during, after = deepcopy(self.original)
            if field == 'pid':
                after['pid'] += 1
            elif field == 'bridge':
                during['bridge'][next(iter(during['bridge']))] = [42]
            elif field == 'late':
                during['stamp'] = after['state']['stamp']
            elif field == 'uart':
                before['state']['live']['owners']['/dev/ttyUSB0'] = [42]
            else:
                after['status'] = 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                d.ownership(self.owner, before, during, after)

    def test_file_bound_observations(self):
        with ExitStack() as stack:
            base = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
            stack.enter_context(patch.object(d, 'folder', lambda phase: base / phase))
            for i, phase in enumerate(('before', 'after')):
                out = base / phase
                out.mkdir()
                spec, cfg = d.plan(phase)
                start, middle, end = deepcopy(self.original)
                start['argv'] = d.command(out)
                start['config'] = d.sha(cfg)
                for j, v in enumerate((start['state'], middle, end['state'])):
                    v['stamp'] = (1 + i) * 10**9 + j * 10**8
                for name, content in [('plan.json', spec), ('discovery.py', d.read(d.SELF)), ('before.json', start),
                                      ('during.json', middle), ('after.json', end), ('readback.cfg', cfg),
                                      ('probe.log', self.mock(bool(i)))]:
                    d.save(out / name, content)
                self.assertFalse(d.verify(phase, recording=True)['observation_checks'])
            self.assertFalse(d.verify('after')['observation_checks'])
            with (base / 'before/probe.log').open('ab') as f:
                f.write(b'new log\n')
            with self.assertRaises(ValueError):
                d.verify('after')
            with self.assertRaises(FileExistsError):
                d.save(base / 'before/probe.log', b'overwrite')


if __name__ == '__main__':
    unittest.main()
