# Host Tcl only, no OpenOCD commands. Any unmocked transport op is an error.
source [file join [file dirname [info script]] phy_time.tcl]
proc ck {x} {if {![uplevel 1 [list expr $x]]} {error "test failed: $x"}}
proc hi3372_reg {args} {
    ck {$args eq "apreg 2 0xfc"}
    return [expr {$::fault eq "bad_ap" ? 0 : 0x74770001}]
}
proc hi3372_mcpu_status {} {
    incr ::status
    return [list authenticated 1 allrunning [expr {$::fault ne "pre" && !($::fault eq "post" && $::status > 1)}] allhalted 0]
}
proc hi3372_with_dap_clock {body} {
    incr ::entered
    set failed [catch {uplevel 1 $body} detail]
    incr ::released
    if {$::fault eq "restore"} {error "DAP clock restore failed"}
    if {$failed} {error $detail}
}
proc hi3372_read_word {ap addr} {
    if {$ap == 2} {
        ck {$addr == 0x44}
        incr ::checked
        if {$::fault eq "sleep" || ($::fault eq "powerloss" && $::checked == 2)} {return 0}
        if {$::fault eq "missing"} {return 0xf882}
        return 0x000c0c82
    }
    ck {$ap == 0}
    foreach {a code} {0xa603cd18 0x0c451503 0xa603c54c 0xd80395be 0xa60aabdc 0x842a99c0 0xa60aeec0 0x26036605} {
        if {$a == $addr} {
            if {$::fault eq $a || ($::fault eq "tail" && $::checked == 3 && $a == 0xa60aeec0)} {return 0x3131302a}
            return $code
        }
    }
    ck {$addr % 4 == 0 && (($addr >= 0xa60aed4c && $addr < 0xa60aedbc) || ($addr >= 0xa60aede0 && $addr < 0xa60aee64))}
    lappend ::words $addr
    if {$::fault eq "cursor"} {error "TAR restore failed"}
    if {$::fault eq "parked"} {return 0x3131302a}
    if {$::fault eq "unstable" && [llength $::words]==122} {return 0x12345678}
    return 0x44332211
}
set cases {none pre bad_ap sleep missing 0xa603cd18 0xa603c54c 0xa60aabdc 0xa60aeec0 cursor parked powerloss unstable tail restore post}
foreach fault $cases {
    foreach n {status checked entered released} {set ::$n 0}
    set words {}
    unset -nocomplain ::phy_rom_ap0_used
    set failed [catch {phy_rom_ap0_once} result]
    ck {$failed == ($fault ne "none")}
    ck {$entered == $released}
    ck {$status == ($fault eq "pre" ? 1 : 2)}
    if {[lsearch -exact $cases $fault] in {1 2 3 4 5 6 7 8}} {ck {[llength $words] == 0}}
    if {$fault eq "powerloss"} {ck {[llength $words] == 61}}
    if {!$failed} {
        ck {[llength $words]==122 && $checked==3}
        set reads [dict get $result reads]
        ck {[llength $reads] == 2 && [lindex $reads 0] eq [lindex $reads 1]}
        foreach row $reads {
            ck {[llength $row] == 4}
            ck {[dict get $row 0xaed4e] eq "3344[string repeat 11223344 26]1122"}
            ck {[dict get $row 0xaede0] eq [string repeat 11223344 33]}
        }
    }
    set previous $words
    ck {[catch {phy_rom_ap0_once} msg] && $msg eq "fresh unused DAP session required" && $words eq $previous}
}
unset ::phy_rom_ap0_used
set ::hi3372_session 1
ck {[catch {phy_rom_ap0_once} msg] && $msg eq "fresh unused DAP session required"}
puts "OK: [llength $cases] synthetic paths, duplicate-call and pre-existing session rejection; no device"
