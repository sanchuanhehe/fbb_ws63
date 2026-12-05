import unittest

from compare_source_identity import reciprocal_read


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
