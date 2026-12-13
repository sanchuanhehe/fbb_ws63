# Template consumed by watch.py. No observer command or endpoint is present.
# The only request channel is the existing observer log. Tickets are one-shot.
set gate_stop ""
set gate_phase init
set gate_born [clock milliseconds]
set gate_rtc -1
set gate_history -1
proc wrh_stop {why} {
    if {$::gate_stop eq ""} {set ::gate_stop $why}
    error $::gate_stop
}
proc wrh_alive {} {
    if {$::gate_stop ne ""} {error $::gate_stop}
    if {[file exists [file join $::gate_dir STOP]]} {wrh_stop revoked}
    set elapsed [expr {[clock milliseconds] - $::gate_born}]
    if {$elapsed < 0 || $elapsed > 33000} {wrh_stop window}
}
proc wrh_allow {name delay} {
    wrh_alive
    set ::gate_phase $name
    set token [file join $::gate_dir "grant.$name"]
    if {[file exists $token]} {wrh_stop stale_grant}
    set start [clock milliseconds]
    echo "WRH_ASK $name|$start"
    if {$delay} {
        # Existing inter-sample sleep, also the last sleep before CODE_END.
        sleep $delay
    } else {
        for {set n 0} {$n < 50 && ![file exists $token]} {incr n} {
            wrh_alive
            sleep 5
        }
    }
    wrh_alive
    set now [clock milliseconds]
    if {![file exists $token] || $now < $start || $now-$start > 330} {wrh_stop no_grant}
    set ::gate_token $token
    set ::gate_at $now
}
proc wrh_before {} {
    wrh_alive
    set age [expr {[clock milliseconds]-$::gate_at}]
    if {$age < 0 || $age > 200 || ![file exists $::gate_token]} {wrh_stop expired}
}
proc wrh_read {field addr count} {
    wrh_before
    if {[catch {read_memory $addr 32 $count} value]} {
        echo "WRH_READ_ERROR $::gate_phase|$field|$value"
        wrh_stop transport
    }
    if {[llength $value] != $count} {wrh_stop short_read}
    foreach x $value {
        if {[string length $x] < 3 || [string length $x] > 10 || [string range $x 0 1] ne "0x" ||
            [catch {expr {$x & 0xffffffff}} ignored]} {wrh_stop invalid_word}
    }
    if {$field eq "before" || $field eq "after" || $field eq "irq_end"} {
        set rtc [lindex $value 0]
        if {($::gate_rtc < 0 && ($rtc < 32768 || $rtc > 262144)) ||
            ($::gate_rtc >= 0 && ($rtc < $::gate_rtc || $rtc-$::gate_rtc > 32768))} {
            echo "WRH_RTC_STOP $::gate_phase|$field|$::gate_rtc|$rtc"
            wrh_stop rtc
        }
        set ::gate_rtc $rtc
    }
    if {$field eq "raw_masked" && ([lindex $value 0] != 0 || [lindex $value 1] != 0)} {
        echo "WRH_FIRST_NONZERO $::gate_phase|[clock milliseconds]|$::before|$::load|$::control|$value"
        wrh_stop first_nonzero
    }
    if {$field eq "history"} {
        set hist [lindex $value 0]
        if {($hist & 1) || ($::gate_history >= 0 && $::gate_history != $hist)} {
            echo "WRH_HISTORY_STOP $::gate_phase|$::gate_history|$hist"
            wrh_stop history
        }
        set ::gate_history $hist
    }
    if {$field eq "evidence" && [lindex $value 9] != 0} {wrh_stop nmi}
    return $value
}
# Only genuine recorder-contention cases can remain ordinary auxiliary gaps.
# A bus failure, CPU state, missing token or other failure is sticky.
proc wrh_gap {reason} {
    if {$::gate_stop ne ""} {error $::gate_stop}
    if {[lsearch -exact {{IRQ totals changed} {MAP_RX write in progress} {MAP_RX sequence changed} {ACB_BATCH write in progress} {ACB_BATCH sequence changed} {Host timer counters changed}} $reason] < 0} {
        wrh_stop invalid_sample
    }
}
