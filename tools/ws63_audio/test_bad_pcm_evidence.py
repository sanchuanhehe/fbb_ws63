import unittest
import zlib
from pcm_session_evidence import bad_pcm_observation


class BadPcmEvidence(unittest.TestCase):
    def record(self, node):
        first=0x8002 if node==1 else 0x1001
        body=b'\x48\x00'+b''.join((first+i).to_bytes(2,'little') for i in range(159))
        return (f'[AUDIOPCM] BAD_PCM lane=0 reason=4 generation=1 id=2 seq=14 status=0 length=320 sampled=320 crc={zlib.crc32(body):08x} capture_us=100 first={body[:16].hex()} last={body[-16:].hex()} irq=0\n').encode()

    def test_both_ramp_directions_only_a_hypothesis(self):
        for node in (1,2):
            result=bad_pcm_observation(self.record(node),node)
            self.assertEqual(result['parsed_records'],1)
            self.assertTrue(result['records'][0]['two_byte_prefix_ramp_match'])
            self.assertFalse(result['full_acceptance'])
            self.assertFalse(bad_pcm_observation(self.record(node),3-node)['records'][0]['two_byte_prefix_ramp_match'])

    def test_reject_unsupported_or_corrupted_evidence(self):
        raw=self.record(1)
        for old,new in ((b'generation=1',b'generation=2'),(b'id=2',b'id=1'),(b'length=320',b'length=640'),
                        (b'sampled=320',b'sampled=0'),(b'reason=4',b'reason=2'),(b'first=4800',b'first=4900'),
                        (b'status=0',b'status=1'),(b'lane=0',b'lane=1'),
                        (b'crc=0fb6b710',b'crc=0fb6b711')):
            self.assertFalse(bad_pcm_observation(raw.replace(old,new),1)['records'][0]['two_byte_prefix_ramp_match'])
        result=bad_pcm_observation(raw[:-12],1)
        self.assertEqual(result['parsed_records'],0)
        self.assertEqual(result['raw_record_markers'],1)
        self.assertEqual(bad_pcm_observation(b'',1)['records'],[])
        self.assertEqual(bad_pcm_observation(raw.replace(b'first=4800',b'first=480'),1)['records'],[])
        with self.assertRaises(ValueError):bad_pcm_observation(raw,0)


if __name__=='__main__':unittest.main()
