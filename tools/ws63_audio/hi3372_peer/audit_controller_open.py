"""Read pinned Hi3372 LLCP and ISO group dispatch tables."""

import argparse
import json
import re
import struct
import subprocess
import tempfile
from pathlib import Path

from audit_radio_reference import HI3372_CONTROLLER_PIN, ROOT, image_segments, section_bytes, sha
from firmware_equivalence import allocated_bytes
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
LIVEMIC_SERVICE_PIN = '6e894cc8a4e9a2e2fbb5e81bce9880eef094f4a1effdca8eb2c50b14b411a49c'
SLE_SERVICE_PIN = 'cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d'
ACB_OFFSET_SECTIONS = (
    ('bs_main_process', 'bs_local_sle_state_callback',
     '25d5e9a6f5e6e5c3f97155dea02f45b6018d8b86a3e04d3cbe42c834ad7a3561',
     ((0x64, 'CALL', 'bs_iso_create_group'), (0x76, 'CALL', 'remote_get_rmt_dev_max_connect_count'),
      (0x7e, 'CALL', 'bs_get_acb_offset'), (0x86, 'CALL', 'sle_set_acb_offset'))),
    ('bs_config', 'bs_get_acb_offset',
     '61950dc6c35394ea6d98981f35c847e2cd7c8cb807314b59c02ba2a8c61115bf',
     ((0xc, 'BRANCH', '.LBB7_2'),)),
    ('sle_srv_cm', 'sle_set_acb_offset',
     'a42d39c580861de316dfbb1d85b845422b0b3dc31d8d0d50fdd3d0667e8ec89f',
     ((0x10, 'CALL', 'sapi_sle_set_acb_offset'),)),
    ('sapi_gle_con_manager', 'sapi_sle_set_acb_offset',
     '4ab35ca04f77af06db5f18e3353229e9b44ed8f7eb6b9c72d8400122d43bacb1',
     ((0x14, 'CALL', 'btos_new'), (0x36, 'HI20', 'gle_set_acb_offset'))),
    ('gle_cm_core', 'gle_set_acb_offset',
     '465a4d8af96875fb59c9df1b0fb16e95a7dff803053d292af402fb6c6fe34a8f',
     ((0xa, 'CALL', 'gle_aa_set_acb_offset_param'), (0x16, 'CALL', 'btos_free'))),
    ('gle_aa_connect_ui', 'gle_aa_set_acb_offset_param',
     '883a2937c7d517f855f06f51cbbd68014aa4f4d0245c8f0f1717d9fa30935c19',
     ((0x22, 'CALL', 'memcpy_s'), (0x34, 'CALL', 'pack_hci_gle_par'), (0x42, 'CALL', 'gle_hci_cmd_send_proc'))),
)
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


def inspect_bmic_hci_ingress(image, group):
    """Trace the signed bmic image from IPC 77 to the ROM FSM handoff."""
    # Same image as the physical IPC capture. Check the instruction witnesses
    # before treating fixed addresses as code, including the vendor branches.
    witnesses = {
        0x42048: '37350400930585941305d004ef00b015',  # IPC 77 registers 0x42948
        0x42984: '3725070013055597eff00fc0ca852686eff0afba11c9',  # BtcChannel enqueue
        0x4bd8c: 'a2450356410088211335050a649d4533',  # queue consumer selects packet family
        0x4bb46: '2b0505075c2181cf084178256316d700',  # match packet type at row +14
        0x4bb8c: '00988505349211b7',  # skip the packet type byte
        0x4bb0e: '144093950a01c1814a8552868296',  # call the handler pointer at row +0
        0x4dbec: 'b75507002d469385851910a12e858280',  # 11 opcode groups at 0x75198
        0x4e3cc: '1305f1009d9029388345f1001356a400a2865d3429c5aa84',
        0x4e400: '380091472685ce854a86a28602c47d380dc9',  # owner selection before unpacking
        0x4e442: '2245a6852286ce864a870d3d',  # call the common command unpack/dispatch path
        0x4dccc: '035845000b20184d9308c8fa0bd31811',
        0x4dd24: '0b0d184d9305200c631eb800',
        0x4dd48: 'ba8681453e87ddbd',
        0x4dc44: '40994e2136840b8705391305000c6383a5028b9415790822a28500993a866f40605c',
        0x4e27e: '409b2a89aa21ba8a368ab289ae84d53e05c92a8463020a048824098905e9',
        0x4e2ca: 'd4442285d6855286829661fd13960929ca85a286009b370505007d1509a06f109452',
    }
    for address, encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(address, len(code)) != code:
            raise ValueError(f'unverified bmic HCI ingress instructions at {address:#x}')
    if image.read(0x71975, 11) != b'BtcChannel\0':
        raise ValueError('unverified bmic HCI receive queue name')

    packet_table, packet_count = struct.unpack('<II', image.read(0x8744, 8))
    if packet_table != 0x8804 or packet_count != 3:
        raise ValueError('unverified bmic HCI packet table')
    rows = image.read(packet_table, packet_count * 20)
    matches = [rows[i:i+20] for i in range(0, len(rows), 20) if rows[i+14] == 0xa1]
    if len(matches) != 1 or struct.unpack_from('<I', matches[0])[0] != 0x4e37c:
        raise ValueError('unverified bmic SLE command handler')

    opcodes = (0x2801, 0x2802, 0x2811)
    families = list(struct.iter_unpack('<IHH', image.read(0x75198, 11 * 8)))
    selected = [row for row in families if row[2] == opcodes[0] >> 10]
    if selected != [(0x74eb4, 23, 0x0a)]:
        raise ValueError('unverified bmic ISO command family')
    table, count, _ = selected[0]
    descriptors = [struct.unpack('<HHHHIII', image.read(table + i * 20, 20)) for i in range(count)]
    routes = {}
    for opcode in opcodes:
        key = f'0x{opcode:04x}'
        found = [row for row in descriptors if row[0] == opcode]
        if len(found) != 1:
            raise ValueError(f'missing or duplicate bmic HCI descriptor {key}')
        _, storage, owner, length, flags, unpack, _ = found[0]
        if owner != 0x79 or flags != 3 or unpack != group['hci_descriptors'][key]['unpack']:
            raise ValueError(f'unverified bmic HCI descriptor {key}')
        # bseti a2,s3,16 is reached on successful unpack. The ROM call is
        # still a boundary. Per-state and callback matches are image evidence.
        message = opcode | 0x10000
        routes[key] = dict(owner=owner, allocation_size=storage, descriptor_length=length, unpack=unpack,
                           message=f'0x{message:05x}',
                           visible_group_action=group['visible_group_actions'][f'0x{message:05x}'])
    return dict(ipc_message=77, ipc_callback=0x42948, receive_queue='BtcChannel',
                queue_reader=0x4bd72, packet_type=0xa1, packet_handler=0x4e37c,
                group_selector=0x52228, unpack_call=0x4e2d2, rom_handoff=0x90010, commands=routes)


def inspect_bmic_acb_offset(image):
    """Audit the stock 0xfc0b descriptor and the possible Controller write/reply."""
    opcode = 0xfc0b
    families = struct.iter_unpack('<IHH', image.read(0x75198, 11 * 8))
    if [row for row in families if row[2] == opcode >> 10] != [(0x75080, 14, 0x3f)]:
        raise ValueError('unverified bmic vendor command family')
    rows = struct.iter_unpack('<HHHHIII', image.read(0x75080, 14 * 20))
    matches = [(i, row) for i, row in enumerate(rows) if row[0] == opcode]
    if matches != [(0, (opcode, 0x100, 0x21, 0x100, 3, 0x4d88c, 0x4d8d4))]:
        raise ValueError('unverified bmic ACB offset descriptor')
    if struct.unpack('<IIII', image.read(0x8ff8, 16)) != (0x1fc0b, 0x5c8ce, 1, 0x5c856):
        raise ValueError('unverified bmic ACB offset action and selector rows')
    witnesses = {
        0x4d8a4: '03c90400ce94a29928004c00054722c22686ce86953e01c5',
        0x3559a: '5285ef10801e05c92a845285ef100021c165004883a5050b7794a5c43715805923208b0023ac8a00',
        0x35756: '26856d33231aa408',
        0x3b146: '08488b0f05ff6c20b9c55a85efb00fe02a874165832a040109460325050b9305f7fff79aa5c4',
        0x3b19c: 'c16583a5050bb30ab5406373b500ca9a9385349c05450546d68623839b012d2023205c0123ac5b01',
        0x5c874: '2328d60a93053589',
        0x5c894: '83450500d4a06392850213050500a6855441228582962a86c8a0',
        0x5c8d0: '03499501aa8413056010ef30e36c05c9',
        0x5c8e4: '13868401c840a285a30224010e102aa04a85413f',
        0x5c8f8: '944437052200b705030022867d158905ef20280a',
        0x7ccb8: 'efe02bc0',
    }
    for address, encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(address, len(code)) != code:
            raise ValueError(f'unverified bmic ACB offset instruction at {address:#x}')
    reply_call = 0x5c908
    reply = jump_target(reply_call, struct.unpack('<I', image.read(reply_call, 4))[0], link=1)
    return dict(opcode=opcode, descriptor=0x75080, owner=0x21, unpack=0x4d88c,
                action_row=0x8ff8, internal_message=0x1fc0b, handler=0x5c8ce,
                selector_row=0x9000, selector=1, setter=0x5c856,
                value_store=0x5c874, value_address=0x100b0,
                reply_call=reply_call, rom_reply=reply, reply_kind=0x30002,
                schedule_readers=[dict(entry=0x35502, caller=0x35758, read=0x355ae, combine=0x355b2,
                                       schedule_stores=[0x355ba, 0x355be]),
                                  dict(entry=0x3b0ba, caller=0x7ccb8, read=0x3b160, combine=0x3b168,
                                       alternate_read=0x3b19e, alternate_subtract=0x3b1a2,
                                       schedule_stores=[0x3b1bc, 0x3b1c0])])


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


def audit_bmic_host_sections(root, sections, default_archive='libbth_gle.a'):
    variant, host_pin = HOST_PROFILES['bmic']
    base = root / 'headset/interim_binary/socmn2/libs/bluetooth/bth' / variant
    archive_pins = {'libbth_gle.a': host_pin, 'liblivemic_service.a': LIVEMIC_SERVICE_PIN,
                    'libsle_service.a': SLE_SERVICE_PIN}
    archives = {name: base / ('liblivemic_service.a' if name.startswith('bs_') else default_archive)
                for name, *_ in sections}
    for archive in set(archives.values()):
        if sha(archive.read_bytes()) != archive_pins[archive.name]:
            raise ValueError(f'expected pinned bmic archive: {archive}')
    records = []
    with tempfile.TemporaryDirectory(prefix='hi3372-host-offset-') as path:
        for name, symbol, digest, expected_relocs in sections:
            archive = archives[name]
            obj = Path(path) / (name + '.c.obj')
            content = subprocess.check_output(['ar', 'p', archive, obj.name])
            obj.write_bytes(content)
            section = '.text.' + symbol
            command = ['llvm-objdump', '-j', section, obj]
            code = section_bytes(subprocess.check_output([*command, '-s'], text=True), section)
            disassembly = subprocess.check_output([*command, '-dr'], text=True)
            rows = re.findall(r'^\s*([0-9a-f]+):\s+R_RISCV_(\w+)\s+(\S+)\s*$', disassembly, re.M)
            if (sha(code) != digest or any((f'{offset:08x}', kind, target) not in rows
                                          for offset, kind, target in expected_relocs)):
                raise ValueError(f'unverified bmic section or relocation: {symbol}')
            records.append(dict(archive=str(archive), object=obj.name, sha256=sha(content),
                                section=section, section_sha256=digest, relocations=expected_relocs))
    return records


def audit_bmic_b0_host_report(root, image, symbols):
    """Join the Controller event's ROM send target to its pinned Host table row."""
    if (not re.search(rb'^-Wl,--defsym,hci_gle_send_evt_msg=0x000deaaa$', symbols, re.M) or
            jump_target(0x58d54, struct.unpack('<I',image.read(0x58d54,4))[0]) != 0x510f8 or
            jump_target(0x510f8, struct.unpack('<I',image.read(0x510f8,4))[0]) != 0xdeaaa):
        raise ValueError('unexpected B0 follow-up ROM send symbol')
    variant, expected = HOST_PROFILES['bmic']
    archive = root / 'headset/interim_binary/socmn2/libs/bluetooth/bth' / variant / 'libbth_gle.a'
    if sha(archive.read_bytes()) != expected:
        raise ValueError('unexpected B0 follow-up Host archive')
    name = 'gle_aa_iso_con_ui.c.obj'
    obj = subprocess.check_output(['ar','p',archive,name])
    section = '.rodata.g_gle_iso_cbk'
    with tempfile.TemporaryDirectory(prefix='hi3372-b0-report-') as directory:
        path = Path(directory)/name
        path.write_bytes(obj)
        data = section_bytes(subprocess.check_output(['llvm-objdump','-s','-j',section,path],text=True),section)
        relocs = subprocess.check_output(['readelf','-rW',path],text=True)
    table = relocs.split("Relocation section '.rela.rodata.g_gle_iso_cbk'",1)[-1].split('\n\n',1)[0]
    if (len(data) != 88 or struct.unpack_from('<II',data,0x40) != (0x61,0) or
            not re.search(r'^00000044\s+\S+\s+R_RISCV_32\s+\S+\s+gle_aa_iso_iob_report_label_cbk \+ 0$',table,re.M)):
        raise ValueError('unexpected B0 follow-up Host event table row')
    command_sites = (0x78a44,0x78a8c,0x78ad4,0x78b0c)
    action_sites = (0x75360,0x75388)
    if (struct.unpack('<HHHHIII',image.read(0x75008,20)) != (0x2813,0x22,0x5e,6,0,0x71c6e,0) or
            any(struct.unpack('<II',image.read(site,8)) != (0x12813,0x58a46) for site in command_sites) or
            any(struct.unpack('<II',image.read(site,8)) != (0x40158,0x56b68) for site in action_sites) or
            image.read(0x58a96,24).hex() != '03c4990121c0370504009384a901854a1309851515282891' or
            image.read(0x58ab8,28).hex() != 'aa86039504014a868aa23128aaa203a5c90083250a00ed3aa3085a09'):
        raise ValueError('unexpected stock B1 action and scheduling witnesses')
    return dict(controller_event=0x30061, host_event=0x61, host_handler='gle_aa_iso_iob_report_label_cbk',
                rom_send=0xdeaaa, archive_sha256=expected, object=name, object_sha256=sha(obj),
                table_section=section, row_offset=0x40, callback_relocation=0x44,
                b1_candidate_route=dict(command=0x2813,command_descriptor=0x75008,command_sites=command_sites,
                                        member_message=0x40158,action_sites=action_sites,action=0x56b68))


def audit_livemic_acb_offset(root):
    """Pin the stock RX setup through the vendor parameter packer only."""
    return dict(scope='Pinned Host call chain only; Controller consumption, units and resulting phase unverified',
                rx_setup='after stock group creation request, before autorate initialisation',
                raw_offset_by_max_connections={'at_most_2': 40, 'over_2': 80},
                api='sle_set_acb_offset', scalar_bytes=4, parameter_selector=0x0105,
                host_command_word=0xfc0b, parameter_bytes=6, sections=audit_bmic_host_sections(root, ACB_OFFSET_SECTIONS))


def audit_livemic_label_use(root):
    """Separate the stock PHY update selector from IOB member acceptance."""
    sections = (
        ('bs_rx_main_process', 'bs_rx_main_process', '8accb052f6c4739c2a863fa5c264550378863db25d2f326b90d21d1dc537c8ec',
         ((0xcc, 'CALL', 'bs_try_autorate_change_phy'),)),
        ('bs_rx_main_process', 'bs_try_autorate_change_phy',
         '90042951aa48a53f49677683fb4d9a4255232f4378ed36e342f2721e143541b3',
         ((0x4a, 'CALL', 'bs_autorate_phy_can_carry'), (0x56, 'CALL', 'bs_autorate_update_phy'))),
        ('bs_autorate', 'bs_autorate_update_phy', '91ae46863115ac1b831256e71696a0d88a02b107f4f74e183a587fdb9b15c465',
         ((0x10, 'CALL', 'subprocess_iso_get_manager_group_id'), (0x1a, 'CALL', 'remote_get_iso_connect_dev_num'),
          (0x22, 'RVC_BRANCH', '.LBB20_12'), (0x62, 'CALL', 'subprocess_iso_get_manager_member_info_by_conn_id'),
          (0xc4, 'CALL', 'subprocess_iso_phy_update_process'), (0xf2, 'CALL', 'bs_autorate_interrupt_finish'))),
        ('ssf_as_server', 'sle_server_audio_stream_dispatch',
         '3886708eabb12333ce6fbf3c1a2c054a070726234153114aba5e42e5a3920779',
         ((0x6ee, 'CALL', 'sle_iso_connect_response'),)),
        ('subprocess_iso', 'subprocess_iso_phy_update_process',
         'e5c1c0378167492f886f8ab2d071cd46ad123854a6b61d292d7171e2e2048c45',
         ((0x12, 'CALL', 'sle_iso_update_member_label'),)),
        ('subprocess_iso', 'sle_iso_connect_req_cbk', 'aec1498f4a0aaf71bb980ee2673961f82a0b541538ae80ca24ad3748eaf4140c',
         ((0x28, 'CALL', 'sle_iso_connect_response'),)),
    )
    records = audit_bmic_host_sections(root, sections, default_archive='libsle_service.a')
    host = (
        ('sle_srv_isom', 'sle_iso_update_member_label',
         'e1ac1dbaecbc193a76d89bb01bcdc91af28c44d1d7f02d08f05a2fb020e9dbcd',
         ((0x20, 'CALL', 'get_group_node_by_group_id'), (0x32, 'RVC_BRANCH', '.LBB13_6'),
          (0xa6, 'CALL', 'sapi_gle_iso_update_label'))),
        ('sapi_gle_iso_con', 'sapi_gle_iso_update_label',
         '80f68168def02bf9b571ba1cb62f9d9de26c7a74727737857fc61dec89ed710c',
         ((0x28, 'CALL', 'OUTLINED_FUNCTION_X1_2'), (0x42, 'HI20', 'gle_iso_update_label_handle'),
          (0x46, 'LO12_I', 'gle_iso_update_label_handle'))),
        ('gle_isom_core', 'gle_iso_update_label_handle',
         '228430ef1b49d21b5b37a771429ad16cb134be6ef32d18a6a67a4265e47744b3',
         ((0xa, 'CALL', 'gle_dm_iso_get_group_info'), (0x68, 'CALL', 'gle_aa_iso_update_label'))),
        ('gle_aa_iso_con_ui', 'gle_aa_iso_update_label',
         '65cc9f6f086ae56dacae852d9b9c9443addf5a384b4e2e45816f3003d1932fb3',
         ((0x4c, 'BRANCH', '.LBB6_8'), (0x5c, 'RVC_JUMP', '.LBB6_9'),
          (0x68, 'CALL', 'OUTLINED_FUNCTION_X1_13'), (0x70, 'CALL', 'OUTLINED_FUNCTION_X1_9'))),
        ('sle_srv_isom', 'sle_iso_connect_response',
         '64929820c93e5512d3703f5d6bba1002ab1a97ce7498f5be165351c13671c2bf',
         ((0x2c, 'CALL', 'get_group_node_by_conn_id'), (0xee, 'CALL', 'sapi_gle_iso_send_connect_response'))),
        ('sapi_gle_iso_con', 'sapi_gle_iso_send_connect_response',
         '2e4e97e9180ed7394e1ad95946974c37c8e2a3d449b8a19beb871131d545cc79',
         ((0x2e, 'HI20', 'gle_iso_send_connect_response_handle'),
          (0x36, 'LO12_I', 'gle_iso_send_connect_response_handle'))),
        ('gle_isom_core', 'gle_iso_send_connect_response_handle',
         'cac6bb9824fc2d83f940cca2650fac8eb7ffc501ccadc90fcc7392405ec26a18',
         ((0xc, 'CALL', 'gle_dm_iso_get_group_info_by_conn_id'), (0x26, 'CALL', 'gle_iso_send_connect_response_proc'))),
        ('gle_isom_core', 'gle_iso_send_connect_response_proc',
         '10c20a28fcacb3eb9b95a080a337010bfd9da0d657c539224887d98d8154b43f',
         ((8, 'CALL', 'gle_dm_iso_get_member_info_from_group_by_member_id'),
          (0x58, 'CALL', 'gle_aa_iso_send_member_response'))),
        ('gle_aa_iso_con_ui', 'gle_aa_iso_send_member_response',
         '70d243e20889851803642a9f89662281c3094338cb37e1276333cbe75938781f',
         ((0x14, 'RVC_BRANCH', '.LBB8_4'), (0x34, 'RVC_BRANCH', '.LBB8_9'),
          (0x6e, 'CALL', 'pack_hci_gle_par'), (0x7e, 'CALL', 'gle_hci_cmd_send_proc'))),
        ('gle_hci_cmd', 'gle_hci_internal_command_send',
         '06184a42b96e4709550b0a24c046032beaa336aff18082209699cff2b63dc617',
         ((0x16, 'BRANCH', '.LBB13_3'), (0x76, 'CALL', 'gle_hci_command_check_send'))),
        ('gle_hci_send_data', 'gle_hci_command_encode_send_tl',
         '3295473f9e05fd528a632b4b4142edc545e151f1f1b92aee08fb8f2f52e8f44c',
         ((0x84, 'CALL', 'hci_data_send'),)),
    )
    # bs_autorate_update_phy stores 1 at fp-54 in the fp-56 object. The
    # wrapper forwards byte 2 as a0, then the work item carries it to a2.
    # For these non-0xfc00 commands the Host extracts bits 14:0 at +0x1a.
    label_words = (0x63a810, 0x73a814)
    live_type = 1
    accept_word = 0x62a805
    return dict(scope='Static, pinned demo_bmic_rx service and Host branches only. No execution or radio evidence.',
                update_caller='bs_autorate_update_phy', update_api='sle_iso_update_member_label',
                zero_connected_branch=0x22, zero_connected_exit=0xf2,
                accept_caller='sle_iso_connect_req_cbk', accept_api='sle_iso_connect_response',
                phy_update=dict(type=live_type, type_init=0xa6, type_store=0xbc, argument_base=0xc0,
                                type_load=4, work_store=0x82, work_load=0x60, selector=0x4c,
                                host_word=label_words[live_type], opcode=label_words[live_type] & 0x7fff,
                                iob_type=0, iob_opcode=label_words[0] & 0x7fff),
                server_iob_accept=dict(caller='sle_server_audio_stream_dispatch', result_zero=0x6ec,
                                       call=0x6ee, type=0, member_state=3, host_word=accept_word,
                                       opcode=accept_word & 0x7fff, body='member handle LE16'),
                archives={'liblivemic_service.a': LIVEMIC_SERVICE_PIN, 'libsle_service.a': SLE_SERVICE_PIN,
                          'libbth_gle.a': HOST_PROFILES['bmic'][1]},
                sections=records, host_sections=audit_bmic_host_sections(root, host))


def audit_bmic_acb_event_control(root, image):
    """Pair the fixed Host ACB retry command with the bmic descriptor lookup."""
    sections = (
        ('sle_srv_cm', 'sle_set_acb_evt_param', '63f6b2d82bf9b92fcda76f9e1f15a4df43995f47a2917c84925e6ad27c403139',
         ((0x62, 'CALL', 'sapi_gle_set_acb_evt_param'),)),
        ('gle_aa_connect_ui', 'gle_aa_set_acb_evt_param', '4505401eb3c13ea5f0a003e63c8c4f51d242c6f914eebe66e2c615706d177808',
         ((0x02, 'CALL', 'OUTLINED_FUNCTION_X5_18'), (0x0e, 'CALL', 'pack_hci_gle_par'))),
        ('gle_aa_connect_ui', 'OUTLINED_FUNCTION_X5_18', '561b5f1ac0a41a05b5f7092be6784f723ab8f9d565143fe1c7d43c79bea118d8', ()),
        ('gle_hci_cmd', 'gle_hci_internal_command_send', '06184a42b96e4709550b0a24c046032beaa336aff18082209699cff2b63dc617', ()),
    )
    lookup = inspect_bmic_acb_event_lookup(image)
    return dict(sections=audit_bmic_host_sections(root, sections), host_word=0xff9811,
                packet_body='conn_id LE16, event_retry_interval LE16, event_retry_count U8', **lookup)


def inspect_bmic_acb_event_lookup(image):
    # The Host exposes the API, but the active bit-mask feeds the A1 dispatcher
    # a command whose family has no matching row in this signed image.
    witnesses = {
        0x4dbec: 'b75507002d469385851910a12e858280',
        0x4de84: '6ff06fa1',
        0x4d09a: '89c91307450028236307c500fd152107fdf9014582808325c7ff014599cd122309ce014718912bf5a5141e216387d70005071891e368c5fee9bf8280',
        0x4e3d2: '29388345f1001356a400a2865d3429c5',
        0x4e42a: '93852a5d05452286ef507bd511458546814522865932a49b',
    }
    for address, encoding in witnesses.items():
        if image.read(address, len(encoding) // 2) != bytes.fromhex(encoding):
            raise ValueError(f'unverified bmic ACB event lookup at {address:#x}')
    opcode = 0x1811
    families = struct.iter_unpack('<IHH', image.read(0x75198, 11 * 8))
    family = [row for row in families if row[2] == opcode >> 10]
    if family != [(0x74ce8, 16, 6)]:
        raise ValueError('unverified bmic ACB event command family')
    table, count, _ = family[0]
    commands = [struct.unpack('<H', image.read(table + i * 20, 2))[0] for i in range(count)]
    return dict(opcode=opcode, table=table, descriptors=commands, descriptor_present=opcode in commands,
                on_lookup_miss=0x4e42a, miss_status_argument=1,
                scope='pinned signed image dispatch; no live ACB event command or reservation change observed')


def audit_livemic_peer_schedule(root, image):
    """Pin the stock registration preceding connect and the matching table branch."""
    sections = (
        ('bs_rx_main_process', 'bs_rx_main_process', '8accb052f6c4739c2a863fa5c264550378863db25d2f326b90d21d1dc537c8ec',
         ((0x1d8, 'CALL', 'local_device_get_iso_group_id'), (0x1e8, 'CALL', 'sle_set_peer_device_addr_with_type'),
          (0x1f2, 'CALL', 'sle_connect_remote_device'))),
        ('sle_srv_cm', 'sle_set_peer_device_addr_with_type', '39a17e0d2c73f2e9ecd13cd584229e024536f870d49b9dde61c55d1a51a0a433',
         ((0x44, 'CALL', 'sapi_sle_set_clear_peer_device_addr_with_type'),)),
        ('sle_srv_cm', 'OUTLINED_FUNCTION_X5_17', 'dba7fc15371a36de840e0be888ce740eaba8c521e538871e7f5f1d1bb2e800e2', ()),
        ('sle_srv_cm', 'OUTLINED_FUNCTION_X1_9', '043ce1bf91ed5e33105614121bce8f69b09fc1dd923610a8974165605a4953c7', ()),
        ('gle_aa_connect_ui', 'gle_aa_set_peer_addr_with_type', '6c7ec65282b40b7c5e48efea9967be70afd64945dfb11a55db6b170dbcef8b9d',
         ((0x02, 'CALL', 'OUTLINED_FUNCTION_X1_3'), (0x14, 'CALL', 'pack_hci_gle_par'),
          (0x1c, 'CALL', 'OUTLINED_FUNCTION_X1_12'))),
        ('gle_aa_connect_ui', 'OUTLINED_FUNCTION_X1_3', 'a6df7c707fb84de168413d10ee9c7f39f9c64ea6e5d71841f6626318c6f64e95',
         ((0x30, 'CALL', 'memcpy_s'),)),
        ('gle_aa_connect_ui', 'OUTLINED_FUNCTION_X1_12', '1f6694e99f916e54b04fadcfc26e37e5d4113654f4371d81622591b5783db3f1',
         ((0x08, 'CALL', 'gle_hci_cmd_send_proc'),)),
    )
    if struct.unpack('<4I', image.read(0x8fd8, 16)) != (0x1fc20, 0x5c78c, 0x1fc22, 0x5c802):
        raise ValueError('unverified bmic peer schedule action rows')
    for address, opcode in ((0x75148, 0xfc20), (0x7515c, 0xfc22)):
        if struct.unpack('<HHHHIII', image.read(address, 20)) != (opcode, 12, 0x21, 10, 0, 0x71b3e, 0x72007):
            raise ValueError('unverified bmic peer schedule descriptors')
    for address, code in (
            (0x5c7ac, '085093048401135905019319050193d909012685ce854a86ef90bdd72d460de52685ce854a86ef901ddd'),
            (0x5c804, '04512a846105ef90bdcf0dc513d90401ef90dddf'),
            (0x365d2, '231634010b9309010565130505f06aac41652317240123044401'),
            (0x3b146, '08488b0f05ff6c20b9c55a85efb00fe02a874165832a0401')):
        if image.read(address, len(code) // 2) != bytes.fromhex(code):
            raise ValueError(f'unverified bmic peer schedule path at {address:#x}')
    return dict(sections=audit_bmic_host_sections(root, sections), set_opcode=0xfc20, clear_opcode=0xfc22,
                payload='peer address 6B, registration type LE16, group ID LE16', stock_registration_type=1,
                set_record=0x365a2, clear_record=0x36610, group_lookup=0x36504,
                group_lookup_call=0x53126, scope='signed stock LiveMic path; runtime installation and phase unverified')


def inspect_bmic_vendor_tx_boundaries(image, symbols):
    """Verify where the pinned B2/B4 programs hand their buffer to the ROM."""
    match = re.search(rb'^-Wl,--defsym,lm_gle_acb_send_llcp_msg=(0x[0-9a-fA-F]+)$', symbols, re.M)
    if not match:
        raise ValueError('missing vendor LLCP ROM send symbol')
    send = int(match[1], 16)

    # These instructions load the destination arguments and move the packet
    # pointer to a2. Match the instructions before interpreting the JAL sites.
    setup = {0x6aee0: (0x6aed6, 'b705450056852686c18d'),
             0x6aa92: (0x6aa86, '2a8631c1b70545004e85c58d'),
             0x6af04: (0x6aef8, '03a60b0083c609504a85a285')}
    calls = {}
    for address, (begin, code) in setup.items():
        if image.read(begin, address - begin) != bytes.fromhex(code):
            raise ValueError(f'vendor LLCP argument setup differs at {address:#x}')
        calls[address] = jump_target(address, struct.unpack('<I', image.read(address, 4))[0], link=1)
    if calls[0x6aee0] != send or calls[0x6aa92] != send or calls[0x6af04] != 0x54dec:
        raise ValueError('vendor LLCP send or historical probe call target differs')
    return dict(send_rom=send,
                b2_send=dict(call=0x6aee0, packet_register='a2'),
                b4_send=dict(call=0x6aa92, packet_register='a2'),
                historical_b2_probe=dict(call=0x6af04, destination=calls[0x6af04],
                                         after_send=True, packet_pointer_register='s1',
                                         a2_is_packet_pointer=False))


def inspect_bmic_vendor_precursor(image, send_rom):
    """Pin the B0 precursor producer and the B2 receive prerequisite."""
    witnesses = {
        0x53994: '37050400014b930b8a05370c3800854c930905178282',  # label action sets 0x40170
        0x53966: '130404f6aa86b3e584014e86890b02a103258a006fc06369',  # post member action
        0x7888c: '7001040080920500',  # 0x40170 -> 0x59280
        0x592ac: '930520022bfba51a',  # 34 + 26 * member_count
        0x592d8: '370645002308b51ab3e5c4004e855286',  # a2 = allocated packet
        0x590b6: '1305000ba30009002301c9002300a900135586000d46a301a900',  # B0 envelope
        0x3418c: 'a821838535002b25b5101105a890638a8400',  # B0 checks le16 + 4
        0x56972: '1307100b7116a21198a113578600b0a1b8b1',  # B1 constructs le16 + 4
        0x58f9a: '0325890b19e51305201cefa0ca98232ca90a83459403130620022b74b61a9305201c4e86a286efd0b216',
        0x58ff6: '2685ef00b563854501462308b51a4e85a6854931bdbf',  # cache-success route
        0x58d42: '370503002686ce864a87930515065285009b6f804fba',  # queued event 0x30061
        0x56b9c: '1305100b13062a0293856400aaa01305001092a0caa02285753b',  # B1 length/constructor call
        0x6b150: '0325850b1dc5a285ef80cee9',  # B2 stops when the parent pointer is absent
        0x6b44e: '2a8aa83ccc2cd03ca28685b6',  # member action gets PDU offsets 3..5
        0x6afce: '8bd014208b5f0af083454502639b950203455502d285ef908efb21cdab75354d83c5c507a1cd',
    }
    for address, encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(address, len(code)) != code:
            raise ValueError(f'unverified bmic vendor precursor at {address:#x}')
    send = 0x592e8
    if jump_target(send, struct.unpack('<I', image.read(send, 4))[0], link=1) != send_rom:
        raise ValueError('vendor B0 send target differs')
    return dict(label_member_message=0x40170, b0_action=0x59280, b0_constructor=0x5909a,
                b0_send=send, b0_packet_register='a2', b0_length_base=34, b0_member_stride=26,
                b0_group_offset=4, b0_label_offset=5,
                b0_rx_action=0x58f68, parent_context_offset=184,
                b0_cache_success=0x58ff6, b0_followup_entry=0x58c8a,
                b0_followup_event=0x30061, b0_followup_destination=0x7e0000,
                b1_constructor=0x56970, b1_constructor_call=0x56bb4,
                b1_size_base=34, b1_member_stride=40,
                b2_rx_requires_context=0x6b150, b2_parent_group_member_check=0x6afb8,
                b2_group_offset=3, b2_label_offset=4, b2_member_slot_offset=5)


def inspect_label_group_origin(image, group):
    actions = {row['actions']['0x12810'] for row in group['states'] if '0x12810' in row['actions']}
    if len(actions)!=1:
        raise ValueError('unverified stock label update action')
    action, = actions
    # The compressed call at action+0x1e reaches action-0x2f8 in all
    # three pinned profiles. Check the whole group portion of that callee.
    validator = action-0x2f8
    if (image.read(action+0x1e,8)!=bytes.fromhex('ed312a844e85a285') or
            image.read(validator+4,4) not in (bytes.fromhex('08216521'),bytes.fromhex('0821dd21')) or
            image.read(validator+8,34)!=bytes.fromhex(
                '19cd8345850291c930206398c50003456502136525000b1305032d45209b3d45209b')):
        raise ValueError('unverified stock label origin gate')
    return dict(action=action,validator=validator,branch=validator+0x1e,group_type_offset=38,
                group_member_count_offset=40,rejected_group_types=[1,3],raw_status=11)


def inspect_bmic_label_origin_paths(image, origin):
    """Trace the group origin read by the stock label-update validator."""
    witnesses = {
        # Both the validator and fixed local setup use the lookup by group ID.
        0x52116: 'ef12d009ab05f8048c4189c903c74502630aa700',
        0x52af0: '4e859934',
        0x5253c: '0821e13e0e192a848d4503c9f4001219',
        # The incoming context lookup compares the parent and the group ID.
        0x6b150: '0325850b1dc5a285ef80cee9',
        0x537f4: 'c09a2a894821',
        0x536c6: 'ab06c504944285c603d7c6046311b70203c74602631d9700',
        0x53800: '653d2a8419c12285a09a',
        0x53844: '4a85ce852686ed35',
        # A nonempty group skips initialization. Otherwise packet bit 5
        # selects 1 or 3 before the origin is stored at group+38.
        0x53734: '40992e8483c5850291c120992316c40432880d460c2593f5050291c10546ef024031',
        0x53a66: '2303c4021218aa83b744be8b8282',
        # The same group field also selects between distinct slot setup paths.
        0x533c6: '03c56502136525000b170502',
    }
    for address, encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(address, len(code)) != code:
            raise ValueError(f'unverified bmic group origin path at {address:#x}')
    initialized = {'bit5_clear': 3, 'bit5_set': 1}
    rejected = set(origin['rejected_group_types'])
    return dict(local_fixed=dict(lookup=0x52116, store=0x52540, origin=0),
                incoming=dict(lookup=0x536b8, parent_offset=76, group_id_offset=36,
                              parent_cached_parameters_offset=184,
                              initialization=0x53734, skip_if_member_count_nonzero=True,
                              cached_input_byte=8, input_bit=5, initialized_origin=initialized,
                              store=0x53a66, all_initialized_origins_rejected=rejected.issuperset(initialized.values())),
                slot_setup_origin_branch=0x533ce)


def inspect_bmic_fixed_group_reuse(image, group):
    """Check whether stock fixed-group setup can prepare the same incoming group."""
    witnesses = {
        0x539b2: 'c96581478546138845008282',  # local lookup table base 0x12004
        0x536b8: 'c099aa8449653289014613054500ab06c504944285c603d7c6046311b70203c74602631d9700',
        0x51a2c: '6f506371',  # memset_s in the pinned ROM symbol listing
        0x51b74: '13058005ef108bdb29c5aa84d13f930580059306800526850146793d0315a100c96523822403a38234032391a404138545002b05350504c1',
        0x52538: '409caa840821e13e0e192a848d4503c9f4001219a3032503',
        0x52c12: '9385640022850146c935aa89a3813401',
        0x51ac4: '40986c21c166139605018d456314d600c13781452e852098',
        0x52bb8: 'c0982a84082d0d6683457402930616812d46092811c50c4413068402854661380145a098bdb0',
        0x52458: '113109c9854506a1a301350140a1a30225012ca1209a',
    }
    for address, encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(address, len(code)) != code:
            raise ValueError(f'unverified bmic fixed-group reuse at {address:#x}')
    for address, end, digest in (
            (0x52538, 0x525f2, '700f6d39058fb8f5c612e1950338a889351ea92979fce2dfa02b1279f34a8583'),
            (0x52adc, 0x52bb4, 'd4255bc9fa8e3fe4c0fa800808313bd35fab5556b5763c2ce72e7e7ce28d931d')):
        if sha(image.read(address, end - address)) != digest:
            raise ValueError(f'unverified bmic fixed-group setup body at {address:#x}')

    command = '0x12811'
    initial_actions = {row['state']: row['actions'][command] for row in group['states']
                       if command in row['actions']}
    fallback = group['group_callback']['actions'].get(command)
    if initial_actions != {0x149: 0x52be0} or fallback != 0x52bb8:
        raise ValueError('unverified bmic fixed-group dispatch')
    return dict(group_table=0x12004,
                incoming_lookup=dict(entry=0x536b8, parent_key_offset=76, group_id_offset=36),
                fresh_group=dict(zero_init=0x51b8e, parent_key=0),
                fixed_setup=dict(entry=0x52adc, parameters=0x52538, writes_parent_key_in_setup_bodies=False,
                                 origin=0, member_count_reset=0, initial_state=0x149),
                later_group_fallback=dict(entry=fallback, hci_result=0x2811, raw_status=11),
                scope='Pinned bmic initial setup, incoming lookup and visible group callback')


def inspect_bmic_label_producers(image):
    """Distinguish alternate stock label commands at the actual TX selector."""
    command_routes = {
        0x2810: (0x74f68,0x42,0x79,2,0x4d834,0x51f60,0x52010),
        0x2814: (0x75030,0x14,0x5e,0,0x71c81,0x56308,0x563c6),
    }
    routes = {}
    for opcode,(entry,storage,owner,flags,unpack,handler,call) in command_routes.items():
        if struct.unpack('<HHHHIII',image.read(entry,20))!=(opcode,storage,owner,5,flags,unpack,0):
            raise ValueError(f'unverified bmic label command {opcode:#x}')
        if jump_target(call,struct.unpack('<I',image.read(call,4))[0],link=1)!=0x6a956:
            raise ValueError(f'unverified bmic label enqueue at {call:#x}')
        routes[f'0x{opcode:04x}'] = dict(descriptor=entry,owner=owner,group_action=handler,enqueue=call)
    for entry in (0x78a5c,0x78aa4,0x78af4,0x78b1c):
        if struct.unpack('<II',image.read(entry,8))!=(0x12814,0x56308):
            raise ValueError(f'unverified bmic alternate label action at {entry:#x}')
    witnesses = {
        0x56382: '930c55165bd52d80',  # copy the same internal event 0x40165
        0x563ba: '23269dff5e85d2855a86363cef400159',
        0x6a9b0: '8355ea0037b60600130606a08ea08325ca002394340123a22401aea044d150cd',
        0x6aa6c: '03560b000b04065e0b1716799d20ef702ee221a0b928efb09e9a',
        0x520d2: '1305400b2210a28513d6890108a003850400',  # writes opcode B4
        0x5645e: '1305500b2210a28513d6890108a00385',  # writes opcode B5
        0x6b19a: '370539009305400b458d2310b100a2852ac62685',  # B4 tag in a schedule operand
        0x6b1cc: 'efb03cd0',  # calls scheduler, not LLCP TX
    }
    for address,encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(address,len(code))!=code:
            raise ValueError(f'unverified bmic label producer at {address:#x}')
    if struct.unpack('<II',image.read(0x786d4,8))!=(0x40165,0x6aa28):
        raise ValueError('unverified bmic common label send action')
    if struct.unpack('<II',image.read(0x7832c,8))!=(0x800b4,0x6b30e):
        raise ValueError('unverified bmic B4 receive action')
    targets = {0x6a956:[0x52010,0x563c6],0x5209c:[0x6aa7a],0x5642a:[0x6aa82]}
    direct = {address:[] for address in targets}
    start,end = 0x24000,0x7da10
    text = image.read(start,end-start)
    for offset in range(0,len(text)-3,2):
        word, = struct.unpack_from('<I',text,offset)
        if word & 0xfff != 0x0ef:  # JAL ra
            continue
        target = jump_target(start+offset,word,link=1)
        if target in direct:
            direct[target].append(start+offset)
    if direct!=targets:
        raise ValueError('unverified bmic direct label call sites')
    return dict(routes=routes,shared_queue=0x6a956,shared_event=0x40165,send_action=0x6aa28,
                by_owner={'0x79':dict(opcode=0xb4,constructor=0x5209c),
                          '0x5e':dict(opcode=0xb5,constructor=0x5642a)},
                b4_receive_action=0x6b30e,b4_schedule_operand=0x6b19e,b4_schedule_call=0x6b1cc,
                direct_jal_candidates={f'{address:#x}': sites for address,sites in direct.items()},
                scope='Pinned controller instructions and explicit dispatch entries')


def inspect_bmic_vendor_response_states(image, symbols, group):
    """Separate the long B2 accept state from the group label-update gate."""
    witnesses = {
        0x6b11e: '83d5e94f2285efa0ced09305b0141306c01e4a85ef40b26003d5e94fefa0eed4',
        0x55642: '9305040a239024012686ca861947aea08305754fccb0c9650345854fef02006cb705030008419385850303054502c8a037057b003365a900809921a0',
        0x55688: '40992a844537930530151306d041aa84d13eef02a0661306e041f936b7053900370504001306401fc18d00991305f516',
        0x6f094: '2a842105e52048c013050401f52048c437f5060093050015a2861305a5062ea8b705390048c88a204d8db705090008c0',
        0x6f0c4: '1386a556930590038a20ef10c250',
        0x557bc: '03158501130505f69319050193d909014e85b93daa8437053900b3e5a900370504001305f516efb0a360',
        0x51c96: '0149130a2015ab042403',
        0x51cac: '0345255069fd03d52901e31a45fd',
        0x51c3e: '1d2019cd2a840355c54fef208bc309c92a290b14054b2a281305e5ea13351500a098',
        0x51c6c: '0821652119cd8345850291c930206398c50003456502136525000b1305032d45209b3d45209b',
        0x51cc4: '03c5594f69d19385c90703c685fb6395ca009021058a11e67d159385c50475f55db7',
        0x5253c: '0821e13e0e192a848d4503c9f4001219a3032503',
        0x52af0: '4e859934',
        0x53738: '83c5850291c120992316c40432880d460c2593f5050291c10546ef024031',
        0x53a66: '2303c4021218aa83',
        0x53844: '4a85ce852686ed3503c5590283451100835621004a86ef10b054',
        0x5571a: '052593051015130660455685993613858a019305b00213067045353e0144',
        0x5573a: 'd12bef02c0569385bb23efe05aa44a85eff04fc52a8409c5',
        0x55cc0: '37053900b70504003365a9001386a514aa856fa0c331',
        0x551e2: '40984a258d3601452098',
        0x55204: '8355450c81e50345651b15c903c504500b020522ef00d036930520151306203626859920ef02d02d130630368120',
        0x51f76: '268502c402c202c0ed312a844e85a285ef20545f19c4',
        0x52060: 'c099ad452a89ef205451',
    }
    for addr, encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(addr, len(code)) != code:
            raise ValueError(f'unverified bmic vendor response instructions at {addr:#x}')

    def jump(address, link=0):
        return jump_target(address, struct.unpack('<I', image.read(address, 4))[0], link=link)

    rom_calls = {
        'hci_gle_send_evt_msg': jump(jump(0x55684)),
        'fsm_trans_state_ext': jump(0x5526c),
        'btc_timer_set': jump(0x556b8),
        'fsm_register': jump(0x6f0ce, link=1),
        'btc_timer_cancel': jump(0x557e2, link=1),
        'dm_gle_send_status_evt': jump(0x52066, link=1),
        'evt_task_gle_acb_add_instant_prog': jump(0x54e2c, link=1),
    }
    for name, address in rom_calls.items():
        pattern = rb'^-Wl,--defsym,' + name.encode() + rb'=0x([0-9a-fA-F]+)\r?$'
        rows = re.findall(pattern, symbols, re.M)
        if len(rows) != 1 or int(rows[0], 16) != address:
            raise ValueError(f'unverified bmic vendor response ROM call {name}')

    getter = decode_table_getter(image, 0x6f18c)
    state_rows = list(struct.iter_unpack('<HHI', image.read(getter['address'], getter['count'] * 8)))
    states = {state: (count, address) for state, count, address in state_rows}
    if len(states) != len(state_rows) or states.get(0x153) != (4, 0x9c44):
        raise ValueError('unverified bmic member accept state table')
    actions = dict(struct.iter_unpack('<II', image.read(0x9c44, 32)))
    if actions != {0x12805: 0x557b8, 0x12806: 0x55900, 0x8001e: 0x6ede0, 0x4016f: 0x5595a}:
        raise ValueError('unverified bmic member accept state actions')
    scheduled_count, scheduled_base = states[0x151]
    scheduled = dict(struct.iter_unpack('<II', image.read(scheduled_base, scheduled_count * 8)))
    if scheduled.get(0x4014a) != 0x551e2 or scheduled.get(0x80003) != 0x551ec:
        raise ValueError('unverified bmic scheduled-member completion actions')
    label_actions = {row['state']: row['actions']['0x12810'] for row in group['states']
                     if '0x12810' in row['actions']}
    if (label_actions != {0x14a: 0x51f60, 0x14b: 0x51f60, 0x14c: 0x51f60} or
            group['group_callback']['actions'].get('0x12810') != 0x52060 or
            struct.unpack('<II', image.read(0x786d4, 8)) != (0x40165, 0x6aa28)):
        raise ValueError('unverified bmic label-update group actions')

    # The service passes the stored operand into the same callback that the
    # stock B2 producer registers. Only the zero branch can enter 0x152 here.
    initiator = {
        0x5516a: '03c5494f2bf5a94c2c5103554506898d4e852be6057ca285ef50913811c9',
        0x6ad70: '23a03b0123928b0183854a4f2383bb0023227503',
        0x6aef8: '03a60b0083c609504a85a285ef909eee',
        0x54e00: '37053900a68523102101418d2ac64e85ef6095452ac237550500854526c4130545d92308b1008a852aca4e85ef601536',
        0x54d94: 'c099aa8405650345058a24906379a40222852e89353705c53a29130510156311a702371556882686ca86930535160545eff0cabc2285630f09008099f9b3a099',
        0x54d48: '40992a846137aa84034505500b020522ef10c00293052015130600212685993bef02d0791306',
    }
    for addr, encoding in initiator.items():
        code = bytes.fromhex(encoding)
        if image.read(addr, len(code)) != code:
            raise ValueError(f'unverified bmic initiator instant path at {addr:#x}')

    return dict(
        b2_long=dict(action=0x6b0cc, internal_event=0x30038, event_bytes=6,
                     event_post=0x55630, next_member_state=0x153, transition=0x55688,
                     timer_message=0x4016f, timer_raw=500),
        member_accept=dict(fsm_type=0x39, table=getter, state=0x153,
                           actions={f'0x{msg:05x}': address for msg, address in actions.items()},
                           accept_status_is_separate=True, scheduled_state=0x151,
                           direct_start_call=0x5574a, deferred_registration=0x5571a,
                           ready_message=0x4014a, ready_action=0x551e2,
                           native_event_message=0x80003, native_event_transition=0x55226,
                           ready_state=0x152),
        label_update=dict(group_actions=label_actions, requires_selected_member_state=0x152,
                          state_check=0x51cb2, fallback_action=0x52060, fallback_raw_status=11,
                          b4_message=0x40165, b4_dispatch=0x6aa28,
                          # 0x51c86 makes the non-equal branch to 0x51c92.
                          # Equality falls through to the return of status 11.
                          gate=dict(group_type_offset=38, local_fixed_group_type=0,
                                    rejected_group_types=[1, 3], group_member_count_offset=40,
                                    remote_group_type_store=0x53a66,
                                    requires_active_parent_state=0x4b, update_flag_offset=1282,
                                    member_slot_count_offset=1269, member_slot_identity_offset=52,
                                    member_slot_valid_offset=124, member_slot_stride=76)),
        initiator_instant=dict(registered_at=0x54e2c, callback=0x54d94, member_probe=0x54dac,
                               required_member_state=0x151, zero_operand_state=0x152,
                               nonzero_operand_schedule=0x54b9e, operand_mask=0x3fffffff),
        rom_calls=rom_calls)


def inspect_bmic_vendor_radio(image):
    """Pin the byte fields consumed by the conditional WS63 radio comparison."""
    witnesses = {
        0x4d6a0: '13056b14a9284df513055b1689284df113054b18a92049fd13053b1a892049f913052b1c2d2849f513051b1e0d2849f1',
        0x52320: 'aa9503c545180b53050303c5351a0b42050301458280',
        0x52a10: '83064418a38ad5028306341a238bd50283066414a38bd50283065416238cd50283060420a38cd5028306f421238dd5028306e423a38dd5028306d425238e',
        0x553f6: '034514030d89a38aa402030514032b652544238ba402034504033d89a38ba402034504031181238ca402030514032b654544a38ca402034514031981238da402',
        0x591d2: '0385a4ff8385b4ff050a2b25b50868a4038584ff838594ff0386c4ff8386d4ff2b25b5042b25c5082b25d50c68b4',
        0x52668: '9305050413086503930415079306a503130735079307850329a89305e50313085503930405079306950313072507930775038a2103c90700030707008022842083450800014619c113064500',
        0x526c2: 'efc0c5682300a1000145a285efc0056a2301a1002685efc0456ca301a1002685efc0856c2302a1000145ca85e931a300a1000a85efc0a56e',
        0x5291c: '22853d3b1305d5079309d007b3553503779535c73335a000338aa5008145b30a3a0333d53a03239ca4042285113b83d544053385aa40239ca4062285f7153ac7b3d53503b3893503239d',
        0x590f6: '03a5c9508d3103a509519305c9000d469939485c03c6b90383c6c9030c5c834794021357c5002ba5a5282b26c7102b26d6188306a4024a84ab27f620db09e44013578501418121825b0eb45ea181c1830cb050b074b038b028a0',
        0x55452: '13052403834554035b4645008981aba5c50cabe5055aeebc8345740310213421ab25b610aba5d520abe5755a2390b404',
        0x55482: '8345340303462403ab25b610abe5055a2391b404834554030346440383463403ab25b610c205aba5d510abe5d55a2392b404',
        0x554c4: '2c3128212b25b5102b654552239ca4040345b4038345a4032ba5a5101375f51f239da404',
        0x55560: '13059a009385c95015281305ca00938509512d20',
        0x6ae54: '1384b50013060576a945a94622851934',
        0x6b0fe: '2cd24c219d89a381b95048211d8909e91385097613863402a945a946efb01101',
        0x54bc0: '832a05065285ef60fea249cd',
        0x3eb22: '2322240723202409',
        0x35f76: '0c213021143593f5e50f0ca19375f60b13f6f6032ca110b58280c0993284b022',
    }
    for addr, encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(addr, len(code)) != code:
            raise ValueError(f'unverified bmic vendor radio field at {addr:#x}')
    instant_witnesses = {
        0x33cbe: 'ed3daa892285eff0ccf42a8913f5e40fb1458b8104019d4509448b0105022e84eff02cbf83a5491b0329c9008dc10396c9048a29329401cd03a609098c4d6364b600089429a0918df715a4c42e8483a409062090eff06cbf779984c42b65097c',
        0x527d8: 'b1c92e84814993040505130ad007',
        0x52828: '5dfc11a081494e85',
        0x5298e: '8345944f239ba4044a85e618353d239ea40423920406',
        0x53502: '5a85ef10903025e11145d531',
        0x54cd8: '6f50a515',
        0x54e32: '40993284ae84453583c5444f0317e4025059abf5b44c8396c5053305d70019ca5a2a28926379e600ac452e952892e36ee6fe11a00147198d09462890',
        0x54f0e: 'c09aae8489453689328aaa89efe0fdd92a8603c5',
        0x54f4e: 'ab752a4d83d6450603d7c505b2963387e640abe6067cb4d1ab66077c74c5',
        0x54f7e: '7845b7050020b7060040b307e640abe7077c63f7f500b307c740abe7077cfc8ffd160ba907010059b307e400b304f640f58c63f695003387c740758ff88c33f7d7008bb9f401ab752a4d83d7c5053e97f98e0357ca4fb4d1',
        0x5501a: '6d39ef02d05013068002ef02b04f8145032a0500231e544f0305ea04a3010450230aa44e',
        0x5505a: '8344444f5685a2855286f933ab75944c2286a6862392a5065685d285613d',
        0x6ae0a: 'ab76d54cb45213d406015b83d740a0a313d48601a182a0b394b3',
    }
    for addr, encoding in instant_witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(addr, len(code)) != code:
            raise ValueError(f'unverified bmic B2 instant source at {addr:#x}')
    group_phase_witnesses = {
        0x52116: 'ef12d009ab05f8048c4189c903c74502630aa700ef12500d75d629a0ef123014f5f121a06303a70081452e85',
        0x52578: '1305f00f6ab4',
        0x534b8: '22852536952b89c45285a685c139e9a8228549370345',
        0x5344c: '4c992a845d3908208120',
        0x53106: 'c09aaa84082165347235aa891305f00f631aa60203d924044a85c13b13055504ef30eebd0dc52a846a258545ef30aed76820d620373abe8b05c593053ae49304800215a03735be8b930535d91da83735be8b930595dd05450d284e85809a91bf9305bae1d14405454a86ef100b82084883d5490426953376b5029305bae72397c902',
        0x530b8: 'c8982a843705000237067a0002d002cc8355240483564404130565092ace09452ac82aca0a85d18d36c436c62300d1020b610105ef302fd50a85ef305fb0e24509e503554404b3f5a5026eb4a898',
        0x36518: '33849900683009c94a246307550119464a85a285713711c593840402e39244ff01442285209b',
        0x366da: '6c31bdc56e25639555074e25639245072a86',
        0x3672a: 'b37578038358a5002390220119464a870cc9',
        0x355d0: '4e85a6854a86ef10a0212a84',
        0x3b1d8: '4e85d2854a866fb02fe10000',
        0x367f0: 'c166130745019386c6fa3336c700ab85b60af0a188c9371680590326c6242b66064bd2ad8280',
        0x46c1e: '2537aa84224508cc8b9204052285353e81443715da8a2686930535460545efd0cbd42285193226852499',
        0x467ce: 'c848cc4403a4c9002e9539a0c844cc4811463365c50a2e952ac430004e85a685813771dc22453375850223aca900',
        0x469dc: '83a50a0188542287b2959386f5ffda8521331de1',
        0x46a34: 'e3697af7154401c5014423ac4a0131372285209e',
        0x54ab0: '13061013312023972403a099',
    }
    for addr, encoding in group_phase_witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(addr, len(code)) != code:
            raise ValueError(f'unverified bmic group phase source at {addr:#x}')
    return dict(offsets_include_llcp_envelope=True,
                b0_pid=dict(offsets=[9, 12], width=24, rx=0x55560, tx=0x590f6),
                b0_period=dict(start_bit=120, width=20, count=2, tx=0x59108),
                b0_phy=dict(frame_bits=[384,388],bandwidth_bits=[392,394],pilot_bits=[396,398],
                            dli_body_offsets=dict(frame=[26,27],bandwidth=[28,29],mcs=[30,31],pilot=[32,33]),
                            member_offsets=dict(frame=[55,56],bandwidth=[53,54],mcs=[112,113],pilot=[57,58]),
                            unpack=0x4d6a0,bandwidth_range_check=0x52320,member_copy=0x52a10,
                            pack=0x591d2,rx=0x553f6,airtime=0x5265c,rom_airtime=0xaede0,
                            slot_stores=[0x52942,0x52964],common_first_guard_us=125),
                b0_sdu=dict(start_bits=[400,413], width=13, rx=[0x55482,0x55496], stores=[66,68]),
                b0_pdu=dict(start_bit=426, width=13, count=2, rx=0x55452),
                b0_slot=dict(start_bits=[452, 464], width=9, rx=0x554c4),
                b2_map=dict(offset=11, length=10, selector_offset=10, selector_mask=7,
                            select_value=0, tx=0x6ae54, rx=0x6b11a, reserved_filter=0x35f76),
                b2_candidate_instant=dict(offset=6, length=4, member_offset=96,
                                          rx=0x6b0fe, scheduler_call=0x54c36, scheduler_store=0x3eb22,
                                          tx_load=0x6ae0e, tx_construct=0x5500c,
                                          tx_phase_helper=0x54e32, tx_phase_store=0x5506e,
                                          tx_parent_binding=dict(env_lookup=0x54cd8, rom_get_env=0xa9e32,
                                                                 record_load=0x54e42, record_offset=52,
                                                                 group_phase_offset=46, record_phase_offset=20,
                                                                 member_parent_offset=1276),
                                          tx_phase_offset=100, tx_scheduler_input=0x54f1a,
                                          tx_instant_stores=[0x54f64, 0x54fd4],
                                          tx_basis=dict(helper=0x33cb8, event_word=12, link_word=96,
                                                        multiply_add=0x33d16, modulo_bits=30),
                                          tx_member_part=dict(helper=0x527d6, zero_index_branch=0x527d8,
                                                              store=0x5299c, offset=92)),
                b2_group_phase=dict(group_field_offset=46, unassigned=255, initialise=0x5257c,
                                    clear=0x54ab6, vendor_create_call=0x534ca, selector=0x53106,
                                    preserve_assigned_branch=0x53116,
                                    existing_schedule=dict(lookup=0x36504, link_key_offset=69,
                                                           key_bytes=6, refresh=0x366ac, phase_word=16,
                                                           flag_offset=6, add_if_set=40, add_if_clear=20,
                                                           modulus_field_offset=68, store=0x53184,
                                                           flag_writer=dict(entry=0x367f0, store=0x36802,
                                                                            first_issue_paths=[0x355d0,0x3b1d8],
                                                                            predicate='(a0 + 20) < a2, unsigned RV32',
                                                                            cache_phase_store=0x36804)),
                                    new_schedule=dict(call=0x53164, helper=0x530b8, selection=0x46bf6,
                                                      selection_output_offset=24, store=0x53102,
                                                      trace_resume=0x53104, link_after_select=0x530f6,
                                                      create_caller_resume=0x53452, group_id_field_offset=36,
                                                      primary=dict(call=0x46c1e, interval_check=0x469ec,
                                                                   request_length_offset=16, output_store=0x46a3e),
                                                      fallback=dict(primary_raw_result=5, branch=0x46c26,
                                                                    call=0x46c2c, output_store=0x467f8,
                                                                    reported_result=0)),
                                    combine_with_member_at=0x54e4c))


def inspect_bmic_tx_pool(image):
    """Pin the data area separately from the low EM control and SED tables."""
    regions = {
        (0x36b90, 0x36bc4): '66b02a0e7746f402026b90338985827cbe80bf292fca9e09fad9c3a0cee48cea',
        (0x494c6, 0x49522): 'eb562491a2d0fa37d075688b7dcbc24e4e172664b2b1be52504f12c60be24c9a',
        (0x4e488, 0x4e4c0): 'e56e803a05dbeb4557197b4c7a54353d8565eed6c0f4a4e803c720627bc6b14f',
        (0x4e512, 0x4e568): 'e1528d5aadfc04533e1f304687f5454913527f0d1fe331bd700d5e51c118925e',
        (0x4e5ea, 0x4e6c6): '0a7a15317b4ba4cf1a5e1bd911c69371d8d417bfaf2bd48e27f469f414fa128c',
        (0x4e772, 0x4e796): '5c8a83508939c2568f80014d2c9e485f21561b2b4292a7f7982a20849c35af17',
        (0x3bbdc, 0x3bc42): '689f936c86e17a2003fb74216ddd4d27f045ff3622aedb9430a5175112d38d3c',
        (0x3c3f8, 0x3c4fc): 'f0e9ba40a67125489e0664fee1be98950edb21b449a5b8f87e88cc4170113497',
    }
    for (start,end), digest in regions.items():
        if sha(image.read(start,end-start)) != digest:
            raise ValueError(f'unverified bmic TX pool code at {start:#x}')
    base, count = struct.unpack('<IB',image.read(0x8368,5))
    if (base,count)!=(0x19a68,8):
        raise ValueError('unverified bmic TX pool initializer')
    return dict(scope='signed initializer and code, not a live pool read',
                table_offset=image.file_offset(0x8368,5),base=base,count=count,
                end=base+1492*count,stride=1492,node=0x11120,node_stride=16,
                dli_extent=26,psn=32,offset=34,sdu_field=38,gle=60,
                txpd_word_bytes=4,regions=[(a,b) for a,b in regions])


def inspect_bmic_header_length(image):
    """Bind the bmic 2811 setup write to the code using that global byte."""
    witnesses = {
        0x9d6c: '11280100e02b0500',
        0x52be0: '409a2a842a890d665b4584019306168101466c34e53715c9aa842285eff02febbd4911cd2285eff06ffb11c90145ef60ff91',
        0x4952c: '409ac5692a84370988880545094683c419c09305b92ca2862687efb05de2a38089c0',
        0x494ee: '83451bc0903480a40d057199',
        0x52a60: '834417c0a697febd83978610834417c0a697',
        0x3bc0c: '03471dc050c814c80316ab0183462b02158eb306e60013f6d70f56a070a0b492504133e5b501a285198d2a9656853d3d',
        0x3ba78: 'c09bc5692e8b3689b28483c519c00b8d05050b943502',
        0x3bb5a: 'a09b',
        0x3c414: '83c717c0',
        0x3c448: '1d8d09814aa0',
        0x3f72a: '83c51ac08b89',
        0x3f772: '03c51ac03385a940',
        0x3f7e4: '83cb15c083a5841503c644172b752549338c7a41',
        0x3c950: '835765087abdd83ae58f7d8b2ba7e7102313e508',
    }
    for address, expected in witnesses.items():
        if image.read(address, len(expected)//2) != bytes.fromhex(expected):
            raise ValueError(f'unverified bmic header length witness at {address:#x}')
    return dict(scope='static 2811 validated branch only, no media-time value or RF ownership proof',
                action=dict(message=0x12811,entry=0x52be0,call=0x52c0e,argument=0),
                setter=0x4952c,store=0x4954a,byte_address=(17<<12)-1023,
                allocator=0x494ee,pdu_budget=[0x52a60,0x52a6c],
                prepare=0x3bc0c,fill_call=0x3bc3a,fill=0x3ba78,fill_cases=[2,5],other_return=0x3bb5a,
                txpd_address=[0x3c414,0x3c448,0x3c44a,0x3c44c],rx=[0x3f72a,0x3f772,0x3f7e4,0x3f7f4],
                file_offsets={hex(a):image.file_offset(a,len(v)//2) for a,v in witnesses.items()})


def inspect_bmic_vendor_crc(image):
    """Pin B0 CRC fields through the stock child SED initializer."""
    witnesses = {
        0x529a4: '413ea8d4e8d41145239a040623990406238b',
        0x59152: '93058400114603a58906013103a5c9069305c4001146d53e08281375c50f08a8',
        0x554f8: '0345fa0105892389a4060305fa012b651542a389a406',
        0x55574: '13057a019385840611460d201305ba019385c40611461928',
        0x53252: '03052407e8b00305340788a4',
        0x5328e: '2854352068549385740111460d20',
        0x532de: '03053407e8b00305240788a4',
        0x5331a: '685445372854938574011146593f',
        0x539d8: '2b74b64c9385340111468282',
        0x3fe1e: '03857500a8ac03858500a8bc',
        0x3fe80: '1385c401130634019145914600996f60d429',
        0x3e2b8: '082dc165370481590326c6928356c901ef0230779305200e0441',
        0x3e3e6: '1306f61f8385a401718d2b25b51e2313a4080395c4012aa40385e40148a4a82c09c50385f401a305a40ca099',
        0x54c6e: '4a85d285ef903ef5',
        0x3ebec: '8315a500aea40305c500c8a4',
    }
    for address, expected in witnesses.items():
        code = bytes.fromhex(expected)
        if image.read(address,len(code)) != code:
            raise ValueError(f'unverified bmic CRC initializer at {address:#x}')
    return dict(scope='pinned constructor instructions, no live event or RF proof',
                b0_seed_offsets=[23,27], b0_selectors=dict(offset=31,bits=[0,1]),
                member_seed_offsets=[104,108], member_selector_offsets=[114,115],
                packing_order=[[0,1],[1,0]], parameter_seed_offsets=[19,23],
                parameter_selector_offsets=[7,8], group_tx_seed_offset=28,
                group_tx_selector_offset=26,
                sed_initializer=dict(select_offset=134,select_bit=15,low24_offsets=[10,11,12],
                                     byte4_offset=203,byte4_store_if_selector_nonzero=0x3e40c,
                                     trace_after=0x3e410),
                later_parent_seed_copy=dict(caller=0x54c72,writer=0x3ebec,offsets=[10,11,12]))


def inspect_bmic_vendor_label_timing(image):
    """Pin how the stock label update obtains its internal B4 time value."""
    witnesses = {
        0x4d844: '8920dd3619ed1305140025282ac22800e13e01e9930424002800252026c2e93611c1209a842081cc11042800ef02f01d22c25d3e7df5fd140904e5f8ddb7',
        0x4e24e: '4c0009474a86ce8682824c0005474a86ce8682823389c500',
        0x51eb0: '082d2b05ac04084111cd6c455b552b80ef10701b5ba2aac0',
        0x538b0: '85450357ca0485664445a287b3f5ba0a13850696b74abe8bda863386bb02930557009095b3f9a50a9385ba710545ce942bea047c',
        0x5390e: 'b7050040fd1533066401b386c4403374b600ed8ee3e9a6fe058e6d8e6dd693853a7505454a86a2866d3d',
        0x51f30: '03d50a0081378325c51ba695b3f64501ce855b22d9c0',
        0x51fbc: '1d37693e',
        0x52002: '832a0c006a855a868356c44fd685ef807114',
        0x6a9c2: '2394340123a22401aea044d1',
        0x6aa4e: '832b4b00835a',
        0x520f0: '5b833541b0b113d6890090b1a38fa5fe13d50901a8a1',
    }
    for addr, encoding in witnesses.items():
        code = bytes.fromhex(encoding)
        if image.read(addr, len(code)) != code:
            raise ValueError(f'unverified bmic label-update timing at {addr:#x}')
    return dict(host_body=dict(decoder=0x4d834, header_bytes=3, member_handle_bytes=2,
                               phase_parameter=False),
                scheduler=dict(group_base_load=0x51eba, group_base_offset=76, future_helper=0x53876,
                               minimum_future_guard_raw=2400, whole_group_loop=0x53914,
                               group_period_member_offset=72, association_adjustment_offset=444,
                               recipient_clock_projection=0x51f36, modulo_bits=30),
                tx=dict(queue_site=0x52010, retained_instant_store=0x6a9c6,
                        retained_instant_offset=4, retained_instant_load=0x6aa4e,
                        pdu_instant_offset=6, pdu_instant_store=0x520f0))


def inspect_bmic_sed_map(image, symbols):
    """Check both child map writers. Static reachability cannot identify the active map."""
    # Half-open instruction ranges from the pinned, runtime-mapped bmic.
    spans = (
        (0x54bce, 0x54bd4, '4e9a365de3b93f94edb5be2c2bdf909981e3e50a5cb84d37ee36502eda431a40'),
        (0x54c6e, 0x54c8c, 'b8a8847e53b03c5ee552ddf62c31ed947d3d539cd927442453b8134426d08da8'),
        (0x69c2c, 0x69c60, '655993e68e738b15902186e4fb08209180953f68f32326667dd4a35ac13c024c'),
        (0x3ec16, 0x3ec28, '15b3e7ce102cd916f13adfddd309bcf1ab357128848da4c2b25af932f0695b26'),
        (0x3c614, 0x3c6a2, 'd372cd08668ee55f6f5818ba505796c453071828a6d3f153d9c29ccc22946410'),
        (0x3c6a2, 0x3c738, 'bc1b4f7e795a9cd0099422cc4668c006be87429401def41d3eeb5b5b04f4447a'),
        (0x3c738, 0x3c818, 'a86cd3496fd909673c1543a2df266871000f4a8bb3de27ebc1f40323efe44894'),
    )
    for start, end, expected in spans:
        if sha(image.read(start, end-start)) != expected:
            raise ValueError(f'unverified bmic SED map writer at {start:#x}')
    calls = {hex(pc):hex(jump_target(pc, int.from_bytes(image.read(pc,4), 'little'),
                                     0 if pc in (0x54cd4,0x3ec24,0x3c72e) else 1))
             for pc in (0x54cd4,0x54c72,0x3ec24,0x54c7e,0x69c34,0x54c88,0x3c760,0x3c7b4,0x3c72e,0x3c80e)}
    for pc, name in ((0x54cd4, b'__wrap_lm_comm_get_desc_env'), (0x69c34, b'dm_get_gle_dev_priv_feat')):
        rows = re.findall(rb'^-Wl,--defsym,' + name + rb'=0x([0-9a-fA-F]+)\r?$', symbols, re.M)
        if len(rows) != 1 or int(rows[0],16) != int(calls[hex(pc)],16):
            raise ValueError(f'unverified bmic SED ROM target at {pc:#x}')
    return dict(scope='static conditional writes, no live branch or RF inference',
                spans=[dict(start=a, end=b, file_offset=image.file_offset(a,b-a), sha256=h)
                       for a,b,h in spans], targets=calls, sed_halfwords=[28,30,32,118,120],
                parent_copy_gate=dict(pc=0x3ec16, child_offset=435, value=0),
                rewrite_gate=dict(env_flag_offset=48, flag_mask=64, if_clear=True,
                                  if_set_requires_both=True, env_byte=158+3,
                                  private_feature_byte=3, required_mask=32),
                possible_rewrite=dict(nonzero_return_at=0x54c82, call=0x54c88,
                                      source_offset=1888, copy_offset=448, size=10,
                                      conversion_call=0x3c7b4, final_store=0x3c7ea),
                preserved_last_bit=15, projection_selectors=[0x3c71e,0x3c800])


def inspect_bmic_vendor_event_contract(image):
    """Pin the stock B4 schedule writer and the first event readback boundary."""
    witnesses = {
        0x6aa92: 'efc0e664',  # protected ROM handoff
        0x6aaa6: 'ef6042295a85a120',  # arm response timer, then local post-send handling
        0x6ab0a: '0a208b04055e0b1305790a244c408098b5a5',  # type 121, child and wire clock
        0x6b19a: '370539009305400b458d2310b100a2852ac62685efb09cdd2ac203258903b7f5030022c411919385c50c2ecc8a852ac82685efb03cd0a899',
        0x6b310: '46252a8426851d311dc52685ef90bedd19c92a89034525500dc1',  # parent lookup and update gate
        0x6b3d8: '23090a1a5b45e40114302c303020ab25b6102b25d510ab25b5204e85493b23015951ca850305f4ff230aa94e2685f133',
        0x36f86: '40992e84aa84efc0cca80b05050b0b17050a2685ef40a06519c96a2d01a826854d3511c50325c50e11a00145098c2b65047c2099',
        0x54eea: '6c4528490d8d9305d0073355b50288d0',  # slot span to 125 us units at input +32
        0x3e49a: '6eac8c50232eb41a',  # input +32 to child +444
        0x3f0cc: '409ac5e51319050113590901',
        0x3f108: '2389991aab05b404',
        0x3e922: 'b7d5030037e603006a2c1306c6c0fe10b0c4c8cc138585d0b7e50300938525b0a8c0ecc0',
        0x3cd08: 'c099aa844a21ef60bca57d5925c52a840315450c8345741605052312a40c8b980502',
        0x3e2cc: '9305200e04412b75d6e49306200e',
        0x3ebd2: '0325c5927d162e95ab7485e42b7525e5',
    }
    for address, expected in witnesses.items():
        code = bytes.fromhex(expected)
        if image.read(address, len(code)) != code:
            raise ValueError(f'unverified bmic vendor event contract at {address:#x}')
    return dict(b4_tx=dict(rom_handoff=0x6aa92, local_schedule_tail=0x6ab1a, service_child_offset=8,
                           service_clock_offset=4),
                b4_rx=dict(parent_lookup=0x6b316, member_lookup=0x6b31c, update_gate=0x6b324,
                           schedule_call=0x6b3f4, wire_clock_offset=6, wire_slot_offset=5,
                           member_update_flag_offset=1282, member_active_slot_offset=1268,
                           apply_member_geometry=0x6b406),
                shared_schedule=dict(writer=0x6b186, conversion=0x36f86, modulo_bits=30,
                                     raw_clock_offset=8, converted_clock_offset=4, callback=0x3f0cc,
                                     type10_child_adjustment_offset=30, type11_context_adjustment_offset=236),
                association_adjustment=dict(source=0x54eea, unit_us=125, destination_offset=444),
                initial_event=dict(callback_slot_offset=64, callback=0x3cd08, probe_pc=0x3cd18,
                                   event_child_offset=4, child_attempt_count_offset=196),
                sed_layout=dict(base=0x59810000, bank_offset_word=0x92c, stride=228, cleared_bytes=226))


def inspect_bmic_vendor_envelope(image, descriptors, pre_descriptors):
    """Verify the header prepared for the protected transmit node, before RF."""
    witnesses = {
        0x79e4: '14d60700',  # scheduled LLCP preparation callback in the signed table
        0x520cc: '01462a84b13a1305400b2210a28513d6890108a00385040028b00305794f48a0',
        0x34b44: 'ef501703c164fd14630e950003c529009305200b6302b402838539002b25b510110521a8',
        0x34b68: '2285ef509705630c95002a842d2011c903c529000d052310a9000545209a0145209a22858145ef5057012310a90075152381a900ddb7c0982a8413056100efe03cc52b758506483113551548',
        0x7d630: '29905bc58401838514002b25b510a685289213052100ef704bcf35cd',
        0x7d65a: '832ac50003552100ef50f8b023a4aa003dc50356210085454e85',
    }
    for address, expected in witnesses.items():
        code = bytes.fromhex(expected)
        if image.read(address, len(code)) != code:
            raise ValueError(f'unverified bmic vendor transmit envelope at {address:#x}')
    if (descriptors.get('0x00b4') != dict(total_length_field=10, raw_flags='003800') or
            '0x00b4' in pre_descriptors or any(pre_descriptors.get(f'0x{op:04x}') != row for op, row in (
                (0xb0, dict(total_length_field=242, raw_flags='003800')),
                (0xb2, dict(total_length_field=10, raw_flags='003800'))))):
        raise ValueError('unverified bmic vendor envelope descriptors')
    return dict(program_llcp=0x7d614, length_routine=0x34b3a,
                b0=dict(length_field_bytes=2, header_bytes=4, variable_pre_descriptor=True),
                b2=dict(length_field_bytes=1, header_bytes=3, variable_pre_descriptor=True),
                b4=dict(constructor=0x5209c, constructor_length_byte=0, total_length=10,
                        normalized_length_byte=7, normalization_store=0x34b98))


def inspect_bmic_long_b2_compose(image, symbols):
    """Verify construction of the map-bearing long B2, before native enqueue."""
    witnesses = {
        0x6aea0: 'efe0dfd819cd13054002ef50e20f25cd9305400293064002b5284e85a6851d3f19a8',
        0x6af34: '0146aa846fc0a120',
        0x6adf4: ('c098ef02406693071002ef020064bca1a21198a1ae87ab76d54cb45213d406015b83d740a0a313d486'
                  '01a182a0b394b303064602a38ec7fe0306754f238fc7fe0306454fa38fc7fe2300e55003463550d4231d'
                  '8a93f6860fd18ed4a311c2a0981384b50013060576a945a94622851934228580986fb0ec90'),
        0x6aed6: 'b705450056852686c18defc00620',
    }
    for address, expected in witnesses.items():
        encoding = bytes.fromhex(expected)
        if image.read(address, len(encoding)) != encoding:
            raise ValueError(f'unverified bmic B2 constructor at {address:#x}')
    if not re.search(rb'^-Wl,--defsym,memset_s=0x00087142$', symbols, re.M):
        raise ValueError('unexpected bmic B2 zeroing symbol')
    return dict(opcode=0xb2, encoded_bytes=36, length_offset=2, declared_bytes=33,
                allocate=0x6aeaa, zero=0x6af34, zero_rom=0x87142, constructor=0x6adf4,
                group_offset=3, label_offset=4, slot_offset=5, instant=dict(offset=6, bytes=4),
                channel_selector=dict(offset=10, mask=7, explicit_map_value=0),
                explicit_map=dict(offset=11, bytes=10, normalize=0x35f76),
                zero_tail=dict(offset=21, bytes=15), submit=0x6aee0, tx_rom=0xd70e0)


def inspect_ws63_vendor_baseline(elf):
    """Check the fixed native ACB composer in the deployed 309 comparison."""
    pin = '8ed4d0d05a70645124d66b18515129d8388acaeab79c21058c1aed301f0d2760'
    image = elf.read_bytes()
    if sha(image) != pin:
        raise ValueError('expected the deployed 309 vendor comparison ELF')
    witnesses = {
        0x339c6a: '653fc167fd172a846316f50026857bceffa805a0',
        0x339c86: '5b1485063c205285f517fca8',
        0x339ca2: '28207beecfdb',
        0x339cec: 'b707180083d647282c207bdedff0',
    }
    for address, code in witnesses.items():
        data = bytes.fromhex(code)
        if allocated_bytes(image, address, len(data)) != data:
            raise ValueError(f'unverified WS63 ACB transmit at {address:#x}')
    return dict(elf_sha256=pin, program_llcp=0x339c50, unknown_opcode_freed=0x339c78,
                descriptor_length_offset=2, length_subtraction=3, length_store=0x339c90,
                em_copy=0x339cf6, b0_required_length=56, b0_fixed_descriptor_length=60,
                b0_fixed_descriptor_produces=57, normal_b4_capture_length=7)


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
    group = inspect_group(image, *GROUP_SITES[profile])
    result = dict(image=str(firmware), image_sha256=image_hash, rom_symbols=str(rom_symbols),
                  rom_symbols_sha256=symbols_hash, feature_data_candidate=feature_data, unknown_opcode_filter=unknown,
                  iso_group=group,label_group_origin=inspect_label_group_origin(image,group),
                  **inspect_tables(image,tables))
    if profile == 'bmic':
        result['hci_ingress'] = inspect_bmic_hci_ingress(image, group)
        result['vendor_tx_boundaries'] = inspect_bmic_vendor_tx_boundaries(image, symbols)
        result['label_producers'] = inspect_bmic_label_producers(image)
        result['label_origin_paths'] = inspect_bmic_label_origin_paths(image, result['label_group_origin'])
        result['fixed_group_reuse'] = inspect_bmic_fixed_group_reuse(image, group)
        result['vendor_precursor'] = inspect_bmic_vendor_precursor(image, result['vendor_tx_boundaries']['send_rom'])
        result['vendor_response_states'] = inspect_bmic_vendor_response_states(image, symbols, group)
        result['vendor_radio'] = inspect_bmic_vendor_radio(image)
        result['vendor_crc'] = inspect_bmic_vendor_crc(image)
        result['vendor_header_length'] = inspect_bmic_header_length(image)
        result['vendor_tx_pool'] = inspect_bmic_tx_pool(image)
        result['vendor_label_timing'] = inspect_bmic_vendor_label_timing(image)
        result['vendor_event_contract'] = inspect_bmic_vendor_event_contract(image)
        result['vendor_sed_map'] = inspect_bmic_sed_map(image, symbols)
        result['vendor_envelope'] = inspect_bmic_vendor_envelope(image, result['descriptor'], result['pre_descriptor'])
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sdk-root', type=Path, default=SDK, help='directory containing headset and microphone SDKs')
    p.add_argument('--include-xts', action='store_true', help='also inspect the pinned SDK test image')
    p.add_argument('--feature-snapshot', type=Path, help='archived bmic 0x0403 snapshot with live BT code information')
    p.add_argument('--host-group-completion', action='store_true',
                   help='audit the paired SDK Host completion functions with ar and llvm-objdump')
    p.add_argument('--livemic-acb-offset', action='store_true',
                   help='audit the stock RX role ACB offset setup and parameter packing')
    p.add_argument('--livemic-label-use', action='store_true',
                   help='verify the stock service call sites for member acceptance and PHY label update')
    p.add_argument('--bmic-acb-offset-dispatch', action='store_true',
                   help='audit the pinned bmic vendor descriptor and ACB offset action')
    p.add_argument('--bmic-acb-event-dispatch', action='store_true',
                   help='check the pinned Host retry command against the bmic A1 descriptor lookup')
    p.add_argument('--bmic-b0-host-report', action='store_true',
                   help='join the stock B0 Controller event to its Host ISO label-report callback')
    p.add_argument('--bmic-long-b2-compose', action='store_true',
                   help='verify the stock 36-byte B2 constructor, zeroed tail and native handoff')
    p.add_argument('--livemic-peer-schedule', action='store_true',
                   help='audit the stock pre-connect peer registration and signed cache routes')
    p.add_argument('--ws63-vendor-tx-elf', type=Path,
                   help='compare the fixed ACB composer of the deployed 309 vendor comparison ELF')
    args = p.parse_args()
    try:
        names = ('bmic','standard','xts') if args.include_xts else ('bmic','standard')
        profiles = {name: audit_profile(args.sdk_root.resolve(), name) for name in names}
        report = dict(scope='Static load image tables; running ROM and dynamic dispatch are unobserved', profiles=profiles)
        if args.host_group_completion:
            report['host_group_completion'] = {name: audit_host_profile(args.sdk_root.resolve(), name) for name in names}
        if args.livemic_acb_offset:
            report['livemic_acb_offset'] = audit_livemic_acb_offset(args.sdk_root.resolve())
        if args.livemic_label_use:
            report['livemic_label_use'] = audit_livemic_label_use(args.sdk_root.resolve())
        if args.bmic_acb_offset_dispatch:
            bmic = Path(profiles['bmic']['image']).read_bytes()
            if sha(bmic) != HI3372_CONTROLLER_PIN:
                raise ValueError('unexpected bmic image for ACB offset audit')
            report['bmic_acb_offset_dispatch'] = inspect_bmic_acb_offset(MappedImage(bmic))
        if args.bmic_acb_event_dispatch:
            bmic = Path(profiles['bmic']['image']).read_bytes()
            if sha(bmic) != HI3372_CONTROLLER_PIN:
                raise ValueError('unexpected bmic image for ACB event audit')
            report['bmic_acb_event_dispatch'] = audit_bmic_acb_event_control(args.sdk_root.resolve(), MappedImage(bmic))
        if args.bmic_b0_host_report:
            bmic = Path(profiles['bmic']['image']).read_bytes()
            symbols = Path(profiles['bmic']['rom_symbols']).read_bytes()
            if sha(bmic) != HI3372_CONTROLLER_PIN or sha(symbols) != PROFILES['bmic'][3]:
                raise ValueError('unexpected bmic image or ROM symbols for B0 Host audit')
            report['bmic_b0_host_report'] = audit_bmic_b0_host_report(args.sdk_root.resolve(), MappedImage(bmic), symbols)
        if args.bmic_long_b2_compose:
            bmic = Path(profiles['bmic']['image']).read_bytes()
            symbols = Path(profiles['bmic']['rom_symbols']).read_bytes()
            if sha(bmic) != HI3372_CONTROLLER_PIN or sha(symbols) != PROFILES['bmic'][3]:
                raise ValueError('unexpected bmic image or ROM symbols for long B2 constructor')
            report['bmic_long_b2_compose'] = inspect_bmic_long_b2_compose(MappedImage(bmic), symbols)
        if args.livemic_peer_schedule:
            bmic = Path(profiles['bmic']['image']).read_bytes()
            if sha(bmic) != HI3372_CONTROLLER_PIN:
                raise ValueError('unexpected bmic image for peer schedule audit')
            report['livemic_peer_schedule'] = audit_livemic_peer_schedule(args.sdk_root.resolve(), MappedImage(bmic))
        if args.feature_snapshot:
            bmic = Path(profiles['bmic']['image']).read_bytes()
            runtime = compare_feature_snapshot(args.feature_snapshot, bmic)
            report['archived_bmic_0x0403'] = runtime
            for profile in profiles.values():
                candidate = profile['feature_data_candidate']
                candidate['matches_archived_bmic_bitmap'] = candidate['raw'] == runtime['features']
        if args.ws63_vendor_tx_elf:
            report['ws63_vendor_tx_baseline'] = inspect_ws63_vendor_baseline(args.ws63_vendor_tx_elf)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        p.exit(1, f'{error}\n')
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
