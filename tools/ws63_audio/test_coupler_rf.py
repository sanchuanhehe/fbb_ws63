"""Bounded device/image scope counterexamples; no hardware access."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import coupler_rf as c
from control_campaign import reset_command
from hi3372_peer.observe_309 import capture_policy, verified_announcer
import periodic_native_snapshot as snapshots


class CouplerScope(unittest.TestCase):
    def check_distinct_media_pair(self, pair, feature):
        self.assertIn(pair, c.FANGGE_VENDOR_MEDIA_PAIRS)
        self.assertIn(feature, c.peer_announcer_identity(*pair))
        for sha in pair:
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
        for image, package in c.FANGGE_VENDOR_MEDIA_PAIRS:
            if (image, package) != pair:
                for mixed in ((image, pair[1]), (pair[0], package)):
                    with self.subTest(mixed=mixed), self.assertRaises(ValueError):
                        c.peer_announcer_identity(*mixed)

    def test_rx_edge_keeps_tx_retire_extent_but_requires_both_new_artifacts(self):
        self.check_distinct_media_pair(c.FANGGE_VENDOR_RX_EDGE_PAIR, "RX_EDGE")
        self.assertIn("TX_RETIRE", c.peer_announcer_identity(*c.FANGGE_VENDOR_RX_EDGE_PAIR))
        self.assertEqual(c.peer_announcer_interval(1657536), c.peer_announcer_interval(1656512))
        self.assertEqual(c.peer_announcer_interval(1657536), (0x230000, 0x3c5000))

    def test_b2_map_has_a_distinct_pair_and_does_not_grow_the_application_area(self):
        self.check_distinct_media_pair(c.FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, "B2_MAP")
        self.assertEqual(c.peer_announcer_interval(1653888), (0x230000, 0x3c4000))

    def test_tx_pd_cannot_reuse_any_other_media_image_or_package(self):
        self.check_distinct_media_pair(c.FANGGE_VENDOR_MEDIA_TX_PD_PAIR, "TX_PD")
        self.assertEqual(c.peer_announcer_interval(1653184), (0x230000, 0x3c4000))

    def test_map_ingress_requires_its_own_package_and_one_more_sector(self):
        self.check_distinct_media_pair(c.FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR, "MAP_INGRESS")
        self.assertEqual(c.peer_announcer_interval(1651904), (0x230000,0x3c4000))
        self.assertEqual(c.peer_announcer_interval(1650496), (0x230000,0x3c3000))

    def test_media_window_does_not_measure_the_pcm_source(self):
        for pair in c.FANGGE_VENDOR_MEDIA_PAIRS:
            self.assertEqual(capture_policy(pair),
                             dict(source_seconds=None, window_seconds=30, query_media=True, nominal_source_ms=3000))
        self.assertEqual(capture_policy(c.FANGGE_VENDOR_GUARD_PAIR), dict(source_seconds=0, window_seconds=30))
        # The media candidate grows across the last four previously untouched sectors.
        self.assertEqual(c.peer_announcer_interval(1643392), (0x230000, 0x3c2000))
        # RX_LENGTH fills more of the last sector but does not grow the write scope.
        self.assertEqual(c.peer_announcer_interval(1644736), (0x230000, 0x3c2000))

    def test_early_start_keeps_parked_scope_but_requires_its_own_receipt(self):
        parked, start = c.FANGGE_VENDOR_MEDIA_PARKED_PAIR, c.FANGGE_VENDOR_MEDIA_START_PAIR
        for pair, length in ((parked, 1646208), (start, 1646272)):
            self.assertIn(pair, c.FANGGE_VENDOR_MEDIA_PAIRS)
            self.assertEqual(c.peer_announcer_interval(length), (0x230000, 0x3c2000))
        self.assertIn('parked ingress evidence', c.peer_announcer_identity(*parked))
        self.assertIn('early START AS refusal', c.peer_announcer_identity(*start))

    def test_peer_observer_checks_actual_xip_content_and_flash_scope(self):
        image, package = b'PCM discovery fixture', b'test package'
        pair = tuple(hashlib.sha256(value).hexdigest() for value in (image, package))
        full = image.ljust(4096, b'\xff')
        with tempfile.TemporaryDirectory() as tmp, patch.dict(c.FANGGE_QUERY_PEERS, {pair: '1175a496ea17'}):
            trial = Path(tmp)
            (trial / 'flash309').mkdir()
            (trial / 'readback309').mkdir()
            flash = dict(c.peer_announcer_metadata(image, package), serial='23121309', entry='ws63-audio',
                         phase='finished', terminal=True, flash_exit=0, reset_exit=0)
            before = dict(serial='23121309', scope=[c.BEGIN, c.BEGIN + len(full)], bytes_read=len(full),
                          sha256_read=hashlib.sha256(full).hexdigest(), signed_image_length=len(image),
                          same_signed_image=True, whole_range_matches=True, cpu_running_before_and_after=True,
                          erased_pad=True)
            def verify(meta, receipt, data):
                (trial / 'flash309/metadata.json').write_text(json.dumps(meta))
                (trial / 'readback309/result.json').write_text(json.dumps(receipt))
                (trial / 'readback309/application.bin').write_bytes(data)
                return verified_announcer(trial)
            self.assertEqual(verify(flash, before, full)['readback_sha256'], before['sha256_read'])
            # Equal erase spans do not make media contracts interchangeable.
            with patch('hi3372_peer.observe_309.FANGGE_VENDOR_MEDIA_PAIRS', (pair,)):
                self.assertEqual(verify(flash, before, full)['verified_scope'], before['scope'])
                for other in (None, *(c.peer_announcer_identity(*p) for p in c.FANGGE_VENDOR_MEDIA_PAIRS)):
                    with self.assertRaises(ValueError):
                        verify(dict(flash, candidate_and_package_contract=other), before, full)
            for change in (dict(serial='23121305'), dict(peer_announcer=False), dict(coupler_rf=True),
                           dict(application_end=c.BEGIN+8192), dict(terminal=False), dict(reset_exit=1),
                           dict(package_sha256='bad')):
                with self.assertRaises(ValueError):
                    verify(dict(flash, **change), before, full)
            for data in (b'?' + full[1:], full[:-1] + b'\x00', full[:-1]):
                # A self-consistent hash in the receipt cannot attest altered bytes.
                with self.assertRaises(ValueError):
                    verify(flash, dict(before, sha256_read=hashlib.sha256(data).hexdigest()), data)
            for change in (dict(signed_image_length=len(image)+1), dict(erased_pad=False),
                           dict(cpu_running_before_and_after=False)):
                with self.assertRaises(ValueError):
                    verify(flash, dict(before, **change), full)

    def test_peer_announce_scope_checks_server_pair_and_erase_extent(self):
        image, package = b'i' * 4097, b'p'
        server = {'node': 2, 'files': {'ws63-audio-sign.bin': hashlib.sha256(image).hexdigest(),
                                       'ws63-audio-app.fwpkg': hashlib.sha256(package).hexdigest()}}
        profile = {'source_commit': 'f4cd0eaeccb016180056ef7ecea5e29dcb7172ce',
                   'application_begin': c.BEGIN, 'images': [server]}
        with tempfile.TemporaryDirectory() as td, patch.object(c, 'ROOT', Path(td)):
            config = Path(td) / 'tools/ws63_audio/configs/device-server-query.json'
            config.parent.mkdir(parents=True)
            config.write_text(json.dumps(profile))
            self.assertEqual(c.peer_announcer_contract(image, package), (c.BEGIN, c.BEGIN + 8192))
            fangge, fangge_package = b'designated target', b'designated package'
            pair = tuple(hashlib.sha256(data).hexdigest() for data in (fangge, fangge_package))
            with patch.dict(c.FANGGE_QUERY_PEERS, {pair: '1175a496ea17'}):
                info = c.peer_announcer_metadata(fangge, fangge_package)
                self.assertIn('1175a496ea17', info['candidate_and_package_contract'])
                self.assertEqual((info['image_sha256'], info['package_sha256']), pair)
                self.assertEqual(info['application_end'], c.BEGIN + 4096)
                for bad_image, bad_package in ((b'changed', package), (image, b'changed'),
                                               (image, fangge_package), (fangge, package)):
                    with self.assertRaises(ValueError):
                        c.peer_announcer_contract(bad_image, bad_package)
                for size in (0, c.REPAIRED_END - c.BEGIN + 1):
                    with self.assertRaises(ValueError):
                        c.peer_announcer_interval(size)
            config.write_text(json.dumps(dict(profile, images=[dict(server, node=1)])))
            with self.assertRaises(ValueError):
                c.peer_announcer_contract(image, package)

    def test_frozen_query_packages_cannot_be_swapped_between_peer_addresses(self):
        entries = {peer: pair for pair, peer in c.FANGGE_QUERY_PEERS.items()}
        old, new = entries['1175a496ea17'], entries['eeef339b8d5c']
        for expected, pair in entries.items():
            self.assertIn(expected, c.peer_announcer_identity(*pair))
        responder = c.FANGGE_RESPONDER_PAIR
        self.assertIn('SSAPS responder', c.peer_announcer_identity(*responder))
        passive = c.FANGGE_PASSIVE_MTU_PAIR
        self.assertIn('peer-initiated MTU', c.peer_announcer_identity(*passive))
        source = c.FANGGE_SOURCE_CONFIG_PAIR
        self.assertIn('source CONFIGURE', c.peer_announcer_identity(*source))
        identity = c.FANGGE_SOURCE_IDENTITY_PAIR
        self.assertIn('reciprocal source identity', c.peer_announcer_identity(*identity))
        sink = c.FANGGE_SINK_CONFIG_PAIR
        self.assertIn('duplex PCM configuration', c.peer_announcer_identity(*sink))
        parent = c.FANGGE_NATIVE_PARENT_PAIR
        self.assertIn('authenticated Controller parent observation', c.peer_announcer_identity(*parent))
        auth = c.FANGGE_NATIVE_AUTH_PAIR
        self.assertIn('peer-initiated protected Controller parent', c.peer_announcer_identity(*auth))
        group = c.FANGGE_NATIVE_GROUP_PAIR
        self.assertIn('negotiated group IDs', c.peer_announcer_identity(*group))
        native_open = c.FANGGE_NATIVE_OPEN_PAIR
        self.assertIn('passive native OPEN', c.peer_announcer_identity(*native_open))
        open_ingress = c.FANGGE_NATIVE_OPEN_INGRESS_PAIR
        self.assertIn('LLCP ingress trace', c.peer_announcer_identity(*open_ingress))
        vendor_ingress = c.FANGGE_VENDOR_OPEN_CAPTURE_PAIR
        self.assertIn('vendor OPEN ingress', c.peer_announcer_identity(*vendor_ingress))
        precursor = c.FANGGE_VENDOR_PRECURSOR_CAPTURE_PAIR
        self.assertIn('vendor precursor ingress', c.peer_announcer_identity(*precursor))
        context = c.FANGGE_VENDOR_CONTEXT_PAIR
        self.assertIn('owned vendor proposal context', c.peer_announcer_identity(*context))
        radio = c.FANGGE_VENDOR_RADIO_PAIR
        self.assertIn('conditional B0/B2 radio comparison', c.peer_announcer_identity(*radio))
        radio_2m = c.FANGGE_VENDOR_RADIO_2M_PAIR
        self.assertIn('conditional 2 MHz B0/B2 radio comparison', c.peer_announcer_identity(*radio_2m))
        radio_crc = c.FANGGE_VENDOR_CRC_PAIR
        self.assertIn('conditional B0/B2 CRC readout', c.peer_announcer_identity(*radio_crc))
        install, guard, media = c.FANGGE_VENDOR_INSTALL_PAIR, c.FANGGE_VENDOR_GUARD_PAIR, c.FANGGE_VENDOR_MEDIA_PAIR
        self.assertIn('first-map guard', c.peer_announcer_identity(*install))
        self.assertIn('first failure trace', c.peer_announcer_identity(*guard))
        self.assertIn('320B/10ms PCM follower', c.peer_announcer_identity(*media))
        media_icb = c.FANGGE_VENDOR_MEDIA_ICB_PAIR
        self.assertIn('RX_LENGTH', c.peer_announcer_identity(*media_icb))
        self.assertNotEqual(c.peer_announcer_identity(*media_icb), c.peer_announcer_identity(*media))
        flow = c.FANGGE_VENDOR_MEDIA_FLOW_PAIR
        self.assertIn('RXPD', c.peer_announcer_identity(*flow))
        self.assertEqual(c.peer_announcer_interval(1645568), (0x230000, 0x3c2000))
        with self.assertRaises(ValueError):
            c.peer_announcer_identity(flow[0],media_icb[1])
        for image, package in (install, guard, *c.FANGGE_VENDOR_MEDIA_PAIRS):
            self.assertNotIn(image, c.CANDIDATE_PACKAGES)
            self.assertNotIn(image, c.REPAIRED_PACKAGES)
        with self.assertRaises(ValueError):
            c.peer_announcer_identity(radio_2m[0], radio[1])
        with self.assertRaises(ValueError):
            c.peer_announcer_identity(radio_crc[0], radio_2m[1])
        reverse = c.FANGGE_NATIVE_OPEN_REVERSE_PAIR
        self.assertIn('node2 role G', c.peer_announcer_identity(*reverse))
        pair_owner = c.FANGGE_NATIVE_OPEN_PAIR_OWNER_PAIR
        self.assertIn('309 initiates pairing', c.peer_announcer_identity(*pair_owner))
        pre_bind = c.FANGGE_NATIVE_OPEN_PRE_BIND_PAIR
        self.assertIn('pairing before audio bind', c.peer_announcer_identity(*pre_bind))
        fresh = c.FANGGE_NATIVE_OPEN_FRESH_PAIR
        self.assertIn('known peer fresh pair', c.peer_announcer_identity(*fresh))
        feature = c.FANGGE_NATIVE_OPEN_FEATURE_PAIR
        self.assertIn('feature RX trace', c.peer_announcer_identity(*feature))
        pairs = (old, new, responder, passive, source, identity, sink, parent, auth, group, native_open, open_ingress, vendor_ingress, precursor, context, radio, reverse,
                 pair_owner, pre_bind, fresh, feature, install, guard, *c.FANGGE_VENDOR_MEDIA_PAIRS, radio_2m, radio_crc)
        for image, expected in pairs:
            for _, package in pairs:
                if expected != package:
                    with self.assertRaises(ValueError):
                        c.peer_announcer_identity(image, package)

    def test_repaired_scope_does_not_replace_original_contract(self):
        data=b'repaired candidate';package=b'exact repaired loader package'
        digest=hashlib.sha256(data).hexdigest();ph=hashlib.sha256(package).hexdigest()
        with patch.dict(c.REPAIRED_PACKAGES,{digest:ph},clear=True):
            self.assertEqual(c.serial_package_contract(data,package,repaired=True),digest)
            with self.assertRaises(ValueError):c.serial_package_contract(data,package)
            with self.assertRaises(ValueError):c.serial_package_contract(data,b'other',repaired=True)
            with self.assertRaises(ValueError):c.image_contract(data,repaired=1)
            with self.assertRaises(ValueError):c.image_contract(data,restore=True,repaired=True)

    def test_retired_start_journal_never_proves_live_source(self):
        deferred=c.trigger_context('media-two',{'pcm_body_periodic_journal_version':1})
        self.assertEqual(deferred['emission'],'retired-control-journal')
        self.assertFalse(deferred['source_active_proven'])
        self.assertFalse(deferred['live_source_trigger_eligible'])
        self.assertFalse(c.trigger_context('media-one',{})['source_active_proven'])
        with self.assertRaises(ValueError):c.trigger_context('other',{})

    def test_prepared_control_selection_keeps_postcontrol_and_rejects_media(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'pre.iq16';p.write_bytes(b'original control')
            pre={'label':'pre','complete':True,'local_path':str(p),'summary':{'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}}
            value={'boot_id':'same','actual':{'LO':'2441000000'},'captures':[pre]}
            self.assertEqual(c.prepared_precontrol(value,'same',value['actual']),pre)
            value['captures'].append(dict(pre,label='post'))
            self.assertEqual(c.prepared_precontrol(value,'same',value['actual']),pre)
            value['captures'].append(dict(pre,label='media-one'))
            with self.assertRaises(ValueError):c.prepared_precontrol(value,'same',value['actual'])
            value['captures'].pop()
            with self.assertRaises(ValueError):c.prepared_precontrol(value,'other',value['actual'])
            p.write_bytes(b'changed')
            with self.assertRaises(ValueError):c.prepared_precontrol(value,'same',value['actual'])

    def test_periodic_admission_changes_only_explicit_pair(self):
        from pcm_profile import periodic_body_capture_profile
        from test_periodic_body_capture import build
        normal={'23121301':build(1),'23121305':build(2)}
        pair={'23121301':build(1),'23121309':build(2)}
        self.assertEqual(periodic_body_capture_profile(normal),periodic_body_capture_profile(pair,coupler_rf=True))
        for value,scope in ((pair,False),(normal,True),(pair,1)):
            with self.assertRaises(ValueError):periodic_body_capture_profile(value,coupler_rf=scope)
        pair['23121309']['pcm_tx_storage_alignment']=2
        with self.assertRaises(ValueError):periodic_body_capture_profile(pair,coupler_rf=True)

    def test_default_reset_scope_stays_original_pair(self):
        for sn in ('23121301', '23121305'):
            self.assertIn('adapter serial '+sn, ' '.join(reset_command(Path('/hs'), sn)))
        for sn in ('23121309', '23121302', 'foreign'):
            with self.assertRaises(ValueError):reset_command(Path('/hs'), sn)
        for sn in ('23121301', '23121309'):
            self.assertIn('adapter serial '+sn, ' '.join(reset_command(Path('/hs'), sn, True, coupler_rf=True)))
        for sn in ('23121305', '23121302'):
            with self.assertRaises(ValueError):reset_command(Path('/hs'), sn, coupler_rf=True)
        with self.assertRaises(ValueError):reset_command(Path('/hs'), '23121309', coupler_rf=1)

    def test_unpinned_image_rejected_before_output_or_process(self):
        with tempfile.TemporaryDirectory() as td:
            image=Path(td)/'image';image.write_bytes(b'unknown')
            for restore in (False, True):
                with patch.object(c.subprocess,'Popen') as process:
                    with self.assertRaises(ValueError):c.program_309(image,Path(td)/'out',restore=restore)
                    process.assert_not_called();self.assertFalse((Path(td)/'out').exists())
        for data in (b'', b'x'*(c.END-c.BEGIN+1)):
            with self.assertRaises(ValueError):c.image_contract(data)
        with self.assertRaises(ValueError):c.image_contract(b'x',restore=1)

    def test_restore_needs_identity_and_whole_authorized_range(self):
        data=b'x'*(c.END-c.BEGIN)
        with patch.object(c,'RESTORE',hashlib.sha256(data).hexdigest()):
            self.assertEqual(c.image_contract(data,True),c.RESTORE)
            with self.assertRaises(ValueError):c.image_contract(data[:-1],True)
            with self.assertRaises(ValueError):c.image_contract(b'y'+data[1:],True)
        with patch.object(c,'CANDIDATES',{hashlib.sha256(b'candidate').hexdigest()}):
            self.assertEqual(c.image_contract(b'candidate'),hashlib.sha256(b'candidate').hexdigest())

    def test_serial_package_must_match_the_pinned_application(self):
        image,package=b'candidate',b'exact package'
        digest=hashlib.sha256(image).hexdigest()
        with patch.object(c,'CANDIDATES',{digest}),patch.object(c,'CANDIDATE_PACKAGES',{digest:hashlib.sha256(package).hexdigest()}):
            self.assertEqual(c.serial_package_contract(image,package),digest)
            with self.assertRaises(ValueError):c.serial_package_contract(image,b'other package')
            with self.assertRaises(ValueError):c.serial_package_contract(b'other image',package)

    def test_default_resource_scope_rejects309_before_access(self):
        q=[{'serial':sn,'build':Path('/build'),'flash_record':Path('/receipt')} for sn in ('23121301','23121309')]
        with patch.object(snapshots,'capture') as capture:
            with self.assertRaises(ValueError):snapshots.capture_pair_resources(q,Path('/tmp/uncreated'))
            capture.assert_not_called()
        q[0]['serial']='23121305'
        with patch.object(snapshots,'capture') as capture:
            with self.assertRaises(ValueError):snapshots.capture_pair_resources(q,Path('/tmp/uncreated'),coupler_rf=True)
            capture.assert_not_called()

    def test_explicit_pair_collects_both_without_free_or_retry(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'artifacts').mkdir()
            q=[{'serial':sn,'build':Path('/build'),'flash_record':Path('/receipt')} for sn in ('23121301','23121309')]
            calls=[]
            def capture(sn,*args,**kwargs):
                calls.append((sn,kwargs));return {'quiet':True,'resumed':True,'values':{}}
            with patch.object(snapshots,'ROOT',root),patch.object(snapshots,'capture',side_effect=capture):
                result=snapshots.capture_pair_resources(q,root/'artifacts/test',coupler_rf=True)
            self.assertTrue(result['completed'] and result['resources_quiet'] and result['CPU_resumed'])
            self.assertEqual([sn for sn,_ in calls],['23121301','23121309'])
            self.assertTrue(all(kw['coupler_rf'] is True for _,kw in calls))


if __name__=='__main__':unittest.main()
