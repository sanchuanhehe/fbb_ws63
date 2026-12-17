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


@unittest.skipUnless(x.GUARD.trial.exists(), 'requires the sealed MEDIA_GUARD pair')
class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(o.g,'require_free_retired_probe',side_effect=AssertionError('offline only')), \
             patch.object(subprocess,'Popen',side_effect=AssertionError('no process in archive review')):
            cls.prior=x.check(x.GUARD)
        cls.raw=o.read(x.GUARD.trial/'observe/23121309.uart.bin')
        cls.offset=o.get(x.GUARD.trial/'observe/result.json')['reset_boundary']['offset']

    def setUp(self):
        ctx=ExitStack()
        self.addCleanup(ctx.close)
        root=Path(ctx.enter_context(tempfile.TemporaryDirectory(dir='/tmp'))).resolve()
        home=root/'ws63-audio'
        trial=home/x.GUARD.trial.name
        old=trial/'observed-3372'
        idle=trial/'hi3372-boot-records'
        old.mkdir(parents=True)
        idle.mkdir()
        for p in x.GUARD.prior.glob('*.bin'):
            if p.name!='uart.bin':
                shutil.copyfile(p,old/p.name)
        for name in ('result.json','records.log'):
            shutil.copyfile(x.GUARD.prior/name,old/name)
        shutil.copyfile(o.outdir(x.GUARD.trial,'idle')/'records.log',idle/'records.log')
        self.model=root/'mock.tcl'
        self.model.write_text(MOCK_TCL)
        ctx.enter_context(patch.object(o,'SELF',self.model))
        self.out=home/x.GUARD.out.name
        ctx.enter_context(patch.multiple(x,GUARD=x.GUARD._replace(trial=trial,out=self.out),PEER=x.SELF.parent))
        self.check=ctx.enter_context(patch.object(x,'check',return_value=self.prior))
        self.install=ctx.enter_context(patch.object(x,'_installed',side_effect=lambda window:o.absent(home,self.out.name)))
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
        report=x.reread(x.GUARD)
        self.assertTrue(report['snapshot_verified'])
        self.assertFalse(report['normal_release'] or report['same_boot_reuse'] or report['media_pass'])
        self.assertEqual(len(o.get(self.out/'result.json')),48)
        expected=[(0x7002d100,72),(0x7020d100,72)]+[(a,n) for _,a,n in o.layout().values()]
        self.assertEqual([(int(a,16),int(n)) for a,n in re.findall(r'READ (\S+) (\d+)',self.trace)],expected)
        self.assertEqual(self.trace.count('RELEASE'),1)
        self.assertIn('SPEED speed 100\nRELEASE\nAFTER=',self.trace)
        self.assertNotRegex(x._program(x.GUARD).decode(),r'hi3372_chip_reset|\b(mww|mwb|resume|write_memory)\b|PMU=')
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.proc.assert_called_once()

    def test_changed_code(self):
        self.bad='bt-live-code-info.bin'
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.assertEqual(self.trace.count('READ '),2)
        self.assertEqual(self.trace.count('RELEASE'),1)
        self.assertFalse((self.out/'result.json').exists())

    def test_changed_retired_object(self):
        self.bad='connection.bin'
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.assertEqual(self.trace.count('READ '),7)
        self.assertIn('changed retired object connection',self.trace)
        self.assertEqual(self.trace.count('RELEASE'),1)
        self.assertFalse((self.out/'isolation.json').exists())
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.proc.assert_called_once()

    def test_invalid_core_state(self):
        self.model.write_text(MOCK_TCL.replace('allhalted 0','allhalted 1'))
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.assertNotIn('CONNECT',self.trace)
        self.assertNotIn('READ ',self.trace)
        self.assertEqual(self.free.call_count,3)

    def test_wrong_stage(self):
        self.inject={'PEER_STAGE':'boot'}
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.assertNotIn('INIT',self.trace)

    def test_changed_script_or_receipt(self):
        x.reread(x.GUARD)
        for name in ('tx-first-order.bin','owner-cancel.bin','records.tcl','bt-expected-code-info.bin',
                     'result.json','isolation.json'):
            path=self.out/name
            raw=path.read_bytes()
            with self.subTest(name=name),self.assertRaises(ValueError):
                path.write_bytes(raw[:-2]+b'00')
                x.verify(x.GUARD)
            path.write_bytes(raw)
        (self.out/'extra').touch()
        self.assertRaises(ValueError,x.verify,x.GUARD)
        self.proc.assert_called_once()

    def test_trace_reuse_or_failure(self):
        x.reread(x.GUARD)
        log=self.out/'records.log'
        original=log.read_text()
        prior=(x.GUARD.prior/'records.log').read_text()
        timings=iter(re.findall(r'^dumped .+$',prior,re.M))
        copied=re.sub(r'^dumped .+$',lambda _:next(timings),original,flags=re.M)
        for text in (copied,original.replace('AFTER=','LATE='),original.replace('STAGES_EXIT=','BAD='),
                     original.replace(o.g.PROBE,'00000000'),original.replace('allrunning 1','allrunning 0'),
                     original.replace('PEER_STAGE_OK=isolation','PEER_STAGE_OK=retired')):
            with self.assertRaises(ValueError):
                log.write_text(text)
                x._compare(self.prior,x.GUARD)

    def test_draft_refused_before_probe(self):
        with patch.object(x,'PEER',self.out):
            self.assertRaises(ValueError,x.reread,x.GUARD)
        self.check.assert_not_called()
        self.free.assert_not_called()
        self.proc.assert_not_called()

    def test_before_probe(self):
        self.check.side_effect=ValueError('changed archive')
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.install.assert_not_called()
        self.check.side_effect=None
        self.install.side_effect=ValueError('unverified image')
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.free.assert_not_called()
        self.install.side_effect=None
        self.free.side_effect=ValueError('busy')
        self.assertRaises(ValueError,x.reread,x.GUARD)
        self.assertFalse(self.out.exists())
        self.proc.assert_not_called()

    def test_wrong_seal(self):
        self.assertRaises(ValueError,x._sealed,x.GUARD._replace(seal='0'*64))
        self.assertRaises(ValueError,x.reread,x.STAGES)
        self.assertRaises(ValueError,x.reread,x.GUARD._replace(out=self.out/'other'))
        self.free.assert_not_called()

    def test_ownership_and_incomplete_exit(self):
        def fetch(name):
            return (x.GUARD.prior/(name+'.bin')).read_bytes()
        r=o.analyse(fetch,self.raw[self.offset:],ac2=True)
        self.assertRaises(ValueError,x._fault,r)
        self.assertRaises(ValueError,x._fault,r,ac2=True)
        x._fault(r,ac2=True,guard=True)
        for name,k,value in [('terminal_loss','quarantine',False),('loss_tail','first_bad',1),
                             ('fault_owners','list_empty',False),('ws63_pools','txpd',1),
                             ('credit_tail','order','down_after_event'),('media_completions','applied',90),
                             ('fangge_checks','suite_both_ac2',False)]:
            with patch.dict(r[name],{k:value}),self.assertRaises(ValueError):
                x._fault(r,ac2=True,guard=True)


class ClosedWindows(unittest.TestCase):
    def test_no_physical_reread(self):
        with patch.object(x,'check',side_effect=AssertionError('must stop before archive access')), \
             patch.object(o.g,'require_free_retired_probe',side_effect=AssertionError('offline only')):
            for w in (x.STAGES,x.AC2,x.GUARD,x.RECEIPT):
                with self.subTest(w=w.out.name), self.assertRaisesRegex(ValueError,'sealed'):
                    x.reread(w)

    @unittest.skipUnless((x.GUARD.out/'SHA256SUMS').exists(),'requires the sealed GUARD exit')
    def test_guard_frozen_exit_remains_quarantined(self):
        with patch.object(subprocess,'Popen',side_effect=AssertionError('offline only')):
            result=x.verify(x.GUARD)
            self.assertTrue(result['snapshot_verified'] and result['quarantine'])
            self.assertFalse(result['normal_release'] or result['same_boot_reuse'] or result['media_pass'])
            self.assertEqual(result['objects'],46)
            self.assertEqual(result['code_witnesses'],2)

    @unittest.skipUnless((x.AC2.out/'SHA256SUMS').exists(),'requires the sealed MEDIA_AC2 exit')
    def test_ac2_frozen_exit_remains_quarantined(self):
        with patch.object(subprocess,'Popen',side_effect=AssertionError('offline only')):
            result=x.verify(x.AC2)
            self.assertTrue(result['snapshot_verified'] and result['quarantine'])
            self.assertFalse(result['normal_release'] or result['same_boot_reuse'] or result['media_pass'])
            original_sha=o.sha
            with patch.object(o,'sha',side_effect=lambda p:'0'*64 if p==x.AC2.out/'records-console.log' else original_sha(p)):
                self.assertRaisesRegex(ValueError,'changed AC2 exit evidence',x._compare,{},x.AC2)


@unittest.skipUnless((x.STAGES.out/'isolation.json').exists(), 'requires the sealed MEDIA_STAGES exit')
class SealedStages(unittest.TestCase):
    def test_original_receipt(self):
        with patch.object(o.g,'require_free_retired_probe',side_effect=AssertionError('offline only')), \
             patch.object(subprocess,'Popen',side_effect=AssertionError('no physical access')):
            self.assertTrue(x.verify()['snapshot_verified'])
            self.assertRaises(ValueError,x.reread)




@unittest.skipUnless((x.RECEIPT.out/'SHA256SUMS').exists(),'requires the sealed RECEIPT exit')
class ReceiptIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        x.check(x.RECEIPT)
        uart,offset,_=o.t_window(x.RECEIPT.trial)
        cls.u=uart[offset:]
        cls.v=o.analyse(lambda k:o.read(x.RECEIPT.prior/(k+'.bin')),cls.u,ac2=True)

    def reject(self,v,u):
        with self.assertRaises(ValueError):
            x._fault(v,ac2=True,guard=True,receipt_active=u)

    def test_closed_exit(self):
        with patch.object(subprocess,'Popen',side_effect=AssertionError('offline only')):
            result=x.verify(x.RECEIPT)
            self.assertTrue(result['quarantine'] and result['snapshot_verified'])
            for k in ('normal_release','same_boot_reuse','media_pass','t_public_balanced','t_accounted'):
                self.assertIs(result[k],False)
            self.assertEqual((result['objects'],result['code_witnesses']),(46,2))
            self.assertEqual((result['t_after_dispatch_cancelled'],result['t_cancelled_ticket'],
                              result['t_cancelled_event']),(1,97,112))
            for pin in ('RECEIPT_EXIT_SEAL','RECEIPT_PROGRAM','RECEIPT_READER'):
                with patch.object(x,pin,'0'*64), self.assertRaises(ValueError):
                    x.verify(x.RECEIPT)

    def test_old_fault_gate_stays_failed(self):
        with self.assertRaises(ValueError):
            x._fault(self.v,ac2=True,guard=True)
        with self.assertRaises(ValueError):
            o.g.check_rx_base_retirement(x.RECEIPT.prior)
        self.assertFalse(self.v['ws63']['fault_tx_final']['accounted'])
        self.assertFalse(self.v['ws63']['fault_tx_final']['public_balanced'])

    def test_public_build_call_edges(self):
        import struct
        p=o.profile(x.RECEIPT.trial)
        m=p.build/'manifest.json'
        self.assertEqual(o.sha(m),p.manifest)
        files=o.get(m)['files']
        self.assertEqual(files['ws63-audio.elf']['sha256'],p.elf)
        symbols=p.build/'symbols.txt'
        self.assertEqual(o.sha(symbols),files['symbols.txt']['sha256'])
        expected={'evt_task_gle_iob_flush_and_free_txnode':0x34c130,
                  'evt_task_gle_iob_free_tx_prog_queue':0x34ced4,
                  'evt_task_gle_iob_tx_node_free':0x2909aa}
        found=[(line.split()[-1],int(line.split()[0],16)) for line in symbols.read_text().splitlines()
               if line.split() and line.split()[-1] in expected]
        self.assertEqual(sorted(found),sorted(expected.items()))
        # Inspect just the public executable section metadata and the two branch sites.
        with o.iq._file(p.build/'ws63-audio.elf').open('rb') as f:
            header=f.read(52)
            self.assertEqual(header[:6],b'\x7fELF\x01\x01')
            index,=struct.unpack_from('<I',header,32)
            stride,=struct.unpack_from('<H',header,46)
            f.seek(index+24*stride)
            _,kind,flags,base,off,size=struct.unpack('<6I',f.read(24))
            self.assertEqual((kind,flags&4,base,size),(1,4,0x339b98,0x235ea))
            for site in (0x34c130+94,0x34ced4+44):
                f.seek(off+site-base)
                word,=struct.unpack('<I',f.read(4))
                delta=((word>>21&1023)<<1 | (word>>20&1)<<11 | word&0xff000)-((word>>31)<<20)
                self.assertEqual((word&0xfff,site+delta),(0xef,0x2909aa))

    def test_cancellation_and_existing_gates(self):
        from copy import deepcopy
        cases=(('normal_release',True),('media_pass',True),('same_boot_reuse',True),
               ('credit_tail.samples.after.pending',1),('credit_tail.samples.before.returns',66),
               ('boundary.samples.local_stop_exit.authorized',0),('boundary.samples.peer_stop_exit.authorized',1),
               ('boundary.samples.peer_stop_exit.in_flight',1),('methods.remote_stop',1),
               ('fault_owners.both_cancelled',False),('terminal_loss.quarantine',False),
               ('media_completions.conflict',0),('ws63_pools.txpd',1),('ws63.TX_LEDGER.0.returned',96),
               ('ws63.TX_LEDGER.0.raw08',0),('ws63.fault_tx_final.record.cancelled',0),
               ('ws63.fault_tx_final.accounted',True),('ws63.fault_tx_final.public_balanced',True),
               ('ws63.fault_tx_final.cancelled_before_dispatch',1),('ws63.END.0.tx_error',96),
               ('ws63.FAULT_SOURCE_RUN.0.generated',97),('tx_selection.samples.0.words.ctx',2))
        for path,value in cases:
            v=deepcopy(self.v)
            d=v
            keys=path.split('.')
            for key in keys[:-1]:
                d=d[int(key) if key.isdigit() else key]
            self.assertNotEqual(d[keys[-1]],value)
            d[keys[-1]]=value
            with self.subTest(field=path):
                self.reject(v,self.u)
    def test_changed_ticket_or_return_source(self):
        end=next(s for s in self.u.splitlines() if s.startswith(b'[AUDIOPCM] TX_RETIRE_BLOCK offset=96 '))
        self.assertIn(b'008000fd',end)
        cases=((b'pc=3460868 context=2',b'pc=3457426 context=2'),
               (b'pc=3460868 context=2',b'pc=3460868 context=0'),
               (b'context=2 samples=1',b'context=2 samples=2'),
               (b'context=0 samples=96',b'context=0 samples=95'),
               (b'or8=0 or10=128',b'or8=0 or10=0'),
               (end,end.replace(b'008000fd',b'008000ff')),
               (end,end.replace(b'008000fd',b'000000fd')),
               (end,b''))
        for i,(a,b) in enumerate(cases):
            self.assertEqual(self.u.count(a),1)
            with self.subTest(case=i):
                self.reject(self.v,self.u.replace(a,b))
    def test_ticket_coverage(self):
        from collections import Counter
        import tx_retire_track as track
        rows=track.decode(self.u,dict(parent=1,source=1,epoch=1,handle=1),97)
        self.assertEqual(Counter(r['flags'] for r in rows),{255:96,253:1})
        self.assertEqual([i for i in range(14,113) if i not in {r['event'] for r in rows}],[20,24])

if __name__=='__main__':
    unittest.main(verbosity=2)
