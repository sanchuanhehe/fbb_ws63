# Isolated idle-board diagnostic. See README.md for safety and ownership.
init
poll off
targets WS63.ap1
if {![info exists WS63_MAP_PINS]} {set WS63_MAP_PINS {0 1 2 3 6 8}}
foreach pin $WS63_MAP_PINS {
    if {$pin ni {0 1 2 3 6 7 8 9}} {error "pin not in isolated mapping allowlist"}
}
foreach pin $WS63_MAP_PINS {
    set base [expr {0x44028000 + ($pin / 8) * 0x1000}]
    set bit [expr {1 << ($pin % 8)}]
    set mux [expr {0x4400d000 + $pin * 4}]
    set oldmux [lindex [read_memory $mux 32 1] 0]
    set olddir [lindex [read_memory [expr {$base+4}] 32 1] 0]
    set oldout [lindex [read_memory $base 32 1] 0]
    set ctl [lindex [read_memory [expr {$base+8}] 32 1] 0]
    set irq [lindex [read_memory [expr {$base+12}] 32 1] 0]
    if {$oldmux != 0 || ($olddir & $bit) == 0 || ($ctl & $bit) || ($irq & $bit)} {error "pin $pin not idle GPIO input"}
    echo "GPIO_BEGIN pin=$pin direction=$olddir input=$oldout"
    set rc [catch {
        mww [expr {$base+0x34}] $bit
        mww [expr {$base+4}] [expr {$olddir & ~$bit}]
        sleep 80
        for {set n 0} {$n < 3} {incr n} {
            mww [expr {$base+0x30}] $bit
            echo "GPIO_HIGH pin=$pin sample=[read_memory $base 32 2]"
            sleep [expr {30 + $pin * 10}]
            mww [expr {$base+0x34}] $bit
            echo "GPIO_LOW pin=$pin sample=[read_memory $base 32 2]"
            sleep 70
        }
    } reason]
    set nowdir [lindex [read_memory [expr {$base+4}] 32 1] 0]
    mww [expr {$base+4}] [expr {($nowdir & ~$bit) | ($olddir & $bit)}]
    if {$oldout & $bit} {mww [expr {$base+0x30}] $bit} else {mww [expr {$base+0x34}] $bit}
    set afterdir [lindex [read_memory [expr {$base+4}] 32 1] 0]
    echo "GPIO_END pin=$pin restored_direction=$afterdir"
    if {$afterdir != $olddir} {error "direction changed"}
    if {$rc} {error $reason}
    sleep 150
}
mdw 0x4400d000 19
mdw 0x44028000 9
mdw 0x44029000 9
shutdown
