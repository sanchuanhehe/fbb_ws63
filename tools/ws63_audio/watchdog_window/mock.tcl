# Jim Tcl fake target. It never sources any actual adapter or target file.
set mode [lindex $argv 1]
set file [open [lindex $argv 0] r]
set program [read $file]
close $file
set now 1000
set visits 0
set pulses 0
set fired -1
set began 0
set terminated 0
set live [expr {$mode eq "pipe"}]
rename source source_disabled
proc source {file} {
    if {$file ne "jlink.cfg" && $file ne "ws63.cfg"} {error "unapproved mock source"}
}
proc find {file} {return $file}
proc noinit {} {}
proc adapter {args} {}
proc gdb_port {x} {}
proc tcl_port {x} {}
proc telnet_port {x} {}
proc init {} {incr ::began}
proc poll {args} {if {![llength $args]} {incr ::pulses}}
proc WS63.cpu {what} {
    if {$::mode eq "halted"} {return halted}
    return running
}
proc targets {t} {}
proc shutdown {} {set ::terminated 1}
rename clock real_clock
proc clock {arg} {
    if {$::live} {return [real_clock milliseconds]}
    return $::now
}
proc sleep {ms} {
    if {$::live} {after $ms}
    incr ::now $ms
}
proc echo {line} {
    puts $line
    flush stdout
    if {!$::live && [string match "WRH_ASK *" $line]} {
        set id [lindex [split [string range $line 8 end] |] 0]
        if {($::mode eq "dead" && $id eq "2") || ($::mode eq "noinit" && $id eq "init")} {return}
        set fh [open [file join $::gate_dir "grant.$id"] w]
        close $fh
    }
}
proc read_memory {address bits n} {
    incr ::visits
    incr ::now
    set key $::gate_phase
    set result {}
    set x 0
    set tick [expr {120000 + 8192*$key}]
    if {$address == 0x4000501c} {
        set x $tick
        if {$::mode eq "rtc" && $key == 2} {set x 200;set ::fired $::visits}
    } elseif {$address == 0x40006004} {set x 600000255
    } elseif {$address == 0x40006010} {set x 189
    } elseif {$address == 0x40006018} {
        if {$key==2 && ($::mode eq "wdt" || $::live)} {
            set ::fired $::visits
            return {0x00000001 0x00000001}
        }
        if {$key==0 && $::mode eq "partial"} {
            set ::fired $::visits
            return {0x00000000 0x00000001}
        }
    } elseif {$address == 0x400000a0} {
        set x 24
        if {$key==2 && $::mode eq "history"} {set x 25;set ::fired $::visits}
    } elseif {$address == 0xa40578} {
        if {$::mode eq "fault"} {set ::fired $::visits;error "simulated bad transport"}
        if {$n==9} {return [list 0x2 0x1 0x1 0x0 0x1 0x1 0x0 0x0 [format 0x%x $tick]]}
        set x 2
    } elseif {$address == 0xa329b0 && $key==1 && $::mode eq "race"} {
        set x 1
    }
    if {$::mode eq "revoke" && $::visits==7} {
        set ::fired $::visits
        close [open [file join $::gate_dir STOP] w]
    }
    if {$::mode eq "bus" && $::visits==3} {
        set ::fired $::visits
        error "simulated bus drop"
    }
    if {$::mode eq "nmi" && $address == 0xa2ac18} {
        set ::fired $::visits
        return {0x0 0x0 0x0 0x0 0x0 0x0 0x0 0x0 0x0 0x1}
    }
    if {$::mode eq "short" && $::visits==4} {set ::fired $::visits;return {0x0}}
    for {set k 0} {$k<$n} {incr k} {lappend result [format 0x%08x $x]}
    return $result
}
eval $program
puts "MOCK_COUNTS $visits|$fired|$pulses|$began|$terminated"
