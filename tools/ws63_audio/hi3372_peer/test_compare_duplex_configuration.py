import unittest

from compare_duplex_configuration import compare_sink_reply, retire_control


class TestDuplexConfiguration(unittest.TestCase):
    def setUp(self):
        src = bytes((1,1,1)) + bytes(68) + bytes((1,))
        sink = src[:2] + bytes((2,)) + src[3:-1] + bytes((29,))
        self.lines = [b'[AUDIOCTRL] CONNECTION id=0 state=1',
                      b'[AUDIOCTRL] PCM_CONFIG_SERVE request=' + src.hex().encode(),
                      b'[AUDIOCTRL] PEER_SOURCE_VERIFIED conn=0 instance=29',
                      b'[AUDIOCTRL] PCM_CONFIG_SERVE handle=17 irq=0 error=0 ap1=7 ap2=7 response=01010200 request=' + sink.hex().encode(),
                      b'[AUDIOCTRL] CONNECTION id=0 state=2']

    def verdict(self, media=29, response='01010200'):
        return compare_sink_reply(b'\n'.join(self.lines), dict(local_conn=0),
                                  dict(method=17, ap=2, response=response), media)

    def test_both_endpoints_and_order(self):
        self.assertEqual(self.verdict(), 'duplex_configuration_confirmed')
        self.lines[2], self.lines[3] = self.lines[3], self.lines[2]
        self.assertEqual(self.verdict(), 'missing_or_reordered_control_transactions')

    def test_mismatched_media_response_or_server_state(self):
        self.assertEqual(self.verdict(media=1), 'sink_wire_or_source_identity_mismatch')
        self.assertEqual(self.verdict(response='0101020c'), 'endpoints_disagree_on_sink_response')
        self.lines[3] = self.lines[3].replace(b'ap2=7', b'ap2=0')
        self.assertEqual(self.verdict(), 'sink_state_unverified')

    def test_media_requires_the_deferred_ap2_reply_on_the_live_parent(self):
        row = b'[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=0 error=0 value=01010200 irq=0'
        def check(lines):
            return compare_sink_reply(b'\n'.join(lines), dict(local_conn=0),
                                      dict(method=17, ap=2, response='01010200'), 29,
                                      open_trial=True, query_media=True)
        self.assertEqual(check(self.lines), 'deferred_ap2_response_unverified')
        self.lines.insert(-1, row)
        self.assertEqual(check(self.lines), 'duplex_configuration_confirmed')
        for bad in (row.replace(b'epoch=0',b'epoch=3'), row.replace(b'01010200',b'03010200'),
                    row.replace(b'error=0',b'error=12'), row+b'\n'+row):
            self.lines[-2]=bad
            self.assertEqual(check(self.lines), 'deferred_ap2_response_unverified')

    def test_retire_is_bound_to_its_generation(self):
        log = (b'[AUDIOCTRL] TM_RETIRED generation=2 queued=4 delivered=4 discarded=0 cancelled=0 rejected=0 irq=0\n'
               b'[AUDIOCTRL] HCI_QUEUE_RETIRED generation=2 queued=4 executed=4 discarded=0 cancelled=0 rejected=0 '
               b'pending=0 invalid=0 context_errors=0 irq=0\n')
        link = dict(client_unregistered=True, disconnect_reason=16)
        self.assertTrue(retire_control(log, dict(generation=2), link)['confirmed'])
        self.assertFalse(retire_control(log, dict(generation=3), link)['confirmed'])
        self.assertFalse(retire_control(log.replace(b'pending=0', b'pending=1'), dict(generation=2), link)['confirmed'])
