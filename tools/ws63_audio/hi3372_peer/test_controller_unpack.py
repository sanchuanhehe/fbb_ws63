"""Inspect the pinned FangGe ISO dispatch and replay 0x2801 admission in QEMU."""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

from audit_radio_reference import HI3372_CONTROLLER_PIN, image_segments


def group_dispatch(image):
    if hashlib.sha256(image).hexdigest() != HI3372_CONTROLLER_PIN:
        raise ValueError("wrong FangGe BT Controller image")
    segments = image_segments(image)

    def at(address, size):
        segment, = (s for s in segments if s["type"] == 3 and
                    s["start"] <= address and address + size <= s["end"])
        index = segment["file_offset"] + address - segment["start"]
        return image[index:index + size]

    # 0x51c20 registers type 0x79 and 0x6f29c supplies four state descriptors
    # starting at 0x78be4. State 0x149 is installed at 0x51c02.
    states = {}
    for index in range(4):
        state, count, actions = struct.unpack("<HHI", at(0x78be4 + index * 8, 8))
        if state != 0x149 + index or count != (4, 5, 4, 4)[index]:
            raise ValueError("unexpected Controller group state descriptor")
        states[state] = dict(struct.iter_unpack("<II", at(actions, count * 8)))
    if (states[0x149].get(0x12801), states[0x149].get(0x12811),
        states[0x149].get(0x12804)) != (0x52cf4, 0x52be0, 0x53666):
        raise ValueError("unexpected initial Controller group dispatch")
    if any(0x12802 in rows for rows in states.values()):
        raise ValueError("unexpected 0x12802 per-state handler")
    return states


def branch(source, target):
    displacement = target - source
    if displacement % 2 or not -2048 <= displacement < 2048:
        raise ValueError("compressed jump out of range")
    fields = ((11, 1, 12), (4, 1, 11), (8, 2, 9), (10, 1, 8), (6, 1, 7),
              (7, 1, 6), (1, 3, 3), (5, 1, 2))
    encoding = 0xa001 | sum(((displacement >> start) & ((1 << size) - 1)) << dest
                            for start, size, dest in fields)
    return struct.pack("<H", encoding)


def jump(source, target):
    displacement = target - source
    if displacement % 2 or not -(1 << 20) <= displacement < (1 << 20):
        raise ValueError("jump out of range")
    fields = ((20, 1, 31), (1, 10, 21), (11, 1, 20), (12, 8, 12))
    encoding = 0x6f | sum(((displacement >> start) & ((1 << size) - 1)) << dest
                           for start, size, dest in fields)
    return struct.pack("<I", encoding)


# RV32 user QEMU lacks the vendor immediate-branch instructions. Keep their
# true and false targets and replace only those encodings with equivalent shims.
VALIDATOR_BRANCHES = (
    (0x52c4c, "0b561620", "bgeu", "a2", 32, 0x52ca4),
    (0x52c50, "0bc514ff", "bltu", "s1", 255, 0x52ca4),
    (0x52c58, "0bc315ff", "bltu", "a1", 255, 0x52ca4),
    (0x52c62, "0b5e0508", "bgeu", "a0", 8, 0x52c9a),
    (0x52c68, "8b1c0501", "bne", "a0", 1, 0x52c9a),
    (0x52c96, "0b420502", "bltu", "a0", 2, 0x52c9e),
)
VALIDATOR_BRANCH_SHIMS = 0x52f00
VALIDATOR_COMPRESSED = (
    (0x52c46, "1020", "lbu a2,0(s0)"), (0x52c60, "6830", "lbu a0,7(s0)"), (0x52c66, "0824", "lbu a0,8(s0)"),
    (0x52c7e, "3092", "slli a2,a2,16\nsrli a2,a2,16"), (0x52c8e, "2891", "slli a0,a0,16\nsrli a0,a0,16"),
    (0x52c94, "0834", "lbu a0,9(s0)"), (0x52c9e, "6824", "lbu a0,14(s0)"),
)
VALIDATOR_COMPRESSED_SHIMS = 0x53000


def source(image):
    if hashlib.sha256(image).hexdigest() != HI3372_CONTROLLER_PIN:
        raise ValueError("wrong FangGe BT Controller image")
    segment, = (s for s in image_segments(image) if (s["start"], s["end"]) == (0x24000, 0x7da10))
    base = segment["file_offset"] - segment["start"]
    spans = (
        ("bound", 0x4c7d2, 0x4c818, ((0x4c7d2, "c099", 0x4cc00), (0x4c816, "a099", 0x4cc40))),
        ("unpack", 0x4d33e, 0x4d430, ((0x4d33e, "c09a", 0x4d600), (0x4d3b6, "a09a", 0x4d640),
                                      (0x4d412, "a09a", 0x4d640))),
        ("read_le", 0x5228a, 0x522ae, ((0x52292, "5b471580", 0x52400),)),
        ("check_header", 0x52c2e, 0x52ca6, ((0x52c2e, "4099", 0x52e00), (0x52c9c, "2099", 0x52e40),
            (0x52ca4, "2099", 0x52e40), *((pc, encoding, VALIDATOR_BRANCH_SHIMS+0x20*i)
                for i, (pc, encoding, *_rest) in enumerate(VALIDATOR_BRANCHES)),
            *((pc, encoding, VALIDATOR_COMPRESSED_SHIMS+0x20*i)
                for i, (pc, encoding, _) in enumerate(VALIDATOR_COMPRESSED)))),
    )
    for label, start, end, patches in spans:
        code = bytearray(image[base+start:base+end])
        for address, expected, target in patches:
            index = address - start
            opcode = bytes.fromhex(expected)
            if code[index:index+len(opcode)] != opcode:
                raise ValueError(f"unexpected vendor instruction at {address:#x}")
            code[index:index+len(opcode)] = (branch if len(opcode)==2 else jump)(address, target)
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
 .read_le 0x5228a : { *(.read_le) } :exec
 .read_le_shim 0x52400 : { *(.read_le_shim) } :exec
 .check_header 0x52c2e : { *(.check_header) } :exec
 .check_header_shim 0x52e00 : { *(.check_header_shim) } :exec
 .validator_branch_shims 0x52f00 : { *(.validator_branch_shims) } :exec
 .validator_compressed_shims 0x53000 : { *(.validator_compressed_shims) } :exec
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


def validator_shims():
    yield '.section .read_le_shim,"ax"\nlbu a4,0(a0)\naddi a0,a0,1\nli t1,0x52296\njr t1\n'
    yield '.section .validator_branch_shims,"ax"\n'
    for i, (pc, _, op, src, limit, target) in enumerate(VALIDATOR_BRANCHES):
        yield (f".org {0x20*i}\nli t1,{limit}\n{op} {src},t1,1f\nli t1,{pc+4}\n"
               f"jr t1\n1:\nli t1,{target}\njr t1\n")
    yield '.section .validator_compressed_shims,"ax"\n'
    for i, (pc, _, expanded) in enumerate(VALIDATOR_COMPRESSED):
        yield f".org {0x20*i}\n{expanded}\nli t1,{pc+2}\njr t1\n"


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
extern unsigned check_header(const void *);
static const byte before[]={8,0x10,0x27,0,0x10,0x27,0,0,0,0,20,0,20,0,1,1,0,0x40,1,0x40,1,0,0};
static const byte after[] ={8,0x10,0x27,0,0x10,0x27,0,0,0,0,20,0,20,0,1,0,0x40,1,0x40,1,0,0};
static byte result[5][9];
static byte decoded[232];
void _start(void) {
 for (unsigned i=0;i!=5;++i) {
   for(unsigned j=0;j<sizeof(decoded);++j)decoded[j]=0xdd;
   result[i][0]=unpack(decoded,i==0 ? before : after, i==0 ? sizeof(before) : sizeof(after)-(i==2));
   if(i>=3)decoded[8]=i-2;
   result[i][1]=decoded[14]; result[i][2]=decoded[15];
   result[i][3]=decoded[46]; result[i][4]=decoded[47];
   result[i][5]=decoded[108]; result[i][6]=decoded[109]; result[i][7]=decoded[201];
   result[i][8]=result[i][0]==0 && check_header(decoded);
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
            *frame_shim("unpack", 32, ("ra", "s0", "s1", "s2", "s3", "s4"), 0x4d340),
            *frame_shim("check_header", 16, ("ra", "s0", "s1"), 0x52c30), *validator_shims(), ROM_COPY)))
        (work/"memory.ld").write_text(LINKER)
        (work/"check.c").write_text(HARNESS)
        subprocess.run(["clang", "--target=riscv32-linux-gnu", "-march=rv32imc", "-mabi=ilp32", "-fuse-ld=lld",
                        "-fno-pic", "-fno-pie", "-ffreestanding", "-nostdlib", "-static", "-O1", "-Wl,-T,memory.ld",
                        "parser.S", "check.c", "-o", "parser.elf"], cwd=work, check=True)
        raw = subprocess.check_output(["qemu-riscv32-static", "parser.elf"], cwd=work, timeout=10)
    if raw != bytes.fromhex("000101004001400000 000100400140010000 01010040014001dd00 "
                            "000100400140010001 000100400140010000"):
        raise ValueError(f"unexpected Controller unpacker/header result: {raw.hex()}")
    for offset, case in enumerate(("vendor-23B", "sequential-22B", "truncated-21B", "cross-22B", "mixed-22B")):
        rc, count, member, tx, rx, rtn, admitted = struct.unpack_from("<BBBHHBB", raw, 9*offset)
        print(f"{case}: parser={rc} members={count} member={member} tx_max={tx} rx_max={rx} "
              f"rx_rtn={rtn} header_admitted={admitted}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bt_signed", type=Path, help="exact demo_bmic_rx BT signed image")
    image = parser.parse_args().bt_signed.read_bytes()
    for state, rows in group_dispatch(image).items():
        print(f"group state {state:#05x}: " + ", ".join(f"{op:#07x}->{address:#07x}" for op, address in rows.items()))
    check(image)
