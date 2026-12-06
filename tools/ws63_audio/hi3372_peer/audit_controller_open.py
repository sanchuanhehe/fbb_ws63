"""Read pinned Hi3372 LLCP and ISO group dispatch tables."""

import argparse
import json
import re
import struct
import subprocess
import tempfile
from pathlib import Path

from audit_radio_reference import HI3372_CONTROLLER_PIN, ROOT, image_segments, section_bytes, sha
from observe_3372 import CODE_INFO, LOCAL_FEATURES_SIGNED, local_features_record


SDK = ROOT.parent / 'hi3372'
ROM_SYMBOLS = 'build/config/target_config/socmn2/bt_rom.sym'
PROFILES = {
    'bmic': ('headset', 'standard-socmn2-bt-bmic', HI3372_CONTROLLER_PIN,
             '68053cbbd88e90edf6d67d9c36ef98e5c6cd1ffa1bf8623a62f92c694ef903fb'),
    'standard': ('microphone', 'standard-socmn2-bt',
                 'c970f914e0678d1d5eac9e5fd2c191459f44f3733862cb619d50c795452e3905',
                 'f2d56a04d9b055a17c30db952f311cac76ab13dcf22aeffa0a694bc623184530'),
    'xts': ('microphone', 'standard-socmn2-bt-xts',
            '588818a19cc6631c9ccfb54bdd3a1bfd0fb2026e5eb80f9eb0cd50d4fbe2d18b',
            'f2d56a04d9b055a17c30db952f311cac76ab13dcf22aeffa0a694bc623184530'),
}
OPEN_OPCODES = (0x22, 0xb0, 0xb1, 0xb2, 0xb4)
RX_MESSAGE = 0x80000
# Descriptor first row, group table getter call, and fsm_register call.
GROUP_SITES = {
    'bmic': (0x74eb4, 0x51bf2, 0x51c20),
    'standard': (0x747a4, 0x52b8e, 0x52bbc),
    'xts': (0x747a4, 0x52b8e, 0x52bbc),
}
GROUP_COMMANDS = (0x2801, 0x2802, 0x2811, 0x2803)
GROUP_MESSAGE_IDS = (0x12801, 0x12802, 0x12803, 0x12804, 0x12811)
FEATURE_DATA_ADDRESS = 0x550
HOST_PROFILES = {
    'bmic': ('demo_bmic_rx', 'b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780'),
    'standard': ('demo_earphone', '10290c1c2293e51cfac448fe5ef15fabad0ce7e80687c15dd712bf24f32ad3da'),
    'xts': ('demo_earphone_with_xts', '0bdc4c79288e5f1dfee796c3c48b898d5a48378d37f375b3cf57940ed6b2e42c'),
}
HOST_GROUP_OBJECT = 'gle_isom_core.c.obj'
HOST_GROUP_SECTION = '.text.gle_iso_set_iog_param_cfm'
HOST_GROUP_TEXT_SHA = '0b3171ca1bcafd1a5c53a566f0090ca7e0e316a34c703125d5f08c64f22618ae'
# Offsets within the unlinked function. The byte hash verifies the comparisons
# with 0x2811 and 0x2801. Relocations resolve their branches and calls.
HOST_GROUP_RELOCATIONS = {
    0x3a: ('BRANCH', '.LBB4_6'),
    0x42: ('BRANCH', '.LBB4_7'),
    0x4a: ('CALL', 'gle_iso_set_group_param_cfm'),
    0x7c: ('CALL', 'gle_iso_set_group_param_test_cfm'),
    0x84: ('RVC_JUMP', '.LBB4_10'),
}
GETTERS = {
    'descriptor': '__wrap_evt_task_gle_acb_get_llcp_desc_tbl',
    'pre_descriptor': '__wrap_evt_task_gle_acb_get_pre_llcp_desc_tbl',
    'unknown': '__wrap_evt_task_gle_acb_get_unknown_llcp_tbl',
    'acb_states': '__wrap_lm_gle_acb_get_sta_tbl',
    'acb_reject': '__wrap_lm_gle_acb_get_reject_tbl',
}


class MappedImage:
    def __init__(self, data, load_base=0x9020d000):
        self.data = data
        self.segments = image_segments(data, load_base)

    def file_offset(self, address, size):
        segments = [s for s in self.segments if s['type'] == 3 and size > 0 and
                    s['start'] <= address < address + size <= s['end']]
        if len(segments) != 1:
            raise ValueError(f'unmapped or ambiguous Controller range {address:#x}+{size}')
        segment = segments[0]
        return segment['file_offset'] + address - segment['start']

    def read(self, address, size):
        offset = self.file_offset(address, size)
        return self.data[offset:offset + size]


def signed(value, bits):
    high = 1 << (bits - 1)
    return (value ^ high) - high


def jump_target(pc, instruction, link=0):
    """Decode the RV32 JAL used by these ROM trampolines and group call sites."""
    if instruction & 0xfff != ((link << 7) | 0x6f):
        raise ValueError(f'expected JAL x{link} at {pc:#x}')
    displacement = ((instruction >> 31) << 20) | (((instruction >> 12) & 0xff) << 12)
    displacement |= ((instruction >> 20) & 1) << 11
    displacement |= ((instruction >> 21) & 0x3ff) << 1
    return pc + signed(displacement, 21)


def table_getter(image, trampoline):
    target = jump_target(trampoline, struct.unpack('<I', image.read(trampoline, 4))[0])
    return dict(trampoline=trampoline, **decode_table_getter(image, target))


def decode_table_getter(image, target):
    """Check the complete getter before using the two returned constants.

    Both images use LUI a1; LI a2; ADDI a1; SH a2,(a0); MV a0,a1; RET.
    The first two instructions may use their compressed encodings.
    """
    first, = struct.unpack('<H', image.read(target, 2))
    if first & 0xef83 == 0x6581:  # C.LUI a1, imm
        upper = signed((((first >> 12) & 1) << 5) | ((first >> 2) & 0x1f), 6) << 12
        pc = target + 2
    else:
        word, = struct.unpack('<I', image.read(target, 4))
        if word & 0xfff != 0x5b7:  # LUI a1, imm
            raise ValueError(f'unexpected table address load at {target:#x}')
        upper = word & 0xfffff000
        pc = target + 4

    count_halfword, = struct.unpack('<H', image.read(pc, 2))
    if count_halfword & 0xef83 == 0x4601:  # C.LI a2, imm
        count = signed((((count_halfword >> 12) & 1) << 5) | ((count_halfword >> 2) & 0x1f), 6)
        pc += 2
    else:
        word, = struct.unpack('<I', image.read(pc, 4))
        if word & 0xfffff != 0x00613:  # ADDI a2, zero, imm
            raise ValueError(f'unexpected table count load at {pc:#x}')
        count = signed(word >> 20, 12)
        pc += 4

    adjustment, tail = struct.unpack('<I6s', image.read(pc, 10))
    if adjustment & 0xfffff != 0x58593 or tail != bytes.fromhex('12a12e858280') or not 0 < count <= 128:
        raise ValueError(f'unexpected table getter tail at {pc:#x}')
    return dict(getter=target, address=upper + signed(adjustment >> 20, 12),
                count=count, getter_bytes=image.read(target, pc + 10 - target).hex())


def unknown_tables(image, trampoline):
    """Decode the two u16 opcode lists chosen by the ACB flag byte & 0xfd."""
    target = jump_target(trampoline, struct.unpack('<I', image.read(trampoline, 4))[0])
    code = image.read(target, 32)
    if (code[:6] != bytes.fromhex('1375d50f19c5') or code[16:18] != bytes.fromhex('31a0') or
            code[28:] != bytes.fromhex('92a18280')):
        raise ValueError(f'unexpected unknown opcode table selector at {target:#x}')

    branches = {}
    for name, offset in (('masked_nonzero', 6), ('masked_zero', 18)):
        high, count_load, low = struct.unpack_from('<IHI', code, offset)
        if high & 0xfff != 0x537 or count_load & 0xff83 != 0x4601 or low & 0xfffff != 0x50513:
            raise ValueError(f'unexpected unknown opcode table branch at {target + offset:#x}')
        count = (count_load >> 2) & 0x1f
        if not count:
            raise ValueError('empty unknown opcode table')
        address = (high & 0xfffff000) + signed(low >> 20, 12)
        rows = struct.unpack(f'<{count}H', image.read(address, count * 2))
        branches[name] = dict(address=address, count=count, opcodes=[f'0x{opcode:04x}' for opcode in rows])
    return dict(trampoline=trampoline, getter=target, getter_bytes=code.hex(), flag_mask=0xfd, **branches)


def symbol_addresses(symbols):
    addresses = {}
    for name, symbol in GETTERS.items():
        matches = re.findall(r'^-Wl,--defsym,' + re.escape(symbol) + r'=0x([0-9a-fA-F]+)\r?$', symbols, re.M)
        if len(matches) != 1:
            raise ValueError(f'expected one ROM symbol for {symbol}')
        addresses[name] = int(matches[0], 16)
    return addresses


def inspect_tables(image, tables):
    def rows(name, layout):
        entry = tables[name]
        return struct.iter_unpack(layout, image.read(entry['address'], entry['count'] * struct.calcsize(layout)))

    selected = {}
    for name in ('descriptor', 'pre_descriptor'):
        report = {}
        for opcode, total, *flags in rows(name, '<HBBBB'):
            if opcode in OPEN_OPCODES:
                key = f'0x{opcode:04x}'
                if key in report:
                    raise ValueError(f'duplicate {name} for {key}')
                report[key] = dict(total_length_field=total, raw_flags=bytes(flags).hex())
        selected[name] = report

    states = []
    for state, count, address in rows('acb_states', '<HHI'):
        if not 0 < count <= 128:
            raise ValueError('invalid ACB state action count')
        fields = list(struct.iter_unpack('<II', image.read(address, count * 8)))
        messages = {message: handler for message, handler in fields}
        if len(messages) != count:
            raise ValueError(f'duplicate ACB state message in state {state:#x}')
        relevant = (3, *OPEN_OPCODES)
        states.append(dict(state=state, action_count=count, action_table=address,
                           selected_rx_actions={f'0x{opcode:04x}': messages.get(RX_MESSAGE | opcode)
                                                for opcode in relevant}))

    rejects = {f'0x{opcode:04x}': destination for opcode, destination in rows('acb_reject', '<HH')
               if opcode in OPEN_OPCODES}
    return dict(getters=tables, **selected, acb_states=states, reject_routes=rejects)


def group_callback_table(image, register_call):
    # Follow the pointer stored at group context +20 before registering the
    # ROM fsm_msg_process entry. This is additional to the per-state tables.
    setup = image.read(register_call - 36, 30)
    upper, = struct.unpack_from('<I', setup)
    lower, = struct.unpack_from('<I', setup, 12)
    if (upper & 0xfff != 0x537 or lower & 0xfffff != 0x50513 or
            setup[4:12] != bytes.fromhex('a686aea8b7057900') or
            setup[16:] != bytes.fromhex('c18dc8c8370509008cc01306a556')):
        raise ValueError('unverified ISO group callback registration')
    callback = (upper & 0xfffff000) + signed(lower >> 20, 12)

    # The callback calls the lookup at callback-48 for selector 1. That
    # lookup calls a counted-table getter and compares the full message ID
    # with each 8-byte row before the indirect call.
    lookup = callback - 48
    if (image.read(callback, 24) != bytes.fromhex('40986c21c166139605018d456314d600c13781452e852098') or
            image.read(lookup, 10) != bytes.fromhex('c0982a84130561003990') or
            image.read(lookup + 14, 34) != bytes.fromhex(
                '8355610091c9504011058326c5ff6386c600fd152105f5f9a0980c4122858295a098')):
        raise ValueError('unverified ISO group callback lookup')
    getter_call = lookup + 10
    getter = decode_table_getter(image, jump_target(getter_call, struct.unpack('<I', image.read(getter_call, 4))[0], link=1))
    actions = dict(struct.iter_unpack('<II', image.read(getter['address'], getter['count'] * 8)))
    if len(actions) != getter['count']:
        raise ValueError('duplicate message in ISO group callback table')
    for handler in actions.values():
        image.read(handler, 2)
    return dict(context_offset=20, callback=callback, lookup=lookup, table=getter,
                actions={f'0x{msg:05x}': handler for msg, handler in actions.items()})


def inspect_group(image, descriptor_base, getter_call, register_call):
    def call(address):
        return jump_target(address, struct.unpack('<I', image.read(address, 4))[0], link=1)

    # LI a1,0x79; MV a0,s0; JAL ra,fsm_register.
    if call(register_call) != 0x905da or image.read(register_call - 6, 6) != bytes.fromhex('930590072285'):
        raise ValueError('unverified ISO group FSM registration')
    getter = decode_table_getter(image, call(getter_call))
    if getter['count'] != 4 or image.read(getter_call + 4, 4) != bytes.fromhex('93059014'):
        raise ValueError('unverified ISO group state table')

    descriptors = {}
    for i, (opcode, expected_size) in enumerate(zip(GROUP_COMMANDS, (22, 35, 36, 6), strict=True)):
        address = descriptor_base + i * 20
        row = image.read(address, 20)
        actual_opcode, _, owner_type, size, _, unpack, _ = struct.unpack('<HHHHIII', row)
        if (actual_opcode, owner_type, size) != (opcode, 0x79, expected_size):
            raise ValueError(f'unexpected ISO group command descriptor at {address:#x}')
        image.read(unpack, 2)
        descriptors[f'0x{opcode:04x}'] = dict(address=address, size=size, unpack=unpack, raw=row.hex())

    states = []
    for index, (state, count, address) in enumerate(struct.iter_unpack('<HHI', image.read(getter['address'], 32))):
        if state != 0x149 + index or not 0 < count <= 16:
            raise ValueError('invalid ISO group state descriptor')
        actions = dict(struct.iter_unpack('<II', image.read(address, count * 8)))
        if len(actions) != count:
            raise ValueError(f'duplicate message in ISO group state {state:#x}')
        for handler in actions.values():
            image.read(handler, 2)
        states.append(dict(state=state, address=address,
                           actions={f'0x{msg:05x}': handler for msg, handler in actions.items()}))
    callback = group_callback_table(image, register_call)
    visible_actions = set(callback['actions']).union(*(state['actions'] for state in states))
    return dict(getter_call=getter_call, table=getter, register_call=register_call,
                hci_descriptors=descriptors, states=states, group_callback=callback,
                visible_group_actions={f'0x{msg:05x}': f'0x{msg:05x}' in visible_actions
                                       for msg in GROUP_MESSAGE_IDS})


def compare_feature_snapshot(snapshot, bmic_image):
    """Decode an archived physical 0x0403 completion with its BT identity witness."""
    receipt = json.loads((snapshot / 'result.json').read_text())
    raw = (snapshot / 'local-features.bin').read_bytes()
    bt_witness = (snapshot / 'bt-live-code-info.bin').read_bytes()
    if (not isinstance(receipt, dict) or receipt.get('signed') != LOCAL_FEATURES_SIGNED or
            receipt.get('snapshot_exit') != 0 or
            receipt.get('controller_reference_signed') != HI3372_CONTROLLER_PIN or
            receipt.get('live_code_info_matched') is not True or sha(bmic_image) != HI3372_CONTROLLER_PIN or
            receipt.get('local-features_sha256') != sha(raw) or
            receipt.get('bt_live_code_info_sha256') != sha(bt_witness) or bt_witness != bmic_image[CODE_INFO]):
        raise ValueError('unverified bmic 0x0403 snapshot or BT identity witness')
    result = local_features_record(raw)
    if not result['confirmed']:
        raise ValueError(f"unconfirmed bmic 0x0403 completion: {result['outcome']}")
    return {key: result[key] for key in ('event', 'status', 'features', 'synchronous_unicast_g',
                                         'synchronous_unicast_t')}


def inspect_host_group_completion(code, disassembly):
    code_hash = sha(code)
    if code_hash != HOST_GROUP_TEXT_SHA:
        raise ValueError('unverified Host group completion instructions')
    rows = re.findall(r'^\s*([0-9a-f]+):\s+R_RISCV_(BRANCH|CALL|RVC_JUMP)\s+(\S+)\s*$',
                      disassembly, re.M)
    relocations = {int(offset, 16): (kind, target) for offset, kind, target in rows}
    if any(relocations.get(offset) != entry for offset, entry in HOST_GROUP_RELOCATIONS.items()):
        raise ValueError('unverified Host group completion relocations')
    labels = {name: int(offset, 16) for offset, name in re.findall(r'^([0-9a-f]+) <(\.LBB4_\d+)>:', disassembly, re.M)}
    if tuple(labels.get(label) for label in ('.LBB4_6', '.LBB4_7', '.LBB4_10')) != (0x78, 0x84, 0x94):
        raise ValueError('unverified Host group completion branch targets')
    return dict(section=HOST_GROUP_SECTION, section_sha256=code_hash,
                nonnull_result_routes={'0x2801': relocations[0x4a][1], '0x2811': relocations[0x7c][1]},
                standard_0x2802_route='skips_both_group_completion_handlers',
                standard_skip_branch_offset=0x42, standard_skip_target_offset=labels['.LBB4_7'])


def audit_host_profile(root, profile):
    sdk = PROFILES[profile][0]
    variant, archive_hash = HOST_PROFILES[profile]
    archive = root / sdk / 'interim_binary/socmn2/libs/bluetooth/bth' / variant / 'libbth_gle.a'
    if sha(archive.read_bytes()) != archive_hash:
        raise ValueError(f'{profile}: expected the pinned Host archive')
    obj = subprocess.check_output(['ar', 'p', archive, HOST_GROUP_OBJECT])
    with tempfile.TemporaryDirectory(prefix='hi3372-host-group-') as path:
        object_path = Path(path) / HOST_GROUP_OBJECT
        object_path.write_bytes(obj)
        command = ['llvm-objdump', '-j', HOST_GROUP_SECTION, object_path]
        code = section_bytes(subprocess.check_output([*command, '-s'], text=True), HOST_GROUP_SECTION)
        disassembly = subprocess.check_output([*command, '-dr'], text=True)
    return dict(archive=str(archive), archive_sha256=archive_hash, object=HOST_GROUP_OBJECT,
                object_sha256=sha(obj), **inspect_host_group_completion(code, disassembly))


def audit_profile(root, profile):
    sdk, variant, image_hash, symbols_hash = PROFILES[profile]
    base = root / sdk
    firmware = base / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
    rom_symbols = base / ROM_SYMBOLS
    data, symbols = firmware.read_bytes(), rom_symbols.read_bytes()
    if (sha(data), sha(symbols)) != (image_hash, symbols_hash):
        raise ValueError(f'{profile}: expected the pinned Controller image and ROM symbol listing')
    # The pinned XTS container is placed 256 KiB higher in flash. Its runtime
    # segment VMAs and ROM symbols retain the standard profile's mapping.
    image = MappedImage(data, 0x9024d000 if profile == 'xts' else 0x9020d000)
    addresses = symbol_addresses(symbols.decode())
    unknown = unknown_tables(image, addresses.pop('unknown'))
    tables = {name: table_getter(image, address) for name, address in addresses.items()}
    feature_data = dict(address=FEATURE_DATA_ADDRESS, file_offset=image.file_offset(FEATURE_DATA_ADDRESS, 10),
                        raw=image.read(FEATURE_DATA_ADDRESS, 10).hex())
    return dict(image=str(firmware), image_sha256=image_hash, rom_symbols=str(rom_symbols),
                rom_symbols_sha256=symbols_hash, feature_data_candidate=feature_data, unknown_opcode_filter=unknown,
                iso_group=inspect_group(image, *GROUP_SITES[profile]), **inspect_tables(image, tables))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sdk-root', type=Path, default=SDK, help='directory containing headset and microphone SDKs')
    p.add_argument('--include-xts', action='store_true', help='also inspect the pinned SDK test image')
    p.add_argument('--feature-snapshot', type=Path, help='archived bmic 0x0403 snapshot with live BT code information')
    p.add_argument('--host-group-completion', action='store_true',
                   help='audit the paired SDK Host completion functions with ar and llvm-objdump')
    args = p.parse_args()
    try:
        names = ('bmic','standard','xts') if args.include_xts else ('bmic','standard')
        profiles = {name: audit_profile(args.sdk_root.resolve(), name) for name in names}
        report = dict(scope='Static load image tables; running ROM and dynamic dispatch are unobserved', profiles=profiles)
        if args.host_group_completion:
            report['host_group_completion'] = {name: audit_host_profile(args.sdk_root.resolve(), name) for name in names}
        if args.feature_snapshot:
            bmic = Path(profiles['bmic']['image']).read_bytes()
            runtime = compare_feature_snapshot(args.feature_snapshot, bmic)
            report['archived_bmic_0x0403'] = runtime
            for profile in profiles.values():
                candidate = profile['feature_data_candidate']
                candidate['matches_archived_bmic_bitmap'] = candidate['raw'] == runtime['features']
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        p.exit(1, f'{error}\n')
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
