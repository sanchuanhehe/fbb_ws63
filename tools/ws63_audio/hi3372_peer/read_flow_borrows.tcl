# Supplemental AFTER-window read, no reset, no AP2. Compare the same signed
# code info and four immutable owner receipts before reading the two paths.
proc same_receipt {name address size} {
    set file [file join $::env(PEER_PROOF) "$name.bin"]
    if {[file size $file] != $size} {error "wrong reference size for $name"}
    set prior [open $file rb]
    set expected [read $prior]
    close $prior
    set checked [file join $::env(READOUT) "$name.bin"]
    dump_image $checked $address $size
    set fd [open $checked rb]
    set actual [read $fd]
    close $fd
    if {$actual ne $expected} {error "$name differs from the captured transaction"}
}
if {$::env(PEER_SIGNED_SHA256) ne "018f6e9ebab3b963e3b0e462510f90a81c07c61c0511956fc4e7b5d766c41c14" ||
    [file exists [file join $::env(READOUT) borrows.bin]]} {error "wrong flow image or repeated read"}
init
set before [hi3372_mcpu_status]
echo "BEFORE=$before"
if {![dict get $before authenticated] || ![dict get $before allrunning]} {error "unexpected prior core state"}
set rc [catch {
    hi3372_mcpu_connect
    halt
    hi3372.mcpu arp_waitstate halted 1000
    adapter speed 4000
    same_receipt acpu-live-code-info  0x7002d100 72
    same_receipt bt-live-code-info    0x7020d100 72
    same_receipt native-member        0x60006264 68
    same_receipt host-paths           0x6000758c 260
    same_receipt media                0x6000add8 960
    same_receipt media-completions    0x60008d60 160
    dump_image [file join $::env(READOUT) borrows.bin] 0x60006930 56
} detail]
adapter speed 100
hi3372_debug_release
set after [hi3372_mcpu_status]
echo "AFTER=$after"
if {![dict get $after authenticated] || ![dict get $after allrunning]} {error "return to running failed"}
if {$rc} {error $detail}
echo "PEER_BORROWS_OK=1"
shutdown
