"""Synthetic multi-channel evidence and counterexamples; not a radio run."""
import struct
import unittest
import zlib
from pcm_profile import expected_wire
from pcm_reconfigure_evidence import reconfiguration_observation,reconfiguration_pair_observation
import test_pcm_session_evidence as pcm_cases


def trace(node,switching=False):
    periods=[10000,20000,10000] if switching else [10000,10000]
    count=len(periods)
    lines=[f'[AUDIOPCM] RECONFIGURE_CONTRACT cycles={count} parent=1 period_us=10000 pcm_reconfigure=1 irq=0']
    if switching:lines.append('[AUDIOPCM] PERIOD_SWITCH_CONTRACT periods_us=10000,20000,10000 bytes=320,640,320 pcm_period_switch=1 irq=0')
    def event(op,state,g):lines.append(f'[AUDIOPCM] EVENT type=0 op={op} result=0 state={state} sync=0 generation={g} irq=0')
    event(0,1,1);event(1,2,1)
    for c in range(count):
        epoch=1+4*c
        g=1+2*c
        if c:
            if node==2:event(5,0,g);event(0,1,g)
            event(1,2,g)
        lines.extend([f'[AUDIOCTRL] SERVICE_CHANNEL_SCOPE generation=1 epoch={epoch} irq=0',
            f'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=1 epoch={epoch} role={node-1} handle=0 associated=3 tx=1 rx=1 observed_generation=1 status=32896 irq=0 wire={expected_wire(10000+c*10000,periods[c]).hex()} map=ffffffffffffffffff0f'])
        event(2,3,g);event(3,4,g);event(4,3,g+1)
        q,a,r=(0,0,c+1) if node==1 else (c+1,c+1,0)
        lines.append(f'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued={q} term_ack={a} term_rx={r} term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0')
        lines.append(pcm_cases.TxCreditEvidence().trace().decode().rstrip())
    event(5,0,2*count+1)
    for c in range(count):
        g=1+2*c;start=1000000+c*4000000;end=start+3100000
        lines.append(f'[AUDIOPCM] CYCLE_WINDOW index={c} generation={g} start_us={start} end_us={end} period_us={periods[c]} bytes={periods[c]*32//1000} irq=0')
        total=5*(c+1);consumed=4*(c+1)
        lines.append(f'[AUDIOPCM] CYCLE index={c} generation={g} origin_us={start+1000} end_us={end} submitted={total} received={total} consumed={consumed} tx_error={total} bad=0 duplicate=0 zero=0 skipped=0 rejected=0 accepted={total} delivered={total} cancel_before=0 cancel_after={c+1} tx_used=0 rx_used=0 credits=2 samples=4 irq=0')
        for f in range(4):
            base=(0x8002 if node==1 else 0x1001)+(g-1)*4
            n=periods[c]*16//1000
            pcm=struct.pack('<'+str(n)+'H',*((base+f*n+i)&65535 for i in range(n)))
            lines.append(f'[AUDIOPCM] CYCLE_SAMPLE cycle={c} generation={g} seq={f} frame={f} crc={zlib.crc32(pcm):08x} capture_us={start+f*periods[c]} irq=0')
    return ('\n'.join(lines)+'\n').encode()


class ReconfigureEvidence(unittest.TestCase):
    def test_residency_is_scoped_by_channel_and_own_cycle(self):
        original=trace(1,True);parts=[];samples=[];cycle=0
        for line in original.splitlines(True):
            parts.append(line)
            if line.startswith(b'[AUDIOPCM] TX_LEDGER '):
                t=1001000+cycle*4000000;n=(320,640,320)[cycle]
                row=(f'[AUDIOPCM] TX_RESIDENCY generation=1 samples=3 invalid=0 ticket={5*cycle+3} bytes={n} event=3 submitted_us={t} programmed_us={t+1000} returned_us={t+2000} collected_us={t+3000} result=-14 irq=0\n').encode()
                samples.append(row);parts.append(row);cycle+=1
        data=b''.join(parts);r=reconfiguration_observation(data,1,3000,True)
        self.assertTrue(all(c['residency']['pass'] for c in r['channels']))
        self.assertEqual(r['checks'],reconfiguration_observation(original,1,3000,True)['checks'])
        self.assertEqual([c['residency']['rows'][0]['total_us'] for c in r['channels']],[3000]*3)
        # Same parent generation and same320B length cannot identify a cycle.
        bad=data.replace(samples[0],b'PLACEHOLDER').replace(samples[2],samples[0]).replace(b'PLACEHOLDER',samples[2])
        observed=reconfiguration_observation(bad,1,3000,True)
        self.assertFalse(observed['channels'][0]['residency']['pass'])
        self.assertFalse(observed['channels'][2]['residency']['pass'])
        for old,new in [(b'bytes=640',b'bytes=320'),(b'samples=3 invalid',b'samples=4 invalid'),
                        (b'result=-14',b'result=0')]:
            o=reconfiguration_observation(data.replace(old,new),1,3000,True)
            self.assertTrue(any(not c['residency']['pass'] for c in o['channels']))
        no_sample=reconfiguration_observation(original,1,3000,True)
        self.assertTrue(all('residency' not in c for c in no_sample['channels']))

    def test_three_periods_use_own_wire_windows_samples_and_retirement(self):
        boards={}
        for node in (1,2):
            raw=trace(node,True);r=reconfiguration_observation(raw,node,3000,True)
            self.assertTrue(r['pass'],r['checks']);self.assertFalse(r['full_acceptance'])
            self.assertEqual([w['bytes'] for w in r['windows']],[320,640,320])
            self.assertFalse(reconfiguration_observation(raw,node,3000)['pass'])
            for old,new in [(b'period_us=20000 bytes=640',b'period_us=10000 bytes=320'),
                            (b'bytes=320,640,320',b'bytes=320,320,320'),
                            (b'cycles=3',b'cycles=2'),(b'epoch=9',b'epoch=5'),
                            (b'txpd=0',b'txpd=1'),(b'free=2',b'free=1'),
                            (b'generation=5',b'generation=3')]:
                self.assertFalse(reconfiguration_observation(raw.replace(old,new),node,3000,True)['pass'],(old,new))
            for line in raw.splitlines(True):
                self.assertFalse(reconfiguration_observation(raw.replace(line,b'',1),node,3000,True)['pass'])
                self.assertFalse(reconfiguration_observation(raw+line,node,3000,True)['pass'])
            boards[str(node)]={'node':node,'reconfiguration_observation':r}
        result=reconfiguration_pair_observation(boards)
        self.assertTrue(result['pass'],result['checks']);self.assertEqual(len(result['delivery']),6)
        self.assertFalse(result['full_acceptance'])
        self.assertFalse(reconfiguration_observation(trace(1,True),1,1010,True)['pass'])

    def test_quality_failure_keeps_delivery_counts_without_passing(self):
        boards={str(n):{'node':n,'reconfiguration_observation':reconfiguration_observation(
            trace(n).replace(b'zero=0',b'zero=1'),n,3000)} for n in (1,2)}
        r=reconfiguration_pair_observation(boards)
        self.assertFalse(r['pass']);self.assertEqual(len(r['delivery']),4)
        self.assertTrue(r['checks']['delivery_bounds'])

    def test_pair_does_not_require_equal_local_epochs_or_claim_air_ack(self):
        a=reconfiguration_observation(trace(1),1,3000)
        b=reconfiguration_observation(trace(2).replace(b'epoch=5',b'epoch=6'),2,3000)
        boards={'a':{'node':1,'reconfiguration_observation':a},'b':{'node':2,'reconfiguration_observation':b}}
        r=reconfiguration_pair_observation(boards);self.assertTrue(r['pass']);self.assertFalse(r['full_acceptance'])
        self.assertEqual(len(r['delivery']),4)
        b['cycles'][0]['delta']['received']=6
        self.assertFalse(reconfiguration_pair_observation(boards)['checks']['delivery_bounds'])
        b['cycles'][0]['delta']['received']=5
        b['channels'][1]['map']='00'*10
        self.assertFalse(reconfiguration_pair_observation(boards)['pass'])
    def test_two_channels_retire_separately_without_tx_success_claim(self):
        for node in (1,2):
            r=reconfiguration_observation(trace(node),node,3000)
            self.assertTrue(r['pass'],r['checks']);self.assertFalse(r['full_acceptance'])
            self.assertEqual([c['epoch'] for c in r['channels']],[1,5])
            self.assertEqual([c['tx']['ledgers'][0]['collected'] for c in r['channels']],[5,5])

    def test_missing_duplicate_stale_and_bad_ownership_fail(self):
        for node in (1,2):
            data=trace(node)
            for line in data.splitlines(True):
                with self.subTest(node=node,line=line[:80]):
                    self.assertFalse(reconfiguration_observation(data.replace(line,b'',1),node,3000)['pass'])
                    self.assertFalse(reconfiguration_observation(data+line,node,3000)['pass'])
            for old,new in [(b'epoch=5',b'epoch=1'),(b'free=2',b'free=1'),(b'collected=5',b'collected=4'),
                            (b'txpd=0',b'txpd=1'),(b'bytes=320',b'bytes=640'),(b'period_us=10000',b'period_us=5000'),
                            (b'generation=3',b'generation=1'),(b'irq=0',b'irq=1'),(b'status=32896',b'status=0'),
                            (b'pcm_reconfigure=1',b'pcm_reconfigure=0'),(b'cancel_after=2',b'cancel_after=1'),
                            (b'delivered=10',b'delivered=9'),(b'tx_used=0',b'tx_used=1')]:
                self.assertFalse(reconfiguration_observation(data.replace(old,new),node,3000)['pass'],(old,new))
            self.assertFalse(reconfiguration_observation(data+b'[AUDIOCTRL] FAIL reason\n',node,3000)['pass'])
            samples=[x for x in data.splitlines(True) if b'CYCLE_SAMPLE ' in x]
            old=samples[4].split(b' crc=')[1].split()[0];stale=samples[0].split(b' crc=')[1].split()[0]
            self.assertFalse(reconfiguration_observation(data.replace(samples[4],samples[4].replace(old,stale)),node,3000)['pass'])

    def test_scope_never_mixes_two_retirement_ledgers(self):
        data=trace(1);scope=b'[AUDIOCTRL] SERVICE_CHANNEL_SCOPE generation=1 epoch=5 irq=0\n'
        self.assertFalse(reconfiguration_observation(data.replace(scope,b''),1,3000)['checks']['channel_retirement'])
        for duration in (True,0,1001,None):self.assertFalse(reconfiguration_observation(data,1,duration)['pass'])

    def test_lifecycle_must_bracket_actual_native_ownership(self):
        data=trace(1)
        for marker in (b'SERVICE_CHANNEL_READY ',b'SERVICE_CHANNEL_RETIRED ',b'[AUDIOPCM] TX_LEDGER ',b'[AUDIOPCM] CYCLE_SAMPLE '):
            line=next(l for l in data.splitlines(True) if marker in l)
            self.assertFalse(reconfiguration_observation(line+data.replace(line,b'',1),1,3000)['pass'])
