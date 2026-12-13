# No hardware. Also runnable with the pinned OpenOCD -c noinit -f ... -c shutdown.
set root [file dirname [info script]]
foreach name {stock_acb_offset_trace stock_b2_schedule_trace live_map} {
    source [file join $root $name.tcl]
}
if {![llength [info commands echo]]} {proc echo {s} {puts $s}}
proc verify {ok} {if {![uplevel 1 [list expr $ok]]} {error "failed: $ok"}}
proc hi3372_with_dap_clock {body} {uplevel 1 $body}
proc hi3372_reg {args} {return 0x74770001}
proc hi3372_read_word {ap a} {
    if {$ap != 0} {error "unexpected AP"}
    if {$a == 0xa603cd18} {return $::code}
    if {$a == 0xa603c54c} {return 0xd80395be}
    if {$a >= 0xa6000000} {set a [expr {$a-0xa6000000}]}
    return $::mem([expr {$a+0}])
}
foreach {addr word} {
    0x8a0 3 0x92c 0x3778 0xfe74 0x1a880 0x10314 0x1b000
    0x1a898 0x00010000 0x1a89c 2 0x1b000 0x800 0x1b06c 0x1a880 0x1a8dc 64
    0x59813878 0x01020304 0x5981387c 0x99990506 0x598138d0 0x07089999 0x598138d4 0x9999090a
    0x5981395c 0x11223344 0x59813960 0x99995566 0x598139b4 0x77889999 0x598139b8 0x999999aa
    0x59813980 0xffffffff 0x59813984 0x0040ffff 0x59813988 0x80000000
} {set mem([expr {$addr+0}]) $word}
set code 0x0c451503
set halted 0
set halts 0
set dm 0
set gpr(8) 85
set gpr(9) 99
foreach reg {0x10 0x80 0x84 0x88} {set ap2($reg) 21}
proc offset_ap2_read {a} {
    switch $a {
        0x44 {return [expr {$::halted ? 0x282 : 0x20882}]}
        0x40 {return $::dm}
        0x58 {return 0x03000001}
        0x60 {return 0}
    }
    return $::ap2($a)
}
proc offset_ap2_write {a v} {
    if {$a == 0x40} {
        if {$v == 0x80000001} {set ::halted 1; incr ::halts}
        if {$v == 0x40000001} {set ::halted 0}
        set ::dm $v
    } else {set ::ap2($a) $v}
}
proc offset_gpr {n args} {
    if {[llength $args]} {set ::gpr($n) [lindex $args 0]}
    return $::gpr($n)
}
proc offset_csr {reg} {verify {$reg == 0x7b1}; return 0x12345}
proc offset_abstract {cmd} {
    verify {$::halted && $cmd == 0x00240000}
    set ::gpr(9) $::mem($::gpr(8))
    incr ::gpr(8) 4
}
proc check_restored {n} {
    verify {!$::halted && !$::dm && $::halts == $n}
    verify {$::gpr(8) == 85 && $::gpr(9) == 99}
    foreach reg {0x10 0x80 0x84 0x88} {verify {$::ap2($reg) == 21}}
}
set retired [file join $root __no_retirement__]
set a [live_map_probe $retired]
verify {[string match "*via=AP0 pc=none *parent=04030201060508070a09 child=4433221166558877aa99 event=64 tx=549755813887 rx=64" $a]}
check_restored 0
set duplicate [live_map_probe $retired 1]
verify {[llength $duplicate] == 2 && [lindex $duplicate 0] eq $a && [lindex $duplicate 1] eq $a}
foreach {addr word} {
    0x1a914 0x1234 0x1a918 0x00020001 0x1a91c 0x00040003 0x1a920 0xffff0005
    0x1aa24 0xf102ffff 0x1aa2c 0xdead0140 0x10c00 0xffff05ff
} {set mem([expr {$addr+0}]) $word}
set rx [live_map_probe $retired 1 1]
set suffix " ref=34120000 counts=01000200030004000500 length=4001 route=02 h=05 ref_end=34120000 event_end=40000000"
verify {[llength $rx] == 2 && [lindex $rx 1] eq "$a$suffix"}
verify {[catch {live_map_probe $retired 0 1}]}
verify {[catch {live_map_probe [info script] 1}]}
check_restored 0
set code 0
verify {[catch {live_map_probe $retired 1} err] && $err eq "AP0 code witness unavailable"}
check_restored 0
verify {[catch {live_map_probe [info script]}]}
check_restored 0
set b [live_map_probe $retired]
verify {$b eq [string map {AP0 AP2 none 0x12345} $a]}
check_restored 1
set n 1
foreach {addr bad} {0xfe74 0x1a881 0xfe74 0x1fff0 0x10314 0x1a880 0x92c 0x377c
                    0x8a0 2 0x1a89c 1 0x1b000 0x900 0x1b06c 0x1a884} {
    set addr [expr {$addr+0}]
    set saved $mem($addr)
    set mem($addr) $bad
    verify {[live_map_probe $retired] eq ""}
    check_restored [incr n]
    set mem($addr) $saved
}
echo "LIVE_MAP_FIXTURE_OK"
