# Only pointer writes and register reads; never configures audio. See README.md.
init
poll off
targets WS63.ap1
proc rr {addr} {return [lindex [read_memory $addr 32 1] 0]}
proc line {pin release} {
    set base [expr {0x44028000+($pin/8)*0x1000}]
    set mask [expr {1<<($pin%8)}]
    set v [rr [expr {$base+4}]]
    if {$release} {set v [expr {$v|$mask}]} else {set v [expr {$v&~$mask}]}
    mww [expr {$base+4}] $v
    sleep 1
}
proc level {pin} {return [expr {([rr [expr {0x44028000+($pin/8)*0x1000}]] >> ($pin%8)) & 1}]}
proc scl_high {} {
    line 16 1
    for {set n 0} {$n<10} {incr n} {if {[level 16]} {return}; sleep 1}
    error "SCL held low"
}
proc start {} {
    line 15 1
    scl_high
    if {![level 15]} {error "SDA held low before START"}
    line 15 0
    line 16 0
}
proc stop {} {line 16 0; line 15 0; scl_high; line 15 1}
proc putbyte {v} {
    for {set i 7} {$i>=0} {incr i -1} {line 15 [expr {($v>>$i)&1}]; scl_high; line 16 0}
    line 15 1
    scl_high
    set ack [expr {![level 15]}]
    line 16 0
    return $ack
}
proc getbyte {} {
    line 15 1
    set v 0
    for {set i 0} {$i<8} {incr i} {scl_high; set v [expr {($v<<1)|[level 15]}]; line 16 0}
    scl_high
    line 16 0
    return $v
}
foreach pin {15 16} {
    set base [expr {0x44028000+($pin/8)*0x1000}]
    set mask [expr {1<<($pin%8)}]
    set mux($pin) [rr [expr {0x4400d000+$pin*4}]]
    set dir($pin) [rr [expr {$base+4}]]
    set out($pin) [rr $base]
    if {($dir($pin)&$mask)==0 || ($mux($pin)!=1 && $mux($pin)!=0) || ([rr [expr {$base+8}]]&$mask) || ([rr [expr {$base+12}]]&$mask)} {error "unexpected pin owner"}
}
# Change only two pin fields; GPIO high is always released, never driven.
set rc [catch {
    foreach pin {15 16} {
        set base [expr {0x44028000+($pin/8)*0x1000}]
        line $pin 1
        mww [expr {$base+0x34}] [expr {1<<($pin%8)}]
        mww [expr {0x4400d000+$pin*4}] 0
    }
    echo "I2C_IDLE sda=[level 15] scl=[level 16]"
    foreach addr {24 25} {
        start
        set ack [putbyte [expr {$addr*2}]]
        stop
        echo "I2C_ADDRESS address=$addr ack=$ack"
        if {$ack} {
            foreach reg {253 254 255 0} {
                start
                if {![putbyte [expr {$addr*2}]] || ![putbyte $reg]} {error "pointer NACK"}
                start
                if {![putbyte [expr {$addr*2+1}]]} {error "read NACK"}
                set v [getbyte]
                stop
                echo "I2C_REGISTER address=$addr register=$reg value=$v"
            }
        }
    }
} why]
catch {stop}
foreach pin {15 16} {
    set base [expr {0x44028000+($pin/8)*0x1000}]
    set mask [expr {1<<($pin%8)}]
    line $pin 1
    mww [expr {0x4400d000+$pin*4}] $mux($pin)
    if {$out($pin)&$mask} {mww [expr {$base+0x30}] $mask} else {mww [expr {$base+0x34}] $mask}
    mww [expr {$base+4}] [expr {([rr [expr {$base+4}]]&~$mask)|($dir($pin)&$mask)}]
    echo "I2C_RESTORE pin=$pin mux=[rr [expr {0x4400d000+$pin*4}]] direction=[rr [expr {$base+4}]]"
}
if {$rc} {echo "I2C_ERROR $why"; shutdown error}
shutdown
