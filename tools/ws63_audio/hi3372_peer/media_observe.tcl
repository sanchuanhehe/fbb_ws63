# Normal G restart once. Fixed BSS is read only on idle or after the window.
# Names, extents and addresses are verified against ELF 383e86e0 before launch.
set stage $::env(PEER_STAGE)
set out $::env(READOUT)
set root [file dirname $out]
set signed 1b87eb542972af1442f8dfcee6f2d5314c694f2dc0e2e56a84e5cd1f876388d5
set target observed-3372
if {$stage eq "idle"} {set target hi3372-boot-records}
if {$stage ni {idle boot retired} || $::env(MEDIA_SIGNED) ne $signed ||
    [file tail $out] ne $target || [file tail $root] ne "hi3372-media-stages-20261217" ||
    [file tail [file dirname $root]] ne "ws63-audio" ||
    [info exists ::env(PEER_LIVE_MAP)] || [info exists ::env(PEER_LAYOUT)] ||
    [info exists ::env(PEER_BCPU_STATUS_WINDOW)]} {error "wrong encrypted media binding"}
set objects {
    acb-offset              hi3372_pcm_acb_offset_record       0x6000708c 116
    peer-schedule           hi3372_pcm_peer_schedule_record    0x60008a2c 256
    native-member-hci       hi3372_pcm_member_hci_record       0x6000c030 516
    discovery               hi3372_pcm_record                  0x60010d78 2252
    connection              hi3372_pcm_connection_record       0x60007100 96
    services                hi3372_pcm_services_record         0x600067d4 144
    capabilities            hi3372_pcm_caps_record             0x60007014 96
    peer-cache              hi3372_pcm_peer_cache              0x600118d8 1732
    configuration           hi3372_pcm_config_record           0x60006104 124
    source-identity         hi3372_source_identity_record      0x60005e68 92
    sink-configuration      hi3372_pcm_sink_config_record      0x60006cb0 84
    native-parent           hi3372_pcm_native_parent_record    0x60008540 44
    native-group            hi3372_pcm_iso_group_record        0x60005978 68
    native-controller       hi3372_pcm_iso_controller_record   0x60008090 396
    native-open             hi3372_pcm_iso_open_record         0x60007800 100
    native-member           hi3372_pcm_iso_member_record       0x60005d8c 68
    host-paths              hi3372_pcm_iso_paths_record        0x60007340 260
    control                 hi3372_control_record              0x6000647c 100
    ap-read                 hi3372_ap_read_record              0x60009d24 340
    media-control           hi3372_media_control_record        0x600064e0 128
    media-methods           hi3372_media_methods               0x60007770 144
    local-audio             hi3372_local_audio_record          0x60005540 52
    media                   hi3372_media_record                0x6000a4f0 960
    first-icb               hi3372_first_icb                   0x60007074 24
    first-tx-icb            hi3372_first_tx_icb                0x6000bd80 400
    media-boundary          hi3372_media_boundary              0x6000f180 544
    media-completions       hi3372_media_completions           0x600074bc 160
    media-clock             hi3372_media_clock                 0x600069a0 40
    media-credit-tail       hi3372_media_credit_tail           0x60007aac 172
    owner-paths             host_path                          0x60005afc 56
    owner-stop              fault_stop_finished                0x60004f8c 1
    owner-cancel            lost_paths_cancelled               0x60004f8d 1
    owner-invalid           media_credit_invalidated           0x60005ae0 1
    owner-groups            g_gle_iso_group_cnt                0x600050c0 4
    owner-list              g_gle_iso_group_list               0x600050c4 8
    tx-handoff              hi3372_tx_handoff                  0x60007c90 240
    rx-lead                 hi3372_rx_lead                     0x60007f30 64
    media-loss-tail         hi3372_media_loss_tail             0x60005534 12
    tx-dispatch             hi3372_tx_dispatch                 0x60008b5c 216
    install-check           hi3372_install_check               0x60009498 256
    member-rate             hi3372_member_rate                 0x600084f8 72
    member-samples          hi3372_member_samples              0x6000f3a0 320
    member-remote-features  hi3372_member_remote_features      0x60007160 64
    member-history          hi3372_member_history              0x60013590 7800
    ccm-selector            hi3372_ccm_select                  0x6000cf48 736
    tx-first-order          hi3372_tx_first_order              0x60006ef8 76
}
if {[info exists ::env(MEDIA_PREFLIGHT)]} {
    if {$::env(MEDIA_PREFLIGHT) ne "1"} {error "invalid preflight"}
    puts "MEDIA_VALID $stage [llength $objects]"
    return
}
if {![file isfile [file join $out "$stage-operation.json"]] || [file exists [file join $out result.json]]} {
    error "missing unique stage lease or completed stage"
}
if {$stage eq "boot"} {
    if {![file isfile [file join $out mode-g-start.json]] ||
        ![file isfile [file join $root hi3372-boot-records result.json]] ||
        ![file isfile [file join $root observe announce-request.json]] ||
        ![file isfile [file join $root passive-transition armed.json]] ||
        [file exists [file join $out window.json]] ||
        [file exists [file join $root media-abort.json]] ||
        [file exists [file join $root passive-transition result.json]]} {error "inactive boot boundary"}
}
if {$stage eq "retired" && (![file isfile [file join $out window.json]] ||
    ![file isfile [file join $root observe result.json]] ||
    ![file isfile [file join $root passive-transition result.json]])} {error "unfinished paired window"}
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
init
set before [hi3372_mcpu_status]
echo "BEFORE=$before"
if {![dict get $before authenticated] || ![dict get $before allrunning]} {error "unexpected prior core state"}
if {$stage eq "boot"} {
    if {[file exists [file join $root media-abort.json]]} {error "cancelled before PMU"}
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
} else {
    set rd [catch {
        hi3372_mcpu_connect
        halt
        hi3372.mcpu arp_waitstate halted 1000
        adapter speed 4000
        verify_code_info acpu 0x7002d100
        verify_code_info bt 0x7020d100
        foreach {name symbol address size} $objects {
            dump_image [file join $out "$name.bin"] $address $size
        }
    } detail]
    set slow [catch {adapter speed 100} speed_error]
    hi3372_debug_release
    set after [hi3372_mcpu_status]
    echo "AFTER=$after"
    if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "return to running failed"}
    if {$slow} {error $speed_error}
    if {$rd} {error $detail}
}
echo "PEER_STAGE_OK=$stage"
shutdown
