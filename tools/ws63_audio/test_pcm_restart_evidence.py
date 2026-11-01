"""Synthetic counterexamples, never a hardware acceptance claim."""
import struct
import unittest
import zlib
from pcm_restart_evidence import restart_observation


def trace(node):
    lines=['[AUDIOPCM] BOOT duration_us=1000000 restart=1','SERVICE_CHANNEL_BIND generation=1']
    def event(op,state,g):lines.append(f'[AUDIOPCM] EVENT type=0 op={op} result=0 state={state} sync=0 generation={g} irq=0')
    event(0,1,1);event(1,2,1);lines.append('SERVICE_CHANNEL_READY generation=1');event(2,3,1)
    for c in range(2):
        lines.extend(['SERVICE_REMOTE_CALL opcode=3 handle=33 value=030102 irq=0','SERVICE_MEDIA_REQUEST handle=17 epoch=3 error=0 value=030102 irq=0','SERVICE_REMOTE_REPLY opcode=3 handle=33 value=03010200 irq=0','SERVICE_MEDIA_REPLY epoch=3 error=0 value=03010200 irq=0'])
        event(3,4,c+1)
        lines.append('SERVICE_REMOTE_REPLY opcode=4 handle=33 value=040201000200 irq=0' if node==1 else 'SERVICE_MEDIA_REPLY epoch=4 error=0 value=040201000200 irq=0')
        event(4,3,c+2)
    lines.append('SERVICE_CHANNEL_RETIRED generation=1');event(5,0,4)
    for c in range(2):
        start=1000000+c*2000000;end=start+1050000;count=(c+1)*100;consumed=(c+1)*94
        lines.append(f'[AUDIOPCM] CYCLE index={c} generation={c+1} origin_us={start} end_us={end} submitted={count} received={count} consumed={consumed} tx_error={count} bad=0 duplicate=0 zero=0 skipped=0 rejected=0 accepted={count} delivered={count} cancel_before=0 cancel_after={(c+1)*6} tx_used=0 rx_used=0 credits=2 samples=4 irq=0')
        for i in range(4):
            base=(0x8002 if node==1 else 0x1001)+c*4
            pcm=struct.pack('<160H',*((base+i*160+j)&65535 for j in range(160)))
            lines.append(f'[AUDIOPCM] CYCLE_SAMPLE cycle={c} generation={c+1} seq={c*1000+i} frame={i} crc={zlib.crc32(pcm):08x} capture_us={start+10000*i} irq=0')
    lines.append('[AUDIOPCM] END node='+str(node))
    return ('\n'.join(lines)+'\n').encode()


class RestartEvidence(unittest.TestCase):
    def test_two_generations_with_unconfirmed_tx(self):
        for node in (1,2):
            r=restart_observation(trace(node),node);self.assertTrue(r['pass'],r)
            self.assertEqual(r['cycles'][1]['delta']['received'],100)
            self.assertEqual(r['cycles'][1]['delta']['tx_error'],100) # not air success
    def test_stale_content_resources_missing_and_bad_order(self):
        data=trace(1)
        for old,new in ((b'restart=1',b'restart=0'),(b'generation=2',b'generation=1'),
            (b'credits=2',b'credits=1'),(b'tx_used=0',b'tx_used=1'),(b'cancel_after=12',b'cancel_after=11'),
            (b'bad=0',b'bad=1'),(b'origin_us=3000000',b'origin_us=2000000'),
            (b'capture_us=3000000',b'capture_us=2999999'),(b'irq=0',b'irq=1')):
            self.assertFalse(restart_observation(data.replace(old,new),1)['pass'],(old,new))
        samples=[l for l in data.splitlines(True) if b'CYCLE_SAMPLE ' in l]
        crc=samples[0].split(b' crc=')[1].split()[0]
        old=samples[4].split(b' crc=')[1].split()[0]
        self.assertFalse(restart_observation(data.replace(samples[4],samples[4].replace(old,crc)),1)['pass'])
        for line in samples:
            self.assertFalse(restart_observation(data.replace(line,b''),1)['pass'])
            self.assertFalse(restart_observation(data+line,1)['pass'])
        self.assertFalse(restart_observation(data+b'[AUDIOCTRL] FAIL test\n',1)['pass'])
        reply=b'SERVICE_REMOTE_REPLY opcode=3 handle=33 value=03010200 irq=0\n'
        moved=data.replace(reply,b'',1);moved=reply+moved
        self.assertFalse(restart_observation(moved,1)['pass'])
