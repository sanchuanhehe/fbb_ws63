"""No probe access. The positive replay uses the original local capture if present."""
import unittest

from audit_controller_open import MappedImage, PROFILES, SDK
from audit_iob_install import (audit, beqz_a0, code_windows, compressed_jump, header_setup,
                               reviewed_install_profile, PROBE, WINDOWS)
from audit_radio_reference import ROOT


class ControllerInstall(unittest.TestCase):
    def test_link_check_keeps_reviewed_group_but_does_not_accept_older_t(self):
        root = ROOT/'artifacts/ws63-audio'
        paths = [root/'hi3372-iob-setter-20261213/session.log',
                 root/'hi3372-group-install-20261213/checked/application.elf',
                 root/'build-fangge-media-309-link-check-20261213/ws63-audio.elf',
                 root/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin',
                 root/'build-fangge-media-309-install-check-20261213/ws63-audio.elf']
        if not all(p.is_file() for p in paths) or any(
                not (SDK/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').is_file()
                for sub,variant,_,_ in PROFILES.values()):
            self.skipTest('requires actual applications, signed images and ROM')
        log=paths[0].read_text()
        g,t,rom,old=(p.read_bytes() for p in paths[1:])
        r=audit(log,t,sender=g,follower_rom=rom,group_install=True,link_check=True)
        self.assertEqual(r['ws63_install']['guarded_child_call'],0x290b2a)
        self.assertEqual(r['ws63_install']['init_call'],0x3497d4)
        self.assertFalse(r['ws63_install']['setter_adjusts_again'])
        result=r['link_controls']
        self.assertEqual((result['g_upper'],result['t_upper'],result['protection_mask']),(0x2000,0x1000,0xf00))
        for k in ('engine_input','selected_algorithm','upper_nibble_meaning','per_packet_result'):
            self.assertIsNone(result[k])
        for img,group,new in ((old,True,True),(t,False,True),(t,True,False),(t[:-1],True,True)):
            with self.assertRaises(ValueError):
                audit(log,img,sender=g,follower_rom=rom,group_install=group,link_check=new)

    def test_group_install_with_its_actual_follower_and_all_profiles(self):
        root = ROOT/'artifacts/ws63-audio'
        paths = [root/'hi3372-iob-setter-20261213/session.log',
                 root/'hi3372-group-install-20261213/checked/application.elf',
                 root/'build-fangge-media-309-install-check-20261213/ws63-audio.elf',
                 root/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin']
        if not all(p.is_file() for p in paths) or any(
                not (SDK/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').is_file()
                for sub,variant,_,_ in PROFILES.values()):
            self.skipTest('local GROUP_INSTALL pair or SDK profiles unavailable')
        log = paths[0].read_text()
        g, t, rom = (p.read_bytes() for p in paths[1:])
        result = audit(log,t,sender=g,follower_rom=rom,group_install=True)
        self.assertEqual(result['unicast']['create_member'],0x7011eaf0)
        self.assertEqual(result['ws63_install']['guarded_child_call'],0x29085e)
        self.assertEqual(result['signed_profiles']['type_one_builder'],0x7011ed88)
        profiles = result['signed_profiles']['images']
        self.assertEqual(set(profiles),{'bmic','standard','xts'})
        for name,img in profiles.items():
            self.assertEqual(img['prepare'],0x54ac4 if name=='bmic' else 0x55a30)
            self.assertEqual(img['target'],0x9709e)
            self.assertEqual([(d['owner'],d['length']) for d in img['descriptors_1c28']],
                             [(0xc2,27),(0x5e,5)])
            self.assertEqual(img['lookup_requires_sed_type'],11)
            for key in ('engine_input','direct_route_from_1c28','board_compatibility'):
                self.assertIsNone(img[key])
        for host, image, archive, dispatch in ((g[:-1],t,rom,False),(g,t[:-1],rom,False),
                                                (g,t,None,False),(g,t,rom,True)):
            with self.assertRaises(ValueError):
                audit(log,image,sender=host,follower_rom=archive,dispatch=dispatch,group_install=True)

    def test_profile_checks_data_movement_call_edges_families_and_member_lookup(self):
        sub,variant,_,_ = PROFILES['bmic']
        path = SDK/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin'
        if not path.is_file():
            self.skipTest('local bmic image unavailable')
        ref = MappedImage(path.read_bytes())
        for pc in (0x54aea,0x54b9b,0x54c6c,0x74ea6,0x75070,0x751ce,0x78afc,0x570c4,0x51447):
            with self.subTest(pc=hex(pc)), self.assertRaises(ValueError):
                raw = bytearray(ref.data)
                raw[ref.file_offset(pc,1)] ^= 1
                reviewed_install_profile('bmic',MappedImage(raw),ref)

    def test_dispatch_is_an_explicit_pair_and_not_a_wire_verdict(self):
        root = ROOT/'artifacts/ws63-audio'
        paths = [root/'hi3372-iob-setter-20261213/session.log',
                 root/'hi3372-icb-lifecycle-20261213/sdk/application.elf',
                 root/'build-fangge-media-309-b2-map-20261213/ws63-audio.elf',
                 root/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin']
        if not all(p.is_file() for p in paths):
            self.skipTest('local TX_DISPATCH pair and 309 ROM unavailable')
        log = paths[0].read_text()
        g, t, rom = (p.read_bytes() for p in paths[1:])
        result = audit(log, t, sender=g, follower_rom=rom, dispatch=True)
        self.assertEqual(result['unicast']['create_member'], 0x7011e4a4)
        self.assertEqual(result['unicast']['request_type'], 0)
        self.assertEqual(result['header_setup']['load_zero_calls'], [0x52c0e, 0x57c6e, 0x6ea36])
        self.assertEqual(result['header_setup']['taken_zero_call'], 0x53840)
        self.assertIsNone(result['header_setup']['continuous_value'])
        self.assertIsNone(result['header_setup']['on_air_header'])
        for host, image, mode in ((g, None, True), (g, rom, False), (g[:-1], rom, True)):
            with self.assertRaises(ValueError):
                audit(log, t, sender=host, follower_rom=image, dispatch=mode)

    def test_header_setter_requires_witnessed_direct_edges_and_predecessors(self):
        sub, variant, _, _ = PROFILES['bmic']
        path = SDK/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin'
        if not path.is_file():
            self.skipTest('local bmic image unavailable')
        im = MappedImage(path.read_bytes())
        for pc, replacement in ((0x57c6c, '0545'), (0x53832, '19e5'), (0x5383e, '0100'),
                                (0x6b158, '1300'), (0x6ea36, '0100'), (0x4952a, '0920')):
            with self.subTest(pc=hex(pc)), self.assertRaises(ValueError):
                invalid = bytearray(im.data)
                off = im.file_offset(pc, 2)
                invalid[off:off+2] = bytes.fromhex(replacement)
                header_setup(MappedImage(invalid))

    def test_lead_requires_the_installed_pair_and_archived_309_rom(self):
        root = ROOT/'artifacts/ws63-audio'
        paths = [root/'hi3372-iob-setter-20261213/session.log',
                 root/'hi3372-rx-lead-20261213/sdk/application.elf',
                 root/'build-fangge-media-309-b2-map-20261213/ws63-audio.elf',
                 root/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin']
        if not all(p.is_file() for p in paths):
            self.skipTest('local RX_LEAD pair and 309 ROM unavailable')
        log = paths[0].read_text()
        g, t, rom = (p.read_bytes() for p in paths[1:])
        result = audit(log,t,sender=g,follower_rom=rom)
        self.assertEqual(result['unicast']['create_member'],0x7011e148)
        self.assertEqual(result['unicast']['request_type'],0)
        follower = result['ws63_install']
        self.assertEqual(follower['elf_setters'],[0x13866e,0x138588])
        self.assertEqual(follower['halfword_offsets'],[54,56,58,60])
        self.assertFalse(follower['setter_adjusts_again'])
        self.assertIsNone(follower['live_table'])
        self.assertIsNone(follower['engine_inputs'])
        self.assertIsNone(result['mic'])
        broken = bytearray(rom)
        broken[0x38f38] ^= 1
        for host,child,image in [(g,t,None),(g[:-1],t,rom),(g,t[:-1],rom),
                                 (None,t,rom),(g,t,broken)]:
            with self.assertRaises(ValueError):
                audit(log,child,sender=host,follower_rom=image)

    def test_schedule_branches_require_a0_and_equality(self):
        self.assertEqual(beqz_a0(0x54c42, bytes.fromhex("1dc1")), 0x54c68)
        self.assertEqual(beqz_a0(0x54c4e, bytes.fromhex("09cd")), 0x54c68)
        self.assertEqual(beqz_a0(0x54c92, bytes.fromhex("11cd")), 0x54cae)
        for wrong in ('1de1', '9dc1', '1cc1'):
            with self.assertRaisesRegex(ValueError, 'beqz'):
                beqz_a0(0x54c42, bytes.fromhex(wrong))

    def test_tx_pd_pair_is_not_interchangeable_with_clock(self):
        root = ROOT/'artifacts/ws63-audio'
        paths = [root/'hi3372-iob-setter-20261213/session.log',
                 root/'hi3372-tx-handoff-20261213/sdk/application.elf',
                 root/'build-fangge-media-309-tx-pd-20261213/ws63-audio.elf']
        if not all(p.is_file() for p in paths):
            self.skipTest('local paired evidence unavailable')
        log, g, t = paths[0].read_text(), paths[1].read_bytes(), paths[2].read_bytes()
        route = audit(log, t, sender=g)['unicast']
        self.assertEqual(route['request_type'], 0)
        self.assertEqual(route['explicit_enable_call_requires_type'], 1)
        self.assertEqual(route['before_enqueue'], [0x54ac4, 0x3ebc4])
        self.assertIsNone(route['actual_execution'])
        self.assertIsNone(route['later_reconfiguration'])
        self.assertIsNone(route['effective_air_inputs'])
        for tx, host in ((t, None), (t, g[:-1]), (t[:-1], g), (g, t)):
            with self.assertRaises(ValueError):
                audit(log, tx, sender=host)

    def test_forward_and_backward_jump(self):
        self.assertEqual(compressed_jump(0x96f32, bytes.fromhex('f5aa')), 0x9712e)
        self.assertEqual(compressed_jump(0x96fda, bytes.fromhex('91aa')), 0x9712e)
        self.assertEqual(compressed_jump(0x54c6c, bytes.fromhex('a13d'), True), 0x54ac4)
        with self.assertRaises(ValueError):
            compressed_jump(0x54c6c, bytes.fromhex('a13d'))

    def test_missing_closure(self):
        with self.assertRaisesRegex(ValueError, 'probe'):
            code_windows('ENVELOPE_ROM_OK')
        with self.assertRaisesRegex(ValueError, 'running cores'):
            code_windows(f'Using CMSIS-DAPv2 interface with serial={PROBE}\nENVELOPE_RESET=confirmed')

    def test_pinned_board_evidence(self):
        root = ROOT/'artifacts/ws63-audio'
        log = root/'hi3372-iob-setter-20261213/session.log'
        elf = root/'build-fangge-media-309-rxpd-20261213/ws63-audio.elf'
        if not log.exists() or not elf.exists():
            self.skipTest('local board evidence unavailable')
        text, raw = log.read_text(), elf.read_bytes()
        result = audit(text, raw)
        self.assertEqual(result['dispatch']['halfword_offsets'], [54, 56, 58, 60])
        self.assertIsNone(result['mic'])
        self.assertIsNone(result['runtime_execution'])
        self.assertEqual(sum(len(d) for d in code_windows(text).values()), 272)
        for pc in WINDOWS:
            tag = f'base={pc:#010x} bytes='
            with self.assertRaises(ValueError):
                code_windows(text.replace(tag, tag+'ff'))
        for remove in (PROBE, 'OFFSET_TRACE cleanup=running', 'ENVELOPE_ROM_OK'):
            with self.assertRaises(ValueError):
                code_windows(text.replace(remove, ''))
        with self.assertRaises(ValueError):
            audit(text, raw[:-1])
