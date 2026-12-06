# Read the first stock schedule from an identified phase-control boot.
proc offset_le_word {hex} {
    if {![regexp {^[0-9a-f]{8}$} $hex]} {error "expected one little-endian word"}
    scan $hex %2x%2x%2x%2x b0 b1 b2 b3
    expr {$b0 | ($b1 << 8) | ($b2 << 16) | ($b3 << 24)}
}

proc offset_b2_parent {group} {
    # This is immediately after the ACB environment lookup and its +52 load
    # in the B2 phase calculation, before it subtracts the parent phase.
    offset_trigger 0x54e44
    offset_resume 1
    offset_require_pc 0x54e44 2000
    set env [offset_gpr 10]
    set record [offset_gpr 12]
    set parent [offset_gpr 21]
    set member [offset_gpr 9]
    if {[offset_gpr 1] != 0x54e3a || [offset_gpr 8] != $group ||
        ($env & 3) || $env < 0x10000 || $env > 0x20000 - 56 ||
        ($member & 3) || $member < 0x10000 || $member > 0x20000 - 1280 ||
        $parent > 0xffff || ($record && (($record & 3) || $record < 0x10000 || $record > 0x20000 - 52))} {
        error "unexpected native B2 parent context"
    }
    set member_word [offset_memory [expr {$member+1276}] 4]
    set env_word [offset_memory [expr {$env+52}] 4]
    if {([offset_le_word $member_word] & 0xffff) != $parent || [offset_le_word $env_word] != $record} {
        error "native B2 parent readback differs"
    }
    set link_phase "-"
    if {$record} {set link_phase [offset_memory [expr {$record+20}] 2]}
    echo [format "B2_PARENT env=0x%08x record=0x%08x member_parent=%u group=0x%08x group_phase=%u link_phase=%s" \
        $env $record $parent $group [offset_gpr 14] $link_phase]
}

proc offset_b2_schedule {with_parent} {
    offset_trigger 0x530f2
    offset_resume 1
    offset_require_pc 0x530f2 10000
    set request [offset_gpr 2]
    set group [offset_gpr 8]
    if {$request != [offset_gpr 10] || $request < 0x10000 + 176 || $request > 0x20000 - 36 ||
        ($request & 3) || $group < 0x10000 || $group > 0x20000 - 72 || ($group & 3)} {
        error "invalid stock B2 request context"
    }
    set before [offset_memory $request 36]
    set group_word [offset_memory [expr {$group+36}] 4]
    set config [offset_memory 0x100b0 4]
    echo [format "B2_SCHEDULE begin request=0x%08x group=%s config=%s raw=%s group_address=0x%08x" \
        $request $group_word $config $before $group]
    # At 0x46992 the real list_head() has returned, including an empty list.
    # 0x46b46 copies the request below the 32-byte wrapper and its own 80-byte frame.
    set temp [expr {$request-32-80}]
    offset_trigger 0x46992
    offset_resume 1
    offset_require_pc 0x46992 300
    if {[offset_gpr 21] != $temp} {error "unexpected scheduler request copy"}
    set head [offset_gpr 10]
    echo [format "B2_SCHEDULE list request=0x%08x head=0x%08x" $temp $head]
    offset_trigger 0x46a3e
    offset_resume 1
    offset_require_pc 0x46a3e 300
    set phase [offset_gpr 20]
    set limit [offset_gpr 23]
    if {[offset_gpr 21] != $temp || [offset_gpr 8] != 0 || $phase >= $limit} {
        error "unexpected primary scheduler result"
    }
    set searched [offset_memory $temp 36]
    set seen {}
    set node $head
    while {$node != 0 && [llength $seen] < 4} {
        set node [expr {$node+0}]
        if {$node < 0x10000 || $node > 0x20000 - 52 || ($node & 3) || [lsearch -exact $seen $node] >= 0} {
            error "invalid or cyclic scheduler record"
        }
        lappend seen $node
        set raw [offset_memory $node 52]
        echo [format "B2_SCHEDULE entry address=0x%08x raw=%s" $node $raw]
        set node [offset_le_word [string range $raw 0 7]]
    }
    echo [format "B2_SCHEDULE output request=0x%08x phase=%u limit=%u remaining=0x%08x raw=%s" \
        $temp $phase $limit $node $searched]
    if {$with_parent} {offset_b2_parent $group}
}

proc stock_b2_schedule_boot_trace {with_parent} {
    set result [hi3372_chip_reset run]
    if {![dict get $result request_sent]} {error "PMU reset not sent"}
    echo "B2_SCHEDULE reset=confirmed"
    # The stock request retires after a 2 s timer before the control starts
    # discovery. Defer only visibility, leaving application timing intact.
    sleep 3100
    adapter speed 1000
    set rc [catch {offset_with_trigger {offset_b2_schedule $with_parent}} detail]
    adapter speed 100
    set after [hi3372_mcpu_status]
    echo "B2_SCHEDULE mcpu_after=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "MCPU not running after schedule trace"}
    if {$rc} {error $detail}
}
