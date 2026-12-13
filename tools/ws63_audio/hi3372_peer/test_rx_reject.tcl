# Offline only. Exercise the same AP2 scratch restoration on good and bad rows.
set directory [file dirname [info script]]
source [file join $directory rx_reject.tcl]
source [file join $directory test_live_map_probe.tcl]
set ::env(READOUT) /fixture/hi3372-rx-reject-window-20261213/observed-3372
set ::env(PEER_LAYOUT) stock-native-media-tx-dispatch
set ::env(PEER_SIGNED_SHA256) 87c907af767f3e9810bd3e204ac78b968a55212eb1ea58756af6d86734eaa980
set ::env(PEER_STAGE) reject-once
set ::env(PEER_BCPU_STATUS_WINDOW) 0
reject_preflight
set ::env(PEER_LIVE_MAP) 8
verify {[catch {reject_preflight}]}
unset ::env(PEER_LIVE_MAP)
set ::halted 1
foreach {reg val} {8 0x1a880 9 0x59818048 18 1 19 0x8090 12 16} {set ::gpr($reg) [expr {$val+0}]}
foreach {a val} {
    0x3d168 0xf593ca3d 0x3d16c 0xc9990209 0x95c 0x8000
    0x59818048 0x80900000 0x59818058 0x12340000 0x5981805c 0x70000001
    0x59818060 0x01440000 0x59813944 0x12340f00 0x59813948 0x5678
    0x1a8fc 40 0x1a908 123 0x1a914 200 0x1a918 0 0x1a91c 0 0x1a920 4
} {set ::mem([expr {$a+0}]) $val}
set sample [reject_borrow]
verify {[string match "*index=1 status=32912 mask=16 raw=9080341201004401 again=9080341201004401 *" $sample]}
foreach {array key value} {
    mem 0x3d168 0 mem 0x95c 0x3880 mem 0x59818048 0 mem 0x1b06c 0
    gpr 8 0x1a884 gpr 9 0x59818040 gpr 12 8 gpr 18 256 gpr 19 0x8091
} {
    set slot [format "::%s(%u)" $array $key]
    set old [set $slot]
    set $slot $value
    set s0 $::gpr(8)
    set s1 $::gpr(9)
    verify {[catch {reject_borrow}]}
    verify {$::gpr(8) == $s0 && $::gpr(9) == $s1}
    set $slot $old
}
verify {[reject_borrow] eq $sample}
echo "REJECT_FIXTURE_OK"
