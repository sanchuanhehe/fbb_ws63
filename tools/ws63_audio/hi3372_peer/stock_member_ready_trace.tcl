# Pinned bmic responder. 0x54d66 calls the stock state setter with 0x152.
# Stop after the call, read the committed state, and leave the member intact.
proc stock_member_ready {} {
    if {![b0_wait 0x54d68 10000 member_ready]} {return}
    set halted [clock milliseconds]
    set member [offset_gpr 9]
    b0_pointer $member 1284
    if {$member & 3} {error "unaligned native member"}
    set state [offset_memory [expr {$member + 18}] 2]
    set identity [offset_memory [expr {$member + 1268}] 16]
    set group_slot [b0_parent_word [string range $identity 8 9]]
    set group [b0_parent_word [offset_memory [expr {0x12004 + 4 * $group_slot}] 4]]
    b0_pointer $group 41
    if {$group & 3} {error "unaligned native group"}
    set group_id [offset_memory [expr {$group + 36}] 5]
    set label [offset_memory [expr {$member + 52}] 1]
    set valid [offset_memory [expr {$member + 124}] 1]
    echo [format "MEMBER_READY pc=0x54d68 state=%s identity=%s group=%s slot_label=%s slot_flags=%s halt_ms=%u" \
        $state $identity $group_id $label $valid [expr {[clock milliseconds] - $halted}]]
}

proc stock_member_ready_boot_trace {} {
    set result [hi3372_chip_reset run]
    if {![dict get $result request_sent]} {error "PMU reset not sent"}
    adapter speed 1000
    set rc [catch {offset_with_trigger {stock_member_ready}} detail]
    adapter speed 100
    set after [hi3372_mcpu_status]
    echo "MEMBER_READY_TRACE mcpu_after=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "MCPU not running after member trace"}
    if {$rc} {error $detail}
}
