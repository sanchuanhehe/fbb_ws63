"""Pure byte-stream and source-difference tests. No SDK, serial driver or operator imports."""
import ast
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import solo
else:
    import solo


G, T = solo.PAIR
PIN = dict(sdk='test-only', files={'ws63-audio-sign.bin': 'test-only'})
SECOND = 1_000_000_000


def transcript(serial):
    node = solo.PAIR.index(serial) + 1
    def phase(n, watch=1):
        return f'[AUDIOCTRL] DISCOVERY_CLEANUP node={node} generation=1 phase={n} status=0x0 watch={watch} irq=0'
    lines = [
        f'[AUDIOPCM] BOOT ws63-audio-pcm-session-1 node={node} bytes=320 period_us=10000 buffer_us=60000 '
        'duration_us=3000000 security=required-experimental time=LOCAL',
        f'[AUDIOCTRL] BOOT ws63-audio-control-node-{node} scope=control-candidate-not-full-PCM-service',
        '[AUDIOCTRL] PAIR_REMOVE_CONFIRMED api=0 callback=0 seen=1 native_absent=1 queues_quiet=1 foreign=0 irq=0',
        f'[AUDIOCTRL] READY node={node} client=1 server=1 host_tid=12',
        '[AUDIOCTRL] PREBIND_WATCH generation=1 irq=0',
        '[AUDIOPCM] HOST_STACK_PHASE phase=7 point=0 tid=12 size=8192 peak=1948 current=640 overflow=0 irq=0',
        f'[AUDIOCTRL] FAIL where=deadline code=0x{2*node} stage={2*node}',
        phase(4), *([phase(6)] if node == 2 else []),
        '[AUDIOCTRL] PREBIND_RETIRED generation=1 queued=0 delivered=0 discarded=0 scope=lifetime irq=0',
        '[AUDIOCTRL] TM_RETIRED generation=1 queued=0 delivered=0 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0',
        '[AUDIOCTRL] CONNECTION_RETIRED submitted=0 completed=0 rejected=0 pending=0 high=0 faults=0 '
        'producer=0 consumer=0 scope=connection-state-only irq=0',
        '[AUDIOCTRL] HCI_QUEUE_RETIRED generation=1 acb=65535 queued=1 executed=1 discarded=0 cancelled=0 rejected=0 '
        'pending=0 invalid=0 context_errors=0 producer=6 consumer=12 scope=global-queues irq=0',
        '[AUDIOCTRL] SECURITY_HCI_RETIRED version=2 generation=1 classes=4 command_pending=0 timer_pending=0 '
        'command_faults=0 timer_faults=0 scope=boot-security-classes-not-controller-fence irq=0',
        '[AUDIOCTRL] PARENT_ENTRY_SCOPE version=1 generation=1 capacity=8 used=0 omitted=0 invalid=0 zero_clock=0 '
        'scope=first-retired-prefix irq=0',
        '[AUDIOCTRL] PARTIAL_CONTROL_RETIRED generation=1 conn=65535 acquired=0 pcm_attached=0 irq=0', phase(12, 0)]
    return ('\r\n'.join(lines) + '\r\n').encode()


def timing(s, data):
    return solo.record(s, data, PIN, 100,
                       [[0, 64*SECOND, len(data)-1], [64*SECOND, 65*SECOND, 1], [65*SECOND, 84*SECOND, 0]])


class Stream(unittest.TestCase):
    def test_full_transcripts_keep_original_failure(self):
        for s in (G, T):
            raw = transcript(s)
            v = solo.verify(s, bytearray(raw), PIN, timing(s, raw))
            self.assertEqual(v['phases'], [4, 12] if s == G else [4, 6, 12])
            self.assertTrue(v['deadline_failure'])
            self.assertEqual(v['completion_read'], 1)
            self.assertEqual(v['end'], len(raw))
            self.assertEqual(v['lines']['done'], len(raw.splitlines()))
            solo.inspect(s, raw + b'APP|[SYS INFO] idle\r\n')
            solo.pair_terminal(s, raw)

    def test_every_missing_duplicate_and_reversed_row_is_refused(self):
        for s in (G, T):
            lines = transcript(s).splitlines(True)
            for i, line in enumerate(lines):
                for replacement in ([], [line, line], [b'joined' + line]):
                    with self.assertRaises(ValueError):
                        solo.inspect(s, b''.join(lines[:i] + replacement + lines[i+1:]))
                if i:
                    with self.assertRaises(ValueError):
                        solo.inspect(s, b''.join(lines[:i-1] + [line, lines[i-1]] + lines[i+1:]))

    def test_bad_owner_errors_and_truncation(self):
        for s in (G, T):
            d = transcript(s)
            for a, b in [(b'phase=4 ', b'phase=11 '), (b'generation=1', b'generation=2'),
                         (b'host_tid=12', b'host_tid=7'), (b'conn=65535', b'conn=0'), (b'watch=0', b'watch=1'),
                         (b'pending=0', b'pending=1'), (b'used=0', b'used=1'), (b'irq=0', b'irq=1'),
                         (b'overflow=0', b'overflow=1'), (b'bytes=320', b'bytes=321'), (b'foreign=0', b'foreign=1'),
                         (b'acquired=0', b'acquired=1'), (b'status=0x0', b'status=0x8000600a')]:
                self.assertIn(a, d)
                with self.assertRaises(ValueError):
                    solo.inspect(s, d.replace(a, b, 1))
            for length in (1, 2, 8, 60):
                with self.assertRaises(ValueError):
                    solo.inspect(s, d[:-length])
            with self.assertRaises(ValueError):
                solo.inspect(T if s == G else G, d)

    def test_late_activity_after_done(self):
        d = transcript(T)
        for tail in (b'[AUDIOCTRL] CONNECTION id=0', b'PANIC', b'Exception', b'[AUDIOPCM] EVENT type=1',
                     b'LLCP_BOUND acb=1', b'[ACore] sle start announce in', b'boot.', b'[AUDIOCTRL] FAIL ',
                     b'[AUDIOCTRL] DISCOVERY_CLEANUP node=2 generation=1 phase=11 status=0xf watch=1 irq=0'):
            raw = d + tail + b'\r\n'
            with self.assertRaises(ValueError):
                solo.verify(T, raw, PIN, timing(T, raw))

    def test_read_order_window_and_ownership(self):
        d = transcript(G)
        r = timing(G, d)
        for key, value in [('start_ns', False), ('candidate', {}), ('uart_sha256', '0'*64), ('serial', T)]:
            with self.assertRaises(ValueError):
                solo.verify(G, d, PIN, dict(r, **{key: value}))
        for i, k, value in [(1, 0, 10), (2, 1, 83*SECOND), (1, 2, 2), (0, 2, 4097), (2, 2, True)]:
            bad = copy.deepcopy(r)
            bad['reads'][i][k] = value
            with self.assertRaises(ValueError):
                solo.verify(G, d, PIN, bad)
        for end in (84*SECOND, 84*SECOND + 1):
            with self.assertRaisesRegex(ValueError, 'late completion'):
                solo.verify(G, d, PIN, dict(r, reads=[[0, end, len(d)]]))
        with self.assertRaises(ValueError):
            solo.verify(G, d, PIN, dict(r, reads=r['reads'][:-1]))
        with self.assertRaises(ValueError):
            solo.verify(G, d + b'\r\n', PIN, r)

    def test_paired_end_is_distinct(self):
        raw = (b'[AUDIOPCM] BOOT ws63-audio-pcm-session-1 node=1 bytes=320\r\n[AUDIOCTRL] BOOT node=1\r\n'
               b'[AUDIOCTRL] END bound=1 native_disconnect=1 detach_failed=0 rx=13 tx=12 scope=pcm-control\r\n')
        solo.pair_terminal(G, raw)
        for bad in (raw[:-1], raw.replace(b'disconnect=1', b'disconnect=0'), raw + b'[AUDIOCTRL] CONNECTION id=2\r\n',
                    b'[AUDIOCTRL] FAIL where=deadline code=0x2 stage=2\r\n'):
            with self.assertRaises(ValueError):
                solo.pair_terminal(G, bad)


class Artifacts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a = Path(tmp.name).resolve()
        self.sdk = self.a / solo.SDK
        self.sdk.mkdir()
        rows = []
        self.items = {}
        for i, s in enumerate(solo.PAIR, 1):
            d = self.a / f'build-host-relay-idle-node{i}-20261228'
            (d / 'source/app').mkdir(parents=True)
            (d / 'tools').mkdir()
            # Tiny fake images substitute only in this isolated, rescaled fixture.
            app = solo.MARK + s.encode()
            items = {'source/app/audio_control.c': b'host stub', 'tools/build_audio.py': b'driver',
                     'ws63-audio-sign.bin': app,
                     'ws63-audio.elf': b'test elf', 'ws63-audio-app.fwpkg': b'test packet'}
            manifest = dict(control_node=i, repository={'base_commit': solo.BASE},
                            files={n: dict(sha256=solo.sha(v)) for n, v in items.items()})
            items['manifest.json'] = json.dumps(manifest).encode()
            for name, contents in items.items():
                (d / name).write_bytes(contents)
            self.items[s] = items
            row = dict(build=d.name, base=solo.BASE, sector_end=hex(solo.END), app_bytes=len(app),
                       digests={n: solo.sha(v) for n, v in items.items() if '/' not in n})
            rows.append(dict(candidate=row, deployed=False, manual_review=[], expected_ff_tail=512-len(app),
                             expected_full=solo.sha(app.ljust(512, b'\xff'))))
        check = json.dumps(rows).encode()
        stack = dict(approval=False, prior_only=False, peak_proven=False, check_sha256=solo.sha(check),
                     G305=dict(board=int(G), manual_review=[]), T301=dict(board=int(T), manual_review=[]))
        records = {'check.json': check, 'stack.json': json.dumps(stack).encode()}
        for name, data in records.items():
            (self.sdk / name).write_bytes(data)
        index = ''.join(f'{solo.sha(d)}  ./{n}\n' for n, d in records.items()).encode()
        (self.sdk / 'SHA256SUMS').write_bytes(index)
        self.seal = solo.sha(index)
        signed = {s: solo.sha(self.items[s]['ws63-audio-sign.bin']) for s in solo.PAIR}
        bounds = patch.multiple(solo, SOURCE=solo.sha(b'host stub'), DRIVER=solo.sha(b'driver'),
                                SIGNED=signed, BEGIN=solo.END-512)
        bounds.start()
        self.addCleanup(bounds.stop)
        self.pins = solo.bindings(self.a, self.seal)

    def test_tampered_image_seal_and_record(self):
        with self.assertRaisesRegex(ValueError, 'duplicate evidence'):
            solo.decode(b'{"role":{"n":1,"n":2}}')
        with patch.dict(solo.SIGNED, {T: solo.SIGNED[G]}):
            with self.assertRaises(ValueError):
                solo.bindings(self.a, self.seal)
        with self.assertRaises(ValueError):
            solo.bindings(self.a, '0' * 64)
        d = self.a / self.pins[T]['build']
        (d / 'ws63-audio.elf').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            solo.bindings(self.a, self.seal)
        (self.sdk / 'check.json').write_bytes(b'[]')
        with self.assertRaisesRegex(ValueError, 'check.json'):
            solo.bindings(self.a, self.seal)

    def test_readback_receipt_and_tail(self):
        folder = self.a / solo.WINDOW / 'board'
        d = folder / 'new' / G
        f = folder / 'flash' / G
        d.mkdir(parents=True)
        f.mkdir(parents=True)
        data = transcript(G)
        pin = self.pins[G]
        window = json.dumps(dict(timing(G, data), candidate=pin)).encode()
        app = self.items[G]['ws63-audio-sign.bin']
        receipt = json.dumps(dict(serial=G, entry='ws63-audio', terminal=True, phase='finished', flash_exit=0,
                                  reset_exit=0, image_sha256=solo.sha(app),
                                  package_sha256=pin['files']['ws63-audio-app.fwpkg'])).encode()
        v = dict(boot_sha=solo.sha(data), window_sha=solo.sha(window), receipt=solo.sha(receipt),
                 signed=True, tail=True, all_bytes=True, signed_length=len(app), range=[solo.BEGIN, solo.END],
                 length=512, actual=pin['full'], expected=pin['full'], app=solo.sha(app))
        evidence = {d / 'solo.uart.bin': data, d / 'solo-window.json': window, f / 'metadata.json': receipt,
                    d / 'flash-process.json': b'{"end_ns":90,"exit":0}',
                    d / 'process.json': b'{"start_ns":85000000000,"exit":0}',
                    d / 'verify.json': json.dumps(v).encode(), d / 'application.bin': app.ljust(512, b'\xff')}
        for path, b in evidence.items():
            path.write_bytes(b)
        self.assertTrue(solo.evidence(self.a, G, pin)['deadline_failure'])
        for p in evidence:
            p.write_bytes(evidence[p][:-1] + b'?')
            with self.assertRaises(ValueError):
                solo.evidence(self.a, G, pin)
            p.write_bytes(evidence[p])
        with self.assertRaises(ValueError):
            solo.evidence(self.a, G, self.pins[T])


class PriorWindow(unittest.TestCase):
    def test_only_terminal_capture_and_postcheck_change(self):
        def functions(text):
            return {f.name: ast.dump(f) for f in ast.parse(text).body if isinstance(f, ast.FunctionDef)}

        for name in solo.OLD_SCRIPTS:
            old = solo.read(Path.cwd() / 'artifacts/ws63-audio' / solo.OLD / 'operator' / name)
            with self.assertRaisesRegex(ValueError, 'text drift'):
                solo.derive(name, old + b'\n', {}, '')
            candidate = solo.derive(name, old, {s: PIN for s in solo.PAIR}, 'not-an-identity')
            before, after = functions(old), functions(candidate)
            self.assertEqual(before.keys(), after.keys())
            changed = {k for k in before if before[k] != after[k]}
            if name == 'install.py':
                self.assertEqual(changed, {'terminal', 'verified', 'program'})
                self.assertEqual(candidate.split(b'    start=time.monotonic_ns();reads=[]')[0].split(b'def program(s):')[1],
                                 old.split(b'    deadline=time.monotonic()+84')[0].split(b'def program(s):')[1])
                self.assertEqual(candidate.split(b'    terminal(s,raw)')[1], old.split(b'    terminal(s,raw)')[1])
                self.assertIn(b'solo.verify(s,data,solo_pins[s]', candidate)
                self.assertNotIn(b"if b'[AUDIOCTRL] FAIL where=deadline code=' in raw", candidate)
            elif name == 'run.py':
                self.assertEqual(changed, {'postcheck'})
                self.assertEqual(candidate.replace(b'        solo.pair_terminal(s,x)\n', b''), old)
            else:
                self.assertEqual(candidate, old)

    def test_legacy_solo_is_not_new_evidence(self):
        root = Path.cwd() / 'artifacts/ws63-audio/relay-due-window-20261217/board/new'
        for serial, digest in [(G, '1d4699237fe07364399380552425fc265dbcf77309d22702a1252eded85d0ae4'),
                               (T, 'a2cfce5de16c65a560b3c89c328cb7e6d48819f82aac32b944158c91a59f6253')]:
            data = solo.read(root / serial / 'solo.uart.bin', digest)
            with self.assertRaisesRegex(ValueError, 'cleanup'):
                solo.inspect(serial, data)


if __name__ == '__main__':
    unittest.main()
