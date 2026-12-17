# One already identified native-connect firmware. Both operations restore running state.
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

set retired_clock [info exists ::env(PEER_RETIRED_CLOCK)]
if {$retired_clock && ($::env(PEER_RETIRED_CLOCK) ne "1" ||
    $::env(PEER_STAGE) ne "retired" || $::env(PEER_LAYOUT) ne "stock-native-media-group-install" ||
    [info exists ::env(PEER_LIVE_MAP)])} {
    error "clock fields belong only to the retired group-install readout"
}

# The ICB media candidate uses only a normal boot and a bounded, post-window
# readout. Reject an accidental trace request before issuing any reset.
if {$::env(PEER_LAYOUT) eq "stock-native-media-icb" &&
    (($::env(PEER_STAGE) ne "boot" && $::env(PEER_STAGE) ne "retired") ||
     ([info exists ::env(PEER_BCPU_STATUS_WINDOW)] && $::env(PEER_BCPU_STATUS_WINDOW) ne "0"))} {
    error "ICB media requires normal boot and post-window readout only"
}
# The launcher verifies the installed signed image before handing off its
# digest. Never arm a media trigger on one of the earlier control layouts.
set sed_stage [expr {$::env(PEER_STAGE) eq "sed-txpd-boot-trace"}]
if {$sed_stage ||
    ([info exists ::env(PEER_SED_READBACK)] && $::env(PEER_SED_READBACK) ne "") ||
    ([info exists ::env(PEER_SED_WINDOW)] && $::env(PEER_SED_WINDOW) ne "")} {
    if {![info exists ::env(PEER_SED_READBACK)] ||
        ![regexp {^[0-9a-f]{64}$} $::env(PEER_SED_READBACK)] ||
        ![info exists ::env(PEER_SED_WINDOW)] ||
        !(($::env(PEER_LAYOUT) eq "stock-native-media-start" &&
           $::env(PEER_SED_WINDOW) eq "hi3372-txpd-sed-window-20261213") ||
          ($::env(PEER_LAYOUT) eq "stock-native-media-handoff" &&
           $::env(PEER_SED_WINDOW) eq "hi3372-sed-stamp-20261213")) ||
        (!$sed_stage && $::env(PEER_STAGE) ne "retired")} {
        error "unexpected SED readback identity, layout, window or stage"
    }
    echo "SED_READBACK=$::env(PEER_SED_READBACK)"
}
foreach {layout digest} {
    stock-native-media-flow  018f6e9ebab3b963e3b0e462510f90a81c07c61c0511956fc4e7b5d766c41c14
    stock-native-media-clock 97afd6a03d70d4e7a01dd453d0003bd1c9e61360909d9b724532cd6f267e9d92
    stock-native-media-group-install c74fb3a7fc508464521943919fb40d9a5f22709018e9ef093798882dff853658
    stock-native-media-member-clock cf354c2c22e971785d23fc7bb031a7898f480c17532f0acd3ce003af9c2785a6
    stock-native-media-member-history 0b820faa68dc9484b9eedc5b709dc93e6b5585e669589f0caa2548cf21c36067
    stock-native-media-ccm-selector 4378c921e132919ea62de275d322652fd6d07c2248ea083c4f98a5b24dcb47e3
    stock-native-media-member-auth 881aa99babb03d06cfed32761ce9736f7e4c8afabb98144c31d1cba11c306c21
    stock-native-media-member-queue efcff50695504ad04287dff323dc37882e7bc5334f4bce668d094e2031bf266a
    stock-native-media-host-cancel 75a094b20e90df48d1933c166d14ba192cb5aaccb4962943eff7264508e4c9a3
    stock-native-media-tx-dispatch 87c907af767f3e9810bd3e204ac78b968a55212eb1ea58756af6d86734eaa980
    stock-native-media-rx-lead a02604b4a903f2b878c58e72eba33d0faf2550dc2505fd13b74f1bdaa8b5898f
    stock-native-media-handoff 5e19da96ac69204001fdd73972d2347d1c8ad20ee4487b8ef42b2c0f3fcc381b
    stock-native-media-start 9353a9708672d9a5879e27f4b7c8b7b41ba742464fbb25a595886e3abceceacd
    stock-native-media-fault 9f6dcf5ae07e9ad65e53f39b5e40094c1e54e872f9d9ee12ead86a87116607b3
    stock-native-media-tail  320ce49eb8f652aebfea274c4987ac170380a20bfa31061f5fd9535534cd894f
} {
    if {$::env(PEER_LAYOUT) ne $layout &&
        (![info exists ::env(PEER_SIGNED_SHA256)] || $::env(PEER_SIGNED_SHA256) ne $digest)} {continue}
    if {$::env(PEER_LAYOUT) ne $layout ||
        ![info exists ::env(PEER_SIGNED_SHA256)] || $::env(PEER_SIGNED_SHA256) ne $digest ||
        (!$sed_stage && $::env(PEER_STAGE) ni {"boot" "retired"}) ||
        ([info exists ::env(PEER_BCPU_STATUS_WINDOW)] && $::env(PEER_BCPU_STATUS_WINDOW) ne "0")} {
        error "$layout requires the pinned image, normal boot and post-window readout only"
    }
}
if {$::env(PEER_LAYOUT) eq "stock-native-media-down"} {
    if {![info exists ::env(PEER_SIGNED_SHA256)] ||
        $::env(PEER_SIGNED_SHA256) ne "1fb8bc9a46ca55ec7f94e1ae9d6d3a561388ff0d8067c46a37f487d8472c5b33" ||
        $::env(PEER_STAGE) ni {"boot" "retired" "media-txpd-boot-trace"} ||
        ([info exists ::env(PEER_BCPU_STATUS_WINDOW)] && $::env(PEER_BCPU_STATUS_WINDOW) ne "0")} {
        error "unexpected media-down image, stage or concurrent AP2 access"
    }
} elseif {$::env(PEER_STAGE) eq "media-txpd-boot-trace"} {
    error "media TXPD trace requires the pinned media-down image"
}
set live_map [info exists ::env(PEER_LIVE_MAP)]
# A fresh normal boot is only issued in the paired window. Both the
# installation witness and independent isolation are post-run reads.
set ccm_selector [expr {$::env(PEER_LAYOUT) eq "stock-native-media-ccm-selector"}]
if {$ccm_selector} {
    set tree [file normalize [file join [file dirname [info script]] .. .. ..]]
    set artifacts [file join $tree artifacts ws63-audio]
    set window [file join $artifacts hi3372-ccm-dual-window-20261216]
    set out $::env(READOUT)
    set paired [expr {$out eq [file join $window observed-3372]}]
    # Witness the quarantined image before PMU isolation and its idle state
    # after the negotiation ROM read. Neither path may launch a paired test.
    set negotiation [file join $artifacts hi3372-negotiation-rom-20261217]
    set witness [expr {$out eq [file join $window hi3372-boot-records] ||
                       $out eq [file join $artifacts hi3372-ccm-dual-isolation-20261216] ||
                       $out eq [file join $negotiation before-code] ||
                       $out eq [file join $negotiation after-code] ||
                       $out eq [file join $negotiation reply before-code] ||
                       $out eq [file join $negotiation reply after-code]}]
    if {$live_map || $retired_clock || $sed_stage ||
        (!$paired && !($witness && $::env(PEER_STAGE) eq "retired")) ||
        [file exists [file join $out live-map-go]]} {
        error "CCM selector requires the pinned paired boot or retired readout"
    }
}
if {$live_map} {
    set out $::env(READOUT)
    set window [file tail [file dirname $out]]
    set rx_history [expr {$::env(PEER_LIVE_MAP) eq "8" && $window in {
        hi3372-rx-history-window-20261213 hi3372-install-check-window-20261213
    }}]
    set dispatch [expr {$rx_history || ($::env(PEER_LIVE_MAP) eq "7" && $window eq "hi3372-tx-dispatch-window-20261213")}]
    set lead [expr {$::env(PEER_LIVE_MAP) eq "6" && $window eq "hi3372-rx-lead-window-20261213"}]
    set rx_bracket [expr {$dispatch || $lead || ($::env(PEER_LIVE_MAP) eq "5" && $window eq "hi3372-b2-map-window-20261213")}]
    set tx_pd [expr {$rx_bracket || ($::env(PEER_LIVE_MAP) eq "4" && $window in {
        hi3372-tx-pd-window-20261213 hi3372-tx-wire-gated-window-20261213
    })}]
    set member_rx [expr {$tx_pd || ($::env(PEER_LIVE_MAP) eq "3" && $window eq "hi3372-member-rx-window-20261213")}]
    set live_map_only [expr {$member_rx || ($::env(PEER_LIVE_MAP) eq "2" && $window eq "hi3372-map-ingress-window-20261213")}]
    if {(!$live_map_only && ($::env(PEER_LIVE_MAP) ne "1" || $window ne "hi3372-live-map-window-20261213")) ||
        $::env(PEER_STAGE) ne "boot" ||
        $::env(PEER_LAYOUT) ne ($dispatch ? "stock-native-media-tx-dispatch" :
            ($lead ? "stock-native-media-rx-lead" : "stock-native-media-handoff")) ||
        [file tail $out] ne "observed-3372" ||
        [file exists [file join $out live-map-go]]} {
        error "unexpected or stale live map request"
    }
    set dir [file dirname [info script]]
    source [file join $dir stock_acb_offset_trace.tcl]
    source [file join $dir stock_b2_schedule_trace.tcl]
    source [file join $dir live_map.tcl]
}
init
set before [hi3372_mcpu_status]
echo "BEFORE=$before"
if {![dict get $before authenticated] || ![dict get $before allrunning]} {error "unexpected prior core state"}
if {$::env(PEER_STAGE) eq "offset-boot-trace" &&
    $::env(PEER_LAYOUT) in {"stock-acb-offset" "stock-acb-offset-phase" "stock-peer-schedule"}} {
    source [file join [file dirname [info script]] stock_acb_offset_trace.tcl]
    stock_acb_offset_boot_trace
} elseif {$::env(PEER_STAGE) in {"schedule-boot-trace" "schedule-parent-boot-trace"} &&
          $::env(PEER_LAYOUT) eq "stock-acb-offset-phase"} {
    set dir [file dirname [info script]]
    source [file join $dir stock_acb_offset_trace.tcl]
    source [file join $dir stock_b2_schedule_trace.tcl]
    stock_b2_schedule_boot_trace [expr {$::env(PEER_STAGE) eq "schedule-parent-boot-trace"}]
} elseif {($::env(PEER_STAGE) in {"peer-phase-boot-trace" "crc-init-boot-trace" "first-iob-event-boot-trace"} &&
           $::env(PEER_LAYOUT) eq "stock-peer-schedule") ||
          ($::env(PEER_STAGE) eq "b4-tx-boot-trace" && $::env(PEER_LAYOUT) eq "stock-local-update")} {
    set dir [file dirname [info script]]
    source [file join $dir stock_acb_offset_trace.tcl]
    source [file join $dir stock_b2_schedule_trace.tcl]
    set crc_init [expr {$::env(PEER_STAGE) eq "crc-init-boot-trace"}]
    set first_event [expr {$::env(PEER_STAGE) eq "first-iob-event-boot-trace"}]
    set b4_tx [expr {$::env(PEER_STAGE) eq "b4-tx-boot-trace"}]
    stock_b2_schedule_boot_trace 1 [expr {!$crc_init && !$first_event && !$b4_tx}] $crc_init $first_event $b4_tx
} elseif {$sed_stage || $::env(PEER_STAGE) eq "media-txpd-boot-trace"} {
    set dir [file dirname [info script]]
    source [file join $dir stock_acb_offset_trace.tcl]
    source [file join $dir stock_b2_schedule_trace.tcl]
    stock_b2_schedule_boot_trace 0 0 0 0 0 1
} elseif {$::env(PEER_STAGE) eq "vendor-b0-t-boot-trace" && $::env(PEER_LAYOUT) eq "native-incoming-open"} {
    set dir [file dirname [info script]]
    source [file join $dir stock_acb_offset_trace.tcl]
    source [file join $dir stock_b0_response_trace.tcl]
    stock_b0_t_boot_trace
} elseif {$::env(PEER_STAGE) eq "member-ready-boot-trace" && $::env(PEER_LAYOUT) eq "native-incoming-readiness"} {
    set dir [file dirname [info script]]
    source [file join $dir stock_acb_offset_trace.tcl]
    source [file join $dir stock_b0_response_trace.tcl]
    source [file join $dir stock_member_ready_trace.tcl]
    stock_member_ready_boot_trace
} elseif {$::env(PEER_STAGE) in {"label-gate-boot-trace" "label-status-boot-trace" "label-status-window-boot-trace" "label-validator-window-boot-trace" "label-origin-window-boot-trace"} &&
          $::env(PEER_LAYOUT) eq "native-incoming-response"} {
    set dir [file dirname [info script]]
    source [file join $dir stock_acb_offset_trace.tcl]
    source [file join $dir stock_b0_response_trace.tcl]
    source [file join $dir stock_member_ready_trace.tcl]
    set modes {label-gate-boot-trace label-status-boot-trace label-status-window-boot-trace label-validator-window-boot-trace label-origin-window-boot-trace}
    stock_label_gate_boot_trace [lsearch -exact $modes $::env(PEER_STAGE)]
} elseif {$::env(PEER_STAGE) eq "boot"} {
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
    if {$live_map} {live_map_window $out $live_map_only $member_rx $tx_pd $rx_bracket $rx_history}
    if {[info exists ::env(PEER_BCPU_STATUS_WINDOW)] && $::env(PEER_BCPU_STATUS_WINDOW) eq "1"} {
        # MCPU is running. The DAP helper restores its clock and the AP2 cursor.
        set probed 0
        for {set i 0} {$i < 24} {incr i} {
            if {[catch {hi3372_bcpu_status} status]} {
                echo "BCPU_WINDOW sample=$i error=$status"
            } else {
                echo "BCPU_WINDOW sample=$i state=$status"
                if {!$probed && [dict get $status authenticated] && [dict get $status allrunning]} {
                    set probed 1
                    if {[catch {
                        hi3372_with_dap_clock {
                            foreach {name address} {DMCONTROL 0x40 HARTINFO 0x48 ABSTRACTCS 0x58 SBCS 0xe0} {
                                echo "BCPU_ACCESS sample=$i register=$name value=[hi3372_read_word 2 $address]"
                            }
                        }
                    } problem]} {
                        echo "BCPU_ACCESS sample=$i error=$problem"
                    }
                }
            }
            sleep 175
        }
        set live [hi3372_mcpu_status]
        if {![dict get $live authenticated] || ![dict get $live allrunning]} {error "MCPU not running after sample"}
        echo "BCPU_WINDOW_MCPU_AFTER=$live"
    }
} elseif {$::env(PEER_STAGE) eq "retired" ||
          ($::env(PEER_STAGE) eq "offset-ipc" && $::env(PEER_LAYOUT) eq "stock-acb-offset")} {
    set rd [catch {
        hi3372_mcpu_connect
        halt
        hi3372.mcpu arp_waitstate halted 1000
        adapter speed 4000
        set media_layouts {stock-native-media stock-native-media-icb stock-native-media-down
                           stock-native-media-flow stock-native-media-clock stock-native-media-tail stock-native-media-fault
                           stock-native-media-start stock-native-media-handoff stock-native-media-rx-lead stock-native-media-tx-dispatch
                           stock-native-media-host-cancel stock-native-media-group-install stock-native-media-member-clock
                           stock-native-media-member-history}
        # The authenticated suffix changes the placement of member-history.
        # The other 43 locations still share the original history column.
        set media_column_layout $::env(PEER_LAYOUT)
        if {$media_column_layout in {stock-native-media-member-queue stock-native-media-member-auth}} {
            set media_column_layout stock-native-media-member-history
        }
        if {$::env(PEER_LAYOUT) eq "local-features"} {
            verify_code_info acpu 0x7002d100
            verify_code_info bt 0x7020d100
            dump_image [file join $::env(READOUT) local-features.bin] 0x60006aa8 84
        } elseif {$::env(PEER_LAYOUT) eq "connect"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000e598 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006c34 96
        } elseif {$::env(PEER_LAYOUT) eq "services"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000e6d8 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006d14 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006780 144
        } elseif {$::env(PEER_LAYOUT) eq "capabilities"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000eb18 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006d74 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006780 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006bc4 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f678 1732
        } elseif {$::env(PEER_LAYOUT) eq "configuration"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000eb98 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006df0 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006644 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006bc4 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f6f8 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006c98 124
        } elseif {$::env(PEER_LAYOUT) eq "source-identity"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000ec18 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006ea0 96
            dump_image [file join $::env(READOUT) services.bin] 0x6000664c 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006c24 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f778 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006cf8 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600068f0 92
        } elseif {$::env(PEER_LAYOUT) eq "duplex-configuration"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000ec58 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006e9c 96
            dump_image [file join $::env(READOUT) services.bin] 0x6000664c 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006c9c 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f7b8 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006b54 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x6000671c 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x600074c8 84
        } elseif {$::env(PEER_LAYOUT) eq "native-parent"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000ec98 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006e9c 96
            dump_image [file join $::env(READOUT) services.bin] 0x6000664c 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006c9c 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f7f8 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006b54 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x6000671c 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x600074c8 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007b04 44
        } elseif {$::env(PEER_LAYOUT) eq "native-group"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000ecd8 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006ee4 96
            dump_image [file join $::env(READOUT) services.bin] 0x6000664c 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006ce4 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f838 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006a90 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x6000671c 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60007510 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007b4c 44
            dump_image [file join $::env(READOUT) native-group.bin] 0x600069d8 68
        } elseif {$::env(PEER_LAYOUT) eq "native-controller"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000ed18 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006edc 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006700 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cdc 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f878 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006544 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067d0 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60007180 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007bb0 44
            dump_image [file join $::env(READOUT) native-group.bin] 0x60006224 68
            dump_image [file join $::env(READOUT) native-controller.bin] 0x60007428 108
        } elseif {$::env(PEER_LAYOUT) eq "native-controller-wire"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000ed58 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006edc 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006700 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cdc 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f8b8 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006544 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067d0 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60007180 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007bcc 44
            dump_image [file join $::env(READOUT) native-group.bin] 0x600061f8 68
            dump_image [file join $::env(READOUT) native-controller.bin] 0x60007638 136
        } elseif {$::env(PEER_LAYOUT) eq "native-controller-result"} {
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000ed98 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006edc 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006700 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cdc 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000f8f8 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006544 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067d0 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60007180 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007b44 44
            dump_image [file join $::env(READOUT) native-group.bin] 0x600060f0 68
            dump_image [file join $::env(READOUT) native-controller.bin] 0x60007b70 192
        } elseif {$::env(PEER_LAYOUT) eq "native-incoming-response"} {
            verify_code_info acpu 0x7002d100
            verify_code_info bt 0x7020d100
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000f1d8 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006f84 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006710 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cec 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000fd38 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006224 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067e0 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60006ea8 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007c54 44
            dump_image [file join $::env(READOUT) native-open.bin] 0x60008370 100
            dump_image [file join $::env(READOUT) native-member.bin] 0x6000705c 68
            dump_image [file join $::env(READOUT) native-incoming.bin] 0x60006674 84
            dump_image [file join $::env(READOUT) native-incoming-label.bin] 0x600072d8 84
            dump_image [file join $::env(READOUT) native-label-response.bin] 0x60007100 40
            dump_image [file join $::env(READOUT) native-member-hci.bin] 0x6000aacc 516
            dump_image [file join $::env(READOUT) host-iso-group-list.bin] 0x600050b8 12
        } elseif {$::env(PEER_LAYOUT) in {"native-incoming-open" "native-incoming-label" "native-incoming-readiness"}} {
            if {[file exists [file join $::env(READOUT) bt-expected-code-info.bin]]} {
                verify_code_info acpu 0x7002d100
                verify_code_info bt 0x7020d100
            }
            if {$::env(PEER_LAYOUT) in {"native-incoming-label" "native-incoming-readiness"}} {
                dump_image [file join $::env(READOUT) discovery.bin] 0x6000ef98 2252
                dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000faf8 1732
                dump_image [file join $::env(READOUT) native-member.bin] 0x60007440 68
                dump_image [file join $::env(READOUT) native-incoming-label.bin] 0x60007268 84
                if {$::env(PEER_LAYOUT) eq "native-incoming-readiness"} {
                    dump_image [file join $::env(READOUT) native-parent.bin] 0x60007c28 44
                    dump_image [file join $::env(READOUT) native-open.bin] 0x60008340 100
                    # The pinned ELF links the stock group count and list here.
                    dump_image [file join $::env(READOUT) host-iso-group-list.bin] 0x600050b8 12
                } else {
                    dump_image [file join $::env(READOUT) native-parent.bin] 0x60007c8c 44
                    dump_image [file join $::env(READOUT) native-open.bin] 0x60007c28 100
                }
            } else {
                dump_image [file join $::env(READOUT) discovery.bin] 0x6000ef58 2252
                dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000fab8 1732
                dump_image [file join $::env(READOUT) native-parent.bin] 0x60007c38 44
                dump_image [file join $::env(READOUT) native-open.bin] 0x60007bd4 100
                dump_image [file join $::env(READOUT) native-member.bin] 0x600073ec 68
            }
            dump_image [file join $::env(READOUT) connection.bin] 0x60006f7c 96
            dump_image [file join $::env(READOUT) services.bin] 0x600066bc 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006ce4 96
            set configuration [expr {$::env(PEER_LAYOUT) eq "native-incoming-readiness" ? 0x60006224 : 0x600060f0}]
            dump_image [file join $::env(READOUT) configuration.bin] $configuration 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x6000678c 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60006ea0 84
            dump_image [file join $::env(READOUT) native-incoming.bin] 0x60006920 84
        } elseif {$::env(PEER_LAYOUT) eq "native-member-standard"} {
            dump_image [file join $::env(READOUT) native-member-hci.bin] 0x60009a80 516
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000f118 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006f8c 96
            dump_image [file join $::env(READOUT) services.bin] 0x6000671c 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cf4 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000fc78 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006284 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067ec 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60006eb0 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007c04 44
            dump_image [file join $::env(READOUT) native-group.bin] 0x60005ec8 68
            dump_image [file join $::env(READOUT) native-controller.bin] 0x600085ac 396
            dump_image [file join $::env(READOUT) native-open.bin] 0x60007ba0 100
            dump_image [file join $::env(READOUT) native-member.bin] 0x60006d54 68
        } elseif {$ccm_selector} {
            verify_code_info acpu 0x7002d100
            verify_code_info bt 0x7020d100
            # ELF 29dc0802 relocates 40 of 44 MEMBER_AUTH objects with
            # different deltas. Exact BSS ranges only, no surrounding data.
            foreach {file address length} {
                acb-offset               0x60007024 116
                peer-schedule            0x600089c4 256
                native-member-hci        0x6000bfc8 516
                discovery                0x60010cf8 2252
                connection               0x60007098 96
                services                 0x6000672c 144
                capabilities             0x60006fac 96
                peer-cache               0x60011858 1732
                configuration            0x600060dc 124
                source-identity          0x60005e60 92
                sink-configuration       0x60006c98 84
                native-parent            0x600084d8 44
                native-group             0x60005940 68
                native-controller        0x60007f38 396
                native-open              0x60007798 100
                native-member            0x60005d88 68
                host-paths               0x600072d8 260
                control                  0x60006454 100
                ap-read                  0x6000a080 340
                media-control            0x600068a0 128
                media-methods            0x60007708 144
                local-audio              0x60005984 52
                media                    0x60009ba8 960
                first-icb                0x6000700c 24
                first-tx-icb             0x6000bd18 400
                media-boundary           0x6000f100 544
                media-completions        0x60007454 160
                media-clock              0x60006b60 40
                media-credit-tail        0x60007a44 172
                owner-paths              0x60005af8 56
                owner-stop               0x60004f8c 1
                owner-cancel             0x60004f8d 1
                owner-invalid            0x60005adc 1
                owner-groups             0x600050c0 4
                owner-list               0x600050c4 8
                tx-handoff               0x6000839c 240
                rx-lead                  0x60007dd8 64
                media-loss-tail          0x60005534 12
                tx-dispatch              0x60008af4 216
                install-check            0x60009430 256
                member-rate              0x60008490 72
                member-samples           0x6000f320 320
                member-remote-features   0x600070f8 64
                member-history           0x60013510 7800
                ccm-selector             0x6000cee0 736
            } {
                dump_image [file join $::env(READOUT) "$file.bin"] $address $length
            }
        } elseif {$media_column_layout in $media_layouts} {
            verify_code_info acpu 0x7002d100
            verify_code_info bt 0x7020d100
            # Columns follow media_layouts, ELF 5de888cd, 6dc746f7, 9e8c6815,
            # b3b78eb0, 91987203, 3c57f156, e97f4769, cbe59559, 919e3b2f,
            # bfbc3440, 2f44f471, 57b6eba6, 65272b29, bde36bb5 and e4c05a55.
            # A dash means that image has no such record.
            set column [lsearch -exact $media_layouts $media_column_layout]
            foreach {file addresses length} {
                acb-offset         {0x60006f3c 0x60006f54 0x60006f54 0x60006f8c 0x60006fbc 0x60006fc4 0x60007018 0x6000701c 0x6000701c 0x60007024 0x6000701c 0x6000701c 0x60007024 0x6000701c 0x6000702c} 116
                peer-schedule      {0x60008444 0x6000845c 0x6000845c 0x600085e8 0x60008618 0x600086cc 0x600087c0 0x60008800 0x60008800 0x60008848 0x60008840 0x60008930 0x60008938 0x6000897c 0x600089cc} 256
                native-member-hci  {0x6000b8b8 0x6000ba60 0x6000ba60 0x6000bb00 0x6000bb30 0x6000bbe8 0x6000bbf0 0x6000bc30 0x6000bd20 0x6000bd68 0x6000be38 0x6000be38 0x6000bf48 0x6000bf88 0x6000bfd0} 516
                discovery          {0x6000ff98 0x60010378 0x60010378 0x60010438 0x60010438 0x600104f8 0x600104f8 0x60010538 0x60010638 0x60010678 0x60010738 0x60010738 0x60010878 0x600109f8 0x60010a38} 2252
                connection         {0x600071dc 0x600071f4 0x600071f4 0x600071f4 0x60007224 0x6000722c 0x6000722c 0x60007230 0x60007230 0x60007238 0x60007230 0x60007230 0x60007238 0x60007230 0x600070a0} 96
                services           {0x6000668c 0x60006678 0x6000667c 0x6000667c 0x6000667c 0x600066bc 0x60006720 0x60006724 0x60006724 0x6000672c 0x60006724 0x60006724 0x6000672c 0x60006724 0x60006734} 144
                capabilities       {0x60006ec4 0x60006edc 0x60006edc 0x60006f14 0x60006f44 0x60006f4c 0x60006fa0 0x60006fa4 0x60006fa4 0x60006fac 0x60006fa4 0x60006fa4 0x60006fac 0x60006fa4 0x60006fb4} 96
                peer-cache         {0x60010af8 0x60010ed8 0x60010ed8 0x60010f98 0x60010f98 0x60011058 0x60011058 0x60011098 0x60011198 0x600111d8 0x60011298 0x60011298 0x600113d8 0x60011558 0x60011598} 1732
                configuration      {0x6000612c 0x6000612c 0x6000612c 0x6000612c 0x6000612c 0x600061b0 0x6000612c 0x600060d4 0x600060d4 0x600060dc 0x600060d4 0x600060d4 0x600060dc 0x600060d4 0x600060e4} 124
                source-identity    {0x60005dd0 0x60005dd0 0x60005dd0 0x60005dd0 0x60005dd0 0x60005e10 0x60005e88 0x60005e10 0x60005e10 0x60005e18 0x60005e58 0x60005e58 0x60005e60 0x60005e58 0x60005e68} 92
                sink-configuration {0x60007100 0x60007118 0x60007118 0x60007118 0x60007148 0x60007150 0x60006f4c 0x60006c90 0x60006c90 0x60006c98 0x60006c90 0x60006c90 0x60006c98 0x60006c90 0x60006ca0} 84
                native-parent      {0x60007f58 0x60007f70 0x60007f70 0x60007f70 0x60007fa0 0x600081e0 0x600082d4 0x60008314 0x60008314 0x6000835c 0x60008354 0x60008444 0x6000844c 0x60008490 0x600084e0} 44
                native-group       {0x60005c6c 0x60005c6c 0x60005aa0 0x60005a18 0x60005a18 0x6000598c 0x600059c0 0x600059c0 0x60005a14 0x600059c8 0x600059c8 0x60005938 0x60005970 0x60005938 0x60005978} 68
                native-controller  {0x6000866c 0x60008684 0x600085e0 0x6000817c 0x600081ac 0x60008054 0x60007e70 0x60007eb0 0x60007eb0 0x60007ef8 0x60007ef0 0x60007ef0 0x60007ef8 0x60007ef0 0x60007f40} 396
                native-open        {0x60007ef4 0x60007f0c 0x60007f0c 0x60007f0c 0x60007f3c 0x60007ff0 0x60007ae8 0x600076b0 0x600076b0 0x600076b8 0x600076b0 0x60007750 0x60007758 0x60007750 0x600077a0} 100
                native-member      {0x60006900 0x60006620 0x60006398 0x60006264 0x60006264 0x60006034 0x60005fcc 0x60005fcc 0x60005fcc 0x60005fd4 0x60005d80 0x60005d80 0x60005d84 0x60005d80 0x60005d8c} 68
                host-paths         {0x60007b18 0x600078fc 0x60007860 0x6000758c 0x600075bc 0x600074f4 0x600074f4 0x600074f4 0x600074d0 0x600074d8 0x60007308 0x60007290 0x60007298 0x60007290 0x600072e0} 260
                control            {0x60006800 0x600067ec 0x600067f0 0x600067f0 0x600067f0 0x60006830 0x600066a8 0x6000644c 0x6000644c 0x60006454 0x6000644c 0x6000644c 0x60006454 0x6000644c 0x6000645c} 100
                ap-read            {0x6000a468 0x6000a480 0x6000a480 0x6000a520 0x6000a550 0x6000a608 0x600098e4 0x60009924 0x60009a14 0x60009a5c 0x60009b2c 0x60009b2c 0x60009b34 0x60009b74 0x6000a088} 340
                media-control      {0x60006c48 0x60006bf0 0x60006bf0 0x60006c28 0x60006b78 0x60006b80 0x600069a8 0x60006898 0x60006898 0x600068a0 0x60006898 0x60006898 0x600068a0 0x60006898 0x600068a8} 128
                media-methods      {0x60008574 0x6000858c 0x6000858c 0x60008718 0x60008748 0x600087fc 0x60007bac 0x60007620 0x60007620 0x60007628 0x60007620 0x600076c0 0x600076c8 0x600076c0 0x60007710} 84
                local-audio        {0x60005c38 0x60005a6c 0x600059c8 0x600059c8 0x600059c8 0x600059f4 0x60005930 0x60005930 0x60005930 0x60005938 0x60005938 0x6000597c 0x600057cc 0x6000597c 0x600057d4} 52
                media              {0x6000b3d8 0x6000ad38 0x6000ad38 0x6000add8 0x6000ae08 0x6000aec0 0x6000a860 0x6000a740 0x6000a830 0x6000a878 0x6000a948 0x6000a8f0 0x60009e18 0x60009e58 0x60009cc8} 960
                first-icb          {0x60006f24 0x60006f3c 0x60006f3c 0x60006f74 0x60006fa4 0x60006fac 0x60007000 0x60007004 0x60007004 0x6000700c 0x60007004 0x60007004 0x6000700c 0x60007004 0x60007014} 24
                media-boundary     {-          0x6000e8c0 0x6000e8c0 0x6000e980 0x6000e980 0x6000ea40 0x6000ea40 0x6000ea80 0x6000eb80 0x6000ebc0 0x6000ec80 0x6000ec80 0x6000edc0 0x6000ee00 0x6000ee40} 544
                first-tx-icb       {-          0x6000b7b0 0x6000b7b0 0x6000b850 0x6000b880 0x6000b938 0x6000b940 0x6000b980 0x6000ba70 0x6000bab8 0x6000bb88 0x6000bb88 0x6000bc98 0x6000bcd8 0x6000bd20} 400
                media-completions  {-          -          -          0x60008d60 0x60008d90 0x60008850 0x6000761c 0x60007714 0x60007714 0x6000771c 0x60007714 0x6000740c 0x60007414 0x6000740c 0x6000745c} 160
                media-clock        {-          -          -          -          0x60006ac8 0x60006ad0 0x60006b58 0x60006b58 0x60006b58 0x60006b60 0x60006b58 0x60006b58 0x60006b60 0x60006b58 0x60006b68} 40
                media-credit-tail  {-          -          -          -          -          0x60007c6c 0x60007904 0x600079fc 0x600079fc 0x60007a04 0x600079fc 0x600079fc 0x60007a04 0x600079fc 0x60007a4c} 172
                tx-dispatch        {-          -          -          -          -          -          -          -          -          -          0x600090b8 0x60008a60 0x60008a68 0x60008aac 0x60008afc} 216
                rx-lead            {-          -          -          -          -          -          -          -          -          0x60007d98 0x60007d90 0x60007d90 0x60007d98 0x60007d90 0x60007de0} 64
                media-loss-tail    {-          -          -          -          -          -          -          -          -          0x6000552c 0x6000552c 0x6000552c 0x6000552c 0x6000552c 0x6000552c} 12
                tx-handoff         {-          -          -          -          -          -          -          -          0x60009200 0x60009248 0x60008a14 0x60008354 0x6000835c 0x60008354 0x600083a4} 240
                owner-paths        {-          -          -          -          -          -          0x60005a60 0x60005a60 0x600059bc 0x60005a68 0x60005a68 0x60005af0 0x60005af4 0x60005af0 0x60005afc} 56
                owner-stop         {-          -          -          -          -          -          0x60004f8c 0x60004f8c 0x60004f8c 0x60004f8c 0x60004f8c 0x60004f8c 0x60004f8c 0x60004f8c 0x60004f8c} 1
                owner-cancel       {-          -          -          -          -          -          0x60004f8d 0x60004f8d 0x60004f8d 0x60004f8d 0x60004f8d 0x60004f8d 0x60004f8d 0x60004f8d 0x60004f8d} 1
                owner-invalid      {-          -          -          -          -          -          0x60005a44 0x60005a44 0x600059a0 0x60005a4c 0x60005a4c 0x60005ad4 0x60005ad8 0x60005ad4 0x60005ae0} 1
                owner-groups       {-          -          -          -          -          -          0x600050c0 0x600050c0 0x600050c0 0x600050c0 0x600050c0 0x600050c0 0x600050c0 0x600050c0 0x600050c0} 4
                owner-list         {-          -          -          -          -          -          0x600050c4 0x600050c4 0x600050c4 0x600050c4 0x600050c4 0x600050c4 0x600050c4 0x600050c4 0x600050c4} 8
                install-check      {-          -          -          -          -          -          -          -          -          -          -          -          0x6000acc0 0x6000ad00 0x60009960} 256
                member-rate        {-          -          -          -          -          -          -          -          -          -          -          -          -          0x60008448 0x60008498} 72
                member-samples     {-          -          -          -          -          -          -          -          -          -          -          -          -          0x6000f020 0x6000f060} 320
                member-remote-features {-          -          -          -          -          -          -          -          -          -          -          -          -          -          0x60007100} 64
                member-history     {-          -          -          -          -          -          -          -          -          -          -          -          -          -          0x60013868} 7400
            } {
                if {$file eq "media-methods" && $media_column_layout in {
                    stock-native-media-start stock-native-media-handoff stock-native-media-rx-lead stock-native-media-tx-dispatch
                    stock-native-media-host-cancel stock-native-media-group-install stock-native-media-member-clock
                    stock-native-media-member-history
                }} {
                    set length 144
                } elseif {$file eq "member-history" && $::env(PEER_LAYOUT) eq "stock-native-media-member-queue"} {
                    set length 7792
                }
                set address [lindex $addresses $column]
                if {$file eq "member-history" && $::env(PEER_LAYOUT) eq "stock-native-media-member-auth"} {
                    set address 0x60013250
                    set length 7800
                }
                if {$address ne "-"} {
                    dump_image [file join $::env(READOUT) "$file.bin"] $address $length
                }
            }
            if {$retired_clock} {
                # Application ELF 65272b29. Read the shared magic, frequency and
                # completion byte only. Do not call the cache or calibration getters.
                foreach i {0 1} {
                    dump_image [file join $::env(READOUT) "clock-shared-$i.bin"] 0x8700e800 9
                    dump_image [file join $::env(READOUT) "clock-local-$i.bin"] 0x600049a4 4
                    dump_image [file join $::env(READOUT) "clock-cache-$i.bin"] 0x60004b40 4
                }
            }
        } elseif {$::env(PEER_LAYOUT) in {"stock-host-paths" "stock-host-guard"}} {
            verify_code_info acpu 0x7002d100
            verify_code_info bt 0x7020d100
            # c901013b… and dacae403… bmic, matched against each local ELF object.
            foreach {file original_address guard_address length} {
                acb-offset         0x60006d9c 0x60006d9c 116
                peer-schedule      0x600081f8 0x600082fc 256
                native-member-hci  0x6000ad24 0x6000ad24 516
                discovery          0x6000f418 0x6000f418 2252
                connection         0x6000705c 0x6000705c 96
                services           0x6000671c 0x6000671c 144
                capabilities       0x60006d3c 0x60006d3c 96
                peer-cache         0x6000ff78 0x6000ff78 1732
                configuration      0x60006284 0x60006284 124
                source-identity    0x60006830 0x60006830 92
                sink-configuration 0x60006f80 0x60006f80 84
                native-parent      0x60007d0c 0x60007d0c 44
                native-group       0x60005c30 0x60005c30 68
                native-controller  0x600084d0 0x600084d0 396
                native-open        0x60007ca8 0x60007ca8 100
                native-member      0x600067ac 0x600067ac 68
                host-paths         0x60008328 0x60007f18 260
            } {
                set address [expr {$::env(PEER_LAYOUT) eq "stock-host-guard" ? $guard_address : $original_address}]
                dump_image [file join $::env(READOUT) "$file.bin"] $address $length
            }
        } elseif {$::env(PEER_LAYOUT) in {"stock-peer-schedule" "stock-local-update"}} {
            verify_code_info acpu 0x7002d100
            verify_code_info bt 0x7020d100
            # Pinned ELF symbols differ for only a subset of these objects.
            foreach {file schedule_address update_address length} {
                acb-offset         0x60006d54 0x60006d4c 116
                peer-schedule      0x60008160 0x60008158 256
                native-member-hci  0x6000ab8c 0x6000ab84 516
                discovery          0x6000f298 0x6000f298 2252
                connection         0x60007000 0x60006ff8 96
                services           0x6000671c 0x60006714 144
                capabilities       0x60006cf4 0x60006cec 96
                peer-cache         0x6000fdf8 0x6000fdf8 1732
                configuration      0x60006284 0x6000627c 124
                source-identity    0x600067ec 0x600067e4 92
                sink-configuration 0x60006f24 0x60006f1c 84
                native-parent      0x60007c74 0x60007c6c 44
                native-group       0x60005d20 0x60005d18 68
                native-controller  0x6000871c 0x60008714 396
                native-open        0x60007c10 0x60007c08 100
                native-member      0x60006dc8 0x60006dc0 68
            } {
                set address [expr {$::env(PEER_LAYOUT) eq "stock-local-update" ? $update_address : $schedule_address}]
                dump_image [file join $::env(READOUT) "$file.bin"] $address $length
            }
        } elseif {$::env(PEER_LAYOUT) in {"stock-acb-offset" "stock-acb-offset-phase"}} {
            verify_code_info acpu 0x7002d100
            verify_code_info bt 0x7020d100
            if {$::env(PEER_LAYOUT) eq "stock-acb-offset-phase"} {
                lassign {0x60006d4c 0x60006f1c 0x60006dc0} offset sink member
            } else {
                lassign {0x60006f84 0x60006ea8 0x60006d4c} offset sink member
            }
            dump_image [file join $::env(READOUT) acb-offset.bin] $offset 116
            if {$::env(PEER_STAGE) eq "offset-ipc"} {
                dump_image [file join $::env(READOUT) tl-functions.bin] 0x60006264 16
                foreach {direction pointers config ring} {
                    tx 0x60006958 0x600037cc 0x87000200
                    rx 0x60006968 0x600037fc 0x87001000
                } {
                    dump_image [file join $::env(READOUT) "$direction-pointers.bin"] $pointers 8
                    dump_image [file join $::env(READOUT) "$direction-config.bin"] $config 24
                    dump_image [file join $::env(READOUT) "$direction-mailbox-before.bin"] $ring 12
                    dump_image [file join $::env(READOUT) "$direction-mailbox.bin"] $ring 3072
                    dump_image [file join $::env(READOUT) "$direction-mailbox-after.bin"] $ring 12
                }
            }
            dump_image [file join $::env(READOUT) native-member-hci.bin] 0x6000aa84 516
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000f198 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006ff8 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006714 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cec 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000fcf8 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x6000627c 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067e4 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] $sink 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007c6c 44
            dump_image [file join $::env(READOUT) native-group.bin] 0x60005ec0 68
            dump_image [file join $::env(READOUT) native-controller.bin] 0x60008614 396
            dump_image [file join $::env(READOUT) native-open.bin] 0x60007c08 100
            dump_image [file join $::env(READOUT) native-member.bin] $member 68
        } elseif {$::env(PEER_LAYOUT) eq "native-member-label"} {
            dump_image [file join $::env(READOUT) native-member-hci.bin] 0x6000aa14 516
            dump_image [file join $::env(READOUT) discovery.bin] 0x6000f118 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006f84 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006714 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cec 96
            dump_image [file join $::env(READOUT) peer-cache.bin] 0x6000fc78 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x6000627c 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067e4 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60006ea8 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007bfc 44
            dump_image [file join $::env(READOUT) native-group.bin] 0x60005ec0 68
            dump_image [file join $::env(READOUT) native-controller.bin] 0x600085a4 396
            dump_image [file join $::env(READOUT) native-open.bin] 0x60007b98 100
            dump_image [file join $::env(READOUT) native-member.bin] 0x60006d4c 68
        } elseif {$::env(PEER_LAYOUT) in {"native-open" "native-member-hci"}} {
            if {$::env(PEER_LAYOUT) eq "native-member-hci"} {
                lassign {0x6000f118 0x6000fc78} discovery cache
                dump_image [file join $::env(READOUT) native-member-hci.bin] 0x6000aa04 516
            } else {
                lassign {0x6000ef18 0x6000fa78} discovery cache
            }
            dump_image [file join $::env(READOUT) discovery.bin] $discovery 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006f30 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006704 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cdc 96
            dump_image [file join $::env(READOUT) peer-cache.bin] $cache 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x6000626c 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067d4 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60006e54 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007bec 44
            dump_image [file join $::env(READOUT) native-group.bin] 0x60005eb0 68
            dump_image [file join $::env(READOUT) native-controller.bin] 0x60008594 396
            dump_image [file join $::env(READOUT) native-open.bin] 0x60007b88 100
            dump_image [file join $::env(READOUT) native-member.bin] 0x60007008 68
        } elseif {$::env(PEER_LAYOUT) in {"native-controller-transport" "native-controller-fixed" "standard-controller-fixed"}} {
            if {$::env(PEER_LAYOUT) eq "native-controller-fixed"} {
                lassign {0x6000ee58 0x6000f9b8 0x60005efc 0x60008658 396} discovery cache group controller size
            } elseif {$::env(PEER_LAYOUT) eq "standard-controller-fixed"} {
                lassign {0x6000ee58 0x6000f9b8 0x60005fac 0x60008658 392} discovery cache group controller size
            } else {
                lassign {0x6000ee18 0x6000f978 0x60005fac 0x60008260 336} discovery cache group controller size
            }
            dump_image [file join $::env(READOUT) discovery.bin] $discovery 2252
            dump_image [file join $::env(READOUT) connection.bin] 0x60006edc 96
            dump_image [file join $::env(READOUT) services.bin] 0x60006700 144
            dump_image [file join $::env(READOUT) capabilities.bin] 0x60006cdc 96
            dump_image [file join $::env(READOUT) peer-cache.bin] $cache 1732
            dump_image [file join $::env(READOUT) configuration.bin] 0x60006544 124
            dump_image [file join $::env(READOUT) source-identity.bin] 0x600067d0 92
            dump_image [file join $::env(READOUT) sink-configuration.bin] 0x60007180 84
            dump_image [file join $::env(READOUT) native-parent.bin] 0x60007b44 44
            dump_image [file join $::env(READOUT) native-group.bin] $group 68
            dump_image [file join $::env(READOUT) native-controller.bin] $controller $size
        } else {error "unknown signed ELF layout"}
    } detail]
    adapter speed 100
    hi3372_debug_release
    set after [hi3372_mcpu_status]
    echo "AFTER=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "return to running failed"}
    if {$rd} {error $detail}
} else {error "unknown observation stage"}
echo "PEER_STAGE_OK=$::env(PEER_STAGE)"
shutdown
