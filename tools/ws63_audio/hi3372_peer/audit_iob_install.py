"""Offline-only review of FangGe bmic and CLOCK or HANDOFF/TX_PD installation.

Only fixed ROM instructions are accepted. No SED contents, keys, or run-time
security parameters are inputs or outputs. A match attests the reviewed code
paths, not their execution on a particular member or an on-air result.
"""
import argparse
import json
from pathlib import Path
import re
import struct

from audit_controller_open import (MappedImage, PROFILES, ROM_SYMBOLS, SDK,
                                   allocated_bytes, jump_target, sha, signed)
from audit_radio_reference import ISA, text_elf
from observe_3372 import PROBE


# Addresses and spans are bounded by the next pinned SDK symbol.
WINDOWS = {
    0x96f32: ('encrypt_set_aes_ccm_iv', 2, '917c930e4d49c7736d9340a449401fd687df3470db95805e121cd53240ac1ba3'),
    0x96fda: ('encrypt_set_sm4_ccm_iv', 2, 'abea18583deb636cd589dacf05444998ebe862b54a4f1070b8fac56f3a80328f'),
    0x9709e: ('encrypt_set_ccmctr_initial_vector', 26, '5c0f3c5f03dcbe7b33e9d23800694b5f9052997317ab625d55e5102b15ec19dc'),
    0x9712e: ('encrypt_set_sed_iv', 66, '9f80193a002d4d55314a5852d95c7d485f446655c3283cec74ef680a1565a078'),
    0xd962c: ('lm_gle_acb_set_iv', 176, '3da07b49bdd8705872189b8ef375f417d60581b9132e104d39152c4cc37c6431'),
}
FOLLOWER = 'c09c7d78bd537b2003594ed39c0fb8c63bbffd5d74db77706def4cc39d096b71'
HANDOFF = '919e3b2fe57c033999386a9f6928389daf95c24b86730b032be85e53fc178095'
TX_PD = '46562e9f46736fc2b89ddde5fc0f58baeee7e38053cd4dae43fad2bb08052888'


def code_windows(log):
    return read_code_windows(log, 'ENVELOPE', WINDOWS)


def read_code_windows(log, tag, windows):
    """Verify one fixed, bracketed ROM observation including both core status checks."""
    probes = re.findall(r'Using CMSIS-DAPv2 interface .* serial=(\w+)', log)
    if probes != [PROBE] or re.search(r'^Error:', log, re.M):
        raise ValueError('unexpected probe or read failure')
    records = [l for l in log.splitlines() if l.startswith((tag+'_', 'OFFSET_TRACE'))]
    if (len(records) != len(windows)+5 or records[1] != tag+'_RESET=confirmed'
            or records[-3] != 'OFFSET_TRACE cleanup=running' or records[-1] != tag+'_ROM_OK'
            or any(not re.match(tag+'_MCPU_'+name+r'=DMSTATUS 0x[0-9a-f]+ authenticated 1 allrunning 1 allhalted 0\b', line)
                   for name,line in (('BEFORE', records[0]), ('AFTER', records[-2])))):
        raise ValueError('expected one standalone observation and running cores')
    result = {}
    for (pc, (_, size, digest)), row in zip(windows.items(), records[2:-3]):
        match = re.fullmatch(f'{tag}_ROM base={pc:#010x} bytes=([a-f0-9]{{{2*size}}}) read_ms=[0-9]+', row)
        if not match or sha(bytes.fromhex(match[1])) != digest:
            raise ValueError(f'missing or different ROM code at {pc:#x}')
        result[pc] = bytes.fromhex(match[1])
    return result


def compressed_jump(pc, raw, link=False):
    ins, = struct.unpack('<H', raw)
    if ins & 0xe003 != (0x2001 if link else 0xa001):
        raise ValueError(f'expected compressed jump at {pc:#x}')
    positions = (3, 4, 5, 11, 2, 7, 6, 9, 10, 8, 12)
    offset = sum(((ins >> bit) & 1) << n for n, bit in enumerate(positions, 1))
    return pc + signed(offset, 12)


def beqz_a0(pc, raw):
    """RV32C C.BEQZ, restricted to x10 at the three reviewed branch sites."""
    ins, = struct.unpack('<H', raw)
    if ins & 0xe383 != 0xc101:
        raise ValueError(f'expected beqz a0 at {pc:#x}')
    positions = (3, 4, 10, 11, 2, 5, 6, 12)
    return pc + signed(sum(((ins >> bit) & 1) << n for n, bit in enumerate(positions, 1)), 9)


def unicast_schedule(sender, im):
    """Check the Host group discriminator and local success path in the pinned bmic."""
    if sha(sender) != HANDOFF:
        raise ValueError('unexpected HANDOFF Host ELF')
    def read(pc, size):
        return allocated_bytes(sender, pc, size)

    # The application supplies a0=0, saved in s1, then copied into request[3].
    # The SAPI callback address is materialised by LUI and ADDI across a store.
    if (compressed_jump(0x7005d290, read(0x7005d290, 2), True) != 0x7005d362 or
            read(0x7005d362, 12).hex() != '0546930684fc0145ca858280' or
            read(0x701369b6, 2).hex() != 'aa84' or read(0x70136a18, 2).hex() != '24b1' or
            read(0x70136a58, 2).hex() != '4a85' or
            read(0x7012dfea, 12).hex() != '37c512702300b4fe13054525' or
            read(0x7012c270, 8).hex() != '03453b000b132501' or  # lbu a0,3(s6); bnei a0,1,0x7012c300
            read(0x7012c300, 4).hex() != '4a85da85' or
            compressed_jump(0x7012c304, read(0x7012c304, 2), True) != 0x7012c1aa):
        raise ValueError('unexpected group-type routing')
    for pc, target in ((0x7005d294, 0x701369a4), (0x70136a5a, 0x7012dfd4),
                       (0x7012c224, 0x7011ddc4), (0x7012c2e8, 0x7011e05c)):
        if jump_target(pc, int.from_bytes(read(pc, 4), 'little'), link=1) != target:
            raise ValueError(f'unexpected Host call at {pc:#x}')

    # Pin the entire function, including the reject edges returning 6. The
    # explicit calls below precede the only local zero return. This does not
    # imply that other entry points or later hardware writes do not exist.
    if (sha(im.read(0x54b9e, 0x136)) != 'a30d751bd06b1f6d16ac34506939e6125d5abca3599b8eee7ad6a2444109ccab'
            or [beqz_a0(pc, im.read(pc, 2)) for pc in (0x54c42, 0x54c4e, 0x54c92)]
            != [0x54c68, 0x54c68, 0x54cae] or im.read(0x54cce, 6).hex() != '81442685209c'):
        raise ValueError('unexpected initial schedule branches')
    for pc, target in ((0x54c36, 0x3ead8), (0x54c88, 0x3c738), (0x54c8e, 0x3ea48)):
        if jump_target(pc, int.from_bytes(im.read(pc, 4), 'little'), link=1) != target:
            raise ValueError(f'unexpected schedule call at {pc:#x}')
    return dict(host_sha256=HANDOFF, request_type=0, request_offset=3,
                create_member=0x7011ddc4, explicit_enable_call_requires_type=1,
                schedule_entry=0x54b9e, before_enqueue=[0x54ac4, 0x3ebc4],
                conditional_map=0x3c738, enqueue=0x3ea48, zero_status_at=0x54cce,
                actual_execution=None, later_reconfiguration=None, effective_air_inputs=None)


def audit(log, elf, root=SDK, export=None, sender=None):
    rom = code_windows(log)
    sub, variant, expected, symbols_pin = PROFILES['bmic']
    raw = (root/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').read_bytes()
    symbols = (root/sub/ROM_SYMBOLS).read_bytes()
    follower = FOLLOWER if sender is None else TX_PD
    if (sha(raw), sha(symbols), sha(elf)) != (expected, symbols_pin, follower):
        raise ValueError('bmic image, ROM symbols or 309 ELF differs')
    im = MappedImage(raw)
    for pc, (name, _, _) in WINDOWS.items():
        if not re.search(r'^-Wl,--defsym,'+name+f'={pc:#010x}\r?$', symbols.decode(), re.M):
            raise ValueError(f'wrong symbol for {pc:#x}')
    # Verify the entire source/destination register flow, not just the calls.
    if (sha(im.read(0x54ac4, 218)) != 'ba212c05f7f3d88885d756b0a7cd15a96c3e4c7df179c4cdfc123738004a7a4d'
            or im.read(0x54c68, 10).hex() != '4a85d285a13d4a85d285'
            or compressed_jump(0x54c6c, im.read(0x54c6c, 2), True) != 0x54ac4):
        raise ValueError('unexpected bmic parent and child install')
    def call(pc):
        return jump_target(pc, int.from_bytes(im.read(pc, 4), 'little'), link=1)
    if [call(pc) for pc in (0x54b80, 0x54b8c, 0x54b98, 0x54c72)] != [0x970d2, 0x970b8, 0x9709e, 0x3ebc4]:
        raise ValueError('unexpected install chain')
    entry = jump_target(0x970a4, struct.unpack_from('<I', rom[0x9709e], 6)[0], link=1)
    getter = jump_target(entry, int.from_bytes(im.read(entry, 4), 'little'))
    if (entry != 0x3270 or getter != 0x5111a or
            im.read(getter, 22).hex() != '814505466367a600a565938505a6abf5a5182e858280'):
        raise ValueError('unexpected ROM dispatch')
    setters = [int.from_bytes(im.read(0x8a60+24*i+4, 4), 'little') for i in range(2)]
    common = [compressed_jump(pc, rom[pc]) for pc in setters]
    if setters != [0x96fda, 0x96f32] or common != [0x9712e]*2:
        raise ValueError('unexpected algorithm dispatch')
    # Read the effective register offsets from the four compressed halfword stores (BiSheng).
    stores = []
    for off in (0x1a, 0x26, 0x32, 0x3e):
        word, = struct.unpack_from('<H', rom[0x9712e], off)
        if word & 0xe383 != 0xa102:
            raise ValueError('expected halfword store to child')
        stores.append(((word >> 7) & 0x38) | ((word >> 4) & 6))
    if (stores != [54,56,58,60] or
            jump_target(0xd96d8, int.from_bytes(rom[0xd962c][-4:], 'little')) != 0x9709e):
        raise ValueError('unexpected setter layout')
    route = {} if sender is None else dict(unicast=unicast_schedule(sender, im))
    pc, size, digest = ((0x28e508, 0x1ac, 'ffea7434b3f46e1016c1bbe7cf37778b80d06b7c76fdf6ba3e16f0cde68335f2')
                        if sender is None else
                        (0x2902a2, 0x21e, '94debb92590b273c8877ccd8ded9c2a2264ccd80707f3841401377f0b857b4a3'))
    if sha(allocated_bytes(elf, pc, size)) != digest:
        raise ValueError('unexpected 309 install code')
    if export:
        export.mkdir(exist_ok=False)
        for pc, code in rom.items():
            (export/f'{pc:#010x}.elf').write_bytes(text_elf(code, pc))
    return dict(bmic_sha256=expected, symbols_sha256=symbols_pin, ws63_sha256=follower, **route,
                rom_code={name: dict(pc=pc, size=size, sha256=digest)
                          for pc,(name,size,digest) in WINDOWS.items()},
                dispatch=dict(getter=getter, table=0x8a60, setters=setters, target=common[0],
                              halfword_offsets=stores),
                reviewed=dict(bmic='copies installed parent field into child setter',
                              ws63='combines basis with child syncword before child setter'),
                objdump_mattr=ISA, runtime_execution=None, packet_identity=None, mic=None,
                scope='pinned code only, no live parameters or packet verdict')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('log', type=Path)
    cli.add_argument('follower_elf', type=Path)
    cli.add_argument('--handoff-elf', type=Path, help='audit HANDOFF Host with TX_PD instead of CLOCK')
    cli.add_argument('--export', type=Path, help='new folder for disassembly of the five checked excerpts')
    args = cli.parse_args()
    print(json.dumps(audit(args.log.read_text(), args.follower_elf.read_bytes(), export=args.export,
                           sender=args.handoff_elf.read_bytes() if args.handoff_elf else None), indent=2))
