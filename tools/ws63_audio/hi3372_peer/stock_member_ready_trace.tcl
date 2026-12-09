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

proc stock_label_gate {} {
    # Reached only after the pinned validator checked group origin and
    # count, the selected member's update flag and its actual 0x152 state.
    if {![b0_wait 0x51cba 10000 label_identity]} {return}
    set halted [clock milliseconds]
    set request [offset_gpr 9]
    set member [offset_gpr 19]
    b0_pointer $request 6
    b0_pointer $member 1280
    set body [offset_memory $request 6]
    set state [offset_memory [expr {$member + 18}] 2]
    set ids [offset_memory [expr {$member + 1276}] 4]
    echo [format "LABEL_GATE pc=0x51cba raw_request=%s state=%s member_ids=%s halt_ms=%u" \
        $body $state $ids [expr {[clock milliseconds] - $halted}]]
}

proc stock_label_status {parent_window {validator_probe 0}} {
    set primary [lindex {0x51f86 0x51cac 0x51c86} $validator_probe]
    offset_trigger $primary
    offset_resume 1
    if {$parent_window} {
        set armed [clock milliseconds]
        echo [format "LABEL_STATUS armed=0x%x host_unix_ms=%s" $primary $armed]
        set retire [file join [file dirname $::env(READOUT)] observe label-status-parent-retired.json]
        while {1} {
            set state [offset_ap2_read 0x44]
            if {($state & 0x8f) != 0x82} {error "AP2 DMSTATUS inaccessible: $state"}
            if {$state & 0x200} {break}
            set now [clock milliseconds]
            if {[file exists $retire] || $now >= $armed+12000} {
                echo "LABEL_STATUS ended host_unix_ms=$now retire=[file exists $retire]"
                return
            }
            sleep 2
        }
    } else {
        echo "LABEL_STATUS armed=0x51f86"
        if {[catch {offset_wait_hart 0x200 4200} detail]} {
            if {$detail ne "AP2 hart state timeout, expected 0x200"} {error $detail}
            echo "LABEL_STATUS timed_out=1"
            return
        }
    }
    set halted [clock milliseconds]
    set pc [offset_csr 0x7b1]
    if {$validator_probe==2 && $pc==0x51c86} {
        set compare [offset_gpr 10]
        set request [offset_gpr 8]
        b0_pointer $request 6
        set body [offset_memory $request 6]
        set groups [offset_memory 0x12004 8]
        foreach {start end} {0 7 8 15} {
            set group [b0_parent_word [string range $groups $start $end]]
            if {$group==0} {continue}
            b0_pointer $group 41
            set entry [offset_memory [expr {$group+36}] 5]
            if {[string range $entry 0 1] ne [string range $body 0 1]} {continue}
            echo [format "LABEL_ORIGIN pc=0x51c86 raw_request=%s entry=%s compare=%u read_ms=%u" \
                $body $entry $compare [expr {[clock milliseconds]-$halted}]]
            return
        }
        error "selected label group missing from stock table"
    }
    if {$validator_probe==1 && $pc == 0x51cac} {
        set request [offset_gpr 9]
        set member [offset_gpr 19]
        b0_pointer $request 6
        b0_pointer $member 1284
        set body [offset_memory $request 6]
        set state [offset_memory [expr {$member+18}] 2]
        set parent [offset_memory [expr {$member+1276}] 4]
        set flag [offset_memory [expr {$member+1282}] 1]
        echo [format "LABEL_VALIDATOR pc=0x51cac raw_request=%s state=%s parent_member=%s updated=%s read_ms=%u" \
            $body $state $parent $flag [expr {[clock milliseconds]-$halted}]]
        if {$state ne "5201" || $flag ne "00"} {return}
        offset_trigger 0x51cc2
        offset_resume 1
        offset_wait_hart 0x200 500
        set pc [offset_csr 0x7b1]
        if {$pc == 0x51cc2} {
            echo [format "LABEL_VALIDATOR pc=0x51cc2 second_lookup=%u" [offset_gpr 10]]
            return
        }
    }
    if {$pc != 0x51f86 && $pc != 0x52066} {
        error "unexpected label status stop: $pc"
    }
    set msg [offset_gpr 10]
    set status [offset_gpr 11]
    b0_pointer $msg 30
    set body [offset_memory [expr {$msg + 24}] 6]
    echo [format "LABEL_STATUS pc=0x%x status=%u raw_request=%s read_ms=%u" \
        $pc $status $body [expr {[clock milliseconds] - $halted}]]
}

proc stock_label_gate_boot_trace {{status_probe 0}} {
    set result [hi3372_chip_reset run]
    if {![dict get $result request_sent]} {error "PMU reset not sent"}
    adapter speed 1000
    if {$status_probe>=3} {
        set rc [catch {offset_with_trigger {stock_label_status 1 [expr {$status_probe-2}]} 0x51f86} detail]
    } elseif {$status_probe} {
        set rc [catch {offset_with_trigger {stock_label_status [expr {$status_probe==2}]} 0x52066} detail]
    } else {
        set rc [catch {offset_with_trigger {stock_label_gate}} detail]
    }
    adapter speed 100
    set after [hi3372_mcpu_status]
    echo "LABEL_GATE_TRACE mcpu_after=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "MCPU not running after label gate trace"}
    if {$rc} {error $detail}
}
