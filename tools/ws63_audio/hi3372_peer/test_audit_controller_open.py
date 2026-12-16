import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import audit_controller_open as audit
from audit_controller_open import MappedImage, inspect_group, inspect_tables, table_getter, unknown_tables


class ImageFixture:
    def __init__(self, regions):
        self.regions = regions

    def read(self, address, size):
        for start, data in self.regions.items():
            if start <= address and address + size <= start + len(data):
                return data[address - start:address - start + size]
        raise ValueError(f'unmapped fixture address {address:#x}+{size}')


class ControllerOpenAuditTest(unittest.TestCase):
    def test_pinned_livemic_label_update_uses_connected_group_and_separate_accept_api(self):
        variant, host = audit.HOST_PROFILES['bmic']
        base = audit.SDK / 'headset/interim_binary/socmn2/libs/bluetooth/bth' / variant
        for name, digest in (('libbth_gle.a', host), ('libsle_service.a', audit.SLE_SERVICE_PIN),
                             ('liblivemic_service.a', audit.LIVEMIC_SERVICE_PIN)):
            path = base / name
            if not path.is_file() or audit.sha(path.read_bytes()) != digest:
                self.skipTest('pinned bmic service archive unavailable')
        report = audit.audit_livemic_label_use(audit.SDK)
        self.assertEqual((report['zero_connected_branch'], report['zero_connected_exit']), (0x22, 0xf2))
        update, accept = report['sections'][-2:]
        self.assertEqual(update['relocations'], ((0x12, 'CALL', 'sle_iso_update_member_label'),))
        self.assertEqual(accept['relocations'], ((0x28, 'CALL', 'sle_iso_connect_response'),))
        self.assertEqual(update['archive'], str(base / 'libsle_service.a'))
        phy = report['phy_update']
        self.assertEqual((phy['type'], phy['host_word'], phy['opcode']), (1, 0x73a814, 0x2814))
        self.assertEqual((phy['iob_type'], phy['iob_opcode']), (0, 0x2810))
        iob = report['server_iob_accept']
        self.assertEqual((iob['call'], iob['type'], iob['host_word'], iob['opcode']), (0x6ee, 0, 0x62a805, 0x2805))
        self.assertEqual(report['archives']['libbth_gle.a'], host)
        with patch.object(audit, 'SLE_SERVICE_PIN', '0' * 64):
            with self.assertRaisesRegex(ValueError, 'expected pinned bmic archive'):
                audit.audit_livemic_label_use(audit.SDK)

    def test_livemic_selector_and_iob_response_require_original_instructions(self):
        variant, _ = audit.HOST_PROFILES['bmic']
        base = audit.SDK / 'headset/interim_binary/socmn2/libs/bluetooth/bth' / variant
        if not all((base / lib).is_file() for lib in ('liblivemic_service.a', 'libsle_service.a', 'libbth_gle.a')):
            self.skipTest('pinned bmic SDK unavailable')
        original = audit.section_bytes
        for symbol, offset in (('bs_autorate_update_phy', 0xa6), ('sle_server_audio_stream_dispatch', 0x6ec),
                               ('gle_aa_iso_update_label', 0x58), ('gle_aa_iso_send_member_response', 0x6a)):
            def changed(text, section):
                code = bytearray(original(text, section))
                if section == '.text.' + symbol:
                    code[offset] ^= 1
                return bytes(code)
            with self.subTest(symbol=symbol), patch.object(audit, 'section_bytes', changed):
                with self.assertRaisesRegex(ValueError, 'unverified bmic section or relocation: ' + symbol):
                    audit.audit_livemic_label_use(audit.SDK)

    def test_bmic_incoming_initialization_only_produces_rejected_origins(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware unavailable')
        image = MappedImage(data)
        group = inspect_group(image, *audit.GROUP_SITES['bmic'])
        gate = audit.inspect_label_group_origin(image, group)
        report = audit.inspect_bmic_label_origin_paths(image, gate)
        self.assertEqual(report['local_fixed']['origin'], 0)
        self.assertEqual(report['incoming']['initialized_origin'], {'bit5_clear': 3, 'bit5_set': 1})
        self.assertTrue(report['incoming']['all_initialized_origins_rejected'])
        for address in (0x52540,0x536ce,0x5374a,0x53a66,0x533ce):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'group origin path'):
                altered = bytearray(data)
                altered[image.file_offset(address,1)] ^= 1
                audit.inspect_bmic_label_origin_paths(MappedImage(altered), gate)

    def test_bmic_fixed_group_setup_does_not_prepare_the_bound_incoming_group(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware unavailable')
        image = MappedImage(data)
        group = inspect_group(image, *audit.GROUP_SITES['bmic'])
        report = audit.inspect_bmic_fixed_group_reuse(image, group)
        self.assertEqual(report['group_table'], 0x12004)
        self.assertEqual(report['incoming_lookup']['parent_key_offset'], 76)
        self.assertEqual(report['fresh_group']['parent_key'], 0)
        self.assertFalse(report['fixed_setup']['writes_parent_key_in_setup_bodies'])
        self.assertEqual(report['fixed_setup']['initial_state'], 0x149)
        self.assertEqual(report['later_group_fallback']['raw_status'], 11)
        for address in (0x51b8e, 0x536ce, 0x5256c, 0x52b9e, 0x52bc8):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'fixed-group'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_fixed_group_reuse(MappedImage(altered), group)
        group['group_callback']['actions']['0x12811'] = 0x52be0
        with self.assertRaisesRegex(ValueError, 'fixed-group dispatch'):
            audit.inspect_bmic_fixed_group_reuse(image, group)

    def test_pinned_livemic_uses_normal_acb_offset_api_with_stock_rx_values(self):
        variant, _ = audit.HOST_PROFILES['bmic']
        service = audit.SDK / 'headset/interim_binary/socmn2/libs/bluetooth/bth' / variant / 'liblivemic_service.a'
        if not service.is_file() or audit.sha(service.read_bytes()) != audit.LIVEMIC_SERVICE_PIN:
            self.skipTest('pinned LiveMic archive unavailable')
        result = audit.audit_livemic_acb_offset(audit.SDK)
        self.assertEqual(result['raw_offset_by_max_connections'], {'at_most_2': 40, 'over_2': 80})
        self.assertEqual((result['api'], result['scalar_bytes']), ('sle_set_acb_offset', 4))
        self.assertEqual((result['parameter_selector'], result['parameter_bytes']), (0x0105, 6))
        self.assertEqual(result['host_command_word'], 0xfc0b)
        self.assertEqual(len(result['sections']), 6)
        first, *others = audit.ACB_OFFSET_SECTIONS
        with patch.object(audit, 'ACB_OFFSET_SECTIONS', ((*first[:3], ((0x86, 'CALL', 'wrong'),)), *others)):
            with self.assertRaisesRegex(ValueError, 'bmic section or relocation'):
                audit.audit_livemic_acb_offset(audit.SDK)

    def test_vendor_send_calls_and_historical_later_probe(self):
        regions = {
            0x6aed6: bytes.fromhex('b705450056852686c18defc00620'),
            0x6aa86: bytes.fromhex('2a8631c1b70545004e85c58defc0e664'),
            0x6aef8: bytes.fromhex('03a60b0083c609504a85a285ef909eee'),
        }
        symbols = b'-Wl,--defsym,lm_gle_acb_send_llcp_msg=0x000d70e0\n'
        report = audit.inspect_bmic_vendor_tx_boundaries(ImageFixture(regions), symbols)
        self.assertEqual(report['send_rom'], 0xd70e0)
        self.assertEqual(report['b2_send'], dict(call=0x6aee0, packet_register='a2'))
        self.assertEqual(report['b4_send'], dict(call=0x6aa92, packet_register='a2'))
        self.assertEqual(report['historical_b2_probe'], dict(call=0x6af04, destination=0x54dec,
            after_send=True, packet_pointer_register='s1', a2_is_packet_pointer=False))
        for data, context in ((b'', 'symbol'), (symbols.replace(b'd70e0', b'd70e2'), 'target')):
            with self.subTest(context=context), self.assertRaisesRegex(ValueError, context):
                audit.inspect_bmic_vendor_tx_boundaries(ImageFixture(regions), data)
        with self.assertRaisesRegex(ValueError, 'argument setup'):
            corrupted = {**regions, 0x6aed6: b'\x00' + regions[0x6aed6][1:]}
            audit.inspect_bmic_vendor_tx_boundaries(ImageFixture(corrupted), symbols)

    def test_pinned_bmic_hci_command_routes(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware fixture is unavailable')
        image = MappedImage(data)
        group = inspect_group(image, *audit.GROUP_SITES['bmic'])
        report = audit.inspect_bmic_hci_ingress(image, group)
        self.assertEqual((report['ipc_message'], report['packet_type'], report['rom_handoff']), (77, 0xa1, 0x90010))
        self.assertEqual([(row['message'], row['visible_group_action']) for row in report['commands'].values()],
                         [('0x12801', True), ('0x12802', False), ('0x12811', True)])
        for address in (0x42050, 0x8812, 0x74ec8, 0x4e2d6):
            with self.subTest(address=hex(address)):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                with self.assertRaises(ValueError):
                    audit.inspect_bmic_hci_ingress(MappedImage(altered), group)

    def test_pinned_bmic_acb_offset_requires_descriptor_selector_store_and_reply(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware fixture is unavailable')
        image = MappedImage(data)
        report = audit.inspect_bmic_acb_offset(image)
        self.assertEqual((report['opcode'], report['owner'], report['internal_message']), (0xfc0b, 0x21, 0x1fc0b))
        self.assertEqual((report['selector'], report['value_address'], report['rom_reply']), (1, 0x100b0, 0xde9aa))
        self.assertEqual([row['read'] for row in report['schedule_readers']], [0x355ae, 0x3b160])
        for address in (0x75080, 0x8ff8, 0x9000, 0x4d8a4, 0x5c874, 0x5c908, 0x355ae, 0x3b19e):
            with self.subTest(address=hex(address)), self.assertRaises(ValueError):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_acb_offset(MappedImage(altered))

    def test_pinned_bmic_b0_precedes_b2_context_use(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware fixture is unavailable')
        image = MappedImage(data)
        precursor = audit.inspect_bmic_vendor_precursor(image, 0xd70e0)
        self.assertEqual((precursor['label_member_message'], precursor['parent_context_offset']), (0x40170, 184))
        self.assertEqual(precursor['b0_length_base'] + precursor['b0_member_stride'], 60)
        for address in (0x7888c, 0x592e8, 0x58fa8, 0x6b154, 0x6b452):
            with self.subTest(address=hex(address)):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                with self.assertRaises(ValueError):
                    audit.inspect_bmic_vendor_precursor(MappedImage(altered), 0xd70e0)

    def test_pinned_bmic_separates_accept_and_label_update(self):
        sdk, variant, pin, symbols_pin = audit.PROFILES['bmic']
        base = audit.SDK / sdk
        path = base / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        symbols_path = base / audit.ROM_SYMBOLS
        if not path.is_file() or not symbols_path.is_file():
            self.skipTest('pinned bmic firmware or ROM symbols unavailable')
        data, symbols = path.read_bytes(), symbols_path.read_bytes()
        if (audit.sha(data), audit.sha(symbols)) != (pin, symbols_pin):
            self.skipTest('pinned bmic firmware or ROM symbols unavailable')
        image = MappedImage(data)
        group = inspect_group(image, *audit.GROUP_SITES['bmic'])
        report = audit.inspect_bmic_vendor_response_states(image, symbols, group)
        self.assertEqual((report['b2_long']['internal_event'], report['b2_long']['event_bytes']), (0x30038, 6))
        self.assertEqual(report['b2_long']['next_member_state'], report['member_accept']['state'])
        self.assertEqual(report['member_accept']['actions']['0x12805'], 0x557b8)
        self.assertEqual(report['member_accept']['ready_message'], 0x4014a)
        self.assertEqual(report['member_accept']['native_event_transition'], 0x55226)
        self.assertEqual(report['label_update']['requires_selected_member_state'], 0x152)
        self.assertEqual(report['label_update']['fallback_raw_status'], 11)
        gate = report['label_update']['gate']
        self.assertEqual(gate['rejected_group_types'], [1, 3])
        self.assertNotIn(gate['local_fixed_group_type'], gate['rejected_group_types'])
        self.assertEqual(gate['requires_active_parent_state'], 0x4b)
        self.assertEqual(report['initiator_instant']['zero_operand_state'], 0x152)
        self.assertEqual(report['initiator_instant']['nonzero_operand_schedule'], 0x54b9e)
        for address in (0x6b124, 0x5568e, 0x9c44, 0x9c6c, 0x51cb2, 0x51c82, 0x52540,
                        0x53a66, 0x55726, 0x55226, 0x52062, 0x786d4, 0x54dca, 0x54e1e):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'unverified bmic'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_vendor_response_states(MappedImage(altered), symbols, group)

    def test_pinned_bmic_label_routes_emit_distinct_opcodes(self):
        sdk,variant,pin,_ = audit.PROFILES['bmic']
        path = audit.SDK/sdk/'interim_binary/socmn2/bt'/variant/'bt_signed.bin'
        if not path.is_file() or audit.sha(path.read_bytes())!=pin:
            self.skipTest('pinned bmic firmware unavailable')
        data = path.read_bytes()
        image = MappedImage(data)
        proof = audit.inspect_bmic_label_producers(image)
        for command,owner,opcode in (('0x2810',0x79,0xb4),('0x2814',0x5e,0xb5)):
            self.assertEqual(proof['routes'][command]['owner'],owner)
            self.assertEqual(proof['by_owner'][hex(owner)]['opcode'],opcode)
        self.assertNotIn(proof['b4_schedule_call'],proof['direct_jal_candidates']['0x5209c'])
        for address in (0x74f68,0x75030,0x78a5c,0x563ba,0x6aa74,0x520d2,0x5645e,0x6b1cc):
            with self.subTest(address=hex(address)), self.assertRaises(ValueError):
                altered = bytearray(data)
                altered[image.file_offset(address,1)] ^= 1
                audit.inspect_bmic_label_producers(MappedImage(altered))

    def test_pinned_bmic_normalizes_b4_but_preserves_wide_b0_length(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware unavailable')
        image = MappedImage(data)
        tables = audit.inspect_tables(image, {
            key: audit.table_getter(image, addr) for key, addr in
            audit.symbol_addresses((audit.SDK / sdk / audit.ROM_SYMBOLS).read_text()).items() if key != 'unknown'
        })
        descriptor, pre_descriptor = tables['descriptor'], tables['pre_descriptor']
        report = audit.inspect_bmic_vendor_envelope(image, descriptor, pre_descriptor)
        self.assertEqual(report['b4']['normalized_length_byte'], 7)
        self.assertEqual(report['b0']['length_field_bytes'], 2)
        wrong_b4 = {**descriptor, '0x00b4': dict(total_length_field=9, raw_flags='003800')}
        with self.assertRaisesRegex(ValueError, 'descriptors'):
            audit.inspect_bmic_vendor_envelope(image, wrong_b4, pre_descriptor)
        for address in (0x520de, 0x34b64, 0x34b98, 0x7d646):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'transmit envelope'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_vendor_envelope(MappedImage(altered), descriptor, pre_descriptor)

    def test_stock_long_b2_witness_matches_captured_2mhz_packet(self):
        sdk, variant, pin, symbols_pin = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        symbols = audit.SDK / sdk / audit.ROM_SYMBOLS
        if not path.is_file() or not symbols.is_file():
            self.skipTest('pinned bmic firmware unavailable')
        data, rom = path.read_bytes(), symbols.read_bytes()
        if (audit.sha(data), audit.sha(rom)) != (pin, symbols_pin):
            self.skipTest('pinned bmic firmware unavailable')
        image = MappedImage(data)
        layout = audit.inspect_bmic_long_b2_compose(image, rom)
        # 309 protected ingress from the recorded 2 MHz stock-G trial.
        packet = bytes.fromhex('b2002108000088d1000000feffbfbfffffffbfff3f000000000000000000000000000000')
        self.assertEqual(len(packet), layout['encoded_bytes'])
        self.assertEqual(packet[layout['length_offset']], layout['declared_bytes'])
        self.assertEqual(tuple(packet[layout[field]] for field in ('group_offset','label_offset','slot_offset')),
                         (8, 0, 0))
        when, tail = layout['instant'], layout['zero_tail']
        self.assertEqual(int.from_bytes(packet[when['offset']:when['offset']+when['bytes']], 'little'), 53640)
        self.assertEqual(packet[tail['offset']:], bytes(tail['bytes']))
        for address in (0x6aeb8, 0x6af38, 0x6ae3c, 0x6ae62, 0x6aee0):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'B2 constructor'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_long_b2_compose(MappedImage(altered), rom)
        with self.assertRaisesRegex(ValueError, 'zeroing symbol'):
            audit.inspect_bmic_long_b2_compose(image, b'')

    def test_bmic_sed_writers_and_private_feature_gate(self):
        sdk, variant, pin, symbols_pin = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        symbols = audit.SDK / sdk / audit.ROM_SYMBOLS
        if not path.is_file() or not symbols.is_file():
            self.skipTest('pinned bmic firmware unavailable')
        data, rom = path.read_bytes(), symbols.read_bytes()
        if (audit.sha(data), audit.sha(rom)) != (pin, symbols_pin):
            self.skipTest('pinned bmic firmware unavailable')
        image = MappedImage(data)
        maps = audit.inspect_bmic_sed_map(image, rom)
        self.assertEqual(maps['sed_halfwords'], [28,30,32,118,120])
        self.assertEqual(maps['targets'], {
            '0x54cd4':'0x4080', '0x69c34':'0x95260',
            '0x54c72':'0x3ebc4', '0x3ec24':'0x3c6a2', '0x54c7e':'0x69c2c',
            '0x54c88':'0x3c738', '0x3c760':'0x5479a', '0x3c7b4':'0x35e90',
            '0x3c72e':'0x35f66', '0x3c80e':'0x35f66'})
        with self.assertRaisesRegex(ValueError, 'SED ROM target'):
            audit.inspect_bmic_sed_map(image, rom.replace(b'dm_get_gle_dev_priv_feat=', b'other='))
        for address in (0x54c82, 0x69c44, 0x3ec16, 0x3c694, 0x3c716, 0x3c71e, 0x3c764, 0x3c7ea, 0x3c800):
            with self.subTest(sed_writer=hex(address)), self.assertRaisesRegex(ValueError, 'SED map writer'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_sed_map(MappedImage(altered), rom)

    def test_pinned_bmic_radio_layout_requires_exact_instruction_witnesses(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware unavailable')
        image = MappedImage(data)
        crc = audit.inspect_bmic_vendor_crc(image)
        self.assertEqual(crc['b0_selectors'], dict(offset=31,bits=[0,1]))
        self.assertEqual(crc['sed_initializer']['byte4_store_if_selector_nonzero'], 0x3e40c)
        for address in (0x554f8, 0x532de, 0x3fe80, 0x3e3e6, 0x3ebec):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'unverified bmic CRC'):
                altered = bytearray(data)
                altered[image.file_offset(address,1)] ^= 1
                audit.inspect_bmic_vendor_crc(MappedImage(altered))
        pool = audit.inspect_bmic_tx_pool(image)
        self.assertEqual((pool['table_offset'],pool['base'],pool['end']), (0x32b0,0x19a68,0x1c908))
        for address in [0x8368,0x836c]+[start for start,_ in pool['regions']]:
            with self.subTest(pool=hex(address)), self.assertRaisesRegex(ValueError, 'unverified bmic TX'):
                altered = bytearray(data)
                altered[image.file_offset(address,1)] ^= 1
                audit.inspect_bmic_tx_pool(MappedImage(altered))
        header = audit.inspect_bmic_header_length(image)
        self.assertEqual((header['byte_address'],header['action']['argument']), (0x10c01,0))
        for address in (0x9d6c,0x52c0c,0x4954a,0x3ba86,0x3c44a,0x3f7f4):
            with self.subTest(header=hex(address)),self.assertRaisesRegex(ValueError, 'unverified bmic'):
                altered = bytearray(data)
                altered[image.file_offset(address,1)] ^= 1
                audit.inspect_bmic_header_length(MappedImage(altered))
        contract = audit.inspect_bmic_vendor_event_contract(image)
        self.assertEqual(contract['b4_tx']['local_schedule_tail'], 0x6ab1a)
        self.assertEqual(contract['b4_rx']['schedule_call'], 0x6b3f4)
        self.assertEqual(contract['shared_schedule']['modulo_bits'], 30)
        self.assertEqual(contract['initial_event']['probe_pc'], 0x3cd18)
        self.assertEqual((contract['sed_layout']['stride'], contract['sed_layout']['cleared_bytes']), (228, 226))
        for address in (0x6aa92, 0x6b1ae, 0x6b3f4, 0x36f94, 0x3e942, 0x3cd18, 0x3ebda):
            with self.subTest(event_contract=hex(address)), self.assertRaisesRegex(ValueError, 'unverified bmic'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_vendor_event_contract(MappedImage(altered))
        report = audit.inspect_bmic_vendor_radio(image)
        self.assertEqual(report['b0_slot']['start_bits'], [452, 464])
        self.assertEqual(report['b0_phy']['bandwidth_bits'], [392, 394])
        self.assertEqual(report['b0_phy']['dli_body_offsets']['bandwidth'], [28, 29])
        self.assertEqual(report['b2_map']['length'], 10)
        self.assertEqual(report['b2_candidate_instant']['tx_instant_stores'], [0x54f64, 0x54fd4])
        self.assertEqual(report['b2_candidate_instant']['tx_basis']['multiply_add'], 0x33d16)
        phase = report['b2_group_phase']
        self.assertEqual((phase['group_field_offset'], phase['unassigned']), (46, 255))
        self.assertEqual((phase['existing_schedule']['add_if_set'], phase['existing_schedule']['add_if_clear']),
                         (40, 20))
        self.assertEqual(phase['existing_schedule']['store'], 0x53184)
        self.assertEqual(phase['existing_schedule']['flag_writer']['cache_phase_store'], 0x36804)
        self.assertEqual(phase['new_schedule']['selection_output_offset'], 24)
        self.assertEqual(phase['new_schedule']['store'], 0x53102)
        self.assertEqual(phase['new_schedule']['link_after_select'], 0x530f6)
        self.assertEqual(phase['new_schedule']['create_caller_resume'], 0x53452)
        fallback = phase['new_schedule']['fallback']
        self.assertEqual((fallback['primary_raw_result'], fallback['reported_result']), (5, 0))
        self.assertEqual(fallback['output_store'], 0x467f8)
        self.assertEqual(report['b2_candidate_instant']['tx_parent_binding']['record_load'], 0x54e42)
        self.assertEqual(report['b0_sdu'],dict(start_bits=[400,413],width=13,rx=[0x55482,0x55496],stores=[66,68]))
        self.assertEqual(report['b0_sdu']['start_bits'][1]+report['b0_sdu']['width'],report['b0_pdu']['start_bit'])
        for address in (0x4d6b0, 0x52326, 0x52a14, 0x553fc, 0x591e0, 0x526a8, 0x526f6, 0x52942,
                        0x59108, 0x5547e, 0x55482, 0x55496, 0x554ac, 0x554b0, 0x554e4, 0x6b11a,
                        0x3eb22, 0x5506e, 0x54f64, 0x54cd8,
                        0x54fd4, 0x6ae0e, 0x33d16, 0x527d8, 0x5299c, 0x5257c, 0x534ca,
                        0x53116, 0x53140, 0x5316a, 0x53184, 0x530f2, 0x53102, 0x3652c,
                        0x3673a, 0x355d0, 0x3b1d8, 0x36802, 0x46c24, 0x54ab6, 0x52122, 0x53450, 0x46c26, 0x46c2c,
                        0x46c2e, 0x467f8, 0x469ec, 0x46a3e):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'unverified bmic'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_vendor_radio(MappedImage(altered))

    def test_pinned_bmic_acb_event_parameter_has_no_descriptor(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware unavailable')
        image = MappedImage(data)
        report = audit.inspect_bmic_acb_event_lookup(image)
        self.assertEqual((report['opcode'], report['on_lookup_miss']), (0x1811, 0x4e42a))
        self.assertFalse(report['descriptor_present'])
        for address in (0x4dbec, 0x4de84, 0x4d09a, 0x4e3d2, 0x4e42a):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'unverified bmic'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_acb_event_lookup(MappedImage(altered))

    def test_live_mic_peer_registration_matches_the_bmic_scheduler_table(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        lib = audit.SDK / sdk / 'interim_binary/socmn2/libs/bluetooth/bth' / audit.HOST_PROFILES['bmic'][0]
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin or not all(
                (lib / name).is_file() for name in ('libbth_gle.a', 'liblivemic_service.a')):
            self.skipTest('pinned bmic SDK unavailable')
        image = MappedImage(data)
        report = audit.audit_livemic_peer_schedule(audit.SDK, image)
        self.assertEqual((report['set_opcode'], report['clear_opcode'], report['group_lookup_call']),
                         (0xfc20, 0xfc22, 0x53126))
        for address in (0x8fd8, 0x75148, 0x5c7ac, 0x365d2):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'unverified bmic'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.audit_livemic_peer_schedule(audit.SDK, MappedImage(altered))

    def test_pinned_bmic_label_timing_verifies_the_controller_derived_value(self):
        sdk, variant, pin, _ = audit.PROFILES['bmic']
        path = audit.SDK / sdk / 'interim_binary/socmn2/bt' / variant / 'bt_signed.bin'
        if not path.is_file() or audit.sha(data := path.read_bytes()) != pin:
            self.skipTest('pinned bmic firmware unavailable')
        image = MappedImage(data)
        report = audit.inspect_bmic_vendor_label_timing(image)
        self.assertFalse(report['host_body']['phase_parameter'])
        self.assertEqual(report['scheduler']['whole_group_loop'], 0x53914)
        self.assertEqual(report['tx']['pdu_instant_offset'], 6)
        for address in (0x4d870, 0x51eba, 0x53914, 0x51f36, 0x52010, 0x6a9c6, 0x520f0):
            with self.subTest(address=hex(address)), self.assertRaisesRegex(ValueError, 'unverified bmic'):
                altered = bytearray(data)
                altered[image.file_offset(address, 1)] ^= 1
                audit.inspect_bmic_vendor_label_timing(MappedImage(altered))

    def test_host_group_completion_checks_instructions_and_relocations(self):
        code = bytes.fromhex(
            'c49997020000e782020081c103864500838635000387550008419905231004fe'
            'a30104fe2324b4fe2301c4fe0d662302d4fea302e4fe930616816300d5009305'
            '16806310b500130504fe97000000e780000001a0042591450146268597000000'
            'e780000001206310b5002685849981451703000067000300130504fe97000000'
            'e780000001206310b500a49997000000e780000097020000e78202008280')
        assembly = (
            '\t0000003a: R_RISCV_BRANCH .LBB4_6\n'
            '\t00000042: R_RISCV_BRANCH .LBB4_7\n'
            '\t0000004a: R_RISCV_CALL gle_iso_set_group_param_cfm\n'
            '00000078 <.LBB4_6>:\n'
            '\t0000007c: R_RISCV_CALL gle_iso_set_group_param_test_cfm\n'
            '00000084 <.LBB4_7>:\n'
            '\t00000084: R_RISCV_RVC_JUMP .LBB4_10\n'
            '00000094 <.LBB4_10>:\n')
        result = audit.inspect_host_group_completion(code, assembly)
        self.assertEqual(set(result['nonnull_result_routes']), {'0x2801', '0x2811'})
        self.assertEqual(result['standard_skip_target_offset'], 0x84)
        with self.assertRaisesRegex(ValueError, 'instructions'):
            audit.inspect_host_group_completion(code[:0x3e] + b'\x93\x05\x26\x80' + code[0x42:], assembly)
        with self.assertRaisesRegex(ValueError, 'relocations'):
            audit.inspect_host_group_completion(code, assembly.replace('BRANCH .LBB4_7', 'BRANCH .LBB4_6'))
        with self.assertRaisesRegex(ValueError, 'branch targets'):
            audit.inspect_host_group_completion(code, assembly.replace('00000084 <', '00000078 <'))

    def test_group_requires_registration_for_type_79(self):
        # The pinned bmic call still targets fsm_register, but the type is 0x78.
        image = ImageFixture({0x51c1a: bytes.fromhex('930580072285efe0b31b')})
        with self.assertRaisesRegex(ValueError, 'unverified ISO group FSM registration'):
            inspect_group(image, 0x74eb4, 0x51bf2, 0x51c20)

    def test_group_callback_resolves_the_separate_counted_action_table(self):
        setup = bytes.fromhex('37250500a686aea8b7057900130545acc18dc8c8370509008cc01306a556')
        lookup = bytes.fromhex(
            'c0982a84130561003990efd0f1008355610091c9504011058326c5ff6386c600fd15'
            '2105f5f9a0980c4122858295a098')
        callback = bytes.fromhex('40986c21c166139605018d456314d600c13781452e852098')
        actions = {0x12812: 0x531f4, 0x12804: 0x53628, 0x12811: 0x52bb8, 0x12810: 0x52060}
        regions = {
            0x51bfc: setup,
            0x51a94: lookup + callback,
            0x6f2ac: bytes.fromhex('a96511469385c5de12a12e858280'),
            0x9dec: b''.join(struct.pack('<II', *row) for row in actions.items()),
            **{handler: b'\x82\x80' for handler in actions.values()},
        }
        report = audit.group_callback_table(ImageFixture(regions), 0x51c20)
        self.assertEqual((report['callback'], report['lookup']), (0x51ac4, 0x51a94))
        self.assertEqual(report['table']['address'], 0x9dec)
        self.assertEqual(report['actions'], {f'0x{msg:05x}': handler for msg, handler in actions.items()})

        # Only the exact configured store and lookup are supported.
        wrong_store = setup[:18] + bytes.fromhex('ccc8') + setup[20:]
        with self.assertRaisesRegex(ValueError, 'callback registration'):
            audit.group_callback_table(ImageFixture({**regions, 0x51bfc: wrong_store}), 0x51c20)
        with self.assertRaisesRegex(ValueError, 'callback lookup'):
            audit.group_callback_table(ImageFixture({**regions, 0x51a94: b'\xff' + lookup[1:] + callback}), 0x51c20)
        duplicate = regions[0x9dec][:8] * 4
        with self.assertRaisesRegex(ValueError, 'duplicate message'):
            audit.group_callback_table(ImageFixture({**regions, 0x9dec: duplicate}), 0x51c20)

    def test_relocated_load_address_preserves_runtime_address(self):
        data = bytearray(0x404)
        struct.pack_into('<II', data, 0x300, 11, 0)
        for i in range(11):
            entry = (3, 0x8000, 0x8004, 0x9024d400) if i == 0 else (1, 0, 0, 0)
            struct.pack_into('<5I', data, 0x308 + i * 20, *entry, 0xffffffff)
        data[0x400:] = bytes.fromhex('22003b00')
        with self.assertRaisesRegex(ValueError, 'load mapping outside image'):
            MappedImage(data)
        relocated = MappedImage(data, 0x9024d000)
        self.assertEqual(relocated.read(0x8000, 4), bytes.fromhex('22003b00'))
        self.assertEqual(relocated.file_offset(0x8001, 3), 0x401)

    def test_feature_snapshot_requires_matching_controller_and_real_completion(self):
        wire = bytes.fromhex('02000e0003040100a3dfff07120000010001')
        raw = struct.pack('<15I5s18sx', 0x464c4350, 1, 84, 1, 1, 1, 1, 1, 0, 1,
                          len(wire), 1, 0, 1, 0, bytes.fromhex('a103040000'), wire)
        witness = b'B' * 72
        bmic = bytes(audit.CODE_INFO.start) + witness
        pin = audit.sha(bmic)
        receipt = {'signed': audit.LOCAL_FEATURES_SIGNED, 'snapshot_exit': 0,
                   'controller_reference_signed': pin, 'live_code_info_matched': True,
                   'local-features_sha256': audit.sha(raw), 'bt_live_code_info_sha256': audit.sha(witness)}
        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, 'HI3372_CONTROLLER_PIN', pin):
            snapshot = Path(tmp)
            (snapshot / 'bt-live-code-info.bin').write_bytes(witness)
            (snapshot / 'local-features.bin').write_bytes(raw)
            (snapshot / 'result.json').write_text(json.dumps(receipt))
            result = audit.compare_feature_snapshot(snapshot, bmic)
            self.assertEqual(result['event'], wire.hex())
            self.assertEqual(result['features'], wire[8:].hex())
            self.assertFalse(result['synchronous_unicast_g'] or result['synchronous_unicast_t'])
            with self.assertRaisesRegex(ValueError, 'unverified bmic'):
                audit.compare_feature_snapshot(snapshot, bmic + b'X')
            unstarted = bytes(len(raw))
            (snapshot / 'local-features.bin').write_bytes(unstarted)
            with self.assertRaisesRegex(ValueError, 'unverified bmic'):
                audit.compare_feature_snapshot(snapshot, bmic)
            receipt['local-features_sha256'] = audit.sha(unstarted)
            (snapshot / 'result.json').write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError, 'query_not_started'):
                audit.compare_feature_snapshot(snapshot, bmic)

    def test_checks_bmic_rom_trampolines_and_both_getter_encodings(self):
        image = ImageFixture({
            0x37f8: bytes.fromhex('6f000348'),
            0x33c78: bytes.fromhex('a165130610049385850312a12e858280'),
            0x40d0: bytes.fromhex('6f501624'),
            0x69b10: bytes.fromhex('b78507000d469385453f12a12e858280'),
        })
        desc = table_getter(image, 0x37f8)
        state = table_getter(image, 0x40d0)
        self.assertEqual((desc['getter'], desc['address'], desc['count']), (0x33c78, 0x8038, 65))
        self.assertEqual((state['getter'], state['address'], state['count']), (0x69b10, 0x783f4, 3))

    def test_refuses_partial_getter_match(self):
        image = ImageFixture({
            0x37f8: bytes.fromhex('6f000348'),
            0x33c78: bytes.fromhex('a165130610049385850312a12e850100'),
        })
        with self.assertRaisesRegex(ValueError, 'unexpected table getter tail'):
            table_getter(image, 0x37f8)

    def test_unknown_opcode_filter_depends_on_masked_link_flags(self):
        image = ImageFixture({
            0x3818: bytes.fromhex('6f000348'),
            0x33c98: bytes.fromhex('1375d50f19c5373507001546130545b531a0373507003946130585b392a18280'),
            0x72b54: bytes.fromhex('21001700110014009501'),
            0x72b38: bytes.fromhex('3a001800100013007100b3002200b200b400b5009401030206020902'),
        })
        report = unknown_tables(image, 0x3818)
        self.assertEqual(report['flag_mask'], 0xfd)
        self.assertEqual(report['masked_nonzero']['address'], 0x72b54)
        self.assertNotIn('0x0022', report['masked_nonzero']['opcodes'])
        self.assertEqual(report['masked_zero']['address'], 0x72b38)
        self.assertIn('0x0022', report['masked_zero']['opcodes'])

    def test_descriptor_and_reject_are_independent_of_normal_action(self):
        image = ImageFixture({
            0x100: bytes.fromhex('22003b003800b2000a003800'),
            0x200: bytes.fromhex('b2000a003800'),
            0x300: struct.pack('<HHIHHI', 0x4b, 1, 0x400, 0x4c, 1, 0x410),
            0x400: struct.pack('<II', 0x800b2, 0x6b146),
            0x410: struct.pack('<II', 0x80003, 0x69b82),
            0x500: struct.pack('<HHHH', 0x22, 0x39, 0xb2, 0x39),
        })
        tables = {
            'descriptor': dict(address=0x100, count=2),
            'pre_descriptor': dict(address=0x200, count=1),
            'acb_states': dict(address=0x300, count=2),
            'acb_reject': dict(address=0x500, count=2),
        }
        report = inspect_tables(image, tables)
        self.assertEqual(report['descriptor']['0x0022']['total_length_field'], 59)
        self.assertNotIn('0x0022', report['pre_descriptor'])
        self.assertEqual(report['reject_routes']['0x0022'], 0x39)
        self.assertTrue(all(state['selected_rx_actions']['0x0022'] is None for state in report['acb_states']))
        self.assertEqual(report['acb_states'][0]['selected_rx_actions']['0x00b2'], 0x6b146)
        self.assertEqual(report['acb_states'][1]['selected_rx_actions']['0x0003'], 0x69b82)


if __name__ == '__main__':
    unittest.main()
