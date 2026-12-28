# Ordinary tclsh only. Load pure proc definitions (never source target config).
source [file join [file dirname [info script]] phy_time.tcl]
set f [open ../hs-openocd-hi3372/opensource/openocd/tcl/target/hi3372.cfg r]
set cfg [read $f]
close $f
foreach name {hi3372_reg hi3372_read_word hi3372_with_dap_clock hi3372_cpu_status hi3372_mcpu_status} {
    set p [string first "proc $name " $cfg]
    if {$p<0} {error "missing procedure"}
    set body {}
    foreach line [split [string range $cfg $p end] "\n"] {
        append body $line "\n"
        if {[info complete $body]} break
    }
    if {[lindex $body 1] ne $name || [llength $body]!=4} {error "procedure parse"}
    proc $name [lindex $body 2] [lindex $body 3]
}
proc capture {cmd} {uplevel 1 $cmd}
proc hi3372.dap {port args} {
    # The only writes ever accepted are instrument DP_DAP_CLKEN bit 0 and TAR.
    global clk tar fail body_count
    if {$port eq "dpreg"} {
        lassign $args reg val
        if {$reg==0 && $val eq ""} {return 0x20000477}
        if {$reg!=0xe4} {error "unexpected DP register"}
        if {$val ne ""} {
            if {(($clk ^ $val) & ~1)!=0} {error "unexpected clock write"}
            set clk $val
        }
        return [format 0x%08x $clk]
    }
    lassign $args ap reg val
    if {$port ne "apreg" || $ap ni {0 1 2} || ($clk & 1)==0} {error "bad AP transaction"}
    if {$val ne ""} {
        if {$reg != 4} {error "forbidden AP write"}
        set tar($ap) $val
        return
    }
    if {$reg==0xfc} {return 0x74770001}
    if {$reg==0} {return 0x00000002}
    if {$reg==4} {return [format 0x%08x $tar($ap)]}
    if {$reg!=12} {error "unexpected AP register"}
    set ptr $tar($ap)
    if {$ap!=0} {
        if {$ptr!=0x44} {error "forbidden DM read"}
        if {$ap==2 && $fail eq "unavailable"} {return 0x00000000}
        return 0x000c0c82
    }
    foreach {a v} {0x52000048 0x00000007 0xa603cd18 0x0c451503 0xa603c54c 0xd80395be
                   0xa60aabdc 0x842a99c0 0xa60aeec0 0x26036605} {
        if {$ptr==$a} {return $v}
    }
    if {!(($ptr>=0xa60aed4c && $ptr<0xa60aedbc) || ($ptr>=0xa60aede0 && $ptr<0xa60aee64))} {
        error "forbidden target read"
    }
    incr body_count
    if {$fail eq "io" && $body_count==19} {error "simulated read error"}
    return 0x44332211
}
foreach initial {0xa 0xb} {
    foreach fail {none unavailable io} {
        unset -nocomplain ::phy_rom_ap0_used
        set clk $initial
        set tar(0) 0x20
        set tar(1) 0x21
        set tar(2) 0x22
        set body_count 0
        set code [catch {phy_rom_ap0_once} value]
        if {$code!=($fail ne "none") || $body_count!=[dict get {none 122 unavailable 0 io 19} $fail]} {
            error "unexpected result or access count: $code $body_count"
        }
        if {$clk!=$initial || $tar(0)!=0x20 || $tar(1)!=0x21 || $tar(2)!=0x22} {error "clock/TAR leak"}
    }
}
puts "OK: 6 mocked DAP cases, actual pinned status/read_word/with_dap_clock procedures; no device"
