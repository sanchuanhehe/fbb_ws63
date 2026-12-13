"""Offline-only review of FangGe bmic and paired WS63 installation paths.

Only fixed ROM instructions are accepted. No SED contents, keys, or run-time
security parameters are inputs or outputs. A match attests the reviewed code
paths, not their execution on a particular member or an on-air result.
"""
import argparse
import json
from pathlib import Path
import re
import struct

from audit_controller_open import (MappedImage, PROFILES, ROM_SYMBOLS, SDK, GROUP_SITES, allocated_bytes,
                                   audit_bmic_host_sections, inspect_bmic_header_length, jump_target, sha, signed)
from audit_radio_reference import ISA, text_elf
from observe_309 import GROUP_INSTALL_ELF, HOST_DISPATCH_ELF, INSTALL_CHECK_ELF, LINK_CHECK_ELF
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
RX_LEAD = 'bfbc3440974dfb0fa4c2f44136093b946a7a29b85a941a090b254da17792d46e'
B2_MAP = '33deddea8943eff23fff886cdb7c2b6f9caba14965fa5db083353b933d8461d5'
T_ROM = '22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db'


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


def header_setup(im):
    """Check direct calls in the pinned mixed code/data segment, not all writers of H."""
    layout = inspect_bmic_header_length(im)
    base, end = 0x24000, 0x7da10
    segment = im.segments[7]
    if (segment['start'], segment['end'], segment['type']) != (base, end, 3):
        raise ValueError('unexpected bmic segment 7')
    blob = im.read(base, end-base)
    target = layout['setter']
    # Enumerate halfword-aligned candidates, including compressed calls and tail jumps.
    # Only accept the four separately reviewed call sites with verified predecessors.
    sites = []
    for offset in range(0, len(blob), 2):
        pc = base + offset
        h, = struct.unpack_from('<H', blob, offset)
        if h & 0xfff in (0x6f, 0xef) and offset+4 <= len(blob):
            word, = struct.unpack_from('<I', blob, offset)
            if jump_target(pc, word, (word >> 7) & 1) == target:
                sites.append((pc, h & 0xfff))
        elif -2048 <= target-pc < 2048 and h & 0xe003 in (0x2001, 0xa001):
            if compressed_jump(pc, blob[offset:offset+2], h & 0xe003 == 0x2001) == target:
                sites.append((pc, h & 0xe003))
    if sites != [(pc, 0xef) for pc in (0x52c0e, 0x53840, 0x57c6e, 0x6ea36)]:
        raise ValueError('unexpected direct H setter edges')
    immediate = [0x52c0e, 0x57c6e, 0x6ea36]
    # The fourth call is reached by a taken BEQZ. The other path jumps to return.
    if (any(im.read(pc-2, 2).hex() != '0145' for pc in immediate)
            or beqz_a0(0x53832, im.read(0x53832, 2)) != 0x53840
            or compressed_jump(0x5383e, im.read(0x5383e, 2)) != 0x53806
            or jump_target(0x6b158, int.from_bytes(im.read(0x6b158, 4), 'little'), 1) != 0x537f4
            or im.read(0x537f4, 6).hex() != 'c09a2a894821'):
        raise ValueError('unexpected H setter predecessor')
    return dict(segment=[base, end], segment_sha256=sha(blob), layout=layout,
                load_zero_calls=immediate, taken_zero_call=0x53840,
                incoming_action_edge=[0x6b158, 0x537f4], other_writers=None,
                continuous_value=None, on_air_header=None)


def unicast_schedule(sender, im, *, lead=False, dispatch=False, group_install=False):
    """Check the Host group discriminator and local success path in the pinned bmic."""
    expected = GROUP_INSTALL_ELF if group_install else HOST_DISPATCH_ELF if dispatch else RX_LEAD if lead else HANDOFF
    if sha(sender) != expected:
        raise ValueError('unexpected FangGe Host ELF')
    # Independently pinned images. The call site in peer_iso_group and
    # the linked SDK have different relocations. No fuzzy signature search.
    app, sdk, callback = {
        HANDOFF: (0x7005d290, 0x701369a4, 0x7012c254),
        RX_LEAD: (0x7005d444, 0x70136d28, 0x7012c5d8),
        HOST_DISPATCH_ELF: (0x7005d7a6, 0x70137084, 0x7012c934),
        GROUP_INSTALL_ELF: (0x7005d792, 0x701376d0, 0x7012cf80),
    }[expected]
    delta = sdk - 0x701369a4
    def read(pc, size):
        return allocated_bytes(sender, pc, size)

    # The application supplies a0=0, saved in s1, then copied into request[3].
    # The SAPI callback address is materialised by LUI and ADDI across a store.
    lui, store, addi = struct.unpack('<III', read(0x7012dfea+delta, 12))
    if (compressed_jump(app, read(app, 2), True) != app+0xd2 or
            read(app+0xd2, 12).hex() != '0546930684fc0145ca858280' or
            read(sdk+0x12, 2).hex() != 'aa84' or read(sdk+0x74, 2).hex() != '24b1' or
            read(sdk+0xb4, 2).hex() != '4a85' or
            lui & 4095 != 0x537 or store != 0xfeb40023 or addi & 0xfffff != 0x50513 or
            (lui & ~4095) + signed(addi >> 20, 12) != callback or
            read(callback+0x1c, 8).hex() != '03453b000b132501' or  # lbu a0,3(s6); bnei a0,1,+0x8c
            read(callback+0xac, 4).hex() != '4a85da85' or
            compressed_jump(callback+0xb0, read(callback+0xb0, 2), True) != callback-0xaa):
        raise ValueError('unexpected group-type routing')
    for pc, target in ((app+4, sdk), (sdk+0xb6, 0x7012dfd4+delta),
                       (callback-0x30, 0x7011ddc4+delta), (callback+0x94, 0x7011e05c+delta)):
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
    return dict(host_sha256=expected, request_type=0, request_offset=3,
                create_member=0x7011ddc4+delta, explicit_enable_call_requires_type=1,
                schedule_entry=0x54b9e, before_enqueue=[0x54ac4, 0x3ebc4],
                conditional_map=0x3c738, enqueue=0x3ea48, zero_status_at=0x54cce,
                actual_execution=None, later_reconfiguration=None, effective_air_inputs=None)


def unicast_label_route(sender, root=SDK):
    """Check the actual G label producer separately from member creation and inbound reports."""
    if sha(sender) != GROUP_INSTALL_ELF:
        raise ValueError('expected the installed GROUP_INSTALL Host')
    objects = audit_bmic_host_sections(root, (
        ('sle_srv_isom', 'sle_iso_start_member_label_delivery',
         '908ea08139bfe1ec825e962d2188f7220cf30052b1e2c2733aed41f241acdbcd',
         ((0x1e, 'CALL', 'get_group_node_by_group_id'), (0x5c, 'CALL', 'check_iso_member_conn_info'),
          (0xa8, 'CALL', 'sapi_gle_iso_set_label'))),
        ('sapi_gle_iso_con', 'sapi_gle_iso_set_label',
         '4dcc7d1c1fe78893bcbbd88e7e56c0b3dc827711672c629fd3952ef0e486692d',
         ((0x26, 'HI20', 'gle_iso_set_label_handle'), (0x2a, 'LO12_I', 'gle_iso_set_label_handle'))),
        ('gle_isom_core', 'gle_iso_set_label_handle',
         '88712e408032a5c20cf9e8825d2fe65ac8b8356571b2594522ca947b1b4ec969',
         ((0x16, 'CALL', 'gle_dm_iso_get_group_info'), (0x4a, 'CALL', 'gle_dm_iso_create_secu_info'),
          (0x104, 'CALL', 'gle_device_link_get_by_handle'),
          (0x11c, 'CALL', 'gle_dm_iso_get_member_info_from_group_by_member_id'),
          (0x1c8, 'CALL', 'gle_iso_send_security_config_info'), (0x2ba, 'CALL', 'gle_aa_iso_set_label'),
          (0x324, 'CALL', 'gle_iso_send_security_config_info'))),
        ('gle_aa_iso_con_ui', 'gle_aa_iso_set_label',
         '9bc84ef6dc51e1a21e8c36f4fc67d487c38d02bc12cdcc3a81801b295fd6e593', ()),
        ('gle_isom_core', 'gle_iso_security_config_info_recv',
         'c4ee28fc5b543c55d746af0d4ee915625dd37818ca9e47a5e0efb5156e3e4192',
         ((0x24, 'CALL', 'gle_dm_iso_create_secu_info'), (0x34, 'CALL', 'gle_sm_iso_update_secu_info'))),
    ))

    def read(pc, size):
        return allocated_bytes(sender, pc, size)

    def literal(pc):
        hi, lo = struct.unpack('<II', read(pc, 8))
        if hi & 0xfff != 0x537 or lo & 0xfffff != 0x50513:
            raise ValueError(f'expected LUI/ADDI a0 at {pc:#x}')
        return (hi & ~0xfff) + signed(lo >> 20, 12)

    # Same one-member helper as creation. request[3] travels via s1 then
    # s4. The bnei skips the type-one arm. The member loop jumps past the
    # second arm before the builder reads request[3] into a2.
    if (compressed_jump(0x7005d742, read(0x7005d742, 2), True) != 0x7005d864
            or read(0x7005d864, 12).hex() != '0546930684fc0145ca858280'
            or read(0x701374ee, 2).hex() != 'aa84' or read(0x70137540, 2).hex() != '24b1'
            or literal(0x7012ec7e) != 0x7012cb50 or read(0x7012cb58, 2).hex() != '328a'
            or read(0x7012cb6c, 8).hex() != '03453a000b192501'
            or compressed_jump(0x7012cc4a, read(0x7012cc4a, 2), True) != 0x7012c8ec
            or compressed_jump(0x7012cc6c, read(0x7012cc6c, 2)) != 0x7012cd90
            or any(compressed_jump(pc, read(pc, 2), True) != 0x7012d30e for pc in (0x7012ccea,0x7012cdfc))
            or read(0x7012cda8, 8).hex() != '03463a005285ce85'
            or compressed_jump(0x7012cdb4, read(0x7012cdb4, 2)) != 0x7012cdc6
            or read(0x7011f236, 2).hex() != '328a' or read(0x7011eb7e, 8).hex() != '630a0a000b170a01'
            or (literal(0x7011eb92), literal(0x7011eb86)) != (0x61a80f, 0x71a813)):
        raise ValueError('unexpected label discriminator or command builder')
    for pc, target, link in ((0x7005d744, 0x701374dc, 1), (0x7013756c, 0x7012ec6c, 1),
                             (0x7012cc36, 0x7011a5ac, 1), (0x7012c8ec, 0x7011b15c, 0),
                             (0x7012cdb0, 0x7011eb4e, 1), (0x7011f212, 0x7005c216, 0),
                             (0x7012cb90, 0x7011b532, 1), (0x7012c3ce, 0x7011b532, 1)):
        if jump_target(pc, int.from_bytes(read(pc, 4), 'little'), link=link) != target:
            raise ValueError(f'unexpected label call at {pc:#x}')
    return dict(elf=GROUP_INSTALL_ELF, objects=objects, request_type=0, request_offset=3,
                callback=0x7012cb50, success_path=[0x7012cc14, 0x7012cd90, 0x7011eb4e],
                host_label=literal(0x7011eb92) & 0xffff, other_type_label=literal(0x7011eb86) & 0xffff,
                config_sends_bypassed=[0x7012ccea, 0x7012cdfc], separate_inbound=0x7012c3b0,
                scope='Static G outbound label route only. No inference about later Controller processing.')


def ws63_lead_install(elf, rom, *, group_install=False, link_check=False):
    """Check the initial table and code, not the live table, SED, or packet inputs."""
    expected = LINK_CHECK_ELF if link_check else INSTALL_CHECK_ELF if group_install else B2_MAP
    if (link_check and not group_install) or sha(elf) != expected or sha(rom) != T_ROM:
        raise ValueError('unexpected follower or ROM')
    def code(pc, n):
        return rom[pc-0x100000:pc-0x100000+n]
    def read(pc, n):
        return allocated_bytes(elf, pc, n)
    # Actual objdump of the two vendor jal16 words has the same 0x138e8a
    # target. Pin those exact words, do not apply the RV32 JAL decoder to them.
    if link_check:
        init, adjust, child, init_word, child_word = 0x3497d4, 0x290b0a, 0x290b2a, '7bfe6eeb', '7b8f0a36'
        vendor, overlay, install = 0x4c8, 0x270, 0x29098e
    elif group_install:
        init, adjust, child, init_word, child_word = 0x3494ec, 0x29083e, 0x29085e, '7bfefe99', '7b8fca62'
        vendor, overlay, install = 0x1e0, 0x110, 0x2906cc
    else:
        init, adjust, child, init_word, child_word = 0x34930c, 0x2906f8, 0x290718, '7bfefeb7', '7b8f2a77'
        vendor, overlay, install = 0, 0, 0x29057e
    if (read(init, 4).hex() != init_word or read(child, 4).hex() != child_word
            or read(adjust-2,20).hex() != '01469c2233d7c5002106b98f9ca28506bb1cf620'
            or compressed_jump(0x34978e+vendor, read(0x34978e+vendor,2), True) != 0x349576+vendor
            or compressed_jump(0x34948a+vendor, read(0x34948a+vendor,2), True) != 0x3492d0+vendor):
        raise ValueError('unexpected T setup or child adjustment')
    for pc,target in ((0x349652+vendor,0x2824c4+overlay), (0x282602+overlay,0x3493d0+vendor),
                      (0x34948e+vendor,0x282660+overlay), (0x282664+overlay,0x3491cc+vendor),
                      (0x3497b2+vendor,0x282868+overlay), (0x282956+overlay,install),
                      (0x28298e+overlay,0x349684+vendor)):
        if jump_target(pc, int.from_bytes(read(pc,4),'little'),link=1) != target:
            raise ValueError(f'unexpected T setup edge at {pc:#x}')
    if (sha(code(0x138e8a,26)) != '4cc3520ff83de1fb535943fb2c1c04ad8b003d44465bea6e8b76bd0702ba0a07'
            or sha(code(0x138f1e,60)) != 'c7c0fffe5a39b473c2f4c1c7768ff25e14477c19a8963d0043dd4c063af915b6'):
        raise ValueError('unexpected T ROM dispatch or store sequence')
    setters = [int.from_bytes(read(0x1802b8+24*i+4,4),'little') for i in range(2)]
    if setters != [0x13866e,0x138588] or any(
            jump_target(pc,int.from_bytes(code(pc,4),'little')) != 0x138f1e for pc in setters):
        raise ValueError('unexpected T ROM target')
    stores = [int.from_bytes(code(0x138f38+10*i,2),'little') for i in range(4)]
    offsets = [((w>>7)&0x38) | ((w>>4)&6) for w in stores]
    if offsets != [54,56,58,60]:
        raise ValueError('unexpected T SED halfword offsets')
    return dict(rom_sha256=T_ROM, init_call=init, guarded_child_call=child,
                adjustment=adjust, dispatch=0x138e8a, elf_setters=setters,
                common_store=0x138f1e, halfword_offsets=offsets, setter_adjusts_again=False,
                live_table=None, later_reconfiguration=None, engine_inputs=None)


def link_control_sites(elf, rom, bmic):
    """Check the public selector, setup and +4 writes in the actual LINK_CHECK pair."""
    def read(pc, size):
        if pc < 0x100000:
            return bmic.read(pc, size)
        if pc < 0x180000:
            return rom[pc-0x100000:pc-0x100000+size]
        return allocated_bytes(elf, pc, size)

    # Keep the disjoint reviewed functions separate. Do not scan literals
    # for apparent calls or treat the TM/IMB setter as an IOB call site.
    sites = (
        (0x3e33c, 64, 'e791cb110fb00831feccc9ff5fdddc6f0032817ab36eae4efede0a898cf38286'),
        (0x3e3c0, 38, '3ed110f0fac302bcb4bbc8cac4a72abc4396e164a15594c6da969eaeb800a9af'),
        (0x349914, 26, 'c4120e1af2801133350bb9e7696eb9ce37802c768e13474c1500960c0d89abfe'),
        (0x349694, 112, '77c46523ac8e3884e9092904f16448bd69a7ef74a2f78778f85ab3cfc5cd7789'),
        (0x349798, 66, '0dd58508e20b8b2ca3699a4c989302b49a26ed7e393592230f8e8ce314af7966'),
        (0x3521e4, 140, '6d143525c2734b4da036125a4ff07325d22a3326301c15fe2d0c0424e4add849'),
        (0x2906ac, 134, 'a2b403261f7d45d928e76e7067294bc9f8ceff191a2bfe114d0cab25c70aaad7'),
        (0x290318, 88, '3c690d57ea49cbe9b7e8607d89e8cb52b32e2a13526e29ac92d90fd97ee3c31c'),
        (0x290370, 354, '603426f985e288368d2106be31cc505ff671d93cfce362d5be26b5d7b1d7937d'),
        (0x290bfe, 432, '604c4165670289736cc6905b88dcf9e03e87672e4ea05e2569d5ecc1ba2e0044'),
        (0x138ec2, 32, 'a7e7fd16a5ba9aab069b91207d075849e7095040f8e939dcd69c3f5b91e9e814'),
        (0x1385be, 120, '8f17f4dafa2e95463805e4727ccd8d56fe87c3ea822aa4d7786286ec544d6d39'),
        (0x1386ac, 120, '13fd67c9946ee781960bb5bf66603dd5a83ce9f4e8ae901acf9debb758198b3d'),
        (0x138fbe, 42, '9a2ca8739ac21565b4cfa98797bd3ea5cc8f7e3fe95e162573e00618f5482b40'),
    )
    for pc, size, digest in sites:
        if sha(read(pc,size)) != digest:
            raise ValueError(f'changed LINK_CHECK code at {pc:#x}')
    for pc, target in ((0x3528a2,0x2906ac), (0x352d28,0x2906ac), (0x2906be,0x3521e4),
                       (0x290b94,0x290318), (0x290cf2,0x290318),
                       (0x290ba0,0x290370), (0x290cfe,0x290370),
                       (0x1385d6,0x138fbe), (0x1386c4,0x138fbe)):
        if jump_target(pc, int.from_bytes(read(pc,4),'little'), link=1) != target:
            raise ValueError(f'changed LINK_CHECK call at {pc:#x}')
    enables = [int.from_bytes(read(0x1802b8+24*i+12,4),'little') for i in range(2)]
    if (enables != [0x1386ac,0x1385be] or read(0x290b38,4).hex() != '7b8faa38'
            or compressed_jump(0x3e9e8,read(0x3e9e8,2),True) != 0x3e2b2):
        raise ValueError('unexpected link control initialization or enable table')
    # G keeps bits 11:7 and sets bit 13. T masks to 12 bits and sets
    # bit 12 in both init and update. These are not the protection bits.
    return dict(g_init=[0x3e37a,0x3e3e4], g_upper=0x2000,
                t_init=0x34992c, t_update=0x349702, t_upper=0x1000,
                t_parent_selector=0x3521e4, t_primary_offset=6, t_alternate_offset=182,
                t_setup_check=0x290ba0, t_task_check=0x290cfe, t_enable_table=enables,
                protection_mask=0xf00, selected_algorithm=None, upper_nibble_meaning=None,
                engine_input=None, per_packet_result=None)


def reviewed_install_profile(name, image, bmic):
    """Compare the reviewed local success path, not the capabilities of the chip.

    Two 1c28 rows exist. The second is in a different family, with a different
    owner and size. Do not infer routing to the 11c28 handler from a row alone.
    """
    if name == 'bmic':
        prepare, schedule, families = 0x54ac4, 0x54b9e, 0x751c8
        first, handler, lookup, enqueue = 0x78a74, 0x5709c, 0x5143c, 0x3ea48
        schedule_hash = 'a30d751bd06b1f6d16ac34506939e6125d5abca3599b8eee7ad6a2444109ccab'
    elif name in ('standard', 'xts'):
        prepare, schedule, families = 0x55a30, 0x55b0a, 0x74a7c
        first, handler, lookup, enqueue = 0x784f4, 0x5813c, 0x523de, 0x3a6c0
        schedule_hash = '542abae10344d18fb71aecd16e9962ac121790cf17cc88105ddf7555ab27f0fa'
    else:
        raise ValueError('unknown signed profile')
    read = image.read

    def call(pc):
        return jump_target(pc, int.from_bytes(read(pc, 4), 'little'), link=1)

    # One helper call and three ROM call sites relocate. Compare every
    # remaining byte, including data movement, halfword order and arguments.
    setup = read(prepare, 218)
    reference = bmic.read(0x54ac4, 218)
    if (sha(reference) != 'ba212c05f7f3d88885d756b0a7cd15a96c3e4c7df179c4cdfc123738004a7a4d'
            or any(setup[a:b] != reference[a:b] for a,b in
                   ((0,6),(8,0xbc),(0xc0,0xc8),(0xcc,0xd4),(0xd8,218)))
            or compressed_jump(prepare+6, setup[6:8], True) != (0x544ec if name=='bmic' else 0x55454)
            or [call(prepare+i) for i in (0xbc,0xc8,0xd4)] != [0x970d2,0x970b8,0x9709e]):
        raise ValueError('unexpected parent-to-child preparation')
    edge = schedule+0xce
    if (sha(read(schedule, 0x136)) != schedule_hash
            or read(edge-4,10).hex() != '4a85d285a13d4a85d285'
            or compressed_jump(edge, read(edge,2), True) != prepare
            or call(schedule+0xf0) != enqueue or read(schedule+0x130,6).hex() != '81442685209c'):
        raise ValueError('unexpected local schedule')
    group = GROUP_SITES[name][0]
    security_family, iso_family = [struct.unpack('<IHH', read(families+i,8)) for i in (0,24)]
    if security_family != (group-140,7,7) or iso_family != (group,23,10):
        raise ValueError('unexpected dispatch families')
    rows = []
    for (table,count,family), expected in ((security_family,(0xc2,27)),(iso_family,(0x5e,5))):
        records = list(struct.iter_unpack('<HHHHIII', read(table, count*20)))
        matches = [(idx,row) for idx,row in enumerate(records) if row[0]==0x1c28]
        if len(matches)!=1 or matches[0][1][2:4] != expected:
            raise ValueError('ambiguous 1c28 descriptor')
        rows.append(dict(family=family, address=table+20*matches[0][0],
                         owner=expected[0], length=expected[1]))
    entries = [first+i for i in (0,40,136)]
    if (any(struct.unpack('<II',read(pc,8)) != (0x11c28,handler) for pc in entries)
            or call(handler+40) != lookup
            or beqz_a0(handler+44,read(handler+44,2)) != handler+120
            or call(lookup+4) != 0x3218 or read(lookup+8,4).hex() != '8b15050b'
            or read(lookup+30,4).hex() != '0145a098'):
        raise ValueError('unexpected 11c28 member lookup')
    return dict(schedule=schedule, prepare=prepare, call=edge, target=call(prepare+0xd4),
                enqueue=enqueue, setup_file_offset=image.file_offset(prepare,218),
                descriptors_1c28=rows, state_entries_11c28=entries, handler=handler,
                lookup=lookup, lookup_requires_sed_type=11, direct_route_from_1c28=None,
                engine_input=None, board_compatibility=None)


def compare_profiles(root, bmic, sender):
    if (sha(sender) != GROUP_INSTALL_ELF or
            sha(allocated_bytes(sender,0x7011ed88,128)) !=
            'f8995dc8462657a1d6c74736de01873fa96e08a9ed610fc054586d06c4ea2cf4'):
        raise ValueError('unexpected enable builder')
    # The type-one branch packs the command and requests a 27-byte send.
    result = {}
    for name,(sdk,variant,image_hash,symbol_hash) in PROFILES.items():
        base = root/sdk
        raw = (base/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').read_bytes()
        symbols = (base/ROM_SYMBOLS).read_bytes()
        if (sha(raw),sha(symbols)) != (image_hash,symbol_hash):
            raise ValueError(f'{name}: unexpected Controller or symbol listing')
        for symbol,pc in (('encrypt_set_ccmctr_initial_vector',0x9709e),('__wrap_em_get_sed_type',0x3218)):
            if not re.search(r'^-Wl,--defsym,'+symbol+f'=0x0*{pc:x}\r?$', symbols.decode(), re.M):
                raise ValueError(f'{name}: unexpected {symbol} address')
        load = 0x9024d000 if name == 'xts' else 0x9020d000
        result[name] = dict(sha256=image_hash, symbols_sha256=symbol_hash, load_base=load,
                            **reviewed_install_profile(name, MappedImage(raw,load), bmic))
    return dict(type_one_builder=0x7011ed88, send_length=27, images=result)


def audit(log, elf, root=SDK, export=None, sender=None, follower_rom=None, *, dispatch=False,
          group_install=False, link_check=False):
    rom = code_windows(log)
    sub, variant, expected, symbols_pin = PROFILES['bmic']
    raw = (root/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').read_bytes()
    symbols = (root/sub/ROM_SYMBOLS).read_bytes()
    lead = follower_rom is not None
    if ((lead and sender is None) or ((dispatch or group_install) and not lead)
            or (dispatch and group_install) or (link_check and not group_install)):
        raise ValueError('expected a pinned Host ELF and the paired 309 ROM')
    follower = INSTALL_CHECK_ELF if group_install else B2_MAP if lead else FOLLOWER if sender is None else TX_PD
    if link_check:
        follower = LINK_CHECK_ELF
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
    route = {} if sender is None else dict(unicast=unicast_schedule(
        sender, im, lead=lead, dispatch=dispatch, group_install=group_install))
    if dispatch or group_install:
        route['header_setup'] = header_setup(im)
    if group_install:
        route['signed_profiles'] = compare_profiles(root, im, sender)
    if lead:
        route['ws63_install'] = ws63_lead_install(elf, follower_rom, group_install=group_install, link_check=link_check)
    if link_check:
        route['link_controls'] = link_control_sites(elf, follower_rom, im)
    pc, size, digest = {
        FOLLOWER: (0x28e508, 0x1ac, 'ffea7434b3f46e1016c1bbe7cf37778b80d06b7c76fdf6ba3e16f0cde68335f2'),
        TX_PD: (0x2902a2, 0x21e, '94debb92590b273c8877ccd8ded9c2a2264ccd80707f3841401377f0b857b4a3'),
        B2_MAP: (0x29057e, 0x21e, '17f23b50378b8d7582a66eaf668594b75075dd907a0184f4864d51583c682002'),
        INSTALL_CHECK_ELF: (0x2906cc, 0x258, '5d1dc81183d5006e07068643a1282fc547b2bc01e0b79d480ba8cc463fd4d979'),
        LINK_CHECK_ELF: (0x29098e, 0x270, '186ab72324599b8c00d8b78d575c7e92a7f102e2d6752432133413bae53b4012')
    }[follower]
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
    host = cli.add_mutually_exclusive_group()
    host.add_argument('--handoff-elf', type=Path, help='audit HANDOFF Host with TX_PD instead of CLOCK')
    host.add_argument('--rx-lead-elf', type=Path, help='audit RX_LEAD Host with B2_MAP and --ws63-rom')
    host.add_argument('--tx-dispatch-elf', type=Path, help='audit TX_DISPATCH Host and bmic H setup with B2_MAP')
    host.add_argument('--group-install-elf', type=Path, help='GROUP_INSTALL with INSTALL_CHECK and all three SDK profiles')
    cli.add_argument('--link-check', action='store_true', help='require the new 309 LINK_CHECK ELF with the same GROUP_INSTALL G')
    cli.add_argument('--ws63-rom',type=Path, help='309 ROM for RX_LEAD, TX_DISPATCH or GROUP_INSTALL')
    cli.add_argument('--export', type=Path, help='new folder for disassembly of the five checked excerpts')
    args = cli.parse_args()
    if args.link_check and not args.group_install_elf:
        cli.error('--link-check requires --group-install-elf')
    if bool(args.rx_lead_elf or args.tx_dispatch_elf or args.group_install_elf) != bool(args.ws63_rom):
        cli.error('pair --ws63-rom with --rx-lead-elf, --tx-dispatch-elf or --group-install-elf')
    sender = args.handoff_elf or args.rx_lead_elf or args.tx_dispatch_elf or args.group_install_elf
    print(json.dumps(audit(args.log.read_text(), args.follower_elf.read_bytes(), export=args.export,
                           sender=sender.read_bytes() if sender else None, dispatch=bool(args.tx_dispatch_elf),
                           follower_rom=args.ws63_rom.read_bytes() if args.ws63_rom else None,
                           group_install=bool(args.group_install_elf), link_check=args.link_check), indent=2))
