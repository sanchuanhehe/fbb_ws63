import struct
import unittest
import zlib
from pcm_recovery_evidence import observe


def trace():
    lines=['[AUDIOPCM] BOOT restart=1',
      '[AUDIOPCM] FAULT_POOLS tx_used=0 rx_used=0 native_rx=0 txpd=0 buffers=0 queued=0 inflight=0 completed=0 credits=2',
      '[AUDIOPCM] REARM_RETIRED session=1 parent=1 core_generation=2 irq=0',
      '[AUDIOCTRL] RECOVERY_BEGIN generation=2 irq=0',
      '[AUDIOPCM] RESUME session=2 parent=2 core_generation=2 irq=0',
      '[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 generation=2 irq=0',
      '[AUDIOCTRL] RECOVERY_PCM generation=2 elapsed_ms=5366 irq=0',
      '[AUDIOPCM] SESSION id=2 parent=2 pattern_base=2']
    for frame in range(4):
        pcm=struct.pack('<160H',*((0x8002+frame*160+i)&65535 for i in range(160)))
        lines.append(f'[AUDIOPCM] SAMPLE seq={frame} frame={frame} bytes=320 crc={zlib.crc32(pcm):08x} quality=0 capture_us={1000+frame} generation=2 irq=0')
    lines+=['[AUDIOPCM] END node=1 fault=0 received=195 consumed=182 bad=0 duplicate=0 zero=1 tx_error=200 submitted=200 irq=0',
            '[AUDIOPCM] STATS tx_used=0 rx_used=0 credits=2',
            '[AUDIOCTRL] END scope=control-only']
    return ('\n'.join(lines)+'\n').encode()


class Recovery(unittest.TestCase):
    def test_callback_is_not_full_acceptance(self):
        result=observe(trace(),1)
        self.assertTrue(result['formal_rx_resumed'],result)
        self.assertFalse(result['zero_fill_free'])
        self.assertFalse(result['local_fault_to_rx_within_5s'])
        self.assertFalse(result['full_acceptance'])
        self.assertIn('unverified',result['peer_ready_to_rx_5s'])

    def test_missing_stale_corrupt_or_unretired_cannot_pass(self):
        raw=trace()
        for bad in (b'',b'[AUDIOCTRL] RECOVERY_PCM generation=2 elapsed_ms=1 irq=0\n',
                    raw.replace(b'parent=2',b'parent=1'),
                    raw.replace(b'bytes=320',b'bytes=319'),raw.replace(b'pattern_base=2',b'pattern_base=1'),
                    raw.replace(b'bad=0',b'bad=1'),raw.replace(b'txpd=0',b'txpd=1'),
                    raw.replace(b'credits=2',b'credits=0'),raw.replace(b'irq=0',b'irq=1')):
            self.assertFalse(observe(bad,1)['formal_rx_resumed'],bad)
        self.assertFalse(observe(raw+raw.split(b'\n',1)[1],1)['formal_rx_resumed'])
        self.assertFalse(observe(raw,2)['formal_rx_resumed'])
        self.assertFalse(observe(raw+b'[AUDIOPCM] BOOT restart=1\n',1)['formal_rx_resumed'])
