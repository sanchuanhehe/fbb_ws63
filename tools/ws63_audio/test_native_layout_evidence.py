import unittest
from pcm_session_evidence import native_layout_observation


def fixture(node,truncate_rx=False,aligned_rx=False):
    out=b'[AUDIOPCM] PCM_LAYOUT_SCOPE version=1 capacity=2 per_boot=1 tx=1 rx=1 irq=0\n'
    for kind in (0,1):
        origin=node if kind==0 else 3-node
        base=0x1001 if origin==1 else 0x8002
        pcm=b''.join((base+i).to_bytes(2,'little') for i in range(160))
        raw=(pcm+b'\xa5'*8) if kind==0 else (b'\x48\x00'+pcm+b'\xa5'*6)
        if kind==1 and aligned_rx:raw=pcm+b'\x00'*8
        if kind==1 and truncate_rx:raw=b'\x48\x00'+pcm[:318]+b'\x00'*8
        out+=(f'[AUDIOPCM] PCM_LAYOUT kind={kind} generation=1 ticket=1 epoch=1 handle=3 index=0 offset=512 pd_offset=512 raw=324 length=320 extent=328 status=32768 control=0 event=14 counter=14 irq=0\n').encode()
        for pos in range(0,len(raw),32):
            out+=(f'[AUDIOPCM] PCM_LAYOUT_DATA kind={kind} offset={pos} hex={raw[pos:pos+32].hex()} irq=0\n').encode()
    return out


class NativeLayoutEvidence(unittest.TestCase):
    def test_both_nodes_full_raw_tail_and_offset_hypotheses(self):
        for node in (1,2):
            r=native_layout_observation(fixture(node),node)
            self.assertTrue(r['complete']);self.assertFalse(r['full_acceptance'])
            self.assertEqual([h['ramp_match'] for h in r['records'][0]['offset_hypotheses']],[True,False])
            self.assertEqual([h['ramp_match'] for h in r['records'][1]['offset_hypotheses']],[False,True])
            self.assertFalse(any(h['ramp_match'] for row in native_layout_observation(fixture(node),3-node)['records'] for h in row['offset_hypotheses']))

    def test_aligned_hardware_shape_is_complete_but_not_full_acceptance(self):
        for node,crc in ((1,'c5e02d30'),(2,'b9a27f3a')):
            r=native_layout_observation(fixture(node,aligned_rx=True),node)
            self.assertTrue(r['complete']);self.assertFalse(r['full_acceptance'])
            h=r['records'][1]['offset_hypotheses']
            self.assertEqual(h[0]['crc'],crc)
            self.assertEqual([x['ramp_match'] for x in h],[True,False])

    def test_hardware_counterexample_missing_last_sample_is_not_skip2_recovery(self):
        for node,crc0,crc2 in ((1,'0fb6b710','9f4423b8'),(2,'d69e4a16','0a12d3b7')):
            r=native_layout_observation(fixture(node,truncate_rx=True),node)
            self.assertTrue(r['complete']);self.assertFalse(r['full_acceptance'])
            h=r['records'][1]['offset_hypotheses']
            self.assertEqual([x['crc'] for x in h],[crc0,crc2])
            self.assertEqual([x['ramp_match'] for x in h],[False,False])

    def test_missing_duplicate_truncated_or_malformed_capture(self):
        raw=fixture(1);line=raw.splitlines(keepends=True)[2]
        for broken in (b'',raw+raw,raw+line,raw.replace(line,b''),raw[:-12],
                       raw.replace(b'offset=32 hex=',b'offset=31 hex=',1),
                       raw.replace(b'length=320',b'length=641',1),
                       raw.replace(b'extent=328',b'extent=329',1),
                       raw.replace(b'hex=0110',b'hex=011',1),
                       raw.replace(b'irq=0',b'irq=1',1),
                       raw.replace(b'tx=1 rx=1',b'tx=1 rx=0',1)):
            with self.subTest(broken=broken[:60]):self.assertFalse(native_layout_observation(broken,1)['complete'])

    def test_unsupported_generation_is_not_guessed(self):
        r=native_layout_observation(fixture(1).replace(b'generation=1',b'generation=2'),1)
        self.assertTrue(r['complete']);self.assertTrue(all(not row['offset_hypotheses'] for row in r['records']))
        for node in (0,3,True):
            with self.assertRaises(ValueError):native_layout_observation(b'',node)


if __name__=='__main__':unittest.main()
