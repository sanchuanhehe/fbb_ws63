/* Isolated composition; not a board firmware layout. Fixed ROM excerpts keep
 * original PC-relative patch calls. Explicit helpers are fixture boundaries. */
OUTPUT_ARCH(riscv)
ENTRY(ws63_schedule_run)
SECTIONS {
 .rom_check 0x139cec : { KEEP(*(.rom_check)) }
 .rom_update 0x139dd4 : { KEEP(*(.rom_update)) }
 .es_type 0x14cb70 : { *(.fixed.es_type) }
 .priority 0x14cb78 : { KEEP(*(.fixed.priority)) }
 .log2 0x14ce18 : { KEEP(*(.fixed.log2)) }
 .vendor 0xa70000 : { *vendor*.o(.text .text.*) }
 .text 0xa60000 : { *(.text .text.*) }
 .rodata : { *(.rodata .rodata.* .srodata .srodata.*) }
 .data : { *(.data .data.* .sdata .sdata.*) }
 .bss 0xa68000 (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) }
 /DISCARD/ : { *(.eh_frame .comment) }
}
es_check_param = ADDR(.rom_check);
es_update_elt_by_param = ADDR(.rom_update);
ASSERT(SIZEOF(.rom_check)==16,"pinned ROM parameter check extent")
ASSERT(SIZEOF(.rom_update)==80,"pinned ROM parameter update extent")
ASSERT(SIZEOF(.es_type)<=8,"fixed patch fixture boundary")
ASSERT(ADDR(.priority)+SIZEOF(.priority)<0x14ce18,"priority fixture boundary")
ASSERT(ADDR(.vendor)+SIZEOF(.vendor)<0xa78000,"vendor test bank")
ASSERT(ADDR(.data)+SIZEOF(.data)<0xa68000,"C test bank")
ASSERT(ADDR(.bss)+SIZEOF(.bss)<0xa70000,"fixture RAM bank")
