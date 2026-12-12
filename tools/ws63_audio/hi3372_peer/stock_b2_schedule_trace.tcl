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

proc offset_b2_peer_phase {} {
    offset_trigger 0x5312a
    offset_resume 1
    offset_require_pc 0x5312a 10000
    set entry [offset_gpr 10]
    set group [offset_gpr 19]
    set link [offset_gpr 1]
    if {$link != 0x5312a || ($group & 3) || $group < 0x10000 || $group > 0x20000 - 72 ||
        ($entry && ($entry < 0xffac || $entry >= 0x100ac || ($entry-0xffac)%32))} {
        error [format "unexpected B2 peer lookup context link=0x%08x group=0x%08x entry=0x%08x" $link $group $entry]
    }
    if {[offset_memory [expr {$group+46}] 2] ne "ff00"} {error "B2 group phase was already assigned"}
    set group_word [offset_memory [expr {$group+36}] 4]
    set config [offset_memory 0x100b0 4]
    set before "-"
    if {$entry} {set before [offset_memory $entry 20 1]}
    echo [format "B2_PEER lookup entry=0x%08x group=0x%08x id=%s config=%s raw=%s" \
        $entry $group $group_word $config $before]
    if {!$entry} {return}

    offset_trigger 0x53184
    offset_resume 1
    offset_require_pc 0x53184 350
    if {[offset_gpr 8] != $entry || [offset_gpr 19] != $group} {error "peer phase store context differs"}
    set raw [offset_memory $entry 20 1]
    set interval [offset_memory [expr {$group+68}] 2]
    echo [format "B2_PEER store entry=0x%08x group=0x%08x interval=%s added=%u phase=%u raw=%s" \
        $entry $group $interval [offset_gpr 9] [offset_gpr 12] $raw]
    offset_b2_parent $group
}

proc offset_b0_crc_init {} {
    # The stop is the common return of both CRC-width branches, before any
    # scheduler-driven parent CRC copy. Leave the child initializer unmodified.
    offset_trigger 0x3e410
    offset_resume 1
    offset_require_pc 0x3e410 10000
    set halted [clock milliseconds]
    set sed [offset_gpr 8]
    set group [offset_gpr 9]
    set env [offset_gpr 18]
    set dcsr [offset_csr 0x7b0]
    if {(($dcsr >> 6) & 7) != 2 || [offset_gpr 1] != 0x3e3aa ||
        ($sed & 1) || $sed < 0x59810000 || $sed > 0x59820000-226 ||
        ($group & 3) || $group < 0x10000 || $group > 0x20000-116 ||
        ($env & 3) || $env < 0x10000 || $env > 0x20000-480} {
        error "unexpected stock CRC initialization context"
    }
    set child_id [offset_memory [expr {$env+24}] 6]
    set record_id [offset_memory $group 4]
    set group_crc [offset_memory [expr {$group+26}] 6]
    set seed [offset_read_bytes [expr {$sed+10}] 3]
    set select [offset_read_bytes [expr {$sed+134}] 2]
    set high [offset_read_bytes [expr {$sed+203}] 1]
    echo [format "B0_CRC_INIT version=1 pc=0x3e410 sed=0x%08x child=%s group=%s params=%s seed=%s select=%s high=%s halt_read_ms=%u" \
        $sed $child_id $record_id $group_crc $seed $select $high [expr {[clock milliseconds]-$halted}]]
}

proc offset_le_word {hex} {
    set value 0
    for {set i 0} {$i < [string length $hex]} {incr i 2} {
        set octet 0x[string range $hex $i [expr {$i+1}]]
        set value [expr {$value | ($octet << (4*$i))}]
    }
    return $value
}

proc offset_first_iob_event {} {
    # First invocation of the stock child scheduler callback, after child
    # lookup and before it increments the attempt counter at child+196.
    offset_trigger 0x3cd18
    offset_resume 1
    offset_require_pc 0x3cd18 10000
    set halted [clock milliseconds]
    set child [offset_gpr 8]
    set event [offset_gpr 9]
    set dcsr [offset_csr 0x7b0]
    if {(($dcsr >> 6) & 7) != 2 || [offset_gpr 1] != 0x3cd12 ||
        ($child & 3) || $child < 0x10000 || $child > 0x20000-480 ||
        ($event & 3) || $event < 0x10000 || $event > 0x20000-8} {
        error "unexpected stock first-IOB callback context"
    }
    set ids [offset_memory [expr {$child+24}] 6]
    set parent [offset_le_word [string range $ids 4 7]]
    set index [offset_le_word [string range $ids 8 11]]
    set callback_id [offset_memory [expr {$event+4}] 2]
    set count [offset_memory [expr {$child+196}] 2]
    set phase [offset_memory [expr {$child+56}] 4]
    set crc_base_raw [offset_read_bytes 0x92c 4]
    set crc_base [offset_le_word $crc_base_raw]
    # The pinned bmic clears 226 bytes at 0x3e2e0. Its emitted SED address
    # instructions at 0x3e2d2 and 0x3ebda use a 228-byte stride.
    set parent_sed [expr {0x59810000+$crc_base+228*$parent}]
    set child_sed [expr {0x59810000+$crc_base+228*$index}]
    if {$parent < 0 || $index < 0 || $parent == $index ||
        $callback_id ne [string range $ids 8 11] ||
        ($crc_base & 3) || $crc_base < 0 || $parent_sed > 0x59820000-226 ||
        $child_sed > 0x59820000-226} {
        error "first-IOB callback has inconsistent child or SED identities"
    }
    set parent_crc [offset_read_bytes [expr {$parent_sed+10}] 3]
    set child_crc [offset_read_bytes [expr {$child_sed+10}] 3]
    set child_select [offset_read_bytes [expr {$child_sed+134}] 2]
    echo [format "IOB_EVENT_ENTRY version=2 pc=0x3cd18 child=%s callback=%s count=%s phase=%s sed_base=%s parent_sed=0x%08x child_sed=0x%08x parent_crc=%s child_crc=%s child_select=%s halt_read_ms=%u" \
        $ids $callback_id $count $phase $crc_base_raw $parent_sed $child_sed $parent_crc $child_crc \
        $child_select [expr {[clock milliseconds]-$halted}]]
}

proc offset_b4_tx_handoff {} {
    # One hit immediately BEFORE lm_gle_acb_send_llcp_msg. B5 uses the
    # same call site but returns from a different constructor (0x6aa86).
    set retire [file join [file dirname $::env(READOUT)] observe label-status-parent-retired.json]
    if {[file exists $retire]} {
        echo "B4_TX_TRACE skipped=parent_retired"
        return
    }
    offset_trigger 0x6aa92
    offset_resume 1
    set armed [clock milliseconds]
    echo "B4_TX_TRACE armed=0x6aa92"
    # Restore while the radio is still awake when the 309 UART has
    # reported disconnection. Neither no-hit outcome proves non-emission.
    while {1} {
        set state [offset_ap2_read 0x44]
        if {($state & 0x8f) != 0x82} {error "AP2 DMSTATUS inaccessible: $state"}
        if {$state & 0x200} {break}
        set retired [file exists $retire]
        set wait_ms [expr {[clock milliseconds]-$armed}]
        if {$retired || $wait_ms >= 10000} {
            echo "B4_TX_TRACE ended parent_retired=$retired wait_ms=$wait_ms"
            if {!$retired} {echo "B4_TX_TRACE timed_out=1"}
            return
        }
        sleep 2
    }
    set halted [clock milliseconds]
    if {[offset_csr 0x7b1] != 0x6aa92} {error "unexpected AP2 stop during B4 trace"}
    set parent [offset_gpr 9]
    set sender [offset_gpr 10]
    set receiver [offset_gpr 11]
    set packet [offset_gpr 12]
    # s5 = service+8, populated from the Host handle minus 0xa0 at
    # 0x51ea2/0x51fda/0x52008/0x6a9c2. s1 is the separate ACB index.
    set member [offset_gpr 21]
    if {(([offset_csr 0x7b0] >> 6) & 7) != 2 || [offset_gpr 1] != 0x6aa7e ||
        $parent > 0xffff || $member > 0xffff ||
        $sender != (0x7f0000 | $parent) || $receiver != (0x450000 | $parent)} {
        error "unexpected bmic B4 constructor or parent at LLCP handoff"
    }
    # Only the constructor's 10 B are in scope. The length byte is
    # finalized later at 0x34b98. Preserve it exactly as read here.
    set raw [offset_memory $packet 10]
    if {[string range $raw 0 3] ne "b400" ||
        [offset_le_word [string range $raw 12 19]] != [offset_gpr 23]} {
        error "stock B4 opcode or service instant differs at LLCP handoff"
    }
    echo [format "B4_TX_HANDOFF version=1 pc=0x6aa92 parent=%u member=%u sender=0x%08x receiver=0x%08x packet=0x%08x pdu=%s halt_read_ms=%u" \
        $parent $member $sender $receiver $packet $raw [expr {[clock milliseconds]-$halted}]]
}

proc stock_b2_schedule_boot_trace {with_parent {peer_phase 0} {crc_init 0} {first_event 0} {b4_tx 0}} {
    set result [hi3372_chip_reset run]
    if {![dict get $result request_sent]} {error "PMU reset not sent"}
    echo "B2_SCHEDULE reset=confirmed"
    # The stock request retires after a 2 s timer before the control starts
    # discovery. Defer only visibility, leaving application timing intact.
    sleep 3100
    adapter speed 1000
    if {$b4_tx} {
        set rc [catch {offset_with_trigger {offset_b4_tx_handoff}} detail]
    } elseif {$first_event} {
        set rc [catch {offset_with_trigger {offset_first_iob_event}} detail]
    } elseif {$crc_init} {
        set rc [catch {offset_with_trigger {offset_b0_crc_init}} detail]
    } elseif {$peer_phase} {
        set rc [catch {offset_with_trigger {offset_b2_peer_phase}} detail]
    } else {
        set rc [catch {offset_with_trigger {offset_b2_schedule $with_parent}} detail]
    }
    adapter speed 100
    set after [hi3372_mcpu_status]
    echo "B2_SCHEDULE mcpu_after=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "MCPU not running after schedule trace"}
    if {$rc} {error $detail}
}
