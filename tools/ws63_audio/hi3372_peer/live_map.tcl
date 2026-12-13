# One sample on the pinned bmic and HANDOFF image, only after the T control
# boundary. No trigger CSRs or payload, no assumption that a pointer is stable
# across boots. Like the TXPD trace, reads use aligned words and slice the lanes.
proc live_field {via address size} {
    if {$via eq "AP2"} {return [offset_load_words $address $size]}
    if {$address < 0x20000} {set address [expr {0xa6000000 + $address}]}
    set prefix [expr {$address & 3}]
    set bytes ""
    for {set i 0} {$i < $size+$prefix} {incr i 4} {
        set value [hi3372_read_word 0 [expr {($address & ~3)+$i}]]
        foreach shift {0 8 16 24} {append bytes [format %02x [expr {($value >> $shift) & 255}]]}
    }
    return [string range $bytes [expr {2*$prefix}] [expr {2*($prefix+$size)-1}]]
}

proc live_owner {via} {
    # 0x32fec child table, 0x3e45c member/parent, 0x3e9d2 index,
    # 0x3ea28 group backlink, 0x3fec0..0x3ff18 group table and size.
    if {[offset_le_word [live_field $via 0x8a0 1]] <= 2 ||
        [offset_le_word [live_field $via 0x92c 4]] != 0x3778} {
        error "unexpected slot limit or SED base"
    }
    set member [offset_le_word [live_field $via 0xfe74 4]]
    set group [offset_le_word [live_field $via 0x10314 4]]
    if {![offset_txpd_sram $member 480] || ![offset_txpd_sram $group 116] ||
        ($member < $group+116 && $group < $member+480)} {
        error "unavailable or overlapping bmic owners"
    }
    set ids [live_field $via [expr {$member+24}] 6]
    set gid [live_field $via $group 2]
    if {$ids ne "000001000200" || $gid ne "0008" ||
        [offset_le_word [live_field $via [expr {$group+108}] 4]] != $member} {
        error "member, group or reverse reference changed"
    }
    return [list $member $group $ids $gid]
}

proc live_pd_fields {member group} {
    # AP0 only, within the member/slot-2 owner checks. Eleven aligned
    # reads. Never follow a running TXPD, buffer or payload pointer.
    set sed 0x59813940
    set done [live_field AP0 [expr {$member+176}] 2]
    set other [live_field AP0 [expr {$member+182}] 2]
    set schedule [live_field AP0 [expr {$member+124}] 4]
    set clean [live_field AP0 [expr {$member+136}] 4]
    set position [live_field AP0 [expr {$member+48}] 2]
    set intervals [live_field AP0 [expr {$group+36}] 4]
    set low [expr {[offset_le_word [live_field AP0 [expr {$sed+180}] 2]] & 511}]
    set s26 [live_field AP0 [expr {$sed+26}] 2]
    set s100 [live_field AP0 [expr {$sed+100}] 2]
    set sync [live_field AP0 [expr {$sed+6}] 4]
    return " tx_counts=$done$other schedule124=$schedule clean136=$clean member48=$position group36_38=$intervals sed180_low9=$low sed26=$s26 sed100=$s100 sync=$sync"
}

# Read two short event brackets within the existing AP0 owner checks. Reuse
# the end of the longer member read as the first event. The only SED word
# touched here is the control/sync word already read in live_pd_fields.
proc live_rx_bracket {member} {
    set data [live_field AP0 0x59813944 2]
    foreach {offset size} {152 4 160 2 92 4 124 4 136 4 428 2 92 4} {
        append data [live_field AP0 [expr {$member+$offset}] $size]
    }
    return " rx_bracket=$data"
}

# 79ff4ed4 bmic only. The member cursor at +232 is advanced *before*
# the halfword at +234+2*i is stored. Capture a fixed prefix twice
# bracketed by cursor and statistics. Never read the transient 16th
# halfword or chase a running RXPD. The final six words are the separate
# controller-wide OR accumulator (3cf46/3d3d4), not per-frame statuses.
proc live_error_history {member} {
    set data ""
    foreach {offset size} {92 4 148 4 156 8 232 32 232 4 156 8 148 4 92 4} {
        append data [live_field AP0 [expr {$member+$offset}] $size]
    }
    append data [live_field AP0 0x102fc 24]
    append data [live_field AP0 [expr {$member+92}] 4]
    return " rx_history=$data"
}

proc live_sample {via pc {member_rx 0} {tx_pd 0} {bracket 0} {history 0}} {
    if {$history && !$bracket} {error "error history requires bracketed AP0 RX"}
    if {$bracket && !$tx_pd} {error "RX bracket requires TX timing"}
    if {$tx_pd && !$member_rx} {error "TX timing requires member RX"}
    if {$member_rx && $via ne "AP0"} {error "member RX requires AP0"}
    set owner [live_owner $via]
    foreach {member group ids gid} $owner {break}
    # env+92 and the two separate 39-bit bases are observations, not an
    # assertion of event equality. The core can stop between halfword stores.
    set event [offset_le_word [live_field $via [expr {$member+92}] 4]]
    set extra ""
    if {$member_rx} {
        # 0x3bec8 clears the statistics, including last length. Keep both
        # reference and event reads. The member continues to run throughout.
        set ref [live_field AP0 [expr {$member+148}] 4]
        set counters [live_field AP0 [expr {$member+152}] 10]
        set length [live_field AP0 [expr {$member+428}] 2]
        set route [live_field AP0 [expr {$member+422}] 1]
        set h [live_field AP0 0x10c01 1]
        if {$tx_pd} {set extra [live_pd_fields $member $group]}
        set after [live_field AP0 [expr {$member+148}] 4]
        set last [live_field AP0 [expr {$member+92}] 4]
        set extra " ref=$ref counts=$counters length=$length route=$route h=$h ref_end=$after event_end=$last$extra"
    }
    if {$bracket} {append extra [live_rx_bracket $member]}
    if {$history} {append extra [live_error_history $member]}
    foreach {key sed} {parent 0x5981385c child 0x59813940} {
        set words [live_field $via [expr {$sed+28}] 6]
        append words [live_field $via [expr {$sed+118}] 4]
        if {[regexp {^0{18}.0$} $words] ||
            $words eq "2a3031312a3031312a30"} {error "unavailable SED"}
        set $key $words
    }
    set bases [live_field $via 0x59813980 12]
    set tx [expr {[offset_le_word [string range $bases 0 11]] & 0x7fffffffff}]
    set rx [expr {[offset_le_word [string range $bases 12 23]] & 0x7fffffffff}]
    if {$member_rx && $owner ne [live_owner AP0]} {error "member changed during RX read"}
    return [format "LIVE_MAP_SAMPLE via=%s pc=%s env=0x%x group=0x%x ids=%s group_ids=%s parent=%s child=%s event=%s tx=%s rx=%s%s" \
        $via $pc $member $group $ids $gid $parent $child $event $tx $rx $extra]
}

proc live_borrow {} {
    # Called only in offset_with_hart, which restores the program buffer,
    # DATA0, DMCONTROL, hart state and transport clocks even on a rejected sample.
    set pc [format 0x%x [offset_csr 0x7b1]]
    set x8 [offset_gpr 8]
    set x9 [offset_gpr 9]
    set rc [catch {
        offset_ap2_write 0x80 0x00042483
        offset_ap2_write 0x84 0x00440413
        offset_ap2_write 0x88 0x00100073
        live_sample AP2 $pc
    } sample]
    set r9 [catch {offset_gpr 9 $x9}]
    set r8 [catch {offset_gpr 8 $x8}]
    if {$r8 || $r9 || [offset_gpr 8] != $x8 || [offset_gpr 9] != $x9} {
        error "live map scratch restore failed"
    }
    if {$rc} {echo "LIVE_MAP_MISSING reason=$sample"; return ""}
    return $sample
}

proc live_map_probe {retired {ap0_only 0} {member_rx 0} {tx_pd 0} {bracket 0} {history 0}} {
    if {$history && (!$bracket || !$ap0_only)} {error "history requires AP0 RX brackets"}
    if {$bracket && !$tx_pd} {error "RX bracket requires AP0 TX timing"}
    if {$tx_pd && !$member_rx} {error "TX timing requires member RX"}
    if {$member_rx && !$ap0_only} {error "member RX cannot halt"}
    set sample ""
    set mapped 0
    hi3372_with_dap_clock {
        if {[hi3372_reg apreg 2 0xfc] != 0x74770001} {error "unexpected bmic AP"}
        set limit [expr {[clock milliseconds]+35}]
        set status [offset_ap2_read 0x44]
        while {$status == 0 && [clock milliseconds] < $limit} {
            sleep 3
            set status [offset_ap2_read 0x44]
        }
        if {($status & 0xa8f) != 0x882} {
            error "no running bmic, skip SRAM"
        }
        # Neither an open bus nor the parked AON value proves this aperture.
        set w0 [hi3372_read_word 0 0xa603cd18]
        set w1 [hi3372_read_word 0 0xa603c54c]
        echo "LIVE_MAP_ROUTE code0=$w0 code1=$w1"
        if {$w0 == 0x0c451503 && $w1 == 0xd80395be} {
            set mapped 1
            set first [live_sample AP0 none $member_rx $tx_pd $bracket $history]
            if {$ap0_only && [file exists $retired]} {error "parent retired during snapshot"}
            set second [live_sample AP0 none $member_rx $tx_pd $bracket $history]
            if {$ap0_only} {
                # Keep both reads, including moving counters. The decoder checks
                # owners and maps separately from whole-event stability.
                if {[file exists $retired]} {error "parent retired during snapshot"}
                set sample [list $first $second]
            } else {
                if {$first ne $second} {error "unstable running sample"}
                set sample $first
            }
        }
    }
    if {!$mapped} {
        if {$ap0_only} {error "AP0 code witness unavailable"}
        if {[file exists $retired]} {error "parent retired before snapshot"}
        offset_with_hart {set sample [live_borrow]} "" 0
    }
    return $sample
}

proc live_map_window {out ap0_only member_rx {tx_pd 0} {bracket 0} {history 0}} {
    set marker [file join $out live-map-go]
    set retired [file join [file dirname $out] observe label-status-parent-retired.json]
    set until [expr {[clock milliseconds]+14500}]
    while {![file exists $marker] && ![file exists $retired] && [clock milliseconds] < $until} {sleep 10}
    if {![file exists $marker] || [file exists $retired]} {
        echo "LIVE_MAP_MISSING reason=no_active_signal"
        return
    }
    echo "LIVE_MAP_BEGIN"
    set start [clock milliseconds]
    set failed [catch {
        adapter speed 4000
        live_map_probe $retired $ap0_only $member_rx $tx_pd $bracket $history
    } sample]
    adapter speed 100
    set m [hi3372_mcpu_status]
    if {![dict get $m authenticated] || ![dict get $m allrunning]} {error "MCPU not running after map observation"}
    if {$failed} {
        echo "LIVE_MAP_MISSING reason=$sample"
        if {[regexp {restore|restoration|cleanup=|readback mismatch} $sample]} {error $sample}
        return
    }
    if {$ap0_only} {
        foreach row $sample {echo $row}
    } elseif {$sample ne ""} {echo $sample}
    echo "LIVE_MAP_END elapsed_ms=[expr {[clock milliseconds]-$start}] restored=1"
}
