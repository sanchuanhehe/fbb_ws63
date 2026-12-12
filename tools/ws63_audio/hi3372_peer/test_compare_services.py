"""Synthetic branches of the read-only client/server evidence verdict."""
import unittest
from unittest.mock import patch
from coupler_rf import FANGGE_VENDOR_INSTALL_PAIR, FANGGE_VENDOR_GUARD_PAIR, FANGGE_VENDOR_MEDIA_PAIR
from observe_3372 import HOST_GUARD_SIGNED, HOST_PATH_IMAGES
from compare_services import (FANGGE, FANGGE_VENDOR_CONTEXT_PAIR, FANGGE_VENDOR_RADIO_PAIR, FANGGE_VENDOR_RADIO_2M_PAIR, FANGGE_VENDOR_CRC_PAIR,
                              PEER, STOCK_ACB_PHASE_IMAGES, STOCK_PEER_GFSK_2M_SIGNED, LOCAL_UPDATE_SIGNED, HOST_PATH_SIGNED, UNSET, VENDOR_OPEN_CAPTURE_SIGNED,
                              forward, offline_primary_requests, passive_mtu, primary, responder, reverse,
                              check_media_receipts, vendor_capture_pair_matches)


def good():
    conn = dict(connected=1, register_rc=0, connect_rc=0, generation=4, connected_generation=4, conn_id=9,
                pair_state_at_connect=1, address_type=0, address_sdk=PEER, disconnected=1, disconnect_reason=16)
    service = dict(generation=4, conn=9, initial_pair_state=1, callbacks_rc=0, register_rc=0, client=1,
                   unregister_rc=0, exchange_events=1, exchange_status=0, exchange_rc=0, mtu=247, ssap_version=0x101,
                   pair_rc=0, offers=0, confirm_rc=UNSET, paired=1, pair_status=0, authenticated=1,
                   auth_status=0, auth_info_present=1, find_rc=0, results=3, invalid=0, completed=1,
                   complete_status=0x8000610b, complete_type=1, as_start=100, as_end=120, ap_start=51, ap_end=65,
                   phase_name="found")
    return service, conn


class Services(unittest.TestCase):
    def test_media_receipts_reject_a_crossed_deployment_or_an_inferred_duration(self):
        image, package = FANGGE_VENDOR_MEDIA_PAIR
        verified = dict(image=image, package_sha256=package, verified_scope=[0x230000, 0x3c2000],
                        readback_sha256='verified', candidate_and_package_contract='follower')
        server = dict(verified, query_media=True, nominal_source_ms=3000, source_seconds=None, window_seconds=30)
        with patch('compare_services.verified_announcer', return_value=verified):
            check_media_receipts('same deployment', verified, server)
            for key in server:
                with self.subTest(missing=key), self.assertRaises(ValueError):
                    check_media_receipts('same deployment', verified, {k:v for k,v in server.items() if k != key})
            for bad in (dict(query_media=1), dict(source_seconds=3), dict(source_seconds=0),
                        dict(source_seconds=30), dict(nominal_source_ms=1000), dict(window_seconds=3)):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    check_media_receipts('same deployment', verified, dict(server, **bad))
            with self.assertRaises(ValueError):
                check_media_receipts('same deployment', dict(verified, readback_sha256='different'), server)
        old = dict(verified, image=FANGGE_VENDOR_GUARD_PAIR[0], package_sha256=FANGGE_VENDOR_GUARD_PAIR[1])
        with patch('compare_services.verified_announcer', return_value=old), self.assertRaises(ValueError):
            check_media_receipts('previous deployment', old, dict(server, **old))

    def test_query_media_only_matches_the_frozen_media_endpoints(self):
        from observe_3372 import HOST_MEDIA_SIGNED
        self.assertTrue(vendor_capture_pair_matches(HOST_MEDIA_SIGNED, FANGGE_VENDOR_MEDIA_PAIR))
        for image in (HOST_GUARD_SIGNED, HOST_PATH_SIGNED, VENDOR_OPEN_CAPTURE_SIGNED, 'unexpected'):
            self.assertFalse(vendor_capture_pair_matches(image, FANGGE_VENDOR_MEDIA_PAIR))
        for pair in (FANGGE_VENDOR_GUARD_PAIR, FANGGE_VENDOR_INSTALL_PAIR,
                     (FANGGE_VENDOR_MEDIA_PAIR[0], FANGGE_VENDOR_GUARD_PAIR[1])):
            self.assertFalse(vendor_capture_pair_matches(HOST_MEDIA_SIGNED, pair))

    def test_phase_control_only_pairs_with_the_exact_radio_observer(self):
        for image in STOCK_ACB_PHASE_IMAGES:
            two_mhz = image in (STOCK_PEER_GFSK_2M_SIGNED, LOCAL_UPDATE_SIGNED)
            self.assertEqual(vendor_capture_pair_matches(image, FANGGE_VENDOR_RADIO_PAIR), not two_mhz and image not in HOST_PATH_IMAGES)
            self.assertEqual(vendor_capture_pair_matches(image, FANGGE_VENDOR_GUARD_PAIR), image == HOST_GUARD_SIGNED)
            self.assertEqual(vendor_capture_pair_matches(image, FANGGE_VENDOR_RADIO_2M_PAIR), two_mhz)
            self.assertEqual(vendor_capture_pair_matches(image, FANGGE_VENDOR_CRC_PAIR), image == STOCK_PEER_GFSK_2M_SIGNED)
            self.assertEqual(vendor_capture_pair_matches(image, FANGGE_VENDOR_INSTALL_PAIR), image in (STOCK_PEER_GFSK_2M_SIGNED,HOST_PATH_SIGNED))
            self.assertFalse(vendor_capture_pair_matches(image, FANGGE_VENDOR_CONTEXT_PAIR))
            self.assertFalse(vendor_capture_pair_matches(image, ('unexpected', 'image')))
        self.assertTrue(vendor_capture_pair_matches(VENDOR_OPEN_CAPTURE_SIGNED, FANGGE_VENDOR_CONTEXT_PAIR))
        self.assertFalse(vendor_capture_pair_matches(VENDOR_OPEN_CAPTURE_SIGNED, FANGGE_VENDOR_GUARD_PAIR))
        self.assertFalse(vendor_capture_pair_matches('unexpected', FANGGE_VENDOR_GUARD_PAIR))
        self.assertFalse(vendor_capture_pair_matches('unexpected', FANGGE_VENDOR_RADIO_PAIR))

    def test_offline_primary_requires_real_bytes_inside_unique_binding(self):
        raw = (b"[AUDIOCTRL] PREBIND_WATCH generation=2\n"
               b"[AUDIOCTRL] CONNECTION id=17 state=1\n"
               b"[AUDIOCTRL] BOUND lcid=0 generation=2\n"
               b"[AUDIOCTRL] SERVICE_DB_WIRE lcid=0 length=6 pdu=04110100ffff irq=0\n"
               b"[AUDIOCTRL] CONNECTION id=17 state=2\n")
        station = dict(address_handoffs=1, handoff_address=FANGGE, generation=2, local_conn=17)
        decode = lambda data: offline_primary_requests(data, station)
        row = decode(raw)["requests"][0]
        self.assertEqual((row["first"], row["last"], row["entry_scope"], row["lcid"], row["parent"]),
                         (1, 65535, "mixed", 0, 17))
        self.assertFalse(row["multiple_responses"])
        for changed in (b"04190100ffff", b"04510100ffff", b"04130100ffff", b"041101000000", b"04110100ff"):
            self.assertFalse(decode(raw.replace(b"04110100ffff", changed))["requests"])
        for data in (raw + raw, raw.replace(b"id=17 state=1",b"id=16 state=1"),
                     raw.replace(b"lcid=0 length", b"lcid=17 length"),
                     raw.replace(b"BOUND lcid=0 generation=2", b"BOUND lcid=0 generation=3"),
                     raw.replace(b"irq=0", b"irq=1")):
            self.assertFalse(decode(data)["requests"])
        lines = raw.splitlines(keepends=True)
        self.assertFalse(decode(b"".join(lines[:3]+[lines[4],lines[3]]))["requests"])

    def test_server_mtu_is_independent_of_local_client_info_and_version_padding(self):
        raw = (b"[AUDIOCTRL] QUERY_MTU_END version=1 generation=2 conn=0 events=1 status=0 present=1 "
               b"mtu=251 callback_version=0 foreign=0 conflict=0 initiator=peer irq=0\n")
        station = dict(generation=2, local_conn=0)
        client = dict(completion="completed", mtu=251, version=0x0101)
        f = lambda data: passive_mtu(data, station, client, True)["outcome"]
        self.assertEqual(f(raw), "mtu_confirmed_by_client_and_server")
        self.assertEqual(f(raw.replace(b"callback_version=0", b"callback_version=257")), f(raw))
        self.assertEqual(f(raw.replace(b"events=1", b"events=0")), "server_completion_unobserved")
        self.assertEqual(f(raw.replace(b"generation=2", b"generation=5")), "ambiguous_or_stale")
        self.assertEqual(f(raw.replace(b"status=0", b"status=2")), "server_completion_failed")
        self.assertEqual(f(raw.replace(b"mtu=251", b"mtu=100")), "mtu_disagreement_or_outside_campaign")
        local = b"[AUDIOCTRL] INFO client=0 conn=0 status=0x0 mtu=251\n"
        self.assertEqual(f(local), "missing_or_ambiguous_record")
        self.assertEqual(passive_mtu(local, station, client, False)["outcome"], "not_instrumented")

    def test_end_not_found_after_valid_canonical_service_results(self):
        s, c = good()
        f = forward(s, c)
        self.assertEqual(f["verdict"], "both_services_found")
        self.assertEqual(f["primary"]["ranges"]["0606"], [51, 65])
        self.assertTrue(f["client_unregistered"])

    def test_prior_binding_is_distinct_from_a_new_pair(self):
        s, c = good()
        s.update(initial_pair_state=3, pair_rc=UNSET, paired=0, pair_status=UNSET)
        c["pair_state_at_connect"] = 3
        f = forward(s, c)
        self.assertTrue(f["pairing"]["previously_paired_state"])
        self.assertEqual(f["pairing"]["completion"], "unobserved")
        self.assertEqual(f["verdict"], "both_services_found")
        s.update(authenticated=0, auth_status=UNSET, auth_info_present=0)
        self.assertEqual(forward(s, c)["verdict"], "security_gate_unverified")

    def test_missing_or_failed_security(self):
        for delta, expected in [({"auth_status": 7}, "authentication_failed"), ({"pair_status": 6}, "pair_failed"),
                                ({"auth_info_present": 0}, "security_gate_unverified")]:
            s, c = good(); s.update(delta)
            self.assertEqual(forward(s, c)["verdict"], expected)

    def test_exchange_failure_earlier_than_pair_or_find(self):
        s, c = good()
        s.update(exchange_status=2, phase_name="failed", pair_rc=UNSET, find_rc=UNSET, paired=0,
                 authenticated=0, pair_status=UNSET, auth_status=UNSET, auth_info_present=0,
                 results=0, completed=0, as_start=0, as_end=0, ap_start=0, ap_end=0)
        f = forward(s, c)
        self.assertEqual(f["verdict"], "exchange_failed")
        self.assertEqual(f["exchange"]["status"], 2)
        self.assertEqual(f["pairing"]["request"], "not_issued")
        self.assertEqual(f["primary"]["outcome"], "not_issued")

    def test_request_and_callbacks_before_radio_completion(self):
        s, c = good()
        s.update(phase_name="lost_link", paired=0, pair_status=UNSET, authenticated=0, auth_info_present=0,
                 auth_status=UNSET, find_rc=UNSET, results=0, completed=0, complete_type=UNSET,
                 complete_status=UNSET, as_start=0, as_end=0, ap_start=0, ap_end=0)
        f = forward(s, c)
        self.assertEqual(f["pairing"]["request"], "accepted")
        self.assertEqual(f["verdict"], "pair_or_authentication_incomplete")
        self.assertEqual(f["primary"]["outcome"], "not_issued")
        c["connected_generation"] += 1
        self.assertEqual(forward(s, c)["verdict"], "connection_or_client_unverified")

    def test_no_complete_service_from_partial_or_broken_rows(self):
        for delta, expected in [({"find_rc": 1}, "request_rejected"), ({"find_rc": UNSET}, "inconsistent_record"),
                                ({"complete_status": 5}, "completion_failed"), ({"completed": 0}, "completion_unobserved"),
                                ({"ap_start": 0, "ap_end": 0}, "required_service_missing"),
                                ({"ap_start": 55, "ap_end": 120}, "invalid_result"),
                                ({"complete_type": 3}, "invalid_result"), ({"invalid": 1}, "invalid_result"),
                                ({"results": 1}, "invalid_result")]:
            s, _ = good(); s.update(delta)
            self.assertEqual(primary(s)["outcome"], expected)

    def test_reverse_is_separate_and_requires_matching_server_identity(self):
        payload = (b"[AUDIOCTRL] DEVICE_SERVER_HANDOFF type=0 generation=33 parent=0 address=eeef339b8d5c known_peer_only=1 irq=0\r\n"
                   b"[AUDIOCTRL] CONNECTION state=1 id=0 reason=0 irq=0\r\n"
                   b"[AUDIOCTRL] DISCOVERY client=0 conn=0 status=0xb\r\n"
                   b"[AUDIOCTRL] PEER_RANGES generation=33 conn=0 control_first=0 control_last=0 capability_first=0 capability_last=0\r\n")
        self.assertEqual(reverse(payload)["verdict"], "required_service_missing")
        self.assertEqual(reverse(payload.replace(b"client=0 conn=0", b"client=0 conn=1"))["verdict"], "unobserved")
        self.assertEqual(reverse(payload.replace(b"eeef339b8d5c", b"aaaabbbbcccc"))["verdict"], "unobserved")

    def test_incoming_server_counter_and_reverse_find_are_independent(self):
        payload = (b"[AUDIOCTRL] DEVICE_SERVER_HANDOFF type=0 generation=33 parent=0 address=eeef339b8d5c known_peer_only=1 irq=0\n"
                   b"[AUDIOCTRL] QUERY_RESPONDER version=1 reverse_find=0\n"
                   b"[AUDIOCTRL] INFO client=0 conn=0 status=0x2 mtu=251\n"
                   b"[AUDIOCTRL] QUERY_RESPONDER_END generation=33 conn=0 down=1 reason=28 pair_events=0 pair_status=0 "
                   b"auth_events=0 auth_status=0 auth_info=0 foreign=0 primary_requests=2 invalid=0 request_lcid=1 "
                   b"first=1 last=65535 scope=server-local-not-client-completion irq=0\n")
        station = reverse(payload)
        self.assertEqual(station["verdict"], "not_issued_by_design")
        self.assertEqual(station["info_completions"], [{"status": 2, "mtu": 251}])
        self.assertEqual(responder(payload, station)["primary_requests"], 2)
        self.assertEqual(responder(payload, dict(generation=31, local_conn=0)), {"records": 0})
