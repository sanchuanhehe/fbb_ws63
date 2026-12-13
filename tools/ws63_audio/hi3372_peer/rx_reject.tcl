# One diagnostic bmic boot. Source only defines procedures. No payload reads.
set root [file dirname [info script]]
foreach name {stock_acb_offset_trace stock_b2_schedule_trace live_map} {
    source [file join $root $name.tcl]
}

proc reject_sample {member desc index status masked} {
    # At 3d16a, s0/s1/s2/s3 are still the member, RXPD, index and status.
    # a2 is the second read masked by 3b3f. Bit 0 took a separate branch.
    if {$index < 0 || $index > 255 || $status < 0 || $status > 65535 ||
        ($status & 0x8001) != 0x8000 || !$masked || ($status & 0x3b3f) != $masked ||
        [offset_load_words 0x3d168 6] ne "3dca93f50902"} {
        error "unexpected bmic branch or register witness"
    }
    set owner [live_owner AP2]
    if {[lindex $owner 0] != $member} {error "foreign member"}
    set pool [offset_le_word [offset_load_words 0x95c 4]]
    # Only the retained descriptor itself between the SED area and GLE TX data.
    if {($pool & 3) || $pool < 0x3a24 || $pool > 0x19a68-72 ||
        $desc != 0x59810000+$pool+72*$index || $desc+72 > 0x59829a68} {
        error "out-of-range bmic descriptor"
    }
    set words ""
    foreach {offset size} {2 2 18 4 26 2} {
        append words [offset_load_words [expr {$desc+$offset}] $size]
    }
    set fields ""
    foreach {offset size} {92 4 124 4 136 4 148 4 152 10} {
        append fields [offset_load_words [expr {$member+$offset}] $size]
    }
    set sed [offset_load_words 0x59813944 6]
    set again ""
    foreach {offset size} {2 2 18 4 26 2} {
        append again [offset_load_words [expr {$desc+$offset}] $size]
    }
    if {$again ne $words || [string length $words] != 16 ||
        [offset_le_word [string range $words 0 3]] != $status ||
        [string length $sed] != 12 || [string length $fields] != 52 ||
        $owner ne [live_owner AP2]} {error "changed member or descriptor"}
    return [format "member=0x%x group=0x%x ids=%s group_ids=%s pool=0x%x pd=0x%x index=%u status=%u mask=%u raw=%s again=%s fields=%s sed=%s" \
        $member [lindex $owner 1] [lindex $owner 2] [lindex $owner 3] $pool $desc $index $status $masked $words $again $fields $sed]
}

proc reject_borrow {} {
    set x8 [offset_gpr 8]
    set x9 [offset_gpr 9]
    set rc [catch {
        # Same scratch pair and program as live_borrow. Outer offset_with_trigger
        # owns the program buffer, hardware breakpoint and resume on every exit.
        offset_ap2_write 0x80 0x00042483
        offset_ap2_write 0x84 0x00440413
        offset_ap2_write 0x88 0x00100073
        reject_sample $x8 $x9 [offset_gpr 18] [offset_gpr 19] [offset_gpr 12]
    } sample]
    set r9 [catch {offset_gpr 9 $x9}]
    set r8 [catch {offset_gpr 8 $x8}]
    if {$r8 || $r9 || [offset_gpr 8] != $x8 || [offset_gpr 9] != $x9} {
        error "bmic rejection scratch restore failed"
    }
    if {$rc} {error $sample}
    return $sample
}

proc reject_once {} {
    offset_trigger 0x3d16a
    offset_resume 1
    offset_require_pc 0x3d16a 10000
    set began [clock milliseconds]
    if {(([offset_csr 0x7b0] >> 6) & 7) != 2} {error "unexpected debug cause"}
    set sample [reject_borrow]
    echo [format "REJECT_PD pc=0x3d16a %s read_ms=%u" $sample [expr {[clock milliseconds]-$began}]]
}

proc reject_preflight {} {
    if {$::env(PEER_LAYOUT) ne "stock-native-media-tx-dispatch" ||
        $::env(PEER_SIGNED_SHA256) ne "87c907af767f3e9810bd3e204ac78b968a55212eb1ea58756af6d86734eaa980" ||
        $::env(PEER_STAGE) ne "reject-once" || [info exists ::env(PEER_LIVE_MAP)] ||
        $::env(PEER_BCPU_STATUS_WINDOW) ne "0" ||
        [file tail $::env(READOUT)] ne "observed-3372" ||
        [file tail [file dirname $::env(READOUT)]] ne "hi3372-rx-reject-window-20261213"} {
        error "wrong bmic rejection window"
    }
    echo "REJECT_PREFLIGHT_OK"
}

proc reject_boot {} {
    reject_preflight
    if {![file exists [file join [file dirname $::env(READOUT)] observe announce-request.json]] ||
        [file exists [file join [file dirname $::env(READOUT)] observe label-status-parent-retired.json]]} {
        error "missing current announcement or already retired"
    }
    init
    set before [hi3372_mcpu_status]
    echo "REJECT_BEFORE=$before"
    if {![dict get $before authenticated] || ![dict get $before allrunning]} {error "MCPU not running"}
    if {![dict get [hi3372_chip_reset run] request_sent]} {error "PMU request failed"}
    echo "REJECT_RESET=confirmed"
    sleep 3100
    adapter speed 1000
    set rc [catch {offset_with_trigger {reject_once}} detail]
    adapter speed 100
    set after [hi3372_mcpu_status]
    echo "REJECT_AFTER=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "MCPU not running afterwards"}
    if {$rc} {error $detail}
    echo "REJECT_OK"
    shutdown
}
