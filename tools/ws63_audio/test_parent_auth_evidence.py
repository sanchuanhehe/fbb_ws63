import unittest
from parent_auth_evidence import linked_auth, observe_parent_auth

POLICY = b'[AUDIOCTRL] SECURITY_POLICY parent_auth_after_pcm=1 scope=parent-only-not-encrypted-PCM irq=0\r\n'
CLOSE = b'[AUDIOCTRL] PCM_CONFIG_CLOSE generation=9 active=0 ap1=0 ap2=0 irq=0\r\n'
REQUEST = b'[AUDIOCTRL] PARENT_AUTH_REQUEST generation=9 conn=7 acb=3 initiator=1 accepted=1 irq=0\r\n'
DONE = b'[AUDIOCTRL] PARENT_AUTH_CONFIRMED generation=9 conn=7 acb=3 auth=1 encrypted=1 protection=768 auth_seen=1 pair_seen=1 api=0 auth_status=0 pair_status=0 elapsed_us=1000 scope=parent-only irq=0\r\n'
RETIRED = b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=9 fault=0 notification_error=0 scope=adapter-not-full-SM irq=0\r\n'
END = b'[AUDIOCTRL] END bound=1 native_disconnect=1 detach_failed=0 rx=10 tx=10 scope=pcm-control\r\n'
GOOD = POLICY+CLOSE+REQUEST+DONE+RETIRED+END


class AuthEvidence(unittest.TestCase):
    def test_parent_only(self):
        r = observe_parent_auth(GOOD, 1)
        self.assertTrue(r['pass']); self.assertFalse(r['full_acceptance'])
        self.assertTrue(observe_parent_auth(GOOD.replace(b'initiator=1', b'initiator=0'), 2)['pass'])
        self.assertFalse(observe_parent_auth(GOOD, 2)['pass'])

    def test_all_material_fields_and_missing_rows(self):
        changes = ((b'auth=1', b'auth=0'), (b'encrypted=1', b'encrypted=0'),
                   (b'protection=768', b'protection=256'), (b'pair_seen=1', b'pair_seen=0'),
                   (b'auth_seen=1', b'auth_seen=0'), (b'api=0', b'api=5'),
                   (b'auth_status=0', b'auth_status=5'), (b'pair_status=0', b'pair_status=5'),
                   (b'elapsed_us=1000', b'elapsed_us=10000000'), (b'fault=0', b'fault=-1'),
                   (b'notification_error=0', b'notification_error=1'), (b'active=0', b'active=1'),
                   (b'accepted=1', b'accepted=0'), (b'irq=0', b'irq=1'))
        for old, new in changes:
            with self.subTest(field=old):
                self.assertFalse(observe_parent_auth(GOOD.replace(old, new), 1)['pass'])
        for row in (POLICY, CLOSE, REQUEST, DONE, RETIRED, END):
            self.assertFalse(observe_parent_auth(GOOD.replace(row, b''), 1)['pass'])
        for row in (REQUEST, DONE, RETIRED):
            self.assertFalse(observe_parent_auth(GOOD+row, 1)['pass'])

    def test_identity_order_and_late_failure(self):
        for row in (REQUEST, DONE, RETIRED, CLOSE):
            self.assertFalse(observe_parent_auth(GOOD.replace(row, row.replace(b'generation=9', b'generation=10')), 1)['pass'])
        self.assertFalse(observe_parent_auth(GOOD.replace(DONE, DONE.replace(b'acb=3', b'acb=7')), 1)['pass'])
        self.assertFalse(observe_parent_auth(POLICY+REQUEST+CLOSE+DONE+RETIRED+END, 1)['pass'])
        self.assertFalse(observe_parent_auth(GOOD+b'[AUDIOCTRL] FAIL where=parent_auth_retire code=1 stage=10\n', 1)['pass'])

    def test_no_partial_or_wrong_context_match(self):
        for old, new in ((b'scope=parent-only irq=0', b'scope=ISO irq=0'),
                         (b'scope=parent-only irq=0', b'scope=parent-only irq=1'),
                         (b'scope=adapter-not-full-SM irq=0', b'scope=adapter-not-full-SM irq=1'),
                         (b'elapsed_us=1000 ', b'elapsed_us=1000junk ')):
            self.assertFalse(observe_parent_auth(GOOD.replace(old, new), 1)['pass'])

    def test_missing_link_edges_rejected(self):
        with self.assertRaises(RuntimeError): linked_auth('00001000 <ws63_parent_auth_begin>:\n ret\n')


if __name__ == '__main__': unittest.main()
