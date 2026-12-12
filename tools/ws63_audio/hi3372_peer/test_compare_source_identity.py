import struct
import unittest

from compare_source_identity import control_identity, reciprocal_read


class TestReciprocalRead(unittest.TestCase):
    def setUp(self):
        self.raw = (b'[AUDIOCTRL] CONNECTION id=0 state=1\n'
                    b'[AUDIOCTRL] PEER_SOURCE_REQUEST generation=7 conn=0 phase=1 first=1 last=65535 rc=0 irq=0\n'
                    b'[AUDIOCTRL] PEER_SOURCE_REQUEST generation=7 conn=0 phase=2 first=16 last=18 rc=0 irq=0\n'
                    b'[AUDIOCTRL] PEER_SOURCE_REQUEST generation=7 conn=0 phase=3 first=18 last=0 rc=0 irq=0\n'
                    b'[AUDIOCTRL] PEER_SOURCE_VERIFIED generation=7 conn=0 instance=29 irq=0\n'
                    b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=19\n')
        self.local = dict(generation=7, local_conn=0)
        self.remote = dict(generation=3, local_conn=41)
        self.publisher = dict(initialized=True, phase=2, start_events=1, generation=3, connection=41, active=0,
                              service=16, name=17, instance=18, media=29, register_rc=0, callbacks_rc=0,
                              add_rc=0, name_rc=0, instance_rc=0, start_rc=0, start_status=0, invalid=0,
                              reads=1, instance_reads=1, last_read=18, wait_expired=0)

    def verdict(self, raw=None, **publisher_changes):
        return reciprocal_read(self.raw if raw is None else raw, self.local, self.remote,
                               dict(self.publisher, **publisher_changes))

    def test_distinct_local_ids_are_correlated_by_the_established_link(self):
        self.assertEqual(self.verdict(), 'authenticated_source_identity_confirmed')

    def test_reciprocal_control_is_bound_to_the_typed_range_and_real_ap2(self):
        self.publisher['server'] = 6
        control = bytearray(100)
        struct.pack_into('<4I', control, 0, 0x54434350, 1, 100, 2)
        struct.pack_into('<I', control, 44, 1)
        struct.pack_into('<4HB', control, 84, 19, 22, 23, 8, 6)
        ap = bytearray(340)
        struct.pack_into('<3I', ap, 0, 0x50414350, 1, 340)
        struct.pack_into('<3I', ap, 20, 3, 41, 1)
        struct.pack_into('<I6H', ap, 64, 1, 20, 21, 0, 7, 0, 4)
        ap[212:216] = b'\x02\x02\x00\x00'
        evidence = control_identity(control, ap, self.publisher)
        self.assertTrue(evidence['confirmed'])
        for obj, offset in ((control,44), (control,92), (ap,20), (ap,28), (ap,64),
                            (ap,78), (ap,81), (ap,213)):
            bad = bytearray(obj)
            bad[offset] ^= 1
            self.assertFalse(control_identity(bad if obj is control else control,
                                              bad if obj is ap else ap,self.publisher)['confirmed'])
        for invalid in (ap[:-1], bytes(1)+ap, b'BAD!'+ap[4:]):
            with self.assertRaises(ValueError):
                control_identity(control, invalid, self.publisher)
        first, second = self.raw.split(b'[AUDIOCTRL] PEER_SOURCE_REQUEST generation=7 conn=0 phase=3')
        raw = first.replace(b'state=1\n', b'state=1\n[AUDIOCTRL] BOUND lcid=17 generation=7 host_tid=2\n') + (
            b'[AUDIOCTRL] SERVICE_DB_DISCOVERY type=4 status=0 count=1 method=22 event=0 first=19 last=23 irq=0\n'
            b'[AUDIOCTRL] SERVICE_DB_DISCOVERY type=5 status=0 count=1 method=22 event=23 first=19 last=23 irq=0\n'
            b'[AUDIOCTRL] PEER_SOURCE_REQUEST generation=7 conn=0 phase=5 first=19 last=23 rc=0 irq=0\n'
            b'[AUDIOCTRL] PEER_SOURCE_REQUEST generation=7 conn=0 phase=6 first=21 last=0 rc=0 irq=0\n'
            b'[AUDIOCTRL] PEER_SOURCE_REQUEST generation=7 conn=0 phase=3') + second.replace(
                b'[AUDIOCTRL] PEER_SOURCE_VERIFIED',
                b'[AUDIOCTRL] PEER_SINK_VERIFIED generation=7 lcid=17 handle=21 group=2 ap=2 irq=0\n'
                b'[AUDIOCTRL] PEER_CONTROL_BOUND generation=7 lcid=17 method=22 event=23 irq=0\n'
                b'[AUDIOCTRL] PEER_SOURCE_VERIFIED')
        def check(data):
            return reciprocal_read(data, self.local, self.remote, self.publisher, control=evidence)
        expected = 'authenticated_source_identity_confirmed'
        self.assertEqual(check(raw), expected)
        self.assertNotEqual(self.verdict(raw), expected)
        self.assertNotEqual(check(self.raw), expected)
        for old, new in ((b'phase=6',b'phase=5'), (b'first=21',b'first=29'), (b'type=5',b'type=4'),
                         (b'handle=21',b'handle=20'), (b'lcid=17 method',b'lcid=7 method'),
                         (b'ap=2',b'ap=29'), (b'generation=7 lcid',b'generation=8 lcid')):
            self.assertNotEqual(check(raw.replace(old,new)), expected)

    def test_old_generation_or_after_disconnect_do_not_match(self):
        self.assertEqual(self.verdict(self.raw.replace(b'generation=7', b'generation=6')),
                         'reciprocal_connection_unverified')
        lines = self.raw.splitlines(keepends=True)
        lines[-1], lines[-2] = lines[-2], lines[-1]
        self.assertEqual(self.verdict(b''.join(lines)), 'reciprocal_requests_or_completion_missing')

    def test_only_the_actual_instance_handle_and_value_qualify(self):
        self.assertEqual(self.verdict(self.raw.replace(b'phase=3 first=18', b'phase=3 first=17')),
                         'reciprocal_handles_unverified')
        self.assertEqual(self.verdict(media=1), 'reciprocal_value_mismatch')
        self.assertEqual(self.verdict(start_events=0), 'publisher_start_unverified')
        self.assertEqual(self.verdict(instance_reads=0), 'publisher_read_unverified')
