"""Run the pinned FangGe 0x2801 Controller unpacker in QEMU user mode."""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

from audit_radio_reference import HI3372_CONTROLLER_PIN, image_segments


def branch(source, target):
    displacement = target - source
    if displacement % 2 or not -2048 <= displacement < 2048:
        raise ValueError("compressed jump out of range")
    fields = ((11, 1, 12), (4, 1, 11), (8, 2, 9), (10, 1, 8), (6, 1, 7),
              (7, 1, 6), (1, 3, 3), (5, 1, 2))
    encoding = 0xa001 | sum(((displacement >> start) & ((1 << size) - 1)) << dest
                            for start, size, dest in fields)
    return struct.pack("<H", encoding)


def source(image):
    if hashlib.sha256(image).hexdigest() != HI3372_CONTROLLER_PIN:
        raise ValueError("wrong FangGe BT Controller image")
    segment, = (s for s in image_segments(image) if (s["start"], s["end"]) == (0x24000, 0x7da10))
    base = segment["file_offset"] - segment["start"]
    spans = (
        ("bound", 0x4c7d2, 0x4c818, ((0x4c7d2, "c099", 0x4cc00), (0x4c816, "a099", 0x4cc40))),
        ("unpack", 0x4d33e, 0x4d430, ((0x4d33e, "c09a", 0x4d600), (0x4d3b6, "a09a", 0x4d640),
                                      (0x4d412, "a09a", 0x4d640))),
    )
    for label, start, end, patches in spans:
        code = bytearray(image[base+start:base+end])
        for address, expected, target in patches:
            index = address - start
            if code[index:index+2].hex() != expected:
                raise ValueError(f"unexpected vendor prologue/epilogue at {address:#x}")
            code[index:index+2] = branch(address, target)
        yield f'.section .{label},"ax"\n.globl {label}\n{label}:\n'
        yield ".byte " + ",".join(str(b) for b in code) + "\n"


LINKER = """
ENTRY(_start)
PHDRS { exec PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); }
SECTIONS {
 .text 0x10000 : { *(.text*) } :exec
 .rodata : { *(.rodata*) } :exec
 .bound 0x4c7d2 : { *(.bound) } :exec
 .bound_shim 0x4cc00 : { *(.bound_shim) } :exec
 .unpack 0x4d33e : { *(.unpack) } :exec
 .unpack_shim 0x4d600 : { *(.unpack_shim) } :exec
 .rom_copy 0x870e4 : { *(.rom_copy) } :exec
 .bss 0x90000 : { *(.bss*) *(.sbss*) } :data
}
"""


def frame_shim(name, frame_size, registers, continuation):
    saved = tuple(zip(registers, range(frame_size-4, -1, -4)))
    yield f'.section .{name}_shim,"ax"\n'
    yield f"addi sp,sp,-{frame_size}\n"
    for reg, offset in saved:
        yield f"sw {reg},{offset}(sp)\n"
    yield f"li t1,{continuation}\njr t1\n.org 0x40\n"
    for reg, offset in saved:
        yield f"lw {reg},{offset}(sp)\n"
    yield f"addi sp,sp,{frame_size}\nret\n"


ROM_COPY = """
.section .rom_copy,"ax"
1:
  beqz a3,2f
  lbu t0,0(a2)
  sb t0,0(a0)
  addi a0,a0,1
  addi a2,a2,1
  addi a3,a3,-1
  j 1b
2:
  li a0,0
  ret
"""

HARNESS = """
typedef unsigned char byte;
extern unsigned unpack(void *, const byte *, unsigned);
static const byte before[]={8,0x10,0x27,0,0x10,0x27,0,0,0,0,20,0,20,0,1,1,0,0x40,1,0x40,1,0,0};
static const byte after[] ={8,0x10,0x27,0,0x10,0x27,0,0,0,0,20,0,20,0,1,0,0x40,1,0x40,1,0,0};
static byte result[3][8];
static byte decoded[232];
void _start(void) {
 for (unsigned i=0;i!=3;++i) {
   for(unsigned j=0;j<sizeof(decoded);++j)decoded[j]=0xdd;
   result[i][0]=unpack(decoded,i==0 ? before : after, i==0 ? sizeof(before) : sizeof(after)-(i==2));
   result[i][1]=decoded[14]; result[i][2]=decoded[15];
   result[i][3]=decoded[46]; result[i][4]=decoded[47];
   result[i][5]=decoded[108]; result[i][6]=decoded[109]; result[i][7]=decoded[201];
 }
 register int a0 asm("a0")=1;
 register void *a1 asm("a1")=result;
 register int a2 asm("a2")=sizeof(result);
 register int a7 asm("a7")=64;
 asm volatile("ecall" : "+r"(a0) : "r"(a1),"r"(a2),"r"(a7):"memory");
 a0=0;
 a7=93;
 asm volatile("ecall" : : "r"(a0),"r"(a7):"memory");
 __builtin_unreachable();
}
"""


def check(image):
    with tempfile.TemporaryDirectory(prefix="fangge-iog-parser-") as tmp:
        work = Path(tmp)
        (work/"parser.S").write_text("".join((*source(image),
            *frame_shim("bound", 16, ("ra", "s0", "s1", "s2"), 0x4c7d4),
            *frame_shim("unpack", 32, ("ra", "s0", "s1", "s2", "s3", "s4"), 0x4d340), ROM_COPY)))
        (work/"memory.ld").write_text(LINKER)
        (work/"check.c").write_text(HARNESS)
        subprocess.run(["clang", "--target=riscv32-linux-gnu", "-march=rv32imc", "-mabi=ilp32", "-fuse-ld=lld",
                        "-fno-pic", "-fno-pie", "-ffreestanding", "-nostdlib", "-static", "-O1", "-Wl,-T,memory.ld",
                        "parser.S", "check.c", "-o", "parser.elf"], cwd=work, check=True)
        raw = subprocess.check_output(["qemu-riscv32-static", "parser.elf"], cwd=work, timeout=10)
    if raw != bytes.fromhex("0001010040014000 0001004001400100 01010040014001dd"):
        raise ValueError(f"unexpected Controller unpacker result: {raw.hex()}")
    for offset, case in enumerate(("vendor-23B", "corrected-22B", "truncated-21B")):
        rc, count, member, tx, rx, rtn = struct.unpack_from("<BBBHHB", raw, 8*offset)
        print(f"{case}: parser={rc} members={count} member={member} tx_max={tx} rx_max={rx} rx_rtn={rtn}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bt_signed", type=Path, help="exact demo_bmic_rx BT signed image")
    check(parser.parse_args().bt_signed.read_bytes())
