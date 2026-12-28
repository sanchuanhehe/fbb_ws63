"""Only synthetic objects. The real 64-byte witness is the outer caller's responsibility."""
import struct
import unittest

import restart_slots_result as slots
import test_restart_queue as clock
import test_same_member_result as normal
import test_tx_handoff_restart as tape

q = slots.prior.rq.queue


def fixture():
    return normal.records() | {slots.prior.rq.RECORD: bytes(q.SIZE)}


def decode(data, base=347, n=300):
    return slots.compare(data.__getitem__, normal.peer.fixture(300,300,(300,n),0), second_psn=base)


class SlotReceipts(unittest.TestCase):
    def test_required_integer_before_access(self):
        def unopened(key):
            self.fail(key)
        with self.assertRaises(TypeError):
            slots.compare(unopened,b'')
        with self.assertRaises(TypeError):
            slots.compare(unopened,b'',347)
        for base in (None, False, '347', 347.0, -1, 299, 65236, 65535):
            with self.subTest(base=base), self.assertRaises(ValueError):
                slots.compare(unopened,b'',second_psn=base)

    def test_full_and_legacy_replay(self):
        data = fixture()
        raw = normal.peer.fixture(300,300,(300,300),0)
        old = slots.prior.compare(data.__getitem__,raw)
        for base in (300,347,65235):
            result = decode(data,base)
            row = result.pop('slot_mapping')['windows'][1]
            expected = list(range(base,base+300))
            self.assertTrue(row['transport_match'] and row['full_content_and_transport'])
            self.assertEqual(row['sdk_psns'],expected)
            self.assertEqual(result['windows'][1]['g_to_t']['source']['sdk_indices'],list(range(300)))
            self.assertEqual(result['windows'][1]['t_to_g'],old['windows'][1]['t_to_g'])
            tr = result['g']['transport']
            self.assertEqual(tr['tx_handoff']['returned_ok'],list(range(300))+expected)
            self.assertEqual(tr['tx_dispatch']['returned'],list(range(300))+expected)
            self.assertEqual(result['g']['windows'][1]['g_to_t']['ramp_origin'],0x1005)
            if base==300:
                self.assertEqual(result,old)
        self.assertEqual(slots.prior.compare(data.__getitem__,raw),old)

    def test_terminal_miss_keeps_native_psn(self):
        data = fixture()
        h,d = data['tx-handoff'],data['tx-dispatch']
        for offset in (36,64,68):
            struct.pack_into('<I',h,offset,599)
        for offset in (157,237):
            h[offset] &= ~8
        struct.pack_into('<7I',d,68,1,646,11,0,0,16,1)
        data['media-completions'] = tape.credit(599,75,8,7)
        result = decode(data)
        tr = result['g']['transport']
        self.assertEqual(tr['tx_dispatch']['first_psn'],646)
        self.assertEqual(tr['tx_dispatch']['first_observation']['psn'],646)
        self.assertEqual(tr['tx_dispatch']['returned_without_a4'],[646])
        self.assertEqual(tr['tx_handoff']['sdk_missing'],[646])
        self.assertEqual(tr['tx_dispatch']['windows'][1]['returned_indices'][-1],299)
        row = result['slot_mapping']['windows'][1]
        self.assertFalse(tr['transport_complete'] or row['transport_match'] or row['full_content_and_transport'])
        for bad in (299,300,346,599,647,65535,65536+646):
            struct.pack_into('<I',d,72,bad)
            result = decode(data)
            self.assertIn('transport',result['g']['errors'])
            self.assertIsNone(result['slot_mapping']['windows'][1]['transport_match'])

    def test_cross_start_first_order_and_crossed_decoders(self):
        data,windows = tape.fixture((0,),(0,1))
        order = tape.order()
        struct.pack_into('<H',order,42,347)
        r = tape.assess(data,windows,first_order=order,second_psn=347)
        self.assertEqual(r['tx_first_order']['calls'][1]['psn'],347)
        with self.assertRaises(ValueError):
            slots.tx.decode_dispatch(data['tx-dispatch'],r['tx_handoff'])
        struct.pack_into('<H',order,42,300)
        with self.assertRaises(ValueError):
            tape.assess(data,windows,first_order=order,second_psn=347)

    def test_raw_order_contradiction_blocks_complete_despite_matching_masks(self):
        data = fixture()
        wrong = bytearray(data['tx-first-order'])
        struct.pack_into('<H',wrong,42,301)
        data['tx-first-order']=wrong
        report = decode(data)
        self.assertIn('tx-first-order',report['g']['errors'])
        for row in report['slot_mapping']['windows']:
            self.assertTrue(row['transport_match'])
            self.assertFalse(row['installation_psns'] or row['full_content_and_transport'])

    def test_receiver_index_not_sdk_psn(self):
        data = fixture()
        local,_ = tape.fixture(range(300),[n for n in range(300) if n!=99])
        data.update(local)
        normal.fg.put(data['media'],92,299,0,1)
        data['media'][176+99//8] &= ~(1<<(99%8))
        r = decode(data,n=299)
        row = r['slot_mapping']['windows'][1]
        self.assertTrue(row['transport_match'])
        self.assertNotIn(347+99,row['sdk_psns'])
        self.assertFalse(row['receiver_subset'] or row['full_content_and_transport'])
        self.assertEqual(r['windows'][1]['g_to_t']['comparison']['received_without_a4_return'],[99])

    def test_dynamic_queue_anchor_and_wrong_base(self):
        buf,j = clock.fixture()
        tr = j['g']['transport']
        for row in (j['windows'][1]['g_to_t']['source'],tr['tx_dispatch']['windows'][1],
                    tr['tx_handoff']['windows'][1]):
            row['psn_base']=347
        for n in (0,1):
            for copy in (0,1):
                offset=q.HEADER.size+(2+n)*q.STRIDE+60*copy
                struct.pack_into('<I',buf,offset+84,411)
                struct.pack_into('<II',buf,offset+92,347,409+8*n)
        result = q.decode_restart_queue(buf,j,second_psn=347)
        self.assertEqual(result['relation'],'new_psn_anchor')
        self.assertEqual(result['windows'][1]['points'][1]['psn_candidate'],355)
        self.assertEqual(q.decode_restart_queue(buf,j)['relation'],'unknown')
