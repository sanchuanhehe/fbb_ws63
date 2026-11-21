"""Execute generated Tcl against target-command stubs, never a device."""
import subprocess
import unittest
from core_fault_watch import fields, script


LAYOUT={k:{'address':0xa00000+i*4,'size':4} for i,k in enumerate(
    ('core_generation','core_state','source_generated'))}


def simulate(mode):
    stub=r'''
set state running
set mode MODE
set selected WS63.cpu
proc WS63.cpu {op} {global state; return $state}
proc init {} {}
proc poll {args} {}
proc targets {t} {global selected; set selected $t}
proc ws63_ap1_sync_dcache {} {}
proc halt {args} {global state; set state halted; puts OWN_HALT}
proc resume {} {global state; set state running; puts OWN_RESUME}
proc bp {args} {puts OWN_BP}
proc rbp {args} {puts OWN_RBP}
proc echo {s} {puts $s}
proc shutdown {} {}
proc read_memory {addr width count} {
 global mode
 if {$addr==0x2582ce} {
  if {$mode eq "code"} {return {0 0 0 0 0 0 0 0}}
  if {$mode eq "hex"} {return {0x68 0x80 0x2a 0x84 0x83 0x27 0x84 0x53}}
  if {$mode eq "short"} {return {0x68 0x80}}
  return {104 128 42 132 131 39 132 83}
 }
 if {$addr==0xa00000} {return 1}
 if {$addr==0xa00004} {return 1}
 if {$addr==0xa00008 && $mode eq "late"} {return 1}
 return [lrepeat $count 0]
}
proc wait_halt {ms} {
 global state mode
 if {$mode eq "timeout"} {error timeout}
 set state halted
}
proc capture {code} {
 global mode
 if {$mode eq "unknown"} {return {pc (/32): 0x002582d0}}
 return {pc (/32): 0x002582ce}
}
proc reg {args} {}
'''.replace('MODE',mode)
    # Tcl returns exit0 for catch; assertions inspect explicit ownership markers.
    return subprocess.check_output(['tclsh'],input=stub+script(LAYOUT,0x2582ce,
        bytes.fromhex('68802a8483278453')),text=True,stderr=subprocess.STDOUT)


class Watch(unittest.TestCase):
    def test_hit_copies_and_releases_only_owned_breakpoint(self):
        text=simulate('hit')
        for marker in ('WATCH_ARMED=1','WATCH_HIT=1','WATCH_RESULT=0','WATCH_RESUMED=running'):
            self.assertIn(marker,text)
        self.assertEqual(text.count('OWN_RBP'),1)
        self.assertEqual(text.count('SNAPSHOT_'),len(LAYOUT))

    def test_timeout_removes_breakpoint_and_resumes(self):
        text=simulate('timeout')
        self.assertIn('WATCH_ERROR=timeout',text)
        self.assertIn('WATCH_RESUMED=running',text)
        self.assertEqual(text.count('OWN_RBP'),1)
        self.assertNotIn('WATCH_HIT=1',text)

    def test_actual_hex_read_memory_format(self):
        text=simulate('hex')
        self.assertIn('WATCH_HIT=1',text)
        self.assertIn('WATCH_RESULT=0',text)

    def test_truncated_code_is_not_an_identity_match(self):
        text=simulate('short')
        self.assertIn('code identity length mismatch',text)
        self.assertNotIn('OWN_BP',text)

    def test_unexpected_halt_is_never_resumed(self):
        text=simulate('unknown')
        self.assertIn('WATCH_ERROR=unexpected halt',text)
        self.assertIn('WATCH_RESUMED=halted',text)
        self.assertEqual(text.count('OWN_RESUME'),1) # arming only

    def test_late_arm_rejected_before_breakpoint(self):
        text=simulate('late')
        self.assertIn('arming after media is forbidden',text)
        self.assertNotIn('OWN_BP',text)
        self.assertIn('WATCH_RESUMED=running',text)

    def test_code_mismatch_rejected_before_breakpoint(self):
        text=simulate('code')
        self.assertIn('code identity mismatch',text)
        self.assertNotIn('OWN_BP',text)
        self.assertIn('WATCH_RESUMED=running',text)

    def test_fixed_scalar_flash_bounds(self):
        self.assertLessEqual(len(fields()),320)
        for loc in ({'address':0x180000,'size':4},{'address':0xa00000,'size':648}):
            with self.assertRaises(ValueError):script({'bad':loc},0x2582ce,b'12345678')
        with self.assertRaises(ValueError):script(LAYOUT,0x2582cf,b'12345678')


if __name__=='__main__':unittest.main()
