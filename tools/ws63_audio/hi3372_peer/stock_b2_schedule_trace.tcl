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

proc offset_txpd_sram {address size} {
    expr {($address & 3) == 0 && $address >= 0x10000 && $address <= 0x20000-$size}
}

# Only the pinned bmic data pool. Its addresses are not 16-bit byte offsets
# like the low descriptor table bounds. Do not follow a changed initializer.
# Capture 4 DLI bytes and 8 PCM bytes only on the observed TS=0, H=0 path.
proc offset_txpd_prefix {gle data h extent shift length pd raw sed reg_len pool} {
    if {$extent != 324 || $shift != 4 || $h != 0 || $length != 320 ||
        $gle < 0x11120 || $gle >= 0x111a0 || ($gle-0x11120)%16 ||
        $pool ne "689a010008"} {return na}
    set n [expr {($gle-0x11120)/16}]
    set block [expr {0x19a68+1492*$n}]
    set f [expr {4*[offset_le_word [string range $raw 8 11]]}]
    set bytes [expr {[offset_le_word [string range $raw 48 51]] & 0x1fff}]
    set addr [expr {0x59810000+$block}]
    if {$data != $block || $f != $block+$shift || $reg_len != $bytes ||
        ($bytes != $length && $bytes != $length+4) || $f+$bytes > $block+1492 ||
        ($addr < $pd+28 && $pd < $addr+1492) ||
        ($addr < $sed+228 && $sed < $addr+1492)} {return na}
    return [offset_read_bytes $addr 12]
}

proc offset_txpd_map_words {sed} {
    # Pinned bmic writers 0x3c6ea..716 and 0x3c7da..7ea. Keep the fifth
    # halfword intact. Never read the gap as a contiguous map.
    if {$sed != 0x5981385c && $sed != 0x59813940} {error "unexpected bmic map address"}
    set words [offset_read_bytes [expr {$sed+28}] 6]
    append words [offset_read_bytes [expr {$sed+118}] 4]
    return $words
}

proc offset_media_txpd {} {
    # bmic 0x3cd68 -> 0x3bcd0 -> 0x3bb70 -> 0x3bc88 -> 0x3c3f8.
    # The final +10 store has executed, the epilogue and queue append have
    # not. Do not continue looking for a second hit even for an empty PD.
    offset_trigger 0x3c4fa
    offset_resume 1
    offset_require_pc 0x3c4fa 10000
    set halted [clock milliseconds]
    set ra [offset_gpr 1]
    if {(([offset_csr 0x7b0] >> 6) & 7) != 2 || $ra != 0x3c4f2} {
        error "unexpected bmic IOB TXPD return context"
    }
    foreach {name reg} {pd 8 reg_len 9 node 18 child 19 sed 20 aux 21 item 22} {
        set $name [offset_gpr $reg]
    }
    foreach field {ids count phase event sed_crc pd_raw node_idx aux_len aux_offset
                   item_len item_offset gle gle_data pcm_prefix item_psn item_sdu pool dli} {set $field na}
    set state partial
    set h [offset_memory 0x10c01 1]
    set sed_base [offset_read_bytes 0x92c 4]
    set pd_base [offset_read_bytes 0x93c 4]
    if {[offset_txpd_sram $child 480]} {
        set ids [offset_memory [expr {$child+24}] 6]
        set count [offset_memory [expr {$child+196}] 2]
        set phase [offset_memory [expr {$child+56}] 4]
        set event [offset_memory [expr {$child+92}] 4]
        set parent [offset_le_word [string range $ids 4 7]]
        set index [offset_le_word [string range $ids 8 11]]
        set base [offset_le_word $sed_base]
        if {$parent != $index && !($base & 3) && $base+228*$parent <= 0x10000-228 &&
            $sed == 0x59810000+$base+228*$index && $sed <= 0x59820000-228} {
            set sed_crc [offset_read_bytes [expr {$sed+10}] 3]
        }
    }
    if {[offset_txpd_sram $node 16]} {
        set node_idx [offset_memory [expr {$node+4}] 2]
        set base [offset_le_word $pd_base]
        if {!($base & 3) && $pd == 0x59810000+$base+28*[offset_le_word $node_idx] &&
            $pd <= 0x59820000-28} {
            set pd_raw [offset_read_bytes $pd 28]
        }
        if {[offset_txpd_sram $aux 28] &&
            [offset_le_word [offset_memory [expr {$node+12}] 4]] == $aux} {
            set aux_len [offset_memory [expr {$aux+4}] 2]
            set aux_offset [offset_memory [expr {$aux+8}] 2]
            set gle [format 0x%08x [offset_le_word [offset_memory [expr {$aux+24}] 4]]]
        }
    }
    # s6 is inherited from the queue walker at 0x3bb7c. It must agree with
    # the GLE pointer copied by 0x3bbdc..0x3bbe0 before following it.
    if {$gle ne "na" && [offset_txpd_sram $gle 8] && [offset_txpd_sram $item 64] &&
        [offset_le_word [offset_memory [expr {$item+60}] 4]] == $gle} {
        set fields [offset_memory [expr {$item+26}] 14]
        set item_len [string range $fields 0 3]
        set item_psn [string range $fields 12 15]
        set item_offset [string range $fields 16 17]
        set item_sdu [string range $fields 24 27]
        set gle_data [offset_memory [expr {$gle+4}] 4]
        if {$pd_raw ne "na" && $sed_crc ne "na"} {
            set state complete
            if {[offset_le_word $aux_offset] == [offset_le_word $item_offset]} {
                set pool [offset_read_bytes 0x8368 5]
                set bytes [offset_txpd_prefix $gle [offset_le_word $gle_data] [offset_le_word $h] \
                    [offset_le_word $item_len] [offset_le_word $aux_offset] [offset_le_word $aux_len] \
                    $pd $pd_raw $sed $reg_len $pool]
                if {$bytes ne "na"} {
                    set dli [string range $bytes 0 7]
                    set pcm_prefix [string range $bytes 8 23]
                }
            }
        }
    }
    # One isolated descriptor stop, never a second trigger. Restrict the
    # additional reads to the two banks witnessed on this diagnostic image.
    set parent_words na
    set child_words na
    set phy ""
    if {$state eq "complete" && $parent == 1 && $index == 2 &&
        [offset_le_word $sed_base] == 0x3778 &&
        ($pd+28 <= $sed-228 || $pd >= $sed+228)} {
        set parent_words [offset_txpd_map_words [expr {$sed-228}]]
        set child_words [offset_txpd_map_words $sed]
        # Only the SED_STAMP constructor. The prefix guard above already
        # checked the live pool, DLI extent, pointer, length and H. Sample
        # just the bmic 0x3c49e..0x3c4e8 selector inputs, never a SED dump.
        if {[info exists ::env(PEER_SED_WINDOW)] &&
            $::env(PEER_SED_WINDOW) eq "hi3372-sed-stamp-20261213" &&
            $::env(PEER_STAGE) eq "sed-txpd-boot-trace" &&
            $::env(PEER_LAYOUT) eq "stock-native-media-handoff" &&
            $sed == 0x59813940 && $dli ne "na"} {
            set phy [format "IOB_TXPD_PHY version=1 pc=0x3c4fa child=0x%08x sed=0x%08x pd=0x%08x event=%s sed192=%s sed92=%s sed114=%s child320=%s" \
                $child $sed $pd $event [offset_read_bytes [expr {$sed+192}] 2] \
                [offset_read_bytes [expr {$sed+92}] 2] [offset_read_bytes [expr {$sed+114}] 1] \
                [offset_memory [expr {$child+320}] 1]]
        }
    }
    echo [format "IOB_TXPD_ENTRY version=3 pc=0x3c4fa ra=0x%08x child=0x%08x ids=%s count=%s phase=%s event=%s sed=0x%08x sed_base=%s sed_crc=%s pd=0x%08x pd_base=%s pd_raw=%s reg_len=0x%08x node=0x%08x node_idx=%s aux=0x%08x aux_len=%s aux_offset=%s item=0x%08x item_len=%s item_offset=%s gle=%s gle_data=%s h=%s pcm_prefix=%s item_psn=%s item_sdu=%s pool=%s dli=%s parent_words=%s child_words=%s halt_read_ms=%u state=%s" \
        $ra $child $ids $count $phase $event $sed $sed_base $sed_crc $pd $pd_base $pd_raw $reg_len \
        $node $node_idx $aux $aux_len $aux_offset $item $item_len $item_offset $gle $gle_data $h \
        $pcm_prefix $item_psn $item_sdu $pool $dli $parent_words $child_words [expr {[clock milliseconds]-$halted}] $state]
    if {$phy ne ""} {echo $phy}
}

proc stock_b2_schedule_boot_trace {with_parent {peer_phase 0} {crc_init 0} {first_event 0} {b4_tx 0} {media_txpd 0}} {
    if {$media_txpd && ($with_parent || $peer_phase || $crc_init || $first_event || $b4_tx)} {
        error "IOB TXPD is a single-stop observation"
    }
    set result [hi3372_chip_reset run]
    if {![dict get $result request_sent]} {error "PMU reset not sent"}
    echo "B2_SCHEDULE reset=confirmed"
    # The stock request retires after a 2 s timer before the control starts
    # discovery. Defer only visibility, leaving application timing intact.
    sleep 3100
    adapter speed 1000
    if {$media_txpd} {
        set rc [catch {offset_with_trigger {offset_media_txpd}} detail]
    } elseif {$b4_tx} {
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
