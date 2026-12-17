"""Sealed input replay and local Tcl mocks only. Never starts OpenOCD."""
from contextlib import ExitStack
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch,MagicMock

import media_stages_exit as x

o=x.o
REAL_POPEN=subprocess.Popen
MOCK_TCL='''
proc init {} {puts INIT}
proc echo {s} {puts $s}
proc hi3372_mcpu_status {} {return {DMSTATUS 0x000c0c82 authenticated 1 allrunning 1 allhalted 0}}
proc hi3372_mcpu_connect {} {puts CONNECT}
proc halt {} {puts HALT}
proc hi3372.mcpu {args} {}
proc adapter {args} {puts "SPEED $args"}
proc hi3372_debug_release {} {puts RELEASE}
proc shutdown {} {puts SHUTDOWN}
proc dump_image {path address size} {
    puts "READ $address $size"
    set name [file tail $path]
    if {$name eq $::env(BAD)} {
        set fp [open $path wb]
        puts -nonewline $fp bad
        close $fp
    } else {
        file copy [file join $::original $name] $path
    }
    puts "dumped $size bytes in 0.012345s (fixture)"
    puts "Dump image success!"
}
if {[catch {source [lindex $argv 0]} s]} {puts stderr $s;exit 1}
'''


@unittest.skipUnless(x.TRIAL.exists(), 'requires the sealed MEDIA_STAGES pair')
class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(o.g,'require_free_retired_probe',side_effect=AssertionError('offline only')), \
             patch.object(subprocess,'Popen',side_effect=AssertionError('no process in archive review')):
            cls.prior=x.check()
        cls.raw=o.read(x.TRIAL/'observe/23121309.uart.bin')
        cls.offset=o.get(x.TRIAL/'observe/result.json')['reset_boundary']['offset']

    def setUp(self):
        ctx=ExitStack()
        self.addCleanup(ctx.close)
        root=Path(ctx.enter_context(tempfile.TemporaryDirectory(dir='/tmp'))).resolve()
        home=root/'ws63-audio'
        trial=home/x.TRIAL.name
        old=trial/'observed-3372'
        idle=trial/'hi3372-boot-records'
        old.mkdir(parents=True)
        idle.mkdir()
        for p in x.OLD.glob('*.bin'):
            if p.name!='uart.bin':
                shutil.copyfile(p,old/p.name)
        for name in ('result.json','records.log'):
            shutil.copyfile(x.OLD/name,old/name)
        shutil.copyfile(o.outdir(x.TRIAL,'idle')/'records.log',idle/'records.log')
        self.model=root/'mock.tcl'
        self.model.write_text(MOCK_TCL)
        ctx.enter_context(patch.object(o,'SELF',self.model))
        self.out=home/x.OUT.name
        ctx.enter_context(patch.multiple(x,OUT=self.out,OLD=old,TRIAL=trial,PEER=x.SELF.parent))
        self.check=ctx.enter_context(patch.object(x,'check',return_value=self.prior))
        self.install=ctx.enter_context(patch.object(x,'_installed',side_effect=lambda:o.absent(home,self.out.name)))
        self.free=ctx.enter_context(patch.object(o.g,'require_free_retired_probe'))
        self.proc=ctx.enter_context(patch.object(subprocess,'Popen',side_effect=self.simulate))
        self.bad=''
        self.inject={}
        self.trace=''

    def simulate(self,argv,**opts):
        self.assertEqual(argv,o.g.probe_command(self.out/'records.log',self.out/'records.tcl'))
        env=dict(opts['env'],BAD=self.bad)
        env.update(self.inject)
        # No argv from probe_command is executed. The sole process is local tclsh.
        with REAL_POPEN(['tclsh',str(self.model),str(self.out/'records.tcl')],env=env,
                        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as model:
            self.trace=model.communicate(timeout=5)[0]
        (self.out/'records.log').write_text('serial='+o.g.PROBE+'\n'+self.trace)
        process=MagicMock()
        process.__enter__.return_value.wait.return_value=model.returncode
        return process

    def test_exact_addresses_and_release(self):
        report=x.reread()
        self.assertTrue(report['snapshot_verified'])
        self.assertFalse(report['normal_release'] or report['same_boot_reuse'] or report['media_pass'])
        self.assertEqual(len(o.get(self.out/'result.json')),48)
        expected=[(0x7002d100,72),(0x7020d100,72)]+[(a,n) for _,a,n in o.layout().values()]
        self.assertEqual([(int(a,16),int(n)) for a,n in re.findall(r'READ (\S+) (\d+)',self.trace)],expected)
        self.assertEqual(self.trace.count('RELEASE'),1)
        self.assertIn('SPEED speed 100\nRELEASE\nAFTER=',self.trace)
        self.assertNotRegex(x._program().decode(),r'hi3372_chip_reset|\b(mww|mwb|resume|write_memory)\b|PMU=')
        self.assertRaises(ValueError,x.reread)
        self.proc.assert_called_once()

    def test_changed_code(self):
        self.bad='bt-live-code-info.bin'
        self.assertRaises(ValueError,x.reread)
        self.assertEqual(self.trace.count('READ '),2)
        self.assertEqual(self.trace.count('RELEASE'),1)
        self.assertFalse((self.out/'result.json').exists())

    def test_changed_retired_object(self):
        self.bad='connection.bin'
        self.assertRaises(ValueError,x.reread)
        self.assertEqual(self.trace.count('READ '),7)
        self.assertIn('changed retired object connection',self.trace)
        self.assertEqual(self.trace.count('RELEASE'),1)
        self.assertFalse((self.out/'isolation.json').exists())
        self.assertRaises(ValueError,x.reread)
        self.proc.assert_called_once()

    def test_invalid_core_state(self):
        self.model.write_text(MOCK_TCL.replace('allhalted 0','allhalted 1'))
        self.assertRaises(ValueError,x.reread)
        self.assertNotIn('CONNECT',self.trace)
        self.assertNotIn('READ ',self.trace)
        self.assertEqual(self.free.call_count,3)

    def test_wrong_stage(self):
        self.inject={'PEER_STAGE':'boot'}
        self.assertRaises(ValueError,x.reread)
        self.assertNotIn('INIT',self.trace)

    def test_changed_script_or_receipt(self):
        x.reread()
        for name in ('tx-first-order.bin','owner-cancel.bin','records.tcl','bt-expected-code-info.bin',
                     'result.json','isolation.json'):
            path=self.out/name
            raw=path.read_bytes()
            with self.subTest(name=name),self.assertRaises(ValueError):
                path.write_bytes(raw[:-2]+b'00')
                x.verify()
            path.write_bytes(raw)
        (self.out/'extra').touch()
        self.assertRaises(ValueError,x.verify)
        self.proc.assert_called_once()

    def test_trace_reuse_or_failure(self):
        x.reread()
        log=self.out/'records.log'
        original=log.read_text()
        prior=(x.OLD/'records.log').read_text()
        timings=iter(re.findall(r'^dumped .+$',prior,re.M))
        copied=re.sub(r'^dumped .+$',lambda _:next(timings),original,flags=re.M)
        for text in (copied,original.replace('AFTER=','LATE='),original.replace('STAGES_EXIT=','BAD='),
                     original.replace(o.g.PROBE,'00000000'),original.replace('allrunning 1','allrunning 0'),
                     original.replace('PEER_STAGE_OK=isolation','PEER_STAGE_OK=retired')):
            with self.assertRaises(ValueError):
                log.write_text(text)
                x._compare(self.prior)

    def test_draft_refused_before_probe(self):
        with patch.object(x,'PEER',self.out):
            self.assertRaises(ValueError,x.reread)
        self.check.assert_not_called()
        self.free.assert_not_called()
        self.proc.assert_not_called()

    def test_before_probe(self):
        self.check.side_effect=ValueError('changed archive')
        self.assertRaises(ValueError,x.reread)
        self.install.assert_not_called()
        self.check.side_effect=None
        self.install.side_effect=ValueError('unverified image')
        self.assertRaises(ValueError,x.reread)
        self.free.assert_not_called()
        self.install.side_effect=None
        self.free.side_effect=ValueError('busy')
        self.assertRaises(ValueError,x.reread)
        self.assertFalse(self.out.exists())
        self.proc.assert_not_called()

    def test_wrong_seal(self):
        with patch.multiple(x,TRIAL=o.TRIAL,SEAL='0'*64):
            self.assertRaises(ValueError,x._sealed)
        self.free.assert_not_called()

    def test_ownership_and_incomplete_exit(self):
        def fetch(name):
            return (x.OLD/(name+'.bin')).read_bytes()
        r=o.analyse(fetch,self.raw[self.offset:])
        x._fault(r)
        for name,k,value in [('terminal_loss','quarantine',False),('loss_tail','first_bad',1),
                             ('fault_owners','list_empty',False),('ws63_pools','txpd',1),
                             ('credit_tail','order','down_after_event'),('media_completions','applied',91)]:
            with patch.dict(r[name],{k:value}),self.assertRaises(ValueError):
                x._fault(r)


if __name__=='__main__':
    unittest.main(verbosity=2)
