"""Synthetic observer counterexamples, no device access or RF verdict."""
import unittest
from verify_fragment_probe import check_trace


def trace():
    return (b'[AUDIOPCM] BOOT test\n[AUDIOCTRL] BOOT test\n'
            b'[AUDIOPCM] EVENT type=0 op=5 result=0 state=0 sync=0 generation=4 irq=0\n'
            b'[AUDIOCTRL] HCI_FRAGMENT_PROBE acb=0 retained=1 payload_bytes=4 fragment_flag=1 tid=15 scope=native-only irq=0\n'
            b'[AUDIOCTRL] HCI_QUEUE_RETIRED consumer=15 pending=0 invalid=0 context_errors=0 rejected=0\n'
            b'[AUDIOCTRL] HCI_FRAGMENT_RETIRED removes=1 nonempty=1 cleared=1 faults=0 tid=15 scope=single-link-removal irq=0\n'
            b'[AUDIOCTRL] HCI_FRAGMENT_PROBE_RESULT attempted=1 retained=1 payload_free=1 node_free=1 during_remove=2 pass=1 scope=native-only irq=0\n')


class ProbeEvidence(unittest.TestCase):
    def test_exact_retention_and_release_only(self):
        result=check_trace(trace());self.assertTrue(result['pass'])
        self.assertNotIn('pcm_tx_success',result['checks'])

    def test_missing_corrupt_duplicate_and_unrelated_free(self):
        data=trace()
        for old,new in ((b'nonempty=1',b'nonempty=0'),(b'cleared=1',b'cleared=0'),
                        (b'payload_free=1',b'payload_free=2'),(b'node_free=1',b'node_free=0'),
                        (b'during_remove=2',b'during_remove=0'),(b'consumer=15',b'consumer=9'),
                        (b'pending=0',b'pending=1'),(b'fragment_flag=1',b'fragment_flag=0'),
                        (b'op=5 result=0',b'op=5 result=-3'),(b'irq=0',b'irq=1')):
            self.assertFalse(check_trace(data.replace(old,new))['pass'],old)
        lines=data.splitlines(keepends=True)
        for i in range(2,len(lines)):
            self.assertFalse(check_trace(b''.join(lines[:i]+lines[i+1:]))['pass'],i)
        self.assertFalse(check_trace(data+lines[-1])['pass'])
        self.assertFalse(check_trace(data+b'[AUDIOPCM] SAMPLE seq=99\n')['pass'])
        self.assertFalse(check_trace(data+b'[AUDIOPCM] BOOT new\n[AUDIOCTRL] BOOT new\n')['pass'])


if __name__=='__main__':unittest.main()
