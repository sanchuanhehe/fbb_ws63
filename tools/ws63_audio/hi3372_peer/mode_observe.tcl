# Only the two parent-only signatures, fixed object addresses, no dynamic access.
# Running the isolated Tcl preflight in tclsh returns before init.
set mode $::env(MODE_ID)
set stage $::env(PEER_STAGE)
set out $::env(READOUT)
if {$mode eq "1"} {
    set trial hi3372-protection-integrity-20261217
    set signed b0e9f44a782c5c1d503e923a8a9eefe96930fa0cafd97069d2b17ab279f19343
} elseif {$mode eq "0"} {
    set trial hi3372-protection-combined-20261217
    set signed a0589223995baca5ea662ff30645768a8f5a6f85c54abce0e63d2af025de7f56
} else {error "unapproved protection mode"}
if {$stage ni {idle boot retired}} {error "unexpected protection stage"}
set target "mode-$stage"
if {$stage eq "boot"} {set target observed-3372}
if {$::env(MODE_SIGNED) ne $signed || [file tail $out] ne $target ||
    [file tail [file dirname $out]] ne $trial || [file tail [file dirname [file dirname $out]]] ne "ws63-audio" ||
    [info exists ::env(PEER_LIVE_MAP)] || [info exists ::env(PEER_LAYOUT)] ||
    [info exists ::env(PEER_BCPU_STATUS_WINDOW)]} {error "wrong parent-only binding"}
set objects {
    discovery 0x6000e698 2252
    connection 0x60006bcc 96
    native-parent 0x6000790c 44
    parent-protection 0x60006b2c 160
    protection 0x600046cc 48
}
if {[info exists ::env(MODE_PREFLIGHT)]} {
    if {$::env(MODE_PREFLIGHT) ne "1"} {error "invalid preflight"}
    puts "MODE_VALID $stage $mode [llength $objects]"
    return
}
set root [file dirname $out]
if {![file isfile [file join $out operation.json]] || [file exists [file join $out result.json]]} {
    error "missing unique stage lease or completed stage"
}
if {$stage eq "boot"} {
    if {![file isfile [file join $out mode-g-start.json]] ||
        ![file isfile [file join $root mode-idle result.json]] ||
        ![file isfile [file join $root observe announce-request.json]] ||
        ![file isfile [file join $root passive-transition armed.json]] ||
        [file exists [file join $root mode-abort.json]] ||
        [file exists [file join $root passive-transition result.json]]} {error "inactive boot boundary"}
}
proc verify_code_info {name address} {
    set expected [file join $::env(READOUT) "$name-expected-code-info.bin"]
    set live [file join $::env(READOUT) "$name-live-code-info.bin"]
    set source [open $expected rb]
    set reference [read $source]
    close $source
    if {[string length $reference] != 72} {error "invalid $name reference size"}
    dump_image $live $address 72
    set source [open $live rb]
    set actual [read $source]
    close $source
    if {$actual ne $reference} {error "live $name code information differs"}
}
init
set before [hi3372_mcpu_status]
echo "BEFORE=$before"
if {![dict get $before authenticated] || ![dict get $before allrunning]} {error "unexpected prior core state"}
if {$stage eq "boot"} {
    if {[file exists [file join $root mode-abort.json]]} {error "cancelled before PMU"}
    set result [hi3372_chip_reset run]
    echo "PMU=$result"
    if {![dict get $result request_sent]} {error "PMU reset not sent"}
    sleep 1000
    set confirmed 0
    for {set i 0} {$i < 10 && $confirmed < 2} {incr i} {
        if {![catch {hi3372_mcpu_status} status] && [dict get $status authenticated] && [dict get $status allrunning]} {
            incr confirmed
            echo "BOOT_SAMPLE_$i=$status"
        }
        sleep 150
    }
    if {$confirmed != 2} {error "unconfirmed post-reset core state"}
} else {
    set rd [catch {
        hi3372_mcpu_connect
        halt
        hi3372.mcpu arp_waitstate halted 1000
        adapter speed 4000
        verify_code_info acpu 0x7002d100
        verify_code_info bt 0x7020d100
        foreach {name address size} $objects {
            dump_image [file join $out "$name.bin"] $address $size
        }
    } detail]
    set slow [catch {adapter speed 100} speed_error]
    hi3372_debug_release
    set after [hi3372_mcpu_status]
    echo "AFTER=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "return to running failed"}
    if {$slow} {error $speed_error}
    if {$rd} {error $detail}
}
echo "PEER_STAGE_OK=$stage"
shutdown
