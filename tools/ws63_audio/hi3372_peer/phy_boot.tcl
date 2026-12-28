# No live media. One isolated PMU boot to read the stock PHY timing helpers.
source [file join [file dirname [info script]] stock_acb_offset_trace.tcl]
init
set prior [hi3372_mcpu_status]
echo "PHY_BEFORE=$prior"
if {![dict get $prior authenticated] || ![dict get $prior allrunning]} {error "MCPU not running"}
set boot [hi3372_chip_reset run]
if {![dict get $boot request_sent]} {error "PMU reset not sent"}
echo "PHY_RESET=confirmed"
sleep 1000
adapter speed 1000
set failed [catch {
    offset_with_hart {
        set began [clock milliseconds]
        foreach {base expected} {0xaabdc c0992a84 0xaeec0 05660326} {
            if {[offset_read_bytes $base 4] ne $expected} {error "BROM instruction witness"}
        }
        foreach {base n} {0xaed4e 108 0xaede0 132} {
            set code [offset_read_bytes $base $n]
            if {[string length $code] != 2*$n} {error "short timing routine"}
            echo "PHY_CODE=$base,$code"
        }
        echo "PHY_ELAPSED_MS=[expr {[clock milliseconds]-$began}]"
    } "" 0
} reason]
adapter speed 100
set after [hi3372_mcpu_status]
echo "PHY_AFTER=$after"
if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "MCPU did not resume"}
if {$failed} {error $reason}
echo "PHY_CODE_OK"
shutdown
