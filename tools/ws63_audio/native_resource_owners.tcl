# Diagnostic read-only ownership inspection for the r43resource image ONLY.
# Signed image SHA256:6916401188233ac443ecd72cef685aec6ce2f9c36bf586a6b93603076d325772
# Addresses/offsets come from its linked.asm, not a portable SDK ABI.
# Requires jlink.cfg, explicit authorized adapter serial, ws63.cfg with FLASH=0.
# Run only with radio operations stopped; briefly halts CPU, resumes on read error.
# Does not reset, free objects, or write application memory. See README.txt.
init
halt
set status [catch {
    set pointers [read_memory 0xa44960 32 2]
    echo "OWNERS globals=$pointers"
    set idx 0
    foreach offset {264 388} {
        set env [lindex $pointers $idx]
        if {$env != 0} {
            if {$env < 0xa00000 || $env > 0xa7fe00 || ($env & 3) != 0} {error "bad environment pointer"}
            set nodes [read_memory [expr {$env+$offset}] 32 2]
            echo "OWNERS index=$idx env=$env offset=$offset txpd_and_buffer=$nodes"
            set node [lindex $nodes 0]
            if {$node != 0} {
                if {$node < 0x180000 || $node > 0xa80000 || ($node & 3) != 0} {error "bad descriptor node"}
                echo "OWNERS index=$idx node_words=[read_memory $node 32 4]"
            }
        }
        incr idx
    }
} result]
resume
if {$status != 0} {echo "OWNERS ERROR $result"}
shutdown
