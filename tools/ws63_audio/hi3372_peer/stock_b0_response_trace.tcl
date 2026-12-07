# Bounded execution witnesses in the pinned bmic T. The existing owner restores
# the AP2 trigger, scratch state and running state before returning.
proc b0_wait {pc budget stage} {
    offset_trigger $pc
    offset_resume 1
    echo "B0_T_TRACE armed=$stage"
    if {[catch {offset_require_pc $pc $budget} detail]} {
        if {$detail ne "AP2 hart state timeout, expected 0x200"} {error $detail}
        echo "B0_T_TRACE timed_out=$stage"
        return 0
    }
    return 1
}

proc b0_pointer {address length} {
    if {$address < 0x10000 || $address > 0x20000 - $length} {
        error "B0 T bounded buffer is outside Bluetooth SRAM"
    }
}

proc b0_t_trace {} {
    if {![b0_wait 0x58f68 10000 entry]} {return}
    set halted [clock milliseconds]
    set msg [offset_gpr 10]
    b0_pointer $msg 84
    set parent [offset_memory [expr {$msg + 12}] 2]
    set packet [expr {$msg + 24}]
    set header [offset_memory $packet 6]
    if {![string match b0003800* $header]} {error "unexpected B0 envelope at native dispatch"}
    set raw [offset_read_bytes $packet 60]
    echo [format "B0_T_ENTRY pc=0x58f68 object=0x%08x parent_le=%s pdu=%s halt_ms=%u" \
        $msg $parent $raw [expr {[clock milliseconds] - $halted}]]

    if {![b0_wait 0x58ff6 700 cache]} {return}
    set halted [clock milliseconds]
    if {[offset_gpr 19] != $packet || [offset_gpr 9] != [b0_parent_word $parent]} {
        error "B0 T cache stop has a different parent or packet pointer"
    }
    set env [offset_gpr 18]
    if {$env & 3} {error "unaligned B0 T environment"}
    b0_pointer $env 188
    set cache_le [offset_memory [expr {$env + 184}] 4]
    set cache [b0_parent_word $cache_le]
    b0_pointer $cache 60
    if {$cache & 3} {error "unaligned B0 T cache"}
    set cached [offset_read_bytes $cache 60]
    echo [format "B0_T_CACHE pc=0x58ff6 env=0x%08x buffer=0x%08x pdu=%s halt_ms=%u" \
        $env $cache $cached [expr {[clock milliseconds] - $halted}]]

    if {![b0_wait 0x58d54 700 followup]} {return}
    set halted [clock milliseconds]
    set dst [offset_gpr 10]
    set kind [offset_gpr 11]
    set body [offset_gpr 12]
    set body_length [offset_gpr 14]
    if {$dst != (0x7e0000 | [b0_parent_word $parent]) || $kind != 0x30061 ||
        $body_length < 10 || $body_length > 52} {
        error "unexpected stock B0 follow-up identity"
    }
    b0_pointer $body $body_length
    set fields [offset_memory $body 10]
    echo [format "B0_T_FOLLOWUP pc=0x58d54 destination=0x%08x event=0x%08x body_length=%u body_prefix=%s halt_ms=%u" \
        $dst $kind $body_length $fields [expr {[clock milliseconds] - $halted}]]
}

proc b0_parent_word {hex} {
    set value 0
    for {set i 0} {$i < [string length $hex]} {incr i 2} {
        scan [string range $hex $i [expr {$i+1}]] %x octet
        set value [expr {$value | ($octet << (4*$i))}]
    }
    return $value
}

proc stock_b0_t_boot_trace {} {
    set result [hi3372_chip_reset run]
    if {![dict get $result request_sent]} {error "PMU reset not sent"}
    echo "B0_T_TRACE reset=confirmed"
    adapter speed 1000
    set rc [catch {offset_with_trigger {b0_t_trace}} detail]
    adapter speed 100
    set after [hi3372_mcpu_status]
    echo "B0_T_TRACE mcpu_after=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "MCPU not running after B0 trace"}
    if {$rc} {error $detail}
}
