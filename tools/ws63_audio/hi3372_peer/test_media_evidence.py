import struct
import unittest

import media_evidence as m


class NativeMedia(unittest.TestCase):
    def test_absent_is_not_zero(self):
        for decode,n in ((m.methods,84),(m.request,128),(m.media,960),(m.icb,24)):
            self.assertIsNone(decode(bytes(n)))
            with self.assertRaises(ValueError):
                decode(bytes(n-1))

    def test_actual_reply_length(self):
        raw=bytearray(84)
        struct.pack_into('<3I',raw,0,0x534d4350,1,84)
        struct.pack_into('<III6s',raw,44,0,1,4,bytes.fromhex('03010200ffff'))
        struct.pack_into('<III6s',raw,64,0,1,6,bytes.fromhex('040201000200'))
        self.assertEqual(m.methods(raw)['start']['value'],'03010200')
        self.assertEqual(m.methods(raw)['stop']['value'],'040201000200')
        raw[52]=7
        with self.assertRaises(ValueError):
            m.methods(raw)

    def test_original_request_id_and_received_bytes(self):
        raw=bytearray(128)
        struct.pack_into('<2Q3I',raw,0,13,50,0x434d4350,1,128)
        struct.pack_into('<2I3HB3s',raw,104,19,8,3,10,0,3,b'\x03\x01\x02')
        r=m.request(raw)
        self.assertEqual((r['request_id'],r['request'],r['request_generation'],r['method']),(0,'030102',19,10))
        raw[118]=5
        with self.assertRaises(ValueError):
            m.request(raw)

    def test_icb_never_relabels_ts_or_fragment_as_pcm(self):
        raw=bytearray(24)
        struct.pack_into('<II4H',raw,0,1,328,0xa2,324,65535,320)
        self.assertEqual(m.icb(raw)['sequence'],65535)
        for flag in (16,32,48,64):
            raw[9]=flag
            self.assertNotIn('sequence',m.icb(raw))

    def test_content_index_does_not_supply_dli_id(self):
        raw=bytearray(960)
        struct.pack_into('<6I6Q',raw,0,0x4d414350,1,960,3,1,0xa2,100,101,102,3000100,808,821)
        # Index 299, independent native PSN zero. Bitmaps are separate.
        raw[176+37]=raw[216+37]=raw[256+37]=8
        for off in (92,112,116,136,896):
            raw[off]=1
        r=m.media(raw)
        self.assertTrue(r['balanced'])
        self.assertEqual(r['source_elapsed_us'],3000000)
        self.assertEqual(r['generation_span_us'],1)
        self.assertEqual(r['rx_dli_by_ramp'],[[299,0]])
        raw[256+37]=4
        self.assertFalse(m.media(raw)['balanced'])
        raw[216+37]=16
        with self.assertRaises(ValueError):
            m.media(raw)

    def test_credit_cannot_supply_a_missing_callback(self):
        rows=m.ws63(b'[AUDIOPCM] STATS tx_used=0 rx_used=0 credits=2\n')
        self.assertTrue(m.follower_checks(rows)['pools'])
        self.assertFalse(m.follower_checks(rows)['callbacks'])
        rows['STATS']*=2
        self.assertFalse(m.follower_checks(rows)['pools'])

    def test_source_is_measured_and_missing_log_is_not_inferred(self):
        packet=b'[AUDIOPCM] SOURCE_RUN first_us=128 last_us=130 stop_observed_us=180 clock_errors=0\r\n'
        self.assertEqual(m.ws63(packet)['generation_span_us'],2)
        self.assertEqual(m.ws63(packet)['first_to_stop_us'],52)
        for row in (packet+packet,packet[:-1],packet.replace(b'errors=0',b'errors=1')):
            self.assertNotIn('generation_span_us',m.ws63(row))
