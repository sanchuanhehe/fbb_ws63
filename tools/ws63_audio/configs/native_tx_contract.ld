/* Isolated QEMU composition only. NEVER a board memory layout. */
OUTPUT_ARCH(riscv)
ENTRY(ws63_contract_run)
SECTIONS {
    .vendor 0x00a70000 : { *vendor.o(.text .text.*) *vendor_rx.o(.text .text.*) }
    .audio_text 0x00a30000 : {
        *audio_core.o(.text .text.* .rodata .rodata.* .srodata .srodata.*)
        *audio_pcm.o(.text .text.* .rodata .rodata.* .srodata .srodata.*)
        *audio_playout_clock.o(.text .text.* .rodata .rodata.* .srodata .srodata.*)
        *audio_zero_trace.o(.text .text.* .rodata .rodata.* .srodata .srodata.*)
        *ws63_native_iob.o(.text .text.* .rodata .rodata.* .srodata .srodata.*)
        *(.rx_fixture_text)
    }
    .text 0x00a60000 : { *(.text .text.*) }
    .rodata : { *(.rodata .rodata.* .srodata .srodata.*) }
    .data : { *(.data .data.* .sdata .sdata.*) }
    .em 0x49010000 (NOLOAD) : { *(.bss.ws63_test_em) }
    .formal_bss 0x00a50000 (NOLOAD) : { *(.formal_bss) *ws63_native_iob.o(.bss .bss.* .sbss .sbss.*) }
    .bss 0x00a68000 (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) }
    /DISCARD/ : { *(.eh_frame .comment) }
}
ASSERT(SIZEOF(.vendor)>0 && ADDR(.vendor)+SIZEOF(.vendor)<0xa78000,"Vendor code test bank")
ASSERT(ADDR(.data)+SIZEOF(.data)<0xa68000,"Fixture code test bank")
ASSERT(ADDR(.bss)+SIZEOF(.bss)<0xa70000,"Fixture RAM test bank")
ASSERT(SIZEOF(.em)==(DEFINED(contract_native_rx_em)?32768:4096),"Actual owner test EM size")
ASSERT(SIZEOF(.formal_bss)<=0x10000,"Isolated formal-core test workspace")
ASSERT(ADDR(.audio_text)+SIZEOF(.audio_text)<=0xa50000,"Isolated public core test code")
