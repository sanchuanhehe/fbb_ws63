# No init, session setup, top-level read, PMU, halt or fallback.
# Caller gates board/probe, owners, retirement, code-info and durable one-shot.
# Source only after pinning the reviewed target/hi3372.cfg; use a fresh session.
proc phy_rom_ap0_identity {} {
    if {[hi3372_reg apreg 2 0xfc] != 0x74770001} {error "unexpected BT AP"}
    # Same running-state predicate as live_map, also reject absent/unavailable.
    if {([hi3372_read_word 2 0x44] & 0xfa8f) != 0x882} {error "BT hart not running"}
    # RAM image witnesses from live_map followed by independent BROM witnesses
    # from sealed FangGe AP2 ENVELOPE and RXLENGTH, two independent sessions.
    foreach {addr expected} {
        0xa603cd18 0x0c451503
        0xa603c54c 0xd80395be
        0xa60aabdc 0x842a99c0
        0xa60aeec0 0x26036605
    } {
        if {[hi3372_read_word 0 $addr] != $expected} {error "BT code witness mismatch at $addr"}
    }
}

proc phy_rom_ap0_once {} {
    if {[info exists ::hi3372_session] || [info exists ::phy_rom_ap0_used]} {
        error "fresh unused DAP session required"
    }
    set ::phy_rom_ap0_used 1
    set before [hi3372_mcpu_status]
    if {![dict get $before authenticated] || ![dict get $before allrunning] ||
        [dict get $before allhalted]} {error "MCPU not running before observation"}
    set result {}
    set failed [catch {
        hi3372_with_dap_clock {
            phy_rom_ap0_identity
            foreach pass {1 2} {
                set rows {}
                # Only two fixed symbol spans. Drop neighbouring public
                # instruction halfwords before keeping a byte or logging a row.
                foreach {base end} {0xaed4e 0xaedba 0xaede0 0xaee64} {
                    set bytes ""
                    for {set pc [expr {$base & ~3}]} {$pc < $end} {incr pc 4} {
                        set word [hi3372_read_word 0 [expr {0xa6000000 + $pc}]]
                        if {$word == 0 || $word == 0xffffffff || $word == 0x3131302a} {
                            error "untrusted BT instruction read"
                        }
                        for {set k 0} {$k < 4} {incr k} {
                            if {$pc+$k >= $base && $pc+$k < $end} {
                                append bytes [format %02x [expr {($word >> (8*$k)) & 255}]]
                            }
                        }
                    }
                    if {[string length $bytes] != 2*($end-$base)} {error "short code window"}
                    lappend rows $base $bytes
                }
                phy_rom_ap0_identity
                if {$pass == 2 && $rows ne [lindex $result 0]} {error "unstable BT code window"}
                lappend result $rows
            }
        }
    } reason]
    set after [hi3372_mcpu_status]
    if {![dict get $after authenticated] || ![dict get $after allrunning] ||
        [dict get $after allhalted]} {error "MCPU not running after observation"}
    if {$failed} {error $reason}
    return [list before $before reads $result after $after]
}
