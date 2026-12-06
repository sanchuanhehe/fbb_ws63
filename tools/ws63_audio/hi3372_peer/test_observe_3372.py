import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import observe_3372 as o


class NativeConnectionWindow(unittest.TestCase):
    def test_stock_phase_timeout_admits_retired_fixture_without_confirming_configuration(self):
        wire = bytes.fromhex('a10bfc0600050128000000')
        base = (0x314f4241, 1, 116, 40, 0, 1, 1, 1, 0, 50, 0, 0)
        for reason, body, expected in ((0x102, '0d000bfc0000', True), (0x102, '0d0007fc0000', False),
                                       (0, '0d000bfc0000', False)):
            retired = struct.pack('<IIII12s', 1, reason, 6, 1, bytes.fromhex(body))
            record = o.native_acb_offset_record(struct.pack('<12I28s28s11sx', *base, bytes(28), retired, wire))
            self.assertEqual(bool(o.stock_offset_timeout_retired(record)), expected)
            self.assertFalse(record['confirmed'])

    def test_stock_acb_offset_requires_matching_completion_and_native_retirement(self):
        body = bytes.fromhex('0bfc0100')

        def receipt(ready, retirement, ingress=body):
            def sample(reason, data):
                return struct.pack('<IIII12s', int(bool(data)), reason, len(data), int(bool(data)), data)
            return struct.pack('<12I28s28s11sx', 0x314f4241, 1, 116, 40, 0, 1, 1, 1, 0,
                               1 if ready else 50, ready, 0, sample(2, ingress), sample(0, retirement),
                               bytes.fromhex('a10bfc0600050128000000'))

        self.assertTrue(o.native_acb_offset_record(receipt(1, body))['confirmed'])
        self.assertFalse(o.native_acb_offset_record(receipt(0, body))['confirmed'])
        self.assertFalse(o.native_acb_offset_record(receipt(0, b''))['confirmed'])
        with self.assertRaisesRegex(ValueError, 'opened without a complete result'):
            o.native_acb_offset_record(receipt(1, b''))
        with self.assertRaisesRegex(ValueError, 'opened without a complete result'):
            o.native_acb_offset_record(receipt(1, body, bytes.fromhex('0bfc010f')))

    def test_stock_peer_schedule_verifies_each_command_and_cleanup(self):
        body = bytes.fromhex('02630000030901000800')
        header = struct.pack('<5I10s2x',0x31534350,1,256,1,0,body)

        def request(opcode, *, result=0, success=True, retired=True, wire_body=body):
            event = struct.pack('<HBB',opcode,1,result)
            ingress = struct.pack('<IIII12s',1,2,len(event),1,event)
            host = struct.pack('<IIII12s',1,0,len(event),1,event) if retired else bytes(28)
            wire = struct.pack('<BHH10sx',0xa1,opcode,len(wire_body),wire_body)
            return struct.pack('<10I28s28s16s',opcode,1,0,1,1,1,0,retired,success,0,ingress,host,wire)

        applied = request(0xfc20)
        cleared = request(0xfc22)
        record = o.native_peer_schedule_record(header+applied+cleared)
        self.assertTrue(record['set']['confirmed'])
        self.assertTrue(record['clear']['confirmed'])
        self.assertEqual(record['address'],'026300000309')
        self.assertFalse(o.native_peer_schedule_record(header+applied+request(
            0xfc22,result=6,success=False))['clear']['confirmed'])
        with self.assertRaisesRegex(ValueError,'without|lacks'):
            o.native_peer_schedule_record(header+request(0xfc20,wire_body=b'\x03'+body[1:])+cleared)
        with self.assertRaisesRegex(ValueError,'registration/clear order'):
            o.native_peer_schedule_record(header+request(0xfc20,retired=False,success=False)+cleared)

    def test_local_feature_witness_rejects_unknown_controller_and_short_application(self):
        offset = o.CODE_INFO.start
        application = bytes(offset) + struct.pack('<I', 0x4b0f2d2d) + b'A' * 68
        controller = bytes(offset) + struct.pack('<I', 0x4bf01e2d) + b'B' * 68
        with patch.object(o, 'HI3372_CONTROLLER_PIN', hashlib.sha256(controller).hexdigest()):
            self.assertEqual(o.local_feature_image_witnesses(application, controller),
                             {'acpu': application[offset:], 'bt': controller[offset:]})
            with self.assertRaisesRegex(ValueError, 'unexpected signed FangGe BT'):
                o.local_feature_image_witnesses(application, controller + b'X')
            with self.assertRaisesRegex(ValueError, 'invalid code information'):
                o.local_feature_image_witnesses(application[:-1], controller)

    def test_local_feature_receipt_requires_real_native_completion_and_retirement(self):
        request = bytes.fromhex('a103040000')
        wire = bytes.fromhex('02000e0003040100a3dfff07120000018001')
        def read(event, cause=0, malformed=0, ingress=1):
            data = struct.pack('<15I5s18sx', 0x464c4350, 1, 84, 1, 1, 1, 1, 1, 0, ingress,
                               len(event), 1, cause, 1, malformed, request, event)
            return o.local_features_record(data)
        result = read(wire)
        self.assertTrue(result['confirmed'])
        self.assertFalse(result['synchronous_unicast_g'])
        self.assertTrue(result['synchronous_unicast_t'])
        self.assertEqual(result['features'], wire[8:].hex())
        self.assertEqual(read(bytes.fromhex('020004000304010f'))['outcome'], 'controller_rejected')
        self.assertEqual(read(wire, cause=0x102)['outcome'], 'native_command_retirement_unverified')
        self.assertEqual(read(b'', cause=0x102, ingress=0)['outcome'], 'no_native_command_complete')
        self.assertEqual(read(wire, malformed=1)['outcome'], 'invalid_native_command_complete')
        self.assertEqual(read(bytes.fromhex('0200040003040100'))['outcome'], 'invalid_native_command_complete')

    def test_controller_result_preserves_native_prefix_and_absence(self):
        record = bytearray(192)
        struct.pack_into('<III', record, 0, 0x44474350, 3, len(record))
        struct.pack_into('<IIII12s', record, 136, 2, 0, 16, 1, bytes(range(12)))
        struct.pack_into('<IIII12s', record, 164, 1, 6, 6, 0, bytes(12))
        decoded = o.native_controller_record(record)
        self.assertEqual(decoded['set_result'], dict(events=2, reason=0, length=16,
                         prefix=bytes(range(12)).hex(), truncated=True))
        self.assertEqual(decoded['remove_result'], dict(events=1, reason=6, length=6, prefix=None, truncated=False))
        self.assertFalse(o.native_controller_record(bytes(192))['initialized'])
        record[176] = 2
        with self.assertRaisesRegex(ValueError, 'result presence'):
            o.native_controller_record(record)

    def test_transport_snapshot_separates_request_return_and_ingress(self):
        record = bytearray(336)
        struct.pack_into('<III', record, 0, 0x44474350, 4, len(record))
        wire = bytes.fromhex('a10128160008102700102700000100140014000100400140010000')
        struct.pack_into('<IIII28s', record, 192, 1, len(wire), 1, 0, wire)
        struct.pack_into('<IIII12s', record, 280, 1, 0x3001, 8, 1, bytes.fromhex('0128010008010101'))
        decoded = o.native_controller_record(record)
        self.assertEqual(decoded['set_transport'], dict(calls=1, length=len(wire), returns=1, status=0,
                         wire=wire.hex(), truncated=False))
        self.assertEqual(decoded['set_ingress'], dict(events=1, reason=0x3001, length=8,
                         prefix='0128010008010101', truncated=False))
        self.assertEqual(decoded['set_result']['events'], 0)
        self.assertIsNone(decoded['remove_transport']['status'])

    def test_fixed_snapshot_retains_full_transport_frame(self):
        record = bytearray(396)
        struct.pack_into('<III', record, 0, 0x44474350, 5, len(record))
        wire = b'\xa1\x11\x28\x24\0' + bytes(range(36))
        struct.pack_into('<IIII44s', record, 220, 1, len(wire), 1, 0, wire)
        struct.pack_into('<IIII12s', record, 340, 1, 0x3001, 8, 1, bytes.fromhex('1128010008010101'))
        decoded = o.native_controller_record(record)
        self.assertEqual(decoded['set_transport']['wire'], wire.hex())
        self.assertFalse(decoded['set_transport']['truncated'])
        self.assertEqual(decoded['set_ingress']['prefix'], '1128010008010101')

    def test_capability_release_binds_signed_bytes_tail_and_loader(self):
        sha = lambda data: hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            elf = path/'capabilities.elf'
            elf.write_bytes(b'caps elf')
            with patch.object(o, 'CAPS_ELF', sha(elf.read_bytes())):
                release = o.service_release(elf)
            self.assertEqual((release.layout, release.span, release.signed_size),
                             ('capabilities', 282*4096, 1152864))
            before = bytes([1])*release.span
            after = bytes([2])*release.signed_size + before[release.signed_size:]
            test_release = o.ServiceRelease('capabilities', sha(after[:release.signed_size]), release.signed_size,
                                            sha(before), sha(after), len(before))
            (path/'before.bin').write_bytes(before)
            (path/'after.bin').write_bytes(after)
            with patch.object(o, 'service_release', return_value=test_release), patch.object(o, 'verify_loader_receipt') as verify:
                self.assertEqual(o.service_install(path, elf), test_release)
                verify.assert_called_once_with(path, before, after, test_release.span)
                verify.reset_mock()
                (path/'before.bin').write_bytes(before[:0x118000])
                with self.assertRaises(ValueError):
                    o.service_install(path, elf)
                verify.assert_not_called()

    def test_capability_objects_include_cache_and_preserve_unstarted_phase(self):
        self.assertEqual([name for name, _ in o.records_for('capabilities')],
                         ['discovery', 'connection', 'services', 'capabilities', 'peer-cache'])
        self.assertEqual(o.capability_record(bytes(96)), dict(initialized=False, phase_name='not_started'))
        with self.assertRaises(ValueError):
            o.capability_record(bytes(95))
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'records_for', return_value=[('peer-cache', None)]):
            path = Path(tmp)
            (path/'peer-cache.bin').write_bytes(bytes(1731))
            with self.assertRaises(ValueError):
                o.read_objects(path, 'capabilities')
            (path/'peer-cache.bin').write_bytes(bytes(1732))
            self.assertEqual(o.read_objects(path, 'capabilities'), {'peer-cache_sha256': hashlib.sha256(bytes(1732)).hexdigest()})

    def test_reuse_installed_service_candidate_for_a_new_radio_window(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'ARTIFACTS', Path(tmp)):
            old = Path(tmp)/'installed'
            trial = Path(tmp)/'new-server-window'
            trial.mkdir()
            proof = old/'flash3372'
            self.assertEqual(o.service_deployment(old, proof, True), old)
            plan = dict(hi3372_trial=old.name, signed=o.SERVICE_SIGNED)
            (trial/'plan.json').write_text(json.dumps(plan))
            self.assertEqual(o.service_deployment(trial, proof, False), old)
            for path, check, change in [(proof, True, {}), (old/'first-boot', False, {}),
                                         (proof, False, dict(hi3372_trial=trial.name)),
                                         (proof, False, dict(signed='other'))]:
                (trial/'plan.json').write_text(json.dumps(dict(plan, **change)))
                with self.assertRaises(ValueError):
                    o.service_deployment(trial, path, check)

    def test_normal_reset_bound_to_b4_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            tx = o.RESET
            rx = b'\r\nReset device...\r\n' + bytes.fromhex('efbeadde0c00e11e5aa5dac7')
            proof = path / 'flash3372'
            record = dict(o.classify(rx), command='SEBOOT_RESET', reset_issued=True,
                          expected_sha256=o.SERVICE_FULL, offset=0x2d000, bytes=0x118000,
                          rx_sha256=hashlib.sha256(rx).hexdigest(), receipt=str(proof))
            (path/'result.json').write_text(json.dumps(record))
            (path/'tx.bin').write_bytes(tx)
            (path/'rx.uart').write_bytes(rx)
            self.assertEqual(o.normal_boot(path, proof), record['rx_sha256'])
            with self.assertRaises(ValueError):
                o.normal_boot(path, path/'another')
            (path/'rx.uart').write_bytes(rx[:-1])
            with self.assertRaises(ValueError):
                o.normal_boot(path, proof)

    def test_service_release_needs_matching_elf_and_completed_loader_readback(self):
        sha = lambda data: hashlib.sha256(data).hexdigest()
        before = bytes(0x118000)
        signed = bytes([0x11])*1146608
        after = signed + before[len(signed):]
        events = [dict(stage='loader-completed', result=0x5a),
                  dict(stage='readback-confirmed', bytes=len(after), sha256=sha(after))]
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(o, SERVICE_ELF=sha(b'elf'), FULL=sha(before),
                                                                 SERVICE_FULL=sha(after), SERVICE_SIGNED=sha(signed)):
            directory = Path(tmp)
            elf = directory/'application.elf'
            elf.write_bytes(b'elf')
            (directory/'before.bin').write_bytes(before)
            (directory/'after.bin').write_bytes(after)
            receipt = directory/'events.jsonl'
            receipt.write_text(''.join(json.dumps(e)+'\n' for e in events))
            o.service_install(directory, elf)
            for invalid in (events[:1], [dict(events[0], result=0xa5), events[1]],
                            [events[0], dict(events[1], bytes=len(after)-1)]):
                receipt.write_text(''.join(json.dumps(e)+'\n' for e in invalid))
                with self.assertRaises(ValueError):
                    o.service_install(directory, elf)
            receipt.write_text(''.join(json.dumps(e)+'\n' for e in events))
            (directory/'after.bin').write_bytes(after[:-1]+b'x')
            with self.assertRaises(ValueError):
                o.service_install(directory, elf)
            elf.write_bytes(b'other')
            with self.assertRaises(ValueError):
                o.service_install(directory, elf)

    def test_marker_identity_and_monotonic_bound(self):
        marker = dict(serial='23121309', text='[ACore] sle start announce in, adv_id:1', receipt_monotonic_ns=10)
        o.accept_marker(marker, 8, 15)
        for changed, armed, seen in [(marker, 11, 15), (marker, 8, 9), (marker, 8, 500000011),
                                     (dict(marker, serial='23121301'), 8, 15),
                                     (dict(marker, text='finished'), 8, 15)]:
            with self.assertRaises(ValueError):
                o.accept_marker(changed, armed, seen)

    def test_preflight_checks_stored_readback_bytes(self):
        data = bytes(1142976) + bytes([255]) * 3904
        full = hashlib.sha256(data).hexdigest()
        signed = hashlib.sha256(data[:1142976]).hexdigest()
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'FULL', full), patch.object(o, 'SIGNED', signed):
            path = Path(tmp)
            record = dict(sha256=full, length=len(data), matches_expected=True,
                          signed_acpu_body_and_header_match=True, sector_tail_matches_original=True,
                          loop_resumed_after_each_read=True)
            (path/'result.json').write_text(json.dumps(record))
            for offset in range(0, len(data), 65536):
                (path/f'acpu-{offset:06x}.bin').write_bytes(data[offset:offset+65536])
            o.installed(path)
            (path/'acpu-110000.bin').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                o.installed(path)
