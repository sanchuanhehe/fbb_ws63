"""Host-only fixtures. The Tcl interpreter has no filesystem, probe or process commands."""
import copy
import json
from pathlib import Path
import re
import subprocess
import unittest
from unittest.mock import MagicMock, patch

import member_exit as x

PROGRAM = 'afff09c2ecf2de51f4ba1a63b12cb4a6c7e0ad5c48594d770d9925570bccc516'
NONCE = 'a1'*16


def rows():
    return x._rows(x._file(x.TRIAL/'operator.tcl', x.TCL))


class StaticTest(unittest.TestCase):
    def test_offline_and_pinned_layout(self):
        read = Path.read_bytes

        def frozen(path):
            if x.TRIAL in path.parents and path.name not in ('operator.tcl', 'plan.json'):
                raise AssertionError('non-frozen capture '+path.name)
            return read(path)

        with patch.object(Path, 'read_bytes', frozen), \
             patch.object(subprocess, 'Popen', side_effect=AssertionError('process')), \
             patch.object(x.o.g, 'require_free_retired_probe', side_effect=AssertionError('probe')):
            r = x.layout()
        self.assertFalse(r['read_started'])
        self.assertEqual(r['program_sha256'], PROGRAM)
        self.assertEqual((r['objects'], r['objects_bytes'], r['segments']), (48, 20971, 50))
        self.assertEqual(len(r['moved']), 15)
        self.assertEqual(x.o.layout()['peer-schedule'][1], rows()['member-events'][1])
        self.assertEqual(x.o.layout()['media-control'][1], rows()['services'][1])

    def test_wrong_table_or_missing_extra(self):
        table = x._file(x.TRIAL/'operator.tcl', x.TCL)
        for bad in (table.replace(b'0x60008a2c', b'0x60008a28'),
                    table.replace(b'0x6000708c', b'0x60008a2c'),
                    table.replace(b'0x6000708c', b'0x5000708c'),
                    table.replace(b'early-owner', b'old-owner'),
                    table.replace(b'hi3372_pcm_event_record', b'wrong_symbol'),
                    table.replace(b'0x60011918 1440', b'0x60011918 1439'),
                    x._file(x.o.TCL)):
            with self.assertRaises(ValueError):
                x._rows(bad)

    def test_lease_and_release_only(self):
        program = x._program()
        self.assertIn(x.SIGNED.encode(), program)
        self.assertIn(str(x.OUT).encode(), program)
        self.assertNotIn(x.o.SIGNED.encode(), program)
        self.assertNotIn(x.o.member.ISOLATED.name.encode(), program)
        self.assertEqual(x._rows(program), rows())
        for token in (b'PMU', b'chip_reset', b'write_memory', b'mww ', b'mwb ', b'boot'):
            self.assertNotIn(token, program)
        self.assertEqual(program.count(b'hi3372_debug_release'), 1)


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.rows = rows()
        self.bins = {n+'.bin': bytes([i])*z for i,(n,(_,_,z)) in enumerate(self.rows.items())}
        self.receipt = {k[:-4]+'_sha256': x._sha(v) for k, v in self.bins.items()}
        for i, core in enumerate(('acpu', 'bt')):
            marker = bytes([100+i])*72
            self.receipt[core+'_live_code_info_sha256'] = x._sha(marker)
            for phase in ('expected', 'live'):
                self.bins[core+'-'+phase+'-code-info.bin'] = marker

    def compare(self, fresh, receipt=None):
        return x._compare_records(self.rows, fresh.__getitem__, self.bins.__getitem__,
                                  self.receipt if receipt is None else receipt)

    def test_each_file_checked_including_expected_code(self):
        self.assertEqual(self.compare(self.bins), self.receipt)
        self.assertEqual(len(self.bins), 52)
        for k, data in self.bins.items():
            changed = bytes([data[0]^1])+data[1:]
            with self.subTest(file=k), self.assertRaises(ValueError):
                self.compare(dict(self.bins, **{k: changed}))
        bad = self.receipt.copy()
        bad.pop('early-owner_sha256')
        with self.assertRaises(ValueError):
            self.compare(self.bins, bad)

    def test_same_wrong_code_or_extent(self):
        self.bins['bt-expected-code-info.bin'] = self.bins['acpu-live-code-info.bin']
        with self.assertRaises(ValueError):
            self.compare(self.bins)
        self.bins['bt-expected-code-info.bin'] = self.bins['bt-live-code-info.bin']
        self.bins['early-owner.bin'] = self.bins['early-owner.bin'][:-1]
        with self.assertRaises(ValueError):
            self.compare(self.bins)


class LogTest(unittest.TestCase):
    def setUp(self):
        src = x._file(x.o.member.ISOLATED/'records.log',
                      'bdb3c134c262fd2f0b6d3a6801ac5a5154d6ed635bb488a846a171c0807ba7e3')
        self.rows = rows()
        self.old = src
        self.logs = []
        for i in range(3):
            extra = ''.join(f'dumped {n} bytes in 0.000{i}{n}s (fixture)\nDump image success!\n'
                            for n in (96, 1440))
            text = re.sub(r'(?m)^STAGES_EXIT=[0-9a-f]+$', 'STAGES_EXIT='+NONCE, src.decode())
            head, tail = text.rsplit('adapter speed: 100 kHz', 1)
            self.logs.append((head+extra+'adapter speed: 100 kHz'+tail).encode())

    def trace(self, raw):
        return x._trace(raw, NONCE, self.rows, self.logs[0], self.logs[1])

    def test_all_fifty_transfers(self):
        raw = self.logs[2]
        self.assertEqual(self.trace(raw), x._sha(raw))
        for stale in (self.old, self.logs[0], self.logs[1]):
            with self.assertRaises(ValueError):
                self.trace(stale)

    def test_trace_rejects_state_lease_identity_sizes_and_order(self):
        raw = self.logs[2]
        for before, after in ((b'BEFORE=', b'AFTER='), (b'AFTER=', b'XXX='),
                              (b'authenticated 1', b'authenticated 0'), (b'allrunning 1', b'allrunning 0'),
                              (b'allhalted 0', b'allhalted 1'), (NONCE.encode(), b'c'*32),
                              (x.PROBE.encode(), b'Other'), (b'dumped 96 bytes', b'dumped 91 bytes'),
                              (b'dumped 1440 bytes', b'dumped 72 bytes'), (b'4000 kHz', b'100 kHz'),
                              (b'Dump image success!', b''), (b'PEER_STAGE_OK=', b'PMU=')):
            with self.subTest(token=before), self.assertRaises(ValueError):
                self.trace(raw.replace(before, after, 1))

    def test_independent_lease_and_snapshot(self):
        fixture = CompareTest()
        fixture.setUp()
        receipt = json.dumps(fixture.receipt).encode()
        prior = dict(trial=x.TRIAL.name, plan_sha256=x.PLAN, serial=x.PROBE, objects=48, code_witnesses=2,
                     quarantine=True, normal_release=False, media_pass=False, same_boot_reuse=False,
                     snapshot_verified=False, prior_receipt_sha256=x._sha(receipt))
        parked = fixture.bins | {'result.json': receipt, 'records.log': self.logs[1]}
        operation = dict(prior, nonce=NONCE, entry_sha256=x._sha(x._file(x.RELEASE/'member_exit.py')), program_sha256=PROGRAM)
        fresh = fixture.bins | {'records.log': self.logs[2], 'records.tcl': x._program()}

        def compare(**changes):
            fresh['operation.json'] = json.dumps(operation | changes).encode()
            return x._compare_snapshot(prior, self.rows, fresh.__getitem__, parked.__getitem__, self.logs[0])

        hashes, proof = compare()
        self.assertEqual(hashes, fixture.receipt)
        self.assertTrue(proof['snapshot_verified'] and proof['quarantine'])
        self.assertFalse(proof['media_pass'] or proof['normal_release'] or proof['same_boot_reuse'])
        for change in (dict(unexpected=True), dict(nonce='0'*32), dict(program_sha256='0'*64),
                       dict(entry_sha256='0'*64), dict(objects=46), dict(quarantine=False),
                       dict(normal_release=True), dict(serial='other')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(**change)
        fresh['records.tcl'] += b'\n'
        with self.assertRaises(ValueError):
            compare()


class MemberFaultTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # No capture access without both seals and the separate original decode.
        x._inventory(x.TRIAL, x.SEAL, 206)
        x._inventory(x.o.member.SETUP, x.SETUP_SEAL, 391)
        x._file(x.RESULT, x.DECODE)
        u, offset, _ = x.o.t_window(x.TRIAL)
        cls.active = u[offset:]
        cls.plan = x.o.get(x.TRIAL/'plan.json')
        cls.evidence = x.o.analyse(lambda k: x._file(x.PARKED/(k+'.bin')), cls.active, ac2=True)
        _, cls.edges = x._reference(cls.plan)

    def test_first_incompatible_old_predicate_and_new_exact_branch(self):
        with self.assertRaisesRegex(ValueError, 'accounted, public_balanced, cancelled_before_dispatch'):
            x._legacy_fault(self.evidence, self.active, self.plan)
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('offline only')), \
             patch.object(x.o.g,'require_free_retired_probe',side_effect=AssertionError('no probe')):
            result = x.check()
        self.assertTrue(result['quarantine'])
        self.assertFalse(any(result[k] for k in ('normal_release','media_pass','snapshot_verified','same_boot_reuse')))
        self.assertEqual((result['g_accepted'],result['t_returned'],result['t_before_dispatch_cancelled']),
                         (69,98,1))

    def test_reject_other_retirement_paths(self):
        for path, value in ((('fault_owners','group_counts'), [0,1]),
                            (('fault_owners','both_cancelled'), False),
                            (('credit_tail','samples','after','pending'), 1),
                            (('media_completions','returns'), 68),
                            (('ws63','TX_LEDGER',0,'submitted'), 99),
                            (('ws63','TX_LEDGER',0,'returned'), 97),
                            (('ws63','fault_tx_final','cancelled_before_dispatch'), None),
                            (('ws63','fault_tx_final','record','dispatch'), 99),
                            (('ws63','fault_tx_final','record','completed'), 1),
                            (('ws63','RX_CUSTODY',0,'borrowed'), 1),
                            (('ws63_pools','credits'), 1), (('normal_release',), True)):
            changed = copy.deepcopy(self.evidence)
            obj = changed
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                x._predispatch_fault(changed, self.active, self.edges)
        wrong = self.active.replace(b'epoch=1 fault=-8 native_fault=-9', b'epoch=1 fault=-3 native_fault=-9')
        self.assertNotEqual(wrong, self.active)
        with self.assertRaises(ValueError):
            x._predispatch_fault(self.evidence, wrong, self.edges)

    def test_timeout_waits_for_release_no_retry(self):
        with patch.object(subprocess, 'Popen') as launch:
            process = launch.return_value.__enter__.return_value
            process.wait.side_effect = [subprocess.TimeoutExpired('synthetic',45), 0]
            with self.assertRaises(subprocess.TimeoutExpired):
                x._run_once(['synthetic'], {}, MagicMock())
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(process.wait.call_count, 2)
            process.kill.assert_not_called()
            process.terminate.assert_not_called()

    def test_frozen_inventory_paths_including_only_pinned_external_tools(self):
        data = x._file(x.o.member.SETUP/'armed.sha256')
        pins = {x.Path(x.os.path.abspath(x.o.ROOT/name)): digest for digest, name in
                (r.split('  ', 1) for r in data.decode().splitlines())}
        outside = {p: v for p, v in pins.items() if x.o.ROOT not in p.parents}
        self.assertEqual(len(outside), 3)
        self.assertTrue(all(x.o.PINS.get(p) == digest for p, digest in outside.items()))
        with patch.object(x.o, 'sha', side_effect=pins.__getitem__), \
             patch.object(x.o, 'static_check', side_effect=RuntimeError('stop before installed checks')):
            with self.assertRaisesRegex(RuntimeError, 'stop before installed checks'):
                x._operator_static()


class ArchivedExitTest(unittest.TestCase):
    """RX_LABEL only. No presumption about a new fault or its timing."""
    @classmethod
    def setUpClass(cls):
        old = x.o.RX_LABEL
        u, offset, _ = x.o.t_window(old)
        cls.active = u[offset:]
        cls.evidence = x.o.analyse(lambda k: x.o.read(old/'observed-3372'/(k+'.bin')), cls.active, ac2=True)
        cls.plan = x.o.get(old/'plan.json')

    def test_earlier_quarantine_and_retained_failure(self):
        out, labels, _ = x._legacy_fault(self.evidence, self.active, self.plan)
        self.assertTrue(labels['complete'] and out['quarantine'])
        self.assertEqual((out['g_accepted'], out['t_returned']), (88, 97))
        self.assertFalse(any(out[k] for k in ('normal_release', 'same_boot_reuse', 'media_pass',
                                              'snapshot_verified', 'read_authorized')))

    def test_old_predicate_stays_strict(self):
        for path, value in ((('fault_owners','list_empty'), False), (('fault_owners','both_cancelled'), False),
                            (('credit_tail','samples','after','credit'), 15), (('ws63_pools','queued'), 1),
                            (('ws63','fault_tx_final','native_retired'), False), (('media_pass',), True)):
            changed = copy.deepcopy(self.evidence)
            obj = changed
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                x._legacy_fault(changed, self.active, self.plan)

    def test_previous_inventory_and_new_extents(self):
        old = x.o.member.ISOLATED
        seal = '55ea75e3a2d076c36217507bae1fb13776a071e3f99928c5685013e093b2246a'
        x._inventory(old, seal, 56)
        self.assertEqual({p.name for p in old.iterdir()}-{'SHA256SUMS'},
                         x._isolation_names(x.o.layout(), final=True))
        with self.assertRaises(ValueError):
            x._inventory(old, seal, 58)
        with self.assertRaises(ValueError):
            x._inventory(old, '0'*64, 56)
        self.assertEqual(len(x._isolation_names(rows(), final=False)), 56)
        self.assertEqual(len(x._isolation_names(rows(), final=True)), 58)


MOCK = r'''
set trace {}
set state 0
proc file {cmd args} {
    switch $cmd {
        dirname {return [join [lrange [split [lindex $args 0] /] 0 end-1] /]}
        tail {return [lindex [split [lindex $args 0] /] end]}
        join {return [join $args /]}
        exists {return 0}
        isfile {return 1}
        default {error "unsupported file command"}
    }
}
proc echo msg {}
proc open {name mode} {if {$mode ne "rb"} {error "not read-only"}; return $name}
proc read path {
    if {[file dirname $path] eq $::out && [file tail $path] eq $::bad} {return BAD}
    return [string repeat x 72]
}
proc close path {}
proc init {} {lappend ::trace INIT}
proc hi3372_mcpu_status {} {
    incr ::state
    if {$::bad eq "prior" && $::state==1} {return {authenticated 1 allrunning 0 allhalted 1}}
    if {$::bad eq "post" && $::state==2} {return {authenticated 1 allrunning 0 allhalted 1}}
    return {authenticated 1 allrunning 1 allhalted 0}
}
proc hi3372_mcpu_connect {} {lappend ::trace CONNECT}
proc halt {} {lappend ::trace HALT}
proc hi3372.mcpu args {}
proc adapter {cmd n} {
    lappend ::trace SPEED$n
    if {$n==100 && $::bad eq "speed"} {error "simulated speed error"}
}
proc dump_image {path addr n} {lappend ::trace READ:$addr:$n}
proc hi3372_debug_release {} {lappend ::trace RELEASE}
proc shutdown {} {lappend ::trace SHUTDOWN}
'''


class TclTest(unittest.TestCase):
    """Run the exact script in an isolated, safe Tcl interpreter using in-memory stubs."""
    def run_mock(self, bad='', signed=x.SIGNED):
        import tkinter
        interp = tkinter.Tcl()
        interp.call('interp', 'create', '-safe', 'sim')

        def run(text):
            return interp.call('interp', 'eval', 'sim', text)

        run(MOCK)
        run('set env(PEER_STAGE) isolation\nset env(READOUT) {%s}\nset env(STAGES_EXIT) %s\n'
            'set env(MEDIA_SIGNED) %s\nset bad {%s}' % (x.OUT, NONCE, signed, bad))
        error = None
        try:
            run(x._program().decode())
        except tkinter.TclError as exc:
            error = str(exc)
        return error, list(interp.splitlist(run('set trace')))

    def test_fixed_order_and_addresses(self):
        error, trace = self.run_mock()
        self.assertIsNone(error)
        expected = ['READ:0x7002d100:72', 'READ:0x7020d100:72']
        expected += [f'READ:0x{a:08x}:{z}' for _,a,z in rows().values()]
        self.assertEqual(trace, ['INIT','CONNECT','HALT','SPEED4000']+expected+
                         ['SPEED100','RELEASE','SHUTDOWN'])

    def test_abort_at_first_changed_byte_and_release(self):
        for bad, reads in (('acpu-live-code-info.bin', 1), ('bt-live-code-info.bin', 2),
                           ('acb-offset.bin', 3), ('member-events.bin', 49), ('early-owner.bin', 50),
                           ('post', 50), ('speed', 50)):
            with self.subTest(bad=bad):
                error, trace = self.run_mock(bad)
                self.assertIsNotNone(error)
                self.assertEqual(sum(s.startswith('READ:') for s in trace), reads)
                self.assertEqual(trace[-2:], ['SPEED100','RELEASE'])
                self.assertNotIn('SHUTDOWN', trace)

    def test_no_halt_on_prior_failure_or_old_image(self):
        error, trace = self.run_mock('prior')
        self.assertIsNotNone(error)
        self.assertEqual(trace, ['INIT'])
        error, trace = self.run_mock(signed=x.o.SIGNED)
        self.assertIsNotNone(error)
        self.assertEqual(trace, [])


if __name__ == '__main__':
    unittest.main()
