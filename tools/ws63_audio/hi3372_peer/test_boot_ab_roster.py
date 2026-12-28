"""Offline controls only. No test starts OpenOCD or calls capture()."""
import copy
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import boot_ab_roster as r
from test_boot_task_309 import sample, uart, profile


MARK = 'a'*64
IMAGE = bytes(range(256))*4
MAPPING = b'HSLink=/dev/bus/usb/001/010, 309=/dev/bus/usb/001/020 P2=/dev/ttyUSB4 309_uart=/dev/ttyUSB7\n'


def fixture(version=2, tid=12):
    p = profile(version)
    p.evidence.update(base=0xa3ae2c, task_array=0xa5349c, task_count=0xa534a8,
                      irq=dict(slot=0x183924, dispatcher=0x34ef00), signed_sha256=r._sha(IMAGE),
                      elf_sha256='e'*64, manifest_sha256='d'*64)
    irq = p.evidence['irq']['dispatcher']
    return p, [irq, *sample(p,tid), irq], uart(tid)


def log(words, mark=MARK):
    images = [f'IMAGE_WITNESS_{k:#x}='+' '.join(map(hex,v))
              for k,v in r.native.image_witnesses(IMAGE).items()]
    rows = [f'ROSTER_WORD_{i}={v:#010x}' for i,v in enumerate(words)]
    return ('\n'.join(['Info : SWD DPIDR 0x5ba02477','ROSTER_BEGIN='+mark,*images,
                       'HALT_REQUESTED=1','SNAPSHOT_RESUMED=running',*rows,*images,
                       'ROSTER_END='+mark,'shutdown command invoked'])+'\n').encode()


class Roster(unittest.TestCase):
    def test_public_words_only(self):
        p, _, _ = fixture()
        code = r._program(p, IMAGE, MARK).decode()
        addresses = [int(a,0)+i*4 for a,n in re.findall(
                     r'\[read_memory (0x[0-9a-f]+) 32 ([12])\]',code) for i in range(int(n))]
        self.assertEqual(addresses, r._projection(p))
        self.assertEqual(len(addresses), 90)
        self.assertEqual(code.count('halt 2000'),1)
        self.assertEqual(code.count('{resume}'),1)
        self.assertEqual(code.count('ws63_ap1_sync_dcache'),1)
        self.assertEqual(code.count('snapshot_check_image 0x'),4)
        self.assertLess(code.index('{resume}'),code.index('echo ROSTER_WORD_'))
        self.assertNotRegex(code,r'\b(?:mww|mwb|write_memory|flash|dump_image|reset|load_image)\b')
        for k in ('base','task_count','task_array'):
            other=copy.deepcopy(p)
            other.evidence[k] += 4
            with self.assertRaises(ValueError):
                r._program(other,IMAGE,MARK)
        p.evidence['irq']['slot'] += 4
        with self.assertRaises(ValueError):
            r._program(p,IMAGE,MARK)

    def test_original_roster_and_irq_are_separate(self):
        for version,tid in [(0,15),(2,12),(2,24)]:
            p,words,raw=fixture(version,tid)
            got=r._decode(p,IMAGE,raw,MARK,log(words))
            self.assertTrue(got['point_verified'] and got['resumed'])
            self.assertFalse(got['full_acceptance'])
            self.assertEqual(got['host_binding']['tid'],tid)
            self.assertEqual(got['by_entry']['wifi_host_task'],[])
            self.assertEqual(got['snapshot_matches'],r.bt.review(p,raw,words[1:-1])['snapshot_matches'])
            for index in (0,-1):
                crossed=words.copy()
                crossed[index] += 4
                bad=r._decode(p,IMAGE,raw,MARK,log(crossed))
                self.assertFalse(bad['point_verified'] or bad['irq_matches'])
                self.assertTrue(bad['snapshot_matches'])
            bad=r._decode(p,IMAGE,uart(26),MARK,log(words))
            self.assertFalse(bad['snapshot_matches'] or bad['point_verified'])
            self.assertTrue(bad['irq_matches'])
            self.assertTrue(bad['live'])
            absent=words.copy()
            absent[3+3*tid]=1
            no_host=r._decode(p,IMAGE,raw,MARK,log(absent))
            self.assertFalse(no_host['point_verified'])
            self.assertEqual(no_host['by_entry']['schedule_loop'],[])

    def test_missing_duplicate_reordered_and_changed_witness(self):
        p,words,raw=fixture()
        original=log(words)
        for a,b in [(b'ROSTER_WORD_3=',b'ROSTER_WORD_4='),(b'ROSTER_WORD_42=',b'ROSTER_WORD_42=-'),
                    (b'ROSTER_BEGIN=',b'ROSTER_BEGIN=X'), (b'RESUMED=running',b'RESUMED=halted'),
                    (b'HALT_REQUESTED=1',b'HALT_REQUESTED=0'),(b'0x5ba02477',b'0x5ba02476'),
                    (b'IMAGE_WITNESS_0x230128=',b'IMAGE_WITNESS_0x230128=0x01 '),
                    (b'ROSTER_END=',b'Error: transfer\nROSTER_END=')]:
            with self.assertRaises(ValueError):
                r._decode(p,IMAGE,raw,MARK,original.replace(a,b,1))
        for broken in [original+original, original[:-8], log(words[:-1]),
                       original.replace(b'ROSTER_END=',b'SNAPSHOT_ERROR\nROSTER_END='),
                       original.replace(b'ROSTER_WORD_50=',b'ROSTER_WORD_50=0x100000000'),
                       original.replace(b'ROSTER_WORD_50=',b'ROSTER_WORD_50=\nROSTER_WORD_50=')]:
            with self.assertRaises(ValueError):
                r._decode(p,IMAGE,raw,MARK,broken)
        words[-2] -= 1
        with self.assertRaises(ValueError):
            r._decode(p,IMAGE,raw,MARK,log(words))

    def test_offline_receipt_and_input_mutations(self):
        p,words,raw=fixture()
        raw=b'prefix'+r.BOOT+b'fixture\r\n'+raw
        span=4096
        tail=b'public test only'
        whole=IMAGE.ljust(span,b'\xff')+tail
        with tempfile.TemporaryDirectory() as tmp:
            trial=Path(tmp).resolve()
            out=trial/'roster309'
            out.mkdir()
            (trial/'readback309').mkdir()
            (trial/'observe').mkdir()
            (trial/'readback309/application.bin').write_bytes(whole)
            uart_path=trial/'observe/23121309.uart.bin'
            uart_path.write_bytes(raw)
            receipt=dict(serial='23121309',image=r._sha(IMAGE),readback_sha256=r._sha(whole),
                         uart_sha256=r._sha(raw),query_media=True,boot_count=1,reset_boundary=dict(offset=6))
            receipt_path=trial/'observe/result.json'
            receipt_path.write_bytes(r._json(receipt))
            with patch.object(r,'_linked',return_value=(p,IMAGE)),patch.multiple(
                    r,FIXED={trial:('b',2,'d'*64,r._sha(whole))},TAIL=r._sha(tail),SPAN=span,TOTAL=len(whole)):
                _,_,selected,inputs=r._inputs(trial)
                self.assertEqual(selected,raw[6:])
                op,script=r._spec(trial,p,IMAGE,inputs,'b'*32)
                self.assertIn('adapter serial 23121309;', ' '.join(op['command']))
                data=log(words,op['mark'])
                files={'operation.json':r._json(op), 'snapshot.tcl':script, 'openocd.log':data,
                       'owners-before.log':MAPPING,'owners-after.log':MAPPING,
                       'exit.json':r._json(dict(exit=0,operation_sha256=r._sha(r._json(op)),
                                     owners_sha256=r._sha(MAPPING),log_sha256=r._sha(data)))}
                for name,b in files.items():
                    (out/name).write_bytes(b)
                self.assertTrue(json.loads(json.dumps(r.check(trial)))['point_verified'])
                for name,b in files.items():
                    (out/name).write_bytes(b+b'!')
                    with self.assertRaises(ValueError):
                        r.check(trial)
                    (out/name).write_bytes(b)
                for change in (dict(serial='23121305'),dict(reset_boundary={'offset':7}),
                               dict(boot_count=True),dict(query_media=1),dict(image='f'*64),
                               dict(uart_sha256='d'*64),dict(readback_sha256='a'*64)):
                    receipt_path.write_bytes(r._json(receipt|change))
                    with self.assertRaises(ValueError):
                        r.check(trial)
                receipt_path.write_bytes(r._json(receipt))
                (trial/'readback309/application.bin').write_bytes(whole[:-1]+b'X')
                with self.assertRaises(ValueError):
                    r.check(trial)

    @unittest.skipUnless(shutil.which('tclsh'), 'optional host-only Tcl simulator')
    def test_owned_release_and_read_failure_in_tcl_interpreter(self):
        p,words,raw=fixture()
        table=dict(zip(r._projection(p),words,strict=True))
        table=' '.join(f'{addr} {word}' for addr,word in table.items())
        # Stand-ins only. No OpenOCD loader, adapter, files, socket or target.
        simulator = r"""
set cpu running
if {$fault eq "foreign"} {set cpu halted}
set halted 0
set resumed 0
set clean 0
set n32 0
set n8 0
proc init {} {puts "Info : SWD DPIDR 0x5ba02477"}
proc echo {value} {puts $value}
proc poll {args} {}
proc targets {name} {set ::target $name}
proc WS63.cpu {arg} {return $::cpu}
proc halt {timeout} {incr ::halted; set ::cpu halted}
proc resume {} {incr ::resumed; if {$::fault ne "resume"} {set ::cpu running}}
proc ws63_ap1_sync_dcache {} {set ::clean 1}
proc read_memory {addr width count} {
    global cpu target fault clean n32 n8 values
    if {$target ne "WS63.ap1"} {error "wrong AP"}
    if {$width == 8} {
        if {$cpu ne "running" || $count != 32} {error "wrong XIP state"}
        incr n8
        if {($fault eq "before" && $n8 == 1) || ($fault eq "after" && $n8 == 3)} {return 0}
        set bytes {}
        for {set i 0} {$i < 32} {incr i} {lappend bytes [expr {($addr + $i) & 255}]}
        return $bytes
    }
    if {!$clean || $cpu ne "halted" || $width != 32} {error "incoherent access"}
    incr n32
    if {$fault eq "read" && $n32 == 20} {error "synthetic read failure"}
    if {$fault eq "header" && $n32 == 2} {return 0}
    set result {}
    for {set i 0} {$i < $count} {incr i} {
        lappend result [format "0x%08x" $values([expr {$addr+4*$i}])]
    }
    return $result
}
proc shutdown {} {puts stderr "$::halted $::resumed $::n32 $::cpu"; puts "shutdown command invoked"}
"""
        for case,want in [('normal','1 1 62 running'),('read','1 1 20 running'),
                ('before','0 0 0 running'),('after','1 1 62 running'),('foreign','0 0 0 halted'),
                ('header','1 1 3 running'),('resume','1 1 62 halted')]:
            source=f'set fault {case}\narray set values {{{table}}}\n'+simulator+r._program(p,IMAGE,MARK).decode()
            result=subprocess.run(['tclsh'],input=source.encode(),capture_output=True,check=True,timeout=3)
            self.assertEqual(result.stderr.decode().strip().splitlines()[-1],want,case)
            if case=='normal':
                self.assertTrue(r._decode(p,IMAGE,raw,MARK,result.stdout)['point_verified'])
            else:
                with self.assertRaises(ValueError,msg=case):
                    r._decode(p,IMAGE,raw,MARK,result.stdout)


if __name__ == '__main__':
    unittest.main()
