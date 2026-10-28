#!/usr/bin/env python3
"""Offline counterexamples: success flags alone cannot establish a control pass."""
import json
from pathlib import Path
import tempfile
import unittest
from analyze_control import analyze, iob_reject_payload, native_sed_map, parent_context_checks

class ControlEvidence(unittest.TestCase):
    def test_parent_context_evidence(self):
        self.assertEqual(native_sed_map(bytes.fromhex('feffffffffffffffff3f')),bytes.fromhex('ffffffffffffffffff0f'))
        # Dropped bits0/22/78/79 must not leak into the native map.
        for bit in (0,22,78,79):
            self.assertEqual(native_sed_map((1<<bit).to_bytes(10,'little')),bytes(10))
        self.assertEqual(int.from_bytes(native_sed_map((1<<23).to_bytes(10,'little')),'little'),1<<21)
        for node,role in ((1,0),(2,1)):
            refs=[{'sequence':n,'interval':80} for n in (5,105)]
            log=b''
            for sample,seq in ((1,5),(2,105)):
                log+=(f'[AUDIOCTRL] PARENT sample={sample} acb=3 generation=1 role={role} seq={seq} interval=80 '
                    f'duration88=4 duration92=8 timeout_native=500 addr_type=0 peer=0263000000{3-node:02x} '
                    'wire_map=feffffffffffffffff3f sed_map=ffffffffffffffffff0f revalidated=1 prior_result=0 irq=0\n').encode()
            log+=b'[AUDIOCTRL] PARENT_RETIRED result=-3\n'
            check=lambda data: all(parent_context_checks(data,node,role,3,refs)[0].values())
            self.assertTrue(check(log))
            for old,new in ((b'PARENT sample=1',b'MISSING sample=1'),(b'acb=3',b'acb=2'),
                (b'generation=1',b'generation=2'),(b'seq=105',b'seq=106'),(b'interval=80',b'interval=40'),
                (b'duration88=4',b'duration88=0'),(b'duration92=8',b'duration92=81'),
                (b'timeout_native=500',b'timeout_native=0'),(b'addr_type=0',b'addr_type=1'),
                (b'peer=0263',b'peer=0264'),(b'sed_map=ff',b'sed_map=fe'),
                (b'revalidated=1',b'revalidated=0'),(b'irq=0',b'irq=1'),(b'result=-3',b'result=0')):
                self.assertFalse(check(log.replace(old,new)),(node,old,new))
            self.assertFalse(check(log.replace(b'timeout_native=500',b'timeout_native=501',1)))
            # A real update invalidates the OLD plan, while the fresh snapshot
            # remains usable. Merely ignoring STALE must not turn this green.
            updated=log.replace(b'timeout_native=500',b'timeout_native=501',1)
            lines=updated.splitlines(keepends=True)
            lines[1]=lines[1].replace(b'prior_result=0',b'prior_result=-7')
            self.assertTrue(check(b''.join(lines)))
            maps=log.splitlines(keepends=True)
            maps[1]=maps[1].replace(b'wire_map=feffffffffffffffff3f',b'wire_map=0effbf3ff0ffffffff3f').replace(
                b'sed_map=ffffffffffffffffff0f',b'sed_map=87ffff0ffcffffffff0f')
            self.assertFalse(check(b''.join(maps)))
            maps[1]=maps[1].replace(b'prior_result=0',b'prior_result=-7')
            self.assertTrue(check(b''.join(maps)))
            self.assertFalse(check(log.replace(b'prior_result=0',b'prior_result=-7')))
            self.assertFalse(check(log+log.splitlines(keepends=True)[0]))
            self.assertFalse(check(log+b'[AUDIOCTRL] PARENT_RETIRED result=-3\n'))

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
            # Native BCH output requires an independent digest, one record,
            # explicit zero mismatches and task context. Old runs stay scoped.
            for sn,board in boards.items():
                board['syncword_audit']=True
                logs[sn]+=b'[AUDIOCTRL] SYNCWORD vectors=512 hash=7aa2d5c7 rejected_fsk=43 mismatch=0 irq=0 scope=local-ABI\n'
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in ((b'vectors=512',b'vectors=511'),(b'hash=7aa2d5c7',b'hash=7aa2d5c6'),
                            (b'rejected_fsk=43',b'rejected_fsk=0'),(b'mismatch=0',b'mismatch=1'),
                            (b'irq=0 scope=local-ABI',b'irq=1 scope=local-ABI'),
                            (b'SYNCWORD ',b'MISSING ')):
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))
            (out/'23121301.uart.bin').write_bytes(b'[AUDIOCTRL] FAIL synthetic\n'+logs['23121301'])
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

            for sn,board in boards.items():
                board['iob_reject_audit']=True
                role=board['node']-1
                logs[sn]=logs[sn].replace(b'submitted=0 received=0',b'submitted=1 received=1')
                payload=iob_reject_payload(12345).hex()
                direction='tx' if role==0 else 'rx'
                logs[sn]+=(f'[AUDIOCTRL] IOB_WIRE direction={direction} opcode=34 payload={payload}\n'
                    f'[AUDIOCTRL] LLCP_EVENT generation=1 event=1 opcode={34 if role==0 else 3} result=0 irq=0\n'
                    f'[AUDIOCTRL] LLCP_EVENT generation=1 event={2 if role==0 else 0} opcode=34 result=0 irq=0\n'
                    f'[AUDIOCTRL] IOB_REJECT_END role={role} tx_acked=1 peer_rejected={1 if role==0 else 0} native_start=0 irq=0\n').encode()
                logs[sn]+=(b'[AUDIOCTRL] IOB_REJECT_RECEIVED request=34 reason=14 irq=0\n' if role==0 else
                           b'[AUDIOCTRL] IOB_REJECT_SUBMIT request=34 reason=14 native_start=0\n')
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in ((b'reason=14',b'reason=0'),(b'event=1 opcode=34',b'event=1 opcode=3'),
                            (b'peer_rejected=1',b'peer_rejected=0'),(b'direction=tx',b'direction=rx'),
                            (b'IOB_WIRE ',b'MISSING '),(b'event=2 opcode=34',b'event=2 opcode=35'),
                            (b'payload=0101',b'payload=0201'),(b'native_start=0',b'native_start=1')):
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))
            # Another structurally valid instant is still NOT the sent peer payload.
            (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(
                iob_reject_payload(12345).hex().encode(),iob_reject_payload(12346).hex().encode()))
            self.assertFalse(analyze(out)['pass'])

    def test_radio_reference_evidence(self):
        # Reuse the ordinary-control fixture's minimal required events, with
        # independently calculated125us projection and two changing references.
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory);boards={};logs={}
            for node,sn in enumerate(('23121301','23121305'),1):
                role=node-1;boards[sn]={'node':node,'llcp_binding_audit':True,'radio_reference_audit':True}
                prefix=(f'[AUDIOCTRL] BOOT ws63-audio-control-node-{node}\n'
                    '[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\n'
                    '[AUDIOCTRL] INFO client=0 conn=0 status=0x0 mtu=251\n'
                    '[AUDIOCTRL] DISCOVERY client=0 conn=0 status=0x0\n'
                    '[AUDIOCTRL] BOUND lcid=0 generation=1 host_tid=15\n'
                    '[AUDIOCTRL] METHOD_SUBMIT lcid=0 handle=65535 accepted=1\n'
                    '[AUDIOCTRL] METHOD_COMPLETE generation=1 handle=65535 result=-11 peer_error=4 len=0 expected_rejection=1 irq=0\n'
                    '[AUDIOCTRL] END expected_rejection=1 bound=1 native_disconnect=1 detach_failed=0 rx=2 tx=2 scope=control-only\n'
                    f'[AUDIOCTRL] LLCP_BOUND acb=0 role={role} generation=1 host_tid=15\n'
                    '[AUDIOCTRL] LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0\n'
                    '[AUDIOCTRL] LLCP_END close=0 destroyed=1 queued=0 submitted=0 received=0\n')
                for sample,seq,event,remote in ((1,5,65530,1073740000),(2,105,94,6176)):
                    local=remote if role==0 else (remote+2000)%(2**30)
                    fine=0 if role==0 else 120
                    target=(local*125+fine+100000+37)%((2**30)*125)
                    prefix+=(f'[AUDIOCTRL] CLOCK_REFERENCE sample={sample} generation=1 role={role} seq={seq} event={event} '
                        f'remote={remote} local={local} fine={fine} interval=80 age_us=100 instant={(remote+800)%(2**30)} '
                        f'delay_us=37 projected={target//125} projected_fine={target%125} quality=uncalibrated irq=0\n')
                prefix+='[AUDIOCTRL] CLOCK_RETIRED result=-3\n';logs[sn]=prefix.encode()
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in ((b'seq=105',b'seq=5'),(b'age_us=100',b'age_us=100001'),
                            (b'projected_fine=32',b'projected_fine=31'),(b'quality=uncalibrated',b'quality=calibrated'),
                            (b'CLOCK_RETIRED result=-3',b'CLOCK_RETIRED result=0'),
                            (b'event=94',b'event=65530'),(b'interval=80',b'interval=160'),
                            (b'fine=120',b'fine=125'),(b'sample=2',b'sample=1')):
                self.assertIn(old,logs['23121305'])
                (out/'23121305.uart.bin').write_bytes(logs['23121305'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))

if __name__=='__main__': unittest.main()
