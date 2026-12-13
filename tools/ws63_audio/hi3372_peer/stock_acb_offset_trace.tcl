# Execution witness for one FC0B request on the pinned FangGe bmic images.
# AP2 operations use the same cursor and hart restoration as the group trace.
proc offset_ap2_read {address} {return [hi3372_read_word 2 $address]}

proc offset_ap2_write {address data} {
    set cursor [hi3372_reg apreg 2 4]
    set rc [catch {
        hi3372.dap apreg 2 4 $address
        hi3372.dap apreg 2 12 [format 0x%08x $data]
    } detail]
    hi3372.dap apreg 2 4 $cursor
    if {[hi3372_reg apreg 2 4] != $cursor} {error "AP2 cursor restore failed"}
    if {$rc} {error $detail}
}

proc offset_wait_hart {mask budget} {
    set until [expr {[clock milliseconds] + $budget}]
    while {[clock milliseconds] < $until} {
        set state [offset_ap2_read 0x44]
        if {($state & 0x8f) != 0x82} {error "AP2 DMSTATUS inaccessible: $state"}
        if {($state & $mask) == $mask} {return}
        sleep 2
    }
    error "AP2 hart state timeout, expected $mask"
}

proc offset_abstract {command} {
    offset_ap2_write 0x5c $command
    for {set i 0} {$i < 12} {incr i} {
        set status [offset_ap2_read 0x58]
        if {($status & 15) != 1} {error "AP2 abstract register file unavailable: $status"}
        if {$status & 0x1000} {continue}
        if {$status & 0x700} {
            offset_ap2_write 0x58 [expr {$status & 0x700}]
            error "AP2 abstract command rejected: $status"
        }
        return
    }
    error "AP2 abstract command remained busy"
}

proc offset_gpr {register args} {
    if {[llength $args]} {
        offset_ap2_write 0x10 [lindex $args 0]
        offset_abstract [expr {0x00231000 + $register}]
        return
    }
    offset_abstract [expr {0x00221000 + $register}]
    return [offset_ap2_read 0x10]
}

proc offset_csr {register args} {
    set saved [offset_gpr 8]
    set rc [catch {
        if {[llength $args]} {
            offset_gpr 8 [lindex $args 0]
            set instruction [expr {($register << 20) | (8 << 15) | 0x1073}]
        } else {
            set instruction [expr {($register << 20) | (8 << 7) | 0x2073}]
        }
        offset_ap2_write 0x80 $instruction
        offset_ap2_write 0x84 0x00100073
        offset_abstract 0x00240000
        set value [offset_gpr 8]
    } detail]
    offset_gpr 8 $saved
    if {$rc} {error $detail}
    return $value
}

proc offset_memory {address length {peer_cache 0}} {
    # Only fields of an attributed SRAM command or the pinned offset word.
    # The signed peer table starts at 0xffac, just below the normal SRAM window.
    set cache_slot [expr {$peer_cache && $length==20 && $address>=0xffac &&
                          $address<0x100ac && ($address-0xffac)%32==0}]
    set sram_field [expr {!$peer_cache && $length>=1 && $length<=52 &&
                           $address>=0x10000 && $address<=0x20000-$length}]
    if {!$cache_slot && !$sram_field} {
        error "address/length outside bounded BCPU SRAM window: $address/$length"
    }
    return [offset_read_bytes $address $length]
}

# Callers validate ownership, length and memory domain before this transport.
proc offset_read_bytes {address length} {
    set x8 [offset_gpr 8]
    set x9 [offset_gpr 9]
    set rc [catch {
        offset_ap2_write 0x80 0x00042483
        offset_ap2_write 0x84 0x00440413
        offset_ap2_write 0x88 0x00100073
        set bytes [offset_load_words $address $length]
    } detail]
    offset_gpr 9 $x9
    offset_gpr 8 $x8
    if {$rc} {error $detail}
    return $bytes
}

# The caller owns x8/x9 and the load/add/ebreak program for this operation.
proc offset_load_words {address length} {
    set prefix [expr {$address & 3}]
    offset_gpr 8 [expr {$address & ~3}]
    set bytes ""
    for {set i 0} {$i < $prefix + $length} {incr i 4} {
        offset_abstract 0x00240000
        set word [offset_gpr 9]
        foreach shift {0 8 16 24} {append bytes [format %02x [expr {($word >> $shift) & 255}]]}
    }
    set bytes [string range $bytes [expr {2 * $prefix}] [expr {2 * ($prefix + $length) - 1}]]
    return $bytes
}

proc offset_halt {} {
    offset_ap2_write 0x40 0x80000001
    offset_wait_hart 0x200 150
    offset_ap2_write 0x40 1
}

proc offset_resume {expect_stop} {
    offset_ap2_write 0x40 0x40000001
    offset_wait_hart [expr {$expect_stop ? 0x20000 : 0x20800}] 150
    offset_ap2_write 0x40 1
}

proc offset_trigger {pc} {
    offset_csr 0x7a1 0
    offset_csr 0x7a2 $pc
    offset_csr 0x7a1 0x28001044
    set trigger [offset_csr 0x7a1]
    if {($trigger & 0xf800ffff) != 0x28001044 || [offset_csr 0x7a2] != $pc} {
        error "AP2 trigger readback failed at $pc"
    }
}

proc offset_require_pc {expected budget} {
    offset_wait_hart 0x200 $budget
    set pc [offset_csr 0x7b1]
    if {$pc != $expected} {error "unexpected AP2 stop PC: $pc, wanted $expected"}
}

proc offset_with_trigger {body {alternate ""}} {
    uplevel 1 [list offset_with_hart $body $alternate 1]
}

# Read-only snapshots borrow the hart without selecting or programming triggers.
proc offset_with_hart {body alternate triggers} {
    hi3372_with_dap_clock {
        # Wait for an authenticated running hart at the caller's chosen boot phase.
        set deadline [expr {[clock milliseconds] + ($triggers ? 1600 : 35)}]
        set eligible 0
        while {[clock milliseconds] < $deadline} {
            if {![catch {offset_ap2_read 0x44} state] && ($state & 0xa8f) == 0x882} {
                set eligible 1
                break
            }
            sleep 5
        }
        if {!$eligible || [offset_ap2_read 0x40] != 0 ||
            [offset_ap2_read 0x58] != 0x03000001 || [offset_ap2_read 0x60] != 0} {
            error "AP2 unavailable in the selected post-reset window: $state"
        }
        set rc [catch {
            set activation_attempted 1
            offset_ap2_write 0x40 1
            if {[offset_ap2_read 0x40] != 1} {error "AP2 activation not acknowledged"}
            offset_halt
            foreach address {0x10 0x80 0x84 0x88} {set saved($address) [offset_ap2_read $address]}
            if {$triggers} {
                set selection [offset_csr 0x7a0]
                set control [offset_csr 0x7a1]
                if {($control & 0xf0000000) != 0x20000000 || ($control & 7) != 0} {
                    error "selected AP2 hardware trigger is in use"
                }
                set pointer [offset_csr 0x7a2]
                set trigger_owned 1
                if {$alternate ne ""} {
                    set second [expr {$selection == 0 ? 1 : 0}]
                    offset_csr 0x7a0 $second
                    if {[offset_csr 0x7a0] == $second} {
                        set other_control [offset_csr 0x7a1]
                        if {($other_control & 0xf0000007) == 0x20000000} {
                            set other_pointer [offset_csr 0x7a2]
                            set second_owned 1
                            offset_trigger $alternate
                            echo [format "OFFSET_TRACE alternate=0x%x index=%u" $alternate $second]
                        }
                    }
                    offset_csr 0x7a0 $selection
                    if {![info exists second_owned]} {echo "OFFSET_TRACE alternate=unavailable"}
                }
            }
            uplevel 1 $body
        } detail]
        set undo [catch {
            if {[info exists activation_attempted]} {
                # A gated AP2 can read as zero. It does not prove that the trigger is gone.
                set deadline [expr {[clock milliseconds]+800}]
                while {[offset_ap2_read 0x44] == 0 && [clock milliseconds] < $deadline} {sleep 5}
                set state [offset_ap2_read 0x44]
                if {($state & 0x8f) != 0x82} {error "AP2 inaccessible during restoration: $state"}
                if {[info exists trigger_owned]} {
                    if {[offset_ap2_read 0x40] == 0} {offset_ap2_write 0x40 1}
                    if {([offset_ap2_read 0x44] & 0x200) == 0} {offset_halt}
                    if {[info exists second_owned]} {
                        offset_csr 0x7a0 $second
                        offset_csr 0x7a1 0
                        offset_csr 0x7a2 $other_pointer
                        offset_csr 0x7a1 $other_control
                        if {[offset_csr 0x7a1] != $other_control || [offset_csr 0x7a2] != $other_pointer} {
                            error "alternate AP2 trigger restoration failed"
                        }
                    }
                    offset_csr 0x7a0 $selection
                    offset_csr 0x7a1 0
                    offset_csr 0x7a2 $pointer
                    offset_csr 0x7a1 $control
                    if {[offset_csr 0x7a1] != $control || [offset_csr 0x7a2] != $pointer ||
                        [offset_csr 0x7a0] != $selection} {error "AP2 trigger restoration failed"}
                }
                foreach address {0x80 0x84 0x88 0x10} {
                    if {[info exists saved($address)]} {offset_ap2_write $address $saved($address)}
                }
                if {[offset_ap2_read 0x44] & 0x200} {offset_resume 0}
                offset_wait_hart 0x800 150
                offset_ap2_write 0x40 0
            }
            if {[offset_ap2_read 0x40] != 0} {error "AP2 DMCONTROL restoration failed"}
        } reason]
        if {$undo} {error "trace=$detail; cleanup=$reason"}
        echo "OFFSET_TRACE cleanup=running"
        if {$rc} {error $detail}
    }
}

proc offset_after_boot {} {
    offset_with_trigger {
            offset_trigger 0x4d88c
            offset_resume 1
            echo "OFFSET_TRACE armed"
            # SLE enable can still be pending 1.2 s after the trigger is armed.
            offset_require_pc 0x4d88c 7500
            set source [offset_gpr 11]
            set dest [offset_gpr 10]
            set length [offset_gpr 12]
            if {[offset_gpr 1] != 0x4e2d4 || $length != 6 || $dest < 0x10018 || $dest > 0x1fffa} {
                error "FC0B decoder context differs"
            }
            set argument [offset_memory $source $length]
            if {$argument ne "050128000000"} {error "FC0B decoder argument differs: $argument"}
            echo "OFFSET_TRACE decoded_input payload=$argument destination=$dest"
            offset_trigger 0x5c874
            offset_resume 1
            offset_require_pc 0x5c874 250
            # The setter is called from 0x5c8f6 through the selection helper; s1
            # at the setter is the reply allocation, so match the original object at reply instead.
            set value [offset_gpr 13]
            if {[offset_gpr 12] != 0x10000 || $value != 40} {error "FC0B setter arguments differ"}
            echo "OFFSET_TRACE store_input address=0x100b0 value=$value"
            offset_trigger 0x5c908
            offset_resume 1
            offset_require_pc 0x5c908 250
            set request [offset_gpr 9]
            set reply [offset_gpr 12]
            if {$request != $dest - 24 || [offset_gpr 11] != 0x30002} {
                error "FC0B reply context differs"
            }
            set written [offset_memory 0x100b0 4]
            set body [offset_memory $reply 7]
            echo "OFFSET_TRACE reply request=$request buffer=$reply kind=0x30002 value_bytes=$written body=$body"
    }
}

proc stock_acb_offset_boot_trace {} {
    set launch [clock milliseconds]
    set rc [catch {
        set result [hi3372_chip_reset run]
        if {![dict get $result request_sent]} {error "PMU reset not sent"}
        echo "OFFSET_TRACE pmu_reset_elapsed_ms=[expr {[clock milliseconds] - $launch}]"
        adapter speed 1000
        offset_after_boot
    } detail]
    adapter speed 100
    set after [hi3372_mcpu_status]
    echo "OFFSET_TRACE mcpu_after=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "MCPU is not running after offset observation"}
    if {$rc} {error $detail}
}
