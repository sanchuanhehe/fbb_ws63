import unittest
from secure_pcm_evidence import wrong_key_observation


def trace(role,target):
    return (f'[AUDIOPCM] PCM_KEY_FAULT_SCOPE target_role={target} installs={int(role==target)} child_only=1 experiment=1 irq=0\n'
            '[AUDIOCTRL] PARENT_AUTH_CONFIRMED auth=1 encrypted=1 protection=3840\n'
            '[AUDIOPCM] END node=1 submitted=30 received=0 bad=0 duplicate=0 consumed=0 zero=27 irq=0\n'
            '[AUDIOPCM] TX_LEDGER valid=1 submitted=30 programmed=30 returned=30 cancelled=0 expired=0 collected=30 free=2 queued=0 inflight=0 done=0 irq=0\n'
            '[AUDIOPCM] RX_NATIVE descriptors=40 errors=30 queued=0 delivered=0 released=0 used=0 overflow=0 invalid=0 stale=0 error_or=16\n'
            '[AUDIOCTRL] SERVICE_CHANNEL_RETIRED native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 rx_used=0 txpd=0 buffers=0 term_failed=0 term_ack=1 term_rx=0 irq=0\n'
            '[AUDIOCTRL] PARENT_MATERIAL_RETIRED cleared=1 fault=0 irq=0\n').encode()


class WrongKeyEvidence(unittest.TestCase):
    def test_both_roles_and_targets_are_narrow_observations(self):
        for role in (0,1):
            for target in (0,1):
                r=wrong_key_observation(trace(role,target),role,target)
                self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
                self.assertEqual(r['records']['end']['zero'],27)

    def test_no_delivery_alone_never_proves_rejection(self):
        raw=trace(0,0)
        for old,new in ((b'programmed=30',b'programmed=0'),(b'errors=30',b'errors=0'),
                        (b'installs=1',b'installs=0'),(b'error_or=16',b'error_or=0'),
                        (b'auth=1',b'auth=0'),(b'received=0',b'received=1'),
                        (b'bad=0',b'bad=1'),(b'delivered=0',b'delivered=1'),
                        (b'collected=30',b'collected=29'),(b'cleared=1',b'cleared=0'),
                        (b'overflow=0',b'overflow=1'),(b'returned=30',b'returned=29'),
                        (b'buffers=0',b'buffers=1'),(b'child_only=1',b'child_only=0')):
            with self.subTest(old=old):self.assertFalse(wrong_key_observation(raw.replace(old,new),0,0)['observation_pass'])

    def test_missing_duplicate_malformed_or_wrong_role(self):
        raw=trace(0,0)
        for line in raw.splitlines(keepends=True):
            for bad in (raw.replace(line,b''),raw+line):
                self.assertFalse(wrong_key_observation(bad,0,0)['observation_pass'])
        for bad in (b'',raw.replace(b'errors=30',b'errors=bad'),raw.replace(b'installs=1',b'installs=1 installs=1')):
            self.assertFalse(wrong_key_observation(bad,0,0)['observation_pass'])
        self.assertFalse(wrong_key_observation(raw,1,0)['observation_pass'])
        for role in (True,2,None):
            with self.assertRaises(ValueError):wrong_key_observation(raw,role,0)


if __name__=='__main__':unittest.main()
