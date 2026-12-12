"""Construct target-ABI RAM images from the existing independent PCM service vectors."""
import struct
import unittest
from compare_capabilities import ARENA, CACHE_BASE, CACHE_BYTES, PROPERTY, capability_verdict, property_reply_evidence
from compare_capabilities import cache_address, cache_view
from observe_3372 import HOST_PATH_SIGNED, HOST_GUARD_SIGNED, HOST_MEDIA_SIGNED, HOST_ICB_SIGNED, STOCK_PEER_GFSK_2M_SIGNED
from test_peer_discovery_evidence import ATTRS


def fixture(base=CACHE_BASE):
    gen, client, conn = 1, 7, 11
    services = dict(client_authenticated_services_found=True, hi3372_to_ws63=dict(generation=gen, client_id=client,
                    local_conn=conn, primary=dict(ranges={"0605":[0x100,0x180], "0606":[0x200,0x280]})))
    data = bytearray(CACHE_BYTES)
    rows = sorted(ATTRS, key=lambda row: row[2])
    reads = used = 0
    struct.pack_into("<I4HII", data, 0, gen,0x100,0x180,0x200,0x280,base+20,len(rows))
    for idx, (service, uuid, handle, value) in enumerate(rows):
        ptr = base+ARENA+used if value else 0
        PROPERTY.pack_into(data,20+idx*PROPERTY.size,service,uuid,handle,ptr,len(value))
        struct.pack_into("<I",data,532+4*idx,29)
        data[ARENA+used:ARENA+used+len(value)] = value
        used += len(value)
        reads += bool(value)
    struct.pack_into("<H4B2xi",data,1720,used,3,3,len(rows),reads,0)
    report = bytearray(96)
    struct.pack_into("<16I3i",report,0,0x43415050,1,96,gen,client,conn,0,4,0x606,0x243,0,0,0,0,len(rows),reads,0,0,0)
    struct.pack_into("<4H2B4H2B",report,76,0x126,0x241,0x242,0x243,42,9,0x113,0x221,0x222,0x223,91,7)
    return report, data, services


class Capabilities(unittest.TestCase):
    def test_host_paths_relocate_cache_without_trusting_wire_pointers(self):
        for image, base, other in ((HOST_PATH_SIGNED, 0x6000ff78, 0x6000fdf8),
                                   (HOST_GUARD_SIGNED, 0x6000ff78, 0x6000fdf8),
                                   (HOST_MEDIA_SIGNED, 0x60010af8, 0x6000ff78),
                                   (HOST_ICB_SIGNED, 0x60010ed8, 0x60010af8),
                                   (STOCK_PEER_GFSK_2M_SIGNED, 0x6000fdf8, 0x6000ff78)):
            self.assertEqual(cache_address(image), base)
            report, data, service = fixture(base)
            self.assertTrue(capability_verdict(report, data, service, base)['duplex_capability_confirmed'])
            with self.assertRaisesRegex(ValueError, 'property table'):
                cache_view(data, other)
            struct.pack_into('<I', data, 28, other+ARENA)
            with self.assertRaises(ValueError):
                cache_view(data, base)

    def test_server_property_replies_belong_to_verified_lifetime(self):
        station = dict(local_conn=0, generation=1)
        services = dict(two_endpoint_connection_observed=True, ws63_to_hi3372=station)
        cache = dict(rows=[dict(handle=19, length=4), dict(handle=20, length=6)])
        up = b"[AUDIOCTRL] CONNECTION id=0 state=1\n[AUDIOCTRL] BOUND lcid=0 generation=1\n"
        down = b"[AUDIOCTRL] CONNECTION id=0 state=2\n"
        reply = b"[AUDIOCTRL] PCM_PROPERTY_SERVE handle=19 request=0 status=0 length=4 result=0 irq=0\n"
        other = reply.replace(b"19 request=0", b"20 request=1").replace(b"length=4", b"length=6")
        self.assertEqual(property_reply_evidence(up+reply+other+down, services, cache)["outcome"],
                         "reply_handles_and_lengths_match")
        self.assertEqual(property_reply_evidence(up+reply+down+other, services, cache)["outcome"],
                         "reply_evidence_incomplete")
        self.assertEqual(property_reply_evidence(up+reply+other.replace(b"request=1", b"request=0")+down,
                                                 services, cache)["outcome"], "reply_evidence_incomplete")

    def test_two_independent_directions(self):
        report,data,service = fixture()
        r = capability_verdict(report,data,service)
        self.assertTrue(r["duplex_capability_confirmed"])
        self.assertEqual(r["directions"]["local_rx_remote_source"]["selected_from_peer"]["ap"],91)
        report[76]=0x25
        r = capability_verdict(report,data,service)
        self.assertEqual(r["outcome"],"selection_mismatch")
        self.assertTrue(r["directions"]["local_rx_remote_source"]["compatible"])

    def test_read_only_one_compatible_direction(self):
        report,data,service = fixture()
        # Keep all peer handles legal, remove only current remote-source availability.
        for i in range(len(ATTRS)):
            _,uuid,_,ptr,_ = PROPERTY.unpack_from(data, 20 + 16*i)
            if uuid==0x1077:
                struct.pack_into("<I",data,ptr-CACHE_BASE,0)
        struct.pack_into("<i",report,72,-2)
        report[86:96]=bytes(10)
        r = capability_verdict(report,data,service)
        self.assertEqual(r["outcome"],"no_duplex_intersection")
        self.assertTrue(r["directions"]["local_tx_remote_sink"]["compatible"])
        self.assertTrue(r["directions"]["local_rx_remote_source"]["agrees"])

    def test_zero_bss_and_cross_connection(self):
        report,data,service = fixture()
        self.assertEqual(capability_verdict(bytes(96),bytes(CACHE_BYTES),service)["outcome"],"not_started")
        with self.assertRaises(ValueError):
            capability_verdict(bytes(96),data,service)
        service["hi3372_to_ws63"]["generation"]+=1
        self.assertFalse(capability_verdict(report,data,service)["duplex_capability_confirmed"])

    def test_external_or_overlapping_pointer_is_never_followed(self):
        report,data,service = fixture()
        struct.pack_into("<I",data,28,CACHE_BASE+ARENA-1)
        with self.assertRaisesRegex(ValueError,"sequential owned"):
            capability_verdict(report,data,service)
        struct.pack_into("<I",data,12,0x70000000)
        with self.assertRaisesRegex(ValueError,"property table"):
            capability_verdict(report,data,service)

    def test_negative_read_result_keeps_stage_and_partial_cache(self):
        report,data,service = fixture()
        struct.pack_into("<I",report,28,5)
        struct.pack_into("<i",report,64,-3)
        result=capability_verdict(report,data,service)
        self.assertEqual(result["outcome"],"query_failed")
        self.assertEqual(result["report"]["result"],-3)
        self.assertFalse(result["duplex_capability_confirmed"])
