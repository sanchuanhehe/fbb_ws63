"""No hardware. Execute the PMU and record scripts against local Tcl stubs."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import phy_boot as b

STUB=r'''
proc init {} {}
proc echo {v} {puts $v}
proc shutdown {} {puts "shutdown command invoked"}
proc hi3372_mcpu_status {} {return {DMSTATUS 0x000c0c82 authenticated 1 allrunning 1 allhalted 0}}
proc hi3372_chip_reset {s} {puts TEST_RESET;return {request_sent 1}}
proc adapter {args} {}
proc sleep {n} {}
proc source {s} {}
proc offset_with_hart {body alternate triggers} {
    if {$triggers || $alternate ne ""} {error "wrong mode"}
    uplevel 1 $body
    puts "OFFSET_TRACE cleanup=running"
}
proc offset_read_bytes {base n} {
    switch $base {
        0xaabdc {return c0992a84}
        0xaeec0 {return 05660326}
        0xaed4e {return [string repeat 42 108]}
        0xaede0 {return [string repeat 45 132]}
        default {error "range"}
    }
}
proc hi3372_mcpu_connect {} {}
proc hi3372.mcpu {args} {}
proc halt {} {}
proc hi3372_debug_release {} {puts RELEASE}
proc dump_image {p a n} {
    puts "dumped $n bytes in 1.0s "
    if {$n == 72 && [string match "*-live-code-info.bin" $p]} {
        file copy [string map {-live- -expected-} $p] $p
    }
}
'''


def run(code,setup=''):
    with tempfile.TemporaryDirectory() as tmp:
        for k,v in b.r.references().items():
            (Path(tmp)/(k+'-expected-code-info.bin')).write_bytes(v)
        script=STUB+'\nset ::env(READOUT) '+tmp+'\n'+setup+'\n'+code
        f=Path(tmp)/'fixture.tcl'
        f.write_text(script)
        return subprocess.run(['tclsh',str(f)],capture_output=True,text=True,check=True).stdout


class Tests(unittest.TestCase):
    def test_public(self):
        actual=run(b.TCL.read_text())
        self.assertEqual(actual.count('TEST_RESET'),1)
        self.assertEqual([len(x) for x in b.decode(actual).values()],[108,132])
        for witness in ('PHY_RESET=confirmed','OFFSET_TRACE cleanup=running','PHY_AFTER=DMSTATUS','PHY_CODE_OK'):
            with self.assertRaises(ValueError):b.decode(actual.replace(witness,''))
        with self.assertRaises(ValueError):b.decode(actual+actual)

    def test_wrong_rom(self):
        with self.assertRaises(subprocess.CalledProcessError):
            run(b.TCL.read_text(),'proc offset_read_bytes {a n} {return 00000000}')

    def test_gates(self):
        source=(b.W/'operator.tcl').read_text()
        for name in ('before','after'):
            text=run(b.snapshot_script(source,name).decode())
            self.assertNotIn('TEST_RESET',text)
            self.assertEqual(text.count('dumped '),52)
            self.assertIn('PEER_STAGE_OK='+name,text)
            self.assertEqual(text.splitlines().count('RELEASE'),1)
        with self.assertRaises(ValueError): b.snapshot_script(source,'boot')

    def test_retired_archive(self):
        self.assertEqual(len(b.r.layout(b.W)),50)
        b.o.idle_state(b.IDLE)
        self.assertTrue(b.plan()['media']==0)


if __name__=='__main__':
    unittest.main()
