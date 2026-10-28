#!/usr/bin/env python3
"""Offline counterexamples: success flags alone cannot establish a control pass."""
import json
from pathlib import Path
import tempfile
import unittest
from analyze_control import analyze

class ControlEvidence(unittest.TestCase):
    def test_strict_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            boards={'23121301':{'node':1},'23121305':{'node':2}}
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            logs={}
            for sn,board in boards.items():
                logs[sn]=(f'[AUDIOCTRL] BOOT ws63-audio-control-node-{board["node"]}\n'
                    '[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\n'
                    '[AUDIOCTRL] INFO client=0 conn=0 status=0x0 mtu=251\n'
                    '[AUDIOCTRL] DISCOVERY client=0 conn=0 status=0x8000610b\n'
                    '[AUDIOCTRL] BOUND lcid=2048 generation=1 host_tid=15\n'
                    '[AUDIOCTRL] METHOD_SUBMIT lcid=2048 handle=65535 accepted=1\n'
                    '[AUDIOCTRL] METHOD_COMPLETE generation=1 handle=65535 result=-11 peer_error=4 len=0 expected_rejection=1 irq=0\n'
                    '[AUDIOCTRL] END expected_rejection=1 bound=1 native_disconnect=1 detach_failed=0 rx=2 tx=2 scope=control-only\n').encode()
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            self.assertTrue(analyze(out)['pass'])
            for old,new in [(b'peer_error=4',b'peer_error=1'),(b'result=-11',b'result=0'),
                            (b'irq=0',b'irq=1'),(b'detach_failed=0',b'detach_failed=1'),
                            (b'rx=2',b'rx=0'),(b'status=0x8000610b',b'status=0x80006101')]:
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))
            (out/'23121301.uart.bin').write_bytes(logs['23121301']*2)
            self.assertFalse(analyze(out)['pass'])
            (out/'23121301.uart.bin').write_bytes(b'[AUDIOCTRL] FAIL synthetic\n'+logs['23121301'])
            self.assertFalse(analyze(out)['pass'])
            # Pre-reset data must be explicitly identified, not hidden by finding the last boot.
            m={'expected_boards':boards,'reset_offsets':{'23121301':len(b'[AUDIOCTRL] FAIL synthetic\n')}}
            (out/'campaign.json').write_text(json.dumps(m))
            self.assertTrue(analyze(out)['pass'])
            for sn,board in boards.items():
                board['llcp_binding_audit']=True
                logs[sn]+=(f'[AUDIOCTRL] LLCP_BOUND acb=3 role={board["node"]-1} generation=1 host_tid=15\n'
                    '[AUDIOCTRL] LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0\n'
                    '[AUDIOCTRL] LLCP_END close=0 destroyed=1 queued=0 submitted=0 received=0\n').encode()
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in [(b'role=0',b'role=1'),(b'destroyed=1',b'destroyed=0'),
                            (b'queued=0',b'queued=1'),(b'submitted=0',b'submitted=1'),
                            (b'event=3',b'event=0'),(b'result=-3',b'result=0'),
                            (b'LLCP_BOUND ',b'MISSING '),(b'host_tid=15',b'host_tid=16')]:
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))

if __name__=='__main__': unittest.main()
