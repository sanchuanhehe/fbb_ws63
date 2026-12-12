"""Read-only synthetic counterexamples for the one-round retained START audit."""
import struct
import unittest

import retained_start as audit


def fixture():
    data = {k:bytearray(size) for k,(_,size) in audit.ranges().items()}
    for i,(n,pdu) in enumerate([(11,'05031700'),(76,'13031100010102'),
                                (8,'1303110002020102'),(7,'13031100030102')]):
        struct.pack_into('<IH10s',data[f'b0-in{i}'],0,1,n,bytes.fromhex(pdu))
    struct.pack_into('<I',data['b0-watch'],0,1)
    struct.pack_into('<IIH',data['b0-serial'],0,1,0,17)
    struct.pack_into('<I4xQQQ',data['b0-time'],0,1,9618,38013,38480)
    struct.pack_into('<6I',data['stats'],0,23,12,0,0,12,0)
    s = data['session']
    struct.pack_into('<III',s,0,1,1,4)
    s[20]=3
    struct.pack_into('<8Bb3xI',s,52,1,0,1,0,0,1,0,0,-8,586)
    struct.pack_into('<14Q9I3B',s,76,8542050,8551749,9541819,*([0]*7),10572,0,0,9541819,
                     1,1,4,100,0,0,0,0,0,1,0,0)
    return data


TIMES = dict(queued=8370265, constructed=8422471, ready=8490916, admission=8492119, core_poll=9531942,
             deadline=9534991, notice=9551787)


class RetainedStart(unittest.TestCase):
    def test_read_geometry_and_copy_integrity(self):
        sample = fixture()
        spans = audit.ranges()
        self.assertEqual((len(spans), sum(size for _,size in spans.values())), (19,580))
        self.assertEqual(spans['b0-in3'], (0xa2b97c,16))
        self.assertEqual(spans['b1-in3'], (0xa2e7c4,16))
        copies = {f'{i}-{k}':bytes(v) for i in (1,2) for k,v in sample.items()}
        self.assertEqual(audit.matching_reads(copies,bytes(64)), sample)
        with self.assertRaises(ValueError):
            audit.matching_reads(copies,b'x'*64)
        for name in copies:
            for data in (copies[name][1:], bytes([copies[name][0]^1])+copies[name][1:]):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    audit.matching_reads(dict(copies,**{name:data}),bytes(64))
        with self.assertRaises(ValueError):
            audit.matching_reads(dict(copies,other=b''),bytes(64))

    def test_poll_quantization_is_not_the_dispatch_time(self):
        s = fixture()
        s['b0-in3'][13:] = b'old'
        v = audit.decode(s,TIMES)
        self.assertEqual(v['ingress'][-1]['prefix'],'13031100030102')
        self.assertFalse(v['ingress'][1]['complete'])
        self.assertEqual(v['ssap_poll_start_us_inclusive'],[8480000,8480999])
        self.assertEqual(v['poll_lead_us_inclusive'],[9917,10916])
        self.assertEqual(v['poll_lead_to_stage10_us_inclusive'],[11120,12119])
        self.assertEqual(v['backend']['late_us'],6828)
        self.assertEqual(v['backend']['step_polls'],[100,0,0])
        self.assertFalse(v['second_defer_seen'])
        self.assertNotIn('reject_code',v)

    def test_even_matching_copies_must_agree_with_owner_and_protocol(self):
        for name,offset in [('b0-queue',4), ('b0-queue',5), ('b0-watch',0), ('b1-in0',0),
                            ('b0-in3',0), ('b0-in3',4), ('b0-in3',8), ('b0-in3',10),
                            ('b0-in2',10), ('stats',4), ('stats',12), ('stats',20),
                            ('b0-serial',0), ('b0-serial',4), ('b0-serial',8),
                            ('session',4), ('session',8), ('session',20), ('session',56),
                            ('session',60), ('session',64), ('session',76+56),
                            ('session',76+104), ('session',76+120), ('session',76+128),
                            ('session',76+136), ('session',76+144), ('session',76+148)]:
            s = fixture()
            s[name][offset] ^= 1
            with self.subTest(name=name,offset=offset), self.assertRaises(ValueError):
                audit.decode(s,TIMES)

    def test_overlapping_or_late_ssap_poll_cannot_prove_lead(self):
        for ms in (30000, 38490, 38491, 39500):
            s = fixture()
            struct.pack_into('<Q',s['b0-time'],24,ms)
            with self.subTest(ms=ms), self.assertRaises(ValueError):
                audit.decode(s,TIMES)
        with self.assertRaises(ValueError):
            audit.decode(fixture(),dict(TIMES,ready=8480999))
        self.assertEqual(audit.decode(fixture(),dict(TIMES,ready=8481000))['poll_lead_us_inclusive'][0],1)

    def test_backend_before_deadline_or_after_notice(self):
        for now in (9534990, 9551788):
            s = fixture()
            for pos in (16,104):
                struct.pack_into('<Q',s['session'],76+pos,now)
            with self.assertRaises(ValueError):
                audit.decode(s,TIMES)

    def test_no_uart_or_crossed_frozen_window(self):
        with self.assertRaises(ValueError):
            audit.uart_times(b'')
        with self.assertRaises(ValueError):
            audit.decode(fixture(),dict(TIMES,core_poll=TIMES['deadline']))

    def test_stage10_cannot_precede_ready(self):
        with self.assertRaises(ValueError):
            audit.decode(fixture(),dict(TIMES,admission=TIMES['ready']-1))


if __name__ == '__main__':
    unittest.main()
